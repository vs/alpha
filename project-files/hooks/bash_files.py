"""Record the files a shell command changes, for its session's Stop and its
subagent's SubagentStop: PreToolUse notes HEAD and the checkout's
uncommitted files, PostToolUse (or PostToolUseFailure) the files whose state
moved since, and those between the two HEADs when the command moved it.

shortcut: a file another session changes while the command runs counts as
this command's session's, since the checkout can't say who wrote it; upgrade
to a per-process file watch if parallel sessions' long commands make that
common."""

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


def main() -> None:
    _common.check_python()
    inp = _common.read_input()
    tool_use = inp.get("tool_use_id")
    agent = inp.get("agent_id")
    if (
        inp.get("tool_name") != "Bash"
        or not isinstance(tool_use, str)
        or not tool_use
        or not (_common.session_of(inp) or (isinstance(agent, str) and agent))
    ):
        sys.exit(0)
    root = _common.project_root(inp)
    principles = _common.load_principles(root)
    if principles is None:
        sys.exit(0)
    snapshot = _common.bash_snapshot_path(root, tool_use)
    head = stop_checks.head_sha(root)
    now = uncommitted(root, principles)
    if inp.get("hook_event_name") == "PreToolUse":
        snapshot.write_text(json.dumps({"head": head, "files": now}))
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
    if moved:
        _common.record_edit(root, inp, moved)
    sys.exit(0)


if __name__ == "__main__":
    main()
