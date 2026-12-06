"""The financial and probability contract of dashboard v3: one pathway, the same numbers as the pricing, a drawn
distribution whose shaded area is the card's chance."""
import math
import os

import numpy as np
import pandas as pd
import pytest

from nba_core import pricing_contract as pc
from metrics import SUPERBET_STANDARD, count_over, count_pmf, side_profit  # noqa: E402  (nba_core set the path)
from models import price_line  # noqa: E402

RECEIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tests', 'fixtures',
                        'superbet_receipts.csv')


def _count_over_before_refactor(mean, var, line):
    """count_over exactly as it was before count_pmf shared its law (commit 94b818f)."""
    mean = max(float(mean), 1e-6)
    k_max = math.floor(line)
    if k_max < 0:
        return 1.0
    if var > mean * 1.0001:
        r, q = mean ** 2 / (var - mean), 1 - mean / var
        pmf = math.exp(r * math.log(1 - q))
        step = lambda k: (k + r) / (k + 1) * q  # noqa: E731
    else:
        pmf = math.exp(-mean)
        step = lambda k: mean / (k + 1)  # noqa: E731
    cdf = pmf
    for k in range(k_max):
        pmf *= step(k)
        cdf += pmf
    return min(max(1 - cdf, 0.0), 1.0)


CASES = [(22.4, 41.0, 22.5), (22.4, 41.0, 22.0), (5.1, 3.2, 4.5), (1.3, 2.9, 0.5), (0.0, 0.0, 0.5),
         (30.0, 30.0, 29.5), (8.7, 20.5, 12.0), (2.2, 2.2001, 1.5)]


@pytest.mark.parametrize('mean,var,line', CASES)
def test_count_over_is_unchanged_by_the_refactor(mean, var, line):
    assert count_over(mean, var, line) == _count_over_before_refactor(mean, var, line)


@pytest.mark.parametrize('mean,var,line', CASES)
def test_count_pmf_tail_equals_count_over(mean, var, line):
    pmf = count_pmf(mean, var, 400)
    tail = 1 - pmf[:math.floor(line) + 1].sum()
    assert tail == pytest.approx(count_over(mean, var, line), abs=1e-9)


def _values():
    return pd.Series([18, 25, 22, 31, 19, 24, 27, 16, 23, 29, 21, 26], dtype=float)


@pytest.mark.parametrize('line,over,under', [(22.5, 1.85, 1.95), (23.0, 1.90, 1.90), (24.0, 2.30, 1.60)])
def test_economics_equal_the_pricing_columns(line, over, under):
    row = price_line(_values(), line, 23.4, over, under, None, SUPERBET_STANDARD)
    got = pc.from_priced_row(row)
    assert got['break_even_pct'] == pytest.approx(row['break-even net %'], abs=1e-12)
    assert got['margin_pp'] == pytest.approx(row['edge net pp'], abs=1e-12)
    assert got['ev_net_100'] == pytest.approx(row['ev net 100'], abs=1e-12)
    assert got['p_win'] + got['p_push'] + got['p_lose'] == pytest.approx(1.0, abs=1e-12)
    assert got['alpha'] == 0.88 and got['cost_profile'] == SUPERBET_STANDARD


def test_a_whole_number_line_has_a_push_and_a_half_point_line_has_none():
    whole = pc.from_priced_row(price_line(_values(), 23.0, 23.4, 1.9, 1.9, None))
    half = pc.from_priced_row(price_line(_values(), 22.5, 23.4, 1.9, 1.9, None))
    assert whole['p_push'] > 0
    assert half['p_push'] == 0


def test_stake_basis_worked_example():
    # 100 PLN paid, 88 staked at 2.00: a win pays 176. p_win 0.6, no push: 0.6 × 176 − 100 = 5.6
    got = pc.economics(0.6, 0.0, 2.0)
    assert got['ev_net_100'] == pytest.approx(5.6)
    assert got['break_even_pct'] == pytest.approx(100 / 1.76)
    # a push returns the stake: break-even needs less winning chance
    with_push = pc.economics(0.6, 0.1, 2.0)
    assert with_push['break_even_pct'] == pytest.approx(100 * 0.9 / 1.76)
    assert with_push['ev_net_100'] == pytest.approx(100 * (0.6 * 1.76 + 0.1 - 1))


def test_the_analysis_profile_is_untaxed_and_not_the_decision_profile():
    assert pc.DECISION_PROFILE == SUPERBET_STANDARD
    assert pc.economics(0.6, 0, 2.0, pc.ANALYSIS_PROFILE)['ev_net_100'] == pytest.approx(20.0)


@pytest.mark.parametrize('line,side', [(22.5, 'Over'), (22.5, 'Under'), (23.0, 'Over'), (23.0, 'Under'),
                                       (0.5, 'Over'), (40.5, 'Under')])
def test_the_drawn_regions_sum_to_the_cards_chances(line, side):
    values = _values()
    row = price_line(values, line, 23.4, 1.9, 1.9, None)
    p_win = row['p win %'] / 100 if row['side'] == side else 1 - row['p win %'] / 100 - row['p push %'] / 100
    p_push = row['p push %'] / 100
    pmf = pc.display_pmf(values, line, 23.4, side, p_win, p_push)
    by = pmf.groupby('region')['prob'].sum()
    assert by.get(pc.WIN, 0.0) == pytest.approx(p_win, abs=1e-9)
    assert by.get(pc.PUSH, 0.0) == pytest.approx(p_push, abs=1e-9)
    assert by.get(pc.LOSE, 0.0) == pytest.approx(1 - p_win - p_push, abs=1e-9)
    assert pmf['prob'].sum() == pytest.approx(1.0, abs=1e-9)
    if float(line).is_integer():
        assert (pmf.loc[pmf['region'] == pc.PUSH, 'k'] == line).all()
    else:
        assert pc.PUSH not in set(pmf['region'])


def test_regions_follow_the_side():
    k = np.arange(6)
    assert list(pc.regions(k, 2.5, 'Over')) == ['lose'] * 3 + ['win'] * 3
    assert list(pc.regions(k, 2.5, 'Under')) == ['win'] * 3 + ['lose'] * 3
    assert list(pc.regions(k, 2.0, 'Over')) == ['lose', 'lose', 'push', 'win', 'win', 'win']
    assert list(pc.regions(k, 2.0, 'Under')) == ['win', 'win', 'push', 'lose', 'lose', 'lose']


def test_no_distribution_with_fewer_than_three_results():
    assert pc.display_pmf(pd.Series([10.0, 12.0]), 10.5, 11, 'Over', 0.5).empty


@pytest.mark.parametrize('p,n', [(0.58, 6), (0.54, 5), (0.97, 9), (0.02, 1), (0.0, 0), (1.0, 10), (0.449, 4)])
def test_chance_words(p, n):
    assert pc.chance_words(p) == n


def test_superbet_receipts_settle_to_the_paid_amount():
    """Real Superbet bet receipts (tests/fixtures/superbet_receipts.csv: paid, odds, result, payout) settle to the
    amount Superbet actually paid, through the same settlement the record uses."""
    receipts = pd.read_csv(RECEIPTS)
    if receipts.empty:
        pytest.skip('no Superbet receipts recorded yet in tests/fixtures/superbet_receipts.csv')
    profit = side_profit(receipts['result'], receipts['odds'], SUPERBET_STANDARD)
    expected_payout = (receipts['paid'] * (1 + profit)).round(2)
    assert list(expected_payout) == list(receipts['payout'].round(2))
