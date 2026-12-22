import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest

from .conftest import Project

RECORD = ".claude/alpha/state/consistency.json"
SPEC = "docs/alpha/specification.md"
GUIDE = "docs/our guide.md"
FINDING: dict[str, Any] = {
    "name": "link-lifetime",
    "quotes": [
        {"file": SPEC, "text": "A link lasts seven days."},
        {"file": GUIDE, "text": "Links never expire."},
    ],
    "problem": "The specification ends a link after a week, the guide never.",
}
OTHER: dict[str, Any] = {
    **FINDING,
    "name": "guest-upload",
    "quotes": [
        {"file": SPEC, "text": "Only members upload."},
        {"file": SPEC, "text": "A guest may upload one file."},
    ],
}


@pytest.fixture
def docs(project: Project) -> Project:
    project.write(
        SPEC,
        "# Spec\n\nA link lasts\n  seven days. Only members upload.\n\n"
        "A guest may upload one file.\n",
    )
    project.write(GUIDE, "# Guide\n\nLinks never expire.\n")
    commit(project)
    return project


def commit(project: Project) -> None:
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "docs: Say how links work")


def tree(project: Project) -> str:
    return project.git("rev-parse", "HEAD^{tree}").stdout.strip()


def stop(project: Project, agent: str | None, message: str, **more: Any) -> str:
    """The hook's output when `agent` ends with `message`."""
    payload = {
        "hook_event_name": "SubagentStop",
        "agent_id": agent,
        "agent_type": "consistency-reviewer",
        "stop_hook_active": False,
        "last_assistant_message": message,
        **more,
    }
    proc = project.run_hook("consistency_record.py", payload)
    assert (proc.returncode, proc.stderr) == (0, "")
    return proc.stdout


def report(project: Project, agent: str | None, **fields: Any) -> str:
    body = json.dumps({"tree": tree(project), **fields})
    return stop(project, agent, f"Read the docs.\n\n```json\n{body}\n```")


def found(project: Project, agent: str | None, *findings: dict[str, Any]) -> str:
    return report(project, agent, findings=list(findings))


def judged(project: Project, agent: str | None, **verdicts: str) -> str:
    entries = [
        {"name": name.replace("_", "-"), "verdict": verdict}
        for name, verdict in verdicts.items()
    ]
    return report(project, agent, verdicts=entries)


def record(project: Project) -> dict[str, Any] | None:
    path = project.root / RECORD
    return json.loads(path.read_text()) if path.is_file() else None


def sent_back(output: str) -> str:
    said = json.loads(output)
    assert said["decision"] == "block"
    assert "End your report with one fenced json block" in said["reason"]
    return said["reason"]


def refused(output: str) -> str:
    said = json.loads(output)
    assert list(said) == ["systemMessage"]
    return said["systemMessage"]


def quoting(file: str, text: str) -> dict[str, Any]:
    return {**FINDING, "quotes": [FINDING["quotes"][0], {"file": file, "text": text}]}


@pytest.mark.parametrize(
    ("file", "text"),
    [
        (GUIDE, "Links expire."),
        ("docs/gone.md", "Links never expire."),
        ("../outside.md", "Links never expire."),
        ("/etc/hosts", "local host"),
        ("docs/\0guide.md", "Links never expire."),
        (GUIDE, "inks never expire."),
        (GUIDE, "Links never expir"),
        ("docs", "our guide.md"),
        ("docs/linked.md", "Links never expire."),
    ],
)
def test_R30_a_quote_not_in_its_file_is_refused(
    docs: Project, file: str, text: str
) -> None:
    (docs.root.parent / "outside.md").write_text("Links never expire.\n")
    (docs.root / "docs/linked.md").symlink_to(docs.root.parent / "outside.md")
    commit(docs)
    reason = sent_back(found(docs, "a1", quoting(file, text)))
    assert f"{text!r} isn't in {file!r}" in reason
    assert record(docs) is None


def test_R30_a_quote_may_wrap(docs: Project) -> None:
    wrapped = quoting(GUIDE, "Links never\n  expire.")
    assert found(docs, "a1", wrapped) == ""
    kept = record(docs)
    assert kept is not None
    assert [f["name"] for f in kept["waiting"]] == ["link-lifetime"]


def test_R30_a_finding_needs_a_second_agents_yes(docs: Project) -> None:
    assert found(docs, "a1", FINDING) == ""
    assert record(docs) == {
        "tree": tree(docs),
        "findings": [],
        "waiting": [{**FINDING, "found_by": "a1"}],
    }


