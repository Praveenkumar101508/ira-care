"""Task G: the Play release path (D-143). One version for both apps, the upload key only ever read from
secrets, the debug-signed fallback, Play's 64-bit rule, and the launch paperwork present and honest."""
from __future__ import annotations

import importlib.util
import json
import re
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
WORKFLOW = ROOT / ".github" / "workflows" / "release-bundles.yml"
LAUNCH = ROOT / "docs" / "launch"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "release" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


version = _load("version")
sign = _load("sign_expo_android")
bits = _load("check_64bit")


def test_version_file_is_valid_and_has_release_notes():
    assert version.check() == []
    assert version.code(version.read()) > 0


@pytest.mark.parametrize("v,code", [("0.2.0", 200), ("1.0.0", 10000), ("1.2.3", 10203), ("0.10.99", 1099)])
def test_version_code_goes_up_with_the_version(v, code):
    assert version.code(v) == code


def test_a_bad_version_is_refused(tmp_path):
    f = tmp_path / "VERSION"
    for bad in ("1.2", "v1.2.3", "1.2.300", ""):
        f.write_text(bad)
        with pytest.raises(ValueError):
            version.read(f)


def test_apply_expo_sets_version_code_and_https_server(tmp_path):
    app = tmp_path / "app.json"
    app.write_text(json.dumps({"expo": {"version": "0.1.0", "android": {"versionCode": 1}, "extra": {"careApiBaseUrl": "http://10.0.2.2:8000"}}}))
    version.apply_expo(app, "0.2.0", "https://care.example.org/")
    d = json.loads(app.read_text())["expo"]
    assert (d["version"], d["android"]["versionCode"], d["extra"]["careApiBaseUrl"]) == ("0.2.0", 200, "https://care.example.org")
    with pytest.raises(ValueError):
        version.apply_expo(app, "0.2.0", "http://care.example.org")


EXPO_GRADLE = """android {
    signingConfigs {
        debug {
            storeFile file('debug.keystore')
            storePassword 'android'
        }
    }
    buildTypes {
        debug {
            signingConfig signingConfigs.debug
        }
        release {
            // Caution! In production, you need to generate your own keystore file.
            signingConfig signingConfigs.debug
            minifyEnabled enableMinifyInReleaseBuilds
        }
    }
}
"""


def test_signing_patch_points_release_at_the_upload_key_and_leaves_debug_alone():
    out = sign.patch(EXPO_GRADLE)
    release = out[out.index("        release {", out.index("buildTypes")):]
    assert "signingConfig signingConfigs.release" in release
    debug = out[out.index("        debug {", out.index("buildTypes")):out.index("        release {", out.index("buildTypes"))]
    assert "signingConfig signingConfigs.debug" in debug
    assert sign.patch(out) == out  # applying twice changes nothing


def test_signing_patch_writes_variable_names_never_values():
    out = sign.patch(EXPO_GRADLE)
    added = out.replace(EXPO_GRADLE.split("signingConfigs {")[0], "")
    for name in ("IRA_UPLOAD_KEYSTORE", "IRA_UPLOAD_KEYSTORE_PASSWORD", "IRA_UPLOAD_KEY_ALIAS", "IRA_UPLOAD_KEY_PASSWORD"):
        assert f'System.getenv("{name}")' in added
    assert re.search(r"(storePassword|keyPassword|keyAlias)\s+['\"]", sign.RELEASE_CONFIG) is None


