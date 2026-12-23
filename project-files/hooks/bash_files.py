"""Record the files a shell command changes, for its session's Stop and its
subagent's SubagentStop: PreToolUse notes the time, HEAD and the checkout's
uncommitted files; PostToolUse (or PostToolUseFailure) records the files
whose state moved since, and those between the two HEADs when the command
moved it, leaving out the files another session recorded meanwhile.

shortcut: a file another session's shell command changes while this one runs,
both still running, counts as this session's too, since neither has recorded
it yet; upgrade to a per-process file watch if parallel shell commands in two
sessions make that common."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, NoReturn, cast

sys.path.insert(0, str(Path(__file__).parent))
import _common
import stop_checks

CLEAN = "clean"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def unrecorded(command: str) -> NoReturn:
    so = "Stop won't check the files this command changes"
    stop_checks.flag(f"alpha: {stop_checks.unlisted_problem(command, so)}")


def uncommitted(root: Path, principles: dict[str, Any]) -> dict[str, object]:
    """Each uncommitted file the project could commit, by its size and
    modification time, or None when it was deleted. Ends the hook, saying so,
    when git can't list them."""
    entries = stop_checks.git_paths(
        root, "status", "--porcelain=v1", "--no-renames", "--untracked-files=no"
    )
    if entries is None:
        unrecorded("git status")
    loose = stop_checks.untracked(root, principles)
    if loose is None:
        unrecorded(f"git {' '.join(stop_checks.UNTRACKED)}")
    rels = [entry[3:] for entry in entries if len(entry) > 3] + loose[0]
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


def committed_between(root: Path, before: str, after: str | None) -> list[str] | None:
    """The files that differ between the HEAD before the command and the one
    after: what it committed, or what a pull or a switch brought in; None when
    git can't list them."""
    if after is None or before == after:
        return []
    diff = ("diff", "--name-only", "--no-renames", before, after)
    return stop_checks.git_paths(root, *diff)


def others_since(root: Path, session: str, since: object) -> set[str]:
    """The files every other session in the checkout recorded at or after
    `since`, the command's start."""
    if not isinstance(since, int):
        return set()
    own = _common.session_files_path(root, session).name if session else ""
    found: set[str] = set()
    for path in (root / _common.STATE_DIR).glob("session-files-*"):
        if not path.name.endswith(".lock") and path.name != own:
            found |= _common.recorded_since(path, since)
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
    if _common.checkout_of(root.resolve()) is None:
        sys.exit(0)
    principles, _ = _common.guard_principles(root)
    snapshot = _common.bash_snapshot_path(root, tool_use)
    started = time.time_ns()
    head = stop_checks.head_sha(root)
    now = uncommitted(root, principles)
    if inp.get("hook_event_name") == "PreToolUse":
        saved = {"started": started, "head": head, "files": now}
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
    old = str(saved.get("head") or EMPTY_TREE)
    committed = committed_between(root, old, head)
    moved += committed or []
    theirs = others_since(root, session, saved.get("started"))
    mine = [rel for rel in moved if rel not in theirs]
    if mine:
        _common.record_edit(root, inp, mine)
    if committed is None:
        unrecorded(f"git diff --name-only {old} {head}")
    sys.exit(0)


if __name__ == "__main__":
    main()
