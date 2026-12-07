"""fetch_loop.loop through whole nights under a fake clock: what runs, what is logged as missed, and how it behaves
when the computer sleeps, the dashboard was closed, or another worker holds the schedule. Each slot's run is
stubbed (no network); the loop's pauses move the fake clock instead of waiting. Run with: python -m pytest tests"""
import json
import os
import threading
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

import fetch_loop
import fetch_schedule
from daily_snapshot import RUN_LOG, log_run

pytestmark = pytest.mark.integration

UTC = timezone.utc
H, M = (lambda h: timedelta(hours=h)), (lambda m: timedelta(minutes=m))
START = datetime(2026, 11, 28, 18, 0, tzinfo=UTC)
NIGHT = [(1, datetime(2026, 11, 28, 22, 0, tzinfo=UTC)), (2, datetime(2026, 11, 28, 23, 0, tzinfo=UTC)),
         (3, datetime(2026, 11, 29, 1, 0, tzinfo=UTC))]


def _events(tips):
    return [{'event_id': e, 'start_time': t.strftime('%Y-%m-%dT%H:%M:%SZ')} for e, t in tips]


class Night:
    """Runs fetch_loop.loop from `start` until `until` on a fake clock. ran: (time, slot kind) of every run.
    sleep=(at, back): the clock jumps from `at` to `back` at the first pause past `at` (the computer slept)."""

    def __init__(self, monkeypatch, tips=NIGHT, start=START, until=None, sleep=None, list_fails=0):
        self.t, self.until, self.sleep, self.list_fails = start, until or max(t for _, t in tips) + M(5), sleep, \
            list_fails
        self.events, self.ran, self.states = _events(tips), [], []
        monkeypatch.setattr(fetch_loop, 'run_guarded', self._run)
        monkeypatch.setattr(fetch_loop, '_pause', self._pause)
        monkeypatch.setattr(fetch_loop, '_snapshot_age', lambda now: timedelta(0))
        monkeypatch.setattr(fetch_loop, '_list_events', lambda: self.events)

    def now(self):
        return self.t

    def _run(self, slot, now, limit):
        self.ran.append((self.t, slot.kind))
        if slot.kinds == ('start',) and self.list_fails:
            self.list_fails -= 1
            return {'ok': False, 'summary': 'listing failed', 'events': None, 'at': self.t}
        log_run(self.t, 'snapshot' if slot.priced else 'quotes', f"scheduled {slot.kind}", 0, 1.0, 'ok')
        self.t += timedelta(seconds=20)
        return {'ok': True, 'summary': 'ok', 'events': self.events, 'at': self.t}

    def _pause(self, stop, seconds, status, now):
        self.states.append(status.get('state'))
        self.t += timedelta(seconds=seconds)
        if self.sleep and self.sleep[0] <= self.t < self.sleep[1]:
            self.t, self.sleep = self.sleep[1], None
        status['beat'] = self.t
        if self.t >= self.until:
            stop.set()

    def run(self):
        stop = threading.Event()
        fetch_loop.loop(stop, {}, keep_awake=False, now=self.now)
        return self


def _log():
    return pd.read_csv(RUN_LOG) if os.path.exists(RUN_LOG) else pd.DataFrame(columns=['command', 'summary'])


def _scheduled(kinds_after_start):
    return [k for _, k in kinds_after_start if k != 'start']


def test_a_normal_night_runs_every_slot_once_in_order(data_dir, monkeypatch):
    night = Night(monkeypatch).run()
    # the start-up run reads every game, so a slot due right at the start (18:00 hourly) counts as done by it
    expected = fetch_schedule.night_slots(NIGHT, START)
    assert night.ran[0] == (START, 'start')
    assert [(t.replace(second=0), k) for t, k in night.ran[1:]] == [(s.at, s.kind) for s in expected]
    log = _log()
    assert not log['summary'].str.contains('missed|nobody ran|stuck').any()


def test_the_computer_sleeping_mid_slate_skips_its_slots_and_logs_each(data_dir, monkeypatch):
    asleep, back = datetime(2026, 11, 28, 21, 10, tzinfo=UTC), datetime(2026, 11, 28, 23, 50, tzinfo=UTC)
    night = Night(monkeypatch, sleep=(asleep, back)).run()
    slots = fetch_schedule.night_slots(NIGHT, START - fetch_schedule.LATE)
    slept_through = [s for s in slots if asleep < s.at < back - fetch_schedule.LATE]
    ran = {t.replace(second=0) for t, _ in night.ran}
    assert slept_through and not ran & {s.at for s in slept_through}
    skipped = _log()[_log()['summary'].str.contains('was missed')]
    assert len(skipped) == len(slept_through)
    assert all(f"{s.at:%H:%M} UTC was missed" in text for s, text in zip(slept_through, skipped['summary']))
    # after waking, the rest of the night runs on time
    later = [s for s in slots if s.at >= back]
    assert later and {s.at for s in later} <= ran


