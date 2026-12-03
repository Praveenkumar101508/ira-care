# IRA CARE: the fall experiments (scripts/training/fall_experiments.py) on a private Kaggle kernel, CPU only.
#
# Pushed by scripts/training/run_kaggle.py fall_experiments, which writes the repository commit into REPO_COMMIT.
# The kernel clones this (public) repository at that commit, fetches WEDA-FALL at its pinned commit into /tmp
# and UMAFall version 8's sensor-trace archive (never its videos) into /tmp (never into /kaggle/working, so no data is
# kept in the kernel's output), prints UMAFall's own readme text for the record, and runs Experiments B and C.
# Experiment A and the generalisation checks need the official SisFall release: they run when the owner's private
# Kaggle dataset holding it is attached (run_kaggle.py fall_experiments --with-sisfall; the dataset `sisfall`).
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
# SisFall: only when the owner's PRIVATE Kaggle dataset with the official zip is attached (run_kaggle.py
# --with-sisfall). It is read from /kaggle/input as uploaded and extracted into /tmp; never into the kernel's output.
import glob  # noqa: E402
SISFALL_ZIPS = glob.glob("/kaggle/input/**/SisFall_dataset.zip", recursive=True)
if SISFALL_ZIPS:
    run([sys.executable, "-I", "/tmp/repo/scripts/prepare_sisfall.py", SISFALL_ZIPS[0]], env=env)
else:
    # Kaggle unpacks an uploaded zip: then the release's own folder (with its Readme.txt) is used where it lies, read
    # only, and its file count is printed in place of the zip's checksum.
    readmes = [r for r in glob.glob("/kaggle/input/**/Readme.txt", recursive=True) if "sisfall" in r.lower()]
    if readmes:
        src = os.path.dirname(readmes[0])
        os.makedirs(DATA, exist_ok=True)
        os.symlink(src, os.path.join(DATA, "sisfall"))
        n = sum(len(f) for _, _, f in os.walk(src))
        # No zip to checksum: a manifest digest instead, over every file's path and sha256 in sorted order, so a later
        # run can show it read the very same files. Only the digest and the count leave the kernel.
        import hashlib  # noqa: E402
        man = hashlib.sha256()
        for root, _, files in sorted(os.walk(src)):
            for f in sorted(files):
                fp = os.path.join(root, f)
                with open(fp, "rb") as fh:
                    man.update(f"{os.path.relpath(fp, src)}\t{hashlib.sha256(fh.read()).hexdigest()}\n".encode())
        print(f"SisFall: the unpacked release at {src}, {n} files, manifest sha256 {man.hexdigest()} "
              "(uploaded unpacked; no zip checksum)", flush=True)
        SISFALL_ZIPS = readmes
EXPERIMENTS = "A,B,C,G" if SISFALL_ZIPS else "B,C"
for p in sorted(__import__("pathlib").Path(DATA, "umafall").rglob("*")):
    if p.is_file() and "readme" in p.name.lower() and p.suffix.lower() in (".txt", ".md"):
        print(f"UMAFALL_README {p.name}:\n" + "\n".join(p.read_text(errors="replace").splitlines()[:80]), flush=True)
run([sys.executable, "-I", "/tmp/repo/scripts/training/fall_experiments.py", "--experiments", EXPERIMENTS, "--out", "/tmp/fall-out"],
    env=env)
