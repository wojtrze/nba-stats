"""The experiment end to end: load the saved data, build the cohort, the features and the four models' out-of-sample
predictions, select, score, and write config, records, predictions, picks and the report to their own folder.
Reads only; the only files written are in the output folder."""
import json
import logging
import os
import subprocess
from typing import Dict, Optional

import numpy as np
import pandas as pd

from . import cohort as cohort_mod
from . import evaluate, features, models, selection
from .config import config_hash

log = logging.getLogger(__name__)

OUT_ROOT = os.path.join('data', 'backtest', 'market_behavior')
RUN_LOG = os.path.join('data', 'run_log.csv')
PROP_COLUMNS = ['fetched_at', 'name', 'name_ESPN', 'home', 'away', 'bet_type', 'line', 'event_id', 'start_time',
                'over_odds', 'under_odds', 'model_version', 'prediction_origin', 'raw_over_pct']


def load_inputs(season: int, with_b1: bool = True) -> Dict:
    """Every saved input, read once (nothing is written)."""
    from espn_scraper import SEASONS
    from espn_scraper.storage import load_games, load_player_gamelogs, load_snapshot, snapshot_exists
    from models import prepare_logs
    read = lambda name, **kw: load_snapshot(name, season, display_names=False, **kw) \
        if snapshot_exists(name, season) else pd.DataFrame()
    props = read('superbet_props', columns=PROP_COLUMNS)
    logs = prepare_logs(load_player_gamelogs(sorted(SEASONS)))
    games = load_games(sorted(SEASONS))
    inputs = {'props': props, 'quotes': read('superbet_prop_quotes'), 'event_fetches': read('superbet_event_fetches'),
              'rotowire': read('rotowire_lineups'), 'replay': read('superbet_props_replay'),
              'logs': logs, 'games': games, 'b1_sources': None, 'b1_unavailable': None,
              'run_log': pd.read_csv(RUN_LOG) if os.path.exists(RUN_LOG) else pd.DataFrame()}
    if with_b1:
        inputs.update(b1_inputs(logs, games))
    return inputs


def b1_inputs(logs: pd.DataFrame, games: pd.DataFrame) -> Dict:
    """What B1's walk-forward calibration pools (as production does): Unibet 2022/23 lines and the settled Superbet
    lines, both priced by the current MODEL_VERSION; or why B1 can't be replayed fairly."""
    from backtest.calibrate import LINES_FILE, _superbet_sources, lines_2022
    from nightly import MODEL_VERSION
    l22 = lines_2022(LINES_FILE) if os.path.exists(LINES_FILE) else pd.DataFrame()
    if l22.empty:
        return {'b1_sources': None, 'b1_unavailable': f"no Unibet 2022/23 lines priced by model {MODEL_VERSION} "
                                                      f"(run python -m backtest.run): production's calibration "
                                                      f"pool can't be rebuilt"}
    return {'b1_sources': {'lines_2022': l22, 'superbet': _superbet_sources(logs, games)}, 'b1_unavailable': None}


def run(inputs: Dict, cfg: Dict, with_b1: bool = True, progress=None) -> Dict:
    """Everything the report shows, computed from `inputs` (load_inputs' shape) and the configuration."""
    logs, games = inputs['logs'], inputs['games']
    props = inputs['props']
    if 'model_version' not in props:
        props = props.assign(model_version=None, prediction_origin=None, raw_over_pct=np.nan)
    built = cohort_mod.build(props, inputs['quotes'], inputs['event_fetches'], logs, games, cfg,
                             inputs.get('run_log'))
    events, candidates = built['events'], built['records']
    rotowire = cohort_mod.prepare_rotowire(inputs['rotowire'])
    in_cohort = candidates[candidates['exclusion_reason'].isna()].copy()
    labelled = cohort_mod.label(in_cohort, logs, games)
    labelled = features.add(labelled, events, candidates, logs, rotowire, cfg)
    labelled['p_b0'] = labelled['p_market_over']

    b1_unavailable = inputs.get('b1_unavailable') if with_b1 else "B1 not requested (--no-b1)"
    b1_sources = inputs.get('b1_sources') if with_b1 else None
    if b1_sources is None and not b1_unavailable:
        b1_unavailable = "no calibration pool given"
    if b1_sources is not None:
        rw_ids = cohort_mod.prepare_rotowire(
            features._rotowire_ids(rotowire, logs, labelled['night'].unique()).drop(columns=['game_date_ts',
                                                                                              'fetched_ts']))
        labelled['b1_raw'] = models.b1_raw(labelled, logs, games, rw_ids, progress)
    else:
        labelled['b1_raw'] = np.nan
    wf = models.walk_forward(labelled, cfg, b1_sources)
    pred = wf['predictions'].merge(labelled[['event_id', 'name_ESPN', 'status', 'over_won', 'exp_missing',
                                             'surprise_missing']], on=['event_id', 'name_ESPN'], how='left')
    model_list = ['b0', 'b2', 'b3'] + (['b1'] if b1_sources is not None else [])
    model_list = sorted(model_list)

    result = {'cfg': cfg, 'hash': config_hash(cfg), 'events': events, 'candidates': candidates,
              'cohort': labelled, 'predictions': pred, 'fits': wf['fits'], 'blocks': wf['blocks'],
              'models': model_list, 'b1_unavailable': b1_unavailable,
              'funnel': cohort_mod.funnel(events, candidates)}
    return finish(result, inputs)


