# What IRA CARE does, and what it does not (honest feature list, version 0.2.0)

Every line here can be said in the store listing, to a tester or to a family. Nothing in the listing may
go further than this page. IRA CARE is **not a medical device, not clinically validated**, and never
calls the emergency services by itself.

## Works, and has been shown working

"Shown" means the emulator journeys on GitHub's runners, unless the line says a real watch. A Galaxy
Watch 4 has run the earlier builds; the guided test for this version is still to be done on the wrist
(`docs/evidence/device/FEATURE_TEST_2026-12.md`).

| Feature | What it does | Evidence |
|---|---|---|
| Help | One press on the watch tells the person's family and carers that they need someone; the phone app shows who is coming, and the watch says so. A help request is never cancelled from the wrist. | watch and phone emulator journeys |
| Possible-fall check | When the watch's movement looks like a fall, it asks "Are you all right?" with a countdown; no answer sends Help. | emulator journey (simulated sensors). On UMAFall, a public set the model was not tuned on: 200 of 208 falls caught, and 52 of 538 everyday activities (and 37 of 42 claps) wrongly set it off (`docs/ai/fall/UMAFALL_EVAL.md`). It will miss some falls and raise false alarms. |
| I'm OK check-ins | IRA asks a short question at set times; the family sees the answer, or that there was none. | emulator journeys |
| Reminders | Medication and other reminders on the watch, marked done or skipped. | emulator journeys |
| Talk to IRA | The person speaks; IRA answers aloud. IRA is a helper, not a doctor; it gives no medical advice. | emulator journeys |
| Visits | The watch shows who is expected and when they arrive. | emulator journey |
| Pairing | The watch pairs by a code shown on it, typed on the phone or the dashboard. | emulator journeys |
| Family app | Alerts, "I'm on my way", the person's care page, the watch set-up steps. | phone emulator journeys (Android 14 and Android 15) |
| Wellness readings | Heart rate, steps and whether the watch is worn, shared with the care circle. | emulator journeys with simulated sensors; real-wear check on the guided test |

## New in this version, not yet seen on a real device

| Feature | Status |
|---|---|
| My health (phone, Health Connect) | Built and unit-tested; the phone emulator with Health Connect test data is still to run. |
| IRA's own voice (Kokoro, on the care server) | Built; how natural it sounds on the watch is the owner's judgement (OWNER_TODO item 9). |

## Not in this version

| Feature | Why |
|---|---|
| Blood oxygen on the Galaxy Watch | Needs Samsung's Health Sensor SDK and Samsung's partner approval; this release is built without it (D-142). Wherever blood oxygen appears it is a wellness reading, **not for medical use**, and drives no alert. |
| "Hey IRA" wake word | Waits for a wake-word model we may use commercially (D-140). |
| Calling the emergency services | By design: IRA tells the family; the family decides. The phone app's 999 button opens the dialler. |
| iPhone and Apple Watch | Android first. |

## Words never to use about it

"Medical", "diagnose", "detects heart problems", "clinically validated", "guaranteed", "never misses a
fall", "emergency service", "replaces a carer". Blood oxygen is always "a wellness reading, not for
medical use".
