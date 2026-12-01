"""The emergency judge (D-117) in talk(): off by default, never removes or delays a rule's red flag,
never delays the reply, only adds help when switched on and the model says urgent, and changes
nothing when it fails."""
from __future__ import annotations

import asyncio
import json

import pytest

from care import conversation as conv
from care import emergency_judge as ej


def ctx():
    return conv.TalkContext(name="Ada", carer_name="Praveen", time_of_day="morning", routines=[], medication_due=[],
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
    assert t.sentences[-1].startswith("That sounds serious, Ada.")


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
