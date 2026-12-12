"""Every call to the conversation model is counted, and a model that is down is noticed
(safety audit R3, R46; D-162): the pure parts, with no database.

The fallbacks the audit found (templates, keyword rules, the fixed line) must be exactly as
they were: the metering adds a record, never a behaviour."""
from __future__ import annotations

import asyncio
import datetime as dt

import pytest

from care import conversation as conv
from care import emergency_judge as ej
from care import model_usage as mu
from care import ops

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


def run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.run_until_complete(loop.shutdown_asyncgens())
        loop.close()


@pytest.fixture(autouse=True)
def _fresh_tally():
    mu.recorder.reset()
    yield
    mu.recorder.reset()


def _call(at_minutes: float, outcome: str, kind: str = "talk") -> mu.Call:
    return mu.Call(at=NOW + dt.timedelta(minutes=at_minutes), model="fake", kind=kind, outcome=outcome,
                   latency_ms=10, first_token_ms=None, chars_in=5, chars_out=5)


# ── The wrapper ───────────────────────────────────────────────────────────────

def test_a_streamed_reply_is_one_call_with_its_shape_and_none_of_its_words():
    m = mu.metered(conv.FakeModel(reply="Hello there Tess. Lovely day."), "talk")
    assert m.name == "fake"

    async def read():
        return [s async for s in conv.stream_sentences(m, [{"role": "user", "content": "hello"}], max_tokens=20, temperature=0.5)]
    sentences = run(read())
    assert sentences == ["Hello there Tess.", "Lovely day."]
    (c,) = mu.recorder.calls
    assert (c.kind, c.outcome, c.model, c.chars_in) == ("talk", "ok", "fake", 5)
    assert c.chars_out == len("Hello there Tess. Lovely day. ") and c.first_token_ms is not None and c.error == ""
    assert "Tess" not in repr(c) and "Hello" not in repr(c), "the record holds the shape of the call, never the words"


def test_stopping_after_the_wanted_sentences_still_records_the_call_once_and_at_once():
    # The callers (compose_checkin, the talk reply) stop after the sentences they want and close the
    # stream in a `finally`; the call is then on the record before they return.
    ctx = conv.Context(name="Tess")
    q, source = run(conv.compose_checkin(ctx, "wellbeing", "How are you, Tess?",
                                         model=conv.FakeModel(reply="How is your morning going, Tess? I hope it is a good one. The sun is out. Lovely.")))
    assert source == "model" and q.count("?") >= 1
    assert [(c.kind, c.outcome) for c in mu.recorder.calls] == [("question", "ok")], \
        "recorded when the caller closed the stream, not by the garbage collector"
    mu.recorder.reset()
    m = mu.metered(conv.FakeModel(reply="One. Two. Three. Four. Five."), "talk")

    async def two():
        out = []
        sentences = conv.stream_sentences(m, [{"role": "user", "content": "q"}], max_tokens=20, temperature=0.5)
        try:
            async for s in sentences:
                out.append(s)
                if len(out) == 2:
                    break
        finally:
            await sentences.aclose()
        return out
    assert run(two()) == ["One.", "Two."]
    assert [c.outcome for c in mu.recorder.calls] == ["ok"]


def test_a_broken_model_records_a_failure_by_type_name_and_still_raises_for_the_fallback():
    m = mu.metered(conv.FakeModel(broken=True), "talk")

    async def read():
        return [s async for s in m.stream([{"role": "user", "content": "x"}], max_tokens=5, temperature=0)]
    with pytest.raises(RuntimeError):
        run(read())
    (c,) = mu.recorder.calls
    assert c.outcome == "failed" and c.error == "RuntimeError" and "broken" not in c.error
    assert mu.recorder.consecutive_failures == 1 and mu.recorder.failing_since == c.at


def test_a_slow_model_records_a_timeout():
    m = mu.metered(conv.FakeModel(slow_s=0.5), "talk")

    async def read():
        return [s async for s in conv.stream_sentences(m, [{"role": "user", "content": "x"}], max_tokens=5, temperature=0,
                                                      first_sentence_s=0.05)]
    with pytest.raises(TimeoutError):
        run(read())
    (c,) = mu.recorder.calls
    assert c.outcome == "timeout" and c.failed


