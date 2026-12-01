"""The v4 fall gate (scripts/eval/fall_v4_gate.py): a still wrist is always kept; the gate can only
drop a raise whose wrist carried on moving; its JSON round-trips."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts" / "eval"))
import fall_v4_gate as v4  # noqa: E402

HZ = 50


def lying_still_after_impact() -> np.ndarray:
    t = np.arange(0, 8, 1 / HZ)
    xyz = np.tile([0.0, 0.0, 1.0], (len(t), 1))
    xyz[t >= 4.0] = [1.0, 0.0, 0.0]          # orientation changed, then still
    xyz[(t >= 4.0) & (t < 4.1)] = [3.0, 0.0, 0.0]
    return xyz


def clapping() -> np.ndarray:
    t = np.arange(0, 8, 1 / HZ)
    xyz = np.tile([0.0, 0.0, 1.0], (len(t), 1)) + 0.4 * np.sin(2 * np.pi * 2 * t)[:, None] * np.array([1.0, 0, 0])
    for k in np.arange(2.0, 7.5, 0.5):
        xyz[(t >= k) & (t < k + 0.04)] = [0.0, 0.0, 3.0]
    return xyz


def a_gate_that_drops_everything() -> v4.Gate:
    n = len(v4.FEATURES)
    return v4.Gate((0.0,) * n, (1.0,) * n, (0.0,) * n, -30.0, 0.99)


def test_a_still_wrist_is_always_kept_even_by_a_gate_that_drops_everything():
    f = v4.features(lying_still_after_impact(), 4.0)
    assert f["post_sd_g"] < 0.15
    assert a_gate_that_drops_everything().keep(f)


def test_a_moving_wrist_can_be_dropped():
    f = v4.features(clapping(), 4.0)
    assert f["post_sd_g"] >= 0.15 and f["impacts"] >= 3
    assert not a_gate_that_drops_everything().keep(f)


def test_without_a_gate_every_raise_counts():
    raised = [{"impact_ms": 4000}, {"impact_ms": 5000}]
    assert v4.recording_raised(clapping(), raised, None) == 2


def test_the_gate_round_trips_through_json():
    g = v4.Gate((0.1,) * 6, (1.0,) * 6, (0.5,) * 6, -0.2, 0.3)
    assert v4.Gate.from_json(g.to_json()) == g


def test_the_frozen_gate_loads_and_keeps_its_hard_rule():
    import json
    g = json.loads((ROOT / "docs/ai/fall/fall_v4_gate.json").read_text())
    assert g["hard_rule"].startswith("post_sd_g < 0.15") and g["frozen"]["dev_loso"]["falls_lost"] == []
    v4.Gate.from_json(g)


def test_the_ipqm_evaluator_reads_only_wrist_trials_and_converts_to_g_at_50_hz():
    import fall_ipqm_eval as ev
    m = ev.FILE.search("IPqM-Fall/raw/ID07/LEFT/FALL3R/ID07_LEFT_FALL3R_TRIAL2.parquet")
    assert m and (m.group(1), m.group(2), m.group(3), m.group(4), m.group(6), m.group(7)) == ("07", "LEFT", "FALL3R", "FALL", "R", "2")
    assert ev.FILE.search("IPqM-Fall/raw/ID07/CHEST/FALL3/ID07_CHEST_FALL3_TRIAL2.parquet") is None

    class Frame(dict):
        def __getitem__(self, k):
            if isinstance(k, list):
                return Col(np.stack([dict.__getitem__(self, c) for c in k], axis=1))
            return Col(dict.__getitem__(self, k))

    class Col:
        def __init__(self, a): self.a = np.asarray(a)
        def to_numpy(self, dtype=None): return self.a.astype(dtype) if dtype else self.a
        @property
        def iloc(self): return self.a

    n = 90 * 2   # two seconds at 90 Hz, 1 g on z
    ts = np.arange(n) * (1000.0 / 90)
    df = Frame(timestamp=ts, ax=np.zeros(n), ay=np.zeros(n), az=np.full(n, ev.G))
    xyz = ev.to_watch(df)
    assert abs(len(xyz) - 100) <= 1 and np.allclose(xyz[:, 2], 1.0)
