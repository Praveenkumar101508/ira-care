#!/usr/bin/env python3
"""Build the older-adult speech manifest (F8.c) from Common Voice 17.0 English, validated clips.

    python3 scripts/eval/common_voice_manifest.py --out-dir /scratch/cv --manifest /scratch/cv/manifest.jsonl

The selection is the one fixed in docs/ai/speech/OLDER_ADULT_EVAL_PLAN.md before any result was seen:
validated English clips only; every speaker whose age label is `sixties` or older, at most
PER_SPEAKER clips each; an under-60 comparison set drawn the same way, with as many speakers as the
older set where the data allows. Which clips and speakers are taken is decided by a seeded hash of
the clip path and the speaker id, so the same revision and seed always give the same manifest.

Source: Common Voice is released under CC0 1.0. Mozilla distributes it through the Mozilla Data
Collective, whose download needs an account and acceptance of its terms; that is the owner's
decision and is not taken here. This script reads an ungated mirror of the same release on Hugging
Face (`fixie-ai/common_voice_17_0`), pinned to a revision. Mozilla's condition on use, that nobody
attempts to identify the speakers, is kept: nothing here or in the results reads or keeps anything
but the anonymous speaker id, the age label, the sentence and the audio.

Each shard is downloaded to a temporary file, the selected clips are written out as MP3 (as
published), and the shard is deleted. Audio stays in `--out-dir`, outside the repository; only the
results file, which holds sentences and transcripts, goes into it. Needs `pyarrow`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import urllib.request
from collections import defaultdict
from pathlib import Path

MIRROR = "fixie-ai/common_voice_17_0"
REVISION = "34f78a43893414e7b6e271ba94c1d5e05f18b239"
SPLIT = "validated"
OLDER = ("sixties", "seventies", "eighties", "nineties")
YOUNGER = ("teens", "twenties", "thirties", "fourties", "forties", "fifties")
PER_SPEAKER = 10
SEED = "f8c-2026-11-30"
#: The share of under-60 speakers kept as candidates while streaming (1 in this many), to bound disk use.
YOUNGER_CANDIDATE_RATE = 40


def h(*parts: str) -> int:
    return int.from_bytes(hashlib.sha256("\x1f".join((SEED, *parts)).encode()).digest()[:8], "big")


def shard_urls(n: int) -> list[str]:
    return [f"https://huggingface.co/datasets/{MIRROR}/resolve/{REVISION}/en/{SPLIT}-{i:05d}-of-{n:05d}.parquet"
            for i in range(n)]


def fetch(url: str, out) -> None:
    """Download with the environment's Hugging Face token when there is one (anonymous downloads are
    rate-limited), retrying a 429 or 5xx a few times with a growing wait."""
    import time
    import urllib.error
    headers = {"Authorization": f"Bearer {os.environ['HF_TOKEN']}"} if os.environ.get("HF_TOKEN") else {}
    for attempt in range(6):
        try:
            out.seek(0); out.truncate()
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=600) as r:
                while chunk := r.read(1 << 22):
                    out.write(chunk)
            return
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 5:
                raise
            time.sleep(min(300, 15 * 2 ** attempt))


def main(argv: list[str] | None = None) -> int:
    import pyarrow.parquet as pq

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--manifest", required=True, type=Path)
    ap.add_argument("--shards", type=int, default=138, help="number of shards in the split")
    ap.add_argument("--limit-shards", type=int, default=None, help="read only the first N (a trial run)")
    a = ap.parse_args(argv)
    clips = a.out_dir / "clips"
    clips.mkdir(parents=True, exist_ok=True)

    older: dict[str, list[dict]] = defaultdict(list)
    younger: dict[str, list[dict]] = defaultdict(list)
    seen = {"rows": 0, "older_rows": 0, "younger_rows": 0, "unknown_age_rows": 0}
    urls = shard_urls(a.shards)[: a.limit_shards]
    for k, url in enumerate(urls):
        with tempfile.NamedTemporaryFile(suffix=".parquet", dir=a.out_dir) as tmp:
            fetch(url, tmp)
            tmp.flush()
            t = pq.read_table(tmp.name, columns=["client_id", "path", "sentence", "age", "audio"])
            for row in t.to_pylist():
                seen["rows"] += 1
                age, spk = (row["age"] or "").strip(), row["client_id"]
                if age in OLDER:
                    seen["older_rows"] += 1
                    bucket = older
                elif age in YOUNGER:
                    seen["younger_rows"] += 1
                    if h("candidate", spk) % YOUNGER_CANDIDATE_RATE:
                        continue
                    bucket = younger
                else:
                    seen["unknown_age_rows"] += 1
                    continue
                rank = h("clip", row["path"])
                kept = bucket[spk]
                if len(kept) >= PER_SPEAKER and rank >= max(c["rank"] for c in kept):
                    continue
                audio = (row.get("audio") or {}).get("bytes")
                if not audio:
                    continue
                name = Path(row["path"]).name
                (clips / name).write_bytes(audio)
                kept.append({"rank": rank, "id": name, "audio": str(clips / name), "reference": row["sentence"],
                             "speaker": spk, "age": age})
                if len(kept) > PER_SPEAKER:
                    drop = max(kept, key=lambda c: c["rank"])
                    kept.remove(drop)
                    Path(drop["audio"]).unlink(missing_ok=True)
        print(json.dumps({"shard": k + 1, "of": len(urls), "older_speakers": len(older),
                          "younger_candidates": len(younger), **seen}), flush=True)

    # As many under-60 speakers as older ones, chosen by the seeded hash of the speaker id.
    chosen = sorted(younger, key=lambda s: h("speaker", s))[: len(older)]
    for s in set(younger) - set(chosen):
        for c in younger[s]:
            Path(c["audio"]).unlink(missing_ok=True)
    rows = []
    for group, table, speakers in (("common-voice-en 60+", older, sorted(older)), ("common-voice-en under 60", younger, chosen)):
        for s in speakers:
            for c in sorted(table[s], key=lambda c: c["rank"]):
                rows.append({k: c[k] for k in ("id", "audio", "reference", "speaker", "age")} | {"group": group})
    a.manifest.parent.mkdir(parents=True, exist_ok=True)
    with a.manifest.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = {"mirror": MIRROR, "revision": REVISION, "split": SPLIT, "seed": SEED, "per_speaker": PER_SPEAKER,
               "shards_read": len(urls), **seen, "older_speakers": len(older), "younger_speakers": len(chosen),
               "clips": len(rows)}
    (a.manifest.with_suffix(".selection.json")).write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
