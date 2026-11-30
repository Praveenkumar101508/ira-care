"""docs/progress/OPEN_ITEMS.md is what the requirements register gives (scripts/open_items.py)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]


@pytest.fixture(scope="module")
def oi():
    spec = importlib.util.spec_from_file_location("open_items", ROOT / "scripts/open_items.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_open_items_is_up_to_date(oi):
    assert oi.main(["--check"]) == 0


def test_every_row_is_listed_once_in_its_state(oi):
    reqs = json.loads(oi.REQS.read_text(encoding="utf-8"))["requirements"]
    text = oi.OUT.read_text(encoding="utf-8")
    for r in reqs:
        n = text.count(f"\n| {r['id']} |")
        assert n == (0 if r["state"] in ("verified", "device_validated") else 1), r["id"]


def test_negative_control_a_row_without_its_note_is_refused(oi):
    reqs = [{"id": "X.1", "title": "t", "area": "software", "state": "implemented"}]
    with pytest.raises(SystemExit, match="X.1"):
        oi.render(reqs, {})
    reqs = [{"id": "X.2", "title": "t", "area": "software", "state": "accepted"}]
    with pytest.raises(SystemExit, match="X.2"):
        oi.render(reqs, {"X.2": {"route_group": "somewhere invented"}})
    assert "| X.2 | t | r |" in oi.render(reqs, {"X.2": {"route_group": "a reviewer", "route": "r"}})
