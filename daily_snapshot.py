"""Save today's RotoWire lineups and Superbet offers to data/<season>/ so lines and statuses can be checked later.

    python daily_snapshot.py              # today's games
    python daily_snapshot.py --tomorrow   # RotoWire's lineups for tomorrow (Superbet always covers the next 36h)
    python daily_snapshot.py --reprice    # price every saved line again after a model change (to a replay file)
    python daily_snapshot.py --log-reasons 2026-11-10T20:00:00Z   # rebuild a saved fetch's reason log

Each run appends rows with a fetched_at timestamp (UTC), so running it several times a day keeps line movement
and lineup changes. Each line also gets the dashboard's pick and edge at that moment (the default settings of
Today's props and Games), so the Results tracker settles exactly what the pages showed, with the model version
and calibration that priced it (nightly.LINEAGE_COLUMNS). Saved rows are never priced again in place.
"""
import argparse
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Optional

import pandas as pd

from espn_scraper import CURRENT_SEASON, SEASONS
from espn_scraper.storage import (append_snapshot, dataset_lock, load_games, load_player_gamelogs, load_snapshot,
                                  write_replay)
from safe_io import append_csv, atomic_write_text, locked

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dashboard'))

log = logging.getLogger(__name__)


def merge_over_under(props: pd.DataFrame) -> pd.DataFrame:
    """One row per player line with over_odds and under_odds (Superbet lists them as separate outcomes)."""
    if props.empty:
        return props
    keys = ['name', 'name_ESPN', 'home', 'away', 'bet_type', 'line', 'event_id', 'start_time']
    wide = props.pivot_table(index=keys, columns='over_under', values='odds', aggfunc='first').reset_index()
    wide.columns.name = None
    return wide.rename(columns={'Over': 'over_odds', 'Under': 'under_odds'})


def _append(name: str, df: pd.DataFrame, fetched_at: str) -> int:
    """Append df to a snapshot dataset with fetched_at first (storage.append_snapshot: under the dataset's lock,
    atomically, the saved rows unchanged, new columns at the end)."""
    if df.empty:
        return 0
    df.insert(0, 'fetched_at', fetched_at)
    return append_snapshot(name, df)


# --- Superbet blocks frequent requests: one shared cooldown for the dashboards and the scheduled runs ---

SUPERBET_COOLDOWN = timedelta(minutes=5)
CONTACT_FILE = os.path.join('data', 'superbet_contact.txt')


def last_superbet_contact() -> Optional[datetime]:
    """When any process last contacted Superbet (a dashboard fetch or a snapshot run), from CONTACT_FILE."""
    try:
        with open(CONTACT_FILE, encoding='utf-8') as f:
            return datetime.fromisoformat(f.read().strip())
    except (FileNotFoundError, ValueError):
        return None


def superbet_wait(now: Optional[datetime] = None, cooldown: timedelta = SUPERBET_COOLDOWN) -> Optional[timedelta]:
    """How long until Superbet may be contacted again (the cooldown, or a block after 403/429, see http_polite);
    None = now."""
    from http_polite import blocked_until
    from superbet_fetcher import HOST
    now = now or datetime.now(timezone.utc)
    until = blocked_until(HOST, now)
    if until:
        return until - now
    last = last_superbet_contact()
    left = last + cooldown - now if last else None
    return left if left and left > timedelta(0) else None


def claim_superbet(cooldown: timedelta = SUPERBET_COOLDOWN) -> Optional[timedelta]:
    """Record a contact now unless one was made within `cooldown` (SUPERBET_COOLDOWN for a fetch asked for by
    hand; the scheduled fetches use their own shorter gap) or Superbet is blocked, checked and written under one
    lock so two processes can't both go ahead. None = claimed (go ahead); otherwise how long to wait."""
    with locked(CONTACT_FILE):
        wait = superbet_wait(cooldown=cooldown)
        if wait:
            return wait
        atomic_write_text(CONTACT_FILE, datetime.now(timezone.utc).isoformat() + '\n')
        return None


