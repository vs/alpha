import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import dead_code
import pytest
from helpers import git

SCRIPT = Path(__file__).parents[3] / "project-files" / "checks" / "dead_code.py"
# What vulture 2.16 prints, with the check's flags, for modules full of
# framework code (FastAPI, Flask, Typer, Click, Pydantic, SQLAlchemy, Alembic,
# pytest) and dead code.
FRAMEWORK = Path(__file__).parents[2] / "fixtures" / "vulture" / "framework.txt"
PRINCIPLES = """\
not_code = ["examples"]

[data]
migration_paths = ["migrations/**"]

[[components]]
name = "api"
path = "."
source_globs = ["**/*.py"]
test_globs = ["tests/**/*.py"]
exclude_globs = ["**/build/**"]

[[components]]
name = "web"
path = "web"
source_globs = ["src/**/*.ts"]
"""


def write(repo: Path, *names: str) -> None:
    for name in names:
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("print(1)\n")


@pytest.fixture
def repo(tmp_path: Path, git_env: None) -> Path:
    r = tmp_path / "repo"
    write(r, "app/main.py", "tests/test_main.py")
    (r / "docs" / "alpha").mkdir(parents=True)
    (r / "docs" / "alpha" / "principles.toml").write_text(PRINCIPLES)
    git(r, "init", "-q", "-b", "main")
    git(r, "add", "-A")
    return r


def fake_vulture(tmp_path: Path, does: Sequence[str]) -> str:
    """A folder whose `vulture` logs PYTHONWARNINGS and its arguments, then
    does what the shell lines `does` say."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    log = f'printf "%s\\n" "$PYTHONWARNINGS" "$@" > "{tmp_path / "vulture.log"}"'
    exe = bindir / "vulture"
    exe.write_text("\n".join(["#!/bin/sh", log, *does, ""]))
    exe.chmod(0o755)
    return str(bindir)


def run(repo: Path, path: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=repo,
        env={**os.environ, "PATH": path + os.pathsep + os.environ["PATH"]},
        capture_output=True,
        text=True,
    )


def scanned(tmp_path: Path) -> list[str]:
    args = (tmp_path / "vulture.log").read_text().splitlines()
    return args[args.index("--") + 1 :]


def test_R32_unused_functions_and_unreachable_code_fail(repo: Path, tmp_path: Path):
    done = run(repo, fake_vulture(tmp_path, [f'cat "{FRAMEWORK}"', "exit 3"]))
    assert done.returncode == 1, done.stdout + done.stderr
    found = [line for line in done.stdout.splitlines() if ": dead-code/" in line]
    # Not the routes, fields and arguments vulture also reports, nor what
    # Alembic calls in a migration.
    assert [line.split(": ")[:2] for line in found] == [
        ["app/dead.py:5", "dead-code/unused-function"],
        ["app/dead.py:37", "dead-code/unreachable-code"],
        ["app/exports.py:12", "dead-code/unused-function"],
    ]
    assert "unused function 'dead_function'" in found[0]
    assert "remove it" in found[0]
    assert "add a row to the Exceptions table in CONTRIBUTING.md" in done.stdout
    assert "`# noqa: V103`" in done.stdout and "`# noqa: V201`" in done.stdout


def test_R32_findings_of_other_kinds_pass(repo: Path, tmp_path: Path):
    line = "app/main.py:1: unused class 'Meta' (60% confidence)"
    done = run(repo, fake_vulture(tmp_path, [f'echo "{line}"', "exit 3"]))
    assert done.returncode == 0, done.stdout + done.stderr


def test_R35_dead_code_reads_the_components_python_files(repo: Path, tmp_path: Path):
    write(repo, ".claude/alpha/hooks/stop.py", ".claude/skills/x/run.py")
    write(repo, "examples/demo.py", "build/lib/main.py", "web/tool.py")
    write(repo, "app/a b.py", ".venv/lib/dep.py", "app/gone.py")
    (repo / ".gitignore").write_text(".venv/\n")
    git(repo, "add", "-A")
    write(repo, "app/new.py")
    (repo / "app" / "gone.py").unlink()
    done = run(repo, fake_vulture(tmp_path, []))
    assert done.returncode == 0, done.stdout + done.stderr
    assert scanned(tmp_path) == [
        "app/a b.py",
        "app/main.py",
        "app/new.py",
        "tests/test_main.py",
    ]


def test_R32_dead_code_is_found_in_a_worktree_under_claude(repo: Path, tmp_path: Path):
    git(repo, "commit", "-q", "-m", "base")
    worktree = repo / ".claude" / "worktrees" / "fix"
    git(repo, "worktree", "add", "-q", "-b", "fix", str(worktree))
    line = "app/main.py:1: unused function 'old' (60% confidence)"
    done = run(worktree, fake_vulture(tmp_path, [f'echo "{line}"', "exit 3"]))
    assert done.returncode == 1, done.stdout + done.stderr
    assert scanned(tmp_path) == ["app/main.py", "tests/test_main.py"]


def test_R32_components_without_python_files_pass(repo: Path, tmp_path: Path):
    git(repo, "rm", "-qr", "--cached", "app", "tests")
    shutil.rmtree(repo / "app")
    shutil.rmtree(repo / "tests")
    write(repo, "examples/demo.py", ".claude/x.py")
    done = run(repo, fake_vulture(tmp_path, ["exit 2"]))
    assert done.returncode == 0, done.stdout + done.stderr
    assert "no Python files" in done.stdout


def test_R32_globs_that_match_no_python_file_fail(repo: Path, tmp_path: Path):
    path = repo / "docs" / "alpha" / "principles.toml"
    path.write_text(
        PRINCIPLES.replace("**/*.py", "src/**/*.py", 1).replace("tests/", "test/")
    )
    done = run(repo, fake_vulture(tmp_path, []))
    assert done.returncode == 1
    assert "app/main.py" in done.stdout
    assert "source_globs" in done.stdout and "/alpha:update" in done.stdout


def test_R32_a_component_whose_globs_match_nothing_fails_beside_another(
    repo: Path, tmp_path: Path
):
    path = repo / "docs" / "alpha" / "principles.toml"
    jobs = """
