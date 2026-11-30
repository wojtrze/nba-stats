"""backtest/time_patterns.py: nights up to D describe, the nights after it decide; each signal settled once."""
import pandas as pd

import backtest  # noqa: F401  (puts dashboard/ on the path)
from backtest.reason_lift import D
from backtest.time_patterns import HYPOTHESES, evaluate, report


def _night(night, at, actual):
    tip = pd.Timestamp(at) + pd.Timedelta(hours=4)
    offered = pd.DataFrame({'at': [pd.Timestamp(at), pd.Timestamp(at) + pd.Timedelta(hours=1)], 'event_id': night,
                            'tip': tip, 'name_ESPN': 'A', 'bet_type': 'PTS', 'line': 20.5,
                            'over_odds': 1.9, 'under_odds': 1.9, 'source': 'schedule'})
    row = {'night': pd.Timestamp(night), 'at': pd.Timestamp(at), 'event_id': night, 'name_ESPN': 'A',
           'player_id_ESPN': 7, 'hypothesis': 'H8', 'bet_type': 'PTS', 'line': 20.5, 'side': 'Under', 'odds': 1.9,
           'over_odds': 1.9, 'under_odds': 1.9, 'p_book': 0.5, 'clears': True}
    log = {'Date': pd.Timestamp(night), 'player_id_ESPN': 7, 'PTS': actual, 'REB': 0, 'AST': 0}
    return offered, row, log


def test_recognition_and_evaluation_split_at_d():
    before = pd.Timestamp(D) - pd.Timedelta(days=1)
    after = pd.Timestamp(D) + pd.Timedelta(days=1)
    parts = [_night(before.strftime('%Y-%m-%d'), f"{before:%Y-%m-%d}T20:00Z", 10.0),
             _night(after.strftime('%Y-%m-%d'), f"{after:%Y-%m-%d}T20:00Z", 30.0)]
    parts = [(o.assign(event_id=i), r | {'event_id': i}, l) for i, (o, r, l) in enumerate(parts)]
    offered = pd.concat([p[0] for p in parts], ignore_index=True)
    offered['at'] = pd.to_datetime(offered['at'], utc=True)
    offered['tip'] = pd.to_datetime(offered['tip'], utc=True)
    outputs = pd.DataFrame([p[1] for p in parts]).astype({'player_id_ESPN': 'Int64'})
    outputs['at'] = pd.to_datetime(outputs['at'], utc=True)
    logs = pd.DataFrame([p[2] for p in parts]).astype({'player_id_ESPN': 'Int64'})
    result = evaluate(outputs, offered, logs)
    assert set(result) == {'recognition', 'evaluation'} and set(result['evaluation']) == set(HYPOTHESES)
    rec, ev = result['recognition']['H8'], result['evaluation']['H8']
    assert rec['b']['won %'] == 100 and ev['b']['won %'] == 0       # the Under won before D, lost after
    assert rec['a']['signals'] == 1 and ev['a']['signals'] == 1
    assert ev['a']['verdict'] == 'wait'                              # one night of the ten
    text = report(result)
    assert text.index('Evaluation') < text.index('Recognition')
