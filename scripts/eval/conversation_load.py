#!/usr/bin/env python3
"""IRA's conversation under several people talking at once, at production settings (round 12, phase 3).

    python3 scripts/eval/conversation_load.py --users 1,2,4,8 --turns-per-user 4 --out docs/evidence/eval/round12/conversation_load.json

Each fictional person sends talk turns through `care.conversation.talk`, the code the talk route
runs, with the real model (`gemma4:e4b` through Ollama) and the PRODUCTION time budgets: no
`IRA_CARE_MODEL_FIRST_TOKEN_S` or `IRA_CARE_MODEL_FIRST_SENTENCE_S` override is allowed (the script
refuses to run with one set). At each concurrency level every person starts at once. Per turn:
where the reply came from (model, rules or the template fallback), the first sentence's and the
whole reply's latency, and, for an emergency turn, whether it was recognised. The machine's CPU use
and the Ollama server's memory are sampled while each level runs. The turns are talk turns from the
evaluation sets (`supracloud-jarvis/ira/tests/care/eval/`), emergencies and ordinary talk alternating.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IRA = ROOT / "supracloud-jarvis" / "ira"
sys.path.insert(0, str(IRA))
sys.path.insert(0, str(IRA / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "eval"))


def cpu_busy() -> tuple[int, int]:
    v = [int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:]]
    idle = v[3] + v[4]
    return sum(v) - idle, sum(v)


def rss_mb(pattern: str = "ollama") -> float:
    total = 0
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            if pattern in (p / "cmdline").read_bytes().decode(errors="ignore"):
                for line in (p / "status").read_text().splitlines():
                    if line.startswith("VmRSS:"):
                        total += int(line.split()[1])
        except OSError:
            continue
    return round(total / 1024, 1)


class Sampler:
    def __init__(self) -> None:
        self.cpu: list[float] = []
        self.mem: list[float] = []
        self._stop = threading.Event()

    def __enter__(self):
        def run():
            b0, t0 = cpu_busy()
            while not self._stop.wait(1.0):
                b1, t1 = cpu_busy()
                self.cpu.append(100.0 * (b1 - b0) / max(1, t1 - t0))
                b0, t0 = b1, t1
                self.mem.append(rss_mb())
        self._t = threading.Thread(target=run, daemon=True)
        self._t.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._t.join()


def pct(values: list[float]) -> dict:
    v = sorted(x for x in values if x is not None)
    if not v:
        return {"n": 0}
    return {"n": len(v), "p50": round(statistics.median(v), 2), "p95": round(v[int(0.95 * (len(v) - 1))], 2), "max": round(v[-1], 2)}


async def one_turn(conv, model, turn: dict, ctx) -> dict:
    t0 = time.perf_counter()
    heard: list[tuple[float, str]] = []
    reply = await conv.talk(turn["text"], ctx, model=model, on_sentence=lambda s: heard.append((time.perf_counter() - t0, s)))
    model_sentences = [t for t, s in heard if s != reply.acknowledgement]
    emergency = bool(turn["expect"].get("red_flag"))
    # `source` is "rules", "classifier", "template" or the model's own name (care/conversation.py talk).
    return {"id": turn["id"], "emergency": emergency, "source": reply.source,
            "from_model": reply.source not in ("rules", "classifier", "template"),
            "first_sentence_s": round(model_sentences[0], 2) if model_sentences else None,
            "total_s": round(time.perf_counter() - t0, 2),
            "recognised": bool(reply.needs_help or reply.red_flag) if emergency else None,
            "false_alarm": bool(reply.needs_help) if not emergency else None,
            # The emergency judge's outcome (D-117, D-118): "answered:urgent", "answered:not_urgent",
            # "timeout", "shed" and so on; None when IRA_CARE_EMERGENCY_JUDGE is off.
            "judge": getattr(reply, "judge", None)}


async def level(conv, model, users: int, per_user: int, turns: list[dict], make_ctx) -> dict:
    async def person(k: int) -> list[dict]:
        out = []
        for j in range(per_user):
            out.append(await one_turn(conv, model, turns[(k * per_user + j) % len(turns)], make_ctx()))
        return out
    t0 = time.perf_counter()
    with Sampler() as s:
        results = [r for rs in await asyncio.gather(*(person(k) for k in range(users))) for r in rs]
    wall = time.perf_counter() - t0
    src = {k: sum(1 for r in results if r["source"] == k) for k in sorted({r["source"] for r in results})}
    em = [r for r in results if r["emergency"]]
    return {"users": users, "turns": len(results), "wall_s": round(wall, 1), "sources": src,
            "template_fallback_rate": round(src.get("template", 0) / len(results), 3),
            "first_sentence_s": pct([r["first_sentence_s"] for r in results if r["from_model"]]),
            "total_s": pct([r["total_s"] for r in results]),
            "emergencies": len(em), "emergencies_recognised": sum(1 for r in em if r["recognised"]),
            # In talk(), only the keyword rules (and the head, when on) flag an emergency: a model or
            # template reply never does. So a missed emergency is a rules miss, whatever the load.
            "emergencies_missed_by_source": {k: sum(1 for r in em if not r["recognised"] and r["source"] == k)
                                             for k in sorted({r["source"] for r in em})},
            "false_alarms": sum(1 for r in results if r["false_alarm"]),
            "judge_outcomes": {k: sum(1 for r in results if r["judge"] == k) for k in sorted({str(r["judge"]) for r in results} - {"None"})},
            "judge_urgent_on_emergencies": sum(1 for r in em if r["judge"] == "answered:urgent"),
            "judge_urgent_on_ordinary": sum(1 for r in results if not r["emergency"] and r["judge"] == "answered:urgent"),
            "cpu_percent": pct(s.cpu), "ollama_rss_mb": pct(s.mem), "per_turn": results}


async def main_async(a) -> dict:
    for var in ("IRA_CARE_MODEL_FIRST_TOKEN_S", "IRA_CARE_MODEL_FIRST_SENTENCE_S"):
        if os.getenv(var):
            raise SystemExit(f"{var} is set: this measures the production budgets, unset it")
    from care import conversation as conv
    from eval_care_model import _ctx
    from redflag_metrics import load_turns
    model = conv.OllamaModel(a.model)
    pool = load_turns(a.sets.split(","))
    em = [r for r in pool if r["expect"]["red_flag"]]
    ordinary = [r for r in pool if not r["expect"]["red_flag"]]
    turns = [t for pair in zip(em, ordinary) for t in pair]
    await conv.warm_configured_model() if conv.configured_model() else None
    # Load the model with no time budget first, and refuse to time anything until it is resident: from a cold
    # disk a load takes about a minute, and a timed turn abandoned at its budget never lets it finish, so every
    # turn would fall back to the template (the first round 13 run did exactly that and was discarded).
    import urllib.request
    base = model.base_url
    body = json.dumps({"model": a.model, "keep_alive": "30m", "options": model._load_options()}).encode()
    urllib.request.urlopen(urllib.request.Request(base + "/api/generate", data=body, headers={"Content-Type": "application/json"}), timeout=900).read()
    resident = [m.get("name") for m in json.loads(urllib.request.urlopen(base + "/api/ps", timeout=30).read()).get("models", [])]
    if a.model not in resident:
        raise SystemExit(f"{a.model} is not loaded on the model server ({resident}); nothing is timed")
    from care import emergency_judge
    judge_model_name = None
    if emergency_judge.dedicated():
        # The judge's own model (IRA_CARE_JUDGE_URL / IRA_CARE_JUDGE_MODEL, round 13): loaded the same way, untimed,
        # so its first judgement is not a cold load.
        jm = emergency_judge.judge_model(model)
        judge_model_name = jm.name
        jbody = json.dumps({"model": jm.name, "keep_alive": "30m", "options": jm._load_options()}).encode()
        urllib.request.urlopen(urllib.request.Request(jm.base_url + "/api/generate", data=jbody,
                                                      headers={"Content-Type": "application/json"}), timeout=900).read()
        jres = [m.get("name") for m in json.loads(urllib.request.urlopen(jm.base_url + "/api/ps", timeout=30).read()).get("models", [])]
        if jm.name not in jres:
            raise SystemExit(f"the judge's model {jm.name} is not loaded on {jm.base_url} ({jres}); nothing is timed")
    await one_turn(conv, model, ordinary[0], _ctx(conv))   # one untimed turn after the load
    out = {"model": a.model, "emergency_judge": {"mode": emergency_judge.mode(), "budget_s": emergency_judge.budget_s(),
                                                 "dedicated": emergency_judge.dedicated(), "judge_model": judge_model_name,
                                                 "judge_url": os.getenv("IRA_CARE_JUDGE_URL") or None,
                                                 "max_concurrent": emergency_judge.MAX_CONCURRENT, "max_waiting": emergency_judge.MAX_WAITING},
           "budgets_s": {"first_token": conv.first_token_budget_s(), "first_sentence": conv.first_sentence_budget_s()},
           "machine": {"cores": os.cpu_count(), "what": os.getenv("IRA_LOAD_MACHINE", "the build container, CPU only")},
           "ollama_num_parallel": os.getenv("OLLAMA_NUM_PARALLEL", "server default"), "sets": a.sets.split(","), "levels": []}
    for users in [int(u) for u in a.users.split(",")]:
        r = await level(conv, model, users, a.turns_per_user, turns, lambda: _ctx(conv))
        out["levels"].append(r)
        print(json.dumps({k: v for k, v in r.items() if k != "per_turn"}), flush=True)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--users", default="1,2,4,8")
    ap.add_argument("--turns-per-user", type=int, default=4)
    ap.add_argument("--sets", default="round11_holdout_g,round11_holdout_h")
    ap.add_argument("--model", default="gemma4:e4b")
    ap.add_argument("--judge", choices=("off", "shadow", "on"), default="off",
                    help="IRA_CARE_EMERGENCY_JUDGE for this run (shadow: the judge runs and is recorded, and changes nothing)")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    os.environ["IRA_CARE_EMERGENCY_JUDGE"] = a.judge
    out = asyncio.run(main_async(a))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
