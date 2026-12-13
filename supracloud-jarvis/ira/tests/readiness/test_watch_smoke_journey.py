"""The extended Wear OS emulator journey (scripts/emulator/watch_smoke.py): its pure helpers, with
recorded UI dumps and fake adb and API transports, so the logic is proved here and the KVM runner
only has to supply the device. Each check has a negative control that would catch the helper
accepting what it must refuse."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
SCRIPT = ROOT / "scripts" / "emulator" / "watch_smoke.py"
PKG = "care.ira.watch.debug"


@pytest.fixture(scope="module")
def smoke():
    spec = importlib.util.spec_from_file_location("watch_smoke_journey", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# A home-screen dump as the Wear OS emulator (454 x 454, 320 dpi) produces it: Compose merges each
# button's description onto its clickable node; the system bars belong to other packages.
HOME_DUMP = f"""<?xml version='1.0' encoding='UTF-8' standalone='yes' ?><hierarchy rotation="0">
<node index="0" text="" class="android.widget.FrameLayout" package="{PKG}" clickable="false" bounds="[0,0][454,454]">
<node index="0" text="All well" content-desc="" class="android.view.View" package="{PKG}" clickable="false" bounds="[40,80][414,120]"/>
<node index="1" text="I'm OK" content-desc="I'm OK. Answers the question, or says you are fine after a fall." class="android.view.View" package="{PKG}" clickable="true" enabled="true" bounds="[20,140][434,236]"/>
<node index="2" text="Help" content-desc="Help. Tells your family and carers you need them now." class="android.view.View" package="{PKG}" clickable="true" enabled="true" bounds="[20,252][434,348]"/>
<node index="3" text="Unpair watch…" content-desc="Unpair this watch. Asks before doing anything." class="android.view.View" package="{PKG}" clickable="true" enabled="true" bounds="[20,360][434,448]"/>
</node>
<node index="1" text="" content-desc="" class="android.widget.ImageView" package="com.google.android.wearable.sysui" clickable="true" bounds="[200,0][254,20]"/>
</hierarchy>"""


def test_step_groups_are_selected_in_canonical_order_and_cut_by_until(smoke):
    g = smoke.GROUPS
    assert smoke.select_groups(g, "all", None) == list(g)
    assert smoke.select_groups(g, None, None) == list(g)
    assert smoke.select_groups(g, "fall,medication", None) == ["medication", "fall"]
    assert smoke.select_groups(g, "all", "fall") == ["medication", "checkin", "fall"]
    assert smoke.select_groups(g, "unpair,checkin", "fall") == ["checkin"]
    # Negative controls: a misspelt group is an error, never a silent skip.
    with pytest.raises(ValueError):
        smoke.select_groups(g, "medicaton", None)
    with pytest.raises(ValueError):
        smoke.select_groups(g, "all", "falls")


def test_accessibility_checks_on_a_recorded_home_dump(smoke):
    nodes = smoke.app_nodes(smoke.parse_nodes(HOME_DUMP), PKG)
    assert len(nodes) == 5   # the system bar's unlabelled icon is not the app's
    assert smoke.unlabelled_clickables(nodes) == []
    assert smoke.small_targets(nodes, smoke.min_target_px(320)) == []
    # Negative controls: a button without words, and a button too small for a finger.
    bare = HOME_DUMP.replace('text="Help" content-desc="Help. Tells your family and carers you need them now."', 'text="" content-desc=""')
    assert [n["bounds"] for n in smoke.unlabelled_clickables(smoke.app_nodes(smoke.parse_nodes(bare), PKG))] == ["[20,252][434,348]"]
    small = HOME_DUMP.replace("[20,252][434,348]", "[20,252][434,300]")
    found = smoke.small_targets(smoke.app_nodes(smoke.parse_nodes(small), PKG), smoke.min_target_px(320))
    assert [(n["text"], n["height"]) for n in found] == [("Help", 48)]
    # A text field is labelled by the hint beside it, so it is not an unlabelled clickable.
    field = '<node text="" content-desc="" class="android.widget.EditText" package="%s" clickable="true" bounds="[20,200][434,240]"/>' % PKG
    assert smoke.unlabelled_clickables(smoke.parse_nodes(field)) == []
    # Compose: a clickable card with its words on a child is labelled (a screen reader reads the
    # child); the same card with a wordless child is not. Run 45905347211 flagged every card.
    card = ('<hierarchy><node text="" content-desc="" class="android.view.View" package="%s" clickable="true" bounds="[20,78][434,174]">'
            '<node text="%%s" content-desc="" class="android.widget.TextView" package="%s" clickable="false" bounds="[30,90][420,160]"/>'
            '</node></hierarchy>') % (PKG, PKG)
    assert smoke.unlabelled_clickables_xml(card % "Talk to IRA", PKG) == []
    assert [n["bounds"] for n in smoke.unlabelled_clickables_xml(card % "", PKG)] == ["[20,78][434,174]"]
    assert smoke.unlabelled_clickables_xml("<not xml", PKG) == []
    # The size rule is about buttons: a wordless clickable row 18 px high is not one.
    row = '<node text="" content-desc="" class="android.view.View" package="%s" clickable="true" bounds="[20,368][434,386]"/>' % PKG
    assert smoke.small_targets(smoke.parse_nodes(row), 88) == []


def test_touch_target_threshold_is_the_projects_44_dp_with_a_48_px_floor(smoke):
    assert smoke.MIN_TARGET_DP == 44 and smoke.MIN_TARGET_PX_FLOOR == 48
    assert smoke.density_dpi("Physical density: 320\n") == 320
    assert smoke.density_dpi("Physical density: 320\nOverride density: 280\n") == 280
    assert smoke.density_dpi("") is None
    assert smoke.min_target_px(320) == 88
    assert smoke.min_target_px(160) == 48
    # Negative control: an unknown or absurd density never lowers the floor.
    assert smoke.min_target_px(None) == 48 and smoke.min_target_px(10) == 48
    # The same rule the JVM test keeps on the source: no home-screen button under 44 dp.
    assert "at least 44 dp tall" in (ROOT / "watch/app/src/test/java/care/ira/watch/ui/AccessibilityTest.kt").read_text(encoding="utf-8")


def test_dose_checks_from_server_json(smoke):
    med, other, confirm = "m-1", "m-2", "c-9"
    events = [
        {"medication_id": med, "status": "taken", "confirmed_via": "checkin", "source": "self_report", "checkin_id": confirm},
        {"medication_id": other, "status": "taken", "confirmed_via": "carer", "source": "carer_report", "checkin_id": None},
        {"medication_id": med, "status": "unknown", "confirmed_via": "none", "source": "system", "checkin_id": "c-1"},
    ]
    assert len(smoke.taken_doses(events, med)) == 1
    assert smoke.taken_doses([], med) == []
    assert smoke.watch_dose(events, med, confirm)["checkin_id"] == confirm
    # Negative controls (C-1): a dose written by a carer, through another check-in, or not taken,
    # is never the wrist's two-step confirmation.
    assert smoke.watch_dose(events, other, confirm) is None
    assert smoke.watch_dose(events, med, "c-1") is None
    carer_written = [dict(events[0], confirmed_via="carer", source="carer_report")]
    assert smoke.watch_dose(carer_written, med, confirm) is None


def test_reminder_checkins_are_found_by_reminder_and_status(smoke):
    rows = [
        {"id": "a", "reminder_id": "r1", "status": "answered", "scheduled_at": "2026-11-26T10:00:00+00:00"},
        {"id": "b", "reminder_id": "r1", "status": "asked", "scheduled_at": "2026-11-26T10:01:00+00:00"},
        {"id": "c", "reminder_id": "r2", "status": "asked", "scheduled_at": "2026-11-26T10:02:00+00:00"},
        {"id": "d", "reminder_id": None, "status": "asked", "scheduled_at": "2026-11-26T10:03:00+00:00"},
    ]
    assert smoke.checkin_for_reminder(rows, "r1", ("asked", "repeated"))["id"] == "b"
    assert smoke.checkin_for_reminder(rows, "r1", ("answered",))["id"] == "a"
    # The confirmation question is a second check-in for the same reminder: the first is excluded.
    assert smoke.checkin_for_reminder(rows, "r1", ("asked", "answered"), exclude=("b",))["id"] == "a"
    # Negative controls: another reminder's row, or a plain question, never passes for this reminder's.
    assert smoke.checkin_for_reminder(rows, "r3", ("asked",)) is None
    assert smoke.checkin_for_reminder(rows, "r1", ("missed",)) is None


def test_fall_alert_checks_count_one_alert_with_two_detections(smoke):
    pid = "p-1"
    alert = {"id": "A", "person_id": pid, "kind": "suspected_fall", "status": "asking", "severity": "sos",
             "details": {"detections": [{"incident_id": "i", "detection": 1}, {"incident_id": "i", "detection": 2}]}}
    others = [
        {"id": "B", "person_id": pid, "kind": "suspected_fall", "status": "resolved", "severity": "sos", "details": {}},
        {"id": "C", "person_id": "p-2", "kind": "help_requested", "status": "open", "severity": "sos", "details": {}},
        {"id": "N", "person_id": pid, "kind": "watch_unpaired", "status": "open", "severity": "notice", "details": {}},
    ]
    assert [a["id"] for a in smoke.sos_alerts([alert] + others, pid)] == ["A"]
    assert len(smoke.detections(alert)) == 2
    assert smoke.detections(None) == [] and smoke.detections({"details": None}) == []
    # Negative control: a second unresolved fall alert for the same person is the duplicate D-092 forbids.
    dup = dict(alert, id="A2")
    assert len(smoke.sos_alerts([alert, dup], pid)) == 2
    # New alerts since a moment: notices do not count, earlier ids do not count.
    before = {"A", "B"}
    assert [a["id"] for a in smoke.new_alerts(before, [alert] + others + [{"id": "D", "person_id": pid, "kind": "help_requested", "severity": "sos", "status": "open"}])] == ["C", "D"]
    assert smoke.new_alerts({"A", "B", "C", "D", "N"}, [alert] + others) == []


def test_wrist_words_match_the_watch_sources(smoke):
    face = (ROOT / "watch/app/src/main/java/care/ira/watch/ui/FaceText.kt").read_text(encoding="utf-8")
    sos = (ROOT / "watch/app/src/main/java/care/ira/watch/outbox/SosState.kt").read_text(encoding="utf-8")
    main = (ROOT / "watch/app/src/main/java/care/ira/watch/ui/MainActivity.kt").read_text(encoding="utf-8")
    unpairing = (ROOT / "watch/app/src/main/java/care/ira/watch/pairing/Unpairing.kt").read_text(encoding="utf-8")
    strings = (ROOT / "watch/app/src/main/res/values/strings.xml").read_text(encoding="utf-8")
    assert smoke.HELP_RECEIVED in sos and smoke.WAITING_FOR_CONNECTION in sos
    assert smoke.OFFLINE_LINE in main and smoke.HELP_DESC in main
    assert smoke.UNPAIR_WARNING in unpairing
    assert smoke.PAIR_TITLE in strings and smoke.PERMISSION_TITLE in strings
    assert 'Help in $fallCountdown s' in face and smoke.FALL_LINE == "Help in"
    assert smoke.responder_line("Sravani Perni") == "Sravani Perni is on the way."
    assert '"$name is on the way."' in sos
    assert smoke.arrived_line("Sravani Perni") == "Sravani Perni has arrived." and '"$name has arrived."' in sos
    assert f'Closed -> "{smoke.SOS_CLOSED}"' in sos
    assert smoke.sos_text_of("arrived", "Sravani Perni") == "Sravani Perni has arrived."
    assert smoke.sos_text_of("closed", None) == smoke.SOS_CLOSED
    # The API-only wrist computes the face the way FaceText does.
    assert smoke.face_text(12, None, None, None, True) == "Did you fall? Are you OK?\nHelp in 12 s"
    assert smoke.face_text(None, "Help request received.", "A question?", None, True) == "Help request received."
    assert smoke.face_text(None, None, None, None, False).startswith("No connection.")
    assert smoke.sos_text_of("on_the_way", "Sravani Perni") == "Sravani Perni is on the way."
    assert smoke.sos_text_of("idle", None) is None and smoke.sos_text_of("asking", None) is None
    # Negative control: an unknown server state reads as received, never as help coming.
    assert smoke.sos_text_of("something_new", "X") == "Help request received."
    assert smoke.reminder_buttons("medication") == ["Done", "Later", "Not today"]
    assert smoke.reminder_buttons("reminder") == ["Done", "Later"] and smoke.reminder_buttons(None) == []


def test_device_state_helpers(smoke):
    assert smoke.boot_completed("1\n") and not smoke.boot_completed("") and not smoke.boot_completed("0")
    running = f"  * ServiceRecord{{3f2 u0 {PKG}/care.ira.watch.service.CareForegroundService}}\n    isForeground=true"
    assert smoke.service_running(running, PKG)
    # Negative controls: another app's service, or no service at all.
    assert not smoke.service_running(running.replace(PKG, "care.ira.watch"), PKG)
    assert not smoke.service_running("ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  (nothing)\n", PKG)
    args = smoke.fall_broadcast(PKG, 3.2, 20, 1_700_000_000_000)
    assert args[:4] == ["shell", "am", "broadcast", "-n"]
    assert args[4] == f"{PKG}/care.ira.watch.debug.SyntheticFallReceiver"
    assert "care.ira.watch.debug.SYNTHETIC_FALL" in args and "--ef" in args and "--ei" in args and "--el" in args
    receiver = (ROOT / "watch/app/src/debug/java/care/ira/watch/debug/SyntheticFallReceiver.kt").read_text(encoding="utf-8")
    for const in ('ACTION = "care.ira.watch.debug.SYNTHETIC_FALL"', 'EXTRA_PEAK_G = "peak_g"', 'EXTRA_STILL_SECONDS = "still_seconds"', 'EXTRA_IMPACT_AT = "impact_at"'):
        assert const in receiver


def test_adb_wrist_taps_the_button_and_reads_the_screen_from_a_recorded_dump(smoke, tmp_path):
    class Args:
        out, adb, serial, package, api_only = str(tmp_path), "adb", "emulator-5554", PKG, False

    s = smoke.Smoke(Args())
    calls = []

    def fake_adb(*args, **kw):
        calls.append(args)
        if args[:2] == ("exec-out", "cat"):
            return HOME_DUMP
        if args[:3] == ("shell", "wm", "density"):
            return "Physical density: 320\n"
        if args[:4] == ("shell", "dumpsys", "activity", "services"):
            return f"ServiceRecord{{1 u0 {PKG}/care.ira.watch.service.CareForegroundService}}"
        if args[:3] == ("shell", "am", "broadcast"):
            return "Broadcasting: Intent { act=care.ira.watch.debug.SYNTHETIC_FALL }\nBroadcast completed: result=0\n"
        return ""

    s.adb = fake_adb
    w = smoke.AdbWrist(s)
    assert w.tap("Help") == "Help"
    assert ("shell", "input", "tap", "227", "300") in calls      # the centre of the Help button
    assert w.tap("Unpair watch…", "Unpair this watch") == "Unpair watch…"
    assert w.wait_text("All well", 1) is not None
    assert w.density() == 320 and w.service_running()
    assert w.inject_fall(3.2, 20, 1)
    assert w.tap("Not on this screen") is None
    assert w.wait_text("Help in", 0.1) is None
    w.network(False)
    assert ("shell", "svc", "wifi", "disable") in calls and ("shell", "svc", "data", "disable") in calls


def test_api_wrist_plays_the_watch_against_a_fake_server(smoke, tmp_path):
    """The API-only wrist makes the calls the app makes: the outbox holds Help while offline, sends
    it once with its key when back, and the fall countdown attaches a second detection (D-092)."""
    class Args:
        out, api, api_only, package = str(tmp_path), "http://fake", True, PKG

    s = smoke.Smoke(Args())
    posts = []
    state = {"sos": {"state": "idle"}, "due": {"checkin": None}}

    def fake_api_status(method, path, body=None, headers=None, form=False):
        if method == "POST":
            posts.append((path, body, (headers or {}).get("X-Idempotency-Key")))
            if path.endswith("/devices/pair"):
                return 200, {"id": "dev-1", "device_token": "tok", "person_id": "p", "status": "paired"}
            if path.endswith("/help"):
                state["sos"] = {"state": "received"}
                return 201, {"id": "al-1"}
            return 201 if path.endswith("/fall") else 200, {}
        if path.endswith("/devices/me"):
            return 200, {"sos": state["sos"], "fall": {"fall_countdown_s": 1}}
        if path.endswith("/checkins/due"):
            return 200, state["due"]
        return 200, {}

    s.api_status = fake_api_status
    w = smoke.ApiWrist(s)
    assert w.pair("ABCD-1234", {"id": "dev-1"}, "") and w.token == "tok"
    assert s.steps[-1]["step"] == "paired" and s.steps[-1]["ok"]
    # Offline: Help is written to the outbox and the wrist says so; nothing reaches the server.
    w.network(False)
    assert w.wait_text(smoke.OFFLINE_LINE, 0.1) is not None
    assert w.tap("Help") == "Help"
    assert w.wait_text(smoke.WAITING_FOR_CONNECTION, 0.1) is not None
    assert [p for p in posts if p[0].endswith("/help")] == []
    # Back online: sent once, with its idempotency key; the server's word is shown.
    w.network(True)
    helps = [p for p in posts if p[0].endswith("/help")]
    assert len(helps) == 1 and helps[0][2] is not None and w.outbox == []
    assert w.wait_text(smoke.HELP_RECEIVED, 0.1) is not None
    # A fall, then a separate detection: the same incident, detection 2, one alert's worth of keys.
    state["sos"] = {"state": "idle"}
    w.refresh()
    assert w.inject_fall(3.2, 20, 10_000) and w.inject_fall(3.3, 20, 10_500) and w.inject_fall(3.4, 20, 20_000)
    falls = [p for p in posts if p[0].endswith("/devices/me/fall")]
    assert [p[1]["detection"] for p in falls] == [1, 2]
    assert len({p[1]["incident_id"] for p in falls}) == 1 and falls[0][2].endswith("-d1") and falls[1][2].endswith("-d2")
    assert w.wait_text("Help in", 0.1) is not None
    # The countdown lapses: Help via fall for the same incident, once.
    w.countdown["deadline"] = 0
    w.refresh()
    fall_help = [p for p in posts if p[0].endswith("/help") and (p[1] or {}).get("via") == "fall"]
    assert len(fall_help) == 1 and fall_help[0][1]["incident_id"] == falls[0][1]["incident_id"]
    # A reminder's buttons: "Later" answers the open check-in with the choice, by button.
    state["due"] = {"checkin": {"id": "c-1", "question_text": "Praveen, it's time for the tablet.", "question_kind": "medication", "reminder_id": "r-1"}}
    state["sos"] = {"state": "idle"}
    assert w.wait_text("Later", 0.1) is not None
    assert w.tap("Later") == "Later"
    answers = [p for p in posts if "/checkins/c-1/answer" in p[0]]
    assert answers and answers[0][1] == {"text": "", "via": "button", "choice": "later"}
    # Negative control: once the question is gone, a reminder button is not on the screen, so it is
    # not tapped and nothing is sent.
    state["due"] = {"checkin": None}
    n = len(posts)
    assert w.tap("Not today") is None and len(posts) == n


def test_smoke_still_names_the_eleven_core_steps_and_guards_each_group(smoke):
    text = SCRIPT.read_text(encoding="utf-8")
    for name in ("prepare_device", "install", "already_installed", "launch", "pairing_screen_shown", "pairing_code_created",
                 "type_code", "paired", "home_help_button_visible", "help_received_on_wrist", "help_alert_on_server", "no_app_crash"):
        assert f'"{name}"' in text or f'f"{{prefix}}{name}"' in text, name
    for g in smoke.GROUPS:
        assert f"def journey_{g}(" in text
    # Every group runs under the guard that records the failure and goes on to the next group.
    assert 'self.step(f"{g}_error", False, t0' in text
    assert "voice_exercised=False" in text


def test_workflow_passes_the_steps_input_and_uploads_evidence():
    import yaml
    doc = yaml.safe_load((ROOT / ".github/workflows/emulator.yml").read_text(encoding="utf-8"))
    on = doc.get("on", doc.get(True))
    assert on["workflow_dispatch"]["inputs"]["steps"]["default"] == "all"
    assert on["workflow_call"]["inputs"]["steps"]["default"] == "all"
    steps = doc["jobs"]["wear-emulator"]["steps"]
    emu = next(s for s in steps if "android-emulator-runner" in s.get("uses", ""))
    assert "--steps" in emu["with"]["script"] and "inputs.steps" in emu["with"]["script"]
    assert any("upload-artifact" in s.get("uses", "") for s in steps)
    # 60 minutes cut run 48217125002 off at 73 steps, before the accessibility check (the buttons group).
    assert json.dumps(doc["jobs"]["wear-emulator"]["timeout-minutes"]) == "80"


# --------------------------------------------------------------------------- host network wait

def test_the_app_waits_for_the_host_network_and_records_how_long(smoke):
    """Run 45902249975: the guest's network came up after boot and the watch said No connection.
    The journey now pings the host until it answers, then starts the app."""
    answers = iter(["", "", "1 packets transmitted, 1 received, 0% packet loss"])
    now = [0.0]

    def clock():
        return now[0]

    def sleep(s):
        now[0] += s

    ok, waited = smoke.wait_for_host_network(lambda: next(answers), timeout_s=120, clock=clock, sleep=sleep)
    assert ok is True and waited == 6.0


def test_a_host_that_never_answers_is_reported_after_the_timeout(smoke):
    now = [0.0]

    def clock():
        return now[0]

    def sleep(s):
        now[0] += s

    ok, waited = smoke.wait_for_host_network(lambda: "100% packet loss", timeout_s=30, clock=clock, sleep=sleep)
    assert ok is False and waited == 30.0


def test_both_ping_wordings_count_as_reachable(smoke):
    assert smoke.host_reachable("1 packets transmitted, 1 received")
    assert smoke.host_reachable("1 packets transmitted, 1 packets received")
    assert not smoke.host_reachable("1 packets transmitted, 0 received, 100% packet loss")
    assert not smoke.host_reachable("")


def test_the_unpair_button_is_found_by_its_description_when_compose_hides_its_text(smoke, tmp_path, monkeypatch):
    """Run 45994124214: the Unpair button's text was merged into its description, so a search for
    "Unpair watch" alone scrolled, waited five minutes and failed. Either label finds it now."""
    class Args:
        out, adb, serial, package, api_only = str(tmp_path), "adb", "emulator-5554", PKG, False

    desc_only = HOME_DUMP.replace('text="Unpair watch…"', 'text=""')
    assert 'text=""' in desc_only and "Unpair this watch" in desc_only
    s = smoke.Smoke(Args())
    swipes = []

    def fake_adb(*args, **kw):
        if args[:2] == ("exec-out", "cat"):
            return desc_only
        if args[:3] == ("shell", "input", "swipe"):
            swipes.append(args)
        return ""

    s.adb = fake_adb
    w = smoke.AdbWrist(s)
    monkeypatch.setattr(smoke.time, "sleep", lambda *_: None)
    assert w.scroll_to_text(*smoke.UNPAIR_BUTTON) is not None and swipes == []
    assert w.scroll_to_text("Unpair watch") is None and len(swipes) == 4, "the text alone is not on screen"
    assert w.tap("Unpair watch…", "Unpair this watch") == "Unpair this watch"


def test_a_dead_emulator_network_is_reset_with_airplane_mode_then_the_host_is_awaited(smoke, tmp_path, monkeypatch):
    """Runs 46045629293 and 46068431030: the watch emulator could not ping the host for the whole
    pairing retry window. The journey now resets its network and waits for the host."""
    class Args:
        out, adb, serial, package, api_only = str(tmp_path), "adb", "emulator-5554", PKG, False

    s = smoke.Smoke(Args())
    calls, pings = [], iter(["", "1 packets transmitted, 1 received"])
    monkeypatch.setattr(smoke.time, "sleep", lambda *_: None)

    def fake_adb(*args, **kw):
        calls.append(args)
        if args[:2] == ("shell", "ping"):
            return next(pings, "1 received")
        return ""

    s.adb = fake_adb
    out = s.reset_network(wait_s=30)
    assert out["host_back"] is True
    assert ("shell", "cmd", "connectivity", "airplane-mode", "enable") in calls
    assert ("shell", "cmd", "connectivity", "airplane-mode", "disable") in calls
    assert calls.index(("shell", "cmd", "connectivity", "airplane-mode", "enable")) < \
        calls.index(("shell", "cmd", "connectivity", "airplane-mode", "disable"))


def test_the_sos_location_check_reads_the_alert_within_a_kilometre(smoke):
    fix = smoke.GPS_FIX
    assert smoke.gps_matches({"location_latitude": fix[0] + 0.001, "location_longitude": fix[1] - 0.002}, fix)
    assert not smoke.gps_matches({"location_latitude": None, "location_longitude": None}, fix)
    assert not smoke.gps_matches({"location_latitude": fix[0] + 0.5, "location_longitude": fix[1]}, fix)


def test_the_journey_checks_location_and_battery(smoke):
    text = SCRIPT.read_text(encoding="utf-8")
    assert '"help_alert_carries_location"' in text and '"emu", "geo", "fix"' in text
    assert '"battery_level_reported"' in text and smoke.BATTERY_TEST_LEVEL not in (0, 80, 100)


def test_face_text_mirror_keeps_no_connection_above_the_thank_you_and_shows_the_visit(smoke):
    # As FaceText.main: "No connection" is never hidden behind a thank-you or a visit.
    assert smoke.face_text(None, None, None, "I'm OK", False).startswith("No connection.")
    assert smoke.face_text(None, None, None, None, False, "Uday is here.").startswith("No connection.")
    assert smoke.face_text(None, None, None, "I'm OK", True, "Uday is here.") == "Thank you."
    assert smoke.face_text(None, None, None, None, True, "Uday is here.") == "Uday is here."
    assert smoke.face_text(None, None, None, None, True) == "All well"


def test_visit_text_mirror_reads_the_server_visit_state(smoke):
    assert smoke.visit_text_of({"state": "here", "carer_name": "Uday"}) == "Uday is here."
    assert smoke.visit_text_of({"state": "expected", "carer_name": "Uday", "planned_start": "2026-11-28T14:05:00+00:00"}) == "Uday is coming at 14:05."
    assert smoke.visit_text_of({"state": "late", "carer_name": None, "planned_start": None}) == "Your carer is coming today."
    assert smoke.visit_text_of({"state": "none"}) is None
    assert smoke.visit_text_of(None) is None


def test_the_visit_group_plans_arrives_and_departs_and_the_thank_you_clears(smoke):
    text = SCRIPT.read_text(encoding="utf-8")
    assert "visit" in smoke.GROUPS and smoke.GROUPS.index("visit") < smoke.GROUPS.index("unpair")
    for name in ("visit_expected_shown", "visit_here_shown_and_acknowledged", "visit_departed_cleared", "checkin_thank_you_clears"):
        assert f'"{name}"' in text, name
    assert smoke.THANK_YOU_S == 30
    kt = (SCRIPT.parents[2] / "watch/app/src/main/java/care/ira/watch/service/CareForegroundService.kt").read_text(encoding="utf-8")
    assert "const val THANK_YOU_MS = 30_000L" in kt and "clearThankYouLater()" in kt


def test_unpair_refusal_mirror_matches_the_watch(smoke):
    kt = (SCRIPT.parents[2] / "watch/app/src/main/java/care/ira/watch/pairing/Unpairing.kt").read_text(encoding="utf-8")
    assert smoke.unpair_refusal(0, None, 12) == smoke.UNPAIR_REFUSED_FALL
    assert f'"{smoke.UNPAIR_REFUSED_FALL}"' in kt
    assert smoke.unpair_refusal(1, None, None) == "One urgent message is still being sent. Unpair once it has gone."
    assert smoke.unpair_refusal(0, "on_the_way", None) == "Your Help request is still open. Unpair once it is closed."
    assert "Your Help request is still open. Unpair once it is closed." in kt
    # Negative controls: nothing unfinished, and a closed request, allow unpairing.
    assert smoke.unpair_refusal(0, None, None) is None
    assert smoke.unpair_refusal(0, "closed", None) is None
    assert '"unpair_refused_during_fall_check"' in SCRIPT.read_text(encoding="utf-8")


def test_the_journey_signs_in_again_when_its_session_expires_and_turns_location_on(smoke):
    text = SCRIPT.read_text(encoding="utf-8")
    # Run 46143245120: the coordinator's token expired after 35 minutes and two groups failed with 401.
    assert "def renew_sessions(self)" in text and 'headers["Authorization"] = f"Bearer' in text
    assert "status == 401" in text
    # D1.f: location on before the first Help, and the GPS fix given early.
    assert "cmd location set-location-enabled true" in text


def test_an_expired_session_is_renewed_in_place_and_the_call_retried_once(smoke, tmp_path):
    class Args:
        out, adb, serial, package, api_only = str(tmp_path), "adb", "emulator-5554", PKG, True

    s = smoke.Smoke(Args())
    s.creds = {"workspace_id": "w", "logins": [{"role": "workspace_admin", "email": "c@x", "password": "p"},
                                               {"key": "family", "role": "family", "email": "f@x", "password": "p"}]}
    s.h = {"Authorization": "Bearer old", "X-Workspace-ID": "w"}
    s.fam_h = {"Authorization": "Bearer oldf", "X-Workspace-ID": "w"}
    seen = []

    def fake(method, path, body=None, headers=None, form=False):
        seen.append((path, dict(headers or {})))
        if path == "/auth/cloud/login":
            return 200, {"access_token": "new-" + body["email"]}
        return (401, {"error_code": "unauthenticated"}) if headers["Authorization"].endswith("old") else (200, {"ok": True})

    s.api_status = fake
    assert s.api("GET", "/api/v1/care/visits/1", None, s.h) == {"ok": True}
    assert s.h["Authorization"] == "Bearer new-c@x" and s.fam_h["Authorization"] == "Bearer new-f@x"
    assert [p for p, _ in seen] == ["/api/v1/care/visits/1", "/auth/cloud/login", "/auth/cloud/login", "/api/v1/care/visits/1"]
    # Negative control: a device-token call (not a session) that gets 401 is not retried with a sign-in.
    seen.clear()
    with pytest.raises(RuntimeError):
        s.api("GET", "/api/v1/care/devices/me", None, {"Authorization": "Bearer old"})   # not one of the journey's sessions
    assert [p for p, _ in seen] == ["/api/v1/care/devices/me"]


def test_the_readings_group_runs_only_when_named_and_storage_is_part_of_all(smoke):
    g, o = smoke.GROUPS, smoke.OPT_IN_GROUPS
    assert "readings" in o and "readings" not in g and "storage" in g
    assert "readings" not in smoke.select_groups(g, "all", None, o)
    assert smoke.select_groups(g, "readings", None, o) == ["readings"]
    assert smoke.select_groups(g, "readings,checkin", None, o) == ["checkin", "readings"]
    with pytest.raises(ValueError):
        smoke.select_groups(g, "readings", None)   # not a valid name without the opt-in list
    text = SCRIPT.read_text(encoding="utf-8")
    assert smoke.select_groups(g, "readings,second_wearer", None, o) == ["readings", "second_wearer"]
    assert smoke.select_groups(g, "readings,activity,second_wearer", None, o) == ["readings", "activity", "second_wearer"]
    assert "crash" in g and g.index("crash") > g.index("storage")
    for name in ("storage_sealed_on_disk", "offline_storage_sealed", "readings_reached_server", "readings_marked_simulated",
                 "first_wearer_revoked_back_to_pairing", "second_wearer_data_kept_apart",
                 "crash_queue_intact", "crash_queue_sent_after", "activity_replay_prepared", "activity_estimate_shown",
                 "activity_hours_not_sent_without_consent", "activity_hours_sent_under_consent"):
        assert f'"{name}"' in text, name


def test_native_checks_run_a_second_wear_job_with_simulated_sensors(smoke):
    import yaml
    wf = ROOT / ".github" / "workflows"
    nc = yaml.safe_load((wf / "native-checks.yml").read_text(encoding="utf-8"))
    sim = nc["jobs"]["wear-emulator-simulated"]["with"]
    assert sim["simulated_sensors"] is True and sim["steps"] == "readings,activity,second_wearer,activity_hours,fall_doubt,recogniser"
    em = (wf / "emulator.yml").read_text(encoding="utf-8")
    assert "IRA_WATCH_SIMULATED_SENSORS: ${{ inputs.simulated_sensors && '1' || '0' }}" in em
    # The two calls must not cancel each other, nor overwrite each other's results.
    assert "inputs.simulated_sensors && 'simulated' || 'device'" in em and "-simulated' || ''" in em


def test_the_demo_fault_switch_is_off_unless_asked_for_and_never_in_a_deployment(smoke):
    demo = (ROOT / "scripts" / "demo" / "api.py").read_text(encoding="utf-8")
    assert 'if os.environ.get("IRA_DEMO_FAULTS") == "1":\n        install_fault_switch(app)' in demo
    # Nothing that deploys or serves the product mentions it: only the emulator workflow turns it on.
    for folder in ("deploy", "supracloud-jarvis/ira/app", "supracloud-jarvis/ira/care", "supracloud-jarvis/ira/api"):
        for f in (ROOT / folder).rglob("*"):
            if f.is_file() and f.suffix in (".py", ".yml", ".yaml", ".env", ".sh", ".conf", ""):
                assert "IRA_DEMO_FAULTS" not in f.read_text(encoding="utf-8", errors="ignore"), f
    em = (ROOT / ".github" / "workflows" / "emulator.yml").read_text(encoding="utf-8")
    assert "IRA_DEMO_FAULTS=1 IRA_CARE_DEMO_PORT=8000" in em
    assert "server_errors" in smoke.GROUPS and smoke.GROUPS.index("server_errors") > smoke.GROUPS.index("reboot")
    text = SCRIPT.read_text(encoding="utf-8")
    for name in ("server_errors_switch_set", "server_errors_help_kept_and_sent_once", "server_errors_backed_off"):
        assert f'"{name}"' in text, name


def test_the_har_walking_replay_is_pinned_and_read_without_numpy(smoke):
    text = SCRIPT.read_text(encoding="utf-8")
    v2 = (ROOT / "scripts" / "training" / "fall_model_v2.py").read_text(encoding="utf-8")
    # The same pinned UCI HAR bytes the training scripts use; nothing is downloaded unchecked.
    assert f'HAR_SHA256 = "{smoke.HAR_SHA256}"' in v2 and f'HAR_URL = "{smoke.HAR_URL}"' in v2
    assert "raise RuntimeError(f\"{url}: sha256" in text
    assert "import numpy" not in text


def test_the_activity_hour_broadcast_names_the_debug_receiver(smoke):
    args = smoke.activity_hour_broadcast("care.ira.watch.debug")
    assert args == ["shell", "am", "broadcast", "-n", "care.ira.watch.debug/care.ira.watch.debug.ActivityHourReceiver",
                    "-a", "care.ira.watch.debug.CLOSE_ACTIVITY_HOUR"]
    receiver = (ROOT / "watch/app/src/debug/java/care/ira/watch/debug/ActivityHourReceiver.kt").read_text(encoding="utf-8")
    assert f'const val ACTION = "{smoke.ACTIVITY_HOUR_ACTION}"' in receiver


def test_the_storage_fault_broadcast_names_the_debug_receiver(smoke):
    args = smoke.storage_fault_broadcast("care.ira.watch.debug", True)
    assert args == ["shell", "am", "broadcast", "-n", "care.ira.watch.debug/care.ira.watch.debug.StorageFaultReceiver",
                    "-a", "care.ira.watch.debug.STORAGE_FAULT", "--ez", "on", "true"]
    assert smoke.storage_fault_broadcast("p", False)[-1] == "false"
    receiver = (ROOT / "watch/app/src/debug/java/care/ira/watch/debug/StorageFaultReceiver.kt").read_text(encoding="utf-8")
    assert f'const val ACTION = "{smoke.STORAGE_FAULT_ACTION}"' in receiver
    outbox = (ROOT / "watch/app/src/main/java/care/ira/watch/outbox/Outbox.kt").read_text(encoding="utf-8")
    assert 'val SENSITIVE_FIELDS = setOf(' + ", ".join(f'"{k}"' for k in smoke.SENSITIVE_KEYS) + ")" in outbox


def test_unsealed_lines_must_be_minimised_urgent_events(smoke):
    import json as _json
    ok = "p1:" + _json.dumps({"kind": "help", "degraded": True, "body": _json.dumps({"source": "button"})})
    assert smoke.plain_line_problems([ok, "s1:abc"]) == []
    # Negative controls: a position kept in clear, a line not marked degraded, a line that is not an event.
    leak = "p1:" + _json.dumps({"kind": "help_location", "degraded": True, "body": _json.dumps({"latitude": 51.5, "longitude": -0.12})})
    assert smoke.plain_line_problems([leak]) == ["an unsealed help_location line keeps latitude, longitude"]
    undegraded = "p1:" + _json.dumps({"kind": "help", "body": "{}"})
    assert smoke.plain_line_problems([undegraded]) == ["an unsealed help line not marked degraded"]
    assert smoke.plain_line_problems(["p1:{not json"]) == ["an unsealed line that is not an event"]
    assert smoke.position_strings((51.5072, -0.1276)) == ["51.507", "-0.127"]


def test_an_unpair_that_went_home_is_confirmed_once_more_and_recorded(smoke):
    text = SCRIPT.read_text(encoding="utf-8")
    body = text[text.index("    def journey_unpair(self)"):text.index("old_token_refused")]
    # At most one more confirmation, only when the face went home without the server being asked,
    # with the watch's own log kept, and the count in the step: a retry is never hidden.
    assert body.count("self.confirm_unpair()") == 2
    assert 'attempts[0]["face_went_home"] = True' in body and 'attempts[0]["watch_log"] = self.watch_log()' in body
    assert "unpair_confirmations=len(attempts), attempts=attempts" in body
    # The pass condition is unchanged: the pairing screen, the server's revoked row and the circle's notice.
    assert "pairing is not None and row is not None and notice is not None" in body


# --------------------------------------------------------------------------- fall_doubt, speech, aosp

SPEECH_OK = """1764500000.100  1234  1234 I IraSpeech: ready engine=com.google.android.tts
1764500001.000  1234  1234 I IraSpeech: volume from=5 to=15
1764500001.100  1234  1234 I IraSpeech: start id=a chars=60 limit_ms=8400 volume=1.0 accepted=true
1764500005.100  1234  1234 I IraSpeech: end id=a how=done
1764500005.200  1234  1234 I IraSpeech: volume from=15 to=5
1764500006.000  1234  1234 I IraSpeech: start id=b chars=20 limit_ms=4800 volume=0.8 accepted=true
1764500010.800  1234  1234 I IraSpeech: stop
1764500010.900  1234  1234 I IraSpeech: end id=b how=stopped"""


def test_speech_lines_pass_when_every_rule_holds(smoke):
    events = smoke.speech_events(SPEECH_OK)
    assert [e["what"] for e in events] == ["ready", "volume", "start", "end", "volume", "start", "stop", "end"]
    assert smoke.speech_problems(events) == []
    # Lines before the group started are not counted.
    assert smoke.speech_events(SPEECH_OK, since_s=1764500006.0)[0]["what"] == "start"


def test_negative_controls_each_speech_rule_is_caught(smoke):
    def problems(text):
        return smoke.speech_problems(smoke.speech_events(text))
    assert any("never reported ready" in p for p in problems(SPEECH_OK.replace("ready engine", "not ready status=-1 x")))
    assert any("over its" in p for p in problems(SPEECH_OK.replace("1764500005.100  1234  1234 I IraSpeech: end", "1764500013.100  1234  1234 I IraSpeech: end")))
    assert any("put back to 9" in p for p in problems(SPEECH_OK.replace("from=15 to=5", "from=15 to=9")))
    assert any("never put back" in p for p in problems("\n".join(l for l in SPEECH_OK.splitlines() if "from=15" not in l)))
    assert any("never ended" in p for p in problems("\n".join(l for l in SPEECH_OK.splitlines() if "id=a how" not in l)))
    overlap = SPEECH_OK.replace("1764500006.000  1234  1234 I IraSpeech: start id=b", "1764500003.000  1234  1234 I IraSpeech: start id=b")
    assert any("started before" in p for p in problems(overlap))
    assert any("no sentence" in p for p in problems(SPEECH_OK.replace("accepted=true", "accepted=false")))


def test_the_spoken_answer_is_one_shell_word_and_the_not_ok_answers_are_never_ok(smoke):
    args = smoke.spoken_broadcast("care.ira.watch.debug", "I don't know")
    assert args[-2:] == ["text", "'I don'\\''t know'"]
    assert args[args.index("-n") + 1] == "care.ira.watch.debug/care.ira.watch.debug.SpokenAnswerReceiver"
    # The watch's rule (FallCountdown.readSpoken): each of these is a negative, a doubt or trouble.
    kt = (ROOT / "watch/app/src/main/java/care/ira/watch/checkin/FallCountdown.kt").read_text(encoding="utf-8")
    not_reassuring = re.search(r'NOT_REASSURING = Regex\("""(.+?)"""\)', kt).group(1)
    for words in smoke.NOT_OK_ANSWERS:
        norm = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]+", " ", words.lower().replace("don't", "do not")).replace("'", "")).strip()
        assert re.search(not_reassuring, norm), words
    assert "fall_doubt" in smoke.OPT_IN_GROUPS and "aosp_platform" in smoke.OPT_IN_GROUPS


def test_aosp_checks_find_google_services_and_the_lock_screen(smoke):
    assert smoke.google_services_on("package:com.android.settings\npackage:care.ira.watch.debug\n") == []
    assert smoke.google_services_on("package:com.google.android.gms\npackage:com.android.vending\n") == ["com.android.vending", "com.google.android.gms"]
    assert smoke.keyguard_showing("  KeyguardController:\n    mKeyguardShowing=true mAodShowing=false") is True
    assert smoke.keyguard_showing("mKeyguardShowing=false") is False
    assert smoke.keyguard_showing("nothing") is None
    # Android 13 and later: per display, in `dumpsys activity activities`.
    assert smoke.keyguard_showing("  KeyguardController:\n    Display#0 keyguardShowing=true occluded=true") is True
    assert smoke.keyguard_showing("KeyguardShowing=false") is False
    import yaml
    nc = yaml.safe_load((ROOT / ".github/workflows/native-checks.yml").read_text(encoding="utf-8"))
    aosp = nc["jobs"]["aosp-emulator"]["with"]
    assert aosp["flavour"] == "aosp" and aosp["steps"] == "aosp_platform"
    em = (ROOT / ".github/workflows/emulator.yml").read_text(encoding="utf-8")
    assert "inputs.flavour == 'aosp' && 'default' || 'android-wear'" in em
    assert "inputs.flavour == 'aosp' && 'assembleAospDebug' || 'assembleWearosDebug'" in em


def test_an_image_without_a_speech_engine_is_recorded_not_passed(smoke):
    absent = smoke.speech_events("100.0 1 1 I IraSpeech: not ready status=-1")
    assert smoke.speech_engine_absent(absent)
    # Not a pass: the same lines fail the speech rules, and the journey records them as not checked.
    assert any("never reported ready" in p for p in smoke.speech_problems(absent))
    assert not smoke.speech_engine_absent(smoke.speech_events(SPEECH_OK))
    # A started engine that then failed is a failure, not an absent engine.
    assert not smoke.speech_engine_absent(smoke.speech_events(
        "100.0 1 1 I IraSpeech: not ready status=-1\n200.0 1 1 I IraSpeech: start id=a chars=3 limit_ms=3270 volume=1.0 accepted=true"))
    assert '"not_checked": "watch_speech_time_limit_volume_one_at_a_time"' in SCRIPT.read_text(encoding="utf-8")


def test_an_open_tts_engine_is_found_and_only_installed_for_the_speech_group(smoke):
    assert smoke.tts_package("package:com.android.settings\npackage:com.reecedunn.espeak\n") == "com.reecedunn.espeak"
    assert smoke.tts_package("package:com.android.settings\n") is None   # negative control: none installed
    em = (ROOT / ".github/workflows/emulator.yml").read_text(encoding="utf-8")
    step = em[em.index("Fetch an open text-to-speech engine"):em.index("Boot the Wear OS emulator")]
    # Test only, for the speech group, never for the aosp image, and checked against F-Droid's published sha256.
    assert "contains(inputs.steps, 'fall_doubt') && inputs.flavour != 'aosp'" in step
    assert 'sha256sum -c' in step and 'index-v2.json' in step
    # The engine is never part of the app: no source set names it.
    for f in (ROOT / "watch").rglob("*"):
        if f.is_file() and f.suffix in (".kt", ".xml", ".kts", ".gradle"):
            assert "reecedunn" not in f.read_text(encoding="utf-8", errors="ignore"), f


def test_the_watch_can_see_speech_engines_and_recognisers_on_android_11_and_later():
    import xml.etree.ElementTree as ET
    a = "{http://schemas.android.com/apk/res/android}"
    root = ET.parse(ROOT / "watch/app/src/main/AndroidManifest.xml").getroot()
    actions = {act.get(a + "name") for q in root.iter("queries") for i in q.iter("intent") for act in i.iter("action")}
    # Without these, TextToSpeech and SpeechRecognizer cannot bind to an engine outside the system image.
    assert {"android.intent.action.TTS_SERVICE", "android.speech.RecognitionService"} <= actions


def test_a_not_ok_answer_may_leave_the_countdown_asking_or_run_out_but_never_end_it_as_ok(smoke):
    f = smoke.not_ended_as_ok
    assert f({"status": "asking"}, True)
    assert f({"status": "open", "details": {"outcome": "no_answer"}}, False)   # ran out into the alert: safe
    # Negative controls: ended as OK, resolved, an alert with another outcome, or asking with no countdown shown.
    assert not f({"status": "resolved", "details": {"outcome": "ok"}}, False)
    assert not f({"status": "open", "details": {"outcome": "ok"}}, False)
    assert not f({"status": "cancelled"}, False)
    assert not f({"status": "asking"}, False)


LISTEN_OK = """1764500000.100  1234  1234 I IraListen: available value=true
1764500000.200  1234  1234 I IraListen: create id=1
1764500000.210  1234  1234 I IraListen: start id=1
1764500000.300  1234  1234 I IraListen: error id=1 code=12
1764500000.310  1234  1234 I IraListen: cancel id=1
1764500000.320  1234  1234 I IraListen: destroy id=1
1764500005.000  1234  1234 I IraListen: create id=2
1764500005.010  1234  1234 I IraListen: start id=2
1764500005.400  1234  1234 I IraListen: ready id=2
1764500025.010  1234  1234 I IraListen: cancel id=2
1764500025.020  1234  1234 I IraListen: destroy id=2
"""


def test_recogniser_sessions_are_read_from_the_watchs_lines(smoke):
    sessions = smoke.listen_sessions(smoke.listen_events(LISTEN_OK))
    assert [(s["id"], s["ended_by"], s["ready"], s["destroyed"] is not None) for s in sessions] == [
        ("1", "error 12", False, True), ("2", "cancelled by the watch", True, True)]
    assert smoke.listen_problems(sessions) == []
    assert smoke.listen_sessions(smoke.listen_events(LISTEN_OK, since_s=1764500004))[0]["id"] == "2"


def test_negative_controls_a_session_never_destroyed_or_two_at_once_are_problems(smoke):
    leak = LISTEN_OK.replace("1764500000.320  1234  1234 I IraListen: destroy id=1\n", "")
    assert any("never destroyed" in p for p in smoke.listen_problems(smoke.listen_sessions(smoke.listen_events(leak))))
    overlap = LISTEN_OK.replace("1764500000.320  1234  1234 I IraListen: destroy id=1", "1764500006.000  1234  1234 I IraListen: destroy id=1")
    assert any("before session 1 was destroyed" in p for p in smoke.listen_problems(smoke.listen_sessions(smoke.listen_events(overlap))))


def test_the_recogniser_binding_is_read_from_dumpsys(smoke):
    bound = "ACTIVITY MANAGER SERVICES\n  * ServiceRecord{abc u0 com.elishaazaria.sayboard/.services.SayboardRecognitionService}\n" \
            "    Bindings:\n    * IntentBindRecord{...}\n      Client AppBindRecords:\n        * ProcessRecord{1 4321:care.ira.watch.debug/u0a190}\n"
    assert smoke.recogniser_live(bound)
    assert not smoke.recogniser_live("ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  (nothing)\n")
    assert not smoke.recogniser_live("  * ServiceRecord{x u0 com.elishaazaria.sayboard/.ime.IMEService}\n")   # another service


def test_the_recogniser_group_is_opt_in_and_runs_last(smoke):
    assert "recogniser" in smoke.OPT_IN_GROUPS and "recogniser" not in smoke.GROUPS
    assert smoke.select_groups(smoke.GROUPS, "fall_doubt,recogniser", None, smoke.OPT_IN_GROUPS)[-1] == "recogniser"
    assert smoke.RECOGNISERS["com.elishaazaria.sayboard"].endswith("SayboardRecognitionService")


def test_the_watch_logs_the_recogniser_lifecycle_and_never_the_words():
    src = (ROOT / "watch/app/src/main/java/care/ira/watch/voice/Listener.kt").read_text()
    for what in ("available value=", "create id=", "start id=", "ready id=", "error id=", "cancel id=", "destroy id=", "result id="):
        assert what in src, what
    assert 'chars=${heard?.length ?: 0}' in src
    assert not re.search(r'ListenLog\.line\([^)]*\$heard\b(?!\?\.length)', src)


def test_the_emulator_recogniser_is_pinned_by_version_and_checksum():
    wf = (Path(__file__).resolve().parents[4] / ".github/workflows/emulator.yml").read_text()
    sha = "60ced4454d13dbc837955cd95ccbf0614c9fbd1f42b33fb08be1f8956d116fa6"
    assert 'v["manifest"]["versionCode"] == 402014' in wf and f'echo "{sha}  $RUNNER_TEMP/recogniser.apk" | sha256sum -c' in wf
    src = (Path(__file__).resolve().parents[4] / "scripts/emulator/watch_smoke.py").read_text()
    # The model step's own result must not carry an "ok" key into step() (run 46558750184 crashed on that).
    assert '"recogniser_model_placed", placed.pop("placed")' in src


def test_the_speech_check_waits_for_a_sentence_still_in_flight(smoke):
    """Run 46564842423: the last sentence had started when the log was read. The check now waits until that
    sentence's own limit, plus a margin, has passed on the device; it never waits for ever."""
    ev = smoke.speech_events(SPEECH_OK)
    last = [e for e in ev if e["what"] == "start"][-1]
    limit = int(last["limit_ms"]) / 1000
    assert smoke.speech_settle_s(ev, last["t"] + 1) == pytest.approx(limit + 3 - 1)
    assert smoke.speech_settle_s(ev, last["t"] + limit + 10) == 0
    assert smoke.speech_settle_s(ev, last["t"] - 1000) == 35.0
    assert smoke.speech_settle_s([], 0) == 0


