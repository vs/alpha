from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, NoReturn, cast

sys.path.insert(0, str(Path(__file__).parent))
import _common
import review

AGENT = "principles-reviewer"
CONTRACT = (
    'End your report with one fenced json block: {"tree": …, "checked": '
    '[{"id", "status"}], "findings": [{"name", "principle", "file", "line", '
    '"problem", "fix"}]}, the tree being the Tree line of `python3 '
    ".claude/alpha/hooks/review.py brief`, each checked finding's status "
    '"fixed", "accepted" or "open", name two or three kebab-case words that say '
    "what the finding is about, like rule2-unquoted, line a number, the other "
    'fields non-empty text. Use "findings": [] when the changes comply. When the '
    'brief has a `Part: <k> of <n>` line, add "part": <k>.'
)
_BLOCK = re.compile(r"```json[ \t]*\n(.*?)```", re.S)
_ID = re.compile(r"F-[0-9a-f]{6}(?![0-9a-f])")
_TREE = re.compile(r"[0-9a-f]{40}")
_TEXT_KEYS = ("name", "principle", "file", "problem", "fix")
# Claude Code may still be appending the reviewer's last entry to its
# transcript when the hook starts, so a report not there yet is looked for
# again this many times, this many seconds apart.
TRANSCRIPT_TRIES = 5
TRANSCRIPT_WAIT = 0.25


def send_back(problem: str) -> NoReturn:
    print(json.dumps({"decision": "block", "reason": f"{problem} {CONTRACT}"}))
    sys.exit(0)


def is_tree(root: Path, sha: str) -> bool:
    try:
        proc = subprocess.run(
            ["git", "cat-file", "-t", sha],
            cwd=root,
            capture_output=True,
            text=True,
            errors="replace",
        )
    except OSError:
        return False
    return proc.returncode == 0 and proc.stdout.strip() == "tree"


def finding_id(f: dict[str, Any]) -> str:
    key = f"{f['principle']}|{f['file']}|{f['problem']}"
    return "F-" + hashlib.sha1(key.encode()).hexdigest()[:6]


