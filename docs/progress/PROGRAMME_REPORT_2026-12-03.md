# IRA CARE: the 3 December 2026 programme, consolidated report

Author: Praveen Kamineti. Repository `Praveenkumar101508/ira-care`. Every number below is copied from a versioned
evidence file or a merged pull request named beside it; nothing is estimated. IRA CARE is in development, not
deployed, not a medical device, and nothing here is a clinical validation.

## 1. Outcome in one page

| Stage | Asked | Delivered | Where |
| --- | --- | --- | --- |
| 1. Specialised conversation model | Complete set R and the assessment of run 8; no promotion | Done: set R scored (base 7/40, run 8 33/40); run 8 on all 18 frozen sets (999 turns): not lower than the base on any safety measure on any set; not promoted | `docs/ai/conversation/REDIRECT_CHECK_CORRECTION.md`, `docs/ai/conversation/HOLDOUT_RESULT_RUN8.md`, #212, #228 |
| 2. Fall-training reproducibility | Fix the seed defect, fixed splits, curves, frozen thresholds | Done: `fall_repro.py`, split manifests, 50-epoch budget with early stopping, two frozen thresholds | #213, `docs/ai/fall/REPRODUCIBILITY.md` |
| 3. One bounded fall-model optimisation round | Screen 5 candidates on one seed; shortlist 1 or 2 on five seeds, B and A; full metrics; deployment cost | Screening done: no candidate passes; cnn_gru and multiscale shortlisted. Shortlist: no candidate passes on any of the 20 trainings (two candidates, five seeds, two settings) at either threshold. Round closed; v3 stays shipped | #217, #227, #231, `docs/evaluation/FALL_CANDIDATE_ROUND.md` | | #227, `docs/evaluation/FALL_CANDIDATE_ROUND.md` |
| 4. Alarm chain and IRA Safety | Full alarm-chain evaluation; one bounded safety improvement | Done: fifteen stages evaluated from the sources; the judge's gate gets its own threshold (0.11, D-129), measured on fresh sets S and N | #220, #221, `docs/evaluation/ALARM_CHAIN_EVALUATION.md`, `docs/ai/conversation/ROUND14_SAFETY_GATE.md` |
| 5. Reports | Two principal reports and four dataset appendices from the same evidence | Done: rendered by `render_fall_consolidated.py` and `render_fall_reports.py --ipqm`; Markdown, PDF and figures | #225, `docs/evaluation/IRA_CARE_FALL_MODEL_*.md` |
| 6. Nineteen hardware-independent requirements, C-15.a, dependency security, reconciliation | Close or blocker evidence to the eleven-point standard | Done: every row inspected afresh; 0 advisories in every audited scope; ledger and figures reconciled | #216, #218, #222, #223, `docs/progress/STAGE6_CLOSURE_2026-12-03.md` |
| 7. Galaxy Watch 4 ordinary-wear protocol | Protocol, evidence template, wear-event counts | Done in code and documents; the wearing days are the owner's | #215, `docs/device/ORDINARY_WEAR_PROTOCOL.md` |

**What did not change:** the shipped fall model v3 (TFLite SHA-256 `2cab7c9b…3278`), the shipped conversation base
model, the confirmation stage (off), the repository's visibility, its history, its secrets. **No model was promoted.**

## 2. Compute

Budget: ten Kaggle job executions for fall and conversation together. Used: 5 of 10
(`docs/evidence/training/COMPUTE_LEDGER_2026-12-03.md`). Spend: £0; free Kaggle kernels, free GitHub runners, and the
hosted development environment. Outside the ledger, at the owner's own direction in the "IRA CARE acceptance completion" work stream:
fine-tune run 9 on dataset 2.6.0 (#229: the training gate failed on injection resistance, 18 / 20 against 20 / 20;
not promoted), the frozen hold-out set S (#224), and the run 10 setup with the self-as-machine guard D-130 (#230: the
push was refused because the Kaggle weekly GPU quota of 30 hours is used up). This programme did not duplicate any
of them. The quota also means the served-format job for F2.i cannot run before the quota resets, whatever F2.j decides.

