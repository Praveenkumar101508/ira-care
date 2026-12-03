"""The fall experiments are reproducible run by run (scripts/training/fall_repro.py, 3 December 2026).

Found in docs/evaluation/EVALUATION_ANALYSIS.md: one NumPy generator and one global TensorFlow seed were shared by every
experiment, fold and training stage, so adding SisFall (experiment A, run first) changed the UMAFall-only results of
experiment B whose data and configuration had not changed. These tests pin the correction:

- a training run's seeds come from its own names (experiment, fold, stage) and the base seed, and nothing else;
- the participant folds of one dataset do not depend on which other datasets are loaded;
- the committed split manifests are exactly what the known subject lists produce, and the scripts refuse a loader
  whose subjects differ from them;
- the threshold matched to the shipped model's validation sensitivity is frozen before any test recording is scored,
  and says when it sits on the ceiling or the floor of its range;
- the shipped v3 model file is untouched (18,216 bytes, its recorded digest);
- with TensorFlow present: training the v2 network twice on the same seed gives the same weights even when unrelated
  random work happens in between (skipped where TensorFlow is not installed, as on the test runner).
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[4]
TRAINING = ROOT / "scripts" / "training"
SHIPPED_TFLITE = ROOT / "watch/app/src/main/assets/fall_model.tflite"
SHIPPED_BYTES = 18216
SHIPPED_SHA256 = "2cab7c9bcbf60de51d7c42f5690ad549bcbf4f13eb6266c35bf5d0a59b063278"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def repro():
    return _load("fall_repro_under_test", TRAINING / "fall_repro.py")


def test_seed_depends_on_its_own_names_only(repro):
    a = repro.seed_for(20261201, "experiment", "B", "fold", 0, "select")
    assert a == repro.seed_for(20261201, "experiment", "B", "fold", 0, "select")
    assert a != repro.seed_for(20261201, "experiment", "B", "fold", 0, "final")
    assert a != repro.seed_for(20261201, "experiment", "B", "fold", 1, "select")
    assert a != repro.seed_for(20261201, "experiment", "A", "fold", 0, "select")
    assert a != repro.seed_for(20261202, "experiment", "B", "fold", 0, "select")
    assert 0 <= a < 2 ** 31


def test_an_unrelated_run_cannot_move_another_runs_draws(repro):
    """Experiment A (SisFall) running first, and consuming any amount of randomness, leaves B's draws unchanged."""
    def draws(stage_keys):
        return repro.rng_for(20261201, *stage_keys).random(8).tolist()

    alone = draws(("experiment", "B", "fold", 0, "select"))
    repro.rng_for(20261201, "experiment", "A", "fold", 0, "select").random(10_000)   # A, run first
    repro.rng_for(20261201, "experiment", "A", "fold", 3, "final").permutation(5000)
    after_a = draws(("experiment", "B", "fold", 0, "select"))
    assert alone == after_a


def test_folds_of_one_dataset_ignore_the_other_datasets(repro):
    subjects = repro.KNOWN_SUBJECTS
    with_sisfall = repro.split_manifest(subjects, 7, 2, 20261201)
    without = repro.split_manifest({k: v for k, v in subjects.items() if k != "sisfall"}, 7, 2, 20261201)
    assert with_sisfall["datasets"]["umafall"] == without["datasets"]["umafall"]
    assert with_sisfall["datasets"]["weda_fall"] == without["datasets"]["weda_fall"]
    assert "sisfall" not in without["datasets"]


def test_folds_are_a_partition_with_held_out_validation(repro):
    m = repro.split_manifest(repro.KNOWN_SUBJECTS, 7, 2, 20261201)
    for ds, d in m["datasets"].items():
        tested = [s for f in d["folds"] for s in f["test"]]
        assert sorted(tested) == d["subjects"], ds                      # every subject tested exactly once
        for f in d["folds"]:
            assert not set(f["test"]) & set(f["validation"]) and not set(f["test"]) & set(f["train"])
            assert not set(f["validation"]) & set(f["train"])
            assert len(f["validation"]) == 2
            assert sorted(f["test"] + f["validation"] + f["train"]) == d["subjects"]


