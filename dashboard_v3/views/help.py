"""How to read this: v3's own steps and Tonight's words (i18n 'v3.help.*'), what the numbers mean (the 'help.*'
sections shared with v2), the Lab's decisions and stars introduced as the previous version's words, and every
column's explanation from i18n.TERMS, the same text as the tooltips."""
import streamlit as st

import i18n
from dashboard_v3.lab.columns import PROPS_MAIN, PROPS_MORE
from dashboard_v3.lab.state import language
from dashboard_v3.lab.ui import page_header
from i18n import t

lang = language()
page_header(t('help.title', lang), t('v3.help.purpose', lang))

with st.container(border=True):
    st.markdown(f"#### {t('v3.help.steps.title', lang)}")
    st.markdown(t('v3.help.steps.body', lang))

st.markdown(f"#### {t('v3.help.tonight.title', lang)}")
st.markdown(t('v3.help.tonight.body', lang))

# the numbers (1–4), shared with v2
for section in ('odds', 'margin', 'chance', 'edge', 'allpass'):
    st.markdown(f"#### {t(f'help.{section}.title', lang)}")
    st.markdown(t(f'help.{section}.body', lang))

# the Lab's words (5–9): v2's decisions and stars
st.markdown(f"### {t('v3.help.lab.title', lang)}")
st.markdown(t('v3.help.lab.body', lang))
for section in ('signals', 'stars', 'flags', 'verdict', 'player'):
    st.markdown(f"#### {t(f'help.{section}.title', lang)}")
    st.markdown(t(f'help.{section}.body', lang))

st.markdown(f"#### {t('help.glossary.title', lang)}")
st.caption(t('help.glossary.caption', lang))
for column in PROPS_MAIN + [c for c in PROPS_MORE if c not in PROPS_MAIN]:
    if i18n.term(column):
        with st.expander(i18n.label(column, lang)):
            st.markdown(i18n.tooltip(column, lang))
