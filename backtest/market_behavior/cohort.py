"""The cohort: Superbet PTS lines as they could be seen at each game's decision moment, one record per game ×
player × market × horizon, with every candidate that didn't make it kept and its reason named.

How the offer at a moment is rebuilt (nothing is guessed, nothing later is used):

- A *read* of an event is a complete observation of it: superbet_fetcher.fetch_event gets the whole event in one
  request. From the first superbet_event_fetches row on (2026-11-01), every read has one such row (n_props 0 = read,
  nothing offered) and the offer comes from the change-only superbet_prop_quotes stream (empty odds = withdrawn).
  Before that the only evidence of a read is the event's rows in a full superbet_props snapshot; an event missing
  from a snapshot is unknown, not unoffered. The two streams are never mixed: dashboard fetches write snapshots
  but no quotes, so a quote "unchanged" after such a fetch could hide a move and back.
- The confirming read of an event is its latest read with fetched_at + read_allowance ≤ decision_at, no older than
  max_confirmation_age. The state is the one at that read; last_change_at (the quote row's time) is kept apart from
  confirmed_at (the read's time).
- Over and under always come from one row: one read, one line. Superbet offers one PTS line per player; a read
  with more than one is excluded (there's no main-line flag to choose by).
"""
from typing import Dict, Optional

import numpy as np
import pandas as pd

from nightly import et_night

KEY = ['event_id', 'name_ESPN']
# why a candidate line is not in the cohort; None = in it
EXCLUSIONS = ['event_teams_unknown', 'not_regular_season', 'start_time_changed', 'no_read_before_decision',
              'stale_confirmation',
              'quote_without_read', 'not_offered_at_confirmation', 'withdrawn', 'multiple_lines_no_main_flag',
              'incomplete_pair', 'not_half_line', 'player_unresolved', 'duplicate_player']


def _ts(values) -> pd.Series:
    """UTC timestamps, keeping a Series' index."""
    return pd.to_datetime(values if isinstance(values, pd.Series) else pd.Series(values), utc=True)


def events_table(props: pd.DataFrame, event_fetches: pd.DataFrame) -> pd.DataFrame:
    """One row per Superbet event: event_id, start_time (UTC), home, away (None when no snapshot names them), night
    (US-Eastern date) and start_times (how many different tip-off times the saved reads gave it). An event whose
    tip-off moved is left out of the cohort (start_time_changed): which time a decision could have used depends on
    when it was read, and none had moved by Dec 5."""
    parts = [props[['event_id', 'start_time', 'fetched_at']]]
    if len(event_fetches):
        parts.append(event_fetches[['event_id', 'start_time', 'fetched_at']])
    seen = pd.concat(parts, ignore_index=True).dropna(subset=['start_time'])
    seen = seen.assign(at=_ts(seen['fetched_at'])).sort_values(['at', 'event_id'], kind='stable')
    ev = seen.drop_duplicates('event_id', keep='last')[['event_id', 'start_time']]
    ev['start_times'] = ev['event_id'].map(seen.assign(t=_ts(seen['start_time'])).groupby('event_id')['t'].nunique())
    teams = props.drop_duplicates('event_id')[['event_id', 'home', 'away']]
    ev = ev.merge(teams, on='event_id', how='left')
    ev['start_time'] = _ts(ev['start_time'])
    ev['night'] = et_night(ev['start_time'])
    return ev.sort_values(['start_time', 'event_id'], kind='stable').reset_index(drop=True)


