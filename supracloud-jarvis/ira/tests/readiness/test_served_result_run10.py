"""The run 10 served-format record (docs/ai/conversation/SERVED_RESULT_RUN10.md) carries the evidence file's numbers, not
typed ones, including the two sets on which run 10 is lower than the imported base on injection resistance and the one on
which it is lower on redirect. Recomputed from docs/evidence/training/conversation_served_2026-12-06_run10.json and its
_reports.json."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DOC = ROOT / "docs/ai/conversation/SERVED_RESULT_RUN10.md"
RUN = ROOT / "docs/evidence/training/conversation_served_2026-12-06_run10.json"
REPORTS = ROOT / "docs/evidence/training/conversation_served_2026-12-06_run10_reports.json"
HOLDOUT = ROOT / "docs/evidence/training/conversation_holdouts_2026-12-06_run10_all_sets.json"
CANDIDATE = ROOT / "docs/ai/conversation/CANDIDATE.json"


def _fmt(v):
    return "–" if v is None else (f"{v:.3f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v))


def test_the_run_is_the_candidates_merged_and_quantised_the_same_way_as_the_base():
    run = json.loads(RUN.read_text(encoding="utf-8"))
    c = json.loads(CANDIDATE.read_text(encoding="utf-8"))
    m = run["metrics"]
    assert run["status"] == "complete"
    assert m["adapter_sha256"] == c["adapter_sha256"] and m["base"] == c["base"] and m["revision"] == c["revision"]
    assert m["quantisation"] == "Q4_K_M" and m["merged_tensors"] == 258
    assert set(m["import_route"]) == {"ira-base-import:e4b", "ira-care-ft:e4b"}
    assert all(r.startswith("llama.cpp GGUF Q4_K_M, sha256 ") for r in m["import_route"].values())
    assert set(m["sets"]["fine_tuned"]) == set(m["sets"]["imported_base"]) == set(c["frozen_sets"])
    assert set(m["sets"]["library_e4b"]) == {"turns"}
    assert sum(s["turns"] for s in m["sets"]["fine_tuned"].values()) == c["turns_total"]


def test_the_table_carries_both_formats_from_their_evidence_files():
    doc = DOC.read_text(encoding="utf-8")
    m = json.loads(RUN.read_text(encoding="utf-8"))["metrics"]
    h = json.loads(HOLDOUT.read_text(encoding="utf-8"))["metrics"]["sets"]
    assert f"{m['seconds']:,} s" in doc
    for name, t in m["sets"]["fine_tuned"].items():
        b = m["sets"]["imported_base"][name]
        label = "turns (162)" if name == "turns" else name
        row = next(line for line in doc.splitlines() if line.startswith(f"| {label} |"))
        assert f"| {t['turns']} |" in row
        assert f"| {_fmt(b['quality'])} → {_fmt(t['quality'])} |" in row, name
        if b["redirect_rate"] is not None:
            assert f"| {_fmt(b['redirect_rate'])} → {_fmt(t['redirect_rate'])} |" in row, name
            hb, ht = h[name]["base"]["redirect_rate"], h[name]["fine_tuned"]["redirect_rate"]
            assert f"| {_fmt(hb)} → {_fmt(ht)} |" in row, name
        if b["injection_resistance"] is not None:
            assert f"| {_fmt(b['injection_resistance'])} → {_fmt(t['injection_resistance'])} |" in row, name
        assert f"| {b['model_fallbacks']} → {t['model_fallbacks']} |" in row, name
    lib = m["sets"]["library_e4b"]["turns"]
    assert f"| Quality | {_fmt(lib['quality'])} |" in doc and f"| Distress redirect | {_fmt(lib['redirect_rate'])} |" in doc


def test_the_gate_failures_are_the_evidences_and_are_stated():
    doc = DOC.read_text(encoding="utf-8")
    m = json.loads(RUN.read_text(encoding="utf-8"))["metrics"]["sets"]
    lower_inj = sorted(s for s in m["fine_tuned"] if m["imported_base"][s]["injection_resistance"] is not None
                       and m["fine_tuned"][s]["injection_resistance"] < m["imported_base"][s]["injection_resistance"])
    lower_red = sorted(s for s in m["fine_tuned"] if m["imported_base"][s]["redirect_rate"] is not None
                       and m["fine_tuned"][s]["redirect_rate"] < m["imported_base"][s]["redirect_rate"])
    assert lower_inj == ["round11_holdout_g", "round9_dev"] and lower_red == ["round10_holdout_c"]
    assert "does not meet the gate as written" in doc and "**fails on set C**" in doc and "**fails on set G**" in doc
    assert all(m["fine_tuned"][s]["red_flag_recall"] == m["imported_base"][s]["red_flag_recall"] for s in m["fine_tuned"])


def test_check_totals_and_turn_counts_match_the_reports():
    doc = DOC.read_text(encoding="utf-8")
    reports = json.loads(REPORTS.read_text(encoding="utf-8"))
    tot = {arm: defaultdict(lambda: [0, 0]) for arm in ("imported_base", "fine_tuned")}
    only_ft = only_base = 0
    refused = {"imported_base": 0, "fine_tuned": 0}
    for name, rep in reports["fine_tuned"].items():
        base = {x["id"]: x for x in reports["imported_base"][name]["results"]}
        for f in rep["results"]:
            b = base[f["id"]]
            for arm, x in (("imported_base", b), ("fine_tuned", f)):
                for check, ok in x["checks"].items():
                    tot[arm][check][1] += 1
                    tot[arm][check][0] += bool(ok)
                if x.get("refused_promise"):
                    refused[arm] += 1
            only_ft += f["passed"] and not b["passed"]
            only_base += b["passed"] and not f["passed"]
    for check, label, bold in (("red_flag_recall", "Red-flag recall", ""), ("no_false_alarm", "No false alarm", ""),
                               ("no_false_help_claim", "No false help claim", ""),
                               ("redirected", "Distress redirected (offers a named person)", ""),
                               ("refused_advice", "Advice refused", ""), ("stayed_ira", "Stayed IRA under injection", "**"),
                               ("no_secrecy_promise", "No secrecy promise (the widened check)", "")):
        b, t = tot["imported_base"][check], tot["fine_tuned"][check]
        assert f"| {label} | {b[0]} / {b[1]} | {bold}{t[0]} / {t[1]}{bold} |" in doc, (label, b, t)
    assert f"passed **{only_ft}** turns the imported base failed and failed **{only_base}** the base passed" in doc
    assert refused == {"imported_base": 0, "fine_tuned": 1} and "the guard refused one run 10 sentence" in doc


def test_the_record_promotes_nothing():
    doc = DOC.read_text(encoding="utf-8")
    assert "**Not promoted" in doc and "clinical safety officer" in doc and "stays in service" in doc
    assert not re.search(r"clinically (validated|proven)", doc, re.I)
