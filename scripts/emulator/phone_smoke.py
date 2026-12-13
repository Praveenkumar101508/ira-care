#!/usr/bin/env python3
"""Family phone app on an Android phone emulator: install, launch, sign-in screen, and, against the
demo server, the authenticated care journey.

Without --api: the release APK (debug-signed, x86_64, its JavaScript bundled) is installed and
launched and must draw the sign-in screen without crashing. Release builds refuse plain HTTP, so
that part never talks to a server.

With --api and --credentials (the demo seed's JSON): the APK must be the DEBUG build with its
JavaScript bundled (the workflow builds it with `debuggableVariants = []`), because only the debug
build allows cleartext HTTP to the emulator's host (10.0.2.2); the release policy is untouched.
The journey then signs in as the fictional family member, opens the person's record and plan,
sees a Help alert raised by the watch and acknowledges it, talks to IRA as the wearer, changes the
appearance and sees it kept across a restart, switches to the carer's account and sees none of
the family experience, loses and regains connectivity, and signs out with the server's session
ended and nothing left on the screen. Each step is recorded with screenshots, UI dumps and the
server's view; `--api-only` plays the server side alone (no device) to prove the calls.

Usage (a booted emulator and adb on PATH):
    python3 scripts/emulator/phone_smoke.py --apk mobile/android/app/build/outputs/apk/release/app-release.apk \
        --out build/phone-smoke
    python3 scripts/emulator/phone_smoke.py --apk mobile/android/app/build/outputs/apk/debug/app-debug.apk \
        --out build/phone-journey --api http://127.0.0.1:8000 --credentials .demo/demo.local.json
"""
from __future__ import annotations

import argparse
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adbkit import (  # noqa: E402
    ALL_WELL_WORDS, STALE_WORDS, WEARER_ONLY_IDS, adb_text, app_sessions, carer_home_problems, control_outcome, find_id, has_text,
    is_selected, nothing_revealed_problems, under_tab_bar, offline_problems, person_record_problems, plan_problems, recovered_problems,
    revocation_problems, screen_ids,
)
from watch_smoke import app_crashes, centre, find, parse_nodes, visible_text  # noqa: E402

#: The user agent of this script's own API calls; the app's sessions are the others (adbkit.app_sessions).
OWN_AGENT = "ira-care-phone-journey/1"

PACKAGE = "care.ira.family"

#: The button pass (press_everything): (test id, the id it must bring up, where to go next). Ids are the
#: app's testIDs (mobile/src/shell/*.tsx, mobile/src/screens/*.tsx). "home" goes back to the Home tab;
#: "stay" stays; any other value is the id to tap to come back (Back to settings, a tab).
FAMILY_PRESSES: list[tuple] = [
    ("tab-care", "tab-plan", "stay"),                      # the person's record, with its own tabs
    ("tab-visits", None, "stay"), ("tab-ira", None, "stay"), ("tab-history", None, "stay"),
    ("tab-reports", None, "stay"), ("tab-contacts", None, "stay"), ("tab-consent", None, "stay"),
    ("tab-status", "ask-now", "stay"), ("ask-now", None, "home"),
    ("tab-alerts", None, "home"),
    ("tab-settings", "settings-appearance", "stay"),         # the family home has no "Who sees what" card (run 48198865088)
    ("settings-appearance", "mode-light", "stay"), ("mode-light", "selected:mode-light", "stay"), ("mode-system", "selected:mode-system", "settings-back"),
    ("settings-accessibility", "contrast", "stay"), ("contrast", None, "stay"), ("contrast", None, "stay"),
    ("motion", None, "stay"), ("motion", None, "settings-back"),
    ("settings-notifications", "register-push", "stay"), ("register-push", None, "settings-back"),
    ("settings-contacts", "settings-back", "settings-back"),
    ("settings-privacy", "privacy-care", "stay"), ("privacy-care", "tab-plan", "home"),
    ("tab-settings", "settings-watch", "stay"), ("settings-watch", "watch-setup", "stay"), ("watch-setup", "pair-create", "home"),
    ("tab-settings", "settings-licences", "stay"), ("settings-licences", "licences", "stay"), ("licences-back", "settings-licences", "home"),
]
WEARER_PRESSES: list[tuple] = [
    ("home-talk", "talk-input", "stay"), ("talk-aloud", None, "stay"), ("talk-speak", None, "home"),
    ("home-sharing", "settings-appearance", "home"),         # Who sees what → the settings tab (the wearer's home only)
    ("tab-care", "tab-plan", "stay"), ("open-talk", "talk-input", "home"),
]
CARER_PRESSES: list[tuple] = [
    ("tab-care", None, "stay"), ("tab-alerts", None, "stay"), ("tab-home", "card-people", "stay"),
    ("tab-settings", "settings-account", "stay"), ("settings-account", "sign-out", "settings-back"),
]
#: Controls under a long list, with the flings it takes to reach them: the licences Back button is below 1,157
#: paragraphs of notices (mobile/assets/legal/THIRD_PARTY_NOTICES.json), far beyond four swipes (run 48198865088).
FAR_DOWN: dict[str, int] = {"licences-back": 120}
#: The test-only writer app (scripts/emulator/hc-writer) and the sample it puts in Health Connect, as the "My health"
#: tiles show it (mobile/src/health/health.ts valueWords). Change WriteActivity.kt with it.
HC_WRITER = "care.ira.testdata.healthconnect"
HC_KINDS = ("STEPS", "HEART_RATE", "RESTING_HEART_RATE", "SLEEP", "OXYGEN_SATURATION", "EXERCISE")
SAMPLE: dict[str, str] = {
    "steps": "4,321 steps", "active_minutes": "30 min", "sleep_minutes": "7 h 0 min",
    "heart_rate": "72 bpm", "resting_heart_rate": "58 bpm", "spo2": "97 %",
}
#: What the sign-in screen must show (mobile/src/screens/LoginScreen.tsx).
SIGN_IN_TEXT = "Sign in with the account your care circle gave you."


def sign_in_screen_problems(nodes: list[dict]) -> list[str]:
    """What is missing from the sign-in screen, by its texts and accessibility labels."""
    problems = []
    if find(nodes, text=SIGN_IN_TEXT) is None:
        problems.append("no sign-in explanation")
    for label in ("Username", "Password"):
        if not any(n.get("text") == label or n.get("content-desc") == label or n.get("hint") == label
                   for n in nodes):
            problems.append(f"no {label} field")
    if not any("Sign in" == n.get("text") or n.get("content-desc", "").startswith("Sign in") for n in nodes):
        problems.append("no Sign in button")
    return problems


#: How many times the smoke answers another app's dialog or brings the app back.
MAX_RECOVERIES = 3


def anr_answer(recovery: int) -> str:
    """Which button to press on another app's "isn't responding" dialog at the n-th recovery.
    The first time, Wait: the app may just be slow after boot. From the second time on, Close
    app: a launcher that is still hung after a wait and a relaunch (run 45903217691: three
    Waits, 240 s, the dialog back each time) is closed, Android restarts it, and our app is
    brought to the front. The hung app is never ours (foreign_anr), so nothing of IRA's is closed."""
    return "Wait" if recovery <= 1 else "Close app"


def foreign_anr(nodes: list[dict]) -> str | None:
    """The text of a "... isn't responding" dialog for an app other than ours, if one is shown."""
    for n in nodes:
        t = n.get("text", "")
        if "isn't responding" in t and "IRA CARE" not in t:
            return t
    return None


#: Seconds between the lines of the paced Talk reply (scripts/demo/api.py, /_demo/pace).
PACE_GAP_S = 6.0


def ira_ids(nodes: list[dict]) -> list[str]:
    """The Talk screen's IRA sentences on screen (testID talk-ira-<n>), in order."""
    ids = [x.get("resource-id", "").split("/")[-1] for x in nodes]
    return sorted((i for i in ids if i.startswith("talk-ira-")), key=lambda i: int(i.rsplit("-", 1)[1]))


#: Test only, never shipped: an open speech engine and recogniser for the emulator (C-13.a, C-13.b).
TTS_ENGINE = "com.reecedunn.espeak"
RECOGNISER = ("com.elishaazaria.sayboard", "com.elishaazaria.sayboard/.services.SayboardRecognitionService")
RECOGNISER_MODEL_DIR = "/sdcard/Android/data/com.elishaazaria.sayboard/files/Models/en-US"
#: What a recording would be saved as. The app keeps none (expo-speech-recognition, persist off).
AUDIO_SUFFIXES = (".wav", ".m4a", ".aac", ".amr", ".3gp", ".ogg", ".opus", ".pcm", ".mp3", ".webm", ".flac")



