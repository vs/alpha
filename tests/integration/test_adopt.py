"""alpha apply on an existing repo: the adoption."""

import json
import os
from datetime import date
from pathlib import Path

import pytest
from helpers import (
    EXISTING,
    PLUGIN_ROOT,
    adoption_answers,
    existing_repo,
    git,
    place_rust_monorepo,
    run_cli,
    set_kit_version,
)

from alpha import VERSION, apply
from alpha.adopt import AdoptError
from alpha.apply import Plan, describe
from alpha.defaults import Source
from alpha.generate import GenerateError, load_project_principles
from alpha.gitops import PROPOSALS, commit

SOURCE = Source(PLUGIN_ROOT, True)
TODAY = date(2026, 11, 11)
APP = ("src/legacy/core.py", "tests/test_core.py", "pyproject.toml", "README.md")


@pytest.fixture
def repo(tmp_path: Path, git_env: None) -> Path:
    root = existing_repo(tmp_path / "repo")
    adoption_answers(root)
    return root


def _plan(root: Path) -> Plan:
    return apply.plan(root, PLUGIN_ROOT, SOURCE, TODAY)


def _kinds(root: Path) -> dict[str, str]:
    return {c.path: c.kind for c in _plan(root).changes}


def _answers(root: Path, data: dict[str, object]) -> None:
    (root / ".claude/alpha/project.json").write_text(json.dumps(data))


def test_apply_dry_run_writes_nothing(repo: Path):
    before = git(repo, "status", "--porcelain")
    done = run_cli("apply", str(repo), "--dry-run")
    assert done.returncode == 0, done.stderr
    assert git(repo, "status", "--porcelain") == before
    kinds = _kinds(repo)
    assert kinds[".gitignore"] == "merge" and kinds[".claude/settings.json"] == "merge"
    assert kinds["README.md"] == "conflict"
    assert kinds[".github/workflows/ci.yml"] == "conflict"
    assert kinds["docs/alpha/principles.toml"] == "new"
    assert "LICENSE" not in kinds  # identity.license_file keeps the repo's
    assert "conflict  README.md" in done.stdout


def test_R3_a_licence_with_windows_line_ends_gets_no_proposal(repo: Path):
    (repo / "LICENSE").write_bytes(b"Ours.\r\nAll rights reserved.\r\n")
    git(repo, "commit", "-q", "-m", "docs: Edit the licence", "LICENSE")
    assert "LICENSE" not in _kinds(repo)


def test_R3_an_edited_linked_doc_stops_no_update_of_an_adoption(repo: Path):
    data = json.loads((repo / ".claude/alpha/project.json").read_text())
    data["documentation"]["existing"] = {"requirements": "README.md"}
    _answers(repo, data)
    apply.write(repo, _plan(repo))
    commit(repo, load_project_principles(repo), [])
    readme = repo / "README.md"
    readme.write_text(readme.read_text() + "Half edited.\n")
    assert _plan(repo).changes == ()


def test_R3_root_files_get_proposals(repo: Path):
    apply.write(repo, _plan(repo))
    settings = json.loads((repo / ".claude/settings.json").read_text())
    assert "Bash(make test:*)" in settings["permissions"]["allow"]  # JSON, re-laid
    for rel, text in EXISTING.items():
        if rel == ".claude/settings.json":
            continue
        kept = (repo / rel).read_text()
        proposal = repo / PROPOSALS / rel
        where = kept + (proposal.read_text() if proposal.is_file() else "")
        for line in text.splitlines():
            assert line in where, f"{rel}: lost {line!r}"
    for rel in APP:  # app files and conflicted docs stay byte for byte
        assert (repo / rel).read_text() == EXISTING[rel]


def test_the_repos_own_records_stay_and_alpha_adds_none(repo: Path):
    plan = _plan(repo)
    assert not [c.path for c in plan.changes if c.path.startswith("docs/decisions/")]


