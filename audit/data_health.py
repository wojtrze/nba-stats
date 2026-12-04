"""Checks on the real data/ folder: is what the app collected complete and consistent? Not a test of the code: a
failure means "look at the data" (a night without its last-hour reads, games without box scores, duplicated rows).

    python -m audit.data_health              # the last 7 nights, as a table; exit code 1 when anything fails
    python -m audit.data_health --nights 30
    python -m pytest -m data                 # the same checks as tests (tests/test_data_health.py)

Each check returns ok / warn / fail and one sentence. The nights are US-Eastern dates (the stored games' dates)
with a started game; the schedule's checks start with the first night the scheduled fetches recorded reads.
On 28.11 the dashboard was closed while all 5 games played: 'last hour' fails that night, which nothing else said.
"""
import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from typing import List, Optional

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for path in (ROOT, os.path.join(ROOT, 'dashboard')):
    if path not in sys.path:
        sys.path.insert(0, path)

LAST_HOUR = pd.Timedelta(minutes=70)        # a game read this long before its tip-off or later had its T-60
VOID_RATE_MAX = 2.0                          # a night's void share above this many times the median is unusual
VOID_RATE_FLOOR = 8.0                        # ...and above this % (a few voids on a small night are normal)
UNMATCHED_MAX = 2.0                          # % of a night's lines without an ESPN player


@dataclass
class Check:
    name: str
    level: str                               # 'ok', 'warn' or 'fail'
    text: str
    details: List[str] = field(default_factory=list)


def _ok(name, text):
    return Check(name, 'ok', text)


# --- the stored games and box scores ---

def stored_games(games: pd.DataFrame, logs: pd.DataFrame) -> List[Check]:
    out = []
    dup_games = games['game_id'].duplicated().sum()
    dup_logs = logs.duplicated(['game_id', 'player_id_ESPN']).sum()
    out.append(Check('duplicate rows', 'fail', f"{dup_games} games and {dup_logs} player lines stored twice")
               if dup_games or dup_logs else _ok('duplicate rows', "no game or player line stored twice"))
    per_game = logs.groupby('game_id').size()
    missing = games[~games['game_id'].isin(per_game.index)]
    out.append(Check('box scores', 'fail', f"{len(missing)} stored games without player lines",
                     [f"{r.date:%d.%m} {r.away}@{r.home} ({r.game_id})" for r in missing.itertuples()])
               if len(missing) else _ok('box scores', f"every one of {len(games)} games has its player lines"))
    # a game whose players' points don't add up to its score is incomplete (settling leaves its lines unresolved)
    pts = logs.groupby(['game_id', 'team'])['PTS'].sum()
    bad = []
    for g in games.itertuples():
        for side in ('home', 'away'):
            got = pts.get((g.game_id, getattr(g, side)))
            if got is not None and got != getattr(g, f'{side}_score'):
                bad.append(f"{g.date:%d.%m} {g.away}@{g.home}: {side} players {got} vs score {getattr(g, f'{side}_score')}")
    out.append(Check('scores add up', 'warn', f"{len(bad)} team box scores don't add up to the score", bad)
               if bad else _ok('scores add up', "every team's player points add up to its score"))
    return out


def stats_freshness(checked_through: Optional[str], today_et: pd.Timestamp) -> Check:
    yesterday = (today_et - pd.Timedelta(days=1)).normalize()
    if checked_through is None:
        return Check('stats', 'fail', "no checked_through.txt: the scraper never completed a day")
    behind = (yesterday - pd.Timestamp(checked_through)).days
    if behind > 1:
        return Check('stats', 'warn', f"games stored through {checked_through}, {behind} days behind yesterday")
    return _ok('stats', f"games stored through {checked_through}")


# --- the Superbet lines and the schedule ---

def nights_with_games(known: pd.DataFrame, now: pd.Timestamp, nights: int) -> List[pd.Timestamp]:
    from tracking import _et_date
    started = known[pd.to_datetime(known['start_time'], utc=True) <= now]
    return sorted(_et_date(started['start_time']).unique())[-nights:]