def test_waking_up_catches_up_at_once_priced_when_the_snapshot_is_old(data_dir, monkeypatch):
    # 7.12: after a 17 h sleep the next run was an hourly one that saved quotes only, so Tonight had no lines for
    # another hour; now the wake-up itself runs over every game, priced since the snapshot is over an hour old
    asleep, back = datetime(2026, 11, 28, 19, 10, tzinfo=UTC), datetime(2026, 11, 28, 20, 25, tzinfo=UTC)
    night = Night(monkeypatch, sleep=(asleep, back))
    monkeypatch.setattr(fetch_loop, '_snapshot_age', lambda now: H(2) if now >= back else timedelta(0))
    night.run()
    first_after = next((t, k) for t, k in night.ran if t >= back)
    assert first_after == (back, 'catch-up')
    log = _log()
    assert log[log['command'] == 'scheduled catch-up']['job'].tolist() == ['snapshot']


def test_waking_up_with_a_fresh_snapshot_catches_up_with_quotes_only(data_dir, monkeypatch):
    asleep, back = datetime(2026, 11, 28, 19, 10, tzinfo=UTC), datetime(2026, 11, 28, 20, 25, tzinfo=UTC)
    Night(monkeypatch, sleep=(asleep, back)).run()
    log = _log()
    assert log[log['command'] == 'scheduled catch-up']['job'].tolist() == ['quotes']


def _closed_overnight(data_dir):
    """The 28-29 Nov case: the last scheduled run 19:00, the games read then, the dashboard closed until 15:06."""
    log_run(datetime(2026, 11, 28, 19, 0, tzinfo=UTC), 'quotes', 'scheduled hourly', 0, 30.0, 'ok')
    from espn_scraper.storage import append_snapshot
    append_snapshot('superbet_event_fetches', pd.DataFrame(
        [{'fetched_at': '2026-11-28T19:00:00Z', 'event_id': e, 'start_time': t.strftime('%Y-%m-%dT%H:%M:%SZ'),
          'n_props': 100, 'n_game_odds': 10, 'run_kind': 'hourly'} for e, t in NIGHT],
        columns=fetch_loop.EVENT_FETCH_COLUMNS))


def test_a_dashboard_closed_overnight_logs_every_slot_since_the_last_run(data_dir, monkeypatch):
    _closed_overnight(data_dir)
    restart = datetime(2026, 11, 29, 15, 6, tzinfo=UTC)
    tonight = [(4, datetime(2026, 11, 29, 23, 0, tzinfo=UTC))]
    Night(monkeypatch, tips=tonight, start=restart, until=restart + M(2)).run()
    missed = _log()[_log()['command'] == 'scheduled missed']
    assert len(missed) == 1
    text = missed['summary'].iloc[0]
    expected = fetch_loop.missed_slots(NIGHT + tonight, datetime(2026, 11, 28, 19, 0, tzinfo=UTC), restart)
    assert f"{len(expected)} slots nobody ran" in text
    assert "(28.11 20:00 hourly to" in text               # from the first slot after the last run, not 12 h back
    assert "3 games had no fetch in their last hour" in text


def test_missed_slots_reach_back_to_the_last_run_but_not_past_a_week():
    tip = datetime(2026, 11, 28, 22, 0, tzinfo=UTC)
    started = tip + H(17)
    assert any('T-60' in s.kinds for s in fetch_loop.missed_slots([(1, tip)], tip - H(3), started))
    long_ago = fetch_loop.missed_slots([(1, tip)], tip - timedelta(days=30), tip + timedelta(days=8))
    assert long_ago == []                                  # a game over a week back isn't reported again


def test_another_worker_holds_the_schedule_until_its_heartbeat_is_stale(data_dir, monkeypatch):
    with open(fetch_loop.WORKER_FILE, 'w', encoding='utf-8') as f:
        json.dump({'owner': 'other:1:1', 'heartbeat': START.isoformat()}, f)
    night = Night(monkeypatch, until=START + M(10)).run()
    assert night.states[0] == 'another worker is running'
    first_run = night.ran[0][0]
    assert first_run - START >= fetch_loop.HEARTBEAT_STALE    # took over only once the other one went quiet


def test_a_failed_listing_at_start_is_tried_again(data_dir, monkeypatch):
    night = Night(monkeypatch, until=START + M(20), list_fails=1).run()
    starts = [t for t, k in night.ran if k == 'start']
    assert len(starts) == 2 and starts[1] - starts[0] >= M(5)
