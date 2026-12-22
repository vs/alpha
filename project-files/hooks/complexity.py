"""The functions whose complexity findings a change adds or removes, which the
review brief lists as facts for the reviewer to judge (alpha's spec,
R28 (brief-facts)).

Each component's own linter measures its changed files twice, as they are and
as they were at the base, with the command its stack's recipe gives. The older
texts are written to a temporary folder outside the project, the files the
tool reads its settings from beside them. Findings are compared by function,
so one that only changed its line is in neither list.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "checks"))
import _common
import consistency

TOOL_TIMEOUT = 60
UNNAMED = "an unnamed function"


class NotMeasuredError(Exception):
    """Why a component's functions can't be compared."""


class Change(NamedTuple):
    """A changed file's path at the base and now: None where it didn't exist."""

    old: str | None
    new: str | None

    @property
    def path(self) -> str:
        return self.new or self.old or ""


class Name(NamedTuple):
    """A name a file defines, with its classes and functions around it."""

    line: int
    indent: int
    qualified: str
    function: bool
    block: bool


class Measured(NamedTuple):
    """The findings of the files in a folder, as (line, rule) by path, and the
    files the tool can't parse."""

    findings: dict[str, list[tuple[int, str]]]
    unparsed: set[str]


def _run(command: str, cwd: Path, name: str) -> tuple[int, str]:
    try:
        return _common.run_command(command, cwd, TOOL_TIMEOUT)
    except _common.TimedOut:
        raise NotMeasuredError(f"{name} took longer than {TOOL_TIMEOUT}s") from None
    except UnicodeDecodeError:
        raise NotMeasuredError(f"{name}'s output isn't UTF-8") from None


def _failed(name: str, code: int, output: str) -> NotMeasuredError:
    said = " ".join(output.split())[:300]
    return NotMeasuredError(f"{name} failed (exit {code}): {said}")


def changed_since(root: Path, base: str) -> list[Change]:
    """The files the commits since `base` changed: a moved file is compared
    with its old path's text, and that path isn't a deleted file."""
    args = ["diff", "--name-status", "-z", "--find-renames", base, "HEAD"]
    try:
        output = consistency.git(root, args)
    except consistency.ConsistencyError as e:
        raise NotMeasuredError(" ".join(str(e).split())) from None
    except UnicodeDecodeError:
        raise NotMeasuredError("git diff's output isn't UTF-8") from None
    found: list[Change] = []
    fields = iter(output.split("\0"))
    for status in filter(None, fields):
        old = next(fields)
        new = next(fields) if status.startswith("R") else old
        found.append(
            Change(None if status == "A" else old, None if status == "D" else new)
        )
    return found


def check_out(root: Path, base: str, paths: list[str], to: Path) -> None:
    """Write the files as they were at `base` under `to`."""
    index = shlex.quote(str(to.with_name("index")))
    listed = to.with_name("paths")  # a command line has a length limit
    listed.write_bytes("\0".join(paths).encode())
    code, output = _run(
        f"export GIT_INDEX_FILE={index}; git read-tree {base} && "
        f"git checkout-index --prefix={shlex.quote(f'{to}/')} -z --stdin "
        f"< {shlex.quote(str(listed))}",
        root,
        "git checkout-index",
    )
    if code != 0:
        raise _failed("git checkout-index", code, output)


def _write_older(
    root: Path, base: str, paths: list[str], comp: dict[str, Any], to: Path
) -> None:
    """The component's files as they were at `base`, under `to`, with the
    settings files of the folders above them and it as they are now."""
    check_out(root, base, paths, to)
    inside = f"{comp['path']}/file"  # a moved file's old path may be elsewhere
    for folder in {
        folder for path in [*paths, inside] for folder in Path(path).parents
    }:
        for name in comp["complexity"]["config"]:
            if (root / folder / name).is_file():
                (to / folder).mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / folder / name, to / folder / name)


def _config_folder(comp: dict[str, Any], tree: Path) -> Path:
    """The nearest folder of `tree`, from the component's up, that holds a
    settings file of its linter, else the component's."""
    own = Path(str(comp["path"]))
    configs = [name for name in comp["complexity"]["config"] if name != ".gitignore"]
    for folder in (own, *own.parents):
        if any((tree / folder / name).is_file() for name in configs):
            return tree / folder
    return tree / own


