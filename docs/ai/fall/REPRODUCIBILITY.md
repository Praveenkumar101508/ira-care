# Fall-model experiments: reproducibility correction (3 December 2026)

**What was wrong.** `scripts/training/fall_experiments.py` and `fall_reports.py` drew every random number (participant
order, augmentation, shuffling, Keras initialisation, dropout) from one shared NumPy generator and one global TensorFlow
seed. Experiment A (which needs SisFall) ran before experiment B and consumed random state, so adding SisFall changed
the UMAFall-only result of experiment B whose data and configuration had not changed
(`docs/evaluation/SISFALL_EXPERIMENTS.md`: UMAFall within itself moved from 176 / 208 and 7 alarms to 199 / 208 and 35
alarms between the 2 and 3 December runs). Twelve epochs were trained with no validation curve and no record of why.

**What changed** (`scripts/training/fall_repro.py`; tests `supracloud-jarvis/ira/tests/readiness/test_fall_reproducibility.py`):

| | Before | Now |
| --- | --- | --- |
| Seeds | one `np.random.default_rng(SEED)` and one `tf.keras.utils.set_random_seed(SEED)` for the whole run | `seed_for(SEED, experiment, fold, stage)`: a seed from those names alone, for NumPy and for Keras, set immediately before each training stage |
| Participant folds | permuted from the shared generator, in the order the datasets happened to be loaded | derived from each dataset's own sorted subject list and the base seed; written to `split_manifest_experiments.json` (7 folds) and `split_manifest_reports.json` (5 folds); the scripts refuse a loader whose subjects differ from the manifest |
| Epochs | fixed 12 | one budget of 50, early stopping (patience 5) on the validation participants' loss; the best epoch's weights are kept and the final model retrains on training + validation for that many epochs |
| Curves | none | training and validation loss, ROC-AUC and PR-AUC per epoch, learning rate, epochs completed, selected epoch, stop reason, in the results JSON |
| Threshold | the rule-matching chooser only | the rule-matching chooser (as shipped) **and** an operating point matched to the shipped v3's sensitivity on the same validation falls, both frozen before any test recording is scored, each saying whether it sits on the ceiling (0.95) or the floor (0.05); validation score quantiles for falls and daily windows |
| Provenance | seed and epochs | the manifest's digest, the shipped model file's size and SHA-256, and the SHA-256 of each training script |

The regression tests prove that experiment B's draws are the same whether or not experiment A ran first, that one
dataset's folds do not depend on which other datasets are loaded, that the committed manifests are exactly what the
known subject lists produce, and (where TensorFlow is installed) that training twice on the same seed gives identical
weights after unrelated random work in between.

## Why the thresholds sat at 0.95 and 0.05

Every fold of experiments A, B and C in `docs/evidence/training/fall_experiments_2026-12-03_sisfall.json` chose 0.95; the
WEDA-FALL generalisation run chose 0.05. The chooser (`fall_model_v3.choose_threshold`) returns the **highest**
threshold at which the validation falls are caught at least as often as the deterministic rule catches them plus 0.05.
The rule's validation sensitivity in those folds was 0.14 to 0.63, so the target was 0.19 to 0.68. A network whose
fall scores saturate near 1 meets such a target at 0.95, the top of the range: the ceiling is the objective, not a
calibration fault. The one 0.05 is the chooser's answer when no threshold in the range reaches the target.

So the shipped chooser does not describe where a candidate's operating point actually is. The matched operating point
and the score quantiles now recorded with each fit are the evidence needed to read it; both are chosen on validation
data only, before the test participants are scored.

## What is not changed

- The shipped v3 model (`watch/app/src/main/assets/fall_model.tflite`, 18,216 bytes, SHA-256 `2cab7c9b…`), its
  threshold 0.9, candidate 1.6 g and runtime are untouched; a test pins the file.
- Every recorded result stands as measured. The runs of 1 to 3 December used the shared state and are kept as such;
  nothing is re-made or re-labelled.
- `fall_model_v2.train` without a `seed` behaves as before (the global state), so the v2 and v3 training scripts and
  their records are unchanged.
- The promotion gate for a candidate (D-110, `docs/ai/fall/V4_LIMITS.md`) is unchanged.
