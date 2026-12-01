# IRA CARE: the fall experiments (scripts/training/fall_experiments.py) on a private Kaggle kernel, CPU only.
#
# Pushed by scripts/training/run_kaggle.py fall_experiments, which writes the repository commit into REPO_COMMIT.
# The kernel clones this (public) repository at that commit, fetches WEDA-FALL at its pinned commit into /tmp
# (never into /kaggle/working, so no data is kept in the kernel's output), and runs Experiment B. Experiment A needs
# the official SisFall release, which is not on Kaggle (docs/datasets/LICENCES.md): it runs where the owner keeps it.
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
run([sys.executable, "-I", "/tmp/repo/scripts/training/fall_experiments.py", "--experiments", "B", "--out", "/tmp/fall-out"],
    env=env)
