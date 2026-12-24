"""alpha purge on real repositories (spec,
R18 (purge-removes-alpha))."""

import json
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest
from helpers import (
    EXISTING,
    RETIRED_SKILL,
    SCENARIOS,
    TODAY,
    add_packages,
    adoption_answers,
    clone_component,
    existing_repo,
    generated_repo,
    git,
    install,
    install_calling_crates,
    place_python_monorepo,
    place_typescript_monorepo,
    repo_with_a_retired_copy,
    run_cli,
    set_kit_version,
)

from alpha.cli import PLUGIN_ROOT
from alpha.defaults import Source
from alpha.generate import copied_files, load_project_principles
from alpha.gitops import UPDATE_STATE, commit
from alpha.owners import row_of
from alpha.purge import plan
from alpha.records import read_installed
from alpha.rendered import find_base, record, write_tree
from alpha.status import status

ALPHA_PATHS = (".claude/alpha/", "docs/alpha/")
KEPT_FILES_ALPHA_WROTE = (
    "CLAUDE.md",
    "CONTRIBUTING.md",
    "README.md",
    "_typos.toml",
    ".rumdl.toml",
    "lychee.toml",
    "mise.toml",
    ".github/workflows/ci.yml",
    ".github/workflows/scheduled.yml",
    ".gitignore",
)


def install_and_commit(repo: Path) -> None:
    """alpha's files on an existing repo, its proposals for the repo's own
    dropped."""
    install(repo)
    shutil.rmtree(repo / ".claude/alpha/state/update", ignore_errors=True)
    commit(repo, load_project_principles(repo), [])


def changed_in_head(repo: Path) -> set[str]:
    return set(git(repo, "show", "--name-only", "--format=", "HEAD").splitlines())


def hooks_path(repo: Path) -> str | None:
    done = subprocess.run(
        ["git", "config", "--get", "core.hooksPath"],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip() if done.returncode == 0 else None


def refs(repo: Path) -> str:
    return git(repo, "for-each-ref", "--format=%(refname)")


@pytest.fixture
def project(tmp_path: Path, git_env: None) -> Path:
    return generated_repo(tmp_path / "p", "web-ts-plus-python-api")


def test_R18_purge_removes_alpha_in_one_commit(project: Path) -> None:
    skill = project / ".claude/skills/commit/SKILL.md"
    skill.write_text(skill.read_text() + "\nOur own note.\n")
    spec = project / "docs/alpha/specification.md"
    spec.write_text(spec.read_text() + "\nHand-written.\n")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "docs: Add our notes")
    before = git(project, "rev-parse", "HEAD")
    assert "refs/alpha/rendered" in refs(project)
    done = run_cli("purge", str(project), "--trailer", "Reviewed-by: Dana")
    assert done.returncode == 0, done.stderr
    assert git(project, "rev-parse", "HEAD~1") == before
    assert git(project, "log", "-1", "--format=%s") == "chore: Remove alpha"
    assert "Reviewed-by: Dana" in git(project, "log", "-1", "--format=%b")
    for gone in (".claude/alpha", "docs/alpha", ".claude/agents", ".claude/skills"):
        assert not (project / gone).exists(), gone
    assert not (project / ".claude").exists()  # nothing of the user's was in it
    assert not (project / ".claude/settings.json").exists()  # only alpha's entries
    assert hooks_path(project) is None
    assert git(project, "status", "--porcelain") == ""
    assert "alpha" not in refs(project)
    leftover = subprocess.run(
        ["git", "config", "--get-all", "notes.rewriteRef"],
        cwd=project,
        capture_output=True,
        text=True,
    )
    assert "alpha" not in leftover.stdout
    changed = changed_in_head(project)
    assert {
        ".claude/skills/commit/SKILL.md",
        "docs/alpha/specification.md",
        ".claude/settings.json",
        "CLAUDE.md",
        "mise.toml",
    } <= changed
    assert all(
        p.startswith((*ALPHA_PATHS, ".claude/")) or p in KEPT_FILES_ALPHA_WROTE
        for p in changed
    ), changed
    gone = "are gone: consistency, migrations, duplication, dead-code, review-dates."
    assert gone in done.stdout
    assert "review-dates" not in (project / "CONTRIBUTING.md").read_text()
    assert "xargs -0 -r betterleaks dir" in (project / "mise.toml").read_text()


def test_R18_purge_cleans_the_workflows_and_nothing_else_beside_them(
    project: Path,
) -> None:
    workflows = project / ".github/workflows"
    ci = workflows / "ci.yml"
    last = '      - name: "Checks left the tree unchanged"\n'
    step = '      - name: "review dates"\n        run: "mise run check:review-dates"\n'
    ci.write_text(ci.read_text().replace(last, step + last, 1))
    readme = "# Our workflows\n\n- mise run check:review-dates\n  needs the network.\n"
    (workflows / "README.md").write_text(readme)
    png = b"\x89PNG\r\n\x1a\n\xff\xfe"
    (workflows / "diagram.png").write_bytes(png)
    git(project, "add", ".github/workflows")
    git(project, "commit", "-q", "-m", "ci: Check review dates on every push")
    done = run_cli("purge", str(project))
    assert done.returncode == 0, done.stderr
    assert "check:review-dates" not in ci.read_text()
    assert (workflows / "README.md").read_text() == readme
    assert (workflows / "diagram.png").read_bytes() == png


