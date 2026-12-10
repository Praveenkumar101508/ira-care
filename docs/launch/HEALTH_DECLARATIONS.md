# Health declarations for Google Play

Three forms in Play Console touch health. The answers below are ready to paste. None of them may say or
suggest that IRA CARE is a medical device, diagnoses anything or is clinically validated.

## 1. Health apps declaration (App content, Health apps), both listings

- **Does your app have health features?** Yes.
- **Which?** "Activity and fitness" (steps, activity estimate, exercise time); "Health and wellbeing
  monitoring" (heart rate, sleep time, blood oxygen as wellness readings); "Caregiving / emergency
  assistance" (a Help button and a possible-fall check that tell the person's family and carers).
- **Is it a medical device, or regulated as one?** No. Stated in the app and the store listing: "IRA
  CARE is not a medical device and is not clinically validated. Blood oxygen and heart rate are wellness
  readings, not for medical use. IRA CARE does not call the emergency services."
- **Clinical or research use?** No.

## 2. Health Connect permissions (phone app only), one justification per data type

Play Console, **App content**, **Health Connect permissions**. The app only *reads*; it writes nothing.
Every type below is shown to the wearer on their own "My health" page, and shared with the care circle
only if the wearer turns that type's switch on.

| Health Connect permission | Justification to paste |
|---|---|
| `READ_STEPS` | Shows the wearer their own daily steps and a 7, 30 or 90 day trend on the My health page. If the wearer switches steps sharing on, the daily total is sent to their own care circle, so family can see the day was active. |
| `READ_HEART_RATE` | Shows the wearer their latest heart rate and a trend on the My health page. Shared with the wearer's care circle only if the wearer switches heart-rate sharing on. A wellness reading: the app raises no alert and gives no medical advice from it. |
| `READ_RESTING_HEART_RATE` | Shows the wearer their resting heart rate per day on the My health page; shared with their care circle only if switched on. Wellness only; no alerts or advice. |
| `READ_SLEEP` | Shows the wearer how long they slept each night on the My health page; shared with their care circle only if switched on, so family can see a settled night. |
| `READ_OXYGEN_SATURATION` | Shows the wearer their blood oxygen readings, labelled "a wellness reading, not for medical use", on the My health page; shared with their care circle only if switched on. The app raises no alert, escalation or advice from blood oxygen. |
| `READ_EXERCISE` | Shows the wearer their daily exercise minutes on the My health page; shared with their care circle only if switched on. |

**Privacy policy link:** the published `PRIVACY_POLICY.md` (its "What the phone app collects" section
names Health Connect and says the data is never used for advertising, sold, or given outside the care
circle).

**Rationale screen:** Health Connect opens the app's explanation when the user taps "Read privacy
policy" on its permission screen; `expo-health-connect` registers the app for that. To check during
internal testing that the link opens the My health explanation.

## 3. Foreground service declaration (watch), App content, Foreground service permissions

- **Type:** `health` (`FOREGROUND_SERVICE_HEALTH`).
- **What it does:** "Keeps IRA's care service running so the watch can notice a possible fall from its
  movement and heart-rate sensors and send Help at once, even when the screen is off."
- **Why it must run in the foreground:** "Fall detection and Help must work at any moment; a background
  job could be delayed or stopped by the system, and a missed fall would go unseen."
- **Impact if delayed or stopped:** "A fall or a Help request would not reach the family."
- **Video:** Play asks for a short video of the feature. Record on the watch: start the app, press
  **Help**, show the notification of the running service. (The owner's step, `LAUNCH_ONE_PAGE.md`.)

## Background body sensors (watch)

`BODY_SENSORS_BACKGROUND` is a restricted permission on recent Android. If Play Console asks for a
declaration, use the foreground service text above: the sensors are read by the care service for fall
detection, which is the app's core purpose.