def _measure(comp: dict[str, Any], cwd: Path, tree: Path, paths: list[str]) -> Measured:
    """What the component's tool, run in its folder `cwd`, finds in the files
    under `tree`."""
    measured = Measured({}, set())
    if not paths:
        return measured
    table: dict[str, str] = comp["complexity"]
    folder = shlex.quote(str(_config_folder(comp, tree)))
    files = " ".join(shlex.quote(str(tree / path)) for path in paths)
    command = table["command"].replace("{folder}", folder).replace("{files}", files)
    name = _common.first_word(command)
    code, output = _run(command, cwd, name)
    if code == _common.NOT_FOUND:
        raise NotMeasuredError(
            f"{name} isn't installed; run its setup command: "
            f"{comp['commands']['setup']}"
        )
    found = list(re.finditer(table["pattern"], output, re.MULTILINE))
    if code not in (0, 1) or (code == 1 and not found):
        raise _failed(name, code, output)
    for m in found:
        path = os.path.relpath(cwd / m["file"], tree)
        if path not in paths:  # GitHub's output format writes `,` as `%2C`
            path = unquote(path)
        if path not in paths:
            raise NotMeasuredError(f"{name} names {path}, which it wasn't given")
        if m["rule"] is None:
            measured.unparsed.add(path)
        else:
            finding = (int(m["line"]), m["rule"])
            measured.findings.setdefault(path, []).append(finding)
    return measured


_PYTHON_FUNCTION = re.compile(r"[ \t]*(?:async[ \t]+)?def\b")
# What makes the value of a TypeScript name a function: `(x) =>`, `x =>`, a `(`
# whose parameters are on later lines, `function`.
_TS_VALUE = r"(?:async[ \t]*)?(?:function\b|\([^\n]*=>|\(\{?$|<[^\n]*=>|[\w$]+[ \t]*=>)"
_TS_FUNCTION = re.compile(
    r"[ \t]*(?!(?:export[ \t]+)?(?:type|interface)\b)"
    rf"[^\n]*(?:\bfunction\b|=[ \t]*{_TS_VALUE})"
)
_TS_KEYWORDS = "if|for|while|switch|catch|with|return|function|await|new|super|typeof"
_TS_MODIFIERS = "public|private|protected|static|async|override|readonly|get|set"
# What ends a method's parameters: only a return type stands before its body.
_TS_BODY = r"\)(?::[^\n]*)?[ \t]*\{"
# A method, or a property whose value is a function, which consistency's names
# leave out. A method's parameters end on its line, unless the line passes a
# function to a call (`it("x", () => {`), or at the `) {` that closes it.
_TS_MEMBER = re.compile(
    rf"[ \t]+(?:(?:{_TS_MODIFIERS})[ \t]+)*\*?(?!(?:{_TS_KEYWORDS})\b)"
    r"(?P<name>#?[A-Za-z_$][\w$]*)(?:"
    r"(?:<[^\n]*?>)?(?:(?P<open>\($)"
    rf"|\((?![^\n]*(?:=>[ \t]*\{{|\bfunction\b))[^\n]*{_TS_BODY})"
    rf"|[ \t]*[:=][ \t]*{_TS_VALUE}"
    r")"
)
_BLOCK = re.compile(r"\bclass\b|\{$")
_READ = 400  # characters of a line: the patterns are quadratic in its length


def _indent(code: str) -> int:
    return len(code) - len(code.lstrip())


def _openers(lines: list[str]) -> dict[int, int]:
    """For each line that starts by closing a bracket, the line that opens it:
    the nearest one above indented as it is."""
    found: dict[int, int] = {}
    above: list[tuple[int, int]] = []
    for line, code in enumerate(lines, 1):
        if not code.strip():
            continue
        indent = _indent(code)
        while above and above[-1][0] > indent:
            above.pop()
        if above and above[-1][0] == indent:
            opener = above.pop()[1]
            if code.lstrip().startswith((")", "}")):
                found[line] = opener
        above.append((indent, line))
    return found


def _ts_members(lines: list[str]) -> dict[int, str]:
    found = {n: m for n, code in enumerate(lines, 1) if (m := _TS_MEMBER.match(code))}
    closed = {
        opener
        for line, opener in _openers(lines).items()
        if re.match(_TS_BODY, lines[line - 1].lstrip())
    }
    return {n: m["name"] for n, m in found.items() if not m["open"] or n in closed}


def names(path: str, text: str) -> list[Name]:
    """The names the file defines, in line order, one a line."""
    lines = [line[:_READ].rstrip() for line in text.split("\n")]
    python = Path(path).suffix == ".py"
    is_function = _PYTHON_FUNCTION if python else _TS_FUNCTION
    members = {} if python else _ts_members(lines)
    at = {**dict(reversed(consistency.defined_names(path, text))), **members}
    found: list[Name] = []
    around: list[Name] = []
    for line, name in sorted(at.items()):
        code = lines[line - 1]
        indent = _indent(code)
        while around and around[-1].indent >= indent:
            around.pop()
        function = line in members or bool(is_function.match(code))
        qualified = ".".join([*(n.qualified for n in around[-1:]), name])
        block = function or bool(_BLOCK.search(code))
        found.append(Name(line, indent, qualified, function, block))
        if block:
            around.append(found[-1])
    return found


