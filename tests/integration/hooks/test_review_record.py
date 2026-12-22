import hashlib
import json
import subprocess
import threading
from pathlib import Path
from typing import Any

import pytest
import review

from .conftest import Project

FINDING = {
    "name": "rule2-unquoted",
    "principle": "fail-helpfully",
    "file": "api/src/x.py",
    "line": 3,
    "problem": "The except clause swallows every error.",
    "fix": "Catch the specific error and say how to fix it.",
}


def setup(project: Project) -> str:
    """A branch with one change off main, briefed: returns the brief's tree."""
    project.write("api/pyproject.toml", "[project]\n")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "chore: Base")
    project.git("update-ref", "refs/remotes/origin/main", "HEAD")
    project.write("api/src/x.py", "x = 1\n")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "feat: Add x")
    return review.brief(project.root).splitlines()[0].removeprefix("Tree: ")


def note(project: Project, tree: str) -> dict[str, Any] | None:
    return review.read_note(project.root, tree)


def report(tree: str, findings: list[dict[str, Any]]) -> str:
    body = json.dumps({"tree": tree, "findings": findings})
    return f"Reviewed the changes.\n\n```json\n{body}\n```"


def record(
    project: Project,
    message: str,
    agent_type: str = "principles-reviewer",
    transcript: list[dict[str, Any]] | None = None,
):
    payload: dict[str, Any] = {
        "hook_event_name": "SubagentStop",
        "agent_id": "r1",
        "agent_type": agent_type,
        "stop_hook_active": False,
        "last_assistant_message": message,
    }
    if transcript is not None:
        path = project.root / ".claude/alpha/state/agent-r1.jsonl"
        path.write_text("".join(json.dumps(e) + "\n" for e in transcript))
        payload["agent_transcript_path"] = str(path)
    return project.run_hook("review_record.py", payload)


def asked(text: str) -> dict[str, Any]:
    return {"type": "user", "message": {"role": "user", "content": text}}


def said(*blocks: dict[str, Any]) -> dict[str, Any]:
    return {"type": "assistant", "message": {"role": "assistant", "content": blocks}}


def handed_back(text: str) -> dict[str, Any]:
    call = {"type": "tool_use", "name": "SubagentHandback", "input": {"message": text}}
    return said(call)


def finding_id(f: dict[str, Any]) -> str:
    key = f"{f['principle']}|{f['file']}|{f['problem']}"
    return "F-" + hashlib.sha1(key.encode()).hexdigest()[:6]


def test_R26_a_review_is_a_note_on_its_tree(project: Project) -> None:
    tree = setup(project)
    assert record(project, report(tree, [FINDING])).stdout == ""
    recorded = note(project, tree)
    assert recorded is not None
    assert recorded["kind"] == "review"
    assert recorded["findings"] == [
        {"id": finding_id(FINDING), **FINDING, "status": "open"}
    ]
    shown = project.git("notes", "--ref=alpha-review", "show", tree).stdout
    assert json.loads(shown) == recorded


def test_R36_a_finding_needs_a_name(project: Project) -> None:
    tree = setup(project)
    unnamed = {k: v for k, v in FINDING.items() if k != "name"}
    named = {**FINDING, "problem": "Rule 2 says where a bare word ends."}
    for bad in (
        unnamed,
        *({**named, "name": n} for n in ("Bad Name", "unquoted", "a-b-c-d", "", 2)),
    ):
        out = json.loads(record(project, report(tree, [named, bad])).stdout)
        assert out["decision"] == "block"
        assert "findings[1]" in out["reason"]
        assert "two or three kebab-case words" in out["reason"]
        assert note(project, tree) is None
    assert record(project, report(tree, [named])).stdout == ""
    label = f"{finding_id(named)} (rule2-unquoted)"
    blocked = review.gate(project.root, project.principles())
    assert blocked is not None and f"open review findings ({label})" in blocked


