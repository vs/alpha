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
Q1: answered — Keep it — kept
Task 3: blocked — the fake server never answers
Q2: Task 3: decision: retry on 503? — provisional: no retry — affects: Task 3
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
    running=[],
    task_start=None,
    scratch=Path("/repo/.git/worktrees/parser/alpha/tmp/2026-12-09-parser"),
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


def test_R8_11_stamped_lines_read_as_unstamped():
    """`alpha run record` stamps each line; ledgers from before it, and the
    build log's list items, carry none."""
    plain = LEDGER + (
        "Q2 amended: Task 3: decision: retry on 503 twice? — provisional: once\n"
        "Task 4: Ruling: rest states are idle — F7 is silent — the owner may differ\n"
        "- Task 4: blocked — the snapshot differs\n"
    )
    first, *rest = plain.splitlines()
    stamp = "2026-12-13T10:22Z "
    stamped = [
        f"- {stamp}{line[2:]}" if line.startswith("- ") else stamp + line
        for line in rest
    ]
    expected = read_ledger(plain)
    assert expected.complete == frozenset({"1", "2"})
    assert expected.blocked == {
        "3": "the fake server never answers",
        "4": "the snapshot differs",
    }
    assert expected.questions == [
        "Q2: Task 3: decision: retry on 503 twice? — provisional: once"
    ]
    assert expected.interrupted == "Task 4 step 2"
    assert len(expected.spec_rulings) == 1
    assert read_ledger("\n".join([first, *stamped]) + "\n") == expected
    mixed = [stamped[k] if k % 2 else line for k, line in enumerate(rest)]
    assert read_ledger("\n".join([first, *mixed]) + "\n") == expected
    resumed = read_ledger("\n".join([first, *stamped, stamp + "Run: resumed"]))
    assert resumed.interrupted is None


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
        "Scratch: /repo/.git/worktrees/parser/alpha/tmp/2026-12-09-parser/",
        "Plan: docs/alpha/features/2026-12-09-parser/plan.md",
        "Tasks: 2 of 4 complete, 1 blocked",
        "Rework: 0 of 1 complete",
        "Current: Task 4: CLI",
        "Last commit: c3c3c3c feat(parser): Add errors (14 min ago)",
        "Heartbeat: 2 min ago",
        "Orchestrator: a1b2c3d4",
        "Running: none",
        "State: live, last activity 2 min ago",
        "Open questions: 1",
        "  Q2: Task 3: decision: retry on 503? — provisional: no retry — "
        "affects: Task 3",
        "Blocked: 1",
        "  Task 3: the fake server never answers",
    ]


def test_R8_11_status_names_the_running_agents_and_the_tasks_age():
    """A reviewer 20 minutes in and a task nearly two hours old: the status
    tells a slow run from a stuck one."""
    seven = "".join(f"## Task {k}: Step {k}\n" for k in range(1, 7))
    busy = replace(
        RUN,
        ledger=read_ledger("".join(f"Task {k}: complete\n" for k in range(1, 7))),
        tasks=plan_tasks(seven + "## Task 7: CLI\n"),
        running=[
            ("alpha:task-reviewer", NOW - 20 * 60),
            ("alpha:implementer", NOW - 95 * 60),
        ],
        task_start=("Task 6 completed", NOW - 112 * 60),
        scratch=Path("/g/alpha/tmp/s"),
    )
    lines = describe(busy, NOW).splitlines()
    assert "Current: Task 7: CLI, 1 h 52 min since Task 6 completed" in lines
    assert "Scratch: /g/alpha/tmp/s/" in lines
    orchestrator = lines.index("Orchestrator: a1b2c3d4")
    assert lines[orchestrator + 1 : orchestrator + 3] == [
        "Running: alpha:task-reviewer for 20 min",
        "Running: alpha:implementer for 1 h 35 min",
    ]
    planned = replace(busy, running=[], task_start=("the plan was committed", NOW))
    lines = describe(planned, NOW).splitlines()
    assert "Running: none" in lines
    assert "Current: Task 7: CLI, under a minute since the plan was committed" in lines
    done = replace(planned, tasks=plan_tasks(seven))
    lines = describe(done, NOW).splitlines()
    assert "Current: none, every task is complete or blocked" in lines
    lines = describe(replace(RUN, scratch=None), NOW).splitlines()
    assert "Current: Task 4: CLI" in lines
    assert "Scratch: unknown" in lines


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
    assert "Tasks: 3 of 4 complete, 1 blocked" in lines
    assert "Rework: 1 of 1 complete" in lines
    assert "Current: none, every task is complete or blocked" in lines


