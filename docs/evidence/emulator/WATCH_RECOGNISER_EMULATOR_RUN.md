# The watch's speech-recogniser lifecycle against a real recogniser on the emulator (C-17.a, round 13)

Job [142426537877](https://github.com/Praveenkumar101508/ira-care/actions/runs/46584373322/job/142426537877):
`wear-emulator-simulated`, pull request #164, head `21f7b7f`. Wear OS emulator (API 34); the watch app's debug build.
Script: `scripts/emulator/watch_smoke.py`, group `recogniser`.

**Test-only software on the emulator** (never shipped, pinned by sha256 in the workflow, removed at the end):
- Sayboard (GPL-3.0, versionCode 402014, x86_64), made the default recogniser;
- the Vosk small English model (Apache-2.0).

The watch logs each recogniser session under `IraListen`: create, start, ready, result (by length only, never the
words), error, cancel and destroy. The journey reads those lines and, from outside, whether the recognition service
is up (`dumpsys activity services`). Since Android 12 the system server binds to the service for the app, so the
service being up or gone is what can be seen.

| Path | What happened | Result |
| --- | --- | --- |
| Refused (no model registered yet) | 3 presses of Talk: each session started, got error 13 (language unavailable), and was destroyed. None overlapped, and the service was not left up | passed |
| Listening to the end (model registered, silent microphone) | The session became ready and the recognition service was up. It ended with a result (empty) and was destroyed; the service was gone afterwards | passed |
| Recogniser killed while listening | The watch got error 11 (server disconnected) and destroyed the session, with no crash. The next press listened again and ended normally | passed |

Every session that was created was destroyed, and each was created only after the previous one ended.

**Not shown here:**
- A recognised answer: the emulator's microphone carries no speech. That path is in the unit tests
  (`SpeechCoreTest`).
- A physical watch: C-17.b.
