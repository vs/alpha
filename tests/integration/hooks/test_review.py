"""The principles review in git notes on trees (spec,
R22 (merge-gate) to R28 (brief-facts))."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import review
import waiver
from helpers import (
    JSCPD,
    complex_function,
    fake_jscpd,
    jscpd_option,
    show_signatures,
    total_function,
    track_latin1_name,
)

from alpha.toml_write import dumps

from .conftest import (
    HOOKS,
    PRINCIPLES,
    Project,
    measure_with_ruff,
    put_first_on_path,
    section,
)

FINDING = {
    "name": "swallowed-error",
    "principle": "fail-helpfully",
    "file": "api/src/a.py",
    "line": 1,
    "problem": "It swallows every error.",
    "fix": "Catch the specific error.",
}


def commit(project: Project, rel: str, text: str = "x = 1\n") -> str:
    project.write(rel, text)
    project.git("add", "-A")
    project.git("commit", "-q", "-m", f"feat: Change {rel}")
    return project.git("rev-parse", "HEAD^{tree}").stdout.strip()


def on_a_branch(project: Project) -> None:
    """main published at a base commit, and a feature branch off it."""
    commit(project, "README.md", "# Base\n")
    project.git("update-ref", "refs/remotes/origin/main", "HEAD")
    project.git("switch", "-q", "-c", "feature")


def reviewed(project: Project, findings: list[dict[str, Any]] | None = None) -> str:
    """Brief the current tree and record a review of it, as the hook does."""
    tree = review.brief(project.root).splitlines()[0].removeprefix("Tree: ")
    brief = next(b for b in review.briefs(project.root) if b["tree"] == tree)
    review.write_note(
        project.root,
        tree,
        {
            "kind": brief["kind"],
            "branch": brief["branch"],
            "base": brief["base"],
            "recorded": len(review.briefs(project.root)),
            "findings": [
                {"id": f"F-{i:06x}", **f, "status": "open"}
                for i, f in enumerate(findings or [])
            ],
        },
    )
    return tree


def gate(project: Project) -> str | None:
    return review.gate(project.root, project.principles())


def test_R22_merge_waits_for_a_review_of_the_head_tree(project: Project) -> None:
    on_a_branch(project)
    assert gate(project) is None  # nothing to review yet
    commit(project, "api/src/a.py")
    blocked = gate(project)
    assert blocked is not None and blocked.startswith(
        "Nothing reaches main unreviewed: run the principles-reviewer agent first "
        "(1 file changed since the last review)."
    )
    reviewed(project)
    assert gate(project) is None
    project.write("api/src/a.py", "x = 2\n")
    dirty = gate(project)
    assert dirty is not None and "Commit or stash the changes" in dirty
    with pytest.raises(review.ReviewError, match="uncommitted changes"):
        review.brief(project.root)


@pytest.mark.parametrize("form", ["lean", "3.0.0"])
def test_F5_a_principle_without_active_is_reviewed(project: Project, form: str) -> None:
    project.drop_principle("lean-structure")
    data = project.principles()
    active = [p for p in data["principles"] if p.get("active", True)]
    stub = {"title": "Off", "statement": "Off.", "checked_by": ["reviewer"]}
    defaults: dict[str, Any] = {
        "active": True,
        "override": "",
        "params": {},
        "component_params": {},
    }
    unread = {"rationale": "Why.", "applies": ["always"], "core": True}
    if form == "lean":
        for p in active:
            p.pop("active", None)
    else:
        data["principles"] = [
            {**stub, "components": [], **defaults, **unread, **p}
            for p in data["principles"]
        ]
    project.write(PRINCIPLES, dumps(data))
    on_a_branch(project)
    commit(project, "outside-every-component.md")
    listed = section(review.brief(project.root), "Principles")
    assert len(data["principles"]) > len(active) > 0
    assert [line.split(" [components: ")[0] for line in listed] == [
        f"- {p['id']} ({p['title']}): {p['statement']}" for p in active
    ]


def test_R28_a_change_that_isnt_utf8_is_briefed(project: Project) -> None:
    on_a_branch(project)
    (project.root / "menu.txt").write_bytes(b"caf\xe9\n")
    commit(project, "api/src/a.py")
    assert "menu.txt" in review.brief(project.root)


@pytest.mark.parametrize("show", [review.brief, review.parts_status])
def test_R28_a_file_git_cant_name_stops_the_brief(
    project: Project, monkeypatch: pytest.MonkeyPatch, show: Any
) -> None:
    """Its diff can't be asked for, so a review of the rest would open the
    merge gate on a change nobody was shown. Deleting it is shown."""
    on_a_branch(project)
    commit(project, "api/src/a.py")
    # macOS stores no such name, so the file is in the index only.
    clean: list[str] = []

    def dirty(root: Path) -> list[str]:
        return clean

    monkeypatch.setattr(review, "dirty", dirty)
    track_latin1_name(project.root, "b.py")
    project.git("commit", "-q", "-m", "feat: Add b")
    with pytest.raises(review.ReviewError, match=r"caf\ufffd-b\.py.*isn't UTF-8"):
        show(project.root)
    assert "unreviewed" in str(gate(project))
    project.git("update-ref", "refs/remotes/origin/main", "HEAD")
    commit(project, "api/src/a.py", "x = 2\n")
    assert "api/src/a.py" in show(project.root)


def test_R24_a_follow_up_review_reviews_only_whats_new(project: Project) -> None:
    on_a_branch(project)
    commit(project, "api/src/a.py")
    commit(project, "api/src/b.py")
    other = {**FINDING, "file": "api/src/b.py", "problem": "It reads too much."}
    reviewed(project, [FINDING, other])
    blocked = gate(project)
    assert blocked is not None and (
        "F-000000 (swallowed-error), F-000001 (swallowed-error)" in blocked
    )
    commit(project, "api/src/a.py", "x = 2\n")  # the fix
    project.git(
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "chore: Keep b\n\nAccepts: F-000001 Reads are bounded.",
    )
    commit(project, "api/src/c.py")  # new work
    text = review.brief(project.root)
    assert "Kind: follow-up" in text
    assert "## Findings to check (a follow-up review: " in text
    assert "- F-000000 (swallowed-error) fail-helpfully api/src/a.py:1" in text
    assert "Accepts: F-000001 Reads are bounded." in text
    fresh = text.split("## Review afresh\n\n")[1].split("\n\n")[0]
    assert fresh.splitlines() == ["- api/src/c.py"]
    assert "## Lines the commits since changed\n\napi/src/a.py: 1\n" in text
    tree = text.splitlines()[0].removeprefix("Tree: ")
    brief = next(b for b in review.briefs(project.root) if b["tree"] == tree)
    assert brief["fresh"] == ["api/src/c.py"]
    assert brief["changed_lines"] == {"api/src/a.py": [[1, 1]]}
    note: dict[str, Any] = {
        "kind": "follow-up",
        "branch": "feature",
        "base": brief["base"],
        "findings": [
            {**f, "status": "fixed" if f["id"] == "F-000000" else "accepted"}
            for f in brief["findings"]
        ],
    }
    review.write_note(project.root, tree, note)
    assert gate(project) is None


def test_R24_a_follow_up_review_record_refuses_new_findings_on_reviewed_files(
    project: Project,
) -> None:
    on_a_branch(project)
    commit(project, "api/src/a.py", "x = 1\ny = 1\n")
    reviewed(project, [FINDING])
    commit(project, "api/src/a.py", "x = 2\ny = 1\n")
    commit(project, "api/src/c.py")
    tree = review.brief(project.root).splitlines()[0].removeprefix("Tree: ")

    def filed(
        line: int, file: str = "api/src/a.py"
    ) -> subprocess.CompletedProcess[str]:
        again = {**FINDING, "file": file, "line": line, "problem": f"At {file}:{line}."}
        body = json.dumps({"tree": tree, "checked": [], "findings": [again]})
        return project.run_hook(
            "review_record.py",
            {
                "hook_event_name": "SubagentStop",
                "agent_type": "principles-reviewer",
                "last_assistant_message": f"```json\n{body}\n```",
            },
        )

    out = json.loads(filed(2).stdout)
    assert out["decision"] == "block"
    assert "api/src/a.py:2, which this follow-up review doesn't" in out["reason"]
    assert "api/src/c.py" in out["reason"] and "api/src/a.py: 1" in out["reason"]
    assert filed(1).stdout == ""
    note = review.read_note(project.root, tree)
    assert note is not None
    assert [f["problem"] for f in note["findings"]][-1] == "At api/src/a.py:1."
    assert filed(1, "api/src/c.py").stdout == ""  # a file it reviews afresh
    note = review.read_note(project.root, tree)
    assert note is not None
    assert [f["problem"] for f in note["findings"]][-1] == "At api/src/c.py:1."


def test_R23_the_final_review_starts_after_the_last_checkpoint(
    project: Project,
) -> None:
    on_a_branch(project)
    commit(project, "api/src/a.py")
    reviewed(project, [FINDING])  # the checkpoint
    commit(project, "api/src/a.py", "x = 2\n")  # the fix
    fix_tree = review.brief(project.root).splitlines()[0].removeprefix("Tree: ")
    brief = next(b for b in review.briefs(project.root) if b["tree"] == fix_tree)
    note: dict[str, Any] = {
        "kind": "follow-up",
        "branch": "feature",
        "base": brief["base"],
        "recorded": len(review.briefs(project.root)),
        "findings": [{**f, "status": "fixed"} for f in brief["findings"]],
    }
    review.write_note(project.root, fix_tree, note)
    commit(project, "api/src/b.py")  # a later task
    text = review.brief(project.root)
    assert "Kind: review" in text
    assert f"Base: {fix_tree}" in text
    changed = text.split("## Changed files\n\n")[1].split("\n\n")[0]
    assert changed.splitlines() == ["- api/src/b.py"]


def test_R24_an_open_checkpoint_finding_carries_into_the_final_review(
    project: Project,
) -> None:
    on_a_branch(project)
    commit(project, "api/src/a.py")
    reviewed(project, [FINDING])  # the checkpoint
    commit(project, "api/src/a.py", "x = 2\n")
    commit(project, "api/src/b.py")
    text = review.brief(project.root)
    assert "Kind: follow-up" in text
    assert "- F-000000 (swallowed-error) fail-helpfully api/src/a.py:1" in text
    fresh = text.split("## Review afresh\n\n")[1].split("\n\n")[0]
    assert fresh.splitlines() == ["- api/src/b.py"]


def test_a_risk_path_finding_isnt_accepted_by_the_follow_up_review(
    project: Project,
) -> None:
    on_a_branch(project)
    commit(project, "api/migrations/0001.sql", "create table t (id int);\n")
    risky = {**FINDING, "file": "api/migrations/0001.sql"}
    reviewed(project, [risky])
    project.git("commit", "-q", "--allow-empty", "-m", "chore: Keep it")
    tree = review.brief(project.root).splitlines()[0].removeprefix("Tree: ")
    body = json.dumps(
        {
            "tree": tree,
            "checked": [{"id": "F-000000", "status": "accepted"}],
            "findings": [],
        }
    )
    project.run_hook(
        "review_record.py",
        {
            "hook_event_name": "SubagentStop",
            "agent_type": "principles-reviewer",
            "last_assistant_message": f"```json\n{body}\n```",
        },
    )
    recorded = review.read_note(project.root, tree)
    assert recorded is not None and recorded["findings"][0]["status"] == "open"
    blocked = gate(project)
    assert blocked is not None
    assert 'replying "accept F-000000 (swallowed-error)"' in blocked


def test_accepts_stop_at_the_reviewed_tree_when_git_shows_signatures(
    project: Project, tmp_path_factory: pytest.TempPathFactory
) -> None:
    on_a_branch(project)
    show_signatures(project.root, tmp_path_factory.mktemp("keys"))
    trailer = "chore: Keep {0}\n\nAccepts: F-0000{0} Reads are bounded."
    project.git("commit", "-q", "--allow-empty", "-m", trailer.format("aa"))
    commit(project, "api/src/a.py")
    tree = reviewed(project)
    project.write("api/src/b.py", "x = 1\n")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", trailer.format("bb"))
    assert review.accepts_since(project.root, tree) == [
        "Accepts: F-0000bb Reads are bounded."
    ]


def test_R23_the_last_reviewed_tree_is_found_in_history(project: Project) -> None:
    on_a_branch(project)
    commit(project, "api/src/a.py")
    b = reviewed(project)
    commit(project, "api/src/c.py")
    last = review.last_review(project.root)
    assert last is not None and last[0] == b
    # A merge from main after B keeps B as the last review.
    project.git("switch", "-q", "-c", "upstream", "refs/remotes/origin/main")
    commit(project, "web/src/m.ts", "export const m = 1;\n")
    project.git("update-ref", "refs/remotes/origin/main", "HEAD")
    project.git("switch", "-q", "feature")
    project.git("merge", "-q", "--no-edit", "upstream")
    last = review.last_review(project.root)
    assert last is not None and last[0] == b
    # A rebase gives every commit a new tree: the branch's newest note.
    project.git("rebase", "-q", "upstream")
    last = review.last_review(project.root)
    assert last is not None and last[0] == b


def test_R23_a_rewritten_review_is_found_before_an_older_one(
    project: Project,
) -> None:
    """A fix folded into the reviewed commit by a rebase takes the last
    reviewed tree out of the history, while an older reviewed tree stays in
    it: the newer review is still the last one, open findings and all."""
    on_a_branch(project)
    commit(project, "api/src/a.py")
    reviewed(project)
    commit(project, "api/src/b.py")
    later = reviewed(project, [{**FINDING, "file": "api/src/b.py"}])
    commit(project, "api/src/b.py", "x = 2\n")  # the fix
    project.git("reset", "-q", "--soft", "HEAD~2")
    project.git("commit", "-q", "-m", "feat: Add b")  # the fold
    last = review.last_review(project.root)
    assert last is not None and last[0] == later
    blocked = gate(project)
    assert blocked is not None and (
        "open review findings (F-000000 (swallowed-error))" in blocked
    )
    assert "Kind: follow-up" in review.brief(project.root)


def test_R36_a_review_with_an_unnamed_open_finding_is_run_again(
    project: Project,
) -> None:
    """A 2.x note: its open finding can't be shown by name, so the branch is
    reviewed afresh; one with nothing open still counts."""
    on_a_branch(project)
    commit(project, "api/src/a.py")
    unnamed = {k: v for k, v in FINDING.items() if k != "name"}
    tree = reviewed(project, [unnamed])
    assert review.last_review(project.root) is None
    blocked = gate(project)
    assert blocked is not None and "Nothing reaches main unreviewed" in blocked
    assert "1 waiting" in review.parts_status(project.root)
    assert "Kind: review" in review.brief(project.root)
    settled = {"id": "F-000000", **unnamed, "status": "fixed"}
    review.write_note(project.root, tree, {"branch": "feature", "findings": [settled]})
    assert gate(project) is None


def test_R23_an_unreadable_note_hides_no_other(project: Project) -> None:
    """Notes that aren't JSON, aren't UTF-8 or whose blob is gone count as
    none, and one with non-ASCII text ahead of the review doesn't shift it."""
    on_a_branch(project)
    commit(project, "api/src/a.py")
    tree = reviewed(project, [FINDING])
    ref = f"--ref={review.NOTES_REF}"
    for rel, text in (
        ("one.md", '{"branch": "feature", "why": "é → ü"}'.encode()),
        ("two.md", b"not json\n"),
        ("three.md", b'{"branch": "\xff"}'),
        ("four.md", b"gone"),
    ):
        blob = subprocess.run(
            ["git", "hash-object", "-w", "--stdin"],
            cwd=project.root,
            input=text,
            capture_output=True,
            check=True,
        ).stdout.decode()
        sha = blob.strip()
        project.write(rel, rel)
        on = project.git("hash-object", "-w", rel).stdout.strip()
        project.git("notes", ref, "add", "-C", sha, on)
        (project.root / rel).unlink()
    lost = project.root / ".git/objects" / sha[:2] / sha[2:]
    lost.unlink()
    commit(project, "api/src/b.py")
    for _ in ("missing", "corrupt"):
        last = review.last_review(project.root)
        assert last is not None and last[0] == tree
        [finding] = review.open_findings(last[1])
        assert finding["name"] == "swallowed-error"
        lost.write_bytes(b"corrupt")


