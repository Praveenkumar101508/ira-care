#!/usr/bin/env python3
"""Fetch IRA's voice files (Kokoro-82M, British English) into a directory, checked by SHA-256 (D-141).

    python scripts/voice/fetch_voice.py /var/lib/ira/voice
    IRA_CARE_VOICE_DIR=/var/lib/ira/voice   # then the care API speaks in IRA's voice

Every file is pinned: the Hugging Face revision and the PyPI release are fixed, and each file's
SHA-256 is checked before it is kept. A file that does not match is deleted and the script fails.
Nothing here is committed to the repository (the model is 325 MB; CONTRIBUTING.md keeps weights out).

| File | From | Licence |
|---|---|---|
| model.onnx, tokenizer.json, bf_emma.bin | onnx-community/Kokoro-82M-v1.0-ONNX (ONNX export of hexgrad/Kokoro-82M) | Apache 2.0 |
| gb_gold.json, gb_silver.json | inside the misaki 0.9.4 wheel (hexgrad/misaki), data only; no misaki code is run | Apache 2.0 |
"""
from __future__ import annotations

import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

HF = "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/1939ad2a8e416c0acfeecc08a694d14ef25f2231"
MISAKI_WHEEL = ("https://files.pythonhosted.org/packages/82/ec/0ee4110ddb54278b8f21c40a140370ae8f687036c4edf578316602697c56/"
                "misaki-0.9.4-py3-none-any.whl")
MISAKI_WHEEL_SHA256 = "90e2eeb169786c014c429e5058d2ea6bcd02d651f2a24450ba6c9ffc0f8da15a"

#: name in the voice directory -> (where it comes from, its SHA-256)
FILES = {
    "model.onnx": (f"{HF}/onnx/model.onnx", "8fbea51ea711f2af382e88c833d9e288c6dc82ce5e98421ea61c058ce21a34cb"),
    "tokenizer.json": (f"{HF}/tokenizer.json", "77a02c8e164413299b4b4c403b14f8e0e1c1b727db4d46a09d6327b861060a34"),  # gitleaks:allow (a public file's SHA-256, not a key)
    "bf_emma.bin": (f"{HF}/voices/bf_emma.bin", "669fe0647f9dd04fcab92f1439a40eeb4c8b4ab1f82e4996fe3d918ce4a63b73"),
    "gb_gold.json": ("misaki/data/gb_gold.json", "29e62f4b60261c88f7f3c2c7811ca3825978948090b72d2b27d565b729282f71"),
    "gb_silver.json": ("misaki/data/gb_silver.json", "48131e2d92ccc41655f4543e87e0f938e71463eb5a54be7f0693bb712ebb6bce"),
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=300) as r:  # noqa: S310 - fixed https addresses above
        return r.read()


def keep(dest: Path, name: str, data: bytes, want: str) -> None:
    got = sha256(data)
    if got != want:
        raise SystemExit(f"{name}: SHA-256 {got} is not the pinned {want}; nothing kept.")
    (dest / name).write_bytes(data)
    print(f"{name}: {len(data)} bytes, SHA-256 checked")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    dest = Path(argv[1])
    dest.mkdir(parents=True, exist_ok=True)
    for name, (src, want) in FILES.items():
        f = dest / name
        if f.is_file() and sha256(f.read_bytes()) == want:
            print(f"{name}: already present, SHA-256 checked")
            continue
        if src.startswith("https://"):
            keep(dest, name, get(src), want)
    missing = [n for n, (src, want) in FILES.items() if not src.startswith("https://")
               and not ((dest / n).is_file() and sha256((dest / n).read_bytes()) == want)]
    if missing:
        wheel = get(MISAKI_WHEEL)
        if sha256(wheel) != MISAKI_WHEEL_SHA256:
            raise SystemExit("the misaki wheel's SHA-256 is not the pinned one; nothing kept.")
        with zipfile.ZipFile(io.BytesIO(wheel)) as z:
            for name in missing:
                keep(dest, name, z.read(FILES[name][0]), FILES[name][1])
    print(f"IRA's voice is ready in {dest}. Set IRA_CARE_VOICE_DIR={dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
