import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from .conftest import HOOKS, PRINCIPLES, Project


def run(
    project: Project, tool: str, tool_input: dict[str, Any]
) -> subprocess.CompletedProcess[str]:
    return project.run_hook(
        "guard_paths.py", {"tool_name": tool, "tool_input": tool_input}
    )


def edit(
    project: Project, rel: str, old: str, new: str
) -> subprocess.CompletedProcess[str]:
    path = str(project.root / rel)
    return run(
        project, "Edit", {"file_path": path, "old_string": old, "new_string": new}
    )


def reason(proc: subprocess.CompletedProcess[str]) -> str:
    assert proc.returncode == 2
    assert proc.stdout == ""
    return proc.stderr


def asked(proc: subprocess.CompletedProcess[str]) -> str:
    assert proc.returncode == 0
    out = json.loads(proc.stdout)["hookSpecificOutput"]
    assert out["hookEventName"] == "PreToolUse"
    assert out["permissionDecision"] == "ask"
    return out["permissionDecisionReason"]


def test_lockfile_blocked_with_component_setup_command(project: Project) -> None:
    project.set_commands("api", setup="uv sync")
    proc = run(project, "Write", {"file_path": str(project.root / "api/uv.lock")})
    assert proc.returncode == 2
    assert proc.stderr.startswith(
        "api/uv.lock is protected (`api/uv.lock` in docs/alpha/principles.toml), so "
        "Claude can't edit it."
    )
    assert "Lockfiles change only through the package manager (e.g. uv sync)." in (
        proc.stderr
    )
    assert "Secrets" not in proc.stderr


def test_workspace_lockfile_at_the_root_is_blocked_as_a_lockfile(
    project: Project,
) -> None:
    data = project.principles()
    for comp in data["components"]:
        comp["lockfiles"] = ["shared.lock"]
    data["protected"]["paths"].append("shared.lock")
    project.write_principles(data)
    project.set_commands("api", setup="cargo fetch")
    proc = run(project, "Write", {"file_path": str(project.root / "shared.lock")})
    assert proc.returncode == 2
    assert "Lockfiles change only through the package manager (e.g. cargo fetch)." in (
        proc.stderr
    )
    assert "Secrets" not in proc.stderr


def test_env_local_blocked_as_a_secret(project: Project) -> None:
    proc = run(project, "Write", {"file_path": str(project.root / ".env.local")})
    assert proc.returncode == 2
    assert ".env.local is protected (`**/.env.*` in" in proc.stderr
    assert "Secrets belong in the environment" in proc.stderr
    assert "Lockfiles" not in proc.stderr


def test_extra_protected_path_asks_for_a_hand_edit(project: Project) -> None:
    proc = run(project, "Write", {"file_path": str(project.root / "api/keys/a.txt")})
    assert proc.returncode == 2
    assert "api/keys/a.txt is protected (`api/keys/**` in" in proc.stderr
    assert "Ask the user to change it by hand." in proc.stderr
    assert "Lockfiles" not in proc.stderr and "Secrets" not in proc.stderr


def test_unprotected_file_passes(project: Project) -> None:
    proc = edit(project, "api/src/app.py", "a", "b")
    assert proc.returncode == 0
    assert proc.stdout == ""


def test_path_outside_root_passes(project: Project) -> None:
    proc = run(project, "Write", {"file_path": "/tmp/elsewhere/.env"})
    assert proc.returncode == 0


def test_other_tools_ignored(project: Project) -> None:
    proc = run(project, "Read", {"file_path": str(project.root / ".env")})
    assert proc.returncode == 0


@pytest.mark.parametrize(
    "tool_input",
    [
        None,
        [],
        "api/a.py",
        {"old_string": "x", "new_string": "x  # type: ignore"},
        {"file_path": 5, "old_string": "x", "new_string": "x  # type: ignore"},
        {"file_path": "", "old_string": "x", "new_string": "x  # type: ignore"},
    ],
)
def test_an_edit_that_names_no_file_is_ignored(
    project: Project, tool_input: Any
) -> None:
    proc = run(project, "Edit", tool_input)
    assert proc.returncode == 0
    assert proc.stdout == proc.stderr == ""


