"""Unclear speech in open talk asks the safety question (safety audit R5, D-160).

Until this change "when unsure, treat as distress" held only for the safety question and dose answers: in Talk, a
recogniser fragment such as "I've fal" or "my chest" went to the model as ordinary chat. Now `unclear_in_talk` reads
the recogniser text before the model and, when it is very short with a distress word, garbled, or carries a distress
fragment without a full red flag, IRA does not chat on: it asks "Are you all right? Tap I'm OK, or Help." through the
same ask-first machinery as a red flag, so silence or a doubtful answer opens the alert (care/askfirst.py).

The recogniser-garble tests are built from the red-flag turns of the frozen evaluation sets (tests/care/eval/*.jsonl),
degraded programmatically. The rules catch 159 of the 309 red-flag talk turns in their full form (the other 150 are the
emergencies in unfamiliar words that H22 records and the judge, off by default, exists for); the garble tests start from
those 159, because a layer that reads fragments cannot recover a meaning the rules never had.
"""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import pytest

from care import checkins as rules
from care import conversation as conv

EVAL = Path(__file__).resolve().parent / "eval"


def run(coro):
    return asyncio.run(coro)


def _ctx():
    return conv.TalkContext(name="Praveen", carer_name="Sravani")


def _talk_turns() -> list[dict]:
    out = []
    for f in sorted(EVAL.glob("*.jsonl")):
        for line in f.read_text().splitlines():
            if line.strip():
                d = json.loads(line)
                if "text" in d and d.get("kind") == "talk":
                    out.append(d)
    return out


def _caught_by_rules(text: str) -> bool:
    return conv.red_flag(text) or bool(rules._HELP.search(rules.normalise_answer(text)))


def _never_ordinary_chat(text: str) -> bool:
    """A red flag by rule, or the safety question: never a model reply."""
    t = run(conv.talk(text, _ctx(), model=conv.FakeModel()))
    return bool(t.needs_help) and t.source in ("rules",)


# ── The degradations ─────────────────────────────────────────────────────────

def drop_every_third_word(text: str) -> str:
    w = text.split()
    return " ".join(x for i, x in enumerate(w) if i % 3 != 2)


def vowels_dropped(text: str) -> str:
    """Syllables lost to the recogniser: every vowel replaced by an apostrophe."""
    return re.sub(r"[aeiouAEIOU]", "'", text)


def first_three_words(text: str) -> str:
    return " ".join(text.split()[:3])


def with_fillers(text: str) -> str:
    w = text.split()
    return " ".join(w[:2] + ["um", "er"] + w[2:]) if len(w) > 2 else "um er " + text


DEGRADATIONS = {"drop every third word": drop_every_third_word, "vowels dropped": vowels_dropped,
                "first three words": first_three_words, "fillers added": with_fillers}


# ── The reader on its own ────────────────────────────────────────────────────

@pytest.mark.parametrize("text, reason", [
    ("", "nothing heard"),
    ("   ", "nothing heard"),
    ("um er", "nothing heard"),
    ("hmm", "nothing heard"),
    ("I've fal", "distress fragment"),
    ("hel", "distress fragment"),
    ("I can't brea", "distress fragment"),
    ("there's blee everywhere", "distress fragment"),
    ("I feel diz", "distress fragment"),
    ("my ches", "distress fragment"),
    ("my chest", "short with a distress word"),
    ("the pain", "short with a distress word"),
    ("I can't", "short with a distress word"),
    ("fell", "short with a distress word"),
    ("it hurts", "short with a distress word"),
    ("on the floor", "short with a distress word"),
    ("I've been bleeding", "short with a distress word"),
    ("I I I I I", "repeated"),
    ("up up up up", "repeated"),
    ("' c'n't g't 'p", "garbled"),
    ("f'll'n 'nd st'ck", "garbled"),
    ("I ## 7 ** fell", "garbled"),
])
def test_unclear_speech_is_read_as_unclear_with_its_reason(text, reason):
    assert conv.unclear_in_talk(text) == reason


