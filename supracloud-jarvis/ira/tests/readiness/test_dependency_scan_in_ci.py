"""Dependency vulnerability scanning runs in CI (safety audit R34, D-159).

`scripts/check_dependency_gates.py` (the lock agrees with the manifest) and
`scripts/check_advisory_gate.py` (pip-audit over the lock against the declared advisory
position, UNKNOWN when it could not run) existed, and no workflow ran either: audits were by
hand. This pins a job in the test workflow that runs both on every backend change, in the
order the gates are meant to be read, and refuses to go quiet on a job that is there but
never runs."""
from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[4]
WORKFLOW = ROOT / ".github/workflows/test.yml"


def _job() -> dict:
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    assert "dependency-scan" in jobs, sorted(jobs)
    return jobs["dependency-scan"]


def _runs(job: dict) -> list[str]:
    return [str(s.get("run", "")) for s in job["steps"]]


def test_the_dependency_scan_job_runs_both_gates_in_order():
    job = _job()
    runs = _runs(job)
    gates = [r for r in runs if "scripts/check_dependency_gates.py" in r or "scripts/check_advisory_gate.py" in r]
    assert gates == ["python scripts/check_dependency_gates.py", "python scripts/check_advisory_gate.py"], runs
    assert any("pip-audit" in r for r in runs), "the advisory gate needs pip-audit installed"
    assert job["defaults"]["run"]["working-directory"] == "supracloud-jarvis/ira"


def test_the_job_runs_on_every_backend_change_and_is_not_optional():
    job = _job()
    assert job["needs"] == "detect"
    assert job["if"].strip() == "needs.detect.outputs.backend == 'true'"
    assert "continue-on-error" not in job and not any(s.get("continue-on-error") for s in job["steps"])
    assert job["timeout-minutes"] <= 30


def test_both_gate_scripts_exist_fail_closed_and_take_no_arguments():
    ira = ROOT / "supracloud-jarvis/ira"
    for name in ("scripts/check_dependency_gates.py", "scripts/check_advisory_gate.py"):
        text = (ira / name).read_text(encoding="utf-8")
        assert "sys.exit" in text or "raise SystemExit" in text, f"{name} must exit non-zero on a failure"
    advisory = (ira / "scripts/check_advisory_gate.py").read_text(encoding="utf-8")
    assert "UNKNOWN" in advisory, "a scan that could not run must be UNKNOWN, never clean"
