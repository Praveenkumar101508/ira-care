"""Metering of model calls: how much the conversation model, the emergency judge and the
answer classifier are used, per care team and per person, never what was said (R46, D-163).

Every call goes through `Metered`, a thin wrapper around any `conversation.Model` (the
Ollama chain, the fake model in tests, the judge's own model). It records one `Call` per
`stream` or `complete_json`, whether the call succeeded, failed or was cut short by the
caller, with:

    purpose        checkin | answer | talk | judge | classifier
    model          the model's name
    prompt_chars   characters sent (the size of the messages, not the messages)
    reply_chars    characters received before the call ended
    duration_ms    how long the call took
    ok             True when the model answered without raising

The words are never kept here. A `Call` holds numbers and two short labels; the table
`care_model_usage` (migration 135) has no text column wider than a model name.

Calls are collected on a `Meter` installed with `metering(person_id)` for the span of one
turn (a check-in composed, an answer read, a Talk exchange) and written in one go by
`flush(conn, meter)` by the code that holds the database connection, under row-level
security, so no model call ever opens a connection of its own. A call made with no meter
installed is counted in `METRICS` and logged at debug level, so nothing is lost silently
and nothing breaks. Metering never changes what the model says or how long a turn waits:
a failure to write a row is logged and swallowed.

Totals: `workspace_month` adds the current calendar month up for one care team (the
operator's health page); `person_month` counts a person's calls (their status page).
"""
from __future__ import annotations

import contextlib
import contextvars
import datetime as dt
import logging
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterator, Optional, Sequence

logger = logging.getLogger("ira.care.usage")

PURPOSES = ("checkin", "answer", "talk", "judge", "classifier")

#: In-process counts, `"<purpose>:ok"` and `"<purpose>:failed"`, kept whether or not a meter
#: is installed (a health check or a test can read them without a database).
METRICS: Counter = Counter()


@dataclass(frozen=True)
class Call:
    """One model call, as sizes and times. No words."""
    purpose: str
    model: str
    prompt_chars: int
    reply_chars: int
    duration_ms: int
    ok: bool
    recorded_at: dt.datetime


@dataclass
class Meter:
    person_id: Optional[uuid.UUID] = None
    calls: list[Call] = field(default_factory=list)

    def note(self, call: Call) -> None:
        self.calls.append(call)


_current: contextvars.ContextVar[Optional[Meter]] = contextvars.ContextVar("care_model_usage_meter", default=None)


def current() -> Optional[Meter]:
    """The meter installed for this turn, or None."""
    return _current.get()


@contextlib.contextmanager
def metering(person_id: Optional[uuid.UUID] = None) -> Iterator[Meter]:
    """Install a meter for the span of one turn. Tasks created inside the span (the judge, the
    sentence stream) inherit it, because asyncio copies the context into a new task."""
    meter = Meter(person_id=person_id)
    token = _current.set(meter)
    try:
        yield meter
    finally:
        _current.reset(token)


def prompt_size(messages: Sequence[dict]) -> int:
    return sum(len(str((m or {}).get("content") or "")) for m in messages)


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def note(purpose: str, model: str, *, prompt_chars: int, reply_chars: int, duration_ms: int, ok: bool) -> Call:
    """Record one call on the current meter (or count it alone when there is none)."""
    if purpose not in PURPOSES:
        raise ValueError(f"unknown usage purpose {purpose!r}")
    call = Call(purpose, (model or "")[:80], max(0, int(prompt_chars)), max(0, int(reply_chars)),
                max(0, int(duration_ms)), bool(ok), _now())
    METRICS[f"{purpose}:{'ok' if ok else 'failed'}"] += 1
    meter = _current.get()
    if meter is not None:
        meter.note(call)
    else:
        logger.debug("care usage: unmetered %s call to %s (%d ms, ok=%s)", purpose, call.model, call.duration_ms, ok)
    return call


class Metered:
    """A `conversation.Model` that records every call it makes. Everything else (`name`,
    `first_sentence_budget`, `warm`, `loaded`) is the wrapped model's own."""

    def __init__(self, model: Any, purpose: str) -> None:
        if purpose not in PURPOSES:
            raise ValueError(f"unknown usage purpose {purpose!r}")
        self.model = model
        self.purpose = purpose

    @property
    def name(self) -> str:
        return getattr(self.model, "name", type(self.model).__name__)

    def __getattr__(self, item: str):
        return getattr(self.model, item)

    async def stream(self, messages, *, max_tokens, temperature):
        started = time.monotonic()
        chars = 0
        ok = False
        failed = False
        try:
            async for token in self.model.stream(messages, max_tokens=max_tokens, temperature=temperature):
                chars += len(token)
                yield token
            ok = True
        except GeneratorExit:
            # Closed early by the caller (a reply cut at three sentences, a question at two): the
            # model answered; what it had said so far is the reply.
            ok = chars > 0
            raise
        except BaseException:
            failed = True
            raise
        finally:
            note(self.purpose, self.name, prompt_chars=prompt_size(messages), reply_chars=chars,
                 duration_ms=int((time.monotonic() - started) * 1000), ok=ok and not failed)

    async def complete_json(self, messages, *, max_tokens):
        started = time.monotonic()
        raw = ""
        ok = False
        try:
            raw = await self.model.complete_json(messages, max_tokens=max_tokens)
            ok = True
            return raw
        finally:
            note(self.purpose, self.name, prompt_chars=prompt_size(messages), reply_chars=len(raw or ""),
                 duration_ms=int((time.monotonic() - started) * 1000), ok=ok)


