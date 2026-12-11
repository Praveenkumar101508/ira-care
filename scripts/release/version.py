#!/usr/bin/env python3
"""One version for each release of the watch app and the phone app (Task G, docs/launch/RELEASE_NOTES.md).

The version is the line in the repository's VERSION file, MAJOR.MINOR.PATCH. Play needs a whole-number
version code that only ever goes up; it is derived from the version, the same for both apps:
MAJOR * 10000 + MINOR * 100 + PATCH (0.2.0 -> 200). A release that needs a second upload of the same
version raises PATCH; Play refuses a code it has seen before.

    python3 scripts/release/version.py                 # prints: 0.2.0 200
    python3 scripts/release/version.py --apply-expo mobile/app.json [--server https://care.example.org]
    python3 scripts/release/version.py --check         # VERSION is valid and RELEASE_NOTES.md has it
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
VERSION_FILE = ROOT / "VERSION"
NOTES = ROOT / "docs" / "launch" / "RELEASE_NOTES.md"
PATTERN = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{1,2})$")


def read(path: pathlib.Path = VERSION_FILE) -> str:
    v = path.read_text(encoding="utf-8").strip()
    if not PATTERN.match(v):
        raise ValueError(f"VERSION must be MAJOR.MINOR.PATCH with each part 0-99, not {v!r}")
    return v


def code(version: str) -> int:
    m = PATTERN.match(version)
    if not m:
        raise ValueError(f"not a version: {version!r}")
    major, minor, patch = (int(x) for x in m.groups())
    return major * 10000 + minor * 100 + patch


def apply_expo(app_json: pathlib.Path, version: str, server: str | None, pilot: bool = False) -> dict:
    """Sets expo.version and expo.android.versionCode, and, for a release, the care server address.
    A pilot build (--pilot) carries expo.extra.pilotBuild = true, which the app shows as "Trial, not for
    sale" in Settings (D-144); any other build has it false."""
    data = json.loads(app_json.read_text(encoding="utf-8"))
    expo = data["expo"]
    expo["version"] = version
    expo.setdefault("android", {})["versionCode"] = code(version)
    expo.setdefault("extra", {})["pilotBuild"] = bool(pilot)
    if server is not None:
        if not server.startswith("https://"):
            raise ValueError("a release talks to its care server over https only")
        expo.setdefault("extra", {})["careApiBaseUrl"] = server.rstrip("/")
    app_json.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def check() -> list[str]:
    problems = []
    try:
        v = read()
    except ValueError as exc:
        return [str(exc)]
    if not NOTES.exists() or f"## {v}" not in NOTES.read_text(encoding="utf-8"):
        problems.append(f"docs/launch/RELEASE_NOTES.md has no '## {v}' section")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply-expo", type=pathlib.Path)
    ap.add_argument("--server")
    ap.add_argument("--pilot", action="store_true", help="a pilot build: the app says 'Trial, not for sale'")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if a.check:
        problems = check()
        for p in problems:
            print(f"problem: {p}", file=sys.stderr)
        return 1 if problems else 0
    v = read()
    if a.apply_expo:
        apply_expo(a.apply_expo, v, a.server, pilot=a.pilot)
    print(v, code(v))
    return 0


if __name__ == "__main__":
    sys.exit(main())