def test_R3_adoption_installs_on_its_branch(repo: Path):
    step = {
        "id": "p2-lint-ml",
        "phase": "P2",
        "title": "Add a linter",
        "why": "Nothing lints it.",
        "acceptance": [{"run": "true"}],
        "status": "pending",
    }
    adoption_answers(repo, steps=[step])
    plan = _plan(repo)
    assert plan.mode == "adopt"
    assert _kinds(repo)["docs/alpha/adoption.md"] == "new"
    apply.write(repo, plan)
    assert git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "chore/adopt-alpha"
    assert "p2-lint-ml" in (repo / "docs/alpha/adoption.md").read_text()


def test_R3_survey_and_gaps_save_to_adoption_json(repo: Path):
    """The compliance plan is alpha's record, kept apart from the answers."""
    adoption_answers(repo, baselines=["typos"])
    for command in ("survey", "gaps"):
        done = run_cli("adopt", command, str(repo), "--save")
        assert done.returncode == 0, done.stderr
    plan = json.loads((repo / ".claude/alpha/adoption.json").read_text())
    assert plan["survey"]["git"]["branch"] == "main"
    assert [s["id"] for s in plan["steps"]] == ["p2-coverage-ml", "p5-baseline-typos"]
    answers = json.loads((repo / ".claude/alpha/project.json").read_text())
    assert answers["adoption"] == {"git_hooks": "alpha", "baselines": ["typos"]}


def test_a_broken_step_names_the_compliance_plan(repo: Path):
    adoption_answers(repo, steps=[{"id": "Lint"}])
    with pytest.raises(
        GenerateError, match=r"^Fix \.claude/alpha/adoption\.json: adoption\.steps"
    ):
        _plan(repo)


def test_existing_adopt_branch_is_refused(repo: Path):
    git(repo, "branch", "chore/adopt-alpha")
    with pytest.raises(AdoptError, match="already exists. Switch to it"):
        _plan(repo)


def test_R3_a_dry_run_refuses_an_existing_adopt_branch(repo: Path):
    git(repo, "branch", "chore/adopt-alpha")
    done = run_cli("apply", str(repo), "--dry-run")
    assert done.returncode == 1
    assert "already exists. Switch to it" in done.stderr


def test_R3_a_dry_run_refuses_a_detached_head(repo: Path):
    git(repo, "checkout", "-q", "--detach")
    done = run_cli("apply", str(repo), "--dry-run")
    assert done.returncode == 1
    assert "HEAD is detached" in done.stderr


def test_apply_stays_on_a_feature_branch(repo: Path):
    git(repo, "switch", "-q", "-c", "feature")
    apply.write(repo, _plan(repo))
    assert git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "feature"


def test_a_branch_made_after_the_plan_stops_the_write(repo: Path):
    p = _plan(repo)
    git(repo, "branch", "chore/adopt-alpha")
    before = git(repo, "status", "--porcelain", "--untracked-files=all")
    with pytest.raises(AdoptError, match="couldn't create chore/adopt-alpha"):
        apply.write(repo, p)
    assert git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert git(repo, "status", "--porcelain", "--untracked-files=all") == before


def test_apply_refuses_a_dirty_tree(repo: Path):
    (repo / "README.md").write_text("edited\n")
    with pytest.raises(AdoptError, match="Commit or stash your changes first"):
        _plan(repo)


def test_R3_apply_refuses_an_uncommitted_baseline(repo: Path):
    """A baseline alpha didn't write is the user's work: alpha won't commit it."""
    (repo / ".claude/alpha/baselines").mkdir()
    (repo / ".claude/alpha/baselines/mine.json").write_text("{}\n")
    with pytest.raises(AdoptError, match=r"first \(\.claude/alpha/baselines/mine"):
        _plan(repo)


def test_apply_refuses_when_git_status_fails(repo: Path):
    (repo / ".git" / "index").write_bytes(b"not an index")
    with pytest.raises(GenerateError, match=r'git status failed .*rerun "alpha apply'):
        _plan(repo)


def test_a_non_utf8_repo_file_is_named_in_the_error(repo: Path):
    readme = repo / "README.md"
    readme.write_bytes(readme.read_bytes() + b"caf\xe9\n")
    git(repo, "commit", "-qam", "docs: Add a Latin-1 line")
    done = run_cli("apply", str(repo), "--dry-run")
    assert done.returncode == 1
    assert "Traceback" not in done.stderr
    assert done.stderr.startswith(f"{readme} isn't UTF-8 text")
    assert "principles.toml" not in done.stderr


