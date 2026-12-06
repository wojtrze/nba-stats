"""The Review page's words: last night in a sentence each, the tables in both languages."""
import pandas as pd
import pytest

from nba_core import review
from dashboard_v3.parts import lookback


def _picks(results=('win', 'loss')):
    n = len(results)
    return pd.DataFrame({'tier': ['watchlist'] * n, 'rank': range(1, n + 1), 'name': [f"P{i}" for i in range(n)],
                         'pick': 'Over', 'line': 20.5, 'bet_type': 'PTS', 'odds_side': 2.0, 'p_win': 0.55,
                         'actual': 25, 'result': list(results),
                         'profit': [0.76 if r == 'win' else -1.0 if r == 'loss' else float('nan') for r in results]})


@pytest.mark.parametrize('lang', ['en', 'pl'])
def test_last_night_says_picks_bets_and_every_line(lang):
    lines = pd.DataFrame({'status': ['settled', 'settled', 'void'], 'result': ['win', 'loss', 'void'],
                          'profit std': [0.7, -1.0, 0.0]})
    placed = pd.DataFrame({'net PLN': [12.5]})
    out = lookback.last_night_lines(_picks(), placed, lines, lang)
    assert len(out) == 3 and '-0.24' in out[0] and '+12.50' in out[1] and '50%' in out[2]


def test_last_night_without_picks_says_v3_was_not_running():
    out = lookback.last_night_lines(_picks(()), None, pd.DataFrame(), 'en')
    assert out == ["Our picks: none (v3 wasn't evaluating before tip-off)"]
    pending = lookback.last_night_lines(_picks((None,)), None, pd.DataFrame(), 'en')
    assert pending == ["Our picks: 1, none settled yet"]


def test_every_line_matches_the_v2_night_summary_definition():
    lines = pd.DataFrame({'status': ['settled'] * 4 + ['void'], 'result': ['win', 'win', 'win', 'loss', 'void'],
                          'profit std': [0.7, 0.7, 0.7, -1.0, 0.0]})
    rec = lookback.lines_record(lines)
    assert rec == {'n': 4, 'win': 75.0, 'roi': pytest.approx(100 * (2.1 - 1) / 4)}


@pytest.mark.parametrize('lang', ['en', 'pl'])
def test_tables_render_in_both_languages(lang):
    picks = _picks(('win', 'loss', None))
    assert len(lookback.pick_table(picks, lang)) == 3
    tiers = lookback.tier_table(lookback.night_tiers(picks), lang)
    assert len(tiers) == 1 and tiers.iloc[0, 2] == '1–1–0'
    rec = review.picks_record(picks.assign(night=['2026-10-21', '2026-10-22', '2026-10-22']))
    assert len(lookback.tier_table(rec, lang)) == 1
    assert lookback.logloss_verdict({'n': 5, 'low': 0.001, 'high': 0.004}) == 'worse'
    assert lookback.logloss_verdict({'n': 5, 'low': -0.004, 'high': 0.001}) == 'even'
    assert lookback.logloss_verdict({'n': 0}) == 'even'
