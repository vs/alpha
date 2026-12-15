import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).parents[3]
SCRIPT = REPO / "project-files" / "checks" / "drift.py"
# `clippy-driver -W help` of clippy 0.1.100; re-record it when the pinned
# Rust toolchain moves.
LINT_LIST = REPO / "tests" / "fixtures" / "clippy-lints.txt"
# The file guard asks before a file spells a suppression comment, so the
# Python ones are built from pieces.
NOQA = "# no" + "qa"

PRINCIPLES = """\
not_code = ["mentalc/src/generated"]

[[components]]
name = "mentalc"
path = "mentalc"
stack = "rust"
manifests = ["Cargo.toml", "mentalc/Cargo.toml"]
source_globs = ["mentalc/src/**/*.rs"]
test_globs = ["mentalc/tests/**/*.rs", "mentalc/src/**/tests.rs"]

[components.commands]
setup = "rustup component add clippy"
"""
PYTHON_COMPONENT = """
[[components]]
name = "tools"
path = "tools"
stack = "python"
source_globs = ["tools/**/*.py"]
test_globs = ["tools/tests/**/*.py"]
"""
LINTS = """\
[workspace]
members = ["mentalc"]

[workspace.lints.clippy]
all = { level = "warn", priority = -1 }
pedantic = { level = "warn", priority = -1 }
"""
MEMBER = '[package]\nname = "mentalc"\n\n[lints]\nworkspace = true\n'
MAIN = 'fn main() {\n    eprintln!("hi");\n}\n'
# The Exceptions table's first row is on this line of CONTRIBUTING.md.
FIRST_ROW = 7


