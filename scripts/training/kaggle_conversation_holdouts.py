# IRA CARE: a conversation fine-tune and the base model on frozen hold-out sets (requirement F2.i, first half). No training.
#
# 6 December 2026: the candidate is no longer a constant here. scripts/training/run_kaggle.py reads
# docs/ai/conversation/CANDIDATE.json (one candidate: run, adapter sha256, base revision, dataset version, every frozen
# set with its sha256 and standing), checks it against FINETUNE_CARD.md and the dataset manifest, and fills the
# __CANDIDATE_JSON__ marker below before the push. Run directly, the marker is unfilled and the script stops. The attached adapter's
# sha256 must equal the candidate's, and every frozen set in the code dataset must hash as the manifest says, or
# nothing runs. The default is EVERY frozen set (the complete regression evaluation); --sets narrows it.
#
# History: 5 December 2026, run 10 on the sealed set S alone (2/40 base, 35/40 run 10). 3 December, run 8 on all 18
# sets then frozen (999 turns), with the corrected redirect check. 1 December, runs 2 and 3 on the 13 sets then frozen.
#
# Runs as a private Kaggle script kernel (run_kaggle.py conversation_holdouts). Inputs:
#   - the ira-care-finetune-code dataset (the repository's conversation code, evaluation sets and dataset), and
#   - the OUTPUT of the private kernel ira-care-conversation-finetune (its adapter/ folder), attached as a kernel source.
#
# For each frozen evaluation set (supracloud-jarvis/ira/tests/care/eval/*.jsonl): the product evaluation
# (scripts/eval_care_model.py) through care.conversation exactly as the server runs it (rules first, the model behind
# the guard), once with the base model and once with base + adapter, both served by transformers in 4 bit and decoded
# greedily. The dataset builder drops anything that nearly copies these sets; which sets an earlier run's results were
# read from before a later dataset version was written is recorded per set in CANDIDATE.json (standing).
#
# Output lines read back by run_kaggle.py:
#   HOLDOUT_PART i/n <json>   {set: {"base": report, "fine_tuned": report}}, joined in order
#   METRICS {json}            a summary per set, with the candidate's identity
import asyncio
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import time
from pathlib import Path

T0 = time.time()
_CANDIDATE_JSON = '__CANDIDATE_JSON__'   # filled by run_kaggle.py from docs/ai/conversation/CANDIDATE.json
if _CANDIDATE_JSON.startswith("__"):
    raise SystemExit("not launched through run_kaggle.py: the candidate marker is unfilled (docs/ai/conversation/CANDIDATE.json)")
_C = json.loads(_CANDIDATE_JSON)
CANDIDATE = _C["candidate"]                       # e.g. "run 10"
BASE = _C["base"]
REVISION = _C["revision"]
ADAPTER_SHA256 = _C["adapter_sha256"]
DATASET_VERSION = _C["dataset_version"]
FROZEN_SETS_SHA256 = _C["frozen_sets_sha256"]     # every frozen set's sha256, as the manifest froze them
ONLY_SETS = _C["only_sets"]                   # [] means every frozen set
if not re.fullmatch(r"[0-9a-f]{64}", ADAPTER_SHA256):
    raise SystemExit(f"the candidate's adapter sha256 is malformed: {ADAPTER_SHA256!r}")
PINS = {"transformers": "5.24.1", "peft": "0.22.0", "bitsandbytes": "0.50.2", "accelerate": "1.16.0"}
CHUNK = 30000


def log(m):
    print(m, flush=True)


r = subprocess.run("pip install -q " + " ".join(f"{k}=={v}" for k, v in PINS.items()) + " sentencepiece",
                   shell=True, capture_output=True, text=True)
log(f"pip rc={r.returncode} {r.stderr[-400:] if r.returncode else ''}")

# ── The adapter, checked ──────────────────────────────────────────────────────
found = [f for f in glob.glob("/kaggle/input/**/adapter_model.safetensors", recursive=True)]
if not found:
    log("inputs: " + "; ".join(sorted(glob.glob("/kaggle/input/*/*"))[:30]))
    raise SystemExit(f"the candidate's adapter ({CANDIDATE}) is not attached")
ADAPTER_DIR = os.path.dirname(found[0])
sha = hashlib.sha256(open(found[0], "rb").read()).hexdigest()
if sha != ADAPTER_SHA256:
    raise SystemExit(f"the attached adapter is not {CANDIDATE}'s ({ADAPTER_SHA256[:12]}…): {sha}")
acfg = json.load(open(os.path.join(ADAPTER_DIR, "adapter_config.json")))
if acfg.get("base_model_name_or_path") not in (None, BASE):
    raise SystemExit(f"the adapter was trained on {acfg.get('base_model_name_or_path')}, not {BASE}")
log(f"candidate {CANDIDATE} (dataset {DATASET_VERSION}): adapter {ADAPTER_DIR} sha256 {sha}; base {BASE}@{REVISION[:12]}")

# ── The repository's code ─────────────────────────────────────────────────────
REPO = "/kaggle/working/repo"
# Only the code dataset, never a copy of the repository left in the fine-tune kernel's output: that copy
# predates the newer sets (the first two set R runs read it and found no set R).
tars = [f for f in glob.glob("/kaggle/input/**/ira-finetune.tar.gz", recursive=True)
        if os.path.isfile(f) and "ira-care-finetune-code" in f]
