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
Task 1 (token-kinds): complete (commits a1..b2, tests: uv run pytest → 3 passed)
Task 2 (parse-errors): Ruling 1 (error-type) [build none]: one type — F2 — none
Q1 (old-flag): Task 2 (parse-errors): confirmation: keep it? — provisional: kept
Task 2 (parse-errors): complete (commits b2..c3, tests: uv run pytest → 5 passed)
Q1: answered — Keep it — kept
Task 3 (page-fetch): blocked — the fake server never answers
Q2 (retry-503): Task 3 (page-fetch): decision: retry on 503? — provisional: no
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
    assert ledger.blocked == {"3": "Task 3 (page-fetch): the fake server never answers"}
    assert ledger.questions == [
        "Q2 (retry-503): Task 3 (page-fetch): decision: retry on 503? — provisional: no"
    ]
    assert ledger.interrupted == "Task 4 step 2"
    assert RESUMED.interrupted is None
    assert read_ledger("Run: interrupted — Task 4 step 2\n").interrupted is None


def test_R40_stamped_lines_read_as_unstamped():
    """`alpha build record` stamps each line; ledgers from before it, and the
    build log's list items, carry none."""
    plain = LEDGER + (
        "Q2 amended: Task 3 (page-fetch): decision: retry on 503 twice? — "
        "provisional: once\n"
        "Task 4 (app-cli): Ruling 1 (rest-states) [product medium]: rest states are "
        "idle — F7 is silent — "
        "the owner may differ\n"
        "Task 4 (app-cli): Ruling 2 (idle-dash) [product low]: idle shows a dash — F7 "
        "is silent — "
        "a relabel\n"
        "Q3 (idle-dash): Task 4 (app-cli): confirmation: a dash? — provisional: a "
        "dash — affects: Task 4 "
        "— covers: Task 4 (app-cli) ruling 2 (idle-dash)\n"
        "- Task 4 (app-cli): blocked — the snapshot differs\n"
    )
    first, *rest = plain.splitlines()
    at = "2026-12-13T10:22Z "
    stamped = [
        f"- {at}{line[2:]}" if line.startswith("- ") else at + line for line in rest
    ]
    expected = read_ledger(plain)
    assert expected.complete == frozenset({"1", "2"})
    assert expected.blocked == {
        "3": "Task 3 (page-fetch): the fake server never answers",
        "4": "Task 4 (app-cli): the snapshot differs",
    }
    assert expected.questions == [
        "Q2 (retry-503): Task 3 (page-fetch): decision: retry on 503 twice? — "
        "provisional: once",
        "Q3 (idle-dash): Task 4 (app-cli): confirmation: a dash? — provisional: a "
        "dash — affects: Task 4 "
        "— covers: Task 4 (app-cli) ruling 2 (idle-dash)",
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
        "  Q2 (retry-503): Task 3 (page-fetch): decision: retry on 503? — "
        "provisional: no",
        "Blocked: 1",
        "  Task 3 (page-fetch): the fake server never answers",
    ]


def test_R40_status_names_the_running_agents_and_the_tasks_age():
    """A reviewer 20 minutes in and a task nearly two hours old: the status
    tells a slow run from a stuck one."""
    seven = "".join(f"## Task {k} (step-{k}): Step {k}\n" for k in range(1, 7))
    busy = replace(
        RUN,
        ledger=read_ledger(
            "".join(f"Task {k} (step-{k}): complete\n" for k in range(1, 7))
        ),
        tasks=plan_tasks(seven + "## Task 7 (app-cli): CLI\n"),
        running=[
            ("alpha:task-reviewer", NOW - 20 * 60),
            ("alpha:implementer", NOW - 95 * 60),
        ],
        task_start=("Task 6 (step-6) completed", NOW - 112 * 60),
        scratch=Path("/g/alpha/tmp/s"),
    )
    lines = describe(busy, NOW).splitlines()
    assert (
        "Current: Task 7 (app-cli): CLI, 1 h 52 min since Task 6 (step-6) completed"
        in lines
    )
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
        "Task 4 (app-cli): complete (commits c3..d4, tests: uv run pytest → 6 passed)\n"
        "Task R1 (retry-503): complete (commits d4..e5, tests: uv run pytest → 7 "
        "passed)\n"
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
        + "".join(
            f"Task {k} (step-{k}): blocked — cargo-insta missing\n"
            for k in range(1, 14)
        )
        + "Q1 (install-insta): Task 1 (step-1): decision: install cargo-insta? — "
        "provisional: none — "
        "affects: Task 1 to 13\n"
        "Q1: answered — install it once and pin it — rework\n"
        + "".join(
            f"Task {k} (step-{k}): complete (commits a..b)\n" for k in range(1, 6)
        )
    )
    run = replace(RUN, ledger=read_ledger(resumed), tasks=plan_tasks(THIRTEEN))
    lines = describe(run, NOW).splitlines()
    assert "Tasks: 5 of 13 complete" in lines
    assert "Current: Task 6 (step-6): Step 6" in lines
    assert not any(line.startswith("Blocked:") for line in lines), lines

    reblocked = resumed + "Task 6 (step-6): blocked — the snapshot differs\n"
    lines = describe(replace(run, ledger=read_ledger(reblocked)), NOW).splitlines()
    assert "Tasks: 5 of 13 complete, 1 blocked" in lines
    assert "Current: Task 7 (step-7): Step 7" in lines
    assert lines[-2:] == ["Blocked: 1", "  Task 6 (step-6): the snapshot differs"]

    unblocked = read_ledger(
        "Task 2 (parse-errors): blocked — flaky\nTask 3 (page-fetch): blocked — "
        "slow\nTask 2 (parse-errors): complete\n"
    )
    assert unblocked.blocked == {"3": "Task 3 (page-fetch): slow"}
    assert unblocked.complete == frozenset({"2"})


