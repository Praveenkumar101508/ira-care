"""Every call to the conversation model, counted (safety audit R3 and R46, D-162).

Two questions nobody could answer before this module: *is the model server down right now,
with nobody speaking to a watch?* (R3) and *what does a care organisation's month of
conversation cost to serve?* (R46). Both need the same thing: a record of each call.

How it is gathered. `metered(model, kind)` wraps any `Model` (care/conversation.py) so that
each `stream` and `complete_json` call becomes one `Call`: which model, what kind of call
(`talk`, `question`, `answer`, `judge`, `warm`), how it ended (`ok`, `failed`, `timeout`,
`empty`), how long it took, how long the first token took, and how many characters went in
and came out. **Never the words**: no prompt, no reply, and an error is its type name only.

Where it goes. Every call lands in this process's `Recorder` (the last few hundred, plus
when the model last answered and how many calls in a row have failed); the watchdog reads
that for the model-health rule. A caller that has a workspace connection also gathers the
calls made on a person's behalf with `collect()` and writes them to `care_model_usage`
(migration 135) with `store()`, so the record survives the process and the operator page
can add up a month per organisation.

The health rule. The model is **down** when at least `IRA_CARE_MODEL_DOWN_ALERT_CALLS`
calls in a row have failed (default 3) and the first of them was at least
`IRA_CARE_MODEL_DOWN_ALERT_MINUTES` ago (default 15) with no success since. One failure is
"failing", shown but not paged, because a single slow answer at a busy moment is not an
outage. The worker warms the model every few minutes (`warm_configured_model`), so the rule
sees an outage without anyone speaking. With `IRA_CARE_MODEL=off` the state is "off" and
nothing pages: templates are the chosen mode, not a failure.

What the tally is not. It is per process: the worker and the API each see their own calls,
and each runs the watchdog, so each pages for what it sees (the throttle is shared, in the
database). It restarts empty. It is not a replacement for the fallbacks (R3's templates,
keyword rules and fixed line), which stay exactly as they were.
"""
from __future__ import annotations

import asyncio
import contextvars
import datetime as dt
import logging
import os
import time
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator, Optional

logger = logging.getLogger("ira.care.model_usage")

KINDS = ("talk", "question", "answer", "judge", "warm")
OUTCOMES = ("ok", "failed", "timeout", "empty")
DEFAULT_DOWN_ALERT_MINUTES = 15
DEFAULT_DOWN_ALERT_CALLS = 3
#: How many calls this process remembers (the health rule needs only the recent ones).
REMEMBERED = 500


def _int_env(name: str, default: int, floor: int = 1) -> int:
    raw = (os.getenv(name) or "").strip()
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(value, floor) if value >= 1 else default


def down_alert_settings() -> tuple[int, int]:
    """(`IRA_CARE_MODEL_DOWN_ALERT_MINUTES`, `IRA_CARE_MODEL_DOWN_ALERT_CALLS`): the model is down
    when this many calls in a row have failed over at least this many minutes. Defaults 15 and 3;
    a missing, bad or zero value is the default, so there is no "off" (that is IRA_CARE_MODEL=off)."""
    return (_int_env("IRA_CARE_MODEL_DOWN_ALERT_MINUTES", DEFAULT_DOWN_ALERT_MINUTES),
            _int_env("IRA_CARE_MODEL_DOWN_ALERT_CALLS", DEFAULT_DOWN_ALERT_CALLS))


@dataclass(frozen=True)
class Call:
    """One call to the model: its shape, never its words."""
    at: dt.datetime
    model: str
    kind: str
    outcome: str
    latency_ms: int
    first_token_ms: Optional[int]
    chars_in: int
    chars_out: int
    error: str = ""

    @property
    def failed(self) -> bool:
        return self.outcome in ("failed", "timeout")


# ── This process's tally ──────────────────────────────────────────────────────

