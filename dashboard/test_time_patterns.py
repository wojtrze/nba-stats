"""The time-pattern detectors H11, H7, H8 (time_patterns.py) on hand-built nights, and that they read nothing saved
after a signal's read."""
import numpy as np
import pandas as pd

import time_patterns as tp
from mispricing import stat_values

T = pd.Timestamp


def _quote(at, line, over, under, name='A', stat='PTS', event=1, tip='2026-12-02T00:00Z', night='2026-12-01',
           pid=7, source='schedule'):
    return {'at': T(at), 'event_id': event, 'tip': T(tip), 'name_ESPN': name, 'bet_type': stat, 'line': line,
            'over_odds': over, 'under_odds': under, 'source': source, 'player_id_ESPN': pid, 'night': T(night)}


# --- H11 ---

def test_chase_side_needs_an_outlier_and_a_move_beyond_the_projection():
    # 30 against a 20.5 line with sd 5: 1.9 sd over; line +4 while the projection rose 1: (4 − 1) / 5 = 0.6 sd
    got = tp.chase_side(20.5, 30, 20.5, 21.0, 24.5, 22.0, 5.0)
    assert got['side'] == 'Under' and abs(got['push_sd'] - 0.6) < 1e-9
    assert tp.chase_side(20.5, 27, 20.5, 21.0, 24.5, 22.0, 5.0) is None        # 1.3 sd: no outlier
    assert tp.chase_side(20.5, 30, 20.5, 21.0, 24.5, 23.0, 5.0) is None        # the projection explains the move
    assert tp.chase_side(20.5, 10, 20.5, 21.0, 17.5, 21.0, 5.0)['side'] == 'Over'   # a bad game chased down
    assert tp.chase_side(20.5, 30, 20.5, 21.0, np.nan, 22.0, 5.0) is None


def _chase_case(model_now='m1', prev_night='2026-11-30'):
    firsts = pd.DataFrame([
        {'event_id': 0, 'name_ESPN': 'A', 'player_id_ESPN': 7, 'bet_type': 'PTS', 'night': T(prev_night),
         'at': T('2026-11-30T12:00Z'), 'line': 20.5, 'proj_avg': 21.0, 'model_version': 'm1'},
        {'event_id': 1, 'name_ESPN': 'A', 'player_id_ESPN': 7, 'bet_type': 'PTS', 'night': T('2026-12-01'),
         'at': T('2026-12-01T12:00Z'), 'line': 24.5, 'proj_avg': 22.0, 'model_version': model_now}])
    last_lines = pd.DataFrame({'event_id': [0, 1], 'name_ESPN': 'A', 'bet_type': 'PTS', 'last_line': [20.5, 25.5]})
    offered = pd.DataFrame([_quote('2026-12-01T12:00Z', 24.5, 1.9, 1.9)])
    games = pd.DataFrame({'Date': pd.to_datetime(['2026-11-26', '2026-11-28', '2026-11-30', '2026-12-01']),
                          'team': 'bos', 'PTS': [20.0, 22.0, 30.0, 0.0]})
    return tp.chase_signals(firsts, last_lines, offered, {7: games}, stat_values)


def test_chase_signal_at_tonights_first_read_without_tonights_result():
    rows = _chase_case()
    assert len(rows) == 1
    r = rows[0]
    sd = pd.Series([20.0, 22.0, 30.0]).std()               # tonight's 0 points never enter
    assert r['hypothesis'] == 'H11' and r['side'] == 'Under' and r['odds'] == 1.9 and r['clears']
    assert abs(r['sd'] - sd) < 1e-9 and r['prev_actual'] == 30.0
    assert abs(r['push_sd'] - (4 - 1) / sd) < 1e-9


def test_chase_needs_the_same_model_and_his_previous_game():
    assert _chase_case(model_now='m2') == []
    assert _chase_case(prev_night='2026-11-28') == []       # his last game was on the 30th, not that line's night


# --- H7 ---

def _snap(at, line, pick, edge, stat='3PM', origin='recorded_live'):
    return {'event_id': 1, 'name_ESPN': 'A', 'bet_type': stat, 'at': T(at), 'line': line, 'pick': pick,
            'edge_pp': edge, 'prediction_origin': origin}


def test_early_lines_on_side_stats_or_bench_with_our_edge():
    offered = pd.DataFrame([_quote('2026-12-01T12:00Z', 1.5, 2.0, 1.8, stat='3PM'),
                            _quote('2026-12-01T12:00Z', 20.5, 1.9, 1.9, stat='PTS'),
                            _quote('2026-12-01T12:00Z', 5.5, 1.9, 1.9, stat='REB'),
                            _quote('2026-12-01T21:00Z', 1.5, 1.9, 1.9, stat='BLK'),      # 3 h before tip
                            _quote('2026-12-01T12:00Z', 0.5, 1.9, 1.9, stat='STL')])
    snaps = pd.DataFrame([_snap('2026-12-01T12:00Z', 1.5, 'Over', 0.4),
                          _snap('2026-12-01T12:00Z', 20.5, 'Under', 2.0, stat='PTS'),
                          _snap('2026-12-01T12:00Z', 5.5, 'Over', 1.0, stat='REB'),
                          _snap('2026-12-01T21:00Z', 1.5, 'Over', 5.0, stat='BLK'),
                          _snap('2026-12-01T12:00Z', 0.5, 'Over', -0.1, stat='STL')])
    seen = []

    def role_at(night, event, pid, at):
        seen.append(at)
        return 'bench'
    rows = tp.early_signals(offered, snaps, role_at)
    assert sorted((r['bet_type'], r['side']) for r in rows) == [('3PM', 'Over'), ('PTS', 'Under'), ('REB', 'Over')]
    assert all(at == T('2026-12-01T12:00Z') for at in seen)  # RotoWire as of the read
    rows = tp.early_signals(offered, snaps, lambda night, event, pid, at: 'starter')
    assert [r['bet_type'] for r in rows] == ['3PM']
    assert tp.early_signals(offered, snaps.assign(prediction_origin='repriced'), role_at) == []