def test_apply_refuses_unfinished_answers(repo: Path):
    data = adoption_answers(repo)
    data["areas"]["testing"] = "in_progress"
    _answers(repo, data)
    with pytest.raises(GenerateError, match="areas.testing"):
        _plan(repo)


def test_apply_refuses_a_new_projects_interview(repo: Path):
    data = adoption_answers(repo)
    del data["adoption"]
    _answers(repo, data)
    plan = repo / ".claude/alpha/adoption.json"
    plan.unlink()
    with pytest.raises(GenerateError, match=r"not empty.*/alpha:install adopts"):
        _plan(repo)
    plan.write_text("{}")  # the survey saved: an adoption's interview
    with pytest.raises(AdoptError, match="adoption.git_hooks is missing"):
        _plan(repo)
    plan.unlink()
    data["adoption"] = {}
    _answers(repo, data)
    with pytest.raises(AdoptError, match="adoption.git_hooks is missing"):
        _plan(repo)


def test_apply_on_an_adopted_repo_is_an_update(repo: Path):
    _adopted(repo)
    assert _plan(repo).mode == "update"


def test_R3_apply_records_the_install_in_installed_json(repo: Path):
    apply.write(repo, _plan(repo))
    record = json.loads((repo / ".claude/alpha/installed.json").read_text())
    keys = ["kit_version", "on", "components", "preexisting", "generated"]
    assert list(record) == keys
    assert record["generated"] == []  # ml runs the repo's own tools
    assert record["on"] == "2026-11-11" and record["components"] == ["ml"]
    assert {"README.md", ".gitignore", ".claude/settings.json"} <= set(
        record["preexisting"]
    )
    answers = json.loads((repo / ".claude/alpha/project.json").read_text())
    assert "installed" not in answers
    state = json.loads((repo / ".claude/alpha/state/update.json").read_text())
    assert state["kind"] == "adopt" and state["new_components"] == []
    with pytest.raises(GenerateError, match="waiting for alpha commit"):
        apply.plan(
            repo, PLUGIN_ROOT, SOURCE, TODAY
        )  # like any update, until alpha commit


def test_R3_a_file_the_repo_had_is_not_recorded_as_alphas(repo: Path):
    """On a kit recipe alpha renders the component's files, but not over one
    the repo has."""
    data = adoption_answers(repo)
    data["components"][0]["stack"] = "python"
    data["recipes"] = {}
    _answers(repo, data)
    (repo / "pyproject.toml").write_text('[project]\nname = "legacy"\n')
    git(repo, "add", "pyproject.toml")
    git(repo, "commit", "-q", "--allow-empty", "-m", "build: Name the project")
    apply.write(repo, _plan(repo))
    record = json.loads((repo / ".claude/alpha/installed.json").read_text())
    assert "pyproject.toml" in record["preexisting"]
    assert "pyproject.toml" not in record["generated"]
    assert ".python-version" in record["generated"]


def test_copied_hook_stays_executable(repo: Path):
    apply.write(repo, _plan(repo))
    assert os.access(repo / ".claude/alpha/githooks/commit-msg", os.X_OK)


def test_alpha_takes_the_hooks_path(repo: Path):
    apply.write(repo, _plan(repo))
    assert git(repo, "config", "core.hooksPath") == ".claude/alpha/githooks"
    contributing = (repo / "CONTRIBUTING.md").read_text()
    assert "git config core.hooksPath .claude/alpha/githooks" in contributing


def test_chain_leaves_git_hooks_alone(repo: Path):
    adoption_answers(repo, git_hooks="chain")
    git(repo, "config", "core.hooksPath", ".husky")
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 0\n")
    notes = apply.write(repo, _plan(repo))
    assert git(repo, "config", "core.hooksPath") == ".husky"
    assert hook.read_text() == "#!/bin/sh\nexit 0\n"
    assert any('sh .claude/alpha/githooks/commit-msg "$1"' in n for n in notes)
    contributing = (repo / "CONTRIBUTING.md").read_text()
    assert 'sh .claude/alpha/githooks/commit-msg "$1"' in contributing
    assert "git config core.hooksPath" not in contributing
    principles = (repo / "docs/alpha/principles.toml").read_text()
    assert 'hooks = "chain"' in principles