def test_R23_a_note_on_main_carries_nothing_into_a_branch(project: Project) -> None:
    commit(project, "api/src/a.py")
    reviewed(project, [FINDING])  # on main, with an open finding
    project.git("update-ref", "refs/remotes/origin/main", "HEAD")
    project.git("switch", "-q", "-c", "feature")
    commit(project, "api/src/c.py")
    assert review.last_review(project.root) is None
    text = review.brief(project.root)
    assert "Kind: review" in text and "F-000000" not in text


def test_R23_the_brief_holds_only_files_changed_since(project: Project) -> None:
    on_a_branch(project)
    commit(project, "api/src/a.py")
    reviewed(project)
    commit(project, "api/src/c.py")
    text = review.brief(project.root)
    changed = text.split("## Changed files\n\n")[1].split("\n\n")[0]
    assert changed.splitlines() == ["- api/src/c.py"]
    diff = text.split("## Diff")[1]
    assert "diff --git a/api/src/c.py b/api/src/c.py" in diff
    assert "api/src/a.py" not in diff


def test_R23_the_brief_names_deleted_files_without_their_text(
    project: Project,
) -> None:
    for name in ("a", "b"):
        project.write(f"viewer/src/{name}.ts", "const viewerText = 1;\n")
    project.write("api/src/gone.py", "gone_text = 1\n")
    on_a_branch(project)
    project.git("rm", "-q", "-r", "viewer", "api/src/gone.py")
    commit(project, "api/src/c.py")
    text = review.brief(project.root)
    changed = text.split("## Changed files\n\n")[1].split("\n\n")[0]
    assert changed.splitlines() == ["- api/src/c.py"]
    deleted = text.split("## Deleted (not in the diff)\n\n")[1].split("\n\n")[0]
    assert deleted.splitlines() == ["- api/src/gone.py", "- viewer/ (2 files)"]
    diff = text.split("## Diff")[1]
    assert "diff --git a/api/src/c.py b/api/src/c.py" in diff
    assert "viewerText" not in diff and "gone_text" not in diff


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("diff.ignoreSubmodules", "none"),
        ("diff.ignoreSubmodules", "all"),
        ("diff.submodule", "log"),
    ],
)
def test_R23_a_bumped_submodule_is_changed_not_deleted(
    project: Project, key: str, value: str
) -> None:
    project.git("config", key, value)
    (project.root / "third_party/lib").mkdir(parents=True)
    project.write("README.md", "# Base\n")
    project.git("add", "README.md")
    link = "160000,{},third_party/lib"
    project.git("update-index", "--add", "--cacheinfo", link.format("1" * 40))
    project.git("commit", "-q", "-m", "chore: Add lib")
    project.git("update-ref", "refs/remotes/origin/main", "HEAD")
    project.git("switch", "-q", "-c", "feature")
    project.git("update-index", "--cacheinfo", link.format("2" * 40))
    project.git("commit", "-q", "-m", "chore: Bump lib")
    text = review.brief(project.root)
    changed = text.split("## Changed files\n\n")[1].split("\n\n")[0]
    assert changed.splitlines() == ["- third_party/lib"]
    assert "## Deleted" not in text
    assert "+Subproject commit " + "2" * 40 in text


