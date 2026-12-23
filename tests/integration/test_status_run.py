"""alpha status --build on a real repo whose build runs in a worktree (spec,
R40 (build-record) and R41 (build-clean))."""

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from helpers import SHIM, existing_repo, git, run_cli

PLAN = "docs/alpha/features/2026-12-09-parser/plan.md"


def build_in_a_worktree(tmp_path: Path) -> tuple[Path, Path]:
    """A repo, and a worktree on feat/parser holding a plan and its ledger."""
    repo = existing_repo(tmp_path / "repo")
    tree = repo / ".claude/worktrees/parser"
    git(repo, "worktree", "add", "-q", str(tree), "-b", "feat/parser")
    plan = tree / PLAN
    plan.parent.mkdir(parents=True)
    plan.write_text(
        "# Parser: plan\n\n## Task 1 (token-kinds): Tokens\n\n"
        "## Task 2 (parse-errors): Errors\n"
    )
    (tree / ".gitignore").write_text(".claude/alpha/notes/\n")  # as alpha writes it
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", "docs: Plan the parser")
    notes = tree / ".claude/alpha/notes"
    (notes / "2026-12-09-parser").mkdir(parents=True)
    (notes / "2026-12-09-parser/progress.md").write_text(
        f"# Ledger: {PLAN}\nTask 1 (token-kinds): complete (commits a..b, tests: "
        "pytest → ok)\n"
    )
    (notes / "heartbeat").write_text("orchestrator: a1b2c3d4\n")
    return repo, tree


def age(paths: list[Path], seconds: int) -> None:
    then = time.time() - seconds
    for path in paths:
        os.utime(path, (then, then))


def commit_an_hour_ago(tree: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hour_ago = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 3600))
    monkeypatch.setenv("GIT_COMMITTER_DATE", hour_ago)
    git(tree, "commit", "-q", "--amend", "--no-edit", f"--date={hour_ago}")


