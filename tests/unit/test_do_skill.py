import re

from alpha.cli import PLUGIN_ROOT

DO = PLUGIN_ROOT / "skills" / "do"
PLAYBOOKS = DO / "playbooks"


def _table_files() -> list[str]:
    router = (DO / "SKILL.md").read_text()
    return re.findall(r"^\| [^|]+ \| `([a-z-]+\.md)` \|", router, re.M)


def test_the_router_lists_every_playbook_file():
    listed = _table_files()
    assert listed, "list the playbooks as rows of the table in section 2"
    assert {p.name for p in PLAYBOOKS.glob("*.md")} <= set(listed)