# --- the run log: every scraper run and Superbet fetch, from a dashboard or the scheduled fetches ---

RUN_LOG = os.path.join('data', 'run_log.csv')
RUN_LOG_COLUMNS = ['started_at', 'job', 'command', 'exit_code', 'seconds', 'summary']


def log_run(started: datetime, job: str, command: str, code: int, seconds: float, summary: str):
    """Append one run to data/run_log.csv. job: stats, snapshot, fetch, lineups or quotes; code 0 = success."""
    row = pd.DataFrame([{'started_at': started.strftime('%Y-%m-%dT%H:%M:%SZ'), 'job': job, 'command': command,
                         'exit_code': code, 'seconds': round(seconds, 1), 'summary': summary}],
                       columns=RUN_LOG_COLUMNS)
    append_csv(row, RUN_LOG, RUN_LOG_COLUMNS)


# --- RotoWire: the dashboards save every fetch that differs from the last saved version of that day ---

# what lineup_fetcher.fetch_lineups returns, as saved (the ESPN ids are added when the dashboards read it)
LINEUP_COLUMNS = ['game_date', 'tip_et', 'away', 'home', 'team', 'side', 'lineup_status', 'role', 'pos', 'name',
                  'rotowire_id', 'play_pct', 'injury']
_PLAYER_KEY = ['game_date', 'team', 'name']
_PLAYER_FIELDS = ['role', 'pos', 'play_pct', 'injury']


def _as_text(df: pd.DataFrame) -> pd.DataFrame:
    """Rows comparable between a fresh fetch and a saved one (read back from CSV): every value as text."""
    out = df.reindex(columns=LINEUP_COLUMNS).copy()
    out['play_pct'] = pd.to_numeric(out['play_pct'], errors='coerce').map(lambda v: '' if pd.isna(v) else f"{v:.0f}")
    return out.astype(object).where(out.notna(), '').astype(str).replace({'nan': '', 'None': ''})


def _status(row) -> str:
    """'starter', 'Out 0%', 'Ques 50%'; a starter RotoWire also tags as questionable is 'starter, Ques 50%'
    (it lists him twice: in the lineup and among those who may not play)."""
    tag = f"{row['injury'] or 'may not play'} {row['play_pct']}%".strip() if row['play_pct'] else \
        (row['injury'] or row['role'])
    if row['role'] == 'starter':
        return f"starter, {tag}" if row['injury'] else 'starter'
    return tag


def lineup_changes(old: pd.DataFrame, new: pd.DataFrame) -> list:
    """What changed between two versions of RotoWire's page, in words: lineups confirmed (or back to expected),
    players whose role, chance to play or injury changed, players newly listed or no longer listed."""
    old, new = _as_text(old), _as_text(new)
    changes = []
    old_status = old.drop_duplicates('team').set_index('team')['lineup_status']
    for team, status in new.drop_duplicates('team').set_index('team')['lineup_status'].items():
        if team in old_status.index and old_status[team] != status and status:
            changes.append(f"{team.upper()} lineup {status}")
    before = old.drop_duplicates(_PLAYER_KEY).set_index(_PLAYER_KEY)
    after = new.drop_duplicates(_PLAYER_KEY).set_index(_PLAYER_KEY)
    for key in after.index:
        name, team = key[2], key[1].upper()
        if key not in before.index:
            changes.append(f"new: {name} ({team}, {_status(after.loc[key])})")
        elif any(before.loc[key, f] != after.loc[key, f] for f in _PLAYER_FIELDS):
            was, now = _status(before.loc[key]), _status(after.loc[key])
            if was == now:                       # only his position changed (e.g. moved from SF to PF)
                was, now = f"{was} {before.loc[key, 'pos']}", f"{now} {after.loc[key, 'pos']}"
            changes.append(f"{name} ({team}): {was} → {now}")
    changes += [f"no longer listed: {key[2]} ({key[1].upper()})" for key in before.index if key not in after.index]
    return changes