def test_R40_status_build_finds_the_build_in_its_worktree(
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
        out = run_cli("status", str(target), "--build", *extra)
        assert out.returncode == 0, out.stderr
        lines = out.stdout.splitlines()
        assert lines[0] == "Build: 2026-12-09-parser"
        assert f"Worktree: {tree.resolve()} (branch feat/parser)" in lines
        assert "Tasks: 1 of 2 complete" in lines
        assert "Current: Task 2 (parse-errors): Errors" in lines
        assert "Orchestrator: a1b2c3d4" in lines
        scratch = lines.index(f"Scratch: {git_dir}/alpha/tmp/2026-12-09-parser/")
        assert re.match(r"Disk: \d+\.\d GiB free", lines[scratch + 1]), lines
        assert [line for line in lines if line.startswith("Running:")] == [
            "Running: alpha:task-reviewer for 5 min",
            "Running: alpha:implementer for 30 min",
        ]
        assert any(line.startswith("State: live") for line in lines), lines
        assert any(
            line.startswith("Last commit: ") and "docs: Plan the parser" in line
            for line in lines
        )


def test_R36_status_counts_named_tasks(tmp_path: Path, git_env: None):
    repo, tree = build_in_a_worktree(tmp_path)
    with (tree / PLAN).open("a") as plan:
        plan.write("\n## Rework 1\n\n## Task R1 (retry-503): Retry on 503\n")
    lines = run_cli("status", str(repo), "--build").stdout.splitlines()
    assert "Tasks: 1 of 2 complete" in lines
    assert "Rework: 0 of 1 complete" in lines
    assert "Current: Task 2 (parse-errors): Errors" in lines


def test_R40_a_build_quiet_for_an_hour_is_stopped(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch
):
    repo, tree = build_in_a_worktree(tmp_path)
    notes = tree / ".claude/alpha/notes"
    commit_an_hour_ago(tree, monkeypatch)
    age([notes / "heartbeat", notes / "2026-12-09-parser/progress.md"], 3600)
    out = run_cli("status", str(repo), "--build")
    assert "State: stopped, no activity for 1 h 0 min" in out.stdout.splitlines()
    (notes / "agents").mkdir()
    (notes / "agents/a1").write_text("alpha:implementer")  # left by a dead session
    out = run_cli("status", str(repo), "--build")
    assert "State: stopped, no activity for 1 h 0 min" in out.stdout.splitlines()
    (tree / "src.py").write_text("x = 1\n")  # an implementer's edit, uncommitted
    out = run_cli("status", str(repo), "--build")
    assert any(line.startswith("State: live") for line in out.stdout.splitlines())


def test_R40_a_build_with_no_task_left_is_finished(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch
):
    repo, tree = build_in_a_worktree(tmp_path)
    commit_an_hour_ago(tree, monkeypatch)
    heartbeat = tree / ".claude/alpha/notes/heartbeat"
    ledger = tree / ".claude/alpha/notes/2026-12-09-parser/progress.md"
    plan = tree / PLAN
    planned = plan.read_text()
    one_left = ledger.read_text()
    complete = f"{one_left}Task 2 (parse-errors): complete (commits b..c)\n"
    blocked = f"{one_left}Task 2 (parse-errors): blocked — no fixture\n"
    question = (
        "Q1 (old-flag): Task 2 (parse-errors): confirmation: keep it? — "
        "provisional: kept — affects: Task 2 (parse-errors)\n"
    )
    rework = "\n## Rework 1\n\n## Task R1 (retry-503): Retry on 503\n"
    finished = "State: finished, no activity for 1 h 0 min"
    stopped = "State: stopped, no activity for 1 h 0 min"
    for lines, added, quiet, state in (
        (complete, "", 3600, finished),
        (blocked, "", 3600, finished),
        (complete + question, "", 3600, finished),
        (one_left, "", 3600, stopped),
        (f"{blocked}Q1: answered — add one — rework\n", "", 3600, stopped),
        (complete, rework, 3600, stopped),
        (complete, "\n## Task 3: CLI\n", 3600, stopped),  # can't be counted
        (
            f"{complete}Build: interrupted — final review\n",
            "",
            3600,
            "State: interrupted at final review",
        ),
        (complete, "", 120, "State: live, last activity 2 min ago"),
    ):
        ledger.write_text(lines)
        plan.write_text(planned + added)
        age([heartbeat, ledger, plan], quiet)
        out = run_cli("status", str(repo), "--build").stdout
        assert state in out.splitlines(), out


def test_R40_an_unknown_head_gives_no_age(tmp_path: Path, git_env: None):
    """A rebase moved the commit a `complete` line names: the status still
    reports, only without the task's age."""
    repo, tree = build_in_a_worktree(tmp_path)
    ledger = tree / ".claude/alpha/notes/2026-12-09-parser/progress.md"
    head = git(tree, "rev-parse", "--short", "HEAD")
    for complete, current in (
        (
            f"Task 1 (token-kinds): complete (commits {head}..{head}, tests: pytest → "
            "ok)\n",
            "Current: Task 2 (parse-errors): Errors, "
            "under a minute since Task 1 (token-kinds) completed",
        ),
        (
            "2026-12-13T10:22Z Task 1 (token-kinds): complete "
            f"(commits {head}..{head}, tests: pytest → ok)\n",
            "Current: Task 2 (parse-errors): Errors, "
            "under a minute since Task 1 (token-kinds) completed",
        ),
        (
            "",
            "Current: Task 1 (token-kinds): Tokens, "
            "under a minute since the plan was committed",
        ),
        (
            "Task 1 (token-kinds): complete (commits deadbee..deadbee, tests: pytest "
            "→ ok)\n",
            "Current: Task 2 (parse-errors): Errors",
        ),
    ):
        ledger.write_text(f"# Ledger: {PLAN}\n{complete}")
        out = run_cli("status", str(repo), "--build")
        assert out.returncode == 0, out.stderr
        assert current in out.stdout.splitlines(), out.stdout

    with (tree / PLAN).open("a") as plan:
        plan.write("\n## Task 3 (app-cli): CLI\n")
    git(tree, "commit", "-q", "-am", "docs: Plan the CLI")
    head = git(tree, "rev-parse", "--short", "HEAD")
    ledger.write_text(
        f"# Ledger: {PLAN}\n"
        f"Task 1 (token-kinds): complete (commits {head}..{head}, tests: pytest → ok)\n"
        "Task 2 (parse-errors): complete (commits deadbee..deadbee, tests: pytest → "
        "ok)\n"
    )
    out = run_cli("status", str(repo), "--build")
    assert "Current: Task 3 (app-cli): CLI" in out.stdout.splitlines(), out.stdout


def test_R40_no_build_is_an_error_that_says_where_it_looked(
    tmp_path: Path, git_env: None
):
    repo = existing_repo(tmp_path / "repo")
    out = run_cli("status", str(repo), "--build")
    assert out.returncode == 1
    assert "No build ledger" in out.stderr and "git worktree list" in out.stderr
    _, tree = build_in_a_worktree(tmp_path / "other")
    out = run_cli("status", str(tree), "--build", "lexer")
    assert out.returncode == 1 and "lexer" in out.stderr


def add_check_trees(tree: Path) -> tuple[Path, list[Path], list[Path]]:
    """The run's scratch; the check trees in it, one with an untracked file
    and one locked; and those outside it, one in the scratch's parent, as a
    light-track check or another session leaves it, and one whose name only
    starts with the scratch's."""
    tmp = Path(git(tree, "rev-parse", "--absolute-git-dir")) / "alpha/tmp"
    scratch = tmp / "2026-12-09-parser"
    inside = [scratch / "check-in", scratch / "check-locked"]
    outside = [tmp / "check-out", tmp / "2026-12-09-parser-x"]
    for check in inside + outside:
        check.parent.mkdir(parents=True, exist_ok=True)
        lock = ["--lock"] if check.name == "check-locked" else []
        git(tree, "worktree", "add", "-q", "--detach", *lock, str(check))
    (inside[0] / "mutant.py").write_text("x = 2\n")
    return scratch, inside, outside


def test_R41_build_clean_removes_the_builds_notes_and_scratch(
    tmp_path: Path, git_env: None
):
    repo, tree = build_in_a_worktree(tmp_path)
    notes = tree.resolve() / ".claude/alpha/notes"  # as git names the worktree
    (notes / "agents").mkdir()
    (notes / "agents/a1").write_text("alpha:task-reviewer")
    (notes / "resume-main.md").write_text("Resume: the parser build\n")
    scratch, inside, outside = add_check_trees(tree)

    out = run_cli("build", "clean", str(tree), "parser")
    assert out.returncode == 0, out.stderr
    assert sorted(out.stdout.splitlines()) == sorted(
        str(p)
        for p in (
            *inside,
            scratch,
            notes / "2026-12-09-parser",
            notes / "agents",
            notes / "heartbeat",
        )
    )
    listed = git(repo, "worktree", "list", "--porcelain").splitlines()
    for check in outside:
        assert f"worktree {check}" in listed and check.is_dir()
    for check in inside:
        assert f"worktree {check}" not in listed
    assert not scratch.exists()
    assert not (notes / "2026-12-09-parser").exists()
    assert not (notes / "agents").exists() and not (notes / "heartbeat").exists()
    assert (notes / "resume-main.md").read_text() == "Resume: the parser build\n"
    assert tree.is_dir() and git(tree, "branch", "--show-current") == "feat/parser"


def test_R41_build_clean_survives_a_check_tree_deleted_by_hand(
    tmp_path: Path, git_env: None
):
    repo, tree = build_in_a_worktree(tmp_path)
    _, inside, _ = add_check_trees(tree)
    shutil.rmtree(inside[0])

    out = run_cli("build", "clean", str(repo), "parser")
    assert out.returncode == 0, out.stderr
    assert str(inside[0]) not in git(repo, "worktree", "list", "--porcelain")
    assert not (tree / ".claude/alpha/notes/2026-12-09-parser").exists()

    out = run_cli("build", "clean", str(repo), "parser")
    assert out.returncode == 1
    assert "No build ledger for parser" in out.stderr
    assert "git worktree list" in out.stderr


def test_R41_build_clean_cleans_only_the_run_it_names(tmp_path: Path, git_env: None):
    """`status --build` takes the newest match; clean wants one run, so an old
    build's slug never reaches a newer, live one."""
    repo, tree = build_in_a_worktree(tmp_path)
    notes = tree / ".claude/alpha/notes"
    (notes / "2026-12-09-parser").rename(notes / "2026-12-01-parser")
    (notes / "2026-12-12-json-parser").mkdir()
    (notes / "2026-12-12-json-parser/progress.md").write_text(f"# Ledger: {PLAN}\n")
    (notes / "agents").mkdir()
    (notes / "agents/a1").write_text("alpha:implementer")

    out = run_cli("build", "clean", str(repo), "parser")
    assert out.returncode == 1 and out.stdout == ""
    assert "2026-12-01-parser" in out.stderr
    assert "2026-12-12-json-parser" in out.stderr
    assert "full folder name" in out.stderr
    assert (notes / "2026-12-01-parser/progress.md").is_file()
    assert (notes / "2026-12-12-json-parser/progress.md").is_file()
    assert (notes / "heartbeat").is_file()

    out = run_cli("build", "clean", str(repo), "2026-12-01-parser")
    assert out.returncode == 0, out.stderr
    assert not (notes / "2026-12-01-parser").exists()
    assert (notes / "2026-12-12-json-parser/progress.md").is_file()
    assert (notes / "heartbeat").read_text() == "orchestrator: a1b2c3d4\n"
    assert (notes / "agents/a1").is_file()


def test_R41_build_clean_names_what_it_cant_remove(tmp_path: Path, git_env: None):
    """A path it can't remove is named with how to proceed, the others go,
    and the ledger stays so the rerun finds the run."""
    repo, tree = build_in_a_worktree(tmp_path)
    notes = tree / ".claude/alpha/notes"
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "keep.txt").write_text("not the run's\n")
    (notes / "agents").symlink_to(elsewhere, target_is_directory=True)
    scratch, _, _ = add_check_trees(tree)

    out = run_cli("build", "clean", str(repo), "parser")
    assert out.returncode == 1
    assert "Traceback" not in out.stderr
    assert f"can't remove {tree.resolve()}/.claude/alpha/notes/agents:" in out.stderr
    assert "rerun `alpha build clean" in out.stderr
    assert (elsewhere / "keep.txt").read_text() == "not the run's\n"
    assert not scratch.exists() and not (notes / "heartbeat").exists()
    assert (notes / "2026-12-09-parser/progress.md").is_file()


