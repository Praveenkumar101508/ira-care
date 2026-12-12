# The fall alarm chain, evaluated end to end (3 December 2026)

A fall-detection model's accuracy says little on its own. What matters to the person on the floor and to the
carer who is called is the whole chain: from the accelerometer sample to the acknowledgement, with every place
it can lose a fall, raise a false alarm, send twice, send late, or not send at all. This document walks the
fifteen stages of that chain, says for each what is built, how it is tested, what has been measured and on
what, and where the evidence stops. Every number is copied from the file named beside it; the constants come
out of the sources through `scripts/eval/alarm_chain_evidence.py`, whose output is
`docs/evidence/eval/alarm_chain_2026-12-03.json`.

Nothing in this document is a clinical claim. The chain has run on emulators, on fictional care records and
against isolated test providers. No real person has fallen while wearing the watch, and nobody will be asked to
(`docs/device/ORDINARY_WEAR_PROTOCOL.md`). No message has been shown to reach a real phone through a production
provider. Where that is the gap, the row says so.

## 1. The fifteen stages

Defaults are the carer's settings; the ranges are the server's (`care/schemas.py`).

| # | Stage | What is built | Tested by | Measured | Where the evidence stops |
| --- | --- | --- | --- | --- | --- |
| 1 | Sensor acquisition | The watch's accelerometer through `SensorManagerSensorSource`, batched by `ReadingBatcher`; the model path keeps a 200-sample window at 50 Hz | `ReadingBatcherTest`; the emulator journeys (simulated sensors) | Emulator only. The stand-in Galaxy Watch 4's rate, gaps and battery under ordinary wear are the subject of the wear protocol, not yet run | No recording from a real wrist in ordinary life |
| 2 | Signal-quality assessment | Off-wrist gating: `TYPE_LOW_LATENCY_OFFBODY_DETECT` feeds `onWrist`; off the wrist both detectors reset and detect nothing (unknown counts as worn). Movement is checked against 1 g with a 0.3 g band and 3 moving samples tolerated | `FallDetectorTest`, `RecoveringFallDetectorTest` (off-wrist cases) | None beyond the tests: no saturation, dropout or rate check exists | No measure of sample loss or saturation on a real device; the wear protocol's `dataGaps` count is the first such measure |
| 3 | Fall candidate detection | The rule: an impact at or above 2.5 g (settle 1.5 s), then 20 s still. The model path: a candidate at 1.6 g, decided 2 s after the peak (`RecoveringFallDetector`) | 5 + 9 JVM tests; `FallInjectionTest` for the debug trigger | Synthetic scenarios (`docs/ai/fall/SYNTHETIC_SCENARIOS.md`); the recorded datasets below | Thresholds chosen on BITS-2 and UCI HAR, confirmed on Erciyes (D-115); not on older adults wearing the watch |
| 4 | Model inference | `fall_model.tflite`, 6,705 parameters, 18,216 bytes, SHA-256 `2cab7c9b…`, threshold 0.9, pinned by `FallModelReleaseTest`; runs in "recover" mode beside the rule (D-080) | `ModelFallDetectorTest`, `FallModelReleaseTest`; the Python mirror in the evaluation scripts | Shipped v3 on the licence-cleared datasets (section 2) | Recorded laboratory falls by younger adults, phone or wrist sensors; no older-adult falls exist in any permitted set |
| 5 | Experimental contextual confirmation | `FallConfirmation`: orientation change and post-impact motion over the 30 s around the impact; it can only remove alarms from a moving wrist and never suppresses a still one | 8 JVM tests; `tests/readiness/test_fall_confirmation.py` (9) pins the Kotlin and Python copies to each other | Synthetic: alarms 88 to 62 with no fall lost; recorded (BITS-2, UCI HAR): `docs/ai/fall/recorded_confirmation.json` | **Off by default** (`confirmBeforeAsking = false`): it has not been measured on recorded falls from a wrist |
| 6 | Suspected-fall countdown | `FallCountdown`: 30 s by default (10 to 120), vibrate and speak, "Help in N s" on the face; the server opens an `asking` alert with a deadline of countdown + 10 s so a watch that dies still escalates | 9 + 7 + 10 JVM tests; `test_care_fall_db.py` (4), `test_care_fall_overlap_db.py` (6) against PostgreSQL | Emulator: countdown shown, lapses to `open` with outcome `no_answer` (`WEAR_EMULATOR_JOURNEY.md`, group `fall`) | Timing on a real watch's clock not measured |
| 7 | Voice or touch interaction | Two buttons (I'm OK, Help) at 44 dp or more, and speech through the platform recogniser; `readSpoken` reads only an unambiguous positive as OK | `FallCountdownTest` (speech cases), `AccessibilityTest`; the emulator's accessibility group | Emulator with eSpeak and a simulated recogniser: 35 of 35 steps including the fall-doubt group (job 142131168788) | Real speech from older adults not measured (`docs/ai/speech`, WER by age is a separate line) |
| 8 | Wearer-response interpretation | Help words win; any negation, doubt or trouble word makes the answer unclear and the countdown goes on (C-5.a, H15) | `FallCountdownTest`; emulator group `fall_doubt` | "Not really", "I don't know", silence: none ended a countdown as OK on the emulator | As above |
| 9 | Appropriate cancellation | "I'm OK" resolves the `asking` alert only when it names the latest incident; an OK for an older incident is refused and the alert keeps its deadline (D-092) | `FallCountdownIncidentTest`, `test_care_fall_overlap_db.py::test_an_ok_that_arrives_after_a_newer_detection_never_resolves_the_alert` | Emulator: `fall_check_answered_still_paired` (outcome `answered_ok`) | — |
| 10 | Emergency persistence | One incident id per countdown on the watch; the server holds at most one unresolved fall alert per person under a per-person lock and attaches later detections to it | `test_care_fall_overlap_db.py` (6, including `test_concurrent_events_for_falls_open_at_most_one_sos`) | Emulator: a second synthetic fall 5 s later attached, one unresolved alert | — |
| 11 | Offline queue | The sealed outbox: Help and fall events wait with an idempotency key; back-off 5 s, 10 s, 20 s … to 5 min; `SyncWorker` every 15 min; a reboot keeps the queue (`BootReceiver`) | `OutboxTest` (8), `OutboxDrainTest` (3), `OfflineQueueTest` (6), `DegradedStorageTest` | Emulator groups `offline` and `reboot`: nothing reaches the server offline; the request arrives **once** when connectivity returns; the 22-step journey's steps 20 to 22 (network down, one answer lost, outbox sends the same key twice more, one action) | — |
| 12 | Assistance-request transmission | `POST /devices/me/fall` and `/help` with the key; the server answers a repeat with the stored answer (`care_device_events`) | `test_care_fall_overlap_db.py::test_a_repeat_is_answered_once_and_a_detection_is_recorded_once`; `CareApiTest` (12) | Journey step 22: the same Help, the same key, twice more, one alert | — |
| 13 | Delivery status | The escalation chain writes `queued` attempts in the alert's own transaction; `care/delivery.py` sends them outside it (claim with `FOR UPDATE SKIP LOCKED`, 20 s per send, 8 at once, 3 tries) and records only what the provider said: `accepted` is not `delivered`; Twilio's signed status callbacks move the state forward only | `test_care_delivery_rules.py`, `test_care_push_rules.py`, `test_care_email_and_centre_providers.py` (in the 388 local tests) | Journey step 15: a text through the recording provider and a push through the fake service. Soak: 20 of 20 silent people escalated, 0 missing, 0 late (simulated day, 200 people) | **No production provider has delivered a message in any run.** Twilio and the monitoring-centre webhook are exercised against fakes and signatures only |
| 14 | Caregiver acknowledgement | "I'm on my way" (`acknowledge_alert`) stops the chain; the wrist shows the responder's name over the 2 s SOS stream; arrival beats on-my-way whoever said it first | `test_care_sos_rules.py`; journey steps 17 and 18 | Emulator group `help_during_fall`: `responder_status_on_wrist` ("<name> is on the way.") | Only test accounts have acknowledged |
| 15 | Recovery and audit | Every attempt is a row; every provider report is an insert-only `care_alert_attempt_events` row; the alert is never rewritten; `care/audit.py` records access; resolution carries an outcome | `test_care_audit_coverage.py`; journey step 18 (`resolved` with an outcome) | — | No incident review has been run on a real event, because there has been none |

The system never dials 999: `care/providers.py` refuses emergency numbers before any provider is reached, and the
family app shows "call 999 now" at tier 3 instead (`care/escalation.py`).

## 2. Model-level false positives and misses, before anything else in the chain

The shipped v3 pipeline (candidate 1.6 g, threshold 0.9, trained on BITS-2 and UCI HAR, never on these sets), as
measured on 3 December 2026 by the experiments run (`docs/evidence/training/fall_experiments_2026-12-03_sisfall.json`,
block `reference_shipped_v3`). "False alarms per hour" are per hour of **recorded activities of daily living in a
laboratory protocol**, which are dense in the very movements that look like falls (sitting down hard, jumping, lying
down); they are not alarms per hour of ordinary wear, which has not been measured.

| Dataset (wrist unless stated) | Falls caught | Sensitivity | ADL recordings with an alarm | False alarms per ADL hour |
| --- | --- | --- | --- | --- |
| WEDA-FALL, younger adults | 347 / 350 | 0.991 | 128 / 462 | 78.5 |
| WEDA-FALL, older adults (ADL only: no falls were recorded) | — | — | 36 / 157 | 86.9 |
| UMAFall, wrist | 199 / 208 | 0.957 | 54 / 536 | 32.6 |
| SisFall, younger adults (waist sensor) | 1,613 / 1,798 | 0.897 | 260 / 1,809 | 32.0 |
| SisFall, older adults (ADL only) | — | — | 21 / 898 | 4.2 |

Every one of these alarms would, on the watch, start a countdown (stage 6). What happens next is not in the
datasets: the recordings end at the activity, so whether the person would have pressed "I'm OK" is unknown.
The chain is designed so that a model false positive costs the wearer one question and the carer nothing, as
long as the wearer answers. The research round of 3 December (`docs/evidence/training/COMPUTE_LEDGER_2026-12-03.md`)
is the bounded attempt to lower this rate; the shipped model is unchanged until that round is judged.

## 3. The distinctions the directive asks for

| Measure | What it is in this chain | Evidence |
| --- | --- | --- |
| Model-level false positives | Alarms from the detectors on recordings without a fall (section 2) | The datasets' ADL recordings; the synthetic scenarios |
| Actual countdown activations | Every detector alarm starts one, unless the confirmation stage (off by default) removes it or the watch is off the wrist | `FallCountdownTest`; the emulator's `fall_countdown_shown` |
| Wearer cancellations | "I'm OK" by touch or an unambiguous spoken yes, for the latest incident only | Emulator `fall_check_answered_still_paired`; `test_care_fall_db.py::test_a_fall_countdown_asks_first_and_im_ok_resolves_it` |
| Assistance requests | Help pressed, help words heard, or the countdown lapsing; all three open the one fall alert | Emulator groups `fall`, `help_during_fall`; `test_help_or_silence_during_the_countdown_opens_the_sos_with_location` |
| False alerts that would reach a caregiver | An alert that lapses or is escalated when there was no fall. **Count on real wear: zero measured, because no real wear has happened.** On the emulator, every alert was synthetic and every one was resolved by the coordinator | — |
| Failed delivery | Recorded as `failed` after 3 tries, `undelivered`, `no_answer` or `busy`; never shown as success; the next tier is still told after the tier's wait, and at once when every message of the tier to a member has reached a confirmed failure (D-156) | `test_care_delivery_rules.py`; the delivery module's state ranking |
| Delayed delivery | The chain waits `ack_wait_minutes` (default 5) after tier 1 and, when set, each later tier's own wait (`ack_wait_tier2_minutes`, `ack_wait_tier3_minutes`, D-156); the monitoring pass runs every 60 s, so an escalation is at most 60 s later than its deadline. Soak: 0 late escalations over a simulated day | `docs/evidence/soak/soak.json` |
| Duplicate prevention | Watch: one incident id, impacts within 1.5 s are one impact. Server: one unresolved fall alert per person under a lock; idempotency keys answered from `care_device_events`; dispatch rows claimed once | `test_care_fall_overlap_db.py` (6); journey step 22 |
| Detection delay | Rule path: 20 s of stillness after the impact. Model path: 2 s after the peak, once the 200-sample window is full | The detector sources; `RecoveringFallDetectorTest` |
| Escalation delay | Countdown (30 s default) + server grace 10 s; then the next monitoring pass (≤ 60 s). The heart-rate path's measured equivalent: the SOS opened 106.3 s after the upload with a 60 s ask-first wait (`docs/evidence/sample_to_alert.json`, 23 November 2026) | The 22-step journey: the fall promoted 45 s on, after a 20 s check that escalated nothing |

Worst case on defaults, rule path, nobody answering, watch online: impact → 20 s still → 30 s countdown → 10 s
grace → up to 60 s to the next pass → the first tier told. About two minutes before a message leaves, by design:
every second of it is the wearer's chance to say they are fine. The model path removes 18 s of that.

## 4. What ran for this evaluation, and what did not

Ran here, 3 December 2026 (this container, no database):

| Suite | Result |
| --- | --- |
| 18 care and readiness files of the chain (fall, SOS, delivery, push, monitoring, check-in, location, judge, round 13 rules, safety answers, talk head, providers, audit, fall confirmation, watch smoke helpers, SOS stream) | 388 passed, 1 skipped |

Ran in CI, not here (this container has PostgreSQL 16 but no pgvector, which the migration chain needs; no
Android SDK; no KVM):

| Suite | Where | Result |
| --- | --- | --- |
| Database suites, including `test_care_fall_db.py` (4), `test_care_fall_overlap_db.py` (6) and the 22-step journey | `tests` workflow, job "Backend database tests", run 47198634797 (3 December, the reproducibility fix) | success |
| Watch JVM tests, 104 of them on the chain's classes (section 1), in four build variants | run 47201491926, job 144594162470 (3 December) | BUILD SUCCESSFUL, all four variants |
| Wear OS emulator journey, 68 of 68 steps including `fall`, `help_during_fall`, `offline`, `reboot` | run 46422960058, job 141862556975 | pass (`docs/evidence/emulator/WEAR_EMULATOR_JOURNEY.md`) |
| Simulated-sensor journey, 35 of 35 steps including `fall_doubt` and the speech check | job 142131168788 | pass |
| Soak, a simulated day for 200 people | 25 November 2026, `scripts/soak_24h.py` | 20 of 20 escalated, 0 missing, 0 late |

Did not run, and why:

- **A real fall by a real wearer.** Never: the wear protocol forbids it. Ordinary wear (false alarms per worn
  hour, countdown activations, cancellations) needs the owner's wearing days on the stand-in watch
  (`docs/device/ORDINARY_WEAR_PROTOCOL.md`, requirement rows D1.j and the device rows).
- **A production provider.** Twilio and the monitoring-centre webhook have never carried a real message from
  this system. Showing one needs an account, a number and a recipient the owner provides; the code path is
  exercised against signatures and fakes only.
- **The 24-hour wall-clock soak** (G2.e): the one-hour runs exist (`docs/evidence/soak/WALLCLOCK_1H*.md`); the
  5.5-hour workflow (`soak.yml`) must be dispatched by the owner, since this integration may not start it.

## 5. What this evaluation changes

Nothing in the product. It records that every stage from 6 to 15 has an integration test against the real
server code and a database, that stages 10 to 12 were shown on an emulator to deliver once and never twice, and
that the chain's weakest measured link is stage 3 and 4 together: the detectors' false-alarm rate on laboratory
activities, which the bounded research round addresses without touching the shipped model. The two gaps that no
software work closes are a real wrist in ordinary life and a real message provider; both are the owner's, and
both are written up as blockers with their exact missing deliverable in the final report.
