# The microcontroller route for the IRA CARE watch

Written 11 December 2026, after the founders' conversation with a UK hardware design house on
10 December 2026. **Nothing on this page has been built.** It is the second of two hardware routes
for the custom watch and it decides nothing: the choice of route is the founders' (D-145 in
`docs/DECISIONS.md`). Every figure is marked: **measured** in this repository, **read** from a named
source, or **estimate**. The non-medical track applies (D-144): this watch is a care, companion and
alerting device, not a medical device, and **no hardware requirement on this page asks for blood
oxygen (SpO2)**: the optical sensor is for heart rate only.

## 1. Why a second route

The documents written so far (`BLUEPRINT.md`, `ODM_SPECIFICATION.md`, `QUALCOMM_ENGAGEMENT.md`,
`EVT_DVT_PVT_ROADMAP.md`, `docs/os/ARCHITECTURE.md`) assume a smartwatch-class system-on-chip
running our own Android (AOSP) image: the SoC route. The design house we spoke to works mainly with
microcontrollers, reuses parts of its existing designs, and has not built a device of this size on
an SoC. A microcontroller (MCU) watch is what it can quote for, and `hardware/bench-prototype/`
(Route B, the bench) already runs the fall model on one: fall model v3 in plain C on an ESP32-S3,
with an LSM6DSOX motion sensor and a SIMCom A7670E LTE Cat-1 modem (`BENCH_PROTOTYPE.md`).

On the MCU route the watch does little and the cloud does the rest: the sensors, the fall model,
the Help button, the offline queue and audio in and out run on the watch; speech recognition, the
conversation, IRA's voice and every alert rule run on our server, which already exists and is
tested. The watch app in this repository (Wear OS and AOSP flavours) does not run on an MCU; its
behaviour is re-implemented in firmware, as the bench has begun to do.

## 2. Block diagram

```mermaid
flowchart TB
    subgraph Watch["The watch (MCU route)"]
      MCU["Microcontroller<br/>(bench: ESP32-S3, dual-core, 8 MB flash, 8 MB PSRAM)"]
      MODEM["LTE Cat-1 bis or Cat-M modem<br/>with eSIM (bench: SIMCom A7670E, physical SIM)"]
      GNSS["GNSS receiver"]
      IMU["Motion sensor, 50 Hz or more<br/>(bench: ST LSM6DSOX at 104 Hz)"]
      PPG["Optical heart-rate sensor<br/>(heart rate only; no SpO2)"]
      MIC["Microphone (MEMS, digital)"]
      SPK["Speaker and class-D amplifier"]
      BTN["Help button (and I'm OK)"]
      VIB["Vibration motor"]
      DISP["Display: none, a few LEDs, or a small low-power panel (section 3.4)"]
      BAT["Battery, charger, fuel gauge; charging contacts or dock"]
      MCU --- MODEM
      MCU --- GNSS
      MCU --- IMU
      MCU --- PPG
      MCU --- MIC
      MCU --- SPK
      MCU --- BTN
      MCU --- VIB
      MCU --- DISP
      BAT --- MCU
    end
    subgraph Cloud["Our cloud (exists, tested)"]
      API["Care API: /devices/me/*"]
      STT["Speech to text"]
      CONV["The conversation and the safety floor"]
      TTS["IRA's voice (text to speech)"]
      RULES["Alert rules, escalation, the care circle"]
      API --- STT
      API --- CONV
      API --- TTS
      API --- RULES
    end
    MODEM <-->|"HTTPS, device token"| API
```

The SoC route's block diagram is `block_diagram.svg`; the two share the radios, the sensors, the
button, the motor and the battery, and differ in the compute, the display and where the software runs.

## 3. What runs where

### 3.1 On the watch

| Function | Today on the bench (`hardware/bench-prototype/firmware/`) | Needed for the watch |
| --- | --- | --- |
| Motion at 50 Hz, no gap over 40 ms | **Built**: the IMU driver and a rate meter (`core/ira_imu_lsm6dsox.c`) | the same, from a sensor in the case |
| Fall detection | **Built**: fall model v3 in C (`core/ira_fall_model.c`, 26 KB of weights, 28 KB of scratch RAM) and the impact-then-stillness rule as backstop (`core/ira_fall_detector.c`); host tests agree with the shipped model on 64 of 64 windows (**measured**, host only) | the same; the inference time and the current on the MCU are **unmeasured** |
| Help button, I'm OK | **Built**: long press 2 s for Help, short press for I'm OK during a fall check (`core/ira_device.c`) | the same, plus a vibration pattern as acknowledgement |
| Offline queue and retry | **Built in RAM only**: 8 slots, 5 s backoff doubling to 5 minutes (`core/ira_alert.c`); lost on reboot | a queue in flash that survives a reboot, with the same retry rule as the watch app |
| Pairing and the device token | **Built**: one-time code to /devices/pair, token in non-volatile storage (`esp32/main/main.c`) | the same, with the storage encrypted (section 6) |
| Audio capture | **Not written** (microphone listed, `BENCH_PROTOTYPE.md` row 10) | capture 16 kHz mono on a button press or a question, compress, upload (section 4) |
| Audio playback | **Not written** (amplifier listed, row 11) | play IRA's line from /devices/me/speech (a WAV today) through the amplifier |
| Heart rate | **Not written** (sensor listed, row 5) | heart-rate samples to /devices/me/report; **no SpO2** |
| Location | **Not written** | a GNSS fix with a Help request or a suspected fall, when the person has agreed |
| Check-ins | **Not written** | poll /devices/me/checkins/due, speak the question, capture the answer |
| Power management | **Not written** | deep sleep between samples and uploads (section 5) |
| Firmware updates | **Not written** | signed images from our server with rollback protection (section 6) |

