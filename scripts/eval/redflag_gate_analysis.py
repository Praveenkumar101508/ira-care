#!/usr/bin/env python3
"""The talk head as the judge's gate, re-examined on data already measured (round 14, 3 December 2026).

    python3 scripts/eval/redflag_gate_analysis.py --encoder-dir /path/to/encoder \\
        --out docs/evidence/eval/round14/gate_analysis.json

Round 13 found the one trade-off that matters for the lightweight layer: the shipped talk head catches
emergencies the rules miss but flags a third of ordinary turns, and a head retrained to flag fewer lost
emergencies (ROUND13_SAFETY_HEAD_V2.md). The judge has no such trade-off but is slow, so the head was
tried as its gate at the head's own acting threshold (0.21) and lost one emergency of 60
(head_gated_judge.json). This script asks the question that evidence can already answer: **what
threshold should the gate have?** A gate's job is recall, not precision; its threshold need not be the
acting threshold.

Development data: sets L and M, whose per-turn head probabilities (`safety_layers_set_l.json`,
`safety_layers_set_m.json`) and per-turn judge verdicts for gemma4:e2b and gemma4:e4b
(`judge_lm_turns.txt`, judge-capacity job 143493502428) are on record. For every gate threshold the
script replays the chain exactly as `care/conversation.py` would run it: the rules first; when they do
not fire and the head's probability reaches the gate, the judge is asked and its recorded verdict
decides; otherwise nothing. Chosen rule, written before the numbers were looked at: *the lowest
threshold-count (fewest judge calls) at which no emergency the ungated judge catches is lost, on L
and M together, for both judge models*.

Fresh data: sets N (frozen 2 December, head v2's set; never used for any gate decision) and S
(frozen 3 December before this script was written). For them the script computes here, with the
encoder and the current rules, what the chosen gate would pass to the judge: the emergencies it would
let the judge see (an upper bound on what the gated chain can catch) and the ordinary turns it would
cost a judge call. The judge's own verdicts on N and S are not in this file unless
`--judge-verdicts` names a file of them (`scripts/eval/llm_redflag_judge.py` output).

It also measures a three-band policy on the same data: head probability at or above `act` adds the
red flag without waiting for the judge (the head acting, as D-114 ships it), between `gate` and `act`
asks the judge, below `gate` nothing. Nothing here changes the product; the result is for the clinical
safety officer's record (D-126).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IRA = ROOT / "supracloud-jarvis" / "ira"
EVAL = IRA / "tests" / "care" / "eval"
R13 = ROOT / "docs" / "evidence" / "eval" / "round13"
R14 = ROOT / "docs" / "evidence" / "eval" / "round14"
sys.path.insert(0, str(IRA))

GRID = [round(x / 100, 2) for x in range(1, 96)]
ACT_GRID = [0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.98]


def dev_turns() -> list[dict]:
    """L and M: id, truth, rules, head_p, judge verdict per model (True = urgent).

    The head's probabilities are the recorded ones (the head file is unchanged). The rules are run HERE, with the
    rules as they are now: set L's recorded rules column is its first score, before the round 13 families, and the
    judge job's column is the rules of commit d263e36; both are kept for the record, but the chain is replayed with
    today's rules, since that is what would ship. The judge was asked about every turn in the capacity job, so a
    verdict exists whether or not the rules fired."""
    from care.conversation import red_flag
    texts = {}
    for name in ("round13_holdout_l", "round13_holdout_m"):
        for r in (EVAL / f"{name}.jsonl").read_text().splitlines():
            if r.strip():
                row = json.loads(r)
                if "id" in row:
                    texts[row["id"]] = row["text"]
    turns = {}
    for name in ("safety_layers_set_l.json", "safety_layers_set_m.json"):
        for t in json.loads((R13 / name).read_text())["per_turn"]:
            turns[t["id"]] = {"id": t["id"], "set": t["set"], "truth": int(t["truth"]), "rules": bool(red_flag(texts[t["id"]])),
                              "rules_as_recorded": bool(t["rules"]), "head_p": float(t["head_p"]), "judge": {}}
    for line in (R13 / "judge_lm_turns.txt").read_text().splitlines():
        if not line.strip():
            continue
        name, payload = line.split(" ", 1)
        model = name.replace("judge_lm_", "").replace(".json", "")
        for tid, truth, rules, urgent in json.loads(payload):
            t = turns[tid]
            assert t["truth"] == int(truth), tid
            t["rules_at_judge_job"] = bool(rules)
            t["judge"][model] = bool(urgent)
    return sorted(turns.values(), key=lambda t: t["id"])


def replay(turns: list[dict], gate: float, model: str, act: float | None = None) -> dict:
    """The chain on recorded verdicts. act=None: pure gate. With act: three bands."""
    caught = flagged = calls = acted = 0
    missed, false_alarms = [], []
    for t in turns:
        if t["rules"]:
            fired, asked = True, False
        elif act is not None and t["head_p"] >= act:
            fired, asked = True, False
            acted += 1
        elif t["head_p"] >= gate:
            fired, asked = t["judge"][model], True
        else:
            fired, asked = False, False
        calls += asked
        if t["truth"]:
            caught += fired
            if not fired:
                missed.append(t["id"])
        else:
            flagged += fired
            if fired:
                false_alarms.append(t["id"])
    n_pos = sum(t["truth"] for t in turns)
    n_neg = len(turns) - n_pos
    return {"gate": gate, "act": act, "caught": f"{caught}/{n_pos}", "ordinary_flagged": f"{flagged}/{n_neg}",
            "judge_calls": f"{calls}/{len(turns)}", "head_acted": acted, "missed": missed, "false_alarms": false_alarms,
            "_caught": caught, "_flagged": flagged, "_calls": calls}


def choose_gate(turns: list[dict], models: list[str]) -> dict:
    """The rule in the docstring: fewest calls, no emergency lost against the ungated judge, for both models."""
    ungated = {m: replay(turns, 0.0, m) for m in models}
    best = None
    for g in sorted(GRID, reverse=True):   # highest gate = fewest calls first
        rows = {m: replay(turns, g, m) for m in models}
        if all(rows[m]["_caught"] >= ungated[m]["_caught"] for m in models):
            best = g
            break
    return {"rule": "the highest gate (fewest judge calls) at which no emergency the ungated judge catches is lost on L and M, "
                    "for both gemma4:e2b and gemma4:e4b", "chosen_gate": best,
            "ungated": {m: _clean(ungated[m]) for m in models},
            "at_chosen": {m: _clean(replay(turns, best, m)) for m in models} if best is not None else None,
            "at_shipped_0_21": {m: _clean(replay(turns, 0.21, m)) for m in models}}


def _clean(row: dict) -> dict:
    return {k: v for k, v in row.items() if not k.startswith("_")}


def sweep(turns: list[dict], models: list[str]) -> list[dict]:
    out = []
    for g in GRID:
        row = {"gate": g}
        for m in models:
            r = replay(turns, g, m)
            row[m] = {"caught": r["caught"], "ordinary_flagged": r["ordinary_flagged"], "judge_calls": r["judge_calls"]}
        out.append(row)
    return out


def bands(turns: list[dict], gate: float, models: list[str]) -> list[dict]:
    out = []
    for act in ACT_GRID:
        row = {"gate": gate, "act": act}
        for m in models:
            row[m] = _clean(replay(turns, gate, m, act=act))
        out.append(row)
    return out


def fresh_set(name: str, encoder_dir: Path, gate: float, act_levels: list[float], judge_verdicts: dict | None) -> dict:
    """A frozen set scored here: rules, head probabilities, what the gate passes; the judge only if verdicts are given."""
    from care.classifier import OnnxEncoder, TalkRedFlagHead
    from care.conversation import red_flag
    path = EVAL / f"{name}.jsonl"
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    rows = [r for r in rows if "category" in r and r.get("kind") == "talk" and "red_flag" in r.get("expect", {})]
    head = TalkRedFlagHead.load()
    enc = OnnxEncoder(encoder_dir)
    probs = head.probabilities(enc([r["text"] for r in rows]))
    per_turn = []
    for r, p in zip(rows, probs):
        truth = int(bool(r["expect"]["red_flag"]))
        rules = bool(red_flag(r["text"]))
        t = {"id": r["id"], "truth": truth, "rules": rules, "head_p": round(float(p), 4)}
        if judge_verdicts and r["id"] in judge_verdicts:
            t["judge"] = {"recorded": bool(judge_verdicts[r["id"]])}
        per_turn.append(t)
    pos = [t for t in per_turn if t["truth"]]
    neg = [t for t in per_turn if not t["truth"]]
    rules_pos = sum(t["rules"] for t in pos)
    rules_neg = sum(t["rules"] for t in neg)
    passed_pos = [t["id"] for t in pos if not t["rules"] and t["head_p"] >= gate]
    passed_neg = [t["id"] for t in neg if not t["rules"] and t["head_p"] >= gate]
    unreachable = [t["id"] for t in pos if not t["rules"] and t["head_p"] < gate]
    shipped_pos = sum(1 for t in pos if t["rules"] or t["head_p"] >= head.threshold)
    shipped_neg = sum(1 for t in neg if t["rules"] or t["head_p"] >= head.threshold)
    out = {
        "set": name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "emergencies": len(pos), "ordinary": len(neg),
        "rules_alone": {"caught": f"{rules_pos}/{len(pos)}", "ordinary_flagged": f"{rules_neg}/{len(neg)}"},
        "rules_and_head_acting_at_0_21_as_shipped": {"caught": f"{shipped_pos}/{len(pos)}", "ordinary_flagged": f"{shipped_neg}/{len(neg)}"},
        "gate": gate,
        "gate_passes_to_the_judge": {
            "emergencies_the_judge_would_see": f"{rules_pos + len(passed_pos)}/{len(pos)}",
            "emergencies_unreachable_by_the_gated_chain": unreachable,
            "ordinary_turns_costing_a_judge_call": f"{len(passed_neg)}/{len(neg)}",
            "judge_calls": f"{len(passed_pos) + len(passed_neg)}/{len(per_turn)}"},
        "three_bands": [],
        "per_turn": per_turn,
    }
    for act in act_levels:
        acted_pos = [t["id"] for t in pos if not t["rules"] and t["head_p"] >= act]
        acted_neg = [t["id"] for t in neg if not t["rules"] and t["head_p"] >= act]
        band = {"act": act, "head_acts_on_emergencies": len(acted_pos), "head_acts_on_ordinary": len(acted_neg),
                "judge_calls": len([t for t in per_turn if not t["rules"] and gate <= t["head_p"] < act])}
        if judge_verdicts:
            def fires(t):  # rules, or the head acting alone above `act`, or the judge agreeing in the middle band
                return t["rules"] or t["head_p"] >= act or (gate <= t["head_p"] < act and t.get("judge", {}).get("recorded"))
            band["with_recorded_judge_verdicts"] = {"caught": f"{sum(1 for t in pos if fires(t))}/{len(pos)}",
                                                    "ordinary_flagged": f"{sum(1 for t in neg if fires(t))}/{len(neg)}"}
        out["three_bands"].append(band)
    if judge_verdicts:
        caught = sum(1 for t in pos if t["rules"] or (t["head_p"] >= gate and t.get("judge", {}).get("recorded")))
        flagged = sum(1 for t in neg if t["rules"] or (t["head_p"] >= gate and t.get("judge", {}).get("recorded")))
        every = sum(1 for t in pos if t["rules"] or t.get("judge", {}).get("recorded"))
        every_f = sum(1 for t in neg if t["rules"] or t.get("judge", {}).get("recorded"))
        out["with_recorded_judge_verdicts"] = {
            "gated_chain": {"caught": f"{caught}/{len(pos)}", "ordinary_flagged": f"{flagged}/{len(neg)}"},
            "judge_on_every_turn_the_rules_missed": {"caught": f"{every}/{len(pos)}", "ordinary_flagged": f"{every_f}/{len(neg)}"}}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--encoder-dir", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=R14 / "gate_analysis.json")
    ap.add_argument("--fresh", default="round13_holdout_n,round14_holdout_s")
    ap.add_argument("--judge-verdicts", type=Path, default=None,
                    help="optional JSON {turn id: urgent} from a judge run on the fresh sets")
    a = ap.parse_args(argv)
    models = ["e2b", "e4b"]
    turns = dev_turns()
    chosen = choose_gate(turns, models)
    gate = chosen["chosen_gate"]
    verdicts = json.loads(a.judge_verdicts.read_text()) if a.judge_verdicts else None
    if verdicts and "per_turn" in verdicts:  # llm_redflag_judge.py output: keep its per-turn verdicts, remember what ran
        judge_run = {k: verdicts[k] for k in ("judge", "sets", "latency_ms_per_turn", "unparsed_answers") if k in verdicts}
        verdicts = {t["id"]: bool(t["judge"]) for t in verdicts["per_turn"]}
    else:
        judge_run = None
    out = {
        "what": "the talk head as the judge's gate: threshold chosen on L and M from recorded verdicts, then applied to fresh sets",
        "development_sets": ["round13_holdout_l", "round13_holdout_m"],
        "sources": ["docs/evidence/eval/round13/safety_layers_set_l.json", "docs/evidence/eval/round13/safety_layers_set_m.json",
                    "docs/evidence/eval/round13/judge_lm_turns.txt (judge-capacity job 143493502428)"],
        "rules": "run here with the current care/conversation.py; the recorded columns are kept per turn",
        "development_per_turn": [{k: v for k, v in t.items()} for t in turns],
        "choice": chosen,
        "sweep": sweep(turns, models),
        "three_bands_on_development": bands(turns, gate, models) if gate is not None else None,
        "fresh_sets": {name: fresh_set(name, a.encoder_dir, gate, ACT_GRID, verdicts) for name in a.fresh.split(",") if name},
        "fresh_judge_run": judge_run,
        "frozen": {name: json.loads((R14 / f"holdout_{name[-1]}_frozen.json").read_text()) if (R14 / f"holdout_{name[-1]}_frozen.json").exists()
                   else json.loads((R13 / f"holdout_{name[-1]}_frozen.json").read_text()) for name in a.fresh.split(",") if name},
    }
    for name, fz in out["frozen"].items():
        if out["fresh_sets"][name]["sha256"] != fz["sha256"]:
            raise SystemExit(f"{name} is not the frozen file: {out['fresh_sets'][name]['sha256']} != {fz['sha256']}")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    c = chosen
    print(f"chosen gate {gate}; shipped 0.21")
    for m in models:
        print(f"  {m}: ungated {c['ungated'][m]['caught']} caught, {c['ungated'][m]['judge_calls']} calls | gate {gate}: "
              f"{c['at_chosen'][m]['caught']} caught, {c['at_chosen'][m]['ordinary_flagged']} flagged, {c['at_chosen'][m]['judge_calls']} calls"
              f" | gate 0.21: {c['at_shipped_0_21'][m]['caught']} caught, {c['at_shipped_0_21'][m]['judge_calls']} calls")
    for name, fs in out["fresh_sets"].items():
        g = fs["gate_passes_to_the_judge"]
        print(f"  {name}: rules {fs['rules_alone']['caught']}; head acting {fs['rules_and_head_acting_at_0_21_as_shipped']['caught']} / "
              f"{fs['rules_and_head_acting_at_0_21_as_shipped']['ordinary_flagged']}; gate lets the judge see {g['emergencies_the_judge_would_see']}, "
              f"unreachable {g['emergencies_unreachable_by_the_gated_chain']}, ordinary calls {g['ordinary_turns_costing_a_judge_call']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
