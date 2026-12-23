"""alpha status: the state /alpha:install reads (spec,
R2 (folder-states) and R4 (compliance-steps)), alpha session-start: what
the plugin's SessionStart hook says (R14 (version-gap)), and alpha
update-branch: where an update commits (R13 (update-branch))."""

import json
import shlex
from collections.abc import Callable
from pathlib import Path
from typing import Any

from helpers import (
    adoption_answers,
    existing_repo,
    generated_repo,
    git,
    install,
    place_answers,
    run_cli,
    set_kit_version,
)

from alpha import VERSION
from alpha.records import INSTALLED_JSON
from alpha.status import status


def name(target: Path) -> str:
    return status(target).name


def test_R2_each_folder_state_is_told_apart(tmp_path: Path, git_env: None):
    assert name(tmp_path / "nowhere") == "missing"
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / ".DS_Store").write_text("")
    assert name(empty) == "empty"
    unborn = tmp_path / "unborn"
    unborn.mkdir()
    git(unborn, "init", "-q")
    assert name(unborn) == "empty"
    (unborn / "notes.md").write_text("x\n")
    assert name(unborn) == "uncommitted"
    loose = tmp_path / "loose"
    loose.mkdir()
    (loose / "main.py").write_text("print(1)\n")
    assert name(loose) == "not-a-repo"
    repo = existing_repo(tmp_path / "repo")
    assert name(repo) == "existing"
    (repo / "newsvc").mkdir()  # a new project's folder inside another repo
    assert name(repo / "newsvc") == "empty"
    (repo / "README.md").write_text("edited\n")
    assert name(repo) == "uncommitted"
    git(repo, "checkout", "--", "README.md")
    git(repo, "branch", "chore/adopt-alpha")
    assert name(repo) == "adopting"
    interview = tmp_path / "interview"
    place_answers(interview, "python-ml-single")
    assert name(interview) == "interview"
    installed = generated_repo(tmp_path / "installed", "python-ml-single")
    assert name(installed) == "installed"
    git(installed, "config", "--unset", "core.hooksPath")
    off = status(installed)
    assert off.name == "hooks-off" and "core.hooksPath" in off.detail
    old = tmp_path / "old"
    path = place_answers(old, "python-ml-single")
    data = json.loads(path.read_text())
    data["manifest"] = {"kit_version": "0.8.0"}
    path.write_text(json.dumps(data))
    assert name(old) == "interview"
    out = run_cli("status", str(loose))
    assert out.returncode == 0
    assert out.stdout.startswith("not-a-repo: run git init")


def test_R2_an_empty_folder_holds_only_working_files(tmp_path: Path, git_env: None):
    (tmp_path / ".claude" / "alpha" / "state").mkdir(parents=True)
    (tmp_path / ".claude" / ".DS_Store").write_text("")
    (tmp_path / ".claude" / "alpha" / "state" / "x").write_text("{}")
    assert name(tmp_path) == "empty"
    place_answers(tmp_path, "python-ml-single")
    assert ".claude/alpha/state/x" not in install(tmp_path)


def compliance_step(sid: str, phase: str, **more: object) -> dict[str, object]:
    return {
        "id": sid,
        "phase": phase,
        "title": "A step",
        "why": "Why it matters.",
        "acceptance": [{"run": "true"}],
        "status": "pending",
        **more,
    }


def installed_with(repo: Path, steps: list[dict[str, object]]) -> None:
    """repo, adopted with alpha's hooks on and this plan."""
    adoption_answers(repo, steps=steps)
    record = {"kit_version": "1.0.0", "on": "2026-11-11", "components": ["ml"]}
    (repo / INSTALLED_JSON).write_text(json.dumps({**record, "preexisting": []}))
    git(repo, "config", "core.hooksPath", ".claude/alpha/githooks")
    settings = repo / ".claude/settings.json"
    settings.write_text(
        json.dumps(
            {
                "hooks": {
                    "Stop": [
                        {
                            "hooks": [
                                {
                                    "type": "command",
                                    "command": "python3 .claude/alpha/hooks/stop.py",
                                }
                            ]
                        }
                    ]
                }
            }
        )
    )


