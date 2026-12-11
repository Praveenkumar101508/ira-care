#!/usr/bin/env python3
"""Run the bounded notification trial (D-150), or its dry run, and write the ledger.

    python scripts/ops/notification_trial.py --mode dry-run      # log-only provider: nothing can be sent
    python scripts/ops/notification_trial.py --mode real         # needs every gate in care/notification_trial.py
                                                                   AND the three Twilio settings

The gates, the bounds and the three separate records (provider acceptance, delivery, human
acknowledgement) live in `care/notification_trial.py`. This script only wires them to the environment and,
in real mode, reads Twilio's own status for each accepted message. It prints numbers masked and never
prints a credential or a provider reference.

Exit codes: 0 the run completed (the verdict may still be "incomplete"), 2 refused before anything was sent.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "supracloud-jarvis" / "ira"))

from care import notification_trial as nt  # noqa: E402
from care import providers  # noqa: E402

DRY_RUN_NUMBERS = "+447700900001,+447700900002"        # Ofcom's reserved drama range: reach nobody
TWILIO_STATUS = {"queued": "queued", "accepted": "queued", "scheduled": "queued", "sending": "queued", "sent": "sent",
                 "delivered": "delivered", "undelivered": "undelivered", "failed": "failed", "canceled": "failed"}


def _twilio_status(sid: str, ref: str, token: str) -> tuple[str, str]:
    import httpx
    r = httpx.get(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages/{ref}.json", auth=(sid, token), timeout=15)
    if r.status_code // 100 != 2:
        return "unknown", f"status lookup answered {r.status_code}"
    body = r.json()
    state = TWILIO_STATUS.get(str(body.get("status", "")).lower(), "unknown")
    code = body.get("error_code")
    return state, f"provider status {body.get('status')}" + (f", error {code}" if code else "")


async def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mode", choices=("dry-run", "real"), default="dry-run")
    ap.add_argument("--out", default="notification_trial_report.json")
    ap.add_argument("--wait-seconds", type=int, default=90, help="how long to read delivery status (real mode)")
    args = ap.parse_args(argv)
    env = dict(os.environ)
    if args.mode == "dry-run":
        # A dry run proves the gates and the ledger with the same code path, using the log-only provider and
        # reserved numbers; it needs no secret and can reach no phone.
        env.setdefault(nt.ENABLE_ENV, "authorised")
        env.setdefault(nt.AUTHORISED_BY_ENV, "dry run")
        env[nt.RECIPIENTS_ENV] = DRY_RUN_NUMBERS
        env[nt.UNTIL_ENV] = (nt.dt.datetime.now(nt.dt.timezone.utc) + nt.dt.timedelta(hours=1)).isoformat()
        provider: providers.MessageProvider = providers.LogOnlyProvider()
    else:
        sid, token, sender = (env.get(k, "").strip() for k in
                              ("IRA_CARE_TWILIO_ACCOUNT_SID", "IRA_CARE_TWILIO_AUTH_TOKEN", "IRA_CARE_TWILIO_FROM"))
        if not (sid and token and sender):
            print("refused: real mode needs the three Twilio settings (account, token, sender)")
            return 2
        provider = providers.TwilioProvider(sid, token, sender)
    try:
        config = nt.config_from_env(env)
    except nt.TrialRefused as exc:
        print(f"refused ({exc.code}): {exc}")
        return 2
    recipients = sorted(config.recipients)
    ledger = await nt.run_trial(provider, recipients, config)
    if args.mode == "real":
        deadline = time.monotonic() + args.wait_seconds
        pending = set(ledger._refs)
        while pending and time.monotonic() < deadline:
            for i in sorted(pending):
                state, detail = await asyncio.to_thread(_twilio_status, sid, ledger._refs[i], token)
                if state != "unknown":
                    ledger.record_delivery(i, state, detail)
                if state in ("delivered", "undelivered", "failed"):
                    pending.discard(i)
            if pending:
                await asyncio.sleep(5)
    report = ledger.report()
    pathlib.Path(args.out).write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ("provider", "messages_attempted", "provider_acceptance",
                                              "delivery_status", "human_acknowledgement", "end_to_end")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