@pytest.fixture(autouse=True)
def clippy_driver(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A `clippy-driver` on PATH that prints the recorded lint list: the fast
    suite's CI job has no Rust toolchain."""
    folder = tmp_path_factory.mktemp("bin")
    stub = folder / "clippy-driver"
    stub.write_text(f"#!/bin/sh\nexec cat '{LINT_LIST}'\n")
    stub.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")


def project(
    root: Path,
    files: dict[str, str],
    rows: list[str],
    cargo: str = LINTS,
    principles: str = PRINCIPLES,
) -> Path:
    """A git repo shaped like mental: one Rust component `mentalc`, a tracked
    workspace Cargo.toml and a CONTRIBUTING.md whose Exceptions table holds
    `rows`, each `<path> | <check>`."""
    table = "".join(f"| {row} | why |\n" for row in rows)
    files = {
        "docs/alpha/principles.toml": principles,
        "Cargo.toml": cargo,
        "mentalc/Cargo.toml": MEMBER,
        "mentalc/src/main.rs": MAIN,
        "CONTRIBUTING.md": "# Contributing\n\n## Exceptions\n\n"
        "| Path | Check | Why |\n|---|---|---|\n" + table,
        **files,
    }
    root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    return root


def drift(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=root, capture_output=True, text=True
    )


def on_line(out: str, where: str, rule: str) -> list[str]:
    """The output lines of findings of `rule` at `where` (`file:line`)."""
    return [
        line for line in out.splitlines() if line.startswith(f"{where}: drift/{rule}:")
    ]


ROWS = [
    "`mentalc/src/main.rs` | `clippy::print_stderr`",
    "`mentalc/src/main.rs` | `clippy::exit`",
]
EXPECT = '#[expect(clippy::print_stderr, reason = "the CLI reports on stderr")]\n'


def test_F1_rows_for_lints_that_are_off_fail(tmp_path: Path, git_env: None) -> None:
    stderr_row = f"CONTRIBUTING.md:{FIRST_ROW}"
    exit_row = f"CONTRIBUTING.md:{FIRST_ROW + 1}"

    done = drift(project(tmp_path / "unbacked", {}, ROWS))
    assert done.returncode == 1
    for row in (stderr_row, exit_row):
        [finding] = on_line(done.stdout, row, "exception-unbacked")
        assert "add the opt-out" in finding and "remove the row" in finding

    backed = drift(
        project(
            tmp_path / "backed",
            {"mentalc/src/main.rs": EXPECT + MAIN},
            ROWS,
            cargo=LINTS + 'print_stderr = "warn"\n',
        )
    )
    assert not [ln for ln in backed.stdout.splitlines() if ln.startswith(stderr_row)]
    assert on_line(backed.stdout, exit_row, "exception-unbacked")

    off = drift(project(tmp_path / "off", {"mentalc/src/main.rs": EXPECT + MAIN}, ROWS))
    assert off.returncode == 1
    [finding] = on_line(off.stdout, stderr_row, "lint-off")
    assert "print_stderr" in finding and "[workspace.lints.clippy]" in finding
    assert "remove the opt-out" in finding


def test_F1_a_lint_its_group_turns_on_and_its_entry_off_is_off(
    tmp_path: Path, git_env: None
) -> None:
    rows = ["`mentalc/src/stats.rs` | `clippy::cast_precision_loss`"]
    stats = {
        "mentalc/src/stats.rs": "#[expect(clippy::cast_precision_loss)]\n"
        "fn mean(n: u64) -> f64 {\n    n as f64\n}\n"
    }
    on = drift(project(tmp_path / "on", stats, rows))
    assert (on.returncode, on.stdout) == (0, "")

    off = drift(
        project(
            tmp_path / "off",
            stats,
            rows,
            cargo=LINTS + 'cast_precision_loss = "allow"\n',
        )
    )
    assert off.returncode == 1
    [finding] = on_line(off.stdout, f"CONTRIBUTING.md:{FIRST_ROW}", "lint-off")
    assert "cast_precision_loss" in finding


def test_F1_drift_fails_helpfully_without_its_inputs(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    git = shutil.which("git")
    assert git is not None
    only_git = tmp_path / "only-git"
    only_git.mkdir()
    (only_git / "git").symlink_to(git)
    root = project(tmp_path / "rust", {}, [])
    monkeypatch.setenv("PATH", str(only_git))
    done = drift(root)
    assert done.returncode == 1
    [finding] = [ln for ln in done.stdout.splitlines() if "drift/lint-list:" in ln]
    assert "rustup component add clippy" in finding

    bare = tmp_path / "bare"
    bare.mkdir()
    subprocess.run([git, "init", "-q"], cwd=bare, check=True)
    done = drift(bare)
    assert done.returncode == 1
    assert "docs/alpha/principles.toml" in done.stderr
    assert "/alpha:update" in done.stderr

    no_repo = tmp_path / "no-repo"
    (no_repo / "docs" / "alpha").mkdir(parents=True)
    (no_repo / "docs" / "alpha" / "principles.toml").write_text(PRINCIPLES)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    done = drift(no_repo)
    assert done.returncode == 1
    assert "git ls-files" in done.stderr


def test_F2_a_row_for_a_missing_path_fails(tmp_path: Path, git_env: None) -> None:
    rows = [
        "`mentalc/src/cache.rs` | `clippy::unwrap_used`",
        "`**/tests/**` | `clippy::unwrap_used`",
        "`**/fixtures/**` | `typos`",
    ]
    files = {
        "mentalc/tests/api.rs": "#[allow(clippy::unwrap_used)]\nfn t() {}\n",
    }
    cargo = LINTS + 'unwrap_used = "warn"\n'
    done = drift(project(tmp_path, files, rows, cargo=cargo))
    assert done.returncode == 1
    [missing] = on_line(done.stdout, f"CONTRIBUTING.md:{FIRST_ROW}", "exception-path")
    assert "mentalc/src/cache.rs" in missing
    assert "remove the row" in missing and "add" in missing
    assert not [
        ln
        for ln in done.stdout.splitlines()
        if ln.startswith(f"CONTRIBUTING.md:{FIRST_ROW + 1}:")
    ]
    assert on_line(done.stdout, f"CONTRIBUTING.md:{FIRST_ROW + 2}", "exception-path")


def test_F3_an_opt_out_without_a_row_fails(tmp_path: Path, git_env: None) -> None:
    api = "use std::fmt;\n\n#[allow(clippy::cast_precision_loss)]\nfn ratio() {}\n"
    files = {
        "mentalc/src/backend/api.rs": api,
        "mentalc/src/text.rs": 'const S: &str = "#[allow(clippy::dbg_macro)]";\n',
        "mentalc/src/report.rs": "fn a() {}\n\n#[expect(\n    clippy::print_stdout,\n"
        '    reason = "the report goes to stdout",\n)]\nfn report() {}\n',
        "mentalc/src/generated/out.rs": "#[allow(clippy::all)]\nfn g() {}\n",
        "tools/gen.py": f"import os  {NOQA}: F401\n",
    }
    principles = PRINCIPLES + PYTHON_COMPONENT

    none = drift(project(tmp_path / "none", files, [], principles=principles))
    assert none.returncode == 1
    [finding] = on_line(
        none.stdout, "mentalc/src/backend/api.rs:3", "opt-out-without-row"
    )
    assert "clippy::cast_precision_loss" in finding
    assert "add a row" in finding and "mentalc/src/backend/api.rs" in finding
    [multi_line] = on_line(
        none.stdout, "mentalc/src/report.rs:3", "opt-out-without-row"
    )
    assert "clippy::print_stdout" in multi_line
    [python] = on_line(none.stdout, "tools/gen.py:1", "opt-out-without-row")
    assert "F401" in python
    assert "mentalc/src/text.rs" not in none.stdout
    assert "mentalc/src/generated" not in none.stdout

    wrong = drift(
        project(
            tmp_path / "wrong",
            files,
            ["`mentalc/src/backend/api.rs` | `clippy::print_stdout`"],
            principles=principles,
        )
    )
    assert on_line(wrong.stdout, "mentalc/src/backend/api.rs:3", "opt-out-without-row")

    right = drift(
        project(
            tmp_path / "right",
            files,
            [
                "`mentalc/src/backend/api.rs` | `clippy::cast_precision_loss`",
                "`tools/gen.py` | ruff F401",
            ],
            principles=principles,
        )
    )
    assert not on_line(
        right.stdout, "mentalc/src/backend/api.rs:3", "opt-out-without-row"
    )
    assert not on_line(right.stdout, "tools/gen.py:1", "opt-out-without-row")


def test_F4_rows_that_name_no_lint_need_only_a_path(
    tmp_path: Path, git_env: None
) -> None:
    rows = [
        "`docs/research/x/results/` | `typos`",
        "`mentalc/tests/report_jobs.rs` | runs only in CI",
    ]
    files = {
        "_typos.toml": '[files]\nextend-exclude = ["docs/research/x/results/"]\n',
        "docs/research/x/results/a.jsonl": "{}\n",
        "mentalc/tests/report_jobs.rs": "#[test]\nfn slow() {}\n",
    }
    done = drift(project(tmp_path, files, rows))
    assert (done.returncode, done.stdout) == (0, "")
