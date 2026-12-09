#!/usr/bin/env python3
"""Gives the prebuilt phone app (mobile/android, from `npx expo prebuild`) a release signing config.

Expo's generated android/app/build.gradle signs the release build with the debug keystore. When the
upload key is present (IRA_UPLOAD_KEYSTORE names the decoded keystore file in the release workflow),
this script adds a `release` signing config that reads the keystore path, passwords and alias from
environment variables at build time and points the release build type at it. Nothing secret is ever
written into the file: only the names of the variables.

Without IRA_UPLOAD_KEYSTORE the file is left alone and the bundle stays debug-signed, which Play refuses.

    python3 scripts/release/sign_expo_android.py mobile/android/app/build.gradle
"""
from __future__ import annotations

import os
import pathlib
import re
import sys

RELEASE_CONFIG = """
        release {
            storeFile file(System.getenv("IRA_UPLOAD_KEYSTORE"))
            storePassword System.getenv("IRA_UPLOAD_KEYSTORE_PASSWORD")
            keyAlias System.getenv("IRA_UPLOAD_KEY_ALIAS")
            keyPassword System.getenv("IRA_UPLOAD_KEY_PASSWORD")
        }"""
MARK = 'System.getenv("IRA_UPLOAD_KEYSTORE")'


def patch(text: str) -> str:
    if MARK in text:
        return text
    m = re.search(r"signingConfigs\s*\{", text)
    if not m:
        raise ValueError("no signingConfigs block in build.gradle")
    text = text[: m.end()] + RELEASE_CONFIG + text[m.end():]
    bt = re.search(r"buildTypes\s*\{", text)
    if not bt:
        raise ValueError("no buildTypes block in build.gradle")
    rel = re.compile(r"\brelease\s*\{").search(text, bt.end())
    if not rel:
        raise ValueError("no release build type in build.gradle")
    use = re.compile(r"signingConfig\s+signingConfigs\.debug").search(text, rel.end())
    nxt = re.compile(r"\n\s{8}\}").search(text, rel.end())  # end of the release block
    if not use or (nxt and use.start() > nxt.start()):
        raise ValueError("release build type does not name a signing config to replace")
    return text[: use.start()] + "signingConfig signingConfigs.release" + text[use.end():]


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    if not os.environ.get("IRA_UPLOAD_KEYSTORE"):
        print("no upload key: the phone bundle stays debug-signed (Play will refuse it)")
        return 0
    path = pathlib.Path(argv[0])
    path.write_text(patch(path.read_text(encoding="utf-8")), encoding="utf-8")
    print("release build signs with the upload key")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
