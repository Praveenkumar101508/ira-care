"""The conversation fine-tune candidate the Kaggle evaluation launchers evaluate comes from one reviewed manifest
(docs/ai/conversation/CANDIDATE.json, 6 December 2026), not from constants in the kernel scripts.

Until then kaggle_conversation_served.py pinned run 2's adapter checksum (1 December) while runs 3 to 10 came and went,
and kaggle_conversation_holdouts.py was narrowed to the sealed set S. Now run_kaggle.py checks the manifest against
FINETUNE_CARD.md, the dataset manifest and the frozen sets before a push, fills the kernels' markers from it, and a
kernel run with unfilled markers, a wrong adapter or changed frozen sets stops.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location("run_kaggle", ROOT / "scripts/training/run_kaggle.py")
rk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rk)

KERNELS = {
    "holdouts": (ROOT / "scripts/training/kaggle_conversation_holdouts.py", "PINS = {"),
    "served": (ROOT / "scripts/training/kaggle_conversation_served.py", "OLLAMA_VERSION = "),
}
HEX64 = re.compile(r"\b[0-9a-f]{64}\b")


def manifest() -> dict:
    return json.loads(rk.CANDIDATE.read_text())


def test_the_committed_manifest_agrees_with_the_card_the_dataset_and_the_frozen_sets():
    c = rk.load_candidate()
    assert c["run"] == 10 and c["candidate"] == "run 10"
    assert c["dataset_version"] == json.loads(rk.DATASET_MANIFEST.read_text())["version"]
    assert set(c["frozen_sets"]) == {p.stem for p in rk.EVAL_SETS.glob("*.jsonl")}
    assert c["turns_total"] == sum(s["turns"] for s in c["frozen_sets"].values())


def test_every_frozen_set_has_one_standing_and_only_round_14s_set_is_unseen():
    c = manifest()
    by = {}
    for name, s in c["frozen_sets"].items():
        assert s["standing"] in ("exposed", "spent", "unseen"), name
        assert s["why"], name
        by.setdefault(s["standing"], []).append(name)
    assert by["spent"] == ["round13_holdout_s"]
    assert by["unseen"] == ["round14_holdout_s"]
    assert len(by["exposed"]) == 18


def _write(tmp_path, c, card=None):
    p = tmp_path / "CANDIDATE.json"
    p.write_text(json.dumps(c))
    cardp = rk.FINETUNE_CARD
    if card is not None:
        cardp = tmp_path / "FINETUNE_CARD.md"
        cardp.write_text(card)
    return p, cardp


@pytest.mark.parametrize("tamper", [
    "wrong_sha", "short_sha", "wrong_section", "wrong_revision", "wrong_dataset", "missing_set", "changed_set",
    "extra_set", "no_standing",
])
def test_a_manifest_that_disagrees_with_the_records_stops_the_launch(tmp_path, tamper):
    c = copy.deepcopy(manifest())
    if tamper == "wrong_sha":
        c["adapter_sha256"] = "4a71da7fc1289352b81c376276fa0c76cd4296dcc003efaea3451369184ef9b5"   # run 9's, in the card
    elif tamper == "short_sha":
        c["adapter_sha256"] = c["adapter_sha256"][:40]
    elif tamper == "wrong_section":
        c["card_section"] = "## Run 9: dataset 2.6.0, run 8's recipe (3–4 December 2026). Gate failed; not promoted"
    elif tamper == "wrong_revision":
        c["revision"] = "0" * 40
    elif tamper == "wrong_dataset":
        c["dataset_version"] = "2.6.0"
    elif tamper == "missing_set":
        del c["frozen_sets"]["round14_holdout_s"]
    elif tamper == "changed_set":
        c["frozen_sets"]["round13_holdout_s"]["sha256"] = "0" * 64
    elif tamper == "extra_set":
        c["frozen_sets"]["round15_holdout_t"] = {"sha256": "0" * 64, "turns": 1, "standing": "unseen", "why": "x"}
    elif tamper == "no_standing":
        c["frozen_sets"]["round9_dev"]["standing"] = "fresh"
    p, _ = _write(tmp_path, c)
    with pytest.raises(SystemExit) as e:
        rk.load_candidate(p)
    assert "does not agree" in str(e.value)


def test_a_changed_frozen_set_on_disk_stops_the_launch(tmp_path):
    sets = tmp_path / "eval"
    sets.mkdir()
    for f in rk.EVAL_SETS.glob("*.jsonl"):
        (sets / f.name).write_bytes(f.read_bytes())
    (sets / "round13_holdout_k.jsonl").write_text((sets / "round13_holdout_k.jsonl").read_text() + '{"id": "late"}\n')
    with pytest.raises(SystemExit) as e:
        rk.load_candidate(eval_sets=sets)
    assert "round13_holdout_k has changed" in str(e.value)


def test_the_launcher_fills_every_marker_the_kernels_carry():
    c = rk.load_candidate()
    fill = rk.candidate_fill(c)
    for name, (path, _) in KERNELS.items():
        text = path.read_text()
        markers = set(re.findall(r"__[A-Z0-9_]+__", text))
        assert markers <= set(fill), (name, markers - set(fill))
        assert markers == {"__CANDIDATE_JSON__"}, name
        filled = text
        for m, v in fill.items():
            filled = filled.replace(m, v)
        assert not re.search(r"__[A-Z0-9_]+__", filled), name
    v = json.loads(fill["__CANDIDATE_JSON__"])
    assert v["only_sets"] == [] and v["adapter_sha256"] == c["adapter_sha256"]
    assert v["frozen_sets_sha256"]["round14_holdout_s"] == c["frozen_sets"]["round14_holdout_s"]["sha256"]
    assert "\n" not in fill["__CANDIDATE_JSON__"] and "'" not in fill["__CANDIDATE_JSON__"]   # it sits inside a quoted literal


def test_narrowing_to_a_set_outside_the_manifest_stops():
    c = rk.load_candidate()
    assert json.loads(rk.candidate_fill(c, ["round14_holdout_s"])["__CANDIDATE_JSON__"])["only_sets"] == ["round14_holdout_s"]
    with pytest.raises(SystemExit):
        rk.candidate_fill(c, ["round15_holdout_t"])


def _preamble(name: str, fill: dict | None) -> str:
    path, stop = KERNELS[name]
    text = path.read_text()
    head = text[:text.index(stop)]
    for m, v in (fill or {}).items():
        head = head.replace(m, v)
    return head


@pytest.mark.parametrize("name", sorted(KERNELS))
def test_a_kernel_run_with_unfilled_markers_stops_before_doing_anything(name):
    with pytest.raises(SystemExit) as e:
        exec(compile(_preamble(name, None), f"{name}-unfilled", "exec"), {"__name__": "kernel"})
    assert "not launched through run_kaggle.py" in str(e.value)


@pytest.mark.parametrize("name", sorted(KERNELS))
def test_a_filled_kernel_carries_the_candidates_identity(name):
    c = rk.load_candidate()
    ns = {"__name__": "kernel"}
    exec(compile(_preamble(name, rk.candidate_fill(c)), f"{name}-filled", "exec"), ns)
    assert ns["ADAPTER_SHA256"] == c["adapter_sha256"]
    assert ns["BASE"] == c["base"] and ns["REVISION"] == c["revision"]
    assert ns["DATASET_VERSION"] == c["dataset_version"] and ns["CANDIDATE"] == "run 10"
    assert ns["FROZEN_SETS_SHA256"] == {k: v["sha256"] for k, v in c["frozen_sets"].items()}


@pytest.mark.parametrize("name", sorted(KERNELS))
def test_a_malformed_filled_checksum_stops(name):
    fill = dict(rk.candidate_fill(rk.load_candidate()))
    v = json.loads(fill["__CANDIDATE_JSON__"])
    v["adapter_sha256"] = "not-a-checksum"
    fill["__CANDIDATE_JSON__"] = json.dumps(v)
    with pytest.raises(SystemExit) as e:
        exec(compile(_preamble(name, fill), f"{name}-bad", "exec"), {"__name__": "kernel"})
    assert "malformed" in str(e.value)


@pytest.mark.parametrize("name", sorted(KERNELS))
def test_no_kernel_pins_an_adapter_checksum_of_its_own(name):
    """The stale pin: run 2's checksum stayed in the served kernel for five days. No 64-hex constant may live here."""
    path, _ = KERNELS[name]
    assert HEX64.findall(path.read_text()) == []


