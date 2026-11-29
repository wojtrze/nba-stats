"""Stand-ins for the outside world in tests: a wall clock that moves only when told, and an HTTP session that
answers from a list (no network). The root conftest.py turns them into fixtures (fake_clock, fake_http)."""
from datetime import datetime, timedelta, timezone
from typing import Any, List

import requests


class FakeClock:
    """A UTC wall clock: call it for now; advance(minutes=…) or jump_to(datetime) moves it. Pass it as `now=`
    (fetch_loop.loop, fetch_worker.check)."""
    def __init__(self, start: datetime = datetime(2026, 10, 22, 18, 0, tzinfo=timezone.utc)):
        self.t = start

    def __call__(self) -> datetime:
        return self.t

    def advance(self, **delta) -> datetime:
        self.t += timedelta(**delta)
        return self.t

    def jump_to(self, at: datetime) -> datetime:
        self.t = at
        return self.t


class FakeResponse:
    def __init__(self, status: int = 200, body: Any = None, headers: dict = None, text: str = ''):
        self.status_code, self.body, self.headers, self.text = status, body if body is not None else {}, \
            headers or {}, text

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class FakeSession:
    """A requests.Session that answers in order (an Exception in the list is raised) and records every call
    as (url, params, headers)."""
    def __init__(self, *answers):
        self.answers: List = list(answers)
        self.calls: List = []

    def queue(self, *answers):
        self.answers.extend(answers)

    def get(self, url, params=None, headers=None, timeout=None, **_):
        self.calls.append((url, params, headers or {}))
        if not self.answers:
            raise AssertionError(f"unexpected request: {url}")
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