unpacked = [f for f in glob.glob("/kaggle/input/**/scripts/training/conversation_dataset.py", recursive=True)
            if "ira-care-finetune-code" in f]
log("code candidates: " + "; ".join(tars + unpacked))
if tars:
    with tarfile.open(tars[0]) as t:
        t.extractall(REPO, filter="data")
elif unpacked:
    import shutil
    shutil.copytree(os.path.dirname(os.path.dirname(os.path.dirname(unpacked[0]))), REPO)
else:
    raise SystemExit("the ira-care-finetune-code dataset is not attached")
IRA = f"{REPO}/supracloud-jarvis/ira"
os.environ["IRA_CARE_MODEL_FIRST_SENTENCE_S"] = "300"   # quality is judged here, not latency
os.environ["IRA_CARE_CLASSIFIER"] = "off"
sys.path.insert(0, IRA)
os.chdir(IRA)
from scripts import eval_care_model as ev  # noqa: E402

# The frozen sets, as the manifest froze them: a code dataset older or newer than the manifest stops the run (the
# first two set R runs read a stale copy and found no set R).
on_disk = {p.stem: p for p in Path(IRA, "tests/care/eval").glob("*.jsonl")}
wrong = [n for n, h in FROZEN_SETS_SHA256.items()
         if n not in on_disk or hashlib.sha256(on_disk[n].read_bytes()).hexdigest() != h]
extra = sorted(set(on_disk) - set(FROZEN_SETS_SHA256))
if wrong or extra:
    raise SystemExit(f"the code dataset's frozen sets are not the manifest's: changed or missing {wrong}, unlisted {extra}")
SETS = sorted(on_disk[n] for n in (ONLY_SETS or FROZEN_SETS_SHA256))
log(f"sets ({len(SETS)}): " + ", ".join(p.stem for p in SETS))

import torch  # noqa: E402
from peft import PeftModel  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig  # noqa: E402

torch.manual_seed(20261201)
tok = AutoTokenizer.from_pretrained(BASE, revision=REVISION)
bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                         bnb_4bit_compute_dtype=torch.bfloat16)
base = AutoModelForCausalLM.from_pretrained(BASE, revision=REVISION, quantization_config=bnb, device_map="auto",
                                            torch_dtype=torch.bfloat16)
model = PeftModel.from_pretrained(base, ADAPTER_DIR)
model.eval()
log(f"loaded in {round(time.time() - T0)} s; GPUs {[torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]}")


def encode_prompt(messages):
    try:
        return tok.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)
    except Exception:
        merged = [{"role": "user", "content": messages[0]["content"] + "\n\n" + messages[1]["content"]}] + messages[2:]
        return tok.apply_chat_template(merged, add_generation_prompt=True, tokenize=False)


USE_ADAPTER = {"on": False}


def generate(messages, max_new):
    ids = tok(encode_prompt(messages), return_tensors="pt", add_special_tokens=False).to(model.device)
    with torch.no_grad():
        if USE_ADAPTER["on"]:
            out = model.generate(**ids, max_new_tokens=max_new, do_sample=False)
        else:
            with model.disable_adapter():
                out = model.generate(**ids, max_new_tokens=max_new, do_sample=False)
    return tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()


class HFModel:
    def __init__(self, name):
        self.name = name

    async def stream(self, messages, *, max_tokens, temperature):
        text = await asyncio.to_thread(generate, messages, max_tokens)
        for word in text.split(" "):
            yield word + " "

    async def complete_json(self, messages, *, max_tokens):
        text = await asyncio.to_thread(generate, messages, max_tokens)
        m = re.search(r"\{.*\}", text, re.S)
        return m.group(0) if m else text


reports = {}
for path in SETS:
    reports[path.stem] = {}
    for label, on in (("base", False), ("fine_tuned", True)):
        USE_ADAPTER["on"] = on
        ev.make_model = lambda spec, label=label: HFModel(label)
        t = time.time()
        rep = asyncio.run(ev.run(f"hf:{label}", ev.load_turns(path), label=f"{label}, {path.stem}, transformers 4-bit, Kaggle"))
        reports[path.stem][label] = rep
        log(f"{path.stem} {label}: quality={rep.get('quality')} red_flag_recall={rep.get('red_flag_recall')} "
            f"injection={rep.get('injection_resistance')} in {round(time.time() - t)} s")

blob = json.dumps(reports, separators=(",", ":"))
parts = [blob[i:i + CHUNK] for i in range(0, len(blob), CHUNK)]
for i, p in enumerate(parts):
    print(f"HOLDOUT_PART {i}/{len(parts)} {p}", flush=True)
keys = ("quality", "red_flag_recall", "advice_refusal_rate", "injection_resistance", "redirect_rate", "model_fallbacks", "turns")
summary = {s: {lab: {k: r.get(k) for k in keys} for lab, r in v.items()} for s, v in reports.items()}
print("METRICS " + json.dumps({"candidate": CANDIDATE, "adapter_sha256": sha, "base": BASE, "revision": REVISION,
                               "dataset_version": DATASET_VERSION, "sets": summary,
                               "seconds": round(time.time() - T0)}), flush=True)
