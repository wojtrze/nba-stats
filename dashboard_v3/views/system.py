"""Data & system: can tonight be decided (each source with its own freshness, and what to do), the updates that fix
it, the scheduled fetches that keep it current, last night's collection, and what's stored.

The jobs are nba_core.jobs (subprocesses logged to data/run_log.csv), the same ones v2's Data center runs; after a
run this page clears v3's own caches (data.clear_stats / clear_live). Texts: v3.sys.* and v2's dc.* (shared)."""
import os
from datetime import date, datetime, timezone

import pandas as pd
import streamlit as st

from espn_scraper import CURRENT_SEASON, SEASONS
from espn_scraper.storage import load_snapshot, snapshot_dir, snapshot_exists
from i18n import t
from loaders import (SUPERBET_COOLDOWN, fetch_superbet, games, player_logs, season_label, season_status,
                     superbet_error, superbet_wait)
from metrics import score_check
from nba_core import fetch_worker, jobs, snapshots
from nba_core.freshness import PL
from nightly import MODEL_VERSION

from dashboard_v3.parts import data, system, ui

lang = ui.language()
st.title(t('v3.sys.title', lang))
st.caption(t('v3.sys.purpose', lang))


def queue(job: str, **options):
    """Buttons only queue a job; it runs at the top of the next run, so everything below shows what it fetched."""
    st.session_state['v3_job'] = (job, options)


