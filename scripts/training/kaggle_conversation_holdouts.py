# IRA CARE: a conversation fine-tune and the base model on frozen hold-out sets (requirement F2.i, first half). No training.
#
# 5 December 2026: run 10's adapter (the first to pass the gate since set S was frozen) and the base model on hold-out
# set S alone, scored once. Set S had never been scored by any adapter.
#
# 3 December 2026 (second run): run 8's adapter and the base model on EVERY frozen set, the 18 files under tests/care/eval
# (round 9 to round 13 including set R, and the 162-turn set), with the corrected redirect check: the hold-out half of
# requirement F2.i for run 8. Earlier the same day: set R alone (base 7/40, run 8 33/40). Earlier: run 3 (and run 2).
#
# Runs as a private Kaggle script kernel (scripts/training/run_kaggle.py conversation_holdouts). Inputs:
#   - the ira-care-finetune-code dataset (the repository's conversation code, evaluation sets and dataset), and
#   - the OUTPUT of the private kernel ira-care-conversation-finetune (its adapter/ folder), attached as a kernel
#     source. The adapter's sha256 must equal the one the run recorded (ADAPTER_SHA256), or nothing runs.
#
# For each frozen evaluation set (supracloud-jarvis/ira/tests/care/eval/*.jsonl, rounds 9 to 12 and the 162-turn set):
# the product evaluation (scripts/eval_care_model.py) through care.conversation exactly as the server runs it (rules
# first, the model behind the guard), once with the base model and once with base + adapter, both served by
# transformers in 4 bit and decoded greedily. None of these sets was used to train or to choose a checkpoint, and
# the dataset builder drops anything that nearly copies them.
#
# Output lines read back by run_kaggle.py:
#   HOLDOUT_PART i/n <json>   {set: {"base": report, "fine_tuned": report}}, joined in order
#   METRICS {json}            a summary per set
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
BASE = "google/gemma-4-E4B-it"
REVISION = "4ecc2ba63bcac23ba4a767fc87025b1450f84c9c"
ADAPTER_SHA256 = "29ed99ef2f487eb252252cb39b32c3a472995b1cd8cda478e275bc935108503c"   # run 10 (dataset 2.7.0), FINETUNE_CARD
# Run 8 (dataset 2.5.0) was 83b0109a4e61346e16149add2c3438992325f5e43f2293706719825e00da355c.
# Run 3 was 550b2f9fa6e7c392924c7139e51653d31a42ef52d356eff9a9d546fb1c6af3d8; that output has since been replaced.
ONLY_SETS = ("round13_holdout_s",)   # run 10: the sealed set S, scored once. Empty means every frozen set.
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
    raise SystemExit("the gate-passing adapter is not attached")
ADAPTER_DIR = os.path.dirname(found[0])
sha = hashlib.sha256(open(found[0], "rb").read()).hexdigest()
if sha != ADAPTER_SHA256:
    raise SystemExit(f"the attached adapter is not the one recorded: {sha}")
log(f"adapter {ADAPTER_DIR} sha256 {sha}")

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

SETS = sorted(p for p in Path(IRA, "tests/care/eval").glob("*.jsonl") if not ONLY_SETS or p.stem in ONLY_SETS)
if not SETS:
    raise SystemExit(f"none of {ONLY_SETS} is in the code dataset")
log("sets: " + ", ".join(p.stem for p in SETS))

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
print("METRICS " + json.dumps({"adapter_sha256": sha, "base": BASE, "revision": REVISION, "sets": summary,
                               "seconds": round(time.time() - T0)}), flush=True)
