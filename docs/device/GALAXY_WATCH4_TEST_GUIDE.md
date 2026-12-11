# IRA CARE on your Samsung Galaxy Watch 4: step-by-step test guide

Written 1 December 2026 for Praveen, doing it alone from a **Windows laptop** (or from an
**Android phone** only, section 2B). No Mac is needed. **WAITING FOR OWNER**: none of this has
been run yet; the app has only run on emulators (`STATUS.md`).

What it moves: the watch app from "runs on the emulator" to "runs on a physical watch". Every
result is recorded as **stand-in device: Samsung Galaxy Watch 4 (SM-R8xx), Wear OS**, never as
IRA watch validation (section 6). Fictional people only; texts, calls and SOS messages are logged
on the test server, never sent. **No real falls:** the fall tests use the debug build's synthetic
fall.

This guide extends `docs/evidence/device/GALAXY_WATCH4_TEST.md` (the phone-only care journey) with
a Windows route, the device diagnostics report and the full device checklist.

Allow about **3 hours** for sections 1 to 4 (one test server run) and **one ordinary day** for the
battery and background tests (section 4, D13 and D14), which need no server.

## 1. Get the app and a test server from CI (10 minutes, then 15 minutes waiting)

1. Open the repository on GitHub, **Actions**, **watch device test server (manual)**,
   **Run workflow**, choose **3** hours (the most a session needs; up to 5), **Run workflow**.
2. After about 15 minutes, open the run. Its **Summary** shows the server address,
   `https://….trycloudflare.com`. Copy it into a note; it changes every run.