def test_without_the_key_the_build_file_is_untouched(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("IRA_UPLOAD_KEYSTORE", raising=False)
    f = tmp_path / "build.gradle"
    f.write_text(EXPO_GRADLE)
    assert sign.main([str(f)]) == 0
    assert f.read_text() == EXPO_GRADLE
    assert "debug-signed" in capsys.readouterr().out


def _aab(tmp_path, names):
    p = tmp_path / "a.aab"
    with zipfile.ZipFile(p, "w") as z:
        for n in names:
            z.writestr(n, b"x")
    return p


def test_64_bit_rule(tmp_path):
    assert bits.problems(["base/dex/classes.dex"]) == []
    assert bits.problems(["base/lib/arm64-v8a/a.so", "base/lib/armeabi-v7a/a.so", "base/lib/x86/b.so", "base/lib/x86_64/b.so"]) == []
    assert bits.problems(["base/lib/armeabi-v7a/a.so"]) == ["native code but no arm64-v8a libraries", "armeabi-v7a/a.so has no arm64-v8a build"]
    assert bits.problems(["base/lib/arm64-v8a/a.so", "base/lib/x86/c.so"]) == ["x86/c.so has no x86_64 build"]
    assert bits.main([str(_aab(tmp_path, ["base/lib/arm64-v8a/a.so"]))]) == 0
    assert bits.main([str(_aab(tmp_path, ["base/lib/armeabi-v7a/a.so"]))]) == 1


def test_the_workflow_is_manual_reads_secrets_only_from_secrets_and_never_echoes_them():
    wf = WORKFLOW.read_text(encoding="utf-8")
    assert re.search(r"^on:\n  workflow_dispatch:", wf, re.M), "run by hand only"
    for s in ("IRA_UPLOAD_KEYSTORE_BASE64", "IRA_UPLOAD_KEYSTORE_PASSWORD", "IRA_UPLOAD_KEY_ALIAS", "IRA_UPLOAD_KEY_PASSWORD"):
        assert f"secrets.{s}" in wf
    # No step prints a secret-bearing variable; the only key detail written out is the public fingerprint.
    for line in wf.splitlines():
        if re.search(r"\becho\b|\bprintf\b", line) and re.search(r"PASSWORD|KEY_B64|KEY_ALIAS", line):
            assert line.strip().startswith("printf '%s' \"$KEY_B64\" | base64 -d >"), line
    assert "-storepass:env" in wf, "the key store password goes to keytool through the environment, not argv"
    assert wf.count('rm -f "$RUNNER_TEMP/upload.jks"') == 2
    assert "iraDebugSignRelease" in wf and "DEBUG key (Play will refuse it)" in wf
    assert "check_64bit.py" in wf and "version.py --check" in wf
    for publisher in ("upload-google-play", "fastlane", "supply", "publishBundle", "publishReleaseBundle",
                      "IRA_PLAY_SERVICE_ACCOUNT_JSON", "androidpublisher"):
        assert publisher not in wf, f"the workflow never uploads to Play by itself: {publisher}"


def test_the_watch_reads_the_shared_version_and_debug_signs_only_when_asked():
    gradle = (ROOT / "watch" / "app" / "build.gradle.kts").read_text(encoding="utf-8")
    assert 'rootProject.file("../VERSION")' in gradle
    assert 'else if (project.hasProperty("iraDebugSignRelease")) signingConfig = signingConfigs.getByName("debug")' in gradle


def test_the_phone_declares_only_permissions_it_uses():
    android = json.loads((ROOT / "mobile" / "app.json").read_text(encoding="utf-8"))["expo"]["android"]
    assert "CALL_PHONE" not in android["permissions"]
    assert "android.permission.CALL_PHONE" in android.get("blockedPermissions", [])


def test_the_watch_says_why_for_every_permission_it_asks():
    hint = re.search(r'name="permission_hint">([^<]+)<', (ROOT / "watch" / "app" / "src" / "main" / "res" / "values" / "strings.xml").read_text(encoding="utf-8")).group(1)
    for why in ("Heart rate and movement", "microphone", "Notifications", "location"):
        assert why in hint, why


LAUNCH_FILES = ["RELEASE_NOTES.md", "PLAY_RELEASE.md", "PLAY_REQUIREMENTS.md", "PRIVACY_POLICY.md", "DATA_SAFETY.md",
                "HEALTH_DECLARATIONS.md", "STORE_LISTING.md", "FEATURES.md", "SERVER_HOSTING.md", "LAUNCH_ONE_PAGE.md"]


def test_the_launch_paperwork_is_all_there():
    assert [f for f in LAUNCH_FILES if not (LAUNCH / f).exists()] == []


def test_the_paperwork_never_claims_clinical_validation_and_marks_spo2_not_for_medical_use():
    for f in LAUNCH_FILES:
        text = " ".join((LAUNCH / f).read_text(encoding="utf-8").lower().split())
        for m in re.finditer(r"clinically validated", text):
            before = text[max(0, m.start() - 120):m.start()]
            assert re.search(r"\bnot\b|\bnever\b|\bno\b|\bnone\b|\"", before), f"{f}: '{text[m.start()-40:m.end()]}'"
    for f in ("PRIVACY_POLICY.md", "FEATURES.md", "STORE_LISTING.md", "HEALTH_DECLARATIONS.md"):
        text = " ".join((LAUNCH / f).read_text(encoding="utf-8").lower().split())
        assert "blood oxygen" not in text or "not for medical use" in text, f


def test_every_health_connect_permission_the_app_asks_for_is_justified():
    hc = (LAUNCH / "HEALTH_DECLARATIONS.md").read_text(encoding="utf-8")
    for p in ("READ_STEPS", "READ_HEART_RATE", "READ_RESTING_HEART_RATE", "READ_SLEEP", "READ_OXYGEN_SATURATION", "READ_EXERCISE"):
        assert f"`{p}`" in hc, p


def test_the_owner_steps_fit_on_one_page():
    page = (LAUNCH / "LAUNCH_ONE_PAGE.md").read_text(encoding="utf-8")
    assert len(page.splitlines()) <= 60
    assert len(re.findall(r"^\d+\. \*\*", page, re.M)) <= 10


def test_a_pilot_build_is_marked_in_the_app_config_and_other_builds_are_not(tmp_path):
    # D-144: a trial can run before the product is sold only if it is plainly marked as a trial.
    app = tmp_path / "app.json"
    app.write_text(json.dumps({"expo": {"name": "x", "extra": {"careApiBaseUrl": "http://10.0.2.2:8000"}}}))
    version.apply_expo(app, "0.2.0", "https://care.example.org", pilot=True)
    assert json.loads(app.read_text())["expo"]["extra"]["pilotBuild"] is True
    version.apply_expo(app, "0.2.0", "https://care.example.org")
    assert json.loads(app.read_text())["expo"]["extra"]["pilotBuild"] is False, "a release without --pilot clears it"
    checked_in = json.loads((ROOT / "mobile/app.json").read_text())
    assert checked_in["expo"]["extra"]["pilotBuild"] is False
    assert version.main(["--apply-expo", str(app), "--server", "https://care.example.org", "--pilot"]) == 0
    assert json.loads(app.read_text())["expo"]["extra"]["pilotBuild"] is True
