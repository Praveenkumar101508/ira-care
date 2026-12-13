"""The phone emulator journey's pure helpers (scripts/emulator/adbkit.py): what each step checks,
with a recorded shape of the app's screens. Nothing here touches adb or a server.
"""
from __future__ import annotations

import importlib.util
import re
import pathlib
import struct
import zlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[4]
PKG = "care.ira.family"


@pytest.fixture(scope="module")
def kit():
    spec = importlib.util.spec_from_file_location("adbkit_under_test", ROOT / "scripts" / "emulator" / "adbkit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def node(text="", rid="", desc="", selected=False) -> dict:
    out = {"text": text, "content-desc": desc, "class": "android.view.View", "package": PKG}
    if rid:
        out["resource-id"] = rid
    if selected:
        out["selected"] = "true"
    return out


def test_a_react_native_test_id_is_found_bare_or_qualified(kit):
    nodes = [node("Sign in", rid=f"{PKG}:id/sign-in"), node("x", rid="username")]
    assert kit.find_id(nodes, "sign-in")["text"] == "Sign in"
    assert kit.find_id(nodes, "username")["text"] == "x"
    assert kit.find_id(nodes, "password") is None
    assert kit.find_id(nodes, "sign") is None, "a prefix is not a match"


def test_adb_text_escapes_what_the_device_shell_would_eat(kit):
    assert kit.adb_text("ada@example.com") == "ada@example.com"
    assert kit.adb_text("two words") == "two%swords"
    assert kit.adb_text("a&b$c") == "a\\&b\\$c"


def test_jwt_claims_are_read_without_a_key(kit):
    import base64
    import json

    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")

    token = f"{b64({'alg': 'HS256'})}.{b64({'sub': 'ada', 'jti': 'j1'})}.sig"
    assert kit.jwt_claims(token) == {"sub": "ada", "jti": "j1"}
    with pytest.raises(ValueError):
        kit.jwt_claims("not.a.jwt.at.all")


def test_the_apps_sessions_are_the_ones_the_script_did_not_open(kit):
    sessions = [{"id": "1", "user_agent": "ira-care-phone-journey/1"}, {"id": "2", "user_agent": "okhttp/4.12"}]
    assert [s["id"] for s in kit.app_sessions(sessions, "ira-care-phone-journey/1")] == ["2"]


def test_reading_labels_match_what_the_app_draws(kit):
    assert kit.reading_label({"kind": "heart_rate", "value": 71.6}) == "Heart rate 72 bpm"
    assert kit.reading_label({"kind": "steps", "value": 1203}) == "1203 steps"
    assert kit.reading_label({"kind": "on_wrist", "value": 1}) == "Watch on the wrist"
    assert kit.reading_label({"kind": "on_wrist", "value": 0}) == "Watch off the wrist"
    assert kit.reading_label({"kind": "battery", "value": 64}) == "Battery 64 %"


def test_the_person_record_needs_the_name_and_every_latest_reading(kit):
    status = {"latest_readings": [{"kind": "heart_rate", "value": 72}, {"kind": "battery", "value": 64}]}
    shown = [node("Praveen Kamineti"), node("Heart rate 72 bpm · 10:00"), node("Battery 64 %")]
    assert kit.person_record_problems(shown, "Praveen Kamineti", status) == []
    assert "reading 'Battery 64 %' not shown" in kit.person_record_problems(shown[:2], "Praveen Kamineti", status)
    assert kit.person_record_problems(shown, "Uday", status)[0].startswith("title")
    assert kit.person_record_problems(shown, "Praveen Kamineti", {"latest_readings": []}) == [
        "the API reports no latest readings to compare with"]


def test_the_plan_tab_needs_each_active_medicine_and_the_goals(kit):
    meds = [{"id": "m1", "name": "Ramipril", "dose": "5 mg", "times": ["08:00:00"], "active": True},
            {"id": "m2", "name": "Old one", "active": False}]
    plan = {"goals": "Stay steady on the stairs"}
    shown = [node("Ramipril · 5 mg · 08:00"), node(rid="care-plan-card"), node("Goals: Stay steady on the stairs")]
    assert kit.plan_problems(shown, meds, plan) == []
    assert kit.plan_problems(shown[1:], meds, plan) == ["medication 'Ramipril · 5 mg · 08:00' not shown"]
    assert kit.plan_problems(shown, meds, None) == ["the API reports no care plan to compare with"]
    assert kit.plan_problems(shown[:1], meds, plan) == ["no care plan card"]
    assert kit.plan_problems(shown[:2], meds, plan) == ["the care plan's goals are not shown"]
    assert kit.plan_problems(shown[:2], meds, {"goals": ""}) == [], "a plan without goals needs only its card"


def test_offline_the_home_screen_must_say_so_and_never_all_well(kit):
    assert kit.offline_problems([node(kit.STALE_WORDS)]) == []
    assert kit.offline_problems([node(kit.ALL_WELL_WORDS)]) == [
        "no out-of-date notice", f"{kit.ALL_WELL_WORDS!r} shown while offline"]
    assert kit.recovered_problems([node(kit.ALL_WELL_WORDS)]) == []
    assert kit.recovered_problems([node(kit.STALE_WORDS)]) == ["still says out of date", f"{kit.ALL_WELL_WORDS!r} not back"]


def test_the_carers_home_has_the_carers_cards_and_nothing_of_the_family_experience(kit):
    carer = [node("Today"), node(rid="card-visits"), node(rid="card-people"), node(rid="card-handover")]
    assert kit.carer_home_problems(carer) == []
    leaked = carer + [node(rid="card-person"), node("Sravani Perni")]
    problems = kit.carer_home_problems(leaked, family_words=("Sravani Perni",))
    assert "family-only card-person shown to the carer" in problems
    assert "previous account's words shown: 'Sravani Perni'" in problems
    assert kit.carer_home_problems(carer[1:]) == ["no 'Today' title"]
    # Talk to IRA is the wearer's alone (C-7.b).
    assert kit.carer_home_problems(carer + [node(rid="home-talk")]) == ["wearer-only home-talk shown to the carer"]


def test_after_sign_out_nothing_of_the_account_may_remain(kit):
    assert kit.nothing_revealed_problems([node("Sign in")], ("Praveen",)) == []
    assert kit.nothing_revealed_problems([node("Praveen"), node(rid="tab-home")], ("Praveen",)) == [
        "private words shown: 'Praveen'", "signed-in element tab-home shown"]


def test_every_live_app_session_must_be_revoked_by_sign_out(kit):
    before = [{"id": "s1", "revoked_at": None}, {"id": "s0", "revoked_at": "2026-11-26T10:00:00Z"}]
    assert kit.revocation_problems(before, [{"id": "s1", "revoked_at": "2026-11-26T11:00:00Z"}]) == []
    assert kit.revocation_problems(before, [{"id": "s1", "revoked_at": None}]) == ["session s1 still live after sign-out"]
    assert kit.revocation_problems([before[1]], []) == ["no live app session before sign-out"]


def _png(width: int, height: int, rgb: tuple[int, int, int]) -> bytes:
    """A tiny 8-bit RGB PNG of one colour, filter type 0, as screencap could write it."""
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def test_a_screenshot_pixel_tells_a_dark_wallpaper_from_the_cream(kit):
    assert kit.png_pixel(_png(4, 3, (20, 20, 30)), 1, 1) == (20, 20, 30)
    assert kit.is_dark((20, 20, 30)) and not kit.is_dark((250, 246, 238))
    with pytest.raises(ValueError):
        kit.png_pixel(_png(4, 3, (0, 0, 0)), 9, 9)
    with pytest.raises(ValueError):
        kit.png_pixel(b"not a png", 0, 0)


def test_an_empty_screen_reading_is_tried_again_and_never_stale(monkeypatch, tmp_path):
    """Runs 46040834373 and 46045629293: one empty uiautomator reading ended the sign-in step.
    The reading is now tried again, and the old file is removed before each try."""
    import argparse
    import importlib.util
    import sys
    sys.path.insert(0, str(ROOT / "scripts" / "emulator"))
    spec = importlib.util.spec_from_file_location("phone_smoke_under_test", ROOT / "scripts" / "emulator" / "phone_smoke.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod.time, "sleep", lambda *_: None)
    s = mod.PhoneSmoke(argparse.Namespace(out=str(tmp_path)))
    xml = '<hierarchy><node resource-id="username" text="" content-desc="Username" bounds="[0,0][10,10]"/></hierarchy>'
    answers, calls = iter(["", "", xml]), []

    def fake_adb(*args, **kw):
        calls.append(args)
        return next(answers) if args[:2] == ("exec-out", "cat") else ""

    s.adb = fake_adb
    assert s.dump(), "the third reading is used"
    assert sum(1 for c in calls if c[:3] == ("shell", "rm", "-f")) == 3
    # negative control: three empty readings give an empty screen, not an old one
    answers = iter(["", "", ""])
    assert s.dump() == []



def test_a_launch_that_aborts_right_after_install_is_tried_again(monkeypatch, tmp_path):
    """Run 49125148095: monkey aborted a moment after `adb install` ("Events injected: 0"), and the
    launch step failed although the app then opened. The launch now waits for the launcher activity
    to resolve and tries again; it still fails when every try aborts."""
    import argparse
    import importlib.util
    import sys
    sys.path.insert(0, str(ROOT / "scripts" / "emulator"))
    spec = importlib.util.spec_from_file_location("phone_smoke_launch", ROOT / "scripts" / "emulator" / "phone_smoke.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod.time, "sleep", lambda *_: None)
    s = mod.PhoneSmoke(argparse.Namespace(out=str(tmp_path)))
    aborted = "bash arg: 1\n** Monkey aborted due to error.\nEvents injected: 0\n"
    started = "bash arg: 1\nEvents injected: 1\n## Network stats: elapsed time=40ms\n"
    monkeys, calls = iter([aborted, started]), []

    def fake_adb(*args, **kw):
        calls.append(args)
        if "monkey" in args:
            return next(monkeys)
        if "resolve-activity" in args:
            return "care.ira.family/.MainActivity\n"
        return ""

    s.adb = fake_adb
    ok, out = s.launch()
    assert ok and "Events injected: 1" in out
    assert sum(1 for c in calls if "monkey" in c) == 2
    assert any("resolve-activity" in c for c in calls), "it waits for the launcher activity first"
    # negative control: a launch that aborts every time is still a failure
    monkeys = iter([aborted] * mod.PhoneSmoke.LAUNCH_TRIES)
    ok, out = s.launch()
    assert not ok and "aborted" in out
    assert mod.monkey_launched(started) and not mod.monkey_launched(aborted) and not mod.monkey_launched("")


# --------------------------------------------------------------------------- C-12.a, the paced reply

def _phone():
    import importlib.util as iu
    spec = iu.spec_from_file_location("phone_smoke_pace", ROOT / "scripts" / "emulator" / "phone_smoke.py")
    mod = iu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_streaming_is_shown_only_when_part_of_the_reply_came_first():
    p = _phone()
    lines = [{"at": 10.0}, {"at": 16.0}, {"at": 22.0}, {"at": 28.0}]   # three sentences, then the end
    part_first = [{"at": 12.0, "ira": ["talk-ira-1"]}, {"at": 30.0, "ira": ["talk-ira-1", "talk-ira-2", "talk-ira-3"]}]
    assert p.streaming_problems(part_first, lines) == []
    # Negative controls: a client that waits for the end shows everything at once, after the last line.
    all_at_end = [{"at": 12.0, "ira": []}, {"at": 29.0, "ira": ["talk-ira-1", "talk-ira-2", "talk-ira-3"]}]
    assert any("before the server had sent all" in x for x in p.streaming_problems(all_at_end, lines))
    lost = [{"at": 12.0, "ira": ["talk-ira-1"]}, {"at": 30.0, "ira": ["talk-ira-1"]}]
    assert any("ended with 1 of 3" in x for x in p.streaming_problems(lost, lines))
    assert p.streaming_problems([], [{"at": 1.0}]) != []
    assert p.ira_ids([{"resource-id": "care.ira.family:id/talk-ira-10"}, {"resource-id": "talk-ira-2"},
                      {"resource-id": "talk-you-0"}]) == ["talk-ira-2", "talk-ira-10"]


def test_the_phone_workflow_turns_the_demo_switch_on():
    wf = (ROOT / ".github" / "workflows" / "phone-emulator.yml").read_text(encoding="utf-8")
    assert "IRA_DEMO_FAULTS=1 IRA_CARE_DEMO_PORT=8000" in wf
    text = (ROOT / "scripts" / "emulator" / "phone_smoke.py").read_text(encoding="utf-8")
    assert '"talk_shown_as_it_streams"' in text and '"/_demo/pace"' in text


def _phone_voice():
    import importlib.util as iu
    spec = iu.spec_from_file_location("phone_smoke_voice", ROOT / "scripts" / "emulator" / "phone_smoke.py")
    mod = iu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_speech_engines_playback_is_found_by_its_uid_only():
    p = _phone_voice()
    assert p.package_uid("Packages:\n  Package [com.reecedunn.espeak] (abc):\n    userId=10187\n    pkg=Package{...}\n") == "10187"
    assert p.package_uid("Packages:\n  Package [com.reecedunn.espeak] (abc):\n    appId=10188\n") == "10188"
    audio = ("  players:\n  AudioPlaybackConfiguration piid:31 deviceIds:[2] u/pid:10187/5521 type:android.media.AudioTrack state:started\n"
             "  AudioPlaybackConfiguration piid:32 deviceIds:[2] u/pid:10190/6001 type:android.media.AudioTrack state:started\n")
    assert len(p.engine_played(audio, "10187")) == 1
    # Negative controls: another app's player, or no uid, is not the engine speaking.
    assert p.engine_played(audio, "10999") == [] and p.engine_played(audio, None) == []


def test_a_new_recording_file_is_found_and_other_files_are_not():
    p = _phone_voice()
    before = "files/settings.json\ncache/http-cache/abc\n"
    after = before + "cache/ExpoSpeechRecognition/recording-1.wav\n"
    assert sorted(set(p.audio_files(after)) - set(p.audio_files(before))) == ["cache/ExpoSpeechRecognition/recording-1.wav"]
    assert p.audio_files(before) == []
    assert p.bound_from("  * ServiceRecord{x u0 com.elishaazaria.sayboard/.services.SayboardRecognitionService}\n    client care.ira.family", "care.ira.family")
    assert not p.bound_from("ACTIVITY MANAGER SERVICES\n  (nothing)\n", "care.ira.family")


def test_the_phone_journey_installs_test_only_voice_pinned_and_checks_both_directions():
    wf = (ROOT / ".github" / "workflows" / "phone-emulator.yml").read_text(encoding="utf-8")
    assert '0a7822fec54d7f7ae759ffedc9afeaa77f809587b171fb2101998787821ec790  $RUNNER_TEMP/tts.apk' in wf
    assert '30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498  $RUNNER_TEMP/vosk-model.zip' in wf
    assert '60ced4454d13dbc837955cd95ccbf0614c9fbd1f42b33fb08be1f8956d116fa6  $RUNNER_TEMP/recogniser.apk' in wf
    assert "--tts-apk" in wf and "--recogniser-apk" in wf and "--recogniser-model" in wf
    src = (ROOT / "scripts" / "emulator" / "phone_smoke.py").read_text(encoding="utf-8")
    assert '"phone_reads_the_reply_aloud"' in src and '"phone_listens_once_and_keeps_no_recording"' in src


def test_audio_from_the_speech_engines_own_process_is_found_and_no_other():
    p = _phone_voice()
    log = ["D/AudioTrack( 8123): start(): track 0x7a stream 3", "D/AudioTrack( 7001): start(): track 0x1 stream 3",
           "I/TextToSpeech( 7001): Sucessfully bound to com.reecedunn.espeak"]
    assert p.engine_audio_lines(log, "8123") == ["D/AudioTrack( 8123): start(): track 0x7a stream 3"]
    assert p.engine_audio_lines(log, "") == [] and p.engine_audio_lines(log, "9999") == []


def test_the_recogniser_is_up_or_released_by_its_own_service_record():
    p = _phone_voice()
    up = "  * ServiceRecord{ab u0 com.elishaazaria.sayboard/.services.SayboardRecognitionService}\n    app=ProcessRecord{...}\n"
    assert p.recogniser_live(up)
    assert not p.recogniser_live("ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  (nothing)\n")
    assert not p.recogniser_live("  * ServiceRecord{x u0 com.elishaazaria.sayboard/.ime.IMEService}\n")


# ── every button (Task B, December 2026) ────────────────────────────────────

def test_a_press_must_change_the_screen_bring_up_what_it_promises_and_never_crash(kit):
    home = [node("Home", rid="tab-home"), node("Who sees what", rid="card-sharing"), node("Sharing and privacy", rid="home-sharing")]
    settings = [node("Settings", rid="tab-settings"), node("Appearance", rid="settings-appearance"), node("Accessibility", rid="settings-accessibility")]
    assert kit.screen_ids(home) == ["tab-home", "card-sharing", "home-sharing"]
    assert kit.screen_ids([node("x", rid=f"{PKG}:id/tab-home"), node("y", rid="tab-home")]) == ["tab-home"]   # qualified or bare, once
    out = kit.control_outcome(home, settings, expect="settings-appearance")
    assert out["ok"] and out["changed"] and out["expected_seen"] and out["crash"] is None
    # Negative controls: the same screen again is a dead button; the promised id missing fails; a crash word fails
    # even though the screen changed.
    assert kit.control_outcome(home, home)["ok"] is False and kit.control_outcome(home, home)["changed"] is False
    assert kit.control_outcome(home, settings, expect="mode-dark")["ok"] is False
    broken = kit.control_outcome(home, [node("Something went wrong", rid="error")])
    assert broken["ok"] is False and broken["crash"] == "Something went wrong"
    # A toggle that only changes words (a switch's state) still counts as a change.
    assert kit.control_outcome([node("High contrast off", rid="contrast")], [node("High contrast on", rid="contrast")])["ok"]


def test_the_phone_journey_presses_every_listed_control_as_each_account():
    text = (ROOT / "scripts/emulator/phone_smoke.py").read_text(encoding="utf-8")
    assert "def press_everything(" in text and 'self.step(f"every_button_{who}"' in text
    for who in ("family", "wearer", "carer"):
        assert f'self.press_everything("{who}"' in text, who
    # Every id the pass presses exists in the app's sources (a renamed testID would otherwise be a silent miss).
    sources = "".join(f.read_text(encoding="utf-8") for f in (ROOT / "mobile/src").rglob("*.tsx"))
    blocks = re.findall(r"_PRESSES: list\[tuple\] = \[(.*?)\n\]", text, re.S)   # the three press lists
    assert len(blocks) == 3
    listed = {m for b in blocks for m in re.findall(r'\("([a-z][a-z-]*[a-z])",', b)}   # the first field of every press tuple
    assert {"tab-care", "home-sharing", "settings-licences", "licences-back", "talk-speak", "watch-setup", "ask-now"} <= listed
    for rid in sorted(listed):
        # A literal testID, or a templated one (testID={`mode-${m}`}) whose value is a quoted word in the sources.
        head, _, tail = rid.partition("-")
        templated = f"testID={{`{head}-$" in sources and (f"'{tail}'" in sources or f'"{tail}"' in sources)
        assert f'testID="{rid}"' in sources or templated, rid


def test_each_account_presses_only_the_home_cards_it_has_and_reaches_the_licences_back_button():
    """Run 48198865088: the family pass pressed "Sharing and privacy" (home-sharing), a card only the wearer's
    home has, so it was never found and the settings controls after it were pressed on the wrong screen; and
    the licences screen's Back button sits under 1,157 paragraphs of notices, further than four swipes reach."""
    text = (ROOT / "scripts/emulator/phone_smoke.py").read_text(encoding="utf-8")
    experience = (ROOT / "mobile/src/model/experience.ts").read_text(encoding="utf-8")
    home_tab = (ROOT / "mobile/src/shell/HomeTab.tsx").read_text(encoding="utf-8")
    # Which home cards each experience has (mobile/src/model/experience.ts HOME_CARDS).
    cards_of = {who: set(re.findall(r"key: '([a-z_]+)'", body))
                for who, body in re.findall(r"\n  (wearer|family|carer): \[(.*?)\n  \]", experience, re.S)}
    assert set(cards_of) == {"wearer", "family", "carer"} and "sharing" in cards_of["wearer"] and "sharing" not in cards_of["family"]
    # Which card each home-* control is drawn on (mobile/src/shell/HomeTab.tsx render(key)).
    card_of_control = {}
    for key, body in re.findall(r"case '([a-z_]+)':(.*?)(?=\n      case '|\n    }\n)", home_tab, re.S):
        for rid in re.findall(r'testID="(home-[a-z-]+)"', body):
            card_of_control[rid] = key
    assert card_of_control["home-sharing"] == "sharing" and card_of_control["home-care"] == "person"
    for who in ("family", "wearer", "carer"):
        block = re.search(rf"{who.upper()}_PRESSES: list\[tuple\] = \[(.*?)\n\]", text, re.S).group(1)
        pressed = re.findall(r'\("(home-[a-z-]+)",', block)
        for rid in pressed:
            assert card_of_control[rid] in cards_of[who], f"{who} presses {rid}, drawn on the {card_of_control[rid]!r} card, which that home does not have"
    assert "home-sharing" in re.search(r"WEARER_PRESSES: list\[tuple\] = \[(.*?)\n\]", text, re.S).group(1), "the wearer's Sharing and privacy button is pressed"
    # The licences Back button is below the whole notices text: it is scrolled to with many flings, not four swipes.
    far_down = re.search(r"FAR_DOWN[^\n]*= \{(.*?)\}", text, re.S)
    assert far_down and '"licences-back"' in far_down.group(1)
    assert "swipes=FAR_DOWN.get(rid" in text


def test_a_press_that_only_changes_which_choice_is_selected_counts_as_a_change(kit):
    """Run 48204489053: Light and Follow the phone in Appearance were called dead buttons. Pressing one
    changes only which choice is selected (the same words, the same ids), so the selected state is
    compared too."""
    before = [node("Light", rid="mode-light"), node("Follow the phone", rid="mode-system", selected=True)]
    after = [node("Light", rid="mode-light", selected=True), node("Follow the phone", rid="mode-system")]
    assert kit.control_outcome(before, after)["ok"] and kit.control_outcome(before, after)["changed"]
    assert kit.control_outcome(before, before)["changed"] is False


def test_a_control_drawn_under_the_tab_bar_is_known_so_it_is_scrolled_clear_before_the_tap(kit):
    """Run 48204489053: the appearance section's Back to settings came on screen with its centre under the
    tab bar, so the tap landed on the Alerts tab and every settings control after it was looked for on the
    wrong screen. A control whose centre is level with or below the tab bar's top is under it."""
    tab = {**node("Home", rid="tab-home"), "bounds": "[0,2100][270,2250]"}
    low = {**node("Back to settings", rid="settings-back"), "bounds": "[40,2040][1040,2180]"}   # centre y 2110
    clear = {**node("Back to settings", rid="settings-back"), "bounds": "[40,1700][1040,1840]"}
    assert kit.under_tab_bar([tab, low], low) is True
    assert kit.under_tab_bar([tab, clear], clear) is False
    assert kit.under_tab_bar([clear], clear) is False, "no tab bar on screen: nothing is under it"
    text = (ROOT / "scripts/emulator/phone_smoke.py").read_text(encoding="utf-8")
    assert "under_tab_bar(" in text.split("def scroll_to_id(")[1].split("\n    def ")[0], "scroll_to_id lifts a control clear of the tab bar"


def test_a_control_cut_off_at_the_foot_of_the_screen_is_under_the_tab_bar_and_the_talk_step_scrolls_to_its_button(kit):
    """Run 48980119654 (the API 34 phone): once the medication reminder (D-158) joined the wearer's home, the
    Talk to IRA button sat just below the fold. uiautomator still listed it, clipped to the last few pixels
    of the list, with its centre above the tab bar's top, so nothing scrolled it clear and the tap found
    nothing (the Android 15 image leaves a few more pixels of it, which is why that leg passed). A control
    whose bottom edge reaches the tab bar, or that is thinner than any button this app draws, is under
    the tab bar too; and the talk step scrolls to its button before tapping, like every other press."""
    tab = {**node("Home", rid="tab-home"), "bounds": "[0,2100][270,2250]"}
    sliver = {**node("Talk to IRA", rid="home-talk"), "bounds": "[80,2080][1000,2086]"}    # centre y 2083: above the bar
    touching = {**node("Talk to IRA", rid="home-talk"), "bounds": "[80,1990][1000,2100]"}  # whole, its foot on the bar
    clear = {**node("Talk to IRA", rid="home-talk"), "bounds": "[80,1900][1000,2040]"}
    assert kit.under_tab_bar([tab, sliver], sliver) is True
    assert kit.under_tab_bar([tab, touching], touching) is True
    assert kit.under_tab_bar([tab, clear], clear) is False
    assert kit.under_tab_bar([sliver], sliver) is True, "a sliver is cut off whether or not the tab bar is on screen"
    text = (ROOT / "scripts/emulator/phone_smoke.py").read_text(encoding="utf-8")
    talk = text[text.index("# 8. The wearer talks to IRA"):text.index("wearer_talked_to_ira")]
    assert 'self.scroll_to_id("home-talk")' in talk, "the talk step scrolls to the button before tapping it"


def test_a_switch_that_only_changes_its_checked_state_counts_as_a_change_and_the_states_are_recorded(kit):
    """Run 48212842741: High contrast and Less motion were called dead buttons. A switch changes only its
    checked state (the same words, the same ids), so that is compared too, and the chosen and checked
    controls before and after are recorded so a dead button can be told from a dump that lagged."""
    before = [{**node("High contrast", rid="contrast"), "checked": "false"}, {**node("Less motion", rid="motion"), "checked": "false"}]
    after = [{**node("High contrast", rid="contrast"), "checked": "true"}, {**node("Less motion", rid="motion"), "checked": "false"}]
    out = kit.control_outcome(before, after)
    assert out["ok"] and out["changed"]
    assert out["checked_before"] == [] and out["checked_after"] == ["contrast"]
    assert kit.control_outcome(before, before)["changed"] is False
    chosen = kit.control_outcome([node("Light", rid="mode-light", selected=True)], [node("Light", rid="mode-light")])
    assert chosen["chosen_before"] == ["mode-light"] and chosen["chosen_after"] == []
    # A press that promises nothing in particular is given time to show its change before it is called dead.
    text = (ROOT / "scripts/emulator/phone_smoke.py").read_text(encoding="utf-8")
    loop = text[text.index("def press_everything("):text.index("def install_voice(")]
    assert 'self.wait_for(lambda n: control_outcome(before, n, expect)["ok"], 20 if expect else 8)' in loop


def test_a_press_may_promise_a_selection_and_a_press_that_changed_nothing_is_tried_once_more(kit):
    """Run 48227769496: the tap on Light did not take (the dump showed Follow the phone still selected; an
    emulator drops a tap now and then), so Follow the phone, pressed next, changed nothing and was called
    dead. A press can now promise which choice must be selected afterwards ("selected:mode-light"), and a
    press that changed nothing after its wait is tapped once more, with the number of taps recorded."""
    before = [node("Light", rid="mode-light"), node("Follow the phone", rid="mode-system", selected=True)]
    after = [node("Light", rid="mode-light", selected=True), node("Follow the phone", rid="mode-system")]
    assert kit.control_outcome(before, after, expect="selected:mode-light")["ok"]
    assert kit.control_outcome(before, after, expect="selected:mode-system")["expected_seen"] is False
    assert kit.control_outcome(before, after, expect="selected:mode-system")["ok"] is False
    text = (ROOT / "scripts/emulator/phone_smoke.py").read_text(encoding="utf-8")
    family = re.search(r"FAMILY_PRESSES: list\[tuple\] = \[(.*?)\n\]", text, re.S).group(1)
    assert '("mode-light", "selected:mode-light", "stay")' in family and '("mode-system", "selected:mode-system",' in family
    loop = text[text.index("def press_everything("):text.index("def install_voice(")]
    assert "taps" in loop and "for taps in (1, 2):" in loop


# --------------------------------------------------------------------------- D-142, My health reads Health Connect

def _health_screen(**overrides):
    p = _phone()
    nodes = [{"resource-id": f"care.ira.family:id/health-tile-{k}", "text": ""} for k in p.SAMPLE]
    nodes += [{"resource-id": "", "text": v} for v in p.SAMPLE.values()]
    nodes += [{"resource-id": "care.ira.family:id/spo2-note", "text": "A wellness reading, not for medical use."}]
    for k, v in overrides.items():
        nodes = [n for n in nodes if n["text"] != p.SAMPLE[k]] + ([{"resource-id": "", "text": v}] if v else [])
    return p, nodes


def test_my_health_is_read_only_when_every_sample_reading_is_shown():
    p, nodes = _health_screen()
    assert p.health_tile_problems(nodes) == []
    # Negative controls: a reading missing or wrong, the store or the permission screen shown, no SpO2 note.
    p, nodes = _health_screen(steps="—")
    assert p.health_tile_problems(nodes) == ["steps: '4,321 steps' not shown"]
    p, nodes = _health_screen(spo2="96 %")
    assert p.health_tile_problems(nodes) == ["spo2: '97 %' not shown"]
    assert "health-ask shown" in p.health_tile_problems(nodes + [{"resource-id": "x:id/health-ask"}])
    assert "health-no-store shown" in p.health_tile_problems(nodes + [{"resource-id": "x:id/health-no-store"}])
    p, nodes = _health_screen()
    assert p.health_tile_problems([n for n in nodes if "spo2-note" not in n["resource-id"]]) == ["no blood oxygen wellness note"]


def test_the_health_connect_writer_writes_the_sample_the_journey_expects():
    p = _phone()
    kt = (ROOT / "scripts/emulator/hc-writer/src/main/java/care/ira/testdata/healthconnect/WriteActivity.kt").read_text(encoding="utf-8")
    manifest = (ROOT / "scripts/emulator/hc-writer/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
    assert "count = 4321" in kt and "HeartRateRecord.Sample(end.minusSeconds(30), 72)" in kt
    assert "beatsPerMinute = 58" in kt and "Percentage(97.0)" in kt
    assert "end.minus(7, ChronoUnit.HOURS)" in kt and "end.minusSeconds(30 * 60)" in kt
    for kind in p.HC_KINDS:
        assert f"android.permission.health.WRITE_{kind}" in manifest
    assert "READ_" not in manifest
    # The family app asks for read access to the same kinds, and for nothing it could write with.
    app = (ROOT / "mobile/app.json").read_text(encoding="utf-8")
    for kind in p.HC_KINDS:
        assert f"android.permission.health.READ_{kind}" in app
    assert "android.permission.health.WRITE_" not in app


def test_an_expired_journey_sign_in_is_renewed_once_and_the_call_made_again(monkeypatch, tmp_path):
    """Run 48473492626: the iOS sign-in took 1099 s, the journey's own coordinator token (15 min) expired,
    and the next API call failed with 401. The journey now signs in again, once, and repeats the call."""
    import argparse
    import importlib.util
    import io
    import json
    import sys
    import urllib.error
    sys.path.insert(0, str(ROOT / "scripts" / "emulator"))
    spec = importlib.util.spec_from_file_location("phone_smoke_renew", ROOT / "scripts" / "emulator" / "phone_smoke.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    s = mod.PhoneSmoke(argparse.Namespace(out=str(tmp_path), api="http://care.invalid"))
    s.creds = {"workspace_id": "w1"}
    state = {"issued": 0, "valid": None, "logins": 0}

    class Answer(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout=60):
        if req.full_url.endswith("/auth/cloud/login"):
            state["issued"] += 1
            state["logins"] += 1
            state["valid"] = f"t{state['issued']}"
            return Answer(json.dumps({"access_token": state["valid"]}).encode())
        if req.get_header("Authorization") != f"Bearer {state['valid']}":
            raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error_code":"unauthenticated"}'))
        return Answer(b'{"ok": true}')

    monkeypatch.setattr(mod.urllib.request, "urlopen", urlopen)
    h = s.sign_in_api({"email": "c@example.com", "password": "x"})
    assert s.api("GET", "/api/v1/care/alerts/a1", None, h) == {"ok": True}
    state["valid"] = "expired-everything"          # the token runs out
    assert s.api("GET", "/api/v1/care/alerts/a1", None, h) == {"ok": True}
    assert state["logins"] == 2 and h["Authorization"] == "Bearer t2" and s.renewed_sign_ins == 1
    # negative controls: headers the journey did not sign in for are not renewed, and a renewal that
    # still gets 401 fails instead of looping
    with pytest.raises(RuntimeError, match="401"):
        s.api("GET", "/x", None, {"Authorization": "Bearer other"})
    monkeypatch.setattr(s, "sign_in_api", lambda login: {"Authorization": "Bearer never-valid"})
    state["valid"] = "gone"
    with pytest.raises(RuntimeError, match="401"):
        s.api("GET", "/x", None, h)


def test_my_health_scrolls_to_back_and_confirms_the_home_screen_after_reading():
    # Run 48535480377: after three swipes down the single tap on Back missed it, the app stayed on My health,
    # and the carer's and both button sweeps' sign-ins failed on that screen.
    src = (ROOT / "scripts" / "emulator" / "phone_smoke.py").read_text(encoding="utf-8")
    body = src[src.index("    def my_health(self)"):src.index("    def go_home(self)")]
    tail = body[body.index('self.step("health_connect_read"'):]
    assert 'self.scroll_to_id("health-back"' in tail and tail.index('self.scroll_to_id("health-back"') < tail.index('self.tap_id("health-back")')
    assert "self.go_home()" in tail and tail.index("self.go_home()") > tail.index('self.tap_id("health-back")')
    go_home = src[src.index("    def go_home(self)"):src.index("    def person_tab_presses")]
    assert 'find_id(nodes, "health-back")' in go_home


def _smoke(monkeypatch, tmp_path, screens: list[str]):
    """A PhoneSmoke whose screen readings come from `screens` in turn (the last one repeats), with
    every adb call recorded and no real sleeping."""
    import argparse
    import importlib.util
    import sys
    sys.path.insert(0, str(ROOT / "scripts" / "emulator"))
    spec = importlib.util.spec_from_file_location("phone_smoke_anr", ROOT / "scripts" / "emulator" / "phone_smoke.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod.time, "sleep", lambda *_: None)
    s = mod.PhoneSmoke(argparse.Namespace(out=str(tmp_path), ui_timeout=5))
    calls: list[tuple] = []
    left = list(screens)

    def fake_adb(*args, **kw):
        calls.append(args)
        if args[:2] == ("exec-out", "cat"):
            return left.pop(0) if len(left) > 1 else left[0]
        return ""

    s.adb = fake_adb
    return mod, s, calls


ANR = ('<hierarchy><node text="Messages isn\'t responding" package="android" bounds="[0,0][100,10]"/>'
       '<node text="Close app" package="android" bounds="[0,20][50,30]"/>'
       '<node text="Wait" package="android" bounds="[60,20][100,30]"/></hierarchy>')
HOME = '<hierarchy><node resource-id="tab-home" text="Home" package="care.ira.family" bounds="[0,0][10,10]"/></hierarchy>'


def test_another_apps_not_responding_dialog_is_answered_during_any_wait(monkeypatch, tmp_path):
    """Run 49041261124 (Android 15): the stock Messages app hung right after sign-in and its
    dialog covered the home screen, so family_signed_in failed although the app was fine. The
    sign-in screen already answered such a dialog; now every wait does: Wait the first time, the
    app brought back, and the recovery noted."""
    mod, s, calls = _smoke(monkeypatch, tmp_path, [ANR, HOME])
    nodes = s.wait_for(lambda n: mod.find_id(n, "tab-home") is not None, 5)
    assert mod.find_id(nodes, "tab-home") is not None
    taps = [c for c in calls if c[:3] == ("shell", "input", "tap")]
    assert taps == [("shell", "input", "tap", "80", "25")], "the Wait button, and only that"
    assert any(c[:3] == ("shell", "monkey", "-p") for c in calls), "the app is brought to the front"
    assert s.recoveries == 1


def test_our_own_dialog_and_an_ordinary_wait_are_left_alone(monkeypatch, tmp_path):
    ours = ANR.replace("Messages", "IRA CARE")
    mod, s, calls = _smoke(monkeypatch, tmp_path, [ours])
    s.wait_for(lambda n: mod.find_id(n, "tab-home") is not None, 0.01)
    assert not [c for c in calls if c[:3] == ("shell", "input", "tap")]
    assert s.recoveries == 0
    mod, s, calls = _smoke(monkeypatch, tmp_path, [HOME])
    s.wait_for(lambda n: mod.find_id(n, "tab-home") is not None, 5)
    assert not [c for c in calls if c[:3] == ("shell", "input", "tap")] and s.recoveries == 0


def test_recoveries_are_counted_across_the_whole_run(monkeypatch, tmp_path):
    """Three answers in all, Wait once and then Close app, wherever the dialog turns up; past that
    the wait just runs out, so a hung emulator cannot keep the journey tapping for ever."""
    mod, s, calls = _smoke(monkeypatch, tmp_path, [ANR, ANR, ANR, ANR, ANR])
    s.wait_for(lambda n: mod.find_id(n, "tab-home") is not None, 0.5)
    answered = [c for c in calls if c[:3] == ("shell", "input", "tap")]
    assert len(answered) == mod.MAX_RECOVERIES == s.recoveries
    assert [c[3:] for c in answered] == [("80", "25"), ("25", "25"), ("25", "25")], "Wait, then Close app"