def _function_at(
    line: int, lines: list[str], openers: dict[int, int], defined: list[Name]
) -> str:
    """The function a finding on `line` is about: the name defined there, else
    the innermost one around it. A line that closes parameters belongs to the
    line that opens them."""
    while line in openers:
        line = openers[line]
    indent = _indent(lines[line - 1])
    for name in reversed(defined):
        if name.line == line:
            return name.qualified
        if name.line < line and name.indent < indent:
            if name.block:
                return name.qualified
            indent = name.indent  # what is around the line is around this name
    return UNNAMED


def _read(
    tree: Path, path: str | None, measured: Measured
) -> tuple[Counter[tuple[str, str]], dict[str, None]]:
    """The file's findings, as (function, rule), and its functions, in order."""
    if path is None:
        return Counter(), {}
    if path in measured.unparsed:
        raise NotMeasuredError("the linter can't parse it")
    try:
        text = (tree / path).read_text("utf-8")
    except UnicodeDecodeError:  # the linters skip it without failing
        raise NotMeasuredError("it isn't UTF-8") from None
    lines, defined = text.split("\n"), names(path, text)
    openers = _openers(lines)
    findings = Counter(
        (_function_at(line, lines, openers, defined), rule)
        for line, rule in measured.findings.get(path, [])
    )
    return findings, dict.fromkeys(n.qualified for n in defined if n.function)


def _by_function(path: str, findings: Counter[tuple[str, str]]) -> dict[str, str]:
    """The line naming each function's findings."""
    rules: dict[str, list[str]] = {}
    for function, rule in findings.elements():
        rules.setdefault(function, []).append(rule)
    return {f: f"- {path}: {f} ({', '.join(found)})" for f, found in rules.items()}


def _compare(
    root: Path, base: str, comp: dict[str, Any], changes: list[Change]
) -> tuple[list[str], list[str], list[str]]:
    """The lines of the component's added, removed and unmeasured findings."""
    if "complexity" not in comp:
        raise NotMeasuredError(
            f"its recipe, {comp['stack']}, has no command that measures single files"
        )
    added: list[str] = []
    removed: list[str] = []
    unmeasured: list[str] = []
    cwd = root / str(comp["path"])
    with tempfile.TemporaryDirectory(prefix="alpha-complexity-") as folder:
        older = Path(folder).resolve() / "tree"
        olds = [c.old for c in changes if c.old is not None]
        if olds:
            _write_older(root, base, olds, comp, older)
        now = _measure(comp, cwd, root, [c.new for c in changes if c.new is not None])
        was = _measure(comp, cwd, older, olds)
        for change in changes:
            try:
                after, functions = _read(root, change.new, now)
                before, known = _read(older, change.old, was)
            except NotMeasuredError as e:
                unmeasured.append(f"- {change.path}: not measured: {e}")
                continue
            added += _by_function(change.path, after - before).values()
            new = [f for f in functions if f not in known]
            beside = f"; functions the change adds there: {', '.join(new)}"
            removed += [
                line + (beside if new else "")
                for line in _by_function(change.path, before - after).values()
            ]
    return added, removed, unmeasured


def sections(
    root: Path, base: str, files: list[str], principles: dict[str, Any]
) -> list[str]:
    """The brief's sections on the complexity findings that the commits since
    the tree `base` added to and removed from `files`: source and test files
    of a component. A component that can't be measured says why."""
    root = root.resolve()
    added: list[str] = []
    removed: list[str] = []
    unmeasured: list[str] = []
    code: dict[str, list[str]] = {}
    for path in files:
        comp = _common.component_for(path, principles)
        if comp and (_common.is_source(path, comp) or _common.is_test(path, comp)):
            code.setdefault(str(comp["name"]), []).append(path)
    for comp in principles.get("components", []):
        name = str(comp["name"])
        if name not in code:
            continue
        try:
            changes = [c for c in changed_since(root, base) if c.path in code[name]]
            if changes:
                found = _compare(root, base, comp, changes)
                added += found[0]
                removed += found[1]
                unmeasured += found[2]
        except (NotMeasuredError, OSError) as e:
            unmeasured.append(f"- {name}: not measured: {e}")
    lines: list[str] = []
    for heading, listed in (
        ("Complexity added", added),
        ("Complexity removed", removed),
        ("Complexity not measured", unmeasured),
    ):
        if listed:
            lines += ["", f"## {heading}", "", *listed]
    return lines
