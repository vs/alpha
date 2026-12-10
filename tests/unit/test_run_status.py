"""alpha status --run: a build's state from its ledger (spec, R8.11)."""

from dataclasses import replace
from pathlib import Path

from alpha.run_status import Commit, Run, describe, plan_tasks, read_ledger

LEDGER = """# Ledger: docs/alpha/features/2026-12-09-parser/plan.md
Pre-flight: no shared interfaces
Task 1: complete (commits a1..b2, tests: uv run pytest → 3 passed)
Task 2: Ruling: one error type — the spec names one — none
Q1: Task 2: confirmation: keep the old flag? — provisional: kept — affects: Task 2
Task 2: complete (commits b2..c3, tests: uv run pytest → 5 passed)
Task 3: blocked — the fake server never answers
Q2: Task 3: decision: retry on 503? — provisional: no retry — affects: Task 3
Q1: answered — Keep it — kept
Run: interrupted — Task 4 step 2
"""

PLAN = """# Parser: plan

## Task 1: Tokens

## Task 2: Errors

## Task 3: Fetch

## Task 4: CLI

## Rework 1

## Task R1: Retry on 503
"""

NOW = 1_800_000_000.0
RESUMED = read_ledger(LEDGER + "Run: resumed\n")
RUN = Run(
    slug="2026-12-09-parser",
    worktree=Path("/repo/.claude/worktrees/parser"),
    branch="feat/parser",
    ledger=read_ledger(LEDGER),
    tasks=plan_tasks(PLAN),
    last_commit=Commit("c3c3c3c", "feat(parser): Add errors", NOW - 14 * 60),
    heartbeat=NOW - 2 * 60,
    orchestrator="a1b2c3d4",
    activity=NOW - 2 * 60,
)


def test_R8_11_the_ledger_names_what_is_done_blocked_and_open():
    ledger = read_ledger(LEDGER)
    assert ledger.plan == "docs/alpha/features/2026-12-09-parser/plan.md"
    assert ledger.complete == frozenset({"1", "2"})
    assert ledger.blocked == {"3": "the fake server never answers"}
    assert ledger.questions == [
        "Q2: Task 3: decision: retry on 503? — provisional: no retry — affects: Task 3"
    ]
    assert ledger.interrupted == "Task 4 step 2"
    assert RESUMED.interrupted is None


def test_R8_11_plan_tasks_include_rework_tasks():
    assert plan_tasks(PLAN) == [
        ("1", "Tokens"),
        ("2", "Errors"),
        ("3", "Fetch"),
        ("4", "CLI"),
        ("R1", "Retry on 503"),
    ]


def test_R8_11_a_run_with_recent_activity_is_live():
    assert describe(replace(RUN, ledger=RESUMED), NOW).splitlines() == [
        "Run: 2026-12-09-parser",
        "Worktree: /repo/.claude/worktrees/parser (branch feat/parser)",
        "Plan: docs/alpha/features/2026-12-09-parser/plan.md",
        "Tasks: 2 of 5 complete, 1 blocked",
        "Current: Task 4: CLI",
        "Last commit: c3c3c3c feat(parser): Add errors (14 min ago)",
        "Heartbeat: 2 min ago",
        "Orchestrator: a1b2c3d4",
        "State: live, last activity 2 min ago",
        "Open questions: 1",
        "  Q2: Task 3: decision: retry on 503? — provisional: no retry — "
        "affects: Task 3",
        "Blocked: 1",
        "  Task 3: the fake server never answers",
    ]


def test_R8_11_a_run_quiet_for_20_minutes_is_stopped():
    """A laptop that slept kills the orchestrator without a word: the
    activity age is what tells it apart from a long task."""
    quiet = replace(
        RUN,
        ledger=RESUMED,
        activity=NOW - 3 * 3600 - 5 * 60,
        heartbeat=None,
        orchestrator=None,
    )
    lines = describe(quiet, NOW).splitlines()
    assert "Heartbeat: none" in lines
    assert "Orchestrator: not recorded" in lines
    assert "State: stopped, no activity for 3 h 5 min" in lines
    edge = describe(replace(RUN, ledger=RESUMED, activity=NOW - 20 * 60), NOW)
    assert "State: stopped, no activity for 20 min" in edge.splitlines()


def test_R8_11_an_interrupted_run_says_where_it_stopped():
    lines = describe(RUN, NOW).splitlines()
    assert "State: interrupted at Task 4 step 2" in lines


def test_R8_11_a_run_needs_stop_is_interrupted_though_fresh():
    """The launcher stops at the run needs after adding a rule: no
    orchestrator exists, so the fresh ledger must not read as live."""
    stopped = read_ledger(
        "# Ledger: docs/alpha/features/2026-12-09-parser/plan.md\n"
        "Run need: added Bash(cargo *) to /repo/.claude/settings.local.json\n"
        "Run: interrupted — run needs\n"
    )
    fresh = replace(
        RUN, ledger=stopped, heartbeat=None, orchestrator=None, activity=NOW - 60
    )
    lines = describe(fresh, NOW).splitlines()
    assert "Current: Task 1: Tokens" in lines
    assert "State: interrupted at run needs" in lines


def test_R8_11_a_finished_run_has_no_current_task():
    done = LEDGER.replace("Run: interrupted — Task 4 step 2\n", "") + (
        "Task 4: complete (commits c3..d4, tests: uv run pytest → 6 passed)\n"
        "Task R1: complete (commits d4..e5, tests: uv run pytest → 7 passed)\n"
    )
    lines = describe(replace(RUN, ledger=read_ledger(done)), NOW).splitlines()
    assert "Tasks: 4 of 5 complete, 1 blocked" in lines
    assert "Current: none, every task is complete or blocked" in lines


def test_R8_11_an_unreadable_plan_still_reports_the_rest():
    lines = describe(replace(RUN, tasks=None, last_commit=None), NOW).splitlines()
    assert "Tasks: unknown, the plan can't be read" in lines
    assert "Last commit: none" in lines
    assert "Current: unknown" in lines