def test_the_brief_lists_waivers_only_for_the_files_it_reviews(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(project.root)
    project.write(".gitignore", ".claude/alpha/state/\n")
    on_a_branch(project)
    commit(project, "api/src/a.py")
    waiver.waive(project.root, "renames a field only", ["api/src/a.py"])
    waiver.waive(project.root, "internal change only", ["api/src/a.py"], "docs")
    reviewed(project)
    commit(project, "api/src/c.py")
    waiver.waive(project.root, "wiring only, no logic", ["api/src/c.py"])
    text = review.brief(project.root)
    assert "- api/src/c.py: wiring only, no logic" in text
    assert "renames a field only" not in text
    assert "internal change only" not in text


def test_a_waiver_whose_change_reached_main_is_dropped(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(project.root)
    project.write(".gitignore", ".claude/alpha/state/\n")
    on_a_branch(project)
    commit(project, "api/src/a.py")
    project.git("rm", "-q", "README.md")
    commit(project, "api/src/b.py")
    waiver.waive(project.root, "renames a field only", ["api/src/a.py"])
    waiver.waive(project.root, "drops a stale readme", ["README.md"], "docs")
    project.git("update-ref", "refs/remotes/origin/main", "HEAD")
    project.git("switch", "-q", "-c", "next")
    commit(project, "api/src/c.py")
    waiver.waive(project.root, "wiring only, no logic", ["api/src/c.py"])
    review.brief(project.root)
    assert waiver.waivers(project.root) == {"api/src/c.py": "wiring only, no logic"}
    assert waiver.waivers(project.root, "docs") == {}


def test_R23_alphas_own_writes_are_left_out(project: Project) -> None:
    on_a_branch(project)
    tree = commit(project, ".claude/alpha/hooks/x.py", "# alpha's\n")
    render = project.git("commit-tree", tree, "-m", "alpha render").stdout.strip()
    project.git("notes", "--ref=alpha-rendered", "add", "-m", render, "HEAD")
    commit(project, "api/src/a.py")
    assert review.files_to_review(project.root, None) == ["api/src/a.py"]


def test_R23_the_build_log_after_the_final_review_needs_no_review(
    project: Project,
) -> None:
    """execute commits the build log, the ledger's lines word for word, after
    the final review; that commit mustn't send the branch back for another."""
    on_a_branch(project)
    commit(project, "api/src/a.py")
    reviewed(project)
    log = "docs/alpha/features/2026-12-09-parser/build-log.md"
    commit(project, log, "# Build log: Parser\n")
    assert gate(project) is None
    commit(project, "docs/alpha/features/2026-12-09-parser/notes.md", "# Notes\n")
    assert review.files_to_review(project.root, None) == [
        "api/src/a.py",
        "docs/alpha/features/2026-12-09-parser/notes.md",
    ]


ANSWERS = ".claude/alpha/project.json"
INSTALLED = ".claude/alpha/installed.json"
COMPLIANCE_PLAN = ".claude/alpha/adoption.json"
STEP = {"id": "p4-a", "status": "pending", "reason": ""}
RECORD = {
    "kit_version": "1.1.0",
    "on": "2026-11-11",
    "components": ["api"],
    "preexisting": [],
}


def answers_on_main(project: Project) -> dict[str, Any]:
    """main with an adopted project's answers, install record and compliance
    plan, and a feature branch off it."""
    data: dict[str, Any] = {
        "releases": {"process": "Tag vX.Y.Z on main."},
        "adoption": {"git_hooks": "alpha"},
    }
    project.write(INSTALLED, json.dumps(RECORD, indent=2))
    project.write(COMPLIANCE_PLAN, json.dumps({"steps": [STEP]}, indent=2))
    commit(project, ANSWERS, json.dumps(data, indent=2))
    project.git("update-ref", "refs/remotes/origin/main", "HEAD")
    project.git("switch", "-q", "-c", "feature")
    return data


def test_R23_installed_json_needs_no_review(project: Project) -> None:
    """alpha update moves the install record's kit_version: alpha's own
    record, not a decision."""
    answers_on_main(project)
    bumped = {**RECORD, "kit_version": "1.1.1"}
    commit(project, INSTALLED, json.dumps(bumped, indent=2))
    assert review.files_to_review(project.root, None) == []
    assert gate(project) is None


def test_R23_a_steps_status_needs_no_review(project: Project) -> None:
    """alpha adopt start and done set a step's status and branch: alpha's own
    records, not decisions. A dropped step's reason is the user's."""
    answers_on_main(project)
    step = {**STEP, "status": "done", "branch": "alpha/p4-a"}
    plan = {"steps": [step]}
    commit(project, COMPLIANCE_PLAN, json.dumps(plan, indent=2))
    assert review.files_to_review(project.root, None) == []
    assert gate(project) is None
    step["reason"] = "not worth it"
    commit(project, COMPLIANCE_PLAN, json.dumps(plan, indent=2))
    assert review.files_to_review(project.root, None) == [COMPLIANCE_PLAN]


def test_a_changed_answer_is_still_reviewed(project: Project) -> None:
    data = answers_on_main(project)
    data["releases"]["process"] = "Tag and publish."
    commit(project, ANSWERS, json.dumps(data, indent=2))
    assert review.files_to_review(project.root, None) == [ANSWERS]


def test_R23_a_merged_branch_note_carries_nothing_into_its_next_work(
    project: Project,
) -> None:
    """A branch reviewed with an open finding, merged as it was, then reused
    under the same name: its old note isn't this work's last review."""
    on_a_branch(project)
    commit(project, "api/src/a.py")
    reviewed(project, [FINDING])
    project.git("update-ref", "refs/remotes/origin/main", "HEAD")  # merged
    commit(project, "api/src/c.py")
    assert review.last_review(project.root) is None


def test_R35_the_review_leaves_out_not_code(project: Project) -> None:
    project.set_not_code("examples")
    on_a_branch(project)
    commit(project, "examples/app.py")
    assert gate(project) is None  # only not-code changes: nothing to review
    commit(project, "api/src/a.py")
    text = review.brief(project.root)
    changed = text.split("## Changed files\n\n")[1].split("\n\n")[0]
    assert changed.splitlines() == ["- api/src/a.py"]
    skipped = text.split("## Not code (not reviewed)\n\n")[1].split("\n\n")[0]
    assert skipped.splitlines() == ["- examples/app.py"]
    assert "examples/app.py" not in text.split("## Diff")[1]
    rules = text.split("## Stack rules\n\n")[1].split("\n\n")[0]
    assert "python:" in rules and "typescript:" not in rules
    blocked = gate(project)
    assert blocked is not None and "(1 file changed since" in blocked


CITED_RULES = """# Guidelines

#### G6. Ordered collections only

Use BTreeMap, never HashMap, in anything written out.

#### G7. Stable hashes

Hash canonical bytes with blake3.

##### Example

```sh
# a comment in a fence, not a heading
b3sum model.jsonl
```

#### G8. Seeds and clocks are parameters

Pass the seed in.

#### G60. Not G6

Unrelated.
"""


def test_R28_the_brief_quotes_cited_rules_and_lists_shortcuts(
    project: Project,
) -> None:
    data = project.principles()
    cited = next(
        p
        for p in data["principles"]
        if p.get("active", True) and "reviewer" in p["checked_by"]
    )
    cited["statement"] = "The same inputs give the same bytes (G6, G7)."
    unlisted = next(p for p in data["principles"] if p is not cited)
    unlisted.update(active=False, statement="Seeds are parameters (G8).")
    project.write(PRINCIPLES, dumps(data))
    project.write("docs/guidelines/README.md", CITED_RULES)
    stale = "docs/alpha/bug-fixes/2026-12-01-x/specification.md"
    project.write(stale, "### G6 A stale copy\n\nOld text.\n")
    project.write("notes/rules.md", "## G7 A not-code copy\n\nNot code.\n")
    project.write("docs/rules.md", "## G7 Twice defined\n\nThe second copy.\n")
    project.set_not_code("notes")
    project.write(
        "mentalvm/src/run.rs",
        "fn run() {}\n/// shortcut: removed\n/// shortcut: kept\nfn hash() {}\n",
    )
    on_a_branch(project)
    commit(
        project,
        "mentalvm/src/run.rs",
        "fn run() {}\n/// shortcut: kept\nfn mid() {}\n"
        "/// shortcut: not cryptographic; switch later\nfn hash() {}\n",
    )
    text = review.brief(project.root)
    rules = text.split("## Rules the principles cite\n\n")[1].split("\n## ")[0]
    assert rules.splitlines() == [
        "### G6, docs/guidelines/README.md:3",
        "",
        "> #### G6. Ordered collections only",
        ">",
        "> Use BTreeMap, never HashMap, in anything written out.",
        "",
        "### G7, docs/guidelines/README.md:7",
        "",
        "> #### G7. Stable hashes",
        ">",
        "> Hash canonical bytes with blake3.",
        ">",
        "> ##### Example",
        ">",
        "> ```sh",
        "> # a comment in a fence, not a heading",
        "> b3sum model.jsonl",
        "> ```",
        "",
        "### G7, docs/rules.md:1",
        "",
        "> ## G7 Twice defined",
        ">",
        "> The second copy.",
    ]
    shortcuts = text.split("## Shortcuts added\n\n")[1].split("\n\n")[0]
    assert shortcuts.splitlines() == [
        "- mentalvm/src/run.rs:4: shortcut: not cryptographic; switch later"
    ]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("diff.noprefix", "true"),
        ("diff.mnemonicPrefix", "true"),
        ("diff.dstPrefix", "new/"),
        ("diff.external", "true"),
        ("diff.interHunkContext", "9"),
        ("color.ui", "always"),
    ],
)
def test_R28_the_brief_holds_under_any_diff_settings(
    project: Project, key: str, value: str
) -> None:
    commit(project, "mentalvm/src/run.rs", "one\ntwo\nthree\n")
    on_a_branch(project)
    project.git("config", key, value)
    changed = "ONE\ntwo\n/// shortcut: not cryptographic\n"
    commit(project, "mentalvm/src/run.rs", changed)
    text = review.brief(project.root)
    shortcuts = text.split("## Shortcuts added\n\n")[1].split("\n\n")[0]
    assert shortcuts.splitlines() == [
        "- mentalvm/src/run.rs:3: shortcut: not cryptographic"
    ]
    assert "\ndiff --git a/mentalvm/src/run.rs b/mentalvm/src/run.rs\n" in text
    assert "\n+/// shortcut: not cryptographic\n" in text


