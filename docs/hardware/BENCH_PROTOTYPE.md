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
| 5 | **PPG sensor: Maxim MAX30101 with the MAX32664 hub**, e.g. SparkFun Pulse Oximeter and Heart Rate Sensor (SEN-15219) | heart rate *at the bench only*, to learn the signal path; the part can also read SpO2, which IRA CARE does not use: **heart rate only in IRA CARE** (D-144); firmware written (`core/ira_ppg_max32664.c`, host-tested, **not yet run on the part**); not part of the TRL 3 pass | 1 | Cool Components; The Pi Hut; Mouser UK | |
| 6 | **Lithium-polymer cell, 3.7 V, about 1,200 mAh, with protection circuit** (e.g. Adafruit 258) and a **USB charger board** (e.g. Adafruit Micro-Lipo) | untethered wear for the daily-activity trials | 1 each | The Pi Hut; Pimoroni | |
| 7 | **5 V boost or a USB power bank with at least 2 A output** | the A7670E draws short current peaks of up to about 2 A while transmitting; the cell alone through the dev board's regulator is not enough (confirm the peak on SIMCom's datasheet) | 1 | any UK electronics retailer | |
| 8 | **SOS button**: a large momentary push button, 12 to 16 mm, normally open | the Help button (long press, 2 s) and "I'm OK" (short press during a fall check) | 1 | The Pi Hut; Pimoroni; RS Components | |
| 9 | **Piezo buzzer**, 3.3 V, passive or active, low current | tells the wearer a fall was detected (1 beep), help sent (2), "I'm OK" sent (3) | 1 | The Pi Hut; Pimoroni; Farnell UK | |
| 10 | **I2S MEMS microphone breakout** (e.g. Knowles SPH0645LM4H on Adafruit 3421) | voice capture at the bench, sent to the server's speech recognition (`/devices/me/listen`, D-146); firmware written (`core/ira_audio.c`, host-tested, **not yet run on the part**) | 1 | The Pi Hut; Pimoroni | |
| 11 | **I2S class-D amplifier with a small speaker** (e.g. Maxim MAX98357A on Adafruit 3006, 4 Ω 2–3 W speaker) | IRA's voice at the bench (`/devices/me/speech`) and the beep fallback; firmware written (`core/ira_audio.c`, host-tested, **not yet run on the part**) | 1 each | The Pi Hut; Pimoroni | |
| 12 | Solderless breadboard, jumper wires, USB-C cable, a wrist strap or elastic band and a small case or box | assembly and wear | 1 set | any | |
| 13 | **Crash mat** (gymnastics mat, at least 10 cm) and a **test dummy or weighted bag** | the simulated falls of the TRL 3 protocol; **never a person** | 1 each | sports retailers | |

The parts in rows 5, 10 and 11 now have firmware (11 December 2026: audio capture and playback,
heart rate from the hub, and the speech endpoint), proved by compiling and by host tests only.
TRL 3 for this route is still about motion, the fall model and the alert; the audio and heart-rate
steps are the bench steps after it (`TRL3_TEST_PROTOCOL.md` section 7).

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
    MIC[SPH0645 I2S microphone]
    AMP[MAX98357A I2S amplifier + speaker]
    HUB[MAX30101 + MAX32664 hub]
    TALK[Talk button]
    DEV -- "GPIO15 BCLK, GPIO16 LRCL, GPIO7 DOUT (I2S0)" --- MIC
    DEV -- "GPIO12 BCLK, GPIO13 LRC, GPIO14 DIN (I2S1)" --- AMP
    DEV -- "SDA/SCL shared with the IMU; GPIO10 RSTN, GPIO11 MFIO" --- HUB
    DEV -- "GPIO6 (pull-up) to button, button to GND" --- TALK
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
| GPIO6 | Talk button, other leg to GND | `CONFIG_IRA_PIN_TALK`; hold to record (up to 15 s), release to send |
| GPIO15, GPIO16, GPIO7 | microphone BCLK, LRCL, DOUT | `CONFIG_IRA_PIN_MIC_*`; the breakout's SEL pin to GND (left channel); 3V3 and GND |
| GPIO12, GPIO13, GPIO14 | amplifier BCLK, LRC, DIN | `CONFIG_IRA_PIN_AMP_*`; the amplifier's VIN from 5 V, GAIN left open (9 dB), SD left open (on) |
| GPIO8, GPIO9 | hub SDA, SCL (shared bus, address 0x55) | the hub breakout's I2C at 3.3 V |
| GPIO10, GPIO11 | hub RSTN, MFIO | `CONFIG_IRA_PIN_HUB_*`; the firmware drives them to put the hub in application mode at boot |

