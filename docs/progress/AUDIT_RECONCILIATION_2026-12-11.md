# Audit reconciliation, 11 December 2026

The independent architecture, testing and product audit of 11 December 2026 (four perspectives: architect,
QA engineer, product user, founder) was checked against main at `cd4b03b` and the two pull requests that
followed it (#301, this one). This file says what the audit got right, what it got wrong, what changed in the
repository because of it, and what is left and whose it is. Numbers are as measured; nothing here is a
clinical claim. Where the audit's figure matched the repository the figure is repeated; where it did not,
both are shown.

## 1. Live repository

| Item | At the audit's snapshot | Checked on 11 December |
| --- | --- | --- |
| main | `cd4b03b6`, #300 merged | same; #301 (no tool names) and this pull request follow |
| Open pull requests | 0 | 0 before #301 |
| Remote branches | 8 (168 before the owner ran the deletion script) | 8: `main` and seven others, all reconciled below |
| Latest `tests` run on main (`48692134669`) | 4 jobs passed, 8 skipped | the same: lint, change detection, secret scan and readiness passed; backend unit, backend database, dashboard, family app, family Android build, watch, container images (x86 and arm64) were skipped because #300 touched no file in their paths |
| Requirements register | 263 items | 263: 143 verified, 43 accepted, 24 implemented, 53 blocked externally |

The audit is right that a green run is not a retest of the product: path filters skip a job when nothing in
its area changed. The last run in which every job ran is the one recorded in
`docs/evidence/device/FEATURE_TEST_2026-12.md` section "Where the results come from" (run `48336914938` at
`c5de13b`, 9 December: 6,950 backend unit tests passed with 207 skipped and 1 expected failure; 4,978
database tests passed with 12 skipped). This pull request touches `care/`, so the backend jobs run on it.

Requirement counts by area (the register's states, not a quality rating):

| Area | Items | Verified | Accepted | Implemented, evidence pending | Blocked externally |
| --- | --- | --- | --- | --- | --- |
| Software | 135 | 103 | 17 | 1 | 14 |
| AI | 51 | 35 | 9 | 0 | 7 |
| Watch OS (custom) | 29 | 5 | 14 | 0 | 10 |
| Hardware | 14 | 0 | 0 | 5 | 9 |
| External | 34 | 0 | 3 | 18 | 13 |

## 2. The seven remaining branches, reconciled

Every unique commit was compared with main. None holds anything main lacks; the owner can delete all
seven (the build's proxy refuses branch deletion).

| Branch | Unique commits | Verdict |
| --- | --- | --- |
| `docs/ira-owner-todo` | 2 after #250 merged: a family-app phone section for the owner's list | superseded: `docs/launch/OWNER_TODO.md` section 8 rows F3 and F6 and `docs/device/FAMILY_APP_TEST_GUIDE.md` (F1 to F18) are in main |
| `feat/ira-judge-gpu` | 1 after #189 merged: the Kaggle judge script finds an unpacked dataset and pins both servers to one GPU | superseded: both changes are in main's `scripts/training/kaggle_gpu_judge.py` |
| `fix/ira-call-rule-anchor` | 1, no pull request: anchor the "call someone" rule to the start of the turn (set R items 10 and 29) | superseded: main's `_CALL` in `care/conversation.py` handles the same two items with a wider pattern and a pronoun guard |
| `fix/ira-emergency-retry-timing` | 304, no common history with main (a stale fork); its tip records every outbox attempt for C-20.b | superseded: `SyncWorker.kt` logs each attempt under the outbox tag and C-20.b is verified in the register |
| `fix/ira-ios-clear-field` | 1 (#289 closed): tap a field's end before clearing it | superseded: #294 rewrote the iOS sign-in with fewer commands and its journey passed all three sign-ins |
| `fix/ira-phone-register-push-says-why` | 1 (#256 closed): "Register this phone" says what happened | superseded by #242 (`pushNote` in `SettingsTab.tsx`, tested in `shell.test.tsx`) |
| `test/ira-recogniser-lifecycle` | 29 (#164 closed) | superseded: `ListenLog` is in main's `Listener.kt`, `WATCH_RECOGNISER_EMULATOR_RUN.md` is identical in both, C-17.a is verified |

## 3. The audit's findings, checked

| Audit finding | Verdict | What the repository shows |
| --- | --- | --- |
| Heart-rate readings outside a carer-set range start the ask-first path and can become an SOS | **Confirmed**, severity as stated with one qualification | `care/continuous.py::confirmed_outside_range` (two readings over two minutes), `care/repository.py` raises `heart_rate_outside_range`, `care/monitoring.py` checks the last reading at a missed check-in, and the watch uploads an out-of-range sample at once (`sos.watch_settings`). The rule is off until a carer sets a range; there is no built-in range. It was already section 1 of `BORDERLINE_FEATURES.md`. **Changed:** a pilot build can now lock it (D-148, section 5 below) |
| The SpO2 build has never been compiled against Samsung's SDK | **Confirmed** | `docs/security/SAMSUNG_HEALTH_SENSOR_SDK.md`: every CI build is the no-SpO2 variant; the SDK variant compiles only with the library the owner supplies; its API names are unverified against the library |
| The owner's watch is SM-R870, the Bluetooth model | **Recorded, unconfirmed** | `FEATURE_TEST_2026-12.md` row W1 records the owner's 8 December report as "Galaxy Watch 4 SM-R870". An earlier reply from the build said the model was only test data; that was wrong: the dashboard test's `SM-R870` is sample data, but the owner's report in the evidence file is real. The owner confirms it from the watch (OWNER_TODO section 10, item 4) |
| Physical-watch testing has happened on 8 December | **Confirmed, three rows** | rows W1 (pairing by code), the Help row (SOS opened on the server) and the readings row carry the owner's report. The file's other results are 20 emulator, 10 server and 5 unit passes, 11 waiting for the owner, 1 fail. An earlier reply from the build said no physical results existed; that was wrong |
| Real SMS and calls are not sent without a provider | **Confirmed** | `care/providers.py`: `LogOnlyProvider` is the default and records what would have been sent; `IRA_CARE_SMS_PROVIDER=twilio` needs keys the repository never holds; the monitoring-centre link is log-only; no real alert has left the system |
| Fall detection: 195 of 316 (rules) and 246 of 316 (v3) simulated falls caught; false alarms high in dense daily activity; real-wrist accuracy unmeasured | **Confirmed** | `docs/ai/fall/MODEL_CARD_V2.md` (0.6171, 195/316), `MODEL_CARD_V3.md` (246 of 316); the release decision keeps v3 to engineering testing |
| Conversation model: run 10 not promoted; deployment-format prompt-injection 62/62 base vs 60/62 run 10 | **Confirmed** | `docs/ai/conversation/FINETUNE_CARD.md` and D-133 |
| Emergency language: shipped setting catches 53 of 60, flags 26 of 60 ordinary turns | **Confirmed, and understated** | `docs/ai/review/REVIEW_PACK_EMERGENCY_INTELLIGENCE_2026-12-06.md` section 2 and option 1 of section 5. This is the live behaviour, not an experiment; the Clinical Safety Officer's decision is now the first item on the owner's list |
| Server recogniser: about 4.2 % word error rate on clean read speech, unvalidated for older voices | **Confirmed with the second figure** | `docs/ai/speech/RESULTS.md`: 4.16 % on LibriSpeech test-clean, 6.93 % on Common Voice speakers aged 60 and over; neither is a wrist microphone in a noisy room |
| The check-in frequency contradicts itself | **Confirmed** | `docs/PRODUCT_SPEC.md` (every 15 to 20 minutes while awake) against `INTENDED_PURPOSE.md` (a few times a day). **Changed:** both now say the question is open for the founders; the per-person window (5 to 240 minutes) already exists |
| The 200-person simulation was not a wall-clock run | **Confirmed** | the simulation advanced time; the 24-hour soak and a representative capacity test are open (`docs/ops/RUNBOOKS.md`, `PILOT_PROTOCOL.md` section 2) |
| The MCU firmware has run on no assembled device; the manifest verifier is open | **Confirmed** | D-147: host tests and CI builds only; `IRA_OTA_NO_VERIFIER` fails closed |

## 4. Architecture and risk register

The audit's architecture verdict stands: keep Kotlin on Wear OS, Expo for the family app, Next.js for the
dashboard, Python for the care API and workers, PostgreSQL with row-level security, Ollama for the companion
model; no rewrite, no Kubernetes, no new AI framework. The risks, each with where it is tracked:

| Risk | Severity | Where tracked | State |
| --- | --- | --- | --- |
| A physiological rule (heart rate) acts before the adviser has ruled | high | `BORDERLINE_FEATURES.md` section 1; D-148 | lock available for pilot builds; default unchanged |
| The shipped emergency layers ask too often (26 of 60 ordinary turns) or miss (7 of 60) | high | review pack section 5; hazard H4 to H6 | awaiting the Clinical Safety Officer |
| No real notification has ever been delivered | high | `providers.py`; `PILOT_PROTOCOL.md` precondition G3.e | needs a provider account the owner holds |
| Fall detection unmeasured on a real wrist | high | fall model cards; release decision | engineering testing only |
| Single server, no wall-clock soak | medium | `RUNBOOKS.md`; register G1.e, G4.d | open |
| SpO2 path never compiled against the real SDK | medium | `SAMSUNG_HEALTH_SENSOR_SDK.md`; D-142 | drives nothing; build flag off |
| Speech recognition unvalidated for older, quiet or impaired speech on a wrist microphone | medium | `docs/ai/speech/RESULTS.md`; H23 | button path always available |
| Independent penetration test not done | medium | `docs/security/THREAT_MODEL.md` says so itself | owner to commission |

## 5. What changed in the repository because of the audit

1. **Pilot lock for the heart-rate rule (D-148).** `IRA_CARE_HEART_RATE_RULE=locked` refuses a range on
   write (422, with the reason), ignores and hides a stored range, and tells the watch there is none. Default
   `carer` is byte-for-byte today's behaviour (tests in `test_care_continuous_rules.py`,
   `test_care_monitoring_rules.py`, `test_care_sos_rules.py`). The pilot protocol's preconditions name it.
2. **Check-in frequency marked open** in `PRODUCT_SPEC.md` and `INTENDED_PURPOSE.md`.
3. **The Clinical Safety Officer's decision moved to the front** of the owner's list and into the pilot
   preconditions.
4. **The watch model and the physical results** are on the owner's list as items to confirm, with the
   build's two earlier mis-statements corrected here.
5. **No tool names anywhere** (#301): the rules file is `CONTRIBUTING.md`, the tool's settings folder is gone,
   and `test_no_tool_names.py` keeps it so.
6. **Branches reconciled** (section 2); deletion is the owner's.

Nothing was removed and no safety behaviour changed by default. No dependency was added. No money was spent.

## 6. Physical-device validation: results and outstanding tests

Recorded (owner's report, 8 December 2026, device as reported SM-R870, unconfirmed): pairing by the short
code; Help opened SOS alerts on the server; readings arrived. Outstanding: the eleven WAITING (owner) rows in
`FEATURE_TEST_2026-12.md`, and the audit's 18-point matrix, of which the repository has guides for pairing,
heart rate, off-wrist, check-ins, voice, medication, Help, the responder journey, connectivity loss and
recovery, background operation, restart, family notifications, consent withdrawal and accessibility
(`docs/device/GALAXY_WATCH4_TEST_GUIDE.md`, `FAMILY_APP_TEST_GUIDE.md`, `RTL_TEST_SCRIPT.md`), and no guide
yet for SpO2 (needs the SDK build), fall simulation on a real watch (synthetic injection only; never a real
fall) and the 24-hour battery measurement under a defined workload. Owner reports, emulator runs, automated
tests and physical results are labelled apart in that file.

## 7. Hardware compatibility matrix

None of these is qualified for IRA CARE; "qualified" would mean written answers on app installation rights,
heart-rate and SpO2 access, independent LTE, audio, memory, battery and security.

| Candidate | Use | State |
| --- | --- | --- |
| Owner's Galaxy Watch 4 (reported SM-R870, Bluetooth) | engineering tests over Wi-Fi or the phone | in use; cannot show independent cellular operation |
| Galaxy Watch LTE (SM-R865/R875 or later) | independent cellular test | not held; borrow or supplier |
| Pixel Watch LTE | second Wear OS platform | sensor access unverified |
| Garmin | enterprise health integration | documentation not requested yet |
| MediBioSense Infinity, GALAX A80, Delya Medical | integration or low-cost wearable | unverified |
| Custom IRA watch (MCU route, D-145/D-147) | long-term | bench firmware only; deferred until funded |

Samsung's SpO2 tracker is on-demand and foreground; continuous background SpO2 is an unverified requirement,
not an available capability (`SAMSUNG_HEALTH_SENSOR_SDK.md`).

## 8. AI decisions and limits

| Component | Decision | Limit |
| --- | --- | --- |
| Companion conversation | base model with rules; run 10 not promoted (D-133) | no further training runs for a percentage |
| Emergency language | rules plus classification head shipped; judge off (D-122) | 53 of 60 caught, 26 of 60 ordinary flagged; officer's decision pending |
| Fall detection | v3 with deterministic backstop; engineering only | 246 of 316 simulated falls; real-wrist unmeasured |
| Heart-rate estimation | research only | never drives an alert |
| Speech recognition | server recogniser for watches without one (D-146); off by default | 4.16 % / 6.93 % word error rate on read speech |
| Speech synthesis | IRA's own voice with device fallback (D-141) | real-watch listening test pending (OWNER_TODO section 9) |

## 9. Open items that need no owner

- Run the full suites on this pull request (the backend jobs run because `care/` changed) and record the
  figures in `FEATURE_TEST_2026-12.md` section "Where the results come from" at merge.
- Refresh the backup image's SBOM and native-library notices (`docs/security/`).
- Write the SpO2, synthetic-fall and 24-hour battery rows of the physical guide.
- Prepare, not submit, the Samsung partner request text.

## 10. Regulatory questions and external dependencies

`docs/compliance/MHRA_ADVISER_QUESTIONS.md` holds the adviser's questions; the audit's eight (heart rate on a
care screen, SpO2's intended use, carer-set thresholds, medication reminders, fall evidence, AI conversation
boundaries, the resident pilot's approvals, separating future health research) are all there or in
`BORDERLINE_FEATURES.md`. External dependencies: the adviser, the Clinical Safety Officer, the data protection
officer (DPIA), a security tester, a notification provider account, Samsung's partner approval for the SDK,
and GitHub billing.

## 11. Verdicts

| Stage | Verdict |
| --- | --- |
| Software engineering demonstration (fictional data, emulator, browser) | GO |
| Owner's physical-watch proof of concept (fictional records, SDK permission for SpO2) | CONDITIONAL GO |
| Care-home demonstrations and market research (no reliance on IRA for safety) | GO |
| Supervised resident pilot | NO-GO until `PILOT_PROTOCOL.md` section 2 is met |
| Commercial release | NO-GO |
| Custom watch manufacturing | DEFER |

The next milestone is not a completion percentage. It is an evidenced care journey on a real wrist, over an
unreliable network, with a real notification delivered and a human response recorded.
