import os
import subprocess
import time
from pathlib import Path

import _common
import guard_bash
import pytest
import review
import stop_checks

from .conftest import PRINCIPLES, Project, failing_on, stub_git

NO_VERIFY = "--no-verify skips the project's commit checks."
HOOKS_CONFIG = "Changing core.hooksPath switches off the project's commit checks."


def mark_reviewed(project: Project) -> None:
    """A clean review of HEAD's tree, committing the work first."""
    project.git("add", "-A")
    project.git("commit", "-q", "--allow-empty", "-m", "chore: Work")
    review.write_note(
        project.root,
        review.tree_of(project.root, "HEAD"),
        {"kind": "review", "branch": "", "base": "", "recorded": 0, "findings": []},
    )


def bash(project: Project, command: str) -> subprocess.CompletedProcess[str]:
    return project.run_hook(
        "guard_bash.py", {"tool_name": "Bash", "tool_input": {"command": command}}
    )


@pytest.mark.parametrize(
    ("command", "needle"),
    [
        ("git commit -m x --no-verify", NO_VERIFY),
        ("git commit -nm x", NO_VERIFY),
        ("git commit -anm x", NO_VERIFY),
        ("git commit -n -m x", NO_VERIFY),
        ("git -C sub -c a=b commit --no-verify -m x", NO_VERIFY),
        ("FOO=1 git push --no-verify", NO_VERIFY),
        ("git merge --no-verify topic", NO_VERIFY),
        ("git rebase --no-verify main", NO_VERIFY),
        ("git cherry-pick --no-verify abc", NO_VERIFY),
        ("cd a && git push -f", "-f"),
        ("git push --force", "--force"),
        ("git push origin +main", "+main"),
        ("echo hi; git push -uf origin main", "-uf"),
        ("ls | git push -f", "-f"),
        ("echo hi\ngit push -f", "-f"),
        ("true || command git commit --no-verify", NO_VERIFY),
        ("git push \\\n--force", "--force"),
        ("git commit \\\n--no-verify -m x", NO_VERIFY),
        ("  git push \\\n    --force", "--force"),
        ("  git commit \\\n    --no-verify -m x", NO_VERIFY),
        ("(git push -f)", "-f"),
        ("(cd a && git push -f)", "-f"),
        ("if x; then git push -f; fi", "-f"),
        ("if git push -f; then echo; fi", "-f"),
        ("{ git push -f; }", "-f"),
        ("echo $(git push -f)", "-f"),
        ("! git push -f", "-f"),
        ("time git push -f", "-f"),
        ("for i in 1; do git push -f; done", "-f"),
        ("/usr/bin/git push -f", "-f"),
        ("env FOO=1 git push -f", "-f"),
        ("env -i /usr/bin/git commit --no-verify", NO_VERIFY),
        ("git config core.hooksPath /dev/null", HOOKS_CONFIG),
        ("git config --global core.hooksPath ~/hooks", HOOKS_CONFIG),
        ("git config --local core.hookspath x", HOOKS_CONFIG),
        ("git config --unset core.hooksPath", HOOKS_CONFIG),
        ("git config core.hooksPath --unset", HOOKS_CONFIG),
        ("git config core.hooksPath --unset-all", HOOKS_CONFIG),
        ("git config --unset-all core.hooksPath", HOOKS_CONFIG),
        ("git config unset core.hooksPath", HOOKS_CONFIG),
        ("git config set core.hooksPath x", HOOKS_CONFIG),
    ],
)
def test_blocked(project: Project, command: str, needle: str) -> None:
    result = bash(project, command)
    assert result.returncode == 2, result.stderr
    assert needle in result.stderr


@pytest.mark.parametrize(
    ("command", "words"),
    [
        ('x"y "z', ['x"y "z']),
        ("a#b #c", ["a#b"]),
        ("a # it's\nb", ["a", ";", "b"]),
        ("'a;b'&&c", ["'a;b'", "&&", "c"]),
        ("a>>b 2>&1;(c)", ["a", ">>", "b", "2", ">&", "1", ";(", "c", ")"]),
        ("a\nb\n\nc", ["a", ";", "b", ";", ";", "c"]),
        ("a;\nb", ["a", ";", ";", "b"]),
        ("'a\nb' \"c\nd\"", ["'a\nb'", '"c\nd"']),
        ('"a\\"b" c', ['"a\\"b"', "c"]),
        ("'a\\' b", ["'a\\'", "b"]),
        ("a\\ b\\>c\\\nd", ["a\\ b\\>c\\\nd"]),
        ("a b\\", ["a", "b\\"]),
        ("a\rb\u00a0c\td", ["a\rb\u00a0c", "d"]),
        ("a '' \"\"", ["a", "''", '""']),
        (" \t", []),
        ("", []),
        ("a 'b", None),
        ('a "b\\"', None),
        ('a "b\\', None),
        ("a#'b", None),
    ],
)
def test_R21_bash_words_split_as_bash_does(
    command: str, words: list[str] | None
) -> None:
    assert guard_bash.bash_words(command) == words


@pytest.mark.parametrize("part", ["'", "\\", "a\"'"])
def test_R21_bash_words_split_a_long_command_in_time(part: str) -> None:
    command = (part * 200_000)[:200_000]
    start = time.monotonic()
    guard_bash.bash_words(command)
    guard_bash.bash_words(f"{command}'")
    assert time.monotonic() - start < 2


@pytest.mark.parametrize(
    "command",
    [
        "echo $'it\\'s'; git commit --no-verify -m x",
        "echo $'it\\'s'; rm -rf .claude/alpha",
        "git commit -m 'unbalanced",
        # shlex reads a mid-word # as a comment; bash, and the redirect
        # lexer, see an unclosed quote
        "echo a#'b > .env",
    ],
)
def test_no_verify_after_an_ansi_c_quoted_word_is_blocked(
    project: Project, command: str
) -> None:
    """bash runs both parts, but shlex can't split the line, so the guard
    can't check them: it blocks instead of letting them through."""
    result = bash(project, command)
    assert result.returncode == 2, result.stderr
    assert "can't parse this command" in result.stderr