def test_the_emulator_speech_engine_is_pinned_by_version_and_checksum():
    """The open engine put on the emulator for C-18.a is the build it was verified with: versionCode 22
    and its sha256, checked against F-Droid's index and against the downloaded file. Never 'the latest'."""
    wf = (Path(__file__).resolve().parents[4] / ".github/workflows/emulator.yml").read_text()
    sha = "0a7822fec54d7f7ae759ffedc9afeaa77f809587b171fb2101998787821ec790"
    assert "PIN_CODE, PIN_SHA = 22, " + f'"{sha}"' in wf
    assert f'echo "{sha}  $RUNNER_TEMP/tts.apk" | sha256sum -c' in wf
    assert "max(ok, key=" not in wf


def test_the_caption_is_found_by_its_description_and_matches_the_app(smoke):
    nodes = [{"text": "Sending for help…", "content-desc": ""},
             {"text": "Sending your request for help. Stay where you are.",
              "content-desc": "IRA said: Sending your request for help. Stay where you are."}]
    assert smoke.caption_node(nodes)["text"].startswith("Sending your request")
    assert smoke.caption_node([{"text": "All well", "content-desc": ""}]) is None   # negative control
    ui = (ROOT / "watch/app/src/main/java/care/ira/watch/ui/MainActivity.kt").read_text(encoding="utf-8")
    assert f'contentDescription = "{smoke.CAPTION_DESC}$it"' in ui


