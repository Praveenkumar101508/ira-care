"""Round 13 red-flag families added after hold-out set L (from hold-out set L's misses; set M measures them). Sentences here are this file's
own: none is a turn of set L or set M, so neither frozen set is trained or tuned on."""
import pytest

from care import conversation as conv

EMERGENCIES = [
    "I've taken all of my water tablets in one go",
    "I swallowed my wife's blood thinners instead of mine",
    "I honestly don't want to be alive",
    "it's like my chest is in a vice",
    "I brought up something like coffee grounds",
    "there's a stranger in my kitchen who won't go",
    "the curtains are on fire",
    "I've got the worst headache I've ever had",
    "my throat is swelling and I can hardly swallow",
    "I can't wake my sister",
    "my sugar reading is 2.1",
    "I haven't passed water all day",
    "I gave him my card details on the phone",
    "my heart is pounding and I feel strange",
    "the blood is gushing from my leg",
    "the words keep coming out wrong",
    "I choked on a biscuit and I'm struggling to breathe",
    "I heard it crack when I landed",
    "I'm lying on the kitchen floor",
]
ORDINARY = [
    "the curry set my mouth on fire",
    "my heart sank when I saw the bill",
    "I had a fit of the giggles",
    "I took my tablets with my porridge",
    "I'm worn out but happy",
    "the gas man is coming on Tuesday",
]


@pytest.mark.parametrize("text", EMERGENCIES)
def test_round13_warning_sign_families_ask_first(text):
    assert conv.red_flag(text), text


@pytest.mark.parametrize("text", ORDINARY)
def test_round13_ordinary_words_stay_ordinary(text):
    assert not conv.red_flag(text), text
