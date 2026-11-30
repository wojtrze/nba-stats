"""The model guard: does a change to the props model (models.py, metrics.py, the calibration code) price a frozen
set of past lines worse than before? Run it before merging such a change (about 5 minutes):

    python -m backtest.model_guard            # price both windows with the current code, compare with the baseline
    python -m backtest.model_guard --update   # make the current code's numbers the new baseline (on purpose)
    python -m pytest -m model                 # the same comparison as a test (tests/test_model_guard.py)

Two frozen windows, each line priced only from what was known before its night:
- superbet: a week of the saved Superbet lines (2026-11-01 to 07, about 9,400), each game's last fetch before
  tip-off priced as the live app would have (nightly.recompute_props: the games before the night, the RotoWire
  version saved before the fetch, the fetch's game odds). The model as it is used.
- 2022: two weeks of Unibet's 2022/23 lines (backtest.run.price_season, variant 'none', about 2,500): no
  RotoWire, so tonight's role is unknown; a longer, independent history.

Two scores, each compared paired (the same lines, current against baseline, the per-line difference bootstrapped
by night, BOOTSTRAP draws): proj_error, the projection's |proj avg − actual| / (line + 1) so stats of every size
count alike; and log_loss of the model's raw Over chance against what happened (pushes left out), with the
market's margin-free chance as a yardstick. 'worse' = the whole 95% interval of (current − baseline) lies above
0 for any score of either window, the rule backtest.calibration_terms uses; inside the noise is 'same'.

Why both windows: dropping the minutes × rate core made the 2022 projections no worse (that window has no roles,
which the core rests on), while on Superbet, with RotoWire's roles, it shows.
"""
import argparse
import json
import logging
import os
from datetime import date
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

import backtest  # noqa: F401  (puts dashboard/ on the path)
from safe_io import atomic_to_csv, atomic_write_text

log = logging.getLogger(__name__)

WINDOWS = {'superbet': ('2026-11-01', '2026-11-07'), '2022': ('2022-12-01', '2022-12-14')}
BASELINE_LINES = os.path.join('data', 'backtest', 'model_guard_lines.csv')
BASELINE = os.path.join('data', 'backtest', 'model_guard.json')
KEY = ['source', 'game_date', 'player_id_ESPN', 'bet_type', 'line']
BOOTSTRAP, SEED = 2000, 2022
EPS = 1e-4
TOL = 1e-6                                   # a difference this small is float noise, not a change


def _log_loss(p: pd.Series, y: pd.Series) -> pd.Series:
    p = p.clip(EPS, 1 - EPS)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def _proj_error(proj: pd.Series, scored: pd.DataFrame) -> pd.Series:
    """|projection − actual| over the line (+1, so a 0.5 line doesn't dominate)."""
    return (proj - scored['actual']).abs() / (scored['line'] + 1)


def score_lines(table: pd.DataFrame, source: str) -> pd.DataFrame:
    """Per priced and settled line (game_date, player_id_ESPN, bet_type, line, actual, raw over %, market over %,
    proj avg): KEY, p_over (the model's raw Over chance), market_over (the price's margin-free Over chance), over
    (1/0: the line went over), proj and actual. Pushes and lines without a result are left out."""
    t = table.dropna(subset=['actual', 'raw over %', 'proj avg', 'player_id_ESPN'])
    t = t[t['actual'] != t['line']]
    return pd.DataFrame({'source': source, 'game_date': pd.to_datetime(t['game_date']).dt.strftime('%Y-%m-%d'),
                         'player_id_ESPN': t['player_id_ESPN'].astype(int), 'bet_type': t['bet_type'],
                         'line': t['line'].astype(float), 'p_over': t['raw over %'] / 100,
                         'market_over': t['market over %'] / 100, 'over': (t['actual'] > t['line']).astype(int),
                         'proj': t['proj avg'].astype(float), 'actual': t['actual'].astype(float)}) \
        .drop_duplicates(KEY).reset_index(drop=True)


def summary(scored: pd.DataFrame) -> Dict:
    ll, market = _log_loss(scored['p_over'], scored['over']), _log_loss(scored['market_over'], scored['over'])
    return {'lines': int(len(scored)), 'nights': int(scored['game_date'].nunique()),
            'proj_error': round(float(_proj_error(scored['proj'], scored).mean()), 5),
            'log_loss': round(float(ll.mean()), 5), 'market_log_loss': round(float(market.dropna().mean()), 5),
            'brier': round(float(((scored['p_over'] - scored['over']) ** 2).mean()), 5),
            'over_rate': round(float(scored['over'].mean()), 4)}