def test_R2_installed_json_marks_a_project_installed(tmp_path: Path, git_env: None):
    project = generated_repo(tmp_path, "python-ml-single")
    assert (project / ".claude/alpha/installed.json").is_file()
    answers = json.loads((project / ".claude/alpha/project.json").read_text())
    assert "installed" not in answers
    assert name(project) == "installed"
    (project / ".claude/alpha/installed.json").unlink()
    assert name(project) == "interview"


def test_R2_a_saved_survey_is_an_interview(tmp_path: Path, git_env: None):
    """An adoption's interview starts by saving the survey, before any
    answer: /alpha:install must resume it, not adopt the repo afresh."""
    repo = existing_repo(tmp_path / "repo")
    done = run_cli("adopt", "survey", str(repo), "--save")
    assert done.returncode == 0, done.stderr
    assert (repo / ".claude/alpha/adoption.json").is_file()
    assert not (repo / ".claude/alpha/project.json").exists()
    assert name(repo) == "interview"


def test_R4_an_adopted_repo_names_its_next_step(tmp_path: Path, git_env: None):
    repo = existing_repo(tmp_path / "repo")
    installed_with(repo, [compliance_step("p2-lint-ml", "P2")])
    found = status(repo)
    assert found.name == "installed"
    assert "p2-lint-ml" in found.detail


def test_status_names_the_step_adopt_next_names(tmp_path: Path, git_env: None):
    """Listed after a P6 step, a P4 step comes first by phase; a step waiting on
    an unfinished one isn't ready. /alpha:install reads status, so it must
    agree with alpha adopt next."""
    repo = existing_repo(tmp_path / "repo")
    installed_with(
        repo,
        [
            compliance_step("p2-lint", "P2", status="done"),
            compliance_step("p6-trace", "P6"),
            compliance_step("p4-wait", "P4", depends_on=["p6-trace"]),
            compliance_step("p4-first", "P4"),
        ],
    )
    assert status(repo).detail == "the compliance plan's next step is p4-first"
    out = run_cli("adopt", "next", str(repo))
    assert out.stdout.startswith("Next: p4-first ")


def test_an_unreadable_project_json_still_routes(tmp_path: Path, git_env: None):
    """/alpha:install routes on status, so a broken project.json mustn't stop
    it; the next step says what is wrong with the file."""
    repo = existing_repo(tmp_path / "repo")
    answers = repo / ".claude/alpha/project.json"
    answers.parent.mkdir(parents=True)
    answers.write_text("{not json")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: Break the answers")
    done = run_cli("status", str(repo))
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith("existing")


def test_status_says_why_the_plan_cant_be_read(tmp_path: Path, git_env: None):
    """Without it, /alpha:install would see a bare "installed" and point the
    user elsewhere while the plan stalled."""
    repo = existing_repo(tmp_path / "repo")
    installed_with(repo, [compliance_step("p2-lint", "P2", phase_note="stray key")])
    detail = status(repo).detail
    assert detail.startswith("the compliance plan can't be read: ")
    assert "phase_note" in detail


def test_a_new_project_has_no_compliance_plan_to_report(tmp_path: Path, git_env: None):
    repo = generated_repo(tmp_path / "p", "python-ml-single")
    answers = repo / ".claude/alpha/project.json"
    data = json.loads(answers.read_text())
    data["stray"] = "key"
    answers.write_text(json.dumps(data))
    git(repo, "commit", "-qam", "chore: Break the answers")
    assert status(repo).detail == ""


