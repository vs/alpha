import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import consistency as checks
import pytest
from helpers import SCENARIOS, generated_repo, track_latin1_name

from alpha.answers import load_answers
from alpha.render import area_docs

REPO = Path(__file__).parents[3]
SCRIPT = REPO / "project-files" / "checks" / "consistency.py"
# `clippy-driver -W help` of clippy 0.1.100; re-record it when the pinned
# Rust toolchain moves.
LINT_LIST = REPO / "tests" / "fixtures" / "clippy-lints.txt"
# The file guard asks before a file spells an opt-out comment, so the
# Python ones are built from pieces.
NOQA = "# no" + "qa"

MENTALC = """\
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
PRINCIPLES = MENTALC + '\n[docs_map]\n"mentalc/src/**" = ["CONTRIBUTING.md"]\n'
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
    cargo: str | None = LINTS,
    principles: str = PRINCIPLES,
) -> Path:
    """A git repo shaped like mental: one Rust component `mentalc`, a tracked
    workspace Cargo.toml and a CONTRIBUTING.md whose Exceptions table holds
    `rows`, each `<path> | <check>`. With `cargo` None, no Cargo.toml."""
    table = "".join(f"| {row} | why |\n" for row in rows)
    manifests = (
        {} if cargo is None else {"Cargo.toml": cargo, "mentalc/Cargo.toml": MEMBER}
    )
    files = {
        "docs/alpha/principles.toml": principles,
        **manifests,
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


def consistency(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=root, capture_output=True, text=True
    )


def on_line(out: str, where: str, rule: str) -> list[str]:
    """The output lines of findings of `rule` at `where` (`file:line`)."""
    return [
        line
        for line in out.splitlines()
        if line.startswith(f"{where}: consistency/{rule}:")
    ]


ROWS = [
    "`mentalc/src/main.rs` | `clippy::print_stderr`",
    "`mentalc/src/main.rs` | `clippy::exit`",
]
EXPECT = '#[expect(clippy::print_stderr, reason = "the CLI reports on stderr")]\n'


def test_R29_F1_rows_for_lints_that_are_off_fail(tmp_path: Path, git_env: None) -> None:
    stderr_row = f"CONTRIBUTING.md:{FIRST_ROW}"
    exit_row = f"CONTRIBUTING.md:{FIRST_ROW + 1}"

    done = consistency(project(tmp_path / "unbacked", {}, ROWS))
    assert done.returncode == 1
    for row in (stderr_row, exit_row):
        [finding] = on_line(done.stdout, row, "exception-unbacked")
        assert "add the opt-out" in finding and "remove the row" in finding

    backed = consistency(
        project(
            tmp_path / "backed",
            {"mentalc/src/main.rs": EXPECT + MAIN},
            ROWS,
            cargo=LINTS + 'print_stderr = "warn"\n',
        )
    )
    assert not [ln for ln in backed.stdout.splitlines() if ln.startswith(stderr_row)]
    assert on_line(backed.stdout, exit_row, "exception-unbacked")

    off = consistency(
        project(tmp_path / "off", {"mentalc/src/main.rs": EXPECT + MAIN}, ROWS)
    )
    assert off.returncode == 1
    [finding] = on_line(off.stdout, stderr_row, "lint-off")
    assert "print_stderr" in finding and "[workspace.lints.clippy]" in finding
    assert "remove the opt-out" in finding


def test_R29_F1_a_lint_its_group_turns_on_and_its_entry_off_is_off(
    tmp_path: Path, git_env: None
) -> None:
    rows = ["`mentalc/src/stats.rs` | `clippy::cast_precision_loss`"]
    stats = {
        "mentalc/src/stats.rs": "#[expect(clippy::cast_precision_loss)]\n"
        "fn mean(n: u64) -> f64 {\n    n as f64\n}\n"
    }
    on = consistency(project(tmp_path / "on", stats, rows))
    assert (on.returncode, on.stdout) == (0, "")

    off = consistency(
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


def test_R29_F1_consistency_fails_helpfully_without_its_inputs(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    git = shutil.which("git")
    assert git is not None
    only_git = tmp_path / "only-git"
    only_git.mkdir()
    (only_git / "git").symlink_to(git)
    root = project(tmp_path / "rust", {}, [])
    monkeypatch.setenv("PATH", str(only_git))
    done = consistency(root)
    assert done.returncode == 1
    [finding] = [
        ln for ln in done.stdout.splitlines() if "consistency/lint-list:" in ln
    ]
    assert "rustup component add clippy" in finding

    broken = tmp_path / "broken-clippy"
    broken.mkdir()
    (broken / "clippy-driver").write_text("#!/bin/sh\necho no toolchain >&2\nexit 1\n")
    (broken / "clippy-driver").chmod(0o755)
    root = project(
        tmp_path / "broken", {"mentalc/src/main.rs": EXPECT + MAIN}, ROWS[:1]
    )
    monkeypatch.setenv("PATH", f"{broken}{os.pathsep}{only_git}")
    done = consistency(root)
    assert done.returncode == 1
    [finding] = done.stdout.splitlines()
    assert "consistency/lint-list:" in finding and "no toolchain" in finding

    bare = tmp_path / "bare"
    bare.mkdir()
    subprocess.run([git, "init", "-q"], cwd=bare, check=True)
    done = consistency(bare)
    assert done.returncode == 1
    assert "docs/alpha/principles.toml" in done.stderr
    assert "/alpha:update" in done.stderr

    no_repo = tmp_path / "no-repo"
    (no_repo / "docs" / "alpha").mkdir(parents=True)
    (no_repo / "docs" / "alpha" / "principles.toml").write_text(PRINCIPLES)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    done = consistency(no_repo)
    assert done.returncode == 1
    assert "git ls-files" in done.stderr
    assert "from the root of a git repository" in done.stderr


def test_R29_F2_a_row_for_a_missing_path_fails(tmp_path: Path, git_env: None) -> None:
    rows = [
        "`mentalc/src/cache.rs` | `clippy::unwrap_used`",
        "`**/tests/**` | `clippy::unwrap_used`",
        "`**/fixtures/**` | `typos`",
        "`mentalc/build.rs`, `mentalc/src/main.rs` | generated at build time",
        "`mentalc/tests/api.rs::reads_all` | runs only in CI",
        "`mentalc/build.rs`, `mentalc/src/gone.rs` | generated at build time",
    ]
    files = {
        "mentalc/tests/api.rs": "#[allow(clippy::unwrap_used)]\nfn t() {}\n",
        "mentalc/build.rs": "fn main() {}\n",
    }
    cargo = LINTS + 'unwrap_used = "warn"\n'
    done = consistency(project(tmp_path, files, rows, cargo=cargo))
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
    for n in (FIRST_ROW + 3, FIRST_ROW + 4):
        assert f"CONTRIBUTING.md:{n}:" not in done.stdout
    [gone] = on_line(done.stdout, f"CONTRIBUTING.md:{FIRST_ROW + 5}", "exception-path")
    assert "mentalc/src/gone.rs" in gone and "mentalc/build.rs" not in gone
    assert "remove it from the row" in gone


def test_R29_F3_an_opt_out_without_a_row_fails(tmp_path: Path, git_env: None) -> None:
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

    none = consistency(project(tmp_path / "none", files, [], principles=principles))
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

    wrong = consistency(
        project(
            tmp_path / "wrong",
            files,
            ["`mentalc/src/backend/api.rs` | `clippy::print_stdout`"],
            principles=principles,
        )
    )
    assert on_line(wrong.stdout, "mentalc/src/backend/api.rs:3", "opt-out-without-row")

    right = consistency(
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


def test_R29_F4_rows_that_name_no_lint_need_only_a_path(
    tmp_path: Path, git_env: None
) -> None:
    rows = [
        "`docs/research/x/results/` | `typos`",
        "`mentalc/tests/report_jobs.rs` | heavy tests run in CI "
        "([T19](docs/guidelines/testing.md#t19))",
        "`mentalc/src/main.rs` | deprecated",
        "`mentalc/src/main.rs` | `consistency/dead-citation`",
    ]
    files = {
        "_typos.toml": '[files]\nextend-exclude = ["docs/research/x/results/"]\n',
        "docs/research/x/results/a.jsonl": "{}\n",
        "mentalc/tests/report_jobs.rs": "#[test]\nfn slow() {}\n",
    }
    done = consistency(project(tmp_path, files, rows))
    assert (done.returncode, done.stdout) == (0, "")


PYPROJECT = '[tool.ruff.lint.per-file-ignores]\n"tools/gen.py" = ["F401"]\n'


def test_R29_F1_a_config_file_backs_a_row_and_a_manifest_does_not(
    tmp_path: Path, git_env: None
) -> None:
    rows = [
        "`tools/gen.py` | ruff F401",
        "`tools/other.py`, `tools/gen.py` | ruff F401",
        "`mentalc/` | `clippy::print_stderr`",
        "`mentalc/src/main.rs` | `dead_code`",
        "`mentalc/src/lib.rs` | `clippy::print_stdout` (the CLI's report)",
        "`web/a.ts` | `@typescript-eslint/no-explicit-any`",
    ]
    files = {
        "tools/gen.py": "import os\n",
        "tools/other.py": "import os\n",
        "pyproject.toml": PYPROJECT,
        "mentalc/src/lib.rs": "fn report() {}\n",
        "clippy.toml": "# mentalc/src/lib.rs may print_stdout\n",
        "web/a.ts": "const x: any = 1;\n",
    }
    principles = PRINCIPLES + PYTHON_COMPONENT
    cargo = LINTS + 'print_stderr = "warn"\nprint_stdout = "warn"\n'
    done = consistency(project(tmp_path / "a", files, rows, cargo, principles))
    for n in (FIRST_ROW, FIRST_ROW + 1):
        assert f"CONTRIBUTING.md:{n}:" not in done.stdout
    for n in range(FIRST_ROW + 2, FIRST_ROW + 6):
        assert on_line(done.stdout, f"CONTRIBUTING.md:{n}", "exception-unbacked")
    [quoted] = on_line(
        done.stdout, f"CONTRIBUTING.md:{FIRST_ROW + 4}", "exception-unbacked"
    )
    assert (
        "excuses `clippy::print_stdout` (the CLI's report) in `mentalc/src/lib.rs`,"
        in quoted
    )

    files["pyproject.toml"] = "[tool.ruff]\n"
    done = consistency(project(tmp_path / "b", files, rows[:1], cargo, principles))
    assert on_line(done.stdout, f"CONTRIBUTING.md:{FIRST_ROW}", "exception-unbacked")


WORKSPACE = '[workspace]\nmembers = ["mentalc"]\n'
MEMBER_LINTS = '[package]\nname = "mentalc"\n\n[lints.clippy]\nprint_stderr = "warn"\n'


@pytest.mark.parametrize(
    ("cargo", "files", "lint", "off"),
    [
        pytest.param(WORKSPACE, {}, "clippy::needless_return", None, id="default"),
        pytest.param(
            WORKSPACE + '[workspace.lints.clippy]\nall = "allow"\n',
            {},
            "clippy::needless_return",
            '`needless_return = "warn"`',
            id="all-is-default",
        ),
        pytest.param(
            LINTS,
            {"mentalc/src/main.rs": "#![warn(clippy::print_stderr)]\n" + MAIN},
            "clippy::print_stderr",
            None,
            id="crate-attribute",
        ),
        pytest.param(
            LINTS,
            {"mentalc/src/main.rs": "#![warn(missing_docs)]\n" + MAIN},
            "missing_docs",
            None,
            id="rustc-crate-attribute",
        ),
        pytest.param(
            WORKSPACE,
            {"mentalc/Cargo.toml": MEMBER_LINTS},
            "clippy::print_stderr",
            None,
            id="member-table",
        ),
        pytest.param(
            LINTS + 'print_stderr = "allow"\n',
            {"mentalc/Cargo.toml": MEMBER_LINTS},
            "clippy::print_stderr",
            None,
            id="strongest-level",
        ),
        pytest.param(LINTS, {}, "dead_code", None, id="rustc-default"),
        pytest.param(
            LINTS + '\n[workspace.lints.rust]\ndead_code = "allow"\n',
            {},
            "dead_code",
            "`[workspace.lints.rust]`",
            id="rustc-table",
        ),
        pytest.param(
            LINTS,
            {},
            "clippy::disallowed_methods",
            "`disallowed-methods` in clippy.toml",
            id="disallowed-unlisted",
        ),
        pytest.param(
            LINTS,
            {"clippy.toml": 'disallowed-methods = ["std::env::var"]\n'},
            "clippy::disallowed_methods",
            None,
            id="disallowed-listed",
        ),
        pytest.param(
            '[package]\nname = "root"\n',
            {"rust/Cargo.toml": "[workspace]\nmembers = []\n"},
            "clippy::print_stderr",
            "`[workspace.lints.clippy]` of `rust/Cargo.toml`",
            id="workspace-home",
        ),
        pytest.param(
            WORKSPACE
            + "[workspace.lints.clippy]\n"
            + 'all = { level = "allow", priority = -1 }\nstyle = "warn"\n',
            {},
            "clippy::needless_return",
            None,
            id="any-set-group",
        ),
        pytest.param(
            WORKSPACE + '[workspace.lints.clippy]\nall = "allow"\n',
            {},
            "needless_return",
            '`[workspace.lints.clippy]` of `Cargo.toml` (`needless_return = "warn"`)',
            id="bare-clippy-name",
        ),
        pytest.param(
            WORKSPACE
            + '[workspace.lints.clippy]\nall = "allow"\n\n'
            + '[workspace.lints.rust]\nneedless_return = "warn"\n',
            {},
            "needless_return",
            '`[workspace.lints.clippy]` of `Cargo.toml` (`needless_return = "warn"`)',
            id="clippy-lint-in-rust-table",
        ),
        pytest.param(
            None,
            {},
            "clippy::print_stderr",
            "CONTRIBUTING.md:7: consistency/lint-off: `clippy::print_stderr` is off, "
            "so the opt-out the row excuses suppresses nothing: this project tracks "
            "no Cargo.toml to turn it on in, so remove the opt-out and the row.",
            id="no-manifest",
        ),
    ],
)
def test_R29_F1_which_rust_lints_are_on(
    tmp_path: Path,
    git_env: None,
    cargo: str | None,
    files: dict[str, str],
    lint: str,
    off: str | None,
) -> None:
    opt_out = {"mentalc/src/x.rs": f"#[expect({lint})]\nfn x() {{}}\n"}
    rows = [f"`mentalc/src/x.rs` | `{lint}`"]
    done = consistency(project(tmp_path, {**opt_out, **files}, rows, cargo))
    if off is None:
        assert (done.returncode, done.stdout) == (0, "")
    else:
        [finding] = on_line(done.stdout, f"CONTRIBUTING.md:{FIRST_ROW}", "lint-off")
        assert off in finding


def test_R29_F3_consistency_reads_only_the_code_it_should(
    tmp_path: Path, git_env: None
) -> None:
    root_component = (
        '\n[[components]]\nname = "kit"\npath = "."\nsource_globs = ["**/*.py"]\n'
    )
    rows = [
        "`docs/notes.md` | ruff F401",
        "`mentalc/src/old.rs` | runs only in CI",
        "`mentalc/src/new.rs` | runs only in CI",
    ]
    files = {
        ".claude/alpha/hooks/x.py": f"import os  {NOQA}: F401\n",
        "docs/notes.md": f"Write `import os  {NOQA}: F401` for a re-export.\n",
        "web/a.ts": "// " + "eslint-" + "disable-next-line no-console\n",
        "mentalc/src/old.rs": "fn old() {}\n",
    }
    root = project(tmp_path, files, rows, principles=PRINCIPLES + root_component)
    (root / "mentalc/src/old.rs").unlink()
    (root / "mentalc/src/new.rs").write_text("fn new() {}\n")
    done = consistency(root)
    assert done.returncode == 1
    assert on_line(done.stdout, f"CONTRIBUTING.md:{FIRST_ROW}", "exception-unbacked")
    [old] = on_line(done.stdout, f"CONTRIBUTING.md:{FIRST_ROW + 1}", "exception-path")
    assert "mentalc/src/old.rs" in old
    assert f"CONTRIBUTING.md:{FIRST_ROW + 2}:" not in done.stdout
    assert len(done.stdout.splitlines()) == 2


def findings(out: str) -> list[str]:
    """The output's finding lines, without its notes."""
    return [line for line in out.splitlines() if ": consistency/" in line]


