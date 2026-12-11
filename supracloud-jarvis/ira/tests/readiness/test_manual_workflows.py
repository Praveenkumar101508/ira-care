"""The emulator and iOS simulator workflows run when someone asks, or for the pull requests that need them.

Both are long (an emulator run is 20 to 40 runner minutes). They run by hand
(`workflow_dispatch`) or when called by native-checks.yml (`workflow_call`) and
nothing else: a push, schedule or any other trigger on them fails here.
native-checks.yml runs them only on pull requests that change the watch or phone
apps (a path filter); standard runners are free while the repository is public
(docs/evidence/COMPUTE_RESOURCES.md). Every action is pinned to a full commit,
and each job has a time limit.
"""
from __future__ import annotations

import copy
import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]
WORKFLOWS = ROOT / ".github" / "workflows"
# emulator.yml: 60 since round 9, when the extended journey's two ten-minute quiet-face waits took the
# run to about 50 minutes (run 45910155640 hit 45); 80 since the buttons group of December 2026 added
# about eight minutes and run 48217125002 was cut off at 60 after 73 steps, before the accessibility check.
# ios-simulator.yml: 150 since round 10: the build takes about 30 minutes and the authenticated
# journey's Maestro steps about 2 minutes each, and run 46071161313 was stopped at 90 with steps left.
# soak.yml: 355, just under the 6-hour job limit of a standard runner (5.5-hour soak).
# watch-device-test.yml: 340, up to 5 hours of service for the stand-in watch plus start-up, under 6 hours.
MANUAL = {"emulator.yml": 80, "ios-simulator.yml": 150, "phone-emulator.yml": 60, "soak.yml": 355, "deploy-guide.yml": 60,
          "dataset-provenance.yml": 30, "watch-device-test.yml": 340, "fall-umafall.yml": 40, "boot-animation.yml": 45,
          "os-layer.yml": 60,
          # judge-capacity.yml: 90, two model downloads (about 15 GB) and two load runs on a standard runner.
          "judge-capacity.yml": 90,
          # notification-trial.yml: 15, a handful of texts and a 90-second delivery check; off unless a repository variable says so.
          "notification-trial.yml": 15}
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")


