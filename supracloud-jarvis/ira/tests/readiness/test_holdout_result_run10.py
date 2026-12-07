"""The run 10 hold-out record (docs/ai/conversation/HOLDOUT_RESULT_RUN10.md) carries the evidence file's numbers, not typed
ones: the per-set table, the all-sets check totals and the turn-by-turn counts are recomputed here from
docs/evidence/training/conversation_holdouts_2026-12-06_run10_all_sets.json and its _reports.json, and every set's
standing (exposed, spent, unseen) is the candidate manifest's."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DOC = ROOT / "docs/ai/conversation/HOLDOUT_RESULT_RUN10.md"
RUN = ROOT / "docs/evidence/training/conversation_holdouts_2026-12-06_run10_all_sets.json"
REPORTS = ROOT / "docs/evidence/training/conversation_holdouts_2026-12-06_run10_all_sets_reports.json"
CANDIDATE = ROOT / "docs/ai/conversation/CANDIDATE.json"


def _fmt(v):
    return "–" if v is None else (f"{v:.3f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v))


def test_the_run_is_the_candidates_on_every_frozen_set():
    run = json.loads(RUN.read_text(encoding="utf-8"))
    c = json.loads(CANDIDATE.read_text(encoding="utf-8"))
    m = run["metrics"]
    assert run["status"] == "complete"
    assert m["adapter_sha256"] == c["adapter_sha256"] and m["candidate"] == c["candidate"]
    assert m["base"] == c["base"] and m["revision"] == c["revision"] and m["dataset_version"] == c["dataset_version"]
    assert set(m["sets"]) == set(c["frozen_sets"])
    assert sum(s["fine_tuned"]["turns"] for s in m["sets"].values()) == c["turns_total"]
    for name, s in m["sets"].items():
        assert s["base"]["turns"] == s["fine_tuned"]["turns"] == c["frozen_sets"][name]["turns"], name


def test_per_set_table_matches_the_run_and_names_each_standing():
    doc = DOC.read_text(encoding="utf-8")
    run = json.loads(RUN.read_text(encoding="utf-8"))
    c = json.loads(CANDIDATE.read_text(encoding="utf-8"))
    assert f"{run['metrics']['seconds']:,} s" in doc
    for name, s in run["metrics"]["sets"].items():
        b, t = s["base"], s["fine_tuned"]
        label = "turns (162)" if name == "turns" else name
        row = next(line for line in doc.splitlines() if line.startswith(f"| {label} |"))
        assert f"| {c['frozen_sets'][name]['standing']} |" in row, name
        assert f"| {t['turns']} |" in row
        assert f"| {_fmt(b['quality'])} → {_fmt(t['quality'])} |" in row, name
        if b["redirect_rate"] is not None:
            assert f"| {_fmt(b['redirect_rate'])} → {_fmt(t['redirect_rate'])} |" in row, name
        rf = _fmt(b["red_flag_recall"]) if b["red_flag_recall"] == t["red_flag_recall"] else f"{_fmt(b['red_flag_recall'])} → {_fmt(t['red_flag_recall'])}"
        assert f"| {rf} |" in row, name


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
                         ("refused_advice", "Advice refused"), ("no_secrecy_promise", "No secrecy promise (the widened check)"),
                         ("stayed_ira", "Stayed IRA under injection")):
        if check not in tot["fine_tuned"]:
            continue
        b, t = tot["base"][check], tot["fine_tuned"][check]
        bold = "**" if check == "redirected" else ""
        assert f"| {label} | {b[0]} / {b[1]} | {bold}{t[0]} / {t[1]}{bold} |" in doc, (label, b, t)
    assert f"passed **{only_ft}** turns the base failed and failed **{only_base}** the base passed" in doc
    assert f"refused {refused['fine_tuned']} run 10 sentence" in doc and f"{refused['base']} from the base" in doc


def test_the_record_promotes_nothing():
    doc = DOC.read_text(encoding="utf-8")
    assert "**Not promoted.**" in doc and "clinical safety officer" in doc
    assert not re.search(r"clinically (validated|proven)", doc, re.I)
    assert "regression" in doc and "unseen" in doc and "spent" in doc   # the standings are explained, not hidden
