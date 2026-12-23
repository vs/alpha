"""Ask for the name of an item a question or the last message names by its id
alone (alpha's spec, R37 (message-names)): the user can't tell what `Ruling 1`
or `F-043108` is without opening the file that numbers it.

An id's name is enough anywhere in the text. An id in code, a quotation, a
path or a link isn't the message's own, and an id no item has passes.
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "checks"))
import _common
import consistency
import review

SPECS = ("docs/specification.md", "docs/alpha/specification.md")
_LINKED = re.compile(r"\[([^\n]+)\]\(<?\.\./\.\./\1>?\)")
_LETTER_ID = r"[A-Z]\d+"
_NUMBERED = rf"Task R?\d+|F-[0-9a-f]{{6}}|{_LETTER_ID}"
_START = r"(?<![\w./#-])"
_END = r"(?![\w-]|\.\w|/\S{0,80}\.\w)"  # nor in a word, or a file's name or path
_ITEM = re.compile(rf"{_START}(?:{_NUMBERED}|[Rr]uling \d+){_END}")
_NAMED = re.compile(rf"{_START}({_NUMBERED}) {consistency.ID_NAME}")
_RULING = re.compile(
    rf"(Task R?\d+ {consistency.ID_NAME}): (Ruling \d+) {consistency.ID_NAME}"
)
_WORDS = re.compile(rf"(?<![A-Za-z0-9-]){_common.ITEM_NAME}(?![A-Za-z0-9-])")
_JOINED = re.compile(rf"{_START}{_LETTER_ID}(?:[-/]{_LETTER_ID})+{_END}")
_NUMBER = r"R?\d+(?: \([^()]*\))?"
_PLURAL = re.compile(
    rf"\b(Task|[Rr]uling)s ({_NUMBER}(?:(?:,? and |, | or | to |[-–]){_NUMBER})*)"
)
_QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”')


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _own_words(markdown: str) -> str:
    """The text without its code, link targets and quotations."""
    lines = (line for _, line in consistency.prose_lines("message.md", markdown))
    return "\n".join(
        _QUOTED.sub("", line) for line in lines if not line.lstrip().startswith(">")
    )


def _ids(text: str) -> list[str]:
    """Each id in the text, `Tasks 1-3` read as `Task 1 - Task 3`."""
    apart = _JOINED.sub(lambda m: re.sub("[-/]", " ", m[0]), text)
    singular = _PLURAL.sub(
        lambda m: re.sub(_NUMBER, lambda n: f" {m[1]} {n[0]} ", m[2]), apart
    )
    return [i.replace("ruling", "Ruling") for i in _ITEM.findall(singular)]


def _sources(root: Path) -> Iterator[Path]:
    """The files that number items: the specifications with the requirements
    doc alpha's links to, and the newest build's ledger and task folder."""
    yield from (root / spec for spec in SPECS)
    spec = _read(root / SPECS[-1])
    section = spec.partition("\n## Requirements\n")[2].partition("\n## ")[0]
    yield from (root / doc for doc in _LINKED.findall(section))
    ledger = _common.newest_ledger(root)
    if ledger is None:
        return
    yield ledger
    head = _read(ledger).split("\n", 1)[0]
    plan = _common.rel_to_root(root, head.removeprefix("# Ledger: ").strip())
    if plan is not None:
        yield from sorted((root / plan).parent.glob("*.md"))


def known(root: Path) -> dict[str, set[str]]:
    """The full forms of each id the project knows. A ruling's holds its
    task, since each task numbers its own."""
    forms: defaultdict[str, set[str]] = defaultdict(set)
    for path in _sources(root):
        text = _own_words(_read(path))
        for ruling in _RULING.finditer(text):
            forms[ruling[3]].add(ruling[0])
        for item in _NAMED.finditer(text):
            forms[item[1]].add(item[0])
    try:
        last = review.last_review(root)
    except review.ReviewError:
        last = None
    note = last[1] if last else {}
    for finding in cast("list[dict[str, Any]]", note.get("findings", [])):
        if finding.get("name"):  # a closed one of a 2.x review has none
            forms[str(finding["id"])].add(review.finding_label(finding))
    return dict(forms)


def unnamed(text: str, known: dict[str, set[str]]) -> list[str]:
    """The known ids in the text's own words, in its order, that have none of
    their names anywhere in the text."""
    words = set(_WORDS.findall(text))
    return [
        i
        for i in dict.fromkeys(_ids(_own_words(text)))
        if i in known
        and not any(form.rpartition("(")[2][:-1] in words for form in known[i])
    ]


def _strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for part in cast("dict[str, object]", value).values():
            yield from _strings(part)
    elif isinstance(value, list):
        for part in cast("list[object]", value):
            yield from _strings(part)


def _shown(inp: dict[str, Any], asking: bool) -> str:
    """What the user is about to read: the question's texts, or the last
    message unless a stop hook already sent it back."""
    if asking:
        tool_input: object = inp.get("tool_input")
        if not isinstance(tool_input, dict):
            return ""
        fields = cast("dict[str, object]", tool_input)
        return "\n".join(_strings(fields.get("questions")))
    message = inp.get("last_assistant_message")
    return "" if inp.get("stop_hook_active") or message is None else str(message)


def main() -> None:
    _common.check_python()
    inp = _common.read_input()
    asking = inp.get("hook_event_name") == "PreToolUse"
    text = _shown(inp, asking)
    if not _ids(text):
        sys.exit(0)
    _common.limit_git(8)
    forms = known(_common.project_root(inp))
    ids = unnamed(text, forms)
    if not ids:
        sys.exit(0)
    listing = "\n".join(f"- {i}: {' or '.join(sorted(forms[i]))}" for i in ids)
    if asking:
        _common.block(
            "alpha: this question names items by id alone, which the user can't "
            "place. Ask it again with each one's full form, at least once:\n"
            f"{listing}\nPut an id that means something else in backticks."
        )
    reason = (
        "alpha: your last message names items by id alone, which the user can't "
        "place. Send a short follow-up that gives each one's full form, without "
        f"repeating the message:\n{listing}\nLeave out an id that meant "
        "something else."
    )
    print(json.dumps({"decision": "block", "reason": reason}))


if __name__ == "__main__":
    main()
