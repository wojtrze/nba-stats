"""Looking back, with betting outcomes and prediction quality kept apart (dashboard v3's Review, no Streamlit).

Betting outcomes
  picks_at_tip / settle_picks   the night's team picks as the page last showed them before each tip-off (the last
                                v3_evaluations row of each market saved before its game started), settled at the
                                recommendation's price. Only live evaluations count: nothing is replayed, so a night
                                v3 wasn't running has no picks (a replay would score the selection rule on nights
                                kept for its one-off test).
  settle_placed                 the user's placed prop bets (my_bets.csv) at the price actually taken (line / odds are
                                the execution's), in PLN of the stake paid.
  record                        a group's won / lost / push / void, net units after the 12% tax, predicted vs realised.
Prediction quality (model-wide, every settled line, not only the picks)
  calibration_bins              the model's chance of the Over (as shown live) in bins: n, average chance, how often
                                the Over won and its Wilson 95% range.
  log_loss_vs_market            the model's log loss against the margin-free price of the same quote, on comparable
                                lines only, with a 95% range from resampling whole nights.
  projected_vs_actual / residuals_by_stat / largest_differences
                                one point per player-stat; the biggest misses with a possible contributor (minutes),
                                never called a cause.

The one financial contract applies: a result's profit is metrics.side_profit under SUPERBET_STANDARD, per 1 PLN
paid (a win pays 0.88 × odds, a push returns the stake, a loss loses it).
"""
from typing import Dict, Optional

import numpy as np
import pandas as pd

from metrics import SUPERBET_STANDARD, no_vig, side_profit, wilson_interval
from nba_core import selection as sel

PICK_TIERS = (sel.QUALIFIES, sel.WATCHLIST)
# what a pick carries next to tracking.settle_props' result
CARRY = ['market_id', 'evaluation_id', 'tier', 'rank', 'p_win', 'p_push', 'odds_side', 'ev_net_100', 'margin_pp',
         'night', 'team', 'player_id']
EPS = 1e-3          # log loss: chances are saved rounded to 0.1 pp, so 0 % and 100 % are clipped
BIG_MINUTES = 8     # a minutes difference worth naming as a possible contributor


def _utc(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, utc=True)


def picks_at_tip(evaluations: pd.DataFrame) -> pd.DataFrame:
    """Each market's last saved evaluation before its tip-off, kept when it was a team's pick then (qualifies or
    watchlist). snapshots.write_evaluations saves a new row whenever a market's evaluation or tier changes, and a
    WITHDRAWN row when Superbet pulls a pick's line, so the last row is what the page showed."""
    if evaluations is None or evaluations.empty:
        return pd.DataFrame(columns=list(evaluations.columns) if evaluations is not None else CARRY)
    e = evaluations.assign(_at=_utc(evaluations['fetched_at']))
    e = e[e['_at'] < _utc(e['start_time'])].sort_values('_at', kind='stable')
    last = e.drop_duplicates('market_id', keep='last')
    picks = last[last['tier'].isin(PICK_TIERS)].drop(columns='_at')
    return picks.sort_values(['night', 'tier', 'rank'], kind='stable').reset_index(drop=True)