def test_early_uses_only_the_first_read():
    offered = pd.DataFrame([_quote('2026-12-01T12:00Z', 1.5, 2.0, 1.8, stat='3PM'),
                            _quote('2026-12-01T14:00Z', 1.5, 2.0, 1.8, stat='3PM')])
    snaps = pd.DataFrame([_snap('2026-12-01T12:00Z', 1.5, 'Over', -1.0), _snap('2026-12-01T14:00Z', 1.5, 'Over', 3.0)])
    assert tp.early_signals(offered, snaps, lambda *a: None) == []


def test_moved_toward_follows_the_market_agreeing_with_the_side():
    rows = pd.DataFrame([_quote('2026-12-01T12:00Z', 1.5, 2.0, 1.8, stat='3PM') | {'side': 'Over'},
                         _quote('2026-12-01T12:00Z', 20.5, 1.9, 1.9) | {'side': 'Over'},
                         _quote('2026-12-01T12:00Z', 5.5, 1.9, 1.9, stat='REB') | {'side': 'Under'}])
    offered = pd.DataFrame([_quote('2026-12-01T23:00Z', 1.5, 1.8, 2.0, stat='3PM'),      # Over chance up
                            _quote('2026-12-01T23:00Z', 19.5, 1.9, 1.9),                  # line down: against Over
                            _quote('2026-12-01T23:00Z', 5.5, 1.9, 1.9, stat='REB')])     # no move
    out = tp.moved_toward(rows, offered)
    assert out.iloc[0] == 1 and out.iloc[1] == 0 and np.isnan(out.iloc[2])


# --- H8 ---

def _version(at, play_pct=100, role='starter', teams=('bos', 'nyk')):
    return (T(at), pd.DataFrame([{'team': t, 'player_id_ESPN': i, 'name': f'p{i}', 'role': role,
                                  'play_pct': play_pct if i == 1 else 100} for i, t in enumerate(teams, 1)]))


def test_quiet_needs_a_version_before_the_window_and_no_change_in_it():
    calm = [_version('2026-12-01T10:00Z'), _version('2026-12-01T12:30Z')]
    assert tp.quiet(calm, ('bos', 'nyk'), T('2026-12-01T11:00Z'), T('2026-12-01T13:00Z')) is True
    news = [_version('2026-12-01T10:00Z'), _version('2026-12-01T12:30Z', play_pct=0)]
    assert tp.quiet(news, ('bos', 'nyk'), T('2026-12-01T11:00Z'), T('2026-12-01T13:00Z')) is False
    assert tp.quiet(calm, ('bos', 'nyk'), T('2026-12-01T09:00Z'), T('2026-12-01T13:00Z')) is None   # nothing by start
    assert tp.quiet(calm[:1], ('bos', 'nyk'), T('2026-12-01T11:00Z'), T('2026-12-01T13:00Z')) is None  # stale
    assert tp.quiet(calm, ('bos', 'mia'), T('2026-12-01T11:00Z'), T('2026-12-01T13:00Z')) is None   # not listed
    # news saved after the later read isn't read
    later = calm + [_version('2026-12-01T13:30Z', play_pct=0)]
    assert tp.quiet(later, ('bos', 'nyk'), T('2026-12-01T11:00Z'), T('2026-12-01T13:00Z')) is True


def test_move_side_fades_the_move():
    base = {'line': 20.5, 'over_odds': 1.9, 'under_odds': 1.9}
    assert tp.move_side(base, base | {'line': 21.5}) == 'Under'
    assert tp.move_side(base, base | {'line': 19.5}) == 'Over'
    assert tp.move_side(base, base | {'over_odds': 1.75, 'under_odds': 2.05}) == 'Under'   # Over chance +4 pp
    assert tp.move_side(base, base | {'over_odds': 1.86, 'under_odds': 1.94}) is None     # about +1 pp


def test_quiet_move_signal_at_the_later_read_only_when_rotowire_is_quiet():
    offered = pd.DataFrame([_quote('2026-12-01T12:00Z', 20.5, 1.9, 1.9),
                            _quote('2026-12-01T13:00Z', 21.5, 1.85, 1.95),
                            _quote('2026-12-01T12:00Z', 5.5, 1.9, 1.9, stat='REB'),
                            _quote('2026-12-01T13:00Z', 5.5, 1.9, 1.9, stat='REB')])
    teams = {1: ('bos', 'nyk')}
    calm = {T('2026-12-01'): [_version('2026-12-01T10:00Z'), _version('2026-12-01T12:50Z')]}
    rows = tp.quiet_move_signals(offered, calm, teams)
    assert len(rows) == 1
    r = rows[0]
    assert (r['hypothesis'], r['bet_type'], r['side'], r['at'], r['odds'], r['prev_line']) == \
        ('H8', 'PTS', 'Under', T('2026-12-01T13:00Z'), 1.95, 20.5)
    news = {T('2026-12-01'): [_version('2026-12-01T10:00Z'), _version('2026-12-01T12:50Z', play_pct=0)]}
    assert tp.quiet_move_signals(offered, news, teams) == []
    assert tp.quiet_move_signals(offered.assign(source='snapshot'), calm, teams) == []
    assert tp.quiet_move_signals(offered, {}, teams) == []                    # no RotoWire: can't tell
