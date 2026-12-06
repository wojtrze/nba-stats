"""Tonight, assembled without Streamlit: the priced lines both dashboards show, and v3's evaluation of them.

price_tonight() is the pricing v2's Props / Overview used (moved here from dashboard_v2/core/data.py, which now
calls it inside its cache): price_props on the newest Superbet fetch, red flags, ESPN display names, the evaluated
side's hit rates and how many fetches saw each line.

evaluate_tonight() is everything dashboard v3's Home needs from those lines in one result: the candidates
(selection.select), their evaluation records (snapshots.evaluation_records), the slate's state
(selection.slate_state) and each source's freshness (snapshots.sources_status). Writing the records is the
caller's choice (snapshots.write_evaluations), so this stays free of side effects and testable.
"""
from typing import Callable, Dict, Optional

import numpy as np
import pandas as pd

from models import FITTED, price_props, top_up_logs
from reasons import flag_props
from tracking import PROP_KEY, prop_movement

from nba_core import selection as sel
from nba_core import snapshots as snap
from nba_core.pricing_contract import DECISION_PROFILE


def price_tonight(props: pd.DataFrame, lineups: pd.DataFrame, game_odds: pd.DataFrame, games: pd.DataFrame,
                  scope_logs: pd.DataFrame, every_log: pd.DataFrame, newest_season: int,
                  prop_history: pd.DataFrame, adjust: Optional[Callable] = None) -> pd.DataFrame:
    """Every Superbet line of the newest fetch priced (models.price_props) and flagged (reasons.flag_props).
    games: games.csv rows in the chosen seasons and game types; scope_logs: player logs of the same scope; every_log:
    every stored game (the projection's history, the top-up and the display names); prop_history: every saved
    superbet_props row (line movement and how many fetches saw a line); adjust: absence_adjustments or a cached
    version of it."""
    # players with few games in the newest chosen season get their latest of the season before
    logs = top_up_logs(scope_logs, every_log, newest_season, props['player_id_ESPN'].dropna().unique())
    kwargs = {'adjust': adjust} if adjust is not None else {}
    table = price_props(props, logs, lineups, game_odds, games, history=every_log, **kwargs)
    # 'red flag' (the ⚠️ warning, 0★) for lines with a reason to pass whatever the numbers say
    table = flag_props(prop_movement(prop_history, table), logs, lineups)
    # ESPN's "Bam Adebayo" reads better than Superbet's "Adebayo, Bam"; unmatched names stay as Superbet has them
    display = every_log.groupby('player_id_ESPN')['player_display_name'].last()
    table['name'] = table['player_id'].map(display).fillna(table['name'])
    # the hit rate of the evaluated side, so one column answers "how often did this side win lately"
    over = table['side'] == 'Over'
    table['pick % L10'] = table['over % L10'].where(over, table['under % L10'])
    table['pick %'] = table['over %'].where(over, table['under %'])
    # how many saved fetches saw each line (a line move rests on them)
    seen = prop_history.groupby(PROP_KEY).size().rename('snapshots').reset_index() if len(prop_history) else None
    table['snapshots'] = table.merge(seen, on=PROP_KEY, how='left')['snapshots'].values if seen is not None \
        else np.nan
    return table


def next_night(priced: pd.DataFrame, now) -> pd.DataFrame:
    """The lines of the next US-Eastern night still to play: a Superbet fetch covers about 36 hours, so it can hold
    tomorrow's games too, which aren't tonight's decisions (their lineups aren't out yet). A night whose games have
    all started is done; one with a game still to play is tonight."""
    if priced.empty or 'start_time' not in priced:
        return priced
    from nightly import et_night
    night = et_night(priced['start_time'])
    now = pd.Timestamp(now)
    now = now.tz_localize('UTC') if now.tzinfo is None else now.tz_convert('UTC')
    upcoming = night[pd.to_datetime(priced['start_time'], utc=True) > now]
    if upcoming.empty:
        return priced.iloc[0:0]
    return priced[(night == upcoming.min()).values]


def evaluate_tonight(priced: pd.DataFrame, now, odds_fetched_at=None, lineups: Optional[pd.DataFrame] = None,
                     lineup_fetched_at=None, calibration_status: Optional[str] = None,
                     stats_through: Optional[str] = None, versions: Optional[Dict] = None,
                     profile: str = DECISION_PROFILE, threshold=sel.ADMITTED_THRESHOLD) -> Dict:
    """{'candidates', 'records', 'state', 'sources', 'profile'} of tonight's priced lines (next_night: the lines of
    the next US-Eastern night still to play).

    calibration_status: models.calibration_status() of the lines (FITTED = the current model has a calibration);
    versions: {'model_version', 'calibration_id'} now; stats_through: checked_through of the stats."""
    versions = versions or {}
    priced = next_night(priced, now)
    if 'calibration' in priced and calibration_status is None and len(priced):
        calibration_status = priced['calibration'].iloc[0]
    calibrated = calibration_status == FITTED
    candidates = sel.select(priced, now, odds_fetched_at=odds_fetched_at, lineups=lineups, calibrated=calibrated,
                            threshold=threshold, profile=profile)
    sources = snap.sources_status(now, odds_fetched_at, lineup_fetched_at, stats_through, versions, versions)
    records = snap.evaluation_records(candidates, now, {
        'odds_fetched_at': odds_fetched_at, 'lineup_fetched_at': lineup_fetched_at, 'stats_through': stats_through,
        **versions}) if len(candidates) else pd.DataFrame(columns=snap.EVALUATION_COLUMNS)
    state = sel.slate_state(candidates, now, calibrated=calibrated, stats_ok=sources['stats']['level'] != 'missing',
                            fetched=odds_fetched_at is not None)
    return {'candidates': candidates, 'records': records, 'state': state, 'sources': sources, 'profile': profile}
