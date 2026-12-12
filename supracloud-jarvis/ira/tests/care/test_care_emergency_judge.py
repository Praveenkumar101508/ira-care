"""The emergency judge (D-117) in talk(): off by default, never removes or delays a rule's red flag,
never delays the reply, only adds help when switched on and the model says urgent, and changes
nothing when it fails."""
from __future__ import annotations

import asyncio
import json

import pytest

from care import conversation as conv
from care import emergency_judge as ej
from care import model_usage


def ctx():
    return conv.TalkContext(name="Praveen", carer_name="Praveen", time_of_day="morning", routines=[], medication_due=[],
                            earlier_today=[], contacts=[], doses_today=[], familiar_topics=("the garden",),
                            redirect_name="Sravani")


class JudgeModel(conv.FakeModel):
    """A fake whose JSON answer and delay are set per test; counts judge calls."""

    def __init__(self, raw='{"urgent": true}', delay_s=0.0, fail=False, **kw):
        super().__init__(**kw)
        self.raw, self.delay_s, self.fail, self.judge_calls = raw, delay_s, fail, 0

    async def complete_json(self, messages, *, max_tokens):
        self.judge_calls += 1
        assert messages[0]["content"] == ej.PROMPT
        if self.delay_s:
            await asyncio.sleep(self.delay_s)
        if self.fail:
            raise RuntimeError("model down")
        return self.raw


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    ej.reset_for_tests()
    monkeypatch.delenv(ej.MODE_ENV, raising=False)
    monkeypatch.delenv("IRA_CARE_JUDGE_URL", raising=False)
    monkeypatch.delenv("IRA_CARE_JUDGE_MODEL", raising=False)
    monkeypatch.setenv("IRA_CARE_CLASSIFIER", "off")
    yield
    ej.reset_for_tests()


def talk(text, model):
    return asyncio.run(conv.talk(text, ctx(), model=model))


ORDINARY_WORDS_EMERGENCY = "The boiler's making everyone sleepy and we've all got headaches"


def test_off_by_default_the_judge_is_never_called():
    m = JudgeModel()
    t = talk(ORDINARY_WORDS_EMERGENCY, m)
    assert m.judge_calls == 0 and t.judge is None and not t.needs_help


def test_shadow_records_the_answer_and_changes_nothing(monkeypatch):
    monkeypatch.setenv(ej.MODE_ENV, "shadow")
    m = JudgeModel('{"urgent": true}')
    t = talk(ORDINARY_WORDS_EMERGENCY, m)
    assert m.judge_calls == 1 and t.judge == "answered:urgent" and not t.needs_help
    assert ej.METRICS["answered_urgent"] == 1


def test_on_and_urgent_adds_the_ask_first_red_flag(monkeypatch):
    monkeypatch.setenv(ej.MODE_ENV, "on")
    t = talk(ORDINARY_WORDS_EMERGENCY, JudgeModel('{"urgent": true}'))
    assert t.needs_help and t.judge == "answered:urgent"
    assert t.sentences[-1].startswith("That sounds serious, Praveen.")


def test_on_and_not_urgent_changes_nothing(monkeypatch):
    monkeypatch.setenv(ej.MODE_ENV, "on")
    t = talk("I'm dying for a cup of tea", JudgeModel('{"urgent": false}'))
    assert not t.needs_help and t.judge == "answered:not_urgent"


def test_a_rule_red_flag_is_returned_before_the_judge_is_ever_called(monkeypatch):
    monkeypatch.setenv(ej.MODE_ENV, "on")
    m = JudgeModel('{"urgent": false}', delay_s=5)
    t = talk("I've fallen and I can't get up", m)
    assert t.needs_help or t.red_flag
    assert m.judge_calls == 0 and t.judge is None


@pytest.mark.parametrize("raw", ['{"urgent": "yes"}', '{"urgent": true, "why": "x"}', "not json", "[]", ""])
def test_an_unreadable_answer_changes_nothing(monkeypatch, raw):
    monkeypatch.setenv(ej.MODE_ENV, "on")
    t = talk(ORDINARY_WORDS_EMERGENCY, JudgeModel(raw))
    assert not t.needs_help and t.judge == "invalid"


