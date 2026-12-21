from alpha.cli import PLUGIN_ROOT

DECISION = PLUGIN_ROOT / "project-files" / "skills" / "decision" / "SKILL.md"


def test_decision_skill_frontmatter():
    text = DECISION.read_text()
    assert text.startswith("---\nname: decision\ndescription: ")
    assert "allowed-tools" not in text.split("\n---\n", 1)[0]


def test_decision_skill_stays_short():
    assert len(DECISION.read_text().splitlines()) <= 60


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
