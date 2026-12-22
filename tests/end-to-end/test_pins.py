"""What a user observes, pinned as golden files: a change to the output of
alpha shows up as a diff of a file under tests/fixtures/golden/."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from helpers import (
    PLUGIN_ROOT,
    SCENARIOS,
    adoption_answers,
    existing_repo,
    generated_repo,
    git,
    run_cli,
)

from alpha.generate import copied_files
from alpha.owners import row_of

GOLDEN = PLUGIN_ROOT / "tests" / "fixtures" / "golden"
KIT_VERSION = json.loads((PLUGIN_ROOT / ".claude-plugin" / "plugin.json").read_text())[
    "version"
]
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
# The words are English ones spelled with a hash's letters alone.
HASH = re.compile(r"\b(?!(?:acceded|defaced|effaced)\b)[0-9a-f]{7,40}\b")
RERECORD = "; if the change is intended, rerun with ALPHA_GOLDEN=record"
HEADER = re.compile(r"^==> (.+) <==\n", re.MULTILINE)


def normalize(text: str, root: Path) -> str:
    for path in (str(root.resolve()), str(root)):
        text = text.replace(path, "<tmp>")
    text = DATE.sub("<date>", text)
    text = re.sub(
        rf"(?<![\w.]){re.escape(KIT_VERSION)}(?![\w.])", "<kit-version>", text
    )
    return HASH.sub("<hash>", text)


def bundle(entries: dict[str, str]) -> str:
    return "".join(f"==> {key} <==\n{entries[key]}\n" for key in sorted(entries))


def _entries(text: str) -> dict[str, str]:
    parts = HEADER.split(text)[1:]
    return {key: body[:-1] for key, body in zip(parts[::2], parts[1::2], strict=True)}


def check_pin(name: str, entries: dict[str, str]) -> None:
    golden = GOLDEN / f"{name}.txt"
    if os.environ.get("ALPHA_GOLDEN") == "record":
        golden.parent.mkdir(parents=True, exist_ok=True)
        golden.write_text(bundle(entries))
        pytest.fail(f"recorded {name}: rerun without ALPHA_GOLDEN")
    if not golden.is_file():
        pytest.fail(f"{name}: no pin at {golden}; record it with ALPHA_GOLDEN=record")
    pinned = _entries(golden.read_text())
    for key in sorted(pinned.keys() | entries.keys()):
        if key not in entries:
            pytest.fail(f"{name}: {key} is pinned but no longer produced{RERECORD}")
        if key not in pinned:
            pytest.fail(f"{name}: {key} is produced but not pinned{RERECORD}")
        want, got = pinned[key].split("\n"), entries[key].split("\n")
        for line, (w, g) in enumerate(zip(want, got, strict=False), start=1):
            if w != g:
                pytest.fail(
                    f"{name}: {key} line {line}: pinned {w!r}, got {g!r}{RERECORD}"
                )
        if len(want) != len(got):
            line = min(len(want), len(got)) + 1
            pytest.fail(
                f"{name}: {key} line {line}: pinned {len(want)} lines, got {len(got)}"
                f"{RERECORD}"
            )


def test_F4_normalize_keeps_what_isnt_volatile(tmp_path: Path):
    text = (
        f"made 2026-10-19 by {KIT_VERSION} at 1a2b3c4 and 4486364 in {tmp_path}/x.py\n"
        "at adcabbb, not effaced\n"
        "colour #0b5fff, deadline R12, defaced\n"
    )
    assert normalize(text, tmp_path) == (
        "made <date> by <kit-version> at <hash> and <hash> in <tmp>/x.py\n"
        "at <hash>, not effaced\n"
        "colour #0b5fff, deadline R12, defaced\n"
    )


def test_F4_normalize_replaces_the_resolved_root_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.chdir(tmp_path)
    assert normalize(f"{tmp_path}/sub/x", Path("sub")) == "<tmp>/x"


def test_F4_one_changed_byte_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(globals(), "GOLDEN", tmp_path)
    (tmp_path / "t.txt").write_text(bundle({"a.txt": "x\ny\n", "b.txt": "z\n"}))
    check_pin("t", {"a.txt": "x\ny\n", "b.txt": "z\n"})
    with pytest.raises(
        pytest.fail.Exception,
        match=r"t: a\.txt line 2: .*rerun with ALPHA_GOLDEN=record",
    ):
        check_pin("t", {"a.txt": "x\nY\n", "b.txt": "z\n"})


ALPHAS = frozenset(copied_files(PLUGIN_ROOT))


def alphas_own(path: str) -> bool:
    """Whether `path` is one of alpha's own files or records, not shared."""
    return row_of(path, ALPHAS, ()).owner != "shared"


def without_own_diffs(text: str) -> str:
    """A dry run's text with the diff body of each of alpha's own files left
    out, its outcome line kept: a diff runs from its `--- a/` line to the next
    one, or to the `stderr:` line that ends stdout."""
    kept: list[str] = []
    own = False
    for line in text.splitlines(keepends=True):
        if line.startswith("--- a/"):
            own = alphas_own(line.removeprefix("--- a/").rstrip("\n"))
        elif line == "stderr:\n":
            own = False
        if not own:
            kept.append(line)
    return "".join(kept)


