"""Tonight's candidates, from the priced lines: the one selection pipeline behind every tier of dashboard v3.

select() takes models.price_props + reasons.flag_props rows (one per Superbet player line, its evaluated side chosen
by expected return) and returns every line with its tier, rank and, when it isn't a team's pick, why not. The tiers
are cut from this one result; no page selects on its own.

In order:
  1. gates; the first one a line fails is its `rejection`:
       game_started  its game has tipped off
       price         no evaluated side with odds and an expected return
       stale_odds    the odds are older than decisions.MAX_ODDS_AGE
       lineup        RotoWire doesn't list the team yet, or lists the player below 100% to play (out included)
       data_quality  no calibration for the current model, no team for the player, or a red flag
                     (reasons.flag_props: few games, preseason only, minutes...)
  2. duplicate       a player keeps only his line with the highest expected return
  3. qualification   decisions.qualifies: expected return after tax above 0 AND the edge clears the admitted
                     threshold (decisions.ADMITTED_THRESHOLD, tested on unseen nights). While no threshold is
                     admitted nothing qualifies; `ev_positive` still says which lines are above 0.
  4. team selection  one player prop per team, the same rule for every tier: the team's qualifying line with the
                     highest expected return, else its line closest to break-even after tax (highest margin pp).
                     The team's other lines are rejected as team_selection.
  5. rank            qualifies by expected return (high first); watchlist by distance to break-even (short first).
Ties break on event_id, player, stat. Raw winning chance is never a ranking key, and every comparison uses the
unrounded numbers of pricing_contract.

slate_state() sums the result up for the page: coverage (complete / partial / none) and how many qualify.
"""
from typing import Dict, Optional

import numpy as np
import pandas as pd

from decisions import ADMITTED_THRESHOLD, MAX_ODDS_AGE, play_chance, qualifies
from nba_core.pricing_contract import DECISION_PROFILE, from_priced_row

QUALIFIES, WATCHLIST, REJECTED = 'qualifies', 'watchlist', 'rejected'
GAME_STARTED, PRICE, STALE_ODDS, LINEUP, DATA_QUALITY, DUPLICATE, TEAM_SELECTION = (
    'game_started', 'price', 'stale_odds', 'lineup', 'data_quality', 'duplicate', 'team_selection')
REJECTIONS = (GAME_STARTED, PRICE, STALE_ODDS, LINEUP, DATA_QUALITY, DUPLICATE, TEAM_SELECTION)
COMPLETE, PARTIAL, NONE = 'complete', 'partial', 'none'
ORDER = ['event_id', 'player_id', 'bet_type']
ECONOMICS = ['p_win', 'p_push', 'p_lose', 'alpha', 'cost_profile', 'break_even_pct', 'margin_pp', 'ev_net_100']


def market_id(row) -> str:
    """The market's identity, the same whatever its line and odds: P:<event>:<player>:<stat>."""
    return f"P:{row['event_id']}:{row['player_id']}:{row['bet_type']}"


def _utc(when) -> pd.Timestamp:
    t = pd.Timestamp(when)
    return t.tz_localize('UTC') if t.tzinfo is None else t.tz_convert('UTC')


