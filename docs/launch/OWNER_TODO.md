# Things only the owner can do

> **11 December 2026:** the consolidated, grouped list is now [`FOUNDER_HANDOVER.md`](FOUNDER_HANDOVER.md) (A zero cost, B consent or account, C specialist, D hardware, E funding, F deferred). This page keeps the detailed steps it points to; its section G says where each item went.

Everything on this page needs Praveen's hands: the Galaxy Watch 4 on a wrist, the phone, an account, a
secret or a payment. Nothing else waits for it. Each item says what to do, what to send back, and which
piece of work it unblocks. Tick items off by editing this file in a pull request, or paste the results
into the pull request named in the item.

Rules that still apply while doing these: never paste a password or token anywhere, not even into a
chat; results are reported exactly as they happened, including failures.

## 1. Talk to IRA on the Galaxy Watch 4 (unblocks Task 3a's confirmation)

The fix ships without this log; the log tells us which of the likely causes was the real one.

1. Install the newest watch APK from the latest "Watch app" workflow run (see
   `docs/device/GALAXY_WATCH4_TEST_GUIDE.md`, section 1 and 2).
2. Connect the laptop to the watch with `adb` (guide, section 2A, steps 3 to 5).
3. Laptop: `adb logcat -c` to clear the old log.
4. On the watch, press **Talk**, wait for "I'm listening", then say clearly: "I am fine, thank you."
5. Watch what the screen says and write it down word for word (for example "I didn't catch that",
   or the reply IRA gave).
6. Laptop, within two minutes:

   ```
   adb logcat -d -t 2000 -s IraListen > talk_log.txt
   ```

7. Repeat steps 3 to 6 once more with a longer sentence, then once in a quiet room with the watch
   held 10 cm from the mouth.
8. Attach the three `talk_log.txt` files and the words the screen showed to the Task 3a pull request.
   The log holds no speech audio, only the recogniser's state changes and error codes.

How to read the log (Task 3a, D-138), in case you want to look first:

- `microphone allowed=false`: the watch has no microphone permission. The watch says "I can't use the
  microphone. Allow the microphone for IRA in the watch's settings." Allow it in Settings, Apps, IRA, Permissions.
- `start id=1 offline=true`, then `error id=1 code=13` (or 12, or 7), then `retry prefer_offline=false`: the
  watch's offline speech model could not be used, and the watch tried once more without it. A second
  `start id=2 offline=false` with a `result` line means the retry worked.
- `fallback screen ...`: the watch opened the system's own "speak now" screen as a last resort.
- `not_heard why=...`: why nothing was heard; the watch says the same reason in plain words on its screen.

## 2. The full help loop, seen on the wrist (unblocks the Task B confirmation of "who is coming")

Pull request #249 makes the watch reconnect to the help stream after 90 seconds of silence, so the
"on the way" and "arrived" messages reach the wrist. The emulator journey proves the states change;
only a real watch proves they are seen.

1. Pair the watch to the test server (guide, section 3) and sign into the dashboard as the carer
   account (never type the dashboard password anywhere but the dashboard's own login page).
2. On the watch press **Help** and take a photo or screenshot of the screen (expect
   "Help request received").
3. On the dashboard, open the alert and press **I'm on my way**. Within 30 seconds the watch should show
   who is coming. Photo it.
4. Dashboard: press **I've arrived**. Watch: expect the arrived message. Photo it.
5. Dashboard: close the alert. Watch: expect the home screen. Photo it.
6. If any step takes longer than a minute, note the time it took, run
   `adb logcat -d -t 2000 -s IraOutbox IraSpeech > help_log.txt` and attach it with the photos
   to the Task B evidence page `docs/evidence/BUTTON_SWEEP_2026-12.md` (section 4) by pull request.

## 3. "I'm OK" with no question open (confirmation only)

Fixed in #242 and covered by `OkWithoutQuestionTest`. On the watch, with no question showing, press
**I'm OK**. Expect the watch to say there is nothing to answer right now (and, while a help request is open,
that help is still coming and cannot be cancelled from the wrist). The dashboard's last check-in should
read "Pressed I'm OK.". Write "seen" or what happened instead in the evidence page.

