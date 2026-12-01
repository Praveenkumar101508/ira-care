# IRA CARE completion register

The single place that says, for every requirement in the owner's master directive (25 November
2026), what exists, what proves it, and what is still missing. The detailed safety findings and
their negative controls are in `REMEDIATION.md`; this register points to them.

Started 25 November 2026. **Keep it current:** a change to a row's status needs its evidence, and the
matching atomic requirements in `requirements.json`, in the same pull request.

## Status words

These are the only words used, and each means exactly this:

| Status | Meaning |
|---|---|
| **not started** | No work in this programme yet. |
| **pre-existing** | Built before this programme (rounds 1 to 4). Not re-verified here unless stated. |
| **in progress** | A branch or PR exists; not merged. |
| **implemented** | Merged code. |
| **unit tested** | Merged, with automated tests that run without a database or device. |
| **integration tested** | Merged, with tests against a real PostgreSQL. |
| **browser tested** | Exercised in a real browser. |
| **emulator tested** | Run on an Android emulator or Cuttlefish. |
| **trained** | A model was trained, with a dated run. |
| **evaluated** | A model was measured on held-out data, with numbers and the commit they came from. |
| **device tested** | Run on a physical watch or phone. |
| **needs external** | Blocked by something outside the software: hardware, credentials, a contract, a permission, money, or qualified review. The row says which. |

Nothing is marked done because code or a document exists.

## Completion

Completion is no longer scored from this register's rows. It is measured from
`docs/progress/requirements.json`: a fixed, versioned list of atomic requirements, each with
one register row as its parent, one state and the evidence for it. `scripts/completion_summary.py`
checks the rules (documents and configuration checks never count as acceptance; verification needs
database, browser, emulator, model-evaluation or device evidence; every file it names exists; blocked
items stay in every denominator) and reports seven separate measures. `--snapshot <label>` appends a
dated record to `docs/progress/completion_history.json`, which is append-only.

The numbers below are quoted from one dated snapshot, so they stay true when later pull requests
change the requirements; run the script for the current figures.

At snapshot **main after #123**, `83aaf48` (recorded 2026-11-26, requirements 1.7.0):

| Measure | Done / total | % |
|---|---|---|
| Hardware-independent software implementation | 174 / 190 | 91.6 % |
| Hardware-independent software acceptance | 153 / 190 | 80.5 % |
| Software verification | 74 / 205 | 36.1 % |
| AI development (accepted, area ai) | 35 / 46 | 76.1 % |
| OS development (accepted, area os, hardware-independent) | 5 / 28 | 17.9 % |
| Hardware integration (accepted, area hardware) | 0 / 14 | 0.0 % |
| External and commercial readiness (accepted, area external) | 1 / 34 | 2.9 % |

154 of 253 requirements are accepted or better; 99 remain:
- 54 are blocked by something outside the software, each with its blocker named by `completion_summary.py`;
- 44 are implemented as documents, plans or configuration whose acceptance needs a reviewer, a build host or a device;
- 1 is not started: the 24-hour wall-clock soak (G2.e), which needs a machine that stays up for a day.

None is device validated: no physical device has been used.

Change since the previous snapshot, **main after #113** (`5e03a2f`, requirements 1.7.0). No
requirement was added or removed, so the denominators are the same. Four moved to complete: F4.f
(cross-dataset evaluation, verified), D1.i (watch on a Wear OS emulator, verified), K.g (both apps on
emulators, verified) and D2.h (iOS build, accepted); the blocked count fell from 58 to 54.

| Measure | main after #113 | main after #123 | Change |
|---|---|---|---|
| Hardware-independent software implementation | 89.5 % | 91.6 % | +2.1 points |
| Hardware-independent software acceptance | 78.4 % | 80.5 % | +2.1 points |
| Software verification | 34.6 % | 36.1 % | +1.5 points |
| AI development (accepted, area ai) | 73.9 % | 76.1 % | +2.2 points |
| OS development (accepted, area os, hardware-independent) | 17.9 % | 17.9 % | +0.0 points |
| Hardware integration (accepted, area hardware) | 0.0 % | 0.0 % | +0.0 points |
| External and commercial readiness (accepted, area external) | 2.9 % | 2.9 % | +0.0 points |

The earlier change, main after #94 to main after #113 (eight requirements added, F7.f to F7.k,
E2.o and F3.g), is in this file's history.

