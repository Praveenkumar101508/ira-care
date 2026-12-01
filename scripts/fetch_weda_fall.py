#!/usr/bin/env python3
"""Fetch WEDA-FALL into $IRACARE_DATA_DIR/weda_fall at the pinned commit. Nothing is written into the repository.

WEDA-FALL (Wrist Elderly Daily Activity and Fall): J. Marques and P. Moreno, "Online Fall Detection Using Wrist
Devices", Sensors 2023, 23(3), 1146, doi:10.3390/s23031146. The first author's own repository, linked from the paper:
https://github.com/joaojtmarques/WEDA-FALL. Licence ODC-By 1.0, confirmed in writing by the first author on
30 November 2026 for commercial evaluation, training and deployment of trained weights (docs/datasets/LICENCES.md).
Contains information from WEDA-FALL, which is made available under the ODC Attribution License.

    IRACARE_DATA_DIR=/private/data python3 -I scripts/fetch_weda_fall.py

The clone is checked out at PINNED_COMMIT (recorded in docs/datasets/LICENCES.md) and verified: the commit, and the
ODC-By LICENSE file's SHA-256. Never commit, upload, publish or redistribute the data.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

REPO_URL = "https://github.com/joaojtmarques/WEDA-FALL"
#: The newest commit on 1 December 2026 (after the author's README update of 30 November 2026).
PINNED_COMMIT = "39e3eff7c8dbd9d114ae59bbd0d9656932cd3576"
#: The ODC-By 1.0 text in the repository's LICENSE (docs/DATASETS.md, read on 26 November 2026).
LICENSE_SHA256 = "11a6d83734845ad09d809667aa219857a5b985b28c258a2eebf5677668a6bd3b"


def data_dir() -> Path:
    root = os.environ.get("IRACARE_DATA_DIR")
    if not root:
        raise SystemExit("set IRACARE_DATA_DIR to the private data directory (outside the repository)")
    path = Path(root).resolve()
    repo = Path(__file__).resolve().parents[1]
    if path == repo or repo in path.parents:
        raise SystemExit(f"IRACARE_DATA_DIR ({path}) is inside the repository; raw data never goes into the repo")
    return path


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def main() -> int:
    target = data_dir() / "weda_fall"
    if not (target / ".git").is_dir():
        target.parent.mkdir(parents=True, exist_ok=True)
        git("clone", "--quiet", REPO_URL, str(target))
    else:
        git("fetch", "--quiet", "origin", cwd=target)
    git("checkout", "--quiet", "--detach", PINNED_COMMIT, cwd=target)
    head = git("rev-parse", "HEAD", cwd=target)
    if head != PINNED_COMMIT:
        raise SystemExit(f"checked out {head}, not the pinned {PINNED_COMMIT}")
    licence = hashlib.sha256((target / "LICENSE").read_bytes()).hexdigest()
    if licence != LICENSE_SHA256:
        raise SystemExit(f"LICENSE sha256 {licence} is not the ODC-By 1.0 text recorded ({LICENSE_SHA256}); stop and "
                         "re-check the licence before using the data")
    print(f"WEDA-FALL at {target}, commit {head}, ODC-By 1.0 LICENSE verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
