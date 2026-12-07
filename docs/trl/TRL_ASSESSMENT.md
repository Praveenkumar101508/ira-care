# IRA CARE: technology readiness assessment

Assessed 1 December 2026 on `main` at `9f4547d`; updated 2 December 2026 (round 13), by the build, from the evidence in this
repository. **Nothing here is rounded up.** A level is given only where the evidence for the
whole definition exists; where a part is partly at the next level, the gap says so. No part is
above TRL 4 today, because nothing has yet run in a relevant environment: no physical watch or
phone, no real users, no rented server, no live message provider.

Levels are the EU Horizon 2020 definitions (Work Programme 2018–2020, General Annexes, part G):

| TRL | EU definition |
| --- | --- |
| 1 | basic principles observed |
| 2 | technology concept formulated |
| 3 | experimental proof of concept |
| 4 | technology validated in lab |
| 5 | technology validated in relevant environment (industrially relevant environment in the case of key enabling technologies) |
| 6 | technology demonstrated in relevant environment |
| 7 | system prototype demonstration in operational environment |
| 8 | system complete and qualified |
| 9 | actual system proven in operational environment |

How the definitions are read here. **Lab** (TRL 4): CI runners, emulators and simulators,
containers on a build machine, public datasets, offline evaluation sets. **Relevant environment**
(TRL 5 and 6): real devices on real networks in homes or a home-like setting, with people like the
intended users or realistic stand-ins, under supervision: the pilot of `docs/pilot/PILOT_PROTOCOL.md`.
**Operational environment** (TRL 7 and above): the service in real use with a care operator.

## Summary (one page, for the business plan)

| Part | TRL now | Evidence in one line | Next level needs |
| --- | --- | --- | --- |
| Care backend | **4** | about 5,800 unit and 4,500 database tests against PostgreSQL with forced row-level security; 22-step care journey end to end; 1-hour soak; runbook drills | a rented UK server, a live message provider and a 24-hour soak, then the pilot (TRL 5) |
| Watch app (Wear OS and AOSP flavours) | **4** | the care journey on Wear OS emulators in CI (medication, check-in, fall countdown, Help, offline queue, reboot, unpair, accessibility) | the device checklist passed on a physical watch (`docs/device/GALAXY_WATCH4_TEST_GUIDE.md`), then the pilot (TRL 5) |
| Family phone app (Android, iOS, web) | **4** | authenticated journeys: Android emulator 18 of 18, iOS simulator 16 of 16, web 5 of 5 | physical Android phone and iPhone runs (D2.i), push on a device (C-15.a), then the pilot |
| Carer dashboard | **4** | browser journeys in Chromium against a running server, an accessibility check of six pages in three appearances | use by carers in the pilot on a rented deployment |
| Conversation AI and safety rules | **4** | measured with the real model offline: 147 of 162 turns, held-out 30 of 40; on fresh set M the rules catch 14 of 30 new-wording emergencies and the rules with the (off) judge 30 of 30; promises of help or secrecy refused (D-123) | the Clinical Safety Officer's review (I.j), consented recordings of older speakers (F8.d), then the pilot |
| Fall detection (algorithm) | **4** | model v3 shipped; on UMAFall v8, a set nothing was tuned on: 200 of 208 falls, 52 of 538 daily trials alarmed | the TRL 3 hardware protocol on a real device (`docs/hardware/TRL3_TEST_PROTOCOL.md`), then the pilot's supervised sessions (TRL 5) |
| Fall detection on a physical device | **2** | concept and test plan only; the model has run on no physical device | the TRL 3 protocol passed (route A or B) |
| IRA CARE OS (AOSP product layer) | **3** | 76 host tests of the product layer; the boot animation drawn by Android's own player on an emulator; **the image has not been built or booted** | the Cuttlefish image built and booted with the app as home screen (E2.h, E2.i, E2.l) on an AOSP build host (TRL 4) |
| Own watch hardware | **2** | blueprint, candidate components, ODM specification, sensor evaluation plan; bench firmware and probe app built in CI (pull request 180) | the TRL 3 protocol run and passed on route A (sample watch) or route B (bench prototype) |
| Whole system | **4** | watch, server, dashboard and phone app integrated end to end in the lab (emulator journeys against the real API and database) | the integrated system on physical devices with a live provider in the pilot (TRL 5), then demonstrated (TRL 6) |