The history's first entry recomputes the audit baseline (`1f41c5d`, before #44) as a lower bound,
crediting only evidence present there verbatim (for example, software acceptance 32 / 177).
It is not a progress figure: states were never recorded at that commit, and evidence files
edited since are not credited.

## Pull requests in this programme

| PR | Branch | Group | State |
|---|---|---|---|
| [#44](https://github.com/Praveenkumar101508/ira-care/pull/44) | `fix/care-safety-answers` | A: dose answers, safety check, wearer-only talk, logs, migration 112 | merged, CI green |
| [#45](https://github.com/Praveenkumar101508/ira-care/pull/45) | `fix/dashboard-live-person` | B: live patient record, four-state wrist | merged, CI green |
| [#46](https://github.com/Praveenkumar101508/ira-care/pull/46) | `fix/care-delivery-reliability` | A2: outbox, delivery states, signed Twilio callbacks, migration 113 | merged, CI green |
| [#47](https://github.com/Praveenkumar101508/ira-care/pull/47) | `fix/phone-session-and-talk` | C3/C4: sign-out isolation, session renewal | merged, CI green |
| [#48](https://github.com/Praveenkumar101508/ira-care/pull/48) | `fix/watch-speech-and-storage` | D: Help before speech, speech core, encrypted per-wearer storage | merged, CI green |
| [#49](https://github.com/Praveenkumar101508/ira-care/pull/49) | `fix/completion-register` | this register | merged |
| [#50](https://github.com/Praveenkumar101508/ira-care/pull/50) | `fix/completion-register` | register: groups A2 and D merged | merged, CI green |
| [#51](https://github.com/Praveenkumar101508/ira-care/pull/51) | `fix/care-authz-and-outages` | E: person-level authorisation (D-076), outage recovery | merged, CI green |
| [#52](https://github.com/Praveenkumar101508/ira-care/pull/52) | `fix/dashboard-session-renewal` | C4b: dashboard session renewal | merged, CI green |
| [#53](https://github.com/Praveenkumar101508/ira-care/pull/53) | `fix/watch-explicit-unpair` | D7: explicit unpair with warning, migration 114 | merged, CI green |
| [#54](https://github.com/Praveenkumar101508/ira-care/pull/54) | `fix/dashboard-dark-mode` | C5: dark-mode and high-contrast colours | merged, CI green |
| [#55](https://github.com/Praveenkumar101508/ira-care/pull/55) | `fix/log-exception-text` | A5b: exception text out of logs across the backend | merged, CI green |
| [#56](https://github.com/Praveenkumar101508/ira-care/pull/56) | `fix/mobile-talk-streaming` | C1: phone Talk streaming | merged, CI green |
| [#57](https://github.com/Praveenkumar101508/ira-care/pull/57) | `fix/product-capabilities` | F1: what IRA measures and what it does not (D4) | merged, CI green |
| [#58](https://github.com/Praveenkumar101508/ira-care/pull/58) | `fix/ai-heart-ppg-dalia` | F3: IRA Care Heart, evaluated on PPG-DaLiA | merged, CI green |
| [#59](https://github.com/Praveenkumar101508/ira-care/pull/59) | `fix/os-product-layer` | E1/E2/E6: OS product layer and docs | merged, CI green |
| [#60](https://github.com/Praveenkumar101508/ira-care/pull/60) | `fix/watch-home-screen` | D8: watch app as the OS home screen | merged, CI green |
| [#61](https://github.com/Praveenkumar101508/ira-care/pull/61) | `fix/mobile-voice` | C2: phone voice in and out | merged, CI green |

Pull requests #63 to #113, rounds 5 to 7, are listed with what each delivers in
[`FINAL_REPORT.md`](FINAL_REPORT.md); every one was merged with CI green.

## C. Software safety remediation (the 24 items)

| # | Requirement | Status | Evidence / blocker |
|---|---|---|---|
| C-1 | Conservative medication answers | integration tested | #44 · REMEDIATION A1 |
| C-2 | Every medication write path | integration tested | #44 · A2, A3a–c |
| C-3 | Dose identity, timing, provenance, correction history | integration tested | #44 · A3, A3d, A3e (migration 112) |
| C-4 | No false safety-check confirmation | integration tested | #44 · A4 |
| C-5 | No false fall-countdown cancellation | unit tested | #44 · A4b (JVM tests; CI Gradle build) |
| C-6 | Sensitive log protection | unit tested | #44 · A5 (care); #55 · A5b (rest of the backend) |
| C-7 | Wearer-only conversation | integration tested | #44 · A6 |
| C-8 | Delivery states and verified callbacks | integration tested | #46 · A2-3 |
| C-9 | Dispatch concurrency and retries | integration tested | #46 · A2-1, A2-2 |
| C-10 | Live patient-record refresh | unit tested | #45 · B1 (component tests; not browser tested) |
| C-11 | Unknown and stale wrist status | unit tested | #45 · B2 |
| C-12 | Mobile conversation streaming | unit tested | #56 · C1 (`expo/fetch`, incremental NDJSON). On-device check: **needs external**, a device build |
| C-13 | Native mobile voice | unit tested | #61 · C2 (speech out and in; one utterance; no recording kept). Device check and elderly-speech accuracy: **needs external** (device build, consented recordings); DPIA to cover platform recognisers |
| C-14 | Complete logout isolation | unit tested | #47 · C3 |
| C-15 | Push-token unregister on sign-out | unit tested | #47 · C3 |
| C-16 | Secure automatic session renewal | unit tested | #47 · C4 (phone); #52 · C4b (dashboard) |
| C-17 | Watch speech-recognition threads and lifecycle | unit tested | #48 · D1 (JVM tests; CI Wear OS and AOSP builds) |
| C-18 | Watch text-to-speech lifecycle and time limits | unit tested | #48 · D2 |
| C-19 | Encrypted watch storage | unit tested | #48 · D5 (Keystore hardware backing: **needs external**, device); #68 · D9 (no plain-text fallback for sensitive data; Help still queued, minimised) |
| C-20 | Atomic offline-queue and outbox writes | unit tested | #48 · D5 |
| C-21 | Secure unpairing and re-pairing | integration tested | #48 · D5 (kept per wearer); #53 · D7 (explicit unpair with warning, migration 114). On-device UI check: **needs external**, a watch |
| C-22 | Backend and person-level authorisation review; system security review | integration tested | #51 · REMEDIATION E1 (D-076). #72 · security review (`docs/security/REVIEW.md`): rate limits on the open routes, dashboard headers, patched dependencies, each with a test. #89 · STRIDE threat model (`docs/security/THREAT_MODEL.md`), every named control checked by `test_threat_model_traceability.py`. Independent penetration test: **needs external** (a contracted tester) |
| C-23 | Accessibility and interface consistency | unit tested | Automated accessibility checks from round 4; #54 · C5 (dark-mode and high-contrast colour review, measured). A screen-reader pass on real devices: **needs external** |
| C-24 | Full-system outage and recovery tests | integration tested | #51 · REMEDIATION E2–E5 |
| C-25 | Captions of IRA's speech on the watch face (hearing accessibility; round 13 product audit) | implemented | round 13 · `CaptioningSpeaker.kt`, `FaceText.caption` |

## D. The software platform

| # | Requirement | Status | Evidence / blocker |
|---|---|---|---|
| D1 | Watch app: check-ins, voice and touch, reminders, routines, visits, heart rate, falls, wrist, battery, Help, GPS, offline, outbox, delivery and responder status | pre-existing, partly re-tested | `STATUS.md` rounds 1–4; Help path and storage hardened in #48. Reminders answered on the wrist with Done, Later and Not today (D1.h): `ReminderButtons.kt`, `ReminderButtonsTest.kt`, `test_care_reminder_buttons_db.py`; a dose still takes two "Done"s (H14). **needs external**: physical watch |
| D1b | AOSP application flavour | pre-existing | CI builds both flavours |
| D2 | Phone app, wearer / family / carer experiences, personalisation | pre-existing | Round 4 one-app work. iOS build: **needs external** (macOS, signing). Play and App Store: **needs external** (developer accounts) |
| D3 | Care dashboard: overview, record, visits, alerts, reports, audit, search | pre-existing; live record improved; care plans and staff roles integration tested | #45. Care plans as a separate versioned object (migration 116) and staff roles care manager, carer and viewer (`/care/me/permissions`, role-aware dashboard actions): #74 · REMEDIATION F5 (D-078), requirements D3.h and D3.k. A coordinator role and separate staff screens (rota, caseload per carer), D3.i: **not started**. Search, D3.g: **not started** |
| D4 | Product promises reconciled (food-intake check, camera, SpO2, ECG, HRV, sleep, blood pressure, hearing access) | unit tested | #57 · REMEDIATION F1: one capability list; not-available measurements are refused and never shown with a value. New sensors: **needs external** (hardware, validation) |

## E. IRA CARE OS (AOSP)

| # | Requirement | Status | Evidence / blocker |
|---|---|---|---|
| E1 | Distinguish app / launcher / system image / firmware / production OS | unit tested | #59 · `docs/os/ARCHITECTURE.md`: the five layers, what exists (with paths), what is unbuilt, what needs hardware or suppliers; the sensor HAL boundary. Document only; nothing in it is built |
| E2 | Product config, launcher, boot animation, settings, emergency UI, services, Cuttlefish image | unit tested (configuration only); image **needs external** (AOSP build host) | #59 · `os/`: Cuttlefish product makefile, privileged prebuilt app with privapp allowlist (empty: the manifest requests no privileged permission), proposed first-boot grants, framework overlay, boot animation specification, settings and emergency-UI notes, build and launch scripts. Readiness tests `tests/readiness/test_os_product_layer.py` check references, the allowlist against the manifest, and that the build script refuses on low resources and never downloads without the opt-in. **The image is unbuilt and has never booted**: a full AOSP build needs about 400 GB disk and 64 GB RAM (source.android.com) and this container has neither. Several AOSP names are marked uncertain (`docs/os/BUILD.md`). IRA as the home screen: the app side (#60, REMEDIATION D8) and the image side (`overrides: ["Launcher3QuickStep"]` in `Android.bp`, checked statically) are done; unbuilt. Boot animation: rendered reproducibly by `os/scripts/make_bootanimation.py` (format and reproducibility tested), never shown at boot. Device-owner policy: the logic (`watch/.../devicepolicy/`, JVM-tested, compiled in the aosp build) and server-signed administrator instructions (`care/devicepolicy.py`) are built and tested; deployment administrators (E2.o, D-085: a grant only the operator writes, never a care role) issue, revoke and audit them for one watch at a time (`care/deviceadmin.py`, migration 122, tested against a real database; `docs/os/DEVICE_POLICY.md`); the device-owner registration is provisioning (E4.f, **needs external**: build host) |
| E3 | Sensor HAL interfaces with simulated drivers | unit tested (signal model); HAL service unbuilt | `docs/hardware/SENSOR_HAL.md`; `os/device/ira/sensors_sim/`: the simulated heart-rate, accelerometer, gyroscope and off-body signal model, compiled and tested on the host against the contract (`tests/readiness/test_os_sensor_sim.py`); the AIDL Sensors HAL service around it is written and **unbuilt** (needs an AOSP build host) |
| E4 | Verified boot, Keystore, signed OTA, rollback, provisioning | OTA server side integration tested; the rest **needs external** | OTA server side (E4.d): `care/ota.py`, `POST /care/devices/me/os-update`, release catalogue (migration 120), `scripts/os_release.py`; paired watches only, never a lower rollback index, staged rollout fixed per device, Ed25519-signed manifests (`tests/care/test_ota.py`, `tests/tenancy/test_os_update_db.py`). Plan for the rest in `docs/os/ARCHITECTURE.md` section 3 (#59). On Cuttlefish (verified boot, Keystore, signed A/B OTA, rollback, provisioning): **needs external** (AOSP build host). Hardware-backed parts: **needs external** (target board). Signing keys: **needs external** (owner's key-custody decision) |
| E6 | OS architecture document, build instructions, Qualcomm dependency register | unit tested | #59 · `docs/os/ARCHITECTURE.md`, `docs/os/BUILD.md` (every step marked not run in this repository's CI), `docs/os/QUALCOMM_DEPENDENCIES.md` (14 supplier components with availability, licence and owner action). Running the build steps: **needs external** (AOSP build host). Supplier parts: **needs external** (Qualcomm supplier access) |

## F. IRA intelligence (seven components)

| # | Component | Status | Evidence / blocker |
|---|---|---|---|
| F1 | Dataset licence register (PPG-DaLiA, UMAFall, KFall, FallAllD, conversation data, model weights) | unit tested; KFall, FallAllD, SisFall and UMAFall terms: **needs external** (permission or confirmation from the authors) | `fix/dataset-licence-register` · `docs/DATASETS.md` re-verified 2026-11-25 row by row against the original source, or marked not verified with the page to open where the build environment could not reach it; `docs/ai/MODEL_WEIGHTS.md` (every shipped or downloaded model: Gemma 4 E4B, E2B and 12B Apache 2.0, MiniLM encoder Apache 2.0, our own fall model and classifier heads; foundation-only models listed, OmniVoice is CC BY-NC); drafts, not sent, in `docs/legal/dataset_permission_requests/` (KFall, FallAllD, SisFall, UMAFall); test `supracloud-jarvis/ira/tests/readiness/test_dataset_register.py`. Finding: the SisFall copy the shipped watch fall model was trained on (Zenodo 22212281) names no creator, so its CC BY 4.0 label is not the authors' own: the owner must accept that risk or ship the rule detector alone until the authors reply. UMAFall: the owner's CC BY 4.0 and a CC BY-NC repository record disagree; not used |
| F2 | IRA Care Conversation: new versioned dataset, LoRA / QLoRA run, evaluation, promotion gate | **no specialised model passes the corrected gate** (run 2 withdrawn) | Round 13: dataset 2.1.0 (908 synthetic examples) and a safety-weighted QLoRA. Run 2 passed the gate on its own test split and the 162-turn set, but on every frozen hold-out set (F2.i, 1 December 2026) it told the person "I'm getting help for you now" on 88 of the 90 emergencies the rules missed, with no alert sent; the base model never did. Its pass is withdrawn, the product now refuses any model's promise of help or secrecy, and the evaluation checks for it (D-123). Next: dataset 2.2.0 without a spoken help promise, the corrected gate, run 3. Still to do: the deployment format (F2.i) and the clinical safety officer (F2.j). `docs/ai/conversation/HOLDOUT_RESULT_RUN2.md` |
| F3 | IRA Care Heart (PPG-DaLiA, subject-independent) | evaluated | #58 · `docs/ai/heart/MODEL_CARD.md`, `docs/ai/heart/results.json`, `scripts/training/heart_ppg_dalia.py`. Leave-one-subject-out on all 15 PPG-DaLiA subjects (CC BY 4.0): classical spectral estimator with accelerometer suppression and tracking 13.28 ± 5.01 bpm MAE (shipped, numpy only: `supracloud-jarvis/ira/care/heart_estimate.py`, tests `supracloud-jarvis/ira/tests/care/test_heart_estimate.py`); learned candidate selection 7.75 ± 3.23 bpm, both re-verified by an exact re-run on 2026-11-25; the learned selector now ships as plain JSON trees (`care/models/heart_selector.json`, no pickle) read by a numpy-only evaluator (`care/heart_learned.py`, tests `test_heart_learned.py`; at a selected probability of 0.5 or more, 66.7% of windows at 3.44 bpm), falling back to the classical estimator when the model file is absent or invalid; neither is wired to any alert (REMEDIATION F6); Deep PPG 7.65 bpm as reported, not reproduced. Adults 30.6 ± 9.6 years on an Empatica E4: accuracy on the IRA watch and on older adults: **needs external** (recordings with an ECG reference) Learned selection in the product (F3.d): **needs external**: a watch that gives the app raw PPG (Wear OS gives finished bpm only). Research mode (F3.g, D-086): the raw-PPG pipeline (data contract, signal-quality rejection, learned selector, provenance; since D-094 a window where the learned selector is unsure is unavailable, and the classical estimate answers only where no model or accelerometer exists) runs on the PPG-DaLiA excerpt or simulated signals for care managers, returns results without storing them and cannot reach an alert (`care/heart_research.py`, `tests/tenancy/test_heart_research_db.py`); on held-out S1 it reproduces the evaluation exactly (classical 11.01, learned 8.09 bpm), `docs/ai/heart/research_pipeline_eval.json`. Independent evaluation on GalaxyPPG (CC BY 4.0, 24 adults, Polar H10 ECG reference, 26 November 2026): E4 classical 9.62 ± 4.03, learned 6.18 ± 2.92 bpm; Galaxy Watch 5 at 25 Hz classical 17.86 ± 7.16, learned 7.83 ± 4.31 bpm; the classical fallback after a low learned probability was poor (29.27 and 39.44 bpm) (`docs/ai/heart/CROSS_DATASET_GALAXYPPG.md`), so D-094 replaced it with "unavailable", chosen on 14 PPG-DaLiA subjects (`docs/ai/heart/fallback_rule_analysis.json`): held-out S1 reported 7.19 bpm on 77.5% of windows before, 4.59 on 60.1% after |
| F4 | IRA Care Fall (wrist-specific, cross-dataset) | evaluated; v3 shipped in every build (D-080, D-082) | #66 · D-077: the SisFall-trained v1 is research-only (debug builds); D-082: in no build of any kind, debug included. #75 · v2 on licensed data failed its gate (5 of 316 falls vetoed). `fix/ai-fall-v3` · v3 on BITS-2 and UCI HAR (CC BY 4.0) in "recover" mode (`docs/ai/fall/MODEL_CARD_V3.md`, `docs/ai/fall/results_v3.json`, `scripts/training/fall_model_v3.py`): held out, the shipped pipeline caught 246 of 316 falls against the rule's 195, with at most 10.30 alarms per hour of daily activity against 52.84; `RecoveringFallDetectorTest`, `FallModelReleaseTest`. Cross-dataset falls (F4.f, 26 November 2026): the shipped pipeline, unchanged, on WEDA-FALL (ODC-By 1.0, Fitbit Sense) caught 326 of 350 young volunteers' mattress falls; on older adults' daily activities the model path raised the countdown on 25 of 157 recordings, mostly hitting a table and clapping; open findings for the clinical reviewer (`docs/ai/fall/CROSS_DATASET_WEDA.md`, `docs/ai/fall/cross_dataset_weda.json`). Older adults, the IRA watch, real falls, and clinical approval before real use: **needs external** |
| F5 | IRA Care Safety (deterministic rules, model only more cautious) | integration tested | #44 (A1, A2, A4) |
| F6 | IRA Care Memory (consent, correction, deletion) | integration tested | `fix/care-memory-promises` · REMEDIATION F2: correction kept and read back, forgotten day gone from context, erasure removes memory; check-in notes no longer copied into the general memory store (migration 115 purges old ones). Topic lists need the `topics` consent (110) |
| F7 | IRA Care Activity (IMU) | evaluated; on the watch (unit tested) | #77 · `docs/ai/activity/MODEL_CARD.md`, `docs/ai/activity/results.json`, `scripts/training/activity_wisdm.py`. WISDM (UCI 507, CC BY 4.0, licence checked at the source 2026-11-25), watch accelerometer and gyroscope only, 10-fold cross-validation grouped by subject over all 51 subjects (15,304 windows), six care classes (walking, stairs, sitting, standing, eating_drinking, other) plus "unknown" and input refusals: shipped MLP macro-F1 0.790 (0.796 ± 0.056 over folds), against 0.740 for features + logistic regression and 0.111 for the majority class; weakest class sitting (F1 0.570). Numpy-only inference from JSON weights (`supracloud-jarvis/ira/care/activity_estimate.py`, `supracloud-jarvis/ira/care/models/activity_model.json`, 242 KB, about 1 ms per window), JSON checked equal to scikit-learn on every fold's held-out windows; two runs byte-identical; tests `supracloud-jarvis/ira/tests/care/test_activity_estimate.py` (refusals, determinism, reference match, shuffled-weights negative control). Adult volunteers on an LG G Watch: accuracy on the IRA watch and on older adults: **needs external** (annotated recordings with older adults) On the watch: `fix/models-in-product` · a Kotlin port with parity to 1e-6 and an on-device monitor; the estimate is never sent |
| F8 | IRA Care Speech (recognition and synthesis; elderly speech evaluation) | watch speech lifecycle unit tested (#48) | Accuracy evaluation on elderly speech: **needs external** (consented recordings) |

## G. Server and deployment

| # | Requirement | Status | Evidence / blocker |
|---|---|---|---|
| G1 | Containers, CPU / GPU profiles, Postgres, Redis, workers, proxy, HTTPS | integration tested (containers) | #78 · the stack run as containers (`docs/evidence/staging/CONTAINERS.md`); the API, dashboard and backup images built and checked in CI. A rented server: **needs external** |
| G2 | Observability, outage recovery, encrypted backups, restore | integration tested | #78 · outage drills on containers; CI restore round trip; backups that cannot fail silently (G4 defect fixed). #86 · encrypted off-site copies with a restore drill (`docs/evidence/staging/OFFSITE.md`, against a local S3 stand-in; G5 defect fixed). 24-hour wall-clock soak: not run (a simulated day is recorded in `docs/evidence/soak/SOAK.md`). Capacity on a representative server: **needs external** |
| G3 | Push, SMS, call, email, monitoring-centre adapters | integration tested | #46 · SMS, call and push delivery states. #86 · email (SMTP) and a signed monitoring-centre webhook with signed acknowledgements, both off unless configured, tested against stand-ins. Live delivery: **needs external** (provider credentials); a monitoring centre: **needs external** (contract) |
| G4 | Hosting proposal, cost model, runbooks | implemented | #86 · `docs/ops/RUNBOOKS.md` (every path and service checked by a test). #89 · `docs/ops/HOSTING_PROPOSAL.md` sized from the measured container stack, with `scripts/hosting_cost.py`; no price page was reachable from the build machine, so the total is withheld until prices are entered. Renting a server: **needs external** (owner's approval to spend) |

## H, I. Hardware and compliance preparation

| # | Requirement | Status | Evidence / blocker |
|---|---|---|---|
| H1–H4 | Sensor evaluation plan, Qualcomm engagement document, ODM specification, EVT / DVT / PVT roadmap | implemented | #89 · `docs/hardware/SENSOR_EVALUATION_PLAN.md`, `QUALCOMM_ENGAGEMENT.md`, `ODM_SPECIFICATION.md`, `EVT_DVT_PVT_ROADMAP.md`, every path they cite checked by `test_document_references.py`. All physical work: **needs external** (hardware, an ODM, supplier access) |
| I | Intended purpose, claims register, hazard log, DPIA, pilot protocol | implemented | `docs/compliance/`. #73 · hazard log H14 to H20 and a claims register, both checked by tests. #89 · pilot protocol; intended purpose, DPIA (speech recognisers) and MHRA questions updated against MHRA guidance read at gov.uk on 25 November 2026. ICO guidance: **needs external** (ico.org.uk was unreachable from the build machine). Approval: **needs external** (a Clinical Safety Officer, an MHRA adviser) |

## J, K, L. Demonstration, final verification, evidence

| # | Requirement | Status | Evidence / blocker |
|---|---|---|---|
| J | Integrated live demonstration, the 22-step care journey (D-079), presenter guide | integration tested | #79 · the 22 steps against the real API and PostgreSQL (`docs/demo/CARE_JOURNEY_22.md`); #64 · `docs/demo/RERUN.md`: scripted scenarios and the browser demo re-run on the remediated stack (fake model, log-only providers); two defects found and fixed (REMEDIATION B4, B5). The narrated film re-recorded on the remediated stack at `c6e31dd`, scenes recorded live in a browser, Piper voice-over (`docs/film/RECORDING.md`); devices: **needs external**; the 22 steps with the real model chain (gemma4:e4b then gemma4:e2b on CPU), 8 of 8 runs passed, the safety rules held (`docs/evidence/demo/REAL_MODEL_RUN.md`) |
| K | Full verification on integrated `main` (every suite, builds, load, outage, backup, licence scan) | integration tested | `docs/progress/VERIFICATION.md`: backend unit and database suites on a fresh database, dashboard, phone, watch and family-app native builds, container images, outage, backup and restore, off-site restore, the 22-step journey deterministic and with the real models, dependency audits; the licence check of shipped dependencies runs in CI (`scripts/licence_check.py`, K.d). 24 h wall-clock soak: not run (G2.e). Emulator, device and OS image runs: **needs external** |
| L | Endorsement evidence pack, GO / NO-GO decisions | implemented | #89 · `docs/evidence/ENDORSEMENT_PACK.md` (every claim linked to its evidence) and `docs/progress/GO_NO_GO.md` (per area). #87 · the requirement index is generated by `scripts/evidence_index.py` in CI on every run |

## External blockers (owner actions)

- A physical watch and a phone, for device testing.
- A Linux build host for AOSP: about 400 GB disk and 64 GB RAM.
- macOS with Apple signing, for the iOS build.
- Twilio (or similar) credentials, and a decision to pay.
- A monitoring-centre contract.
- KFall and FallAllD permissions, and confirmation of the SisFall and UMAFall terms from their authors
  (drafts in `docs/legal/dataset_permission_requests/`). SisFall matters most: the shipped watch
  fall model was trained on it.
- A Kaggle GPU session: no longer a blocker; used on 25 November 2026 for the conversation fine-tune (F2.e to F2.g, D-090).
- Qualcomm supplier access.
- A decision on who holds the OS signing keys (release, platform and verified-boot keys) and where, for E4.
- MHRA and clinical-safety review.
- App store developer accounts.
