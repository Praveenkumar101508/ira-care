# Wear OS emulator: the care journey passes (26 November 2026)

The watch app ran through the care journey on a Wear OS emulator for the first time, on GitHub's
standard Linux runner with KVM. The runner is free while the repository is public
([`../COMPUTE_RESOURCES.md`](../COMPUTE_RESOURCES.md)). The earlier attempt on the build machine,
without KVM, is in [`NO_KVM_ATTEMPT.md`](NO_KVM_ATTEMPT.md).

## The passing run

| | |
|---|---|
| Workflow | `.github/workflows/native-checks.yml`, which calls `.github/workflows/emulator.yml` (pull request #119) |
| Run and job | run 45761957903, job 139713814067, commit `04f34c8` (with the fix for the crash after pairing). Run 45758552085 (`ed7ac60`) passed earlier, before that crash was found |
| Runner | `ubuntu-latest` (standard), `/dev/kvm` enabled by a udev rule |
| Image | `google/sdk_gwear_x86_64`, Wear OS on Android 14 (API 34), `wearos_large_round` (454 × 454), userdebug |
| Backend | the demo API (`scripts/demo/api.py`) on the runner, fictional seed data, log-only message providers, PostgreSQL and Redis service containers |
| Job time | 05:29:47 to 05:34:13 UTC (4 min 26 s), including the APK build; the emulator booted in 28.5 s |

| Step | Result | Time |
|---|---|---|
| Prepare the device (setup done, reported unplugged, screen kept on) | pass | 1.9 s |
| Install the debug APK | pass ("Success") | 6.6 s |
| Launch (cold start) | pass, 2,099 ms | 2.3 s |
| Pairing screen shown, with its Pair button | pass | 28.7 s |
| Pairing code created on the server, as the coordinator | pass | — |
| Code typed on the watch | pass | 14.3 s |
| Paired: the pairing screen gives way, and the server records the device `paired`, app version 0.1.0 | pass | 2.3 s |
| Home screen with the Help button (after the runtime permissions are granted) | pass | 2.5 s |
| Help tapped: "Help request received" on the wrist | pass | 7.6 s |
| Exactly one open `help_requested` alert for that person on the server, `via: button`, from that device | pass | 7.6 s |

The screenshots, UI dumps, logcat and `results.json` are uploaded as the run's artefact
`wear-emulator-smoke-api34` (kept 14 days).

## Five defects the journey found on the way, all fixed in #119

| Run | What stopped it | Fix |
|---|---|---|
| 45753366726 | The demo backend did not start: its worker scheduler imports `psutil`, which the test requirements leave out | The job installs the version pinned in `requirements.txt`; a test checks it |
| 45755139976 | The app launched, but Wear OS's charging clock (sysui `ChargingActivity`) was on top, because the emulator reports a charger | The smoke reports the device unplugged before launch; if a Wear OS screen (the charging clock, or the watch face as in run 45762586497) still comes in front, the app is brought back, up to three times, each noted in the log |
| 45757010887 | The code was typed, but the tap on Pair did nothing (the Wear keyboard was still over the screen, and the tap went to the label) | The keyboard is closed first, the tap goes to the button's clickable node, and it is repeated once if nothing changes |
| 45758000634 | Pair answered "No connection. Try again.": the debug build's server is `http://10.0.2.2:8000`, and Android refuses cleartext HTTP unless the app allows it, so **the debug build could never reach a development server** | A debug-only network security config permits cleartext to 10.0.2.2, localhost and 127.0.0.1 only; release builds keep Android's default; guard tests (`test_watch_cleartext.py`) |

| 45760714043 | Paired, then the app was killed: `SecurityException: Starting FGS with type health ... requires ... any of [ACTIVITY_RECOGNITION, BODY_SENSORS, HIGH_SAMPLING_RATE_SENSORS]`. Pairing started the care service before the permission screen had been shown. The run above passed only because the permissions were granted a moment sooner | Every start of the service goes through a permission check (`ForegroundPermission`, unit tests); the permission screen starts the service once the grant arrives; a guard test keeps every start behind the check (`test_watch_foreground_start.py`, negative control on the old code) |

The last two are product defects, not test-harness problems. Without the cleartext fix, nobody could pair a
debug watch build with a local server, on an emulator or a real watch. Release builds were never
affected by the cleartext one: they use HTTPS. The crash after pairing affected every build: a
wearer who paired before allowing the sensors lost the app until it was opened again.

Since that crash was hidden by a passing journey once, the journey now ends with an eleventh step,
`no_app_crash`, which fails if the device's crash buffer shows a crash of the app.

When a step fails, the smoke script now prints what the device shows into the job log: the visible
text, the packages and focused window, the clickable nodes with their bounds, the keyboard state,
the crash buffer and recent error lines. The artefact is not always reachable by whoever reads the
result.

## What this shows, and what it does not

- **Shows:** the watch app, built as CI builds it, installs, starts, pairs with the real server code
  through the real pairing API, and delivers a Help request that the server records as one open
  alert. Requirement D1.i is verified on this run.
- **Does not show:**
  - the fall countdown, check-ins, speech or sensors: emulator sensors are simulated and the
    journey does not exercise them;
  - battery life, or behaviour on a real watch (D1.j and the device rows);
  - the family phone app on an Android emulator, which the journey does not yet include.
    Requirement K.g asks for both apps, so it stays open.

## Repeating it

The job runs by itself on any pull request that changes `watch/**`, `mobile/**`, `scripts/emulator/**`
or the three workflow files. It also runs by hand from the Actions tab (`Wear OS emulator`, "Run workflow").

## Round 9: extended journey — written, not yet run on the emulator

The eleven core steps above are unchanged. `scripts/emulator/watch_smoke.py` now continues past
them through nine groups, chosen with `--steps` (default `all`; the workflow's `steps` input)
and cut short with `--until`. Each group is guarded: a failure records its steps, takes the
device diagnosis, and the next group still runs. Evidence goes to `--out` as before
(screenshots, `ui_<screen>.xml` dumps, server JSON in `results.json`, logcat). **This section
records what is written and proved without a device. No emulator run of these groups has
happened yet**: the build machine has no KVM, so the coordinator runs the workflow on GitHub's
standard runner (`emulator.yml`, "Run workflow", journey `care-journey`, steps `all`) and the
results of that run are to be added here.

| Group | Steps | What a pass proves |
|---|---|---|
| `medication` | `medication_reminder_created`, `medication_reminder_shown`, `medication_unclear_not_recorded`, `medication_confirm_asked`, `medication_taken_two_step` | A medicine due now reaches the wrist as a reminder with Done / Later / Not today. "Later" (the touch alternative to an unclear spoken answer such as "maybe later" or "I think so") snoozes the reminder and **records no taken dose** (C-1). A second reminder answered "Done" makes the server ask once more ("you've taken X. Is that right?") before anything is written; the second "Done" records one dose: `status taken`, `confirmed_via checkin`, `source self_report`, `checkin_id` the confirmation check-in, both check-ins `answered_via button`. The server's provenance for the wrist is `confirmed_via = checkin` (the dose came through the watch's own check-in); there is no `source = watch` value in the schema (`care/repository.py DOSE_SOURCES`). Every step records `voice_exercised: false`: speech is not exercised on the emulator |
| `checkin` | `checkin_requested`, `checkin_shown`, `checkin_answered_by_touch` | A family member's "ask now" becomes the question on the wrist within the watch's 60 s poll; "I'm OK" answers it (`answered_via button`) |
| `fall` | `fall_countdown_shown`, `fall_second_detection_attached`, `fall_alert_after_countdown`, `fall_alert_resolved` | A synthetic fall (`am broadcast` to the debug build's `SyntheticFallReceiver`, which hands a `FallEvent.SuspectedFall` to the care service through `FallInjection`, the same method the detectors' events go through) starts the countdown ("Help in N s") and an `asking` `suspected_fall` alert. A second synthetic fall 5 s later during the countdown is **attached** to that alert (`details.detections` has two entries) and there is still exactly one unresolved SOS alert (D-092). When the countdown lapses the wrist shows "Help request received." and the same alert is `open` with `outcome no_answer` |
| `help_during_fall` | `help_during_fall_countdown_shown`, `help_during_fall_one_alert`, `responder_status_on_wrist`, `responder_arrived_on_wrist`, `help_during_fall_resolved`, `help_closed_on_wrist` | Help pressed during a fall countdown opens the fall's own alert, not a second one (one unresolved SOS alert, kind `suspected_fall`). The family member acknowledges "on my way" through the API and the wrist shows "`<name>` is on the way." (the server's word over the SOS stream), then "arrived" and the wrist shows "`<name>` has arrived."; once the alert is closed the wrist shows "This is now resolved." (Task 4, 9 December 2026) |
| `help_confirm` | `help_confirm_face_quiet`, `help_confirm_asked`, `help_confirm_no_sends_nothing`, `help_confirm_yes_sends` | Safety audit R10 (D-169). The extended groups give the watch a 30 s "Do you need help?" window (`journey_settings`; 10 s is the default, and the core journey's own Help, never answered, is the proof that silence sends). Help shows "Do you need help? Help is sent in N s."; "No, I'm fine" sends nothing: the server has a `help_cancelled` alert, already resolved, with who cancelled, and no `help_requested` alert once the window has passed. Help again and "Yes, send help": one `help_requested` alert and "Help request received." on the wrist. Not yet run in CI when written: the first run is this change's pull request. |
| `offline` | `offline_help_queued_offline`, `offline_queue_delivered_once` | With `svc wifi disable && svc data disable` the face shows "Offline: saving for later"; Help pressed shows "Waiting for connection. Help request saved." and **nothing reaches the server**; with connectivity back the request arrives **exactly once** (`help_requested`) and the wrist shows it was received |
| `reboot` | `reboot_help_queued_offline`, `reboot_monitoring_resumed`, `reboot_home_screen`, `reboot_queue_delivered_once` | A Help queued offline survives `adb reboot`: after `sys.boot_completed` the care service is running again (`BootReceiver`), the paired home screen is shown, and the queued request arrives once when connectivity returns |
| `permission` | `permission_revoked_shown`, `permission_revoked_reported`, `permission_regranted_recovered` | `pm revoke` of `BODY_SENSORS_BACKGROUND` and `BODY_SENSORS` shows the "Background sensors" permission screen, and the server's device row reports `background_sensor_permission: false` on the next sync (D1.g); granting them again brings the home screen back and the row reports `true` |
| `unpair` | `unpair_warning_shown`, `unpaired_on_server`, `old_token_refused`, `repair_type_code`, `repair_paired`, `repaired_isolated` | "Unpair watch…" shows the warning ("Unpair this watch? IRA will stop watching over you…") with "Keep paired" first; "Unpair" returns the pairing screen, the server row is `revoked` and a `watch_unpaired` notice is opened. The dead token is proved with a scratch device of the journey's own (paired by code, unpaired, then `GET /devices/me` and `POST /devices/me/help` answer 401), because the watch's own token is sealed on the device. Pairing again with a new code gives a new `paired` row while the old stays `revoked`. The Unpair button appears only once the server stops reporting the closed SOS (ten minutes), so this group waits up to `--sos-idle-timeout` |
| `accessibility` | `accessibility_labels`, `accessibility_touch_targets` | On every dumped app screen (home, reminder, confirmation, check-in, fall, Help, responder, permission, unpair) every clickable node has text or a content description, and none is smaller than 44 dp (the rule `AccessibilityTest.kt` keeps on the source) in pixels at the device's `wm density`, with a 48 px floor |

A `journey_settings` step runs first: quiet hours off and the routine check-ins pushed to every
240 minutes for the demo person, so the journey's own questions are the only ones asked whatever
hour the runner is in; any question left open is answered first (`journey_stray_question_answered`).
Every alert a group opens is resolved by the coordinator at the end of the group. The journey
ends with `no_app_crash_after_journey`.

### Proved without a device

- **Pure helpers, with recorded dumps and fake adb and API transports**:
  `supracloud-jarvis/ira/tests/readiness/test_watch_smoke_journey.py` (12 tests): group selection,
  the accessibility checks on a recorded 454 × 454 home dump, the dose checks (a carer-written dose
  is never the wrist's), reminder check-ins, one fall alert with two detections, the wrist's words
  matched against the Kotlin sources, boot and service checks, the broadcast arguments, the adb
  wrist tapping the button's centre, and the API-only wrist holding Help offline, sending it once
  with its key, attaching a second detection, and answering a reminder by button. Negative controls
  were run by breaking the code (an unknown group accepted; a carer-written dose accepted; height
  ignored in the touch-target check; Help sent twice; the receiver declared in the main manifest;
  the workflow without the `--steps` flag): each made exactly its test fail, and the code was restored.
- **The synthetic fall trigger is debug-only**: `watch/app/src/test/.../SyntheticFallReleaseTest.kt`
  (4 JVM tests, run here with a scratch SDK: pass) and `tests/readiness/test_watch_synthetic_fall.py`
  (4 tests) scan every source set: the receiver and its manifest entry exist in `src/debug` alone,
  the main manifest declares only `BootReceiver`, and nothing in `main` calls `FallInjection.inject`.
  Negative control: a copy of the receiver in `src/release` made `no other source set names the
  receiver or its action` fail (`expected:<[]> but was:<[src/release/java/.../SyntheticFallReceiver.kt]>`);
  the copy was removed. `FallInjectionTest.kt` (3 tests) covers the extras parsing (Float, Int, Long
  and String extras; refused peaks and still times) and the flow to the service.
- **The API side of every group, against the demo API** (`--api-only`): the watch's calls played
  over HTTP with a device token (`ApiWrist`), on this machine, database `ira_watchjourney`
  (provisioned, migrated to 123, seeded with `scripts/demo/seed_demo.py`), `scripts/demo/api.py` on
  port 8791, the worker scheduler running. See the record below.

### The API-only dry run (26 November 2026, this machine)


### Second emulator run of the extended journey (run 45910155640, 26 to 27 November 2026, 23:21 to 00:03 UTC)

With the quiet-face waits and the safer tap in place: **43 of 44 steps passed** on GitHub's
standard runner. Every core step (the host reached after 6 s of waiting, pairing in 2.3 s, Help on
the wrist and on the server), then: the medication reminder shown in 52 s, "Later" recorded as
nothing (reminder `snoozed`, zero taken doses), the second reminder's "Done" answered with the
confirmation question and the dose written only after it (`taken`, `confirmed_via: checkin`);
the family's check-in shown in 52 s and answered by touch; the synthetic fall countdown, a second
detection attached to the same incident (2 detections, 1 alert), the alert open with `no_answer`
after the countdown and resolved; Help during a fall countdown kept to the one alert and
"Sravani Perni is on the way." on the wrist after the acknowledgement; a Help queued offline
delivered exactly once when the network came back, and again across `adb reboot` with the service
running again 26 s after boot; the background sensor permission revoked, reported by the watch
(`background_sensor_permission: false`) and recovered when regranted; every clickable node on the
eleven dumped screens labelled (a card's words on its child count) and every button at least
44 dp; no crash. The one failure: `unpair_warning_shown`, because the "Unpair watch…" button sits
below the fold of the home column and the journey never scrolled to it (it now does), and the job
reached its 45-minute timeout while waiting (the two ten-minute quiet-face waits; the timeout is
now 60 minutes). The next run is the proof for that step and for the re-pairing that follows it.

### Third emulator run of the extended journey (run 45994124214, job 140489106512, commit `fdfa92b`, 27 November 2026)

43 of 44 steps passed again, with the host-network wait, the quiet face before the groups and the
scroll to the bottom of the home column in place. The one failure was `unpair_warning_shown`, and it
was the script's, not the app's: the screen dump that step saved shows the Unpair button on screen,
but Compose had merged the button's text ("Unpair watch…") into its description ("Unpair this watch.
Asks before doing anything."), and the script searched for the text alone, so it scrolled, waited
five minutes and gave up without tapping. The search now accepts the text or the description
(`UNPAIR_BUTTON` in `scripts/emulator/watch_smoke.py`), with a test that fails on the old search
(`test_the_unpair_button_is_found_by_its_description_when_compose_hides_its_text`). The next run is
the proof for the unpair steps.

### Fourth run: the whole extended journey passes (run 45999809729, job 140508259808, commit `5634dcb`, 27 November 2026, 12:37 to 13:08 UTC)

**Every step passed: 49 of 49** (`{"ok": true, "steps": 49}`). The earlier runs recorded fewer
steps because a failed step ends its group; this one ran every group to the end: install and
pairing; Help from the wrist and on the server; the stray question answered; the medication
reminder shown, an unclear answer not recorded, the confirmation asked and the dose taken in two
steps; a check-in answered by touch; the fall countdown with a second detection attached, the alert
after it and its resolution; Help during a fall countdown making one alert, the responder status on
the wrist; Help queued offline and delivered once, and again across a reboot with monitoring
resumed; the sensor permission revoked (shown and reported) and granted again; the unpair warning,
the server's record, the old token refused (401), pairing again isolated from the old pairing; the
accessibility labels and touch targets; no app crash after the journey.

Register items this run moves to verified, each for what the run shows and no more: C-23.c
(automated accessibility checks on the watch app), D1.d (a fall detection, injected through the
debug-only receiver, feeding the countdown), D1.e (Help, its delivery and the responder status on
the wrist), D1.h (a reminder shown and answered on the wrist). Not moved, because the run does not
show all of their titles: D1.a (voice check-ins; the run answers by touch), D1.g (battery state),
C-21.b (the refusal to unpair while Help is pending), C-20.a (a crash, as against a reboot).

## Round 11: battery, carer visit, unpairing refused, the thank-you (28 November 2026)

Run 46146704537, job 140984229449, commit `242f25a` (pull request 134), the same runner, image and
backend as above. **56 of 57 steps passed**; the one that failed is below.

| Step | What it shows | Result |
|---|---|---|
| `battery_level_reported` (D1.g) | the emulator's battery set to 23 % (`dumpsys battery set level 23`): the server's device row reads `battery_percent` 23 | pass, 57.3 s |
| `checkin_thank_you_clears` | after a check-in answered by touch, "Thank you." gives way to "All well" | pass, 35.7 s |
| `visit_expected_shown` (D1.b) | a visit planned through the API: "Uday is coming at 13:38." on the watch (after the closed-Help notice's ten minutes) | pass, 483.6 s |
| `visit_here_shown_and_acknowledged` (D1.b) | the carer marked arrived: "Uday is here." on the watch, and the server records the watch's acknowledgement (`acknowledged_at` 13:26:36) | pass, 5.2 s |
| `visit_departed_cleared` (D1.b) | the carer departed: the face back to "All well" | pass, 4.6 s |
| `unpair_refused_during_fall_check` (C-21.b) | a fall while the unpair screen is open: "A fall check is running. Answer it first.", and no Unpair button | pass, 15.7 s |
| `fall_check_answered_still_paired` (C-21.b) | back home, "I'm OK" answers the countdown (outcome `answered_ok`); the watch is still paired | pass, 16.6 s |
| `help_alert_carries_location` (D1.f) | the Help alert carries the emulator's GPS fix | **fail**: no position on the alert |

Two defects found on the way, both fixed with unit tests:

1. **The battery level never reached the server.** The watch read `BATTERY_PROPERTY_CAPACITY`, which
   the emulator, like some devices, answers as unsupported (run 46143245120: `battery_percent` null).
   It now reads the system's battery broadcast, with the property as fallback (`BatteryLevelTest`).
2. **"Thank you." stayed on the face until a restart**, above "No connection" and the visit line. It
   now clears after 30 seconds, and "No connection" ranks above it (`FaceTextTest`).

The journey also signs in again when its session expires (run 46143245120 stopped two groups with 401
after 35 minutes). D1.f stays accepted, not verified: the next run asks the fused provider first and
records the emulator's location state if there is still no position.

Run 46150286394 (commit `5b0c7cf`): every step passed except `help_alert_carries_location`. Its
diagnostics showed why: location on, the app's location grants given, the emulator's geo fix answered
"OK" three times, but every provider's last location empty, and the watch's one request a BALANCED
(network) one. A fix needs GPS, which nothing had asked for, and Help waits only two seconds for a
position. That is the same on a real watch outdoors from cold, so the defect is the watch's, not the
emulator's: a Help sent without a position never got one. The watch now asks for a high-accuracy fix,
and when Help went without a position it keeps looking for up to a minute and sends the fix to the
open SOS (`POST /devices/me/help/location`, `tests/tenancy/test_care_location_db.py`); Help itself is
never held back.


**Run 46154458625, job 141007917435, commit `8640b91`: 57 of 57 steps passed.** `help_alert_carries_location`
(D1.f): the Help alert carries 51.5071983, −0.1275983, accuracy 5 m, against the emulator fix
51.5072, −0.1276, already on the alert when the journey first read it. The high-accuracy request got
the fix inside Help's two seconds, so the late-position path (`POST /devices/me/help/location`) was not
needed on this run; it is covered by `tests/tenancy/test_care_location_db.py`, not by the emulator.

## Readings from the watch, marked simulated (29 November 2026)

Pull request 136, commit `446f613`. The native checks now run a second Wear emulator job with the
watch built with `IRA_WATCH_SIMULATED_SENSORS=1` (job 141185176007): **17 of 17 steps passed.**

| Step | What it shows | Result |
|---|---|---|
| `readings_reached_server` (D1.c) | heart-rate, on-wrist and step readings reach the server, three in one upload (batched), recorded 01:31:20 UTC; heart rate 72.5 | pass |
| `readings_marked_simulated` (E3.b) | every reading's unit says so: "bpm simulated", "simulated", "steps simulated" | pass |

The real-sensor job on the same commit (job 141185175985) passed **58 of 58**. Its new
`storage_sealed_on_disk` step found the pairing store's three values sealed and no id in plain text.
At that point the outbox and readings files were **empty**, because everything had been sent, so the
step did not show that a queued line is sealed. C-19.a therefore stays accepted. The next run also
checks while a Help waits offline (`offline_storage_sealed`, which needs at least one outbox line on
disk).

## Sealed storage, and the watch passed to a second wearer (29 November 2026)

Pull request 136, commit `f0b49a6`. Real-sensor job 141203230282: **59 of 59 steps passed.**
Simulated-sensor job 141203230175: **21 of 21 steps passed.**

| Step | What it shows | Result |
|---|---|---|
| `offline_storage_sealed` (C-19.a) | a Help waiting offline: the watch's files read with `run-as` hold 1 outbox line and 53 readings, every line sealed (`s1:`); the pairing store's 3 values sealed; neither the device id nor the person id anywhere in plain text; the files are the wearer's own (`outbox-<person>.jsonl`, `readings-<person>.jsonl`) | pass |
| `storage_sealed_on_disk` (C-19.a) | later, at rest: the same, with the queues sent and empty | pass |
| `first_wearer_revoked_back_to_pairing` (C-21.a) | the coordinator revokes the first wearer's watch: it returns to "Pair this watch" | pass |
| `second_wearer_paired` (C-21.a) | the same watch paired to the second person | pass |
| `second_wearer_data_kept_apart` (C-21.a) | 27 readings under the second person, **none recorded before the pairing** (02:47:22 UTC); each wearer keeps their own files | pass |

**A defect this found, fixed.** On the run before (46215813146), 1 of 27 readings under the second
wearer was recorded before the pairing. Steps are summed per minute and stamped at the minute's
start, so the minute in which the watch changed hands carried the previous wearer's steps, and an
hourly activity period could carry up to an hour. The watch now stores its pairing time, and a
reading or activity hour stamped before it is never queued for the current wearer (`WearerWindow`,
`ActivitySharing`; `WearerWindowTest`, `ActivitySharingTest`).

What this does not show: whether the Keystore key is hardware-backed on a real watch (C-19.b, needs
the target hardware).

## The server refusing Help: kept, backed off, sent once (29 November 2026)

Pull request 136, commit `7abc367`, real-sensor job 141233175719: **62 of 62 steps passed.** The demo
server's test-only fault switch (`IRA_DEMO_FAULTS=1`, set only by the emulator workflow) answered the
watch's Help with 503 three times.

| Step | What it shows | Result |
|---|---|---|
| `server_errors_help_kept_and_sent_once` (C-24.a) | 3 attempts refused with 503; the watch kept the Help, and the fourth attempt opened **exactly one** alert (`help_requested`), with the watch's position | pass |
| `server_errors_backed_off` (C-20.b) | between the refused attempts, 4.2 s, then 19.5 s: the watch waits longer after each failure. The outbox's nominal waits are 5 s, then 10 s (it tries again on its next pass after that); the first gap is 0.8 s under 5 s, within the 1 s allowed for the server's and the emulator's clocks | pass |

**Two things found on the way.**

1. **A defect, fixed: two outbox passes at once.** Four places send the outbox (the Help handler, the
   sync loop, the service's tick and the periodic worker), and nothing kept two passes from reading
   it at the same moment. Both then saw a Help that had just failed as due, and sent it again before
   its back-off; two passes could even send the same event at the same time (the server's
   idempotency keeps that to one alert). The drain is now one pass at a time (`OutboxDrain`, holding
   the outbox's lock). `OutboxDrainTest` runs two passes together: one send with the lock, two
   without it.
2. **Behaviour as designed: the position follow-up.** Runs 46220864383 and 46223949386 still showed a
   second attempt 3.6 to 3.7 s after the first refusal. There the Help had gone without a position,
   and the position followed as a new urgent event. A newly queued event goes at once and takes the
   queue with it, so a new Help never waits behind an older event's back-off. With the position in
   hand before the press, the back-off is measured on its own (this run).

While testing the switch, a second server defect was found and fixed: an `X-Idempotency-Key` the
database cannot store (outside 8 to 120 characters) opened the alert and then failed with 500, so a
retry would open another. It is now refused with 422 before anything happens
(`tests/tenancy/test_care_location_db.py`).

## Activity on the watch, and activity shared only under consent (29 November 2026)

Simulated-sensor jobs 141276206457 (commit `1923815`, 24 of 24 steps) and 141282673826 (commit
`903c2fb`, **27 of 27**). A recording of a person walking (UCI HAR, CC BY 4.0, fetched in CI with the
training scripts' SHA-256 pin, never committed) was played into the emulator's accelerometer and
gyroscope through its console at 25 Hz.

| Step | What it shows | Result |
|---|---|---|
| `activity_replay_prepared` (F7.d) | 1,600 samples of walking, the console reached, and no activity line on the face before the replay | pass |
| `activity_estimate_shown` (F7.d) | after a 96 to 100 s replay, the face shows the watch's own estimate: "On the move today: about 1 min (the watch's estimate)" | pass, both runs |
| `activity_hours_not_sent_without_consent` (F7.f) | consent off: walking replayed and the open period closed; once consent was then granted, the server still held no activity at all (`sources: []`) | pass |
| `activity_hours_sent_under_consent` (F7.f) | consent on: the same again, and the period arrived from this watch, `source: simulated`, 1 active minute today | pass |

The period is closed by the debug build's close-the-hour receiver (debug source set only; the
release APK does not contain it), so the run need not wait for the top of the hour; closing on the
hour itself is covered by `ActivitySharingTest`. Checked on the JVM first with the real model: the
replay is classed walking or stairs, standing as standing or other, and a still gyroscope as a
sensor fault.

**Found on the way, fixed:** the rule that kept another wearer's activity out of a record dropped
whole hours that began before the pairing, so a new wearer lost up to their first hour. It now drops
the 10-second windows taken before the pairing and sets the open hour aside when the wearer changes
(`ActivitySharingTest`).

**C-20.a, not yet recorded.** In real-sensor job 141282674003 the app was killed three times with the
watch offline: it came back each time, the queue went 4, 24, 43, 62 lines with none lost, every line
whole and sealed, and all 62 reached the server afterwards. The step still failed on its own
threshold (it wanted 10 lines on disk before the first kill; the emulator had written 4). The
threshold is now 3, and C-20.a waits for that run.

**C-20.b, open question.** The same job's back-off step measured 3.8 s, then 10.4 s, between the
refused attempts (the earlier passing run: 4.2 s, then 19.5 s), with the alert's position in hand.
The next run records each refused attempt's idempotency key, to show whether a second Help was
queued.

## C-20.a verified; C-20.b back to accepted (29 November 2026)

Real-sensor job 141294434030, commit `48971e3`.

- **`crash_queue_intact` (C-20.a): pass.** Offline, the app was killed (kill -9) three times while it
  was writing readings. It came back each time, and the queue lost nothing: 3, 23, 45, then 64 lines,
  every line whole and sealed, no unreadable file. **`crash_queue_sent_after`: pass**: back online, the
  65 queued readings went (294 new readings on the server).
- **`server_errors_backed_off` (C-20.b): fail, and C-20.b goes back to accepted.** All three refused
  attempts carried the same idempotency key, so it was one Help backing off, not a second Help. The
  gaps were 3.9 s, then 20.9 s. Over three runs the first gap was 3.8, 3.9 and 4.2 s, never the
  outbox's 5 s; the earlier recording of C-20.b as verified rested on the 4.2 s run alone. The outbox
  times its back-off by the wall clock, which the emulator may correct (the step sends GPS fixes just
  before the press). The next run records the emulator's clock against the host's before and after.
- **Found, fixed: a clock moved back could hold a Help.** Because the back-off is timed by the wall
  clock, a correction backwards (by the network, GPS or by hand) would have made a backing-off Help
  wait out the whole correction: a day back, a day's wait. A wait longer than the longest back-off
  (5 minutes) can only mean the clock moved back, so that event is now due at once
  (`Outbox.due`, `OutboxDrainTest.aClockMovedBackDoesNotHoldAFailedHelp`).

**C-20.b, after the clock was measured (job 141306393749, commit `fa4e95b`, 64 of 64 steps).**
The emulator's wall clock against the host's was −0.295 s before the Help and −0.285 s after: no
correction, so a clock jump does not explain the short first wait. One idempotency key on all three
refused attempts; gaps 4.3 s, then 17.9 s. Over four runs the first wait was 3.8, 3.9, 4.2 and 4.3 s
against the outbox's nominal 5 s, and the second always much longer (10.4 to 20.9 s). Every urgent
send goes through `OutboxDrain.pass`, which re-reads the outbox under its lock, so the shortfall is
still unexplained. What is shown: one Help keeps its key on every attempt and the waits grow. C-20.b
stays **accepted** until the first wait is explained; the step now checks one key, spaced attempts
(first wait at least 3 s) and a growing wait, and records the exact gaps.

## C-20.b verified: the short first wait found and fixed (30 November 2026)

**Cause.** Instrumented run 46335670286 logged each outbox attempt and every device POST. The Help
was sent without a position, which arrived about 4 s later and was queued. A newly queued event is
due at once and takes the queue with it, so the backing-off Help went again **993 ms before its due
time** (`attempts=1 dueInMs=993 queue=help:1,help_location:0`). The same run showed the third
attempt **9.7 s late**: nothing woke the outbox when a back-off ended, so it waited for the sync loop.
It was a product defect, not a measurement one; the emulator's clock was steady throughout.

**Fix** (`Outbox.kt`, `CareForegroundService.kt`, #138):

- An event that only adds to one already waiting (`help_location`) now waits out the queue's
  back-off. Every other new event, a new Help above all, is still due at once (D-092).
- The service drains the outbox when the next back-off ends (`scheduleRetry`), capped at the
  longest back-off, so a clock change cannot hold a Help.
- Unit tests in `OutboxTest.kt` cover the waiting position, with a new Help still going at once as
  the negative control.

**Verified on the emulator** (job 141639882076, `server_errors_backed_off`, one Help refused with 503
three times):

| | Before (four runs) | After |
|---|---|---|
| First wait | 3.8 to 4.3 s | **5.0 s** |
| Second wait | 10.4 to 20.9 s | **10.0 s** |
| Third wait | n/a | **20.0 s** |
| Watch's own log: each retry against its due time | 993 ms early; 9.7 s late | **4 to 5 ms after** |

All three refused attempts used one idempotency key (`1068b14f`), and exactly one alert opened, with
its position. The late position was queued during the back-off, waited, and went right after the
Help succeeded. The emulator's clock was steady (−0.136 s before and after). The step now checks
the policy itself: the first wait at least 5 s, the second 10 to 16 s, and no attempt the watch
logged before its due time.

## The fall countdown by voice, the aosp flavour without Google, the phone's streaming (30 November 2026)

Run 46353406605, commit `eff85b6`, 30 November 2026 (the native checks on pull request 137). Every job
passed: the Wear OS journey (64 steps), the simulated-sensor journey (33 steps), the aosp journey
(18 steps) and the phone journey (19 steps).

**C-5.a: a negative, a doubt or trouble never ends the countdown as OK** (group `fall_doubt`, the
simulated-sensor job, job 141631850328). A synthetic fall starts the countdown (alert `asking`).
The words are handed to the countdown where the recogniser's result goes. The debug build's
`SpokenAnswerReceiver` and `HeardInjection` do this, because the emulator has no recogniser.

| Heard | Countdown | Alert |
|---|---|---|
| "no" | still shown, 18 s left | `asking` |
| "I don't know" | still shown | `asking` |
| "I'm okay but I feel dizzy" | still shown | `asking` |
| (no answer: the countdown ran out) | "Help request received." | `open`, outcome `no_answer` |
| control, a second fall: "I'm OK" | gone | `resolved`, outcome `answered_ok` |

The control shows the words reached the countdown, so the three answers above were heard and not
read as OK. In an earlier run of the same group (run 46335730946) the three answers passed in the
same way.

**C-18.a is not checked here.** The Wear OS emulator image has no text-to-speech engine. The watch's
own line reads `not ready status=-1`, and nothing was spoken in runs 46335730946, 46344718743 or
46353406605. The journey records this as `not_checked`; it is not a pass. The countdown ran on
without speech, as it must. C-18.a stays accepted, for a watch with an engine.

**D1b.a, D1b.b, E2.j: the aosp flavour on plain Android with no Google service** (job 141631850251).
The image is `sdk_phone64_x86_64-userdebug`, API 34, with 172 packages. It has none of
`com.google.android.gms`, `com.google.android.gsf`, `com.android.vending` or the Wear apps. The same
core journey as on Wear OS passed: pairing with a code, permissions, Help, and the alert on the
server (`help_requested`, `open`). Then:

- `aosp_app_is_home`: `care.ira.watch.debug/care.ira.watch.ui.MainActivity` is one of the HOME
  candidates, `set-home-activity` answers `Success`, and the home key brings the app to the front.
- `aosp_shown_over_lock_screen`: the swipe lock screen was turned on and the screen put to sleep and
  woken. `isKeyguardShowing=true` and `mKeyguardOccluded=true`, with focus on the app's
  MainActivity (`showWhenLocked`).

The server lists the device as platform `wearos`. That is the default value the coordinator's
pairing request carries, not something the watch reports.

**C-12.a: the phone app reads Talk as a stream** (job 141631850144, the Android phone emulator, the
debug build's native client `expo/fetch`). The demo server's test-only pace switch (`IRA_DEMO_FAULTS=1`,
`/_demo/pace`) sent the reply's four lines 6 s apart. The screen readings:

- 1 sentence at +0 s;
- 2 sentences at +6.7 s;
- 3 sentences at +12.9 s;
- the end line was sent at +18 s.

So each sentence showed before the reply had finished. The same held in run 46335730946.

Also in this run:

- **F7.d:** the activity line came back ("On the move today: about 1 min") after 192 s of the
  recorded walk. 96 s was too little on a loaded runner (run 46335730946).
- **Unpair:** an unpair stalled once (run 46348073563: the warning stayed, and the server saw
  nothing). It passed here, and the app's own lines read `confirmed`, then `result=Unpaired`. Pull
  request 144 found the cause: on a warning that runs off the screen, the tap meant for Unpair landed
  on Keep paired. The screen now scrolls and the journey taps Unpair by its description. The app's
  lines stay in the step.

## C-19.c verified: a storage-key failure on the emulator (30 November 2026)

**The defect, found by reading the code before the run.** When the storage key could not be used,
the outbox wrote urgent events minimised. A late Help position (`help_location`), however, keeps
its position at the top of its body, outside the fields that were removed, so it would have been
written to disk in plain text. Now it is never written unsealed: with the key unusable it is not
written at all, and the alert says the location is unknown. `SENSITIVE_FIELDS` now also covers
`latitude`, `longitude` and `accuracy_m` (pull request 146).

**How the run breaks the key.** The debug build's storage-fault switch (`src/debug` StorageFaults
and StorageFaultReceiver) makes sealing throw, as a broken Keystore's would. The release build's
copy has no switch: `StorageFaultReleaseTest` and `test_watch_synthetic_fall.py` check this, each
with a negative control.

On the merged code, job 141862556975 (run 46422960058, `wear-emulator`) passed 68 of 68 steps. It
needed no retry anywhere: the unpair step confirmed once. The earlier job 141684514093 gave the same
result.

| Step | Result |
| --- | --- |
| `storage_fault_on` | the broadcast reached StorageFaultReceiver |
| `storage_fault_help_queued_offline` | offline; Help pressed; "Waiting for connection. Help request saved."; nothing reached the server |
| `storage_fault_nothing_sensitive_in_clear` | every store was read with `run-as`. The outbox held one line, the Help, unsealed and minimised (`degraded`, no position, no words), and no late-position line. The readings file held no lines: readings are kept in memory. The position appeared in no unsealed line. |
| `storage_fault_queue_delivered_once` | with the fault turned off and the connection restored, the Help arrived exactly once (`help_requested`, via button) |

## C-18.a verified: the watch's speech on an open engine (30 November 2026)

**A product defect found on the way.** The Wear OS emulator image has no text-to-speech engine, so
eSpeak NG was installed on the emulator for testing, from F-Droid: versionCode 22, sha256
`0a7822fec54d7f7ae759ffedc9afeaa77f809587b171fb2101998787821ec790`, matching F-Droid's index. It was
made the default engine, but the watch app still reported "not ready" (status -1). The app targets
SDK 35 and declared no `<queries>` for `TTS_SERVICE` or `RecognitionService`. Android 11+ package
visibility then hides any engine or recogniser outside the system image: on the emulator, and on a
real watch with a downloaded engine or on the aosp flavour. Both queries are now in the main
manifest, and a readiness test keeps them there (pull request 152).

**The run.** Job 142131168788 (`wear-emulator-simulated`, run on pull request 152's merged head)
passed 35 of 35 steps, including the fall-doubt group and the speech check. The speech check comes
from the app's own `IraSpeech` lines:

| Check | Result |
| --- | --- |
| Engine | `ready com.reecedunn.espeak` |
| Sentences accepted by the engine | 6 |
| Each finished within its time limit | yes: no problem found |
| One sentence at a time | yes: none started before the one before it ended |
| Volume raised for a louder sentence and put back | 5 raises from 11 to 15, each put back to 11 |

**What it does not show.**
- Every sentence was finished by the app's own `stop`, within its limit. None reported `end`
  (done) from the engine, so a sentence completing naturally is not shown.
- Sound reaching a speaker is not observable on an emulator.

On a physical watch, both are part of C-17.b and C-23.e. Also from this run: with speech on, the
third "not OK" answer landed after the countdown ran out into the alert (outcome `no_answer`). That
is as safe as a countdown still asking: C-5.a forbids only ending it as OK.
