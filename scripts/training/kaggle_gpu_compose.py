# IRA CARE: the GPU profile's own model-server image on a GPU, and the conversation under load (round 13, G1.c).
#
# OUTCOME, 1 December 2026: Kaggle cancelled both runs (kernel versions 2 and 3) within about a minute, at the
# udocker install step, before any image was pulled. It looks like the platform stopping a container runtime in a
# kernel, so it is not retried or worked around. See docs/evidence/COMPUTE_RESOURCES.md, "Round 13". Kept as the
# record of what was tried.
#
# Runs as a private Kaggle script kernel (scripts/training/run_kaggle.py gpu_compose; GPU and internet on, no
# token anywhere). Kaggle has a GPU but no Docker daemon, so the image deploy/docker-compose.yml names for the
# model server (ollama/ollama:0.40.18) is run with udocker (Apache-2.0), which runs Docker images without a
# daemon (Kaggle's kernel runs as root, hence --allow-root) and can hand the host's NVIDIA driver to the container. The server gets deploy/compose.gpu.yml's
# settings (both models loaded together) and the GPU profile's chain (gemma4:12b, then gemma4:e4b).
#
# Then the backend's own conversation code (the ira-care-code dataset, made by run_kaggle.py from this
# repository) is driven through it by scripts/eval/conversation_load.py at 1, 2, 4 and 8 people at once, with the
# emergency judge off and then in shadow mode, at the production time budgets.
#
# What this does NOT show: Docker Compose itself reserving the GPU (`deploy.resources.reservations.devices`),
# and the API, worker and database containers. Those need a machine with a GPU and a Docker daemon.
#
# Output in the log, read back by run_kaggle.py:
#   LOAD_PART i/n <json text>   joined in order: {"server": {...}, "off": <load report>, "shadow": <load report>}
#   METRICS {json}              a summary
import glob
import json
import os
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request

T0 = time.time()
IMAGE = "ollama/ollama:0.40.18"
PRIMARY, SECONDARY = "gemma4:12b", "gemma4:e4b"
USERS = "1,2,4,8"
CHUNK = 30000


def log(m):
    print(m, flush=True)


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, check=False, **kw)


