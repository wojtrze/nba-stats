"""The time patterns H11, H7 and H8 (docs/hipotezy_wyceny.md, "Wzorce w czasie"; detectors in
dashboard/time_patterns.py).

    python -m backtest.time_patterns [--d YYYY-MM-DD]

Every Superbet offer saved before tip-off (news.offers: the schedule's reads rebuilt from the quote changes, older
games from the dashboard's snapshots); our model's numbers from the live-recorded snapshots (superbet_props,
prediction_origin 'recorded_live'); RotoWire's versions as saved before each read.

  a. Does the signal pay (decides): every pattern's side, no threshold of its own, counted and judged exactly as
     backtest/mispricing_eval's signals: once per game, player, bet and side at its first read where it could be
     taken (the next read still had the same line and odds not worse), after-tax CLV and ROI with 99% ranges from
     resampling whole nights, the registry's verdict.
  b. The mechanism (descriptive): at the signal's read, how often its side won against its margin-free price (all
     signals settled, taken or not); for H7 also the share of lines Superbet moved toward our side by the close.

Nights up to D are recognition (description only); nights after D decide, at least 10 (D as in
backtest/reason_lift.py). Writes data/backtest/time_patterns.md and .json. The statuses in
mispricing_status.json are set by hand.
"""
import argparse
import json
import logging
import os
from typing import Dict, Optional

import numpy as np
import pandas as pd

import backtest  # noqa: F401  (puts dashboard/ on the path)
from backtest.ablation import night_bootstrap
from backtest.mispricing_eval import LEVEL, economic, rotowire_role, settle, signals
from backtest.reason_lift import D
from backtest.run import OUT_DIR, markdown
from news import _night, _utc, lineup_versions, offers, player_ids
from safe_io import atomic_write_text
import time_patterns as tp

log = logging.getLogger(__name__)

REPORT_FILE = os.path.join(OUT_DIR, 'time_patterns.md')
JSON_FILE = os.path.join(OUT_DIR, 'time_patterns.json')
HYPOTHESES = ('H11', 'H7', 'H8')
NAMES = {'H11': 'H11 = P1, line chasing', 'H7': 'H7 = P3a, early lines', 'H8': 'H8 = P3b, a move with no news'}


def team_before(games_of: Dict, pid, night) -> Optional[str]:
    """His team in his last game before the night."""
    games = games_of.get(pid)
    if games is None:
        return None
    before = games[games['Date'] < night]
    return before['team'].iloc[-1] if len(before) and 'team' in before else None


def detect(x: Dict) -> pd.DataFrame:
    """Every pattern's signals (mispricing_eval's outputs format plus each pattern's own columns)."""
    from mispricing import stat_values
    offered, logs, snapshots, versions = x['offered'], x['logs'], x['snapshots'], x['versions']
    games_of = {pid: g.sort_values('Date') for pid, g in logs.groupby('player_id_ESPN')}
    last = offered.sort_values('at').drop_duplicates(['event_id', 'name_ESPN', 'bet_type'], keep='last')
    last_lines = last[['event_id', 'name_ESPN', 'bet_type', 'line']].rename(columns={'line': 'last_line'})
    rows = tp.chase_signals(tp.first_live(snapshots), last_lines, offered, games_of, stat_values)
    log.info("H11: %d", len(rows))

    def role_at(night, event, pid, at):
        return rotowire_role(versions, night, team_before(games_of, pid, night), pid, at)
    early = tp.early_signals(offered, snapshots, role_at)
    log.info("H7: %d", len(early))
    teams_of = {e: (h, a) for e, h, a in x['teams'][['event_id', 'home', 'away']].itertuples(index=False)}
    moves = tp.quiet_move_signals(offered, versions, teams_of)
    log.info("H8: %d", len(moves))
    out = pd.DataFrame(rows + early + moves)
    return out.astype({'player_id_ESPN': 'Int64'}) if len(out) else out


def mechanism(first: pd.DataFrame, offered: pd.DataFrame, hypothesis: str) -> Dict:
    """Test b on one hypothesis's signals (each once, settled): won − margin-free price at the signal's read, pp,
    with its 99% night range; H7 also the share moved toward our side by the close."""
    x = first[first['won'].notna()]
    edge = 100 * (x['won'] - x['p_book'])
    low, high = night_bootstrap(x['night'].values, edge.values, level=LEVEL) if len(x) else (np.nan, np.nan)
    out = {'settled': len(x), 'nights': int(x['night'].nunique()), 'won %': 100 * x['won'].mean() if len(x) else np.nan,
           'price %': 100 * x['p_book'].mean() if len(x) else np.nan,
           'won − price pp': edge.mean() if len(x) else np.nan, 'low': low, 'high': high}
    if hypothesis == 'H7' and len(first):
        toward = tp.moved_toward(first, offered).dropna()
        out |= {'moved': len(toward), 'toward us %': 100 * toward.mean() if len(toward) else np.nan}
    return out