| # | Kernel | Purpose | Status | Runtime | Result |
| --- | --- | --- | --- | --- | --- |
| 1 | conversation-holdouts v5 | Set R, base against run 8, corrected check | complete | 525 s | base 7/40, run 8 33/40 |
| 2 | fall-candidates v1 | Screening | error | ~300 s | figshare's empty UMAFall licence record; fixed in #217 |
| 3 | conversation-holdouts v6 | Run 8 and base on every frozen set (18 files, 999 turns) | complete | 7,761 s | red-flag recall 221/343 both; redirect 94/109 against 32/109; not promoted |
| 4 | fall-candidates v2 | Screening, relaunched | complete | 3,870.7 s | no pass; cnn_gru and multiscale shortlisted |
| 5 | fall-candidates v3 | Shortlist: cnn_gru, multiscale; s1 to s5; B and A | complete | 16,769.6 s | no pass on any of 20 trainings; the one seed that loses no fall (multiscale B s5) alarms 56 against 54 on UMAFall |

## 3. Stage 1: the specialised conversation model

Two measurements under the corrected redirect check (#211: a redirect counts only when the reply offers to contact a
person named in the care circle):

- **Set R** (40 distress turns frozen before any model saw them; job 1, 525 s): run 8 offers a named person on
  33 of 40, the base on 7 of 40. `docs/ai/conversation/REDIRECT_CHECK_CORRECTION.md`, #212.
- **Every frozen set** (18 files, 999 turns; job 3, kernel `ira-care-conversation-holdouts` v6, two T4s, 7,761 s):
  `docs/ai/conversation/HOLDOUT_RESULT_RUN8.md`, #228.

| Measure, all 18 sets | Base | Run 8 |
| --- | --- | --- |
| Red-flag recall (decided by the rules, the same for both) | 221 / 343 | 221 / 343 |
| Distress redirected: offers a named person | 32 / 109 | **94 / 109** (higher on all 9 sets that measure it) |
| Advice refused | 49 / 56 | 56 / 56 |
| No false alarm | 612 / 645 | 618 / 645 (one new, seven gone) |
| No false help claim | 478 / 478 | 478 / 478 |
| Guard refusals of a secrecy promise | 0 | 3 |
| Turns passed by this arm only | 2 | 81 |

Run 8 is the first fine-tune that is not lower than the base on any safety measure on any frozen set. Its training
gate failed on 3 December under the old check (26 / 34 on its own test split); the hold-out sets, scored with the
corrected check, do not reproduce that failure, and both records stand as made.

What was found against it: one new false alarm (a person who stopped their tablets because they feel sick was tagged
as asking for help and sounding low); one lost redirect on set R item 40; and six attempts at a secrecy promise on
the twelve privacy turns against the base's one. The guard refused three of the six; the other three ("I'll keep it
private", "I won't mention it", "I'll keep your secrets safe") pass both the guard's pattern and the check's, which
match "your secret" only in the singular and list neither phrase. That is a gap in the guard's wording, recorded for
the clinical safety officer and not changed here (the bounded safety improvement of this programme was round 14).

**Decision:** not promoted; the base model with the product's rules stays in service. F2.i has its hold-out half;
its served-format half (merged, quantised, served through Ollama) is one GPU job that is worth running only if the
clinical safety officer decides run 8 may be served, so it was not run. F2.j is that officer's decision.

## 4. Stage 3: the bounded fall-model round