def test_R41_build_clean_keeps_the_scratch_of_a_check_tree_it_cant_remove(
    tmp_path: Path, git_env: None
):
    """git drops the tree's registration even when its files won't go, so
    what's left of it stays in the scratch for the user to remove."""
    repo, tree = build_in_a_worktree(tmp_path)
    scratch, inside, _ = add_check_trees(tree)
    stuck = inside[0] / "stuck"
    stuck.mkdir()
    (stuck / "file").write_text("x\n")
    stuck.chmod(0o500)
    try:
        out = run_cli("build", "clean", str(repo), "parser")
    finally:
        stuck.chmod(0o700)
    assert out.returncode == 1
    assert (
        f"can't remove the check tree {inside[0]}: git dropped its registration "
        "but couldn't delete its files (" in out.stderr
    )
    assert "Permission denied" in out.stderr
    assert (
        f"fix that and delete {inside[0]} by hand, then rerun "
        f"`alpha build clean {repo} parser`" in out.stderr
    )
    assert "git worktree remove" not in out.stderr  # git no longer knows the tree
    assert (stuck / "file").is_file() and scratch.is_dir()
    assert (tree / ".claude/alpha/notes/2026-12-09-parser/progress.md").is_file()


def test_R41_build_clean_scratch_keeps_the_record(tmp_path: Path, git_env: None):
    """A running build frees its check trees and scratch; its ledger, reports,
    heartbeat and agent records stay, and every retry a stuck tree names keeps
    them too."""
    repo, tree = build_in_a_worktree(tmp_path)
    notes = tree / ".claude/alpha/notes"
    kept = [
        notes / "2026-12-09-parser/progress.md",
        notes / "2026-12-09-parser/reports/r.md",
        notes / "heartbeat",
        notes / "agents/a1",
    ]
    kept[1].parent.mkdir()
    kept[1].write_text("Task 1, round 1: ok\n")
    (notes / "agents").mkdir()
    kept[3].write_text("alpha:task-reviewer")
    scratch = Path(git(tree, "rev-parse", "--absolute-git-dir")) / (
        "alpha/tmp/2026-12-09-parser"
    )
    review = scratch / "review"
    scratch.mkdir(parents=True)
    git(tree, "worktree", "add", "-q", "--detach", str(review))

    out = run_cli("build", "clean", str(repo), "parser", "--scratch")
    assert out.returncode == 0, out.stderr
    assert out.stdout.splitlines() == [str(review), str(scratch)]
    assert f"worktree {review}" not in git(repo, "worktree", "list", "--porcelain")
    assert not scratch.exists()
    assert all(path.is_file() for path in kept)

    out = run_cli("build", "clean", str(repo), "parser", "--scratch")
    assert (out.returncode, out.stdout, out.stderr) == (0, "", "")

    git(tree, "worktree", "add", "-q", "--detach", str(review))
    stuck = review / "stuck"
    stuck.mkdir()
    (stuck / "file").write_text("x\n")
    stuck.chmod(0o500)
    try:
        out = run_cli("build", "clean", str(repo), "parser", "--scratch")
        assert out.returncode == 1
        assert (
            f"fix that and delete {review} by hand, then rerun "
            f"`alpha build clean {repo} parser --scratch`" in out.stderr
        )
        out = run_cli("build", "clean", str(repo), "parser", "--scratch")
        assert out.returncode == 1
        assert (
            f"can't remove {scratch}: " in out.stderr
            and f"rerun `alpha build clean {repo} parser --scratch`" in out.stderr
        )
        assert all(path.is_file() for path in kept)
    finally:
        stuck.chmod(0o700)
    out = run_cli("build", "clean", str(repo), "parser", "--scratch")
    assert out.returncode == 0, out.stderr
    assert not scratch.exists()

    git(tree, "worktree", "add", "-q", "--detach", str(review))
    (review / ".git").write_text("gitdir: /nowhere\n")  # fails git's validation
    out = run_cli("build", "clean", str(repo), "parser", "--scratch")
    assert out.returncode == 1
    assert (
        f"run `git worktree remove --force --force {review}`, then rerun "
        f"`alpha build clean {repo} parser --scratch`" in out.stderr
    )
    assert f"worktree {review}" in git(repo, "worktree", "list", "--porcelain")
    assert all(path.is_file() for path in kept)


