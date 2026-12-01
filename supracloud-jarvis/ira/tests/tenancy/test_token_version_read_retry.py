"""The token-version read is tried once more on a transient failure, and still fails closed (round 13).

A single read that failed under load answered 503 to a request that a second read would have served (CI runs).
Two failures are still a 503; an account with no row is still refused at once, never retried into something else.
No database: the account-bound connection is replaced by a fake."""
from __future__ import annotations

import asyncio
import uuid
from contextlib import asynccontextmanager

import pytest

from core.identity import token_versions as tv

UID = uuid.UUID("11111111-2222-3333-4444-555555555555")


class FakeConn:
    def __init__(self, outcomes):
        self.outcomes = outcomes

    async def fetchrow(self, sql, user_id, timeout):
        out = self.outcomes.pop(0)
        if isinstance(out, BaseException):
            raise out
        return out


def bound(outcomes, calls):
    @asynccontextmanager
    async def _bound(user_id):
        calls.append(user_id)
        yield FakeConn(outcomes)
    return _bound


def test_a_transient_failure_is_read_again(monkeypatch):
    calls = []
    monkeypatch.setattr(tv, "RETRY_PAUSE_S", 0)
    monkeypatch.setattr(tv, "_account_bound", bound([asyncio.TimeoutError(), {"version": 4, "bound": str(UID)}], calls))
    assert asyncio.run(tv.current(UID)) == 4 and len(calls) == 2


def test_two_failures_still_fail_closed(monkeypatch):
    calls = []
    monkeypatch.setattr(tv, "RETRY_PAUSE_S", 0)
    monkeypatch.setattr(tv, "_account_bound", bound([asyncio.TimeoutError(), ConnectionError("gone")], calls))
    with pytest.raises(tv.TokenVersionUnavailable, match="ConnectionError, 2 attempts"):
        asyncio.run(tv.current(UID))
    assert len(calls) == tv.READ_ATTEMPTS == 2


def test_an_account_without_a_row_is_refused_at_once(monkeypatch):
    calls = []
    monkeypatch.setattr(tv, "_account_bound", bound([None], calls))
    with pytest.raises(tv.UnknownAccount):
        asyncio.run(tv.current(UID))
    assert len(calls) == 1
