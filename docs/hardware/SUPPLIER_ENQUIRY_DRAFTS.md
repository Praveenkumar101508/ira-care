# Supplier enquiry drafts (NOT SENT)

Written 11 December 2026. **Nothing here has been sent.** Contacting a supplier is the founder's decision
(`docs/launch/FOUNDER_HANDOVER.md`, section B). One consolidated enquiry per supplier avoids asking the same thing twice. Each list is
what the desk research could not establish from public pages (`WEARABLE_COMPATIBILITY_MATRIX.md`). The founder adds the company
details and signs; the project does not name a legal entity it has not confirmed.

**Opening for any of them (edit before sending):** "We are developing a care-at-home safety application for older adults living alone
(a wrist-worn Help button, fall detection, check-ins and a family alert). We are assessing wearables for a supervised pilot in 2027.
These are factual questions; we are not yet placing an order. Please answer in writing, with document references where you can."

**Never state** that the product is, or is not, a medical device (it is unclassified: `docs/compliance/MHRA_ADVISER_QUESTIONS.md`), that
Ripcord Designs or any manufacturer has agreed to build anything, or that any approval has been given.

## Questions, by supplier

### Samsung (Watch4 R865/R875; Watch9; Ultra2; Watch8)
1. Current security patch level and committed end-of-security-support date for SM-R865/R875 (Watch4 LTE)? Is the 5-OS-upgrade / 5-year policy for Watch9/Ultra2 formally documented (URL)?
2. Samsung Health Sensor SDK partner approval: eligibility criteria, timelines, fees, whether a care-at-home safety use is allowed given the "fitness and wellness, not diagnosis or treatment" wording, and any restriction on continuous SpO2 or raw accelerometer use.
3. Is there a Samsung-sanctioned way for a third-party app to read SpO2 periodically in the background (not on demand only)?
4. Does the Wear OS build expose `TYPE_LOW_LATENCY_OFFBODY_DETECT` to third-party apps on each model?
5. Can a third-party Wear OS app obtain a role or exemption for starting microphone capture or a voice call from the background (e.g. emergency role) on One UI Watch?
6. Knox Manage / Knox Suite: supported models (Watch4, Watch9, Ultra2), kiosk lock, silent app install, OTA control, pricing per seat; B2B ordering terms and UK business pricing for LTE models.
7. UK carriers certified for watch LTE with independent operation when the phone is off or absent; can the watch hold its own independent number/plan with no phone (care-recipient with no smartphone)? Is a companion Android phone mandatory for setup and for recovery?
8. Regulatory statement: UK/CE/UKCA status of the watches, and whether Samsung permits use in an alarm/telecare product (intended-purpose / liability disclaimers).

### Google Pixel Watch 5 (and 4)
1. Which PW5 SKUs have active LTE in the UK; UK carrier list; independent plan without phone.
2. RAM (2 GB vs 3 GB) per official spec.
3. Third-party API for SpO2 and off-body detection; background limits for health FGS on Wear OS 7.
4. Enterprise/B2B channel, MDM and zero-touch / bulk provisioning for Pixel Watch; business pricing.
5. Satellite SOS availability in the UK and any API for apps.
6. Update guarantee page URL for PW5 (Oct 2029?) and what is covered (OS vs security).
7. Setup dependence on a companion Android phone, including replacement/recovery.

### Garmin
1. Which current models have independent cellular and can Connect IQ apps use it (SDK 9.3 LTE API: models, data allowance, subscription, UK availability)?
2. Can a Connect IQ app trigger voice conversation (two-way audio over LTE) or only record/play audio locally?
3. Background limits for apps (temporal events, memory) and whether foreground-only mic can be overridden for an emergency use.
4. Garmin Health SDK enterprise terms: raw HR/accelerometer streaming, fees, minimum device orders, whether care-alarm use is permitted.
5. Is there a documented off-wrist field? SpO2 spot-measurement cadence from apps.
6. Private/enterprise distribution of Connect IQ apps; commercial redistribution terms for Companion SDK; attribution requirements.
7. Published security-update policy and device support lifetime.

### MediBioSense Infinity
1. Datasheet: Android version/API level, security patch level and OTA/FOTA cadence, update policy and end-of-life commitment.
2. Is Google Play/GMS present? How are third-party apps installed and managed (MDM, signed APK, root implications)?
3. SDK documentation and terms (sample code, permission to use sensor APIs, SpO2 and HR sampling rates, raw accelerometer/gyro).
4. Off-wrist detection availability and API.
5. Modem and band list (UK EE/Vodafone/O2/Three, VoLTE), eSIM provisioning model, recommended carrier or MVNO, CE/UKCA radio certificates (RED), SAR.
6. Real-world battery under continuous HR + fall detection + LTE; charger/dock; battery replacement.
7. Regulatory: confirm statement "not currently certified as a medical device"; MHRA registration; plan or timeline for MDR/UKCA; ISO 13485/27001/DSPT; who is the legal manufacturer.
8. Speaker output level and mic performance for two-way voice; SOS press patterns configurable by third-party app.
9. Pricing (unit, volume, SDK/licence fees), MOQ, lead time, warranty, support SLA, UK stock.

### GALAX A80 (Galaxtecc)
1. Confirm exact model, datasheet and photos for "A80" (and the model on sale versus the anti-fall no-screen product).
2. OS (Android or RTOS), chipset, RAM/ROM, modem, LTE category and bands, UK network compatibility.
3. Is third-party app installation possible? If not, full documentation of the "server protocol" and API (auth, message formats, SOS, HR, fall events, voice).
4. Fall detection: algorithm, sampling rate, sensitivity levels, false-alarm statistics, wear detection.
5. Two-way voice: full-duplex, speaker loudness, VoLTE, auto-answer.
6. Certificates (CE RED, UKCA, RoHS, battery safety, MDR statement) for the exact model; UK Responsible Person; GDPR/data location of vendor servers.
7. Firmware update (OTA) policy and security patch support; MOQ, unit price in GBP, lead time, warranty.

### Delya Medical
1. Which product(s) are being proposed (model name, ODM vs branded) and the relationship between Delya Medical, WearIntell and any distributor.
2. Same technical list as A80 (OS, chipset, modem/bands, sensors incl. HR, SpO2, off-wrist, accelerometer/gyro, sampling rates, mic/speaker, battery).
3. SDK/API documentation, third-party app capability, backend integration model, data hosting.
4. Regulatory: CE/UKCA/RED, FCC, MDR classification (if any), ISO 13485 certificates, UK Responsible Person.
5. Pricing, MOQ, lead time, warranty, support SLA, security patch policy.

---
