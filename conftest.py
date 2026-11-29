"""Fixtures for every test folder (pytest.ini lists them). The repository root is on the import path, so tests import
the app's root modules and the shared helpers in tests/ (factories, fakes)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tests.fakes import FakeClock, FakeSession  # noqa: E402


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """An empty data/ folder of the current season in a temporary directory, made the working directory: every
    relative 'data/…' path of the app (espn_scraper.storage, daily_snapshot, fetch_loop) lands there."""
    monkeypatch.chdir(tmp_path)
    os.makedirs(os.path.join('data', '2026'))
    yield tmp_path


@pytest.fixture
def fake_clock():
    """tests.fakes.FakeClock at Oct 22 2026 18:00 UTC."""
    return FakeClock()


@pytest.fixture
def fake_http():
    """tests.fakes.FakeSession with nothing queued: queue(FakeResponse(...)) the answers a test expects."""
    return FakeSession()