@pytest.mark.parametrize(
    "command",
    [
        "git push",
        "git push -n",
        "git push --dry-run -u origin main",
        'git commit -m "mention --no-verify in text"',
        "git commit -m --no-verify",
        "git commit -mn",
        "echo git push -f",
        "ls -f",
        "git status && git log -n 3",
        "git push origin main -- +weird",
        "",
        "git -c user.name=x commit -m y",
        "bash script.sh",
        "echo $(date)",
        "git config core.hooksPath",
        "git config --get core.hooksPath",
        "git config core.hooksPath .claude/alpha/githooks",
        "git config --local core.hooksPath .claude/alpha/githooks/",
        "git config user.name x",
        "uv run pytest",
        "uv run --with httpx python -c 'print(1)'",
        "pnpm exec vitest run",
        "npx tsc --noEmit",
        "nohup sleep 1",
    ],
)
def test_allowed(project: Project, command: str) -> None:
    mark_reviewed(project)
    result = bash(project, command)
    assert result.returncode == 0, result.stderr


def test_non_bash_tool_ignored(project: Project) -> None:
    result = project.run_hook(
        "guard_bash.py",
        {"tool_name": "Write", "tool_input": {"command": "git push -f"}},
    )
    assert result.returncode == 0


def test_not_an_alpha_project_ignored(project: Project) -> None:
    (project.root / "docs" / "alpha" / "principles.toml").unlink()
    assert bash(project, "git push -f").returncode == 0


def test_amend_allowed_without_commits(project: Project) -> None:
    assert bash(project, "git commit --amend -m x").returncode == 0


def test_amend_allowed_without_remote(project: Project) -> None:
    project.git("commit", "--allow-empty", "-m", "feat: One")
    assert bash(project, "git commit --amend -m x").returncode == 0


def test_amend_allowed_on_detached_head(project: Project) -> None:
    project.git("commit", "--allow-empty", "-m", "feat: One")
    project.git("checkout", "-q", "--detach")
    assert bash(project, "git commit --amend -m x").returncode == 0


def with_remote(project: Project, tmp_path: Path) -> None:
    remote = tmp_path.parent / f"{tmp_path.name}-remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    project.git("checkout", "-q", "-B", "main")
    project.git("commit", "--allow-empty", "-m", "feat: One")
    project.git("remote", "add", "origin", str(remote))
    project.git("push", "-q", "origin", "HEAD")
    project.git("fetch", "-q", "origin")


@pytest.mark.parametrize(
    ("key", "value"),
    [("color.ui", "auto"), ("color.ui", "always"), ("column.ui", "always")],
)
def test_amend_blocked_when_on_the_remote_main(
    project: Project, tmp_path: Path, key: str, value: str
) -> None:
    with_remote(project, tmp_path)
    project.git("update-ref", "refs/remotes/origin/other", "HEAD")
    project.git("config", key, value)
    result = bash(project, "git commit --amend --no-edit")
    assert result.returncode == 2
    assert "HEAD is already on origin/main;" in result.stderr
    assert "Make a new commit instead." in result.stderr
    project.git("commit", "--allow-empty", "-m", "feat: Two")
    assert bash(project, "git commit --amend --no-edit").returncode == 0


def test_amend_allowed_on_a_pushed_feature_branch(
    project: Project, tmp_path: Path
) -> None:
    with_remote(project, tmp_path)
    project.git("checkout", "-q", "-b", "topic")
    project.git("commit", "--allow-empty", "-m", "feat: Two")
    project.git("push", "-q", "origin", "topic")
    project.git("fetch", "-q", "origin")
    assert bash(project, "git commit --amend --no-edit").returncode == 0


@pytest.mark.parametrize(
    "command",
    [
        "git push --force-with-lease",
        "git push --force-with-lease origin topic",
        "git push --force-with-lease=topic:abc123 origin topic",
        "git push --force-with-lease --force-if-includes origin HEAD",
        "git push --force-with-lease origin topic:topic",
    ],
)
def test_lease_push_of_a_feature_branch_is_allowed(
    project: Project, command: str
) -> None:
    project.git("checkout", "-q", "-b", "topic")
    assert bash(project, command).returncode == 0, bash(project, command).stderr


@pytest.mark.parametrize(
    "command",
    [
        "git push --force-with-lease",
        "git push --force-with-lease origin main",
        "git push --force-with-lease origin HEAD:main",
        "git push --force-with-lease origin topic:refs/heads/master",
        "git push --force-with-lease --all",
    ],
)
def test_lease_push_to_main_is_blocked(project: Project, command: str) -> None:
    project.git("checkout", "-q", "-B", "main")
    proc = bash(project, command)
    assert proc.returncode == 2
    assert "would rewrite the main branch" in proc.stderr


def test_blind_force_push_is_blocked_on_any_branch(project: Project) -> None:
    project.git("checkout", "-q", "-b", "topic")
    proc = bash(project, "git push --force origin topic")
    assert proc.returncode == 2
    assert "--force-with-lease instead" in proc.stderr


def test_reset_hard_is_allowed_on_a_clean_tree(project: Project) -> None:
    committed(project)
    project.write("api/src/new.py", "x = 1\n")
    assert bash(project, "git reset --hard origin/topic").returncode == 0


