# IRA CARE family app on your Android phone: step-by-step test guide

Written 9 December 2026 for Praveen, doing it alone with an **Android phone** and, if you like,
the Windows laptop. No Mac is needed. **WAITING FOR OWNER**: none of this has been run on a real
phone yet; the family app has only run on the phone emulator (`.github/workflows/phone-emulator.yml`,
`scripts/emulator/phone_smoke.py`) and in its unit tests.

What it moves: the family app from "runs on the emulator" to "runs on a physical phone". Every
result is recorded as **stand-in device: your own Android phone (make and model, Android version)**,
never as validation with a family. Fictional people only; texts, calls and SOS messages are logged
on the test server, never sent. **No real falls, no real emergencies.** The only phone number the
app can dial is 999 from an alert: do not press that button (F7 below says what to check instead).

The watch guide (`GALAXY_WATCH4_TEST_GUIDE.md`) uses the same test server. Running both on one
server, with the watch on your wrist and the phone in your hand, is the full loop: F8 and F9 below.

Allow about **1 hour** for sections 1 to 4 with the server already up; **2 hours** with the watch.

## 1. Get the app and a test server from CI (10 minutes, then 15 minutes waiting)

1. Open the repository on GitHub, **Actions**, **watch device test server (manual)**,
   **Run workflow**, choose **3** hours (up to 5), **Run workflow**. One run serves the watch and
   the phone.
2. After about 15 minutes, open the run. Its **Summary** shows the server address,
   `https://….trycloudflare.com`. Copy it into a note; it changes every run.
3. On the same page, **Artifacts**: download **ira-family-test-apk** and unzip it. You get
   `ira-family-test.apk`: the family app's Android build, signed with the build machine's debug
   key, arm64 only (any phone since about 2017). Installable on your own phone, never for a
   person's: it is not the Play Store build (Task G) and Android will warn you about it.
4. HTTPS to the test server needs nothing special: the build allows only HTTPS (Expo's Android
   default, no cleartext), and `trycloudflare.com` certificates come from public authorities
   Android trusts. The watch build already reaches the same addresses (watch guide, section 3).
   If the sign-in says the server could not be reached, check the address first (it changes every
   run), then that the phone is not on a Wi-Fi network that blocks Cloudflare.

## 2A. Install from the phone itself (5 minutes)

1. Open the GitHub run page in the phone's browser, download the artifact, and unzip it (Files, or
   any unzip app). Tap `ira-family-test.apk`.
2. Android asks to allow installs from this source (the browser or the Files app). Allow it for
   this once. If Play Protect warns about an unknown app, choose **Install anyway**: it is your
   own build, signed by the CI debug key, and no one else has it.
3. **IRA CARE** appears in the app list (package `care.ira.family`).

## 2B. Or install from the Windows laptop

With SDK Platform Tools (watch guide, section 2A, step 1), USB debugging on
(**Settings → About phone → Build number** seven times, then **Developer options → USB
debugging**), phone on USB, accept the "allow debugging" prompt on the phone, then:

```
adb install -r "%USERPROFILE%\Downloads\ira-family-test.apk"
```

Useful from now on: a screenshot is `adb exec-out screencap -p > F03.png`; the phone's log for one
test is `adb logcat -c` before and `adb logcat -d > F03_log.txt` after.

## 3. Sign in (5 minutes)

1. Open IRA CARE. Tap **Advanced**; a **Care server** field appears. Type the server address from
   the run summary, with `https://` and nothing after `.com`.
2. Sign in as the family member, **sravani@example.com**, with the password you saved as the
   repository secret `IRA_WATCH_TEST_DASHBOARD_PASSWORD` (the test server gives the sample family
   account that same password; outside this test server every seeded password is random).
3. For the carer's view (F10), sign out and sign in again as **praveen@example.com** with the
   same password.
4. Never type either password anywhere public, and never post a screenshot of the sign-in screen
   with the password visible.

## 3B. Invite a real family member and join with the invitation (10 minutes)

The sample family account sees the whole sample family. A real family member sees one person
only, through an invitation. To test that path with a second e-mail address of your own:

