# Route B: a bench prototype of our own watch (hardware TRL 3 route)

Written 1 December 2026. **Nothing on this page has been bought, wired or run.** The firmware
compiles in CI and its logic is tested on the build machine without hardware (section 5); the
bench itself is **WAITING FOR OWNER**: buying the parts (section 2), wiring them (section 3) and
running the TRL 3 protocol (`docs/hardware/TRL3_TEST_PROTOCOL.md`). TRL 3 is not claimed until
that protocol has been run and passed.

The alternative route, sample watches from a factory with a probe app, is
`docs/hardware/REFERENCE_WATCH_PROBE.md`. Which route to take is the owner's decision.

## 1. What the bench prototype is for

It proves, on our own electronics rather than someone else's watch, the chain the product
depends on:

1. motion is captured at the rate the fall model needs (50 Hz, no gap over 40 ms);
2. the **shipped** fall model and detection logic run on a microcontroller and decide the same
   way they do on the watch;
3. a suspected fall, the SOS button and "I'm OK" reach the **existing** care backend over a UK
   mobile network, through the same API and with the same retry rule as the watch.

It is a bench assembly on a breadboard, worn on the wrist with a strap only for the daily-activity
trials. It is not the watch's form factor, battery life or radio design; those are the
engineering prototype's job (`docs/hardware/EVT_DVT_PVT_ROADMAP.md`).

## 2. Parts list

Prices are **not** given: no supplier page could be read from the build environment, and no
figure is invented. The owner fills in the last column when ordering. Part names are the
makers' own; the product numbers in brackets are the distributors' listings as known at
writing, **to be checked against the live listing before ordering** (variants and numbers change).