def test_purge_over_a_broken_untracked_settings_json_names_purge(
    project: Path,
) -> None:
    git(project, "rm", "-q", "--cached", ".claude/settings.json")
    git(project, "commit", "-q", "-m", "chore: Stop tracking the settings")
    (project / ".claude/settings.json").write_text("{not json\n")
    head = git(project, "rev-parse", "HEAD")
    done = run_cli("purge", str(project))
    assert done.returncode == 1
    assert f'rerun "alpha purge {project}"' in done.stderr
    assert git(project, "rev-parse", "HEAD") == head
    assert git(project, "status", "--porcelain") == "?? .claude/settings.json"
    assert hooks_path(project) == ".claude/alpha/githooks"


def test_R18_purge_ignores_an_unreadable_lockfile(
    tmp_path: Path, git_env: None
) -> None:
    repo = generated_repo(tmp_path / "p", "rust-cli")
    (repo / "Cargo.lock").write_text("[[package\n")
    git(repo, "add", "Cargo.lock")
    git(repo, "commit", "-q", "-m", "build: Add a lockfile cargo can't read")
    done = run_cli("purge", str(repo))
    assert done.returncode == 0, done.stderr
    assert not (repo / ".claude/alpha").exists()
    assert not (repo / "docs/alpha").exists()


def test_R18_purge_keeps_a_component_under_claude_skills(
    tmp_path: Path, git_env: None
) -> None:
    repo = generated_repo(
        tmp_path / "p",
        "web-ts-plus-python-api",
        lambda data: clone_component(data, "api", "tool", ".claude/skills/tool"),
    )
    theirs = [
        p
        for p in git(repo, "ls-files", ".claude/skills/tool").splitlines()
        if p.startswith(".claude/skills/tool/")
    ]
    assert theirs
    done = run_cli("purge", str(repo))
    assert done.returncode == 0, done.stderr
    assert all((repo / p).is_file() for p in theirs), theirs
    assert not (repo / ".claude/skills/commit").exists()


def test_R18_no_kept_file_names_a_deleted_path(project: Path) -> None:
    tracked = set(git(project, "ls-files").splitlines())
    assert run_cli("purge", str(project)).returncode == 0
    deleted = tracked - set(git(project, "ls-files").splitlines())
    for rel in git(project, "ls-files").splitlines():
        text = (project / rel).read_text(errors="replace").replace("\\", "")
        assert not any(d in text for d in ALPHA_PATHS), rel
        assert not any(d in text for d in deleted if "/" in d), rel


def test_purge_names_a_kept_file_that_isnt_utf8(project: Path) -> None:
    readme = project / "README.md"
    readme.write_bytes(readme.read_bytes() + b"caf\xe9\n")
    git(project, "commit", "-qam", "docs: Add a Latin-1 line")
    done = run_cli("purge", str(project))
    assert done.returncode == 1
    assert "Traceback" not in done.stderr
    assert done.stderr.startswith(f"{readme} isn't UTF-8 text")


def test_R18_an_uncleanable_file_stops_purge(project: Path) -> None:
    mise = project / "mise.toml"
    text = mise.read_text()
    run = 'run = "python3 .claude/alpha/checks/review_dates.py"'
    task = f'[tasks."check:review-dates"]\n{run}\n\n'
    assert task in text
    inline = f'"check:review-dates" = {{ {run} }}\n'  # the same task, reformatted
    mise.write_text(text.replace(task, "").replace("[tasks]\n", f"[tasks]\n{inline}"))
    git(project, "commit", "-q", "-am", "build: Inline the review-dates task")
    head = git(project, "rev-parse", "HEAD")
    line = mise.read_text().splitlines().index(inline.rstrip()) + 1
    done = run_cli("purge", str(project))
    assert done.returncode == 1
    assert f"mise.toml:{line}" in done.stderr and "wrote nothing" in done.stderr
    assert git(project, "rev-parse", "HEAD") == head
    assert git(project, "status", "--porcelain") == ""
    assert hooks_path(project) == ".claude/alpha/githooks"


def test_R18_purge_commits_only_alphas_paths(project: Path) -> None:
    (project / "README.md").write_text("Our own README, not yet committed.\n")
    (project / "notes.txt").write_text("scratch\n")
    claude = project / "CLAUDE.md"
    claude.write_text(claude.read_text() + "\n- Uncommitted rule.\n")
    refused = run_cli("purge", str(project))
    assert refused.returncode == 1
    assert "CLAUDE.md has uncommitted changes" in refused.stderr
    assert (project / ".claude/alpha").is_dir()
    git(project, "checkout", "--", "CLAUDE.md")
    done = run_cli("purge", str(project))
    assert done.returncode == 0, done.stderr
    assert "README.md" not in changed_in_head(project)
    status = git(project, "status", "--porcelain").splitlines()
    assert sorted(s.strip() for s in status) == ["?? notes.txt", "M README.md"]