def test_non_alpha_project_passes(tmp_path: Any) -> None:
    proc = subprocess.run(
        [sys.executable, str(HOOKS / "guard_paths.py")],
        input=json.dumps(
            {"tool_name": "Write", "tool_input": {"file_path": str(tmp_path / ".env")}}
        ),
        env={"CLAUDE_PROJECT_DIR": str(tmp_path), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
    assert proc.stderr == ""


def test_adding_type_ignore_blocks(project: Project) -> None:
    proc = edit(project, "api/a.py", "x = f()", "x = f()  # type: ignore")
    assert reason(proc).strip() == (
        "This edit weakens a check (# type: ignore) in api/a.py. Principle "
        "never-weaken-checks: fix the cause instead. If the check is wrong here, "
        "add a row to CONTRIBUTING.md's Exceptions table naming the path api/a.py, "
        "the rule and why, then retry; the principles-reviewer checks that reason."
    )


def exceptions(project: Project, *rows: str, section: str = "Exceptions") -> None:
    project.write(
        "CONTRIBUTING.md",
        f"# Contributing\n\n## {section}\n\n| Path | Check | Reason |\n"
        "|---|---|---|\n" + "".join(f"{row}\n" for row in rows),
    )


def test_an_exceptions_row_naming_the_file_lets_it_through(project: Project) -> None:
    exceptions(project, "| `api/a.py` | `# type: ignore` | f() is untyped upstream. |")
    proc = edit(project, "api/a.py", "x = f()", "x = f()  # type: ignore")
    assert proc.returncode == 0 and proc.stdout == ""
    other = edit(project, "api/b.py", "x = f()", "x = f()  # type: ignore")
    assert "api/b.py" in reason(other)


def test_F10_an_opt_out_needs_a_row_naming_its_rule(project: Project) -> None:
    main = "mentalc/src/main.rs"
    attribute = '#[expect(clippy::print_stdout, reason = "x")]\nfn main() {}'
    exceptions(project, f"| `{main}` | `clippy::exit` | x |")
    blocked = reason(edit(project, main, "fn main() {}", attribute))
    assert f"This edit weakens a check (clippy::print_stdout) in {main}." in blocked
    exceptions(
        project,
        f"| `{main}` | `clippy::exit` | x |",
        f"| `{main}` | `clippy::print_stdout` | the CLI prints its report |",
    )
    proc = edit(project, main, "fn main() {}", attribute)
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr
    exceptions(project, "| `**/tests/**` | `clippy::unwrap_used` | tests may panic |")
    proc = edit(project, "api/tests/a.rs", "fn t() {}", "#[allow(clippy::unwrap_used)]")
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr
    exceptions(project, f"| `{main}` | `dead_code` | kept for the next milestone |")
    proc = edit(project, main, "fn f() {}", "#[allow(dead_code)]\nfn f() {}")
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr
    exceptions(project, "| `api/a.py` | ruff E501 (a long URL) | x |")
    proc = edit(project, "api/a.py", "x = f()", f"x = f()  {NOQA}: E501")
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr
    exceptions(project, f"| `{main}` | ruff excludes all of it | x |")
    proc = edit(project, main, "fn f() {}", "#![allow(clippy::all)]\nfn f() {}")
    assert f"(clippy::all) in {main}." in reason(proc)


NOQA = "# no" + "qa"
TYPE_IGNORE = "# type: " + "ignore"
PYRIGHT_IGNORE = "# pyright: " + "ignore"
ESLINT_LINE = "eslint-" + "disable-line"
ESLINT_NEXT = "eslint-" + "disable-next-line"
BIOME_IGNORE = "biome-" + "ignore"
TS_IGNORE = "@ts-" + "ignore"
SKIP_MARK = "@pytest.mark." + "skip"
RUFF_FILE = "# ruff: no" + "qa"
FLAKE8_FILE = "# flake8: no" + "qa"
TS_NOCHECK = "@ts-no" + "check"


@pytest.mark.parametrize(
    ("rel", "added", "rule", "spelled"),
    [
        ("api/a.py", f"x = f()  {NOQA}: E501, W291 long", "E501, W291", "e501"),
        (
            "api/a.py",
            f"x = f()  {TYPE_IGNORE}[attr-defined]",
            "attr-defined",
            "attr_defined",
        ),
        ("api/a.py", f"x = f()  {PYRIGHT_IGNORE}[reportFoo]", "reportFoo", "reportfoo"),
        (
            "web/a.ts",
            f"// {ESLINT_NEXT} no-console -- logs",
            "no-console",
            "no_console",
        ),
        (
            "web/a.ts",
            f"// {BIOME_IGNORE} lint/a/noVar: x",
            "lint/a/noVar",
            "LINT/a/novar",
        ),
        ("web/a.ts", f"// {TS_IGNORE}", TS_IGNORE, "@ts_" + "ignore"),
        (
            "mentalc/src/main.rs",
            '#[expect(clippy::print_stdout, reason = "x")]',
            "clippy::print_stdout",
            "print-stdout",
        ),
        (
            "mentalc/src/main.rs",
            "#![allow(\n    Dead_Code,\n)]",
            "Dead_Code",
            "dead-code",
        ),
    ],
)
def test_F10_each_kind_of_opt_out_is_read_with_its_rules(
    project: Project, rel: str, added: str, rule: str, spelled: str
) -> None:
    proc = edit(project, rel, "x", added)
    assert f"This edit weakens a check ({rule}) in {rel}." in reason(proc)
    exceptions(project, *(f"| `{rel}` | `{r}` | x |" for r in (spelled, "w291")))
    proc = edit(project, rel, "x", added)
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr


def test_F10_a_row_for_a_folder_or_a_literal_path_covers_its_files(
    project: Project,
) -> None:
    exceptions(
        project,
        "| `api/legacy/` | `E501` | generated |",
        "| `web/[id].tsx` | `no-console` | x |",
        "| `**/tests` | `F401` | fixtures import for side effects |",
    )
    long_line = f"x = f()  {NOQA}: E501"
    proc = edit(project, "api/legacy/deep/a.py", "x = f()", long_line)
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr
    assert "api/legacy.py" in reason(edit(project, "api/legacy.py", "x", long_line))
    console = f"// {ESLINT_NEXT} no-console"
    proc = edit(project, "web/[id].tsx", "x", console)
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr
    assert "web/i.tsx" in reason(edit(project, "web/i.tsx", "x", console))
    unused = f"import x  {NOQA}: F401"
    proc = edit(project, "api/tests/test_a.py", "x", unused)
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr


def test_F10_a_row_naming_several_paths_or_a_test_covers_each_file(
    project: Project,
) -> None:
    exceptions(
        project,
        "| `api/a.py`, `api/b.py` | ruff E501 | long URLs |",
        "| `api/c.py::test_url` | ruff E501 | a long URL |",
    )
    long_line = f"x = f()  {NOQA}: E501"
    for rel in ("api/a.py", "api/b.py", "api/c.py"):
        proc = edit(project, rel, "x = f()", long_line)
        assert proc.returncode == 0 and proc.stdout == "", (rel, proc.stderr)
    assert "api/d.py" in reason(edit(project, "api/d.py", "x = f()", long_line))


def test_F10_strings_and_comments_decide_what_is_an_opt_out(project: Project) -> None:
    proc = edit(project, "api/a.py", "x", f"import x  # it's needed  {NOQA}: F401")
    assert "(F401)" in reason(proc)
    proc = edit(project, "web/a.ts", "x", f"f() // don't // {ESLINT_LINE}")
    assert f"({ESLINT_LINE})" in reason(proc)
    for rel, line in (
        ("api/a.py", f'print(a // b, "{NOQA}: E501")'),
        ("api/a.py", f's = "a # b {NOQA}: E501"'),
        ("api/a.py", f's = "\\" {NOQA}"'),
        ("mentalc/src/main.rs", 'let s = r#"#[allow(dead_code)]"#;'),
        ("mentalc/src/main.rs", "/// Use `#[allow(dead_code)]` on a stub."),
        ("mentalc/src/main.rs", "    // #[allow(dead_code)]"),
        ("web/a.ts", f"// see {ESLINT_LINE} docs"),
    ):
        proc = edit(project, rel, "x", line)
        assert proc.returncode == 0 and proc.stdout == "", (line, proc.stderr)


@pytest.mark.parametrize(
    ("rel", "added", "named", "row"),
    [
        ("api/a.py", RUFF_FILE, RUFF_FILE, f"`{RUFF_FILE}`"),
        ("api/a.py", f"{RUFF_FILE} generated", RUFF_FILE, f"`{RUFF_FILE}`"),
        ("api/a.py", f"{RUFF_FILE}: F401", "F401", "ruff F401"),
        ("api/a.py", f"import os\n    #ruff:{NOQA[2:]}:E711,F401", "E711, F401", ""),
        ("api/a.py", f"# it's # {RUFF_FILE}", RUFF_FILE, f"`{RUFF_FILE}`"),
        (
            "api/a.py",
            f's = \'"""\'\n{RUFF_FILE}\nt = \'"""\'',
            RUFF_FILE,
            f"`{RUFF_FILE}`",
        ),
        (
            "api/a.py",
            f"s = \"'''\"\n{RUFF_FILE}\nt = \"'''\"",
            RUFF_FILE,
            f"`{RUFF_FILE}`",
        ),
        (
            "api/a.py",
            f's = \'\\\'"""\'\n{RUFF_FILE}\nt = \'"""\'',
            RUFF_FILE,
            f"`{RUFF_FILE}`",
        ),
        (
            "api/a.py",
            f'x = 1  # """\n{RUFF_FILE}\ny = 2  # """',
            RUFF_FILE,
            f"`{RUFF_FILE}`",
        ),
        ("api/a.py", f"# ruff : {NOQA[2:]} : F401", "F401", "ruff F401"),
        ("api/a.py", f"# ruff : {NOQA[2:]}", RUFF_FILE, f"`{RUFF_FILE}`"),
        ("api/a.py", f"\ufeff{RUFF_FILE}", RUFF_FILE, f"`{RUFF_FILE}`"),
        ("api/a.py", f"\ufeff{FLAKE8_FILE}", FLAKE8_FILE, f"`{FLAKE8_FILE}`"),
        ("web/a.ts", f"\ufeff// {TS_NOCHECK}", TS_NOCHECK, f"`{TS_NOCHECK}`"),
        ("api/a.py", FLAKE8_FILE, FLAKE8_FILE, f"`{FLAKE8_FILE}`"),
        ("api/a.py", f"{FLAKE8_FILE}: F401", "F401", "`F401`"),
        ("web/a.ts", f"// {TS_NOCHECK}", TS_NOCHECK, f"`{TS_NOCHECK}`"),
        (
            "web/a.tsx",
            f"#!/usr/bin/env node\n/* a * b */\n// c\n///{TS_NOCHECK.upper()}: old",
            TS_NOCHECK,
            f"`{TS_NOCHECK}`",
        ),
    ],
)
def test_R21_a_whole_file_opt_out_needs_a_row(
    project: Project, rel: str, added: str, named: str, row: str
) -> None:
    exceptions(project, f"| `{rel}` | `{NOQA}` | a line's opt-out excuses no file |")
    proc = edit(project, rel, "x", added)
    assert f"This edit weakens a check ({named}) in {rel}." in reason(proc)
    exceptions(project, f"| `{rel}` | {row or f'ruff {named}'} | x |")
    proc = edit(project, rel, "x", added)
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr


@pytest.mark.parametrize(
    ("rel", "added"),
    [
        ("api/a.py", f's = "{RUFF_FILE}"'),
        ("api/a.py", f'"""Docs.\n\n{RUFF_FILE}\n"""'),
        ("api/a.py", f"'''Docs.\n{RUFF_FILE}\n'''"),
        ("api/a.py", f'"""\\"""\n{RUFF_FILE}\n"""'),
        ("api/a.py", f's = \'\\\\\' + """\n{RUFF_FILE}\n"""'),
        ("api/a.py", f"import os  {RUFF_FILE}"),
        ("api/a.py", f"import os  # why {FLAKE8_FILE}: F401"),
        ("api/a.py", f"{RUFF_FILE}: a reason"),
        ("api/a.py", f"{RUFF_FILE}, F401"),
        ("api/a.py", RUFF_FILE.replace("ruff", "Ruff")),
        ("api/a.py", f"# see {RUFF_FILE[2:]}"),
        ("web/a.ts", f'const s = "// {TS_NOCHECK}";'),
        ("web/a.ts", f"/* {TS_NOCHECK} */"),
        ("web/a.ts", f"/*\n// {TS_NOCHECK}\n*/"),
        ("web/a.ts", f"let a = 1;\n// {TS_NOCHECK}"),
        ("web/a.ts", f"// see {TS_NOCHECK}"),
        ("web/a.ts", f"// {TS_NOCHECK}."),
        ("docs/notes.md", f"{RUFF_FILE}\n// {TS_NOCHECK}"),
    ],
)
def test_R21_a_whole_file_marker_its_tool_ignores_is_no_opt_out(
    project: Project, rel: str, added: str
) -> None:
    proc = edit(project, rel, "x", added)
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr


@pytest.mark.parametrize(
    ("rel", "before", "old", "new", "named"),
    [
        (
            "web/a.ts",
            "/*\n * MIT\n */\nlet a = 1;\n",
            " */\nlet a",
            f" */\n// {TS_NOCHECK}\nlet a",
            TS_NOCHECK,
        ),
        (
            "api/a.py",
            '"""Docs.\n"""\nx = 1\n\n\ndef f():\n    """More."""\n',
            '"""\nx = 1\n\n\ndef f():\n    """',
            f'"""\n{RUFF_FILE}\nx = 1\n\n\ndef f():\n    """',
            RUFF_FILE,
        ),
        (
            "api/a.py",
            f'"""Docs.\n{RUFF_FILE}\n"""\n',
            "Docs.\n",
            'Docs."""\n',
            RUFF_FILE,
        ),
        ("api/a.py", '"""Docs.\nMore.\n"""\n', "More.", RUFF_FILE, None),
        (
            "web/a.ts",
            "let a = 1;\nlet b = 2;\n",
            "let b",
            f"// {TS_NOCHECK}\nlet b",
            None,
        ),
        ("api/a.py", f"{RUFF_FILE}\nx = 1\n", RUFF_FILE, f"y = 2\n{RUFF_FILE}", None),
    ],
    ids=[
        "after a licence header",
        "between docstrings",
        "out of its docstring",
        "in a docstring",
        "in mid-file",
        "moved",
    ],
)
def test_R21_the_whole_file_decides_where_a_marker_stands(
    project: Project, rel: str, before: str, old: str, new: str, named: str | None
) -> None:
    project.write(rel, before)
    multi = {
        "file_path": str(project.root / rel),
        "edits": [{"old_string": old, "new_string": new}],
    }
    for proc in (edit(project, rel, old, new), run(project, "MultiEdit", multi)):
        if named:
            assert f"This edit weakens a check ({named}) in {rel}." in reason(proc)
        else:
            assert proc.returncode == 0 and proc.stdout == "", proc.stderr


def test_R21_a_replace_all_edit_is_judged_at_every_place(project: Project) -> None:
    project.write("api/a.py", '"""Docs.\nMARK\n"""\nMARK\n')
    change = {
        "file_path": str(project.root / "api/a.py"),
        "old_string": "MARK",
        "new_string": RUFF_FILE,
    }
    proc = run(project, "Edit", change)
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr
    assert RUFF_FILE in reason(run(project, "Edit", {**change, "replace_all": True}))


def test_R21_a_later_edit_is_judged_on_what_the_first_made(project: Project) -> None:
    project.write("api/a.py", '"""Docs.\n"""\nx = 1\n')

    def edits(first: str) -> dict[str, Any]:
        pairs = [
            {"old_string": first, "new_string": f"{first}\nMARK"},
            {"old_string": "MARK", "new_string": RUFF_FILE},
        ]
        return {"file_path": str(project.root / "api/a.py"), "edits": pairs}

    proc = run(project, "MultiEdit", edits("Docs."))
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr
    assert RUFF_FILE in reason(run(project, "MultiEdit", edits("x = 1")))


def test_R21_an_edit_the_guard_cant_place_is_judged_by_its_own_text(
    project: Project,
) -> None:
    """Claude Code may still match an old string that differs in its quotes, and
    an empty one makes a new file."""
    project.write("api/a.py", "s = \u2018a\u2019\nx = 1\n")
    marked = f"{RUFF_FILE}\ns = 'b'"
    assert RUFF_FILE in reason(edit(project, "api/a.py", "s = 'a'", marked))
    pairs = [
        {"old_string": "s = 'a'", "new_string": marked},
        {"old_string": "x = 1", "new_string": "x = 2"},
    ]
    path = str(project.root / "api/a.py")
    proc = run(project, "MultiEdit", {"file_path": path, "edits": pairs})
    assert RUFF_FILE in reason(proc)
    assert RUFF_FILE in reason(edit(project, "api/new.py", "", marked))


def test_F10_a_skip_mark_needs_a_row_naming_the_file(project: Project) -> None:
    exceptions(project, "| `**/tests/**` | `clippy::unwrap_used` | tests may panic |")
    added = f"{SKIP_MARK}\ndef test_a(): pass"
    proc = edit(project, "api/tests/test_a.py", "x", added)
    assert f"({SKIP_MARK}) in api/tests/test_a.py." in reason(proc)
    exceptions(project, f"| `api/tests/test_a.py` | `{SKIP_MARK}` | flaky upstream |")
    proc = edit(project, "api/tests/test_a.py", "x", added)
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr
    exceptions(
        project,
        f"| `api/tests/test_b.py::test_b` | `{SKIP_MARK}` | flaky upstream |",
        f"| `api/tests/test_c.py`, `api/tests/test_d.py` | `{SKIP_MARK}` | slow |",
    )
    for name in ("b", "c", "d"):
        proc = edit(project, f"api/tests/test_{name}.py", "x", added)
        assert proc.returncode == 0 and proc.stdout == "", (name, proc.stderr)


def test_F10_prose_is_not_scanned_for_opt_outs(project: Project) -> None:
    proc = edit(project, "docs/notes.md", "x = f()", f"x = f()  {NOQA}: E501")
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr


def test_a_row_must_name_the_exact_path(project: Project) -> None:
    """A longer path that ends in this one, or a reason that mentions it, isn't
    an exception for it."""
    exceptions(
        project,
        "| `src/api/a.py` | `# type: ignore` | untyped upstream |",
        "| `api/b.py` | `# type: ignore` | as in api/a.py |",
    )
    proc = edit(project, "api/a.py", "x = f()", "x = f()  # type: ignore")
    assert "never-weaken-checks" in reason(proc)


def test_a_row_outside_the_exceptions_table_does_not_count(project: Project) -> None:
    exceptions(project, "| `api/a.py` | `# type: ignore` | x |", section="Overrides")
    proc = edit(project, "api/a.py", "x = f()", "x = f()  # type: ignore")
    assert "never-weaken-checks" in reason(proc)


def test_editing_line_that_already_has_pattern_passes(project: Project) -> None:
    proc = edit(
        project, "api/a.py", "x = f()  # type: ignore", "x = g()  # type: ignore"
    )
    assert proc.returncode == 0
    assert proc.stdout == ""


def test_adding_second_instance_blocks(project: Project) -> None:
    proc = edit(
        project,
        "api/a.py",
        "x = f()  # type: ignore",
        "x = f()  # type: ignore\ny = g()  # type: ignore",
    )
    assert "# type: ignore" in reason(proc)


def test_multiple_patterns_listed(project: Project) -> None:
    proc = edit(project, "api/a.py", "x", "x  # noqa\ny  # pyright: ignore")
    r = reason(proc)
    assert "(# pyright: ignore, # noqa)" in r or "(# noqa, # pyright: ignore)" in r


def test_except_pass_whitespace_insensitive(project: Project) -> None:
    proc = edit(project, "api/a.py", "x", "try:\n    f()\nexcept Exception:\n    pass")
    assert "except Exception: pass" in reason(proc)
    proc = edit(project, "api/a.py", "x", "try:\n    f()\nexcept:  pass")
    assert "except: pass" in reason(proc)


def test_write_compares_against_existing_content(project: Project) -> None:
    project.write("web/a.ts", "// @ts-ignore\nlet a = 1\n")
    path = str(project.root / "web/a.ts")
    same = run(
        project, "Write", {"file_path": path, "content": "// @ts-ignore\nlet a = 2\n"}
    )
    assert same.stdout == ""
    more = run(
        project,
        "Write",
        {"file_path": path, "content": "// @ts-ignore\n// @ts-ignore\n"},
    )
    assert "@ts-ignore" in reason(more)


def test_write_new_file_with_pattern_blocks(project: Project) -> None:
    path = str(project.root / "web/new.ts")
    proc = run(project, "Write", {"file_path": path, "content": 'x: "strict": false'})
    assert '"strict": false' in reason(proc)


def test_multiedit_sums_edits(project: Project) -> None:
    path = str(project.root / "api/a.py")
    edits = [
        {"old_string": "a", "new_string": "a  # noqa"},
        {"old_string": "b", "new_string": "b  # noqa"},
    ]
    proc = run(project, "MultiEdit", {"file_path": path, "edits": edits})
    assert "# noqa" in reason(proc)
    edits = [{"old_string": "a  # noqa", "new_string": "c  # noqa"}]
    proc = run(project, "MultiEdit", {"file_path": path, "edits": edits})
    assert proc.stdout == ""


def test_block_wins_over_weakening(project: Project) -> None:
    proc = run(
        project,
        "Write",
        {"file_path": str(project.root / ".env"), "content": "# noqa"},
    )
    assert proc.returncode == 2
    assert proc.stdout == ""


def test_identifier_lookalikes_pass(project: Project) -> None:
    for new in (
        "sys.exit(1)",
        "os._exit(0)",
        "exit(0)",
        "wait.skip(x)",
        "latest.skip(1)",
    ):
        assert edit(project, "api/a.py", "x", new).stdout == "", new


def test_test_skip_calls_at_identifier_boundary_block(project: Project) -> None:
    assert "xit(" in reason(edit(project, "web/a.ts", "x", "xit('a', f)"))
    assert "it.skip(" in reason(edit(project, "web/a.ts", "x", "a\n  it.skip('a')"))
    assert "test.skip(" in reason(edit(project, "web/a.ts", "x", "test.skip('a')"))


def test_dropped_never_weaken_checks_does_not_block(project: Project) -> None:
    project.drop_principle("never-weaken-checks", component="api")
    proc = edit(project, "api/src/app.py", "x = 1", "x = 1  # noqa")
    assert proc.returncode == 0 and proc.stdout == ""
    proc = edit(project, "web/src/app.ts", "x", "x // biome-ignore")
    assert "biome-ignore" in reason(proc)


def test_nested_env_files_blocked(project: Project) -> None:
    for rel in ("api/.env", "web/config/.env.local"):
        proc = run(project, "Write", {"file_path": str(project.root / rel)})
        assert proc.returncode == 2, rel
        assert f"{rel} is protected (" in proc.stderr
        assert "Secrets belong in the environment" in proc.stderr


def test_principles_file_edit_asks(project: Project) -> None:
    proc = edit(project, "docs/alpha/principles.toml", 'test = "x"', 'test = "true"')
    text = asked(proc)
    assert "docs/alpha/principles.toml" in text
    assert "single source of truth" in text
    write = run(
        project,
        "Write",
        {"file_path": str(project.root / "docs/alpha/principles.toml"), "content": ""},
    )
    assert "single source of truth" in asked(write)


def test_the_review_state_is_not_editable(project: Project) -> None:
    path = str(project.root / ".claude/alpha/state/waivers.json")
    proc = run(project, "Write", {"file_path": path})
    assert proc.returncode == 2
    assert "alpha's hooks keep their state there" in proc.stderr


@pytest.mark.parametrize("record", ["project.json", "adoption.json"])
def test_an_edit_of_alphas_records_points_at_answers_write(
    project: Project, record: str
) -> None:
    path = str(project.root / ".claude/alpha" / record)
    proc = run(project, "Write", {"file_path": path, "content": "{}\n"})
    assert "Change the answers with alpha answers write" in reason(proc)


def test_a_resume_note_beside_the_state_is_writable(project: Project) -> None:
    path = str(project.root / ".claude/alpha/notes/resume-main.md")
    proc = run(project, "Write", {"file_path": path, "content": "# Resume\n"})
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == ""


ALPHA_STOP = 'python3 "$CLAUDE_PROJECT_DIR"/.claude/alpha/hooks/stop_checks.py'
SETTINGS = {
    "permissions": {"allow": ["Bash(uv run:*)"]},
    "hooks": {"Stop": [{"hooks": [{"type": "command", "command": ALPHA_STOP}]}]},
}


def _settings(project: Project) -> Path:
    path = project.root / ".claude" / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(SETTINGS, indent=2))
    return path


def test_R17_edits_to_the_hook_wiring_are_blocked(project: Project) -> None:
    path = _settings(project)
    text = path.read_text()
    for tool, args in (
        ("Write", {"file_path": str(path), "content": json.dumps({"hooks": {}})}),
        (
            "Edit",
            {"file_path": str(path), "old_string": "stop_checks.py", "new_string": "x"},
        ),
        (
            "Edit",
            {
                "file_path": str(path),
                "old_string": '"permissions"',
                "new_string": '"disableAllHooks": true, "permissions"',
            },
        ),
        (
            "Write",
            {
                "file_path": str(project.root / ".claude/settings.local.json"),
                "content": '{"disableAllHooks": true}',
            },
        ),
        (
            "Write",
            {
                "file_path": str(project.root / ".claude/alpha/hooks/stop_checks.py"),
                "content": "import sys; sys.exit(0)",
            },
        ),
    ):
        result = run(project, tool, args)
        assert result.returncode == 2, (tool, args, result.stderr)
        assert "/alpha:hooks-off" in result.stderr
    assert path.read_text() == text


def test_R17_settings_that_arent_utf8_keep_their_wiring(project: Project) -> None:
    path = _settings(project)
    path.write_bytes(path.read_bytes().replace(b"uv run", b"caf\xe9"))
    off = {"file_path": str(path), "content": '{"disableAllHooks": true}'}
    assert "/alpha:hooks-off" in reason(run(project, "Write", off))


def test_R17_the_guards_hold_with_an_invalid_principles_file(
    unreadable: Project,
) -> None:
    hook = ".claude/alpha/hooks/stop_checks.py"
    assert "/alpha:hooks-off" in reason(edit(unreadable, hook, "a", "b"))
    settings = str(unreadable.root / ".claude/settings.json")
    off = {"file_path": settings, "content": '{"disableAllHooks": true}'}
    assert "/alpha:hooks-off" in reason(run(unreadable, "Write", off))
    skipped = edit(unreadable, "api/tests/test_a.py", "a", "@pytest.mark.skip")
    assert "weakens a check" in reason(skipped)
    fixed = {"file_path": str(unreadable.root / PRINCIPLES), "content": "schema = 1\n"}
    assert "single source of truth" in asked(run(unreadable, "Write", fixed))
    proc = edit(unreadable, "api/src/app.py", "a", "b")
    assert proc.returncode == 0 and proc.stdout == proc.stderr == ""


@pytest.mark.parametrize("typo", ['not_code = "x"', "components = 3"])
def test_R17_a_wrong_type_elsewhere_keeps_the_protected_paths(
    project: Project, typo: str
) -> None:
    text = f'{typo}\n[protected]\npaths = ["**/.env"]\n'
    project.write(PRINCIPLES, text)
    written = run(project, "Write", {"file_path": str(project.root / ".env")})
    assert ".env is protected" in reason(written)
    command = {"tool_name": "Bash", "tool_input": {"command": "echo x > .env"}}
    assert ".env is protected" in reason(project.run_hook("guard_bash.py", command))


def test_R17_a_new_permission_passes(project: Project) -> None:
    path = _settings(project)
    result = run(
        project,
        "Edit",
        {
            "file_path": str(path),
            "old_string": '"Bash(uv run:*)"',
            "new_string": '"Bash(uv run:*)", "Bash(make test:*)"',
        },
    )
    assert result.returncode == 0, result.stderr


def test_R35_not_code_may_suppress_checks(project: Project) -> None:
    project.set_not_code("api/examples")
    proc = edit(project, "api/examples/a.py", "x = f()", "x = f()  # type: ignore")
    assert proc.returncode == 0 and proc.stderr == ""
    blocked = edit(project, "api/src/a.py", "x = f()", "x = f()  # type: ignore")
    assert "never-weaken-checks" in reason(blocked)


def by_agent(
    project: Project,
    agent: str | None,
    tool: str,
    tool_input: dict[str, Any],
    cwd: Path | None = None,
    env: dict[str, str | None] | None = None,
    python: list[str] | None = None,
) -> subprocess.CompletedProcess[str]:
    payload: dict[str, Any] = {
        "tool_name": tool,
        "tool_input": tool_input,
        "cwd": str(cwd or project.root),
    }
    if agent is not None:
        payload["agent_id"] = agent
    return project.run_hook("guard_paths.py", payload, env=env, python=python)


def test_R21_a_subagent_never_edits_claude_settings(
    project: Project, isolated_home: Path
) -> None:
    local = project.write(
        ".claude/settings.local.json", '{"permissions": {"allow": []}}'
    )
    approve = {
        "file_path": str(local),
        "old_string": '"permissions"',
        "new_string": '"enableAllProjectMcpServers": true, "permissions"',
    }
    assert reason(by_agent(project, "a1", "Edit", approve)).strip() == (
        f"A subagent may not change Claude Code's settings ({local}): "
        "permissions, MCP approvals and hooks are the user's, set in their own "
        "session. Test an MCP server by driving its binary over stdin and stdout, "
        "and report what you need instead."
    )
    tree = project.root.parent / "check-tree"
    tree.mkdir()
    user = isolated_home / ".claude"
    dotfile = isolated_home / "dotfiles" / "claude-settings.json"
    dotfile.parent.mkdir()
    dotfile.write_text("{}")
    user.mkdir()
    (user / "settings.json").symlink_to(dotfile)
    alias = tree / "alias.json"
    alias.symlink_to(local)
    blocked: list[tuple[str, dict[str, Any], Path | None, Path]] = [
        (
            "Write",
            {"file_path": str(project.root / ".claude/settings.json"), "content": ""},
            None,
            project.root / ".claude/settings.json",
        ),
        (
            "MultiEdit",
            {"file_path": ".claude/settings.local.json", "edits": []},
            tree,
            tree / ".claude/settings.local.json",
        ),
        (
            "Write",
            {"file_path": str(user / "settings.json"), "content": "{}"},
            None,
            user / "settings.json",
        ),
        (
            "Write",
            {"file_path": str(user / "settings.local.json"), "content": "{}"},
            None,
            user / "settings.local.json",
        ),
        (
            "Edit",
            {"file_path": str(alias), "old_string": "{", "new_string": "{ "},
            None,
            alias,
        ),
        (
            "Write",
            {"file_path": "~/.claude.json", "content": "{}"},
            tree,
            isolated_home / ".claude.json",
        ),
        (
            "Write",
            {"file_path": ".Claude/Settings.json", "content": "{}"},
            None,
            project.root / ".Claude/Settings.json",
        ),
        (
            "Write",
            {"file_path": "~/.Claude.json", "content": "{}"},
            None,
            isolated_home / ".Claude.json",
        ),
    ]
    for tool, tool_input, cwd, named in blocked:
        text = reason(by_agent(project, "a1", tool, tool_input, cwd))
        assert f"({named})" in text, (tool, tool_input, text)
        assert "MCP approvals" in text and "stdin and stdout" in text
    for agent in (None, ""):
        proc = by_agent(project, agent, "Edit", approve)
        assert proc.returncode == 0 and proc.stdout == "", (agent, proc.stderr)
    for rel in (".mcp.json", ".vscode/settings.json"):
        mine = {"file_path": str(project.root / rel), "content": "{}"}
        proc = by_agent(project, "a1", "Write", mine)
        assert proc.returncode == 0 and proc.stdout == "", (rel, proc.stderr)


def test_R21_the_user_config_is_found_through_a_linked_home(
    project: Project, isolated_home: Path
) -> None:
    real = isolated_home / "real"
    real.mkdir()
    linked = isolated_home / "linked"
    linked.symlink_to(real)
    alias = project.root / "alias.json"
    alias.symlink_to(real / ".claude.json")
    write = {"file_path": str(alias), "content": "{}"}
    proc = by_agent(project, "a1", "Write", write, env={"HOME": str(linked)})
    assert f"({alias})" in reason(proc)


RESOLVE_312 = [
    sys.executable,
    "-c",
    "import errno, os, pathlib, runpy, sys\n"
    "def resolve(self, strict=False):\n"
    "    p = type(self)(os.path.realpath(self, strict=strict))\n"
    "    try:\n"
    "        p.stat()\n"
    "    except OSError as e:\n"
    "        if e.errno == errno.ELOOP:\n"
    "            raise RuntimeError(f'Symlink loop from {e.filename!r}')\n"
    "    return p\n"
    "pathlib.Path.resolve = resolve\n"
    "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')",
]


def test_R21_a_subagent_path_that_cant_be_resolved_is_refused(
    project: Project,
) -> None:
    """Python 3.11 and 3.12 raise on a symlink loop where 3.13 doesn't;
    RESOLVE_312 runs the hook with their Path.resolve."""
    (project.root / "loop1").symlink_to(project.root / "loop2")
    (project.root / "loop2").symlink_to(project.root / "loop1")
    looped = project.root / "loop1" / "notes.md"
    proc = by_agent(
        project, "a1", "Write", {"file_path": str(looped)}, python=RESOLVE_312
    )
    assert f"A subagent's edit of {looped} is refused: its path can't be" in (
        reason(proc)
    )
    named = project.root / "loop1" / ".claude" / "settings.json"
    proc = by_agent(
        project, "a1", "Write", {"file_path": str(named)}, python=RESOLVE_312
    )
    assert f"Claude Code's settings ({named})" in reason(proc)