def test_a_structured_answer_is_counted_too_and_a_failure_in_it():
    m = mu.metered(conv.FakeModel(), "answer")
    raw = run(m.complete_json([{"role": "user", "content": "Answer: fine"}], max_tokens=50))
    assert '"wellbeing": "good"' in raw
    with pytest.raises(RuntimeError):
        run(mu.metered(conv.FakeModel(broken=True), "answer").complete_json([{"role": "user", "content": "x"}], max_tokens=5))
    assert [(c.kind, c.outcome) for c in mu.recorder.calls] == [("answer", "ok"), ("answer", "failed")]
    assert mu.recorder.calls[0].chars_out == len(raw)


def test_metering_a_metered_model_changes_the_kind_and_never_counts_twice():
    inner = conv.FakeModel()
    talk = mu.metered(inner, "talk")
    judge = mu.metered(talk, "judge")
    assert judge.inner is inner and mu.unwrap(judge) is inner and judge.kind == "judge"
    run(judge.complete_json([{"role": "user", "content": "x"}], max_tokens=5))
    assert [c.kind for c in mu.recorder.calls] == ["judge"]
    assert mu.metered(None, "talk") is None, "templates only stays templates only"
    with pytest.raises(ValueError):
        mu.metered(inner, "billing")


def test_collect_gathers_the_calls_of_the_block_and_of_the_tasks_it_starts():
    m = mu.metered(conv.FakeModel(), "talk")

    async def go():
        with mu.collect() as calls:
            await m.complete_json([{"role": "user", "content": "a"}], max_tokens=5)
            await asyncio.create_task(m.complete_json([{"role": "user", "content": "b"}], max_tokens=5))
        await m.complete_json([{"role": "user", "content": "after"}], max_tokens=5)
        return calls
    calls = run(go())
    assert len(calls) == 2 and len(mu.recorder.calls) == 3, "the block's two, in the tally with the one after"


# ── Where the conversation calls it ──────────────────────────────────────────

def test_talk_with_the_model_down_still_says_the_fixed_line_and_the_failure_is_on_the_record(monkeypatch):
    monkeypatch.setenv(ej.MODE_ENV, "off")
    ctx = conv.TalkContext(name="Tess", carer_name="Sam")
    t = run(conv.talk("I had a lovely walk", ctx, model=conv.FakeModel(broken=True)))
    assert t.source == "template" and t.sentences == [conv.FALLBACK_LINE.format(name="Tess", carer="Sam")]
    assert [(c.kind, c.outcome, c.error) for c in mu.recorder.calls] == [("talk", "failed", "RuntimeError")]


def test_the_judge_is_counted_as_the_judge_even_on_the_replys_model(monkeypatch):
    monkeypatch.setenv(ej.MODE_ENV, "on")
    ctx = conv.TalkContext(name="Tess", carer_name="Sam")
    run(conv.talk("I had a lovely walk", ctx, model=conv.FakeModel(json_reply={"urgent": False})))
    kinds = sorted(c.kind for c in mu.recorder.calls)
    assert kinds == ["judge", "talk"] and all(c.outcome == "ok" for c in mu.recorder.calls)


def test_a_composed_question_and_a_read_answer_are_counted_and_fall_back_as_before():
    ctx = conv.Context(name="Tess")
    q, source = run(conv.compose_checkin(ctx, "wellbeing", "How are you today, Tess?", model=conv.FakeModel(broken=True)))
    assert (q, source) == ("How are you today, Tess?", "template")
    reading = run(conv.read_answer("wellbeing", "How are you?", "I'm fine thanks", model=conv.FakeModel(broken=True)))
    assert reading.source == "rules" and reading.reading.summary, "the keyword rules read the answer when the model cannot"
    assert [(c.kind, c.outcome) for c in mu.recorder.calls] == [("question", "failed"), ("answer", "failed")]


