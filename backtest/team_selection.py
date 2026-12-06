"""How dashboard v3's one-prop-per-team selection (nba_core.selection.select) did on past Superbet nights.

    python -m backtest.team_selection            development + validation (the test period stays untouched)
    python -m backtest.team_selection --final    also the test period, once: refused after its first run

Every saved Superbet line priced by the current model is judged by its last fetch before tip-off and settled. Nights
are split in time order: development (the first 50%), validation (the next 25%) and test (the last 25%). The
calibration that turns the model's raw chances into p_win is fitted walk-forward: on development for the validation
nights, on development + validation for the test nights, never on the nights it scores. Development itself is
scored with its own fit and is labelled in-sample.

Each night goes through the same select() the dashboard runs: a player's best line, then one prop per team; a
team's pick qualifies only with a positive expected return after tax that clears decisions.ADMITTED_THRESHOLD, else
it is the team's watchlist line (closest to break-even). The historical lines carry no tip-off clock, odds age or
RotoWire role, so only the price, red flag (the saved 🔴), duplicate and team gates apply here.

What is fixed in advance, not chosen from these numbers: the ranking keys (expected return for qualifying lines,
distance to break-even for the watchlist) follow from the objective, a positive expected return after the 12% tax,
and a rule is never picked for its hit rate. The one gate setting compared (red flag on / off) is compared on
validation only; the frozen setting (FROZEN) is the dashboard's: a red flag removes the line.

Written to data/backtest/team_selection.md; the test period's run is recorded in team_selection_test.json.
"""
import argparse
import json
import logging
import os
from datetime import datetime, timezone
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

import backtest  # noqa: F401  (puts dashboard/ on the path)
from backtest.ablation import night_bootstrap
from backtest.calibrate import apply, fit_coefficients, sides
from backtest.run import OUT_DIR, markdown
from decisions import ADMITTED_THRESHOLD
from metrics import SUPERBET_STANDARD, break_even, expected_return_100, side_profit
from nba_core import selection as sel
from safe_io import atomic_write_text

log = logging.getLogger(__name__)

REPORT_FILE = os.path.join(OUT_DIR, 'team_selection.md')
TEST_RECORD = os.path.join(OUT_DIR, 'team_selection_test.json')
SHARES = (0.5, 0.25, 0.25)
DEV, VAL, TEST = 'development', 'validation', 'test'
FROZEN = {'red_flag_gate': True}


def periods(nights: List) -> Dict[str, list]:
    """The nights of each period in time order: SHARES of them, the test period last."""
    nights = sorted(nights)
    a = round(SHARES[0] * len(nights))
    b = a + round(SHARES[1] * len(nights))
    return {DEV: nights[:a], VAL: nights[a:b], TEST: nights[b:]}


def with_team(t: pd.DataFrame, logs: pd.DataFrame) -> pd.DataFrame:
    """t with each player's team in that night's game (the stats' Date is the US-Eastern night)."""
    key = logs.assign(night=pd.to_datetime(logs['Date']).dt.normalize())[['player_id_ESPN', 'night', 'team']]
    key = key.drop_duplicates(['player_id_ESPN', 'night'])
    t = t.assign(night=pd.to_datetime(t['game_date']).dt.normalize())
    out = t.merge(key, on=['player_id_ESPN', 'night'], how='left')
    return out.drop(columns='night')


def priced(t: pd.DataFrame, coef: Dict, red_flag_gate: bool = True) -> pd.DataFrame:
    """t's lines as select() reads them: each side's calibrated chance, the push chance of a whole-number line,
    the side with the higher expected return after tax and its money columns."""
    p = {s: apply(coef, (t['market over %'] if s == 'Over' else 100 - t['market over %']).values / 100,
                  t[f'raw {s.lower()} %'].values / 100, np.full(len(t), s == 'Over')) for s in ('Over', 'Under')}
    whole = t['line'].astype(float).apply(float.is_integer).values
    push = np.where(whole, np.clip(1 - p['Over'] - p['Under'], 0, None), 0.0)
    ev = {s: expected_return_100(p[s], t[f'{s.lower()}_odds'].values, SUPERBET_STANDARD, push)
          for s in ('Over', 'Under')}
    over = np.nan_to_num(ev['Over'], nan=-np.inf) >= np.nan_to_num(ev['Under'], nan=-np.inf)
    side = np.where(over, 'Over', 'Under')
    p_win = np.where(over, p['Over'], p['Under'])
    odds = np.where(over, t['over_odds'], t['under_odds']).astype(float)
    be = 100 * break_even(odds, SUPERBET_STANDARD, push)
    flag = (t['saved signal'].fillna('') == '🔴') if red_flag_gate else pd.Series(False, index=t.index)
    return t.assign(player_id=t['player_id_ESPN'], name=t['name_ESPN'], side=side, **{
        'side odds': odds, 'p win %': 100 * p_win, 'p push %': 100 * push, 'break-even net %': be,
        'edge net pp': 100 * p_win - be, 'ev net 100': np.where(over, ev['Over'], ev['Under']),
        'red flag': np.where(flag, 'saved 🔴', ''), 'RotoWire': '', 'market side %':
            np.where(over, t['market over %'], 100 - t['market over %'])})


def run_nights(lines: pd.DataFrame, threshold: Optional[float]) -> pd.DataFrame:
    """select() on each night; every line with its tier, rank and result (won 1 / 0, NaN for a push)."""
    parts = []
    for night, rows in lines.groupby('game_date', sort=True):
        out = sel.select(rows.reset_index(drop=True), now=pd.Timestamp(night).tz_localize('UTC'),
                         odds_fetched_at=None, lineups=None, calibrated=True, threshold=threshold)
        parts.append(out)
    out = pd.concat(parts, ignore_index=True)
    margin = (out['actual'] - out['line']) * np.where(out['side'] == 'Over', 1, -1)
    out['result'] = np.select([margin > 0, margin < 0], ['win', 'loss'], 'push')
    out['won'] = np.where(margin == 0, np.nan, margin > 0)
    return out