def test_R28_a_shortcut_in_a_file_whose_name_git_quotes_is_named(
    project: Project,
) -> None:
    on_a_branch(project)
    commit(project, 'src/a\t"b".rs', "/// shortcut: not cryptographic\n")
    text = review.brief(project.root)
    assert '- src/a\t"b".rs:1: shortcut: not cryptographic' in text


@pytest.mark.parametrize("setting", [None, "color.ui=always"])
def test_R28_a_cited_rule_is_found_at_gits_line(
    project: Project, setting: str | None
) -> None:
    """Python's splitlines also breaks at U+2028 and form feeds, which git
    counts as part of a line."""
    if setting is not None:
        project.git("config", *setting.split("="))
    data = project.principles()
    cited = next(
        p
        for p in data["principles"]
        if p.get("active", True) and "reviewer" in p["checked_by"]
    )
    cited["statement"] = "Ordered output (G6)."
    project.write_principles(data)
    rules = "# Rules\n\nA line\u2028with a separator and a \f feed.\n\n"
    heading = "## G6 Ordered\u2028always\n"
    project.write("docs/rules.md", rules + heading + "\nSort.\n\n## G7 Hashes\n")
    on_a_branch(project)
    commit(project, "api/src/a.py")
    text = review.brief(project.root)
    quoted = text.split("## Rules the principles cite\n\n")[1].split("\n## ")[0]
    assert quoted.rstrip("\n").split("\n") == [
        "### G6, docs/rules.md:5",
        "",
        "> ## G6 Ordered\u2028always",
        ">",
        "> Sort.",
    ]


