"""The API image leaves out what its entry points can never import (round 12, phase 6).

`.dockerignore` lists the top-level entries of supracloud-jarvis/ira that care.server, care.worker
and scripts.migrate never import, by a static over-approximation that follows every import, those
inside functions too (scripts/security/api_image_reach.py). These checks keep the two in step: a
reachable package is never left out, and nothing unreachable is shipped by mistake.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
PREFIX = "supracloud-jarvis/ira/"


@pytest.fixture(scope="module")
def reach():
    spec = importlib.util.spec_from_file_location("api_image_reach", ROOT / "scripts/security/api_image_reach.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def excluded() -> set[str]:
    lines = [l.strip() for l in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()]
    return {l[len(PREFIX):] for l in lines if l.startswith(PREFIX) and "*" not in l}


def test_every_unreachable_entry_is_left_out_and_nothing_reachable_is(reach):
    out = excluded()
    tops = {m.split(".")[0] for m in reach.reachable()}
    assert set(reach.unreachable()) <= out
    assert not {e.removesuffix(".py") for e in out} & tops
    # The data folder is read by path by reachable code, so it ships although it is never imported.
    assert "data" not in out and "data" in reach.KEPT_DATA
    # Tests, caches and the inherited assistant's documents are not shipped.
    assert {"tests", "docs"} <= out


def test_the_entry_points_are_the_ones_the_image_runs(reach):
    entry = (ROOT / "deploy/entrypoint.sh").read_text(encoding="utf-8")
    assert "uvicorn care.server:app" in entry and "python -m care.worker" in entry and "python -m scripts.migrate" in entry
    assert reach.ENTRY == ("care.server", "care.worker", "scripts.migrate")


def test_negative_control_a_new_import_of_an_excluded_package_is_seen(reach, tmp_path):
    (tmp_path / "care").mkdir()
    (tmp_path / "care" / "__init__.py").write_text("")
    (tmp_path / "care" / "server.py").write_text("def f():\n    from research.web import fetch\n")
    (tmp_path / "research").mkdir()
    (tmp_path / "research" / "__init__.py").write_text("")
    (tmp_path / "research" / "web.py").write_text("")
    (tmp_path / "skills").mkdir()
    (tmp_path / "skills" / "__init__.py").write_text("")
    assert reach.unreachable(tmp_path, ("care.server",)) == ["skills"]
