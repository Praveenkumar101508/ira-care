"""Speech to text on the care server for a watch with no recogniser of its own (D-146).

The recogniser is stood in for by a fake except in the last tests, which run the real pinned
model when it is cached on this machine and are skipped otherwise. Every clip is made here, in
the test run: silence and a tone from numpy, and spoken words from IRA's own voice (Kokoro,
D-141) when its files are present. No third-party recording and no committed audio
(`.wav` is refused by scripts/ci/check_staged_files.py)."""
from __future__ import annotations

import inspect
import io
import json
import logging
import os
import wave
from pathlib import Path

import numpy as np
import pytest

for _k in ("IRA_SECRET_KEY", "IRA_ADMIN_PASSWORD", "POSTGRES_PASSWORD", "REDIS_PASSWORD", "VLLM_API_KEY"):
    os.environ.setdefault(_k, "test-placeholder")

from care import checkins as rules  # noqa: E402
from care import listen  # noqa: E402

pytest.importorskip("slowapi")

from fastapi.testclient import TestClient  # noqa: E402

from api.middleware.workspace import require_workspace_principal  # noqa: E402
from app.middleware import limiter  # noqa: E402
from care import checkin_cycle, routes, talk  # noqa: E402
from tests.conftest import make_workspace_principal  # noqa: E402

LISTEN = "/api/v1/care/devices/me/listen"
ANSWER = "/api/v1/care/devices/me/checkins/{id}/answer"
CHECKIN = "11111111-2222-4333-8444-555555555555"


def wav(seconds: float, rate: int = 16_000, tone_hz: float | None = None, channels: int = 1) -> bytes:
    """A PCM WAV made here: silence, or a sine tone."""
    n = int(seconds * rate)
    if tone_hz:
        t = np.arange(n) / rate
        pcm = (0.3 * np.sin(2 * np.pi * tone_hz * t) * 32767).astype(np.int16)
    else:
        pcm = np.zeros(n, dtype=np.int16)
    if channels == 2:
        pcm = np.repeat(pcm, 2)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


MP3 = b"ID3\x04\x00\x00\x00\x00\x00\x00" + bytes(200)


# ── the module ───────────────────────────────────────────────────────────────────────────────

def test_the_route_is_off_unless_the_operator_switches_it_on(monkeypatch):
    monkeypatch.delenv(listen.ENV, raising=False)
    monkeypatch.setattr(listen, "engine_installed", lambda: True)
    assert listen.available() is False
    monkeypatch.setenv(listen.ENV, "1")
    assert listen.available() is True
    monkeypatch.setattr(listen, "engine_installed", lambda: False)
    assert listen.available() is False, "switched on without the recogniser installed is still off"


def test_a_body_over_the_cap_is_refused_in_words_and_one_under_it_is_not():
    with pytest.raises(listen.TooBig) as exc:
        listen.check_size(listen.MAX_BYTES + 1)
    assert "1,000,000 bytes" in str(exc.value) and "15 s" in str(exc.value)
    listen.check_size(listen.MAX_BYTES)
    assert len(wav(15.0)) < listen.MAX_BYTES, "fifteen seconds of 16 kHz mono PCM fits under the cap"


def test_the_decoder_refuses_what_is_not_wav_and_what_runs_too_long(monkeypatch):
    """The real decoder (voice/audio_decode.py), with the model stood in for."""
    from voice import whisper_model
    monkeypatch.setattr(whisper_model, "_load_model", lambda *a, **k: object())
    monkeypatch.setattr(whisper_model, "_transcribe_sync", lambda audio, model, language: ("hello", "en", 0.9))
    with pytest.raises(listen.NotWav) as exc:
        listen._recognise(MP3)
    assert str(exc.value) == "It is an MP3 file. Send 16 kHz mono 16-bit PCM WAV."
    with pytest.raises(listen.TooLong) as exc:
        listen._recognise(wav(15.5))
    assert "about 16 s" in str(exc.value) and "Send up to 15 s." in str(exc.value)
    heard = listen._recognise(wav(15.0))
    assert heard == listen.Heard("hello", "en", 15.0)
    heard = listen._recognise(wav(2.0, rate=24_000, channels=2))
    assert heard.duration_s == 2.0, "a 24 kHz stereo WAV is resampled to 16 kHz mono, not refused"


def test_what_is_heard_has_the_three_fields_and_no_confidence():
    assert listen.Heard("yes", "en", 1.2).as_dict() == {"text": "yes", "language": "en", "duration_s": 1.2}