CLAIMS = """\
# Guidelines

## G1. A trait has two implementations

- **Enforced by:** `traits_have_two_impls`, `disallowed-types`, `mentalc/tests/graph.rs`
- **Enforced by:** reviewer.
- Enforced by: ESLint `@typescript-eslint/no-explicit-any` in `eslint.config.js`
- **Enforced by** clippy `needless_return` and `clippy::pedantic`; `mentalc/src/`
- **Enforced by:** `main` in `src/main.rs`, `mentalc/src/main.rs:2`, `src/main.rs:2`
- **Enforced by:** the `collisions` fixtures in `tests/fixtures/collisions/`
- **Enforced by:** `mentalc::cache::tests::evicts_stale`, `check:docs`, `Makefile:2`
"""
ESLINT = (
    'export default [{ rules: { "@typescript-eslint/no-explicit-any": "error" } }];\n'
)


def test_R29_F5_enforced_by_names_must_exist(tmp_path: Path, git_env: None) -> None:
    unbuilt = "- **Enforced by:** `traits_have_two_impls`, `no_such_lint_or_test`\n"
    files = {
        "docs/guidelines/README.md": CLAIMS,
        "eslint.config.js": ESLINT,
        "docs/alpha/features/2026-01-01-traits/specification.md": unbuilt,
        "CHANGELOG.md": unbuilt,
        "mentalc/src/generated/README.md": unbuilt,
        ".claude/alpha/hooks/tidy.py": "def traits_have_two_impls(): ...\n",
        "mentalc/tests/fixtures/collisions/a.json": "{}\n",
        "mentalc/src/lib.rs": "// Enforced by: `mentalc/tests/missing.rs`\n",
    }
    done = consistency(project(tmp_path / "unbuilt", files, []))
    assert done.returncode == 1
    claim, crate_path = findings(done.stdout)
    assert claim.startswith("docs/guidelines/README.md:5: consistency/enforced-by:")
    assert "`traits_have_two_impls`" in claim and "`disallowed-types`" in claim
    assert "no tracked file matches `mentalc/tests/graph.rs`" in claim
    assert "reword" in claim
    assert crate_path.startswith(
        "docs/guidelines/README.md:11: consistency/enforced-by:"
    )
    assert "`mentalc::cache::tests::evicts_stale`" in crate_path
    assert "`check:docs`" in crate_path and "`Makefile:2`" in crate_path

    built = {
        **files,
        "mentalc/tests/tidy.rs": "#[test]\nfn traits_have_two_impls() {}\n",
        "mentalc/tests/graph.rs": "#[test]\nfn one_way() {}\n",
        "clippy.toml": 'disallowed-types = ["std::collections::HashMap"]\n',
        "mentalc/src/cache.rs": "mod tests {\n    fn evicts_stale() {}\n}\n",
        "mise.toml": '[tasks."check:docs"]\nrun = "python3 consistency.py"\n',
        "Makefile": "check:\n\tmise run check\n",
    }
    done = consistency(project(tmp_path / "built", built, []))
    assert (done.returncode, done.stdout) == (0, "")

    partial = {
        "docs/guidelines/README.md": "- Enforced by: `collision`, `ollisions`\n",
        "mentalc/tests/fixtures/collisions/a.json": "{}\n",
    }
    done = consistency(project(tmp_path / "partial", partial, []))
    [claim] = findings(done.stdout)
    assert "`collision`" in claim and "`ollisions`" in claim


