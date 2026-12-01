# IRA CARE: the fall experiments (scripts/training/fall_experiments.py) on a private Kaggle kernel, CPU only.
#
# Pushed by scripts/training/run_kaggle.py fall_experiments, which writes the repository commit into REPO_COMMIT.
# The kernel clones this (public) repository at that commit, fetches WEDA-FALL at its pinned commit into /tmp
# and UMAFall version 8's sensor-trace archive (never its videos) into /tmp (never into /kaggle/working, so no data is
# kept in the kernel's output), prints UMAFall's own readme text for the record, and runs Experiments B and C.
# Experiment A and the generalisation checks need the official SisFall release, which is not on Kaggle
# (docs/datasets/LICENCES.md): they run where the owner keeps it.
# Only summary numbers leave the kernel, as the METRICS line. Contains information from WEDA-FALL, which is made
# available under the ODC Attribution License.
import os
import subprocess
import sys

REPO = "https://github.com/Praveenkumar101508/ira-care"
REPO_COMMIT = "__REPO_COMMIT__"
DATA = "/tmp/iracare-data"


def run(cmd, **kw):
    print("$ " + " ".join(cmd), flush=True)
    r = subprocess.run(cmd, text=True, **kw)
    if r.returncode != 0:
        print(f"FAILED rc={r.returncode}", flush=True)
        sys.exit(r.returncode)


run(["git", "clone", "--quiet", "--filter=blob:none", REPO, "/tmp/repo"])
run(["git", "-C", "/tmp/repo", "checkout", "--quiet", REPO_COMMIT])
env = dict(os.environ, IRACARE_DATA_DIR=DATA, PYTHONUNBUFFERED="1")
run([sys.executable, "-I", "/tmp/repo/scripts/fetch_weda_fall.py"], env=env)
run([sys.executable, "-I", "/tmp/repo/scripts/fetch_umafall.py"], env=env)
for p in sorted(__import__("pathlib").Path(DATA, "umafall").rglob("*")):
    if p.is_file() and "readme" in p.name.lower() and p.suffix.lower() in (".txt", ".md"):
        print(f"UMAFALL_README {p.name}:\n" + "\n".join(p.read_text(errors="replace").splitlines()[:80]), flush=True)
run([sys.executable, "-I", "/tmp/repo/scripts/training/fall_experiments.py", "--experiments", "B,C", "--out", "/tmp/fall-out"],
    env=env)
