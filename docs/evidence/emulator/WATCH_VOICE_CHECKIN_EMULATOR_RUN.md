# A watch check-in answered by voice on the Wear OS emulator (D1.a, round 13)

Job [143494872643](https://github.com/Praveenkumar101508/ira-care/actions/runs/46891029803/job/143494872643):
Wear OS emulator smoke journey, pull request #199, head `7bc5237`. Script: `scripts/emulator/watch_smoke.py`,
group `checkin`. The watch app's debug build against the test server with fictional data.

| Step | What happened | Result |
| --- | --- | --- |
| `checkin_answered_by_touch` | A family member asked IRA to check in now; the question reached the wrist; "I'm OK" was tapped; the server recorded `answered_via = button` | passed (7.6 s) |
| `checkin_answered_by_voice` | A second wellbeing check-in reached the wrist. The words "I'm fine thank you, I've just had my lunch" (42 characters) were handed to the watch through the debug build's spoken-answer receiver, which passes them to `CheckinController.answered(text, "voice")`, the call the recogniser's result goes to. The server recorded `answered_via = voice` and summarised it as "Said they were doing well." | passed (20.4 s) |

**How the words got in.** The emulator's microphone carries no speech, so the words were injected where the
recogniser's result goes (`HeardInjection`, fed only from `src/debug`; release builds carry nothing that feeds it,
`tests/readiness/test_watch_synthetic_fall.py`).

**Recognition itself** is verified separately against a real open recogniser on the emulator (C-17.a,
`WATCH_RECOGNISER_EMULATOR_RUN.md`).

**Not shown here:** a microphone hearing a person, on a physical watch (C-17.b, D1.j).
