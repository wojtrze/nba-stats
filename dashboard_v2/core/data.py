"""Cached data shared by every v2 page, so Overview, Props and Games price the same lines once.

The stored stats and Superbet's offers come from the old dashboard's loaders (same caches, same columns).
Superbet blocks frequent requests, so it's only contacted on demand (loaders.fetch_superbet, the Data center's
Fetch now and Save snapshot), and every fetch is saved; the pages read the newest one.
RotoWire comes from loaders.fetch_rotowire too (live at most every 30 minutes, saved whenever it changed).
"""
import logging
import os
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
import streamlit as st

from decisions import game_decisions
from espn_scraper import CURRENT_SEASON
from loaders import (cached_on, clear_rotowire, fetch_rotowire, filtered_logs, games, name_resolver, player_logs,
                     reload_superbet_snapshot, snapshot_history, superbet_offers)
from metrics import ACTIVE_PROFILE, absence_adjustments, absence_impact, reprice_net
from models import GAME_DEFAULTS, GAME_TYPES, calibration_status, game_ratings, price_games, price_props, top_up_logs
from reasons import flag_props
from tracking import PROP_KEY, closing_props, game_odds_movement, prop_movement, settle_props, settle_stars

log = logging.getLogger(__name__)

# what the pages are reading from each source: {'live', 'fetched_at', 'rows'}; read by the freshness strip.
# Module-level, so it survives reruns and page switches.
LAST_FETCH: Dict[str, Dict] = {}


def superbet() -> Dict:
    """loaders.superbet_offers (the newest saved fetch; never contacts Superbet), noting for the freshness strip
    when it was fetched."""
    offers = superbet_offers()
    LAST_FETCH['superbet'] = {'live': True, 'fetched_at': offers['fetched_at'], 'rows': len(offers['props'])}
    return offers


def rotowire() -> Dict:
    """loaders.fetch_rotowire (live at most every 30 minutes, saved when it changed; the latest saved version
    when RotoWire can't be read), noting for the freshness strip where the lineups came from."""
    fetched = fetch_rotowire()
    LAST_FETCH['rotowire'] = {'live': fetched['live'], 'fetched_at': fetched['fetched_at'],
                              'rows': len(fetched['lineups'])}
    return fetched


def props() -> pd.DataFrame:
    return superbet()['props']


def game_odds() -> pd.DataFrame:
    return superbet()['game_odds']


def lineups() -> pd.DataFrame:
    return rotowire()['lineups']


def clear_live():
    """Re-read the snapshots and fetch RotoWire again on the next page load. Superbet's last on-demand fetch is
    kept: the pages use it until a newer snapshot exists."""
    reload_superbet_snapshot()
    clear_rotowire()
    snapshot_history.clear()


def clear_stats():
    """Reload the stored stats after the scraper added games, and price tonight's lines again from them: the table's
    averages and hit rates would otherwise lag the charts and reasons (read fresh) for up to its 10-minute ttl."""
    player_logs.clear()
    games.clear()
    name_resolver.clear()
    _priced_props.clear()


@st.cache_data(show_spinner="Adjusting for tonight's absences...")
def _adjustments(part, players, out, stats):
    return absence_adjustments(part, players, out, stats)


@st.cache_data(ttl=600, show_spinner="Pricing today's lines...")
def _priced_props(seasons, season_types, props_, lineups_, odds) -> pd.DataFrame:
    g = games()
    g = g[g['season_id'].isin(seasons) & g['season_type'].isin(season_types)]
    # players with few games in the newest chosen season get their latest of the season before
    logs = top_up_logs(filtered_logs(list(seasons), list(season_types)), player_logs(), max(seasons),
                       props_['player_id_ESPN'].dropna().unique())
    table = price_props(props_, logs, lineups_, odds, g, adjust=_adjustments, history=player_logs())
    # 'red flag' (the ⚠️ warning, 0★) for lines with a reason to pass whatever the numbers say
    table = flag_props(prop_movement(snapshot_history('superbet_props'), table), logs, lineups_)
    # ESPN's "Bam Adebayo" reads better than Superbet's "Adebayo, Bam"; unmatched names stay as Superbet has them
    display = player_logs().groupby('player_id_ESPN')['player_display_name'].last()
    table['name'] = table['player_id'].map(display).fillna(table['name'])
    # the hit rate of the evaluated side, so one column answers "how often did this side win lately"
    over = table['side'] == 'Over'
    table['pick % L10'] = table['over % L10'].where(over, table['under % L10'])
    table['pick %'] = table['over %'].where(over, table['under %'])
    # how many saved fetches saw each line (a line move rests on them)
    history = snapshot_history('superbet_props')
    seen = history.groupby(PROP_KEY).size().rename('snapshots').reset_index() if len(history) else None
    table['snapshots'] = table.merge(seen, on=PROP_KEY, how='left')['snapshots'].values if seen is not None         else np.nan
    return table


