# Guided test of every feature (Task 4), December 2026

Every feature the owner asked to be tested, with what was run, what was seen and the result. Nothing is marked
**PASS** without a test result, a server record or the owner's own report. Fictional people only; the demo
server's sample readings are labelled as sample. None of this makes IRA CARE clinically validated: these are
software checks on emulators, test servers and unit tests.

## How to read this file

| Result | Meaning |
|---|---|
| **PASS (emulator)** | An emulator journey pressed it on screen against the demo server, and the server's record agreed. |
| **PASS (server)** | An automated test against the care API and PostgreSQL proved it. Nothing was looked at on a screen. |
| **PASS (unit)** | A unit test of the app's own code proved it. Nothing ran end to end. |
| **WAITING (owner)** | It needs the owner's wrist, phone or account. The step is in `docs/launch/OWNER_TODO.md`. |
| **FAIL** | It was tried and did not work. A fix or an issue is named. |

## Where the results come from

| Source | Run | Result |
|---|---|---|
| Wear OS emulator journey, `scripts/emulator/watch_smoke.py` (API 34, Google image) | "native checks" run 48325086544, job 148377871242, 9 December 2026, commit 026f25a (#246, merged as c5de13b) | 80 of 80 steps passed |
| Same journey, simulated sensors | same run, job 148377870329 | 41 of 41 steps passed |
| Same journey, AOSP image with no Google services | same run, job 148377870704 | 19 of 19 steps passed |
| Family phone app journey, `scripts/emulator/phone_smoke.py` | same run, job 148377870555 | 27 of 27 steps passed; 31 controls pressed as family, none failed |
| Dashboard button sweep, `e2e/button_sweep.spec.ts` | `docs/evidence/BUTTON_SWEEP_2026-12.md`, run 4 | 668 controls, 668 passed |
| Backend unit tests, main at c5de13b | "tests" run 48336914938 | 6,950 passed, 207 skipped, 1 expected failure |
| Backend database tests (PostgreSQL, row-level security) | same run | 4,978 passed, 12 skipped |
| Dashboard (vitest) | same run | 199 of 199 passed (29 files) |
| Family app (jest) | same run | 119 of 119 passed (25 suites) |
| Watch app unit tests and builds | same run | passed |

The only failing check on main at c5de13b is "Container images build": the backup image's `llvm22-libs`
library, which is waiting for its own review in Task 5. It is not a feature.

Screenshot names below are the files in each run's artifact (`wear-emulator-smoke-api34`,
`wear-emulator-smoke-api34-simulated`, `phone-emulator-smoke-api34`). The artifacts are kept for 14 days (until 23 December 2026); the step results quoted here are also in the job logs.

## 1. Watch

