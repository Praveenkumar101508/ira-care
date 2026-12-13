# IRA CARE: safety report (Phase 4 of the safety and risk audit)

**Date:** 12 December 2026. **Author:** Sravani Perni. **Baseline:** the audit of 11 December 2026
(`docs/safety/RISK_AUDIT.md`, `main` at `d77b4c3`). **Scope:** the forty-seven risks R1 to R47, the
fixes of Phase 3, and the ten end-to-end scenarios of Phase 4.

The standard has not moved: a risk is **Handled** only where code exists and a named test proves
it. This report says, for every risk, what its status was at the audit and what it is now, which
pull request changed it, and which test proves the change. Every pull request named here was merged
to `main` by 13 December 2026; a fix on `main` is still on no watch and in no deployment until one is
built and installed. Where only a physical watch, a person or a founder can settle a risk, the report says that
too, with the exact steps.

## 1. The ten scenarios

`supracloud-jarvis/ira/tests/tenancy/test_care_safety_scenarios_db.py` runs every scenario against
a real PostgreSQL 16 with forced row-level security and the log-only message providers (nothing is
sent anywhere). Each scenario drives the public routes a watch, a family phone or a care manager
would use, then runs the monitoring and escalation passes at chosen times, and checks the record:
which alerts opened, who was told by which channel, what was written to the access log, and that
no emergency number was ever dialled by the software. The ten pass together (12 December 2026,
local run; CI runs them in the `Backend database tests` job and, since D-165, in the `Safety tests`
job).

| # | Scenario | Test | What it proves | Risks |
|---|---|---|---|---|
| 1 | A fall; nobody answers | `test_1_a_fall_nobody_answers_reaches_the_family_then_the_care_home_then_the_monitoring_centre` | Inside the countdown nobody is told; past the server's own deadline the SOS opens and the family and the carer are told by text and the phone rings; the care home is told only after the family's wait; the monitoring centre at tier 3, when the family app shows "call 999 now". The software itself never dials 999 and the texts diagnose nothing. | R20, R21, R24, R44 |
| 2 | A fall; "I'm fine" | `test_2_a_fall_answered_im_fine_is_written_down_and_the_family_is_told_once` | The fall is resolved as `answered_ok` and kept; the circle gets exactly one "says they are OK" text and no call, and five minutes on nothing more; no SOS is open; a follow-up safety question is scheduled. | R23, R22 |
| 3 | An accidental SOS | `test_3_an_accidental_sos_is_cancelled_on_the_wrist_or_closed_by_the_family_as_a_false_alarm` | "I'm OK" during the countdown opens no SOS; the ten-minute follow-up question is asked once more and an OK ends it. Help pressed by mistake is told to the family, closed as a false alarm, and the chain sends nothing more at 6, 12 and 30 minutes. | R10 (closing side), R22, R25 |
| 4 | The conversation model is down during a fall | `test_4_the_model_down_during_a_fall_leaves_the_chain_untouched_and_questions_come_from_templates` | With the model broken, the fall still promotes and the family is still told on time; a check-in question still reaches the watch, from a template (`question_source = template`), and its answer is read by the keyword rules. | R3 |
| 5 | No data on the phone during an SOS | `test_5_no_data_on_the_phone_during_an_sos_the_texts_and_calls_go_out_beside_the_push` | After a Help press the family is told by push, text and voice call in the same tier; the push has no receipt (the phone has no data) and the text and the call do not wait for it; the carer without the app is reached by text; the chain still goes on to the care home and the centre. | R16 (family side), R24, R27 |
| 6 | The battery dies | `test_6_the_battery_dies_warning_then_alert_then_the_watch_goes_offline_and_staff_are_told` | 29 % raises the warning and 14 % the alert, once each (40 % and 6 % add nothing); the family hears by text. Eleven minutes of silence after that is one urgent offline alert, not one a minute, and the care home is told after the family's wait. | R8, R1, R18 |
| 7 | The watch is taken off | `test_7_the_watch_taken_off_is_a_removal_notice_after_the_set_minutes` | Ten minutes off the wrist is nothing; past the set thirty it is one removal notice, a text to the family and no call, in words that diagnose nothing; a later pass does not raise it again. | R11 (server side) |
| 8 | A bad update | `test_8_a_bad_update_watches_on_the_new_version_go_quiet_and_the_view_says_stop_then_clears` | Watches that first report a new version and then go quiet within the window raise `new_version_silent_watches` above the threshold; the operator's view says stop; a watch that speaks clears it. The rollout itself is the Play Console's (section 4). | R2 |
| 9 | Family A opens resident B | `test_9_family_a_opening_resident_b_is_refused_everywhere_and_every_refusal_is_on_b_s_log` | Five routes tried by a member outside B's circle (status, vitals, an alert, transcripts, closing an alert) all answer "not found"; B is not even listed; every refusal is on B's access log naming who asked and which route; B's alert is untouched by the attempt to close it. | R35, R39 |
| 10 | A medication reminder across the clock change | `test_10_a_medication_due_in_the_clock_change_hour_is_asked_once_in_autumn_and_in_spring` | A dose due in the repeated autumn hour is asked once, not twice; a dose due in the missing spring hour is asked once at the next real minute; no double dose is ever written. | R6 |

