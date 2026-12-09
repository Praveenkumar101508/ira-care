# Google Play Data safety form: the answers

For both listings (phone and watch), Play Console, **App content**, **Data safety**. Each answer comes
from the code and `PRIVACY_POLICY.md`. Where the two apps differ, both are given.

## Overview questions

| Question | Answer |
|---|---|
| Does your app collect or share any of the required user data types? | **Yes** |
| Is all of the user data collected by your app encrypted in transit? | **Yes** (HTTPS only; release builds refuse cleartext) |
| Do you provide a way for users to request that their data is deleted? | **Yes**: through the carer or the operator's contact (`PRIVACY_POLICY.md`) |
| Has the app been independently security reviewed (MASA)? | **No** |

## Data types: collected (all "processed ephemerally: No", "required or optional" as given)

"Shared" in Play's sense means given to a third party. Service providers that act for us (Expo's push
service and Google's Firebase Cloud Messaging, for the phone's notifications) are not "sharing" under
Play's definitions, so **nothing is marked shared**.

| Play category: type | Phone | Watch | Purpose (Play's words) | Optional? |
|---|---|---|---|---|
| Personal info: Name | yes | no | App functionality, Account management | required |
| Personal info: Email address | yes | no | Account management | required |
| Personal info: Phone number | yes | no | App functionality | optional |
| Location: Precise location | no | yes | App functionality (sent once with Help or a suspected fall) | optional (permission) |
| Location: Approximate location | no | yes | App functionality (same) | optional (permission) |
| Health and fitness: Health info | yes (blood oxygen, resting heart rate, sleep; only kinds the wearer shares) | yes (heart rate; blood oxygen on builds that measure it) | App functionality | optional |
| Health and fitness: Fitness info | yes (steps, exercise time; only if shared) | yes (steps, movement, activity estimate) | App functionality | optional |
| Messages: Other in-app messages | yes (what the user says to IRA, as text) | yes (the same, and check-in answers) | App functionality | optional |
| Audio: Voice or sound recordings | **no**: speech is turned into text on the device's own speech service; no audio reaches the care server | **no** (same) | | |
| App activity: Other actions | yes (alert acknowledgements: "I'm on my way") | yes (Help pressed, I'm OK, reminders done) | App functionality | required |
| Photos and videos: Photos | yes, only if the user picks one of their own photos as the app's background (saved with their app preferences on the care server, so it follows them to another phone) | no | Personalisation | optional |
| Device or other IDs | yes (the push token) | yes (the watch's pairing token, stored hashed on the server) | App functionality | required |

Not collected by either app: financial info, contacts, calendar, videos, files, web browsing, installed apps, crash logs or diagnostics
sent to a third party, advertising ID.

## Security practices section

- Data is encrypted in transit: **Yes**.
- Users can request deletion: **Yes**.
- Committed to Play's Families policy: **Not applicable** (not directed at children).