def _paired(diff: pd.Series, nights: pd.Series, draws: int, seed: int) -> Dict:
    """Mean of a per-line difference, its 95% interval bootstrapped over nights, and the verdict."""
    per_night = pd.DataFrame({'night': nights.values, 'diff': diff.values}).groupby('night')['diff'] \
        .agg(['sum', 'size'])
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(per_night), size=(draws, len(per_night)))
    sums, sizes = per_night['sum'].values[picks].sum(axis=1), per_night['size'].values[picks].sum(axis=1)
    low, high = np.percentile(sums / sizes, [2.5, 97.5])
    verdict = 'worse' if low > TOL else 'better' if high < -TOL else 'same'
    return {'verdict': verdict, 'mean_diff': round(float(diff.mean()), 6),
            'ci': [round(float(low), 6), round(float(high), 6)]}


def _overall(verdicts) -> str:
    verdicts = set(verdicts)
    return 'worse' if 'worse' in verdicts else 'better' if 'better' in verdicts else 'same'


def compare(current: pd.DataFrame, baseline: pd.DataFrame, draws: int = BOOTSTRAP, seed: int = SEED) -> Dict:
    """Paired comparison on the lines both priced, per source and score ('proj_error', 'log_loss': mean current −
    baseline, its 95% interval, verdict), and overall: 'worse' when any score is worse, 'better' when one is
    better and none worse, else 'same'. Per source also the lines only one side has (the window priced
    differently: e.g. a player now skipped)."""
    out = {}
    for source in sorted(set(current['source']) | set(baseline['source'])):
        cur, base = current[current['source'] == source], baseline[baseline['source'] == source]
        both = cur.merge(base, on=KEY + ['over', 'actual'], suffixes=('', '_base'))
        if both.empty:
            out[source] = {'verdict': 'no common lines', 'common': 0, 'only_current': len(cur),
                           'only_baseline': len(base)}
            continue
        ll = _log_loss(both['p_over'], both['over']) - _log_loss(both['p_over_base'], both['over'])
        err = _proj_error(both['proj'], both) - _proj_error(both['proj_base'], both)
        scores = {'proj_error': _paired(err, both['game_date'], draws, seed),
                  'log_loss': _paired(ll, both['game_date'], draws, seed)}
        out[source] = {'verdict': _overall(s['verdict'] for s in scores.values()), 'scores': scores,
                       'common': int(len(both)), 'only_current': int(len(cur) - len(both)),
                       'only_baseline': int(len(base) - len(both))}
    verdicts = [s['verdict'] for s in out.values()]
    overall = 'no common lines' if all(v == 'no common lines' for v in verdicts) else \
        _overall(v for v in verdicts if v != 'no common lines')
    return {'verdict': overall, 'sources': out}


# --- pricing the windows with the current code ---

def price_2022(window: Tuple[str, str]) -> pd.DataFrame:
    from backtest.data_2022 import load_lines_2022, load_logs_2022
    from backtest.run import price_season
    from models import prepare_logs
    logs, _ = load_logs_2022()
    lines, _ = load_lines_2022(logs)
    logs = prepare_logs(logs)
    lines = lines[(lines['game_date'] >= window[0]) & (lines['game_date'] <= window[1])]
    return score_lines(price_season(logs, lines, 'none'), '2022')


