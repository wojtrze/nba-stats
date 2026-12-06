"""dashboard v3's data, cached for Streamlit: tonight's evaluation, the reasons behind each pick and the game markets.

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
    result = evaluate_tonight(priced, pd.Timestamp(now), odds_fetched_at=offers['fetched_at'] if len(priced) else None,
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
