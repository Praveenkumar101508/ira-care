"""IRA's own voice (D-141): words to sounds without GPL code, numbers and times in words, the
route's refusals in words, and the cache. The real model is not needed: a fake ONNX session stands
in, and the dictionaries are a few entries in misaki's own format."""
from __future__ import annotations

import io
import os
import wave
from pathlib import Path

import numpy as np
import pytest

for _k in ("IRA_SECRET_KEY", "IRA_ADMIN_PASSWORD", "POSTGRES_PASSWORD", "REDIS_PASSWORD", "VLLM_API_KEY"):
    os.environ.setdefault(_k, "test-placeholder")

from care import voice  # noqa: E402

GOLD = {"hello": "həlˈQ", "the": "ðə", "tablet": "tˈablɪt", "is": "ɪz", "on": "ɒn", "way": "wˈA",
        "coming": "kˈʌmɪŋ", "at": "at", "three": "θɹˈiː", "twenty": "twˈɛnti", "two": "tˈuː",
        "read": {"DEFAULT": "ɹˈiːd", "VBD": "ɹˈɛd"}, "X": "ˈɛks", "Q": "kjˈuː", "Z": "zˈɛd", "watch": "wˈɒʧ"}
SILVER = {"tablets": "tˈablɪts"}


def lex():
    return voice.Lexicon(GOLD, SILVER)


def test_numbers_and_times_are_said_in_words():
    assert voice.number_words(0) == "zero"
    assert voice.number_words(42) == "forty two"
    assert voice.number_words(3200) == "three thousand two hundred"
    assert voice.number_words(1005) == "one thousand and five"
    assert voice.normalise("Uday is coming at 15:22.") == "Uday is coming at three twenty two p m."
    assert voice.normalise("at 09:00") == "at nine o'clock a m"
    assert voice.normalise("at 18:05") == "at six oh five p m"
    assert voice.normalise("you walked 3,200 steps") == "you walked three thousand two hundred steps"
    assert voice.normalise("battery 23 %") == "battery twenty three percent"
    assert voice.normalise("it’s") == "it's"


def test_words_names_and_punctuation():
    ps, unknown = lex().phonemes("Hello, Sravani Perni is on the way.")
    assert ps == "həlˈQ, sɹˈɑːvəni pˈɛːni ɪz ɒn ðə wˈA."
    assert unknown == 0


def test_capitals_possessives_plurals_and_a_word_with_several_readings():
    lx = lex()
    assert lx.word("Hello") == "həlˈQ"            # misaki's rule: the capitalised form answers too
    assert lx.word("watch's") == "wˈɒʧz"
    assert lx.word("tablets") == "tˈablɪts"         # silver dictionary
    assert lx.word("read") == "ɹˈiːd"               # DEFAULT reading


def test_an_unknown_word_is_spelt_and_counted_never_dropped_silently():
    ps, unknown = lex().phonemes("hello xqz")
    assert unknown == 1
    assert ps == "həlˈQ ˈɛkskjˈuːzˈɛd"


def test_the_module_runs_no_gpl_code():
    """eSpeak NG and phonemizer are GPL-3.0, num2words LGPL; misaki[en] and kokoro-onnx pull them in."""
    import ast
    tree = ast.parse(Path(voice.__file__).read_text(encoding="utf-8"))
    imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not imported & {"phonemizer", "espeakng_loader", "num2words", "spacy", "misaki", "kokoro_onnx", "kokoro"}, imported
    assert imported <= {"__future__", "io", "json", "logging", "os", "re", "threading", "time", "wave", "collections",
                        "pathlib", "numpy", "onnxruntime"}, imported


class FakeSession:
    def __init__(self):
        self.calls = []

    def run(self, _outputs, feeds):
        self.calls.append(feeds)
        n = int(feeds["input_ids"].shape[1])
        return [np.full((1, 2400 * n), 0.25, dtype=np.float32)]


def fake_voice(tmp_path):
    v = voice.Voice(tmp_path, session=FakeSession(), lexicon=lex())
    v._vocab = {c: i + 1 for i, c in enumerate(sorted(set("".join(x for x in GOLD.values() if isinstance(x, str)) + " .,?")))}
    v._styles = np.zeros((511, 1, 256), dtype=np.float32)
    return v


