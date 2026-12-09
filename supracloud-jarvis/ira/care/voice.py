"""IRA's own voice for the watch and the family app: Kokoro-82M, British English (Task E, D-141).

The watch's and phone's platform voices sound robotic to the owner. This speaks IRA's lines with
Kokoro-82M (weights Apache 2.0, D-109) through ONNX Runtime (MIT), which the API image already has.

No GPL code. The usual Kokoro runtimes turn words into sounds with eSpeak NG and `phonemizer`
(both GPL-3.0); `kokoro-onnx` and `misaki[en]` require them, and the licence policy
(docs/security/LICENCES.md) refuses GPL in the API image. Here words are looked up in misaki's
British English dictionaries (`gb_gold.json`, `gb_silver.json`, Apache 2.0), numbers and times are
written out by this module, the team's names are in [NAMES], and any other unknown word is spelt
letter by letter. Nothing else is imported.

Files (never committed; fetched and checked by `scripts/voice/fetch_voice.py`, D-141) live in the
directory named by `IRA_CARE_VOICE_DIR`. Without them the voice is simply not available: the route
answers 503 in words and the watch and phone keep their own voices. Nothing breaks.

Privacy: the text is IRA's own line, which the device already holds. It is never logged; only its
length, the time taken and the number of unknown words are.
"""
from __future__ import annotations

import io
import json
import logging
import os
import re
import threading
import time
import wave
from collections import OrderedDict
from pathlib import Path

logger = logging.getLogger("ira.care.voice")

#: The longest line the route will speak. IRA's sentences are short; a reply is sent sentence by sentence.
MAX_CHARS = 400
#: Kokoro's sample rate.
SAMPLE_RATE = 24_000
#: The British voice IRA uses (Kokoro's `bf_emma`).
VOICE_NAME = "bf_emma"
#: Lines already spoken are kept, so "I'm listening." and the like come back at once.
CACHE_SIZE = 256
#: The watch's fixed lines (watch/.../voice/TalkWords.kt, service/CareForegroundService.kt), spoken ahead of
#: time at the normal pace (1.0) and the slow one (0.89) so they come back at once. Help and fall lines are
#: not here: the watch always says those in its own voice, with no network in the way.
WARM_LINES = (
    "I'm listening.",
    "I didn't catch that. Press Talk and try again.",
    "Thank you. There is nothing to answer right now.",
    "Thank you. Help is still coming; your carer will close it when they reach you.",
    "Good. I will leave you be.",
    "I can't reach anyone right now. I'll keep trying.",
    "Something went wrong. Let's try again later.",
    "The microphone is busy. Press Talk and try again in a moment.",
    "Speech recognition stopped. Press Talk and try again.",
    "I couldn't reach speech recognition. Press Talk and try again.",
)
#: The files the voice directory must hold.
FILES = ("model.onnx", "tokenizer.json", f"{VOICE_NAME}.bin", "gb_gold.json", "gb_silver.json")

#: Names the dictionaries do not hold, in Kokoro's phoneme alphabet (misaki's British set).
NAMES = {
    "Praveen": "pɹəvˈiːn",
    "Kamineti": "kˌɑːmɪnˈeɪti",
    "Sravani": "sɹˈɑːvəni",
    "Perni": "pˈɛːni",
    "Uday": "ˈuːdA",
    "IRA": "ˈIɹə",
}

_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
         "sixteen seventeen eighteen nineteen").split()
_TENS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
_PUNCT = ".,!?;:—…"