def save_lineups_if_changed(lineups: pd.DataFrame, fetched_at: str) -> str:
    """Append a RotoWire fetch to the saved lineups (rotowire_lineups) when it's the first of its day (game_date)
    or differs from the last saved version of that day. Returns what was saved ('' when nothing was)."""
    if lineups.empty:
        return ''
    with dataset_lock('rotowire_lineups'):      # two dashboards seeing the same change save it once
        saved = load_snapshot('rotowire_lineups', display_names=False)
        if saved.empty:
            saved = pd.DataFrame(columns=['fetched_at'] + LINEUP_COLUMNS)
        days = set(lineups['game_date'].astype(str))
        same_day = saved[saved['game_date'].astype(str).isin(days)]
        last = same_day[same_day['fetched_at'] == same_day['fetched_at'].max()] if len(same_day) else same_day
        changes = lineup_changes(last, lineups) if len(last) else None
        if changes == []:
            return ''
        _append('rotowire_lineups', lineups.reindex(columns=LINEUP_COLUMNS).copy(), fetched_at)
    when = ', '.join(f"{pd.Timestamp(d):%b %d}" for d in sorted(days))
    if changes is None:
        return f"saved {len(lineups)} players for {when} (first fetch of the day)"
    shown = '; '.join(changes[:3]) + (f"; …and {len(changes) - 3} more" if len(changes) > 3 else '')
    return f"saved {len(lineups)} players for {when}: {len(changes)} change{'s' * (len(changes) > 1)} – {shown}"


