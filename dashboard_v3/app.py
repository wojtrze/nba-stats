"""NBA props dashboard, version 3: decision-first. Run from the repository root, next to v2 if you like:

    streamlit run dashboard_v3/app.py --server.port 8503

The one path set-up: the repository root goes on sys.path so `nba_core` and `dashboard_v3` import as packages;
nba_core itself makes dashboard/'s flat modules importable. The data paths are relative to the repository root.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

import nba_core  # noqa: E402,F401  (dashboard/ on the path)
import streamlit as st  # noqa: E402

from nba_core import fetch_worker  # noqa: E402
from i18n import t  # noqa: E402
from dashboard_v3.parts import ui  # noqa: E402

st.set_page_config(page_title="NBA props v3", page_icon="🏀", layout="wide")
lang = ui.language()
fetch_worker.follow_settings()   # the scheduled fetches run while a dashboard does (switched on in v2's Data center)

HERE = os.path.dirname(os.path.abspath(__file__))


def page(file: str, key: str, icon: str, default: bool = False):
    ui.PAGES[key] = st.Page(os.path.join(HERE, 'views', file), title=t(f'v3.nav.{key}', lang), icon=icon,
                            url_path=None if default else key, default=default)
    return ui.PAGES[key]


navigation = st.navigation({
    t('v3.nav.daily', lang): [page('home.py', 'home', "🏀", default=True), page('detail.py', 'detail', "🔎"),
                               page('review.py', 'review', "📊")],
    t('v3.nav.setup', lang): [page('system.py', 'system', "🛠️")],
})
with st.sidebar:
    ui.language_picker()
    ui.analysis_switch()
navigation.run()
