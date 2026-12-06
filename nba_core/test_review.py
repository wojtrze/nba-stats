"""Review: the night's picks as last shown before tip-off, settled after tax; the model judged on every line."""
import numpy as np
import pandas as pd
import pytest

from nba_core import review
from nba_core import selection as sel

START = '2026-10-22T23:00:00Z'


def _eval(market, at, tier, rank=1, team='bos', player=7, name='APlayer', line=22.5, side='Over', odds=2.0,
          p_win=0.55, start=START):
    return {'fetched_at': at, 'evaluation_id': f"{market}-{at}", 'market_id': market, 'night': '2026-10-22',
            'event_id': 1, 'start_time': start, 'home': 'bos', 'away': 'nyk', 'team': team, 'player_id': player,
            'name': name, 'name_ESPN': name, 'bet_type': 'PTS', 'line': line, 'side': side, 'odds_side': odds,
            'p_win': p_win, 'p_push': 0.0, 'ev_net_100': 1.0, 'margin_pp': 1.0, 'tier': tier, 'rank': rank}


def _logs():
    return pd.DataFrame([
        {'player_id_ESPN': 7, 'player_name_ESPN': 'APlayer', 'Date': pd.Timestamp('2026-10-22'), 'PTS': 25,
         'REB': 6, 'AST': 3, 'MIN': 34},
        {'player_id_ESPN': 8, 'player_name_ESPN': 'BPlayer', 'Date': pd.Timestamp('2026-10-22'), 'PTS': 10,
         'REB': 1, 'AST': 1, 'MIN': 12},
        {'player_id_ESPN': 8, 'player_name_ESPN': 'BPlayer', 'Date': pd.Timestamp('2026-10-20'), 'PTS': 14,
         'REB': 1, 'AST': 1, 'MIN': 30}])


def _games():
    return pd.DataFrame([{'date': pd.Timestamp('2026-10-22'), 'home': 'bos', 'away': 'nyk', 'home_score': 110,
                          'away_score': 104}])


def test_the_picks_are_each_markets_last_row_before_tip_off():
    e = pd.DataFrame([
        _eval('P:1:7:PTS', '2026-10-22T18:00:00Z', sel.WATCHLIST),
        _eval('P:1:8:PTS', '2026-10-22T18:00:00Z', sel.REJECTED, player=8, name='BPlayer'),
        # later the teammate took the team's pick: the first market's tier changed (written again, PR 5)
        _eval('P:1:7:PTS', '2026-10-22T20:00:00Z', sel.REJECTED),
        _eval('P:1:8:PTS', '2026-10-22T20:00:00Z', sel.WATCHLIST, player=8, name='BPlayer'),
        # after tip-off nothing counts
        _eval('P:1:7:PTS', '2026-10-22T23:30:00Z', sel.WATCHLIST)])
    picks = review.picks_at_tip(e)
    assert list(picks['market_id']) == ['P:1:8:PTS']
    assert review.picks_at_tip(e.iloc[:0]).empty


def test_picks_settle_after_tax_at_the_recommended_price():
    picks = pd.DataFrame([_eval('P:1:7:PTS', '2026-10-22T18:00:00Z', sel.WATCHLIST, odds=2.0),
                          _eval('P:1:8:PTS', '2026-10-22T18:00:00Z', sel.WATCHLIST, team='nyk', player=8,
                                name='BPlayer', line=12.5, odds=1.9)])
    out = review.settle_picks(picks, _logs(), _games())
    assert list(out['result']) == ['win', 'loss']
    assert out['profit'].tolist() == pytest.approx([0.88 * 2.0 - 1, -1.0])     # per 1 PLN paid
    rec = review.record(out)
    assert (rec['won'], rec['lost'], rec['settled']) == (1, 1, 2)
    assert rec['units'] == pytest.approx(0.76 - 1)
    assert rec['predicted_pct'] == pytest.approx(55.0) and rec['win_pct'] == pytest.approx(50.0)


