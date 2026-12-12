"""A contact that is proved to work: verification, test messages, and flagging (R26, D-156).

A wrong or old phone number fails silently until the night it matters. Three defences:

* **Verification at setup.** A manager asks for a code (`queue_verification`); a six-digit
  code goes to the member's phone (or email) through the same outbox, providers and retries
  as an alert message (care/delivery.py). The member types it in the app, or reads it back
  and the manager types it (`verify`). Only the SHA-256 of the code is kept on the member
  row; the words to send carry it until the dispatcher has handed them over, then they are
  cleared. A code is good for `IRA_CARE_VERIFY_CODE_MINUTES` (15).

* **Test messages.** Every `test_alert_every_days` (care_safety_settings; 90 by default,
  0 = off) each active member is sent a message that says plainly it is a TEST and needs no
  action (`TEST_MESSAGE`). It is a `care_contact_messages` row, never a `care_alerts` row:
  it opens nothing, escalates nothing and pages nobody else. The member confirms it from
  the app (`confirm_test`), which counts as a fresh verification. No test is sent while
  the person has an alert open, so a real alert is never muddled with a drill.

* **Flagging.** Every message to a member, alert or test, that reaches a confirmed failure
  (failed, undelivered, no answer, busy, a dead push token) counts (`note_outcome`); after
  FLAG_AFTER in a row the member is flagged with the reason, shown on the circle. A delivery
  or a confirmation clears the count and the flag. A flagged member is STILL messaged on
  every tier they belong to; the flag only tells the escalation chain to treat their
  channels as failed when it decides whether a whole tier has failed (care/escalation.py).

Settings:
    IRA_CARE_VERIFY_CODE_MINUTES   how long a verification code is good for (15; 5 to 60).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import logging
import os
import secrets
import uuid
from typing import Optional

logger = logging.getLogger("ira.care.contacts")

#: Confirmed failures in a row before a contact is flagged.
FLAG_AFTER = 3
#: The states that mean a message was tried and did NOT reach the person (care/delivery.RANK).
FAILED_STATES = frozenset({"failed", "undelivered", "no_answer", "busy"})

TEST_MESSAGE = ("This is a test of IRA CARE alerts. No action needed. Reply or tap to confirm you "
                "received it.")
TEST_TITLE = "IRA CARE: a test, no action needed"
VERIFY_TITLE = "IRA CARE: confirm this is you"


def verify_code_minutes(env=None) -> int:
    env = os.environ if env is None else env
    try:
        n = int((env.get("IRA_CARE_VERIFY_CODE_MINUTES") or "15").strip())
    except ValueError:
        n = 15
    return min(60, max(5, n))


def verification_text(code: str) -> str:
    return (f"Your IRA CARE verification code is {code}. Type it in the IRA CARE app, or read it to the "
            f"person who set up the care circle, to confirm alerts reach this number. It is good for "
            f"{verify_code_minutes()} minutes.")


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def channel_for(member: dict, email_on: bool = False) -> Optional[str]:
    """Where a verification goes: the phone first (R26 is about numbers), else email when the
    deployment can send mail, else nowhere."""
    if member.get("phone") and member.get("sms_enabled", True):
        return "sms"
    if email_on and member.get("email"):
        return "email"
    return None


async def _queue(conn, member: dict, kind: str, channel: str, body: str, now: dt.datetime) -> dict:
    row = await conn.fetchrow(
        """
        INSERT INTO care_contact_messages (person_id, member_id, kind, channel, body, next_try_at, created_at)
        VALUES ($1, $2, $3, $4, $5, $6, $6) RETURNING *
        """, member["person_id"], member["id"], kind, channel, body[:1000], now)
    return dict(row)


async def queue_verification(conn, member: dict, now: dt.datetime, *, channel: Optional[str] = None,
                             email_on: bool = False) -> tuple[dict, str]:
    """Queue a verification code to this member. Returns (message row, the code). The code is
    returned to the CALLER ONLY so a test can read it; the route never sends it back."""
    channel = channel or channel_for(member, email_on)
    if channel is None:
        raise ValueError("this member has no phone number (or no email the deployment can send to) to verify")
    code = f"{secrets.randbelow(10 ** 6):06d}"
    await conn.execute(
        "UPDATE care_circle_members SET verification_code_hash = $2, verification_sent_at = $3, updated_at = NOW() "
        "WHERE id = $1", member["id"], _hash(code), now)
    row = await _queue(conn, member, "verification", channel, verification_text(code), now)
    row.pop("body", None)
    return row, code


async def verify(conn, member: dict, code: str, now: dt.datetime) -> bool:
    """The member typed the code (or the manager typed what the member read back). True when
    it matches the one last sent and that one is still good; then the member is verified, the
    code is spent, and any failure count and flag are cleared."""
    sent_at = member.get("verification_sent_at")
    stored = member.get("verification_code_hash")
    code = (code or "").strip()
    if not stored or sent_at is None or len(code) != 6 or not code.isdigit():
        return False
    if now - sent_at > dt.timedelta(minutes=verify_code_minutes()):
        return False
    if not secrets.compare_digest(stored, _hash(code)):
        return False
    await conn.execute(
        "UPDATE care_circle_members SET verified_at = $2, verification_code_hash = NULL, consecutive_failures = 0, "
        "flagged_reason = NULL, updated_at = NOW() WHERE id = $1", member["id"], now)
    return True


async def queue_test_message(conn, member: dict, now: dt.datetime, *, email_on: bool = False) -> list[dict]:
    """A clearly worded test to every channel this member can be reached on (push, text,
    email). Not a call: a drill does not ring a phone at night. A push only when a phone of
    theirs is registered: a test to nowhere would prove nothing. Records the time on the member."""
    rows = []
    if member.get("push_enabled", True) and await conn.fetchval(
            "SELECT 1 FROM care_push_tokens WHERE member_id = $1 AND status = 'active' LIMIT 1", member["id"]):
        rows.append(await _queue(conn, member, "contact_test", "push", TEST_MESSAGE, now))
    if member.get("sms_enabled", True) and member.get("phone"):
        rows.append(await _queue(conn, member, "contact_test", "sms", TEST_MESSAGE, now))
    if email_on and member.get("email"):
        rows.append(await _queue(conn, member, "contact_test", "email", TEST_MESSAGE, now))
    await conn.execute("UPDATE care_circle_members SET last_test_alert_at = $2, updated_at = NOW() WHERE id = $1",
                       member["id"], now)
    return rows


async def queue_due_tests(conn, person: dict, settings: dict, now: dt.datetime, *, email_on: bool = False) -> int:
    """The monitoring pass's step: a test to each active member whose last test (or
    verification, or joining) is older than `test_alert_every_days`. None while the person
    has an alert open or waiting. Returns how many members were sent one."""
    every = int(settings.get("test_alert_every_days") or 0)
    if every <= 0:
        return 0
    busy = await conn.fetchval(
        "SELECT 1 FROM care_alerts WHERE person_id = $1 AND status IN ('asking', 'open', 'escalating', 'acknowledged') LIMIT 1",
        person["id"])
    if busy:
        return 0
    cutoff = now - dt.timedelta(days=every)
    members = await conn.fetch(
        """
        SELECT * FROM care_circle_members
         WHERE person_id = $1 AND active
           AND COALESCE(last_test_alert_at, verified_at, created_at) < $2
           AND NOT EXISTS (SELECT 1 FROM care_contact_messages c
                            WHERE c.member_id = care_circle_members.id AND c.kind = 'contact_test'
                              AND (c.finished_at IS NULL OR c.created_at >= $2))
         ORDER BY tier, priority
        """, person["id"], cutoff)
    sent = 0
    for m in members:
        m = dict(m)
        if m.get("verified_at") and m["verified_at"] >= cutoff:
            continue
        if await queue_test_message(conn, m, now, email_on=email_on):
            sent += 1
    return sent


async def confirm_test(conn, member: dict, now: dt.datetime) -> bool:
    """The member says the test (or any message of ours) reached them. True when there was a
    test to confirm; either way the member counts as verified now and any flag is cleared."""
    tag = await conn.execute(
        "UPDATE care_contact_messages SET confirmed_at = $2 WHERE member_id = $1 AND kind = 'contact_test' "
        "AND confirmed_at IS NULL", member["id"], now)
    await conn.execute(
        "UPDATE care_circle_members SET verified_at = $2, consecutive_failures = 0, flagged_reason = NULL, "
        "updated_at = NOW() WHERE id = $1", member["id"], now)
    return int(str(tag).rsplit(" ", 1)[-1] or 0) > 0


def flag_words(n: int, channel: str, outcome: str, now: dt.datetime) -> str:
    return (f"{n} messages in a row could not be delivered to this contact (last: {channel} {outcome.replace('_', ' ')} "
            f"at {now.strftime('%d %b %Y %H:%M')} UTC). Check the number and send a verification code.")


async def note_outcome(conn, member_id: Optional[uuid.UUID], channel: str, outcome: str, now: dt.datetime,
                       *, detail: str = "") -> Optional[str]:
    """Called when a message's state moves to a final one. A confirmed failure adds one to the
    member's run of failures and flags them at FLAG_AFTER; a delivery clears both. A message
    merely accepted, logged by the log-only provider, or skipped (no phone registered for push,
    no number) is neither: it says nothing about whether the contact works. Returns 'failed',
    'delivered' or None (nothing noted)."""
    if member_id is None:
        return None
    failed = outcome in FAILED_STATES
    if outcome == "delivered":
        await conn.execute(
            "UPDATE care_circle_members SET consecutive_failures = 0, flagged_reason = NULL, updated_at = NOW() "
            "WHERE id = $1 AND (consecutive_failures <> 0 OR flagged_reason IS NOT NULL)", member_id)
        return "delivered"
    if not failed:
        return None
    n = await conn.fetchval(
        "UPDATE care_circle_members SET consecutive_failures = consecutive_failures + 1, updated_at = NOW() "
        "WHERE id = $1 RETURNING consecutive_failures", member_id)
    if n is not None and n >= FLAG_AFTER:
        await conn.execute("UPDATE care_circle_members SET flagged_reason = $2 WHERE id = $1",
                           member_id, flag_words(int(n), channel, outcome, now)[:400])
        logger.warning("care contacts: a circle member is flagged after %d failed messages", n)
    return "failed"


def sanitise(member: Optional[dict]) -> Optional[dict]:
    """A member row for a client: never the code's hash."""
    if member is not None:
        member.pop("verification_code_hash", None)
    return member


__all__ = ["queue_verification", "verify", "queue_test_message", "queue_due_tests", "confirm_test", "note_outcome",
           "sanitise", "channel_for", "verification_text", "verify_code_minutes", "TEST_MESSAGE", "TEST_TITLE",
           "VERIFY_TITLE", "FLAG_AFTER", "FAILED_STATES"]
