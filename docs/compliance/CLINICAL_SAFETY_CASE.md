# IRA CARE: clinical safety case report and hazard log (DCB0129 structure)

**DRAFT FOR REVIEW BY A QUALIFIED PERSON.** Written by the build to the structure of DCB0129
(Clinical Risk Management: its Application in the Manufacture of Health IT Systems). No
Clinical Safety Officer has reviewed it; no clinical risk management system is in place; it
claims no compliance. Its value is that every hazard is tied to the code that mitigates it
and the test that proves the mitigation, so a reviewer can check rather than trust.

## 1. System definition

See `INTENDED_PURPOSE.md`. Components: the watch app (Kotlin, Wear OS), the server and
worker (Python), the family app (React Native) and the dashboard (Next.js); the data model
in `supracloud-jarvis/postgres/099` to `105`.

## 2. Clinical risk management system

Not established. This document proposes the hazard log below as the starting point; the
operator appoints a Clinical Safety Officer who owns it from then on.

## 3. Risk acceptability

Proposed scale: likelihood (rare, unlikely, possible, likely) and severity (minor, significant,
considerable, major, catastrophic) as DCB0129 defines; the reviewer sets the acceptance
line. Initial ratings below are the build's estimate and are marked as such.

## 4. Hazard log

Each row: the hazard, its cause, the harm, the controls in the product, where the control
lives, the test that proves it, and the residual risk as estimated by the build. Every file and
test named in the Code and Tests columns is checked to exist by
`supracloud-jarvis/ira/tests/readiness/test_hazard_log_traceability.py`.

