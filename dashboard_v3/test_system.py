"""Data & system in words: each source on its own, the worst problem first, Home's one line."""
import pandas as pd
import pytest

from dashboard_v3.parts import system

OK_SOURCES = {'odds': {'level': 'ok', 'age_min': 12}, 'lineups': {'level': 'ok', 'age_min': 5},
              'model': {'level': 'missing'}, 'stats': {'level': 'ok', 'through': '2026-12-05'}}
RUNNING = {'enabled': True, 'running': True, 'next': '2026-12-06T17:30:00Z', 'skipped': 0, 'blocked_until': None}


def _with(**changes):
    return {k: (changes[k] if k in changes else v) for k, v in OK_SOURCES.items()}


@pytest.mark.parametrize('lang', ['en', 'pl'])
def test_all_well_names_the_next_scheduled_fetch(lang):
    found = system.problems(OK_SOURCES, True, RUNNING, lang)
    assert found == [] and system.level(found) == system.OK
    line = system.status_line(found, RUNNING, lang)
    assert line.startswith('🟢') and '18:30' in line          # Polish time
    assert len(system.source_rows(OK_SOURCES, True, 'm1', lang)) == 4


def test_each_source_is_judged_on_its_own_and_the_worst_comes_first():
    sources = _with(odds={'level': 'stale', 'age_min': 240}, stats={'level': 'stale', 'through': '2026-12-03'})
    found = system.problems(sources, False, RUNNING | {'enabled': False}, 'en')
    assert [p['source'] for p in found] == ['stats', 'model', 'odds', 'schedule']
    assert [p['level'] for p in found] == ['bad', 'bad', 'warn', 'warn']
    assert '2026-12-03' in found[0]['text'] and '4 h' in found[2]['text']
    line = system.status_line(found, RUNNING, 'en')
    assert line.startswith('🔴 Stats only through 2026-12-03') and line.endswith('(+3 more)')


def test_a_schedule_that_is_on_but_stopped_or_skipping_or_blocked_is_a_warning():
    texts = lambda s: [p['text'] for p in system.problems(OK_SOURCES, True, RUNNING | s, 'en')]  # noqa: E731
    assert texts({'running': False}) == ['Scheduled fetches are on but not running']
    assert texts({'skipped': 2}) == ['2 scheduled fetches were skipped']
    blocked = texts({'blocked_until': pd.Timestamp('2026-12-06T20:00:00Z')})
    assert blocked == ['Superbet is blocking requests until Sun 21:00']    # the block can end another day
    assert system.problems(OK_SOURCES, True, None, 'en') == []          # schedule unknown: not judged


def test_missing_sources_are_failures():
    found = system.problems(_with(odds={'level': 'missing', 'age_min': None},
                                  lineups={'level': 'missing', 'age_min': None}), True, RUNNING, 'en')
    assert system.level(found) == system.BAD and len(found) == 2
    rows = system.source_rows(_with(odds={'level': 'missing', 'age_min': None}), True, 'm1', 'en')
    assert rows[0]['icon'] == '🔴' and rows[0]['state'] == 'never fetched'


def test_a_skip_stops_warning_once_a_later_scheduled_fetch_succeeds():
    skipped = RUNNING | {'skipped': 1, 'skipped_at': pd.Timestamp('2026-12-06T01:00:00Z')}
    texts = lambda s: [p['text'] for p in system.problems(OK_SOURCES, True, s, 'en')]  # noqa: E731
    assert texts(skipped | {'last': {'ok': True, 'at': pd.Timestamp('2026-12-06T00:30:00Z')}})         == ['1 scheduled fetch was skipped']
    assert texts(skipped | {'last': {'ok': False, 'at': pd.Timestamp('2026-12-06T02:00:00Z')}})         == ['1 scheduled fetch was skipped']
    assert texts(skipped | {'last': {'ok': True, 'at': pd.Timestamp('2026-12-06T02:00:00Z')}}) == []


@pytest.mark.parametrize('lang', ['en', 'pl'])
def test_tonight_says_how_far_stored_stats_reach_and_only_missing_ones_are_missing(lang):
    behind = system.missing_texts(['lines', 'stats'], _with(stats={'level': 'stale', 'through': '2026-12-05'}), lang)
    assert len(behind) == 2 and '2026-12-05' in behind[1]
    none = system.missing_texts(['stats'], _with(stats={'level': 'missing', 'through': None}), lang)
    assert '2026-12-05' not in none[0]
    assert system.missing_texts(['stats'], None, lang) == none
