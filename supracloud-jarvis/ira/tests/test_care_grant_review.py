"""The quarterly grant review script (safety audit R39, D-159): deterministic on given rows,
flags a grant not reviewed within the period and an account without two-step sign-in, reads
only, and exits 2 when anything is due so a scheduled run can page someone."""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from scripts import care_grant_review as review

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 12, 9, 0, tzinfo=UTC)


def _row(email, role="workspace_admin", days=10, two_step=True, workspace="Default", status="active"):
    at = NOW - dt.timedelta(days=days)
    return {"organisation": "Sunny Lane Care", "workspace": workspace, "email": email, "role": role,
            "status": status, "granted_at": at, "last_changed_at": at, "two_step": two_step}


def test_a_grant_older_than_the_review_period_is_due_and_a_recent_one_is_not():
    grants = review.review([_row("a@example.invalid", days=91), _row("b@example.invalid", days=89)], NOW)
    assert [g.due_for_review for g in grants] == [True, False]
    assert [g.age_days for g in grants] == [91, 89]
    grants = review.review([_row("a@example.invalid", days=91)], NOW, review_days=120)
    assert grants[0].due_for_review is False


def test_the_review_date_is_the_last_change_not_the_grant():
    row = _row("a@example.invalid", days=200)
    row["last_changed_at"] = NOW - dt.timedelta(days=5)
    (g,) = review.review([row], NOW)
    assert g.age_days == 5 and g.due_for_review is False


def test_the_rendering_names_what_needs_doing_and_counts_it():
    rows = [_row("owner@example.invalid", role="owner", workspace=None, days=400, two_step=False),
            _row("manager@example.invalid", days=3), _row("left@example.invalid", days=3, status="suspended")]
    text = review.render(review.review(rows, NOW), NOW, 90)
    assert "Sunny Lane Care" in text and "(whole organisation)" in text
    assert "DUE FOR REVIEW" in text and "no two-step sign-in" in text and "suspended" in text
    assert text.rstrip().endswith("3 grant(s); 1 due for review; 1 without two-step sign-in.")


def test_the_script_reads_only_and_exits_two_when_a_grant_is_due(monkeypatch, capsys):
    src = Path(review.__file__).read_text(encoding="utf-8")
    assert not re.search(r"\b(INSERT|UPDATE|DELETE|ALTER|DROP|TRUNCATE)\b", src.split("QUERY = ")[1].split('"""')[1])
    assert "ORDER BY" in review.QUERY and "workspace_admin" in review.QUERY and "'owner'" in review.QUERY

    async def _fake(dsn):  # noqa: ARG001
        return [_row("a@example.invalid", days=100)]

    monkeypatch.setattr(review, "fetch", _fake)
    assert review.main(["--dsn", "postgresql://x"]) == 2
    assert "DUE FOR REVIEW" in capsys.readouterr().out
    monkeypatch.setattr(review, "fetch", lambda dsn: _coro([_row("a@example.invalid", days=1)]))
    assert review.main(["--dsn", "postgresql://x", "--json"]) == 0
    assert '"due_for_review": false' in capsys.readouterr().out


async def _coro(value):
    return value


def test_a_grant_with_no_date_on_record_is_due_rather_than_skipped_or_crashed():
    row = _row("owner@example.org", role="owner", two_step=False)
    row["granted_at"] = None
    row["last_changed_at"] = None
    [g] = review.review([row], NOW)
    assert g.due_for_review and g.age_days == review.REVIEW_DAYS_DEFAULT + 1
    assert "DUE FOR REVIEW" in review.render([g], NOW, review.REVIEW_DAYS_DEFAULT)
