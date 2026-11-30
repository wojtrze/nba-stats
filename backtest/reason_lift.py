"""Do the context reasons know anything the props model doesn't? A fixed list, tested on unseen lines.

    python -m backtest.reason_lift                 # after python -m backtest.run
    python -m backtest.reason_lift --no-superbet   # the 2022/23 lines only

The panel's context reasons (reasons.prop_reasons) describe the player's games without being part of the model, so
they're shown without a direction. This tests whether each would have helped: for every line side,

    logit(p1) = logit(p0) + β·f

where p0 is the current model's chance calibrated the way the dashboards are (a, b fitted on the earlier lines),
f the feature as reasons.feature_* computes it from the player's games before the line (signed for Over, so −f for
Under), and β fitted on the earlier lines too. The score is p1's log loss minus p0's on the later lines, per line
side, with a range from resampling whole nights; lines where the feature can't be computed are left out of both.

Superbet decides (user's decision, 2026-11-30: tonight's bookmaker matters more than a past season). Three tables:
- Superbet evaluation: β and the baseline fitted on the Superbet nights up to D, scored on the nights after D,
  with a 99% range (about eight features and hypotheses are judged at once). This alone gives the verdict.
- Superbet recognition: the nights up to D only, split by backtest/calibrate.py (all but the latest 30%), 95%:
  a description, what the features looked like before the test started.
- Unibet 2022/23 (Nov–Jan / Feb–May), 95%: for information only.

The list is fixed before looking (no search for a feature that works): the last-10 hit rate, the minutes trend
in the current team stint, the home/away split, the rest difference, the history against the opponent, and the
change in shot attempts (PTS, its combos and 3PM); from 2026-11-30 also the time patterns P2 and P4 (the
player's record against his earlier lines, tonight's RotoWire role against his recent starts, and the blowout
risk from the spread), each as of the line's fetch. role and blowout exist only on Superbet lines (2022/23 has
neither RotoWire nor game odds).

Verdict per feature: 'wait' while the evaluation has fewer than MIN_NIGHTS nights after D; then 'lift' when its
99% range lies below 0, else 'no_lift'. Only 'lift' gives the panel a direction (the evaluation β's sign:
over_sign). Definitions are never tuned after D (docs/hipotezy_wyceny.md, "Wzorce w czasie"). Writes
data/backtest/reason_lift.json (read by reasons.lift_status) and data/backtest/reason_lift.md.

The json's 'meta' (reasons.LIFT_SCHEMA) records what the verdicts rest on: the model version, how the baseline was
calibrated, each source's fit and test range, each feature's definition fingerprint (reasons.lift_definitions),
when it was made and from which code. reasons.lift_status gives a direction only when they match the current
code; a file without them (or with others) stays readable, marked unverified.
"""
import argparse
import bisect
import json
import logging
import os
import sys
from typing import Callable, Dict, Optional

import numpy as np
import pandas as pd

import backtest  # noqa: F401  (puts dashboard/ on the path)
from backtest.ablation import _loss, night_bootstrap
from backtest.calibrate import _logit, _sigmoid, fit, fit_coefficients, lines_2022, sides, split, features
from backtest.run import MIN_GAMES, OUT_DIR, markdown
from reasons import (LIFT, LIFT_FILE, LIFT_SCHEMA, NO_LIFT, UNTESTED, WAIT, current_stint, feature_blowout,
                     feature_hits, feature_line_record, feature_minutes, feature_rest, feature_role, feature_venue,
                     feature_volume, feature_vs_opp, lift_definitions)
from safe_io import atomic_write_text

log = logging.getLogger(__name__)

REPORT = os.path.join(OUT_DIR, 'reason_lift.md')
FEATURES = ['hits_l10', 'minutes', 'venue', 'rest', 'vs_opp', 'volume', 'line_record', 'role', 'blowout']
NOT_TESTABLE: Dict[str, str] = {}
# the test starts the day the rule was merged: Superbet nights up to D describe, the nights after it judge
D = '2026-11-30'
MIN_NIGHTS = 10
LEVEL = 0.99
SUPERBET, EVALUATION = 'superbet', 'superbet_eval'
TITLES = {EVALUATION: f'Superbet: evaluation (fit up to {D}, scored after it, 99%) decides',
          SUPERBET: f'Superbet: recognition (nights up to {D}, 95%) describes',
          '2022': 'Unibet 2022/23 (95%): information only'}