@pytest.mark.parametrize("agent", ["a1", "", None])
def test_R30_the_same_agent_cant_confirm_itself(
    docs: Project, agent: str | None
) -> None:
    assert found(docs, "a1", FINDING) == ""
    before = record(docs)
    assert "another" in refused(judged(docs, agent, link_lifetime="confirmed"))
    assert record(docs) == before


def test_R30_a_confirmed_finding_is_recorded(docs: Project) -> None:
    assert found(docs, "a1", FINDING) == ""
    assert judged(docs, "a2", link_lifetime="confirmed") == ""
    assert record(docs) == {
        "tree": tree(docs),
        "findings": [{**FINDING, "found_by": "a1", "confirmed_by": "a2"}],
        "waiting": [],
    }


def test_R30_a_rejected_finding_is_dropped(docs: Project) -> None:
    assert found(docs, "a1", FINDING, OTHER) == ""
    assert judged(docs, "a2", link_lifetime="rejected", guest_upload="confirmed") == ""
    kept = record(docs)
    assert kept is not None and kept["waiting"] == []
    assert [f["name"] for f in kept["findings"]] == ["guest-upload"]


def test_R30_a_changed_tree_voids_the_record(docs: Project) -> None:
    assert found(docs, "a1", FINDING) == ""
    assert judged(docs, "a2", link_lifetime="confirmed") == ""
    assert found(docs, "a1", OTHER) == ""
    docs.write("docs/other.md", "New.\n")
    commit(docs)
    said = refused(judged(docs, "a2", guest_upload="confirmed"))
    assert "changed since" in said and "a first review" in said
    assert found(docs, "a3", OTHER) == ""
    kept = record(docs)
    assert kept is not None and kept["tree"] == tree(docs)
    assert kept["findings"] == []
    assert [f["name"] for f in kept["waiting"]] == ["guest-upload"]


def test_R30_an_uncommitted_edit_leaves_the_judged_text(docs: Project) -> None:
    assert found(docs, "a1", FINDING) == ""
    docs.write(GUIDE, "# Guide\n\nLinks last a week.\n")
    assert judged(docs, "a2", link_lifetime="confirmed") == ""
    assert "Links last a week." in sent_back(
        found(docs, "a3", {**quoting(GUIDE, "Links last a week."), "name": "a-b"})
    )


def test_R30_a_review_with_no_findings_records_its_tree(docs: Project) -> None:
    assert found(docs, "a1") == ""
    assert record(docs) == {"tree": tree(docs), "findings": [], "waiting": []}
    assert "no finding waits" in refused(judged(docs, "a2", link_lifetime="confirmed"))


def test_R30_two_confirming_runs_at_once_settle_it_once(docs: Project) -> None:
    assert found(docs, "a1", FINDING) == ""

    def confirm(agent: str) -> str:
        return judged(docs, agent, link_lifetime="confirmed")

    with ThreadPoolExecutor(2) as pool:
        outputs = list(pool.map(confirm, ("a2", "a3")))
    assert outputs.count("") == 1
    assert "no finding waits" in refused("".join(outputs))
    kept = record(docs)
    assert kept is not None
    [finding] = kept["findings"]
    assert finding["confirmed_by"] == ("a2", "a3")[outputs.index("")]


def test_R30_a_later_review_of_the_tree_keeps_what_was_confirmed(
    docs: Project,
) -> None:
    assert found(docs, "a1", FINDING) == ""
    assert judged(docs, "a2", link_lifetime="confirmed") == ""
    assert "'link-lifetime' is recorded already" in sent_back(
        found(docs, "a3", FINDING)
    )
    assert found(docs, "a3", OTHER) == ""
    assert judged(docs, "a4", guest_upload="confirmed") == ""
    kept = record(docs)
    assert kept is not None
    assert [f["name"] for f in kept["findings"]] == ["link-lifetime", "guest-upload"]


