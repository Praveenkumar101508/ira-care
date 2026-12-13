#!/usr/bin/env python3
"""Turn the device recordings (scripts/film/record_devices.mjs) into three captioned MP4s.

    python3 scripts/film/make_device_videos.py            # docs/demo/footage/ira_care_{watch,phone,laptop}.mp4

Each video: a title card, the recording with its captions burned in (the moments the recorder
marked, and on the watch the lines IRA spoke, marked "IRA"), and a closing card with the
conditions the demonstration is shown under (docs/progress/GO_NO_GO.md: sample people, a browser
watch or a web build, no real messages, a software prototype, not a medical device). No audio
track: the voice-over of the film (docs/film) needs the Piper voice, which this machine does not
have; the captions carry the words instead. H.264, 30 frames a second, under 25 MB each.
Needs ffmpeg with libass and the DejaVu fonts.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
os.chdir(ROOT)
RAW = Path(os.environ.get("FOOTAGE_RAW", "docs/demo/footage/raw"))
OUT = Path(os.environ.get("FOOTAGE_OUT", "docs/demo/footage"))
WORK = RAW / "work"
FONT_DIR = "/usr/share/fonts/truetype/dejavu"
FPS = 30
PAPER, INK, MUTED, CORAL = "FAF8F4", "1F2A24", "5F6B66", "E2574C"
TITLES = {
    "watch": ("IRA CARE on the watch", "Check-ins, medicines, a fall, Help from the wrist, a visit"),
    "phone": ("IRA CARE on the family phone", "Home, care, alerts, I’m on my way, privacy"),
    "laptop": ("IRA CARE on the coordinator’s laptop", "The caseload, one record, alerts, reports, the operator’s view"),
}
CLOSING = ("A working software prototype.",
           "Sample people. The watch is a browser page; the app is its web build. No real message is sent.\n"
           "IRA CARE is not a medical device and makes no diagnosis. Hardware is still to be funded.\n"
           "Built by Praveen Kamineti, Sravani Perni and Uday Kumar Dandaveni.")
WORK.mkdir(parents=True, exist_ok=True)


def run(*cmd: str) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", *cmd], check=True)


def dur(path: Path) -> float:
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], text=True).strip())


def even(n: int) -> int:
    return n if n % 2 == 0 else n + 1


def ass_time(t: float) -> str:
    h, rem = divmod(max(0.0, t), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def captions_ass(meta: dict, w: int, h: int, offset: float, end: float) -> str:
    """The recorder's captions (bottom) and IRA's own spoken lines (top, on the watch)."""
    size = max(22, int(h * 0.036)) if w >= h else max(20, int(h * 0.028))
    margin_v = int(h * 0.05)
    head = (
        "[Script Info]\nScriptType: v4.00+\n" f"PlayResX: {w}\nPlayResY: {h}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Caption,DejaVu Sans,{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H9A000000,-1,0,0,0,100,100,0,0,3,{max(4, size // 6)},0,2,{int(w * 0.06)},{int(w * 0.06)},{margin_v},1\n"
        f"Style: IRA,DejaVu Sans,{size},&H00F4F8FA,&H00FFFFFF,&H00{CORAL[4:6]}{CORAL[2:4]}{CORAL[0:2]},&H9A000000,-1,0,0,0,100,100,0,0,3,{max(4, size // 6)},0,8,{int(w * 0.06)},{int(w * 0.06)},{margin_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = []
    caps = [m for m in meta.get("marks", []) if m.get("what") == "caption"]
    for i, c in enumerate(caps):
        start = c["t"] + offset
        stop = (caps[i + 1]["t"] + offset) if i + 1 < len(caps) else end
        if stop - start < 0.8:
            stop = start + 0.8
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(stop)},Caption,,0,0,0,,{esc(c['text'])}")
    for s in meta.get("said", []):
        text = (s.get("text") or "").strip()
        if not text:
            continue
        start = s["t"] + offset
        stop = min(end, start + max(2.5, min(7.0, 0.09 * len(text))))
        lines.append(f"Dialogue: 1,{ass_time(start)},{ass_time(stop)},IRA,,0,0,0,,IRA: {esc(text)}")
    return head + "\n".join(lines) + "\n"


#: A stretch with no caption and no spoken line longer than this is shortened to KEEP_AFTER + LEAD.
IDLE_S, KEEP_AFTER_S, LEAD_S = 16.0, 10.0, 2.5


def keep_segments(meta: dict, length: float) -> list[tuple[float, float]]:
    """The parts of the recording to keep: everything, minus the middle of each idle stretch (the
    watch waits on timers between flows). Each event keeps KEEP_AFTER_S after it and LEAD_S before
    the next; the recording's own start and end are kept whole."""
    times = sorted({0.0, length} | {m["t"] for m in meta.get("marks", []) if m.get("what") == "caption"} | {s["t"] for s in meta.get("said", [])})
    segs: list[tuple[float, float]] = []
    start = 0.0
    for a, b in zip(times, times[1:]):
        if b - a > IDLE_S:
            segs.append((start, a + KEEP_AFTER_S))
            start = b - LEAD_S
    segs.append((start, length))
    return [(a, b) for a, b in segs if b - a > 0.2]


