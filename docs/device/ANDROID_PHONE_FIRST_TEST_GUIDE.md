# IRA CARE on a Galaxy Watch: the Android-phone-first test guide

Written 11 December 2026. **This is the one guide to follow.** It replaces the order of
`GALAXY_WATCH4_TEST_GUIDE.md` (Windows-laptop first) and `docs/evidence/device/GALAXY_WATCH4_TEST.md`
(phone only, 12 steps) for anyone testing with **an Android phone and the watch, and no Mac or laptop**. Those two
files stay as the record of what was asked before; the checklist rows `D1` to `D20` below are the same rows,
with the same pass criteria, so evidence recorded against either points at the same requirements.

**Status: WAITING FOR OWNER.** Nothing in this guide has been run on a physical watch by the project. The owner's
three reports of 8 December 2026 (pairing, Help opening an SOS alert, readings arriving) are recorded as the owner's
reports in `docs/evidence/device/FEATURE_TEST_2026-12.md` (rows W1, W5, W11) and are **not** independently
verified: there is no log, screenshot or measurement behind them in the repository. Running this guide is what
would turn them into evidence.

## Rules for every test

- **Fictional people only.** The test server holds the demo household (Praveen Kamineti, Uday, Sravani Perni). The
  founder testers are consenting adults wearing the watch. **No vulnerable person, no real care record.**
- **Never fall, never throw or drop the watch.** Every fall test uses the debug build's synthetic fall or a recorded
  replay. Nothing in this guide asks for a real or staged fall.
- **No real messages or calls.** The test server's text, call and push providers log only
  (`.github/workflows/watch-device-test.yml` refuses any messaging setting). To send a real text, use the separate
  procedure in `docs/ops/NOTIFICATION_TRIAL.md`.
- **Results are "stand-in device" results.** Record them as *stand-in device: Samsung Galaxy Watch 4 (model as
  confirmed in test 1), Wear OS version as confirmed*. They never validate the IRA watch (`docs/device/GALAXY_WATCH4_TEST_GUIDE.md` section 6).
- **A failure is recorded as a failure**, with the note, and nobody edits the guide to make it pass.
- **Not run is a result.** If a test cannot be done (no second phone, no SDK build), write `not run` and the reason.

## What you need

| You need | Why |
|---|---|
| The Galaxy Watch 4 and its Android phone, on the **same Wi-Fi** | pairing for the install, and the test server |
| A GitHub sign-in with access to the repository, in the phone's browser | to start the test server and download the APKs |
| The repository secret `IRA_WATCH_TEST_DASHBOARD_PASSWORD` saved once | the dashboard and family app password (12+ characters) |
| **Bugjaeger** or **Wear Installer 2** from Google Play, on the phone | install the APK and type the diagnostic commands (the Android-phone route to `adb`) |
| A second phone, optional | test 21 (family notifications) and test 14 from a second screen |

Where this guide says "type in Bugjaeger's Shell", it means the `adb shell` commands in `GALAXY_WATCH4_TEST_GUIDE.md`
with the leading `adb shell` removed. This guide has not been run in Bugjaeger by the project; if a button is
labelled differently in your version, use the label you see and note it in the results.

## Evidence you collect, for every test