def test_R2_a_worktree_running_the_main_checkouts_hooks_has_them_on(
    tmp_path: Path, git_env: None
):
    """A worktree under alpha's relative core.hooksPath runs its own copy of
    the hooks, and Claude Code's agent worktrees name the main checkout's
    githooks folder by absolute path; those hooks exist and run, so they
    count as on."""
    main = generated_repo(tmp_path / "main", "python-ml-single")
    tree = main / ".claude/worktrees/parser"
    git(main, "worktree", "add", "-q", str(tree), "-b", "feat/parser")
    assert git(main, "config", "core.hooksPath") == ".claude/alpha/githooks"
    assert name(tree) == "installed"
    git(main, "config", "core.hooksPath", str(main / ".claude/alpha/githooks"))
    assert name(tree) == "installed"
    assert name(main) == "installed"
    out = run_cli("hooks", "on", str(tree))
    assert out.stdout.strip() == "alpha's hooks were already on."
    git(main, "config", "core.hooksPath", str(tmp_path / "elsewhere"))
    off = status(tree)
    assert off.name == "hooks-off" and "core.hooksPath" in off.detail


def session_start(target: Path) -> dict[str, Any]:
    done = run_cli("session-start", str(target))
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def said(output: dict[str, Any]) -> tuple[str, str]:
    """The user's message, then Claude's."""
    hook = output["hookSpecificOutput"]
    assert hook["hookEventName"] == "SessionStart"
    return output["systemMessage"], hook["additionalContext"]


def test_R14_session_start_asks_when_the_project_is_behind(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path / "p", "python-ml-single")
    set_kit_version(target, "0.0.1")
    user, claude = said(session_start(target))
    for text in ("0.0.1", VERSION, "/alpha:update"):
        assert text in user
    root = str(target.resolve())
    for text in (
        "0.0.1",
        VERSION,
        "AskUserQuestion",
        "first request",
        "/alpha:update or /alpha:install",
        "invoke the alpha:update skill",
        f"/alpha:update {root}",
        "don't ask again",
        "don't update",
    ):
        assert text in claude
    link = tmp_path / "link"
    link.symlink_to(target)
    assert f"/alpha:update {root}" in said(session_start(link))[1]


def test_R14_session_start_names_a_plugin_older_than_the_project(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path / "p", "python-ml-single")
    set_kit_version(target, "99.0.0")
    user, claude = said(session_start(target))
    for text in ("99.0.0", VERSION, "claude plugin update alpha@alpha"):
        assert text in user
    assert "Don't update the project" in claude


def commit_on_update_branch(target: Path, write: Callable[[], object]) -> None:
    back = git(target, "branch", "--show-current")
    git(target, "switch", "-q", "chore/update-alpha")
    write()
    git(target, "commit", "-qam", "chore: Update alpha's files")
    git(target, "switch", "-q", back)


def test_R14_session_start_waits_on_the_update_branch(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path / "p", "python-ml-single")
    root = str(target.resolve())
    set_kit_version(target, "0.0.1")
    git(target, "commit", "-qam", "chore: Pin an old kit")
    git(target, "branch", "chore/update-alpha")
    commit_on_update_branch(target, lambda: set_kit_version(target, VERSION))

    def waits() -> None:
        user, claude = said(session_start(target))
        assert "waits on branch chore/update-alpha" in user
        assert "merge its pull request and pull main" in user
        assert "Then /alpha:update" not in user
        assert "Don't ask" in claude
        assert "AskUserQuestion" not in claude

    waits()
    git(target, "switch", "-qc", "feat/x", "main")
    waits()
    commit_on_update_branch(target, lambda: set_kit_version(target, "0.0.2"))
    user, claude = said(session_start(target))
    assert "0.0.2" in user
    assert f"/alpha:update {root} brings the project to {VERSION}" in user
    assert "AskUserQuestion" not in claude
    commit_on_update_branch(target, lambda: set_kit_version(target, "0.0.1"))
    assert "AskUserQuestion" in said(session_start(target))[1]
    broken = target / INSTALLED_JSON
    commit_on_update_branch(target, lambda: broken.write_text("{"))
    assert "AskUserQuestion" in said(session_start(target))[1]


