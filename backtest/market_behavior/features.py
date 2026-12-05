"""The two candidate features, each from what was known before the record's decision only.

offer_exposure_prior: of the player's earlier qualifying games, the share in which Superbet offered him a PTS line in
the same decision window. A game qualifies when (a) the event was observed in its window (a confirming read, not
stale: a missing fetch is not a missing offer) and (b) the player was in the pool at that decision: he played in his
team's previous game (a box score of an earlier date) and RotoWire's version saved by then didn't list him as out.
RotoWire lists only starters and may-not-play players, so the pool can't be read from its page alone; when no
RotoWire version of that game was saved by the decision, membership is unknown and the game counts in exp_unknown,
not in the denominator. Fewer than exposure_min_den qualifying games: the feature is missing (never 0).

last_game_surprise: PTS_last − MIN_last × the per-minute rate from the games before that last game
(metrics.minutes_rate, the model's own estimator, the same rules for everyone). Minutes and shot-attempt deviations
are kept as diagnostics; they don't enter any model.
"""
from typing import Dict

import numpy as np
import pandas as pd

from metrics import REAL_GAME_TYPES, _is_starter, minutes_rate

from .cohort import lineups_at

OFFERED_NOT = ('withdrawn', 'not_offered_at_confirmation')


def _observed_events(events: pd.DataFrame) -> pd.DataFrame:
    """Events observed in their decision window (a fresh confirming read, the quote stream intact)."""
    ok = events['confirmed_at'].notna() & events['window_reason'].isna() & ~events['stream_broken'].astype(bool)
    return events[ok & events['home'].notna()]


def _rotowire_ids(rotowire: pd.DataFrame, logs: pd.DataFrame, nights) -> pd.DataFrame:
    """RotoWire rows of these nights with ESPN ids, each night resolved with the games before it only."""
    from name_resolver import NameResolver
    parts = []
    for night in sorted(set(nights)):
        rows = rotowire[rotowire['game_date_ts'] == pd.Timestamp(night)]
        before = logs[logs['Date'] < night]
        if rows.empty or before.empty:
            continue
        parts.append(NameResolver(before).add_ids(rows))
    return pd.concat(parts, ignore_index=True) if parts else rotowire.assign(player_id_ESPN=pd.Series(dtype=object))


def pools(events: pd.DataFrame, records: pd.DataFrame, logs: pd.DataFrame, rotowire: pd.DataFrame,
          cfg: Dict) -> pd.DataFrame:
    """Per observed event and team: night, the players who played the team's previous game (`played`), RotoWire's
    out players at the decision (`out`, None = no RotoWire version of the game by then) and Superbet's offered
    players (`offered`)."""
    ev = _observed_events(events)
    real = logs[logs['season_type'].isin(REAL_GAME_TYPES) & (logs['MIN'] > 0)]
    team_dates = {t: np.sort(g['Date'].unique()) for t, g in real.groupby('team')}
    played_on = {k: set(g['player_id_ESPN']) for k, g in real.groupby(['team', 'Date'])}
    rw = _rotowire_ids(rotowire, logs, ev['night'])
    offered = records[~records['state_reason'].isin(OFFERED_NOT) & records['player_id_ESPN'].notna()]
    offered = {e: set(int(p) for p in g['player_id_ESPN']) for e, g in offered.groupby('event_id')}
    rows = []
    for _, e in ev.iterrows():
        version = lineups_at(rw, e['night'], e['decision_at'])
        for team in (e['home'], e['away']):
            dates = team_dates.get(team, np.array([], dtype='datetime64[ns]'))
            earlier = dates[dates < np.datetime64(e['night'])]
            prev = pd.Timestamp(earlier[-1]) if len(earlier) else None
            played = played_on.get((team, prev), set()) if prev is not None else None
            listed = version[version['team'] == team] if len(version) else version
            out = None if listed is None or listed.empty else \
                set(listed.loc[listed['play_pct'] <= cfg['out_play_pct'], 'player_id_ESPN'].dropna().astype(int))
            rows.append({'event_id': e['event_id'], 'night': e['night'], 'team': team, 'played': played,
                         'out': out, 'offered': offered.get(e['event_id'], set())})
    return pd.DataFrame(rows, columns=['event_id', 'night', 'team', 'played', 'out', 'offered'])