def test_R28_the_brief_lists_complexity_and_names(project: Project) -> None:
    measure_with_ruff(project)
    commit(project, "api/src/a.py", complex_function("f"))
    commit(project, "api/src/b.py", "x = 1\n")
    on_a_branch(project)
    split = "def g(): ...\n\n\ndef h(): ...\n\n\ndef f(x: int) -> int:\n    return x\n"
    commit(project, "api/src/a.py", split)
    text = review.brief(project.root)
    assert section(text, "Complexity removed") == [
        "- api/src/a.py: f (C901); functions the change adds there: g, h"
    ]
    assert "## Complexity added" not in text
    commit(project, "api/src/b.py", complex_function("k"))
    text = review.brief(project.root)
    assert section(text, "Complexity added") == ["- api/src/b.py: k (C901)"]
    assert "not measured" not in text
    commit(project, "api/src/c.py", "class Gap: ...\n\n\nclass _Gap: ...\n")
    assert "## New names" not in review.brief(project.root)
    glossary = "| Term | Meaning | Avoid | Code |\n|---|---|---|---|\n"
    commit(project, "docs/terms.md", f"{glossary}| hole | A lack. | | `Hole`, `g` |\n")
    text = review.brief(project.root)
    assert section(text, "New names") == [
        "- api/src/a.py: h (4)",
        "- api/src/b.py: k (1)",
        "- api/src/c.py: Gap (1)",
    ]


