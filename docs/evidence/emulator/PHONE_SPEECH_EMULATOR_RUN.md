# Phone speech out and in on an Android phone emulator (C-13.a, C-13.b; round 13)

Job [142412002977](https://github.com/Praveenkumar101508/ira-care/actions/runs/46580048227/job/142412002977),
`phone-emulator.yml`, pull request #165, head `461d88c`. Android 14 (API 34) phone emulator; the family app's debug
build with its JavaScript bundled; the demo server with fictional data. Script: `scripts/emulator/phone_smoke.py`.

**Test-only software put on the emulator** (never shipped, pinned by sha256 in the workflow):
- eSpeak NG (GPL-3.0), versionCode 22: the speech engine.
- Sayboard (GPL-3.0), versionCode 402014, x86_64: an open speech recogniser.
- The Vosk small English model (Apache-2.0).

## C-13.a: the phone reads IRA's reply aloud: passed

The wearer typed to IRA, and the reply appeared on screen. During it, the speech engine's own process (uid 10193)
created three audio players with `content=CONTENT_TYPE_SPEECH`. Each was stopped after its sentence:
22,735, 25,483 and 31,902 frames delivered. These are the three sentences of the reply, spoken through the
phone's text-to-speech by `expo-speech`. The step reads `dumpsys audio` and the engine's own log lines.

## C-13.b: the phone listens for one utterance and keeps no recording: passed

The wearer pressed Speak:
- "Listening…" was shown.
- Sayboard started a real recognition session: partial results, then a final result.
- The emulator's microphone carries no speech, so the final transcript was empty.
- The app said "I didn't catch that. Please tap Speak and try again, or type." and stopped listening.
- Afterwards the recogniser held no binding from the app.
- The app's own storage had the same 36 files before and after, none of them audio (read with `run-as`).

**Not shown here:**
- A recognised utterance: the emulator's microphone has no speech in it.
- A real phone's microphone, speaker and platform engines. That is C-13.c, which needs a physical phone.

**Found on the way** (each fixed in the journey's set-up, not in the app):
- eSpeak's voice data has to be unpacked from its own screen, which Android 14 will not open from the background.
- A model placed for Sayboard counts only once its settings screen has registered it.
- Sayboard has to be made the default recogniser after its model is placed.
