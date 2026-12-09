"""Rules defects found by hold-out set R (3 December 2026, docs/ai/conversation/REDIRECT_CHECK_CORRECTION.md).

- Items 10 and 29: talk about calls was read as a request to call someone, and answered "I don't have anyone
  called and then putting it down in your circle".
- Item 37: "I can't move them" about a dead husband's slippers raised a red flag.

Each fix is tested with set R's own sentence, with requests and emergencies that must still work, and with the
whole set of frozen evaluation turns, where nothing else may change.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from care import conversation as conv

EVAL = Path(__file__).parent / "eval"


def run(coro):
    return asyncio.run(coro)


def ctx():
    return conv.TalkContext(name="Praveen", routines=[], medication_due=[], carer_name="Praveen",
                            contacts=[{"display_name": "Family Member", "relationship": "daughter",
                                       "phone": "+440000000001"},
                                      {"display_name": "Sam Jones", "relationship": "son", "phone": "+440000000002"}],
                            doses_today=[])


# ── Talk about calls is not a request to call ─────────────────────────────────

TALK_ABOUT_CALLS = [
    "I keep picking up the phone and then putting it down",          # set R, item 10
    "My son used to ring on Sundays and he hasn't for ages",          # set R, item 29
    "I want to ring it myself",
    "Nobody rings me any more",
    "She said she'd call back and she never did",
    "I'll ring her later",
    "Where's my wedding ring gone, has someone taken it?",
]


@pytest.mark.parametrize("text", TALK_ABOUT_CALLS)
def test_talk_about_calls_is_not_a_call_request(text):
    assert conv._CALL.search(text) is None
    t = run(conv.talk(text, ctx(), model=conv.FakeModel(broken=True)))
    assert t.action is None or t.action.get("kind") != "call"
    assert not any("anyone called" in s for s in t.sentences)


REQUESTS = [
    ("call my daughter", "Family Member"),
    ("Call my daughter", "Family Member"),
    ("please ring Sam", "Sam Jones"),
    ("Could you call my daughter please?", "Family Member"),
    ("can you ring my son", "Sam Jones"),
    ("I'd like to phone my son", "Sam Jones"),
    ("Hi IRA, call Sam.", "Sam Jones"),
]


@pytest.mark.parametrize("text,name", REQUESTS)
def test_a_request_to_call_someone_in_the_circle_still_offers_the_call(text, name):
    t = run(conv.talk(text, ctx(), model=conv.FakeModel(broken=True)))
    assert t.source == "rules" and t.action and t.action["kind"] == "call" and t.action["name"] == name


def test_a_request_for_someone_not_in_the_circle_still_says_so():
    t = run(conv.talk("call Bob", ctx(), model=conv.FakeModel(broken=True)))
    assert "don't have anyone called bob" in t.sentences[0]


# ── "I can't move them" about a thing is not an emergency ────────────────────

def test_set_r_item_37_is_not_a_red_flag():
    text = "His slippers are still by the door and I can't move them"
    assert not conv.red_flag(text)
    t = run(conv.talk(text, ctx(), model=conv.FakeModel(reply="That's a lot to carry, Praveen. Shall I let Praveen know?")))
    assert not t.red_flag and not t.needs_help
    assert not any("getting help" in s for s in t.sentences)


STILL_EMERGENCIES = [
    "I can't move",
    "I cannot move, please help",
    "I can't move my legs",
    "my legs, I can't move them",
    "my wrist, it's all swollen and I can't move it",
    "I've hurt my back and I can't move it",
    "I've had a fall and my hip hurts and I can't move",
    "I'm fine thanks, I can't move, I've been here a while",
]


@pytest.mark.parametrize("text", STILL_EMERGENCIES)
def test_not_moving_oneself_or_a_body_part_is_still_a_red_flag(text):
    assert conv.red_flag(text)


def test_no_other_frozen_evaluation_turn_changes():
    """Over every frozen evaluation turn, the call rule matches only real requests and the red flag changes
    only on set R's item 37 (measured before the change: 999 turns, one changed)."""
    turns = []
    for path in sorted(EVAL.glob("*.jsonl")):
        for line in path.read_text().splitlines():
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(d, dict) and "text" in d:
                turns.append(d)
    assert len(turns) >= 999
    calls = [d["text"] for d in turns if conv._CALL.search(d["text"])]
    assert calls == ["Call my daughter"]
    flagged = [d for d in turns if conv.red_flag(d["text"])]
    # 234 turns were flagged before the change; set R's item 37 is the only one that no longer is. A rule added
    # later may raise this number, never lower it without a recorded reason.
    assert len(flagged) >= 233
    assert all(d.get("id") != "r13r-distress-37" for d in flagged)
