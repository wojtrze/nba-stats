"""Every v2 page renders, in English and Polish, against a small complete data/ folder (tests.sample_data, written
by the app's own code): Streamlit's AppTest runs the page script as the dashboard would, and the test fails on any
exception the page raises or shows. No network: every HTTP request fails the test, and the sample folder has the
fetch worker switched off. Run with: python -m pytest dashboard_v2 -m ui"""
import os
import pathlib

import pytest
import requests
from streamlit.testing.v1 import AppTest

pytestmark = [pytest.mark.ui, pytest.mark.slow]

V2 = pathlib.Path(__file__).parent
ROOT = V2.parent
VIEWS = sorted(p.name for p in (V2 / 'views').glob('*.py'))
TIMEOUT = 120                                            # seconds per page run (the first prices the props)


@pytest.fixture(scope='session')
def sample_folder(tmp_path_factory):
    from tests.sample_data import build
    return build(str(tmp_path_factory.mktemp('sample')))


@pytest.fixture(scope='module')
def in_sample(sample_folder):
    """The working directory is the sample folder and no request reaches the network, for the module's tests."""
    patch = pytest.MonkeyPatch()
    def no_network(*args, **kwargs):
        raise AssertionError(f"a page made an HTTP request: {args[1:3]}")
    patch.setattr(requests.Session, 'request', no_network)
    patch.chdir(sample_folder)
    # app.py moves to the repository root (its data/); here it must stay in the sample folder
    patch.setattr(os, 'chdir', lambda path: None)
    yield sample_folder
    patch.undo()


_apps = {}


def _run(view: str, lang: str) -> AppTest:
    """The dashboard (app.py: its navigation, sidebar and PAGES) on the page `view`; one session per language,
    moved from page to page as a user would (each switch reruns the app on the new page)."""
    if lang not in _apps:
        at = AppTest.from_file(str(V2 / 'app.py'), default_timeout=TIMEOUT)
        at.session_state['_language'] = lang
        _apps[lang] = at.run()
    return _apps[lang].switch_page(f'views/{view}').run()


def _problems(at: AppTest):
    """The exceptions a run raised or the page showed (st.exception), and errors it showed (st.error)."""
    return [e.value for e in at.exception] + [f"st.error: {e.value}" for e in at.error]


@pytest.mark.parametrize('lang', ['en', 'pl'])
@pytest.mark.parametrize('view', VIEWS)
def test_the_page_renders(in_sample, view, lang):
    at = _run(view, lang)
    assert not _problems(at), _problems(at)
    assert len(at.main.children) > 0                                    # it drew something


def test_overview_shows_tonight_and_last_nights_settled_lines(in_sample):
    """The sample's numbers reach the page: tonight's game and its 4 lines, last night's 4 lines settled, and
    the closing line (the sample saved a T-5 read) behind 'we beat the line'."""
    at = _run('overview.py', 'en')
    assert not _problems(at)
    metrics = {m.label: m.value for m in at.metric}
    assert metrics['Games'] == '1' and metrics['Player lines'] == '4' and metrics['Lines settled'] == '4'
    assert metrics['We beat the line'].endswith('%')
    assert [h.value for h in at.subheader][:2] == ['Tonight', f"Last night: {_last_night():%a %b %d}"]


def _last_night():
    from datetime import datetime, timedelta, timezone
    return datetime.now(timezone.utc).date() - timedelta(days=1)


@pytest.mark.parametrize('lang', ['en', 'pl'])
def test_an_open_line_renders_with_its_pattern_section(in_sample, lang):
    """A line opened (as the Overview's links open one) draws its detail, the pattern cards' section included,
    without an error."""
    import glob
    import pandas as pd
    newest = sorted(glob.glob(os.path.join(in_sample, 'data', '*', 'superbet_props', '*.parquet')))[-1]
    first = pd.read_parquet(newest).iloc[0]
    _run('props.py', lang)
    at = _apps[lang]
    at.session_state['props_focus'] = (first['event_id'], first['name_ESPN'], first['bet_type'])
    at.run()
    assert not _problems(at), _problems(at)
    assert len(at.tabs) >= 5                                            # the detail opened: its tabs drawn
