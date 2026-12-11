# EVT, DVT and PVT roadmap for the IRA CARE watch (requirement H1–H4.f)

Written 25 November 2026. The hardware gates from the manufacturing route in `BLUEPRINT.md`
section 6, each with what is built, what is tested and the exit criteria to pass before the next.
All timings are estimates, not quotations; nothing has been built.

| Gate | When (estimate) | Units | What is built |
| --- | --- | --- | --- |
| Development board | Months 0–3 | 2–5 | The chip vendor's watch reference board, or an AOSP-capable board, with the sensors on a daughter board |
| EVT (engineering validation) | Months 3–8 | 20–50 | Our own logic and sensor boards in a machined case; a first dock |
| DVT (design validation) | Months 8–12 | 100–200 | The production design: moulded case, sealing, strap, dock; industrial design frozen |
| PVT (production validation) | Months 12–16 | 300–1,000 | Units from the ODM's production line and tooling; the pilot run for the wear trial |
| Mass production | From month 16 | Volume | — |

## Development board: exit criteria

- [ ] The IRA CARE OS configuration (`os/device/ira/`) builds on the vendor BSP and boots with the
      watch app as home (the Cuttlefish steps in `docs/os/BUILD.md` repeated on hardware).
- [ ] Every sensor in `SENSOR_HAL.md` section 1 reports through the HAL with true timestamps.
- [ ] The bench tests in `SENSOR_EVALUATION_PLAN.md` sections 1 and 2 pass on the board.
- [ ] The care journey (`docs/demo/CARE_JOURNEY_22.md`) runs end to end with the board as the
      watch (requirement J.f).

## EVT: exit criteria

- [ ] All of `SENSOR_EVALUATION_PLAN.md` passes in the case.
- [ ] Power: the scripted day measured. The battery life is at least 24 hours, or the gap is
      understood with a fix planned.
- [ ] Antenna: radiated LTE, GNSS, Wi-Fi and Bluetooth performance measured on a wrist phantom,
      within the targets the ODM agreed.
- [ ] Pre-compliance: radio emissions, SAR on the wrist, and electrostatic discharge, with no
      blocking failure.
- [ ] Fall detection on the device: simulated falls on mats under supervision, with the shipped
      model v3. Sensitivity and false alarms are recorded against the held-out figures in
      `docs/ai/fall/MODEL_CARD_V3.md`; a material drop stops the gate.
- [ ] Verified boot with test keys; the hardware keystore used by the app (C-19.b).
- [ ] Every "not verified" figure in `COMPONENTS.md` resolved from full datasheets.

## DVT: exit criteria

- [ ] Reliability:
  - drop tests;
  - button life (100,000 presses);
  - strap pull;
  - sweat and cosmetics;
  - temperature cycling;
  - IP68 immersion on the production case.
- [ ] Formal testing for UKCA and CE radio, SAR, battery (UN 38.3, IEC 62133-2), RoHS, and
      PSTI evidence. The certification bodies are engaged.
- [ ] VoLTE and eSIM certification with at least one UK network.
- [ ] Usability with older people: the button, the screen, the strap and the voice, in a small
      supervised session.
- [ ] Signed release builds with IRA's production keys; OTA update and rollback protection
      exercised on the device.

## PVT: exit criteria

- [ ] The production line's yield is at or above the ODM's agreed target over the pilot run.
- [ ] Per-unit calibration and test records complete for every unit.
- [ ] Certification complete; declarations of conformity issued.
- [ ] The supervised pilot (`docs/compliance/PILOT_PROTOCOL.md`) runs on PVT units, with the
      Clinical Safety Officer's sign-off before the first participant.
- [ ] Field returns and the incident process (`docs/compliance/INCIDENT_PROCESS.md`) rehearsed.

## The MCU route: gates next to the SoC ones

Added 11 December 2026 for the microcontroller route (`MCU_ROUTE.md`, `RIPCORD_BRIEF.md`, D-145).
The SoC gates above stand; a watch is built on one route or the other, and the founders choose. All
timings are estimates, not quotations; nothing has been built on this route either, and the bench
(`BENCH_PROTOTYPE.md`) has not been run.

| Gate | When (estimate) | Units | What is built |
| --- | --- | --- | --- |
| Feasibility study | Months 0–1 | 0 | The design house's study against `RIPCORD_BRIEF.md`: part choices, risk list, cost by phase |
| Specification | Months 1–2 | 0 | The agreed requirements, block diagram, part list, mechanical concept, test and certification plans |
| Development board | Months 2–5 | 2–5 | The chosen MCU and modem modules on a carrier with our sensors; our bench firmware ported |
| EVT (engineering validation) | Months 5–10 | 20–50 | Our own board in a printed, then machined, case with the audio parts and the button |
| DVT (design validation) | Months 10–14 | 100–200 | The production design: moulded case, sealing, strap, dock; industrial design frozen |
| PVT (production validation) | Months 14–18 | 500–1,000 | Units from the contract manufacturer's line and tooling; the pilot run |

