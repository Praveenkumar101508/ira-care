#!/usr/bin/env python3
"""Google Play's 64-bit rule, checked on a built Android App Bundle (.aab) or APK.

Every native library shipped for a 32-bit ABI must also be shipped for its 64-bit partner
(armeabi-v7a -> arm64-v8a, x86 -> x86_64), and a bundle with any native code must carry arm64-v8a.
A bundle with no native code passes: Play's rule is about native code only.

    python3 scripts/release/check_64bit.py path/to/app.aab [more.aab ...]
"""
from __future__ import annotations

import re
import sys
import zipfile

PARTNER = {"armeabi-v7a": "arm64-v8a", "armeabi": "arm64-v8a", "x86": "x86_64"}
LIB = re.compile(r"(?:^|/)lib/([^/]+)/([^/]+\.so)$")


def libraries(names: list[str]) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for n in names:
        m = LIB.search(n)
        if m:
            found.setdefault(m.group(1), set()).add(m.group(2))
    return found


def problems(names: list[str]) -> list[str]:
    libs = libraries(names)
    out = []
    if libs and "arm64-v8a" not in libs:
        out.append("native code but no arm64-v8a libraries")
    for abi, partner in PARTNER.items():
        missing = sorted(libs.get(abi, set()) - libs.get(partner, set()))
        out += [f"{abi}/{lib} has no {partner} build" for lib in missing]
    return out


def main(paths: list[str]) -> int:
    bad = 0
    for p in paths:
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
        found = problems(names)
        abis = ", ".join(sorted(libraries(names))) or "none (no native code)"
        print(f"{p}: ABIs {abis}: {'64-bit rule met' if not found else 'FAILS the 64-bit rule'}")
        for f in found:
            print(f"  {f}")
        bad += bool(found)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) if sys.argv[1:] else 2)
