# IRA CARE: what AI regulation applies

**DRAFT FOR REVIEW BY A QUALIFIED PERSON.** Written by the build on 10 December 2026 from the
official sources it could read, named below with the date read. A statement marked **[TO CONFIRM]**
comes from general knowledge, not from a source read that day, and must be checked by a regulatory
specialist before anyone relies on it. No article number, date or penalty is given unless it was read
at its source. IRA CARE is on the non-medical track (D-144, `docs/DECISIONS.md`); what applies only to a
medical device is listed so that the specialist can confirm it does not apply.

## 1. Which parts of IRA CARE use machine learning or a language model

| Part | What it is | Where | Trained or bought | In the alert path? |
| --- | --- | --- | --- | --- |
| Fall model v3 | A small classifier that scores the seconds around a hard impact; the impact-then-stillness rule stays as a backstop | `watch/app/src/main/assets/fall_model.json`, `watch/.../sensors/RecoveringFallDetector.kt`, `docs/ai/fall/MODEL_CARD_V3.md` | Trained by the founders on licensed public data only (BITS-2, UCI HAR); D-080, D-115 | Yes: a detection opens a cancellable countdown that asks the person first, then calls the circle |
| Speech recognition | Turns the person's spoken answer into text | On the watch (the platform recogniser) and, when the server does it, a configured recogniser (`DPIA.md` section 8) | Bought / platform | Indirectly: the text is read by the keyword rules below |
| Keyword rules | Fixed word lists for help, pain, medication, wellbeing | `care/conversation.py` | Not ML | Yes, and they are the floor the model cannot lower |
| Language model | Composes check-in questions and replies and reads answers into a structured form; every reply passes a guard that refuses diagnosis words and advice | `care/conversation.py::guard`, `::merge`, `care/talk.py`; D-114 | Bought (a configured model); the guard and the merge are IRA's own code | Only upwards: it may add caution or a question, never remove a help, pain or medication flag and never record a dose as taken |
| Red-flag classifier | A meaning-based head for answers the keyword rules miss | `care/classifier.py`; D-114 | Own code, gated, **off by default** | Not when off |
| Heart-rate estimators | Signal-processing estimators run on research recordings only | `care/heart_research.py`, D-086 | Own code; refused in the commercial edition (D-144) | No: never a person's data, never an alert |
| Text to speech | The companion's voice | Kokoro weights on the server (never committed) | Bought / open weights | No |

No model is trained on data from people in care. No model decides anything alone: the alert path
always asks the person first and then tells people, who decide. These facts are what the specialist
should check the law against.

## 2. United Kingdom

### 2.1 The approach to AI (read 10 December 2026)

Source read: "A pro-innovation approach to AI regulation" (white paper, Command Paper 815, 29 March
2023), on gov.uk through the GOV.UK content API.

- The UK has **no single AI law**. The white paper sets out a principles-based approach in which
  the **existing sector regulators** apply five cross-cutting principles (safety, security and
  robustness; appropriate transparency and explainability; fairness; accountability and governance;
  contestability and redress) within their remits.
- For IRA CARE on the non-medical track that means the regulators already in view: the Information
  Commissioner's Office for personal data (`DPIA.md`), the MHRA only if a medical purpose were
  claimed (section 4), consumer law and the Advertising Standards Authority for what is said about
  the product (`CLAIMS_REGISTER.md`), and the Care Quality Commission for a regulated care provider
  that deploys it.
- Whether a later UK AI bill has been introduced or passed since that white paper was **not read**
  and is **[TO CONFIRM]**. The build must not assume there is none.

### 2.2 Data protection and automated decisions

The UK GDPR and the Data Protection Act 2018 apply to the personal data the models process
(speech, answers, sensor readings) whatever the track; the DPIA covers lawful basis, the speech
recognisers and retention. Whether any step counts as a "decision based solely on automated
processing" with legal or similarly significant effect is a question for the data protection officer:
the build's position is that no step does, because every alert asks the person first and is acted on
by a person, but that is **[TO CONFIRM]**. The changes made by the Data (Use and Access) Act 2025 to
the automated-decision rules were **not read** and are **[TO CONFIRM]**.

### 2.3 Consumer law and what is said

The claims register is the control: every statement about what the AI does is listed with its
evidence level, and the product says in its own words that fall detection and the heart-rate trend are
unmeasured on older adults and on the IRA watch. "Trial, not for sale" on pilot builds (D-144) keeps
the pilot out of consumer sale. What consumer and advertising law requires for AI claims specifically
is **[TO CONFIRM]**.

## 3. European Union, only if IRA CARE is ever sold or used in the EU

The EU Artificial Intelligence Act text was **not read**: the host that publishes it was not reachable
from the build environment on 10 December 2026. Everything in this section is **[TO CONFIRM]** by the
specialist against the Official Journal text, and no article numbers, dates or fines are given.

