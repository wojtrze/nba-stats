"""backtest.team_selection: periods in time order, the same money numbers as the dashboard, one pick per team."""
import numpy as np
import pandas as pd
import pytest

from backtest import team_selection as ts
from nba_core import selection as sel
from nba_core.pricing_contract import economics

IDENTITY = {'a': 1.0, 'b': 1.0, 'c': 0.0, 'd': 0.0}


def test_periods_are_in_time_order_and_split_half_quarter_quarter():
    nights = list(pd.date_range('2026-10-20', periods=20))
    p = ts.periods(reversed(nights))
    assert p[ts.DEV] == nights[:10] and p[ts.VAL] == nights[10:15] and p[ts.TEST] == nights[15:]


def _lines():
    rows = []
    for night in ('2026-11-01', '2026-11-02'):
        for pid, team, line, actual, raw_over in ((1, 'bos', 20.5, 25, 60.0), (2, 'bos', 7.5, 5, 45.0),
                                                   (3, 'ny', 10.0, 10, 50.0)):
            rows.append({'game_date': pd.Timestamp(night), 'event_id': 1, 'home': 'bos', 'away': 'ny',
                         'name_ESPN': f"P{pid}", 'player_id_ESPN': pid, 'team': team, 'bet_type': 'PTS',
                         'line': line, 'actual': actual, 'over_odds': 1.9, 'under_odds': 1.9,
                         'market over %': 50.0, 'raw over %': raw_over, 'raw under %': 100 - raw_over - 1,
                         'saved signal': ''})
    return pd.DataFrame(rows)


def test_priced_uses_the_dashboards_money_numbers():
    p = ts.priced(_lines(), IDENTITY)
    row = p.iloc[0]
    m = economics(row['p win %'] / 100, row['p push %'] / 100, row['side odds'])
    assert row['ev net 100'] == pytest.approx(m['ev_net_100'])
    assert row['edge net pp'] == pytest.approx(m['margin_pp'])
    whole = p[p['line'] == 10.0]
    assert (whole['p push %'] > 0).all() and (p.loc[p['line'] != 10.0, 'p push %'] == 0).all()


def test_each_night_keeps_one_pick_per_team_and_settles_pushes():
    out = ts.run_nights(ts.priced(_lines(), IDENTITY), threshold=None)
    picks = out[out['tier'] != sel.REJECTED]
    assert not picks.duplicated(['game_date', 'team']).any()
    assert len(picks) == 4                                                 # bos + ny on each of two nights
    assert set(out.loc[out['line'] == 10.0, 'result']) == {'push'}
    assert out.loc[out['result'] == 'push', 'won'].isna().all()


def test_rates_report_the_amendments_numbers():
    out = ts.run_nights(ts.priced(_lines(), IDENTITY), threshold=None)
    r = ts.rates(out[out['tier'] == sel.WATCHLIST])
    for key in ('bets', 'nights', 'hit rate % (pushes out)', 'realised win rate %', 'mean predicted p_win %',
                'net ROI after tax %', 'ROI 95% low', 'ROI 95% high'):
        assert key in r
    assert r['nights'] == 2 and np.isfinite(r['net ROI after tax %'])
