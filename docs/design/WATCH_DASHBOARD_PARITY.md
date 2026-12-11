# Watch and dashboard: what each can do, and the gaps

An inventory, taken from the code on 9 December 2026, of everything the watch does and whether
the dashboard (and the family app, where it matters) shows or controls it; then the gaps, each
with a proposed fix and the task that carries it. Sources: `watch/app/src/main/java/care/ira/watch/api/CareApi.kt`
(the calls the watch makes), `supracloud-jarvis/ira/care/routes.py` (the `/devices/me` and
`/people/{id}` routes), `dashboard/src/app/people/[id]/page.tsx` (the person page's tabs) and
`mobile/src/shell/HomeTab.tsx`.

"Shown" means a carer can see it without developer tools; "controlled" means a carer can change it.

## 1. What the watch does, and where the dashboard shows it

| The watch | Server route | Dashboard | Family app |
|---|---|---|---|
| Shows a code and pairs itself when the family types it (`watchCode`, `checkWatchCode`, `pair`) | `POST /devices/pair/start`, `/pair/check`, `/pair` | Health tab: Pair a watch, the code field (`WatchCodeForm`) | Pair a watch screen |
| Reads heart rate, movement, steps, on-wrist, battery; uploads reports | `POST /devices/me/report` | Overview and Health tab: latest readings with freshness, sparklines, battery, on wrist, last sync | The watch card: battery, synced |
| Sends hourly activity estimates under consent | `POST /devices/me/activity` | Health tab: Activity trend | Not shown (consent-gated, dashboard only) |
| Pulls its settings: heart-rate range, fall thresholds, profile (pace, voice, vibration), reading interval | `GET /devices/me` | Health tab: range; Care plan: fall detection on/off, countdown, thresholds; IRA tab: profile | Settings: appearance only |
| Help button (with a location fix, late fix if needed) | `POST /devices/me/help`, `/help/location` | Alerts: the alert card, whereabouts and map link, delivery per circle member, acknowledge, resolve | Alerts: I'm on my way, arrived, resolve, call 999 |
| Fall countdown; "I'm OK" ends it; silence opens an alert | `POST /devices/me/fall`, `/fall/ok` | Alerts: the fall alert, with the countdown's outcome in its details | Alerts |
| Follows the SOS state live (received, on the way, arrived, closed) and shows who is coming | `GET /devices/me/sos`, `/sos/stream` | Alert card: acknowledgements and responder; the overview's "awaiting a response" line | Alerts |
| Asks the due check-in aloud, repeats it, takes I'm OK, Not OK, a spoken answer, or marks it missed | `GET /devices/me/checkins/due`, `POST …/repeated`, `/answer`, `/missed` | Overview: last check-in with words; Timeline: every check-in with its outcome and the person's words (with consent) | Home: the calm line (last check-in time, no answer); Person screen |
| Reminder buttons: Done, Later, Not today, with the dose confirmation | `POST …/checkins/{id}/answer` with `choice` | Visits and medication tab: doses, how confirmed; IRA tab: reminders | Home: reminders card (Done, Later) |
| A watch with no recogniser of its own sends a short recording and gets the words back, or has them answer a check-in or go to Talk (D-146; no Wear OS or phone client yet) | `POST /devices/me/listen` | The same as the answer or the talk it becomes | The same |
| Talk to IRA: speech in, sentences back, captions | `POST /devices/me/talk` | IRA tab: transcripts (with consent), what IRA remembers | Talk screen (wearer only) |
| Says a carer is coming or is here; vibrates on arrival and tells the server it was seen | `GET /devices/me` (visit), `POST /devices/me/visits/{id}/acknowledge` | Visits tab: planned, arrived, departed, handover | Next visit card; carers' Today's visits |
| Unpairs, after asking and only when nothing urgent is open | `POST /devices/me/unpair` | Health tab: the watch's status; a revoked watch disappears | Not offered |
| Takes an OS update or an administrator's instruction and reports the outcome (IRA CARE OS) | `POST /devices/me/os-update`, `/admin-instructions`, `…/outcome` | `/admin`: Device admin, every instruction with its audit trail | Not offered (operator only) |
| Shows "No connection" and keeps Help in an outbox until the connection is back | none (local) | Overview: "Last sync N min ago"; "Watches to check" on the overview when a watch is stale | The watch card: synced N min ago |

## 2. What the dashboard controls that the watch follows

| Dashboard control | Route | On the watch |
|---|---|---|
| Check in now (#252) | `POST /people/{id}/checkins/ask-now` | The question is asked within the poll interval |
| Heart-rate range, reading interval | `PUT /people/{id}/settings` | Out-of-range readings uploaded at once |
| Fall detection on/off, countdown length, thresholds | `PUT /people/{id}/settings` | Detector reconfigured on the next settings pull |
| Communication profile: pace, prompting level, voice, touch, vibration | `PUT /people/{id}/profile` | Speech rate, repeats, vibration |
| Quiet hours | `PUT /people/{id}/settings` | No question at night; Help still works |
| Reminders and medication times | `/people/{id}/reminders`, `/medications` | Asked as check-ins with reminder buttons |
| Resolve, acknowledge an alert | `/alerts/{id}/…` | The SOS screen changes state and vibrates (#251) |
| Revoke a watch | `POST /devices/{id}/revoke` | The watch returns to the pairing screen on its next call |

## 3. Gaps

| # | Gap | Who notices | Proposed fix | Task |
|---|---|---|---|---|
| G1 | The watch never tells the server that the wearer saw "Sravani is on the way" or "has arrived", so the dashboard cannot say "seen on the watch". The owner's report of 8 December ("who is coming never seen") could not be told apart from a stream that had died. | Carers, during an SOS | `POST /devices/me/sos/seen {state}` from the watch when the SOS screen draws a new state; the alert card shows "Seen on the watch 16:07" per state. Small server table or a column on the acknowledgement. | Done (feat/ira-sos-seen-on-watch): when the face draws "Help request received", "Sravani is on the way", "has arrived" or "resolved", the watch posts `POST /devices/me/sos/seen {alert_id, state}` once per alert and state (retried if it fails). The server keeps the first time in the alert's `details.seen_on_watch` (no new table); the alert card says "Seen on the watch: help request received 16:07 · on the way 16:09". No line means the watch has not said so, which may also mean it could not. |
| G2 | The watch's connection state (online, outbox size, urgent events waiting) is on the wrist but not on the dashboard, which only knows the last sync time. | Carers | Add `online_at`, `outbox_pending` to the report; show "Offline since 15:40, 1 Help request waiting" on the watch card. | Done in part (feat/ira-watch-health-report): the watch reports `outbox_pending` on every sync and the watch card says "1 urgent event waiting on the watch to be sent". Not done: `online_at` (the last sync time already says when the watch was last heard from). |
| G3 | A fall countdown in progress is invisible to the dashboard until it ends (the alert is created at the start as `asking`, but the overview and alert list filter it as not yet open). | Carers | Show "Asking after a suspected fall, N s left" on the person page and overview while the alert is `asking`. | Done (feat/ira-fall-asking-dashboard): the overview's "Needs attention now" says "IRA is asking whether they are all right after a possible fall: no answer yet, help goes out in N s" while the alert is `asking`; the person page's headline already said so. |
| G4 | The dashboard cannot start a Talk with the person or hear what the watch said during a Talk unless transcripts consent is on; and it cannot see whether Talk failed on the watch (the owner's "I didn't catch that"). | Owner, Task 3a | The watch reports recogniser failures as a device event (`POST /devices/me/report` gains `talk_last_error`); the Health tab shows "Talk last failed: microphone permission off" in plain words. | Done (feat/ira-watch-health-report): the watch reports Talk's last failure from a closed list (`talk_last_error`, `talk_last_error_at`, migration 126); the watch card says "Talk last failed at 16:05: microphone permission off". The words the person said are never sent. |
| G5 | Background sensor permission is shown ("sensor permission OFF") but the microphone permission is not, though Talk depends on it. | Owner, Task 3a | Report `microphone_permission` alongside; show both on the watch card. | Done (feat/ira-watch-health-report): `microphone_permission` is reported with every sync; the watch card says "microphone permission OFF (Talk cannot hear)". |
| G6 | The family app's settings cannot change the person's profile (pace, vibration), only appearance; family must use the dashboard. | Family | Decide whether family may edit the profile (today it is a carer's setting). If yes, add the profile form to the person screen. | Decision for the owner; not scheduled |
| G7 | The Not OK answer (#251) reaches the dashboard as the answer's words; the overview does not single it out. | Carers | The overview's attention list gains "said they are not OK at 16:05" for a `wellbeing` answer read as not well with no help wanted. | Done (feat/ira-not-ok-overview): the overview's attention list says "said they are not OK at 16:05" when the latest answer in the last day said so; a later answer clears it. Found on the way: the server read the watch's Not OK words ("I am not OK, but I do not need help.") as "asked for help"; it now records "Said they are not OK and do not want help." The safety question's reader is unchanged (a "not OK" there is still help). |
| G8 | The watch shows its activity estimate line; the dashboard shows the trend but not today's line in the same words. | Nobody has asked | Leave as is. | None |
| G9 | SpO2 and skin temperature are in the readings vocabulary (dashboard words) but no watch sends them yet. | Task F | Task F adds SpO2 behind a build flag; the dashboard already names it. | Task F |
| G10 | "Hey IRA" has no setting anywhere yet. | Task E | Opt-in setting on the watch, off by default, mirrored on the dashboard profile as "Wake word: off". | Task E |

## 4. What is deliberately not mirrored

- The watch does not show alerts for other people, the circle, visits other than the next one, or
  medication lists: it shows the one thing that matters now (docs/design/UI.md).
- The dashboard does not show the watch's speech captions live: transcripts are consent-gated and
  shown after the fact.
- Help is never cancelled from the wrist or from the family app; only a carer resolves an alert.