3. On the same page, **Artifacts**: download **ira-watch-test-apk** and unzip it. You get
   `app-wearos-debug.apk`: the watch app's debug build, signed by the build machine's debug key
   (installable on your own watch, never for a person's). It contains the test-only commands this
   guide uses (synthetic fall, diagnostics); no release build does.

## 2A. Install from a Windows laptop (20 minutes)

1. Download **SDK Platform Tools for Windows** from Google's Android developer site. Unzip it to
   `C:\platform-tools`. Open **Command Prompt** and type `cd C:\platform-tools`.
2. Watch: **Settings → About watch → Software information**, tap **Software version** five
   times until "Developer mode turned on".
3. Watch: **Settings → Developer options**: **ADB debugging** on, **Debug over Wi-Fi** (or
   **Wireless debugging**) on. Laptop and watch on the **same Wi-Fi**.
4. Watch: **Wireless debugging → Pair new device**. It shows an address like `192.168.1.23:41234`
   and a six-digit code. Laptop: `adb pair 192.168.1.23:41234`, type the code. It says
   "Successfully paired".
5. Watch: back on **Wireless debugging**, note the address shown under **IP address & port**
   (a different port, e.g. `192.168.1.23:37555`). Laptop: `adb connect 192.168.1.23:37555`.
   Then `adb devices` lists the watch as `device`.
6. Laptop: `adb install -r "%USERPROFILE%\Downloads\app-wearos-debug.apk"`. It says `Success`.
   The watch now has **IRA CARE** (package `care.ira.watch.debug`).

Useful from now on:
- type text into a selected field on the watch: `adb shell input text "https://….trycloudflare.com"`;
- a screenshot: `adb exec-out screencap -p > step05.png` (saves in `C:\platform-tools`);
- the watch's log for one test: `adb logcat -c` before, `adb logcat -d > step05_log.txt` after.

## 2B. Or install from an Android phone only

Follow `docs/evidence/device/GALAXY_WATCH4_TEST.md` section 2 (Bugjaeger or Wear Installer 2).
Every `adb shell …` command in this guide is typed in Bugjaeger's **Shell** without the
`adb shell` prefix.

## 3. Pair the watch to the test server (10 minutes)

1. Laptop or phone browser: the server address followed by `/login`. Sign in as
   `praveen@example.com` with the password saved as the repository secret
   `IRA_WATCH_TEST_DASHBOARD_PASSWORD`.
2. Watch, IRA CARE: **Test server…**, type the address (`adb shell input text "…"`), **Save**.
3. The pairing screen shows a short code, like **K7P-4QX** (a new one every 10 minutes).
4. **Praveen**, tab **Health and wellbeing**: type that code in **Code shown on the watch**, **Pair this
   watch**. Within a few seconds the watch pairs itself. Then allow every permission it asks for;
   on the settings page it opens, body sensors **All the time**.

   The long way still works: **Create a pairing code** (works once, 15 minutes; never post it
   anywhere public), then type it on the watch (`input text …` from Bugjaeger's Shell) and **Pair**.

## 4. The device checklist

Never fall, never throw or drop the watch: D7, D8 and D18 use synthetic events and traces. For each item: do the steps, decide pass or fail against the criterion, and record what the
"Record" column asks in the results file (section 5). "IDs" are the requirements in
`docs/progress/requirements.json` the item gives evidence for.

| # | Item | Steps | Pass when | Record | IDs |
|---|---|---|---|---|---|
| D1 | **Diagnostics start** | `adb shell am broadcast -n care.ira.watch.debug/care.ira.watch.debug.DiagnosticsReceiver -a care.ira.watch.debug.DIAGNOSTICS --es cmd start` | the log shows `IraDiagnostics: diagnostics started` (`adb logcat -d -s IraDiagnostics`) | time started, battery % | — |
| D2 | **Install, launch, pair** | sections 2 and 3 | the home screen shows **I'm OK** and **Help** | screenshot | D1.j |
| D3 | **Sensors and real sampling rates** | run D16's report once now (watch on the wrist, arm still for the 6 s) | the report's `accelerometer_at_50hz.mean_hz` is **49.5 or more** and `gaps_over_40ms` is **0**; `heart_rate_sensor` is true | the report's `sensors` list and both measured rates | D1.j (stand-in) |
| D4 | **Heart rate from the wrist** | wear it 10 minutes; dashboard, Praveen, **Health and wellbeing** | the heart-rate card is **fresh** with a value from your wrist | screenshot (no need to record the value) | D1.j |
| D5 | **Speech out (speaker)** | wait for a check-in (every 15 to 20 minutes outside quiet hours), or trigger D7's synthetic fall | the watch **says** the question aloud, clearly, at arm's length | pass/fail; how loud and clear (1–5) | C-5.b, D1.a |
| D6 | **Speech in (microphone), check-in by voice** | at a check-in, answer aloud "Yes, I'm fine" | the dashboard's **Timeline** shows the answer; an interrupted answer (press Back mid-answer) is never recorded as an answer you did not give | screenshot of the Timeline; pass/fail for the interruption | C-17.a, C-17.b, D1.a |
| D7 | **Fall countdown, answered** | `adb shell am broadcast -n care.ira.watch.debug/care.ira.watch.debug.SyntheticFallReceiver -a care.ira.watch.debug.SYNTHETIC_FALL --ef peak_g 3.2 --ei still_seconds 20`; when asked, say "I'm OK" (and once, tap **I'm OK**) | the watch vibrates, asks aloud, counts down 30 s; your answer stops it; nothing escalates | screenshot of the countdown; spoken and tapped results | C-5.b |
| D8 | **Fall countdown, not answered** | the same broadcast; say nothing | at 0 the dashboard shows a **fall alert** | screenshot of the alert | C-5.b, D1.j |
| D9 | **Help / SOS** | press **Help** | the watch says "Help request received."; the dashboard shows "Asked for help"; **I'm on my way** there shows "… is on the way." on the watch within a minute; **Where:** gives a position near you (outdoors) | screenshots; seconds from press to dashboard | D1.j, D1.f |
| D10 | **Offline queue** | airplane mode on, press **Help**, wait 1 minute, airplane mode off | "Waiting for connection. Help request saved." then **one** alert on the dashboard, not two | screenshots; the count | D1.j |
| D11 | **Reboot** | restart the watch; open nothing | IRA CARE is running and still paired (its notification is back); **Help** works | pass/fail; minutes until it was back | D1.j |
| D12 | **Screen reader (TalkBack)** | **Settings → Accessibility → TalkBack** on; swipe through the home screen; double-tap **I'm OK**; TalkBack off afterwards | every button is read with its label; the double-tap works | pass/fail per button | C-23.e (watch part) |
| D13 | **Keystore** | in D16's report, `keystore.test_key_security_level` | `TRUSTED_ENVIRONMENT` or `STRONGBOX` (hardware-backed) | the value | C-19.b (stand-in) |
| D14 | **Background survival, a full day** | after D1, wear the watch through an ordinary day **unplugged** (put it on at breakfast, write the report at bedtime). The test server need not be running: the app keeps running and queues what it cannot send | D16's report: `background_kills_since_start` is **0**, and the app's notification was present all day | the report's `app_exits_since_start` and `background_kills_since_start` | D1.j |
| D15 | **Battery drain over the day** | as D14; do not charge during it | recorded, not pass/fail: the report's `battery_drain.per_hour`; a waking day (16 h) needs **6 % an hour or less** to end above 0 | `battery_drain` and the start and end percentages | F7.k (stand-in only) |
| D16 | **Diagnostics report** | `adb shell am broadcast -n care.ira.watch.debug/care.ira.watch.debug.DiagnosticsReceiver -a care.ira.watch.debug.DIAGNOSTICS --es cmd report`, wait 10 s, then `adb pull /sdcard/Android/data/care.ira.watch.debug/files/ .` (or `adb logcat -d -s IraDiagnostics > diagnostics.txt`) | a file `ira_diagnostics_<time>.json` | the file itself | all of the above |
| D18 | **Fall detection replay (no falling, nothing dropped)** | `adb shell am broadcast -n care.ira.watch.debug/care.ira.watch.debug.DetectorReplayReceiver -a care.ira.watch.debug.REPLAY`, wait 20 s, then `adb pull /sdcard/Android/data/care.ira.watch.debug/files/ .`; once more with `--ez countdown true` added, to let the first detected trace start the countdown (answer **I'm OK**) | the report `ira_replay_<time>.json` says the model is `ira-fall-v3-licensed` (not "none"), `agree_with_expected` is recorded, and `inference_ms_max` is under 100 ms; the countdown starts from the replayed detection | the report. **Synthetic traces only:** it shows the detector and model run on this watch and how fast, not how it detects real falls | C-5.b (countdown from a detection), F4.g stays blocked |
| D19 | **Blood oxygen on demand (SDK build only)** | only with the build made with Samsung's Health Sensor SDK (`BuildConfig.SPO2`, `docs/security/SAMSUNG_HEALTH_SENSOR_SDK.md`); without partner approval, turn on Health Platform developer mode as that page says. On the face tap **Blood oxygen**; arm still on a table for about 30 s. Then take Samsung Health's own reading straight after | a value appears with "a wellness reading, not for medical use" and nothing else; it reaches the family app's **My health** only if you chose to share it; no alert, check-in or report mentions it | both values and their times, as seen (no clinical claim); pass/fail for the label and the sharing choice. A build without the SDK: `not run`, with the reason | — (D-142: the reading drives nothing) |
| D20 | **24 hours unplugged under a set workload** | start from a full charge after D1; wear the watch for 24 hours including a night in quiet hours (22:00 to 07:00 by default); during the day: check-ins at the default window, one **Help** (D9, acknowledged from the dashboard), one synthetic fall (D7, answered), two **Talk to IRA** conversations, and the phone or Wi-Fi connected throughout; no charging. D16's report at the start and the end | the watch ends the 24 hours **above the 15 % low-battery line** (the product's default alert level) and `background_kills_since_start` is **0**; the alert and the fall both reached the dashboard | start and end percentages, `battery_drain.per_hour`, the two reports, and anything you changed in the workload. An engineering target from the audit of 11 December 2026, not a requirement | D1.j (stand-in) |
| D17 | **Unpair** | home, **Unpair watch…**: warning first with **Keep paired**; then **Unpair** | the watch returns to pairing; the dashboard shows no paired watch | screenshots | C-21.d |

Do D17 last, after the day of D14 and D15 (or the 24 hours of D20, which can replace that day: it records the same report twice). D19 needs the SDK build and is skipped, as `not run`, without it. For **several ordinary wearing days** (false alarms, cancellations, delivery, restarts and battery over a week), follow `ORDINARY_WEAR_PROTOCOL.md`; the report's `wear_events` section (report version 2) carries its counts. If the tunnel holds back the server's live stream, D9's "on the way" may not arrive:
record it as a fail with that note (`docs/evidence/device/TUNNEL_CHOICE.md`).

**What the diagnostics report contains, and what it never does.** Sensors (type, maker, maximum
rate, range), the accelerometer's and gyroscope's measured rate at 50 Hz, whether a heart-rate
sensor, a microphone and a speaker are listed, the Keystore's security level for a throwaway
test key (deleted at once), whether TalkBack is on, battery percentages and charging state every
15 minutes since D1, the app's exits as Android records them, and whether the app is exempt from
battery optimisation. **Never**: serial number, IMEI, accounts, location, contacts, heart-rate
values or any recording (`watch/app/src/debug/java/care/ira/watch/debug/DeviceDiagnostics.kt`).

## 5. Sending the results back

1. Copy `docs/evidence/device/RESULTS_TEMPLATE.json` (or ask for it), fill in each item's
   `result` (`pass`, `fail` or `not run`) and `notes`, and attach:
   - the diagnostics file from D16 (first run, D3, and the end-of-day run, D14 and D15);
   - the screenshots named by item number (`D07_countdown.png`).
2. Paste or send them back. They are filed as `docs/evidence/device/galaxy_watch4_<date>/`, and
   `STATUS.md` and `docs/trl/TRL_ASSESSMENT.md` are updated from them.

## 6. How the results are recorded (the rules)

- In `docs/progress/requirements.json` under its existing rules, with the label **stand-in
  device: Samsung Galaxy Watch 4 (SM-R8xx), Wear OS**, as `device` evidence pointing at the
  results folder. A requirement moves only when every item mapped to it passed.
- Nothing is recorded as IRA watch validation. F3.e, F4.g and F7.k ("on the IRA watch") and F3.d
  (raw PPG through Samsung's SDK) stay blocked whatever this run shows; D15's battery figure is a
  stand-in measurement only.
- A failed item is recorded as failed, with its notes, and fixed in the software before the item
  is run again.
- The TRL assessment moves the watch app from "validated in a lab environment (emulator)" towards
  a physical device only for what passed (`docs/trl/TRL_ASSESSMENT.md`).