def test_the_main_line_must_be_on_screen_above_the_caption(smoke):
    main = {"text": "Sending for help…", "content-desc": "", "bounds": "[40,120][410,170]"}
    cap = {"text": "Sending your request for help. Stay where you are.",
           "content-desc": "IRA said: Sending your request for help. Stay where you are.", "bounds": "[30,180][420,260]"}
    assert smoke.main_line_above([main, cap], cap) is main
    # negative controls: no main line; one that overlaps the caption; one below it; no caption at all
    assert smoke.main_line_above([cap], cap) is None
    assert smoke.main_line_above([dict(main, bounds="[40,170][410,200]"), cap], cap) is None
    assert smoke.main_line_above([dict(main, bounds="[40,270][410,300]"), cap], cap) is None
    assert smoke.main_line_above([main], None) is None


def test_the_nearest_line_above_the_caption_is_the_main_line_not_a_title(smoke):
    title = {"text": "IRA CARE", "content-desc": "", "bounds": "[42,10][271,60]"}
    main = {"text": "Help request received.", "content-desc": "", "bounds": "[63,120][391,170]"}
    cap = {"text": "Sending your request for help.", "content-desc": "IRA said: Sending your request for help.",
           "bounds": "[20,180][434,250]"}
    assert smoke.main_line_above([title, main, cap], cap) is main
    assert smoke.main_line_above([main, title, cap], cap) is main


