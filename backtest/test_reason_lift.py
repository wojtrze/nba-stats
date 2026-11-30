"""The Superbet-first verdict rule of backtest/reason_lift.py (decided 2026-11-30): only the Superbet nights after
D judge, at 99%, after MIN_NIGHTS nights; 2022/23 is information only."""
import pandas as pd

from backtest.reason_lift import (D, EVALUATION, FEATURES, MIN_NIGHTS, NOT_TESTABLE, report, split_at,
                                  verdicts)
from reasons import LIFT, NO_LIFT, UNTESTED, WAIT


def _table(nights=MIN_NIGHTS, low=-0.002, high=-0.001, beta=0.2, **override):
    rows = []
    for f in FEATURES:
        r = {'feature': f, 'lines': 500, 'nights': nights, 'beta': beta, 'vs model': (low + high) / 2,
             'range low': low, 'range high': high}
        r.update(override.get(f, {}))
        rows.append(r)
    return pd.DataFrame(rows)


def test_lift_needs_the_superbet_range_below_zero_after_enough_nights():
    v = verdicts({EVALUATION: _table()})
    assert all(v[f]['status'] == LIFT for f in FEATURES)
    assert v['minutes']['over_sign'] == 1


def test_a_range_reaching_zero_is_no_lift_and_the_beta_sign_gives_the_direction():
    v = verdicts({EVALUATION: _table(low=-0.002, high=0.0, beta=-0.3)})
    assert all(v[f]['status'] == NO_LIFT for f in FEATURES)
    v = verdicts({EVALUATION: _table(beta=-0.3)})
    assert v['venue']['over_sign'] == -1


def test_too_few_nights_or_no_evaluation_waits():
    v = verdicts({EVALUATION: _table(nights=MIN_NIGHTS - 1)})
    assert all(v[f]['status'] == WAIT for f in FEATURES)
    assert '9 of the 10' in v['rest']['why']
    v = verdicts({})
    assert all(v[f]['status'] == WAIT for f in FEATURES)
    # a feature the evaluation couldn't compute (too few lines: no range)
    v = verdicts({EVALUATION: _table(**{'vs_opp': {'range high': float('nan')}})})
    assert v['vs_opp']['status'] == WAIT and v['hits_l10']['status'] == LIFT


def test_2022_never_decides():
    """A 2022/23 range below 0 doesn't admit a feature the Superbet evaluation doesn't, and a 2022 range above 0
    doesn't block one it does."""
    v = verdicts({'2022': _table(nights=77), EVALUATION: _table(high=0.001)})
    assert all(v[f]['status'] == NO_LIFT for f in FEATURES)
    v = verdicts({'2022': _table(nights=77, low=0.001, high=0.002), EVALUATION: _table()})
    assert all(v[f]['status'] == LIFT for f in FEATURES)
    assert v['minutes']['beta_2022'] == 0.2


def test_untestable_features_stay_untested():
    v = verdicts({EVALUATION: _table()})
    assert all(v[f]['status'] == UNTESTED for f in NOT_TESTABLE)


def test_split_at_keeps_d_in_recognition():
    lines = pd.DataFrame({'game_date': pd.to_datetime([D, pd.Timestamp(D) + pd.Timedelta(days=1)])})
    before, after = split_at(lines)
    assert len(before) == 1 and len(after) == 1 and before['game_date'].iloc[0] == pd.Timestamp(D)


def test_report_puts_the_deciding_table_first():
    results = {'2022': _table(nights=77), EVALUATION: _table()}
    text = report(results, verdicts(results))
    assert text.index('evaluation') < text.index('information only')
