# IRA CARE watch: brief for a hardware design house

Prepared 11 December 2026 for the UK design house the founders met on 10 December 2026, with the
contract manufacturer it works with in mind for the build. **Not yet sent.** Nothing in it is a
commitment to any supplier; it asks for a quotation. Every figure is measured in our repository,
read from a named source, or marked "estimate".

## 1. The product in one paragraph

IRA CARE is a care, companion and alerting service for an adult who lives alone and the family and
carers who look after them. A watch on the wrist asks short questions a few times a day and listens
for the answer; notices a hard impact followed by stillness, no answer together with no movement, and
the person pressing Help; asks the person "are you OK?" first; and, with no answer, tells the people
in the care circle in order, with the home address and the watch's location. The software that does
this (server, carer dashboard, family app, and a watch app for Android watches) exists and is tested.
What we need from you is a watch of our own: a small, long-lasting, waterproof device with a mobile
connection, a Help button, a microphone and speaker, motion and heart-rate sensors, and a
microcontroller that runs our fall model and talks to our cloud. The voice, the conversation and the
alert rules run in our cloud, not on the watch.

## 2. The regulatory track

IRA CARE is on the **non-medical track** by the founders' decision of 10 December 2026
(D-144 in `docs/DECISIONS.md`): it is designed, described and sold as a care and safety product, not a
medical device. A regulatory adviser is being engaged to confirm that and to say what must change to
stay outside the medical-device definition. For the hardware this means: **the optical sensor is for
heart rate only, with no blood-oxygen (SpO2) measurement in any requirement**; nothing on the watch
diagnoses or advises; and the device is a consumer product under the UK Product Security and
Telecommunications Infrastructure (PSTI) regime and the radio equipment regulations
(`docs/hardware/BLUEPRINT.md` section 8). Pilot units carry the label "Trial, not for sale".

## 3. Requirements

