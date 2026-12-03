#!/usr/bin/env python3
"""Reproducibility for the fall-model experiments: independent seeds, fixed participant splits, frozen thresholds.

Why (docs/evaluation/EVALUATION_ANALYSIS.md, 3 December 2026): the experiments drew every random number, folds,
augmentation, shuffling and Keras initialisation, from one shared NumPy generator and one global TensorFlow seed. Running
experiment A (which needs SisFall) before experiment B moved B's random state, so adding SisFall changed the result of a
UMAFall-only run whose data and configuration had not changed.

Now every (experiment, fold, stage) gets its own seed, derived from the base seed and those names alone, so no other
experiment, dataset or earlier training run can move it. The participant folds are derived from each dataset's own
sorted subject list and nothing else, and are written out as a manifest the training scripts check against.

Only numpy is needed here, so the tests run without TensorFlow.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

#: Highest and lowest operating thresholds the chooser may return (2 decimals), as fall_model_v3.choose_threshold.
THRESHOLD_MAX, THRESHOLD_MIN = 0.95, 0.05

#: The subjects of the four research datasets as the loaders name them. WEDA-FALL users 1-14 are the young group with
#: falls; users 21-31 (the older group, daily activities only) are an evaluation group and never trained on, so they are
#: not in a fold. The loaders' subject sets must equal these or the run stops (no silent change of split).
KNOWN_SUBJECTS = {
    "weda_fall": [f"weda:U{u:02d}" for u in range(1, 15)],
    "umafall": [f"umafall:{u:02d}" for u in range(1, 20)],
    "sisfall": [f"sisfall:SA{u:02d}" for u in range(1, 24)] + [f"sisfall:SE{u:02d}" for u in range(1, 16)],
}


def seed_for(base_seed: int, *keys) -> int:
    """A 31-bit seed from the base seed and the names of what is being seeded, and nothing else."""
    text = f"{int(base_seed)}|" + "|".join(str(k) for k in keys)
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:4], "big") & 0x7FFFFFFF


def rng_for(base_seed: int, *keys) -> np.random.Generator:
    return np.random.default_rng(seed_for(base_seed, *keys))


def seed_tf(tf, seed: int) -> None:
    """Keras initialisation and dropout for the next model come from this seed alone."""
    tf.keras.utils.set_random_seed(int(seed))


def split_manifest(subjects_by_dataset: dict[str, list[str]], folds: int, validation_subjects: int, base_seed: int) -> dict:
    """Participant folds per dataset. Each dataset's order comes from its own sorted subject list and the base seed;
    the other datasets present cannot change it. Fold k tests perm[k::folds]; the first `validation_subjects` of the
    remaining subjects (in permuted order) are the validation subjects for that fold, as the experiments always did."""
    out = {"base_seed": int(base_seed), "folds": int(folds), "validation_subjects": int(validation_subjects), "datasets": {}}
    for ds in sorted(subjects_by_dataset):
        subj = sorted(set(subjects_by_dataset[ds]))
        rng = rng_for(base_seed, "folds", ds)
        perm = [subj[i] for i in rng.permutation(len(subj))]
        fold_rows = []
        for k in range(folds):
            test = perm[k::folds]
            rest = [s for s in perm if s not in test]
            fold_rows.append({"fold": k, "test": test, "validation": rest[:validation_subjects],
                              "train": rest[validation_subjects:]})
        out["datasets"][ds] = {"subjects": subj, "order": perm, "folds": fold_rows}
    out["sha256"] = manifest_digest(out)
    return out


def manifest_digest(manifest: dict) -> str:
    body = {k: v for k, v in manifest.items() if k != "sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def check_subjects(manifest: dict, dataset: str, loaded_subjects) -> list[str]:
    """The subjects the loader produced must be exactly the manifest's; returns the manifest's order."""
    got = sorted(set(loaded_subjects))
    want = manifest["datasets"][dataset]["subjects"]
    if got != want:
        missing = sorted(set(want) - set(got)); extra = sorted(set(got) - set(want))
        raise SystemExit(f"{dataset}: the loaded subjects differ from the split manifest (missing {missing}, extra {extra}); "
                         "the split is not changed silently")
    return list(manifest["datasets"][dataset]["order"])


def choose_threshold_matched(p_val_falls, cand_val, target_sensitivity: float) -> dict:
    """The highest threshold (2 decimals, in [0.05, 0.95]) at which the validation falls are caught at least as often
    as `target_sensitivity` (for example the shipped model's sensitivity on the same validation falls). Falls without
    a candidate count as missed. Says whether the answer sits on the ceiling or the floor of the range."""
    p = np.asarray(p_val_falls, dtype=float); c = np.asarray(cand_val)
    best, achieved = THRESHOLD_MIN, None
    for t in np.arange(THRESHOLD_MAX, THRESHOLD_MIN - 0.001, -0.01):
        t = round(float(t), 2)
        caught = float(np.mean((p >= t) & (c == 1))) if len(p) else 0.0
        if caught >= target_sensitivity:
            best, achieved = t, caught
            break
    if achieved is None:
        achieved = float(np.mean((p >= best) & (c == 1))) if len(p) else 0.0
    return {"threshold": best, "target_sensitivity": round(float(target_sensitivity), 4),
            "validation_sensitivity": round(achieved, 4), "target_met": achieved >= target_sensitivity,
            "at_ceiling": best >= THRESHOLD_MAX, "at_floor": best <= THRESHOLD_MIN}


def score_diagnostics(p_val_falls, p_val_adl) -> dict:
    """Where the validation scores sit, so a threshold on the ceiling or the floor can be read: falls that score near 1
    and daily windows near 0 push the rule-matching chooser to 0.95 (any threshold catches enough); a model that
    cannot reach the target at 0.05 shows as low fall quantiles."""
    def q(x):
        x = np.asarray(x, dtype=float)
        if len(x) == 0:
            return None
        return {f"p{k}": round(float(np.percentile(x, k)), 4) for k in (5, 25, 50, 75, 95)}
    pf, pa = np.asarray(p_val_falls, dtype=float), np.asarray(p_val_adl, dtype=float)
    return {"falls": q(pf), "daily_windows": q(pa), "falls_n": len(pf), "daily_windows_n": len(pa),
            "falls_above_0_95": round(float(np.mean(pf >= 0.95)), 4) if len(pf) else None,
            "daily_windows_above_0_95": round(float(np.mean(pa >= 0.95)), 4) if len(pa) else None}


def file_digest(path: Path) -> dict:
    data = Path(path).read_bytes()
    return {"path": str(path), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def main() -> int:
    ap = argparse.ArgumentParser(description="write the participant split manifest from the known subject lists")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--folds", type=int, required=True)
    ap.add_argument("--validation-subjects", type=int, default=2)
    ap.add_argument("--seed", type=int, required=True)
    args = ap.parse_args()
    m = split_manifest(KNOWN_SUBJECTS, args.folds, args.validation_subjects, args.seed)
    args.out.write_text(json.dumps(m, indent=1) + "\n")
    print(f"{args.out}: {m['sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
