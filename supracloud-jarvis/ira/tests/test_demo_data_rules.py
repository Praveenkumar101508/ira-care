"""The demonstration data follows docs/BUILD_RULES.md "Demonstration data" (D-064, D-134).

Only the team is named: Praveen Kamineti (the wearer of the test watch and the care
coordinator), Uday (the second person looked after) and Sravani Perni (family and carer).
Nobody made up is named anywhere in the demonstration; e-mail addresses are at example.com;
telephone numbers are in the UK range reserved for fiction; nothing says "Demo Person"; and
the seeded health data is labelled as sample data, never shown as anyone's real readings.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEMO_FILES = sorted(
    list((ROOT / "scripts" / "demo").glob("*.py")) + list((ROOT / "scripts" / "demo").glob("*.mjs"))
    + list((ROOT / "scripts" / "demo").glob("*.sh")) + list((ROOT / "scripts" / "screens").glob("*.mjs"))
    + list((ROOT / "docs" / "demo").glob("*.md")) + [ROOT / "docs" / "screens" / "INDEX.md"])
SEED = ROOT / "scripts" / "demo" / "seed_demo.py"
# A recorded run keeps the names of its day, under a note saying the names changed later (D-134).
RECORDED_RUNS = {ROOT / "docs" / "demo" / "RERUN.md"}

TEAM = {"Praveen Kamineti", "Sravani Perni", "Uday"}
FORMER_NAMES = re.compile(r"\b(Ada Hartley|Bert Lowe|Hartley|Lowe|Ada|Bert|Bea)\b")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
PHONE = re.compile(r"(?<![\w.])(\+44\s?7\d{9}|07\d{3}\s?\d{6}|\+44\s?[0-9 ]{9,12})(?!\w)")
FICTION_PHONE = re.compile(r"^(\+447700900\d{3}|07700\s?900\d{3})$")
# Any "Firstname Surname" pair in the demonstration files. Role words and places are not names.
FULL_NAME = re.compile(r"\b([A-Z][a-z]+ (?:Kamineti|Perni|Hartley|Lowe|Lovelace|Morgan))\b")


def _texts():
    for f in DEMO_FILES:
        yield f, f.read_text(encoding="utf-8")


def test_the_demonstration_files_exist():
    assert any(f.name == "seed_demo.py" for f in DEMO_FILES)


def test_every_email_in_the_demonstration_is_at_example_com():
    bad = [f"{f.relative_to(ROOT)}: {m.group(0)}" for f, text in _texts() for m in EMAIL.finditer(text)
           if m.group(1).lower() != "example.com"]
    assert bad == []


def test_every_telephone_number_is_in_the_range_reserved_for_fiction():
    bad = []
    for f, text in _texts():
        for m in PHONE.finditer(text):
            if not FICTION_PHONE.match(m.group(1).replace(" ", "")):
                bad.append(f"{f.relative_to(ROOT)}: {m.group(1)}")
    assert bad == []


def test_only_the_team_is_named():
    names = set()
    for f, text in _texts():
        if f not in RECORDED_RUNS:
            names.update(FULL_NAME.findall(text))
    assert names <= TEAM, names - TEAM
    seed = SEED.read_text(encoding="utf-8")
    for name in TEAM:
        assert name in seed, f"{name} missing from the seed"


def test_the_former_made_up_people_are_gone():
    """D-134: the owner chose the team's own names on 8 December 2026. The made-up people of
    D-064 appear nowhere in the demonstration, the seed, the screens or the journeys."""
    files = [f for f in DEMO_FILES if f not in RECORDED_RUNS] + list((ROOT / "scripts" / "emulator").glob("*.py")) + list((ROOT / "e2e").glob("*.ts"))
    for f in RECORDED_RUNS:
        assert "D-134" in f.read_text(encoding="utf-8"), f"{f.name} keeps old names without the note"
    bad = [f"{f.relative_to(ROOT)}:{n}" for f in files
           for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if FORMER_NAMES.search(line)]
    assert bad == [], bad


def test_nothing_says_demo_person_or_a_placeholder_town():
    bad = [str(f.relative_to(ROOT)) for f, text in _texts()
           if re.search(r"Demo Person|Testtown|example\.invalid|\+4400000", text)]
    assert bad == []


def test_the_team_have_their_roles():
    seed = SEED.read_text(encoding="utf-8")
    assert re.search(r'"Praveen Kamineti", "owner", "workspace_admin"', seed), "Praveen Kamineti coordinates"
    assert re.search(r'"praveen.watch@example.com", "Praveen Kamineti", "member", "member"', seed), "the wearer's own login"
    assert re.search(r'"Sravani Perni", "member", "member"', seed), "Sravani Perni is family"
    assert '"self", "wearer"' in seed, "the wearer's own account is linked to the circle"
    assert re.search(r'"Sravani Perni", "family"', seed), "Sravani is in the circle as family"
    assert '"display_name": "Uday"' in seed, "Uday is the second person looked after"


def test_seeded_health_data_is_labelled_sample():
    """Seeded readings carry source "simulator" (the column's existing value for data no watch
    sent), the seeded alert is flagged sample, and the check-in questions say so. The screens
    turn the source and the flag into a "Sample reading" / "Sample alert" badge."""
    seed = SEED.read_text(encoding="utf-8")
    assert 'SAMPLE_SOURCE = "simulator"' in seed
    assert "source=SAMPLE_SOURCE" in seed, "every seeded report is recorded as sample"
    assert '"sample": True' in seed, "the seeded alert is flagged as sample"
    assert "A sample question about" in seed
    assert re.search(r"record_report\([^)]*\)\s*$", seed, re.M) is None or all(
        "source=SAMPLE_SOURCE" in line for line in seed.splitlines() if "record_report(" in line), "a seeded report without the sample source"
    # The badge exists on both screens, keyed on the same source and flag.
    dash = (ROOT / "dashboard" / "src" / "lib" / "view.ts").read_text(encoding="utf-8")
    mobile = (ROOT / "mobile" / "src" / "model" / "format.ts").read_text(encoding="utf-8")
    assert "'simulator'" in dash and "sample" in dash and "'simulator'" in mobile
    for screen in ("dashboard/src/app/people/[id]/page.tsx", "dashboard/src/components/AlertCard.tsx"):
        assert "Sample" in (ROOT / screen).read_text(encoding="utf-8"), screen
