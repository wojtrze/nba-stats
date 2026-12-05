"""The four models, each giving p_over for one line (p_under = 1 − p_over; one observation per line), fitted
walk-forward on whole NBA nights: a block is predicted by models fitted on the nights before it only.

B0  the market: Superbet's margin-free Over chance from the pair at the confirming read.
B1  the current model, replayed: models.price_props' raw Over chance on the same line, from the games before the
    night and the RotoWire version saved by the decision, with an explicit calibration (calibration.json is never
    read), then the production calibration form (a, b) fitted per block on what production pools (Unibet 2022/23
    and every Superbet line settled before the block).
B2  control: logit p = β0 + β1 · logit(B0), fitted on the cohort's earlier Superbet lines.
B3  candidate: B2 + ridge-penalised terms for the two features, their interaction and their missing flags.
"""
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

EPS = 1e-4
B3_TERMS = ['z_exp', 'z_surp', 'z_int', 'exp_missing', 'surprise_missing']


def logit(p):
    p = np.clip(np.asarray(p, dtype=float), EPS, 1 - EPS)
    return np.log(p / (1 - p))


def sigmoid(z):
    return 1 / (1 + np.exp(-z))


# --- walk-forward blocks ---

def blocks(nights: List, cfg: Dict) -> List[Dict]:
    """The settled nights (sorted) cut into walk-forward blocks of block_nights after the warm-up (training only).
    The grid is anchored at the first night, so a night added later never moves an earlier block (and never changes
    an earlier prediction); with complete_blocks_only (v2) a trailing block shorter than block_nights is left out
    until it fills up. The last blocks covering at least max(final_test_min_nights, ceil(share × nights))
    nights are the final test; the ones before are development. Every block: {'segment', 'start', 'nights'}."""
    nights = sorted(nights)
    n, warm, step = len(nights), cfg['warmup_nights'], cfg['block_nights']
    grid = [nights[i:i + step] for i in range(warm, n, step)]
    if cfg.get('complete_blocks_only') and grid and len(grid[-1]) < step:
        grid = grid[:-1]            # v2: a block is scored once it's whole (its nights wait until then)
    final_n = max(cfg['final_test_min_nights'], int(np.ceil(cfg['final_test_share'] * n)))
    covered, first_final = 0, len(grid)
    while first_final > 0 and covered < final_n:
        first_final -= 1
        covered += len(grid[first_final])
    return [{'segment': 'final' if k >= first_final else 'development', 'start': part[0], 'nights': part}
            for k, part in enumerate(grid)]


# --- fitting ---

def fit_logistic(X: np.ndarray, y: np.ndarray, penalty: Optional[np.ndarray] = None,
                 iterations: int = 100) -> np.ndarray:
    """Logistic regression by Newton's method with an optional L2 penalty per column (0 = free), as
    backtest/calibrate.fit plus the penalty: maximises loglik − ½ Σ penalty_j β_j²."""
    k = X.shape[1]
    lam = np.zeros(k) if penalty is None else np.asarray(penalty, dtype=float)
    beta = np.zeros(k)
    for _ in range(iterations):
        p = sigmoid(X @ beta)
        grad = X.T @ (y - p) - lam * beta
        hessian = X.T @ (X * (p * (1 - p))[:, None]) + np.diag(lam) + 1e-9 * np.eye(k)
        step = np.linalg.solve(hessian, grad)
        beta += step
        if np.abs(step).max() < 1e-10:
            break
    return beta


def fit_b2(train: pd.DataFrame) -> np.ndarray:
    X = np.column_stack([np.ones(len(train)), logit(train['p_b0'])])
    return fit_logistic(X, train['over_won'].values)


def predict_b2(beta: np.ndarray, rows: pd.DataFrame) -> np.ndarray:
    return sigmoid(beta[0] + beta[1] * logit(rows['p_b0']))


