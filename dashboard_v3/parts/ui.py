"""dashboard v3's Streamlit pieces: session choices (language, analysis mode) and how a card, the source strip and
the state panel are drawn. What they say is built elsewhere (bet_card, nba_core); this only lays it out.

Everything a person needs is on the page: nothing depends on hover (a help icon repeats what's already written),
and every layout is one column on a phone (Streamlit stacks columns below 640 px)."""
from datetime import datetime, timezone
from typing import Dict, List, Optional

import pandas as pd
import streamlit as st

import i18n
from i18n import t, value
from nba_core.freshness import PL, age_text
from nba_core.pricing_contract import ANALYSIS_PROFILE, DECISION_PROFILE
from nba_core import selection as sel


# the app's pages by key (app.py fills it), so a page can switch to another
PAGES: Dict[str, object] = {}


# --- session choices (never saved to disk) ---

def language() -> str:
    return st.session_state.get('_language', i18n.DEFAULT)


def language_picker():
    st.session_state.setdefault('language', language())
    choice = st.segmented_control(t('language', language()), list(i18n.LANGS), format_func=i18n.LANGUAGE_NAMES.get,
                                  key='language', label_visibility='collapsed')
    st.session_state['_language'] = choice or language()


def analysis_switch():
    st.session_state.setdefault('analysis', st.session_state.get('_analysis', False))
    st.toggle(t('v3.analysis.toggle', language()), key='analysis', help=t('v3.analysis.help', language()))
    st.session_state['_analysis'] = st.session_state['analysis']


def profile() -> str:
    """The cost profile this session prices with: DECISION_PROFILE unless analysis mode is on."""
    return ANALYSIS_PROFILE if st.session_state.get('_analysis') else DECISION_PROFILE


# --- small formatters ---

def tip(start_time, now: Optional[datetime] = None) -> str:
    from schedule import tip_label
    return tip_label(start_time, now or datetime.now(timezone.utc))


def _local(when) -> pd.Timestamp:
    ts = pd.Timestamp(when)
    return (ts.tz_localize('UTC') if ts.tzinfo is None else ts).tz_convert(PL)


def slate_line(records: pd.DataFrame, lang: str) -> str:
    """'Thu Oct 22 slate (US Eastern night) · tip-offs 01:30–04:00 Polish time'."""
    if records.empty:
        return t('v3.home.no_slate', lang)
    night = pd.Timestamp(records['night'].dropna().min())
    starts = sorted(_local(s) for s in records['start_time'].dropna().unique())
    first, last = f"{starts[0]:%a %H:%M}", f"{starts[-1]:%a %H:%M}"
    key = 'v3.home.one_tip' if first == last else 'v3.home.slate'
    return t(key, lang, night=f"{night:%a %b %d}", first=first, last=last)


def _source(item: Dict, ok_key: str, missing_key: str, lang: str) -> str:
    level = item['level']
    if level == 'missing':
        return f"🔴 {t(missing_key, lang)}"
    icon = '🟢' if level == 'ok' else '🟠'
    return f"{icon} {t(ok_key, lang, age=age_text(pd.Timedelta(minutes=item['age_min']), lang))}"


def sources_strip(sources: Dict, state: Dict, versions: Dict, calibrated: bool, lang: str):
    """Odds, lineups, stats and model, each with its own freshness, and how many games were evaluated."""
    stats = sources['stats']
    stats_text = f"🔴 {t('v3.src.stats_missing', lang)}" if stats['level'] == 'missing' else \
        f"{'🟢' if stats['level'] == 'ok' else '🟠'} {t('v3.src.stats', lang, day=stats['through'])}"
    model_key = 'v3.src.model' if calibrated else 'v3.src.model_uncalibrated'
    model_text = f"{'🟢' if calibrated else '🔴'} {t(model_key, lang, version=versions.get('model_version'))}"
    parts = [_source(sources['odds'], 'v3.src.odds', 'v3.src.odds_missing', lang),
             _source(sources['lineups'], 'v3.src.lineups', 'v3.src.lineups_missing', lang), stats_text, model_text]
    st.caption(' · '.join(parts))
    if state['games']:
        st.caption(t('v3.coverage', lang, evaluated=state['evaluated'], games=state['games']))


def system_line(sources: Dict, calibrated: bool, schedule: Optional[Dict], lang: str):
    """Home's one-line system status (parts.system.status_line) with the way to Data & system."""
    from dashboard_v3.parts import system
    found = system.problems(sources, calibrated, schedule, lang)
    left, right = st.columns([4, 1], vertical_alignment='center')
    left.caption(system.status_line(found, schedule, lang))
    if 'system' in PAGES:
        right.page_link(PAGES['system'], label=t('v3.sys.open', lang), icon="🛠️")