def test_R29_F5_a_quoted_claim_is_no_claim(tmp_path: Path, git_env: None) -> None:
    doc = (
        "A line with no backticked name (`Enforced by: reviewer`) passes.\n"
        "Report each `Enforced by` line, as `Audit: <target>` says.\n"
        "``Enforced by: `x` `` is the claim's form.\n"
        "The form is `Enforced by: reviewer`; Enforced by: `no_such_check`\n"
        "``Enforced by: `x` `` and Enforced by: `no_such_a`\n"
        "``Enforced by: `no_such_f`\n"
    )
    done = consistency(project(tmp_path, {"docs/guidelines/README.md": doc}, []))
    assert done.returncode == 1
    beside_single, beside_double, after_unclosed = findings(done.stdout)
    assert beside_single.startswith(
        "docs/guidelines/README.md:4: consistency/enforced-by:"
    )
    assert "`no_such_check`" in beside_single and "reviewer" not in beside_single
    assert beside_double.startswith(
        "docs/guidelines/README.md:5: consistency/enforced-by:"
    )
    assert "(no file but Markdown holds `no_such_a`)" in beside_double
    assert after_unclosed.startswith(
        "docs/guidelines/README.md:6: consistency/enforced-by:"
    )
    assert "(no file but Markdown holds `no_such_f`)" in after_unclosed


