# Samsung Health Sensor SDK (blood oxygen on a Galaxy Watch)

**Status: not in any build yet, and its terms are not yet checked.** The review of 11 December 2026 (documented facts with their sources, the code corrections made by documentation only, the restricted private build route and the exact founder dependency) is in [`SAMSUNG_SDK_STATUS.md`](SAMSUNG_SDK_STATUS.md) (D-152); this page keeps the original description and the partner application draft. This page says what the watch
does with the SDK, how a build gets it, what still has to be checked, and the partner application
text for the owner to submit. Decision: D-142.

## What it is for

Galaxy Watch 4 and later have a blood oxygen (SpO2) sensor. Third-party apps can reach it only
through Samsung's **Samsung Health Sensor SDK**. IRA uses it for one thing: an **on-demand blood
oxygen reading**, which is shown on the watch as "a wellness reading, not for medical use". The
reading is sent to the server only if the person shares blood oxygen. It never raises an alert,
opens a question or speaks a warning. A schedule for the watch to measure on its own is written and
tested (`Spo2Schedule`: at most three times a day, four hours apart, 09:00 to 21:00, on the wrist and
only when nothing else is happening), but it is **not switched on** yet.

## How a build gets it

The SDK is an AAR that Samsung distributes from its developer site under its own terms. It is
**never committed** to this repository and never fetched by CI.

```sh
# the owner, after downloading the AAR from Samsung and accepting Samsung's terms
cd watch
./gradlew assembleWearosDebug -PIRA_SAMSUNG_HEALTH_SDK_AAR=/path/to/samsung-health-sensor-api.aar
```

- With the property: the `wearos` flavour compiles `app/src/spo2/java` (the SDK-backed meter),
  `BuildConfig.SPO2` is true, and the watch face shows a **Blood oxygen** button.
- Without it (every CI build, the emulator, the AOSP flavour): `app/src/nospo2/java` is compiled,
  `BuildConfig.SPO2` is false, and nothing about blood oxygen appears.
- **Release gate.** A release build made with the SDK fails unless
  `SAMSUNG_HEALTH_PARTNER_APPROVED=true` is set. Set it only once Samsung has approved the partner
  request. Until then, only debug builds are made, for the owner's own watch.

`app/src/spo2/java/.../Spo2Meters.kt` is compiled only when the AAR is given, so CI does not compile
it. It uses the names in Samsung's published guide: `HealthTrackingService`, `ConnectionListener`,
`HealthTrackerType.SPO2_ON_DEMAND`, `HealthTracker.TrackerEventListener`, and
`ValueKey.SpO2Set.SPO2` and `ValueKey.SpO2Set.STATUS`. These names **were not checked against the
SDK**. The first build on the owner's machine is that check, and any compile error is fixed there.

## Still to check (owner)

The build machine cannot reach `developer.samsung.com` (its network refuses the host), and Samsung's
download needs a Samsung account. So none of the following was read for this page:

| To check | Where | Answer |
|---|---|---|
| The licence agreement the AAR comes under, and whether an app may ship it inside its APK | The SDK download page | not yet read |
| Whether the AAR may be kept in a public repository (assumed **no**: it is never committed) | The same agreement | not yet read |
| The SDK version and the AAR's file name | The download page | not yet read |
| Whether a further permission is needed beyond `BODY_SENSORS` | The SDK guide | not yet read |
| The status codes for blood oxygen (the code assumes 0 = measuring, 2 = done, -4 = moving, -5 = weak signal) | The SDK guide | not yet read |
| What the partner request asks for | The partner request page | not yet read |

When these are read, record them here and add the SDK to the licence register
(`docs/security/LICENCES.md`) before any build that includes it is shared with anyone.

## Developer mode on the owner's Galaxy Watch 4 (testing only)

Without partner approval, the SDK works only with **Health Platform developer mode** turned on. The
steps below are the usual ones; check them against Samsung's guide.

1. On the watch: **Settings → Apps → Health Platform**.
2. Tap the **Health Platform** title repeatedly (about ten times) until "[Dev mode]" appears.
3. Install the debug build made with the AAR, open IRA, and tap **Blood oxygen** on the face.
4. Keep the arm still, resting on a table, for about 30 seconds.
5. Compare the value with Samsung Health's own blood oxygen measurement, taken straight after.
6. Write both values and the times in `docs/evidence/device/` (no clinical claim; the numbers as seen).
   This is row D19 of `docs/device/GALAXY_WATCH4_TEST_GUIDE.md`; the results template has its entry.

## Partner application (draft for the owner to submit; not submitted)

> **Company:** SupraCloud (IRA CARE)
>
> **App:** IRA CARE watch app for Wear OS (Galaxy Watch 4 and later), package `care.ira.watch`.
>
> **What the app does:** IRA CARE helps older people living alone and their families. The watch
> checks in during the day, lets the person ask for help with one button or by voice, and asks
> after a hard fall. Families see alerts and summaries in their own app.
>
> **Why we ask for the Samsung Health Sensor SDK:** to let the wearer take an **on-demand blood
> oxygen reading** from the watch, as a **wellness reading only**. The watch shows it with "a
> wellness reading, not for medical use" and nothing else. The person chooses whether the reading
> is shared with their family. If they share it, it is shown with its source ("IRA watch").
>
> **What we do not do:** the reading never raises an alert, never drives an escalation or a
> notification, and the app gives no clinical advice from it. We make no medical claim, and the
> product is not a medical device. Readings are kept for the retention period the person's
> organisation sets, and they are deleted with the person's data.
>
> **Data:** only the SpO2 value and its time, sent over HTTPS to the IRA CARE server the family uses, kept
> separate for each family (row-level security) and never sold or shared with third parties.
>
> **Trackers requested:** SpO2 (on demand). No continuous tracking.
>
> **Contact:** the owner's business email.
