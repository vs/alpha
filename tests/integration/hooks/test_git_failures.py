"""What each hook does when git fails or hangs: a refusal, a named problem, or
silence where it only advises (spec, Rule 24)."""

import ast
import json
import subprocess
import time
from typing import Any

import _common
import pytest
import review
import stop_checks

from .conftest import HOOKS, Project, failing_on, stub_git
from .test_accept import noted, prompt
from .test_bash_files import STATE
from .test_guard_bash import bash_with_git
from .test_message_names import ask
from .test_review import commit, on_a_branch
from .test_review_record import FINDING, note, record, report, setup

HANGS = "exec sleep 30"


def broken_git(
    project: Project, monkeypatch: pytest.MonkeyPatch, answer: str
) -> dict[str, str | None]:
    """Hooks run from here on, in this process or their own, meet a git that
    runs the shell line `answer` first."""
    path = stub_git(project.root.parent / f"{project.root.name}-bin", answer)
    monkeypatch.setenv("PATH", path)
    return {"PATH": path}


def test_every_command_a_hook_runs_has_a_time_limit() -> None:
    unlimited = [
        f"{path.name}:{call.lineno}"
        for path in sorted(HOOKS.glob("*.py"))
        for call in ast.walk(ast.parse(path.read_text()))
        if isinstance(call, ast.Call)
        and ast.unparse(call.func) == "subprocess.run"
        and "timeout" not in {k.arg for k in call.keywords}
    ]
    assert unlimited == []


@pytest.mark.parametrize(
    ("question", "failed"),
    [
        ("--untracked-files=no", "status"),
        ("list", "notes"),
        ("show", "notes"),
        ("--ignore-submodules=none", "diff"),
        ("ls-tree", "ls-tree"),
    ],
)
def test_R22_the_gate_refuses_what_git_cant_show(
    project: Project, question: str, failed: str
) -> None:
    """The tests have passed, so only the review keeps main closed."""
    on_a_branch(project)
    commit(project, "api/src/a.py")
    assert project.run_tests().returncode == 0
    proc = bash_with_git(project, "git push origin HEAD:main", failing_on(question))
    assert proc.returncode == 2
    assert "can't tell whether what reaches main is reviewed" in proc.stderr
    assert f"git {failed} failed (fatal: bad object)" in proc.stderr


