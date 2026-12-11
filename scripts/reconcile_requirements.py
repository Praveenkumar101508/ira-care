#!/usr/bin/env python3
"""Classify every outstanding requirement by what it is waiting for, and report progress in separate dimensions.

    python3 scripts/reconcile_requirements.py            # print the reconciliation
    python3 scripts/reconcile_requirements.py --write    # write docs/progress/REQUIREMENTS_RECONCILIATION_2026-12-11.md
    python3 scripts/reconcile_requirements.py --check    # exit 1 if the document is out of date or a row is unclassified

This script **never changes** `docs/progress/requirements.json`. A row's state moves only when evidence that
`scripts/completion_summary.py` accepts is added to it; existing documents and code are not evidence of verification,
and no row is removed or renamed. It reads the register, requires every row that is not `verified` to be classified
here (a new outstanding row fails `--check` until someone decides what it waits for), and fails if a classified row has
since become verified (the list must describe the register, not its history).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "docs" / "progress" / "requirements.json"
OUT = ROOT / "docs" / "progress" / "REQUIREMENTS_RECONCILIATION_2026-12-11.md"

CATEGORIES = OrderedDict([
    ("ACCEPTED", "Complete as accepted. Software work is finished and has functional evidence; nothing is left for an agent. "
                 "The row stays `accepted` or `implemented` until integration-level evidence exists or the owner closes it."),
    ("DEVICE", "Waits for a physical watch or phone run by a founder or consenting tester (the Android-phone-first guide)."),
    ("FOUNDER", "Waits for a founder's authorisation, account, key custody, spend or decision."),
    ("SPECIALIST", "Waits for a regulatory adviser, Clinical Safety Officer, data protection officer, independent tester or care organisation."),
    ("SUPPLIER", "Waits for a party outside the project (a supplier, a dataset owner, a partner or a provider)."),
    ("INFRA", "Waits for infrastructure the project does not have (a rented server, a GPU host, a long-running runner)."),
    ("INVEST", "Waits for investment before the work can start."),
    ("DEFERRED", "Deliberately paused or held back by an owner decision; preserved, not deleted."),
])

# id -> (category, what it waits for / what remains). Short, plain, and true of the register at version 1.11.0.
C: dict[str, tuple[str, str]] = {
    # --- software, waiting for a physical device
    "C-5.b": ("DEVICE", "Phone guide test 17 (watch speech) with a fall countdown"),
    "C-12.c": ("DEVICE", "Phone guide, streaming on a real phone"),
    "C-13.c": ("DEVICE", "Phone guide, speech in and out on a real phone"),
    "C-17.b": ("DEVICE", "Watch speech recognition lifecycle on a physical watch"),
    "C-19.b": ("DEVICE", "Keystore security level on the target watch (the debug report's `keystore.test_key_security_level`)"),
    "C-21.d": ("DEVICE", "Phone guide test 22 (unpair and re-pair)"),
    "C-23.e": ("DEVICE", "Phone guide test 19 (TalkBack) on a real phone and watch; VoiceOver needs an iPhone"),
    "D1.j": ("DEVICE", "Watch app run on a physical watch (the guide's tests 1 to 22)"),
    "D2.i": ("DEVICE", "Phone app on a physical Android phone and an iPhone (iPhone needs a Mac or paid build service)"),
    "J.f": ("DEVICE", "Care-journey demo on a watch and phone"),
    "K.h": ("DEVICE", "Device runs of the watch and phone apps on integrated main"),
    "F3.e": ("DEVICE", "Heart-rate accuracy on the watch and older adults against an ECG reference (needs people, a reference and ethics)"),
    "F4.g": ("DEVICE", "Fall detection on the watch with synthetic falls (`SyntheticFallReceiver`; never a real fall or a dropped watch)"),
    "F7.k": ("DEVICE", "Battery cost of activity estimation measured on the watch (guide test 21)"),
    "F8.d": ("DEVICE", "Recognition accuracy on consented recordings of older people (needs consent and a care organisation)"),
    "F8.e": ("DEVICE", "Synthesis intelligibility with older listeners"),
    # --- founder
    "D1b.c": ("FOUNDER", "A release key made by a founder on their own machine (`docs/security/SIGNING_READINESS.md`)"),
    "D2.j": ("FOUNDER", "A Google Play developer account (fee) and signing"),
    "D2.k": ("FOUNDER", "An Apple Developer Program membership (fee) and a macOS or paid build route"),
    "G3.e": ("FOUNDER", "A real SMS provider account and founder-approved test numbers (`docs/ops/NOTIFICATION_TRIAL.md`)"),
    "E4.g": ("FOUNDER", "Release, platform and verified-boot key custody decision; the custody policy exists, the decision to act does not"),
    "F1.f": ("FOUNDER", "SisFall terms confirmed by the authors, or the owner accepts the risk"),
    "F1.c": ("FOUNDER", "Permission requests are drafted; a founder sends them (dataset owners are contacted by the founders, not the agent)"),
    "G4.b": ("FOUNDER", "Hosting proposal written; the founders choose a provider and region"),
    "G4.d": ("FOUNDER", "Server rented and hosting agreed (spend)"),
    # --- specialists
    "C-13.d": ("SPECIALIST", "DPIA section 8 written; the data protection officer reviews it"),
    "C-22.d": ("SPECIALIST", "A contracted, qualified penetration tester (spend and approval); the self-assurance record is not this"),
    "I.a": ("SPECIALIST", "Intended purpose written; the regulatory adviser reviews it (`SPECIALIST_REVIEW_PACK.md`)"),
    "I.b": ("SPECIALIST", "Claims register written; adviser review"),
    "I.c": ("SPECIALIST", "Hazard log written; Clinical Safety Officer review"),
    "I.d": ("SPECIALIST", "DPIA written; data protection officer sign-off"),
    "I.e": ("SPECIALIST", "Pilot protocol written; care organisation, ethics route and adviser review"),
    "I.f": ("SPECIALIST", "DTAC answers written; reviewer sign-off"),
    "I.g": ("SPECIALIST", "Incident process written; reviewer sign-off"),
    "I.h": ("SPECIALIST", "Privacy policy and terms written; legal review"),
    "I.i": ("SPECIALIST", "Documents updated against MHRA and ICO guidance read on 25 November 2026; a specialist confirms they are current"),
    "I.j": ("SPECIALIST", "Clinical Safety Officer review and sign-off"),
    "I.k": ("SPECIALIST", "MHRA qualification and classification confirmed by an adviser"),
    "L.a": ("SPECIALIST", "Endorsement pack assembled; the endorsing body's review is the next step"),
    "L.b": ("SPECIALIST", "GO / NO-GO recorded per area in the closure report; specialists' decisions are inputs"),
    # --- third parties
    "F1.a": ("SUPPLIER", "Dataset licence register is written; rows whose terms only the dataset owners can confirm wait on F1.d, F1.e and F1.f"),
    "F1.d": ("SUPPLIER", "Permission from the first fall dataset's owners (request drafted, not sent; the dataset is not named in code by the rule of 1 December 2026)"),
    "F1.e": ("SUPPLIER", "FallAllD permission granted by the dataset owners (request drafted, not sent)"),
    "G3.f": ("SUPPLIER", "Monitoring-centre contract"),
    "E6.d": ("SUPPLIER", "Supplier access to a board support package"),
    # --- infrastructure
    "G1.c": ("INFRA", "Compose GPU profile acceptance needs a GPU host"),
    "G1.e": ("INFRA", "Staging environment on a rented server"),
    "G2.e": ("INFRA", "Continuous 24-hour connected run (test C in `docs/ops/ENDURANCE_TESTS.md`): longer than the free runner's job limit"),
    "G2.f": ("INFRA", "Capacity load test on a representative deployment"),
    # --- investment
    "H1–H4.h": ("INVEST", "Physical custom-watch prototype"),
    "H1–H4.i": ("INVEST", "Sensor bench evaluation on prototype hardware"),
    "H1–H4.j": ("INVEST", "EVT build and tests"),
    # --- held back by owner decision
    "F2.j": ("DEFERRED", "Specialised conversation model not served: run 10 is not promoted; the base model stays; no new training without approval"),
    "F3.d": ("DEFERRED", "Learned heart-rate candidate selection stays internal research; not shipped, not removed"),
    "D4.c": ("DEFERRED", "New sensors (SpO2, ECG, blood pressure) need hardware and clinical validation; non-medical track (D-144)"),
    "E2.h": ("DEFERRED", "Custom OS: AOSP image build host; paused (Ripcord alignment)"),
    "E2.i": ("DEFERRED", "Custom OS: boot record; paused"),
    "E2.l": ("DEFERRED", "Custom OS: home screen on a boot; paused"),
    "E2.n": ("DEFERRED", "Custom OS: lock-screen emergency UI; paused"),
    "E3.f": ("DEFERRED", "Custom hardware: real sensors HAL on a target board; paused"),
    "E4.a": ("DEFERRED", "Custom OS: AVB on Cuttlefish; paused"),
    "E4.b": ("DEFERRED", "Custom OS: KeyMint on Cuttlefish; paused"),
    "E4.c": ("DEFERRED", "Custom OS: signed A/B OTA; paused"),
    "E4.e": ("DEFERRED", "Custom OS: rollback protection; paused"),
    "E4.f": ("DEFERRED", "Custom OS: provisioning flow; paused"),
    "E4.h": ("DEFERRED", "Custom hardware: root of trust; paused"),
    "E4.i": ("DEFERRED", "Custom hardware: tamper-evident rollback storage; paused"),
    "E4.j": ("DEFERRED", "Custom hardware: attestation keys and eSIM; paused"),
    "E6.c": ("DEFERRED", "Custom OS build steps on a build host; paused"),
    "E6.b": ("DEFERRED", "Qualcomm dependency register written; paused with the custom-hardware route"),
    "E1.a": ("DEFERRED", "Custom OS architecture written down; kept"),
    "E2.a": ("DEFERRED", "Custom OS product makefile; kept"),
    "E2.c": ("DEFERRED", "Custom OS permission grants proposal; kept"),
    "E2.d": ("DEFERRED", "Custom OS framework overlay; kept"),
    "E2.f": ("DEFERRED", "Custom OS boot animation frames; kept"),
    "E2.g": ("DEFERRED", "Custom OS build script guard; kept"),
    "E2.k": ("DEFERRED", "Custom OS launcher override; kept"),
    "E2.m": ("DEFERRED", "Custom OS device-owner policy app; kept"),
    "E2.o": ("DEFERRED", "Custom OS deployment-administrator instructions; kept"),
    "E3.a": ("DEFERRED", "Sensor HAL contract; kept"),
    "E3.c": ("DEFERRED", "Simulated heart-rate HAL; kept"),
    "E3.d": ("DEFERRED", "Simulated motion HAL; kept"),
    "E3.e": ("DEFERRED", "Simulated off-body HAL; kept"),
    "E6.a": ("DEFERRED", "OS build instructions, every step marked not run; kept"),
    "H1–H4.a": ("DEFERRED", "Watch blueprint; kept"),
    "H1–H4.b": ("DEFERRED", "Candidate components list; kept"),
    "H1–H4.c": ("DEFERRED", "Sensor evaluation plan; kept"),
    "H1–H4.d": ("DEFERRED", "Qualcomm engagement document; kept, not sent"),
    "H1–H4.e": ("DEFERRED", "ODM specification; kept"),
    "H1–H4.f": ("DEFERRED", "EVT / DVT / PVT roadmap; kept"),
    "H1–H4.g": ("DEFERRED", "Certification roadmap; kept"),
    # --- complete as accepted (software finished; no engineering left)
    "C-10.a": ("ACCEPTED", "Person record refresh interval and last-updated line"),
    "C-15.a": ("ACCEPTED", "Push token unregistered on sign-out"),
    "C-22.c": ("ACCEPTED", "System-wide security review of the integrated stack; the independent test is C-22.d"),
    "D2.f": ("ACCEPTED", "Phone app typecheck and tests in CI"),
    "D3.j": ("ACCEPTED", "Dashboard typecheck, tests and build in CI"),
    "D4.a": ("ACCEPTED", "One capability list across backend, watch and dashboard"),
    "F1.b": ("ACCEPTED", "Model-weight licence register"),
    "F1.g": ("ACCEPTED", "UMAFall terms reconciled"),
    "F2.d": ("ACCEPTED", "Care-conversation dataset"),
    "F2.h": ("ACCEPTED", "Specialised conversation model passed its gate in evaluation only; not promoted"),
    "F3.c": ("ACCEPTED", "Heart model card"),
    "F4.d": ("ACCEPTED", "SisFall-trained model kept out of every build"),
    "F4.i": ("ACCEPTED", "Confirmation stage after a suspected fall"),
    "F7.a": ("ACCEPTED", "Activity dataset selection"),
    "F7.e": ("ACCEPTED", "Activity model card"),
    "F8.a": ("ACCEPTED", "Speech engine licences reviewed"),
    "F8.c": ("ACCEPTED", "Recognition accuracy on a public older-adult speech set"),
    "G1.b": ("ACCEPTED", "API and dashboard images rebuilt and checked in CI"),
    "G1.d": ("ACCEPTED", "HTTPS reverse proxy configuration"),
    "G1.f": ("ACCEPTED", "API image carries only what the care service imports"),
    "G2.g": ("ACCEPTED", "Outage drills; rerun at closure (`docs/security/ASSURANCE_2026-12-11.md`)"),
    "G2.h": ("ACCEPTED", "Encrypted off-site backups with a restore drill"),
    "G4.a": ("ACCEPTED", "Single-machine deployment guide"),
    "G4.c": ("ACCEPTED", "Operations runbooks"),
    "K.a": ("ACCEPTED", "Backend unit suite on integrated main; re-run results in the closure report"),
    "K.c": ("ACCEPTED", "Dashboard, phone and watch builds on integrated main; CI run named in the closure report"),
    "K.d": ("ACCEPTED", "Licence check of shipped dependencies"),
    "K.e": ("ACCEPTED", "Secret scan in CI"),
    "L.c": ("ACCEPTED", "Evidence pack index generated"),
}


def outstanding(reqs: list[dict]) -> list[dict]:
    return [r for r in reqs if r["state"] != "verified"]


def problems(reqs: list[dict]) -> list[str]:
    ids = {r["id"] for r in reqs}
    out = []
    for r in outstanding(reqs):
        if r["id"] not in C:
            out.append(f"{r['id']} is {r['state']} and not classified in scripts/reconcile_requirements.py")
    for rid in C:
        if rid not in ids:
            out.append(f"{rid} is classified but not in the register (rows are never removed)")
        else:
            row = next(r for r in reqs if r["id"] == rid)
            if row["state"] == "verified":
                out.append(f"{rid} is now verified; remove it from the classification")
        if C[rid][0] not in CATEGORIES:
            out.append(f"{rid} has an unknown category {C[rid][0]}")
    return out


def dimensions(reqs: list[dict]) -> list[tuple[str, str, str]]:
    sys.path.insert(0, str(ROOT / "scripts"))
    import completion_summary as cs  # the register's own measures, not a second calculation

    m = cs.measures(reqs)

    def f(key: str) -> str:
        return f"{m[key]['numerator']} of {m[key]['denominator']} ({m[key]['percent']} %)"

    n = len(reqs)
    by = Counter(r["state"] for r in reqs)
    device_rows = [r for r in reqs if any(e.get("kind") == "device" for e in r.get("evidence", []))]
    dev_waiting = sum(1 for r in outstanding(reqs) if C[r["id"]][0] == "DEVICE")
    held = sum(1 for r in outstanding(reqs) if C[r["id"]][0] in ("DEFERRED", "INVEST"))
    return [
        ("Software implementation (software areas, hardware-independent)", f("software_implementation"), "implemented or better"),
        ("Software acceptance", f("software_acceptance"), "functional evidence accepted"),
        ("Integration verification (software areas)", f("software_verification"), "verified: integration-level evidence (db test, browser, emulator, model evaluation, device)"),
        ("AI validation (area ai, accepted or better)", f("ai_development"), "typed or simulated data; no clinical accuracy claim"),
        ("Physical-device validation", f"{len(device_rows)} of {n} rows carry device evidence; {by['device_validated']} device_validated; {dev_waiting} wait for a device", "the three owner-reported observations (8 Dec) are not independently verified evidence"),
        ("Pilot readiness", "NOT READY", "needs the specialist, supplier and founder items in `docs/compliance/SPECIALIST_REVIEW_PACK.md` and `docs/launch/FOUNDER_HANDOVER.md`"),
        ("Commercial readiness", "NOT READY", "no qualified commercial watch, no live provider, no signed release, no hosting"),
        ("Deferred custom hardware and OS", f"{held} rows held (OS {f('os_development')}, hardware {f('hardware_integration')})", "preserved and paused; not counted as failures"),
    ]


def render(doc: dict) -> str:
    reqs = doc["requirements"]
    by = Counter(r["state"] for r in reqs)
    cats = Counter(C[r["id"]][0] for r in outstanding(reqs))
    L = []
    L.append("# Requirements reconciliation, 11 December 2026\n")
    L.append(f"Register version {doc['version']}: {len(reqs)} requirements; verified {by['verified']}, accepted {by['accepted']}, "
             f"implemented {by['implemented']}, blocked_external {by['blocked_external']}. **No row was added, removed, renamed "
             "or moved by this reconciliation**; history and evidence are untouched. Generated by "
             "`scripts/reconcile_requirements.py` (`--check` fails when this file is stale or a row is unclassified).\n")
    L.append("A state moves only when evidence that `scripts/completion_summary.py` accepts is added to the row. A document, "
             "or code that exists, is not evidence of verification. A requirement that is `accepted` is software-finished "
             "but not integration-verified; `blocked_external` says what it waits for.\n")
    L.append("## 1. Progress in separate dimensions\n")
    L.append("| Dimension | Value | Note |\n| --- | --- | --- |")
    for a, b, c in dimensions(reqs):
        L.append(f"| {a} | {b} | {c} |")
    L.append("\nNo single percentage is quoted as \"100 % complete\". Software implementation and acceptance are high; "
             "physical-device validation, pilot readiness and commercial readiness are not.\n")
    L.append("## 2. What the outstanding rows wait for\n")
    L.append("| Category | Rows | Meaning |\n| --- | --- | --- |")
    for k, v in CATEGORIES.items():
        L.append(f"| {k} | {cats[k]} | {v} |")
    L.append(f"| **Total outstanding** | **{sum(cats.values())}** | |\n")
    L.append("Rows an agent can still complete without a founder, a device, spend or approval: **none that is not already "
             "`accepted` or `implemented`**. Where integration-level evidence could be added in a later run without those "
             "(for example a browser journey), it is listed under ACCEPTED and is not required to finish this programme.\n")
    L.append("## 3. Every outstanding row\n")
    for k, v in CATEGORIES.items():
        rows = [r for r in outstanding(reqs) if C[r["id"]][0] == k]
        if not rows:
            continue
        L.append(f"### {k} ({len(rows)})\n")
        L.append("| ID | State | Requirement | What remains |\n| --- | --- | --- | --- |")
        for r in rows:
            L.append(f"| {r['id']} | {r['state']} | {r['title'].replace('|', '/')} | {C[r['id']][1].replace('|', '/')} |")
        L.append("")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    doc = json.loads(REGISTER.read_text())
    probs = problems(doc["requirements"])
    if probs:
        print("\n".join(probs), file=sys.stderr)
        return 1
    text = render(doc)
    if a.write:
        OUT.write_text(text)
        print(f"wrote {OUT.relative_to(ROOT)}")
    elif a.check:
        if not OUT.exists() or OUT.read_text() != text:
            print("docs/progress/REQUIREMENTS_RECONCILIATION_2026-12-11.md is out of date: run scripts/reconcile_requirements.py --write", file=sys.stderr)
            return 1
        print("requirements reconciliation is current")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
