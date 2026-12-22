"""The user's `accept F-xxxxxx` (spec, R27 (risk-accept))."""

import json
from typing import Any

import review

from .conftest import Project

RISKY = {
    "id": "F-abc123",
    "name": "edited-migration",
    "principle": "safe-migrations",
    "file": "api/migrations/0001.sql",
    "line": 1,
    "problem": "It edits a migration.",
    "fix": "Add a new one.",
    "status": "open",
}


def noted(project: Project, *findings: dict[str, Any]) -> str:
    project.write("README.md", "# Base\n")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "chore: Base")
    project.git("update-ref", "refs/remotes/origin/main", "HEAD")
    project.git("switch", "-q", "-c", "feature")
    project.write("api/migrations/0001.sql", "create table t (id int);\n")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "feat: Add a table")
    tree = project.git("rev-parse", "HEAD^{tree}").stdout.strip()
    review.write_note(
        project.root,
        tree,
        {
            "kind": "review",
            "branch": "feature",
            "base": "",
            "findings": findings or [RISKY],
        },
    )
    return tree


def prompt(project: Project, text: str):
    return project.run_hook(
        "accept.py", {"hook_event_name": "UserPromptSubmit", "prompt": text}
    )


def test_R27_only_the_users_prompt_accepts_a_risk_path_finding(
    project: Project,
) -> None:
    tree = noted(project)
    project.git("commit", "-q", "--allow-empty", "-m", "x\n\nAccepts: F-abc123 Fine.")
    assert review.gate(project.root, project.principles()) is not None
    said = prompt(project, "please accept F-abc123 now")
    assert "nothing was accepted" not in said.stdout  # not the command at all
    unchanged = review.read_note(project.root, tree)
    assert unchanged is not None and unchanged["findings"][0]["status"] == "open"
    near = json.loads(prompt(project, "accept F-abc123 please").stdout)
    context = near["hookSpecificOutput"]["additionalContext"]
    assert "nothing was accepted" in context
    assert '"accept F-abc123 (edited-migration)"' in context
    done = prompt(project, "accept F-abc123")
    context = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert context.startswith("alpha: the user accepted F-abc123 (edited-migration)")
    recorded = review.read_note(project.root, tree)
    assert recorded is not None
    assert recorded["findings"][0]["status"] == "accepted"
    assert recorded["findings"][0]["accepted_by"] == "user"
    assert review.gate(project.root, project.principles()) is None


def test_an_unknown_id_accepts_nothing(project: Project) -> None:
    noted(project)
    out = prompt(project, "accept F-000000")
    context = json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "isn't an open review finding" in context
    assert "Open findings: F-abc123 (edited-migration)." in context


def said(project: Project, text: str) -> str:
    out = json.loads(prompt(project, text).stdout)
    return out["hookSpecificOutput"]["additionalContext"]


def test_R36_a_finding_is_accepted_by_its_id_with_its_name(project: Project) -> None:
    tree = noted(project)
    wrong = said(project, "accept F-abc123 (other-finding)")
    assert "F-abc123 (other-finding) isn't an open review finding" in wrong
    recorded = review.read_note(project.root, tree)
    assert recorded is not None and recorded["findings"][0]["status"] == "open"
    done = said(project, "Accept f-ABC123 (edited-migration)")
    assert done.startswith("alpha: the user accepted F-abc123 (edited-migration)")
    assert review.gate(project.root, project.principles()) is None


def test_R36_one_problem_filed_under_two_names_is_accepted_once(
    project: Project,
) -> None:
    noted(project, RISKY, {**RISKY, "line": 9, "name": "second-place"})
    done = said(project, "accept F-abc123")
    assert "(edited-migration)" in done and "(second-place)" in done
    assert review.gate(project.root, project.principles()) is None


def test_R27_accepting_one_finding_leaves_the_others_open(project: Project) -> None:
    other = {**RISKY, "id": "F-def456", "name": "missing-index", "problem": "Slow."}
    tree = noted(project, RISKY, other)
    done = said(project, "accept F-abc123")
    assert "F-abc123 (edited-migration)" in done and "F-def456" not in done
    recorded = review.read_note(project.root, tree)
    assert [f["name"] for f in review.open_findings(recorded)] == ["missing-index"]
    blocked = review.gate(project.root, project.principles())
    assert blocked is not None and "F-def456 (missing-index)" in blocked


def test_R27_a_near_miss_on_an_id_that_isnt_open_says_so(project: Project) -> None:
    noted(project)
    near = said(project, "accept F-000000 please")
    assert "F-000000 isn't an open review finding" in near
    assert "reply with exactly" not in near


def test_R27_accepting_without_a_readable_review_asks_for_one(
    project: Project,
) -> None:
    noted(project, {k: v for k, v in RISKY.items() if k != "name"})  # a 2.x note
    for text in ("accept F-abc123", "accept F-abc123 please"):
        context = said(project, text)
        assert "nothing was accepted" in context
        assert "run the principles-reviewer again" in context
        assert "reply with exactly" not in context


def test_R36_names_dont_hide_a_near_miss(project: Project) -> None:
    noted(project)
    named = ", ".join(["F-abc123 (edited-migration)"] * 3)
    assert "nothing was accepted" in said(project, f"accept {named} please")
