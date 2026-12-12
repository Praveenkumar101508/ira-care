"""The care service's own scheduler (care/scheduler.py, round 13): the care jobs and nothing else, on the
same triggers the inherited worker scheduler gave them, with the same liveness tick."""
from __future__ import annotations

import ast
import asyncio
from pathlib import Path

import pytest

from care import scheduler as cs

IRA = Path(__file__).resolve().parents[2]


def test_unset_means_the_six_care_jobs_and_none_means_nothing():
    # The four of round 13, the watchdog of the safety audit (R44, D-154) and the daily access-log
    # chain verification (R39, D-159).
    assert cs.enabled_jobs("") == {"care_checkins", "care_monitoring", "care_reports", "care_retention",
                                   "care_watchdog", "care_access_log_verify"}
    assert cs.enabled_jobs("none") == frozenset()
    assert cs.enabled_jobs("all") == cs.CARE_JOBS


def test_the_deployed_job_list_is_accepted():
    compose = (IRA.parents[1] / "deploy/docker-compose.yml").read_text(encoding="utf-8")
    line = next(l for l in compose.splitlines() if "IRA_WORKER_JOBS:" in l)
    names = line.split(":", 1)[1].strip()
    assert cs.enabled_jobs(names) == frozenset(names.split(","))


@pytest.mark.parametrize("name", ["morning_briefing", "architect_evolution", "memory_retention", "calendar_sync", "nonsense"])
def test_an_inherited_or_unknown_job_is_refused_not_ignored(name):
    with pytest.raises(ValueError, match="does not run"):
        cs.enabled_jobs(f"care_checkins,{name}")
    with pytest.raises(ValueError):
        cs.enabled_jobs(",")


def test_every_care_job_has_a_schedule_and_the_module_imports_no_inherited_package():
    assert set(cs.SCHEDULE) == cs.CARE_JOBS
    tree = ast.parse((IRA / "care/scheduler.py").read_text(encoding="utf-8"))
    tops = {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    tops |= {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not tops & {"worker", "agents", "memory", "tasks", "voice", "reasoning", "actions", "trust"}, tops


def _old_triggers() -> dict[str, dict]:
    """The trigger arguments worker/scheduler.py gives each care job, read from its source."""
    tree = ast.parse((IRA / "worker/scheduler.py").read_text(encoding="utf-8"))
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "add":
            kw = {k.arg: k.value for k in n.keywords}
            job = kw.get("id")
            if isinstance(job, ast.Constant) and job.value in cs.CARE_JOBS:
                out[job.value] = {k: ast.literal_eval(v) for k, v in kw.items()
                                  if k not in ("id", "name", "replace_existing", "next_run_time")}
    return out


def test_each_job_keeps_the_trigger_it_had_in_the_inherited_scheduler():
    old = _old_triggers()
    assert set(old) == cs.CARE_JOBS
    for job, trig in old.items():
        assert cs.SCHEDULE[job][1] == trig, job


def test_the_built_scheduler_has_the_liveness_tick_and_only_the_named_jobs():
    async def build():
        s = cs.build_scheduler(frozenset({"care_checkins", "care_retention"}))
        return sorted(j.id for j in s.get_jobs())
    assert asyncio.run(build()) == ["care_checkins", "care_retention", cs.LIVENESS_JOB_ID]
    with pytest.raises(ValueError):
        cs.build_scheduler(frozenset({"heartbeat"}))


def test_a_failing_pass_is_logged_and_does_not_raise(caplog):
    async def boom():
        raise RuntimeError("database gone")
    asyncio.run(cs._guarded("care monitoring", boom))
    assert any("care monitoring failed: RuntimeError" in r.getMessage() for r in caplog.records)


def test_the_liveness_tick_writes_the_heartbeat_file(tmp_path, monkeypatch):
    f = tmp_path / "tick"
    monkeypatch.setattr(cs, "WORKER_HEARTBEAT_FILE", str(f))
    asyncio.run(cs._liveness_tick())
    assert f.read_text().startswith("20")
