import io
import json
import subprocess
from typing import Any

import post_edit
import pytest
from helpers import complex_function, kit_ruff

from .conftest import Project

LINT_FAIL = "python3 -c \"import sys; print('E1 bad'); sys.exit(1)\""


def run(
    project: Project, rel: str, tool: str = "Edit"
) -> subprocess.CompletedProcess[str]:
    target = project.root / rel
    if project.root in target.resolve().parents:
        target.parent.mkdir(parents=True, exist_ok=True)
    tool_input: dict[str, Any] = {"file_path": str(target)}
    return project.run_hook(
        "post_edit.py",
        {"tool_name": tool, "tool_input": tool_input, "tool_response": {}},
    )


def marker_cmd(name: str) -> str:
    return f"python3 -c \"import sys; open('{name}', 'a').write(sys.argv[1] + '|')\""


def test_lint_failure_blocks_with_output(project: Project) -> None:
    project.set_commands("api", lint_file=LINT_FAIL)
    proc = run(project, "api/src/app.py")
    assert proc.returncode == 2
    assert "E1 bad" in proc.stderr
    assert "Fix the lint errors above in api/src/app.py." in proc.stderr


def test_R19_an_edit_is_formatted_and_linted(project: Project) -> None:
    project.set_commands(
        "api",
        format_file=marker_cmd("fmt.marker") + " {file}",
        lint_file=marker_cmd("lint.marker") + " {file}",
    )
    proc = run(project, "api/src/app.py", tool="Write")
    assert proc.returncode == 0
    assert (project.root / "api" / "fmt.marker").read_text() == "src/app.py|"
    assert (project.root / "api" / "lint.marker").read_text() == "src/app.py|"


def test_R19_complexity_blocks_new_code(project: Project) -> None:
    project.write("api/src/app.py", complex_function("tangled"))
    project.set_commands("api", lint_file=kit_ruff(project.root / "api") + " {file}")
    proc = run(project, "api/src/app.py")
    assert proc.returncode == 2, proc.stderr
    assert "C901 `tangled` is too complex (12 > 10)" in proc.stderr


def test_file_is_shell_quoted(project: Project) -> None:
    project.set_commands("api", format_file=marker_cmd("fmt.marker") + " {file}")
    assert run(project, "api/src/my app.py").returncode == 0
    assert (project.root / "api" / "fmt.marker").read_text() == "src/my app.py|"


def test_test_glob_files_are_checked(project: Project) -> None:
    project.set_commands("api", lint_file=LINT_FAIL)
    assert run(project, "api/tests/test_x.py").returncode == 2


def test_unmatched_file_runs_nothing(project: Project) -> None:
    project.set_commands("api", format_file=marker_cmd("fmt.marker") + " x")
    proc = run(project, "api/README.md")
    assert proc.returncode == 0
    assert not (project.root / "api" / "fmt.marker").exists()


def test_outside_component_and_root_pass(project: Project) -> None:
    assert run(project, "README.md").returncode == 0
    assert run(project, "../elsewhere/x.py").returncode == 0


def test_other_tools_ignored(project: Project) -> None:
    project.set_commands("api", lint_file=LINT_FAIL)
    assert run(project, "api/src/app.py", tool="Read").returncode == 0


def test_exit_127_gives_setup_hint(project: Project) -> None:
    project.set_commands("api", lint_file="sh -c 'exit 127'", setup="uv sync")
    proc = run(project, "api/src/app.py")
    assert proc.returncode == 2
    assert "sh is not installed for component api. Run its setup command: uv sync" in (
        proc.stderr
    )


def test_missing_command_gives_setup_hint(project: Project) -> None:
    project.set_commands("api", format_file="nonexistent-tool-xyz {file}", setup="s")
    proc = run(project, "api/src/app.py")
    assert proc.returncode == 2
    assert (
        "nonexistent-tool-xyz is not installed for component api. "
        "Run its setup command: s"
    ) in proc.stderr


def test_format_failure_blocks_and_skips_lint(project: Project) -> None:
    project.set_commands(
        "api",
        format_file="python3 -c \"import sys; print('syntax error'); sys.exit(1)\"",
        lint_file=marker_cmd("lint.marker") + " x",
    )
    proc = run(project, "api/src/app.py")
    assert proc.returncode == 2
    assert "syntax error" in proc.stderr
    assert (
        "Formatting failed for api/src/app.py. Fix the syntax error above."
        in proc.stderr
    )
    assert not (project.root / "api" / "lint.marker").exists()


