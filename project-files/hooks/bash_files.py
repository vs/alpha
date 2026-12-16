"""Record the files a shell command changes, for its session's Stop and its
subagent's SubagentStop: PreToolUse notes the checkout's uncommitted files,
PostToolUse (or PostToolUseFailure) the files whose state moved since."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).parent))
import _common
import stop_checks

CLEAN = "clean"


def uncommitted(root: Path, principles: dict[str, Any]) -> dict[str, object]:
    """Each uncommitted file the project could commit, by its size and
    modification time, or None when it was deleted."""
    lines = stop_checks.git_lines(
        root, "status", "--porcelain=v1", "--no-renames", "--untracked-files=no"
    )
    rels = [line[3:] for line in lines or [] if len(line) > 3]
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
    now = uncommitted(root, principles)
    if inp.get("hook_event_name") == "PreToolUse":
        snapshot.write_text(json.dumps(now))
        sys.exit(0)
    try:
        data: object = json.loads(snapshot.read_text())
    except (OSError, ValueError):
        sys.exit(0)
    snapshot.unlink(missing_ok=True)
    before = cast("dict[str, object]", data) if isinstance(data, dict) else {}
    moved = [
        rel
        for rel in sorted({*before, *now})
        if before.get(rel, CLEAN) != now.get(rel, CLEAN)
    ]
    if moved:
        _common.record_edit(root, inp, moved)
    sys.exit(0)


if __name__ == "__main__":
    main()