def b3_prep(train: pd.DataFrame, cfg: Dict) -> Dict:
    """The feature transform fitted on the training block only: surprise clipped at its percentiles, both
    features standardised (mean, sd), missing values imputed with the training mean (0 after standardising)."""
    lo_q, hi_q = cfg['winsor']
    s = train['last_game_surprise'].dropna()
    lo, hi = (float(s.quantile(lo_q)), float(s.quantile(hi_q))) if len(s) else (np.nan, np.nan)
    s = s.clip(lo, hi)
    e = train['offer_exposure_prior'].dropna()
    sd = lambda x: float(x.std()) if len(x) > 1 and x.std() > 0 else 1.0
    return {'surp_lo': lo, 'surp_hi': hi, 'surp_mean': float(s.mean()) if len(s) else 0.0, 'surp_sd': sd(s),
            'exp_mean': float(e.mean()) if len(e) else 0.0, 'exp_sd': sd(e)}


def b3_matrix(rows: pd.DataFrame, prep: Dict) -> np.ndarray:
    surp = rows['last_game_surprise'].clip(prep['surp_lo'], prep['surp_hi'])
    z_surp = ((surp - prep['surp_mean']) / prep['surp_sd']).fillna(0.0)
    z_exp = ((rows['offer_exposure_prior'] - prep['exp_mean']) / prep['exp_sd']).fillna(0.0)
    both = rows['offer_exposure_prior'].notna() & rows['last_game_surprise'].notna()
    z_int = (z_exp * z_surp).where(both, 0.0)
    return np.column_stack([np.ones(len(rows)), logit(rows['p_b0']), z_exp, z_surp, z_int,
                            rows['exp_missing'].astype(float), rows['surprise_missing'].astype(float)])


def fit_b3(train: pd.DataFrame, cfg: Dict) -> Tuple[np.ndarray, Dict]:
    prep = b3_prep(train, cfg)
    penalty = np.array([0.0, 0.0] + [cfg['ridge_lambda']] * len(B3_TERMS))
    return fit_logistic(b3_matrix(train, prep), train['over_won'].values, penalty), prep


def predict_b3(beta: np.ndarray, prep: Dict, rows: pd.DataFrame) -> np.ndarray:
    return sigmoid(b3_matrix(rows, prep) @ beta)


# --- B1: the current model, replayed ---

def b1_raw(records: pd.DataFrame, logs: pd.DataFrame, games: pd.DataFrame, rotowire_ids: pd.DataFrame,
           progress=None) -> pd.Series:
    """The current model's raw Over chance (%) for each record (on its index), as nightly.recompute_props prices a
    line but cut at the record's decision_at: the season's games before the night (default game types, topped up
    with the season before), the RotoWire version saved by decision_at, an explicit identity calibration and no 🟢
    threshold (models.price_props never reads calibration.json then). The game odds only feed columns that are
    shown, not the chance, so none are passed."""
    from models import DEFAULT_SEASON_TYPES, IDENTITY_CALIBRATION, price_props, top_up_logs
    from .cohort import lineups_at
    raw = pd.Series(np.nan, index=records.index, dtype=float)
    game_odds = pd.DataFrame(columns=['event_id', 'market', 'side', 'line', 'odds', 'home', 'away', 'start_time'])
    groups = list(records.groupby(['night', 'decision_at'], sort=True))
    for k, ((night, at), rows) in enumerate(groups):
        before = logs[logs['Date'] < night]
        season = before['season_id'].max()
        scope = top_up_logs(before[(before['season_id'] == season) & before['season_type'].isin(DEFAULT_SEASON_TYPES)],
                            before, season, rows['player_id_ESPN'].dropna().astype(int).unique())
        played = games[(pd.to_datetime(games['date']) < night) & (games['season_id'] == season)
                       & games['season_type'].isin(DEFAULT_SEASON_TYPES)]
        lineups = lineups_at(rotowire_ids, night, at)
        lines = rows.assign(start_time=rows['start_time'].dt.strftime('%Y-%m-%dT%H:%M:%SZ'),
                            player_id_ESPN=rows['player_id_ESPN'].astype(int).astype(object)) \
            [['name', 'name_ESPN', 'home', 'away', 'bet_type', 'line', 'event_id', 'start_time', 'over_odds',
              'under_odds', 'player_id_ESPN']]
        table = price_props(lines, scope, lineups, game_odds, played, calibration=dict(IDENTITY_CALIBRATION),
                            green_edge=None, history=before)
        raw.loc[rows.index] = pd.to_numeric(table['raw over %'], errors='coerce').values
        if progress:
            progress(k + 1, len(groups))
    return raw


