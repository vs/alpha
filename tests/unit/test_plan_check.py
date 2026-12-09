"""alpha plan check: a plan's paths and task references (spec, R8.12)."""

from alpha.plan_check import check_plan

TREE = {"src/app.py", "tests/test_app.py", "README.md", "docs/guide.md"}

PLAN = """# App: plan

Status: draft

Task 2 builds on Task 1's `Parser`.

## Checkpoints

- After Task 2: the parser and its errors are in

## Task 1: Parser

- Files: create `src/parser.py` and `tests/test_parser.py`;
  change `src/app.py` (wire it in, as `docs/guide.md` says).
- Interfaces: produces `Parser`, `parse(text: str) -> Tree`.

## Task 2: Errors

- Files:
  - change `src/parser.py`, `tests/test_parser.py`;
  - test `tests/test_app.py`.
- Interfaces: consumes `Parser` (Task 1); produces `ParseError`.

## Task 3: CLI

- Files: change `src/app.py`, `README.md`.
- Interfaces: consumes `parse` and `ParseError` (Tasks 1 and 2).
"""


def problems(plan: str) -> list[str]:
    return check_plan(plan, TREE.__contains__)


def test_R8_12_a_sound_plan_has_no_problems():
    assert problems(PLAN) == []


def test_R8_12_a_changed_path_must_exist_or_be_created_first():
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


def test_R8_12_a_created_path_must_be_new():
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


def test_R8_12_task_references_name_tasks_the_plan_has():
    renumbered = PLAN.replace(
        "consumes `Parser` (Task 1)", "consumes `Parser` (Task 4)"
    )
    assert problems(renumbered) == ["Task 2 names Task 4, which the plan doesn't have."]
    late = PLAN.replace("consumes `Parser` (Task 1)", "consumes `Parser` (Task 3)")
    assert problems(late) == [
        "Task 2 consumes `Parser` from Task 3, which comes after it; reorder "
        "the tasks or fix the reference.",
        "Task 2 consumes `Parser` from Task 3, which doesn't mention it; name "
        "the task that produces it.",
    ]
    stale = PLAN.replace("Task 2 builds on Task 1's", "Task 2 builds on Task 9's")
    assert problems(stale) == [
        "The plan's introduction names Task 9, which the plan doesn't have."
    ]


def test_R8_12_a_consumed_name_must_come_from_the_named_task():
    wrong = PLAN.replace(
        "`parse` and `ParseError` (Tasks 1 and 2)", "`ParseError` (Task 1)"
    )
    assert problems(wrong) == [
        "Task 3 consumes `ParseError` from Task 1, which doesn't mention it; "
        "name the task that produces it."
    ]


def test_R8_12_checkpoints_follow_a_task_that_isnt_the_last():
    last = PLAN.replace("- After Task 2:", "- After Task 3:")
    missing = PLAN.replace("- After Task 2:", "- After Task 7:")
    assert problems(last) == [
        "The checkpoint after Task 3 follows the last task, which the final "
        "review covers; move or drop it."
    ]
    assert problems(missing) == [
        "The checkpoint after Task 7 names a task the plan doesn't have."
    ]


def test_R8_12_rework_tasks_count_as_tasks():
    rework = PLAN + (
        "\n## Rework 1\n\n## Task R1: Retry\n\n"
        "- Files: change `src/parser.py`.\n"
        "- Interfaces: consumes `ParseError` (Task 2).\n"
    )
    assert problems(rework) == []
    assert problems(rework + "\nTask R2 waits.\n") == [
        "Task R1 names Task R2, which the plan doesn't have."
    ]


def test_R8_12_a_created_folder_covers_the_paths_under_it():
    plan = PLAN.replace(
        "create `src/parser.py` and `tests/test_parser.py`;",
        "create `src/parse/` and `tests/test_parser.py`;",
    ).replace("change `src/parser.py`, `tests", "change `src/parse/mod.py`, `tests")
    assert problems(plan) == []


def test_R8_12_a_qualified_name_matches_its_parts():
    plan = PLAN.replace(
        "consumes `Parser` (Task 1)", "consumes `Parser::parse` (Task 1)"
    )
    assert problems(plan) == []
    assert problems(plan.replace("`parse(text: str) -> Tree`", "`load`")) == [
        "Task 2 consumes `Parser::parse` from Task 1, which doesn't mention it; "
        "name the task that produces it."
    ]
