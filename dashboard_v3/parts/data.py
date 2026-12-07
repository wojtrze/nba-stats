"""dashboard v3's data, cached for Streamlit: tonight's evaluation, the reasons behind each pick, the game markets
and, looking back, the settled picks, placed bets and every line (nba_core.review).

The sources are the same loaders both older dashboards read (the newest saved Superbet fetch, RotoWire live at most
every 30 minutes, the stored stats); the pricing is nba_core.tonight.price_tonight, the one v2 uses too. v3 uses
the current season and the default game types (no scope picker on a daily page).
"""
from datetime import datetime, timezone
from typing import Dict, List

import pandas as pd
import streamlit as st

from espn_scraper import CURRENT_SEASON
from espn_scraper.storage import checked_through
from loaders import fetch_rotowire, filtered_logs, games, player_logs, snapshot_history, superbet_offers
from metrics import absence_adjustments, absence_impact, reprice_net
from models import (DEFAULT_SEASON_TYPES, GAME_DEFAULTS, GAME_TYPES, calibration_id, game_ratings, load_calibration,
                    price_games, top_up_logs)
from nightly import MODEL_VERSION

from nba_core import snapshots
from nba_core.pricing_contract import DECISION_PROFILE
from nba_core.tonight import evaluate_tonight, price_tonight

SEASONS = [CURRENT_SEASON]
TYPES = list(DEFAULT_SEASON_TYPES)


def _adjustments(part, players, out, stats):
    return absence_adjustments(part, players, out, stats)


@st.cache_data(ttl=600, show_spinner="Pricing tonight's lines...")
def _priced(props: pd.DataFrame, lineups: pd.DataFrame, odds: pd.DataFrame) -> pd.DataFrame:
    g = games()
    g = g[g['season_id'].isin(SEASONS) & g['season_type'].isin(TYPES)]
    return price_tonight(props, lineups, odds, g, filtered_logs(SEASONS, TYPES), player_logs(), max(SEASONS),
                         snapshot_history('superbet_props'), adjust=_adjustments)


def sources() -> Dict:
    """The newest Superbet fetch and RotoWire read: {'offers', 'rotowire'}."""
    return {'offers': superbet_offers(), 'rotowire': fetch_rotowire()}


def tonight(profile: str = DECISION_PROFILE, now=None) -> Dict:
    """nba_core.tonight.evaluate_tonight on the newest fetch, plus 'priced' (every priced line) and 'offers'.
    Under DECISION_PROFILE the evaluations are saved (snapshots.write_evaluations: only new ones)."""
    now = now or datetime.now(timezone.utc)
    src = sources()
    offers, roto = src['offers'], src['rotowire']
    priced = _priced(offers['props'], roto['lineups'], offers['game_odds']) if len(offers['props']) \
        else pd.DataFrame()
    if len(priced) and profile != DECISION_PROFILE:
        priced = reprice_net(priced, profile)
    # a fetch with no lines for the slate yet is still a fetch, and the model's calibration doesn't need lines:
    # without lines both come from their sources, as on Data & system (with lines, the lines' own calibration)
    from models import calibration_status
    result = evaluate_tonight(priced, pd.Timestamp(now), odds_fetched_at=offers['fetched_at'],
                              calibration_status=None if len(priced) else calibration_status(),
                              lineups=roto['lineups'], lineup_fetched_at=roto['fetched_at'],
                              stats_through=checked_through(CURRENT_SEASON),
                              versions={'model_version': MODEL_VERSION, 'calibration_id': calibration_id()},
                              profile=profile)
    if profile == DECISION_PROFILE and len(result['records']):
        snapshots.write_evaluations(result['records'])
    return result | {'priced': priced, 'offers': offers, 'rotowire': roto}


def history(night: str) -> Dict[str, pd.DataFrame]:
    """The night's saved evaluations, every review and the placed bets."""
    from bets import load_bets
    return {'evaluations': snapshots.load(snapshots.EVALUATIONS, night), 'reviews': snapshots.load(snapshots.REVIEWS),
            'bets': load_bets()}


