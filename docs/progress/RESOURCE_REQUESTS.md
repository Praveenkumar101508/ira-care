# IRA CARE: what to ask for, from whom, and what each unblocks (30 November 2026)

Every requirement still waiting on something outside the project (`blocked_external` in the
register, the 24-hour soak, G2.e, among them), grouped by the one thing each needs. The requirement lists are taken from
`docs/progress/requirements.json` (`blocked_by`); the measures move only when the evidence exists.
Budget: £0 unless the owner decides otherwise; nothing here has been requested, signed up to,
accepted or paid for. The owner's personal Mac is never used for any of it.

## Machines

| # | Ask for | Exact need | From whom (£0 route first) | Unblocks |
|---|---|---|---|---|
| 1 | **A Linux server that stays up for a day** | x86-64 Linux, 4 cores, 8 to 16 GB RAM, 50 GB disk, outbound HTTPS; up for 26 hours (24-hour soak plus set-up); registered as a GitHub self-hosted runner (jobs up to 5 days) or reachable by the session | University of Essex research computing (asked); a sponsor's VM; a startup-credits programme (founders' sign-up) | G2.e (24-hour soak). Meanwhile `wall-clock soak (manual)` gives 5.5 hours on a free runner |
| 2 | **An AOSP build host** | x86-64 Linux with KVM, 64 GB RAM, 400 GB free disk (SSD), 8+ cores, about 10 hours per build | Essex research computing; a sponsor's workstation | E2.h, E2.i, E2.l, E2.n, E4.a, E4.b, E4.c, E4.e, E4.f, E6.c (10) |
| 3 | **A representative server, then hosting** | the hosting proposal's single-machine size (`docs/ops/HOSTING_PROPOSAL.md`): a VM with a domain and HTTPS, for staging and a capacity test | a sponsor or credits programme; otherwise the owner's approval to spend | G1.e, G2.f, G4.d (3) |
| 4 | ~~Permission to install a model server here~~ **done** | Ollama 0.40.19 with `gemma4:e4b` was installed in the build container under the standing authorisation, and every held-out set was run (`docs/ai/conversation/ROUND11_CONVERSATION.md`) | | nothing left |

## Devices

