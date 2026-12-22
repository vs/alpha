"""alpha plan check: a plan's paths, task references and commit subjects
(spec, R36 (item-names) and R42 (plan-check))."""

from pathlib import Path

import pytest
from helpers import place_commit_hook

from alpha.plan_check import check_plan, plan_tasks, subject_problems, task_names

TREE = {"src/app.py", "tests/test_app.py", "README.md", "docs/guide.md"}

PLAN = """# App: plan

Status: draft

Task 2 builds on Task 1's `Parser`.

## Checkpoints

- After Task 2: the parser and its errors are in

## Task 1 (text-parser): Parser

`fix(alpha): Do the thing`

- Files: create `src/parser.py` and `tests/test_parser.py`;
  change `src/app.py` (wire it in, as `docs/guide.md` says).
- Interfaces: produces `Parser`, `parse(text: str) -> Tree`.

## Task 2 (parse-errors): Errors

`fix(alpha): Do the thing`

- Files:
  - change `src/parser.py`, `tests/test_parser.py`;
  - test `tests/test_app.py`.
- Interfaces: consumes `Parser` (Task 1); produces `ParseError`.

## Task 3 (app-cli): CLI

`fix(alpha): Do the thing`

- Files: change `src/app.py`, `README.md`.
- Interfaces: consumes `parse` and `ParseError` (Tasks 1 and 2).
"""


def problems(plan: str) -> list[str]:
    return check_plan(plan, TREE.__contains__)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    place_commit_hook(tmp_path)
    return tmp_path


def subjects(plan: str, root: Path) -> list[str]:
    return subject_problems(root, plan_tasks(plan))


def test_R42_a_sound_plan_has_no_problems(root: Path):
    assert problems(PLAN) == []
    assert subjects(PLAN, root) == []


@pytest.mark.parametrize("task", ["3", "R1"])
def test_R36_a_task_needs_a_name(task: str):
    write = f"write ## Task {task} (<two-or-three-words>): Pin outputs"
    assert problems(f"# Pins: plan\n\n## Task {task}: Pin outputs\n") == [
        f"Task {task} has no name: {write}"
    ]
    for name in ("pin-outputs", "pin-all-outputs", "sha-256"):
        plan = f"# Pins: plan\n\n## Task {task} ({name}): Pin outputs\n"
        assert problems(plan) == []


@pytest.mark.parametrize(
    "heading",
    [
        "## Task 3 (pin): B",
        "## Task 3 (Pin-Outputs): B",
        "## Task 3 (pin outputs): B",
        "## Task 3 (pin-all-the-outputs): B",
        "## Task 3 (): B",
        "## Task 3 (pin-outputs) B",
        "## Task 3 (pin-outputs):B",
        "## Task 3 (pin-outputs) : B",
        "## Task 3(pin-outputs): B",
        "## Task 3  (pin-outputs): B",
        "## Task 3 (pin-outputs)",
        "## Task 3 (pin-outputs):",
        "## Task 3 [pin-outputs]: B",
        "## Task 3 B",
        "## Task 3 - B",
        "## Task 3:B",
        "## Task 3",
        "## task 3 (pin-outputs): B",
        "##  Task 3 (pin-outputs): B",
    ],
)
def test_R36_a_malformed_task_heading_is_reported_and_its_task_checked(heading: str):
    plan = f"# Pins: plan\n\n{heading}\n\n- Files: change `src/gone.py`.\n"
    assert problems(plan) == [
        f"Task 3's heading `{heading}` isn't of its form: write "
        "## Task 3 (<name>): <title>, the name two or three kebab-case words",
        "Task 3 changes `src/gone.py`, which doesn't exist and no earlier task "
        "creates; fix the path, or list it under create.",
    ]


def test_R36_a_lowercase_rework_heading_is_reported_as_its_task():
    heading = "## task r1 (pin-outputs): B"
    assert problems(f"# Pins: plan\n\n{heading}\n") == [
        f"Task R1's heading `{heading}` isn't of its form: write "
        "## Task R1 (<name>): <title>, the name two or three kebab-case words"
    ]


