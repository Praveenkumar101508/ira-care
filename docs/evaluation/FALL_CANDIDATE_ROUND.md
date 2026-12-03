# The bounded fall-model candidate round (3 December 2026)

One bounded optimisation round, fixed before any result (`scripts/training/fall_candidates.py`, PR #217): five
candidate architectures screened on one predefined seed, the best one or two then trained on five predefined seeds,
wrist-only (setting B: UMAFall + WEDA-FALL) and with SisFall (setting A). Every candidate keeps the shipped model's
input (a 4 s window of ax, ay, az, |a| at 50 Hz) and output, so it would drop into the watch unchanged. The shipped
fall model v3 is not touched. Compute: `docs/evidence/training/COMPUTE_LEDGER_2026-12-03.md`.

**Promotion rule (the same as D-119):** a candidate replaces the shipped pipeline only if, on held-out participants,
it loses no fall recording the shipped pipeline catches **and** raises fewer false alarms on daily activities, on
every set, with its design and thresholds frozen before the test participants are scored. Average accuracy is not a
reason.

**Method.** 7 participant folds from `docs/ai/fall/split_manifest_experiments.json` (sha256 `0b182cac…`); one seed per
candidate, fold and training stage (`fall_repro.seed_for`); a 50-epoch budget with early stopping on the validation
participants' loss (patience 5), keeping the best epoch; two thresholds frozen per fold on the validation
participants: the rule-matching chooser the shipped pipeline uses, and the operating point matched to the shipped
v3's sensitivity on the same validation falls. Scoring per recording, candidate impacts at 1.6 g, as in
`docs/evaluation/SISFALL_EXPERIMENTS.md`. TensorFlow 2.21.0 on a Kaggle CPU kernel.

## 1. Screening: five candidates, seed `screen`, setting B

Kernel `ira-care-fall-candidates` version 2, 3,870.7 s (job 4 of the ledger; job 2, the first push, errored before
training on figshare's empty UMAFall licence record). Evidence:
`docs/evidence/training/fall_candidates_2026-12-03_screening.json`.

| Candidate | Threshold | WEDA-FALL falls caught | WEDA daily recordings alarmed | WEDA older adults, alarms / h | UMAFall falls caught | UMAFall daily recordings alarmed | Loses no fall v3 catches | Fewer daily alarms on both | Rule |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Shipped v3 (reference) | 0.9 | 347 / 350 | 128 / 462 | 86.9 | 199 / 208 | 54 / 536 | – | – | – |
| v3_arch | rule-matching | 310 / 350 | 15 / 462 | 1.5 | 174 / 208 | 4 / 536 | no (62 fewer) | yes | fails |
| v3_arch | matched to v3 | 343 / 350 | 55 / 462 | 10.0 | 195 / 208 | 24 / 536 | no (8 fewer) | yes | fails |
| cnn_wide | rule-matching | 313 / 350 | 21 / 462 | 0.6 | 169 / 208 | 10 / 536 | no (64 fewer) | yes | fails |
| cnn_wide | matched to v3 | 335 / 350 | 42 / 462 | 5.8 | 193 / 208 | 29 / 536 | no (18 fewer) | yes | fails |
| tcn | rule-matching | 268 / 350 | 18 / 462 | 0.9 | 142 / 208 | 9 / 536 | no (136 fewer) | yes | fails |
| tcn | matched to v3 | 341 / 350 | 126 / 462 | 47.5 | 200 / 208 | 71 / 536 | no (5 fewer) | no | fails |
| cnn_gru | rule-matching | 311 / 350 | 21 / 462 | 1.5 | 182 / 208 | 7 / 536 | no (53 fewer) | yes | fails |
| cnn_gru | matched to v3 | 345 / 350 | 74 / 462 | 22.7 | 200 / 208 | 37 / 536 | no (1 fewer) | yes | fails |
| multiscale | rule-matching | 296 / 350 | 16 / 462 | 0.6 | 164 / 208 | 4 / 536 | no (86 fewer) | yes | fails |
| multiscale | matched to v3 | 345 / 350 | 86 / 462 | 8.5 | 199 / 208 | 39 / 536 | no (2 fewer) | yes | fails |

"Fewer" counts the falls the shipped v3 caught and the candidate missed, WEDA-FALL and UMAFall together. The
rule-matching chooser reached its 0.95 ceiling on every fold but one (cnn_gru fold 2: 0.94), as it did for
experiments A, B and C: with it, every candidate trades many falls for few alarms. The matched operating point is
the like-for-like comparison.

**Deployment cost, measured without data (`describe`):**

| Candidate | Trainable parameters | TFLite bytes | CPU inference, mean of 50 (ms) | TFLite ops |
| --- | --- | --- | --- | --- |
| v3_arch | 6,705 | 32,480 | 0.016 | CONV_2D, DELEGATE, EXPAND_DIMS, FULLY_CONNECTED, LOGISTIC, MAX_POOL_2D, REDUCE_MAX, RESHAPE |
| cnn_wide | 8,497 | 40,304 | 0.024 | CONV_2D, DELEGATE, EXPAND_DIMS, FULLY_CONNECTED, LOGISTIC, MAX_POOL_2D, REDUCE_MAX, RESHAPE |
| tcn | 5,649 | 36,136 | 0.096 | ADD, BATCH_TO_SPACE_ND, CONV_2D, DELEGATE, EXPAND_DIMS, FULLY_CONNECTED, LOGISTIC, PAD, REDUCE_MAX, RELU, RESHAPE, SPACE_TO_BATCH_ND |
| cnn_gru | 4,713 | 62,540 | 0.027 | ADD, CONV_2D, DELEGATE, EXPAND_DIMS, FILL, FULLY_CONNECTED, LOGISTIC, MAX_POOL_2D, MUL, PACK, RESHAPE, SHAPE, SPLIT, STRIDED_SLICE, SUB, TANH, TRANSPOSE, UNPACK |
| multiscale | 3,897 | 22,720 | 0.018 | CONCATENATION, CONV_2D, DELEGATE, EXPAND_DIMS, FULLY_CONNECTED, LOGISTIC, MAX_POOL_2D, MEAN, REDUCE_MAX, RESHAPE |

The v3 architecture converts to 32,480 bytes here against the shipped file's 18,216: the kernel's TensorFlow 2.21
conversion is not byte-compatible with the shipped file's, so sizes are comparable with each other, not with the
shipped file. The CPU times are on the kernel's x86 CPU, not a watch.

**Screening result.** No candidate passes the rule. At the matched operating point, cnn_gru (345 / 350 and
200 / 208, 74 and 37 daily recordings alarmed against 128 and 54) and multiscale (345 / 350 and 199 / 208, 86 and
39) come closest: each misses two WEDA-FALL falls the shipped v3 catches, and cnn_gru catches one more UMAFall fall.
The retrained v3 architecture (343 / 350, 195 / 208) and cnn_wide (335, 193) lose more; the TCN at the matched point
raises nearly as many alarms as the shipped v3.

**Shortlist decision (made on this table alone, before any shortlist result):** cnn_gru and multiscale go to the
shortlist on seeds `s1` to `s5`, settings B and A. Both are within two falls of the shipped v3 on one seed; five
seeds will say whether that is a seed's luck. The others are closed.

## 2. Shortlist: cnn_gru and multiscale, seeds s1 to s5, settings B and A

Kernel `ira-care-fall-candidates` version 3 (job 5 of the ledger), pushed 22:24 UTC. Evidence:
`docs/evidence/training/fall_candidates_2026-12-03_shortlist.json` (written when the log is read back).

_Pending at the time of writing; filled in from the evidence when the job completes._

## 3. What this round does not do

- It does not retrain or alter the shipped fall model v3 (`watch/app/src/main/assets/fall_model.tflite`,
  SHA-256 `2cab7c9b…3278`, pinned by `FallModelReleaseTest`).
- It measures laboratory recordings of simulated falls; nothing here is a clinical validation or a measurement on an
  older adult's wrist in a home.
- A candidate that passed the rule on these sets would still need a further independent hold-out, the clinical
  safety officer's review and the release tests re-pinned before it replaced v3.

Contains information from WEDA-FALL, which is made available under the ODC Attribution License. UMAFall: Casilari and
Santoyo-Ramón, CC BY 4.0. SisFall: Sucerquia, López and Vargas-Bonilla, CC BY 2.5.