The pins for rows 10, 11 and 5 are **BENCH-CHECK**: chosen as free GPIOs on the DevKitC-1, to be
confirmed against the board's own pin table before wiring (some are strapping or PSRAM pins on
other variants).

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
| `core/ira_audio.c` | audio for a watch with no recogniser of its own (D-146): I2S 32-bit frames to 16 kHz mono 16-bit PCM with the **15-second limit held by the buffer itself** (a recording can never be over the server's cap), the WAV header for `POST /devices/me/listen`, the WAV parser for IRA's voice from `/devices/me/speech` (16-bit PCM at the file's own rate, 24 kHz today), and the beep pattern that replaces IRA's line when the network (4 beeps) or the server (5) fails or nothing was heard (6) |
| `core/ira_ppg_max32664.c` | the MAX32664 hub: application-mode check, algorithm output only, AGC, MAX30101 on, heart-rate algorithm; the 6-byte report parsed for **heart rate, confidence and contact only, bytes 3 and 4 (SpO2) never read**; a reading is sent only with contact, confidence ≥ 50 and 30–220 bpm; the body is the watch's `POST /devices/me/report` reading (`kind: heart_rate`), stamped with the modem's clock |
| `core/ira_sha256.c` | SHA-256 (FIPS 180-4 vectors in the tests) for the update image's digest, shared by the firmware and the host tests |
| `core/ira_ota.c` | signed updates as the watch does them (`care/ota.py`): the request body, the manifest envelope read and checked over the exact signed bytes through a **verifier callback**, then this device's id, expiry, **never a lower rollback index**, the partition size and https; the download checked against size and SHA-256 as the bytes arrive. **No verifier is wired on the board** (Ed25519 is not in ESP-IDF's mbedTLS), so the check answers "no verifier" and nothing is ever applied: the path fails closed. Wiring one is the open decision in `MCU_ROUTE.md` section 6 |
| `core/ira_modem_a76xx.c` (added) | a binary POST of any content type up to 1,000,000 bytes (the WAV upload; `HTTPDATA` with a 120 s window for a large body), a binary response read in chunks (`HTTPREAD=<offset>,<len>`) for IRA's voice and the update image, and `AT+CCLK?` for a time stamp. **BENCH-CHECK:** the module's HTTPDATA size limit, its response buffer, and the UART rate (a 480 KB recording takes about 42 s at 115200 baud; `AT+IPR=921600` about 5 s) |
| `esp32/main/main.c` | board glue for the ESP32-S3: I2C, UART, GPIO, flash storage of the device token; sending runs in its own task so sampling never waits for the network; one modem lock shared by the sender, audio, heart rate and updates |
| `esp32/main/audio_board.c` | I2S0 capture from the SPH0645 while the Talk button is held, the upload with `context=talk`, the NDJSON answer read line by line and each sentence spoken through `/devices/me/speech` on I2S1; beeps when anything fails. A fall or help pattern starts the buzzer **and** the beeps at once, before anything is sent: the help and fall lines never wait for the network |
| `esp32/main/hr_board.c` | the hub's reset/MFIO sequence, one read a second, one usable reading sent every `CONFIG_IRA_HR_UPLOAD_S` (60 s, the watch's default) |
| `esp32/main/ota_board.c` | the hourly update check; with no verifier it logs the result and stops; the download into the other application slot, `esp_ota_end` (the image's Secure Boot V2 signature), `esp_ota_set_boot_partition` (anti-rollback) and the self-confirmation after a reboot compile, so wiring a verifier is the only change left |
| `esp32/sdkconfig.release`, `esp32/partitions.txt` | the release profile (section "Two build profiles" below) and the two-slot partition table both profiles share |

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

### Two build profiles

| Profile | How | What it is for |
| --- | --- | --- |
| **development** (`sdkconfig.defaults`) | `idf.py set-target esp32s3 && idf.py build` | the bench: USB serial console on, nothing written into the chip's one-time fuses, `idf.py flash` as above |
| **release** (`sdkconfig.defaults` + `sdkconfig.release`) | `idf.py -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.release" set-target esp32s3 && idf.py build` | a device that leaves the bench: Secure Boot V2 (RSA-3072, signed image), flash encryption in release mode, anti-rollback, encrypted NVS for the device token, **no console, no logs, JTAG off**, secure download mode only |

CI builds both (`hardware-checks.yml`, `esp32-build`, matrix `development` and `release`). For the
release build CI generates a **throwaway** signing key for that run (`espsecure.py
generate_signing_key`) and checks the image verifies against it, then deletes it; the real key is
the owner's, made and kept as `docs/security/SIGNING_KEYS.md` says, and `*.pem` is ignored by git.
**Never commit a real signing key.**

**The release profile is never flashed by CI, and must not be flashed to a board by anyone until the
owner decides to.** On the first boot of a board flashed with it, the bootloader burns the eFuses
for secure boot and flash encryption, which **cannot be undone**: that board accepts only images
signed with that key from then on, and the UART bootloader can neither read nor write its flash in
clear. That step is the owner's, on hardware, after the bench run (`TRL3_TEST_PROTOCOL.md` section 7).
The host test `tests/test_release_profile.c` reads both profile files and fails if the release
profile loses any of these settings or the development profile gains one.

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
| Model export is current | the C weights still come from the shipped `.tflite`, to the character; the reference probabilities are compared as numbers within 0.0001, because TensorFlow Lite's hybrid int8 kernels round differently from one runner CPU to the next (seen 11 December 2026: the check that passed on 1 December reported the vectors out of date with the same pinned version) | checked in CI |
| Audio framing and the 15-second cap | 14 s of I2S frames, the 15th second fills the buffer exactly and a 16th takes nothing (480,044 bytes, under the server's 1,000,000-byte cap); the WAV header the server's decoder reads; IRA's 24 kHz voice parsed and a LIST chunk skipped; a compressed file, 8-bit, float and a cut header refused; the beep pattern for no network, a server failure and nothing heard; the binary upload (`audio/wav`, `?context=talk`, the bytes sent once after the DOWNLOAD prompt), a body over the cap and plain http refused before anything is sent, the server's 503 and a dead modem each mapped to their beeps; IRA's voice fetched in chunks; the modem's clock | 77 of 77 checks |
| Heart rate from the hub | the 6-byte report parsed to 72.0 bpm, confidence 95, contact; the same reading whatever bytes 3 and 4 (SpO2) hold; the reading struct has no room for an SpO2 field; off-wrist, low-confidence, zero and 250 bpm readings not usable; the report body is the watch's shape with no SpO2 word in it; the hub's command sequence (device mode, output mode 2, FIFO 1, AGC, MAX30101 on, algorithm mode 1) on a scripted bus, a hub in bootloader mode and a refused command rejected, one sample read, no sample means no FIFO read | 38 of 38 checks |
| Signed updates | SHA-256 against the FIPS vectors including one million bytes fed in odd pieces; base64, ISO 8601 with fractions and offsets; the request body; a manifest signed with a test key accepted, with another key or one changed byte refused, no verifier fails closed, another device, expired, lower rollback index, too large and plain-http refused, same index accepted; the download accepted whole and refused for a changed byte, short or long; the chunked GET through the fake modem into the digest check; a 404 reads nothing | 56 of 56 checks |
| Release profile | read from `sdkconfig.release` and `sdkconfig.defaults`: secure boot, signed binaries, flash encryption release mode, secure download mode, anti-rollback, encrypted NVS, no console, no logs, no IMU stream, JTAG not allowed; the development profile keeps the console and burns nothing; neither holds an address or pairing code; the key's path is one `.gitignore` refuses | 31 of 31 checks |
| ESP32-S3 build | the firmware compiles for the target with ESP-IDF 5.2.2 in **both profiles**; the release image verifies against the run's throwaway key, has no console, and leaves no key in the tree | checked in CI |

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
- Heart rate, voice in or out on real parts: the firmware is written and host-tested, nothing has
  run on the sensor, the microphone or the amplifier. SpO2 is not a requirement on any route:
  heart rate only in IRA CARE (D-144), and the hub's SpO2 bytes are never parsed.
- Secure boot and flash encryption on a chip: configured and built, never flashed (the eFuses are
  the owner's irreversible step). Manifest signature checking on the device: not wired (section 4).
- Anything about older people: the TRL 3 falls are simulated onto a mat with a dummy.