def b1_pool(before, lines_2022: pd.DataFrame, superbet: pd.DataFrame) -> pd.DataFrame:
    """What production would have fitted its calibration on at the start of a block: Unibet 2022/23 and every
    Superbet line (last fetch before tip-off, current model) of a night before the block."""
    parts = [lines_2022]
    if len(superbet):
        parts.append(superbet[pd.to_datetime(superbet['game_date']) < pd.Timestamp(before)])
    return pd.concat([p for p in parts if len(p)], ignore_index=True)


def fit_b1(pool: pd.DataFrame) -> Dict:
    from backtest.calibrate import fit_coefficients, sides
    return fit_coefficients(sides(pool))


def predict_b1(coef: Dict, rows: pd.DataFrame) -> np.ndarray:
    from backtest.calibrate import apply
    return apply(coef, rows['p_b0'].values, rows['b1_raw'].values / 100, np.ones(len(rows), dtype=bool))


# --- walk-forward ---

def walk_forward(cohort: pd.DataFrame, cfg: Dict, b1_sources: Optional[Dict] = None) -> Dict:
    """Out-of-sample predictions of every model for the records of each block (pending ones too), and what each
    block was fitted on. cohort: the labelled cohort with features, p_b0 and (when B1 is available) b1_raw.
    b1_sources: {'lines_2022', 'superbet'} for B1's calibration; None = B1 unavailable."""
    settled = cohort[cohort['status'] == 'settled']
    settled_nights = sorted(settled['night'].unique())
    plan = blocks(settled_nights, cfg)
    preds, fits = [], []
    for i, b in enumerate(plan):
        nights = set(b['nights'])
        # a block's last night up to the next block's first (pending nights after the last settled one included)
        # the last block stops before a settled night it doesn't hold (a trailing partial block that waits)
        after = [n for n in settled_nights if n > b['nights'][-1]]
        end = plan[i + 1]['start'] if i + 1 < len(plan) else (after[0] if after else None)
        test = cohort[(cohort['night'] >= b['start']) & ((cohort['night'] < end) if end is not None else True)]
        train = settled[settled['night'] < b['start']]
        out = test[['event_id', 'name_ESPN', 'game_id', 'player_id_ESPN', 'night']].copy()
        out['segment'], out['block_start'] = b['segment'], b['start']
        out['p_b0'] = test['p_b0'].values
        beta2 = fit_b2(train)
        out['p_b2'] = predict_b2(beta2, test)
        beta3, prep = fit_b3(train, cfg)
        out['p_b3'] = predict_b3(beta3, prep, test)
        fit = {'block_start': str(pd.Timestamp(b['start']).date()), 'segment': b['segment'],
               'block_nights': [str(pd.Timestamp(n).date()) for n in b['nights']],
               'train_lines': int(len(train)), 'train_nights': int(train['night'].nunique()),
               'train_last_night': str(pd.Timestamp(train['night'].max()).date()) if len(train) else None,
               'b2': [round(float(x), 6) for x in beta2],
               'b3': dict(zip(['intercept', 'slope'] + B3_TERMS, [round(float(x), 6) for x in beta3])),
               'b3_prep': {k: round(v, 6) for k, v in prep.items()}}
        if b1_sources is not None:
            pool = b1_pool(b['start'], b1_sources['lines_2022'], b1_sources['superbet'])
            coef = fit_b1(pool)
            out['p_b1'] = predict_b1(coef, test)
            fit.update(b1={k: round(v, 6) for k, v in coef.items()}, b1_pool_lines=int(len(pool)),
                       b1_superbet_last=str(pd.to_datetime(pool.loc[pool['source'] == 'superbet', 'game_date']).max()
                                            .date()) if (pool['source'] == 'superbet').any() else None)
        else:
            out['p_b1'] = np.nan
        out['test_settled_nights'] = len(nights)
        preds.append(out)
        fits.append(fit)
    cols = ['event_id', 'name_ESPN', 'game_id', 'player_id_ESPN', 'night', 'segment', 'block_start', 'p_b0', 'p_b1',
            'p_b2', 'p_b3']
    return {'predictions': pd.concat(preds, ignore_index=True)[cols] if preds else pd.DataFrame(columns=cols),
            'fits': fits, 'blocks': plan}