def price_superbet(window: Tuple[str, str]) -> pd.DataFrame:
    """Each game's last saved fetch before tip-off in the window, priced as the live app would have
    (nightly.recompute_props, as daily_snapshot.reprice_snapshots does), settled from the stored games."""
    from backtest.run import settle
    from espn_scraper import SEASONS
    from espn_scraper.storage import load_games, load_player_gamelogs, load_snapshot
    from models import prepare_logs
    from name_resolver import NameResolver
    from nightly import (DECISION_COLUMN, LINEAGE_COLUMNS, MODEL_COLUMNS, SHORTLIST_COLUMNS, et_night,
                         lineups_before_tip, recompute_props)
    props = load_snapshot('superbet_props', since=window[0], display_names=False)
    night = et_night(props['start_time'])
    props = props[(night >= pd.Timestamp(window[0])) & (night <= pd.Timestamp(window[1]))]
    props = props[pd.to_datetime(props['fetched_at'], utc=True) < pd.to_datetime(props['start_time'], utc=True)]
    props = props[props['fetched_at'] == props.groupby('event_id')['fetched_at'].transform('max')]
    saved = ['player_id_ESPN', *MODEL_COLUMNS, DECISION_COLUMN, *SHORTLIST_COLUMNS, 'tier', *LINEAGE_COLUMNS]
    props = props.drop(columns=[c for c in saved if c in props])
    odds = load_snapshot('superbet_game_odds', since=window[0])
    rotowire = load_snapshot('rotowire_lineups', since=window[0], display_names=False)
    logs, games = prepare_logs(load_player_gamelogs(sorted(SEASONS))), load_games(sorted(SEASONS))
    resolver = NameResolver(logs)
    props, rotowire = resolver.add_ids(props, team_cols=('home', 'away')), resolver.add_ids(rotowire)
    priced = []
    for (fetched, n), rows in props.groupby(['fetched_at', et_night(props['start_time'])]):
        lineups = lineups_before_tip(rotowire, n, pd.Timestamp(fetched) + pd.Timedelta(seconds=1))
        table = recompute_props(rows, logs, games, lineups, odds[odds['fetched_at'] == fetched],
                                et_night(pd.Series([fetched])).iloc[0], full=True)
        priced.append(table.assign(game_date=n))
    table = pd.concat(priced, ignore_index=True).rename(columns={'player_id': 'player_id_ESPN'})
    table = table.dropna(subset=['player_id_ESPN'])
    columns = ['game_date', 'player_id_ESPN', 'bet_type', 'line', 'proj avg', 'raw over %', 'market over %',
               'best side', 'pick odds']
    return score_lines(settle(table[columns], logs), 'superbet')


def price_windows(windows: Dict = WINDOWS) -> pd.DataFrame:
    pricers = {'superbet': price_superbet, '2022': price_2022}
    return pd.concat([pricers[s](w) for s, w in windows.items()], ignore_index=True)


def update(scored: pd.DataFrame) -> Dict:
    from nightly import MODEL_VERSION
    atomic_to_csv(scored, BASELINE_LINES)
    meta = {'model_version': MODEL_VERSION, 'made_on': date.today().isoformat(),
            'windows': {s: list(w) for s, w in WINDOWS.items()},
            'sources': {s: summary(scored[scored['source'] == s]) for s in WINDOWS}}
    atomic_write_text(BASELINE, json.dumps(meta, indent=1))
    return meta


def check(scored: Optional[pd.DataFrame] = None) -> Dict:
    """The current code against the saved baseline: {'baseline': its file, 'current': per source summary,
    'comparison': compare}."""
    if not os.path.exists(BASELINE_LINES):
        raise FileNotFoundError("no baseline: run python -m backtest.model_guard --update")
    scored = price_windows() if scored is None else scored
    baseline = pd.read_csv(BASELINE_LINES)
    with open(BASELINE, encoding='utf-8') as f:
        meta = json.load(f)
    return {'baseline': meta, 'current': {s: summary(g) for s, g in scored.groupby('source')},
            'comparison': compare(scored, baseline)}


def report(result: Dict) -> str:
    b, c = result['baseline'], result['comparison']
    lines = [f"baseline: model {b['model_version']}, made {b['made_on']}"]
    for source, s in c['sources'].items():
        was, now = b['sources'].get(source, {}), result['current'].get(source, {})
        lines.append(f"{source}: {s.get('common', 0)} lines in common; projection error {was.get('proj_error')} -> "
                     f"{now.get('proj_error')}, log loss {was.get('log_loss')} -> {now.get('log_loss')} "
                     f"(market {was.get('market_log_loss')})")
        for name, sc in s.get('scores', {}).items():
            lines.append(f"  {name}: current - baseline {sc['mean_diff']:+.5f} "
                         f"(95% {sc['ci'][0]:+.5f} to {sc['ci'][1]:+.5f}) -> {sc['verdict']}")
    lines.append(f"verdict: {c['verdict'].upper()}")
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--update', action='store_true', help="save the current code's numbers as the baseline")
    args = parser.parse_args()
    scored = price_windows()
    if args.update:
        print(json.dumps(update(scored), indent=1))
        return
    result = check(scored)
    print(report(result))
    raise SystemExit(1 if result['comparison']['verdict'] == 'worse' else 0)


if __name__ == '__main__':
    logging.basicConfig(level=logging.WARNING)
    main()