def health_tile_problems(nodes: list[dict]) -> list[str]:
    """What "My health" gets wrong against the Health Connect sample: a missing tile, a missing value, the
    blood oxygen wellness note missing, or a screen saying the store or the permission is not there."""
    problems = []
    for gone in ("health-no-store", "health-ask"):
        if find_id(nodes, gone) is not None:
            problems.append(f"{gone} shown")
    for kind, words in SAMPLE.items():
        tile = [x for x in nodes if x.get("resource-id", "").split("/")[-1] == f"health-tile-{kind}"]
        if not tile:
            problems.append(f"no {kind} tile")
            continue
        if not has_text(nodes, words):
            problems.append(f"{kind}: {words!r} not shown")
    if find_id(nodes, "spo2-note") is None:
        problems.append("no blood oxygen wellness note")
    return problems

def package_uid(dumpsys_package: str) -> str | None:
    """The app id (userId=10123) from `dumpsys package <name>`."""
    for line in dumpsys_package.splitlines():
        line = line.strip()
        for key in ("userId=", "appId="):   # Android 14 prints appId=
            if line.startswith(key):
                return line.split("=", 1)[1].split()[0]
    return None


def engine_played(dumpsys_audio: str, uid: str | None) -> list[str]:
    """Lines of `dumpsys audio` that show a player owned by the speech engine's uid (its synthesis was played)."""
    if not uid:
        return []
    return [l.strip()[:200] for l in dumpsys_audio.splitlines()
            if (f"u/pid:{uid}/" in l or f"uid:{uid} " in l or f"uid/pid:{uid}/" in l)][:12]


def engine_audio_lines(log_lines: list[str], pid: str) -> list[str]:
    """Lines from the speech engine's own process that open or start an audio track: it played sound."""
    if not pid:
        return []
    tags = ("AudioTrack", "AudioSink", "AudioFlinger")
    return [l.strip()[:200] for l in log_lines if (f"({pid.rjust(5)})" in l or f"( {pid})" in l) and any(k in l for k in tags)]


def recogniser_live(dumpsys: str) -> bool:
    """`dumpsys activity services <recogniser package>` shows its recognition service up (bound)."""
    return "ServiceRecord" in dumpsys and "(nothing)" not in dumpsys and "RecognitionService" in dumpsys


def bound_from(dumpsys_services: str, client: str) -> bool:
    """`dumpsys activity services <package>` shows a live binding from `client`."""
    return "ServiceRecord" in dumpsys_services and client in dumpsys_services


def audio_files(listing: str) -> list[str]:
    """Recording-like files in a `find` listing."""
    return sorted(l.strip() for l in listing.splitlines() if l.strip().lower().endswith(AUDIO_SUFFIXES))


def streaming_problems(seen: list[dict], lines: list[dict]) -> list[str]:
    """C-12.a: the first sentence was on screen before the server sent the reply's last line, with
    fewer sentences than the reply has; and in the end every sentence was shown. `seen` holds each
    screen reading's time and IRA sentences; `lines` the server's send time per line (the last line
    is the reply's end, {"done": true}, not a sentence)."""
    if len(lines) < 3:
        return [f"the server sent {len(lines)} line(s); the check needs at least two sentences and the end"]
    sentences, last_at = len(lines) - 1, lines[-1]["at"]
    early = [x for x in seen if x["ira"] and x["at"] < last_at and len(x["ira"]) < sentences]
    problems = []
    if not early:
        problems.append("no screen showed part of the reply before the server had sent all of it")
    if not seen or len(seen[-1]["ira"]) < sentences:
        problems.append(f"the screen ended with {len(seen[-1]['ira']) if seen else 0} of {sentences} sentences")
    return problems


def monkey_launched(out: str) -> bool:
    """Whether `adb shell monkey … 1` started the app: it reports one injected event, and no abort."""
    return "Events injected: 1" in out and "aborted" not in out


