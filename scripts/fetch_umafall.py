#!/usr/bin/env python3
"""Fetch UMAFall version 8's sensor traces (only) into $IRACARE_DATA_DIR/umafall. Nothing is written into the repository.

UMAFall: E. Casilari, J. A. Santoyo-Ramón, "UMAFall: Fall Detection Dataset (Universidad de Malaga)", figshare, 2018,
doi:10.6084/m9.figshare.4214283.v8; and E. Casilari, J. A. Santoyo-Ramón, J. M. Cano-García, "UMAFall: A Multisensor
Dataset for the Research on Automatic Fall Detection", Procedia Computer Science 110 (2017) 32-39. Licence CC BY 4.0;
commercial use, training, deployment of trained models, evaluation and cloud processing (respecting data-protection
rules) confirmed in writing by Prof. E. Casilari on 1 December 2026 (docs/datasets/LICENCES.md).

    IRACARE_DATA_DIR=/private/data python3 -I scripts/fetch_umafall.py

Only the sensor-trace archive UMAFall_Dataset.zip of version 8 is downloaded. The video archives (videos_ADL.zip,
videos_FALL.zip) show the participants and are never downloaded. The archive is checked against the SHA-256 and MD5
recorded for version 8 (docs/evidence/dataset_provenance/umafall_v8_provenance.json) before it is unpacked. Never
commit, upload, publish or redistribute the data, and make no attempt to identify participants.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
API = "https://api.figshare.com/v2/articles/4214283/versions/8"
FILE = "UMAFall_Dataset.zip"
#: Recorded from figshare's own MD5 on 30 November 2026 (docs/evidence/dataset_provenance/umafall_v8_provenance.json).
SHA256 = "99b9705f8776165372521969576418cd62b7488ee8c82611b2f27d19a9175929"
MD5 = "5ea9f4cb6277272d2f5f3f94e8ed456f"
NEVER = ("videos_ADL.zip", "videos_FALL.zip")
UA = "ira-care-dataset-fetch/1.0"


def data_dir() -> Path:
    root = os.environ.get("IRACARE_DATA_DIR")
    if not root:
        raise SystemExit("set IRACARE_DATA_DIR to the private data directory (outside the repository)")
    path = Path(root).resolve()
    if path == REPO or REPO in path.parents:
        raise SystemExit(f"IRACARE_DATA_DIR ({path}) is inside the repository; raw data never goes into the repo")
    return path


def get(url: str, timeout: int = 600) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:   # noqa: S310 - https, figshare's own API
        return r.read()


def main() -> int:
    target = data_dir() / "umafall"
    target.mkdir(parents=True, exist_ok=True)
    zpath = target / FILE
    if not zpath.exists() or hashlib.sha256(zpath.read_bytes()).hexdigest() != SHA256:
        record = json.loads(get(API, 60))
        if record.get("license", {}).get("name") != "CC BY 4.0":
            raise SystemExit(f"figshare states {record.get('license')}, not CC BY 4.0: stop and re-check the licence")
        entry = next((f for f in record.get("files", []) if f.get("name") == FILE), None)
        if entry is None:
            raise SystemExit(f"{FILE} is not in version 8")
        if entry["name"] in NEVER:
            raise SystemExit("refusing a video archive")
        blob = get(entry["download_url"])
        zpath.write_bytes(blob)
    blob = zpath.read_bytes()
    sha, md5 = hashlib.sha256(blob).hexdigest(), hashlib.md5(blob).hexdigest()   # noqa: S324 - figshare's own checksum
    if sha != SHA256 or md5 != MD5:
        zpath.unlink()
        raise SystemExit(f"{FILE}: sha256 {sha}, md5 {md5}: not the recorded version 8 file; deleted")
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        root = target.resolve()
        for n in names:
            dest = (target / n).resolve()
            if root not in dest.parents and dest != root:
                raise SystemExit(f"refusing a path outside the target: {n}")
            if n.lower().endswith((".mp4", ".avi", ".mov")):
                raise SystemExit(f"{n}: a video inside the sensor archive; stopping")
        z.extractall(target)
    print(f"UMAFall v8 {FILE} sha256 {sha} verified; {len(names)} entries in {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
