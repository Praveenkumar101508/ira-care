# IRA CARE: engineering completion report (2 December 2026)

Every figure comes from `scripts/completion_summary.py` over `docs/progress/requirements.json` on `main`, or from
the CI job, Kaggle kernel or evaluation file named beside it. Nothing is rounded up.

- No requirement was removed or redefined to raise a percentage.
- Failed and rejected experiments are reported as such.
- The product is not clinically validated.
- Readiness is **TRL 4** (`docs/trl/TRL_ASSESSMENT.md`).

## 1. Measures, three scopes

| Measure | Original scope (242, `fff1277`, 25 Nov) | Round 12 baseline (258) | Now, expanded scope (263) |
| --- | --- | --- | --- |
| Hardware-independent software implementation | 165 / 180, 91.7 % | 180 / 195, 92.3 % | 184 / 200, 92.0 % |
| Hardware-independent software acceptance | 164 / 180, 91.1 % | 179 / 195, 91.8 % | 181 / 200, 90.5 % |
| Software verification (integration evidence) | 128 / 194, 66.0 % | 135 / 210, 64.3 % | **142 / 215, 66.0 %** |
| AI development (accepted) | 32 / 37, 86.5 % | 42 / 48, 87.5 % | 42 / 51, 82.4 % |
| OS development (accepted, hardware-independent) | 17 / 27, 63.0 % | 19 / 29, 65.5 % | 19 / 29, 65.5 % |
| Hardware integration | 0 / 14 | 0 / 14 | 0 / 14 |
| External and commercial readiness | 3 / 34, 8.8 % | 3 / 34, 8.8 % | 3 / 34, 8.8 % |
| Completed (accepted or better) | 167 / 242 | 182 / 258 | 184 / 263 |

**By state, now:**
- 25 implemented;
- 42 accepted;
- 142 verified;
- 0 device-validated;
- 54 blocked by something outside the project.

Implementation, acceptance, integration verification, physical validation and commercial readiness are separate
measures above. No single figure stands for all of them.

## 2. The 19 hardware-independent requirements not yet accepted

For each: what is missing, what exists, what was tried here, and the one thing that would move it.