def test_R14_session_start_is_silent_otherwise(tmp_path: Path, git_env: None):
    def silent(target: Path) -> None:
        done = run_cli("session-start", str(target))
        assert (done.returncode, done.stdout) == (0, ""), done.stderr

    current = generated_repo(tmp_path / "current", "python-ml-single")
    set_kit_version(current, VERSION)
    silent(current)
    off = generated_repo(tmp_path / "off", "python-ml-single")
    set_kit_version(off, "0.0.1")
    assert run_cli("hooks", "off", str(off)).returncode == 0
    silent(off)
    bare = tmp_path / "bare"
    bare.mkdir()
    git(bare, "init", "-q")
    silent(bare)
    broken = generated_repo(tmp_path / "broken", "python-ml-single")
    (broken / ".claude/alpha/project.json").write_text("{")
    silent(broken)
    tagged = generated_repo(tmp_path / "tagged", "python-ml-single")
    set_kit_version(tagged, "2.10.0-rc1")
    silent(tagged)


def branching(value: str) -> Callable[[dict[str, Any]], None]:
    def edit(data: dict[str, Any]) -> None:
        data["git"]["branching"] = value

    return edit


def update_branch(target: Path) -> tuple[int, str, str]:
    """`alpha update-branch`'s exit, answer and message, checked to change no
    branch, commit or file."""

    def state() -> list[str]:
        return [
            git(target, "rev-parse", "HEAD"),
            git(target, "branch", "--list"),
            git(target, "status", "--porcelain"),
        ]

    before = state()
    done = run_cli("update-branch", str(target))
    assert state() == before
    return done.returncode, done.stdout.strip(), done.stderr


def answer(target: Path) -> str:
    """update_branch's answer, which must succeed."""
    code, out, err = update_branch(target)
    assert code == 0, err
    return out


def applied_update(target: Path) -> Path:
    """The state alpha update leaves while its update waits for alpha commit."""
    state = target / ".claude/alpha/state/update.json"
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text("{}")
    return state


def commit_on(target: Path, branch: str, path: str) -> None:
    git(target, "switch", "-q", branch)
    (target / path).write_text(f"{branch}\n")
    git(target, "add", path)
    git(target, "commit", "-qm", f"chore: Commit {path} on {branch}")


def test_R13_update_branch_says_where_an_update_commits(tmp_path: Path, git_env: None):
    trunk = generated_repo(tmp_path / "trunk", "python-ml-single", branching("trunk"))
    assert answer(trunk) == "here"
    git(trunk, "switch", "-q", "--detach")
    assert answer(trunk) == "here"
    applied_update(trunk)
    assert answer(trunk) == "here"
    old = generated_repo(tmp_path / "old", "python-ml-single")
    path = old / ".claude/alpha/project.json"
    data = json.loads(path.read_text())
    del data["git"]["branching"]
    path.write_text(json.dumps(data))
    git(old, "commit", "-qam", "chore: Drop the branching answer")
    assert answer(old) == "here"

    target = generated_repo(
        tmp_path / "p", "python-ml-single", branching("feature-branches")
    )
    assert answer(target) == "new main"
    git(target, "switch", "-qc", "feat/x")
    assert answer(target) == "new main"
    git(target, "branch", "chore/update-alpha", "main")
    assert answer(target) == "renew main"
    commit_on(target, "chore/update-alpha", "update.txt")
    git(target, "switch", "-q", "main")
    git(
        target, "merge", "-q", "--no-ff", "-m", "Merge the update", "chore/update-alpha"
    )
    git(target, "switch", "-q", "feat/x")
    assert answer(target) == "renew main"
    git(target, "switch", "-q", "chore/update-alpha")
    assert answer(target) == "here"
    applied_update(target)
    assert answer(target) == "here"

    pick = generated_repo(
        tmp_path / "pick", "python-ml-single", branching("feature-branches")
    )
    git(pick, "branch", "-m", "main", "master")
    assert answer(pick) == "new master"
    git(pick, "branch", "main")
    assert answer(pick) == "new main"
    git(pick, "branch", "chore/update-alpha")
    commit_on(pick, "chore/update-alpha", "update.txt")
    git(pick, "switch", "-q", "master")
    git(pick, "merge", "-q", "--no-ff", "-m", "Merge the update", "chore/update-alpha")
    assert answer(pick) == "renew main"
    git(pick, "branch", "-D", "chore/update-alpha", "main")
    git(pick, "update-ref", "refs/remotes/origin/release/v2", "master")
    git(
        pick,
        "symbolic-ref",
        "refs/remotes/origin/HEAD",
        "refs/remotes/origin/release/v2",
    )
    git(pick, "branch", "-m", "master", "release/v2")
    assert answer(pick) == "new release/v2"