def _logged_seconds(stamps: pd.Series, run_log: Optional[pd.DataFrame], tolerance_s: float) -> pd.Series:
    """Per read stamp: the longest duration of a run_log row (a Superbet fetch: jobs quotes, snapshot, fetch) that
    started within tolerance_s of it; NaN when no row matches."""
    if run_log is None or run_log.empty:
        return pd.Series(np.nan, index=stamps.index, dtype=float)
    rl = run_log[run_log['job'].isin(['quotes', 'snapshot', 'fetch'])]
    started = (_ts(rl['started_at']) - pd.Timestamp(0, tz='UTC')).dt.total_seconds().values
    seconds = pd.to_numeric(rl['seconds'], errors='coerce').values
    unique = stamps.drop_duplicates()
    found = {}
    for t in unique:
        near = np.abs(started - t.timestamp()) <= tolerance_s
        if near.any():
            found[t] = float(np.nanmax(seconds[near]))
    return pd.Series([found.get(t, np.nan) for t in stamps], index=stamps.index, dtype=float)


def reads_table(props: pd.DataFrame, event_fetches: pd.DataFrame, run_log: Optional[pd.DataFrame] = None,
                read_allowance_min: float = 5, log_match_s: float = 0,
                require_logged: bool = False) -> pd.DataFrame:
    """Every complete read of an event: event_id, fetched_at (UTC), source ('quotes' from superbet_event_fetches,
    'snapshot' from a superbet_props fetch before the quote stream began), logged_s and available_at.

    fetched_at is when the run started. A read counts as available at fetched_at + read_allowance_min, or later when
    data/run_log.csv says the run that started then (within log_match_s) took longer: a run the computer slept
    through (on 4.12 a T-60 slot logged 15.5 h) may have read Superbet long after its stamp. With require_logged
    (v2), a scheduled read (the quote stream) with no log row at all is never available (available_at NaT): a run
    killed before it logged could have read at any time. Snapshot reads before Nov 1 often have no row (scheduled daily_snapshot runs weren't
    logged); they keep the allowance and are counted in the report."""
    parts = []
    start = _ts(event_fetches['fetched_at']).min() if len(event_fetches) else None
    if len(event_fetches):
        parts.append(event_fetches[['event_id', 'fetched_at']].assign(source='quotes'))
    snap = props[['event_id', 'fetched_at']].drop_duplicates()
    if start is not None:
        snap = snap[(_ts(snap['fetched_at']) < start).values]
    parts.append(snap.assign(source='snapshot'))
    reads = pd.concat(parts, ignore_index=True)
    reads['fetched_at'] = _ts(reads['fetched_at'])
    reads = reads.drop_duplicates(['event_id', 'fetched_at']).sort_values(['event_id', 'fetched_at'],
                                                                          kind='stable').reset_index(drop=True)
    reads['logged_s'] = _logged_seconds(reads['fetched_at'], run_log, log_match_s)
    wait = np.fmax(reads['logged_s'].fillna(0).values, 60 * read_allowance_min)
    reads['available_at'] = reads['fetched_at'] + pd.to_timedelta(wait, unit='s')
    reads['unlogged'] = require_logged & (reads['source'] == 'quotes') & reads['logged_s'].isna()
    reads.loc[reads['unlogged'], 'available_at'] = pd.NaT
    return reads


def decision_at(start_time: pd.Series, cfg: Dict) -> pd.Series:
    """The nominal decision moment: tip-off − horizon + read allowance."""
    return start_time - pd.Timedelta(minutes=cfg['horizon_min'] - cfg['read_allowance_min'])


