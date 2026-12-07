"""Can tonight be decided, and is the data collection running? dashboard v3's system status in words, without
Streamlit (tested in test_system.py): the Data & system page's readiness panel and Home's one-line status read it.

Each source keeps its own freshness (snapshots.sources_status): Superbet odds, RotoWire lineups, the ESPN stats and
the model's calibration. The scheduled fetches (fetch_loop, a thread of the dashboard) are the fifth thing: off,
they are a warning, not a failure, since a fetch can be made by hand."""
from typing import Dict, List, Optional

import pandas as pd

from i18n import t
from nba_core.freshness import PL, age_text

OK, WARN, BAD = 'ok', 'warn', 'bad'
ICONS = {OK: '🟢', WARN: '🟠', BAD: '🔴'}


def _age(item: Dict, lang: str) -> str:
    return age_text(pd.Timedelta(minutes=item['age_min']), lang) if item.get('age_min') is not None else ''


def _recent_skip(schedule: Dict) -> bool:
    """Skipped slots still worth a warning: fetch_loop's count only grows while the worker runs, so it counts
    only until a scheduled fetch after the last skip (skipped_at) succeeds."""
    if not schedule.get('skipped'):
        return False
    last, at = schedule.get('last') or {}, schedule.get('skipped_at')
    if not last.get('ok'):
        return True
    return at is not None and pd.Timestamp(last['at']) <= pd.Timestamp(at)


def problems(sources: Dict, calibrated: bool, schedule: Optional[Dict], lang: str) -> List[Dict]:
    """What stands in the way, worst first: [{'level', 'source', 'text'}]. sources: snapshots.sources_status;
    schedule: {'enabled', 'running', 'skipped', 'blocked_until'} of the scheduled fetches (None = not known)."""
    out = []
    stats = sources['stats']
    if stats['level'] == 'missing':
        out.append({'level': BAD, 'source': 'stats', 'text': t('v3.sys.p.stats_missing', lang)})
    elif stats['level'] != 'ok':
        out.append({'level': BAD, 'source': 'stats', 'text': t('v3.sys.p.stats', lang, day=stats['through'])})
    if not calibrated:
        out.append({'level': BAD, 'source': 'model', 'text': t('v3.sys.p.model', lang)})
    for key in ('odds', 'lineups'):
        item = sources[key]
        if item['level'] == 'missing':
            out.append({'level': BAD, 'source': key, 'text': t(f'v3.sys.p.{key}_missing', lang)})
        elif item['level'] != 'ok':
            out.append({'level': WARN, 'source': key, 'text': t(f'v3.sys.p.{key}', lang, age=_age(item, lang))})
    if schedule is not None:
        if schedule.get('blocked_until'):
            when = f"{pd.Timestamp(schedule['blocked_until']).tz_convert(PL):%a %H:%M}"
            out.append({'level': WARN, 'source': 'schedule', 'text': t('v3.sys.p.blocked', lang, when=when)})
        if not schedule.get('enabled'):
            out.append({'level': WARN, 'source': 'schedule', 'text': t('v3.sys.p.schedule_off', lang)})
        elif not schedule.get('running'):
            out.append({'level': WARN, 'source': 'schedule', 'text': t('v3.sys.p.schedule_stopped', lang)})
        elif _recent_skip(schedule):
            out.append({'level': WARN, 'source': 'schedule',
                        'text': t('v3.sys.p.skipped', lang, n=schedule['skipped'])})
    return sorted(out, key=lambda p: p['level'] != BAD)


def missing_texts(missing: List[str], sources: Optional[Dict], lang: str) -> List[str]:
    """Tonight's "Can't evaluate" reasons in words (selection.slate_state's 'missing': odds, lines, calibration,
    stats). Stats that are stored but behind say how far they reach, as on Data & system, not that none are
    stored; sources: snapshots.sources_status (None = not known)."""
    stats = (sources or {}).get('stats') or {}
    out = []
    for key in missing:
        if key == 'stats' and stats.get('level') not in (None, 'missing') and stats.get('through'):
            out.append(t('v3.missing.stats_old', lang, day=stats['through']))
        else:
            out.append(t(f'v3.missing.{key}', lang))
    return out


def level(found: List[Dict]) -> str:
    return BAD if any(p['level'] == BAD for p in found) else WARN if found else OK


def status_line(found: List[Dict], schedule: Optional[Dict], lang: str) -> str:
    """Home's one line: all well (with the next scheduled fetch), or the worst problem and how many more."""
    lv = level(found)
    if lv == OK:
        nxt = (schedule or {}).get('next')
        when = f"{pd.Timestamp(nxt).tz_convert(PL):%a %H:%M}" if nxt else None
        return f"{ICONS[OK]} " + (t('v3.sys.line_ok_next', lang, when=when) if when else t('v3.sys.line_ok', lang))
    more = len(found) - 1
    return f"{ICONS[lv]} {found[0]['text']}" + (t('v3.sys.line_more', lang, n=more) if more else '')


def source_rows(sources: Dict, calibrated: bool, model_version: str, lang: str) -> List[Dict]:
    """The readiness panel: one {'icon', 'name', 'state'} per source, each with its own freshness."""
    rows = []
    for key in ('odds', 'lineups'):
        item = sources[key]
        lv = OK if item['level'] == 'ok' else BAD if item['level'] == 'missing' else WARN
        state = t('v3.sys.never', lang) if item['level'] == 'missing' else t('v3.sys.ago', lang, age=_age(item, lang))
        rows.append({'icon': ICONS[lv], 'name': t(f'v3.sys.src.{key}', lang), 'state': state})
    stats = sources['stats']
    rows.append({'icon': ICONS[OK if stats['level'] == 'ok' else BAD], 'name': t('v3.sys.src.stats', lang),
                 'state': t('v3.sys.through', lang, day=stats['through']) if stats.get('through')
                 else t('v3.sys.never', lang)})
    rows.append({'icon': ICONS[OK if calibrated else BAD], 'name': t('v3.sys.src.model', lang),
                 'state': t('v3.sys.model_ok' if calibrated else 'v3.sys.model_bad', lang, version=model_version)})
    return rows
