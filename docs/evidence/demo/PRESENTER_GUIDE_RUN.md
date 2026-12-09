# The presenter guide, followed in a browser (J.c)

> **Names.** This record keeps the names as they were on the day. Since 8 December 2026 (D-134) the demonstration names only the team: Praveen Kamineti, Uday and Sravani Perni.

**Date:** 30 November 2026, 02:20 to 02:30 UTC. This was inside the demo person's quiet hours, which
the run shows.
**Stack:** the guide's own. PostgreSQL 16 (pgvector image) with the provisioned roles, Redis,
`scripts/demo/up.sh` (migrations to 123, the fictional seed, the demo API on 8000) and
`scripts/demo/apps.sh` (the dashboard with the demo pages on 3000, the family app on the web on 8081).
It ran in the development container, not on a developer's computer.
**Spec:** `e2e/presenter_guide.demo.ts`, run with `npx playwright test -c e2e/playwright.demo.config.ts`.
**Result:** 9 of 9 sections passed in 2.4 minutes, after the defects below were fixed. Screenshots
are in `docs/evidence/demo/presenter_guide/`.

Every person, address, number and reading is invented, and messages are log-only. The watch is the
browser watch, not a physical device.

| Guide section | What the browser did | What was checked | Screenshot |
|---|---|---|---|
| Check before the audience | signed in to the dashboard as the coordinator | Ada Hartley and Bert Lowe under People | `01_people` |
| Check before the audience | typed Ada's device key on the presenter page | "watch paired, online"; the watch says "All well" | `02_presenter_paired` |
| Minute 0 to 1 | opened Ada, then the Profile tab | the watch line (battery, on the wrist, synced); "14 Orchard Close" in the home form | `03_profile` |
| Minute 1 to 3 | family app as Praveen, "Ask IRA to check in now" | inside quiet hours: refused, and the app says "It is quiet hours for this person (22:00 to 07:00)…"; after the quiet hours were changed, as the guide advises, the watch asks; the answer typed on the watch; the timeline shows a summary and never the words | `04a`, `04`, `05`, `06` |
| Minute 1 to 3 | typed "what's on today?", "call my daughter", "should I take another tablet?" on the watch | the replies name the day's plan, Sravani, and refuse medication advice ("can't advise") | `07_talk_no_advice` |
| Minute 3 to 6 | presenter "Send 3 readings over 2 minutes" at 160 bpm; not answered | the watch asks "Are you OK?"; the server opens "Heart rate outside the set range" itself; the family app's alert card; "I'm on my way" puts "Sravani Perni is on the way" on the watch | `08` to `11` |
| Minute 6 to 8 | "2 km away from home", then Fall, left to run out; a second Fall answered "I'm OK" | the countdown is spoken; the SOS reads "AWAY FROM HOME"; the second alert resolves with "The person answered the fall check: OK.", shown on the alert | `12` to `14` |
| Minute 8 to 9 | "Remove watch", then "Put watch back on" | no SOS-level alert opens | `15_watch_removed` |
| Minute 9 to 10 | Reports, "Yesterday's daily report" | "Daily report for Ada Hartley: …", check-ins, meals, medication, heart rate against the set range; none of "diagnosis", "arrhythmia", "dementia", "atrial fibrillation" | `16_daily_report` |

## Defects the run found, all fixed in the same change

1. **"Ask IRA to check in now" during quiet hours did nothing and said nothing.** The server answered
   201 and queued a question, and the check-in cycle then marked it `skipped_quiet`. The guide's own
   troubleshooting recommended that button for quiet hours. Now the server refuses with 409
   `quiet_hours` and the window (`care/checkin_cycle.py`, `care/routes.py`, `core/runtime/errors.py`),
   and the family app shows the reason. The person's quiet hours still win. Tests:
   `test_ask_now_inside_quiet_hours_is_refused_and_says_why`, with the setting off as the negative
   control, and `client.test.ts`.
2. **An acknowledged alert dropped out of every "open" list.** `GET /alerts?open_only=true` returned
   only `open` and `escalating`, so an alert with someone on the way, not yet resolved, vanished from
   the dashboard's Alerts page and home (whose "acknowledged" count was always 0). It now includes
   `acknowledged`, as the overview already did (`care/repository.py`). Test: the end-to-end journey DB
   test, step 17. With the fix reverted, the assertion fails.
3. **The dashboard never showed how a resolved alert ended.** An alert closed from the watch ("The
   person answered the fall check: OK.") showed as resolved with no reason. The alert card now shows
   the resolution line (`AlertCard.tsx`; `alertcard.test.tsx`, with a negative control).
4. **The guide itself:** the quiet-hours troubleshooting advice is corrected, and "the stack itself was
   not started for this check" is replaced by a pointer to this run.

## What this does not show

The guide was run with the deterministic stand-in conversation model (`IRA_CARE_MODEL=fake`), as the
guide's demo API does. Gemma's own words are a separate run (`docs/evidence/eval/real_model/`). No
physical watch or phone was used (J.f). The founders have not signed off the guide's wording. The
register does not require that sign-off, and none is claimed.
