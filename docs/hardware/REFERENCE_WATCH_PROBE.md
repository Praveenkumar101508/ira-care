# Route A: checking a factory sample watch with the IRA sensor probe

Written 1 December 2026. For sample units of ready-made Android watches, such as the 4P-Touch D41
or the Galaxtecc A80 (Android 8.1 on an ASR8601C board, from the suppliers' own descriptions;
**not yet checked on a unit**). The probe app is built in CI; **no sample watch has been probed**.
Everything below marked **WAITING FOR OWNER** needs a unit in hand.

The alternative route, our own bench electronics, is `docs/hardware/BENCH_PROTOTYPE.md`. Which
route to take is the owner's decision.

## 1. What the probe is

`hardware/reference-probe/`: a small app, **IRA sensor probe** (package `care.ira.probe`), that
installs on any Android watch from Android 8.1 (API 27) up, with no Google services and no
libraries. It has no network permission: nothing leaves the watch unless you copy the report off.
It never records audio (the microphone test keeps only a level), never reads a location, serial
number, IMEI or account.

It measures what a factory watch must do to run IRA CARE, and writes one JSON report:

| Test | What it does | Time |
| --- | --- | --- |
| Sensors | lists every sensor the watch exposes to apps (type, maker, maximum rate, range, resolution); then the accelerometer and gyroscope at 50 Hz for 60 s and as fast as they go for 60 s, measuring the real rate, the longest gap and gaps over 40 ms | 2 min |
| Heart rate and SpO2 | whether a heart-rate sensor is exposed to apps (with the body-sensors permission), 30 s of readings worn; whether any SpO2 or oxygen sensor type is exposed (Android has no public SpO2 type; a maker that offers one names it) | 30 s |
| Microphone | opens the microphone at 16 kHz for 3 s and keeps only the level (RMS and peak); a microphone that gives only zeros is blocked or missing | 3 s |
| Speaker | plays a 1 kHz tone; you tap whether you heard it | 10 s |
| Auto-start after reboot | the probe asks to be started when the watch boots; after a restart it shows whether it was | 2 min |
| Background survival | a foreground service, as IRA CARE uses, writes a heartbeat every minute for 8 hours; the gaps show whether the watch's power management stopped it | 8 h |

## 2. Getting the probe (no Mac needed)

1. GitHub → **Actions** → the latest **hardware checks** run on the probe's pull request (or on
   `main` once merged) → **Artifacts** → **ira-sensor-probe-apk**. Download and unzip it: you get
   `app-debug.apk`. (Artifacts are kept 30 days; run the workflow again for a fresh one.)
2. It is a debug build signed with the build machine's debug key: fine for a test watch, never
   for a person's watch.

## 3. Installing it on a sample watch (WAITING FOR OWNER)

Factory Android watches differ; try these in order.

**A. From a Windows laptop over USB (most factory watches have a USB data cable or pogo-pin
cradle):**

1. Install Google's **SDK Platform Tools** for Windows (a zip; unzip it to `C:\platform-tools`).
2. On the watch: **Settings → About → Build number**, tap seven times (developer options on);
   **Settings → Developer options → USB debugging** on. Some factory watches hide this; the
   supplier can say how to enable it.
3. Connect the cable. In a Command Prompt: `cd C:\platform-tools`, `adb devices`. Accept the
   prompt on the watch. The watch should be listed as `device`.
4. `adb install -r C:\Users\<you>\Downloads\app-debug.apk`. It says `Success`.

**B. Over Wi-Fi (Android 8.1 has no wireless-debugging pairing; it needs USB once):** after A.3,
`adb tcpip 5555`, unplug, then `adb connect <watch IP>:5555` (the IP is in the watch's Wi-Fi
settings).

**C. From the watch itself:** copy `app-debug.apk` to the watch (USB file transfer, or a
download link), open it in the watch's file manager and allow "install unknown apps" for it.

If none works, ask the supplier for the way they side-load apps on that model; a watch that
cannot install an app this way cannot run IRA CARE either, and that is a result to record.

## 4. Running it (WAITING FOR OWNER)

Charge the watch fully first. Then, on the watch, open **IRA sensor probe** and:

1. **1. Permissions**: allow body sensors, microphone and notifications.
2. **2. Sensors (2 min)**: wear the watch and keep the arm still. The screen shows each sensor's
   rate as it finishes.
