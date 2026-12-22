"""The opt-outs, exceptions, public names and clones a change adds, which the
review brief lists as facts for the reviewer to judge (alpha's spec,
R28 (brief-facts)).

What only moved, within a file or between two files of the change, isn't new.
"""

from __future__ import annotations

import re
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "checks"))
import _common
import complexity
import consistency
import diff_checks


class Compared(NamedTuple):
    """A changed file's paths and texts at the base and now: None and "" where
    it didn't exist or isn't judged."""

    change: complexity.Change
    before: str
    after: str


class Marked(NamedTuple):
    """One rule an opt-out names, "" for one naming none, and the code it is on:
    its line, with the next one when the marker stands alone."""

    path: str
    line: int
    kind: tuple[str, str]
    code: str


def _read(tree: Path, path: str | None) -> str:
    if path is None or (tree / path).is_symlink():
        return ""
    return (tree / path).read_text("utf-8")


def _compared(
    root: Path, base: str, project: consistency.Project
) -> tuple[list[Compared], dict[str, str]]:
    """The code files the commits since `base` changed and CONTRIBUTING.md, and
    why each of the others can't be read."""

    def judged(path: str | None) -> str | None:
        code = path and project.scanned(path) and project.is_code(path)
        return path if code or path == _common.CONTRIBUTING else None

    changes = [
        complexity.Change(judged(c.old), judged(c.new))
        for c in complexity.changed_since(root, base)
    ]
    found: list[Compared] = []
    unread: dict[str, str] = {}
    with tempfile.TemporaryDirectory(prefix="alpha-additions-") as folder:
        older = Path(folder).resolve() / "tree"
        olds = [c.old for c in changes if c.old is not None]
        if olds:
            complexity.check_out(root, base, olds, older)
        for change in changes:
            try:
                before = _read(older, change.old)
                after = _read(root, change.new)
            except UnicodeDecodeError:
                unread[change.path] = "it isn't UTF-8"
            except OSError as e:
                unread[change.path] = str(e.strerror)
            else:
                found.append(Compared(change, before, after))
    return found, unread


def _marked(path: str | None, text: str) -> list[Marked]:
    lines = text.split("\n")
    found: list[Marked] = []
    for o in _common.opt_outs(text):
        code = lines[o.line - 1].strip()
        if code.startswith(("#", "/", "{/*")):
            code = "\n".join(line.strip() for line in lines[o.line - 1 : o.line + 1])
        for rule in o.rules or ("",):
            found.append(Marked(path or "", o.line, (o.marker, rule), code))
    return found


def _extra(these: list[Marked], others: list[Marked]) -> list[Marked]:
    """The opt-outs by which `these` outnumber the `others` of their kind,
    those on a line the others lack first."""
    left = Counter(o.kind for o in these) - Counter(o.kind for o in others)
    kept = {(o.kind, o.code) for o in others}
    found: list[Marked] = []
    for o in sorted(these, key=lambda o: (o.kind, o.code) in kept):
        if left[o.kind] > 0:
            left[o.kind] -= 1
            found.append(o)
    return found


def added_opt_outs(compared: list[Compared], files: list[str]) -> list[str]:
    """The opt-outs the change adds to `files`, and the paths and checks its new
    Exceptions rows name. One that left another file is found by its line."""
    added: list[Marked] = []
    gone: Counter[tuple[tuple[str, str], str]] = Counter()
    rows: list[str] = []
    for change, before, after in compared:
        if change.new == _common.CONTRIBUTING:
            for row in _common.added_exceptions(after, before):
                path, check = _common.row_cells(row)[:2]
                rows.append(f"{change.new}: a row for {path}: {check}")
            continue
        was, now = _marked(change.old, before), _marked(change.new, after)
        added += _extra(now, was)
        gone.update((o.kind, o.code) for o in _extra(was, now))
    found: list[str] = []
    for o in sorted(added):
        if gone[o.kind, o.code] > 0:
            gone[o.kind, o.code] -= 1
        elif o.path in files:
            marker, rule = o.kind
            named = f" ({rule})" if rule else ""
            found.append(f"{o.path}:{o.line}: {marker}{named}")
    return [*found, *(rows if _common.CONTRIBUTING in files else [])]


_EXPORTED = re.compile(r"(?:export(?!\s*(?:type\s*)?\{)|pub)\b")
# What TypeScript exports apart from its definition: a default, perhaps wrapped
# in calls (`memo(Panel)`), or a list.
_EXPORT_APART = re.compile(
    r"^export[ \t]+(?:default[ \t]+(?:[\w$.]+\()*([\w$]+)(?![\w$.(])"
    r"|(?:type[ \t]+)?\{([^{}]*)\})",
    re.MULTILINE,
)
_EXPORT_ITEM = re.compile(r"([\w$]+)(?:\s+as\s+(?!default\b)([\w$]+))?")