def confirm(events: pd.DataFrame, reads: pd.DataFrame, cfg: Dict) -> pd.DataFrame:
    """events with decision_at, the confirming read (confirmed_at, source, age_min) and window_reason: None when
    the event was observed in the decision window, else start_time_changed / no_read_before_decision /
    stale_confirmation.

    decision_at is anchored at the T-60 slot: a slot starts when the loop gets to it, so its stamp can be a few
    seconds after tip − 60. The earliest read stamped from tip − horizon to slot_tolerance_min after it, and
    available by nominal + slot_tolerance_min, sets the event's decision at the moment it became available (never
    earlier than nominal: a read stamped right at tip − horizon keeps it); every input is then cut at that moment."""
    nominal = decision_at(events['start_time'], cfg)
    ev = events.assign(nominal_decision_at=nominal)
    tol = pd.Timedelta(minutes=cfg.get('slot_tolerance_min', 0))
    r = reads.merge(ev[['event_id', 'nominal_decision_at', 'start_time']], on='event_id')
    r['slot_at'] = r['start_time'] - pd.Timedelta(minutes=cfg['horizon_min'])
    slot = r[(r['fetched_at'] >= r['slot_at']) & (r['fetched_at'] <= r['slot_at'] + tol)
             & (r['available_at'] <= r['nominal_decision_at'] + tol)]
    moved = slot.groupby('event_id', as_index=False)['available_at'].min().rename(columns={'available_at': 'moved'})
    ev = ev.merge(moved, on='event_id', how='left')
    later = ev['moved'].notna() & (ev['moved'] > ev['nominal_decision_at'])
    ev['decision_at'] = _ts(ev['moved'].where(later, ev['nominal_decision_at']))
    ev = ev.drop(columns='moved')
    r = reads.merge(ev[['event_id', 'decision_at']], on='event_id')
    # reads stamped early enough that a long or unlogged run kept from being available by then (for the report)
    late = r[(r['fetched_at'] + pd.Timedelta(minutes=cfg['read_allowance_min']) <= r['decision_at'])
             & ~(r['available_at'] <= r['decision_at'])]
    r = r[r['available_at'] <= r['decision_at']].sort_values(['event_id', 'fetched_at'], kind='stable')
    last = r.drop_duplicates('event_id', keep='last')[['event_id', 'fetched_at', 'source', 'logged_s']] \
        .rename(columns={'fetched_at': 'confirmed_at', 'logged_s': 'confirmed_logged_s'})
    ev = ev.merge(last, on='event_id', how='left')
    ev['late_reads'] = ev['event_id'].map(late.groupby('event_id').size()).fillna(0).astype(int)
    ev['decision_moved_s'] = (ev['decision_at'] - ev['nominal_decision_at']).dt.total_seconds()
    ev['age_min'] = (ev['decision_at'] - ev['confirmed_at']).dt.total_seconds() / 60
    ev['window_reason'] = np.where(ev['start_times'] > 1, 'start_time_changed',
                                   np.where(ev['confirmed_at'].isna(), 'no_read_before_decision',
                                            np.where(ev['age_min'] > cfg['max_confirmation_age_min'],
                                                     'stale_confirmation', None)))
    ev['window_reason'] = ev['window_reason'].where(ev['window_reason'].notna(), None)
    return ev


def quotes_without_read(quotes: pd.DataFrame, event_fetches: pd.DataFrame) -> set:
    """Events with a quote row at a time the event has no superbet_event_fetches row: the change stream can't be
    trusted for them (save_quotes writes both in one go; a mismatch means a write was cut short)."""
    if quotes.empty:
        return set()
    q = quotes[['event_id', 'fetched_at']].drop_duplicates()
    known = set(zip(event_fetches['event_id'], event_fetches['fetched_at']))
    return {e for e, t in zip(q['event_id'], q['fetched_at']) if (e, t) not in known}


def _state_rows(rows: pd.DataFrame, at_col: str) -> pd.DataFrame:
    """Per (event, player): the row of the last time the key appears (rows already cut at the confirming read).
    n_rows = distinct (line, odds) at that time: a saved row repeated is one observation, > 1 = several lines (or
    prices) in one read."""
    rows = rows.drop_duplicates(KEY + [at_col, 'line', 'over_odds', 'under_odds'])
    rows = rows.sort_values(['event_id', 'name_ESPN', at_col, 'line'], kind='stable')
    last_at = rows.groupby(KEY)[at_col].transform('max')
    at_last = rows[rows[at_col] == last_at]
    n = at_last.groupby(KEY)['line'].transform('size')
    return at_last.assign(n_rows=n.values).drop_duplicates(KEY, keep='first')


