#!/usr/bin/env python3
"""Smoke journey for the watch app on a running emulator (or a device on adb).

    python3 scripts/emulator/watch_smoke.py --apk watch/app/build/outputs/apk/wearos/debug/app-wearos-debug.apk \\
        --out build/emulator-smoke [--serial emulator-5554] \\
        [--api http://127.0.0.1:8000 --credentials .demo/demo.local.json] \\
        [--steps medication,checkin,fall,help_during_fall,offline,reboot,permission,unpair,accessibility] \\
        [--until fall] [--api-only]

Without --api it installs the debug APK, launches the main activity and checks
the pairing screen is shown with its Pair button. With --api and a seed-format
credentials file it also does the care journey against that (demo) backend:
creates a pairing code for the first fictional person as the coordinator,
types it on the watch, grants the runtime permissions with `pm grant` (as a
person would on the permission screen), checks the home screen shows the Help
button, presses Help, and checks both the wrist ("Help request received") and
the server (a new open help_requested alert for that person). Those are the
eleven core steps; their names never change.

After them come the extended groups (GROUPS, chosen with --steps and cut short
with --until), each guarded so a failure records its steps and the journey
goes on: a medication reminder answered unclearly (nothing recorded) and then
confirmed in two steps; a check-in asked by a family member and answered by
touch; a synthetic fall (the debug build's broadcast receiver) whose countdown
lapses into one alert, with a second detection attached rather than a second
alert (D-092); Help pressed during a fall countdown (one alert) and the
responder's "on the way" on the wrist; Help answered "No, I'm fine" at "Do you need help?" (nothing
sent, the cancellation recorded on the server) and then "Yes, send help" (sent); a Help queued offline and
delivered once;
a reboot after which monitoring resumes and the queue drains; the sensor
permission revoked (shown and reported) and granted again; unpairing with its
warning, the dead token, and pairing again; and the accessibility of the
screens dumped on the way. Voice is never exercised: every answer is by touch.

--api-only runs the same groups without a device: the watch's side is played
over HTTP with a device token (ApiWrist), which proves every server call the
groups make against a running backend. It is a dry run of the API, not of the app.

The emulator reaches the host's 127.0.0.1 as 10.0.2.2, which is where the
debug build points (CARE_API_BASE_URL in watch/app/build.gradle.kts), so the
backend must listen on host port 8000.

Every step is timed. Screenshots (PNG), UI dumps, logcat and results.json go
to --out. Exit status 0 only if every step that ran passed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import collections
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

PERMISSIONS = ("android.permission.BODY_SENSORS", "android.permission.ACTIVITY_RECOGNITION",
               "android.permission.RECORD_AUDIO", "android.permission.POST_NOTIFICATIONS",
               "android.permission.ACCESS_FINE_LOCATION", "android.permission.ACCESS_COARSE_LOCATION",
               "android.permission.BODY_SENSORS_BACKGROUND")

#: The extended groups, in the order they run (later ones rely on earlier ones having tidied up).
#: The home column's Unpair button: its text, and the description Compose exposes in its place
#: (watch/.../ui/MainActivity.kt).
UNPAIR_BUTTON = ("Unpair watch", "Unpair this watch")
GROUPS = ("medication", "checkin", "fall", "help_during_fall", "help_confirm", "offline", "reboot", "server_errors", "permission", "visit", "storage",
          "storage_fault", "crash", "buttons", "unpair", "accessibility")
#: The buttons group (Task B, December 2026) presses every button no other group presses, each for its visible
#: result. On the pairing screen, before pairing (pairing_screen_buttons): the debug build's Test server screen
#: (testserver/TestServer.kt), its refusals (api/ServerAddress.kt) and the Keyboard button (ui/WatchKeyboard.kt).
#: On the paired watch (journey_buttons): About and its Back, Talk to IRA and the lines the service speaks
#: (service/CareForegroundService.talk), and the Not today choice of a medicine reminder.
TEST_SERVER_BUTTON = "Test server…"
TEST_SERVER_TITLE = "Test server"
TEST_SERVER_REFUSALS = ("Type the test server's https:// address.", "That is not an address.", "Start the address with https://",
                        "That address has no server name.", "No user name or password in the address.",
                        "Only the server's address, nothing after it.", "That port is not valid.", "Use an https:// address.")
NO_KEYBOARD_LINE = "No keyboard on this watch. Use the box above."
ABOUT_TITLE = "Open-source licences"
TALK_BUTTON = "Talk to IRA"
TALKING = "Talking…"
LISTENING_LINE = "I'm listening."
NOT_HEARD_LINE = "I didn't catch that. Press Talk and try again."
#: How long the watch listens after Talk (CareForegroundService.LISTEN_MS), in seconds.
LISTEN_S = 20
#: The debug build's storage-fault switch (src/debug StorageFaultReceiver, C-19.c).
STORAGE_FAULT_RECEIVER = "care.ira.watch.debug.StorageFaultReceiver"
STORAGE_FAULT_ACTION = "care.ira.watch.debug.STORAGE_FAULT"
#: Body fields that say where the person is or what they said (watch Outbox.SENSITIVE_FIELDS).
SENSITIVE_KEYS = ("location", "note", "text", "latitude", "longitude", "accuracy_m")
#: Groups that run only when named: "readings" needs a build with IRA_WATCH_SIMULATED_SENSORS=1 (E3.b);
#: "activity" needs the watch to report itself worn (the simulated build does) and fetches UCI HAR;
#: "second_wearer" needs readings on the watch to have something to keep apart (C-21.a).
#: "fall_doubt" (C-5.a, C-18.a) runs in the shorter simulated-sensor job: the full journey is near its hour.
#: "aosp_platform" needs the aosp flavour on a plain Android image (D1b, E2.j).
#: "recogniser" (C-17.a) installs an open recogniser, so it runs last, in the simulated-sensor job.
OPT_IN_GROUPS = ("readings", "activity", "second_wearer", "activity_hours", "fall_doubt", "aosp_platform", "recogniser")
#: The carer in the visit group (a fictional first name).
VISIT_CARER = "Uday"

#: The words the wrist shows (FaceText, SosState, the screens in MainActivity), matched by substring.
HELP_RECEIVED = "Help request received."
#: "Do you need help?" after the Help button (R10, D-169: watch HelpConfirm.screenLine), and its two buttons.
HELP_CONFIRM_LINE = "Do you need help?"
HELP_CONFIRM_YES = "Yes, send help"
HELP_CONFIRM_NO = "No, I'm fine"
#: The window the extended groups give the watch (seconds): long enough for slow UI dumps to reach No in time.
#: Every later Help tap in the groups is then sent after this much silence, inside their own waits.
JOURNEY_HELP_CONFIRM_S = 30
#: How long "Thank you." stays after an answer (CareForegroundService.THANK_YOU_MS).
THANK_YOU_S = 30
WAITING_FOR_CONNECTION = "Waiting for connection. Help request saved."
OFFLINE_LINE = "Offline: saving for later"
FALL_LINE = "Help in"
PAIR_TITLE = "Pair this watch"
PERMISSION_TITLE = "Background sensors"
UNPAIR_WARNING = "Unpair this watch? IRA will stop watching over you"
#: Unpairing.check while a fall countdown runs.
UNPAIR_REFUSED_FALL = "A fall check is running. Answer it first."
HELP_DESC = "Help. Tells your family"

#: The alert kinds the server counts as an SOS for the wrist (care/sos.py SOS_KINDS, the two the watch opens).
SOS_KINDS = ("help_requested", "suspected_fall")
#: Every alert kind the server shows on the wrist as an SOS state (care/sos.py SOS_KINDS, all of them): a
#: heart rate outside the range or a check-in with no answer and no movement draws "Help request received"
#: on the face just as a pressed Help does, so a face is quiet only when none of these is open.
WRIST_SOS_KINDS = ("help_requested", "suspected_fall", "heart_rate_outside_range", "no_answer_no_movement",
                   "off_wrist_during_check", "concerning_phrase", "missed_checkins", "inactivity")
UNRESOLVED = ("asking", "open", "escalating", "acknowledged")

#: The project's touch-target rule: every home-screen button is at least 44 dp tall
#: (watch/app/src/test/.../AccessibilityTest.kt); 48 px is the floor this journey also records.
MIN_TARGET_DP = 44
MIN_TARGET_PX_FLOOR = 48

#: The sensor permissions the permission group revokes and grants again (background first).
#: A position given to the emulator's GPS before Help (latitude, longitude): central London, fictional.
GPS_FIX = (51.5072, -0.1276)
#: The battery level set on the emulator for the battery-report check.
BATTERY_TEST_LEVEL = 23


def gps_matches(alert: dict, fix: tuple, tolerance: float = 0.01) -> bool:
    """True when the alert's stored location is within about a kilometre of the position given."""
    lat, lon = alert.get("location_latitude"), alert.get("location_longitude")
    return lat is not None and lon is not None and abs(float(lat) - fix[0]) <= tolerance and abs(float(lon) - fix[1]) <= tolerance


SENSOR_PERMISSIONS = ("android.permission.BODY_SENSORS_BACKGROUND", "android.permission.BODY_SENSORS")

#: The debug build's synthetic fall (watch/app/src/debug/.../SyntheticFallReceiver.kt).
FALL_ACTION = "care.ira.watch.debug.SYNTHETIC_FALL"
FALL_RECEIVER = "care.ira.watch.debug.SyntheticFallReceiver"

_NODE = re.compile(r"<node [^>]*>")
_ATTR = re.compile(r'([\w-]+)="([^"]*)"')


def parse_nodes(xml: str) -> list[dict]:
    """The attributes of every node in a `uiautomator dump`."""
    return [dict(_ATTR.findall(m.group(0))) for m in _NODE.finditer(xml)]


def find(nodes: list[dict], *, text: str | None = None, desc_prefix: str | None = None,
         cls: str | None = None) -> dict | None:
    for n in nodes:
        if text is not None and n.get("text") != text:
            continue
        if desc_prefix is not None and not n.get("content-desc", "").startswith(desc_prefix):
            continue
        if cls is not None and n.get("class") != cls:
            continue
        return n
    return None


#: How many times the smoke presses Pair again after "No connection. Try again." (see _run).
NO_CONNECTION_RETRIES = 3

#: How long to wait, after boot, for the emulator to reach the host (10.0.2.2) before the app is
#: launched. On GitHub's runners the guest's network can come up well after `sys.boot_completed`
#: (runs 45766023517 and 45902249975: the watch said "No connection" for 40 s with the host
#: unreachable from the guest); the app is only started once a ping to the host answers.
HOST_NETWORK_TIMEOUT_S = 120
HOST_ADDRESS = "10.0.2.2"


def host_reachable(probe_output: str) -> bool:
    """Whether a `ping -c 1` answered (toybox and busybox wordings)."""
    return "1 received" in probe_output or "1 packets received" in probe_output


def wait_for_host_network(probe, *, timeout_s: float = HOST_NETWORK_TIMEOUT_S, clock=time.monotonic,
                          sleep=time.sleep) -> tuple[bool, float]:
    """Call `probe()` (a ping to the host) until it answers or `timeout_s` passes.
    Returns (reachable, seconds waited)."""
    start = clock()
    while True:
        if host_reachable(probe()):
            return True, round(clock() - start, 1)
        if clock() - start >= timeout_s:
            return False, round(clock() - start, 1)
        sleep(3)


def queue_sent(queued: list[str], now: list[str]) -> bool:
    """True once none of the lines that were in the readings queue when the network came back is still
    on disk. The watch removes a line only after the server answered 200 for the batch holding it, so
    this is the proof that what was queued went; lines written since (the sensors keep sampling) are not
    waited for. Runs 49018775156 and 48998735901 waited for the file to be seen EMPTY at a 10 s poll and
    failed although every queued line had gone: with no heart-rate range on the watch (the rule locked,
    D-163) nothing uploads a sample at once, the file refills between the 60 s uploads, and the empty
    moment was never caught."""
    return not (set(queued) & set(now))


def app_crashes(crash_log: str, package: str) -> list[str]:
    """The crash-buffer lines that start a crash of this app's process."""
    return [ln.strip() for ln in crash_log.splitlines()
            if ("FATAL EXCEPTION" in ln or "Process: " in ln) and package in ln]


def crash_traces(crash_log: str, package: str, lines: int = 40) -> list[list[str]]:
    """Each crash of this app's process with the stack trace that follows it in the crash buffer, so a
    failed run says where the app broke (run 48298980489 had only "Process: care.ira.watch.debug")."""
    rows = crash_log.splitlines()
    traces: list[list[str]] = []
    for i, ln in enumerate(rows):
        if "Process: " in ln and package in ln:
            start = i - 1 if i > 0 and "FATAL EXCEPTION" in rows[i - 1] else i
            traces.append([r.strip() for r in rows[start:start + lines] if "AndroidRuntime" in r])
    return traces


def visible_text(nodes: list[dict]) -> list[str]:
    """The texts and descriptions on screen, in order, without blanks or repeats."""
    seen: list[str] = []
    for n in nodes:
        for key in ("text", "content-desc"):
            v = n.get(key, "").strip()
            if v and v not in seen:
                seen.append(v)
    return seen


def contains_text(nodes: list[dict], part: str) -> dict | None:
    """The first node whose text or description contains `part` (the wrist wraps and prefixes its words)."""
    for n in nodes:
        if part in n.get("text", "") or part in n.get("content-desc", ""):
            return n
    return None


def clickable_ancestor(xml: str, node: dict | None) -> dict | None:
    """The innermost clickable node whose bounds contain `node` (Compose puts the click on the
    Button, not on its Text)."""
    if node is None:
        return None
    x, y = centre(node)
    best = None
    for n in parse_nodes(xml):
        if n.get("clickable") != "true" or "bounds" not in n:
            continue
        x1, y1, x2, y2 = map(int, re.findall(r"\d+", n["bounds"]))
        if x1 <= x <= x2 and y1 <= y <= y2:
            area = (x2 - x1) * (y2 - y1)
            if best is None or area < best[0]:
                best = (area, n)
    return best[1] if best else None


def centre(node: dict) -> tuple[int, int]:
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", node["bounds"]))
    return (x1 + x2) // 2, (y1 + y2) // 2


def screen_size(wm_size: str) -> tuple[int, int] | None:
    """`adb shell wm size` → (width, height); the override size when one is set."""
    found = re.findall(r"(\d+)x(\d+)", wm_size or "")
    return (int(found[-1][0]), int(found[-1][1])) if found else None


def on_test_server(nodes: list[dict]) -> bool:
    """Whether the face shows the debug build's Test server screen: its title, or its Save button when the
    column has scrolled the title away (the pairing screen has no Save)."""
    return find(nodes, text=TEST_SERVER_TITLE) is not None or find(nodes, text="Save") is not None


def has_bounds(node: dict | None) -> bool:
    """Whether a dumped node takes up any space: a node laid out past the edge of a column that does not
    scroll is in the dump with bounds [0,0][0,0], and no tap can reach it."""
    b = bounds_of(node) if node is not None else None
    return b is not None and b[2] > b[0] and b[3] > b[1]


def on_screen(node: dict | None, size: tuple[int, int] | None) -> bool:
    """Whether a node's centre is inside the screen, away from the round face's bottom edge."""
    if node is None:
        return False
    if size is None:
        return True
    _, y = centre(node)
    return 0 < y < int(size[1] * 0.9)


# ── Pure helpers for the extended groups (unit-tested in tests/readiness) ────────────────────

def select_groups(groups: tuple[str, ...], steps: str | None, until: str | None, opt_in: tuple[str, ...] = ()) -> list[str]:
    """Which extended groups run, in their canonical order. `steps` is a comma list or "all";
    `until` cuts the list after that group. An unknown name is an error, not a silent skip.
    `opt_in` groups are valid names but never part of "all"; they run after the others."""
    order = tuple(groups) + tuple(opt_in)
    wanted = list(groups) if not steps or steps.strip() in ("", "all") else [s.strip() for s in steps.split(",") if s.strip()]
    unknown = [s for s in wanted if s not in order] + ([until] if until and until not in order else [])
    if unknown:
        raise ValueError(f"unknown step group(s) {unknown}; choose from {', '.join(order)}")
    groups = order
    chosen = [g for g in groups if g in wanted]
    if until:
        chosen = [g for g in chosen if groups.index(g) <= groups.index(until)]
    return chosen


def app_nodes(nodes: list[dict], package: str) -> list[dict]:
    """The nodes that belong to the app (the dump also holds the system bars and overlays)."""
    return [n for n in nodes if n.get("package") == package]


def bounds_of(node: dict) -> tuple[int, int, int, int] | None:
    found = re.findall(r"\d+", node.get("bounds", ""))
    return tuple(map(int, found[:4])) if len(found) == 4 else None


def _labelled(attrs: dict) -> bool:
    return bool(attrs.get("text", "").strip() or attrs.get("content-desc", "").strip())


def unlabelled_clickables(nodes: list[dict]) -> list[dict]:
    """Clickable nodes with neither text nor a content description: a screen reader would say
    nothing for them. A text field is excluded: its label is the hint beside it. Flat form, for
    callers without the XML; `unlabelled_clickables_xml` also accepts a label on a child."""
    out = []
    for n in nodes:
        if n.get("clickable") != "true" or n.get("class") == "android.widget.EditText":
            continue
        if not _labelled(n):
            out.append({k: n.get(k) for k in ("class", "bounds", "resource-id")})
    return out


def unlabelled_clickables_xml(xml: str, package: str) -> list[dict]:
    """The app's clickable nodes that neither carry a label nor contain one. Compose puts a card's
    or a row's `clickable` on the container and its words on a child node; a screen reader reads
    the child, so such a container is labelled (run 45905347211 flagged every card this way)."""
    import xml.etree.ElementTree as ET

    out = []
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return out
    for el in root.iter("node"):
        a = el.attrib
        if a.get("package") != package or a.get("clickable") != "true" or a.get("class") == "android.widget.EditText":
            continue
        if _labelled(a) or any(_labelled(child.attrib) for child in el.iter("node") if child is not el):
            continue
        out.append({k: a.get(k) for k in ("class", "bounds", "resource-id")})
    return out


def small_targets(nodes: list[dict], min_px: int) -> list[dict]:
    """Labelled clickable nodes (the buttons) narrower or shorter than `min_px` on screen. The
    project's rule (AccessibilityTest) is about buttons; a clickable row or card whose words are
    on a child is not a button and its height is its content's."""
    out = []
    for n in nodes:
        if n.get("clickable") != "true" or not _labelled(n):
            continue
        b = bounds_of(n)
        if b is None:
            continue
        w, h = b[2] - b[0], b[3] - b[1]
        if w <= 0 or h <= 0:
            continue
        if w < min_px or h < min_px:
            out.append({"text": n.get("text"), "content-desc": n.get("content-desc", "")[:40], "bounds": n.get("bounds"),
                        "width": w, "height": h})
    return out


def density_dpi(wm_density_output: str) -> int | None:
    """The dpi from `wm density` ("Physical density: 320", with an override line when one is set)."""
    m = re.search(r"Override density: (\d+)", wm_density_output) or re.search(r"Physical density: (\d+)", wm_density_output)
    return int(m.group(1)) if m else None


def min_target_px(dpi: int | None, dp: int = MIN_TARGET_DP) -> int:
    """`dp` in pixels at this density; the 48 px floor when the density is unknown or tiny."""
    px = round(dp * dpi / 160) if dpi else 0
    return max(px, MIN_TARGET_PX_FLOOR)


def boot_completed(getprop_output: str) -> bool:
    return getprop_output.strip() == "1"


def service_running(dumpsys_output: str, package: str) -> bool:
    """Whether the care foreground service is among the package's running services."""
    return any("CareForegroundService" in ln and package in ln for ln in dumpsys_output.splitlines())


#: The debug build's receiver that closes the open activity estimate now (debug/ActivityHourReceiver.kt).
ACTIVITY_HOUR_RECEIVER = "care.ira.watch.debug.ActivityHourReceiver"
ACTIVITY_HOUR_ACTION = "care.ira.watch.debug.CLOSE_ACTIVITY_HOUR"
#: Google's own services: none may be on the plain-Android (AOSP) image the aosp flavour runs on.
GOOGLE_SERVICE_PACKAGES = ("com.google.android.gms", "com.google.android.gsf", "com.android.vending",
                           "com.google.android.wearable.app", "com.google.android.wearable.healthservices")
MAIN_ACTIVITY = "care.ira.watch.ui.MainActivity"


def google_services_on(packages_listing: str) -> list[str]:
    """Google service packages in `pm list packages` output."""
    have = {ln.strip().removeprefix("package:") for ln in packages_listing.splitlines() if ln.strip()}
    return sorted(p for p in GOOGLE_SERVICE_PACKAGES if p in have)


def keyguard_showing(window_dump: str) -> bool | None:
    """Whether the lock screen is up, from `dumpsys window` or `dumpsys activity activities`: older
    releases print mKeyguardShowing, Android 13 and later a per-display keyguardShowing (run
    46334367889 found neither spelling in `dumpsys window` alone on API 34)."""
    m = re.search(r"(?i)\bm?keyguard_?showing[=:]\s*(true|false)", window_dump)
    return None if m is None else m.group(1).lower() == "true"


#: Rounds of the walking recording (32 s each at 25 Hz) played before the activity line is looked for.
ACTIVITY_LINE_ROUNDS = 6
ACTIVITY_LINE_EXTRA_ROUNDS = 3


#: The debug build's spoken answer (watch/app/src/debug/.../SpokenAnswerReceiver.kt): words the
#: countdown "hears" in place of the speech recogniser, which the emulator does not have.
SPOKEN_RECEIVER = "care.ira.watch.debug.SpokenAnswerReceiver"
SPOKEN_ACTION = "care.ira.watch.debug.SPOKEN_ANSWER"
#: C-5.a: a negative, a doubt and trouble, each of which must leave the countdown running.
NOT_OK_ANSWERS = ("no", "I don't know", "I'm okay but I feel dizzy")
#: How long after an answer the countdown is checked to be still running.
ANSWER_SETTLE_S = 6
#: Margin over EngineSpeaker.limitFor for an utterance's end line to be logged (main-thread hop).
SPEECH_SLACK_MS = 2_000


def spoken_broadcast(package: str, text: str) -> list[str]:
    """The adb shell arguments that hand words to the countdown in the debug build. The text is
    quoted for the device shell (adb joins the arguments into one command line)."""
    quoted = "'" + text.replace("'", "'\\''") + "'"
    return ["shell", "am", "broadcast", "-n", f"{package}/{SPOKEN_RECEIVER}", "-a", SPOKEN_ACTION, "--es", "text", quoted]


_SPEECH = re.compile(r"^\s*(\d+(?:\.\d+)?)\s.*?IraSpeech\s*:\s*(.*)$")


def speech_events(logcat: str, since_s: float = 0.0) -> list[dict]:
    """The watch's IraSpeech lines (Speaker.kt) from `logcat -v epoch`, at or after `since_s`."""
    out = []
    for line in logcat.splitlines():
        m = _SPEECH.match(line)
        if not m or float(m.group(1)) < since_s:
            continue
        t, msg = float(m.group(1)), m.group(2).strip()
        kv = dict(re.findall(r"(\w+)=(\S+)", msg))
        out.append({"t": t, "what": msg.split()[0] if msg else "", **kv})
    return out


_LISTEN = re.compile(r"^\s*(\d+(?:\.\d+)?)\s.*?IraListen\s*:\s*(.*)$")


def listen_events(logcat: str, since_s: float = 0.0) -> list[dict]:
    """The watch's IraListen lines (voice/Listener.kt) from `logcat -v epoch`, at or after `since_s`."""
    out = []
    for line in logcat.splitlines():
        m = _LISTEN.match(line)
        if not m or float(m.group(1)) < since_s:
            continue
        msg = m.group(2).strip()
        out.append({"t": float(m.group(1)), "what": msg.split()[0] if msg else "", **dict(re.findall(r"(\w+)=(\S+)", msg))})
    return out


def listen_sessions(events: list[dict]) -> list[dict]:
    """One row per recogniser the watch created: when, how it ended, whether it was destroyed."""
    sessions: dict[str, dict] = {}
    for e in events:
        sid = e.get("id")
        if sid is None:
            continue
        s = sessions.setdefault(sid, {"id": sid, "created": None, "started": False, "ready": False, "ended_by": None,
                                      "destroyed": None})
        if e["what"] == "create":
            s["created"] = e["t"]
        elif e["what"] == "start":
            s["started"] = True
        elif e["what"] == "ready":
            s["ready"] = True
        elif e["what"] == "error" and s["ended_by"] is None:
            s["ended_by"] = f"error {e.get('code')}"
        elif e["what"] == "result" and s["ended_by"] is None:
            s["ended_by"] = "result"
        elif e["what"] == "cancel" and s["ended_by"] is None:
            s["ended_by"] = "cancelled by the watch"
        elif e["what"] == "destroy":
            s["destroyed"] = e["t"]
    return sorted(sessions.values(), key=lambda s: (s["created"] is None, s["created"] or 0))