- The Act is understood to be **risk-based**: prohibited practices, high-risk systems with
  conformity obligations, limited-risk systems with transparency duties, and the rest. **[TO CONFIRM]**
- **Transparency duties** are understood to include telling a person when they interact with an AI
  system unless it is obvious. IRA's companion talks with the person by voice and composes replies
  with a language model, so, if the Act applied, the person and their circle would have to be told
  plainly that they are talking to a machine. IRA presents itself as "IRA"; since D-160 it says what it
  is whenever asked ("I'm IRA, a computer helper on your watch. I'm not a person, but real people are"),
  once after its first reply to a person, and the guard refuses any reply that claims to be a person or a
  relative; whether that is enough is for the specialist. **[TO CONFIRM]**
- **High-risk classification** is understood to attach, among other routes, to AI that is a safety
  component of a product covered by listed EU product legislation, including medical devices. On the
  non-medical track IRA CARE is not a medical device, so that route is understood not to apply; the
  fall model as a "safety component" of a consumer product, and any emergency-response or
  essential-services category, must be checked. **[TO CONFIRM]**
- **Obligations on the provider of a general-purpose model** fall on the model's maker, not on IRA
  as a deployer, but a **deployer** is understood to have duties of its own (human oversight, use in
  accordance with instructions, informing people). **[TO CONFIRM]**
- Application dates are staged over several years from entry into force and were not read.
  **[TO CONFIRM]**

Until a specialist has confirmed this section, IRA CARE is not offered in the EU, and the
business plan assumes the UK only.

## 4. What applies only if IRA CARE were a medical device

Listed so that the specialist can confirm these do **not** apply on the non-medical track, and so that
the founders know what a separate medical product would face. Sources read 10 December 2026 on gov.uk
through the GOV.UK content API.

- **MHRA, "Software and artificial intelligence (AI) as a medical device"** (updated 3 February
  2025). Describes the MHRA's Software and AI as a Medical Device Change Programme (roadmap published
  17 October 2022), and names the guidance produced under it: the ten "Good machine learning
  practice" guiding principles, the five "Predetermined change control plans" guiding principles,
  the "Transparency for machine learning-enabled medical devices" guiding principles, and reporting
  of software and AI device problems through the Yellow Card scheme. All of this applies to a
  medical device; none of it binds a product outside the definition.
- **"Good machine learning practice for medical device development: guiding principles"**
  (MHRA, US FDA and Health Canada; first published 27 October 2021, updated 5 October 2026). The ten
  principles: multi-disciplinary expertise across the life cycle; good software engineering and
  security practices; clinical study participants and data sets representative of the intended
  patient population; training data independent of test sets; reference datasets based on the best
  available methods; model design tailored to the data and the intended use; focus on the
  performance of the human-AI team; testing that demonstrates performance under clinically relevant
  conditions; clear, essential information for users; and monitoring of deployed models with
  management of re-training risks. These bind a medical device only, but the founders can choose
  to follow them as good practice (the fall model card already follows several: data provenance,
  held-out testing, stated limits).
- **The UK MDR 2002 (as amended)** medical-device route itself (registration, classification,
  conformity assessment, post-market surveillance): `docs/hardware/BLUEPRINT.md` section 8.8, "only if a
  medical purpose is claimed". In the EU, the Medical Devices Regulation plus the AI Act's high-risk
  route would both apply to a medical AI product. **[TO CONFIRM]**
- **DCB0129 / DCB0160** clinical risk management standards apply where an NHS or social care body
  deploys health IT; whether they reach a non-device telecare product is already question 10 in
  `MHRA_ADVISER_QUESTIONS.md`.

## 5. Questions for a regulatory specialist (AI), covering both tracks

1. UK, non-medical track: which regulator's remit does each row of the table in section 1 fall
   under, and does any UK AI-specific law or statutory guidance now bind it (section 2.1)?
2. UK data protection: does any step in the alert path count as a solely automated decision with
   significant effect (section 2.2), and what does the Data (Use and Access) Act 2025 change?
3. EU, if sold there: which risk tier does each row of section 1 fall in; is the fall model a
   "safety component"; what transparency wording must the companion carry; what are the deployer
   duties and the application dates (section 3)?
4. Both: is "Trial, not for sale" on a pilot build, with the pilot protocol's consent and the
   participants' usual safeguards kept, enough to run the pilot before any of the above is settled?
5. Medical track, for the record only: if a separate medical product were ever started, which of
   section 4 would apply from day one, and what would the AI parts need that the current fall model
   card and guard tests do not give?
6. Both: should the founders adopt the ten good machine learning practice principles voluntarily,
   and would doing so be read as a medical claim?

## 6. What the build has done, and has not

Done: this inventory; the model card and held-out results for the fall model; the advice guard and
its corpus test; the merge rule that the model can only add caution; the classifier gate off by
default; the research estimators refused in the commercial edition; the claims register. Not done,
and not for the build to do: any conclusion that a law does or does not apply. Every such line above
is marked [TO CONFIRM].