A results line: **test number, pass / fail / not run, one line of notes**, plus the named screenshot or file. Watch
screenshot: press **Home and Back together** (it lands in the watch's Gallery; share it to the phone) or use
Bugjaeger's screenshot. Dashboard and family-app screenshots: the phone's own. Name files `T07_helpbutton.png`.
Send them back; they are filed under `docs/evidence/device/galaxy_watch4_<date>/`. Nothing is filed as
"verified" until a person reads it against the pass criterion.

---

## Test 1. Confirm the watch model and Wear OS version

**Steps.** On the watch: **Settings → About watch** (or **Software information**). Write down **Model number**
(for example `SM-R870`), **Software version**, **One UI Watch** version, **Android / Wear OS** version. On the
phone, **Galaxy Wearable → Watch settings → About watch** shows the same.
**Expected.** A model number beginning `SM-R8`. `SM-R860` and `SM-R870` are the Bluetooth models (40 mm and 44 mm);
`SM-R865` and `SM-R875` are the LTE models.
**Pass / fail.** Pass when the model, software and Wear OS version are written down from the watch itself. (This
test cannot fail; it fixes what every later result is a result *for*.)
**Evidence.** Screenshot of **About watch** and **Software information**, named `T01_about.png`.
**Known limitations.** The repository records `SM-R870` from the owner's report, which is **unconfirmed** until this
screenshot exists. If it is a Bluetooth model it **cannot show independent LTE operation**; every test here then
runs over Wi-Fi or through the phone.
**Requirements.** D1.j (stand-in).
**Troubleshooting.** If **About watch** is missing, open **Settings → General → About watch**. Model numbers are
also on the back of the case.

## Test 2. Start the test server

**Steps.** On the phone's browser: the repository on GitHub → **Actions** → **watch device test server (manual)** →
**Run workflow** → choose **3** hours (up to 5) → **Run workflow**. After about 15 minutes open the run; its
**Summary** shows an address `https://….trycloudflare.com`. Copy it into a note.
**Expected.** The summary shows the address and the shutdown time. The server and dashboard are up; open
`<address>/login`.
**Pass / fail.** Pass when `<address>/login` shows the sign-in page and you can sign in as `praveen@example.com`
with the secret password. Fail if the job fails or the address does not answer after 25 minutes.
**Evidence.** Screenshot of the summary (address visible; it is public and changes every run) and of the dashboard
after sign-in, `T02_server.png`.
**Known limitations.** The server lasts **at most 5 hours** and shuts itself down. It is a free quick tunnel: it can
hold back the live stream (affects test 14). It cannot run the 24-hour test (see `docs/ops/ENDURANCE_TESTS.md`).
**Requirements.** G2.e is **not** shown by this test.
**Troubleshooting.** "Create the repository secret…" in the log means `IRA_WATCH_TEST_DASHBOARD_PASSWORD` is missing
(**Settings → Secrets and variables → Actions**). A failed APK job usually clears on **Re-run failed jobs**
(infrastructure flake). Do not ask for a paid runner before you have read the job's actual error.

## Test 3. Download the correct APK

**Steps.** On the same run page, **Artifacts**: download **ira-watch-test-apk** (the watch) and, for tests 21 and 22,
**ira-family-test-apk** (the phone). Extract the zip in the phone's Files app. You get `app-wearos-debug.apk`
and `ira-family-test.apk`.
**Expected.** The watch file is the **wearos debug** build, package `care.ira.watch.debug`. (Not the `aosp` build,
not a release build: only the debug build has the synthetic-fall and diagnostics commands.)
**Pass / fail.** Pass when both files extract and are non-empty. Fail if the artifact is missing.
**Evidence.** Screenshot of the Files app listing, `T03_apk.png`.
**Known limitations.** Debug-signed on the build machine. Installable on your own devices, **never for a person
who is being cared for**. The artifact is kept 7 days.
**Requirements.** D1.j.
**Troubleshooting.** Artifacts need you to be signed in to GitHub in the same browser. If the phone's browser
saved a `.zip` you cannot open, use the Files app **Extract**.

## Test 4. Install on the watch from the Android phone

**Steps.** Watch: **Settings → About watch → Software information**, tap **Software version** five times
(developer options on). **Settings → Developer options**: **ADB debugging** on, **Wireless debugging** on.
Watch: **Wireless debugging → Pair new device** (note the IP, port and six-digit code). Phone, **Bugjaeger**: connect
over Wi-Fi with that pairing address and code, then connect to the address shown under **Wireless debugging**
(a different port). Install `app-wearos-debug.apk`.
**Expected.** The watch lists **IRA CARE**. Opening it shows **Pair this watch** and **Test server…**.
**Pass / fail.** Pass when the app opens. Fail when installation is refused (record the message).
**Evidence.** Screenshot of the app's first screen, `T04_installed.png`.
**Known limitations.** Debug-signed; the SDK blood-oxygen build is separate (test 19 notes).
**Requirements.** D1.j, D2 (stand-in).
**Troubleshooting.** "Unable to connect": watch and phone on the same Wi-Fi (not a guest network), re-open
**Wireless debugging** (the port changes each time). "INSTALL_FAILED_UPDATE_INCOMPATIBLE": uninstall the old debug
app first. Turn **ADB debugging** and developer options **off** again when you finish.

## Test 5. Pair the watch to the test server

**Steps.** Phone: `<address>/login` → **Praveen** → tab **Health and wellbeing**. Watch: **Test server…**, type the
address (in Bugjaeger's Shell: `input text 'https://….trycloudflare.com'` with the field selected), **Save**. The watch
shows a code like **K7P-4QX**. Dashboard: type it in **Code shown on the watch**, **Pair this watch**.
**Expected.** Within seconds the watch shows "Paired." then asks for permissions (test 6).
**Pass / fail.** Pass when the dashboard lists the watch as paired. Fail if the code is refused (codes last 10
minutes; the long-form code lasts 15 minutes and works once).
**Evidence.** Screenshot of the watch after pairing and of the dashboard's device line, `T05_paired.png`.
**Known limitations.** https addresses only. The pairing code is a credential: never post it publicly.
**Requirements.** D1.j.
**Troubleshooting.** A typo in the address shows an error on **Save**. A new server run means a new address and a
new pairing. Re-pairing after an unpair is test 22.

## Test 6. Grant the required permissions

**Steps.** When the watch asks, allow **body sensors**, **physical activity**, **microphone**, **notifications**,
**location**. Open the settings page it offers and set body sensors to **All the time**.
**Expected.** The home screen shows **I'm OK** and **Help**, and an IRA CARE notification stays on the watch.
**Pass / fail.** Pass when every permission is granted and the notification is present. Fail if the app falls back to
a permission screen or the notification never appears.
**Evidence.** Screenshot of the home screen and of **Settings → Apps → IRA CARE → Permissions**, `T06_permissions.png`.
**Known limitations.** Battery optimisation exemption is recorded by the diagnostics report (test 20).
**Requirements.** D1.j.
**Troubleshooting.** A denied permission can be allowed later under **Settings → Apps → IRA CARE → Permissions**. If a
permission screen loops, restart the app and record it.

## Test 7. Real heart-rate readings (and, separately, off-wrist detection)

**Steps (heart rate).** Wear the watch snugly for 10 minutes. Dashboard: **Praveen → Health and wellbeing**. Start the
diagnostics first (test 20 step 1) so the sampling rate is recorded; run the report once with your arm still for 6 s.
**Expected.** The heart-rate card shows **fresh** with a value from your wrist (the seeded older values do not count).
The report shows `accelerometer_at_50hz.mean_hz` of 49.5 or more with `gaps_over_40ms` 0, and `heart_rate_sensor: true`.
**Pass / fail.** Pass on a fresh wrist value and the report criteria. Fail if the card stays stale or marked **sample**.
**Evidence.** Dashboard screenshot (no need to record the value), the diagnostics file.
**Known limitations.** A wellness reading, not a medical measurement; its accuracy is **not** assessed here. In a
**pilot** build the server's heart-rate range rule is locked (D-149): the readings still arrive but nothing is judged
against a range. SpO2 is a separate on-demand test (test 19 note).
**Requirements.** D1.j (stand-in), F3.e stays blocked (it needs the IRA watch with an ECG reference).
**Troubleshooting.** No value: confirm body sensors are **All the time**, the watch is snug, and the watch has
network. Allow up to 5 minutes.

### Test 8. Off-wrist detection

**Steps.** With the watch paired and sending, take it off and lay it on a table for 3 minutes. Put it back on.
**Expected.** The dashboard's **Watch:** line changes to not worn within a few minutes and back to worn after you put
it on. It is **never guessed**: if the watch has told nothing recently the dashboard says so instead.
**Pass / fail.** Pass if both changes appear. Fail if it still says worn while the watch lies on the table for 10 minutes.
**Evidence.** Two dashboard screenshots with times, `T08_offwrist_on.png`, `T08_offwrist_off.png`.
**Known limitations.** The off-wrist **alert** has its own delay (**Off wrist alert (min)** in the person's settings, and
a different one at night); this test checks the state line, not the alert. Off-wrist detection quality on a
wrist is a device property and is not measured by one watch.
**Requirements.** `W12` (unit-proven), D1.j.
**Troubleshooting.** A long delay can be the 60-second reading upload interval plus the tunnel; wait 5 minutes before
recording a fail.

## Test 9. Microphone and speech recognition

**Steps.** Wait for a check-in (every 15 to 20 minutes outside quiet hours 22:00 to 07:00), or on the dashboard
**Praveen → Overview → Check in now**. When the watch asks, answer aloud: "Yes, I'm fine." Then start a second
check-in, begin answering and press **Back** (or cover the screen) mid-answer.
**Expected.** The first answer appears under **Timeline**. The interrupted answer is **never** recorded as an
answer you did not give.
**Pass / fail.** Pass on both. Fail if a half-answer is stored or the app stops asking.
**Evidence.** Timeline screenshot; pass/fail for the interruption.
**Known limitations.** Recognition quality depends on the watch's recogniser or the server's speech-to-text
(D-146); accuracy for older speakers is **not** measured by this test. Quiet or accented speech is a known weakness
(`docs/ai/` speech notes).
**Requirements.** C-17.a, C-17.b, D1.a.
**Troubleshooting.** No question spoken: check the speaker (test 10) and the microphone permission. Say the answer
after the listening tone, 30 cm from your mouth.

## Test 10. Speaker and IRA's own voice

**Steps.** At the next check-in (or **Check in now**), listen at arm's length. In **Talk to IRA** ask anything short.
**Expected.** The question is **spoken** clearly. If the voice files loaded on the server, IRA's own British voice is used;
otherwise the watch's built-in voice.
**Pass / fail.** Pass when you can understand the spoken question at arm's length. Record loudness and clarity 1 to 5 and
the seconds from asking to the first sound.
**Evidence.** Pass/fail and the two scores. Do not record audio.
**Known limitations.** The server starts the voice from a **330 MB cache** and a cold start can add seconds. This is a
subjective test and not an intelligibility study with older listeners (F8.e stays blocked).
**Requirements.** C-5.b, D1.a.
**Troubleshooting.** Silent watch: check **Settings → Sound** volume and that the watch is not in theatre mode.

## Test 11. Proactive check-ins

**Steps.** Leave the watch worn for 40 minutes outside quiet hours with the server up. Count the check-ins.
Do **not** use **Check in now** for this test.
**Expected.** A check-in arrives every **15 to 20 minutes** (the default window). None between 22:00 and 07:00.
**Pass / fail.** Pass when at least two arrive in 40 minutes, each inside the window, and answering one stops the
repeat. Fail if none arrives or they arrive in a burst.
**Evidence.** Dashboard **Timeline** screenshot with times.
**Known limitations.** The frequency is **open**: it is the carer's setting per person, and the right default is a
question for the care organisation (`docs/progress/AUDIT_RECONCILIATION_2026-12-11.md`). Alarm fatigue is not assessed
by one tester.
**Requirements.** D1.j, C-17.b.
**Troubleshooting.** No check-in: the person's quiet hours (**Praveen → Care → settings**) may be set across your test
time; check the clock and time zone on the watch and the server.

## Test 12. Routine and medication reminders

**Steps.** Dashboard: **Praveen → Care** → **Routines** → add a **medication** routine for 3 minutes from now (a
fictional medicine such as "Morning tablet"). Also **Remind them to** `drink water` due in 2 minutes.
**Expected.** The watch asks on time with **Done**, **Later**, **Not today**. **Later** snoozes without recording a dose;
**Done** confirms in a second step; **Not today** records a skip.
**Pass / fail.** Pass when each button does what it says and the dashboard shows the matching state. Fail if a dose is
recorded without the second confirmation.
**Evidence.** Screenshots of the reminder and of the dashboard's record.
**Known limitations.** Medication reminders are reminders, **not** dosing advice, and the system never says whether a
dose was right. A missed reminder is shown, not judged.
**Requirements.** C-1.a, W9 (emulator-proven), D1.j.
**Troubleshooting.** Reminders honour the person's time zone; confirm it on the person's profile.

## Test 13. Help and SOS

**Steps.** Press **Help** on the watch.
**Expected.** The watch says "Help request received."; the dashboard **Alerts** shows "Asked for help" within about a
minute, with **Where:** a position (outdoors or by a window). No real text or call is sent.
**Pass / fail.** Pass on all three. Record the seconds from press to dashboard.
**Evidence.** Watch and dashboard screenshots; the seconds.
**Known limitations.** The owner's 8 December report that Help opened an SOS alert is **recorded as reported**
(W5). A press while the server is down is test 16. The real-provider path is the separate notification trial
(`docs/ops/NOTIFICATION_TRIAL.md`), not this test.
**Requirements.** D1.j, D1.f.
**Troubleshooting.** No alert after 2 minutes: check the watch's network, then test 15.

## Test 14. Acknowledgement, arrival and closure

**Steps.** On the Help alert in the dashboard: **I'm on my way**; then **I've arrived**; then **Record the outcome**
and close it with an outcome and a note. Watch the wrist throughout.
**Expected.** The watch shows "<name> is on the way." within a minute, then the arrival, then closes. A second carer's
acknowledgement does not open a second alert.
**Pass / fail.** Pass when the watch follows each step. Fail if "on the way" never arrives.
**Evidence.** Watch screenshots of each state, the closed alert.
**Known limitations.** The tunnel can hold back the live stream and delay "on the way": that is recorded as a **fail
for this test** with the note (`docs/evidence/device/TUNNEL_CHOICE.md`), not as a pass. Acknowledgement here is a button
press, not proof that a person arrived.
**Requirements.** D1.j, D1.f, W6, W7.
**Troubleshooting.** Refresh the dashboard; check the watch is not asleep with the screen off for minutes.

## Test 15. Connectivity loss

**Steps.** Turn the watch's **Wi-Fi and Bluetooth** off (or Airplane mode) for 2 minutes. Look at the dashboard.
**Expected.** The dashboard's watch line shows **no recent data / stale** rather than the last good reading, and
never a message that the person is fine. A monitoring failure is shown as a failure.
**Pass / fail.** Pass when the dashboard goes stale within the configured sync window (**no sync alert (min)**; the
state line sooner). Fail if old readings continue to look current.
**Evidence.** Dashboard screenshot with the stale wording.
**Known limitations.** The sync alert's delay is the carer's setting.
**Requirements.** D1.j, D1.g.
**Troubleshooting.** Turn connectivity back on after the test. If it will not reconnect, re-pair (test 22).

## Test 16. Offline event recovery

**Steps.** With connectivity off (test 15), press **Help**, wait 1 minute, turn connectivity on.
**Expected.** The watch says "Waiting for connection. Help request saved." Then **exactly one** Help alert appears.
**Pass / fail.** Pass on one alert. Fail on none, or on two (a duplicate).
**Evidence.** The waiting-screen screenshot and the dashboard alert count.
**Known limitations.** The saved request is kept on the watch in encrypted storage; extended offline periods are
part of test 20's local endurance run, not this test.
**Requirements.** D1.j, W17.
**Troubleshooting.** Pressing Help three times offline sends **one** request per press; count what you pressed.

## Test 17. Restart and background-service recovery

**Steps.** Restart the watch and open nothing. Then, separately, force-stop the app (**Settings → Apps → IRA CARE →
Force stop**) and wait 5 minutes.
**Expected.** After the restart IRA CARE is running and still paired (its notification returns); **Help** works. After a
force-stop the watch does **not** silently watch over you: record exactly what you see.
**Pass / fail.** Restart: pass when it recovers by itself. Force-stop: record the observed behaviour (not pass/fail; Android does not
restart a force-stopped app by design).
**Evidence.** Minutes until the notification was back; the diagnostics `app_exits_since_start`.
**Known limitations.** A force-stop is a user action that disables the protection until the app is opened; the product
must say so, not hide it.
**Requirements.** D1.j.
**Troubleshooting.** If it does not come back after a restart, record the Android version and whether battery
optimisation was on.

## Test 18. TalkBack and accessibility

**Steps.** **Settings → Accessibility → TalkBack** on. Swipe through the home screen, double-tap **I'm OK**. TalkBack off afterwards.
**Expected.** Every button is read with its label ("Help. Tells your family and carers you need them now.", "I'm OK.
…", "Unpair this watch. …"); double-tap works.
**Pass / fail.** Pass per button. Fail if a control is unlabelled or unreachable.
**Evidence.** Pass/fail per button.
**Known limitations.** One person's check on one watch. Large text, colour and dexterity needs are **not** covered by
this test; real older adults are not involved.
**Requirements.** C-23.e (watch part).
**Troubleshooting.** TalkBack's own gesture tutorial can change what you press; turn it off after the test.

## Test 19. Synthetic fall detection (no falling)

**Steps.** In Bugjaeger's Shell: `am broadcast -n care.ira.watch.debug/care.ira.watch.debug.SyntheticFallReceiver -a care.ira.watch.debug.SYNTHETIC_FALL --ef peak_g 3.2 --ei still_seconds 20`.
First say "I'm OK" when asked. Run it again, say nothing. Then the replay: `am broadcast -n care.ira.watch.debug/care.ira.watch.debug.DetectorReplayReceiver -a care.ira.watch.debug.REPLAY`.
**Expected.** The watch vibrates, asks aloud, counts down 30 s. "I'm OK" stops it. Silence opens **one** fall alert on the dashboard.
The replay report names the model `ira-fall-v3-licensed`, with `inference_ms_max` under 100.
**Pass / fail.** As the D7, D8 and D18 rows of `GALAXY_WATCH4_TEST_GUIDE.md`.
**Evidence.** Countdown screenshot, the alert, the replay JSON.
**Known limitations.** **A synthetic fall tests the countdown and the plumbing, not the detector's accuracy on real
falls.** The model's figures come from public datasets (`docs/ai/fall/UMAFALL_EVAL.md`) and no clinical accuracy is
claimed. Never fall to test it.
**Requirements.** C-5.b, W10, F4.g stays blocked (IRA watch).
**Troubleshooting.** "Broadcast not delivered": the package must be the **debug** one named above. Blood oxygen
(D19) needs the separate SDK build and is `not run` without it (`docs/security/SAMSUNG_SDK_STATUS.md`).

## Test 20. Battery consumption

**Steps.** Start diagnostics: `am broadcast -n care.ira.watch.debug/care.ira.watch.debug.DiagnosticsReceiver -a care.ira.watch.debug.DIAGNOSTICS --es cmd start`. Wear the watch for a normal day **unplugged**. At the end:
`... --es cmd report`, wait 10 s, then read the report (Bugjaeger's file pull, or logcat `-d -s IraDiagnostics`).
**Expected.** `battery_drain.per_hour` recorded; `background_kills_since_start` 0.
**Pass / fail.** Per `docs/ops/ENDURANCE_TESTS.md`: this is **endurance test A**. Judge it with
`python3 scripts/device/endurance_check.py A --start start.json --end end.json` (run by the project from the files
you send; you do not need a computer).
**Evidence.** The start and end report files, start and end percentages.
**Known limitations.** One watch, one day, one wearer. **A battery result from here says nothing about connected
24-hour operation** (test C). It is a stand-in measurement (F7.k stays blocked).
**Requirements.** D1.j, F7.k (stand-in only).
**Troubleshooting.** If the day includes charging, the run is invalid for A: the report counts only unplugged stretches.

## Test 21. Family-app notifications

**Steps.** Install `ira-family-test.apk` on the **second phone** (or the same phone). Sign in with the test server
address as `sravani@example.com`. Press **Help** on the watch (test 13).
**Expected.** The family app shows the alert in its list within about 30 s of opening it, with who is coming once acknowledged.
**Pass / fail.** Pass when the alert and its updates appear in-app. **Push notifications are not tested:** the test
server's push provider is `log`, so no push arrives.
**Evidence.** Family-app screenshot of the alert and its acknowledged state.
**Known limitations.** No push, SMS or call leaves the test server. A real push or text is the notification trial. The
family app is debug-signed.
**Requirements.** D2.i (Android phone part), C-12.c.
**Troubleshooting.** Sign-in failure: the same password secret; the address must be this run's.

## Test 22. Unpairing and re-pairing

**Steps.** Watch home: **Unpair watch…** → read the warning (**Keep paired** is the safe choice) → **Unpair**. Check the
dashboard. Then pair again (test 5). Also revoke from the dashboard once.
**Expected.** The watch returns to pairing; the dashboard shows no paired watch and a "watch unpaired" notice for the family; unpair is refused during a fall check.
**Pass / fail.** Pass on all. Fail if the dashboard still treats the watch as live.
**Evidence.** Screenshots of the warning, the dashboard, and the second pairing.
**Known limitations.** A revoked device's token must stop working at once; the server proves this in its database tests, and
this test is the wrist-side check.
**Requirements.** C-21.d, W13, W14.
**Troubleshooting.** Unpair during an open alert is refused by design; resolve the alert first.

---

## After the tests

1. Turn **ADB debugging**, **Wireless debugging** and developer options **off** on the watch.
2. The test server shuts itself down; every address is dead afterwards.
3. Send back the results lines and files. The project files them, updates `docs/progress/requirements.json` **only
   for rows where every mapped item passed**, and records everything else as it happened.

Not covered here, by design: independent LTE operation (needs an LTE watch), real falls, real messages, vulnerable
people, clinical accuracy, and anything on the IRA custom watch.