def test_the_pairing_screen_is_scrolled_until_the_field_and_pair_are_on_the_face(smoke):
    # The pairing screen shows the watch's own code first, so on a small face the field and Pair
    # can sit below the edge; the journey swipes until their centre is on the face.
    assert smoke.screen_size("Physical size: 454x454") == (454, 454)
    assert smoke.screen_size("Physical size: 454x454\nOverride size: 384x384") == (384, 384)
    assert smoke.screen_size("") is None
    size = (454, 454)
    assert smoke.on_screen({"bounds": "[100,200][354,260]"}, size)
    assert not smoke.on_screen({"bounds": "[100,420][354,480]"}, size)
    assert not smoke.on_screen(None, size)
    assert smoke.on_screen({"bounds": "[100,420][354,480]"}, None), "with no size known, a found node is used as it is"


# ── The buttons group (Task B, December 2026) ───────────────────────────────

def test_the_buttons_group_runs_before_unpair_and_its_words_match_the_watch(smoke):
    """Every button no other group presses: the pairing screen's Test server, Keyboard, Save and Back
    before pairing; About, Back, Talk to IRA and Not today on the paired watch."""
    g = smoke.GROUPS
    assert "buttons" in g and g.index("buttons") > g.index("crash") and g.index("buttons") < g.index("unpair")
    text = SCRIPT.read_text(encoding="utf-8")
    assert "def pairing_screen_buttons(" in text and 'if "buttons" in groups' in text
    for step in ("test_server_screen_opened", "test_server_keyboard_answers", "test_server_refuses_bad_address",
                 "test_server_back_changes_nothing", "test_server_saved_same_address", "about_shown", "about_back_to_face",
                 "talk_button_answers", "medication_not_today_recorded"):
        assert f'"{step}"' in text, step
    main = (ROOT / "watch/app/src/main/java/care/ira/watch/ui/MainActivity.kt").read_text(encoding="utf-8")
    test_server = (ROOT / "watch/app/src/debug/java/care/ira/watch/testserver/TestServer.kt").read_text(encoding="utf-8")
    address = (ROOT / "watch/app/src/main/java/care/ira/watch/api/ServerAddress.kt").read_text(encoding="utf-8")
    service = (ROOT / "watch/app/src/main/java/care/ira/watch/service/CareForegroundService.kt").read_text(encoding="utf-8")
    # A screen's words are a Text, or the label of the shared BigButton (since the friendlier screens, #251).
    def shown(words: str, source: str) -> bool:
        return f'Text("{words}"' in source or f'label = "{words}"' in source
    assert shown(smoke.TEST_SERVER_BUTTON, main) and shown(smoke.ABOUT_TITLE, main)
    assert f'Text("{smoke.TEST_SERVER_TITLE}"' in test_server and f'"{smoke.NO_KEYBOARD_LINE}"' in test_server
    assert f'"{smoke.TALK_BUTTON}"' in main and f'"{smoke.TALKING}"' in main
    # The not-heard sentence is one of Talk's reasons in words (TalkWords, since #259); silence is the usual one.
    talk_words = (ROOT / "watch/app/src/main/java/care/ira/watch/voice/TalkWords.kt").read_text(encoding="utf-8")
    assert f'speak("{smoke.LISTENING_LINE}"' in service and f'"{smoke.NOT_HEARD_LINE}"' in talk_words
    assert "TalkWords.notHeard(" in service
    assert f"LISTEN_MS = {smoke.LISTEN_S}_000L" in service
    # Every refusal the address check can give is one the journey recognises, and no other.
    reasons = set(re.findall(r'Check\.Refused\("([^"]+)"\)', address))
    assert reasons == set(smoke.TEST_SERVER_REFUSALS)
    # The caption check now runs for the whole wait for the server's answer, with no 10 s window.
    body = text[text.index('t_cap = time.time()'):text.index('"speech_caption_shown"')]
    assert "time.time() - t_cap < 10" not in body and "captions_seen" in body
    # The new screens are read by the accessibility check.
    acc = text[text.index("def journey_accessibility"):]
    for label in ("pairing", "test_server", "about", "reminder_skip"):
        assert f'"{label}"' in acc[:acc.index("screens = ")], label


