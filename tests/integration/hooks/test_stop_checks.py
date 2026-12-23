import contextlib
import errno
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import _common
import pytest
import review
import stop_checks
import waiver
from helpers import track_latin1_name

from .conftest import HOOKS, PRINCIPLES, STUB, Project, put_first_on_path

FAIL = "python3 -c \"import sys; print('boom'); sys.exit(1)\""
PAYLOAD: dict[str, Any] = {"hook_event_name": "Stop", "stop_hook_active": False}
AWS_KEY = "AKIA" + "A" * 16
PASSWORD = "hunter2" * 2
MIGRATION = "api/migrations/versions/0001_init.sql"
RESTORE = (
    f"Fix it with an edit, or restore it with git checkout HEAD -- {PRINCIPLES}, "
    "which drops uncommitted edits to it and, in a merge, the other branch's side. "
    "If HEAD has none, write it back from the last commit that had it (git log -- "
    f"{PRINCIPLES}). "
)


EVERY_STEP = tuple(stop_checks.COMMAND_PRINCIPLES)


def marker_cmd(name: str) -> str:
    return f"python3 -c \"open('{name}', 'a').write('x')\""


def commit_all(project: Project) -> None:
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "chore: Baseline")


def on_a_branch(project: Project, rel: str) -> None:
    """Commit one file on a feature branch, so the review brief reviews it."""
    project.git("switch", "-q", "-c", "feature")
    project.git("add", "--", rel)
    project.git("commit", "-q", "-m", f"feat: Change {rel}")


def run(project: Project) -> subprocess.CompletedProcess[str]:
    return project.run_hook("stop_checks.py", PAYLOAD)


def reason(proc: subprocess.CompletedProcess[str]) -> str:
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert out["decision"] == "block"
    return out["reason"]


def counter(project: Project) -> int:
    path = project.root / ".claude" / "alpha" / "state" / "stop-blocks"
    return json.loads(path.read_text())["count"] if path.exists() else 0


def test_secret_in_new_file_blocks_without_value(project: Project) -> None:
    commit_all(project)
    project.write("notes.txt", f"one\ntwo\nkey = {AWS_KEY}\n")
    text = reason(run(project))
    assert text.startswith("alpha checks before stopping:\n1. ")
    assert "notes.txt:3" in text
    assert "move it to the environment and reference it by name" in text
    assert AWS_KEY not in text


def test_secret_in_added_line_of_tracked_file(project: Project) -> None:
    project.write("a.txt", "x\n")
    commit_all(project)
    project.write("a.txt", f"x\npassword = '{PASSWORD}'\n")
    text = reason(run(project))
    assert "a.txt:2" in text
    assert "hunter2" not in text


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("diff.noprefix", "false"),
        ("diff.noprefix", "true"),
        ("diff.mnemonicPrefix", "true"),
        ("diff.dstPrefix", "new/"),
        ("diff.external", "true"),
        ("diff.masked.textconv", "sed s/AKIA/x/"),
        ("diff.interHunkContext", "9"),
        ("color.ui", "always"),
        ("core.quotePath", "true"),
        ("diff.renames", "false"),
    ],
)
def test_R20_a_secret_is_found_under_any_diff_prefix(
    project: Project, key: str, value: str
) -> None:
    project.write(".gitattributes", "*.txt diff=masked\n")
    project.write("a.txt", "one\ntwo\n")
    commit_all(project)
    project.git("config", key, value)
    project.write("a.txt", f"ONE\ntwo\n{AWS_KEY}\n")
    assert "1. a.txt:3: looks like a secret" in reason(run(project))


NAMES = ["a b.txt", "\u00e9.txt", "a\tb.txt", 'a "b".txt']


@pytest.mark.parametrize("prefix", ["diff.noprefix", "diff.mnemonicPrefix", None])
@pytest.mark.parametrize("name", NAMES)
def test_R20_a_secret_is_found_in_a_file_of_any_name(
    project: Project, name: str, prefix: str | None
) -> None:
    project.write(name, "one\n")
    commit_all(project)
    if prefix is not None:
        project.git("config", prefix, "true")
    project.write(name, f"one\n{AWS_KEY}\n")
    project.write(f"new {name}", f"{AWS_KEY}\n")
    text = reason(run(project))
    assert f"{name}:2: looks like a secret" in text
    assert f"new {name}:1: looks like a secret" in text


@pytest.mark.parametrize(
    ("key", "value"),
    [("diff.noprefix", "true"), ("diff.mnemonicPrefix", "true"), ("diff.renames", "1")],
)
def test_R20_a_secret_added_to_a_renamed_file_is_found(
    project: Project, key: str, value: str
) -> None:
    kept = "".join(f"line {n}\n" for n in range(20))
    project.write("old.txt", kept)
    commit_all(project)
    project.git("config", key, value)
    project.git("mv", "old.txt", "new.txt")
    project.write("new.txt", f"{kept}{AWS_KEY}\n")
    assert "1. new.txt:21: looks like a secret" in reason(run(project))


def test_R20_a_secret_copied_to_a_new_file_is_found(project: Project) -> None:
    """Git's copy detection would show the copy without the lines it repeats."""
    project.git("config", "diff.renames", "copies")
    known = f"{AWS_KEY}\n" + "".join(f"line {n}\n" for n in range(20))
    project.write("known.txt", known)
    commit_all(project)
    project.write("known.txt", f"{known}more\n")
    project.write("copy.txt", known)
    project.git("add", "copy.txt")
    assert "1. copy.txt:1: looks like a secret" in reason(run(project))


@pytest.mark.parametrize("separator", ["\r", "\f", "\u2028", "\v", "\x85"])
def test_R20_a_secret_after_a_character_python_splits_at_is_found(
    project: Project, separator: str
) -> None:
    (project.root / "a.txt").write_bytes(b"one\n")
    commit_all(project)
    text = f"one\na{separator}{AWS_KEY}\nwindows\r\n{AWS_KEY}\n"
    (project.root / "a.txt").write_bytes(text.encode())
    found = reason(run(project))
    assert "a.txt:2: looks like a secret" in found
    assert "a.txt:4: looks like a secret" in found


def test_R20_an_added_line_that_looks_like_a_header_is_content(
    project: Project,
) -> None:
    project.write("a.txt", "one\n")
    project.write("b.txt", "one\n")
    commit_all(project)
    project.write("a.txt", 'one\na\f+b\n++ "x\n')
    project.write("b.txt", f"one\n{AWS_KEY}\n")
    assert "b.txt:2: looks like a secret" in reason(run(project))


def test_R20_a_secret_is_found_in_a_file_git_shows_no_diff_of(
    project: Project,
) -> None:
    """A real binary file isn't read, changed or deleted, and neither it nor a
    file nobody may read hides the others."""
    project.write(".gitattributes", "*.lock -diff\n")
    for name in ("a.lock", "a.bin", "closed.txt"):
        project.write(name, "one\n")
    (project.root / "[a].bin").write_bytes(b"\0\xff\n")
    for name in ("old.bin", "new.bin"):
        (project.root / name).write_bytes(b"\0\xff\n")
    commit_all(project)
    project.write("a.lock", f"one\n{AWS_KEY}\n")
    (project.root / "old.bin").unlink()
    (project.root / "new.bin").write_bytes(b"\0\xff\n" + AWS_KEY.encode())
    (project.root / "[a].bin").write_bytes(b"\0\xff\n" + AWS_KEY.encode())
    project.write("a.bin", f"one\n{AWS_KEY}\n")
    project.write("closed.txt", "two\n").chmod(0)
    text = reason(run(project))
    assert "1. a.bin:2: looks like a secret" in text
    assert "2. a.lock:2: looks like a secret" in text
    assert "3. " not in text