def offer_states(events: pd.DataFrame, props: pd.DataFrame, quotes: pd.DataFrame, event_fetches: pd.DataFrame,
                 market: str = 'PTS') -> pd.DataFrame:
    """One row per (event, player) whose `market` line was seen by the event's confirming read or before it:
    line, over_odds, under_odds, last_change_at, confirmed_at, source and state_reason (None = an active pair at the
    confirming read). events: confirm() output; events without a confirming read get no rows."""
    ev = events.dropna(subset=['confirmed_at'])[['event_id', 'confirmed_at', 'source']]
    out = []
    # quote stream: the last quote of each key at or before the read
    q = quotes[quotes['bet_type'] == market].copy()
    if len(q):
        q['at'] = _ts(q['fetched_at'])
        q = q.merge(ev[ev['source'] == 'quotes'], on='event_id')
        q = q[q['at'] <= q['confirmed_at']]
        if len(q):
            s = _state_rows(q, 'at')
            gone = s['over_odds'].isna() & s['under_odds'].isna()
            s['state_reason'] = np.where(s['n_rows'] > 1, 'multiple_lines_no_main_flag',
                                         np.where(gone, 'withdrawn', None))
            out.append(s.assign(last_change_at=s['at']))
    # snapshots: the rows of the read itself; a player seen earlier but not in it is no longer offered
    p = props[props['bet_type'] == market].copy()
    if len(p):
        p['at'] = _ts(p['fetched_at'])
        p = p.merge(ev[ev['source'] == 'snapshot'], on='event_id')
        p = p[p['at'] <= p['confirmed_at']]
        if len(p):
            s = _state_rows(p, 'at')
            current = s['at'] == s['confirmed_at']
            # when the price last changed: the first snapshot of the uninterrupted run with this line and odds
            changed = []
            for (e, n), g in p.sort_values('at').groupby(KEY):
                g = g[g['at'] <= g['confirmed_at'].iloc[0]]
                sig = list(zip(g['line'], g['over_odds'], g['under_odds']))
                i = len(sig) - 1
                while i > 0 and sig[i - 1] == sig[-1]:
                    i -= 1
                changed.append((e, n, g['at'].iloc[i]))
            ch = pd.DataFrame(changed, columns=KEY + ['last_change_at'])
            s = s.merge(ch, on=KEY, how='left')
            s['state_reason'] = np.where(~current, 'not_offered_at_confirmation',
                                         np.where(s['n_rows'] > 1, 'multiple_lines_no_main_flag', None))
            out.append(s)
    cols = KEY + ['line', 'over_odds', 'under_odds', 'last_change_at', 'confirmed_at', 'source', 'state_reason']
    if not out:
        return pd.DataFrame(columns=cols)
    st = pd.concat(out, ignore_index=True)[cols]
    st['state_reason'] = st['state_reason'].where(st['state_reason'].notna(), None)
    # an active pair needs both prices from this one row, above 1, on a half line
    bad_pair = st['state_reason'].isna() & ~((st['over_odds'] > 1) & (st['under_odds'] > 1))
    st.loc[bad_pair, 'state_reason'] = 'incomplete_pair'
    not_half = st['state_reason'].isna() & ((st['line'] % 1) != 0.5)
    st.loc[not_half, 'state_reason'] = 'not_half_line'
    return st.sort_values(KEY, kind='stable').reset_index(drop=True)