def test_api_wrist_shows_about_talk_and_not_today(smoke, tmp_path):
    """The API-only wrist plays the buttons group: About and Back, Talk with nothing heard (the lines the
    service speaks, as captions), and Not today sent as the skip choice."""
    class Args:
        out, api, api_only, package = str(tmp_path), "http://fake", True, PKG

    s = smoke.Smoke(Args())
    posts = []
    state = {"sos": {"state": "idle"}, "due": {"checkin": None}}

    def fake_api_status(method, path, body=None, headers=None, form=False):
        if method == "POST":
            posts.append((path, body))
            if path.endswith("/devices/pair"):
                return 200, {"id": "dev-1", "device_token": "tok", "person_id": "p", "status": "paired"}
            return 200, {}
        if path.endswith("/devices/me"):
            return 200, {"sos": state["sos"], "fall": {"fall_countdown_s": 30}}
        if path.endswith("/checkins/due"):
            return 200, state["due"]
        return 200, {}

    s.api_status = fake_api_status
    w = smoke.ApiWrist(s)
    assert w.pair("ABCD-1234", {"id": "dev-1"}, "")
    assert "About" in w.visible() and w.tap("About") == "About"
    assert w.visible() == [smoke.ABOUT_TITLE, "Back"]
    assert w.tap("Back") == "Back" and "I'm OK" in w.visible()
    # Talk: the button reads Talking…, IRA says it is listening; then the not-heard line, then the button is back.
    assert w.tap(smoke.TALK_BUTTON) == smoke.TALK_BUTTON
    shown = w.visible()
    assert smoke.TALKING in shown and smoke.CAPTION_DESC + smoke.LISTENING_LINE in shown and "About" not in shown
    w.talk_until = 0.0
    shown = w.visible()
    assert smoke.TALK_BUTTON in shown and smoke.CAPTION_DESC + smoke.NOT_HEARD_LINE in shown
    w.talk_caption_until = 0.0
    assert not any(t.startswith(smoke.CAPTION_DESC) for t in w.visible())
    # Not today on a medicine reminder: the skip choice, by button, and nothing else sent.
    state["due"] = {"checkin": {"id": "c-9", "question_text": "Praveen, it's time for the tablet.", "question_kind": "medication", "reminder_id": "r-9"}}
    assert w.wait_text("Not today", 0.1) is not None
    n = len(posts)
    assert w.tap("Not today") == "Not today"
    answers = [p for p in posts[n:] if "/checkins/c-9/answer" in p[0]]
    assert answers == [(f"/api/v1/care/devices/me/checkins/c-9/answer", {"text": "", "via": "button", "choice": "skip"})]
    # Negative control: Help is never a reminder choice, so pressing it sends a help request, not an answer.
    state["due"] = {"checkin": None}
    assert w.tap("Help") == "Help"
    assert posts[-1][0].endswith("/devices/me/help")


