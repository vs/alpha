"""Ask for the name of an item a question or the last message names by its id
alone (alpha's spec, R37 (message-names)): the user can't tell what `Ruling 1`
or `F-043108` is without opening the file that numbers it.

One name per id is enough, anywhere in the text. An id in code, a quotation, a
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
_LETTER_ID = r"[A-Z]\d+"
_START = r"(?<![\w./#-])"
_END = r"(?![\w-]|\.\w)"
_EMPHASIS = r"[*_`]*"
_OPEN = rf"[\]*_`\s]*\({_EMPHASIS}"
_ITEM = re.compile(
    rf"{_START}(?P<id>(?:Task|[Rr]uling) R?\d+|F-[0-9a-f]{{6}}|{_LETTER_ID}){_END}"
    rf"(?:{_OPEN}(?P<name>{_common.ITEM_NAME})(?={_EMPHASIS}[),;:])"
    rf"|[*_`\s]*\|[*_`\s]*(?P<cell>{_common.ITEM_NAME})[*_`\s]*\|)?"
)
_RULING = re.compile(
    rf"(Task R?\d+ {consistency.ID_NAME}): (Ruling \d+) {consistency.ID_NAME}"
)
_JOINED = re.compile(rf"{_START}{_LETTER_ID}(?:[-/]{_LETTER_ID})+{_END}(?!/)")
_NUMBER = rf"R?\d+(?:{_OPEN}{_common.ITEM_NAME}{_EMPHASIS}\))?"
_PLURAL = re.compile(
    rf"\b(Task|[Rr]uling)s ({_NUMBER}(?:(?:,? and |, | or | to |[-–]){_NUMBER})*)"
)
_PATH = re.compile(r"(?<![\w.~@#$/-])[\w.~@#$-]*/[\w.~@#$/-]*")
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


def _items(text: str) -> Iterator[re.Match[str]]:
    """Each id in the text with the name after it, `Tasks 1 and 2` read as
    `Task 1 and Task 2`."""
    apart = _JOINED.sub(lambda m: re.sub("[-/]", " ", m[0]), text)
    singular = _PLURAL.sub(
        lambda m: re.sub(_NUMBER, lambda n: f"{m[1]} {n[0]}", m[2]), apart
    )
    return _ITEM.finditer(_PATH.sub("", singular))


def _id(item: re.Match[str]) -> str:
    return item["id"].replace("ruling", "Ruling")


def _sources(root: Path) -> Iterator[Path]:
    """The files that number items: the specifications, and the newest build's
    ledger and task folder."""
    yield from (root / spec for spec in SPECS)
    ledger = _common.newest_ledger(root)
    if ledger is None:
        return
    yield ledger
    head = _read(ledger).split("\n", 1)[0]
    plan = _common.rel_to_root(root, head.removeprefix("# Ledger: ").strip())
    if plan is not None:
        yield from sorted((root / plan).parent.glob("*.md"))


def known(root: Path, findings: bool = True) -> dict[str, set[str]]:
    """The full forms of each id the project knows, the last review's
    `findings` too unless left out, as finding that review in git is slow. A
    ruling's form holds its task, since each task numbers its own."""
    forms: defaultdict[str, set[str]] = defaultdict(set)
    for path in _sources(root):
        text = _own_words(_read(path))
        for ruling in _RULING.finditer(text):
            forms[ruling[3]].add(ruling[0])
        for item in _ITEM.finditer(text):
            if item["name"] and not _id(item).startswith("Ruling"):
                forms[item["id"]].add(f"{item['id']} ({item['name']})")
    last = review.last_review(root) if findings else None
    note = last[1] if last else {}
    for finding in cast("list[dict[str, Any]]", note.get("findings", [])):
        if finding.get("name"):  # a closed one of a 2.x review has none
            forms[str(finding["id"])].add(review.finding_label(finding))
    return dict(forms)


def unnamed(text: str, known: dict[str, set[str]]) -> list[str]:
    """The known ids the text never gives a name, in the order it names them."""
    named = {
        _id(item)
        for item in _items(consistency.LINK_TARGET.sub("]", text))
        if item["name"]
        or any(f.endswith(f"({item['cell']})") for f in known.get(_id(item), ()))
    }
    cited = dict.fromkeys(_id(item) for item in _items(_own_words(text)))
    return [i for i in cited if i in known and i not in named]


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
        fields = cast("dict[str, object]", tool_input if tool_input else {})
        return "\n".join(_strings(fields.get("questions")))
    message = inp.get("last_assistant_message")
    return "" if inp.get("stop_hook_active") or message is None else str(message)


def main() -> None:
    if _common.python_problem():
        sys.exit(0)
    inp = _common.read_input()
    asking = inp.get("hook_event_name") == "PreToolUse"
    text = _shown(inp, asking)
    if next(_items(text), None) is None:
        sys.exit(0)
    forms = known(_common.project_root(inp), findings="F-" in text)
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