def test_R18_purge_keeps_the_repos_own_files(tmp_path: Path, git_env: None) -> None:
    own = "# Our committer\n\nWe commit our own way.\n"
    readme = EXISTING["README.md"] + "\nCommit with the committer agent.\n"
    repo = existing_repo(
        tmp_path / "repo",
        {**EXISTING, "README.md": readme, ".claude/agents/committer.md": own},
    )
    adoption_answers(repo)
    install(repo)
    # The user merges alpha's proposal for their committer by keeping theirs.
    shutil.rmtree(repo / ".claude/alpha/state/update", ignore_errors=True)
    (repo / ".claude/agents/committer.md").write_text(own)
    commit(repo, load_project_principles(repo), [])
    done = run_cli("purge", str(repo))
    assert done.returncode == 0, done.stderr
    assert (repo / ".claude/agents/committer.md").read_text() == own
    assert not (repo / ".claude/agents/principles-reviewer.md").exists()
    assert "Commit with the committer agent." in (repo / "README.md").read_text()


def test_R18_purge_deletes_what_the_table_deletes(
    tmp_path: Path, git_env: None
) -> None:
    own = "# Our committer\n\nWe commit our own way.\n"
    settings = {"permissions": {"allow": ["Bash(make *)"]}}
    repo = existing_repo(
        tmp_path / "repo",
        {
            **EXISTING,
            ".claude/agents/committer.md": own,
            ".claude/settings.json": json.dumps(settings),
        },
    )
    head = git(repo, "rev-parse", "HEAD")
    adoption_answers(repo, survey={"git": {"head": head}})
    install(repo)
    shutil.rmtree(repo / ".claude/alpha/state/update", ignore_errors=True)
    (repo / ".claude/agents/committer.md").write_text(own)
    commit(repo, load_project_principles(repo), [])
    installed = read_installed(repo)
    assert installed is not None
    preexisting = set(installed.preexisting)
    assert {".claude/agents/committer.md", ".claude/settings.json"} <= preexisting
    copies = copied_files(PLUGIN_ROOT)
    tracked = git(repo, "ls-files").splitlines()
    ways = {p: row_of(p, copies, preexisting).purge for p in tracked}
    assert ways["docs/alpha/specification.md"] == "rendered"
    deleted = [p for p in tracked if ways[p] in ("delete", "rendered")]
    p = plan(repo, PLUGIN_ROOT, Source(PLUGIN_ROOT, True), TODAY)
    assert list(p.deletions) == sorted(deleted)
    assert ".claude/agents/principles-reviewer.md" in p.deletions
    assert not preexisting & set(p.deletions)


TASK = "docs/alpha/features/2026-12-22-search"
TASK_TEXT = (
    "# Search\n\nMade by /alpha:brainstorm; `bin/alpha plan check` passes.\n"
    "Its ledger is under .claude/alpha/notes/, and docs/alpha/specification.md "
    "holds R1.\n\nSee [the plan](plan.md) and [R1](../../specification.md).\n"
)


def add(repo: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(repo, "add", "--", *files)
    git(repo, "commit", "-q", "-m", "docs: Add our own files")


def empty_folders(repo: Path) -> list[Path]:
    return [
        p
        for top in (repo / ".claude", repo / "docs")
        for p in top.rglob("*")
        if p.is_dir() and not any(p.iterdir())
    ]


@pytest.mark.parametrize("hooks", ["on", "off"])
@pytest.mark.parametrize("clone", [False, True])
def test_R18_purge_keeps_task_folders(
    project: Path, tmp_path: Path, clone: bool, hooks: str
) -> None:
    """In a clone of a project an older kit installed too, which has no render
    of alpha's to compare with."""
    kinds = ("features", "bug-fixes", "refactorings", "perf")
    tasks = {
        f"docs/alpha/{kind}/2026-12-22-search/{name}": TASK_TEXT
        for kind in kinds
        for name in ("specification.md", "plan.md")
    }
    rule = f"- Search works as {TASK}/plan.md says.\n"
    typos = (project / "_typos.toml").read_text()
    shown = typos.replace("extend-exclude = [", f'extend-exclude = ["{TASK}/", ', 1)
    claude = (project / "CLAUDE.md").read_text()
    add(project, {**tasks, "CLAUDE.md": claude + rule, "_typos.toml": shown})
    repo = project
    if clone:
        set_kit_version(project, "2.0.0")
        git(project, "commit", "-qam", "chore: Install with an older kit")
        repo = tmp_path / "clone"
        git(tmp_path, "clone", "-q", str(project), str(repo))
        assert "alpha" not in refs(repo)
    if hooks == "off":
        assert run_cli("hooks", "off", str(repo)).returncode == 0

    done = run_cli("purge", str(repo))
    assert done.returncode == 0, done.stderr
    assert "didn't write them: bug-fixes/, features/, perf/, refactor" in done.stdout
    left = git(repo, "ls-files", "docs/alpha", ".claude").splitlines()
    assert left == sorted(tasks)
    assert {rel: (repo / rel).read_text() for rel in tasks} == tasks
    assert (repo / "CLAUDE.md").read_text().endswith(rule)
    assert f"{TASK}/" in (repo / "_typos.toml").read_text()
    assert empty_folders(repo) == []
    assert git(repo, "status", "--porcelain") == ""

    adoption_answers(repo)
    data = json.loads((SCENARIOS / "web-ts-plus-python-api.json").read_text())
    data["adoption"] = {"git_hooks": "alpha"}
    (repo / ".claude/alpha/project.json").write_text(json.dumps(data))
    install_and_commit(repo)
    assert (repo / "docs/alpha/specification.md").is_file()
    assert {rel: (repo / rel).read_text() for rel in tasks} == tasks
    assert status(repo).name == "installed"


def test_R18_purge_leaves_the_users_folders_alone(project: Path) -> None:
    """A repository of its own, whose .git holds empty folders git needs, a
    binary file and a link to a folder."""
    nested = project / "docs/alpha/nested"
    nested.mkdir()
    git(nested, "init", "-q", "-b", "main")
    (nested / "a.md").write_text("Ours.\n")
    git(nested, "add", "a.md")
    git(nested, "commit", "-q", "-m", "docs: Start our own")
    git(nested, "pack-refs", "--all")
    outside = project.parent / "outside"
    (outside / "empty").mkdir(parents=True)
    (project / "docs/alpha/linked").symlink_to(outside)
    png = project / "docs/alpha/diagram.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n\xff\xfe")
    git(project, "add", "docs/alpha/linked", "docs/alpha/diagram.png")
    line = "- Our diagram is docs/alpha/diagram.png, more in docs/alpha/linked.\n"
    claude = (project / "CLAUDE.md").read_text()
    add(project, {"CLAUDE.md": claude + line})
    done = run_cli("purge", str(project))
    assert done.returncode == 0, done.stderr
    assert "them: diagram.png, linked/, nested/." in done.stdout
    assert git(nested, "log", "--format=%s") == "docs: Start our own"
    assert (project / "docs/alpha/linked/empty").is_dir()
    assert (project / "CLAUDE.md").read_text().endswith(line)


