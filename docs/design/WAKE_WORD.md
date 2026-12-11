# "Hey IRA": a spoken way to start Talk (design, Task E)

Status, 9 December 2026: **designed, not built.** No "Hey IRA" model with a licence that allows a commercial
service exists yet (section 2). Until one does, the watch has no switch for it: a switch that does nothing is
the kind of dead control the owner asked to be removed (Task B). **Talk stays a button**, and the button is
always there whether or not "Hey IRA" is ever switched on.

## 1. What it must do

- The wearer says "Hey IRA" and the watch starts Talk, exactly as if **Talk to IRA** had been pressed.
- It works on the watch alone, with no network. Nothing leaves the watch until the wake word is heard.
- It is **off by default**. Only the wearer, or their representative, switches it on, on the watch or on the
  dashboard. A carer cannot switch it on for them.
- While it listens, a microphone mark is shown on the watch face. Switching it off stops the microphone at once.
- If it costs more than **10 % of the battery over 2 hours** on the Galaxy Watch 4, it stays off and the pull
  request says so (owner's rule, 8 December 2026).
- Budget £0: no paid SDK.

## 2. The engine and the licence problem

| Engine | Code licence | Ready-made models | Fits a watch | Verdict |
|---|---|---|---|---|
| openWakeWord | Apache 2.0 | **CC BY-NC-SA 4.0** ("due to the inclusion of datasets with unknown or restrictive licensing as part of the training data", project README) | ONNX or TFLite; the README gives "a single core of a Raspberry Pi 3 can run 15-20 openWakeWord models simultaneously in real-time" | Code usable. Its ready-made models are not, under D-109 (non-commercial weights never run in the commercial service). A "Hey IRA" model must be trained by us. |
| microWakeWord | listed in the repository; not yet read | downloaded from a separate repository; licence not yet read | built for TensorFlow Lite for Microcontrollers; smaller still | Possible second choice. Licences to be read before any use. |
| Vosk (small English model, keyword-limited) | Apache 2.0 (repository label) | not confirmed: the models page could not be reached from the build machine | a full recogniser running all the time; likely the heaviest on battery | Fallback only. |
| Picovoice Porcupine | proprietary | proprietary | yes | Excluded: a paid SDK for commercial use (pricing page not reachable to confirm the free tier's terms). |

Checked on 9 December 2026 from the projects' own pages; anything marked "not read" or "not confirmed" was not
reachable and is not assumed.

**Choice: openWakeWord's code with a "Hey IRA" model trained for IRA CARE**, using only training data whose
licences allow commercial use:

- **Positive examples** ("Hey IRA" said many ways): generated with IRA's own Kokoro voices (Apache 2.0, D-109),
  at several speeds and pitches, mixed with room noise. No voice with a non-commercial licence.
- **Negative examples** (speech, noise and music that are not the wake word): only sets whose licences allow
  commercial use, each recorded in `docs/datasets/LICENCES.md` before it is used. None are committed (CONTRIBUTING.md).
- Training on free compute only (the Kaggle budget rules of the earlier work apply), with the training notebook
  and the resulting model's licence written down in `docs/ai/`.

Until that model exists and its licence record is complete, nothing below is built.

## 3. How it fits with the rest of the watch

| Situation | What happens |
|---|---|
| Fall countdown, or a help request open | The wake word is not listened for. The countdown's own listening and the Help button come first. |
| A check-in or reminder is on the screen | Not listened for: the answer buttons and the question's own listening are already there. |
| Quiet hours | Not listened for. The person can still press Talk. |
| Talk already running | Not listened for (one microphone user at a time, the C-17.a rule). |
| Off the wrist, or battery below 20 % | Not listened for. |
| The microphone permission is withdrawn | It switches itself off and the watch says why, as Talk does (D-138). |

## 4. Privacy and consent

- The wake-word detector only looks at the last two seconds of sound, on the watch, and keeps nothing. No
  audio is written to storage or sent anywhere. After "Hey IRA", Talk runs exactly as now: only the words
  recognised are sent, never audio.
- Switching it on is recorded like the other consents (who, when, on which device), and the person can
  withdraw it at any time.
- The dashboard shows whether it is on, for the wearer's own circle only.

## 5. How the battery cost will be measured

1. Emulator: CPU time of the detector over 2 hours of replayed room sound, for the order of magnitude only (an
   emulator's battery figure is not a real one).
2. The owner's Galaxy Watch 4, worn as usual for 2 hours with it on, then 2 hours with it off, on similar days:
   battery before and after each (`docs/launch/OWNER_TODO.md`, item 6). The difference decides: more than 10
   percentage points and it stays off.

## 6. What is built when the model exists

1. The detector on the watch, behind the setting, with the microphone mark.
2. The setting on the server (person or representative only, recorded as a consent), on the dashboard and on the
   watch.
3. Tests: off by default; a carer cannot switch it on; not listening in each situation of section 3; nothing
   written to storage; the emulator journey checks the microphone mark and that "Hey IRA" from a replayed clip
   starts Talk.

Decision: D-140.