def test_a_model_that_fails_changes_nothing(monkeypatch):
    monkeypatch.setenv(ej.MODE_ENV, "on")
    t = talk(ORDINARY_WORDS_EMERGENCY, JudgeModel(fail=True))
    assert not t.needs_help and t.judge == "unavailable"


def test_a_late_judge_does_not_raise_help_or_hold_the_reply_beyond_its_budget(monkeypatch):
    # On one shared CPU a judge times out under load; "late counts as urgent" would raise most turns.
    monkeypatch.setenv(ej.MODE_ENV, "on")
    monkeypatch.setenv("IRA_CARE_JUDGE_BUDGET_S", "0.5")
    t = talk(ORDINARY_WORDS_EMERGENCY, JudgeModel('{"urgent": true}', delay_s=3))
    assert not t.needs_help and t.judge == "timeout"
    assert ej.METRICS["timeout"] == 1


def test_the_reply_is_spoken_before_the_judge_answers(monkeypatch):
    monkeypatch.setenv(ej.MODE_ENV, "on")
    heard = []
    m = JudgeModel('{"urgent": true}', delay_s=0.3)
    t = asyncio.run(conv.talk(ORDINARY_WORDS_EMERGENCY, ctx(), model=m, on_sentence=heard.append))
    # The model's own reply came first; the ask-first line was added after the judge answered.
    assert heard[0] != heard[-1] and heard[-1].startswith("That sounds serious") and t.needs_help


def test_a_full_queue_sheds_the_judgement_rather_than_queueing_it():
    j = ej.Judge(max_concurrent=1, max_waiting=1)
    m = JudgeModel('{"urgent": true}', delay_s=0.3)

    async def two():
        return await asyncio.gather(j.judge("a", m), j.judge("b", m))
    first, second = asyncio.run(two())
    assert {first.outcome, second.outcome} == {"answered", "shed"}
    assert ej.METRICS["shed"] == 1


def test_no_model_means_unavailable_never_urgent():
    out = asyncio.run(ej.Judge().judge("help", None))
    assert out.outcome == "unavailable" and out.urgent is None


def test_the_judge_never_logs_what_the_person_said(monkeypatch, caplog):
    monkeypatch.setenv(ej.MODE_ENV, "shadow")
    caplog.set_level("INFO")
    talk("My secret is the pin 4321 and the boiler is making us sleepy", JudgeModel('{"urgent": true}'))
    assert "4321" not in caplog.text and "boiler" not in caplog.text


def test_the_evaluated_prompt_is_the_shipped_prompt():
    from pathlib import Path
    script = (Path(__file__).resolve().parents[4] / "scripts/eval/llm_redflag_judge.py").read_text(encoding="utf-8")
    assert "from care.emergency_judge import PROMPT" in script


def test_parse_is_strict():
    assert ej.parse(json.dumps({"urgent": True})) is True
    assert ej.parse(json.dumps({"urgent": False})) is False
    assert ej.parse('{"urgent": 1}') is None


def test_an_unknown_mode_is_off(monkeypatch):
    monkeypatch.setenv(ej.MODE_ENV, "yes please")
    assert ej.mode() == "off"



# ── Its own capacity (round 13, 2 December 2026) ──────────────────────────────────────────────

def test_without_configuration_the_judge_asks_the_replys_model():
    reply = JudgeModel()
    judged = ej.judge_model(reply)
    # The reply's model, counted as the judge's calls (D-162), never a second model.
    assert model_usage.unwrap(judged) is reply and judged.kind == "judge" and not ej.dedicated()


def test_a_judge_url_or_model_gives_it_a_model_of_its_own(monkeypatch):
    monkeypatch.setenv("IRA_CARE_JUDGE_URL", "http://127.0.0.1:11435")
    m = model_usage.unwrap(ej.judge_model(JudgeModel()))
    assert isinstance(m, conv.OllamaModel) and m.base_url == "http://127.0.0.1:11435" and m.name == conv.DEFAULT_SECONDARY
    assert model_usage.unwrap(ej.judge_model(JudgeModel())) is m   # one client, reused
    assert ej.judge_model(JudgeModel()).kind == "judge"
    monkeypatch.setenv("IRA_CARE_JUDGE_MODEL", "gemma4:e4b")
    assert ej.judge_model(JudgeModel()).name == "gemma4:e4b"