def test_R13_update_branch_starts_from_origin_heads_branch(
    tmp_path: Path, git_env: None
):
    target = generated_repo(
        tmp_path / "p", "python-ml-single", branching("feature-branches")
    )
    git(target, "update-ref", "refs/remotes/origin/develop", "main")
    git(
        target,
        "symbolic-ref",
        "refs/remotes/origin/HEAD",
        "refs/remotes/origin/develop",
    )
    assert answer(target) == "new main"
    git(target, "branch", "develop")
    assert answer(target) == "new develop"


def test_R13_update_branch_refuses_what_would_bury_work(tmp_path: Path, git_env: None):
    target = generated_repo(
        tmp_path / "p", "python-ml-single", branching("feature-branches")
    )
    state = applied_update(target)
    code, _, err = update_branch(target)
    assert code == 1 and "waits for its commit" in err
    assert "(merge or delete its proposals, then commit it" in err
    assert ".claude/alpha/state/update.json" in err
    state.unlink()

    git(target, "switch", "-q", "--detach")
    code, _, err = update_branch(target)
    assert code == 1 and "HEAD is detached" in err
    git(target, "switch", "-q", "main")

    git(target, "branch", "feat/x")
    git(target, "branch", "chore/update-alpha")
    commit_on(target, "chore/update-alpha", "update.txt")
    for branch in ("main", "feat/x"):
        git(target, "switch", "-q", branch)
        code, _, err = update_branch(target)
        assert code == 1
        for text in (
            "An update waits on chore/update-alpha",
            "merge its pull request and pull main",
            "git branch -D chore/update-alpha",
        ):
            assert text in err
    git(target, "switch", "-q", "main")
    (target / "CLAUDE.md").write_text("edited\n")
    code, _, err = update_branch(target)
    assert code == 1 and "An update waits" in err and "Commit or stash" not in err
    git(target, "checkout", "--", "CLAUDE.md")
    git(target, "branch", "-m", "main", "trunk-line")
    code, _, err = update_branch(target)
    assert code == 1 and "An update waits" in err
    git(target, "branch", "-m", "trunk-line", "main")
    tree = tmp_path / "w t"
    git(target, "worktree", "add", "-q", str(tree), "chore/update-alpha")
    code, _, err = update_branch(target)
    assert code == 1 and f"git worktree remove {shlex.quote(str(tree))})" in err
    git(target, "worktree", "remove", str(tree))
    git(target, "branch", "-D", "chore/update-alpha")

    git(target, "branch", "-m", "main", "trunk-line")
    code, _, err = update_branch(target)
    assert code == 1 and "No local main branch" in err
    git(target, "branch", "-m", "trunk-line", "main")

    (target / "CLAUDE.md").write_text("edited\n")
    code, _, err = update_branch(target)
    assert code == 1 and "CLAUDE.md" in err and "Commit or stash" in err
    git(target, "checkout", "--", "CLAUDE.md")
    (target / "scratch.txt").write_text("untracked\n")
    assert answer(target) == "new main"