def _public_names(path: str, text: str) -> dict[str, int]:
    """The names a file defines for others, each with its line: those that
    start a line, without a leading `_` in Python, exported in TypeScript (by
    the name it is exported as), `pub` in Rust."""
    lines = text.split("\n")
    apart = " ".join(one or many for one, many in _EXPORT_APART.findall(text))
    exported = {name: public or name for name, public in _EXPORT_ITEM.findall(apart)}
    found: dict[str, int] = {}
    # A line's first name is the one it defines at its start.
    at = dict(reversed(consistency.defined_names(path, text)))
    for line, name in sorted(at.items()):
        if lines[line - 1][:1].isspace():
            continue
        if path.endswith(".py"):
            public = "" if name.startswith("_") else name
        elif _EXPORTED.match(lines[line - 1]):
            public = name
        else:
            public = exported.get(name, "")
        if public:
            found.setdefault(public, line)
    return found


def new_names(
    compared: list[Compared], files: list[str], project: consistency.Project
) -> list[str]:
    """By file, the public names `files`, source files of a component, define
    that no changed source file did, and that no glossary term lists as its
    code. None without `one-vocabulary`, which judges them, or without a term
    that lists code."""
    known = {name for term in consistency.glossary(project) for name in term.code}
    if not known or not _common.principle_applies(project.principles, "one-vocabulary"):
        return []

    def public(path: str | None, text: str) -> dict[str, int]:
        components = project.principles.get("components", [])
        source = path and any(_common.is_source(path, c) for c in components)
        return _public_names(path, text) if path and source else {}

    for change, before, _ in compared:
        known.update(public(change.old, before))
    found: list[str] = []
    for change, _, after in compared:
        defined = public(change.new, after).items() if change.new in files else ()
        names = [f"{name} ({line})" for name, line in defined if name not in known]
        if names:
            found.append(f"{change.new}: {', '.join(names)}")
    return found


def added_clones(
    root: Path,
    base: str,
    files: list[str],
    principles: dict[str, Any],
    reviewed: list[str],
) -> list[str]:
    """The clones the change to the `reviewed` files adds whose copy is in
    `files`, as the project's duplication check judges them, each with the place
    it repeats."""
    code = (path for path in files if path.endswith(diff_checks.CODE_SUFFIXES))
    if not any((root / path).is_file() for path in code):
        return []
    if all(c["id"] != "duplication" for c in principles.get("repo_checks", [])):
        raise complexity.NotMeasuredError("the project has no duplication check")
    if shutil.which("jscpd") is None:
        raise complexity.NotMeasuredError(diff_checks.JSCPD_MISSING)
    # jscpd compares with a commit, and a rebase may leave the base tree none.
    identity = ("-c", "user.name=alpha", "-c", "user.email=alpha@localhost")
    start = diff_checks.git(
        "-C", str(root), *identity, "commit-tree", base, "-m", "alpha review base"
    )
    if start.returncode != 0:
        raise diff_checks.GitError(f"git commit-tree failed: {start.stderr}")
    try:
        clones = diff_checks.clones_since(
            root, start.stdout.strip(), complexity.TOOL_TIMEOUT, reviewed
        )
    except diff_checks.ScanError as e:
        raise complexity.NotMeasuredError(f"jscpd gave no answer: {e}") from None
    return [
        f"{here.file}:{here.first}: lines {here.first}-{here.last} repeat "
        f"{there.file}:{there.first}-{there.last}"
        for here, there in clones
        if here.file in files
    ]


def sections(
    root: Path,
    base: str,
    files: list[str],
    principles: dict[str, Any],
    reviewed: list[str],
) -> list[str]:
    """The brief's sections on what the commits since the tree `base` added to
    `files`: those of one part of the `reviewed` files."""
    try:
        tracked = consistency.tracked_files(root)
        project = consistency.Project(root, principles, tracked, {}, {})
        compared, unread = _compared(root, base, project)
        added = added_opt_outs(compared, files)
        names = new_names(compared, files, project)
        failed = [f"{p}: not read: {why}" for p, why in unread.items() if p in files]
    except (complexity.NotMeasuredError, consistency.ConsistencyError, OSError) as e:
        added, names, failed = [], [], [f"not read: {e}"]
    clones: list[str] = []
    unmeasured: list[str] = []
    try:
        clones = added_clones(root, base, files, principles, reviewed)
    except (
        complexity.NotMeasuredError,
        diff_checks.GitError,
        OSError,
        UnicodeDecodeError,
    ) as e:
        unmeasured = [f"not measured: {' '.join(str(e).split())[:300]}"]
    lines: list[str] = []
    for heading, listed in (
        ("Opt-outs added", added),
        ("New names", names),
        ("Opt-outs and names not read", failed),
        ("Clones added", clones),
        ("Clones not measured", unmeasured),
    ):
        if listed:
            lines += ["", f"## {heading}", "", *(f"- {fact}" for fact in listed)]
    return lines
