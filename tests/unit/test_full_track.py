"""The full track: brainstorm, plan, execute and autopilot (spec, R39
(full-track) to R43 (named-agents))."""

import re

import pytest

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


def test_R43_follow_up_reviews_are_named():
    """The build's roles show by name in Claude Code's agent list, the
    follow-up principles reviews too."""
    names = (SKILLS / "execute" / "reviews.md").read_text()
    for name in (
        "`Checkpoint follow-up review after Task <N>`",
        "`Final follow-up review`",
    ):
        assert name in names, name
