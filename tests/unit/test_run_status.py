"""alpha status --build: a build's state from its ledger (spec, R40
(build-record))."""

from dataclasses import replace
from pathlib import Path

import pytest

from alpha.run_status import (
    Commit,
    Run,
    RunError,
    check_line,
    describe,
    plan_tasks,
    read_ledger,
    stamp,
)

LEDGER = """# Ledger: docs/alpha/features/2026-12-09-parser/plan.md
Pre-flight: no shared interfaces
Task 1: complete (commits a1..b2, tests: uv run pytest → 3 passed)
Task 2: Ruling: one error type — the spec names one — none
Q1: Task 2: confirmation: keep the old flag? — provisional: kept — affects: Task 2
Task 2: complete (commits b2..c3, tests: uv run pytest → 5 passed)
Q1: answered — Keep it — kept
Task 3: blocked — the fake server never answers
Q2: Task 3: decision: retry on 503? — provisional: no retry — affects: Task 3
Build: interrupted — Task 4 step 2
"""

PLAN = """# Parser: plan

## Task 1 (token-kinds): Tokens

## Task 2 (parse-errors): Errors

## Task 3 (page-fetch): Fetch

## Task 4 (app-cli): CLI

## Rework 1

## Task R1 (retry-503): Retry on 503
"""

NOW = 1_800_000_000.0
RESUMED = read_ledger(LEDGER + "Build: resumed\n")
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
    free_disk=int(24.1 * 2**30),
)


def test_R40_the_ledger_names_what_is_done_blocked_and_open():
    ledger = read_ledger(LEDGER)
    assert ledger.plan == "docs/alpha/features/2026-12-09-parser/plan.md"
    assert ledger.complete == frozenset({"1", "2"})
    assert ledger.blocked == {"3": "the fake server never answers"}
    assert ledger.questions == [
        "Q2: Task 3: decision: retry on 503? — provisional: no retry — affects: Task 3"
    ]
    assert ledger.interrupted == "Task 4 step 2"
    assert RESUMED.interrupted is None
    assert read_ledger("Run: interrupted — Task 4 step 2\n").interrupted is None


def test_R40_stamped_lines_read_as_unstamped():
    """`alpha build record` stamps each line; ledgers from before it, and the
    build log's list items, carry none."""
    plain = LEDGER + (
        "Q2 amended: Task 3: decision: retry on 503 twice? — provisional: once\n"
        "Task 4: Ruling 1 [product medium]: rest states are idle — F7 is silent — "
        "the owner may differ\n"
        "Task 4: Ruling 2 [product low]: idle shows a dash — F7 is silent — "
        "a relabel\n"
        "Q3: Task 4: confirmation: a dash? — provisional: a dash — affects: Task 4 "
        "— covers: Task 4 ruling 2\n"
        "- Task 4: blocked — the snapshot differs\n"
    )
    first, *rest = plain.splitlines()
    at = "2026-12-13T10:22Z "
    stamped = [
        f"- {at}{line[2:]}" if line.startswith("- ") else at + line for line in rest
    ]
    expected = read_ledger(plain)
    assert expected.complete == frozenset({"1", "2"})
    assert expected.blocked == {
        "3": "the fake server never answers",
        "4": "the snapshot differs",
    }
    assert expected.questions == [
        "Q2: Task 3: decision: retry on 503 twice? — provisional: once",
        "Q3: Task 4: confirmation: a dash? — provisional: a dash — affects: Task 4 "
        "— covers: Task 4 ruling 2",
    ]
    assert expected.interrupted == "Task 4 step 2"
    assert len(expected.user_rulings) == 1
    assert read_ledger("\n".join([first, *stamped]) + "\n") == expected
    mixed = [stamped[k] if k % 2 else line for k, line in enumerate(rest)]
    assert read_ledger("\n".join([first, *mixed]) + "\n") == expected
    resumed = read_ledger("\n".join([first, *stamped, at + "Build: resumed"]))
    assert resumed.interrupted is None


def test_R40_plan_tasks_include_rework_tasks():
    assert plan_tasks(PLAN) == [
        ("1", "token-kinds", "Tokens"),
        ("2", "parse-errors", "Errors"),
        ("3", "page-fetch", "Fetch"),
        ("4", "app-cli", "CLI"),
        ("R1", "retry-503", "Retry on 503"),
    ]


