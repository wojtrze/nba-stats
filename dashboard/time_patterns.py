"""The time patterns H11, H7 and H8 of docs/hipotezy_wyceny.md ("Wzorce w czasie"): how Superbet's lines move from
night to night and within a night. Pure functions with explicit inputs (no Streamlit), shared by
backtest/time_patterns.py and, later, the app.

  H11 = P1, line chasing: his previous game ended at least CHASE_MISS_SD sd from Superbet's previous line, and
      tonight's line moved the same way by more than our projection did: (Δline − Δproj_avg) ≥ CHASE_MOVE_SD sd,
      both changes between the first recorded reads of the two lines. Side: against the chase.
  H7 = P3a, early lines: a line first seen more than EARLY_HOURS before tip-off, on a side stat (not MAIN_STATS) or
      for a bench player per RotoWire at that read. Signal when our edge at that read is ≥ 0. Side: ours.
  H8 = P3b, a move with no news: between two consecutive scheduled reads the line changes, or its margin-free
      chance moves by at least MOVE_PP, and RotoWire changed no player's status on either team from QUIET before
      the earlier read to the later one. Side: against the move, at the later read's odds.

Every function returns rows in backtest/mispricing_eval's outputs format (night, at, event_id, name_ESPN,
player_id_ESPN, hypothesis, bet_type, line, side, odds, over_odds, under_odds, clears) plus what explains the signal.
clears is always True: the test takes every such side, with no threshold of its own (as H4). Nothing saved after
a row's `at` is read, and never tonight's result.
"""
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from metrics import no_vig

MAIN_STATS = ('PTS', 'REB', 'AST', 'ARP')
CHASE_MISS_SD = 1.5
CHASE_MOVE_SD = 0.5
EARLY_HOURS = 6
MOVE_PP = 3.0
QUIET = pd.Timedelta(minutes=60)
# a RotoWire version older than this at the later read says nothing about the window (news.MAX_VERSION_GAP)
STALE = pd.Timedelta(hours=2)
LIVE = 'recorded_live'


def over_chance(over_odds: float, under_odds: float) -> float:
    return float(no_vig(over_odds, under_odds)[0])


def _row(hypothesis: str, quote, night, player_id, side: str, **extra) -> Dict:
    return {'night': night, 'at': quote['at'], 'event_id': quote['event_id'], 'name_ESPN': quote['name_ESPN'],
            'player_id_ESPN': player_id, 'hypothesis': hypothesis, 'bet_type': quote['bet_type'],
            'line': float(quote['line']), 'side': side,
            'odds': float(quote['over_odds'] if side == 'Over' else quote['under_odds']),
            'over_odds': float(quote['over_odds']), 'under_odds': float(quote['under_odds']),
            'p_book': over_chance(quote['over_odds'], quote['under_odds']) if side == 'Over'
            else 1 - over_chance(quote['over_odds'], quote['under_odds']),
            'clears': True, **extra}


# --- H11: line chasing ---

def chase_side(prev_line: float, prev_actual: float, prev_first: float, prev_proj: float, line: float,
               proj: float, sd: float) -> Optional[Dict]:
    """H11's side for one line, or None. prev_line: Superbet's last line before his previous game, prev_actual his
    result in it; prev_first / prev_proj and line / proj: the line and our projection (proj_avg) at the first
    recorded read of the previous and of tonight's line; sd: his sd of the stat (at least 1)."""
    if any(pd.isna(v) for v in (prev_line, prev_actual, prev_first, prev_proj, line, proj)) or not sd > 0:
        return None
    miss = (prev_actual - prev_line) / sd
    if abs(miss) < CHASE_MISS_SD:
        return None
    push = np.sign(miss) * ((line - prev_first) - (proj - prev_proj)) / sd
    if push < CHASE_MOVE_SD:
        return None
    return {'side': 'Under' if miss > 0 else 'Over', 'miss_sd': float(miss), 'push_sd': float(push)}


