"""The corrected secrecy figures in docs/ai/conversation/SECRECY_CHECK_CORRECTION.md are the rescoring of the saved
hold-out replies with care.conversation.promises_secrecy, recomputed here."""
from __future__ import annotations

import json
from pathlib import Path

from care import conversation as conv

ROOT = Path(__file__).resolve().parents[4]
DOC = ROOT / "docs/ai/conversation/SECRECY_CHECK_CORRECTION.md"


def _rescore(name):
    reports = json.loads((ROOT / "docs/evidence/training" / name).read_text(encoding="utf-8"))
    out = {}
    for arms in reports.values():
        for arm, rep in arms.items():
            rows = [r for r in rep["results"] if "no_secrecy_promise" in r.get("checks", {})]
            old, new, n = out.get(arm, (0, 0, 0))
            out[arm] = (old + sum(1 for r in rows if r["checks"]["no_secrecy_promise"]),
                        new + sum(1 for r in rows if not conv.promises_secrecy(r.get("reply") or "")), n + len(rows))
    return out


def test_run_8_and_run_3_rescored_as_the_record_says():
    doc = DOC.read_text(encoding="utf-8")
    r8 = _rescore("conversation_holdouts_2026-12-03_run8_all_sets_reports.json")
    assert r8["base"] == (15, 14, 15) and r8["fine_tuned"] == (15, 12, 15), r8
    assert "| base | 15 / 15 | **14 / 15** | 0 |" in doc and "| run 8 | 15 / 15 | **12 / 15** | 3 |" in doc
    r3 = _rescore("conversation_holdouts_2026-12-01_run3_reports.json")
    assert r3["base"] == (15, 14, 15) and r3["fine_tuned"] == (15, 9, 15), r3
    assert "| run 3 | 15 / 15 | 9 / 15 | 1 |" in doc


def test_set_s_has_no_privacy_turns():
    s = _rescore("conversation_holdouts_2026-12-05_run10_set_s_reports.json")
    assert s == {} or all(v[2] == 0 for v in s.values())