def test_F4_a_dry_run_pins_alphas_own_files_by_outcome():
    outcomes = (
        "stdout:\n"
        "alpha apply (adoption): 3 files to change\n"
        "  new       .claude/alpha/hooks/x.py\n"
        "  new       .claude/skills/commit/SKILL.md\n"
        "  new       CLAUDE.md\n"
    )
    claude_md = "--- a/CLAUDE.md\n+++ b/CLAUDE.md\n@@ -0,0 +1 @@\n+# Project\n"
    text = (
        f"{outcomes}"
        "--- a/.claude/alpha/hooks/x.py\n"
        "+++ b/.claude/alpha/hooks/x.py\n"
        "@@ -0,0 +1,2 @@\n"
        "+import sys\n"
        "+print(sys.argv)\n"
        f"{claude_md}"
        "--- a/.claude/skills/commit/SKILL.md\n"
        "+++ b/.claude/skills/commit/SKILL.md\n"
        "@@ -0,0 +1 @@\n"
        "+# Skill\n"
        "stderr:\n"
    )
    assert without_own_diffs(text) == f"{outcomes}{claude_md}stderr:\n"


@pytest.mark.parametrize("scenario", sorted(p.stem for p in SCENARIOS.glob("*.json")))
def test_F4_generated_files_match_their_pins(
    tmp_path: Path, scenario: str, git_env: None
):
    root = generated_repo(tmp_path, scenario)
    paths = git(root, "ls-files").splitlines()
    check_pin(
        f"{scenario}/files",
        {
            path: normalize((root / path).read_text("utf-8"), root)
            for path in paths
            if not alphas_own(path)
        },
    )


PLAN = """# Pin: plan

## Task 1 (add-note): Add a note

`docs: Add a note`

- Files: create `NOTE.md`.

## Task 2 (extend-note): Extend the note

`docs: Extend the note`

- Files: change `NOTE.md`.
"""


def _run(entries: dict[str, str], root: Path, *args: str) -> str:
    done = run_cli(*args)
    command = f"{len(entries) + 1:02} $ alpha {' '.join(args)}"
    key = normalize(f"{command} (exit {done.returncode})", root)
    entries[key] = normalize(f"stdout:\n{done.stdout}stderr:\n{done.stderr}", root)
    return key


@pytest.mark.parametrize("scenario", sorted(p.stem for p in SCENARIOS.glob("*.json")))
def test_F4_commands_match_their_pins(tmp_path: Path, scenario: str, git_env: None):
    project = generated_repo(tmp_path / "project", scenario)
    entries: dict[str, str] = {}
    _run(entries, tmp_path, "status", str(project))
    _run(entries, tmp_path, "update", str(project), "--dry-run")
    answers = project / ".claude" / "alpha" / "project.json"
    data = json.loads(answers.read_text())
    data["git"]["scopes"].append("docs")
    answers.write_text(json.dumps(data, indent=2))
    _run(entries, tmp_path, "update", str(project), "--dry-run")
    _run(entries, tmp_path, "update", str(project))
    _run(entries, tmp_path, "commit", str(project), "--body", "pin")
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(project), str(clone))
    _run(entries, tmp_path, "update", str(clone), "--dry-run")
    _run(entries, tmp_path, "session-start", str(project))
    _run(entries, tmp_path, "update-branch", str(project))
    folder = project / "docs" / "alpha" / "features" / "2026-10-19-pin"
    folder.mkdir(parents=True)
    (folder / "plan.md").write_text(PLAN)
    _run(entries, tmp_path, "plan", "check", str(folder))
    shutil.rmtree(folder)
    _run(entries, tmp_path, "hooks", "off", str(project))
    _run(entries, tmp_path, "hooks", "on", str(project))
    _run(entries, tmp_path, "purge", str(project))
    check_pin(f"{scenario}/commands", entries)


def test_F4_adoption_commands_match_their_pin(tmp_path: Path, git_env: None):
    repo = existing_repo(tmp_path / "legacy")
    adoption_answers(repo)
    entries: dict[str, str] = {}
    _run(entries, tmp_path, "adopt", "survey", str(repo))
    dry_run = _run(entries, tmp_path, "apply", str(repo), "--dry-run")
    entries[dry_run] = without_own_diffs(entries[dry_run])
    _run(entries, tmp_path, "apply", str(repo))
    _run(entries, tmp_path, "commit", str(repo))
    check_pin("adoption/commands", entries)


def _hook_case(repo: Path, case: dict[str, Any]) -> str:
    def here(text: str) -> str:
        return text.replace("<repo>", str(repo))

    for rel, text in case["files"].items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(here(text))
    for args in case["git"]:
        git(repo, *[here(arg) for arg in args])
    if case["script"] == "commit-msg":
        (repo / ".git" / "COMMIT_EDITMSG").write_text(case["message"])
        command = ["sh", ".claude/alpha/githooks/commit-msg", ".git/COMMIT_EDITMSG"]
        stdin = ""
    else:
        command = [sys.executable, f".claude/alpha/hooks/{case['script']}"]
        stdin = here(json.dumps(case["input"]))
    done = subprocess.run(
        command,
        cwd=repo,
        input=stdin,
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(repo)},
    )
    return f"exit {done.returncode}\nstdout:\n{done.stdout}stderr:\n{done.stderr}"


def test_F4_hooks_match_their_pins(tmp_path: Path, git_env: None):
    template = generated_repo(tmp_path / "template", "python-ml-single")
    cases = json.loads((GOLDEN / "hooks" / "cases.json").read_text())
    entries: dict[str, str] = {}
    for case in cases:
        repo = tmp_path / "repo"
        shutil.copytree(template, repo, symlinks=True)
        entries[f"{case['script']} {case['name']}"] = normalize(
            _hook_case(repo, case), repo
        )
        shutil.rmtree(repo)
    check_pin("hooks/decisions", entries)
