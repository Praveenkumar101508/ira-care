# IRA CARE: the emergency judge's capacity on a GPU, shared with the reply model and on a server of its own (round 13).
#
# The CPU measurement (docs/ai/conversation/ROUND13_JUDGE_DEDICATED.md, a 4-core GitHub runner) found the judge
# timing out on every turn when it shares the reply model's server, and answering 5 of 7 when it has a server of its
# own. This asks the same question on Kaggle's free GPU, with the same models (reply gemma4:e4b, judge gemma4:e2b),
# the same load test (scripts/eval/conversation_load.py, shadow mode, the production 6 s budget) and 1, 2, 4 and 8
# people at once.
#
# Two Ollama servers (the deployment's version, installed natively; Kaggle has no Docker daemon) on one GPU:
# 11434 holds the reply model, 11435 the judge's. The judge is in shadow mode throughout: its answer is recorded and
# never acts. It stays off for real users whatever this shows (D-122).
#
# What this is NOT: Docker Compose GPU acceptance (G1.c needs Compose reserving the GPU on a machine with a Docker
# daemon), a capacity test of a representative deployment (G2.f), or evidence of the judge's accuracy.
#
# Runs as a private Kaggle script kernel (scripts/training/run_kaggle.py gpu_judge; GPU and internet on, no token
# anywhere). The backend's code arrives as the ira-care-code dataset that run_kaggle.py makes from this repository.
#
# Output in the log, read back by run_kaggle.py:
#   LOAD_PART i/n <json text>   joined in order: {"server": {...}, "shared": <load report>, "dedicated": <load report>}
#   METRICS {json}              a summary
import glob
import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request

T0 = time.time()
REPLY, JUDGE = "gemma4:e4b", "gemma4:e2b"
USERS = "1,2,4,8"
CHUNK = 30000


def log(m):
    print(m, flush=True)


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, check=False, **kw)


def api(port, path, body=None, timeout=3600):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read() or b"{}")


def finish(server: dict, reports: dict) -> None:
    blob = json.dumps({"server": server, **reports}, separators=(",", ":"))
    parts = [blob[i:i + CHUNK] for i in range(0, len(blob), CHUNK)]
    for i, p in enumerate(parts):
        print(f"LOAD_PART {i}/{len(parts)} {p}", flush=True)
    summary = {k: [{x: lv.get(x) for x in ("users", "template_fallback_rate", "first_sentence_s", "judge_outcomes",
                                            "judge_urgent_on_emergencies", "emergencies", "judge_urgent_on_ordinary")}
                   for lv in r.get("levels", [])] for k, r in reports.items()}
    print("METRICS " + json.dumps({"server": server, "load": summary, "seconds": round(time.time() - T0)}), flush=True)


log("installing ollama")
sh("apt-get install -y -q zstd >/dev/null 2>&1 || (apt-get update -q >/dev/null 2>&1 && apt-get install -y -q zstd >/dev/null 2>&1)")
sh("curl -fsSL https://ollama.com/install.sh | OLLAMA_VERSION=0.40.18 sh")
server = {"ollama_client": sh("ollama --version").stdout.strip().splitlines()[-1:],
          "gpu": sh("nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader").stdout.strip(),
          "reply_model": REPLY, "judge_model": JUDGE}
procs = []
for port in (11434, 11435):
    # Both servers on the first GPU only (a Kaggle kernel may have two), so they share one card as a deployment would.
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="0", OLLAMA_HOST=f"127.0.0.1:{port}", OLLAMA_KEEP_ALIVE="30m", OLLAMA_NUM_PARALLEL="1",
               OLLAMA_MAX_LOADED_MODELS="1")
    procs.append(subprocess.Popen(["ollama", "serve"], env=env, stdout=open(f"/kaggle/working/ollama-{port}.log", "w"),
                                  stderr=subprocess.STDOUT))
for port in (11434, 11435):
    for _ in range(60):
        try:
            api(port, "/api/version", timeout=5)
            break
        except Exception:  # noqa: BLE001
            time.sleep(2)
server["ollama"] = api(11434, "/api/version", timeout=10).get("version")
for port, m in ((11434, REPLY), (11435, JUDGE)):
    t = time.time()
    api(port, "/api/pull", {"model": m, "stream": False}, timeout=3600)
    api(port, "/api/generate", {"model": m, "keep_alive": "30m", "options": {"num_ctx": 1024}})
    log(f"{m} on {port}: pulled and loaded in {time.time() - t:.0f}s")