def test_git_hooks_answer_validated(repo: Path):
    adoption_answers(repo, git_hooks="husky")
    with pytest.raises(GenerateError, match=r"adoption.git_hooks"):
        _plan(repo)


def _resolve(root: Path, plan: Plan) -> None:
    """A stand-in for Claude's hand merge: the repo's file, then alpha's."""
    for c in plan.changes:
        if c.kind == "conflict":
            rendered = (root / PROPOSALS / c.path).read_text()
            (root / c.path).write_text(EXISTING[c.path] + "\n" + rendered)


def test_commit_adoption_groups(repo: Path):
    plan = _plan(repo)
    apply.write(repo, plan)
    _resolve(repo, plan)
    baseline = repo / ".claude/alpha/baselines/typos.json"
    baseline.parent.mkdir(parents=True)
    baseline.write_text('{"check": "typos", "counts": {}}\n')
    start = git(repo, "rev-parse", "HEAD")
    hashes, _ = commit(
        repo, load_project_principles(repo), ["Co-Authored-By: T <t@example.com>"]
    )
    subjects = git(repo, "log", "--format=%s", f"{start}..HEAD").splitlines()
    assert list(reversed(subjects)) == [
        "docs: Add the specification, principles and process",
        "chore: Add Claude Code settings and guardrails",
        "build: Pin the repository's check tools",
        "ci: Run every component's checks in CI",
        "ci: Schedule dependency updates",  # the scenario chose Dependabot
    ]
    assert len(hashes) == 5
    body = git(repo, "log", "-1", "--format=%B")
    assert body.rstrip().endswith("Co-Authored-By: T <t@example.com>")
    chore = git(repo, "show", "--name-only", "--format=", hashes[1]).splitlines()
    assert ".claude/alpha/baselines/typos.json" in chore
    assert ".claude/alpha/project.json" in chore
    touched = git(repo, "diff", "--name-only", start, "HEAD").splitlines()
    assert not set(touched) & {
        "src/legacy/core.py",
        "tests/test_core.py",
        "pyproject.toml",
    }
    assert git(repo, "status", "--porcelain") == ""


def _adopted(repo: Path) -> None:
    plan = _plan(repo)
    apply.write(repo, plan)
    _resolve(repo, plan)
    commit(repo, load_project_principles(repo), [])


def test_update_after_adoption(repo: Path):
    _adopted(repo)
    assert describe(apply.plan(repo, PLUGIN_ROOT, SOURCE, TODAY), repo) == (
        "alpha update: nothing to change"
    )
    path = repo / ".claude/alpha/project.json"
    data = json.loads(path.read_text())
    data["releases"]["changelog"] = (
        "file" if data["releases"]["changelog"] != "file" else "none"
    )
    path.write_text(json.dumps(data, indent=2))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--no-verify", "-m", "chore: Change the changelog")
    plan = apply.plan(repo, PLUGIN_ROOT, SOURCE, TODAY)
    kinds = {c.path: c.kind for c in plan.changes}
    assert "conflict" not in kinds.values(), kinds
    if "README.md" in kinds:
        apply.write(repo, plan)
        readme = (repo / "README.md").read_text()
        assert EXISTING["README.md"].strip() in readme  # the repo's lines stay


def test_a_failed_git_status_with_nothing_to_change_names_the_update(repo: Path):
    _adopted(repo)
    (repo / ".git" / "index").write_bytes(b"not an index")
    with pytest.raises(GenerateError, match=r'git status failed .*rerun "alpha update'):
        _plan(repo)


def _reword_purpose(repo: Path) -> None:
    path = repo / ".claude/alpha/project.json"
    data = json.loads(path.read_text())
    data["identity"]["value_proposition"] = "Spot leaf diseases offline."
    path.write_text(json.dumps(data, indent=2))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--no-verify", "-m", "chore: Reword the purpose")


