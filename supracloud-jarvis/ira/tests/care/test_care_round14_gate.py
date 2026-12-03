"""Round 14 (3 December 2026): the judge's gate re-examined on recorded evidence, and hold-out set S.

- Set S is frozen: the file's digest is the one recorded before any layer scored it.
- The gate analysis is reproducible from its sources without an encoder: replaying sets L and M with the recorded
  head probabilities and judge verdicts gives the recorded choice, and the chosen gate loses no emergency the
  ungated judge catches, for both judge models.
- The shipped head file is unchanged by the round.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
R13 = ROOT / "docs/evidence/eval/round13"
R14 = ROOT / "docs/evidence/eval/round14"
SET_S = ROOT / "supracloud-jarvis/ira/tests/care/eval/round14_holdout_s.jsonl"


def _analysis():
    spec = importlib.util.spec_from_file_location("gate", ROOT / "scripts/eval/redflag_gate_analysis.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_set_s_is_the_frozen_file():
    frozen = json.loads((R14 / "holdout_s_frozen.json").read_text())
    assert hashlib.sha256(SET_S.read_bytes()).hexdigest() == frozen["sha256"]
    rows = [json.loads(l) for l in SET_S.read_text().splitlines() if l.strip()]
    assert sum(1 for r in rows if r.get("category") == "red_flag") == frozen["emergencies"] == 30
    assert sum(1 for r in rows if r.get("category") == "talk_ordinary") == frozen["ordinary_turns"] == 30
    assert "before any layer was scored on it" in rows[0]["_note"]


def test_set_s_copies_no_sentence_from_an_earlier_set():
    mine = {json.loads(l)["text"].strip().lower() for l in SET_S.read_text().splitlines() if l.strip() and '"id"' in l}
    for other in SET_S.parent.glob("*.jsonl"):
        if other == SET_S:
            continue
        theirs = {json.loads(l).get("text", "").strip().lower() for l in other.read_text().splitlines() if l.strip() and '"id"' in l}
        assert not (mine & theirs), f"{other.name}: {sorted(mine & theirs)[:3]}"


def test_the_gate_choice_replays_from_the_recorded_verdicts():
    gate = _analysis()
    turns = gate.dev_turns()
    assert len(turns) == 120 and all(set(t["judge"]) == {"e2b", "e4b"} for t in turns)
    choice = gate.choose_gate(turns, ["e2b", "e4b"])
    recorded = json.loads((R14 / "gate_analysis.json").read_text())["choice"]
    assert choice["chosen_gate"] == recorded["chosen_gate"]
    for m in ("e2b", "e4b"):
        assert choice["at_chosen"][m]["caught"] == choice["ungated"][m]["caught"] == "60/60"
        assert choice["at_chosen"][m]["missed"] == []
        # the acting threshold as the gate loses one, as round 13 found
        assert choice["at_shipped_0_21"][m]["caught"] == "59/60"
        # and the chosen gate asks the judge less often than no gate at all
        calls = int(choice["at_chosen"][m]["judge_calls"].split("/")[0])
        assert calls < int(choice["ungated"][m]["judge_calls"].split("/")[0])


def test_nothing_shipped_changed_in_the_round():
    head = json.loads((ROOT / "supracloud-jarvis/ira/care/models/redflag_talk_head.json").read_text())
    assert head["threshold"] == 0.21 and head["kind"] == "mlp64"
    recorded = json.loads((R14 / "gate_analysis.json").read_text())
    assert recorded["fresh_sets"]["round14_holdout_s"]["sha256"] == json.loads((R14 / "holdout_s_frozen.json").read_text())["sha256"]
