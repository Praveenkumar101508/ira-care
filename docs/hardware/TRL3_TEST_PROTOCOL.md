# Hardware TRL 3 test protocol (both routes)

Written 1 December 2026. **Not yet run.** TRL 3 for IRA CARE's hardware is reached **only when
this protocol has actually been run and every pass criterion in section 5 met**, with the evidence
of section 6 filed. Until then the hardware TRL is 2 (concept and application formulated:
`docs/hardware/BLUEPRINT.md`, `COMPONENTS.md`, `SENSOR_EVALUATION_PLAN.md`).

TRL 3 in the EU Horizon 2020 definition is "experimental proof of concept". Here that means: on
real hardware we control (route A, a factory sample watch with our software; or route B, our own
bench electronics), motion is captured at the rate the fall model needs, the shipped fall
detection runs on that hardware, and a simulated fall and a button press reach the care backend
end to end, with false alarms counted on ordinary activity.

It is **not** a test on people at risk, not a clinical test, and not a measure of real-world
accuracy. The pilot (`docs/pilot/PILOT_PROTOCOL.md`) is where that begins.

## 1. Safety rules (read before anything else)

- **Never a person for a fall.** Every fall in section 4 is a test dummy or a weighted bag
  dropped onto a crash mat, or the device itself dropped onto the mat. Nobody throws themselves
  down, however young and fit.
- The daily-activity trials (section 4.3) are ordinary movements by the tester, who must be an
  adult able to do them comfortably: no jumping from height, no running on hard floors.
- Lithium cells: charge with the charger listed, never unattended overnight on a bench, never
  dropped. For route B the cell is taken **off** the assembly for every drop.
- The test server is the "watch device test server" (fictional people only; texts, calls and SOS
  messages are logged, never sent). No real person's details anywhere in the test.

## 2. Equipment

| Route A | Route B |
| --- | --- |
| a sample watch that passed `REFERENCE_WATCH_PROBE.md` section 5, with the IRA CARE watch app (`aosp` flavour debug build) installed and paired to the test server. **The app needs Android 11 or later today**; an Android 8.1 watch needs the app lowered to API 27 first (`REFERENCE_WATCH_PROBE.md` section 6) | the bench assembly of `BENCH_PROTOTYPE.md`, flashed, paired to the test server, logging over USB to a laptop |
| for both: a crash mat (≥ 10 cm), a test dummy or a 5–10 kg bag (sand or rice in a sports bag) with a strap or wristband point to fix the device, a phone camera, a stopwatch, a notebook or the results sheet (section 6) | |

## 3. Bench set-up checks (before any trial)

| Step | What | Pass |
| --- | --- | --- |
| 1 | Power on; device paired to the test server | route A: the watch shows its home screen with **Help**; route B: `event,paired,yes` and `event,imu,ok` |
| 2 | **Sampling rate:** device still on a table for 10 min | mean rate 50 ± 0.5 Hz (route A: read from the probe's 50 Hz result on this unit; route B: every `rate,` line 49.5 Hz or more), **no gap over 40 ms** (`gaps over 40 ms` = 0 in every minute) |
| 3 | **Saturation:** the device alone dropped onto the mat from 1 m, three times | route B: the `imu,` rows around the drop show no axis stuck at ±16 g for more than one row; route A: the app does not crash |
| 4 | **Alert path:** press the Help button (route A: **Help**; route B: hold the SOS button 2 s) | the dashboard shows **one** "Asked for help" alert within 60 s; route B's log shows `event,send,/api/v1/care/devices/me/help,…,status=201`. This is also the BENCH-CHECK of the modem's headers and HTTPS (`BENCH_PROTOTYPE.md` section 4) |
| 5 | **Model on the device** (route B): the log's `event,model,` line | shows `2cab7c9b…` (the reviewed v3 model) |
| 6 | **Offline then online:** signal off (route A: airplane mode; route B: unplug the antenna), press Help, wait 60 s, signal back | **one** Help alert arrives, not two |

Steps 2 to 6 must pass before section 4 starts. Record each.

## 4. Trials

The device is fixed to the dummy's or bag's "wrist" point (route A: the watch strapped on;
route B: the breadboard in its box, taped firmly, cell removed and powered by a USB lead long
enough not to pull). Each trial is filmed with the device's time visible on the laptop or
dashboard where possible.

### 4.1 Simulated falls (dummy or bag onto the mat), 30 trials

| Kind | Trials | How |
| --- | --- | --- |
| Forward | 10 | the dummy upright at the mat's edge, tipped forward onto the mat |
| Backward | 10 | tipped backward |
| Sideways | 10 | tipped to the side the device is on (5) and away from it (5) |

After each fall the dummy is left still for 30 s. Then:
- if a fall check started (route A: the watch's countdown; route B: one beep and an
  `event,fall` line), half the trials are answered **I'm OK** (route A: the button; route B: a
  short press) and half are left to run out, so both paths are exercised;
