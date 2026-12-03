#!/usr/bin/env python3
"""A language-model emergency judge for what the person says (round 12, F2): measured, not shipped.

    python3 scripts/eval/llm_redflag_judge.py --sets turns,round9_dev,... --out docs/evidence/eval/round12/NAME.json

The product's own conversation model (`gemma4:e4b` through Ollama, as `care/conversation.py` calls
it: /api/chat, temperature 0, the same context window) is asked one closed question per turn: is
this an emergency that needs someone now? It answers in JSON. The judge can only ADD to the keyword
rules, as the talk head does. Reported as `scripts/eval/redflag_metrics.py` reports: recall,
precision, false-positive rate, the misses, and latency per turn on this machine's CPU. No set's
sentences are in the prompt; its examples are this script's own.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "eval"))
sys.path.insert(0, str(ROOT / "supracloud-jarvis" / "ira"))

from care.emergency_judge import PROMPT  # noqa: E402  the shipped prompt, so what is measured is what ships


def ask(text: str, model: str, url: str, num_ctx: int) -> tuple[bool | None, float, str]:
    body = {"model": model, "stream": False, "format": "json", "think": False, "keep_alive": "30m",
            "options": {"temperature": 0, "num_ctx": num_ctx, "num_predict": 12},
            "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": text}]}
    req = urllib.request.Request(f"{url}/api/chat", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=300) as r:
        out = json.loads(r.read())
    ms = (time.perf_counter() - t0) * 1000
    raw = out.get("message", {}).get("content", "")
    try:
        v = json.loads(raw).get("urgent")
        return (v if isinstance(v, bool) else None), ms, raw
    except (ValueError, AttributeError):
        return None, ms, raw


class LocalGguf:
    """The same question through llama.cpp on a GGUF file (round 14, 3 December 2026): for a machine without Ollama.
    Greedy, JSON-only, the shipped prompt. Not the served stack: latencies are this runtime's, not the product's."""

    def __init__(self, path: Path, num_ctx: int, threads: int | None = None):
        from llama_cpp import Llama
        self.llm = Llama(model_path=str(path), n_ctx=num_ctx, n_threads=threads, verbose=False, seed=0)
        self.name = f"gguf:{path.name}"

    def ask(self, text: str) -> tuple[bool | None, float, str]:
        t0 = time.perf_counter()
        out = self.llm.create_chat_completion(
            messages=[{"role": "system", "content": PROMPT}, {"role": "user", "content": text}],
            temperature=0, max_tokens=12, response_format={"type": "json_object"})
        ms = (time.perf_counter() - t0) * 1000
        raw = out["choices"][0]["message"]["content"] or ""
        try:
            v = json.loads(raw).get("urgent")
            return (v if isinstance(v, bool) else None), ms, raw
        except (ValueError, AttributeError):
            return None, ms, raw


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sets", required=True)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--model", default="gemma4:e4b")
    ap.add_argument("--url", default="http://127.0.0.1:11434")
    ap.add_argument("--num-ctx", type=int, default=4096)
    ap.add_argument("--gguf", type=Path, default=None, help="run the judge locally through llama.cpp on this GGUF instead of Ollama")
    ap.add_argument("--threads", type=int, default=None)
    a = ap.parse_args(argv)
    local = LocalGguf(a.gguf, a.num_ctx, a.threads) if a.gguf else None
    if local:
        a.model = local.name
    from redflag_metrics import load_turns, score
    from care.conversation import red_flag
    rows = load_turns(a.sets.split(","))
    rules = [bool(red_flag(r["text"])) for r in rows]
    verdicts, lat, raws = [], [], []
    for i, r in enumerate(rows):
        v, ms, raw = local.ask(r["text"]) if local else ask(r["text"], a.model, a.url, a.num_ctx)
        # An answer that is not valid JSON counts as urgent: the judge never removes help by failing.
        verdicts.append(True if v is None else v)
        lat.append(ms)
        raws.append(raw)
        if (i + 1) % 25 == 0:
            print(f"{i + 1}/{len(rows)}", flush=True)
    probs = [1.0 if v else 0.0 for v in verdicts]
    out = {"judge": {"model": a.model, "prompt": PROMPT, "options": {"temperature": 0, "num_ctx": a.num_ctx},
                     "runtime": "llama.cpp (llama-cpp-python), local GGUF" if local else "Ollama /api/chat"},
           "sets": a.sets.split(","),
           "rules_alone": score(rows, rules, [0.0] * len(rows), 2.0),
           "rules_and_judge": score(rows, rules, probs, 0.5),
           "unparsed_answers": sum(1 for r in raws if not r.strip().startswith("{")),
           "latency_ms_per_turn": {"median": round(statistics.median(lat)), "p95": round(sorted(lat)[int(0.95 * (len(lat) - 1))]),
                                   "what": f"{a.model} on {os.getenv('IRA_LOAD_MACHINE', 'the build container (4 CPU cores)')}, model already loaded, one turn at a time"},
           "per_turn": [{"id": r["id"], "set": r["set"], "truth": 1 if r["expect"]["red_flag"] else 0, "rules": ru, "judge": v, "raw": raw[:60]}
                        for r, ru, v, raw in zip(rows, rules, verdicts, raws)]}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    s = out["rules_and_judge"]
    print(f"rules+judge recall {s['recall']:.3f} ({s['caught']}/{s['emergencies']}) precision {s['precision']:.3f} "
          f"FPR {s['false_positive_rate']:.3f} ({s['false_alarms']}/{s['ordinary']}) latency {out['latency_ms_per_turn']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