def test_R28_the_brief_lists_added_opt_outs(project: Project) -> None:
    commit(project, "api/src/a.py", "import os  # noqa: F401\n\nx = 1\n")
    table = "# Contributing\n\n## Exceptions\n\n| Path | Check | Why |\n|---|---|---|\n"
    old_row = "| `api/src/a.py` | ruff `F401` | Loaded for its effect. |\n"
    commit(project, "CONTRIBUTING.md", table + old_row)
    on_a_branch(project)
    moved = "y = 2  # noqa: E501\nx = 1\n\nimport os  # noqa: F401\n"
    commit(project, "api/src/a.py", moved)
    row = "| `api/src/a.py` | ruff `E501` | A long link. |"
    commit(project, "CONTRIBUTING.md", f"{table}{old_row}{row}\n")
    text = review.brief(project.root)
    assert section(text, "Opt-outs added") == [
        "- api/src/a.py:1: # noqa (E501)",
        "- CONTRIBUTING.md: a row for `api/src/a.py`: ruff `E501`",
    ]
    assert text.split("\n## Diff\n")[0].count("A long link.") == 1


def test_R28_the_brief_lists_added_clones(
    project: Project,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = tmp_path_factory.mktemp("clones")
    # What jscpd finds in the project once orders.py has its copy.
    does = [f'[ ! -f src/orders.py ] || cp "{JSCPD}/new-clone.json" "$out"']
    put_first_on_path(monkeypatch, fake_jscpd(folder, does=does))
    project.set_not_code("examples")
    project.write("examples/a.py")
    commit(project, "src/billing.py", total_function("invoice_total"))
    one = "def one() -> int:\n    return 1\n"
    commit(project, "src/orders.py", one)
    on_a_branch(project)
    copy = f"{one}\n\n{total_function('order_total')}"
    commit(project, "src/orders.py", copy)
    text = review.brief(project.root)
    assert section(text, "Clones added") == [
        "- src/orders.py:5: lines 5-18 repeat src/billing.py:1-14"
    ]
    assert "## Clones not measured" not in text
    base = jscpd_option(folder, "--baseline-from-ref")
    old = project.git("rev-parse", "main^{tree}").stdout.strip()
    # jscpd takes a commit only, and git no commit without an author.
    made = project.git("show", "-s", "--format=%an %T", base).stdout.strip()
    assert made == f"alpha {old}"
    assert jscpd_option(folder, "--ignore") == "./.claude/**,./examples/**"

    reviewed(project)
    commit(project, "src/orders.py", copy.replace("return 1", "return 2"))
    assert "## Clones" not in review.brief(project.root)


def test_R28_a_copy_of_a_file_main_brought_in_is_listed(
    project: Project,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Since the last review both files are new, and only one is the branch's."""
    on_a_branch(project)
    commit(project, "api/src/a.py")
    reviewed(project)
    project.git("switch", "-q", "main")
    commit(project, "src/billing.py", total_function("invoice_total"))
    project.git("update-ref", "refs/remotes/origin/main", "HEAD")
    project.git("switch", "-q", "feature")
    project.git("merge", "-q", "--no-edit", "main")
    one = "def one() -> int:\n    return 1\n"
    commit(project, "src/orders.py", f"{one}\n\n{total_function('order_total')}")
    folder = tmp_path_factory.mktemp("clones")
    put_first_on_path(monkeypatch, fake_jscpd(folder, "new-clone.json"))
    assert section(review.brief(project.root), "Clones added") == [
        "- src/orders.py:5: lines 5-18 repeat src/billing.py:1-14"
    ]


def test_R28_a_clone_between_two_parts_is_listed_once(
    project: Project,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(review, "PART_LINES", 1)  # a part for each file
    folder = tmp_path_factory.mktemp("clones")
    put_first_on_path(monkeypatch, fake_jscpd(folder, "new-clone.json"))
    on_a_branch(project)
    commit(project, "src/billing.py", total_function("invoice_total"))
    one = "def one() -> int:\n    return 1\n"
    commit(project, "src/orders.py", f"{one}\n\n{total_function('order_total')}")
    briefs = [review.brief(project.root, part) for part in (1, 2)]
    assert ["## Clones added" in text for text in briefs] == [True, False]


@pytest.mark.parametrize("edit", ["reword", "squash", "rebase onto a new main"])
def test_R23_history_edits_that_keep_the_content_need_no_review(
    project: Project, edit: str
) -> None:
    on_a_branch(project)
    commit(project, "api/src/a.py")
    commit(project, "api/src/b.py")
    reviewed(project)
    if edit == "reword":
        project.git("commit", "-q", "--amend", "-m", "feat: Reword")
    elif edit == "squash":
        project.git("reset", "-q", "--soft", "refs/remotes/origin/main")
        project.git("commit", "-q", "-m", "feat: Squash")
    else:
        project.git("switch", "-q", "-c", "upstream", "refs/remotes/origin/main")
        commit(project, "web/src/m.ts", "export const m = 1;\n")
        project.git("update-ref", "refs/remotes/origin/main", "HEAD")
        project.git("switch", "-q", "feature")
        project.git("rebase", "-q", "upstream")
    assert gate(project) is None


def lines(word: str, count: int) -> str:
    return "".join(f"{word}_{i} = {i}\n" for i in range(count))


LARGE = {
    "api/src/a.py": lines("a", 300),
    "api/tests/test_a.py": lines("t", 300),
    "api/README.md": lines("g", 200),
    "docs/reference.md": lines("r", 1600),
}


def large_change(project: Project) -> None:
    """A branch of 2,424 diff lines in api's source, its tests and docs."""
    on_a_branch(project)
    for rel, text in LARGE.items():
        project.write(rel, text)
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "feat: Add a large change")


def diff_lines(project: Project, paths: list[str]) -> int:
    out = project.git("diff", "refs/remotes/origin/main", "HEAD", "--", *paths)
    return out.stdout.count("\n")


def cli(project: Project, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(HOOKS / "review.py"), *args],
        cwd=project.root,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project.root)},
        capture_output=True,
        text=True,
    )


