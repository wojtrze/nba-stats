"""dashboard v3 Lab (from v2's core.ui): the building blocks every Lab page is made of, so the pages look and read the same way:
header (title, purpose, scope) -> filters -> KPIs -> one main table -> details of the selected row."""
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Sequence

import pandas as pd
import streamlit as st

from nba_core import freshness
from dashboard_v3.lab.state import language, scope, scope_label, scope_picker
from glossary import column_config, source_legend, tinted
from i18n import t

# the app's pages by key: v3's own registry (dashboard_v3.parts.ui.PAGES, filled by app.py), where 'data' is
# Data & system and 'overview' is Tonight, so the Lab's links land on v3 pages
from dashboard_v3.parts.ui import PAGES  # noqa: E402



def page_header(title: str, purpose: str, with_scope: bool = False, lab_words: bool = False):
    """Title and one line on what the page answers; with_scope adds the Scope popover (seasons, game types);
    lab_words a line on how the page's decisions and stars relate to Tonight's Qualifies (v3.lab.words)."""
    left, right = st.columns([5, 2], vertical_alignment='bottom')
    left.title(title)
    left.caption(purpose)
    if lab_words:
        left.caption(t('v3.lab.words', language()))
    from dashboard_v3.lab.state import cost_profile
    from nba_core.pricing_contract import DECISION_PROFILE
    if cost_profile() != DECISION_PROFILE:
        st.warning(t('v3.analysis.banner', language()), icon="🧪")
    if with_scope:
        with right.popover(t('scope.button', language(), label=scope_label()), width='stretch',
                           help=t('scope.help', language())):
            scope_picker()
    return scope()


def sidebar_status():
    """v2 drew a freshness strip in the sidebar; v3 shows freshness on Tonight and Data & system, so nothing here."""


def no_offers(status: Dict):
    """In place of tonight's betting content when the last Superbet fetch has nothing left to bet: what was
    fetched, a link to fetch again (Data center) and one to that night's results."""
    from components import night_stored
    from schedule import no_offers_text
    lang = language()
    with st.container(border=True):
        st.markdown(no_offers_text(status, night_stored(status), lang))
        c = st.columns(2)
        if 'data' in PAGES:
            c[0].page_link(PAGES['data'], label=t('v3.lab.fetch_new', lang), icon="🔄")
        if status['state'] == 'all_started' and c[1].button(t('ui.last_night', lang),
                                                             icon="📈", key='no_offers_results'):
            st.session_state['results_night'] = status['nights']
            st.switch_page(PAGES['results'])


def stop():
    """st.stop() for pages: draws the freshness strip first, which app.py would otherwise draw after the page."""
    sidebar_status()
    st.stop()


def go_to_data(message: str):
    """An empty state that says what to do, with a button to the Data center."""
    with st.container(border=True):
        st.markdown(message)
        if 'data' in PAGES:
            st.page_link(PAGES['data'], label=t('v3.lab.open_data', language()), icon="🔄")


def kpis(items: Sequence[Dict]):
    """One row of bordered metrics: dicts with label, value and optional help / delta / delta_color. A delta
    with delta_color 'off' is a note ("of 2170"), not a change, so it gets no arrow."""
    cols = st.columns(len(items))
    for col, item in zip(cols, items):
        colour = item.get('delta_color', 'normal')
        col.metric(item['label'], item['value'], item.get('delta'), delta_color=colour,
                   delta_arrow='off' if colour == 'off' else 'auto', help=item.get('help'), border=True)


def table(df: pd.DataFrame, columns: List[str], formats: Optional[Dict[str, str]] = None,
          tips: Optional[Dict[str, str]] = None, sources: Optional[Dict[str, Optional[str]]] = None,
          key: Optional[str] = None, select: bool = False, height='auto', legend: Iterable[str] = (),
          context: Optional[str] = None):
    """A dataframe with the old dashboard's source marks (icon + tint) and tooltips, headers and tooltips in the
    chosen language (i18n.TERMS, with `context`). select: single-row selection; returns the selected row's
    position in df, or None."""
    formats = {c: f for c, f in (formats or {}).items() if c in columns}
    if legend:
        st.caption(source_legend(list(legend)))
    kwargs = dict(on_select='rerun', selection_mode='single-row', key=key) if select else {}
    event = st.dataframe(tinted(df[columns], formats, sources), hide_index=True, width='stretch', height=height,
                         column_config=column_config(columns, formats, tips=tips, sources=sources, lang=language(),
                                                     context=context), **kwargs)
    if select and event.selection.rows:
        return event.selection.rows[0]
    return None


def verdict_text(word: str, colour: str) -> str:
    return f":{colour}-badge[{word}]"


def pl_time(start_time) -> str:
    """'Wed 01:00': a tip-off time in Polish time; '⏰ in 35 min (01:00)' within the hour before it."""
    from schedule import tip_label
    return tip_label(start_time, datetime.now(timezone.utc))


def now_pl() -> datetime:
    return datetime.now(freshness.PL)
