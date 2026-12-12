#!/usr/bin/env python3
"""The quarterly review of who can manage a care organisation (safety audit R39, D-159).

Lists, per care organisation and workspace, every account that holds a care manager role
(`workspace_admin`) or a tenant owner role, when the grant was made, whether it has been
reviewed within the review period (90 days by default), and whether the account has set up
two-step sign-in. Reads only; writes nothing. Run it with the operator's database connection
(the runtime roles see one tenant at a time) and keep the output with the quarter's records::

    python scripts/care_grant_review.py --dsn postgresql://postgres:...@localhost:5432/ira_care
    python scripts/care_grant_review.py --dsn ... --json

Exit code 0 when every grant is within its review period, 2 when any grant is due for review,
so a scheduled run can page someone. The names printed are account emails: the output is a
record for the care organisation's own files, not for a log.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from dataclasses import asdict, dataclass

REVIEW_DAYS_DEFAULT = 90

QUERY = """
SELECT t.id AS tenant_id, t.name AS organisation, w.id AS workspace_id, w.name AS workspace,
       COALESCE(u.email, u.display_name, u.id::text) AS email, wm.role, wm.status, wm.created_at AS granted_at, wm.updated_at AS last_changed_at,
       EXISTS (SELECT 1 FROM totp_secrets ts WHERE ts.user_id = u.id AND ts.tenant_id = t.id AND ts.enabled) AS two_step
  FROM workspace_memberships wm
  JOIN workspaces w ON w.id = wm.workspace_id
  JOIN tenants t ON t.id = wm.tenant_id
  JOIN users u ON u.id = wm.user_id
 WHERE wm.role = 'workspace_admin' AND wm.status IN ('active', 'invited', 'suspended')
UNION ALL
SELECT t.id, t.name, NULL, NULL, COALESCE(u.email, u.display_name, u.id::text), 'owner', tm.status,
       COALESCE(tm.joined_at, tm.created_at), COALESCE(tm.updated_at, tm.joined_at, tm.created_at),
       EXISTS (SELECT 1 FROM totp_secrets ts WHERE ts.user_id = u.id AND ts.tenant_id = t.id AND ts.enabled)
  FROM tenant_memberships tm
  JOIN tenants t ON t.id = tm.tenant_id
  JOIN users u ON u.id = tm.user_id
 WHERE tm.role = 'owner' AND tm.status = 'active'
 ORDER BY 2, 4 NULLS FIRST, 6, 5
"""


@dataclass(frozen=True)
class Grant:
    organisation: str
    workspace: str | None
    email: str
    role: str
    status: str
    granted_at: dt.datetime
    last_changed_at: dt.datetime
    two_step: bool
    age_days: int
    due_for_review: bool


def review(rows: list[dict], now: dt.datetime, review_days: int = REVIEW_DAYS_DEFAULT) -> list[Grant]:
    """The grants, each with its age and whether it is due: a grant last changed (reviewed) more than
    `review_days` ago is due. Deterministic; takes the rows the query returns, or any rows shaped
    like them, so it can be tested without a database."""
    out = []
    for r in rows:
        # A grant with no date on record is treated as never reviewed: due, and as old as the review period
        # plus one day says. Nothing is skipped for want of a date.
        granted = r.get("granted_at") or r.get("last_changed_at")
        last = r.get("last_changed_at") or granted
        age = max(0, (now - last).days) if last is not None else review_days + 1
        out.append(Grant(
            organisation=r["organisation"], workspace=r.get("workspace"), email=r["email"], role=r["role"],
            status=r["status"], granted_at=granted or last or now, last_changed_at=last or now,
            two_step=bool(r.get("two_step")), age_days=age, due_for_review=age > review_days,
        ))
    return out


def render(grants: list[Grant], now: dt.datetime, review_days: int) -> str:
    lines = [f"Care manager and owner grants on {now.date().isoformat()} (review period {review_days} days)", ""]
    org = None
    for g in grants:
        if g.organisation != org:
            org = g.organisation
            lines.append(f"{org}")
        where = g.workspace or "(whole organisation)"
        flags = []
        if g.due_for_review:
            flags.append("DUE FOR REVIEW")
        if not g.two_step:
            flags.append("no two-step sign-in")
        if g.status != "active":
            flags.append(g.status)
        lines.append(f"  {where:<28} {g.role:<16} {g.email:<40} granted {g.granted_at.date().isoformat()}"
                     f"  {g.age_days:>4} days" + (f"  [{', '.join(flags)}]" if flags else ""))
    due = sum(1 for g in grants if g.due_for_review)
    lines += ["", f"{len(grants)} grant(s); {due} due for review; "
                  f"{sum(1 for g in grants if not g.two_step)} without two-step sign-in."]
    return "\n".join(lines)


async def fetch(dsn: str) -> list[dict]:
    import asyncpg
    conn = await asyncpg.connect(dsn)
    try:
        return [dict(r) for r in await conn.fetch(QUERY)]
    finally:
        await conn.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dsn", required=True, help="the operator's database connection (reads only)")
    ap.add_argument("--review-days", type=int, default=REVIEW_DAYS_DEFAULT)
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)
    import asyncio
    now = dt.datetime.now(dt.timezone.utc)
    grants = review(asyncio.run(fetch(args.dsn)), now, args.review_days)
    if args.json:
        print(json.dumps([asdict(g) for g in grants], default=str, indent=2))
    else:
        print(render(grants, now, args.review_days))
    return 2 if any(g.due_for_review for g in grants) else 0


if __name__ == "__main__":
    sys.exit(main())
