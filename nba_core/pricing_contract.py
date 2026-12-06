"""The one pathway for a bet's probability, distribution, break-even, tax and expected return (dashboard v3).

It wraps the existing calculations (metrics.break_even, metrics.expected_return_100, models.price_props' columns);
it never prices a line in its own way, so v3 shows exactly the numbers v2 and the snapshots compute.

Probabilities of one evaluated side
  p_win   the calibrated chance the side wins (models.line_sides, 'p win %')
  p_push  the chance the result lands on a whole-number line, stake returned ('p push %'; 0 on a half-point line)
  p_lose  1 − p_win − p_push
These three sum to 1 and are the only probabilities a decision or a display uses.

Money (the stake basis)
  The user pays 100 PLN. Superbet keeps 12% as tax, so 88 PLN is the stake that works (alpha = 0.88 in
  superbet_standard). A win pays 88 × odds, a push returns the 100 paid, a loss loses the 100 paid.
  break_even_pct  the chance the side needs for an average result of zero: 100 × (1 − p_push) / (alpha × odds)
  margin_pp       p_win in percent − break_even_pct ('edge net pp' in price_props)
  ev_net_100      the average profit (or loss) per 100 PLN paid, net of the 100: 100 × (p_win × alpha × odds +
                  p_push − 1) ('ev net 100' in price_props)
Every decision and ranking uses these unrounded; rounding happens only where a page prints them.

Tax modes: DECISION_PROFILE (superbet_standard) is the only mode for decisions. ANALYSIS_PROFILE (superbet_no_tax,
a promotion that waives the tax) exists for comparison only: a page shows it under an 'analysis mode' banner, and
nothing evaluated with it is saved or called qualifying.

The distribution shown for a line (display_pmf) takes its SHAPE from the count model the pricing uses
(metrics.count_pmf, the player's results around the projection) and rescales the three regions (winning results,
the push result, losing results) to p_win, p_push and p_lose. Its shaded area therefore equals the card's chance
exactly; the calibrated chance, not the raw count model, is the probability (the pricing blends the count model with
the player's hit rate and calibrates the result against the market).
"""
import math
from typing import Dict, Optional

import numpy as np
import pandas as pd

from metrics import (SUPERBET_NO_TAX, SUPERBET_STANDARD, alpha, break_even, count_params, count_pmf,
                     expected_return_100)

DECISION_PROFILE = SUPERBET_STANDARD
ANALYSIS_PROFILE = SUPERBET_NO_TAX
# the distribution is drawn out to where the count model has this little mass left
TAIL_MASS = 1e-6
MAX_COUNT = 250
WIN, PUSH, LOSE = 'win', 'push', 'lose'


def economics(p_win: float, p_push: float, odds: float, profile: str = DECISION_PROFILE) -> Dict:
    """Every money number of one side, unrounded: {p_win, p_push, p_lose, odds, alpha, cost_profile,
    break_even_pct, margin_pp, ev_net_100}. p_win and p_push are chances (0–1). NaN numbers stay NaN."""
    p_win, p_push, odds = float(p_win), float(p_push or 0.0), float(odds)
    be = 100 * float(break_even(odds, profile, p_push))
    return {'p_win': p_win, 'p_push': p_push, 'p_lose': 1 - p_win - p_push, 'odds': odds, 'alpha': alpha(profile),
            'cost_profile': profile, 'break_even_pct': be, 'margin_pp': 100 * p_win - be,
            'ev_net_100': float(expected_return_100(p_win, odds, profile, p_push))}


def from_priced_row(row, profile: str = DECISION_PROFILE) -> Dict:
    """economics() of the evaluated side of one models.price_props row ('p win %', 'p push %', 'side odds')."""
    push = row.get('p push %', 0.0)
    push = 0.0 if push is None or pd.isna(push) else push / 100
    return economics(row['p win %'] / 100, push, row['side odds'], profile)


def chance_words(p: float) -> int:
    """'about N in 10' for a chance: N = round(10 × p), at least 1 and at most 9 for chances strictly between 0
    and 1, so 0.97 never reads as a certain 10 in 10."""
    n = int(math.floor(10 * float(p) + 0.5))
    return min(max(n, 1), 9) if 0 < p < 1 else n


def regions(k: np.ndarray, line: float, side: str) -> np.ndarray:
    """WIN / PUSH / LOSE of each result k for `side` of `line`: Over wins above the line, Under below it; a result
    exactly on a whole-number line is a push."""
    above, on = k > line, k == line
    win = above if side == 'Over' else ~above & ~on
    return np.where(win, WIN, np.where(on, PUSH, LOSE))


def display_pmf(values: pd.Series, line: float, proj_avg: Optional[float], side: str, p_win: float,
                p_push: float = 0.0) -> pd.DataFrame:
    """The distribution to draw for one evaluated side: columns k (the result), prob, region (WIN / PUSH / LOSE).

    The shape is metrics.count_pmf around the projection with the player's own spread (metrics.count_params, as
    prop_probability fits it), drawn out to TAIL_MASS. Each region's probabilities are then scaled so the region
    sums to p_win, p_push and 1 − p_win − p_push: the shaded area equals the card's chance. A region the count
    model gives no mass gets its whole chance on the result nearest the line. Empty when values has fewer than 3
    results (the pricing has no distribution then)."""
    if len(values) < 3 or pd.isna(p_win):
        return pd.DataFrame(columns=['k', 'prob', 'region'])
    centre, var = count_params(values, proj_avg)
    k_max = max(int(math.floor(line)) + 2, 1)
    while True:
        pmf = count_pmf(centre, var, k_max)
        if 1 - pmf.sum() <= TAIL_MASS or k_max >= MAX_COUNT:
            break
        k_max = min(2 * k_max, MAX_COUNT)
    k = np.arange(len(pmf))
    region = regions(k, line, side)
    p_push = float(p_push or 0.0)
    target = {WIN: float(p_win), PUSH: p_push, LOSE: 1 - float(p_win) - p_push}
    prob = np.zeros(len(pmf))
    for name, chance in target.items():
        part = region == name
        if chance <= 0 or not part.any():
            continue
        mass = pmf[part].sum()
        if mass > 0:
            prob[part] = pmf[part] * (chance / mass)
        else:
            nearest = np.flatnonzero(part)[np.argmin(np.abs(k[part] - line))]
            prob[nearest] = chance
    return pd.DataFrame({'k': k, 'prob': prob, 'region': region})