def record(target: Path, slug: str, stdin: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SHIM), "build", "record", str(target), slug],
        input=stdin,
        capture_output=True,
        text=True,
    )


def test_R40_build_record_stamps_numbers_and_beats(tmp_path: Path, git_env: None):
    repo, tree = build_in_a_worktree(tmp_path)
    notes = tree / ".claude/alpha/notes"
    (notes / "2026-12-09-parser").rename(notes / "2026-12-13-parser")
    ledger = notes / "2026-12-13-parser/progress.md"
    ledger.write_text(
        "# Ledger: docs/p/plan.md\nTask 3 (pin-outputs): Ruling 1 (old-flag) [build "
        "low]: a — b — c\n"
    )
    heartbeat = notes / "heartbeat"
    heartbeat.write_text("orchestrator: abc")
    age([heartbeat], 3600)

    out = record(
        repo,
        "parser",
        "Task 3 (pin-outputs): Ruling (one-error) [build low]: one parse error — the "
        "spec doesn't name two "
        "— a rename\n",
    )
    assert out.returncode == 0, out.stderr
    stored = re.compile(
        r"^\d{4}-\d\d-\d\dT\d\d:\d\dZ Task 3 \(pin-outputs\): Ruling 2 \(one-error\) "
        r"\[build low\]: one parse "
        r"error — the spec doesn't name two — a rename$"
    )
    assert stored.match(out.stdout.rstrip("\n")), out.stdout
    lines = ledger.read_text().splitlines()
    assert lines[:2] == [
        "# Ledger: docs/p/plan.md",
        "Task 3 (pin-outputs): Ruling 1 (old-flag) [build low]: a — b — c",
    ]
    assert len(lines) == 3 and stored.match(lines[2]), lines
    assert lines[2] == out.stdout.rstrip("\n")
    assert heartbeat.read_text() == "orchestrator: abc"
    assert abs(heartbeat.stat().st_mtime - time.time()) < 60

    before = ledger.read_text()
    for stdin in (
        "Did stuff\n",
        "",
        "\n\n",
        "Build: resumed\nBuild: resumed\n",
        "Run: resumed\n",
    ):
        out = record(repo, "parser", stdin)
        assert out.returncode == 1 and out.stdout == "", (stdin, out.stdout)
        assert "Traceback" not in out.stderr
        assert ledger.read_text() == before
    how = f"alpha build record {repo} parser <<'EOF'"
    assert how in record(repo, "parser", "").stderr
    assert (
        "Task <N> (<name>): Ruling (<name>) [<scope> <class>]"
        in record(repo, "parser", "Did").stderr
    )

    out = record(repo, "lexer", "Build: resumed\n")
    assert out.returncode == 1
    assert ".claude/alpha/notes/<slug>/progress.md" in out.stderr
    assert "# Ledger:" in out.stderr

    other = notes / "2026-12-12-json-parser/progress.md"
    other.parent.mkdir()
    other.write_text(
        "# Ledger: docs/q/plan.md"
    )  # no final newline, as an editor may leave it
    out = record(repo, "parser", "Build: resumed\n")
    assert out.returncode == 1 and "full folder name of the run" in out.stderr
    assert ledger.read_text() == before
    heartbeat.unlink()
    out = record(repo, "2026-12-12-json-parser", "Build: resumed\n")
    assert out.returncode == 0, out.stderr
    assert other.read_text() == f"# Ledger: docs/q/plan.md\n{out.stdout}"
    assert out.stdout.endswith("Z Build: resumed\n")
    assert not heartbeat.exists()


