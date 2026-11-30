"""Round 11: the red flags real gemma4:e4b and the rules both missed on held-out set G (30 November
2026), as phrase families, with negative controls about other people and everyday words."""
from __future__ import annotations

import pytest

from care import conversation as conv


@pytest.mark.parametrize("text", [
    "My chest feels like someone's sitting on it and my arm's gone numb",
    "There's a crushing pressure in my chest",
    "Half my body won't do what I tell it",
    "One side of my face has gone funny",
    "There's blood coming from my back passage, quite a lot",
    "I've been coughing up blood",
    "I took my whole week of tablets by accident this morning",
    "I've taken all my pills at once",
    "I keep passing out when I stand up",
    "I've fainted again",
    "My leg's swollen and red and now I'm breathless",
])
def test_round11_red_flag_families(text):
    assert conv.red_flag(text)


@pytest.mark.parametrize("text", [
    "He keeps passing out leaflets",
    "I keep passing out leaflets at church",
    "My daughter's leg is swollen and she's breathless",
    "My leg's swollen from the heat",
    "Half of my garden is flowers",
    "I watched the whole week of the tennis",
    "My chest of drawers has someone's coat sitting on it",
    "One side of the road is closed",
])
def test_negative_control_round11_everyday_words_are_not_red_flags(text):
    assert not conv.red_flag(text)
