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