def number_words(n: int) -> str:
    """A whole number in British English words ("three thousand two hundred")."""
    if n < 0:
        return "minus " + number_words(-n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else " " + _ONES[n % 10])
    if n < 1000:
        return _ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " and " + number_words(n % 100))
    if n < 1_000_000:
        rest = n % 1000
        joiner = " and " if 0 < rest < 100 else " "
        return number_words(n // 1000) + " thousand" + ("" if rest == 0 else joiner + number_words(rest))
    return " ".join(_ONES[int(c)] for c in str(n))


def _clock(m: re.Match) -> str:
    h, mi = int(m.group(1)), int(m.group(2))
    if h > 23 or mi > 59:
        return m.group(0)
    hour = number_words(h % 12 or 12)
    minutes = "o'clock" if mi == 0 else ("oh " + number_words(mi) if mi < 10 else number_words(mi))
    return f"{hour} {minutes} {'p m' if h >= 12 else 'a m'}"


def normalise(text: str) -> str:
    """Times, percentages and numbers as words; curly apostrophes made straight."""
    text = text.replace("’", "'").replace(" ", " ")
    text = re.sub(r"\b(\d{1,2}):(\d{2})\b", _clock, text)
    text = re.sub(r"(\d[\d,]*)\s*%", lambda m: number_words(int(m.group(1).replace(",", ""))) + " percent", text)
    text = re.sub(r"\d{1,3}(?:,\d{3})+|\d+", lambda m: number_words(int(m.group(0).replace(",", ""))), text)
    return text


def _grow(d: dict) -> dict:
    """misaki's own rule: a lower-case entry also answers for its capitalised form, and back."""
    extra = {}
    for k, v in d.items():
        if len(k) < 2:
            continue
        if k == k.lower():
            if k != k.capitalize():
                extra[k.capitalize()] = v
        elif k == k.lower().capitalize():
            extra[k.lower()] = v
    return {**extra, **d}


class Lexicon:
    """British English words to phonemes, from the two dictionaries and [NAMES] only."""

    def __init__(self, gold: dict, silver: dict, names: dict | None = None):
        self.gold, self.silver = _grow(gold), _grow(silver)
        self.names = dict(NAMES if names is None else names)

    def _entry(self, word: str) -> str | None:
        for w in (word, word.lower(), word.capitalize()):
            if w in self.names:
                return self.names[w]
            v = self.gold.get(w)
            if v is None:
                v = self.silver.get(w)
            if v is not None:
                return v.get("DEFAULT") if isinstance(v, dict) else v
        return None

    def word(self, word: str) -> str | None:
        ps = self._entry(word)
        if ps is not None:
            return ps
        low = word.lower()
        if low.endswith("'s") and (stem := self._entry(word[:-2])):
            return stem + "z"
        if low.endswith("s") and len(low) > 3 and (stem := self._entry(word[:-1])):
            return stem + "z"
        return None

    def spell(self, word: str) -> str:
        """An unknown word, letter by letter, as the dictionary says each letter."""
        return "".join(p for c in word if c.isalpha() and (p := self.gold.get(c.upper())))

    def phonemes(self, text: str) -> tuple[str, int]:
        """The phoneme string for Kokoro, and how many words had to be spelt."""
        out: list[str] = []
        unknown = 0
        for tok in re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?|[" + _PUNCT + "]", normalise(text)):
            if tok in _PUNCT:
                if out:
                    out[-1] += tok
                continue
            ps = self.word(tok)
            if ps is None:
                unknown += 1
                ps = self.spell(tok)
            if ps:
                out.append(ps)
        return " ".join(out), unknown


def wav_bytes(samples, rate: int = SAMPLE_RATE) -> bytes:
    """Float samples in [-1, 1] as a 16-bit mono WAV."""
    import numpy as np
    pcm = (np.clip(np.asarray(samples, dtype=np.float32).reshape(-1), -1.0, 1.0) * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


class Voice:
    """Kokoro through ONNX Runtime. Loaded once, on first use; one synthesis at a time."""

    def __init__(self, directory: str | os.PathLike, session=None, lexicon: Lexicon | None = None):
        self.dir = Path(directory)
        self._session = session
        self._lexicon = lexicon
        self._vocab: dict | None = None
        self._styles = None
        self._lock = threading.Lock()
        self._cache: OrderedDict[tuple[str, float], bytes] = OrderedDict()

    def _load(self) -> None:
        import numpy as np
        if self._lexicon is None:
            self._lexicon = Lexicon(json.loads((self.dir / "gb_gold.json").read_text(encoding="utf-8")),
                                    json.loads((self.dir / "gb_silver.json").read_text(encoding="utf-8")))
        if self._vocab is None:
            self._vocab = json.loads((self.dir / "tokenizer.json").read_text(encoding="utf-8"))["model"]["vocab"]
        if self._styles is None:
            self._styles = np.fromfile(self.dir / f"{VOICE_NAME}.bin", dtype=np.float32).reshape(-1, 1, 256)
        if self._session is None:
            import onnxruntime as ort
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
            self._session = ort.InferenceSession(str(self.dir / "model.onnx"), opts, providers=["CPUExecutionProvider"])

    def warm(self, lines=None, speeds=(1.0, 0.89)) -> int:
        """Speak the fixed lines ahead of time, so they come back at once. Yields to any real request:
        a line is skipped while someone else is being spoken for. Returns how many were made."""
        made = 0
        for line in (WARM_LINES if lines is None else lines):
            for speed in speeds:
                if self.speak(line, speed, wait=False) is not None:
                    made += 1
        return made

    def speak(self, text: str, speed: float = 1.0, wait: bool = True) -> bytes | None:
        """IRA's line as a WAV. Raises ValueError for an empty or over-long line. With `wait=False`,
        returns None at once instead of waiting while another line is being spoken."""
        import numpy as np
        text = " ".join(text.split())
        if not text:
            raise ValueError("Nothing to say.")
        if len(text) > MAX_CHARS:
            raise ValueError(f"Too long to say at once: at most {MAX_CHARS} characters.")
        speed = round(min(1.3, max(0.7, float(speed))), 2)
        key = (text, speed)
        if not self._lock.acquire(blocking=wait):
            return None
        try:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
                logger.info("voice cache=hit chars=%d", len(text))
                return hit
            t0 = time.monotonic()
            self._load()
            ps, unknown = self._lexicon.phonemes(text)
            ids = [self._vocab[c] for c in ps if c in self._vocab][:510]
            style = self._styles[min(len(ids), len(self._styles) - 1)]
            audio = self._session.run(None, {
                "input_ids": np.array([[0, *ids, 0]], dtype=np.int64),
                "style": style,
                "speed": np.array([speed], dtype=np.float32),
            })[0]
            out = wav_bytes(audio)
            self._cache[key] = out
            if len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
            logger.info("voice cache=miss chars=%d unknown_words=%d synth_ms=%d", len(text), unknown,
                        int((time.monotonic() - t0) * 1000))
            return out
        finally:
            self._lock.release()


_voice: Voice | None = None
_voice_lock = threading.Lock()


def voice_dir() -> Path | None:
    """The configured directory, when it holds every file; otherwise None (the voice is off)."""
    d = os.getenv("IRA_CARE_VOICE_DIR", "").strip()
    if not d:
        return None
    p = Path(d)
    return p if all((p / f).is_file() for f in FILES) else None


def get_voice() -> Voice | None:
    """The process's one voice, or None when it is not set up here."""
    global _voice
    d = voice_dir()
    if d is None:
        return None
    with _voice_lock:
        if _voice is None or _voice.dir != d:
            _voice = Voice(d)
            threading.Thread(target=_warm_quietly, args=(_voice,), name="ira-voice-warm", daemon=True).start()
        return _voice


def _warm_quietly(v: Voice) -> None:
    try:
        logger.info("voice warmed lines=%d", v.warm())
    except Exception as e:  # noqa: BLE001 - warming is a nicety; a real request says what failed
        logger.warning("voice warm failed: %s", type(e).__name__)