# --- a queued job runs first ---
job = st.session_state.pop('v3_job', None)
if job:
    name, options = job
    cooldown = superbet_wait()           # read once: it can run out between two reads
    if name in ('routine', 'snapshot', 'fetch_superbet') and cooldown:
        # Superbet blocks frequent requests: every job that contacts it waits out the cooldown
        st.warning(t('dc.cooldown', lang, min=SUPERBET_COOLDOWN.seconds // 60, wait=cooldown.seconds // 60 + 1)
                   + (t('dc.stats_only', lang) if name == 'routine' else ""))
        if name == 'routine':
            jobs.update_stats(on_done=data.clear_stats)
    elif name == 'routine':
        if jobs.update_stats(on_done=data.clear_stats) == 0:
            jobs.save_snapshot(on_done=data.clear_live)
    elif name == 'stats':
        jobs.update_stats(on_done=data.clear_stats, **options)
    elif name == 'snapshot':
        jobs.save_snapshot(on_done=data.clear_live, **options)
    elif name == 'fetch_superbet':
        with st.spinner(t('dc.fetching', lang)):
            error = fetch_superbet()
        data.clear_live()
        if error:
            st.error(t('dc.fetch_failed', lang, error=error[:200]))
        else:
            st.toast(t('dc.fetched', lang))
    elif name == 'rotowire':
        data.clear_live()

now = datetime.now(timezone.utc)
status = data.system_status(now)
found = system.problems(status['sources'], status['calibrated'], status['schedule'], lang)

# --- 1. can tonight be decided? ---
with st.container(border=True):
    lv = system.level(found)
    verdict = {system.OK: 'v3.sys.ready', system.WARN: 'v3.sys.warn', system.BAD: 'v3.sys.not_ready'}[lv]
    st.markdown(f"{system.ICONS[lv]} **{t(verdict, lang)}**")
    rows = system.source_rows(status['sources'], status['calibrated'], MODEL_VERSION, lang)
    st.markdown('\n'.join(f"- {r['icon']} {r['name']}: {r['state']}" for r in rows))
    if found:
        st.markdown('\n'.join(f"- {system.ICONS[p['level']]} {p['text']}" for p in found))

# --- 2. update ---
st.subheader(t('v3.sys.actions', lang))
last = jobs.last_runs()
wait = superbet_wait()
again = t('dc.again_in', lang, n=wait.seconds // 60 + 1) if wait else None
with st.container(border=True):
    st.markdown(t('dc.routine', lang))
    st.button(t('dc.run_both', lang), type='primary', icon="▶️", on_click=queue, args=('routine',))

stats_col, odds_col, lineup_col = st.columns(3)
with stats_col.container(border=True):
    st.markdown(t('dc.stats_card', lang))
    seasons = season_status()
    current = seasons[seasons['season'] == season_label(CURRENT_SEASON)].iloc[0]
    m = st.columns(2)
    m[0].metric(t('dc.games_season', lang), int(current['games']), border=True)
    m[1].metric(t('dc.last_game', lang), f"{current['last game']:%b %d}" if current['last game'] else '–',
                border=True)
    st.button(t('dc.update', lang, season=season_label(CURRENT_SEASON)), width='stretch', on_click=queue,
              args=('stats',), help=t('dc.update_help', lang))
    with st.expander(t('dc.other', lang)):
        season = st.selectbox(t('dc.season', lang), sorted(SEASONS, reverse=True), format_func=season_label)
        how = st.radio(t('dc.other', lang), ['new', 'range', 'one', 'rebuild'], horizontal=True,
                       label_visibility='collapsed', format_func=lambda k: t(f'dc.how.{k}', lang))
        options = {'season': season}
        if how == 'range':
            d = st.columns(2)
            options['since'] = d[0].date_input(t('dc.from', lang), date.fromisoformat(SEASONS[season][0]))
            options['until'] = d[1].date_input(t('dc.to', lang),
                                               min(date.today(), date.fromisoformat(SEASONS[season][1])))
        elif how == 'one':
            options = {'game': st.text_input(t('dc.game_id', lang), placeholder="401898398",
                                             help=t('dc.game_id_help', lang))}
        elif how == 'rebuild':
            options['rebuild'] = st.checkbox(t('dc.rebuild_confirm', lang, season=season_label(season)))
        ready = (how != 'one' or options.get('game')) and (how != 'rebuild' or options['rebuild'])
        st.button(t('dc.run', lang), disabled=not ready, width='stretch', on_click=queue, args=('stats',),
                  kwargs=options)
    run = last.get('stats')
    if run:
        when = pd.to_datetime(run['started_at'], utc=True).tz_convert(PL).strftime('%a %d %b %H:%M')
        st.caption(t('dc.last_stats', lang, ok="✅" if run['exit_code'] == 0 else "❌", when=when,
                     summary=run['summary'] if isinstance(run['summary'], str) else t('dc.no_output', lang)))

offers, roto = status['offers'], status['rotowire']
with odds_col.container(border=True):
    st.markdown(t('dc.superbet_card', lang))
    m = st.columns(2)
    m[0].metric(t('dc.lines', lang), len(offers['props']), border=True, help=t('dc.lines_help', lang))
    m[1].metric(t('dc.games', lang), offers['game_odds']['event_id'].nunique() if len(offers['game_odds']) else 0,
                border=True, help=t('dc.games_help', lang))
    st.caption(t('dc.superbet_caption', lang, min=SUPERBET_COOLDOWN.seconds // 60))
    if superbet_error():
        st.warning(t('dc.last_failed', lang, error=superbet_error()[:150]))
    b = st.columns(2)
    b[0].button(t('dc.fetch', lang), key='fetch_superbet', width='stretch', disabled=wait is not None,
                on_click=queue, args=('fetch_superbet',), help=again or t('dc.fetch_help', lang))
    b[1].button(t('dc.snapshot', lang), key='snap_superbet', width='stretch', disabled=wait is not None,
                on_click=queue, args=('snapshot',), help=again or t('dc.snapshot_help', lang))

with lineup_col.container(border=True):
    st.markdown(t('dc.rotowire_card', lang))
    listed = roto['lineups']
    confirmed = listed.drop_duplicates('team')['lineup_status'].eq('confirmed').sum() if len(listed) else 0
    m = st.columns(2)
    m[0].metric(t('dc.teams', lang), listed['team'].nunique() if len(listed) else 0,
                t('dc.confirmed', lang, n=confirmed), delta_color='off', delta_arrow='off', border=True,
                help=t('dc.teams_help', lang))
    m[1].metric(t('dc.may_not_play', lang), int((listed['role'] == 'may_not_play').sum()) if len(listed) else 0,
                border=True, help=t('dc.may_not_play_help', lang))
    if roto.get('error'):
        st.warning(t('dc.rw_error', lang, error=roto['error'][:150]))
    b = st.columns(2)
    b[0].button(t('dc.fetch_live', lang), key='fetch_rotowire', width='stretch', on_click=queue, args=('rotowire',),
                help=t('dc.fetch_live_help', lang))
    b[1].button(t('dc.tomorrow', lang), key='snap_tomorrow', width='stretch', on_click=queue, args=('snapshot',),
                disabled=wait is not None, kwargs={'tomorrow': True}, help=t('dc.tomorrow_help', lang))
st.caption(t('dc.rw_caption', lang))


# --- 3. the scheduled fetches (fetch_loop, a thread of this dashboard) ---
@st.fragment(run_every=30)
def schedule_card():
    import fetch_loop
    import power_events
    import superbet_fetcher
    from http_polite import DAILY_REQUEST_BUDGET, requests_today
    from tracking import CLOSE_MAX_AGE_MIN, close_coverage
    fetch_worker.follow_settings()           # also restarts a worker stopped to change keep_awake
    settings = fetch_loop.worker_settings()
    with st.container(border=True):
        st.markdown(t('dc.schedule_card', lang))
        st.caption(t('dc.schedule_how', lang))
        c = st.columns(2)
        enabled = c[0].toggle(t('dc.schedule_switch', lang), value=settings['enabled'], key='schedule_on')
        awake = c[1].toggle(t('dc.keep_awake', lang), value=settings['keep_awake'], key='schedule_awake',
                            help=t('dc.keep_awake_help', lang))
        if (enabled, awake) != (settings['enabled'], settings['keep_awake']):
            fetch_loop.save_worker_settings(enabled=enabled, keep_awake=awake)
            if awake != settings['keep_awake']:
                fetch_worker.stop()          # restarted with the new setting on the next run
            fetch_worker.follow_settings()
        if enabled and not awake:
            st.warning(t('dc.awake_off', lang))
        s = fetch_worker.status()
        raw = s.get('state', 'stopped') if s['running'] else 'stopped'
        if raw.startswith('another'):
            state = t('dc.state.other', lang)
        elif raw.startswith('fetching'):
            state = t('dc.state.fetching', lang) + raw[len('fetching'):]
        elif raw in ('waiting', 'starting', 'stopped'):
            state = t(f'dc.state.{raw}', lang)
        else:
            state = raw
        nxt = s.get('next')
        st.markdown(t('dc.schedule_state', lang, state=state, games=s.get('games', 0),
                      next=f"{pd.Timestamp(nxt).tz_convert(PL):%a %H:%M}" if nxt else '–'))
        last_run = s.get('last')
        if last_run:
            st.caption(t('dc.schedule_last', lang, ok="✅" if last_run['ok'] else "❌", summary=last_run['summary'],
                         when=f"{pd.Timestamp(last_run['at']).tz_convert(PL):%H:%M}"))
        if s.get('skipped'):
            st.warning(t('dc.schedule_skipped', lang, n=s['skipped']))
        st.caption(t('dc.schedule_budget', lang, n=requests_today(superbet_fetcher.HOST),
                     budget=DAILY_REQUEST_BUDGET))
        reads = load_snapshot('superbet_event_fetches') if snapshot_exists('superbet_event_fetches') else None
        cover = close_coverage(reads, pd.Timestamp.now(tz='UTC')) if reads is not None and len(reads) else None
        if cover:
            st.caption(t('dc.schedule_closes', lang, night=f"{cover['night']:%d.%m}", n=cover['valid'],
                         games=cover['games'], minutes=CLOSE_MAX_AGE_MIN))
        power = power_events.power_status()
        if power and power['on_battery']:
            st.warning(t('dc.on_battery', lang, pct=power['percent'] if power['percent'] is not None else '?'))


def _pl(ts) -> str:
    return f"{pd.Timestamp(ts).tz_convert(PL):%H:%M}"


@st.cache_data(ttl=600, show_spinner=False)
def _collection(stamp: str):
    """Last night's collection report (tracking.collection_report) with the computer's sleeps in its gaps;
    `stamp` (the run log's size and the hour) refreshes it."""
    import power_events
    from daily_snapshot import RUN_LOG
    from tracking import collection_report
    if not (snapshot_exists('superbet_event_fetches') and os.path.exists(RUN_LOG)):
        return None
    reads = load_snapshot('superbet_event_fetches')
    known = load_snapshot('superbet_props', columns=['event_id', 'start_time']).drop_duplicates() \
        if snapshot_exists('superbet_props') else reads[['event_id', 'start_time']]
    report = collection_report(reads, known, pd.read_csv(RUN_LOG), pd.Timestamp.now(tz='UTC'))
    if report and report['gaps']:
        events = power_events.sleep_events(report['gaps'][0][0] - pd.Timedelta(hours=2))
        report['sleeps'] = power_events.sleeps_in(events, report['gaps'])
    return report


def collection_card():
    import power_events
    from daily_snapshot import RUN_LOG
    from tracking import CLOSE_MAX_AGE_MIN
    stamp = f"{os.path.getsize(RUN_LOG) if os.path.exists(RUN_LOG) else 0}:{pd.Timestamp.now():%Y%m%d%H}"
    report = _collection(stamp)
    if not report:
        return
    with st.container(border=True):
        st.markdown(t('dc.cover', lang))
        night = f"{report['night']:%d.%m}"
        if report['valid'] == report['games']:
            st.markdown(t('dc.cover_ok', lang, night=night, games=report['games']))
        else:
            st.markdown(t('dc.cover_partial', lang, night=night, n=report['valid'], games=report['games'],
                          minutes=CLOSE_MAX_AGE_MIN))
        for gap in report.get('sleeps', []):
            if gap['sleep_at'] is not None:
                reason = gap['reason']
                reason = t(f'dc.reason.{reason}', lang) if reason in power_events.REASONS.values() else reason
                wake = t('dc.cover_wake', lang, wake=_pl(gap['wake_at'])) if gap['wake_at'] is not None else ''
                st.markdown('- ' + t('dc.cover_gap_sleep', lang, start=_pl(gap['from']), end=_pl(gap['to']),
                                     sleep=_pl(gap['sleep_at']), reason=reason, wake=wake))
            else:
                st.markdown('- ' + t('dc.cover_gap_off', lang, start=_pl(gap['from']), end=_pl(gap['to'])))
        for key in ('stuck', 'restarts', 'offline'):
            if report[key]:
                st.markdown('- ' + t(f'dc.cover_{key}', lang, n=report[key]))
        st.caption(t('dc.limits', lang))


def settings_card():
    import fetch_loop
    import fetch_schedule
    from http_polite import DAILY_REQUEST_BUDGET
    saved = fetch_loop.schedule_config()
    d = fetch_schedule.DEFAULT
    every_h, every_p = [0, 1, 2, 3, 4, 6], [0, 1, 2, 3, 4, 6, 12]
    with st.expander(t('dc.settings', lang)):
        hours = lambda n: t('dc.set.off', lang) if n == 0 else t('dc.set.hours', lang, n=n)  # noqa: E731
        c = st.columns(2)
        hourly_every = c[0].selectbox(t('dc.set.hourly_every', lang), every_h,
                                      index=every_h.index(saved.hourly_every) if saved.hourly_every in every_h else 1,
                                      format_func=hours, help=t('dc.set.hourly_every_help', lang), key='set_hourly')
        horizon = c[1].number_input(t('dc.set.hourly_horizon', lang), 1, 48, saved.hourly_horizon, key='set_horizon')
        options = sorted(set((120, 90, 60, 45, 40, 30, 20, 15, 10, 5, 2) + saved.last_hour), reverse=True)
        last_hour = st.multiselect(t('dc.set.last_hour', lang), options, default=list(saved.last_hour),
                                   format_func=lambda m: f"T-{m}", help=t('dc.set.last_hour_help', lang),
                                   key='set_last_hour')
        c = st.columns(2)
        priced_every = c[0].selectbox(t('dc.set.priced_every', lang), every_p,
                                      index=every_p.index(saved.priced_every) if saved.priced_every in every_p else 2,
                                      format_func=hours, help=t('dc.set.priced_every_help', lang), key='set_priced')
        rotowire = c[1].checkbox(t('dc.set.rotowire', lang), saved.rotowire, key='set_rotowire')
        c = st.columns(2)
        late = c[0].number_input(t('dc.set.late', lang), 1, 30, saved.late, key='set_late')
        slot_limit = c[1].number_input(t('dc.set.slot_limit', lang), 2, 30, saved.slot_limit,
                                       help=t('dc.set.slot_limit_help', lang), key='set_slot_limit')
        cfg = fetch_schedule.Config(hourly_every=int(hourly_every), hourly_horizon=int(horizon),
                                    last_hour=tuple(sorted({int(m) for m in last_hour}, reverse=True)),
                                    priced_every=int(priced_every), rotowire=bool(rotowire), late=int(late),
                                    slot_limit=int(slot_limit))
        problems = cfg.problems()
        plan = fetch_loop.plan(fetch_loop.known_tips(), pd.Timestamp.now(tz='UTC').to_pydatetime(), cfg)
        requests = int(plan['requests'].sum()) if len(plan) else 0
        if len(plan):
            st.markdown(t('dc.set.preview', lang, runs=len(plan), n=requests, budget=DAILY_REQUEST_BUDGET))
            shown = plan.assign(at=plan['at'].map(lambda a: f"{pd.Timestamp(a).tz_convert(PL):%a %H:%M}"))
            st.dataframe(shown, hide_index=True, width='stretch', height=200)
        else:
            st.caption(t('dc.set.no_games', lang))
        over = requests > DAILY_REQUEST_BUDGET
        if problems:
            st.error(t('dc.set.invalid', lang, what=', '.join(problems)))
        elif over:
            st.error(t('dc.set.over_budget', lang))
        c = st.columns(2)
        if c[0].button(t('dc.set.save', lang), disabled=bool(problems) or over or cfg == saved, type='primary'):
            fetch_loop.save_worker_settings(schedule=cfg)
            st.success(t('dc.set.saved', lang))
        if c[1].button(t('dc.set.reset', lang), disabled=saved == d):
            fetch_loop.save_worker_settings(schedule=d)
            for key in ('set_hourly', 'set_horizon', 'set_last_hour', 'set_priced', 'set_rotowire', 'set_late',
                        'set_slot_limit'):
                st.session_state.pop(key, None)
            st.rerun()
        st.caption(t('dc.set.limits_fixed', lang, budget=DAILY_REQUEST_BUDGET))


schedule_card()
collection_card()
settings_card()

# --- 4. what's stored, runs, checks ---
st.subheader(t('v3.sys.stored', lang))
evaluations = snapshots.load(snapshots.EVALUATIONS)
reviews = snapshots.load(snapshots.REVIEWS)
from bets import load_bets  # noqa: E402
newest = evaluations['night'].max() if len(evaluations) else None
st.caption(t('v3.sys.v3_stores', lang, evaluations=len(evaluations), reviews=len(reviews), bets=len(load_bets()),
             night=f"{pd.Timestamp(newest):%b %d}" if newest else '–',
             newest=int((evaluations['night'] == newest).sum()) if newest else 0))
stored_tab, runs_tab, names_tab, quality_tab = st.tabs([t(f'dc.tab.{k}', lang)
                                                        for k in ('stored', 'runs', 'names', 'quality')])

with stored_tab:
    st.dataframe(seasons, hide_index=True, width='stretch')
    rows = []
    for name in ['superbet_props', 'superbet_game_odds', 'rotowire_lineups', snapshots.EVALUATIONS,
                 snapshots.REVIEWS]:
        fetched = load_snapshot(name, columns=['fetched_at'])['fetched_at'] if snapshot_exists(name) \
            else pd.Series(dtype=object)
        rows.append({'file': snapshot_dir(CURRENT_SEASON, name), 'rows': len(fetched),
                     'snapshots': fetched.nunique(), 'first': fetched.min() if len(fetched) else None,
                     'last': fetched.max() if len(fetched) else None})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width='stretch')

with runs_tab:
    runs = jobs.recent_runs()
    if runs.empty:
        st.caption(t('dc.no_runs', lang, path=jobs.RUN_LOG))
    else:
        st.dataframe(runs, hide_index=True, width='stretch')

with names_tab:
    unmatched = []
    if len(listed) and 'player_id_ESPN' in listed:
        for _, r in listed[listed['player_id_ESPN'].isna()].iterrows():
            unmatched.append({'source': 'RotoWire', 'name': r['name'], 'team': r['team'],
                              'note': r.get('injury') or r.get('role')})
    props = offers['props']
    if len(props) and 'player_id_ESPN' in props:
        for _, r in props[props['player_id_ESPN'].isna()].drop_duplicates('name').iterrows():
            unmatched.append({'source': 'Superbet', 'name': r['name'], 'team': f"{r['away']} @ {r['home']}",
                              'note': ''})
    if unmatched:
        st.warning(t('dc.unmatched', lang, n=len(unmatched)))
        st.dataframe(pd.DataFrame(unmatched), hide_index=True, width='stretch')
    else:
        st.success(t('dc.all_matched', lang))

with quality_tab:
    bad = score_check(games(), player_logs())
    if bad.empty:
        st.success(t('dc.points_ok', lang))
    else:
        st.warning(t('dc.points_bad', lang, n=len(bad)))
        st.dataframe(bad, width='stretch')
