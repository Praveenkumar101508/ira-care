"""Pick the photographs for the endorsement pack from the real emulator screenshots.

The stills in docs/demo/footage/emulator/ were taken by the CI emulator jobs (Wear OS watch
emulator and Android phone emulator) during the smoke journeys; this script copies a chosen
few into docs/demo/footage/photos/emulator/ with readable names. Watch frames are shown in a
round face on a dark background because the emulator's screenshot is the square frame buffer
of a round watch. Nothing in the picture is altered.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parents[2]
SRC = HERE / "docs/demo/footage/emulator"
OUT = HERE / "docs/demo/footage/photos/emulator"

WATCH = [
    ("watch-wearos-api34-01_pairing_screen", "watch-01-pair-this-watch"),
    ("watch-wearos-api34-06_after_pair", "watch-02-what-ira-asks-for"),
    ("watch-wearos-api34-07_home_help_button", "watch-03-home-all-well"),
    ("watch-wearos-api34-11_checkin", "watch-04-check-in-how-are-you"),
    ("watch-wearos-api34-09_reminder", "watch-05-medication-reminder"),
    ("watch-wearos-api34-13_fall", "watch-06-fall-check-countdown"),
    ("watch-wearos-sim-10_fall_doubt", "watch-07-fall-doubt-im-ok-or-help"),
    ("watch-wearos-sim-16_fall_voice_ok", "watch-08-fall-answered-by-voice"),
    ("watch-wearos-api34-14_fall_alert", "watch-09-help-request-received"),
    ("watch-wearos-api34-17_responder", "watch-10-sravani-is-on-the-way"),
    ("watch-wearos-api34-18_responder_arrived", "watch-11-sravani-has-arrived"),
    ("watch-wearos-api34-19_help_closed", "watch-12-this-is-now-resolved"),
    ("watch-wearos-api34-20_offline_offline", "watch-13-offline-saving-for-later"),
    ("watch-wearos-api34-28_visit_expected", "watch-14-visit-expected"),
    ("watch-wearos-api34-29_visit_here", "watch-15-uday-is-here"),
    ("watch-wearos-api34-36_unpair", "watch-16-unpair-asks-first"),
]
PHONE = [
    ("phone-android-api34_313-03_sign_in", "phone-01-sign-in"),
    ("phone-android-api34_313-04_family_home", "phone-02-family-home"),
    ("phone-android-api34_313-05_family_person_card", "phone-03-person-status"),
    ("phone-android-api34_313-06_person_record", "phone-04-person-record"),
    ("phone-android-api34_313-07_plan", "phone-05-care-plan"),
    ("phone-android-api34_313-08_help_banner", "phone-06-help-alert-on-my-way"),
    ("phone-android-api34_313-09_acknowledged", "phone-07-alert-acknowledged"),
    ("phone-android-api34_313-15_wearer_home", "phone-08-wearers-own-phone"),
    ("phone-android-api34_313-20_my_health", "phone-09-what-family-can-see"),
    ("phone-android-api34_313-21_carer_home", "phone-10-carer-home"),
    ("phone-android-api34_313-23_carer_buttons_done", "phone-11-settings"),
    ("phone-android-api34_313-27_wearer_press_talk-aloud", "phone-12-sharing-and-privacy"),
    ("phone-android-api34_313-10_appearance_after_restart", "phone-13-appearance-dark"),
]


def find(stem: str) -> Path:
    hits = sorted(SRC.glob(stem + "*.png"))
    if not hits:
        raise SystemExit(f"no still for {stem}")
    return hits[0]


def round_face(src: Path, dst: Path, size: int = 1080, bezel: int = 28) -> None:
    im = Image.open(src).convert("RGB")
    face = size - 2 * bezel - 80
    im = im.resize((face, face), Image.LANCZOS)
    mask = Image.new("L", (face, face), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, face - 1, face - 1), fill=255)
    out = Image.new("RGB", (size, size), (14, 16, 20))
    d = ImageDraw.Draw(out)
    c = size // 2
    r = face // 2 + bezel
    d.ellipse((c - r, c - r, c + r, c + r), fill=(42, 44, 50))
    d.ellipse((c - r + 6, c - r + 6, c + r - 6, c + r - 6), fill=(8, 8, 10))
    out.paste(im, (c - face // 2, c - face // 2), mask)
    out.save(dst, optimize=True)


def phone_frame(src: Path, dst: Path, pad: int = 36) -> None:
    im = Image.open(src).convert("RGB")
    im = im.resize((im.width // 2, im.height // 2), Image.LANCZOS)
    w, h = im.size
    out = Image.new("RGB", (w + 2 * pad, h + 2 * pad), (14, 16, 20))
    d = ImageDraw.Draw(out)
    d.rounded_rectangle((pad // 2, pad // 2, w + pad + pad // 2 - 1, h + pad + pad // 2 - 1), radius=56, fill=(42, 44, 50))
    d.rounded_rectangle((pad // 2 + 5, pad // 2 + 5, w + pad + pad // 2 - 6, h + pad + pad // 2 - 6), radius=52, fill=(8, 8, 10))
    corner = Image.new("L", (w, h), 0)
    ImageDraw.Draw(corner).rounded_rectangle((0, 0, w - 1, h - 1), radius=40, fill=255)
    out.paste(im, (pad, pad), corner)
    out.save(dst, optimize=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    for stem, name in WATCH:
        round_face(find(stem), OUT / f"{name}.png")
    for stem, name in PHONE:
        phone_frame(find(stem), OUT / f"{name}.png")
    print(f"{len(WATCH)} watch and {len(PHONE)} phone photographs in {OUT}")


if __name__ == "__main__":
    main()