@pytest.mark.parametrize("name,folds,seed", [("split_manifest_experiments.json", 7, 20261201),
                                             ("split_manifest_reports.json", 5, 20261202)])
def test_committed_manifests_are_the_known_subjects_split(repro, name, folds, seed):
    committed = json.loads((ROOT / "docs/ai/fall" / name).read_text())
    assert committed == repro.split_manifest(repro.KNOWN_SUBJECTS, folds, 2, seed)
    assert committed["sha256"] == repro.manifest_digest(committed)


def test_a_loader_with_different_subjects_stops_the_run(repro):
    m = repro.split_manifest(repro.KNOWN_SUBJECTS, 7, 2, 20261201)
    assert repro.check_subjects(m, "umafall", set(repro.KNOWN_SUBJECTS["umafall"])) == m["datasets"]["umafall"]["order"]
    with pytest.raises(SystemExit, match="umafall:19"):
        repro.check_subjects(m, "umafall", set(repro.KNOWN_SUBJECTS["umafall"][:-1]))
    with pytest.raises(SystemExit, match="extra"):
        repro.check_subjects(m, "weda_fall", set(repro.KNOWN_SUBJECTS["weda_fall"]) | {"weda:U21"})


def test_known_subject_lists_match_the_datasets_documented_sizes(repro):
    assert len(repro.KNOWN_SUBJECTS["weda_fall"]) == 14      # young users 1-14 (older 21-31 are never a fold)
    assert len(repro.KNOWN_SUBJECTS["umafall"]) == 19
    assert len(repro.KNOWN_SUBJECTS["sisfall"]) == 38        # SA01-SA23 and SE01-SE15


def test_matched_threshold_is_the_highest_that_reaches_the_target(repro):
    p = np.array([0.99, 0.97, 0.91, 0.60, 0.20]); cand = np.array([1, 1, 1, 1, 0])
    r = repro.choose_threshold_matched(p, cand, 0.6)
    assert r["threshold"] == 0.91 and r["validation_sensitivity"] == 0.6 and r["target_met"]
    assert not r["at_ceiling"] and not r["at_floor"]
    r = repro.choose_threshold_matched(p, cand, 0.2)              # a lax target: the ceiling, and it says so
    assert r["threshold"] == 0.95 and r["at_ceiling"]
    r = repro.choose_threshold_matched(p, cand, 1.0)              # unreachable (one fall has no candidate): the floor
    assert r["threshold"] == 0.05 and r["at_floor"] and not r["target_met"] and r["validation_sensitivity"] == 0.8


def test_score_diagnostics_show_saturation(repro):
    d = repro.score_diagnostics([0.99, 0.98, 0.97], [0.01, 0.02, 0.5])
    assert d["falls_above_0_95"] == 1.0 and d["daily_windows_above_0_95"] == 0.0
    assert d["falls"]["p50"] == 0.98 and d["daily_windows_n"] == 3
    assert repro.score_diagnostics([], [])["falls"] is None


def test_shipped_v3_model_file_is_untouched():
    data = SHIPPED_TFLITE.read_bytes()
    assert len(data) == SHIPPED_BYTES
    assert hashlib.sha256(data).hexdigest() == SHIPPED_SHA256


def test_experiment_scripts_seed_every_fit_and_check_the_manifest():
    for name in ("fall_experiments.py", "fall_reports.py"):
        src = (TRAINING / name).read_text()
        assert "np.random.default_rng(SEED)" not in src, f"{name}: a shared generator is back"
        assert "seed_keys=" in src and "check_subjects" in src and "manifest_digest" in src, name
        assert "tf.keras.utils.set_random_seed(SEED)" not in src, f"{name}: one global TensorFlow seed is back"


tf = pytest.importorskip("tensorflow", reason="TensorFlow is not installed here; the weight-identity check runs where it is")