def _load(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def triggers(doc: dict) -> set[str]:
    """The workflow's triggers. PyYAML reads the bare key `on` as True."""
    on = doc.get("on", doc.get(True))
    if isinstance(on, str):
        return {on}
    if isinstance(on, list):
        return set(on)
    return set((on or {}).keys())


def manual_only_problems(doc: dict) -> list[str]:
    problems = []
    t = triggers(doc)
    if not t <= {"workflow_dispatch", "workflow_call"} or "workflow_dispatch" not in t:
        problems.append(f"triggers must be exactly workflow_dispatch, found {sorted(t)}")
    for job_id, job in (doc.get("jobs") or {}).items():
        if not isinstance(job.get("timeout-minutes"), int):
            problems.append(f"{job_id}: no timeout-minutes")
        for step in job.get("steps") or []:
            uses = step.get("uses")
            if uses and not PINNED.match(uses):
                problems.append(f"{job_id}: action not pinned to a commit: {uses}")
    return problems


@pytest.mark.parametrize("name", sorted(MANUAL))
def test_workflow_is_manual_only_pinned_and_time_limited(name):
    assert manual_only_problems(_load(name)) == []


@pytest.mark.parametrize("name", sorted(MANUAL))
def test_job_time_limits(name):
    for job in _load(name)["jobs"].values():
        assert job["timeout-minutes"] <= MANUAL[name]


@pytest.mark.parametrize("extra", [
    {"push": {"branches": ["main"]}},
    {"pull_request": None},
    {"schedule": [{"cron": "0 3 * * *"}]},
    {"workflow_run": {"workflows": ["tests"]}},
])
def test_negative_control_any_other_trigger_is_refused(extra):
    doc = copy.deepcopy(_load("emulator.yml"))
    on = doc.get("on", doc.get(True))
    on.update(extra)
    assert any("triggers must be exactly workflow_dispatch" in p for p in manual_only_problems(doc))


def test_negative_control_unpinned_action_is_refused():
    doc = copy.deepcopy(_load("ios-simulator.yml"))
    doc["jobs"]["ios-simulator-build"]["steps"][0]["uses"] = "actions/checkout@v4"
    assert any("not pinned" in p for p in manual_only_problems(doc))


def test_negative_control_bare_push_string_trigger_is_refused():
    assert manual_only_problems({"on": "push", "jobs": {}}) != []
    assert manual_only_problems({True: ["workflow_dispatch", "push"], "jobs": {}}) != []


def test_ios_header_states_cost_and_manual_only():
    head = (WORKFLOWS / "ios-simulator.yml").read_text(encoding="utf-8").split("\nname:")[0]
    prose = " ".join(line.lstrip("# ").strip() for line in head.splitlines())
    assert "MANUAL ONLY" in prose
    assert "10 times the Linux rate" in prose
    assert "public" in prose
    assert "CODE_SIGNING_ALLOWED=NO" in (WORKFLOWS / "ios-simulator.yml").read_text(encoding="utf-8")


def test_emulator_enables_kvm_and_uploads_evidence():
    text = (WORKFLOWS / "emulator.yml").read_text(encoding="utf-8")
    assert 'KERNEL=="kvm", GROUP="kvm", MODE="0666"' in text
    assert "reactivecircus/android-emulator-runner@" in text
    assert "scripts/emulator/watch_smoke.py" in text
    assert "actions/upload-artifact@" in text
    assert (ROOT / "scripts" / "emulator" / "watch_smoke.py").exists()


# Runtime packages the demo backend needs (its worker scheduler imports them) that the test
# requirements leave out. Run 45753366726 failed because psutil was missing.
DEMO_RUNTIME_EXTRAS = ["psutil"]


def demo_backend_missing(step_run: str, test_requirements: str) -> list[str]:
    """Packages in DEMO_RUNTIME_EXTRAS that neither the test requirements nor the step install."""
    have = {line.split("==")[0].strip().lower() for line in test_requirements.splitlines()}
    return [p for p in DEMO_RUNTIME_EXTRAS
            if p not in have and f"grep -E '^{p}==' requirements.txt" not in step_run]


def _demo_step() -> str:
    steps = _load("emulator.yml")["jobs"]["wear-emulator"]["steps"]
    return next(s["run"] for s in steps if s.get("name", "").startswith("Start the demo backend"))


def test_demo_backend_installs_its_runtime_extras():
    reqs = (ROOT / "supracloud-jarvis" / "ira" / "requirements-test.txt").read_text(encoding="utf-8")
    assert demo_backend_missing(_demo_step(), reqs) == []
    pinned = (ROOT / "supracloud-jarvis" / "ira" / "requirements.txt").read_text(encoding="utf-8")
    assert all(re.search(rf"^{p}==\S+", pinned, re.M) for p in DEMO_RUNTIME_EXTRAS)


def test_negative_control_demo_backend_without_psutil_is_caught():
    step = _demo_step().replace("pip install -q \"$(grep -E '^psutil==' requirements.txt)\"", "")
    assert demo_backend_missing(step, "pytest==8.3.3\n") == ["psutil"]


def test_generated_native_folders_are_not_tracked():
    ignore = (ROOT / "mobile" / ".gitignore").read_text(encoding="utf-8")
    assert re.search(r"^/ios/$", ignore, re.M) and re.search(r"^/android/$", ignore, re.M)
    tracked = subprocess.run(["git", "ls-files", "--", "mobile/ios", "mobile/android"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.split()
    assert tracked == []


# scripts/simulator/**: the iOS simulator journeys (round 10), native-only like scripts/emulator/**.
NATIVE_PATHS = {"watch/**", "mobile/**", "scripts/emulator/**", "scripts/simulator/**", ".github/workflows/emulator.yml",
                ".github/workflows/ios-simulator.yml", ".github/workflows/native-checks.yml",
                ".github/workflows/phone-emulator.yml"}
NATIVE_WORKFLOWS = {"./.github/workflows/emulator.yml", "./.github/workflows/ios-simulator.yml",
                    "./.github/workflows/phone-emulator.yml"}


def native_checks_problems(doc: dict) -> list[str]:
    problems = []
    on = doc.get("on", doc.get(True)) or {}
    if set(on) != {"pull_request"}:
        problems.append(f"native-checks must run on pull_request only, found {sorted(on)}")
    paths = set(((on.get("pull_request") or {}) if isinstance(on, dict) else {}).get("paths") or [])
    if not paths or not paths <= NATIVE_PATHS:
        problems.append(f"native-checks needs a path filter limited to the native apps, found {sorted(paths)}")
    called = {job.get("uses") for job in (doc.get("jobs") or {}).values()}
    if called != NATIVE_WORKFLOWS:
        problems.append(f"native-checks must call exactly the native workflows, found {sorted(map(str, called))}")
    return problems


def test_native_checks_runs_only_for_native_changes():
    assert native_checks_problems(_load("native-checks.yml")) == []


@pytest.mark.parametrize("mutate", [
    lambda on: on["pull_request"].pop("paths"),
    lambda on: on["pull_request"]["paths"].append("**"),
    lambda on: on.update({"push": {"branches": ["main"]}}),
])
def test_negative_control_native_checks_widened_is_refused(mutate):
    doc = copy.deepcopy(_load("native-checks.yml"))
    mutate(doc.get("on", doc.get(True)))
    assert native_checks_problems(doc) != []


DEPLOYMENT_PATHS = {"deploy/**", "docs/DEPLOY.md", "scripts/legal/dataset_provenance.py",
                    ".github/workflows/deploy-guide.yml", ".github/workflows/dataset-provenance.yml",
                    ".github/workflows/deployment-checks.yml"}
DEPLOYMENT_WORKFLOWS = {"./.github/workflows/deploy-guide.yml", "./.github/workflows/dataset-provenance.yml"}


def deployment_checks_problems(doc: dict) -> list[str]:
    """deployment-checks.yml: on pull requests only, path-filtered to the deployment and the provenance
    script, calling exactly the deployment guide and the dataset provenance workflows (G4.a, F1.g)."""
    problems = []
    on = doc.get("on", doc.get(True)) or {}
    if set(on) != {"pull_request"}:
        problems.append(f"deployment-checks must run on pull_request only, found {sorted(on)}")
    paths = set(((on.get("pull_request") or {}) if isinstance(on, dict) else {}).get("paths") or [])
    if not paths or not paths <= DEPLOYMENT_PATHS:
        problems.append(f"deployment-checks needs a path filter limited to the deployment, found {sorted(paths)}")
    called = {job.get("uses") for job in (doc.get("jobs") or {}).values()}
    if called != DEPLOYMENT_WORKFLOWS:
        problems.append(f"deployment-checks must call exactly the deployment workflows, found {sorted(map(str, called))}")
    return problems


def test_deployment_checks_runs_only_for_deployment_changes():
    assert deployment_checks_problems(_load("deployment-checks.yml")) == []


@pytest.mark.parametrize("mutate", [
    lambda on: on["pull_request"].pop("paths"),
    lambda on: on["pull_request"]["paths"].append("**"),
    lambda on: on.update({"schedule": [{"cron": "0 3 * * *"}]}),
])
def test_negative_control_deployment_checks_widened_is_refused(mutate):
    doc = copy.deepcopy(_load("deployment-checks.yml"))
    mutate(doc.get("on", doc.get(True)))
    assert deployment_checks_problems(doc) != []


AI_PATHS = {"scripts/eval/fall_umafall_eval.py", ".github/workflows/fall-umafall.yml", ".github/workflows/ai-checks.yml",
            "scripts/eval/fall_v4_gate.py", "scripts/training/fall_v4_train.py",
            "supracloud-jarvis/ira/care/emergency_judge.py", "scripts/eval/conversation_load.py",
            ".github/workflows/judge-capacity.yml"}


def ai_checks_problems(doc: dict) -> list[str]:
    """ai-checks.yml: on pull requests only, path-filtered to the evaluation, calling exactly the
    UMAFall fall evaluation."""
    problems = []
    on = doc.get("on", doc.get(True)) or {}
    if set(on) != {"pull_request"}:
        problems.append(f"ai-checks must run on pull_request only, found {sorted(on)}")
    paths = set(((on.get("pull_request") or {}) if isinstance(on, dict) else {}).get("paths") or [])
    if not paths or not paths <= AI_PATHS:
        problems.append(f"ai-checks needs a path filter limited to the evaluation, found {sorted(paths)}")
    called = {job.get("uses") for job in (doc.get("jobs") or {}).values()}
    if called != {"./.github/workflows/fall-umafall.yml", "./.github/workflows/judge-capacity.yml"}:
        problems.append(f"ai-checks must call exactly the UMAFall evaluation and the judge capacity run, found {sorted(map(str, called))}")
    return problems


def test_ai_checks_runs_only_for_evaluation_changes():
    assert ai_checks_problems(_load("ai-checks.yml")) == []


@pytest.mark.parametrize("mutate", [
    lambda on: on["pull_request"].pop("paths"),
    lambda on: on["pull_request"]["paths"].append("**"),
    lambda on: on.update({"schedule": [{"cron": "0 3 * * *"}]}),
])
def test_negative_control_ai_checks_widened_is_refused(mutate):
    doc = copy.deepcopy(_load("ai-checks.yml"))
    mutate(doc.get("on", doc.get(True)))
    assert ai_checks_problems(doc) != []


OS_PATHS = {"os/**", "scripts/emulator/boot_animation_check.py", ".github/workflows/boot-animation.yml",
            ".github/workflows/os-checks.yml", "scripts/emulator/os_layer_check.py", ".github/workflows/os-layer.yml",
            # The privileged-app check (E2.b) reads the app's merged manifest, so a manifest change re-runs it.
            "watch/app/src/main/AndroidManifest.xml", "watch/app/src/aosp/**"}


def os_checks_problems(doc: dict) -> list[str]:
    """os-checks.yml: on pull requests only, path-filtered to the OS sources, calling exactly the
    boot animation workflow (E2.f) and the privileged-app and first-boot grant workflow (E2.b, E2.c)."""
    problems = []
    on = doc.get("on", doc.get(True)) or {}
    if set(on) != {"pull_request"}:
        problems.append(f"os-checks must run on pull_request only, found {sorted(on)}")
    paths = set(((on.get("pull_request") or {}) if isinstance(on, dict) else {}).get("paths") or [])
    if not paths or not paths <= OS_PATHS:
        problems.append(f"os-checks needs a path filter limited to the OS sources, found {sorted(paths)}")
    called = {job.get("uses") for job in (doc.get("jobs") or {}).values()}
    if called != {"./.github/workflows/boot-animation.yml", "./.github/workflows/os-layer.yml"}:
        problems.append(f"os-checks must call exactly the two OS workflows, found {sorted(map(str, called))}")
    return problems


def test_os_checks_runs_only_for_os_changes():
    assert os_checks_problems(_load("os-checks.yml")) == []


@pytest.mark.parametrize("mutate", [
    lambda on: on["pull_request"].pop("paths"),
    lambda on: on["pull_request"]["paths"].append("**"),
    lambda on: on.update({"push": {"branches": ["main"]}}),
])
def test_negative_control_os_checks_widened_is_refused(mutate):
    doc = copy.deepcopy(_load("os-checks.yml"))
    mutate(doc.get("on", doc.get(True)))
    assert os_checks_problems(doc) != []


def _smoke_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("watch_smoke", ROOT / "scripts" / "emulator" / "watch_smoke.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_smoke_failure_reports_what_is_on_screen():
    smoke = _smoke_module()
    xml = ('<hierarchy><node text="Pair this watch" content-desc="" package="care.ira.watch.debug"/>'
           '<node text="" content-desc="Allow" package="com.google.android.permissioncontroller"/>'
           '<node text="Pair this watch" package="care.ira.watch.debug"/></hierarchy>')
    assert smoke.visible_text(smoke.parse_nodes(xml)) == ["Pair this watch", "Allow"]
    # Negative control: an empty dump (uiautomator failed) shows nothing, rather than raising.
    assert smoke.visible_text(smoke.parse_nodes("")) == []
    assert "self.diagnose(" in (ROOT / "scripts" / "emulator" / "watch_smoke.py").read_text(encoding="utf-8")


def test_smoke_reports_the_emulator_unplugged():
    # Wear OS puts its charging clock over every app while the emulator reports a charger.
    script = (ROOT / "scripts" / "emulator" / "watch_smoke.py").read_text(encoding="utf-8")
    assert "dumpsys battery unplug" in script and "wait_for_app_screen(" in script


def test_smoke_taps_the_button_not_its_label():
    smoke = _smoke_module()
    xml = ('<hierarchy><node class="android.view.View" clickable="true" bounds="[0,0][454,454]"/>'
           '<node class="android.view.View" clickable="true" enabled="true" bounds="[150,300][300,360]"/>'
           '<node text="Pair" clickable="false" bounds="[200,315][250,345]"/></hierarchy>')
    label = smoke.find(smoke.parse_nodes(xml), text="Pair")
    # The innermost clickable node around the label is the button, not the full-screen container.
    assert smoke.clickable_ancestor(xml, label)["bounds"] == "[150,300][300,360]"
    # Negative control: no label, nothing to tap.
    assert smoke.clickable_ancestor(xml, None) is None


def test_smoke_fails_when_the_app_crashed_on_the_way():
    smoke = _smoke_module()
    # The crash from run 45760714043, as the crash buffer prints it.
    log = ("11-26 05:22:33.830  3802  3802 E AndroidRuntime: FATAL EXCEPTION: main\n"
           "11-26 05:22:33.830  3802  3802 E AndroidRuntime: Process: care.ira.watch.debug, PID: 3802\n"
           "11-26 05:22:33.834  3802  3802 E AndroidRuntime: Caused by: java.lang.SecurityException: Starting FGS\n")
    assert smoke.app_crashes(log, "care.ira.watch.debug") == [
        "11-26 05:22:33.830  3802  3802 E AndroidRuntime: Process: care.ira.watch.debug, PID: 3802"]
    # Negative controls: another app's crash, and an empty buffer, are not this app's.
    other = log.replace("care.ira.watch.debug", "com.google.android.wearable.sysui")
    assert smoke.app_crashes(other, "care.ira.watch.debug") == []
    assert smoke.app_crashes("", "care.ira.watch.debug") == []
    assert '"no_app_crash"' in (ROOT / "scripts" / "emulator" / "watch_smoke.py").read_text(encoding="utf-8")


def test_smoke_brings_the_app_back_when_the_watch_face_covers_it(tmp_path):
    smoke = _smoke_module()

    class Args:
        out, adb, serial, package = str(tmp_path), "adb", "emulator-5554", "care.ira.watch.debug"

    s = smoke.Smoke(Args())
    calls = []
    screens = iter(["face", "face", "app"])
    state = {"screen": "face"}

    def fake_adb(*args, **kw):
        calls.append(args)
        if args[:2] == ("shell", "dumpsys"):
            return f"  mCurrentFocus=Window{{1 u0 {'care.ira.watch.debug' if state['screen'] == 'app' else 'com.google.android.wearable.sysui'}/X}}"
        if args[:3] == ("shell", "am", "start"):
            state["screen"] = next(screens)
        return ""

    s.adb = fake_adb
    s.wait_for = lambda timeout, **kw: {"text": "Pair this watch"} if state["screen"] == "app" else None
    assert s.wait_for_app_screen(600, text="Pair this watch") == {"text": "Pair this watch"}
    assert sum(1 for c in calls if c[:3] == ("shell", "am", "start")) == 3

    # Negative control: a screen that never comes back stops after max_relaunch, returning None.
    state["screen"] = "face"
    screens = iter(["face"] * 10)
    calls.clear()
    s.wait_for = lambda timeout, **kw: None
    import time as _t
    real = _t.time
    clock = [real()]
    smoke.time.time = lambda: clock.__setitem__(0, clock[0] + 40) or clock[0]
    try:
        assert s.wait_for_app_screen(600, max_relaunch=2, text="Pair this watch") is None
    finally:
        smoke.time.time = real
    assert sum(1 for c in calls if c[:3] == ("shell", "am", "start")) == 2


def test_phone_smoke_checks_the_sign_in_screen():
    import importlib.util
    spec = importlib.util.spec_from_file_location("phone_smoke", ROOT / "scripts" / "emulator" / "phone_smoke.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    screen = [{"text": mod.SIGN_IN_TEXT}, {"text": "", "content-desc": "Username", "class": "android.widget.EditText"},
              {"text": "", "content-desc": "Password", "class": "android.widget.EditText"}, {"text": "Sign in"}]
    assert mod.sign_in_screen_problems(screen) == []
    # Negative controls: a blank screen and a screen without the button are refused.
    assert mod.sign_in_screen_problems([]) == ["no sign-in explanation", "no Username field", "no Password field",
                                               "no Sign in button"]
    assert mod.sign_in_screen_problems(screen[:3]) == ["no Sign in button"]
    # The text the smoke waits for is the one the app shows.
    login = (ROOT / "mobile" / "src" / "screens" / "LoginScreen.tsx").read_text(encoding="utf-8")
    assert mod.SIGN_IN_TEXT in login


def test_smoke_retries_no_connection_but_not_a_refused_code():
    smoke = _smoke_module()
    script = (ROOT / "scripts" / "emulator" / "watch_smoke.py").read_text(encoding="utf-8")
    assert 1 <= smoke.NO_CONNECTION_RETRIES <= 3
    # A refused code ends the step at once: retrying it would hide a server or pairing defect.
    refused = script.index('find(nodes, text="That code was not recognised.")')
    assert script[refused:refused + 120].count("gone = False") == 1
    assert "no_connection_retries >= NO_CONNECTION_RETRIES" in script


def test_phone_smoke_answers_another_apps_not_responding_dialog():
    import importlib.util
    spec = importlib.util.spec_from_file_location("phone_smoke2", ROOT / "scripts" / "emulator" / "phone_smoke.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    launcher = [{"text": "Pixel Launcher isn't responding"}, {"text": "Close app"}, {"text": "Wait"}]
    assert mod.foreign_anr(launcher) == "Pixel Launcher isn't responding"
    # Negative controls: our own app hanging is not waved through, and a normal screen has no dialog.
    assert mod.foreign_anr([{"text": "IRA CARE isn't responding"}]) is None
    assert mod.foreign_anr([{"text": mod.SIGN_IN_TEXT}]) is None
    assert 1 <= mod.MAX_RECOVERIES <= 3
    # The first recovery waits; a launcher still hung after that is closed (it is never our app).
    assert mod.anr_answer(1) == "Wait"
    assert [mod.anr_answer(n) for n in (2, 3)] == ["Close app", "Close app"]


def test_the_deployment_guide_also_runs_with_the_conversation_models():
    """Round 13: the guide followed with the model chain, and talk turns through the deployed code and model."""
    jobs = _load("deploy-guide.yml")["jobs"]
    model = jobs["deploy-guide-model"]
    text = "\n".join(s.get("run", "") for s in model["steps"])
    assert "compose.nomodel.yml" not in text and "ollama-pull" in text
    assert "deployed_model_turns.py" in text and "IRA_CARE_EMERGENCY_JUDGE=shadow" in text
    assert (ROOT / "scripts" / "ops" / "deployed_model_turns.py").exists()


HARDWARE_PATHS = {"hardware/**", "watch/app/src/main/assets/fall_model.tflite",
                  "watch/app/src/main/assets/fall_model.json", ".github/workflows/hardware-checks.yml"}


def hardware_checks_problems(doc: dict) -> list[str]:
    """hardware-checks.yml: on pull requests only, path-filtered to the bench prototype and the model
    it ports, every action pinned to a commit, every job time-limited."""
    problems = []
    on = doc.get("on", doc.get(True)) or {}
    if set(on) != {"pull_request"}:
        problems.append(f"hardware-checks must run on pull_request only, found {sorted(on)}")
    paths = set(((on.get("pull_request") or {}) if isinstance(on, dict) else {}).get("paths") or [])
    if not paths or not paths <= HARDWARE_PATHS:
        problems.append(f"hardware-checks needs a path filter limited to the hardware sources, found {sorted(paths)}")
    for name, job in (doc.get("jobs") or {}).items():
        if not job.get("timeout-minutes"):
            problems.append(f"job {name} has no time limit")
        for step in job.get("steps") or []:
            uses = step.get("uses")
            if uses and not re.search(r"@[0-9a-f]{40}$", uses):
                problems.append(f"job {name}: action not pinned to a commit: {uses}")
    return problems


def test_hardware_checks_runs_only_for_hardware_changes():
    assert hardware_checks_problems(_load("hardware-checks.yml")) == []


@pytest.mark.parametrize("mutate", [
    lambda doc: doc["on"].pop("pull_request") and doc["on"].update({"push": None}),
    lambda doc: doc["on"]["pull_request"]["paths"].append("**"),
    lambda doc: doc["jobs"]["host-tests"]["steps"][0].update({"uses": "actions/checkout@v4"}),
    lambda doc: doc["jobs"]["host-tests"].pop("timeout-minutes"),
])
def test_negative_control_hardware_checks_widened_is_refused(mutate):
    doc = copy.deepcopy(_load("hardware-checks.yml"))
    if "on" not in doc:
        doc["on"] = doc.pop(True)
    mutate(doc)
    assert hardware_checks_problems(doc) != []
