"""alpha status --run on a real repo whose build runs in a worktree (spec, R8.11)."""

import os
import time
from pathlib import Path

import pytest
from helpers import existing_repo, git, run_cli

PLAN = "docs/alpha/features/2026-12-09-parser/plan.md"


def build_in_a_worktree(tmp_path: Path) -> tuple[Path, Path]:
    """A repo, and a worktree on feat/parser holding a plan and its ledger."""
    repo = existing_repo(tmp_path / "repo")
    tree = repo / ".claude/worktrees/parser"
    git(repo, "worktree", "add", "-q", str(tree), "-b", "feat/parser")
    plan = tree / PLAN
    plan.parent.mkdir(parents=True)
    plan.write_text("# Parser: plan\n\n## Task 1: Tokens\n\n## Task 2: Errors\n")
    (tree / ".gitignore").write_text(".claude/alpha/notes/\n")  # as alpha writes it
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", "docs: Plan the parser")
    notes = tree / ".claude/alpha/notes"
    (notes / "2026-12-09-parser").mkdir(parents=True)
    (notes / "2026-12-09-parser/progress.md").write_text(
        f"# Ledger: {PLAN}\nTask 1: complete (commits a..b, tests: pytest → ok)\n"
    )
    (notes / "heartbeat").write_text("orchestrator: a1b2c3d4\n")
    return repo, tree


def age(paths: list[Path], seconds: int) -> None:
    then = time.time() - seconds
    for path in paths:
        os.utime(path, (then, then))


def test_R8_11_status_run_finds_the_build_in_its_worktree(
    tmp_path: Path, git_env: None
):
    repo, tree = build_in_a_worktree(tmp_path)
    git_dir = git(tree, "rev-parse", "--absolute-git-dir")
    agents = tree / ".claude/alpha/notes/agents"
    agents.mkdir()
    (agents / "a1").write_text("alpha:implementer")
    (agents / "a2").write_text("alpha:task-reviewer")
    age([agents / "a1"], 30 * 60)
    age([agents / "a2"], 5 * 60)
    for target, extra in (
        (repo, []),
        (tree, ["parser"]),
        (repo, ["2026-12-09-parser"]),
    ):
        out = run_cli("status", str(target), "--run", *extra)
        assert out.returncode == 0, out.stderr
        lines = out.stdout.splitlines()
        assert lines[0] == "Run: 2026-12-09-parser"
        assert f"Worktree: {tree.resolve()} (branch feat/parser)" in lines
        assert "Tasks: 1 of 2 complete" in lines
        assert "Current: Task 2: Errors" in lines
        assert "Orchestrator: a1b2c3d4" in lines
        assert f"Scratch: {git_dir}/alpha/tmp/2026-12-09-parser/" in lines
        assert [line for line in lines if line.startswith("Running:")] == [
            "Running: alpha:task-reviewer for 5 min",
            "Running: alpha:implementer for 30 min",
        ]
        assert any(line.startswith("State: live") for line in lines), lines
        assert any(
            line.startswith("Last commit: ") and "docs: Plan the parser" in line
            for line in lines
        )


def test_R8_11_a_build_quiet_for_an_hour_is_stopped(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch
):
    repo, tree = build_in_a_worktree(tmp_path)
    notes = tree / ".claude/alpha/notes"
    hour_ago = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 3600))
    monkeypatch.setenv("GIT_COMMITTER_DATE", hour_ago)
    git(tree, "commit", "-q", "--amend", "--no-edit", f"--date={hour_ago}")
    age([notes / "heartbeat", notes / "2026-12-09-parser/progress.md"], 3600)
    out = run_cli("status", str(repo), "--run")
    assert "State: stopped, no activity for 1 h 0 min" in out.stdout.splitlines()
    (notes / "agents").mkdir()
    (notes / "agents/a1").write_text("alpha:implementer")  # left by a dead session
    out = run_cli("status", str(repo), "--run")
    assert "State: stopped, no activity for 1 h 0 min" in out.stdout.splitlines()
    (tree / "src.py").write_text("x = 1\n")  # an implementer's edit, uncommitted
    out = run_cli("status", str(repo), "--run")
    assert any(line.startswith("State: live") for line in out.stdout.splitlines())


def test_R8_11_an_unknown_head_gives_no_age(tmp_path: Path, git_env: None):
    """A rebase moved the commit a `complete` line names: the status still
    reports, only without the task's age."""
    repo, tree = build_in_a_worktree(tmp_path)
    ledger = tree / ".claude/alpha/notes/2026-12-09-parser/progress.md"
    head = git(tree, "rev-parse", "--short", "HEAD")
    for complete, current in (
        (
            f"Task 1: complete (commits {head}..{head}, tests: pytest → ok)\n",
            "Current: Task 2: Errors, under a minute since Task 1 completed",
        ),
        ("", "Current: Task 1: Tokens, under a minute since the plan was committed"),
        (
            "Task 1: complete (commits deadbee..deadbee, tests: pytest → ok)\n",
            "Current: Task 2: Errors",
        ),
    ):
        ledger.write_text(f"# Ledger: {PLAN}\n{complete}")
        out = run_cli("status", str(repo), "--run")
        assert out.returncode == 0, out.stderr
        assert current in out.stdout.splitlines(), out.stdout

    with (tree / PLAN).open("a") as plan:
        plan.write("\n## Task 3: CLI\n")
    git(tree, "commit", "-q", "-am", "docs: Plan the CLI")
    head = git(tree, "rev-parse", "--short", "HEAD")
    ledger.write_text(
        f"# Ledger: {PLAN}\n"
        f"Task 1: complete (commits {head}..{head}, tests: pytest → ok)\n"
        "Task 2: complete (commits deadbee..deadbee, tests: pytest → ok)\n"
    )
    out = run_cli("status", str(repo), "--run")
    assert "Current: Task 3: CLI" in out.stdout.splitlines(), out.stdout


def test_R8_11_no_build_is_an_error_that_says_where_it_looked(
    tmp_path: Path, git_env: None
):
    repo = existing_repo(tmp_path / "repo")
    out = run_cli("status", str(repo), "--run")
    assert out.returncode == 1
    assert "No build ledger" in out.stderr and "git worktree list" in out.stderr
    _, tree = build_in_a_worktree(tmp_path / "other")
    out = run_cli("status", str(tree), "--run", "lexer")
    assert out.returncode == 1 and "lexer" in out.stderr
