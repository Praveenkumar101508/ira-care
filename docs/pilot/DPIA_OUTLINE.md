# DPIA outline for the pilot (UK GDPR)

**DRAFT OUTLINE for the operator's data protection officer to complete and sign.** The product's
own DPIA is `docs/compliance/DPIA.md` (the processing table, the risks and measures, speech
recognition, lawful basis). This outline adds what is specific to the pilot. It follows the ICO's
DPIA structure (Article 35 UK GDPR); the ICO's current guidance pages could not be read from the
build environment (I.i), so the officer checks the outline against them.

## 1. Why a DPIA is needed

The pilot processes **special category data** (health: heart rate, falls, wellbeing answers) of
**vulnerable people** (older people living alone), with **location** at an alert, using **new
technology**. Each of these is a reason for a DPIA under the ICO's list; together they make one
mandatory before the first participant.

## 2. Description of the processing (pilot additions)

| Data | Source | Purpose | Who sees it | Kept for | Notes |
| --- | --- | --- | --- | --- | --- |
| Everything in `docs/compliance/DPIA.md` section 2 | watch, phone, dashboard | the service | as there | as there, **shortened to the pilot plus the analysis** | the pilot deployment is separate from any other |
| Pilot identifiers and contact details | the participant | running the pilot | the pilot team only | until the end of the analysis | kept apart from the product's records |
| Weekly call notes ("missed events") | the participant and circle | measure missed events | the pilot team | until the end of the analysis | no free text about third parties |
| Supervised session records (activities, times, video if consented) | the pilot team | label alerts as true or false | the pilot team | until the end of the analysis | video only under a separate consent; faces not needed |
| Sensor-position recordings (motion only) | logging-only recorders | the position comparison | the pilot team | until the end of the analysis | motion data only: no audio, no location |
| Questionnaires and interviews | participants, circle | usability and acceptability | the pilot team | until the end of the analysis | pseudonymised at entry |

## 3. Lawful basis (to be decided by the officer)

- **Article 6:** likely legitimate interests or public task, depending on the operator; consent
  is the pilot's ethical basis for taking part, recorded separately from the data protection
  basis.
- **Article 9 condition for health data:** explicit consent, or Schedule 1 conditions (health or
  social care, or research with Article 89 safeguards), depending on the operator and the ethics
  route.
- **Research exemptions:** only if the pilot is run as research under the ethics approval.

## 4. Necessity and proportionality

- Only the data in the table. No raw audio is kept; speech becomes text, and the text is kept
  only under the transcript consent.
- Location only at an alert.
- Retention per person, enforced by the product (`supracloud-jarvis/ira/care/retention.py`),
  shortened for the pilot.
- Consent choices recorded in the product, which enforces them
  (`supracloud-jarvis/ira/care/consent.py`).
- Erasure on withdrawal (`supracloud-jarvis/ira/core/privacy/erasure.py`).

## 5. Risks and measures (pilot-specific; the product's are in `docs/compliance/DPIA.md` section 5)

| Risk | Likelihood and severity (officer to rate) | Measure |
| --- | --- | --- |
| A participant believes IRA CARE replaces emergency help | | the section 0 statements of the protocol, in writing and at every visit; existing safeguards kept |
| Data of circle members or third parties captured in conversation | | transcripts only under consent; the circle told; nothing about third parties in weekly notes |
| Re-identification from pilot reports (small numbers, a known area) | | no locations, ages in bands, no rare conditions named, small cells suppressed |
| A loan phone or watch lost with data on it | | the watch's storage sealed (`docs/security/REVIEW.md`); the device unpaired from the dashboard at once; loan phones with screen lock |
| A supplier's watch sends data elsewhere (factory firmware) | | route A watches checked for unknown apps and network traffic before use; Wear OS watches with the maker's own data settings reviewed |
| Video of the supervised session | | only under separate consent; faces not needed; deleted after labelling |
| Transfer outside the UK | | UK-region hosting (`docs/ops/HOSTING_PROPOSAL.md`); any processor outside the UK listed with its transfer mechanism |

## 6. Consultation

The participants' views on the information sheet, through the partner organisation's user
group or a patient and public involvement (PPI) panel, before approval. Also the care partner's
data protection lead.

## 7. Sign-off

| Role | Name | Decision | Date |
| --- | --- | --- | --- |
| Data protection officer | | | |
| Clinical Safety Officer (for the safety measures) | | | |
| IRA CARE (controller or processor, as decided) | | | |