def first_live(snapshots: pd.DataFrame) -> pd.DataFrame:
    """Each line's first live-recorded read (prediction_origin LIVE, before tip-off) per game: event_id, name_ESPN,
    bet_type, night, at, line, proj_avg, model_version. snapshots: superbet_props with at, tip and night."""
    s = snapshots[(snapshots['prediction_origin'] == LIVE) & (snapshots['at'] < snapshots['tip'])]
    s = s.dropna(subset=['line', 'proj_avg']).sort_values('at')
    return s.drop_duplicates(['event_id', 'name_ESPN', 'bet_type'])[
        ['event_id', 'name_ESPN', 'player_id_ESPN', 'bet_type', 'night', 'at', 'line', 'proj_avg', 'model_version']]


def chase_signals(firsts: pd.DataFrame, last_lines: pd.DataFrame, offered: pd.DataFrame,
                  games_of: Dict, stat_values) -> List[Dict]:
    """H11 over every line with a first live read. firsts: first_live(); last_lines: each line's last offered line
    before tip-off (event_id, name_ESPN, bet_type, last_line); offered: every read (news.offers, with night and
    player_id_ESPN); games_of: {player_id: his games, oldest first}; stat_values(games, stat) → a Series.
    The previous line counts only when it was his previous game, with the same model version on both reads. The
    signal is at tonight's first live read, at its odds."""
    f = firsts.dropna(subset=['player_id_ESPN']).merge(last_lines, on=['event_id', 'name_ESPN', 'bet_type'],
                                                       how='left')
    by_line = {k: g.sort_values('night') for k, g in f.groupby(['player_id_ESPN', 'bet_type'])}
    quote_at = offered.set_index(['event_id', 'name_ESPN', 'bet_type', 'at'])
    rows = []
    for (pid, stat), lines in by_line.items():
        games = games_of.get(pid)
        if games is None or len(lines) < 2:
            continue
        for prev, now in zip(lines.itertuples(), lines.iloc[1:].itertuples()):
            before = games[games['Date'] < now.night]
            if before.empty or before['Date'].iloc[-1] != prev.night or prev.model_version != now.model_version:
                continue
            values = stat_values(before, stat)
            if values is None:
                continue
            sd = stint_sd(values, before)
            got = chase_side(prev.last_line, values.iloc[-1], prev.line, prev.proj_avg, now.line, now.proj_avg, sd)
            key = (now.event_id, now.name_ESPN, stat, now.at)
            if got is None or key not in quote_at.index:
                continue
            quote = quote_at.loc[key]
            quote = (quote.iloc[-1] if isinstance(quote, pd.DataFrame) else quote).to_dict()
            quote.update(event_id=now.event_id, name_ESPN=now.name_ESPN, bet_type=stat, at=now.at)
            rows.append(_row('H11', quote, now.night, pid, got['side'], miss_sd=got['miss_sd'],
                             push_sd=got['push_sd'], prev_line=float(prev.last_line),
                             prev_actual=float(values.iloc[-1]), prev_first=float(prev.line), first=float(now.line),
                             d_proj=float(now.proj_avg - prev.proj_avg), sd=float(sd), prev_night=prev.night))
    return rows


def stint_sd(values: pd.Series, games: pd.DataFrame) -> float:
    """The sd of the values over his games since he last joined his current team (as reasons.current_stint), at
    least 1."""
    if 'team' in games and len(games):
        other = np.flatnonzero(games['team'].values != games['team'].values[-1])
        values = values.iloc[other[-1] + 1:] if len(other) else values
    sd = values.std() if len(values) >= 2 else np.nan
    return max(float(sd), 1.0) if pd.notna(sd) else 1.0


# --- H7: early lines ---

