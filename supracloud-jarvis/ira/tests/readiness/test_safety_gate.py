"""The safety gate on merges is real (risk R7, docs/safety/RISK_AUDIT.md).

Three things must agree: `.github/CODEOWNERS` names an owner for every safety path and every path it
names exists; the `safety-tests` job in `.github/workflows/test.yml` runs exactly the safety suites,
each of which exists, and nothing can skip it (no `needs: detect`, no `if:`); and the written rules
(`CONTRIBUTING.md`, `docs/security/BRANCH_PROTECTION_PROPOSAL.md`) say what the gate is. A renamed
suite or a deleted module fails here, not quietly in a job that no longer tests anything.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]
IRA = ROOT / "supracloud-jarvis" / "ira"
CODEOWNERS = ROOT / ".github" / "CODEOWNERS"
WORKFLOW = ROOT / ".github" / "workflows" / "test.yml"
OWNER = "@Praveenkumar101508"

# The safety suites, as the audit lists them. The job runs these and only these; a new safety
# suite is added here and in the workflow together.
SAFETY_SUITES = (
    "tests/care/test_care_monitoring_rules.py",
    "tests/care/test_care_fall_rules.py",
    "tests/care/test_care_sos_rules.py",
    "tests/care/test_care_delivery_rules.py",
    "tests/care/test_care_safety_answers.py",
    "tests/care/test_care_advice_guard_corpus.py",
    "tests/care/test_care_consent.py",
    "tests/care/test_care_authz.py",
    "tests/care/test_care_person_guard.py",
    "tests/care/test_care_audit_coverage.py",
    "tests/care/test_care_continuous_rules.py",
    "tests/tenancy/test_care_escalation_db.py",
    "tests/tenancy/test_care_fall_db.py",
    "tests/tenancy/test_care_fall_overlap_db.py",
    "tests/tenancy/test_care_sos_db.py",
    "tests/tenancy/test_care_delivery_db.py",
    "tests/tenancy/test_care_follow_up_db.py",
    "tests/tenancy/test_care_person_access_db.py",
    "tests/tenancy/test_care_isolation_rls.py",
    "tests/tenancy/test_care_safety_answers_db.py",
    "tests/tenancy/test_care_safety_scenarios_db.py",
)

# The safety paths an owner must review (the audit's list, plus the gate itself).
SAFETY_PATHS = (
    *[f"supracloud-jarvis/ira/care/{m}.py" for m in (
        "escalation", "delivery", "monitoring", "falls", "askfirst", "checkin_cycle", "checkins", "personal",
        "repository", "authz", "audit", "consent", "continuous", "ops", "providers", "push")],
    "supracloud-jarvis/postgres/",
    *[f"watch/app/src/main/java/care/ira/watch/{d}/" for d in ("checkin", "outbox", "sensors", "service")],
    "supracloud-jarvis/ira/auth/",
    "deploy/",
    ".github/workflows/",
    ".github/CODEOWNERS",
)


def codeowner_rules(text: str) -> list[tuple[str, list[str]]]:
    rules = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        pattern, *owners = line.split()
        rules.append((pattern, owners))
    return rules


def test_codeowners_names_the_owner_for_every_safety_path():
    rules = dict(codeowner_rules(CODEOWNERS.read_text(encoding="utf-8")))
    for path in SAFETY_PATHS:
        assert f"/{path}" in rules, f"{path} has no code owner"
        assert OWNER in rules[f"/{path}"], f"{path} is not owned by {OWNER}"


def test_every_path_in_codeowners_exists():
    missing = [p for p, _ in codeowner_rules(CODEOWNERS.read_text(encoding="utf-8")) if not (ROOT / p.lstrip("/")).exists()]
    assert missing == [], f"CODEOWNERS names paths that are not there: {missing}"


def test_every_safety_suite_exists_and_has_tests():
    for suite in SAFETY_SUITES:
        f = IRA / suite
        assert f.is_file(), suite
        assert re.search(r"^(async )?def test_", f.read_text(encoding="utf-8"), re.M), f"{suite} has no tests"


def _safety_job() -> dict:
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    assert "safety-tests" in jobs, "test.yml has no safety-tests job"
    return jobs["safety-tests"]


def test_the_safety_job_is_named_and_cannot_be_skipped():
    job = _safety_job()
    assert job["name"] == "Safety tests", "the ruleset requires the check by this name"
    assert "needs" not in job and "if" not in job, "the safety job runs on every pull request, whatever changed"
    assert job["services"]["postgres"]["image"].startswith("pgvector/pgvector:pg16"), "the same database as backend-database"
    runs = " ".join(s.get("run", "") for s in job["steps"])
    assert "scripts.migrate apply" in runs, "the migration chain is applied the sanctioned way"
    assert "scripts.check_migration_integrity" in runs
    assert job["env"]["IRA_REQUIRE_DB_HARNESS"] == "1", "a missing database is a failure here, not a skip"


def test_the_safety_job_runs_exactly_the_safety_suites():
    job = _safety_job()
    pytest_steps = [s["run"] for s in job["steps"] if "pytest" in s.get("run", "")]
    assert len(pytest_steps) == 1, "one pytest step, so the list is in one place"
    listed = set(re.findall(r"tests/\S+\.py", pytest_steps[0]))
    assert listed == set(SAFETY_SUITES), {"missing from the job": sorted(set(SAFETY_SUITES) - listed),
                                          "in the job but not a safety suite": sorted(listed - set(SAFETY_SUITES))}


def test_the_written_rules_name_the_gate():
    contributing = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "safety-critical" in contributing and "CODEOWNERS" in contributing
    assert "necessary but not sufficient" in contributing
    assert "No AI attribution" in contributing, "the attribution rules stay"
    proposal = (ROOT / "docs/security/BRANCH_PROTECTION_PROPOSAL.md").read_text(encoding="utf-8")
    assert "`Safety tests`" in proposal and "CODEOWNERS" in proposal


@pytest.mark.parametrize("line, expected", [
    ("/supracloud-jarvis/ira/care/no_such_module.py @someone", False),
    ("/supracloud-jarvis/ira/care/escalation.py @someone", True),
])
def test_a_missing_owned_path_is_caught(line, expected):
    """Negative control: the existence check would notice a renamed module."""
    (pattern, _owners), = codeowner_rules(line)
    assert (ROOT / pattern.lstrip("/")).exists() is expected