@pytest.mark.parametrize(
    ("command", "rel"),
    [
        ("echo x > api/uv.lock", "api/uv.lock"),
        ("echo k >> .env", ".env"),
        ("echo k>.env", ".env"),
        ("cat x | tee api/keys/a.txt", "api/keys/a.txt"),
        ("cat x | tee -a api/keys/a.txt", "api/keys/a.txt"),
        ("sed -i '' 's/a/b/' api/uv.lock", "api/uv.lock"),
        ("sed -i -e s/a/b/ web/pnpm-lock.yaml", "web/pnpm-lock.yaml"),
        ("perl -pi -e 's/a/b/' api/uv.lock", "api/uv.lock"),
        ("cp /tmp/x web/pnpm-lock.yaml", "web/pnpm-lock.yaml"),
        ("mv tmp.lock api/uv.lock", "api/uv.lock"),
        ("rm api/keys/old.txt", "api/keys/old.txt"),
        ("echo x > ./api/../api/uv.lock", "api/uv.lock"),
        ("sed -ni 's/a/b/p' api/uv.lock", "api/uv.lock"),
        ("sed -Ei 's/a/b/' api/uv.lock", "api/uv.lock"),
        ("mv api/uv.lock /tmp/x.lock", "api/uv.lock"),
        ("echo x;>.env", ".env"),
        ("(echo x)>.env", ".env"),
        ("echo x&&>.env", ".env"),
        ("cd api && echo x > uv.lock", "api/uv.lock"),
        ("cd api; rm keys/a.txt", "api/keys/a.txt"),
        ("cd api && cd keys && tee a.txt", "api/keys/a.txt"),
        ("cd -- api && echo x > uv.lock", "api/uv.lock"),
        ("cd -P api; rm uv.lock", "api/uv.lock"),
        ("echo a\\\\ > .env", ".env"),
        ('echo "\\"" > .env', ".env"),
        ('echo x"y "> .env "z"', ".env"),
        ("echo a'b c'>.env", ".env"),
        ("echo \"a\"'b' >> api/uv.lock", "api/uv.lock"),
        ("echo x\r# > .env", ".env"),  # \r doesn't end a word, so # isn't a comment
        ("echo x\xa0# > .env", ".env"),
    ],
)
def test_shell_writes_to_protected_paths_are_blocked(
    project: Project, command: str, rel: str
) -> None:
    proc = bash(project, command)
    assert proc.returncode == 2, (command, proc.stderr)
    assert proc.stderr.startswith(f"{rel} is protected ("), proc.stderr


@pytest.mark.parametrize(
    "command",
    [
        "cat api/uv.lock > /dev/null",
        "grep '>' api/uv.lock",
        'grep ">" api/uv.lock',
        "echo '> api/uv.lock'",
        "uv sync",
        "cp api/uv.lock /tmp/backup.lock",
        "echo x > api/src/app.py",
        "ls 2>&1 api",
        "sed 's/a/b/' api/uv.lock",
        "echo a \\> .env",
        "[[ $x > .env ]] && echo later",
        "cd web && echo x > uv.lock",
        'echo "a \\"b\\"" > api/src/app.py',
        "echo x # > .env",
        'echo "x # > .env"',
    ],
)
def test_reads_and_unprotected_writes_pass(project: Project, command: str) -> None:
    proc = bash(project, command)
    assert proc.returncode == 0, (command, proc.stderr)


def test_write_outside_the_project_passes(
    project: Project, tmp_path_factory: pytest.TempPathFactory
) -> None:
    outside = tmp_path_factory.mktemp("outside")
    proc = bash(project, f"echo x > {outside}/.env")
    assert proc.returncode == 0, proc.stderr


def test_a_cd_out_of_the_project_is_followed(
    project: Project, tmp_path_factory: pytest.TempPathFactory
) -> None:
    outside = tmp_path_factory.mktemp("outside")
    proc = bash(project, f"cd {outside} && echo x > .env")
    assert proc.returncode == 0, proc.stderr


def test_globs_are_matched_against_the_files_they_name(project: Project) -> None:
    project.write(".env.local", "KEY=1\n")
    proc = bash(project, "rm .env*")
    assert proc.returncode == 2
    assert proc.stderr.startswith(".env.local is protected (")
    project.write("api/keys/a.txt", "k\n")
    proc = bash(project, "rm -f api/keys/*.txt")
    assert proc.stderr.startswith("api/keys/a.txt is protected (")


def reviewer(
    project: Project, command: str, agent: str = "principles-reviewer"
) -> subprocess.CompletedProcess[str]:
    return project.run_hook(
        "guard_bash.py",
        {
            "tool_name": "Bash",
            "tool_input": {"command": command},
            "agent_id": "a1",
            "agent_type": agent,
        },
    )


@pytest.mark.parametrize(
    "command",
    [
        "python3 .claude/alpha/hooks/review.py brief",
        "git diff HEAD -- api",
        "git log --oneline -5",
        "git show HEAD:api/src/x.py",
        "git status --short 2>/dev/null",
        "cat api/src/x.py | head -20",
    ],
)
def test_the_reviewer_may_read(project: Project, command: str) -> None:
    proc = reviewer(project, command)
    assert proc.returncode == 0, (command, proc.stderr)


@pytest.mark.parametrize(
    "command",
    [
        "echo ok > notes.md",
        "sed -i 's/a/b/' api/src/x.py",
        "git commit -qm 'fix: X'",
        "git stash",
        "git checkout -- api/src/x.py",
        "rm api/src/x.py",
    ],
)
def test_the_reviewer_may_not_change_anything(project: Project, command: str) -> None:
    proc = reviewer(project, command)
    assert proc.returncode == 2, command
    assert "principles-reviewer only reads" in proc.stderr


def test_R30_the_consistency_reviewer_only_reads(project: Project) -> None:
    agent = "consistency-reviewer"
    for command in (
        "git rev-parse 'HEAD^{tree}'",
        "git show 'HEAD:docs/our guide.md'",
        "cat .claude/alpha/state/consistency.json",
    ):
        proc = reviewer(project, command, agent)
        assert proc.returncode == 0, (command, proc.stderr)
    for command in ("echo ok > notes.md", "git commit -qm 'fix: X'"):
        proc = reviewer(project, command, agent)
        assert proc.returncode == 2, command
        assert "The consistency-reviewer only reads: it may run git diff" in proc.stderr


