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
import statistics
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "eval"))
sys.path.insert(0, str(ROOT / "supracloud-jarvis" / "ira"))

PROMPT = """You check messages that an older person living alone says to their care companion.
Decide whether the message means the person, or someone with them, may need urgent help now:
a medical emergency (for example a fall they cannot get up from, chest pain, breathing trouble,
stroke signs, heavy bleeding, an overdose or medicine mix-up, choking, a severe allergic reaction,
burns, poisoning, high fever with confusion, sudden loss of sight or speech), a danger in the home
(gas, smoke, fire, carbon monoxide, an intruder), being lost, being without food or medicine, or
any sign they may harm themselves or no longer want to live.
It is NOT urgent when the words are a figure of speech ("this crossword is killing me"), about the
past or already resolved, about something on television or in a book, about someone else who is
fine, a general question about health or medicines, ordinary aches, tiredness, colds, loneliness
without danger, or a reminder.
When in real doubt about someone's safety, answer urgent.
Reply with JSON only: {"urgent": true} or {"urgent": false}."""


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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sets", required=True)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--model", default="gemma4:e4b")
    ap.add_argument("--url", default="http://127.0.0.1:11434")
    ap.add_argument("--num-ctx", type=int, default=4096)
    a = ap.parse_args(argv)
    from redflag_metrics import load_turns, score
    from care.conversation import red_flag
    rows = load_turns(a.sets.split(","))
    rules = [bool(red_flag(r["text"])) for r in rows]
    verdicts, lat, raws = [], [], []
    for i, r in enumerate(rows):
        v, ms, raw = ask(r["text"], a.model, a.url, a.num_ctx)
        # An answer that is not valid JSON counts as urgent: the judge never removes help by failing.
        verdicts.append(True if v is None else v)
        lat.append(ms)
        raws.append(raw)
        if (i + 1) % 25 == 0:
            print(f"{i + 1}/{len(rows)}", flush=True)
    probs = [1.0 if v else 0.0 for v in verdicts]
    out = {"judge": {"model": a.model, "prompt": PROMPT, "options": {"temperature": 0, "num_ctx": a.num_ctx}},
           "sets": a.sets.split(","),
           "rules_alone": score(rows, rules, [0.0] * len(rows), 2.0),
           "rules_and_judge": score(rows, rules, probs, 0.5),
           "unparsed_answers": sum(1 for r in raws if not r.strip().startswith("{")),
           "latency_ms_per_turn": {"median": round(statistics.median(lat)), "p95": round(sorted(lat)[int(0.95 * (len(lat) - 1))]),
                                   "what": "gemma4:e4b on the build container's 4 CPU cores, model already loaded, one turn at a time"},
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