def _rest(dates_by_team: Dict[str, list], team: str, day: pd.Timestamp) -> float:
    dates = dates_by_team.get(team, [])
    i = bisect.bisect_left(dates, day)
    return (day - dates[i - 1]).days if i else np.nan


def _records(lines: pd.DataFrame) -> Dict:
    """{(player, stat): (nights, result − line)} of the settled lines themselves, oldest first (P2 reads only the
    nights before each line's)."""
    if not {'actual', 'line'} <= set(lines.columns):
        return {}
    t = lines.assign(diff=lines['actual'] - lines['line']).dropna(subset=['diff']).sort_values('game_date',
                                                                                               kind='stable')
    return {key: (list(g['game_date']), g['diff'].reset_index(drop=True))
            for key, g in t.groupby(['player_id_ESPN', 'bet_type'])}


def line_features(lines: pd.DataFrame, logs: pd.DataFrame) -> pd.DataFrame:
    """Per line, every feature from the player's games before its date. lines: game_date, player_id_ESPN, team,
    home, away, bet_type, line, market over % (and actual for P2; 'rw starter' 1 / 0 and 'spread' as of the
    line's fetch for P4, else those features are NaN); logs: models.prepare_logs output."""
    records = _records(lines)
    logs = logs.sort_values(['Date', 'game_id'])
    by_player = {pid: g for pid, g in logs.groupby('player_id_ESPN')}
    dates_by_team = {team: sorted(g['Date'].unique()) for team, g in logs.groupby('team')}
    out = {f: np.full(len(lines), np.nan) for f in FEATURES}
    for i, row in enumerate(lines.itertuples(index=False)):
        games = by_player.get(row.player_id_ESPN)
        if games is None:
            continue
        games = games[games['Date'] < row.game_date]
        if len(games) < MIN_GAMES:
            continue
        stat, line, day = row.bet_type, row.line, pd.Timestamp(row.game_date)
        values = games[stat]
        team = row.team
        opp = row.away if team == row.home else row.home
        stint = current_stint(games)
        out['hits_l10'][i] = feature_hits(values, line, getattr(row, 'market_over') / 100)
        out['minutes'][i] = feature_minutes(stint)
        out['venue'][i] = feature_venue(games, stat, team == row.home)
        out['rest'][i] = feature_rest(_rest(dates_by_team, team, day), _rest(dates_by_team, opp, day))
        out['vs_opp'][i] = feature_vs_opp(games[games['OPP'].str.lower() == opp], stat, line, values.std())
        out['volume'][i] = feature_volume(stint, stat)
        nights, diffs = records.get((row.player_id_ESPN, stat), ([], pd.Series(dtype=float)))
        out['line_record'][i] = feature_line_record(diffs.iloc[:bisect.bisect_left(nights, row.game_date)], stint,
                                                    stat)
        starter = getattr(row, 'rw_starter', np.nan)
        starter = None if pd.isna(starter) else bool(starter)
        out['role'][i] = feature_role(starter, stint)
        out['blowout'][i] = feature_blowout(getattr(row, 'spread', np.nan), stint, starter)
    return lines.assign(**out)


def _fit_offset(offset: np.ndarray, f: np.ndarray, y: np.ndarray, iterations: int = 50) -> float:
    """β of logit(p) = offset + β·f by Newton's method."""
    beta = 0.0
    for _ in range(iterations):
        p = _sigmoid(offset + beta * f)
        hessian = np.sum(f * f * p * (1 - p))
        if hessian <= 0:
            break
        step = np.sum(f * (y - p)) / hessian
        beta += step
        if abs(step) < 1e-10:
            break
    return float(beta)


