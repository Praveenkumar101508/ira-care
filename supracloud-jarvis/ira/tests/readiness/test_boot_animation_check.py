"""E2.f: the emulator check's matcher (scripts/emulator/boot_animation_check.py) tells IRA's boot
animation from a black, grey or white screen, and finds it when it is drawn centred on a phone
screen, even a pixel off. The frames are about 90 % black, so a whole-frame difference would let a
black screen pass; the matcher compares only the mark's bright pixels."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

PIL = pytest.importorskip("PIL.Image")
ROOT = Path(__file__).resolve().parents[4]


def _check():
    spec = importlib.util.spec_from_file_location("boot_animation_check", ROOT / "scripts/emulator/boot_animation_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def refs(tmp_path_factory):
    out = tmp_path_factory.mktemp("ba") / "bootanimation.zip"
    subprocess.run([sys.executable, str(ROOT / "os/scripts/make_bootanimation.py"), str(out)], check=True)
    return _check().frames(out)


def _screen(fill=(0, 0, 0), frame=None, shift=0):
    img = PIL.new("RGB", (1080, 2400), fill)
    if frame is not None:
        img.paste(frame, ((1080 - 454) // 2 + shift, (2400 - 454) // 2 + shift))
    return img


def test_the_animation_drawn_centred_matches(refs):
    b = _check()
    for _, frame in refs[::10]:
        assert b.best_match(_screen(frame=frame), refs)[1] <= b.MATCH_MAD
        assert b.best_match(_screen(frame=frame, shift=1), refs)[1] <= b.MATCH_MAD


@pytest.mark.parametrize("fill", [(0, 0, 0), (120, 120, 120), (255, 255, 255), (30, 60, 90)])
def test_negative_control_a_plain_screen_never_matches(refs, fill):
    b = _check()
    assert b.best_match(_screen(fill), refs)[1] > b.MATCH_MAD


def test_all_black_fade_in_frames_are_not_references(refs):
    b = _check()
    assert refs and all(b.lit_mask(frame).sum() > 1000 for _, frame in refs)
