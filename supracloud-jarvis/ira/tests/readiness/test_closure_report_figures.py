"""The closure report of 6 December 2026 quotes the register's measures and the evidence files' figures, never typed ones."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
REPORT = ROOT / "docs/progress/CLOSURE_REPORT_2026-12-06.md"
spec = importlib.util.spec_from_file_location("completion_summary", ROOT / "scripts/completion_summary.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)


def test_the_seven_measures_in_the_report_are_the_registers():
    doc = REPORT.read_text(encoding="utf-8")
    reg = json.loads((ROOT / "docs/progress/requirements.json").read_text(encoding="utf-8"))
    m = cs.measures(reg["requirements"])
    for key, label, _member, _done in cs.MEASURES:
        v = m[key]
        assert f"| {label} | {v['numerator']} / {v['denominator']} |" in doc, (label, v)
    s = cs.summary(reg)
    assert f"{s['requirements']} requirements" in doc and f"version {s['requirements_version']}" in doc


def test_the_candidate_and_its_results_are_quoted_from_the_evidence():
    doc = REPORT.read_text(encoding="utf-8")
    c = json.loads((ROOT / "docs/ai/conversation/CANDIDATE.json").read_text())
    assert c["adapter_sha256"][:8] in doc and f"run {c['run']}" in doc
    for ref in re.findall(r"`(docs/evidence/training/conversation_(?:holdouts|served)_2026-12-0\d_run10[\w]*\.json)`", doc):
        assert (ROOT / ref).exists(), ref
        run = json.loads((ROOT / ref).read_text())
        assert run["metrics"]["adapter_sha256"] == c["adapter_sha256"], ref
        assert f"{run['metrics']['seconds']:,} s" in doc or f"{run['metrics']['seconds']} s" in doc, ref


def test_the_report_promotes_nothing_and_claims_no_validation():
    doc = REPORT.read_text(encoding="utf-8")
    assert not re.search(r"clinically (validated|proven)", doc, re.I) or "nothing is clinically validated" in doc
    assert "no model is promoted" in doc.lower() or "not promoted" in doc.lower()
    assert "passed" in doc and "failed" in doc and "skipped" in doc   # CI counted separately
