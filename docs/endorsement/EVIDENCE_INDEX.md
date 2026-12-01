# Evidence index for the endorsement

Written 1 December 2026. Every item with its date and where it is kept. Correspondence is
summarised only, without personal email addresses; the originals are held by the owner.
Statements from third parties are quoted only as far as they allowed.

## 1. Dataset licence confirmations

| Dataset | Licence | Confirmed by | Date | What the confirmation may be used for | Record |
| --- | --- | --- | --- | --- | --- |
| WEDA-FALL | Open Data Commons Attribution (ODC-By 1.0) | João Marques, a dataset author, by email | 30 November 2026 | confirmation of the licence terms | the request: `docs/legal/WEDA_FALL_PERMISSION_REQUEST_2026-11-26.md`; licence record in pull request 175 (`docs/datasets/LICENCES.md`) |
| SisFall | Creative Commons Attribution 2.5; official copy only, redistributed only by its authors | Prof. J. D. López, a dataset author, by email; the notice the authors asked for was sent on 1 December | 26 November 2026 | confirmation of the licence terms | the request: `docs/legal/SISFALL_PERMISSION_REQUEST_2026-11-26.md`; licence record in pull request 175 |
| UMAFall (version 8) | Creative Commons Attribution 4.0 | Prof. E. Casilari, the dataset's author, by email | 1 December 2026 | **only** as confirmation of the licence terms. The author has not endorsed IRA CARE, and the reply must not be quoted as an endorsement | the request: `docs/legal/UMAFALL_PERMISSION_REQUEST_2026-11-26.md`; licence record in pull request 175 |
| KFall | not cleared | no reply allowing use | — | not used, not downloaded | `docs/legal/KFALL_PERMISSION_REQUEST_2026-11-26.md` |
| BITS-2, UCI HAR (the shipped model's training data) | Creative Commons Attribution 4.0 | the licences as published | read at source | the shipped model v3 | `docs/legal/LICENCE_SOURCE_CHECK.md` |

## 2. Supplier and adviser correspondence (summaries)

These are entered from the owner's account of the correspondence. Each row's **owner to complete**
cells are left blank rather than guessed.

| Organisation | What it was | Date | Summary | Owner to complete |
| --- | --- | --- | --- | --- |
| Galaxtecc | a quote for A80 sample watches (Android 8.1, ASR8601C board, as described by the supplier) | owner to complete | a quote was received for sample units | the date; quantity, unit price, terms and lead time as quoted; whether the A80 is offered on Android 11 or later (`docs/hardware/REFERENCE_WATCH_PROBE.md` section 6) |
| 4P-Touch | a product catalogue including the D41 (Android 8.1, as described in the catalogue) | owner to complete | a catalogue was received | the date; the models of interest; whether samples are offered, and their cost |
| eg technology | advice on designing a wearable fall-detection product for older people | owner to complete | advised separating everyday movements from falls; designing for reduced dexterity, hearing and vision loss, cognitive difficulties and low familiarity with technology; planning for people forgetting to charge or wear the device; falls during sleep and bathing; and comparing sensor positions (wrist, pendant or lanyard, belt, clip) against users' preferences and comfort. Advised getting back in touch once TRL 3 is reached | the date; the people involved (names only, no email addresses) |
| Universidad de Málaga (Prof. E. Casilari's group) | an offer of collaboration | owner to complete | offered collaboration; no terms agreed. This is not an endorsement of IRA CARE | the date; what kind of collaboration was offered |

Where the advice was used: `docs/pilot/PILOT_PROTOCOL.md` section 6.

## 3. Test evidence (lab)

| Evidence | Date or run | Where |
| --- | --- | --- |
| Backend unit and database tests (about 5,800 and 4,500) | every change, CI | `.github/workflows/test.yml`; `STATUS.md` |
| The 22-step care journey against the real API and database | CI | `supracloud-jarvis/ira/tests/tenancy/test_care_journey_db.py` |
| Wear OS emulator care journey | CI, round 10 onwards | `docs/evidence/emulator/WEAR_EMULATOR_JOURNEY.md` |
| Family app, Android emulator 18 of 18 | runs 45990580023, 46100618011 | `STATUS.md` |
| Family app, iOS simulator 16 of 16 | run 46106258647 | `docs/evidence/builds/IOS_SIMULATOR.md` |
| Dashboard browser journeys and accessibility | round 10 | `docs/evidence/browser/ROUND10_VERIFICATION_BROWSER.md`, `docs/evidence/browser/DEPLOYMENT_ADMIN_BROWSER.md` |
| One-hour soak | round 9 | `docs/evidence/soak/WALLCLOCK_1H_ROUND9.md` |
| Runbook drills, 10 of 10 | round 10 | `docs/evidence/ops/DRILLS_ROUND10.md` |
| Encrypted off-site backup restored byte for byte | — | `docs/evidence/staging/OFFSITE.md` |
| OS product layer: 76 host tests; boot animation on an emulator | — | `docs/evidence/os/BOOT_ANIMATION_EMULATOR_RUN.md` |
| Bench prototype firmware: model against TensorFlow Lite, detection, modem, IMU and device tests; ESP32-S3 build; sensor probe app build | 1 December 2026 | pull request 180 |

## 4. Evaluation reports

| Report | Date | Where |
| --- | --- | --- |
| Fall model v3 on UMAFall v8 (held out): 200 of 208 falls, 52 of 538 daily trials alarmed | 30 November 2026 | `docs/ai/fall/UMAFALL_EVAL.md` |
| Per-dataset fall reports (WEDA-FALL, UMAFall; SisFall waiting for the owner's private upload) | 1 December 2026, interim | pull request 175 |
| Conversation and safety rules with the real model | round 11 | `docs/ai/conversation/ROUND11_CONVERSATION.md` |
| Older-speaker speech recognition, 6.93 % word error rate at 60 and over | round 11 | `STATUS.md` (F8.c) |
| Licence registers re-read at source, 45 sources | round 11 | `docs/legal/LICENCE_SOURCE_CHECK.md` |

## 5. Assessments and plans

| Document | Where |
| --- | --- |
| TRL assessment | `docs/trl/TRL_ASSESSMENT.md` |
| TRL roadmap | `docs/endorsement/TRL_ROADMAP.md` |
| Budget inputs | `docs/endorsement/BUDGET_INPUTS.md` |
| Pilot pack | `docs/pilot/` |
| Earlier endorsement pack and technical report | `docs/evidence/ENDORSEMENT_PACK.md`, `docs/evidence/TECHNICAL_ENDORSEMENT_REPORT.md` |

## 6. Not yet evidence (waiting for the owner)

- The physical-watch checklist results (`docs/device/GALAXY_WATCH4_TEST_GUIDE.md`, pull request 181).
- A TRL 3 run on route A or B (`docs/hardware/TRL3_TEST_PROTOCOL.md`, pull request 180).
- The SisFall private upload, then the SisFall and combined reports.