THIRTEEN = "# Big: plan\n\n" + "".join(
    f"## Task {k}: Step {k}\n\n" for k in range(1, 14)
)


def test_R8_11_answered_or_complete_supersedes_blocked():
    """A run that blocked every task, got its answer and resumed: the old
    blocked lines stay in the append-only ledger but no longer count."""
    resumed = (
        "# Ledger: docs/alpha/features/2026-12-11-big/plan.md\n"
        + "".join(f"Task {k}: blocked — cargo-insta missing\n" for k in range(1, 14))
        + "Q1: Task 1: decision: install cargo-insta? — provisional: none — "
        "affects: Task 1 to 13\n"
        "Q1: answered — install it once and pin it — rework\n"
        + "".join(f"Task {k}: complete (commits a..b)\n" for k in range(1, 6))
    )
    run = replace(RUN, ledger=read_ledger(resumed), tasks=plan_tasks(THIRTEEN))
    lines = describe(run, NOW).splitlines()
    assert "Tasks: 5 of 13 complete" in lines
    assert "Current: Task 6: Step 6" in lines
    assert not any(line.startswith("Blocked:") for line in lines), lines

    reblocked = resumed + "Task 6: blocked — the snapshot differs\n"
    lines = describe(replace(run, ledger=read_ledger(reblocked)), NOW).splitlines()
    assert "Tasks: 5 of 13 complete, 1 blocked" in lines
    assert "Current: Task 7: Step 7" in lines
    assert lines[-2:] == ["Blocked: 1", "  Task 6: the snapshot differs"]

    unblocked = read_ledger(
        "Task 2: blocked — flaky\nTask 3: blocked — slow\nTask 2: complete\n"
    )
    assert unblocked.blocked == {"3": "slow"}
    assert unblocked.complete == frozenset({"2"})


def test_R8_11_rework_tasks_counted_apart():
    plan = THIRTEEN + "## Rework 1\n\n## Task R1: Fix the label\n"
    ledger = read_ledger(
        "# Ledger: docs/alpha/features/2026-12-11-big/plan.md\n"
        + "".join(f"Task {k}: complete (commits a..b)\n" for k in range(1, 14))
    )
    run = replace(RUN, ledger=ledger, tasks=plan_tasks(plan))
    lines = describe(run, NOW).splitlines()
    tasks = lines.index("Tasks: 13 of 13 complete")
    assert lines[tasks + 1 : tasks + 3] == [
        "Rework: 0 of 1 complete",
        "Current: Task R1: Fix the label",
    ]
    plain = describe(replace(run, tasks=plan_tasks(THIRTEEN)), NOW).splitlines()
    assert not any(line.startswith("Rework:") for line in plain), plain


SPEC_RULINGS = (
    "# Ledger: docs/alpha/features/2026-12-09-parser/plan.md\n"
    "Q1: Task 2: decision: retry on 503? — provisional: no retry — affects: Task 2\n"
    "Task 3: Ruling: rest states are idle and done — F7 doesn't name them — "
    "the owner may read it otherwise\n"
    "Task 4: Ruling: one error type — the spec names one — none\n"
    "Task 5: Ruling: kept the old flag\n"
    "Task 4: blocked — the fake server never answers\n"
)


