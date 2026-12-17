"""The spec's Requirements table names tests that exist, and the sections
alpha's messages point to are there."""

import re

from alpha.cli import PLUGIN_ROOT
from alpha.project_json import UPGRADE_SECTION

SPEC = PLUGIN_ROOT / "docs" / "specification.md"
ROW = re.compile(r"^\| (R\d+\.\d+) \|(.*)$", re.MULTILINE)
REF = re.compile(r"`(tests/[\w/.\-]+\.py)::(\w+)`")


def test_each_requirement_names_tests_that_exist():
    rows = ROW.findall(SPEC.read_text("utf-8"))
    assert rows, "no requirement rows found in docs/specification.md"
    problems: list[str] = []
    for rid, rest in rows:
        refs = REF.findall(rest)
        if not refs:
            problems.append(f"{rid}: names no test")
        prefix = f"test_{rid.replace('.', '_')}_"
        for path, name in refs:
            file = PLUGIN_ROOT / path
            if not name.startswith(prefix):
                problems.append(f"{rid}: {name} doesn't start with {prefix}")
            if not file.is_file():
                problems.append(f"{rid}: {path} doesn't exist")
            elif not re.search(rf"^def {name}\(", file.read_text("utf-8"), re.M):
                problems.append(f"{rid}: {path} has no {name}")
    assert problems == []


def test_the_old_kit_messages_point_to_a_section_the_spec_has():
    headings = re.findall(r"^#+ (.+)$", SPEC.read_text("utf-8"), re.MULTILINE)
    assert UPGRADE_SECTION in headings


OVERHAUL = PLUGIN_ROOT / "docs" / "alpha" / "features" / "2026-12-17-alpha-overhaul"
OLD_ID = re.compile(r"\bR[0-9]+\.[0-9]+\b")


def _change_rows() -> list[list[str]]:
    lines = (OVERHAUL / "change-list.md").read_text("utf-8").splitlines()
    return [line.strip("|").split("|") for line in lines if line.startswith("| C")]


def test_F2_change_list_accounts_for_every_old_id():
    old_ids = set(OLD_ID.findall(SPEC.read_text("utf-8")))
    assert len(old_ids) == 70, (
        "docs/specification.md no longer holds the 2.14.1 specification's 70 ids: "
        "read it with git show a5393a7:docs/specification.md instead"
    )
    new_spec = (OVERHAUL / "new-specification.md").read_text("utf-8")
    requirements = set(re.findall(r"^\| (R\d+) \(", new_spec, re.MULTILINE))
    rules = set(re.findall(r"^(\d+)\. \*\*", new_spec, re.MULTILINE))
    families = set(re.findall(r"^### (.+)$", new_spec, re.MULTILINE))
    rows = _change_rows()
    assert rows, "no change rows found in change-list.md"
    problems: list[str] = []
    seen: dict[str, str] = {}
    for row in rows:
        cid, verdict, old, new, _why, approved = (cell.strip() for cell in row)
        for old_id in OLD_ID.findall(old):
            if old_id in seen:
                problems.append(f"{old_id}: in {seen[old_id]} and {cid}")
            seen[old_id] = cid
        if verdict in ("changed", "dropped", "renamed") and not re.fullmatch(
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