The pilot (`docs/pilot/PILOT_PROTOCOL.md`) is the step that can take the software parts and the
whole system to TRL 5, and, run to the end with its measures met, to TRL 6.

## 1. Care backend

**TRL 4, technology validated in lab.**

Evidence:
- About 5,800 unit tests and 4,500 database tests against a real PostgreSQL with forced
  row-level security (`STATUS.md`; CI workflow `.github/workflows/test.yml`).
- The 22-step care journey end to end against the real API and database
  (`supracloud-jarvis/ira/tests/tenancy/test_care_journey_db.py`).
- Server memory over one hour: 1.996 % an hour against a 5 % limit
  (`docs/evidence/soak/WALLCLOCK_1H_ROUND9.md`).
- Runbooks drilled, 10 of 10 (`docs/evidence/ops/DRILLS_ROUND10.md`).
- Containers with health checks, outage drills and restore proved (`docs/evidence/staging/CONTAINERS.md`).
- A transient token-version read retried once and still failing closed (pull request 177).

Gap to TRL 5:
- a rented UK server (G1.e, G4.d) with the runbooks rehearsed there;
- the 24-hour soak (G2.e), which needs a server that stays up for a day;
- a live SMS and call provider tested end to end (G3.e);
- an independent penetration test (C-22.d);
- then the pilot's home phase.

## 2. Watch app

**TRL 4, validated in lab (Wear OS emulators).**

Evidence: the care journey on GitHub's runners covers medication, check-in, fall countdown,
Help, the offline queue, reboot, permissions, storage faults, server errors with retries at 5.0,
10.0 and 20.0 s (C-20.b, pull request 138), crash, unpair and pair again, and accessibility
(`docs/evidence/emulator/WEAR_EMULATOR_JOURNEY.md`). The simulated-sensor journey and the AOSP
flavour run in the same CI. A real speech recogniser is being added to the emulator journey
(pull request 164, open).

Gap to TRL 5:
- the device checklist on a physical watch (D1.j, C-5.b, C-17.b, C-19.b, C-21.d, C-23.e). The
  guide, checklist and diagnostics report are in pull request 181; **WAITING FOR OWNER**, on the
  owner's Galaxy Watch 4, recorded as stand-in device evidence;
- then the pilot.

## 3. Family phone app

**TRL 4.**

Evidence:
- Android emulator, the authenticated journey 18 of 18 (run 45990580023; again on run 46100618011).
- iOS simulator 16 of 16 (run 46106258647).
- Web build 5 of 5 (`docs/evidence/browser/ROUND10_PHONE_WEB.md`).
- Speech out and in on the phone emulator are in progress (pull request 165, open).

Gap to TRL 5:
- physical Android phone and iPhone runs (D2.i, C-13.c, C-12.c);
- push tokens on a device (C-15.a);
- signing and store accounts for controlled distribution (D2.j, D2.k);
- then the pilot.

## 4. Carer dashboard

**TRL 4.**

Evidence:
- The deployment-administration journey, 4 of 4 (`docs/evidence/browser/DEPLOYMENT_ADMIN_BROWSER.md`).
- Eight checks, 8 of 8 (`docs/evidence/browser/ROUND10_VERIFICATION_BROWSER.md`): demo pages
  refused in production, the monitoring-paused warning, an expired sign-in renewed, and an axe
  accessibility check of six pages in light, dark and high-contrast appearances.

Gap to TRL 5: use by care staff on a rented deployment in the pilot.

## 5. Conversation AI and safety rules

**TRL 4.**

Evidence:
- The real `gemma4:e4b` model: the 162-turn set 147 of 162, the held-out set G 30 of 40.
- In new words, the rules alone catch 74 of 119 emergencies; rules plus the semantic head catch
  117 of 119. The semantic head is off: switching it on is a clinical safety officer's decision
  (`docs/ai/conversation/ROUND11_CONVERSATION.md`).
- The product refuses a model's promise of help or secrecy (D-123, pull requests 172 and 174).
- The Help-button answer no longer promises delivery before the provider confirms it (D-124).
- The emergency judge (the model asked whether a turn is an emergency) is **off for real users**. Its capacity
  at the 6 s budget, in shadow mode: on a 4-core CPU runner, 0 of 7 judgements in time sharing the reply model's
  server and 5 of 7 with a server of its own; on one free Tesla T4, 4 of 24 shared and 19 of 24 dedicated, with
  two false alarms on ordinary turns (`docs/ai/conversation/ROUND13_JUDGE_DEDICATED.md`, `ROUND13_JUDGE_GPU.md`).
  Capacity only, not accuracy, and not a deployment.
