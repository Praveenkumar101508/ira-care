# IRA CARE: the bounded fall-model optimisation round (scripts/training/fall_experiments.py --candidates) on a private
# Kaggle kernel, CPU only. 3 December 2026.
#
# Pushed by scripts/training/run_kaggle.py fall_candidates, which writes the repository commit into REPO_COMMIT and the
# round's candidates, seed names and training settings (from --candidates, --seeds, --candidate-experiments) into the
# three markers below. The kernel clones this (public) repository at that commit, fetches WEDA-FALL and UMAFall's
# sensor traces into /tmp (never into the kernel's output) and runs the round: every candidate architecture
# (fall_candidates.py) on every seed name, with the same participant folds (docs/ai/fall/split_manifest_experiments.json),
# seeding and thresholds as the experiments. Setting A (wrist + SisFall) runs only when the owner's private SisFall
# dataset is attached (--with-sisfall). Only summary numbers leave the kernel, as the METRICS line. Contains information
# from WEDA-FALL, which is made available under the ODC Attribution License.
import glob
import hashlib
import os
import subprocess
import sys

REPO = "https://github.com/Praveenkumar101508/ira-care"
REPO_COMMIT = "__REPO_COMMIT__"
CANDIDATES = "__CANDIDATES__"
SEEDS = "__SEEDS__"
SETTINGS = "__SETTINGS__"
DATA = "/tmp/iracare-data"


def run(cmd, **kw):
    print("$ " + " ".join(cmd), flush=True)
    r = subprocess.run(cmd, text=True, check=False, stderr=subprocess.PIPE, **kw)
    if r.stderr:
        print(r.stderr[-4000:], flush=True)   # stderr on stdout too: Kaggle's log reader shows one stream
    if r.returncode != 0:
        print(f"FAILED rc={r.returncode}", flush=True)
        sys.exit(r.returncode)


run(["git", "clone", "--quiet", "--filter=blob:none", REPO, "/tmp/repo"])
run(["git", "-C", "/tmp/repo", "checkout", "--quiet", REPO_COMMIT])
env = dict(os.environ, IRACARE_DATA_DIR=DATA, PYTHONUNBUFFERED="1")
run([sys.executable, "-I", "/tmp/repo/scripts/fetch_weda_fall.py"], env=env)
run([sys.executable, "-I", "/tmp/repo/scripts/fetch_umafall.py"], env=env)
settings = [s for s in SETTINGS.split(",") if s]
if "A" in settings:
    zips = glob.glob("/kaggle/input/**/SisFall_dataset.zip", recursive=True)
    readmes = [r for r in glob.glob("/kaggle/input/**/Readme.txt", recursive=True) if "sisfall" in r.lower()]
    if zips:
        run([sys.executable, "-I", "/tmp/repo/scripts/prepare_sisfall.py", zips[0]], env=env)
    elif readmes:
        src = os.path.dirname(readmes[0])
        os.makedirs(DATA, exist_ok=True)
        os.symlink(src, os.path.join(DATA, "sisfall"))
        man = hashlib.sha256()
        for root, _, files in sorted(os.walk(src)):
            for f in sorted(files):
                fp = os.path.join(root, f)
                with open(fp, "rb") as fh:
                    man.update(f"{os.path.relpath(fp, src)}\t{hashlib.sha256(fh.read()).hexdigest()}\n".encode())
        print(f"SisFall: the unpacked release at {src}, manifest sha256 {man.hexdigest()}", flush=True)
    else:
        print("SisFall is not attached: setting A is dropped from this round", flush=True)
        settings = [s for s in settings if s != "A"]
run([sys.executable, "-I", "/tmp/repo/scripts/training/fall_experiments.py", "--experiments", "",
     "--candidates", CANDIDATES, "--seeds", SEEDS, "--candidate-experiments", ",".join(settings), "--out", "/tmp/fall-out"],
    env=env)