def test_R40_rework_tasks_counted_apart():
    plan = THIRTEEN + "## Rework 1\n\n## Task R1 (label-fix): Fix the label\n"
    ledger = read_ledger(
        "# Ledger: docs/alpha/features/2026-12-11-big/plan.md\n"
        + "".join(
            f"Task {k} (step-{k}): complete (commits a..b)\n" for k in range(1, 14)
        )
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
    "Task 3 (page-fetch): Ruling 1 (exit-code) [product high]: exit_code goes in "
    "structuredContent — "
    "the spec names no field — a client reads another\n"
    "Task 4 (app-cli): Ruling 1 (two-cursors) [product low]: a list keeps two cursors "
    "— simpler paging — "
    "a reorder later\n"
    "Task 4 (app-cli): Ruling 2 (parse-error) [build high]: one parse error type — "
    "the spec names one — "
    "a rename\n"
)


def test_R40_product_rulings_are_listed_until_covered():
    """Only a `product` ruling waits for the user, costliest class first,
    until a question's `covers:` clause names it."""
    high = (
        "Task 3 (page-fetch): Ruling 1 (exit-code) [product high]: exit_code goes in "
        "structuredContent — "
        "the spec names no field — a client reads another"
    )
    low = (
        "Task 4 (app-cli): Ruling 1 (two-cursors) [product low]: a list keeps two "
        "cursors — simpler "
        "paging — a reorder later"
    )
    assert read_ledger(F7_RULINGS).user_rulings == [high, low]
    question = (
        "Q1 (retry-503): Task 2 (parse-errors): decision: retry on 503? — "
        "provisional: no retry — affects: Task 2"
    )
    ledger = read_ledger(
        F7_RULINGS + f"{question}\nTask 4 (app-cli): blocked — the fake server never "
        "answers\n"
    )
    lines = describe(replace(RUN, ledger=ledger), NOW).splitlines()
    assert lines[-7:] == [
        "Open questions: 1",
        f"  {question}",
        "Rulings for the user: 2",
        f"  {high}",
        f"  {low}",
        "Blocked: 1",
        "  Task 4 (app-cli): the fake server never answers",
    ]
    head, *rest = F7_RULINGS.splitlines()
    reordered = "\n".join([head, *reversed(rest)]) + "\n"
    assert read_ledger(reordered).user_rulings == [high, low]

    one_question = F7_RULINGS + (
        "Q2 (retry-503): Task 3 (page-fetch): confirmation: ok? — provisional: as "
        "built — affects: Task 3 "
        "— covers: Task 3 (page-fetch) ruling 1 (exit-code), Task 4 (app-cli) ruling "
        "1 (two-cursors)\n"
    )
    asked = read_ledger(one_question)
    assert asked.user_rulings == []
    lines = describe(replace(RUN, ledger=asked), NOW).splitlines()
    assert not any(line.startswith("Rulings for the user:") for line in lines)

    partly = read_ledger(
        F7_RULINGS + "Q2 (retry-503): Task 3 (page-fetch): confirmation: ok? — "
        "provisional: as built — "
        "affects: Task 3 — covers: Task 3 (page-fetch) ruling 1 (exit-code)\n"
    )
    assert partly.user_rulings == [low]
    not_a_question = F7_RULINGS + (
        "Task 4 (app-cli): blocked — the fake server never answers — covers: Task 4 "
        "(app-cli) ruling 1 (two-cursors)\n"
    )
    assert read_ledger(not_a_question).user_rulings == [high, low]
    amended = read_ledger(
        F7_RULINGS + "Q2 (retry-503): Task 3 (page-fetch): confirmation: ok? — "
        "provisional: as built — "
        "affects: Task 3 — covers: Task 3 (page-fetch) ruling 1 (exit-code)\n"
        "Q2 amended: Task 4 (app-cli): confirmation: ok? — provisional: as built — "
        "affects: Task 4 — covers: Task 4 (app-cli) ruling 1 (two-cursors)\n"
    )
    assert amended.user_rulings == []

    rework = (
        "Task R1 (retry-503): Ruling 1 (retry-twice) [product medium]: retry twice — "
        "Q2's answer — "
        "a slower client\n"
    )
    assert read_ledger(rework).user_rulings == [rework.strip()]
    covered = rework + (
        "Q3 (idle-dash): Task R1 (retry-503): confirmation: twice? — provisional: "
        "twice — affects: Task R1 "
        "— covers: Task R1 (retry-503) ruling 1 (retry-twice)\n"
    )
    assert read_ledger(covered).user_rulings == []


