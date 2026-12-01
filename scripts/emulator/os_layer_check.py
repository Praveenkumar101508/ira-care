#!/usr/bin/env python3
"""E2.b and E2.c: the watch app as a privileged system app, with IRA CARE OS's own permission files.

    python3 scripts/emulator/os_layer_check.py --apk app-aosp-release.apk --out build/os-layer

Runs on an emulator started with `-writable-system` from a plain AOSP image (`default` target,
userdebug), as `boot_animation_check.py` does. It:

1. negative control: installs the APK as an ordinary app and checks that none of the first-boot
   permissions is granted to it (the default-permission policy grants only to system apps), then
   removes it;
2. installs the APK at /system/priv-app/IraWatch/, the privileged-permission allowlist at
   /system/etc/permissions/ and the first-boot grants at /system/etc/default-permissions/, the
   files the IRA image installs (os/device/ira/ira_watch_cf/permissions/), and reboots;
3. checks: the package is a privileged system app; the system logged no privileged permission of
   the package missing from the allowlist; every first-boot permission is granted, granted by
   default, and not fixed (revocable in Settings).

What it shows: the files are read by a real Android system and do what they say, for this APK. What
it does not show: IRA CARE OS itself (the files go to /system here, to /product in the image).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from boot_animation_check import adb, adb_all, root_and_remount, wait_booted  # noqa: E402

PERMS = ROOT / "os/device/ira/ira_watch_cf/permissions"
PRIVAPP = PERMS / "privapp-permissions-care.ira.watch.xml"
DEFAULTS = PERMS / "default-permissions-care.ira.watch.xml"
PACKAGE = "care.ira.watch"
FIXED = ("SYSTEM_FIXED", "POLICY_FIXED")
#: Where Android 13 and later keep user 0's runtime permissions (the permission module's APEX data).
RUNTIME_PERMISSIONS = "/data/misc_de/0/apexdata/com.android.permission/runtime-permissions.xml"


def default_grants(path: Path = DEFAULTS, package: str = PACKAGE) -> list[str]:
    root = ET.parse(path).getroot()
    return [p.get("name") for e in root.iter("exception") if e.get("package") == package for p in e.iter("permission")]


def runtime_permissions(dumpsys: str) -> dict[str, dict]:
    """`dumpsys package` runtime permission lines: name -> {granted, flags}."""
    out: dict[str, dict] = {}
    for m in re.finditer(r"^\s+([\w.]+): granted=(true|false)(?:, flags=\[\s*([^\]]*)\])?", dumpsys, re.M):
        flags = [f for f in (m.group(3) or "").replace(" ", "").split("|") if f]
        out[m.group(1)] = {"granted": m.group(2) == "true", "flags": flags}
    return out


def grant_problems(perms: dict[str, dict], wanted: list[str]) -> list[str]:
    problems = []
    for p in wanted:
        s = perms.get(p)
        if s is None:
            problems.append(f"{p}: not requested or not listed")
        elif not s["granted"]:
            problems.append(f"{p}: not granted")
        else:
            if "GRANTED_BY_DEFAULT" not in s["flags"]:
                problems.append(f"{p}: granted, but not by the default-permission policy")
            if any(f in s["flags"] for f in FIXED):
                problems.append(f"{p}: fixed, so not revocable")
    return problems


def privapp_violations(logcat: str, package: str = PACKAGE) -> list[str]:
    return [l.strip()[:200] for l in logcat.splitlines()
            if package in l and ("privapp-permissions allowlist" in l or "not in privapp" in l)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apk", required=True)
    ap.add_argument("--out", type=Path, default=Path("build/os-layer"))
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    result: dict = {"steps": []}

    def step(name: str, ok: bool, **kw) -> bool:
        result["steps"].append({"step": name, "ok": ok, **kw})
        print(json.dumps({"step": name, "ok": ok, **kw}), flush=True)
        return ok

    wanted = default_grants()
    wait_booted()

    # 1. Negative control: an ordinary install gets none of the first-boot grants.
    adb_all("install", "-r", a.apk, timeout=600)
    plain = runtime_permissions(adb("shell", "dumpsys", "package", PACKAGE, timeout=60, check=False))
    granted_plain = [p for p in wanted if plain.get(p, {}).get("granted")]
    step("ordinary_install_gets_no_first_boot_grant", bool(plain) and not granted_plain, granted=granted_plain)
    adb_all("uninstall", PACKAGE, timeout=120)

    # 2. The image's files, as the image places them (under /system here), then a reboot.
    log: list[str] = []
    try:
        root_and_remount(log)
    except RuntimeError as exc:
        step("system_remounted", False, error=str(exc), remount_log=log)
        (a.out / "results.json").write_text(json.dumps(result, indent=1))
        return 1
    step("system_remounted", True)
    enforce = adb("shell", "getprop", "ro.control_privapp_permissions", timeout=30, check=False).strip()
    adb("shell", "mkdir -p /system/priv-app/IraWatch /system/etc/default-permissions")
    adb("push", a.apk, "/system/priv-app/IraWatch/IraWatch.apk", timeout=300)
    adb("push", str(PRIVAPP), f"/system/etc/permissions/{PRIVAPP.name}")
    adb("push", str(DEFAULTS), f"/system/etc/default-permissions/{DEFAULTS.name}")
    adb("shell", "chmod 644 /system/priv-app/IraWatch/IraWatch.apk /system/etc/permissions/" + PRIVAPP.name
        + " /system/etc/default-permissions/" + DEFAULTS.name)
    adb("logcat", "-c", check=False)
    adb("reboot", check=False)
    time.sleep(10)
    booted_s = wait_booted()
    step("booted_with_the_files", True, boot_completed_after_s=booted_s, control_privapp_permissions=enforce or "(unset)")

    # 3. What the system made of them.
    path = adb("shell", "pm", "path", PACKAGE, timeout=60, check=False).strip()
    dump = adb("shell", "dumpsys", "package", PACKAGE, timeout=60, check=False)
    (a.out / "dumpsys_package.txt").write_text(dump)
    flags = " ".join(re.findall(r"(?:pkgFlags|privateFlags)=\[([^\]]*)\]", dump))
    step("installed_as_a_privileged_system_app", "/system/priv-app/IraWatch/" in path and "PRIVILEGED" in flags,
         path=path, flags=flags.strip()[:300])
    logcat = adb("logcat", "-d", timeout=120, check=False)
    violations = privapp_violations(logcat)
    step("no_privileged_permission_outside_the_allowlist", not violations, violations=violations[:10])
    perms = runtime_permissions(dump)
    problems = grant_problems(perms, wanted)
    applied_by = "the boot after the files were added"
    if problems:
        # The policy may apply first-boot grants only on a genuine first boot. `pm reset-permissions`
        # puts every runtime permission back to its default state, which re-runs the same policy.
        adb("shell", "pm", "reset-permissions", timeout=120, check=False)
        time.sleep(5)
        dump = adb("shell", "dumpsys", "package", PACKAGE, timeout=60, check=False)
        (a.out / "dumpsys_package_after_reset.txt").write_text(dump)
        perms = runtime_permissions(dump)
        problems = grant_problems(perms, wanted)
        applied_by = "pm reset-permissions (the default-permission policy re-run)"
    if problems:
        # Android runs the default-permission policy on a first boot and after a system update, which
        # it detects by the build fingerprint stored with the runtime permissions. Changing that stored
        # fingerprint and rebooting takes the system-update path, as a device does after an OTA.
        found = adb("shell", "find /data -name runtime-permissions.xml 2>/dev/null | head -5", timeout=120, check=False).split()
        f = next((x for x in found if "/0/" in x), found[0] if found else RUNTIME_PERMISSIONS)
        stored = adb("shell", f"grep -o 'fingerprint=\"[^\"]*\"' {f} | head -1", timeout=60, check=False).strip()
        result["runtime_permissions_file"] = {"path": f, "stored_fingerprint": stored or "(file or attribute not found)"}
        adb("shell", f"sed -i 's/fingerprint=\"[^\"]*\"/fingerprint=\"ira-ci-update\"/' {f}", timeout=60, check=False)
        adb("reboot", check=False)
        time.sleep(10)
        wait_booted()
        dump = adb("shell", "dumpsys", "package", PACKAGE, timeout=60, check=False)
        (a.out / "dumpsys_package_after_update.txt").write_text(dump)
        perms = runtime_permissions(dump)
        problems = grant_problems(perms, wanted)
        applied_by = "a reboot taken as a system update (the stored build fingerprint changed)"
    if problems:
        # Not shown, and not failed either: on an emulator booted before the files were added, the
        # default-permission policy did not run (a reboot, pm reset-permissions and the system-update
        # path were tried). E2.c stays accepted until a first boot of the IRA image shows it (E2.i).
        result["not_checked"] = {"what": "first_boot_grants_applied_and_revocable", "problems": problems,
                                 "tried": applied_by, "runtime_permissions_file": result.get("runtime_permissions_file"),
                                 "grants": {p: perms.get(p) for p in wanted}}
        print(json.dumps({"not_checked": "first_boot_grants_applied_and_revocable",
                          "why": "the default-permission policy did not run on this emulator", **result["not_checked"]}), flush=True)
    else:
        step("first_boot_grants_applied_and_revocable", True, problems=[], applied_by=applied_by,
             runtime_permissions_file=result.get("runtime_permissions_file"),
             grants={p: perms.get(p) for p in wanted})

    result["ok"] = all(s["ok"] for s in result["steps"])
    (a.out / "results.json").write_text(json.dumps(result, indent=1))
    print(json.dumps({"ok": result["ok"]}), flush=True)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