def test_R36_a_reference_with_another_tasks_name_is_a_problem():
    assert task_names(PLAN) == {
        "1": "text-parser",
        "2": "parse-errors",
        "3": "app-cli",
    }

    def wrong(where: str, number: int, name: str, right: str) -> str:
        return (
            f"{where} names Task {number} ({name}), but Task {number} is "
            f"({right}); fix the number or the name."
        )

    listed = PLAN.replace(
        "(Tasks 1 and 2)", "(Tasks 1 (text-parser) and 2 (text-parser))"
    )
    assert problems(listed) == [wrong("Task 3", 2, "text-parser", "parse-errors")]
    first = listed.replace("1 (text-parser) and 2 (text-parser)", "1 (app-cli) and 2")
    assert problems(first) == [wrong("Task 3", 1, "app-cli", "text-parser")]
    possessive = PLAN.replace("on Task 1's", "on Task 1 (app-cli)'s")
    assert problems(possessive) == [
        wrong("The plan's introduction", 1, "app-cli", "text-parser")
    ]
    checkpoint = PLAN.replace("After Task 2:", "After Task 2 (app-cli):")
    assert problems(checkpoint) == [wrong("Checkpoints", 2, "app-cli", "parse-errors")]


def test_R36_a_reference_may_carry_the_tasks_name():
    """A name's digits are no task id, and a named reference is checked as a
    bare one is."""
    named = (
        PLAN.replace("Task 1's `Parser`", "Task 1 (text-parser)'s `Parser`")
        .replace("After Task 2:", "After Task 2 (parse-errors):")
        .replace("(Task 1);", "(Task 1 (text-parser));")
        .replace("(Tasks 1 and 2)", "(Tasks 1 (text-parser) and 2 (parse-errors))")
    )
    assert problems(named) == []
    assert problems(named.replace("text-parser", "utf-8-parser")) == []
    assert problems(named.replace("Task 1 (text-parser)'s", "Task 1 (done)'s")) == []
    assert problems(named.replace("and 2 (parse-errors))", "and 9 (page-fetch))")) == [
        "Task 3 names Task 9, which the plan doesn't have.",
        "Task 3 consumes `ParseError` from Task 1, which doesn't produce it; "
        "name the task that produces it.",
    ]
    possessive = named.replace(
        "`Parser` (Task 1 (text-parser))", "Task 1 (text-parser)'s `Lexer`"
    )
    assert problems(possessive) == [
        "Task 2 consumes `Lexer` from Task 1, which doesn't produce it; name the "
        "task that produces it."
    ]
    last = named.replace("After Task 2 (parse-errors)", "After Task 3 (app-cli)")
    assert problems(last) == [
        "The checkpoint after Task 3 follows the last task, which the final "
        "review covers; move or drop it."
    ]


def test_R42_a_changed_path_must_exist_or_be_created_first():
    bad = PLAN.replace("change `src/app.py`, `README.md`", "change `src/cli.py`")
    assert problems(bad) == [
        "Task 3 changes `src/cli.py`, which doesn't exist and no earlier task "
        "creates; fix the path, or list it under create."
    ]
    tested = PLAN.replace("test `tests/test_app.py`", "test `tests/test_errors.py`")
    assert problems(tested) == [
        "Task 2 tests `tests/test_errors.py`, which doesn't exist and no earlier "
        "task creates; fix the path, or list it under create."
    ]


def test_R42_a_created_path_must_be_new():
    again = PLAN.replace("change `src/app.py`, `README.md`", "create `src/parser.py`")
    there = PLAN.replace(
        "create `src/parser.py` and", "create `README.md`, `src/parser.py` and"
    )
    assert problems(again) == [
        "Task 3 creates `src/parser.py`, which Task 1 already creates; list it "
        "under change."
    ]
    assert problems(there) == [
        "Task 1 creates `README.md`, which already exists; list it under change."
    ]