def _waiting_lines(state: Dict, records: pd.DataFrame, lang: str) -> List[str]:
    games = records.drop_duplicates('event_id').set_index('event_id')
    out = []
    for event, reasons in state['waiting'].items():
        g = games.loc[event] if event in games.index else None
        name = f"{str(g['away']).upper()} @ {str(g['home']).upper()}" if g is not None else str(event)
        why = ', '.join(t(f'v3.wait.{r}', lang) for r in reasons)
        out.append('- ' + t('v3.wait.game', lang, game=name, why=why))
    return out


def state_panel(state: Dict, records: pd.DataFrame, lang: str, sources: Optional[Dict] = None):
    """The decision section when nothing qualifies: a completed screening, a partial one, or no evaluation.
    sources: snapshots.sources_status of the evaluation (words for what's missing, parts.system.missing_texts)."""
    from dashboard_v3.parts import system
    with st.container(border=True):
        if state['coverage'] == sel.NONE:
            missing = system.missing_texts(state.get('missing', []), sources, lang) \
                or [t('v3.state.none_games', lang)]
            st.markdown(t('v3.state.none', lang, missing=', '.join(missing)))
            st.caption(t('v3.state.fix', lang))
        elif state['coverage'] == sel.PARTIAL:
            st.markdown(t('v3.state.partial', lang, waiting=len(state['waiting'])))
            st.markdown('\n'.join(_waiting_lines(state, records, lang)))
        else:
            st.markdown(t('v3.state.no_bet', lang, lines=state['lines'], games=state['games']))


def waiting_note(state: Dict, records: pd.DataFrame, lang: str):
    """Under qualifying picks on a partial slate: which games are still waiting."""
    if state['coverage'] == sel.PARTIAL:
        st.caption(t('v3.state.partial_some', lang, waiting=len(state['waiting'])))
        st.caption('\n'.join(_waiting_lines(state, records, lang)))


def card(c: Dict, key: str):
    """One bet card (bet_card.card) in a bordered box."""
    with st.container(border=True):
        st.caption(c['head'])
        st.markdown(f"**{c['bet']}**")
        st.caption(c['game'])
        # two figures a row, row by row, so a phone (one column) reads them in order: chance, break-even, ...
        figures = c['figures']
        for start in range(0, len(figures), 2):
            for col, f in zip(st.columns(2), figures[start:start + 2]):
                with col:
                    st.metric(f['label'], f['value'], help=f.get('help'))
                    if f.get('note'):
                        st.caption(f['note'])
        for line in (c['push'], c['note']):
            if line:
                st.caption(line)
        lang = language()
        for side, word in (('for', 'v3.card.for'), ('against', 'v3.card.against')):
            items = c['reasons'][side]
            if items:
                st.markdown(f"**{t(word, lang)}**")
                st.markdown('\n'.join(f"- {r['text']}{impact(r, lang)} · :gray[{t('v3.tag.' + r['tag'], lang)}]"
                                      for r in items))
        if not c['reasons']['for'] and not c['reasons']['against']:
            st.caption(t('v3.card.no_reasons', lang))
        st.caption(c['status'])
        if c['moved']:
            st.markdown(f":orange[{c['moved']}]")
        if c.get('market_id') and 'detail' in PAGES:
            if st.button(t('v3.card.details', lang), key=f"open_{key}", icon="🔎"):
                open_detail(c['market_id'])


def open_detail(market_id: str):
    """Show this market on the Bet detail page."""
    st.session_state['v3_focus'] = market_id
    st.switch_page(PAGES['detail'])


def impact(reason: Dict, lang: str) -> str:
    """' (our chance +0.3 pp)' for a model driver; '' for anything else."""
    pp = reason.get('impact_pp')
    return '' if pp is None or pd.isna(pp) else ' ' + t('v3.card.impact', lang, pp=pp)


def cards(items: List[Dict], per_row: int = 2):
    """Cards two to a row on a wide screen; Streamlit stacks them on a phone."""
    for start in range(0, len(items), per_row):
        cols = st.columns(per_row)
        for col, (key, c) in zip(cols, items[start:start + per_row]):
            with col:
                card(c, key)


def describe_outcome(edge, lang: str) -> str:
    """'Handicap BOS -4.5 · 1.90' for one game outcome."""
    who = str(edge['team']).upper() if edge['market'] in ('ML', 'SPREAD') else value(edge['side'], lang)
    line = '' if pd.isna(edge['line']) else f" {edge['line']:+g}" if edge['market'] == 'SPREAD' \
        else f" {edge['line']:g}"
    return f"{t('market.' + edge['market'], lang)} {who}{line} · {edge['odds']:.2f}"