What the scenarios do not prove: anything on a watch, a phone network, a loudspeaker or a real
provider (section 4). The providers are the log-only ones; a message that "went out" went into a
list the test reads.

## 2. Before and after, R1 to R47

Status words are those of `docs/safety/RISK_AUDIT.md` section 1. "PR" names the pull request that
changed the status; **merged** means on `main` (every one named here was merged by 13 December
2026). The pull requests are 312 (D-159), 313
(D-160), 314 (D-161), 315 (D-162), 316 (D-163), 317 (D-164), 318 (D-165) and 319 (D-166); the merge
order is that of the numbers, because each later migration follows the earlier one. Praveen's watch-side
work followed: 327 (D-168, the watch's reports) and 328 (D-169, the Help button's confirm step and test);
a row names them as merged only once they are. The Proof column names the test that fails without the fix.

### Critical

| ID | Risk | At the audit | Now | Changed by | Proof |
|---|---|---|---|---|---|
| R1 | App crashes or freezes and nobody knows | Partly handled | Partly handled | D-154 (PR 306, merged); D-168 (PR 327) | `tests/tenancy/test_care_offline_alerts_db.py`, `tests/tenancy/test_care_watchdog_db.py`; scenario 6. Watch side (D-168): the last crash (time and exception class only) and whether the battery saver may stop IRA reach the watch card: `tests/tenancy/test_care_watch_reports_db.py`, watch `CrashRecorderTest`, `DeviceReportFieldsTest`. Gap: 24 h background survival needs a watch (section 4). |
| R2 | A bad update breaks every watch at once | Partly handled | Partly handled (code) | D-165 (PR 318, merged) | `tests/tenancy/test_care_release_health_db.py` (4), `tests/care/test_care_release_health.py` (7); scenario 8. Gap: the staged rollout and the drill are the founder's. |
| R5 | AI misses "help" or distress | Partly handled | Partly handled | D-160 (PR 313, merged) | `tests/care/test_care_talk_unclear_rules.py`, `tests/care/test_care_round13_rules.py`, `tests/tenancy/test_care_safety_answers_db.py`, watch `TalkHelpTest`. Gap: recogniser accuracy in a room needs a watch. |
| R8 | Battery dies and nobody notices | Partly handled | Handled (code) | D-154 (PR 306, merged); D-168 (PR 327) | `test_care_offline_alerts_db.py::test_battery_31_29_14_raises_the_warning_then_the_alert_once_each`; scenario 6; the watch now says whether it is charging (watch `DeviceReportFieldsTest`). Gap: the real drain curve needs a watch. |
| R16 | No 4G signal when help is needed | Partly handled | Partly handled | D-170 (PR 329) | Scenario 5 proves the family side (text and call beside push). The watch hands Help or a fall start still undelivered after `fallback_after_s` (120 s) to a fallback channel: `platform/FallbackChannelTest.kt` (9), `tests/tenancy/test_care_watch_fallback_db.py` (3). Gap: the only channel logs and sends nothing; a real medium (SMS, SIM, number) is a founder decision. |
| R20 | Real fall missed | Partly handled | Partly handled | D-155 (PR 308, merged) | `tests/tenancy/test_care_fall_follow_up_db.py`, `FallDetectorTest`; scenario 1. Gap: real-world accuracy needs a watch. |
| R21 | Person falls and cannot respond | Handled | Handled | unchanged | `tests/tenancy/test_care_fall_db.py::test_help_or_silence_during_the_countdown_opens_the_sos_with_location`; scenario 1. |
| R24 | Alert sent but nobody responds | Partly handled | Handled | D-156 (PR 309, merged) | `tests/tenancy/test_care_escalation_timing_db.py`; scenarios 1 and 5. |
| R34 | Data breach | Partly handled | Handled | D-159 (PR 312, merged) | `tests/tenancy/test_care_two_step_login_db.py`, `tests/tenancy/test_care_access_log_chain_db.py`, `dependency-scan` CI job. |
| R40 | IRA classed as a medical device | Partly handled (code) | Handled | D-163 (PR 316, merged) | `tests/care/test_care_continuous_rules.py::test_the_rule_is_locked_by_default_in_a_standard_deployment_too`, `tests/readiness/test_heart_rate_rule_locked_drives_nothing.py`. |
| R41 | Someone is hurt and IRA is blamed | Partly handled (code) | Handled (code) | D-164 (PR 317, merged) | `tests/tenancy/test_care_incident_db.py::test_an_alert_becomes_one_account_of_what_happened_who_answered_and_who_closed_it`. Founder: insurance, terms. |
| R44 | Serious problem at night and nobody on the team sees it | Partly handled | Handled | D-154 (PR 306, merged) | `tests/tenancy/test_care_watchdog_db.py`, `tests/care/test_care_oncall_providers.py`. Founder: the rota. |