| # | Hazard | Cause | Harm | Controls in the product | Code | Tests proving the control | Residual (estimate) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| H1 | A person in trouble is not noticed | No question asked; the watch off, flat or out of signal; quiet hours | Delayed help | Check-ins every 15 to 20 minutes outside quiet hours; "IRA is offline" is an urgent alert to family and staff when nothing is heard from the watch for 10 minutes (per person, D-154), noted "back online" when it returns and closed by a person; a warning notice at 30 % battery and an urgent alert at 15 %, neither while charging; a notice when the watch says it has no network or no SIM for 30 minutes; several watches in one home going quiet together is one urgent alert for the workspace; a notice when the watch is off the wrist; "no movement by wake time" morning check; off-wrist at night is a notice; the watch keeps an offline queue and retries; an all-day inactivity rule (D-155): no movement for `inactivity_alert_minutes` (180 by day, the count starting when quiet hours end; off at night unless `night_inactivity_alert_minutes` is set) while the watch is on the wrist and has synced is an urgent alert that escalates at once, a silent watch being left to the offline and no-sync rules | `care/checkin_cycle.py`, `care/monitoring.py`, `care/escalation.py::evaluate_fleet`, `watch/.../OfflineQueue.kt`, `care/monitoring.py::evaluate_inactivity`, `care/escalation.py::evaluate_person` | `tests/tenancy/test_care_checkins_db.py`, `test_care_offline_alerts_db.py`, `test_care_monitoring_rules.py`, `test_care_continuous_db.py::test_the_morning_check_runs_when_nothing_has_moved_by_wake_time`, `test_care_escalation_db.py`, `watch/.../OfflineQueueTest.kt`, `tests/care/test_care_inactivity_rules.py`, `tests/tenancy/test_care_inactivity_db.py::test_still_for_three_hours_by_day_is_one_urgent_alert_told_to_the_circle_at_once`, `test_care_inactivity_db.py::test_at_night_the_rule_is_off_by_default_and_a_carer_can_turn_it_on` | Possible/considerable: a watch that is off cannot notice; the product says so (DEVICE_SETUP, store text) |
| H2 | A person does not answer and is not moving, and nobody is told | The sensor check or the escalation fails | Delayed help | After a miss the watch syncs a snapshot; the pass opens an SOS when movement is at or below the floor; tiers 1, 2, 3 with retries and acknowledgement; the last tier says "call 999 now"; the inactivity rule (D-155) needs no missed check-in at all: a person still for longer than their setting while the watch is in touch is an urgent alert between check-ins and inside quiet hours when the carer turns the night setting on; one open at a time, and a period a carer resolved is not raised again until a whole new window has passed | `care/monitoring.py::evaluate_missed_checkin`, `care/escalation.py`, `care/monitoring.py::evaluate_inactivity` | `test_care_escalation_db.py`, `scripts/simulate_patient.py` (stops-answering), `scripts/soak_24h.py` (20 of 20 silent people escalated), `tests/tenancy/test_care_inactivity_db.py::test_a_silent_watch_is_the_silence_rules_business_not_an_inactive_person`, `test_care_inactivity_db.py::test_a_period_a_carer_dealt_with_is_not_raised_again_at_once` | Unlikely/major |
| H3 | A heart rate outside the carer's range is missed or acted on wrongly | One noisy reading; a range nobody set | Delayed help, or alarm fatigue | Readings checked on arrival; two in a row over two minutes; no built-in range; "ask first" before an SOS; the server keeps the deadline; a pilot build can lock the rule off until the adviser rules (`IRA_CARE_HEART_RATE_RULE=locked`, D-148) | `care/continuous.py`, `care/askfirst.py`, `care/repository.py::evaluate_arrivals` | `tests/care/test_care_continuous_rules.py` (and the lock), `test_care_continuous_db.py` (asks first, silence becomes an SOS, I'm OK resolves) | Possible/significant: the range is the carer's judgement |
| H4 | A fall is not detected, or detected when there was none | The heuristic's limits; the watch off the wrist; a fall detected while an earlier alarm's countdown runs | Delayed help; alarm fatigue | Impact then stillness; off-wrist suppresses; a 30 s countdown that asks first; the server's own deadline; a per-person off switch; the maker's own detection recommended as a second layer; accuracy stated as unmeasured; a detection during a countdown is never dropped: the same impact is absorbed, a separate one is attached to the incident without moving its deadline, and an "I'm OK" given after it asks again with a fresh countdown (D-092); at most one fall SOS per person, events keyed by incident and sent in order; "I'm OK" is not silent (D-155): the circle gets a `fall_answered_ok` notice once ("possible fall at HH:MM; answered that they are OK; please check on them later") and a follow-up safety question ("are you still OK after your fall earlier?") is asked `fall_follow_up_minutes` later (10), kept through quiet hours and a carer's "ask now", with the server's own deadline whether or not the watch collects it: OK resolves, an unclear answer keeps the deadline, silence or Help is an SOS; a hard knock while the watch is off the wrist is a `watch_knock` notice that the watch may be damaged, never a fall; the false-alarm rate (false-alarm outcomes and acknowledgements over resolved suspected falls, 30 days) is on the person's status and counted per watch on the operator's fleet page so alarm fatigue can be measured | `watch/.../FallDetector.kt`, `FallCountdown.kt`, `watch/.../FallOutbox.kt`, `watch/.../Outbox.kt`, `care/falls.py`, `care/repository.py::fall_false_alarm_rate`, `care/operator.py` | `FallDetectorTest.kt` (synthetic set, counts in STATUS.md), `FallCountdownTest.kt`, `FallCountdownOverlapTest.kt`, `FallCountdownIncidentTest.kt`, `test_care_fall_db.py`, `test_care_fall_overlap_db.py`, `tests/tenancy/test_care_fall_follow_up_db.py::test_im_ok_after_a_fall_tells_the_circle_exactly_once_and_schedules_the_follow_up`, `test_care_fall_follow_up_db.py::test_silence_or_an_unclear_answer_on_the_follow_up_escalates_to_an_sos`, `test_care_fall_follow_up_db.py::test_a_hard_knock_off_the_wrist_is_a_watch_notice_and_never_a_fall`, `test_care_fall_follow_up_db.py::test_the_false_alarm_rate_counts_outcomes_over_thirty_days`, `test_operator_console_db.py::test_the_fleet_counts_falls_and_false_alarms_per_watch_as_numbers_only`; cross-dataset test of the shipped pipeline on WEDA-FALL, `docs/ai/fall/CROSS_DATASET_WEDA.md` | Possible/considerable: real-world accuracy unmeasured; the product says so. On WEDA-FALL (26 November 2026, another wrist device, nothing retuned): 326 of 350 young volunteers' mattress falls caught; in 20 of the 24 misses an earlier alarm's countdown was running and the fall's own detection was dropped, which D-092 fixes (synthetic regression tests; the WEDA-FALL figures predate the fix and are not re-run until its licence is confirmed); older adults' everyday hand impacts raised the countdown in about a third of table-hit and clapping recordings (alarm fatigue), still open, analysed below for the clinical reviewer with no threshold changed |
| H5 | The system stops silently | The worker dies; the database or Redis is down; nobody has the dashboard open | Nobody is told that nobody is being told | Heartbeats per pass; `/health/jobs`; the dashboard's "monitoring paused" banner; a watchdog that runs every minute in the worker and in the API process with no browser open (D-154) and pages on call through a provider interface (log-only until a pager is configured) and by text when an operations phone is set, never to an invented number; the throttle is in the database so a restart does not page again; the API counts its own 5xx responses and pages above a threshold; container health checks and restarts | `care/ops.py`, `care/providers.py`, `care/server.py`, `deploy/docker-compose.yml` | `test_care_continuous_db.py::test_the_operations_check_notices_when_the_jobs_stop`, `test_care_watchdog_db.py`, `test_care_watchdog_rules.py`, `test_care_oncall_providers.py`, `dashboard topbar.test.tsx` | Unlikely/significant |
| H6 | Responders go to the wrong place | No location; a stale fix; a guess | Delayed help | Location sent once at the SOS; "unavailable" said plainly; at-home decided from the carer's coordinates with the fix's accuracy; the address in every message | `care/location.py` | `tests/care/test_care_location_rules.py`, `test_care_location_db.py` | Unlikely/significant |
| H7 | The companion gives medical advice or a diagnosis | A language model reply | Wrong action by the person | Every reply through a guard (no diagnosis words, no advice, bounded); a reply that tells the person what they have is refused: any "you have" followed by a health word, any hedged or inferred one ("you may have", "sounds like you have", "I think you've got") unless what follows is plainly social, and any plain "you have" not in a wish, a question or a plainly social sentence (round 7: "I hope you have a peaceful evening" now passes; hedged diagnoses the earlier rule let through, such as "you may have a urine infection", are now refused); advice requests answered with a refusal that offers the carer; templates as fallback; the keyword rules' safety signals can never be downgraded by the model | `care/conversation.py::guard`, `care/conversation.py::_tells_them_what_they_have`, `merge` | `tests/care/test_care_conversation_rules.py`, `tests/care/test_care_advice_guard_corpus.py` (labelled corpus: 44 must-refuse, 33 must-allow, 4 harmless sentences refused by design), `test_care_conversation_db.py` | Unlikely/significant: open-ended language; a health word missing from the list is still refused unless the sentence is social in shape |
| H8 | A call for help in words is missed | Keyword rules miss a phrasing | Delayed help | "help", "can't get up", "I fell", "chest pain", "can't breathe" and others go straight to ask-first; the model reading adds to, never removes from, the rules | `care/checkins.py::_HELP`, `care/conversation.py::RED_FLAGS` | `test_care_checkin_rules.py`, `test_care_conversation_rules.py::test_red_flag_phrases_go_straight_to_help` | Possible/significant: phrasing is open-ended |
| H9 | Emergency services are dialled wrongly, or nobody calls them | A misconfigured number; reliance on the system | Wasted response; delayed help | The providers refuse emergency numbers outright; the last tier shows "call 999 now" to people and the family app offers the dialler as the person's own action | `care/providers.py` | `test_care_monitoring_rules.py::test_the_system_never_dials_the_emergency_services`, `mobile model.test.ts` | Rare/major |
| H10 | The wrong people see the person's words or health data, or a watch monitors someone who did not agree | A bug in consent or isolation; a watch paired without asking | Loss of privacy, distress, monitoring against the person's wishes | Consent per role; a `monitoring` consent, with who in law gave it, required before a watch is registered, claimed or paired and before a paused person is set back to active (D-157); withdrawing it pauses monitoring at the next pass and tells the circle; "who can see" in plain words with remove and withdraw behind a confirmation, each written to the access log; forced row-level security; workspace roles; access notes sealed and shown only to tier 1 and 2 while an alert is open; every read logged | `care/consent.py`, `care/authz.py`, `care/accessnotes.py`, `care/audit.py`, `care/repository.py` (`_require_activation_allowed`, `access_summary`), `care/escalation.py` (`pause_without_consent`) | `test_care_isolation_rls.py`, `test_3c06_seventeen_tables.py`, `test_care_api_db.py`, `test_care_location_db.py`, `test_care_audit_coverage.py`, `test_care_consent_activation_db.py`, `test_care_consent.py`, `who_can_see.test.tsx`, `person_consent.test.tsx` | Unlikely/significant |
| H11 | An alert is acknowledged by nobody and forgotten | Tier 3 reached; no monitoring centre; a tier whose numbers are all dead | Delayed help | Tier 3 repeats tiers 1 and 2 and shows "call 999 now"; the alert stays open on every screen until resolved; each tier waits its own time (D-156) and a tier whose every message reached a confirmed failure, or went to a flagged contact, is moved on at once with the reason written on the alert; contacts are proved to work by a code or a test message they confirm, and three failures in a row flag them (R26) | `care/escalation.py`, `care/contacts.py` | `test_care_escalation_db.py`, `test_care_escalation_timing_db.py::test_an_alert_nobody_acknowledges_is_still_escalating_and_repeating_after_an_hour`, `test_care_escalation_timing_db.py::test_a_tier_whose_every_message_failed_is_moved_on_before_the_wait_ends`, `test_care_contacts_db.py::test_three_failures_in_a_row_flag_the_contact_and_a_delivery_clears_it` | Possible/considerable: depends on the circle; no monitoring centre is contracted |
| H12 | Summaries or reports contain the person's words or a judgement | A model summary that quotes or diagnoses | Distress; wrong action | Summaries never quote (a quote check drops the model's summary); no diagnosis words anywhere; reports describe against the carer's range | `care/conversation.py::_quotes_the_person`, `care/reports.py` | `test_care_conversation_rules.py`, `test_care_reports_rules.py` | Unlikely/minor |
| H13 | A restored backup is wrong or empty | A bad passphrase; a damaged file | Loss of history | The restore refuses before touching the database; CI restores every pull request and compares counts | `deploy/restore.sh` | CI step "Backup and restore round trip" | Rare/significant |
| H14 | A medication dose is recorded as taken when it was not, or the wrong dose is recorded | A negated or unclear answer; a model that says "taken" to everything; two medicines with similar names | Missed or doubled medication | A conservative reader decides; the model can add doubt, never a "taken"; a dose is written only for the exact dose the question was bound to, with who and when | `care/checkins.py`, `care/conversation.py::merge`, `care/checkin_cycle.py` | `tests/care/test_care_safety_answers.py`, `test_care_safety_answers_db.py::test_no_dose_is_written_from_an_unclear_or_negative_answer_even_when_the_model_says_yes`, `test_care_safety_answers_db.py::test_a_bound_question_writes_exactly_its_own_dose_even_among_similar_names` | Unlikely/considerable (REMEDIATION A1 to A3) |
| H15 | A doubtful or negative answer ends a help check as "OK" | "Not really", "I don't know", empty speech treated as the OK button | Delayed help | Only a clear OK resolves; anything else keeps the deadline; on the watch, a negative, a doubt or trouble never ends the fall countdown | `care/askfirst.py`, `care/checkin_cycle.py`, `watch/.../FallCountdown.kt` | `test_care_safety_answers_db.py::test_a_negative_or_unclear_answer_never_resolves_the_safety_check`, `test_care_safety_answers_db.py::test_empty_speech_recognition_is_not_the_ok_button`, `FallCountdownTest.kt` | Unlikely/major (REMEDIATION A4) |
| H16 | An alert message is lost, sent twice, or shown as delivered when it was not | A worker crash between deciding and sending; two workers; an unsigned or early provider callback; a phone that blocks notifications | Delayed help; false reassurance | A durable outbox; one send per message across workers; states only move forward and say "accepted" until the provider reports delivery; callbacks refused unless signed; the family phone shows "delivered" only when the push service reported it, "not delivered" and why otherwise, and says on its home screen when alerts cannot reach it (D-156) | `care/escalation.py`, `care/delivery.py`, `care/repository.py`, `mobile/src/model/alerts.ts` | `test_care_delivery_db.py::test_two_workers_at_once_send_each_message_exactly_once`, `test_care_delivery_db.py::test_a_queued_message_survives_a_crash_before_it_is_sent`, `test_care_delivery_db.py::test_a_callback_that_is_not_ours_or_not_signed_changes_nothing`, `test_care_alert_delivery_to_phone_db.py::test_the_alert_list_says_whether_the_alert_reached_this_phone`, `test_care_alert_delivery_to_phone_db.py::test_a_phone_the_service_could_not_reach_is_told_not_delivered` | Unlikely/significant: live delivery through a real provider untested (REMEDIATION A2) |
| H17 | A person's words or health details leak into logs or the assistant's general memory | Message bodies logged; check-in answers written as memory notes | Loss of privacy | The log-only provider never logs a message; check-in answers are kept only in the check-in record; migration 115 purged earlier notes | `care/providers.py`, `care/checkin_cycle.py` | `test_care_safety_answers.py::test_the_log_only_provider_never_logs_the_message`, `test_care_memory_db.py::test_an_answered_check_in_writes_nothing_to_the_general_memory_store` | Unlikely/significant (REMEDIATION A5, F2) |
| H18 | The watch stores sensitive data unencrypted, or loses a Help request, when its key fails | A Keystore failure on the device | Loss of privacy; delayed help | No plain-text fallback for sensitive data; a Help event is still queued, stripped of location and words; readings held in memory | `watch/.../SecureFiles.kt`, `watch/.../Outbox.kt`, `watch/.../OfflineQueue.kt` | `DegradedStorageTest.kt` | Unlikely/significant: a genuinely broken Keystore untested on a device (REMEDIATION D9) |
| H19 | Demonstration pages, or a demonstration model, reach people in production | Demo routes in a production build; a model trained on data whose rights are unconfirmed in any build | Confusion with real alerts; unlicensed use | Demo, presenter and simulator pages answer 404 unless the build opts in; the SisFall-trained fall model is in no build of any kind, and the watch refuses any fall model but the reviewed v3 (D-077, D-082) | `dashboard/src/middleware.ts`, `dashboard/src/lib/demoPages.ts` | `demo_pages.test.ts`, `FallModelReleaseTest.kt`, `test_dataset_register.py` | Rare/significant (REMEDIATION B6, F3) |
| H20 | A screen says "All well" when the system cannot vouch for it | Monitoring paused, messages failing, a stale page, or a watch offline | False reassurance; delayed help | The overview's person cards say "Needs a look" (a stale watch or a reason to look) or "Cannot confirm" (monitoring paused, messages not getting out, the overview or health check not loaded) instead of "All well" (found and fixed in the usability audit, 11 December 2026; `docs/evaluation/USABILITY_AUDIT_2026-12-11.md`); the person page says "Cannot confirm all is well" with the reason when monitoring is paused, alert messages are queued too long or failed in the last hour, or the page could not refresh; an unknown health counts as not vouched for; both watch faces say "No connection" instead of "All well" when offline; Help, a fall and a question still come first | `care/ops.py::delivery_health`, `dashboard/src/lib/view.ts`, `dashboard/src/app/page.tsx`, `dashboard/src/lib/face.ts`, `watch/.../FaceText.kt` | `test_care_delivery_db.py::test_ops_says_when_alert_messages_are_not_getting_out`, `view.test.ts`, `face.test.ts`, `person_live.test.tsx`, `overview_never_all_well.test.tsx`, `FaceTextTest.kt` | Unlikely/significant (REMEDIATION F4) |
| H21 | A low-impact fall is not detected, or an ordinary movement around bed raises the fall countdown | Soft falls (onto the knees, down a wall, out of bed) stay under the model's candidate level; a lower level makes lying down on or getting up from a bed look like a fall | A missed fall: delayed help. A false countdown at night: a disturbed person, or family told if it is not cancelled | The model's candidate level 1.6 g and threshold 0.9 (D-115): 1,563 of 1,722 simulated falls on held-out data, none lost against the previous setting; the countdown asks first and is cancellable | `watch/app/src/main/assets/fall_model.json`, `watch/app/src/main/java/care/ira/watch/sensors/RecoveringFallDetector.kt` | `watch/app/src/test/java/care/ira/watch/sensors/RecoveringFallDetectorTest.kt` | Medium: falls of older people at home are not measured; the bed-time countdown rate (Erciyes: 25 of 87 lying-down recordings) is for the clinical safety officer to review (I.j) |
| H22 | An emergency said in words the rules do not know gets no help | Keyword rules match wording; on fresh hold-out sets they caught 2 of 12 emergencies said in new words | Delayed help | The rules stay the floor; the talk red-flag head (D-114) caught 10 of 12 on a fresh set, off by default; the model reads every reply; the Help button is always on the watch | `supracloud-jarvis/ira/care/conversation.py`, `supracloud-jarvis/ira/care/classifier.py` | `supracloud-jarvis/ira/tests/care/test_care_talk_redflag_head.py` | High until the clinical safety officer decides on the head (about 12 % of ordinary talk would get an ask-first question) |
| H23 | A misheard yes: the server's recogniser turns an answer to a medication question into "yes" when the person said something else | The server-side speech route (D-146) for a watch with no recogniser of its own; a recogniser's error, noise, a quiet or unclear voice | A dose recorded as taken that was not | The words go through the same rules as typed words, which are conservative: only an unambiguous confirmation is a dose taken, doubt or a negative anywhere wins, silence or nothing recognised is no answer at all and the check-in stays open; the carer sees the words under the transcript consent; the recogniser is the measured one (docs/ai/speech/RESULTS.md: 4.16 % word error rate on read speech, 6.93 % on speakers of 60 and over) | `care/listen.py`, `care/routes.py`, `care/checkins.py` | `test_care_listen.py` (a spoken yes takes the same path and arguments as typed words; silence is no answer; the rules on the words), `test_care_safety_answers_db.py` | Unlikely/moderate: no recogniser is perfect, and a wrongly recorded dose is a known limit of self-report; the pilot should compare recorded doses with the carer's count |
| H24 | A misheard OK: the server's recogniser turns an answer to "are you OK?" into a clear OK and a help check is closed | The same route; a misheard word, or "OK" heard in a longer sentence | Help not sent when it was needed | Only a short, unambiguous positive with no sign of trouble anywhere ends the check; "yes, but I cannot get up" is help; any negative, pain or distress word, from the rules, the model or the classifier, is help and none can be outvoted; nothing heard keeps the check open until its deadline opens the alert; the Help button and the fall countdown do not pass through recognition at all | `care/listen.py`, `care/checkin_cycle.py` (`_safety_outcome`), `care/checkins.py` (`read_safety_answer`) | `test_care_listen.py`, `test_care_safety_answers_db.py` | Unlikely/significant: a misheard clear OK needs a short, confident, trouble-free recognition of the wrong words; the route is off unless the operator switches it on |

