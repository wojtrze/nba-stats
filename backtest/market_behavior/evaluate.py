"""Scores, the paired bootstrap over whole nights and the verdict.

Both models of a pair are scored on the same lines (or the same games' picks), and every bootstrap draw resamples
the same nights for both: several props of one game, or the two sides of one line, are never treated as
independent trials.
"""
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

EPS = 1e-4


def log_loss(p, y) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), EPS, 1 - EPS)
    y = np.asarray(y, dtype=float)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def brier(p, y) -> np.ndarray:
    return (np.asarray(p, dtype=float) - np.asarray(y, dtype=float)) ** 2


def night_draws(nights: List, cfg: Dict) -> np.ndarray:
    """The bootstrap's draws of night positions (draws × nights), from the configuration's seed, shared by every
    comparison on the same nights."""
    rng = np.random.default_rng(cfg['seed'])
    return rng.integers(0, len(nights), size=(cfg['bootstrap_draws'], len(nights)))


def paired_mean(diff: pd.Series, nights: pd.Series, cfg: Dict) -> Dict:
    """Mean of a per-line difference over lines and its 95% interval, resampling whole nights."""
    per = pd.DataFrame({'night': nights.values, 'd': diff.values}).groupby('night')['d'].agg(['sum', 'size'])
    if per.empty:
        return {'mean': np.nan, 'low': np.nan, 'high': np.nan, 'nights': 0}
    idx = night_draws(list(per.index), cfg)
    stat = per['sum'].values[idx].sum(axis=1) / per['size'].values[idx].sum(axis=1)
    low, high = np.percentile(stat, [2.5, 97.5])
    return {'mean': float(diff.mean()), 'low': float(low), 'high': float(high), 'nights': int(len(per))}


def forecast(pred: pd.DataFrame, models: List[str], cfg: Dict) -> Dict:
    """Log loss and Brier of each model on the settled lines every model priced, and B3's paired differences."""
    t = pred.dropna(subset=['over_won'] + [f'p_{m}' for m in models])
    out = {'lines': int(len(t)), 'nights': int(t['night'].nunique()), 'scores': {}, 'diff': {}}
    if t.empty:
        return out
    ll = {m: pd.Series(log_loss(t[f'p_{m}'], t['over_won']), index=t.index) for m in models}
    br = {m: pd.Series(brier(t[f'p_{m}'], t['over_won']), index=t.index) for m in models}
    out['scores'] = {m: {'log_loss': float(ll[m].mean()), 'brier': float(br[m].mean())} for m in models}
    for m in models:
        if m == 'b3':
            continue
        out['diff'][m] = {'log_loss': paired_mean(ll['b3'] - ll[m], t['night'], cfg),
                          'brier': paired_mean(br['b3'] - br[m], t['night'], cfg)}
    return out


def calibration_table(pred: pd.DataFrame, models: List[str], bins: int = 10) -> pd.DataFrame:
    """Per model and predicted-chance decile (of the settled lines every model priced): lines, mean predicted
    Over chance, observed Over rate."""
    t = pred.dropna(subset=['over_won'] + [f'p_{m}' for m in models])
    rows = []
    for m in models:
        if t.empty:
            break
        q = pd.qcut(t[f'p_{m}'].rank(method='first'), min(bins, len(t)), labels=False)
        for k, g in t.groupby(q):
            rows.append({'model': m.upper(), 'decile': int(k) + 1, 'lines': len(g),
                         'predicted %': 100 * g[f'p_{m}'].mean(), 'observed %': 100 * g['over_won'].mean()})
    return pd.DataFrame(rows)


def selection_summary(picks: pd.DataFrame, games_pool: int) -> Dict:
    s = picks[picks['result'].isin(['win', 'loss'])]
    n = len(s)
    return {'picks': int(len(picks)), 'settled': int(n), 'wins': int((s['result'] == 'win').sum()),
            'voids': int((picks['result'] == 'void').sum()), 'open': int(picks['result'].isna().sum()),
            'hit %': 100 * (s['result'] == 'win').mean() if n else np.nan,
            'coverage %': 100 * len(picks) / games_pool if games_pool else np.nan,
            'avg odds': float(picks['odds'].mean()) if len(picks) else np.nan,
            'avg break-even net %': 100 * float(s['break_even_net'].mean()) if n else np.nan,
            'ROI net %': 100 * float(s['profit_net'].sum() / n) if n else np.nan,
            'nights': int(picks['night'].nunique())}