def listen_problems(sessions: list[dict]) -> list[str]:
    """C-17.a from the watch's own lines: every recogniser created was started and destroyed, and the
    next one was created only after the previous one was destroyed (one at a time)."""
    problems = []
    for s in sessions:
        if s["created"] is None:
            problems.append(f"session {s['id']}: events without a create")
        if not s["started"]:
            problems.append(f"session {s['id']}: never started")
        if s["destroyed"] is None:
            problems.append(f"session {s['id']}: never destroyed")
    for a, b in zip(sessions, sessions[1:]):
        if a["destroyed"] is not None and b["created"] is not None and b["created"] < a["destroyed"]:
            problems.append(f"session {b['id']} was created before session {a['id']} was destroyed")
    return problems


def recogniser_live(dumpsys: str) -> bool:
    """`dumpsys activity services <recogniser package>` shows the recognition service running (bound).

    Since Android 12 the system server binds to the recognition service on the app's behalf
    (SpeechRecognitionManagerService), so the binding names the system, not the watch app (run 46580081128).
    What the journey can see from outside is whether the service is up while the watch listens and gone
    after the watch destroys its recogniser."""
    if "(nothing)" in dumpsys or "ServiceRecord" not in dumpsys:
        return False
    return "RecognitionService" in dumpsys


#: Open speech recognisers the journey may install on an image without one (test only, never shipped):
#: package -> its RecognitionService component.
RECOGNISERS = {"com.elishaazaria.sayboard": "com.elishaazaria.sayboard/.services.SayboardRecognitionService"}
#: Where the Sayboard build reads Vosk models from (its Constants.getModelsDirectory, per locale).
RECOGNISER_MODEL_DIR = "/sdcard/Android/data/com.elishaazaria.sayboard/files/Models/en-US"
#: The Talk button's description (MainActivity).
TALK_DESC = "Talk to IRA"


#: Open text-to-speech engines the journey may install on an image without one (test only, never shipped).
TTS_ENGINES = ("com.reecedunn.espeak", "com.github.olga_yakovleva.rhvoice.android")


def tts_package(pm_list: str) -> str | None:
    """The first known open TTS engine in `pm list packages` output, or None."""
    installed = {l.strip().removeprefix("package:") for l in pm_list.splitlines()}
    return next((p for p in TTS_ENGINES if p in installed), None)


CAPTION_DESC = "IRA said: "


def caption_node(nodes: list[dict]) -> dict | None:
    """The caption of IRA's speech on the face (FaceText.caption, MainActivity), or None."""
    return next((n for n in nodes if (n.get("content-desc") or "").startswith(CAPTION_DESC)), None)


def main_line_above(nodes: list[dict], caption: dict | None) -> dict | None:
    """C-25.a: the face's main line, shown in the same dump as the caption, above it and not overlapping it
    (the caption sits under the main line, below I'm OK and Help so they never move, and never replaces it). None when there is no caption, or no such line."""
    cb = bounds_of(caption) if caption else None
    if cb is None:
        return None
    above = []
    for n in nodes:
        b = bounds_of(n)
        text = (n.get("text") or "").strip()
        if n is caption or b is None or not text or text == (caption.get("text") or "").strip():
            continue
        if b[3] <= cb[1] and b[0] < cb[2] and cb[0] < b[2]:   # wholly above, sharing columns
            above.append((cb[1] - b[3], n))
    # The nearest such line, so a title further up the screen is not taken for the main line (run 46624329025,
    # AOSP image: the first line above was "IRA CARE"). The face draws the caption directly under the main line.
    return min(above, key=lambda x: x[0])[1] if above else None


def not_ended_as_ok(alert: dict, countdown_shown: bool) -> bool:
    """C-5.a: an answer that is a negative, a doubt or trouble never ends the fall countdown as OK. Either
    the countdown is still asking, or it has run out into the alert (outcome no_answer). With a speech
    engine on the image the spoken prompts take real time, so the third answer can land after the
    countdown ran out (job 142108571397), which is just as safe."""
    status, outcome = alert.get("status"), (alert.get("details") or {}).get("outcome", alert.get("outcome"))
    if status == "asking":
        return countdown_shown
    return status in ("open", "escalating", "acknowledged") and outcome == "no_answer"


def speech_settle_s(events: list[dict], device_now: float, margin_s: float = 3.0, cap_s: float = 35.0) -> float:
    """Seconds to wait so that the last accepted sentence has had its whole time limit (plus a margin)."""
    starts = [e for e in events if e["what"] == "start" and e.get("accepted") == "true"]
    if not starts:
        return 0.0
    last = starts[-1]
    due = last["t"] + int(last.get("limit_ms", "0")) / 1000.0 + margin_s
    return max(0.0, min(cap_s, due - device_now))


def speech_engine_absent(events: list[dict]) -> bool:
    """The engine reported it could not start and nothing was ever spoken: the image has no engine."""
    return any(e["what"] == "not" for e in events) and not any(e["what"] in ("ready", "start") for e in events)


def speech_problems(events: list[dict]) -> list[str]:
    """C-18.a from the watch's own lines: the engine was ready; every sentence ended (done, stopped
    or an error) within its time limit; one sentence at a time; and every volume raised for a
    louder sentence was put back to what it was."""
    problems = []
    if not any(e["what"] == "ready" for e in events):
        problems.append("the text-to-speech engine never reported ready")
    starts = [e for e in events if e["what"] == "start" and e.get("accepted") == "true"]
    if not starts:
        problems.append("no sentence was accepted by the engine")
    ends = {e.get("id"): e for e in events if e["what"] == "end"}
    stops = [e for e in events if e["what"] == "stop"]
    previous_end = None
    for i, st in enumerate(starts):
        limit_s = int(st.get("limit_ms", "0")) / 1000.0
        end = ends.get(st.get("id"))
        # A stop belongs to the sentence in flight: after its start, before the next one's.
        upto = starts[i + 1]["t"] if i + 1 < len(starts) else float("inf")
        stop = next((x for x in stops if st["t"] <= x["t"] < upto), None)
        finished = min([x["t"] for x in (end, stop) if x is not None], default=None)
        if finished is None:
            problems.append(f"sentence {st.get('id')} never ended")
            continue
        if finished - st["t"] > limit_s + SPEECH_SLACK_MS / 1000.0:
            problems.append(f"sentence {st.get('id')} ran {finished - st['t']:.1f} s, over its {limit_s:.1f} s limit")
        if previous_end is not None and st["t"] < previous_end:
            problems.append(f"sentence {st.get('id')} started before the one before it ended")
        previous_end = finished
    vols = [e for e in events if e["what"] == "volume"]
    if not vols:
        problems.append("no louder sentence changed the volume")
    for raised, restored in zip(vols[0::2], vols[1::2]):
        if restored.get("to") != raised.get("from"):
            problems.append(f"volume raised from {raised.get('from')} but put back to {restored.get('to')}")
    if len(vols) % 2:
        problems.append("a raised volume was never put back")
    return problems


def activity_hour_broadcast(package: str) -> list[str]:
    return ["shell", "am", "broadcast", "-n", f"{package}/{ACTIVITY_HOUR_RECEIVER}", "-a", ACTIVITY_HOUR_ACTION]


def fall_broadcast(package: str, peak_g: float, still_seconds: int, impact_at_ms: int) -> list[str]:
    """The adb shell arguments that inject a synthetic fall into the debug build."""
    return ["shell", "am", "broadcast", "-n", f"{package}/{FALL_RECEIVER}", "-a", FALL_ACTION,
            "--ef", "peak_g", str(peak_g), "--ei", "still_seconds", str(still_seconds), "--el", "impact_at", str(impact_at_ms)]


def storage_fault_broadcast(package: str, on: bool) -> list[str]:
    """The adb shell arguments that turn the debug build's storage fault on or off."""
    return ["shell", "am", "broadcast", "-n", f"{package}/{STORAGE_FAULT_RECEIVER}", "-a", STORAGE_FAULT_ACTION,
            "--ez", "on", "true" if on else "false"]


def position_strings(fix: tuple[float, float]) -> list[str]:
    """The fix's latitude and longitude cut to three decimals, as they would appear in any stored copy."""
    return [f"{v:.4f}"[:-1] for v in fix]


def plain_line_problems(lines: list[str]) -> list[str]:
    """What is wrong with the unsealed (`p1:`) lines of a store, for a watch whose key failed: every
    unsealed line must be a minimised urgent event (degraded, no sensitive field in its body)."""
    problems = []
    for line in lines:
        if not line.startswith("p1:"):
            continue
        try:
            event = json.loads(line[3:])
        except ValueError:
            problems.append("an unsealed line that is not an event")
            continue
        if not event.get("degraded"):
            problems.append(f"an unsealed {event.get('kind')} line not marked degraded")
        try:
            body = json.loads(event.get("body") or "{}")
        except ValueError:
            body = {}
        leaked = sorted(k for k in SENSITIVE_KEYS if k in body)
        if leaked:
            problems.append(f"an unsealed {event.get('kind')} line keeps {', '.join(leaked)}")
    return problems


def sos_alerts(alerts: list[dict], person_id: str) -> list[dict]:
    """The person's unresolved SOS alerts (the ones the wrist shows a state for)."""
    return [a for a in alerts if str(a.get("person_id")) == str(person_id) and a.get("kind") in SOS_KINDS
            and a.get("status") in UNRESOLVED]


def wrist_alerts(alerts: list[dict], person_id: str) -> list[dict]:
    """The person's unresolved alerts of every kind the wrist shows an SOS state for (WRIST_SOS_KINDS)."""
    return [a for a in alerts if str(a.get("person_id")) == str(person_id) and a.get("kind") in WRIST_SOS_KINDS
            and a.get("status") in UNRESOLVED]


def new_alerts(before_ids: set, alerts: list[dict]) -> list[dict]:
    """Alerts (not notices) that were not there before."""
    return [a for a in alerts if str(a.get("id")) not in before_ids and a.get("severity") != "notice"]


def new_records(before_ids: set, alerts: list[dict], kind: str) -> list[dict]:
    """Records of one kind that were not there before, notices included: "No, I'm fine" is recorded as a
    resolved `help_cancelled` notice (R10, D-169), which `new_alerts` leaves out (run 49107033735)."""
    return [a for a in alerts if str(a.get("id")) not in before_ids and a.get("kind") == kind]


def detections(alert: dict | None) -> list[dict]:
    return list(((alert or {}).get("details") or {}).get("detections") or [])


def taken_doses(events: list[dict], medication_id: str) -> list[dict]:
    """The doses recorded as taken for this medicine: after an unclear answer there must be none (C-1)."""
    return [e for e in events if str(e.get("medication_id")) == str(medication_id) and e.get("status") == "taken"]


def watch_dose(events: list[dict], medication_id: str, checkin_id: str) -> dict | None:
    """The taken dose the watch's confirmation wrote: through the check-in named, so its provenance
    is the wrist's own answer (confirmed_via "checkin", source "self_report"), never a carer's word."""
    for e in taken_doses(events, medication_id):
        if str(e.get("checkin_id")) == str(checkin_id) and e.get("confirmed_via") == "checkin" and e.get("source") == "self_report":
            return e
    return None


def checkin_for_reminder(checkins: list[dict], reminder_id: str, statuses: tuple[str, ...],
                         exclude: tuple[str, ...] = ()) -> dict | None:
    """The newest check-in asking about this reminder in one of `statuses`, not among `exclude` ids."""
    rows = [c for c in checkins if str(c.get("reminder_id")) == str(reminder_id) and c.get("status") in statuses
            and str(c.get("id")) not in exclude]
    rows.sort(key=lambda c: str(c.get("scheduled_at")), reverse=True)
    return rows[0] if rows else None


def responder_line(name: str) -> str:
    """What the wrist says once a responder is on the way (SosState.OnTheWay)."""
    return f"{name} is on the way."


def arrived_line(name: str) -> str:
    """What the wrist says once that responder has arrived (SosState.Arrived)."""
    return f"{name} has arrived."


#: What the wrist says once a carer has closed the help request (SosState.Closed).
SOS_CLOSED = "This is now resolved."


def face_text(countdown: int | None, sos_text: str | None, question: str | None, last_answer: str | None, online: bool,
              visit_text: str | None = None) -> str:
    """FaceText.main: the countdown, Help, a question, then "No connection" (never hidden), the thank-you
    (for THANK_YOU_S after an answer), a carer's visit, and "All well"."""
    if countdown is not None:
        return f"Did you fall? Are you OK?\nHelp in {countdown} s"
    if sos_text:
        return sos_text
    if question:
        return question
    if not online:
        return "No connection.\nHelp is saved and sent when it is back."
    if last_answer is not None:
        return "Thank you."
    if visit_text:
        return visit_text
    return "All well"


#: The runtime's lines for each uiautomator dump the journey itself takes; they filled the whole tail of the
#: watch's log in job 148846284675 and hid the lines that said why a screen closed.
UIAUTOMATOR_NOISE = ("RuntimeInit uid 2000", "Using default boot image", "Leaving lock profiling enabled",
                     "uiautomator.Launcher", "Shutting down VM")


def uiautomator_noise(line: str) -> bool:
    return "AndroidRuntime" in line and any(k in line for k in UIAUTOMATOR_NOISE)


def unpair_refusal(urgent_pending: int, sos_state: str | None, countdown: int | None) -> str | None:
    """Unpairing.check: why unpairing is refused now, or None when it is allowed."""
    if countdown is not None:
        return UNPAIR_REFUSED_FALL
    if urgent_pending > 0:
        return ("One urgent message is still being sent. Unpair once it has gone." if urgent_pending == 1
                else f"{urgent_pending} urgent messages are still being sent. Unpair once they have gone.")
    if sos_state not in (None, "idle", "closed", "asking"):
        return "Your Help request is still open. Unpair once it is closed."
    return None


#: UCI HAR (CC BY 4.0, UCI 240), fetched by the activity group with this pin (scripts/training/fall_model_v2.py).
HAR_URL = "https://archive.ics.uci.edu/static/public/240/human+activity+recognition+using+smartphones.zip"
HAR_SHA256 = "c00b803081a5c797cd5e4b83700a9810b38d53d9d84e01917e090e1fdbc81031"
HAR_WALKING = 1
STANDARD_GRAVITY = 9.80665


def har_walking(zip_path: str, seconds: float = 32.0) -> list[tuple[float, float, float, float, float, float]]:
    """One subject's walking from UCI HAR as (ax, ay, az in g, gx, gy, gz in rad/s) at 50 Hz: the first
    window whole, then the new half of each next window (they overlap by half). Standard library only."""
    import io
    import zipfile
    outer = zipfile.ZipFile(zip_path)
    inner = [n for n in outer.namelist() if n.endswith(".zip")]
    z = zipfile.ZipFile(io.BytesIO(outer.read(inner[0]))) if inner else outer

    def rows(name):
        n = next(x for x in z.namelist() if x.endswith(name))
        return [[float(v) for v in line.split()] for line in z.read(n).decode().splitlines() if line.strip()]
    act = [int(r[0]) for r in rows("/y_train.txt")]
    sub = [int(r[0]) for r in rows("/subject_train.txt")]
    first = next(i for i, a in enumerate(act) if a == HAR_WALKING)
    idx = [i for i in range(first, len(act)) if act[i] == HAR_WALKING and sub[i] == sub[first]]
    chans = [rows(f"Inertial Signals/total_acc_{a}_train.txt") for a in "xyz"] + \
            [rows(f"Inertial Signals/body_gyro_{a}_train.txt") for a in "xyz"]
    out: list = []
    for k, i in enumerate(idx):
        lo = 0 if k == 0 else 64
        out += [tuple(c[i][j] for c in chans) for j in range(lo, 128)]
        if len(out) >= seconds * 50:
            break
    return out


def visit_text_of(visit: dict | None) -> str | None:
    """VisitState.text(), from the server's `visit` (care/visits.py watch_state). The API-only wrist shows the
    planned time in UTC; the watch shows it in its own zone."""
    v = visit or {}
    name = v.get("carer_name") or "Your carer"
    if v.get("state") == "here":
        return f"{name} is here."
    if v.get("state") in ("expected", "late"):
        at = (v.get("planned_start") or "")[11:16]
        return f"{name} is coming at {at}." if at else f"{name} is coming today."
    return None


def sos_text_of(state: str | None, responder_name: str | None) -> str | None:
    """SosState.fromServer(...).text(): the server's word, never the watch's guess."""
    name = responder_name or "Someone"
    return {"received": HELP_RECEIVED, "on_the_way": responder_line(name), "arrived": arrived_line(name),
            "closed": SOS_CLOSED}.get(state or "idle", None if state in (None, "idle", "asking") else HELP_RECEIVED)


def reminder_buttons(reminder_kind: str | None) -> list[str]:
    """ReminderButtons.choices: the labels a reminder shows instead of "I'm OK"."""
    if reminder_kind is None:
        return []
    if reminder_kind in ("medication", "hydration"):
        return ["Done", "Later", "Not today"]
    return ["Done", "Later"]


def iso_now(offset_s: float = 0) -> str:
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=offset_s)).isoformat()


# ── The two wrists: the emulator over adb, or the watch's calls over HTTP ───────────────────

class AdbWrist:
    """The watch app on the emulator, through adb and uiautomator dumps."""

    def __init__(self, smoke: "Smoke"):
        self.s = smoke
        self.a = smoke.a

    def snapshot(self, label: str) -> dict:
        nodes = self.s.dump()
        self.s.save_dump(label)
        return {"screenshot": self.s.shot(label), "dump": f"ui_{label}.xml", "visible": visible_text(nodes)[:30]}

    def visible(self) -> list[str]:
        return visible_text(self.s.dump())

    def wait_text(self, part: str, timeout: float) -> dict | None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            n = contains_text(self.s.dump(), part)
            if n is not None:
                return n
            time.sleep(3)
        return None

    def tap(self, *labels: str) -> str | None:
        """Taps the first of `labels` on screen (exact text, or a description prefix); the label hit, or None."""
        nodes = self.s.dump()
        for label in labels:
            n = find(nodes, text=label) or find(nodes, desc_prefix=label)
            if n is not None:
                target = clickable_ancestor(self.s.last_xml, n) or n
                # The face can change between the dump and the tap (a question answered, an SOS
                # state arriving): look once more, and only tap a label that is still there, in
                # the same place, so a tap meant for Done never lands on Help.
                again = self.s.dump()
                n2 = find(again, text=label) or find(again, desc_prefix=label)
                if n2 is None:
                    return None
                target2 = clickable_ancestor(self.s.last_xml, n2) or n2
                if target2.get("bounds") != target.get("bounds"):
                    target = target2
                self.s.adb("shell", "input", "tap", *map(str, centre(target)))
                return label
        return None

    def home(self, timeout: float) -> bool:
        self.s.adb("shell", "am", "start", "-n", f"{self.a.package}/care.ira.watch.ui.MainActivity", timeout=300, check=False)
        return self.s.wait_for_app_screen(timeout, desc_prefix=HELP_DESC) is not None

    def scroll_to_text(self, *parts: str, swipes: int = 3) -> dict | None:
        """Scroll the face until one of `parts` is drawn, as text or description (uiautomator dumps
        only what is on screen; the home column's last rows, Unpair watch and About, sit below the
        fold: run 45910155640; Compose merges a button's text into its description, so the Unpair
        button shows only "Unpair this watch. ...": run 45994124214)."""
        def look():
            nodes = self.s.dump()
            return next((n for n in (contains_text(nodes, p) for p in parts) if n is not None), None)
        size = screen_size(self.s.adb("shell", "wm", "size", check=False))
        for _ in range(swipes + 1):
            n = look()
            if n is not None:
                # Drawn, but on the round face's bottom edge, where a tap can miss (run 48204489053): a short
                # swipe lifts it, up to three times, when the column scrolls. A node with empty bounds (laid
                # out past the bottom of a column that does not scroll, run 48217125002: About) is not
                # reachable, and is not returned as if it were; a button that is drawn at the edge, even
                # below the lift line, is returned and tapped (run 48227769496: Unpair watch… lives there).
                for _ in range(3):
                    if on_screen(n, size):
                        return n
                    self.s.adb("shell", "input", "swipe", "227", "300", "227", "180", "300")
                    time.sleep(1.5)
                    n = look() or n
                return n if has_bounds(n) else None
            self.s.adb("shell", "input", "swipe", "227", "400", "227", "120", "300")
            time.sleep(1.5)
        return look()

    def inject_fall(self, peak_g: float, still_seconds: int, impact_at_ms: int) -> bool:
        out = self.s.adb(*fall_broadcast(self.a.package, peak_g, still_seconds, impact_at_ms), timeout=120, check=False)
        return "Broadcast completed" in out

    def network(self, on: bool) -> None:
        state = "enable" if on else "disable"
        for svc in ("wifi", "data"):
            self.s.adb("shell", "svc", svc, state, timeout=60, check=False)

    def reboot(self, timeout: float) -> float:
        """Reboots the device and waits for boot_completed; the seconds it took (or raises)."""
        t0 = time.time()
        subprocess.run([self.a.adb, "-s", self.a.serial, "reboot"], capture_output=True, timeout=120)
        time.sleep(10)
        subprocess.run([self.a.adb, "-s", self.a.serial, "wait-for-device"], capture_output=True, timeout=timeout)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if boot_completed(self.s.adb("shell", "getprop", "sys.boot_completed", timeout=60, check=False)):
                self.s.prepare_device()
                return round(time.time() - t0, 1)
            time.sleep(5)
        raise RuntimeError(f"the device did not finish booting within {timeout} s")

    def set_permission(self, permission: str, granted: bool) -> dict:
        r = subprocess.run([self.a.adb, "-s", self.a.serial, "shell", "pm", "grant" if granted else "revoke", self.a.package, permission],
                           capture_output=True, text=True, timeout=120)
        return {"permission": permission, "granted": granted, "ok": r.returncode == 0, "error": r.stderr.strip()[:160]}

    def service_running(self) -> bool:
        return service_running(self.s.adb("shell", "dumpsys", "activity", "services", self.a.package, timeout=120, check=False), self.a.package)

    def density(self) -> int | None:
        return density_dpi(self.s.adb("shell", "wm", "density", timeout=60, check=False))

    def pair(self, code: str, dev: dict, prefix: str = "") -> bool:
        return self.s.type_code_and_pair(code, dev, prefix)


