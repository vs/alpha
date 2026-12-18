"""F5 (pin-license): a commit that changes a pin names, in a `Change-list:`
trailer, the approved row of the overhaul's change list that licenses it."""

import os
import re
import subprocess
from pathlib import Path

import pytest
from helpers import NEEDS_APPROVAL, PLUGIN_ROOT, change_rows, git

GOLDEN = "tests/fixtures/golden/"
CHANGE_LIST = (
    PLUGIN_ROOT / "docs/alpha/features/2026-12-17-alpha-overhaul/change-list.md"
)
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _changed_pins(repo: Path, commit: str) -> list[str]:
    """The pins the commit changes, deletes or renames; one that only adds new
    pin files changes none."""
    out = git(
        repo,
        "diff-tree",
        "--root",
        "--no-commit-id",
        "-r",
        "-M",
        "--name-status",
        commit,
        "--",
        GOLDEN,
    )
    return sorted(line.split("\t")[1] for line in out.splitlines() if line[0] != "A")


def licence_problems(repo: Path, base: str, change_list: Path) -> list[str]:
    licensed = {
        row[0]
        for row in change_rows(change_list)
        if row[1] in NEEDS_APPROVAL and DATE.fullmatch(row[5])
    }
    problems: list[str] = []
    for commit in git(repo, "rev-list", "--no-merges", f"{base}..HEAD").split():
        pins = _changed_pins(repo, commit)
        if not pins:
            continue
        trailers = git(
            repo,
            "log",
            "-1",
            "--format=%(trailers:key=Change-list,valueonly,separator=%x00)",
            commit,
        )
        names = [name.strip() for name in trailers.split("\0") if name.strip()]
        subject = f"{commit[:7]} changes {', '.join(pins)}"
        if not names:
            problems.append(
                f"{subject} with no Change-list trailer: add one naming the "
                f"approved row of {change_list.name} that licenses it, as "
                "`Change-list: C48 (fresh-clone-update)`"
            )
        problems += [
            f"{subject}, but {name} isn't an approved changed, dropped or "
            f"renamed row of {change_list.name}"
            for name in names
            if name not in licensed
        ]
    return problems


CHANGES = """\
| ID | Verdict | Old | New | Why | Approved |
|---|---|---|---|---|---|
| C1 (kept-row) | kept | R1.1 | R1 (one) | | |
| C2 (renamed-row) | renamed | R1.2 | R2 (two) | A clearer name | 2026-12-17 |
"""


def _commit(repo: Path, message: str, files: dict[str, str | None]) -> None:
    for rel, text in files.items():
        if text is None:
            git(repo, "rm", "-q", rel)
        else:
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text(text)
            git(repo, "add", rel)
    git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def pinned(tmp_path: Path, git_env: None) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    _commit(
        repo, "test: Pin a", {f"{GOLDEN}a.txt": "one\ntwo\n", "changes.md": CHANGES}
    )
    git(repo, "switch", "-q", "-c", "work")
    return repo


def _problems(repo: Path) -> list[str]:
    return licence_problems(repo, "main", repo / "changes.md")


def test_F5_a_changed_pin_needs_a_licensed_row(pinned: Path):
    _commit(pinned, "test: Repin a", {f"{GOLDEN}a.txt": "one\n2\n"})
    head = git(pinned, "rev-parse", "--short=7", "HEAD")
    assert _problems(pinned) == [
        f"{head} changes {GOLDEN}a.txt with no Change-list trailer: add one "
        "naming the approved row of changes.md that licenses it, as "
        "`Change-list: C48 (fresh-clone-update)`"
    ]
    git(
        pinned,
        "commit",
        "-q",
        "--amend",
        "-m",
        "test: Repin a\n\nChange-list: C2 (renamed-row)",
    )
    assert _problems(pinned) == []
    git(
        pinned,
        "commit",
        "-q",
        "--amend",
        "-m",
        "test: Repin a\n\nChange-list: C1 (kept-row)",
    )
    head = git(pinned, "rev-parse", "--short=7", "HEAD")
    assert _problems(pinned) == [
        f"{head} changes {GOLDEN}a.txt, but C1 (kept-row) isn't an approved "
        "changed, dropped or renamed row of changes.md"
    ]


def test_F5_adding_a_pin_needs_no_licence(pinned: Path):
    _commit(pinned, "test: Pin b", {f"{GOLDEN}b.txt": "new\n"})
    assert _problems(pinned) == []


def test_F5_a_pin_that_only_grows_needs_a_licence(pinned: Path):
    _commit(pinned, "test: Pin more", {f"{GOLDEN}a.txt": "one\ntwo\nthree\n"})
    assert len(_problems(pinned)) == 1


def test_F5_deleting_or_renaming_a_pin_needs_a_licence(pinned: Path):
    git(pinned, "mv", f"{GOLDEN}a.txt", f"{GOLDEN}c.txt")
    git(pinned, "commit", "-q", "-m", "test: Rename a")
    assert len(_problems(pinned)) == 1
    git(pinned, "reset", "-q", "--hard", "main")
    _commit(pinned, "test: Drop a", {f"{GOLDEN}a.txt": None})
    assert len(_problems(pinned)) == 1


def test_F5_a_merge_commit_needs_no_licence(pinned: Path):
    git(pinned, "switch", "-q", "main")
    _commit(pinned, "docs: Add notes", {"notes.md": "x\n"})
    git(pinned, "switch", "-q", "work")
    _commit(pinned, "test: Pin b", {f"{GOLDEN}b.txt": "b\n"})
    git(pinned, "merge", "-q", "--no-edit", "main")
    assert _problems(pinned) == []


def _branch_base() -> str:
    """Where this branch left its pull request's base: `origin/<base>` in CI,
    whose depth-1 checkout first fetches the history, else main."""
    base_ref = os.environ.get("GITHUB_BASE_REF")
    if not base_ref:
        return git(PLUGIN_ROOT, "merge-base", "HEAD", "main")
    if git(PLUGIN_ROOT, "rev-parse", "--is-shallow-repository") == "true":
        fetch = subprocess.run(
            [
                "git",
                "fetch",
                "-q",
                "--no-tags",
                "--unshallow",
                "origin",
                f"+refs/heads/{base_ref}:refs/remotes/origin/{base_ref}",
            ],
            cwd=PLUGIN_ROOT,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if fetch.returncode != 0:
            pytest.fail(
                f"can't fetch the history of {base_ref} to check this branch's "
                f"pins: {fetch.stderr.strip()}; check the network and rerun"
            )
    return f"origin/{base_ref}"


def test_F5_this_branch_licenses_its_pin_changes():
    assert licence_problems(PLUGIN_ROOT, _branch_base(), CHANGE_LIST) == []
