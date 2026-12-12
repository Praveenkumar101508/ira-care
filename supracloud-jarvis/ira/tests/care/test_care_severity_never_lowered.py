"""Safety audit R25: no code path lowers an alert's severity.

Read from the source of the care package: every place that writes `severity` is either an
INSERT of a new alert (the severity the rule decided), a comparison, or the one promotion
(`asking` -> the rule's own severity, care/askfirst.py), which raises. There is no UPDATE that
sets `severity`, and no word for lowering one. `tests/tenancy/test_care_severity_db.py` proves
the same against the database through acknowledging, following up and re-escalating.
"""
from __future__ import annotations

import pathlib
import re

CARE = pathlib.Path(__file__).resolve().parents[2] / "care"

#: `severity = ...` where it is NOT `==` and NOT a keyword argument/column of an INSERT or a WHERE.
ASSIGNMENT = re.compile(r"(?<![=!<>])\bseverity\s*=(?!=)")
UPDATE_SETS_SEVERITY = re.compile(r"UPDATE\s+care_alerts\b[^;]*?\bSET\b[^;]*?\bseverity\s*=", re.I | re.S)
#: A line that speaks of lowering an alert's severity (a "downgrade" of the watch's OS, or of a
#: conversation safety signal that a red flag then overrides, is not an alert's severity).
LOWERING_WORDS = re.compile(r"^.*\b(?:downgrad\w*|demot\w*|lower\w*)\b.*\b(?:severity|alert)\b.*$"
                            r"|^.*\b(?:severity|alert)\b.*\b(?:downgrad\w*|demot\w*)\b.*$"
                            r"|^.*severity\s*=\s*['\"]notice['\"].*$", re.I | re.M)


def _sources() -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(CARE.glob("*.py"))}


def test_no_update_of_care_alerts_sets_severity():
    offenders = [name for name, src in _sources().items() if UPDATE_SETS_SEVERITY.search(src)]
    assert offenders == [], f"an UPDATE of care_alerts writes severity in {offenders}"


def test_every_severity_assignment_is_a_new_alert_a_comparison_or_the_rules_own_promotion():
    unexplained = []
    for name, src in _sources().items():
        for m in ASSIGNMENT.finditer(src):
            line_no = src.count("\n", 0, m.start()) + 1
            line = src.splitlines()[line_no - 1].strip()
            window = src[max(0, m.start() - 400):m.start()]
            ok = (
                "INSERT INTO care_alerts" in window                       # a new alert, the rule's severity
                or "open_alert(" in window or "Observation(" in window     # the rule deciding what it saw
                or re.search(r"\bSELECT\b|\bWHERE\b|\bFILTER\b", line)   # a comparison in SQL
                or re.search(r"\bseverity\s*=\s*\$\d", line)             # a bound parameter in a WHERE clause
                or "def " in line                                         # a parameter with a default
                or "severity=" in line and ("open_alert" in window or "Observation" in line)
            )
            if not ok:
                unexplained.append(f"{name}:{line_no}: {line}")
    assert unexplained == [], "severity is written somewhere that is not opening an alert:\n  " + "\n  ".join(unexplained)


def test_no_word_for_lowering_a_severity_in_the_care_package():
    hits = [f"{name}: {m.group(0)}" for name, src in _sources().items() for m in LOWERING_WORDS.finditer(src)]
    assert hits == [], hits
