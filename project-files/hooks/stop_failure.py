"""StopFailure: when an autopilot run's orchestrator stops on an API error,
write why in the run's ledger, so the launcher can resume it after the reset.

Claude Code ignores this event's exit code and output, so every path exits 0.
"""

from __future__ import annotations

import contextlib
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
import _common

RESETS = re.compile(r"\bresets\b([^·\n]*)")
# The stamp is alpha.run_status's _STAMP: the hooks run without the alpha
# package.
BUILD_LINE = re.compile(r"^(?:- )?(?:\d{4}-\d\d-\d\dT\d\d:\d\dZ )?(Build: .*)$", re.M)


def field(inp: dict[str, Any], key: str) -> str:
    value = inp.get(key)
    return value if isinstance(value, str) else ""


def worktrees(root: Path) -> list[Path]:
    proc = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        cwd=root,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=_common.GIT_TIMEOUT,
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
        reset = found.group(1).strip() if found else ""
        # Claude Code's reset times hold a digit (3pm, Mon 12:00am); a
        # "connection resets." doesn't.
        if any(c.isdigit() for c in reset):
            return f"Build: interrupted — usage limit, resets {reset}"
    line = f"Build: interrupted — API error {field(inp, 'error')}"
    why = " ".join((details or message).split())
    return f"{line}: {why}" if why else line


def already_interrupted(ledger: str) -> bool:
    builds = BUILD_LINE.findall(ledger)
    return bool(builds) and builds[-1].startswith("Build: interrupted")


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
    text = ledger.read_text(encoding="utf-8", errors="replace")
    if already_interrupted(text):
        return
    gap = "" if not text or text.endswith("\n") else "\n"
    with ledger.open("a", encoding="utf-8") as f:
        stamp = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())
        f.write(f"{gap}{stamp} {interrupted_line(inp)}\n")


def main() -> None:
    _common.check_python()
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        record(_common.read_input())


if __name__ == "__main__":
    main()