def priced_props(seasons: List[int], season_types: List[str]) -> pd.DataFrame:
    """Every Superbet line priced with models.price_props (empty when Superbet has no props), under the cost
    profile chosen in the sidebar (core.state.cost_profile: the net columns are priced again, not the lines)."""
    from core.state import cost_profile
    if props().empty:
        return pd.DataFrame()
    table = _priced_props(tuple(seasons), tuple(season_types), props(), lineups(), game_odds())
    profile = cost_profile()
    return table if profile == ACTIVE_PROFILE else reprice_net(table, profile)


@cached_on('superbet_props', 'superbet_prop_quotes', 'superbet_event_fetches',
           spinner="Settling the rated lines of past nights...")
def shortlist_record() -> pd.DataFrame:
    """tracking.settle_stars of every saved fetch: each line's last fetch before tip-off with its stars and result,
    and its CLV where the scheduled fetches saw the close (fetch_loop's quotes); the Overview's record line and
    Results → Ratings read it."""
    closing = closing_props(snapshot_history('superbet_prop_quotes'), snapshot_history('superbet_event_fetches'))
    return settle_stars(snapshot_history('superbet_props'), player_logs(), games(), closing=closing)



@cached_on('superbet_props', spinner="Settling the saved lines...")
def settled_lines(seasons: tuple, season_types: tuple) -> pd.DataFrame:
    """core.analysis.settle_lines of every saved line (last fetch before tip-off), with the pre-game averages and
    spreads over the chosen seasons and game types: Results and the Props what-if's look-back read it."""
    from core.analysis import settle_lines
    return settle_lines(snapshot_history('superbet_props'), player_logs(), games(),
                        average_logs=filtered_logs(list(seasons), list(season_types)))


@cached_on('superbet_props', 'superbet_prop_quotes', stats=False, calibration=False)
def odds_paths():
    """whatif.odds_paths of every saved line: the what-if's history line reads it."""
    import whatif
    return whatif.odds_paths(snapshot_history('superbet_props'), snapshot_history('superbet_prop_quotes'))


@cached_on('superbet_props', spinner="Settling the saved lines...")
def settled_props() -> pd.DataFrame:
    """tracking.settle_props of every saved line (its first fetch before tip-off, with the last line before it);
    the Overview's streaks read it."""
    return settle_props(snapshot_history('superbet_props'), player_logs(), games())


def player_decisions(table: pd.DataFrame) -> Dict:
    """decisions.game_decisions of the priced lines: one decision for the players of each game ({event_id:
    decision}), judged now, with the newest Superbet fetch and RotoWire's lineups and their times."""
    if table.empty:
        return {}
    fetched = rotowire()
    lineups_ = fetched['lineups'].assign(fetched_at=fetched['fetched_at']) if len(fetched['lineups'])         else fetched['lineups']
    status = table['calibration'].iloc[0] if 'calibration' in table else calibration_status()
    return game_decisions(table, status, lineups_, superbet()['fetched_at'], pd.Timestamp.now(tz='UTC'))