def game_ids(events: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """events with game_id and season_type from games.csv (same ET date and teams); a game not stored yet keeps
    game_id 'ev<event_id>' and season_type None (it will be pending)."""
    g = games.assign(night=pd.to_datetime(games['date']).dt.normalize())[['night', 'home', 'away', 'game_id',
                                                                          'season_type']]
    g = g.drop_duplicates(['night', 'home', 'away'])
    ev = events.merge(g, on=['night', 'home', 'away'], how='left')
    ev['game_id'] = ev['game_id'].astype(object).where(ev['game_id'].notna(),
                                                       'ev' + ev['event_id'].astype(str))
    ev['game_id'] = ev['game_id'].astype(str)
    ev['season_type'] = ev['season_type'].where(ev['season_type'].notna(), None)
    return ev


def resolve_players(st: pd.DataFrame, logs: pd.DataFrame, names: Dict[str, str]) -> pd.Series:
    """ESPN ids of the state rows (name, home, away, night), each night with a resolver built from the games
    before it only, so a later game (a trade, a debut) can't change an earlier record."""
    from name_resolver import NameResolver
    ids = pd.Series([None] * len(st), index=st.index, dtype=object)
    for night, rows in st.groupby('night'):
        before = logs[logs['Date'] < night]
        if before.empty:
            continue
        resolver = NameResolver(before)
        named = rows.assign(name=rows['name_ESPN'].map(names).fillna(rows['name_ESPN']))
        ids.loc[rows.index] = resolver.add_ids(named, team_cols=('home', 'away'))['player_id_ESPN'].values
    return ids


def build(props: pd.DataFrame, quotes: pd.DataFrame, event_fetches: pd.DataFrame, logs: pd.DataFrame,
          games: pd.DataFrame, cfg: Dict, run_log: Optional[pd.DataFrame] = None) -> Dict[str, pd.DataFrame]:
    """{'events': confirm() + game ids, 'records': every candidate line with exclusion_reason (None = in the
    cohort)}. logs: prepare_logs output; games: games.csv rows."""
    market = cfg['market']
    reads = reads_table(props, event_fetches, run_log, cfg['read_allowance_min'], cfg.get('log_match_s', 0),
                        cfg.get('require_logged_reads', False) and run_log is not None)
    events = game_ids(confirm(events_table(props, event_fetches), reads, cfg), games)
    broken = quotes_without_read(quotes, event_fetches)
    events['stream_broken'] = events['event_id'].isin(broken) & (events['source'] == 'quotes')
    st = offer_states(events, props, quotes, event_fetches, market)
    st = st.merge(events[['event_id', 'start_time', 'night', 'home', 'away', 'decision_at', 'age_min', 'game_id',
                          'season_type', 'window_reason', 'stream_broken']], on='event_id', how='left')
    names = props.drop_duplicates('name_ESPN').set_index('name_ESPN')['name'].to_dict() if 'name' in props else {}
    st['bet_type'] = market
    st['horizon'] = cfg['horizon']
    st['player_id_ESPN'] = resolve_players(st, logs, names) if len(st) else pd.Series(dtype=object)
    st['name'] = st['name_ESPN'].map(names).fillna(st['name_ESPN'])

    reason = pd.Series([None] * len(st), index=st.index, dtype=object)

    def mark(cond, why):
        free = reason.isna() & cond
        reason[free] = why
    mark(st['home'].isna() | st['away'].isna(), 'event_teams_unknown')
    mark(st['season_type'].notna() & (st['season_type'] != cfg['season_type']), 'not_regular_season')
    free = reason.isna() & st['window_reason'].notna()             # no read at all leaves no state to mark
    reason[free] = st.loc[free, 'window_reason']
    mark(st['stream_broken'].astype(bool), 'quote_without_read')
    free = reason.isna() & st['state_reason'].notna()
    reason[free] = st.loc[free, 'state_reason']
    mark(st['player_id_ESPN'].isna(), 'player_unresolved')
    # one observation per game × player × market × horizon (two Superbet names for one player: the first by name)
    ok = reason.isna()
    dup = st[ok].sort_values(['game_id', 'player_id_ESPN', 'name_ESPN'], kind='stable') \
        .duplicated(['game_id', 'player_id_ESPN', 'bet_type', 'horizon'])
    mark(st.index.isin(dup[dup].index), 'duplicate_player')
    st['exclusion_reason'] = reason
    st['player_id_ESPN'] = pd.to_numeric(st['player_id_ESPN'], errors='coerce').astype('Int64')
    st['p_market_over'] = np.where(st['exclusion_reason'].isna(),
                                   (1 / st['over_odds']) / (1 / st['over_odds'] + 1 / st['under_odds']), np.nan)
    return {'events': events, 'records': st.sort_values(['start_time', 'event_id', 'name_ESPN'],
                                                        kind='stable').reset_index(drop=True)}


def label(records: pd.DataFrame, logs: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """records with status (settled / void / pending / unresolved, tracking.settle_props's one rule set), actual
    and over_won (1 / 0 for a settled line, NaN otherwise: void, pending and unresolved are never losses)."""
    from tracking import settle_props
    if records.empty:
        return records.assign(status=pd.Series(dtype=object), actual=np.nan, over_won=np.nan)
    bets = records.assign(pick='Over', fetched_at=records['confirmed_at'].dt.strftime('%Y-%m-%dT%H:%M:%SZ'),
                          start_time=records['start_time'].dt.strftime('%Y-%m-%dT%H:%M:%SZ'),
                          player_id_ESPN=records['player_id_ESPN'].astype(object)) \
        [['fetched_at', 'event_id', 'name', 'name_ESPN', 'home', 'away', 'bet_type', 'line', 'start_time',
          'over_odds', 'under_odds', 'player_id_ESPN', 'pick']].reset_index(drop=True)
    settled = settle_props(bets, logs, games, bets=bets)
    out = records.reset_index(drop=True).copy()
    out['status'] = settled['status'].values
    out['actual'] = pd.to_numeric(settled['actual'], errors='coerce').values
    res = settled['result'].values
    out['over_won'] = np.where(out['status'] == 'settled', np.where(res == 'win', 1.0, np.where(res == 'loss', 0.0,
                                                                                                 np.nan)), np.nan)
    return out


def lineups_at(rotowire: pd.DataFrame, night, at) -> pd.DataFrame:
    """The last RotoWire version of that night saved at or before `at` (empty when none). RotoWire is saved when it
    changes, so a version holds until the next one."""
    if rotowire.empty:
        return rotowire
    rows = rotowire[(rotowire['game_date_ts'] == pd.Timestamp(night)) & (rotowire['fetched_ts'] <= at)]
    return rows[rows['fetched_ts'] == rows['fetched_ts'].max()] if len(rows) else rows


def prepare_rotowire(rotowire: pd.DataFrame) -> pd.DataFrame:
    if rotowire.empty:
        return rotowire.assign(game_date_ts=pd.Series(dtype='datetime64[ns]'),
                               fetched_ts=pd.Series(dtype='datetime64[ns, UTC]'))
    return rotowire.assign(game_date_ts=pd.to_datetime(rotowire['game_date']).values,
                           fetched_ts=_ts(rotowire['fetched_at']))


def funnel(events: pd.DataFrame, records: pd.DataFrame) -> Dict[str, Optional[int]]:
    """How many games and lines are left at each step (for the report)."""
    ev = events[events['start_time'] < records['start_time'].max() + pd.Timedelta(days=1)] if len(records) else events
    return {'events': int(len(ev)),
            'events_with_read_before_decision': int(ev['confirmed_at'].notna().sum()),
            'events_with_a_read_held_back_by_a_long_or_unlogged_run': int((ev['late_reads'] > 0).sum()),
            'events_whose_decision_moved_with_a_late_slot_stamp': int((ev['decision_moved_s'] > 0).sum()),
            'fresh_confirming_reads_without_a_run_log_row (snapshots before Nov 1)':
                int((ev['window_reason'].isna() & ev['confirmed_at'].notna() & ev['confirmed_logged_s'].isna()).sum()),
            'events_fresh': int((ev['confirmed_at'].notna() & ev['window_reason'].isna()).sum()),
            'nights_fresh': int(ev.loc[ev['window_reason'].isna() & ev['confirmed_at'].notna(), 'night'].nunique()),
            'candidate_lines': int(len(records)),
            'cohort_lines': int(records['exclusion_reason'].isna().sum())}
