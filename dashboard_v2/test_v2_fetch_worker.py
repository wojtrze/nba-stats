import os
import threading
from datetime import datetime, timedelta, timezone

import pandas as pd

from core import fetch_worker

UTC = timezone.utc
NOW = datetime(2026, 11, 6, 8, tzinfo=UTC)


def test_a_loop_is_stuck_only_after_a_slots_limit_and_the_margin():
    limit = 6
    fresh = {'beat': NOW - timedelta(minutes=limit) - fetch_worker.STALE_MARGIN}
    assert fetch_worker.stuck_since(fresh, NOW, limit) is None
    old = {'beat': NOW - timedelta(minutes=limit) - fetch_worker.STALE_MARGIN - timedelta(seconds=1)}
    assert fetch_worker.stuck_since(old, NOW, limit) == old['beat']
    assert fetch_worker.stuck_since({}, NOW, limit) is None


def test_the_supervisor_replaces_a_stuck_loop_and_logs_it(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    os.makedirs('data')
    stuck = threading.Event()
    old_thread = threading.Thread(target=stuck.wait, args=(5,), daemon=True)
    old_thread.start()
    old_stop = threading.Event()
    w = {'thread': old_thread, 'stop': old_stop, 'restarts': 0,
         'status': {'beat': NOW - timedelta(hours=2), 'state': 'fetching (hourly)'}}
    launched = []
    monkeypatch.setattr(fetch_worker, '_launch', lambda w: launched.append(True))
    try:
        assert fetch_worker.check(w, now=lambda: NOW)
        assert old_stop.is_set() and launched == [True] and w['restarts'] == 1
        log = pd.read_csv(os.path.join('data', 'run_log.csv'))
        assert log['command'].tolist() == ['scheduled restart']
        assert 'stuck since 06:00 UTC' in log['summary'].iloc[0]
        assert os.path.exists(os.path.join('data', 'fetch_hangs.log'))
        w['status']['beat'] = NOW                                       # a healthy loop is left alone
        assert not fetch_worker.check(w, now=lambda: NOW)
    finally:
        stuck.set()


def _alive_loop():
    done = threading.Event()
    thread = threading.Thread(target=done.wait, args=(5,), daemon=True)
    thread.start()
    return thread, done


def test_a_sleep_is_logged_as_a_sleep_and_the_loop_is_left_to_go_on(tmp_path, monkeypatch):
    """The 28.11 case: the supervisor's checks stop at 11:23 with the computer and resume at 18:11; the loop's
    beat is as old. That's a sleep, not a stuck loop: no restart, no thread dump."""
    monkeypatch.chdir(tmp_path)
    os.makedirs('data')
    thread, done = _alive_loop()
    asleep, woke = datetime(2026, 11, 28, 11, 23, tzinfo=UTC), datetime(2026, 11, 28, 18, 11, tzinfo=UTC)
    w = {'thread': thread, 'stop': threading.Event(), 'restarts': 0,
         'status': {'beat': asleep, 'state': 'waiting'}, 'checked': asleep}
    launched = []
    monkeypatch.setattr(fetch_worker, '_launch', lambda w: launched.append(True))
    try:
        assert not fetch_worker.check(w, now=lambda: woke)
        log = pd.read_csv(os.path.join('data', 'run_log.csv'))
        assert log['command'].tolist() == ['computer asleep']
        assert 'from 28.11 11:23 to 18:11 UTC' in log['summary'].iloc[0]
        assert log['seconds'].iloc[0] == (woke - asleep).total_seconds()
        # a minute later the loop is still in the run it was in when the computer slept (its beat still old):
        # its time limit counts from the wake-up, so it isn't replaced yet...
        assert not fetch_worker.check(w, now=lambda: woke + timedelta(minutes=1))
        # ...but it is once it stays silent for a slot's limit and the margin after waking
        later = woke + timedelta(minutes=6) + fetch_worker.STALE_MARGIN + timedelta(minutes=1)
        for minute in range(2, int((later - woke).total_seconds() // 60)):
            fetch_worker.check(w, now=lambda: woke + timedelta(minutes=minute))     # the checks, a minute apart
        assert fetch_worker.check(w, now=lambda: later)
        assert launched == [True] and w['restarts'] == 1
        assert os.path.exists(os.path.join('data', 'fetch_hangs.log'))              # a real hang: stacks dumped
        assert pd.read_csv(os.path.join('data', 'run_log.csv'))['command'].tolist() == ['computer asleep',
                                                                                       'scheduled restart']
    finally:
        done.set()


def test_checks_a_minute_apart_are_not_a_sleep(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    os.makedirs('data')
    thread, done = _alive_loop()
    w = {'thread': thread, 'stop': threading.Event(), 'restarts': 0, 'status': {'beat': NOW, 'state': 'waiting'}}
    try:
        for minute in range(10):
            t = NOW + timedelta(minutes=minute)
            w['status']['beat'] = t
            assert not fetch_worker.check(w, now=lambda: t)
        assert not os.path.exists(os.path.join('data', 'run_log.csv'))
    finally:
        done.set()