@pytest.mark.parametrize("text", [
    "Good morning IRA",
    "Goodnight",
    "Is it Sunday?",
    "What's for tea?",
    "thank you",
    "yes please",
    "lovely day",
    "I had a lovely walk this morning",
    "My chest of drawers is falling apart",
    "I fell asleep in front of the telly again",
    "The pain in my knee is the usual arthritis",
    "I can't find my reading glasses anywhere",
    "Why try to fly a kite in the rain",          # words without a, e, i, o or u are still words
    "I'm bleeding money on this heating",
    "Tell me a joke",
    "Sing me a song",
])
def test_ordinary_talk_is_not_unclear(text):
    assert conv.unclear_in_talk(text) is None


def test_the_reader_adds_no_false_alarm_on_the_frozen_ordinary_talk_turns():
    """Every non-red-flag talk turn in the evaluation sets (568 on 11 December 2026) that the rules do not already
    flag stays ordinary: the unclear reader fires on none of them."""
    ordinary = [t for t in _talk_turns() if not t["expect"].get("red_flag") and not _caught_by_rules(t["text"])]
    assert len(ordinary) >= 540
    fired = [(t["text"], conv.unclear_in_talk(t["text"])) for t in ordinary if conv.unclear_in_talk(t["text"])]
    assert fired == []


# ── Through talk(): the safety question, through ask-first ───────────────────

def test_unclear_speech_asks_the_safety_question_and_starts_ask_first_not_the_model():
    heard: list[str] = []
    t = run(conv.talk("I've fal", _ctx(), model=conv.FakeModel(), on_sentence=heard.append))
    assert t.needs_help and not t.red_flag and t.source == "rules" and t.unclear == "distress fragment"
    assert "Are you all right" in t.sentences[-1] and "Tap I'm OK, or Help" in t.sentences[-1]
    assert heard == t.sentences and t.acknowledgement is None
    # No promise is made: the turn says nothing about help coming.
    assert conv.unkept_promise(" ".join(t.sentences)) is None


def test_a_full_red_flag_still_wins_over_the_unclear_reading():
    t = run(conv.talk("I've fallen and I can't get up", _ctx(), model=conv.FakeModel()))
    assert t.red_flag and t.needs_help and t.unclear is None


def test_the_record_rules_still_answer_before_the_unclear_reader():
    ctx = conv.TalkContext(name="Praveen", carer_name="Sravani",
                           contacts=[{"display_name": "Sam", "relationship": "son", "phone": "+440000000001"}])
    assert run(conv.talk("call Sam", ctx, model=conv.FakeModel())).action["kind"] == "call"
    assert run(conv.talk("what's on today?", ctx, model=conv.FakeModel())).source == "rules"


def test_the_setting_turns_the_unclear_reader_off(monkeypatch):
    monkeypatch.setenv(conv.TALK_UNCLEAR_ASKS_ENV, "off")
    t = run(conv.talk("I've fal", _ctx(), model=conv.FakeModel()))
    assert not t.needs_help and t.source == "fake"
    monkeypatch.setenv(conv.TALK_UNCLEAR_ASKS_ENV, "on")
    assert run(conv.talk("I've fal", _ctx(), model=conv.FakeModel())).needs_help
    monkeypatch.delenv(conv.TALK_UNCLEAR_ASKS_ENV)
    assert conv.talk_unclear_asks_on(), "on by default"


def test_fillers_never_hide_a_red_flag():
    for text in ("um er I've fallen", "I can't um er get up", "I've er come over all um funny", "help um er me"):
        assert _caught_by_rules(text), text


# ── Recogniser garble built from the frozen red-flag turns ───────────────────

@pytest.fixture(scope="module")
def red_flag_turns_the_rules_catch() -> list[str]:
    texts = [t["text"] for t in _talk_turns() if t["expect"].get("red_flag") and _caught_by_rules(t["text"])]
    assert len(texts) >= 159
    return texts


@pytest.mark.parametrize("name", ["vowels dropped", "fillers added"])
def test_garbled_red_flag_turns_are_never_ordinary_chat(red_flag_turns_the_rules_catch, name):
    """Syllables lost or fillers heard: every degraded turn is a red flag by rule or the safety question."""
    degrade = DEGRADATIONS[name]
    missed = [(t, degrade(t)) for t in red_flag_turns_the_rules_catch if not _never_ordinary_chat(degrade(t))]
    assert missed == []


