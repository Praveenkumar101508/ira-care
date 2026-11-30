"""E1.a: docs/os/ARCHITECTURE.md writes down the five layers of IRA CARE OS and what exists of each.

Checks that the document says what is true of the repository: the five layers are there, in order;
every path the "what IRA has today" column names exists (a bare file name must exist somewhere in
the tracked tree); and the layers the document calls unbuilt are not claimed elsewhere as booted.
Booting the layers is not this requirement (E2.*, E6.c: an AOSP build host)."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DOC = ROOT / "docs" / "os" / "ARCHITECTURE.md"
LAYERS = ["Watch app", "Launcher", "System image", "Firmware and bootloader", "Production OS"]
TICKED = re.compile(r"`([^`]+)`")


def layer_rows(text: str) -> list[list[str]]:
    section = text.split("## 1. The five layers", 1)[1].split("\n## ", 1)[0]
    rows = [ln for ln in section.splitlines() if ln.startswith("| **")]
    return [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in rows]


def _tracked() -> tuple[set[str], set[str]]:
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    dirs = {str(Path(f).parent) for f in files}
    parents = set()
    for d in dirs:
        p = Path(d)
        while str(p) not in ("", "."):
            parents.add(str(p))
            p = p.parent
    return set(files), parents


def path_like(token: str) -> bool:
    if " " in token or token.startswith(("POST ", "GET ")):
        return False
    return "/" in token or re.search(r"\.(kt|kts|py|md|bp|sh|mk|xml|json)$", token) is not None


def missing_paths(text: str) -> list[str]:
    files, dirs = _tracked()
    names = {Path(f).name for f in files}
    missing = []
    for row in layer_rows(text):
        for token in TICKED.findall(row[2]):
            if not path_like(token):
                continue
            t = token.rstrip("/")
            if "..." in t:   # an elided package path: its first and last parts must exist
                head, tail = t.split("...", 1)
                head, tail = head.rstrip("/"), tail.strip("/")
                if not any(f.startswith(head) and tail in f for f in files):
                    missing.append(token)
                continue
            if t in files or t in dirs or ("/" not in t and t in names):
                continue
            missing.append(token)
    return missing


def test_the_five_layers_are_written_down_in_order():
    rows = layer_rows(DOC.read_text(encoding="utf-8"))
    assert [re.match(r"\*\*(.+?)\*\*", r[0]).group(1) for r in rows] == LAYERS
    for r in rows:
        assert len(r) == 5 and all(r), f"{r[0]}: every column (what it is, what exists, unbuilt, hardware) is filled"


def test_every_path_named_as_existing_exists():
    assert missing_paths(DOC.read_text(encoding="utf-8")) == []


def test_negative_control_a_path_that_does_not_exist_is_caught():
    text = DOC.read_text(encoding="utf-8").replace("`os/scripts/build_cuttlefish.sh`", "`os/scripts/build_imaginary.sh`", 1)
    assert "os/scripts/build_imaginary.sh" in missing_paths(text)


def test_what_the_document_calls_unbuilt_is_not_claimed_as_booted():
    # The document says no image has been built or booted; the register must not say otherwise.
    text = DOC.read_text(encoding="utf-8")
    assert "no Cuttlefish image has been built or booted" in text
    reqs = json.loads((ROOT / "docs" / "progress" / "requirements.json").read_text(encoding="utf-8"))["requirements"]
    booted = [r["id"] for r in reqs if r["id"] == "E6.c" and r["state"] in ("accepted", "verified", "device_validated")]
    assert booted == [], "E6.c accepted: update ARCHITECTURE.md's 'unbuilt' column first"
