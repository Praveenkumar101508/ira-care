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

Kernel `ira-care-fall-candidates` version 3 (job 5 of the ledger), pushed 22:24 UTC on 3 December, 16,769.6 s
(4 h 39 min) on the kernel's CPU: 2 candidates × 5 seeds × 2 settings = 20 trainings of 7 folds each. Evidence:
`docs/evidence/training/fall_candidates_2026-12-03_shortlist.json`. Kaggle returned the results line in four
100 KiB pieces; `run_kaggle.py` now joins the log before splitting it into lines, and the file holds the whole line.

**Result: no candidate passes the promotion rule on any seed, in either setting, at either threshold (0 of 20
trainings, 40 operating points).**

### 2.1 At the operating point matched to the shipped v3 (the like-for-like comparison)

| Candidate | Setting | Seed | WEDA-FALL falls caught | WEDA daily recordings alarmed | WEDA older adults, alarms / h | UMAFall falls caught | UMAFall daily recordings alarmed | Loses no fall v3 catches | Fewer daily alarms on both | Rule |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Shipped v3 (reference) | – | – | 347 / 350 | 128 / 462 | 86.9 | 199 / 208 | 54 / 536 | – | – | – |
| cnn_gru | B | s1 | 340 / 350 | 46 / 462 | 9.1 | 195 / 208 | 17 / 536 | no (7 and 4 fewer) | yes | fails |
| cnn_gru | B | s2 | 332 / 350 | 41 / 462 | 11.8 | 199 / 208 | 10 / 536 | no (15 fewer) | yes | fails |
| cnn_gru | B | s3 | 340 / 350 | 33 / 462 | 4.8 | 190 / 208 | 13 / 536 | no (7 and 9 fewer) | yes | fails |
| cnn_gru | B | s4 | 343 / 350 | 48 / 462 | 9.7 | 196 / 208 | 20 / 536 | no (4 and 3 fewer) | yes | fails |
| cnn_gru | B | s5 | 339 / 350 | 54 / 462 | 13.0 | 198 / 208 | 26 / 536 | no (8 and 1 fewer) | yes | fails |
| cnn_gru | A | s1 | 337 / 350 | 89 / 462 | 19.7 | 191 / 208 | 59 / 536 | no (10 and 8 fewer) | no (UMAFall 59) | fails |
| cnn_gru | A | s2 | 342 / 350 | 82 / 462 | 23.6 | 199 / 208 | 52 / 536 | no (5 fewer) | yes | fails |
| cnn_gru | A | s3 | 341 / 350 | 76 / 462 | 19.7 | 197 / 208 | 52 / 536 | no (6 and 2 fewer) | yes | fails |
| cnn_gru | A | s4 | 341 / 350 | 66 / 462 | 14.5 | 195 / 208 | 47 / 536 | no (6 and 4 fewer) | yes | fails |
| cnn_gru | A | s5 | 339 / 350 | 58 / 462 | 11.5 | 199 / 208 | 59 / 536 | no (8 fewer) | no (UMAFall 59) | fails |
| multiscale | B | s1 | 344 / 350 | 147 / 462 | 84.1 | 201 / 208 | 80 / 536 | no (3 fewer) | no | fails |
| multiscale | B | s2 | 342 / 350 | 74 / 462 | 7.0 | 201 / 208 | 30 / 536 | no (5 fewer) | yes | fails |
| multiscale | B | s3 | 346 / 350 | 90 / 462 | 11.8 | 201 / 208 | 40 / 536 | no (1 fewer) | yes | fails |
| multiscale | B | s4 | 346 / 350 | 105 / 462 | 19.4 | 207 / 208 | 50 / 536 | no (1 fewer) | yes | fails |
| multiscale | B | s5 | 347 / 350 | 111 / 462 | 20.3 | 203 / 208 | 56 / 536 | **yes** | no (UMAFall 56) | fails |
| multiscale | A | s1 | 341 / 350 | 127 / 462 | 18.5 | 201 / 208 | 99 / 536 | no (6 fewer) | no | fails |
| multiscale | A | s2 | 343 / 350 | 114 / 462 | 20.9 | 204 / 208 | 74 / 536 | no (4 fewer) | no | fails |
| multiscale | A | s3 | 342 / 350 | 140 / 462 | 17.6 | 204 / 208 | 101 / 536 | no (5 fewer) | no | fails |
| multiscale | A | s4 | 348 / 350 | 167 / 462 | 20.0 | 203 / 208 | 117 / 536 | **yes** | no | fails |
| multiscale | A | s5 | 339 / 350 | 115 / 462 | 16.9 | 206 / 208 | 90 / 536 | no (8 fewer) | no | fails |

"Fewer" counts falls the shipped v3 caught and the candidate missed, WEDA-FALL then UMAFall; a candidate that
catches more UMAFall falls than v3 does not make up a WEDA-FALL fall it lost. "WEDA older adults" is the WEDA-FALL
older group's alarms per hour summed over the folds (the shipped v3's 86.9 / h is on the same group).

Seed spread at the matched operating point (min – max, mean over the five seeds):

