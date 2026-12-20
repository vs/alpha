import re
import tomllib

import pytest

from alpha.cli import PLUGIN_ROOT

DO = PLUGIN_ROOT / "skills" / "do"
PLAYBOOKS = DO / "playbooks"


def _router() -> str:
    return (DO / "SKILL.md").read_text()


def _table_files() -> list[str]:
    return re.findall(r"^\| [^|]+ \| `([a-z-]+\.md)` \|", _router(), re.M)


def _playbook(name: str) -> str:
    return (PLAYBOOKS / name).read_text()


def _kit_principle_ids() -> set[str]:
    kit = tomllib.loads((PLUGIN_ROOT / "defaults" / "defaults.toml").read_text())
    return {p["id"] for p in kit["principles"]}


def test_the_router_lists_every_playbook_file_and_no_other():
    listed = _table_files()
    assert listed, "list the playbooks as rows of the table in section 2"
    assert sorted(listed) == sorted(p.name for p in PLAYBOOKS.glob("*.md"))


@pytest.mark.parametrize("name", sorted(p.name for p in PLAYBOOKS.glob("*.md")))
def test_each_playbook_has_a_title_and_ends_with_its_reply(name: str):
    lines = _playbook(name).strip().splitlines()
    assert lines[0].startswith("# ")
    assert lines[-1].startswith("**Reply:**")


def test_the_router_stops_outside_an_alpha_project():
    check = _router().split("## 1. Check the project")[1].split("\n## ")[0]
    assert "`installed` key" in check and "/alpha:install" in check
    assert "and stop" in check


def test_the_router_credits_pstack_with_the_full_license():
    credit = re.search(r"<!--(.*?)-->", _router(), re.S)
    assert credit and "pstack" in credit.group(1)
    assert "Copyright (c) 2026 Lauren Tan" in credit.group(1)
    assert 'THE SOFTWARE IS PROVIDED "AS IS"' in credit.group(1)


def test_principles_the_skill_names_exist_in_the_kit():
    texts = [_router(), *(_playbook(p.name) for p in PLAYBOOKS.glob("*.md"))]
    named = {
        name
        for text in texts
        for name in re.findall(r"\(`([a-z]+(?:-[a-z]+)+)`\)", text)
    }
    assert named, "name principles as (`id`)"
    assert named <= _kit_principle_ids(), named - _kit_principle_ids()


def test_open_product_areas_are_named_not_settled():
    assert not (PLAYBOOKS / "specify.md").exists()
    feature = _playbook("feature.md")
    areas = next(
        line for line in feature.splitlines() if line.startswith("2. Find the product")
    )
    assert "`/alpha:update <area>` request; don't settle it here" in areas
    assert "Only `/alpha:update` settles one" in _router()


def test_tests_fail_first_but_are_committed_with_their_code():
    for name in ("feature.md", "bug-fix.md"):
        text = _playbook(name)
        assert "must fail" in text, name
        assert "`clean-history`" in text, name


def test_pause_and_pickup_share_the_resume_note():
    note = ".claude/alpha/notes/resume-<branch>.md"
    assert note in _playbook("pause.md")
    assert note in _playbook("session-pickup.md")
    assert "git worktree list" in _playbook("session-pickup.md")
    ledger = ".claude/alpha/notes/<slug>/progress.md"
    assert ledger in _playbook("pause.md")
    pickup = _playbook("session-pickup.md")
    assert ledger in pickup and "`/alpha:execute`" in pickup
    assert "`/alpha:autopilot`" in pickup and "by autopilot" in pickup
    assert "`/alpha:autopilot`" in _playbook("pause.md")