def test_R40_an_amended_question_replaces_its_text():
    asked = (
        "Q7 (retry-count): Task 5 (list-pages): decision: retry? — provisional: no\n"
        "Q8 (log-lines): Task 6 (log-lines): decision: log it? — provisional: yes\n"
        "Q7 amended: Task 5 (list-pages): decision: retry three times? — provisional: "
        "twice\n"
        "Q7 amended: Task 5 (list-pages): decision: retry twice? — provisional: once\n"
    )
    assert read_ledger(asked).questions == [
        "Q7 (retry-count): Task 5 (list-pages): decision: retry twice? — provisional: "
        "once",
        "Q8 (log-lines): Task 6 (log-lines): decision: log it? — provisional: yes",
    ]
    answered = read_ledger(asked + "Q7: answered — Retry twice — kept\n")
    assert answered.questions == [
        "Q8 (log-lines): Task 6 (log-lines): decision: log it? — provisional: yes"
    ]


NAMES = {"3": "page-fetch", "4": "app-cli", "R1": "retry-503"}
RECORDED = (
    "# Ledger: docs/alpha/features/2026-12-09-parser/plan.md\n"
    "2026-12-13T09:00Z Task 3 (page-fetch): Ruling 1 (old-flag) [build low]: "
    "a — b — c\n"
    "Task 3 (page-fetch): Ruling 2 (rest-states) [product high]: d — e — f\n"
    "Task 4 (app-cli): Ruling 1 (old-flag) [product none]: g — h — i\n"
    "Q2 (log-lines): Task 3 (page-fetch): decision: log it? — provisional: yes — "
    "affects: Task 3 (page-fetch)\n"
)
QUESTION = (
    "Q5 (idle-dash): Task 3 (page-fetch): confirmation: a dash? — provisional: "
    "a dash — affects: Task 3 (page-fetch)"
)


def refusal(
    line: str, names: dict[str, str] | None = NAMES, ledger: str = RECORDED
) -> str:
    with pytest.raises(RunError) as refused:
        check_line(line, ledger, names)
    said = str(refused.value)
    assert said.startswith(f"Nothing recorded: `{line}`"), said
    return said