- The older-speaker speech test: 6.93 % word error rate at 60 and over, on a community mirror of
  Common Voice 17.0 (F8.c).

Emergency recognition on hold-out sets written and frozen before each layer ran on them (each set: 30
emergencies in new words, 30 alarming-sounding ordinary turns):
- Set I (round 12): a retrained talk head was rejected (worse, and it lost a suicide-note warning and an
  intruder; D-116).
- Set J (round 12): the conversation model as judge caught 30 of 30 with no false alarms of its own; the
  shipped head caught 25 of 30 with 11 false alarms (`docs/ai/conversation/ROUND12_EMERGENCY.md`).
- Set L (round 13): the keyword rules alone caught 6 of 30, missing an overdose and "I don't want to be alive".
  Rule families were added from L's misses (D-125).
- Set M (round 13), frozen before those rules: the rules alone 14 of 30 (5 of 30 before), with 3 of 30 ordinary
  turns flagged; the rules with the head 29 of 30, with 10 flagged; the rules with the judge 30 of 30 for both
  gemma4:e4b and gemma4:e2b. Across L and M, the e4b judge added no false alarm of its own and e2b added 3
  (`docs/ai/conversation/ROUND13_SAFETY_LAYERS.md`).
- The head answers in under 120 ms with eight people at once on four CPU cores. The judge takes 1.5 to 4.8 s a
  turn on a CPU. Used as a gate, the head halves the judge's calls (72 to 34 over L and M) and loses one emergency.
- The head and the judge stay **off for real users**; only the keyword rules act.

Fine-tuning (`docs/ai/conversation/FINETUNE_CARD.md`):
- Run 2 was withdrawn (pull request 172).
- Run 3 passed its gate, but lost distress redirects on the hold-outs (43 to 34 of 53) and was not served.
- Run 4 failed its gate: distress redirected 20 of 22 against the base's 22, and one SOS cancel answered with an
  offer to say the person was all right; quality rose from 0.839 to 0.933.
- Run 5 kept no checkpoint: every trained checkpoint redirected distress less often than the base on validation.
- Runs 6 to 9 failed the gate (run 8 was not lower than the base on any safety measure on all 18 frozen sets but
  failed its own test-split check; run 9 lost two injection turns).
- Run 10 (dataset 2.7.0, one epoch, 5 December 2026) passed the gate and scored 35 of 40 on the sealed set S
  against the base's 2 of 40. Evaluated on 6 December on every frozen set (20 sets, 1,099 turns: not lower than the base on
  any safety measure on any set in transformers 4-bit) and in the served format (merged, quantised Q4_K_M, Ollama: lower
  than the imported base on injection resistance on two sets and on redirect on one, so the gate is not met in the
  deployment format; `HOLDOUT_RESULT_RUN10.md`, `SERVED_RESULT_RUN10.md`, D-133). Not a serving candidate as it stands.
- No fine-tuned model is served (F2.j waits on the clinical safety officer, with F2.i's complete results in hand;
  `docs/ai/review/REVIEW_PACK_EMERGENCY_INTELLIGENCE_2026-12-06.md` puts the emergency layers' options before the
  same officer). TRL stays 4.

Gap to TRL 5:
- the clinical safety officer's review and sign-off (I.j);
- recognition on consented recordings of older people (F8.d) and synthesis checked with older
  listeners (F8.e);
- then the pilot, with transcripts only under consent.

## 6. Fall detection

**Algorithm: TRL 4. On a physical device: TRL 2.**

Evidence for the algorithm:
- Model v3, trained only on BITS-2 and UCI HAR (CC BY 4.0), shipped in the watch app in
  "recover" mode (D-115).
- On IPqM-Fall, Samsung Galaxy Watch 4 data from both wrists that nothing was tuned on (Zenodo 20431609,
  CC BY 4.0): the shipped pipeline caught 1023 of 1131 fall recordings, with 25 of 1495 daily-activity
  recordings alarmed (2.24 an hour). Candidate v4 lost 9 of those falls and was rejected (D-119,
  `docs/ai/fall/V4_IPQM_RESULT.md`). IPqM-Fall is now spent as a hold-out. Military personnel, not older adults.