def _baseline(fit_sides: pd.DataFrame, test_sides: pd.DataFrame):
    """The current model calibrated in the dashboards' form (a, b) on the fit part: p0 on both parts."""
    coef = fit_coefficients(fit_sides)
    p0 = lambda s: _sigmoid(features(s['market'].values, s['model'].values, s['over'].values)
                            @ np.array([coef[k] for k in ('a', 'b', 'c', 'd')]))
    return p0(fit_sides), p0(test_sides)


def split_at(lines: pd.DataFrame, d: str = D):
    """(nights up to d, nights after it)."""
    day = pd.to_datetime(lines['game_date'])
    return lines[day <= pd.Timestamp(d)], lines[day > pd.Timestamp(d)]


def test_feature(lines: pd.DataFrame, feature: str, parts: Optional[tuple] = None, level: float = 0.95) -> Dict:
    """β fitted on the earlier lines, log loss difference (p1 − p0) on the later ones with its night range.
    parts: (fit, test), else backtest/calibrate.split."""
    fit_part, test_part = parts if parts is not None else split(lines)
    fit_sides, test_sides = sides(fit_part), sides(test_part)
    day = lambda value: str(pd.Timestamp(value).date())
    span = lambda part: [day(part['game_date'].min()), day(part['game_date'].max())] if len(part) else None
    ranges = {'fit': span(fit_part), 'test': span(test_part)}
    signed = lambda s, part: part.loc[s['line_id'], feature].values * np.where(s['over'], 1.0, -1.0)
    f_fit, f_test = signed(fit_sides, fit_part), signed(test_sides, test_part)
    keep_fit, keep_test = ~np.isnan(f_fit), ~np.isnan(f_test)
    if keep_fit.sum() < 100 or keep_test.sum() < 100:
        return {'feature': feature, 'lines': int(keep_test.sum() // 2), 'nights': 0, 'ranges': ranges}
    p0_fit, p0_test = _baseline(fit_sides, test_sides)
    beta = _fit_offset(_logit(p0_fit[keep_fit]), f_fit[keep_fit], fit_sides['won'].values[keep_fit])
    p1 = _sigmoid(_logit(p0_test[keep_test]) + beta * f_test[keep_test])
    won = test_sides['won'].values[keep_test]
    diff = _loss(won, p1) - _loss(won, p0_test[keep_test])
    nights = test_sides['game_date'].values[keep_test]
    low, high = night_bootstrap(nights, diff, level=level)
    return {'feature': feature, 'lines': int(keep_test.sum() // 2), 'nights': int(pd.Series(nights).nunique()),
            'beta': beta, 'vs model': float(diff.mean()), 'range low': low, 'range high': high, 'ranges': ranges}


def verdicts(results: Dict[str, pd.DataFrame], min_nights: int = MIN_NIGHTS) -> Dict[str, Dict]:
    """Each feature's status from the Superbet evaluation alone: WAIT with fewer than min_nights nights after D,
    LIFT when its 99% range lies below 0, else NO_LIFT; UNTESTED for NOT_TESTABLE. over_sign is the evaluation
    β's sign. The 2022/23 numbers are kept for reference."""
    table = results.get(EVALUATION)
    table = table.set_index('feature') if table is not None and len(table) else pd.DataFrame()
    old = results['2022'].set_index('feature') if '2022' in results else pd.DataFrame()
    num = lambda r, k: None if r is None or k not in r or pd.isna(r[k]) else float(r[k])
    out = {}
    for feature in FEATURES:
        r = table.loc[feature] if feature in table.index else None
        nights = int(num(r, 'nights') or 0)
        high = num(r, 'range high')
        if nights < min_nights or high is None:
            status, why = WAIT, f"{nights} of the {min_nights} Superbet nights after {D} a verdict needs"
        elif high < 0:
            status, why = LIFT, f"the {LEVEL:.0%} range on the Superbet nights after {D} lies below 0"
        else:
            status, why = NO_LIFT, f"the {LEVEL:.0%} range on the Superbet nights after {D} reaches 0 or above"
        o = old.loc[feature] if feature in old.index else None
        beta = num(r, 'beta')
        out[feature] = {'status': status, 'why': why, 'nights': nights,
                        'over_sign': 1 if beta is None or beta >= 0 else -1, 'beta': beta,
                        'vs_model': num(r, 'vs model'), 'range_low': num(r, 'range low'), 'range_high': high,
                        'beta_2022': num(o, 'beta'), 'vs_model_2022': num(o, 'vs model')}
    for feature, why in NOT_TESTABLE.items():
        out[feature] = {'status': UNTESTED, 'why': why}
    return out


def as_of(lines: pd.DataFrame, lineups: pd.DataFrame, game_odds: pd.DataFrame) -> pd.DataFrame:
    """lines with 'rw starter' (1 starter, 0 bench, NaN unknown or may not play) from the last RotoWire version
    saved by the line's fetched_at (mispricing_eval.rotowire_role), and 'spread' (the player's team's handicap of
    Superbet's main line, negative = favoured) from the event's last game-odds fetch at or before it. Nothing saved
    after the line's fetch is read."""
    from backtest.mispricing_eval import rotowire_role
    from metrics import game_lines
    from news import lineup_versions
    from superbet_fetcher import main_lines
    at = pd.to_datetime(lines['fetched_at'], utc=True)
    versions = lineup_versions(lineups) if lineups is not None and len(lineups) else {}
    role = [rotowire_role(versions, night, team, pid, t)
            for night, team, pid, t in zip(lines['game_date'], lines['team'], lines['player_id_ESPN'], at)]
    starter = pd.Series(role, index=lines.index).map({'starter': 1.0, 'bench': 0.0})
    spread = pd.Series(np.nan, index=lines.index)
    if game_odds is not None and len(game_odds):
        odds = game_odds.assign(at=pd.to_datetime(game_odds['fetched_at'], utc=True))
        by_event = {e: g for e, g in odds.groupby('event_id')}
        home_spread = {}
        for i, (event, t) in enumerate(zip(lines['event_id'], at)):
            g = by_event.get(event)
            if g is None:
                continue
            seen = g[g['at'] <= t]
            if seen.empty:
                continue
            last = seen['at'].max()
            if (event, last) not in home_spread:
                main = game_lines(pd.DataFrame(main_lines(seen[seen['at'] == last].drop(columns='at')
                                                          .to_dict('records'))))
                home_spread[(event, last)] = main['home_spread'].iloc[0] if len(main) else np.nan
            h = home_spread[(event, last)]
            row = lines.iloc[i]
            spread.iloc[i] = h if row['team'] == row['home'] else -h if row['team'] == row['away'] else np.nan
    return lines.assign(rw_starter=starter.values, spread=spread.values)


def superbet_lines() -> pd.DataFrame:
    """Settled Superbet lines priced by the current model (backtest/calibrate.py's), with the player's id and team
    from the stored games, and the logs of the current season they're compared with."""
    from espn_scraper import CURRENT_SEASON, SEASONS
    from espn_scraper.storage import load_games, load_player_gamelogs, load_snapshot
    from backtest.calibrate import _superbet_sources
    from models import prepare_logs
    from name_resolver import NameResolver
    logs = prepare_logs(load_player_gamelogs(sorted(SEASONS)))
    t = _superbet_sources(logs, load_games(sorted(SEASONS)))
    if t.empty:
        return t, logs
    ids = logs.groupby('player_name_ESPN')['player_id_ESPN'].last()
    t = t.assign(player_id_ESPN=t['name_ESPN'].map(ids), game_date=pd.to_datetime(t['game_date']))
    teams = logs.sort_values('Date').groupby('player_id_ESPN')['team'].last()
    t = t.assign(team=t['player_id_ESPN'].map(teams)).dropna(subset=['player_id_ESPN', 'team']).reset_index(drop=True)
    lineups = load_snapshot('rotowire_lineups', CURRENT_SEASON, display_names=False)
    lineups = NameResolver(logs).add_ids(lineups) if len(lineups) else lineups
    t = as_of(t, lineups, load_snapshot('superbet_game_odds', CURRENT_SEASON))
    return t, logs[logs['season_id'] == CURRENT_SEASON]


def run(sources: Dict[str, tuple]) -> Dict[str, pd.DataFrame]:
    """Per table (TITLES) a row per feature. Superbet gives two: the evaluation (fit up to D, scored after it,
    LEVEL) and the recognition (the nights up to D, split the usual way)."""
    results = {}
    for name, (lines, logs) in sources.items():
        if lines.empty:
            continue
        lines = line_features(lines.rename(columns={'market over %': 'market_over'}), logs) \
            .rename(columns={'market_over': 'market over %'})
        if name == SUPERBET:
            before, after = split_at(lines)
            results[EVALUATION] = pd.DataFrame([test_feature(lines, f, (before, after), LEVEL) for f in FEATURES])
            results[SUPERBET] = pd.DataFrame([test_feature(before, f) for f in FEATURES])
        else:
            results[name] = pd.DataFrame([test_feature(lines, f) for f in FEATURES])
        log.info("%s: %d lines", name, len(lines))
    return results


def report(results: Dict[str, pd.DataFrame], verdict: Dict[str, Dict]) -> str:
    parts = ["# Context reasons against the props model on unseen lines", "",
             "*vs model* = the log loss with the feature minus without it, per line side (below 0 = the feature "
             "helped), with the range from resampling whole nights (99% in the evaluation, else 95%); *beta* = its weight fitted on the earlier "
             "lines (positive = more of it, more Over). See backtest/reason_lift.py.", ""]
    for name in [n for n in TITLES if n in results]:
        table = results[name]
        parts += [f"## {TITLES[name]}", "",
                  markdown(table.drop(columns='ranges', errors='ignore'), '{:.4f}'), ""]
    parts += ["## Verdicts (what the panel shows)", "",
              markdown(pd.DataFrame([{'feature': f, 'status': v['status'], 'why': v.get('why', '')}
                                     for f, v in verdict.items()])), ""]
    return "\n".join(parts)


def metadata(results: Dict[str, pd.DataFrame], created_at: Optional[str] = None) -> Dict:
    """What the verdicts rest on (reasons.lift_status checks it before giving a direction): schema, model version,
    how the baseline was calibrated, each source's fit / test range, each feature's definition, time and code."""
    from models import MODEL_VERSION
    from reason_log import code_version
    definitions = lift_definitions()
    ranges = {name: (table['ranges'].dropna().iloc[0] if 'ranges' in table and table['ranges'].notna().any()
                     else None) for name, table in results.items()}
    return {'schema_version': LIFT_SCHEMA, 'model_version': MODEL_VERSION,
            'rule': {'decides': EVALUATION, 'd': D, 'min_nights': MIN_NIGHTS, 'level': LEVEL},
            'calibration': "refitted on each source's fit range (backtest/calibrate.fit_coefficients); not the "
                           "dashboards' calibration file",
            'ranges': ranges,
            'features': {f: {'definition': definitions.get(f), 'tested': f in FEATURES} for f in
                         FEATURES + list(NOT_TESTABLE)},
            'created_at': created_at or pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'),
            'code_version': code_version()}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--no-superbet', action='store_true', help="the 2022/23 lines only")
    args = parser.parse_args()
    from backtest.data_2022 import load_logs_2022
    from models import prepare_logs

    logs_2022, _ = load_logs_2022()
    sources = {'2022': (lines_2022(), prepare_logs(logs_2022))}
    if not args.no_superbet:
        sources['superbet'] = superbet_lines()
    results = run(sources)
    verdict = verdicts(results)
    atomic_write_text(LIFT_FILE, json.dumps({'meta': metadata(results), 'features': verdict}, indent=2))
    text = report(results, verdict)
    atomic_write_text(REPORT, text)
    sys.stdout.reconfigure(errors='replace')
    print(text)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    main()
