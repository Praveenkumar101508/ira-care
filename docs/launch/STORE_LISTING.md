# Store listing text and screenshots

For Play Console, **Grow users**, **Store presence**, **Main store listing**. Lengths are Play's limits.
Every claim is in `FEATURES.md`.

## Phone app: IRA CARE

**App name** (30): `IRA CARE`

**Short description** (80): `Know your person living alone is OK, and be told at once when they need you.`

**Full description** (4,000):

```
IRA CARE helps a family look after someone who lives alone.

The person wears a watch with IRA CARE Watch. One press of Help tells everyone in their care circle that
they need someone. If the watch's movement looks like a fall, it asks "Are you all right?" and, with no
answer, sends Help. IRA asks short check-in questions through the day, reminds them about medication,
and answers when they talk to it.

This app is for the family and carers:
• An alert the moment Help is pressed or a possible fall goes unanswered.
• "I'm on my way", so everyone knows who is going, and the watch tells the person.
• The person's day at a glance: check-ins, reminders, whether the watch is worn.
• Set up and pair the watch step by step.

For a person who uses the app themselves, "My health" shows their own steps, heart rate, sleep and more
from Health Connect, and shares only what they choose with their family.

Please read before you rely on it:
• IRA CARE is not a medical device and is not clinically validated. It does not diagnose anything.
• It will miss some falls and sometimes raise an alarm when nobody fell.
• It never calls the emergency services. In an emergency, call 999.
• Heart rate and blood oxygen are wellness readings, not for medical use.

Your data stays with your care service: no advertising, no tracking, never sold.
```

**Category:** Health & Fitness (alternative: Lifestyle). **Contact email:** the operator's, set by the
owner. **Privacy policy:** the published `PRIVACY_POLICY.md`.

## Watch app: IRA CARE Watch

**App name** (30): `IRA CARE Watch`

**Short description** (80): `A Help button, a fall check and a friendly voice on the wrist.`

**Full description:**

```
IRA CARE Watch is the wearer's side of IRA CARE.

• Help: one press tells your family and carers you need someone, and shows who is coming.
• Possible-fall check: if a movement looks like a fall, the watch asks if you are all right; with no
  answer it sends Help.
• "I'm OK" check-ins and reminders, in large, clear buttons.
• Talk to IRA: ask a question and IRA answers aloud.

Works on its own: the watch talks to your care service directly, with no phone app needed.

Please read: IRA CARE is not a medical device and is not clinically validated. It will miss some falls
and sometimes alarm when nobody fell. It never calls the emergency services. Heart rate is a wellness
reading, not for medical use.
```

## Screenshots

Play needs at least two phone screenshots (and asks for Wear OS ones, square, for the watch listing). Use
real screens from the emulator journeys, never mock-ups. They are saved by every run of the
**phone-emulator** and **wear-emulator** jobs as the artifacts `phone-emulator-smoke-api34` and
`wear-emulator-smoke-api34` (Actions, a green run on `main`, Artifacts). The files to use:

| Listing | File in the artifact (the number in front may differ) | Shows |
|---|---|---|
| Phone | `…_carer_home.png` | the carer's home |
| Phone | `…_help_banner.png` | a Help alert as it arrives |
| Phone | `…_acknowledged.png` | "I'm on my way" sent |
| Phone | `…_family_person_card.png` | the person's day at a glance |
| Phone | `…_talk.png` | Talk |
| Watch | `…_home_help_button.png` | the watch face: I'm OK, Help, Talk |
| Watch | `…_fall_alert.png` | the possible-fall question with its countdown |
| Watch | `…_responder.png` | who is coming |
| Watch | `…_checkin.png` | a check-in question |
| Watch | `…_reminder.png` | a reminder |

The journeys run on sample data: names are our own team's (Praveen, Sravani, Uday) and readings carry
the "Sample reading" badge. Keep the badge visible; do not edit numbers into a screenshot. The build
environment that wrote this page could not download the artifacts (its network refuses GitHub's artifact
storage), so the owner picks them; Play wants PNG or JPEG, 320 to 3,840 px per side.

**Feature graphic** (1024 × 500): not made yet; a plain IRA CARE wordmark on the app's background colour
`#FAF8F4` is enough for internal and closed testing.