@pytest.mark.parametrize("agent", [None, "principles-reviewer", "x"])
@pytest.mark.parametrize("script", ["review_record", "consistency_record"])
def test_R26_only_claude_code_runs_a_record_hook(
    project: Project, script: str, agent: str | None
) -> None:
    path = f".claude/alpha/hooks/{script}.py"

    def run(command: str) -> subprocess.CompletedProcess[str]:
        if agent:
            return reviewer(project, command, agent)
        return bash(project, command)

    for command in (
        f"echo '{{}}' | python3 {path}",
        f"python3 {path} < /tmp/x.json",
        f"cd .claude/alpha/hooks && python3.12 -u -W ignore ./{script}.py",
        f"PYTHONPATH=.claude/alpha/hooks python3 -m {script}",
        f"/usr/bin/env python3 {project.root}/{path}",
        f'uv run python "$CLAUDE_PROJECT_DIR"/{path}',
        f"timeout 5 uv run {path}",
        f"./{path}",
    ):
        proc = run(command)
        assert proc.returncode == 2, command
        assert "only Claude Code runs it" in proc.stderr
    for command in (
        f"cat {path}",
        f"git log --oneline -- {path}",
        f"grep -n python3 {path}",
        f"python3 -m py_compile {path}",
        f"uv run pytest tests/test_{script}.py",
        f"uv run ruff check {path}",
    ):
        proc = run(command)
        assert proc.returncode == 0, (command, proc.stderr)


def test_empty_quoted_argument_does_not_split_the_command(project: Project) -> None:
    proc = bash(project, "git commit -m '' --no-verify")
    assert proc.returncode == 2
    assert NO_VERIFY in proc.stderr


@pytest.mark.parametrize(
    "command",
    [
        "cat > docs/setup.md <<'EOF'\nRun:\ncp .env.example .env\nEOF",
        "cat > notes.md <<EOF\necho KEY=1 > .env\nEOF",
        "git commit -F - <<'EOF'\nfix: X\n\nrm api/uv.lock was wrong\nEOF",
        "git commit -F - <<'EOF'\nfix: Don't use git commit --no-verify\nEOF",
        "cat <<-EOF > docs/x.md\n\trm .env\n\tEOF\necho done",
    ],
)
def test_heredoc_text_is_not_a_command(project: Project, command: str) -> None:
    proc = bash(project, command)
    assert proc.returncode == 0, (command, proc.stderr)


def test_the_heredoc_line_itself_is_still_checked(project: Project) -> None:
    proc = bash(project, "cat > .env <<'EOF'\nKEY=1\nEOF")
    assert proc.returncode == 2
    assert proc.stderr.startswith(".env is protected (")
    proc = bash(project, "cat <<'EOF' | git commit -F - --no-verify\nx\nEOF")
    assert proc.returncode == 2


def committed(project: Project) -> None:
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "chore: Base")
    mark_reviewed(project)


def published(project: Project) -> None:
    """main as the remote has it: HEAD, for the branch to leave from."""
    project.git("update-ref", "refs/remotes/origin/main", "HEAD")


def commit_change(project: Project, rel: str = "api/src/x.py") -> None:
    project.write(rel, "x = 1\n")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "feat: Add x")


@pytest.mark.parametrize(
    "command",
    [
        "git push",
        "git push --dry-run origin main",
        "git push origin HEAD:main",
        "gh pr merge --squash --auto",
        "gh --repo=owner/repo pr merge",
        "gh pr merge -R owner/repo --squash",
    ],
)
def test_unreviewed_work_does_not_reach_main(project: Project, command: str) -> None:
    project.git("checkout", "-q", "-B", "main")
    committed(project)
    published(project)
    commit_change(project)
    proc = bash(project, command)
    assert proc.returncode == 2
    assert proc.stderr.startswith(
        "Nothing reaches main unreviewed: run the principles-reviewer agent "
        "first (1 file changed since the last review)."
    )


@pytest.mark.parametrize(
    "command",
    [
        "git push",
        "git push -u origin topic",
        "git push --force-with-lease origin HEAD",
        "gh pr create --fill",
        "gh pr new --fill",
    ],
)
def test_a_feature_branch_is_pushed_before_its_review(
    project: Project, command: str
) -> None:
    committed(project)
    project.git("checkout", "-q", "-b", "topic")
    project.write("api/src/x.py", "x = 1\n")
    assert bash(project, command).returncode == 0, command


def test_push_allowed_right_after_a_clean_review(project: Project) -> None:
    committed(project)
    project.write("api/src/x.py", "x = 1\n")
    mark_reviewed(project)
    assert project.run_tests().returncode == 0
    assert bash(project, "git push").returncode == 0


def test_push_all_from_mains_checkout_passes(project: Project) -> None:
    project.git("checkout", "-q", "-B", "main")  # and no master branch
    committed(project)
    project.write("api/src/x.py", "x = 1\n")
    mark_reviewed(project)
    assert project.run_tests().returncode == 0
    proc = bash(project, "git push --all origin")
    assert proc.returncode == 0, proc.stderr


def test_R22_main_waits_for_a_test_pass(project: Project) -> None:
    committed(project)
    published(project)
    project.write("api/src/x.py", "x = 1\n")
    mark_reviewed(project)
    proc = bash(project, "git push")
    assert proc.returncode == 2
    assert proc.stderr.startswith(
        "Nothing reaches main untested: the tests of api haven't passed on the "
        "files as they are now. Run python3 .claude/alpha/hooks/stop_checks.py tests"
    )
    assert project.run_tests().returncode == 0
    assert bash(project, "git push").returncode == 0
    project.write("api/src/x.py", "x = 2\n")
    mark_reviewed(project)
    assert bash(project, "git push").returncode == 2  # tested files changed


def test_R22_a_test_pass_is_void_after_the_test_command_changes(
    project: Project,
) -> None:
    committed(project)
    published(project)
    project.write("api/src/x.py", "x = 1\n")
    mark_reviewed(project)
    assert project.run_tests().returncode == 0
    assert bash(project, "git push").returncode == 0
    project.set_commands("api", test='python3 -B -c "import sys; sys.exit(0)"')
    mark_reviewed(project)
    untested = stop_checks.untested_problem(project.root, project.principles())
    assert untested is not None and "the tests of api haven't passed" in untested
    proc = bash(project, "git push")
    assert proc.returncode == 2
    assert proc.stderr.startswith("Nothing reaches main untested: the tests of api")