[[components]]
name = "jobs"
path = "jobs"
source_globs = ["jobs/src/**/*.py"]
test_globs = ["jobs/tests/**/*.py"]
exclude_globs = []
"""
    path.write_text(PRINCIPLES + jobs)
    write(repo, "jobs/run.py")
    done = run(repo, fake_vulture(tmp_path, []))
    assert done.returncode == 1, done.stdout + done.stderr
    assert "jobs" in done.stdout and "jobs/run.py" in done.stdout
    assert "source_globs" in done.stdout and "/alpha:update" in done.stdout


def test_R32_vulture_runs_with_the_checks_own_settings(repo: Path, tmp_path: Path):
    assert run(repo, fake_vulture(tmp_path, [])).returncode == 0
    logged = (tmp_path / "vulture.log").read_text().splitlines()
    warnings, *args = logged[: logged.index("--")]
    assert warnings == "ignore"
    assert dict(zip(args[::2], args[1::2], strict=True)) == {
        "--config": os.devnull,  # not the project's pyproject.toml
        "--ignore-decorators": "@*",
        "--ignore-names": "pytest_*,main,__*__",
    }


@pytest.mark.parametrize(
    ("does", "says"),
    [
        (["echo 'app/main.py:1: invalid syntax at \"def (\"' >&2", "exit 1"], "def ("),
        # Dead code elsewhere makes vulture exit 3 over the same syntax error.
        (
            [
                "echo 'app/main.py:1: invalid syntax' >&2",
                "echo \"app/b.py:1: unused variable 'x' (60% confidence)\"",
                "exit 3",
            ],
            "invalid syntax",
        ),
        (["echo 'def old  # unused function'", "exit 3"], "def old"),
        (["echo \"app/b.py:1: unused gizmo 'x' (60% confidence)\"", "exit 3"], "gizmo"),
        (["exit 3"], "named no finding"),
        (["exit 1"], "it exited 1"),
        (["kill -9 $$"], "it exited -9"),
        (["printf 'caf\\351\\n'", "exit 3"], "caf\ufffd"),  # latin-1, so not UTF-8
    ],
)
def test_R32_a_failing_vulture_is_neither_a_pass_nor_a_finding(
    repo: Path, tmp_path: Path, does: list[str], says: str
):
    done = run(repo, fake_vulture(tmp_path, does))
    assert done.returncode == 1
    assert "vulture couldn't judge the code" in done.stdout
    assert says in done.stdout
    assert "then run the check again" in done.stdout
    assert "dead-code/" not in done.stdout


def test_R32_a_slow_vulture_fails(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    bindir = fake_vulture(tmp_path, ["exec sleep 30"])
    monkeypatch.setenv("PATH", bindir + os.pathsep + os.environ["PATH"])
    monkeypatch.setattr(dead_code, "TOOL_TIMEOUT", 0.2)
    monkeypatch.chdir(repo)
    assert dead_code.main() == 1
    assert "didn't finish in 0.2 s" in capsys.readouterr().out


def test_R32_a_missing_vulture_says_to_install_it(repo: Path, tmp_path: Path):
    only_git = tmp_path / "only-git"
    only_git.mkdir()
    (only_git / "git").symlink_to(shutil.which("git") or "git")
    done = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=repo,
        env={**os.environ, "PATH": str(only_git)},
        capture_output=True,
        text=True,
    )
    assert done.returncode == 1
    assert "vulture is not installed; run: mise install" in done.stdout


def test_R32_dead_code_runs_from_the_projects_root(repo: Path, tmp_path: Path):
    done = run(repo / "app", fake_vulture(tmp_path, []))
    assert done.returncode == 1
    assert "docs/alpha/principles.toml is missing" in done.stdout
    assert "from the project's root" in done.stdout


def test_R32_dead_code_outside_git_fails_with_a_fix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    (tmp_path / "docs" / "alpha").mkdir(parents=True)
    (tmp_path / "docs" / "alpha" / "principles.toml").write_text(PRINCIPLES)
    done = run(tmp_path, fake_vulture(tmp_path, []))
    assert done.returncode == 1
    assert "`git ls-files` failed" in done.stdout
    assert "Run the check from the root of a git repository" in done.stdout
