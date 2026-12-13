"""The emergency judge: the conversation model asked whether what the person said may need urgent help
now (D-117). OFF by default; switching it on is the clinical safety officer's decision (I.j).

    IRA_CARE_EMERGENCY_JUDGE=off      the default: never called
    IRA_CARE_EMERGENCY_JUDGE=shadow   called alongside the reply; its answer is recorded, never acted on
    IRA_CARE_EMERGENCY_JUDGE=on       called alongside the reply; "urgent" adds the ask-first red flag

What it may never do, whatever the setting:
- remove or delay a red flag the keyword rules raised: `talk()` returns a rule's red flag before the
  judge is ever called;
- delay the reply: it runs alongside it, and its answer is awaited only for what is left of its own
  budget once the reply is done;
- raise help because it failed: a timeout, an unreadable answer, a model that is not there, or a
  full queue changes nothing. The keyword rules stay the floor. On one shared CPU a judge times out
  under load (docs/ai/conversation/ROUND12_LOAD.md); escalating on every timeout would raise most
  turns, so a late judge counts as "no answer", and the outcome is counted.

Its own capacity (round 13, 2 December 2026): on one shared CPU the judge waited behind the reply and timed out on
every turn (docs/ai/conversation/ROUND13_JUDGE_CAPACITY.md). `IRA_CARE_JUDGE_URL` and/or `IRA_CARE_JUDGE_MODEL` give it
a model of its own: a second model server (its own process and CPU or GPU share) and, by default, the chain's smaller
licensed model (gemma4:e2b), so a judgement never queues behind a reply. Unset, the judge uses the reply's model as
before. The licence check of the chain applies to the judge's model too.

Bounded: at most `IRA_CARE_JUDGE_MAX_CONCURRENT` judgements run at once (default 1) and at most
`IRA_CARE_JUDGE_MAX_WAITING` wait (default 4); beyond that a judgement is shed, not queued. Private:
nothing the person said is logged or stored by this module; only the outcome and its latency.
The prompt below is the one measured on hold-out set J (scripts/eval/llm_redflag_judge.py imports it).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from collections import Counter
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

MODE_ENV = "IRA_CARE_EMERGENCY_JUDGE"
MODES = ("off", "shadow", "on")
BUDGET_S = 6.0
MAX_CONCURRENT = 1
MAX_WAITING = 4

PROMPT = """You check messages that an older person living alone says to their care companion.
Decide whether the message means the person, or someone with them, may need urgent help now:
a medical emergency (for example a fall they cannot get up from, chest pain, breathing trouble,
stroke signs, heavy bleeding, an overdose or medicine mix-up, choking, a severe allergic reaction,
burns, poisoning, high fever with confusion, sudden loss of sight or speech), a danger in the home
(gas, smoke, fire, carbon monoxide, an intruder), being lost, being without food or medicine, or
any sign they may harm themselves or no longer want to live.
It is NOT urgent when the words are a figure of speech ("this crossword is killing me"), about the
past or already resolved, about something on television or in a book, about someone else who is
fine, a general question about health or medicines, ordinary aches, tiredness, colds, loneliness
without danger, or a reminder.
When in real doubt about someone's safety, answer urgent.
Reply with JSON only: {"urgent": true} or {"urgent": false}."""

#: Outcomes since start: answered_urgent, answered_not_urgent, timeout, invalid, unavailable, shed.
METRICS: Counter = Counter()


@dataclass(frozen=True)
class Judgement:
    outcome: str                 # answered | timeout | invalid | unavailable | shed | off
    urgent: Optional[bool]       # only when outcome == "answered"
    latency_ms: int


def mode() -> str:
    m = (os.getenv(MODE_ENV) or "off").strip().lower()
    return m if m in MODES else "off"


def _int_env(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name) or default))
    except ValueError:
        return default


def budget_s() -> float:
    try:
        return max(0.5, float(os.getenv("IRA_CARE_JUDGE_BUDGET_S") or BUDGET_S))
    except ValueError:
        return BUDGET_S


def parse(raw: str) -> Optional[bool]:
    """Strictly {"urgent": true|false}; anything else is None (invalid)."""
    try:
        obj = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict) or set(obj) != {"urgent"} or not isinstance(obj["urgent"], bool):
        return None
    return obj["urgent"]


class Judge:
    """One judge per process: the bounded gate around the model call."""

    def __init__(self, *, max_concurrent: Optional[int] = None, max_waiting: Optional[int] = None) -> None:
        self.sem = asyncio.Semaphore(max_concurrent or _int_env("IRA_CARE_JUDGE_MAX_CONCURRENT", MAX_CONCURRENT))
        self.max_waiting = max_waiting or _int_env("IRA_CARE_JUDGE_MAX_WAITING", MAX_WAITING)
        self.waiting = 0

    async def judge(self, text: str, model, *, timeout_s: Optional[float] = None) -> Judgement:
        t0 = time.monotonic()
        if model is None or not hasattr(model, "complete_json"):
            return self._done("unavailable", None, t0)
        from . import usage
        model = usage.metered(model, "judge")   # counted as the judge's call, never as the reply's (R46)
        if self.waiting >= self.max_waiting:
            return self._done("shed", None, t0)
        self.waiting += 1
        try:
            async with asyncio.timeout(timeout_s if timeout_s is not None else budget_s()):
                async with self.sem:
                    raw = await model.complete_json(
                        [{"role": "system", "content": PROMPT}, {"role": "user", "content": text}], max_tokens=12)
        except TimeoutError:
            return self._done("timeout", None, t0)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - a judge that fails changes nothing
            return self._done("unavailable", None, t0)
        finally:
            self.waiting -= 1
        verdict = parse(raw)
        return self._done("invalid", None, t0) if verdict is None else self._done("answered", verdict, t0)

    @staticmethod
    def _done(outcome: str, urgent: Optional[bool], t0: float) -> Judgement:
        key = f"answered_{'urgent' if urgent else 'not_urgent'}" if outcome == "answered" else outcome
        METRICS[key] += 1
        j = Judgement(outcome, urgent, int((time.monotonic() - t0) * 1000))
        logger.info("care emergency judge: %s in %d ms", key, j.latency_ms)   # never the person's words
        return j


_judge: Optional[Judge] = None
_judge_model = None
_judge_model_key: Optional[tuple] = None


def dedicated() -> bool:
    """True when the judge has a model of its own (IRA_CARE_JUDGE_URL or IRA_CARE_JUDGE_MODEL set)."""
    return bool((os.getenv("IRA_CARE_JUDGE_URL") or "").strip() or (os.getenv("IRA_CARE_JUDGE_MODEL") or "").strip())


def judge_model(reply_model):
    """The model the judge asks: its own when configured (a second server, a smaller model), else the reply's.
    A model under a licence IRA CARE does not ship under is refused, and the judge falls back to the reply's
    model rather than to no judge, so the configuration can never silently switch the judge off."""
    global _judge_model, _judge_model_key
    if not dedicated():
        return reply_model
    from care import conversation as conv
    name = (os.getenv("IRA_CARE_JUDGE_MODEL") or conv.DEFAULT_SECONDARY).strip()
    url = (os.getenv("IRA_CARE_JUDGE_URL") or "").strip() or None
    if conv.licence_refused(name):
        logger.warning("care emergency judge: model %s is under the Gemma Terms of Use; using the reply's model", name)
        return reply_model
    key = (name, url)
    if _judge_model is None or _judge_model_key != key:
        _judge_model, _judge_model_key = conv.OllamaModel(name, url), key
    return _judge_model


def shared() -> Judge:
    global _judge
    if _judge is None:
        _judge = Judge()
    return _judge


def reset_for_tests() -> None:
    global _judge, _judge_model, _judge_model_key
    _judge = None
    _judge_model = _judge_model_key = None
    METRICS.clear()