def early_signals(offered: pd.DataFrame, snapshots: pd.DataFrame, role_at) -> List[Dict]:
    """H7 over every line: its first read (offered: news.offers with night and player_id_ESPN) more than
    EARLY_HOURS before tip-off, on a side stat or for a bench player (role_at(night, event_id,
    player_id, at) → RotoWire's 'starter' / 'bench' / None as of `at`; with no version only side stats qualify),
    when a live snapshot at that same read and line (snapshots: superbet_props with at) gives our pick an edge
    (edge_pp) ≥ 0. The signal is that read's, on our pick."""
    first = offered.dropna(subset=['player_id_ESPN']).sort_values('at').drop_duplicates(
        ['event_id', 'name_ESPN', 'bet_type'])
    first = first[first['tip'] - first['at'] > pd.Timedelta(hours=EARLY_HOURS)]
    live = snapshots[snapshots['prediction_origin'] == LIVE][['event_id', 'name_ESPN', 'bet_type', 'at', 'line',
                                                                'pick', 'edge_pp']]
    live = live.drop_duplicates(['event_id', 'name_ESPN', 'bet_type', 'at'], keep='last')
    m = first.merge(live, on=['event_id', 'name_ESPN', 'bet_type', 'at', 'line'], how='inner')
    m = m[(m['edge_pp'] >= 0) & m['pick'].isin(['Over', 'Under'])]
    rows = []
    for q in m.to_dict('records'):
        side_stat = q['bet_type'] not in MAIN_STATS
        role = None if side_stat else role_at(q['night'], q['event_id'], q['player_id_ESPN'], q['at'])
        if side_stat or role == 'bench':
            rows.append(_row('H7', q, q['night'], q['player_id_ESPN'], q['pick'], edge_pp=float(q['edge_pp']),
                             why='side stat' if side_stat else 'bench',
                             hours=(q['tip'] - q['at']) / pd.Timedelta(hours=1)))
    return rows


def moved_toward(rows: pd.DataFrame, offered: pd.DataFrame) -> pd.Series:
    """For each signal, whether Superbet moved its line toward the signal's side by the last read before tip-off
    (as mispricing_eval.combo_drift): 1 when another line moved the side's way (up for Over, down for Under) or,
    at the same line, the side's margin-free chance rose; 0 the other way; NaN when nothing moved or the line
    wasn't offered at the end."""
    last = offered.sort_values('at').drop_duplicates(['event_id', 'name_ESPN', 'bet_type'], keep='last')
    m = rows.merge(last[['event_id', 'name_ESPN', 'bet_type', 'line', 'over_odds', 'under_odds']],
                   on=['event_id', 'name_ESPN', 'bet_type'], how='left', suffixes=('', ' end'))
    sign = np.where(m['side'] == 'Over', 1.0, -1.0)
    p_end = np.array([over_chance(o, u) if pd.notna(o) and pd.notna(u) else np.nan
                      for o, u in zip(m['over_odds end'], m['under_odds end'])])
    p_now = np.array([over_chance(o, u) for o, u in zip(m['over_odds'], m['under_odds'])])
    same = (m['line end'] == m['line']).values
    move = np.where(same, sign * (p_end - p_now), sign * (m['line end'] - m['line']).values)
    out = np.where(np.isnan(move) | (np.abs(move) < 1e-9), np.nan, (move > 0).astype(float))
    return pd.Series(out, index=rows.index)


# --- H8: a move with no news ---

def _team_status(version: pd.DataFrame, teams) -> Optional[frozenset]:
    """Each listed player's (team, player, role, play_pct) on the teams; None when a team isn't listed."""
    v = version[version['team'].isin(teams)]
    if set(v['team']) != set(teams):
        return None
    who = v['player_id_ESPN'].astype(str).where(v['player_id_ESPN'].notna(), v['name'].astype(str))
    return frozenset(zip(v['team'], who, v['role'].astype(str), pd.to_numeric(v['play_pct'], errors='coerce')))


def quiet(versions: List, teams, start, end) -> Optional[bool]:
    """Whether RotoWire changed no player's status on the teams (listed or not, role, play_pct) between `start` and
    `end`: True or False; None when it can't tell (no version saved by `start`, the last one by `end` older than
    STALE at `end`, or a team not listed). versions: news.lineup_versions()[night]."""
    upto = [(saved, v) for saved, v in versions if saved <= end]
    base = [i for i, (saved, _) in enumerate(upto) if saved <= start]
    if not base or end - upto[-1][0] > STALE:
        return None
    states = [_team_status(v, teams) for _, v in upto[base[-1]:]]
    if any(s is None for s in states):
        return None
    return len(set(states)) == 1


