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
        {"attributes": {"text": "Ada", "accessibilityText": ""}, "children": []}]},
    {"attributes": {"resource-id": "mode-dark", "accessibilityText": "Dark", "selected": "false"}, "children": []},
    {"attributes": {"text": "Cannot reach the care server. Alerts may be out of date."}, "children": []},
    {"attributes": {"bounds": "[0,0][10,10]"}, "children": []},
]}


def test_the_tree_becomes_nodes_the_shared_checks_read(j):
    from adbkit import find_id, has_text, is_selected, offline_problems
    nodes = j.nodes_from_hierarchy(TREE)
    assert find_id(nodes, "tab-home") is not None and find_id(nodes, "card-person") is not None
    assert has_text(nodes, "Ada")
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
    jr.wait_for = lambda check, seconds: jr.nodes()
    jr.run = lambda steps: jr.ran.append(steps) or True
    jr.shot = lambda name: name
    jr.step = lambda name, ok, t0, **kw: jr.steps_seen.append((name, ok)) or ok
    return jr


LOGIN = {"email": "sravani@example.com", "password": "not-a-real-password"}


def _sign_in_screen(password_text):
    return [{"resource-id": "sign-in", "text": "Sign in"}, {"resource-id": "username", "text": LOGIN["email"]},
            {"resource-id": "password", "text": password_text}]


HOME = [{"resource-id": "tab-home", "text": "Home"}]


@pytest.mark.parametrize("password_text, retyped", [("•" * 20, False), ("Password", True)])
def test_a_sign_in_that_did_not_take_is_tried_once_more(j, password_text, retyped):
    # Runs 46142872577 (password left as the placeholder) and 46150368809 (both filled, the tap did not take).
    stuck = _sign_in_screen(password_text)
    jr = _sign_in_journey(j, [stuck, stuck, stuck, stuck, HOME])
    assert jr.sign_in(LOGIN, "family") is True
    retry = jr.ran[-1]
    assert {"tap": "sign-in", "up": True} in retry
    assert ({"type": ["password", LOGIN["password"]], "slow": True} in retry) is retyped


def test_a_sign_in_that_never_takes_still_fails(j):
    stuck = _sign_in_screen("•" * 20)
    jr = _sign_in_journey(j, [stuck])
    assert jr.sign_in(LOGIN, "family") is False and jr.steps_seen[-1] == ("family_signed_in", False)


def _journey_with_screens(j, screens_after_tap):
    """A journey whose taps and screen reads are faked: the n-th tap shows screens_after_tap[n-1]."""
    jr = object.__new__(j.Journey)
    state = {"taps": 0, "screen": []}

    def run(steps):
        state["taps"] += 1
        state["screen"] = screens_after_tap[min(state["taps"], len(screens_after_tap)) - 1]
        return True

    jr.run = run
    jr.nodes = lambda: state["screen"]
    jr.wait_for = lambda check, seconds: state["screen"]
    return jr, state


def test_a_lost_tab_tap_is_tapped_again_and_the_retry_is_counted(j):
    from adbkit import find_id
    status = [{"resource-id": "tab-plan"}]
    plan = [{"resource-id": "tab-plan"}, {"resource-id": "medication-card"}]
    jr, state = _journey_with_screens(j, [status, plan])
    nodes, taps = jr.tap_until("tab-plan", lambda n: find_id(n, "medication-card") is not None, 120)
    assert taps == 2 and state["taps"] == 2 and find_id(nodes, "medication-card") is not None
    # The plan step records the taps it took, so a retry shows in the results.
    assert "taps=taps" in (ROOT / "scripts/simulator/ios_care_journey.py").read_text(encoding="utf-8")


def test_negative_control_a_tab_that_never_opens_still_fails(j):
    from adbkit import find_id
    jr, state = _journey_with_screens(j, [[{"resource-id": "tab-plan"}]])
    nodes, taps = jr.tap_until("tab-plan", lambda n: find_id(n, "medication-card") is not None, 120, attempts=3)
    assert taps == 3 and state["taps"] == 3 and find_id(nodes, "medication-card") is None


def test_a_tap_that_was_taken_is_waited_for_not_repeated(j):
    from adbkit import find_id
    loading = [{"resource-id": "spinner"}]   # the target is gone: the tap was taken, the next screen is slow
    jr, state = _journey_with_screens(j, [loading])
    jr.tap_until("home-care", lambda n: find_id(n, "tab-plan") is not None, 120, attempts=3)
    assert state["taps"] == 1


def test_the_acknowledgement_tap_is_retried_only_while_the_button_is_there_and_counted():
    text = (ROOT / "scripts/simulator/ios_care_journey.py").read_text(encoding="utf-8")
    body = text[text.index("ack_taps = 0"):text.index('self.step("acknowledged_in_app"')]
    assert "for _ in range(3):" in body
    assert 'if ack_taps and find_id(self.nodes(), "home-on-my-way") is None:' in body
    # Passing still needs the server to say the alert is acknowledged; the taps are in the step.
    tail = text[text.index('self.step("acknowledged_in_app"'):][:300]
    assert 'acknowledged.get("status") == "acknowledged"' in tail and "taps=ack_taps" in tail