def metered(model: Any, purpose: str) -> Any:
    """`model` wrapped for `purpose`; None stays None. A model already wrapped for another
    purpose (the judge handed the reply's model) is re-wrapped for this one, never twice."""
    if model is None:
        return None
    if isinstance(model, Metered):
        return model if model.purpose == purpose else Metered(model.model, purpose)
    return Metered(model, purpose)


def classifier_call(fn, text: str):
    """Run one answer-classifier call and meter it as `classifier` (the classifier is not a
    `Model`: it reads a text and returns a reading). The exception, if any, is re-raised."""
    started = time.monotonic()
    ok = False
    try:
        out = fn(text)
        ok = True
        return out
    finally:
        note("classifier", "answer-classifier", prompt_chars=len(text or ""), reply_chars=0,
             duration_ms=int((time.monotonic() - started) * 1000), ok=ok)


# ── Writing and reading the table ───────────────────────────────────────────

async def flush(conn, meter: Optional[Meter]) -> int:
    """Write the meter's calls to `care_model_usage` on this (workspace-bound) connection and
    empty it. Returns the rows written. A failure is logged and swallowed: metering never
    costs a turn."""
    if meter is None or not meter.calls:
        return 0
    rows = [(meter.person_id, c.recorded_at, c.purpose, c.model, c.prompt_chars, c.reply_chars, c.duration_ms, c.ok)
            for c in meter.calls]
    try:
        await conn.executemany(
            "INSERT INTO care_model_usage (person_id, recorded_at, purpose, model, prompt_chars, reply_chars, duration_ms, ok) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8)", rows)
    except Exception as exc:  # noqa: BLE001 - the turn has already happened; the count is what is lost
        logger.warning("care usage: %d call(s) not recorded (%s)", len(rows), type(exc).__name__)
        meter.calls.clear()
        return 0
    n = len(rows)
    meter.calls.clear()
    return n


def month_bounds(now: dt.datetime) -> tuple[dt.datetime, dt.datetime, str]:
    """The UTC calendar month `now` is in: start, end (exclusive) and its label ("2026-12")."""
    now = now.astimezone(dt.timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = (start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1))
    return start, end, start.strftime("%Y-%m")


def empty_totals() -> dict:
    return {"calls": 0, "failed": 0, "prompt_chars": 0, "reply_chars": 0, "seconds": 0.0,
            "by_purpose": {p: 0 for p in PURPOSES}}


async def workspace_month(conn, now: Optional[dt.datetime] = None) -> dict:
    """This month's totals for the care team the connection is bound to."""
    start, end, label = month_bounds(now or _now())
    rows = await conn.fetch(
        "SELECT purpose, count(*) AS calls, count(*) FILTER (WHERE NOT ok) AS failed, "
        "coalesce(sum(prompt_chars), 0) AS prompt_chars, coalesce(sum(reply_chars), 0) AS reply_chars, "
        "coalesce(sum(duration_ms), 0) AS duration_ms "
        "FROM care_model_usage WHERE recorded_at >= $1 AND recorded_at < $2 GROUP BY purpose", start, end)
    out = empty_totals()
    out["month"] = label
    for r in rows:
        out["calls"] += int(r["calls"])
        out["failed"] += int(r["failed"])
        out["prompt_chars"] += int(r["prompt_chars"])
        out["reply_chars"] += int(r["reply_chars"])
        out["seconds"] += int(r["duration_ms"]) / 1000.0
        out["by_purpose"][r["purpose"]] = int(r["calls"])
    out["seconds"] = round(out["seconds"], 1)
    return out


async def person_month(conn, person_id: uuid.UUID, now: Optional[dt.datetime] = None) -> dict:
    """How many model calls were made for this person this month, and how many failed."""
    start, end, label = month_bounds(now or _now())
    row = await conn.fetchrow(
        "SELECT count(*) AS calls, count(*) FILTER (WHERE NOT ok) AS failed FROM care_model_usage "
        "WHERE person_id = $1 AND recorded_at >= $2 AND recorded_at < $3", person_id, start, end)
    return {"month": label, "calls": int(row["calls"] if row else 0), "failed": int(row["failed"] if row else 0)}


def add_totals(into: dict, team: dict) -> dict:
    for k in ("calls", "failed", "prompt_chars", "reply_chars"):
        into[k] += team[k]
    into["seconds"] = round(into["seconds"] + team["seconds"], 1)
    for p in PURPOSES:
        into["by_purpose"][p] += team["by_purpose"].get(p, 0)
    return into
