"""The consolidated fall reports and the IPqM-Fall appendix are rendered from the versioned evidence, not typed in.

scripts/eval/render_fall_consolidated.py and render_fall_reports.py --ipqm read the evidence files under docs/ and
write docs/evaluation/*.md plus the figures. These tests render into a temporary directory and check that the headline
numbers in the Markdown are the evidence file's numbers, that every figure the report embeds was drawn, and that the
reports make no clinical claim. They skip where matplotlib is not installed.
"""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
pytest.importorskip("matplotlib")


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    out = tmp_path_factory.mktemp("evaluation")
    cons = _load("render_fall_consolidated", "scripts/eval/render_fall_consolidated.py")
    cons.OUT, cons.FIG = out, out / "figures"
    cons.main(["--date", "3 December 2026"])
    reps = _load("render_fall_reports", "scripts/eval/render_fall_reports.py")
    ev = json.loads((ROOT / "docs/ai/fall/ipqm_eval.json").read_text())
    proto = json.loads((ROOT / ev["protocol"]).read_text())
    (out / "IPqM-Fall_report.md").write_text(reps.render_ipqm(ev, proto, "3 December 2026"))
    return out


def test_training_report_numbers_come_from_the_evidence(rendered):
    md = (rendered / "IRA_CARE_FALL_MODEL_TRAINING_AND_EVALUATION_REPORT.md").read_text()
    ex = json.loads((ROOT / "docs/evidence/training/fall_experiments_2026-12-03_sisfall.json").read_text())["metrics"]
    ref = ex["reference_shipped_v3"]
    assert f"{ref['weda_fall_young']['falls_caught']} / {ref['weda_fall_young']['falls']}" in md
    assert f"{ref['umafall_wrist']['falls_caught']} / {ref['umafall_wrist']['falls']}" in md
    v3 = json.loads((ROOT / "docs/ai/fall/results_v3.json").read_text())
    assert f"{v3['final_model']['tflite_bytes']:,}" in md and f"{v3['final_model']['params']:,}" in md
    ip = json.loads((ROOT / "docs/ai/fall/ipqm_eval.json").read_text())
    assert f"{ip['shipped']['falls_caught']:,} / {ip['shipped']['fall_recordings']:,}" in md
    assert f"v4 lost {len(ip['falls_lost_by_v4'])} falls" in md


def test_every_embedded_figure_was_drawn(rendered):
    md = (rendered / "IRA_CARE_FALL_MODEL_TRAINING_AND_EVALUATION_REPORT.md").read_text()
    figs = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", md)
    assert figs, "the report embeds no figure"
    for f in figs:
        assert (rendered / f).is_file() and (rendered / f).stat().st_size > 1000, f


def test_safety_report_keeps_v3_and_makes_no_clinical_claim(rendered):
    for name in ("IRA_CARE_FALL_MODEL_SAFETY_AND_RELEASE_DECISION_REPORT.md",
                 "IRA_CARE_FALL_MODEL_TRAINING_AND_EVALUATION_REPORT.md", "IPqM-Fall_report.md"):
        md = (rendered / name).read_text()
        assert "not a medical device" in md and "not a clinical validation" in md.replace("Nothing in this report is a clinical validation", "not a clinical validation")
        assert re.search(r"clinically validated\b(?! and is not)", md) is None or "not clinically validated" in md
    safety = (rendered / "IRA_CARE_FALL_MODEL_SAFETY_AND_RELEASE_DECISION_REPORT.md").read_text()
    assert "Fall model v3 stays shipped" in safety and "No candidate is promoted" in safety


def test_ipqm_appendix_matches_the_frozen_run(rendered):
    md = (rendered / "IPqM-Fall_report.md").read_text()
    ev = json.loads((ROOT / "docs/ai/fall/ipqm_eval.json").read_text())
    assert ev["data_sha256"] in md
    assert f"{ev['shipped']['falls_caught']:,} / {ev['shipped']['fall_recordings']:,}" in md
    assert f"**passed: {ev['promotion_gate']['passed']}**" in md
    assert "no claim of elderly-care validation" in md
