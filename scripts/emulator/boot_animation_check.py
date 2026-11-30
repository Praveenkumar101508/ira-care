#!/usr/bin/env python3
"""E2.f: IRA CARE OS's boot animation shown by Android's own boot animation player, on an emulator.

    python3 scripts/emulator/boot_animation_check.py --out build/boot-animation

Runs against an emulator started with `-writable-system` from a plain AOSP image (`default` target:
userdebug, so `adb root` and `adb remount` work) and without `-no-boot-anim`. It:

1. builds bootanimation.zip from its specification (os/scripts/make_bootanimation.py), the same
   bytes the system image installs (os/device/ira/ira_watch_cf);
2. roots, remounts the system partition writable (disabling verity first and rebooting if the
   image asks), and installs the zip at /system/media/bootanimation.zip, where Android's
   `bootanimation` service looks for it;
3. reboots and captures the screen continually while the boot animation service runs, until the
   system reports boot completed;
4. compares the centre of each capture with every frame of the zip (Android draws a 454 x 454
   animation centred and unscaled on a larger screen) and passes when a capture taken while the
   boot animation was running matches an IRA frame. Negative control: the home screen after boot
   must not match.

What it shows: the zip is a valid boot animation that Android's player loads and draws. What it
does not show: IRA CARE OS itself booting. That needs the IRA image built on an AOSP build host
(E6.c), and the round watch panel. Results and the best-matching captures go to --out.
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SIZE = 454
#: Mean absolute difference (0 to 255, per channel) over the frame's lit pixels (the IRA mark) under
#: which a capture's centre is that frame. The frames are about 90 % black, so the difference is taken
#: where the mark is: a black screen scores the mark's own brightness there (about 128), not 0.
MATCH_MAD = 30.0
LIT = 300  # a pixel whose R+G+B is above this is part of the mark (dim fade-in pixels are not)


def adb(*args: str, timeout: int = 120, check: bool = True, binary: bool = False):
    r = subprocess.run(["adb", *args], capture_output=True, timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError(f"adb {' '.join(args)}: {r.stderr.decode(errors='replace')[-400:]}")
    return r.stdout if binary else r.stdout.decode(errors="replace")


def prop(name: str) -> str:
    try:
        return adb("shell", "getprop", name, timeout=20, check=False).strip()
    except subprocess.TimeoutExpired:
        return ""


def wait_booted(limit_s: int = 600) -> float:
    t0 = time.time()
    adb("wait-for-device", timeout=limit_s)
    while time.time() - t0 < limit_s:
        if prop("sys.boot_completed") == "1":
            return round(time.time() - t0, 1)
        time.sleep(2)
    raise RuntimeError("the emulator did not finish booting")


def adb_all(*args: str, timeout: int = 180) -> str:
    """stdout and stderr together: recent adb writes remount's messages to stderr."""
    r = subprocess.run(["adb", *args], capture_output=True, timeout=timeout)
    return (r.stdout + r.stderr).decode(errors="replace")


PROBE_LOG: list[str] = []


def system_writable() -> bool:
    # A plain AOSP image may have no /system/media yet: make it (the boot animation's own folder) first.
    out = adb_all("shell", "mkdir -p /system/media && touch /system/media/.ira_probe && rm /system/media/.ira_probe && echo writable", timeout=30)
    PROBE_LOG.append(out.strip()[-200:])
    return "writable" in out


def root_and_remount(log: list[str]) -> None:
    """Root, then remount /system writable; if verity still blocks it, disable verity, reboot and try again."""
    for attempt in range(3):
        log.append(adb_all("root", timeout=60).strip()[-200:]); time.sleep(3); adb("wait-for-device")
        log.append(adb_all("remount").strip()[-300:])
        if system_writable():
            return
        log.append(adb_all("shell", "avbctl", "disable-verification", timeout=60).strip()[-200:])
        log.append(adb_all("disable-verity", timeout=60).strip()[-200:])
        adb("reboot", check=False); time.sleep(10); wait_booted()
    raise RuntimeError(f"the system partition could not be made writable; probes: {PROBE_LOG}")


def frames(zip_path: Path):
    from PIL import Image
    out = []
    with zipfile.ZipFile(zip_path) as z:
        for name in sorted(n for n in z.namelist() if n.endswith(".png")):
            img = Image.open(io.BytesIO(z.read(name))).convert("RGB")
            if lit_mask(img).sum() > 1000:   # an all-black fade-in frame matches any dark screen: not a reference
                out.append((name, img))
    return out


