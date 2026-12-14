"""An empty setting in deploy/.env.example must be empty, not a comment.

Docker Compose reads "NAME=    # text" in an env file as the value "# text". Found on 14 December 2026
with `docker compose config`: a copy of the example file sent the server comment text as the pilot
label, the heart-rate rule and its decision, the ops phone number, the on-call webhook and secret,
the build SHA and the payment provider. A line with a value and a comment ("NAME=value  # text")
is read correctly, so only empty values need their comment on a line of its own.
"""
from __future__ import annotations

import pathlib
import re

EXAMPLE = pathlib.Path(__file__).resolve().parents[4] / "deploy" / ".env.example"


def test_no_empty_setting_carries_an_inline_comment():
    bad = [
        f"{n}: {line.strip()}"
        for n, line in enumerate(EXAMPLE.read_text().splitlines(), 1)
        if re.match(r"^[A-Z][A-Z0-9_]*=[ \t]+#", line)
    ]
    assert not bad, "comment read as the value; put it on the line above:\n" + "\n".join(bad)
