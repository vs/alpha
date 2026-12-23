from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "project-files"
SKILL = ROOT / "skills" / "commit" / "SKILL.md"
AGENT = ROOT / "agents" / "committer.md"


def test_skill_frontmatter():
    lines = SKILL.read_text().splitlines()
    assert lines[0] == "---"
    end = lines.index("---", 1)
    assert "name: commit" in lines[1:end]
    assert any(line.startswith("description: ") for line in lines[1:end])
    # It commits, so Claude doesn't start it on its own (agnix --strict).
    assert "disable-model-invocation: true" in lines[1:end]


def test_agent_keeps_frontmatter():
    text = AGENT.read_text()
    assert text.startswith("---\nname: committer\n")
