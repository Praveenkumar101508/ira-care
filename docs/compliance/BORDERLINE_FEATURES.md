# IRA CARE: features on the border of a medical purpose

**DRAFT FOR REVIEW BY A QUALIFIED PERSON. This document decides nothing.** IRA CARE is on the non-medical
track by the founders' decision (D-144, `docs/DECISIONS.md`). The features below are the ones that could pull
the product towards a medical purpose, each with what it does today, why it is borderline, and the options.
The "Decision" line of every section is left for the founders to decide with the regulatory adviser; a
feature is reworded, changed or removed only after that. Removing a feature, or changing a safety behaviour,
is never done by the build on its own.

The MHRA guidance read for `INTENDED_PURPOSE.md` is the yardstick: monitoring general fitness, health and
wellbeing is not usually a medical purpose; software intended to investigate a physiological process, or to
diagnose, monitor, treat or alleviate a disease or injury, may be; a general disclaimer does not undo a
medical claim.

## 1. The heart-rate out-of-range rule

**What it does today.** The watch sends heart-rate readings (`care/schemas.py`, kind `heart_rate`, stored in
`care_vitals`). A carer may set a per-person range (`PUT /care/people/{person_id}/settings`, the dashboard's
people page). `care/continuous.py::confirmed_outside_range` counts a reading as outside the range only when
two readings in a row over two minutes are; the server then asks the person first (`care/askfirst.py`) and,
with no answer, raises an SOS of kind `heart_rate_outside_range` to the care circle. There is no built-in
range: with no range set there is no rule (`tests/care/test_care_continuous_rules.py`,
`tests/tenancy/test_care_continuous_db.py`). Hazard H3 in `CLINICAL_SAFETY_CASE.md`.

**Why it is borderline.** A rule that watches a vital sign against a range and raises an alert is close to
"monitoring a physiological process". The product's words keep it a carer's setting and a question to the
person, but the function is the same whoever sets the number. A carer who is a nurse, setting the range for
a known heart condition, would be using it for a medical purpose.

**Options.**
1. Keep as is: a carer's range, two readings in a row, ask first, no built-in threshold, described as a
   care setting (today's wording, D-144).
2. Reword only: present it as "a heart rate very different from this person's usual", never as a clinical
   range; drop the word "range" from the product.
3. Change the behaviour: raise a question to the person only, never an SOS to the circle, or replace the
   carer's range with a wide fixed safety band that no one can narrow (that is itself a built-in threshold,
   which the product has avoided so far).
4. Remove: no heart-rate rule; the trend stays visible to carers (or is removed too, option 4b).

**The lock (D-148, hardened by D-149, the default everywhere by D-163, 11 December 2026).** Until the decision,
the rule is **locked in every deployment**: no range can be set (a request to set one is refused with the reason), a
stored range drives nothing and is hidden, the watch is told there is none, the dashboard shows that the rule is
switched off instead of a range form, and a save from the dashboard keeps a stored range untouched. The lock is lifted
**only** by `IRA_CARE_HEART_RATE_RULE=carer` **and** `IRA_CARE_HEART_RATE_RULE_DECISION` naming the recorded decision,
pilot or standard deployment alike; an unset, mistyped or unreadable setting, or `carer` without a decision, locks.
(Under D-149 a standard deployment still ran the rule by default; the safety audit's R40 found that this left an
interpretation of a vital sign on without a flag, and D-163 closed it.) The three settings reach the containers
(`deploy/docker-compose.yml`, checked by `test_pilot_lock_reaches_the_containers.py`), and
`tests/readiness/test_heart_rate_rule_locked_drives_nothing.py` proves that, locked, no code path acts on a heart-rate
or a blood-oxygen value. A heart-rate reading the sensor marks as poor signal is never counted by the rule even when it
is unlocked (D-163, R14). Help, SOS, falls, check-ins and the blood oxygen and heart-rate readings themselves are
untouched. The rule's code stays for the adviser to rule on.

**Decision.** Founders to decide with the adviser.

## 2. Blood oxygen and the other wellness readings shared from the phone (D-142)

