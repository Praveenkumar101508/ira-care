# IRA CARE Fall Model Safety and Release Decision Report

4 December 2026. Praveen Kamineti, Sravani Perni, Uday Kumar Dandaveni (IRA CARE, United Kingdom).

> IRA CARE is an early-stage smartwatch care platform for older people who live independently. It is in development, has not been deployed to real users, and is **not a medical device**. Nothing in this report is a clinical validation, an independent peer review or a statement of commercial readiness. Every figure is a measurement on recorded research datasets of simulated falls, reported exactly as measured.

## Executive decision

- **The shipped fall model v3, at its D-115 setting, stays in the product.** No candidate measured in this programme met the promotion rule on every held-out set.
- **Nothing is promoted on average accuracy.** The rule is asymmetric on purpose: a candidate must lose no fall the shipped pipeline catches, and raise fewer false alarms. A missed fall is the worse error for a person who lives alone.
- **The product is not clinically validated and is not released to real users.** Every figure is from recorded simulated falls. The release state is unchanged by this report.

## 1. What the model must do, and what a wrong answer costs

| Error | What happens in the chain | Who bears the cost | Mitigation built |
| --- | --- | --- | --- |
| Missed fall (false negative) | no countdown; the rule detector's 20 s still-window backstop may still raise it; otherwise the person relies on the Help button or the next check-in | the wearer, possibly unable to move | rule backstop (2.5 g, 20 s still), the Help button, scheduled check-ins, and the asymmetric promotion rule |
| False alarm (false positive) | a 30 s countdown asks the wearer first (10 to 120 s configurable); cancelling it reaches nobody; an unanswered countdown escalates after 10 s server grace | the wearer (one question); a carer only if nobody answers | same-impact suppression 1500 ms, one unresolved alert per person (D-092), idempotent SOS, confirmation stage available but off |
| Duplicate or lost alert | outbox with back-off, idempotency keys, delivery states | carer confusion or a missed call | delivery 3 tries, 20 s timeout; outbox back-off 5 s to 5 min; `ALARM_CHAIN_EVALUATION.md` |

## 2. The promotion rule and the evidence against it

