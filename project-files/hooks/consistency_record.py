"""Records what the consistency reviewer found in the project's documents, in
.claude/alpha/state/consistency.json (alpha's spec, R30 (consistency-review)):
`tree`, the committed tree the documents were read at; `findings`, each
confirmed by a second agent; `waiting`, those no second agent has judged."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, NoReturn, cast

sys.path.insert(0, str(Path(__file__).parent))
import _common

AGENT = "consistency-reviewer"
RECORD = "consistency.json"
CONTRACT = (
    'End your report with one fenced json block: {"tree": …, "findings": '
    '[{"name", "quotes": [{"file", "text"}, {"file", "text"}], "problem"}]} for '
    'a first review, "findings": [] when nothing contradicts, or {"tree": …, '
    '"verdicts": [{"name", "verdict"}]} when you judge the waiting findings of '
    '.claude/alpha/state/consistency.json, one verdict each, "confirmed" or '
    "\"rejected\". The tree is what `git rev-parse 'HEAD^{tree}'` prints; a name "
    "is two or three kebab-case words; a file is a path from the project root and "
    "its text a passage copied from it word for word."
)
SENT_BACK_AT_MOST = 3


class RefusedError(Exception):
    """A report nothing can be recorded from, however it is written."""


def _git(root: Path, *args: str) -> str | None:
    try:
        done = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            timeout=_common.GIT_TIMEOUT,
            check=False,
        )
    # ValueError: a path from the report no command can take, one with a NUL.
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def _objects(value: object, where: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise _common.ReportError(f'"{where}" must be a list.')
    for i, item in enumerate(cast("list[object]", value)):
        if not isinstance(item, dict):
            raise _common.ReportError(f"{where}[{i}] must be an object.")
    return cast("list[dict[str, Any]]", value)


def _unwrapped(text: str) -> str:
    return " ".join(text.split())


def _holds(held: str, quote: str) -> bool:
    """Whether the text holds the quote, whatever its line breaks, as whole
    words: `\\b` only at an ASCII end, since not every script spaces its words."""
    words = _unwrapped(quote)
    start, end = (
        r"\b" if re.match(r"\w", c, re.A) else "" for c in (words[0], words[-1])
    )
    pattern = f"{start}{re.escape(words)}{end}"
    return re.search(pattern, _unwrapped(held), re.A) is not None


def _quotes(root: Path, tree: str, raw: object, where: str) -> list[dict[str, str]]:
    """The finding's two quotes, each found in its file as `tree` holds it."""
    listed = cast("list[Any]", raw) if isinstance(raw, list) else []
    quotes = [
        {"file": q["file"], "text": q["text"]}
        for q in (cast("dict[str, Any]", q) for q in listed if isinstance(q, dict))
        if all(isinstance(q.get(k), str) and q[k].strip() for k in ("file", "text"))
    ]
    if len(quotes) != 2 or len(listed) != 2:
        raise _common.ReportError(
            f"{where} needs two quotes, each with a file and its text."
        )
    for q in quotes:
        if q["text"].isascii() and len(re.findall(r"\w+", q["text"])) < 2:
            raise _common.ReportError(
                f"{where}: the quote {q['text']!r} needs at least two words."
            )
        held = _git(root, "cat-file", "blob", f"{tree}:{q['file']}")
        if held is None or not _holds(held, q["text"]):
            raise _common.ReportError(
                f"{where}: the quote {q['text']!r} isn't in {q['file']!r} as HEAD "
                "holds it. Copy it word for word from `git show HEAD:<file>`, "
                "within one paragraph, or leave the finding out."
            )
    first, second = ((q["file"], _unwrapped(q["text"])) for q in quotes)
    if first == second:
        raise _common.ReportError(f"{where} quotes the same passage twice.")
    return quotes


def _findings(root: Path, tree: str, raw: object) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for i, f in enumerate(_objects(raw, "findings")):
        where, name, problem = f"findings[{i}]", f.get("name"), f.get("problem")
        if not isinstance(name, str) or not re.fullmatch(_common.ITEM_NAME, name):
            raise _common.ReportError(
                f"{where}'s name {name!r} isn't two or three kebab-case words."
            )
        if any(other["name"] == name for other in found):
            raise _common.ReportError(f"{where}: the name {name!r} is used twice.")
        if not isinstance(problem, str) or not problem.strip():
            raise _common.ReportError(f"{where} needs a problem: what contradicts.")
        quotes = _quotes(root, tree, f.get("quotes"), where)
        found.append({"name": name, "quotes": quotes, "problem": problem})
    return found


def _verdicts(raw: object, waiting: list[str]) -> dict[str, str]:
    given: dict[str, str] = {}
    for i, v in enumerate(_objects(raw, "verdicts")):
        name, verdict = v.get("name"), v.get("verdict")
        if name not in waiting:
            raise _common.ReportError(
                f"verdicts[{i}]'s name {name!r} is no waiting finding's: judge "
                f"{', '.join(waiting)}."
            )
        if verdict not in ("confirmed", "rejected"):
            raise _common.ReportError(
                f'verdicts[{i}] must be "confirmed" or "rejected".'
            )
        if name in given:
            raise _common.ReportError(f"verdicts[{i}]: {name!r} is judged twice.")
        given[name] = verdict
    missing = [name for name in waiting if name not in given]
    if missing:
        raise _common.ReportError(f"No verdict on {', '.join(missing)}.")
    return given


