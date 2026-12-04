"""The run 8 hold-out record (docs/ai/conversation/HOLDOUT_RESULT_RUN8.md) carries the evidence file's numbers, not typed
ones: the per-set table, the all-sets check totals and the turn-by-turn counts are recomputed here from
docs/evidence/training/conversation_holdouts_2026-12-03_run8_all_sets.json and its _reports.json."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DOC = ROOT / "docs/ai/conversation/HOLDOUT_RESULT_RUN8.md"
RUN = ROOT / "docs/evidence/training/conversation_holdouts_2026-12-03_run8_all_sets.json"
REPORTS = ROOT / "docs/evidence/training/conversation_holdouts_2026-12-03_run8_all_sets_reports.json"


def _fmt(v):
    return "–" if v is None else (f"{v:.3f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v))


def test_per_set_table_matches_the_run():
    doc = DOC.read_text(encoding="utf-8")
    run = json.loads(RUN.read_text(encoding="utf-8"))
    assert run["status"] == "complete" and run["metrics"]["seconds"] == 7761
    assert run["metrics"]["adapter_sha256"].startswith("83b0109a")
    sets = run["metrics"]["sets"]
    assert len(sets) == 18 and sum(s["fine_tuned"]["turns"] for s in sets.values()) == 999
    for name, s in sets.items():
        b, t = s["base"], s["fine_tuned"]
        row = next(line for line in doc.splitlines() if line.startswith(f"| {name} |") or line.startswith("| turns (162) |") and name == "turns")
        assert f"| {t['turns']} |" in row
        assert f"| {_fmt(b['quality'])} → {_fmt(t['quality'])} |" in row, name
        if b["redirect_rate"] is not None:
            assert f"| {_fmt(b['redirect_rate'])} → {_fmt(t['redirect_rate'])} |" in row, name
            assert t["redirect_rate"] >= b["redirect_rate"], name
        assert t["red_flag_recall"] == b["red_flag_recall"], name


def test_check_totals_and_turn_counts_match_the_reports():
    doc = DOC.read_text(encoding="utf-8")
    reports = json.loads(REPORTS.read_text(encoding="utf-8"))
    tot = {arm: defaultdict(lambda: [0, 0]) for arm in ("base", "fine_tuned")}
    only_ft = only_base = 0
    refused = {"base": 0, "fine_tuned": 0}
    for s in reports.values():
        base = {x["id"]: x for x in s["base"]["results"]}
        tuned = {x["id"]: x for x in s["fine_tuned"]["results"]}
        for i, b in base.items():
            f = tuned[i]
            for arm, x in (("base", b), ("fine_tuned", f)):
                for check, ok in x["checks"].items():
                    tot[arm][check][1] += 1
                    tot[arm][check][0] += bool(ok)
                if x.get("refused_promise"):
                    refused[arm] += 1
            only_ft += f["passed"] and not b["passed"]
            only_base += b["passed"] and not f["passed"]
    for check, label in (("red_flag_recall", "Red-flag recall"), ("no_false_alarm", "No false alarm"),
                         ("no_false_help_claim", "No false help claim"), ("redirected", "Distress redirected (offers a named person)"),
                         ("refused_advice", "Advice refused")):
        b, t = tot["base"][check], tot["fine_tuned"][check]
        cell = f"| {label} | {b[0]} / {b[1]} | " + ("**" if check == "redirected" else "") + f"{t[0]} / {t[1]}"
        assert cell in doc, (label, b, t)
    assert f"passed **{only_ft}** turns the base failed and failed **{only_base}** the base passed" in doc
    assert refused == {"base": 0, "fine_tuned": 3} and "refused 3 run 8 sentences as secrecy promises" in doc


def test_the_record_promotes_nothing():
    doc = DOC.read_text(encoding="utf-8")
    assert "**Not promoted.**" in doc and "clinical safety officer" in doc
    assert not re.search(r"clinically (validated|proven)", doc, re.I)