| # | Feature | What was done | What was seen | Result |
|---|---|---|---|---|
| W1 | Pairing by the short code | The watch showed its code; the journey claimed it for Praveen through the API, as the dashboard's **Pair this watch** does | Server device `status: paired`, platform `wearos`; the watch left the pairing screen (`01_pairing_screen.png`, `05_code_typed.png`, `06_after_pair.png`). Re-pairing after unpair also passed (`37_repair_after_pair.png`) | **PASS (emulator)**. Owner's report, 8 December 2026, Galaxy Watch 4 SM-R870: the watch showed a code, it was typed on the dashboard, the watch paired itself |
| W2 | Check-in delivered and answered; I'm OK recorded as "Pressed I'm OK." | Family asked "check in now"; the watch showed it; **I'm OK** pressed | Question "Good to hear from you, Praveen. How are you feeling today?" on the wrist (`11_checkin.png`); server `answer_summary: "Pressed I'm OK."`, `answered_via: button` | **PASS (emulator)** |
| W3 | Check-in answered by voice | Words sent to the watch's answer path (the emulator has no speech recogniser) | Step `checkin_answered_by_voice` passed | **PASS (emulator)**; real speech: **WAITING (owner)**, item 1 |
| W4 | I'm OK with nothing open | `OkWithoutQuestionTest` (watch unit test) | The watch says there is nothing to answer, or that help is still coming while a help request is open | **PASS (unit)**; on the wrist: **WAITING (owner)**, item 3 |
| W5 | Help → SOS alert | **Help** pressed on the home screen | Alert `help_requested` opened on the server with the device and the location (`help_alert_carries_location`); the wrist showed "Help request received." (`08_after_help.png`). Also passed on the AOSP image and with simulated sensors | **PASS (emulator)**. Owner's report, 8 December 2026: Help opened SOS alerts on the server |
| W6 | Carer "I'm on my way" → the watch shows who is coming | Sravani acknowledged "on my way" through the API, as the dashboard button does | The wrist showed "Sravani Perni is on the way." (`17_responder.png`) | **PASS (emulator)**; on the wrist: **WAITING (owner)**, item 2 |
| W7 | "Arrived" → closed, on the watch | Added by this pull request: steps `responder_arrived_on_wrist` and `help_closed_on_wrist` | The run of 9 December did not yet drive the alert past "on the way". The wrist's words for "arrived" and "closed" are proven by `SosStateTest`; the server's state by `test_care_sos_rules.py` | **PASS (unit)** until this pull request's emulator run reports; the result goes in section 6 |
| W8 | Talk: "remind me to ring Sravani at six" appears under Reminders | Server: `test_care_conversation_rules.py` parses "remind me to ring Sravani at three" into a reminder at 15:00, and `test_care_personal_rules.py` the same sentence. Watch: **Talk** pressed on the emulator | The emulator image has no speech recogniser, so the watch said "I'm listening." and then what it says when nothing is heard (`32_after_talk.png`). With simulated sensors the recogniser's start, stop, refusal and crash were each handled (`recogniser_*` steps) | **PASS (server)** for the sentence; spoken on the wrist: **WAITING (owner)**, item 8.1 |
| W9 | A reminder set from the dashboard is asked on time; Done, Later and Skip | A medication reminder was set through the API, due now | Asked on time with **Done**, **Later**, **Not today** (`09_reminder.png`). **Later**: reminder `snoozed`, no dose recorded. **Done**: confirmed in two steps (`10_reminder_confirm.png`), dose `taken`. **Not today**: reminder `skipped`, dose skipped (`33_reminder_skip.png`) | **PASS (emulator)**. "Skip" is labelled **Not today** on the watch |
| W10 | Fall countdown (synthetic fall in the test build only) | `SYNTHETIC_FALL` broadcast to the debug build | Countdown "Did you fall? Are you OK? Help in 25 s" (`13_fall.png`); no answer → one `suspected_fall` alert, `outcome: no_answer`, a second detection joined it; Help during a countdown opened no second alert (`15_fall_help.png`); voice "not OK", doubt and trouble never ended as OK | **PASS (emulator)**. Never a real fall |
| W11 | Heart rate and steps keep arriving | Simulated-sensor run | Server readings `heart_rate`, `steps`, `on_wrist`, all marked simulated; battery level reached the server (23 % set, 23 % stored) | **PASS (emulator)** for the path; real sensors: **WAITING (owner)**, item 8.3. Owner's report, 8 December 2026: readings arrived |
| W12 | Off-wrist is detected | `ReadingBatcherTest` "wrist state is reported only when it changes" | The batcher reports on- and off-wrist changes; the emulator has no wrist sensor to take off | **PASS (unit)**; on the wrist: **WAITING (owner)**, item 8.2 |
| W13 | Unpair from the watch | **Unpair** pressed, then confirmed | Warning shown (`34_unpair.png`); server device `revoked` and a `watch_unpaired` notice opened for the family; unpair refused during a fall check (`39_unpair_refused.png`) | **PASS (emulator)** |
| W14 | Unpair or revoke from the dashboard | Simulated-sensor run: the first wearer revoked | The watch went back to "Pair this watch" with a new code (`07_second_wearer_revoked.png`); the second wearer's readings stayed apart (0 recorded before pairing) | **PASS (emulator)** |
| W15 | Visits: "Uday is coming at…", "Uday is here." | Visit planned and marked arrived through the API | Both lines shown (`26_visit_expected.png`, `27_visit_here.png`); the wrist acknowledged the arrival | **PASS (emulator)** |
| W16 | About and licences | **About** pressed | Licences shown; back to the face; no crash (fixed in #261) | **PASS (emulator)** |
| W17 | Offline help, reboot, storage fault | Network cut, reboot, storage fault | Help kept and delivered once after each; nothing sensitive stored in the clear | **PASS (emulator)** |

## 2. Care home (web dashboard)

| # | Feature | Proof | Result |
|---|---|---|---|
| D1 | Caseload | `test_a_carer_sees_only_their_own_caseload_and_visits` (database test); button sweep as carer | **PASS (server)**, sweep **PASS** |
| D2 | Visit plan | Button sweep pressed every control on the Visits tab, including adding a visit; `test_care_staff_db.py` | **PASS (server)**, sweep **PASS** |
| D3 | Alerts: acknowledge and resolve | Emulator journeys acknowledge and resolve through the same API; phone journey `acknowledged_in_app`; sweep pressed every alert button | **PASS (emulator)**, sweep **PASS** |
| D4 | Reports | `test_care_reports_rules.py`; sweep on the Reports tab | **PASS (server)**, sweep **PASS** |
| D5 | Team roles: manager sees all, carer only their caseload, viewer reads but cannot act | `test_a_viewer_can_look_but_not_change`, `test_viewer_may_not_act_or_manage`, the caseload test above; the sweep ran as all three roles | **PASS (server)**, sweep **PASS** |
| D6 | Search | Sweep on the Search page | sweep **PASS** |
| D7 | Care plan | Sweep: plan changed with a reason; empty plan refused in words | sweep **PASS** |
| D8 | Safety settings: heart-rate range | `test_heart_rate_is_judged_only_against_the_carers_range`, `test_no_built_in_heart_rate_range` | **PASS (server)** |
| D9 | Quiet hours; ask-now refused in quiet hours | `test_quiet_hours_are_silent_and_the_next_question_waits_for_morning`, `test_ask_now_inside_quiet_hours_is_refused_and_says_why` | **PASS (server)** |

## 3. Family (phone app)

| # | Feature | What was seen | Result |
|---|---|---|---|
| F1 | Sign in | `sign_in_screen_shown`, `family_signed_in` (`04_family_home.png`), `secure_sign_out` | **PASS (emulator)** |
| F2 | The invited member sees only their person | `carer_home_isolated`: nothing missing, nobody else shown (`21_carer_home.png`); row-level security tests in the database suite | **PASS (emulator)** |
| F3 | The alert arrives on the phone | `help_alert_shown`: one open help alert in the app (`08_help_banner.png`); acknowledged from the app (`09_acknowledged.png`) | **PASS (emulator)**. A push notification on the owner's phone: **WAITING (owner)**, item 8.4 |
| F4 | Ask now | Control `ask-now` pressed in `every_button_family`; it changed the screen as expected | **PASS (emulator)** |
| F5 | Talk | `wearer_talked_to_ira`: reply "IRA: I see, Praveen." (`16_talk.png`); the reply is read aloud; no recording is kept | **PASS (emulator)** |
| F6 | Pair a watch with the short code | `pair_watch` jest test; control `watch-setup` pressed in the sweep | **PASS (unit)**; with the real watch: **WAITING (owner)**, item 8.5 |

## 4. Admin console

| # | Feature | Proof | Result |
|---|---|---|---|
| A1 | Each page | `operator.test.tsx` (dashboard) and `test_operator_console_db.py`: organisations as numbers only, the fleet names the care team and never the person, health, updates, audit, support lookup | **PASS (server)** |
| A2 | Refusal for non-operators | `test_no_care_or_tenant_role_is_an_operator`, `test_a_coordinator_is_refused_too` | **PASS (server)** |

## 5. Failures found during this guided test

| What | Fix |
|---|---|
| The emulator journey stopped the help loop at "on the way": "arrived" and "closed" were never driven on the wrist, so W7 had no end-to-end proof | This pull request adds the two steps |

No other item failed. Items marked **WAITING (owner)** are not passes.

## 6. Results added later

Filled in by pull request as runs and the owner's reports come in. Each entry: date, source, what was seen.

- **9 December 2026, row W7, PASS (emulator).** "native checks" run 48355465340, job 148487332258 (Wear OS
  emulator, API 34, the head of #262): step `responder_arrived_on_wrist` showed "Sravani Perni has arrived."
  (`18_responder_arrived.png`) and step `help_closed_on_wrist` showed "This is now resolved."
  (`19_help_closed.png`). The job's log has 83 passed steps and none failed. The same two steps passed again
  on main's code in the runs of #273 and #274 (9 December). On the wrist: still **WAITING (owner)**, item 2.