def evaluate(outputs: pd.DataFrame, offered: pd.DataFrame, logs: pd.DataFrame, d=D,
             closing: Optional[pd.DataFrame] = None) -> Dict[str, Dict]:
    """Per period ('recognition': nights ≤ d, 'evaluation': nights > d) and hypothesis: {'a', 'b'}."""
    d = pd.Timestamp(d)
    settled_nights = set(logs['Date'].unique())
    result = {}
    if outputs.empty:
        return result
    outputs = outputs[outputs['night'].isin(settled_nights)]
    sig = signals(outputs, offered, logs, closing)
    first = settle(outputs.sort_values('at').drop_duplicates(
        ['event_id', 'player_id_ESPN', 'hypothesis', 'bet_type', 'side']), logs)
    all_nights = offered.assign(night=_night(offered['tip']))['night']
    all_nights = all_nights[all_nights.isin(settled_nights)]
    for period, keep in (('recognition', lambda n: n <= d), ('evaluation', lambda n: n > d)):
        nights = int(all_nights[keep(all_nights)].nunique())
        for h in HYPOTHESES:
            s = sig[(sig['hypothesis'] == h) & keep(sig['night'])] if len(sig) else sig
            f = first[(first['hypothesis'] == h) & keep(first['night'])]
            result.setdefault(period, {})[h] = {'a': economic(s, nights), 'b': mechanism(f, offered, h)}
    return result


def report(result: Dict[str, Dict], d=D) -> str:
    text = ["# Time patterns H11, H7, H8", "", __doc__.split("\n\n", 2)[2].strip(), ""]
    for period, title in (('evaluation', f"Evaluation (nights after {d}): decides"),
                          ('recognition', f"Recognition (nights up to {d}): description only")):
        per = result.get(period, {})
        if not per:
            continue
        text += [f"## {title}", "", "### a. Does the signal pay (after tax)", "",
                 markdown(pd.DataFrame([{'hypothesis': NAMES[h], **e['a']} for h, e in per.items()])), "",
                 "### b. The side against its price at the signal's read (settled)", "",
                 markdown(pd.DataFrame([{'hypothesis': NAMES[h], **e['b']} for h, e in per.items()])), ""]
    return "\n".join(text)


def _plain(v):
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, (np.floating, float)):
        return None if pd.isna(v) else round(float(v), 4)
    if isinstance(v, np.integer):
        return int(v)
    return v


def load(read) -> Dict:
    """Everything detect needs, from the season's files."""
    from espn_scraper import SEASONS
    from espn_scraper.storage import load_player_gamelogs
    from name_resolver import NameResolver
    logs = load_player_gamelogs(sorted(SEASONS))
    logs = logs[logs['season_type'] != 'pre'].assign(Date=lambda t: pd.to_datetime(t['Date']))
    logs['player_id_ESPN'] = logs['player_id_ESPN'].astype('Int64')
    props, quotes, fetches = read('superbet_props'), read('superbet_prop_quotes'), read('superbet_event_fetches')
    offered = offers(props, quotes, fetches)
    offered['player_id_ESPN'] = player_ids(offered, props, logs)
    offered['night'] = _night(offered['tip'])
    snapshots = props.assign(at=_utc(props['fetched_at']), tip=_utc(props['start_time']))
    snapshots['night'] = _night(snapshots['tip'])
    snapshots['player_id_ESPN'] = pd.to_numeric(snapshots['player_id_ESPN'], errors='coerce').astype('Int64')
    lineups = read('rotowire_lineups')
    lineups = NameResolver(logs).add_ids(lineups) if len(lineups) else lineups
    teams = props[['event_id', 'home', 'away']].drop_duplicates('event_id')
    return {'logs': logs, 'offered': offered, 'snapshots': snapshots, 'versions': lineup_versions(lineups),
            'teams': teams, 'quotes': quotes, 'fetches': fetches}


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument('--d', default=D, help="D, the last recognition night (default %(default)s)")
    args = parser.parse_args()
    from espn_scraper.storage import load_snapshot
    from tracking import closing_props
    x = load(load_snapshot)
    outputs = detect(x)
    result = evaluate(outputs, x['offered'], x['logs'], args.d, closing_props(x['quotes'], x['fetches']))
    text = report(result, args.d)
    atomic_write_text(REPORT_FILE, text)
    atomic_write_text(JSON_FILE, json.dumps({'d': args.d, 'level': LEVEL, 'result': _plain(result)}, indent=1,
                                            ensure_ascii=False))
    print(text)


if __name__ == '__main__':
    main()
