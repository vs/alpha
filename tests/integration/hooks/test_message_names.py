"""Ids the project knows are shown to the user with their names (spec, R37
(message-names))."""

import json
import subprocess
import time
from typing import Any

import message_names
import pytest

from .conftest import Project
from .test_accept import noted

PLAN = "docs/alpha/features/2026-12-21-demo/plan.md"
LEDGER = ".claude/alpha/notes/2026-12-21-demo/progress.md"
FNV = "Task 3 (pin-outputs): Ruling 1 (fnv-hash)"
CACHE = "Task 5 (warm-start): Ruling 1 (cache-key)"
TAG = "[build low]: what — why — cost"


@pytest.fixture
def build(project: Project) -> Project:
    """A project with requirements, a plan of five tasks and its ledger."""
    project.write(
        "docs/alpha/specification.md",
        "| ID | Requirement |\n|---|---|\n"
        "| R9 (render-base) | It stays. |\n| R10 (fresh-clone) | It syncs. |\n"
        "An example, `R77 (not-real)`, isn't an item.\n",
    )
    project.write(
        PLAN,
        "# Demo plan\n\n## Task 1 (first-cut): Cut\n\n## Task 2 (second-cut): Cut\n\n"
        "## Task 3 (pin-outputs): Pin\n\n## Task 5 (warm-start): Warm\n\n"
        "## Task R1 (cache-rework): Rework\n\n"
        "```text\nR78 (also-unreal)\n```\n",
    )
    project.write(
        LEDGER,
        f"# Ledger: {PLAN}\n2026-12-21T10:00Z {FNV} {TAG}\n"
        "2026-12-21T10:01Z Q4 (cache-limit): Task 5 (warm-start): decision: How "
        "large? — provisional: 1 GB — affects: none\n"
        "2026-12-21T10:01Z Q5 (cache-place): Task 5 (warm-start): decision: Where? "
        "— provisional: home — affects: none\n",
    )
    return project


def ask(project: Project, question: str, **more: Any):
    option = {"label": "Yes", "description": "Go on."}
    questions = [
        {"question": question, "header": "Next", "options": [option], **more},
    ]
    return project.run_hook(
        "message_names.py",
        {
            "hook_event_name": "PreToolUse",
            "tool_name": "AskUserQuestion",
            "tool_input": {"questions": questions},
        },
    )


def stop(project: Project, message: str, **more: Any):
    return project.run_hook(
        "message_names.py",
        {
            "hook_event_name": "Stop",
            "stop_hook_active": False,
            "last_assistant_message": message,
            **more,
        },
    )


def silent(done: subprocess.CompletedProcess[str]) -> bool:
    return (done.returncode, done.stdout, done.stderr) == (0, "", "")


def test_R37_a_question_without_names_is_blocked(build: Project) -> None:
    done = ask(build, "Ruling 1 changed the hash. Keep it?")
    assert done.returncode == 2
    assert FNV in done.stderr
    assert silent(ask(build, f"{FNV} changed the hash. Keep it?"))
    assert "Task 1 (first-cut)" in ask(build, "Are Tasks 1 to 2 done?").stderr
    option = {"label": "Keep it", "description": "As ruling 1 says."}
    assert FNV in ask(build, "Keep the hash?", options=[option]).stderr


def test_R37_named_or_unknown_ids_pass(build: Project) -> None:
    for text in (
        "Ruling 1 (fnv-hash) stays?",
        "R2 has no item. Keep it?",
        "R77 and R78 are only examples?",
        "Task 9 isn't in the plan?",
    ):
        assert silent(ask(build, text)), text


def test_R37_a_repeated_ruling_number_names_every_match(build: Project) -> None:
    ledger = build.root / LEDGER
    ledger.write_text(f"{ledger.read_text()}2026-12-21T10:02Z {CACHE} {TAG}\n")
    done = ask(build, "Keep Ruling 1?")
    assert FNV in done.stderr and CACHE in done.stderr


def test_R37_the_last_message_is_checked_at_stop(project: Project) -> None:
    named = {"id": "F-043108", "name": "rule2-unquoted", "status": "open"}
    fixed = {"id": "F-abc123", "name": "stale-cache", "status": "fixed"}
    old = {"id": "F-000001", "status": "fixed"}  # a 2.x one, without a name
    noted(project, named, fixed, old)
    out = json.loads(stop(project, "Only F-043108 is open; F-abc123 is fixed.").stdout)
    assert out["decision"] == "block"
    assert "F-043108 (rule2-unquoted)" in out["reason"]
    assert "F-abc123 (stale-cache)" in out["reason"]
    assert silent(stop(project, "Only F-043108 (rule2-unquoted) is open."))


def test_R37_a_stop_blocks_only_once(build: Project) -> None:
    assert "decision" in json.loads(stop(build, "R9 is done.").stdout)
    assert silent(stop(build, "R9 is done.", stop_hook_active=True))


@pytest.fixture
def known(build: Project) -> dict[str, set[str]]:
    return message_names.known(build.root)


def test_R37_known_ids_come_from_the_docs_the_build_and_the_review(
    known: dict[str, set[str]],
) -> None:
    assert known == {
        "R9": {"R9 (render-base)"},
        "R10": {"R10 (fresh-clone)"},
        "Task 1": {"Task 1 (first-cut)"},
        "Task 2": {"Task 2 (second-cut)"},
        "Task 3": {"Task 3 (pin-outputs)"},
        "Task 5": {"Task 5 (warm-start)"},
        "Task R1": {"Task R1 (cache-rework)"},
        "Ruling 1": {FNV},
        "Q4": {"Q4 (cache-limit)"},
        "Q5": {"Q5 (cache-place)"},
    }