def test_R36_a_renamed_finding_keeps_its_id(project: Project) -> None:
    """The id is the problem's, so two names never make two findings of it, and
    the reviewer may copy a finding's id from the brief with its name."""
    tree = setup(project)
    other = {**FINDING, "name": "bare-word-end"}
    assert record(project, report(tree, [other])).stdout == ""
    label = f"{finding_id(FINDING)} (bare-word-end)"
    project.write("api/src/x.py", "x = 2\n")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "fix: Change x")
    text = review.brief(project.root)
    assert f"- {label} fail-helpfully api/src/x.py:3: " in text
    fix_tree = text.splitlines()[0].removeprefix("Tree: ")
    checked = [{"id": label, "status": "fixed"}]
    body = json.dumps({"tree": fix_tree, "checked": checked, "findings": []})
    assert record(project, f"```json\n{body}\n```").stdout == ""
    recorded = note(project, fix_tree)
    assert recorded is not None
    assert [(f["name"], f["status"]) for f in recorded["findings"]] == [
        ("bare-word-end", "fixed")
    ]


def test_R24_a_checked_id_is_read_or_sent_back(project: Project) -> None:
    tree = setup(project)
    assert record(project, report(tree, [FINDING])).stdout == ""
    project.write("api/src/x.py", "x = 2\n")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "fix: Change x")
    fix_tree = review.brief(project.root).splitlines()[0].removeprefix("Tree: ")

    def checked(id_: str) -> str:
        entry = {"id": id_, "status": "fixed"}
        body = json.dumps({"tree": fix_tree, "checked": [entry], "findings": []})
        return record(project, f"```json\n{body}\n```").stdout

    for unlisted in ("F-000000", "rule2-unquoted", finding_id(FINDING) + "0"):
        out = json.loads(checked(unlisted))
        assert out["decision"] == "block"
        assert f"checked[0]'s id {unlisted!r}" in out["reason"]
        assert note(project, fix_tree) is None
    assert checked(f"{finding_id(FINDING)}(rule2-unquoted)") == ""
    recorded = note(project, fix_tree)
    assert recorded is not None
    assert [f["status"] for f in recorded["findings"]] == ["fixed"]


def test_an_incomplete_finding_is_sent_back_naming_its_fields(
    project: Project,
) -> None:
    tree = setup(project)
    bad = {**FINDING, "problem": " ", "line": "3"}
    del bad["name"]
    out = json.loads(record(project, report(tree, [bad])).stdout)
    assert out["reason"].startswith(
        "findings[0] has fields missing or wrong: name, problem, line. "
    )


def test_R36_two_findings_may_share_a_name(project: Project) -> None:
    """Reviewers of two parts can't see each other's names; the ids differ."""
    tree = setup(project)
    twin = {**FINDING, "problem": "Another place, the same rule."}
    assert record(project, report(tree, [FINDING, twin])).stdout == ""
    blocked = review.gate(project.root, project.principles())
    assert blocked is not None
    for f in (FINDING, twin):
        assert f"{finding_id(f)} (rule2-unquoted)" in blocked


def test_R26_a_worktree_review_records_from_the_main_checkout(
    project: Project, tmp_path: Path
) -> None:
    setup(project)
    linked = tmp_path / "linked"
    project.git("worktree", "add", "-q", "-b", "topic", str(linked))
    (linked / "api/src/z.py").write_text("z = 1\n")
    subprocess.run(["git", "add", "-A"], cwd=linked, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "feat: Add z"], cwd=linked, check=True)
    tree = review.brief(linked).splitlines()[0].removeprefix("Tree: ")
    assert record(project, report(tree, [])).stdout == ""  # hook in main checkout
    assert note(project, tree) is not None
    assert review.read_note(linked, tree) is not None


def test_a_tree_no_brief_handed_out_is_refused(project: Project) -> None:
    setup(project)
    other = project.git("rev-parse", "HEAD~1^{tree}").stdout.strip()
    out = json.loads(record(project, report(other, [])).stdout)
    assert out["decision"] == "block"
    assert "isn't a tree a brief handed out" in out["reason"]


