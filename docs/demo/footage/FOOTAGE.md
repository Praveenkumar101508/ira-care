# Endorsement footage: three device videos and the photographs

Made on 12–13 December 2026 for the Innovator Founder endorsement submission, from the
demonstration stack on `main` (the same stack as `docs/demo/DEMO_SCRIPT.md`). Everything here
is governed by the conditions in `docs/progress/GO_NO_GO.md` ("Innovator Founder endorsement
demonstration: GO, with the same conditions"), and every video ends on a card that states them.

## Say this with the videos

- **The people are fictional.** Praveen, Sravani and Uday are the founders' names on sample
  records created by `scripts/demo/seed_demo.py`; no real resident, carer or family member was
  involved, and no data about a real person was used.
- **The watch is a browser page.** No IRA CARE watch exists yet. The watch video is the
  dashboard's `/watch` page, which runs the same journey the Wear OS app runs, and the watch
  photographs from the Wear OS emulator were taken by the continuous-integration jobs, not on
  a device. Hardware is still to be funded.
- **The family app is its web build.** The phone video is the React Native app exported for
  the web and shown at phone size. The phone photographs are from the Android phone emulator
  in continuous integration. The app has never run on a physical phone.
- **Nothing sends a real message.** Alerts go to the fictional circle inside the stack;
  SMS, calls and push notifications are log-only providers.
- **IRA's words here come from the deterministic stand-in model** (`IRA_CARE_MODEL=fake`), the
  one the tests use, not from the open-weight models the product is built for. The earlier
  film `docs/film/ira_care.mp4` (25 November) was recorded with the real model chain on a
  staging stack and remains the evidence for that.
- **No clinical, accuracy or customer claim.** IRA CARE is not a medical device and makes no
  diagnosis. It has no customers, no pilot and no regulatory determination. Present it as a
  working software prototype, not as a product in use.

## The videos

| File | Picture | Length | Shows |
|---|---|---|---|
| `ira_care_watch.mp4` | 1080 × 1080, 4.9 MB | 2 min 42 s | Pairing, a spoken wellbeing check-in, Talk to IRA, a medication reminder, a suspected fall answered with I'm OK, the Help button, the family's "on my way" and "arrived" reaching the wrist, the alert closed with an outcome, a planned visit. |
| `ira_care_phone.mp4` | 586 × 1080, 1.8 MB | 1 min 18 s | The family app: home, the care tab (plan, medicines, next visit, readings), a Help alert arriving with where he is and how to get in, I'm on my way, arrived, the alert resolved, settings and privacy. |
| `ira_care_laptop.mp4` | 1920 × 1080, 6.6 MB | 2 min 14 s | The coordinator's dashboard: the caseload, one person's record (overview, health, timeline, care), a Help press arriving on the alert board, the family's answer, the outcome on the record, the daily report, visits, the team, the IRA tab, the access log. |

The finished MP4 files are not in Git: the repository allows no tracked file over 1 MiB
without a named exception (`scripts/check_staged_files.py`), so they are handed over as files
and can be rebuilt from the recordings with the scripts below.

Second-by-second shot lists, with every line IRA speaks, are in `SHOT_LIST.md`. The videos
are silent with burned-in captions: this machine has no speech voice installed, so the
voice-over of the November film (`scripts/film/make_film.py`, Piper) could not be repeated.
A presenter can read the captions aloud or use them as the script.

## The photographs

- `photos/watch-NN.png`, `photos/phone-NN.png`, `photos/laptop-NN.png`: frames taken from the
  recordings at each caption, at the recorded size.
- `photos/emulator/`: 16 watch and 13 phone screenshots taken by the real Wear OS and Android
  emulators during the continuous-integration smoke journeys (workflow `native-checks.yml`,
  runs of 12 December 2026), chosen and framed by `scripts/film/curate_stills.py`. The
  watch frames sit in a round face because the emulator's screenshot is the square frame
  buffer of a round display; nothing in the picture is altered. The full set of 236 emulator
  stills is in `emulator/`.

## How they were made

1. The demonstration stack: PostgreSQL and Redis on this machine; the demo API
   (`scripts/demo/api.py`, port 8000) on a database seeded by `scripts/demo/seed_demo.py`; the
   dashboard built with `NEXT_PUBLIC_IRA_DEMO_PAGES=1` (port 3000, with `/watch` and
   `/presenter`); the family app's web export served on port 8081.
2. `scripts/film/record_devices.mjs` drives the three scenes with Playwright and records each
   as `raw/<device>.webm` with a JSON file of caption marks and spoken lines. The web export of
   the family app is a release build, so it talks to the address it was built for; the
   recorder's browser context routes those requests to the demo API instead of changing any
   file. The family-app sign-in and every alert action use the seeded logins in
   `.demo/demo.local.json`, which is not in Git.
3. `scripts/film/make_device_videos.py` adds a title card and the closing conditions card,
   burns the captions, and writes `ira_care_<device>.mp4` (H.264, no audio).
4. `scripts/film/footage_shot_list.py` writes `SHOT_LIST.md` from the recorder's marks.

Zero cost, no account, no device, no external service: all of it ran on the development
machine against the repository's own code.

## What this footage does not show

- Nothing on a physical watch or phone, because none exists.
- No real sensor data: the browser watch's fall is injected from the presenter page; the
  emulator journeys use simulated or synthetic sensor streams.
- No real model replies (see above), no real message delivery, no real person.
- No measure of fall-detection accuracy, response time in the field, or anything clinical.
