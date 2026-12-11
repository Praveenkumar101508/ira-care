# Samsung Health Sensor SDK: where integration stands (11 December 2026)

Supersedes the "Still to check" table and the partner-application draft in `SAMSUNG_HEALTH_SENSOR_SDK.md`
(which stays as the original record of D-142). Decision: D-152.

## How these facts were obtained, and how far to trust them

**The project could not read any Samsung page.** `developer.samsung.com` is outside the build environment's network
allowlist (fetch: host not found; proxy: 403). Every Samsung fact below is from **search-result digests of the named
Samsung pages**, labelled **CONFIRMED-S** (a digest quotes or paraphrases the page; strong but second-hand),
**RESTRICTED** (behind a login or partner approval), **UNAVAILABLE**, or **UNVERIFIED**. Nothing here is a compile
against the SDK. **Re-read the linked pages before any build decision.** Full notes with every URL: the researcher's
working file is summarised here; the pages are under `https://developer.samsung.com/health/sensor/`.

## What the documentation says (CONFIRMED-S unless marked)

| Question | Answer | Status |
|---|---|---|
| Which watches | Galaxy Watch4 series and later, Wear OS powered by Samsung; **physical watch required, no emulator** (`faq.html`, `guide/introduction.html`). SM-R860 / SM-R870 are inside "Watch4 series" **by implication**; the model numbers were not seen listed | CONFIRMED-S; model numbers UNVERIFIED |
| Minimum Wear OS / One UI Watch | not found | UNVERIFIED (`guide/environment.html` not read) |
| Latest SDK | **v1.4.1, 20 August 2025** (stability patch); v1.4.0 (31 July 2025) added EDA and multi-frequency BIA trackers and changed permissions for apps targeting Android 16. A newer release after August 2025 was not seen | CONFIRMED-S; "nothing newer" UNVERIFIED |
| Heart rate | `HEART_RATE_CONTINUOUS`, 1 Hz, with inter-beat intervals (`ValueKey.HeartRateSet`: heart rate, status, IBI list) | CONFIRMED-S |
| Raw PPG | `PPG_CONTINUOUS`: green, IR and red, 25 Hz (`ValueKey.PpgSet`). Whether it needs approval beyond the registered scope: **not stated**. It has its own permission (below) | CONFIRMED-S; extra approval UNVERIFIED |
| **SpO2** | **On demand only**: `SPO2_ON_DEMAND`, one data point per measurement, track for **no longer than 30 seconds**. No continuous or background SpO2 tracker was seen. The old `SPO2` type is deprecated | CONFIRMED-S that none was seen; absence of any other path UNVERIFIED |
| Off-wrist | Heart-rate status **-3 "wearable detached"** (also -2 movement, -8/-10 weak PPG, -999 a higher-priority sensor such as BIA is running, 1 success). **No "not wearing" code was seen for SpO2.** A separate off-body sample exists (`sample/hr-tracker.html`, not read) | CONFIRMED-S for HR; SpO2 UNVERIFIED |
| SpO2 status codes | **2** complete, **0** calculating / initial, **-4** device moving, **-5** low signal, **-6** timeout. The names `MEASUREMENT_COMPLETED` etc. were **not** found as official constants; they are probably the codelab's wrapper names | CONFIRMED-S numbers; names UNVERIFIED |
| Permissions, app targets Android 15 or lower | `BODY_SENSORS` and `ACTIVITY_RECOGNITION` (runtime) | CONFIRMED-S |
| Permissions, app targets Android 16+ | SpO2 `HealthPermissions.READ_OXYGEN_SATURATION`; heart rate `HealthPermissions.READ_HEART_RATE`; PPG `com.samsung.android.hardware.sensormanager.permission.READ_ADDITIONAL_HEALTH_DATA` | CONFIRMED-S |
| Not this SDK's permission | `com.samsung.android.health.permission.read` belongs to the separate **Samsung Health Data SDK** | CONFIRMED-S |
| Foreground / background | The Sweat Loss sample runs a **foreground service of type health** to measure in the background. No explicit "SpO2 must be foreground" rule was found, and nothing about wake locks | sample-level only; UNVERIFIED as a rule |
| Health Platform developer mode | Turn on in the Health Sensor Service (Health Platform) app after agreeing to the *Samsung Health Partner Service & SDK License*. Lets the SDK work **without registration, including with debug keys**; for testing only, never for app users (`guide/developer-mode.html`). The tap sequence is **not** documented in the digests | CONFIRMED-S; steps UNVERIFIED |
| Registration | Samsung registers the **package name and SHA-256 of the signing certificate** (the **release** key) through a Samsung Partner Program request. A mismatch gives `SDK_POLICY_ERROR`; tracking is limited to the registered tracker types | CONFIRMED-S |
| Distribution | **Partner approval is required before distributing** an app that uses the SDK; development and testing are separate | CONFIRMED-S |
| Licence | Limited, non-transferable, proprietary. **Clause 3.2 (per digest): services only for general wellness and fitness; no diagnosis or other medical use unless the required regulatory approval is held.** The SDK overview mentions remote patient monitoring and elderly care; **the licence governs** | CONFIRMED-S; full clause text UNVERIFIED |
| Obtaining the SDK | Download page lists v1.4.1 (about 70.8 KB) and requires accepting the licence; a Samsung login is probable. File name `samsung-health-sensor-api.aar` | RESTRICTED-probable; name UNVERIFIED-leaning-confirmed |
| Committing or redistributing the AAR | No wording found. **Assume it may not be published** | UNVERIFIED; assumption stated |
| Fees, review time | not found | UNVERIFIED |