**What it does today.** The phone app's "My health" screen reads steps, heart rate, resting heart rate,
sleep, blood oxygen and active minutes from Health Connect (on Android, Samsung Health writes them there;
`mobile/src/health/healthConnect.ts`, `mobile/src/screens/MyHealthScreen.tsx`) and sends what the person
chooses to share to `care_health_readings` (`care/health.py`, migration 125). Each kind needs the person's
own consent record; blood oxygen is always shown with "A wellness reading, not for medical use. IRA does not
raise alerts from it." No safety rule, alert, check-in or report reads the table
(`tests/care/test_care_health.py`, `tests/tenancy/test_care_health_db.py`). The watch has a blood oxygen
build only when the owner supplies Samsung's sensor SDK (`BuildConfig.SPO2`); without it the watch shows
nothing about blood oxygen. The capability list keeps `spo2` as not available.

**Why it is borderline.** This is exactly the kind of feature the design house warned about: a blood oxygen
number on a care screen, however labelled, is a physiological measurement shown to people who look after
someone. The label "not for medical use" is a disclaimer, and a disclaimer does not undo a medical claim if
the function reads as medical. Pulse oximetry is a medical measurement in most readers' minds. It was added
on 9 December 2026, the day before the track was decided.

**Options.**
1. Keep as is: the person's own choice, their own phone's data, shown only to their circle with the source
   and the wellness label; no alert ever.
2. Keep the sharing but drop blood oxygen from the kinds that can be shared (steps, sleep and active minutes
   stay); remove the watch's blood oxygen build flag.
3. Keep blood oxygen only on the person's own screen (never shared with the circle, never stored on the
   server).
4. Remove the health-sharing feature altogether (migration 125 stays, unused, or is reversed by a new
   migration).

**Decision.** Founders to decide with the adviser. (The build's note, not a decision: options 2 or 3 would
make the question moot for the adviser at little cost; the feature is days old and has no users.)

## 3. The "clinician" circle role and the "set by a carer or clinician" wording