### High

| ID | Risk | At the audit | Now | Changed by | Proof |
|---|---|---|---|---|---|
| R3 | AI server down | Partly handled | Handled | D-162 (PR 315, merged) | `tests/tenancy/test_care_model_usage_db.py`, `tests/care/test_care_model_usage_rules.py`; scenario 4 (chain untouched, templates). |
| R4 | AI says something wrong or harmful | Partly handled | Handled | D-160 (PR 313, merged) | `tests/tenancy/test_care_talk_review_db.py`, `tests/care/test_care_transcript_review.py`. Founder: clinical review of the fixed scripts. |
| R6 | Medication reminder at the wrong time, or a double dose | Partly handled | Handled | D-158 (PR 311, merged) | `tests/tenancy/test_care_medication_schedule_db.py`, `tests/care/test_care_clock_change_rules.py`; scenario 10. |
| R7 | Bugs in safety code from unreviewed changes | Partly handled | Partly handled (code) | D-165 (PR 318, merged) | `tests/readiness/test_safety_gate.py` (8). Gap: the ruleset is the founder's (section 5). |
| R9 | SOS button broken | Partly handled | Handled (code) | D-169 (PR 328) | `tests/tenancy/test_care_sos_confirm_and_test_db.py`: the Help-button test is asked when due and passed by the press with no alert; a missed test tells the circle once by text, never a call; a test the watch never collected fails; none at night, without a watch, during an open SOS or when off. Watch `SosTestCheckinTest`. Gap: a real watch and wearer (section 4). |
| R11 | Watch removed or not worn | Needs real-device testing | Needs real-device testing | unchanged | Scenario 7 proves the server side; the sensor needs a watch (section 4, test 8). |
| R14 | Wrong heart-rate or SpO2 readings | Partly handled | Partly handled | D-163 (PR 316, merged) | `tests/tenancy/test_care_continuous_db.py::test_a_poor_signal_heart_rate_reading_is_accepted_counted_and_never_fed_to_the_rule`. Gap: no "poor signal" label on screen yet. |
| R15 | Watch model discontinued | Partly handled | Handled (code) | D-165 (PR 318, merged) | `tests/readiness/test_device_specific_code.py` (5). Founder: a second supplier. |
| R17 | SIM or data plan stops working | Missing | Handled (code) | D-154 (PR 306, merged); D-168 (PR 327) | `test_care_offline_alerts_db.py::test_no_network_or_no_sim_for_too_long_is_a_connectivity_notice_and_clears_when_back`; the watch now reports its network and SIM state (watch `LinkInfoTest`, `DeviceReportFieldsTest`). Founder: the plan supplier. |
| R23 | Person says "I'm fine" but is not | Partly handled | Handled | D-155 (PR 308, merged) | `test_care_fall_follow_up_db.py::test_im_ok_after_a_fall_tells_the_circle_exactly_once_and_schedules_the_follow_up`; scenarios 2 and 3. |
| R25 | Alarm fatigue | Partly handled | Handled | D-156 (PR 309, merged) | `tests/care/test_care_severity_never_lowered.py`, `tests/tenancy/test_care_severity_db.py`; scenario 3 (a false alarm sends nothing more). |
| R26 | Wrong or old phone numbers | Missing | Handled | D-156 (PR 309, merged) | `tests/tenancy/test_care_contacts_db.py`. |
| R27 | Family's phone blocks notifications | Partly handled | Handled | D-156 (PR 309, merged) | `tests/tenancy/test_care_push_db.py::test_receipts_mark_delivery_and_a_dead_token_is_revoked`; scenario 5. |
| R29 | Talking watch confuses or frightens someone | Partly handled | Handled | D-161 (PR 314, merged) | `tests/tenancy/test_care_pause_db.py` (5), `dashboard/src/__tests__/pause_room_watch.test.tsx`. |
| R31 | Check-ins annoying, person stops wearing the watch | Partly handled | Partly handled | unchanged | Per-person window and quiet hours exist; whether people keep the watch on is a pilot measure. |
| R33 | Watch used to monitor someone against their wishes | Partly handled | Handled | D-157 (PR 310, merged) | `tests/tenancy/test_care_consent_activation_db.py`. |
| R35 | Wrong person sees data | Handled | Handled | D-166 (PR 319, merged) adds the refusal log | `tests/tenancy/test_care_refused_access_db.py` (3); scenario 9 (refused **and** logged). |
| R36 | Conversations recorded without people knowing | Handled | Handled | unchanged | `tests/care/test_care_listen.py`, `tests/tenancy/test_care_retention_db.py`. |
| R37 | Data lost | Handled | Handled | unchanged | `tests/readiness/test_backup_restore.py`. |
| R42 | Pilot without proper consent | Missing (code) | Handled | D-157 (PR 310, merged) | `test_care_consent_activation_db.py::test_a_watch_is_not_registered_without_monitoring_consent_and_nothing_is_created`. Founder: ICO registration. |
| R45 | Supplier stops supplying | Not a code issue | Not a code issue | unchanged | Founder: a second supplier (D1). |
| R47 | Care home leaves after a bad incident | Missing | Handled | D-164 (PR 317, merged) | `tests/tenancy/test_care_incident_db.py`, `tests/care/test_care_incident_rules.py` (5). |