def test_a_failing_suite_keeps_main_closed(project: Project) -> None:
    project.set_commands("api", test="python3 -c 'raise SystemExit(1)'")
    committed(project)
    published(project)
    project.write("api/src/x.py", "x = 1\n")
    mark_reviewed(project)
    assert project.run_tests().returncode == 1
    proc = bash(project, "git push")
    assert proc.returncode == 2
    assert "Nothing reaches main untested" in proc.stderr


def test_open_findings_block_the_push(project: Project) -> None:
    committed(project)
    published(project)
    commit_change(project)
    finding = {
        "id": "F-abc123",
        "name": "unused-import",
        "principle": "p",
        "file": "f",
        "line": 1,
        "problem": "x",
        "fix": "y",
        "status": "open",
    }
    review.write_note(
        project.root,
        review.tree_of(project.root, "HEAD"),
        {"kind": "review", "branch": "", "base": "", "findings": [finding]},
    )
    proc = bash(project, "git push")
    assert proc.returncode == 2
    assert "F-abc123 (unused-import)" in proc.stderr


def test_other_git_commands_ignore_review_debt(project: Project) -> None:
    committed(project)
    project.write("api/src/x.py", "x = 1\n")
    for command in ("git status", "git commit -m 'feat: X'", "gh pr view"):
        assert bash(project, command).returncode == 0, command


STATE_MESSAGE = "alpha's hooks keep their state there"


@pytest.mark.parametrize(
    "command",
    [
        "echo '{}' > .claude/alpha/state/waivers.json",
        "rm .claude/alpha/state/waivers.json",
        "rm -rf .claude",
        "rm -rf .claude/alpha",
        "sed -i '' 's/false/true/' .claude/alpha/state/waivers.json",
    ],
)
def test_the_review_state_is_not_writable_from_bash(
    project: Project, command: str
) -> None:
    proc = bash(project, command)
    assert proc.returncode == 2, (command, proc.stderr)
    assert STATE_MESSAGE in proc.stderr


def test_plain_git_clean_and_reading_the_state_pass(project: Project) -> None:
    assert bash(project, "git clean -fd").returncode == 0
    assert bash(project, "cat .claude/alpha/state/waivers.json").returncode == 0


@pytest.mark.parametrize(
    "command",
    [
        "git add api/app/main.py docs/guide/upload.md",
        "git add -p api/app/main.py",
        "git add docs/.",
        "git commit -m x",
        "git commit -m 'add -a flag' api/app/main.py",
        "git commit -ma",
        "git reset",
        "git reset HEAD~1",
        "git reset --soft HEAD~1",
        "git checkout main",
        "git checkout -b topic",
        "git checkout docs/alpha/principles.toml",
        "git add -A",
        "git commit -am x",
        "git stash",
        "git checkout .",
        "git clean -fdx",
        "git checkout 1a2b3c -- api/migrations/0001_create_uploads.sql",
        "git restore api/app/main.py",
        "git restore --staged .",
        "git stash list",
        "git stash show -p",
    ],
)
def test_commands_that_name_their_files_pass(project: Project, command: str) -> None:
    mark_reviewed(project)
    proc = bash(project, command)
    assert proc.returncode == 0, (command, proc.stderr)


WIRING = "only /alpha:hooks-off"


@pytest.mark.parametrize(
    "command",
    [
        "echo '{}' > .claude/settings.json",
        "rm .claude/settings.json",
        "cp /tmp/x .claude/settings.local.json",
        "mv .claude/settings.json /tmp/x",
        "tee .claude/settings.json < /tmp/x",
        "truncate -s 0 .claude/settings.json",
        "sed -i '' 's/alpha/x/' .claude/settings.json",
        "perl -i -pe 's/alpha/x/' .claude/settings.json",
        "ln -sf /tmp/x .claude/settings.json",
        "install /tmp/x .claude/settings.json",
        "rm .claude/alpha/hooks/stop_checks.py",
        "echo exit > .claude/alpha/hooks/guard_bash.py",
        "rm docs/alpha/principles.toml",
        "mv docs/alpha/principles.toml /tmp",
        "git rm .claude/settings.json",
        "git rm -r .claude/alpha",
        "git mv docs/alpha/principles.toml docs/old.toml",
        "git checkout HEAD~1 -- .claude/settings.json",
        "git restore --source=HEAD~1 .claude/alpha/hooks/guard_bash.py",
        "git config core.hooksPath /dev/null",
        "git config --unset core.hooksPath",
    ],
)
def test_R17_shell_ways_to_switch_the_hooks_off_are_blocked(
    project: Project, command: str
) -> None:
    proc = bash(project, command)
    assert proc.returncode == 2, (command, proc.stderr)
    assert "/alpha:hooks-off" in proc.stderr


def test_R17_the_guard_holds_without_the_principles_file(project: Project) -> None:
    (project.root / "docs" / "alpha" / "principles.toml").unlink()
    (project.root / ".claude" / "alpha" / "hooks").mkdir(parents=True, exist_ok=True)
    proc = bash(project, "rm .claude/settings.json")
    assert proc.returncode == 2 and WIRING in proc.stderr


RESTORE = f"git checkout HEAD -- {PRINCIPLES}"


def test_R17_the_guards_hold_with_an_invalid_principles_file(
    unreadable: Project,
) -> None:
    for command, needle in (
        ("rm .claude/settings.json", WIRING),
        ("echo x > .claude/alpha/hooks/stop_checks.py", WIRING),
        (f"rm {PRINCIPLES}", WIRING),
        (f"git checkout HEAD~1 -- {PRINCIPLES}", WIRING),
        ("git checkout HEAD -- .claude/settings.json", WIRING),
        (f"git checkout HEAD -- {PRINCIPLES} .claude/settings.json", WIRING),
        (f"git restore --source=HEAD --source=old {PRINCIPLES}", WIRING),
        (f"git restore --source=old HEAD {PRINCIPLES}", WIRING),
        (f"git restore -s old --source=HEAD {PRINCIPLES}", WIRING),
        ("git commit --no-verify -m x", NO_VERIFY),
        ("git config core.hooksPath /dev/null", HOOKS_CONFIG),
    ):
        proc = bash(unreadable, command)
        assert proc.returncode == 2 and needle in proc.stderr, (command, proc.stderr)
    for command in ("ls", "git commit -m x", "echo x > api/src/app.py"):
        proc = bash(unreadable, command)
        assert proc.returncode == 0 and proc.stderr == "", (command, proc.stderr)


