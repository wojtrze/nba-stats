"""The Bet detail page's pure parts: the bet saved, the market's moves, recent games, model inputs, the charts."""
import pandas as pd
import pytest

from dashboard_v3.parts import charts, detail
from nba_core import selection as sel
from nba_core import snapshots as snap
from nba_core.pricing_contract import display_pmf
from tests import v3_slates as slates

SOURCES = {'odds_fetched_at': slates.FETCHED, 'model_version': 'm1', 'calibration_id': 'c1'}


def _record():
    priced, ctx = slates.complete_no_bet()
    records = snap.evaluation_records(sel.select(priced, **ctx), ctx['now'], SOURCES)
    return records[records['tier'] == sel.WATCHLIST].iloc[0]


def test_a_recorded_bet_keeps_the_recommendation_and_the_execution_apart(tmp_path):
    from bets import load_bets, save_bets, as_snapshot_rows
    r = _record()
    bet = detail.bet_record(r, exec_line=21.0, exec_odds=1.80, stake=20, now=slates.NOW)
    assert bet['rec_line'] == r['line'] and bet['rec_odds'] == r['odds_side']
    assert bet['line'] == bet['exec_line'] == 21.0 and bet['odds'] == bet['exec_odds'] == 1.80
    assert bet['evaluation_id'] == r['evaluation_id'] and bet['cost_profile'] == 'superbet_standard'
    assert bet['name_ESPN'] == r['name_ESPN']
    path = str(tmp_path / 'my_bets.csv')
    save_bets([bet], path)
    saved = load_bets(path)
    assert saved.loc[0, 'exec_odds'] == 1.80 and saved.loc[0, 'rec_odds'] == pytest.approx(r['odds_side'])
    prop = as_snapshot_rows(saved)['prop']
    assert prop.loc[0, 'over_odds' if r['side'] == 'Over' else 'under_odds'] == 1.80


def test_market_moves_are_this_markets_evaluations_in_time_order():
    ev = pd.DataFrame({'market_id': ['a', 'b', 'a'], 'fetched_at': ['2026-10-22T21:00:00Z', '2026-10-22T20:00:00Z',
                                                                     '2026-10-22T20:00:00Z'],
                       'line': [21.5, 9.5, 22.5], 'odds_side': [1.83, 1.9, 1.91]})
    moves = detail.market_moves(ev, 'a')
    assert list(moves['line']) == [22.5, 21.5]
    assert detail.market_moves(pd.DataFrame(), 'a').empty


def test_recent_games_settle_the_side_at_tonights_line():
    games = pd.DataFrame({'Date': pd.date_range('2026-10-01', periods=4), 'OPP': list('ABCD'), 'MIN': 30,
                          'PTS': [25, 20, 22, 18]})
    recent = detail.recent_games(games, 'PTS', 22.0, 'Over')
    assert list(recent['result']) == ['win', 'loss', 'push', 'loss']
    assert detail.won_share(recent) == pytest.approx(1 / 3)


def test_model_inputs_say_what_the_projection_is_built_from():
    row = {'bet_type': 'PTS', 'line': 22.5, 'proj min': 34.2, 'starter': True, 'rate': 0.71, 'base': 24.3,
           'lineup adj': 0.6, 'proj avg': 24.9, 'pace factor': 1.02, 'matchup factor': 0.97, 'games': 18,
           'avg': 23.1}
    items = detail.model_inputs(row, 'en')
    labels = [i['label'] for i in items]
    assert labels == ['Expected minutes', 'Per minute', 'Base', 'Lineup adjustment', 'Projection', 'Pace factor',
                      'Matchup factor', 'Games behind it']
    assert items[0]['note'] == 'as a starter' and items[5]['note'] == 'shown, not added to the projection'
    assert detail.model_inputs({'bet_type': 'PTS', 'line': 1.5}, 'pl') == []


def test_the_distribution_chart_shows_the_cards_chances():
    values = pd.Series([18, 25, 22, 31, 19, 24, 27, 16, 23, 29], dtype=float)
    pmf = display_pmf(values, 23.0, 23.4, 'Over', 0.52, 0.06)
    fig = charts.distribution(pmf, 23.0, {'win': 'Over wins', 'lose': 'loses', 'push': 'stake back', 'line': 'line',
                                          'x': 'points', 'y': 'chance'})
    names = [trace.name for trace in fig.data]
    assert names == ['Over wins 52%', 'stake back 6%', 'loses 42%']
    # the legend counts every result; the bars drawn leave out only the empty tails
    assert sum(sum(trace.y) for trace in fig.data) == pytest.approx(100, abs=0.3)


def test_no_odds_chart_without_a_move():
    assert charts.odds_path(pd.DataFrame({'fetched_at': ['2026-10-22T20:00:00Z'], 'odds_side': [1.9],
                                          'line': [22.5], 'side': ['Over']}), {'odds': 'odds'}) is None


def test_the_drawn_range_skips_empty_tails_but_keeps_the_totals():
    pmf = pd.DataFrame({'k': range(61), 'prob': [0.0] * 5 + [1 / 20] * 20 + [0.0] * 36,
                        'region': ['win'] * 15 + ['lose'] * 46})
    shown = charts.visible(pmf, 15.5)
    assert shown['k'].min() == 5 and shown['k'].max() <= 26
    fig = charts.distribution(pmf, 15.5, {'win': 'Under wins', 'lose': 'loses', 'push': 'stake back',
                                          'line': 'line', 'x': 'points', 'y': 'chance'})
    assert [trace.name for trace in fig.data] == ['Under wins 50%', 'loses 50%']