**What it does today.** A circle member may have the role `clinician` (`care/schemas.py::CIRCLE_ROLES`,
`care/onboarding.py::INVITABLE_ROLES`, the dashboard's people page). It behaves exactly like `carer`: same
tier in the escalation order (`care/escalation.py`), same transcript consent (`care/consent.py`), same
permissions. Until D-144 the heart-rate range was described as "set by a carer or clinician"; that wording
is now "set by a carer for this person; there is no built-in range" (`care/capabilities.py`, the people
page, `docs/BUILD_RULES.md`). The role itself is unchanged.

**Why it is borderline.** Naming clinicians as users invites a reading that the product is used in clinical
care, and that its ranges and alerts inform clinical decisions. The intended users in `INTENDED_PURPOSE.md`
are the person, family and informal carers, and care organisations and their staff.

**Options.**
1. Keep the role: a district nurse or GP practice is a real member of some people's circles, and the role
   only decides who is told and what they may see.
2. Rename it (for example "health professional" or "other professional") with no change in behaviour.
3. Remove the role; existing memberships become `carer` by a migration.

**Decision.** Founders to decide with the adviser.

## 4. The heart-rate research page and route (D-086)

**What it does today.** `GET /care/research/heart/samples` and `POST /care/research/heart/run`
(`care/routes.py`, `care/heart_research.py`) run the heart-rate estimators on a recorded public research
excerpt (PPG-DaLiA) or a simulated signal, for care managers, and return the result. Nothing is stored, no
person is involved, no alert can follow; every result says "Research: not a measurement of any person in
care". The dashboard page is `dashboard/src/app/research/heart/page.tsx`. Since D-144 the server refuses
both routes in the commercial (cloud) edition and the permissions it reports omit the action, so the
dashboard shows no link there (`care/authz.py::research_mode_available`,
`tests/care/test_care_research_route.py`).

**Why it is borderline.** It is a heart-rate estimation pipeline inside the product. Even on research data,
its presence in a sold product reads as a capability of the product.

**Options.**
1. Keep as is: private edition only, care managers only, never in the version that is sold.
2. Move it out of the product repository into a research tool of its own.
3. Remove it.

**Decision.** Founders to decide with the adviser.

## 5. The medication question and record

**What it does today.** A check-in asks "have you taken your tablets?" when a medication time is near
(`care/checkins.py`, kind `medication`). The answer is recorded as taken only on a clear yes to that exact
dose; an unclear or negative answer records nothing as taken, and the language model can add doubt but never
a "taken" (`care/conversation.py::merge`, `tests/care/test_care_safety_answers.py`). Carers keep the medication list (`manage_medication_list`) and
can record a dose themselves (`record_medication`). Hazard H14.

**Why it is borderline.** A reminder and a record of what the person says is adherence support. The border
is crossed if the product advises on doses, interactions or timing, flags a missed dose as a clinical event,
or presents the record as a medication administration record. Today it does none of these; the words around
the feature decide how it reads.

**Options.**
1. Keep as is: a reminder, a question and a self-reported record, described as such.
2. Reword: "did you take your tablets?" stays, but the record is labelled "what the person said", and
   reports never count missed doses.
3. Remove the question kind; reminders stay as plain reminders.

**Decision.** Founders to decide with the adviser.

## 6. The trained fall model in the alert path (D-080, D-115)

**What it does today.** Every release build of the watch carries fall model v3, trained only on licensed
public data (BITS-2, UCI HAR), in "recover" mode: an impact of 1.6 g opens a candidate, the model scores the
seconds around it, the impact-then-stillness rule stays as a backstop, and a detection opens a cancellable
countdown that asks the person first (`watch/app/src/main/java/care/ira/watch/sensors/RecoveringFallDetector.kt`,
`watch/app/src/main/assets/fall_model.json`, `docs/ai/fall/MODEL_CARD_V3.md`). Its accuracy on older
adults and on real falls is unmeasured and the product says so. Hazards H4 and H21.

**Why it is borderline.** Fall detection on a consumer watch is sold as a safety feature by the large watch
makers without medical-device status, and IRA CARE presents it the same way: a question, then a call for
help. It becomes a medical function if it is presented as detecting a medical event, or if its output feeds
anything clinical. A trained model adds the AI questions in `AI_REGULATION.md` whatever the track.

**Options.**
1. Keep as is: a safety feature, described with its limits, the maker's own detection recommended alongside.
2. Keep the rule, drop the model from release builds (a measured loss: the model caught 246 of 316 simulated
   falls against the rule's 195 on held-out data).
3. Remove fall detection and rely on the Help button and the check-ins.

**Decision.** Founders to decide with the adviser.

## 7. The language-model conversation

**What it does today.** IRA talks with the person and reads their answers (`care/conversation.py`,
`care/talk.py`). Every reply goes through a guard that refuses diagnosis words and advice and bounds the
reply; the keyword rules for help, pain and medication are the floor and the model can only add caution,
never remove it (`care/conversation.py::guard`, `::merge`, `tests/care/test_care_conversation_rules.py`,
`tests/care/test_care_advice_guard_corpus.py`). A meaning-based red-flag head exists behind a gate, off by
default (D-114, `care/classifier.py`). Hazards H7, H8, H12, H22.

**Why it is borderline.** Reading "how do you feel?" answers into wellbeing, pain mentioned and medication
taken is a step towards assessing a person's health. A reply that strays into advice, or a summary that
judges, would be a medical purpose. The guard is tested against a corpus, not against all language.

**Options.**
1. Keep as is: company, reminders and a safety floor, with the guard and the corpus test.
2. Narrow: the model composes questions and company only; every reading of an answer is by the keyword
   rules alone (the model's structured reading is dropped).
3. Remove the model from the care path; templates only.

**Decision.** Founders to decide with the adviser.

## What is not borderline, for the record

The Help button, the check-in cycle and "no answer and no movement", the escalation to the care circle, the
location sent with a Help request, visits, the care plan, reports that describe what happened, and the
"never dials emergency services" rule are a telecare and care-coordination service. They are listed in
`INTENDED_PURPOSE.md` and `CLAIMS_REGISTER.md` and raise no medical-purpose question that the build can see;
the adviser may disagree, and this list is for them to check.