def test_R40_build_record_refuses_a_line_of_no_known_form():
    """Every line `alpha build record` stores has a form status can read; a
    ruling gets the next number of its task, a rework task's apart."""
    assert stamp(1765621320.0) == "2025-12-13T10:22Z"
    for task, k in (
        ("Task 3 (page-fetch)", 3),
        ("Task 4 (app-cli)", 2),
        ("Task R1 (retry-503)", 1),
    ):
        ruling = "[build low]: one parse error — the spec doesn't name two — a rename"
        assert check_line(f"{task}: Ruling (one-error) {ruling}", RECORDED, NAMES) == (
            f"{task}: Ruling {k} (one-error) {ruling}"
        )
    for line in (
        "Task 3 (page-fetch): complete (commits a1b2c3d..e4f5a6b, tests: pytest → 1)",
        "Task R1 (retry-503): complete (commits a1..b2, tests: pytest → 3 passed)",
        'Task 3 (page-fetch): Delta: spec F2: "exits 2" -> "exits 1"',
        'Task 3 (page-fetch): Delta: plan Task 4 Interfaces: "run(x)" -> "run(x, y)"',
        "Task 3 (page-fetch): blocked — the fake server never answers",
        "Task 3 (page-fetch): denied — Bash(cargo publish) by the permission system",
        "Task 3 (page-fetch): paused — feat/parser-wip",
        "Task 3 (page-fetch): orchestrator fix a1b2c3d — the brief named the wrong "
        "path",
        QUESTION,
        f"{QUESTION} — spec before: F7 is silent — after: F7 shows a dash — covers: "
        "Task 3 (page-fetch) ruling 2 (rest-states), "
        "Task 4 (app-cli) ruling 1 (old-flag)",
        "Q6 (source-format): the conversion: decision: x? — provisional: y — "
        "affects: every task",
        "Q2 amended: Task 3 (page-fetch): decision: retry twice? — provisional: once",
        "Q2 amended: a dash? — covers: Task 3 (page-fetch) ruling 2 (rest-states)",
        "Q5: answered — Retry twice — rework",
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
        assert check_line(line, RECORDED, NAMES) == line
    fetch = "Task 3 (page-fetch)"
    asked = f"Q4 (retry-503): {fetch}: decision: x?"
    stopped = "`Task <N> (<name>): blocked|denied|paused|orchestrator fix — …`"
    for line, form in (
        ("Did stuff", "`Task <N> (<name>): complete (commits <base>..<head>"),
        ("2026-12-13T10:22Z Build: resumed", "without a time stamp"),
        (f"{fetch}: Ruling (a-b): x — y — z", "Ruling (<name>) [<scope> <class>]:"),
        (
            f"{fetch}: Ruling (a-b) [api low]: x — y — z",
            "<scope> product, principle or build",
        ),
        (f"{fetch}: Ruling (a-b) [build huge]: x — y — z", "none, low, medium or high"),
        (
            f"{fetch}: Ruling (a-b) [build low]: x — y",
            "<what> — <why> — <cost if wrong>",
        ),
        (f"{fetch}: Ruling 2 (a-b) [build low]: x — y — z", "no number"),
        (f"{asked} — affects: Task 3", "— provisional: "),
        (f"{asked} — provisional: y", "— affects: "),
        (f"{fetch}: Delta: spec F2: before -> after", '"<before>" -> "<after>"'),
        (f'{fetch}: Delta: anchor F2: "a" -> "b"', "<spec|plan>"),
        (f"{fetch}: blocked: x", stopped),
        (f"{fetch}: blocked", stopped),
        ("Q5 (idle-dash): answered — Keep it — kept", "`Q<n>: answered — "),
        ("Q5 (idle-dash) amended: a dash?", "`Q<n> amended: "),
        ("Build: interrupted: x", "`Build: interrupted — …`"),
        ("Build: resumed: x", "`Build: resumed`"),
        ("Run: resumed", "`Build: resumed`"),
    ):
        assert form in refusal(line)


@pytest.mark.parametrize("name", ["", " (fetch)", " (Page-Fetch)", " (page-fetches)"])
@pytest.mark.parametrize(
    "rest",
    [
        "complete (commits a1..b2, tests: pytest → 3 passed)",
        'Delta: spec F2: "exits 2" -> "exits 1"',
        "blocked — the fake server never answers",
        "denied — Bash(cargo publish) — by the permission system",
        "paused — feat/parser-wip",
        "orchestrator fix a1b2c3d — the brief named the wrong path",
        "Ruling (old-flag) [build low]: a — b — c",
    ],
)
def test_R36_every_task_line_carries_its_tasks_name(name: str, rest: str):
    said = refusal(f"Task 3{name}: {rest}")
    assert "a task needs its name: Task 3 (page-fetch): …" in said


def test_R36_a_task_the_plan_lacks_is_refused():
    said = refusal("Task 9 (page-fetch): blocked — x")
    assert "the plan has no heading `## Task 9 (<name>): <title>`" in said
    assert "Task 3 (page-fetch), Task 4 (app-cli), Task R1 (retry-503)" in said


def test_R36_a_plan_that_cant_be_read_checks_only_the_names_form():
    """A conversion records its rulings before its plan.md exists."""
    line = "Task 9 (any-name): blocked — x"
    assert check_line(line, RECORDED, None) == line
    said = refusal("Task 9: blocked — x", None)
    assert "a task needs its name: Task 9 (<two-or-three-words>): …" in said


@pytest.mark.parametrize("start", ["Q5 (idle-dash)", "Q2 amended"])
def test_R36_a_question_names_its_task_and_rulings(start: str):
    said = refusal(f"{start}: Task 3: decision: x? — provisional: y — affects: z")
    assert f"a task needs its name: {start}: Task 3 (page-fetch): …" in said
    ask = f"{start}: Task 3 (page-fetch): decision: x? — provisional: y — affects: z"
    second = "Task 3 (page-fetch) ruling 2 (rest-states)"
    fourth = "Task 4 (app-cli) ruling 1 (old-flag)"
    for covers, rulings in (
        ("Task 3 ruling 2", second),
        ("Task 3 (page-fetch) ruling 2 (old-flag)", second),
        ("Task 4 ruling 1", fourth),
        (f"{fourth} and {second}", f"{fourth}, {second}"),
        (f"{fourth}, Task 3 ruling 2", f"{fourth}, {second}"),
        (
            "Task 3 (page-fetch) rulings 1 and 2",
            f"Task 3 (page-fetch) ruling 1 (old-flag), {second}",
        ),
    ):
        said = refusal(f"{ask} — covers: {covers}")
        assert said.endswith(f"write — covers: {rulings}"), said
    for covers in (
        "Task 3 (page-fetch) ruling 7 (rest-states)",
        f"{second} and Task 3 ruling 7",
        "every ruling",
    ):
        said = refusal(f"{ask} — covers: {covers}")
        assert "names a ruling the ledger doesn't have" in said
        assert "Task <N> (<name>) ruling <k> (<name>)" in said


@pytest.mark.parametrize("start", ["Q5 (idle-dash)", "Q2 amended"])
@pytest.mark.parametrize(
    ("field", "named"),
    [
        ("Tasks 3 and 4", "Task 3 (page-fetch) and Task 4 (app-cli)"),
        ("Task 3 (page-fetch) and Task 4", "Task 3 (page-fetch) and Task 4 (app-cli)"),
        ("task 3", "Task 3 (page-fetch)"),
        ("Task 3 (app-cli)", "Task 3 (page-fetch)"),
        ("the end of Task R1", "Task R1 (retry-503)"),
    ],
)
def test_R36_a_question_names_every_task_it_is_about(
    start: str, field: str, named: str
):
    rest = "decision: x? — provisional: y — affects: z"
    said = refusal(f"{start}: {field}: {rest}")
    assert f"a task needs its name: {start}: {named}: …" in said
    line = f"{start}: {named}: {rest}"
    assert check_line(line, RECORDED, NAMES) == line


def test_R36_a_question_number_is_used_once():
    """One answer closes every question of its number, so a second question
    under a used number would be closed, or never shown."""
    ask = "Task 3 (page-fetch): decision: x? — provisional: y — affects: z"
    ledger = RECORDED + "Q7: answered — Skip Task 4 — rework\n"
    for line, why in (
        (f"Q2 (retry-503): {ask}", "Q2 is taken: number it Q8"),
        (f"Q7 (retry-503): {ask}", "Q7 is taken: number it Q8"),
        (f"Q9 amended: {ask}", "no open question Q9 to amend: ask it as Q8 ("),
        (f"Q7 amended: {ask}", "no open question Q7 to amend: ask it as Q8 ("),
    ):
        assert why in refusal(line, ledger=ledger)
    answered = "Q2: answered — Yes — kept\n"
    assert "no open question Q2" in refusal(
        f"Q2 amended: {ask}", ledger=RECORDED + answered
    )
    free = f"Q8 (retry-503): {ask}"
    assert check_line(free, ledger, NAMES) == free
    first = f"Q1 (retry-503): {ask}"
    assert check_line(first, "# Ledger: plan.md\n", NAMES) == first


def test_R36_a_ruling_without_its_tag_is_shown_the_whole_form():
    said = refusal("Task 3 (page-fetch): Ruling: a — b — c")
    form = "Task 3 (page-fetch): Ruling (<two-or-three-words>) [<scope> <class>]: …"
    assert f"a ruling needs its name: {form}" in said


def test_R36_a_plan_with_no_task_takes_no_task_line():
    said = refusal("Task 3 (page-fetch): blocked — x", {})
    assert "the plan has no heading `## Task 3 (<name>): <title>`" in said
    assert "it has none" in said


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
