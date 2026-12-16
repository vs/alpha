"""Record the files a shell command changes, for its session's Stop and its
subagent's SubagentStop: PreToolUse notes HEAD, the checkout's uncommitted
files and what the other sessions have recorded; PostToolUse (or
PostToolUseFailure) records the files whose state moved since, and those
between the two HEADs when the command moved it, leaving out the files
another session recorded meanwhile.

shortcut: a file another session's shell command changes while this one runs,
both still running, counts as this session's too, since neither has recorded
it yet; upgrade to a per-process file watch if parallel shell commands in two
sessions make that common."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).parent))
import _common
import stop_checks

CLEAN = "clean"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def git_paths(root: Path, *args: str) -> list[str]:
    """The NUL-separated entries of a git command's -z output, so a path
    with a space or a quote comes through as it is."""
    try:
        proc = subprocess.run(
            ["git", *args, "-z"],
            cwd=root,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        )
    except OSError:
        return []
    return [e for e in proc.stdout.split("\0") if e] if proc.returncode == 0 else []


def uncommitted(root: Path, principles: dict[str, Any]) -> dict[str, object]:
    """Each uncommitted file the project could commit, by its size and
    modification time, or None when it was deleted."""
    entries = git_paths(
        root, "status", "--porcelain=v1", "--no-renames", "--untracked-files=no"
    )
    rels = [entry[3:] for entry in entries if len(entry) > 3]
    rels += stop_checks.untracked(root, principles)[0]
    found: dict[str, object] = {}
    for rel in rels:
        if stop_checks.is_state(rel):
            continue
        try:
            info = (root / rel).stat()
        except OSError:
            found[rel] = None
        else:
            found[rel] = [info.st_size, info.st_mtime_ns]
    return found


def committed_between(root: Path, before: object, after: str | None) -> list[str]:
    """The files that differ between the HEAD before the command and the one
    after: what it committed, or what a pull or a switch brought in."""
    if after is None or before == after:
        return []
    old = before if isinstance(before, str) else EMPTY_TREE
    return git_paths(root, "diff", "--name-only", "--no-renames", old, after)


def others_records(root: Path, session: str) -> dict[str, list[str]]:
    """What every other session in the checkout has recorded, by record."""
    own = _common.session_files_path(root, session).name if session else ""
    return {
        path.name: _common.recorded_files(path)
        for path in (root / _common.STATE_DIR).glob("session-files-*")
        if not path.name.endswith(".lock") and path.name != own
    }


def recorded_meanwhile(before: object, now: dict[str, list[str]]) -> set[str]:
    """The files the other sessions recorded since `before` was taken."""
    old = cast("dict[str, object]", before) if isinstance(before, dict) else {}
    found: set[str] = set()
    for name, files in now.items():
        earlier = old.get(name)
        known = cast("list[object]", earlier) if isinstance(earlier, list) else []
        found |= set(files) - set(known)
    return found


def main() -> None:
    _common.check_python()
    inp = _common.read_input()
    tool_use = inp.get("tool_use_id")
    agent = inp.get("agent_id")
    session = _common.session_of(inp)
    if (
        inp.get("tool_name") != "Bash"
        or not isinstance(tool_use, str)
        or not tool_use
        or not (session or (isinstance(agent, str) and agent))
    ):
        sys.exit(0)
    root = _common.project_root(inp)
    principles = _common.load_principles(root)
    if principles is None:
        sys.exit(0)
    snapshot = _common.bash_snapshot_path(root, tool_use)
    head = stop_checks.head_sha(root)
    now = uncommitted(root, principles)
    others = others_records(root, session)
    if inp.get("hook_event_name") == "PreToolUse":
        saved = {"head": head, "files": now, "others": others}
        snapshot.write_text(json.dumps(saved))
        sys.exit(0)
    try:
        data: object = json.loads(snapshot.read_text())
    except (OSError, ValueError):
        sys.exit(0)
    snapshot.unlink(missing_ok=True)
    saved = cast("dict[str, Any]", data) if isinstance(data, dict) else {}
    files: object = saved.get("files")
    before = cast("dict[str, object]", files) if isinstance(files, dict) else {}
    moved = [
        rel
        for rel in sorted({*before, *now})
        if before.get(rel, CLEAN) != now.get(rel, CLEAN)
    ]
    moved += committed_between(root, saved.get("head"), head)
    theirs = recorded_meanwhile(saved.get("others"), others)
    mine = [rel for rel in moved if rel not in theirs]
    if mine:
        _common.record_edit(root, inp, mine)
    sys.exit(0)


if __name__ == "__main__":
    main()