def test_R8_11_rulings_that_touch_the_spec_are_listed_until_asked():
    ledger = read_ledger(SPEC_RULINGS)
    ruling = (
        "Task 3: Ruling: rest states are idle and done — F7 doesn't name them — "
        "the owner may read it otherwise"
    )
    assert ledger.spec_rulings == [ruling]
    lines = describe(replace(RUN, ledger=ledger), NOW).splitlines()
    assert lines[-6:] == [
        "Open questions: 1",
        "  Q1: Task 2: decision: retry on 503? — provisional: no retry — "
        "affects: Task 2",
        "Rulings for the user: 1",
        f"  {ruling}",
        "Blocked: 1",
        "  Task 4: the fake server never answers",
    ]

    unquoted = SPEC_RULINGS + (
        "Q2: Task 3: confirmation: rest states are idle and done? — "
        "provisional: yes — affects: Task 3\n"
    )
    assert read_ledger(unquoted).spec_rulings == [ruling]
    asked = read_ledger(
        unquoted + 'Q3: Task 3: confirmation: are rest states "rest states are '
        'idle and done"? — provisional: yes — affects: Task 3\n'
    )
    assert asked.spec_rulings == []
    lines = describe(replace(RUN, ledger=asked), NOW).splitlines()
    assert not any(line.startswith("Rulings for the user:") for line in lines)
    amended = read_ledger(
        SPEC_RULINGS + "Q1 amended: Task 2: decision: retry on 503, and are rest "
        'states "rest states are idle and done"? — provisional: no retry, yes\n'
    )
    assert amended.spec_rulings == []

    costs = read_ledger(
        "Task 1: Ruling: a — b — the spec says c\n"
        "Task 2: Ruling: d — e — the user may want f\n"
    )
    assert costs.spec_rulings == [
        "Task 1: Ruling: a — b — the spec says c",
        "Task 2: Ruling: d — e — the user may want f",
    ]


def test_R8_11_a_ruling_whose_what_holds_a_dash_is_cleared_by_its_quote():
    ruling = (
        "Task 9: Ruling: retry once — then give up — F7 is silent — "
        "the owner may differ"
    )
    assert read_ledger(ruling + "\n").spec_rulings == [ruling]
    asked = read_ledger(
        ruling + '\nQ3: Task 9: deviation: "retry once — then give up"? — '
        "provisional: retry once — affects: Task 9\n"
    )
    assert asked.spec_rulings == []


def test_R8_11_a_ruling_without_a_cost_is_never_listed():
    ledger = read_ledger(
        "Task 6: Ruling: the spec — F2\n"
        "Task 7: Ruling: owner\n"
        "- Task 8: Ruling: what — why — F9 changes\n"
    )
    assert ledger.spec_rulings == ["Task 8: Ruling: what — why — F9 changes"]


def test_R8_11_an_amended_question_replaces_its_text():
    asked = (
        "Q7: Task 5: decision: retry? — provisional: no\n"
        "Q8: Task 6: decision: log it? — provisional: yes\n"
        "Q7 amended: Task 5: decision: retry three times? — provisional: twice\n"
        "Q7 amended: Task 5: decision: retry twice? — provisional: once\n"
    )
    assert read_ledger(asked).questions == [
        "Q7: Task 5: decision: retry twice? — provisional: once",
        "Q8: Task 6: decision: log it? — provisional: yes",
    ]
    answered = read_ledger(asked + "Q7: answered — Retry twice — kept\n")
    assert answered.questions == ["Q8: Task 6: decision: log it? — provisional: yes"]


def test_R8_11_an_unreadable_plan_still_reports_the_rest():
    lines = describe(replace(RUN, tasks=None, last_commit=None), NOW).splitlines()
    assert "Tasks: unknown, the plan can't be read" in lines
    assert "Last commit: none" in lines
    assert "Current: unknown" in lines