def test_R20_a_secret_is_found_beside_more_binaries_than_git_takes_names(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    images = [project.root / f"{n}-{'x' * 100}.png" for n in range(10)]
    for image in images:
        image.write_bytes(b"\0one")
    project.write("a.txt", "one\n")
    commit_all(project)
    for image in images:
        image.write_bytes(b"\0two")
    project.write("a.txt", f"one\n{AWS_KEY}\n")
    project.git("add", "a.txt")
    project.git("config", "diff.mnemonicPrefix", "true")
    start: Any = subprocess.run

    def limited(args: list[str], **options: Any) -> Any:
        if sum(map(len, args)) > 1000:
            raise OSError(errno.E2BIG, os.strerror(errno.E2BIG))
        return start(args, **options)

    monkeypatch.setattr(subprocess, "run", limited)
    found, unread = stop_checks.secret_problems(project.root, {}, ["a.txt"], None)
    assert [p.split(": ")[0] for p in found] == ["a.txt:2"]
    assert unread == []

    project.write("closed.txt", "one\n")
    project.git("add", "closed.txt")
    project.write("closed.txt", "two\n").chmod(0)
    changed = ["a.txt", "closed.txt"]
    found, unread = stop_checks.secret_problems(project.root, {}, changed, None)
    assert found == []
    assert len(unread) == 1 and "for secrets: a.txt, closed.txt." in unread[0]
    quiet = {"principles": [{"id": "no-secrets", "active": False}]}
    nothing = stop_checks.secret_problems(project.root, quiet, changed, None)
    assert nothing == ([], [])


def test_R20_stop_says_when_git_cant_show_the_changes(project: Project) -> None:
    """It names the files nobody read and gives up as for any other check; a
    new file is still read, and a secret in it still blocks every time."""
    project.write("a.txt", "one\n")
    commit_all(project)
    blob = project.git("rev-parse", "HEAD:a.txt").stdout.strip()
    (project.root / ".git/objects" / blob[:2] / blob[2:]).unlink()
    project.write("a.txt", f"one\n{AWS_KEY}\n")
    project.write("new.txt", "one\n")
    edited_by(project, "a1", "a.txt")
    text = reason(subagent_stop(project, "a1"))
    assert "for secrets: a.txt. Run git diff HEAD" in text
    for _ in range(3):
        text = reason(run(project))
        assert "for secrets: a.txt. Run git diff HEAD" in text
    assert "decision" not in json.loads(run(project).stdout)
    project.write("new.txt", f"{AWS_KEY}\n")
    assert "1. new.txt:1: looks like a secret" in reason(run(project))


@pytest.mark.parametrize("known_base", [True, False])
def test_R20_stop_says_when_git_cant_list_the_changes(
    project: Project, known_base: bool
) -> None:
    """A session or subagent that changed files is told which ones nothing
    checked, and gives up as for any other check; one that changed none isn't
    asked."""
    commit_all(project)
    head = project.git("rev-parse", "HEAD").stdout.strip()
    if known_base:
        _common.write_baseline(project.root, head, "s1")
    project.write("a.txt", f"{AWS_KEY}\n")
    edited_by(project, "a1", "a.txt")
    (project.root / ".git/index").write_bytes(b"damaged")
    idle = session_stop(project, "s2")
    assert (idle.returncode, idle.stdout) == (0, "")
    assert subagent_stop(project, "a2").stdout == ""

    assert "nothing checked what you changed. Run git " in reason(run(project))
    edited = reason(subagent_stop(project, "a1"))
    assert "nothing checked these files: a.txt." in edited
    assert "You edited a.txt." in edited
    project.write(".claude/alpha/notes/heartbeat", "orchestrator: abc\n")
    assert "nothing checked what you changed." in reason(subagent_stop(project, "abc"))
    (project.root / _common.HEARTBEAT).unlink()
    _common.record_files(_common.session_files_path(project.root, "s1"), ["a.txt"])
    command = f"git diff --name-only {head}" if known_base else "git status"
    for _ in range(3):
        stop = session_stop(project, "s1")
        assert f"these files: a.txt. Run {command} to see" in reason(stop)
    stop = session_stop(project, "s1")
    assert "decision" not in json.loads(stop.stdout)


def test_R20_only_files_changed_since_the_last_pass_went_unchecked(
    project: Project,
) -> None:
    project.write("a.txt", "one\n")
    commit_all(project)
    record = _common.session_files_path(project.root, "s1")
    _common.record_files(record, ["a.txt"])
    assert session_stop(project, "s1").stdout == ""
    (project.root / ".git/index").write_bytes(b"damaged")
    assert session_stop(project, "s1").stdout == ""
    _common.record_files(record, ["b.txt"])
    assert "these files: b.txt. Run" in reason(session_stop(project, "s1"))


def test_R20_stop_says_when_git_is_gone(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    commit_all(project)
    head = project.git("rev-parse", "HEAD").stdout.strip()
    monkeypatch.setenv("PATH", str(project.root / "nowhere"))
    listed = stop_checks.changed_since(project.root, head, {})
    assert listed == ([], f"git diff --name-only {head}")


def test_R20_stop_says_both_when_git_and_the_principles_fail(
    unreadable: Project,
) -> None:
    _common.record_files(_common.session_files_path(unreadable.root, "s1"), ["a.txt"])
    (unreadable.root / ".git/index").write_bytes(b"damaged")
    text = reason(session_stop(unreadable, "s1"))
    assert "nothing checked these files: a.txt." in text
    assert f"alpha can't read {PRINCIPLES}" in text


def test_R20_nothing_counts_as_tested_when_git_cant_list_the_changes(
    project: Project,
) -> None:
    commit_all(project)
    (project.root / ".git/index").write_bytes(b"damaged")
    problem = stop_checks.untested_problem(project.root, project.principles())
    assert problem is not None and "git can't list what changed" in problem
    done = project.run_tests()
    assert done.returncode == 1 and "git can't list what changed" in done.stderr


def test_R20_stop_blocks_while_the_principles_cant_be_read(
    unreadable: Project,
) -> None:
    unreadable.write("notes.txt", f"{AWS_KEY}\n")
    text = reason(run(unreadable))
    assert "1. notes.txt:1: looks like a secret" in text
    unreadable.write("notes.txt", "clean\n")
    for _ in range(3):
        text = reason(run(unreadable))
        assert f"alpha can't read {PRINCIPLES}" in text
        assert RESTORE in text
    given_up = run(unreadable)
    assert "decision" not in json.loads(given_up.stdout)
    assert "decision" not in json.loads(run(unreadable).stdout)
    unreadable.git("checkout", "HEAD", "--", PRINCIPLES)
    assert "can't read" not in run(unreadable).stdout


def test_R20_a_session_that_changed_nothing_stops_without_the_principles(
    unreadable: Project,
) -> None:
    proc = session_stop(unreadable, "s1")
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr


@pytest.mark.parametrize("unreadable", ["conflict"], indirect=True)
def test_R20_a_subagent_answers_for_the_principles_only_when_it_broke_them(
    unreadable: Project,
) -> None:
    unreadable.write("notes.txt", "x\n")
    edited_by(unreadable, "a1", "notes.txt")
    assert subagent_stop(unreadable, "a1").stdout == ""
    edited_by(unreadable, "a1", PRINCIPLES)
    assert f"alpha can't read {PRINCIPLES}" in reason(subagent_stop(unreadable, "a1"))
    commit_all(unreadable)
    unreadable.write("notes.txt", "y\n")
    unreadable.write(".claude/alpha/notes/heartbeat", "orchestrator: abc\n")
    assert f"alpha can't read {PRINCIPLES}" in reason(subagent_stop(unreadable, "abc"))


def test_R20_a_principle_switched_off_stays_off_beside_a_wrong_setting(
    project: Project,
) -> None:
    project.drop_principle("no-secrets")
    data = project.principles()
    project.write_principles({**data, "not_code": "examples"})
    project.write("node_modules/.package-lock.json", "{}\n")
    project.write("notes.txt", f"{AWS_KEY}\n")
    text = reason(run(project))
    assert "not_code isn't a list of strings" in text
    assert "looks like a secret" not in text
    assert "untracked dependency folder node_modules" in text


@pytest.mark.parametrize("script", ["stop_checks.py", "post_edit.py", "bash_files.py"])
def test_a_repository_without_alpha_is_left_alone(tmp_path: Path, script: str) -> None:
    project = Project(tmp_path)
    project.git("init", "-q")
    path = project.write("notes.txt", f"{AWS_KEY}\n")
    proc = project.run_hook(
        script,
        {
            "hook_event_name": "Stop" if script == "stop_checks.py" else "PreToolUse",
            "session_id": "s1",
            "tool_name": "Write" if script == "post_edit.py" else "Bash",
            "tool_input": {"file_path": str(path), "command": "true"},
            "tool_use_id": "t1",
        },
    )
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", "")
    assert not (tmp_path / ".claude").exists()


def test_the_tests_command_fails_without_readable_principles(
    unreadable: Project,
) -> None:
    proc = unreadable.run_tests()
    assert proc.returncode == 1 and proc.stdout == ""
    assert f"alpha can't read {PRINCIPLES}" in proc.stderr
    assert RESTORE in proc.stderr


@pytest.mark.parametrize("committed", [True, False])
def test_R20_stop_names_a_new_file_git_cant_name(
    project: Project, monkeypatch: pytest.MonkeyPatch, committed: bool
) -> None:
    """Its name isn't UTF-8, so Stop can't open it to look for secrets."""
    if committed:
        commit_all(project)
    odd = "caf\ufffd.env"
    listed: tuple[list[str], list[str]] = ([odd], [])

    def untracked(root: Path, principles: dict[str, Any]) -> Any:
        return listed

    monkeypatch.setattr(stop_checks, "untracked", untracked)
    found = stop_checks.secret_problems(project.root, project.principles(), [odd], None)
    assert found[0] == [] and len(found[1]) == 1
    assert odd in found[1][0] and "aren't UTF-8" in found[1][0]
    assert "Rename" in found[1][0]


def test_R22_a_test_pass_covers_a_file_whose_name_isnt_utf8(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The gate's remembered pass hashes the file itself, not a name no file
    has, whose content could change unseen."""
    commit_all(project)
    track_latin1_name(project.root, "a.py")
    asked: list[str] = []
    real = stop_checks.files_hash

    def files_hash(root: Path, files: list[str]) -> str:
        asked.extend(files)
        return real(root, files)

    monkeypatch.setattr(stop_checks, "files_hash", files_hash)
    assert stop_checks.tree_hash(project.root, {"path": "."}, {})
    assert b"caf\xe9-a.py" in [os.fsencode(rel) for rel in asked]


def test_secret_without_any_commit(project: Project) -> None:
    project.write("a.txt", f"x\n{AWS_KEY}\n")
    assert "a.txt:2" in reason(run(project))


def test_binary_and_state_files_are_not_scanned(project: Project) -> None:
    commit_all(project)
    (project.root / "blob.bin").write_bytes(b"\0" + AWS_KEY.encode())
    project.write(".claude/alpha/state/x", AWS_KEY)
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""


def test_source_without_tests_blocks(project: Project) -> None:
    commit_all(project)
    project.write("api/src/app.py", "x = 1\n")
    text = reason(run(project))
    assert "api: source changed (api/src/app.py) but no tests changed." in text
    assert "Principle tests-first-class: add or update tests." in text


def run_waiver(project: Project, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(HOOKS / "waiver.py"), *args],
        cwd=project.root,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project.root)},
        capture_output=True,
        text=True,
    )


def test_R20_a_waiver_holds_until_the_file_changes(
    project: Project,
) -> None:
    commit_all(project)
    project.write("api/src/app.py", "x = 1\n")
    assert (
        "If a file needs none (a rename, a constant, wiring), say why in a test "
        'waiver: python3 .claude/alpha/hooks/waiver.py "<why>" <path> ...'
    ) in reason(run(project))
    done = run_waiver(project, "renames a constant only", "api/src/app.py")
    assert done.returncode == 0, done.stderr
    assert done.stdout == "waiver recorded: the principles-reviewer checks the reason\n"
    assert (project.root / ".claude/alpha/state/waivers.json").is_file()
    assert waiver.waivers(project.root) == {"api/src/app.py": "renames a constant only"}
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout
    on_a_branch(project, "api/src/app.py")
    assert (
        "## Source changes Claude says need no test (check each reason)\n\n"
        "- api/src/app.py: renames a constant only" in review.brief(project.root)
    )
    project.write("api/src/app.py", "x = 2\n")
    assert "api: source changed (api/src/app.py)" in reason(run(project))


@pytest.mark.parametrize(
    ("args", "says"),
    [
        (["trivial", "api/src/app.py"], "give the reason in a few words"),
        (["renames it only", "/elsewhere/app.py"], "isn't in this project"),
    ],
)
def test_a_waiver_needs_a_reason_and_a_project_file(
    project: Project, args: list[str], says: str
) -> None:
    commit_all(project)
    done = run_waiver(project, *args)
    assert done.returncode == 1
    assert says in done.stderr


def test_tests_matched_per_component(project: Project) -> None:
    commit_all(project)
    project.write("api/src/app.py", "x = 1\n")
    project.write("web/tests/a.ts", "x\n")
    text = reason(run(project))
    assert "api: source changed" in text and "web: source changed" not in text


def test_source_and_tests_pass_and_reset_counter(project: Project) -> None:
    commit_all(project)
    project.write(".claude/alpha/state/stop-blocks", '{"count": 2}')
    project.write("api/src/app.py", "x = 1\n")
    project.write("api/tests/test_app.py", "x = 1\n")
    project.set_commands("api", typecheck=marker_cmd("t.marker"))
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""
    assert (project.root / "api" / "t.marker").exists()
    assert counter(project) == 0


def test_lockfile_without_dependency_log_blocks(project: Project) -> None:
    commit_all(project)
    project.write("api/pyproject.toml", "[project]\ndependencies = ['httpx']\n")
    project.write("api/uv.lock", "version = 1\n")
    text = reason(run(project))
    assert (
        "Dependencies added (api/uv.lock) without an entry in "
        "docs/alpha/dependencies.md." in text
    )
    project.write("docs/alpha/dependencies.md", "- httpx\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""
    assert counter(project) == 0


def test_R6_the_dependency_log_path_comes_from_the_principles(
    project: Project,
) -> None:
    data = project.principles()
    data["dependency_log"] = "docs/deps.md"
    project.write_principles(data)
    commit_all(project)
    project.write("api/uv.lock", "version = 1\n")
    assert "without an entry in docs/deps.md." in reason(run(project))
    project.write("docs/alpha/dependencies.md", "- httpx\n")
    assert "without an entry in docs/deps.md." in reason(run(project))
    project.write("docs/deps.md", "- httpx\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""


UV_LOCK = """version = 1

[[package]]
name = "api"
version = "{own}"
source = {{ editable = "." }}
dependencies = [{deps}]

[package.dev-dependencies]
dev = [{dev}]

[[package]]
name = "httpx"
version = "{httpx}"
source = {{ registry = "https://pypi.org/simple" }}
{extra}"""

IDNA = """
[[package]]
name = "idna"
version = "3.10"
source = { registry = "https://pypi.org/simple" }
"""


def uv_lock(
    own: str = "0.1.0",
    httpx: str = "0.27.0",
    deps: str = "",
    dev: str = "",
    extra: str = "",
) -> str:
    return UV_LOCK.format(own=own, httpx=httpx, deps=deps, dev=dev, extra=extra)


def test_own_version_bump_in_a_lockfile_needs_no_dependency_entry(
    project: Project,
) -> None:
    project.write("api/uv.lock", uv_lock())
    commit_all(project)
    project.write("api/uv.lock", uv_lock(own="0.2.0"))
    assert "without an entry in" not in run(project).stdout


@pytest.mark.parametrize(
    "changed",
    [
        {"deps": '{ name = "httpx" }'},  # a direct dependency, already pinned
        {"dev": '{ name = "httpx" }'},  # a dev dependency
    ],
)
def test_a_new_direct_dependency_needs_an_entry(
    project: Project, changed: dict[str, str]
) -> None:
    project.write("api/uv.lock", uv_lock())
    commit_all(project)
    project.write("api/uv.lock", uv_lock(own="0.2.0", **changed))
    assert "Dependencies added (api/uv.lock)" in reason(run(project))


def test_a_dependency_the_session_committed_needs_an_entry(project: Project) -> None:
    project.write("api/uv.lock", uv_lock())
    commit_all(project)
    base = project.git("rev-parse", "HEAD").stdout.strip()
    project.write("api/uv.lock", uv_lock(deps='{ name = "httpx" }'))
    commit_all(project)
    project.write(".claude/alpha/state/session-base", base)
    assert "Dependencies added (api/uv.lock)" in reason(run(project))


@pytest.mark.parametrize(
    "changed",
    [
        {"httpx": "0.28.0"},  # a pin moves, as a Dependabot update does
        {"extra": IDNA},  # an upgrade pulls in a transitive package
    ],
)
def test_upgrades_need_no_dependency_entry(
    project: Project, changed: dict[str, str]
) -> None:
    project.write("api/uv.lock", uv_lock(deps='{ name = "httpx" }'))
    commit_all(project)
    project.write("api/uv.lock", uv_lock(deps='{ name = "httpx" }', **changed))
    assert "without an entry in" not in run(project).stdout


def test_a_removed_dependency_needs_no_entry(project: Project) -> None:
    project.write("api/uv.lock", uv_lock(deps='{ name = "httpx" }'))
    commit_all(project)
    project.write("api/uv.lock", uv_lock())
    assert "without an entry in" not in run(project).stdout


def test_a_dependency_logged_before_the_last_clean_stop_is_not_asked_for_again(
    project: Project,
) -> None:
    project.write("api/uv.lock", uv_lock())
    commit_all(project)
    start = project.git("rev-parse", "HEAD").stdout.strip()
    project.write(".claude/alpha/state/session-start", start + "\n")
    with_httpx = '{ name = "httpx" }'
    project.write("api/uv.lock", uv_lock(deps=with_httpx))
    project.write("docs/alpha/dependencies.md", "- httpx\n")
    commit_all(project)
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""
    project.write("api/uv.lock", uv_lock(own="0.2.0", deps=with_httpx))
    assert "without an entry in" not in run(project).stdout
    with_idna = uv_lock(deps=with_httpx, dev='{ name = "idna" }', extra=IDNA)
    project.write("api/uv.lock", with_idna)
    assert "Dependencies added (api/uv.lock)" in reason(run(project))


def test_own_version_bump_in_cargo_lock_needs_no_dependency_entry(
    project: Project,
) -> None:
    lock = 'version = 4\n\n[[package]]\nname = "api"\nversion = "{}"\n'
    project.write("api/Cargo.lock", lock.format("0.1.0"))
    data = project.principles()
    next(c for c in data["components"] if c["name"] == "api")["lockfiles"] = [
        "api/Cargo.lock"
    ]
    project.write_principles(data)
    commit_all(project)
    project.write("api/Cargo.lock", lock.format("0.2.0"))
    assert "without an entry in" not in run(project).stdout


CARGO_LOCK = """version = 4

[[package]]
name = "api"
version = "0.1.0"
dependencies = [{deps}]

[[package]]
name = "serde"
version = "{serde}"
source = "registry+https://github.com/rust-lang/crates.io-index"
"""


def test_cargo_lock_needs_an_entry_only_for_a_new_direct_dependency(
    project: Project,
) -> None:
    data = project.principles()
    next(c for c in data["components"] if c["name"] == "api")["lockfiles"] = [
        "api/Cargo.lock"
    ]
    project.write_principles(data)
    project.write("api/Cargo.lock", CARGO_LOCK.format(deps="", serde="1.0.0"))
    commit_all(project)
    project.write("api/Cargo.lock", CARGO_LOCK.format(deps="", serde="1.0.1"))
    assert "without an entry in" not in run(project).stdout
    project.write("api/Cargo.lock", CARGO_LOCK.format(deps='"serde"', serde="1.0.1"))
    assert "Dependencies added (api/Cargo.lock)" in reason(run(project))


def test_manifest_config_change_needs_no_dependency_entry(project: Project) -> None:
    commit_all(project)
    project.write(
        "api/pyproject.toml", "[tool.pytest.ini_options]\npythonpath = ['.']\n"
    )
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout


def guide_mapped(project: Project) -> None:
    data = project.principles()
    data["docs_map"] = {"api/src/**/*.py": ["docs/guide/**"]}
    project.write_principles(data)
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")


def test_docs_drift_satisfied_by_any_file_under_a_doc_glob(project: Project) -> None:
    guide_mapped(project)
    project.write("docs/guide/api/upload.md", "doc\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""


def test_docs_drift_glob_still_flags_unrelated_doc_changes(project: Project) -> None:
    guide_mapped(project)
    project.write("docs/other.md", "doc\n")
    assert "api/src/a.py changed but docs/guide/** did not." in reason(run(project))


def map_docs(project: Project, docs_map: dict[str, list[str]]) -> None:
    data = project.principles()
    data["docs_map"] = docs_map
    project.write_principles(data)
    commit_all(project)


def test_test_only_change_under_a_mapped_path_needs_no_docs(project: Project) -> None:
    map_docs(project, {"api/**/routes/**": ["docs/guide/**"]})
    project.write("api/tests/routes/test_users.py", "x = 1\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout


def test_a_doc_under_a_mapped_path_is_not_code(project: Project) -> None:
    map_docs(
        project,
        {"**/api/**": ["docs/architecture.md"], "web/**": ["docs/guide/**"]},
    )
    project.write("docs/guide/api/upload.md", "doc\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout


def test_a_doc_waiver_holds_until_the_file_changes(project: Project) -> None:
    """A mapped change that alters no documented behavior (an internal
    refactor) needs no doc change: Claude says why once, instead of being
    blocked at every Stop."""
    guide_mapped(project)
    text = reason(run(project))
    assert "api/src/a.py changed but docs/guide/** did not." in text
    assert (
        "say why in a doc waiver: python3 .claude/alpha/hooks/waiver.py --docs" in text
    )
    done = run_waiver(project, "--docs", "moves dispatch only", "api/src/a.py")
    assert done.returncode == 0, done.stderr
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout
    on_a_branch(project, "api/src/a.py")
    assert (
        "## Changes Claude says need no doc update (check each reason)\n\n"
        "- api/src/a.py: moves dispatch only" in review.brief(project.root)
    )
    project.write("api/src/a.py", "y\n")
    assert "api/src/a.py changed but docs/guide/** did not." in reason(run(project))


def test_a_test_waiver_is_not_a_doc_waiver(project: Project) -> None:
    guide_mapped(project)
    run_waiver(project, "renames a constant only", "api/src/a.py")
    assert "api/src/a.py changed but docs/guide/** did not." in reason(run(project))
    assert waiver.waivers(project.root, "docs") == {}


def test_docs_drift_with_hand_set_docs_map(project: Project) -> None:
    data = project.principles()
    data["docs_map"] = {"api/src/**/*.py": ["docs/api.md"]}
    project.write_principles(data)
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    text = reason(run(project))
    assert "api/src/a.py changed but docs/api.md did not." in text
    assert "Principle docs-with-code" in text
    project.write("docs/api.md", "doc\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""
    assert counter(project) == 0


def test_failing_check_blocks_with_tail(project: Project) -> None:
    project.set_commands(
        "api",
        typecheck="python3 -c \"print('\\n'.join(f'L{i}' for i in range(100))); "
        'raise SystemExit(1)"',
    )
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    text = reason(run(project))
    assert "api: typecheck failed (python3 -c" in text
    assert "L99" in text and "L40" in text and "L39\n" not in text


def test_R20_stop_runs_types_structure_and_fast_checks(project: Project) -> None:
    enable_repo_checks(project, "typos")
    project.set_commands(
        "api", typecheck=FAIL, structure=FAIL, test=marker_cmd("t.marker")
    )
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    text = reason(run_with(project, fake_mise(project)))
    assert "api: typecheck failed" in text and "api: structure failed" in text
    assert calls(project) == ["run check:typos"]
    assert not (project.root / "api" / "t.marker").exists()  # no test suite


def test_missing_tool_gives_setup_hint(project: Project) -> None:
    project.set_commands(
        "api", typecheck="definitely-not-a-tool-xyz", setup="make setup"
    )
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    text = reason(run(project))
    assert "definitely-not-a-tool-xyz is not installed for component api" in text
    assert "make setup" in text


def test_only_affected_components_run(project: Project) -> None:
    project.set_commands("web", typecheck=marker_cmd("w.marker"))
    project.set_commands("api", typecheck=marker_cmd("a.marker"))
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""
    assert (project.root / "api" / "a.marker").exists()
    assert not (project.root / "web" / "w.marker").exists()


def test_three_blocks_then_gives_up(project: Project) -> None:
    commit_all(project)
    project.write("api/src/app.py", "x = 1\n")
    for n in (1, 2, 3):
        reason(run(project))
        assert counter(project) == n
    proc = run(project)
    assert proc.returncode == 0
    assert json.loads(proc.stdout)["systemMessage"] == proc.stderr.rstrip("\n")
    assert proc.stderr.startswith(
        "alpha: checks still failing after 3 attempts; stopping so the user can decide:"
    )
    assert "tests-first-class" in proc.stderr
    assert counter(project) == 0


def test_clean_tree_runs_nothing_and_resets(project: Project) -> None:
    project.set_commands("api", typecheck=marker_cmd("t.marker"))
    commit_all(project)
    project.write(".claude/alpha/state/stop-blocks", '{"count": 2}')
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "" and proc.stderr == ""
    assert not (project.root / "api" / "t.marker").exists()
    assert counter(project) == 0


def test_timeout_raises_timed_out(project: Project, monkeypatch: Any) -> None:
    monkeypatch.setattr(stop_checks, "TIMEOUT", 1)
    out = stop_checks.run_step("sleep 5", project.root)
    assert out[0] == "timeout"


def test_added_content_cannot_spoof_diff_headers(project: Project) -> None:
    project.write("a.txt", "x\n")
    commit_all(project)
    project.write("a.txt", f"x\n++ b/zzz\n++ foo\nkey = {AWS_KEY}\n")
    text = reason(run(project))
    assert "a.txt:4" in text and "zzz" not in text


def test_sk_pattern_ignores_kebab_words(project: Project) -> None:
    commit_all(project)
    project.write("a.md", "risk-based-authentication-flow and task-12-brief-name-x\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""
    project.write("b.txt", "k = sk-proj-" + "a" * 24 + "\n")
    assert "b.txt:1" in reason(run(project))


def test_commit_after_baseline_still_checked(project: Project) -> None:
    project.write("README.md", "hi\n")
    commit_all(project)
    base = project.git("rev-parse", "HEAD").stdout.strip()
    project.write("api/src/app.py", "x = 1\n")
    commit_all(project)
    project.write(".claude/alpha/state/session-base", base)
    text = reason(run(project))
    assert "api: source changed (api/src/app.py)" in text


def test_clean_run_updates_baseline(project: Project) -> None:
    commit_all(project)
    head = project.git("rev-parse", "HEAD").stdout.strip()
    proc = run(project)
    assert proc.returncode == 0
    path = project.root / ".claude" / "alpha" / "state" / "session-base"
    assert path.read_text().strip() == head


def test_non_ancestor_baseline_falls_back_to_head(project: Project) -> None:
    commit_all(project)
    project.write(".claude/alpha/state/session-base", "0" * 40)
    project.write("api/src/app.py", "x = 1\n")
    assert "tests-first-class" in reason(run(project))


def test_readme_only_change_runs_nothing(project: Project) -> None:
    project.set_commands("api", typecheck=marker_cmd("t.marker"))
    project.write("api/README.md", "a\n")
    commit_all(project)
    project.write("api/README.md", "b\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""
    assert not (project.root / "api" / "t.marker").exists()


def test_budget_exhausted_skips_steps(project: Project, monkeypatch: Any) -> None:
    project.set_commands("api", typecheck=STUB, structure="", test=STUB)
    data = project.principles()
    monkeypatch.setattr(stop_checks, "BUDGET", 0)
    problems = stop_checks.command_problems(
        data["components"][0], data, project.root, 0.0, EVERY_STEP
    )
    assert len(problems) == 2
    assert (
        "api: typecheck skipped \u2014 alpha's 0s check budget ran out."
        in (problems[0])
    )
    assert "Run it by hand: " + STUB in problems[0]


def test_dropped_tests_first_class_does_not_block(project: Project) -> None:
    project.drop_principle("tests-first-class")
    commit_all(project)
    project.write("api/src/app.py", "x = 1\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""


def test_tests_first_class_dropped_for_one_component(project: Project) -> None:
    project.drop_principle("tests-first-class", component="api")
    commit_all(project)
    project.write("api/src/app.py", "x = 1\n")
    project.write("web/src/app.ts", "x\n")
    text = reason(run(project))
    assert "web: source changed" in text
    assert "api: source changed" not in text


def test_dropped_dependency_reasons_does_not_block(project: Project) -> None:
    project.drop_principle("dependency-reasons", component="api")
    commit_all(project)
    project.write("api/uv.lock", "version = 1\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""


def test_dropped_no_secrets_does_not_block(project: Project) -> None:
    project.drop_principle("no-secrets")
    commit_all(project)
    project.write("notes.txt", f"key = {AWS_KEY}\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""


def test_dropped_docs_with_code_does_not_block(project: Project) -> None:
    data = project.principles()
    data["docs_map"] = {"api/src/**/*.py": ["docs/api.md"]}
    project.write_principles(data)
    project.drop_principle("docs-with-code")
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""


def test_dropped_strict_types_and_dead_code_skip_commands(project: Project) -> None:
    project.set_commands("api", typecheck=FAIL, structure=FAIL)
    project.drop_principle("strict-types", component="api")
    project.drop_principle("no-dead-code", component="api")
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""


def test_flat_layout_source_is_checked(project: Project) -> None:
    project.set_commands("api", typecheck=FAIL)
    commit_all(project)
    project.write("api/main.py", "x: int = 'no'\n")
    text = reason(run(project))
    assert "api: source changed (api/main.py) but no tests changed." in text
    assert "api: typecheck failed" in text


def test_vendored_files_are_not_source(project: Project) -> None:
    project.set_commands("api", typecheck=FAIL)
    commit_all(project)
    project.write("api/.venv/lib/site.py", "x = 1\n")
    project.write("api/build/lib/main.py", "x = 1\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""


def give_up(project: Project) -> None:
    for _ in range(3):
        reason(run(project))
    proc = run(project)
    assert (
        "checks still failing after 3 attempts"
        in json.loads(proc.stdout)["systemMessage"]
    )


def test_same_findings_after_give_up_only_flag(project: Project) -> None:
    commit_all(project)
    project.write("api/src/app.py", "x = 1\n")
    give_up(project)
    for _ in range(2):
        proc = run(project)
        assert proc.returncode == 0
        out = json.loads(proc.stdout)
        assert "decision" not in out
        assert out["systemMessage"].startswith("alpha: still open")
        assert "tests-first-class" in out["systemMessage"]
        assert counter(project) == 0


def test_changed_findings_after_give_up_block_again(project: Project) -> None:
    commit_all(project)
    project.write("api/src/app.py", "x = 1\n")
    give_up(project)
    project.write("api/src/other.py", "y = 2\n")
    text = reason(run(project))
    assert "other.py" in text
    assert counter(project) == 1


def test_secrets_never_give_up(project: Project) -> None:
    commit_all(project)
    project.write("api/src/app.py", "x = 1\n")
    project.write("notes.txt", f"key = {AWS_KEY}\n")
    for _ in range(6):
        text = reason(run(project))
        assert "notes.txt:1" in text
        assert "tests-first-class" in text
    assert not (project.root / ".claude/alpha/state/stop-accepted").exists()


def test_given_up_findings_block_again_with_a_secret(project: Project) -> None:
    commit_all(project)
    project.write("api/src/app.py", "x = 1\n")
    give_up(project)
    project.write("notes.txt", f"key = {AWS_KEY}\n")
    for _ in range(4):
        assert "notes.txt:1" in reason(run(project))
    (project.root / "notes.txt").unlink()
    out = json.loads(run(project).stdout)
    assert out["systemMessage"].startswith("alpha: still open")


def test_fixed_findings_clear_the_accepted_set(project: Project) -> None:
    commit_all(project)
    project.write("api/src/app.py", "x = 1\n")
    give_up(project)
    project.write("api/tests/test_app.py", "x = 1\n")
    assert run(project).stdout == ""
    (project.root / "api/tests/test_app.py").unlink()
    reason(run(project))


def test_unchanged_tree_reuses_command_results(project: Project) -> None:
    project.set_commands("api", typecheck=marker_cmd("../t.marker"))
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    assert run(project).stdout == ""
    assert run(project).stdout == ""
    marker = project.root / "t.marker"
    assert marker.read_text() == "x"
    project.write("api/src/a.py", "y\n")
    assert run(project).stdout == ""
    assert marker.read_text() == "xx"


def test_changed_command_is_rerun(project: Project) -> None:
    project.set_commands("api", typecheck=marker_cmd("../t.marker"))
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    assert run(project).stdout == ""
    assert run(project).stdout == ""
    marker = project.root / "t.marker"
    assert marker.read_text() == "x"
    project.set_commands("api", typecheck=FAIL)
    assert "api: typecheck failed" in reason(run(project))


def test_missing_tool_is_not_cached(project: Project) -> None:
    project.set_commands("api", typecheck="definitely-not-a-tool-xyz")
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    assert "is not installed" in reason(run(project))
    bin_dir = project.root / "bin"
    tool = project.write("bin/definitely-not-a-tool-xyz", "#!/bin/sh\nexit 0\n")
    tool.chmod(0o755)
    proc = project.run_hook(
        "stop_checks.py", PAYLOAD, env={"PATH": f"{bin_dir}:{os.environ['PATH']}"}
    )
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout


def subagent_stop(project: Project, agent: str) -> subprocess.CompletedProcess[str]:
    return project.run_hook(
        "stop_checks.py",
        {
            "hook_event_name": "SubagentStop",
            "stop_hook_active": False,
            "agent_id": agent,
            "agent_type": "general-purpose",
        },
    )


def edited_by(project: Project, agent: str, *rels: str) -> None:
    project.write(
        f".claude/alpha/state/agent-{agent}.json", json.dumps({"files": list(rels)})
    )


def test_subagent_without_edits_stops_freely(project: Project) -> None:
    commit_all(project)
    project.write("api/src/app.py", "x = 1\n")
    proc = subagent_stop(project, "r1")
    assert proc.returncode == 0 and proc.stdout == ""


def test_subagent_is_blocked_on_its_own_untested_source(project: Project) -> None:
    commit_all(project)
    project.write("api/src/app.py", "x = 1\n")
    project.write("api/src/x.py", "y = 2\n")
    edited_by(project, "a1", "api/src/x.py")
    text = reason(subagent_stop(project, "a1"))
    assert "api/src/x.py" in text
    assert text.endswith(
        "You edited api/src/x.py. Fix the problems in those files only; report "
        "the rest to the main session."
    )


def test_subagent_secret_blocks_every_time(project: Project) -> None:
    commit_all(project)
    project.write("notes.txt", f"key = {AWS_KEY}\n")
    edited_by(project, "a1", "notes.txt")
    for _ in range(5):
        assert "notes.txt:1" in reason(subagent_stop(project, "a1"))


def test_clean_subagent_stop_clears_its_state(project: Project) -> None:
    commit_all(project)
    project.write("api/src/x.py", "y = 2\n")
    project.write("api/tests/test_x.py", "y = 2\n")
    edited_by(project, "a1", "api/src/x.py", "api/tests/test_x.py")
    proc = subagent_stop(project, "a1")
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout
    assert not (project.root / ".claude/alpha/state/agent-a1.json").exists()


def test_subagent_blocks_count_separately_from_the_main_session(
    project: Project,
) -> None:
    commit_all(project)
    project.write("api/src/x.py", "y = 2\n")
    edited_by(project, "a1", "api/src/x.py")
    for _ in range(3):
        reason(subagent_stop(project, "a1"))
    assert counter(project) == 0
    proc = subagent_stop(project, "a1")
    out = json.loads(proc.stdout)
    assert "decision" not in out
    assert "main session can decide" not in out["systemMessage"]
    assert "the main session's Stop still checks them" in out["systemMessage"]


def test_subagent_implementing_tests_the_session_wrote_is_not_blocked(
    project: Project,
) -> None:
    commit_all(project)
    project.write("api/tests/test_x.py", "def test_x() -> None: ...\n")
    project.write("api/src/x.py", "y = 2\n")
    edited_by(project, "a1", "api/src/x.py")
    proc = subagent_stop(project, "a1")
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout


def test_R20_a_failing_check_blocks_whatever_bytes_it_prints(project: Project) -> None:
    project.set_commands("api", typecheck="printf 'caf\\351\\n'; exit 1")
    commit_all(project)
    project.write("api/src/x.py", "y = 2\n")
    project.write("api/tests/test_x.py", "y = 2\n")
    assert "caf\ufffd" in reason(run(project))


def test_subagent_stop_leaves_component_commands_to_the_main_stop(
    project: Project,
) -> None:
    project.set_commands("api", typecheck=FAIL, structure=FAIL)
    commit_all(project)
    project.write("api/src/x.py", "y = 2\n")
    project.write("api/tests/test_x.py", "y = 2\n")
    edited_by(project, "a1", "api/src/x.py", "api/tests/test_x.py")
    proc = subagent_stop(project, "a1")
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout


def session_stop(
    project: Project, session: str, env: dict[str, str | None] | None = None
) -> subprocess.CompletedProcess[str]:
    return project.run_hook(
        "stop_checks.py", {**PAYLOAD, "session_id": session}, env=env
    )


def shell(project: Project, session: str, tool_use: str, change: Any) -> None:
    """A session's shell command that runs `change`, between the hooks that
    record what it changed."""
    payload = {
        "tool_name": "Bash",
        "tool_input": {"command": "true"},
        "tool_use_id": tool_use,
        "session_id": session,
    }

    def hook(event: str) -> None:
        proc = project.run_hook("bash_files.py", {**payload, "hook_event_name": event})
        assert proc.returncode == 0 and proc.stdout == "", proc.stderr

    hook("PreToolUse")
    change()
    hook("PostToolUse")


def blocks_of(project: Project, session: str) -> int:
    path = project.root / ".claude" / "alpha" / "state" / f"stop-blocks-{session}"
    return json.loads(path.read_text())["count"] if path.exists() else 0


def test_R20_a_session_is_not_checked_on_another_session_s_changes(
    project: Project,
) -> None:
    """Two sessions in one checkout: each is held to its own changes only,
    the other's secret, untested source, migration and Markdown included."""
    enable_repo_checks(project, "markdown")
    project.write(MIGRATION, "create table t (id int);\n")
    commit_all(project)
    env = fake_mise(project, code=2)

    def other_work() -> None:
        project.write(MIGRATION, "create table t (id bigint);\n")
        project.write("api/src/app.py", "x = 1\n")
        project.write("README.md", "hello\n")
        project.write("notes.txt", f"key = {AWS_KEY}\n")

    shell(project, "other", "toolu_1", other_work)
    mine = "api/tests/test_mine.py"
    shell(project, "mine", "toolu_2", lambda: project.write(mine, "x = 1\n"))
    proc = session_stop(project, "mine", env)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout
    assert calls(project) == []
    text = reason(session_stop(project, "other", env))
    assert "notes.txt:1: looks like a secret" in text
    assert "api: source changed (api/src/app.py)" in text
    assert f"{MIGRATION} existed before this session" in text
    assert "repo check markdown failed" in text
    project.write("notes.txt", "key = from the environment\n")
    reason(session_stop(project, "other", env))
    assert blocks_of(project, "other") == 1
    assert blocks_of(project, "mine") == 0


def test_a_session_s_commit_is_still_checked_as_its_own(project: Project) -> None:
    commit_all(project)
    for session in ("mine", "other"):
        project.run_hook(
            "session_start.py",
            {
                "hook_event_name": "SessionStart",
                "source": "startup",
                "session_id": session,
            },
        )
    edit = project.write("api/src/app.py", "x = 1\n")
    project.run_hook(
        "post_edit.py",
        {
            "tool_name": "Write",
            "tool_input": {"file_path": str(edit)},
            "session_id": "mine",
        },
    )
    shell(project, "mine", "toolu_1", lambda: commit_all(project))
    assert "api: source changed (api/src/app.py)" in reason(
        session_stop(project, "mine")
    )
    proc = session_stop(project, "other")
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout


def test_a_notebook_edit_is_checked_at_its_session_s_stop(project: Project) -> None:
    commit_all(project)
    notebook = project.write("analysis.ipynb", f'{{"cells": ["k = {AWS_KEY}"]}}\n')
    project.run_hook(
        "post_edit.py",
        {
            "tool_name": "NotebookEdit",
            "tool_input": {"notebook_path": str(notebook), "new_source": "k"},
            "session_id": "mine",
        },
    )
    text = reason(session_stop(project, "mine"))
    assert "analysis.ipynb:1: looks like a secret" in text


def run_worktree(project: Project) -> Path:
    """An autopilot run's worktree whose orchestrator is `abc`: a failing
    typecheck, a changed source file and test. Returns the heartbeat."""
    project.set_commands("api", typecheck=FAIL)
    project.write(".gitignore", ".claude/alpha/notes/\n")
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    return project.write(".claude/alpha/notes/heartbeat", "orchestrator: abc\n")


def test_R20_stop_skips_a_run_worktree(project: Project) -> None:
    heartbeat = run_worktree(project)
    ledger = project.write(".claude/alpha/notes/2026-12-11-demo/progress.md", "")

    def skip_line(slug: str) -> str:
        return (
            f"alpha: {project.root.resolve()} is the worktree of autopilot run "
            f"{slug}; the run's agents check their own work there. Read it with "
            "alpha status --build or git -C, not cd."
        )

    def skipped(proc: subprocess.CompletedProcess[str], slug: str) -> bool:
        out = json.loads(proc.stdout)
        return (
            proc.returncode == 0
            and "decision" not in out
            and out["systemMessage"] == skip_line(slug)
        )

    assert skipped(run(project), "2026-12-11-demo")

    text = reason(subagent_stop(project, "abc"))  # the orchestrator edited nothing
    assert "api: typecheck failed" in text
    assert text.endswith(
        "The run's worktree changed api/src/a.py, api/tests/test_a.py. Fix them; "
        "you are this run's main session."
    )
    proc = subagent_stop(project, "other")
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout
    project.write("api/.venv/pyvenv.cfg", "home = /usr\n")
    text = reason(subagent_stop(project, "abc"))
    assert "untracked dependency folder api/.venv: delete it or ignore it" in text
    shutil.rmtree(project.root / "api" / ".venv")

    heartbeat.write_text("")  # written before the agent ID came back
    assert skipped(run(project), "2026-12-11-demo")
    ledger.unlink()
    assert skipped(run(project), "unknown")

    heartbeat.unlink()
    assert "api: typecheck failed" in reason(run(project))


def test_R20_the_orchestrator_gives_up_without_a_later_check(
    project: Project,
) -> None:
    run_worktree(project)
    for _ in range(3):
        reason(subagent_stop(project, "abc"))
    proc = subagent_stop(project, "abc")
    out = json.loads(proc.stdout)
    assert "decision" not in out
    message = out["systemMessage"]
    assert message.startswith(
        "alpha: the run's orchestrator still fails its checks after 3 attempts, "
        "so it stopped. Nothing checks this worktree at Stop while the run's "
        "heartbeat is there, and before main the merge gate asks only for a "
        "review and a test pass, so fix them in this worktree before the run "
        "ends:\n1. api: typecheck failed"
    )
    assert "the main session's Stop still checks them" not in message


def committed_migration(project: Project) -> str:
    project.write(MIGRATION, "create table t (id int);\n")
    commit_all(project)
    base = project.git("rev-parse", "HEAD").stdout.strip()
    project.write(".claude/alpha/state/session-base", base)
    return base


def test_editing_a_committed_migration_blocks(project: Project) -> None:
    base = committed_migration(project)
    project.write(MIGRATION, "create table t (id bigint);\n")
    text = reason(run(project))
    assert (
        f"{MIGRATION} existed before this session and was changed. Migrations are "
        f"append-only: put it back (git checkout {base} -- {MIGRATION}) and add a "
        "new migration instead. Principle safe-migrations."
    ) in text


def test_checkout_advice_quotes_a_path_with_spaces(project: Project) -> None:
    spaced = "api/migrations/versions/0002 add index.sql"
    project.write(spaced, "create index i on t (id);\n")
    base = committed_migration(project)
    project.write(spaced, "drop index i;\n")
    assert f"git checkout {base} -- '{spaced}'" in reason(run(project))


def test_deleting_a_committed_migration_blocks(project: Project) -> None:
    committed_migration(project)
    (project.root / MIGRATION).unlink()
    assert f"{MIGRATION} existed before this session" in reason(run(project))


def test_editing_a_committed_migration_blocks_without_a_recorded_base(
    project: Project,
) -> None:
    committed_migration(project)
    (project.root / ".claude/alpha/state/session-base").unlink()
    project.write(MIGRATION, "drop table t;\n")
    assert f"{MIGRATION} existed before this session" in reason(run(project))


def test_a_new_migration_passes(project: Project) -> None:
    committed_migration(project)
    project.write("api/migrations/versions/0002_more.sql", "alter table t add c int;\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout


def test_a_migration_created_and_edited_this_session_passes(project: Project) -> None:
    committed_migration(project)
    project.write("api/migrations/versions/0002_more.sql", "alter table t add c int;\n")
    commit_all(project)
    project.write("api/migrations/versions/0002_more.sql", "alter table t add d int;\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout


def test_dropped_safe_migrations_does_not_block(project: Project) -> None:
    project.drop_principle("safe-migrations")
    committed_migration(project)
    project.write(MIGRATION, "create table t (id bigint);\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout


def test_files_outside_the_migration_paths_are_not_migrations(
    project: Project,
) -> None:
    project.write("api/migrations/env.py", "target_metadata = None\n")
    committed_migration(project)
    project.write("api/migrations/env.py", "target_metadata = Base.metadata\n")
    project.write("api/tests/test_env.py", "def test_env() -> None: ...\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout


def test_without_commits_migrations_are_not_checked(project: Project) -> None:
    project.write(MIGRATION, "create table t (id int);\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout


def test_a_subagent_editing_a_committed_migration_is_blocked(project: Project) -> None:
    committed_migration(project)
    project.write(MIGRATION, "create table t (id bigint);\n")
    edited_by(project, "a1", MIGRATION)
    assert f"{MIGRATION} existed before this session" in reason(
        subagent_stop(project, "a1")
    )


def test_renaming_a_committed_migration_blocks(project: Project) -> None:
    committed_migration(project)
    project.git("mv", MIGRATION, "api/migrations/versions/0001_init_v2.sql")
    assert f"{MIGRATION} existed before this session" in reason(run(project))


def test_renaming_and_editing_a_committed_migration_blocks(project: Project) -> None:
    lines = "".join(f"create table t{i} (id int);\n" for i in range(30))
    project.write(MIGRATION, lines)
    commit_all(project)
    base = project.git("rev-parse", "HEAD").stdout.strip()
    project.write(".claude/alpha/state/session-base", base)
    renamed = "api/migrations/versions/0001_init_v2.sql"
    project.git("mv", MIGRATION, renamed)
    project.write(renamed, lines.replace("t0 (id int)", "t0 (id bigint)"))
    commit_all(project)
    assert f"{MIGRATION} existed before this session" in reason(run(project))


def test_a_migration_committed_in_an_earlier_turn_can_still_be_edited(
    project: Project,
) -> None:
    start = committed_migration(project)
    project.write(".claude/alpha/state/session-start", start)
    project.write("api/migrations/versions/0002_more.sql", "alter table t add c int;\n")
    commit_all(project)
    head = project.git("rev-parse", "HEAD").stdout.strip()
    project.write(".claude/alpha/state/session-base", head)
    project.write("api/migrations/versions/0002_more.sql", "alter table t add d int;\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout
    project.write(MIGRATION, "drop table t;\n")
    assert f"git checkout {start} -- {MIGRATION}" in reason(run(project))


def test_a_new_session_records_where_it_started(project: Project) -> None:
    commit_all(project)
    head = project.git("rev-parse", "HEAD").stdout.strip()
    project.run_hook(
        "session_start.py", {"hook_event_name": "SessionStart", "source": "startup"}
    )
    start = project.root / ".claude/alpha/state/session-start"
    assert start.read_text().strip() == head
    project.write("x.txt", "x\n")
    commit_all(project)
    project.run_hook(
        "session_start.py", {"hook_event_name": "SessionStart", "source": "resume"}
    )
    assert start.read_text().strip() == head


def enable_repo_checks(project: Project, *ids: str) -> None:
    data = project.principles()
    for check in data["repo_checks"]:
        check["stop"] = check["id"] in ids
    project.write_principles(data)


def fake_mise(project: Project, code: int = 0) -> dict[str, str | None]:
    """A `mise` on PATH that logs each task it is asked to run to calls.log."""
    log = project.root.parent / f"{project.root.name}-calls.log"
    script = project.write(
        "fake-bin/mise", f'#!/bin/sh\necho "$@" >> "{log}"\nexit {code}\n'
    )
    script.chmod(0o755)
    return {"PATH": f"{script.parent}:{os.environ['PATH']}"}


def calls(project: Project) -> list[str]:
    log = project.root.parent / f"{project.root.name}-calls.log"
    return log.read_text().splitlines() if log.exists() else []


def run_with(project: Project, env: dict[str, str | None]) -> Any:
    return project.run_hook("stop_checks.py", PAYLOAD, env=env)


def test_stop_runs_matching_repo_check(project: Project) -> None:
    enable_repo_checks(project, "typos", "actions")
    commit_all(project)
    project.write("README.md", "hello\n")
    proc = run_with(project, fake_mise(project))
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout
    assert calls(project) == ["run check:typos"]


def test_stop_repo_check_failure_blocks(project: Project) -> None:
    enable_repo_checks(project, "typos")
    commit_all(project)
    project.write("README.md", "hello\n")
    proc = run_with(project, fake_mise(project, code=2))
    assert "repo check typos failed (mise run check:typos)" in reason(proc)


def test_stop_repo_check_missing_mise(project: Project) -> None:
    enable_repo_checks(project, "typos", "markdown")
    commit_all(project)
    project.write("README.md", "hello\n")
    empty = project.root.parent / "empty-bin"
    empty.mkdir()
    git = shutil.which("git")
    assert git is not None
    (empty / "git").symlink_to(git)  # git stays; mise doesn't
    env: dict[str, str | None] = {"PATH": str(empty)}
    for _ in range(3):
        proc = project.run_hook("stop_checks.py", PAYLOAD, env=env)
        text = reason(proc)
        assert text.count("mise install") == 1
        assert text.count("\n") == 1  # header plus exactly one problem
    final = project.run_hook("stop_checks.py", PAYLOAD, env=env)
    assert final.returncode == 0
    assert final.stderr.startswith("alpha: checks still failing after 3 attempts")


def test_stop_repo_check_cached(project: Project) -> None:
    enable_repo_checks(project, "typos")
    commit_all(project)
    project.write("README.md", "hello\n")
    env = fake_mise(project)
    assert run_with(project, env).stdout == ""
    assert run_with(project, env).stdout == ""
    assert calls(project) == ["run check:typos"]
    project.write("README.md", "changed\n")
    assert run_with(project, env).stdout == ""
    assert len(calls(project)) == 2


def test_subagent_stop_runs_repo_check_on_its_files(project: Project) -> None:
    enable_repo_checks(project, "typos")
    commit_all(project)
    project.write("README.md", "hello\n")
    edited_by(project, "ag1", "README.md")
    env = fake_mise(project, code=2)
    proc = project.run_hook(
        "stop_checks.py",
        {
            "hook_event_name": "SubagentStop",
            "stop_hook_active": False,
            "agent_id": "ag1",
            "agent_type": "general-purpose",
        },
        env=env,
    )
    assert "repo check typos failed" in reason(proc)


def test_finished_checks_are_cached_when_a_later_one_is_missing(
    project: Project,
) -> None:
    enable_repo_checks(project, "typos", "markdown")
    commit_all(project)
    project.write("README.md", "hello\n")
    log = project.root.parent / f"{project.root.name}-calls.log"
    script = project.write(
        "fake-bin/mise",
        f'#!/bin/sh\necho "$@" >> "{log}"\n'
        '[ "$2" = check:markdown ] && exit 127\nexit 0\n',
    )
    script.chmod(0o755)
    env: dict[str, str | None] = {"PATH": f"{script.parent}:{os.environ['PATH']}"}
    assert "mise install" in reason(run_with(project, env))
    assert "mise install" in reason(run_with(project, env))
    assert calls(project) == [
        "run check:typos",
        "run check:markdown",
        "run check:markdown",
    ]


def test_cached_failed_repo_check_is_reported_without_rerunning(
    project: Project,
) -> None:
    enable_repo_checks(project, "typos")
    commit_all(project)
    project.write("README.md", "hello\n")
    env = fake_mise(project, code=2)
    first = reason(run_with(project, env))
    second = reason(run_with(project, env))
    assert "repo check typos failed" in first
    assert second.replace(f" {stop_checks.CACHED}", "").replace("2 of", "1 of") == first
    assert len(calls(project)) == 1


def test_component_and_repo_check_failures_both_block(project: Project) -> None:
    project.set_commands("api", typecheck=FAIL)
    enable_repo_checks(project, "typos")
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    text = reason(run_with(project, fake_mise(project, code=2)))
    assert "api: typecheck failed" in text
    assert "repo check typos failed" in text


def test_deleted_matched_file_does_not_crash(project: Project) -> None:
    enable_repo_checks(project, "typos", "markdown")
    project.write("README.md", "hello\n")
    commit_all(project)
    (project.root / "README.md").unlink()
    proc = run_with(project, fake_mise(project))
    assert proc.returncode == 0 and proc.stdout == "", proc.stderr


def test_slot_wait_past_deadline_is_a_problem_and_not_cached(
    project: Project, monkeypatch: Any, tmp_path: Any
) -> None:
    @contextlib.contextmanager
    def no_slot(deadline: float) -> Any:
        yield False

    monkeypatch.setattr(_common, "heavy_slot", no_slot)
    project.set_commands("api", typecheck=STUB, structure="", test="")
    data = project.principles()
    problems = stop_checks.command_problems(
        data["components"][0], data, project.root, time.monotonic() + 100, EVERY_STEP
    )
    assert len(problems) == 1
    assert (
        f"waited for other agents' checks until alpha's {stop_checks.BUDGET}s "
        f"budget ran out; run {STUB} by hand"
    ) in problems[0]
    assert not (project.root / "api" / "t.marker").exists()
    cache = project.root / ".claude" / "alpha" / "state" / "results.json"
    assert not cache.exists() or "typecheck" not in cache.read_text()


@pytest.mark.parametrize("why", ["slot", "timeout"])
def test_a_repo_check_that_didnt_finish_is_a_problem_and_not_remembered(
    project: Project, monkeypatch: pytest.MonkeyPatch, why: str
) -> None:
    @contextlib.contextmanager
    def no_slot(deadline: float) -> Any:
        yield False

    if why == "slot":
        monkeypatch.setattr(_common, "heavy_slot", no_slot)
    monkeypatch.setattr(stop_checks, "TIMEOUT", 1)
    data = project.principles()
    check = {"id": "slow", "command": "sleep 30", "globs": ["**"], "stop": True}
    data["repo_checks"] = [check]
    problems = stop_checks.repo_check_problems(
        project.root, data, ["README.md"], time.monotonic() + 100
    )
    said = {
        "slot": "repo check slow: waited for other agents' checks until alpha's "
        "1100s budget ran out; run sleep 30 by hand",
        "timeout": "repo check slow took longer than 1s (sleep 30). Run it by hand "
        "to see why, or tell the user.",
    }
    assert problems == [said[why]]
    assert not (project.root / ".claude/alpha/state/results.json").exists()


def test_heavy_step_uses_slots_under_the_test_home(
    project: Project, isolated_home: Any
) -> None:
    project.set_commands("api", typecheck=STUB, structure="", test="")
    (project.root / "api" / "app").mkdir(parents=True, exist_ok=True)
    (project.root / "api" / "app" / "x.py").write_text("x = 1\n")
    project.run_hook("stop_checks.py", {"cwd": str(project.root)})
    assert (isolated_home / ".cache" / "alpha" / "slots" / "0.lock").is_file()


def marks(project: Project, rel: str) -> int:
    path = project.root / rel
    return path.stat().st_size if path.exists() else 0


@pytest.mark.parametrize("agent", [None, "abc", "a1"])
def test_R20_the_check_budget_starts_with_the_hook(
    project: Project,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    agent: str | None,
) -> None:
    """git takes the whole budget before the first check: Claude Code would kill
    a hook that then started a budget of its own. `abc` is the orchestrator."""
    enable_repo_checks(project, "typos")
    heartbeat = run_worktree(project)
    if agent is None:
        heartbeat.unlink()
    edited_by(project, "a1", "api/src/a.py")
    put_first_on_path(monkeypatch, str(project.root / "fake-bin"))
    fake_mise(project)
    clock, late = time.monotonic, 0.0
    listing = stop_checks.changed_since

    def slow_listing(*args: Any) -> Any:
        nonlocal late
        late = stop_checks.BUDGET + 1
        return listing(*args)

    monkeypatch.setattr(time, "monotonic", lambda: clock() + late)
    monkeypatch.setattr(stop_checks, "changed_since", slow_listing)
    monkeypatch.setattr(_common, "git_ends", _common.git_ends)
    monkeypatch.setattr(_common, "git_budget", _common.git_budget)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project.root))
    event = PAYLOAD if agent is None else {"hook_event_name": "SubagentStop"}
    given = json.dumps({**event, "agent_id": agent, "cwd": str(project.root)})
    monkeypatch.setattr(sys, "stdin", io.StringIO(given))
    monkeypatch.setattr(sys, "argv", ["stop_checks.py"])
    with pytest.raises(SystemExit):
        stop_checks.main()
    text = json.loads(capsys.readouterr().out)["reason"]
    assert "repo check typos skipped \u2014 alpha's 1100s check budget" in text
    assert ("api: typecheck skipped" in text) == (agent != "a1")
    assert "failed" not in text and calls(project) == []


def test_tests_command_runs_the_changed_components_once_per_tree(
    project: Project,
) -> None:
    project.set_commands("api", test=marker_cmd("../t.marker"))
    project.set_commands("web", test=marker_cmd("../w.marker"))
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    proc = project.run_tests()
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "tests passed: api\n"
    assert marks(project, "t.marker") == 1
    assert marks(project, "w.marker") == 0
    assert project.run_tests().returncode == 0
    assert marks(project, "t.marker") == 1  # the same files: not run again
    project.write("api/src/a.py", "y\n")
    assert project.run_tests().returncode == 0
    assert marks(project, "t.marker") == 2


def test_tests_command_fails_with_the_suites_output(project: Project) -> None:
    project.set_commands("api", test=FAIL)
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    proc = project.run_tests()
    assert proc.returncode == 1
    assert "api: test failed (python3 -c" in proc.stderr
    assert "boom" in proc.stderr


def test_tests_command_with_nothing_changed_says_so(project: Project) -> None:
    commit_all(project)
    proc = project.run_tests()
    assert proc.returncode == 0
    assert proc.stdout == "tests passed: no component changed\n"


def test_a_failed_tests_run_is_tried_again_on_the_same_files(project: Project) -> None:
    flaky = (
        'python3 -c "import os, sys; '
        "sys.exit(0 if os.path.exists('../service-up') else 1)\""
    )
    project.set_commands("api", test=flaky)
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    assert project.run_tests().returncode == 1
    project.write("service-up")  # outside every component: the files are the same
    assert project.run_tests().returncode == 0


def test_tests_command_is_not_held_to_the_stop_limits(
    project: Project, monkeypatch: Any
) -> None:
    data = project.principles()
    limits: list[float] = []

    def record(command: str, cwd: Any, limit: float) -> tuple[int, str]:
        limits.append(limit)
        return 0, ""

    monkeypatch.setattr(_common, "run_command", record)
    deadline = time.monotonic() + stop_checks.TESTS_LIMIT
    comp = data["components"][0]
    assert (
        stop_checks.command_problems(
            comp, data, project.root, deadline, stop_checks.TESTS
        )
        == []
    )
    assert limits and limits[0] > stop_checks.TIMEOUT


def share_workspace(project: Project) -> None:
    """Both components as members of one workspace: its manifest and lockfile
    are at the root, in neither's folder."""
    data = project.principles()
    for comp in data["components"]:
        comp["manifests"].append("Workspace.toml")
        comp["lockfiles"] = ["shared.lock"]
    project.write_principles(data)


def test_workspace_manifest_change_runs_every_member_s_checks(project: Project) -> None:
    share_workspace(project)
    project.set_commands("api", typecheck=marker_cmd("t.marker"))
    project.set_commands("web", typecheck=marker_cmd("w.marker"))
    project.write("api/tests/test_x.py")
    project.write("web/tests/x.test.ts")
    commit_all(project)
    project.write("Workspace.toml", "[workspace]\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""
    assert (project.root / "api" / "t.marker").exists()
    assert (project.root / "web" / "w.marker").exists()


def test_workspace_lockfile_needs_one_dependency_entry(project: Project) -> None:
    share_workspace(project)
    commit_all(project)
    project.write("shared.lock", "version = 1\n")
    text = reason(run(project))
    problem = "Dependencies added (shared.lock) without an entry in"
    assert text.count(problem) == 1  # once, not once per member
    project.write("docs/alpha/dependencies.md", "- httpx\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == ""


def test_R20_stop_never_asks_for_a_review(project: Project) -> None:
    commit_all(project)
    project.git("switch", "-q", "-c", "feature")
    for i in range(40):
        project.write(f"api/src/m{i}.py", "\n".join(f"x{n} = {n}" for n in range(50)))
        project.write(f"api/tests/test_m{i}.py", "def test_x():\n    assert True\n")
    proc = run(project)
    assert proc.returncode == 0, proc.stderr
    assert "principles-reviewer" not in proc.stdout + proc.stderr


def test_R35_not_code_needs_no_tests_or_docs(project: Project) -> None:
    project.set_not_code("api/examples", "docs/research/*/experiments")
    project.set_commands("api", typecheck=FAIL, structure=FAIL)
    map_docs(project, {"api/**": ["docs/guide/**"], "docs/research/**": ["x.md"]})
    project.write("api/examples/app.py", "x = 1\n")
    project.write("docs/research/r1/experiments/run.py", "x = 1\n")
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout
    project.write("api/src/app.py", "x = 1\n")
    text = reason(run(project))
    assert "api: source changed (api/src/app.py) but no tests" in text
    assert "api/src/app.py changed but docs/guide/** did not." in text
    assert "api: typecheck failed" in text
    assert "examples" not in text and "experiments" not in text


def test_R35_secrets_are_found_in_not_code(project: Project) -> None:
    project.set_not_code("api/examples")
    commit_all(project)
    project.write("api/examples/settings.py", f"KEY = '{AWS_KEY}'\n")
    assert "api/examples/settings.py:1" in reason(run(project))


def test_R35_not_code_runs_no_test_suite(project: Project) -> None:
    project.set_not_code("api/examples")
    project.set_commands("api", test=FAIL)
    commit_all(project)
    project.write("api/examples/app.py", "x\n")
    proc = project.run_tests()
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "tests passed: no component changed\n"


def mise_failing_while(project: Project, cause: str) -> dict[str, str | None]:
    """A `mise` whose every check fails while `cause` exists, as agnix fails on
    a SKILL.md anywhere in the tree."""
    script = project.write(
        "fake-bin/mise",
        f'#!/bin/sh\n[ -e "{project.root / cause}" ] && exit 2\nexit 0\n',
    )
    script.chmod(0o755)
    return {"PATH": f"{script.parent}:{os.environ['PATH']}"}


def test_a_repo_check_failure_goes_with_its_cause_outside_the_globs(
    project: Project,
) -> None:
    enable_repo_checks(project, "agent-config")
    commit_all(project)
    project.write("CLAUDE.md", "# Project\n")  # what the check's globs match
    project.write("viewer/skills/x/SKILL.md", "no frontmatter\n")  # what it reads
    env = mise_failing_while(project, "viewer/skills/x/SKILL.md")
    assert "repo check agent-config failed" in reason(run_with(project, env))
    shutil.rmtree(project.root / "viewer")
    proc = run_with(project, env)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout


def test_an_untracked_dependency_folder_is_named_once_and_never_scanned(
    project: Project,
) -> None:
    enable_repo_checks(project, "markdown")
    commit_all(project)
    project.write("viewer/node_modules/js-tokens/index.js", f'k = "{AWS_KEY}"\n')
    project.write("viewer/node_modules/js-tokens/LICENSE.md", "MIT\n")
    project.write("api/.venv/pyvenv.cfg", "home = /usr\n")
    project.write("api/.venv/lib/site.py", f'k = "{AWS_KEY}"\n')
    project.write("README.md", "hello\n")
    env = fake_mise(project)
    text = reason(run_with(project, env))
    assert "looks like a secret" not in text
    assert (
        "untracked dependency folder viewer/node_modules: delete it or ignore it"
        in text
    )
    assert "untracked dependency folder api/.venv: delete it or ignore it" in text
    assert text.count("viewer/node_modules") == 1 and text.count("api/.venv") == 1
    assert calls(project) == []  # its tools would read every file in them
    project.write(".gitignore", "node_modules/\n.venv/\n")
    proc = run_with(project, env)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout
    assert calls(project) == ["run check:markdown"]


def test_a_folder_named_like_a_dependency_folder_without_its_marker_is_checked(
    project: Project,
) -> None:
    commit_all(project)
    project.write("api/src/target/keys.txt", f"key = {AWS_KEY}\n")
    assert "api/src/target/keys.txt:1: looks like a secret" in reason(run(project))


def test_dependency_folders_leave_the_cache_key_alone(project: Project) -> None:
    project.set_commands("api", typecheck=marker_cmd("../t.marker"))
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    project.write(".gitignore", "node_modules/\n")
    assert run(project).stdout == ""
    (project.root / ".gitignore").unlink()
    project.write("api/node_modules/pkg/index.js", "x\n")
    reason(run(project))  # the folder blocks, but the typecheck isn't rerun
    assert (project.root / "t.marker").read_text() == "x"


def test_the_cache_drops_what_no_component_or_check_runs(project: Project) -> None:
    gone = {"judged": "k", "problems": ["viewer: lint failed"]}
    cache = project.write(
        ".claude/alpha/state/results.json",
        json.dumps({"viewer": gone, "test:viewer": gone, "repo:old": gone}),
    )
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    assert run(project).stdout == ""
    assert set(json.loads(cache.read_text())) == {"api"}


def test_R20_failures_are_not_cached(project: Project) -> None:
    ready = project.root / ".claude" / "alpha" / "state" / "ready"
    fails_until_ready = (
        'python3 -c "import os; raise SystemExit(0 if os.path.exists('
        "'../.claude/alpha/state/ready') else 1)\""
    )
    project.set_commands("api", typecheck=fails_until_ready)
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    assert "api: typecheck failed" in reason(run(project))
    ready.write_text("")  # outside the files the key hashes
    proc = run(project)
    assert proc.returncode == 0 and proc.stdout == "", proc.stdout

    project.set_commands("api", typecheck=marker_cmd("../t.marker"))
    assert run(project).stdout == ""
    assert run(project).stdout == ""
    assert marks(project, "t.marker") == 1
    cache = project.root / ".claude" / "alpha" / "state" / "results.json"
    assert "api" in json.loads(cache.read_text())

    enable_repo_checks(project, "typos")
    project.write("README.md", "hello\n")
    env = fake_mise(project, code=2)
    first = reason(run_with(project, env))
    second = reason(run_with(project, env))
    assert "repo check typos failed" in first and "[cached" not in first
    assert f"repo check typos failed (mise run check:typos) {stop_checks.CACHED}" in (
        second
    )
    assert len(calls(project)) == 1


@pytest.mark.parametrize("kind", ["component check", "repository check"])
def test_R20_a_remembered_result_is_void_after_its_files_or_command_change(
    project: Project, kind: str
) -> None:
    component = kind == "component check"
    marker = marker_cmd("../t.marker")
    if component:
        project.set_commands("api", typecheck=marker)
        read = "api/src/a.py"
    else:
        enable_repo_checks(project, "typos")
        read = "README.md"
    commit_all(project)
    if component:
        project.write("api/tests/test_a.py", "x\n")
    env = fake_mise(project)

    def runs() -> int:
        proc = run_with(project, env)
        assert proc.returncode == 0 and proc.stdout == "", proc.stdout
        return marks(project, "t.marker") if component else len(calls(project))

    project.write(read, "x\n")
    assert runs() == 1
    assert runs() == 1
    project.write(read, "y\n")
    assert runs() == 2
    if component:
        project.set_commands("api", typecheck=marker.replace("-c", "-B -c"))
    else:
        data = project.principles()
        for check in data["repo_checks"]:
            check["command"] = check["command"].replace("run", "run --quiet")
        project.write_principles(data)
    assert runs() == 3


def test_R20_a_component_folder_named_like_a_pattern_is_hashed(
    project: Project,
) -> None:
    project.write(":api/a.py", "x = 1\n")
    commit_all(project)
    before = stop_checks.tree_hash(project.root, {"path": ":api"}, {})
    project.write(":api/a.py", "x = 2\n")
    assert stop_checks.tree_hash(project.root, {"path": ":api"}, {}) != before


def test_R20_an_old_stop_cache_is_not_read(project: Project) -> None:
    project.set_commands("api", typecheck=marker_cmd("../t.marker"))
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    data = project.principles()
    comp = data["components"][0]
    steps = stop_checks.step_commands(comp, data, ("typecheck", "structure"))
    old_key = json.dumps(
        [stop_checks.tree_hash(project.root, comp, data), steps], sort_keys=True
    )
    project.write(
        ".claude/alpha/state/stop-cache.json",
        json.dumps({"api": {"key": old_key, "problems": []}}),
    )
    assert run(project).stdout == ""
    assert marks(project, "t.marker") == 1


def test_R20_a_corrupt_results_file_remembers_nothing(project: Project) -> None:
    project.set_commands("api", typecheck=marker_cmd("../t.marker"))
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    results = project.write(".claude/alpha/state/results.json", "{")
    assert run(project).stdout == ""
    assert marks(project, "t.marker") == 1
    assert set(json.loads(results.read_text())) == {"api"}


def test_R20_files_that_cannot_be_hashed_are_judged_on_nothing(
    project: Project,
) -> None:
    assert stop_checks.judged(project.root, project.principles(), None, "x") is None


def test_R20_a_result_is_kept_as_a_hash_not_its_command(project: Project) -> None:
    unquoted = ["python3 -V", "python3 -B -V", "python3 -E -V", "mise run check:typos"]
    project.set_commands(
        "api", typecheck=unquoted[0], structure=unquoted[1], test=unquoted[2]
    )
    enable_repo_checks(project, "typos")
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    project.write("README.md", "hello\n")
    assert run_with(project, fake_mise(project)).stdout == ""
    assert project.run_tests().returncode == 0
    results = project.root / ".claude" / "alpha" / "state" / "results.json"
    kept = json.loads(results.read_text())
    assert set(kept) == {"api", "test:api", "repo:typos"}
    assert all(re.fullmatch(r"[0-9a-f]{64}", r["judged"]) for r in kept.values())
    assert not [c for c in unquoted if c in results.read_text()]


def test_a_repeated_block_says_which_results_are_cached(project: Project) -> None:
    project.set_commands("api", typecheck=FAIL)
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    project.write("api/tests/test_a.py", "x\n")
    first = reason(run(project))
    assert first.startswith("alpha checks before stopping (attempt 1 of 3):\n")
    assert "cached" not in first
    second = reason(run(project))
    assert second.startswith("alpha checks before stopping (attempt 2 of 3):\n")
    assert "api: typecheck failed (" + FAIL + ")" in second
    assert "[cached" not in second


def test_a_test_pass_recorded_during_a_stop_survives_it(
    project: Project, monkeypatch: Any
) -> None:
    """`stop_checks.py tests` runs beside the Stop hook: the pass it records
    while a repository check runs isn't overwritten when that check's result
    is saved."""
    enable_repo_checks(project, "typos")
    commit_all(project)
    project.write("README.md", "hello\n")
    cache = project.root / ".claude" / "alpha" / "state" / "results.json"
    passed: dict[str, Any] = {"test:api": {"judged": "k", "problems": []}}

    def tests_finish_meanwhile(*args: Any, **kwargs: Any) -> tuple[str, str]:
        cache.write_text(json.dumps(passed))
        return "ok", ""

    monkeypatch.setattr(stop_checks, "run_step", tests_finish_meanwhile)
    data = project.principles()
    assert (
        stop_checks.repo_check_problems(
            project.root, data, ["README.md"], time.monotonic() + 100
        )
        == []
    )
    assert set(json.loads(cache.read_text())) == {"test:api", "repo:typos"}


def test_a_test_pass_outlives_history_edits_that_keep_the_files(
    project: Project,
) -> None:
    project.set_commands("api", test=marker_cmd("../t.marker"))
    commit_all(project)
    project.git("switch", "-q", "-c", "feature")
    project.write("api/src/a.py", "x\n")
    project.write("api/src/b.py", "x\n")
    commit_all(project)
    assert project.run_tests().returncode == 0
    project.git("commit", "-q", "--amend", "-m", "feat: Reword")
    project.git("reset", "-q", "--soft", "main")
    project.git("commit", "-q", "-m", "feat: Squash")
    assert project.run_tests().returncode == 0
    assert marks(project, "t.marker") == 1


def test_a_test_pass_ends_with_a_change_to_a_shared_root_manifest(
    project: Project,
) -> None:
    """A workspace member's suite reads the root Cargo.toml and Cargo.lock,
    which lie outside its folder."""
    data = project.principles()
    for comp in data["components"]:
        if comp["name"] == "api":
            comp["manifests"].append("Cargo.toml")
            comp["commands"]["test"] = marker_cmd("../t.marker")
    project.write_principles(data)
    project.write("Cargo.toml", "[workspace]\n")
    commit_all(project)
    project.write("api/src/a.py", "x\n")
    assert project.run_tests().returncode == 0
    project.write("Cargo.toml", '[workspace]\nmembers = ["api"]\n')
    assert stop_checks.untested_problem(project.root, project.principles())
    assert project.run_tests().returncode == 0
    assert marks(project, "t.marker") == 2