def add_model_columns(props: pd.DataFrame, game_odds: pd.DataFrame, lineups: pd.DataFrame,
                      evaluation: Optional[dict] = None):
    """props with player_id_ESPN and nightly.MODEL_COLUMNS (pick, model_pct, edge_pp, edge_low, proj_avg, signal
    🟢/🟡/🔴, red_flag and the raw chances the calibration is refit from); game_odds with model_pct, edge_pp and
    the game's projected score (proj_home_pts, proj_away_pts). Same models and defaults as the dashboard pages
    (current season without preseason, players with few games topped up with last season's).

    evaluation: a dict that gets what the props were priced and decided with (the table, the decisions, the games,
    the lineups, and the calibration, statuses and versions read at that moment), for the reason log
    (log_reasons)."""
    from models import (DEFAULT_SEASON_TYPES, GAME_DEFAULTS, GAME_TYPES, game_ratings, prepare_logs, price_games,
                        price_props, top_up_logs)
    from name_resolver import NameResolver
    from decisions import game_decisions, stars, team_decision
    from metrics import ACTIVE_PROFILE
    from models import calibration_status
    from nightly import DECISION_COLUMN, MODEL_VERSION, RECORDED_LIVE, SHORTLIST_COLUMNS, lineage, model_columns
    from tracking import PROP_KEY
    from reasons import flag_props

    logs = prepare_logs(load_player_gamelogs(sorted(SEASONS)))
    games = load_games(sorted(SEASONS))
    # once a newer night has settled, the calibration and 🟢 threshold are refitted with its lines first
    from backtest.calibrate import refresh
    refresh(logs, games)
    if evaluation is not None:
        # what the pricing below rests on, read now (a refit or a status edit later must not pass for it)
        import reason_log
        from mispricing import hypothesis_status
        from models import load_calibration
        from reasons import lift_status
        arts = reason_log.artefacts()
        evaluation.update(arts=arts, version=reason_log.versions(arts), coef=load_calibration(),
                          lifts=lift_status(), statuses=hypothesis_status())
    resolver = NameResolver(logs)
    if not lineups.empty:
        lineups = resolver.add_ids(lineups)
    elif 'team' not in lineups:
        # nothing from RotoWire at hand (its fetch failed and no version was saved before): price as for games it
        # doesn't list, instead of failing on the missing columns and saving the fetch without picks
        lineups = pd.DataFrame(columns=['fetched_at', *LINEUP_COLUMNS, 'player_id_ESPN'])
    if not props.empty:
        props = resolver.add_ids(props, team_cols=('home', 'away'))
        current = top_up_logs(logs[(logs['season_id'] == CURRENT_SEASON) & logs['season_type'].isin(DEFAULT_SEASON_TYPES)],
                              logs, CURRENT_SEASON, props['player_id_ESPN'].dropna().unique())
        played = games[(games['season_id'] == CURRENT_SEASON) & games['season_type'].isin(DEFAULT_SEASON_TYPES)]
        # the red flags known at fetch time (the line hasn't moved yet)
        table = flag_props(price_props(props, current, lineups, game_odds, played, history=logs), current,
                           lineups)
        # the decision for each game's players as of this fetch (decisions.py): what the pages show now
        now = pd.Timestamp.now(tz='UTC')
        decided = game_decisions(table, calibration_status(), lineups, now, now)
        # each line's stars and place in the night, so every level is settled as shown before the game
        rated = stars(table, decided)[PROP_KEY + ['stars', 'rank']].rename(columns={'rank': 'night_rank'})
        listed = table[PROP_KEY].merge(rated, on=PROP_KEY, how='left').set_axis(table.index)
        props = props.assign(**model_columns(table), **lineage(RECORDED_LIVE),
                             **{DECISION_COLUMN: table['event_id'].map(lambda e: decided[e]['status'])},
                             **{c: listed[c] for c in SHORTLIST_COLUMNS})
        props['stars'] = props['stars'].astype('Int64')
        props['night_rank'] = props['night_rank'].astype('Int64')
        if evaluation is not None:
            evaluation.update(table=table, decisions=decided, scope=current, every_game=logs, lineups=lineups,
                              evaluated_at=now, profile=ACTIVE_PROFILE, games=games)
    if not game_odds.empty:
        model = game_ratings(games, CURRENT_SEASON, GAME_DEFAULTS['prior_games'], GAME_DEFAULTS['regress'])
        recent = logs[logs['season_id'].isin([CURRENT_SEASON - 1, CURRENT_SEASON]) & logs['season_type'].isin(GAME_TYPES)]
        priced = price_games(game_odds, model['ratings'], lineups, model['games'], recent, GAME_DEFAULTS['home_court'],
                             GAME_DEFAULTS['shrink'], GAME_DEFAULTS['out_max'], all_lines=True)
        if priced:
            edges = pd.concat([g['edges'] for g in priced])[['event_id', 'market', 'side', 'line', 'model %', 'edge pp',
                                                             'ev net 100']]
            game_odds = game_odds.merge(edges.rename(columns={'model %': 'model_pct', 'edge pp': 'edge_pp',
                                                              'ev net 100': 'ev_net_100'}).round(1),
                                        on=['event_id', 'market', 'side', 'line'], how='left')                 .assign(cost_profile=ACTIVE_PROFILE, decision=team_decision()['status'])
            projected = pd.DataFrame([{'event_id': g['event_id'],
                                       'proj_home_pts': round(g['projection']['home_pts'], 1),
                                       'proj_away_pts': round(g['projection']['away_pts'], 1)} for g in priced])
            game_odds = game_odds.merge(projected, on='event_id', how='left') \
                .assign(model_version=MODEL_VERSION, prediction_origin=RECORDED_LIVE)
    return props, game_odds


def take_snapshot(date: str = 'today') -> dict:
    """Fetch both sources and append them. A source that fails is reported and skipped. Superbet is skipped too
    when any process (a dashboard, another run) contacted it within SUPERBET_COOLDOWN: that fetch is saved."""
    from lineup_fetcher import fetch_lineups
    from superbet_fetcher import todays_offers

    fetched_at = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    counts = {}
    lineups, lineup_at = pd.DataFrame(), None
    try:
        lineups = pd.DataFrame(fetch_lineups(date))
        counts['rotowire_lineups'] = _append('rotowire_lineups', lineups.copy(), fetched_at)
        lineup_at = fetched_at
    except Exception as e:
        log.error("RotoWire failed: %s", e)
        counts['rotowire_lineups'] = None
    wait = claim_superbet()
    if wait:
        log.warning("Superbet was contacted %.0f s ago by another run: not fetched again (that fetch is saved)",
                    (SUPERBET_COOLDOWN - wait).total_seconds())
        counts['superbet_props'] = counts['superbet_game_odds'] = None
        return counts
    try:
        offers = todays_offers()
    except Exception as e:
        log.error("Superbet failed: %s", e)
        counts['superbet_props'] = counts['superbet_game_odds'] = None
        return counts
    return counts | save_superbet(offers, lineups, fetched_at, reasons='wait', lineup_at=lineup_at)


