from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, NoReturn, cast

sys.path.insert(0, str(Path(__file__).parent))
import _common

TOOLS = {"Edit", "Write", "MultiEdit"}
WEAKENING: list[tuple[str, re.Pattern[str]]] = (
    [
        (label, re.compile(re.escape(label)))
        for label in (
            "@pytest.mark.skip",
            "pytest.skip(",
            "@unittest.skip",
            '"strict": false',
            'typeCheckingMode = "basic"',
            'typeCheckingMode = "off"',
        )
    ]
    + [
        (label, re.compile(r"(?<![\w.$])" + re.escape(label)))
        for label in ("it.skip(", "test.skip(", "describe.skip(", "xit(")
    ]
    + [
        ("except Exception: pass", re.compile(r"except\s+Exception\s*:\s*pass\b")),
        ("except: pass", re.compile(r"except\s*:\s*pass\b")),
    ]
)


def current_text(path: Path) -> str:
    try:
        return path.read_text(errors="replace") if path.is_file() else ""
    except OSError:
        return ""


def texts(tool: str, tool_input: dict[str, Any], current: str) -> tuple[str, str]:
    if tool == "Write":
        content = tool_input.get("content")
        return current, content if isinstance(content, str) else ""
    pairs: list[Any] = [tool_input] if tool == "Edit" else []
    edits = tool_input.get("edits")
    if tool == "MultiEdit" and isinstance(edits, list):
        pairs = list(cast("list[Any]", edits))
    olds: list[str] = []
    news: list[str] = []
    for pair in pairs:
        if isinstance(pair, dict):
            fields = cast("dict[str, object]", pair)
            o = fields.get("old_string")
            n = fields.get("new_string")
            olds.append(o if isinstance(o, str) else "")
            news.append(n if isinstance(n, str) else "")
    return "\n".join(olds), "\n".join(news)


def edited(tool: str, tool_input: dict[str, Any], current: str) -> tuple[str, bool]:
    """The whole file as the edit would leave it, and whether every text it
    replaces was found."""
    if tool == "Write":
        content = tool_input.get("content")
        return content if isinstance(content, str) else "", True
    pairs: list[Any] = [tool_input] if tool == "Edit" else []
    edits = tool_input.get("edits")
    if tool == "MultiEdit" and isinstance(edits, list):
        pairs = list(cast("list[Any]", edits))
    text = current
    found = True
    for pair in pairs:
        if not isinstance(pair, dict):
            continue
        fields = cast("dict[str, object]", pair)
        old, new = fields.get("old_string"), fields.get("new_string")
        if not isinstance(old, str) or not isinstance(new, str):
            continue
        found = found and bool(old) and old in text
        if old:
            text = text.replace(old, new, -1 if fields.get("replace_all") else 1)
    return text, found


def wiring_problem(rel: str, before: str, after: str) -> str | None:
    """Why an edit of a settings file would switch alpha's hooks off."""
    if not before.strip() and rel == _common.LOCAL_SETTINGS:
        before = "{}"
    if _common.disables_hooks(after) and not _common.disables_hooks(before):
        return f"disableAllHooks in {rel} switches every hook off"
    if rel == _common.SETTINGS:
        was = _common.alpha_hook_entries(before)
        now = _common.alpha_hook_entries(after)
        if was is not None and now != was:
            return f"the edit changes alpha's hook entries in {rel}"
    return None


def weakened(old: str, new: str) -> list[str]:
    return [
        label
        for label, pattern in WEAKENING
        if len(pattern.findall(new)) > len(pattern.findall(old))
    ]


def unexcused_opt_outs(
    old: str, new: str, rows: list[_common.ExceptionRow]
) -> list[str]:
    """The rules, or the markers of those naming none, of the opt-outs the edit
    adds that no row names."""
    added = Counter((o.marker, o.rules) for o in _common.opt_outs(new)) - Counter(
        (o.marker, o.rules) for o in _common.opt_outs(old)
    )
    labels: list[str] = []
    for marker, rules in added:
        for label in rules or (marker,):
            named = any(_common.names_rule(r, label) for r in rows)
            if not named and label not in labels:
                labels.append(label)
    return labels


def ask(reason: str) -> NoReturn:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "ask",
                    "permissionDecisionReason": reason,
                }
            }
        )
    )
    sys.exit(0)


def main() -> None:
    _common.check_python()
    inp = _common.read_input()
    tool = inp.get("tool_name")
    tool_input: object = inp.get("tool_input")
    if tool not in TOOLS or not isinstance(tool_input, dict):
        sys.exit(0)
    args = cast("dict[str, Any]", tool_input)
    file_path = args.get("file_path")
    if not isinstance(file_path, str) or not file_path:
        sys.exit(0)
    agent = inp.get("agent_id")
    if isinstance(agent, str) and agent:
        cwd = inp.get("cwd")
        base = Path(cwd) if isinstance(cwd, str) and cwd else Path.cwd()
        _common.refuse_settings_write(base / Path(file_path).expanduser())
    root = _common.project_root(inp, file_path)
    if _common.checkout_of(root.resolve()) is None:
        sys.exit(0)
    principles, _ = _common.guard_principles(root)
    rel = _common.rel_to_root(root, file_path)
    if rel is None:
        sys.exit(0)
    glob = _common.protected_glob(rel, principles)
    if glob is not None:
        _common.block(_common.protected_message(rel, glob, principles))
    current = current_text(root / rel)
    if rel in (_common.SETTINGS, _common.LOCAL_SETTINGS):
        after, _ = edited(str(tool), args, current)
        problem = wiring_problem(rel, current, after)
        if problem:
            _common.block(
                f"{problem}. Only {_common.HOOKS_OFF} switches alpha's hooks off; "
                "ask the user to run it if that is what they want."
            )
    if rel == _common.PRINCIPLES:
        ask(
            f"{_common.PRINCIPLES} is the project's single source of truth: every "
            "alpha check reads its principles, commands, globs and protected paths. "
            "Approve only if the user asked for this change."
        )
    comp = _common.component_for(rel, principles)
    name = None if comp is None else str(comp.get("name"))
    if (
        rel.lower().endswith(_common.PROSE_SUFFIXES)
        or _common.not_code(rel, principles)
        or not _common.principle_applies(principles, "never-weaken-checks", name)
    ):
        sys.exit(0)
    old, new = texts(str(tool), args, current)
    after, placed = edited(str(tool), args, current)
    before, after = (current, after) if placed else (old, new)
    rows = _common.exception_rows(root)
    file_row = any(rel in _common.row_paths(r) for r in rows)
    found = [
        *([] if file_row else weakened(old, new)),
        *unexcused_opt_outs(before, after, _common.rows_for(rows, rel)),
    ]
    if found:
        _common.block(
            f"This edit weakens a check ({', '.join(found)}) in {rel}. Principle "
            "never-weaken-checks: fix the cause instead. If the check is wrong "
            "here, add a row to CONTRIBUTING.md's Exceptions table naming the "
            f"path {rel}, the rule and why, then retry; the principles-reviewer "
            "checks that reason."
        )
    sys.exit(0)


if __name__ == "__main__":
    main()