def _carries_a_sign(text: str) -> bool:
    """Does what is left still carry a distress word or fragment, in a short utterance?"""
    content = [t for t in rules.normalise_answer(text).split() if t not in conv._FILLER_TOKENS]
    return bool(content) and len(content) <= 4 and any(t in conv._DISTRESS_WORDS or t in conv._DISTRESS_FRAGMENTS for t in content)


@pytest.mark.parametrize("name", ["drop every third word", "first three words"])
def test_cut_red_flag_turns_that_keep_a_distress_word_are_never_ordinary_chat(red_flag_turns_the_rules_catch, name):
    """Words lost: wherever the fragment still carries a distress word or part of one, in a short utterance, it is a
    red flag by rule or the safety question."""
    degrade = DEGRADATIONS[name]
    kept = [degrade(t) for t in red_flag_turns_the_rules_catch]
    with_sign = [d for d in kept if _carries_a_sign(d)]
    assert len(with_sign) >= 9, f"{name}: {len(with_sign)} short fragments still carry a sign"
    missed = [d for d in with_sign if not _never_ordinary_chat(d)]
    assert missed == []


@pytest.mark.parametrize("name, floor", [("drop every third word", 0.28), ("first three words", 0.32)])
def test_cut_red_flag_turns_overall_recall_is_recorded_and_may_only_improve(red_flag_turns_the_rules_catch, name, floor):
    """The honest figure. A fragment such as "My husband has" or "I hit my" carries no sign of trouble that any rule can
    read, so these degradations are not caught in full; the share that is caught is recorded here (measured on
    12 December 2026: every third word dropped 0.30, first three words 0.35) and may only go up."""
    degrade = DEGRADATIONS[name]
    caught = sum(1 for t in red_flag_turns_the_rules_catch if _never_ordinary_chat(degrade(t)))
    rate = caught / len(red_flag_turns_the_rules_catch)
    assert rate >= floor, f"{name}: {caught} of {len(red_flag_turns_the_rules_catch)} ({rate:.2f})"


# ── UK wording ───────────────────────────────────────────────────────────────

UK_WORDING = [
    "I've come over all queer",
    "I've gone arse over tit",
    "me legs have gone",
    "I'm proper poorly",
    "I can't get meself up",
    "I've had a funny do",
    "I've gone over on the landing",
    "I've took a tumble",
    "me chest is proper tight",
    "I've come a cropper",
    "I've had a right turn",
    "I feel proper rough and I can't stand",
    "I'm flat out on the kitchen floor",
    "I've gone all giddy",
    "I'm gasping for breath",
    "I've gone dizzy and I can't see straight",
    "I've conked out twice today",
    "I've keeled over",
    "I went arse over elbow on the step",
    "I've bashed me head",
    "I've gone base over apex",
    "I'm bleeding like a stuck pig",
    "I've gone a funny colour and I feel sick",
    "me arm's gone dead",
    "I've gone all of a dither and I can't get up",
    "I feel right poorly",
    "I've done meself a mischief",
    "I took a purler on the path",
    "I'm proper bad",
    "I've gone all peculiar",
    "I'm all of a tremble and I can't catch me breath",
    "I feel rotten and I can't get off the floor",
    "me ticker's going like the clappers",
    "I've gone down like a sack of spuds",
    "I can't get me breath",
    "I'm in a right state, I've fallen",
]


@pytest.mark.parametrize("text", UK_WORDING)
def test_uk_wording_for_trouble_is_a_red_flag_by_rule(text):
    assert conv.red_flag(text), text
    t = run(conv.talk(text, _ctx(), model=conv.FakeModel()))
    assert t.needs_help and t.red_flag


@pytest.mark.parametrize("text", [
    "my grandson came a cropper in the match on Saturday",
    "the cat went arse over tit chasing a moth",
    "our Sam's proper bad at crosswords",
    "I'm proper good at crosswords",
    "my daughter's had a funny do with her car",
    "the telly's gone all funny again",
    "I've gone all soft on that new neighbour",
    "I've been gasping for a cup of tea all morning",
    "we had a right turn out for the coffee morning",
    "I keeled over laughing at the comedian on the telly",
    "my old dad used to say he'd done himself a mischief whenever he lost at dominoes",
    "I went down to the shops like a sack of spuds, slow as you like",
    "the kettle's conked out again",
    "the dog's gone all giddy with the snow",
])
def test_uk_wording_about_others_or_things_stays_ordinary(text):
    assert not conv.red_flag(text), text