def _read(path: Path) -> dict[str, Any]:
    """The record; an empty one, of no tree, when there is none to read."""
    try:
        data: object = json.loads(path.read_text())
    except (OSError, ValueError):
        data = None
    record = cast("dict[str, Any]", data) if isinstance(data, dict) else {}
    listed = [record.get("findings"), record.get("waiting")]
    if isinstance(record.get("tree"), str) and all(
        isinstance(found, list)
        and all(
            isinstance(f, dict) and "name" in f for f in cast("list[object]", found)
        )
        for found in listed
    ):
        return record
    return {"tree": "", "findings": [], "waiting": []}


def _reviewed(
    root: Path, tree: str, agent: str, raw: object, old: dict[str, Any]
) -> dict[str, Any]:
    """The record after a first review: its findings wait for a second agent.
    What was confirmed at this same tree stays."""
    confirmed: list[dict[str, Any]] = old["findings"] if old["tree"] == tree else []
    found = _findings(root, tree, raw)
    known = {f["name"] for f in confirmed}
    for f in found:
        if f["name"] in known:
            raise _common.ReportError(
                f"{f['name']!r} is recorded already: leave it out, or give another "
                "finding another name."
            )
    waiting = [{**f, "found_by": agent} for f in found]
    return {"tree": tree, "findings": confirmed, "waiting": waiting}


def _judged(agent: str, raw: object, old: dict[str, Any]) -> dict[str, Any]:
    """The record after a second agent judged the waiting findings: the
    confirmed ones join it, the rejected ones are dropped."""
    given = _verdicts(raw, [f["name"] for f in old["waiting"]])
    confirmed = [
        {**f, "confirmed_by": agent}
        for f in old["waiting"]
        if given[f["name"]] == "confirmed"
    ]
    return {**old, "findings": [*old["findings"], *confirmed], "waiting": []}


def _refuse_judging(agent: str, tree: str, old: dict[str, Any]) -> None:
    if not old["waiting"]:
        raise RefusedError("no finding waits for a second agent's verdict")
    if old["tree"] != tree:
        raise RefusedError(
            "HEAD changed since the waiting findings were made, which voids them: "
            "start a first review again"
        )
    if any(f["found_by"] == agent for f in old["waiting"]):
        raise RefusedError(
            "the agent that made the findings can't confirm them: start another "
            f"{AGENT} to judge them"
        )


def record(root: Path, agent: str, report: dict[str, Any]) -> None:
    if ("findings" in report) == ("verdicts" in report):
        raise _common.ReportError(
            'The json block needs either "findings" or "verdicts".'
        )
    tree = (_git(root, "rev-parse", "HEAD^{tree}") or "").strip()
    if not tree:
        raise RefusedError(f"git can't name HEAD's tree in {root}")
    path = _common.state_path(root, RECORD)
    with _common.state_lock(root, RECORD):
        old = _read(path)
        if "verdicts" in report:
            _refuse_judging(agent, tree, old)
        if report.get("tree") != tree:
            raise _common.ReportError(
                f"{report.get('tree')!r} isn't the tree of HEAD, {tree}. If commits "
                "landed while you read, check your findings against them first."
            )
        new = (
            _judged(agent, report["verdicts"], old)
            if "verdicts" in report
            else _reviewed(root, tree, agent, report["findings"], old)
        )
        path.write_text(json.dumps(new, indent=2) + "\n")


def refuse(why: str) -> NoReturn:
    message = f"alpha: the consistency review wasn't recorded: {why}."
    print(json.dumps({"systemMessage": message}))
    sys.exit(0)


def main() -> None:
    if _common.python_problem():
        sys.exit(0)
    inp = _common.read_input()
    if inp.get("agent_type") != AGENT:
        sys.exit(0)
    root = _common.project_root(inp)
    if _common.checkout_of(root.resolve()) is None:
        sys.exit(0)
    agent = inp.get("agent_id")
    if not isinstance(agent, str) or not agent:
        refuse("Claude Code gave no agent id, which tells one agent from another")
    tries = _common.agent_state_path(root, agent, "sent-back")
    try:
        record(root, agent, _common.report_json(_common.report_text(inp)))
    except RefusedError as e:
        refuse(str(e))
    except _common.ReportError as e:
        sent = len(tries.read_text()) if tries.is_file() else 0
        if sent >= SENT_BACK_AT_MOST:
            refuse(
                f"its report still can't be used after {sent} tries ({e}) Start a "
                f"fresh {AGENT}"
            )
        tries.write_text("x" * (sent + 1))
        _common.send_back(str(e), CONTRACT)
    tries.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