class ApiWrist:
    """The watch app's server-facing behaviour, played over HTTP with a device token (--api-only).

    It keeps the little the app keeps: the outbox (sent in order, with idempotency keys, held
    while offline), the open question and its buttons, the fall countdown with its incident id
    (FallCountdown's rules for a second detection), and the SOS state the server reports. What
    it "shows" is computed from those the way the screens compute it. No voice, no sensors.
    """

    def __init__(self, smoke: "Smoke"):
        self.s = smoke
        self.token: str | None = None
        self.old_token: str | None = None
        self.device_id: str | None = None
        self.paired = False
        self.permission = True
        self.online = True
        self.outbox: list[dict] = []
        self.question: str | None = None
        self.checkin: dict | None = None
        self.last_answer: str | None = None
        self.last_answer_at = 0.0
        self.acknowledged_visits: set[str] = set()
        self.countdown: dict | None = None
        self.countdown_s = 30
        self.sos: dict = {}
        self.screen = "pairing"
        self.calls: list[dict] = []

    # The device API, as CareApi makes the calls.
    def call(self, method: str, path: str, body=None, key: str | None = None, token: str | None = None):
        if not self.online:
            return None, "offline"
        headers = {"X-Device-Token": token or self.token or ""}
        if key:
            headers["X-Idempotency-Key"] = key
        code, out = self.s.api_status(method, path, body, headers)
        self.calls.append({"method": method, "path": path, "status": code})
        return code, out

    def enqueue(self, kind: str, path: str, body: dict, key: str | None = None) -> None:
        key = key or str(uuid.uuid4())
        if not any(e["key"] == key for e in self.outbox):
            self.outbox.append({"kind": kind, "path": path, "body": body, "key": key})
        self.drain()

    def drain(self) -> bool:
        for event in list(self.outbox):
            code, _ = self.call("POST", event["path"], event["body"], key=event["key"])
            if code is None:
                return False
            if code == 401:
                self.on_unauthorised()
                return False
            self.outbox.remove(event)   # success or a definite refusal: the server has answered
        return True

    def on_unauthorised(self) -> None:
        self.old_token, self.token, self.paired, self.screen = self.token, None, False, "pairing"

    def refresh(self) -> None:
        if not self.paired:
            return
        if self.countdown and time.time() >= self.countdown["deadline"]:
            inc = self.countdown["incident"]
            self.countdown = None
            self.enqueue("help", "/api/v1/care/devices/me/help", {"via": "fall", "incident_id": inc}, key=f"fall-{inc}-help")
        if not self.online:
            return
        self.drain()
        code, me = self.call("GET", "/api/v1/care/devices/me")
        if code == 401:
            return self.on_unauthorised()
        if code == 200:
            self.sos = me.get("sos") or {}
            visit = self.sos.get("visit") or {}
            if visit.get("state") == "here" and visit.get("visit_id") and visit["visit_id"] not in self.acknowledged_visits:
                ack, _ = self.call("POST", f"/api/v1/care/devices/me/visits/{visit['visit_id']}/acknowledge", {})
                if ack == 200:
                    self.acknowledged_visits.add(visit["visit_id"])
            self.countdown_s = int((me.get("fall") or {}).get("fall_countdown_s") or 30)
        if self.question is None:
            code, due = self.call("GET", "/api/v1/care/devices/me/checkins/due")
            if code == 200 and (due or {}).get("checkin"):
                self.checkin = due["checkin"]
                self.question = self.checkin["question_text"]

    def sos_text(self) -> str | None:
        if any(e["kind"] == "help" for e in self.outbox):
            return "Sending…" if self.online else WAITING_FOR_CONNECTION
        return sos_text_of(self.sos.get("state"), self.sos.get("responder_name"))

    def countdown_left(self) -> int | None:
        return max(0, int(self.countdown["deadline"] - time.time() + 0.999)) if self.countdown else None

    def visible(self) -> list[str]:
        if self.screen == "pairing" or not self.paired:
            return [PAIR_TITLE, "Pair"]
        if not self.permission:
            return [PERMISSION_TITLE, "Allow"]
        if self.screen == "unpair":
            refused = unpair_refusal(sum(1 for e in self.outbox if e["kind"] in ("help", "fall_ok", "checkin_answer")),
                                     self.sos.get("state"), self.countdown_left())
            if refused:
                return [refused, "Keep paired"]
            return ["Unpair this watch? IRA will stop watching over you, and your family and carers will be told.", "Keep paired", "Unpair"]
        sos_active = self.sos_text() is not None and self.sos.get("state") not in (None, "idle", "closed") or self.outbox
        kind = (self.checkin or {}).get("question_kind") if (self.checkin or {}).get("reminder_id") else None
        if self.last_answer is not None and time.time() - self.last_answer_at >= THANK_YOU_S:
            self.last_answer = None
        out = [face_text(self.countdown_left(), self.sos_text(), self.question, self.last_answer, self.online,
                         visit_text_of(self.sos.get("visit")))]
        if not self.online:
            out.append(OFFLINE_LINE)
        buttons = reminder_buttons(kind) if self.countdown is None and not sos_active else []
        out += buttons or ["I'm OK"]
        out.append("Help")
        if self.screen == "about":
            return [ABOUT_TITLE, "Back"]
        talking = time.time() < getattr(self, "talk_until", 0.0)
        if talking:
            out.append(CAPTION_DESC + LISTENING_LINE)
        elif time.time() < getattr(self, "talk_caption_until", 0.0):
            out.append(CAPTION_DESC + NOT_HEARD_LINE)
        if self.question is None and self.countdown is None:
            out.append(TALKING if talking else TALK_BUTTON)
            if self.sos.get("state") in (None, "idle") and not self.outbox and not talking:
                out += ["Unpair watch…", "About"]
        return out

    def snapshot(self, label: str) -> dict:
        return {"visible": self.visible(), "api_only": True}

    def wait_text(self, part: str, timeout: float) -> dict | None:
        deadline = time.time() + timeout
        while True:
            self.refresh()
            for t in self.visible():
                if part in t:
                    return {"text": t}
            if time.time() >= deadline:
                return None
            time.sleep(2)

    def tap(self, *labels: str) -> str | None:
        self.refresh()
        shown = self.visible()
        label = next((lb for lb in labels if any(t == lb or t.startswith(lb) for t in shown)), None)
        if label is None:
            return None
        choice = {"Done": "done", "Later": "later", "Not today": "skip"}.get(label)
        if choice and self.checkin:
            self.answer({"text": "", "via": "button", "choice": choice}, label)
        elif label == "I'm OK":
            if self.countdown:
                inc = self.countdown["incident"]
                self.countdown = None
                self.enqueue("fall_ok", "/api/v1/care/devices/me/fall/ok", {"incident_id": inc}, key=f"fall-{inc}-ok")
            elif self.checkin:
                self.answer({"text": "", "via": "button"}, "I'm OK")
        elif label == "Help":
            if self.countdown:
                inc = self.countdown["incident"]
                self.countdown = None
                self.enqueue("help", "/api/v1/care/devices/me/help", {"via": "fall", "incident_id": inc}, key=f"fall-{inc}-help")
            else:
                self.enqueue("help", "/api/v1/care/devices/me/help", {"via": "button"})
        elif label in ("Unpair watch…", "Unpair this watch"):
            self.screen = "unpair"
        elif label in ("Keep paired", "Back"):
            self.screen = "home"
        elif label == "About":
            self.screen = "about"
        elif label == TALK_BUTTON:
            # CareForegroundService.talk with no recogniser: "I'm listening.", nothing heard, the not-heard line.
            self.talk_until = time.time() + 4
            self.talk_caption_until = self.talk_until + 8
        elif label == "Unpair":
            code, _ = self.call("POST", "/api/v1/care/devices/me/unpair", {})
            if code in (200, 401):
                self.on_unauthorised()
        return label

    def answer(self, body: dict, label: str) -> None:
        cid = self.checkin["id"]
        self.question, self.checkin, self.last_answer, self.last_answer_at = None, None, label, time.time()
        self.enqueue("checkin_answer", f"/api/v1/care/devices/me/checkins/{cid}/answer", body)

    def home(self, timeout: float) -> bool:
        self.screen = "home"
        self.refresh()
        return self.paired and self.permission

    def inject_fall(self, peak_g: float, still_seconds: int, impact_at_ms: int) -> bool:
        """FallCountdown.suspectedFall: a new incident, the same impact seen twice, or a separate
        detection attached to the running incident (D-092)."""
        if self.countdown is None:
            inc = str(uuid.uuid4())
            self.countdown = {"incident": inc, "deadline": time.time() + self.countdown_s, "impact": impact_at_ms, "detections": 1}
            self.enqueue("fall_started", "/api/v1/care/devices/me/fall",
                         {"peak_g": peak_g, "still_seconds": still_seconds, "incident_id": inc, "detection": 1}, key=f"fall-{inc}-d1")
            return True
        if abs(impact_at_ms - self.countdown["impact"]) <= 1500:
            return True
        n = self.countdown["detections"] + 1
        self.countdown["detections"] = n
        inc = self.countdown["incident"]
        self.enqueue("fall_started", "/api/v1/care/devices/me/fall",
                     {"peak_g": peak_g, "still_seconds": still_seconds, "incident_id": inc, "detection": n}, key=f"fall-{inc}-d{n}")
        return True

    def network(self, on: bool) -> None:
        self.online = on
        if on:
            self.drain()

    def reboot(self, timeout: float) -> float:
        # BootReceiver: the service comes back and drains what the outbox held.
        self.question, self.checkin, self.countdown = None, None, None
        self.drain()
        return 0.0

    def set_permission(self, permission: str, granted: bool) -> dict:
        self.permission = granted
        code, _ = self.call("POST", "/api/v1/care/devices/me/report", {"readings": [], "background_sensor_permission": granted})
        return {"permission": permission, "granted": granted, "ok": code == 200, "error": "" if code == 200 else f"report answered {code}"}

    def service_running(self) -> bool:
        return self.paired

    def density(self) -> int | None:
        return None

    def pair(self, code: str, dev: dict, prefix: str = "") -> bool:
        t0 = time.time()
        status, body = self.call("POST", "/api/v1/care/devices/pair", {"pairing_code": code, "app_version": "api-only"}, token="")
        ok = status == 200 and isinstance(body, dict) and bool(body.get("device_token"))
        if ok:
            self.token, self.device_id, self.paired, self.screen = body["device_token"], body["id"], True, "home"
        return self.s.step(f"{prefix}paired", ok, t0, api_only=True, status=status,
                           server_device_id=body.get("id") if isinstance(body, dict) else None)


def fetch_pinned(url: str, path: str, sha256: str) -> str:
    """Download once to `path` (outside the repository) and refuse anything but the pinned bytes."""
    import hashlib
    p = Path(path)
    if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != sha256:
        with urllib.request.urlopen(url, timeout=300) as r:
            p.write_bytes(r.read())
    got = hashlib.sha256(p.read_bytes()).hexdigest()
    if got != sha256:
        raise RuntimeError(f"{url}: sha256 {got} is not the pinned {sha256}")
    return path


class EmulatorConsole:
    """The emulator's console (telnet on its port), for sensor values at a steady rate: one adb call
    per value is too slow and too uneven for 25 Hz."""
    def __init__(self, sock):
        self.sock = sock

    @staticmethod
    def connect(serial: str) -> "EmulatorConsole | None":
        import os
        import socket
        try:
            port = int(serial.split("-")[-1])
            sock = socket.create_connection(("127.0.0.1", port), timeout=10)
            sock.settimeout(2)
            token = Path(os.path.expanduser("~/.emulator_console_auth_token"))
            c = EmulatorConsole(sock)
            c._drain()
            if token.exists():
                c.send(f"auth {token.read_text().strip()}")
                c._drain()
            return c
        except Exception:  # noqa: BLE001
            return None

    def _drain(self) -> None:
        try:
            self.sock.recv(65536)
        except Exception:  # noqa: BLE001
            pass

    def send(self, line: str) -> None:
        self.sock.sendall((line + "\n").encode())
        self.sock.setblocking(False)
        try:
            self.sock.recv(65536)
        except Exception:  # noqa: BLE001
            pass
        self.sock.setblocking(True)
        self.sock.settimeout(2)

    def close(self) -> None:
        try:
            self.sock.sendall(b"quit\n")
            self.sock.close()
        except Exception:  # noqa: BLE001
            pass