def test_R40_a_run_with_recent_activity_is_live():
    assert describe(replace(RUN, ledger=RESUMED), NOW).splitlines() == [
        "Build: 2026-12-09-parser",
        "Worktree: /repo/.claude/worktrees/parser (branch feat/parser)",
        "Scratch: /repo/.git/worktrees/parser/alpha/tmp/2026-12-09-parser/",
        "Disk: 24.1 GiB free",
        "Plan: docs/alpha/features/2026-12-09-parser/plan.md",
        "Tasks: 2 of 4 complete, 1 blocked",
        "Rework: 0 of 1 complete",
        "Current: Task 4 (app-cli): CLI",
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


def test_R40_status_names_the_running_agents_and_the_tasks_age():
    """A reviewer 20 minutes in and a task nearly two hours old: the status
    tells a slow run from a stuck one."""
    seven = "".join(f"## Task {k} (step-{k}): Step {k}\n" for k in range(1, 7))
    busy = replace(
        RUN,
        ledger=read_ledger("".join(f"Task {k}: complete\n" for k in range(1, 7))),
        tasks=plan_tasks(seven + "## Task 7 (app-cli): CLI\n"),
        running=[
            ("alpha:task-reviewer", NOW - 20 * 60),
            ("alpha:implementer", NOW - 95 * 60),
        ],
        task_start=("Task 6 completed", NOW - 112 * 60),
        scratch=Path("/g/alpha/tmp/s"),
    )
    lines = describe(busy, NOW).splitlines()
    assert "Current: Task 7 (app-cli): CLI, 1 h 52 min since Task 6 completed" in lines
    assert "Scratch: /g/alpha/tmp/s/" in lines
    orchestrator = lines.index("Orchestrator: a1b2c3d4")
    assert lines[orchestrator + 1 : orchestrator + 3] == [
        "Running: alpha:task-reviewer for 20 min",
        "Running: alpha:implementer for 1 h 35 min",
    ]
    planned = replace(busy, running=[], task_start=("the plan was committed", NOW))
    lines = describe(planned, NOW).splitlines()
    assert "Running: none" in lines
    assert (
        "Current: Task 7 (app-cli): CLI, under a minute since the plan was committed"
        in lines
    )
    done = replace(planned, tasks=plan_tasks(seven))
    lines = describe(done, NOW).splitlines()
    assert "Current: none, every task is complete or blocked" in lines
    lines = describe(replace(RUN, scratch=None), NOW).splitlines()
    assert "Current: Task 4 (app-cli): CLI" in lines
    assert "Scratch: unknown" in lines


def test_R40_status_names_the_free_disk_and_the_floor():
    """A long build's check trees can fill the disk: under 10 GiB free the
    status says so and names the clean that frees it between tasks."""
    lines = describe(replace(RUN, free_disk=int(24.1 * 2**30)), NOW).splitlines()
    scratch = lines.index(
        "Scratch: /repo/.git/worktrees/parser/alpha/tmp/2026-12-09-parser/"
    )
    assert lines[scratch + 1] == "Disk: 24.1 GiB free"
    lines = describe(replace(RUN, free_disk=int(8.2 * 2**30)), NOW).splitlines()
    assert lines[scratch + 1] == (
        "Disk: 8.2 GiB free, under the 10 GiB floor: run alpha build clean "
        "/repo/.claude/worktrees/parser 2026-12-09-parser --scratch between tasks"
    )
    lines = describe(replace(RUN, free_disk=10 * 2**30 - 1), NOW).splitlines()
    assert lines[scratch + 1].startswith("Disk: 9.9 GiB free, under the 10 GiB floor: ")
    lines = describe(replace(RUN, free_disk=10 * 2**30), NOW).splitlines()
    assert lines[scratch + 1] == "Disk: 10.0 GiB free"
    lines = describe(replace(RUN, free_disk=None), NOW).splitlines()
    assert lines[scratch + 1] == "Disk: unknown"


def test_R40_a_run_quiet_for_20_minutes_is_stopped():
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


def test_R40_an_interrupted_run_says_where_it_stopped():
    lines = describe(RUN, NOW).splitlines()
    assert "State: interrupted at Task 4 step 2" in lines


def test_R40_a_run_needs_stop_is_interrupted_though_fresh():
    """The launcher stops at the run needs after adding a rule: no
    orchestrator exists, so the fresh ledger must not read as live."""
    stopped = read_ledger(
        "# Ledger: docs/alpha/features/2026-12-09-parser/plan.md\n"
        "Run need: added Bash(cargo *) to /repo/.claude/settings.local.json\n"
        "Build: interrupted — run needs\n"
    )
    fresh = replace(
        RUN, ledger=stopped, heartbeat=None, orchestrator=None, activity=NOW - 60
    )
    lines = describe(fresh, NOW).splitlines()
    assert "Current: Task 1 (token-kinds): Tokens" in lines
    assert "State: interrupted at run needs" in lines


def test_R40_a_finished_run_has_no_current_task():
    done = LEDGER.replace("Build: interrupted — Task 4 step 2\n", "") + (
        "Task 4: complete (commits c3..d4, tests: uv run pytest → 6 passed)\n"
        "Task R1: complete (commits d4..e5, tests: uv run pytest → 7 passed)\n"
    )
    lines = describe(replace(RUN, ledger=read_ledger(done)), NOW).splitlines()
    assert "Tasks: 3 of 4 complete, 1 blocked" in lines
    assert "Rework: 1 of 1 complete" in lines
    assert "Current: none, every task is complete or blocked" in lines


THIRTEEN = "# Big: plan\n\n" + "".join(
    f"## Task {k} (step-{k}): Step {k}\n\n" for k in range(1, 14)
)


def test_R40_answered_or_complete_supersedes_blocked():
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
    assert "Current: Task 6 (step-6): Step 6" in lines
    assert not any(line.startswith("Blocked:") for line in lines), lines

    reblocked = resumed + "Task 6: blocked — the snapshot differs\n"
    lines = describe(replace(run, ledger=read_ledger(reblocked)), NOW).splitlines()
    assert "Tasks: 5 of 13 complete, 1 blocked" in lines
    assert "Current: Task 7 (step-7): Step 7" in lines
    assert lines[-2:] == ["Blocked: 1", "  Task 6: the snapshot differs"]

    unblocked = read_ledger(
        "Task 2: blocked — flaky\nTask 3: blocked — slow\nTask 2: complete\n"
    )
    assert unblocked.blocked == {"3": "slow"}
    assert unblocked.complete == frozenset({"2"})


def test_R40_rework_tasks_counted_apart():
    plan = THIRTEEN + "## Rework 1\n\n## Task R1 (label-fix): Fix the label\n"
    ledger = read_ledger(
        "# Ledger: docs/alpha/features/2026-12-11-big/plan.md\n"
        + "".join(f"Task {k}: complete (commits a..b)\n" for k in range(1, 14))
    )
    run = replace(RUN, ledger=ledger, tasks=plan_tasks(plan))
    lines = describe(run, NOW).splitlines()
    tasks = lines.index("Tasks: 13 of 13 complete")
    assert lines[tasks + 1 : tasks + 3] == [
        "Rework: 0 of 1 complete",
        "Current: Task R1 (label-fix): Fix the label",
    ]
    plain = describe(replace(run, tasks=plan_tasks(THIRTEEN)), NOW).splitlines()
    assert not any(line.startswith("Rework:") for line in plain), plain


F7_RULINGS = (
    "# Ledger: docs/alpha/features/2026-12-09-parser/plan.md\n"
    "Task 3: Ruling 1 [product high]: exit_code goes in structuredContent — "
    "the spec names no field — a client reads another\n"
    "Task 4: Ruling 1 [product low]: a list keeps two cursors — simpler paging — "
    "a reorder later\n"
    "Task 4: Ruling 2 [build high]: one parse error type — the spec names one — "
    "a rename\n"
    "Task 5: Ruling: kept the old flag — x — the user\n"
)


def test_R40_product_rulings_are_listed_until_covered():
    """Only a `product` ruling waits for the user, costliest class first,
    until a question's `covers:` clause names it; an untagged ruling from
    an older ledger never does."""
    high = (
        "Task 3: Ruling 1 [product high]: exit_code goes in structuredContent — "
        "the spec names no field — a client reads another"
    )
    low = (
        "Task 4: Ruling 1 [product low]: a list keeps two cursors — simpler "
        "paging — a reorder later"
    )
    assert read_ledger(F7_RULINGS).user_rulings == [high, low]
    question = (
        "Q1: Task 2: decision: retry on 503? — provisional: no retry — affects: Task 2"
    )
    ledger = read_ledger(
        F7_RULINGS + f"{question}\nTask 4: blocked — the fake server never answers\n"
    )
    lines = describe(replace(RUN, ledger=ledger), NOW).splitlines()
    assert lines[-7:] == [
        "Open questions: 1",
        f"  {question}",
        "Rulings for the user: 2",
        f"  {high}",
        f"  {low}",
        "Blocked: 1",
        "  Task 4: the fake server never answers",
    ]
    head, *rest = F7_RULINGS.splitlines()
    reordered = "\n".join([head, *reversed(rest)]) + "\n"
    assert read_ledger(reordered).user_rulings == [high, low]

    one_question = F7_RULINGS + (
        "Q2: Task 3: confirmation: ok? — provisional: as built — affects: Task 3 "
        "— covers: Task 3 ruling 1, Task 4 ruling 1\n"
    )
    asked = read_ledger(one_question)
    assert asked.user_rulings == []
    lines = describe(replace(RUN, ledger=asked), NOW).splitlines()
    assert not any(line.startswith("Rulings for the user:") for line in lines)

    partly = read_ledger(
        F7_RULINGS + "Q2: Task 3: confirmation: ok? — provisional: as built — "
        "affects: Task 3 — covers: Task 3 ruling 1\n"
    )
    assert partly.user_rulings == [low]
    not_a_question = F7_RULINGS + (
        "Task 4: blocked — the fake server never answers — covers: Task 4 ruling 1\n"
    )
    assert read_ledger(not_a_question).user_rulings == [high, low]
    amended = read_ledger(
        F7_RULINGS + "Q2: Task 3: confirmation: ok? — provisional: as built — "
        "affects: Task 3 — covers: Task 3 ruling 1\n"
        "Q2 amended: Task 4: confirmation: ok? — provisional: as built — "
        "affects: Task 4 — covers: Task 4 ruling 1\n"
    )
    assert amended.user_rulings == []

    rework = (
        "Task R1: Ruling 1 [product medium]: retry twice — Q2's answer — "
        "a slower client\n"
    )
    assert read_ledger(rework).user_rulings == [rework.strip()]
    covered = rework + (
        "Q3: Task R1: confirmation: twice? — provisional: twice — affects: Task R1 "
        "— covers: Task R1 ruling 1\n"
    )
    assert read_ledger(covered).user_rulings == []


def test_R40_an_amended_question_replaces_its_text():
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


RECORDED = (
    "# Ledger: docs/alpha/features/2026-12-09-parser/plan.md\n"
    "2026-12-13T09:00Z Task 3: Ruling 1 [build low]: a — b — c\n"
    "Task 3: Ruling 2 [product high]: d — e — f\n"
    "Task 1: Ruling 1 [build none]: g — h — i\n"
)


def test_R40_build_record_refuses_a_line_of_no_known_form():
    """Every line `alpha build record` stores has a form status can read; a
    ruling gets the next number of its task, a rework task's apart."""
    assert stamp(1765621320.0) == "2025-12-13T10:22Z"
    ruling = "[build low]: one parse error — the spec doesn't name two — a rename"
    assert check_line(f"Task 3: Ruling {ruling}", RECORDED) == (
        f"Task 3: Ruling 3 {ruling}"
    )
    assert check_line(f"Task 4: Ruling {ruling}", RECORDED) == (
        f"Task 4: Ruling 1 {ruling}"
    )
    assert check_line(
        "Task R1: Ruling [product medium]: x — y — z",
        "# Ledger: p\nTask 1: Ruling 1 [build low]: a — b — c\n",
    ) == ("Task R1: Ruling 1 [product medium]: x — y — z")
    for line in (
        "Task 3: complete (commits a1b2c3d..e4f5a6b, tests: pytest → 12 passed)",
        "Task R2: complete (commits a1..b2, tests: pytest → 3 passed)",
        'Task 3: Delta: spec F2: "exits 2" -> "exits 1"',
        'Task 3: Delta: plan Task 4 Interfaces: "run(x)" -> "run(x, y)"',
        "Task 3: blocked — the fake server never answers",
        "Task 3: denied — Bash(cargo publish) by the permission system",
        "Task 3: paused — the user asked",
        "Task 3: orchestrator fix — the brief named the wrong path",
        "Q4: Task 3: decision: retry on 503? — provisional: no retry — affects: Task 3",
        "Q4: Task 3: decision: retry? — provisional: no — affects: Task 3 — "
        "alternatives: once, twice — covers: Task 3 ruling 2",
        "Q5: Task 3: confirmation: a dash? — provisional: a dash — affects: Task 3 "
        "— spec before: F7 is silent — after: F7 shows a dash — covers: Task 3 "
        "ruling 2, Task 4 ruling 1",
        "Q4 amended: Task 3: decision: retry twice? — provisional: once",
        "Q4: answered — Retry twice — rework",
        "Checkpoint after Task 6: review — 3 findings",
        "Checkpoint review after Task 6: complete",
        "Final: fixed f1 — tests/unit/test_x.py::test_y",
        "Pre-flight: Task 4 consumes Task 2's read_ledger: match",
        "Pre-flight: Task 5 consumes Task 3's stamp: mismatch — it takes an int",
        "Pre-flight: no shared interfaces",
        "Build: interrupted — Task 4 step 2",
        "Build: interrupted",
        "Build: resumed",
        "Run need: added Bash(cargo *) to /repo/.claude/settings.local.json",
    ):
        assert check_line(line, RECORDED) == line
    stopped = "`Task <N>: blocked|denied|paused|orchestrator fix — …`"
    for line, form in (
        ("Did stuff", "`Task <N>: complete (commits <base>..<head>"),
        ("2026-12-13T10:22Z Build: resumed", "without a time stamp"),
        ("Task 3: Ruling: x — y — z", "`Task <N>: Ruling [<scope> <class>]:"),
        ("Task 3: Ruling [api low]: x — y — z", "<scope> product, principle or build"),
        ("Task 3: Ruling [build huge]: x — y — z", "none, low, medium or high"),
        ("Task 3: Ruling [build low]: x — y", "<what> — <why> — <cost if wrong>"),
        ("Task 3: Ruling 2 [build low]: x — y — z", "no number"),
        ("Q4: Task 3: decision: x? — affects: Task 3", "— provisional: "),
        ("Q4: Task 3: decision: x? — provisional: y", "— affects: "),
        ("Task 3: Delta: spec F2: before -> after", '"<before>" -> "<after>"'),
        ('Task 3: Delta: anchor F2: "a" -> "b"', "<spec|plan>"),
        ("Task 3: blocked: x", stopped),
        ("Task 3: blocked", stopped),
        ("Build: interrupted: x", "`Build: interrupted — …`"),
        ("Build: resumed: x", "`Build: resumed`"),
        ("Run: resumed", "`Build: resumed`"),
    ):
        with pytest.raises(RunError) as refused:
            check_line(line, RECORDED)
        assert str(refused.value).startswith(f"Nothing recorded: `{line}`")
        assert form in str(refused.value), str(refused.value)


@pytest.mark.parametrize(
    ("plan", "why"),
    [
        (None, "the plan can't be read"),
        ("# Parser: plan\n", "the plan has no task"),
        *(
            (
                f"## Task 1 (token-kinds): Tokens\n\n{heading}\n",
                f"the plan's heading `{heading}` isn't of its form: write "
                "## Task <N> (<name>): <title>",
            )
            for heading in (
                "## Task 2: Errors",
                "## Task 2 (parse-errors) Errors",
                "## Task R1: Retry on 503",
            )
        ),
    ],
)
def test_R36_a_plan_it_cant_count_is_no_finished_build(plan: str | None, why: str):
    """Task 1 is complete, so a task left out would read as none left."""
    run = replace(RUN, tasks=plan_tasks(plan), last_commit=None)
    lines = describe(run, NOW).splitlines()
    assert f"Tasks: unknown, {why}" in lines
    assert "Last commit: none" in lines
    assert "Current: unknown" in lines
