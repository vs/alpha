"""StopFailure: when an autopilot run's orchestrator stops on an API error,
write why in the run's ledger, so the launcher can resume it after the reset.

Claude Code ignores this event's exit code and output, so every path exits 0.
"""

from __future__ import annotations

import contextlib
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
import _common

GIT_TIMEOUT = 10
RESETS = re.compile(r"\bresets\b([^·\n]*)")


def field(inp: dict[str, Any], key: str) -> str:
    value = inp.get(key)
    return value if isinstance(value, str) else ""


def worktrees(root: Path) -> list[Path]:
    proc = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=GIT_TIMEOUT,
        check=False,
    )
    if proc.returncode != 0:
        return []
    prefix = "worktree "
    return [
        Path(line[len(prefix) :])
        for line in proc.stdout.splitlines()
        if line.startswith(prefix)
    ]


def interrupted_line(inp: dict[str, Any]) -> str:
    message = field(inp, "last_assistant_message")
    details = field(inp, "error_details")
    for text in (message, details):
        found = RESETS.search(text)
        if found and found.group(1).strip():
            return f"Run: interrupted — usage limit, resets {found.group(1).strip()}"
    why = " ".join((details or message).split())
    return f"Run: interrupted — API error {field(inp, 'error')}: {why}"


def already_interrupted(ledger: str) -> bool:
    runs = [
        line.removeprefix("- ")
        for line in ledger.splitlines()
        if line.removeprefix("- ").startswith("Run: ")
    ]
    return bool(runs) and runs[-1].startswith("Run: interrupted")


def record(inp: dict[str, Any]) -> None:
    agent = field(inp, "agent_id")
    if not agent:
        return
    run = next(
        (
            tree
            for tree in worktrees(_common.project_root(inp))
            if _common.heartbeat_orchestrator(tree) == agent
        ),
        None,
    )
    ledger = None if run is None else _common.newest_ledger(run)
    if ledger is None:
        return
    text = ledger.read_text(errors="replace")
    if already_interrupted(text):
        return
    gap = "" if not text or text.endswith("\n") else "\n"
    with ledger.open("a") as f:
        f.write(f"{gap}{interrupted_line(inp)}\n")


def main() -> None:
    _common.check_python()
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        record(_common.read_input())


if __name__ == "__main__":
    main()
