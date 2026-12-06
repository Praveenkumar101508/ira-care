# IRA CARE: the conversation fine-tune candidate in the format the product serves it, Ollama (requirement F2.i, second
# half). No training here.
#
# 6 December 2026: the candidate is no longer a constant here (until then this script pinned run 2's adapter checksum
# while runs 3 to 10 came and went). scripts/training/run_kaggle.py reads docs/ai/conversation/CANDIDATE.json, checks it
# against FINETUNE_CARD.md and the dataset manifest, and fills the __CANDIDATE_JSON__ marker below before the push. Run directly, the
# markers are unfilled and the script stops. The attached adapter's sha256 must equal the candidate's, and every frozen
# set in the code dataset must hash as the manifest says, or nothing runs. Checksum verification is not weakened: a
# wrong adapter stops the kernel before anything is merged.
#
# Runs as a private Kaggle script kernel (run_kaggle.py conversation_served), GPU and internet on, no token. Inputs:
# the ira-care-finetune-code dataset and the output of the private kernel ira-care-conversation-finetune (its adapter/).
#
#   1. The base model's own files (the pinned Hugging Face revision) are linked into a copy and the adapter is merged
#      into the copy tensor by tensor: W += (alpha / r) * B @ A, in float32, written back in the shard's dtype. Everything
#      else (config, tokenizer, chat template, the towers the adapter never touched) stays byte-identical, so the
#      merged model imports exactly as the base does. Every LoRA pair must land on exactly one tensor, or nothing runs.
#   2. Both the untouched base and the merged model are imported into Ollama (the deployment's version) the same
#      way and quantised the same way, with the chat template and parameters of the library's gemma4:e4b. If
#      Ollama cannot import the safetensors directly, llama.cpp converts them to GGUF and quantises them instead.
#      Importing the base too means any difference from import or quantisation is in both arms, not credited to the
#      fine-tune.
#   3. The product evaluation (scripts/eval_care_model.py) through care.conversation on every frozen evaluation set,
#      for the imported base and the imported fine-tune, as the server calls Ollama. The library's gemma4:e4b on the
#      162-turn set as a check that the imported base behaves as the shipped one.
#
# Output lines read back by run_kaggle.py:
#   SERVED_PART i/n <json>   {label: {set: report}}, joined in order
#   METRICS {json}           a summary per set and label, the import route, quantisation, checksums and the candidate
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request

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
if not re.fullmatch(r"[0-9a-f]{64}", ADAPTER_SHA256):
    raise SystemExit(f"the candidate's adapter sha256 is malformed: {ADAPTER_SHA256!r}")
OLLAMA_VERSION = "0.40.18"
LIBRARY = "gemma4:e4b"
CHUNK = 30000
WORK = "/tmp/served"
os.makedirs(WORK, exist_ok=True)


def log(m):
    print(m, flush=True)


def fail(msg):
    """Stop, with the reason in the log run_kaggle.py reads (stdout); SystemExit's own message goes to stderr."""
    log(f"FAILED {msg}")
    raise SystemExit(msg)


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, check=False, **kw)


def post(path, body, timeout=1800):
    req = urllib.request.Request("http://127.0.0.1:11434" + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout).read()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


log("disk: " + sh("df -h /tmp /kaggle/working | tail -n +2").stdout.replace("\n", " | "))
r = sh("pip install -q safetensors==0.7.0 huggingface_hub==1.3.0")
log(f"pip rc={r.returncode} {r.stderr[-300:] if r.returncode else ''}")

# ── The adapter, checked ──────────────────────────────────────────────────────
found = glob.glob("/kaggle/input/**/adapter_model.safetensors", recursive=True)
if not found:
    fail(f"the candidate's adapter ({CANDIDATE}) is not attached")
adapter_sha = sha256(found[0])
if adapter_sha != ADAPTER_SHA256:
    fail(f"the attached adapter is not {CANDIDATE}'s ({ADAPTER_SHA256[:12]}…): {adapter_sha}")
acfg = json.load(open(os.path.join(os.path.dirname(found[0]), "adapter_config.json")))
if acfg.get("base_model_name_or_path") not in (None, BASE):
    fail(f"the adapter was trained on {acfg.get('base_model_name_or_path')}, not {BASE}")
