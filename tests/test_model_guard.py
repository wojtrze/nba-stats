"""backtest.model_guard: the paired comparison on small frames (default run), and the current code against the
saved baseline (python -m pytest -m model, about 5 minutes: before merging a change to the model).
Run with: python -m pytest tests"""
import numpy as np
import pandas as pd
import pytest

from backtest import model_guard as mg


def _lines(n_nights=8, per_night=40, seed=0, source='superbet'):
    rng = np.random.default_rng(seed)
    rows = []
    for night in range(n_nights):
        for i in range(per_night):
            line = float(rng.integers(5, 30)) + 0.5
            actual = float(rng.poisson(line))
            rows.append({'source': source, 'game_date': f'2026-11-{night + 1:02d}', 'player_id_ESPN': i,
                         'bet_type': 'PTS', 'line': line, 'actual': actual, 'over': int(actual > line),
                         'p_over': 0.5, 'market_over': 0.5, 'proj': line})
    return pd.DataFrame(rows)


def test_the_same_numbers_are_the_same():
    base = _lines()
    result = mg.compare(base.copy(), base)
    assert result['verdict'] == 'same' and result['sources']['superbet']['common'] == len(base)


def test_projections_much_further_off_are_worse():
    base = _lines()
    off = base.assign(proj=base['proj'] + 6)                         # every projection 6 points off
    result = mg.compare(off, base)
    assert result['sources']['superbet']['scores']['proj_error']['verdict'] == 'worse'
    assert result['verdict'] == 'worse'


def test_chances_that_follow_the_results_are_better():
    base = _lines()
    sharp = base.assign(p_over=np.where(base['over'] == 1, 0.6, 0.4))
    result = mg.compare(sharp, base)
    assert result['sources']['superbet']['scores']['log_loss']['verdict'] == 'better'
    assert result['verdict'] == 'better'


def test_a_tiny_change_inside_the_noise_is_the_same():
    base = _lines()
    noisy = base.assign(p_over=0.5 + np.random.default_rng(1).normal(0, 0.002, len(base)))
    assert mg.compare(noisy, base)['sources']['superbet']['scores']['log_loss']['verdict'] == 'same'


def test_one_worse_window_makes_the_whole_verdict_worse():
    base = pd.concat([_lines(), _lines(source='2022', seed=3)], ignore_index=True)
    current = base.copy()
    current.loc[current['source'] == '2022', 'proj'] += 6
    result = mg.compare(current, base)
    assert result['sources']['superbet']['verdict'] == 'same' and result['sources']['2022']['verdict'] == 'worse'
    assert result['verdict'] == 'worse'


def test_lines_priced_by_only_one_side_are_counted():
    base = _lines()
    result = mg.compare(base.iloc[10:], base)
    assert result['sources']['superbet']['only_baseline'] == 10


@pytest.mark.model
def test_the_current_model_is_no_worse_than_the_baseline():
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    here = os.getcwd()
    os.chdir(root)
    try:
        result = mg.check()
    finally:
        os.chdir(here)
    assert result['comparison']['verdict'] != 'worse', '\n' + mg.report(result)