def test_R18_purge_keeps_what_alpha_did_not_render(project: Path) -> None:
    """What alpha's last render held goes, edited or not, though this kit has
    retired it; a file it didn't hold is the user's, though a newer kit writes
    one of that name."""
    spec = "docs/alpha/specification.md"
    edited = (project / spec).read_text() + "\nOurs.\n"
    retired = "docs/alpha/retired.md"
    own = {"docs/alpha/our notes.md": "Ours.\n", "docs/alpha/deep/er.txt": "Ours.\n"}
    add(project, {spec: edited, retired: "alpha's\n", **own})
    set_kit_version(project, "2.0.0")
    git(project, "commit", "-qam", "chore: Install with an older kit")
    newer = ("docs/alpha/glossary.md", ".claude/agents/committer.md")
    base = find_base(project)
    assert base is not None
    texts = {p: t for p, t in base.texts.items() if p not in newer}
    texts[retired] = "alpha's\n"
    record(project, write_tree(project, texts, set()))
    draft = project / "docs/alpha/draft.md"
    draft.write_text("Not committed.\n")

    done = run_cli("purge", str(project))
    assert done.returncode == 0, done.stderr
    assert (
        "alpha didn't write them: deep/, draft.md, glossary.md, our notes.md."
        in done.stdout
    )
    left = git(project, "ls-files", "-z", "docs", ".claude").split("\0")[:-1]
    assert left == sorted([*own, *newer])
    assert draft.read_text() == "Not committed.\n"
    assert git(project, "status", "--porcelain") == "?? docs/alpha/draft.md"


def test_R18_purge_deletes_what_a_squash_merge_hid(project: Path) -> None:
    """alpha's note stays on the squashed branch's commit, so the last render
    found is older than the files."""
    newer = {"docs/alpha/glossary.md", ".claude/agents/committer.md"}
    base = find_base(project)
    assert base is not None
    texts = {p: t for p, t in base.texts.items() if p not in newer}
    record(project, write_tree(project, texts, set()))
    p = plan(project, PLUGIN_ROOT, Source(PLUGIN_ROOT, True), TODAY)
    assert newer <= set(p.deletions)


def test_R18_purge_keeps_a_doc_the_repo_had_under_docs_alpha(
    tmp_path: Path, git_env: None
) -> None:
    spec = "docs/alpha/specification.md"
    repo = existing_repo(tmp_path / "repo", {**EXISTING, spec: "# Ours\n"})
    adoption_answers(repo)
    install_and_commit(repo)
    done = run_cli("purge", str(repo))
    assert done.returncode == 0, done.stderr
    assert git(repo, "ls-files", "docs/alpha") == spec
    assert (repo / spec).read_text() == "# Ours\n"


def test_R18_purge_names_the_links_it_breaks(project: Path) -> None:
    guide = (
        "# Guide\n\n[Spec](alpha/specification.md#requirements), "
        f"[plan](../{TASK}/plan.md)\nand [the folder](alpha/).\n\n"
        "```md\n[Spec](alpha/specification.md)\n```\n\n[terms]: alpha/glossary.md\n"
        "[gone]: alpha/never.md\n"
        "  [indented]: alpha/glossary.md\n"
        '<a href="alpha/glossary.md#term">terms</a>\n'
        "[root](/docs/alpha/glossary.md)\n[raw](alpha/glossary.md?plain=1)\n"
        "[spaces]( alpha/glossary.md )\n[quoted](alpha%2Fglossary.md)\n"
        "[commit](../.claude/skills/commit)\n[site](https://example.com/a?b#c)\n"
    )
    text = "See [Spec](alpha/specification.md).\n"
    files = {f"{TASK}/plan.md": TASK_TEXT, "docs/guide.md": guide, "docs/a.txt": text}
    add(project, files)
    assert (project / "docs/alpha/glossary.md").is_file()
    done = run_cli("purge", str(project))
    assert done.returncode == 0, done.stderr
    assert (project / "docs/guide.md").read_text() == guide
    guides = ", ".join(f"docs/guide.md:{n}" for n in (3, 10, *range(12, 19)))
    assert (
        "`mise run check:links` fails until you fix or drop the links to files "
        f"purge removed: {TASK}/plan.md:6, {guides}.\n"
    ) in done.stdout


