"""The full track: brainstorm, plan, execute and autopilot (spec, R39
(full-track) to R43 (named-agents))."""

import re
import tomllib

import pytest
from helpers import assert_cli_calls_are_real, assert_cli_through_plugin_root

from alpha.cli import PLUGIN_ROOT

SKILLS = PLUGIN_ROOT / "skills"
FULL_TRACK = ["brainstorm", "plan", "execute", "autopilot"]


def _skill(name: str) -> str:
    return (SKILLS / name / "SKILL.md").read_text()


def _autopilot_mode() -> str:
    """execute's Autopilot mode, kept beside SKILL.md to hold its size."""
    return (SKILLS / "execute" / "autopilot.md").read_text()


def _launcher_section(n: int) -> str:
    return _skill("autopilot").split(f"## {n}. ")[1].split("\n## ")[0]


def test_R40_the_heartbeat_tells_a_live_run_from_a_dead_one():
    """A 40-minute task left the ledger untouched while the run worked, and a
    run that died in a laptop's sleep looked the same: the heartbeat, the
    commits and the edits tell them apart."""
    launch = _launcher_section(2)
    assert "`orchestrator: <agent id>`" in launch
    assert "`<worktree>/.claude/alpha/notes/heartbeat`" in launch
    assert "status <root> --build`" in launch and "by hand" in launch
    beat = next(line for line in _autopilot_mode().splitlines() if "heartbeat" in line)
    for part in (
        "`touch .claude/alpha/notes/heartbeat`",
        "dispatch and completion",
        "ledger line",
        "every brief",
        "Never rewrite it",
        "every Bash call",
        "`Running:`",
        "backstop",
    ):
        assert part in beat, part
    assert "heartbeat" in _launcher_section(4)


@pytest.mark.parametrize("name", FULL_TRACK)
def test_full_track_credits_superpowers_with_the_full_license(name: str):
    credit = re.search(r"<!--(.*?)-->", _skill(name), re.S)
    assert credit and "superpowers" in credit.group(1)
    assert "Copyright (c) 2025 Jesse Vincent" in credit.group(1)
    assert 'THE SOFTWARE IS PROVIDED "AS IS"' in credit.group(1)


def test_principles_the_full_track_names_exist_in_the_kit():
    kit = tomllib.loads((PLUGIN_ROOT / "defaults" / "defaults.toml").read_text())
    ids = {p["id"] for p in kit["principles"]}
    for name in FULL_TRACK:
        named = set(re.findall(r"\(`([a-z]+(?:-[a-z]+)+)`\)", _skill(name)))
        assert named, f"{name}: name principles as (`id`)"
        assert named <= ids, (name, named - ids)


def test_R43_every_agent_alpha_starts_is_named():
    """Research and builder-check agents showed as "general-purpose" in
    Claude Code's agent list, while the build's roles had names. A prompt
    naming an agent or skill that doesn't exist fails only when it runs."""
    for agent in ("researcher", "spec-checker", "auditor"):
        text = (PLUGIN_ROOT / "agents" / f"{agent}.md").read_text()
        front = text.split("---")[1]
        assert f"\nname: {agent}\n" in front, agent
        assert "\nmodel: inherit\n" in front, agent
        assert "\ndisallowedTools: Edit, Write, NotebookEdit\n" in front, agent
        assert "\ntools:" not in front, agent
    for path in sorted(SKILLS.rglob("*.md")):
        text = path.read_text().replace("never `general-purpose`", "")
        assert "general-purpose" not in text, path
    names = (SKILLS / "execute" / "reviews.md").read_text()
    for name in (
        "`Checkpoint follow-up review after Task <N>`",
        "`Final follow-up review`",
    ):
        assert name in names, name
    agents = {p.stem for p in (PLUGIN_ROOT / "agents").glob("*.md")}
    skills = {p.name for p in SKILLS.iterdir() if p.is_dir()}
    prompts = ("skills", "agents", "project-files/skills", "project-files/agents")
    for folder in prompts:
        for path in sorted((PLUGIN_ROOT / folder).rglob("*.md")):
            named = set(re.findall(r"`alpha:([a-z-]+)`", path.read_text()))
            assert named <= agents | skills, (path, named - agents - skills)


def test_R43_agent_prompts_call_real_commands():
    """The task reviewer was told to run a bare `alpha status --build`,
    which runs whatever alpha the session's PATH holds, not the loaded
    plugin: there it was 2.13.1, which has no `--build`. A path under the
    plugin root that doesn't exist fails only when an agent reads it."""
    for path in sorted((PLUGIN_ROOT / "agents").glob("*.md")):
        assert_cli_through_plugin_root(path.name, path.read_text())
        assert_cli_calls_are_real(path.name, path.read_text())