def _gate(row, now, odds_age, listed_teams, calibrated: bool):
    """(rejection, values) of the first gate the row fails, or (None, {})."""
    if pd.notna(row.get('start_time')) and _utc(row['start_time']) <= now:
        return GAME_STARTED, {}
    if not str(row.get('side') or '') or pd.isna(row.get('side odds')) or pd.isna(row.get('ev net 100')):
        return PRICE, {}
    if odds_age is not None and odds_age > MAX_ODDS_AGE:
        return STALE_ODDS, {'minutes': int(odds_age.total_seconds() // 60)}
    team = row.get('team')
    if listed_teams is not None and pd.notna(team) and team not in listed_teams:
        return LINEUP, {'why': 'no_lineup', 'team': str(team).upper()}
    chance = play_chance(str(row.get('RotoWire') or ''))
    if chance is not None and chance < 100:
        return LINEUP, {'why': 'may_not_play', 'role': row.get('RotoWire')}
    if not calibrated:
        return DATA_QUALITY, {'why': 'no_calibration'}
    if pd.isna(team):
        return DATA_QUALITY, {'why': 'no_team'}
    flag = str(row.get('red flag') or '')
    if flag:
        return DATA_QUALITY, {'why': 'red_flag', 'flag': flag}
    return None, {}


def select(priced: pd.DataFrame, now, odds_fetched_at=None, lineups: Optional[pd.DataFrame] = None,
           calibrated: bool = True, threshold: Optional[float] = ADMITTED_THRESHOLD,
           profile: str = DECISION_PROFILE) -> pd.DataFrame:
    """Every row of `priced` with: market_id, the pricing_contract numbers (ECONOMICS, unrounded), ev_positive,
    qualifies, rejection (None or one of REJECTIONS), rejection_values (what the page words it with), tier
    (QUALIFIES / WATCHLIST / REJECTED), rank (1.. within qualifies and watchlist, NA for rejected) and
    distance_pp (break-even − our chance, pp; > 0 = short of break-even).

    priced needs event_id, player_id, name, bet_type, team, side, side odds, p win %, p push %, ev net 100,
    edge net pp, red flag, RotoWire; start_time when tip-off should be checked. now: when it's judged;
    odds_fetched_at: the Superbet fetch the odds come from (None = not checked); lineups: RotoWire's rows (a
    'team' column; None = not checked); calibrated: a calibration is fitted for the current model."""
    columns = ['market_id', *ECONOMICS, 'ev_positive', 'qualifies', 'distance_pp', 'rejection', 'rejection_values',
               'tier', 'rank']
    if priced.empty:
        return priced.assign(**{c: pd.Series(dtype=object) for c in columns})
    now = _utc(now)
    odds_age = now - _utc(odds_fetched_at) if odds_fetched_at is not None else None
    listed = set(lineups['team']) if lineups is not None and len(lineups) else (None if lineups is None else set())
    out = priced.copy()
    out['market_id'] = [market_id(r) for _, r in out.iterrows()]
    money = [from_priced_row(r, profile) if str(r.get('side') or '') and pd.notna(r.get('side odds'))
             and pd.notna(r.get('p win %')) else dict.fromkeys(ECONOMICS, np.nan) for _, r in out.iterrows()]
    for c in ECONOMICS:
        out[c] = [m[c] for m in money]
    out['distance_pp'] = -out['margin_pp']
    gates = [_gate(r, now, odds_age, listed, calibrated) for _, r in out.iterrows()]
    out['rejection'] = pd.Series([g[0] for g in gates], index=out.index, dtype=object)
    out['rejection_values'] = pd.Series([g[1] for g in gates], index=out.index, dtype=object)

    # 2. a player's best line by expected return; ties on the stable order
    eligible = out[out['rejection'].isna()].sort_values(['ev_net_100', *ORDER], ascending=[False, True, True, True],
                                                        kind='stable')
    best_of_player = eligible.drop_duplicates('player_id')
    for i in eligible.index.difference(best_of_player.index):
        keep = best_of_player.loc[best_of_player['player_id'] == out.at[i, 'player_id']].iloc[0]
        out.at[i, 'rejection'] = DUPLICATE
        out.at[i, 'rejection_values'] = {'kept': keep['bet_type'], 'kept_market': keep['market_id']}

    # 3. qualification (unrounded, decisions' own rule)
    out['ev_positive'] = out['ev_net_100'] > 0
    out['qualifies'] = False
    alive = out['rejection'].isna()
    # only the decision profile's economics can qualify: analysis mode (no tax) ranks, never qualifies
    if alive.any() and profile == DECISION_PROFILE:
        out.loc[alive, 'qualifies'] = qualifies(out[alive], threshold).values

    # 4. one player prop per team
    alive = out[out['rejection'].isna()]
    picks = []
    for team, rows in alive.groupby('team', sort=False):
        good = rows[rows['qualifies']]
        if len(good):
            pick = good.sort_values(['ev_net_100', *ORDER], ascending=[False, True, True, True], kind='stable').index[0]
        else:
            pick = rows.sort_values(['margin_pp', *ORDER], ascending=[False, True, True, True], kind='stable').index[0]
        picks.append(pick)
        for i in rows.index.drop(pick):
            out.at[i, 'rejection'] = TEAM_SELECTION
            out.at[i, 'rejection_values'] = {'kept_name': out.at[pick, 'name'], 'kept': out.at[pick, 'bet_type'],
                                             'kept_market': out.at[pick, 'market_id']}

    # 5. tiers and ranks
    out['tier'] = REJECTED
    out.loc[picks, 'tier'] = np.where(out.loc[picks, 'qualifies'], QUALIFIES, WATCHLIST)
    out['rank'] = pd.array([pd.NA] * len(out), dtype='Int64')
    good = out[out['tier'] == QUALIFIES].sort_values(['ev_net_100', *ORDER], ascending=[False, True, True, True],
                                                     kind='stable')
    watch = out[out['tier'] == WATCHLIST].sort_values(['distance_pp', *ORDER], ascending=True, kind='stable')
    for part in (good, watch):
        out.loc[part.index, 'rank'] = range(1, len(part) + 1)
    return out


def tier(candidates: pd.DataFrame, name: str) -> pd.DataFrame:
    """One tier's rows in rank order."""
    return candidates[candidates['tier'] == name].sort_values('rank', kind='stable')


def rejection_counts(candidates: pd.DataFrame) -> Dict[str, int]:
    """How many lines each rejection removed, in pipeline order (every reason, 0 included)."""
    counts = candidates['rejection'].value_counts()
    return {r: int(counts.get(r, 0)) for r in REJECTIONS}


def slate_state(candidates: pd.DataFrame, now, calibrated: bool = True, stats_ok: bool = True,
                fetched: bool = True) -> Dict:
    """The night at a glance: {'coverage', 'games', 'evaluated', 'waiting' ({event_id: [rejections]}),
    'qualifying', 'watchlist', 'lines', 'rejected' (rejection_counts)}.

    A game that hasn't tipped off is evaluated when at least one of its lines got past the price, odds and lineup
    gates. coverage: NONE without a fetch, a calibration or current stats (nothing can be judged), COMPLETE when
    every game still to play is evaluated, PARTIAL otherwise. A 'no bet tonight' is final only under COMPLETE."""
    base = {'games': 0, 'evaluated': 0, 'waiting': {}, 'qualifying': 0, 'watchlist': 0, 'lines': len(candidates),
            'rejected': rejection_counts(candidates) if len(candidates) else dict.fromkeys(REJECTIONS, 0)}
    if not fetched or not calibrated or not stats_ok or candidates.empty:
        # 'odds': no Superbet fetch at all; 'lines': a fetch, but no lines saved for a slate still to play
        return base | {'coverage': NONE, 'missing': [k for k, ok in (('odds', fetched),
                                                                      ('lines', not fetched or not candidates.empty),
                                                                      ('calibration', calibrated),
                                                                      ('stats', stats_ok)) if not ok]}
    to_play = candidates[candidates['rejection'] != GAME_STARTED]
    blocking = {PRICE, STALE_ODDS, LINEUP}
    waiting = {}
    for event, rows in to_play.groupby('event_id', sort=False):
        if rows['rejection'].isin(blocking).all():
            waiting[event] = sorted(set(rows['rejection']))
    games = to_play['event_id'].nunique()
    coverage = COMPLETE if not waiting else PARTIAL if len(waiting) < games else NONE
    return base | {'coverage': coverage, 'games': games, 'evaluated': games - len(waiting), 'waiting': waiting,
                   'qualifying': int((candidates['tier'] == QUALIFIES).sum()),
                   'watchlist': int((candidates['tier'] == WATCHLIST).sum()), 'missing': []}