def _synthetic_windows(rng, n, win, mean_mag):
    acc = rng.normal(0, 0.3, (n, win, 3)) + np.array([0, 0, mean_mag])
    mag = np.linalg.norm(acc, axis=2, keepdims=True)
    return [np.concatenate([a, m], axis=1).astype(np.float32) for a, m in zip(acc, mag)]


def test_same_seed_same_weights_whatever_ran_before():
    v2 = _load("fall_model_v2_under_test", TRAINING / "fall_model_v2.py")
    repro = _load("fall_repro_under_test_tf", TRAINING / "fall_repro.py")
    tf.config.experimental.enable_op_determinism()
    data_rng = np.random.default_rng(1)
    pos = _synthetic_windows(data_rng, 6, v2.WIN, 2.5)
    neg = _synthetic_windows(data_rng, 12, v2.WIN, 1.0)
    vpos = _synthetic_windows(data_rng, 3, v2.WIN, 2.5)
    vneg = _synthetic_windows(data_rng, 4, v2.WIN, 1.0)

    def run():
        seed = repro.seed_for(20261201, "experiment", "B", "fold", 0, "select")
        m, mu, sd, info = v2.train(tf, pos, neg, [], [], repro.rng_for(20261201, "experiment", "B", "fold", 0, "select"),
                                   4, seed=seed, validation=(vpos, vneg), patience=2)
        return [w.copy() for w in m.get_weights()], info

    w1, i1 = run()
    # Unrelated work in between: another seeded run (experiment A) and random draws from the global states.
    v2.train(tf, pos[:3], neg[:5], [], [], repro.rng_for(20261201, "experiment", "A", "fold", 0, "select"), 1,
             seed=repro.seed_for(20261201, "experiment", "A", "fold", 0, "select"))
    np.random.random(100); tf.random.uniform((100,))
    w2, i2 = run()
    assert all(np.array_equal(a, b) for a, b in zip(w1, w2))
    assert i1["history"] == i2["history"]
    assert i1["epochs_completed"] >= 1 and "selected_epoch" in i1 and i1["stop_reason"]
    assert set(i1["history"]) >= {"loss", "val_loss", "auc", "val_auc", "pr_auc", "val_pr_auc"}


# ── The bounded optimisation round (3 December 2026) ─────────────────────────────────────────────────────────────────

def test_candidate_round_is_predefined_and_bounded():
    """The candidates, the screening seed name and the five shortlist seed names are fixed in code before any result
    is seen; the kernel script carries the markers the launcher fills, and the launcher refuses a round with no candidates."""
    src = (TRAINING / "fall_candidates.py").read_text()
    assert 'SCREENING_SEED_KEY = "screen"' in src
    assert 'SHORTLIST_SEEDS = ("s1", "s2", "s3", "s4", "s5")' in src
    for key in ("v3_arch", "cnn_wide", "tcn", "cnn_gru", "multiscale"):
        assert f'"{key}"' in src
    kernel = (TRAINING / "kaggle_fall_candidates.py").read_text()
    for marker in ("__REPO_COMMIT__", "__CANDIDATES__", "__SEEDS__", "__SETTINGS__"):
        assert marker in kernel
    assert "/kaggle/working" not in kernel.replace("never into the kernel's output", "")   # data stays in /tmp
    launcher = (TRAINING / "run_kaggle.py").read_text()
    assert '"fall_candidates"' in launcher and "fill_round" in launcher
    assert "needs --candidates" in launcher


def test_candidate_fits_are_seeded_by_candidate_seed_setting_and_fold():
    """Every candidate fit's seed names include the candidate, the seed name, the training setting and the fold, so
    no two fits in the round share a draw, and a repeat of one is a repeat of exactly one."""
    src = (TRAINING / "fall_experiments.py").read_text()
    assert 'seed_keys=("candidate", key, seed_name, exp, "fold", k)' in src
    assert "model_fn=lambda tf_, key=key: fc.make(tf_, key)" in src
    # the shipped architecture is the default of the training function, so the experiments are unchanged
    v2 = (TRAINING / "fall_model_v2.py").read_text()
    assert "(model_fn or make_model)(tf)" in v2