def test_R3_an_update_never_writes_a_file_the_repo_had(repo: Path):
    """After the adoption, alpha's change to the repo's README.md is a
    proposal, merged into the repo's text, and the file stays as it is."""
    _adopted(repo)
    readme = (repo / "README.md").read_text()
    _reword_purpose(repo)
    plan = _plan(repo)
    assert {c.path: c.kind for c in plan.changes}["README.md"] == "conflict"
    apply.write(repo, plan)
    assert (repo / "README.md").read_text() == readme
    proposal = (repo / PROPOSALS / "README.md").read_text()
    assert EXISTING["README.md"].strip() in proposal
    assert "Spot leaf diseases offline." in proposal


def _unmerged_note(rel: str) -> str:
    return f"{rel}: alpha's change wasn't merged in (proposal: {PROPOSALS}/{rel})."


def test_R3_proposals_for_the_repos_own_files_dont_stop_the_commit(repo: Path):
    apply.write(repo, _plan(repo))
    hashes, notes = commit(repo, load_project_principles(repo), [])
    assert len(hashes) == 5
    assert notes == [
        _unmerged_note(".github/workflows/ci.yml"),
        _unmerged_note("README.md"),
    ]
    assert (repo / "README.md").read_text() == EXISTING["README.md"]
    assert (repo / PROPOSALS / "README.md").is_file()
    assert git(repo, "status", "--porcelain") == ""

    _reword_purpose(repo)
    apply.write(repo, _plan(repo))
    (repo / PROPOSALS / "README.md").unlink()  # declined: nothing left to note
    _, notes = commit(repo, load_project_principles(repo), [], "Reword the purpose.")
    assert not [n for n in notes if n.startswith("README.md")]


def test_R3_conflict_markers_in_the_repos_own_file_are_noted(repo: Path):
    apply.write(repo, _plan(repo))
    (repo / PROPOSALS / "README.md").replace(repo / "README.md")
    _, notes = commit(repo, load_project_principles(repo), [])
    assert notes == [
        _unmerged_note(".github/workflows/ci.yml"),
        "README.md: conflict markers left: <<<<<<< yours, ||||||| before, "
        ">>>>>>> alpha. Finish the merge and commit it.",
    ]


def test_R11_the_refusal_names_only_files_alpha_wrote(repo: Path):
    _adopted(repo)
    principles = repo / "docs/alpha/principles.toml"
    principles.write_text(
        principles.read_text().replace("risk_paths = [", 'risk_paths = ["ops/**", ', 1)
    )
    path = repo / ".claude/alpha/project.json"
    data = json.loads(path.read_text())
    data["agent_workflow"]["extra_risk_paths"].append("infra/**")
    _answers(repo, data)
    _reword_purpose(repo)
    plan = _plan(repo)
    conflicts = {c.path for c in plan.changes if c.kind == "conflict"}
    assert conflicts == {"README.md", "docs/alpha/principles.toml"}
    apply.write(repo, plan)
    head = git(repo, "rev-parse", "HEAD")
    with pytest.raises(GenerateError, match="Nothing was committed") as refused:
        commit(repo, load_project_principles(repo), [], "Reword the purpose.")
    assert "docs/alpha/principles.toml" in str(refused.value)
    assert "README.md" not in str(refused.value)
    assert git(repo, "rev-parse", "HEAD") == head

    (repo / PROPOSALS / "docs/alpha/principles.toml").unlink()
    _, notes = commit(repo, load_project_principles(repo), [], "Reword the purpose.")
    assert notes == [_unmerged_note("README.md")]
    assert (repo / PROPOSALS / "README.md").is_file()


def test_R3_an_update_skips_a_file_the_repo_had_and_deleted(repo: Path):
    _adopted(repo)
    git(repo, "rm", "-q", "README.md")
    _reword_purpose(repo)
    assert _kinds(repo)["README.md"] == "skipped"


def test_R3_preexisting_paths_are_recorded_once(repo: Path):
    """The paths the repo had before the adoption stay the user's on every
    later sync, and alpha's own files, on disk since then, never join them."""
    adopted = _plan(repo).installed.preexisting
    _adopted(repo)
    assert {"README.md", ".gitignore", ".claude/settings.json"} <= set(adopted)
    preexisting = _plan(repo).installed.preexisting
    assert preexisting == adopted
    assert not [p for p in preexisting if p.startswith(".claude/alpha/hooks/")]