def test_placed_bets_settle_at_the_price_taken_in_pln():
    bets = pd.DataFrame([{'kind': 'prop', 'event_id': 1, 'start_time': START, 'home': 'bos', 'away': 'nyk',
                          'name': 'APlayer', 'name_ESPN': 'APlayer', 'player_id_ESPN': 7, 'bet_type': 'PTS',
                          'side': 'Over', 'line': 23.5, 'odds': 1.8, 'stake': 50.0, 'rec_line': 22.5,
                          'rec_odds': 2.0, 'placed_at': '2026-10-22T18:00:00Z'}])
    out = review.settle_placed(bets, _logs(), _games(), night='2026-10-22')
    assert out['result'].iloc[0] == 'win'
    assert out['net PLN'].iloc[0] == pytest.approx(50 * (0.88 * 1.8 - 1))
    assert out['rec_odds'].iloc[0] == 2.0
    assert review.settle_placed(bets, _logs(), _games(), night='2026-10-23').empty


def test_a_pending_pick_is_counted_but_not_settled():
    rec = review.record(pd.DataFrame({'result': ['win', np.nan], 'profit': [0.5, np.nan], 'p_win': [0.5, 0.5]}))
    assert rec['bets'] == 2 and rec['pending'] == 1 and rec['settled'] == 1 and rec['units'] == 0.5


def _lines(n=40):
    rng = np.random.default_rng(1)
    pct = rng.uniform(35, 65, n).round(1)
    pick = np.where(rng.random(n) < 0.5, 'Over', 'Under')
    won = rng.random(n) < 0.5
    nights = pd.to_datetime('2026-11-20') + pd.to_timedelta(np.arange(n) % 8, 'D')
    return pd.DataFrame({'game_date': nights, 'pick': pick, 'model_pct': pct, 'line': 20.5,
                         'result': np.where(won, 'win', 'loss'), 'over_odds': 1.9, 'under_odds': 1.9,
                         'bet_type': 'PTS', 'model_version': 'm'})


def test_over_chances_fix_the_side_and_skip_whole_lines_and_other_models():
    lines = pd.concat([_lines(), _lines(3).assign(line=20.0), _lines(3).assign(model_version='old')])
    over = review.over_chances(lines, 'm')
    assert len(over) == 40
    under = lines.iloc[:40][lines.iloc[:40]['pick'] == 'Under']
    assert over.loc[under.index, 'over_pct'].tolist() == pytest.approx((100 - under['model_pct']).tolist())
    assert (over.loc[under.index, 'over_won'] == (under['result'] == 'loss')).all()


def test_calibration_bins_carry_n_and_a_wilson_range():
    bins = review.calibration_bins(review.over_chances(_lines(), 'm'))
    assert bins['n'].sum() == 40
    assert (bins['low %'] <= bins['won %']).all() and (bins['won %'] <= bins['high %']).all()


def test_log_loss_against_the_margin_free_price():
    over = pd.DataFrame({'game_date': pd.to_datetime(['2026-11-20', '2026-11-21']), 'over_pct': [60.0, 60.0],
                         'over_won': [True, False], 'over_odds': [1.8, 1.8], 'under_odds': [1.8, 1.8],
                         'bet_type': 'PTS'})
    ll = review.log_loss_vs_market(over)
    assert ll['n'] == 2 and ll['market'] == pytest.approx(np.log(2))          # 50/50 after the margin
    assert ll['model'] == pytest.approx(-(np.log(0.6) + np.log(0.4)) / 2)
    assert ll['diff'] == pytest.approx(ll['model'] - ll['market'])
    assert review.log_loss_vs_market(over.assign(under_odds=np.nan))['n'] == 0


def test_projected_vs_actual_is_one_point_per_player_stat_and_minutes_are_a_possible_contributor():
    props = pd.DataFrame({'name': ['BPlayer', 'BPlayer', 'APlayer'], 'team': 'bos', 'bet_type': 'PTS',
                          'proj_avg': [20.0, 20.0, 24.0], 'actual': [10, 10, 25], 'player_id': [8, 8, 7],
                          'status': 'settled', 'game_date': pd.Timestamp('2026-10-22'), 'line': [19.5, 20.5, 23.5]})
    points = review.projected_vs_actual(props)
    assert len(points) == 2
    by = review.residuals_by_stat(points)
    assert by.iloc[0]['n'] == 2 and by.iloc[0]['mean residual'] == pytest.approx((-10 + 1) / 2)
    top = review.largest_differences(points, _logs(), n=1)
    assert top.iloc[0]['name'] == 'BPlayer'
    assert (top.iloc[0]['minutes'], top.iloc[0]['usual_minutes'], top.iloc[0]['minutes_off']) == (12, 30, True)
