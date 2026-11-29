"""The shared builders stay in step with the app: their columns are the ones the code defines, and the defaults
settle as one won line. Run with: python -m pytest tests"""
import pathlib

import pytest

from tests.factories import game_quote, games, lineup, logs, prop_quote, props
from tests.fakes import FakeClock, FakeResponse, FakeSession


def test_columns_are_the_apps_own():
    import daily_snapshot
    import fetch_loop
    assert list(lineup()) == daily_snapshot.LINEUP_COLUMNS
    assert list(prop_quote()) == fetch_loop.PROP_QUOTE_COLUMNS
    assert list(game_quote()) == fetch_loop.GAME_QUOTE_COLUMNS


def test_the_defaults_settle_as_one_won_line(monkeypatch):
    monkeypatch.syspath_prepend(str(pathlib.Path(__file__).parents[1] / 'dashboard'))
    from tracking import settle_props
    settled = settle_props(props(), logs(), games())
    row = settled.iloc[0]
    assert len(settled) == 1 and row['actual'] == 25 and row['result'] == 'win'
    assert row['profit'] == pytest.approx(0.9)


def test_the_fake_clock_and_session():
    clock = FakeClock()
    start = clock()
    clock.advance(minutes=90)
    assert (clock() - start).total_seconds() == 5400
    http = FakeSession(FakeResponse(body={'a': 1}))
    assert http.get('https://x', params={'q': 1}).json() == {'a': 1}
    assert http.calls == [('https://x', {'q': 1}, {})]
    with pytest.raises(AssertionError, match='unexpected request'):
        http.get('https://y')