### MCU feasibility study: exit criteria

- [ ] A written answer to every requirement in `RIPCORD_BRIEF.md` section 3: met, met with a change,
      or not met, with the reason.
- [ ] A microcontroller and a modem module named, with the measured or datasheet figures that
      support the 24-hour battery requirement, each figure marked read or estimated.
- [ ] A phased cost and time, replacing the conversation's rough figure (an estimate until then).
- [ ] The risk list, with audio over a Cat-1 or Cat-M modem and waterproofing the speaker on it.
- [ ] The founders' go or no-go, recorded in `docs/DECISIONS.md`.

### MCU specification: exit criteria

- [ ] The block diagram in `MCU_ROUTE.md` section 2 replaced by the design house's, with part
      numbers.
- [ ] The display option chosen (none, LEDs or a small panel), with the reason.
- [ ] The audio path chosen: codec, upload method, and the server route it uses (prompt 3's
      /devices/me/listen once it exists).
- [ ] The security plan: secure boot, flash encryption, signed updates with rollback protection,
      debug ports fused off, each mapped to PSTI and EN 18031 (`MCU_ROUTE.md` section 6).
- [ ] No SpO2 anywhere in the specification.

### MCU development board: exit criteria

- [ ] Motion sampled at 50 Hz with no gap over 40 ms for an hour, measured on the board
      (`TRL3_TEST_PROTOCOL.md` section 3).
- [ ] The shipped fall model v3 runs on the board and decides the same way as the host tests on the
      reference windows; its inference time and the board's current while running it measured.
- [ ] A Help request, a suspected fall and "I'm OK" reach the care server over a UK mobile network
      with the device token, and appear on the dashboard within 60 s.
- [ ] A check-in question played through the speaker and the answer captured by the microphone and
      sent to the server; the words returned by the server match a scripted answer.
- [ ] Secure boot and flash encryption enabled on a board with test keys; a signed firmware update
      applied and a lower version refused.
- [ ] A first measured current for a scripted day, compared with the estimate in `MCU_ROUTE.md`
      section 5.

### MCU EVT: exit criteria

- [ ] Power: the scripted day measured in the case. The battery life is at least 24 hours, or the
      gap is understood with a fix planned.
- [ ] Antenna: radiated LTE and GNSS performance measured on a wrist phantom.
- [ ] Pre-compliance: radio emissions, SAR on the wrist, and electrostatic discharge, with no
      blocking failure.
- [ ] Fall detection on the device: simulated falls on mats with a dummy, never a person, with the
      shipped model v3; sensitivity and false alarms recorded against `docs/ai/fall/MODEL_CARD_V3.md`.
- [ ] Speech both ways at arm's length in a quiet room, from inside the case.
- [ ] The Help button: press to vibration under 200 ms, with the screen or LEDs off.

### MCU DVT: exit criteria

- [ ] IP67 or better passed on production-intent units; IP68 if that is the target chosen.
- [ ] Formal CE/UKCA radio, EMC and safety testing, SAR, UN 38.3 and IEC 62133-2 for the cell, RoHS
      and WEEE evidence.
- [ ] Network acceptance of the modem module with at least one UK network, and eSIM provisioning
      exercised.
- [ ] PSTI evidence: the Statement of Compliance drafted, the disclosure policy and the support period
      published.
- [ ] Over-the-air update and rollback protection exercised on the device.
- [ ] The regulatory adviser's confirmation of the non-medical track for the device as built, or the
      changes they asked for made.

### MCU PVT: exit criteria

- [ ] Units from the contract manufacturer's line pass the end-of-line tests: calibration of the
      motion and optical sensors, radio, the button, audio, water seal sample.
- [ ] Per-unit traceability: serial, board revision, calibration values, test results, fused keys.
- [ ] The pilot run of 500 to 1,000 units labelled "Trial, not for sale" where they are pilot
      units, with the pilot protocol's preconditions met (`docs/compliance/PILOT_PROTOCOL.md`).
- [ ] Field returns and the incident process (`docs/compliance/INCIDENT_PROCESS.md`) rehearsed.

## What gates the gates

On the SoC route the first gate needs the chip vendor's BSP under NDA (`QUALCOMM_ENGAGEMENT.md`)
and a board; on the MCU route it needs the design house's feasibility study. Every gate needs money
and a contract, which are the owner's decisions. Requirements
H1–H4.h to H1–H4.j record these as blocked.