| # | Part | What it is for | Qty | UK suppliers (check stock and the exact variant) | Price checked by owner |
| --- | --- | --- | --- | --- | --- |
| 1 | **Espressif ESP32-S3-DevKitC-1** (the N8R8 variant: 8 MB flash, 8 MB PSRAM) | the microcontroller: reads the IMU, runs the fall model, drives the modem, button and buzzer; USB for power, flashing and the 50 Hz log | 1 (+1 spare) | Mouser UK; Farnell UK; The Pi Hut | |
| 2 | **ST LSM6DSOX** 6-axis IMU on a breakout with 3.3 V I2C, e.g. Adafruit LSM6DSOX 6 DoF (Adafruit 4438); alternative SparkFun Qwiic LSM6DSO | accelerometer (±16 g) and gyroscope (±2000 °/s) at 104 Hz; the firmware keeps one row per 20 ms for the 50 Hz model | 1 (+1 spare) | The Pi Hut; Pimoroni; Cool Components | |
| 3 | **SIMCom A7670E** LTE Cat-1 module on a carrier board with a UART header and antenna, e.g. Waveshare A7670E Cat-1 board or HAT | sends the alerts over the mobile network; LTE Cat-1 bands listed by SIMCom for the A7670E include B1, B3, B7, B8 and B20, which cover the UK networks (confirm on SIMCom's current datasheet) | 1 | The Pi Hut (Waveshare range); Mouser UK (SIMCom modules); RS Components | |
| 4 | **A UK data SIM** (nano), any network with LTE, a small monthly data allowance | the modem's connection; the test sends a few kilobytes a day | 1 | a UK mobile network's IoT or pay-as-you-go data SIM (owner's choice) | |
| 5 | **PPG sensor: Maxim MAX30101 with the MAX32664 hub**, e.g. SparkFun Pulse Oximeter and Heart Rate Sensor (SEN-15219) | heart rate *at the bench only*, to learn the signal path; the part can also read SpO2, which IRA CARE does not use: **heart rate only in IRA CARE** (D-144); **not in the firmware yet** and not part of the TRL 3 pass | 1 | Cool Components; The Pi Hut; Mouser UK | |
| 6 | **Lithium-polymer cell, 3.7 V, about 1,200 mAh, with protection circuit** (e.g. Adafruit 258) and a **USB charger board** (e.g. Adafruit Micro-Lipo) | untethered wear for the daily-activity trials | 1 each | The Pi Hut; Pimoroni | |
| 7 | **5 V boost or a USB power bank with at least 2 A output** | the A7670E draws short current peaks of up to about 2 A while transmitting; the cell alone through the dev board's regulator is not enough (confirm the peak on SIMCom's datasheet) | 1 | any UK electronics retailer | |
| 8 | **SOS button**: a large momentary push button, 12 to 16 mm, normally open | the Help button (long press, 2 s) and "I'm OK" (short press during a fall check) | 1 | The Pi Hut; Pimoroni; RS Components | |
| 9 | **Piezo buzzer**, 3.3 V, passive or active, low current | tells the wearer a fall was detected (1 beep), help sent (2), "I'm OK" sent (3) | 1 | The Pi Hut; Pimoroni; Farnell UK | |
| 10 | **I2S MEMS microphone breakout** (e.g. Knowles SPH0645LM4H on Adafruit 3421) | voice capture at the bench; **not in the firmware yet** | 1 | The Pi Hut; Pimoroni | |
| 11 | **I2S class-D amplifier with a small speaker** (e.g. Maxim MAX98357A on Adafruit 3006, 4 Ω 2–3 W speaker) | spoken prompts at the bench; **not in the firmware yet** | 1 each | The Pi Hut; Pimoroni | |
| 12 | Solderless breadboard, jumper wires, USB-C cable, a wrist strap or elastic band and a small case or box | assembly and wear | 1 set | any | |
| 13 | **Crash mat** (gymnastics mat, at least 10 cm) and a **test dummy or weighted bag** | the simulated falls of the TRL 3 protocol; **never a person** | 1 each | sports retailers | |

The parts in rows 5, 10 and 11 are on the list because the prompt names them for the bench; the
firmware does not use them yet, and TRL 3 for this route is about motion, the fall model and the
alert. They are worth buying with the rest only if the owner wants the next bench step ready.

## 3. Wiring

```mermaid
flowchart LR
    subgraph Power
      PB[USB power bank, 5 V 2 A] -->|USB-C| DEV
      PB -->|5 V| MOD
    end
    DEV[ESP32-S3-DevKitC-1]
    IMU[LSM6DSOX breakout]
    MOD[A7670E carrier board + LTE antenna + SIM]
    BTN[SOS button]
    BZ[Piezo buzzer]
    PC[Laptop: USB serial log]
    DEV -- "3V3, GND" --- IMU
    DEV -- "GPIO8 = SDA, GPIO9 = SCL (I2C, 400 kHz)" --- IMU
    DEV -- "GPIO17 = TX to modem RX" --- MOD
    DEV -- "GPIO18 = RX from modem TX" --- MOD
    DEV -- "GND common" --- MOD
    DEV -- "GPIO4 (pull-up) to button, button to GND" --- BTN
    DEV -- "GPIO5 to buzzer +, buzzer - to GND" --- BZ
    DEV -- "USB" --- PC
```

| Dev board pin | To | Note |
| --- | --- | --- |
| 3V3 | IMU VIN (or 3V3) | the Adafruit breakout also accepts 5 V on VIN |
| GND | IMU GND, modem GND, button, buzzer − | one common ground, including the modem's |
| GPIO8 | IMU SDA | `CONFIG_IRA_PIN_I2C_SDA` |
| GPIO9 | IMU SCL | `CONFIG_IRA_PIN_I2C_SCL`; the IMU's address pin left open (0x6A) |
| GPIO17 | modem RXD | `CONFIG_IRA_PIN_MODEM_TX`; **check the carrier board's logic level**: if its UART is 1.8 V, a level shifter is needed |
| GPIO18 | modem TXD | `CONFIG_IRA_PIN_MODEM_RX`; same level check |
| GPIO4 | SOS button, other leg to GND | `CONFIG_IRA_PIN_BUTTON`; internal pull-up |
| GPIO5 | buzzer + | `CONFIG_IRA_PIN_BUZZER` |
| — | modem 5 V from the power bank | never from the dev board's 3V3 pin |

The pins are settings (`idf.py menuconfig`, "IRA CARE bench prototype") if a board revision
needs others.

## 4. The firmware

`hardware/bench-prototype/firmware/`:

| Path | What it does |
| --- | --- |
| `core/ira_fall_model.c` | the watch's fall model v3 in plain C (float32): the network of `scripts/training/fall_model_v2.py` `make_model`, weights generated from the shipped `.tflite` |
| `core/fall_model_weights.h` | generated by `hardware/bench-prototype/tools/export_fall_model.py`, which refuses any model but the reviewed v3 (same SHA-256 rule as the watch's `FallModelSpec.mayRun`) |
| `core/ira_fall_detector.c` | `FallDetector.kt`, `SampleWindow` and `RecoveringFallDetector.kt` ported line for line: impact 2.5 g and 20 s still (the rules, the backstop); candidate 1.6 g, model at two seconds after the peak, threshold 0.9 (D-115). **No threshold or timing changed** |
| `core/ira_alert.c` | the watch's requests: `POST /api/v1/care/devices/me/fall` (peak, still seconds, incident, detection), `/fall/ok`, `/help`; header `X-Device-Token`; one `X-Idempotency-Key` per event for every attempt; waits of 5, 10, 20 s … up to 5 minutes after a failed attempt (the watch's `Outbox.kt`) |
| `core/ira_modem_a76xx.c` | HTTPS POST through the A7670E's own HTTP stack by AT commands (HTTPINIT, HTTPPARA, HTTPDATA, HTTPACTION, HTTPREAD, HTTPTERM); https only, so the device token never travels in clear; pairing with a dashboard code at first start |
| `core/ira_imu_lsm6dsox.c` | the IMU at 104 Hz, ±16 g, ±2000 °/s, and the rate meter (rate, longest gap, gaps over 40 ms) |
| `core/ira_device.c` | the behaviour: every sample into detection and the 50 Hz stream; a suspected fall opens an incident and is sent; short press during the incident is "I'm OK"; long press (2 s) is Help |
| `esp32/main/main.c` | board glue for the ESP32-S3: I2C, UART, GPIO, flash storage of the device token; sending runs in its own task so sampling never waits for the network |

**The countdown is the server's, as on the watch.** The fall call opens an asking alert and the
server escalates at its own deadline; the bench device never decides an escalation. With no
screen, its "Are you OK?" is the buzzer, and "I'm OK" is a short press.

**What the board prints on USB serial** (for the TRL 3 logs; no personal data, never the token):
`imu,<ms>,<ax>,<ay>,<az>,<gx>,<gy>,<gz>` per 50 Hz row, `rate,<Hz>,<longest gap ms>,<gaps over
40 ms>` every minute, and `event,…` lines for the model, pairing, falls (with the model's
probability), button presses and every send with its HTTP status.

**Two details are marked BENCH-CHECK in the code**, because SIMCom's manual describes them and
only the module can confirm them: custom headers through `HTTPPARA "USERDATA"`, and HTTPS through
the default SSL context for an https:// address. The first bench step (protocol section 3, step 4)
checks both before any fall trial.

### How to build and flash (Windows, no Mac)

1. Install **ESP-IDF 5.2** with Espressif's Windows installer (the "ESP-IDF Tools Installer";
   choose version 5.2.x). It installs its own Python, CMake and drivers.