## 4. The test-server Save button on the round edge (confirmation only)

Fixed in #245. Open the test-server screen on the watch, scroll to the bottom. Expect **Save** fully
visible and pressable. Write "seen" or a photo in the evidence page.

## 5. Accounts, secrets and payments (unblock Task G, Google Play readiness)

None of these are typed into a chat or a file. Each goes into GitHub's repository secrets
(Settings, Secrets and variables, Actions) under the name given, by the owner only.

| What | Secret name | Needed for |
|---|---|---|
| Google Play developer account (one-time registration fee, paid by the owner) | none; an account | Uploading the first internal-testing build |
| Upload key store (`.jks`), made by the owner with `keytool` and kept off the repository | `IRA_UPLOAD_KEYSTORE_BASE64` | Signed Android App Bundles |
| Key store password, key alias and key password | `IRA_UPLOAD_KEYSTORE_PASSWORD`, `IRA_UPLOAD_KEY_ALIAS`, `IRA_UPLOAD_KEY_PASSWORD` | Signed Android App Bundles |
| Play Console service-account JSON, if automatic upload is wanted | `IRA_PLAY_SERVICE_ACCOUNT_JSON` | Uploading from the workflow instead of by hand |

The workflow that reads these is **Release bundles (Play)**; until they exist it builds debug-signed
bundles, which Play refuses, and says so. The care server's address goes in the repository *variable*
`IRA_CARE_API_BASE_URL`. All the Play steps, in order, on one page: `docs/launch/LAUNCH_ONE_PAGE.md`.

## 6. Hey IRA (wake word) battery measurement (Task E; the feature stays off by default)

Not yet: "Hey IRA" waits for a wake-word model that may be used commercially (D-140,
`docs/design/WAKE_WORD.md`). Once it is built and merged: turn **Hey IRA** on in the watch's settings, wear the watch for two
hours doing ordinary things, and read the battery before and after. If it used more than 10 % in
those two hours, it stays off by default and the pull request says so; the measurement goes in
`docs/evidence/` by pull request. Do not do this before Task E's pull request is merged.

## 7. Samsung Health and SpO2 (Task F)

The Samsung Health Sensor SDK needs the owner's Samsung developer account to download the
library and a partner approval for the SpO2 sensor. Task F builds behind a build flag that is off
until the library is present. When the owner has the library: put the `.aar` in the place the
Task F pull request names (never commit it if its licence forbids redistribution) and set the
flag on. The on-wrist check is row D19 of `docs/device/GALAXY_WATCH4_TEST_GUIDE.md`. The partner
application text is drafted on `docs/security/SAMSUNG_HEALTH_SENSOR_SDK.md` (its last section) for
you to submit; nothing is submitted by the build.

## 8. The guided test items only a wrist or a phone can prove (Task 4)

Each result goes in `docs/evidence/device/FEATURE_TEST_2026-12.md`, section 6, as it happened. The row
named in brackets is the one it settles. Pair the watch to the test server first (guide, section 3).

1. **Talk, a reminder by voice (row W8).** Press **Talk to IRA** and say "Remind me to ring Sravani at six."
   Expect IRA to answer aloud and the dashboard to show the reminder under **Reminders** for six o'clock.
   Write down IRA's words. If it fails, follow item 1 for the log.
2. **Off the wrist (row W12).** Wear the watch for five minutes, take it off and lay it on the table for five
   minutes, then put it back on. Expect the dashboard, **Health and wellbeing**, to show the watch off the
   wrist and then on again. Note the times.
3. **Heart rate and steps (row W11).** After 30 minutes of ordinary wear, expect new heart-rate and step
   readings on the dashboard without the "Sample reading" badge.