def test_R18_a_file_git_ignores_in_alphas_folder_stops_purge(project: Path) -> None:
    """alpha's working data, caches and macOS's own files don't."""
    ignore = (project / ".gitignore").read_text()
    add(project, {".gitignore": f"{ignore}*.local\n"})
    keys = project / ".claude/alpha/keys.local"
    keys.write_text("Ours.\n")
    for own in ("state/x.local", "hooks/__pycache__/a.pyc", ".DS_Store"):
        path = project / ".claude/alpha" / own
        path.parent.mkdir(exist_ok=True)
        path.write_text("")
    done = run_cli("purge", str(project))
    assert done.returncode == 1
    assert done.stderr.startswith(
        ".claude/alpha/keys.local isn't in git, and purge deletes .claude/alpha/ whole"
    )
    assert keys.read_text() == "Ours.\n"
    assert hooks_path(project) == ".claude/alpha/githooks"
    keys.unlink()
    assert run_cli("purge", str(project)).returncode == 0


def test_R18_a_submodule_in_alphas_folder_stops_purge(project: Path) -> None:
    other = existing_repo(project.parent / "other")
    where = ".claude/alpha/sub module"
    allow = ("-c", "protocol.file.allow=always")
    git(project, *allow, "submodule", "add", "-q", str(other), where)
    git(project, "commit", "-q", "-m", "build: Add our submodule")
    done = run_cli("purge", str(project))
    assert done.returncode == 1
    assert f"{where} is a repository of its own" in done.stderr
    assert git(project, "status", "--porcelain") == ""
    assert hooks_path(project) == ".claude/alpha/githooks"


def shown_command(stderr: str, start: str) -> str:
    return next(
        line.strip() for line in stderr.splitlines() if line.strip().startswith(start)
    )


@pytest.mark.parametrize("hooks", ["on", "off"])
def test_R18_a_purge_that_fails_halfway_can_be_run_again(
    tmp_path: Path, git_env: None, hooks: str
) -> None:
    """The command it prints puts back only what purge took."""
    project = generated_repo(tmp_path / "our project", "web-ts-plus-python-api")
    add(project, {"notes [1].txt": "one\n"})
    (project / "notes [1].txt").write_text("two\n")
    if hooks == "off":
        assert run_cli("hooks", "off", str(project)).returncode == 0
    closed = project / "docs/alpha"
    closed.chmod(0o555)
    done = run_cli("purge", str(project))
    closed.chmod(0o755)
    assert done.returncode == 1
    assert "Permission denied" in done.stderr
    assert git(project, "status", "--porcelain").count("D ") > 5
    command = shown_command(done.stderr, "git -C")
    subprocess.run(command, shell=True, check=True, cwd=tmp_path)
    assert git(project, "status", "--porcelain") == 'M "notes [1].txt"'
    done = run_cli("purge", str(project))
    assert done.returncode == 0, done.stderr
    assert git(project, "status", "--porcelain") == 'M "notes [1].txt"'
    assert not (project / ".claude").exists()


def test_R18_a_purge_git_cant_commit_prints_the_commit(
    tmp_path: Path, git_env: None
) -> None:
    project = generated_repo(tmp_path / "our project", "web-ts-plus-python-api")
    lock = project / ".git/index.lock"
    hook = project / ".git/hooks/pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nprintf 'caf\\351\\n'\nexit 1\n")
    hook.chmod(0o755)
    done = run_cli("purge", str(project), "--trailer", "Reviewed-by: Dana")
    assert done.returncode == 1 and not lock.exists()
    assert "caf\ufffd" in done.stderr
    hook.unlink()
    command = shown_command(done.stderr, "git -C")
    subprocess.run(command, shell=True, check=True, cwd=tmp_path)
    assert git(project, "status", "--porcelain") == ""
    assert git(project, "log", "-1", "--format=%s") == "chore: Remove alpha"
    assert "Reviewed-by: Dana" in git(project, "log", "-1", "--format=%b")


@pytest.mark.parametrize("recorded", [True, False])
def test_R3_hooks_left_from_an_older_alpha_are_replaced(
    tmp_path: Path, git_env: None, recorded: bool
) -> None:
    """A folder whose alpha was removed by hand, its hooks left behind: they
    are alpha's, not the user's. `recorded`: a project whose install took them
    for the user's, brought right by its next update."""
    old = {
        ".claude/alpha/hooks/_common.py": "# too old\n",
        ".claude/alpha/hooks/retired.py": "# gone since\n",
        ".claude/alpha/githooks/commit-msg": "#!/bin/sh\nexit 1\n",
    }
    repo = existing_repo(tmp_path / "repo", EXISTING if recorded else EXISTING | old)
    adoption_answers(repo)
    install_and_commit(repo)
    if recorded:
        path = repo / ".claude/alpha/installed.json"
        data = json.loads(path.read_text())
        data["preexisting"] += sorted(old)
        path.write_text(json.dumps(data))
        for rel, text in old.items():
            (repo / rel).write_text(text)
        git(repo, "config", "--unset", "core.hooksPath")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "chore: Keep the old hooks")
        git(repo, "config", "core.hooksPath", ".claude/alpha/githooks")
        install(repo)
        commit(repo, load_project_principles(repo), [], "Replace the old hooks.")
    for rel, src in copied_files(PLUGIN_ROOT).items():
        if rel.startswith(".claude/alpha/"):
            assert (repo / rel).read_text() == src.read_text(), rel
    assert not (repo / ".claude/alpha/hooks/retired.py").exists()
    assert git(repo, "status", "--porcelain") == ""
    done = run_cli("purge", str(repo))
    assert done.returncode == 0, done.stderr
    assert git(repo, "ls-files", ".claude/alpha") == ""
    assert git(repo, "status", "--porcelain") == ""