A candidate replaces the shipped pipeline only if, on held-out participants it has never seen, it (1) loses no fall recording the shipped pipeline catches and (2) raises fewer false alarms on daily activities, on every dataset tested, with its design and thresholds frozen before the test data is scored (D-119's gate, applied to every candidate since).

| Candidate | Falls lost against the shipped pipeline | False alarms | Rule |
| --- | --- | --- | --- |
| v4 gate on IPqM-Fall | 9 of 1023 | 21 against 25 daily recordings | failed (1) |
| A: SisFall + UMAFall + WEDA-FALL | WEDA 35, UMAFall 12 | WEDA 32 against 128 | failed (1) |
| B: UMAFall + WEDA-FALL | WEDA 26, UMAFall 21 | WEDA 29 against 128 | failed (1) |
| C: WEDA-FALL only | WEDA 72, UMAFall 62 | WEDA 12 against 128 | failed (1) |
| Candidate round (section 3) | see the training report, section 5.6 |  | no setting passes |

## 3. The bounded candidate round

| Candidate | Seed | Setting | Threshold | Loses no fall v3 catches | Fewer daily alarms on both sets | Promotion rule |
| --- | --- | --- | --- | --- | --- | --- |
| v3_arch | screen | B | rule matching | no: 62 fewer falls caught | yes | fails |
| v3_arch | screen | B | matched shipped v3 | no: 8 fewer falls caught | yes | fails |
| cnn_wide | screen | B | rule matching | no: 64 fewer falls caught | yes | fails |
| cnn_wide | screen | B | matched shipped v3 | no: 18 fewer falls caught | yes | fails |
| tcn | screen | B | rule matching | no: 136 fewer falls caught | yes | fails |
| tcn | screen | B | matched shipped v3 | no: 5 fewer falls caught | no | fails |
| cnn_gru | screen | B | rule matching | no: 53 fewer falls caught | yes | fails |
| cnn_gru | screen | B | matched shipped v3 | no: 1 fewer falls caught | yes | fails |
| cnn_gru | s1 | B | rule matching | no: 58 fewer falls caught | yes | fails |
| cnn_gru | s1 | B | matched shipped v3 | no: 11 fewer falls caught | yes | fails |
| cnn_gru | s1 | A | rule matching | no: 50 fewer falls caught | yes | fails |
| cnn_gru | s1 | A | matched shipped v3 | no: 18 fewer falls caught | no | fails |
| cnn_gru | s2 | B | rule matching | no: 50 fewer falls caught | yes | fails |
| cnn_gru | s2 | B | matched shipped v3 | no: 15 fewer falls caught | yes | fails |
| cnn_gru | s2 | A | rule matching | no: 46 fewer falls caught | yes | fails |
| cnn_gru | s2 | A | matched shipped v3 | no: 5 fewer falls caught | yes | fails |
| cnn_gru | s3 | B | rule matching | no: 49 fewer falls caught | yes | fails |
| cnn_gru | s3 | B | matched shipped v3 | no: 16 fewer falls caught | yes | fails |
| cnn_gru | s3 | A | rule matching | no: 52 fewer falls caught | yes | fails |
| cnn_gru | s3 | A | matched shipped v3 | no: 8 fewer falls caught | yes | fails |
| cnn_gru | s4 | B | rule matching | no: 43 fewer falls caught | yes | fails |
| cnn_gru | s4 | B | matched shipped v3 | no: 7 fewer falls caught | yes | fails |
| cnn_gru | s4 | A | rule matching | no: 65 fewer falls caught | yes | fails |
| cnn_gru | s4 | A | matched shipped v3 | no: 10 fewer falls caught | yes | fails |
| cnn_gru | s5 | B | rule matching | no: 76 fewer falls caught | yes | fails |
| cnn_gru | s5 | B | matched shipped v3 | no: 9 fewer falls caught | yes | fails |
| cnn_gru | s5 | A | rule matching | no: 24 fewer falls caught | yes | fails |
| cnn_gru | s5 | A | matched shipped v3 | no: 8 fewer falls caught | no | fails |
| multiscale | screen | B | rule matching | no: 86 fewer falls caught | yes | fails |
| multiscale | screen | B | matched shipped v3 | no: 2 fewer falls caught | yes | fails |
| multiscale | s1 | B | rule matching | no: 114 fewer falls caught | yes | fails |
| multiscale | s1 | B | matched shipped v3 | no: 1 fewer falls caught | no | fails |
| multiscale | s1 | A | rule matching | no: 85 fewer falls caught | yes | fails |
| multiscale | s1 | A | matched shipped v3 | no: 4 fewer falls caught | no | fails |
| multiscale | s2 | B | rule matching | no: 111 fewer falls caught | yes | fails |
| multiscale | s2 | B | matched shipped v3 | no: 3 fewer falls caught | yes | fails |
| multiscale | s2 | A | rule matching | no: 70 fewer falls caught | yes | fails |
| multiscale | s2 | A | matched shipped v3 | no: -1 fewer falls caught | no | fails |
| multiscale | s3 | B | rule matching | no: 86 fewer falls caught | yes | fails |
| multiscale | s3 | B | matched shipped v3 | no: -1 fewer falls caught | yes | fails |
| multiscale | s3 | A | rule matching | no: 73 fewer falls caught | yes | fails |
| multiscale | s3 | A | matched shipped v3 | no: 0 fewer falls caught | no | fails |
| multiscale | s4 | B | rule matching | no: 97 fewer falls caught | yes | fails |
| multiscale | s4 | B | matched shipped v3 | no: -7 fewer falls caught | yes | fails |
| multiscale | s4 | A | rule matching | no: 53 fewer falls caught | yes | fails |
| multiscale | s4 | A | matched shipped v3 | yes | no | fails |
| multiscale | s5 | B | rule matching | no: 96 fewer falls caught | yes | fails |
| multiscale | s5 | B | matched shipped v3 | yes | no | fails |
| multiscale | s5 | A | rule matching | no: 55 fewer falls caught | yes | fails |
| multiscale | s5 | A | matched shipped v3 | no: 1 fewer falls caught | no | fails |

No setting passed. The round is closed: the directive allows one bounded round, and repeating it on the same datasets is not justified.

## 4. Measured, targeted, and still to be validated physically

| Claim | Status | Evidence |
| --- | --- | --- |
| The shipped pipeline catches most simulated falls on wrist datasets it never saw | **measured** | WEDA 0.9914, UMAFall 0.9567, IPqM-Fall 0.905 |
| It raises false alarms often on laboratory daily-activity protocols | **measured** | 78.5 / h WEDA young, 86.9 / h WEDA older, 2.24 / h IPqM-Fall |
| A false alarm costs the wearer one question and the carer nothing when answered | **built and unit-tested**; not measured with real wearers | 104 watch tests; emulator journeys; `ALARM_CHAIN_EVALUATION.md` |
| Fewer false alarms without losing falls | **research target**, not met by any candidate | sections 2 and 3 |
| Detection on the product's watch, on the wrist of an older adult, in a home | **future physical validation**; no deliberate fall by anyone | `docs/device/ORDINARY_WEAR_PROTOCOL.md` (ordinary wear only; falls replayed as synthetic traces) |
| Clinical validation, independent review, commercial readiness | **not claimed** | – |

## 5. Release decision

1. **Fall model v3 stays shipped** (`watch/app/src/main/assets/fall_model.json`, TFLite SHA-256 pinned by `FallModelReleaseTest`).
2. **No candidate is promoted.** The research round is closed; further laboratory training on the same datasets is not justified.
3. **The confirmation stage stays off** (D-110). The rule backstop stays on.
4. **Any future change** needs a frozen protocol, a further independent hold-out set, the asymmetric rule met on every set, the clinical safety officer's review, and the release tests re-pinned. Average accuracy is not a reason.
5. **Physical validation is a separate requirement** with its own protocol; nobody is asked to fall and the watch is never dropped on purpose.

## 6. For the clinical safety officer and the owner

- The false-alarm rate on recorded daily activity is the main operational risk of the shipped model: on WEDA-FALL's older adults it is 86.9 alarms an hour of protocol activity. The chain turns each into one question to the wearer. Whether that is acceptable for the people IRA CARE serves is a product and clinical decision, not a modelling one.
- D-115 recorded that the 1.6 g candidate level raises most of its daily-activity alarms around a bed, and that whether that cost is acceptable is a clinical-safety judgement (I.j), not an engineering one.
- The ordinary-wear protocol on a stand-in Galaxy Watch 4 (Stage 7) is the first step toward measuring false alarms per hour of real wear, which no dataset here gives.

## 7. Evidence index

| Document | Path |
| --- | --- |
| Training and evaluation report | `docs/evaluation/IRA_CARE_FALL_MODEL_TRAINING_AND_EVALUATION_REPORT.md` |
| Appendices A to D | `docs/evaluation/WEDA-FALL_report.md`, `UMAFall_report.md`, `SisFall_report.md`, `IPqM-Fall_report.md` |
| Alarm chain | `docs/evaluation/ALARM_CHAIN_EVALUATION.md` |
| Model cards and decisions | `docs/ai/fall/MODEL_CARD_V3.md`, `V4_IPQM_RESULT.md`, `LOWIMPACT_CANDIDATE.md`, `docs/DECISIONS.md` (D-080, D-110, D-115, D-119) |
| Evidence files | `docs/evidence/training/fall_experiments_2026-12-03_sisfall.json`, `docs/evidence/training/fall_reports_2026-12-03_sisfall.json`, `docs/evidence/training/fall_reports_2026-12-01.json`, `docs/evidence/training/fall_reports_2026-12-02_corrected.json`, `docs/ai/fall/ipqm_eval.json`, `docs/ai/fall/IPQM_FALL_FROZEN_PROTOCOL.json`, `docs/ai/fall/results_v3.json`, `docs/ai/fall/fall_model_v2.json`, `docs/evidence/eval/alarm_chain_2026-12-03.json`, `docs/ai/fall/split_manifest_experiments.json`, `docs/ai/fall/split_manifest_reports.json`, `docs/evidence/training/COMPUTE_LEDGER_2026-12-03.md`, `docs/evidence/training/fall_candidates_2026-12-03_screening.json`, `docs/evidence/training/fall_candidates_2026-12-03_shortlist.json` |