def test_R29_F6_docs_map_entries_must_match_files(
    tmp_path: Path, git_env: None
) -> None:
    mapped = (
        '"mentalc/src/mcp.rs" = ["docs/specification.md"]\n'
        '"mentalc/src/cli.rs" = ["docs/specification.md"]\n'
        '"mentalc/src/main.rs" = ["docs/gone.md"]\n'
    )
    principles = MENTALC + "\n[docs_map]\n" + mapped
    lines = principles.splitlines()
    files = {"mentalc/src/cli.rs": "fn cli() {}\n", "docs/specification.md": "# S\n"}
    done = consistency(project(tmp_path / "dead", files, [], principles=principles))
    assert done.returncode == 1
    key_line = lines.index(mapped.splitlines()[0]) + 1
    [key] = on_line(done.stdout, f"docs/alpha/principles.toml:{key_line}", "docs-map")
    assert "`mentalc/src/mcp.rs`" in key
    assert "documentation.mappings" in key and "/alpha:update" in key
    assert "drop it" in key and "write the doc" not in key
    doc_line = lines.index(mapped.splitlines()[2]) + 1
    [doc] = on_line(done.stdout, f"docs/alpha/principles.toml:{doc_line}", "docs-map")
    assert "`docs/gone.md`" in doc
    assert "write the doc the entry names (`docs/gone.md`)" in doc
    assert "documentation.mappings" in doc and "drop it" not in doc
    assert len(findings(done.stdout)) == 2

    mentalvm = (
        '\n[[components]]\nname = "mentalvm"\npath = "mentalvm"\nstack = "rust"\n'
        'source_globs = ["mentalvm/src/**/*.rs"]\n'
    )
    mapped = '\n[docs_map]\n"mentalc/src/**" = ["docs/specification.md"]\n'
    principles = MENTALC + mentalvm + mapped
    files = {"mentalvm/src/lib.rs": "fn vm() {}\n", "docs/specification.md": "# S\n"}
    done = consistency(project(tmp_path / "unmapped", files, [], principles=principles))
    assert done.returncode == 0
    [note] = done.stdout.splitlines()
    assert note.startswith("note: mentalvm has no docs mapping")
    assert "/alpha:update" in note


def test_R29_F6_a_mapping_for_code_not_written_yet_is_a_note(
    tmp_path: Path, git_env: None
) -> None:
    """A new project maps code it hasn't written yet: with neither the key nor
    its docs matching a file, nothing disagrees."""
    mapped = '\n[docs_map]\n"mentalc/src/routes/**" = ["docs/guide/**"]\n'
    done = consistency(project(tmp_path, {}, [], principles=MENTALC + mapped))
    assert done.returncode == 0, done.stdout
    assert done.stdout.splitlines() == [
        "note: the docs map entry `mentalc/src/routes/**` matches no tracked "
        "file yet: it maps code not written yet.",
        "note: mentalc has no docs mapping: no docs map key matches its source "
        "files, so a change to them never asks for a docs update; map them with "
        "/alpha:update (`documentation.mappings`).",
    ]


def test_R29_F6_each_entry_is_judged_by_its_own_code(
    tmp_path: Path, git_env: None
) -> None:
    """Two entries share a doc glob, as web-ts-plus-python-api's routes and
    pages do: once a route and its guide exist, the pages entry still maps
    code not written yet. A literal key names one file, which must exist."""
    mapped = (
        "\n[docs_map]\n"
        '"mentalc/src/routes/**" = ["docs/guide/**"]\n'
        '"mentalc/src/pages/**" = ["docs/guide/**"]\n'
        '"mentalc/src/mcp.rs" = ["docs/mcp.md"]\n'
    )
    principles = MENTALC + mapped
    lines = principles.splitlines()
    routes, pages, mcp = (lines.index(m) + 1 for m in mapped.splitlines()[2:])
    files = {"mentalc/src/routes/users.rs": "fn users() {}\n"}
    done = consistency(
        project(tmp_path / "undocumented", files, [], principles=principles)
    )
    assert done.returncode == 1
    [guide] = on_line(done.stdout, f"docs/alpha/principles.toml:{routes}", "docs-map")
    assert "write the doc the entry names (`docs/guide/**`)" in guide
    [literal] = on_line(done.stdout, f"docs/alpha/principles.toml:{mcp}", "docs-map")
    assert "`mentalc/src/mcp.rs`" in literal and "`docs/mcp.md`" in literal
    assert len(findings(done.stdout)) == 2
    assert not on_line(done.stdout, f"docs/alpha/principles.toml:{pages}", "docs-map")
    assert (
        "note: the docs map entry `mentalc/src/pages/**` matches no tracked "
        "file yet: it maps code not written yet."
    ) in done.stdout.splitlines()

    files = {
        **files,
        "docs/guide/users.md": "# Users\n",
        "mentalc/src/mcp.rs": "fn mcp() {}\n",
        "docs/mcp.md": "# MCP\n",
    }
    done = consistency(
        project(tmp_path / "documented", files, [], principles=principles)
    )
    assert done.returncode == 0, done.stdout
    assert findings(done.stdout) == []


MODEL = """
[[components]]
name = "model"
path = "model"
stack = "rust"
source_globs = ["model/src/**/*.rs"]
test_globs = ["model/tests/**/*.rs"]
"""
CITING = {
    "model/tests/format.rs": "/// Reads the sample\n"
    "/// (`docs/plans/milestone-3-sample.md`).\n#[test]\nfn reads() {\n"
    '    let _ = std::fs::read("docs/plans/milestone-3-sample.md");\n}\n',
    ".betterleaksignore": "# A test key (review 2027-06-01)\n"
    "docs/research/r/results/a.jsonl.gz:generic-password:8004\n",
    ".gitignore": "docs/local/\n",
    "tools.toml": 'pages = "docs/areas/<area>.md"\nnotes = "docs/local/notes.md"\n'
    'spec = "docs/specification.md"\nguides = "docs/guides/."\n'
    'shell = "docs/areas/$AREA/x.md"\nboth = "docs/areas/{a,b}.md"\n'
    'every = "docs/areas/*.md"\nup = "docs/../../etc/passwd"\n',
    "docs/specification.md": "# Spec\n",
    "docs/guides/setup.md": "# Setup\n",
}
CITING_PRINCIPLES = (
    PRINCIPLES.replace(
        'not_code = ["mentalc/src/generated"]',
        'not_code = ["mentalc/src/generated", "docs/research/old"]',
    )
    + MODEL
)


def test_R29_F7_citations_of_deleted_docs_fail(tmp_path: Path, git_env: None) -> None:
    done = consistency(project(tmp_path, CITING, [], principles=CITING_PRINCIPLES))
    assert done.returncode == 1
    [comment, entry] = findings(done.stdout)
    assert comment.startswith(".betterleaksignore:2: consistency/dead-citation:")
    assert "`docs/research/r/results/a.jsonl.gz`" in comment
    assert entry.startswith("model/tests/format.rs:2: consistency/dead-citation:")
    assert "`docs/plans/milestone-3-sample.md`" in entry
    assert "remove the citation" in entry

    linked = {
        "handbook/a.md": "# A\n",
        "docs/notes": "a file, not a folder\n",
        ".gitignore": "docs/build\n",
        "tools.toml": 'see = "docs/handbook/a.md"\nbuilt = "docs/build/a.md"\n'
        'out = "docs/build"\nnote = "docs/notes/a.md"\nsub = "docs/sub/a.md"\n'
        f'long = "docs/{"a" * 300}"\n',
    }
    root = project(tmp_path / "linked", linked, [])
    (root / "docs" / "handbook").symlink_to("../handbook")
    (root / "docs" / "build").symlink_to("../handbook")
    (root / "docs" / "sub").mkdir()
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    submodule = ["git", "update-index", "--add", "--cacheinfo"]
    subprocess.run([*submodule, f"160000,{'1' * 40},docs/sub"], cwd=root, check=True)
    done = consistency(root)
    assert (done.returncode, done.stderr) == (1, "")
    [note, long] = findings(done.stdout)
    assert note.startswith("tools.toml:4: consistency/dead-citation: `docs/notes/a.md`")
    assert long.startswith(
        f"tools.toml:6: consistency/dead-citation: `docs/{'a' * 300}`"
    )


