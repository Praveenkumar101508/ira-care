# IRA CARE pilot protocol (the path to TRL 5 and 6)

Version 2, written 1 December 2026. **DRAFT FOR REVIEW. No pilot has been run, no participant
approached, and nothing here authorises one.** It extends the clinical draft
`docs/compliance/PILOT_PROTOCOL.md` (whose preconditions, stopping rules and data rules all still
apply). It adds:
- the measures the endorsement needs;
- the practical design for older people living independently, built on advice from eg
  technology (section 6);
- a comparison of sensor positions.

It must be reviewed and approved by:
- a Clinical Safety Officer;
- the operator's data protection officer;
- where the pilot is research, an independent ethics committee (`ETHICS_CHECKLIST.md`).

## 0. What IRA CARE is and is not, for everyone in the pilot

- IRA CARE is **not a medical device**, makes **no diagnosis**, and **does not replace emergency
  services, an existing alarm service or anyone's usual care**. It never dials 999 itself.
- Every participant keeps their existing safeguards (pendant alarm, carers' visits, family
  checks) for the whole pilot. IRA CARE is added beside them, never instead.
- If anyone is hurt or unwell, they call 999 (or use their existing alarm) as they would today.

These three lines are in the information sheet (`PARTICIPANT_INFORMATION_SHEET.md`), the consent
form and the training session, and are repeated at every visit.

## 1. Aims

1. **Technology in a relevant environment (TRL 5):** the integrated system works in the homes of
   older people living independently. That means:
   - watch, phone app, dashboard and server on real devices and networks, with a live message
     provider;
   - alerts reaching the care circle, and how fast;
   - check-ins answered;
   - the device worn and charged.
2. **Demonstration (TRL 6):** the pilot run to the end, with its pre-registered measures (section 5)
   at or above the thresholds set before it starts.
3. **Usability and acceptability:** for the older person, their family and paid carers,
   including people with reduced dexterity, hearing or vision, cognitive difficulties or little
   familiarity with technology.
4. **Sensor position:** whether people prefer, and would actually wear, a device on the wrist,
   on a pendant or lanyard, on a belt or as a clip. The motion signal is compared at each position
   in the supervised session (section 4, part A3).

The pilot does **not** measure clinical outcomes, does not test a medical claim, and cannot
establish real-world fall sensitivity on its own: real falls are rare.

## 2. Participants

**Older people (primary participants):** 10 to 20, to be confirmed with the ethics reviewer.
- **Included:**
  - 65 or over, living alone or alone for long periods;
  - able to wear a device;
  - able to give informed consent;
  - with at least one family member or carer willing to receive alerts and take part.
- People with mild cognitive difficulties are included **only** where they have capacity to
  consent to this pilot, assessed as the ethics approval requires.
- People without capacity are not recruited in this first pilot.
- **Excluded:**
  - anyone for whom a missed or false alert would be dangerous without another safeguard;
  - anyone needing continuous clinical monitoring;
  - anyone who would rely on IRA CARE as their only way to summon help;
  - anyone with skin conditions at the wearing site.
- **Mix sought** (not quotas), so the design advice in section 6 is tested by the people it is
  about:
  - some with reduced dexterity (arthritis);
  - some with hearing or vision loss, including hearing-aid users;
  - some who rarely use smartphones;
  - some who already have a pendant alarm.

**Circle members:** one to three per older person (family, friends, paid carers), adults, each
consenting for themselves.

**Care staff:** where a care provider takes part, the staff who use the dashboard, each
consenting.

## 3. Recruitment

- **Through partners, never cold contact:** a domiciliary care provider, a housing-with-care
  scheme or a community group, who know the people and can judge the exclusions.
- **Research route:** where the pilot is research, a university partner may host it.
  Universidad de Málaga's group, the UMAFall authors, offered collaboration; see
  `ETHICS_CHECKLIST.md`.