@pytest.mark.parametrize(
    "message",
    [
        "Looks fine to me.",
        "```json\n{not json}\n```",
        report("0" * 40, []),
        report("abc", []),
        "```json\n"
        + json.dumps({"tree": "TREE", "findings": [{"principle": "x"}]})
        + "\n```",
        "```json\n"
        + json.dumps({"tree": "TREE", "findings": [{**FINDING, "line": "3"}]})
        + "\n```",
    ],
)
def test_malformed_reports_send_the_reviewer_back(
    project: Project, message: str
) -> None:
    tree = setup(project)
    proc = record(project, message.replace("TREE", tree))
    out = json.loads(proc.stdout)
    assert out["decision"] == "block"
    assert "End your report with one fenced json block" in out["reason"]
    assert "review.py brief" in out["reason"]
    assert note(project, tree) is None


def test_other_agents_are_ignored(project: Project) -> None:
    tree = setup(project)
    proc = record(project, report(tree, []), agent_type="general-purpose")
    assert proc.stdout == ""
    assert note(project, tree) is None


def test_last_json_block_wins(project: Project) -> None:
    tree = setup(project)
    message = 'Example:\n```json\n{"tree": "x"}\n```\n' + report(tree, [])
    assert record(project, message).stdout == ""
    assert note(project, tree) is not None


def test_a_report_handed_back_is_recorded(project: Project) -> None:
    tree = setup(project)
    transcript = [
        asked("Review the branch."),
        said({"type": "text", "text": "Reading the brief."}),
        {"type": "user", "isMeta": True, "message": {"content": "Hand back now."}},
        handed_back(report(tree, [FINDING])),
    ]
    assert record(project, "", transcript=transcript).stdout == ""
    recorded = note(project, tree)
    assert recorded is not None
    assert [f["id"] for f in recorded["findings"]] == [finding_id(FINDING)]


def test_a_report_from_an_earlier_request_is_not_this_one(project: Project) -> None:
    tree = setup(project)
    transcript = [
        asked("Review the branch."),
        handed_back(report(tree, [])),
        asked("Review it again after the fix."),
        said({"type": "text", "text": "Done."}),
    ]
    out = json.loads(record(project, "Done.", transcript=transcript).stdout)
    assert out["decision"] == "block"
    assert "no json block" in out["reason"]


def stopped(project: Project, transcript: Path):
    return project.run_hook(
        "review_record.py",
        {
            "hook_event_name": "SubagentStop",
            "agent_type": "principles-reviewer",
            "agent_transcript_path": str(transcript),
        },
    )


def test_a_transcript_mid_write_still_gives_the_report(project: Project) -> None:
    tree = setup(project)
    path = project.root / ".claude/alpha/state/agent-r1.jsonl"
    lines = [asked("Review the branch."), handed_back(report(tree, []))]
    cut = '{"type": "assistant", "message": {"content": "caf\u00e9'.encode()[:-1]
    path.write_bytes("".join(json.dumps(e) + "\n" for e in lines).encode() + cut)
    assert stopped(project, path).stdout == ""
    assert note(project, tree) is not None


def test_a_hand_back_written_after_the_hook_starts_is_found(project: Project) -> None:
    tree = setup(project)
    path = project.root / ".claude/alpha/state/agent-r1.jsonl"
    path.write_text(json.dumps(asked("Review the branch.")) + "\n")
    late = json.dumps(handed_back(report(tree, []))) + "\n"

    def append() -> None:
        with path.open("a") as f:
            f.write(late)

    timer = threading.Timer(0.3, append)
    timer.start()
    proc = stopped(project, path)
    timer.join()
    assert proc.stdout == ""
    assert note(project, tree) is not None


def twelve_parts(project: Project) -> str:
    """A branch of 12 files of 800 lines each, every one a part alone, with
    all 12 briefs handed out: returns the tree."""
    setup(project)
    for k in range(1, 13):
        body = "".join(f"m{k}_{i} = {i}\n" for i in range(800))
        project.write(f"api/src/m{k:02}.py", body)
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "feat: Add twelve modules")
    assert len(review.parts(project.root)) == 12
    briefs = [review.brief(project.root, k) for k in range(1, 13)]
    return briefs[-1].splitlines()[0].removeprefix("Tree: ")


