"""Who owns each file alpha writes, and how a sync treats it (spec, Rule 3
and the Files by owner table)."""

from _common import protected_glob

from alpha.owners import ROWS, row_of


def test_R8_alphas_hooks_are_replaced():
    row = row_of(".claude/alpha/hooks/x.py", (), ())
    assert (row.owner, row.sync) == ("alpha", "replace")


def test_R8_alphas_copied_skills_are_replaced():
    skill = ".claude/skills/commit/SKILL.md"
    row = row_of(skill, {skill}, ())
    assert (row.owner, row.sync) == ("alpha", "replace")


def test_R8_the_most_specific_row_wins():
    assert row_of(".claude/alpha/project.json", (), ()).owner == "record"
    assert row_of(".claude/settings.json", (), ()).sync == "settings"
    assert row_of(".gitignore", (), ()).sync == "lines"
    working = row_of(".claude/alpha/state/x", (), ())
    assert (working.owner, working.sync) == ("working", "never")


def test_R3_a_path_the_repo_had_is_the_users():
    assert row_of("CLAUDE.md", (), ("CLAUDE.md",)).owner == "user"
    skill = ".claude/skills/commit/SKILL.md"
    row = row_of(skill, {skill}, {skill})
    assert (row.owner, row.sync) == ("user", "never")


def test_R17_the_guard_protects_alphas_rows():
    rows = [
        r
        for r in ROWS
        if r.pattern.startswith(".claude/alpha/") and r.owner != "working"
    ]
    assert rows
    for row in rows:
        assert protected_glob(row.pattern + "x", {}) is not None, row