def lit_mask(img):
    import numpy as np
    return np.asarray(img, dtype=np.int16).sum(axis=2) > LIT


def centre(img, size: int = SIZE):
    w, h = img.size
    left, top = (w - size) // 2, (h - size) // 2
    return img.convert("RGB").crop((left, top, left + size, top + size))


def mad(capture, ref) -> float:
    """Mean absolute difference over the reference's lit pixels."""
    import numpy as np
    mask = lit_mask(ref)
    d = np.abs(np.asarray(capture, dtype=np.int16) - np.asarray(ref, dtype=np.int16))
    return float(d[mask].mean())


def best_match(img, refs) -> tuple[str, float]:
    c = centre(img)
    return min(((name, mad(c, ref)) for name, ref in refs), key=lambda x: x[1])


def main(argv: list[str] | None = None) -> int:
    from PIL import Image
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=Path("build/boot-animation"))
    ap.add_argument("--capture-s", type=int, default=240)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    result: dict = {"steps": []}

    def step(name: str, ok: bool, **kw) -> bool:
        result["steps"].append({"step": name, "ok": ok, **kw})
        print(json.dumps({"step": name, "ok": ok, **kw}), flush=True)
        return ok

    zip_path = a.out / "bootanimation.zip"
    subprocess.run([sys.executable, str(ROOT / "os/scripts/make_bootanimation.py"), str(zip_path)], check=True)
    refs = frames(zip_path)
    step("zip_built", len(refs) > 0, frames=len(refs), bytes=zip_path.stat().st_size)

    wait_booted()
    log: list[str] = []
    try:
        root_and_remount(log)
    except RuntimeError as exc:
        step("system_remounted", False, error=str(exc), remount_log=log)
        (a.out / "results.json").write_text(json.dumps(result, indent=1))
        return 1
    step("system_remounted", True, remount_log=log)
    adb("push", str(zip_path), "/system/media/bootanimation.zip", timeout=300)
    adb("shell", "chmod", "644", "/system/media/bootanimation.zip")
    on_device = adb("shell", "ls", "-l", "/system/media/bootanimation.zip").strip()
    step("zip_installed", "bootanimation.zip" in on_device, listing=on_device)

    adb("reboot", check=False)
    t0 = time.time()
    captures: list[tuple[float, str, Image.Image]] = []
    while time.time() - t0 < a.capture_s:
        try:
            if prop("sys.boot_completed") == "1" and captures:
                break
            state = prop("init.svc.bootanim")
            png = adb("exec-out", "screencap", "-p", timeout=20, check=False, binary=True)
            if png.startswith(b"\x89PNG"):
                captures.append((round(time.time() - t0, 1), state, Image.open(io.BytesIO(png)).copy()))
        except subprocess.TimeoutExpired:
            pass
        time.sleep(0.3)
    booted_after = wait_booted()
    scored = [(t, state, *best_match(img, refs), img) for t, state, img in captures]
    during = [s for s in scored if s[1] == "running"]
    hit = min(during, key=lambda s: s[3]) if during else None
    if hit:
        hit[4].save(a.out / "during_boot_best_match.png")
        dict(refs)[hit[2]].save(a.out / "expected_frame.png")
    step("boot_animation_shown", hit is not None and hit[3] <= MATCH_MAD,
         captures=len(captures), captures_while_bootanim_running=len(during),
         best=({"t_s": hit[0], "frame": hit[2], "mean_abs_diff": round(hit[3], 2)} if hit else None),
         matching_captures=sum(1 for s in during if s[3] <= MATCH_MAD), threshold=MATCH_MAD,
         boot_completed_after_s=booted_after)

    # Negative control: once booted, the home screen is not the animation.
    time.sleep(10)
    png = adb("exec-out", "screencap", "-p", timeout=20, check=False, binary=True)
    after = Image.open(io.BytesIO(png)).copy() if png.startswith(b"\x89PNG") else None
    if after is not None:
        after.save(a.out / "after_boot.png")
    name, diff = best_match(after, refs) if after is not None else ("", 0.0)
    step("home_screen_is_not_the_animation", after is not None and diff > MATCH_MAD, mean_abs_diff=round(diff, 2), frame=name)

    result["ok"] = all(s["ok"] for s in result["steps"])
    (a.out / "results.json").write_text(json.dumps(result, indent=1))
    print(json.dumps({"ok": result["ok"]}), flush=True)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
