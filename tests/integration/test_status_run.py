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
    (tree / "src.py").write_text("x = 1\n")  # an implementer's edit, uncommitted
    out = run_cli("status", str(repo), "--run")
    assert any(line.startswith("State: live") for line in out.stdout.splitlines())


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