def game_model(prior_games=GAME_DEFAULTS['prior_games'], regress=GAME_DEFAULTS['regress']) -> Dict:
    """models.game_ratings plus the logs the absence model uses (current and last season, real games)."""
    model = game_ratings(games(), CURRENT_SEASON, prior_games, regress)
    logs = player_logs()
    model['logs'] = logs[logs['season_id'].isin([CURRENT_SEASON - 1, CURRENT_SEASON])
                         & logs['season_type'].isin(GAME_TYPES)]
    return model


@st.cache_data(show_spinner=False)
def _impact(team, player_id, shrink, prior_games, regress):
    model = game_model(prior_games, regress)
    return absence_impact(model['games'], model['logs'], team, player_id, shrink)


@st.cache_data(ttl=600, show_spinner="Pricing today's games...")
def _priced_games(odds, lineups_, prior_games, regress, home_court, shrink, out_max, all_lines) -> List[Dict]:
    model = game_model(prior_games, regress)
    priced = price_games(odds, model['ratings'], lineups_, model['games'], model['logs'], home_court, shrink, out_max,
                         all_lines, impact=lambda t, p, s: _impact(t, p, s, prior_games, regress))
    history = snapshot_history('superbet_game_odds')
    for game in priced:
        game['edges'] = game_odds_movement(history, game['edges'])
    return priced


def priced_games(prior_games=GAME_DEFAULTS['prior_games'], regress=GAME_DEFAULTS['regress'],
                 home_court=GAME_DEFAULTS['home_court'], shrink=GAME_DEFAULTS['shrink'],
                 out_max=GAME_DEFAULTS['out_max'], all_lines=False) -> List[Dict]:
    """models.price_games for every Superbet game, with odds movement; [] when Superbet has no games."""
    if game_odds().empty:
        return []
    return _priced_games(game_odds(), lineups(), prior_games, regress, home_court, shrink, out_max, all_lines)


def news_tonight(night: Optional[str] = None) -> List[Dict]:
    """news.find_events and news.reactions of tonight (today's US/Eastern date, or `night`) from the saved RotoWire versions and
    the scheduled Superbet reads: one dict per event (its fields, then reactions' before / after / close / own /
    others / lines), newest news first. The Overview's news window reads it; nothing is fetched here."""
    # the date is fixed before the cache, so "tonight" moves on at midnight even when no new data came in
    night = pd.Timestamp(night) if night else pd.Timestamp.now(tz='US/Eastern').tz_localize(None).normalize()
    return _news_tonight(night)


@cached_on('rotowire_lineups', 'superbet_event_fetches', 'superbet_props', 'superbet_prop_quotes', calibration=False,
           spinner="Reading tonight's RotoWire news...")
def _news_tonight(night: pd.Timestamp) -> List[Dict]:
    import news
    rw = snapshot_history('rotowire_lineups')
    fetches = snapshot_history('superbet_event_fetches')
    if rw.empty or fetches.empty:
        return []
    rw = rw[pd.to_datetime(rw['game_date']) == night]
    tips = pd.to_datetime(fetches['start_time'], utc=True)
    fetches = fetches[news._night(tips) == night]
    if rw.empty or fetches.empty:
        return []
    logs = player_logs()
    logs = logs[logs['season_type'] != 'pre'].assign(Date=lambda x: pd.to_datetime(x['Date']))
    logs['player_id_ESPN'] = logs['player_id_ESPN'].astype('Int64')
    versions = news.lineup_versions(name_resolver().add_ids(rw))
    events = news.find_events(versions, news.regulars_by_night(logs, [night]))
    if events.empty:
        return []
    props_ = snapshot_history('superbet_props')
    ids = set(fetches['event_id'])
    quotes = snapshot_history('superbet_prop_quotes')
    offered = news.offers(props_[props_['event_id'].isin(ids)], quotes[quotes['event_id'].isin(ids)], fetches)
    offered = offered[offered['source'] == 'schedule'].copy()
    if offered.empty:
        return []
    offered['player_id_ESPN'] = news.player_ids(offered, props_, logs)
    team_of = logs.sort_values('Date').drop_duplicates('player_id_ESPN', keep='last') \
        .set_index('player_id_ESPN')['team'].to_dict()
    teams = props_.drop_duplicates('event_id', keep='last').set_index('event_id')[['home', 'away']]
    found = news.cases(events, offered, teams, team_of)
    return sorted([{**{k: v for k, v in e._asdict().items() if k != 'Index'}, **c} for e, c in found],
                  key=lambda x: x['seen_at'], reverse=True)


