"""The faster-whisper model IRA runs, loaded once and shared (the model-level half of voice/stt.py).

Two callers transcribe with it: the full server's ``voice.stt`` (the HTTP transcribe route, the chat
upload and the LiveKit plugin) and the care server's ``care.listen`` (a watch with no recogniser of its
own, D-146). The care image ships neither LiveKit nor the ``reasoning`` package that ``voice.stt``
reaches for the hardware-profile default, so what both need lives here with no such imports: the
pinned checkpoints (MOD-02), the thread-safe cache, and the one ``transcribe`` call with the product's
decoding settings. ``voice.stt`` imports these names from here and keeps its interface unchanged.

faster-whisper is loaded through voice/whisper_engine.py, which puts IRA's own decoder
(voice/audio_decode.py) where faster-whisper expects PyAV's. PyAV is not installed: its wheels bundle
FFmpeg built with GPL encoders (docs/security/LICENCES.md).
"""
from __future__ import annotations

import logging
import os
import threading

import numpy as np

from core.runtime.vendor_telemetry import switch_off_vendor_telemetry
from voice.language import normalise_lang

# faster-whisper's voice-activity filter (vad_filter=True below) imports ONNX Runtime, which reports
# to Microsoft at import unless this switch is already set. main.py and worker/main.py set it first;
# this covers any other process that transcribes: the voice host, the care server, `python -m voice.stt`.
switch_off_vendor_telemetry()

try:
    from voice.whisper_engine import load_faster_whisper
    WhisperModel = load_faster_whisper().WhisperModel
except Exception:  # pragma: no cover - only where faster-whisper isn't installed
    WhisperModel = None

logger = logging.getLogger("ira.stt")

# VAD tuning — a larger min-silence waits longer before treating a pause as the end
# of speech, so accented / half-finished utterances aren't clipped mid-sentence.
_VAD_MIN_SILENCE_MS = int(os.getenv("WHISPER_VAD_MIN_SILENCE_MS", "700"))
_VAD_MIN_SPEECH_MS = int(os.getenv("WHISPER_VAD_MIN_SPEECH_MS", "200"))


class STTUnavailable(RuntimeError):
    """Local STT cannot run on this host: faster-whisper is not installed, the
    requested checkpoint is not pinned, or the model failed to load.

    A server-side condition, so the HTTP route answers 503. It used to surface
    as 422 "Could not decode or transcribe the audio" with retryable=false —
    telling the browser its recording was bad when the engine was missing.
    """


#: Every checkpoint ``WHISPER_MODEL`` may name, mapped to its pin in
#: ``core/models/artefacts.py``. Anything else is refused rather than fetched.
WHISPER_ARTEFACTS: dict[str, str] = {
    "base": "whisper_base",
    "small": "whisper_small",
    "distil-large-v3": "whisper_distil_large_v3",   # English-only
    "large-v3": "whisper_large_v3",                 # multilingual; slow on CPU
}

#: CPU default, and the lighter choice for weak machines. See voice/stt.py's
#: docstring for the measurements behind both.
DEFAULT_CPU_WHISPER = "small"
LOW_RESOURCE_WHISPER = "base"


def stt_engine_installed() -> bool:
    """True when faster-whisper imported, i.e. transcription can be attempted."""
    return WhisperModel is not None


def _whisper_source(name: str) -> tuple[str, str | None]:
    """``(repository or local path, revision)`` for a checkpoint name.

    A local directory (an air-gapped, pre-converted model) is loaded as-is: it
    is not fetched, so there is nothing to pin. Every other name must be pinned.
    """
    if os.path.isdir(name):
        return name, None
    key = WHISPER_ARTEFACTS.get(name)
    if key is None:
        raise STTUnavailable(
            f"WHISPER_MODEL={name!r} is not a pinned checkpoint. IRA loads only "
            f"{sorted(WHISPER_ARTEFACTS)} (or a local model directory); to add "
            f"one, pin it in core/models/artefacts.py and allowlist it (MOD-02).")
    from core.models.artefacts import UnpinnedArtefact, identifier_for, revision_for
    try:
        return identifier_for(key), revision_for(key)
    except UnpinnedArtefact as exc:
        raise STTUnavailable(str(exc)) from exc


# Fix #124: thread-safe Whisper model cache — same double-checked locking pattern
# as _load_kokoro in tts.py, preventing duplicate model loads on concurrent calls.
# Fix #129: model download errors are caught and re-raised with a descriptive
# message so operators know to check disk space and network connectivity rather
# than seeing a bare exception from the Hugging Face downloader.
_whisper_model: WhisperModel | None = None
_whisper_loaded: bool = False
_whisper_lock = threading.Lock()


def _load_model(model_size: str, device: str, compute_type: str) -> WhisperModel:
    """Load and cache the Whisper model (Fix #124: thread-safe, Fix #129: clear errors).

    Raises ``STTUnavailable`` (a RuntimeError) when faster-whisper is missing, the
    name is not pinned, or the load failed.
    """
    global _whisper_model, _whisper_loaded
    if WhisperModel is None:
        raise STTUnavailable("faster-whisper is not installed — pip install -r requirements.txt")
    if _whisper_loaded:             # Fast path
        if _whisper_model is None:
            raise STTUnavailable(
                f"Whisper {model_size} is unavailable — check startup logs for the download error."
            )
        return _whisper_model
    with _whisper_lock:
        if _whisper_loaded:         # Race guard
            if _whisper_model is None:
                raise STTUnavailable(
                    f"Whisper {model_size} is unavailable — check startup logs for the download error."
                )
            return _whisper_model
        # Refusing an unpinned name is a configuration error, not a load attempt:
        # raised before `_whisper_loaded` is set, so fixing the env and retrying
        # does not need a restart.
        source, revision = _whisper_source(model_size)
        logger.info(f"Loading Whisper {model_size} ({source}@{revision or 'local'}) "
                    f"on {device} ({compute_type})...")
        try:
            _whisper_model = WhisperModel(
                source, device=device, compute_type=compute_type, revision=revision)
            logger.info("Whisper model loaded.")
        except Exception as e:
            # Fix #129: surface download/init errors with actionable context so the
            # operator knows what to fix (disk space, network, CUDA availability).
            logger.error(
                f"Whisper {model_size} failed to load: {type(e).__name__}. "
                f"Ensure network access is available for the initial model download "
                f"and that the host has sufficient disk space (~3 GB for large-v3)."
            )
            _whisper_model = None
        finally:
            _whisper_loaded = True
        if _whisper_model is None:
            raise STTUnavailable(
                f"Whisper {model_size} is unavailable — see above error for details."
            )
        return _whisper_model


def _transcribe_sync(
    audio: np.ndarray,
    model: WhisperModel,
    language: str | None,
) -> tuple[str, str, float]:
    """
    Run Whisper transcription synchronously (called from thread pool).
    Returns: (transcript, detected_lang, confidence)
    """
    segments, info = model.transcribe(
        audio,
        language=language,           # None = auto-detect (multilingual)
        beam_size=5,
        vad_filter=True,             # Skip silent segments
        # Tuned so brief pauses / trailing-off don't clip the utterance mid-sentence.
        vad_parameters={
            "min_silence_duration_ms": _VAD_MIN_SILENCE_MS,
            "min_speech_duration_ms": _VAD_MIN_SPEECH_MS,
        },
        word_timestamps=False,
    )
    transcript = " ".join(seg.text.strip() for seg in segments).strip()
    detected_lang = normalise_lang(info.language)
    confidence = float(info.language_probability)
    return transcript, detected_lang, confidence