@st.cache_data(show_spinner=False, max_entries=256)
def pick_reasons(evaluation_id: str, lang: str, _row: Dict, _lineups: pd.DataFrame, odds_at, lineup_at) -> List[Dict]:
    """reasons.prop_reasons of one priced line (its row from price_tonight), cached by its evaluation."""
    from reasons import offer_context, prop_reasons
    pid = _row['player_id']
    logs = filtered_logs(SEASONS, TYPES)
    every = player_logs()
    own = top_up_logs(logs[logs['player_id_ESPN'] == pid], every, max(SEASONS), [pid]).sort_values('Date')
    names = logs.groupby('player_id_ESPN')['player_display_name'].last()
    bet = offer_context(pd.Series(_row), own, logs, _lineups, names, odds_at, lineup_at, coef=load_calibration())
    against = every[(every['player_id_ESPN'] == pid) & every['season_type'].isin(TYPES)
                    & (every['OPP'].str.lower() == str(_row.get('opp') or ''))]
    return prop_reasons(bet, own, against, lang)


@st.cache_data(show_spinner=False)
def _game_model(prior_games: float, regress: float) -> Dict:
    model = game_ratings(games(), CURRENT_SEASON, prior_games, regress)
    logs = player_logs()
    model['logs'] = logs[logs['season_id'].isin([CURRENT_SEASON - 1, CURRENT_SEASON])
                         & logs['season_type'].isin(GAME_TYPES)]
    return model


@st.cache_data(ttl=600, show_spinner="Pricing tonight's games...")
def _game_markets(odds: pd.DataFrame, lineups: pd.DataFrame) -> List[Dict]:
    model = _game_model(GAME_DEFAULTS['prior_games'], GAME_DEFAULTS['regress'])
    return price_games(odds, model['ratings'], lineups, model['games'], model['logs'], GAME_DEFAULTS['home_court'],
                       GAME_DEFAULTS['shrink'], GAME_DEFAULTS['out_max'], False,
                       impact=lambda team, p, s: absence_impact(model['games'], model['logs'], team, p, s))


def game_markets(odds: pd.DataFrame, lineups: pd.DataFrame) -> List[Dict]:
    """models.price_games of the newest fetch's main lines: shown for reference (the game model isn't admitted)."""
    return _game_markets(odds, lineups) if len(odds) else []


def player_games(player_id) -> pd.DataFrame:
    """The games a line of this player is priced from (the season, topped up from last season when short), oldest
    first: what the distribution, the what-if and the history use."""
    logs = filtered_logs(SEASONS, TYPES)
    return top_up_logs(logs[logs['player_id_ESPN'] == player_id], player_logs(), max(SEASONS), [player_id]) \
        .sort_values('Date')


@st.cache_data(ttl=600, show_spinner=False)
def lineup_scenarios(evaluation_id: str, _row: Dict, out_now: tuple, top: int = 8) -> pd.DataFrame:
    """whatif.single_absences for the team's rotation (the `top` players by minutes): the line priced again as if
    each one also sat, at the current line and odds. Cached by the evaluation."""
    from metrics import team_rotation
    from whatif import single_absences
    logs = filtered_logs(SEASONS, TYPES)
    row = pd.Series(_row)
    mates = [m for m in team_rotation(logs, row['team']).index[:top] if m != row['player_id']]
    values = player_games(row['player_id'])[row['bet_type']]
    names = logs.groupby('player_id_ESPN')['player_display_name'].last()
    table = single_absences(row, values, logs, list(out_now), mates, load_calibration(), row['cost profile'])
    return table.assign(name=table['teammate_id'].map(names))


def out_tonight(lineups: pd.DataFrame, team: str) -> tuple:
    """The team's players RotoWire lists as out tonight (models.rotowire_team)."""
    from metrics import rotowire_team
    return tuple(rotowire_team(lineups, team)['out']) if len(lineups) else ()


# --- looking back (the Review page and Home's last-night line): nba_core.review on the stored data ---

from loaders import cached_on  # noqa: E402


