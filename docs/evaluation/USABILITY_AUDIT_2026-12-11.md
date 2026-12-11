# Independent usability audit, 11 December 2026

**What this is.** A structured review of the dashboard, the family app and the watch screens from four points of view
(an older adult, a family member, a care worker, a care organisation), using the automated checks that can run in a
build container and a read of the code and the design rules.

**What this is not.** It is not research with older adults, family carers, care workers or care organisations. No
person used the product for this audit. Every "finding" below is a reviewer's reading or an automated check; where it
says a person is needed, it means a person is needed. Nothing here is evidence of usability for the intended users and
none of it should be quoted as such (the project's readiness stays TRL 4).

## 1. Checks that ran

| Check | Result | Where |
| --- | --- | --- |
| Dashboard unit and component tests (31 files) before this audit's fix | 210 passed | `dashboard/src/__tests__` |
| Dashboard accessibility (axe on the alert card), contrast, no developer words | passed | `accessibility.test.tsx`, `theme_contrast.test.ts`, `no_developer_words.test.ts` |
| Dashboard type check | clean | `tsc --noEmit` |
| Family app tests (accessibility, talk screen, reminders, no developer words, appearance) | see section 6 | `mobile/src/__tests__` |
| Watch accessibility rules (source rules, touch targets, text sizes) | run by CI watch job only; no Android SDK in this container | `AccessibilityTest.kt` |
| Browser journeys and TalkBack on a device or emulator | **not run here** (no staging stack, no emulator in this container); run by CI emulator workflows and by the founder's phone guide, tests 1 to 22 | `e2e/`, `docs/device/ANDROID_PHONE_FIRST_TEST_GUIDE.md` |

## 2. Defect found and fixed

**U-1. The overview said "All well" for a person whose watch had not synced, or when the system could not vouch for
it.** `dashboard/src/app/page.tsx` showed a green "All well" pill on a person's card whenever no alert was open. The
person's own page was already careful (`headline()` never says "All well" when the watch is stale, monitoring is
paused, messages are not getting out or the page could not refresh); the overview was not. Reproduced by reading the
code and by the new test: a person in `stale_watches`, or in `attention`, or a paused monitor, or a failed health
check all still showed "All well".

*Why it matters.* The overview is the first screen a coordinator sees. A green word on a card whose watch has been
silent for hours is a monitoring failure presented as safety.

*Fix.* A single function, `cardStatus` (`dashboard/src/lib/view.ts`), decides the card: an open alert as before;
otherwise "Needs a look" with the reasons if the person is in `attention` or `stale_watches`; otherwise "Cannot confirm"
with the reason if the overview did not load, the page could not refresh, monitoring is paused, alert messages are not
getting out, or the health check failed; "All well" only when none of these apply. The overview now also reads
`/care/ops/status`, and a failure of that check only withholds "All well". *Regression tests:*
`dashboard/src/__tests__/overview_never_all_well.test.tsx` (7 tests). The family app and the watch were checked for
the same pattern (`grep` of "All well" in `mobile/src`: only the carer's own resolve outcome labels; the watch face
already says "No connection" instead, `face.test.ts`).

No other reproducible defect was found by the automated checks. That is a statement about the checks, not about the
product.

## 3. Four points of view (scenario review)

Each row is a question a real person would ask, what the product does today by reading, and what only a person can
settle.

### 3.1 An older adult (watch, spoken; the person wearing it)

| Question | What the design and code do | Open |
| --- | --- | --- |
| Can I get help without reading? | Help is on the first screen without scrolling; I'm OK and Help are 48 dp; the fall countdown's I'm OK is 56 dp (`docs/design/UI.md`) | Whether a person with tremor, arthritis or poor vision can hit them: **needs older adults** |
| Is it clear what happened after I pressed Help? | The face shows the server's word (received, on the way, arrived, resolved) and two soft taps when it changes | Whether the taps are felt and understood; battery and wrist fit |
| Will IRA understand me? | Speech is recognised on device or server; ASR errors are not tested on older speakers (F8.d) | **needs recordings of older speakers** |
| Can I stop a false alarm? | I'm OK never cancels a help request already sent (D-034); in a fall countdown it stops the countdown | Whether that is understood, not just designed |
| Can I hear it? | Spoken lines at a set volume; no hearing-loss testing | **needs people with hearing loss** |
| Do I know when it is not working? | No connection shows "No connection" and never "All well" | Wear and charging habits |

### 3.2 A family member (family app)

| Question | What the product does | Open |
| --- | --- | --- |
| Will I know something happened? | Push notification with the reason in words (`push_says_why`); alerts screen; acknowledge and resolve | Delivery on real phones with battery savers on: device test 20 in the phone guide |
| Can I tell what is a fault and what is an emergency? | Colours mean one thing each, always with a word (`UI.md`); developer words are blocked by test | Reading level of the wording: **needs family carers** |
| Can I understand my role and what I may see? | Roles and consent are shown; access log is visible to people who manage | Whether consent screens are understood |
| Text size | Scale 0.85 to 1.6 on the family app; 44 pt targets | Layout at 1.6 on small phones needs a device |
| Can I stop alerts to me? | Not checked in this audit | Whether a family member can find and change what they are told: **needs family carers** |

### 3.3 A care worker (dashboard, visits, handover)

| Question | What the product does | Open |
| --- | --- | --- |
| What do I do first? | The overview lists who needs attention, visits due, alerts awaiting a response, stale watches. Section 2 fixed a green word that contradicted this | Real shift handover use: **needs care workers** |
| Can I tell which alerts are real? | Sample alerts are kept in one line and out of the list (8 Dec change) | Whether the word "sample" is understood outside the demo |
| How much typing? | Visit, task and handover forms; one-tap acknowledge | Mobile browser use at a doorstep is untested |
| Does it overload me? | Counts only; no alert-fatigue data | **needs a pilot** |
| Heart rate range? | In a pilot build the dashboard shows that the heart-rate rule is switched off and offers no range to set (D-149) | Whether the explanation is enough |

### 3.4 A care organisation (manager, safeguarding, procurement)

| Question | What the product does | Open |
| --- | --- | --- |
| Who can see what, and who did? | Role-based access, tenant isolation with forced row-level security, access log | Independent tester, not done |
| Can we show an auditor? | Evidence index, requirements register, verification matrix | Regulator and customer review |
| Can we leave? | Reports download as text and history search returns the person's own records; **a full data export route is not built** (`DTAC_ANSWERS.md`) | **needs a care organisation** |
| What happens when monitoring stops? | The overview and the person page now never say "All well" in that case; the operator page names failing jobs | Out-of-hours escalation of that fact is a service decision |
| Training burden | None measured | **needs a care organisation** |

## 4. Where the real research has to come from

| Group | What to ask them | Gate |
| --- | --- | --- |
| Older adults | Press Help, answer a check-in, hear a reminder, with a researcher present | consent, ethics route, supervision; founders and testers only until the care organisation agrees (no vulnerable-resident testing is done by engineering) |
| Family members | Read an alert and say what they would do; change a setting | founder-approved volunteers |
| Care workers | A mock shift with fictional records | care organisation |
| Care organisations | Walk through roles, export, audit | care organisation |

## 5. Limits

Scenario reading finds contradictions inside the product (as in U-1); it cannot find what a person does not
understand. One reviewer, one day, no assistive technology run, no real device in this container.

## 6. Family-app and watch automated results

Recorded in the closure report after the full runs finish (`docs/progress/CLOSURE_REPORT_2026-12-11.md`); a failing or
skipped run is named there, not hidden here.