def finish(result: Dict, inputs: Dict) -> Dict:
    """Selection, scores and the verdict on run()'s predictions."""
    cfg, pred, labelled, model_list = result['cfg'], result['predictions'], result['cohort'], result['models']
    b1_sources = inputs.get('b1_sources') if 'b1' in model_list else None
    result['replay_check'] = replay_check(labelled, inputs.get('replay', pd.DataFrame())) \
        if b1_sources is not None else None

    side_rows = selection.sides(pred, labelled, model_list)
    picks = selection.all_picks(side_rows, model_list, cfg)
    result['picks'] = picks
    bands = cfg['odds_bands']
    primary = f"{cfg['primary_band'][0]:.2f}–{cfg['primary_band'][1]:.2f}"
    for segment in ('development', 'final'):
        seg_pred = pred[pred['segment'] == segment]
        common = seg_pred[(seg_pred['exp_missing'] == 0) & (seg_pred['surprise_missing'] == 0)]
        seg_sides = side_rows[side_rows['segment'] == segment]
        sel = {}
        for i, band in enumerate(bands):
            name = f"{band[0]:.2f}–{band[1]:.2f}"
            pool = selection.games_in_pool(seg_sides, band, i == len(bands) - 1)
            p = picks[(picks['segment'] == segment) & (picks['band'] == name)]
            sel[name] = {'games_in_pool': pool,
                         'summary': {m: evaluate.selection_summary(p[p['model'] == m], pool) for m in model_list},
                         'vs': {m: evaluate.paired_selection(p[p['model'] == 'b3'], p[p['model'] == m], cfg)
                                for m in model_list if m != 'b3'}}
        result[segment] = {'forecast': evaluate.forecast(seg_pred, model_list, cfg),
                           'forecast_common': evaluate.forecast(common, model_list, cfg),
                           'calibration': evaluate.calibration_table(seg_pred, model_list),
                           'selection': sel}
    fin = result['final']
    counts = {'nights': fin['forecast']['nights'], 'lines': fin['forecast']['lines'],
              'picks': min([fin['selection'][primary]['summary'][m]['settled'] for m in model_list] or [0])}
    result['verdict'] = evaluate.verdict(fin['forecast'], fin['selection'][primary]['vs'], counts, model_list, cfg)
    result['verdict_counts'] = counts
    return result


def replay_check(cohort: pd.DataFrame, replay: pd.DataFrame) -> Optional[Dict]:
    """B1's raw chances against the production replay of the same model (superbet_props_replay) on the lines whose
    confirming read was a priced snapshot with the same line and odds: how closely the experiment's replay matches.
    Differences come from inputs, e.g. a RotoWire version saved between the read and the decision."""
    from nightly import MODEL_VERSION
    if replay.empty or 'model_version' not in replay:
        return None
    r = replay[(replay['model_version'].astype(str) == MODEL_VERSION) & (replay['bet_type'] == 'PTS')]
    r = r.assign(confirmed_at=pd.to_datetime(r['fetched_at'], utc=True))[
        ['event_id', 'name_ESPN', 'confirmed_at', 'line', 'over_odds', 'under_odds', 'raw_over_pct']]
    m = cohort.merge(r, on=['event_id', 'name_ESPN', 'confirmed_at', 'line', 'over_odds', 'under_odds'])
    m = m.dropna(subset=['b1_raw', 'raw_over_pct'])
    if m.empty:
        return {'lines': 0}
    d = (m['b1_raw'] - m['raw_over_pct']).abs()
    return {'lines': int(len(m)), 'median_abs_pp': float(d.median()), 'share_within_0.5pp': float((d <= 0.5).mean()),
            'max_abs_pp': float(d.max())}


def _git_commit() -> Optional[str]:
    try:
        return subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None


def write(result: Dict, out_dir: str) -> Dict[str, str]:
    """config.json (with metadata), records, predictions, picks and report.md in out_dir; only out_dir is written."""
    from safe_io import atomic_write_text
    from .report import render
    os.makedirs(out_dir, exist_ok=True)
    paths = {k: os.path.join(out_dir, f) for k, f in (('config', 'config.json'), ('records', 'records.parquet'),
                                                       ('predictions', 'predictions.parquet'),
                                                       ('picks', 'picks.parquet'), ('report', 'report.md'))}
    from nightly import MODEL_VERSION
    meta = {'config': result['cfg'], 'config_hash': result['hash'], 'model_version': MODEL_VERSION,
            'git_commit': _git_commit(), 'run_at': pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'),
            'fits': result['fits'], 'b1_unavailable': result['b1_unavailable']}
    atomic_write_text(paths['config'], json.dumps(meta, indent=2, ensure_ascii=False, default=str))
    records = records_frame(result)
    records.to_parquet(paths['records'], index=False)
    result['predictions'].to_parquet(paths['predictions'], index=False)
    result['picks'].to_parquet(paths['picks'], index=False)
    atomic_write_text(paths['report'], render(result))
    return paths


def records_frame(result: Dict) -> pd.DataFrame:
    """Every candidate line, with its exclusion reason, and for the cohort its label and features."""
    cand = result['candidates']
    extra = [c for c in result['cohort'].columns if c not in cand.columns]
    rec = cand.merge(result['cohort'][['event_id', 'name_ESPN'] + extra], on=['event_id', 'name_ESPN'], how='left')
    for c in rec.columns:
        if rec[c].dtype == object:
            rec[c] = rec[c].astype(str).where(rec[c].notna(), None)
    return rec