def exposure(records: pd.DataFrame, pool: pd.DataFrame, logs: pd.DataFrame, cfg: Dict) -> pd.DataFrame:
    """exp_num, exp_den, exp_unknown, exp_unobserved (the team's earlier games not observed in the window),
    offer_exposure_prior and exp_missing for each record (on its index)."""
    out = []
    by_player = {p: g for p, g in logs.groupby('player_id_ESPN')}
    for _, r in records.iterrows():
        pid, night = r['player_id_ESPN'], r['night']
        num = den = unknown = 0
        team = None
        if pd.notna(pid):
            pid = int(pid)
            g = by_player.get(pid)
            before = g[g['Date'] < night] if g is not None else None
            team = before['team'].iloc[-1] if before is not None and len(before) else None
        if team is not None:
            earlier = pool[(pool['team'] == team) & (pool['night'] < night)]
            for _, e in earlier.iterrows():
                if e['played'] is None or pid not in e['played']:
                    continue                          # not in the pool (didn't play the team's previous game)
                if e['out'] is None:
                    unknown += 1
                    continue
                if pid in e['out']:
                    continue
                den += 1
                num += pid in e['offered']
        available = den >= cfg['exposure_min_den']
        out.append({'exp_team': team, 'exp_num': num, 'exp_den': den, 'exp_unknown': unknown,
                    'offer_exposure_prior': num / den if available else np.nan,
                    'exp_missing': 0 if available else 1})
    return pd.DataFrame(out, index=records.index)


def surprise(records: pd.DataFrame, logs: pd.DataFrame, season: int) -> pd.DataFrame:
    """last_game_surprise and its diagnostics for each record (on its index)."""
    real = logs[logs['season_type'].isin(REAL_GAME_TYPES) & (logs['MIN'] > 0)]
    by_player = {p: g for p, g in real.groupby('player_id_ESPN')}
    out = []
    for _, r in records.iterrows():
        row = {'last_game_date': pd.NaT, 'pts_last': np.nan, 'min_last': np.nan, 'fga_last': np.nan,
               'pts_per_min_prior': np.nan, 'last_game_surprise': np.nan, 'min_dev': np.nan, 'fga_dev': np.nan}
        g = by_player.get(int(r['player_id_ESPN'])) if pd.notna(r['player_id_ESPN']) else None
        if g is not None:
            before = g[g['Date'] < r['night']]
            this = before[before['season_id'] == season]
            if len(this):
                last = this.iloc[-1]
                prior = before[before['Date'] < last['Date']]
                pts = minutes_rate(prior, season, None, 'PTS')
                role = minutes_rate(prior, season, bool(_is_starter(pd.Series([last.get('starter')])).iloc[0]),
                                    'PTS') if 'starter' in prior else pts
                fga = minutes_rate(prior, season, None, 'FGA') if 'FGA' in prior else {'rate': np.nan}
                row.update(last_game_date=last['Date'], pts_last=float(last['PTS']), min_last=float(last['MIN']),
                           fga_last=float(last['FGA']) if 'FGA' in last else np.nan,
                           pts_per_min_prior=pts['rate'])
                if pd.notna(pts['rate']):
                    row['last_game_surprise'] = last['PTS'] - last['MIN'] * pts['rate']
                row['min_dev'] = last['MIN'] - role['proj min'] if pd.notna(role['proj min']) else np.nan
                row['fga_dev'] = last['FGA'] - last['MIN'] * fga['rate'] \
                    if 'FGA' in last and pd.notna(fga['rate']) else np.nan
        row['surprise_missing'] = int(pd.isna(row['last_game_surprise']))
        out.append(row)
    return pd.DataFrame(out, index=records.index)


def add(records: pd.DataFrame, events: pd.DataFrame, all_states: pd.DataFrame, logs: pd.DataFrame,
        rotowire: pd.DataFrame, cfg: Dict) -> pd.DataFrame:
    """records with both features, their missing flags, counts and diagnostics. all_states: every candidate line
    (cohort.build's records, before the cohort filter): what was offered in each observed event."""
    pool = pools(events, all_states, logs, rotowire, cfg)
    return pd.concat([records, exposure(records, pool, logs, cfg), surprise(records, logs, cfg['season'])], axis=1)