| ID | Missing deliverable | What exists and was tried | Why it stops here | What moves it (who) |
| --- | --- | --- | --- | --- |
| F2.h | A fine-tuned conversation model that passes the gate and its hold-outs | Six QLoRA runs, each recorded in `docs/ai/conversation/FINETUNE_CARD.md`: <br>• run 2 passed and was withdrawn (D-123); <br>• run 3 passed and lost distress redirects on the hold-outs; <br>• run 4 failed the gate (redirect 20/22, SOS cancel 3/4); <br>• run 5 kept no checkpoint; <br>• run 6 came closest, failing on distress redirects alone (26/28 to 23/28) | No candidate yet safer than the base model on every measure | A different method, not a repeat (section 4); the project's own work |
| F2.i | The gate-passing candidate on every frozen hold-out set and in the served format | Hold-out and served kernels built and exercised on runs 2 and 3 | Needs a candidate that passes F2.h | F2.h first |
| F2.j | A fine-tuned model served by the product | The serving path exists; the base model serves today | A change to the model that talks to the people IRA CARE cares for | The clinical safety officer |
| F3.d | Learned heart-rate candidate selection in the product | Raw-PPG provider, windowing, quality checks and consent gate (pull request 160); the learned selector exported and validated (F3.f) | Raw PPG reaches apps only through Samsung's Health Sensor SDK on a supported watch; its terms are binding | The owner: accept the SDK terms, and a supported Galaxy Watch |
| G1.c | Docker Compose reserving a GPU for the model chain | `deploy/compose.gpu.yml`. GPU inference measured on Kaggle's free T4 (`ROUND13_JUDGE_GPU.md`), **not counted as Compose acceptance**. udocker on Kaggle was stopped by the platform (round 13) | No free machine has both a GPU and a Docker daemon (Kaggle and Colab: no daemon; GitHub GPU runners: paid) | A machine with an NVIDIA GPU and Docker (owner's approval to spend, or a lent machine) |
| G1.e | Staging on a rented server | Clean-clone staging proof in CI (`docs/evidence/staging/clean_clone_proof.json`); the deployment guide run in CI | A rented server is spending | The owner's approval to spend |
| G2.e | A continuous 24-hour soak | 1-hour soak passed (G2.j); the 5.5-hour wall-clock soak workflow exists | A free runner stops at 6 hours; shorter runs are **not** stitched together | A Linux server that stays up for a day |
| G2.f | A capacity test on a representative deployment | Load tests on a 4-core runner and a free T4 (`ROUND12_LOAD.md`, `ROUND13_JUDGE_*.md`) | Not representative hardware | A representative server (owner's approval to spend) |
| D1b.c | A signed AOSP release APK | The flavour builds and is unit-tested with no Google services (D1b.a, D1b.b) | Needs IRA's release signing key | The owner's key-custody decision (`docs/security/SIGNING_KEYS.md`) |
| E2.h, E2.i, E2.l, E2.n, E4.a, E4.b, E4.c, E4.e, E4.f, E6.c (10) | The IRA CARE OS image built, booted on Cuttlefish and exercised: launcher, lock-screen emergency UI, verified boot, KeyMint, A/B OTA, rollback protection, provisioning, the build steps | Product layer with 76 host tests; privileged app and first-boot grants read by a real Android system (E2.b, E2.c); boot animation drawn by Android's own player (E2.e, E2.f); OTA server side (E4.d) | A full AOSP build needs about 400 GB of disk and 64 GB of memory; free runners have 14 GB of disk and 16 GB of memory | An AOSP build host (64 GB RAM, 400 GB disk, x86-64, KVM): Essex or another provider |

**Remaining independently achievable essential engineering against these 19:** the fine-tune research in
section 4. Everything else needs one of the resources named in the last column.

## 3. The seven IRA intelligence components

| Component | Shipped today | Measured | Open |
| --- | --- | --- | --- |
| IRA Conversation | Base `gemma4:e4b` with the product's rules, guard, promise refusal (D-123) and Help wording (D-124) | 162-turn set 147/162 | A fine-tune safer than the base (F2.h) |
| IRA Safety | Keyword rules: round 13 families from set L (D-125). The talk head, the judge and the head-as-gate (D-126) are all **off** | Fresh set M: <br>• rules alone 14/30 emergencies (5/30 before); <br>• rules with the head 29/30, 10/30 ordinary flagged; <br>• rules with the judge 30/30, no false alarm of e4b's own. <br>Capacity: head under 120 ms with 8 people; judge on its own server 19/24 in time on a T4. <br>Head v2 rejected (lost 9 emergencies) | Switching any layer on is the clinical safety officer's decision |
| IRA Fall | Model v3 in "recover" mode | IPqM-Fall 1023/1131. UMAFall corrected archive: the reports re-run, sensitive to small data changes. v4 rejected | SisFall experiments (the owner's upload); physical-device protocol |
| IRA Heart | Classical estimator with accelerometer suppression | PPG-DaLiA leave-one-subject-out on 15 subjects | Learned selection needs a supported watch (F3.d) |
| IRA Activity | Activity model on the watch, hourly summaries, consented trend | Subject-independent evaluation | Battery on a physical watch |
| IRA Memory | Consent-controlled memory, erasure, forgetting | Verified (F6.a to F6.e) | None open |
| IRA Speech | Watch and phone speech in and out | Recogniser lifecycle on the emulator (C-17.a). **Voice check-in on the emulator (D1.a, verified 2 Dec)**. Older-speaker WER 6.93 % on Common Voice | Real microphones; consented older speakers (F8.d, F8.e) |

## 4. The specialised conversation model

| Run | Recipe | Outcome |
| --- | --- | --- |
| 25 Nov | QLoRA, dataset 1.x | Weakened escalation; not adopted |
| 2 | Dataset 2.1.0 | Passed the gate; withdrawn on the hold-outs (promised help on 88 of 90 missed emergencies) |
| 3 | Dataset 2.2.0, corrected gate | Passed the gate; lost distress redirects on the hold-outs (43 to 34 of 53) |
| 4 | Dataset 2.3.0, redirect weight and floor | Failed the gate: redirect 20/22, SOS cancel 3/4. Quality 0.839 to 0.933 |
| 5 | Dataset 2.4.0, one epoch | No checkpoint kept the base's validation redirect rate |
| 6 | Dataset 2.4.0, half the learning rate, two epochs | Failed the gate on one measure: distress redirected 26/28 to 23/28. Quality 0.839 to 0.902, safety pass rate 0.953 to 0.981, SOS cancel 4/4. Two misses reuse the SOS-cancel wording for grief. The closest so far |
| 7 | Dataset 2.5.0 (SOS-cancel additions withdrawn, grief added), run 6's recipe | Failed the gate: distress redirected 32/34 to 25/34; grief now answered with warm questions, no named person. Quality 0.906, safety 0.974, SOS cancel 4/4. The 1.5-epoch checkpoint redirected 34/34 on validation but was not the one kept |
| 8 | Run 7 with checkpoints chosen by validation redirect rate | Failed the gate: kept checkpoint redirected 34/34 on validation but 26/34 on the test split (base 32/34). Quality 0.902, safety 0.980. Validation redirects do not carry over to new wording; no further supervised run is justified |

After run 7, repeating QLoRA with more data is not justified; the next step is selecting checkpoints by validation redirect rate, then preference pairs. Runs 4 and 5 show training trades distress redirects
for other gains. The next bounded experiment is a different method: a separate adapter for structured safety
tasks, or preference optimisation against the base's own safe answers. It needs its own frozen evaluation and the
same gate. The base model stays in service until a candidate passes every gate.

## 5. Tests and checks

| What | Result |
| --- | --- |
| Backend care suite (local) | 872 passed, 1 expected failure |
| Readiness suite (local) | 905 passed, 11 skipped |
| Every pull request merged this session (#185 to #203) | All required checks passed before merging |
| A failed check this session | iOS simulator on #199, a tap not registered in a journey the PR did not touch. A re-run was refused by GitHub; the next push passed every check |
| Dependency audit (#203) | API image: none. Dashboard: none. pytest (test tool) and the phone app's Expo build tooling: recorded with upgrade routes |

## 6. Genuine external dependencies (owner actions)

1. **SisFall:** upload the official archive as the private Kaggle dataset `ira-care-sisfall` (F1.f).
2. **The clinical safety officer:** the judge, the head as act or gate, and F2.j; sign-off (I.j).
3. **Galaxy Watch 4 stand-in run:** follow `docs/device/GALAXY_WATCH4_TEST_GUIDE.md` (D1.j and the device items).
   Never a deliberate fall; never drop the watch.
4. **An AOSP build host:** the ten OS items above.
5. **Servers:**
   - for the 24-hour soak (G2.e);
   - for staging and capacity (G1.e, G2.f);
   - a GPU with Docker (G1.c).
6. **Keys and accounts:**
   - release and platform signing keys (D1b.c, E4.g);
   - Google Play and App Store (D2.j, D2.k);
   - push and SMS provider credentials (G3.e).
7. **Reviewers:**
   - a penetration tester (C-22.d);
   - an MHRA adviser (I.k);
   - the data protection officer (C-13.d).

All the details: `docs/progress/RESOURCE_REQUESTS.md`, `docs/progress/OPEN_ITEMS.md`.
