# Captions of IRA's speech on the watch face, checked on the emulators (C-25.a, 1 December 2026)

Run [46642797222](https://github.com/Praveenkumar101508/ira-care/actions/runs/46642797222), on the head `296cf63`
of the captions-check pull request. Script: `scripts/emulator/watch_smoke.py`, step `speech_caption_shown` in the
core journey. The watch's JVM tests `CaptioningSpeakerTest` and `FaceTextTest` run in the `Watch app (Wear OS and
AOSP)` job of every pull request that changes the watch. On the captions pull request (#159, job 142366186198)
`testWearosDebugUnitTest` and `testAospDebugUnitTest` ran in full (not from the build cache) and the build succeeded, so
every watch JVM test passed, those two included.

**What the step checks.** After Help is pressed:
- IRA says "Sending your request for help. Stay where you are."
- Within 10 s, a single UI dump must hold the caption (`IRA said: …`) and the face's main line.
- The main line must be the nearest text node wholly above the caption, sharing its columns and not overlapping
  it. The caption sits under the main line and never replaces it (`FaceText.caption`, `MainActivity`).

| Job | Image | Caption bounds | Main line, directly above | Result |
| --- | --- | --- | --- | --- |
| [142626054864](https://github.com/Praveenkumar101508/ira-care/actions/runs/46642797222/job/142626054864) | `wear-emulator-simulated` (Wear OS, simulated sensors) | `[20,58][434,128]` | "Help request received." `[63,20][391,58]` | passed |
| [142626055691](https://github.com/Praveenkumar101508/ira-care/actions/runs/46642797222/job/142626055691) | `wear-emulator` (Wear OS) | `[20,58][434,128]` | "Help request received." `[63,20][391,58]` | passed |
| [142626055506](https://github.com/Praveenkumar101508/ira-care/actions/runs/46642797222/job/142626055506) | `aosp-emulator` (plain Android, the `aosp` flavour) | `[152,1061][929,1101]` | "Help request received." `[328,1012][753,1061]` | passed |

**How the check was made stricter.**
- At first the step reported `main_line_kept` whenever a caption existed, which proved nothing.
- Then it took the first text node above the caption. On the AOSP image that was the app's title, "IRA CARE",
  far up the screen (run 46624329025).
- Now it takes the nearest node, and all three images show the face's own main line.

**Not shown here:**
- a physical watch;
- a screen reader reading the caption: it is not a live region, by design, because the sentence is already
  spoken (C-23.e).