@cached_on('superbet_props', spinner="Settling the season's lines...")
def season_lines() -> pd.DataFrame:
    """Every saved line as of its last fetch before tip-off, settled (tracking.settle_stars), with the model
    version that priced it and that quote's odds: the model-wide record."""
    from tracking import settle_stars
    return settle_stars(snapshot_history('superbet_props'), player_logs(), games(),
                        carry=('model_version', 'over_odds', 'under_odds'))


def settled_nights(now=None) -> List[str]:
    """The ET nights (YYYY-MM-DD) with settled lines, newest first."""
    lines = season_lines()
    if lines.empty:
        return []
    done = lines[lines['status'] == 'settled']
    return sorted({d.strftime('%Y-%m-%d') for d in done['game_date']}, reverse=True)


@cached_on('superbet_props', 'v3_evaluations', calibration=False, spinner="Settling the picks...")
def _picks_settled() -> pd.DataFrame:
    from nba_core.review import picks_at_tip, settle_picks
    picks = picks_at_tip(snapshots.load(snapshots.EVALUATIONS))
    return settle_picks(picks, player_logs(), games(), snapshot_history('superbet_props'))


def picks_settled(night: str = None) -> pd.DataFrame:
    """v3's live team picks settled (nba_core.review.settle_picks): every night, or one."""
    out = _picks_settled()
    return out[out['night'] == night] if night and len(out) else out


def placed_settled(night: str) -> pd.DataFrame:
    """The user's placed prop bets of the night, settled at the price taken."""
    from bets import load_bets
    from nba_core.review import settle_placed
    return settle_placed(load_bets(), player_logs(), games(), snapshot_history('superbet_props'), night)


def night_lines(night: str) -> pd.DataFrame:
    """Every line of the night (season_lines), the model-wide record of that night."""
    lines = season_lines()
    return lines[lines['game_date'].dt.strftime('%Y-%m-%d') == night] if len(lines) else lines


def night_points(night: str) -> pd.DataFrame:
    """Projected vs actual of the night, one point per player-stat (nightly.night_props via the shared
    night_view.night_data, the same lines v2's Previous night shows)."""
    from night_view import night_data
    from nba_core.review import projected_vs_actual
    props = night_data([night])[0]
    return projected_vs_actual(props)


# --- data & system: what the sources are, the scheduled fetches, clearing the caches after a run ---

def clear_live():
    """Read the snapshots again and RotoWire live on the next run (after a fetch or a snapshot run)."""
    from loaders import clear_rotowire, reload_superbet_snapshot
    reload_superbet_snapshot()
    clear_rotowire()
    snapshot_history.clear()
    _priced.clear()
    from dashboard_v3.lab import data as lab_data      # the Lab pages keep their own pricing cache
    lab_data.clear_live()


def clear_stats():
    """Read the stored stats again after the scraper added games, and price tonight from them."""
    from loaders import name_resolver
    player_logs.clear()
    games.clear()
    name_resolver.clear()
    _priced.clear()
    _game_model.clear()                  # the game ratings are built from the games and logs too
    _game_markets.clear()
    from dashboard_v3.lab import data as lab_data
    lab_data.clear_stats()


def schedule() -> Dict:
    """The scheduled fetches: {'enabled', 'running', 'next', 'skipped', 'blocked_until', ...fetch_worker.status()}."""
    import fetch_loop
    import superbet_fetcher
    from http_polite import blocked_until
    from nba_core import fetch_worker
    s = fetch_worker.status()
    return s | {'enabled': fetch_loop.worker_settings()['enabled'], 'blocked_until': blocked_until(superbet_fetcher.HOST)}


def system_status(now=None) -> Dict:
    """{'sources' (snapshots.sources_status), 'calibrated', 'schedule'}: the Data & system page and Home's line."""
    from models import FITTED, calibration_status
    now = now or datetime.now(timezone.utc)
    src = sources()
    sources_now = snapshots.sources_status(now, odds_fetched_at=src['offers']['fetched_at'],
                                           lineup_fetched_at=src['rotowire']['fetched_at'],
                                           stats_through=checked_through(CURRENT_SEASON))
    return {'sources': sources_now, 'calibrated': calibration_status() == FITTED, 'schedule': schedule(),
            'offers': src['offers'], 'rotowire': src['rotowire']}