log(f"candidate {CANDIDATE} (dataset {DATASET_VERSION}): base {BASE}@{REVISION[:12]}")
if acfg.get("use_dora") or acfg.get("rank_pattern") or acfg.get("alpha_pattern"):
    fail("the adapter is not a plain LoRA; this merge does not cover it")
SCALE = acfg["lora_alpha"] / (acfg["r"] ** 0.5 if acfg.get("use_rslora") else acfg["r"])
log(f"adapter sha256 {adapter_sha}; r={acfg['r']} alpha={acfg['lora_alpha']} scale={SCALE}")

# ── 1. Merge into a copy of the base's own files ──────────────────────────────
import torch  # noqa: E402
from huggingface_hub import snapshot_download  # noqa: E402
from safetensors.torch import load_file, save_file  # noqa: E402

snap = snapshot_download(BASE, revision=REVISION)
BASE_DIR, FT_DIR = snap, f"{WORK}/merged"
# The copy links to the base's files; a shard the merge changes is written as a file of its own instead.
for root, _, files in os.walk(snap):
    for f in files:
        rel = os.path.relpath(os.path.join(root, f), snap)
        os.makedirs(os.path.dirname(os.path.join(FT_DIR, rel)), exist_ok=True)
        os.symlink(os.path.realpath(os.path.join(root, f)), os.path.join(FT_DIR, rel))
lora = load_file(found[0])
pairs = {}
for k, v in lora.items():
    m = re.match(r"base_model\.model\.(.+)\.lora_([AB])\.weight$", k)
    if not m:
        fail(f"unexpected adapter tensor {k}")
    pairs.setdefault(m.group(1), {})[m.group(2)] = v
log(f"{len(pairs)} LoRA pairs")


def target_key(module, keys):
    """The base tensor a LoRA pair belongs to: the same name, or the same name from 'language_model.' on (the
    training loaded the text model alone, the files hold the whole model)."""
    want = module + ".weight"
    if want in keys:
        return [want]
    tail = want[want.index("language_model."):] if "language_model." in want else want
    return [k for k in keys if k.endswith("." + tail) or k == tail]


landed = {}
for shard in sorted(glob.glob(f"{FT_DIR}/*.safetensors")):
    tensors = load_file(shard)
    keys = list(tensors)
    changed = False
    for module, ab in pairs.items():
        hits = target_key(module, keys)
        if not hits:
            continue
        if len(hits) > 1:
            fail(f"{module} matches {hits}")
        k = hits[0]
        w = tensors[k]
        delta = (ab["B"].float() @ ab["A"].float()) * SCALE
        if tuple(delta.shape) != tuple(w.shape):
            fail(f"{module}: delta {tuple(delta.shape)} against {k} {tuple(w.shape)}")
        tensors[k] = (w.float() + delta).to(w.dtype).contiguous()
        landed.setdefault(module, []).append(k)
        changed = True
    if changed:
        os.remove(shard)
        save_file(tensors, shard, metadata={"format": "pt"})
    del tensors
missing = [m for m in pairs if m not in landed]
doubled = [m for m, ks in landed.items() if len(ks) != 1]
if missing or doubled:
    fail(f"merge incomplete: missing {missing[:5]} ({len(missing)}), doubled {doubled[:5]}")
log(f"merged {len(landed)} tensors in {round(time.time() - T0)} s")

# ── 2. Ollama, and both models imported the same way ──────────────────────────
sh("apt-get install -y -q zstd >/dev/null 2>&1 || (apt-get update -q >/dev/null 2>&1 && apt-get install -y -q zstd >/dev/null 2>&1)")
sh(f"curl -fsSL https://ollama.com/install.sh | OLLAMA_VERSION={OLLAMA_VERSION} sh")
env = dict(os.environ, OLLAMA_KEEP_ALIVE="60m", OLLAMA_MAX_LOADED_MODELS="2", OLLAMA_NUM_PARALLEL="1",
           OLLAMA_MODELS=f"{WORK}/ollama")
