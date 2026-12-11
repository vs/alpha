"""StopFailure records why an autopilot run's orchestrator stopped (spec R8.7)."""

from pathlib import Path
from typing import Any

from .conftest import Project

START = "Task 1: complete\n"
LIMIT = "You've hit your weekly limit · resets Mon 12:00am · /upgrade to keep going"
USAGE = "Run: interrupted — usage limit, resets Mon 12:00am\n"
SERVER = "Run: interrupted — API error server_error: 529 Overloaded\n"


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


def test_R8_7_api_error_interrupts_the_run(project: Project) -> None:
    heartbeat, ledger = run_worktree(project)

    fire(project, agent_id="abc", error="rate_limit", last_assistant_message=LIMIT)
    assert ledger.read_text() == START + USAGE
    fire(project, agent_id="abc", error="server_error", error_details="529 Overloaded")
    assert ledger.read_text() == START + USAGE  # the stop is already recorded

    ledger.write_text(START + USAGE + "Run: resumed\n")
    fire(project, agent_id="abc", error="server_error", error_details="529 Overloaded")
    assert ledger.read_text() == START + USAGE + "Run: resumed\n" + SERVER

    ledger.write_text(START)
    fire(
        project, agent_id="abc", error="rate_limit", error_details="Limit · resets 3pm"
    )
    assert ledger.read_text() == START + "Run: interrupted — usage limit, resets 3pm\n"

    for words in ("The upstream connection resets.", "It resets the connection"):
        ledger.write_text(START)
        fire(project, agent_id="abc", error="server_error", error_details=words)
        assert ledger.read_text() == (
            f"{START}Run: interrupted — API error server_error: {words}\n"
        )
    ledger.write_text(START)
    fire(project, agent_id="abc", error="server_error")
    assert ledger.read_text() == START + "Run: interrupted — API error server_error\n"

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


def test_R8_7_the_stop_line_is_utf8_in_any_locale(project: Project) -> None:
    _, ledger = run_worktree(project)
    latin = "en_US.ISO8859-1"
    fire(
        project,
        env={"LC_ALL": latin, "LANG": latin, "PYTHONUTF8": "0"},
        agent_id="abc",
        error="rate_limit",
        last_assistant_message=LIMIT,
    )
    assert ledger.read_text(encoding="utf-8") == START + USAGE