def news_record() -> Dict:
    """data/backtest/news_lag.json (backtest/news_lag.py's summary of H4), {} when it hasn't been written."""
    import json
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'data',
                        'backtest', 'news_lag.json')
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


@cached_on('rotowire_lineups', 'superbet_props', 'superbet_event_fetches', 'superbet_prop_quotes',
           calibration=False, spinner="Reading tonight's absences...")
def _absence_window(night, seasons: tuple, season_types: tuple, priced: pd.DataFrame) -> Dict:
    import absence_window
    import news
    rw = snapshot_history('rotowire_lineups')
    if rw.empty:
        return {'out': pd.DataFrame(), 'lines': pd.DataFrame()}
    rw = rw[pd.to_datetime(rw['game_date']) == night]
    versions = news.lineup_versions(name_resolver().add_ids(rw)) if len(rw) else {}
    if night not in versions:
        return {'out': pd.DataFrame(), 'lines': pd.DataFrame()}
    every = player_logs()
    every = every[every['season_type'] != 'pre'].assign(player_id_ESPN=lambda x: x['player_id_ESPN'].astype('Int64'))
    before = every[every['Date'] < night]
    out = absence_window.out_tonight(versions[night], before, night,
                                     news.regulars_by_night(every, [night]).get(night, set()))
    if out.empty or priced.empty:
        return {'out': out, 'lines': pd.DataFrame()}
    tonight = priced[news._night(pd.to_datetime(priced['start_time'], utc=True)) == night]
    # when each line was first offered tonight (the saved fetches and the schedule's quotes)
    props_ = snapshot_history('superbet_props')
    ids = set(tonight['event_id'])
    fetches = snapshot_history('superbet_event_fetches')
    quotes = snapshot_history('superbet_prop_quotes')
    offered = news.offers(props_[props_['event_id'].isin(ids)],
                          quotes[quotes['event_id'].isin(ids)] if len(quotes) else quotes,
                          fetches[fetches['event_id'].isin(ids)] if len(fetches) else fetches)
    first_seen = offered.groupby(['event_id', 'name_ESPN', 'bet_type'])['at'].min().to_dict() if len(offered) else {}
    # every stored season, as backtest/absence_shift judges the rule (the with/without needs games without him,
    # which the current season alone rarely has); seasons and season types only key the cache with the priced lines
    logs = before
    lines = absence_window.situations(tonight, logs, out, props_, first_seen)
    latest = versions[night][-1][1]
    gains = {int(o['player_id_ESPN']): absence_window.who_gains(o, latest, logs, tonight, out['player_id_ESPN'])
             for _, o in absence_window.fresh(out).iterrows()}
    return {'out': out, 'lines': lines, 'gains': gains}


def absence_window_tonight(seasons: List[int], season_types: List[str], priced: pd.DataFrame,
                           night: Optional[str] = None) -> Dict:
    """absence_window (H10) of tonight (today's US/Eastern date, or `night`): {'out': out_tonight's table, 'lines':
    situations' table, 'gains': {out player id: who_gains}}. The Overview's "Big chances vs Superbet" window reads it; nothing is fetched here."""
    night = pd.Timestamp(night) if night else pd.Timestamp.now(tz='US/Eastern').tz_localize(None).normalize()
    return _absence_window(night, tuple(seasons), tuple(season_types), priced)


def absence_record() -> Dict:
    """data/backtest/absence_shift.json (backtest/absence_shift.py's summary of H10), {} when it hasn't been written."""
    import json
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'data',
                        'backtest', 'absence_shift.json')
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def patterns_tonight(night: Optional[str] = None) -> pd.DataFrame:
    """time_patterns.detect (H11, H7, H8) over tonight's saved reads (today's US/Eastern date, or `night`): one
    row per signal, the backtest's own code path. The Props page's pattern cards read it; nothing is fetched."""
    night = pd.Timestamp(night) if night else pd.Timestamp.now(tz='US/Eastern').tz_localize(None).normalize()
    return _patterns_tonight(night)