### Medium

| ID | Risk | At the audit | Now | Changed by | Proof |
|---|---|---|---|---|---|
| R10 | SOS pressed by accident | Missing | Handled (code) | D-169 (PR 328) | Watch `HelpConfirmTest`: no answer sends at the deadline, Yes or a second tap sends, No cancels, a No in the first 1.5 s is ignored, a press cut short by the app dying is sent on restart. `test_care_sos_confirm_and_test_db.py::test_no_im_fine_is_recorded_resolved_with_who_and_when_and_nobody_is_messaged`; emulator group `help_confirm`. Scenario 3 proves the closing side. Gap: where the buttons fall under a finger on a real face (section 4). |
| R12 | Watch dropped while off the wrist | Missing | Handled | D-155 (PR 308, merged); watch side D-168 (PR 327) | `test_care_fall_follow_up_db.py::test_a_hard_knock_off_the_wrist_is_a_watch_notice_and_never_a_fall`; the watch's knock detector, watch `OffWristImpactTest`. |
| R13 | Water or heat damage | Not a code issue | Not a code issue | unchanged | Founder: IP67 in the approved-watch list. |
| R18 | Care-home Wi-Fi or power down | Partly handled | Handled | D-154 (PR 306, merged) | `test_care_offline_alerts_db.py::test_three_watches_silent_at_once_is_one_fleet_alert_for_the_workspace`; scenario 6. |
| R19 | Wrong location with SOS | Partly handled | Handled | D-161 (PR 314, merged) | `tests/care/test_care_location_rules.py::test_the_room_comes_first_when_the_person_is_at_home`. |
| R22 | Too many false fall alarms | Partly handled | Handled | D-155 (PR 308, merged) | `test_care_fall_follow_up_db.py::test_the_false_alarm_rate_counts_outcomes_over_thirty_days`; scenarios 2 and 3. |
| R28 | Unclear alert wording | Partly handled | Handled | D-161 (PR 314, merged) | `tests/care/test_care_monitoring_rules.py::test_alert_text_tells_the_reader_what_to_do_for_each_kind`. |
| R30 | Person cannot hear or read IRA | Partly handled | Partly handled | D-161 (PR 314, merged) | `tests/care/test_care_personal_rules.py::test_the_watch_profile_carries_the_volume_and_the_text_size_within_their_limits`, watch `SpeechCoreTest`, `TextScaleTest`. Gap: loudness in a room needs a watch. |
| R32 | Person thinks IRA is a human or over-relies on it | Missing | Handled | D-160 (PR 313, merged) | `tests/care/test_care_guard_identity.py`. Founder: confirm the wording of the identity line. |
| R38 | Watch lost or stolen | Partly handled | Partly handled | D-161 (PR 314, merged) | `pause_room_watch.test.tsx` ("a watch is unlinked only after the second step"). Gap: the watch-side wipe stays with the paused OS work. |
| R39 | Insider misuse | Partly handled | Handled | D-159 (PR 312, merged) | `tests/tenancy/test_care_access_log_chain_db.py`, `tests/test_care_grant_review.py`. |
| R43 | Marketing overclaims | Partly handled | Handled | D-161 (PR 314, merged) | `tests/readiness/test_ui_wording_claims.py`. Founder: copy outside the repository. |
| R46 | Running costs higher than income | Missing | Partly handled | D-162 (PR 315, merged) | `tests/tenancy/test_care_model_usage_db.py::test_the_operator_page_adds_up_each_organisations_month_and_another_family_cannot_read_the_rows`. Founder: pricing. |

