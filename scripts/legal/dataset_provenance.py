#!/usr/bin/env python3
"""Record a figshare dataset version's licence and file checksums, without keeping the data.

    python3 scripts/legal/dataset_provenance.py --article 4214283 --version 8 \\
        --expect-licence "CC BY 4.0" --out provenance.json

Reads the version's record from figshare's API (title, DOI, licence, files with figshare's own MD5),
downloads each file to a temporary folder outside the repository, checks it against figshare's MD5,
computes SHA-256, deletes it, and writes only the record. Exit status 1 if the licence differs from
`--expect-licence` or any checksum differs. With `--compare A,B` (two file names in the record) the two zips
are also compared member by member, and only names and counts are written (which members differ, and in
how many header lines and data rows): never a value. Used for UMAFall version 8 (register F1.g), which
figshare's website refuses to automated clients on the build machine; the workflow
`.github/workflows/dataset-provenance.yml` runs it on a GitHub runner.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

API = "https://api.figshare.com/v2"
UA = "ira-care-dataset-provenance/1.0"


def get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - figshare's public API
        return json.loads(r.read())


def summarise(record: dict) -> dict:
    """The parts of a figshare version record that provenance needs (pure, tested)."""
    lic = record.get("license") or {}
    return {"title": record.get("title"), "doi": record.get("doi"), "version": record.get("version"),
            "published": record.get("published_date"), "licence": lic.get("name"), "licence_url": lic.get("url"),
            "files": [{"name": f.get("name"), "size": f.get("size"), "md5": f.get("computed_md5") or f.get("supplied_md5"),
                       "download_url": f.get("download_url")} for f in record.get("files") or []]}


def verdict(summary: dict, expect_licence: str, checked: list[dict]) -> dict:
    """Pass only if the licence is the expected one and every file matched figshare's MD5 (pure, tested)."""
    licence_ok = (summary.get("licence") or "").strip().lower() == expect_licence.strip().lower()
    files_ok = bool(checked) and all(c.get("md5_matches") for c in checked)
    return {"licence_ok": licence_ok, "files_ok": files_ok, "passed": licence_ok and files_ok}


def download_and_hash(url: str, folder: Path, keep_as: str | None = None) -> tuple[str, str, int]:
    path = folder / (keep_as or "f")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    md5, sha, n = hashlib.md5(), hashlib.sha256(), 0  # noqa: S324 - matching figshare's own checksum
    with urllib.request.urlopen(req, timeout=600) as r, open(path, "wb") as out:  # noqa: S310
        while chunk := r.read(1 << 20):
            md5.update(chunk); sha.update(chunk); n += len(chunk); out.write(chunk)
    if not keep_as:
        path.unlink()
    return md5.hexdigest(), sha.hexdigest(), n


def _lines(z: zipfile.ZipFile, name: str) -> list[str]:
    return z.read(name).decode("utf-8", "replace").splitlines()


def compare_zips(a: Path, b: Path) -> dict:
    """Two zips compared member by member (pure, tested). Only names and counts are returned: members only in
    one, members identical, and for each member that differs, how many header lines (starting with "%", as
    UMAFall's files have) and data rows differ, and the row counts. No line's content is returned."""
    with zipfile.ZipFile(a) as za, zipfile.ZipFile(b) as zb:
        # Matched by file name, not path: UMAFall's plain archive keeps its files under a folder, the corrected one
        # at the top (provenance run 46782641087 matched nothing by path).
        fa = {i.filename.rsplit("/", 1)[-1]: i.filename for i in za.infolist() if not i.is_dir()}
        fb = {i.filename.rsplit("/", 1)[-1]: i.filename for i in zb.infolist() if not i.is_dir()}
        na, nb = set(fa), set(fb)
        same, differ = 0, []
        for name in sorted(na & nb):
            if za.read(fa[name]) == zb.read(fb[name]):
                same += 1
                continue
            la, lb = _lines(za, fa[name]), _lines(zb, fb[name])
            ha, hb = [x for x in la if x.startswith("%")], [x for x in lb if x.startswith("%")]
            da, db = [x for x in la if x and not x.startswith("%")], [x for x in lb if x and not x.startswith("%")]
            differ.append({"member": name, "header_lines_differing": sum(x != y for x, y in zip(ha, hb)) + abs(len(ha) - len(hb)),
                           "data_rows": [len(da), len(db)],
                           "data_rows_differing": sum(x != y for x, y in zip(da, db)) + abs(len(da) - len(db))})
    return {"members": [len(na), len(nb)], "only_in_first": sorted(na - nb), "only_in_second": sorted(nb - na),
            "identical": same, "differing": len(differ), "differences": differ[:400],
            "summary": {"differing_in_header_only": sum(1 for d in differ if d["data_rows_differing"] == 0),
                        "differing_in_data": sum(1 for d in differ if d["data_rows_differing"] > 0)}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--article", required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--expect-licence", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--compare", default="", help="two file names in the record, comma-separated, to compare")
    ap.add_argument("--skip", default="video", help="files whose name contains this (case-insensitive) are listed with "
                    "figshare's own checksum but never downloaded; UMAFall's video archives show the participants "
                    "(the owner's rule, 1 December 2026: never download them). Empty to download everything")
    a = ap.parse_args(argv)
    pair = [x.strip() for x in a.compare.split(",") if x.strip()]
    summary = summarise(get_json(f"{API}/articles/{a.article}/versions/{a.version}"))
    checked, comparison = [], None
    with tempfile.TemporaryDirectory() as tmp:
        for i, f in enumerate(summary["files"]):
            if a.skip and a.skip.lower() in (f["name"] or "").lower():
                checked.append({"name": f["name"], "bytes": f.get("size"), "md5_figshare": f["md5"], "downloaded": False,
                                "md5_matches": True, "_kept": None})
                continue
            keep = f"keep{i}.zip" if f["name"] in pair else None
            md5, sha, n = download_and_hash(f["download_url"], Path(tmp), keep)
            checked.append({"name": f["name"], "bytes": n, "sha256": sha, "md5": md5, "downloaded": True,
                            "md5_matches": bool(f["md5"]) and md5 == f["md5"], "_kept": keep})
        if len(pair) == 2:
            kept = {c["name"]: Path(tmp) / c["_kept"] for c in checked if c["_kept"]}
            if set(pair) <= set(kept):
                comparison = {"first": pair[0], "second": pair[1], **compare_zips(kept[pair[0]], kept[pair[1]])}
            else:
                comparison = {"error": f"not both in the record: {pair}"}
    for c in checked:
        c.pop("_kept", None)
    out = {"source": f"{API}/articles/{a.article}/versions/{a.version}", "read_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           **{k: v for k, v in summary.items() if k != "files"}, "files": checked,
           "verdict": verdict(summary, a.expect_licence, checked), "comparison": comparison, "data_kept": False}
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0 if out["verdict"]["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