def test_the_test_server_now_line_is_read_below_the_fold_and_a_bottom_edge_button_is_lifted_before_the_tap(smoke):
    """Run 48204489053 (the real Wear OS image, 454 px): the Test server screen's "Now: …" line comes after
    Back, below the fold, so it was never seen and the whole pairing-screen group was skipped; About was
    drawn on the round face's bottom edge and the tap there opened nothing."""
    text = SCRIPT.read_text(encoding="utf-8")
    opened = text[text.index("def test_server_screen("):text.index("def read_now_line(")]
    assert "self.read_now_line()" in opened
    reader = text[text.index("def read_message_line("):text.index("def back_to_pairing(")]
    assert reader.count('"input", "swipe"') == 2, "scrolls down to the line and back up"
    assert 'self.read_message_line(lambda text: text.startswith("Now: "))' in text
    # The refusal after Save is the same line, read the same way (run 48217125002: never on screen).
    refused = text[text.index('bad = "http://example.com/not-the-server"'):text.index('"test_server_refuses_bad_address"')]
    assert "self.read_message_line(lambda text: text in TEST_SERVER_REFUSALS)" in refused
    scroller = text[text.index("def scroll_to_text("):text.index("def inject_fall(")]
    assert "on_screen(n, size)" in scroller, "a found button is lifted off the bottom edge before it is returned"
    assert "return n if has_bounds(n) else None" in scroller, "a button with no place on the screen is not returned as reachable"
    # Empty bounds mean no place on the screen (About, run 48217125002); a button drawn at the edge still has one
    # (Unpair watch…, run 48227769496, which the stricter rule had called unreachable).
    assert smoke.has_bounds({"bounds": "[0,0][0,0]"}) is False and smoke.has_bounds(None) is False
    assert smoke.has_bounds({"bounds": "[40,420][414,454]"}) is True
    assert 'self.step("about_shown", title is not None, t0, tapped=tapped, button_bounds=' in text
    # on_screen: the bottom tenth of the face is the edge.
    assert smoke.on_screen({"bounds": "[40,400][414,444]"}, (454, 454)) is False
    assert smoke.on_screen({"bounds": "[40,300][414,344]"}, (454, 454)) is True