def rates(part: pd.DataFrame) -> Dict:
    """The amendment's report per group of bets."""
    n = len(part)
    if not n:
        return {'bets': 0, 'nights': 0}
    wins, losses = int((part['result'] == 'win').sum()), int((part['result'] == 'loss').sum())
    profit = 100 * side_profit(part['result'], part['side odds'], SUPERBET_STANDARD)
    low, high = night_bootstrap(part['game_date'].values, profit.values)
    return {'bets': n, 'nights': int(part['game_date'].nunique()),
            'hit rate % (pushes out)': 100 * wins / (wins + losses) if wins + losses else np.nan,
            'realised win rate %': 100 * wins / n, 'mean predicted p_win %': part['p_win'].mean() * 100,
            'price said %': part['market side %'].mean(), 'mean EV per 100': part['ev_net_100'].mean(),
            'net ROI after tax %': profit.mean(), 'ROI 95% low': low, 'ROI 95% high': high}


def period_rows(out: pd.DataFrame, label: str) -> List[Dict]:
    nights = out['game_date'].nunique()
    per_night = out.groupby('game_date')['tier'].apply(lambda s: (s == sel.QUALIFIES).sum())
    no_q = 100 * (per_night == 0).mean() if nights else np.nan
    groups = [('qualifies', out[out['tier'] == sel.QUALIFIES]),
              ('watchlist (team picks)', out[out['tier'] == sel.WATCHLIST]),
              ('watchlist with EV > 0', out[(out['tier'] == sel.WATCHLIST) & out['ev_positive']]),
              ('every priced line (its EV side)', out[out['side odds'].notna()])]
    return [{'period': label, 'group': g, **rates(part), 'nights with no qualifying %': no_q} for g, part in groups]


def evaluate(lines: pd.DataFrame, with_test: bool, threshold: Optional[float] = ADMITTED_THRESHOLD) -> Dict:
    """Every period's rows, plus the red-flag gate compared on validation."""
    split = periods(lines['game_date'].unique())
    part = {k: lines[lines['game_date'].isin(v)] for k, v in split.items()}
    fit_on = {DEV: part[DEV], VAL: part[DEV], TEST: pd.concat([part[DEV], part[VAL]])}
    rows, gate = [], []
    for name in (DEV, VAL) + ((TEST,) if with_test else ()):
        if part[name].empty:
            continue
        coef = fit_coefficients(sides(fit_on[name]))
        label = f"{name} (in-sample)" if name == DEV else name
        rows += period_rows(run_nights(priced(part[name], coef, FROZEN['red_flag_gate']), threshold), label)
        if name == VAL:
            for on in (True, False):
                out = run_nights(priced(part[name], coef, on), threshold)
                gate.append({'red flag gate': 'on (frozen)' if on else 'off',
                             **rates(out[out['tier'] == sel.WATCHLIST])})
    spans = {k: f"{min(v).date()} – {max(v).date()} ({len(v)} nights)" if v else '–' for k, v in split.items()}
    return {'rows': pd.DataFrame(rows), 'gate': pd.DataFrame(gate), 'spans': spans}


def report(result: Dict, with_test: bool) -> str:
    threshold = 'none admitted (decisions.ADMITTED_THRESHOLD is None), so nothing can qualify' \
        if ADMITTED_THRESHOLD is None else f"{ADMITTED_THRESHOLD} pp"
    text = ["# One prop per team: dashboard v3's selection on past Superbet nights", "",
            __doc__.split("\n\n", 2)[2].strip(), "",
            f"Periods: development {result['spans'][DEV]}; validation {result['spans'][VAL]}; test "
            f"{result['spans'][TEST] if with_test else 'untouched'}.", f"Admitted threshold: {threshold}.", "",
            "Hit rate leaves pushes out; realised win rate counts them as not won, comparable to p_win. ROI is per "
            "100 PLN paid after the 12% tax, with its 95% range from resampling whole nights.", "",
            markdown(result['rows'].round(2)), "",
            "## Red flag gate, validation only (watchlist picks)", "", markdown(result['gate'].round(2)), ""]
    return "\n".join(text)


def load_lines() -> pd.DataFrame:
    from backtest.calibrate import _superbet_sources
    from espn_scraper import SEASONS
    from espn_scraper.storage import load_games, load_player_gamelogs
    from models import prepare_logs
    logs = prepare_logs(load_player_gamelogs(sorted(SEASONS)))
    t = _superbet_sources(logs, load_games(sorted(SEASONS)))
    return with_team(t, logs)


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="dashboard v3's one-prop-per-team selection on past nights")
    parser.add_argument('--final', action='store_true', help="also score the untouched test period (once)")
    args = parser.parse_args(argv)
    if args.final and os.path.exists(TEST_RECORD):
        raise SystemExit(f"The test period was already scored ({TEST_RECORD}); it is scored once.")
    lines = load_lines()
    result = evaluate(lines, args.final)
    text = report(result, args.final)
    atomic_write_text(REPORT_FILE, text)
    if args.final:
        atomic_write_text(TEST_RECORD, json.dumps({'run_at': datetime.now(timezone.utc).isoformat(),
                                                   'frozen': FROZEN, 'periods': result['spans']}, indent=2))
    print(text)


if __name__ == '__main__':
    main()