def test_R22_a_git_that_only_exits_1_has_not_said_no(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    on_a_branch(project)
    broken_git(project, monkeypatch, "exit 1")
    refused = review.gate(project.root, project.principles())
    assert refused is not None and "git status failed (it exited 1)" in refused


@pytest.mark.parametrize("command", ["brief", "parts"])
def test_R28_the_brief_names_what_git_cant_show(
    project: Project, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    on_a_branch(project)
    commit(project, "api/src/a.py")
    broken_git(project, monkeypatch, failing_on("--ignore-submodules=none"))
    done = subprocess.run(
        ["python3", str(HOOKS / "review.py"), command],
        cwd=project.root,
        capture_output=True,
        text=True,
    )
    assert (done.returncode, done.stdout) == (1, "")
    assert "git diff failed (fatal: bad object)" in done.stderr


def test_R22_a_branch_without_commits_has_nothing_to_review(project: Project) -> None:
    on_a_branch(project)
    project.git("switch", "-q", "--orphan", "fresh")
    assert review.main_base(project.root) is None


def test_R22_a_render_git_cant_read_leaves_no_file_out(project: Project) -> None:
    on_a_branch(project)
    commit(project, "api/src/a.py")
    gone = "1" * 40
    project.git("notes", f"--ref={review.RENDERED_REF}", "add", "-m", gone)
    blocked = review.gate(project.root, project.principles())
    assert blocked is not None and blocked.startswith("Nothing reaches main unreviewed")


def test_a_hung_git_is_named_not_waited_for(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    on_a_branch(project)
    commit(project, "api/src/a.py")
    head = project.git("rev-parse", "HEAD").stdout.strip()
    _common.write_baseline(project.root, head, "s1")
    monkeypatch.setattr(_common, "GIT_TIMEOUT", 0.2)
    monkeypatch.setattr(_common, "GIT_READ_TIMEOUT", 0.3)
    broken_git(project, monkeypatch, HANGS)
    principles = project.principles()
    refused = review.gate(project.root, principles)
    assert refused is not None and "or took too long" in refused
    assert stop_checks.session_base(project.root, "s1") == head
    listed = stop_checks.changed_since(project.root, head, principles)
    assert listed == ([], f"git diff --name-only {head}")
    assert stop_checks.tree_hash(project.root, {"path": "."}, principles) is None


def test_all_of_a_hooks_git_calls_share_its_limit(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_common, "git_ends", _common.git_ends)
    broken_git(project, monkeypatch, "sleep 0.3")
    _common.limit_git(0.8)
    started = time.monotonic()
    answers = [_common.git_output(project.root, "version") for _ in range(6)]
    assert answers[0] is not None and answers[-1] is None
    assert time.monotonic() - started < 2


def test_R20_new_files_git_cant_list_are_a_problem(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    on_a_branch(project)
    head = project.git("rev-parse", "HEAD").stdout.strip()
    broken_git(project, monkeypatch, failing_on("--others"))
    listing = "git ls-files --others --exclude-standard"
    for base in (head, None):
        listed = stop_checks.changed_since(project.root, base, project.principles())
        assert listed == ([], listing)


def test_R22_a_repository_without_main_is_untested_when_git_cant_list_it(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    project.git("switch", "-q", "-c", "trunk")
    commit(project, "api/src/a.py")
    broken_git(project, monkeypatch, 'case "$*" in "ls-files -z") exit 128;; esac')
    problem = stop_checks.untested_problem(project.root, project.principles())
    assert problem is not None and "Run git ls-files to see" in problem


def test_R20_migrations_git_cant_compare_are_a_problem(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    migration = "api/migrations/versions/0001_init.sql"
    commit(project, migration, "create table a (id int);\n")
    project.write(migration, "create table b (id int);\n")
    head = project.git("rev-parse", "HEAD").stdout.strip()
    broken_git(project, monkeypatch, failing_on("--diff-filter=MDT"))
    found = stop_checks.migration_problems(
        project.root, project.principles(), [migration], head, "s1"
    )
    assert len(found) == 1
    assert "nothing checked the migrations" in found[0]


@pytest.mark.parametrize("event", ["PreToolUse", "PostToolUse"])
def test_R20_a_command_whose_changes_arent_recorded_is_named(
    project: Project, monkeypatch: pytest.MonkeyPatch, event: str
) -> None:
    commit(project, "a.txt")
    payload: dict[str, Any] = {
        "tool_name": "Bash",
        "tool_input": {"command": "true"},
        "tool_use_id": "toolu_1",
        "session_id": "s1",
    }
    before = {**payload, "hook_event_name": "PreToolUse"}
    if event == "PostToolUse":
        assert project.run_hook("bash_files.py", before).stdout == ""
    env = broken_git(project, monkeypatch, failing_on("ls-files"))
    done = project.run_hook(
        "bash_files.py", {**payload, "hook_event_name": event}, env=env
    )
    assert done.returncode == 0
    said = json.loads(done.stdout)["systemMessage"]
    assert "Stop won't check the files this command changes" in said
    assert not (project.root / STATE / "session-files-s1").exists()


def test_R27_an_accept_git_cant_look_up_says_so(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    noted(project)
    broken_git(project, monkeypatch, failing_on("list"))
    done = prompt(project, "accept F-abc123")
    assert done.returncode == 0
    said = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "nothing was accepted: git notes failed (fatal: bad object)" in said


def test_R37_a_finding_git_cant_look_up_is_left_out(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    noted(project)
    assert ask(project, "Accept F-abc123?").returncode == 2
    broken_git(project, monkeypatch, failing_on("list"))
    done = ask(project, "Accept F-abc123?")
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


def test_R26_a_report_git_cant_check_is_sent_back_with_gits_error(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = setup(project)
    broken_git(project, monkeypatch, failing_on("--git-common-dir"))
    out = json.loads(record(project, report(tree, [FINDING])).stdout)
    assert out["decision"] == "block"
    assert "git rev-parse failed (fatal: bad object)" in out["reason"]
    assert note(project, tree) is None