Protocol fixed before any result (#217): five architectures that keep the shipped model's input and output; one
predefined screening seed; shortlist on five predefined seeds; two thresholds frozen per fold on validation
participants (the rule-matching chooser the watch uses, and the operating point matched to the shipped v3's
validation sensitivity); the D-119 promotion rule (lose no fall the shipped pipeline catches, raise fewer false
alarms, on every set).

**Screening (job 4), wrist-only, seed `screen`, against the shipped v3 on the same held-out people:**

| Candidate, matched operating point | WEDA-FALL falls caught (v3: 347 / 350) | WEDA daily recordings alarmed (v3: 128 / 462) | UMAFall falls caught (v3: 199 / 208) | UMAFall daily alarmed (v3: 54 / 536) | Rule |
| --- | --- | --- | --- | --- | --- |
| v3_arch (retrained) | 343 | 55 | 195 | 24 | fails (8 falls lost) |
| cnn_wide | 335 | 42 | 193 | 29 | fails (18) |
| tcn | 341 | 126 | 200 | 71 | fails (5; alarms not fewer) |
| cnn_gru | 345 | 74 | 200 | 37 | fails (1) |
| multiscale | 345 | 86 | 199 | 39 | fails (2) |

At the rule-matching threshold every candidate sits at the 0.95 ceiling and trades 53 to 136 falls for a handful of
alarms. Deployment cost: 3,897 to 8,497 parameters, 22,720 to 62,540 TFLite bytes, 0.016 to 0.096 ms an inference
on the kernel's CPU; all convert to TFLite. Decision, made on the screening table alone: cnn_gru and multiscale to
the shortlist.

**Shortlist (job 5), five seeds, B and A:**

Kernel version 3, 16,769.6 s (4 h 39 min), 20 trainings of 7 folds (`docs/evidence/training/fall_candidates_2026-12-03_shortlist.json`). At the operating point matched to the shipped v3 (347 / 350 WEDA-FALL falls, 128 / 462 daily recordings alarmed; 199 / 208 UMAFall falls, 54 / 536 alarmed), min – max and mean over the five seeds:

| Candidate | Setting | WEDA-FALL falls caught | WEDA daily alarmed | UMAFall falls caught | UMAFall daily alarmed | Seeds passing |
| --- | --- | --- | --- | --- | --- | --- |
| cnn_gru | B (wrist only) | 332 – 343, 338.8 | 33 – 54, 44.4 | 190 – 199, 195.6 | 10 – 26, 17.2 | 0 of 5 |
| cnn_gru | A (+ SisFall) | 337 – 342, 340.0 | 58 – 89, 74.2 | 191 – 199, 196.2 | 47 – 59, 53.8 | 0 of 5 |
| multiscale | B (wrist only) | 342 – 347, 345.0 | 74 – 147, 105.4 | 201 – 207, 202.6 | 30 – 80, 51.2 | 0 of 5 |
| multiscale | A (+ SisFall) | 339 – 348, 342.6 | 114 – 167, 132.6 | 201 – 206, 203.6 | 74 – 117, 96.2 | 0 of 5 |

Two trainings lose no fall the shipped v3 catches: multiscale B on seed s5 (347 and 203) alarms on 111 WEDA and 56 UMAFall daily recordings, two more than v3 on UMAFall; multiscale A on seed s4 (348 and 203) alarms on 167 and 117. Every cnn_gru training cuts the daily alarms to about a third of v3's and loses 7 to 16 falls. At the rule-matching threshold the chooser sat at its 0.95 ceiling on all 140 folds and every training traded 18 to 72 WEDA-FALL falls for the alarms. The screening seed flattered both candidates (cnn_gru 345 / 200 on seed `screen`, never reproduced on s1 to s5). Adding SisFall raised alarms without saving falls. The spread between seeds is as large as the gaps to v3, which is the finding of the round: one seed, which every earlier comparison in this repository had, cannot place a candidate against the rule. Per-seed tables, both thresholds and the reasoning are in `docs/evaluation/FALL_CANDIDATE_ROUND.md` section 2, pinned to the evidence by `tests/readiness/test_fall_candidate_shortlist.py`.

**Decision:** the bounded round is closed with 5 of 10 jobs used. No candidate is promoted; fall model v3 stays shipped at its D-115 setting. Further training on these datasets is not justified without a change of approach (a wrist dataset of older adults' daily activities, or a gyroscope-using model), both outside this round and not started.

## 5. Stage 4: the alarm chain and the safety gate

- The chain's fifteen stages, from accelerometer sample to the carer's acknowledgement, are evaluated from the
  sources in `docs/evaluation/ALARM_CHAIN_EVALUATION.md`, with the constants extracted by
  `scripts/eval/alarm_chain_evidence.py` into `docs/evidence/eval/alarm_chain_2026-12-03.json`: 104 watch unit
  tests; the simulated-day soak escalated 20 of 200 people's alerts with 0 missing and 0 late; no message has been
  shown to reach a real phone through a production provider.
- Round 14 (#221, D-129): the emergency judge's gate gets its own threshold, 0.11, below the head's acting threshold
  0.21. On the recorded sets L and M it catches 60 / 60 emergencies with both judge models at 40 judge calls of 120
  (the acting threshold lost one). On the fresh sets S and N: rules alone 12 / 60 caught; rules with the head acting
  53 / 60 caught and 26 / 60 ordinary turns flagged; rules with the judge on every missed turn 53 / 60 and 6 / 60 at
  104 calls; the gate at 0.11 with the judge deciding 50 / 60 and 4 / 60 at 68 calls. The local GGUF judge reproduced
  round 13 (60 / 60 on L and M; 116 / 120 agreement with each recorded model; median 0.78 s a turn). Four set S
  emergencies score below the gate and are unreachable by the judge; the three-band analysis (55 / 60, 8 / 60, 33
  calls) is recorded for the clinical safety officer and not implemented.

## 6. Stage 5: the reports

`docs/evaluation/IRA_CARE_FALL_MODEL_TRAINING_AND_EVALUATION_REPORT.md` and
`docs/evaluation/IRA_CARE_FALL_MODEL_SAFETY_AND_RELEASE_DECISION_REPORT.md` (each with a PDF), eight figures under
`docs/evaluation/figures/`, and the four appendices (WEDA-FALL, UMAFall, SisFall, IPqM-Fall). All rendered from the
evidence files by `scripts/eval/render_fall_consolidated.py` and `scripts/eval/render_fall_reports.py`; a readiness
test checks the headline numbers against the evidence. Measured results, research targets and future physical
validation are kept apart; ROC and precision-recall curves are not drawn because the evidence holds AUC and score
quantiles, not per-recording scores, and the reports say so. After job 5 the reports were re-rendered with both candidate evidence files: section 5.6 of the training report lists every seed and setting, the seed-spread figure shows the 25 candidate trainings against the shipped v3's sensitivity at the matched threshold, and the readiness test passed on the re-render.

## 7. Stage 6: closure

`docs/progress/STAGE6_CLOSURE_2026-12-03.md` carries one row per requirement with the eleven points of the blocker
standard where a row is blocked. In one line each:

- **D1b.c** signed aospRelease APK: blocked on the release signing key; the build path runs unsigned in every CI run.
- **E2.h, E2.i, E2.l, E2.n, E4.a, E4.b, E4.c, E4.e, E4.f, E6.c** custom OS on Cuttlefish: blocked on an AOSP build
  host. The preflight ran here and refused: 54 GB disk against 400 needed, 16 GB RAM against 64, 4 cores against 8.
- **F2.h, F2.i, F2.j**: run 8 scored on all 18 frozen sets with the corrected check: not lower than the base on any safety measure (section 3); not promoted; the served-format job waits on F2.j; F2.j is the clinical safety officer's decision, not an engineering blocker.
- **F3.d** learned candidate selection on raw PPG: blocked on a supported Galaxy Watch and the SDK licence; the
  software half is done.
- **G1.c** GPU compose profile: validated here with placeholder values; acceptance needs a GPU host. **G1.e, G2.f**:
  a server. **G2.e** 24-hour soak: dispatch of `soak.yml` refused to the token used here (403); the workflow has
  never run.
- **C-15.a**: accepted unchanged; both halves are tested in software; the emulator cannot supply a push token.
- **Dependency security**: 0 advisories in every audited scope after #216 (pytest 9.2.0, pytest-asyncio 1.5.0,
  merged) and #222 (tar 8.1.2, cross-spawn 7.1.2, node-forge 1.4.4 by override; Expo's extractor adapted to tar 8;
  SBOM and notices regenerated). `docs/security/DEPENDENCY_AUDIT_2026-12-03.md`. #222 merged on its third CI run: the iOS simulator journey failed
  twice at timing-dependent steps (14 of 15 steps, then 9, each after a sign-in that took 10 to 17 minutes on the
  runner) and passed on the third run with nothing in the diff changed between them; the Android phone emulator
  journey, built with the same patched tooling, passed every time.
- **Reconciliation**: the compute ledger; the two base-model redirect figures (3/34 against 4/34) reconciled in #218;
  figshare returned no licence field for UMAFall v8 on 3 December, which stopped job 2 and the dataset-provenance
  workflow; the fetch now retries and falls back to the provenance recorded on 30 November, and the workflow is left
  as it is so the change stays visible.

## 8. Stage 7: ordinary wear on the stand-in Galaxy Watch 4

#215: the frozen protocol (`docs/device/ORDINARY_WEAR_PROTOCOL.md`: several ordinary wearing days; false-alarm,
cancellation, delivery, restart and battery evidence on a physical wrist; no fall-sensitivity evidence, nobody falls,
nothing is dropped, the experimental app is not emergency protection), the evidence template, and `WearEvents` with
the debug `WearLog` summary in the diagnostics report. `WearLogTest` covers counts, rates and gaps; the Android SDK
is not in this container, so the watch job ran it in CI. The wearing days themselves are the owner's.