def test_R18_an_uncommitted_file_in_alphas_folder_stops_purge(project: Path) -> None:
    """Purge deletes the folder whole, and git has no copy of this one; alpha's
    own working data there doesn't stop it, ignored by git or not."""
    ignore = project / ".gitignore"
    add(project, {".gitignore": ignore.read_text().replace(".claude/alpha/", "x/")})
    (project / ".claude/alpha/notes").mkdir()
    (project / ".claude/alpha/notes/own.md").write_text("alpha's\n")
    mine = project / ".claude/alpha/mine.md"
    mine.write_text("Ours.\n")
    done = run_cli("purge", str(project))
    assert done.returncode == 1
    assert ".claude/alpha/mine.md isn't in git" in done.stderr
    assert "notes/" not in done.stderr
    assert mine.read_text() == "Ours.\n"
    assert hooks_path(project) == ".claude/alpha/githooks"
    mine.unlink()
    assert run_cli("purge", str(project)).returncode == 0


def test_R18_an_unfinished_update_stops_purge(project: Path) -> None:
    (project / UPDATE_STATE).write_text("{}\n")
    head = git(project, "rev-parse", "HEAD")
    done = run_cli("purge", str(project))
    assert done.returncode == 1
    assert "An update is waiting for alpha commit" in done.stderr
    assert "run purge again" in done.stderr
    assert git(project, "rev-parse", "HEAD") == head
    assert hooks_path(project) == ".claude/alpha/githooks"


def test_R18_purge_keeps_the_users_own_skill(project: Path) -> None:
    mine = project / ".claude/skills/mine/SKILL.md"
    mine.parent.mkdir()
    mine.write_text("---\nname: mine\n---\n\nOur own way to do things.\n")
    git(project, "add", ".claude/skills/mine/SKILL.md")
    git(project, "commit", "-q", "-m", "docs: Add our own skill")
    done = run_cli("purge", str(project))
    assert done.returncode == 0, done.stderr
    assert mine.read_text() == "---\nname: mine\n---\n\nOur own way to do things.\n"
    assert not (project / ".claude/skills/commit").exists()
    assert git(project, "status", "--porcelain") == ""


def test_ratcheted_checks_run_plain_after_purge(tmp_path: Path, git_env: None) -> None:
    repo = existing_repo(tmp_path / "repo")
    adoption_answers(repo, baselines=["typecheck:ml", "typos"])
    install(repo)
    commit(repo, load_project_principles(repo), [])
    mise = (repo / "mise.toml").read_text()
    assert ".claude/alpha/checks/ratchet.py typecheck:ml" in mise
    done = run_cli("purge", str(repo))
    assert done.returncode == 0, done.stderr
    assert "now report the legacy findings again: typecheck:ml, typos" in done.stdout
    mise = (repo / "mise.toml").read_text()
    assert "ratchet.py" not in mise
    assert '[tasks."check:typos"]\nrun = "typos"' in mise


def test_R31_purge_keeps_an_import_contract(tmp_path: Path, git_env: None) -> None:
    """The contract goes on checking; only its line naming alpha's command goes,
    and a baselined structure check runs the contract once."""
    answers = place_python_monorepo(tmp_path)
    install(tmp_path)
    commit(tmp_path, load_project_principles(tmp_path), [])
    data = json.loads(answers.read_text())
    data["adoption"] = {"git_hooks": "alpha", "baselines": ["structure:core"]}
    answers.write_text(json.dumps(data))
    install(tmp_path)
    commit(tmp_path, load_project_principles(tmp_path), [], "Baseline deptry.")
    assert "ratchet.py structure:core" in (tmp_path / "mise.toml").read_text()
    done = run_cli("purge", str(tmp_path))
    assert done.returncode == 0, done.stderr
    contract = (tmp_path / "core/importlinter.toml").read_text()
    assert "/alpha:" not in contract
    kept = tomllib.loads(contract)["contracts"][0]
    assert kept["forbidden_modules"] == ["leaf_lens_api"]
    tasks = tomllib.loads((tmp_path / "mise.toml").read_text())["tasks"]
    structure = next(r for r in tasks["check:component:core"]["run"] if "deptry" in r)
    assert structure == (
        "PYTHONPATH=src uv run --with import-linter==2.18 lint-imports --no-logo "
        "importlinter.toml && uv run deptry ."
    )


