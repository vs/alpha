"""The plugin's own SessionStart hook (spec, R11.5): hooks/hooks.json runs
hooks/session-start.sh, which asks `alpha session-start` only in alpha
projects and never fails a session."""

import json
import os
import shutil
import subprocess
from pathlib import Path

from helpers import generated_repo, git

from alpha.cli import PLUGIN_ROOT

SCRIPT = PLUGIN_ROOT / "hooks/session-start.sh"


def run_hook(cwd: Path, env: dict[str, str] | None = None):
    base = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_ROOT"}
    return subprocess.run(
        ["sh", str(SCRIPT)],
        cwd=cwd,
        env={**base, **(env or {})},
        capture_output=True,
        text=True,
        timeout=30,
    )


def stub_path(tmp_path: Path) -> dict[str, str]:
    """A PATH whose python3 only leaves a marker and fails; it writes the
    marker by redirection, since touch isn't on that PATH."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    python = bin_dir / "python3"
    python.write_text('#!/bin/sh\n: > "$MARKER"\nexit 1\n')
    python.chmod(0o755)
    for tool in ("git", "dirname", "sh"):
        found = shutil.which(tool)
        assert found is not None, tool
        (bin_dir / tool).symlink_to(found)
    return {"PATH": str(bin_dir), "MARKER": str(tmp_path / "marker")}


def behind_project(target: Path) -> Path:
    project = generated_repo(target, "python-ml-single")
    path = project / ".claude/alpha/project.json"
    data = json.loads(path.read_text())
    data["installed"]["kit_version"] = "0.0.1"
    path.write_text(json.dumps(data))
    return project


def test_R11_5_the_plugin_wires_its_session_start_hook():
    hooks = json.loads((PLUGIN_ROOT / "hooks/hooks.json").read_text())
    command = 'sh "${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh"'
    assert hooks == {
        "hooks": {
            "SessionStart": [
                {
                    "matcher": "startup|resume|clear",
                    "hooks": [{"type": "command", "command": command, "timeout": 10}],
                }
            ]
        }
    }


def test_R11_5_the_hook_runs_no_python_outside_alpha_projects(
    tmp_path: Path, git_env: None
):
    env = stub_path(tmp_path)
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    done = run_hook(repo, env)
    assert (done.stdout, done.returncode) == ("", 0), done.stderr
    assert not Path(env["MARKER"]).exists()


def test_R11_5_a_failing_check_stays_silent(tmp_path: Path, git_env: None):
    env = stub_path(tmp_path)
    project = behind_project(tmp_path / "p")
    done = run_hook(project, env)
    assert (done.stdout, done.stderr, done.returncode) == ("", "", 0)
    assert Path(env["MARKER"]).exists()


def test_R11_5_the_hook_finds_the_project_from_a_subfolder(
    tmp_path: Path, git_env: None
):
    project = behind_project(tmp_path / "p")
    sub = project / "src/x"
    sub.mkdir(parents=True)
    done = run_hook(sub)
    assert done.returncode == 0, done.stderr
    claude = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert f"/alpha:update {project.resolve()}" in claude
    assert str(sub.resolve()) not in claude