def test_R42_task_references_name_tasks_the_plan_has():
    renumbered = PLAN.replace(
        "consumes `Parser` (Task 1)", "consumes `Parser` (Task 4)"
    )
    assert problems(renumbered) == ["Task 2 names Task 4, which the plan doesn't have."]
    late = PLAN.replace("consumes `Parser` (Task 1)", "consumes `Parser` (Task 3)")
    assert problems(late) == [
        "Task 2 consumes `Parser` from Task 3, which comes after it; reorder "
        "the tasks or fix the reference.",
        "Task 2 consumes `Parser` from Task 3, which doesn't produce it; name "
        "the task that produces it.",
    ]
    stale = PLAN.replace("Task 2 builds on Task 1's", "Task 2 builds on Task 9's")
    assert problems(stale) == [
        "The plan's introduction names Task 9, which the plan doesn't have."
    ]


def test_R42_a_consumed_name_must_come_from_the_named_task():
    wrong = PLAN.replace(
        "`parse` and `ParseError` (Tasks 1 and 2)", "`ParseError` (Task 1)"
    )
    assert problems(wrong) == [
        "Task 3 consumes `ParseError` from Task 1, which doesn't produce it; "
        "name the task that produces it."
    ]


def test_R42_a_consumed_name_must_be_produced_by_the_named_task():
    plan = """# App: plan

## Task 1 (bar-type): Bar

- Interfaces: produces `Bar`.
- Steps: build `Bar` on the `Foo` shape.

## Task 2 (foo-type): Foo

- Interfaces: produces `Foo`.

## Task 3 (foo-use): Use

- Interfaces: consumes `Foo` (Task 1).
"""
    assert problems(plan) == [
        "Task 3 consumes `Foo` from Task 1, which doesn't produce it; name the "
        "task that produces it."
    ]
    assert problems(plan.replace("`Foo` (Task 1)", "`Foo` (Task 2)")) == []


def test_R42_the_producing_part_ends_where_consumes_starts():
    plan = """# App: plan

## Task 1 (foo-type): Foo

- Interfaces: produces `Foo`.

## Task 2 (bar-type): Bar

- Interfaces: produces `Bar`; consumes `Foo` (Task 1).

## Task 3 (foo-use): Use

- Interfaces: consumes `Foo` (Task 2).
"""
    message = (
        "Task 3 consumes `Foo` from Task 2, which doesn't produce it; name the "
        "task that produces it."
    )
    assert problems(plan) == [message]
    unproduced = plan.replace("produces `Bar`; consumes", "Consumes")
    assert problems(unproduced) == [message]
    built = unproduced.replace("(Task 1).\n", "(Task 1).\n- Steps: wrap `Foo`.\n")
    assert problems(built) == []
    wrapper = plan.replace("produces `Bar`; consumes `Foo` (Task 1)", "a `Foo` wrapper")
    assert problems(wrapper) == []


def test_R42_every_producing_clause_counts():
    plan = """# App: plan

## Task 1 (x-type): X

- Interfaces: produces `X`.

## Task 2 (a-and-b): A and B

- Interfaces: produces `A`; consumes `X` (Task 1); defines `B`.

## Task 3 (foo-use): Use

- Interfaces: consumes `B` (Task 2).
"""
    assert problems(plan) == []


def test_R42_checkpoints_follow_a_task_that_isnt_the_last():
    last = PLAN.replace("- After Task 2:", "- After Task 3:")
    missing = PLAN.replace("- After Task 2:", "- After Task 7:")
    assert problems(last) == [
        "The checkpoint after Task 3 follows the last task, which the final "
        "review covers; move or drop it."
    ]
    assert problems(missing) == [
        "The checkpoint after Task 7 names a task the plan doesn't have."
    ]


def test_R42_rework_tasks_count_as_tasks():
    rework = PLAN + (
        "\n## Rework 1\n\n## Task R1 (parse-retry): Retry\n\n"
        "- Files: change `src/parser.py`.\n"
        "- Interfaces: consumes `ParseError` (Task 2).\n"
    )
    assert problems(rework) == []
    assert problems(rework + "\nTask R2 waits.\n") == [
        "Task R1 names Task R2, which the plan doesn't have."
    ]


