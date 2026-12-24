"""The specification keeps its shape, its Requirements table names tests that
exist, and the docs map ties only the CLI to it."""

import json
import re

import pytest

from alpha.cli import PLUGIN_ROOT

SPEC = PLUGIN_ROOT / "docs" / "specification.md"
TESTS = PLUGIN_ROOT / "tests"
REQUIREMENT_ROW = re.compile(r"^\| (R\d+[^|]*?) \|", re.MULTILINE)
REQUIREMENT_ID = re.compile(r"R(\d+) \([a-z0-9]+(-[a-z0-9]+){1,2}\)")
GLOSSARY_HEADER = "| Term | Meaning | Avoid |"
OLD_FORMAT = re.compile(
    r"""ignoreUntil|mutants|proven_hash|review_mode|max_lines|max_files"""
    r"""|["'](?:manifest|decisions?)["'](?!: "block")"""
)
NO_TEST = "Checked by: review"


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _glossary_rows(text: str) -> list[list[str]]:
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(GLOSSARY_HEADER))
    rows: list[list[str]] = []
    for line in lines[start + 2 :]:
        if not line.startswith("|"):
            break
        rows.append(_cells(line))
    return rows


def _requirement_rows() -> list[list[str]]:
    rows = [
        _cells(line)
        for line in SPEC.read_text("utf-8").splitlines()
        if REQUIREMENT_ROW.match(line)
    ]
    assert rows, "no requirement rows found in docs/specification.md"
    return rows


def test_spec_shape():
    text = SPEC.read_text("utf-8")
    headings = re.findall(r"^## (.+)$", text, re.MULTILINE)
    assert headings == ["Concepts", "Rules", "Families", "Requirements", "Commands"]
    assert "approved by the user on" not in text
    ids = REQUIREMENT_ROW.findall(text)
    assert ids, "no requirement rows found in docs/specification.md"
    assert [rid for rid in ids if not REQUIREMENT_ID.fullmatch(rid)] == []
    glossary = _glossary_rows(text)
    assert glossary, "docs/specification.md has no glossary rows"
    assert [row for row in glossary if len(row) < 3 or not row[0] or not row[1]] == []


@pytest.mark.parametrize(
    ("doc", "cap"),
    [("docs/specification.md", 2850), ("CLAUDE.md", 1200), ("README.md", 400)],
)
def test_F1_docs_stay_under_their_caps(doc: str, cap: int):
    assert len((PLUGIN_ROOT / doc).read_text("utf-8").split()) <= cap


def test_each_requirement_names_tests_that_exist():
    """A Test cell's parts are separated by `;`; each names test files in
    backticks, comma-separated, or holds `Checked by: review`, where a
    backticked `.py` name is still a test file it names."""
    problems: list[str] = []
    for row in _requirement_rows():
        rid, cell = row[0], row[-1]
        number = rid.split()[0].removeprefix("R")
        for part in cell.split(";"):
            if NO_TEST in part:
                files = re.findall(r"`([^`]+\.py)`", part)
            else:
                files = re.findall(r"`([^`]+)`", part)
                if not files:
                    problems.append(f"{rid}: {part.strip()!r} names no test file")
            for path in files:
                file = TESTS / path
                if not file.is_file():
                    problems.append(f"{rid}: tests/{path} doesn't exist")
                elif not re.search(
                    rf"^def test_R{number}_[A-Za-z]", file.read_text("utf-8"), re.M
                ):
                    problems.append(f"{rid}: tests/{path} has no test_R{number}_ test")
    assert problems == []


def test_nothing_is_planned():
    assert [row[0] for row in _requirement_rows() if "planned" in row[-1]] == []


def test_docs_map_leaves_skills_out():
    answers = json.loads(
        (PLUGIN_ROOT / ".claude" / "alpha" / "project.json").read_text("utf-8")
    )
    paths = [
        path
        for mapping in answers["documentation"]["mappings"]
        for path in mapping["paths"]
    ]
    assert {"src/alpha/cli.py", "bin/alpha"} <= set(paths)
    assert [path for path in paths if path.startswith("skills/")] == []


def test_no_old_formats():
    """No code reads a key only 1.x or 2.x wrote. `manifest`,
    `decisions` and `decision` are common words, so only the quoted key counts,
    and `"decision": "block"` is a hook's answer to Claude Code."""
    files = [
        file
        for folder in ("src", "project-files")
        for file in sorted((PLUGIN_ROOT / folder).rglob("*.py"))
    ]
    assert files, "no code found under src/ and project-files/"
    found = [
        f"{file.relative_to(PLUGIN_ROOT)}:{number}: {key}"
        for file in files
        for number, line in enumerate(file.read_text("utf-8").splitlines(), 1)
        for key in OLD_FORMAT.findall(line)
    ]
    assert found == []