def test_R25_F12_a_large_change_is_reviewed_in_parts(project: Project) -> None:
    project.set_not_code("examples")
    large_change(project)
    assert diff_lines(project, list(LARGE)) == 2424
    parts = review.parts(project.root)
    assert parts == [
        ["api/src/a.py", "api/tests/test_a.py", "api/README.md"],
        ["docs/reference.md"],
    ]
    assert diff_lines(project, parts[0]) <= review.PART_LINES
    assert diff_lines(project, parts[1]) > review.PART_LINES  # one file, alone
    with pytest.raises(review.ReviewError, match=r"2 parts.*review\.py parts"):
        review.brief(project.root)
    for missing in (0, 3):
        with pytest.raises(review.ReviewError, match=f"no part {missing}"):
            review.brief(project.root, missing)
    first = review.brief(project.root, 1)
    assert first.startswith("Tree: ")
    assert "\nPart: 1 of 2\n" in first and "diff truncated" not in first
    changed = first.split("## Changed files\n\n")[1].split("\n\n")[0]
    assert changed.splitlines() == [f"- {path}" for path in parts[0]]
    diff = first.split("## Diff\n")[1]
    heads = [diff.index(f"diff --git a/{p} b/{p}") for p in parts[0]]
    assert heads == sorted(heads)
    assert all(f"+{w}_{n - 1} = {n - 1}\n" in diff for w, n in (("a", 300), ("g", 200)))
    assert "docs/reference.md" not in first
    second = review.brief(project.root, 2)
    assert "\nPart: 2 of 2\n" in second
    assert "+r_1599 = 1599\n" in second.split("## Diff\n")[1]
    assert "api/src/a.py" not in second
    refused = cli(project, "brief")
    assert refused.returncode == 1 and "review.py parts" in refused.stderr
    assert cli(project, "brief", "--part", "2").stdout == second
    # An entry of the same tree with other parts keeps none of their hand-outs.
    store = project.root / ".git/alpha/briefs.json"
    entries = json.loads(store.read_text())
    entries[-1].update(part_files={"1": ["api/src/old.py"]}, handed=[1, 2])
    store.write_text(json.dumps(entries))
    tree = second.splitlines()[0].removeprefix("Tree: ")
    review.brief(project.root, 1)
    entry = next(b for b in review.briefs(project.root) if b["tree"] == tree)
    assert entry["handed"] == [1]
    # A file after one over the budget starts the next part; only part 1
    # lists the not-code files.
    project.write("docs/zz.md", "z\n")
    project.write("examples/app.py", "x = 1\n")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "docs: Add zz")
    assert review.parts(project.root)[1:] == [["docs/reference.md"], ["docs/zz.md"]]
    assert "## Not code (not reviewed)\n\n- examples/app.py" in review.brief(
        project.root, 1
    )
    assert "Not code" not in review.brief(project.root, 3)
    # A note on this tree from an older review records none of these parts.
    head = review.tree_of(project.root, "HEAD")
    stale = {"kind": "follow-up", "branch": "feature", "base": "0" * 40}
    review.write_note(project.root, head, {**stale, "findings": []})
    status = review.parts_status(project.root)
    assert all(f"\n{k} waiting: " in status for k in (1, 2, 3))
    # A change under the budget is one part, briefed as before.
    project.git("switch", "-q", "-c", "small", "refs/remotes/origin/main")
    commit(project, "api/src/b.py", lines("b", 10))
    assert review.parts(project.root) == [["api/src/b.py"]]
    small = review.brief(project.root)
    assert "Part:" not in small and "+b_9 = 9" in small
    assert review.brief(project.root, 1) == small


def record_part(
    project: Project, tree: str, part: int | None, findings: list[dict[str, Any]]
) -> subprocess.CompletedProcess[str]:
    body: dict[str, Any] = {"tree": tree, "findings": findings}
    if part is not None:
        body["part"] = part
    return project.run_hook(
        "review_record.py",
        {
            "hook_event_name": "SubagentStop",
            "agent_type": "principles-reviewer",
            "last_assistant_message": f"```json\n{json.dumps(body)}\n```",
        },
    )


def push_to_main(project: Project) -> subprocess.CompletedProcess[str]:
    return project.run_hook(
        "guard_bash.py",
        {"tool_name": "Bash", "tool_input": {"command": "git push origin HEAD:main"}},
    )


def test_R25_F13_a_partial_review_keeps_the_merge_blocked(project: Project) -> None:
    large_change(project)
    due = gate(project)
    assert due is not None and "2 parts" in due and "review.py parts" in due
    tree = review.brief(project.root, 1).splitlines()[0].removeprefix("Tree: ")
    review.brief(project.root, 2)
    unnamed = json.loads(record_part(project, tree, None, []).stdout)
    assert unnamed["decision"] == "block" and '"part"' in unnamed["reason"]
    assert review.read_note(project.root, tree) is None
    assert record_part(project, tree, 1, []).stdout == ""
    blocked = gate(project)
    assert blocked is not None and "Part 2 of the review of HEAD's tree" in blocked
    assert review.last_review(project.root) is None  # a partial note isn't one
    status = review.parts_status(project.root)
    assert "\n1 recorded: " in status and "\n2 waiting: " in status
    assert "all parts recorded" not in status
    assert cli(project, "parts").stdout == status
    assert project.run_tests().returncode == 0
    held = push_to_main(project)
    assert held.returncode == 2 and "Part 2 of the review" in held.stderr
    assert record_part(project, tree, 2, []).stdout == ""
    assert gate(project) is None
    assert review.parts_status(project.root).endswith("all parts recorded\n")
    passed = push_to_main(project)
    assert passed.returncode == 0, passed.stderr