def test_R29_F8_a_row_excuses_one_path_and_rule(tmp_path: Path, git_env: None) -> None:
    rows = [
        "`model/tests/format.rs` | `consistency/dead-citation`",
        "`.betterleaksignore` | `consistency/enforced-by`",
    ]
    done = consistency(project(tmp_path, CITING, rows, principles=CITING_PRINCIPLES))
    assert done.returncode == 1
    [left] = findings(done.stdout)
    assert left.startswith(".betterleaksignore:2: consistency/dead-citation:")


def test_R29_consistency_runs_within_its_budget() -> None:
    start = time.monotonic()
    subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert time.monotonic() - start < 2


def table(header: str, *rows: str) -> str:
    """A specification whose one table, under `header`, holds `rows`, the
    first on line 7."""
    return f"# Spec\n\n## Section\n\n{header}\n|---|---|---|---|\n" + "".join(
        f"{row}\n" for row in rows
    )


def glossary(*rows: str) -> str:
    return table("| Term | Meaning | Avoid | Code |", *rows)


def requirements(*rows: str) -> str:
    return table("| ID | Requirement | Acceptance check | Test |", *rows)


GLOSSARY_ROW = 7
REQUIREMENT_ROW = 7


def test_R29_an_avoided_word_is_a_finding(tmp_path: Path, git_env: None) -> None:
    files = {
        "docs/specification.md": glossary(
            "| component | A part. | module | |",
            "| compliance step | One step. | plan step | |",
        ),
        "docs/guide.md": "# Guide\n\neach module has a recipe\n\n"
        "```sh\nmodule list\n```\n\nA plan step, in `module` order.\n"
        "Each plan has its tasks.\n"
        "See [the guide](module.md) or https://example.com/module.\n",
        "docs/modules/a.md": "A part.\n",
        "docs/alpha/features/2026-01-01-x/specification.md": glossary(
            "| ledger | A record. | recipe | |"
        ),
        "tools/build.py": "import importlib\n\n\n"
        'def module_recipe():\n    """Build each module."""\n'
        '    return importlib.import_module("x"), "module"\n'
        "# module list\nMODULE_DIR = 1\n",
        "tools/module_x.py": "x = 1\n",
        "tools.toml": 'name = "module"\n# module list\n',
        "web/a.ts": 'export const nextPlanStep = 1;\nconst label = "a // module";\n'
        "// two modules\n",
        "mentalc/src/lib.rs": "/* the module\n   tree */\nfn load() {}\n",
        "mentalc/src/generated/module.rs": "// module\n",
        ".claude/alpha/module.md": "module\n",
    }
    done = consistency(project(tmp_path, files, [], cargo=None))
    assert done.returncode == 1
    found = [
        line.split(": consistency/")[0]
        for line in findings(done.stdout)
        if ": consistency/avoided-term:" in line
    ]
    assert found == [
        "docs/guide.md:3",
        "docs/guide.md:9",
        "docs/modules/:1",
        "mentalc/src/lib.rs:1",
        "tools.toml:2",
        "tools/build.py:4",
        "tools/build.py:5",
        "tools/build.py:7",
        "tools/build.py:8",
        "tools/module_x.py:1",
        "web/a.ts:1",
        "web/a.ts:3",
    ]
    [line] = on_line(done.stdout, "docs/guide.md:3", "avoided-term")
    assert "`module`" in line and "`component`" in line


def rendered_glossary(tmp_path: Path, *terms: dict[str, object]) -> str:
    """The glossary alpha writes from answers holding `terms`."""
    data = json.loads((REPO / "tests/fixtures/answers/valid/project.json").read_text())
    data["architecture"]["glossary"] = terms
    path = tmp_path / "answers.json"
    path.write_text(json.dumps(data))
    text = area_docs.glossary(load_answers(path), {"principles": []})
    assert text is not None
    return text


def test_R29_a_projects_avoided_word_is_a_finding(
    tmp_path: Path, git_env: None
) -> None:
    glossary = rendered_glossary(
        tmp_path,
        {
            "term": "input|output",
            "meaning": "What moves.",
            "avoid": ["module", "don't-care", "in|out"],
            "code": ["build"],
        },
        {"term": "план", "meaning": "A plan.", "avoid": ["схема"]},
    )
    files = {
        "docs/alpha/glossary.md": glossary,
        "docs/guide.md": "Each input|output is a план.\nTwo modules.\n"
        "A don't-care.\nAn in|out.\nОдна схема.\nA pattern.\n",
        "tools/build.py": "def build():\n    pass\n",
    }
    done = consistency(project(tmp_path / "theirs", files, [], cargo=None))
    found = [line.split(": `")[0] for line in findings(done.stdout)]
    assert found == [
        f"docs/guide.md:{n}: consistency/avoided-term" for n in (2, 3, 4, 5)
    ]
    assert "`in|out`" in done.stdout and "write `input|output` instead" in done.stdout


@pytest.mark.parametrize("scenario", sorted(p.stem for p in SCENARIOS.glob("*.json")))
def test_R29_the_guides_avoided_words_are_in_no_doc_alpha_writes(
    tmp_path: Path, git_env: None, scenario: str
) -> None:
    guide = (REPO / "skills/install/areas/architecture.md").read_text()
    [line] = [
        x
        for x in guide.splitlines()
        if x.startswith("- `architecture.glossary[].avoid`")
    ]
    words = json.loads(line.split("such as `")[1].split("`")[0])
    assert len(words) == 2

    def name(data: dict[str, Any]) -> None:
        term = {"term": "member", "meaning": "Who pays.", "avoid": words}
        data["architecture"]["glossary"] = [term]

    root = generated_repo(tmp_path / "theirs", scenario, name)
    assert "| member | Who pays. |" in (root / "docs/alpha/glossary.md").read_text()
    found = [x for x in findings(consistency(root).stdout) if "/avoided-term:" in x]
    assert found == []


def test_R29_a_glossary_claim_must_hold(tmp_path: Path, git_env: None) -> None:
    files = {
        "docs/specification.md": glossary(
            "| component | A part. | | `tools/` |",
            "| recipe | How it is built. | | `missing_name`, `build_recipe` |",
            "| ledger | A record. | | |",
        ),
        "docs/guide.md": "Each component has a recipe.\n",
        "docs/example.md": "```markdown\n| Term | Meaning | Avoid | Code |\n"
        "|---|---|---|---|\n| widget | A part. | recipe | `nothing_here` |\n```\n",
        "tools/build.py": "def build_recipe():\n    pass\n",
    }
    done = consistency(project(tmp_path, files, [], cargo=None))
    assert done.returncode == 1
    claims = [line for line in findings(done.stdout) if "/glossary-claim:" in line]
    assert len(claims) == 2
    assert not [line for line in findings(done.stdout) if "/avoided-term:" in line]
    [missing] = on_line(
        done.stdout, f"docs/specification.md:{GLOSSARY_ROW + 1}", "glossary-claim"
    )
    assert "`missing_name`" in missing and "`build_recipe`" not in missing
    [unused] = on_line(
        done.stdout, f"docs/specification.md:{GLOSSARY_ROW + 2}", "glossary-claim"
    )
    assert "`ledger`" in unused