def test_R31_purge_keeps_a_typescript_contract(tmp_path: Path, git_env: None) -> None:
    """Only the comments naming alpha's command go, each a whole property on
    one line or two, and a rule of the user's own keeps its comment."""
    place_typescript_monorepo(tmp_path, {"web": ["ui"]})
    install(tmp_path)
    path = tmp_path / "packages/ui/.component-edges.cjs"
    own = """\
    {
      name: "ours",
      comment: "Our own.",
      from: {},
      to: { path: "^x/" },
    },
    {
      name: "short",
      comment: "Ask /alpha:update.",
      from: {},
      to: { path: "^y/" },
    },
"""
    text = path.read_text().replace("  forbidden: [\n", "  forbidden: [\n" + own)
    path.write_text(text)
    commit(tmp_path, load_project_principles(tmp_path), [])
    done = run_cli("purge", str(tmp_path))
    assert done.returncode == 0, done.stderr
    lines = text.splitlines(keepends=True)
    named = [i for i, line in enumerate(lines) if "/alpha:" in line]
    short, *wrapped = named
    assert "Ask" in lines[short] and len(wrapped) == 2
    gone = {short, *(i for n in wrapped for i in (n - 1, n))}
    kept = [line for i, line in enumerate(lines) if i not in gone]
    assert path.read_text() == "".join(kept)
    assert '      comment: "Our own.",\n' in path.read_text()
    mise = (tmp_path / "mise.toml").read_text()
    assert "pnpm depcruise --config .component-edges.cjs" in mise


def test_R31_purge_takes_the_crate_check_out(tmp_path: Path, git_env: None) -> None:
    """The check is alpha's own script: it goes, the recipe's command beside it
    stays, and purge says which components it leaves unchecked."""
    install_calling_crates(tmp_path)
    own = "Ours, twice: `make a`, `make a`.\n"
    with (tmp_path / "CONTRIBUTING.md").open("a") as f:
        f.write(f"\n{own}")
    commit(tmp_path, load_project_principles(tmp_path), [])
    kept = ("CLAUDE.md", "CONTRIBUTING.md", "mise.toml", ".github/workflows/ci.yml")
    for file in kept:
        assert "crate_edges.py core cli extra && cargo" in (tmp_path / file).read_text()
    done = run_cli("purge", str(tmp_path))
    assert done.returncode == 0, done.stderr
    assert "are gone: " in done.stdout
    for name in ("core", "extra"):
        assert f", {name}'s calls to other crates" in done.stdout
    assert "cli's calls" not in done.stdout
    for file in kept:
        assert "crate_edges" not in (tmp_path / file).read_text()
    tasks = tomllib.loads((tmp_path / "mise.toml").read_text())["tasks"]
    assert "cargo machete" in tasks["check:component:core"]["run"]
    assert "| structure | `cargo machete` |" in (tmp_path / "CLAUDE.md").read_text()
    # Each command is named once, now that core's is cli's.
    contributing = (tmp_path / "CONTRIBUTING.md").read_text()
    assert contributing.endswith(own)
    choices = next(
        line for line in contributing.splitlines() if line.startswith("- rust: ")
    )
    assert choices.count("`cargo machete`") == 1


def test_purge_takes_the_chained_call_out_of_the_hook_managers_file(
    tmp_path: Path, git_env: None
) -> None:
    repo = existing_repo(tmp_path / "repo")
    adoption_answers(repo, git_hooks="chain")
    install(repo)
    hook = repo / ".husky/commit-msg"
    hook.parent.mkdir()
    ours = '#!/bin/sh\nset -e\necho "husky"\n'
    alphas = '# alpha:begin\nsh .claude/alpha/githooks/commit-msg "$1"\n# alpha:end\n'
    hook.write_text(ours + alphas)
    hook.chmod(0o755)
    git(repo, "config", "core.hooksPath", ".husky")
    commit(repo, load_project_principles(repo), [])
    git(repo, "add", ".husky/commit-msg")
    git(repo, "commit", "-q", "-m", "build: Chain alpha's commit check")
    done = run_cli("purge", str(repo))
    assert done.returncode == 0, done.stderr
    assert hook.read_text() == ours
    assert ".husky/commit-msg" in changed_in_head(repo)
    assert hooks_path(repo) == ".husky"
    assert git(repo, "status", "--porcelain") == ""


def test_purge_needs_an_installed_project(tmp_path: Path) -> None:
    done = run_cli("purge", str(tmp_path))
    assert done.returncode == 1
    assert "nothing to purge" in done.stderr


def test_hooks_off_then_purge_removes_alpha_in_one_commit(project: Path) -> None:
    before = git(project, "rev-parse", "HEAD")
    assert run_cli("hooks", "off", str(project)).returncode == 0
    done = run_cli("purge", str(project))
    assert done.returncode == 0, done.stderr
    assert git(project, "rev-parse", "HEAD~1") == before
    assert git(project, "status", "--porcelain") == ""
    assert hooks_path(project) is None


def test_purge_in_a_clone_without_the_recipe_proof(
    tmp_path: Path, git_env: None
) -> None:
    repo = existing_repo(tmp_path / "repo")
    adoption_answers(repo)  # its adopted recipe, proven in this clone only
    install(repo)
    commit(repo, load_project_principles(repo), [])
    (repo / ".claude/alpha/state/proofs.json").unlink()
    (repo / "notes.md").write_text("uncommitted, and not purge's\n")
    done = run_cli("purge", str(repo))
    assert done.returncode == 0, done.stderr
    assert git(repo, "status", "--porcelain").strip() == "?? notes.md"


