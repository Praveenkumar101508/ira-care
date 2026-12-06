#!/usr/bin/env python3
"""Push a training script to Kaggle's free GPU as a private kernel, wait, and read
the results back from the kernel log.

    python scripts/training/run_kaggle.py conversation_finetune          # scripts/training/kaggle_conversation_finetune.py
    python scripts/training/run_kaggle.py conversation_finetune --fetch  # read the log of the last run only

The kernel is private, GPU on, internet on, and carries no token: it pulls only
public data. Results come back as lines in the log (`METRICS {json}`,
`TFLITE_B64 ...`, `KAGGLE_MODEL ...`) because output-file downloads go through
a host this build machine cannot reach. The metrics JSON, the model file and the
GPU time used are written under docs/evidence/training/.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import re
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EVIDENCE = ROOT / "docs" / "evidence" / "training"

JOBS = {
    "classifier": {"code": "kaggle_redflag_classifier.py", "slug": "ira-care-redflag-classifier", "title": "ira-care-redflag-classifier",
                   "artefact": ("HEADS_PART", "classifier_heads.json"), "datasets": ["ira-care-training-data"]},
    "conversation": {"code": "kaggle_conversation_qlora.py", "slug": "ira-care-conversation-qlora", "title": "ira-care-conversation-qlora",
                     "artefact": None},
    # Round 4: how fast the open models answer on Kaggle's free GPU (docs/MODEL_CHOICE.md).
    "gpu_bench": {"code": "kaggle_ollama_bench.py", "slug": "ira-care-gpu-bench", "title": "ira-care-gpu-bench", "artefact": None},
    # The GPU profile (D-074): the real evaluation, through the backend's own code, on Kaggle's GPU.
    # The code goes up first as a private dataset (upload_code); the reports come back in parts.
    "gpu_eval": {"code": "kaggle_gpu_eval.py", "slug": "ira-care-gpu-eval", "title": "ira-care-gpu-eval",
                 "artefact": ("EVAL_PART", "gpu_eval_reports.json"), "datasets": ["ira-care-code"], "upload_code": True},
    # G1.c (round 13): the GPU profile's model-server image run with udocker on Kaggle's GPU, and the conversation
    # under load through it, the emergency judge off and in shadow mode. Same code dataset as gpu_eval.
    "gpu_compose": {"code": "kaggle_gpu_compose.py", "slug": "ira-care-gpu-compose", "title": "ira-care-gpu-compose",
                    "artefact": ("LOAD_PART", "gpu_compose_load.json"), "datasets": ["ira-care-code"], "upload_code": True},
    # Round 13: the emergency judge's capacity on the GPU, sharing the reply model's server and on one of its own
    # (shadow mode; not Compose GPU acceptance). Same code dataset as gpu_eval.
    "gpu_judge": {"code": "kaggle_gpu_judge.py", "slug": "ira-care-gpu-judge", "title": "ira-care-gpu-judge",
                  "artefact": ("LOAD_PART", "gpu_judge_load.json"), "datasets": ["ira-care-code"], "upload_code": True},
    # F2.e-g: QLoRA on the versioned care-conversation dataset, judged against the base model (FINETUNE_CARD.md).
    # Its own code dataset and its own evidence file, so neither the GPU evaluation nor F2.c's record is touched.
    "conversation_finetune": {"code": "kaggle_conversation_finetune.py", "slug": "ira-care-conversation-finetune",
                              "title": "ira-care-conversation-finetune", "datasets": ["ira-care-finetune-code"],
                              "upload_code": "finetune", "evidence": "conversation_finetune_2026-12-04_run10.json",
                              "artefact": ("EVAL_PART", "conversation_finetune_2026-12-04_run10_results.json")},
    # F2.i: run 2's adapter (the fine-tune kernel's output, attached) and the base model on every frozen hold-out set.
    # The fall experiments on the licence-cleared datasets (docs/datasets/LICENCES.md); CPU is enough.
    "fall_experiments": {"code": "kaggle_fall_experiments.py", "slug": "ira-care-fall-experiments",
                         "title": "ira-care-fall-experiments", "gpu": False, "fill_commit": True,
                         "evidence": "fall_experiments_2026-12-03_sisfall.json", "artefact": None},
    # The bounded optimisation round (3 December 2026): candidate architectures on predefined seeds; CPU is enough.
    # Markers for the round's arguments are filled from --candidates / --seeds / --candidate-experiments.
    "fall_candidates": {"code": "kaggle_fall_candidates.py", "slug": "ira-care-fall-candidates",
                        "title": "ira-care-fall-candidates", "gpu": False, "fill_commit": True, "fill_round": True,
                        "evidence": "fall_candidates_2026-12-03.json", "artefact": None},
    # The per-dataset report evaluations (docs/evaluation/); CPU is enough.
    "fall_reports": {"code": "kaggle_fall_reports.py", "slug": "ira-care-fall-reports", "title": "ira-care-fall-reports",
                     "gpu": False, "fill_commit": True, "evidence": "fall_reports_2026-12-03_sisfall.json", "artefact": None},
    # F2.i, first half: the candidate's adapter (the fine-tune kernel's output, attached) and the base model on the
    # frozen hold-out sets. The candidate comes from docs/ai/conversation/CANDIDATE.json (fill_candidate), never from a
    # constant in the kernel; {date} and {run} in the names are filled at launch. --sets narrows the sets.
    "conversation_holdouts": {"code": "kaggle_conversation_holdouts.py", "slug": "ira-care-conversation-holdouts",
                              "title": "ira-care-conversation-holdouts", "datasets": ["ira-care-finetune-code"],
                              "kernels": ["ira-care-conversation-finetune"], "upload_code": "finetune", "fill_candidate": True,
                              "evidence": "conversation_holdouts_{date}_run{run}_all_sets.json",
                              "artefact": ("HOLDOUT_PART", "conversation_holdouts_{date}_run{run}_all_sets_reports.json")},
    # F2.i, second half: the candidate merged, imported into Ollama and quantised as the base is, then the product
    # evaluation on every frozen set. Same candidate manifest.
    "conversation_served": {"code": "kaggle_conversation_served.py", "slug": "ira-care-conversation-served",
                            "title": "ira-care-conversation-served", "datasets": ["ira-care-finetune-code"],
                            "kernels": ["ira-care-conversation-finetune"], "fill_candidate": True,
                            "evidence": "conversation_served_{date}_run{run}.json",
                            "artefact": ("SERVED_PART", "conversation_served_{date}_run{run}_reports.json")},
}

CANDIDATE = ROOT / "docs" / "ai" / "conversation" / "CANDIDATE.json"
FINETUNE_CARD = ROOT / "docs" / "ai" / "conversation" / "FINETUNE_CARD.md"
DATASET_MANIFEST = ROOT / "docs" / "ai" / "conversation" / "dataset" / "MANIFEST.json"
EVAL_SETS = ROOT / "supracloud-jarvis" / "ira" / "tests" / "care" / "eval"
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def load_candidate(path: Path = CANDIDATE, card: Path = FINETUNE_CARD, dataset_manifest: Path = DATASET_MANIFEST,
                   eval_sets: Path = EVAL_SETS) -> dict:
    """The one fine-tune candidate the evaluation kernels may evaluate, checked against the records it must agree
    with (6 December 2026). Until then kaggle_conversation_served.py carried run 2's adapter checksum as a constant
    while runs 3 to 10 came and went, so a push of it would have evaluated the wrong model or stopped. Now the
    checksum, base revision, dataset version and the frozen sets come from CANDIDATE.json, and a launch stops when:
      - the adapter checksum is not 64 hex digits, or does not appear in FINETUNE_CARD.md under the named section;
      - the base model or its revision is not the one the card records for that run;
      - the dataset version is not the committed dataset's;
      - a frozen set under tests/care/eval is missing from the manifest, or its sha256 differs, or the manifest
        names a set that is not there, or a set has no standing (exposed / spent / unseen)."""
    c = json.loads(Path(path).read_text())
    problems = []
    sha = c.get("adapter_sha256", "")
    if not HEX64.match(sha):
        problems.append("adapter_sha256 is not 64 hex digits")
    if not HEX64.match(c.get("revision", "") + "0" * 24):
        problems.append("revision is not a 40-hex git commit")
    text = Path(card).read_text()
    section = c.get("card_section", "")
    if section and section in text:
        body = text.split(section, 1)[1]
        nxt = re.search(r"\n## Run \d+", body)
        body = body[:nxt.start()] if nxt else body
        if sha not in body:
            problems.append(f"the card's section {section!r} does not record adapter sha256 {sha[:12]}…")
        if c.get("base", "") not in text or c.get("revision", "") not in text:
            problems.append("the card does not record this base model and revision")
        if f"dataset {c.get('dataset_version')}" not in section and f"dataset {c.get('dataset_version')}" not in body:
            problems.append(f"the card's section does not say dataset {c.get('dataset_version')}")
    else:
        problems.append(f"card_section {section!r} is not a heading of FINETUNE_CARD.md")
    dm = json.loads(Path(dataset_manifest).read_text())
    if dm.get("version") != c.get("dataset_version"):
        problems.append(f"dataset_version {c.get('dataset_version')} is not the committed dataset's {dm.get('version')}")
    import hashlib
    on_disk = {p.stem: hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(eval_sets).glob("*.jsonl")}
    listed = c.get("frozen_sets", {})
    for name in sorted(set(on_disk) | set(listed)):
        if name not in listed:
            problems.append(f"frozen set {name} is not in the manifest")
        elif name not in on_disk:
            problems.append(f"the manifest names {name}, which is not under tests/care/eval")
        elif listed[name].get("sha256") != on_disk[name]:
            problems.append(f"frozen set {name} has changed since the manifest was written")
        elif listed[name].get("standing") not in ("exposed", "spent", "unseen"):
            problems.append(f"frozen set {name} has no standing")
    if problems:
        raise SystemExit("CANDIDATE.json does not agree with the records:\n  - " + "\n  - ".join(problems))
    return c


def candidate_fill(c: dict, sets: list[str] | None = None) -> dict:
    """The one marker the two evaluation kernels carry, and its value for this candidate (compact JSON). `sets` narrows the
    hold-out run to those frozen sets (every set in the manifest when empty); a name not in the manifest stops."""
    chosen = list(sets or [])
    unknown = [s for s in chosen if s not in c["frozen_sets"]]
    if unknown:
        raise SystemExit(f"not frozen sets of the candidate manifest: {unknown}")
    return {"__CANDIDATE_JSON__": json.dumps({
        "candidate": c["candidate"], "run": c["run"], "adapter_sha256": c["adapter_sha256"], "base": c["base"],
        "revision": c["revision"], "dataset_version": c["dataset_version"], "only_sets": chosen,
        "frozen_sets_sha256": {k: v["sha256"] for k, v in sorted(c["frozen_sets"].items())}}, sort_keys=True)}


CODE_DATASET = "ira-care-code"


def upload_finetune_code(workdir: Path) -> None:
    """The fine-tune's inputs, laid out as in the repository: the product's conversation code and its
    evaluation set, the dataset builder and the versioned dataset. A private dataset of its own."""
    import subprocess
    import tarfile
    user = os.environ["KAGGLE_USERNAME"]
    ira = ROOT / "supracloud-jarvis" / "ira"
    workdir.mkdir(parents=True, exist_ok=True)
    keep = lambda info: None if "__pycache__" in info.name or info.name.endswith(".pyc") else info
    with tarfile.open(workdir / "ira-finetune.tar.gz", "w:gz") as tar:
        for child in sorted(ira.iterdir()):
            if child.name not in ("tests", ".venv", "node_modules"):
                tar.add(child, arcname=f"supracloud-jarvis/ira/{child.name}", filter=keep)
        for rel in ("tests/__init__.py", "tests/care/__init__.py", "tests/care/eval"):
            tar.add(ira / rel, arcname=f"supracloud-jarvis/ira/{rel}", filter=keep)
        tar.add(HERE / "conversation_dataset.py", arcname="scripts/training/conversation_dataset.py")
        tar.add(ROOT / "docs" / "ai" / "conversation" / "dataset", arcname="docs/ai/conversation/dataset", filter=keep)
    name = "ira-care-finetune-code"
    meta = {"title": name, "id": f"{user}/{name}", "licenses": [{"name": "other"}], "isPrivate": True}
    (workdir / "dataset-metadata.json").write_text(json.dumps(meta, indent=2))
    out = subprocess.run(["kaggle", "datasets", "version", "-p", str(workdir), "-m", "fine-tune inputs"], capture_output=True, text=True, check=False)
    if out.returncode != 0 or "not found" in (out.stdout + out.stderr).lower():
        out = subprocess.run(["kaggle", "datasets", "create", "-p", str(workdir)], capture_output=True, text=True, check=False)
    print((out.stdout or out.stderr).strip())
    if out.returncode != 0:
        raise SystemExit(out.returncode)
    time.sleep(90)


def upload_code(workdir: Path) -> None:
    """Put the backend's code (supracloud-jarvis/ira without its tests, plus the evaluation set)
    on Kaggle as a private dataset, as a new version when it already exists. Nothing secret is
    in it: the same files are in this repository, which the secret scan checks."""
    import subprocess
    import tarfile
    user = os.environ["KAGGLE_USERNAME"]
    ira = ROOT / "supracloud-jarvis" / "ira"
    workdir.mkdir(parents=True, exist_ok=True)
    keep = lambda info: None if "__pycache__" in info.name or info.name.endswith(".pyc") else info
    with tarfile.open(workdir / "ira-code.tar.gz", "w:gz") as tar:
        for child in sorted(ira.iterdir()):
            if child.name not in ("tests", ".venv", "node_modules"):
                tar.add(child, arcname=f"ira/{child.name}", filter=keep)
        for rel in ("tests/__init__.py", "tests/care/__init__.py", "tests/care/eval"):
            tar.add(ira / rel, arcname=f"ira/{rel}", filter=keep)
        # The load test and its helpers (round 13, gpu_compose), from the repository's scripts/eval.
        for name in ("conversation_load.py", "redflag_metrics.py"):
            tar.add(ROOT / "scripts" / "eval" / name, arcname=f"eval/{name}", filter=keep)
    meta = {"title": CODE_DATASET, "id": f"{user}/{CODE_DATASET}", "licenses": [{"name": "other"}]}
    (workdir / "dataset-metadata.json").write_text(json.dumps(meta, indent=2))
    out = subprocess.run(["kaggle", "datasets", "version", "-p", str(workdir), "-m", "code for the GPU evaluation"], capture_output=True, text=True, check=False)
    if out.returncode != 0 or "not found" in (out.stdout + out.stderr).lower():
        out = subprocess.run(["kaggle", "datasets", "create", "-p", str(workdir)], capture_output=True, text=True, check=False)
    print((out.stdout or out.stderr).strip())
    if out.returncode != 0:
        raise SystemExit(out.returncode)
    time.sleep(60)   # Kaggle processes a new version before a kernel can attach it


def kaggle_api():
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    return api


def push(job: dict, workdir: Path, fill: dict | None = None) -> None:
    import shutil
    import subprocess
    user = os.environ["KAGGLE_USERNAME"]
    workdir.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / job["code"], workdir / job["code"])
    if job.get("fill_commit"):
        # The kernel clones the repository at this commit, which must already be on GitHub.
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        code = workdir / job["code"]
        code.write_text(code.read_text().replace("__REPO_COMMIT__", sha))
    for marker, value in (fill or {}).items():
        code = workdir / job["code"]
        code.write_text(code.read_text().replace(marker, value))
    for extra in job.get("extra_files", []):
        shutil.copy(HERE / extra, workdir / extra)
    meta = {"id": f"{user}/{job['slug']}", "title": job["title"], "code_file": job["code"], "language": "python",
            "kernel_type": "script", "is_private": True, "enable_gpu": job.get("gpu", True), "enable_internet": True,
            "dataset_sources": [f"{user}/{d}" for d in job.get("datasets", [])],
            "competition_sources": [], "kernel_sources": [f"{user}/{k}" for k in job.get("kernels", [])], "model_sources": []}
    (workdir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2))
    out = subprocess.run(["kaggle", "kernels", "push", "-p", str(workdir)], capture_output=True, text=True)
    print(out.stdout.strip() or out.stderr.strip())
    if push_refused(out.returncode, out.stdout + out.stderr):
        raise SystemExit(out.returncode or 1)


def push_refused(returncode: int, text: str) -> bool:
    """Did Kaggle refuse the push? The CLI exits 0 on "Kernel push error: Maximum weekly GPU quota of 30.00 hours
    reached." (4 December 2026), and the launcher then read the PREVIOUS run's output and wrote it under the new run's
    evidence names. A refused push must stop the launcher."""
    return returncode != 0 or bool(re.search(r"push error|quota .*reached|\berror\b", text or "", re.I))


def status(api, slug: str) -> str:
    r = api.kernels_status(f"{os.environ['KAGGLE_USERNAME']}/{slug}")
    return str(getattr(r, "status", r)).split(".")[-1].strip('"').lower()


def read_log(api, slug: str) -> tuple[list[str], list[str]]:
    from kagglesdk.kernels.types.kernels_api_service import (
        ApiListKernelSessionOutputRequest,
    )
    with api.build_kaggle_client() as k:
        req = ApiListKernelSessionOutputRequest()
        req.user_name = os.environ["KAGGLE_USERNAME"]
        req.kernel_slug = slug
        resp = k.kernels.kernels_api_client.list_kernel_session_output(req)
    files = [f.file_name for f in (resp.files or [])]
    try:
        entries = json.loads(resp.log or "[]")
        # Kaggle splits a long line over several 100 KiB entries (the shortlist's METRICS line came back in four),
        # so the stdout entries are joined first and split on newlines afterwards.
        lines = "".join(e.get("data", "") for e in entries if e.get("stream_name") == "stdout").splitlines()
    except ValueError:
        lines = (resp.log or "").splitlines()
    return files, lines


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("job", choices=sorted(JOBS))
    ap.add_argument("--fetch", action="store_true", help="read the log of the last run; do not push")
    ap.add_argument("--wait-minutes", type=int, default=120)
    ap.add_argument("--with-sisfall", action="store_true",
                    help="attach the owner's PRIVATE Kaggle dataset sisfall (the official SisFall release, unpacked and unchanged)")
    ap.add_argument("--candidates", default="", help="fall_candidates: the candidate architectures, comma-separated")
    ap.add_argument("--seeds", default="screen", help="fall_candidates: the predefined seed names, comma-separated")
    ap.add_argument("--candidate-experiments", default="B", help="fall_candidates: training settings B and/or A")
    ap.add_argument("--evidence", default="", help="write the METRICS line to this evidence file name instead of the job's")
    ap.add_argument("--sets", default="", help="conversation_holdouts: only these frozen sets, comma-separated (default: every set in CANDIDATE.json)")
    ap.add_argument("--date", default="", help="the date in a {date} evidence name (default: today, UTC)")
    args = ap.parse_args()
    job = dict(JOBS[args.job])
    if args.with_sisfall:
        job["datasets"] = list(job.get("datasets", [])) + ["sisfall"]
    fill = None
    if job.get("fill_round"):
        if not args.candidates:
            raise SystemExit("fall_candidates needs --candidates (fall_candidates.py CANDIDATES)")
        fill = {"__CANDIDATES__": args.candidates, "__SEEDS__": args.seeds, "__SETTINGS__": args.candidate_experiments.upper()}
    if job.get("fill_candidate"):
        candidate = load_candidate()
        fill = candidate_fill(candidate, [s for s in args.sets.split(",") if s])
        names = {"date": args.date or f"{dt.datetime.now(dt.UTC):%Y-%m-%d}", "run": candidate["run"]}
        job["evidence"] = job["evidence"].format(**names)
        job["artefact"] = (job["artefact"][0], job["artefact"][1].format(**names))
        print(f"candidate {candidate['candidate']}: adapter {candidate['adapter_sha256'][:12]}… on "
              f"{len(json.loads(fill['__CANDIDATE_JSON__'])['only_sets']) or len(candidate['frozen_sets'])} frozen sets; "
              f"evidence {job['evidence']}")
    if args.evidence:
        job["evidence"] = args.evidence
    api = kaggle_api()
    started = dt.datetime.now(dt.UTC)
    if not args.fetch:
        if job.get("upload_code") == "finetune":
            upload_finetune_code(ROOT / ".kaggle-runs" / "finetune-code")
        elif job.get("upload_code"):
            upload_code(ROOT / ".kaggle-runs" / "code")
        push(job, ROOT / ".kaggle-runs" / args.job, fill)
        time.sleep(20)
        deadline = time.time() + args.wait_minutes * 60
        while time.time() < deadline:
            s = status(api, job["slug"])
            print(f"{dt.datetime.now(dt.UTC):%H:%M:%S} {s}", flush=True)
            if s in ("complete", "error") or "cancel" in s:   # Kaggle reports "cancel_acknowledged"
                break
            time.sleep(300)   # Kaggle refused status calls every 60 s with 429 (1 December 2026)
    files, lines = read_log(api, job["slug"])
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    metrics = None
    parts: dict[int, str] = {}
    for line in lines:
        if line.startswith("METRICS "):
            metrics = json.loads(line[len("METRICS "):])
        if job["artefact"] and line.startswith(job["artefact"][0] + " "):
            payload = line.split(" ", 1)[1]
            if job["artefact"][0].endswith("_PART"):
                index, rest = payload.split(" ", 1)
                parts[int(index.split("/")[0])] = rest
                continue
            data = payload.encode() if job["artefact"][1].endswith(".json") else base64.b64decode(payload)
            (EVIDENCE / job["artefact"][1]).write_bytes(data)
            print(f"wrote {EVIDENCE / job['artefact'][1]}")
    if parts:
        blob = "".join(parts[i] for i in sorted(parts))
        json.loads(blob)   # must be whole
        (EVIDENCE / job["artefact"][1]).write_text(blob + "\n")
        print(f"wrote {EVIDENCE / job['artefact'][1]} from {len(parts)} parts")
    run = {"job": args.job, "kernel": f"{os.environ['KAGGLE_USERNAME']}/{job['slug']}", "status": status(api, job["slug"]),
           "pushed_at": started.isoformat(timespec="seconds"), "fetched_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
           "output_files": files, "gpu_seconds_reported_by_script": (metrics or {}).get("seconds"), "metrics": metrics,
           "log_tail": [ln for ln in lines if not ln.startswith(("TFLITE_B64", "HEADS", "EVAL_PART", "HOLDOUT_PART", "SERVED_PART"))][-40:]}
    (EVIDENCE / job.get("evidence", f"{args.job}.json")).write_text(json.dumps(run, indent=2) + "\n")
    print(json.dumps({k: v for k, v in run.items() if k not in ("metrics", "log_tail")}, indent=2))
    if metrics:
        print(json.dumps(metrics, indent=2)[:3000])
    return 0 if metrics else 1


if __name__ == "__main__":
    sys.exit(main())