def test_the_warm_up_is_counted_so_an_outage_is_seen_with_nobody_speaking():
    class Cold:
        name = "cold"

        async def warm(self):
            raise ConnectionError("no server")

    class Warm(Cold):
        async def warm(self):
            return 0.2
    conv.use_model(Cold())
    try:
        assert run(conv.warm_configured_model()) is None
        conv.use_model(Warm())
        assert run(conv.warm_configured_model()) == 0.2
    finally:
        conv.use_model(None)
    assert [(c.kind, c.outcome, c.error) for c in mu.recorder.calls] == [("warm", "failed", "ConnectionError"), ("warm", "ok", "")]


# ── Health ───────────────────────────────────────────────────────────────────

def test_the_down_thresholds_come_from_the_environment_with_safe_defaults(monkeypatch):
    for name in ("IRA_CARE_MODEL_DOWN_ALERT_MINUTES", "IRA_CARE_MODEL_DOWN_ALERT_CALLS"):
        monkeypatch.delenv(name, raising=False)
    assert mu.down_alert_settings() == (15, 3)
    monkeypatch.setenv("IRA_CARE_MODEL_DOWN_ALERT_MINUTES", "5")
    monkeypatch.setenv("IRA_CARE_MODEL_DOWN_ALERT_CALLS", "2")
    assert mu.down_alert_settings() == (5, 2)
    monkeypatch.setenv("IRA_CARE_MODEL_DOWN_ALERT_MINUTES", "0")
    monkeypatch.setenv("IRA_CARE_MODEL_DOWN_ALERT_CALLS", "nonsense")
    assert mu.down_alert_settings() == (15, 3), "zero or nonsense is the default: there is no off"


def test_health_goes_off_quiet_answering_failing_down_and_only_down_pages(monkeypatch):
    monkeypatch.delenv("IRA_CARE_MODEL_DOWN_ALERT_MINUTES", raising=False)
    monkeypatch.delenv("IRA_CARE_MODEL_DOWN_ALERT_CALLS", raising=False)
    rec = mu.Recorder()
    assert mu.assess_health(NOW, rec=rec, model_on=False)["state"] == "off"
    assert mu.assess_health(NOW, rec=rec, model_on=True)["state"] == "no calls yet"
    rec.record(_call(0, "ok"))
    assert mu.assess_health(NOW, rec=rec, model_on=True)["state"] == "answering"
    rec.record(_call(1, "failed"))
    h = mu.assess_health(NOW + dt.timedelta(minutes=1), rec=rec, model_on=True)
    assert h["state"] == "failing" and h["down"] is False and h["consecutive_failures"] == 1
    rec.record(_call(2, "timeout"))
    rec.record(_call(3, "failed"))
    assert mu.assess_health(NOW + dt.timedelta(minutes=10), rec=rec, model_on=True)["state"] == "failing", \
        "three in a row but only nine minutes: a busy moment, not an outage"
    h = mu.assess_health(NOW + dt.timedelta(minutes=16), rec=rec, model_on=True)
    assert h["state"] == "down" and h["down"] is True and h["failing_since"] == (NOW + dt.timedelta(minutes=1)).isoformat()
    assert ops.needs_alert({"model_health": h}) == [
        "the conversation model is down: 3 calls in a row have failed since "
        f"{(NOW + dt.timedelta(minutes=1)).isoformat()}; questions and replies are coming from templates"]
    assert ops.needs_alert({"model_health": mu.assess_health(NOW + dt.timedelta(minutes=10), rec=rec, model_on=True)}) == []
    rec.record(_call(17, "ok"))
    h = mu.assess_health(NOW + dt.timedelta(minutes=17), rec=rec, model_on=True)
    assert h["state"] == "answering" and h["consecutive_failures"] == 0 and h["failing_since"] is None


def test_with_the_model_off_by_choice_failures_cannot_exist_and_nothing_pages(monkeypatch):
    monkeypatch.setenv("IRA_CARE_MODEL", "off")
    conv.use_model(None)
    h = mu.assess_health(NOW)
    assert h["state"] == "off" and h["down"] is False
    assert ops.needs_alert({"model_health": h}) == []