### The counts

| When | Handled | Partly handled | Missing | Not a code issue | Needs real-device testing |
|---|---|---|---|---|---|
| At the audit (11 December) | 4 | 32 | 8 | 2 | 1 |
| `main` on 12 December (D-154 to D-158 merged) | 16 | 24 | 4 | 2 | 1 |
| `main` on 13 December (every Phase 3 pull request merged) | 29 | 14 | 1 | 2 | 1 |
| After D-168 and D-169 (PRs 327 and 328) | 33 | 11 | 0 | 2 | 1 |

After D-169 nothing is Missing. R10 (the confirm step for the Help button) and R9 (the Help-button
test) are built and tested in code. R16 stays Partly handled after D-170: the watch now hands Help or a
fall start that has not got through in `fallback_after_s` to a fallback channel, but the only channel logs and
sends nothing, so with no signal nobody is reached sooner than before. R31 stays Partly handled because only a pilot can measure it;
the rest of the Partly handled rows wait on a watch or on a founder (sections 4 and 5).

## 3. The design decisions a founder should confirm

Each is recorded in `docs/DECISIONS.md`; none changes what a founder can do, and each can be
reversed by one setting or one short pull request.

- **D-160.** The identity line ("I'm IRA, a computer helper on your watch…") and the one-time introduction. D-130's refusal of unprompted machine talk stands.
- **D-161.** A paused person still gets an SOS from Help or a fall; the fall message says "do not move them if they are hurt" and does not tell the family to call 999 at tier 1 (tier 3 shows the 999 screen).
- **D-162.** "Down" means three failed model calls in a row over at least fifteen minutes with no success since (`IRA_CARE_MODEL_DOWN_ALERT_CALLS`, `IRA_CARE_MODEL_DOWN_ALERT_MINUTES`). Characters are counted, not tokens; no price is in the software.
- **D-163.** The heart-rate rule is locked in every deployment unless `carer` **and** a recorded decision are set.
- **D-165.** The release-health signal (more than two watches silent within two hours of first reporting a version) and the written rollout rule (5 %, never overnight).
- **D-166.** A refused look is written to the person's own access log, visible to their circle like every other row, and the answer stays "not found".