@cached_on('superbet_props', 'superbet_prop_quotes', 'superbet_event_fetches', 'rotowire_lineups',
           calibration=False, spinner="Looking for patterns over time...")
def _patterns_tonight(night: pd.Timestamp) -> pd.DataFrame:
    import news
    import time_patterns
    props_ = snapshot_history('superbet_props')
    if props_.empty:
        return pd.DataFrame()
    fetches = snapshot_history('superbet_event_fetches')
    quotes = snapshot_history('superbet_prop_quotes')
    tips = pd.to_datetime(props_['start_time'], utc=True)
    ids = set(props_.loc[news._night(tips) == night, 'event_id'])
    if len(fetches):
        ids |= set(fetches.loc[news._night(pd.to_datetime(fetches['start_time'], utc=True)) == night, 'event_id'])
    if not ids:
        return pd.DataFrame()
    # the game logs exactly as backtest/time_patterns.load reads them (stored files as they are, All-Star games
    # included; not player_logs(), which keeps NBA teams only): the signals shown are then the ones the test counts
    from espn_scraper import SEASONS
    from espn_scraper.storage import load_player_gamelogs
    logs = load_player_gamelogs(sorted(SEASONS))
    logs = logs[logs['season_type'] != 'pre'].assign(Date=lambda x: pd.to_datetime(x['Date']))
    logs['player_id_ESPN'] = logs['player_id_ESPN'].astype('Int64')
    tonight = props_[props_['event_id'].isin(ids)]
    # H11 needs each player's earlier lines too
    players = set(pd.to_numeric(tonight['player_id_ESPN'], errors='coerce').dropna())
    snaps = props_[pd.to_numeric(props_['player_id_ESPN'], errors='coerce').isin(players)]
    snaps = snaps.assign(at=news._utc(snaps['fetched_at']), tip=news._utc(snaps['start_time']))
    snaps['night'] = news._night(snaps['tip'])
    snaps['player_id_ESPN'] = pd.to_numeric(snaps['player_id_ESPN'], errors='coerce').astype('Int64')
    before = logs[logs['Date'] < night]
    prev = before.groupby('player_id_ESPN')['Date'].max()
    # every night from his previous game on, the nights he had a line but didn't play included: H11 pairs each
    # line with the one before it (as the backtest does), so dropping those nights paired a game weeks ago with
    # tonight and showed signals the test never counts
    snaps = snaps[(snaps['night'] <= night) & (snaps['night'] >= snaps['player_id_ESPN'].map(prev))]
    # the reads of those previous games too: H11's previous line is the last one offered before that game
    # (detect takes it from `offered`), so with tonight's reads alone it was never found and H11 never showed
    read = ids | set(snaps['event_id'])
    offered = news.offers(props_[props_['event_id'].isin(read)],
                          quotes[quotes['event_id'].isin(read)] if len(quotes) else quotes,
                          fetches[fetches['event_id'].isin(read)] if len(fetches) else fetches)
    if offered.empty:
        return pd.DataFrame()
    offered['player_id_ESPN'] = news.player_ids(offered, props_, logs)
    offered['night'] = news._night(offered['tip'])
    rw = snapshot_history('rotowire_lineups')
    rw = rw[pd.to_datetime(rw['game_date']) == night] if len(rw) else rw
    versions = news.lineup_versions(name_resolver().add_ids(rw)) if len(rw) else {}
    teams = tonight[['event_id', 'home', 'away']].drop_duplicates('event_id')
    found = time_patterns.detect(offered, snaps, logs, versions, teams)
    # tonight's signals only (H7 would also look at the earlier games' reads)
    return found[found['event_id'].isin(ids)].reset_index(drop=True) if len(found) else found


def patterns_record() -> Dict:
    """data/backtest/time_patterns.json (backtest/time_patterns.py's summary), {} when it hasn't been written."""
    import json
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'data',
                        'backtest', 'time_patterns.json')
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}
