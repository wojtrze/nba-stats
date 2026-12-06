"""dashboard v3's pages render against the sample data/ folder (tests.sample_data), in English and Polish, with no
network. Run with: python -m pytest dashboard_v3 -m ui"""
import os
import pathlib

import pytest
import requests
from streamlit.testing.v1 import AppTest

pytestmark = [pytest.mark.ui, pytest.mark.slow]

V3 = pathlib.Path(__file__).parent
TIMEOUT = 180


@pytest.fixture(scope='module')
def in_sample(tmp_path_factory):
    from tests.sample_data import build
    folder = build(str(tmp_path_factory.mktemp('sample_v3')))
    patch = pytest.MonkeyPatch()

    def no_network(*args, **kwargs):
        raise AssertionError(f"a page made an HTTP request: {args[1:3]}")
    patch.setattr(requests.Session, 'request', no_network)
    patch.chdir(folder)
    patch.setattr(os, 'chdir', lambda path: None)
    yield folder
    patch.undo()


def _problems(at: AppTest):
    return [e.value for e in at.exception] + [f"st.error: {e.value}" for e in at.error]


@pytest.mark.parametrize('lang', ['en', 'pl'])
def test_home_renders(in_sample, lang):
    at = AppTest.from_file(str(V3 / 'app.py'), default_timeout=TIMEOUT)
    at.session_state['_language'] = lang
    at.run()
    assert not _problems(at), _problems(at)
    titles = [h.value for h in at.title]
    assert titles == (['Tonight'] if lang == 'en' else ['Dziś'])
    assert any(s.value.startswith(('Qualifies', 'Kwalifikuje')) for s in at.subheader)


def test_home_saves_its_evaluations_and_analysis_mode_saves_nothing(in_sample):
    from nba_core import snapshots
    at = AppTest.from_file(str(V3 / 'app.py'), default_timeout=TIMEOUT)
    at.run()
    assert not _problems(at), _problems(at)
    saved = snapshots.load(snapshots.EVALUATIONS)
    assert len(saved) > 0
    at.sidebar.toggle[0].set_value(True).run()
    assert not _problems(at), _problems(at)
    assert any('Analysis mode' in w.value for w in at.warning)
    assert len(snapshots.load(snapshots.EVALUATIONS)) == len(saved)


@pytest.mark.parametrize('lang', ['en', 'pl'])
def test_detail_renders(in_sample, lang):
    at = AppTest.from_file(str(V3 / 'app.py'), default_timeout=TIMEOUT)
    at.session_state['_language'] = lang
    at.run()
    at.switch_page('views/detail.py').run()
    assert not _problems(at), _problems(at)
    assert [h.value for h in at.title] == (['Bet detail'] if lang == 'en' else ['Szczegóły zakładu'])


@pytest.mark.parametrize('lang', ['en', 'pl'])
def test_review_renders(in_sample, lang):
    at = AppTest.from_file(str(V3 / 'app.py'), default_timeout=TIMEOUT)
    at.session_state['_language'] = lang
    at.run()
    at.switch_page('views/review.py').run()
    assert not _problems(at), _problems(at)
    assert [h.value for h in at.title] == (['Review'] if lang == 'en' else ['Przegląd'])


@pytest.mark.parametrize('lang', ['en', 'pl'])
def test_system_renders(in_sample, lang):
    at = AppTest.from_file(str(V3 / 'app.py'), default_timeout=TIMEOUT)
    at.session_state['_language'] = lang
    at.run()
    at.switch_page('views/system.py').run()
    assert not _problems(at), _problems(at)
    assert [h.value for h in at.title] == (['Data & system'] if lang == 'en' else ['Dane i system'])


LAB = ['props.py', 'slate.py', 'games.py', 'research.py', 'player_history.py', 'team_history.py', 'lineup_lab.py',
       'results.py', 'backtest.py', 'help.py']
_lab_apps = {}


@pytest.mark.parametrize('lang', ['en', 'pl'])
@pytest.mark.parametrize('view', LAB)
def test_lab_page_renders(in_sample, view, lang):
    """Every Lab page (ported from v2) renders inside v3's app, one session per language moved page to page."""
    if lang not in _lab_apps:
        at = AppTest.from_file(str(V3 / 'app.py'), default_timeout=TIMEOUT)
        at.session_state['_language'] = lang
        _lab_apps[lang] = at.run()
    at = _lab_apps[lang].switch_page(f'views/{view}').run()
    assert not _problems(at), (view, _problems(at))