def test_the_test_server_screen_is_known_by_its_save_button_when_the_title_has_scrolled_away(smoke):
    # Run 48264270091: a refused Save left the keyboard up and the title off the face; the journey took the
    # screen for the pairing screen, never pressed Back, and typed the pairing code into the address field.
    assert smoke.on_test_server([{"text": "Test server"}])
    assert smoke.on_test_server([{"text": "Save"}, {"text": "Back"}])
    assert not smoke.on_test_server([{"text": "Pair this watch"}, {"text": "Pair"}])


def test_a_crash_is_reported_with_its_stack_trace(smoke):
    """A crash after the journey says where the app broke, not only that its process died."""
    log = "\n".join([
        "12-09 13:02:55.640  6544  6544 E AndroidRuntime: FATAL EXCEPTION: main",
        "12-09 13:02:55.644  6544  6544 E AndroidRuntime: Process: care.ira.watch.debug, PID: 6544",
        "12-09 13:02:55.645  6544  6544 E AndroidRuntime: java.lang.IllegalStateException: example",
        "12-09 13:02:55.646  6544  6544 E AndroidRuntime: \tat care.ira.watch.ui.MainActivity.AboutScreen(MainActivity.kt:270)",
        "12-09 13:02:55.700  1000  1000 I ActivityManager: unrelated",
    ])
    traces = smoke.crash_traces(log, "care.ira.watch.debug")
    assert len(traces) == 1
    assert traces[0][0].endswith("FATAL EXCEPTION: main")
    assert any("MainActivity.AboutScreen" in line for line in traces[0])
    assert not any("unrelated" in line for line in traces[0])
    assert smoke.crash_traces(log, "care.other") == []


LISTEN_RETRY = """1764500000.100  1234  1234 I IraListen: microphone allowed=true
1764500000.110  1234  1234 I IraListen: available value=true
1764500000.200  1234  1234 I IraListen: create id=1
1764500000.210  1234  1234 I IraListen: start id=1 offline=true
1764500000.300  1234  1234 I IraListen: error id=1 code=13
1764500000.310  1234  1234 I IraListen: cancel id=1
1764500000.320  1234  1234 I IraListen: destroy id=1
1764500000.330  1234  1234 I IraListen: retry prefer_offline=false after=13
1764500000.400  1234  1234 I IraListen: create id=2
1764500000.410  1234  1234 I IraListen: start id=2 offline=false
1764500000.500  1234  1234 I IraListen: error id=2 code=13
1764500000.510  1234  1234 I IraListen: cancel id=2
1764500000.520  1234  1234 I IraListen: destroy id=2
1764500000.530  1234  1234 I IraListen: not_heard why=language
"""


def test_a_retry_without_prefer_offline_is_two_sessions_one_at_a_time(smoke):
    # Task 3a: one press may open a second recogniser, only after the first is destroyed; the listener's own
    # decision lines carry no id and are not sessions.
    sessions = smoke.listen_sessions(smoke.listen_events(LISTEN_RETRY))
    assert [s["id"] for s in sessions] == ["1", "2"]
    assert smoke.listen_problems(sessions) == []
    assert all(s["ended_by"] == "error 13" for s in sessions)
    overlap = LISTEN_RETRY.replace("1764500000.400  1234  1234 I IraListen: create id=2", "1764500000.315  1234  1234 I IraListen: create id=2")
    assert any("before session 1 was destroyed" in p for p in smoke.listen_problems(smoke.listen_sessions(smoke.listen_events(overlap))))


def test_the_journey_allows_one_retry_per_talk_press():
    src = (Path(__file__).resolve().parents[4] / "scripts/emulator/watch_smoke.py").read_text()
    assert 'all(x["pressed"] and 1 <= len(x["fresh"]) <= 2 for x in runs)' in src
    assert '"fresh": fresh' in src
    # Run 48260907719: the speak-now screen opened over the face and the next press found no Talk; the journey
    # closes it with Back and follows the whole turn (retry, screen, "not_heard") before reading the sessions.
    assert '"fallback_screen": fallback' in src and '"keyevent", "4"' in src and '"not_heard"' in src


def test_talk_retries_checks_the_microphone_and_says_why():
    voice = ROOT / "watch/app/src/main/java/care/ira/watch/voice"
    core = (voice / "SpeechCore.kt").read_text()
    assert "RETRY_ONLINE = setOf(LANGUAGE_NOT_SUPPORTED, LANGUAGE_UNAVAILABLE, NO_MATCH)" in core
    # Run 48260907719: a recogniser made 3 ms after the last was destroyed was refused (error 11).
    assert "delay(RETRY_PAUSE_MS)" in core and "RETRY_PAUSE_MS = 500L" in core
    assert 'refused why=no_microphone' in core and 'retry prefer_offline=false' in core and 'not_heard why=' in core
    listener = (voice / "Listener.kt").read_text()
    assert "EXTRA_PREFER_OFFLINE, preferOffline" in listener and "RECORD_AUDIO" in listener
    screen = (voice / "SpeechScreen.kt").read_text()
    assert "ACTION_RECOGNIZE_SPEECH" in screen
    # The words heard are never logged: only their length.
    for text in (core, screen):
        assert not re.search(r'log(?:\.line)?\([^)]*\$(?:text|heard)\b(?!\?\.length)', text)
    service = (ROOT / "watch/app/src/main/java/care/ira/watch/service/CareForegroundService.kt").read_text()
    assert "deps.listener.hear(LISTEN_MS, allowScreen = true)" in service
    assert "TalkWords.notHeard(result.why)" in service
    manifest = (ROOT / "watch/app/src/main/AndroidManifest.xml").read_text()
    assert "android.speech.action.RECOGNIZE_SPEECH" in manifest and ".voice.SpeechScreenActivity" in manifest