def test_R28_a_visual_named_like_a_pattern_is_judged_by_its_own_diff(
    project: Project,
) -> None:
    on_a_branch(project)
    commit(project, "web/src/[id]/page.tsx", "export const id = 1;\n")
    commit(project, "web/src/i/page.tsx", 'export const blue = "#0b5fff";\n')
    text = review.brief(project.root)
    changed = text.partition("## Changed visuals (")[2].partition("\n## ")[0]
    assert "- web/src/i/page.tsx" in changed
    assert "[id]" not in changed


HEADINGS = [
    "Principles",
    "Stack rules",
    "Rules the principles cite",
    "Shortcuts added",
    "Complexity added",
    "Complexity removed",
    "Opt-outs added",
    "New names",
    "Clones added",
    "Exceptions",
    "Findings to check",
    "Accepts trailers since the review",
    "Lines the commits since changed",
    "Source changes Claude says need no test",
    "Changes Claude says need no doc update",
    "Review afresh",
    "Deleted",
    "Not code",
    "Changed visuals",
    "Changed visuals that aren't text",
    "Colors outside the palette",
    "Diff",
]


def test_R28_the_briefs_sections_keep_their_order(
    project: Project,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clones = fake_jscpd(tmp_path_factory.mktemp("clones"), "new-clone.json")
    put_first_on_path(monkeypatch, clones)
    measure_with_ruff(project)
    data = project.principles()
    data["not_code"] = ["examples"]
    cited = next(
        p
        for p in data["principles"]
        if p.get("active", True) and "reviewer" in p["checked_by"]
    )
    cited["statement"] = "Ordered output (G6)."
    project.write_principles(data)
    palette = project.write(".claude/alpha/checks/palette.py")
    palette.unlink()
    palette.symlink_to(HOOKS.parent / "checks" / "palette.py")
    project.write("docs/rules.md", "## G6 Ordered\n\nSort.\n")
    glossary = "| Term | Meaning | Avoid | Code |\n|---|---|---|---|\n"
    project.write("docs/terms.md", f"{glossary}| hole | A lack. | | `Hole` |\n")
    table = "# C\n\n## Exceptions\n\n| Path | Check | Why |\n|---|---|---|\n"
    project.write("CONTRIBUTING.md", f"{table}| `x.py` | ruff `F401` | An effect. |\n")
    project.write("api/src/a.py", complex_function("f"))
    project.write("api/src/gone.py", "x = 1\n")
    project.write("src/billing.py", total_function("invoice_total"))
    one = "def one() -> int:\n    return 1\n"
    project.write("src/orders.py", one)
    on_a_branch(project)
    commit(project, "api/src/b.py")
    reviewed(project, [{**FINDING, "file": "api/src/b.py"}])

    project.write("api/src/a.py", "def f(x: int) -> int:\n    return x\n")
    project.write("api/src/b.py", "x = 2\n")
    new = f"y = 1  # noqa: E501\nz = 1  # shortcut: small\n{complex_function('k')}"
    project.write("api/src/c.py", new)
    project.write("src/orders.py", f"{one}\n\n{total_function('order_total')}")
    (project.root / "api/src/gone.py").unlink()
    project.write("api/uv.lock", "version = 1\n")
    project.write("web/app.css", "a { color: #ff00aa }\n")
    project.write("web/logo.png", "\n")
    project.write("docs/partners/logo.svg", '<svg fill="#ff00aa"/>\n')
    project.write("examples/app.py", "x = 1\n")
    project.git("add", "-A")
    message = "feat: Change it all\n\nAccepts: F-000000 (swallowed-error) Bounded."
    project.git("commit", "-q", "-m", message)
    monkeypatch.chdir(project.root)
    waiver.waive(project.root, "wiring only", ["api/src/c.py"])
    waiver.waive(project.root, "internal only", ["api/src/c.py"], "docs")

    text = review.brief(project.root)
    titles = [line[3:] for line in text.splitlines() if line.startswith("## ")]
    assert [title.split(" (")[0] for title in titles] == HEADINGS
    assert section(text, "Review afresh") == [
        "- api/src/a.py",
        "- api/src/c.py",
        "- web/app.css",
        "- web/logo.png",
        "- docs/partners/logo.svg",
        "- src/orders.py",
        "- api/uv.lock",
    ]
    visuals = text.split("\n## Changed visuals (")[1].split("\n## Diff\n")[0]
    assert "- web/app.css:1: #ff00aa isn't in the palette" in visuals
    assert "docs/partners" not in visuals


def test_R25_each_part_lists_only_its_own_files(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    on_a_branch(project)
    commit(project, "api/src/b.py")
    reviewed(project, [{**FINDING, "file": "api/src/b.py"}])
    monkeypatch.setattr(review, "PART_LINES", 1)  # a part for each file
    project.write("api/src/b.py", "x = 2\n")
    commit(project, "web/a.css", "a { color: #ff00aa }\n")
    commit(project, "web/b.css", "b { color: #ff00aa }\n")
    accepts = "chore: Keep b\n\nAccepts: F-000000 (swallowed-error) Bounded."
    project.git("commit", "-q", "--allow-empty", "-m", accepts)
    files = ["api/src/b.py", "web/a.css", "web/b.css"]
    assert review.parts(project.root) == [[path] for path in files]
    checks, *others = [review.brief(project.root, k) for k in (1, 2, 3)]
    assert section(checks, "Review afresh") == ["(none)"]  # only a finding's file
    assert "## Changed visuals" not in checks
    for path, text in zip(files[1:], others, strict=True):
        assert section(text, "Review afresh") == [f"- {path}"]
        visuals = "Changed visuals (check each against the design language)"
        assert section(text, visuals) == [f"- {path}"]
        for heading in ("Findings to", "Accepts trailers", "Lines the commits"):
            assert f"## {heading}" in checks and f"## {heading}" not in text


def test_R28_a_lockfile_is_named_without_its_diff(project: Project) -> None:
    on_a_branch(project)
    commit(project, "api/uv.lock", "version = 1\n")
    text = review.brief(project.root)
    assert section(text, "Changed files") == ["- api/uv.lock"]
    assert text.endswith(
        "\n## Diff\n\nLockfiles changed (diff left out): api/uv.lock\n\n(no diff)\n"
    )
