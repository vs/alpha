"""What a user observes, pinned as golden files: a change to the output of
alpha shows up as a diff of a file under tests/fixtures/golden/."""

import json
import os
import re
from pathlib import Path

import pytest
from helpers import PLUGIN_ROOT, SCENARIOS, generated_repo, git

GOLDEN = PLUGIN_ROOT / "tests" / "fixtures" / "golden"
KIT_VERSION = json.loads((PLUGIN_ROOT / ".claude-plugin" / "plugin.json").read_text())[
    "version"
]
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
HASH = re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")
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
        f"made 2026-10-19 by {KIT_VERSION} at 1a2b3c4 in {tmp_path}/x.py\n"
        "colour #0b5fff, deadline R12\n"
    )
    assert normalize(text, tmp_path) == (
        "made <date> by <kit-version> at <hash> in <tmp>/x.py\n"
        "colour #0b5fff, deadline R12\n"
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


ALPHAS_OWN = (".claude/alpha/", ".claude/agents/", ".claude/skills/")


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
            if not path.startswith(ALPHAS_OWN)
        },
    )
