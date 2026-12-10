# IRA CARE apps: privacy policy (for Google Play)

**DRAFT FOR LEGAL REVIEW.** Written to describe what the two apps and the care server actually do. Not
reviewed by a lawyer or a data protection officer. Play needs this at a public web address before an app
can be published; the owner publishes it there (see `LAUNCH_ONE_PAGE.md`) once it has been reviewed.
The service-wide notice it builds on is `docs/legal/PRIVACY_POLICY.md`; where they differ, fix both.

Last changed: 9 December 2026. Applies to IRA CARE (phone, `care.ira.family`) and IRA CARE Watch
(Wear OS, `care.ira.watch`), version 0.2.0 and later.

## Who runs it

[Operator name, address, ICO registration number and contact email, to be filled in by the owner
before publishing.] The operator is the data controller for the people whose data the service holds.

## What IRA CARE is, and is not

IRA CARE helps a family and carers look after someone who lives alone: the person wears a watch that can
ask for help, notice a possible fall, and check in; the family's phones get the alerts. **It is not a
medical device and is not clinically validated.** It does not diagnose anything, and it never calls the
emergency services by itself. Readings such as heart rate and blood oxygen are wellness information, not
for medical use.

## What the watch app collects, and why

| What | Why | Where it goes |
|---|---|---|
| Heart rate and movement from the watch's sensors, read in the background | to notice a possible fall and share wellness readings with the family | the operator's care server |
| Steps and an activity estimate | to show the person and their family how active the day was | the care server |
| Whether the watch is worn, and its battery | so the family knows whether an alert would reach them | the care server |
| The watch's location, read **once**, when Help is pressed or a fall is suspected | so the people coming know where to go | the care server, kept with that alert only |
| What the person says to IRA while they press Talk | so IRA can answer | turned into text by the watch's own speech service (preferring on-device recognition), then the text to the care server |
| Answers to IRA's check-in questions | to see that the person is all right | the care server |
| Blood oxygen, only on a build made for it, only when the person measures it | a wellness reading for the person and, if they choose, their family | the care server; IRA raises no alert from it |

The watch app talks to the operator's care server only. It contains no advertising, analytics or
tracking code, and no other company's service receives data from it.

## What the phone app collects, and why

| What | Why | Where it goes |
|---|---|---|
| Name, email address and phone number of family members and carers, and their sign-in | to say who may see what and who is told when help is needed | the care server |
| A push-notification token for the phone | to deliver alerts | the care server, and Expo's push service, which passes the alert to Google's Firebase Cloud Messaging to reach the phone |
| What the user says to IRA while holding Talk | so IRA can answer | turned into text by the phone's speech service, then the text to the care server |
| A photo, only if the user chooses one of their own as the app's background | so the app looks the way they chose, on any phone they sign in on | saved with their app preferences on the care server; never shown to anyone else |
| For a person who uses the phone app as the wearer ("My health"): steps, heart rate, resting heart rate, sleep time, blood oxygen and exercise time from Health Connect | to show the person their own trends, and to share the kinds they switch on with their family | read on the phone; only the kinds switched on are sent to the care server, as daily totals or single readings |

Health Connect data is read only after the person allows it in Health Connect, and each kind is shared
only after the person turns its switch on. Turning a switch off stops sharing that kind. The app does
not write anything to Health Connect, and **Health Connect data is never used for advertising, never
sold, and never given to anyone outside the person's care circle.**

## Who sees it

Only the people in the person's care circle, under the consents recorded in the service (who may read
what the person said; who may see which readings). The operator's staff see numbers, not people, unless
a support request needs a lookup, which is logged with its reason. Nothing is sold or shared with
advertisers or data brokers.

## How long it is kept

Readings, check-ins, conversations and daily summaries are deleted after the person's retention period
(12 months unless the operator set another). Alerts are deleted after that period once closed. Location
is kept only with its alert. The access log is kept as evidence of who looked at what.

## Your choices and rights

- Allow or refuse each permission on the watch and the phone; the apps keep working without the ones
  refused, minus what needs them (no fall detection without body sensors; no Talk without the microphone).
- Turn sharing of each health kind on or off at any time on the "My health" page.
- Ask to see, correct or delete your data, or withdraw a consent: through your carer, or by writing to the
  operator's contact above. Deleting a person removes their readings, conversations and alerts from the
  care server.
- Complain to the Information Commissioner's Office (ico.org.uk).

## Security

Every connection uses HTTPS. Sign-in secrets, device tokens and pairing codes are stored only as hashes.
Access notes are encrypted at rest. Every read of health data or conversations is logged.

## Children

IRA CARE is for adults and is not directed at children.

## Changes

A changed policy is published at the same address with its date, and the apps' store listings link to it.