def test_R29_no_glossary_no_findings(tmp_path: Path, git_env: None) -> None:
    files = {
        "docs/specification.md": "| Term | Meaning |\n|---|---|\n"
        "| module | A part. |\n",
        "docs/guide.md": "each part has a recipe\n",
        "tools/build.py": "def part_recipe():\n    pass\n",
    }
    done = consistency(project(tmp_path, files, [], cargo=None))
    assert (done.returncode, done.stdout) == (0, "")


def test_R29_other_codes_names_and_literals_are_not_read(
    tmp_path: Path, git_env: None
) -> None:
    files = {
        "docs/specification.md": glossary(
            "| opt-out | A marker. | suppression | |",
            "| recipe | A stack's setup. | preset | |",
            "| agent | A subagent. | general-purpose | |",
            "| component | A part. | module | |",
        ),
        "docs/guide.md": "Each opt-out, recipe, component and agent: never a "
        "`general-purpose` agent.\n",
        "web/a.ts": 'import { type Module } from "lib";\n'
        'import type Module from "lib";\n'
        'import Default, {\n  type Module,\n} from "lib";\n'
        'export { type Module } from "lib";\nexport * as Module from "lib";\n',
        "tools/clean.py": "import contextlib\n\n\ndef clean(path):\n"
        "    with contextlib.suppress(OSError):\n        path.unlink()\n",
        "biome.json": '{"preset": "x"}\n',
        "docs/alpha/features/2026-01-01-x/research.md": "A suppression.\n",
        "CHANGELOG.md": "- Drop the preset.\n",
    }
    done = consistency(project(tmp_path / "theirs", files, [], cargo=None))
    assert (done.returncode, done.stdout) == (0, "")

    files["web/b.ts"] = "export type Module = string;\n"
    done = consistency(project(tmp_path / "own", files, [], cargo=None))
    assert id_findings(done.stdout, "avoided-term") == ["web/b.ts:1"]


KIT = """
[[components]]
name = "kit"
path = "."
stack = "python"
source_globs = ["tools/**/*.py"]
test_globs = ["tests/**/*.py"]
"""
FRESH_CLONE = "| R3 (fresh-clone-update) | A clone updates. | Given a clone. | {} |"


def id_findings(out: str, rule: str) -> list[str]:
    """The `file:line` of each finding of `rule`."""
    return [
        line.split(": consistency/")[0]
        for line in findings(out)
        if f": consistency/{rule}:" in line
    ]


def test_R29_a_dead_id_is_a_finding(tmp_path: Path, git_env: None) -> None:
    files = {
        "docs/specification.md": requirements(FRESH_CLONE.format("planned: stage 2")),
        "CLAUDE.md": "# Project\n\nThe pins follow R7 (pin-graph).\n"
        "A clone updates (R3 (fresh-clone-update)); see R3, not `R5`.\n"
        "Not R3 (wrong-name), and R3 (the clone) is R3.\n",
        "tools/x.py": "# Holds R1.4 and R3.\nx = 1\n",
        "tests/test_x.py": "def test_R9_x():\n    pass\n\n\n"
        "def test_R3_x():\n    pass\n",
        "docs/alpha/features/2026-01-01-x/specification.md": requirements(
            "| R7 (pin-graph) | Pins. | Given pins. | planned: stage 1 |"
        )
        + "R8 and R1.2.\n",
        "CHANGELOG.md": "- R8 (gone-id) went.\n",
        "docs/notes.md": "| ID | Note |\n|---|---|\n| R4 (some-note) | Not one. |\n",
        "docs/upgrade.md": requirements(FRESH_CLONE.replace("fresh-clone", "other")),
    }
    principles = PRINCIPLES + KIT
    done = consistency(project(tmp_path, files, [], cargo=None, principles=principles))
    assert done.returncode == 1
    assert id_findings(done.stdout, "dead-id") == [
        "CLAUDE.md:3",
        "CLAUDE.md:5",
        "docs/notes.md:3",
        f"docs/upgrade.md:{REQUIREMENT_ROW}",
        "tests/test_x.py:1",
        "tools/x.py:1",
    ]
    assert not id_findings(done.stdout, "untested-requirement")
    [pin] = on_line(done.stdout, "CLAUDE.md:3", "dead-id")
    assert "`R7 (pin-graph)`" in pin and "no requirement" in pin
    assert "Exceptions row for `consistency/dead-id`" in pin
    [second] = on_line(done.stdout, f"docs/upgrade.md:{REQUIREMENT_ROW}", "dead-id")
    assert "`R3 (other-update)`" in second and "a number of its own" in second
    [renamed] = on_line(done.stdout, "CLAUDE.md:5", "dead-id")
    assert "`R3 (wrong-name)`" in renamed and "`R3 (fresh-clone-update)`" in renamed
    [numbered] = on_line(done.stdout, "tools/x.py:1", "dead-id")
    assert "`R1.4`" in numbered and "R<n> (<name>)" in numbered
    [test] = on_line(done.stdout, "tests/test_x.py:1", "dead-id")
    assert "`R9`" in test and "requirement you dropped, " in test


def test_R29_an_untested_requirement_is_a_finding(
    tmp_path: Path, git_env: None
) -> None:
    untested = {
        "docs/specification.md": requirements(
            FRESH_CLONE.format("`test_x.py`, `tests/test_y.py::test_R3_y`")
        ),
        "tools/helper.py": "def test_R3_x():\n    pass\n",
    }
    principles = PRINCIPLES + KIT
    root = project(tmp_path / "untested", untested, [], None, principles)
    done = consistency(root)
    assert done.returncode == 1
    [finding] = findings(done.stdout)
    assert finding.startswith(
        f"docs/specification.md:{REQUIREMENT_ROW}: consistency/untested-requirement:"
    )
    assert "R3 (fresh-clone-update)" in finding and "`test_R3_" in finding
    assert "`planned`" in finding and "Checked by: review" in finding
    assert "the row by hand where that leaves it" in finding

    half = {
        **untested,
        "tests/test_x.py": "def test_R3_x():\n    pass\n",
        "tests/test_y.py": "def test_y():\n    pass\n",
    }
    done = consistency(project(tmp_path / "half", half, [], None, principles))
    [finding] = findings(done.stdout)
    assert "in `tests/test_y.py`, which its Test cell names" in finding

    tested = {**half, "tests/test_y.py": "def test_R3_y():\n    pass\n"}
    done = consistency(project(tmp_path / "tested", tested, [], None, principles))
    assert findings(done.stdout) == []

    for cell in ("Checked by: review", "`a.py`; planned: stage 2"):
        spec = requirements(FRESH_CLONE.format(cell))
        exempt = {**untested, "docs/specification.md": spec}
        done = consistency(project(tmp_path / cell[:3], exempt, [], None, principles))
        assert findings(done.stdout) == []

    escaped = (
        "| R3 (fresh-clone-update) | A clone. | Given `a \\| b`. | Checked by: review |"
    )
    piped = {**untested, "docs/specification.md": requirements(escaped)}
    done = consistency(project(tmp_path / "piped", piped, [], None, principles))
    assert findings(done.stdout) == []


WEB_AND_CORE = """
[[components]]
name = "web"
path = "web"
stack = "typescript"
source_globs = ["web/src/**/*.tsx"]
test_globs = ["web/**/*.test.ts", "web/**/*.test.tsx"]

[[components]]
name = "core"
path = "core"
stack = "rust"
source_globs = ["core/src/**/*.rs"]
test_globs = ["core/tests/**/*.rs"]
"""


