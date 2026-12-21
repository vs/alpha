from helpers import PROMPT_NAMES

from alpha.cli import PLUGIN_ROOT

DO = PLUGIN_ROOT / "skills" / "do"
PLAYBOOKS = DO / "playbooks"


def test_the_router_lists_every_playbook_file():
    listed = PROMPT_NAMES["playbook"].findall((DO / "SKILL.md").read_text())
    assert listed, "list the playbooks as rows of the table in section 2"
    assert {p.name for p in PLAYBOOKS.glob("*.md")} <= set(listed)