- **First contact** is by the partner, with the information sheet in standard and large print.
  The person decides in their own time: at least 48 hours between the information and consent.
- **No incentive** beyond reimbursed expenses (e.g. electricity for charging), so that nobody
  takes part for money.

## 4. Design and duration

About **8 weeks per participant**:

| Phase | When | What |
| --- | --- | --- |
| A1. Set-up visit | week 0 | consent; existing safeguards confirmed; device fitted and paired; training (section 6); the circle's phones set up |
| A2. Supervised session | week 0 or 1, about 2 hours, at a community venue or the person's home | daily activities while wearing the device: sitting down and standing up, a "plonk" into a soft chair, bending to the floor, walking, stairs if usual for them, taking the device off and on. **Older participants never perform simulated falls.** Simulated falls are done separately by consenting healthy adult volunteers onto crash mats under a physiotherapist's supervision, or by a test dummy, as in `docs/hardware/TRL3_TEST_PROTOCOL.md` |
| A3. Sensor positions | in A2 | the person wears, for the same activities, the wrist device **and** logging-only motion recorders on a pendant or lanyard, at the belt and as a clip (no alerts from these). Each position is rated for comfort, ease of putting on and whether they would wear it every day |
| B. Home phase | weeks 1 to 7 | normal life. Check-ins at the configured times; alerts to the real circle **and** at the same time to a pilot supervisor who watches the dashboard in working hours; every alert reviewed weekly |
| C. Close | week 8 | interviews, questionnaires, devices returned, data handled as consented |

**Devices:**
- **The watch:** the owner's chosen watch. Either a Wear OS watch on which the device checklist
  (`docs/device/GALAXY_WATCH4_TEST_GUIDE.md`) has passed, or a sample watch that passed the
  probe criteria (`docs/hardware/REFERENCE_WATCH_PROBE.md`) and the TRL 3 protocol.
- **Software builds:** signed builds from a controlled channel.
- **Family phones:** the participants' own phones where possible; a loan phone otherwise.
- **The logging-only recorders for A3:** the bench prototype (`docs/hardware/BENCH_PROTOTYPE.md`)
  in a pendant pouch, belt pouch or clip case with its alert path switched off, or a commercial
  motion logger. Their data are used only for the position comparison.

## 5. What is measured

Pre-registered, with thresholds set by the Clinical Safety Officer **before** the first
participant. The fall thresholds and countdown of the shipped model stay fixed for the whole pilot.

| Measure | Definition | Source |
| --- | --- | --- |
| Fall alerts: true | fall alerts confirmed as a fall at the weekly review (participant, circle or carer account) | `care_alerts` (kind `fall`) and the review log |
| Fall alerts: false | fall alerts with no fall; reported per participant-day and per hour worn | same |
| Missed events | falls or emergencies the participant or circle reports at the weekly call that raised no alert (a diary prompt each week: "Did you fall, or need help, when IRA CARE did not notice?") | weekly call record |
| Help presses | presses, and how many were real requests versus accidental | `care_alerts` (kind `help_requested`), review |
| Check-in completion | answered ÷ asked outside quiet hours; by voice versus touch | `care_checkins` |
| Escalation time | from the trigger to the first message accepted by the provider, and to a human acknowledgement | `care_alert_attempt_events`, `care_acknowledgements` |
| Wear time | hours a day the watch reports being on the wrist | the watch's on-wrist readings |
| Charging compliance | days on which the battery fell below 15 %, and days the watch ran out | the watch's battery reports |
| Battery | hours from full to 15 % in normal use | same |
| Usability | System Usability Scale (SUS) for participants and circle members at week 8 | questionnaire |
| Satisfaction and acceptability | a short structured interview at week 8 (what helped, what annoyed, would they keep it) | interview notes |
| Sensor position preference | ratings from A3 and a final preference | questionnaire |
| Incidents | anything that went wrong, harmed or could have harmed | `docs/compliance/INCIDENT_PROCESS.md` |