### 3.2 In our cloud

Everything that reads words or decides anything: speech to text (POST /devices/me/listen, D-146: the
watch sends a short recording and gets the words back); the conversation and its safety floor
(`care/conversation.py`: keyword rules first, the model only adds caution); IRA's voice
(/devices/me/speech, Kokoro); the check-in cycle, the heart-rate range rule, escalation and the
care circle. None of this changes between routes: the watch app and the MCU firmware are two clients
of one server.

### 3.3 The API the watch uses

All device routes need the `X-Device-Token` header (`require_device` in
`supracloud-jarvis/ira/care/routes.py`); the urgent ones also take an `X-Idempotency-Key`.

| Route | Used by the bench today | Needed by the MCU watch |
| --- | --- | --- |
| `POST /devices/pair` (unauthenticated, rate-limited) | yes | yes |
| `POST /devices/me/help`, /help/location | help: yes; location: no | yes, both |
| `POST /devices/me/fall`, /fall/ok | yes | yes |
| `GET /devices/me` | no | yes: fall settings, heart-rate range, cadence, SOS state |
| `GET /devices/me/sos`, /sos/stream, `POST /sos/seen` | no | /sos by polling; the stream holds a connection open, which costs a modem's standby current and is for the SoC route |
| `GET /devices/me/checkins/due`, `POST .../answer`, /repeated, /missed | no | yes: the answer is **text**, so speech recognition must happen first (below) |
| `POST /devices/me/listen` | no | yes (D-146): one recording, 16 kHz mono 16-bit PCM WAV, at most 15 s and 1,000,000 bytes; the words come back, or go straight to Talk or to a check-in answer with `context` |
| `POST /devices/me/talk` | no | yes, after speech recognition: it takes text |
| `POST /devices/me/speech` | no | yes: IRA's line as audio |
| `POST /devices/me/report`, /activity | no | yes: heart rate, steps, battery, on-wrist |
| `POST /devices/me/os-update` | no | yes, for firmware updates: the signed manifest and rollback index are already there (`care/ota.py`) |
| `POST /devices/me/health` | no | **no**: wellness readings from a phone's Health Connect (D-142), not a watch route |
| `POST /devices/me/unpair` | no | yes |

**Audio upload: closed (D-146, 11 December 2026).** Every other route that reads what the person
said takes text; on the SoC and Wear OS routes the watch itself recognises speech. An MCU has no
recogniser, so the server now has `POST /devices/me/listen` (`care/listen.py`): the same device
token, a 15 s and 1,000,000-byte limit, the voice route's rate limit, the recogniser IRA already
measured (`docs/ai/speech/RESULTS.md`), audio held in memory only, and the words handed to the same
code as typed words. It is off until the operator sets `IRA_CARE_LISTEN=1`. What the firmware
still has to do: record 16 kHz mono 16-bit PCM, cap at 15 s, and send it whole (section 4).

### 3.4 The display question

Three options, for the founders and the design house; none is chosen here.

| Option | What the person sees | Cost of it |
| --- | --- | --- |
| No display | IRA speaks; the button vibrates; a single LED for charge and pairing | lowest power and cost; the time, "who is coming" and the fall countdown are spoken only, which the pilot must test with real wearers |
| A few LEDs or a segment display | the countdown as a ring of lights; charge; paired | low power; limited words |
| A small low-power panel (memory-in-pixel or e-paper, monochrome, 1 to 1.3 inch) | the time, one line of text, the countdown, large letters | microwatts to a few milliwatts static (**estimate**; no part read); a slower refresh than AMOLED; a cheaper and simpler driver than the SoC route's 466 × 466 AMOLED |

The SoC route's always-on AMOLED is the largest single estimate in its power budget; the MCU route
can drop or shrink it.

## 4. Audio on a Cat-1 modem