def save_superbet(offers: dict, lineups: pd.DataFrame, fetched_at: str, reasons: str = 'background',
                  lineup_at=None) -> dict:
    """Append one Superbet fetch (superbet_fetcher.todays_offers output) to the snapshot files, each line with the
    dashboard's pick and edge. The dashboards save every on-demand fetch through this too.

    reasons: when to write the fetch's reason log (log_reasons) once the snapshot is saved: 'background' (a
    thread, so a scheduled slot isn't held up by it: about 1.5 min for a full night), 'wait' (before returning,
    e.g. the command line, whose process would end the thread) or 'off'. lineup_at: when `lineups` were fetched
    (for the log's data times; default their fetched_at column, else unknown). The pricing and the decisions get
    `lineups` exactly as before."""
    props, game_odds = merge_over_under(pd.DataFrame(offers['props'])), pd.DataFrame(offers['game_odds'])
    evaluation = {} if reasons != 'off' else None
    try:
        props, game_odds = add_model_columns(props, game_odds, lineups, evaluation)
    except Exception as e:
        # the odds are worth keeping even when the model can't run (e.g. no game logs yet)
        log.error("Pricing failed, saving the odds without picks: %s", e)
        evaluation = None
    counts = {'superbet_props': _append('superbet_props', props, fetched_at),
              'superbet_game_odds': _append('superbet_game_odds', game_odds, fetched_at)}
    if evaluation and 'table' in evaluation and counts['superbet_props']:
        evaluation['fetched_at'] = fetched_at
        if lineup_at is None and len(lineups) and 'fetched_at' in lineups:
            lineup_at = lineups['fetched_at'].max()
        evaluation['lineup_at'] = None if lineup_at is None else pd.Timestamp(lineup_at).strftime('%Y-%m-%dT%H:%M:%SZ')
        if reasons == 'wait':
            log_reasons(evaluation)
        else:
            import threading
            threading.Thread(target=log_reasons, args=(evaluation,), name='reason-log', daemon=True).start()
    return counts


def settled_for_log(logs: pd.DataFrame, games: pd.DataFrame):
    """tracking.settle_props of every saved Superbet line: the players' records against their earlier lines
    (reasons.line_record, P2), as the props page has them. None when they can't be read (the reason is then left
    out, as on a page without them)."""
    try:
        from espn_scraper.storage import load_snapshot, snapshot_exists
        from tracking import settle_props
        if not snapshot_exists('superbet_props', CURRENT_SEASON):
            return None
        return settle_props(load_snapshot('superbet_props', CURRENT_SEASON), logs, games)
    except Exception:                # noqa: BLE001
        log.exception("The settled lines for the reason log couldn't be read")
        return None


def log_reasons(evaluation: dict) -> int:
    """Write the reason log of one saved fetch (dashboard/reason_log.py) from what add_model_columns priced and
    decided it with: origin 'recorded'. Returns the records added (0 when they were already there). A failure is
    logged and doesn't touch the snapshot."""
    import reason_log
    try:
        e = evaluation
        records = reason_log.offer_records(e['table'], e['decisions'], e['scope'], e['every_game'], e['lineups'],
                                           e['fetched_at'], e['evaluated_at'], e['version'], reason_log.RECORDED,
                                           e['profile'], e['coef'], e['lifts'], e['statuses'],
                                           lineup_at=e.get('lineup_at'),
                                           settled=settled_for_log(e['every_game'], e['games'])
                                           if 'games' in e else None)
        added = reason_log.write(records, e['arts'])
        log.info("reason log %s: %d records added", e['fetched_at'], added)
        return added
    except Exception:                # noqa: BLE001  (the log is for measuring; the snapshot is already saved)
        log.exception("The reason log of %s couldn't be written", evaluation.get('fetched_at'))
        return 0