def line_matching(props: pd.DataFrame, nights: List) -> Check:
    from tracking import _et_date
    night = _et_date(props['start_time'])
    rows = []
    for n in nights:
        part = props[night == n]
        if len(part):
            share = 100 * part['player_id_ESPN'].isna().mean()
            if share > UNMATCHED_MAX:
                names = sorted(part.loc[part['player_id_ESPN'].isna(), 'name'].unique())[:5]
                rows.append(f"{pd.Timestamp(n):%d.%m}: {share:.1f}% unmatched ({', '.join(names)})")
    dup = props.duplicated(['fetched_at', 'event_id', 'name_ESPN', 'bet_type', 'line']).sum()
    if dup:
        rows.append(f"{dup} lines saved twice in one fetch")
    return Check('lines matched', 'warn', f"{len(rows)} problems with the saved lines", rows) if rows else \
        _ok('lines matched', f"every saved line of {len(nights)} nights has its ESPN player, none twice")


def night_coverage(event_fetches: pd.DataFrame, known: pd.DataFrame, run_log: pd.DataFrame,
                   nights: List, now: pd.Timestamp) -> List[Check]:
    """Per night since the scheduled reads began: games with no read in their last hour (fail), games without
    a valid close (warn), and gaps in the schedule (warn), from tracking.collection_report. Only games that tipped
    off before `now` count (tonight's later games still have their last hour ahead)."""
    from tracking import COLLECTION_GAP, _et_date, collection_report
    if event_fetches.empty:
        return [Check('last hour', 'warn', "no scheduled reads recorded (superbet_event_fetches)")]
    first_read = _et_date(event_fetches['fetched_at']).min()
    known = known.assign(night=_et_date(known['start_time']), tip=pd.to_datetime(known['start_time'], utc=True))
    reads = event_fetches.assign(at=pd.to_datetime(event_fetches['fetched_at'], utc=True),
                                 tip=pd.to_datetime(event_fetches['start_time'], utc=True))
    reads = reads[reads['at'] < reads['tip']]
    lost, no_close, gaps = [], [], []
    for n in nights:
        if n < first_read:
            continue
        tonight = known[(known['night'] == n) & (known['tip'] <= now)]
        last_hour = reads[reads['event_id'].isin(tonight['event_id']) & (reads['tip'] - reads['at'] <= LAST_HOUR)]
        without = set(tonight['event_id']) - set(last_hour['event_id'])
        if without:
            lost.append(f"{pd.Timestamp(n):%d.%m}: {len(without)} of {len(tonight)} games had no read in their last hour")
        report = collection_report(event_fetches, known, run_log, tonight['tip'].max())
        if report and report['valid'] < report['games']:
            no_close.append(f"{pd.Timestamp(n):%d.%m}: {report['games'] - report['valid']} of {report['games']} "
                            f"games without a read in their last 10 min")
        for a, b in (report or {}).get('gaps', []):
            gaps.append(f"{pd.Timestamp(n):%d.%m}: nothing ran {a:%H:%M}-{b:%H:%M} UTC "
                        f"({(b - a).total_seconds() / 3600:.1f} h)")
    judged = len([n for n in nights if n >= first_read])
    return [
        Check('last hour', 'fail', f"{len(lost)} of {judged} nights lost last-hour reads", lost) if lost else
        _ok('last hour', f"every game of {judged} nights was read in its last hour"),
        Check('closing reads', 'warn', f"{len(no_close)} nights with games missing their close", no_close)
        if no_close else _ok('closing reads', f"every game of {judged} nights has its close"),
        Check('schedule gaps', 'warn', f"{len(gaps)} gaps over {COLLECTION_GAP.total_seconds() / 60:.0f} min "
                                       f"before tip-offs", gaps)
        if gaps else _ok('schedule gaps', "no gap in the scheduled reads before tip-offs"),
    ]


def void_rates(props: pd.DataFrame, logs: pd.DataFrame, games: pd.DataFrame, nights: List) -> Check:
    from tracking import _et_date, settle_props
    part = props[_et_date(props['start_time']).isin(nights)]
    if part.empty:
        return _ok('voids', "no lines to settle")
    settled = settle_props(part, logs, games)
    settled = settled[settled['status'].isin(['settled', 'void'])]
    if settled.empty:
        return _ok('voids', "nothing settled yet")
    rate = settled.groupby('game_date')['status'].apply(lambda s: 100 * (s == 'void').mean())
    median = rate.median()
    high = rate[(rate > VOID_RATE_MAX * median) & (rate > VOID_RATE_FLOOR)]
    if len(high):
        return Check('voids', 'warn', f"{len(high)} nights with unusually many void lines (median {median:.1f}%)",
                     [f"{pd.Timestamp(n):%d.%m}: {r:.1f}% void" for n, r in high.items()])
    return _ok('voids', f"void share per night normal (median {median:.1f}%)")