### H4 in detail: the countdown overlap (fixed) and hand-impact false alarms (open)

**The countdown overlap (D-092, fixed 26 November 2026).** Before the fix the watch ignored any
fall detection while a countdown ran, and the server refused a second fall start. On WEDA-FALL
that lost 20 of 24 missed falls: a movement 1.4 to 5.2 s before the fall raised the countdown, and
the fall's own detection (model probability 0.996 to 1.000) was dropped. Had the person answered
"I'm OK" to the first prompt, the fall would have had no countdown and no escalation. Now:

| Situation | What happens |
| --- | --- |
| The same impact detected twice (within 1.5 s) | Counted on the incident; nothing else |
| A separate detection while nobody has answered | Attached to the incident (the server records it); the wrist asks again; the deadline stays where it was, and with no answer help is asked for then |
| "I'm OK" after a separate detection | The first incident is reported OK; the person is asked again at once, with a fresh countdown |
| An unclear answer ("maybe", "not sure", "yes but I can't stand") | Nothing cancelled; the deadline stands |
| Help | The SOS at once |
| Offline, retries, two drains, concurrent requests | Events keyed by incident, sent in order, held once; at most one fall SOS per person on the server |

Shown on synthetic signals and requests only (no dataset): `FallCountdownOverlapTest.kt` replays
a 2.3 g stumble followed 3 s later by a 4.8 g fall through the shipped detector logic with a fake
model, taps "I'm OK" seven seconds after the fall, and checks the fall is asked about again and
escalates when that second question goes unanswered; it fails on the code before the fix. The
server tests (`test_care_fall_overlap_db.py`) all fail on the server before the fix.