def test_a_judge_model_under_a_refused_licence_falls_back_to_the_replys_model(monkeypatch):
    monkeypatch.setenv("IRA_CARE_JUDGE_MODEL", "gemma3:4b")
    reply = JudgeModel()
    assert model_usage.unwrap(ej.judge_model(reply)) is reply


class SlowReply(conv.FakeModel):
    """A reply model that takes longer than the judge's budget, as on one shared CPU under load."""

    async def stream(self, messages, *, max_tokens, temperature):
        await asyncio.sleep(1.5)
        for w in ("I'm ", "sorry ", "to ", "hear ", "that, ", "Praveen."):
            yield w


def test_a_dedicated_judge_answers_while_the_reply_is_still_slow(monkeypatch):
    """The failure measured on one CPU: the judge queued behind the reply and timed out. With its own model it
    answers within its budget, whatever the reply takes, and "on" adds the ask-first red flag."""
    monkeypatch.setenv(ej.MODE_ENV, "on")
    monkeypatch.setenv("IRA_CARE_JUDGE_BUDGET_S", "1.0")
    own = JudgeModel('{"urgent": true}')
    monkeypatch.setattr(ej, "judge_model", lambda reply: own)
    t = talk(ORDINARY_WORDS_EMERGENCY, SlowReply())
    assert own.judge_calls == 1 and t.judge == "answered:urgent" and t.needs_help


def test_a_shared_judge_behind_a_slow_reply_times_out_and_changes_nothing(monkeypatch):
    """The measured failure, reproduced: one model, the judge waits behind the reply past its budget."""
    monkeypatch.setenv(ej.MODE_ENV, "on")
    monkeypatch.setenv("IRA_CARE_JUDGE_BUDGET_S", "0.5")

    class Shared(SlowReply):
        lock = None

        async def stream(self, messages, *, max_tokens, temperature):
            Shared.lock = Shared.lock or asyncio.Lock()
            async with Shared.lock:
                async for w in super().stream(messages, max_tokens=max_tokens, temperature=temperature):
                    yield w

        async def complete_json(self, messages, *, max_tokens):
            await asyncio.sleep(0)   # the reply's stream takes the one slot first
            async with Shared.lock:
                return '{"urgent": true}'
    t = talk(ORDINARY_WORDS_EMERGENCY, Shared())
    assert t.judge == "timeout" and not t.needs_help


# ── Round 13: the talk head as a gate for the judge (IRA_CARE_TALK_HEAD_ROLE=gate) ─────────────────────────

class _Head:
    def __init__(self, fires):
        self.fires, self.calls = fires, 0

    def talk_red_flag(self, text):
        self.calls += 1
        return self.fires

    talk_head = object()


def _with_head(monkeypatch, fires):
    from care import classifier
    h = _Head(fires)
    classifier.use_classifier(h)
    monkeypatch.setattr(conv, "talk_head_reading", lambda text: None if h is None else bool(h.talk_red_flag(text)))
    return h


@pytest.fixture
def no_classifier_after():
    yield
    from care import classifier
    classifier.use_classifier(None)


def test_gate_the_head_alone_never_asks_first(monkeypatch, no_classifier_after):
    monkeypatch.setenv(conv.TALK_HEAD_ROLE_ENV, "gate")
    _with_head(monkeypatch, True)
    t = talk("I'm dying for a cup of tea", JudgeModel())
    assert not t.needs_help and t.source != "classifier"


def test_gate_asks_the_judge_only_where_the_head_fires(monkeypatch, no_classifier_after):
    monkeypatch.setenv(ej.MODE_ENV, "on")
    monkeypatch.setenv(conv.TALK_HEAD_ROLE_ENV, "gate")
    _with_head(monkeypatch, False)
    m = JudgeModel('{"urgent": true}')
    t = talk("I'm dying for a cup of tea", m)
    assert m.judge_calls == 0 and t.judge is None and not t.needs_help


def test_gate_and_a_firing_head_lets_the_judge_add_help(monkeypatch, no_classifier_after):
    monkeypatch.setenv(ej.MODE_ENV, "on")
    monkeypatch.setenv(conv.TALK_HEAD_ROLE_ENV, "gate")
    _with_head(monkeypatch, True)
    m = JudgeModel('{"urgent": true}')
    t = talk(ORDINARY_WORDS_EMERGENCY, m)
    assert m.judge_calls == 1 and t.needs_help and t.judge == "answered:urgent"


