"""The specification keeps its shape, its Requirements table names tests that
exist, the overhaul's change list accounts for every id of the old spec, its
release notes name every row that changes something, and the docs map ties only
the CLI to it."""

import json
import re

from helpers import NEEDS_APPROVAL, change_rows, history_file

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
    assert len(text.split()) <= 9000
    assert "approved by the user on" not in text
    ids = REQUIREMENT_ROW.findall(text)
    assert ids, "no requirement rows found in docs/specification.md"
    assert [rid for rid in ids if not REQUIREMENT_ID.fullmatch(rid)] == []
    glossary = _glossary_rows(text)
    assert glossary, "docs/specification.md has no glossary rows"
    assert [row for row in glossary if len(row) < 3 or not row[0] or not row[1]] == []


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


OVERHAUL = PLUGIN_ROOT / "docs" / "alpha" / "features" / "2026-12-17-alpha-overhaul"
OLD_ID = re.compile(r"\bR[0-9]+\.[0-9]+\b")


def test_F2_change_list_accounts_for_every_old_id():
    old_spec = history_file("v2.14.1", "docs/specification.md")
    old_ids = set(OLD_ID.findall(old_spec))
    assert len(old_ids) == 70, "v2.14.1's docs/specification.md holds 70 ids"
    new_spec = SPEC.read_text("utf-8")
    requirements = set(re.findall(r"^\| (R\d+) \(", new_spec, re.MULTILINE))
    rules = set(re.findall(r"^(\d+)\. \*\*", new_spec, re.MULTILINE))
    families = set(re.findall(r"^### (.+)$", new_spec, re.MULTILINE))
    rows = change_rows(OVERHAUL / "change-list.md")
    assert rows, "no change rows found in change-list.md"
    problems: list[str] = []
    seen: dict[str, str] = {}
    for row in rows:
        cid, verdict, old, new, _why, approved = row
        for old_id in OLD_ID.findall(old):
            if old_id in seen:
                problems.append(f"{old_id}: in {seen[old_id]} and {cid}")
            seen[old_id] = cid
        if verdict in NEEDS_APPROVAL and not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}", approved
        ):
            problems.append(f"{cid}: {verdict} but not approved")
        if verdict == "dropped":
            continue
        if not new:
            problems.append(f"{cid}: {verdict} but names nothing new")
        problems += [
            f"{cid}: {rid} isn't a requirement of the new specification"
            for rid in re.findall(r"\bR\d+\b", new)
            if rid not in requirements
        ]
        problems += [
            f"{cid}: Rule {n} isn't a rule of the new specification"
            for n in re.findall(r"\bRule (\d+)", new)
            if n not in rules
        ]
        problems += [
            f"{cid}: Families has no table {name}"
            for name in re.findall(r"Families: ([\w ]+)", new)
            if name.strip() not in families
        ]
    problems += [f"{old_id}: no row" for old_id in sorted(old_ids - seen.keys())]
    assert problems == []


RENAMED_COMMANDS = (
    "/alpha:hooks-off",
    "alpha hooks off",
    "alpha status --build",
    "alpha build record",
    "alpha build clean",
)


def test_release_notes_name_changed_rows():
    notes = (OVERHAUL / "release-notes.md").read_text("utf-8")
    rows = change_rows(OVERHAUL / "change-list.md")
    named = [row[0] for row in rows if row[1] in NEEDS_APPROVAL]
    assert named, "no changed, dropped or renamed rows found in change-list.md"
    assert [cid for cid in named if cid not in notes] == []
    assert [name for name in RENAMED_COMMANDS if f"`{name}`" not in notes] == []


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