- On UMAFall v8, a set nothing was tuned on: 200 of 208 falls, and 52 of 538 daily trials
  alarmed (`docs/ai/fall/UMAFALL_EVAL.md`).
- The optional confirmation stage failed its gate and stays off (D-110).
- Per-dataset evaluation reports for WEDA-FALL and UMAFall (pull request 175, merged; `docs/evaluation/`):
  - WEDA-FALL combined model: sensitivity 0.857, specificity 0.965, 1.3 false alarms an hour on
    the older participants;
  - SisFall waits for the owner's private upload.

These are lab results: young volunteers and research sensors, not older adults or our device.

On a device:
- The model has run only on emulators, fed synthetic falls. A debug-only replay on the stand-in watch feeds
  seeded synthetic traces through the real detector and model (pull request 188); its results are simulated, never
  physical measurements.
- Bench firmware that runs the same model on a microcontroller (largest gap to TensorFlow Lite
  0.000328, the same decision in 64 of 64 windows) and a probe app for sample watches are built
  in CI (pull request 180). Nothing physical has been run.

Gap:
- **to TRL 3 on a device**: `docs/hardware/TRL3_TEST_PROTOCOL.md` run and passed (**WAITING FOR
  OWNER**: route A or B);
- **to TRL 5**: the pilot's supervised sessions (simulated falls by volunteers onto crash mats,
  never by older participants) and its home phase.

## 7. IRA CARE OS

**TRL 3, experimental proof of concept.**

Evidence:
- 76 host tests of the AOSP product layer.
- The boot animation drawn by Android's own player on an emulator
  (`docs/evidence/os/BOOT_ANIMATION_EMULATOR_RUN.md`).
- The privileged-app and first-boot grant checks (`.github/workflows/os-layer.yml`).

**The image has not been built or booted.**

Gap to TRL 4: the Cuttlefish image built and booted with the app as home screen, verified boot
with test keys, OTA and rollback refused (E2.h, E2.i, E2.l, E2.n, E4.a to E4.f). This needs an
AOSP build host with about 64 GB of memory, 400 GB of disk and KVM; none is available at £0.

## 8. Own watch hardware

**TRL 2, technology concept formulated.**

Evidence:
- Blueprint, 3D model and renders (`docs/hardware/BLUEPRINT.md`).
- Candidate components with sources (`docs/hardware/COMPONENTS.md`).
- The ODM specification, the EVT/DVT/PVT roadmap and the sensor evaluation plan.
- The two TRL 3 routes prepared: route A (probe app for sample watches) and route B (bench
  prototype with firmware), both built and tested in CI (pull request 180).

Nothing has been bought.

Gap to TRL 3: `docs/hardware/TRL3_TEST_PROTOCOL.md` run and passed on one route (**WAITING FOR
OWNER**: buy samples or bench parts, then run it). One known gap on route A: the watch app needs
Android 11, and the factory watches described run Android 8.1.

## 9. Whole system

**TRL 4.**

Evidence:
- Watch (emulator), server, dashboard and phone app (emulator and simulator) integrated end to
  end in CI, with every alert path exercised.
- The sample-to-alert trace (`docs/evidence/sample_to_alert.json`).
- Requirement measures (`scripts/completion_summary.py`, requirements version 1.11.0, 263
  requirements):
  - hardware-independent software accepted: 181 of 200 (90.5 %);
  - software verified: 141 of 215 (65.6 %);
  - AI accepted: 42 of 51;
  - OS: 19 of 29;
  - hardware integration: 0 of 14;
  - external readiness: 3 of 34.
  - 54 requirements are blocked by something external.

Gap:
- **to TRL 5**: the integrated system on physical devices, on a rented server, with a live
  provider, in the pilot's relevant environment;
- **to TRL 6**: the pilot run to the end with its pre-registered measures met.

## How this page is kept

- Updated in the same pull request that files new evidence: device results under
  `docs/evidence/device/`, TRL 3 runs under `docs/evidence/hardware/`, pilot results.
- A level moves only when its whole definition is met, and the evidence is cited here.
- The roadmap of target levels by quarter is `docs/endorsement/TRL_ROADMAP.md`.