def test_a_line_comes_back_as_24_khz_wav_and_a_repeat_from_the_cache(tmp_path):
    v = fake_voice(tmp_path)
    audio = v.speak("Hello, the tablet.", 1.0)
    with wave.open(io.BytesIO(audio)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (24_000, 1, 2)
        assert w.getnframes() > 0
    assert v.speak("  Hello,   the tablet. ", 1.0) == audio
    assert len(v._session.calls) == 1, "the repeat came from the cache"
    feeds = v._session.calls[0]
    assert feeds["input_ids"][0, 0] == 0 and feeds["input_ids"][0, -1] == 0
    assert float(feeds["speed"][0]) == 1.0


def test_speed_is_kept_within_bounds_and_long_or_empty_lines_are_refused(tmp_path):
    v = fake_voice(tmp_path)
    v.speak("hello", 5.0)
    assert float(v._session.calls[-1]["speed"][0]) == pytest.approx(1.3)
    with pytest.raises(ValueError):
        v.speak("   ")
    with pytest.raises(ValueError):
        v.speak("x" * (voice.MAX_CHARS + 1))


def test_warming_never_waits_for_a_line_being_spoken(tmp_path):
    v = fake_voice(tmp_path)
    v._lock.acquire()
    try:
        assert v.warm(["hello"], speeds=(1.0,)) == 0
    finally:
        v._lock.release()
    assert v.warm(["hello"], speeds=(1.0,)) == 1


def test_no_voice_without_every_file(tmp_path, monkeypatch):
    monkeypatch.delenv("IRA_CARE_VOICE_DIR", raising=False)
    assert voice.get_voice() is None
    monkeypatch.setenv("IRA_CARE_VOICE_DIR", str(tmp_path))
    (tmp_path / "model.onnx").write_bytes(b"x")
    assert voice.get_voice() is None, "a directory missing files is not a voice"


# ── the routes ───────────────────────────────────────────────────────────────────────────────

pytest.importorskip("slowapi")

from fastapi.testclient import TestClient  # noqa: E402

from api.middleware.workspace import require_workspace_principal  # noqa: E402
from app.middleware import limiter  # noqa: E402
from care import routes  # noqa: E402
from tests.conftest import make_workspace_principal  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("IRA_CARE_ALLOWED_ORIGINS", "")
    limiter.reset()
    from care.server import create_care_app
    app = create_care_app()
    app.dependency_overrides[routes.require_device] = lambda: (make_workspace_principal(role="member"), {"person_id": "p"})
    app.dependency_overrides[require_workspace_principal] = lambda: make_workspace_principal(role="member")
    yield TestClient(app)
    limiter.reset()


@pytest.mark.parametrize("path", ["/api/v1/care/devices/me/speech", "/api/v1/care/speech"])
def test_without_the_voice_files_the_route_says_so_in_words(client, monkeypatch, path):
    monkeypatch.setattr(voice, "get_voice", lambda: None)
    r = client.post(path, json={"text": "I'm listening."})
    assert r.status_code == 503
    assert "own voice" in r.json()["detail"]


@pytest.mark.parametrize("path", ["/api/v1/care/devices/me/speech", "/api/v1/care/speech"])
def test_the_line_comes_back_as_audio_and_is_never_cached_on_the_way(client, monkeypatch, tmp_path, path):
    v = fake_voice(tmp_path)
    monkeypatch.setattr(voice, "get_voice", lambda: v)
    r = client.post(path, json={"text": "Hello, the tablet.", "speed": 0.89})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "audio/wav"
    assert r.headers["cache-control"] == "no-store"
    assert r.content[:4] == b"RIFF"


def test_a_line_too_long_or_a_speed_out_of_range_is_refused(client, monkeypatch, tmp_path):
    monkeypatch.setattr(voice, "get_voice", lambda: fake_voice(tmp_path))
    assert client.post("/api/v1/care/devices/me/speech", json={"text": "x" * 401}).status_code == 422
    assert client.post("/api/v1/care/devices/me/speech", json={"text": "hi", "speed": 3}).status_code == 422


def test_the_watch_route_needs_the_device_token():
    r = next(r for r in routes.router.routes if getattr(r, "path", "") == "/care/devices/me/speech")
    assert routes.require_device in {d.call for d in r.dependant.dependencies}
