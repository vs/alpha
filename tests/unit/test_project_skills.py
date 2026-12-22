import re
from pathlib import Path

import _common
import review
from helpers import git

from alpha.cli import PLUGIN_ROOT
from alpha.plan_check import ITEM_NAME
from alpha.render.docs import EXCEPTIONS_SECTION

DECISION = PLUGIN_ROOT / "project-files" / "skills" / "decision" / "SKILL.md"


def test_decision_skill_frontmatter():
    text = DECISION.read_text()
    assert text.startswith("---\nname: decision\ndescription: ")
    assert "allowed-tools" not in text.split("\n---\n", 1)[0]


def test_decision_skill_stays_short():
    assert len(DECISION.read_text().splitlines()) <= 60


def test_decision_skill_contract(tmp_path: Path, git_env: None):
    """The trailer the skill has Claude write is one the review reads, and the
    table it names is the one alpha renders into CONTRIBUTING.md."""
    text = DECISION.read_text()
    assert f"`{EXCEPTIONS_SECTION[0]}`" in text
    (form,) = re.findall(r"`([^`]*F-x{6} \(<name>\) <[^`]*>)`", text)
    named = form.replace("x" * 6, "0000aa").replace("<name>", "unbounded-reads")
    trailer = re.sub(r"<[^>]*>", "Reads are bounded.", named)
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "chore: Start")
    git(tmp_path, "switch", "-q", "-c", "fix/reads")
    git(
        tmp_path,
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        f"fix: Bound reads\n\n{trailer}",
    )
    assert review.accepts_since(tmp_path, None) == [trailer]


REVIEWER = PLUGIN_ROOT / "project-files" / "agents" / "principles-reviewer.md"


def frontmatter(text: str) -> dict[str, str]:
    head = text.split("\n---\n", 1)[0].removeprefix("---\n")
    return {
        k.strip(): v.strip()
        for k, _, v in (line.partition(":") for line in head.splitlines())
    }


def test_reviewer_agent_frontmatter():
    meta = frontmatter(REVIEWER.read_text())
    assert meta["name"] == "principles-reviewer"
    assert len(meta["description"]) > 60
    tools = {t.strip() for t in meta["tools"].split(",")}
    assert tools == {"Read", "Grep", "Glob", "Bash"}
    assert "model" not in meta


def test_reviewer_agent_contract():
    text = REVIEWER.read_text()
    for piece in (
        "python3 .claude/alpha/hooks/review.py brief",
        '"tree"',
        '"checked"',
        '"findings"',
        "`Kind: follow-up`",
        '"name"',
        '"principle"',
        '"file"',
        '"line"',
        '"problem"',
        '"fix"',
        "`spec`",
        "```json",
    ):
        assert piece in text, piece
    assert len(text.splitlines()) <= 100


def test_R36_hooks_and_cli_name_items_alike():
    assert _common.ITEM_NAME == ITEM_NAME
