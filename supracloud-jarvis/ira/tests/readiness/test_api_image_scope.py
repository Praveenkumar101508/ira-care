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


def test_the_inherited_assistant_is_out_of_the_image(reach):
    """Round 13: the care service runs its own scheduler (care/scheduler.py) and loads connector exports
    on first use, so the inherited assistant's agents, reasoning, tasks and worker are never imported
    by the image's entry points. Only memory/namespaces.py (constants the delegated-account check
    refuses) is still reached. Since D-146 the `voice` package ships: care/listen.py imports its WAV
    decoder and the shared model module (voice/whisper_model.py), never voice/stt.py, which reaches
    `reasoning`."""
    out = set(reach.unreachable())
    assert {"actions", "agents", "coding", "reasoning", "subagents", "tasks", "trust", "worker"} <= out
    voice = {m for m in reach.reachable() if m.split(".")[0] == "voice"}
    assert voice <= {"voice", "voice.audio_decode", "voice.language", "voice.whisper_engine", "voice.whisper_model"}, voice
    assert "voice.stt" not in voice and "reasoning" not in {m.split(".")[0] for m in reach.reachable()}
    memory = {m for m in reach.reachable() if m.split(".")[0] == "memory"}
    assert memory <= {"memory", "memory.namespaces"}


def test_a_lazy_export_counts_its_submodule_as_imported(reach, tmp_path):
    (tmp_path / "care").mkdir()
    (tmp_path / "care" / "__init__.py").write_text("")
    (tmp_path / "care" / "server.py").write_text("from pkg import thing\n")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text('_EXPORTS: dict[str, str] = {"thing": "pkg.inner", "other": "pkg.far"}\n')
    (tmp_path / "pkg" / "inner.py").write_text("from deep import x\n")
    (tmp_path / "pkg" / "far.py").write_text("")
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / "__init__.py").write_text("")
    got = reach.reachable(tmp_path, ("care.server",))
    assert {"pkg.inner", "deep"} <= got and "pkg.far" not in got
    (tmp_path / "care" / "server.py").write_text("import pkg\n")
    assert "pkg.far" in reach.reachable(tmp_path, ("care.server",))