| Area | Requirement | Note |
| --- | --- | --- |
| Compute | A microcontroller able to sample motion at 50 Hz, run our fall model (26 KB of weights, 28 KB of scratch RAM, about 255,000 multiply-adds per 4-second window: **estimate from the network's size**, unmeasured on hardware), capture and play audio, and drive the modem; with secure boot, flash encryption and fused-off debug ports in production | our bench runs the model on an ESP32-S3 (`docs/hardware/BENCH_PROTOTYPE.md`); we are open to your preferred part |
| Mobile radio | LTE Cat-1 bis or LTE Cat-M with an eSIM (GSMA remote provisioning); UK bands 1, 3, 7, 8 and 20 as a minimum; a module with existing UK network acceptance preferred | VoLTE voice calls are **not** required on this route: IRA speaks and listens through data |
| Location | GNSS, one fix with a Help request or a suspected fall | assisted GNSS through the modem welcome |
| Short range | Bluetooth Low Energy for set-up and a phone link, if it costs little; Wi-Fi not required | |
| Motion | Accelerometer and gyroscope, ±16 g, 50 Hz or more with a FIFO; the bench criteria in `docs/hardware/SENSOR_EVALUATION_PLAN.md` | the fall model needs 50 Hz with no gap over 40 ms |
| Heart rate | An optical heart-rate sensor with contact (off-body) detection; **heart rate only, no SpO2** | a trend for carers, never a diagnosis |
| Audio | A digital MEMS microphone and a speaker with amplifier: speech intelligible at arm's length in a quiet room, both ways | the recogniser is in our cloud |
| Help button | A large physical button that works with the screen off; press to vibration in under 200 ms; a second smaller button for "I'm OK" is welcome | the core of the product |
| Feedback | A vibration motor; and either no display, a ring of LEDs, or a small low-power panel: please quote the options (`docs/hardware/MCU_ROUTE.md` section 3.4) | |
| Battery | **At least 24 hours** of a scripted day on one charge (`docs/hardware/SENSOR_EVALUATION_PLAN.md` section 5), target 48; a certified cell (UN 38.3, IEC 62133-2); charging on a dock with no plug to line up | our power budget is an **estimate** only (`docs/hardware/MCU_ROUTE.md` section 5) |
| Water and dust | **IP67 or better**; target IP68 for washing and showering | |
| Wearability | A watch an older adult can wear day and night: a soft quick-release strap in two sizes, no sharp edges, a case the person can put on one-handed | |
| Marks | CE and UKCA under the radio equipment rules; battery, RoHS and WEEE; SAR on the wrist | `docs/hardware/BLUEPRINT.md` sections 8.1 to 8.5 |
| Cybersecurity | UK PSTI: no default passwords, a unique identity per device, signed updates with rollback protection, a stated support period; EU radio equipment cybersecurity (Delegated Regulation (EU) 2022/30, EN 18031) if sold in the EU | `docs/hardware/MCU_ROUTE.md` section 6 |
| Updates | Firmware updates over the air from our server, signed, with rollback protection | our server already signs update manifests |

## 4. Volumes

- **20 to 50 engineering prototypes** for the bench, the simulated-fall trials and the first
  supervised pilot.
- Then **500 to 1,000 units** built by a contract manufacturer for the pilots and the first
  customers.
- Volumes beyond that depend on the pilots; please quote unit cost at 1,000 and at 10,000 as an
  indication.

## 5. What IRA supplies

- The cloud API the watch talks to, running and tested: pairing, Help, fall, check-ins, heart-rate
  reports, firmware-update manifests (`supracloud-jarvis/ira/care/routes.py`). Audio upload for
  speech recognition is being added.
- The fall model in plain C, with its tests and the tool that exports it from the reviewed model
  (`hardware/bench-prototype/firmware/core/`).
- The bench firmware for the ESP32-S3: motion capture at 50 Hz, the fall detectors, the Help
  button, the alert queue and the modem driver (`hardware/bench-prototype/firmware/esp32/`).
- The sensor contract the software expects (`docs/hardware/SENSOR_HAL.md`), the bench criteria
  (`docs/hardware/SENSOR_EVALUATION_PLAN.md`) and the test protocol for the bench
  (`docs/hardware/TRL3_TEST_PROTOCOL.md`).
- Design intent for the look of the watch: a 3D model and dimensioned drawings
  (`docs/hardware/ira_watch.glb`, `docs/hardware/dimensions.svg`), drawn for a larger display than
  this route needs; to be revisited with you.
- A regulatory adviser's answers on the non-medical track, when we have them.

## 6. What we ask of you

A **phased quotation**, each phase with its deliverables, time and cost, and a go or no-go at the end
of each:

1. **Feasibility study.** Can the requirements in section 3 be met in a wrist-worn case at the
   battery target, with which microcontroller and which modem, and what would it cost at the
   volumes in section 4? What from your existing designs carries over? What is the risk list?
2. **Specification.** The agreed requirements, the block diagram, the part list, the mechanical
   concept, the test plan and the certification plan.
3. **Electronics and embedded software.** Schematic, layout, antenna, the firmware (building on
   ours or replacing it, with the fall model and the API contract kept), secure boot and updates.
4. **Prototypes.** The 20 to 50 engineering units, with the measurements the roadmap asks for
   (`docs/hardware/EVT_DVT_PVT_ROADMAP.md`): a scripted day of battery, radio on a wrist phantom,
   simulated falls on a mat.
5. **Compliance support** through CE/UKCA, battery, SAR, IP and PSTI, and the hand-over to the
   contract manufacturer for the 500 to 1,000 units.

Please also say whether you design the case and strap yourselves or partner for the industrial
design, and whether you would hold the design files or we would.

Your rough figure of £100,000 to £150,000 for a custom watch, given in conversation on
10 December 2026, is recorded in our planning as an **estimate, not a quotation**; the phased quote
replaces it.

## 7. Open questions

1. Microcontroller: is the ESP32-S3 class enough for audio capture, the fall model and a modem at
   the battery target, or would you move to another family? What does secure boot and flash
   encryption cost in your experience?
2. Modem: Cat-1 bis or Cat-M for a UK care device; which module has network acceptance today;
   eSIM provisioning at the factory or at first use?
3. Display: none, LEDs or a small panel: what do you recommend for older wearers, and what does each
   cost in power and money?
4. Audio over the modem: codec and upload method you would choose.
5. Battery: can 24 hours be met with the modem idle on the network all day, and what cell size does
   that need?
6. Waterproofing a speaker and a microphone to IP67 or IP68: your approach.
7. Charging: contacts and a magnetic dock, or wireless; which is more robust for an older adult?
8. The 20 to 50 prototypes: which of them are wearable enough for a supervised pilot, and when?
9. Certification: which tests you pre-run in house and which go to an accredited laboratory, and
   the time each takes.
10. Support period: what is a realistic minimum security-update period you would design for, given
    the modem's network lifetime?