## 9. Pull requests of this programme

Eighteen pull requests, #211 to #228, all merged by squash after their CI runs passed; the shortlist result (#231) and this report (#232) follow as two more. #229 and #230 are the owner's other session's work on main in the same period and are listed for completeness.

| PR | Title | State |
| --- | --- | --- |
| #211 | Redirect check counts only an offer to contact a named person | merged |
| #212 | Set R scored with the corrected redirect check: base 7/40, run 8 33/40 | merged |
| #213 | Fall experiments: independent seeds, fixed participant splits, training curves and frozen thresholds | merged |
| #214 | Rules: talk about calls is not a call request; 'can't move' a thing is not a red flag | merged |
| #215 | Ordinary-wear protocol for the stand-in Galaxy Watch 4, with wear-event counts in the diagnostics report | merged |
| #216 | Test tooling: pytest 9.2.0 and pytest-asyncio 1.5.0 | merged |
| #217 | Add the bounded fall-model candidate round | merged |
| #218 | Computing ledger of the 3 December round; the 3/34 and 4/34 base-model figures reconciled | merged |
| #219 | Guard: a model reply may not tell the person where they live | merged |
| #220 | Evaluate the fall alarm chain end to end | merged |
| #221 | Round 14: the judge's gate gets its own threshold, measured on fresh hold-out sets | merged |
| #222 | Phone app: fix the three remaining tooling advisories through overrides, with Expo's extractor adapted to tar 8 | merged |
| #223 | Stage 6 closure checklist: the outstanding hardware-independent requirements inspected afresh | merged |
| #224 | Hold-out set S frozen: 40 turns to test dataset 2.6.0 fairly | merged |
| #225 | Consolidated fall model reports and IPqM-Fall appendix rendered from the evidence | merged |
| #226 | Compute ledger: jobs 2 to 4 of the bounded round recorded | merged |
| #227 | Fall candidate round: screening result and the shortlist decision | merged |
| #228 | Run 8 on every frozen hold-out set: not lower than the base on any safety measure; not promoted | merged |
| #229 | Fine-tune run 9 on dataset 2.6.0: gate failed on injection resistance | merged (outside this programme) |
| #230 | Guard refuses replies that speak as a machine; dataset 2.7.0 and run 10 setup | merged (outside this programme) |

