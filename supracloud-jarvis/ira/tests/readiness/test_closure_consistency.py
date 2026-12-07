"""The closure records of 6 December 2026 name the same conversation candidate, and the register agrees with them.

The audit found the served kernel pinning run 2 while the card said run 10, and the programme report saying every
pull request's CI passed while #221's provenance job had failed. These tests keep the candidate's identity in one place
(docs/ai/conversation/CANDIDATE.json) and make the progress documents and the register say the same thing about it.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CANDIDATE = json.loads((ROOT / "docs/ai/conversation/CANDIDATE.json").read_text())
REGISTER = json.loads((ROOT / "docs/progress/requirements.json").read_text())
BY_ID = {r["id"]: r for r in REGISTER["requirements"]}
RUN = CANDIDATE["run"]
SHA = CANDIDATE["adapter_sha256"]


def text(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_the_registers_f2_rows_cite_the_candidates_run_and_nothing_newer():
    refs = [e["ref"] for e in BY_ID["F2.h"]["evidence"]] + [e["ref"] for e in BY_ID["F2.i"]["evidence"]]
    assert any(f"run{RUN}" in r for r in refs), refs
    assert "docs/ai/conversation/CANDIDATE.json" in refs
    newer = {int(m) for r in refs for m in re.findall(r"_run(\d+)", r) if int(m) > RUN}
    assert not newer, f"the register cites a run the candidate manifest does not know: {newer}"
    for ref in refs:
        assert (ROOT / ref).exists(), ref


def test_f2h_is_accepted_on_the_gate_run_and_f2j_waits_for_f2i():
    h, i, j = BY_ID["F2.h"], BY_ID["F2.i"], BY_ID["F2.j"]
    assert h["state"] == "accepted" and f"Run {RUN}" in h["note"]
    assert i["state"] == "verified"              # both authorised jobs read back on 6 December 2026
    assert "SERVED_RESULT_RUN10.md" in i["note"] and "not met" in i["note"]
    assert j["state"] == "blocked_external" and "F2.i" in j["blocked_by"] and "I.j" in j["blocked_by"]
    assert "did not meet it in the served format" in j["blocked_by"]
    assert "stays in service" in j["blocked_by"]


def test_the_card_records_the_candidates_checksum_under_its_run_section():
    card = text("docs/ai/conversation/FINETUNE_CARD.md")
    section = CANDIDATE["card_section"]
    assert section in card
    body = card.split(section, 1)[1]
    nxt = re.search(r"\n## Run \d+", body)
    assert SHA in (body[:nxt.start()] if nxt else body)
    assert "## The candidate manifest (6 December 2026)" in card


def test_the_progress_documents_name_the_same_run():
    for rel in ("docs/progress/STAGE6_CLOSURE_2026-12-03.md", "docs/progress/PROGRAMME_REPORT_2026-12-03.md",
                "docs/trl/TRL_ASSESSMENT.md", "docs/progress/NEXT.md"):
        t = text(rel)
        assert re.search(rf"\b[Rr]un {RUN}\b", t), rel
    assert "REVIEW_PACK_EMERGENCY_INTELLIGENCE_2026-12-06.md" in text("docs/progress/NEXT.md")
    assert "REVIEW_PACK_EMERGENCY_INTELLIGENCE_2026-12-06.md" in text("docs/ai/review/README.md")


def test_the_programme_report_corrects_its_ci_claim_and_counts_results_separately():
    t = text("docs/progress/PROGRAMME_REPORT_2026-12-03.md")
    assert "## 12. Corrections and additions from the closure audit of 6 December 2026" in t
    assert "`dataset-provenance / Record the dataset's licence and checksums` **failed**" in t
    assert "passed, failed, skipped and cancelled separately" in t


def test_the_open_items_notes_say_what_f2_waits_for_now():
    notes = json.loads(text("docs/progress/open_items_notes.json"))
    assert "F2.i" not in notes                            # verified on 6 December: nothing is missing
    assert notes["F2.h"]["route_group"] == "a model evaluation, here"
    assert f"run {RUN}" in notes["F2.h"]["route"].lower()


def test_the_ledger_continuation_names_every_push_since_the_round_closed():
    t = text("docs/evidence/training/COMPUTE_LEDGER_2026-12-06.md")
    for needle in ("Run 9", "refused", "Run 10", "set S", "conversation_holdouts", "conversation_served", "30 hours"):
        assert needle in t, needle
    assert SHA[:8] in t