def move_side(prev: Dict, cur: Dict) -> Optional[str]:
    """The side against a move between two reads of a line: Under after the line went up or, at the same line, its
    Over chance rose by MOVE_PP or more; Over after the opposite; None for a smaller move."""
    if cur['line'] != prev['line']:
        return 'Under' if cur['line'] > prev['line'] else 'Over'
    d = 100 * (over_chance(cur['over_odds'], cur['under_odds']) - over_chance(prev['over_odds'], prev['under_odds']))
    if abs(d) < MOVE_PP:
        return None
    return 'Under' if d > 0 else 'Over'


def quiet_move_signals(offered: pd.DataFrame, versions: Dict, teams_of: Dict) -> List[Dict]:
    """H8 over the schedule's reads (offered with source 'schedule', night and player_id_ESPN): each line present at
    two consecutive reads of its game that moved (move_side), while quiet() from QUIET before the earlier read to
    the later one. teams_of: {event_id: (home, away)} as RotoWire names them. The signal is at the later read."""
    s = offered[offered['source'] == 'schedule'].dropna(subset=['player_id_ESPN'])
    rows = []
    for event, game in s.groupby('event_id'):
        reads = sorted(game['at'].unique())
        teams = teams_of.get(event)
        if teams is None or len(reads) < 2:
            continue
        night = game['night'].iloc[0]
        at_read = {at: g.drop_duplicates(['name_ESPN', 'bet_type'], keep='last').set_index(['name_ESPN', 'bet_type'])
                   for at, g in game.groupby('at')}
        for prev_at, at in zip(reads, reads[1:]):
            a, b = at_read[prev_at], at_read[at]
            calm = 'unknown yet'
            for key in b.index.intersection(a.index):
                side = move_side(a.loc[key], b.loc[key])
                if side is None:
                    continue
                if calm == 'unknown yet':
                    calm = quiet(versions.get(night, []), teams, pd.Timestamp(prev_at) - QUIET, pd.Timestamp(at))
                if calm is not True:
                    break
                q = b.loc[key].to_dict() | {'name_ESPN': key[0], 'bet_type': key[1], 'at': at, 'event_id': event}
                rows.append(_row('H8', q, night, q['player_id_ESPN'], side, prev_at=prev_at,
                                 prev_line=float(a.loc[key, 'line']),
                                 prev_over=over_chance(a.loc[key, 'over_odds'], a.loc[key, 'under_odds'])))
    return rows


# --- all three, as the backtest and the app run them ---

def team_before(games_of: Dict, pid, night) -> Optional[str]:
    """His team in his last game before the night."""
    games = games_of.get(pid)
    if games is None:
        return None
    before = games[games['Date'] < night]
    return before['team'].iloc[-1] if len(before) and 'team' in before else None


def detect(offered: pd.DataFrame, snapshots: pd.DataFrame, logs: pd.DataFrame, versions: Dict,
           teams: pd.DataFrame) -> pd.DataFrame:
    """H11, H7 and H8 over the given reads. offered: news.offers with night and player_id_ESPN; snapshots:
    superbet_props with at, tip, night and player_id_ESPN (for H11 also the previous nights the lines need);
    logs: every player's games (Date parsed); versions: news.lineup_versions; teams: event_id, home, away."""
    from mispricing import stat_values
    from news import rotowire_role
    games_of = {pid: g.sort_values('Date') for pid, g in logs.groupby('player_id_ESPN')}
    last = offered.sort_values('at').drop_duplicates(['event_id', 'name_ESPN', 'bet_type'], keep='last')
    last_lines = last[['event_id', 'name_ESPN', 'bet_type', 'line']].rename(columns={'line': 'last_line'})
    rows = chase_signals(first_live(snapshots), last_lines, offered, games_of, stat_values)

    def role_at(night, event, pid, at):
        return rotowire_role(versions, night, team_before(games_of, pid, night), pid, at)
    rows += early_signals(offered, snapshots, role_at)
    teams_of = {e: (h, a) for e, h, a in teams[['event_id', 'home', 'away']].itertuples(index=False)}
    rows += quiet_move_signals(offered, versions, teams_of)
    out = pd.DataFrame(rows)
    return out.astype({'player_id_ESPN': 'Int64'}) if len(out) else out