def test_the_module_never_writes_audio_anywhere_and_never_imports_the_full_servers_speech_module():
    src = inspect.getsource(listen)
    for word in ("open(", ".write(", "Path(", "INSERT", "requests.", "httpx", "urllib"):
        assert word not in src, f"{word} in care/listen.py"
    # voice.stt reaches the `reasoning` package, which the care image leaves out (.dockerignore,
    # tests/readiness/test_api_image_scope.py); the shared model module is what the care server imports.
    assert "from voice.stt" not in src and "import voice.stt" not in src
    assert "from voice.whisper_model import" in src


def test_the_checkpoint_is_the_measured_one_unless_the_operator_names_another(monkeypatch):
    monkeypatch.delenv("WHISPER_MODEL", raising=False)
    assert listen.model_name() == "small"
    monkeypatch.setenv("WHISPER_MODEL", "base")
    assert listen.model_name() == "base"


# ── the route ────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("IRA_CARE_ALLOWED_ORIGINS", "")
    monkeypatch.setenv(listen.ENV, "1")
    monkeypatch.setattr(listen, "engine_installed", lambda: True)
    limiter.reset()
    from care.server import create_care_app
    app = create_care_app()
    app.dependency_overrides[routes.require_device] = lambda: (make_workspace_principal(role="member"), {"person_id": "p"})
    app.dependency_overrides[require_workspace_principal] = lambda: make_workspace_principal(role="member")
    yield TestClient(app)
    limiter.reset()


class FakeRecogniser:
    """Stands in for the model: what it 'hears' is set by the test. Records what it was given."""

    def __init__(self, text: str = "Yes, I took them."):
        self.text = text
        self.blobs: list[bytes] = []

    def __call__(self, blob: bytes) -> listen.Heard:
        self.blobs.append(blob)
        from voice.audio_decode import AudioTooLong, UnsupportedAudio, decode_to_16k_mono
        try:
            audio = decode_to_16k_mono(blob, listen.MAX_SECONDS)
        except UnsupportedAudio as exc:          # the real decoder's refusals, translated as _recognise does
            raise listen.NotWav(exc.kind) from None
        except AudioTooLong as exc:
            raise listen.TooLong(exc.seconds, exc.limit) from None
        return listen.Heard(self.text, "en", round(len(audio) / 16_000, 1))


@pytest.fixture
def recogniser(monkeypatch):
    fake = FakeRecogniser()
    monkeypatch.setattr(listen, "_recognise", fake)
    return fake


@pytest.fixture
def answers(monkeypatch):
    """`record_answer` stood in for: the route's call is what is checked, the database is not here."""
    calls = []

    async def record_answer(principal, device, checkin_id, text, *, via="voice", now=None, choice=None):
        calls.append({"checkin_id": str(checkin_id), "text": text, "via": via, "choice": choice})
        return {"id": str(checkin_id), "status": "answered", "answer_text": text}
    monkeypatch.setattr(checkin_cycle, "record_answer", record_answer)
    return calls


@pytest.fixture
def no_replay(monkeypatch):
    from care import sos

    async def replay(principal, device, key):
        return None

    async def remember(principal, device, key, kind, status, payload):
        return None
    monkeypatch.setattr(sos, "replay", replay)
    monkeypatch.setattr(sos, "remember", remember)


def test_the_route_needs_the_device_token():
    r = next(r for r in routes.router.routes if getattr(r, "path", "") == "/care/devices/me/listen")
    assert routes.require_device in {d.call for d in r.dependant.dependencies}
    assert "POST" in r.methods


