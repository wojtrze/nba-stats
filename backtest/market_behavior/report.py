"""The experiment's Markdown report. Deterministic: the same result renders the same text (no run time in it)."""
from typing import Dict, List

import numpy as np
import pandas as pd

from .cohort import EXCLUSIONS


def _f(x, fmt='{:.4f}') -> str:
    return '—' if x is None or (isinstance(x, float) and not np.isfinite(x)) else fmt.format(x)


def _table(rows: List[Dict], cols: List[str]) -> List[str]:
    out = ['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)]
    for r in rows:
        out.append('| ' + ' | '.join(str(r.get(c, '')) for c in cols) + ' |')
    return out


def _ci(d: Dict, fmt='{:+.4f}') -> str:
    if not d:
        return '—'
    return f"{_f(d['mean'], fmt)} [{_f(d['low'], fmt)}, {_f(d['high'], fmt)}]"


def _day(x) -> str:
    return str(pd.Timestamp(x).date())


def _forecast_lines(f: Dict, models: List[str], title: str) -> List[str]:
    lines = [f"**{title}**: {f['lines']} settled lines, {f['nights']} nights.", ""]
    if not f['scores']:
        return lines + ["No lines to score.", ""]
    rows = [{'model': m.upper(), 'log loss': _f(f['scores'][m]['log_loss']), 'Brier': _f(f['scores'][m]['brier'])}
            for m in models]
    lines += _table(rows, ['model', 'log loss', 'Brier']) + [""]
    rows = [{'B3 − …': m.upper(), 'Δ log loss [95%]': _ci(f['diff'][m]['log_loss']),
             'Δ Brier [95%]': _ci(f['diff'][m]['brier'])} for m in models if m != 'b3']
    return lines + _table(rows, ['B3 − …', 'Δ log loss [95%]', 'Δ Brier [95%]']) + [""]


def _selection_lines(sel: Dict, models: List[str], primary: str) -> List[str]:
    lines = []
    for band, s in sel.items():
        tag = " (primary: the verdict is read here)" if band == primary else ""
        lines += [f"**Odds {band}{tag}** — {s['games_in_pool']} games had a side in the band.", ""]
        rows = []
        for m in models:
            x = s['summary'][m]
            rows.append({'model': m.upper(), 'picks': x['picks'], 'settled': x['settled'], 'wins': x['wins'],
                         'voids': x['voids'], 'open': x['open'], 'hit %': _f(x['hit %'], '{:.1f}'),
                         'coverage %': _f(x['coverage %'], '{:.0f}'), 'avg odds': _f(x['avg odds'], '{:.3f}'),
                         'break-even net %': _f(x['avg break-even net %'], '{:.1f}'),
                         'ROI net %': _f(x['ROI net %'], '{:+.1f}')})
        lines += _table(rows, ['model', 'picks', 'settled', 'wins', 'voids', 'open', 'hit %', 'coverage %',
                               'avg odds', 'break-even net %', 'ROI net %']) + [""]
        rows = [{'B3 − …': m.upper(), 'Δ hit pp': _ci(v.get('hit'), '{:+.1f}'),
                 'Δ (hit − break-even) pp': _ci(v.get('hit_be'), '{:+.1f}'),
                 'Δ avg odds': _ci(v.get('odds'), '{:+.3f}')} for m, v in s['vs'].items()]
        lines += _table(rows, ['B3 − …', 'Δ hit pp', 'Δ (hit − break-even) pp', 'Δ avg odds']) + [""]
    return lines


def _roi_lines(sel: Dict, models: List[str]) -> List[str]:
    rows = []
    for band, s in sel.items():
        for m in models:
            x = s['summary'][m]
            rows.append({'odds band': band, 'model': m.upper(), 'settled': x['settled'],
                         'ROI net %': _f(x['ROI net %'], '{:+.1f}'),
                         'B3 − model ROI pp [95%]': _ci(s['vs'][m].get('roi'), '{:+.1f}') if m in s['vs'] else ''})
    return _table(rows, ['odds band', 'model', 'settled', 'ROI net %', 'B3 − model ROI pp [95%]']) + [""]


def render(r: Dict) -> str:
    cfg, models = r['cfg'], r['models']
    primary = f"{cfg['primary_band'][0]:.2f}–{cfg['primary_band'][1]:.2f}"
    cohort, cand, fun = r['cohort'], r['candidates'], r['funnel']
    v = r['verdict']
    from nightly import MODEL_VERSION
    L = ["# Market behaviour experiment: offer exposure × last-game surprise (Superbet PTS, T−60)", "",
         f"Configuration `{cfg['version']}`, hash `{r['hash']}`; current model `{MODEL_VERSION}` (B1). "
         "Offline replay on the saved snapshots: no production file, model, calibration, decision or stake was "
         "changed.", "",
         f"## Verdict: `{v['verdict']}`", ""] + [f"- {w}" for w in v['why']] + [
         "", f"Read on the final test block: {r['verdict_counts']['nights']} nights, "
             f"{r['verdict_counts']['lines']} settled lines every model priced, {r['verdict_counts']['picks']} settled picks for "
             f"the model with the fewest in the primary band ({primary}). Thresholds frozen in the configuration before the run: "
             f"log loss −{cfg['min_log_loss_gain']} per line, hit rate +{cfg['min_hit_gain_pp']} pp, at least "
             f"{cfg['min_final_nights']} nights / {cfg['min_final_lines']} lines (all settled lines every model "
             f"priced, with or without the features) / {cfg['min_final_picks']} picks.", ""]

    L += ["## Decision moment", "",
          f"`decision_at = tip-off − {cfg['horizon_min']} min + {cfg['read_allowance_min']} min`. A scheduled "
          "slot's `fetched_at` is the slot's start; Superbet is read after RotoWire within 4 min "
          f"(`RUN_DEADLINE`), so a read counts as available {cfg['read_allowance_min']} min after its stamp and the "
          "T−60 slot's read is the latest one a decision may use; a run that data/run_log.csv shows lasting longer "
          "(the computer slept through it) counts only from its end. RotoWire and every other input are cut at the "
          f"same moment. The confirming read may be at most {cfg['max_confirmation_age_min']} min older than the "
          "decision. Stats: games of earlier ET dates only (the game logs carry no availability time). This is a "
          "replay: it shows what could have been computed then, not that a prediction was saved then.", ""]

    if cfg.get('slot_tolerance_min'):
        L += [f"Since v2: a T−60 slot stamped up to {cfg['slot_tolerance_min']} min after tip−60 (the loop got to it "
              "late) moves that game's decision to when the read became available, and every input is cut there; "
              "a scheduled read with no row in data/run_log.csv (within "
              f"{cfg['log_match_s']} s of its stamp) is never used, since a run killed before it logged could have "
              "read at any time; a trailing walk-forward block is scored only once it has all its nights. Every "
              "version leaves out games whose Superbet tip-off time changed between reads.", ""]
    L += ["## T−60 coverage", ""]
    L += _table([{'step': k.replace('_', ' '), 'count': val} for k, val in fun.items()], ['step', 'count']) + [""]
    counts = cand['exclusion_reason'].fillna('in cohort').value_counts()
    rows = [{'reason': k, 'lines': int(counts.get(k, 0))} for k in ['in cohort'] + EXCLUSIONS if counts.get(k, 0)]
    L += ["Candidate lines (every PTS line seen by a confirming read or before it) and why they're out:", ""]
    L += _table(rows, ['reason', 'lines']) + [""]
    st = cohort['status'].value_counts()
    L += [f"Cohort labels: settled {int(st.get('settled', 0))}, void {int(st.get('void', 0))}, pending "
          f"{int(st.get('pending', 0))}, unresolved {int(st.get('unresolved', 0))} (void / pending / unresolved "
          f"are never losses and get no replacement). Over rate of settled lines: "
          f"{_f(100 * cohort['over_won'].mean(), '{:.1f}')}%. Nights {_day(cohort['night'].min())} – "
          f"{_day(cohort['night'].max())}." if len(cohort) else "Empty cohort.", "",
          "Sources of the confirming read: " + ", ".join(f"{k} {int(n)}" for k, n in
                                                         cohort['source'].value_counts().sort_index().items())
          + ". Every prediction is `historical_replay` (computed now from data cut at the decision); "
          "none is taken from a prediction recorded live.", ""]

    L += ["## Features", "",
          "Coverage and distribution on the cohort (no outcomes involved). Missing values are never zeros; each "
          "has a missing flag in B3.", ""]
    rows = []
    for name, col, miss in (('offer_exposure_prior', 'offer_exposure_prior', 'exp_missing'),
                            ('last_game_surprise', 'last_game_surprise', 'surprise_missing'),
                            ('min_dev (diagnostic)', 'min_dev', None), ('fga_dev (diagnostic)', 'fga_dev', None)):
        s = cohort[col].dropna()
        rows.append({'feature': name, 'available': f"{len(s)} / {len(cohort)}",
                     'mean': _f(s.mean() if len(s) else np.nan, '{:.3f}'),
                     'p10': _f(s.quantile(.1) if len(s) else np.nan, '{:.3f}'),
                     'median': _f(s.median() if len(s) else np.nan, '{:.3f}'),
                     'p90': _f(s.quantile(.9) if len(s) else np.nan, '{:.3f}')})
    L += _table(rows, ['feature', 'available', 'mean', 'p10', 'median', 'p90']) + [""]
    both = int(((cohort['exp_missing'] == 0) & (cohort['surprise_missing'] == 0)).sum())
    L += [f"Both features available: {both} lines. Exposure: denominator ≥ {cfg['exposure_min_den']} earlier "
          f"qualifying games (mean numerator {_f(cohort['exp_num'].mean(), '{:.2f}')}, denominator "
          f"{_f(cohort['exp_den'].mean(), '{:.2f}')}, games of unknown pool membership "
          f"{int(cohort['exp_unknown'].sum())}). Exposure in the offer is not fan popularity or betting volume.", ""]

    L += ["## Walk-forward blocks", "",
          f"Whole NBA nights; the first {cfg['warmup_nights']} settled nights only train, then blocks of "
          f"{cfg['block_nights']} nights anchored at the first night, each predicted by models fitted on the nights "
          f"before it. The final test is the last whole blocks covering at least "
          f"max({cfg['final_test_min_nights']}, {cfg['final_test_share']:.0%} of the nights). Nothing was tuned on "
          "the development blocks: every setting is in the configuration. Two disclosed changes were made after a "
          "first development run, before the outputs were committed (config.py): (1) the final test was the last 8 "
          "nights exactly, which let a night added later move earlier blocks; that run was also `inconclusive`, "
          "but its final-block B3 − B2 log loss had the other sign from the anchored grid's (−0.0030 [−0.0147, "
          "+0.0062] against +0.0036 [−0.0092, +0.0130]; both include 0): read the sign as noise; (2) reads of runs that the run log shows "
          "lasting longer than the allowance count only once the run ended.", ""]
    rows = [{'segment': f['segment'], 'block nights': f"{f['block_nights'][0]} – {f['block_nights'][-1]} "
                                                       f"({len(f['block_nights'])})",
             'trained on': f"{f['train_lines']} lines, {f['train_nights']} nights through {f['train_last_night']}",
             'B1 pool': (f"{f['b1_pool_lines']} lines (Superbet through {f['b1_superbet_last']})"
                         if 'b1_pool_lines' in f else '—')} for f in r['fits']]
    L += _table(rows, ['segment', 'block nights', 'trained on', 'B1 pool']) + [""]
    if r['fits']:
        last = r['fits'][-1]
        L += [f"Last block's B3 terms (standardised; ridge λ = {cfg['ridge_lambda']} on the new terms): "
              + ", ".join(f"{k} {val:+.3f}" for k, val in last['b3'].items())
              + f". B2: intercept {last['b2'][0]:+.3f}, slope {last['b2'][1]:.3f}."
              + (f" B1 calibration: a {last['b1']['a']:.3f}, b {last['b1']['b']:.3f}." if 'b1' in last else ""), ""]
    L += [("B1 unavailable: " + r['b1_unavailable']) if r['b1_unavailable'] else
          "B1: the current model's raw chance replayed at each decision (games before the night, RotoWire by the "
          "decision, an explicit calibration so calibration.json is never read), calibrated per block on what "
          "production pools: Unibet 2022/23 and the Superbet lines settled before the block.", ""]
    rc = r.get('replay_check')
    if rc:
        L += [f"Replay check: on {rc['lines']} lines whose confirming read was a priced snapshot with the same "
              f"line and odds, B1's raw chance matches the production replay within 0.5 pp on "
              f"{_f(100 * rc.get('share_within_0.5pp', np.nan), '{:.0f}')}% (median |Δ| "
              f"{_f(rc.get('median_abs_pp', np.nan), '{:.2f}')} pp, max {_f(rc.get('max_abs_pp', np.nan), '{:.2f}')} "
              "pp). A difference can only come from an input, e.g. a RotoWire version saved between the read and the "
              "decision.", ""]

    for segment, title in (('final', 'Final test block'), ('development', 'Development blocks (diagnostic only)')):
        s = r[segment]
        L += [f"## {title}", "", "### Forecast", ""]
        L += _forecast_lines(s['forecast'], models, "All settled lines every model priced (missing features flagged)")
        L += _forecast_lines(s['forecast_common'], models, "Only the lines with both features available")
        L += ["A gain on all lines that doesn't hold on the lines with both features comes from the missing flags, "
              "not from "
              "exposure or surprise, and isn't evidence for them.", ""]
        if segment == 'final' and len(s['calibration']):
            L += ["Calibration (deciles of each model's predicted Over chance):", ""]
            cal = s['calibration'].assign(**{'predicted %': s['calibration']['predicted %'].map('{:.1f}'.format),
                                             'observed %': s['calibration']['observed %'].map('{:.1f}'.format)})
            L += _table(cal.to_dict('records'), list(cal.columns)) + [""]
        L += ["### Selection: at most one pick per game", "",
              "Each model takes the side with its highest chance to win among the game's lines in the band, at the "
              "game's own decision moment; ties go to the higher odds, then the lower player id, then Over. Bands "
              "are separate scenarios, never summed. Hit % is of settled picks; Δ odds shows how much of a "
              "difference in hit rate is just shorter prices.", ""]
        L += _selection_lines(s['selection'], models, primary)
        L += ["### Net return (superbet_standard: 12% of the stake kept)", ""]
        L += _roi_lines(s['selection'], models)

    L += ["## What this does not settle", "",
          "- Exposure in the offer is Superbet's choice of whom to price, not how popular a player is or how much "
          "is bet on him.",
          "- A suspended market and an unoffered one look the same in the saved reads (only active odds are "
          "saved); a read missing for a game makes its exposure unknown, never lower.",
          "- It's a replay on data saved by an app that ran when the computer was on: games without a fresh T−60 "
          "read are missing, and they aren't missing at random (late nights, sleeping laptop).",
          "- The stats have no availability time; only games of earlier ET dates are used.",
          "- Hit rate and log loss are on a few weeks of one bookmaker and one market; a better hit rate at the "
          "same odds is not a better return after the 12% stake tax, and neither is a better log loss.",
          "- Nothing here changes the production model, the decisions, ADMITTED_THRESHOLD, the calibration or "
          "the stakes.", ""]
    return "\n".join(L)