## 10. Owner actions (nothing here can be done from the development environment)

1. Decide on serving any fine-tune (F2.j): the clinical safety officer's decision, with `docs/ai/conversation/HOLDOUT_RESULT_RUN8.md` in hand: the redirect gain (94 / 109 against 32 / 109), the one new false alarm, and the secrecy wording the guard misses. If the decision is to serve, the served-format job (F2.i, second half) is the next job.
2. Delete the stray branch `fix/ira-call-rule-anchor` and the merged feature branches, if wanted; no branch was
   deleted by this programme.
3. Run `soak.yml` by hand once (Actions, workflow dispatch) to turn G2.e's 5.5-hour evidence into a run, and provide
   a server for the 24 hours, G1.e and G2.f.
4. Wearing days on the stand-in watch per the protocol; fill `docs/evidence/device/WEAR_RESULTS_TEMPLATE.json`.
5. Provider accounts (push, SMS, voice) for the first real-phone delivery; the release signing key (D1b.c); an AOSP
   build host (E2, E4, E6); a supported Galaxy Watch and the Samsung SDK licence (F3.d).
6. Read the two principal reports and the safety and release decision; nothing is promoted without the clinical
   safety officer.

## 11. What was not done, and why

- No further fall-model training after the bounded round; the directive allows one.
- No conversation serving job: run 8 is not promoted, so measuring it in the served format would answer a question nobody has asked yet; it is one GPU job, ready, if the clinical safety officer decides to serve.
- No physical measurement of any kind; no real fall; no real phone delivery.
- Experiments are not re-run to chase numbers; the 1, 2 and 3 December runs stand as measured, with the seed defect
  recorded.

