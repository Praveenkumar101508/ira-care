#!/usr/bin/env python3
"""Fetch UMAFall version 8's sensor traces (only) into $IRACARE_DATA_DIR/umafall. Nothing is written into the repository.

UMAFall: E. Casilari, J. A. Santoyo-Ramón, "UMAFall: Fall Detection Dataset (Universidad de Malaga)", figshare, 2018,
doi:10.6084/m9.figshare.4214283.v8; and E. Casilari, J. A. Santoyo-Ramón, J. M. Cano-García, "UMAFall: A Multisensor
Dataset for the Research on Automatic Fall Detection", Procedia Computer Science 110 (2017) 32-39. Licence CC BY 4.0;
commercial use, training, deployment of trained models, evaluation and cloud processing (respecting data-protection
rules) confirmed in writing by Prof. E. Casilari on 1 December 2026 (docs/datasets/LICENCES.md).

    IRACARE_DATA_DIR=/private/data python3 -I scripts/fetch_umafall.py

Only a sensor-trace archive of version 8 is downloaded: UMAFall_Dataset_corrected_version.zip by default (the plain
archive with one participant's 20 daily-activity files reprocessed, per the provenance comparison of 2 December 2026),
or UMAFall_Dataset.zip with IRACARE_UMAFALL_ARCHIVE=plain. Each is unpacked in its own folder,
$IRACARE_DATA_DIR/umafall/<corrected|plain>, so the two are never mixed. The video archives (videos_ADL.zip,
videos_FALL.zip) show the participants and are never downloaded. The archive is checked against the SHA-256 and MD5
recorded for version 8 (docs/evidence/dataset_provenance/umafall_v8_provenance.json) before it is unpacked. Never
commit, upload, publish or redistribute the data, and make no attempt to identify participants.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
API = "https://api.figshare.com/v2/articles/4214283/versions/8"
#: Recorded from figshare's own MD5 on 30 November 2026 (docs/evidence/dataset_provenance/umafall_v8_provenance.json).
ARCHIVES = {
    "corrected": ("UMAFall_Dataset_corrected_version.zip",
                  "927be970946c7ab2cd203ca0ab466dc3f513d7000ae774bad8116904c570bcbc", "40055f4b09a29c35a8c8705b1a92c6b8"),
    "plain": ("UMAFall_Dataset.zip",
              "99b9705f8776165372521969576418cd62b7488ee8c82611b2f27d19a9175929", "5ea9f4cb6277272d2f5f3f94e8ed456f"),
}
KEY = (os.environ.get("IRACARE_UMAFALL_ARCHIVE") or "corrected").strip().lower()
if KEY not in ARCHIVES:
    raise SystemExit(f"IRACARE_UMAFALL_ARCHIVE must be one of {sorted(ARCHIVES)}, not {KEY!r}")
FILE, SHA256, MD5 = ARCHIVES[KEY]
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


PROVENANCE = REPO / "docs/evidence/dataset_provenance/umafall_v8_provenance.json"


def get(url: str, timeout: int = 600, attempts: int = 3) -> bytes:
    """figshare, with two retries: on 3 December 2026 a Kaggle run got one transient answer with empty fields."""
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:   # noqa: S310 - https, figshare's own API
                return r.read()
        except (OSError, ValueError) as e:   # URLError is an OSError
            if attempt == attempts - 1:
                raise
            print(f"figshare: {e}; retrying in {30 * (attempt + 1)} s", file=sys.stderr, flush=True)
            time.sleep(30 * (attempt + 1))
    raise AssertionError("unreachable")


def licence_ok(record: dict) -> None:
    """Stop unless figshare states CC BY 4.0. If figshare's answer carries no licence at all (every field empty, as one
    answer did on 3 December 2026), re-read the record once and then rely on the licence recorded from figshare on
    30 November 2026 (docs/evidence/dataset_provenance/umafall_v8_provenance.json): the archive itself is still checked
    against that record's sha256 and md5, so only the very file whose licence was recorded is accepted."""
    lic = record.get("license") or {}
    if lic.get("name") == "CC BY 4.0":
        return
    if any(lic.get(k) for k in ("name", "value", "url")):
        raise SystemExit(f"figshare states {lic}, not CC BY 4.0: stop and re-check the licence")
    recorded = json.loads(PROVENANCE.read_text())
    if recorded.get("licence") != "CC BY 4.0" or not recorded.get("verdict", {}).get("licence_ok"):
        raise SystemExit(f"figshare's answer has no licence and the recorded provenance is not CC BY 4.0: {recorded.get('licence')}")
    print(f"figshare's answer carries no licence field; relying on the licence recorded on {recorded.get('read_at')} "
          f"({recorded['licence']}) for the file with the recorded checksums", file=sys.stderr, flush=True)


def main() -> int:
    target = data_dir() / "umafall" / KEY
    target.mkdir(parents=True, exist_ok=True)
    zpath = target / FILE
    if not zpath.exists() or hashlib.sha256(zpath.read_bytes()).hexdigest() != SHA256:
        record = json.loads(get(API, 60))
        if not (record.get("license") or {}).get("name"):
            time.sleep(20)
            record = json.loads(get(API, 60))
        licence_ok(record)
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
    (target / "ARCHIVE.json").write_text(json.dumps({"archive": KEY, "file": FILE, "sha256": sha, "md5": md5}) + "\n")
    print(f"UMAFall v8 {FILE} sha256 {sha} verified; {len(names)} entries in {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
