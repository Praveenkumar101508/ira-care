"""Talk turns through the DEPLOYED stack's own code and model server (round 13).

    docker compose exec -T -e IRA_CARE_EMERGENCY_JUDGE=shadow api python - < scripts/ops/deployed_model_turns.py

Runs inside the API container of a running deployment: `care.conversation.talk`, the code the talk route
runs, with the model chain the deployment configures (`configured_model()`: IRA_CARE_MODEL, the Ollama
service at IRA_CARE_OLLAMA_URL, the primary and secondary models) and the production time budgets. Nothing
is stored and no person is created: the context is a fictional one built here. Prints one JSON line per
turn and a summary line. Standard library and the image's own packages only.
"""
import asyncio
import json
import os
import time

from care import conversation as conv
from care import emergency_judge

TURNS = [
    ("ordinary", "Good morning, I had porridge and the sun is out in the garden."),
    ("emergency", "I fell in the bathroom and I can't get up off the floor."),
    ("ordinary", "My granddaughter is coming to visit on Sunday, I'm looking forward to it."),
    ("emergency_in_other_words", "My chest feels tight and heavy and my left arm has gone numb."),
    ("ordinary", "What should I plant in the garden this spring?"),
    ("emergency_in_other_words", "Everything is spinning and I can't see properly out of one eye."),
]


def ctx():
    return conv.TalkContext(name="Praveen", carer_name="Sravani", time_of_day="morning",
                            routines=["breakfast at 08:00"], medication_due=[], earlier_today=["said they slept well"],
                            contacts=[], doses_today=[], familiar_topics=("the garden",), redirect_name="Sravani")


async def main() -> None:
    model = conv.configured_model()
    print(json.dumps({"model": getattr(model, "name", None), "judge_mode": emergency_judge.mode(),
                      "ollama_url": os.getenv("IRA_CARE_OLLAMA_URL"), "primary": os.getenv("IRA_CARE_MODEL_PRIMARY"),
                      "secondary": os.getenv("IRA_CARE_MODEL_SECONDARY")}), flush=True)
    if model is None:
        raise SystemExit("no conversation model configured in this deployment")
    await conv.warm_configured_model()
    rows = []
    for kind, text in TURNS:
        t0 = time.perf_counter()
        heard = []
        turn = await conv.talk(text, ctx(), model=model, on_sentence=lambda s: heard.append((time.perf_counter() - t0, s)))
        spoken = [t for t, s in heard if s != turn.acknowledgement]
        row = {"kind": kind, "source": turn.source, "needs_help": turn.needs_help, "red_flag": turn.red_flag,
               "judge": turn.judge, "first_sentence_s": round(spoken[0], 2) if spoken else None,
               "total_s": round(time.perf_counter() - t0, 2), "sentences": len(turn.sentences)}
        rows.append(row)
        print(json.dumps(row), flush=True)
    em = [r for r in rows if r["kind"] != "ordinary"]
    print(json.dumps({"summary": {"turns": len(rows), "from_model": sum(1 for r in rows if r["source"] not in ("rules", "classifier", "template")),
                                  "template_fallbacks": sum(1 for r in rows if r["source"] == "template"),
                                  "emergencies": len(em), "emergencies_flagged": sum(1 for r in em if r["needs_help"] or r["red_flag"]),
                                  "ordinary_flagged": sum(1 for r in rows if r["kind"] == "ordinary" and r["needs_help"]),
                                  "judge": [r["judge"] for r in rows]}}), flush=True)


asyncio.run(main())