def remap(t: float, segs: list[tuple[float, float]]) -> float:
    """A time in the recording, as a time in the trimmed body."""
    out = 0.0
    for a, b in segs:
        if t <= a:
            return out
        if t <= b:
            return out + (t - a)
        out += b - a
    return out


def trimmed(meta: dict, segs: list[tuple[float, float]]) -> dict:
    m = json.loads(json.dumps(meta))
    for x in m.get("marks", []):
        x["t"] = remap(x["t"], segs)
    for x in m.get("said", []):
        x["t"] = remap(x["t"], segs)
    return m


def card(path: Path, w: int, h: int, seconds: float, title: str, words: str, small: bool = False) -> None:
    """A still card: paper background, the title in ink, the words in grey; coral rule between."""
    tsize = int(h * (0.05 if w >= h else 0.045))
    wsize = int(h * (0.026 if small else 0.03))
    title_f, words_f = WORK / f"{path.stem}_title.txt", WORK / f"{path.stem}_words.txt"
    title_f.write_text(title)
    words_f.write_text(words)
    rule_w = int(w * 0.08)
    vf = (
        f"drawtext=fontfile={FONT_DIR}/DejaVuSans-Bold.ttf:textfile={title_f}:fontcolor=0x{INK}:fontsize={tsize}:x=(w-text_w)/2:y=h*0.36-text_h,"
        f"drawbox=x=(iw-{rule_w})/2:y=ih*0.40:w={rule_w}:h={max(3, h // 220)}:color=0x{CORAL}:t=fill,"
        f"drawtext=fontfile={FONT_DIR}/DejaVuSans.ttf:textfile={words_f}:fontcolor=0x{MUTED}:fontsize={wsize}:line_spacing={wsize // 2}:x=(w-text_w)/2:y=h*0.46,"
        f"fade=t=in:st=0:d=0.5,fade=t=out:st={seconds - 0.5}:d=0.5"
    )
    run("-f", "lavfi", "-i", f"color=c=0x{PAPER}:s={w}x{h}:r={FPS}:d={seconds}", "-vf", vf,
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", str(path))


def make(device: str) -> Path | None:
    webm, meta_f = RAW / f"{device}.webm", RAW / f"{device}.json"
    if not webm.exists() or not meta_f.exists():
        print(f"{device}: no recording", file=sys.stderr)
        return None
    meta = json.loads(meta_f.read_text())
    w, h = even(meta["size"]["width"]), even(meta["size"]["height"])
    title_s, close_s = 3.5, 6.0
    length = dur(webm)
    # The recording, idle stretches shortened, scaled to even dimensions, constant frame rate.
    segs = keep_segments(meta, length)
    meta = trimmed(meta, segs)
    select = "+".join(f"between(t,{a:.2f},{b:.2f})" for a, b in segs)
    body = WORK / f"{device}_body.mp4"
    run("-i", str(webm), "-vf", f"select='{select}',setpts=N/FRAME_RATE/TB,scale={w}:{h}:flags=lanczos,setsar=1,fps={FPS},format=yuv420p", "-r", str(FPS),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", str(body))
    length = dur(body)
    print(f"{device}: {len(segs)} kept segments, {sum(b - a for a, b in segs):.0f} s of {dur(webm):.0f} s", file=sys.stderr)
    title, closing = WORK / f"{device}_title.mp4", WORK / f"{device}_closing.mp4"
    card(title, w, h, title_s, *TITLES[device])
    card(closing, w, h, close_s, *CLOSING, small=True)
    joined = WORK / f"{device}_joined.mp4"
    run("-i", str(title), "-i", str(body), "-i", str(closing), "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]", "-map", "[v]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", str(joined))
    ass = WORK / f"{device}.ass"
    ass.write_text(captions_ass(meta, w, h, offset=title_s, end=title_s + length))
    out = OUT / f"ira_care_{device}.mp4"
    run("-i", str(joined), "-vf", f"subtitles={ass}:fontsdir={FONT_DIR}", "-c:v", "libx264", "-preset", "slow", "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(out))
    size = out.stat().st_size
    print(f"{device}: {out} {w}x{h} {dur(out):.0f} s {size / 1e6:.1f} MB; captions {len([m for m in meta['marks'] if m.get('what') == 'caption'])}, IRA lines {len(meta.get('said', []))}")
    return out


if __name__ == "__main__":
    devices = sys.argv[1:] or ["watch", "phone", "laptop"]
    made = [make(d) for d in devices]
    if not any(made):
        sys.exit("nothing made")