def test_kit_upgrade_brings_the_kits_changes_and_keeps_the_repos(
    repo: Path, tmp_path: Path
):
    """A newer kit replaces alpha's own files, and the repo's lines and edits
    stay."""
    _adopted(repo)
    rel = ".claude/alpha/hooks/guard_bash.py"
    current = (PLUGIN_ROOT / "project-files/hooks/guard_bash.py").read_text()
    (repo / rel).write_text(current + "# written by the older kit\n")
    set_kit_version(repo, "0.0.1")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--no-verify", "-m", "chore: As the older kit left it")
    plan = apply.plan(repo, PLUGIN_ROOT, SOURCE, TODAY)
    assert {c.path: c.kind for c in plan.changes} == {rel: "change"}
    assert describe(plan, repo).startswith("alpha update (kit 0.0.1 to ")
    apply.write(repo, plan)
    assert (repo / rel).read_text() == current
    assert EXISTING["README.md"].strip() in (repo / "README.md").read_text()
    record = json.loads((repo / ".claude/alpha/installed.json").read_text())
    assert record["kit_version"] == VERSION


def test_apply_without_answers_points_to_install(tmp_path: Path, git_env: None):
    root = existing_repo(tmp_path / "plain")
    with pytest.raises(GenerateError, match="/alpha:install"):
        apply.plan(root, PLUGIN_ROOT, SOURCE, TODAY)


@pytest.mark.parametrize(
    "ignored",
    [".claude/", ".claude/alpha/installed.json", ".claude/alpha/adoption.json"],
)
def test_apply_refuses_a_repo_that_ignores_alphas_files(repo: Path, ignored: str):
    (repo / ".gitignore").write_text(EXISTING[".gitignore"] + f"{ignored}\n")
    git(repo, "add", ".gitignore")
    git(repo, "commit", "-q", "-m", "chore: Ignore Claude Code")
    with pytest.raises(AdoptError, match="ignore rules cover files alpha must") as e:
        _plan(repo)
    assert f".gitignore:4:{ignored}" in str(e.value)
    assert ".claude/settings.local.json only" in str(e.value)


def test_apply_refuses_a_detached_head(repo: Path):
    git(repo, "checkout", "-q", "--detach")
    with pytest.raises(AdoptError, match="HEAD is detached"):
        _plan(repo)


def test_alpha_mode_refuses_to_replace_the_repos_hooks(repo: Path):
    git(repo, "config", "core.hooksPath", ".githooks")
    with pytest.raises(AdoptError, match='core.hooksPath is .githooks.*"chain"'):
        _plan(repo)
    git(repo, "config", "--unset", "core.hooksPath")
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 0\n")
    with pytest.raises(AdoptError, match="holds pre-commit"):
        _plan(repo)


# --- components with no project structure yet ---

DOCS_ONLY = {
    "README.md": "# Tool\n\nThe design is in docs/design.md.\n",
    "docs/design.md": "# Design\n\nA cli and a core in Rust, and a Python api.\n",
    "core/notes.md": "# Core\n\nWhat the core will own.\n",
}


def _docs_only(root: Path, files: dict[str, str] | None = None) -> Path:
    """A repo that holds docs and no code: its components (the Rust `cli` and
    `core`, the Python `api`) are on the kit's recipes."""
    existing_repo(root, {**DOCS_ONLY, **(files or {})})
    answers = place_rust_monorepo(root)
    data = json.loads(answers.read_text())
    data["adoption"] = {"git_hooks": "alpha"}
    answers.write_text(json.dumps(data))
    return root


@pytest.fixture
def docs_only(tmp_path: Path, git_env: None) -> Path:
    return _docs_only(tmp_path / "docs-only")


