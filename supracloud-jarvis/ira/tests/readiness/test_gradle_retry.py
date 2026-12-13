"""scripts/ci/gradle_retry.sh: a refused download is tried again, anything else fails at once."""
from __future__ import annotations

import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[4]
SCRIPT = ROOT / "scripts" / "ci" / "gradle_retry.sh"


def _run(tmp_path: pathlib.Path, outputs: list[tuple[int, str]]) -> tuple[int, int, str]:
    """A fake ./gradlew that answers each call with the next (exit code, output); returns (rc, calls, log)."""
    for i, (rc, out) in enumerate(outputs, start=1):
        (tmp_path / f"answer{i}").write_text(f"{rc}\n{out}\n")
    (tmp_path / "gradlew").write_text(
        "#!/usr/bin/env bash\n"
        "n=$(( $(cat calls 2>/dev/null || echo 0) + 1 )); echo $n > calls\n"
        "echo \"args: $*\"; tail -n +2 answer$n; exit $(head -1 answer$n)\n")
    (tmp_path / "gradlew").chmod(0o755)
    r = subprocess.run(["bash", str(SCRIPT), "assembleDebug"], cwd=tmp_path, capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin", "GRADLE_RETRY_PAUSE": "0"}, timeout=60)
    return r.returncode, int((tmp_path / "calls").read_text()), r.stdout


REFUSED = "Could not GET 'https://repo.maven.apache.org/x.pom'. Received status code 429 from server: Too Many Requests"


def test_a_refused_download_is_tried_again_and_can_then_pass(tmp_path):
    rc, calls, log = _run(tmp_path, [(1, REFUSED), (0, "BUILD SUCCESSFUL")])
    assert (rc, calls) == (0, 2)
    assert "-Dorg.gradle.internal.repository.max.retries=6" in log and "assembleDebug" in log


def test_the_tries_after_a_refusal_read_maven_central_through_the_mirror(tmp_path):
    rc, calls, log = _run(tmp_path, [(1, REFUSED), (1, REFUSED), (0, "BUILD SUCCESSFUL")])
    assert (rc, calls) == (0, 3)
    args = [line for line in log.splitlines() if line.startswith("args: ")]
    assert "-I " not in args[0]
    assert all("maven_central_mirror.init.gradle" in a for a in args[1:])
    init = (ROOT / "scripts" / "ci" / "maven_central_mirror.init.gradle").read_text(encoding="utf-8")
    assert "https://maven-central.storage-download.googleapis.com/maven2/" in init
    assert "https://repo.maven.apache.org/maven2" in init
    # The plugin portal redirects to Maven Central for what it does not host, so it is mirrored too, with the
    # portal itself kept after the mirror for the plugins only it has (runs 48783501705 and 48798624212).
    assert "https://plugins.gradle.org/m2" in init
    assert init.index("startsWith(CENTRAL)") < init.index("startsWith(PORTAL)")
    assert "m.url = PORTAL" in init and "r.name == FALLBACK" in init


def test_a_code_error_fails_at_once(tmp_path):
    rc, calls, log = _run(tmp_path, [(1, "e: Unresolved reference: foo\nBUILD FAILED"), (0, "BUILD SUCCESSFUL")])
    assert (rc, calls) == (1, 1)
    assert "not trying again" in log


def test_a_download_that_keeps_failing_stops_after_three_tries(tmp_path):
    rc, calls, log = _run(tmp_path, [(1, REFUSED)] * 4)
    assert (rc, calls) == (1, 3)
    assert "still failing after 3 tries" in log


def test_the_gradle_builds_in_ci_go_through_it():
    wf = ROOT / ".github" / "workflows"
    for name, n in (("test.yml", 3), ("phone-emulator.yml", 2), ("emulator.yml", 1)):
        assert (wf / name).read_text(encoding="utf-8").count('bash "$GITHUB_WORKSPACE/scripts/ci/gradle_retry.sh"') == n, name
    # The Health Connect writer for the phone journey too: Maven Central's 429 failed it unretried (run 49110953775).
    phone = (wf / "phone-emulator.yml").read_text(encoding="utf-8")
    assert "watch/gradlew -p scripts/emulator/hc-writer" not in phone
    assert '-p ../scripts/emulator/hc-writer assembleDebug' in phone
