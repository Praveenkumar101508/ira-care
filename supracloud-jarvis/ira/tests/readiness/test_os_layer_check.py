"""scripts/emulator/os_layer_check.py: E2.b and E2.c checked on a writable AOSP emulator."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
DUMP = """
    runtime permissions:
      android.permission.BODY_SENSORS: granted=true, flags=[ GRANTED_BY_DEFAULT|USER_SENSITIVE_WHEN_GRANTED ]
      android.permission.RECORD_AUDIO: granted=true, flags=[ GRANTED_BY_DEFAULT ]
      android.permission.POST_NOTIFICATIONS: granted=false, flags=[ USER_SENSITIVE_WHEN_GRANTED ]
      android.permission.ACCESS_FINE_LOCATION: granted=true, flags=[ SYSTEM_FIXED|GRANTED_BY_DEFAULT ]
      android.permission.ACTIVITY_RECOGNITION: granted=true, flags=[ USER_SET ]
"""


@pytest.fixture(scope="module")
def olc():
    sys.path.insert(0, str(ROOT / "scripts" / "emulator"))
    spec = importlib.util.spec_from_file_location("os_layer_check", ROOT / "scripts/emulator/os_layer_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_first_boot_grants_are_read_from_the_image_file(olc):
    wanted = olc.default_grants()
    assert "android.permission.RECORD_AUDIO" in wanted and "android.permission.BODY_SENSORS_BACKGROUND" in wanted
    assert len(wanted) == len(set(wanted)) == 7


def test_grants_must_be_given_by_default_and_revocable(olc):
    perms = olc.runtime_permissions(DUMP)
    assert olc.grant_problems(perms, ["android.permission.BODY_SENSORS", "android.permission.RECORD_AUDIO"]) == []
    # Negative controls: not granted, fixed, granted by the user rather than the policy, not listed.
    assert olc.grant_problems(perms, ["android.permission.POST_NOTIFICATIONS"]) == ["android.permission.POST_NOTIFICATIONS: not granted"]
    assert olc.grant_problems(perms, ["android.permission.ACCESS_FINE_LOCATION"]) == ["android.permission.ACCESS_FINE_LOCATION: fixed, so not revocable"]
    assert olc.grant_problems(perms, ["android.permission.ACTIVITY_RECOGNITION"]) == [
        "android.permission.ACTIVITY_RECOGNITION: granted, but not by the default-permission policy"]
    assert olc.grant_problems(perms, ["android.permission.X"]) == ["android.permission.X: not requested or not listed"]


def test_a_privileged_permission_outside_the_allowlist_is_caught(olc):
    log = "11-30 PackageManager: Privileged permission android.permission.REBOOT for package care.ira.watch (/system/priv-app/IraWatch) not in privapp-permissions allowlist"
    assert len(olc.privapp_violations(log)) == 1
    assert olc.privapp_violations("11-30 something else about care.ira.watch") == []


def test_the_check_runs_on_pull_requests_that_change_the_os_layer():
    oc = (ROOT / ".github/workflows/os-checks.yml").read_text(encoding="utf-8")
    assert "uses: ./.github/workflows/os-layer.yml" in oc and '"os/**"' in oc
    wf = (ROOT / ".github/workflows/os-layer.yml").read_text(encoding="utf-8")
    # A test key only: IRA's release key is the owner's (D1b.c).
    assert "keytool -genkeypair" in wf and "IRA_WATCH_KEYSTORE" not in wf


def test_grants_that_did_not_apply_are_recorded_as_not_checked_never_as_passed():
    text = (ROOT / "scripts/emulator/os_layer_check.py").read_text(encoding="utf-8")
    body = text[text.index("    if problems:\n        # Not shown, and not failed either"):]
    # When the policy did not run, the result says not_checked with the problems, and no passed step is written.
    assert 'result["not_checked"]' in body and '"problems": problems' in body
    assert body.index('step("first_boot_grants_applied_and_revocable", True') > body.index("    else:")