def reprice_snapshots() -> int:
    """Price every saved Superbet line again with the current model and defaults, as of its fetch: the games
    finished before that day, the RotoWire version saved by then and the game odds of the same fetch
    (nightly.recompute_props). Writes them to the replay (storage.write_replay: the saved lines with the new model
    columns, prediction_origin historical_replay), replacing the current MODEL_VERSION's and keeping other
    versions'; superbet_props, the record of what each fetch showed, is left as it is. Returns the rows of the
    current version."""
    from models import prepare_logs
    from name_resolver import NameResolver
    from nightly import (DECISION_COLUMN, HISTORICAL_REPLAY, LINEAGE_COLUMNS, MODEL_COLUMNS, MODEL_VERSION,
                         SHORTLIST_COLUMNS, et_night, lineage, lineups_before_tip, recompute_props)

    model_cols = ['player_id_ESPN', *MODEL_COLUMNS, DECISION_COLUMN, *SHORTLIST_COLUMNS, 'tier', *LINEAGE_COLUMNS]
    saved = load_snapshot('superbet_props', display_names=False).drop(columns=model_cols, errors='ignore')
    props = load_snapshot('superbet_props').drop(columns=model_cols, errors='ignore')
    odds = load_snapshot('superbet_game_odds')
    rotowire = load_snapshot('rotowire_lineups', display_names=False)
    logs = prepare_logs(load_player_gamelogs(sorted(SEASONS)))
    games = load_games(sorted(SEASONS))
    resolver = NameResolver(logs)
    props = resolver.add_ids(props, team_cols=('home', 'away'))
    rotowire = resolver.add_ids(rotowire)

    model = pd.DataFrame(index=props.index, columns=MODEL_COLUMNS, dtype=object)
    for (fetched_at, night), rows in props.groupby(['fetched_at', et_night(props['start_time'])]):
        lineups = lineups_before_tip(rotowire, night, pd.Timestamp(fetched_at) + pd.Timedelta(seconds=1))
        priced = recompute_props(rows, logs, games, lineups, odds[odds['fetched_at'] == fetched_at],
                                 et_night(pd.Series([fetched_at])).iloc[0])
        model.loc[rows.index] = priced[MODEL_COLUMNS].values
        log.info("%s, games of %s: %d lines priced", fetched_at, night.date(), len(rows))

    out = saved.assign(player_id_ESPN=pd.array(props['player_id_ESPN'], dtype='Int64'))
    for col in MODEL_COLUMNS:
        out[col] = pd.Series(model[col].values, index=out.index).infer_objects()
    out = out.assign(**lineage(HISTORICAL_REPLAY))
    # one folder per model version, so several models can be compared on the same lines; this one's is replaced
    return write_replay(MODEL_VERSION, out)


# what a rebuilt reason record keeps of the line as the snapshot saved it (beside the rebuilt numbers)
RECORDED_COLUMNS = ['model_version', 'calibration_id', 'prediction_origin', 'cost_profile', 'eval_side', 'model_pct',
                    'ev_net_100', 'edge_pp', 'decision', 'red_flag', 'stars', 'night_rank']