## Review of the existing SDK code against that documentation

`watch/app/src/spo2/java/care/ira/watch/health/Spo2Meters.kt` and `BloodOxygen.kt`.

| What the code does | Against the documentation | Action |
|---|---|---|
| `HealthTrackingService`, `ConnectionListener` (`onConnectionSuccess`, `onConnectionEnded`, `onConnectionFailed(HealthTrackerException)`), `connectService()`, `getHealthTracker(HealthTrackerType.SPO2_ON_DEMAND)`, `HealthTracker.TrackerEventListener` (`onDataReceived`, `onFlushCompleted`, `onError`), `ValueKey.SpO2Set.SPO2` / `STATUS`, `unsetEventListener`, `disconnectService` | names match the flow and classes in the digests | none |
| Checks `trackingCapability.supportHealthTrackerTypes` before using the tracker | consistent with "per-model availability depends on model and service version" | none |
| Status 0, 2, -4, -5 handled; any other negative is "try again" | matches; **-6 timeout** is documented | **Corrected:** `STATUS_TIMEOUT = -6` named and tested (it was already a safe "try again"; now it says why) |
| `onError`: only `PERMISSION_ERROR` treated as "not available" | `SDK_POLICY_ERROR` (package or certificate not registered, or no developer mode) is **permanent until fixed**; retrying forever is wrong | **Corrected:** both are permanent, compared by name so a constant missing from the AAR cannot break the build |
| Abandons a measurement after 45 s (`TIMEOUT_MS`) | the docs say to track SpO2 no longer than 30 s; the 45 s cap is a safety margin, not a documented value | **Not changed:** the 30 s figure is from a digest; check before tightening |
| Manifest: `BODY_SENSORS`, `BODY_SENSORS_BACKGROUND`, `ACTIVITY_RECOGNITION`; `targetSdk = 35` | correct for an app targeting Android 15 | none **now**. **When the target moves to 36**, `READ_OXYGEN_SATURATION` / `READ_HEART_RATE` / the PPG permission become required: do not raise `targetSdk` without adding them |
| Result is shown as "a wellness reading, not for medical use"; drives nothing | matches licence clause 3.2 (wellness only) and D-142 | none |
| `Spo2Schedule` (at most 3 on-demand readings a day) written, switched off | documented capability is **on demand**; this is repeated on-demand, not continuous | leave off; never describe as continuous |

**Two kinds of correction, kept apart.** The two changes above are **documentation-based** (from Samsung's guide as
read through digests). **None** has been compiled against the actual AAR: CI does not compile the `spo2` source set.
The first SDK build (below) is the compile check, and any error it shows is fixed there.

## Restricted build procedure (no Mac, nothing restricted in public)

**Constraints.** The AAR is proprietary and its redistribution rights are unread; the repository and its Actions artifacts are
public; GitHub secrets hold at most **48 KB** and the AAR is about 70 KB (listed size; not measured); an SDK-enabled APK must not be
a public artifact; debug testing and commercial distribution are different things.