1. Dashboard (`<address>/login`, carer's sign-in): the person, **Care circle**, **Invite by link**:
   e-mail address, name, relationship, role **family**. The page shows the invitation link
   (the test server logs mail instead of sending it, so copy the link from the page). It works
   once, for that address only, and is never posted anywhere public.
2. Phone, sign-in screen: **I have an invitation link**. Paste the link (or its code), type the
   invited e-mail address and a password of your choosing, **Sign in and join**. The app says
   "You have joined the care circle." and opens Home with that one person.
3. Record F18 below. Sign out afterwards and sign back in as the sample family member for the
   rest.

## 4. The phone checklist

For each item: do the steps, decide pass or fail against the criterion, and record what the
"Record" column asks in the results file (section 5). "IDs" are the requirements in
`docs/progress/requirements.json` the item gives evidence for. The sample person the family
account looks after is the first person shown on **Home** (the seed names them;
`scripts/demo/seed_demo.py`).

| # | Item | Steps | Pass when | Record | IDs |
|---|---|---|---|---|---|
| F1 | **Install and sign in** | sections 2 and 3 | Home shows the person's card and the four tabs (Home, Care, Alerts, Settings) | screenshot | D1.j |
| F2 | **Home reads at a glance** | look at Home without tapping | one line says how the person is (all well, a check-in open, or an alert) and when the next or last check-in was; the text is readable at arm's length | screenshot | C-23.e |
| F3 | **Every button does something visible** | tap every button and tab once, including **Settings** → each row and **Back** | nothing stays silent: each press changes the screen or shows a sentence; nothing crashes | pass/fail; the label of any silent button | — |
| F4 | **Check in now** | Care tab, Status, **Ask IRA to check in now** (Home gets a **Check in now** button in PR #254) | within a minute the watch (if paired) asks the question aloud; without a watch, the Timeline on the Care tab shows a check-in asked | screenshot of the Timeline | C-17.b |
| F5 | **Talk to IRA** | Home, **Talk to IRA**; type "How is my mum today?", **Send**; then **Speak**, say the same | an answer in plain words, spoken when **Read aloud: on**; nothing medical is claimed | screenshot; pass/fail for typed and spoken | C-5.b |
| F6 | **Notifications** | Settings, **Notifications**, **Register this phone** | one sentence says the result: registered, or why not (notifications off, no server). A phone without Google services cannot register: record the sentence it shows | the sentence | D1.j |
| F7 | **An alert arrives** | on the dashboard (`<address>/login`, carer's sign-in), or on the watch, press **Help**. Phone: Alerts tab | the alert appears within a minute with the person's name, the time and what happened; **I'm on my way** is offered. **Do not press Call 999** | screenshot; seconds from press to the phone | D1.j, F7.c |
| F8 | **I'm on my way reaches the watch** | with the watch paired: Alerts, open the alert, **I'm on my way** | the watch says "… is on the way." within a minute; the dashboard shows the alert as answered | screenshot of both | D1.j |
| F9 | **Resolve the alert** | the alert, **Resolved: all well** (or **Resolved: needed help**) | the alert leaves the open list; Home returns to "all well"; the dashboard agrees | screenshot | D1.j |
| F10 | **Carer's view** | sign out; sign in as praveen@example.com | Home lists the people being looked after; alerts and the person's record open; the family-only **Sharing and privacy** button is not shown | screenshot | C-21.d |
| F11 | **Who sees what** | as the family member: Home, **Sharing and privacy** (or Settings, **Privacy**) | the consents list says in plain words who may see which part of the person's record; nothing can be changed by the family member alone | screenshot | C-21.d |
| F12 | **Pair a watch from the phone** | Settings, **The watch**, **Pair a watch (step by step)**. Watch: open IRA CARE, it shows a short code like K7P-4QX. Phone: type it under **Code shown on the watch**, **Pair the watch that shows this code** | "Done. The watch pairs itself within a few seconds."; the watch pairs; step 5 on the phone shows the first sync within a minute | screenshot | D1.j |
| F12b | **Pair the other way round** | unpair the watch (watch, **Unpair watch…**); phone, same screen, **Create a pairing code**; type it on the watch | the watch pairs; a wrong code typed on the phone under **Code shown on the watch** says "No watch is showing that code." | screenshot | D1.j |
| F13 | **Offline** | aeroplane mode on; open each tab; press **Ask IRA to check in now**; aeroplane mode off | the app says it is offline and keeps the last screen readable (no blank page, no spinner forever); the queued check-in goes once connected, **once** | screenshots; the count on the Timeline | D1.j |
| F14 | **Large text and screen reader** | phone Settings: font size largest, **TalkBack** on; swipe through Home and Alerts; TalkBack off afterwards | every button is read with its label; nothing is cut off or overlaps at the largest size | pass/fail per screen; a screenshot at the largest size | C-23.e |
| F15 | **Dark and light** | Settings, **Appearance**: Light, Dark, System | both modes are readable; the status colours (green well, amber attention, red help) keep their meaning | screenshots | C-23.e |
| F16 | **Open-source licences** | Settings, **Open-source licences**, scroll to the end, **Back** | the full notice list opens and Back returns to Settings | pass/fail | — |
| F17 | **Sign out** | Settings, **Account**, **Sign out** | the sign-in screen returns; reopening the app does not sign in by itself | screenshot | C-19.b |
| F18 | **Invited family member sees one person** | section 3B | Home shows only the invited person; the sample family's other person is nowhere; the link refused a second use | screenshot | C-21.d |

If the tunnel holds back the server's live stream, F7 and F8 may take longer than a minute:
record the seconds, and note `docs/evidence/device/TUNNEL_CHOICE.md`.

## 5. Sending the results back

1. Make a copy of `docs/evidence/device/RESULTS_TEMPLATE.json`, replace the D rows with F1 to F18,
   fill in each item's `result` (`pass`, `fail` or `not run`) and `notes`, and name the screenshots
   by item (`F07_alert.png`). Say the phone's make, model and Android version at the top.
2. Paste or send them back. They are filed as `docs/evidence/device/family_phone_<date>/`, and
   `STATUS.md` and `docs/trl/TRL_ASSESSMENT.md` are updated from them.

## 6. How the results are recorded (the rules)

- **Stand-in device, not validation.** The results say "runs on the owner's own Android phone",
  never "validated with families" and never anything clinical.
- **Exact numbers.** Seconds and counts are written as measured; a fail is a fail, with the note.
- **Nothing private.** The results hold no password, no pairing code, no real person's name or
  number. The sample people are fictional. The sign-in screen is never photographed with a password.
- **Public logs.** The test server's run page is public; the app's own log on your phone is not
  uploaded anywhere. If a log is needed for a bug, send `adb logcat -d` output after reading it
  through for anything personal.
- **What it does not test.** iPhone (no build here yet; iOS checks are noted and skipped), the Play
  Store build and its signing (Task G), and push delivery through Google (the test server logs
  pushes instead of sending them: F6 records the sentence, not a delivered notification).