**Hand-impact false alarms (open; analysis only, nothing changed).** On WEDA-FALL, older adults'
recordings raised the countdown on 25 of 157 (52.9 per hour of those dense recordings, all from
the model path), most of them hitting a table (11 of 31 recordings) and clapping (10 of 32). From
the code:

- The rule path cannot raise these on its own: it needs 20 s of stillness after the impact, and
  a person who hits a table or claps goes on moving. Every one of those alarms came from the model
  path (rule (a): 0 alarms on those recordings).
- On the model path a candidate is any sample at or above 2.0 g. The only gate after it is the
  model's score of the 4 s window around the peak (2 s after it). Nothing else is checked: not a
  low-g phase before the impact, not a change of wrist orientation, not stillness after it. A
  sharp hand impact reaches 4 to 6 g at the wrist, as a fall does.
- The model was trained on randomly rotated windows of BITS-2 and UCI HAR, which contain no table
  hits or clapping. It sees only 2 s after the peak.
- A clapping bout is several candidates in a row. Before D-092 the countdown swallowed the later
  ones. After D-092 they are attached to the same incident, so a person who answers "I'm OK" while
  still clapping is asked once more. On synthetic signals, with a model that flags every window
  (the worst case), an 8 s bout of claps gives three model decisions: one countdown, two
  attached; at most one more question per OK.