def _settle(rows: pd.DataFrame, snapshots: pd.DataFrame, logs: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    from tracking import settle_props
    if rows.empty:
        return pd.DataFrame()
    quotes = snapshots if snapshots is not None and len(snapshots) else rows
    out = settle_props(quotes, logs, games, bets=rows.reset_index(drop=True))    # keeps the rows' order
    return out


def settle_picks(picks: pd.DataFrame, logs: pd.DataFrame, games: pd.DataFrame,
                 snapshots: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    """picks_at_tip rows settled (tracking.settle_props): actual, status, result, and 'profit' = net per 1 PLN
    paid after tax at the recommendation's price (odds_side), next to CARRY."""
    if picks.empty:
        return pd.DataFrame(columns=['result', 'profit', *CARRY])
    over = picks['side'] == 'Over'
    rows = pd.DataFrame({
        'event_id': picks['event_id'], 'start_time': picks['start_time'], 'home': picks['home'],
        'away': picks['away'], 'name': picks['name'], 'name_ESPN': picks['name_ESPN'].fillna(picks['name']),
        'player_id_ESPN': picks['player_id'], 'bet_type': picks['bet_type'], 'line': picks['line'],
        'over_odds': picks['odds_side'].where(over), 'under_odds': picks['odds_side'].where(~over),
        'pick': picks['side'], 'model_pct': 100 * picks['p_win'], 'fetched_at': picks['fetched_at']})
    out = _settle(rows, snapshots, logs, games)
    for c in CARRY:
        out[c] = picks[c].values if c in picks else np.nan
    out['profit'] = side_profit(out['result'], out['odds_side'], SUPERBET_STANDARD)
    return out


def settle_placed(bets: pd.DataFrame, logs: pd.DataFrame, games: pd.DataFrame,
                  snapshots: Optional[pd.DataFrame] = None, night: Optional[str] = None) -> pd.DataFrame:
    """The placed prop bets (of the ET night `night`, 'YYYY-MM-DD', when given) settled at the price taken:
    'profit' per 1 PLN paid after tax and 'net PLN' = profit × the amount paid."""
    from bets import as_snapshot_rows
    from nightly import et_night
    if bets is None or bets.empty:
        return pd.DataFrame(columns=['result', 'profit', 'net PLN'])
    props = as_snapshot_rows(bets)['prop']
    if night is not None and len(props):
        props = props[et_night(props['start_time']).dt.strftime('%Y-%m-%d') == night]
    if props.empty:
        return pd.DataFrame(columns=['result', 'profit', 'net PLN'])
    if 'fetched_at' not in props:
        props = props.assign(fetched_at=props['placed_at'])
    out = _settle(props, snapshots, logs, games)
    out['stake'] = pd.to_numeric(props['stake'], errors='coerce').values
    for c in ('rec_line', 'rec_odds', 'evaluation_id'):
        out[c] = props[c].values if c in props else np.nan
    out['profit'] = side_profit(out['result'], out['odds'], SUPERBET_STANDARD)
    out['net PLN'] = out['profit'] * out['stake']
    return out


def record(settled: pd.DataFrame) -> Dict:
    """One group of settled bets: bets, won / lost / push / void / pending, units (net per 1 PLN paid, summed:
    +1 = one stake won), ROI % per 100 PLN paid, the average predicted chance and how often they won (pushes
    count as not won, comparable with p_win)."""
    if settled is None or settled.empty:
        return {'bets': 0}
    r = settled['result']
    counted = settled[r.isin(['win', 'loss', 'push'])]
    out = {'bets': len(settled), 'won': int((r == 'win').sum()), 'lost': int((r == 'loss').sum()),
           'push': int((r == 'push').sum()), 'void': int((r == 'void').sum()),
           'pending': int((~r.isin(['win', 'loss', 'push', 'void'])).sum()), 'settled': len(counted)}
    if len(counted):
        out |= {'units': float(counted['profit'].sum()), 'roi_pct': 100 * float(counted['profit'].mean()),
                'win_pct': 100 * float((counted['result'] == 'win').mean())}
        if 'p_win' in counted:
            out['predicted_pct'] = 100 * float(counted['p_win'].mean())
    return out


def picks_record(settled: pd.DataFrame, draws: int = 1000) -> pd.DataFrame:
    """Every live pick so far by tier: nights, record(), and the ROI's 95% range from resampling whole nights."""
    from backtest.ablation import night_bootstrap
    rows = []
    for tier in PICK_TIERS:
        part = settled[settled['tier'] == tier] if len(settled) else settled
        rec = record(part)
        counted = part[part['result'].isin(['win', 'loss', 'push'])] if len(part) else part
        low, high = night_bootstrap(counted['night'].values, 100 * counted['profit'].values, reps=draws) \
            if len(counted) else (np.nan, np.nan)
        rows.append({'tier': tier, 'nights': int(counted['night'].nunique()) if len(counted) else 0, **rec,
                     'roi_low': low, 'roi_high': high})
    return pd.DataFrame(rows)


# --- prediction quality: every settled line, as shown live ---

def over_chances(lines: pd.DataFrame, model_version: Optional[str] = None) -> pd.DataFrame:
    """Settled lines (tracking.settle_stars rows: pick, model_pct, result, line, over_odds, under_odds, game_date,
    model_version) reduced to what judges the model on every line: half-point lines decided win / loss, priced by
    `model_version` when given, with over_pct = the model's chance of the Over (its pick's chance, or 100 − it for
    an Under pick: on a half-point line the two sides share every result) and over_won. Fixing the side keeps the
    pick (chosen by expected return) out of the calibration."""
    cols = ['game_date', 'over_pct', 'over_won', 'over_odds', 'under_odds', 'bet_type']
    if lines is None or lines.empty:
        return pd.DataFrame(columns=cols)
    d = lines[lines['result'].isin(['win', 'loss']) & lines['model_pct'].notna()
              & lines['pick'].isin(['Over', 'Under'])]
    d = d[(d['line'].astype(float) % 1) != 0]
    if model_version is not None and 'model_version' in d:
        d = d[d['model_version'].astype(str) == model_version]
    over = d['pick'] == 'Over'
    pct = pd.to_numeric(d['model_pct'], errors='coerce')
    won = d['result'] == 'win'
    return pd.DataFrame({'game_date': d['game_date'], 'over_pct': pct.where(over, 100 - pct),
                         'over_won': won == over, 'over_odds': d.get('over_odds'),
                         'under_odds': d.get('under_odds'), 'bet_type': d['bet_type']}).reset_index(drop=True)


def calibration_bins(over: pd.DataFrame, width: float = 10, min_n: int = 1) -> pd.DataFrame:
    """over_chances in bins of `width` pp of the Over chance: n, the average chance, how often the Over won and
    that rate's Wilson 95% range (low / high). A calibrated model's won % sits inside each range near the chance."""
    cols = ['bin', 'n', 'chance %', 'won %', 'low %', 'high %']
    if over.empty:
        return pd.DataFrame(columns=cols)
    g = over.assign(bin=(over['over_pct'] // width) * width).groupby('bin')
    rows = []
    for b, part in g:
        if len(part) < min_n:
            continue
        hits = int(part['over_won'].sum())
        low, high = wilson_interval(hits, len(part))
        rows.append({'bin': b, 'n': len(part), 'chance %': part['over_pct'].mean(),
                     'won %': 100 * hits / len(part), 'low %': 100 * low, 'high %': 100 * high})
    return pd.DataFrame(rows, columns=cols)


def log_loss_vs_market(over: pd.DataFrame, draws: int = 1000) -> Dict:
    """The model's and the market's log loss on comparable lines: over_chances rows with both sides quoted at that
    last fetch before tip-off. The market's chance is the margin-free price of the same quote (metrics.no_vig, 1/odds
    scaled to sum to 1). diff = model − market per line (below 0 = the model was closer), its 95% range from
    resampling whole nights. {'n': 0} without comparable lines."""
    if over.empty:
        return {'n': 0}
    c = over[over['over_odds'].notna() & over['under_odds'].notna()]
    if c.empty:
        return {'n': 0}
    from backtest.ablation import night_bootstrap
    y = c['over_won'].astype(float).values
    p = np.clip(c['over_pct'].astype(float).values / 100, EPS, 1 - EPS)
    q = np.clip(np.array([no_vig(o, u)[0] for o, u in zip(c['over_odds'], c['under_odds'])], dtype=float), EPS,
                1 - EPS)
    loss = lambda x: -(y * np.log(x) + (1 - y) * np.log(1 - x))  # noqa: E731
    lm, lq = loss(p), loss(q)
    low, high = night_bootstrap(c['game_date'].values, lm - lq, reps=draws)
    return {'n': len(c), 'nights': int(pd.Series(c['game_date']).nunique()), 'model': float(lm.mean()),
            'market': float(lq.mean()), 'diff': float((lm - lq).mean()), 'low': low, 'high': high}


# --- projected vs actual (one night) ---

def projected_vs_actual(props: pd.DataFrame) -> pd.DataFrame:
    """A night's settled lines (nightly.night_props: name, team, bet_type, proj_avg, actual, player_id) as one
    point per player-stat (a player's several lines of one stat share the projection and the result):
    name, team, bet_type, projected, actual, residual = actual − projected, player_id, game_date."""
    cols = ['name', 'team', 'bet_type', 'projected', 'actual', 'residual', 'player_id', 'game_date']
    if props is None or props.empty:
        return pd.DataFrame(columns=cols)
    d = props[(props['status'] == 'settled') & props['proj_avg'].notna() & props['actual'].notna()]
    d = d.drop_duplicates(['player_id', 'bet_type'])
    out = pd.DataFrame({'name': d['name'], 'team': d.get('team'), 'bet_type': d['bet_type'],
                        'projected': pd.to_numeric(d['proj_avg'], errors='coerce'),
                        'actual': pd.to_numeric(d['actual'], errors='coerce'), 'player_id': d['player_id'],
                        'game_date': d['game_date']})
    out['residual'] = out['actual'] - out['projected']
    return out[cols].reset_index(drop=True)


def residuals_by_stat(points: pd.DataFrame) -> pd.DataFrame:
    """Per stat: n, the mean residual (above 0 = the results came in above our projections) and the mean miss."""
    cols = ['bet_type', 'n', 'mean residual', 'mean miss']
    if points.empty:
        return pd.DataFrame(columns=cols)
    g = points.groupby('bet_type')['residual']
    return pd.DataFrame({'n': g.size(), 'mean residual': g.mean(), 'mean miss': g.apply(lambda r: r.abs().mean())}) \
        .reset_index().sort_values('n', ascending=False, kind='stable')[cols].reset_index(drop=True)


def largest_differences(points: pd.DataFrame, logs: pd.DataFrame, n: int = 8) -> pd.DataFrame:
    """The n biggest misses (|residual|, relative to the projection so a points miss doesn't hide every other
    stat) with the minutes he played that night and his average minutes before it this season, and 'minutes_off'
    when they differ by BIG_MINUTES or more: a possible contributor, not a cause."""
    cols = ['name', 'bet_type', 'projected', 'actual', 'residual', 'minutes', 'usual_minutes', 'minutes_off']
    if points.empty:
        return pd.DataFrame(columns=cols)
    size = points['residual'].abs() / np.maximum(points['projected'].abs(), 1)
    top = points.assign(_size=size).sort_values('_size', ascending=False, kind='stable').head(n)
    minutes, usual = [], []
    for _, r in top.iterrows():
        own = logs[logs['player_id_ESPN'] == r['player_id']] if len(logs) else logs
        day = pd.Timestamp(r['game_date']).normalize()
        dates = pd.to_datetime(own['Date']).dt.normalize() if len(own) else pd.Series(dtype='datetime64[ns]')
        that = own[dates == day]['MIN'] if len(own) else pd.Series(dtype=float)
        before = own[dates < day]['MIN'] if len(own) else pd.Series(dtype=float)
        minutes.append(float(that.iloc[0]) if len(that) else np.nan)
        usual.append(float(before.mean()) if len(before) else np.nan)
    top = top.assign(minutes=minutes, usual_minutes=usual)
    top['minutes_off'] = (top['minutes'] - top['usual_minutes']).abs() >= BIG_MINUTES
    return top[cols].reset_index(drop=True)