**Therefore:** a **private repository** that the founder owns, holding only the AAR and its checksum, builds the public repository's
source at a chosen commit and keeps the APK private. The public repository gets the guards (below) and a template, never the library.

| Step | Who | What |
|---|---|---|
| 1 | Founder | Read Samsung's licence on the download page and decide whether to accept it. **The project does not accept Samsung's terms or fetch the file.** |
| 2 | Founder | Download the AAR on the Android phone's browser (Samsung account). Compute its SHA-256 on the phone (any free hash-checker app) or ask the private repo's first run to print it |
| 3 | Founder | Create a **private** GitHub repository (free). Add `sdk/samsung-health-sensor-api.aar` and `sdk/AAR.sha256` (`<hash>  samsung-health-sensor-api.aar`) through the GitHub web upload on the phone |
| 4 | Founder | Add `deploy/restricted-build/samsung-sdk-build.workflow.yml` from the public repository as `.github/workflows/samsung-sdk-build.yml` in the private one |
| 5 | Founder | **Actions → Run workflow**, giving the 40-character public commit to build. The job refuses unless the repository is private, checks the hash, builds the **debug** watch APK, keeps it 3 days as a private artifact |
| 6 | Founder | Install on the watch (test guide, test 4) with Health Platform developer mode on; run D19 |

A private repository's minutes come from the free plan's allowance; this is expected to cost nothing but **has not been
tried**. The licence may also forbid keeping the AAR in a third-party host: that is exactly what step 1 settles. **The compliant build needs one
thing from the founder: the downloaded AAR and the decision to accept the terms.** Everything else is ready and tested
(`tests/readiness/test_samsung_restricted_build.py`).

**Guards in the public repository.** `*.aar`, `*.apk` and `*.aab` are in `.gitignore` and refused by
`scripts/ci/check_staged_files.py` (tested); the Gradle release gate refuses a release with the SDK unless
`SAMSUNG_HEALTH_PARTNER_APPROVED=true`; the library is only ever read from a file path, never a repository (`build.gradle.kts`);
`watch-device-test.yml` builds **no** SDK APK. Add the SDK to `docs/security/LICENCES.md` before any SDK build is shared.

**Debug testing versus commercial distribution.** Testing on the founder's own watch: Health Platform developer mode, debug key, the
private build above. Distribution: Samsung's **partner approval**, registration of the package name and the **release** key's
SHA-256, a release key the founder controls (`docs/security/SIGNING_KEYS.md`), and the licence's wellness-only scope. Until those exist,
an SDK APK is never given to anyone else.

## Samsung partner application: reviewed, **not submitted**

The draft in `SAMSUNG_HEALTH_SENSOR_SDK.md` is reasonable in tone and claims no approval. Reviewed against the facts above:

- **Company details are not confirmed.** It names "SupraCloud (IRA CARE)" with no legal entity, registration number, address or
  contact. The founder must supply the legal entity, or say that an individual applies, **before** anything is sent. The project has
  not guessed any of it.
- **Package and key.** The application registers the **release** package name and release certificate SHA-256. No release key exists
  (D1b.c, E4.g); the founder creates and holds it. The debug package `care.ira.watch.debug` is for developer mode only.
- **Intended purpose, accurate wording to use:** an **on-demand**, user-initiated blood-oxygen measurement on the wrist, shown with the
  wording "a wellness reading, not for medical use", shared with family only if the wearer chooses; it raises no alert and is used for
  no diagnosis or treatment decision. State that the product's regulatory classification is **not yet confirmed** and is with an adviser
  (`docs/compliance/MHRA_ADVISER_QUESTIONS.md`); do not say "not a medical device" as a fact.
- **Do not claim** that Samsung supports continuous or background SpO2 (the documented capability is on-demand), that Samsung has
  approved or endorsed the product, or that the readings are accurate or clinically validated.
- **Clause 3.2** limits services to wellness and fitness. A care product that raises alerts is close to that line; the application must
  not describe SpO2 as part of an alert, and the product must keep it so (D-142). If the adviser decides otherwise, the SDK use stops.
- **Heart rate and PPG** are requested separately (registration is per tracker type). The draft asks only for SpO2; heart rate through
  the SDK is **not** requested and is not needed for the product, which reads heart rate from Android's own sensors.

**Submission needs the founder** (company, contact, release key, acceptance of Samsung's terms). The project will not submit it.
