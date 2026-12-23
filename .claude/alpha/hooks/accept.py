"""The user accepts review findings by replying `accept F-xxxxxx`, each id with
or without its `(<name>)`, and nothing else: the only way to accept a finding on
a risk path (alpha's spec, R27 (risk-accept)).

Claude Code runs this hook for every prompt, including subagent reports and
messages from other sessions, with no field telling them apart from the user;
requiring the whole prompt to be the command keeps a report that merely
mentions one from accepting anything.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
import _common
import review

_FINDING = rf"F-[0-9a-f]{{6}}(?:\s+\({_common.ITEM_NAME}\))?"
_COMMAND = re.compile(rf"accept\s+({_FINDING}(?:[\s,]+{_FINDING})*)", re.I)
_ID = re.compile(r"F-[0-9a-f]{6}", re.I)
_NAME = re.compile(r"\s*\([^()]*\)")
_NEAR_MISS = 80


def say(text: str) -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "UserPromptSubmit",
                    "additionalContext": text,
                }
            }
        )
    )


def _as_kept(typed: str) -> str:
    """A finding the user typed, in the case and spacing its label has."""
    return "F" + " ".join(typed.lower().split())[1:]


def _refusal(text: str, wanted: list[str], findings: list[dict[str, Any]]) -> str:
    """Why the prompt accepts none of the open findings, or ""."""
    labels = [review.finding_label(f) for f in findings]
    label_of = {str(f["id"]): review.finding_label(f) for f in findings}
    unknown = [w for w in wanted if w not in label_of and w not in labels]
    if unknown:
        return (
            f"alpha: {', '.join(unknown)} isn't an open review finding; "
            f"nothing was accepted. Open findings: {', '.join(labels) or 'none'}."
        )
    if _COMMAND.fullmatch(text) is None:
        ids = [_as_kept(i) for i in _ID.findall(text)]
        return (
            "alpha: this looks like accepting a review finding, but nothing was "
            'accepted. To accept, the user should reply with exactly "accept '
            f'{" ".join(label_of[i] for i in ids)}", nothing else on the line.'
        )
    return ""


def _accept(wanted: list[str], findings: list[dict[str, Any]]) -> list[str]:
    """Mark the wanted findings accepted, and return a line on each."""
    lines: list[str] = []
    for finding in findings:
        label = review.finding_label(finding)
        if finding["id"] in wanted or label in wanted:
            finding["status"] = "accepted"
            finding["accepted_by"] = "user"
            lines.append(f"{label}: {finding['principle']} {finding['file']}")
    return lines


def main() -> None:
    _common.check_python()
    inp = _common.read_input()
    root = _common.project_root(inp)
    if _common.checkout_of(root.resolve()) is None:
        sys.exit(0)
    text = inp.get("prompt")
    text = text.strip() if isinstance(text, str) else ""
    if text[:6].lower() != "accept" or not _ID.search(text):
        sys.exit(0)
    if _COMMAND.fullmatch(text) is None and len(_NAME.sub("", text)) > _NEAR_MISS:
        sys.exit(0)
    _common.limit_git(8)
    try:
        last = review.last_review(root)
    except review.ReviewError as e:
        say(f"alpha: nothing was accepted: {e} Tell the user.")
        sys.exit(0)
    if last is None:
        say(
            "alpha: nothing was accepted: this branch has no review alpha can read. "
            "Tell the user to run the principles-reviewer again, then accept what it "
            "finds."
        )
        sys.exit(0)
    tree, note = last
    findings = review.open_findings(note)
    wanted = [_as_kept(f) for f in re.findall(_FINDING, text, re.I)]
    refusal = _refusal(text, wanted, findings)
    if refusal:
        say(refusal)
        sys.exit(0)
    lines = _accept(wanted, findings)
    try:
        review.write_note(root, tree, note)
    except review.ReviewError as e:
        say(f"alpha: nothing was accepted: {e}. Tell the user.")
        sys.exit(0)
    say(f"alpha: the user accepted {'; '.join(lines)}.")
    sys.exit(0)


if __name__ == "__main__":
    main()