class Smoke:
    def reset_network(self, wait_s: float = 60) -> dict:
        """Airplane mode on, then off, then wait (up to `wait_s`) for the host to answer a ping."""
        self.adb("shell", "cmd", "connectivity", "airplane-mode", "enable", timeout=60, check=False)
        time.sleep(3)
        self.adb("shell", "cmd", "connectivity", "airplane-mode", "disable", timeout=60, check=False)
        ok, waited = wait_for_host_network(
            lambda: self.adb("shell", "ping", "-c", "1", "-W", "2", HOST_ADDRESS, timeout=30, check=False), timeout_s=wait_s)
        return {"host_back": ok, "seconds": round(waited, 1)}

    def __init__(self, a):
        self.a = a
        self.out = Path(a.out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.steps: list[dict] = []
        self.shot_n = 0
        self.dumps: dict[str, str] = {}
        self.wrist = None

    def adb(self, *args, timeout=300, check=True, binary=False):
        r = subprocess.run([self.a.adb, "-s", self.a.serial, *args], capture_output=True, timeout=timeout)
        if check and r.returncode != 0:
            raise RuntimeError(f"adb {' '.join(args)} failed: {r.stderr.decode(errors='replace')[:400]}")
        return r.stdout if binary else r.stdout.decode(errors="replace")

    def step(self, name: str, ok: bool, t0: float, **info) -> bool:
        rec = {"step": name, "ok": bool(ok), "seconds": round(time.time() - t0, 1), **info}
        self.steps.append(rec)
        print(json.dumps(rec, default=str), flush=True)
        return ok

    def shot(self, label: str) -> str:
        self.shot_n += 1
        name = f"{self.shot_n:02d}_{label}.png"
        (self.out / name).write_bytes(self.adb("exec-out", "screencap", "-p", binary=True, timeout=120))
        return name

    def dump(self) -> list[dict]:
        # /data/local/tmp, not /sdcard: a watch image has no shared storage the shell can read back.
        self.last_dump_output = self.adb("shell", "uiautomator", "dump", "/data/local/tmp/ui.xml",
                                         timeout=180, check=False).strip()
        xml = self.adb("exec-out", "cat", "/data/local/tmp/ui.xml", timeout=60, check=False)
        self.last_xml = xml
        return parse_nodes(xml)

    def keyboard_shown(self) -> bool:
        out = self.adb("shell", "dumpsys", "input_method", timeout=60, check=False)
        return "mInputShown=true" in out or "mIsInputViewShown=true" in out

    def diagnose(self, label: str) -> dict:
        """What the device shows when a UI step fails, printed into the job log as well as saved,
        because the uploaded artefacts are not always reachable by whoever reads the result."""
        nodes = parse_nodes(getattr(self, "last_xml", ""))
        focus = self.adb("shell", "dumpsys", "window", "displays", timeout=60, check=False)
        crash = self.adb("logcat", "-d", "-b", "crash", timeout=60, check=False)
        app_log = self.adb("logcat", "-d", "-t", "400", timeout=60, check=False)
        info = {
            "label": label,
            "uiautomator": getattr(self, "last_dump_output", "")[-300:],
            "visible_text": visible_text(nodes)[:40],
            "packages_on_screen": sorted({n.get("package", "") for n in nodes} - {""}),
            "clickable": [{k: n.get(k) for k in ("text", "class", "bounds", "enabled")}
                          for n in nodes if n.get("clickable") == "true"][:12],
            "keyboard_shown": self.keyboard_shown(),
            "focus": [ln.strip() for ln in focus.splitlines() if "mCurrentFocus" in ln or "mFocusedApp" in ln][:4],
            "crash": crash.strip().splitlines()[-25:],
            "app_errors": [ln for ln in app_log.splitlines() if " E " in ln or "FATAL" in ln][-25:],
        }
        (self.out / f"diagnosis_{label}.json").write_text(json.dumps(info, indent=2) + "\n")
        print(json.dumps({"diagnosis": info}), flush=True)
        return info

    def wait_for(self, timeout: float, **kw) -> dict | None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            n = find(self.dump(), **kw)
            if n is not None:
                return n
            time.sleep(3)
        return None

    def app_in_front(self) -> bool:
        focus = self.adb("shell", "dumpsys", "window", "displays", timeout=60, check=False)
        return any(self.a.package in ln for ln in focus.splitlines() if "mCurrentFocus" in ln)

    def wait_for_app_screen(self, timeout: float, max_relaunch: int = 3, **kw) -> dict | None:
        """wait_for, but if Wear OS puts its own screen in front of the app (the watch face or
        the charging clock, as runs 45755139976 and 45762586497 showed), bring the app back, at
        most `max_relaunch` times, each one noted in the log."""
        deadline = time.time() + timeout
        relaunched = 0
        while time.time() < deadline:
            node = self.wait_for(min(30, max(1, deadline - time.time())), **kw)
            if node is not None:
                return node
            if relaunched < max_relaunch and not self.app_in_front():
                relaunched += 1
                self.adb("shell", "am", "start", "-n", f"{self.a.package}/care.ira.watch.ui.MainActivity",
                         timeout=120, check=False)
                print(json.dumps({"note": f"another screen was in front of the app; brought it back ({relaunched})"}),
                      flush=True)
        return None

    def save_dump(self, label: str) -> None:
        xml = getattr(self, "last_xml", "")
        self.dumps[label] = xml
        (self.out / f"ui_{label}.xml").write_text(xml)

    def api(self, method: str, path: str, body=None, headers=None, form=False):
        """A call that must succeed; the status and the server's words are in the error when it does not."""
        status, out = self.api_status(method, path, body, headers, form)
        if status == 401 and headers is not None and "Authorization" in headers and any(
                headers is h for h in (getattr(self, "h", None), getattr(self, "fam_h", None)) if h is not None):
            # The journey outlives an access token (run 46143245120: 401 after 35 minutes); sign in again,
            # as the dashboard and the app do, and retry once.
            self.renew_sessions()
            status, out = self.api_status(method, path, body, headers, form)
        if status is None or status >= 400:
            raise RuntimeError(f"{method} {path} answered {status}: {str(out)[:300]}")
        return out

    def api_status(self, method: str, path: str, body=None, headers=None, form=False):
        """(status, decoded body); a refusal is an answer here, not an exception."""
        h = dict(headers or {})
        data = None
        if body is not None:
            if form:
                data = urllib.parse.urlencode(body).encode()
                h["Content-Type"] = "application/x-www-form-urlencoded"
            else:
                data = json.dumps(body).encode()
                h["Content-Type"] = "application/json"
        req = urllib.request.Request(self.a.api + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read() or b"null")
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                return exc.code, json.loads(raw or b"null")
            except ValueError:
                return exc.code, raw.decode(errors="replace")[:300]

    def prepare_device(self) -> None:
        # A fresh emulator: mark setup done (the Wear setup wizard otherwise holds
        # the app's task back), keep the screen on and wake it. The emulator reports that
        # it is on a charger, and Wear OS then puts its charging clock (sysui
        # ChargingActivity) over every app (run 45755139976); report it unplugged, as a
        # watch on a wrist is. `stayon true` keeps the screen on without a charger.
        for cmd in ("settings put secure user_setup_complete 1", "settings put global device_provisioned 1",
                    "dumpsys battery unplug", "dumpsys battery set status 3",
                    "svc power stayon true", "settings put system screen_off_timeout 2147483647",
                    "input keyevent KEYCODE_WAKEUP",
                    # D1.f: location on, as on a watch the wearer set up; the GPS fix is given below.
                    "cmd location set-location-enabled true", "settings put secure location_mode 3"):
            self.adb("shell", cmd, timeout=120, check=False)
        self.adb("emu", "geo", "fix", str(GPS_FIX[1]), str(GPS_FIX[0]), timeout=60, check=False)

    def wait_for_host(self) -> tuple[bool, float]:
        """The guest can reach the host (the development server's address) before the app starts."""
        return wait_for_host_network(
            lambda: self.adb("shell", "ping", "-c", "1", "-W", "2", HOST_ADDRESS, timeout=30, check=False))

    def run(self) -> int:
        try:
            return self._run()
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            # The device stopped answering (on a slow emulator, often system_server
            # restarting): a failed step with the reason, not a crash.
            self.step("device_error", False, time.time(), error=str(exc)[:400])
            return self.finish()

    def renew_sessions(self) -> None:
        """New access tokens for the coordinator and the family member, written into the same header
        dictionaries every caller holds."""
        creds = self.creds
        for key, headers in (("coordinator", self.h), ("family", self.fam_h)):
            if headers is None:
                continue
            l = (next(x for x in creds["logins"] if x.get("role") == "workspace_admin") if key == "coordinator"
                 else next(x for x in creds["logins"] if x.get("key") == "family"))
            code, tok = self.api_status("POST", "/auth/cloud/login", {"email": l["email"], "password": l["password"]}, form=True)
            if code == 200:
                headers["Authorization"] = f"Bearer {tok['access_token']}"
        self.sessions_renewed = getattr(self, "sessions_renewed", 0) + 1

    def login(self) -> None:
        """The coordinator's and the family member's sessions, and the person the journey is about."""
        creds = json.loads(Path(self.a.credentials).read_text())
        self.creds = creds
        coord = next(l for l in creds["logins"] if l.get("role") == "workspace_admin")
        tok = self.api("POST", "/auth/cloud/login", {"email": coord["email"], "password": coord["password"]}, form=True)
        self.h = {"Authorization": f"Bearer {tok['access_token']}", "X-Workspace-ID": creds["workspace_id"]}
        self.person = creds["people"][0]
        fam = next((l for l in creds["logins"] if l.get("key") == "family"), None)
        self.fam_h, self.family_name = None, None
        if fam is not None:
            tok = self.api("POST", "/auth/cloud/login", {"email": fam["email"], "password": fam["password"]}, form=True)
            self.fam_h = {"Authorization": f"Bearer {tok['access_token']}", "X-Workspace-ID": creds["workspace_id"]}
            self.family_name = fam.get("name")

    def _run(self) -> int:
        a = self.a
        pkg = a.package
        props = {k: self.adb("shell", "getprop", k).strip() for k in
                 ("ro.build.fingerprint", "ro.build.version.sdk", "ro.product.cpu.abi", "ro.build.characteristics",
                  "sys.boot_completed")}
        (self.out / "device.json").write_text(json.dumps(props, indent=2) + "\n")
        print(json.dumps({"device": props}), flush=True)

        t0 = time.time()
        self.prepare_device()
        host_up, waited = self.wait_for_host() if a.api else (None, 0.0)
        self.step("prepare_device", True, t0, host_reachable=host_up, host_network_wait_s=waited)

        if a.tts_apk:
            # Test only: an open text-to-speech engine for an image that has none (C-18.a; the Wear OS
            # emulator image carries none, runs 46335730946 and 46344718743). Installed and made the
            # default before the app starts its speech, so the app's own lines say what it did with it.
            t0 = time.time()
            r = subprocess.run([a.adb, "-s", a.serial, "install", "-r", a.tts_apk], capture_output=True, text=True, timeout=900)
            engine = tts_package(self.adb("shell", "pm", "list", "packages", check=False))
            if engine:
                self.adb("shell", "settings", "put", "secure", "tts_default_synth", engine, check=False)
            chosen = self.adb("shell", "settings", "get", "secure", "tts_default_synth", check=False).strip()
            self.step("tts_engine_installed", r.returncode == 0 and engine is not None and chosen == engine, t0,
                      engine=engine, default_engine=chosen, output=(r.stdout + r.stderr).strip()[-200:])
        t0 = time.time()
        if a.skip_install:
            listed = self.adb("shell", "pm", "path", pkg, check=False)
            if not self.step("already_installed", "package:" in listed, t0):
                return self.finish()
        else:
            r = subprocess.run([a.adb, "-s", a.serial, "install", "-r", a.apk], capture_output=True, text=True, timeout=1800)
            if not self.step("install", r.returncode == 0 and "Success" in r.stdout, t0, output=r.stdout.strip()[-200:]):
                return self.finish()

        self.adb("logcat", "-c", check=False)
        # A larger log buffer, so the journey's later checks still find the app's early lines (the speech
        # engine starts at the first sentence, near the start; run 46335730946 found none an hour later).
        self.adb("logcat", "-G", "16M", check=False)
        t0 = time.time()
        out = self.adb("shell", "am", "start", "-W", "-n", f"{pkg}/care.ira.watch.ui.MainActivity", timeout=300)
        total = re.search(r"TotalTime: (\d+)", out)
        self.step("launch", "Status: ok" in out or total is not None, t0,
                  total_time_ms=int(total.group(1)) if total else None, am_start=out.strip()[-300:])

        t0 = time.time()
        title = self.wait_for_app_screen(a.ui_timeout, text=PAIR_TITLE)
        # Pair sits below the code, the hint and the typed-code field; on a small round face it starts
        # below the fold (run 148110835620 saw the field as the last row), so scroll to it first, then
        # swipe back so the screenshot shows the screen as it opens.
        pair_btn = self.bring_into_view(text="Pair") if title else None
        if pair_btn is not None:
            size = screen_size(self.adb("shell", "wm", "size", check=False))
            if size is not None:
                w, h = size
                self.adb("shell", "input", "swipe", str(w // 2), str(int(h * 0.3)), str(w // 2), str(int(h * 0.9)), "300", check=False)
                time.sleep(1)
        self.save_dump("pairing")
        shot = self.shot("pairing_screen")
        if not self.step("pairing_screen_shown", title is not None and pair_btn is not None, t0, screenshot=shot):
            return self.finish()
        if not a.api:
            return self.finish()
        groups = select_groups(GROUPS, a.steps, a.until, OPT_IN_GROUPS)
        if "buttons" in groups:
            # The pairing screen's other buttons are only reachable before pairing.
            self.pairing_screen_buttons()

        # ── The care journey against the backend ─────────────────────────────
        self.login()
        person = self.person
        h = self.h
        t0 = time.time()
        dev = self.api("POST", f"/api/v1/care/people/{person['id']}/devices", {"platform": "wearos"}, h)
        code = dev["pairing_code"]
        self.step("pairing_code_created", bool(code), t0, device_id=dev.get("id"))
        self.wrist = AdbWrist(self)
        if not self.type_code_and_pair(code, dev, ""):
            return self.finish()
        self.device = dev

        t0 = time.time()
        granted = []
        for p in PERMISSIONS:
            r = subprocess.run([a.adb, "-s", a.serial, "shell", "pm", "grant", pkg, p], capture_output=True, text=True)
            granted.append({"permission": p, "ok": r.returncode == 0, "error": r.stderr.strip()[:160]})
        self.adb("shell", "am", "start", "-W", "-n", f"{pkg}/care.ira.watch.ui.MainActivity", timeout=300)
        help_btn = self.wait_for_app_screen(a.ui_timeout, desc_prefix=HELP_DESC)
        self.save_dump("home")
        shot = self.shot("home_help_button")
        if not self.step("home_help_button_visible", help_btn is not None, t0, screenshot=shot, permissions=granted):
            return self.finish()

        t0 = time.time()
        # D1.f: the emulator's GPS is given a position before Help, so the SOS can carry it.
        geo_replies = []
        for _ in range(3):   # repeated, so the GPS provider has a recent fix when Help asks for one
            geo_replies.append(str(self.adb("emu", "geo", "fix", str(GPS_FIX[1]), str(GPS_FIX[0]), timeout=60, check=False)).strip()[:80])
            time.sleep(2)
        self.geo_replies = geo_replies
        self.adb("shell", "input", "tap", *map(str, centre(help_btn)))
        # Captions (round 13): what IRA says is also shown as text, under the main line and never instead
        # of it. Help speaks "Sending your request for help..."; its caption is set before the engine is
        # asked and stays up for at least its reading time (CaptioningSpeaker.readingMs), so this holds on
        # an image with no speech engine too. The stock AOSP image found that it did not, at first.
        # The caption is looked for in every dump until the server's answer is on the face, and for a few
        # dumps after it: "Sending your request for help" stays 1.5 to 3 s on an image with no speech engine,
        # and one UI dump of a slow emulator can take longer than that (run 50903412880 missed it in a 10 s
        # window of its own); "Help request received." is captioned too, so a caption of either sentence is
        # the visible result. Dumps run back to back here, with no pause between them.
        t_cap = time.time()
        caption = main = received = None
        captions_seen: list[str] = []
        deadline = time.time() + a.ui_timeout
        extra_dumps = 0
        while time.time() < deadline:
            nodes = self.dump()
            c = caption_node(nodes)
            if c is not None and c.get("content-desc") not in captions_seen:
                captions_seen.append(c.get("content-desc"))
            if caption is None and c is not None:
                caption, main = c, main_line_above(nodes, c)
            if received is None:
                received = next((n for n in nodes if "Help request received" in n.get("text", "")
                                 or "Help request received" in n.get("content-desc", "")), None)
            if received is not None and (caption is not None or extra_dumps >= 3):
                break
            if received is not None:
                extra_dumps += 1
            elif caption is not None:
                time.sleep(3)
        self.step("speech_caption_shown", caption is not None and main is not None, t_cap,
                  caption=(caption or {}).get("content-desc"), caption_bounds=(caption or {}).get("bounds"),
                  main_line=(main or {}).get("text"), main_line_bounds=(main or {}).get("bounds"),
                  captions_seen=captions_seen, dumps_s=round(time.time() - t_cap, 1))
        self.save_dump("after_help")
        shot = self.shot("after_help")
        alerts = self.api("GET", "/api/v1/care/alerts?open_only=true&limit=50", None, h).get("alerts", [])
        mine = [x for x in alerts if x.get("person_id") == person["id"] and x.get("kind") == "help_requested"]
        self.step("help_received_on_wrist", received is not None, t0, screenshot=shot)
        self.step("help_alert_on_server", len(mine) == 1, t0, alerts=[{k: x.get(k) for k in ("id", "kind", "status", "opened_at", "details")} for x in mine])
        # D1.f: the watch sends one location fix with the SOS; the alert carries the position given above.
        t0 = time.time()
        located = None
        if len(mine) == 1:
            located = self.wait_until(lambda: (lambda al: al if gps_matches(al, GPS_FIX) else None)(
                self.api("GET", f"/api/v1/care/alerts/{mine[0]['id']}", None, h)), 90)
        diag = {}
        if located is None:
            # Why there was no position: the providers and last fixes as the system sees them, and the app's grants.
            loc = str(self.adb("shell", "dumpsys", "location", timeout=60, check=False))
            diag = {"geo_fix_replies": getattr(self, "geo_replies", None),
                    "location_dumpsys": [l.strip()[:160] for l in loc.splitlines()
                                         if any(w in l for w in ("provider", "Provider", "enabled", "last location", "Location["))][:40],
                    "appops": str(self.adb("shell", "appops", "get", self.a.package, timeout=60, check=False)).strip()[:600],
                    "alert_location": {k: (self.api("GET", f"/api/v1/care/alerts/{mine[0]['id']}", None, h) if mine else {}).get(k)
                                       for k in ("location_latitude", "location_longitude")}}
        self.step("help_alert_carries_location", located is not None, t0, expected=GPS_FIX,
                  location={k: (located or {}).get(k) for k in ("location_latitude", "location_longitude", "location_accuracy_m")}, **diag)

        # A journey can pass while the app crashed and restarted on the way (run 45760714043's
        # crash after pairing was hidden that way in an earlier pass), so read the crash buffer.
        t0 = time.time()
        crash = self.adb("logcat", "-d", "-b", "crash", timeout=60, check=False)
        mine_crashes = app_crashes(crash, pkg)
        self.step("no_app_crash", not mine_crashes, t0, crashes=mine_crashes[:5])

        # ── The extended journey ───────────────────────────────────────────────
        if groups:
            self.core_alert_ids = {str(x["id"]) for x in mine}
            # The Help alert the core opened is closed first: a live SOS outranks a reminder on the face.
            for x in mine:
                self.resolve(x["id"])
            self.extended(groups)
            t0 = time.time()
            crash = self.adb("logcat", "-d", "-b", "crash", timeout=60, check=False)
            mine_crashes = app_crashes(crash, pkg)
            self.step("no_app_crash_after_journey", not mine_crashes, t0, crashes=mine_crashes[:5],
                      traces=crash_traces(crash, pkg)[:3])
        return self.finish()

    def bring_into_view(self, *, text: str | None = None, cls: str | None = None, tries: int = 4) -> dict | None:
        """The node, scrolled up into view first when it is below the face (a short swipe at a time)."""
        size = screen_size(self.adb("shell", "wm", "size", check=False))
        node = find(self.dump(), text=text, cls=cls)
        for _ in range(tries):
            if on_screen(node, size):
                return node
            if size is None:
                return node
            w, h = size
            self.adb("shell", "input", "swipe", str(w // 2), str(int(h * 0.7)), str(w // 2), str(int(h * 0.4)), "300", check=False)
            time.sleep(1)
            node = find(self.dump(), text=text, cls=cls)
        return node

    def to_top_of_column(self, swipes: int = 4) -> list[dict]:
        """Swipes the face's column back to its top (downwards, a short swipe at a time); the dump after."""
        w, h = screen_size(self.adb("shell", "wm", "size", check=False)) or (454, 454)
        for _ in range(swipes):
            self.adb("shell", "input", "swipe", str(w // 2), str(int(h * 0.4)), str(w // 2), str(int(h * 0.7)), "300", check=False)
            time.sleep(1)
        return self.dump()

    def tap_node(self, node: dict | None) -> bool:
        """Taps the clickable ancestor of a dumped node (Compose puts the text inside the button)."""
        if node is None:
            return False
        self.adb("shell", "input", "tap", *map(str, centre(clickable_ancestor(self.last_xml, node) or node)))
        return True

    def close_keyboard(self) -> None:
        for key in ("KEYCODE_ESCAPE", "KEYCODE_BACK"):
            if self.keyboard_shown():
                self.adb("shell", "input", "keyevent", key, check=False)
                time.sleep(2)

    def replace_field_text(self, field: dict, text: str) -> str | None:
        """Taps a text field, clears it and types `text`; the field's text afterwards (None if no field)."""
        self.adb("shell", "input", "tap", *map(str, centre(field)))
        time.sleep(2)
        # Select all and overtype (Android 12+); on an older image, the end of the text and sixty deletes.
        self.adb("shell", "input", "keycombination", "113", "29", check=False)
        self.adb("shell", "input", "keyevent", "KEYCODE_MOVE_END", check=False)
        self.adb("shell", "for i in $(seq 60); do input keyevent 67; done", timeout=300, check=False)
        self.adb("shell", "input", "text", text.replace(" ", "%s"))
        time.sleep(2)
        self.close_keyboard()
        after = find(self.dump(), cls="android.widget.EditText")
        return (after or {}).get("text")

    def test_server_screen(self) -> tuple[dict | None, str | None]:
        """Opens the Test server screen from the pairing screen: its title node and the "Now: …" line."""
        btn = self.bring_into_view(text=TEST_SERVER_BUTTON)
        title = self.wait_for(min(self.a.ui_timeout, 120), text=TEST_SERVER_TITLE) if self.tap_node(btn) else None
        now_line = self.read_now_line() if title is not None else None
        return title, now_line

    def read_now_line(self) -> str | None:
        """The Test server screen's "Now: …" line (its message line before anything is saved)."""
        return self.read_message_line(lambda text: text.startswith("Now: "))

    def read_message_line(self, wanted) -> str | None:
        """The Test server screen's message line (the stored address, then what Save said), as the first text
        `wanted` accepts. On the base build it comes after Back, below the fold of a 454 px face (runs
        48204489053 and 48217125002: the dump holds only what is drawn), so when it is not on screen the
        screen is scrolled down to it, read, and scrolled back up so the buttons above are where the next
        press expects them. On a build that draws the line above the field it is read without a swipe."""
        size = screen_size(self.adb("shell", "wm", "size", check=False)) or (454, 454)
        w, h = size
        line, swipes = None, 0
        for swipes in range(4):
            line = next((n.get("text") for n in self.dump() if wanted(n.get("text") or "")), None)
            if line is not None:
                break
            self.adb("shell", "input", "swipe", str(w // 2), str(int(h * 0.7)), str(w // 2), str(int(h * 0.4)), "300", check=False)
            time.sleep(1)
        for _ in range(swipes):   # back to the top, as far as it went down
            self.adb("shell", "input", "swipe", str(w // 2), str(int(h * 0.4)), str(w // 2), str(int(h * 0.7)), "300", check=False)
            time.sleep(1)
        return line

    def back_to_pairing(self) -> dict | None:
        """The pairing screen, from the Test server screen (its Back button) or wherever the face is."""
        self.close_keyboard()
        if on_test_server(self.dump()):
            self.tap_node(self.bring_into_view(text="Back"))
        return self.wait_for_app_screen(self.a.ui_timeout, text=PAIR_TITLE)

    def pairing_screen_buttons(self) -> None:
        """Every button of the pairing screen but Pair itself (the buttons group, before pairing). Test server…
        opens the test-server screen with the stored address; its Keyboard button brings up Wear OS's input
        screen or says there is none; Save refuses a bad address with a reason and keeps the stored address;
        Back returns to pairing with nothing changed; Save with the address as it is returns to pairing.
        Pair, and the pairing screen's own Keyboard button, are pressed by type_code_and_pair."""
        a = self.a
        t0 = time.time()
        title, now_line = self.test_server_screen()
        self.save_dump("test_server")
        shot = self.shot("test_server")
        if not self.step("test_server_screen_opened", title is not None and now_line is not None, t0,
                         screenshot=shot, stored=now_line, visible=visible_text(parse_nodes(self.last_xml))[:12]):
            self.back_to_pairing()
            return
        stored = now_line[len("Now: "):]

        # The Keyboard button: Wear OS's own input screen, or the line that says there is none.
        t0 = time.time()
        kb = self.bring_into_view(text="Keyboard")
        tapped = self.tap_node(kb)
        time.sleep(4)
        nodes = self.dump()
        no_keyboard = contains_text(nodes, NO_KEYBOARD_LINE) is not None
        input_screen = not no_keyboard and (not self.app_in_front() or self.keyboard_shown()
                                            or find(nodes, text=TEST_SERVER_TITLE) is None)
        shot = self.shot("test_server_keyboard")
        for _ in range(3):   # back to the test-server screen from whatever came up; never from the screen itself
            if find(self.dump(), text=TEST_SERVER_TITLE) is not None and self.app_in_front() and not self.keyboard_shown():
                break
            self.adb("shell", "input", "keyevent", "KEYCODE_BACK", check=False)
            time.sleep(2)
        returned = find(self.dump(), text=TEST_SERVER_TITLE) is not None
        self.step("test_server_keyboard_answers", tapped and (no_keyboard or input_screen) and returned, t0, screenshot=shot,
                  result="says there is no keyboard" if no_keyboard else "an input screen came up" if input_screen
                  else "nothing visible happened", back_on_test_server=returned)

        # A bad address: refused with a reason, the screen stays, the stored address is kept.
        t0 = time.time()
        bad = "http://example.com/not-the-server"
        field = self.bring_into_view(cls="android.widget.EditText")
        typed = self.replace_field_text(field, bad) if field is not None else None
        saved = self.tap_node(self.bring_into_view(text="Save"))
        reason = None
        deadline = time.time() + 30
        while reason is None and time.time() < deadline:
            # The reason is the message line, which the base build draws below Back (run 48217125002).
            reason = self.read_message_line(lambda text: text in TEST_SERVER_REFUSALS)
            if reason is None:
                time.sleep(2)
        # The screen is judged before the keyboard is closed: on the Wear OS image the keyboard check can
        # see a keyboard that is not up, and the Back that closes it then leaves the screen (run 48298980489
        # read the reason on the Test server screen and then found the pairing screen).
        nodes = self.dump()
        still = on_test_server(nodes)
        # A refused Save can leave the keyboard up, the column scrolled to the field and the title off the face
        # (run 48264270091): close it, and know the screen by its title or its Save button.
        self.close_keyboard()
        if not still:
            nodes = self.dump()
            still = on_test_server(nodes)
        if not still:
            # Reading the reason can leave the column scrolled past both the title and Save (run 48296489601
            # found the reason and then not the screen): back to the top of the column, then look again.
            nodes = self.to_top_of_column()
            still = on_test_server(nodes)
        self.save_dump("test_server_refused")
        shot = self.shot("test_server_refused")
        self.step("test_server_refuses_bad_address", typed is not None and saved and reason is not None and still, t0,
                  screenshot=shot, typed=typed, saved=saved, reason=reason, on_test_server=still,
                  visible=[t for t in (n.get("text") or n.get("content-desc") for n in nodes) if t][:12])

        # Back: pairing again, and the stored address as it was.
        t0 = time.time()
        pairing = self.back_to_pairing()
        title2, now2 = self.test_server_screen() if pairing is not None else (None, None)
        self.step("test_server_back_changes_nothing", pairing is not None and title2 is not None and now2 == now_line, t0,
                  before=now_line, after=now2)

        # Save with the address as it is: back to pairing, the watch still pointing at the same server.
        t0 = time.time()
        field = self.bring_into_view(cls="android.widget.EditText") if title2 is not None else None
        typed = self.replace_field_text(field, stored) if field is not None else None
        saved = self.tap_node(self.bring_into_view(text="Save")) if typed is not None else False
        pairing = self.wait_for_app_screen(min(a.ui_timeout, 120), text=PAIR_TITLE) if saved else None
        title3, now3 = self.test_server_screen() if pairing is not None else (None, None)
        ok = pairing is not None and now3 == now_line
        self.save_dump("test_server_saved")
        self.step("test_server_saved_same_address", ok, t0, typed=typed, saved=saved, before=now_line, after=now3)
        self.back_to_pairing()

    def type_code_and_pair(self, code: str, dev: dict, prefix: str) -> bool:
        """Types the pairing code and presses Pair: the steps `type_code` and `paired` (prefixed when
        pairing again later in the journey)."""
        a = self.a
        t0 = time.time()
        # The pairing screen shows the watch's own code first (WatchCodeLoop) and scrolls: bring the
        # field into view before tapping it.
        field = self.bring_into_view(cls="android.widget.EditText")
        if field is None:
            self.save_dump(f"{prefix}no_field")
            return self.step(f"{prefix}type_code", False, t0, error="no text field in the UI dump")
        self.adb("shell", "input", "tap", *map(str, centre(field)))
        time.sleep(2)
        self.adb("shell", "input", "text", code)
        time.sleep(3)
        # The Wear keyboard can stay over the screen after typing; close it so the tap reaches
        # the Pair button, and record where the button is and whether it is enabled.
        if self.keyboard_shown():
            self.adb("shell", "input", "keyevent", "KEYCODE_ESCAPE", check=False)
            time.sleep(2)
        if self.keyboard_shown():
            self.adb("shell", "input", "keyevent", "KEYCODE_BACK", check=False)
            time.sleep(2)
        btn = self.bring_into_view(text="Pair")
        btn_target = clickable_ancestor(self.last_xml, btn) if btn else None
        shot = self.shot(f"{prefix}code_typed")
        self.step(f"{prefix}type_code", btn is not None, t0, screenshot=shot,
                  button={k: (btn_target or btn or {}).get(k) for k in ("bounds", "enabled", "clickable")},
                  screen=self.adb("shell", "wm", "size", check=False).strip(),
                  keyboard_shown=self.keyboard_shown())
        if btn is None:
            return False
        t0 = time.time()
        self.adb("shell", "input", "tap", *map(str, centre(btn_target or btn)))
        retapped = False
        no_connection_retries = 0
        gone = None
        deadline = time.time() + a.ui_timeout
        while time.time() < deadline:
            if not retapped and time.time() - t0 > 20:
                # Nothing changed after the first tap: tap once more (a first tap can be eaten
                # by a keyboard that was still closing), and say so.
                retapped = True
                print(json.dumps({"note": "no change 20 s after tapping Pair; tapped again"}), flush=True)
                again = find(self.dump(), text="Pair")
                if again is not None:
                    self.adb("shell", "input", "tap", *map(str, centre(clickable_ancestor(self.last_xml, again) or again)))
            nodes = self.dump()
            if find(nodes, text=PAIR_TITLE) is None:
                gone = True
                break
            if find(nodes, text="That code was not recognised."):
                gone = False
                break
            if find(nodes, text="No connection. Try again."):
                # Right after boot the emulator's network can lag (run 45766023517); the watch
                # says so and a person would press Pair again. Retry up to NO_CONNECTION_RETRIES
                # times, 10 s apart, each noted; a lasting block still fails.
                if no_connection_retries >= NO_CONNECTION_RETRIES:
                    gone = False
                    break
                no_connection_retries += 1
                probe = self.adb("shell", "ping", "-c", "1", "-W", "2", HOST_ADDRESS, timeout=30, check=False)
                reachable = host_reachable(probe)
                note = {"note": f"watch said No connection; pressing Pair again ({no_connection_retries})", "host_ping": reachable}
                if not reachable:
                    # The emulator's virtual network itself is down (runs 46045629293 and 46068431030:
                    # no ping to the host for the whole retry window). Airplane mode on and off resets
                    # it, as a person would; then wait for the host before pressing Pair again.
                    note["network_reset"] = self.reset_network()
                print(json.dumps(note), flush=True)
                time.sleep(10)
                again = find(self.dump(), text="Pair")
                if again is not None:
                    self.adb("shell", "input", "tap", *map(str, centre(clickable_ancestor(self.last_xml, again) or again)))
            time.sleep(3)
        self.save_dump(f"{prefix}after_pair")
        shot = self.shot(f"{prefix}after_pair")
        paired = [d for d in self.devices() if str(d.get("id")) == str(dev.get("id"))]
        return self.step(f"{prefix}paired", bool(gone), t0, screenshot=shot,
                         server_device=paired[0] if paired else None)

    # ── Server-side views the groups check ───────────────────────────────────

    def person_alerts(self) -> list[dict]:
        return self.api("GET", f"/api/v1/care/alerts?open_only=false&person_id={self.person['id']}&limit=200", None, self.h).get("alerts", [])

    def alert(self, alert_id: str) -> dict:
        return self.api("GET", f"/api/v1/care/alerts/{alert_id}", None, self.h)

    def checkins(self) -> list[dict]:
        return self.api("GET", f"/api/v1/care/people/{self.person['id']}/checkins?limit=100", None, self.h).get("checkins", [])

    def med_events(self) -> list[dict]:
        return self.api("GET", f"/api/v1/care/people/{self.person['id']}/medication-events?limit=200", None, self.h).get("events", [])

    def devices(self) -> list[dict]:
        server = self.api("GET", f"/api/v1/care/people/{self.person['id']}/devices", None, self.h)
        return server.get("devices", server) if isinstance(server, dict) else server

    def reminder(self, reminder_id: str) -> dict | None:
        rows = self.api("GET", f"/api/v1/care/people/{self.person['id']}/reminders?limit=200", None, self.h).get("reminders", [])
        return next((r for r in rows if str(r.get("id")) == str(reminder_id)), None)

    def resolve(self, alert_id: str) -> dict:
        return self.api("POST", f"/api/v1/care/alerts/{alert_id}/resolve",
                        {"resolution": "Emulator journey: closed by the coordinator after the check.", "outcome": "false_alarm"}, self.h)

    def alert_ids(self) -> set:
        return {str(x["id"]) for x in self.person_alerts()}

    @staticmethod
    def brief(alert: dict | None) -> dict | None:
        if alert is None:
            return None
        d = alert.get("details") or {}
        return {"id": alert.get("id"), "kind": alert.get("kind"), "status": alert.get("status"),
                "outcome": d.get("outcome"), "via": d.get("via"), "detections": len(detections(alert)),
                "incident_ids": d.get("incident_ids")}

    def wait_until(self, fn, timeout: float, every: float = 3.0):
        """`fn()`'s first true-ish value within `timeout` seconds, else None."""
        deadline = time.time() + timeout
        while True:
            if isinstance(self.wrist, ApiWrist):
                self.wrist.refresh()   # the app polls the server by itself; the API-only wrist only when asked
            v = fn()
            if v:
                return v
            if time.time() >= deadline:
                return None
            time.sleep(every)

    # ── The extended groups ──────────────────────────────────────────────────

    def quiet_face(self, label: str) -> None:
        """Every open SOS for the person is resolved by the coordinator, and the wrist is given
        until --sos-idle-timeout to show neither an active nor a closed SOS: the face shows a closed
        SOS for ten minutes (care/sos.py `current`), and while it does the reminder buttons and the
        Unpair button are not offered (run 45905347211: the core Help left the face in that state
        through the medication and check-in groups).
        Every kind the wrist shows as an SOS is resolved, not only Help and falls, and again at each look
        while waiting: run 48522273383 waited 785 s on "Help request received" with no Help or fall open,
        after an alert of another kind opened at 11:14 while the crash group had the watch offline (its
        backlog of readings and an unanswered check-in arrived together when the network came back)."""
        t0 = time.time()
        resolved: list[dict] = []
        quiet_words = (HELP_RECEIVED, "This is now resolved.", "is on the way", "has arrived", "Did you fall")

        def settle():
            for al in wrist_alerts(self.person_alerts(), self.person["id"]):
                self.resolve(al["id"])
                resolved.append({"id": al["id"], "kind": al.get("kind")})
            return (not any(q in t for t in self.wrist.visible() for q in quiet_words)) or None

        quiet = self.wait_until(settle, self.a.sos_idle_timeout, every=15)
        kinds: dict[str, int] = {}
        for r in resolved:
            kinds[str(r["kind"])] = kinds.get(str(r["kind"]), 0) + 1
        self.step(f"{label}_face_quiet", quiet is not None, t0, resolved_alerts=len(resolved), resolved_kinds=kinds,
                  waited_s=round(time.time() - t0, 1), visible=self.wrist.visible()[:6])

    def extended(self, groups: list[str]) -> None:
        self.journey_settings()
        if any(g in groups for g in ("medication", "checkin")):
            self.quiet_face("before_groups")
        for g in groups:
            t0 = time.time()
            print(json.dumps({"group": g}), flush=True)
            try:
                getattr(self, f"journey_{g}")()
            except subprocess.TimeoutExpired as exc:
                # The device stopped answering: nothing further can be driven.
                self.step(f"{g}_error", False, t0, error=f"device timeout: {str(exc)[:300]}")
                break
            except Exception as exc:  # noqa: BLE001 - one group's failure must not hide the next group's result
                self.step(f"{g}_error", False, t0, error=f"{type(exc).__name__}: {str(exc)[:360]}")
                if not self.a.api_only:
                    try:
                        self.dump()
                        self.diagnose(g)
                    except Exception as diag:  # noqa: BLE001
                        print(f"diagnosis not taken: {diag}", file=sys.stderr)

    def journey_settings(self) -> None:
        """Quiet hours off and the routine check-ins pushed back, so the journey's own questions
        are the only ones asked and they are asked at any hour the runner happens to be in."""
        t0 = time.time()
        pid = self.person["id"]
        current = self.api("GET", f"/api/v1/care/people/{pid}/settings", None, self.h)
        body = {k: v for k, v in current.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at")}
        body.update(quiet_start="00:00:00", quiet_end="00:00:00", checkin_min_minutes=240, checkin_max_minutes=240)
        if "help_confirm_s" in current:
            body["help_confirm_s"] = JOURNEY_HELP_CONFIRM_S
        after = self.api("PUT", f"/api/v1/care/people/{pid}/settings", body, self.h)
        self.step("journey_settings", after.get("quiet_start") == after.get("quiet_end") and after.get("checkin_min_minutes") == 240, t0,
                  previous={k: current.get(k) for k in ("quiet_start", "quiet_end", "checkin_min_minutes", "checkin_max_minutes", "help_confirm_s")},
                  help_confirm_s=after.get("help_confirm_s"),
                  fall_countdown_s=after.get("fall_countdown_s"), fall_detection_enabled=after.get("fall_detection_enabled"))
        self.countdown_s = int(after.get("fall_countdown_s") or 30)
        # A question left open by an earlier run would hide a reminder's buttons: answer it first.
        stray = [c for c in self.checkins() if c.get("status") in ("scheduled", "asked", "repeated") and not c.get("reminder_id")]
        if stray:
            t0 = time.time()
            shown = self.wrist.wait_text("I'm OK", self.a.reminder_timeout)
            tapped = self.wrist.tap("I'm OK") if shown else None
            left = self.wait_until(lambda: not [c for c in self.checkins() if c.get("status") in ("asked", "repeated")] or None, 60)
            self.step("journey_stray_question_answered", tapped is not None and left is not None, t0, stray=[c.get("id") for c in stray])

    def journey_medication(self) -> None:
        """A medicine due now, answered unclearly (nothing recorded, C-1), then confirmed in two steps."""
        w, pid = self.wrist, self.person["id"]
        meds = self.api("GET", f"/api/v1/care/people/{pid}/medications", None, self.h)["medications"]
        med = meds[0]
        t0 = time.time()
        rem = self.api("POST", f"/api/v1/care/people/{pid}/reminders",
                       {"text": "", "due_at": iso_now(-5), "kind": "medication", "medication_id": med["id"]}, self.h)
        self.step("medication_reminder_created", bool(rem.get("id")), t0, reminder_id=rem.get("id"), medication=med["name"],
                  reminder_status=rem.get("status"))
        t0 = time.time()
        asked = self.wait_until(lambda: checkin_for_reminder(self.checkins(), rem["id"], ("asked", "repeated", "answered")), self.a.reminder_timeout)
        shown = w.wait_text("Later", self.a.ui_timeout) if asked else None
        snap = w.snapshot("reminder")
        if not self.step("medication_reminder_shown", asked is not None and shown is not None, t0,
                         question=(asked or {}).get("question_text"), checkin_id=(asked or {}).get("id"), **snap):
            return
        t0 = time.time()
        tapped = w.tap("Later")
        answered = self.wait_until(lambda: checkin_for_reminder(self.checkins(), rem["id"], ("answered",)), self.a.ui_timeout)
        rem_after = self.reminder(rem["id"]) or {}
        events = self.med_events()
        self.step("medication_unclear_not_recorded",
                  tapped is not None and answered is not None and rem_after.get("status") == "snoozed" and taken_doses(events, med["id"]) == [],
                  t0, choice="later", reminder_status=rem_after.get("status"), taken_doses=len(taken_doses(events, med["id"])),
                  answered_via=(answered or {}).get("answered_via"), answer_summary=(answered or {}).get("answer_summary"),
                  voice_exercised=False,
                  note="'Later' is the touch alternative to an unclear spoken answer ('maybe later', 'I think so'); the dose stays open")
        # The snoozed reminder would ask again in ten minutes, in the middle of another group: cancel it.
        self.api("POST", f"/api/v1/care/reminders/{rem['id']}/act", {"action": "cancel"}, self.h)

        t0 = time.time()
        rem2 = self.api("POST", f"/api/v1/care/people/{pid}/reminders",
                        {"text": "", "due_at": iso_now(0), "kind": "medication", "medication_id": med["id"]}, self.h)
        asked2 = self.wait_until(lambda: checkin_for_reminder(self.checkins(), rem2["id"], ("asked", "repeated")), self.a.reminder_timeout)
        shown = w.wait_text("Done", self.a.ui_timeout) if asked2 else None
        tapped = w.tap("Done") if shown else None
        # Step one of two: the server asks again, in other words, before a dose is written.
        confirm = self.wait_until(lambda: checkin_for_reminder(self.checkins(), rem2["id"], ("asked", "repeated"), exclude=(str(asked2["id"]),))
                                  if asked2 else None, self.a.reminder_timeout)
        shown_confirm = w.wait_text("Is that right?", self.a.ui_timeout) if confirm else None
        rem2_mid = self.reminder(rem2["id"]) or {}
        snap = w.snapshot("reminder_confirm")
        if not self.step("medication_confirm_asked", tapped is not None and confirm is not None and shown_confirm is not None
                         and rem2_mid.get("status") == "confirming" and taken_doses(self.med_events(), med["id"]) == [], t0,
                         first_question=(asked2 or {}).get("question_text"), confirm_question=(confirm or {}).get("question_text"),
                         reminder_status=rem2_mid.get("status"), **snap):
            return
        t0 = time.time()
        tapped = w.tap("Done")
        done = self.wait_until(lambda: (self.reminder(rem2["id"]) or {}).get("status") == "confirmed", self.a.ui_timeout)
        events = self.med_events()
        dose = watch_dose(events, med["id"], confirm["id"])
        rows = {str(c["id"]): c for c in self.checkins()}
        by_touch = all(rows.get(str(c["id"]), {}).get("answered_via") == "button" for c in (asked2, confirm))
        self.step("medication_taken_two_step", tapped is not None and done is not None and dose is not None and by_touch, t0,
                  dose={k: dose.get(k) for k in ("status", "confirmed_via", "source", "checkin_id", "due_at")} if dose else None,
                  taken_doses=len(taken_doses(events, med["id"])), answered_via_both="button" if by_touch else "not both by button",
                  voice_exercised=False)

    def journey_checkin(self) -> None:
        """A family member asks IRA to check in now; the question reaches the wrist; "I'm OK" answers it."""
        w, pid = self.wrist, self.person["id"]
        t0 = time.time()
        row = self.api("POST", f"/api/v1/care/people/{pid}/checkins/ask-now", {"kind": "wellbeing"}, self.fam_h or self.h)
        self.step("checkin_requested", bool(row.get("id")), t0, checkin_id=row.get("id"), by="family" if self.fam_h else "coordinator")
        t0 = time.time()
        asked = self.wait_until(lambda: next((c for c in self.checkins() if str(c["id"]) == str(row["id"]) and c["status"] in ("asked", "repeated", "answered")), None),
                                self.a.reminder_timeout)
        shown = w.wait_text((asked.get("question_text") or "")[:24], self.a.ui_timeout) if asked and asked.get("question_text") else None
        snap = w.snapshot("checkin")
        if not self.step("checkin_shown", asked is not None and shown is not None, t0, question=(asked or {}).get("question_text"), **snap):
            return
        t0 = time.time()
        tapped = w.tap("I'm OK")
        answered = self.wait_until(lambda: next((c for c in self.checkins() if str(c["id"]) == str(row["id"]) and c["status"] == "answered"), None),
                                   self.a.ui_timeout)
        self.step("checkin_answered_by_touch", tapped is not None and answered is not None and answered.get("answered_via") == "button", t0,
                  answered_via=(answered or {}).get("answered_via"), answer_summary=(answered or {}).get("answer_summary"), voice_exercised=False)
        # "Thank you." acknowledges the answer, then the face goes back to what is true now (it used to stay until a restart).
        t0 = time.time()
        thanked = w.wait_text("Thank you.", 20)
        cleared = self.wait_until(lambda: not any("Thank you." in t for t in w.visible()), THANK_YOU_S + 90, every=5)
        snap = w.snapshot("checkin_thank_you_cleared")
        self.step("checkin_thank_you_clears", thanked is not None and bool(cleared), t0,
                  cleared_after_s=round(time.time() - t0, 1), **snap)
        if not isinstance(w, AdbWrist):
            return   # without a device there is no watch to hand the words to; the API-only run stops here
        # D1.a: a second check-in answered by voice. The emulator's microphone carries no speech, so the words
        # reach the watch through the debug build's spoken-answer receiver, which hands them to the same call the
        # recogniser's result goes to (CheckinController.answered(text, "voice")). Recognition itself is C-17's.
        t0 = time.time()
        row2 = self.api("POST", f"/api/v1/care/people/{pid}/checkins/ask-now", {"kind": "wellbeing"}, self.fam_h or self.h)
        asked2 = self.wait_until(lambda: next((c for c in self.checkins() if str(c["id"]) == str(row2.get("id")) and c["status"] in ("asked", "repeated")), None),
                                 self.a.reminder_timeout) if row2.get("id") else None
        shown2 = w.wait_text("I'm OK", self.a.ui_timeout) if asked2 else None
        words = "I'm fine thank you, I've just had my lunch"
        out = self.adb(*spoken_broadcast(self.a.package, words), timeout=60, check=False) if shown2 else ""
        answered2 = self.wait_until(lambda: next((c for c in self.checkins() if str(c["id"]) == str(row2.get("id")) and c["status"] == "answered"), None),
                                    self.a.ui_timeout) if shown2 else None
        self.step("checkin_answered_by_voice", answered2 is not None and answered2.get("answered_via") == "voice", t0,
                  checkin_id=row2.get("id"), broadcast="injected" in (out or "") or "Broadcast completed" in (out or ""),
                  answered_via=(answered2 or {}).get("answered_via"), answer_summary=(answered2 or {}).get("answer_summary"),
                  wellbeing=(answered2 or {}).get("wellbeing"), words_chars=len(words), voice_exercised=True,
                  note="words injected where the recogniser's result goes; the emulator microphone has no speech (recognition: C-17.a)")

    def inject_and_wait_countdown(self, label: str) -> tuple[dict | None, dict]:
        """A synthetic fall; the wrist's countdown and the server's asking alert, with the dump saved."""
        w = self.wrist
        before = self.alert_ids()
        sent = w.inject_fall(3.2, 20, int(time.time() * 1000))
        shown = w.wait_text(FALL_LINE, 90) if sent else None
        alert = self.wait_until(lambda: next((a for a in sos_alerts(self.person_alerts(), self.person["id"]) if str(a["id"]) not in before), None), 90)
        snap = w.snapshot(label)
        snap.update(broadcast=sent, countdown_shown=shown is not None, alert=self.brief(alert))
        return alert, snap

    def journey_fall(self) -> None:
        """A fall countdown that lapses: one alert; a second detection during it joins that alert (D-092)."""
        w = self.wrist
        t0 = time.time()
        alert, snap = self.inject_and_wait_countdown("fall")
        if not self.step("fall_countdown_shown", snap["countdown_shown"] and alert is not None and alert.get("kind") == "suspected_fall"
                         and alert.get("status") == "asking", t0, **snap):
            return
        t0 = time.time()
        # A separate detection (an impact well after the first): attached to the incident, no second alert.
        w.inject_fall(3.4, 20, int(time.time() * 1000) + 5000)
        attached = self.wait_until(lambda: len(detections(self.alert(alert["id"]))) >= 2, 60)
        open_now = sos_alerts(self.person_alerts(), self.person["id"])
        self.step("fall_second_detection_attached", bool(attached) and len(open_now) == 1, t0,
                  detections=len(detections(self.alert(alert["id"]))), unresolved_sos_alerts=len(open_now), alert=self.brief(self.alert(alert["id"])))
        t0 = time.time()
        received = w.wait_text(HELP_RECEIVED, self.countdown_s + 120)
        final = self.wait_until(lambda: (lambda a: a if a.get("status") in ("open", "escalating", "acknowledged") else None)(self.alert(alert["id"])), 60)
        open_now = sos_alerts(self.person_alerts(), self.person["id"])
        snap = w.snapshot("fall_alert")
        self.step("fall_alert_after_countdown", received is not None and final is not None and len(open_now) == 1
                  and ((final or {}).get("details") or {}).get("outcome") == "no_answer", t0,
                  alert=self.brief(final), unresolved_sos_alerts=len(open_now), **snap)
        t0 = time.time()
        closed = self.resolve(alert["id"])
        self.step("fall_alert_resolved", closed.get("status") == "resolved", t0, status=closed.get("status"))

    def journey_help_during_fall(self) -> None:
        """Help pressed during a fall countdown: the fall's own alert opens, nothing else; the
        family member says "on my way" and the wrist shows it."""
        w = self.wrist
        t0 = time.time()
        alert, snap = self.inject_and_wait_countdown("fall_help")
        if not self.step("help_during_fall_countdown_shown", snap["countdown_shown"] and alert is not None and alert.get("status") == "asking", t0, **snap):
            return
        t0 = time.time()
        tapped = w.tap("Help")
        received = w.wait_text(HELP_RECEIVED, self.a.ui_timeout) if tapped else None
        open_now = sos_alerts(self.person_alerts(), self.person["id"])
        row = self.alert(alert["id"])
        snap = w.snapshot("help_during_fall")
        self.step("help_during_fall_one_alert", tapped is not None and received is not None and len(open_now) == 1
                  and str(open_now[0]["id"]) == str(alert["id"]) and row.get("status") in ("open", "escalating"), t0,
                  alert=self.brief(row), unresolved_sos_alerts=len(open_now), kinds=[a["kind"] for a in open_now], **snap)
        t0 = time.time()
        if self.fam_h is None:
            self.step("responder_status_on_wrist", False, t0, error="no family login in the credentials file")
        else:
            ack = self.api("POST", f"/api/v1/care/alerts/{alert['id']}/acknowledge", {"kind": "on_my_way", "note": "Emulator journey."}, self.fam_h)
            line = responder_line(self.family_name or "Someone")
            shown = w.wait_text(line, self.a.ui_timeout)
            snap = w.snapshot("responder")
            self.step("responder_status_on_wrist", shown is not None and ack.get("status") == "acknowledged", t0,
                      expected=line, alert_status=ack.get("status"), **snap)
            # Task 4: the rest of the loop on the wrist, "arrived" and then closed (OWNER_TODO item 2 on a real watch).
            t0 = time.time()
            ack = self.api("POST", f"/api/v1/care/alerts/{alert['id']}/acknowledge", {"kind": "arrived", "note": "Emulator journey."}, self.fam_h)
            line = arrived_line(self.family_name or "Someone")
            shown = w.wait_text(line, self.a.ui_timeout)
            snap = w.snapshot("responder_arrived")
            self.step("responder_arrived_on_wrist", shown is not None, t0, expected=line, alert_status=ack.get("status"), **snap)
            # G1: the watch tells the server what its face drew; the dashboard shows "Seen on the watch".
            t0 = time.time()
            seen: dict = {}
            while time.time() - t0 < 30:
                seen = (self.alert(alert["id"]).get("details") or {}).get("seen_on_watch") or {}
                if {"on_the_way", "arrived"} <= set(seen):
                    break
                time.sleep(2)
            self.step("seen_on_watch_reported", {"on_the_way", "arrived"} <= set(seen), t0, seen_on_watch=seen)
        t0 = time.time()
        closed = self.resolve(alert["id"])
        self.step("help_during_fall_resolved", closed.get("status") == "resolved", t0, status=closed.get("status"))
        t0 = time.time()
        shown = w.wait_text(SOS_CLOSED, self.a.ui_timeout)
        snap = w.snapshot("help_closed")
        self.step("help_closed_on_wrist", shown is not None, t0, expected=SOS_CLOSED, **snap)

    def journey_help_confirm(self) -> None:
        """R10 (D-169): the Help button asks "Do you need help?". "No, I'm fine" sends nothing, and the server
        records the cancellation, already resolved, with who cancelled; "Yes, send help" sends. That silence
        sends is the core journey's own Help, which is never answered."""
        t0 = time.time()
        if self.a.api_only:
            self.step("help_confirm", True, t0, skipped=True, reason="the question is on the watch's screen; the emulator run checks it")
            return
        w = self.wrist
        self.quiet_face("help_confirm")   # with an SOS open the press is sent at once, by design
        t0 = time.time()
        before = self.alert_ids()
        tapped = w.tap("Help")
        asked = w.wait_text(HELP_CONFIRM_LINE, 60) if tapped else None
        snap = w.snapshot("help_confirm")
        if not self.step("help_confirm_asked", tapped is not None and asked is not None, t0,
                         line=(asked or {}).get("text"), **snap):
            return
        t0 = time.time()
        time.sleep(2)   # past the moment in which a No is taken for a tap still meant for Help
        no = w.tap(HELP_CONFIRM_NO)
        cancelled = self.wait_until(lambda: new_records(before, self.person_alerts(), "help_cancelled") or None, 120) or []
        # Past the end of the window the press had: a request sent by silence would be on the server by now.
        time.sleep(max(0.0, JOURNEY_HELP_CONFIRM_S + 15 - (time.time() - t0)))
        everything = self.person_alerts()
        arrived = new_alerts(before, everything)
        sent = [x for x in arrived if x.get("kind") == "help_requested"]
        snap = w.snapshot("help_cancelled")
        row = cancelled[0] if cancelled else {}
        self.step("help_confirm_no_sends_nothing", no is not None and len(cancelled) == 1 and not sent
                  and row.get("status") == "resolved" and bool(row.get("resolved_by")), t0,
                  kinds=[x.get("kind") for x in arrived],
                  new_notices=[x.get("kind") for x in new_records(before, everything, "help_cancelled")],
                  resolved_by=row.get("resolved_by"),
                  cancelled_by=(row.get("details") or {}).get("cancelled_by"),
                  confirm_window_s=(row.get("details") or {}).get("confirm_window_s"), **snap)
        t0 = time.time()
        before = self.alert_ids()
        tapped = w.tap("Help")
        asked = w.wait_text(HELP_CONFIRM_LINE, 60) if tapped else None
        yes = w.tap(HELP_CONFIRM_YES) if asked else None
        tapped_yes_at = time.time()
        sent = self.wait_until(lambda: [x for x in new_alerts(before, self.person_alerts())
                                        if x.get("kind") == "help_requested"] or None, 120) or []
        on_server_s = round(time.time() - tapped_yes_at, 1)
        received = w.wait_text(HELP_RECEIVED, self.a.ui_timeout) if sent else None
        snap = w.snapshot("help_confirm_yes")
        self.step("help_confirm_yes_sends", yes is not None and len(sent) == 1 and received is not None, t0,
                  seconds_from_yes_to_server=on_server_s, **snap)
        for x in sent:
            self.resolve(x["id"])

    def journey_fall_doubt(self) -> None:
        """C-5.a: a fall countdown answered by voice with a negative, a doubt and trouble never ends as
        OK; it runs on to the alert. The words reach the countdown where the recogniser's result does
        (the debug build's spoken-answer receiver: the emulator has no recogniser). Then the control:
        a plain "I'm OK" by voice does end a countdown, so the answers above were heard, not dropped.
        C-18.a from the same run: the countdown's spoken question, louder, within its time limit,
        one sentence at a time, the volume put back (the watch's own IraSpeech lines)."""
        if self.a.api_only:
            print(json.dumps({"skipped": "fall_doubt", "why": "needs the emulator (adb)"}), flush=True)
            return
        w, pkg = self.wrist, self.a.package
        since = float(self.adb("shell", "date", "+%s", timeout=30, check=False).strip() or 0)
        t0 = time.time()
        alert, snap = self.inject_and_wait_countdown("fall_doubt")
        if not self.step("fall_doubt_countdown_shown", snap["countdown_shown"] and alert is not None and alert.get("status") == "asking", t0, **snap):
            return
        for i, words in enumerate(NOT_OK_ANSWERS, 1):
            t0 = time.time()
            out = self.adb(*spoken_broadcast(pkg, words), timeout=60, check=False)
            time.sleep(ANSWER_SETTLE_S)
            row = self.alert(alert["id"])
            still = w.wait_text(FALL_LINE, 5)
            snap = w.snapshot(f"fall_doubt_answer_{i}")
            self.step(f"fall_doubt_answer_{i}_not_ok", "Broadcast completed" in out and not_ended_as_ok(row, still is not None), t0,
                      heard=words, alert=self.brief(row), countdown_still_shown=still is not None, **snap)
        t0 = time.time()
        received = w.wait_text(HELP_RECEIVED, self.countdown_s + 120)
        final = self.wait_until(lambda: (lambda a: a if a.get("status") in ("open", "escalating", "acknowledged") else None)(self.alert(alert["id"])), 60)
        snap = w.snapshot("fall_doubt_alert")
        self.step("fall_doubt_alert_after_countdown", received is not None and final is not None
                  and ((final or {}).get("details") or {}).get("outcome") == "no_answer", t0, alert=self.brief(final), **snap)
        self.resolve(alert["id"])
        t0 = time.time()
        alert2, snap = self.inject_and_wait_countdown("fall_voice_ok")
        out = self.adb(*spoken_broadcast(pkg, "I'm OK"), timeout=60, check=False) if alert2 else ""
        ended = self.wait_until(lambda: (lambda a: a if a.get("status") not in ("asking", "open", "escalating") else None)(self.alert(alert2["id"])), 60) if alert2 else None
        gone = self.wait_until(lambda: not any(FALL_LINE in t for t in w.visible()) or None, 30, every=3)
        snap2 = w.snapshot("fall_voice_ok")
        self.step("fall_voice_ok_control", alert2 is not None and "Broadcast completed" in out and ended is not None and bool(gone), t0,
                  heard="I'm OK", alert=self.brief(ended or (self.alert(alert2["id"]) if alert2 else None)), **snap2)
        if alert2 and not ended:
            self.resolve(alert2["id"])
        t0 = time.time()
        log = self.adb("logcat", "-d", "-v", "epoch", "-s", "IraSpeech:I", timeout=120, check=False)
        # A sentence can still be in flight when the control above ends (run 46564842423: the sixth sentence had
        # started and not yet finished when the log was read). Wait until the last one's own time limit, plus a
        # margin, has passed on the device, then read again. A sentence that never ends still fails.
        wait_s = speech_settle_s(speech_events(log, since), float(self.adb("shell", "date", "+%s", timeout=30, check=False).strip() or 0))
        if wait_s > 0:
            time.sleep(wait_s)
            log = self.adb("logcat", "-d", "-v", "epoch", "-s", "IraSpeech:I", timeout=120, check=False)
        # The engine starts once, at the app's first sentence (before this group); the sentences are this group's.
        everything = speech_events(log)
        events = [e for e in everything if e["what"] in ("ready", "not") or e["t"] >= since]
        problems = speech_problems(events)
        (self.out / "speech_log.txt").write_text(log[-100_000:])
        if speech_engine_absent(everything):
            # The Wear OS emulator image carries no text-to-speech engine (runs 46335730946 and 46344718743:
            # "not ready status=-1", no sentence ever spoken). C-18.a cannot be checked here; that is recorded,
            # not passed. The countdown above ran on without speech, as it must.
            print(json.dumps({"not_checked": "watch_speech_time_limit_volume_one_at_a_time",
                              "why": "no text-to-speech engine on this image", "speech_lines_in_run": len(everything),
                              "engine_state": [e.get("status") for e in everything if e["what"] == "not"][:3]}), flush=True)
            return
        self.step("watch_speech_time_limit_volume_one_at_a_time", not problems, t0, problems=problems,
                  speech_lines_in_run=len(everything), engine_state=[e.get("what") + " " + e.get("status", e.get("engine", ""))
                                                                    for e in everything if e["what"] in ("ready", "not")][:3],
                  engine=next((e.get("engine") for e in events if e["what"] == "ready"), None),
                  sentences=sum(1 for e in events if e["what"] == "start"),
                  ends=sorted({e.get("how") for e in events if e["what"] == "end"} - {None}),
                  volume_changes=[(e.get("from"), e.get("to")) for e in events if e["what"] == "volume"][:12])

    def listen_session(self, label: str, since: float, *, kill_after_ready: bool = False, timeout_s: float = 60) -> dict:
        """Presses Talk once and follows the recogniser session it opens, from the watch's IraListen lines
        and from outside (whether the recogniser still holds a binding from the watch). With
        `kill_after_ready`, the recogniser's process is stopped while it is listening."""
        w, pkg = self.wrist, self.a.package
        rec_pkg = next(iter(RECOGNISERS))
        before = {s["id"] for s in listen_sessions(listen_events(
            self.adb("logcat", "-d", "-v", "epoch", "-s", "IraListen:I", timeout=60, check=False), since))}
        pressed_at = float(self.adb("shell", "date", "+%s", timeout=30, check=False).strip() or 0)
        pressed = w.tap(TALK_DESC)
        bound_while_listening = None
        killed = None
        deadline = time.time() + timeout_s
        sessions: list[dict] = []
        while time.time() < deadline:
            log = self.adb("logcat", "-d", "-v", "epoch", "-s", "IraListen:I", timeout=60, check=False)
            sessions = [s for s in listen_sessions(listen_events(log, since)) if s["created"] is not None]
            fresh = [s for s in sessions if s["id"] not in before]
            current = fresh[-1] if fresh else None
            # Run 46613015211: the recogniser can take longer than the watch's limit to load its model and never
            # report ready. Whether its service is up is therefore sampled for as long as the session is open, and
            # the kill (path 3) comes once the session has started and the service is up, not only after "ready".
            if current and current["started"] and current["destroyed"] is None:
                up = recogniser_live(self.adb("shell", "dumpsys", "activity", "services", rec_pkg, timeout=60, check=False))
                bound_while_listening = bool(bound_while_listening) or up
                if kill_after_ready and killed is None and up:
                    self.adb("shell", "am", "force-stop", rec_pkg, timeout=60, check=False)
                    killed = time.time()
            if current and current["destroyed"] is not None:
                break
            time.sleep(1)
        # Task 3a: when neither try could use the language, Talk opens the system's speak-now screen over the face
        # (run 48260907719: the next press found no Talk button). It is closed with Back, as a person would; the
        # watch then hears nothing from it ("fallback screen chars=0") and ends the turn.
        # The first session can end before the retry and the screen; follow the turn until it ends: a "not_heard"
        # line, the screen's own answer, or the Talking label gone with no screen open.
        fallback = False
        turn_end = time.time() + 60
        while time.time() < turn_end:
            talking = any("Talking" in v for v in w.visible())
            ev = listen_events(self.adb("logcat", "-d", "-v", "epoch", "-s", "IraListen:I", timeout=60, check=False), pressed_at)
            opened = any(e["what"] == "fallback" and "why" in e for e in ev)
            answered = any(e["what"] == "fallback" and "chars" in e for e in ev)
            if opened and not answered:
                fallback = True
                self.adb("shell", "input", "keyevent", "4", timeout=60, check=False)
                time.sleep(2)
                continue
            if answered or any(e["what"] == "not_heard" for e in ev) or not talking:
                break
            time.sleep(2)
        if fallback and not w.wait_text("Talk", 10):
            w.home(60)
        # The watch's talk turn ends after it says it did not catch that; wait for the button to come back.
        # The button keeps its description while disabled; its label reads "Talking…" until the turn ends.
        self.wait_until(lambda: not any("Talking" in v for v in w.visible()) or None, 40, every=3)
        # The system unbinds a moment after the watch destroys its recogniser: allow it ten seconds.
        after = self.adb("shell", "dumpsys", "activity", "services", rec_pkg, timeout=60, check=False)
        for _ in range(10):
            if not recogniser_live(after):
                break
            time.sleep(1)
            after = self.adb("shell", "dumpsys", "activity", "services", rec_pkg, timeout=60, check=False)
        # Task 3a: one press may open a second session (one retry without prefer-offline, after the first is
        # destroyed), so the sessions are read again once the turn has ended.
        sessions = [s for s in listen_sessions(listen_events(
            self.adb("logcat", "-d", "-v", "epoch", "-s", "IraListen:I", timeout=60, check=False), since)) if s["created"] is not None]
        fresh = [s for s in sessions if s["id"] not in before]
        snap = w.snapshot(label)
        return {"pressed": pressed, "sessions": sessions, "fresh": fresh, "new_session": bool(fresh), "fallback_screen": fallback,
                "bound_while_listening": bound_while_listening, "bound_after": recogniser_live(after), "killed": killed is not None, **snap}

    def journey_recogniser(self) -> None:
        """C-17.a against a real recogniser on the emulator: an open one (test only, never shipped) is put on the
        image and made the default, and the watch's Talk button is pressed. Each session must be started,
        destroyed and released (no binding from the watch left on the recogniser), one at a time, on every
        path the emulator can produce:
          1. the recogniser refuses at once (no language model installed): three presses, each opening one session
             or two (Task 3a's one retry without prefer-offline), nothing left behind;
          2. a model installed, the emulator's microphone silent: the recogniser listens until the watch's own
             time limit ends the session (cancel, destroy);
          3. the recogniser's process is killed while it is listening: the watch is told, destroys the session,
             does not crash, and the next press listens again.
        A recognised answer needs speech into the emulator's microphone; that path stays with the unit tests
        (SpeechCoreTest) and is recorded as not checked here."""
        if self.a.api_only:
            print(json.dumps({"skipped": "recogniser", "why": "needs the emulator (adb)"}), flush=True)
            return
        if not self.a.recogniser_apk:
            print(json.dumps({"not_checked": "recogniser", "why": "no recogniser APK given (--recogniser-apk)"}), flush=True)
            return
        pkg = self.a.package
        rec_pkg, component = next(iter(RECOGNISERS.items()))
        t0 = time.time()
        r = subprocess.run([self.a.adb, "-s", self.a.serial, "install", "-r", self.a.recogniser_apk], capture_output=True, text=True, timeout=900)
        self.adb("shell", "pm", "grant", rec_pkg, "android.permission.RECORD_AUDIO", check=False)
        self.adb("shell", "settings", "put", "secure", "voice_recognition_service", component, check=False)
        chosen = self.adb("shell", "settings", "get", "secure", "voice_recognition_service", check=False).strip()
        services = self.adb("shell", "cmd", "package", "query-services", "-a", "android.speech.RecognitionService", check=False)
        if not self.step("recogniser_installed", r.returncode == 0 and chosen == component and rec_pkg in services, t0,
                         recogniser=component, default=chosen, output=(r.stdout + r.stderr).strip()[-200:],
                         services=[l.strip() for l in services.splitlines() if "/" in l][:4]):
            return
        try:
            # 1. Refused at once: no model.
            t0 = time.time()
            since = float(self.adb("shell", "date", "+%s", timeout=30, check=False).strip() or 0)
            runs = [self.listen_session(f"recogniser_refused_{i}", since) for i in (1, 2, 3)]
            sessions = runs[-1]["sessions"]
            problems = listen_problems(sessions)
            self.step("recogniser_refused_sessions_destroyed_one_at_a_time",
                      all(x["pressed"] and 1 <= len(x["fresh"]) <= 2 for x in runs) and not problems
                      and all(s["ended_by"] and s["ended_by"].startswith("error") for s in sessions)
                      and not any(x["bound_after"] for x in runs), t0, problems=problems, sessions=sessions,
                      bound_after=[x["bound_after"] for x in runs], pressed=[x["pressed"] for x in runs])
            # 2. Listening, silent microphone, ended by the watch's own limit.
            t0 = time.time()
            placed = self.place_recogniser_model()
            if not self.step("recogniser_model_placed", placed.pop("placed"), t0, **placed):
                return
            # One press that is not measured, so the recogniser loads its model before the measured sessions.
            warm = self.listen_session("recogniser_warm_up", float(self.adb("shell", "date", "+%s", timeout=30, check=False).strip() or 0),
                                       timeout_s=90)
            print(json.dumps({"recogniser_warm_up": [(x["id"], x["ready"], x["ended_by"]) for x in warm["sessions"]][-1:]}), flush=True)
            t0 = time.time()
            since = float(self.adb("shell", "date", "+%s", timeout=30, check=False).strip() or 0)
            run = self.listen_session("recogniser_listening_timeout", since, timeout_s=90)
            s = run["sessions"][-1] if run["sessions"] else {}
            problems = listen_problems(run["sessions"])
            # Ended by the recogniser's own result, or by the watch's own time limit (cancel): either way it must be
            # destroyed, the service up while it was open and gone after.
            self.step("recogniser_listening_session_ends_and_is_released",
                      1 <= len(run["sessions"]) <= 2 and not problems
                      and any(x.get("ended_by") in ("result", "cancelled by the watch") for x in run["sessions"])
                      and run["bound_while_listening"] is True and run["bound_after"] is False, t0, problems=problems,
                      sessions=run["sessions"], bound_while_listening=run["bound_while_listening"], bound_after=run["bound_after"])
            # 3. Killed while listening, then listening again.
            t0 = time.time()
            since = float(self.adb("shell", "date", "+%s", timeout=30, check=False).strip() or 0)
            killed = self.listen_session("recogniser_killed", since, kill_after_ready=True, timeout_s=90)
            again = self.listen_session("recogniser_after_kill", since, timeout_s=90)
            sessions = again["sessions"]
            problems = listen_problems(sessions)
            crash = app_crashes(self.adb("logcat", "-d", "-b", "crash", timeout=60, check=False), pkg)
            first = sessions[0] if sessions else {}
            self.step("recogniser_killed_mid_listen_watch_recovers",
                      killed["killed"] and 2 <= len(sessions) <= 4 and not problems and first.get("ended_by", "").startswith("error")
                      and any(x.get("ended_by") in ("result", "cancelled by the watch") for x in sessions[1:])
                      and not killed["bound_after"] and not again["bound_after"] and not crash, t0,
                      problems=problems, sessions=sessions, crashes=crash[:3])
            print(json.dumps({"not_checked": "recogniser_result_path",
                              "why": "the emulator's microphone carries no speech; a recognised answer is covered by SpeechCoreTest"}), flush=True)
        finally:
            (self.out / "listen_log.txt").write_text(self.adb("logcat", "-d", "-v", "epoch", "-s", "IraListen:I", timeout=60, check=False)[-100_000:])
            self.adb("shell", "settings", "delete", "secure", "voice_recognition_service", check=False)
            self.adb("uninstall", rec_pkg, timeout=300, check=False)

    def place_recogniser_model(self) -> dict:
        """Unpacks the Vosk model archive (--recogniser-model) and puts it where the recogniser reads models. A plain
        push into another app's external folder can be refused under Android 11+ storage rules (run 46564842423);
        then, on the emulator only, adbd runs as root, the files go into the storage's backing path and are handed
        to the recogniser's own user id."""
        if not self.a.recogniser_model:
            return {"placed": False, "why": "no model archive given (--recogniser-model)"}
        import tempfile
        import zipfile
        tmp = Path(tempfile.mkdtemp(prefix="vosk-"))
        with zipfile.ZipFile(self.a.recogniser_model) as z:
            z.extractall(tmp)
        tops = [p for p in tmp.iterdir() if p.is_dir()]
        if len(tops) != 1:
            return {"placed": False, "why": f"expected one model folder in the archive, found {[p.name for p in tops]}"}
        name, rec_pkg = tops[0].name, next(iter(RECOGNISERS))
        self.adb("shell", "monkey", "-p", rec_pkg, "-c", "android.intent.category.LAUNCHER", "1", timeout=120, check=False)
        time.sleep(5)
        tries = []
        # Root first, then a plain push into the app's folder: the order that worked on every phone run (the shell
        # user's push is refused; the fallbacks below gave the watch the model only some of the time).
        self.adb("root", timeout=60, check=False)
        self.adb("wait-for-device", timeout=120, check=False)
        time.sleep(3)
        mk = self.adb("shell", "mkdir", "-p", RECOGNISER_MODEL_DIR, check=False)
        out = self.adb("push", str(tops[0]), RECOGNISER_MODEL_DIR + "/", timeout=600, check=False)
        listing = self.adb("shell", "ls", f"{RECOGNISER_MODEL_DIR}/{name}", check=False).split()
        owner = str(self.adb("shell", "stat", "-c", "%U", f"{RECOGNISER_MODEL_DIR}/{name}", check=False)).strip()
        tries.append({"how": "push", "mkdir": str(mk).strip()[-160:], "push": str(out).strip()[-160:], "listing": listing[:8],
                      "owner": owner})
        # Run 46625539108: the push listed the files, Sayboard registered the model, yet no session ever became
        # ready: files pushed by adbd are not the app's (owner root or shell), so the recogniser could not read
        # them. Only a model folder owned by the app (u0_aNNN) counts as placed; otherwise the fallbacks run.
        if (not ("am" in listing or "conf" in listing)) or not owner.startswith("u0_a"):
            self.adb("shell", "rm", "-rf", f"{RECOGNISER_MODEL_DIR}/{name}", check=False)
            backing = RECOGNISER_MODEL_DIR.replace("/sdcard/", "/data/media/0/")
            root = str(self.adb("root", timeout=60, check=False)).strip()
            self.adb("wait-for-device", timeout=120, check=False)
            time.sleep(3)
            uid = str(self.adb("shell", "stat", "-c", "%u", f"/data/data/{rec_pkg}", check=False)).strip()
            mk = self.adb("shell", "mkdir", "-p", backing, check=False)
            out = self.adb("push", str(tops[0]), backing + "/", timeout=600, check=False)
            own = self.adb("shell", "chown", "-R", f"{uid}:1078", backing.rsplit("/files/", 1)[0], check=False)
            self.adb("shell", "chmod", "-R", "u+rwX,g+rwX", backing, check=False)
            # Files pushed as root keep the wrong security label; the recogniser cannot see them without this
            # (the phone run 46570311448: "NO_RECOGNIZERS_INSTALLED" with the model on disk).
            self.adb("shell", "restorecon", "-R", backing.rsplit("/files/", 1)[0], check=False)
            listing = self.adb("shell", "ls", f"{backing}/{name}", check=False).split()
            tries.append({"how": "root, backing path", "adbd": root[-80:], "uid": uid, "mkdir": str(mk).strip()[-160:],
                          "push": str(out).strip()[-160:], "chown": str(own).strip()[-160:], "listing": listing[:8]})
            # Runs 46573682514 (watch) and 46570311448 (phone): files written into the backing path stayed invisible
            # to the recogniser ("error 13"). Copy once more as root through the /sdcard path, so the storage layer
            # itself gives them to the app (the phone run showed owner u0_aNNN, ext_data_rw, fuse label), then
            # restart the recogniser so it looks afresh.
            self.adb("shell", "rm", "-rf", f"/data/local/tmp/{name}", check=False)
            self.adb("push", str(tops[0]), "/data/local/tmp/", timeout=600, check=False)
            cp = self.adb("shell", "cp", "-R", f"/data/local/tmp/{name}", RECOGNISER_MODEL_DIR + "/", timeout=600, check=False)
            self.adb("shell", "am", "force-stop", rec_pkg, check=False)
            tries.append({"how": "root, through /sdcard", "cp": str(cp).strip()[-160:],
                          "labels": str(self.adb("shell", "ls", "-laZ", RECOGNISER_MODEL_DIR, check=False)).strip().splitlines()[-3:]})
            listing = self.adb("shell", "ls", f"{RECOGNISER_MODEL_DIR}/{name}", check=False).split() or listing
            # Setting the default again: the phone run read it back as another service after the model was placed.
            self.adb("shell", "settings", "put", "secure", "voice_recognition_service", RECOGNISERS[rec_pkg], check=False)
        # Sayboard uses the models its settings screen has registered (ModelsSettingsUi.reloadModels -> modelsOrder),
        # not a scan at listening time; that screen opened above, before the model was placed (phone run 46577762856:
        # "NO_RECOGNIZERS_INSTALLED" with the model on disk). Open it now, then restart the recogniser.
        # Run 46596797358: the screen opened but the model was not registered in time; a fixed 5 s wait raced the
        # app's preference write. Wait until Sayboard's own preferences (JetPref, written asynchronously to its
        # jetpref_datastore folder) name the model (adbd is root here).
        # Runs 46654249810 and 46672241443: registration failed with the model in place and owned by the app, while
        # other runs with the same placement registered it. Files written by root into the shared-storage backing path
        # are not always visible to the app through the storage layer at once, so the model is also put in the app's
        # private files folder (no storage layer in between), owned by the app and labelled for it.
        uid_now = str(self.adb("shell", "stat", "-c", "%u", f"/data/data/{rec_pkg}", check=False)).strip()
        private = f"/data/data/{rec_pkg}/files/models"
        self.adb("shell", "rm", "-rf", f"/data/local/tmp/{name}", check=False)
        self.adb("push", str(tops[0]), "/data/local/tmp/", timeout=600, check=False)
        self.adb("shell", "mkdir", "-p", private, check=False)
        self.adb("shell", "cp", "-R", f"/data/local/tmp/{name}", private + "/", timeout=600, check=False)
        self.adb("shell", "chown", "-R", f"{uid_now}:{uid_now}", f"/data/data/{rec_pkg}/files", check=False)
        self.adb("shell", "restorecon", "-R", f"/data/data/{rec_pkg}/files", check=False)
        tries.append({"how": "also in the app's private files folder", "listing": str(self.adb(
            "shell", "ls", f"{private}/{name}", check=False)).split()[:8]})
        # Run 46654249810: the first try did not register the model and the next two found the screen still running,
        # so `am start` only brought it to the front and nothing was reloaded. Each try is now a cold start.
        # Phone run 46692192896: Sayboard's settings stayed on its setup page ("Enable Keyboard") and never reached the
        # Models page that registers models. Enabling its keyboard lets the setup finish (enabled, not made default).
        ime = str(self.adb("shell", "ime", "enable", f"{rec_pkg}/.ime.IME", check=False)).strip()
        # Run 46695662305 (watch): `ime enable` answered "now enabled" but the setup page still asked for the keyboard.
        # Write it into the enabled list itself when it is missing there, and record what the system holds.
        enabled = str(self.adb("shell", "settings", "get", "secure", "enabled_input_methods", check=False)).strip()
        if f"{rec_pkg}/.ime.IME" not in enabled and f"{rec_pkg}/{rec_pkg}.ime.IME" not in enabled:
            value = f"{rec_pkg}/.ime.IME" if enabled in ("", "null") else f"{enabled}:{rec_pkg}/.ime.IME"
            self.adb("shell", "settings", "put", "secure", "enabled_input_methods", value, check=False)
        tries.append({"how": "Sayboard's keyboard enabled for its setup", "ime": ime[-160:], "enabled_before": enabled[:200],
                      "enabled_after": str(self.adb("shell", "settings", "get", "secure", "enabled_input_methods",
                                                    check=False)).strip()[:200]})
        registered, reg, settings_screens = False, "", []
        for _ in range(4):
            self.adb("shell", "am", "force-stop", rec_pkg, check=False)
            time.sleep(1)
            reg = str(self.adb("shell", "am", "start", "-W", "-n", f"{rec_pkg}/.SettingsActivity", timeout=120, check=False))
            # Sayboard registers models when its Models page loads; its settings screen does not always open there.
            time.sleep(3)
            screen = self.dump()
            models_tab = next((n for n in screen if (n.get("text") or n.get("content-desc") or "").strip().lower() == "models"), None)
            if models_tab is not None:
                # Phone run 46699054292: tapping the label's centre left the menu unchanged; tap its clickable row.
                cx, cy = centre(models_tab)
                rows = [n for n in screen if n.get("clickable") == "true" and bounds_of(n)
                        and bounds_of(n)[0] <= cx <= bounds_of(n)[2] and bounds_of(n)[1] <= cy <= bounds_of(n)[3]]
                target = min(rows, key=lambda n: (bounds_of(n)[2] - bounds_of(n)[0]) * (bounds_of(n)[3] - bounds_of(n)[1])) if rows else models_tab
                self.adb("shell", "input", "tap", *map(str, centre(target)), check=False)
            settings_screens.append({"models_tab": models_tab is not None,
                                     "texts": [n.get("text") or n.get("content-desc") for n in screen
                                               if (n.get("text") or n.get("content-desc"))][:12]})
            for _ in range(15):
                # JetPref: jetpref_datastore/. The model's own copy under files/models is not a registration.
                found = str(self.adb("shell", f"grep -rl {name} /data/data/{rec_pkg}/ 2>/dev/null | grep -v /files/models/",
                                     check=False)).strip()
                if found:
                    registered = True
                    break
                time.sleep(2)
            if registered:
                break
        self.adb("shell", "am", "force-stop", rec_pkg, check=False)
        tries.append({"how": "registered by Sayboard's settings screen", "ok": "Status: ok" in reg, "in_preferences": registered,
                      "settings_screens": settings_screens})
        if not registered:
            # Phone run 46734552611 read Sayboard's preference file after its settings screen: sl_models_order was
            # still "[]", so the recognition service had no model. Watch run 46738716534 failed the same way. On the
            # emulator only, as root, write the entry Sayboard itself writes (AppPrefs.modelsOrder: a JSON list of
            # path, name and type) pointing at the real model in its own folder. What is under test is the watch's
            # recogniser lifecycle, not Sayboard's model scan; the listening sessions still decide.
            written = self.write_sayboard_model_list(rec_pkg, name)
            tries.append({"how": "written into Sayboard's model list (emulator, root)", **written})
            registered = bool(written.get("ok"))
        if not registered:
            listing = []   # unregistered means unusable (phone run 46688311673: "NO_RECOGNIZERS_INSTALLED" on listening)
            # What Sayboard saw and kept, for the record (round 13: registration was intermittent on the watch).
            tries.append({"diagnosis": {
                "log": [l.strip()[:200] for l in str(self.adb("logcat", "-d", "-v", "brief", timeout=60, check=False)).splitlines()
                        if "ayboard" in l or "ModelsSettings" in l or "Vosk" in l][-15:],
                "data": str(self.adb("shell", "ls", "-laR", f"/data/data/{rec_pkg}/", check=False)).strip().splitlines()[:30],
                "model_dir": str(self.adb("shell", "ls", "-laZ", f"{RECOGNISER_MODEL_DIR}/{name}", check=False)).strip().splitlines()[:8],
                # What the app's own user sees through the storage layer (not root's view of the backing files).
                "as_the_app": str(self.adb("shell", "su", uid_now, "ls", RECOGNISER_MODEL_DIR, check=False)).strip()[:300]}})
        self.wrist.home(60)
        final_owner = str(self.adb("shell", "stat", "-c", "%U", f"{RECOGNISER_MODEL_DIR}/{name}", check=False)).strip()
        return {"placed": ("am" in listing or "conf" in listing) and final_owner.startswith("u0_a"), "owner": final_owner,
                "model": name, "tries": tries,
                "default": str(self.adb("shell", "settings", "get", "secure", "voice_recognition_service", check=False)).strip()}

    def write_sayboard_model_list(self, rec_pkg: str, name: str) -> dict:
        pref = str(self.adb("shell", f"find /data/data/{rec_pkg}/jetpref_datastore -name '*.jetpref' -type f 2>/dev/null",
                            check=False)).strip().splitlines()
        if not pref:
            return {"ok": False, "why": "no JetPref file"}
        path = pref[0]
        text = str(self.adb("shell", "cat", path, check=False))
        model_path = RECOGNISER_MODEL_DIR.replace("/sdcard/", "/storage/emulated/0/") + "/" + name
        entry = json.dumps([{"path": model_path, "name": "English (United States)", "type": "VoskLocal"}], separators=(",", ":"))
        line = "s;sl_models_order;" + json.dumps(entry)
        lines = text.splitlines()
        at = next((i for i, l in enumerate(lines) if l.startswith("s;sl_models_order;")), None)
        if at is None:
            lines.insert(0, line)
        else:
            lines[at] = line   # in place, as Sayboard writes it
        local = self.out / "sayboard_prefs.jetpref"
        local.write_text("\n".join(lines) + "\n")
        owner = str(self.adb("shell", "stat", "-c", "%u:%g", path, check=False)).strip()
        self.adb("shell", "am", "force-stop", rec_pkg, check=False)
        self.adb("push", str(local), "/data/local/tmp/sayboard_prefs.jetpref", check=False)
        self.adb("shell", "cp", "/data/local/tmp/sayboard_prefs.jetpref", path, check=False)
        self.adb("shell", "chown", owner, path, check=False)
        self.adb("shell", "restorecon", path, check=False)
        self.adb("shell", "rm", "-f", "/data/local/tmp/sayboard_prefs.jetpref", check=False)
        back = str(self.adb("shell", "grep", "sl_models_order", path, check=False)).strip()
        return {"ok": name in back, "file": path, "line": back[:300]}

    def journey_aosp_platform(self) -> None:
        """D1b.a, D1b.b, E2.j: the aosp flavour on a plain Android image with no Google service on it.
        The core journey above (pairing, permissions, Help, the alert on the server) ran on this image;
        here: no Google service package is installed; the app is the HOME activity, and the home key
        brings it back; and with the lock screen up it shows over it (showWhenLocked)."""
        if self.a.api_only:
            print(json.dumps({"skipped": "aosp_platform", "why": "needs the emulator (adb)"}), flush=True)
            return
        pkg = self.a.package
        t0 = time.time()
        listing = self.adb("shell", "pm", "list", "packages", timeout=120, check=False)
        google = google_services_on(listing)
        build = {k: self.adb("shell", "getprop", k, timeout=30, check=False).strip()
                 for k in ("ro.product.name", "ro.build.flavor", "ro.build.version.sdk", "ro.build.characteristics")}
        info = self.adb("shell", "dumpsys", "package", pkg, timeout=120, check=False)
        self.step("aosp_no_google_services", not google and len(listing.splitlines()) > 20, t0, google_packages=google,
                  packages_on_image=len(listing.splitlines()), image=build,
                  app_version=next((ln.strip() for ln in info.splitlines() if "versionName=" in ln), None))
        t0 = time.time()
        resolved = self.adb("shell", "cmd", "package", "query-activities", "--brief", "-a", "android.intent.action.MAIN",
                            "-c", "android.intent.category.HOME", timeout=60, check=False)
        offered = f"{pkg}/{MAIN_ACTIVITY}" in resolved
        set_out = self.adb("shell", "cmd", "package", "set-home-activity", f"{pkg}/{MAIN_ACTIVITY}", timeout=60, check=False)
        self.adb("shell", "input", "keyevent", "KEYCODE_HOME", timeout=30, check=False)
        time.sleep(4)
        home = self.wait_until(lambda: self.app_in_front() or None, 30, every=3)
        snap = self.wrist.snapshot("aosp_home")
        self.step("aosp_app_is_home", offered and bool(home), t0, home_candidates=[ln.strip() for ln in resolved.splitlines() if "/" in ln][:6],
                  set_home=set_out.strip()[:120], in_front_after_home_key=bool(home), **snap)
        t0 = time.time()
        self.adb("shell", "locksettings", "set-disabled", "false", timeout=30, check=False)
        self.adb("shell", "input", "keyevent", "KEYCODE_SLEEP", timeout=30, check=False)
        time.sleep(4)
        self.adb("shell", "input", "keyevent", "KEYCODE_WAKEUP", timeout=30, check=False)
        time.sleep(4)
        window = self.adb("shell", "dumpsys", "window", timeout=60, check=False)
        activities = self.adb("shell", "dumpsys", "activity", "activities", timeout=60, check=False)
        locked = keyguard_showing(window + "\n" + activities)
        over = self.app_in_front()
        snap = self.wrist.snapshot("aosp_over_lock_screen")
        self.step("aosp_shown_over_lock_screen", locked is True and over, t0, keyguard_showing=locked, app_in_front=over,
                  keyguard_lines=[ln.strip()[:160] for ln in (window + "\n" + activities).splitlines() if "eyguard" in ln][:8],
                  focus=[ln.strip() for ln in window.splitlines() if "mCurrentFocus" in ln][:2], **snap)
        self.adb("shell", "locksettings", "set-disabled", "true", timeout=30, check=False)
        self.adb("shell", "wm", "dismiss-keyguard", timeout=30, check=False)

    def queue_help_offline(self, prefix: str) -> set | None:
        """Connectivity off, Help pressed: queued on the wrist, nothing on the server. The alert ids before, or None."""
        w = self.wrist
        t0 = time.time()
        before = self.alert_ids()
        w.network(False)
        offline = w.wait_text(OFFLINE_LINE, 150)
        tapped = w.tap("Help") if offline else None
        waiting = w.wait_text(WAITING_FOR_CONNECTION, self.a.ui_timeout) if tapped else None
        time.sleep(5)
        arrived = new_alerts(before, self.person_alerts())
        snap = w.snapshot(f"{prefix}offline")
        ok = self.step(f"{prefix}help_queued_offline", offline is not None and tapped is not None and waiting is not None and arrived == [], t0,
                       offline_line_shown=offline is not None, waiting_shown=waiting is not None, alerts_reached_server=len(arrived), **snap)
        return before if ok else None

    def delivered_once(self, prefix: str, before: set) -> None:
        """Connectivity back: the queued Help arrives, exactly once, and the wrist hears it was received."""
        w = self.wrist
        t0 = time.time()
        w.network(True)
        arrived = self.wait_until(lambda: new_alerts(before, self.person_alerts()) or None, 240) or []
        received = w.wait_text(HELP_RECEIVED, self.a.ui_timeout) if arrived else None
        time.sleep(10)   # a duplicate would follow the first within the outbox's next attempt
        arrived = new_alerts(before, self.person_alerts())
        snap = w.snapshot(f"{prefix}online")
        self.step(f"{prefix}queue_delivered_once", len(arrived) == 1 and arrived[0].get("kind") == "help_requested" and received is not None, t0,
                  arrived=[self.brief(a) for a in arrived], **snap)
        for a in arrived:
            self.resolve(a["id"])

    def journey_offline(self) -> None:
        before = self.queue_help_offline("offline_")
        if before is None:
            self.wrist.network(True)
            return
        # C-19.a: the Help waiting in the outbox, on disk while there is no connection, is sealed.
        if not self.a.api_only:
            self.check_storage("offline_storage_sealed", require_outbox_line=True)
        self.delivered_once("offline_", before)

    def journey_server_errors(self) -> None:
        """C-24.a and C-20.b: the server answers Help with 503 three times (the demo server's test-only
        fault switch, IRA_DEMO_FAULTS=1). The watch keeps the request, tries again later each time
        (the outbox backs off: 5 s, 10 s, 20 s), and the fourth attempt opens exactly one alert."""
        if self.a.api_only:
            print(json.dumps({"skipped": "server_errors", "why": "the API-only wrist does not model the outbox's back-off"}), flush=True)
            return
        w = self.wrist
        t0 = time.time()
        for al in self.person_alerts():
            if al.get("status") != "resolved" and al.get("kind") in ("help_requested", "suspected_fall"):
                self.resolve(al["id"])
        code, rules = self.api_status("POST", "/_demo/faults", {"method": "POST", "path": "/api/v1/care/devices/me/help",
                                                                 "status": 503, "count": 3})
        if not self.step("server_errors_switch_set", code == 200, t0, status=code, rules=rules):
            return
        # A position first: a Help sent without one is followed by the position as a new urgent event,
        # and a newly queued event goes at once and takes the queue with it (by design: a new Help never
        # waits behind an older event's back-off), which would cut the back-off short (runs 46220864383
        # and 46223949386: a second attempt 3.6 s after the first refusal).
        for _ in range(3):
            self.adb("emu", "geo", "fix", str(GPS_FIX[1]), str(GPS_FIX[0]), timeout=60, check=False)
            time.sleep(2)
        offset_before = self.emulator_clock_offset()
        self.adb("logcat", "-c", check=False)
        t0 = time.time()
        before = self.alert_ids()
        tapped = w.tap("Help")
        arrived = self.wait_until(lambda: new_alerts(before, self.person_alerts()) or None, 240) or []
        offset_after = self.emulator_clock_offset()
        time.sleep(20)   # a duplicate would follow within the outbox's next attempt
        arrived = new_alerts(before, self.person_alerts())
        _, faults = self.api_status("GET", "/_demo/faults")
        hit_rows = (faults or {}).get("hits", [])
        hits = [h["at"] for h in hit_rows]
        gaps = [round(b - a, 1) for a, b in zip(hits, hits[1:])]
        # Which Help each refused attempt carried: one key means one request backing off; a new key
        # means a second Help was queued (it goes at once and takes the first with it, by design).
        keys = [str(h.get("key") or "")[:8] for h in hit_rows]
        # Every device POST the server saw while the rule was set, as seconds after the first refusal,
        # and the watch's own record of each attempt (Syncer: kind, attempt, ms to its due time): what
        # else went in the pass that carried the early second attempt, if anything did.
        first = hits[0] if hits else t0
        seen = [{"t": round(r["at"] - first, 2), "path": r["path"].rsplit("/devices/me/", 1)[-1],
                 "key": str(r.get("key") or "")[:8], "bytes": r.get("bytes")} for r in (faults or {}).get("seen", [])]
        outbox_log = [ln.strip() for ln in
                      self.adb("logcat", "-d", "-s", "IraOutbox:I", "-v", "time", timeout=60, check=False).splitlines()
                      if "send kind=" in ln][-20:]
        snap = w.snapshot("server_errors_sent")
        self.step("server_errors_help_kept_and_sent_once",
                  tapped is not None and len(hits) == 3 and len(arrived) == 1 and arrived[0].get("kind") == "help_requested", t0,
                  refused_with_503=len(hits), alerts_opened=len(arrived), alert=self.brief(arrived[0]) if arrived else None, **snap)
        # The outbox backs off (Outbox.failed: 5 s, then 10 s), and the drain is woken when each wait ends
        # (CareForegroundService.scheduleRetry). C-20.b's short first wait (3.8 to 4.3 s over four runs) was a
        # late position queued during the back-off that sent the Help again early (run 46335670286:
        # "attempts=1 dueInMs=993 queue=help:1,help_location:0"); a position now waits out the back-off.
        # So: one key, the first wait at least the nominal 5 s (0.2 s for the two clocks), the second at
        # least 10 s and not held for the sync loop (under 16 s; it was 17.9 to 20.9 s), and no attempt the
        # watch made before its due time.
        early = [ln for ln in outbox_log if re.search(r"attempts=[1-9]\d* dueInMs=([1-9]\d{2,})", ln)]
        located = self.alert(arrived[0]["id"]) if arrived else {}
        self.step("server_errors_backed_off", len(gaps) == 2 and len(set(keys)) == 1 and gaps[0] >= 4.8 and 9.8 <= gaps[1] < 16.0
                  and not early, t0, attempts_sent_early=early,
                  gaps_s=gaps, idempotency_keys=keys, alert_has_position=located.get("location_latitude") is not None,
                  emulator_clock_offset_s={"before": offset_before, "after": offset_after},
                  device_posts_seen=seen, watch_outbox_attempts=outbox_log)
        for al in arrived:
            self.resolve(al["id"])

    def emulator_clock_offset(self) -> float | None:
        """The emulator's wall clock minus the host's, in seconds (the outbox times its back-off by the wall
        clock, so a correction during the back-off changes the gap the server sees)."""
        try:
            host = time.time()
            out = self.adb("shell", "date", "+%s.%N", timeout=30, check=False).strip()
            return round(float(out) - (host + time.time()) / 2, 3)
        except (ValueError, RuntimeError, subprocess.TimeoutExpired):
            return None

    def check_storage(self, name: str, require_outbox_line: bool = False) -> None:
        """The watch's files and pairing store read with run-as: every stored line sealed (`s1:`), every
        pairing-store value sealed, and neither the device id nor the person id the journey knows anywhere
        in plain text. `require_outbox_line`: an urgent event must be waiting on disk for the step to count."""
        t0 = time.time()
        pkg, dev_id, pid = self.a.package, str(self.device["id"]), str(self.person["id"])
        listing = self.adb("shell", "run-as", pkg, "ls", "files", "shared_prefs", timeout=60, check=False)
        files = [f for f in listing.split() if f.endswith((".jsonl", ".xml", ".unreadable"))]
        report, plain_hits, unsealed, outbox_lines = {}, [], [], 0
        for f in files:
            where = "shared_prefs" if f.endswith(".xml") else "files"
            body = self.adb("shell", "run-as", pkg, "cat", f"{where}/{f}", timeout=60, check=False)
            if dev_id in body or pid in body:
                plain_hits.append(f)
            if f.endswith(".jsonl"):
                lines = [l for l in body.splitlines() if l.strip()]
                bad = [l[:3] for l in lines if not l.startswith("s1:")]
                unsealed += [f] if bad else []
                outbox_lines += len(lines) if f.startswith("outbox-") else 0
                report[f] = {"lines": len(lines), "unsealed": len(bad)}
            else:
                values = re.findall(r'<string name="([^"]+)">([^<]*)</string>', body)
                # The pairing store holds the token and ids, so every value is sealed; other stores
                # (libraries' own settings) are only checked for the ids above.
                bad = [k for k, v in values if v and not v.startswith("s1:")] if f == "care_pairing.xml" else []
                unsealed += [f"{f}:{k}" for k in bad]
                report[f] = {"values": len(values), "unsealed": bad}
        ok = bool(files) and not plain_hits and not unsealed and "care_pairing.xml" in files
        if require_outbox_line:
            ok = ok and outbox_lines > 0
        self.step(name, ok, t0, files=report, outbox_lines=outbox_lines, plain_text_ids_in=plain_hits, unsealed=unsealed,
                  per_wearer_files=[f for f in files if f.endswith(".jsonl") and "-" in f])

    def journey_reboot(self) -> None:
        """A Help queued offline, then a reboot: monitoring comes back by itself (BootReceiver), the
        home screen is there, and the queue drains once when connectivity returns."""
        w = self.wrist
        before = self.queue_help_offline("reboot_")
        if before is None:
            w.network(True)
            return
        t0 = time.time()
        seconds = w.reboot(self.a.boot_timeout)
        running = self.wait_until(w.service_running, 180)
        self.step("reboot_monitoring_resumed", bool(running), t0, boot_seconds=seconds, service_running=bool(running))
        t0 = time.time()
        home = w.home(self.a.ui_timeout)
        snap = w.snapshot("after_reboot")
        self.step("reboot_home_screen", home, t0, **snap)
        self.delivered_once("reboot_", before)

    def journey_permission(self) -> None:
        """The body-sensor permission revoked: the permission screen, and the server told (D1.g); then granted again."""
        w = self.wrist
        t0 = time.time()
        changes = [w.set_permission(p, False) for p in SENSOR_PERMISSIONS]
        w.home(30)   # revoking kills the app; bring it back (its permission screen, not home)
        shown = w.wait_text(PERMISSION_TITLE, self.a.ui_timeout)
        snap = w.snapshot("permission")
        self.step("permission_revoked_shown", shown is not None and all(c["ok"] for c in changes), t0, changes=changes, **snap)
        t0 = time.time()
        reported = self.wait_until(lambda: next((d for d in self.devices() if str(d["id"]) == str(self.device["id"])
                                                 and d.get("background_sensor_permission") is False), None), 240)
        self.step("permission_revoked_reported", reported is not None, t0,
                  background_sensor_permission=(reported or {}).get("background_sensor_permission"), last_sync_at=(reported or {}).get("last_sync_at"))
        t0 = time.time()
        changes = [w.set_permission(p, True) for p in reversed(SENSOR_PERMISSIONS)]
        home = w.home(self.a.ui_timeout)
        recovered = self.wait_until(lambda: next((d for d in self.devices() if str(d["id"]) == str(self.device["id"])
                                                  and d.get("background_sensor_permission") is True), None), 240)
        snap = w.snapshot("permission_back")
        self.step("permission_regranted_recovered", home and recovered is not None and all(c["ok"] for c in changes), t0,
                  changes=changes, background_sensor_permission=(recovered or {}).get("background_sensor_permission"), **snap)

        # D1.g: the battery level the watch reports reaches the server's device row.
        t0 = time.time()
        self.adb("shell", "dumpsys", "battery", "set", "level", str(BATTERY_TEST_LEVEL), timeout=60, check=False)
        battery = self.wait_until(lambda: next((d for d in self.devices() if str(d["id"]) == str(self.device["id"])
                                                and d.get("battery_percent") == BATTERY_TEST_LEVEL), None), 300)
        self.adb("shell", "dumpsys", "battery", "set", "level", "80", timeout=60, check=False)
        self.step("battery_level_reported", battery is not None, t0, set_to=BATTERY_TEST_LEVEL,
                  battery_percent=(battery or {}).get("battery_percent"))

    def journey_visit(self) -> None:
        """A carer's visit on the wrist (D1.b): planned, the wrist says the carer is coming; marked arrived, the wrist
        says the carer is here and acknowledges it to the server (scheduled check-ins then pause, care/checkin_cycle.py);
        departed, the line goes."""
        w, pid = self.wrist, self.person["id"]
        t0 = time.time()
        visit = self.api("POST", f"/api/v1/care/people/{pid}/visits",
                         {"planned_start": iso_now(20 * 60), "planned_end": iso_now(80 * 60), "carer_name": VISIT_CARER,
                          "purpose": "Emulator journey."}, self.h)
        # A Help request closed in the last ten minutes still shows first ("This is now resolved."): wait that out.
        coming = w.wait_text(f"{VISIT_CARER} is coming", 720)
        snap = w.snapshot("visit_expected")
        if not self.step("visit_expected_shown", bool(visit.get("id")) and coming is not None, t0, visit_id=visit.get("id"), **snap):
            return
        t0 = time.time()
        self.api("POST", f"/api/v1/care/visits/{visit['id']}/arrive", {}, self.h)
        here = w.wait_text(f"{VISIT_CARER} is here", 300)
        snap = w.snapshot("visit_here")
        row = self.wait_until(lambda: (lambda r: r if r.get("acknowledged_at") else None)(
            self.api("GET", f"/api/v1/care/visits/{visit['id']}", None, self.h)), 180)
        self.step("visit_here_shown_and_acknowledged", here is not None and row is not None, t0,
                  status=(row or {}).get("status"), acknowledged_at=(row or {}).get("acknowledged_at"), **snap)
        t0 = time.time()
        self.api("POST", f"/api/v1/care/visits/{visit['id']}/depart", {"outcome": "all_well", "notes": "Emulator journey."}, self.h)
        gone = self.wait_until(lambda: not any(f"{VISIT_CARER} is here" in t for t in w.visible()), 300, every=5)
        snap = w.snapshot("visit_departed")
        self.step("visit_departed_cleared", bool(gone), t0, **snap)

    def journey_storage(self) -> None:
        """C-19.a, at rest after the groups before it: the same checks as `offline_storage_sealed`
        (which runs while a Help waits on disk), on whatever the watch now holds."""
        if self.a.api_only:
            print(json.dumps({"skipped": "storage", "why": "needs the emulator (adb)"}), flush=True)
            return
        self.check_storage("storage_sealed_on_disk")

    def journey_storage_fault(self) -> None:
        """C-19.c: the storage key made unusable (the debug build's switch, StorageFaultReceiver), then a
        Help pressed offline. Nothing sensitive is written in plain text: the Help is on disk minimised
        (no position, no words), a late position is not written at all, readings stay in memory. The Help
        still reaches the server exactly once when the connection returns (after the key works again)."""
        if self.a.api_only:
            print(json.dumps({"skipped": "storage_fault", "why": "needs the emulator (adb) and the debug build"}), flush=True)
            return
        pkg, w = self.a.package, self.wrist
        t0 = time.time()
        out = self.adb(*storage_fault_broadcast(pkg, True), timeout=60, check=False)
        if not self.step("storage_fault_on", "Broadcast completed" in out, t0, output=out.strip()[-200:]):
            return
        try:
            for _ in range(2):   # a position for the Help to leave out, and a late one to refuse
                self.adb("emu", "geo", "fix", str(GPS_FIX[1]), str(GPS_FIX[0]), timeout=60, check=False)
                time.sleep(2)
            before = self.queue_help_offline("storage_fault_")
            if before is None:
                return
            time.sleep(20)   # room for a late position and a few readings to be (not) written
            t0 = time.time()
            listing = self.adb("shell", "run-as", pkg, "ls", "files", timeout=60, check=False)
            stores = {f: [l for l in self.adb("shell", "run-as", pkg, "cat", f"files/{f}", timeout=60, check=False).splitlines() if l.strip()]
                      for f in listing.split() if f.endswith(".jsonl")}
            outbox = [l for f, ls in stores.items() if f.startswith("outbox-") for l in ls]
            readings = [l for f, ls in stores.items() if f.startswith("readings-") for l in ls]
            plain_help = [json.loads(l[3:]) for l in outbox if l.startswith("p1:") and '"kind":"help"' in l]
            problems = plain_line_problems(outbox)
            problems += ["a reading written unsealed" for l in readings if not l.startswith("s1:")][:1]
            if any(p in l for p in position_strings(GPS_FIX) for ls in stores.values() for l in ls if not l.startswith("s1:")):
                problems.append("the position appears in plain text")
            self.step("storage_fault_nothing_sensitive_in_clear", len(plain_help) == 1 and not problems, t0,
                      unsealed_help_events=len(plain_help), problems=problems,
                      stores={f: {"lines": len(ls), "unsealed": sum(1 for l in ls if not l.startswith("s1:"))} for f, ls in stores.items()})
        finally:
            self.adb(*storage_fault_broadcast(pkg, False), timeout=60, check=False)
        self.delivered_once("storage_fault_", before)

    def journey_readings(self) -> None:
        """D1.c and E3.b: the watch's heart-rate and on-wrist readings are batched and reach the server,
        and in a simulated-sensor build every one says so in its unit ("bpm simulated")."""
        if self.a.api_only:
            print(json.dumps({"skipped": "readings", "why": "needs the emulator (adb)"}), flush=True)
            return
        t0 = time.time()
        pid, dev_id = self.person["id"], str(self.device["id"])

        def mine():
            rows = self.api("GET", f"/api/v1/care/people/{pid}/vitals?limit=1000", None, self.h).get("vitals", [])
            rows = [r for r in rows if str(r.get("device_id")) == dev_id and r.get("kind") in ("heart_rate", "on_wrist", "steps")]
            return rows if {"heart_rate", "on_wrist"} <= {r["kind"] for r in rows} else None
        rows = self.wait_until(mine, 360, every=10) or []
        kinds = collections.Counter(r["kind"] for r in rows)
        uploads = len({r.get("received_at") for r in rows})
        self.step("readings_reached_server", bool(rows) and uploads < len(rows), t0,
                  readings=dict(kinds), uploads=uploads, sample=[{k: r.get(k) for k in ("kind", "value", "unit", "recorded_at")} for r in rows[:3]])
        units = sorted({r.get("unit") or "" for r in rows})
        self.step("readings_marked_simulated", bool(rows) and all("simulated" in u for u in units), t0, units=units)

    def journey_activity(self) -> None:
        """F7.d: activity estimation running in the watch app. A real recording of a person walking (UCI HAR)
        is played into the emulator's accelerometer and gyroscope through its console at 25 Hz, and the
        watch's own estimate shows on the face: "On the move today: about N min". Without the replay the
        emulator's sensors are still (a still gyroscope reads as a sensor fault), so no line shows."""
        if self.a.api_only:
            print(json.dumps({"skipped": "activity", "why": "needs the emulator's sensors"}), flush=True)
            return
        w = self.wrist
        self.quiet_face("before_activity")   # the line shows only when no Help is open or closing
        t0 = time.time()
        before = any("On the move today" in t for t in w.visible())
        walk, why = self.walking_recording()
        console = EmulatorConsole.connect(self.a.serial) if walk else None
        if not self.step("activity_replay_prepared", console is not None and len(walk) >= 1500 and not before, t0,
                         samples=len(walk), console=console is not None, line_before_replay=before, error=why):
            return
        t0 = time.time()
        # Six rounds (192 s): the face shows the line once a whole minute of 10 s windows has been classified
        # active, and on a loaded runner some windows come out unavailable, uncertain or still (runs
        # 46335730946, 46335670286 and 46355932382 fell short with three rounds, 96 s).
        replay = self.replay_walking(console, walk, rounds=ACTIVITY_LINE_ROUNDS)
        shown = w.wait_text("On the move today", 60)
        answered = None
        if shown is None:
            # Run 46664341685: the server's check-in cycle put "How are you feeling today?" on the face during the
            # replay, and the face (rightly) hides the activity line while a question waits. Answer it as the
            # wearer would, then look again; the answer is recorded with the step.
            question = next((t for t in w.visible()[:2] if t.rstrip().endswith("?")), None)
            if question and w.tap("I'm OK"):
                answered = question
                shown = w.wait_text("On the move today", 60)
        extra = None
        if shown is None:
            # The line needs a whole minute of windows classified active, and passing runs show it only just
            # ("about 1 min", run 48506196253); run 48511957138 fell short after six rounds on a loaded
            # runner. The walk is played for three more rounds before the step fails: still the watch's own
            # estimate from the same recording, given the time a slow emulator needs.
            extra = self.replay_walking(console, walk, rounds=ACTIVITY_LINE_EXTRA_ROUNDS)
            shown = w.wait_text("On the move today", 60)
        console.close()
        snap = w.snapshot("activity_line")
        self.step("activity_estimate_shown", shown is not None, t0, **replay, line=(shown or {}).get("text"),
                  question_answered_first=answered, extra_replay=extra, **snap)

    def walking_recording(self) -> tuple[list, str | None]:
        """UCI HAR walking (accelerometer and gyroscope, 50 Hz), fetched with its pin; ([], why) on failure."""
        try:
            zip_path = str(self.out / "uci_har.zip")
            fetch_pinned(HAR_URL, zip_path, HAR_SHA256)
            return har_walking(zip_path), None
        except Exception as exc:  # noqa: BLE001 - recorded, not hidden
            return [], f"{type(exc).__name__}: {str(exc)[:200]}"

    @staticmethod
    def replay_walking(console: "EmulatorConsole", walk: list, rounds: int) -> dict:
        """Play the recording into the emulator's accelerometer and gyroscope at 25 Hz (every second sample)."""
        sent, period = 0, 0.04
        start = time.monotonic()
        half = walk[::2]
        for r in range(rounds):
            for k, (ax, ay, az, gx, gy, gz) in enumerate(half):
                pause = start + (r * len(half) + k) * period - time.monotonic()
                if pause > 0:
                    time.sleep(pause)
                console.send(f"sensor set acceleration {ax * STANDARD_GRAVITY:.4f}:{ay * STANDARD_GRAVITY:.4f}:{az * STANDARD_GRAVITY:.4f}")
                console.send(f"sensor set gyroscope {gx:.4f}:{gy:.4f}:{gz:.4f}")
                sent += 1
        # The console stays open: the caller may replay again (the extra rounds) and closes it after its last
        # use. Run 49030015847 died with "Bad file descriptor" when the extra rounds wrote to a console this
        # method had closed.
        return {"samples_sent": sent, "replay_s": round(time.monotonic() - start, 1)}

    def journey_activity_hours(self) -> None:
        """F7.f: the activity estimate is summarised on the watch into periods and sent only under the
        person's activity-sharing consent. With consent off, walking is replayed and the open period is
        closed (the debug build's close-the-hour receiver, so the run need not wait for the top of the
        hour): nothing reaches the server, which still holds nothing once consent is then granted. With
        consent on, the same again: the period arrives, from this watch, marked simulated."""
        if self.a.api_only:
            print(json.dumps({"skipped": "activity_hours", "why": "needs the emulator's sensors"}), flush=True)
            return
        pid = self.person["id"]
        t0 = time.time()
        consents = self.api("GET", f"/api/v1/care/people/{pid}/consents", None, self.h)
        for c in consents.get("consents", []):
            if c.get("kind") == "activity_sharing" and c.get("granted") and not c.get("revoked_at"):
                self.api("POST", f"/api/v1/care/consents/{c['id']}/revoke", {}, self.h)
        walk, why = self.walking_recording()
        time.sleep(120)   # the watch reads the consent from /devices/me at its next sync (every 60 s)
        console = EmulatorConsole.connect(self.a.serial) if walk else None
        if not self.step("activity_hours_prepared", console is not None, t0, error=why):
            return
        replay = self.replay_walking(console, walk, rounds=2)
        console.close()
        self.adb(*activity_hour_broadcast(self.a.package), timeout=60, check=False)
        time.sleep(90)
        granted = self.api("POST", f"/api/v1/care/people/{pid}/consents",
                           {"kind": "activity_sharing", "granted": True, "granted_by": "person",
                            "granted_by_name": "Emulator journey", "note": "F7.f emulator journey."}, self.h)
        after_off = self.api("GET", f"/api/v1/care/people/{pid}/activity?days=1&weeks=1", None, self.h)
        self.step("activity_hours_not_sent_without_consent", bool(granted.get("id")) and after_off.get("sharing") is True
                  and after_off.get("sources") == [], t0, **replay, sources=after_off.get("sources"))
        t0 = time.time()
        time.sleep(120)   # the watch learns of the consent
        console = EmulatorConsole.connect(self.a.serial)
        replay = self.replay_walking(console, walk, rounds=2) if console else {"samples_sent": 0}
        if console:
            console.close()
        self.adb(*activity_hour_broadcast(self.a.package), timeout=60, check=False)
        got = self.wait_until(lambda: (lambda a: a if "simulated" in (a.get("sources") or []) else None)(
            self.api("GET", f"/api/v1/care/people/{pid}/activity?days=1&weeks=1", None, self.h)), 240, every=10)
        today = ((got or {}).get("days") or [None])[-1]
        self.step("activity_hours_sent_under_consent", got is not None, t0, **replay,
                  sources=(got or {}).get("sources"), today=today)

    def journey_second_wearer(self) -> None:
        """C-21.a: the watch passed to a second wearer. The coordinator revokes the first wearer's watch
        (the watch goes back to pairing), it is paired to the second person, and nothing of the first
        wearer's reaches the second: no reading recorded before the new pairing arrives under the second
        person, and on disk each wearer keeps their own files."""
        if self.a.api_only:
            print(json.dumps({"skipped": "second_wearer", "why": "needs the emulator (adb)"}), flush=True)
            return
        w = self.wrist
        people = self.creds.get("people", [])
        t0 = time.time()
        if len(people) < 2:
            self.step("second_wearer_paired", False, t0, reason="the seed has one person")
            return
        first, second = self.person, people[1]
        old_dev = self.device
        self.api("POST", f"/api/v1/care/devices/{old_dev['id']}/revoke", {}, self.h)
        back = w.wait_text(PAIR_TITLE, 240)
        snap = w.snapshot("second_wearer_revoked")
        if not self.step("first_wearer_revoked_back_to_pairing", back is not None, t0, **snap):
            return
        dev2 = self.api("POST", f"/api/v1/care/people/{second['id']}/devices", {"platform": "wearos"}, self.h)
        paired_at = dt.datetime.now(dt.timezone.utc)
        if not w.pair(dev2["pairing_code"], dev2, "second_wearer_"):
            return
        w.home(self.a.ui_timeout)
        t0 = time.time()
        time.sleep(150)   # more than two upload intervals (60 s): anything queued would have gone by now

        def rows(person, device_id):
            got = self.api("GET", f"/api/v1/care/people/{person['id']}/vitals?limit=1000", None, self.h).get("vitals", [])
            return [r for r in got if str(r.get("device_id")) == str(device_id)]
        second_rows = rows(second, dev2["id"])
        early = [r for r in second_rows
                 if dt.datetime.fromisoformat(str(r["recorded_at"]).replace("Z", "+00:00")) < paired_at - dt.timedelta(seconds=5)]
        listing = self.adb("shell", "run-as", self.a.package, "ls", "files", timeout=60, check=False).split()
        safe = lambda pid: re.sub(r"[^A-Za-z0-9_-]", "_", str(pid))[:64]
        first_files = [f for f in listing if f.endswith(f"-{safe(first['id'])}.jsonl")]
        second_files = [f for f in listing if f.endswith(f"-{safe(second['id'])}.jsonl")]
        snap = w.snapshot("second_wearer_home")
        self.step("second_wearer_data_kept_apart", bool(second_rows) and not early and bool(first_files) and bool(second_files), t0,
                  second_wearer_readings=len(second_rows), recorded_before_pairing=len(early),
                  early=[{k: r.get(k) for k in ("kind", "value", "recorded_at", "received_at")} for r in early[:5]],
                  paired_at=paired_at.isoformat(),
                  first_wearer_files=first_files, second_wearer_files=second_files, **snap)
        self.person, self.device = second, dev2

    def journey_crash(self) -> None:
        """C-20.a: the readings queue survives the app being killed while it writes. Offline, so readings
        pile up on disk; the app is killed abruptly (kill -9) three times while it is still writing; after
        each restart no line is lost and every line is whole and sealed. Back online, the queue is sent."""
        if self.a.api_only:
            print(json.dumps({"skipped": "crash", "why": "needs the emulator (adb)"}), flush=True)
            return
        w, pkg = self.wrist, self.a.package
        name = f"readings-{re.sub(r'[^A-Za-z0-9_-]', '_', str(self.person['id']))[:64]}.jsonl"

        def lines() -> list[str]:
            body = self.adb("shell", "run-as", pkg, "cat", f"files/{name}", timeout=60, check=False)
            return [l for l in body.splitlines() if l.strip()]

        def whole(line: str) -> bool:
            import base64
            if not line.startswith("s1:"):
                return False
            try:
                return len(base64.b64decode(line[3:], validate=True)) > 28   # 12-byte nonce + 16-byte tag + data
            except Exception:  # noqa: BLE001
                return False
        t0 = time.time()
        w.network(False)
        # Something on disk to lose (run 46242636426: the real-sensor emulator wrote 4 lines in 4 minutes).
        grew = self.wait_until(lambda: len(lines()) >= 3 or None, 240, every=10)
        kills = []
        for _ in range(3):
            have = len(lines())
            pid = self.adb("shell", "pidof", pkg, timeout=60, check=False).strip()
            self.adb("shell", "run-as", pkg, "kill", "-9", pid, timeout=60, check=False) if pid else None
            time.sleep(3)
            w.home(self.a.ui_timeout)   # the app and its service start again
            back = self.wait_until(lambda: self.adb("shell", "pidof", pkg, timeout=60, check=False).strip() or None, 60)
            time.sleep(15)              # readings are written again
            now = lines()
            kills.append({"pid": pid, "lines_before": have, "lines_after": len(now), "restarted": bool(back),
                          "all_whole_and_sealed": all(whole(l) for l in now)})
        listing = self.adb("shell", "run-as", pkg, "ls", "files", timeout=60, check=False).split()
        unreadable = [f for f in listing if f.endswith(".unreadable")]
        on_disk = len(lines())
        self.step("crash_queue_intact", bool(grew) and all(k["restarted"] and k["lines_after"] >= k["lines_before"]
                                                         and k["all_whole_and_sealed"] for k in kills), t0,
                  kills=kills, unreadable_files=unreadable, lines_on_disk=on_disk)
        t0 = time.time()
        before = {str(r["id"]) for r in self.api("GET", f"/api/v1/care/people/{self.person['id']}/vitals?limit=5000", None, self.h).get("vitals", [])}
        queued = lines()   # what must go: the lines on disk as the network comes back (sealed, so compared as written)
        w.network(True)
        sent = self.wait_until(lambda: queue_sent(queued, lines()), 300, every=10)
        now = lines()
        after = {str(r["id"]) for r in self.api("GET", f"/api/v1/care/people/{self.person['id']}/vitals?limit=5000", None, self.h).get("vitals", [])}
        self.step("crash_queue_sent_after", bool(sent) and len(after - before) >= len(queued), t0,
                  queued=len(queued), new_readings_on_server=len(after - before),
                  still_queued_from_before=len(set(queued) & set(now)), written_since=len(set(now) - set(queued)))

    def confirm_unpair(self) -> tuple[str | None, dict]:
        """On the unpair warning: bring its bottom into view and tap Unpair by its own description
        (runs 46335670286 and 46341229896 tapped "Unpair" and landed on Keep paired). Returns the
        label tapped and where the buttons were just before the tap."""
        w = self.wrist
        placed: dict = {}
        if not hasattr(w, "scroll_to_text"):
            return w.tap("Unpair. IRA stops", "Unpair"), placed

        def where() -> dict:
            return {n.get("content-desc") or n.get("text"): n.get("bounds")
                    for n in w.s.dump() if any(k in (n.get("content-desc") or n.get("text") or "") for k in ("Unpair", "Keep paired"))}

        def confirmed() -> int:
            out = self.adb("logcat", "-d", "-s", "IraUnpair:I", timeout=60, check=False)
            return sum(1 for ln in out.splitlines() if "IraUnpair" in ln and "confirmed" in ln)

        # A slow drag, not a 300 ms swipe: a swipe flings the list, and a tap that lands while the list
        # is still moving only stops the fling and never reaches the button (run 48389202902, job
        # 148608007309: the warning stayed on screen and the app logged no "confirmed"). Then wait
        # until the buttons stand still in two dumps in a row before tapping.
        w.s.adb("shell", "input", "swipe", "227", "380", "227", "140", "1200", check=False)
        placed = where()
        for _ in range(6):
            time.sleep(0.8)
            now = where()
            if now == placed:
                break
            placed = now
        before = confirmed()
        tapped = None
        # If the app did not log the confirm and the warning is still shown, the tap was lost: tap once
        # more. Every tap is counted in the step's "confirm_taps", never hidden.
        for attempt in range(2):
            tapped = w.tap("Unpair. IRA stops", "Unpair")
            self.confirm_taps = attempt + 1
            if tapped is None or self.wait_until(lambda: confirmed() > before or None, 8):
                break
            if w.wait_text(UNPAIR_WARNING, 2) is None:
                break
        return tapped, placed

    def watch_log(self, lines: int = 600, keep: int = 40) -> list[str]:
        """The watch app's and the activity manager's recent log lines (what moved the screen)."""
        out = self.adb("logcat", "-d", "-t", str(lines), timeout=60, check=False)
        words = ("care.ira", "MainActivity", "ActivityTaskManager", "IraOutbox", "IraUnpair", "IraMain", "Unpair", "AndroidRuntime")
        return [ln.strip()[:240] for ln in out.splitlines() if any(k in ln for k in words) and not uiautomator_noise(ln)][-keep:]

    def journey_buttons(self) -> None:
        """Every button of the paired watch that no other group presses, each for its visible result: About
        and its Back; Talk to IRA (the button reads Talking…, IRA says it is listening, then what it says when
        it hears nothing: the emulator image has no recogniser, so a reply is not exercised here, see the
        recogniser group and Task 3a); the Not today choice of a medicine reminder, recorded as a skipped
        dose. Help, I'm OK, Done, Later, Unpair and Keep paired are pressed by the groups named after them;
        the pairing screen's buttons by pairing_screen_buttons."""
        w, pid = self.wrist, self.person["id"]
        self.quiet_face("before_buttons")
        # About, and Back to the face.
        t0 = time.time()
        btn = w.scroll_to_text("About") if hasattr(w, "scroll_to_text") else w.wait_text("About", 30)
        tapped = w.tap("About") if btn is not None else None
        title = w.wait_text(ABOUT_TITLE, self.a.ui_timeout) if tapped else None
        snap = w.snapshot("about")
        if not self.step("about_shown", title is not None, t0, tapped=tapped, button_bounds=(btn or {}).get("bounds"), **snap):
            return
        t0 = time.time()
        back = w.tap("Back")
        home = w.wait_text("I'm OK", self.a.ui_timeout) if back else None   # the quiet face's first button
        self.step("about_back_to_face", home is not None, t0, tapped=back)

        # Talk to IRA.
        t0 = time.time()
        btn = w.scroll_to_text(TALK_BUTTON) if hasattr(w, "scroll_to_text") else w.wait_text(TALK_BUTTON, 30)
        tapped = w.tap(TALK_BUTTON) if btn is not None else None
        seen = {"talking": False, "listening": False, "not_heard": False, "captions": []}
        deadline = time.time() + LISTEN_S + 90
        while tapped and time.time() < deadline:
            shown = w.visible()
            seen["talking"] |= TALKING in shown
            for cap in (t[len(CAPTION_DESC):] for t in shown if t.startswith(CAPTION_DESC)):
                if cap not in seen["captions"]:
                    seen["captions"].append(cap)
            seen["listening"] |= LISTENING_LINE in seen["captions"]
            seen["not_heard"] |= NOT_HEARD_LINE in seen["captions"]
            if seen["not_heard"] or (seen["talking"] and TALK_BUTTON in shown and seen["captions"]):
                break
        restored = w.wait_text(TALK_BUTTON, 60) if tapped else None
        snap = w.snapshot("after_talk")
        self.step("talk_button_answers", tapped is not None and (seen["talking"] or seen["listening"])
                  and bool(seen["captions"]) and restored is not None, t0, reply_exercised=False,
                  note="no recogniser on the emulator image: the visible result is what IRA says when nothing is heard",
                  **seen, **snap)

        # Not today, on a medicine reminder: the dose is recorded as skipped, the reminder finished.
        meds = self.api("GET", f"/api/v1/care/people/{pid}/medications", None, self.h)["medications"]
        med = meds[0]
        t0 = time.time()
        rem = self.api("POST", f"/api/v1/care/people/{pid}/reminders",
                       {"text": "", "due_at": iso_now(0), "kind": "medication", "medication_id": med["id"]}, self.h)
        asked = self.wait_until(lambda: checkin_for_reminder(self.checkins(), rem["id"], ("asked", "repeated")), self.a.reminder_timeout)
        shown = w.wait_text("Not today", self.a.ui_timeout) if asked else None
        snap = w.snapshot("reminder_skip")
        tapped = w.tap("Not today") if shown else None
        answered = self.wait_until(lambda: checkin_for_reminder(self.checkins(), rem["id"], ("answered",)), self.a.ui_timeout) if tapped else None
        rem_after = self.reminder(rem["id"]) or {}
        skipped = [e for e in self.med_events() if str(e.get("medication_id")) == str(med["id"]) and e.get("status") == "skipped"]
        summary = (answered or {}).get("answer_summary") or ""
        self.step("medication_not_today_recorded", tapped is not None and answered is not None and rem_after.get("status") == "skipped"
                  and summary.startswith("Pressed Not today on the watch.") and len(skipped) >= 1, t0,
                  reminder_status=rem_after.get("status"), answer_summary=summary, answered_via=(answered or {}).get("answered_via"),
                  skipped_doses=len(skipped), taken_doses=len(taken_doses(self.med_events(), med["id"])), voice_exercised=False, **snap)

    def journey_unpair(self) -> None:
        """Unpairing from the wrist, with its warning; the server's row; a dead token; pairing again."""
        w, pid = self.wrist, self.person["id"]
        self.quiet_face("before_unpair")
        t0 = time.time()
        # The Unpair button waits for a quiet face (the server reports a closed SOS for ten minutes,
        # which quiet_face has already waited out) and sits below the fold of the home column.
        btn = w.scroll_to_text(*UNPAIR_BUTTON) if hasattr(w, "scroll_to_text") else w.wait_text(UNPAIR_BUTTON[0], 30)
        if btn is None:
            btn = w.wait_text(UNPAIR_BUTTON[1], min(self.a.sos_idle_timeout, 300))
            if btn is not None and hasattr(w, "scroll_to_text"):
                btn = w.scroll_to_text(*UNPAIR_BUTTON)
        tapped = w.tap("Unpair watch…", "Unpair this watch") if btn else None
        warning = w.wait_text(UNPAIR_WARNING, self.a.ui_timeout) if tapped else None
        keep = w.wait_text("Keep paired", 30) if warning else None
        snap = w.snapshot("unpair")
        if not self.step("unpair_warning_shown", warning is not None and keep is not None, t0, **snap):
            return
        t0 = time.time()
        tapped, placed = self.confirm_unpair()
        pairing = w.wait_text(PAIR_TITLE, min(self.a.ui_timeout, 90)) if tapped else None
        attempts = [{"tapped": tapped, "buttons_placed": placed, "confirm_taps": getattr(self, "confirm_taps", 1)}]
        if pairing is None and hasattr(w, "scroll_to_text") and w.s.wait_for_app_screen(5, max_relaunch=0, desc_prefix=HELP_DESC) is not None:
            # The face went home and the watch never asked the server (job 141799041522, and runs
            # 46335670286 and 46341229896 before the unpair screen could scroll). Record what the watch
            # logged, then open Unpair and confirm once more: the retry is in the step, never hidden.
            attempts[0]["face_went_home"] = True
            attempts[0]["watch_log"] = self.watch_log()
            again = w.scroll_to_text(*UNPAIR_BUTTON)
            if again is not None and w.tap("Unpair watch…", "Unpair this watch") and w.wait_text(UNPAIR_WARNING, self.a.ui_timeout):
                tapped, placed = self.confirm_unpair()
                attempts.append({"tapped": tapped, "buttons_placed": placed, "confirm_taps": getattr(self, "confirm_taps", 1)})
                pairing = w.wait_text(PAIR_TITLE, self.a.ui_timeout) if tapped else None
        row = self.wait_until(lambda: next((d for d in self.devices() if str(d["id"]) == str(self.device["id"]) and d.get("status") == "revoked"), None), 60)
        notice = next((a for a in self.person_alerts() if a.get("kind") == "watch_unpaired"), None)
        snap = w.snapshot("unpaired")
        # The app's own lines say whether the confirm reached it and what the server answered.
        app_lines = [] if self.a.api_only else [
            ln.split("IraUnpair", 1)[-1].strip(" :")[:80] for ln in
            self.adb("logcat", "-d", "-s", "IraUnpair:I", timeout=60, check=False).splitlines() if "IraUnpair" in ln][-6:]
        self.step("unpaired_on_server", pairing is not None and row is not None and notice is not None, t0,
                  device_status=(row or {}).get("status"), notice_alert=self.brief(notice) if notice else None,
                  tapped=tapped, unpair_confirmations=len(attempts), attempts=attempts, app_unpair_lines=app_lines, **snap)
        # The dead token, proved with a scratch device of this journey's own: paired by code, unpaired, refused.
        t0 = time.time()
        scratch = self.api("POST", f"/api/v1/care/people/{pid}/devices", {"platform": "wearos"}, self.h)
        s_code, s_body = self.api_status("POST", "/api/v1/care/devices/pair", {"pairing_code": scratch["pairing_code"], "app_version": "journey"})
        token = (s_body or {}).get("device_token") if isinstance(s_body, dict) else None
        alive, _ = self.api_status("GET", "/api/v1/care/devices/me", None, {"X-Device-Token": token or ""})
        unpaired, _ = self.api_status("POST", "/api/v1/care/devices/me/unpair", {}, {"X-Device-Token": token or ""})
        dead, _ = self.api_status("GET", "/api/v1/care/devices/me", None, {"X-Device-Token": token or ""})
        help_dead, _ = self.api_status("POST", "/api/v1/care/devices/me/help", {"via": "button"}, {"X-Device-Token": token or ""})
        self.step("old_token_refused", s_code == 200 and alive == 200 and unpaired == 200 and dead == 401 and help_dead == 401, t0,
                  pair=s_code, before_unpair=alive, unpair=unpaired, after_unpair=dead, help_after_unpair=help_dead)
        # Pair again with a new code: a new device row; the old one stays revoked.
        t0 = time.time()
        dev2 = self.api("POST", f"/api/v1/care/people/{pid}/devices", {"platform": "wearos"}, self.h)
        if not w.pair(dev2["pairing_code"], dev2, "repair_"):
            return
        home = w.home(self.a.ui_timeout)
        rows = {str(d["id"]): d for d in self.devices()}
        old, new = rows.get(str(self.device["id"]), {}), rows.get(str(dev2["id"]), {})
        snap = w.snapshot("repaired")
        self.step("repaired_isolated", home and new.get("status") == "paired" and old.get("status") == "revoked" and str(dev2["id"]) != str(self.device["id"]), t0,
                  old_device={"id": old.get("id"), "status": old.get("status")}, new_device={"id": new.get("id"), "status": new.get("status")}, **snap)
        self.device = dev2
        # C-21.b: unpairing is refused while something urgent is unfinished. A fall while the unpair screen is
        # open: the screen says why and offers only "Keep paired"; back home, the countdown is answered.
        t0 = time.time()
        btn = w.scroll_to_text(*UNPAIR_BUTTON) if hasattr(w, "scroll_to_text") else w.wait_text(UNPAIR_BUTTON[0], 30)
        tapped = w.tap("Unpair watch…", "Unpair this watch") if btn else None
        warning = w.wait_text(UNPAIR_WARNING, self.a.ui_timeout) if tapped else None
        before = self.alert_ids()
        sent = w.inject_fall(3.2, 20, int(time.time() * 1000)) if warning else False
        refused = w.wait_text(UNPAIR_REFUSED_FALL, 90) if sent else None
        offered = [t for t in w.visible() if t == "Unpair"]
        snap = w.snapshot("unpair_refused")
        if not self.step("unpair_refused_during_fall_check", warning is not None and refused is not None and not offered, t0,
                         fall_broadcast=sent, unpair_button_offered=bool(offered), **snap):
            return
        t0 = time.time()
        kept = w.tap("Keep paired")
        countdown = w.wait_text(FALL_LINE, 30) if kept else None
        ok = w.tap("I'm OK") if countdown else None
        alert = self.wait_until(lambda: next((a for a in self.person_alerts()
                                              if a.get("kind") == "suspected_fall" and str(a["id"]) not in before), None), 60)
        closed = self.wait_until(lambda: (lambda a: a if a.get("status") == "resolved" else None)(self.alert(alert["id"])), 90) if alert else None
        rows = {str(d["id"]): d for d in self.devices()}
        snap = w.snapshot("unpair_refused_answered")
        self.step("fall_check_answered_still_paired", ok is not None and closed is not None
                  and rows.get(str(dev2["id"]), {}).get("status") == "paired", t0,
                  alert=self.brief(closed or alert), device_status=rows.get(str(dev2["id"]), {}).get("status"), **snap)

    def journey_accessibility(self) -> None:
        """Every clickable node on the dumped screens is labelled and big enough to tap."""
        t0 = time.time()
        if self.a.api_only:
            self.step("accessibility", True, t0, skipped=True, reason="no UI dumps in --api-only; the emulator run checks them")
            return
        dpi = self.wrist.density()
        min_px = min_target_px(dpi)
        wanted = ("pairing", "test_server", "home", "reminder", "reminder_confirm", "reminder_skip", "checkin", "fall", "fall_alert",
                  "help_during_fall", "help_confirm", "responder", "after_help", "permission", "about", "unpair")
        screens = {label: app_nodes(parse_nodes(self.dumps[label]), self.a.package) for label in wanted if label in self.dumps}
        unlabelled = {label: unlabelled_clickables_xml(self.dumps[label], self.a.package) for label in screens}
        small = {label: small_targets(nodes, min_px) for label, nodes in screens.items()}
        clickables = {label: sum(1 for n in nodes if n.get("clickable") == "true") for label, nodes in screens.items()}
        self.step("accessibility_labels", bool(screens) and "home" in screens and not any(unlabelled.values()), t0,
                  screens=list(screens), clickable_nodes=clickables, unlabelled={k: v for k, v in unlabelled.items() if v})
        self.step("accessibility_touch_targets", bool(screens) and not any(small.values()), t0, density_dpi=dpi,
                  min_px=min_px, rule=f"{MIN_TARGET_DP} dp (AccessibilityTest), floor {MIN_TARGET_PX_FLOOR} px",
                  too_small={k: v for k, v in small.items() if v})

    def finish(self, _=None) -> int:
        if not self.a.api_only:
            try:
                (self.out / "logcat.txt").write_text(self.adb("logcat", "-d", "-v", "time", timeout=120, check=False)[-400_000:])
            except Exception as exc:   # the results still matter without the log
                print(f"logcat not saved: {exc}", file=sys.stderr)
        ok = bool(self.steps) and all(s["ok"] for s in self.steps)
        if not ok and not self.a.api_only:
            try:
                self.dump()
                self.diagnose(self.steps[-1]["step"] if self.steps else "start")
            except Exception as exc:   # a device that stopped answering still gets its results written
                print(f"diagnosis not taken: {exc}", file=sys.stderr)
        if isinstance(self.wrist, ApiWrist):
            (self.out / "api_calls.json").write_text(json.dumps(self.wrist.calls, indent=2) + "\n")
        (self.out / "results.json").write_text(json.dumps({"ok": ok, "steps": self.steps}, indent=2, default=str) + "\n")
        print(json.dumps({"ok": ok, "steps": len(self.steps)}))
        return 0 if ok else 1


class ApiOnlySmoke(Smoke):
    """The groups without a device: the server's side of every step, with the watch played over HTTP."""

    def _run(self) -> int:
        self.login()
        t0 = time.time()
        dev = self.api("POST", f"/api/v1/care/people/{self.person['id']}/devices", {"platform": "wearos"}, self.h)
        self.step("pairing_code_created", bool(dev.get("pairing_code")), t0, device_id=dev.get("id"), api_only=True)
        self.wrist = ApiWrist(self)
        if not self.wrist.pair(dev["pairing_code"], dev, ""):
            return self.finish()
        self.device = dev
        groups = select_groups(GROUPS, self.a.steps, self.a.until, OPT_IN_GROUPS)
        self.extended(groups)
        return self.finish()

    def run(self) -> int:
        try:
            return self._run()
        except RuntimeError as exc:
            self.step("api_error", False, time.time(), error=str(exc)[:400])
            return self.finish()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apk", default=None, help="the debug APK (required unless --api-only)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--adb", default="adb")
    ap.add_argument("--serial", default="emulator-5554")
    ap.add_argument("--package", default="care.ira.watch.debug")
    ap.add_argument("--skip-install", action="store_true", help="the APK is already installed (a re-run)")
    ap.add_argument("--tts-apk", default=None, help="test only: an open text-to-speech engine APK to install first (C-18.a)")
    ap.add_argument("--recogniser-apk", default=None, help="test only: an open speech recogniser APK for the recogniser group (C-17.a)")
    ap.add_argument("--recogniser-model", default=None, help="test only: a Vosk model .zip for that recogniser (C-17.a)")
    ap.add_argument("--ui-timeout", type=float, default=300.0)
    ap.add_argument("--api", default=None, help="the backend on host port 8000, e.g. http://127.0.0.1:8000")
    ap.add_argument("--credentials", default=None, help="seed-format JSON (scripts/demo/seed_demo.py --out)")
    ap.add_argument("--steps", default="all", help="extended groups to run, comma separated, or all: " + ", ".join(GROUPS))
    ap.add_argument("--until", default=None, help="stop after this group")
    ap.add_argument("--api-only", action="store_true", help="no device: play the watch's calls over HTTP (needs --api)")
    ap.add_argument("--reminder-timeout", type=float, default=240.0,
                    help="how long a reminder or a requested check-in may take to reach the wrist (the server's cycle runs every 60 s, the watch polls every 60 s)")
    ap.add_argument("--boot-timeout", type=float, default=600.0)
    ap.add_argument("--sos-idle-timeout", type=float, default=780.0,
                    help="how long to wait for the Unpair button (the server reports a closed SOS for ten minutes)")
    a = ap.parse_args(argv)
    if a.api and not a.credentials:
        ap.error("--api needs --credentials")
    if a.api_only and not a.api:
        ap.error("--api-only needs --api")
    if not a.api_only and not a.apk:
        ap.error("--apk is required unless --api-only")
    try:
        select_groups(GROUPS, a.steps, a.until, OPT_IN_GROUPS)
    except ValueError as exc:
        ap.error(str(exc))
    return (ApiOnlySmoke(a) if a.api_only else Smoke(a)).run()


if __name__ == "__main__":
    sys.exit(main())