class Recorder:
    def __init__(self) -> None:
        self.calls: deque[Call] = deque(maxlen=REMEMBERED)
        self.last_ok_at: Optional[dt.datetime] = None
        self.last_failed_at: Optional[dt.datetime] = None
        self.consecutive_failures = 0
        self.failing_since: Optional[dt.datetime] = None

    def record(self, call: Call) -> None:
        self.calls.append(call)
        if call.failed:
            self.last_failed_at = call.at
            self.consecutive_failures += 1
            if self.failing_since is None:
                self.failing_since = call.at
        else:
            self.last_ok_at = call.at
            self.consecutive_failures = 0
            self.failing_since = None
        collected = _collector.get()
        if collected is not None:
            collected.append(call)

    def reset(self) -> None:
        self.__init__()


recorder = Recorder()

#: The list a caller is gathering calls into, when one is (see `collect`).
_collector: contextvars.ContextVar[Optional[list]] = contextvars.ContextVar("care_model_usage_collector", default=None)


@contextmanager
def collect() -> Iterator[list]:
    """Gather the calls made while the block runs (in this task and the tasks it starts), so the
    caller can `store()` them against the person they were made for."""
    calls: list[Call] = []
    token = _collector.set(calls)
    try:
        yield calls
    finally:
        _collector.reset(token)


# ── The wrapper ───────────────────────────────────────────────────────────────

class MeteredModel:
    """A `Model` that records each call it is asked to make. Everything else (name, warm,
    first-token budget) is the inner model's."""

    def __init__(self, inner, kind: str, rec: Optional[Recorder] = None) -> None:
        if kind not in KINDS:
            raise ValueError(f"unknown call kind {kind!r}")
        self.inner, self.kind, self.recorder = inner, kind, rec or recorder

    @property
    def name(self) -> str:
        return getattr(self.inner, "name", "?")

    def __getattr__(self, item):
        return getattr(self.inner, item)

    def _record(self, outcome: str, started: float, first: Optional[float], chars_in: int, chars_out: int,
                error: str = "") -> None:
        now = time.monotonic()
        self.recorder.record(Call(
            at=dt.datetime.now(dt.timezone.utc), model=self.name, kind=self.kind, outcome=outcome,
            latency_ms=int((now - started) * 1000), first_token_ms=None if first is None else int((first - started) * 1000),
            chars_in=chars_in, chars_out=chars_out, error=error[:80]))

    async def stream(self, messages, *, max_tokens, temperature):
        started, first, out = time.monotonic(), None, 0
        chars_in = _chars(messages)
        done = False
        try:
            async for piece in self.inner.stream(messages, max_tokens=max_tokens, temperature=temperature):
                if first is None:
                    first = time.monotonic()
                out += len(piece)
                yield piece
            done = True
            self._record("ok" if out else "empty", started, first, chars_in, out)
        except asyncio.CancelledError:
            # The caller's first-sentence or total budget ran out (stream_sentences cancels the read).
            done = True
            self._record("timeout", started, first, chars_in, out, "TimeoutError")
            raise
        except TimeoutError as exc:
            done = True
            self._record("timeout", started, first, chars_in, out, type(exc).__name__)
            raise
        except Exception as exc:  # noqa: BLE001 - recorded, then the caller's fallback decides
            done = True
            self._record("failed", started, first, chars_in, out, type(exc).__name__)
            raise
        finally:
            if not done:
                # The caller stopped reading (it had the sentences it wanted): a complete call.
                self._record("ok" if out else "empty", started, first, chars_in, out)

    async def complete_json(self, messages, *, max_tokens):
        started = time.monotonic()
        chars_in = _chars(messages)
        try:
            raw = await self.inner.complete_json(messages, max_tokens=max_tokens)
        except asyncio.CancelledError:
            self._record("timeout", started, None, chars_in, 0, "TimeoutError")
            raise
        except TimeoutError as exc:
            self._record("timeout", started, None, chars_in, 0, type(exc).__name__)
            raise
        except Exception as exc:  # noqa: BLE001
            self._record("failed", started, None, chars_in, 0, type(exc).__name__)
            raise
        out = len(raw or "")
        self._record("ok" if out else "empty", started, None, chars_in, out)
        return raw


def _chars(messages) -> int:
    try:
        return sum(len(str(m.get("content", ""))) for m in messages)
    except Exception:  # noqa: BLE001 - a count, never a reason to fail the call
        return 0


def unwrap(model):
    """The model under any metering."""
    while isinstance(model, MeteredModel):
        model = model.inner
    return model


