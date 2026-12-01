"""Fall pipeline v4 candidate: a learned gate behind the shipped detector (round 13, F4).

The shipped pipeline (rule detector and the v3 model, `fall_synthetic_eval.run_pipeline`) raises a
suspected fall. v4 looks at the seconds around each raise and keeps it or drops it:

- a wrist that is still afterwards is ALWAYS kept (a person lying still is always asked), whatever
  the model says: the one hard rule, as in the rejected confirmation stage (D-110);
- otherwise a logistic model on six features decides: post-impact motion, orientation change, the
  number of impacts in the window, pre-impact activity, the peak, and how far the post-impact
  magnitude sits from 1 g.

Unlike the confirmation stage, which used hand-set limits and failed its gate on recorded falls, the
weights and the threshold are learned on UMAFall (its development data; scripts/training/
fall_v4_train.py), with the threshold set so that leave-one-subject-out cross-validation loses no
fall the shipped detector catches. IPqM-Fall is the independent test (docs/ai/fall/
IPQM_FALL_FROZEN_PROTOCOL.json), scored once after the gate is frozen.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

import fall_confirmation as fc

FEATURES = ("post_sd_g", "turn_deg", "impacts", "pre_sd_g", "peak_g", "post_offset_g")
PRE_ACTIVITY_S = 2.0


def features(xyz: np.ndarray, impact_s: float, hz: int = fc.HZ) -> dict:
    """The six features for one raise; `xyz` (n, 3) in g at `hz`."""
    t_s = np.arange(len(xyz)) / hz
    mag = np.linalg.norm(xyz, axis=1)
    pre = fc._window(t_s, xyz, impact_s - fc.PRE_FROM_S, impact_s - fc.PRE_TO_S)
    post = fc._window(t_s, xyz, impact_s + fc.POST_FROM_S, impact_s + fc.POST_TO_S)
    post_mag = np.linalg.norm(post, axis=1) if len(post) else np.array([1.0])
    act = mag[(t_s >= impact_s - PRE_ACTIVITY_S - 0.5) & (t_s < impact_s - 0.5)]
    near = mag[(t_s >= impact_s - 0.5) & (t_s <= impact_s + 0.5)]
    return {
        "post_sd_g": float(np.std(post_mag)),
        "turn_deg": float(fc.orientation_change_deg(pre, post)),
        "impacts": float(fc.count_impacts(t_s, mag, impact_s)),
        "pre_sd_g": float(np.std(act)) if len(act) else 0.0,
        "peak_g": float(np.max(near)) if len(near) else 0.0,
        "post_offset_g": float(abs(np.mean(post_mag) - 1.0)),
    }


@dataclass(frozen=True)
class Gate:
    mean: tuple
    std: tuple
    weights: tuple
    bias: float
    threshold: float

    def score(self, f: dict) -> float:
        z = sum(w * (f[k] - m) / s for k, w, m, s in zip(FEATURES, self.weights, self.mean, self.std)) + self.bias
        return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))

    def keep(self, f: dict) -> bool:
        if f["post_sd_g"] < fc.STILL_SD_G:
            return True    # still afterwards: always asked
        return self.score(f) >= self.threshold

    def to_json(self) -> dict:
        return {"features": list(FEATURES), "mean": list(self.mean), "std": list(self.std),
                "weights": list(self.weights), "bias": self.bias, "threshold": self.threshold,
                "hard_rule": f"post_sd_g < {fc.STILL_SD_G}: always kept"}

    @classmethod
    def from_json(cls, d: dict) -> "Gate":
        assert tuple(d["features"]) == FEATURES
        return cls(tuple(d["mean"]), tuple(d["std"]), tuple(d["weights"]), float(d["bias"]), float(d["threshold"]))


def recording_raised(xyz: np.ndarray, raised: list[dict], gate: "Gate | None") -> int:
    """How many of the shipped pipeline's raises survive the gate (all of them without a gate)."""
    if gate is None:
        return len(raised)
    return sum(1 for r in raised if gate.keep(features(xyz, r["impact_ms"] / 1000)))


def fit_logistic(X: np.ndarray, y: np.ndarray, *, l2: float = 1e-2, epochs: int = 4000, lr: float = 0.5,
                 pos_weight: float = 1.0) -> tuple[np.ndarray, float]:
    w = np.zeros(X.shape[1])
    b = 0.0
    sw = np.where(y == 1, pos_weight, 1.0)
    for _ in range(epochs):
        p = 1.0 / (1.0 + np.exp(-(X @ w + b)))
        g = (p - y) * sw
        w -= lr * (X.T @ g / len(y) + l2 * w)
        b -= lr * float(g.mean())
    return w, float(b)