def paired_selection(a: pd.DataFrame, b: pd.DataFrame, cfg: Dict) -> Dict:
    """B3's picks (a) against another model's (b) in one scenario: differences in hit rate (pp), hit rate minus
    break-even (pp), average odds and net ROI (%), with 95% intervals resampling the same nights for both."""
    nights = sorted(set(a['night']) | set(b['night']))
    if not nights:
        return {}

    def per_night(p):
        s = p[p['result'].isin(['win', 'loss'])]
        g = s.groupby('night')
        return pd.DataFrame({'n': g.size(), 'w': g['result'].apply(lambda r: (r == 'win').sum()),
                             'be': g['break_even_net'].sum(), 'profit': g['profit_net'].sum(),
                             'odds': g['odds'].sum()}).reindex(nights, fill_value=0)
    pa, pb = per_night(a), per_night(b)
    idx = night_draws(nights, cfg)

    def stats(p, rows=None):
        v = {c: (p[c].values[rows].sum(axis=-1) if rows is not None else p[c].values.sum()) for c in p}
        with np.errstate(invalid='ignore', divide='ignore'):
            return {'hit': 100 * v['w'] / v['n'], 'hit_be': 100 * (v['w'] - v['be']) / v['n'],
                    'roi': 100 * v['profit'] / v['n'], 'odds': v['odds'] / v['n']}
    full_a, full_b = stats(pa), stats(pb)
    boot_a, boot_b = stats(pa, idx), stats(pb, idx)
    out = {}
    for k in ('hit', 'hit_be', 'roi', 'odds'):
        d = boot_a[k] - boot_b[k]
        d = d[np.isfinite(d)]
        low, high = (np.percentile(d, [2.5, 97.5]) if len(d) else (np.nan, np.nan))
        out[k] = {'mean': float(full_a[k] - full_b[k]), 'low': float(low), 'high': float(high)}
    return out


def verdict(final_forecast: Dict, final_selection: Dict, counts: Dict, models: List[str], cfg: Dict) -> Dict:
    """The frozen rule (config): improved_selection / forecast_only / no_improvement / inconclusive, with why."""
    why = []
    if counts['nights'] < cfg['min_final_nights']:
        why.append(f"final block has {counts['nights']} nights (< {cfg['min_final_nights']})")
    if counts['lines'] < cfg['min_final_lines']:
        why.append(f"final block has {counts['lines']} settled lines every model priced (< {cfg['min_final_lines']})")
    if counts['picks'] < cfg['min_final_picks']:
        why.append(f"primary band: the model with the fewest settled picks has {counts['picks']} "
                   f"(< {cfg['min_final_picks']})")
    if why:
        return {'verdict': 'inconclusive', 'why': why}
    d_ll, d_hit = cfg['min_log_loss_gain'], cfg['min_hit_gain_pp']
    bases = [m for m in models if m != 'b3']
    ll = final_forecast['diff'].get('b2', {}).get('log_loss', {})
    sel = {m: final_selection.get(m, {}).get('hit', {}) for m in bases}
    selection_better = all(s and s['mean'] >= d_hit and s['low'] > 0 for s in sel.values())
    forecast_better = bool(ll) and ll['mean'] <= -d_ll and ll['high'] < 0
    if selection_better:
        return {'verdict': 'improved_selection', 'why': [f"B3's hit rate beats {', '.join(b.upper() for b in bases)} "
                                                         f"by ≥ {d_hit} pp with the interval above 0"]}
    if forecast_better:
        return {'verdict': 'forecast_only', 'why': [f"B3's log loss beats B2 by {-ll['mean']:.4f} (interval below 0) "
                                                    f"but the selection doesn't clear the bar"]}
    no_forecast = bool(ll) and ll['low'] > -d_ll
    no_selection = all(s and s['high'] < d_hit for s in sel.values())
    if no_forecast and no_selection:
        return {'verdict': 'no_improvement', 'why': ["the intervals rule out a gain of the minimum size in both "
                                                     "log loss (vs B2) and hit rate"]}
    return {'verdict': 'inconclusive', 'why': ["the intervals neither show nor rule out a gain of the minimum size"]}
