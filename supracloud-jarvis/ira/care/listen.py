"""Speech to text for a watch that cannot recognise speech itself (D-146).

The Wear OS watch and the phone recognise speech with their platforms' own recognisers and send
IRA text. A microcontroller watch (docs/hardware/MCU_ROUTE.md) has no recogniser, so it sends a
short recording to `POST /devices/me/listen` and gets the words back. The server then treats those
words exactly as it treats text from the Wear OS watch: the same `talk.exchange`, the same
`checkin_cycle.record_answer`, the same rules (only a clear yes counts as a dose taken; only a clear
OK ends a help check; silence or unclear words are no answer, never a yes).

The recogniser is the one IRA already runs and has measured (faster-whisper `small`, pinned, CPU int8;
docs/ai/speech/RESULTS.md): the model-level code shared with `voice/stt.py` lives in
`voice/whisper_model.py`, and the WAV decoder is `voice/audio_decode.py`. `voice/stt.py` itself is not
imported: it reaches the full server's `reasoning` package, which the care image leaves out. Nothing
new is installed and no audio ever leaves this machine: the route refuses to exist unless the
recogniser is here.

Setting up: `IRA_CARE_LISTEN=1` on a care server whose image has faster-whisper and a reachable or
pre-fetched pinned model (`WHISPER_MODEL`, default `small`, the measured one; a name not pinned in
core/models/artefacts.py is refused, never fetched). Without it the route answers 503 in
words (`LISTEN_OFF`) and nothing else changes.

Privacy: the recording is held in memory while it is recognised and then dropped. It is never
written to disk, never stored in the database, never sent to another service, and never logged;
only its length in seconds and the outcome are logged. The words become a transcript under the
same consent as typed or watch-recognised words (docs/compliance/DPIA.md section 8).
"""
from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import asdict, dataclass

logger = logging.getLogger("ira.care.listen")

#: The longest recording accepted: a spoken answer or a line to IRA, not a conversation.
MAX_SECONDS = 15.0
#: The largest body accepted. 15 s of 16 kHz mono 16-bit PCM WAV is 480,044 bytes; this leaves room
#: for a 24 kHz or 32 kHz recording and refuses anything that could not be a short utterance.
MAX_BYTES = 1_000_000
#: What the route says when speech recognition is not set up on this server.
LISTEN_OFF = "Speech recognition is not set up on this server. The device cannot send recordings here."
#: What IRA says when the recording held no words (the same line the watch says itself).
NOTHING_HEARD = "I didn't catch that. Press Talk and try again."
#: The formats accepted, in words, for refusals.
ACCEPTED = "16 kHz mono 16-bit PCM WAV"
ENV = "IRA_CARE_LISTEN"

#: One recognition at a time: the model holds the CPUs for seconds, and the care server shares them
#: with everything else. The next recording waits its turn rather than running beside the first.
_SLOT = asyncio.Semaphore(1)


class TooLong(ValueError):
    """The recording runs past MAX_SECONDS."""

    def __init__(self, seconds: float | None, limit: float = MAX_SECONDS):
        self.seconds = seconds
        self.limit = limit
        about = f"The recording is about {seconds:.0f} s long. " if seconds is not None else ""
        super().__init__(f"{about}Send up to {limit:.0f} s.")


class TooBig(ValueError):
    """The body is over MAX_BYTES."""

    def __init__(self, size: int, limit: int = MAX_BYTES):
        self.size = size
        self.limit = limit
        super().__init__(f"The recording is {size:,} bytes; the limit is {limit:,} bytes "
                         f"({MAX_SECONDS:.0f} s of {ACCEPTED} is about 480 KB).")


class NotWav(ValueError):
    """The body is not WAV this server decodes. ``kind`` fits "It is …"."""

    def __init__(self, kind: str):
        self.kind = kind
        super().__init__(f"It is {kind}. Send {ACCEPTED}.")


class NotSetUp(RuntimeError):
    """The recogniser is not here (not installed, not enabled, or its model did not load)."""


@dataclass(frozen=True)
class Heard:
    """What the recogniser made of the recording. No confidence: the recogniser's language
    probability is not a confidence in the words, and nothing in IRA CARE uses it."""
    text: str
    language: str
    duration_s: float

    def as_dict(self) -> dict:
        return asdict(self)


def enabled() -> bool:
    """The operator switched the route on."""
    return (os.getenv(ENV) or "").strip().lower() in ("1", "true", "yes", "on")


def engine_installed() -> bool:
    """faster-whisper imported (through voice/whisper_engine.py, with no PyAV)."""
    try:
        from voice import whisper_model
    except Exception:  # noqa: BLE001 - a missing engine is "not set up", not an error
        return False
    return whisper_model.stt_engine_installed()


def model_name() -> str:
    """The checkpoint to load: `WHISPER_MODEL`, else `small` (the one measured in docs/ai/speech/RESULTS.md)."""
    from voice.whisper_model import DEFAULT_CPU_WHISPER
    return (os.getenv("WHISPER_MODEL") or "").strip() or DEFAULT_CPU_WHISPER


def available() -> bool:
    return enabled() and engine_installed()


def check_size(size: int) -> None:
    """Refuse a body over the cap before it is read. Called with the declared Content-Length
    first, then with the body's real length."""
    if size > MAX_BYTES:
        raise TooBig(size)


def _recognise(blob: bytes) -> Heard:
    """The recogniser itself, in the calling thread: the product decoder, then the shared model with
    the product's settings (the same two calls `voice.stt.transcribe_audio_bytes` makes). Raises
    NotWav, TooLong or NotSetUp."""
    from voice.audio_decode import AudioTooLong, UnsupportedAudio, decode_to_16k_mono
    from voice.whisper_model import STTUnavailable, _load_model, _transcribe_sync
    try:
        audio = decode_to_16k_mono(blob, MAX_SECONDS)
    except UnsupportedAudio as exc:
        raise NotWav(exc.kind) from None
    except AudioTooLong as exc:
        raise TooLong(exc.seconds, exc.limit) from None
    try:
        model = _load_model(model_name(), "cpu", "int8")
    except STTUnavailable as exc:
        raise NotSetUp(str(exc)) from None
    text, language, _confidence = _transcribe_sync(audio, model, None)
    return Heard((text or "").strip(), language or "", round(len(audio) / 16_000, 1))


async def hear(blob: bytes) -> Heard:
    """Turn one short WAV recording into words, one recording at a time, off the event loop.

    Raises TooBig, NotWav, TooLong (the caller's refusals), or NotSetUp (503). The recording is
    the ``blob`` the caller holds and nothing else: no copy is kept here.
    """
    check_size(len(blob))
    if not available():
        raise NotSetUp("speech recognition is not enabled or not installed")
    if not blob:
        raise NotWav("an empty file")
    from starlette.concurrency import run_in_threadpool
    async with _SLOT:
        try:
            heard = await run_in_threadpool(_recognise, blob)
        except (NotWav, TooLong) as exc:
            logger.info("listen: refused (%s)", type(exc).__name__)
            raise
    # Only the length and the outcome: never the words, never the audio.
    logger.info("listen: %s, %.1f s", "words" if heard.text else "nothing heard", heard.duration_s)
    return heard