## 4. What needs a real watch (software written, not provable here)

No resident may be involved; a founder wears the watch. Every step is in
`docs/device/ANDROID_PHONE_FIRST_TEST_GUIDE.md` (the test numbers below are its headings) and the
evidence goes into `docs/evidence/device/FEATURE_TEST_2026-12.md` as rows with the time, the
watch's model number and what was seen.

| Risk | What only a watch can show | Exact steps |
|---|---|---|
| R20, R21, R22 | That a real fall raises the countdown, that an ordinary movement does not, and that silence promotes to an SOS on time | Test 19 (synthetic fall: the arm movement in the guide, never a real fall), then test 13 (Help) and test 14 (closure). Record the countdown's start and the alert's time on the dashboard. |
| R11 | That taking the watch off is seen by the sensor and reaches the server as `on_wrist = 0` | Test 8: take the watch off for the set minutes with the default 30; expect one removal notice; put it back on; expect none. |
| R8, R1 | The drain curve and that the two battery levels and the offline notice arrive | Test 20 over a day; test 17 (restart and background survival) for 24 h with the watch on charge overnight only if the guide says so. |
| R16, R18, R17 | The switch between Wi-Fi and 4G, and what the outbox does with no network | Tests 15 and 16: airplane mode during a Help press, then back online; expect the Help to arrive with its original time. |
| R5, R30 | That the speaker is loud enough and the recogniser hears "help" and ordinary answers in a room | Tests 9 and 10 at the three volumes (0.5, 0.8, 1.0) and with the television on; test 11 for a check-in; say the phrasings of trouble that `tests/care/test_care_talk_unclear_rules.py` lists and note which were heard. |
| R6 | That a reminder speaks at the local time on the watch | Test 12 with a reminder five minutes ahead; the clock-change cases are proven on the server (scenario 10) and cannot be staged on a watch outside the two nights. |
| R27, R24 | That a real phone receives the push, the text and the call | Test 21 with the log-only providers replaced by a trial account the founder opens (spend: the founder's decision). |
| R10, R9 | That "Do you need help?" is seen and heard, that Yes and No sit where a finger reaches them on a real face, that a repeated tap on Help never lands on No, and that the wearer can do the Help-button test | On the watch: press Help and touch nothing; expect "Do you need help? Help is sent in 10 s." and then the Help request on the dashboard. Press Help, wait two seconds, tap "No, I'm fine"; expect nothing sent and a resolved "Help pressed, then cancelled" in the alert history with the wearer's name. Press Help twice fast; expect the request sent at once (the second tap is a Yes) and no cancellation recorded. Set the Help-button test to 1 day on the dashboard; the next day between 10:00 and 18:00 the watch asks "This is a test. Please press Help now."; press Help and expect the check-in "Pressed Help: the Help button works." and no alert. |
| R2 | That a staged rollout can be halted and rolled back | The drill in `docs/ops/RELEASE_AND_ROLLBACK.md`, timed, on the pilot machine; write the time into its drill table. |

## 5. What needs the founder

Recorded in `docs/launch/FOUNDER_HANDOVER.md` and `docs/safety/RISK_AUDIT.md` section 4. In the
order the audit put them:

1. **Branch protection** (R7): a ruleset on `main` requiring review from code owners and the `Safety tests` check (`docs/security/BRANCH_PROTECTION_PROPOSAL.md`). The development token cannot read or write rulesets (403, 12 December 2026).
2. **CI re-runs.** The development token cannot re-run jobs (403). Failures from outside the code (a runner with port 443 in use, Maven Central and Hugging Face answering 429) were cleared by the next real push, never by merging around a red check; the owner can re-run a job from the Actions tab.
3. **Review of their own pull requests** by Sravani and Uday: every commit is pushed from the owner's token, so the author names are attributions, not proof of who typed; the review is.
4. **Insurance and terms** (R41), **ICO registration** (R42), **an on-call rota** (R44), **a SIM supplier** (R17), **pricing** (R46), **Cyber Essentials** (R34), **IP67** (R13), **the Play staged rollout** (R2), **a second watch supplier** (R15, R45), **the clinical review of the fixed scripts** (R4), **the identity line** (R32), **the twelve alert lines** (R28) and **marketing copy** (R43).
5. **Praveen's areas:** the watch-side reports (D-168) and the Help button's confirm step and test (R10, R9; D-169) are built; the watch-side fallback channel (R16, D-170) is built as an interface with a log-only channel; choosing a real second medium (an SMS to which number, a SIM in the watch, who pays) is the founder's decision.
6. **Deleting** the superseded branches and worktrees once the Phase 3 pull requests are merged (`docs/progress/BRANCH_CLEANUP.md`).

## 6. Remaining risks, bluntly

- **Nothing here has run on a watch.** Fall detection, the off-body sensor, battery, background survival, the speaker and the recogniser are proven only in unit tests and on the server side. Section 4 is the list.
- **No message has gone through a real provider.** The providers are log-only; `docs/ops/RUNBOOKS.md` and the audit say so. A pilot needs a trial account the founder opens.
- **Merged is not deployed.** Every Phase 3 pull request (312 to 319) is on `main` as of 13 December 2026; none of it is on a watch or in a care home until a build is installed there.
- **The gate is kept by hand until the ruleset exists.** `CODEOWNERS` and the `Safety tests` job are in the repository; GitHub enforces neither until the owner's ruleset says so.
- **Test faults found while merging, each fixed with a test first:** the contacts test's "next Saturday" landing on today (PR 312); the care journey's tablet time a few minutes from midnight UTC, which made the composed question a template (PR 324); another app's "isn't responding" dialog covering the family app in the Android 15 phone journey (PR 325); the Talk step and the Wear OS journey on the emulators (PRs 320 and 321).
- **The deployment-guide CI job is flaky** on shared runners (port 443). It is not a product fault, and it should not be merged around; it should be re-run.
- **The Help button now asks first.** "Do you need help?" sends when nobody answers (D-169), so an accidental press reaches the carers 10 s later unless the wearer says No. That is the audit's chosen shape: a frightened person is never stopped by a question. Whether the screen suits a real wearer is section 4's work. R16's watch-side fallback channel (D-170) stays Partly handled until it is built.
- **The fallback channel sends nothing yet.** With no signal, Help and a possible fall wait in the watch's outbox and are retried until they get through, as before (D-170). After `fallback_after_s` (120 s) the watch hands them to its fallback channel, and the only channel there is writes a line in the watch's log. That is the hook a real second route plugs into, not a second route: an SMS needs a SIM in the watch, the `SEND_SMS` permission, a chosen number and a decision on cost, all the founder's.
- **Encryption at rest** of the database volume, **two-step enrolment for family members** (only managers and administrators are required to enrol) and a **quarterly run of `scripts/care_grant_review.py`** are operator duties, not code; the audit's section 4 and the runbooks name them.
- **The follow-up question after "I'm OK"** (D-155) escalates to an SOS if it is not answered. Scenario 3 shows this is by design, not a fault: a person who said "I'm OK" and then cannot answer ten minutes later is exactly who the follow-up is for. A family should be told this in the setup guide so the second question does not surprise them.
