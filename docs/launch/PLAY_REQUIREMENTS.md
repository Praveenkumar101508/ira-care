# Google Play requirements: where each app stands

Checked against the code on the branch that added this file. "Met" means the code or the release
workflow shows it; "Gap" means it is not met yet, with what closes it. Google changes some of these
rules every year; Play Console shows the current ones on each app's dashboard, and that wins over this
page.

## Target SDK (API level)

Google raises the minimum target API level each year, around the end of August, for new apps and
updates. The yearly pattern has been: phone apps one level behind the newest Android, Wear OS apps a
level or so behind that.

| App | Targets | Status |
|---|---|---|
| Watch (`watch/app/build.gradle.kts`) | `targetSdk = 35`, `compileSdk = 35` | Met for Wear OS as known at the time of writing. |
| Phone (Expo SDK 52, React Native 0.76) | `targetSdkVersion` 35, `compileSdkVersion` 35, through `expo-build-properties` in `mobile/app.json` | Met for the phone bar Google set from 31 August 2025 (API 35). Android 15 draws an app that targets 35 edge to edge, so every screen keeps clear of the status and navigation bars (`mobile/src/shell/SafeFrame.tsx`), and the family app journey runs on an Android 15 emulator in the native checks as well as on Android 14. If Play Console asks for a higher level later, the closer is the Expo SDK upgrade that brings it. |

## 64-bit

`scripts/release/check_64bit.py` opens each bundle the release workflow builds and fails the run if
any native library ships for a 32-bit ABI without its 64-bit partner, or if there is native code but no
`arm64-v8a`. The result is printed on the run's summary page. The phone bundle is built for every ABI
React Native supports (arm64-v8a, armeabi-v7a, x86, x86_64); the watch bundle carries whatever its
libraries ship.

## Standalone or companion (Wear OS)

The watch app works with no phone app at all: it pairs with a code, talks to the care server itself
and raises Help without a phone nearby. The Wear OS manifest says so:
`com.google.android.wearable.standalone = true` (`watch/app/src/wearos/AndroidManifest.xml`). The
phone app is for family and carers, not a companion the watch needs. **Met.**

The main manifest also says `android.hardware.type.watch` is required, so Play never offers the watch
app to a phone.

## Wear OS app quality

| Item | Status |
|---|---|
| Round screens; nothing on the curved edge | **Met.** Every screen goes through `WatchScreen`, which scrolls and keeps the first and last row off the edge (the button sweep of 8 and 9 December 2026; `AccessibilityTest`). Help is on screen without scrolling on the face, the fall countdown and a Help request (`AccessibilityTest`, the 227 dp budget). |
| Touch targets at least 48 dp | **Partly.** Help is 48 dp tall and I'm OK on the fall screen 56 dp, but the other buttons are 44 dp (`WatchTokens.Target`), chosen so I'm OK, Help and Talk fit on a 1.2" face without scrolling. Every button is the full width of the screen, so the area is far larger than 48 × 48 dp; Google's guidance names 48 dp. If review objects, raising `Target` to 48 dp needs the 227 dp layout budget in `AccessibilityTest` re-checked. |
| Text readable at arm's length | **Met** as designed (`WatchTokens`); not yet confirmed by Google's review. |
| Ambient mode | **Met, by keeping the screen awake where it matters.** The app draws no ambient (always-on) view. Instead the four screens that need an answer (the fall countdown, a Help request, a check-in question and a reminder) keep the display on while they are up (`KeepAwake` in `MainActivity.kt`, `ScreenAwakeTest`), so the wearer never loses "Did you fall? Help in 25 s" or who is coming to the watch face dimming. The home face dims as usual, and the care service keeps running in the background, so Help, fall detection and readings are unaffected. Google's guidance asks an ambient view only of apps that stay on screen during an ongoing activity; IRA's screens are short visits. If review asks for one anyway, the fall countdown is the screen to give it. |
| Works without a phone | **Met** (standalone, above). |
| Back and swipe-to-dismiss | **Not yet checked screen by screen.** Sub-screens have a Back button; the system back gesture is handled where the code has a `BackHandler` (three places). To check in internal testing. |
| A foreground service with a visible reason | **Met.** The care service is a `health` foreground service with a notification; Play Console needs the foreground service declaration in `HEALTH_DECLARATIONS.md`. |

## Permissions: only what is used, and said why

### Watch

| Permission | Used for | When asked |
|---|---|---|
| `BODY_SENSORS`, `BODY_SENSORS_BACKGROUND` | heart rate and movement, to notice a fall and to share readings | the permission screen; background needs the settings page, which the app opens |
| `ACTIVITY_RECOGNITION` | steps and the activity estimate | the permission screen |
| `RECORD_AUDIO` | Talk to IRA, only while the person is talking | the permission screen |
| `POST_NOTIFICATIONS` | the foreground-service notice; who is coming | the permission screen |
| `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION` | the watch's place, read once when Help or a fall starts | the permission screen; never in the background (no `ACCESS_BACKGROUND_LOCATION`) |
| `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_HEALTH`, `WAKE_LOCK`, `RECEIVE_BOOT_COMPLETED`, `VIBRATE`, `INTERNET` | the care service, which must keep running and restart after a reboot | not asked (normal permissions) |

The permission screen says why before Android asks: "IRA asks for four things. Heart rate and
movement, in the background, to notice a fall. The microphone, only while you talk to IRA.
Notifications, to tell you who is coming. Your location, only when you ask for help."
(`watch/app/src/main/res/values/strings.xml`, `permission_hint`.)

### Phone

| Permission | Used for | When asked |
|---|---|---|
| `POST_NOTIFICATIONS` | alerts: someone needs help | after sign-in (Android's own question); if refused, the app says alerts will not arrive |
| none for calls | ringing the person or 999 from an alert opens the phone's dialler with the number filled in; the user presses call | `CALL_PHONE` was declared but never used, and is now removed and blocked (`mobile/app.json`) |
| `RECORD_AUDIO` (from the speech recogniser) | Talk, only while the user holds the talk button | the first time Talk is used |
| Health Connect read permissions (steps, heart rate, resting heart rate, sleep, blood oxygen, exercise) | the wearer's own "My health" page | Health Connect's own screen, after the app's explanation (`HEALTH_DECLARATIONS.md`) |

No contacts, no SMS, no camera (`cameraPermission: false`), no background location.

## The server address

Release builds talk only to the server set at build time (`IRA_CARE_API_BASE_URL`, https only;
`scripts/release/version.py` refuses anything else for the phone, and the watch's release check
refuses cleartext). The phone's "Advanced" care-server field exists only in a development build
(`__DEV__`, `mobile/src/__tests__/release_server.test.tsx`); the watch's test-server screen exists only in
its debug build (`scripts/ci/check_watch_release_server.py`).