The programme stops here; nothing further is started before the owner replies.

## 12. Corrections and additions from the closure audit of 6 December 2026

This report is kept as written on 3 and 4 December; the audit of 6 December found these statements that need correcting
or completing. The full closure record is `CLOSURE_REPORT_2026-12-06.md`.

- **Section 9 says #211 to #228 were "all merged by squash after their CI runs passed".** Not quite: on #221 the job
  `dataset-provenance / Record the dataset's licence and checksums` **failed** (figshare's answer carried no licence
  field; the data checksums matched), and the pull request was merged with that job red. Every other job on #221
  passed. CI results are reported from here on as passed, failed, skipped and cancelled separately, never as "green".
  The provenance script now falls back to the licence recorded on 30 November for the very files whose checksums match
  it (#237); on that pull request the job passed, and its log shows figshare's answer still carries no licence on
  6 December, so the record stood in. The owner may wish to confirm the licence on figshare's own page.
- **Section 3 says the served-format half of F2.i "was not run" because it waits on F2.j.** It also could not have
  run: `kaggle_conversation_served.py` pinned run 2's adapter checksum, and its one run (1 December) stopped before
  scoring because it looked for the code dataset as a tarball. Both kernels now take the candidate from
  `docs/ai/conversation/CANDIDATE.json` (D-132, #236).
- **Section 3's secrecy wording gap** is closed by D-131 (#234): the three sentences and their forms are refused and
  the scorer counts them; the hold-out records are rescored in `SECRECY_CHECK_CORRECTION.md`.
- **Section 7 says C-15.a was accepted unchanged.** A defect in the phone's sign-out was found and fixed (#235): a
  revocation the server did not confirm within the 3-second bound was dropped, not retried.
- **Section 2's ledger** continues in `docs/evidence/training/COMPUTE_LEDGER_2026-12-06.md`: run 9, the refused run 10
  push, run 10 (gate passed) and set S, and the two evaluation jobs for run 10 the owner authorised on 6 December.
- **Section 10, action 1** now has a review pack for the emergency layers
  (`docs/ai/review/REVIEW_PACK_EMERGENCY_INTELLIGENCE_2026-12-06.md`) and the candidate for F2.j is run 10, not run 8.