def test_the_watch_log_leaves_out_the_journeys_own_uiautomator_lines(smoke):
    """Job 148846284675: the tail of the watch's log was all uiautomator start-ups, hiding why the unpair
    warning closed. Those lines are left out; the app's and the activity manager's are kept."""
    noise = "12-10 03:27:33.030  9195  9195 D AndroidRuntime: >>>>>> START com.android.internal.os.RuntimeInit uid 2000 <<<<<<"
    assert smoke.uiautomator_noise(noise)
    assert smoke.uiautomator_noise("12-10 03:27:34.207  9195  9195 D AndroidRuntime: Shutting down VM")
    # Negative controls: a crash of the app and the app's own lines stay.
    assert not smoke.uiautomator_noise("12-10 03:27:35.000  4242  4242 E AndroidRuntime: FATAL EXCEPTION: main")
    assert not smoke.uiautomator_noise("12-10 03:27:35.100  4242  4242 I IraMain: created restored=true")
    assert not smoke.uiautomator_noise("12-10 03:27:35.200  4242  4242 I IraUnpair: closed: the watch is not paired")


def test_the_activity_line_gets_more_walking_before_the_step_fails():
    # Run 48511957138: six rounds fell short on a loaded runner; passing runs show the line only just
    # ("about 1 min"). The walk is played for more rounds before activity_estimate_shown fails.
    src = (ROOT / "scripts" / "emulator" / "watch_smoke.py").read_text(encoding="utf-8")
    body = src[src.index("def journey_activity"):src.index("def walking_recording")]
    assert "ACTIVITY_LINE_EXTRA_ROUNDS" in body and body.index("ACTIVITY_LINE_EXTRA_ROUNDS") < body.index('"activity_estimate_shown"')
    assert "extra_replay=extra" in body
    assert "ACTIVITY_LINE_EXTRA_ROUNDS = 3" in src


# ── the face is quiet only when nothing the wrist shows as an SOS is open ─────────────────────────


def test_the_journey_knows_every_kind_the_wrist_shows_as_an_sos(smoke):
    # care/sos.py SOS_KINDS: a heart rate outside the range or a check-in with no answer draws
    # "Help request received" on the face as a pressed Help does.
    sos_src = (ROOT / "supracloud-jarvis" / "ira" / "care" / "sos.py").read_text(encoding="utf-8")
    m = re.search(r"^SOS_KINDS = \(([^)]*)\)", sos_src, re.M)
    server = tuple(re.findall(r'"([a-z_]+)"', m.group(1)))
    assert tuple(smoke.WRIST_SOS_KINDS) == server
    assert set(smoke.SOS_KINDS) < set(smoke.WRIST_SOS_KINDS)


def test_wrist_alerts_picks_every_unresolved_alert_the_wrist_shows_as_an_sos(smoke):
    pid = "p1"
    alerts = [{"id": "H", "person_id": pid, "kind": "help_requested", "status": "open"},
              {"id": "R", "person_id": pid, "kind": "heart_rate_outside_range", "status": "escalating"},
              {"id": "N", "person_id": pid, "kind": "no_answer_no_movement", "status": "acknowledged"},
              {"id": "done", "person_id": pid, "kind": "heart_rate_outside_range", "status": "resolved"},
              {"id": "other", "person_id": "p2", "kind": "help_requested", "status": "open"},
              {"id": "notice", "person_id": pid, "kind": "watch_unpaired", "status": "open"}]
    assert [a["id"] for a in smoke.wrist_alerts(alerts, pid)] == ["H", "R", "N"]
    # The narrower helper still names only Help and falls (the two the watch itself opens).
    assert [a["id"] for a in smoke.sos_alerts(alerts, pid)] == ["H"]


def test_quiet_face_resolves_an_alert_that_opens_while_it_waits(smoke, monkeypatch):
    # Run 48522273383: the face read "Help request received" for 785 s with no Help or fall open; an alert of
    # another kind had opened while the watch was offline. Resolved at each look, the face goes quiet.
    from types import SimpleNamespace
    monkeypatch.setattr(smoke.time, "sleep", lambda s: None)
    obj = object.__new__(smoke.Smoke)
    obj.a = SimpleNamespace(sos_idle_timeout=60)
    obj.person = {"id": "p1"}
    obj.steps = []
    looks = {"n": 0}
    server = [{"id": "R", "person_id": "p1", "kind": "heart_rate_outside_range", "status": "escalating"}]
    resolved = []
    obj.person_alerts = lambda: list(server)
    obj.resolve = lambda alert_id: (resolved.append(alert_id), server.clear(), {"status": "resolved"})[-1]

    def visible():
        looks["n"] += 1
        return [smoke.HELP_RECEIVED, "I'm OK"] if server or looks["n"] < 3 else ["All well", "I'm OK"]
    obj.wrist = SimpleNamespace(visible=visible)
    obj.step = lambda name, ok, t0, **info: obj.steps.append((name, ok, info)) or ok
    obj.quiet_face("before_buttons")
    name, ok, info = obj.steps[-1]
    assert (name, ok) == ("before_buttons_face_quiet", True)
    assert resolved == ["R"]
    assert info["resolved_alerts"] == 1 and info["resolved_kinds"] == {"heart_rate_outside_range": 1}


def test_quiet_face_still_fails_when_the_face_never_goes_quiet(smoke, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(smoke.time, "sleep", lambda s: None)
    obj = object.__new__(smoke.Smoke)
    obj.a = SimpleNamespace(sos_idle_timeout=0.2)
    obj.person = {"id": "p1"}
    obj.steps = []
    obj.person_alerts = lambda: []
    obj.resolve = lambda alert_id: {"status": "resolved"}
    obj.wrist = SimpleNamespace(visible=lambda: [smoke.HELP_RECEIVED])
    obj.step = lambda name, ok, t0, **info: obj.steps.append((name, ok, info)) or ok
    obj.quiet_face("x")
    name, ok, info = obj.steps[-1]
    assert (name, ok) == ("x_face_quiet", False) and info["resolved_alerts"] == 0 and info["resolved_kinds"] == {}


def test_the_crash_queue_counts_as_sent_once_its_own_lines_are_gone_whatever_arrived_since(smoke):
    # Runs 49018775156 and 48998735901 (the heart-rate branch): the 63 lines queued offline were sent, 358
    # new readings reached the server, and the step still failed, because it waited for the queue file to be
    # seen EMPTY at one of its 10 s polls. With the sample wearer's heart-rate range gone from the watch (the
    # rule locked, D-163) nothing uploads a sample at once any more, the file refills between the 60 s
    # uploads, and the empty moment is never caught. The property the step is for is that what was queued
    # went: none of the lines that were on disk when the network came back may still be there.
    queued = ["s1:AAAA", "s1:BBBB", "s1:CCCC"]
    assert smoke.queue_sent(queued, [])
    assert smoke.queue_sent(queued, ["s1:DDDD", "s1:EEEE"])            # samples written since: not a failure
    assert not smoke.queue_sent(queued, ["s1:CCCC", "s1:DDDD"])        # one queued line still waiting
    assert not smoke.queue_sent(queued, queued)
    assert smoke.queue_sent([], ["s1:DDDD"])                           # nothing was queued: nothing to wait for
    src = SCRIPT.read_text()
    crash = src[src.index("def journey_crash"):src.index("def confirm_unpair")]
    assert "queue_sent(queued, lines())" in crash, "the crash journey must wait for its queued lines to go, not for an empty file"
    assert "len(lines()) == 0" not in crash


class _FakeConsole:
    """An emulator console as the journey uses it: sends until closed, then refuses like a closed socket."""
    def __init__(self):
        self.sent, self.closed = 0, False

    def send(self, line):
        if self.closed:
            raise OSError(9, "Bad file descriptor")
        self.sent += 1

    def close(self):
        self.closed = True


def test_the_walk_can_be_replayed_again_on_the_same_console_and_the_journey_closes_it_after_the_last_round(smoke):
    # Run 49030015847 (simulated sensors): the line did not show after the six rounds, the three extra rounds
    # began, and the step died with "OSError: [Errno 9] Bad file descriptor", because the replay closed the
    # console at the end of the first six rounds and the extra rounds wrote to the closed socket. The replay
    # must leave the console open; the journey closes it once, after its last use.
    walk = [(0.0, 0.0, 1.0, 0.0, 0.0, 0.0)] * 4
    console = _FakeConsole()
    first = smoke.Smoke.replay_walking(console, walk, rounds=1)
    extra = smoke.Smoke.replay_walking(console, walk, rounds=1)      # raised OSError before the fix
    assert first["samples_sent"] == 2 and extra["samples_sent"] == 2
    assert not console.closed, "the replay must not close the console: the journey may need it again"
    src = SCRIPT.read_text()
    activity = src[src.index("def journey_activity(self)"):src.index("def walking_recording")]
    assert activity.count("console.close()") == 1 and activity.index("console.close()") > activity.index("ACTIVITY_LINE_EXTRA_ROUNDS")
    hours = src[src.index("def journey_activity_hours"):]
    hours = hours[:hours.index("\n    def ", 10)]
    assert hours.count("console.close()") == hours.count("EmulatorConsole.connect("), "activity hours must close each console it opens"


def test_a_cancelled_help_is_found_although_it_is_a_notice(smoke):
    """R10 (D-169): "No, I'm fine" is recorded as a resolved `help_cancelled` notice. `new_alerts` leaves
    notices out on purpose, so the help_confirm group looked there and never saw it (run 49107033735);
    `new_records` finds a new record of one kind whatever its severity."""
    before = {"a1"}
    alerts = [
        {"id": "a1", "kind": "help_cancelled", "severity": "notice", "status": "resolved"},   # there before
        {"id": "a2", "kind": "help_cancelled", "severity": "notice", "status": "resolved", "resolved_by": "Tess, on the watch"},
        {"id": "a3", "kind": "help_requested", "severity": "urgent", "status": "open"},
        {"id": "a4", "kind": "battery_low", "severity": "notice", "status": "open"},
    ]
    assert smoke.new_alerts(before, alerts) == [alerts[2]], "notices are left out of new_alerts, as before"
    assert smoke.new_records(before, alerts, "help_cancelled") == [alerts[1]]
    assert smoke.new_records(before, alerts, "help_requested") == [alerts[2]]
    assert smoke.new_records(before, alerts, "sos_test_failed") == []
    assert smoke.new_records(set(), [], "help_cancelled") == []