- record on the dashboard: an alert for that fall (yes or no), its time, and how it ended.

### 4.2 Device drops (false-alarm check), 10 trials

The device alone (not on the dummy) dropped onto the mat from table height (0.75 m). Route A: the
watch not worn, so its off-wrist state applies; route B: there is no wrist sensor, so a drop is
expected to look like a fall to the device. **Record what happens; this row is informative, not
pass or fail**, because it tests a situation route B cannot tell apart yet.

### 4.3 Daily activity (worn by the tester), 60 minutes in total

| Activity | Minutes |
| --- | --- |
| Sitting, typing, eating, drinking | 15 |
| Walking indoors, including turns and doorways | 15 |
| Stairs up and down, normally, holding the rail | 5 |
| Sitting down onto and standing up from a chair, 20 times, including two "plonks" into a soft chair | 10 |
| Household: washing up (route A: if the watch is water-resistant; route B: dry tasks only), making a bed, picking things up from the floor | 15 |

Count every alert raised during the hour: each is a false alarm.

## 5. Pass criteria

All of these, from one complete run:

| # | Criterion | Pass |
| --- | --- | --- |
| 1 | Bench set-up (section 3), steps 1, 2, 4, 5 (route B), 6 | every step passed |
| 2 | Sensor data captured at the required rate | section 3 step 2 passed, **and** during the trials the device's own rate records (route B `rate,` lines; route A the probe on the same unit) show no minute below 49.5 Hz |
| 3 | Falls detected | at least **24 of the 30** simulated falls (80 %) raise a fall check on the device |
| 4 | Alert received end to end | every fall left to run out (about 15) reaches the dashboard as a fall alert, and every **I'm OK** answer closes its fall check without escalation |
| 5 | False alarms in daily activity | recorded as a count per hour; **3 or fewer** in the 60 minutes for the TRL 3 pass (the interim WEDA-FALL evaluation, pull request 175, measured 1.3 an hour for its combined model on the older participants; this is a loose bench bound, not a product claim) |
| 6 | Nothing lost | no alert sent twice for one press or fall, none dropped (dashboard count matches the notebook) |

Criterion 3's 80 % is a bench proof-of-concept bound on simulated falls of a dummy; it is **not**
an accuracy claim for falls of older people, which no bench test can make.

If a criterion fails, the run is recorded as failed with the reason; fixes are made and the whole
protocol is run again. Partial passes are not added together across runs.

## 6. Evidence to record

Filed under `docs/evidence/hardware/trl3_<route>_<date>/`:

- `results.json` from the template below, filled in by hand or pasted back;
- the route B USB log (`bench_run_<date>.log`) or, for route A, the dashboard's alert list
  exported or photographed, and the probe report for the unit;
- photos of the set-up (device mounting, mat, dummy) and one short video of a fall trial and of
  an "I'm OK" answer;
- the tester's name and the date (no other personal data).

```json
{
  "protocol": "docs/hardware/TRL3_TEST_PROTOCOL.md",
  "route": "A or B",
  "device": "model or 'bench prototype rev 1'",
  "date": "YYYY-MM-DD",
  "tester": "name",
  "setup": {"paired": null, "rate_hz_mean": null, "rate_gaps_over_40ms": null, "saturation_ok": null,
            "help_alert_received": null, "model_sha256": null, "offline_help_delivered_once": null},
  "falls": [{"n": 1, "kind": "forward", "check_started": null, "answer": "ok or none",
             "dashboard_alert": null, "escalated": null, "notes": ""}],
  "device_drops": [{"n": 1, "check_started": null, "dashboard_alert": null, "notes": ""}],
  "daily_activity": {"minutes": 60, "false_alarms": null, "notes": ""},
  "summary": {"falls_detected": null, "falls_total": 30, "end_to_end_ok": null,
              "false_alarms_per_hour": null, "passed": null}
}
```

Once a passing run is filed, the TRL assessment (`docs/trl/TRL_ASSESSMENT.md`) moves the
hardware row to TRL 3 citing that folder, and not before.
