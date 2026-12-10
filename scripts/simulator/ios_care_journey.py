#!/usr/bin/env python3
"""The family app's authenticated care journey in the iOS simulator (register D2.h).

    python3 scripts/simulator/ios_care_journey.py --udid <simulator> --api http://127.0.0.1:8000 \\
        --credentials .demo/demo.local.json --out build/ios-care-journey \\
        --api-cmd "python3 scripts/demo/api.py"

The same journey as the Android one (scripts/emulator/phone_smoke.py `journey`), on iOS:
the family member signs in; the person and their record; medication and the plan; the watch
presses Help and the family member acknowledges it in the app; dark mode kept across a restart;
the care server unreachable and back; sign-out with the server's session ended; the wearer talks
to IRA; the carer's home, isolated from the family experience. The server side is the Android
script's own (`phone_smoke.PhoneSmoke`'s API helpers), and every screen check is the same pure
function (`adbkit`), so both platforms are held to one standard.

How iOS is driven: Maestro (an open-source UI driver) runs one small flow per action against
the simulator, and `maestro hierarchy` gives the screen's accessibility tree, which
`nodes_from_hierarchy` turns into the node form the shared checks read (React Native's testID is
iOS's accessibility identifier, Maestro's `resource-id`). The one difference from Android: a
simulator's network cannot be switched off, so "connection lost" is the care server stopped
(`--api-cmd` starts it again); the result records that.

Every function that parses or builds is pure and tested
(supracloud-jarvis/ira/tests/readiness/test_ios_care_journey.py); only `Journey` runs tools.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "emulator"))
from adbkit import (  # noqa: E402
    ALL_WELL_WORDS, STALE_WORDS, carer_home_problems, find_id, has_text, is_selected, nothing_revealed_problems,
    offline_problems, person_record_problems, plan_problems, recovered_problems, revocation_problems,
)

BUNDLE_ID = "care.ira.family"
#: Log words that say why the secure store kept nothing (-34018: a required entitlement is missing).
#: iOS's "Save Password?" sheet, answered "Not Now" inside a flow when it comes up within ten seconds.
PASSWORD_SHEET = {"dismiss_sheet": "Save Password?", "button": "Not Now", "seconds": 10}

STORAGE_WORDS = ("ira-storage", "SecureStore", "-34018", "errSecMissingEntitlement", "keychain", "Keychain")


# ── pure parts ───────────────────────────────────────────────────────────────

ACCESS_LINE = re.compile(r'"(GET|POST|PUT|PATCH|DELETE) ([^ ?"]+)[^"]*" (\d{3})')


def auth_requests(api_log: str, last: int = 6) -> list[str]:
    """The care server's last sign-in requests, as "METHOD path status" (uvicorn's access lines in api.log).
    Path and status only: no query string, no body, so no token or password can reach the result.
    A failed sign-in then shows whether the tap reached the server at all, and what it answered."""
    out = [f"{m.group(1)} {m.group(2)} {m.group(3)}" for m in ACCESS_LINE.finditer(api_log) if "/auth" in m.group(2)]
    return out[-last:]


def password_missing(node: dict | None) -> bool:
    """The password field after typing still shows nothing but its placeholder (or is not found).
    A filled secure field shows bullets, never the placeholder "Password"."""
    if node is None:
        return True
    return (node.get("text") or "").strip() in ("", "Password")


def nodes_from_hierarchy(tree: dict) -> list[dict]:
    """Maestro's `hierarchy` JSON as a flat list of nodes in the uiautomator form the shared checks
    read: `text` (the visible text, else the accessibility label), `content-desc` (the label),
    `resource-id` (the accessibility identifier, React Native's testID), `selected`."""
    out: list[dict] = []

    def walk(n: dict) -> None:
        a = n.get("attributes") or {}
        label = a.get("accessibilityText") or ""
        text = a.get("text") or a.get("title") or a.get("value") or label
        node = {"text": text, "content-desc": label, "resource-id": a.get("resource-id") or a.get("identifier") or "",
                "selected": str(a.get("selected", "false")).lower(), "bounds": a.get("bounds", ""),
                "enabled": str(a.get("enabled", "true")).lower()}
        if any(node[k] for k in ("text", "content-desc", "resource-id")):
            out.append(node)
        for c in n.get("children") or []:
            walk(c)

    walk(tree)
    return out


def end_of(node: dict | None) -> str | None:
    """A point just inside the right-hand end of a field, "x,y", from its bounds "[x1,y1][x2,y2]"; None when
    the field or its bounds are not known (the flow then types as before)."""
    m = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", ((node or {}).get("bounds") or "").replace(" ", ""))
    if not m:
        return None
    x1, y1, x2, y2 = (int(v) for v in m.groups())
    if x2 - x1 < 30 or y2 <= y1:
        return None
    return f"{x2 - 12},{(y1 + y2) // 2}"


def typing(rid: str, text: str, slow: bool, nodes: list[dict]) -> dict:
    """A "type" step for a field, with the point at its right-hand end when the screen gave its place."""
    step: dict = {"type": [rid, text], "slow": slow}
    end = end_of(find_id(nodes, rid))
    if end:
        step["end"] = end
    return step


def _q(s: str) -> str:
    return json.dumps(s)   # YAML accepts JSON strings, which quotes every character safely


def flow(steps: list[dict], bundle_id: str = BUNDLE_ID) -> str:
    """A Maestro flow from steps: {"tap": id} (with "up": True to scroll up to it), {"type": [id, text]}, {"launch": True},
    {"stop": True}, {"back": True}, {"scroll_to": id}, {"tap_text": text}."""
    lines = [f"appId: {bundle_id}", "---"]

    def into_view(rid: str, direction: str = "DOWN") -> list[str]:
        # Maestro taps only what is on screen: on a small iPhone the sign-in fields sit below the
        # fold once "Advanced" is open (run 46032445452), so every element is scrolled to first.
        # Half visible is enough (the keyboard can cover the lower part of a field), and the element
        # is centred so the tap that follows lands on it (run 46040834373).
        # Optional: when the scroll cannot confirm the element (iOS secure fields report their
        # visibility oddly: run 46045629293 stopped at the password field), the tap that follows
        # still tries it, and a truly absent element fails there.
        return ["- scrollUntilVisible:", "    element:", f"      id: {_q(rid)}", f"    direction: {direction}", "    timeout: 10000",
                "    visibilityPercentage: 50", "    centerElement: true", "    optional: true"]

    for s in steps:
        if "tap" in s:
            lines += into_view(s["tap"], "UP" if s.get("up") else "DOWN") + ["- tapOn:", f"    id: {_q(s['tap'])}"]
        elif "dismiss_text" in s:
            # A system sheet that may or may not appear (iOS "Save Password?"): tapped when it is
            # there, skipped when it is not.
            lines += ["- tapOn:", f"    text: {_q(s['dismiss_text'])}", "    optional: true"]
        elif "tap_text" in s:
            lines += ["- tapOn:", f"    text: {_q(s['tap_text'])}"]
        elif "type" in s:
            rid, text = s["type"]
            # Not Maestro's hideKeyboard: on iOS it taps elsewhere on the screen, and on the sign-in
            # screen it hit "I have an invitation link" (run 46053932767 showed the Join screen). The
            # keyboard is dismissed by tapping the screen's heading, which has no action.
            # Cleared first: Maestro types after what a field holds, and the server field holds the
            # app's default address (run 46057616511 signed in to "http://10.0.2.2:8000http://...").
            # The keyboard is closed with Return: a single-line React Native field ends editing on it,
            # and the sign-in fields submit nothing on Return. Tapping the heading did not close it, so
            # the next tap landed on the keyboard (run 46060791832: the server address went into the
            # password field).
            # The field has focus (and the keyboard is up) before anything is typed: on a slow runner the
            # text went nowhere and the field kept its placeholder (run 46231370925).
            lines += into_view(rid) + ["- tapOn:", f"    id: {_q(rid)}", "- waitForAnimationToEnd:", "    timeout: 5000"]
            # eraseText deletes backwards from the cursor, and the tap leaves the cursor where it landed: in
            # the middle of what the field holds, the rest survived (run 48506196253: the carer's username
            # became "praveen@example.com.com.com", then "Wrong username or password"). With the field's
            # place known, a second tap at its right-hand end puts the cursor after everything first.
            if s.get("end"):
                lines += ["- tapOn:", f"    point: {_q(s['end'])}", "- waitForAnimationToEnd:", "    timeout: 2000"]
            lines += ["- eraseText: 80"]
            chunks = list(text) if s.get("slow") else [text]
            lines += [f"- inputText: {_q(chunk)}" for chunk in chunks]
            lines += ["- pressKey: Enter"]
        elif "launch" in s:
            lines += ["- launchApp:", "    stopApp: false"]
        elif "stop" in s:
            lines += ["- stopApp"]
        elif "scroll_to" in s:
            lines += ["- scrollUntilVisible:", "    element:", f"      id: {_q(s['scroll_to'])}", "    direction: DOWN",
                      "    timeout: 15000"]
        elif "dismiss_sheet" in s:
            # A system sheet that comes up a few seconds after the screen it covers (run 149323261049:
            # iOS's "Save Password?" came after the home screen, so the flow's optional tap before the
            # wait found nothing, and answering it afterwards cost three commands, about 200 s, on the
            # family's and the wearer's sign-ins). Waited for briefly, then tapped only when it is there.
            lines += ["- extendedWaitUntil:", "    visible:", f"      text: {_q(s['dismiss_sheet'])}",
                      f"    timeout: {int(float(s.get('seconds', 10)) * 1000)}", "    optional: true",
                      "- runFlow:", "    when:", "      visible:", f"        text: {_q(s['dismiss_sheet'])}",
                      "    commands:", "      - tapOn:", f"          text: {_q(s['button'])}"]
        elif "wait_visible" in s:
            # The wait for the screen an action opens, inside the same command: Maestro polls the app
            # itself, where the journey's own wait read the whole hierarchy every few seconds, each read
            # a command of its own (10 to 70 s on the hosted runner: run 149245482859 spent 694 s and 11
            # commands on the wearer's sign-in). Optional: what the screen shows is still read and
            # judged afterwards, so a wait that runs out fails nothing by itself.
            lines += ["- extendedWaitUntil:", "    visible:", f"      id: {_q(s['wait_visible'])}",
                      f"    timeout: {int(float(s.get('seconds', 30)) * 1000)}", "    optional: true"]
        else:
            raise ValueError(f"unknown flow step {s!r}")
    return "\n".join(lines) + "\n"


# ── the journey ──────────────────────────────────────────────────────────────

class Journey:
    """The API side comes from the Android journey (`phone_smoke.PhoneSmoke`), unchanged."""

    def __init__(self, a):
        import phone_smoke
        self.a = a
        self.out = Path(a.out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.steps: list[dict] = []
        self.api_proc: subprocess.Popen | None = None
        self.server = phone_smoke.PhoneSmoke(argparse.Namespace(out=str(self.out / "api"), api=a.api, credentials=a.credentials))

    # recording
    def step(self, name: str, ok: bool, t0: float, **info) -> bool:
        rec = {"step": name, "ok": bool(ok), "seconds": round(time.time() - t0, 1), **info}
        # How much of the step was Maestro (commands since the last step, and their seconds): where a
        # slow journey spends its time.
        calls, secs = getattr(self, "maestro_calls", 0), getattr(self, "maestro_seconds", 0.0)
        seen = getattr(self, "maestro_seen", (0, 0.0))
        each = getattr(self, "maestro_each", [])
        rec["maestro"] = {"commands": calls - seen[0], "seconds": round(secs - seen[1], 1), "each": each[-40:]}
        self.maestro_seen = (calls, secs)
        self.maestro_each = []
        if not ok and "screen" not in rec:
            # What was on screen when the step failed, in the job log: the artifacts cannot always be
            # fetched (run 46071161313's plan step failed with nothing to show why).
            rec["screen"] = [{k: x[k] for k in ("resource-id", "text") if x.get(k)} for x in self.nodes()
                             if x.get("resource-id")][:60]
        self.steps.append(rec)
        print(json.dumps(rec), flush=True)
        return ok

    def finish(self) -> int:
        ok = bool(self.steps) and all(s["ok"] for s in self.steps)
        (self.out / "results.json").write_text(json.dumps({"ok": ok, "steps": self.steps}, indent=2) + "\n")
        print(json.dumps({"ok": ok, "steps": len(self.steps), "passed": sum(s["ok"] for s in self.steps)}))
        return 0 if ok else 1

    # the device
    def maestro_cmd(self, *args: str) -> list[str]:
        """Maestro reinstalls its iOS test driver before every command unless told not to, and on the
        hosted runner that is most of a command's time: run 48506189391's journey took 4370 s, and its
        one-command launch step alone 87 s. The first command installs the driver; the ones after keep
        it. A command that failed or did not answer has the next one install it again."""
        cmd = [self.a.maestro, "--device", self.a.udid, args[0]]
        if args[0] in ("test", "hierarchy") and not getattr(self, "reinstall_driver", True):
            cmd.append("--no-reinstall-driver")
        return cmd + list(args[1:])

    def maestro(self, *args: str, timeout: int = 300) -> subprocess.CompletedProcess:
        t = time.time()
        self.maestro_calls = getattr(self, "maestro_calls", 0) + 1
        # Each command by name and time, for the step's record: which command of a slow step was slow.
        words = getattr(self, "flow_words", "")
        self.flow_words = ""
        try:
            r = subprocess.run(self.maestro_cmd(*args), capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            self.reinstall_driver = True
            raise
        finally:
            took = time.time() - t
            self.maestro_seconds = getattr(self, "maestro_seconds", 0.0) + took
            self.maestro_each = getattr(self, "maestro_each", []) + [f"{args[0]}{words} {took:.1f}s"]
        self.reinstall_driver = r.returncode != 0
        return r

    def run(self, steps: list[dict]) -> bool:
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
            f.write(flow(steps))
        self.flow_words = "[" + ",".join(next(iter(st)) for st in steps) + "]"
        r = self.maestro("test", f.name)
        os.unlink(f.name)
        if r.returncode != 0:
            # Which command failed, the screen as it was, and Maestro's own record of it.
            said = [ln.strip() for ln in (r.stdout + r.stderr).splitlines() if "COMPLETED" in ln or "FAILED" in ln]
            n = len(self.steps)
            screen = self.nodes()
            (self.out / f"failed_{n:02d}_screen.json").write_text(json.dumps(screen, indent=1))
            # The screen goes into the job log too: artifacts cannot always be fetched.
            print(json.dumps({"maestro_failed": steps, "commands": said[-20:], "screenshot": self.shot("failed"),
                              "screen": [{k: x[k] for k in ("resource-id", "text", "content-desc") if x.get(k)} for x in screen][:60]}),
                  flush=True)
        return r.returncode == 0

    def nodes(self) -> list[dict]:
        # A screen read that does not answer is an empty screen, so the waits around it try again
        # rather than the journey ending (job 142046909049: `maestro hierarchy` hung for 120 s on a
        # slow runner after 20 passed steps, and its exception ended the run with no step recorded).
        try:
            r = self.maestro("hierarchy", timeout=120)
        except subprocess.TimeoutExpired:
            print(json.dumps({"note": "maestro hierarchy did not answer in 120 s; read again"}), flush=True)
            return []
        try:
            start = r.stdout.index("{")
            return nodes_from_hierarchy(json.loads(r.stdout[start:]))
        except (ValueError, json.JSONDecodeError):
            return []

    def wait_for(self, check, seconds: float, nodes: list[dict] | None = None) -> list[dict]:
        """The screen until `check(nodes)` or `seconds`; a screen just read can be given as the first look,
        so it is not read twice (every read is a Maestro command)."""
        deadline = time.time() + seconds
        nodes = self.nodes() if nodes is None else nodes
        read_again = False
        while not check(nodes):
            if time.time() >= deadline:
                # An empty screen is a read that did not answer, not what the app shows: job 149392872208 read
                # the Talk screen once, the read hung for 120 s, the deadline had passed, and IRA's replies,
                # on screen in the screenshot, were never seen. After an empty read one more is always made.
                if nodes or read_again:
                    break
                read_again = True
            else:
                time.sleep(3)
            nodes = self.nodes()
        return nodes

    #: How many times a tab is tapped when the screen it opens has not appeared.
    MIN_TAB_WAIT = 20.0
    TAB_TAPS = 3

    def tap_until(self, rid: str, shown, seconds: float) -> tuple[list[dict], list[dict]]:
        """Taps `rid` until `shown(nodes)`, at most TAB_TAPS times within `seconds`; each tap recorded.
        Run 46364490066: Maestro reported the Plan tab tapped, but the app stayed on Status for 145 s
        (the simulator was loaded: the screen before took 95 s). A tap the app never acted on is tapped
        again; what the screen must then show is checked as before.
        Run 48457546460: the one Maestro tap itself took most of the budget, the deadline passed, and the tap
        the app ignored was never made again. So a tap is always made at least twice before giving up, and
        each is given at least MIN_TAB_WAIT seconds to show its screen."""
        deadline = time.time() + seconds
        taps: list[dict] = []
        nodes: list[dict] = []
        for k in range(self.TAB_TAPS):
            ok = self.run([{"tap": rid}])
            left = deadline - time.time()
            nodes = self.wait_for(shown, max(self.MIN_TAB_WAIT, left / (self.TAB_TAPS - k)))
            taps.append({"flow_ok": ok, "shown": bool(shown(nodes))})
            if shown(nodes) or (time.time() >= deadline and k >= 1):
                break
        return nodes, taps

    def shot(self, name: str) -> str:
        path = self.out / f"{len(self.steps):02d}_{name}.png"
        subprocess.run(["xcrun", "simctl", "io", self.a.udid, "screenshot", str(path)], capture_output=True, timeout=60)
        return path.name

    def storage_log(self, minutes: int = 15) -> list[str]:
        """What the app and the keychain said about keeping data on the phone (mobile/src/storage.ts
        logs every secure-store failure): why a session or appearance was not kept across a restart."""
        r = subprocess.run(["xcrun", "simctl", "spawn", self.a.udid, "log", "show", "--last", f"{minutes}m", "--style", "compact",
                            "--predicate", 'process == "IRACARE" OR process == "securityd"'],
                           capture_output=True, text=True, timeout=600)
        return [ln.strip()[:300] for ln in r.stdout.splitlines() if any(k in ln for k in STORAGE_WORDS)][-40:]

    def answer_password_sheet(self, nodes: list[dict] | None = None) -> list[dict]:
        """iOS's "Save Password?" sheet (the app is signed to run locally) covers the app until it is
        answered, and it can come seconds after a sign-in or still be up at the next one (run
        46100618011: the wearer's and the carer's sign-ins were covered). Answered "Not Now", up to
        three times, until the screen no longer shows it."""
        nodes = self.nodes() if nodes is None else nodes
        for _ in range(3):
            if not has_text(nodes, "Save Password?"):
                break
            self.run([{"dismiss_text": "Not Now"}])
            time.sleep(2)
            nodes = self.nodes()
        return nodes

    def relaunch(self) -> None:
        self.run([{"stop": True}, {"launch": True}])

    # the care server, started here so the journey can stop it for the "connection lost" step
    def start_api(self) -> bool:
        if not self.a.api_cmd:
            return True
        log = open(self.out / "api.log", "a")
        self.api_proc = subprocess.Popen(shlex.split(self.a.api_cmd), stdout=log, stderr=subprocess.STDOUT,
                                         start_new_session=True)
        for _ in range(60):
            try:
                with urllib.request.urlopen(self.a.api.rstrip("/") + "/health", timeout=3):  # noqa: S310 - loopback
                    return True
            except OSError:
                time.sleep(2)
        return False

    def auth_seen(self) -> list[str]:
        """What the care server logged for sign-in (run 48466311725: two taps on Sign in, both fields filled,
        the app stayed on the sign-in screen; was the request ever made, and what was the answer?)."""
        out = getattr(self, "out", None)
        if out is None:
            return []
        try:
            return auth_requests((out / "api.log").read_text(errors="replace"))
        except OSError as e:
            return [f"api.log unreadable: {e.__class__.__name__}"]

    def stop_api(self) -> None:
        if self.api_proc is not None:
            os.killpg(self.api_proc.pid, signal.SIGTERM)
            self.api_proc.wait(timeout=60)
            self.api_proc = None

    # the app
    def sign_in(self, login: dict, label: str) -> bool:
        t0 = time.time()
        # One read of the screen answers the password sheet and is the first look for the sign-in form.
        nodes = self.answer_password_sheet()
        nodes = self.wait_for(lambda n: find_id(n, "sign-in") is not None, self.a.ui_timeout, nodes)
        email = login["email"]

        def username_shown(n: list[dict]) -> bool:
            return (find_id(n, "username") or {}).get("text") == email

        def password_filled(n: list[dict]) -> bool:
            return not password_missing(find_id(n, "password"))

        # Both fields in one command, then one read to see both landed (run 149245482859: the wearer's
        # sign-in was 11 commands and 694 s; each field typed and read on its own was four of them).
        # iOS can reorder characters during a single Maestro inputText command, so the seeded username
        # is verified before submitting, and a field that did not land is typed again on its own, one
        # key at a time (the fallback below).
        typed = self.run([typing("username", email, False, nodes), typing("password", login["password"], False, nodes)])
        # The typed text can take a moment to show in the hierarchy: wait for it, do not read once.
        nodes = self.wait_for(lambda n: username_shown(n) and password_filled(n), 10)
        attempts = [{"slow": False, "both": True, "flow_ok": typed, "username": username_shown(nodes),
                     "password": password_filled(nodes)}]
        if not (typed and username_shown(nodes)):
            for slow in (True, True):
                typed = self.run([typing("username", email, slow, nodes)])
                nodes = self.wait_for(username_shown, 10)
                shown = (find_id(nodes, "username") or {}).get("text")
                attempts.append({"slow": slow, "flow_ok": typed, "shown": "the seeded username" if shown == email else shown})
                if typed and shown == email:
                    break
            else:
                return self.step(f"{label}_signed_in", False, t0, reason="Simulator did not enter the seeded username",
                                 typing_attempts=attempts, screenshot=self.shot(f"{label}_username_mismatch"))

        # The password the same way (run 46619199250: after the sign-in tap and its one retry the field still
        # read "Password"): seen to be filled (bullets, not the placeholder) before Sign in is tapped,
        # one key at a time if the first try did not land.
        pw_attempts = []
        if not password_filled(nodes):
            for slow in (True, True):
                typed = self.run([typing("password", login["password"], slow, nodes)])
                nodes = self.wait_for(password_filled, 10)
                filled = password_filled(nodes)
                pw_attempts.append({"slow": slow, "flow_ok": typed, "filled": filled})
                if typed and filled:
                    break
            else:
                return self.step(f"{label}_signed_in", False, t0, reason="Simulator did not enter the password",
                                 typing_attempts=attempts + pw_attempts, screenshot=self.shot(f"{label}_password_missing"))

        steps: list[dict] = []
        # The test build's default server is this one (the workflow sets it, as the Android test build's
        # is the emulator's host), so the server field is typed only when it holds something else.
        # Typed only with --type-server: on iOS the field could not be cleared reliably (run 46064671882
        # signed in to "http://127.0.0.1:8000http://127.0.0.1"), and the test build's default is already
        # this server.
        if self.a.type_server:
            server = find_id(nodes, "server")
            steps += [] if server is not None else [{"tap": "advanced"}]
            steps += [{"type": ["server", self.a.api]}]
        # On screen: username, password, Sign in, then Advanced and the server; so back up to Sign in.
        steps += [{"tap": "sign-in", "up": True}]
        # Signed to run locally, the app gets iOS's password sheet after a sign-in ("Save Password?",
        # run 46093555159): it covers the app until answered, so it is answered "Not Now".
        steps += [{"dismiss_text": "Not Now"}]
        # The home screen is waited for inside the same command, so the wait costs no screen reads of
        # its own; a workspace list instead of home is seen by the read that follows. The password
        # sheet can come after home (run 149323261049), so it is looked for once more, still in the
        # same command.
        steps += [{"wait_visible": "tab-home", "seconds": self.a.ui_timeout}, PASSWORD_SHEET]
        ok = self.run(steps)
        ws = "workspace-" + self.server.creds["workspace_id"]
        nodes = self.wait_for(lambda n: find_id(n, "tab-home") is not None or find_id(n, ws) is not None, self.a.ui_timeout)
        if has_text(nodes, "Save Password?"):
            # The sheet came later than the flow's own optional tap waited for.
            self.answer_password_sheet(nodes)
            nodes = self.wait_for(lambda n: find_id(n, "tab-home") is not None or find_id(n, ws) is not None, self.a.ui_timeout)
        first_tap_enabled = None
        if find_id(nodes, "tab-home") is None and find_id(nodes, ws) is None and find_id(nodes, "sign-in") is not None:
            # Still on the sign-in screen: once, both fields again, one key at a time, then Sign in again.
            # Run 46142872577: the password field still read "Password". Run 46150368809: both fields filled,
            # the tap did not take. Run 48483132933: both fields showed their text, yet the server got no
            # sign-in from the app: Sign in stays disabled until the app's own state holds both values
            # (LoginScreen), and text set without the change event leaves it empty. Typing key by key
            # sends a change for every character.
            first_tap_enabled = (find_id(nodes, "sign-in") or {}).get("enabled")
            retry: list[dict] = [typing("username", login["email"], True, nodes),
                                 typing("password", login["password"], True, nodes),
                                 {"tap": "sign-in", "up": True}, {"dismiss_text": "Not Now"},
                                 {"wait_visible": "tab-home", "seconds": self.a.ui_timeout}, PASSWORD_SHEET]
            ok = self.run(retry)
            nodes = self.wait_for(lambda n: find_id(n, "tab-home") is not None or find_id(n, ws) is not None, self.a.ui_timeout)
            if has_text(nodes, "Save Password?"):
                self.answer_password_sheet(nodes)
                nodes = self.wait_for(lambda n: find_id(n, "tab-home") is not None or find_id(n, ws) is not None, self.a.ui_timeout)
        if find_id(nodes, "tab-home") is None and find_id(nodes, ws) is not None:
            self.run([{"tap": ws}])
            nodes = self.wait_for(lambda n: find_id(n, "tab-home") is not None, self.a.ui_timeout)
        signed_in = ok and find_id(nodes, "tab-home") is not None
        extra = {} if signed_in else {"screen": [{k: x[k] for k in ("resource-id", "text") if x.get(k)} for x in nodes][:40],
                                      "server_auth_requests": self.auth_seen(),
                                      "sign_in_enabled": {"after_first_tap": first_tap_enabled,
                                                          "at_the_end": (find_id(nodes, "sign-in") or {}).get("enabled")}}
        return self.step(f"{label}_signed_in", signed_in, t0, screenshot=self.shot(f"{label}_home"), **extra)

    def sign_out(self) -> list[dict]:
        # The read that answers the password sheet is the first look for the Settings tab (run
        # 149323261049: the wearer's sign-out read the same screen twice).
        nodes = self.answer_password_sheet()
        for _ in range(3):
            if find_id(nodes, "tab-settings") is not None:
                break
            self.run([{"tap_text": "Back"}])
            nodes = self.nodes()
        self.run([{"tap": "tab-settings"}, {"scroll_to": "settings-account"}, {"tap": "settings-account"},
                  {"scroll_to": "sign-out"}, {"tap": "sign-out"}, {"wait_visible": "sign-in", "seconds": self.a.ui_timeout}])
        return self.wait_for(lambda n: find_id(n, "sign-in") is not None, self.a.ui_timeout)

    def main(self) -> int:
        a, srv = self.a, self.server
        t0 = time.time()
        if not self.step("care_server_started", self.start_api(), t0, api=a.api):
            return self.finish()
        srv.load_credentials()
        name = srv.shown_name
        t0 = time.time()
        self.step("launched", self.run([{"launch": True}]), t0)

        # 1. The family member signs in; the person is on the home screen.
        if not self.sign_in(srv.family, "family"):
            self.stop_api()
            return self.finish()
        t0 = time.time()
        nodes = self.wait_for(lambda n: find_id(n, "card-person") is not None, a.ui_timeout)
        self.step("patient_selected", find_id(nodes, "card-person") is not None and
                  (has_text(nodes, name) or has_text(nodes, srv.person["display_name"])), t0, screenshot=self.shot("person_card"))

        # 2. The person record: the name and every latest reading the API reports.
        t0 = time.time()
        status = srv.api("GET", srv.person_path("status"), None, srv.h_coord)
        nodes, taps = self.tap_until("home-care", lambda n: find_id(n, "tab-plan") is not None, a.ui_timeout)
        problems = person_record_problems(nodes, name, status)
        self.step("person_record_shown", not problems, t0, missing=problems, taps=taps, screenshot=self.shot("person_record"))

        # 3. Medication and the care plan.
        t0 = time.time()
        meds = srv.api("GET", srv.person_path("medications"), None, srv.h_coord)
        meds = meds.get("medications", meds) if isinstance(meds, dict) else meds
        try:
            plan = srv.api("GET", srv.person_path("plan"), None, srv.h_coord) or None
        except RuntimeError:
            plan = None
        nodes, taps = self.tap_until("tab-plan", lambda n: find_id(n, "medication-card") is not None, a.ui_timeout)
        problems = plan_problems(nodes, meds, plan)
        self.step("plan_shown", not problems, t0, missing=problems, tab_taps=taps, screenshot=self.shot("plan"))

        # 4. The watch presses Help; the family member acknowledges it in the app.
        t0 = time.time()
        for stale in srv.open_help_alerts():
            srv.resolve(stale["id"])
        srv.watch_help()
        nodes, _ = self.tap_until("tab-home", lambda n: find_id(n, "urgent-banner") is not None, max(a.ui_timeout, 90))
        alerts = srv.open_help_alerts()
        self.step("help_alert_shown", find_id(nodes, "urgent-banner") is not None and len(alerts) == 1, t0,
                  screenshot=self.shot("help_banner"), open_help_alerts=len(alerts))
        t0 = time.time()
        acknowledged = None
        ack_taps = 0
        if alerts:
            # Up to three taps, each only while "I'm on my way" is still on screen, each followed by the
            # server's word: one tap was lost on a slow runner (job 141799041733, sign-in alone 974 s).
            for _ in range(3):
                if ack_taps and find_id(self.nodes(), "home-on-my-way") is None:
                    break
                if not self.run([{"tap": "home-on-my-way"}]):
                    break
                ack_taps += 1
                deadline = time.time() + a.ui_timeout / 3
                while time.time() < deadline:
                    acknowledged = srv.api("GET", f"/api/v1/care/alerts/{alerts[0]['id']}", None, srv.h_coord)
                    if acknowledged.get("status") == "acknowledged":
                        break
                    time.sleep(3)
                if acknowledged and acknowledged.get("status") == "acknowledged":
                    break
        self.step("acknowledged_in_app", bool(acknowledged) and acknowledged.get("status") == "acknowledged", t0,
                  taps=ack_taps, screenshot=self.shot("acknowledged"))
        for al in srv.open_help_alerts():
            srv.resolve(al["id"])

        # 5. Dark mode, kept across a restart.
        t0 = time.time()
        self.run([{"tap": "tab-settings"}, {"scroll_to": "settings-appearance"}, {"tap": "settings-appearance"}, {"tap": "mode-dark"}])
        chosen = is_selected(find_id(self.nodes(), "mode-dark"))
        self.relaunch()
        self.wait_for(lambda n: find_id(n, "tab-settings") is not None, a.ui_timeout)
        self.run([{"tap": "tab-settings"}, {"scroll_to": "settings-appearance"}, {"tap": "settings-appearance"}])
        nodes = self.wait_for(lambda n: find_id(n, "mode-dark") is not None, a.ui_timeout)
        kept = is_selected(find_id(nodes, "mode-dark"))
        extra = {} if kept else {"storage_log": self.storage_log()}
        self.step("appearance_kept_across_restart", chosen and kept, t0, chosen=chosen, kept=kept,
                  screenshot=self.shot("appearance_after_restart"), **extra)
        self.run([{"tap": "mode-system"}, {"tap": "settings-back"}])

        # 6. The care server unreachable (stopped: a simulator's network cannot be switched off), then back.
        t0 = time.time()
        self.stop_api()
        self.run([{"tap": "tab-home"}])
        nodes = self.wait_for(lambda n: has_text(n, STALE_WORDS), max(a.ui_timeout, 90))
        problems = offline_problems(nodes)
        self.step("offline_state_shown", not problems, t0, missing=problems, how="care server stopped",
                  screenshot=self.shot("offline"))
        t0 = time.time()
        started = self.start_api()
        nodes = self.wait_for(lambda n: has_text(n, ALL_WELL_WORDS), max(a.ui_timeout, 90))
        problems = recovered_problems(nodes) + ([] if started else ["care server did not start again"])
        self.step("connectivity_recovered", not problems, t0, missing=problems, screenshot=self.shot("recovered"))

        # 7. Sign out: the server's session for this phone is ended; nothing is left on screen.
        t0 = time.time()
        srv.h_family = srv.sign_in_api(srv.family)    # the earlier token was issued before the restart
        before = srv.family_sessions()
        nodes = self.sign_out()
        after = srv.family_sessions()
        problems = revocation_problems(before, after)
        problems += nothing_revealed_problems(nodes, (srv.family["name"], name))
        self.relaunch()
        nodes = self.wait_for(lambda n: find_id(n, "sign-in") is not None, a.ui_timeout)
        if find_id(nodes, "sign-in") is None:
            problems.append("sign-in screen not shown after a restart")
        self.step("secure_sign_out", not problems, t0, missing=problems, sessions_before=len(before),
                  screenshot=self.shot("signed_out"))

        # 8. The wearer talks to IRA.
        if self.sign_in(srv.wearer, "wearer"):
            t0 = time.time()
            self.wait_for(lambda n: find_id(n, "home-talk") is not None, a.ui_timeout)
            self.run([{"tap": "home-talk"}, {"type": ["talk-input", "Hello IRA, I had my breakfast"]}, {"tap": "talk-send"}])
            nodes = self.wait_for(lambda n: any(x["resource-id"].startswith("talk-ira-") for x in n), max(a.ui_timeout, 60))
            replies = [x["text"] for x in nodes if x["resource-id"].startswith("talk-ira-")]
            self.step("wearer_talked_to_ira", bool(replies), t0, reply=replies[:1], screenshot=self.shot("talk"))
            self.sign_out()

        # 9. The carer: the carer's home, none of the family experience.
        if self.sign_in(srv.coordinator, "carer"):
            t0 = time.time()
            nodes = self.wait_for(lambda n: find_id(n, "card-people") is not None, a.ui_timeout)
            problems = carer_home_problems(nodes)
            self.step("carer_home_isolated", not problems, t0, missing=problems, screenshot=self.shot("carer_home"))
            self.sign_out()

        self.stop_api()
        return self.finish()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--udid", required=True, help="the booted simulator, with the app installed")
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--credentials", required=True, help="the demo seed file (fictional logins)")
    ap.add_argument("--out", default="build/ios-care-journey")
    ap.add_argument("--api-cmd", default="", help="starts the care server; the journey stops and restarts it")
    ap.add_argument("--type-server", action="store_true",
                    help="type the care server's address on the sign-in screen (default: use the build's default)")
    ap.add_argument("--maestro", default=os.path.expanduser("~/.maestro/bin/maestro"))
    ap.add_argument("--ui-timeout", type=float, default=45.0)
    return Journey(ap.parse_args(argv)).main()


if __name__ == "__main__":
    sys.exit(main())
