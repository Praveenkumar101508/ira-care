# Commercial smartwatch compatibility matrix

Written 11 December 2026 for **Phase 2** of the strategy agreed after the Ripcord Designs meeting of 10 December 2026
(commercial wearable qualification; `docs/endorsement/RIPCORD_ROADMAP_INPUTS.md`). Desk research only: nothing was bought, no
account was created, no supplier was contacted.

## Qualification status: **no watch is qualified**

A watch is **qualified** only when (1) the supplier has answered the written questions in `SUPPLIER_ENQUIRY_DRAFTS.md` in
writing, **and** (2) the physical tests in `docs/device/ANDROID_PHONE_FIRST_TEST_GUIDE.md` (and the LTE tests, which need an LTE
unit) have been run **on that model** with the results filed. Neither exists for any device below.

| Device | Written evidence | Physical tests on that model | Status |
|---|---|---|---|
| Galaxy Watch4 (the owner's, reported SM-R870 Bluetooth) | Samsung developer pages read through search digests only | Owner's reports of 8 December (W1, W5, W11) are **unverified**; the guided tests have **not been run** | **Engineering stand-in only. Cannot show independent LTE.** Near or at the end of Samsung's security-update window (inference) |
| Galaxy Watch LTE (Watch4 LTE SM-R865/R875 or a current Watch9 / Ultra2 LTE) | none from Samsung's own pages | none | **Not qualified.** The most documented Wear OS route; the tests not run |
| Pixel Watch LTE | none from Google's own pages | none | **Not qualified** |
| Garmin (Connect IQ) | none from Garmin's own pages | none | **Not qualified**; as documented it suits a phone-fed sensor, not a standalone voice alarm |
| MediBioSense Infinity | vendor marketing only | none | **Not qualified**; not a medical device by the vendor's own statement |
| GALAX A80 | a catalogue headline only | none | **Not qualified**; identity of the device is itself unconfirmed |
| Delya Medical | a copyright line on an ODM site | none | **Not qualified**; no product identified |

## What the research could and could not read

The research environment could open **only `developer.android.com`**. Every manufacturer, regulator and retailer host failed. So:
**[A]** = read directly from Android's developer documentation; **[S]** = a search-result summary of a manufacturer page (not opened);
**[T]** = third-party press, forum or retailer (lowest confidence). **Every regulatory cell is UNVERIFIED** unless it is a vendor's own
statement: MHRA, FDA and EUDAMED registers could not be queried. Re-verify the [S] and [T] cells, and the "current generation" claims,
once these hosts are reachable: samsung.com, developer.samsung.com, store.google.com, support.google.com, garmin.com, developer.garmin.com,
medibiosense.com, galaxtecc.com, wearintell.com, gov.uk, fda.gov, ec.europa.eu. **Prices are indicative and dated December 2026.**

## Findings that change the picture

1. **Wear OS cannot start a microphone foreground service from the background** [A]. A voice conversation that begins on a remote or
   alert trigger needs a user tap, a phone-call route or an emergency-role route; whether a watch app can obtain that role is
   unverified. This constrains every Wear OS candidate, including IRA CARE's own design. Check IRA CARE's "Talk" and check-in speech
   paths against it on a physical watch (test 9 and 10).
2. **SpO2 is not in Android Health Services** [A]; on Samsung it is on-demand through a gated SDK, wellness-only (`docs/security/SAMSUNG_SDK_STATUS.md`).
3. **Off-wrist detection must be proved per device** (`TYPE_LOW_LATENCY_OFFBODY_DETECT`, heart-rate availability callbacks) [A].
4. **Passive heart-rate registrations do not survive a reboot** [A]; re-registration after boot is needed (the app has a boot receiver; test 17).
5. **Independent LTE** is only on the LTE SKUs, needs a carrier plan, and the Bluetooth Watch4 cannot provide it.
6. **A niche "medical" watch is not automatically regulated.** The MediBioSense Infinity says it is **not currently certified as a
   medical device**; the others state nothing verifiable.

## 0. How to read the tables

**Source access limits in this session.** The research sandbox could only fetch pages from `developer.android.com` directly. Every other host failed DNS (samsung.com, developer.samsung.com, store.google.com, support.google.com, garmin.com, developer.garmin.com, medibiosense.com, galaxtecc.com, wearintell.com, gov.uk, fda.gov, EUDAMED). So:

- **[A]** = read directly from the authoritative page this session (Android developer docs only).
- **[S]** = taken from a web-search result summary of a manufacturer/vendor page. The page was NOT opened by me. Treat as "probably right, re-verify".
- **[T]** = third-party / forum / press / retailer source. Lowest confidence.
- Regulatory registers (MHRA DORS/GMDN, FDA 510(k)/database, EUDAMED) could NOT be queried. Every regulatory cell is UNVERIFIED unless stated.

**Cell status keys:** CONFIRMED (documented by a source I rate adequate, tag shows how), RESTRICTED (possible but gated or limited), UNAVAILABLE (documented as not possible), UNVERIFIED (no adequate source, do not rely on).

**Device names and what "current" means as of Dec 2026** (per [S]/[T] search results, not manufacturer pages I opened):

- Samsung current generation = **Galaxy Watch9** (40/44 mm, LTE variants SM-L345F / SM-L355F) and **Galaxy Watch Ultra2** (LTE SM-L715F), announced 22 Jul 2026, on sale 7 Aug 2026, Wear OS 7 / One UI 9 Watch. Watch8 (Wear OS 6, Jul 2025) and Watch7 are previous generations.
- Google current generation = **Pixel Watch 5** (41/45 mm, announced 12 Aug 2026, on sale 20 Aug 2026, Wear OS 7). Pixel Watch 4 (Oct 2025) is the previous generation.
- Garmin: Connect IQ SDK 9.3 (Oct 2026) newly added microphone/speaker/LTE APIs. See Garmin section.
- Short names used in tables: **W4** = Galaxy Watch4; **W9** = Galaxy Watch9 / Ultra2 (Watch8 noted where different); **PW5** = Pixel Watch 5 (PW4 noted); **GAR** = Garmin Connect IQ watches; **MBS** = MediBioSense Infinity; **A80** = GALAX A80; **DEL** = Delya Medical.

**Identity caveats for the niche devices (read first):**

- **GALAX A80**: the only match found is a "Galax A80 4G GPS SOS Smartwatch for Senior Care, 1.83in, 800mAh, voice calls, server protocol support" headline on the Shenzhen OEM/ODM site galaxtecc.com (vendor brand "Galax"). No dedicated A80 product page or datasheet was found. This is assumed to be the intended device. Confirm.
- **Delya Medical**: "Delya Medical (Shenzhen) Co., Ltd." appears as copyright holder of the WearIntell fall-detection-watch ODM site (wearintell.com). No product literally named "Delya" watch was found. Mapping of "Delya Medical" to a specific model is UNVERIFIED. (A different company, delyava.com, makes beauty/laser equipment; not related.)

---

## 1. Connectivity and distribution

| Capability | W4 (SM-R860/R870 BT; R865/R875 LTE) | W9 / Ultra2 (LTE) | PW5 (LTE) | GAR | MBS | A80 | DEL |
|---|---|---|---|---|---|---|---|
| Independent 4G/LTE (own eSIM/SIM) | RESTRICTED: only R865/R875 are LTE; BT models R860/R870 have none [T] | CONFIRMED hardware: Watch9 LTE + eSIM; Ultra2 LTE [S][T]. RESTRICTED by carrier: needs a carrier watch/eSIM plan, "availability depends on country and carrier" [S] | CONFIRMED hardware: Google store lists LTE + satellite SOS [S]. Whether every PW5 SKU has LTE active is UNVERIFIED (one source says all 4 SKUs carry the modem, maybe software-disabled on cheapest) [T]. Satellite SOS: Japan-only per one table, FCC filings show NTN bands [T] (UNVERIFIED for UK) | Mostly UNAVAILABLE. Forerunner 945 LTE = LTE Cat-M1, subscription, tracking/safety only, no normal voice calls, UK service disputed (support said not in UK; forum) [T]. Bounce 2 (kids) LTE via Garmin subscription [T]. fenix 8 Pro / fenix 9 / MARQ Gen 3 / quatix 8 Pro: inReach-based LTE [T]. Venu X1, vivoactive: no cellular evidence (one retailer lists 4G, others BT/ANT+/Wi-Fi only, likely listing error) [T] | CONFIRMED (vendor): 2G/3G/4G LTE, SIM and eSIM, Wi-Fi 2.4/5, BT 5.0, NFC [S]. LTE band list UNVERIFIED | CONFIRMED (vendor headline): "4G GPS SOS" [S]. LTE category, bands, UK band support UNVERIFIED | CONFIRMED (generic): WearIntell says 4G LTE/Cat-1 communication [S]; modem, bands, carrier approval UNVERIFIED. WearIntell itself warns a 4G modem does not prove standalone operation [S] |
| Works standalone with no paired phone day to day | RESTRICTED. Wear OS standalone apps are supported by Android [A], but initial setup of Samsung/Pixel watches needs a companion Android phone (general knowledge, not source-checked this session = UNVERIFIED here) | Same as W4. UK carrier behaviour when phone is off varies, one forum report of O2 vs EE difference [T] | Same | UNVERIFIED for CIQ apps without phone (CIQ web requests normally go via phone/Wi-Fi; LTE API new in 9.3 on selected models [T]) | CONFIRMED (vendor): "readings to cloud without phone or hub" [S] | UNVERIFIED | UNVERIFIED |
| Third-party app installation | CONFIRMED: Wear OS 5 (One UI 6 Watch) latest seen; Wear OS apps via Google Play [A for Wear OS distribution model]. | CONFIRMED (Wear OS 7) | CONFIRMED (Wear OS 7); Google help page "Install and update apps on Pixel Watch" exists [S] | RESTRICTED: Connect IQ apps only (Monkey C), Garmin-defined sandbox [S] | CONFIRMED (vendor): "Android, rooted, open install, full root access" [S] | UNVERIFIED. Wording "server protocol support" suggests managed-platform integration, not app install (inference only) | UNVERIFIED (WearIntell lists firmware, app, "API/SDK and platform integration" as ODM services [S]) |
| Distribution rights / store | Google Play (Wear OS). Wear OS apps require target API >= 34 for new apps and must be flagged standalone for untethered visibility [A]. Enterprise: Samsung Knox Manage supports Wear OS 4+ Galaxy watches (token enrol via Galaxy Wearable for Enterprise app; Knox Manage/Suite licence needed) [S]. W4 specifically in Knox scope UNVERIFIED (Wear OS 5 so plausibly) | Google Play + Knox Manage (Watch7/Ultra/Watch8 named; Watch9/Ultra2 likely, UNVERIFIED) [S] | Google Play only. Managed/MDM deployment for Pixel Watch UNVERIFIED | Connect IQ Store only (Garmin acts as agent; Garmin review guidelines; programme fee about USD 100/yr for monetisation onboarding) [S]. Private/enterprise distribution UNVERIFIED | Vendor SDK + open install; Play Store presence UNVERIFIED (not mentioned) [S] | UNVERIFIED | UNVERIFIED |

Platform facts that apply to ALL Wear OS devices [A] (developer.android.com):
- Standalone vs non-standalone flag: non-standalone apps are hidden from Play Store on untethered watches.
- New Wear OS apps must target API 34+.

## 2. Sensors and health data APIs

| Capability | W4 | W9 / Ultra2 | PW5 | GAR | MBS | A80 | DEL |
|---|---|---|---|---|---|---|---|
| Heart-rate API (background, third party) | RESTRICTED. Generic Wear OS route: Health Services `PassiveMonitoringClient` HEART_RATE_BPM, delivered in batches, suited to hours/days [A]; `MeasureClient` is foreground, "not for background capture or workout tracking" [A]; raw `Sensor.TYPE_HEART_RATE` needs BODY_SENSORS (SDK<36) / READ_HEART_RATE (SDK>=36) [A]. Samsung Health Sensor SDK: continuous HR at 1 Hz incl. IBI, supported on Watch4 and later, needs Samsung partner approval for distribution (dev-mode only otherwise) [S] | Same as W4 (Watch4+ covered by Sensor SDK [S]) | Generic Wear OS route [A]. Google-specific extras UNVERIFIED | CONFIRMED: `Sensor.Info.heartRate` (bpm, may be null) + beat-to-beat intervals option; processed values only, no raw PPG [S][T] | CONFIRMED (vendor claim): HR monitored [S]; API/SDK surface UNVERIFIED | CONFIRMED (vendor): HR listed [S]; how exposed UNVERIFIED | UNVERIFIED (WearIntell fall page mentions "wear-status requirement" only) |
| SpO2 API | RESTRICTED. Not in Health Services DataType list [A]. Samsung Sensor SDK offers SPO2_ON_DEMAND only (one point per measurement, "not intended for continuous measurement"); partner approval needed [S] | RESTRICTED: same Samsung on-demand model [S] | UNVERIFIED for third-party access. Sensor exists (Google specs list SpO2) [S]. Android platform has READ_OXYGEN_SATURATION permission (SDK 36) [A] but availability on Wear OS for third-party apps UNVERIFIED | RESTRICTED: `Sensor.Info.oxygenSaturation` since API 3.2.0, may be null; spot-type, ~30 s still needed; stale value seen after removing watch (Venu 3S bug report) [S][T] | CONFIRMED (vendor claim): SpO2 monitored [S]; API UNVERIFIED | CONFIRMED (vendor claim) [S]; API UNVERIFIED | UNVERIFIED |
| Off-wrist detection | UNVERIFIED per device. Android defines `TYPE_LOW_LATENCY_OFFBODY_DETECT` [A]; Health Services signals availability changes e.g. HR "not available when device not attached to wrist" [A]. Whether W4 exposes the sensor to 3rd parties: test with `getSensorList` | UNVERIFIED (same approach) | UNVERIFIED (same approach) | UNVERIFIED: no official wear-state field found; bug report shows SpO2 value persisting ~4 min off wrist [T] | UNVERIFIED | UNVERIFIED | Vendor's own fall product claims a wear-status requirement before alerting [S]; app-level API UNVERIFIED |
| Accelerometer and gyroscope access | CONFIRMED hardware: accelerometer, gyro, barometer, geomagnetic, light + BioActive sensor [S]. API: standard `SensorManager` [A]; rate capped at 200 Hz without HIGH_SAMPLING_RATE_SENSORS permission [A]. Samsung SDK accelerometer 25 Hz continuous [S] | CONFIRMED (Wear OS standard, same caveats) | CONFIRMED hardware incl. barometer/magnetometer [S]; standard `SensorManager` [A] | RESTRICTED: opt-in via `registerSensorDataListener`; gyro up to 100 Hz documented per forum, one fenix 7 Pro capped accel at 25 Hz [T] | CONFIRMED (vendor): six-axis sensor, fall detection, "drops, falls, vibrations, G-forces" [S]; raw API UNVERIFIED | UNVERIFIED (optional fall detection only mentioned) [S] | CONFIRMED for WearIntell fall product: 52 Hz default IMU, +/-8 g, Bosch BMP585 barometer [S]. Same hardware as any "Delya" device UNVERIFIED |
| Sensor sampling rates | See above: Samsung SDK HR 1 Hz, accel 25 Hz [S]; generic SensorManager up to 200 Hz without extra permission, device-dependent [A] | Same | Same generic [A]; device-specific UNVERIFIED | Accel 25 Hz observed, gyro up to 100 Hz claimed [T] | UNVERIFIED | UNVERIFIED | 52 Hz IMU default [S] |
| Samsung-specific data rights note | Samsung SDK terms: data "for fitness and wellness only, not diagnosis or treatment" [S]. Matters for a safety product. Needs legal read | Same | n/a | Garmin brand guidelines require Garmin attribution on commercial use of device data shared beyond an app [S]; Garmin Health SDK = separate enterprise licence [S][T] | n/a | n/a | n/a |

## 3. Audio, voice, background execution

| Capability | W4 | W9 / Ultra2 | PW5 | GAR | MBS | A80 | DEL |
|---|---|---|---|---|---|---|---|
| Mic and speaker for third-party apps | CONFIRMED hardware (speaker + mic present on Watch4 incl. BT models for BT calling; not source-checked this session = UNVERIFIED text). Wear OS standard `AudioRecord`/media APIs require RECORD_AUDIO runtime permission [A] | CONFIRMED (Wear OS standard) | CONFIRMED (Wear OS standard); speaker/mic hardware on spec page UNVERIFIED | NEW: Connect IQ SDK 9.3 (Oct 2026) adds Audio Capture (WAV/Ogg Opus, 8-44.1 kHz) + Output APIs, microphone permission. Listed devices include fenix 8/9, Forerunner 70/170/570/970, Venu 4, Venu X1, vivoactive 6, MARQ Gen 3, Approach S72; "having the API does not mean every watch has mic/speaker", check at runtime. Watch faces cannot use it. None of the LTE-only older models (Forerunner 945 LTE) listed [T, not Garmin page] | CONFIRMED (vendor): "two-way voice" [S]; app-level audio access UNVERIFIED | CONFIRMED (vendor): "voice calls" [S]; speaker/mic quality, loudness UNVERIFIED | CONFIRMED (generic): two-way calling for caregiver contact [S]; model-specific UNVERIFIED |
| Background app execution | RESTRICTED. Android FGS rules [A]: from Android 14 each FGS needs a declared type. `health` FGS using body sensors cannot start from background unless BODY_SENSORS_BACKGROUND (API 33-35) / READ_HEALTH_DATA_IN_BACKGROUND (API 36) is granted. Passive Health Services registrations do not persist across reboot; re-register via BOOT_COMPLETED + WorkManager (HS may take 10 s+ at boot) [A]. Samsung: Sensor SDK continuous trackers run until listener is unset, without waking the CPU [S] | Same, plus Wear OS 7 behaviour changes UNVERIFIED (not read) | Same as W9 | RESTRICTED: Background service via temporal events, never more than one per 5 min per app, may be delayed, tight memory [T-forum quoting SDK docs]. Audio recording stops when app leaves foreground (docs error) [T] | UNVERIFIED but open root Android suggests wide latitude (inference) | UNVERIFIED | UNVERIFIED |
| Voice conversation suitability | RESTRICTED. A `microphone` FGS cannot be started from background or from BOOT_COMPLETED (RECORD_AUDIO is while-in-use) [A]. So an alert-triggered or remote-triggered voice session needs user interaction, or telecom/phone-call route (`phoneCall` FGS needs MANAGE_OWN_CALLS or dialer role) [A]. `systemExempted` FGS exists for apps holding ROLE_EMERGENCY, Device Owner or device admin [A]; whether a watch app can obtain ROLE_EMERGENCY = UNVERIFIED. Speaker loudness for frail users UNVERIFIED | Same constraints | Same constraints | RESTRICTED: mic capture foreground-only, no telephony API found [T]. LTE API reported on some models [T]. Not suitable for hands-free two-way voice as documented | Plausible (vendor says two-way voice, open Android), requires bench test | Vendor 2-way call; full-duplex quality UNVERIFIED | Vendor 2-way call; UNVERIFIED |

## 4. Hardware, power and lifecycle

| Capability | W4 | W9 / Ultra2 | PW5 | GAR | MBS | A80 | DEL |
|---|---|---|---|---|---|---|---|
| Processor and RAM | Exynos W920 dual-core 1.18 GHz, 1.5 GB RAM, 16 GB [S][T] | Watch9: Qualcomm SDW6100 ("Snapdragon Wear Elite"), 5 cores, 3 nm, up to 2.1 GHz, 2 GB RAM, 32 GB [S per Samsung spec sheet snippet]. Ultra2: same chip, 2 GB RAM, 64 GB [S][T]. (Watch8: Exynos W1000 5-core, 2 GB, 32 GB [S].) | Snapdragon W5 Gen 2 + Cortex-M55; 64 GB eMMC; RAM 2 GB per Google help page snippet [S], others say 3 GB [T]. UNVERIFIED which is right. (PW4: W5 Gen 2, 2 GB, 32 GB [S].) | Not published as RAM; Connect IQ apps get small per-app memory budgets set per device (older figures e.g. 92 kB watch face, 28 kB data field on fenix 5) [T] | Quad-core T310 Arm Cortex 2.0 GHz, 2 GB RAM, 32 GB storage [S]; Android version UNVERIFIED (older "Infinity Watch" from infinityiot.org is Android 4.4.4 with 512 MB, and is probably a different product) [S] | UNVERIFIED (headline lacks chipset) | UNVERIFIED |
| Battery capacity | 40 mm 247 mAh; 44 mm 361 mAh (Samsung spec text via search) [S] | Watch9: 390 mAh (40) / 445 mAh (44) [S]. Ultra2: 800 mAh [S]. One source lists 390 for both Watch9 sizes [T] | PW5: 332 mAh (41) / 465 mAh (45) [S] (PW4: 325 / 455 mAh [S]) | Model-specific, not collected. Venu X1 claim up to 8 days (2 days AOD) [T] | 1550 mAh [S] | 800 mAh [S] | UNVERIFIED |
| Realistic runtime (continuous HR + fall detection + LTE) | UNVERIFIED. No vendor figure; needs bench test. Old 247-361 mAh cells after 5 years likely degraded (inference) | Samsung claims 30-40 h (Watch9) [S]; Ultra2 up to 60 h AOD on, review 96 h AOD off [S]. Not representative of IRA CARE load | Google: up to 30 h (41) / 40 h (45) AOD; Battery Saver 48 / 72 h [S] | Vendor smartwatch claims only [T]; with mic/LTE load UNVERIFIED | Vendor marketing 120 h; own spec sheet typical 24-72 h [S]. Use the lower range | UNVERIFIED | UNVERIFIED |
| Security update policy | Samsung policy since Watch4: 4 OS upgrades + 5 years security patches [T-press]. Watch4 launched 2021, so 5-year window nominally ends about 2026 (inference). Last confirmed major OS seen: Wear OS 5 / One UI 6 Watch, Oct 2024 patch (Dec 2024 press) [T]. Current patch level UNVERIFIED. Treat as at/near end of support | Reported 5 OS upgrades + 5 years security for Watch9/Ultra2 (to 2031) [T-press citing Samsung to SamMobile]; one outlet says not formally documented as of 29 Jul [T] | Google: at least 3 years from US Store availability; PW5 listed "October 2026 to October 2029" [S Google help page]. PW4: Oct 2025 to Oct 2028 [S] | UNVERIFIED (no published policy found) | UNVERIFIED | UNVERIFIED | UNVERIFIED |
| Water / form factor | not collected | Ultra2 IP69K 10 ATM [S] | 5 ATM + IP68 [S] | n/a | IP67, 53x47x15 mm, 40 g [S] | IP67/IP68 "selected models" (generic) [S] | UNVERIFIED |

## 5. Integration, commercial and regulatory

| Capability | W4 | W9 / Ultra2 | PW5 | GAR | MBS | A80 | DEL |
|---|---|---|---|---|---|---|---|
| Backend integration options | Own standalone Wear OS app syncing over Wi-Fi/LTE (HTTPS, FCM etc.). Standard Android networking [A]. Samsung Health Data SDK is phone-side processed data; separate partner request [S] | Same | Same | Companion SDK (phone), Connect IQ web requests, Garmin Health API (cloud, business-only programme) [S] | Vendor cloud + mobile app (iOS/Android) + web interface; Android SDK mentioned [S]. Open Android = own app can call own backend (inference) | "Server protocol support", cloud platform, custom firmware and API access offered [S]; protocol documentation not public | OEM/ODM "API/SDK and platform integration" service [S]; no public docs |
| Commercial SDK terms | Samsung Health Sensor SDK: partner approval before distribution; dev-mode only for testing; wellness-only data use [S]. Terms text not read | Same | Standard Google Play/Wear OS terms; none read | Connect IQ Developer Agreement (updated Aug 2024) [S]; Garmin Health SDK = enterprise licence, free evaluation then fee/minimum device order [T]; companion-SDK commercial redistribution question unresolved [S] | UNVERIFIED | UNVERIFIED | UNVERIFIED |
| Supplier support | Samsung Business / Knox channels. Watch4 end-of-life, support UNVERIFIED | Samsung UK Business listing exists (e.g. /uk/business/watches) [S] | Google Store / Google for business: UNVERIFIED | Garmin Health enterprise (B2B) sales [S] | UK company (MediBioSense Ltd, Doncaster) [S][T]; support SLAs UNVERIFIED | Shenzhen OEM, MOQ pricing; SLA UNVERIFIED | Shenzhen OEM/ODM (Longhua / Bao'an offices) [S]; SLA UNVERIFIED |
| Regulatory (device itself) | UNVERIFIED (CE/UKCA radio marking presumed as consumer product, not checked). Samsung ECG/BP app availability in UK announced 2021 [T]; MHRA/UKCA status not checked | UNVERIFIED (same). Samsung states features are wellness | UNVERIFIED for CE/UKCA. Loss of Pulse Detection: FDA clearance Feb 2025 (Fitbit LLC registrant), earlier live in UK/EU [S]; Google ECG app UK availability inconsistent [T]. These are features, not the watch as a care alarm | UNVERIFIED (consumer sports devices) | Vendor states Infinity is "a connected healthcare wearable, not currently certified as a medical device" [S]. Evidence page lists VitalPatch (FDA cleared, CE Class IIa) and MBS LifeStone (CE Class IIa) but not Infinity [S]. MHRA registration not found [S] | UNVERIFIED. Galaxtecc pages mention CE/FCC/RoHS OEM certification services generically [S]; A80 certificates not seen | UNVERIFIED |
| Indicative cost (GBP, approx) | UNVERIFIED (discontinued, no current price found) | Watch9 BT 40 mm "from GBP 349" UK [T]; LTE UK price not retrieved (Samsung UK pages rendered no price in snippet); Samsung Ireland 44 mm LTE EUR 489 [S]. Ultra2 LTE GBP 649 (Samsung UK shop snippet) [S]. Date: Dec 2026. Plus carrier plan, typically from about GBP 5 per month [T] | PW5 41 mm about GBP 369, 45 mm about GBP 399 (Expert Reviews, LTE status unclear) [T]. PW4 LTE: GBP 449 at EE, from GBP 349 (41 mm LTE) PriceSpy [T] | Venu X1 launch RRP GBP 679.99 (no LTE) [T]; Forerunner 945 LTE UK price UNVERIFIED (sold in sales/discontinued) | UNVERIFIED (no price published) | UNVERIFIED for A80. A different Galaxtecc no-screen anti-fall product shows US$36 at 10-999 units [S]; do not apply | UNVERIFIED |

---

## 6. Device notes and key risks for IRA CARE

### Galaxy Watch4 (SM-R860 40 mm BT / SM-R870 44 mm BT; SM-R865/R875 LTE)
- Only R865/R875 satisfy "independent 4G". BT models cannot meet the requirement.
- Oldest hardware (1.5 GB RAM, small battery, Wear OS 5 as last confirmed major OS). 5-year security window appears to be ending about now (inference). Poor candidate for new rollout, possible only as a pilot reference.
- Samsung Health Sensor SDK supports Watch4+ but gates distribution behind partner approval.

### Samsung Watch9 / Watch Ultra2 (and Watch8)
- Strongest documented Wear OS candidate for software depth and update policy, but constraints inherited from Wear OS are real: no background microphone start, SpO2 on demand only through gated Samsung SDK, SpO2 absent from Health Services [A].
- LTE needs carrier eSIM plan; number-share behaviour varies by carrier (phone off case).
- Knox Manage gives fleet app deployment for Wear OS 4+ watches (per Samsung docs snippet); verify Watch9/Ultra2.
- Chip identity (Qualcomm SDW6100, 5 cores) comes from search summary of Samsung spec page; one pre-launch rumour said Exynos. Confirm on Samsung page.

### Pixel Watch 5 (and 4)
- Clear 3-year update guarantee (to Oct 2029 for PW5) [S]. Shorter than Samsung's reported 5.
- LTE presence per SKU needs confirming. RAM 2 GB vs 3 GB conflict.
- No gated sensor SDK equivalent to Samsung's found; SpO2 / off-wrist third-party access UNVERIFIED. No enterprise management channel found.

### Garmin Connect IQ
- Not a general Android platform. Sandboxed Monkey C apps, small memory, background limited to one temporal event per 5 min (forum quoting SDK) [T], mic only foreground, no raw PPG.
- LTE: essentially not available for third-party apps on most models. Forerunner 945 LTE is Cat-M1, safety/tracking only. LTE API in SDK 9.3 reported on fenix 8 Pro / fenix 9 / MARQ Gen 3 (inReach LTE), from Garmin Rumors (not Garmin).
- Venu X1 and vivoactive 6: have mic/speaker API in 9.3 but no cellular found.
- Strategic: suitable for a "wearable-as-sensor feeding a phone" design only, not a standalone voice-capable care alarm. Garmin Health SDK (enterprise licence) is a separate and more relevant route for raw data.

### MediBioSense Infinity
- Closest to the IRA CARE hardware brief on paper: rooted open Android, 4G + eSIM, 2 GB / 32 GB, 1550 mAh, HR/SpO2/temp, six-axis fall detection, SOS, two-way voice, IP67, UK supplier.
- BUT: vendor says not a medical device; typical battery 24-72 h not 120 h; Android version, security patch cadence, FOTA, band list and UK network approval are all undocumented. Rooted/open device raises MDM, Play Protect and data-protection questions.

### GALAX A80 (Galaxtecc)
- A Chinese OEM catalogue SOS watch. Very little device-level documentation. "Server protocol" integration implies the vendor's protocol/platform, so IRA CARE may need to integrate to the protocol, not run its own app. Third-party app installation UNVERIFIED.
- Battery 800 mAh, 1.83 in screen, physical SOS button, optional fall detection [S].

### Delya Medical
- ODM manufacturer (Shenzhen) rather than a consumer-facing product. Only public detail is the WearIntell fall-detection content (52 Hz IMU, barometer-assisted false-alarm logic, wear status check, 10 s cancel). No model, spec sheet, certificate or SDK doc found. Everything else UNVERIFIED.

### Cross-cutting design implications (from [A] sources)
1. A care alarm needing a voice call triggered remotely must not rely on starting a `microphone` FGS from the background on Wear OS. Needs user tap, phone-call/telecom route, or an emergency-role route to confirm with Google/Samsung.
2. Do not assume SpO2 is continuously available to a third-party Wear OS app.
3. Boot-persistence: passive HR registrations are lost on reboot and need a BOOT_COMPLETED + WorkManager re-registration path (with possible 10 s+ delay).
4. Off-wrist: must be proved per device via `getSensorList` for `TYPE_LOW_LATENCY_OFFBODY_DETECT` plus HR availability callbacks.

---

## 8. Sources

### Fetched directly [A] (authoritative, developer.android.com)
- https://developer.android.com/health-and-fitness/health-services
- https://developer.android.com/training/wearables/health-services/passive
- https://developer.android.com/training/wearables/health-services/active-data/measure-client
- https://developer.android.com/reference/kotlin/androidx/health/services/client/data/DataType
- https://developer.android.com/reference/android/hardware/Sensor
- https://developer.android.com/develop/background-work/services/fgs/service-types
- https://developer.android.com/training/wearables/apps/standalone-apps

### Manufacturer / vendor pages seen only via search-result summaries [S] (not opened; re-verify)
- Samsung Health Sensor SDK: https://developer.samsung.com/health/sensor , /health/sensor/faq.html , /health/sensor/guide/data-specifications.html , /health/sensor/guide/developer-mode.html
- Samsung Watch9/Ultra2 specs and support: https://www.samsung.com/sg/mobile/mobile-phone-buying-guide/galaxy-watch9-watch-ultra2-specs-features/ , https://www.samsung.com/uk/support/mobile-devices/compare-galaxy-watch-models/ , https://news.samsung.com/global/samsung-galaxy-watch-ultra2-and-watch9-your-health-companion-on-the-wrist
- Samsung UK shop pages: https://www.samsung.com/uk/watches/galaxy-watch/galaxy-watch9-44mm-graphite-lte-sm-l355fzkaeub/ , https://www.samsung.com/uk/watches/galaxy-watch/galaxy-watch-ultra2-titanium-silver-lte-sm-l715fzsaeub/
- Samsung Watch4 launch spec: https://news.samsung.com/global/galaxy/galaxy-watch4
- Samsung Knox: https://docs.samsungknox.com/admin/knox-manage/original-console/quickstart-guides/manage-wear-os-devices/ , https://docs.samsungknox.com/admin/knox-manage/configure/devices/enroll-devices/enroll-a-wear-os-device
- Google Pixel Watch 5 spec page: https://store.google.com/us/product/pixel_watch_5_specs?hl=en-US ; Google help specs: https://support.google.com/googlepixelwatch/answer/12651869 ; update policy: https://support.google.com/product-documentation/answer/12799779
- Google Pixel Watch 4 spec page: https://store.google.com/us/product/pixel_watch_4_specs?hl=en-US
- Garmin Connect IQ docs: https://developer.garmin.com/connect-iq/api-docs/Toybox/Sensor/Info.html , https://developer.garmin.com/connect-iq/api-docs/Toybox/Sensor.html , https://developer.garmin.com/downloads/connect-iq/sdks/agreement.html , https://developer.garmin.com/connect-iq/monetization/app-sales/ , https://developer.garmin.com/health-sdk/overview/ , https://developer.garmin.com/health-sdk/questions-answers/ , https://developer.garmin.com/gc-developer-program/program-faq
- MediBioSense: https://medibiosense.com/solutions/infinity , https://www.medibiosense.com/mbs-infinity/ , https://medibiosense.com/evidence , https://medibiosense.com/about
- Galaxtecc (GALAX): https://galaxtecc.com/ , https://galaxtecc.com/products/oem-anti-fall-gps-smart-watch-elderly-health-monitoring-sdk-api/ , https://galaxtecc.com/eu-market-compliance-4g-sos-smartwatch-oem/ , https://galaxtecc.com/android-smart-watch-manufacturer-customization-options/
- WearIntell (Delya Medical): https://wearintell.com/fall-detection-watch/ , https://wearintell.com/oem-odm-smart-watch/ , https://wearintell.com/standalone-4g-medical-alert-smartwatch-requirements/

### Third-party / press / forum [T] (lowest confidence)
- GSMArena: https://www.gsmarena.com/samsung_galaxy_watch9-review-2988.php , https://www.gsmarena.com/samsung_galaxy_watch_ultra2-review-2986.php , https://www.gsmarena.com/google_pixel_watch_5-14860.php , https://m.gsmarena.com/samsung_galaxy_watch4-11045.php
- Watch9 launch/price/policy: https://www.digitaltrends.com/wearables/galaxy-watch-9-brings-a-new-chip-bigger-batteries-one-ui-9-watch-and-a-hefty-asking-price/ , https://9to5google.com/2026/07/23/samsung-galaxy-watch-9-five-years-wear-os-updates/ , https://www.sammobile.com/news/samsung-gives-newest-galaxy-watches-longer-software-support/
- Pixel Watch 5: https://www.androidcentral.com/wearables/google-pixel-watch-5 , https://the5krunner.com/2026/06/04/pixel-watch-5-release-date-specs-leaks/ , https://www.expertreviews.co.uk/beauty-wellness/wearables/the-pixel-watch-5-is-here-but-hold-fire-on-the-upgrade
- Pixel Watch 4 UK pricing: https://ee.co.uk/products/google-pixel-watch-4-lte-sim-free , https://pricespy.co.uk/product.php?p=14989548
- Watch4 Wear OS 5: https://www.androidcentral.com/apps-software/the-samsung-galaxy-watch-4-is-the-latest-smartwatch-to-get-wear-os-5
- Garmin SDK 9.3 audio/LTE: https://gadgetsandwearables.com/2026/10/23/garmin-connect-iq-9-3-audio-api/ , https://garminrumors.com/connect-iq-sdk-9-3-microphone-speaker-lte/ , https://www.androidpolice.com/garmin-third-party-smartwatch-apps-get-mic-and-speaker-access/
- Garmin LTE models: https://gadgetsandwearables.com/answers/garmin-watches-with-lte/ , https://wiki.garminrumors.com/Forerunner_945_LTE , https://forums.garmin.com/sports-fitness/running-multisport/f/forerunner-945-lte/412889/is-lte-connectivity-still-supported-in-uk
- Garmin background/sensor forum posts: https://forums.garmin.com/developer/connect-iq/f/discussion/5443/background-temporal-event , https://forums.garmin.com/developer/connect-iq/f/discussion/346428/garmin-sensor-data-finally-catching-up-to-apple , https://forums.garmin.com/developer/connect-iq/i/bug-reports/activity-info-currentoxygensaturation-seems-to-return-a-bogus-value
- Garmin Venu X1: https://www.techradar.com/health-fitness/smartwatches/garmin-venu-x1-revealed-meet-the-surprise-new-apple-watch-ultra-2-rival-with-garmins-biggest-display-yet
- Samsung ECG/BP UK: https://news.samsung.com/uk/blood-pressure-and-electrocardiogram-tracking-is-coming-to-galaxy-watch3-and-galaxy-watch-active2-in-the-uk
- Google loss of pulse FDA: https://blog.google/feed/pixel-watch-3-loss-of-pulse-detection-fda/
- UK eSIM watch carriers: https://smartwatch-straps.co.uk/blogs/blog/can-i-make-calls-from-my-smartwatch-without-a-phone , https://eu.community.samsung.com/t5/wearables/making-and-receiving-calls-plus-payments/m-p/7274941/highlight/true

### Not reachable / not queried (should be done before any procurement decision)
- MHRA device registration (DORS) and GMDN, FDA 510(k)/registration database, EUDAMED, UKCA/RED certificates, manufacturer declarations of conformity.
- Network allow-listing needed for a re-verification pass: samsung.com, developer.samsung.com, store.google.com, support.google.com, garmin.com, developer.garmin.com, medibiosense.com, galaxtecc.com, wearintell.com, gov.uk, fda.gov, ec.europa.eu.