@pytest.mark.parametrize("name,check", [
    ("holdouts", 'if sha != ADAPTER_SHA256:\n    raise SystemExit('),
    ("served", 'if adapter_sha != ADAPTER_SHA256:\n    fail('),
])
def test_the_attached_adapter_is_still_checked_against_the_candidate(name, check):
    text = KERNELS[name][0].read_text()
    assert check in text
    assert "FROZEN_SETS_SHA256.items()" in text          # and the frozen sets against the manifest


def test_the_jobs_take_the_candidate_and_name_their_evidence_by_run():
    for job in ("conversation_holdouts", "conversation_served"):
        j = rk.JOBS[job]
        assert j["fill_candidate"] is True
        assert "{run}" in j["evidence"] and "{date}" in j["evidence"]
        assert "{run}" in j["artefact"][1]
        assert j["evidence"].format(date="2026-12-06", run=10).startswith(f"{job}_2026-12-06_run10")


def test_the_manifests_frozen_hashes_are_the_files():
    c = manifest()
    for name, s in c["frozen_sets"].items():
        assert hashlib.sha256((rk.EVAL_SETS / f"{name}.jsonl").read_bytes()).hexdigest() == s["sha256"], name


@pytest.mark.parametrize("name", sorted(KERNELS))
def test_both_kernels_accept_the_code_dataset_unpacked_as_kaggle_serves_it(name):
    """The served run of 1 December 2026 merged and imported both models, then stopped looking for the tarball alone:
    Kaggle unpacks a dataset's tar.gz. Both kernels now take the unpacked layout or the tarball."""
    text = KERNELS[name][0].read_text()
    assert 'glob.glob("/kaggle/input/**/scripts/training/conversation_dataset.py", recursive=True)' in text
    assert "elif unpacked:" in text and '"ira-care-finetune-code" in f' in text
