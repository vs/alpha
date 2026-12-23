from __future__ import annotations

import shlex
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
import _common

TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
TIMEOUT = 60
TimedOut = _common.TimedOut
NOT_FOUND = _common.NOT_FOUND


def run_command(command: str, cwd: Path) -> tuple[int, str]:
    return _common.run_command(command, cwd, TIMEOUT)


def _run_file_command(comp: dict[str, Any], key: str, root: Path, rel: str) -> None:
    """Run the component's `key` command on the edited file, when it has one,
    and block with what it printed when it fails."""
    commands: dict[str, Any] = comp.get("commands", {})
    template = commands.get(key)
    if not isinstance(template, str) or not template:
        return
    base = str(comp.get("path", ".")).strip("/")
    cwd = root if base in ("", ".") else root / base
    in_comp = rel if cwd == root else rel[len(base) + 1 :]
    command = template.replace("{file}", shlex.quote(in_comp))
    try:
        code, output = run_command(command, cwd)
    except TimedOut:
        _common.block(
            f"{command} took longer than {TIMEOUT}s on {rel}. Run it by hand "
            "to see why, or tell the user."
        )
    if code == NOT_FOUND:
        name = str(comp.get("name", base))
        setup = commands.get("setup") or "the component's setup step"
        _common.block(
            f"{_common.first_word(command)} is not installed for component {name}. "
            f"Run its setup command: {setup}"
        )
    if code != 0:
        advice = (
            f"Formatting failed for {rel}. Fix the syntax error above."
            if key == "format_file"
            else f"Fix the lint errors above in {rel}."
        )
        _common.block(f"{_common.tail(output)}\n{advice}")


def main() -> None:
    _common.check_python()
    inp = _common.read_input()
    notebook = inp.get("tool_name") == "NotebookEdit"
    path_key = "notebook_path" if notebook else "file_path"
    _, file_path = _common.edited_path(inp, TOOLS, path_key)
    root = _common.project_root(inp, file_path)
    rel = _common.rel_to_root(root, file_path)
    if rel is None or _common.checkout_of(root.resolve()) is None:
        sys.exit(0)
    _common.record_edit(root, inp, [rel])
    principles, _ = _common.guard_principles(root)
    comp = _common.component_for(rel, principles)
    if comp is None or _common.not_code(rel, principles):
        sys.exit(0)
    if not (_common.is_source(rel, comp) or _common.is_test(rel, comp)):
        sys.exit(0)
    for key in ("format_file", "lint_file"):
        _run_file_command(comp, key, root, rel)
    sys.exit(0)


if __name__ == "__main__":
    main()
