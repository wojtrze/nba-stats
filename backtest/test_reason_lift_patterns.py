"""The time patterns P2 and P4 (docs/hipotezy_wyceny.md, "Wzorce w czasie"): their feature functions, and that
the backtest reads nothing saved after a line's fetch."""
import numpy as np
import pandas as pd

from backtest.reason_lift import as_of, line_features
from reasons import feature_blowout, feature_line_record, feature_role, line_record

AT = '2026-11-20T18:00:00Z'


def _stint(n=10, minutes=30.0, starts=5, pts=20.0):
    return pd.DataFrame({'MIN': [minutes] * n, 'starter': [True] * starts + [False] * (n - starts),
                         'PTS': [pts - 4, pts + 4] * (n // 2), 'team': 'bos'})


def test_line_record_needs_three_lines_and_uses_the_last_five_in_sds():
    stint = _stint()
    sd = stint['PTS'].std()
    assert np.isnan(feature_line_record(pd.Series([3.0, 3.0]), stint, 'PTS'))
    value = feature_line_record(pd.Series([-100.0, 1.0, 2.0, 3.0, 4.0, 5.0]), stint, 'PTS')
    assert value == 3.0 / sd                             # the -100 is the sixth from the end: left out


def test_line_record_reads_only_earlier_settled_nights():
    records = pd.DataFrame({'player_id': 7, 'bet_type': 'PTS', 'status': ['settled', 'settled', 'void', 'settled'],
                            'game_date': pd.to_datetime(['2026-11-01', '2026-11-03', '2026-11-04', '2026-11-05']),
                            'actual': [20.0, 10.0, 30.0, 40.0], 'line': [18.5, 12.5, 20.5, 20.5],
                            'last line': [19.5, np.nan, np.nan, np.nan]})
    diffs = line_record(records, 7, 'PTS', '2026-11-05')
    assert diffs.tolist() == [0.5, -2.5]                 # last line when known; void and tonight's left out


def test_role_and_blowout_signs():
    stint = _stint(starts=3)
    assert feature_role(True, stint) == 1 - 0.3
    assert feature_role(False, stint) == -0.3
    assert np.isnan(feature_role(None, stint))
    assert feature_blowout(-12.0, stint, True) == -12 * 30 / 48       # a starter sits in a blowout
    assert feature_blowout(12.0, stint, False) == 12 * 30 / 48        # a bench player gets those minutes
    assert np.isnan(feature_blowout(np.nan, stint, True)) and np.isnan(feature_blowout(5.0, stint, None))


def _odds(at, home_line):
    return [{'fetched_at': at, 'event_id': 1, 'market': 'SPREAD', 'side': 'home', 'line': home_line, 'odds': 1.9},
            {'fetched_at': at, 'event_id': 1, 'market': 'SPREAD', 'side': 'away', 'line': -home_line, 'odds': 1.9}]


def _rotowire(at, role):
    return {'fetched_at': at, 'game_date': '2026-11-20', 'team': 'bos', 'player_id_ESPN': 7, 'role': role,
            'name': 'A'}


def test_as_of_reads_nothing_after_the_line_fetch():
    lines = pd.DataFrame({'fetched_at': [AT], 'game_date': pd.to_datetime(['2026-11-20']), 'team': ['bos'],
                          'home': ['bos'], 'away': ['nyk'], 'player_id_ESPN': [7], 'event_id': [1]})
    odds = pd.DataFrame(_odds('2026-11-20T12:00:00Z', -6.5) + _odds('2026-11-20T23:00:00Z', -14.5))
    rotowire = pd.DataFrame([_rotowire('2026-11-20T12:00:00Z', 'starter'),
                             _rotowire('2026-11-20T23:00:00Z', 'bench')])
    t = as_of(lines, rotowire, odds)
    assert t['spread'].iloc[0] == -6.5 and t['rw_starter'].iloc[0] == 1.0
    away = as_of(lines.assign(team='nyk'), rotowire, odds)
    assert away['spread'].iloc[0] == 6.5 and np.isnan(away['rw_starter'].iloc[0])    # nyk isn't listed
    early = as_of(lines.assign(fetched_at='2026-11-20T10:00:00Z'), rotowire, odds)
    assert np.isnan(early['spread'].iloc[0]) and np.isnan(early['rw_starter'].iloc[0])


def test_line_features_record_ignores_tonight_and_later_lines():
    days = pd.to_datetime(['2026-11-01', '2026-11-02', '2026-11-03', '2026-11-04', '2026-11-05'])
    logs = pd.DataFrame({'Date': pd.date_range('2026-10-01', periods=20), 'game_id': range(20), 'player_id_ESPN': 7,
                         'team': 'bos', 'PTS': [16.0, 24.0] * 10, 'MIN': 30.0, 'starter': True, 'type': 'home',
                         'OPP': 'NYK', 'FGA': 10.0, '3PA': 3.0})
    lines = pd.DataFrame({'game_date': days, 'player_id_ESPN': 7, 'team': 'bos', 'home': 'bos', 'away': 'nyk',
                          'bet_type': 'PTS', 'line': 20.5, 'market_over': 50.0,
                          'actual': [30.5, 30.5, 30.5, -99.5, 1000.5]})
    t = line_features(lines, logs)
    sd = logs['PTS'].std()
    assert t['line_record'].isna().tolist() == [True, True, True, False, False]
    assert t['line_record'].iloc[3] == 10.0 / sd                       # nights 1–3 only
    assert np.isnan(t['role']).all() and np.isnan(t['blowout']).all()  # no RotoWire or odds columns: NaN