A check-in answer of 5 seconds at 16 kHz, 16-bit mono is 160 KB raw; the 15-second maximum the
server accepts is 480,044 bytes as a WAV (**arithmetic**). The bench firmware now sends exactly
that: `core/ira_audio.c` holds the recording to 15 seconds in the buffer itself and
`core/ira_modem_a76xx.c` posts a binary body of up to 1,000,000 bytes through the module's own HTTP
stack, with IRA's voice read back in chunks (11 December 2026, host-tested, **BENCH-CHECK** on the
module: its HTTPDATA limit, its response buffer, and the UART rate, since 480 KB takes about 42 s at
115200 baud and about 5 s at 921600). A compressed codec (Opus or ADPCM) would cut the airtime and
is still a design-house decision; the server accepts only PCM WAV today (D-146).

## 5. Power budget (estimate)

**Every line is an estimate.** The component figures marked *page* were read from the manufacturer
pages named in `COMPONENTS.md` on 24 November 2026; everything else is assumed. The bench has
measured no current. A 400 mAh cell at 3.8 V nominal holds about 1.5 Wh, as in `BLUEPRINT.md`
section 5.

| Consumer | Assumption (estimate) | Average current (estimate) |
| --- | --- | --- |
| MCU asleep, waking 50 times a second for the motion sample and the fall model | tens of microamps asleep; a few milliamps while awake for a few milliseconds a sample (*assumed*; no ESP32-S3 figure read) | 1.0 mA |
| LTE modem, idle on the network, a few uploads and one or two audio exchanges a day | 1.5 mA sleep, 12.5 mA idle bursts (*page*, EG915U class); transmit bursts for a few minutes a day | 3.5 mA |
| Optical heart-rate sensor, one sample a second | under 20 µA at 25 samples/s plus LED current (*page*, AS7058) | 0.5 mA |
| Motion sensor at 50 Hz | 0.7 mA at full rate (*page*, BMI270); the bench's LSM6DSOX is not on a read page | 0.7 mA |
| Microphone, wake on sound or on the button | 20 µA (*page*, T5838 class) | 0.05 mA |
| Speaker and amplifier, 5 minutes a day | 300 mA while speaking (*assumed*) | 1.0 mA |
| Vibration, 20 patterns a day | 58 mA for 1 s (*page*, VG0832013D) | 0.02 mA |
| GNSS, one fix a day | 10 mA for 30 s (*page*, MIA-M10Q) | 0.01 mA |
| Display | none: 0; a memory-in-pixel panel: well under 1 mA (*assumed*) | 0 to 0.5 mA |
| **Total** | | **about 6.8 to 7.3 mA** |

At about 7 mA from 1.5 Wh the estimate is about 55 hours, against about 34 hours for the SoC route's
estimate at 11.7 mA (`BLUEPRINT.md` section 5). The difference is the display and the SoC's own
standby; the modem is the same on both. Both numbers are estimates until a board is measured: the
first thing a development board must do is measure a scripted day (`SENSOR_EVALUATION_PLAN.md`
section 5), and the 24-hour requirement in `RIPCORD_BRIEF.md` is the pass mark.

## 6. Cybersecurity on the MCU route

Each line maps to the UK PSTI regime and the EU radio-equipment cybersecurity rules as
`BLUEPRINT.md` sections 8.7 and 8.1 describe them (read on gov.uk and EUR-Lex for that document).
A clause of a standard that was not read at its source is marked **[TO CONFIRM]**.