def calibration_age(path: str, last_settled: Optional[pd.Timestamp]) -> Check:
    if not os.path.exists(path):
        return Check('calibration', 'warn', f"no {path}: the identity calibration is used")
    with open(path, encoding='utf-8') as f:
        saved = json.load(f)
    through = saved.get('superbet_through')
    if last_settled is not None and through and (last_settled - pd.Timestamp(through)).days > 2:
        return Check('calibration', 'warn', f"fitted through {through}, {(last_settled - pd.Timestamp(through)).days} "
                                            f"nights behind the last settled one")
    return _ok('calibration', f"fitted through {through} ({saved.get('model_version')})")


# --- all of them ---

def keep_awake(settings: dict) -> Check:
    """The scheduled fetches' 'keep awake' switch: off, Windows sleeps when idle and the night's last hour is lost
    (13.11-3.12 it was off and most nights lost reads; 2.12 all 11 games)."""
    if not settings.get('enabled', True):
        return Check('keep awake', 'warn', "the scheduled fetches are switched off in the Data center")
    if not settings.get('keep_awake', True):
        return Check('keep awake', 'warn', "\"Keep the computer awake\" is off: Windows may sleep when idle "
                                           "and lose the night's last-hour reads (switch it on in the Data center)")
    return _ok('keep awake', "the scheduled fetches keep the computer awake")


def run(nights: int = 7, now: Optional[pd.Timestamp] = None) -> List[Check]:
    from daily_snapshot import RUN_LOG
    from espn_scraper import CURRENT_SEASON
    from espn_scraper.storage import (checked_through, load_games, load_player_gamelogs, load_snapshot,
                                      snapshot_exists)
    from models import CALIBRATION_FILE
    now = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz='UTC')
    games, logs = load_games([CURRENT_SEASON]), load_player_gamelogs([CURRENT_SEASON])
    checks = stored_games(games, logs)
    checks.append(stats_freshness(checked_through(CURRENT_SEASON), now.tz_convert('US/Eastern').tz_localize(None)))
    if not snapshot_exists('superbet_props'):
        return checks + [Check('lines matched', 'warn', "no Superbet lines saved yet")]
    props = load_snapshot('superbet_props', display_names=False)
    fetches = load_snapshot('superbet_event_fetches', display_names=False) \
        if snapshot_exists('superbet_event_fetches') else pd.DataFrame()
    known = pd.concat([props[['event_id', 'start_time']], fetches[['event_id', 'start_time']]
                       if len(fetches) else None]).dropna().drop_duplicates('event_id', keep='last')
    judged = nights_with_games(known, now, nights)
    run_log = pd.read_csv(RUN_LOG) if os.path.exists(RUN_LOG) else pd.DataFrame(
        columns=['started_at', 'job', 'command', 'exit_code', 'seconds', 'summary'])
    checks.append(line_matching(props, judged))
    checks += night_coverage(fetches, known, run_log, judged, now)
    import fetch_loop
    checks.append(keep_awake(fetch_loop.worker_settings()))
    from models import prepare_logs
    checks.append(void_rates(props, prepare_logs(logs), games, judged))
    stored = games['date'].max() if len(games) else None
    checks.append(calibration_age(CALIBRATION_FILE, stored))
    return checks


def report(checks: List[Check]) -> str:
    mark = {'ok': 'ok  ', 'warn': 'WARN', 'fail': 'FAIL'}
    lines = []
    for c in checks:
        lines.append(f"{mark[c.level]}  {c.name:<15} {c.text}")
        lines += [f"        {d}" for d in c.details[:10]]
        if len(c.details) > 10:
            lines.append(f"        ...and {len(c.details) - 10} more")
    return '\n'.join(lines)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--nights', type=int, default=7, help="how many of the latest nights to judge")
    args = parser.parse_args()
    os.chdir(ROOT)
    sys.stdout.reconfigure(errors='replace')
    result = run(args.nights)
    print(report(result))
    sys.exit(1 if any(c.level == 'fail' for c in result) else 0)
