# Fall experiments with SisFall (3 December 2026)

**Data.** The owner's private Kaggle dataset `sisfall`: the official SisFall release, uploaded unpacked.
- 4,700 files, 4,505 recordings.
- Manifest sha256 `de20fb04e820a57ae6c769722c72df45b336a37ca5ca79c9398732836e519846`: every file's path and sha256,
  in sorted order. There was no zip to checksum.
- Terms confirmed in writing by the SisFall authors on 26 November 2026 (`docs/datasets/LICENCES.md`, F1.f).
- Nothing of the data left the kernel or is committed.

**Run.** `scripts/training/fall_experiments.py`, Experiments A, B, C and G, on Kaggle CPU. Kernel
`ira-care-fall-experiments` version 3, 3,360 s, repository commit of pull request 207.

**Evidence.** `docs/evidence/training/fall_experiments_2026-12-03_sisfall.json`.

**Fixed in advance.** The protocol is the one written on 1 December, before any result:
- 7 subject-wise folds; WEDA-FALL's 11 older participants are never trained on;
- the threshold is chosen on validation subjects;
- scoring is per recording.

## The shipped model v3 against the candidates, on the same held-out people

| Model (trained on) | WEDA-FALL falls caught | WEDA-FALL daily recordings alarmed | Older adults' false alarms / h | UMAFall falls caught | UMAFall daily recordings alarmed |
| --- | --- | --- | --- | --- | --- |
| **Shipped v3** (BITS-2 and UCI HAR) | **347 / 350 (0.991)** | 128 / 462 (78.5 / h) | 86.9 | **199 / 208 (0.957)** | 54 / 536 (32.6 / h) |
| A (SisFall + UMAFall + WEDA-FALL) | 312 / 350 (0.891) | 32 / 462 (18.2 / h) | 5.8 | 187 / 208 (0.899) | 14 / 536 (6.3 / h) |
| B (UMAFall + WEDA-FALL) | 321 / 350 (0.917) | 29 / 462 (16.5 / h) | 1.5 | 178 / 208 (0.856) | 8 / 536 (3.6 / h) |
| C (WEDA-FALL only) | 275 / 350 (0.786) | 12 / 462 (6.8 / h) | 0.0 | 137 / 208 (0.659) | 15 / 536 (7.7 / h) |

Shipped v3 on SisFall itself (all 38 subjects):
- falls caught: 1,613 of 1,798 (0.897);
- young participants' daily recordings alarmed: 260 of 1,809 (32.0 an hour);
- older participants' daily recordings alarmed: 21 of 898 (4.2 an hour).

## Generalisation: trained on two datasets, tested on the third

| Tested on | Trained on | Falls caught | Daily recordings alarmed |
| --- | --- | --- | --- |
| WEDA-FALL | SisFall + UMAFall | 335 / 350 (0.957) | 180 / 462 (123.4 / h); older 67.9 / h |
| UMAFall | SisFall + WEDA-FALL | 186 / 208 (0.894) | 27 / 536 (14.1 / h) |
| SisFall | UMAFall + WEDA-FALL | 1,058 / 1,798 (0.588) | young 127 / 1,809 (17.4 / h); older 3 / 898 (0.8 / h) |

The WEDA-FALL generalisation model's threshold came out at 0.05, the bottom of the range: on its validation
subjects nothing higher kept the rule detector's recall. That is why it alarms so often.

## Decision: no candidate is promoted

The promotion rule (D-119, the v4 gate) requires that a candidate **loses no fall** the shipped pipeline catches,
and has fewer false alarms. On the same held-out people:
- **A**, the all-data candidate, catches 35 fewer WEDA-FALL falls (312 against 347) and 12 fewer UMAFall falls
  (187 against 199). It cuts false alarms by about three-quarters (WEDA-FALL 32 against 128 daily recordings;
  older adults 5.8 against 86.9 an hour).
- **B** and **C** lose more falls still.

Every candidate trades missed falls for fewer false alarms. For a fall alarm, a missed fall is the worse error.
**The shipped v3 stays.**

## What SisFall shows

- **The false-alarm problem is real and measurable.** The shipped v3 alarms on a quarter of WEDA-FALL's daily
  recordings (78.5 an hour) and 86.9 an hour for its older participants. Training on the three datasets brings that
  to 5.8 an hour for the older group. That is the size of the prize, if the falls lost can be won back, for example
  with a confirmation stage after the model.
- **Datasets differ.** A model trained on WEDA-FALL and UMAFall catches only 59 % of SisFall's falls.
  Cross-device generalisation is the main open risk, as on UMAFall and WEDA-FALL before.
- **These are young volunteers' simulated falls and research sensors,** not older adults or the product's watch.
  They do not show clinical accuracy.

## The per-dataset reports (5-fold, `scripts/training/fall_reports.py`)

The reports were re-rendered on 3 December 2026 with SisFall, from `fall_reports_2026-12-03_sisfall.json`
(kernel `ira-care-fall-reports` version 3, 5,445 s): `WEDA-FALL_report.md`, `UMAFall_report.md` and the new
`SisFall_report.md`, each with its PDF.

| Tested on | Within itself | Trained on the other two | Combined |
| --- | --- | --- | --- |
| WEDA-FALL | 294 / 350 caught, 11 / 462 alarmed | 293 / 350, 50 / 462 | 283 / 350, 20 / 462 |
| UMAFall | 199 / 208, 35 / 536 | 193 / 208, 53 / 536 | 195 / 208, 36 / 536 |
| SisFall | 1,741 / 1,798, 143 / 2,707 | 940 / 1,798, 87 / 2,707 | 1,717 / 1,798, 49 / 2,707 |

UMAFall's within-dataset figures moved from 176 / 208 and 7 alarms (2 December) to 199 / 208 and 35 alarms, with
nothing in the method changed. The seeded random state is shared across datasets in order, and SisFall's presence
changed how much of it was used before UMAFall's folds. These per-dataset estimates are sensitive to random state;
compare candidates only within one run.

Corrected on 3 December 2026: each experiment, fold and training stage now draws from its own seed, and the
participant folds come from a committed manifest, so one dataset's presence cannot move another's result
(`docs/ai/fall/REPRODUCIBILITY.md`). The figures above were measured with the shared state and stand as measured.
