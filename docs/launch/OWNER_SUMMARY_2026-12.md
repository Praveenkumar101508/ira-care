# IRA CARE in plain words: where it stands, December 2026

For Praveen. What each part does now, what the guided test showed, and what is still open. Written on
10 December 2026 from the repository and its test runs. IRA CARE is **not a medical device and not
clinically validated**. Everything below was checked on emulators, test servers and automated tests,
except where it says the real Galaxy Watch 4.

## 1. What each part does

### The watch (Galaxy Watch 4, Wear OS)

- **Pairs by a short code.** The watch shows a code; a carer types it on the dashboard, or family types it in
  the phone app, and the watch pairs itself.
- **Help.** One press tells the family and carers that the person needs someone, with where they are. The
  watch then shows who is coming ("Sravani is on the way"), then "arrived", then "resolved". A help request
  is never cancelled from the wrist.
- **Possible-fall check.** When the movement looks like a fall, the watch asks "Did you fall? Are you OK?"
  with a countdown. No answer sends Help. It will miss some falls and raise some false alarms (on a public
  test set: 200 of 208 falls caught; 52 of 538 everyday activities wrongly set it off).
- **I'm OK check-ins.** IRA asks a short question at set times; the answer, or the lack of one, reaches the
  family. "I'm OK" with no question open says there is nothing to answer.
- **Reminders.** Medicines and other reminders, answered with Done, Later or Not today. A dose counts as taken
  only after a second "yes".
- **Talk to IRA.** The person speaks and IRA answers aloud. IRA is a helper, not a doctor.
- **Visits.** "Uday is coming at…", then "Uday is here."
- **Wellness readings.** Heart rate, steps and whether the watch is worn, shared with the care circle.
- **Keeps working without a connection.** Help waits on the watch and is sent once when the connection is
  back, also after a restart.
- **Unpair**, after a warning, and never while a fall check or help request is open.
- **Blood oxygen** is built but switched off: it needs Samsung's SDK and Samsung's approval. Wherever it
  appears it is a wellness reading, not for medical use, and it drives no alert.

### The family app (phone, Android first)

- Sign in; an invited family member sees only their own person.
- **Home:** the person's calm line (last check-in), reminders, the next visit, the watch's battery and last sync.
- **Alerts:** "I'm on my way", "Arrived", resolve, and a 999 button that opens the dialler (IRA never calls
  999 itself).
- **Ask now:** asks the person a check-in question straight away (refused in quiet hours, with the reason).
- **Talk** (for the wearer): type to IRA; IRA's reply is shown and read aloud.
- **My health** (for the wearer, PR #269): readings from Health Connect, shared only if the person agrees.
- **Set up the watch:** pair by the code on the watch, step by step.
- **Settings:** contrast, motion, a background photo, notifications for this phone, privacy, the watch set-up, sign out.

### The care-home dashboard (web)

- **People and caseload:** a carer sees only their own caseload; a manager sees everyone; a viewer can read
  but not act.
- **Each person's page:** Overview, Health and wellbeing, Timeline, Visits and medication, IRA, Care plan,
  Reports.
- **Alerts:** acknowledge, "on my way", arrived, resolve, with where the person is and who was told.
- **Safety settings:** the heart-rate range (no built-in range: the carer sets it), quiet hours, fall
  detection on or off and its countdown.
- **Search**, **Team** (roles), **Visits**.

### The admin console (operators only)

- Organisations (as numbers only), the fleet of watches (names the care team, never the person), system
  health, updates, device instructions with their audit trail, the audit log, and support lookup.
- Anyone who is not an operator is refused, including care-home managers and coordinators.

## 2. The guided test (`docs/evidence/device/FEATURE_TEST_2026-12.md`)

**Passed on the emulators and servers:** every watch item (pairing, check-in, I'm OK, Help and the whole
help loop to "resolved", reminders with Done, Later and Not today, the fall countdown with a synthetic fall,
readings, off-wrist logic, unpair, visits, offline Help); every dashboard item (caseload, visits, alerts,
reports, the three roles, search, care plan, heart-rate range, quiet hours); every family app item (pairing from the phone by unit test only); both admin console items.

**Failed during the test, then fixed:** the emulator journey never drove the help loop past "on the way".
Two steps were added and passed on 9 December ("Sravani Perni has arrived.", then "This is now resolved.";
run 48355465340, 83 steps, none failed).

**Still waiting for the real watch and phone** (OWNER_TODO item 8): a spoken reminder by voice, taking the watch off
the wrist, real heart-rate and step readings, a push notification on the phone, and pairing from the phone.
These are not passes until you report them.

## 3. The checks of 9 December 2026

Every pull request is now merged only when every check is green, the emulators and iOS included
(CLAUDE.md, "Merging"). Earlier today some pull requests were merged with a red or unfinished check; each
was re-checked:

| Merged earlier with | What it was | Result now |
|---|---|---|
| #262, #266, #267, #268: Container images build red | The backup image's base started to use a library (llvm22-libs) not yet reviewed | Reviewed and recorded in #272 (Apache-2.0 with the LLVM exception); the container build passed there and on #273 |
| #263: AOSP emulator red | A download limit (HTTP 429) on the runner | Passed on main's code (#269, #271, #273, #274) |
| #265: iOS still running | The run was long, not stuck | That run finished green; iOS also passed on #271 and #274 |

On 9 December, #273 ran every job against main, the container build, the three watch emulator journeys, the phone
emulator and iOS included: all 17 checks passed. Problems found on the way are recorded, not hidden:

- The watch journey's Unpair tap could be lost while the screen was still scrolling. Fixed in #274 (a slow drag,
  then tap only when the buttons stand still); passed on #269, #271, #273 and #274 since.
- One Wear OS emulator run on #271 ran far slower than usual and hit its 80-minute limit. The next run of the same
  code passed.
- One iOS run on #273 typed a garbled username on a slow runner. The cause is not proven (most likely the
  simulator keyboard's AutoFill); the next run passed, and so did iOS on #269, #271 and #274. If it comes back, the
  journey's sign-in will be changed rather than re-run.

## 4. Still open

- **Real-device checks** in OWNER_TODO items 1, 2, 3, 4, 8 and 9 (Talk on the watch, the help loop on the wrist,
  IRA's voice).
- **Google Play:** the developer account, the upload key and the store screenshots are yours to do
  (OWNER_TODO item 5, `docs/launch/LAUNCH_ONE_PAGE.md`). Raising the phone app's target to Android 15
  (API 35), with every screen kept clear of the system bars and the phone journey run on Android 15, is PR #275;
  it merges only when every check, the Android 15 run included, is green.
- **Hosting:** prices were not read (the providers' pages could not be reached from here); see
  `docs/launch/SERVER_HOSTING.md`.
- **Blood oxygen:** needs Samsung's SDK and partner approval.
- **"Hey IRA" wake word:** waits for a wake-word model we may use commercially.
- **iPhone and Apple Watch:** not started (Android first).
- **Watch screen details:** secondary buttons are 44 dp, no ambient mode yet, and Back is not yet checked on
  every screen.