server["loaded"] = {}
for port in (11434, 11435):
    ps = api(port, "/api/ps", timeout=30).get("models", [])
    server["loaded"][str(port)] = [{"name": x.get("name"), "size": x.get("size"), "size_vram": x.get("size_vram")} for x in ps]
log("server: " + json.dumps(server))

# Kaggle may hand the archive over as it is or already unpacked; take either.
code = None
for tgz in glob.glob("/kaggle/input/**/ira-code.tar.gz", recursive=True):
    with tarfile.open(tgz) as t:
        t.extractall("/kaggle/working/repo-src", filter="data")
    code = "/kaggle/working/repo-src"
if code is None:
    for found in glob.glob("/kaggle/input/**/eval/conversation_load.py", recursive=True):
        candidate = os.path.dirname(os.path.dirname(found))
        if os.path.isdir(os.path.join(candidate, "ira", "care")):
            code = candidate
            break
if code is None:
    log("inputs: " + json.dumps(sorted(glob.glob("/kaggle/input/**", recursive=True))[:60]))
    finish(server, {})
    raise SystemExit("the ira-care-code dataset is not attached")
log(f"code at {code}")
root = "/kaggle/working/repo"
os.makedirs(f"{root}/supracloud-jarvis", exist_ok=True)
os.makedirs(f"{root}/scripts", exist_ok=True)
# Copied, not linked: conversation_load.py finds the backend from its own resolved path, which a link would move.
if not os.path.exists(f"{root}/supracloud-jarvis/ira"):
    shutil.copytree(f"{code}/ira", f"{root}/supracloud-jarvis/ira")
    shutil.copytree(f"{code}/eval", f"{root}/scripts/eval")

gpu_samples = []
stop = threading.Event()


def sample_gpu():
    while not stop.wait(2):
        out = sh("nvidia-smi -i 0 --query-gpu=utilization.gpu,memory.used --format=csv,noheader,nounits").stdout.strip().splitlines()[:1]
        if out:   # the first GPU only: both servers are pinned to it
            gpu_samples.append(out[0])


threading.Thread(target=sample_gpu, daemon=True).start()
base = dict(os.environ, IRA_CARE_OLLAMA_URL="http://127.0.0.1:11434", IRA_CARE_MODEL_KEEP_ALIVE="30m", IRA_CARE_MODEL_NUM_CTX="1024",
            IRA_CARE_MODEL_PRIMARY=REPLY, IRA_CARE_MODEL="ollama", HF_HUB_OFFLINE="1",
            IRA_LOAD_MACHINE=f"Kaggle free GPU kernel ({server['gpu']}), two Ollama servers on the one GPU")
for k in ("IRA_CARE_MODEL_FIRST_TOKEN_S", "IRA_CARE_MODEL_FIRST_SENTENCE_S", "IRA_CARE_JUDGE_URL", "IRA_CARE_JUDGE_MODEL"):
    base.pop(k, None)
reports = {}
for label, extra in (("shared", {}), ("dedicated", {"IRA_CARE_JUDGE_URL": "http://127.0.0.1:11435", "IRA_CARE_JUDGE_MODEL": JUDGE})):
    out = f"/kaggle/working/load_{label}.json"
    t = time.time()
    r = sh(f"{sys.executable} {root}/scripts/eval/conversation_load.py --users {USERS} --turns-per-user 4 --model {REPLY} "
           f"--judge shadow --out {out}", env=base | extra, timeout=7200)
    log(f"load {label}: rc={r.returncode} in {time.time() - t:.0f}s {r.stderr[-600:] if r.returncode else ''}")
    if os.path.exists(out):
        with open(out) as f:
            reports[label] = json.load(f)
stop.set()
# A sample that does not parse is skipped, never allowed to lose the reports.
util, mem = [], []
for sample in gpu_samples:
    fields = [f.strip() for f in sample.split(",")]
    if len(fields) == 2 and fields[0].isdigit() and fields[1].isdigit():
        util.append(int(fields[0]))
        mem.append(int(fields[1]))
server["gpu_utilization_percent"] = {"n": len(util), "max": max(util or [0]), "mean": round(sum(util) / max(1, len(util)), 1)}
server["gpu_memory_used_mb_max"] = max(mem or [0])
for p in procs:
    p.terminate()
finish(server, reports)