@pytest.mark.parametrize(
    ("fields", "problem"),
    [
        ({}, '"findings" or "verdicts"'),
        ({"findings": [], "verdicts": []}, '"findings" or "verdicts"'),
        ({"findings": {}}, '"findings" must be a list'),
        ({"findings": ["x"]}, "findings[0] must be an object"),
        ({"findings": [{**FINDING, "name": "Links"}]}, "kebab-case"),
        ({"findings": [{**FINDING, "problem": " "}]}, "problem"),
        ({"findings": [{**FINDING, "quotes": FINDING["quotes"][:1]}]}, "two quotes"),
        ({"findings": [{**FINDING, "quotes": ["a", "b"]}]}, "two quotes"),
        ({"findings": [quoting(GUIDE, " ")]}, "two quotes"),
        ({"findings": [quoting(GUIDE, "Links")]}, "two words"),
        ({"findings": [quoting(SPEC, "A link lasts  seven days.")]}, "same passage"),
        ({"findings": [FINDING, FINDING]}, "twice"),
        ({"findings": [], "tree": "0" * 40}, "isn't the tree of HEAD"),
        ({"findings": [], "tree": None}, "isn't the tree of HEAD"),
    ],
)
def test_R30_a_report_it_cant_use_is_sent_back(
    docs: Project, fields: dict[str, Any], problem: str
) -> None:
    assert problem in sent_back(report(docs, "a1", **fields))
    assert record(docs) is None


@pytest.mark.parametrize(
    ("verdicts", "problem"),
    [
        ([], "link-lifetime"),
        ([{"name": "link-life", "verdict": "confirmed"}], "'link-life'"),
        ([{"name": "link-lifetime", "verdict": "yes"}], "confirmed"),
        (["link-lifetime"], "confirmed"),
        (
            [
                {"name": "link-lifetime", "verdict": "confirmed"},
                {"name": "link-lifetime", "verdict": "rejected"},
            ],
            "judged twice",
        ),
    ],
)
def test_R30_each_waiting_finding_needs_a_verdict(
    docs: Project, verdicts: list[Any], problem: str
) -> None:
    assert found(docs, "a1", FINDING) == ""
    before = record(docs)
    assert problem in sent_back(report(docs, "a2", verdicts=verdicts))
    assert record(docs) == before


def test_R30_a_report_is_sent_back_three_times_at_most(docs: Project) -> None:
    for _ in range(3):
        assert "no json block" in sent_back(stop(docs, "a1", "All good."))
    said = refused(stop(docs, "a1", "All good."))
    assert "no json block" in said and "fresh" in said
    for _ in range(2):
        for _ in range(3):
            assert "no json block" in sent_back(stop(docs, "a2", "All good."))
        assert found(docs, "a2", FINDING) == ""


def test_R30_a_quote_may_hold_a_code_fence(docs: Project) -> None:
    docs.write(GUIDE, "# Guide\n\n```sh\nlink keep\n```\n\nLinks never expire.\n")
    commit(docs)
    fenced = quoting(GUIDE, "```sh\nlink keep\n```")
    assert found(docs, "a1", {**fenced, "problem": "It says ```link keep```."}) == ""


def test_R30_a_quote_needs_no_spaces_between_its_words(docs: Project) -> None:
    docs.write(GUIDE, "リンクは期限切れになりません。\n")
    commit(docs)
    assert found(docs, "a1", quoting(GUIDE, "期限切れになりません")) == ""


def test_R30_a_report_handed_back_is_recorded(docs: Project) -> None:
    text = json.dumps({"tree": tree(docs), "findings": [FINDING]})
    call = {
        "type": "tool_use",
        "name": "SubagentHandback",
        "input": {"message": f"```json\n{text}\n```"},
    }
    path = docs.write(
        ".claude/alpha/state/transcript.jsonl",
        json.dumps({"type": "user", "message": {"content": "Review."}})
        + "\n"
        + json.dumps({"type": "assistant", "message": {"content": [call]}})
        + "\n",
    )
    assert stop(docs, "a1", "", agent_transcript_path=str(path)) == ""
    kept = record(docs)
    assert kept is not None and len(kept["waiting"]) == 1


def test_R30_other_agents_are_ignored(docs: Project) -> None:
    assert stop(docs, "a1", "Done.", agent_type="principles-reviewer") == ""
    assert record(docs) is None


def test_R30_a_damaged_record_is_replaced(docs: Project) -> None:
    damaged: list[Any] = [
        [],
        {"tree": 1},
        {"findings": [], "waiting": []},
        {"tree": tree(docs), "findings": ["x"], "waiting": []},
        {"tree": tree(docs), "findings": [], "waiting": [1]},
        {"tree": tree(docs), "findings": [{"file": SPEC}], "waiting": []},
    ]
    for text in ("{", *map(json.dumps, damaged)):
        docs.write(RECORD, text)
        assert found(docs, "a1", FINDING) == ""
        kept = record(docs)
        assert kept is not None and len(kept["waiting"]) == 1