def reconstruct_reasons(fetched_at: str) -> dict:
    """Rebuild the reason log of a saved fetch, as of that fetch (nightly.recompute_props: the games before its
    night, the RotoWire version saved by then, the game odds of the same fetch), with the current code, model and
    calibration. origin 'reconstructed' when the lines were priced with the same model version and calibration,
    'counterfactual' otherwise (reason_log.origin_for); each record keeps what the snapshot saved then
    (RECORDED_COLUMNS) beside the rebuilt numbers. Never replaces a recorded record. Returns {origin: records
    added}."""
    import reason_log
    from decisions import game_decisions
    from metrics import ACTIVE_PROFILE
    from mispricing import hypothesis_status
    from models import DEFAULT_SEASON_TYPES, calibration_status, load_calibration, prepare_logs, top_up_logs
    from name_resolver import NameResolver
    from nightly import et_night, lineups_before_tip, recompute_props
    from reasons import lift_status

    props = load_snapshot('superbet_props', since=fetched_at[:10])
    props = props[props['fetched_at'] == fetched_at]
    if props.empty:
        raise ValueError(f"no saved fetch at {fetched_at}")
    odds = load_snapshot('superbet_game_odds', since=fetched_at[:10])
    rotowire = load_snapshot('rotowire_lineups', display_names=False)
    logs = prepare_logs(load_player_gamelogs(sorted(SEASONS)))
    games = load_games(sorted(SEASONS))
    resolver = NameResolver(logs)
    recorded = props[[c for c in RECORDED_COLUMNS if c in props]]
    props = resolver.add_ids(props.drop(columns=['player_id_ESPN'], errors='ignore'), team_cols=('home', 'away'))
    rotowire = resolver.add_ids(rotowire)
    arts = reason_log.artefacts()
    version = reason_log.versions(arts)
    priced_with = recorded[['model_version', 'calibration_id']].mode().iloc[0].to_dict() \
        if {'model_version', 'calibration_id'} <= set(recorded) and len(recorded.dropna(how='all')) else {}
    origin = reason_log.origin_for(priced_with, version)
    coef, lifts, statuses = load_calibration(), lift_status(), hypothesis_status()
    settled = settled_for_log(logs, games)
    added = 0
    for night, rows in props.groupby(et_night(props['start_time'])):
        night = pd.Timestamp(night)
        lineups = lineups_before_tip(rotowire, night, pd.Timestamp(fetched_at) + pd.Timedelta(seconds=1))
        table = recompute_props(rows, logs, games, lineups, odds[odds['fetched_at'] == fetched_at],
                                et_night(pd.Series([fetched_at])).iloc[0], full=True)
        decided = game_decisions(table, calibration_status(), lineups, fetched_at, pd.Timestamp(fetched_at))
        before = logs[logs['Date'] < night]
        season = before['season_id'].max()
        scope = top_up_logs(before[(before['season_id'] == season) & before['season_type'].isin(DEFAULT_SEASON_TYPES)],
                            before, season, rows['player_id_ESPN'].dropna().unique())
        records = reason_log.offer_records(table, decided, scope, before, lineups, fetched_at,
                                           pd.Timestamp.now(tz='UTC'), version, origin, ACTIVE_PROFILE, coef, lifts,
                                           statuses, recorded=recorded.loc[rows.index], settled=settled)
        added += reason_log.write(records, arts)
        log.info("%s, games of %s: %d records", fetched_at, night.date(), len(records))
    return {origin: added}


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--tomorrow', action='store_true', help="RotoWire's lineups for tomorrow")
    parser.add_argument('--reprice', action='store_true',
                        help="price every saved Superbet line again with the current model, into the replay "
                             "(data/<season>/superbet_props_replay/<model_version>/)")
    parser.add_argument('--log-reasons', action='append', default=[], metavar='FETCHED_AT',
                        help="rebuild a saved fetch's reason log (reconstructed or counterfactual; never over the "
                             "recorded one)")
    args = parser.parse_args()
    if args.log_reasons:
        for fetched in args.log_reasons:
            print(f"reason log {fetched}: {reconstruct_reasons(fetched)} records added")
        sys.exit()
    if args.reprice:
        print(f"superbet_props_replay: {reprice_snapshots()} rows repriced (superbet_props unchanged)")
        sys.exit()
    for name, n in take_snapshot('tomorrow' if args.tomorrow else 'today').items():
        print(f"{name}: {'failed' if n is None else f'{n} rows'}")
