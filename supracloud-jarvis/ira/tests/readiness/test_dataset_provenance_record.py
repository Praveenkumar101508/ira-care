"""UMAFall version 8's recorded provenance (F1.g): the licence the figshare record states and every
file's checksum, read and downloaded on a runner by scripts/legal/dataset_provenance.py (the
"dataset provenance" workflow). No data is kept or committed: only the record."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
RECORD = ROOT / "docs" / "evidence" / "dataset_provenance" / "umafall_v8_provenance.json"


def record_problems(rec: dict) -> list[str]:
    problems = []
    if rec.get("version") != 8 or rec.get("doi") != "10.6084/m9.figshare.4214283.v8":
        problems.append("not UMAFall version 8")
    if rec.get("licence") != "CC BY 4.0":
        problems.append(f"licence is {rec.get('licence')!r}, not CC BY 4.0")
    files = rec.get("files") or []
    if not files:
        problems.append("no files recorded")
    for f in files:
        if not f.get("md5_matches"):
            problems.append(f"{f.get('name')}: MD5 does not match figshare's")
        if not re.fullmatch(r"[0-9a-f]{64}", str(f.get("sha256", ""))):
            problems.append(f"{f.get('name')}: no SHA-256")
        if not f.get("bytes"):
            problems.append(f"{f.get('name')}: no size")
    if rec.get("data_kept") is not False:
        problems.append("the data may have been kept")
    if not (rec.get("verdict") or {}).get("passed"):
        problems.append("the run's verdict did not pass")
    return problems


def test_umafall_v8_record_states_cc_by_and_every_checksum_matched():
    assert record_problems(json.loads(RECORD.read_text(encoding="utf-8"))) == []


def test_negative_control_a_noncommercial_or_unchecked_record_is_refused():
    rec = json.loads(RECORD.read_text(encoding="utf-8"))
    assert record_problems({**rec, "licence": "CC BY-NC 4.0"}) != []
    assert record_problems({**rec, "files": [{**rec["files"][0], "md5_matches": False}]}) != []
    assert record_problems({**rec, "data_kept": True}) != []
    assert record_problems({**rec, "files": []}) != []