def untested(root: Path, count: int, files: dict[str, str]) -> set[int]:
    """Which of the requirements R1 to R<count> no test in `files` names."""
    rows = [
        f"| R{n} (some-rule) | It. | Given it. | a unit test |"
        for n in range(1, count + 1)
    ]
    files = {"docs/specification.md": requirements(*rows), **files}
    done = consistency(project(root, files, [], None, WEB_AND_CORE))
    assert done.stderr == ""
    lines = id_findings(done.stdout, "untested-requirement")
    return {int(line.split(":")[1]) - REQUIREMENT_ROW + 1 for line in lines}


def test_R29_a_planned_requirement_needs_no_test(tmp_path: Path, git_env: None) -> None:
    """Only the words count, not a file named for them; a requirement found in
    a project's own doc is held alike."""
    rows = requirements(
        "| R1 (share-links) | A user shares. | Given a link. | planned |",
        "| R2 (plan-trips) | A user plans. | Given a trip. | `tests/test_planned.py` |",
        "| R3 (sort-trips) | A user sorts. | Given trips. | `planned` |",
        "| R4 (drop-trips) | A user drops. | Given trips. | `tests/x.py` planned |",
    )
    files = {"docs/our needs.md": rows, "CLAUDE.md": "Serves R7 (gone-need).\n"}
    principles = PRINCIPLES + KIT
    done = consistency(project(tmp_path, files, [], None, principles))
    assert id_findings(done.stdout, "dead-id") == ["CLAUDE.md:1"]
    assert id_findings(done.stdout, "untested-requirement") == [
        f"docs/our needs.md:{REQUIREMENT_ROW + n}" for n in (1, 3)
    ]


@pytest.mark.parametrize(
    ("cell", "missing"),
    [
        ("`x_links.py`", True),
        ("`links.py`", False),
        ("`pytest tests/gone.py`", False),
        ("`tests/gone`", False),
    ],
)
def test_R29_a_test_cell_names_files_by_their_path(
    tmp_path: Path, git_env: None, cell: str, missing: bool
) -> None:
    """A command or a folder in a code span is no file, and the end of a file's
    name isn't its path."""
    files = {
        "docs/specification.md": requirements(FRESH_CLONE.format(cell)),
        "tests/links.py": "def test_R3_links():\n    pass\n",
        "tests/other_x_links.py": "def test_R3_other():\n    pass\n",
    }
    done = consistency(project(tmp_path, files, [], None, PRINCIPLES + KIT))
    assert bool(findings(done.stdout)) == missing


@pytest.mark.parametrize(
    ("path", "cell"),
    [
        ("tests/links_test.go", "tests/links_test.go"),
        ("tests/cmd/help.toml", "tests/cmd/help.toml"),
        ("tests/cmd/help.md", "tests/cmd/help.md"),
        ("tests/pages/help.mdx", "tests/pages/help.mdx"),
        ("ios/App Tests/LinkTests.swift", "ios/App Tests/LinkTests.swift"),
        ("ios/App Tests/LinkTests.swift", "App Tests/LinkTests.swift"),
    ],
)
def test_R29_a_test_file_in_another_language_is_taken_at_its_word(
    tmp_path: Path, git_env: None, path: str, cell: str
) -> None:
    """The check reads test names in Python, Rust and TypeScript only."""
    gone = {"docs/specification.md": requirements(FRESH_CLONE.format(f"`{cell}`"))}
    there = {**gone, path: "Links.\n"}
    principles = PRINCIPLES + KIT
    done = consistency(project(tmp_path / "gone", gone, [], None, principles))
    assert len(id_findings(done.stdout, "untested-requirement")) == 1
    done = consistency(project(tmp_path / "there", there, [], None, principles))
    assert findings(done.stdout) == []


def test_R29_a_spaced_path_must_hold_a_test_where_the_check_reads_them(
    tmp_path: Path, git_env: None
) -> None:
    path = "tests/App Tests/test_links.py"
    files = {
        "docs/specification.md": requirements(FRESH_CLONE.format(f"`{path}`")),
        "tests/test_other.py": "def test_R3_other():\n    pass\n",
        path: "def test_links():\n    pass\n",
    }
    principles = PRINCIPLES + KIT
    done = consistency(project(tmp_path / "unnamed", files, [], None, principles))
    [finding] = findings(done.stdout)
    assert f"in `{path}`, which its Test cell names" in finding
    files[path] = "def test_R3_links():\n    pass\n"
    done = consistency(project(tmp_path / "named", files, [], None, principles))
    assert findings(done.stdout) == []


def test_R29_a_rust_test_names_its_requirement(tmp_path: Path, git_env: None) -> None:
    """A function counts when a test attribute is on it, also in a source
    file's own `mod tests`."""
    tests = """\
#[test]
fn test_r1_totals() {}

#[tokio::test(flavor = "multi_thread")]
#[should_panic(expected = "a ] b")]
// Slow.
pub async fn test_r2_totals() {}

#[rstest]
#[case(vec![1, 2], Total { sum: 3 })]
fn test_r3_totals(#[case] parts: Vec<u8>, #[case] total: Total) {}

fn test_r4_helper() {}

#[test]
fn totals() { test_r5_helper(); }
fn test_r5_helper() {}

// #[test] fn test_r6_totals() {}
const CODE: &str = r#"#[test] fn test_r6_totals() {}"#;

#[test]
fn test_r70_totals() {}

#[cfg(test)]
fn test_r8_helper() {}

/* Off. /* Slow. */ #[test] fn test_r8_totals() {} */
#[quickcheck]
fn test_r12_totals(n: u8) -> bool { n >= 0 }

#[test]
fn test_R13_totals() {}

#[test]
fn r9_totals() {}
"""
    source = """\
#[cfg(test)]
mod tests {
    #[test]
    fn test_r10_totals() {}
    fn test_r11_helper() {}
}
"""
    files = {"core/tests/totals.rs": tests, "core/src/lib.rs": source}
    assert untested(tmp_path, 13, files) == {4, 5, 6, 7, 8, 9, 11}