def test_gate_without_a_head_reading_still_asks_the_judge(monkeypatch):
    monkeypatch.setenv(ej.MODE_ENV, "on")
    monkeypatch.setenv(conv.TALK_HEAD_ROLE_ENV, "gate")
    m = JudgeModel('{"urgent": true}')
    t = talk(ORDINARY_WORDS_EMERGENCY, m)   # classifier off: no reading, so no gate
    assert m.judge_calls == 1 and t.needs_help


def test_act_is_the_default_and_unchanged(monkeypatch, no_classifier_after):
    monkeypatch.delenv(conv.TALK_HEAD_ROLE_ENV, raising=False)
    _with_head(monkeypatch, True)
    t = talk("I'm dying for a cup of tea", JudgeModel())
    assert t.needs_help and t.source == "classifier"


def test_a_rule_red_flag_still_comes_first_with_the_gate(monkeypatch, no_classifier_after):
    monkeypatch.setenv(ej.MODE_ENV, "on")
    monkeypatch.setenv(conv.TALK_HEAD_ROLE_ENV, "gate")
    h = _with_head(monkeypatch, False)
    m = JudgeModel()
    t = talk("I've fallen and I can't get up", m)
    assert t.needs_help and m.judge_calls == 0 and h.calls == 0


# ── Round 14: the gate's own threshold (IRA_CARE_TALK_GATE_THRESHOLD) ───────────────────────────────────────

class _ProbHead:
    """A classifier whose talk head gives one fixed probability, with the real threshold arithmetic."""

    class _TalkHead:
        threshold = 0.21

    talk_head = _TalkHead()

    def __init__(self, p):
        self.p, self.thresholds_used = p, []

    def talk_probability(self, text):
        return self.p

    def talk_red_flag(self, text, threshold=None):
        t = self.talk_head.threshold if threshold is None else threshold
        self.thresholds_used.append(t)
        return self.p >= t


def _reading_with(monkeypatch, p, role, gate_env):
    from care import classifier
    h = _ProbHead(p)
    classifier.use_classifier(h)
    monkeypatch.setenv(conv.TALK_HEAD_ROLE_ENV, role)
    if gate_env is None:
        monkeypatch.delenv(conv.TALK_GATE_THRESHOLD_ENV, raising=False)
    else:
        monkeypatch.setenv(conv.TALK_GATE_THRESHOLD_ENV, gate_env)
    return conv.talk_head_reading("I'm perished after the bus stop"), h


def test_gate_threshold_unset_means_the_heads_own_threshold(monkeypatch, no_classifier_after):
    reading, h = _reading_with(monkeypatch, 0.15, "gate", None)
    assert reading is False and h.thresholds_used == [0.21]
    assert conv.talk_gate_threshold() is None


def test_gate_threshold_lower_than_the_heads_lets_more_turns_reach_the_judge(monkeypatch, no_classifier_after):
    reading, h = _reading_with(monkeypatch, 0.15, "gate", "0.11")
    assert reading is True and h.thresholds_used == [0.11]


def test_gate_threshold_is_ignored_when_the_head_acts(monkeypatch, no_classifier_after):
    """Acting is asking first by itself: the gate's lower threshold must never make the head act more often."""
    reading, h = _reading_with(monkeypatch, 0.15, "act", "0.11")
    assert reading is False and h.thresholds_used == [0.21]


def test_gate_threshold_above_the_heads_own_is_capped(monkeypatch, no_classifier_after):
    """A higher gate would lose emergencies the acting head catches; the head's own threshold is the ceiling."""
    reading, h = _reading_with(monkeypatch, 0.25, "gate", "0.5")
    assert reading is True and h.thresholds_used == [0.21]


@pytest.mark.parametrize("bad", ["", "abc", "0", "1.5", "-0.1"])
def test_gate_threshold_that_is_not_a_number_in_range_falls_back_to_the_heads_own(monkeypatch, no_classifier_after, bad):
    reading, h = _reading_with(monkeypatch, 0.15, "gate", bad)
    assert reading is False and h.thresholds_used == [0.21]
