"""Properties that must hold for any input, checked on many generated ones (hypothesis): the schedule's slots, which
slot is due, settling a line, the calibration mapping and name matching. A failure prints the smallest input that
breaks the rule. Run with: python -m pytest tests"""
import os
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
from hypothesis import HealthCheck, assume, given, settings, strategies as st

import fetch_schedule
from fetch_schedule import MERGE_GAP, Config, due, night_slots
from name_resolver import normalize
from tests.factories import game, log, prop_line

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SINCE = datetime(2026, 11, 28, 15, 0, tzinfo=timezone.utc)
FAST = settings(max_examples=150, deadline=None)

# a night: 1-8 games, tip-offs on the half hour within 30 h of SINCE (several may share one)
tips = st.lists(st.integers(min_value=1, max_value=60).map(lambda k: SINCE + timedelta(minutes=30 * k)),
                min_size=1, max_size=8).map(lambda ts: list(enumerate(ts, start=1)))
configs = st.builds(Config, hourly_every=st.integers(0, 6), hourly_horizon=st.integers(1, 48),
                    last_hour=st.lists(st.sampled_from([90, 60, 45, 40, 30, 20, 10, 5]), unique=True, max_size=5)
                    .map(lambda m: tuple(sorted(m, reverse=True))),
                    priced_every=st.integers(0, 12), late=st.integers(1, 30)).filter(lambda c: not c.problems())


# --- the schedule (fetch_schedule) ---

@FAST
@given(tips, configs)
def test_slots_are_in_order_apart_and_before_the_last_tip(events, cfg):
    slots = night_slots(events, SINCE, cfg)
    last_tip = max(t for _, t in events)
    assert all(SINCE < s.at < last_tip for s in slots)
    assert all(b.at - a.at > MERGE_GAP for a, b in zip(slots, slots[1:]))       # merged when closer
    assert all(s.event_ids for s in slots)                                       # a slot reads some game


@FAST
@given(tips, configs)
def test_every_game_is_read_in_its_last_hour(events, cfg):
    assume(cfg.last_hour)
    slots = night_slots(events, SINCE, cfg)
    first = timedelta(minutes=max(cfg.last_hour))
    for event, tip in events:
        if tip - first <= SINCE:
            continue                                                             # its last hour began before
        reads = [s for s in slots if event in s.event_ids and tip - first - timedelta(minutes=15) <= s.at < tip]
        assert reads, f"game {event} at {tip:%H:%M} isn't read in its last hour"


@FAST
@given(tips, configs, st.integers(0, 30 * 60), st.one_of(st.none(), st.integers(0, 30 * 60)))
def test_due_never_runs_a_slot_twice_or_late(events, cfg, now_min, done_min):
    slots = night_slots(events, SINCE, cfg)
    now = SINCE + timedelta(minutes=now_min)
    done = None if done_min is None else SINCE + timedelta(minutes=min(done_min, now_min))
    slot, skipped = due(slots, now, done, cfg.late_by)
    for s in skipped + ([slot] if slot else []):
        assert done is None or s.at > done                                       # nothing done is due again
        assert s.at <= now
    assert all(now - s.at > cfg.late_by for s in skipped)                        # only what's too late is skipped
    if slot:
        assert now - slot.at <= cfg.late_by and slot not in skipped


@FAST
@given(st.dictionaries(st.sampled_from(['hourly_every', 'hourly_horizon', 'last_hour', 'priced_every', 'rotowire',
                                        'late', 'slot_limit', 'other']),
                       st.one_of(st.integers(-100, 100), st.text(max_size=3), st.lists(st.integers(-5, 300)),
                                 st.booleans(), st.none())))
def test_any_saved_settings_give_a_usable_schedule(saved):
    cfg = Config.from_dict(saved)
    assert cfg.problems() == []
    night_slots([(1, SINCE + timedelta(hours=5))], SINCE, cfg)                   # and it schedules without error


# --- settling a line (tracking.settle_props) ---

@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(line=st.integers(0, 45).flatmap(lambda k: st.sampled_from([k + 0.5, float(k)])),
       actual=st.integers(0, 50), pick=st.sampled_from(['Over', 'Under']),
       over=st.floats(1.05, 5.0).map(lambda x: round(x, 2)), under=st.floats(1.05, 5.0).map(lambda x: round(x, 2)))
def test_a_settled_lines_result_and_profit_follow_the_score(line, actual, pick, over, under):
    import sys
    if os.path.join(ROOT, 'dashboard') not in sys.path:
        sys.path.insert(0, os.path.join(ROOT, 'dashboard'))
    from tracking import settle_props
    settled = settle_props(pd.DataFrame([prop_line(line=line, pick=pick, over_odds=over, under_odds=under)]),
                           pd.DataFrame([log(PTS=actual)]), pd.DataFrame([game()]))
    r = settled.iloc[0]
    odds = over if pick == 'Over' else under
    if actual == line:
        assert r['result'] == 'push' and r['profit'] == 0
    else:
        won = actual > line if pick == 'Over' else actual < line
        assert r['result'] == ('win' if won else 'loss')
        assert r['profit'] == pytest.approx(odds - 1 if won else -1.0)


# --- the calibration mapping (metrics.calibrate) ---

chances = st.floats(0.001, 0.999)
coefs = st.fixed_dictionaries({'a': st.floats(0.2, 2.0), 'b': st.floats(0.01, 2.0), 'c': st.just(0.0),
                               'd': st.just(0.0)})


def _calibrate():
    import sys
    if os.path.join(ROOT, 'dashboard') not in sys.path:
        sys.path.insert(0, os.path.join(ROOT, 'dashboard'))
    from metrics import calibrate
    return calibrate


@FAST
@given(chances, chances, st.sampled_from(['Over', 'Under']))
def test_identity_coefficients_return_the_models_chance(p, market, side):
    assert _calibrate()(p, market, side) == pytest.approx(p, abs=1e-9)


@FAST
@given(chances, chances, chances, coefs)
def test_a_higher_model_chance_never_calibrates_lower(p1, p2, market, coef):
    calibrate = _calibrate()
    lo, hi = sorted((p1, p2))
    assert calibrate(lo, market, 'Under', coef) <= calibrate(hi, market, 'Under', coef) + 1e-12


@FAST
@given(chances, chances, coefs)
def test_the_two_sides_of_a_line_add_up_to_one_without_bias(p, market, coef):
    calibrate = _calibrate()
    both = calibrate(p, market, 'Under', coef) + calibrate(1 - p, 1 - market, 'Under', coef)
    assert both == pytest.approx(1.0, abs=1e-9)


# --- name matching (name_resolver.normalize) ---

names = st.lists(st.text(alphabet="abcdefghijklmnoprstuwyzéćšňöü'-.", min_size=2, max_size=9), min_size=2,
                 max_size=3).map(lambda parts: ' '.join(p.capitalize() for p in parts))


@FAST
@given(names)
def test_normalizing_twice_changes_nothing_and_case_doesnt_matter(name):
    key = normalize(name)
    assert normalize(key) == key
    assert normalize(name.upper()) == normalize(name.lower()) == key


@FAST
@given(names)
def test_last_comma_first_is_the_same_player(name):
    first, *rest = name.split(' ')
    assert normalize(f"{' '.join(rest)}, {first}") == normalize(name)
