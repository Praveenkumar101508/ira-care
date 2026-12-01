# Questions to answer before the pilot

Battery life, data management and cybersecurity: each with our current answer and its evidence,
or **open**. Written 1 December 2026. An "open" row is a precondition the pilot waits for.

## Battery life

| Question | Current answer | Evidence or status |
| --- | --- | --- |
| How long does the chosen watch last with IRA CARE running? | **Open.** Never measured on any physical watch | the Galaxy Watch 4 day test (item D15 of `docs/device/GALAXY_WATCH4_TEST_GUIDE.md`, pull request 181) or the probe's 8-hour test on a sample watch (`docs/hardware/REFERENCE_WATCH_PROBE.md`, pull request 180) |
| Does it last a waking day (16 hours) with margin? | **Open** | as above; the pilot needs 6 % an hour or less to end a day above 0 |
| What does IRA CARE itself cost in battery? | **Open** on a device; not estimated, because no figure would be honest without a measurement | F7.k is blocked on the IRA watch; a stand-in figure comes from D15 |
| What happens when the battery is low? | the watch reports its battery to the server; the dashboard shows it to carers | `STATUS.md` (watch row); checklist item 4b of `docs/evidence/device/GALAXY_WATCH4_TEST.md` |
| What happens when it runs out? | the dashboard shows the watch as not reporting; it never shows "All well" when it cannot vouch for it | `supracloud-jarvis/ira/tests/tenancy/test_care_delivery_db.py` |
| Charging routine for participants | agreed at the set-up visit; compliance measured | `docs/pilot/PILOT_PROTOCOL.md` sections 5 and 6 |

## Data management

| Question | Current answer | Evidence or status |
| --- | --- | --- |
| What data are collected, why, who sees them and for how long? | set out per item | `docs/compliance/DPIA.md` section 2; pilot additions in `docs/pilot/DPIA_OUTLINE.md` |
| Where are the data stored? | a UK-region server; **open** until one is rented (G1.e) | `docs/ops/HOSTING_PROPOSAL.md` |
| Are consent choices enforced, not just recorded? | yes: the product reads them before sharing health data or keeping transcripts | `supracloud-jarvis/ira/care/consent.py` and its tests |
| Retention and deletion | per-person retention (12 months by default, shortened for the pilot); erasure on withdrawal | `supracloud-jarvis/ira/care/retention.py`, `supracloud-jarvis/ira/core/privacy/erasure.py`, `supracloud-jarvis/ira/tests/tenancy/test_care_retention_db.py` |
| Backups | encrypted off site, restore proved byte for byte | `docs/evidence/staging/OFFSITE.md` |
| Separation between organisations and people | one database with forced row-level security per workspace; isolation tested adversarially | `docs/security/REVIEW.md`, `supracloud-jarvis/ira/tests/tenancy/` |
| Who is controller and who processor? | **open**: depends on the partner (IRA CARE as processor for a care provider, or controller for a direct pilot) | DPIA outline section 7 |
| Is any pilot data used to train models? | no, unless the participant separately consents | consent form item 11 |
| Speech | as set out in the product's DPIA, section 8 (which recognisers, where the audio goes, what is kept) | `docs/compliance/DPIA.md` section 8 |

## Cybersecurity

| Question | Current answer | Evidence or status |
| --- | --- | --- |
| Threat model | STRIDE threat model of the service | `docs/security/THREAT_MODEL.md` |
| Internal security review | done: isolation, rate limits, headers, signed callbacks | `docs/security/REVIEW.md` |
| Independent penetration test | **open**: needs a contracted tester and approval to spend (C-22.d) | `docs/endorsement/BUDGET_INPUTS.md` |
| Device tokens and pairing | single-use pairing codes valid 15 minutes; release builds of the watch refuse plain http (`watch/app/src/debug/AndroidManifest.xml` says only the debug build may reach a development server over http) | `supracloud-jarvis/ira/tests/tenancy/test_care_journey_db.py`; the bench firmware refuses plain http (pull request 180) |
| Keys on the watch held in secure hardware? | **open** on a physical watch (C-19.b) | checklist item D13 of the Galaxy Watch 4 guide (pull request 181) |
| Watch storage if the device is lost | sealed at rest; unpairing ends the token at once | `docs/security/REVIEW.md`; the storage-fault journey in `docs/evidence/emulator/WEAR_EMULATOR_JOURNEY.md` |
| Secrets in the repository | scanned on every change | `scripts/ci/gitleaks.sh`, `scripts/ci/check_staged_files.py` |
| Third-party components | software bill of materials and licence checks | `docs/security/sbom/` |
| Signed builds | **open**: release signing keys await the owner's key-custody decision (D1b.c, E4.g) | `docs/progress/OPEN_ITEMS.md` |
| Incident response | written process | `docs/compliance/INCIDENT_PROCESS.md` |
| Factory sample watches (route A) | **open**: firmware from a supplier may contain other apps or send data elsewhere; check installed packages and network traffic before any participant wears one | `docs/pilot/DPIA_OUTLINE.md` section 5 |