def test_a_wrapped_depends_stops_purge(project: Path) -> None:
    mise = project / "mise.toml"
    text = mise.read_text()
    line = next(x for x in text.splitlines() if x.startswith('depends = ["check:'))
    names = line.removeprefix("depends = [").removesuffix("]").split(", ")
    wrapped = "depends = [\n" + "".join(f"  {n},\n" for n in names) + "]"
    mise.write_text(text.replace(line, wrapped, 1))
    git(project, "commit", "-q", "-am", "build: Wrap the ci depends")
    head = git(project, "rev-parse", "HEAD")
    done = run_cli("purge", str(project))
    assert done.returncode == 1
    assert "check:migrations" in done.stderr and "wrote nothing" in done.stderr
    assert git(project, "rev-parse", "HEAD") == head


def test_purge_keeps_the_repos_own_permission_rules(
    tmp_path: Path, git_env: None
) -> None:
    own = {"permissions": {"allow": ["Bash(git status:*)", "Bash(make *)"]}}
    repo = existing_repo(
        tmp_path / "repo", {**EXISTING, ".claude/settings.json": json.dumps(own)}
    )
    head = git(repo, "rev-parse", "HEAD")
    adoption_answers(repo, survey={"git": {"head": head}})
    install_and_commit(repo)
    done = run_cli("purge", str(repo))
    assert done.returncode == 0, done.stderr
    kept = json.loads((repo / ".claude/settings.json").read_text())
    assert kept["permissions"]["allow"] == ["Bash(git status:*)", "Bash(make *)"]


def test_a_refused_purge_leaves_the_hooks_off(project: Path) -> None:
    assert run_cli("hooks", "off", str(project)).returncode == 0
    claude = project / "CLAUDE.md"
    claude.write_text(claude.read_text() + "\n- Uncommitted rule.\n")
    done = run_cli("purge", str(project))
    assert done.returncode == 1 and "CLAUDE.md has uncommitted changes" in done.stderr
    assert status(project).name == "hooks-off"
    settings = (project / ".claude/settings.json").read_text()
    assert ".claude/alpha/hooks/" not in settings


def test_a_depends_on_a_task_outside_mise_toml_stays(project: Path) -> None:
    mise = project / "mise.toml"
    mise.write_text(mise.read_text() + '\n[tasks.release]\ndepends = ["build"]\n')
    git(project, "commit", "-q", "-am", "build: Release after the build file task")
    done = run_cli("purge", str(project))
    assert done.returncode == 0, done.stderr
    assert 'depends = ["build"]' in mise.read_text()


def test_a_purge_refused_by_the_answers_leaves_the_hooks_off(project: Path) -> None:
    """A refusal from outside alpha's own error type (here the answers'
    check) undoes nothing of hooks off either."""
    assert run_cli("hooks", "off", str(project)).returncode == 0
    path = project / ".claude/alpha/project.json"
    data = json.loads(path.read_text())
    data["decisions"] = []
    path.write_text(json.dumps(data))
    done = run_cli("purge", str(project))
    assert done.returncode == 1 and "decisions" in done.stderr
    assert status(project).name == "hooks-off"
    assert ".claude/alpha/hooks/" not in (project / ".claude/settings.json").read_text()


def test_R18_a_purge_refused_by_the_answers_says_how_to_go_on(project: Path) -> None:
    path = project / ".claude/alpha/project.json"
    data = json.loads(path.read_text())
    data["testing"]["components"][0]["levels"] = []
    path.write_text(json.dumps(data))
    git(project, "commit", "-q", "-am", "chore: Empty the test levels")
    done = run_cli("purge", str(project))
    assert done.returncode == 1
    assert done.stderr.startswith(
        "Fix .claude/alpha/project.json, commit it, then rerun alpha purge: "
        "testing.components[0].levels: "
    )


def test_R31_purge_names_packages_no_contract_can_check(
    tmp_path: Path, git_env: None
) -> None:
    repo = existing_repo(tmp_path / "repo")
    data = adoption_answers(repo)
    install(repo)
    add_packages(repo, data, "ml", {"billing": [], "utils": []})
    (repo / ".claude/alpha/project.json").write_text(json.dumps(data))
    commit(repo, load_project_principles(repo), [])
    done = run_cli("purge", str(repo))
    assert done.returncode == 1
    assert done.stderr.startswith(
        "Fix .claude/alpha/project.json, commit it, then rerun alpha purge: "
        "architecture.components[0].packages: is set, but alpha writes import "
        "contracts only for its kit's recipes, and ml-python isn't one"
    )


def test_R31_purge_needs_no_listed_package_on_disk(
    tmp_path: Path, git_env: None
) -> None:
    answers = place_python_monorepo(tmp_path)
    install(tmp_path)
    commit(tmp_path, load_project_principles(tmp_path), [])
    data = json.loads(answers.read_text())
    add_packages(tmp_path, data, "core", {"billing": [], "utils": []})
    answers.write_text(json.dumps(data))
    install(tmp_path)
    commit(tmp_path, load_project_principles(tmp_path), [], "List packages.")
    shutil.rmtree(tmp_path / "core/utils")
    done = run_cli("purge", str(tmp_path))
    assert done.returncode == 0, done.stderr


def test_R18_purge_deletes_a_skill_the_kit_retired(
    tmp_path: Path, git_env: None
) -> None:
    repo = repo_with_a_retired_copy(tmp_path, "web-ts-plus-python-api")
    p = plan(repo, PLUGIN_ROOT, Source(PLUGIN_ROOT, True), TODAY)
    assert RETIRED_SKILL in p.deletions