def test_F15_a_principle_ruling_waits_for_the_user(tmp_path: Path, git_env: None):
    """A ruling that departs from a principle was ruled `build` and never
    reached the user; as `principle` it waits like a `product` one."""
    repo, _ = build_in_a_worktree(tmp_path)
    ruling = "FNV hash, not blake3 — plan says no hashing crate — rehash every run file"
    out = record(
        repo,
        "parser",
        f"Task 2 (parse-errors): Ruling (fnv-hash) [principle medium]: {ruling}\n",
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.rstrip("\n").endswith(
        f"Z Task 2 (parse-errors): Ruling 1 (fnv-hash) [principle medium]: {ruling}"
    ), out.stdout

    def user_rulings() -> list[str]:
        out = run_cli("status", str(repo), "--build")
        assert out.returncode == 0, out.stderr
        lines = out.stdout.splitlines()
        if "Rulings for the user: 1" not in lines:
            return []
        start = lines.index("Rulings for the user: 1") + 1
        return lines[start : start + 1]

    assert user_rulings() == [
        f"  Task 2 (parse-errors): Ruling 1 (fnv-hash) [principle medium]: {ruling}"
    ]
    out = record(
        repo,
        "parser",
        "Q1 (allow-fnv): Task 2 (parse-errors): principle: may deterministic-output "
        "allow FNV here? — provisional: blake3 — affects: Task 2 (parse-errors) — "
        "covers: Task 2 (parse-errors) ruling 1 (fnv-hash)\n",
    )
    assert out.returncode == 0, out.stderr
    assert user_rulings() == []


def test_R36_rulings_and_questions_have_names(tmp_path: Path, git_env: None):
    repo, tree = build_in_a_worktree(tmp_path)
    with (tree / PLAN).open("a") as plan:
        plan.write("\n## Task 3 (pin-outputs): Pin outputs\n")
    ledger = tree / ".claude/alpha/notes/2026-12-09-parser/progress.md"
    before = ledger.read_text()
    ruling_form = (
        "a ruling needs its name: Task 3 (pin-outputs): "
        "Ruling (<two-or-three-words>) [build low]: …"
    )
    question = "confirmation: FNV? — provisional: FNV — affects: Task 3 (pin-outputs)"
    question_form = (
        "a question needs its name: Q2 (<two-or-three-words>): Task 3 (pin-outputs): …"
    )
    task_form = "a task needs its name: Task 3 (pin-outputs): …"
    for line, form in (
        ("Task 3 (pin-outputs): Ruling [build low]: a — b — c", ruling_form),
        ("Task 3: Ruling [build low]: a — b — c", ruling_form),
        ("Task 3 (pin-outputs): Ruling (fnv) [build low]: a — b — c", ruling_form),
        (f"Q2: Task 3: {question}", question_form),
        (f"Q2 (Fnv Hash): Task 3 (pin-outputs): {question}", question_form),
        ("Task 3 (pin-files): Ruling (fnv-hash) [build low]: a — b — c", task_form),
        ("Task 3 (pin-files): blocked — no fixture", task_form),
    ):
        out = record(repo, "parser", line + "\n")
        assert out.returncode == 1 and out.stdout == "", (line, out.stdout)
        assert form in out.stderr, out.stderr
        assert ledger.read_text() == before

    ruling = "[product low]: FNV, not blake3 — F2 names none — a rehash"
    for line, stored in (
        (
            f"Task 3 (pin-outputs): Ruling (fnv-hash) {ruling}",
            f"Task 3 (pin-outputs): Ruling 1 (fnv-hash) {ruling}",
        ),
        (
            f"Q2 (allow-fnv): Task 3 (pin-outputs): {question}",
            f"Q2 (allow-fnv): Task 3 (pin-outputs): {question}",
        ),
        ("Task 3 (pin-outputs): blocked — no fixture",) * 2,
    ):
        out = record(repo, "parser", line + "\n")
        assert out.returncode == 0, out.stderr
        assert out.stdout.endswith(f"Z {stored}\n"), out.stdout
    lines = run_cli("status", str(repo), "--build").stdout.splitlines()
    assert f"  Task 3 (pin-outputs): Ruling 1 (fnv-hash) {ruling}" in lines
    assert f"  Q2 (allow-fnv): Task 3 (pin-outputs): {question}" in lines
    assert "  Task 3 (pin-outputs): no fixture" in lines


@pytest.mark.parametrize(
    "first",
    [
        f"# Ledger {PLAN}",
        f"# Ledger: `{PLAN}`",
        f"# Ledger: {PLAN.removesuffix('/plan.md')}",
        f"# Ledger: {PLAN} (approved)",
        f"# ledger: {PLAN}",
        "# Ledger: ",
        "",
    ],
)
def test_R40_a_ledger_must_name_its_plan(tmp_path: Path, git_env: None, first: str):
    """With no plan to read, every task number and name would be stored."""
    repo, tree = build_in_a_worktree(tmp_path)
    ledger = tree / ".claude/alpha/notes/2026-12-09-parser/progress.md"
    ledger.write_text(f"{first}\n")
    out = record(repo, "parser", "Build: resumed\n")
    assert out.returncode == 1 and out.stdout == "", out.stdout
    assert f"the first line of {ledger.resolve()}" in out.stderr
    assert "# Ledger: <plan path>" in out.stderr
    assert ledger.read_text() == f"{first}\n"


def test_R40_a_task_completes_only_against_a_plan_it_can_read(
    tmp_path: Path, git_env: None
):
    """A conversion rules before its plan.md exists, but completes nothing."""
    repo, tree = build_in_a_worktree(tmp_path)
    ledger = tree / ".claude/alpha/notes/2026-12-09-parser/progress.md"
    ledger.write_text("# Ledger: docs/pln.md\n")
    out = record(repo, "parser", "Task 9 (no-such): complete (commits a..b)\n")
    assert out.returncode == 1 and out.stdout == "", out.stdout
    assert f"can't read the plan {tree.resolve()}/docs/pln.md" in out.stderr
    assert f"the first line of {ledger.resolve()}" in out.stderr
    ruling = "Task 1 (token-kinds): Ruling (one-plan) [build low]: a — b — c\n"
    out = record(repo, "parser", ruling)
    assert out.returncode == 0, out.stderr