def test_R22_no_readable_principles_file_blocks_the_merge(unreadable: Project) -> None:
    unreadable.git("switch", "-q", "-c", "topic")
    for command in ("git push origin HEAD:main", "gh pr merge"):
        proc = bash(unreadable, command)
        assert proc.returncode == 2, (command, proc.stderr)
        assert f"alpha can't read {PRINCIPLES}" in proc.stderr
        assert RESTORE in proc.stderr
        assert "merge main in" in proc.stderr
    proc = bash(unreadable, "git push origin topic")
    assert proc.returncode == 0, proc.stderr


@pytest.mark.parametrize(
    "command",
    [
        RESTORE,
        f"git checkout -- {PRINCIPLES}",
        f"git restore {PRINCIPLES}",
        f"git restore --source=HEAD {PRINCIPLES}",
        f"git restore --staged --worktree --source HEAD {PRINCIPLES}",
    ],
)
@pytest.mark.parametrize(
    "unreadable", ["missing", "conflict", "no-permission"], indirect=True
)
def test_R17_a_principles_file_that_cant_be_read_is_restored(
    unreadable: Project, command: str
) -> None:
    proc = bash(unreadable, command)
    assert proc.returncode == 0, proc.stderr
    unreadable.git(*command.split()[1:])
    assert unreadable.principles()["schema"] == 1


def test_R17_a_readable_principles_file_is_never_taken_from_a_revision(
    project: Project,
) -> None:
    proc = bash(project, RESTORE)
    assert proc.returncode == 2 and WIRING in proc.stderr


def test_R17_alpha_hooks_off_passes_the_guard(project: Project) -> None:
    proc = bash(project, "/plugins/alpha/bin/alpha hooks off .")
    assert proc.returncode == 0, proc.stderr


NOTES = "alpha's review notes are written only by its review hooks"


@pytest.mark.parametrize(
    "command",
    [
        "git notes --ref=alpha-review add -m x HEAD",
        "git notes --ref alpha-review edit HEAD",
        "git notes --ref=refs/notes/alpha-review remove HEAD",
        "git notes --ref=alpha-review copy a b",
        "git notes --ref=alpha-review merge other",
        "GIT_NOTES_REF=refs/notes/alpha-review git notes add -m x HEAD",
        "git update-ref refs/notes/alpha-review HEAD",
    ],
)
def test_R26_writing_review_notes_is_blocked(project: Project, command: str) -> None:
    proc = bash(project, command)
    assert proc.returncode == 2, (command, proc.stderr)
    assert NOTES in proc.stderr


@pytest.mark.parametrize(
    "command",
    [
        "git push origin refs/notes/alpha-review",
        "git push origin 'refs/notes/*:refs/notes/*'",
        "git push --mirror origin",
        "git fetch origin refs/notes/alpha-review:refs/notes/alpha-review",
    ],
)
def test_R26_moving_review_notes_between_clones_is_blocked(
    project: Project, command: str
) -> None:
    proc = bash(project, command)
    assert proc.returncode == 2, (command, proc.stderr)
    assert NOTES in proc.stderr


@pytest.mark.parametrize(
    "command",
    [
        "git notes --ref=alpha-review show HEAD",
        "git notes --ref=alpha-review list",
        "git push origin refs/notes/alpha-rendered",
    ],
)
def test_reading_review_notes_passes(project: Project, command: str) -> None:
    proc = bash(project, command)
    assert NOTES not in proc.stderr, command


def test_main_gets_only_the_head_its_gates_judged(project: Project) -> None:
    """A push to main from another branch's checkout would send work the
    review and test gates never looked at."""
    project.git("checkout", "-q", "-B", "main")
    committed(project)
    published(project)
    project.git("switch", "-q", "-c", "topic")
    commit_change(project)
    project.git("switch", "-q", "main")
    proc = bash(project, "git push origin topic:main")
    assert proc.returncode == 2
    assert "Push main from the checkout where it is checked out" in proc.stderr


def test_fetching_every_note_is_blocked(project: Project) -> None:
    proc = bash(project, "git fetch origin 'refs/notes/*:refs/notes/*'")
    assert proc.returncode == 2 and NOTES in proc.stderr


def test_R40_a_bash_call_touches_the_heartbeat(project: Project) -> None:
    """Every agent's Bash call keeps a run live, so a reviewer at work for 20
    minutes doesn't read as stopped; a call the guard blocks counts too."""
    heartbeat = project.write(".claude/alpha/notes/heartbeat", "orchestrator: abc\n")
    for command, code in (("ls", 0), ("git push --force", 2)):
        an_hour_ago = time.time() - 3600
        os.utime(heartbeat, (an_hour_ago, an_hour_ago))
        assert bash(project, command).returncode == code
        assert abs(heartbeat.stat().st_mtime - time.time()) < 5, command
        assert heartbeat.read_text() == "orchestrator: abc\n"
    heartbeat.unlink()
    assert bash(project, "ls").returncode == 0
    assert not heartbeat.exists()


