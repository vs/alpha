"""Waivers: Claude's reason that a source change needs no test (a test
waiver) or no doc change (a doc waiver) (alpha's spec, R20 (stop-checks)).

The Stop check asks for a test with every source change, and for the mapped
docs with every change to a documented path. A rename, a constant or wiring
needs no test; an internal change needs no doc update. Claude says why here,
and the waiver holds while the file keeps the content it had when waived,
until that content is on main. The principles-reviewer checks each reason.

Usage, from the project root: waiver.py [--docs] "<why>" <path> ...
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).parent))
import _common

WAIVERS = "waivers.json"
GIT_TIMEOUT = 30
USAGE = (
    'Run it as: python3 .claude/alpha/hooks/waiver.py [--docs] "<why>" <path> '
    "..., from the root of an alpha project (--docs: no doc change needed)."
)


def _path(root: Path) -> Path:
    return _common.state_path(root, WAIVERS)


def _blob(root: Path, rel: str) -> str:
    """The file's content as git names it; "deleted" when it's gone, and
    "unknown" when git can't say, which matches no waiver."""
    if not (root / rel).is_file():
        return "deleted"
    try:
        proc = subprocess.run(
            ["git", "hash-object", "--", rel],
            cwd=root,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=GIT_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return proc.stdout.strip() if proc.returncode == 0 else "unknown"


def _waivers(root: Path) -> list[dict[str, Any]]:
    try:
        data: object = json.loads(_path(root).read_text())
    except (OSError, ValueError):
        return []
    items = cast("list[object]", data) if isinstance(data, list) else []
    return [cast("dict[str, Any]", w) for w in items if isinstance(w, dict)]


def waive(root: Path, reason: str, paths: list[str], kind: str = "test") -> list[str]:
    """Record why these changes need no test (`kind` "test") or no doc change
    ("docs"); returns the paths that aren't in the project."""
    rels = [_common.rel_to_root(root, str(Path.cwd() / p)) for p in paths]
    outside = [p for p, rel in zip(paths, rels, strict=True) if rel is None]
    if outside:
        return outside
    kept = [
        w
        for w in _waivers(root)
        if (w.get("path") not in rels or w.get("kind", "test") != kind)
        and _blob(root, str(w.get("path"))) == w.get("blob")
    ]
    kept += [
        {"path": rel, "kind": kind, "reason": reason, "blob": _blob(root, rel)}
        for rel in rels
        if rel is not None
    ]
    _path(root).write_text(json.dumps(kept, indent=2))
    return []


def forget_merged(root: Path, main: dict[str, str]) -> None:
    """Drop the waivers whose content is main's (path → blob): their change
    is merged, and nothing reviews it again."""
    found = _waivers(root)
    kept = [
        w for w in found if main.get(str(w.get("path")), "deleted") != w.get("blob")
    ]
    if len(kept) < len(found):
        _path(root).write_text(json.dumps(kept, indent=2))


def waivers(root: Path, kind: str = "test") -> dict[str, str]:
    """Paths waived as needing no test (or, with `kind` "docs", no doc
    change), while their content is the waived one."""
    found: dict[str, str] = {}
    for w in _waivers(root):
        path, reason = w.get("path"), w.get("reason")
        if w.get("kind", "test") != kind:
            continue
        if isinstance(path, str) and isinstance(reason, str):
            if _blob(root, path) == w.get("blob"):
                found[path] = reason
    return found


def main() -> None:
    _common.check_python()
    root = _common.project_root({"cwd": os.getcwd()})
    args = sys.argv[1:]
    kind = "docs" if args[:1] == ["--docs"] else "test"
    args = args[1:] if kind == "docs" else args
    if len(args) < 2 or _common.checkout_of(root.resolve()) is None:
        print(USAGE, file=sys.stderr)
        sys.exit(1)
    if len(args[0].split()) < 2:
        print(
            'waiver.py: give the reason in a few words, e.g. "renames the field '
            'only", before the paths.',
            file=sys.stderr,
        )
        sys.exit(1)
    outside = waive(root, args[0], args[1:], kind)
    if outside:
        print(
            f"waiver.py: {', '.join(outside)} isn't in this project; name files "
            "from its root.",
            file=sys.stderr,
        )
        sys.exit(1)
    print("waiver recorded: the principles-reviewer checks the reason")


if __name__ == "__main__":
    main()