@pytest.mark.parametrize("link", ["[{0}](../../{0})", "[{0}](<../../{0}>)"])
def test_R37_known_ids_come_from_the_linked_requirements(
    build: Project, link: str
) -> None:
    build.write("docs/our reqs (v2).md", "| R12 (own-doc) | Ours. |\n")
    build.write("docs/other.md", "| R13 (not-linked) | Theirs. |\n")
    path = "docs/our reqs (v2).md"
    build.write(
        "docs/alpha/specification.md",
        f"# Demo\n\n## Requirements\n\nSee {link.format(path)}.\n\n"
        "## Errors\n\nSee [docs/other.md](../../docs/other.md).\n",
    )
    assert "R12 (own-doc)" in ask(build, "Drop R12?").stderr
    assert silent(ask(build, "Drop R13?"))


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("R9's check passes.", ["R9"]),
        ("**R9** passes.", ["R9"]),
        ("See (R9).", ["R9"]),
        ("Q4 and Q5 wait.", ["Q4", "Q5"]),
        ("Q4/Q5 wait.", ["Q4", "Q5"]),
        ("R9-R10 pass.", ["R9", "R10"]),
        ("Tasks 1 to 3 are done.", ["Task 1", "Task 3"]),
        ("Tasks 1, 2 and 3 are done.", ["Task 1", "Task 2", "Task 3"]),
        ("Task 3 ruling 1 stays.", ["Task 3", "Ruling 1"]),
        ("| R9 | not-started |", ["R9"]),
        ("[R9](docs/spec.md) passes.", ["R9"]),
        ("R9 (it stays) passes.", ["R9"]),
        ("R9 and R9 again.", ["R9"]),
        ("Tasks 1-3 are done.", ["Task 1", "Task 3"]),
        ("Tasks 1–3 are done.", ["Task 1", "Task 3"]),
        ("Tasks 1 or 3 is next.", ["Task 1", "Task 3"]),
        ("Rulings 1-2 stay.", ["Ruling 1"]),
        ("Task R1 waits.", ["Task R1"]),
        ("R9/Task 3 hold.", ["R9"]),
        ("R9 (render-base-line) passes.", ["R9"]),
        ("R9 (pre-render-base) passes.", ["R9"]),
        ("R9 (render-baseline) passes.", ["R9"]),
        ("R9 (render-baseX) passes.", ["R9"]),
        ("Our R9 (their-thing) passes.", ["R9"]),
    ],
)
def test_R37_a_bare_id_is_found(
    known: dict[str, set[str]], text: str, ids: list[str]
) -> None:
    assert message_names.unnamed(text, known) == ids


@pytest.mark.parametrize(
    "text",
    [
        "Run `alpha show R9` now.",
        "```\nR9 failed\n```",
        "> R9 is too strict\n\nI agree.",
        'You wrote "drop R9", so I did.',
        "You wrote “drop R9”, so I did.",
        "Open docs/R9/notes, R9.md and src/Q4.",
        "See https://example.com/R9?x=Q4#R10 and [the spec](spec.md#R9).",
        "The R9-style name, XR9, R9a, R9.1 and #R9.",
        "| R9 | render-base | done |",
        "| R9 (render-base) | done |",
        "R9 (render-base) passes. R9 also covers squashes.",
        "**R9** (render-base) and `R10` (`fresh-clone`) pass.",
        "[R9](spec.md) (render-base) passes.",
        "R9\n(render-base) passes.",
        "F-043108 (rule2-unquoted, open) and R9 (render-base; done).",
        "Tasks 1 (first-cut) to 3 (pin-outputs) are done.",
        "Task 3 (pin-outputs) ruling 1 (fnv-hash) stays.",
        "render-base (R9) passes.",
        "R9: _render-base_ passes.",
        'R9, the "render-base" rule, passes.',
        "R9 is what `render-base` stands for.",
        "The pre-R9 name, v.R9 and api/R9.",
        "Open docs/R9/notes.md, tests/test_R9_x.py and reports/task-3.md.",
        "Open R9/notes.md.",
        "Task 3 (pin-outputs) and 5 tests pass.",
        "I'll split this into task 1 and task 2.",
    ],
)
def test_R37_text_that_isnt_a_bare_id_passes(
    known: dict[str, set[str]], text: str
) -> None:
    assert message_names.unnamed(text, known) == []


def test_R37_every_form_it_asks_for_passes(known: dict[str, set[str]]) -> None:
    for forms in known.values():
        for form in forms:
            assert message_names.unnamed(form, known) == [], form


def test_R37_a_message_passes_when_nothing_can_be_read(build: Project) -> None:
    for payload in ({}, {"hook_event_name": "Stop"}, {"last_assistant_message": 3}):
        assert silent(build.run_hook("message_names.py", payload))
    for odd in ("R9", ["R9"], 9, None, {"questions": None}):
        payload = {"hook_event_name": "PreToolUse", "tool_input": odd}
        assert silent(build.run_hook("message_names.py", payload)), odd
    (build.root / LEDGER).write_bytes(b"# Ledger: ../../\xff.md\n\xff\xfe")
    assert "R9 (render-base)" in ask(build, "Is R9 done?").stderr
    (build.root / LEDGER).chmod(0)
    (build.root / "docs/alpha/specification.md").unlink()
    (build.root / ".git").rename(build.root / "no-git")
    assert silent(ask(build, "Are R9, F-043108 and Ruling 1 done?"))


def test_R37_a_huge_message_is_read_in_time(known: dict[str, set[str]]) -> None:
    pieces = ("word ", "x", "| R9 ", "R9 (", "R9/", "a-", "Tasks 1, ", "Tasks 1 (")
    for piece in pieces:
        start = time.monotonic()
        message_names.unnamed(piece * (300_000 // len(piece)), known)
        assert time.monotonic() - start < 5, piece