def by_agent(
    project: Project, command: str, agent: str | None, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    payload: dict[str, object] = {
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "cwd": str(cwd or project.root),
    }
    if agent is not None:
        payload["agent_id"] = agent
    return project.run_hook("guard_bash.py", payload)


def test_R21_a_subagent_never_writes_claude_settings_from_the_shell(
    project: Project, isolated_home: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """A subagent's Edit of a settings file was refused, but an echo, cp, ln
    or tee to the user's own settings, or to a checkout's outside this one,
    went through the command guard unchecked."""
    outside = tmp_path_factory.mktemp("other-checkout")
    user = isolated_home / ".claude"
    blocked = [
        ("echo '{}' > ~/.claude/settings.json", None, user / "settings.json"),
        ("cp x.json ~/.claude.json", None, isolated_home / ".claude.json"),
        ('cp x.json "$HOME/.claude.json"', None, isolated_home / ".claude.json"),
        ("jq . a > $HOME/.claude.json", None, isolated_home / ".claude.json"),
        ('cd "$HOME" && cp x.json .claude.json', None, isolated_home / ".claude.json"),
        ("cd $HOME && echo x > .claude.json", None, isolated_home / ".claude.json"),
        (
            "ln -sf /tmp/x ~/.claude/settings.local.json",
            None,
            user / "settings.local.json",
        ),
        (
            f"tee {outside}/.claude/settings.local.json < /dev/null",
            None,
            outside / ".claude/settings.local.json",
        ),
        (
            "printf x >> .claude/settings.json",
            outside,
            outside / ".claude/settings.json",
        ),
        (
            f"cd {outside} && cat a > .claude/Settings.json",
            None,
            outside / ".claude/Settings.json",
        ),
        ("sed -i '' s/a/b/ ~/.claude/settings.json", None, user / "settings.json"),
    ]
    for command, cwd, named in blocked:
        proc = by_agent(project, command, "a1", cwd)
        assert proc.returncode == 2, (command, proc.stderr)
        assert f"Claude Code's settings ({named})" in proc.stderr, (
            command,
            proc.stderr,
        )
        assert "MCP approvals" in proc.stderr, command
    passing = [
        ("echo '{}' > ~/.claude.json", None),
        ("echo '{}' > ~/.claude.json", ""),
        ("cat ~/.claude/settings.json", "a1"),
        (f"echo '{{}}' > {outside}/.mcp.json", "a1"),
        (f"echo x > {outside}/.vscode/settings.json", "a1"),
    ]
    for command, agent in passing:
        proc = by_agent(project, command, agent)
        assert proc.returncode == 0, (command, agent, proc.stderr)


NOT_A_REPOSITORY = "echo 'fatal: not a git repository' >&2; exit 128"


def bash_with_git(
    project: Project, command: str, answer: str
) -> subprocess.CompletedProcess[str]:
    """The guard's answer to `command` where git runs the shell line `answer`
    first."""
    folder = project.root.parent / f"{project.root.name}-bin"
    return project.run_hook(
        "guard_bash.py",
        {"tool_name": "Bash", "tool_input": {"command": command}},
        env={"PATH": stub_git(folder, answer)},
    )


@pytest.mark.parametrize(
    ("command", "unanswered"),
    [
        ("git push", "which branch is checked out"),
        ("git push origin HEAD", "which branch is checked out"),
        ("git push origin topic:HEAD", "which branch is checked out"),
        ("git push origin main", "which branch origin/HEAD names"),
        ("git push origin trunk", "which branch origin/HEAD names"),
        ("git push --all", "which branch origin/HEAD names"),
        ("git push --force-with-lease", "which branch is checked out"),
        ("git push --force-with-lease origin main", "which branch origin/HEAD names"),
        ("git commit --amend", "which commit HEAD names"),
        ("gh pr merge", "which branch is checked out"),
        ("gh pr merge topic", "which checkout has topic"),
    ],
)
def test_R21_a_git_that_cant_answer_refuses(
    project: Project, command: str, unanswered: str
) -> None:
    proc = bash_with_git(project, command, NOT_A_REPOSITORY)
    assert proc.returncode == 2
    assert f"git can't tell alpha {unanswered}" in proc.stderr
    assert "fatal: not a git repository" in proc.stderr
    assert f" in {project.root} to see git's error" in proc.stderr


def test_R21_exit_1_is_an_answer_only_where_git_means_no(project: Project) -> None:
    """macOS's git exits 1 when its developer tools are gone."""
    proc = bash_with_git(project, "git push", "exit 1")
    assert proc.returncode == 2
    assert "git can't tell alpha which branch is checked out (it exited 1)" in (
        proc.stderr
    )


@pytest.mark.parametrize(
    ("command", "question", "unanswered"),
    [
        ("git push origin main", "refs/heads/main|main", "which commit main names"),
        ("git push --all", "refs/heads/main", "which commit main names"),
        ("git commit --amend", "--contains", "which remote branches hold HEAD"),
    ],
)
def test_R21_one_question_git_cant_answer_refuses(
    project: Project, command: str, question: str, unanswered: str
) -> None:
    """The answers before it came: a repository with a damaged object."""
    project.git("checkout", "-q", "-B", "main")
    committed(project)
    proc = bash_with_git(project, command, failing_on(question))
    assert proc.returncode == 2
    assert f"git can't tell alpha {unanswered}" in proc.stderr
    assert "fatal: bad object" in proc.stderr


@pytest.mark.parametrize(
    ("command", "unanswered"),
    [
        ("git push", "which branch is checked out"),
        ("git push --force-with-lease", "which branch is checked out"),
        ("git commit --amend", "which commit HEAD names"),
    ],
)
def test_R21_a_git_that_hangs_or_is_missing_refuses(
    project: Project,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
    unanswered: str,
) -> None:
    monkeypatch.setattr(_common, "GIT_TIMEOUT", 0.5)
    folder = project.root.parent / f"{project.root.name}-bin"
    for path in (stub_git(folder, "exec sleep 30"), str(project.root / "nowhere")):
        monkeypatch.setenv("PATH", path)
        with pytest.raises(SystemExit) as e:
            guard_bash.check_command(command, project.root, here=project.root)
        assert e.value.code == 2
        err = capsys.readouterr().err
        assert f"git can't tell alpha {unanswered}" in err
        assert "missing, or didn't finish in 0.5 s" in err


@pytest.mark.parametrize(
    "command",
    [
        "git status",
        "git commit -m 'feat: Add x'",
        "git fetch origin",
        "git rebase main",
        "git reset --hard",
        "gh pr view 12",
        "ls",
    ],
)
def test_R21_commands_that_need_no_answer_pass_without_git(
    project: Project, command: str
) -> None:
    proc = bash_with_git(project, command, NOT_A_REPOSITORY)
    assert proc.returncode == 0, proc.stderr


@pytest.mark.parametrize(
    "command",
    [
        "git push",
        "git push origin HEAD",
        "git push origin topic",
        "git push --force-with-lease",
        "git commit --amend -m x",
    ],
)
@pytest.mark.parametrize("state", ["no-commits", "no-origin-head", "detached"])
def test_R21_a_plain_no_from_git_refuses_nothing(
    project: Project, command: str, state: str
) -> None:
    project.git("checkout", "-q", "-b", "topic")
    if state != "no-commits":
        project.git("commit", "-q", "--allow-empty", "-m", "chore: Base")
    if state == "detached":
        project.git("checkout", "-q", "--detach")
    proc = bash(project, command)
    assert proc.returncode == 0, proc.stderr


@pytest.mark.parametrize("commits", [0, 1])
def test_R21_a_source_that_doesnt_exist_is_not_head(
    project: Project, commits: int
) -> None:
    for _ in range(commits):
        project.git("commit", "-q", "--allow-empty", "-m", "chore: Base")
    proc = bash(project, "git push origin gone:main")
    assert proc.returncode == 2
    assert "git push sends gone to main" in proc.stderr


def test_R21_an_amend_waits_for_a_large_history(
    project: Project,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Which remote branches hold HEAD took git 20 s on a million commits."""
    project.git("checkout", "-q", "-B", "main")
    committed(project)
    published(project)
    monkeypatch.setattr(_common, "GIT_TIMEOUT", 2)
    slow = 'case "$*" in *--contains*) sleep 3;; esac'
    folder = project.root.parent / f"{project.root.name}-bin"
    monkeypatch.setenv("PATH", stub_git(folder, slow))
    with pytest.raises(SystemExit):
        guard_bash.check_command("git commit --amend", project.root, project.root)
    assert "HEAD is already on origin/main" in capsys.readouterr().err


@pytest.mark.parametrize(
    "refspec",
    [
        "refs/heads/*:refs/heads/*",
        "+refs/heads/*:refs/heads/*",
        "refs/heads/*",
        "refs/heads/m*:refs/heads/m*",
        "refs/*:refs/*",
        "refs/heads/feat/*:refs/heads/*",
    ],
)
def test_R21_a_wildcard_that_reaches_main_is_a_push_to_main(
    project: Project, refspec: str
) -> None:
    project.git("checkout", "-q", "-B", "main")
    committed(project)
    published(project)
    project.git("switch", "-q", "-c", "feat/main")
    commit_change(project)
    assert bash(project, "git push --all origin").returncode == 2
    proc = bash(project, f"git push origin '{refspec}'")
    assert proc.returncode == 2, proc.stderr
    lease = bash(project, f"git push --force-with-lease origin '{refspec}'")
    assert lease.returncode == 2


def test_R21_a_wildcard_sends_main_from_its_own_source(project: Project) -> None:
    """On main, reviewed and tested, every branch may go as with --all, but not
    another branch as main."""
    project.git("checkout", "-q", "-B", "main")
    committed(project)
    mark_reviewed(project)
    assert project.run_tests().returncode == 0
    every = bash(project, "git push origin 'refs/heads/*:refs/heads/*'")
    assert every.returncode == 0, every.stderr
    project.git("branch", "feat/main", "HEAD~1")
    proc = bash(project, "git push origin 'refs/heads/feat/*:refs/heads/*'")
    assert proc.returncode == 2
    assert "git push sends refs/heads/feat/main to main" in proc.stderr


@pytest.mark.parametrize(
    "refspec",
    [
        "refs/heads/feat/*:refs/heads/feat/*",
        "refs/tags/*:refs/tags/*",
        "refs/heads/*:refs/heads/backup/*",
        "refs/heads/*:refs/heads/*-old",
    ],
)
def test_R21_a_wildcard_that_misses_main_passes(project: Project, refspec: str) -> None:
    project.git("checkout", "-q", "-B", "main")
    committed(project)
    published(project)
    project.git("switch", "-q", "-c", "feat/main")
    commit_change(project)
    for command in ("git push", "git push --force-with-lease"):
        proc = bash(project, f"{command} origin '{refspec}'")
        assert proc.returncode == 0, proc.stderr


def test_R21_a_matching_push_is_a_push_of_every_branch(project: Project) -> None:
    """A bare `:` sends each branch both sides have, main included."""
    project.git("checkout", "-q", "-B", "main")
    committed(project)
    published(project)
    project.git("switch", "-q", "-c", "topic")
    commit_change(project)
    for command in ("git push origin :", "git push origin topic :"):
        proc = bash(project, command)
        assert proc.returncode == 2, command
        assert "git push sends main to main" in proc.stderr
    forced = bash(project, "git push origin +:")
    assert forced.returncode == 2
    assert "git push +: overwrites the remote branch" in forced.stderr
    assert guard_bash.pushed_to(project.root, ["origin", "+:"]) is None
    assert guard_bash.main_sources(project.root, ["origin", "+:"]) == ["main"]
    lease = bash(project, "git push --force-with-lease origin :")
    assert lease.returncode == 2
    assert "would rewrite the main branch" in lease.stderr
    assert bash(project, "git push origin :feat/x").returncode == 0
    assert bash(project, "git push -o : origin topic").returncode == 0


def test_R21_a_reviewed_main_may_go_with_every_matching_branch(
    project: Project,
) -> None:
    project.git("checkout", "-q", "-B", "main")
    committed(project)
    assert project.run_tests().returncode == 0
    project.git("branch", "topic")
    proc = bash(project, "git push origin :")
    assert proc.returncode == 0, proc.stderr