def _is_prompt(entry: dict[str, Any]) -> bool:
    """A message the reviewer was sent: its task, or a later request."""
    if entry.get("type") != "user" or entry.get("isMeta"):
        return False
    content: object = cast("dict[str, Any]", entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return True
    blocks = cast("list[object]", content) if isinstance(content, list) else []
    return not any(
        cast("dict[str, Any]", b).get("type") == "tool_result"
        for b in blocks
        if isinstance(b, dict)
    )


def _said(entry: dict[str, Any]) -> list[str]:
    """What an assistant entry says: its text, and the text its tool calls
    carry, such as the report of a hand-back."""
    content: object = cast("dict[str, Any]", entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return [content]
    said: list[str] = []
    for raw in cast("list[object]", content) if isinstance(content, list) else []:
        block = cast("dict[str, Any]", raw) if isinstance(raw, dict) else {}
        if block.get("type") == "text":
            said.append(str(block.get("text", "")))
        elif block.get("type") == "tool_use" and isinstance(block.get("input"), dict):
            values = cast("dict[str, object]", block["input"]).values()
            said += [v for v in values if isinstance(v, str)]
    return said


def latest_turn(path: object) -> str:
    """What the reviewer said since it was last asked, from its transcript:
    the report can end in a hand-back instead of a last message."""
    if not isinstance(path, str):
        return ""
    try:
        # A line still being written may end mid-character, and won't parse.
        lines = Path(path).read_bytes().decode("utf-8", "replace").splitlines()
    except OSError:
        return ""
    said: list[str] = []
    for line in lines:
        try:
            raw: object = json.loads(line)
        except ValueError:
            continue
        entry = cast("dict[str, Any]", raw) if isinstance(raw, dict) else {}
        if _is_prompt(entry):
            said = []
        elif entry.get("type") == "assistant":
            said += _said(entry)
    return "\n".join(said)


def _finding(i: int, item: object, brief: dict[str, Any]) -> dict[str, Any]:
    """The report's finding `i`, one the review the brief asked for covers."""
    if not isinstance(item, dict):
        send_back(f"findings[{i}] must be an object.")
    f = cast("dict[str, Any]", item)
    wrong = [k for k in _TEXT_KEYS if not isinstance(f.get(k), str) or not f[k].strip()]
    if type(f.get("line")) is not int:
        wrong.append("line")
    if wrong:
        send_back(f"findings[{i}] has fields missing or wrong: {', '.join(wrong)}.")
    if not re.fullmatch(_common.ITEM_NAME, f["name"]):
        send_back(
            f"findings[{i}]'s name {f['name']!r} isn't two or three kebab-case words."
        )
    line: int = f["line"]
    fresh = {str(p) for p in brief.get("fresh", [])}
    since = cast("dict[str, list[list[int]]]", brief.get("changed_lines", {}))
    changed = any(a <= line <= b for a, b in since.get(f["file"], []))
    if brief.get("kind") == "follow-up" and f["file"] not in fresh and not changed:
        files = ", ".join(sorted(fresh)) or "none"
        ranges = "; ".join(f"{p}: {review.line_ranges(r)}" for p, r in since.items())
        send_back(
            f"findings[{i}] is on {f['file']}:{line}, which this follow-up "
            "review doesn't cover: report on its findings in checked, and raise "
            f"new findings only on the files it reviews afresh ({files}) and the "
            f"lines the commits since changed ({ranges or 'none'})."
        )
    return {k: f[k] for k in (*_TEXT_KEYS, "line")}


def parse(root: Path, message: str) -> dict[str, Any]:
    blocks = _BLOCK.findall(message)
    if not blocks:
        send_back("Your report has no json block.")
    try:
        data: object = json.loads(blocks[-1])
    except ValueError as e:
        send_back(f"The json block isn't valid JSON ({e}).")
    if not isinstance(data, dict):
        send_back("The json block must be an object.")
    report = cast("dict[str, Any]", data)
    tree = report.get("tree")
    if (
        not isinstance(tree, str)
        or not _TREE.fullmatch(tree)
        or not is_tree(root, tree)
    ):
        send_back(f"{tree!r} isn't the tree from the brief.")
    brief = next(
        (b for b in reversed(review.briefs(root)) if b.get("tree") == tree), None
    )
    if brief is None:
        send_back(
            f"{tree} isn't a tree a brief handed out: copy the brief's Tree line, "
            "not its Base line (run the brief first if you haven't)."
        )
    part = _part(report, brief)
    raw = report.get("findings")
    if not isinstance(raw, list):
        send_back('"findings" must be a list.')
    findings = [
        _finding(i, item, brief) for i, item in enumerate(cast("list[object]", raw))
    ]
    return {
        "tree": tree,
        "brief": brief,
        "part": part,
        "findings": findings,
        "checked": _checked(report, brief),
    }


def _checked(report: dict[str, Any], brief: dict[str, Any]) -> dict[str, str]:
    """The status the report gives each finding the brief listed, by id."""
    listed = {str(f["id"]) for f in brief.get("findings", [])}
    checked: dict[str, str] = {}
    for i, item in enumerate(cast("list[Any]", report.get("checked", []) or [])):
        c = cast("dict[str, Any]", item) if isinstance(item, dict) else {}
        if c.get("status") not in review.STATUSES or not isinstance(c.get("id"), str):
            send_back(
                f'checked[{i}] needs an id and a status: "fixed", "accepted" or "open".'
            )
        found = _ID.match(c["id"])
        if found is None or found.group() not in listed:
            send_back(
                f"checked[{i}]'s id {c['id']!r} isn't one the brief lists under "
                "Findings to check: copy each id from there, and leave out any other."
            )
        checked[found.group()] = str(c["status"])
    return checked


def _part(report: dict[str, Any], brief: dict[str, Any]) -> int | None:
    """The part the report is on, when its review has parts: one a brief of
    the tree handed out."""
    count = brief.get("parts", 1)
    if count == 1:
        return None
    part: object = report.get("part")
    handed = [int(k) for k in brief.get("handed", [])]
    if part is None:
        send_back(
            f'This review has {count} parts: add "part": <k> to the json, the k of '
            "your brief's Part line."
        )
    if not isinstance(part, int) or isinstance(part, bool) or part not in handed:
        send_back(
            f"No brief handed out part {part!r} of {report['tree']}: the briefs "
            f"handed out parts {', '.join(map(str, handed))}. Name the part your "
            "brief's Part line names."
        )
    return part


def record(root: Path, report: dict[str, Any], principles: dict[str, Any]) -> None:
    """Write the review as a note on its tree. A finding the follow-up review
    was given keeps its id and gets the status reported for it; only the user
    accepts one on a risk path. A part's report replaces that part's findings
    in the note and leaves the other parts' as they are."""
    brief: dict[str, Any] = report["brief"]
    part: int | None = report["part"]
    part_files = cast("dict[str, list[str]]", brief.get("part_files", {}))
    previous = [
        cast("dict[str, Any]", f)
        for f in brief.get("findings", [])
        if part is None or review.part_of(str(f["file"]), part_files) == part
    ]
    carried: list[dict[str, Any]] = []
    for f in previous:
        status = report["checked"].get(str(f["id"]), "open")
        if status == "accepted" and review.on_risk_path(principles, str(f["file"])):
            status = "open"
        carried.append({**f, "status": status})
    new = [{"id": finding_id(f), **f, "status": "open"} for f in report["findings"]]
    note: dict[str, Any] = {
        "kind": brief.get("kind", "review"),
        "branch": brief.get("branch", ""),
        "base": brief.get("base", ""),
        "recorded": int(time.time()),
        "findings": carried + new,
    }
    if part is None:
        review.write_note(root, report["tree"], note)
        return
    with review.repo_lock(root, "review-note"):
        old = review.read_note(root, report["tree"]) or {}
        same = all(old.get(k) == brief.get(k) for k in ("kind", "base", "parts"))
        findings = cast("list[dict[str, Any]]", old["findings"]) if same else []
        done = cast("list[int]", old["recorded_parts"]) if same else []
        kept = [f for f in findings if f.get("part") != part]
        review.write_note(
            root,
            report["tree"],
            {
                **note,
                "parts": brief["parts"],
                "recorded_parts": sorted({*done, part}),
                "findings": kept + [{**f, "part": part} for f in carried + new],
            },
        )


def main() -> None:
    if _common.python_problem():
        sys.exit(0)
    inp = _common.read_input()
    if inp.get("agent_type") != AGENT:
        sys.exit(0)
    root = _common.project_root(inp)
    if _common.checkout_of(root.resolve()) is None:
        sys.exit(0)
    message = inp.get("last_assistant_message")
    text = message if isinstance(message, str) else ""
    for attempt in range(TRANSCRIPT_TRIES):
        if _BLOCK.search(text):
            break
        if attempt:
            time.sleep(TRANSCRIPT_WAIT)
        text = latest_turn(inp.get("agent_transcript_path")) or text
    report = parse(root, text)
    try:
        record(root, report, _common.load_principles(root) or {})
    except review.ReviewError as e:
        send_back(f"{e}.")
    sys.exit(0)


if __name__ == "__main__":
    main()
