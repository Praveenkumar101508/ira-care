#!/usr/bin/env python3
"""What the API image's entry points can ever import, by a static over-approximation (round 12).

    python3 scripts/security/api_image_reach.py

The API image runs `care.server` (uvicorn), `care.worker` and `scripts.migrate` (deploy/entrypoint.sh).
Starting there, every import statement in every module is followed, those inside functions too, so
the set is larger than what runs, never smaller. A top-level entry of `supracloud-jarvis/ira` outside
it is never imported by the image and is left out of the image by `.dockerignore`. Data folders that
reachable code reads by path (`data/`) are not Python imports and are kept by name.
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IRA = ROOT / "supracloud-jarvis" / "ira"
ENTRY = ("care.server", "care.worker", "scripts.migrate")
#: Read by path from reachable code (memory/self_knowledge.py, config.py), so kept although never imported.
KEPT_DATA = ("data",)


def module_file(base: Path, name: str) -> Path | None:
    p = base.joinpath(*name.split("."))
    for f in (p.with_suffix(".py"), p / "__init__.py"):
        if f.is_file():
            return f
    return None


def reachable(base: Path = IRA, entry=ENTRY) -> set[str]:
    seen: set[str] = set()
    stack = list(entry)
    while stack:
        m = stack.pop()
        if m in seen:
            continue
        f = module_file(base, m)
        if f is None:
            continue
        seen.add(m)
        parts = m.split(".")
        stack += [".".join(parts[:i]) for i in range(1, len(parts))]
        pkg = parts if f.name == "__init__.py" else parts[:-1]
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Import):
                stack += [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                b = ".".join((pkg[:len(pkg) - (n.level - 1)] if n.level else []) + ([n.module] if n.module else []))
                stack.append(b)
                stack += [f"{b}.{a.name}" for a in n.names]
    return seen


def top_level(base: Path = IRA) -> list[str]:
    return sorted(p.name for p in base.iterdir()
                  if (p.is_dir() and (p / "__init__.py").is_file()) or (p.suffix == ".py" and p.is_file()))


def unreachable(base: Path = IRA, entry=ENTRY) -> list[str]:
    tops = {m.split(".")[0] for m in reachable(base, entry)}
    return [t for t in top_level(base) if t.removesuffix(".py") not in tops and t not in KEPT_DATA]


def main() -> int:
    print(json.dumps({"entry": ENTRY, "reachable_modules": len(reachable()), "unreachable_top_level": unreachable()}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