4. **The phone gets the alert (row F3).** Install the family app (`docs/device/FAMILY_APP_TEST_GUIDE.md`),
   sign in as Sravani, allow notifications. On the watch press **Help**. Expect a notification on the phone
   within a minute; open it and press **I'm on my way**. Expect the watch to show who is coming.
5. **Pair from the phone (row F6).** Unpair the watch. In the family app open **Settings**, **Set up the watch (step by step)**,
   type the code the watch shows under **Code shown on the watch** and press **Pair the watch that shows this code**.
   Expect the watch to pair itself.
6. **Optional, without your own watch:** the same checks on a Samsung Remote Test Lab watch,
   `docs/device/RTL_TEST_SCRIPT.md`. RTL cannot judge items 2 and 3.

## 9. IRA's own voice on the Galaxy Watch 4: does it sound natural, and how quickly does it start? (Task E)

Needs the server with IRA's voice (D-141): the "watch device test server (manual)" run sets it up itself.

1. Pair the watch to the test server (guide, section 3) and connect `adb` (guide, section 2A).
2. Laptop: `adb logcat -c`.
3. On the watch press **Talk to IRA**. IRA says "I'm listening." Say "How am I today?" and listen to the
   answer. Then press **I'm OK** with nothing open, and listen again.
4. Laptop: `adb logcat -d -s IraSpeech > voice_log.txt`. The lines `voice source=server first_sound_ms=…` give
   how long each line took from text to first sound; `voice source=watch why=…` says when the watch used its
   own voice instead, and why. The log has no words, only lengths and times.
5. Write down, in your own words: does IRA sound natural? Better or worse than before? Too fast or too slow?
6. Attach `voice_log.txt` and your words to the Task E pull request.

## 10. After the independent audit of 11 December 2026 (`docs/progress/AUDIT_RECONCILIATION_2026-12-11.md`)

In this order; the first two need no hardware.

1. **The Clinical Safety Officer's decision on the emergency language layers.** The shipped setting (keyword
   rules plus the semantic check) caught 53 of 60 emergency turns and asked "are you all right?" on 26 of 60
   ordinary turns in the fresh sets. The options and the decision form are
   `docs/ai/review/REVIEW_PACK_EMERGENCY_INTELLIGENCE_2026-12-06.md` section 5. Nothing changes until it is signed.
2. **The check-in frequency.** `docs/PRODUCT_SPEC.md` says every 15 to 20 minutes while awake (45 to 60 a day);
   the intended-purpose draft said a few times a day. Decide the default with the care organisations and tell
   the build; both documents now say the question is open.
3. **The regulatory adviser's decision on the heart-rate rule** (`docs/compliance/BORDERLINE_FEATURES.md`
   section 1). Until then the rule is locked by default in every deployment (D-163); to run it, record the
   decision and set `IRA_CARE_HEART_RATE_RULE=carer` with `IRA_CARE_HEART_RATE_RULE_DECISION=<its D-number>`.
4. **Your watch's model number and software.** Settings, About watch, Model number, Software: SM-R860 and SM-R870
   are Bluetooth only; SM-R865 and SM-R875 have LTE. `docs/evidence/device/FEATURE_TEST_2026-12.md` records
   your 8 December report as SM-R870; confirm it, and whether Wear OS is 4 or 5, so the physical results are
   filed against the right device.
5. **The rest of the 8 December results.** Three rows carry your report (pairing, Help, readings). The eleven
   rows marked WAITING (owner) in the same file need your hands on the watch; section 8 above says how.
6. **Delete the seven reconciled branches** (every unique change is in main or superseded; the list and the
   reason for each is in the audit reconciliation, section 2): `docs/ira-owner-todo`, `feat/ira-judge-gpu`,
   `fix/ira-call-rule-anchor`, `fix/ira-emergency-retry-timing`, `fix/ira-ios-clear-field`,
   `fix/ira-phone-register-push-says-why`, `test/ira-recogniser-lifecycle`. The build cannot delete branches.

## Done

Move finished items here with the date and where the evidence went.