def api(path, body=None, timeout=3600):
    req = urllib.request.Request("http://127.0.0.1:11434" + path, data=json.dumps(body).encode() if body is not None else None,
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


server = {"image": IMAGE, "runner": "udocker", "settings": {}}
log("installing udocker")
r = sh(f"{sys.executable} -m pip install -q udocker==1.3.17 && udocker --allow-root install")
server["udocker_install"] = (r.stdout + r.stderr)[-300:]
r = sh(f"udocker --allow-root pull {IMAGE}", timeout=1800)
server["pull_rc"] = r.returncode
server["pull_tail"] = (r.stdout + r.stderr)[-300:]
r = sh(f"udocker --allow-root inspect {IMAGE}")
server["image_config_tail"] = r.stdout[-400:]
sh("udocker --allow-root rm ollama-gpu")
r = sh(f"udocker --allow-root create --name=ollama-gpu {IMAGE}")
server["create"] = r.stdout.strip()[-80:] or r.stderr.strip()[-200:]
r = sh("udocker --allow-root setup --nvidia --force ollama-gpu")
server["nvidia_setup"] = (r.stdout + r.stderr)[-400:]
os.makedirs("/kaggle/working/ollama-home", exist_ok=True)
env = {"OLLAMA_HOST": "127.0.0.1:11434", "OLLAMA_KEEP_ALIVE": "30m", "OLLAMA_NUM_PARALLEL": "1",
       # deploy/compose.gpu.yml: both models stay loaded on a 16 GB card.
       "OLLAMA_MAX_LOADED_MODELS": "2"}
server["settings"] = env
cmd = ["udocker", "--allow-root", "run", "--volume=/kaggle/working/ollama-home:/root/.ollama"] + [f"--env={k}={v}" for k, v in env.items()] + \
      ["ollama-gpu", "/bin/ollama", "serve"]
srv_log = open("/kaggle/working/ollama-server.log", "w")
proc = subprocess.Popen(cmd, stdout=srv_log, stderr=subprocess.STDOUT)
up = False
for _ in range(120):
    try:
        server["version"] = api("/api/version", timeout=5).get("version")
        up = True
        break
    except Exception:  # noqa: BLE001
        time.sleep(2)
server["up"] = up
server["gpu"] = sh("nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader").stdout.strip()
if not up:
    srv_log.flush()
    server["server_log_tail"] = open("/kaggle/working/ollama-server.log").read()[-2000:]
    log("the image's server did not come up under udocker")
    finish(server, {})
    sys.exit(0)

for m in (PRIMARY, SECONDARY):
    t = time.time()
    api("/api/pull", {"model": m, "stream": False}, timeout=3600)
    log(f"pulled {m} in {time.time() - t:.0f}s")
for m in (PRIMARY, SECONDARY):
    api("/api/generate", {"model": m, "keep_alive": "30m", "options": {"num_ctx": 1024}})
ps = api("/api/ps", timeout=30).get("models", [])
server["loaded"] = [{"name": x.get("name"), "size": x.get("size"), "size_vram": x.get("size_vram")} for x in ps]
server["both_on_gpu"] = len(ps) == 2 and all(x.get("size_vram") and x.get("size_vram") >= 0.9 * x.get("size", 1) for x in ps)
srv_log.flush()
server["server_log_gpu_lines"] = [l.strip()[:200] for l in open("/kaggle/working/ollama-server.log")
                                  if any(k in l for k in ("CUDA", "cuda", "GPU", "gpu", "inference compute"))][:12]
log("server: " + json.dumps({k: server[k] for k in ("version", "gpu", "loaded", "both_on_gpu")}))

# The repository layout conversation_load.py expects: <root>/supracloud-jarvis/ira and <root>/scripts/eval.
code = None
for tgz in glob.glob("/kaggle/input/**/ira-code.tar.gz", recursive=True):
    with tarfile.open(tgz) as t:
        t.extractall("/kaggle/working/repo-src", filter="data")
    code = "/kaggle/working/repo-src"
if code is None:
    raise SystemExit("the ira-care-code dataset is not attached")
root = "/kaggle/working/repo"
os.makedirs(f"{root}/supracloud-jarvis", exist_ok=True)
os.makedirs(f"{root}/scripts", exist_ok=True)
if not os.path.exists(f"{root}/supracloud-jarvis/ira"):
    os.symlink(f"{code}/ira", f"{root}/supracloud-jarvis/ira")
    os.symlink(f"{code}/eval", f"{root}/scripts/eval")

gpu_samples = []
stop = threading.Event()


def sample_gpu():
    while not stop.wait(2):
        out = sh("nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader,nounits").stdout.strip()
        if out:
            gpu_samples.append(out)


threading.Thread(target=sample_gpu, daemon=True).start()
reports = {}
base = dict(os.environ, IRA_CARE_OLLAMA_URL="http://127.0.0.1:11434", IRA_CARE_MODEL_KEEP_ALIVE="30m", IRA_CARE_MODEL_NUM_CTX="1024",
            IRA_CARE_MODEL_PRIMARY=PRIMARY, IRA_CARE_MODEL_SECONDARY=SECONDARY, IRA_CARE_MODEL="ollama", HF_HUB_OFFLINE="1")
base.pop("IRA_CARE_MODEL_FIRST_TOKEN_S", None)
base.pop("IRA_CARE_MODEL_FIRST_SENTENCE_S", None)
for judge in ("off", "shadow"):
    out = f"/kaggle/working/load_{judge}.json"
    t = time.time()
    r = sh(f"{sys.executable} {root}/scripts/eval/conversation_load.py --users {USERS} --turns-per-user 4 --model {PRIMARY} "
           f"--judge {judge} --out {out}", env=base, timeout=7200)
    log(f"load judge={judge}: rc={r.returncode} in {time.time() - t:.0f}s {r.stderr[-600:] if r.returncode else ''}")
    if os.path.exists(out):
        with open(out) as f:
            reports[judge] = json.load(f)
stop.set()
util = [int(s.split(",")[0]) for s in gpu_samples if s.split(",")[0].strip().isdigit()]
server["gpu_utilization_percent"] = {"n": len(util), "max": max(util or [0]), "mean": round(sum(util) / max(1, len(util)), 1)}
server["gpu_memory_used_mb_max"] = max([int(s.split(",")[1]) for s in gpu_samples if len(s.split(",")) > 1] or [0])
proc.terminate()
finish(server, reports)