def metered(model, kind: str):
    """`model` recorded as calls of `kind`; None stays None (templates only). A model already
    metered is re-wrapped with the new kind, never counted twice."""
    if model is None:
        return None
    return MeteredModel(unwrap(model), kind)


def record_warm(model, outcome: str, started: float, error: str = "") -> None:
    """The worker's warm-up is a call like any other: the one that sees an outage with nobody speaking."""
    now = time.monotonic()
    recorder.record(Call(at=dt.datetime.now(dt.timezone.utc), model=getattr(model, "name", "?"), kind="warm",
                         outcome=outcome, latency_ms=int((now - started) * 1000), first_token_ms=None,
                         chars_in=0, chars_out=0, error=error[:80]))


# ── Health ───────────────────────────────────────────────────────────────────

def assess_health(now: Optional[dt.datetime] = None, *, rec: Optional[Recorder] = None,
                  model_on: Optional[bool] = None) -> dict:
    """The model's state as this process has seen it: `off`, `no calls yet`, `answering`,
    `failing` (the last call failed) or `down` (the rule in the module docstring). `down` is
    the only state that pages."""
    rec = rec or recorder
    now = now or dt.datetime.now(dt.timezone.utc)
    minutes, calls = down_alert_settings()
    if model_on is None:
        from . import conversation
        model_on = conversation.configured_model() is not None
    report = {
        "state": "off", "down": False, "consecutive_failures": rec.consecutive_failures,
        "last_ok_at": rec.last_ok_at.isoformat() if rec.last_ok_at else None,
        "last_failed_at": rec.last_failed_at.isoformat() if rec.last_failed_at else None,
        "failing_since": rec.failing_since.isoformat() if rec.failing_since else None,
        "calls_remembered": len(rec.calls),
        "down_after_minutes": minutes, "down_after_calls": calls,
    }
    if not model_on:
        return report
    if not rec.calls:
        report["state"] = "no calls yet"
        return report
    if rec.consecutive_failures == 0:
        report["state"] = "answering"
        return report
    failing_for = (now - rec.failing_since).total_seconds() if rec.failing_since else 0
    if rec.consecutive_failures >= calls and failing_for >= minutes * 60:
        report["state"], report["down"] = "down", True
    else:
        report["state"] = "failing"
    return report


# ── The record in the database ───────────────────────────────────────────────

async def store(conn, calls: list, person_id=None) -> int:
    """Write the gathered calls to `care_model_usage` under the connection's workspace binding.
    A failure to record is logged, never raised: the conversation already happened."""
    if not calls:
        return 0
    try:
        await conn.executemany(
            """
            INSERT INTO care_model_usage (person_id, at, model, kind, outcome, latency_ms, first_token_ms,
                                          chars_in, chars_out, error)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
            """,
            [(person_id, c.at, c.model[:120] or "?", c.kind, c.outcome, min(c.latency_ms, 3600000),
              None if c.first_token_ms is None else min(c.first_token_ms, 3600000),
              min(c.chars_in, 10000000), min(c.chars_out, 10000000), c.error[:80]) for c in calls])
    except Exception as exc:  # noqa: BLE001
        logger.warning("care model usage: %d call(s) not recorded (%s)", len(calls), type(exc).__name__)
        return 0
    return len(calls)


async def month_summary(conn, now: Optional[dt.datetime] = None) -> dict:
    """This calendar month's use in the connection's workspace: calls, failures, seconds, characters,
    and how many people spoke. What a price per person has to cover (R46)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    since = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    row = await conn.fetchrow(
        """
        SELECT count(*) AS calls,
               count(*) FILTER (WHERE outcome IN ('failed', 'timeout')) AS failed,
               coalesce(sum(latency_ms), 0) AS ms,
               coalesce(sum(chars_in), 0) AS chars_in, coalesce(sum(chars_out), 0) AS chars_out,
               count(DISTINCT person_id) AS people
          FROM care_model_usage WHERE at >= $1 AND at <= $2
        """, since, now)
    return {"month": since.strftime("%Y-%m"), "calls": int(row["calls"]), "failed": int(row["failed"]),
            "seconds": round(int(row["ms"]) / 1000, 1), "chars_in": int(row["chars_in"]),
            "chars_out": int(row["chars_out"]), "people": int(row["people"])}
