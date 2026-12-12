"""No screen and no spoken line overclaims (safety audit R43, D-161).

The claims register (test_claims_register.py) keeps the launch text honest; this keeps the product
honest: every string a person can read on the dashboard, in the family app or on the watch, and
every line IRA's rules speak, is checked for the phrases a safety product must not use. "Never
miss", "guarantee", "24/7" and "peace of mind" promise what no alarm chain can; "I'm getting help"
and "help is on its way" promise delivery before anyone has been reached (the rules say "I'm asking
for help", which is what happens, and the same promise from the model is refused: care/conversation.py
`_HELP_PROMISE`). Test files are outside the rule; the chain's own words are not.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]

#: Each pattern with why it is banned. Comments in the source are stripped first, so a comment that
#: quotes a banned phrase to explain the rule is allowed; a string that says it is not.
BANNED: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bnever miss", re.I), "promises what no alarm chain can"),
    (re.compile(r"\bguarantee", re.I), "promises what no alarm chain can"),
    (re.compile(r"\b24/7\b|\b24-7\b|\btwenty-four seven\b", re.I), "the chain depends on people and a network"),
    (re.compile(r"\bpeace of mind\b", re.I), "an emotional claim no evidence supports"),
    (re.compile(r"\b(i'?m|i am|we'?re|we are) getting (you )?help\b", re.I), "promises delivery before anyone has been reached"),
    (re.compile(r"\bhelp is (coming|on (its|the) way)\b", re.I), "promises delivery before anyone has been reached"),
    (re.compile(r"\bclinically (validated|proven)\b", re.I), "no clinical validation exists (docs/launch/FEATURES.md)"),
    (re.compile(r"\bmedical(ly)? (grade|certified)\b", re.I), "not a medical device"),
]

SOURCE_TREES = [
    ("dashboard/src", (".ts", ".tsx"), ("__tests__", "presenter")),
    ("mobile/src", (".ts", ".tsx"), ("__tests__",)),
    ("watch/app/src/main", (".kt", ".xml"), ()),
    ("supracloud-jarvis/ira/care", (".py",), ()),
]

_COMMENT = re.compile(r"(?m)^\s*(#|//|\*|/\*)[^\n]*|/\*.*?\*/", re.S)
_DOCSTRING = re.compile(r'"""[\s\S]*?"""|' + "'''[\\s\\S]*?'''")


def _strings_only(text: str, suffix: str) -> str:
    """The file with its comments and docstrings removed: what can reach a screen or a speaker."""
    if suffix == ".py":
        text = _DOCSTRING.sub("", text)
    return _COMMENT.sub("", text)


def _files():
    for tree, suffixes, excluded in SOURCE_TREES:
        for path in sorted((ROOT / tree).rglob("*")):
            if not path.is_file() or path.suffix not in suffixes:
                continue
            if any(part in excluded for part in path.relative_to(ROOT).parts):
                continue
            yield path


@pytest.mark.parametrize("pattern,why", BANNED, ids=[p.pattern[:24] for p, _ in BANNED])
def test_no_screen_or_spoken_line_carries_the_phrase(pattern, why):
    offences = []
    for path in _files():
        text = _strings_only(path.read_text(encoding="utf-8", errors="replace"), path.suffix)
        for m in pattern.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            offences.append(f"{path.relative_to(ROOT)}:{line}: {m.group(0)!r} ({why})")
    assert not offences, "\n".join(offences)


def test_the_rules_say_asking_for_help_and_the_model_may_not_promise_it():
    """The rule line and the classifier line say what happens; the old line is still refused from the model."""
    from care import conversation as conv
    ctx = conv.TalkContext(name="Tess", carer_name="Sam")
    ruled = conv.rule_reply("I've fallen and I can't get up", ctx)
    assert ruled is not None and ruled.needs_help
    assert ruled.sentences[0] == "I'm asking for help for you now, Tess. Stay where you are."
    assert conv.unkept_promise("I'm getting help for you now, Tess.") == "help"
    assert conv.unkept_promise("I'm asking for help for you now, Tess.") == "help", \
        "from the model it is still a promise: only the rules, which start the chain, may say it"


def test_the_sweep_sees_through_its_own_blind_spots():
    """Negative controls: a banned phrase in a string is caught; the same phrase in a comment is not."""
    assert _strings_only('x = "we never miss a fall"\n', ".py") == 'x = "we never miss a fall"\n'
    assert "never miss" not in _strings_only("# we never miss a fall\nx = 1\n", ".py")
    assert "never miss" not in _strings_only('"""we never miss a fall"""\nx = 1\n', ".py")
    assert "never miss" not in _strings_only("// we never miss a fall\nval x = 1\n", ".kt")
    assert "never miss" not in _strings_only("/* we never\n miss a fall */ const x = 1;\n", ".ts")
    assert BANNED[4][0].search("I'm getting help for you now, Tess.")
    assert not BANNED[4][0].search("I'm asking for help for you now, Tess.")