| Candidate | Setting | WEDA-FALL falls caught | WEDA daily alarmed | UMAFall falls caught | UMAFall daily alarmed | Seeds passing |
| --- | --- | --- | --- | --- | --- | --- |
| cnn_gru | B | 332 – 343, 338.8 | 33 – 54, 44.4 | 190 – 199, 195.6 | 10 – 26, 17.2 | 0 of 5 |
| cnn_gru | A | 337 – 342, 340.0 | 58 – 89, 74.2 | 191 – 199, 196.2 | 47 – 59, 53.8 | 0 of 5 |
| multiscale | B | 342 – 347, 345.0 | 74 – 147, 105.4 | 201 – 207, 202.6 | 30 – 80, 51.2 | 0 of 5 |
| multiscale | A | 339 – 348, 342.6 | 114 – 167, 132.6 | 201 – 206, 203.6 | 74 – 117, 96.2 | 0 of 5 |

### 2.2 At the rule-matching threshold (the chooser the watch uses)

The chooser reached its 0.95 ceiling on all 140 folds. Every training trades falls for alarms, as in screening:

| Candidate | Setting | WEDA-FALL falls caught | WEDA daily alarmed | UMAFall falls caught | UMAFall daily alarmed | Seeds passing |
| --- | --- | --- | --- | --- | --- | --- |
| cnn_gru | B | 299 – 321, 311.2 | 12 – 32, 19.6 | 171 – 187, 179.6 | 3 – 5, 3.8 | 0 of 5 |
| cnn_gru | A | 299 – 332, 313.2 | 19 – 27, 24.4 | 182 – 190, 185.4 | 8 – 17, 12.4 | 0 of 5 |
| multiscale | B | 278 – 292, 282.8 | 14 – 20, 16.4 | 153 – 170, 162.4 | 4 – 8, 6.0 | 0 of 5 |
| multiscale | A | 284 – 309, 296.4 | 22 – 32, 28.4 | 177 – 185, 182.4 | 16 – 26, 20.4 | 0 of 5 |

Setting A attaches SisFall as training data only; for reference, the shipped v3 scored on SisFall in this run caught
1,613 of 1,798 falls and alarmed on 260 of 1,809 young adults' and 21 of 898 older adults' daily recordings (the
`sisfall` block of `reference_shipped_v3`). No candidate is scored on SisFall, since the model is for the wrist.

Per seed and fold, both thresholds and the epochs trained are in the evidence file (`folds[]`); the matched
thresholds range from 0.05 to 0.95 across folds, which is the spread of calibration one would expect from 7 small
validation sets, and is why the thresholds are frozen per fold and not pooled.

### 2.3 What the five seeds say

- **The screening seed flattered both candidates.** cnn_gru caught 345 and 200 on seed `screen`; on s1 to s5 it
  caught 332 to 343 and 190 to 199, never both within two of v3. multiscale's 345 / 199 became 342 to 347 / 201 to
  207 in setting B: it keeps v3's UMAFall falls and more, but loses one to five WEDA-FALL falls on four seeds of
  five.
- **The rule's two halves pull apart.** cnn_gru (B) cuts the daily-activity alarms to about a third of v3's (44
  against 128, 17 against 54) and loses 7 to 15 falls per seed. multiscale (B) keeps the falls on one seed (s5: 347
  and 203) and on that seed raises more UMAFall alarms than v3 (56 against 54). No seed does both.
- **Adding SisFall (setting A) did not help a wrist model.** For cnn_gru it raised the alarms (74 and 54 on average
  against 44 and 17) without saving falls; for multiscale it raised them further (133 and 96) for a half-fall gain
  on WEDA-FALL and one on UMAFall. SisFall is a waist recording; the two wrist sets are the target.
- **The spread between seeds is as large as the gaps to v3.** cnn_gru (B) spans 11 WEDA-FALL falls and 9 UMAFall
  falls across seeds; multiscale (B) spans 73 WEDA daily alarms. One seed, which is what every earlier candidate
  comparison in this repository had, cannot place a candidate against the rule.

**Decision (3 December 2026, on this table):** the bounded round is closed. No candidate is promoted; the shipped
fall model v3 stays in the product at its D-115 setting. The closest result, multiscale on seed s5 in setting B,
would need two fewer UMAFall daily alarms to pass on these sets and would then still need a further independent
hold-out, the clinical safety officer's review and the release tests re-pinned (section 3); a result that holds on
one seed of five is not a basis for any of that. Further laboratory training on these datasets is not justified
without a change of approach (a wrist-specific dataset of older adults' daily activities, or a model that uses the
watch's gyroscope, both outside this round).

## 3. What this round does not do

- It does not retrain or alter the shipped fall model v3 (`watch/app/src/main/assets/fall_model.tflite`,
  SHA-256 `2cab7c9b…3278`, pinned by `FallModelReleaseTest`).
- It measures laboratory recordings of simulated falls; nothing here is a clinical validation or a measurement on an
  older adult's wrist in a home.
- A candidate that passed the rule on these sets would still need a further independent hold-out, the clinical
  safety officer's review and the release tests re-pinned before it replaced v3.

Contains information from WEDA-FALL, which is made available under the ODC Attribution License. UMAFall: Casilari and
Santoyo-Ramón, CC BY 4.0. SisFall: Sucerquia, López and Vargas-Bonilla, CC BY 2.5.