def part_report(tree: str, part: int, findings: list[dict[str, Any]]) -> str:
    body = json.dumps({"tree": tree, "part": part, "findings": findings})
    return f"```json\n{body}\n```"


def test_R25_F13_every_part_of_a_big_review_records(project: Project) -> None:
    tree = twelve_parts(project)
    older = {**FINDING, "file": "api/src/m03.py", "id": "F-000003", "part": 3}
    review.write_note(  # a partial note an older review of this tree left
        project.root,
        tree,
        {"kind": "review", "base": "0" * 40, "parts": 12, "recorded_parts": [3]}
        | {"findings": [{**older, "status": "open"}]},
    )
    first = {**FINDING, "file": "api/src/m01.py", "problem": "Part 1's problem."}
    assert record(project, part_report(tree, 1, [first])).stdout == ""
    recorded = note(project, tree)
    assert recorded is not None
    assert recorded["parts"] == 12 and recorded["recorded_parts"] == [1]
    assert [f["part"] for f in recorded["findings"]] == [1]
    stray = json.loads(record(project, part_report(tree, 13, [])).stdout)
    assert stray["decision"] == "block"
    assert "13" in stray["reason"] and "1, 2, 3" in stray["reason"]
    # A rerun of part 2's reviewer: its second report replaces the first.
    old = {**FINDING, "file": "api/src/m02.py", "problem": "The first report's."}
    new = {**FINDING, "file": "api/src/m02.py", "problem": "The second report's."}
    assert record(project, part_report(tree, 2, [old])).stdout == ""
    assert record(project, part_report(tree, 2, [new])).stdout == ""
    recorded = note(project, tree)
    assert recorded is not None and recorded["recorded_parts"] == [1, 2]
    assert [(f["part"], f["problem"]) for f in recorded["findings"]] == [
        (1, "Part 1's problem."),
        (2, "The second report's."),
    ]


def module(k: int) -> dict[str, Any]:
    return {**FINDING, "file": f"api/src/m{k:02}.py", "problem": f"m{k} problem."}


def test_F13_a_follow_up_review_in_parts_judges_each_part(project: Project) -> None:
    """A review in 12 parts, a finding on each module; a fix rewrites m01
    and m07, so the follow-up review has 2 parts of 6 findings each."""
    tree = twelve_parts(project)
    for k in range(1, 13):
        assert record(project, part_report(tree, k, [module(k)])).stdout == ""
    for k in (1, 7):
        project.write(
            f"api/src/m{k:02}.py", "".join(f"f_{i} = {i}\n" for i in range(400))
        )
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "fix: Rewrite m01 and m07")
    assert len(review.parts(project.root)) == 2
    texts = [review.brief(project.root, k) for k in (1, 2)]
    fix_tree = texts[0].splitlines()[0].removeprefix("Tree: ")
    for text, ks, rewritten in zip(
        texts, (range(1, 7), range(7, 13)), ("m01", "m07"), strict=True
    ):
        assert "Kind: follow-up" in text
        lines = text.split("## Lines the commits since changed\n\n")[1]
        assert lines.split("\n\n")[0] == f"api/src/{rewritten}.py: 1-400"
        listed = text.split("## Findings to check")[1].split("\n\n")[1]
        assert listed.splitlines() == [
            f"- {finding_id(module(k))} (rule2-unquoted) fail-helpfully "
            f"api/src/m{k:02}.py:3: m{k} problem."
            for k in ks
        ]
    every = [{"id": finding_id(module(k)), "status": "fixed"} for k in range(1, 13)]
    body = {"tree": fix_tree, "part": 1, "checked": every, "findings": []}
    assert record(project, f"```json\n{json.dumps(body)}\n```").stdout == ""
    recorded = note(project, fix_tree)
    assert recorded is not None
    assert [f["file"] for f in recorded["findings"]] == [
        f"api/src/m{k:02}.py" for k in range(1, 7)
    ]
    m07 = [{"id": finding_id(module(7)), "status": "fixed"}]
    body = {"tree": fix_tree, "part": 2, "checked": m07, "findings": []}
    assert record(project, f"```json\n{json.dumps(body)}\n```").stdout == ""
    recorded = note(project, fix_tree)
    assert recorded is not None
    assert [(f["file"][-6:-3], f["status"]) for f in recorded["findings"]] == [
        *((f"m{k:02}", "fixed") for k in range(1, 8)),
        *((f"m{k:02}", "open") for k in range(8, 13)),
    ]


