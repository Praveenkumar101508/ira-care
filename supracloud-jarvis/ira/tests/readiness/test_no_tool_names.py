"""No AI tool's name is anywhere in the repository (CONTRIBUTING.md).

Commit messages, branch and pull request names, file and folder names and file
contents describe the work only. A folder named after the development tool was
tracked for a week (its settings file blanked the tool's footers); the owner
asked for it to go, and this ratchet keeps any such name from coming back.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
# The words are assembled, not spelt, so this file passes its own check.
_WORDS = ["edualc"[::-1], "ciporhtna"[::-1]]
NAMES = re.compile("|".join(_WORDS), re.I)
# A dataset sentence, not a tool: a Montreal sports centre named in a Common Voice transcript.
ALLOWED_LINES = {"docs/ai/speech/results_common_voice.json": re.compile(_WORDS[0] + r"[- ]?(Robillard|Brouillard)", re.I)}
SELF = "supracloud-jarvis/ira/tests/readiness/test_no_tool_names.py"
TEXT_SUFFIXES = {".md", ".py", ".yml", ".yaml", ".json", ".ts", ".tsx", ".kt", ".kts", ".c", ".h", ".txt",
                 ".toml", ".sh", ".gradle", ".cfg", ".ini", ".html", ".css", ".js", ".mjs", ".sql", ".env", ".example"}


def _tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True)
    return [line for line in out.stdout.splitlines() if line.strip()]


def test_no_tool_name_in_a_tracked_path():
    bad = [p for p in _tracked() if NAMES.search(p)]
    assert bad == [], bad


def test_no_tool_name_in_tracked_text():
    bad = []
    for rel in _tracked():
        if rel == SELF:
            continue
        path = ROOT / rel
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in ("Dockerfile", "Makefile", ".gitignore"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        allowed = ALLOWED_LINES.get(rel)
        for n, line in enumerate(text.splitlines(), 1):
            if NAMES.search(line) and not (allowed and allowed.search(line)):
                bad.append(f"{rel}:{n}: {line.strip()[:100]}")
    assert bad == [], "\n".join(bad)
