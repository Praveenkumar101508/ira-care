#!/usr/bin/env python3
"""Prepare the OFFICIAL SisFall release for training: hash it, record the hash, extract it outside the repository.

SisFall: A. Sucerquia, J. D. López, J. F. Vargas-Bonilla, "SisFall: A Fall and Movement Dataset", Sensors 2017,
17(1), 198, doi:10.3390/s17010198. Licence CC BY 2.5; commercial training and deployment of trained weights, and
cloud processing with team-only access, confirmed in writing by Prof. J. D. López on 26 November 2026
(docs/datasets/LICENCES.md). Only the authors may redistribute the data.

This script never downloads anything. Give it the zip the authors sent (kept unchanged, in private storage):

    IRACARE_DATA_DIR=/private/data python3 -I scripts/prepare_sisfall.py /private/SisFall_dataset.zip [--record]

It prints the zip's SHA-256, refuses to run when the zip's hash differs from one already recorded in
docs/datasets/LICENCES.md, extracts into $IRACARE_DATA_DIR/sisfall, and checks that the official Readme is there.
--record writes the hash into LICENCES.md the first time (that file is the only thing written in the repository).
Never commit, upload, publish or redistribute the zip or its contents. The unofficial re-upload on Zenodo
is never used.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LICENCES = REPO / "docs" / "datasets" / "LICENCES.md"
MARK = re.compile(r"(<!-- sisfall-zip-sha256 -->)(`[0-9a-f]{64}`|not yet recorded)")


def data_dir() -> Path:
    root = os.environ.get("IRACARE_DATA_DIR")
    if not root:
        raise SystemExit("set IRACARE_DATA_DIR to the private data directory (outside the repository)")
    path = Path(root).resolve()
    if path == REPO or REPO in path.parents:
        raise SystemExit(f"IRACARE_DATA_DIR ({path}) is inside the repository; raw data never goes into the repo")
    return path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def recorded_hash() -> str | None:
    m = MARK.search(LICENCES.read_text(encoding="utf-8"))
    return m.group(2).strip("`") if m and m.group(2).startswith("`") else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("zip", type=Path, help="the official SisFall_dataset.zip from the authors")
    ap.add_argument("--record", action="store_true", help="write the zip's SHA-256 into docs/datasets/LICENCES.md")
    args = ap.parse_args()
    zp = args.zip.resolve()
    if REPO in zp.parents:
        raise SystemExit("the zip is inside the repository; keep it in private storage, never in the repo")
    digest = sha256(zp)
    print(f"SisFall zip sha256 {digest}")
    known = recorded_hash()
    if known and known != digest:
        raise SystemExit(f"this zip is not the one recorded in LICENCES.md ({known}); stop and check its origin")
    with zipfile.ZipFile(zp) as z:
        names = z.namelist()
        if not any(n.lower().endswith("readme.txt") for n in names):
            raise SystemExit("no Readme.txt in the zip: not the official SisFall release")
        target = data_dir() / "sisfall"
        target.mkdir(parents=True, exist_ok=True)
        for n in names:
            dest = (target / n).resolve()
            if target.resolve() not in dest.parents and dest != target.resolve():
                raise SystemExit(f"refusing a path outside the target: {n}")
        z.extractall(target)
    print(f"extracted {len(names)} entries into {target}")
    if args.record and not known:
        text = LICENCES.read_text(encoding="utf-8")
        LICENCES.write_text(MARK.sub(lambda m: f"{m.group(1)}`{digest}`", text, count=1), encoding="utf-8")
        print(f"recorded in {LICENCES.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