3. **3. Heart rate (30 s, worn)**: wear it snugly.
4. **4. Microphone (3 s)**: speak normally while it listens ("testing, one, two, three").
5. **5. Speaker tone**, then **I heard the tone** or **I did not hear it**.
6. Restart the watch (hold the power button, Restart). Wait two minutes, then open the probe:
   the first line says whether it was started after the boot.
7. **6. Start 8-hour background test**: turn the screen off, leave it **unplugged** for 8 hours
   (overnight works). Note the battery percentage at the start and the end by hand.
8. Open the probe and press **7. Write report**. The screen shows the file's path, for example
   `/sdcard/Android/data/care.ira.probe/files/ira_probe_report_20261205_081500.json`.
9. Copy it off: `adb pull /sdcard/Android/data/care.ira.probe/files/` from the laptop (or the
   watch's USB file transfer, folder `Android/data/care.ira.probe/files`). The same JSON is also
   in the watch's log under the tag `IraProbeReport` (`adb logcat -d -s IraProbeReport`).

Send the JSON file, the two battery percentages, the watch's model name and a photo of the watch
with the report on screen. The report is filed as
`docs/evidence/hardware/probe_<model>_<date>.json` with a short results note.

## 5. Pass criteria: is this watch acceptable for the pilot?

The probe computes these itself (`verdicts` in the report; the logic and its tests are in
`hardware/reference-probe/app/src/{main,test}`). **Acceptable for the pilot** means every
required row passed; a test not run is not a pass.

| # | Criterion | Pass | Required? | Why |
| --- | --- | --- | --- | --- |
| 1 | Accelerometer exposed to apps | present | yes | fall detection |
| 2 | Accelerometer at a 50 Hz request | mean ≥ 49.5 Hz **and** no gap over 40 ms in 58 s (after 2 s settling) | yes | the fall model reads 4 s at 50 Hz (`fall_model.json`); same criterion as `SENSOR_EVALUATION_PLAN.md` |
| 3 | Accelerometer range | ≥ 8 g (78.5 m/s²) | yes | a smaller range clips the impacts the detection looks for |
| 4 | Gyroscope | present, 50 Hz as row 2 | recorded, not required | the shipped model reads the accelerometer only |
| 5 | Microphone | opens and gives a non-zero signal for ≥ 2 s | yes | check-ins answered by voice, Talk to IRA |
| 6 | Speaker | the tone starts **and** the tester heard it | yes | spoken questions and the fall check |
| 7 | Auto-start after reboot | the probe started after the last boot | yes | monitoring must resume after a restart without anyone opening the app |
| 8 | Background survival | 8 h of heartbeats with no gap over 5 minutes, unplugged, screen off | yes | IRA CARE runs as a foreground service all day |
| 9 | Heart rate exposed to apps | readings above zero when worn | recorded, not required for the pilot | wellbeing trend only; never a fall or emergency signal |
| 10 | SpO2 exposed to apps | any type found | recorded only | not used by IRA CARE, and not a requirement on any hardware route: heart rate only (D-144) |
| 11 | Battery over the 8 h test | recorded by hand | recorded; the pilot protocol sets the daily-charge rule | a watch that cannot last a waking day fails the pilot's charging-compliance aim in practice |

A watch that passes is acceptable **for the pilot's technical needs**; it says nothing about
comfort, water resistance, durability, the supplier's software updates or UKCA marking, which
are separate checks before any participant wears it (`docs/pilot/PILOT_PROTOCOL.md`).

## 6. What then

**A gap to know first:** the IRA CARE watch app needs Android 11 (`minSdk = 30` in
`watch/app/build.gradle.kts`, chosen for Wear OS 3). A factory watch on Android 8.1 can run the
probe but **not the IRA CARE app as it is**. Before route A's TRL 3 run, either:

- the supplier offers the same hardware on Android 11 or later (ask when requesting samples), or
- the app's `aosp` flavour is lowered to API 27. That is software work not yet done or sized:
  every call above API 27 in the app (notification, foreground-service, sensor, audio and
  Keystore code among them) has to be found and given an older path, and the emulator journey
  run again on an API 27 image. It is a decision for the owner, after a sample passes the probe.

Then:

- A passing unit: install the IRA CARE watch app's `aosp` flavour build and run the TRL 3
  protocol (`docs/hardware/TRL3_TEST_PROTOCOL.md`, route A).
- A failing unit: the report shows which row; ask the supplier whether a firmware setting
  changes it (power management, sensor rate caps), and try once more.
