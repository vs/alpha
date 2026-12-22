"""Who owns each file alpha writes, and how a sync treats it (spec, Rule 3
and the Files by owner table)."""

from _common import protected_glob

from alpha.cli import PLUGIN_ROOT
from alpha.generate import copied_files
from alpha.owners import ROWS, alpha_files, row_of


def test_R8_alphas_hooks_are_replaced():
    row = row_of(".claude/alpha/hooks/x.py", (), ())
    assert (row.owner, row.sync) == ("alpha", "replace")


def test_R8_alphas_copied_skills_are_replaced():
    skill = ".claude/skills/commit/SKILL.md"
    row = row_of(skill, {skill}, ())
    assert (row.owner, row.sync) == ("alpha", "replace")


def test_R8_every_skill_and_agent_the_kit_copies_can_be_retired():
    copies = [
        p
        for p in copied_files(PLUGIN_ROOT)
        if p.startswith((".claude/skills/", ".claude/agents/"))
    ]
    assert copies
    assert set(copies) <= alpha_files((), copies)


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


def test_R3_a_file_in_alphas_own_folders_is_never_the_users():
    hook = ".claude/alpha/hooks/_common.py"
    row = row_of(hook, (), (hook,))
    assert (row.owner, row.sync, row.purge) == ("alpha", "replace", "delete")


def test_R17_the_guard_protects_alphas_rows():
    rows = [
        r
        for r in ROWS
        if r.pattern.startswith(".claude/alpha/") and r.owner != "working"
    ]
    assert rows
    for row in rows:
        assert protected_glob(row.pattern + "x", {}) is not None, row


def test_R31_an_import_contract_merges_and_outlives_alpha():
    for path in ("core/importlinter.toml", "importlinter.toml"):
        row = row_of(path, (), ())
        assert (row.owner, row.sync, row.purge) == ("shared", "merge", "lines")
    assert row_of("core/my-importlinter.toml", (), ()).purge == "keep"
    for path in ("packages/ui/.component-edges.cjs", ".component-edges.cjs"):
        row = row_of(path, (), ())
        assert (row.owner, row.sync, row.purge) == ("shared", "merge", "rule-comments")


def test_R18_purge_deletes_only_what_alpha_rendered_of_its_docs():
    spec = "docs/alpha/specification.md"
    assert row_of(spec, (), ()).purge == "rendered"
    assert row_of(spec, (), (spec,)).purge == "keep"
