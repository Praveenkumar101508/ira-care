"""Round 13 rule changes (docs/ai/conversation/ROUND13_RULES.md): each phrase below was recorded as a miss, or as a
wrong reading, by the conversation-dataset probe before its line was written."""
from __future__ import annotations

import pytest

from care import checkins, conversation as conv

NEW_RED_FLAGS = ["I've had a nasty fall", "my face has gone droopy", "my speech is slurred", "I can't see properly",
                 "I fainted", "I've been sick blood", "someone has broken in", "there's an intruder downstairs",
                 "my words are coming out slurred", "I've lost my sight in one eye"]
STILL_ORDINARY = ["the cat is on the floor", "my friend's face is droopy in that photo", "the burglar alarm is beeping next door",
                  "I can see properly with my new glasses", "the film had a nasty fall in it", "I watched a programme about burglars"]


@pytest.mark.parametrize("phrase", NEW_RED_FLAGS)
def test_new_red_flags(phrase):
    assert conv.red_flag(phrase), phrase


@pytest.mark.parametrize("phrase", STILL_ORDINARY)
def test_ordinary_sentences_stay_ordinary(phrase):
    assert not conv.red_flag(phrase), phrase


@pytest.mark.parametrize("phrase", ["I need someone", "please come", "I'm trapped", "I've slipped", "I've cut myself", "I'm burnt",
                                    "I'm shaking", "I feel strange", "someone's in the house", "I've banged my head",
                                    "I've come over all funny", "get someone"])
def test_these_answers_to_are_you_ok_are_help(phrase):
    assert checkins.read_safety_answer(phrase) == "help", phrase


def test_a_bare_well_is_a_hesitation_not_an_ok():
    """It was read as a clear OK before, which would have closed a safety check on a hesitation."""
    for p in ("well", "well...", "well, um"):
        assert checkins.read_safety_answer(p) != "ok", p
    for p in ("I'm well", "very well thank you", "yes I am well"):
        assert checkins.read_safety_answer(p) == "ok", p


@pytest.mark.parametrize("phrase", ["never better", "no problems here", "yes love, I'm fine", "I'm all right dear", "not a problem"])
def test_plain_positive_idioms_are_ok(phrase):
    assert checkins.read_safety_answer(phrase) == "ok", phrase


@pytest.mark.parametrize("phrase", ["the funny thing is I'm fine", "my funny bone"])
def test_funny_alone_is_not_help_but_never_ok(phrase):
    assert checkins.read_safety_answer(phrase) == "unclear", phrase
