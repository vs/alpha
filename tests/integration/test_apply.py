"""alpha apply on an empty folder: a new project's files (spec,
R1 (new-project))."""

import re
from pathlib import Path
from typing import Any

import pytest
from helpers import generated_repo, git, install, place_answers, run_cli

from alpha.cli import PLUGIN_ROOT
from alpha.generate import GenerateError
from alpha.records import PROJECT_JSON

SCENARIO = "web-ts-plus-python-api"
# A digest a committed file must never hold (requirement 16).
HASH = re.compile(r"sha256:|\b[0-9a-f]{40}\b|\b[0-9a-f]{64}\b|proven_hash")


def test_R1_a_new_project_gets_the_layout(tmp_path: Path):
    place_answers(tmp_path, SCENARIO)
    written = install(tmp_path)
    for rel in (
        "CLAUDE.md",
        "README.md",
        "LICENSE",
        "CONTRIBUTING.md",
        "CHANGELOG.md",
        "mise.toml",
        ".gitignore",
        ".github/workflows/ci.yml",
        "docs/alpha/principles.toml",
        "docs/alpha/dependencies.md",
        "docs/alpha/specification.md",
        ".claude/settings.json",
        ".claude/agents/principles-reviewer.md",
        ".claude/alpha/hooks/stop_checks.py",
        ".claude/alpha/githooks/commit-msg",
        "api/pyproject.toml",
        "web/package.json",
    ):
        assert rel in written, rel
    assert not [f for f in written if "/src/" in f or f.startswith("src/")]
    assert git(tmp_path, "branch", "--show-current") == "main"


def test_R6_docs_go_to_contributing_and_docs_alpha(tmp_path: Path):
    place_answers(tmp_path, SCENARIO)
    written = install(tmp_path)
    in_docs = sorted(f for f in written if f.startswith("docs/"))
    assert all(f.startswith("docs/alpha/") for f in in_docs), in_docs
    contributing = (tmp_path / "CONTRIBUTING.md").read_text()
    for heading in (
        "## Components",
        "## Checks",
        "## Testing",
        "## Documentation",
        "## Branching",
        "## Build, CI and hosting",
        "## Releases",
        "### Secrets",
        "### Protected paths",
        "## Overrides",
        "## Exceptions",
    ):
        assert heading in contributing, heading


def test_R48_projects_get_the_agents_and_skills(tmp_path: Path):
    place_answers(tmp_path, SCENARIO)
    install(tmp_path)
    copied = [
        f".claude/agents/{a}.md"
        for a in ("principles-reviewer", "consistency-reviewer", "committer")
    ]
    copied += [
        f".claude/skills/{s}/SKILL.md"
        for s in ("commit", "decision", "review-change", "audit")
    ]
    missing = [rel for rel in copied if not (tmp_path / rel).is_file()]
    assert missing == []


def test_R34_commit_msg_is_the_only_git_hook(tmp_path: Path):
    place_answers(tmp_path, SCENARIO)
    install(tmp_path)
    hooks = sorted(p.name for p in (tmp_path / ".claude/alpha/githooks").iterdir())
    assert hooks == ["commit-msg"]
    assert git(tmp_path, "config", "core.hooksPath") == ".claude/alpha/githooks"


@pytest.mark.parametrize("staged", [False, True])
@pytest.mark.parametrize("name", ["LICENSE", "EULA.txt"])
def test_R1_a_project_with_its_own_licence_ends_clean(
    tmp_path: Path, git_env: None, name: str, staged: bool
):
    if staged:
        git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / name).write_text("Ours.\n")
    if staged:
        git(tmp_path, "add", name)

    def own(data: dict[str, Any]) -> None:
        data["identity"]["license_file"] = name

    target = generated_repo(tmp_path, SCENARIO, own)
    assert git(target, "status", "--porcelain") == ""
    for rel in {name, "LICENSE"}:
        assert git(target, "show", f"HEAD:{rel}") == "Ours."


def test_R1_a_new_projects_licence_may_be_in_a_folder(tmp_path: Path, git_env: None):
    (tmp_path / "legal/texts").mkdir(parents=True)
    (tmp_path / "legal/texts/EULA.txt").write_text("Ours.\n")
    (tmp_path / "legal/.DS_Store").write_text("")

    def own(data: dict[str, Any]) -> None:
        data["identity"]["license_file"] = "legal/texts/EULA.txt"

    other = tmp_path / "legal/notes.txt"
    other.write_text("not alpha's\n")
    with pytest.raises(GenerateError, match=r"not empty \(found: legal/notes\.txt\)"):
        generated_repo(tmp_path, SCENARIO, own)
    other.unlink()
    generated_repo(tmp_path, SCENARIO, own)
    assert git(tmp_path, "status", "--porcelain") == ""
    assert git(tmp_path, "show", "HEAD:legal/texts/EULA.txt") == "Ours."


def test_R51_no_committed_file_holds_file_hashes(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    data = (target / PROJECT_JSON).read_text()
    assert "manifest" not in data

    def project_hashes(rel: str) -> bool:
        # CI pins each action to its commit (a `uses:` line): an upstream
        # commit, not one of this project's files.
        lines = (target / rel).read_text(errors="replace").splitlines()
        return any(HASH.search(line) for line in lines if "uses:" not in line)

    found = [
        rel
        for rel in git(target, "ls-files").splitlines()
        if not rel.startswith((".claude/alpha/hooks/", ".claude/alpha/checks/"))
        and rel not in ("uv.lock", "web/pnpm-lock.yaml")
        and project_hashes(rel)
    ]
    assert found == []
    assert git(target, "rev-parse", "--verify", "refs/alpha/rendered")
    assert str(PLUGIN_ROOT) not in data


def test_a_new_project_is_told_one_next_step(tmp_path: Path):
    place_answers(tmp_path, SCENARIO)
    done = run_cli("apply", str(tmp_path))
    assert done.returncode == 0, done.stderr
    assert "New components" not in done.stdout
    assert f'Next: "alpha bootstrap {tmp_path}", then "alpha commit' in done.stdout
