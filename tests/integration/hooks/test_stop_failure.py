"""StopFailure records why an autopilot run's orchestrator stopped (spec,
R40 (build-record))."""

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .conftest import Project

START = "Task 1 (token-kinds): complete\n"
LIMIT = "You've hit your weekly limit · resets Mon 12:00am · /upgrade to keep going"
USAGE = "Build: interrupted — usage limit, resets Mon 12:00am\n"
SERVER = "Build: interrupted — API error server_error: 529 Overloaded\n"
STAMP = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\dZ ", re.M)


def run_worktree(project: Project) -> tuple[Path, Path]:
    """A linked worktree holding a run whose orchestrator is `abc`. Returns
    its heartbeat and ledger."""
    project.write(".gitignore", ".claude/alpha/notes/\n")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "chore: Base")
    tree = project.root / ".claude" / "worktrees" / "run"
    project.git("worktree", "add", "-q", "-b", "run", str(tree))
    notes = tree / ".claude" / "alpha" / "notes"
    (notes / "2026-12-11-demo").mkdir(parents=True)
    heartbeat = notes / "heartbeat"
    heartbeat.write_text("orchestrator: abc\n")
    ledger = notes / "2026-12-11-demo" / "progress.md"
    ledger.write_text(START)
    return heartbeat, ledger


def fire(
    project: Project, env: dict[str, str | None] | None = None, **fields: Any
) -> None:
    """The hook as Claude Code runs it from the main checkout."""
    proc = project.run_hook(
        "stop_failure.py",
        {"hook_event_name": "StopFailure", "cwd": str(project.root), **fields},
        env=env,
    )
    assert proc.returncode == 0, proc.stderr


def unstamped(ledger: Path) -> str:
    """The ledger with the hook's time stamps taken out."""
    return STAMP.sub("", ledger.read_text(encoding="utf-8"))


def test_R40_api_error_interrupts_the_run(project: Project) -> None:
    heartbeat, ledger = run_worktree(project)

    fire(project, agent_id="abc", error="rate_limit", last_assistant_message=LIMIT)
    assert unstamped(ledger) == START + USAGE
    fire(project, agent_id="abc", error="server_error", error_details="529 Overloaded")
    assert unstamped(ledger) == START + USAGE  # the stop is already recorded

    ledger.write_text(START + USAGE + "Build: resumed\n")
    fire(project, agent_id="abc", error="server_error", error_details="529 Overloaded")
    assert unstamped(ledger) == START + USAGE + "Build: resumed\n" + SERVER

    ledger.write_text(START)
    fire(
        project, agent_id="abc", error="rate_limit", error_details="Limit · resets 3pm"
    )
    assert unstamped(ledger) == START + "Build: interrupted — usage limit, resets 3pm\n"

    for words in ("The upstream connection resets.", "It resets the connection"):
        ledger.write_text(START)
        fire(project, agent_id="abc", error="server_error", error_details=words)
        assert unstamped(ledger) == (
            f"{START}Build: interrupted — API error server_error: {words}\n"
        )
    ledger.write_text(START)
    fire(project, agent_id="abc", error="server_error")
    assert unstamped(ledger) == START + "Build: interrupted — API error server_error\n"

    ledger.write_text(START)
    fire(project, agent_id="other", error="rate_limit", last_assistant_message=LIMIT)
    fire(project, error="rate_limit", last_assistant_message=LIMIT)
    heartbeat.write_text("")  # written before the agent ID came back
    fire(project, agent_id="abc", error="rate_limit", last_assistant_message=LIMIT)
    assert ledger.read_text() == START

    heartbeat.write_text("orchestrator: abc\n")
    ledger.unlink()
    fire(project, agent_id="abc", error="rate_limit", last_assistant_message=LIMIT)
    assert not ledger.exists()


def test_R40_the_stop_line_is_stamped(project: Project) -> None:
    _, ledger = run_worktree(project)
    stop = re.compile(
        r"\d{4}-\d\d-\d\dT\d\d:\d\dZ Build: interrupted — usage limit, resets 3pm\n"
    )
    resets = "Limit · resets 3pm"

    minute = "%Y-%m-%dT%H:%MZ"
    before = datetime.now(UTC).strftime(minute)
    fire(
        project,
        env={"TZ": "America/Los_Angeles"},
        agent_id="abc",
        error="rate_limit",
        error_details=resets,
    )
    after = datetime.now(UTC).strftime(minute)
    added = ledger.read_text().removeprefix(START)
    assert stop.fullmatch(added), added
    assert added.split(" ", 1)[0] in {before, after}, added

    for stopped in (
        f"{START}2026-12-13T10:22Z {SERVER}",
        START + SERVER,
        f"{START}- {SERVER}",
    ):
        ledger.write_text(stopped)
        fire(project, agent_id="abc", error="rate_limit", error_details=resets)
        assert ledger.read_text() == stopped

    resumed = f"{START}{SERVER}2026-12-13T10:40Z Build: resumed\n"
    old = f"{START}Run: interrupted — API error server_error\n"
    for before in (resumed, old):
        ledger.write_text(before)
        fire(project, agent_id="abc", error="rate_limit", error_details=resets)
        added = ledger.read_text().removeprefix(before)
        assert stop.fullmatch(added), added


def test_R40_the_stop_line_is_utf8_in_any_locale(project: Project) -> None:
    _, ledger = run_worktree(project)
    latin = "en_US.ISO8859-1"
    fire(
        project,
        env={"LC_ALL": latin, "LANG": latin, "PYTHONUTF8": "0"},
        agent_id="abc",
        error="rate_limit",
        last_assistant_message=LIMIT,
    )
    assert unstamped(ledger) == START + USAGE