def test_apply_writes_the_skeleton_of_a_component_with_no_manifest(docs_only: Path):
    plan = _plan(docs_only)
    assert plan.new_components == ("cli", "core", "api")
    kinds = {c.path: c.kind for c in plan.changes}
    for rel in ("Cargo.toml", "core/Cargo.toml", "cli/tests/setup.rs"):
        assert kinds[rel] == "new", rel
    assert kinds["api/pyproject.toml"] == "new"
    apply.write(docs_only, plan)
    assert (docs_only / "core/Cargo.toml").is_file()
    assert (docs_only / "core/notes.md").read_text() == DOCS_ONLY["core/notes.md"]
    state = json.loads((docs_only / ".claude/alpha/state/update.json").read_text())
    assert state["new_components"] == ["cli", "core", "api"]


def test_dry_run_names_the_new_components_and_the_bootstrap(docs_only: Path):
    done = run_cli("apply", str(docs_only), "--dry-run")
    assert done.returncode == 0, done.stderr
    assert (
        f"New components: cli, core, api. Then run: alpha bootstrap {docs_only} "
        "--capture-baselines"
    ) in done.stdout
    assert not (docs_only / "core/Cargo.toml").exists()


def test_a_component_whose_manifest_exists_is_not_new(tmp_path: Path, git_env: None):
    mine = '[project]\nname = "api"\nversion = "1.0"\n'
    root = _docs_only(tmp_path / "repo", {"api/pyproject.toml": mine})
    plan = _plan(root)
    assert plan.new_components == ("cli", "core")
    kinds = {c.path: c.kind for c in plan.changes}
    assert kinds["api/pyproject.toml"] == "conflict"
    apply.write(root, plan)
    assert (root / "api/pyproject.toml").read_text() == mine


def _header(line: str) -> tuple[str, str, str]:
    return line.partition(" ")


def test_commit_adoption_commits_each_new_skeleton_whole(docs_only: Path):
    plan = _plan(docs_only)
    apply.write(docs_only, plan)
    for c in plan.changes:
        if c.kind == "conflict":  # Claude's hand merge: the repo's, then alpha's
            mine = (docs_only / c.path).read_text()
            alphas = (docs_only / PROPOSALS / c.path).read_text()
            (docs_only / c.path).write_text(mine + "\n" + alphas)
    (docs_only / "Cargo.lock").write_text("version = 4\n")  # as setup writes
    (docs_only / "api/uv.lock").write_text("version = 1\n")  # as uv sync writes
    start = git(docs_only, "rev-parse", "HEAD")
    commit(docs_only, load_project_principles(docs_only), [])
    assert git(docs_only, "status", "--porcelain") == ""
    log = git(docs_only, "log", "--reverse", "--format=%H %s", f"{start}..HEAD")
    commits = {subject: sha for sha, _, subject in map(_header, log.splitlines())}
    assert [s for s in commits if s.startswith("build")] == [
        "build: Pin the repository's check tools",
        "build: Set up the rust workspace and tests",
        "build(api): Set up python toolchain and tests",
    ]

    def files(subject: str) -> set[str]:
        shown = git(docs_only, "show", "--name-only", "--format=", commits[subject])
        return set(shown.splitlines())

    # The workspace's root files list every member, so they pass only together.
    assert files("build: Set up the rust workspace and tests") == {
        "Cargo.toml",
        "Cargo.lock",
        "clippy.toml",
        "rust-toolchain.toml",
        "cli/Cargo.toml",
        "cli/tests/setup.rs",
        "core/Cargo.toml",
        "core/tests/setup.rs",
    }
    assert "api/uv.lock" in files("build(api): Set up python toolchain and tests")


def test_commit_adoption_of_a_new_root_component_leaves_a_clean_tree(
    tmp_path: Path, git_env: None
):
    root = existing_repo(tmp_path / "single", DOCS_ONLY)
    data = adoption_answers(root)
    data["components"][0]["stack"] = "python"
    data["identity"]["license_file"] = None
    del data["recipes"]
    _answers(root, data)
    plan = _plan(root)
    assert plan.new_components == ("ml",)
    apply.write(root, plan)
    (root / "README.md").write_text((root / PROPOSALS / "README.md").read_text())
    (root / "uv.lock").write_text("version = 1\n")  # as uv sync writes
    commit(root, load_project_principles(root), [])
    assert git(root, "status", "--porcelain") == ""
    assert "uv.lock" in git(root, "ls-files").splitlines()
