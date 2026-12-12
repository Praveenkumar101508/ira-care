"""The review predicate for IRA's replies (safety audit R4, D-160): one definition in the repository, the same words in
migration 133's partial index, and `transcript_needs_review` agreeing with both on a row in hand."""
from __future__ import annotations

from pathlib import Path

from care import repository as repo

ROOT = Path(__file__).resolve().parents[3]


def test_the_index_in_migration_133_uses_the_same_predicate_as_the_repository():
    sql = (ROOT / "postgres" / "133_care_transcript_review_fields.sql").read_text()
    assert "guard_reason IS NOT NULL OR refused_promise IS NOT NULL OR judge LIKE 'answered:urgent%' OR unclear IS NOT NULL" in sql
    assert "guard_reason IS NOT NULL OR refused_promise IS NOT NULL OR judge LIKE 'answered:urgent%' OR unclear IS NOT NULL" in repo.TRANSCRIPT_REVIEW_WHERE
    assert repo.TRANSCRIPT_REVIEW_WHERE.startswith("speaker = 'companion'")


def test_needs_review_reads_a_row_the_way_the_predicate_does():
    ok = {"speaker": "companion", "source": "fake", "guard_reason": None, "refused_promise": None, "judge": None, "unclear": None}
    assert not repo.transcript_needs_review(ok)
    assert repo.transcript_needs_review({**ok, "guard_reason": "gives advice"})
    assert repo.transcript_needs_review({**ok, "refused_promise": "help"})
    assert repo.transcript_needs_review({**ok, "judge": "answered:urgent"})
    assert not repo.transcript_needs_review({**ok, "judge": "answered:not_urgent"})
    assert not repo.transcript_needs_review({**ok, "judge": "timeout"})
    assert repo.transcript_needs_review({**ok, "unclear": "distress fragment"})
    assert repo.transcript_needs_review({**ok, "unclear": "nothing heard"})
    # The person's own rows never need review, whatever they carry.
    assert not repo.transcript_needs_review({**ok, "speaker": "person", "guard_reason": "gives advice"})
