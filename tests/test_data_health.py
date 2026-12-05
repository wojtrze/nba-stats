"""audit.data_health: each check on small frames with a known problem (default run), and all of them on the real
data/ folder (python -m pytest -m data: a failure there means "look at the data", not a code bug).
Run with: python -m pytest tests"""
import os
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from audit import data_health as dh
from tests.factories import game, log

UTC = timezone.utc
TIP = datetime(2026, 11, 28, 0, 30, tzinfo=UTC)               # Nov 27, 19:30 ET


def _games_and_logs():
    games = pd.DataFrame([game(game_id='1', home_score=25, away_score=20)])
    logs = pd.DataFrame([log(7, game_id='1', team='bos', PTS=25), log(8, game_id='1', team='ny', PTS=20)])
    return games, logs


def _by(checks, name):
    return next(c for c in checks if c.name == name)


def test_stored_games_ok_and_each_problem_found():
    games, logs = _games_and_logs()
    assert {c.level for c in dh.stored_games(games, logs)} == {'ok'}
    twice = dh.stored_games(pd.concat([games, games]), pd.concat([logs, logs.iloc[:1]]))
    assert _by(twice, 'duplicate rows').level == 'fail' and '1 games and 1 player lines' in _by(twice, 'duplicate rows').text
    no_box = dh.stored_games(pd.concat([games, pd.DataFrame([game(game_id='2')])]), logs)
    assert _by(no_box, 'box scores').level == 'fail' and len(_by(no_box, 'box scores').details) == 1
    short = dh.stored_games(games.assign(home_score=30), logs)
    assert _by(short, 'scores add up').level == 'warn' and 'home players 25 vs score 30' in _by(short, 'scores add up').details[0]


def test_stats_freshness():
    today = pd.Timestamp('2026-11-29 10:00')
    assert dh.stats_freshness('2026-11-28', today).level == 'ok'
    assert dh.stats_freshness('2026-11-25', today).level == 'warn'
    assert dh.stats_freshness(None, today).level == 'fail'


def _reads(*minutes_before, event=1):
    return [{'fetched_at': (TIP - timedelta(minutes=m)).strftime('%Y-%m-%dT%H:%M:%SZ'), 'event_id': event,
             'start_time': TIP.strftime('%Y-%m-%dT%H:%M:%SZ'), 'n_props': 1, 'n_game_odds': 1, 'run_kind': 'x'}
            for m in minutes_before]


def _coverage(reads, now=TIP + timedelta(hours=3), events=(1,)):
    fetches = pd.DataFrame(reads)
    known = pd.DataFrame([{'event_id': e, 'start_time': TIP.strftime('%Y-%m-%dT%H:%M:%SZ')} for e in events])
    run_log = pd.DataFrame([{'started_at': (TIP - timedelta(minutes=m)).strftime('%Y-%m-%dT%H:%M:%SZ'),
                             'job': 'quotes', 'command': 'scheduled hourly', 'exit_code': 0, 'seconds': 1,
                             'summary': 'ok'} for m in range(0, 600, 60)])
    return {c.name: c for c in dh.night_coverage(fetches, known, run_log, [pd.Timestamp('2026-11-27')], now)}


def test_a_game_read_in_its_last_hour_and_at_the_close_passes():
    checks = _coverage(_reads(300, 60, 5))
    assert checks['last hour'].level == 'ok' and checks['closing reads'].level == 'ok'


def test_a_game_last_read_hours_before_tip_fails_the_night():
    """The 28.11 case: the last read was hours before the tip-off."""
    checks = _coverage(_reads(300, 240))
    assert checks['last hour'].level == 'fail' and '1 of 1 games' in checks['last hour'].details[0]
    assert checks['closing reads'].level == 'warn'


def test_a_game_still_to_start_is_not_judged():
    checks = _coverage(_reads(300), now=TIP - timedelta(hours=2))
    assert checks['last hour'].level == 'ok'


def test_nights_before_the_scheduled_reads_began_are_not_judged():
    checks = _coverage(_reads(60, 5))
    early = dh.night_coverage(pd.DataFrame(_reads(60, 5)), pd.DataFrame(
        [{'event_id': 9, 'start_time': '2026-11-20T00:30:00Z'}]), pd.DataFrame(columns=['started_at', 'job',
        'command', 'exit_code', 'seconds', 'summary']), [pd.Timestamp('2026-11-19')], TIP)
    assert checks['last hour'].level == 'ok' and _by(early, 'last hour').level == 'ok'
    assert '0 nights' in _by(early, 'last hour').text


def test_line_matching_flags_unmatched_and_twice_saved_lines():
    from tests.factories import prop_line
    good = pd.DataFrame([prop_line(start_time=TIP.strftime('%Y-%m-%dT%H:%M:%SZ'))])
    assert dh.line_matching(good, [pd.Timestamp('2026-11-27')]).level == 'ok'
    bad = pd.concat([good, good, good.assign(player_id_ESPN=None, name='Nobody', line=30.5)])
    check = dh.line_matching(bad, [pd.Timestamp('2026-11-27')])
    assert check.level == 'warn' and any('Nobody' in d for d in check.details)
    assert any('saved twice' in d for d in check.details)


def test_calibration_age(tmp_path):
    path = tmp_path / 'calibration.json'
    assert dh.calibration_age(str(path), pd.Timestamp('2026-11-28')).level == 'warn'
    path.write_text('{"superbet_through": "2026-11-27", "model_version": "m"}')
    assert dh.calibration_age(str(path), pd.Timestamp('2026-11-28')).level == 'ok'
    assert dh.calibration_age(str(path), pd.Timestamp('2026-12-05')).level == 'warn'


def test_keep_awake_off_or_fetches_off_warns():
    assert dh.keep_awake({'enabled': True, 'keep_awake': True}).level == 'ok'
    assert dh.keep_awake({}).level == 'ok'                                   # the defaults are on
    assert dh.keep_awake({'enabled': True, 'keep_awake': False}).level == 'warn'
    assert dh.keep_awake({'enabled': False, 'keep_awake': True}).level == 'warn'


def test_the_report_lists_details_under_their_check():
    text = dh.report([dh.Check('last hour', 'fail', '1 of 2 nights', ['28.11: 5 of 5 games'])])
    assert text.splitlines() == ['FAIL  last hour       1 of 2 nights', '        28.11: 5 of 5 games']


# --- on the real data/ folder ---

@pytest.mark.data
def test_the_real_data_of_the_last_three_nights():
    """A failure prints what to look at (the check's details), e.g. a night whose games lost their last-hour reads."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    here = os.getcwd()
    os.chdir(root)
    try:
        checks = dh.run(nights=3)
    finally:
        os.chdir(here)
    failed = [c for c in checks if c.level == 'fail']
    assert not failed, '\n' + dh.report(failed)