## 6. Design for the people taking part (eg technology's advice built in)

The advice the owner received from eg technology, the product design consultancy consulted, is summarised in
`docs/endorsement/EVIDENCE_INDEX.md`. Each point is handled as follows.

| Advice | How the pilot handles it |
| --- | --- |
| Separating everyday movements from falls | A2 records every everyday movement that raised a fall check. The weekly review classes every fall alert. The model and its thresholds stay fixed (no tuning during the pilot), so the false-alarm count is honest |
| Reduced dexterity | large **Help** and **I'm OK** targets (already the app's design); an answer by voice as well as touch; a magnetic or large-buckle strap offered; strap fitting checked at A1 |
| Hearing loss | spoken questions **and** vibration **and** large text on the watch; the volume set at A1 with the person; hearing-aid users asked whether the speech was clear (week 8) |
| Vision loss | large, high-contrast text and the screen reader (TalkBack) checked at A1 if the person uses one; the circle's app checked in large-text mode |
| Cognitive difficulties | one function per screen; the same short questions every day; a printed one-page card (large print) of what the watch does and what to do if it asks "Are you OK?"; the circle told what to expect |
| Low familiarity with technology | training at home in A1 (about 45 minutes), a practice Help press with the supervisor watching, and a follow-up phone call on day 2 and day 7 |
| Forgetting to charge | a charging routine agreed at A1 (for example by the bed, every evening); the circle told when the battery runs low (the dashboard's battery line); charging compliance measured (section 5) |
| Forgetting to wear | the dashboard shows the wrist status (it is never guessed); the pilot supervisor checks it each working day and the circle is asked to remind the person when the watch is off in the daytime. An automatic off-wrist reminder is not in the product today and is not added during the pilot. Wear time measured |
| Falls during sleep | the watch may be worn in bed if the person is comfortable; whether they did is asked weekly. Night-time falls getting out of bed are the main risk, so the existing pendant or alarm stays in place at night for everyone |
| Falls while bathing | most watches are not for the shower (the chosen model's water rating is told to the person). The person keeps their existing safeguard in the bathroom; whether they wore the watch while washing is asked weekly. This is a known gap of a wrist device, recorded rather than hidden |
| Sensor positions | A3 compares wrist, pendant or lanyard, belt and clip for comfort and the motion signal, and asks which the person would actually wear |

## 7. Safety rules

- The section 0 statements, in writing and at every visit.
- Existing safeguards stay in place for every participant, day and night.
- A named pilot supervisor watches the dashboard in working hours. Outside them the circle
  receives alerts as normal; nobody is told that the pilot team will respond.
- **Stopping rules:** those of `docs/compliance/PILOT_PROTOCOL.md` section 7. Every stop is
  reviewed by the Clinical Safety Officer before a restart.
- Simulated falls only by volunteers onto crash mats under a physiotherapist, or by a dummy;
  never by older participants.
- Skin checked at each visit where the device is worn; the device removed at any sign of
  irritation.

## 8. Data

- Governed by the DPIA (`docs/pilot/DPIA_OUTLINE.md`, building on `docs/compliance/DPIA.md`).
- Pseudonymised pilot identifiers; names never in reports or the repository.
- No pilot data used to train any model without separate, explicit consent.
- Withdrawal at any time, with erasure.
- The questions to answer before the first participant are in `docs/pilot/READINESS_QUESTIONS.md`.

## 9. Outputs

- A pilot report with every measure against its pre-registered threshold, every incident and
  stop, the sensor-position findings and the design changes recommended.
- It updates `docs/trl/TRL_ASSESSMENT.md`: TRL 5 for the parts that ran in homes; TRL 6 only if
  the measures met their thresholds.
- It feeds the requirements blocked on real-world evidence (F4.g, F8.d, F8.e, C-23.e, J.f) as
  stand-in or IRA-watch evidence according to the device used.