def test_R24_F14_a_follow_up_review_files_findings_on_changed_lines(
    project: Project,
) -> None:
    """F-1 on CONTRIBUTING.md and F-2 on a file the fix deletes; the fix
    rewrites lines 7, 8 and 10 of CONTRIBUTING.md (Review Focus 5)."""
    rules = [f"Rule {i}." for i in range(1, 11)]
    project.write("README.md", "# Base\n")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "chore: Base")
    project.git("update-ref", "refs/remotes/origin/main", "HEAD")
    project.write("CONTRIBUTING.md", "".join(f"{rule}\n" for rule in rules))
    project.write("docs/old.md", "Old.\n")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "docs: Add the rules")
    tree = review.brief(project.root).splitlines()[0].removeprefix("Tree: ")
    f1 = {**FINDING, "file": "CONTRIBUTING.md", "line": 3, "problem": "Stale."}
    f2 = {**FINDING, "file": "docs/old.md", "line": 1, "problem": "Wrong."}
    assert record(project, report(tree, [f1, f2])).stdout == ""
    for k in (7, 8, 10):
        rules[k - 1] = f"Rule {k}, rewritten."
    project.write("CONTRIBUTING.md", "".join(f"{rule}\n" for rule in rules))
    project.git("rm", "-q", "docs/old.md")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "fix: Rewrite rules 7, 8 and 10")

    text = review.brief(project.root)
    fix_tree = text.splitlines()[0].removeprefix("Tree: ")
    assert "Kind: follow-up" in text
    assert "## Lines the commits since changed\n\nCONTRIBUTING.md: 7-8, 10\n" in text
    brief = next(b for b in review.briefs(project.root) if b["tree"] == fix_tree)
    assert brief["changed_lines"] == {"CONTRIBUTING.md": [[7, 8], [10, 10]]}

    def filed(file: str, line: int) -> dict[str, Any]:
        return {**FINDING, "file": file, "line": line, "problem": f"At {line}."}

    for file, line in (
        ("CONTRIBUTING.md", 2),
        ("CONTRIBUTING.md", 9),
        ("README.md", 1),
    ):
        out = json.loads(record(project, report(fix_tree, [filed(file, line)])).stdout)
        assert out["decision"] == "block"
        assert f"{file}:{line}" in out["reason"]
        assert "CONTRIBUTING.md: 7-8, 10" in out["reason"]
    on_changed = [filed("CONTRIBUTING.md", line) for line in (7, 8, 10)]
    assert record(project, report(fix_tree, on_changed)).stdout == ""
    recorded = note(project, fix_tree)
    assert recorded is not None
    assert [(f["file"], f["line"], f["status"]) for f in recorded["findings"]] == [
        ("CONTRIBUTING.md", 3, "open"),
        ("docs/old.md", 1, "open"),
        ("CONTRIBUTING.md", 7, "open"),
        ("CONTRIBUTING.md", 8, "open"),
        ("CONTRIBUTING.md", 10, "open"),
    ]
    # An entry an older kit's brief wrote has no changed_lines: the follow-up
    # review files only on the files it reviews afresh, as it did then.
    path = project.root / ".git/alpha/briefs.json"
    entries = json.loads(path.read_text())
    for entry in entries:
        entry.pop("changed_lines", None)
    path.write_text(json.dumps(entries))
    out = json.loads(
        record(project, report(fix_tree, [filed("CONTRIBUTING.md", 7)])).stdout
    )
    assert out["decision"] == "block"
    assert "CONTRIBUTING.md:7" in out["reason"]