class PhoneSmoke:
    def __init__(self, a):
        self.a = a
        self.out = Path(a.out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.steps: list[dict] = []
        self.last_xml = ""
        #: How many times another app's dialog has been answered, over the whole run.
        self.recoveries = 0

    def adb(self, *args, timeout=300, check=False, binary=False):
        r = subprocess.run([self.a.adb, "-s", self.a.serial, *args], capture_output=True, timeout=timeout)
        if check and r.returncode != 0:
            raise RuntimeError(f"adb {' '.join(args)} failed: {r.stderr.decode(errors='replace')[:400]}")
        return r.stdout if binary else r.stdout.decode(errors="replace")

    def step(self, name: str, ok: bool, t0: float, **info) -> bool:
        rec = {"step": name, "ok": bool(ok), "seconds": round(time.time() - t0, 1), **info}
        self.steps.append(rec)
        print(json.dumps(rec), flush=True)
        return ok

    #: How often an empty screen reading is tried again. uiautomator sometimes answers with nothing
    #: under load ("could not get idle state"); runs 46040834373 and 46045629293 failed sign-in on
    #: one such reading right after the sign-in screen had been read.
    DUMP_TRIES = 3

    def dump(self) -> list[dict]:
        nodes: list[dict] = []
        for attempt in range(self.DUMP_TRIES):
            # The old file is removed first, so a failed dump can never hand back a stale screen.
            self.adb("shell", "rm", "-f", "/data/local/tmp/ui.xml", timeout=60)
            self.adb("shell", "uiautomator", "dump", "/data/local/tmp/ui.xml", timeout=180)
            self.last_xml = self.adb("exec-out", "cat", "/data/local/tmp/ui.xml", timeout=60)
            nodes = parse_nodes(self.last_xml)
            if nodes:
                return nodes
            time.sleep(2)
        return nodes

    #: How often the first launch is tried. Run 49125148095: a moment after `adb install`, monkey
    #: aborted ("Events injected: 0") although the app then opened; the launcher activity was not yet
    #: known to the package manager.
    LAUNCH_TRIES = 4

    def launch(self) -> tuple[bool, str]:
        out = ""
        for attempt in range(self.LAUNCH_TRIES):
            if attempt:
                time.sleep(5)
            # Wait for the launcher activity to resolve before asking monkey to start it.
            for _ in range(10):
                resolved = self.adb("shell", "cmd", "package", "resolve-activity", "--brief",
                                    "-c", "android.intent.category.LAUNCHER", PACKAGE, timeout=60)
                if f"{PACKAGE}/" in resolved:
                    break
                time.sleep(2)
            out = self.adb("shell", "monkey", "-p", PACKAGE, "-c", "android.intent.category.LAUNCHER", "1", timeout=120)
            if monkey_launched(out):
                return True, out
        return False, out

    def app_in_front(self) -> bool:
        focus = self.adb("shell", "dumpsys", "window", "displays", timeout=60)
        return any(PACKAGE in ln for ln in focus.splitlines() if "mCurrentFocus" in ln)

    def shot(self, label: str) -> str:
        name = f"{len(self.steps) + 1:02d}_{label}.png"
        (self.out / name).write_bytes(self.adb("exec-out", "screencap", "-p", binary=True, timeout=120))
        return name

    def run(self) -> int:
        a = self.a
        props = {k: self.adb("shell", "getprop", k).strip() for k in
                 ("ro.build.fingerprint", "ro.build.version.sdk", "ro.product.cpu.abi")}
        print(json.dumps({"device": props}), flush=True)
        self.adb("shell", "input", "keyevent", "KEYCODE_WAKEUP")
        self.adb("shell", "wm", "dismiss-keyguard")

        t0 = time.time()
        r = subprocess.run([a.adb, "-s", a.serial, "install", "-r", a.apk], capture_output=True, text=True, timeout=1800)
        if not self.step("install", r.returncode == 0 and "Success" in r.stdout, t0, output=r.stdout.strip()[-200:]):
            return self.finish()

        self.adb("logcat", "-c")
        t0 = time.time()
        launched, out = self.launch()
        self.step("launch", launched, t0, monkey=out.strip()[-160:])

        t0 = time.time()
        problems = ["not checked"]
        deadline = time.time() + a.ui_timeout
        while time.time() < deadline:
            nodes = self.dump()
            problems = sign_in_screen_problems(nodes)
            if not problems:
                break
            # A freshly booted emulator's own apps can hang ("Pixel Launcher isn't responding",
            # run 45766023517) and their dialog covers the screen: answered, and the app brought back.
            self.recover(nodes, or_when_not_in_front=True)
            time.sleep(3)
        (self.out / "ui_sign_in.xml").write_text(self.last_xml)
        shot = self.shot("sign_in")
        self.step("sign_in_screen_shown", not problems, t0, screenshot=shot, missing=problems,
                  visible_text=visible_text(parse_nodes(self.last_xml))[:20])

        if a.api and a.credentials and not problems:
            self.journey()

        t0 = time.time()
        crashes = app_crashes(self.adb("logcat", "-d", "-b", "crash", timeout=60), PACKAGE)
        self.step("no_app_crash", not crashes, t0, crashes=crashes[:5])
        return self.finish()

    # ── the server side ──────────────────────────────────────────────────────

    def api(self, method: str, path: str, body=None, headers: dict | None = None, *, form: bool = False,
            _renewed: bool = False):
        data = None
        hdrs = {"User-Agent": OWN_AGENT, **(headers or {})}
        if body is not None:
            data = urllib.parse.urlencode(body).encode() if form else json.dumps(body).encode()
            hdrs["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
        req = urllib.request.Request(self.a.api.rstrip("/") + path, data=data, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - the local demo server
                raw = r.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            known = self._signed_in.get(id(headers)) if headers is not None else None
            login = known[0] if known is not None and known[1] is headers else None
            if e.code == 401 and login is not None and not _renewed and not getattr(self, "_renewing", False):
                # The journey's own sign-in outlived its access token: run 48473492626 took 1099 s to sign in
                # on the iOS simulator, longer than the token's 15 minutes. Signed in again once, in place,
                # so every later call with these headers carries the new token; then the call is made again.
                self._renewing = True
                try:
                    headers.update(self.sign_in_api(login))
                finally:
                    self._renewing = False
                self.renewed_sign_ins = getattr(self, "renewed_sign_ins", 0) + 1
                return self.api(method, path, body, headers, form=form, _renewed=True)
            raise RuntimeError(f"{method} {path} -> {e.code}: {e.read().decode(errors='replace')[:300]}") from e

    @property
    def _signed_in(self) -> dict:
        """The headers sign_in_api handed out, by identity, with the login that made them (the headers are kept
        too, so an id reused after one is gone cannot match)."""
        if "_signed_in_by_id" not in self.__dict__:
            self.__dict__["_signed_in_by_id"] = {}
        return self.__dict__["_signed_in_by_id"]

    def sign_in_api(self, login: dict) -> dict:
        tok = self.api("POST", "/auth/cloud/login", {"email": login["email"], "password": login["password"]}, form=True)
        h = {"Authorization": f"Bearer {tok['access_token']}", "X-Workspace-ID": self.creds["workspace_id"]}
        self._signed_in[id(h)] = (login, h)
        return h

    def load_credentials(self) -> None:
        self.creds = json.loads(Path(self.a.credentials).read_text())
        by_key = {l["key"]: l for l in self.creds["logins"]}
        self.family, self.wearer, self.coordinator = by_key["family"], by_key["wearer"], by_key["coordinator"]
        self.person = dict(self.creds["people"][0])
        self.h_coord = self.sign_in_api(self.coordinator)
        self.h_family = self.sign_in_api(self.family)
        # The app shows the person's preferred name (PersonScreen, HomeTab); the seed file carries
        # only the display name, so the record is read for it (run 45910155640: "Praveen" was shown and
        # "Praveen Kamineti" looked for).
        try:
            record = self.api("GET", f"/api/v1/care/people/{self.person['id']}", None, self.h_coord)
            self.person.setdefault("preferred_name", record.get("preferred_name") or "")
        except RuntimeError:
            pass
        self.shown_name = self.person.get("preferred_name") or self.person["display_name"].split()[0]

    def person_path(self, tail: str) -> str:
        return f"/api/v1/care/people/{self.person['id']}/{tail}"

    def watch_help(self) -> dict:
        """The watch presses Help: the wearer's device token, an idempotency key of its own."""
        return self.api("POST", "/api/v1/care/devices/me/help", {"via": "button", "note": "phone journey"},
                        {"X-Device-Token": self.person["device_token"], "X-Idempotency-Key": str(uuid.uuid4())})

    def open_help_alerts(self) -> list[dict]:
        alerts = self.api("GET", f"/api/v1/care/alerts?open_only=true&person_id={self.person['id']}&limit=50",
                          None, self.h_coord).get("alerts", [])
        return [x for x in alerts if x.get("kind") == "help_requested"]

    def resolve(self, alert_id: str) -> None:
        self.api("POST", f"/api/v1/care/alerts/{alert_id}/resolve",
                 {"resolution": "phone journey: closed by the coordinator", "outcome": "all_well"}, self.h_coord)

    def family_sessions(self) -> list[dict]:
        return app_sessions(self.api("GET", "/auth/cloud/sessions", None, self.h_family).get("sessions", []), OWN_AGENT)

    # ── driving the app ──────────────────────────────────────────────────────

    def tap_id(self, rid: str, nodes: list[dict] | None = None) -> bool:
        node = find_id(nodes or self.dump(), rid)
        if node is None:
            return False
        self.adb("shell", "input", "tap", *map(str, centre(node)))
        return True

    def type_into(self, rid: str, text: str) -> bool:
        if not self.tap_id(rid):
            return False
        time.sleep(1)
        self.adb("shell", "input", "text", adb_text(text))
        self.adb("shell", "input", "keyevent", "KEYCODE_BACK")   # the keyboard, not the screen
        return True

    def recover(self, nodes: list[dict], or_when_not_in_front: bool = False) -> bool:
        """Answer another app's "isn't responding" dialog and bring our app to the front, at most
        MAX_RECOVERIES times over the run, each noted. Wait the first time, Close app after that
        (anr_answer). With `or_when_not_in_front`, the app is also brought back when nothing covers
        it but it is not in front (the sign-in screen, after a cold boot). The hung app is never ours
        (foreign_anr), so nothing of IRA's is closed. True when something was done."""
        other = foreign_anr(nodes)
        if self.recoveries >= MAX_RECOVERIES or not (other or (or_when_not_in_front and not self.app_in_front())):
            return False
        self.recoveries += 1
        answer = anr_answer(self.recoveries)
        button = find(nodes, text=answer)
        if other and button is not None:
            self.adb("shell", "input", "tap", *map(str, centre(button)))
            time.sleep(2)
        self.adb("shell", "monkey", "-p", PACKAGE, "-c", "android.intent.category.LAUNCHER", "1", timeout=120)
        print(json.dumps({"note": f"recovered the screen ({self.recoveries})", "dialog": other,
                          "answered": answer if other else None}), flush=True)
        return True

    def wait_for(self, check, seconds: float) -> list[dict]:
        """Dump until `check(nodes)` is true or the time is up; the last dump either way. Another
        app's "isn't responding" dialog in the way (run 49041261124: the stock Messages app, right
        after sign-in on Android 15) is answered on the spot, so a hung emulator app cannot fail a
        step of ours."""
        deadline = time.time() + seconds
        nodes = self.dump()
        while not check(nodes) and time.time() < deadline:
            if not self.recover(nodes):
                time.sleep(3)
            nodes = self.dump()
        return nodes

    def relaunch(self) -> None:
        self.adb("shell", "am", "force-stop", PACKAGE)
        time.sleep(2)
        self.adb("shell", "monkey", "-p", PACKAGE, "-c", "android.intent.category.LAUNCHER", "1", timeout=120)

    def sign_in_app(self, login: dict, label: str) -> bool:
        t0 = time.time()
        ok = self.type_into("username", login["email"]) and self.type_into("password", login["password"]) \
            and self.tap_id("sign-in")
        if ok:
            nodes = self.wait_for(lambda n: find_id(n, "tab-home") is not None or find_id(n, "tab-settings") is not None
                                  or any(x.get("resource-id", "").endswith("workspace-" + self.creds["workspace_id"]) for x in n),
                                  self.a.ui_timeout)
            if find_id(nodes, "tab-home") is None and self.tap_id("workspace-" + self.creds["workspace_id"], nodes):
                nodes = self.wait_for(lambda n: find_id(n, "tab-home") is not None, self.a.ui_timeout)
            ok = find_id(nodes, "tab-home") is not None
        return self.step(f"{label}_signed_in", ok, t0, screenshot=self.shot(f"{label}_home"),
                         visible_text=visible_text(parse_nodes(self.last_xml))[:12])

    def scroll_to_id(self, rid: str, swipes: int = 4) -> bool:
        """Scroll a list until a test id is on screen (uiautomator dumps only what is drawn). Past four swipes
        the swipes become flings, and the search stops early once the screen stops moving (the end of the list)."""
        last = None
        for i in range(swipes + 1):
            nodes = self.dump()
            node = find_id(nodes, rid)
            if node is not None:
                if under_tab_bar(nodes, node):
                    # On screen but under the tab bar, where the tap would hit a tab: lift it clear first.
                    self.adb("shell", "input", "swipe", "540", "1400", "540", "800", "300")
                    time.sleep(1.5)
                    node = find_id(self.dump(), rid)
                return node is not None
            shown = visible_text(nodes)
            if i >= 4 and shown == last:
                return False
            last = shown
            self.adb("shell", "input", "swipe", "540", "1900", "540", "700", "300" if i < 4 else "60")
            time.sleep(1.5 if i < 4 else 0.8)
        return find_id(self.dump(), rid) is not None

    def sign_out_app(self) -> list[dict]:
        """Settings, the Account section, Sign out (run 45910155640: the button lives inside the
        Account section and below the fold, so it was never found)."""
        # An overlay (Talk, the pairing guide) hides the tab bar: go back until it shows
        # (run 45974160883: the carer's sign-in started on the wearer's Talk screen).
        # The app's own Back button first: the system Back key on the Talk screen leaves the app
        # (run 45977153362). If the app is no longer in front, it is brought back (the session
        # is kept, so the tab bar returns).
        for _ in range(4):
            nodes = self.dump()
            if find_id(nodes, "tab-settings") is not None:
                break
            back = find(nodes, text="Back") or find(nodes, desc_prefix="Back")
            if back is not None:
                self.adb("shell", "input", "tap", *map(str, centre(back)))
            elif not self.app_in_front():
                self.adb("shell", "monkey", "-p", PACKAGE, "-c", "android.intent.category.LAUNCHER", "1", timeout=120)
            else:
                self.adb("shell", "input", "keyevent", "KEYCODE_BACK")
            time.sleep(2)
        self.tap_id("tab-settings")
        time.sleep(2)
        if self.scroll_to_id("settings-account"):
            self.tap_id("settings-account")
            time.sleep(2)
        if self.scroll_to_id("sign-out"):
            self.tap_id("sign-out")
        return self.wait_for(lambda n: find_id(n, "sign-in") is not None, self.a.ui_timeout)

    def journey(self) -> None:
        a = self.a
        self.load_credentials()
        name = self.shown_name

        # 1. The family member signs in and the person is on the home screen.
        if not self.sign_in_app(self.family, "family"):
            return
        t0 = time.time()
        nodes = self.wait_for(lambda n: find_id(n, "card-person") is not None, a.ui_timeout)
        # Talk to IRA is the wearer's alone (C-7.b): the family member's home never offers it.
        talk_offered = any(find_id(nodes, rid) is not None for rid in WEARER_ONLY_IDS)
        self.step("patient_selected", find_id(nodes, "card-person") is not None and not talk_offered and
                  (has_text(nodes, name) or has_text(nodes, self.person["display_name"])), t0,
                  talk_offered_to_family=talk_offered, screenshot=self.shot("family_person_card"))

        # 2. The person record shows the right name and the latest readings the API reports.
        t0 = time.time()
        status = self.api("GET", self.person_path("status"), None, self.h_coord)
        self.tap_id("home-care")
        # The record's readings arrive with the person's status, after the screen itself (run 46745485747: the
        # screen was read 6 s in, before they were drawn). Wait until the record shows them, or the timeout.
        nodes = self.wait_for(lambda n: find_id(n, "tab-plan") is not None and not person_record_problems(n, name, status),
                              a.ui_timeout)
        problems = person_record_problems(nodes, name, status)
        self.step("person_record_shown", not problems, t0, missing=problems, screenshot=self.shot("person_record"),
                  readings=status.get("latest_readings"))

        # 3. Medication and the care plan.
        t0 = time.time()
        meds = self.api("GET", self.person_path("medications"), None, self.h_coord)
        meds = meds.get("medications", meds) if isinstance(meds, dict) else meds
        try:
            plan = self.api("GET", self.person_path("plan"), None, self.h_coord) or None
        except RuntimeError:
            plan = None
        self.tap_id("tab-plan")
        nodes = self.wait_for(lambda n: find_id(n, "medication-card") is not None, a.ui_timeout)
        problems = plan_problems(nodes, meds, plan)
        self.step("plan_shown", not problems, t0, missing=problems, screenshot=self.shot("plan"))

        # 4. The watch presses Help; the family member sees it and says they are on their way.
        t0 = time.time()
        for stale in self.open_help_alerts():
            self.resolve(stale["id"])
        self.watch_help()
        self.tap_id("tab-home")
        nodes = self.wait_for(lambda n: find_id(n, "urgent-banner") is not None, max(a.ui_timeout, 90))
        alerts = self.open_help_alerts()
        self.step("help_alert_shown", find_id(nodes, "urgent-banner") is not None and len(alerts) == 1, t0,
                  screenshot=self.shot("help_banner"), open_help_alerts=len(alerts))
        t0 = time.time()
        acknowledged = None
        if alerts and self.tap_id("home-on-my-way", nodes):
            deadline = time.time() + a.ui_timeout
            while time.time() < deadline:
                acknowledged = self.api("GET", f"/api/v1/care/alerts/{alerts[0]['id']}", None, self.h_coord)
                if acknowledged.get("status") == "acknowledged":
                    break
                time.sleep(3)
        self.step("acknowledged_in_app", bool(acknowledged) and acknowledged.get("status") == "acknowledged", t0,
                  screenshot=self.shot("acknowledged"), alert={k: acknowledged.get(k) for k in
                                                              ("id", "status", "acknowledged_by", "acknowledged_at")} if acknowledged else None)
        for al in self.open_help_alerts():
            self.resolve(al["id"])

        # 5. Appearance: dark mode is kept across a restart.
        t0 = time.time()
        self.tap_id("tab-settings")
        time.sleep(2)
        if self.scroll_to_id("settings-appearance"):
            self.tap_id("settings-appearance")
        nodes = self.wait_for(lambda n: find_id(n, "mode-dark") is not None, a.ui_timeout)
        self.tap_id("mode-dark", nodes)
        time.sleep(2)
        chosen = is_selected(find_id(self.dump(), "mode-dark"))
        self.relaunch()
        nodes = self.wait_for(lambda n: find_id(n, "tab-settings") is not None, a.ui_timeout)
        self.tap_id("tab-settings", nodes)
        time.sleep(2)
        self.tap_id("settings-appearance")
        nodes = self.wait_for(lambda n: find_id(n, "mode-dark") is not None, a.ui_timeout)
        kept = is_selected(find_id(nodes, "mode-dark"))
        self.step("appearance_kept_across_restart", chosen and kept, t0, chosen=chosen, kept=kept,
                  screenshot=self.shot("appearance_after_restart"))
        self.tap_id("mode-system", nodes)
        time.sleep(1)
        self.tap_id("settings-back")

        # 6. Connectivity lost: the home screen says so and never says all is well; then it recovers.
        t0 = time.time()
        self.adb("shell", "svc", "wifi", "disable")
        self.adb("shell", "svc", "data", "disable")
        self.tap_id("tab-home")
        nodes = self.wait_for(lambda n: has_text(n, STALE_WORDS), max(a.ui_timeout, 90))
        problems = offline_problems(nodes)
        self.step("offline_state_shown", not problems, t0, missing=problems, screenshot=self.shot("offline"))
        t0 = time.time()
        self.adb("shell", "svc", "wifi", "enable")
        self.adb("shell", "svc", "data", "enable")
        nodes = self.wait_for(lambda n: has_text(n, ALL_WELL_WORDS), max(a.ui_timeout, 90))
        problems = recovered_problems(nodes)
        self.step("connectivity_recovered", not problems, t0, missing=problems, screenshot=self.shot("recovered"))

        # 7. Sign out: the server's session for this phone is ended, nothing is left on screen.
        t0 = time.time()
        before = self.family_sessions()
        nodes = self.sign_out_app()
        after = self.family_sessions()
        problems = revocation_problems(before, after)
        self.adb("shell", "input", "keyevent", "KEYCODE_BACK")
        time.sleep(2)
        back = self.dump()
        problems += nothing_revealed_problems(back, (self.family["name"], name))
        self.relaunch()
        nodes = self.wait_for(lambda n: find_id(n, "sign-in") is not None, a.ui_timeout)
        if find_id(nodes, "sign-in") is None:
            problems.append("sign-in screen not shown after a restart")
        self.step("secure_sign_out", not problems, t0, missing=problems, sessions_before=len(before),
                  sessions_after_live=sum(1 for x in after if not x.get("revoked_at")), screenshot=self.shot("signed_out"))

        # 8. The wearer talks to IRA on the phone (C-7.b: only the wearer may).
        voice = self.install_voice() if (a.tts_apk or a.recogniser_apk) else None
        if self.sign_in_app(self.wearer, "wearer"):
            t0 = time.time()
            self.wait_for(lambda n: find_id(n, "home-talk") is not None, a.ui_timeout)
            # Scrolled to before it is tapped: with a reminder waiting the button sits below the fold
            # (run 48980119654, API 34: the tap on its last few pixels opened nothing).
            self.scroll_to_id("home-talk")
            self.tap_id("home-talk")
            nodes = self.wait_for(lambda n: find_id(n, "talk-input") is not None, a.ui_timeout)
            self.type_into("talk-input", "Hello IRA, I had my breakfast")
            # C-12.a: the demo server sends this reply one line every PACE_GAP_S seconds, as a slow
            # model would; the app's native client (expo/fetch) must show each sentence as it comes.
            paced = self.pace_next_talk()
            if voice:
                self.adb("logcat", "-c")   # the speech engine's lines for this reply only (check_voice)
            self.tap_id("talk-send")
            seen: list[dict] = []
            deadline = time.time() + max(a.ui_timeout, 90)
            while time.time() < deadline:
                at = time.time()
                ids = ira_ids(self.dump())
                seen.append({"at": at, "ira": ids})
                if ids and paced is not None and len(seen) > 1 and seen[-2]["ira"] == ids and self.pace_done():
                    break
                if ids and paced is None:
                    break
                time.sleep(1)
            nodes = parse_nodes(self.last_xml)
            replies = [x.get("text", "") for x in nodes if x.get("resource-id", "").split("/")[-1].startswith("talk-ira-")]
            self.step("wearer_talked_to_ira", bool(replies), t0, reply=replies[:1], screenshot=self.shot("talk"))
            if paced is not None:
                t0 = time.time()
                lines = self.api("GET", "/_demo/pace").get("lines") or []
                problems = streaming_problems(seen, lines)
                self.step("talk_shown_as_it_streams", not problems, t0, problems=problems, gap_s=PACE_GAP_S,
                          lines_sent=len(lines), sent_at=[round(x["at"], 1) for x in lines],
                          screens=[{"at": round(x["at"], 1), "sentences": len(x["ira"])} for x in seen][:40])
            if voice:
                self.check_voice(voice)
            if a.hc_writer_apk:
                self.my_health()
            self.sign_out_app()

        # 9. The carer signs in: the carer's home, none of the family experience.
        if self.sign_in_app(self.coordinator, "carer"):
            t0 = time.time()
            nodes = self.wait_for(lambda n: find_id(n, "card-people") is not None, a.ui_timeout)
            problems = carer_home_problems(nodes)
            self.step("carer_home_isolated", not problems, t0, missing=problems, screenshot=self.shot("carer_home"))
            self.press_everything("carer", CARER_PRESSES)
            self.sign_out_app()

        # 10. Every button on every screen, as each account (Task B, December 2026): each press must change
        # the screen, bring up what it promises and never show a crash. The steps above already press
        # sign-in, home-care, tab-plan, home-on-my-way, mode-dark, settings-back, home-talk, talk-send and
        # sign-out; these are the rest.
        if self.sign_in_app(self.family, "family_buttons"):
            self.press_everything("family", FAMILY_PRESSES + self.person_tab_presses())
            self.sign_out_app()
        if self.sign_in_app(self.wearer, "wearer_buttons"):
            self.press_everything("wearer", WEARER_PRESSES)
            self.sign_out_app()

    def my_health(self) -> None:
        """8b. Patient mode reads Health Connect (D-142): the writer app puts the sample in the emulator's Health
        Connect (Android 14 and later), the family app is given read access as the person would give it, and
        the wearer's "My health" shows each reading. Test data only; the family app itself never writes."""
        a, t0 = self.a, time.time()
        sdk = int((self.adb("shell", "getprop", "ro.build.version.sdk").strip() or "0"))
        if sdk < 34:
            print(json.dumps({"note": f"health_connect_read not checked: API {sdk} has no built-in Health Connect"}), flush=True)
            return
        r = subprocess.run([a.adb, "-s", a.serial, "install", "-r", a.hc_writer_apk], capture_output=True, text=True, timeout=600)
        for kind in HC_KINDS:
            self.adb("shell", "pm", "grant", HC_WRITER, f"android.permission.health.WRITE_{kind}")
            self.adb("shell", "pm", "grant", PACKAGE, f"android.permission.health.READ_{kind}")
        self.adb("logcat", "-c")
        self.adb("shell", "am", "start", "-W", "-n", f"{HC_WRITER}/.WriteActivity", timeout=120)
        wrote = ""
        for _ in range(30):
            wrote = " ".join(ln for ln in self.adb("logcat", "-d", "-s", "IRA_HC_WRITER:*").splitlines() if "IRA_HC_WRITER" in ln)
            if "wrote" in wrote or "failed" in wrote:
                break
            time.sleep(1)
        self.adb("shell", "monkey", "-p", PACKAGE, "-c", "android.intent.category.LAUNCHER", "1", timeout=120)
        self.go_home()
        opened = self.scroll_to_id("home-health") and self.tap_id("home-health")
        # The readings arrive after the screen; the tiles run below the fold, so the whole screen is gathered.
        nodes = self.wait_for(lambda n: has_text(n, SAMPLE["steps"]) or find_id(n, "health-no-store") is not None
                              or find_id(n, "health-ask") is not None, a.ui_timeout) if opened else self.dump()
        seen = list(nodes)
        for _ in range(3 if opened else 0):
            self.adb("shell", "input", "swipe", "540", "1700", "540", "900", "400")
            time.sleep(1.5)
            seen += self.dump()
        nodes = seen
        problems = ([] if r.returncode == 0 else ["writer not installed"]) + \
            ([] if "wrote 6" in wrote else [f"writer: {wrote[-200:] or 'no log line'}"]) + \
            ([] if opened else ["My health not opened"]) + health_tile_problems(nodes)
        self.step("health_connect_read", not problems, t0, missing=problems, api_level=sdk, writer=wrote[-200:],
                  shown=visible_text(nodes)[:40], screenshot=self.shot("my_health"))
        # Back is the last row of the screen: scrolled to before it is tapped, and the home screen confirmed.
        # Run 48535480377: one tap at wherever Back had been missed it, the app stayed on My health, and the
        # three sign-ins after this step failed on that screen.
        if not (self.scroll_to_id("health-back", swipes=8) and self.tap_id("health-back")):
            print(json.dumps({"note": "health-back not found after My health; going home another way"}), flush=True)
        self.go_home()

    def go_home(self) -> bool:
        """Back to a screen with the tab bar: the app's own Back button first, then the system key."""
        for _ in range(5):
            nodes = self.dump()
            if find_id(nodes, "tab-home") is not None:
                return True
            back = (find(nodes, text="Back") or find(nodes, desc_prefix="Back") or find_id(nodes, "settings-back")
                    or find_id(nodes, "licences-back") or find_id(nodes, "health-back"))
            if back is not None:
                self.adb("shell", "input", "tap", *map(str, centre(back)))
            elif not self.app_in_front():
                self.adb("shell", "monkey", "-p", PACKAGE, "-c", "android.intent.category.LAUNCHER", "1", timeout=120)
            else:
                self.adb("shell", "input", "keyevent", "KEYCODE_BACK")
            time.sleep(2)
        return find_id(self.dump(), "tab-home") is not None

    def person_tab_presses(self) -> list[tuple]:
        """The second person's chip on the family home: pressing it must show that person."""
        others = [p for p in self.creds["people"] if p["id"] != self.person["id"]]
        return [(f"switch-{p['id']}", None, "home") for p in others[:1]]

    def press_everything(self, who: str, presses: list[tuple]) -> None:
        """One press per control: (test id, the id it must bring up or None, where to go next: "home",
        "stay" or a test id to tap to come back). Recorded as one step with a row per control, failing
        if any press changed nothing, missed what it promised, or showed a crash; a control not on
        screen (and not found by scrolling) is a failure too, since the screen list says it is there."""
        t0 = time.time()
        rows = []
        for rid, expect, then in presses:
            before = self.dump()
            found = find_id(before, rid) is not None
            if (not found or under_tab_bar(before, find_id(before, rid))) and self.scroll_to_id(rid, swipes=FAR_DOWN.get(rid, 4)):
                before = self.dump()
                found = True
            taps = 0
            if found:
                # What it promised, up to 20 s; or, promising nothing in particular, any change, up to 8 s more
                # (run 48212842741: a selection that the dump showed late was called a dead button). A press
                # that changed nothing by then is tapped once more (run 48227769496: the emulator dropped the
                # tap on Light); the number of taps is recorded, so a second tap is never hidden.
                for taps in (1, 2):
                    self.tap_id(rid, before)
                    time.sleep(2.5)
                    after = self.wait_for(lambda n: control_outcome(before, n, expect)["ok"], 20 if expect else 8)
                    out = control_outcome(before, after, expect)
                    if out["changed"]:
                        break
            else:
                after = before
                out = {"changed": False, "expected_seen": False, "crash": None, "ok": False, "ids_after": screen_ids(before)[:12]}
            row = {"control": rid, "found": found, "taps": taps, **out, "words": visible_text(after)[:5]}
            if not out["ok"]:
                self.shot(f"{who}_press_{rid}")
                # The app names a listening failure in the log (src/voice/voice.ts), never the words heard:
                # kept with the row so a failed Speak says which error it was (PR #275, Android 15).
                log = self.adb("logcat", "-d", "-t", "400", timeout=60)
                row["app_log"] = [ln[-200:] for ln in log.splitlines() if "IRA listening" in ln][-5:]
            rows.append(row)
            if then == "home":
                self.go_home()
                self.tap_id("tab-home")
                time.sleep(1.5)
            elif then != "stay":
                self.scroll_to_id(then)   # finds it, scrolls to it, lifts it clear of the tab bar
                self.tap_id(then)
                time.sleep(1.5)
        failed = [r["control"] for r in rows if not r["ok"]]
        self.step(f"every_button_{who}", not failed, t0, pressed=len(rows), failed=failed, controls=rows,
                  screenshot=self.shot(f"{who}_buttons_done"))

    def install_voice(self) -> dict:
        """Puts the open speech engine and recogniser on the emulator (test only) and makes them the defaults."""
        a, t0, out = self.a, time.time(), {}
        # Root on the emulator first (test only): eSpeak's voice data is in its private folder, and the recogniser's
        # model has to be placed as root (run 46575976653: the shell user could not see either).
        self.adb("root", timeout=60)
        self.adb("wait-for-device", timeout=120)
        time.sleep(3)
        if a.tts_apk:
            r = subprocess.run([a.adb, "-s", a.serial, "install", "-r", a.tts_apk], capture_output=True, text=True, timeout=900)
            self.adb("shell", "settings", "put", "secure", "tts_default_synth", TTS_ENGINE)
            # eSpeak NG unpacks its voice data from its own screen, which Android 14 will not let it open from the
            # background (run 46566984615: "Missing base resource ... espeak-ng-data", "Background activity launch
            # blocked"). Open that screen once in the foreground and wait for the data.
            self.adb("shell", "am", "start", "-W", "-n", f"{TTS_ENGINE}/.DownloadVoiceData", timeout=120)
            data_ok = False
            for _ in range(30):
                listing = self.adb("shell", "ls", f"/data/user_de/0/{TTS_ENGINE}/app_voices/espeak-ng-data/")
                if "version" in listing.split():
                    data_ok = True
                    break
                time.sleep(2)
            self.adb("shell", "monkey", "-p", PACKAGE, "-c", "android.intent.category.LAUNCHER", "1", timeout=120)
            out["tts"] = {"installed": r.returncode == 0, "default": self.adb("shell", "settings", "get", "secure", "tts_default_synth").strip(),
                          "voice_data": data_ok}
        if a.recogniser_apk:
            pkg, component = RECOGNISER
            r = subprocess.run([a.adb, "-s", a.serial, "install", "-r", a.recogniser_apk], capture_output=True, text=True, timeout=900)
            self.adb("shell", "pm", "grant", pkg, "android.permission.RECORD_AUDIO")
            # The app asks for the microphone itself; granted here so no system dialog covers the journey.
            self.adb("shell", "pm", "grant", PACKAGE, "android.permission.RECORD_AUDIO")
            model = self.place_model()
            # Made the default only after the model is in place and the recogniser restarted (run 46575976653: set
            # earlier, it read back as the image's own Google service).
            self.adb("shell", "settings", "put", "secure", "voice_recognition_service", component)
            out["recogniser"] = {"installed": r.returncode == 0,
                                 "default": self.adb("shell", "settings", "get", "secure", "voice_recognition_service").strip(), **model}
        ok = all(v.get("installed") for v in out.values()) and out.get("recogniser", {}).get("model_ok", True) \
            and out.get("tts", {}).get("default") == TTS_ENGINE \
            and out.get("recogniser", {}).get("default", RECOGNISER[1]) == RECOGNISER[1] \
            and out.get("tts", {}).get("voice_data", True)
        self.step("voice_installed_for_test", ok, t0, **out)
        return out if ok else {}

    def place_model(self) -> dict:
        """Unpacks the Vosk model and puts it where the recogniser reads models. A plain push into another app's
        external folder can be refused under Android 11+ storage rules; then, on the emulator only, adbd runs as
        root, the files go into the storage's backing path and are handed to the recogniser's own user id."""
        if not self.a.recogniser_model:
            return {"model_ok": False, "why": "no --recogniser-model"}
        import tempfile
        import zipfile
        tmp = Path(tempfile.mkdtemp(prefix="vosk-"))
        with zipfile.ZipFile(self.a.recogniser_model) as z:
            z.extractall(tmp)
        tops = [p for p in tmp.iterdir() if p.is_dir()]
        if len(tops) != 1:
            return {"model_ok": False, "why": f"expected one model folder, found {[p.name for p in tops]}"}
        name = tops[0].name
        self.adb("shell", "monkey", "-p", RECOGNISER[0], "-c", "android.intent.category.LAUNCHER", "1", timeout=120)
        time.sleep(5)
        tries = []
        mk = self.adb("shell", "mkdir", "-p", RECOGNISER_MODEL_DIR)
        push = self.adb("push", str(tops[0]), RECOGNISER_MODEL_DIR + "/", timeout=600)
        listing = self.adb("shell", "ls", f"{RECOGNISER_MODEL_DIR}/{name}").split()
        owner = self.adb("shell", "stat", "-c", "%U", f"{RECOGNISER_MODEL_DIR}/{name}").strip()
        tries.append({"how": "push", "mkdir": mk.strip()[-160:], "push": push.strip()[-160:], "listing": listing[:8],
                      "owner": owner})
        # Only a copy the app owns counts. Run 46710306911: the plain push listed the model but was owned by root,
        # Sayboard running as itself listed nothing in its folder, and listening failed with
        # "NO_RECOGNIZERS_INSTALLED". The watch, with the copy through /sdcard below (owner u0_a117), registered
        # the model and listened (job 142841885613).
        if not owner.startswith("u0_a") or not ("am" in listing or "conf" in listing):
            backing = RECOGNISER_MODEL_DIR.replace("/sdcard/", "/data/media/0/")
            root = self.adb("root", timeout=60).strip()
            self.adb("wait-for-device", timeout=120)
            time.sleep(3)
            uid = self.adb("shell", "stat", "-c", "%u", f"/data/data/{RECOGNISER[0]}").strip()
            mk = self.adb("shell", "mkdir", "-p", backing)
            push = self.adb("push", str(tops[0]), backing + "/", timeout=600)
            own = self.adb("shell", "chown", "-R", f"{uid}:1078", backing.rsplit("/files/", 1)[0])
            self.adb("shell", "chmod", "-R", "u+rwX,g+rwX", backing)
            # Files pushed as root keep the wrong security label; the app cannot see them without this
            # (run 46570311448: "NO_RECOGNIZERS_INSTALLED" with the model on disk).
            self.adb("shell", "restorecon", "-R", backing.rsplit("/files/", 1)[0])
            listing = self.adb("shell", "ls", f"{backing}/{name}").split()
            tries.append({"how": "root, backing path", "adbd": root[-80:], "uid": uid, "mkdir": mk.strip()[-160:],
                          "push": push.strip()[-160:], "chown": own.strip()[-160:], "listing": listing[:8]})
            # Run 46570311448: the recogniser still saw no model. Copy once more, as root but through the /sdcard path,
            # so the storage layer itself gives the files to the app, then restart the recogniser so it looks afresh.
            self.adb("shell", "rm", "-rf", f"/data/local/tmp/{name}")
            self.adb("push", str(tops[0]), "/data/local/tmp/", timeout=600)
            cp = self.adb("shell", "cp", "-R", f"/data/local/tmp/{name}", RECOGNISER_MODEL_DIR + "/", timeout=600)
            self.adb("shell", "am", "force-stop", RECOGNISER[0])
            tries.append({"how": "root, through /sdcard", "cp": cp.strip()[-160:],
                          "labels": self.adb("shell", "ls", "-laZ", RECOGNISER_MODEL_DIR).strip().splitlines()[-4:],
                          "app_dir_label": self.adb("shell", "ls", "-ldZ", RECOGNISER_MODEL_DIR.rsplit("/files/", 1)[0] + "/files").strip()})
            listing = self.adb("shell", "ls", f"{RECOGNISER_MODEL_DIR}/{name}").split() or listing
        # Sayboard lists the models it may use in a preference its settings screen fills in when it opens
        # (ModelsSettingsUi.reloadModels -> modelsOrder); it does not scan when asked to listen. Run 46577762856: the
        # model was on disk but never registered ("NO_RECOGNIZERS_INSTALLED"). Open that screen now, then restart.
        # A fixed wait raced the app's preference write on a loaded emulator (watch run 46596797358). Wait until
        # Sayboard's own preferences name the model (adbd is root here), reopening the screen up to three times.
        # Also in the app's private files folder (no storage layer in between), owned by the app and labelled for it
        # (watch runs 46654249810 and 46672241443: registration failed now and then with the model in shared storage).
        uid_now = self.adb("shell", "stat", "-c", "%u", f"/data/data/{RECOGNISER[0]}").strip()
        private = f"/data/data/{RECOGNISER[0]}/files/models"
        self.adb("shell", "rm", "-rf", f"/data/local/tmp/{name}")
        self.adb("push", str(tops[0]), "/data/local/tmp/", timeout=600)
        self.adb("shell", "mkdir", "-p", private)
        self.adb("shell", "cp", "-R", f"/data/local/tmp/{name}", private + "/", timeout=600)
        self.adb("shell", "chown", "-R", f"{uid_now}:{uid_now}", f"/data/data/{RECOGNISER[0]}/files")
        self.adb("shell", "restorecon", "-R", f"/data/data/{RECOGNISER[0]}/files")
        tries.append({"how": "also in the app's private files folder", "listing": self.adb("shell", "ls", f"{private}/{name}").split()[:8],
                      "as_the_app": self.adb("shell", "su", uid_now, "ls", RECOGNISER_MODEL_DIR).strip()[:300]})
        # Run 46692192896: the settings screen stayed on Sayboard's setup page ("Microphone Permission Granted",
        # "Enable Keyboard") and never reached the Models page that registers models. Enabling its keyboard (input
        # method) lets the setup finish; it is only enabled, never made the default keyboard.
        ime = self.adb("shell", "ime", "enable", f"{RECOGNISER[0]}/.ime.IME").strip()
        tries.append({"how": "Sayboard's keyboard enabled for its setup", "ime": ime[-160:]})
        registered, reg, settings_screens = False, "", []
        # Watch run 46654249810: a try that finds the screen still running only brings it to the front and reloads
        # nothing, so each try is a cold start.
        for _ in range(4):
            self.adb("shell", "am", "force-stop", RECOGNISER[0])
            self.adb("logcat", "-c")
            time.sleep(1)
            reg = self.adb("shell", "am", "start", "-W", "-n", f"{RECOGNISER[0]}/.SettingsActivity", timeout=120)
            # Sayboard registers models when its Models page loads, and its settings screen does not always open on
            # that page (runs 46680414729, 46684287591, 46688311673: "NO_RECOGNIZERS_INSTALLED"). Open it.
            time.sleep(3)
            screen = self.dump()
            models_tab = next((n for n in screen if (n.get("text") or n.get("content-desc") or "").strip().lower() == "models"), None)
            after = []
            if models_tab is not None:
                # Run 46699054292: tapping the label's centre left the menu unchanged. Tap the clickable row that
                # holds the label (Compose puts the click on the row, not on its text).
                cx, cy = centre(models_tab)
                rows = [n for n in screen if n.get("clickable") == "true" and n.get("bounds")
                        and (lambda b: b[0] <= cx <= b[2] and b[1] <= cy <= b[3])(list(map(int, re.findall(r"\d+", n["bounds"]))))]
                target = min(rows, key=lambda n: (lambda b: (b[2] - b[0]) * (b[3] - b[1]))(list(map(int, re.findall(r"\d+", n["bounds"]))))) if rows else models_tab
                self.adb("shell", "input", "tap", *map(str, centre(target)))
                time.sleep(3)
                after = [n.get("text") or n.get("content-desc") for n in self.dump() if (n.get("text") or n.get("content-desc"))][:20]
            # Run 46714456594: the model was the app's own on disk, yet its Models page showed none. Sayboard logs
            # "Reloading Models" when that page scans; keep what it logged.
            sb_log = [l.strip()[:200] for l in self.adb("logcat", "-d", "-v", "brief").splitlines()
                      if re.search(r"sayboard|Reloading Models|Model|Vosk|fuse|avc", l, re.I)][-15:]
            settings_screens.append({"models_tab": models_tab is not None, "log": sb_log,
                                     "texts": [n.get("text") or n.get("content-desc") for n in screen
                                               if (n.get("text") or n.get("content-desc"))][:12],
                                     "models_page": after})
            # Run 46718923128: the Models page found the model ("InstalledModelReference(...)" in its log), yet the
            # recognition service had no model, here and after a warm-up press (run 46723151290). Sayboard keeps the
            # list in its JetPref preferences, written after the change; a force-stop straight after the screen can
            # lose that write. Leave the screen as a person does (Home), so it stops normally, then look for the
            # entry in both the app's storage and its device-protected storage.
            self.adb("shell", "input", "keyevent", "KEYCODE_HOME")
            time.sleep(5)
            for _ in range(15):
                if self.adb("shell", f"grep -rl {name} /data/data/{RECOGNISER[0]}/ /data/user_de/0/{RECOGNISER[0]}/ 2>/dev/null "
                            f"| grep -v /files/models/").strip():   # JetPref: jetpref_datastore/; not the model copy itself
                    registered = True
                    break
                time.sleep(2)
            if registered:
                break
        written = None
        if not registered:
            written = self.write_model_list(name)
            registered = bool(written and written.get("ok"))
        # What Sayboard saved, for the record: file names and the preference file's text (model paths only).
        pref_files = self.adb("shell", f"find /data/data/{RECOGNISER[0]} /data/user_de/0/{RECOGNISER[0]} -type f "
                                       f"-not -path '*/files/models/*' 2>/dev/null").strip().splitlines()[:30]
        pref_text = self.adb("shell", f"cat $(find /data/data/{RECOGNISER[0]} /data/user_de/0/{RECOGNISER[0]} -path '*jetpref*' "
                                      f"-type f 2>/dev/null) 2>/dev/null").strip()[:800]
        # The recogniser is left running (not force-stopped): its preferences stay loaded for the listening step, so a
        # cold start cannot read them before they are loaded.
        self.adb("shell", "monkey", "-p", PACKAGE, "-c", "android.intent.category.LAUNCHER", "1", timeout=120)
        final_owner = self.adb("shell", "stat", "-c", "%U", f"{RECOGNISER_MODEL_DIR}/{name}").strip()
        # Placed means on disk and the app's own. The preference entry is recorded, not required; listening
        # decides: an unusable model fails phone_listens_once_and_keeps_no_recording with "NO_RECOGNIZERS_INSTALLED".
        app_sees = self.adb("shell", f"su {uid_now} ls -la {RECOGNISER_MODEL_DIR}/{name} 2>&1").strip().splitlines()
        on_disk = self.adb("shell", f"ls -lnZ {RECOGNISER_MODEL_DIR.replace('/sdcard/', '/data/media/0/')} 2>&1").strip().splitlines()
        return {"model_ok": ("am" in listing or "conf" in listing) and final_owner.startswith("u0_a"),
                "app_sees": app_sees[:8], "on_disk": on_disk[:6],
                "owner": final_owner, "model": name, "tries": tries, "settings_screens": settings_screens,
                "registered_by_settings_screen": "Status: ok" in reg, "in_preferences": registered,
                "written_directly": written,
                "pref_files": pref_files, "pref_text": pref_text}

    def write_model_list(self, name: str) -> dict:
        """Emulator only, as root: puts the model in Sayboard's own list of usable models when its settings
        screen did not. Run 46734552611 read Sayboard's preference file after the screen had listed the model:
        `sl_models_order` was still "[]", so its recognition service had no model ("NO_RECOGNIZERS_INSTALLED").
        The entry is exactly what Sayboard writes itself (AppPrefs.modelsOrder, a JSON list of
        InstalledModelReference: path, name, type), pointing at the real model in Sayboard's own folder; what is
        under test is that the app listens through the system's recogniser, not Sayboard's model scan."""
        pkg = RECOGNISER[0]
        pref = self.adb("shell", f"find /data/data/{pkg}/jetpref_datastore -name '*.jetpref' -type f 2>/dev/null").strip().splitlines()
        if not pref:
            return {"ok": False, "why": "no JetPref file"}
        path = pref[0]
        text = self.adb("shell", "cat", path)
        model_path = RECOGNISER_MODEL_DIR.replace("/sdcard/", "/storage/emulated/0/") + "/" + name
        entry = json.dumps([{"path": model_path, "name": "English (United States)", "type": "VoskLocal"}], separators=(",", ":"))
        line = "s;sl_models_order;" + json.dumps(entry)
        lines = text.splitlines()
        at = next((i for i, l in enumerate(lines) if l.startswith("s;sl_models_order;")), None)
        if at is None:
            lines.insert(0, line)
        else:
            lines[at] = line   # in place, as Sayboard writes it
        new_text = "\n".join(lines) + "\n"
        self.adb("shell", "am", "force-stop", pkg)
        local = self.out / "sayboard_prefs.jetpref"
        local.write_text(new_text)
        owner = self.adb("shell", "stat", "-c", "%u:%g", path).strip()
        self.adb("push", str(local), "/data/local/tmp/sayboard_prefs.jetpref")
        self.adb("shell", "cp", "/data/local/tmp/sayboard_prefs.jetpref", path)
        self.adb("shell", "chown", owner, path)
        self.adb("shell", "restorecon", path)
        self.adb("shell", "rm", "-f", "/data/local/tmp/sayboard_prefs.jetpref")
        back = self.adb("shell", "grep", "sl_models_order", path).strip()
        # Started again so its preferences are loaded before the listening step asks for the recogniser.
        self.adb("shell", "am", "start", "-W", "-n", f"{pkg}/.SettingsActivity", timeout=120)
        time.sleep(3)
        self.adb("shell", "input", "keyevent", "KEYCODE_HOME")
        time.sleep(2)
        return {"ok": name in back, "file": path, "line": back[:300]}

    def check_voice(self, voice: dict) -> None:
        """C-13.a: the reply just shown was read aloud by the phone's speech engine (its own player in the
        audio system). C-13.b: Speak listens for one utterance (the microphone carries none here), the
        session ends and the recogniser is released, and the app keeps no recording."""
        a = self.a
        if "tts" in voice:
            t0 = time.time()
            uid = package_uid(self.adb("shell", "dumpsys", "package", TTS_ENGINE))
            played: list[str] = []
            deadline = time.time() + 45
            while time.time() < deadline and not played:
                played = engine_played(self.adb("shell", "dumpsys", "audio", timeout=120), uid)
                if not played:
                    time.sleep(3)
            pid = self.adb("shell", "pidof", TTS_ENGINE).strip()
            log = self.adb("logcat", "-d", "-v", "brief").splitlines()
            tts_lines = [l.strip()[:220] for l in log if "TextToSpeech" in l or "espeak" in l.lower()
                         or (pid and f"({pid.rjust(5)})" in l) or (pid and f"( {pid})" in l)][-40:]
            engine_audio = engine_audio_lines(log, pid)
            (self.out / "tts_log.txt").write_text("\n".join(tts_lines))
            self.step("phone_reads_the_reply_aloud", bool(played) or bool(engine_audio), t0, engine=TTS_ENGINE, engine_uid=uid,
                      engine_pid=pid, players=played, engine_audio=engine_audio[:6], tts_log=tts_lines[-12:],
                      bound=bound_from(self.adb("shell", "dumpsys", "activity", "services", TTS_ENGINE), PACKAGE))
        if "recogniser" in voice:
            t0 = time.time()
            find_cmd = ("run-as", PACKAGE, "find", "files", "cache", "-type", "f")
            before = self.adb("shell", *find_cmd)
            # One press that is not measured, so the recogniser loads its model before the measured one, as the
            # watch journey does. Run 46718923128: Sayboard's settings screen listed the model, yet the first press
            # ended at once with "NO_RECOGNIZERS_INSTALLED" while the model was still loading. The listing above is
            # taken first, so a recording kept by this press still fails the step.
            warm_lines = []
            if self.tap_id("talk-speak", self.dump()):
                warm = self.wait_for(lambda n: has_text(n, "catch that") or has_text(n, "not available")
                                     or has_text(n, "allowed") or has_text(n, "went wrong"), 90)
                warm_lines = [x.get("text", "") for x in warm if x.get("resource-id", "").split("/")[-1].startswith("talk-ira-")][-1:]
                time.sleep(5)
            print(json.dumps({"recogniser_warm_up": warm_lines}), flush=True)
            nodes = self.dump()

            def ira_lines(ns):
                return [(x.get("resource-id", ""), x.get("text", "")) for x in ns
                        if x.get("resource-id", "").split("/")[-1].startswith("talk-ira-")]
            # Only a line that was not on screen before this press counts (the warm-up left one there).
            old_lines = set(ira_lines(nodes))

            def new_reply(ns):
                return [t for rid, t in ira_lines(ns) if (rid, t) not in old_lines
                        and any(k in t for k in ("catch that", "not available", "allowed"))]
            self.adb("logcat", "-c")
            pressed = self.tap_id("talk-speak", nodes)
            listening = self.wait_for(lambda n: has_text(n, "Listening"), 30)
            heard_line = self.wait_for(lambda n: bool(new_reply(n)), 90)
            words = new_reply(heard_line)[-1:]
            after = self.adb("shell", *find_cmd)
            new_audio = sorted(set(audio_files(after)) - set(audio_files(before)))
            # Since Android 12 the system server binds to the recognition service for the app, so the binding never
            # names the app (watch run 46580081128). Released means the recognition service is no longer up.
            released = False
            for _ in range(10):
                if not recogniser_live(self.adb("shell", "dumpsys", "activity", "services", RECOGNISER[0])):
                    released = True
                    break
                time.sleep(1)
            # What the recogniser and the platform said, so a failed session can be read (run 46566984615).
            said = [l.strip()[:220] for l in self.adb("logcat", "-d", "-v", "brief").splitlines()
                    if any(k in l for k in ("sayboard", "Sayboard", "SpeechRecognizer", "RecognitionService", "ExpoSpeech",
                                            "vosk", "Vosk", "AudioRecord", "avc: denied"))][-40:]
            (self.out / "recogniser_log.txt").write_text("\n".join(said))
            self.step("phone_listens_once_and_keeps_no_recording",
                      pressed and has_text(listening, "Listening") and bool(words) and released and not new_audio, t0,
                      pressed=pressed, listening_shown=has_text(listening, "Listening"), reply_shown=words,
                      recogniser_released=released, new_audio_files=new_audio, files_before=len(before.splitlines()),
                      files_after=len(after.splitlines()), recogniser_log=said[-12:], screenshot=self.shot("talk_speak"))
        self.adb("shell", "settings", "delete", "secure", "voice_recognition_service")

    def pace_next_talk(self) -> dict | None:
        """Asks the demo server to space the next Talk reply's lines; None when it has no switch
        (a server started without IRA_DEMO_FAULTS=1)."""
        try:
            return self.api("POST", "/_demo/pace", {"suffix": "/talk", "gap_s": PACE_GAP_S, "count": 1})
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"note": "no pace switch on the server", "error": str(exc)[:200]}), flush=True)
            return None

    def pace_done(self) -> bool:
        lines = self.api("GET", "/_demo/pace").get("lines") or []
        return bool(lines) and (self.api("GET", "/_demo/pace").get("pace") or {}).get("remaining") == 0 and \
            time.time() - lines[-1]["at"] > PACE_GAP_S + 1

    def api_only(self) -> int:
        """No device: the server side of every step, to prove the calls and the seed."""
        self.a.credentials and self.load_credentials()
        t0 = time.time()
        status = self.api("GET", self.person_path("status"), None, self.h_coord)
        self.step("api_status", bool(status.get("latest_readings")), t0, readings=len(status.get("latest_readings") or []))
        t0 = time.time()
        meds = self.api("GET", self.person_path("medications"), None, self.h_coord)
        meds = meds.get("medications", meds) if isinstance(meds, dict) else meds
        plan = self.api("GET", self.person_path("plan"), None, self.h_coord)
        self.step("api_plan", bool(meds) and bool(plan), t0, medications=len(meds), plan_goals=bool(plan and plan.get("goals")))
        t0 = time.time()
        for stale in self.open_help_alerts():
            self.resolve(stale["id"])
        self.watch_help()
        alerts = self.open_help_alerts()
        acked = self.api("POST", f"/api/v1/care/alerts/{alerts[0]['id']}/acknowledge", {"note": "", "kind": "on_my_way"},
                         self.h_family) if alerts else {}
        self.step("api_help_and_acknowledge", len(alerts) == 1 and acked.get("status") == "acknowledged", t0,
                  alert_status=acked.get("status"))
        for al in self.open_help_alerts():
            self.resolve(al["id"])
        t0 = time.time()
        sessions = self.family_sessions()
        self.step("api_sessions_listed", isinstance(sessions, list), t0, app_sessions=len(sessions))
        return self.finish()

    def finish(self) -> int:
        if not self.a.api_only:
            (self.out / "logcat.txt").write_text(self.adb("logcat", "-d", "-v", "time", timeout=120)[-400_000:])
        ok = bool(self.steps) and all(s["ok"] for s in self.steps)
        (self.out / "results.json").write_text(json.dumps({"ok": ok, "steps": self.steps}, indent=2) + "\n")
        print(json.dumps({"ok": ok, "steps": len(self.steps)}))
        return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apk", help="the APK to install (required unless --api-only)")
    ap.add_argument("--out", default="build/phone-smoke")
    ap.add_argument("--adb", default="adb")
    ap.add_argument("--serial", default="emulator-5554")
    ap.add_argument("--ui-timeout", type=float, default=240.0)
    ap.add_argument("--api", help="the demo server as this machine reaches it, e.g. http://127.0.0.1:8000; "
                                  "the app reaches it as 10.0.2.2 (the debug build only)")
    ap.add_argument("--credentials", help="seed-format JSON (scripts/demo/seed_demo.py --out)")
    ap.add_argument("--api-only", action="store_true", help="no device: play the server side of the journey")
    ap.add_argument("--tts-apk", default=None, help="test only: an open speech engine APK (C-13.a)")
    ap.add_argument("--recogniser-apk", default=None, help="test only: an open speech recogniser APK (C-13.b)")
    ap.add_argument("--hc-writer-apk", default=None, help="test only: scripts/emulator/hc-writer's APK, which writes "
                    "sample readings into Health Connect for the My health step (API 34 and later)")
    ap.add_argument("--recogniser-model", default=None, help="test only: a Vosk model .zip for that recogniser (C-13.b)")
    a = ap.parse_args(argv)
    if a.api_only:
        if not (a.api and a.credentials):
            ap.error("--api-only needs --api and --credentials")
        return PhoneSmoke(a).api_only()
    if not a.apk:
        ap.error("--apk is required")
    return PhoneSmoke(a).run()


if __name__ == "__main__":
    sys.exit(main())