| Control | What it means on an MCU | PSTI (`BLUEPRINT.md` 8.7) | Radio equipment cybersecurity (`BLUEPRINT.md` 8.1) |
| --- | --- | --- | --- |
| Secure boot | the boot ROM runs only firmware signed with our key; the public key hash is burned into one-time fuses on the production line. The ESP32-S3 offers this (Espressif calls it Secure Boot V2) **[TO CONFIRM: the Espressif documentation was not read from the build environment]**. **Configured** in the bench's release profile (`firmware/esp32/sdkconfig.release`: `SECURE_BOOT_V2_ENABLED`, signed binaries, RSA-3072) and built in CI against a throwaway key; the development profile does not enable it; **no eFuse has been burnt**, that is the owner's step (`TRL3_TEST_PROTOCOL.md` section 7) | supports the update and integrity expectations of ETSI EN 303 645 (deemed compliance) **[TO CONFIRM: provision numbers]** | EN 18031-1 security of the network-connected device **[TO CONFIRM: clause]** |
| Flash encryption | the firmware and the stored device token are encrypted at rest with a per-device key in fuses. **Configured** in the release profile (`SECURE_FLASH_ENC_ENABLED`, release mode, secure download mode only, `NVS_ENCRYPTION` so the device token sits in encrypted NVS with its key in the `nvs_key` partition); the development profile stores the token in plain NVS, which is the bench's state | protects the per-device credential (no universal default password: the device token is unique per pairing already) | EN 18031-1 **[TO CONFIRM]** |
| Signed firmware updates over the air, with rollback protection | the watch fetches a manifest from /devices/me/os-update, which already signs manifests and refuses a lower rollback index on the server (`care/ota.py`, threat model T27). **On the MCU** (`core/ira_ota.c`, `esp32/main/ota_board.c`): the manifest is checked over its exact bytes through a verifier callback, then device id, expiry, never a lower rollback index, size and https; the image's SHA-256 is checked as it downloads into the other slot; the bootloader checks the image's own Secure Boot V2 signature and the anti-rollback eFuse (`BOOTLOADER_APP_ANTI_ROLLBACK`), and a new image must confirm itself or rolls back. **Open: the manifest verifier.** The server signs with Ed25519, which ESP-IDF's mbedTLS does not provide; the board wires no verifier and the check fails closed (nothing is ever applied). The two ways out are a component outside ESP-IDF (libsodium from Espressif's component registry: **a new dependency, the owner decides**) or a second, P-256 ECDSA signature on the server's manifest (a backend change, outside this prompt). Until one is chosen the MCU's updates are signed-image-only, with the manifest unverified and therefore unused | "publish the minimum security-update period" needs an update path that works; a Statement of Compliance names it | EN 18031-1 update mechanism **[TO CONFIRM]** |
| A unique identity per device | the device token is issued at pairing (/devices/pair, one-time code, 15-minute life, rate-limited; threat model T1) and revoked at unpair (T2); no shared key, no password, nothing printed on the box | Schedule 1: no universal default passwords | EN 18031-1 authentication **[TO CONFIRM]** |
| Debug ports locked in production | the MCU's JTAG and the USB serial console are disabled by fuse on the line. The release profile has **no console and no logs** (`ESP_CONSOLE_NONE`, `LOG_DEFAULT_LEVEL_NONE`, the IMU stream off) and leaves JTAG disabled by secure boot (`SECURE_BOOT_ALLOW_JTAG` off); the development profile keeps the USB serial console for the 50 Hz log, which a production unit must not expose. `tests/test_release_profile.c` reads both files and fails if that changes | best practice under EN 303 645 **[TO CONFIRM: provision]** | EN 18031-1 **[TO CONFIRM]** |
| Vulnerability disclosure | `SECURITY.md` at the repository root points at GitHub private vulnerability reporting with no stated timescales; PSTI wants a published way to report with acknowledgement and status timescales, so the policy must be rewritten before sale (owner's task, outside this route) | Schedule 1: report security issues, with timescales | ISO/IEC 29147 (deemed compliance) **[TO CONFIRM]** |
| A stated support period | `SECURITY.md` says only that `main` receives fixes; PSTI wants a minimum period with an end date, as prominent as the price. The founders set the number; a watch sold for care should outlast its contract, and the modem's network sunset bounds it (2G and 3G switch-offs do not affect LTE Cat-1 bis or Cat-M) | Schedule 1: the minimum update period and its end date | — |
| What the server already does | refuses to start with a published credential (T18); rate-limits the unauthenticated pairing routes; every device route needs the token | — | — |

The bench firmware **configures** the first three and the debug lock in its release profile (11
December 2026) and CI builds that profile; nothing has been flashed or burnt, and the manifest
verifier is the open item above. They remain development-board exit criteria on the roadmap: a
board flashed with the release profile, its eFuses burnt by the owner, and a verifier wired.

## 7. What the Wear OS and AOSP work still gives us

- **The pilot on existing Android watches.** The Wear OS flavour of the watch app runs today on a
  Galaxy Watch; the emulator journeys in CI exercise it end to end. The first pilot can run on bought
  watches with the app installed, while the custom hardware is designed, whichever route it takes.
  `REFERENCE_WATCH_PROBE.md` (Route A) is how a candidate watch is checked.
- **An SoC route later.** If volume or the product (a full display, on-watch speech recognition,
  Wi-Fi at home) justifies it, the AOSP flavour, the OS product layer in `os/` and the SoC
  documents are the start of that watch. Nothing in them is deleted.
- **One server for all three.** The Wear OS app, the AOSP app and the MCU firmware are clients of
  the same API, with the same safety rules on the server, so the pilot's evidence about alerts,
  escalation and the care circle carries across routes.

## 8. What this route does not settle

- The design house, the manufacturer and the price: `RIPCORD_BRIEF.md` asks for a phased quote;
  nothing is chosen and nothing has been sent.
- Whether a watch with no display is acceptable to the people who would wear it: a pilot question.
- The modem choice (Cat-1 bis against Cat-M, with eSIM) and the UK networks' certification of a
  module-based design: `BLUEPRINT.md` section 8.6.
- Every number above: none is measured on hardware.