2. Open the **ESP-IDF 5.2 CMD** shortcut it adds, then:
   `cd <your clone>\hardware\bench-prototype\firmware\esp32`, `idf.py set-target esp32s3`,
   `idf.py menuconfig` → "IRA CARE bench prototype": paste the test server's address and a fresh
   pairing code (sections 1 and 3 of `docs/evidence/device/GALAXY_WATCH4_TEST.md` show how to get both).
3. Plug the dev board's **USB** port (not the UART port) into the laptop, then
   `idf.py -p COM5 flash monitor` (the COM number is in Device Manager, "Ports").
4. The monitor shows the `event,…` lines; save the whole session to a file for the evidence
   (`idf.py -p COM5 monitor > bench_run_<date>.log`).

Never commit `sdkconfig` with a real address, pairing code or token in it.

## 5. What has been checked without hardware, and how

The CI workflow `.github/workflows/hardware-checks.yml` runs on every pull request that changes
the bench prototype or the watch's fall model:

| Check | What it shows | Result at writing (build machine) |
| --- | --- | --- |
| Fall model against TensorFlow Lite | the C network gives TensorFlow Lite's probability on 64 synthetic windows (generated bit for bit in Python and C; no dataset sample is stored) | largest gap **0.000328**; same decision at the 0.9 threshold in **64 of 64**; identical to a float64 re-implementation (gap 0.000000) |
| Detection scenarios | the watch's own Kotlin test scenarios (`FallDetectorTest`, `RecoveringFallDetectorTest`) re-run on the C port | 19 of 19 checks |
| Modem conversation | the exact AT commands, an error mid-way, a timeout, pairing with the response read back, registration states, against a scripted fake module | 39 of 39 checks |
| IMU driver and rate meter | register set-up, scaling at ±16 g and ±2000 °/s, 50 Hz rate and gap counting, against a fake register map | 11 of 11 checks |
| Device end to end | synthetic 104 Hz samples of a fall through the real model and detection, "I'm OK", Help with the network down then back, the 50 Hz stream rate | 11 of 11 checks |
| Model export is current | the C weights still come from the shipped `.tflite` | checked in CI |
| ESP32-S3 build | the firmware compiles for the target with ESP-IDF 5.2.2 | checked in CI |

All host tests run with AddressSanitizer and UndefinedBehaviorSanitizer.

### Accuracy lost in the port

- **Arithmetic:** none measurable against the network itself (float64 agrees exactly); against
  TensorFlow Lite at most 0.000328 in probability, because TensorFlow Lite runs the two int8
  convolutions as hybrid kernels that also quantise the activations, while the C port keeps them
  in float32 with the same dequantised weights. No decision changed on the 64 windows.
- **Not yet measured:** the same comparison on real recordings (the WEDA-FALL and UMAFall
  evaluation run through the C port, a remote run like the existing evaluations), and the
  model's time and memory on the ESP32-S3 itself. Expected from the network's size: about
  255,000 multiply-adds per window, 26 KB of weights in flash and 28 KB of scratch RAM; the
  inference time is to be read from the board (protocol section 3).
- **Sensor difference:** the watch's accelerometer and the LSM6DSOX are different parts with
  different noise and mounting. That is a real-world difference the port cannot remove; the TRL 3
  trials measure its effect.

## 6. What this route does not show

- Battery life, size, water resistance, radio performance in a watch case, or any watch-form
  ergonomics.
- Heart rate, voice in or out (parts listed, firmware not written). SpO2 is not a requirement on any
  route: heart rate only in IRA CARE (D-144).
- Anything about older people: the TRL 3 falls are simulated onto a mat with a dummy.