def test_without_the_recogniser_the_route_says_so_in_words(client, monkeypatch, recogniser):
    monkeypatch.delenv(listen.ENV)
    r = client.post(LISTEN, content=wav(1.0), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 503
    assert r.json()["detail"] == listen.LISTEN_OFF
    assert recogniser.blobs == [], "nothing was recognised"
    monkeypatch.setenv(listen.ENV, "1")
    assert client.post(LISTEN, content=wav(1.0), headers={"Content-Type": "audio/wav"}).status_code == 200


def test_the_words_come_back_with_language_and_duration_and_nothing_else(client, recogniser):
    r = client.post(LISTEN, content=wav(2.5), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 200, r.text
    assert r.json() == {"text": "Yes, I took them.", "language": "en", "duration_s": 2.5}


def test_a_recording_over_fifteen_seconds_or_a_body_over_the_cap_is_refused(client, recogniser):
    r = client.post(LISTEN, content=wav(16.0), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 413 and "Send up to 15 s." in r.json()["detail"]
    r = client.post(LISTEN, content=bytes(listen.MAX_BYTES + 1), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 413 and "1,000,000 bytes" in r.json()["detail"]
    assert len(recogniser.blobs) == 1, "the length is read from the WAV header; the oversized body never reached the decoder"
    r = client.post(LISTEN, content=wav(15.0), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 200 and r.json()["duration_s"] == 15.0


def test_a_format_the_server_does_not_decode_is_refused_with_the_accepted_one_named(client, recogniser):
    r = client.post(LISTEN, content=MP3, headers={"Content-Type": "audio/mpeg"})
    assert r.status_code == 415
    assert r.json()["detail"] == "It is an MP3 file. Send 16 kHz mono 16-bit PCM WAV."
    r = client.post(LISTEN, content=b"", headers={"Content-Type": "audio/wav"})
    assert r.status_code == 415 and "empty" in r.json()["detail"]


def test_the_route_is_rate_limited_like_the_voice_route():
    assert routes.LISTEN_LIMIT == routes.VOICE_LIMIT == "60/minute"
    src = inspect.getsource(routes.device_listen)
    assert "request: Request" in src, "slowapi reads the address from the request"
    decorated = [ln.strip() for ln in inspect.getsource(routes).splitlines()]
    i = decorated.index('@router.post("/devices/me/listen")')
    assert decorated[i + 1] == "@limiter.limit(LISTEN_LIMIT)"


def test_the_audio_is_never_written_or_logged_and_the_words_are_not_logged_either(client, recogniser, caplog, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    before = {p for p in Path("/tmp").glob("*") if p.is_file()} if Path("/tmp").is_dir() else set()
    with caplog.at_level(logging.DEBUG, logger="ira"):
        r = client.post(LISTEN, content=wav(1.5, tone_hz=440), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 200
    assert list(tmp_path.iterdir()) == [], "nothing written next to the server"
    after = {p for p in Path("/tmp").glob("*") if p.is_file()} if Path("/tmp").is_dir() else set()
    assert after - before == set(), "nothing written to /tmp"
    logged = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "took them" not in logged and "RIFF" not in logged
    assert "listen: words, 1.5 s" in logged, "only the outcome and the length are logged"


def test_the_logging_check_itself_would_catch_words_in_a_log_line(caplog):
    """Negative control for the test above: the words in a log line are seen."""
    with caplog.at_level(logging.INFO, logger="ira.care.listen"):
        logging.getLogger("ira.care.listen").info("the person said: Yes, I took them.")
    assert "took them" in "\n".join(rec.getMessage() for rec in caplog.records)


# ── context=answer: the same rule as typed words ────────────────────────────────────────────

def test_a_spoken_yes_reaches_record_answer_exactly_as_typed_words_do(client, recogniser, answers, no_replay):
    r = client.post(f"{LISTEN}?context=answer&checkin_id={CHECKIN}", content=wav(2.0), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["text"] == "Yes, I took them." and body["answer"]["status"] == "answered"
    typed = client.post(ANSWER.format(id=CHECKIN), json={"text": "Yes, I took them.", "via": "voice"})
    assert typed.status_code == 200, typed.text
    assert len(answers) == 2
    assert answers[0] == answers[1], "the recording's words and the typed words take the same path with the same arguments"
    assert answers[0]["via"] == "voice" and answers[0]["choice"] is None


def test_silence_is_no_answer_and_never_a_yes(client, recogniser, answers, no_replay):
    recogniser.text = ""
    r = client.post(f"{LISTEN}?context=answer&checkin_id={CHECKIN}", content=wav(3.0), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 200, r.text
    assert r.json() == {"text": "", "language": "en", "duration_s": 3.0, "answer": None}
    assert answers == [], "the check-in was not touched: it stays open"


def test_context_answer_needs_a_checkin_id_and_an_unknown_one_is_404(client, recogniser, answers, no_replay, monkeypatch):
    r = client.post(f"{LISTEN}?context=answer", content=wav(1.0), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 422 and "checkin_id" in r.json()["detail"]
    assert answers == []

    async def gone(*a, **k):
        return None
    monkeypatch.setattr(checkin_cycle, "record_answer", gone)
    r = client.post(f"{LISTEN}?context=answer&checkin_id={CHECKIN}", content=wav(1.0), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 404


def test_the_words_the_recogniser_returns_are_read_by_the_same_rules_as_typed_words():
    """The rules themselves, on the words a recording might become. Only a clear yes is a dose
    taken; only a clear OK ends a help check; nothing and doubt are neither."""
    assert rules.summarise_answer("medication", "Yes, I took them.", subject="aspirin").dose == "yes"
    assert rules.summarise_answer("medication", "", subject="aspirin").dose != "yes"
    assert rules.summarise_answer("medication", "I think so, maybe", subject="aspirin").dose != "yes"
    assert rules.summarise_answer("medication", "Not yet", subject="aspirin").dose != "yes"
    assert rules.read_safety_answer("Yes, I'm fine") == "ok"
    assert rules.read_safety_answer("") == "unclear"
    assert rules.read_safety_answer("yes but I cannot get up") == "help"
    assert rules.read_safety_answer("I'm not sure") != "ok"


def test_a_bad_idempotency_key_is_refused_before_anything_is_recognised(client, recogniser, answers):
    r = client.post(f"{LISTEN}?context=answer&checkin_id={CHECKIN}", content=wav(1.0),
                    headers={"Content-Type": "audio/wav", "X-Idempotency-Key": "short"})
    assert r.status_code == 422
    assert answers == []


# ── context=talk: the same exchange as the Talk button ───────────────────────────────────────

@pytest.fixture
def exchanges(monkeypatch):
    calls = []

    async def exchange(principal, person_id, text, *, source, now=None):
        calls.append({"person_id": person_id, "text": text, "source": source})
        yield {"sentence": "Hello."}
        yield {"done": True, "action": None, "source": "rules", "needs_help": False}
    monkeypatch.setattr(talk, "exchange", exchange)
    return calls


def test_words_for_ira_are_heard_first_then_spoken_to_as_from_the_watch(client, recogniser, exchanges):
    recogniser.text = "What day is it?"
    r = client.post(f"{LISTEN}?context=talk", content=wav(2.0), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/x-ndjson")
    assert r.headers["cache-control"] == "no-store"
    lines = [json.loads(ln) for ln in r.text.splitlines() if ln.strip()]
    assert lines[0] == {"text": "What day is it?", "language": "en", "duration_s": 2.0}
    assert lines[1] == {"sentence": "Hello."} and lines[-1]["done"] is True
    assert exchanges == [{"person_id": "p", "text": "What day is it?", "source": "watch"}]


def test_nothing_heard_is_answered_in_words_and_ira_is_not_asked(client, recogniser, exchanges):
    recogniser.text = ""
    r = client.post(f"{LISTEN}?context=talk", content=wav(1.0), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 200
    lines = [json.loads(ln) for ln in r.text.splitlines() if ln.strip()]
    assert lines[0]["text"] == ""
    assert lines[1] == {"sentence": listen.NOTHING_HEARD}
    assert lines[2]["done"] is True and lines[2]["heard"] is False
    assert exchanges == []


def test_an_unknown_context_is_refused(client, recogniser):
    assert client.post(f"{LISTEN}?context=shout", content=wav(1.0), headers={"Content-Type": "audio/wav"}).status_code == 422


# ── the real recogniser, when it is on this machine ─────────────────────────────────────────

def _whisper_small_cached() -> bool:
    hub = Path(os.getenv("HF_HOME") or Path.home() / ".cache" / "huggingface") / "hub"
    return (hub / "models--Systran--faster-whisper-small").is_dir()


real_model = pytest.mark.skipif(
    not (_whisper_small_cached() and listen.engine_installed()),
    reason="the pinned faster-whisper small model is not cached on this machine")


@real_model
def test_the_real_recogniser_hears_nothing_in_silence_and_in_a_tone(monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("WHISPER_MODEL", "small")
    assert listen._recognise(wav(2.0)).text == ""
    assert listen._recognise(wav(2.0, tone_hz=440)).text == ""


@real_model
@pytest.mark.skipif(not os.getenv("IRA_CARE_VOICE_DIR"), reason="IRA's voice files are not here to make a spoken clip")
def test_the_real_recogniser_hears_a_spoken_yes_made_by_iras_own_voice(monkeypatch):
    """A clip made here by IRA's own voice (Kokoro, D-141), 24 kHz, resampled by the decoder."""
    from care import voice
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("WHISPER_MODEL", "small")
    v = voice.get_voice()
    assert v is not None
    clip = v.speak("Yes, I have taken them.", 1.0)
    heard = listen._recognise(clip)
    assert "yes" in heard.text.lower() and "taken" in heard.text.lower(), heard
    assert heard.language == "en" and 0.5 < heard.duration_s <= 15.0
    assert rules.summarise_answer("medication", heard.text, subject="aspirin").dose == "yes"
    clip = v.speak("I'm not sure, I might have forgotten.", 1.0)
    heard = listen._recognise(clip)
    assert rules.summarise_answer("medication", heard.text, subject="aspirin").dose != "yes", heard
