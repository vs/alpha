import json
import os
import time
from pathlib import Path

import pytest
from helpers import old_python

from .conftest import OLD_PYTHON, Project, stub_git

HOOKS_PATH = ".claude/alpha/githooks"


def start(project: Project, **extra: object):
    return project.run_hook(
        "session_start.py", {"hook_event_name": "SessionStart", **extra}
    )


def install_shim(project: Project) -> None:
    project.write(f"{HOOKS_PATH}/commit-msg", "#!/bin/sh\n")


def context(out: str) -> str:
    data = json.loads(out)
    assert data["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    return data["hookSpecificOutput"]["additionalContext"]


def commit(project: Project) -> str:
    project.write("a.txt", "a")
    project.git("add", "a.txt")
    project.git("commit", "-q", "-m", "feat: Add a")
    return project.git("rev-parse", "HEAD").stdout.strip()


def test_warns_when_hooks_path_unset(project: Project) -> None:
    install_shim(project)
    result = start(project)
    assert result.returncode == 0
    text = context(result.stdout)
    assert text.startswith("alpha: ")
    assert f"git config core.hooksPath {HOOKS_PATH}" in text


def test_no_warning_when_git_cant_answer(project: Project) -> None:
    install_shim(project)
    path = stub_git(project.root.parent / f"{project.root.name}-bin", "exit 128")
    result = project.run_hook("session_start.py", {}, env={"PATH": path})
    assert result.returncode == 0
    assert "hook not active" not in context(result.stdout)


def test_no_warning_when_hooks_path_set(project: Project) -> None:
    install_shim(project)
    project.git("config", "core.hooksPath", HOOKS_PATH)
    result = start(project)
    assert result.returncode == 0
    assert "core.hooksPath" not in context(result.stdout)


def test_no_warning_when_hooks_path_names_alphas_folder_absolutely(
    project: Project,
) -> None:
    """Claude Code's worktrees name alpha's hooks folder by absolute path."""
    install_shim(project)
    project.git("config", "core.hooksPath", str(project.root / HOOKS_PATH))
    assert "core.hooksPath" not in context(start(project).stdout)
    project.git("config", "core.hooksPath", str(project.root / "other-hooks"))
    assert "core.hooksPath" in context(start(project).stdout)


def test_no_hooks_path_warning_without_shim(project: Project) -> None:
    assert "core.hooksPath" not in context(start(project).stdout)


def test_no_hooks_path_warning_without_principles(project: Project) -> None:
    (project.root / "docs" / "alpha" / "principles.toml").unlink()
    install_shim(project)
    assert start(project).stdout == ""


def test_malformed_principles_warns(project: Project) -> None:
    project.write("docs/alpha/principles.toml", "not = [valid")
    text = context(start(project).stdout)
    assert "docs/alpha/principles.toml is not valid TOML" in text
    assert "git checkout" in text


def test_principles_that_arent_utf_8_warn(project: Project) -> None:
    sha = commit(project)
    install_shim(project)
    (project.root / "docs/alpha/principles.toml").write_bytes(b'name = "\xff"\n')
    text = context(start(project).stdout)
    assert "docs/alpha/principles.toml is not valid TOML" in text
    assert baseline(project) == sha


def test_multiple_warnings_are_combined(project: Project) -> None:
    install_shim(project)
    project.write("docs/alpha/principles.toml", "not = [valid")
    text = context(start(project).stdout)
    assert "core.hooksPath" in text
    assert "not valid TOML" in text


def test_records_head_as_baseline_silently(project: Project) -> None:
    sha = commit(project)
    project.git("config", "core.hooksPath", HOOKS_PATH)
    result = start(project, source="resume")
    assert "warning" not in context(result.stdout)
    assert (
        project.root / ".claude/alpha/state/session-base"
    ).read_text().strip() == sha


def baseline(project: Project) -> str:
    return (project.root / ".claude/alpha/state/session-base").read_text().strip()


def commit_b(project: Project) -> str:
    project.write("b.txt", "b")
    project.git("add", "b.txt")
    project.git("commit", "-q", "-m", "feat: Add b")
    return project.git("rev-parse", "HEAD").stdout.strip()


def test_baseline_moves_on_startup(project: Project) -> None:
    commit(project)
    start(project, source="startup")
    head = commit_b(project)
    start(project, source="startup")
    assert baseline(project) == head


@pytest.mark.parametrize("source", ["resume", "compact", "clear"])
def test_baseline_and_counter_kept_within_a_session(
    project: Project, source: str
) -> None:
    first = commit(project)
    start(project, source="startup")
    commit_b(project)
    counter = project.write(".claude/alpha/state/stop-blocks", '{"count": 2}')
    start(project, source=source)
    assert baseline(project) == first
    assert json.loads(Path(counter).read_text()) == {"count": 2}


def test_no_baseline_without_commits(project: Project) -> None:
    start(project)
    assert not (project.root / ".claude/alpha/state/session-base").exists()


def test_resets_stop_blocks_counter(project: Project) -> None:
    counter = project.write(".claude/alpha/state/stop-blocks", '{"count": 2}')
    start(project)
    assert json.loads(Path(counter).read_text()) == {"count": 0}


def test_old_python_warns_that_hooks_are_off(project: Project) -> None:
    result = project.run_hook(
        "session_start.py", {"hook_event_name": "SessionStart"}, python=OLD_PYTHON
    )
    assert result.returncode == 0
    data = json.loads(result.stdout)
    text = data["hookSpecificOutput"]["additionalContext"]
    assert data["systemMessage"] == text
    assert "alpha needs Python 3.11+ (found 3.9)" in text
    assert "uv python install 3.12" in text
    assert "hooks are off" in text
    assert "git refuses commits" in text


def test_old_python_is_silent_outside_alpha_projects(project: Project) -> None:
    (project.root / "docs" / "alpha" / "principles.toml").unlink()
    result = project.run_hook("session_start.py", {}, python=OLD_PYTHON)
    assert result.returncode == 0 and result.stdout == ""


def test_real_old_python_warns_that_hooks_are_off(project: Project) -> None:
    exe = old_python()
    result = project.run_hook("session_start.py", {}, python=[exe])
    assert result.returncode == 0, result.stderr
    text = json.loads(result.stdout)["systemMessage"]
    assert "alpha needs Python 3.11+ (found 3." in text


def test_startup_clears_only_stale_records(project: Project) -> None:
    """A crashed session or subagent never removes its records; another
    session's live ones, in the same checkout, must stay."""
    state = project.root / ".claude/alpha/state"
    state.mkdir(parents=True, exist_ok=True)
    stale = [
        state / "agent-a1.json",
        state / "agent-a1-blocks",
        state / "session-files-old.json",
        state / "session-base-old",
        state / "bash-toolu_1.json",
    ]
    live = [state / "agent-a2.json", state / "session-files-other.json"]
    for path in [*stale, *live]:
        path.write_text("{}")
    month_ago = time.time() - 31 * 86400
    for path in stale:
        os.utime(path, (month_ago, month_ago))
    project.run_hook("session_start.py", {"source": "resume"})
    assert all(path.exists() for path in stale)
    project.run_hook("session_start.py", {"source": "startup"})
    assert not any(path.exists() for path in stale)
    assert all(path.exists() for path in live)


def _chained(project: Project) -> None:
    data = project.principles()
    data["git"]["hooks"] = "chain"
    project.write_principles(data)
    install_shim(project)
    project.git("config", "core.hooksPath", ".husky")


def test_session_start_accepts_a_chained_hook(project: Project) -> None:
    _chained(project)
    project.write(
        ".husky/commit-msg",
        'npx lint-staged\nsh .claude/alpha/githooks/commit-msg "$1"\n',
    )
    text = context(start(project).stdout)
    assert "commit check not chained" not in text and "core.hooksPath" not in text


def test_session_start_warns_when_the_chain_is_missing(project: Project) -> None:
    _chained(project)
    project.write(".husky/commit-msg", "npx lint-staged\n")
    text = context(start(project).stdout)
    assert "commit check not chained" in text
    assert 'sh .claude/alpha/githooks/commit-msg "$1"' in text


def test_chain_through_git_hooks_folder(project: Project) -> None:
    _chained(project)
    project.git("config", "--unset", "core.hooksPath")
    project.write(
        ".git/hooks/commit-msg",
        '#!/bin/sh\nsh .claude/alpha/githooks/commit-msg "$1"\n',
    )
    assert "not chained" not in context(start(project).stdout)


def test_chain_through_a_hook_managers_own_file(project: Project) -> None:
    _chained(project)
    data = project.principles()
    data["git"]["hook_files"] = [".husky/commit-msg"]
    project.write_principles(data)
    project.git("config", "core.hooksPath", ".husky/_")
    project.write(".husky/_/commit-msg", '#!/bin/sh\nexec sh .husky/commit-msg "$@"\n')
    project.write(".husky/commit-msg", 'sh .claude/alpha/githooks/commit-msg "$1"\n')
    assert "not chained" not in context(start(project).stdout)