def test_R42_a_created_folder_covers_the_paths_under_it():
    plan = PLAN.replace(
        "create `src/parser.py` and `tests/test_parser.py`;",
        "create `src/parse/` and `tests/test_parser.py`;",
    ).replace("change `src/parser.py`, `tests", "change `src/parse/mod.py`, `tests")
    assert problems(plan) == []


def test_R42_a_qualified_name_matches_its_parts():
    plan = PLAN.replace(
        "consumes `Parser` (Task 1)", "consumes `Parser::parse` (Task 1)"
    )
    assert problems(plan) == []
    assert problems(plan.replace("`parse(text: str) -> Tree`", "`load`")) == [
        "Task 2 consumes `Parser::parse` from Task 1, which doesn't produce it; "
        "name the task that produces it.",
        "Task 3 consumes `parse` from Task 1 and Task 2, which doesn't produce it; "
        "name the task that produces it.",
    ]


def test_R42_a_subject_the_hook_rejects_is_a_problem(root: Path):
    long = "feat(alpha): Add " + "x" * 47
    plan = PLAN.replace(
        "## Task 2 (parse-errors): Errors\n\n`fix(alpha): Do the thing`",
        f"## Task 2 (parse-errors): Errors\n\n`{long}`",
    )
    [problem] = subjects(plan, root)
    assert problem.startswith('Task 2: commit subject "feat(alpha):')
    assert (
        "fails the commit-msg hook: commit-msg: the description is 51 chars; "
        "keep it to 50 or fewer" in problem
    )
    assert subjects(plan.replace(long, long[:-1]), root) == []


def test_R42_a_task_without_a_subject_is_a_problem(root: Path):
    plan = PLAN.replace(
        "## Task 3 (app-cli): CLI\n\n`fix(alpha): Do the thing`\n",
        "## Task 3 (app-cli): CLI\n",
    )
    assert subjects(plan, root) == ["Task 3 has no commit subject line"]


def test_R42_a_missing_hook_is_a_problem(tmp_path: Path):
    assert subjects(PLAN, tmp_path) == [
        "no commit-msg hook at .claude/alpha/hooks/commit_msg.py; run /alpha:update"
    ]


def test_R42_a_rework_task_subject_is_checked(root: Path):
    rework = PLAN + (
        "\n## Rework 1\n\n## Task R1 (parse-retry): Retry\n\n"
        "`fix(alpha): Retried the parse`\n\n"
        "- Files: change `src/parser.py`.\n"
    )
    [problem] = subjects(rework, root)
    assert problem.startswith(
        'Task R1: commit subject "fix(alpha): Retried the parse" fails the '
        'commit-msg hook: commit-msg: "Retried" is not imperative'
    )


def test_R42_a_subject_line_may_end_in_blanks(root: Path):
    plan = PLAN.replace(
        "`fix(alpha): Do the thing`\n", "`fix(alpha): Do the thing` \t\n"
    )
    assert subjects(plan, root) == []


def test_R42_a_hook_that_hangs_or_says_nothing_is_a_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    hook = tmp_path / ".claude/alpha/hooks/commit_msg.py"
    hook.parent.mkdir(parents=True)
    task = [("1", "\n`fix(alpha): Do the thing`\n")]
    hook.write_text("import time\ntime.sleep(5)\n")
    monkeypatch.setattr("alpha.plan_check._HOOK_SECONDS", 0.2)
    assert subject_problems(tmp_path, task) == [
        'Task 1: commit subject "fix(alpha): Do the thing": the commit-msg hook '
        "timed out after 0.2 s"
    ]
    hook.write_text("raise SystemExit(3)\n")
    assert subject_problems(tmp_path, task) == [
        'Task 1: commit subject "fix(alpha): Do the thing" fails the commit-msg '
        "hook: it exited 3 and printed nothing"
    ]
