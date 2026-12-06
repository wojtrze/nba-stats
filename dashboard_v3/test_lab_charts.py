"""The shared charts say what their colours promise (over the line green, under red, a push grey; a night above
its price green) and cope with empty input. Run with: python -m pytest dashboard_v3"""
import numpy as np
import pandas as pd

from dashboard_v3.lab import charts
from dashboard_v3.lab.charts import NEUTRAL, OVER, PUSH, UNDER


def _games(values, season_type='regular'):
    n = len(values)
    return pd.DataFrame({'PTS': values, 'MIN': [30.0] * n, 'Result': ['W110-100'] * n,
                         'season_type': [season_type] * n, 'game_label': [f'G{i}' for i in range(n)],
                         'Date': pd.date_range('2026-11-01', periods=n)})


def test_game_log_colours_each_game_by_its_side_of_the_line():
    fig = charts.game_log(_games([25, 18, 20]), 'PTS', line=20.0, minutes=True)
    bars = fig.data[0]
    assert list(bars.marker.color) == [OVER, UNDER, PUSH]
    assert [t.name for t in fig.data[1:]] == ['5-game avg', '10-game avg', 'minutes']
    assert fig.data[1].y[-1] == np.mean([25, 18, 20])
    assert any(s.y0 == 20.0 for s in fig.layout.shapes)                         # the line drawn


def test_game_log_without_a_line_fades_the_preseason_and_shows_the_last_games():
    fig = charts.game_log(_games([10, 12, 14, 16], season_type='pre'), 'PTS', last=2)
    assert len(fig.data[0].y) == 2 and set(fig.data[0].marker.color) == {'#93c5fd'}
    assert not fig.layout.shapes                                                # no line, no dashed rule


def test_distribution_counts_results_on_both_sides_of_the_line():
    fig = charts.distribution(pd.Series([18, 18, 22, 25]), 'PTS', line=20.5)
    bars = fig.data[0]
    assert dict(zip(bars.x, bars.y)) == {18: 2, 22: 1, 25: 1}
    assert list(bars.marker.color) == [UNDER, OVER, OVER]
    assert {round(s.x0, 2) for s in fig.layout.shapes} == {20.75, 20.5}       # the average and the line


def test_change_bars_green_up_red_down_and_outline_the_highlight():
    df = pd.DataFrame({'who': ['A', 'B'], 'change': [2.5, -1.0], 'out': [True, False]})
    bar = charts.change_bars(df, 'who', 'change', highlight='out').data[0]
    assert list(bar.y) == ['B', 'A']                                            # drawn bottom-up
    assert list(bar.marker.color) == [UNDER, OVER] and list(bar.marker.line.width) == [0, 3]
    assert list(bar.text) == ['-1.0', '+2.5']


def test_breakeven_curve_marks_the_chosen_odds_only_when_they_differ():
    odds, ev = np.array([1.5, 2.0, 2.5]), np.array([-10.0, 0.0, 12.0])
    same = charts.breakeven_curve(odds, ev, now=2.0, chosen=2.0)
    moved = charts.breakeven_curve(odds, ev, now=2.0, chosen=2.4)
    assert len(moved.layout.shapes) == len(same.layout.shapes) + 1


def test_gap_check_with_no_groups_still_draws():
    empty = pd.DataFrame(columns=['group', 'lines', 'nights', 'won %', 'price %', 'low pp', 'high pp'])
    fig = charts.gap_check(empty)
    assert fig.layout.yaxis.range[0] == 30                                     # the default floor, 40 − 10
    groups = pd.DataFrame({'group': ['small', 'big'], 'lines': [10, 4], 'nights': [5, 3], 'won %': [55.0, 70.0],
                           'price %': [52.0, 53.0], 'low pp': [-5.0, 2.0], 'high pp': [10.0, 30.0]})
    marked = charts.gap_check(groups, mark='big')
    assert list(marked.data[0].marker.line.width) == [0, 3] and marked.layout.yaxis.range[0] == 42


def test_night_map_draws_only_the_sides_it_has():
    rows = pd.DataFrame({'side': ['Over', 'Over'], 'gap sd': [0.5, -0.2], 'distance pp': [3.0, -2.0],
                         'name': ['A', 'B'], 'bet_type': ['PTS', 'REB'], 'line': [20.5, 6.5],
                         'side odds': [1.9, 1.85], 'p win %': [55.0, 50.0], 'break-even net %': [52.0, 52.0]})
    fig = charts.night_map(rows)
    assert [t.name for t in fig.data] == ['Over']
    assert list(fig.data[0].marker.line.width) == [2, 0]                       # above break-even outlined
    assert list(fig.data[0].customdata[:, 0]) == [0, 1]                        # row positions, for selecting


def test_star_nights_green_above_the_price_and_the_overall_rule():
    nights = pd.DataFrame({'game_date': ['2026-11-20', '2026-11-21'], 'won %': [75.0, 40.0], 'price %': [55.0, 55.0],
                           'won': [3, 2], 'bets': [4, 5]})
    fig = charts.star_nights(nights)
    assert list(fig.data[0].marker.color) == [OVER, UNDER] and list(fig.data[0].text) == ['3/4', '2/5']
    assert [round(s.y0, 1) for s in fig.layout.shapes] == [round(100 * 5 / 9, 1)]
    none = nights.assign(won=0, bets=0)
    assert not charts.star_nights(none).layout.shapes                          # no bets: no overall rule


def test_pattern_timeline_colours_each_game_against_that_nights_line():
    games = _games([25, 18, 20, 30])
    nightly = pd.Series({pd.Timestamp('2026-11-01'): 20.5, pd.Timestamp('2026-11-02'): 17.5,
                         pd.Timestamp('2026-11-03'): 20.0})                    # no line on the 4th
    fig = charts.pattern_timeline(games, nightly, 'PTS', line=22.5, mark='2026-11-03')
    assert list(fig.data[0].marker.color) == [OVER, OVER, PUSH, '#cbd5e1']    # 18 beat that night's 17.5
    assert list(fig.data[1].y) == [20.5, 17.5, 20.0]                          # only the nights with a line
    assert len(fig.data) == 2 and 'yaxis2' not in fig.layout.to_plotly_json() or not fig.layout.yaxis2.overlaying
    assert any(s.y0 == 22.5 for s in fig.layout.shapes)
    assert [a.x for a in fig.layout.annotations if 'trigger' in a.text] == ['G2']


def test_pattern_timeline_outlines_the_counted_games_and_labels_each_bar_against_its_line():
    """A bar coloured Over that sits below tonight's dashed line (33 against 32.5, tonight 33.5) carries +0.5."""
    games = _games([45, 33, 14, 35])
    nightly = pd.Series({pd.Timestamp('2026-11-01'): 28.5, pd.Timestamp('2026-11-02'): 32.5,
                         pd.Timestamp('2026-11-03'): 32.5})                    # no line on the 4th
    fig = charts.pattern_timeline(games, nightly, 'PTS', line=33.5,
                                  counted=[pd.Timestamp('2026-11-02'), pd.Timestamp('2026-11-03')])
    bars = fig.data[0]
    assert list(bars.marker.color)[:3] == [OVER, OVER, UNDER]
    assert list(bars.text) == ['+16.5', '+0.5', '-18.5', '']
    assert list(bars.marker.line.width) == [0, 3, 3, 0]
    assert charts.pattern_timeline(games, nightly, 'PTS', line=33.5).data[0].marker.line.width in (0, None)