def test_output_tail_is_last_60_lines(project: Project) -> None:
    project.set_commands(
        "api",
        lint_file='python3 -c "import sys; '
        "print('\\n'.join(f'L{i}' for i in range(100))); sys.exit(1)\"",
    )
    proc = run(project, "api/src/app.py")
    assert "L99" in proc.stderr and "L40" in proc.stderr
    assert "L39\n" not in proc.stderr


def test_timeout_blocks_naming_command(project: Project, monkeypatch: Any) -> None:
    monkeypatch.setattr(post_edit, "TIMEOUT", 1)
    code = None
    try:
        post_edit.run_command("sleep 5", project.root)
    except post_edit.TimedOut:
        code = "timeout"
    assert code == "timeout"


def test_a_file_command_that_times_out_blocks(
    project: Project,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    project.set_commands("api", format_file="sleep 600")
    target = project.write("api/src/app.py", "x = 1\n")
    call = {
        "tool_name": "Edit",
        "tool_input": {"file_path": str(target)},
        "cwd": str(project.root),
    }
    monkeypatch.setattr(post_edit, "TIMEOUT", 1)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(call)))
    with pytest.raises(SystemExit) as stopped:
        post_edit.main()
    assert stopped.value.code == 2
    said = capsys.readouterr().err
    assert "sleep 600 took longer than 1s on api/src/app.py." in said


def test_flat_layout_file_is_formatted(project: Project) -> None:
    project.set_commands("api", format_file=marker_cmd("fmt.marker") + " {file}")
    assert run(project, "api/main.py").returncode == 0
    assert (project.root / "api" / "fmt.marker").read_text() == "main.py|"


def test_vendored_file_is_not_formatted(project: Project) -> None:
    project.set_commands("api", format_file=LINT_FAIL)
    assert run(project, "api/.venv/lib/site.py").returncode == 0


def run_as(project: Project, rel: str, agent: str) -> None:
    target = project.root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("x = 1\n")
    proc = project.run_hook(
        "post_edit.py",
        {
            "tool_name": "Write",
            "tool_input": {"file_path": str(target)},
            "agent_id": agent,
            "agent_type": "general-purpose",
            "session_id": "s1",
        },
    )
    assert proc.returncode == 0, proc.stderr


def test_post_edit_records_subagent_files(project: Project) -> None:
    run_as(project, "api/src/x.py", "a1")
    run_as(project, "api/src/x.py", "a1")
    run_as(project, "docs/notes.md", "a1")
    state = project.root / ".claude/alpha/state"
    files = ["api/src/x.py", "docs/notes.md"]
    assert json.loads((state / "agent-a1.json").read_text())["files"] == files
    assert json.loads((state / "session-files-s1").read_text())["files"] == files


def test_main_session_edits_are_not_recorded_as_a_subagent_s(project: Project) -> None:
    run(project, "api/src/x.py")
    assert not list((project.root / ".claude/alpha/state").glob("agent-*"))


def test_R35_a_not_code_file_is_left_alone(project: Project) -> None:
    project.set_not_code("api/examples")
    project.set_commands(
        "api",
        format_file=marker_cmd("fmt.marker") + " {file}",
        lint_file=LINT_FAIL,
    )
    proc = run(project, "api/examples/app.py")
    assert proc.returncode == 0 and proc.stderr == ""
    assert not (project.root / "api" / "fmt.marker").exists()
    assert run(project, "api/src/app.py").returncode == 2
    assert (project.root / "api" / "fmt.marker").read_text() == "src/app.py|"


def test_R20_an_edit_is_recorded_without_readable_principles(
    unreadable: Project,
) -> None:
    path = unreadable.write("api/src/a.py", "x = 1\n")
    payload = {
        "tool_name": "Write",
        "tool_input": {"file_path": str(path)},
        "session_id": "s1",
    }
    proc = unreadable.run_hook("post_edit.py", payload)
    assert proc.returncode == 0, proc.stderr
    record = unreadable.root / ".claude/alpha/state/session-files-s1"
    assert json.loads(record.read_text())["files"] == ["api/src/a.py"]
