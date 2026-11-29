# What is not verified, and what each item waits for

Generated from `docs/progress/requirements.json` and `docs/progress/VERIFICATION_MATRIX.md`.

Of 258 requirements: **124 verified**, **52 accepted** (working, with unit, build or browser evidence, not yet integration-verified), **28 implemented** (the code or document is in place; a review or a run is missing), **54 blocked** (cannot progress without something outside the project), 0 not started.

Nothing here waits on work this environment can do, except the rows marked **in CI now** and F7.f (hourly
activity summaries: possible on the emulator once an hour has passed on its clock, not yet built). C-5.a and
C-18.a need a voice, which the emulator cannot give; the Galaxy Watch test (step 8) covers the fall countdown.

## Implemented: built, waiting for a review or a run (28)

| ID | Area | Requirement | Missing |
|---|---|---|---|
| C-13.d | external | DPIA updated to cover the platform speech recognisers | a data protection officer's review of the updated DPIA (speech recognisers) |
| E6.b | external | Qualcomm dependency register (14 supplier components) | Qualcomm supplier access (NDA) to confirm the 14 supplier components |
| F1.a | external | Dataset licence register re-verified row by row against the original source | a person reading the SisFall laboratory page (down on 27 and 29 November); the other 50 sources agree or are recorded (owner's browser check, 29 November 2026) |
| F1.c | external | Permission requests drafted for KFall, FallAllD, SisFall and UMAFall | the owner sending the drafted permission requests to the KFall, FallAllD, SisFall and UMAFall authors |
| F1.g | external | UMAFall terms reconciled (CC BY 4.0 against a CC BY-NC record) | the 'dataset provenance (manual)' workflow on main: UMAFall version 8 downloaded with its checksum recorded (every figshare version reads CC BY 4.0; the non-commercial record no longer exists) |
| G4.b | external | Hosting proposal and cost model | the owner's hosting and spending decision |
| H1–H4.d | external | Qualcomm engagement document | Qualcomm engagement (the owner contacting Qualcomm) |
| H1–H4.g | external | Certification roadmap (UKCA, RED, battery, SAR, IP68, PSTI) | a certification body or test lab (UKCA, RED, SAR, IP68, PSTI) |
| I.a | external | Intended purpose statement | a clinical safety officer's and an MHRA adviser's review of the intended purpose |
| I.b | external | Claims register (every claim in product, store and marketing text, with evidence) | a clinical safety officer's and legal review of the claims register |
| I.c | external | Clinical safety case and hazard log (DCB0129 structure) | a qualified clinical safety officer's review and sign-off of the safety case and hazard log (DCB0129) |
| I.d | external | Data protection impact assessment | a data protection officer's review of the DPIA |
| I.e | external | Pilot protocol | a clinical safety officer's review of the pilot protocol, and a pilot site |
| I.f | external | DTAC answers | an NHS reviewer for the DTAC answers |
| I.g | external | Incident and complaints process | a clinical safety officer's and the owner's adoption of the incident and complaints process |
| I.h | external | Privacy policy and terms of use | legal review of the privacy policy and terms of use |
| L.a | external | Endorsement evidence pack assembled, every claim linked to its evidence | the reviewers above (clinical safety, data protection, legal) before the evidence pack can be final |
| L.b | external | GO / NO-GO decision recorded per area with its evidence | the owner's GO / NO-GO decision, after the reviews |
| H1–H4.a | hardware | Watch blueprint: dimensioned drawings, 3D model, internal stack | an ODM or hardware engineer reviewing the blueprint against a real design |
| H1–H4.b | hardware | Candidate components list | supplier quotes and samples for the candidate components |
| H1–H4.c | hardware | Sensor evaluation plan (bench method, reference instruments, pass criteria) | prototype hardware and reference instruments for the bench evaluation |
| H1–H4.e | hardware | ODM specification | an ODM to receive and quote the specification |
| H1–H4.f | hardware | EVT / DVT / PVT roadmap with exit criteria | an ODM and a board to run EVT against the roadmap |
| E1.a | os | Five-layer architecture (app, launcher, system image, firmware, production OS) written down with what exists | an AOSP build host (about 400 GB disk, 64 GB RAM) to build and boot the layers the architecture describes |
| E2.f | os | Boot animation frames produced and shown at boot | an AOSP build host to build the image and show the boot animation at boot |
| G1.c | software | GPU profile (compose) for the local model chain | a machine with an NVIDIA GPU to start the GPU compose profile |
| G4.a | software | Single-machine deployment guide with backups and updates | the owner running the 'deployment guide (manual)' workflow on main |
| J.c | software | Presenter guide | the owner's sign-off of the presenter guide (J.c) |

## Accepted: working, verification waits on (52)

### watch emulator journey on CI (5)

| ID | Requirement | Route |
|---|---|---|
| C-5.a | A negative, a doubt or trouble never ends the watch fall countdown as OK (A4b) | a synthetic fall's countdown answered with a doubt: the alert must stay open |
| C-18.a | Watch text-to-speech: time limit, volume restored, one at a time (D2) | watch text-to-speech runs on the emulator; checking the time limit and the restored volume needs a journey step |
| C-20.a | Offline queue writes are atomic and survive a crash; unreadable lines are reported (D5) | **in CI now** (pull request 136): kill the app mid-write on the emulator; the queue is intact after restart |
| F7.d | Activity inference integrated in the watch app | **in CI now** (pull request 136): activity inference on the emulator with replayed motion |
| F7.f | Activity estimate summarised into hourly periods on the watch and sent only under the activity-sharing consent | hourly summaries sent only under consent, from the emulator (the server half is browser-verified, F7.i) |

### a physical watch or phone (7)

| ID | Requirement | Route |
|---|---|---|
| C-12.a | Phone Talk client reads the NDJSON stream incrementally (expo/fetch) | expo/fetch streaming is the native client; the web build uses the browser's fetch, so a browser run would not exercise it |
| C-13.a | Phone speaks IRA's answer (speech out) | text-to-speech on a phone |
| C-13.b | Phone listens for one utterance and keeps no recording (speech in) | a microphone on a phone |
| C-15.a | Push token is unregistered on sign-out, and being offline does not block sign-out | push tokens need Firebase or APNs on a device; the web build has no push |
| C-17.a | Watch speech recognition: one listener at a time, destroyed on every path, crash recovery (D1) | the emulator has no speech recogniser to drive |
| C-19.c | Watch storage never falls back to plain text for sensitive data when sealing fails; Help is still queued, minimised (D9) | a sealing failure needs a Keystore fault, which only a device's TEE or a test double gives |
| D1.a | Watch check-ins by voice and touch | touch is shown on the emulator; voice needs a microphone |

### the AOSP build host (Cuttlefish) (17)

| ID | Requirement | Route |
|---|---|---|
| D1b.a | AOSP flavour builds and unit-tests with no Google service dependency | the AOSP flavour on Cuttlefish |
| D1b.b | Platform layer behind interfaces (one app for Wear OS and AOSP) | the AOSP flavour on Cuttlefish |
| E2.a | Cuttlefish product makefile and product registration |  |
| E2.b | Privileged prebuilt watch app with a privapp allowlist that matches the manifest |  |
| E2.c | First-boot permission grants (proposal) |  |
| E2.d | Framework overlay |  |
| E2.e | Boot animation specification |  |
| E2.g | Cuttlefish build script refuses on low resources and never downloads without the opt-in | the resource refusal itself is host-checked |
| E2.j | Launcher: watch app is the HOME activity in the aosp flavour, with lock-screen attributes |  |
| E2.k | Launcher: stock AOSP launcher removed from the image (overrides) |  |
| E2.m | Device-owner policy app: developer options and factory reset behind an administrator | the server half has database tests; the device-owner half needs the image |
| E2.o | Deployment-administrator instructions: an authority no care role implies, signed single-use instructions from a closed list, revocation and audit, verified and applied by the watch's policy | the server half has database tests; the watch collecting an instruction needs the image or a device |
| E3.a | Sensor HAL contract (types, units, rates, batching, wake) |  |
| E3.c | Simulated sensors HAL driver: heart rate |  |
| E3.d | Simulated sensors HAL driver: accelerometer and gyroscope |  |
| E3.e | Simulated sensors HAL driver: off-body detection |  |
| E6.a | OS build instructions, every step marked as not run | build instructions are proved by running them |

### a staging server (4)

| ID | Requirement | Route |
|---|---|---|
| G1.d | HTTPS reverse proxy configuration | HTTPS through Caddy with a real certificate needs a domain; the deployment-guide workflow runs it on localhost |
| G2.g | Outage drills on staging after the remediation | drills on staging |
| G2.h | Encrypted off-site backups with a restore drill | an off-site bucket |
| G4.c | Operations runbooks (incident, restore, key rotation) | the provider-key rotations and the compose wrappers |

### a reviewer (1)

| ID | Requirement | Route |
|---|---|---|
| C-22.c | System-wide security review of the integrated stack (threat model, secrets, dependencies, transport) | a system-wide security review: an independent reviewer (C-22.d is the penetration test) |

### not an integration target (18)

complete as accepted: a document, a CI run or a model card, with no end-to-end test to run (its integration evidence, where there is one, is its own requirement)

| ID | Requirement | Route |
|---|---|---|
| C-10.a | Person record refreshes every 30 s and says when it last updated (B1) | its browser verification is its own row, C-10.d (verified); counting the same run twice would inflate the measure |
| D2.f | Phone app typecheck and tests in CI | a CI build-and-test job: its evidence is the job |
| D3.j | Dashboard typecheck, tests and production build in CI | a CI build-and-test job: its evidence is the job |
| D4.a | One capability list held by backend, watch and dashboard | one list in three code bases: a consistency check, already a unit test |
| F1.b | Model-weight licence register for every shipped or downloaded model | a licence register: re-read at source (LICENCE_SOURCE_CHECK.md) |
| F2.d | New versioned care-conversation dataset | a dataset: its checks are its tests |
| F3.c | Heart model card | a model card: its numbers are model evaluations already cited |
| F4.d | SisFall-trained model kept out of every build, debug included, and the OS image (D-077, D-082) | an exclusion from builds: checked in every build |
| F4.i | Confirmation stage after a suspected fall: a still wrist is always asked, a wrist that kept its orientation with the hand carrying on or a burst of impacts is not; off: it failed its gate on the permitted recorded falls (D-110) | switched off after failing its gate twice (D-110, D-113): nothing to verify in the product |
| F7.a | Wrist IMU activity dataset with a licence that allows commercial use selected | a dataset choice |
| F7.e | Activity model card | a model card |
| F8.a | Speech engine licences reviewed (OmniVoice is CC BY-NC) | a licence review |
| G1.b | API and dashboard Docker images rebuilt and checked in CI | image builds in CI; running them is the deployment-guide workflow (G4.a) |
| K.a | Backend unit suite on integrated main | a CI suite |
| K.c | Dashboard, phone and watch builds on integrated main | CI builds |
| K.d | Licence check of shipped dependencies | a licence check |
| K.e | Secret scan in CI | a CI scan |
| L.c | Final evidence pack index generated from requirements.json | a generated index |

## Blocked: cannot progress without (54)

| ID | Area | Requirement | Waits for |
|---|---|---|---|
| F3.d | ai | Learned candidate selection shipped in the product | a watch that gives the app raw PPG (the IRA watch's sensor HAL, E3.f): current Wear OS watches give the app finished heart-rate values only, so no product path carries the PPG the learned selector reads |
| F3.e | ai | Heart-rate accuracy on the IRA watch and on older adults against an ECG reference | recordings from the IRA watch with an ECG reference |
| F4.g | ai | Fall detection on the IRA watch with simulated falls | a physical watch |
| F7.k | ai | Battery cost of activity estimation measured on the IRA watch | a physical watch |
| F8.c | ai | Recognition accuracy measured on a public older-adult speech set with a usable licence | a Mozilla Data Collective account whose terms the owner accepts (Common Voice 27.0 English is CC0 per Mozilla's catalogue); then a remote run of docs/ai/speech/OLDER_ADULT_EVAL_PLAN.md |
| F8.d | ai | Recognition accuracy on consented recordings of older people | consented recordings |
| F8.e | ai | Synthesis intelligibility checked with older listeners | consented listening sessions |
| C-22.d | external | Independent penetration test by a qualified tester | a contracted, qualified tester and the owner's approval to spend |
| D2.j | external | Google Play listing submitted | a Google Play developer account |
| D2.k | external | App Store listing submitted | an Apple developer account |
| E4.g | external | Release, platform and verified-boot key custody decided | the owner's key-custody decision |
| E6.d | external | Supplier access to the board support package | Qualcomm supplier access (NDA) |
| F1.d | external | KFall permission granted | the KFall authors |
| F1.e | external | FallAllD permission granted | the FallAllD authors |
| F1.f | external | SisFall terms confirmed by the authors (or the owner accepts the risk) | the SisFall authors, or the owner's risk decision |
| G3.e | external | Live delivery through a real provider | provider credentials and a decision to pay |
| G3.f | external | Monitoring-centre contract | a monitoring-centre contract |
| G4.d | external | Server rented and hosting agreed | the owner's approval to spend |
| I.i | external | Compliance documents updated against current MHRA and ICO guidance | the ICO's guidance pages (ico.org.uk, refused by the build environment's network) read by the operator's data protection officer; the MHRA half is done (read on gov.uk on 2026-11-25) |
| I.j | external | Clinical safety officer review and sign-off | a qualified clinical safety officer |
| I.k | external | MHRA qualification and classification confirmed | an MHRA regulatory adviser |
| C-19.b | hardware | Keystore key confirmed hardware-backed on the target watch | a physical watch with a TEE / StrongBox |
| D4.c | hardware | New sensors (SpO2, ECG, blood pressure) selected and validated | hardware and clinical validation |
| E3.f | hardware | Real sensors HAL implementation on the target board | the target board and its BSP |
| E4.h | hardware | Hardware root of trust: fused key hash and locked bootloader | the target board and supplier signing process |
| E4.i | hardware | Tamper-evident rollback storage (RPMB) enforced by the bootloader | the target board |
| E4.j | hardware | Attestation-key provisioning and eSIM profile download | the target board, suppliers and an eSIM provider |
| H1–H4.h | hardware | Physical prototype built | an ODM and money |
| H1–H4.i | hardware | Sensor bench evaluation on prototype hardware | prototype hardware |
| H1–H4.j | hardware | EVT build and tests | an ODM, a board and money |
| E2.h | os | Cuttlefish image built | an AOSP build host (about 400 GB disk, 64 GB RAM) |
| E2.i | os | Cuttlefish image boots with the IRA app preinstalled (record of the boot) | an AOSP build host |
| E2.l | os | Launcher: IRA as the home screen confirmed on a Cuttlefish boot | an AOSP build host |
| E2.n | os | Emergency UI available from the lock screen on the OS | an AOSP build host (about 400 GB disk, 64 GB RAM) to build and boot Cuttlefish |
| E4.a | os | Verified boot (AVB 2.0) configured and exercised on Cuttlefish with test keys | an AOSP build host (about 400 GB disk, 64 GB RAM) to build and boot Cuttlefish |
| E4.b | os | Keystore / KeyMint (software) used by the app on Cuttlefish | an AOSP build host (about 400 GB disk, 64 GB RAM) to build and boot Cuttlefish |
| E4.c | os | Signed A/B OTA package built and applied on Cuttlefish | an AOSP build host (about 400 GB disk, 64 GB RAM) to build and boot Cuttlefish |
| E4.e | os | Rollback protection indexes configured and an older image refused on Cuttlefish | an AOSP build host (about 400 GB disk, 64 GB RAM) to build and boot Cuttlefish |
| E4.f | os | Provisioning flow on Cuttlefish: device-owner policy and pairing at first boot | an AOSP build host (about 400 GB disk, 64 GB RAM) to build and boot Cuttlefish |
| E6.c | os | Build steps run on a build host and every name marked uncertain resolved | an AOSP build host |
| C-12.c | software | Streaming checked on a real phone | a physical watch or phone, and a device build |
| C-13.c | software | Phone speech in and out checked on a real phone | a physical watch or phone, and a device build |
| C-17.b | software | Watch speech recognition lifecycle checked on a physical watch | a physical watch or phone, and a device build |
| C-21.d | software | Unpair UI checked on a physical watch | a physical watch or phone, and a device build |
| C-23.e | software | Screen-reader pass (TalkBack, VoiceOver) on real devices | a physical watch or phone, and a device build |
| C-5.b | software | Fall-countdown voice handling checked on a physical watch | a physical watch or phone, and a device build |
| D1.j | software | Watch app run on a physical watch | a physical watch |
| D1b.c | software | Signed aospRelease APK produced | IRA's release signing key (owner's key-custody decision) |
| D2.i | software | Phone app run on a physical Android phone and iPhone | physical phones and device builds |
| G1.e | software | Staging environment on a rented server | the owner's approval to spend on a server |
| G2.e | software | 24-hour soak run with recorded numbers | a Linux server that stays up for 24 hours (a free GitHub runner stops at 6 hours); the 5.5-hour interim soak is the owner's 'wall-clock soak (manual)' workflow |
| G2.f | software | Capacity load test on a representative deployment | a representative server (owner's approval to spend) |
| J.f | software | The care-journey demo run on a physical watch and phone | a physical watch or phone, and a device build |
| K.h | software | Device runs of the watch and phone apps on integrated main | a physical watch or phone, and a device build |
