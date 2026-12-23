import json
from typing import Any

from .conftest import Project

STATE = ".claude/alpha/state"


def bash(project: Project, event: str, **extra: Any) -> None:
    payload = {
        "hook_event_name": event,
        "tool_name": "Bash",
        "tool_input": {"command": "true"},
        "tool_use_id": "toolu_1",
        "session_id": "s1",
        **extra,
    }
    proc = project.run_hook("bash_files.py", payload)
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr


def recorded(project: Project, name: str) -> list[str]:
    return json.loads((project.root / STATE / name).read_text())["files"]


def test_R20_a_shell_command_s_changes_are_recorded_for_its_session(
    project: Project,
) -> None:
    """Only the files the command moved: an uncommitted file it left alone
    is not its session's; a deleted one is, one with a space in its name,
    one it committed, and one it wrote and committed in the same command."""
    project.write("kept.txt", "a\n")
    project.write("gone.txt", "a\n")
    project.write("committed.txt", "a\n")
    project.write("my module.py", "a\n")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "chore: Baseline")
    project.write("kept.txt", "dirty before\n")
    project.write("committed.txt", "b\n")
    bash(project, "PreToolUse", agent_id="a1")
    project.write("new.md", "x\n")
    project.write("my module.py", "b\n")
    (project.root / "gone.txt").unlink()
    project.write("made.py", "x\n")
    project.git("add", "made.py")
    project.git("commit", "-q", "-m", "chore: Commit", "--", "committed.txt", "made.py")
    bash(project, "PostToolUseFailure", agent_id="a1")
    files = ["committed.txt", "gone.txt", "made.py", "my module.py", "new.md"]
    assert sorted(recorded(project, "session-files-s1")) == files
    assert sorted(recorded(project, "agent-a1.json")) == files
    assert not list((project.root / STATE).glob("bash-*"))


def test_a_command_without_a_snapshot_records_nothing(project: Project) -> None:
    project.write("a.txt", "x\n")
    bash(project, "PostToolUse")
    assert not (project.root / STATE / "session-files-s1").exists()


def test_R20_what_another_session_records_meanwhile_stays_its_own(
    project: Project,
) -> None:
    """Session s1 runs a long command while session s2 edits files: the
    edits are s2's, one s2 had edited before too. A file s2 recorded before
    the command started, which the command then changes, is s1's too."""
    project.git("commit", "-q", "--allow-empty", "-m", "chore: Baseline")

    def s2_writes(rel: str, text: str) -> None:
        path = project.write(rel, text)
        payload = {
            "tool_name": "Write",
            "tool_input": {"file_path": str(path)},
            "session_id": "s2",
        }
        assert project.run_hook("post_edit.py", payload).returncode == 0

    s2_writes("shared.md", "x\n")
    s2_writes("again.md", "x\n")
    bash(project, "PreToolUse")
    s2_writes("readme.md", "theirs\n")
    s2_writes("again.md", "theirs again\n")
    project.write("mine.txt", "x\n")
    project.write("shared.md", "y\n")
    bash(project, "PostToolUse")
    assert sorted(recorded(project, "session-files-s1")) == ["mine.txt", "shared.md"]


def test_R20_a_shell_command_is_recorded_without_readable_principles(
    unreadable: Project,
) -> None:
    bash(unreadable, "PreToolUse")
    unreadable.write("new.md", "x\n")
    bash(unreadable, "PostToolUse")
    assert recorded(unreadable, "session-files-s1") == ["new.md"]