Synthetic signals (made up for this analysis, no dataset; worst-case model) show the features
that separate a fall from a hand impact in principle, not how well they would work on people:

| Synthetic signal | Lowest magnitude in the second before the impact | Wrist orientation change, before vs 1 to 3 s after | Samples at or above 2 g |
| --- | --- | --- | --- |
| One table hit | 0.95 g | 1° | 2 |
| Three table hits | 0.94 g | 0° | 5 |
| Clapping, 8 s at 2 per second | 0.93 g | 4° | 16 |
| Clapping, 8 s at 4 per second | 0.94 g | 6° | 32 |
| A fall (free fall, 4.5 g impact, lying) | 0.25 g | 90° | 2 |

Candidate mitigations for the clinical reviewer, all to be measured before any is adopted, none
implemented, and none a threshold change:

1. **Post-impact orientation and stillness, as the rules already use.** Confirm a model alarm only
   when the wrist's gravity direction has changed, or the person has stayed fairly still for a
   few seconds after the impact (the rule detector's stillness test over a shorter window). Risk:
   falls where the person moves straight away, which the model path exists to catch.
2. **Multi-window confirmation.** Score two or three windows shifted by 0.5 to 1 s around the
   peak and require agreement. Risk: a slower alarm and some lost falls; needs a held-out
   evaluation on licensed data.
3. **A pre-impact low-g phase as supporting evidence.** Most falls from standing show a short free
   fall; a hand impact does not. Risk: falls from sitting or a slump show little free fall.
4. **Repetition.** Several impacts at or above 2 g within a few seconds with the wrist upright
   (clapping) as evidence against a fall. Risk: a fall after a stumble also has two impacts, which
   is exactly the case D-092 fixed.
5. **Better training data.** Older adults' hand impacts as negatives, from a dataset whose licence
   allows it. WEDA-FALL is not used for this until its licence is confirmed.

Each needs a decision on how many missed falls are acceptable for fewer false alarms. That is the
clinical reviewer's and the owner's decision, not a retune on a test set. Until then the
countdown, which asks first, is the control for false alarms.

**Help-button answer corrected (D-124, 2 December 2026).** The rule answer to "what does the Help button do?"
claimed delivery ("I tell … straight away", "just tell me, and I'll get help"). It now says a request is sent and
that the screen shows whether it was received or is waiting to send, and that saying "help" sends one too. No
delivery is promised before it is confirmed. Tests: `supracloud-jarvis/ira/tests/care/test_care_round10_rules.py`.
For the clinical safety officer's review with the rest of the hazard log.

## 5. Test evidence

The suites named above ran green locally at the end of each phase and in CI for every
merged phase (`docs/progress/STATUS.md` has the counts). What the tests cannot show: real
devices, real people, real networks. Those are listed as needing the owner.

## 6. Residual hazards summary

The hazards that depend on the physical world (H1, H4, H8, H11) remain possible, and are
disclosed in the product's own words. The reviewer decides whether the disclosure is
sufficient and what evidence a pilot must gather before anyone relies on the service.

## 7. Recommendation

Not for clinical reliance until a Clinical Safety Officer has reviewed this log, a pilot
with real devices has measured H1 and H4, and the MHRA questions have been answered.