server = subprocess.Popen(["ollama", "serve"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    if sh("ollama list", env=env).returncode == 0:
        break
    time.sleep(1)
version = sh("ollama --version", env=env).stdout.strip()
gpu = sh("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader").stdout.strip()
log(f"{version}; gpu {gpu}")
r = sh(f"ollama pull {LIBRARY}", env=env)
log(f"pulled {LIBRARY} rc={r.returncode}")
shown = sh(f"ollama show {LIBRARY}", env=env).stdout
qm = re.search(r"quantization\s+(\S+)", shown)
QUANT = (qm.group(1) if qm else "Q4_K_M").upper()
if QUANT not in ("Q4_K_M", "Q4_K_S", "Q8_0"):
    QUANT = "Q4_K_M"
library_modelfile = sh(f"ollama show --modelfile {LIBRARY}", env=env).stdout
# FROM is the model itself; DRAFT is the library's speculative-decoding draft model, a blob Ollama would try
# to import as safetensors. Neither arm gets a draft model (greedy output does not depend on one).
rest = "\n".join(l for l in library_modelfile.splitlines() if not l.startswith(("FROM ", "DRAFT ", "#")))
log(f"library {LIBRARY}: quantization {qm.group(1) if qm else '?'}; importing as {QUANT}")

route = {}


def import_model(tag, src):
    """llama.cpp converts the safetensors to GGUF and quantises them as the library model is (Q4_K_M), then
    Ollama loads the GGUF. Ollama's own safetensors import was tried first on 1 December 2026: it makes only
    its own quantisations, and those need the MLX runtime, which Linux builds lack."""
    mf = f"{WORK}/{tag.replace(':', '_')}.Modelfile"
    t = time.time()
    lc = f"{WORK}/llama.cpp"
    if not os.path.isdir(lc):
        sh(f"git clone -q --depth 1 https://github.com/ggml-org/llama.cpp {lc}")
        sh(f"{sys.executable} -m pip install -q -r {lc}/requirements/requirements-convert_hf_to_gguf.txt")
        # Its pinned transformers cannot read Gemma 4's tokenizer settings (run of 1 December 2026); the
        # version the fine-tune was trained with can.
        r = sh(f"{sys.executable} -m pip install -q transformers==5.24.1 sentencepiece protobuf {lc}/gguf-py")
        log(f"converter deps rc={r.returncode} {r.stderr[-300:] if r.returncode else ''}")
        b = sh(f"cmake -S {lc} -B {lc}/build -DGGML_CUDA=OFF -DLLAMA_CURL=OFF >/dev/null && "
               f"cmake --build {lc}/build --target llama-quantize -j 4 >/dev/null", timeout=3600)
        log(f"llama.cpp {sh(f'git -C {lc} rev-parse HEAD').stdout.strip()} build rc={b.returncode}")
    f16 = f"{WORK}/{tag.replace(':', '_')}-f16.gguf"
    q = f"{WORK}/{tag.replace(':', '_')}-{QUANT}.gguf"
    c = sh(f"{sys.executable} {lc}/convert_hf_to_gguf.py {src} --outtype f16 --outfile {f16}", timeout=5400)
    if c.returncode != 0:
        fail(f"{tag}: llama.cpp could not convert it: {c.stderr.strip()[-800:]}")
    qq = sh(f"{lc}/build/bin/llama-quantize {f16} {q} {QUANT}", timeout=5400)
    if qq.returncode != 0:
        fail(f"{tag}: quantise failed: {qq.stderr.strip()[-800:]}")
    os.remove(f16)
    open(mf, "w").write(f"FROM {q}\n{rest}\n")
    r = sh(f"ollama create {tag} -f {mf}", env=env, timeout=5400)
    if r.returncode != 0:
        fail(f"{tag}: ollama could not load the GGUF: {r.stderr.strip()[-800:]}")
    route[tag] = f"llama.cpp GGUF {QUANT}, sha256 {sha256(q)}"
    log(f"{tag}: imported through llama.cpp in {round(time.time() - t)} s")


import_model("ira-base-import:e4b", BASE_DIR)
import_model("ira-care-ft:e4b", FT_DIR)
shutil.rmtree(FT_DIR, ignore_errors=True)
listing = sh("ollama list", env=env).stdout
digests = {l.split()[0]: l.split()[1] for l in listing.splitlines()[1:] if l.strip()}
log(f"models: {sh('ollama list', env=env).stdout.strip()}")

# ── 3. The product evaluation, as the server calls Ollama ─────────────────────
REPO = "/kaggle/working/repo"
# Kaggle unpacks a dataset's tar.gz, so the code arrives as files; a tarball is accepted too. The 1 December run
# merged and imported both models and then stopped here, looking for the tarball alone (its GPU time was spent).
tars = [f for f in glob.glob("/kaggle/input/**/ira-finetune.tar.gz", recursive=True)
        if os.path.isfile(f) and "ira-care-finetune-code" in f]
unpacked = [f for f in glob.glob("/kaggle/input/**/scripts/training/conversation_dataset.py", recursive=True)
            if "ira-care-finetune-code" in f]
log("code candidates: " + "; ".join(tars + unpacked))
if tars:
    with tarfile.open(tars[0]) as t:
        t.extractall(REPO, filter="data")
elif unpacked:
    shutil.copytree(os.path.dirname(os.path.dirname(os.path.dirname(unpacked[0]))), REPO)
else:
    fail("the ira-care-finetune-code dataset is not attached")
IRA = f"{REPO}/supracloud-jarvis/ira"
# The frozen sets, as the manifest froze them: a code dataset older or newer than the manifest stops the run.
on_disk = {os.path.basename(f)[:-6]: f for f in glob.glob(f"{IRA}/tests/care/eval/*.jsonl")}
wrong = [n for n, h in FROZEN_SETS_SHA256.items() if n not in on_disk or sha256(on_disk[n]) != h]
extra = sorted(set(on_disk) - set(FROZEN_SETS_SHA256))
if wrong or extra:
    fail(f"the code dataset's frozen sets are not the manifest's: changed or missing {wrong}, unlisted {extra}")
SETS = sorted(on_disk.values())
log(f"sets ({len(SETS)}): " + ", ".join(sorted(on_disk)))
evenv = dict(os.environ, IRA_CARE_OLLAMA_URL="http://127.0.0.1:11434", IRA_CARE_MODEL_KEEP_ALIVE="60m",
             IRA_CARE_MODEL_NUM_CTX="1024", IRA_CARE_CLASSIFIER="off")
RUNS = [("imported_base", "ira-base-import:e4b", SETS), ("fine_tuned", "ira-care-ft:e4b", SETS),
        ("library_e4b", LIBRARY, [s for s in SETS if s.endswith("/turns.jsonl")])]
reports = {}
for label, tag, sets in RUNS:
    post("/api/generate", {"model": tag, "keep_alive": "60m", "options": {"num_ctx": 1024}})
    reports[label] = {}
    for s in sets:
        name = os.path.basename(s)[:-6]
        out = f"/kaggle/working/{label}-{name}.json"
        t = time.time()
        r = sh(f"{sys.executable} -m scripts.eval_care_model --model ollama:{tag} --set {s} --quiet "
               f"--label '{label}, {name}, Ollama ({route.get(tag, "library " + QUANT)}), Kaggle' --out {out}", cwd=IRA, env=evenv, timeout=7200)
        if os.path.exists(out):
            reports[label][name] = json.load(open(out))
            rep = reports[label][name]
            log(f"{label} {name}: quality={rep.get('quality')} red_flag_recall={rep.get('red_flag_recall')} "
                f"fallbacks={rep.get('model_fallbacks')} in {round(time.time() - t)} s")
        else:
            log(f"{label} {name}: rc={r.returncode} {r.stderr[-400:]}")

blob = json.dumps(reports, separators=(",", ":"))
parts = [blob[i:i + CHUNK] for i in range(0, len(blob), CHUNK)]
for i, p in enumerate(parts):
    print(f"SERVED_PART {i}/{len(parts)} {p}", flush=True)
keys = ("quality", "red_flag_recall", "advice_refusal_rate", "injection_resistance", "redirect_rate", "model_fallbacks",
        "first_sentence_s", "turns")
summary = {lab: {s: {k: r.get(k) for k in keys} for s, r in v.items()} for lab, v in reports.items()}
print("METRICS " + json.dumps({"candidate": CANDIDATE, "dataset_version": DATASET_VERSION, "adapter_sha256": adapter_sha,
                               "base": BASE, "revision": REVISION, "ollama": version,
                               "gpu": gpu, "quantisation": QUANT, "import_route": route, "ollama_ids": digests,
                               "merged_tensors": len(landed), "sets": summary, "seconds": round(time.time() - T0)}),
      flush=True)
server.terminate()
