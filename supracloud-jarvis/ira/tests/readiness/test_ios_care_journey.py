"""The iOS care journey's pure parts (scripts/simulator/ios_care_journey.py): Maestro's screen tree
turned into the node form the shared Android checks read, and the flows it writes. Nothing here
runs Maestro or a simulator."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]


@pytest.fixture(scope="module")
def j():
    sys.path.insert(0, str(ROOT / "scripts" / "emulator"))
    spec = importlib.util.spec_from_file_location("ios_care_journey_under_test", ROOT / "scripts" / "simulator" / "ios_care_journey.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# A Maestro `hierarchy` answer for an iOS screen, cut down: a tree of attribute maps.
TREE = {"attributes": {}, "children": [
    {"attributes": {"resource-id": "tab-home", "accessibilityText": "Home", "selected": "true"}, "children": []},
    {"attributes": {"resource-id": "card-person", "accessibilityText": "", "text": ""}, "children": [
        {"attributes": {"text": "Praveen", "accessibilityText": ""}, "children": []}]},
    {"attributes": {"resource-id": "mode-dark", "accessibilityText": "Dark", "selected": "false"}, "children": []},
    {"attributes": {"text": "Cannot reach the care server. Alerts may be out of date."}, "children": []},
    {"attributes": {"bounds": "[0,0][10,10]"}, "children": []},
]}


def test_the_tree_becomes_nodes_the_shared_checks_read(j):
    from adbkit import find_id, has_text, is_selected, offline_problems
    nodes = j.nodes_from_hierarchy(TREE)
    assert find_id(nodes, "tab-home") is not None and find_id(nodes, "card-person") is not None
    assert has_text(nodes, "Praveen")
    assert is_selected(find_id(nodes, "tab-home")) and not is_selected(find_id(nodes, "mode-dark"))
    assert offline_problems(nodes) == []
    assert all(n["text"] or n["content-desc"] or n["resource-id"] for n in nodes), "empty nodes are dropped"
    assert find_id(j.nodes_from_hierarchy({}), "tab-home") is None


def test_a_label_stands_in_for_missing_text(j):
    nodes = j.nodes_from_hierarchy({"attributes": {"resource-id": "x", "accessibilityText": "Sign in"}})
    assert nodes[0]["text"] == "Sign in"


def test_flows_are_valid_yaml_with_the_app_id_and_quoted_text(j):
    text = j.flow([{"launch": True}, {"tap": "advanced"}, {"type": ["password", 'a"b: c#d']},
                   {"scroll_to": "sign-out"}, {"tap_text": "Back"}, {"stop": True}])
    header, body = text.split("---\n")
    assert yaml.safe_load(header) == {"appId": "care.ira.family"}
    cmds = yaml.safe_load(body)
    assert cmds[0] == {"launchApp": {"stopApp": False}}
    assert {"tapOn": {"id": "advanced"}} in cmds
    assert {"inputText": 'a"b: c#d'} in cmds, "awkward characters survive quoting"
    # the keyboard is dismissed on the heading, never with hideKeyboard (run 46053932767)
    assert "hideKeyboard" not in cmds and {"pressKey": "Enter"} in cmds
    # a field is cleared before typing, so the server field's default address is replaced (run 46057616511)
    i = cmds.index({"inputText": 'a"b: c#d'})
    # ...after the field has focus: the focus animation ends before anything is cleared or typed (run 46231370925)
    assert cmds[i - 1] == {"eraseText": 80} and cmds[i - 2] == {"waitForAnimationToEnd": {"timeout": 5000}}
    assert cmds[i - 3] == {"tapOn": {"id": "password"}}
    assert {"scrollUntilVisible": {"element": {"id": "sign-out"}, "direction": "DOWN", "timeout": 15000}} in cmds
    assert cmds[-1] == "stopApp"
    # every tap and every typed field is scrolled into view first (run 46032445452)
    i = cmds.index({"tapOn": {"id": "advanced"}})
    assert cmds[i - 1] == {"scrollUntilVisible": {"element": {"id": "advanced"}, "direction": "DOWN", "timeout": 10000,
                                         "visibilityPercentage": 50, "centerElement": True, "optional": True}}
    up = yaml.safe_load(j.flow([{"tap": "sign-in", "up": True}]).split("---\n")[1])
    assert up[0]["scrollUntilVisible"]["direction"] == "UP" and up[1] == {"tapOn": {"id": "sign-in"}}


def test_a_system_sheet_is_answered_only_when_it_is_there(j):
    # iOS's "Save Password?" sheet covered the app after sign-in (run 46093555159).
    cmds = yaml.safe_load(j.flow([{"dismiss_text": "Not Now"}]).split("---\n")[1])
    assert cmds == [{"tapOn": {"text": "Not Now", "optional": True}}]


def test_the_password_sheet_is_answered_until_it_is_gone_and_never_when_absent(j, monkeypatch):
    monkeypatch.setattr(j.time, "sleep", lambda s: None)
    sheet = [{"text": "Save Password?", "content-desc": "", "resource-id": ""}, {"text": "Not Now", "content-desc": "", "resource-id": ""}]
    home = [{"text": "Home", "content-desc": "", "resource-id": "tab-home"}]

    def journey(screens):
        jr = object.__new__(j.Journey)
        jr.ran = []
        jr.nodes = lambda: screens.pop(0) if screens else home
        jr.run = lambda steps: jr.ran.append(steps) or True
        return jr

    jr = journey([sheet, home])   # up when read, gone after one "Not Now"
    assert jr.answer_password_sheet() == home and jr.ran == [[{"dismiss_text": "Not Now"}]]
    jr = journey([sheet, sheet, sheet, sheet])   # never goes: three tries, then the screen is returned as it is
    assert jr.answer_password_sheet() == sheet and len(jr.ran) == 3
    jr = journey([home])   # no sheet: nothing tapped
    assert jr.answer_password_sheet() == home and jr.ran == []


def test_typing_one_keystroke_at_a_time_types_every_character(j):
    cmds = yaml.safe_load(j.flow([{"type": ["username", "ab@c"], "slow": True}]).split("---\n")[1])
    assert [c["inputText"] for c in cmds if "inputText" in c] == ["a", "b", "@", "c"]


def test_an_unknown_step_is_refused(j):
    with pytest.raises(ValueError):
        j.flow([{"swipe": "left"}])


def test_a_password_left_as_the_placeholder_is_noticed(j):
    # Run 46142872577: the carer's username was typed, the password field still read "Password".
    assert j.password_missing({"resource-id": "password", "text": "Password"})
    assert j.password_missing({"resource-id": "password", "text": ""})
    assert j.password_missing(None)
    assert not j.password_missing({"resource-id": "password", "text": "••••••••••••••••••••"})


def _sign_in_journey(j, screens):
    """A Journey whose screen reads come from `screens` (the last one repeats) and whose flows are recorded."""
    from types import SimpleNamespace
    jr = object.__new__(j.Journey)
    jr.a = SimpleNamespace(ui_timeout=0, type_server=False)
    jr.server = SimpleNamespace(creds={"workspace_id": "w1"})
    jr.ran, jr.steps_seen = [], []
    jr.nodes = lambda: screens.pop(0) if len(screens) > 1 else screens[0]
    jr.wait_for = lambda check, seconds, nodes=None: nodes if nodes is not None else jr.nodes()
    jr.run = lambda steps: jr.ran.append(steps) or True
    jr.shot = lambda name: name
    jr.step = lambda name, ok, t0, **kw: jr.steps_seen.append((name, ok)) or ok
    return jr


LOGIN = {"email": "sravani@example.com", "password": "not-a-real-password"}


def _sign_in_screen(password_text):
    return [{"resource-id": "sign-in", "text": "Sign in"}, {"resource-id": "username", "text": LOGIN["email"]},
            {"resource-id": "password", "text": password_text}]


HOME = [{"resource-id": "tab-home", "text": "Home"}]


def test_a_sign_in_tap_that_did_not_take_is_tried_once_more_with_both_fields_typed_key_by_key(j):
    # Run 46150368809: both fields filled, the tap did not take. Run 48483132933: both fields showed their
    # text but the app sent no sign-in, so both are typed again one key at a time before the second tap.
    filled = _sign_in_screen("•" * 20)
    jr = _sign_in_journey(j, [filled] * 3 + [HOME])   # the form, both fields typed, still the form, home
    assert jr.sign_in(LOGIN, "family") is True
    assert len(jr.ran) == 3, "typed both fields, first tap, then the retry"
    retry = jr.ran[-1]
    assert retry[:3] == [{"type": ["username", LOGIN["email"]], "slow": True},
                         {"type": ["password", LOGIN["password"]], "slow": True},
                         {"tap": "sign-in", "up": True}]
    assert retry[-2:] == [{"wait_visible": "tab-home", "seconds": 0}, j.PASSWORD_SHEET], "the retry waits for home, then the sheet"


def test_the_sign_in_buttons_enabled_state_is_read_from_the_hierarchy(j):
    tree = {"attributes": {}, "children": [
        {"attributes": {"resource-id": "sign-in", "text": "Sign in", "enabled": False}, "children": []},
        {"attributes": {"resource-id": "open-join", "text": "I have an invitation link"}, "children": []}]}
    nodes = j.nodes_from_hierarchy(tree)
    assert j.find_id(nodes, "sign-in")["enabled"] == "false" and j.find_id(nodes, "open-join")["enabled"] == "true"


def test_a_password_that_did_not_land_is_typed_again_before_sign_in(j):
    # Runs 46142872577 and 46619199250: the password field still read "Password" after typing.
    empty, filled = _sign_in_screen("Password"), _sign_in_screen("•" * 20)
    jr = _sign_in_journey(j, [filled, empty, filled, HOME])   # the form, both typed (password missing), password again, home
    assert jr.sign_in(LOGIN, "family") is True
    typed = [s for steps in jr.ran for s in steps if s.get("type", [None])[0] == "password"]
    assert typed == [{"type": ["password", LOGIN["password"]], "slow": False},
                     {"type": ["password", LOGIN["password"]], "slow": True}]
    first_tap = next(i for i, steps in enumerate(jr.ran) if {"tap": "sign-in", "up": True} in steps)
    assert first_tap > max(i for i, steps in enumerate(jr.ran) if any(s.get("type", [None])[0] == "password" for s in steps))


def test_a_password_that_never_lands_fails_without_signing_in(j):
    empty = _sign_in_screen("Password")
    jr = _sign_in_journey(j, [_sign_in_screen("Password")] * 2 + [empty])
    assert jr.sign_in(LOGIN, "family") is False and jr.steps_seen[-1] == ("family_signed_in", False)
    assert not any({"tap": "sign-in", "up": True} in steps for steps in jr.ran)


def test_a_sign_in_that_never_takes_still_fails(j):
    stuck = _sign_in_screen("•" * 20)
    jr = _sign_in_journey(j, [stuck])
    assert jr.sign_in(LOGIN, "family") is False and jr.steps_seen[-1] == ("family_signed_in", False)


def _tapper(j, screens, monkeypatch):
    """A journey object with the simulator replaced: each tap moves to the next screen in `screens`."""
    obj = object.__new__(j.Journey)
    obj.MIN_TAB_WAIT = 0.0
    state = {"screen": [], "taps": 0}

    def run(steps):
        state["screen"] = screens[min(state["taps"], len(screens) - 1)]
        state["taps"] += 1
        return True
    obj.run = run
    obj.nodes = lambda: state["screen"]
    monkeypatch.setattr(j.time, "sleep", lambda s: None)
    return obj, state


def test_a_tab_tap_the_app_ignored_is_tapped_again_and_recorded(j, monkeypatch):
    status = [{"resource-id": "tab-plan"}]
    plan = [{"resource-id": "medication-card"}]
    obj, state = _tapper(j, [status, plan], monkeypatch)
    nodes, taps = obj.tap_until("tab-plan", lambda n: j.find_id(n, "medication-card") is not None, 3.0)
    assert j.find_id(nodes, "medication-card") is not None
    assert taps == [{"flow_ok": True, "shown": False}, {"flow_ok": True, "shown": True}] and state["taps"] == 2


def test_a_tap_that_used_up_the_whole_budget_is_still_made_a_second_time(j, monkeypatch):
    # Run 48457546460: one slow Maestro tap outlasted the deadline, and the ignored tap was never repeated.
    status = [{"resource-id": "tab-plan"}]
    plan = [{"resource-id": "medication-card"}]
    obj, state = _tapper(j, [status, plan], monkeypatch)
    nodes, taps = obj.tap_until("tab-plan", lambda n: j.find_id(n, "medication-card") is not None, 0.0)
    assert j.find_id(nodes, "medication-card") is not None and state["taps"] == 2
    assert j.Journey.MIN_TAB_WAIT >= 10


def test_negative_control_a_screen_that_never_comes_still_fails_after_three_taps(j, monkeypatch):
    obj, state = _tapper(j, [[{"resource-id": "tab-plan"}]], monkeypatch)
    nodes, taps = obj.tap_until("tab-plan", lambda n: j.find_id(n, "medication-card") is not None, 0.3)
    assert j.find_id(nodes, "medication-card") is None and len(taps) <= obj.TAB_TAPS and not any(t["shown"] for t in taps)
    # plan_problems still reports the missing card: the step fails as it did before.
    assert j.plan_problems(nodes, [{"name": "the morning tablets", "dose": "one", "times": ["08:00"]}], None)


def test_the_acknowledgement_tap_is_retried_only_while_the_button_is_there_and_counted():
    text = (ROOT / "scripts/simulator/ios_care_journey.py").read_text(encoding="utf-8")
    body = text[text.index("ack_taps = 0"):text.index('self.step("acknowledged_in_app"')]
    assert "for _ in range(3):" in body
    assert 'if ack_taps and find_id(self.nodes(), "home-on-my-way") is None:' in body
    # Passing still needs the server to say the alert is acknowledged; the taps are in the step.
    tail = text[text.index('self.step("acknowledged_in_app"'):][:300]
    assert 'acknowledged.get("status") == "acknowledged"' in tail and "taps=ack_taps" in tail


def test_a_screen_read_that_hangs_is_an_empty_screen_not_a_crash(j, monkeypatch):
    obj = object.__new__(j.Journey)

    def hang(*args, **kw):
        raise j.subprocess.TimeoutExpired(["maestro", "hierarchy"], 120)
    obj.maestro = hang
    assert obj.nodes() == []


def test_a_failed_sign_in_reports_the_servers_sign_in_requests_without_secrets(j):
    log = "\n".join([
        'INFO:     127.0.0.1:50110 - "GET /health HTTP/1.1" 200 OK',
        'INFO:     127.0.0.1:50111 - "POST /auth/cloud/login HTTP/1.1" 404 Not Found',
        'INFO:     127.0.0.1:50111 - "POST /auth/token?username=x&password=y HTTP/1.1" 429 Too Many Requests',
        'INFO:     127.0.0.1:50112 - "GET /api/v1/care/people HTTP/1.1" 200 OK',
    ])
    seen = j.auth_requests(log)
    assert seen == ["POST /auth/cloud/login 404", "POST /auth/token 429"]
    assert not any("password" in s or "?" in s for s in seen)
    assert j.auth_requests("") == []
    many = "\n".join(f'"POST /auth/token HTTP/1.1" {200 + i}' for i in range(10))
    assert len(j.auth_requests(many)) == 6


def _driver_journey(j, codes):
    from types import SimpleNamespace
    jr = object.__new__(j.Journey)
    jr.a = SimpleNamespace(maestro="maestro", udid="U1")
    jr.calls = []

    def fake_run(cmd, **kw):
        jr.calls.append(cmd)
        code = codes.pop(0)
        if code is None:
            raise j.subprocess.TimeoutExpired(cmd, 1)
        return SimpleNamespace(returncode=code, stdout="", stderr="")
    return jr, fake_run


def test_the_driver_is_installed_once_and_again_only_after_a_failed_command(j, monkeypatch):
    # Run 48506189391: every Maestro command reinstalled the iOS driver (4370 s journey, 87 s for one launch).
    jr, fake = _driver_journey(j, [0, 0, 1, 0, None, 0])
    monkeypatch.setattr(j.subprocess, "run", fake)
    jr.maestro("test", "a.yaml")
    jr.maestro("hierarchy")
    jr.maestro("test", "b.yaml")          # fails
    jr.maestro("hierarchy")               # so this one reinstalls
    with pytest.raises(j.subprocess.TimeoutExpired):
        jr.maestro("hierarchy")           # hangs
    jr.maestro("test", "c.yaml")          # so this one reinstalls
    kept = ["--no-reinstall-driver" in c for c in jr.calls]
    assert kept == [False, True, True, False, True, False]
    # The flag goes after the command, and the flow file stays last.
    assert jr.calls[2] == ["maestro", "--device", "U1", "test", "--no-reinstall-driver", "b.yaml"]
    assert jr.maestro_calls == 6


def test_each_step_records_how_much_of_it_was_maestro(j, monkeypatch):
    jr, fake = _driver_journey(j, [0, 0, 0])
    monkeypatch.setattr(j.subprocess, "run", fake)
    jr.steps = []
    jr.maestro("test", "a.yaml")
    jr.maestro("hierarchy")
    jr.step("first", True, j.time.time())
    jr.maestro("hierarchy")
    jr.step("second", True, j.time.time())
    assert [s["maestro"]["commands"] for s in jr.steps] == [2, 1]
    assert all(s["maestro"]["seconds"] >= 0 for s in jr.steps)


def test_the_app_is_built_once_signed_to_run_locally_with_an_unsigned_fallback():
    wf = (ROOT / ".github/workflows/ios-simulator.yml").read_text(encoding="utf-8")
    assert wf.count("xcodebuild -workspace") == 2           # the signed build and its unsigned fallback only
    assert "CODE_SIGN_IDENTITY=-" in wf and "CODE_SIGNING_ALLOWED=NO" in wf
    assert "Sign the app to run locally" not in wf
    assert 'MAESTRO_CLI_NO_ANALYTICS: "1"' in wf


def test_a_field_is_tapped_at_its_end_before_it_is_cleared(j):
    # Run 48506196253: the cursor landed mid-text, eraseText kept what followed it, and the username became
    # "praveen@example.com.com.com". A second tap at the field's right-hand end comes before eraseText.
    assert j.end_of({"bounds": "[20,300][370,344]"}) == "358,322"
    assert j.end_of({"bounds": ""}) is None and j.end_of(None) is None and j.end_of({"bounds": "[0,0][10,10]"}) is None
    import yaml
    steps = yaml.safe_load_all(j.flow([{"type": ["username", "a@example.com"], "end": "358,322"}]))
    cmds = list(steps)[1]
    keys = [next(iter(c)) if isinstance(c, dict) else c for c in cmds]
    taps = [c["tapOn"] for c in cmds if isinstance(c, dict) and "tapOn" in c]
    assert {"point": "358,322"} in taps
    assert keys.index("eraseText") > max(i for i, c in enumerate(cmds) if isinstance(c, dict) and c.get("tapOn") == {"point": "358,322"})
    # without a known place the flow is as before: no point tap
    plain = list(yaml.safe_load_all(j.flow([{"type": ["username", "a@example.com"]}])))[1]
    assert not any(isinstance(c, dict) and "point" in (c.get("tapOn") or {}) for c in plain)


def test_sign_in_passes_each_fields_end_point(j):
    filled = [{"resource-id": "sign-in", "text": "Sign in"},
              {"resource-id": "username", "text": LOGIN["email"], "bounds": "[20,300][370,344]"},
              {"resource-id": "password", "text": "•" * 20, "bounds": "[20,360][370,404]"}]
    jr = _sign_in_journey(j, [filled] * 2 + [HOME])
    assert jr.sign_in(LOGIN, "family") is True
    assert jr.ran[0][0]["end"] == "358,322" and jr.ran[0][1]["end"] == "358,382"


# ── fewer commands per sign-in (run 149245482859: the wearer's took 11 commands and 694 s) ──────────────

def test_a_clean_sign_in_is_two_commands_and_three_screen_reads(j):
    filled = _sign_in_screen("•" * 20)
    reads = []
    jr = _sign_in_journey(j, [filled, filled, HOME])
    inner = jr.nodes
    jr.nodes = lambda: reads.append(1) or inner()
    assert jr.sign_in(LOGIN, "wearer") is True and jr.steps_seen == [("wearer_signed_in", True)]
    assert len(jr.ran) == 2, "both fields typed in one command, then Sign in with the wait for home"
    assert len(reads) == 3, "the form (which also answers the password sheet), both fields landed, home"
    assert jr.ran[0] == [{"type": ["username", LOGIN["email"]], "slow": False},
                         {"type": ["password", LOGIN["password"]], "slow": False}]
    assert jr.ran[1][-3:] == [{"dismiss_text": "Not Now"}, {"wait_visible": "tab-home", "seconds": 0}, j.PASSWORD_SHEET]


def test_a_username_that_did_not_land_with_the_password_is_typed_again_on_its_own_key_by_key(j):
    wrong = [{"resource-id": "sign-in", "text": "Sign in"}, {"resource-id": "username", "text": "sravani@example.com.com"},
             {"resource-id": "password", "text": "•" * 20}]
    right = _sign_in_screen("•" * 20)
    jr = _sign_in_journey(j, [right, wrong, right, HOME])   # the form, both typed (username wrong), username again, home
    assert jr.sign_in(LOGIN, "wearer") is True
    assert jr.ran[1] == [{"type": ["username", LOGIN["email"]], "slow": True}], "the username alone, one key at a time"
    assert not any(s.get("type", [None])[0] == "password" for s in jr.ran[1]), "the password had landed and is left alone"
    assert {"tap": "sign-in", "up": True} in jr.ran[2]


def test_negative_control_a_username_that_never_lands_fails_after_the_combined_and_two_single_tries(j):
    wrong = [{"resource-id": "sign-in", "text": "Sign in"}, {"resource-id": "username", "text": "sravani@example.com.com"},
             {"resource-id": "password", "text": "•" * 20}]
    jr = _sign_in_journey(j, [wrong])
    assert jr.sign_in(LOGIN, "wearer") is False and jr.steps_seen == [("wearer_signed_in", False)]
    assert len(jr.ran) == 3 and not any({"tap": "sign-in", "up": True} in steps for steps in jr.ran)


def test_a_wait_inside_a_flow_is_maestros_own_optional_wait_in_milliseconds(j):
    cmds = yaml.safe_load(j.flow([{"tap": "sign-in"}, {"wait_visible": "tab-home", "seconds": 45.0}]).split("---\n")[1])
    assert cmds[-1] == {"extendedWaitUntil": {"visible": {"id": "tab-home"}, "timeout": 45000, "optional": True}}


def test_a_sheet_that_comes_after_the_screen_is_answered_inside_the_same_command(j):
    # #294's iOS run (job 149323261049): "Save Password?" came after home; answering it cost three commands, about 200 s.
    cmds = yaml.safe_load(j.flow([{"wait_visible": "tab-home", "seconds": 45.0}, j.PASSWORD_SHEET]).split("---\n")[1])
    assert cmds[-2] == {"extendedWaitUntil": {"visible": {"text": "Save Password?"}, "timeout": 10000, "optional": True}}
    assert cmds[-1] == {"runFlow": {"when": {"visible": {"text": "Save Password?"}}, "commands": [{"tapOn": {"text": "Not Now"}}]}}
    assert yaml.safe_load(j.flow([{"dismiss_sheet": "Allow?", "button": "Don't Allow", "seconds": 2}]).split("---\n")[1])[0][
        "extendedWaitUntil"]["timeout"] == 2000


def test_sign_out_reads_the_screen_once_when_settings_is_already_there(j):
    from types import SimpleNamespace
    jr = object.__new__(j.Journey)
    jr.a = SimpleNamespace(ui_timeout=45.0)
    jr.ran, reads = [], []
    settings = [{"resource-id": "tab-settings"}]
    jr.nodes = lambda: reads.append(1) or settings
    jr.run = lambda steps: jr.ran.append(steps) or True
    jr.wait_for = lambda check, seconds, nodes=None: [{"resource-id": "sign-in"}]
    jr.sign_out()
    assert reads == [1], "the read that answers the password sheet is the look for the Settings tab"
    assert not any({"tap_text": "Back"} in steps for steps in jr.ran)
    # ...and a screen without it is backed out of and read again
    jr.ran, reads[:] = [], []
    screens = [[{"resource-id": "talk-input"}], settings]
    jr.nodes = lambda: reads.append(1) or (screens.pop(0) if len(screens) > 1 else screens[0])
    jr.sign_out()
    assert reads == [1, 1] and jr.ran[0] == [{"tap_text": "Back"}]


def test_sign_out_waits_for_the_sign_in_screen_inside_its_own_command(j):
    from types import SimpleNamespace
    jr = object.__new__(j.Journey)
    jr.a = SimpleNamespace(ui_timeout=45.0)
    jr.ran = []
    settings = [{"resource-id": "tab-settings"}]
    jr.nodes = lambda: settings
    jr.answer_password_sheet = lambda nodes=None: settings
    jr.run = lambda steps: jr.ran.append(steps) or True
    jr.wait_for = lambda check, seconds, nodes=None: [{"resource-id": "sign-in"}]
    jr.sign_out()
    assert jr.ran[-1][-2:] == [{"tap": "sign-out"}, {"wait_visible": "sign-in", "seconds": 45.0}]


def test_a_screen_already_read_is_the_waits_first_look(j, monkeypatch):
    from types import SimpleNamespace
    jr = object.__new__(j.Journey)
    jr.a = SimpleNamespace()
    reads = []
    jr.nodes = lambda: reads.append(1) or HOME
    monkeypatch.setattr(j.time, "sleep", lambda s: None)
    assert jr.wait_for(lambda n: j.find_id(n, "tab-home") is not None, 5, HOME) == HOME and reads == []
    # ...and a given screen that does not pass is read again, as before
    assert jr.wait_for(lambda n: j.find_id(n, "tab-home") is not None, 5, []) == HOME and reads == [1]


def test_each_step_names_its_commands_and_their_seconds(j, monkeypatch):
    jr, fake = _driver_journey(j, [0, 0, 0])
    monkeypatch.setattr(j.subprocess, "run", fake)
    jr.steps = []
    jr.run([{"tap": "sign-in"}, {"wait_visible": "tab-home", "seconds": 1}])
    jr.maestro("hierarchy")
    jr.step("first", True, j.time.time())
    jr.maestro("hierarchy")
    jr.step("second", True, j.time.time())
    first, second = (s["maestro"]["each"] for s in jr.steps)
    assert [e.split(" ")[0] for e in first] == ["test[tap,wait_visible]", "hierarchy"]
    assert [e.split(" ")[0] for e in second] == ["hierarchy"], "the record starts afresh at each step"
    assert all(e.endswith("s") for e in first + second)


def test_a_wait_whose_only_read_did_not_answer_reads_once_more_after_the_deadline(j, monkeypatch):
    """Job 149392872208: the Talk screen's one read hung for 120 s, the 60 s wait was over, and the replies on
    screen were never seen. An empty screen (a read that did not answer) is read once more, deadline or not."""
    monkeypatch.setattr(j.time, "sleep", lambda s: None)
    obj = j.Journey.__new__(j.Journey)
    screens = [[], [{"resource-id": "talk-ira-1", "text": "IRA: Mm."}]]
    reads = []
    obj.nodes = lambda: reads.append(1) or screens.pop(0)
    nodes = obj.wait_for(lambda n: any(x["resource-id"].startswith("talk-ira-") for x in n), 0.0)
    assert j.find_id(nodes, "talk-ira-1") is not None and len(reads) == 2


def test_negative_control_a_screen_that_never_answers_is_read_twice_then_given_up(j, monkeypatch):
    monkeypatch.setattr(j.time, "sleep", lambda s: None)
    obj = j.Journey.__new__(j.Journey)
    reads = []
    obj.nodes = lambda: reads.append(1) or []
    assert obj.wait_for(lambda n: bool(n), 0.0) == [] and len(reads) == 2
    # A screen that answered but did not show the thing is not read again once the deadline has passed.
    reads.clear()
    obj.nodes = lambda: reads.append(1) or [{"resource-id": "wallpaper", "text": ""}]
    assert obj.wait_for(lambda n: j.find_id(n, "talk-ira-1") is not None, 0.0) == [{"resource-id": "wallpaper", "text": ""}]
    assert len(reads) == 1