def test_R29_a_typescript_title_names_its_requirement(
    tmp_path: Path, git_env: None
) -> None:
    counted = r"""
it("R1 adds the totals", () => {});
test('R2 doesn\'t round', () => {});
describe(`R3 totals`, () => {
  it.only(
    // Slow.
    "R4 adds",
    () => {},
  );
});
it.each([
  [1, "a ) b", (x: number) => x],
  [2, `${`c (`}`, /[(/'"`]/],
])("R5 adds %i", (n) => {});
test.each<{ sum: number; of: () => void }>`
  sum  | of
  ${1} | ${`one (`}
`("R6 adds $sum", ({ sum }) => {});
it.each`
  a    | b
  ${1} | ${{ a: { b: { c: 1 } } }}
  ${`x ${`y ${`z`}`}`} | ${2}
`("R12 adds", () => {});
const r = a/b; it("R13 adds", () => {}); const q = c/d;
fit("R14 adds", () => {}); xtest("R15 adds", () => {}); suite("R16 adds", () => {});
test.describe.serial("R7 totals", () => {});
describe.skipIf(isWindows()).each(rows)('R8 "totals"', () => {});
expect(path).toMatch(/\/\/|["'`]/); it("R9 is on the same line", () => {});
test.concurrent.for([1])("R10 adds", () => {});
const half = total / 2; it("R11 adds", () => {}); const one = half / 2;
"""
    ignored = r"""
// it("R17 adds", () => {});
/* it("R17 adds", () => {}); */
const code = 'it("R18 adds", () => {})';
const more = `
  it("R18 adds", () => {});
  ${`it("R18 adds")`}
`;
it("R190 adds", () => {});
it("R19: adds", () => {});
it("adds R19 too", () => {});
it.todo("R20 adds");
const found = /x/.test("R21 adds") || commit("R21 adds") || limit("R21 adds");
const others = itemsOf("R21 adds") || testId("R21 adds") || $it("R21 adds");
it("adds", () => { log("R22 adds"); });
test("adds", () => { test.step("R22 adds"); test.info().attach("R22 shot"); });
"""
    page = """
it("R23 shows the page", () => {
  render(<p title="it's">Don't // `go` <b>it's</b></p>);
  render(<p>Hold it "up</p>);
});
test("R24 shows the rest", () => { render(<br />); });
const a = <p>a <br /> b</p>; it("R25 shows", () => {}); const b = <p>a <br /> b</p>;
"""
    files = {
        "web/src/a.test.ts": counted,
        "web/b.test.ts": ignored,
        "web/src/page.test.tsx": page,
        "web/src/page.tsx": 'it("R17 is no test file", () => {});\n',
    }
    assert untested(tmp_path, 25, files) == set(range(17, 23))


def test_R29_an_id_inside_a_longer_one_is_no_citation(
    tmp_path: Path, git_env: None
) -> None:
    files = {
        "docs/specification.md": requirements(FRESH_CLONE.format("planned")),
        "docs/guide.md": "F-R14 and X_R14 are findings.\nSee R14.\nHeld (R15).\n"
        "At docs/R16 too.\nR3-R17 is a range.\n",
    }
    root = project(tmp_path, files, [], cargo=None, principles=PRINCIPLES + KIT)
    found = id_findings(consistency(root).stdout, "dead-id")
    assert found == [f"docs/guide.md:{line}" for line in (2, 3, 4, 5)]


def test_R29_a_rust_or_typescript_test_can_name_a_dead_id(
    tmp_path: Path, git_env: None
) -> None:
    files = {
        "docs/specification.md": requirements(FRESH_CLONE.format("`a.rs`")),
        "core/tests/totals.rs": "#[test]\nfn test_r9_x() {}\nfn test_r8_x() {}\n",
        "web/a.test.ts": '\nit(\n  "R9 adds",\n  () => {},\n);\n',
    }
    done = consistency(project(tmp_path, files, [], None, WEB_AND_CORE))
    assert id_findings(done.stdout, "dead-id") == [
        "core/tests/totals.rs:2",
        "web/a.test.ts:3",
    ]
    [finding] = on_line(
        done.stdout, f"docs/specification.md:{REQUIREMENT_ROW}", "untested-requirement"
    )
    assert "`test_R3_" in finding and "`test_r3_" in finding and "`R3 " in finding


def test_R29_names_after_nested_templates_are_defined() -> None:
    text = r"""const page = html`<ul>${items.map((i) => {
  return html`<li><a href=https://example.com>${i.on ? html`
    <b>on</b>` : ""}</a></li>`; })}</ul>`;
function footer() {}
const more = html`<p></p>`;
"""
    names = [(1, "page"), (4, "footer"), (5, "more")]
    assert checks.defined_names("a.ts", text) == names


@pytest.mark.parametrize("text", ["/* " * 20000, 'r##"x" ' * 20000])
def test_R29_a_rust_file_with_an_open_literal_is_read_within_a_second(
    text: str,
) -> None:
    start = time.monotonic()
    assert checks.defined_names("a.rs", f"fn f() {{}}\n{text}") == [(1, "f")]
    assert time.monotonic() - start < 1


@pytest.mark.parametrize(
    "text",
    [
        '  it("R1 adds", () => { expect(add(1, (2))).toBe(`3 ${x}`); });\n' * 5000,
        "it.each([(\n" * 5000,
        "it.each<\n" * 5000,
        "`${ `\n" * 5000,
        "`${{ `${{ " * 5000,
        "x = y / '\n" * 5000,
        " /[" * 20000,
    ],
)
def test_R29_a_long_test_file_is_read_within_a_second(text: str) -> None:
    start = time.monotonic()
    checks.named_tests("a.test.tsx", text)
    assert time.monotonic() - start < 1


def test_R29_no_named_requirements_no_id_findings(
    tmp_path: Path, git_env: None
) -> None:
    files = {
        "docs/specification.md": requirements(
            "| R1 | A clone updates. | Given a clone. | `integration/test_update.py` |"
        ),
        "CLAUDE.md": "See R9 and R1.4.\n",
        "tests/test_x.py": "def test_R9_x():\n    pass\n",
    }
    root = project(tmp_path, files, [], cargo=None, principles=PRINCIPLES + KIT)
    assert findings(consistency(root).stdout) == []


def test_R29_an_id_inside_a_word_is_not_an_id(tmp_path: Path, git_env: None) -> None:
    files = {
        "docs/specification.md": requirements(FRESH_CLONE.format("Checked by: review")),
        "docs/guide.md": "ER2, R2D2 and r2 aren't ids.\nR2 is.\n",
        "docs/registers.md": "The R5 register holds a word.\n",
        "tests/test_x.py": "def test_ER2_x():\n    pass\n\n\n"
        "def helper_test_R9_x():\n    pass\n",
    }
    rows = ["`docs/registers.md` | `consistency/dead-id`"]
    root = project(tmp_path, files, rows, cargo=None, principles=PRINCIPLES + KIT)
    assert id_findings(consistency(root).stdout, "dead-id") == ["docs/guide.md:2"]


# shortcut: leaves out the files alpha 2.14.1 rendered here, which keep its
# words and ids, until stage 4 upgrades this repo's install and deletes this.
RENDERS = (
    "CLAUDE.md",
    "CONTRIBUTING.md",
    "docs/alpha/",
    "mise.toml",
    ".github/",
    ".claude/",
)
CHECK_INPUT = "docs/alpha/principles.toml"
GLOSSARY_RULES = ("avoided-term", "dead-id", "untested-requirement")


def test_R29_alpha_uses_its_glossary(tmp_path: Path, git_env: None) -> None:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    for rel in listed.stdout.split("\0"):
        if not rel or not (REPO / rel).is_file():
            continue
        if rel == CHECK_INPUT or not rel.startswith(RENDERS):
            (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / rel, tmp_path / rel)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True, timeout=60)
    done = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode in (0, 1) and done.stderr == "", done.stderr
    found = [
        line
        for line in findings(done.stdout)
        if any(f": consistency/{rule}:" in line for rule in GLOSSARY_RULES)
    ]
    assert found == [], "\n".join(found)


def test_R29_output_that_isnt_utf8_is_read(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = project(tmp_path / "repo", {}, [])
    track_latin1_name(root, "old.md")
    assert consistency(root).returncode == 0
    stub = tmp_path / "clippy-driver"
    stub.write_text("#!/bin/sh\nprintf 'caf\\351\\n' >&2\nexit 1\n")
    stub.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    done = consistency(root)
    assert "`clippy-driver -W help` failed (caf\ufffd)" in done.stdout