| # | Ask for | Exact need | From whom | Unblocks |
|---|---|---|---|---|
| 5 | **A Wear OS watch and an Android phone, with device builds** | a Wear OS 4 or later watch (API 33+) with a heart-rate sensor, microphone and speaker; an Android 13+ phone; the debug or internal builds from CI installed by USB | bought or lent (owner's decision); none bought | C-5.b, C-12.c, C-13.c, C-17.b, C-21.d, C-23.e, J.f, K.h, D1.j, F4.g, F7.k (11) |
| 6 | **A watch with hardware-backed keys** | a Wear OS watch whose Keystore offers StrongBox or a TEE-backed key, checked on the device before buying | as 5 | C-19.b |
| 7 | **Phones for the phone app on real devices** | one Android 13+ phone and one iPhone on iOS 17+ | as 5 | D2.i |
| 8 | **The target board, its BSP and the supplier's signing process** | the IRA watch's own board (`docs/hardware/`), Qualcomm supplier access under NDA, an eSIM provider | the ODM and Qualcomm (`docs/hardware/QUALCOMM_ENGAGEMENT.md`) | E3.f, E4.h, E4.i, E4.j, E6.d, H1–H4.h, H1–H4.i, H1–H4.j, D4.c (10) |
| 9 | **ECG-referenced recordings from the IRA watch** | the bench method in `docs/hardware/SENSOR_EVALUATION_PLAN.md`, with consent | a clinical partner, once 8 exists | F3.e |

## Data

| # | Ask for | Exact need | From whom | Unblocks |
|---|---|---|---|---|
| 10 | **KFall permission** | written permission for commercial model training | the KFall authors (`docs/legal/KFALL_PERMISSION_REQUEST_2026-11-26.md`, drafted) | F1.d |
| 11 | **A free IEEE account, for FallAllD's download** (no author permission is needed) | The dataset's IEEE DataPort page (doi:10.21227/bnya-mn34, read 1 December 2026) says "Open Access" and "License: Creative Commons Attribution": the licence already allows use with attribution. DataPort serves the files only to a logged-in account (free; IEEE membership not required), and its terms are the owner's to accept | the owner | F1.e; FallAllD as a further fall development or test set |
| 12 | **Done 3 December 2026: the owner's private Kaggle dataset `sisfall` is in use (`docs/evaluation/SISFALL_EXPERIMENTS.md`).** SisFall archive in the training environment (the terms are settled: confirmed in writing by Prof. J. D. López on 26 November 2026, notice sent 1 December 2026, `docs/datasets/LICENCES.md`) | the official zip made available, privately, to the remote training environment: a private Kaggle dataset `ira-care-sisfall` uploaded from the owner's browser (no personal computer is needed: the Kaggle website accepts the upload from any device, including a phone, or a "remote URL" import if the authors' link allows it); never public, never committed, link never shared | the owner | F1.f |
| 13 | **A Mozilla Data Collective account** (optional now) | F8.c was measured from an ungated CC0 mirror of Common Voice 17.0 (accepted; `docs/ai/speech/RESULTS.md`). An account would let it be re-run on Mozilla's own copy; its terms are the owner's to accept | the owner | F8.c from accepted to verified |
| 14 | **Consented recordings and listening sessions with older people** | the protocol in `docs/compliance/PILOT_PROTOCOL.md`, with consent | a care partner | F8.d, F8.e |

## Accounts, keys and money

| # | Ask for | Exact need | From whom | Unblocks |
|---|---|---|---|---|
| 15 | **Key custody** | a decision on who holds the release, platform and verified-boot keys, and where | the owner | D1b.c, E4.g |
| 16 | **Store accounts** | a Google Play developer account; an Apple developer account | the owner (each has a fee) | D2.j, D2.k |
| 17 | **Message provider keys** | Twilio (or another) credentials and the decision to pay per message | the owner | G3.e |
| 18 | **A monitoring-centre contract** | an alarm receiving centre that accepts the integration (`IRA_CARE_ARC_SECRET`) | the owner | G3.f |
| 19 | **A penetration test** | a qualified tester, contracted | the owner's approval to spend | C-22.d |

## Reviews

| # | Ask for | Exact need | From whom | Unblocks |
|---|---|---|---|---|
| 20 | **Clinical safety sign-off** | review of `docs/compliance/CLINICAL_SAFETY_CASE.md` and the hazard log against DCB0129 | a qualified clinical safety officer | I.j |
| 21 | **MHRA classification** | the questions in `docs/compliance/MHRA_ADVISER_QUESTIONS.md` answered | an MHRA regulatory adviser | I.k |
| 22 | **ICO guidance read** | the current ICO pages read against the DPIA and privacy policy (the build machine's network refuses ico.org.uk) | the operator's data protection officer | I.i |

## Not waiting on anything outside: the owner's clicks

- **The 5.5-hour soak:** run `wall-clock soak (manual)` (G2.e's interim). The session cannot start
  it: GitHub answered "Resource not accessible by integration" (403).
- The deployment guide (G4.a) and UMAFall provenance (F1.g) now run on pull requests
  (`deployment-checks.yml`), so they no longer need a click.
- **A decision for the clinical safety officer:** whether to turn on the semantic red-flag head
  (D-114; `docs/progress/ROUND11_REPORT.md`, section C).

## Round 13 corrections (1 December 2026)

- **F3.d, raw PPG: a route exists before the IRA watch.** The Samsung Health Sensor SDK gives apps
  raw PPG on supported Galaxy Watch models. Development and debugging use the watch's developer
  mode and need no partnership; distributing an app that uses it needs Samsung's partner approval.
  It does not run on an emulator, and its measurements are for wellness, not diagnosis.
  - What is needed: a supported Galaxy Watch, and the owner's acceptance of the SDK's licence terms
    when it is downloaded.
  - What the software can do first: the raw-sensor provider and its tests do not need the SDK.
- **IPqM-Fall is available, licensed CC BY 4.0, and downloaded.** Zenodo record 20431609 (2026-06-01)
  is the latest version of concept 12760390; record 12760391 (v1.0, 2024-07-17) is the first. It was
  recorded with Galaxy Watch 4 on each wrist from 15 military personnel, not older adults. It is a
  further independent fall test set, no owner action is needed, and its use is recorded in
  `docs/ai/fall/`.
- **C-18.a is verified** on the emulator with eSpeak NG. A physical watch is still needed for sound at
  a speaker (C-17.b, C-23.e), but no longer for C-18.a.
- **The PR description footer.** This session's GitHub connection appends a "Generated by Claude
  Code" footer to every pull request description it writes, including edits, so it cannot be removed
  from here. The owner can delete it in GitHub's editor, on pull requests 145 to 156. No commit
  message, branch, file or product text carries AI-tool branding.
