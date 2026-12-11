"""D-152: the restricted Samsung SDK build can only happen in a private repository, and only as a debug build."""
from __future__ import annotations

import re
import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[4]
TEMPLATE = ROOT / "deploy/restricted-build/samsung-sdk-build.workflow.yml"
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")


def _doc():
    return yaml.safe_load(TEMPLATE.read_text())


def test_the_template_is_not_a_workflow_of_the_public_repository():
    assert TEMPLATE.parent.name == "restricted-build" and ".github" not in TEMPLATE.parts
    assert not list((ROOT / ".github/workflows").glob("*samsung*")), "an SDK build must not run in the public repository"


def test_it_is_manual_private_only_pinned_debug_only_and_keeps_the_apk_short():
    doc = _doc()
    on = doc.get("on", doc.get(True))
    assert set(on) == {"workflow_dispatch"}
    job = doc["jobs"]["build"]
    assert job["if"].replace(" ", "") == "${{github.event.repository.private==true}}"
    text = TEMPLATE.read_text()
    assert 'gh api "repos/$GITHUB_REPOSITORY" --jq .private' in text, "a second, runtime check that the repository is private"
    for step in job["steps"]:
        if "uses" in step:
            assert PINNED.match(step["uses"]), step["uses"]
    commands = "\n".join(step.get("run", "") for step in job["steps"])      # what runs, not what the comments say
    assert "assembleWearosDebug" in commands
    assert not re.search(r"assemble\w*Release|bundle\w*Release|SAMSUNG_HEALTH_PARTNER_APPROVED", commands), "no release, no approval flag"
    upload = [s for s in job["steps"] if "upload-artifact" in s.get("uses", "")][0]
    assert upload["with"]["retention-days"] <= 3
    assert "secrets." not in text, "the library is a file in the private repository, never a secret (48 KB limit; licence)"


def test_the_gradle_release_gate_still_refuses_a_release_with_the_sdk():
    gradle = (ROOT / "watch/app/build.gradle.kts").read_text()
    assert "SAMSUNG_HEALTH_PARTNER_APPROVED" in gradle and "checkSamsungHealthReleaseGate" in gradle
    assert 'samsungHealthSdk?.let { "wearosImplementation"(files(it)) }' in gradle, "the library is never fetched from a repository"


def test_no_aar_or_apk_is_tracked_and_both_are_ignored():
    import subprocess
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert [t for t in tracked if t.endswith((".aar", ".apk", ".aab"))] == []
    ignore = (ROOT / ".gitignore").read_text()
    assert "*.aar" in ignore and "*.apk" in ignore
