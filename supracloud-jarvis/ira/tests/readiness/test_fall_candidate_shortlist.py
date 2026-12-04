"""Section 2 of docs/evaluation/FALL_CANDIDATE_ROUND.md carries the shortlist evidence file's numbers, not typed ones:
every (candidate, setting, seed) row at the matched operating point, the seed-spread tables at both thresholds and the
verdict are recomputed here from docs/evidence/training/fall_candidates_2026-12-03_shortlist.json."""
from __future__ import annotations

import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DOC = ROOT / "docs/evaluation/FALL_CANDIDATE_ROUND.md"
EVIDENCE = ROOT / "docs/evidence/training/fall_candidates_2026-12-03_shortlist.json"
LEDGER = ROOT / "docs/evidence/training/COMPUTE_LEDGER_2026-12-03.md"

THRESHOLDS = {"matched": "at_matched_shipped_v3_threshold", "rule": "at_rule_matching_threshold"}


def _load():
    e = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    m = e["metrics"]
    return e, m, m["candidate_round"], m["reference_shipped_v3"]


def _passes(x, ref):
    w, u = x["weda_fall_young"], x["umafall_wrist"]
    no_loss = w["falls_caught"] >= ref["weda_fall_young"]["falls_caught"] and u["falls_caught"] >= ref["umafall_wrist"]["falls_caught"]
    fewer = (w["adl_recordings_with_alarm"] < ref["weda_fall_young"]["adl_recordings_with_alarm"]
             and u["adl_recordings_with_alarm"] < ref["umafall_wrist"]["adl_recordings_with_alarm"])
    return no_loss, fewer


def test_the_job_completed_and_is_what_section_two_describes():
    e, m, cr, ref = _load()
    doc = DOC.read_text(encoding="utf-8")
    assert e["status"] == "complete" and m["meta"]["seconds"] == 16769.6
    assert cr["seeds"] == ["s1", "s2", "s3", "s4", "s5"] and cr["experiments"] == ["B", "A"]
    assert set(cr["results"]) == {"cnn_gru", "multiscale"}
    assert "16,769.6 s" in doc and "20 trainings of 7 folds" in doc
    assert "_Pending at the time of writing" not in doc


def test_every_matched_row_and_the_reference_match_the_evidence():
    _, _, cr, ref = _load()
    section = DOC.read_text(encoding="utf-8").split("### 2.1")[1].split("Seed spread")[0]
    rows = {tuple(c.strip() for c in line.strip("|").split("|"))[:3]: [c.strip() for c in line.strip("|").split("|")]
            for line in section.splitlines() if line.startswith("| cnn_gru") or line.startswith("| multiscale")}
    assert len(rows) == 20
    rw, ru, ro = ref["weda_fall_young"], ref["umafall_wrist"], ref["weda_fall_older"]
    assert (f"| Shipped v3 (reference) | – | – | {rw['falls_caught']} / {rw['falls']} | {rw['adl_recordings_with_alarm']} / "
            f"{rw['adl_recordings']} | {ro['false_alarms_per_hour_older']:.1f} | {ru['falls_caught']} / {ru['falls']} | "
            f"{ru['adl_recordings_with_alarm']} / {ru['adl_recordings']} |") in section
    for cand, per_seed in cr["results"].items():
        for seed, per_exp in per_seed.items():
            for exp, r in per_exp.items():
                x = r[THRESHOLDS["matched"]]
                w, u, o = x["weda_fall_young"], x["umafall_wrist"], x["weda_fall_older_every_fold"]
                cells = rows[(cand, exp, seed)]
                assert cells[3:8] == [f"{w['falls_caught']} / {w['falls']}", f"{w['adl_recordings_with_alarm']} / {w['adl_recordings']}",
                                      f"{o['false_alarms_per_hour_older']:.1f}", f"{u['falls_caught']} / {u['falls']}",
                                      f"{u['adl_recordings_with_alarm']} / {u['adl_recordings']}"], (cand, exp, seed)
                no_loss, fewer = _passes(x, ref)
                assert cells[8].replace("*", "").startswith("yes" if no_loss else "no"), (cand, exp, seed)
                assert cells[9].startswith("yes" if fewer else "no"), (cand, exp, seed)
                assert cells[10] == ("passes" if no_loss and fewer else "fails"), (cand, exp, seed)
                assert not (no_loss and fewer), "a passing run would change the decision recorded in section 2"


def test_seed_spread_tables_match_the_evidence_at_both_thresholds():
    _, _, cr, ref = _load()
    doc = DOC.read_text(encoding="utf-8")
    for key, name in THRESHOLDS.items():
        for cand, per_seed in cr["results"].items():
            for exp in cr["experiments"]:
                xs = [per_seed[s][exp][name] for s in cr["seeds"]]
                cols = []
                for pick in (lambda x: x["weda_fall_young"]["falls_caught"], lambda x: x["weda_fall_young"]["adl_recordings_with_alarm"],
                             lambda x: x["umafall_wrist"]["falls_caught"], lambda x: x["umafall_wrist"]["adl_recordings_with_alarm"]):
                    v = [pick(x) for x in xs]
                    cols.append(f"{min(v)} – {max(v)}, {statistics.mean(v):.1f}")
                passing = sum(all(_passes(x, ref)) for x in xs)
                row = f"| {cand} | {exp} | " + " | ".join(cols) + f" | {passing} of 5 |"
                assert row in doc, (key, row)
                assert passing == 0


def test_rule_matching_threshold_sits_at_the_ceiling_on_every_fold():
    _, _, cr, _ = _load()
    folds = [f for per_seed in cr["results"].values() for per_exp in per_seed.values() for r in per_exp.values() for f in r["folds"]]
    assert len(folds) == 140 and {f["threshold"] for f in folds} == {0.95}
    matched = [f["threshold_matched_shipped_v3"] for f in folds]
    assert min(matched) == 0.05 and max(matched) == 0.95
    assert "0.95 ceiling on all 140 folds" in DOC.read_text(encoding="utf-8")


def test_the_round_is_closed_without_promotion_in_the_document_and_the_ledger():
    doc = DOC.read_text(encoding="utf-8")
    assert "the bounded round is closed. No candidate is promoted" in doc
    ledger = LEDGER.read_text(encoding="utf-8")
    row = next(line for line in ledger.splitlines() if line.startswith("| 5 |"))
    assert "| complete | 16,769.6 s |" in row and "Round closed; v3 stays." in row and row.rstrip().endswith("| 5 |")
    assert "Closed with 5 of the 10 job executions used" in ledger
