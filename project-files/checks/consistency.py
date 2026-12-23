"""Fail when the docs and the code drift apart: CONTRIBUTING.md's Exceptions
rows and the opt-outs in the code, "Enforced by" claims, the docs map, the
`docs/...` paths files cite, the glossary's avoided words and code names, and
the requirement ids cited and tested.

Usage, from the repo root: consistency.py
Stdlib only; parses on Python 3.9. Reads the files git tracks or would track
(never those under .claude/, alpha's own), the Exceptions table and
docs/alpha/principles.toml; in a project with a Cargo.toml, also its lints
tables, clippy.toml, crate attributes and `clippy-driver -W help`. Writes
nothing. Prints one `<file>:<line>: consistency/<rule>: <message>` per finding,
then `note:` lines, and exits 1 on a finding. A finding an Exceptions row
excuses (its path and `consistency/<rule>`) isn't printed.
"""

from __future__ import annotations

import contextlib
import functools
import io
import itertools
import os
import re
import subprocess
import sys
import tokenize
from collections.abc import Container, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple, cast

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
import _common

ALPHA = ".claude/"
MANIFEST = "Cargo.toml"
CLIPPY_CONFIGS = ("clippy.toml", ".clippy.toml")
LINT_LIST_TIMEOUT = 30
GIT_FIX = "Run the check from the root of a git repository, with git installed."
LEVELS = {"allow": 0, "expect": 0, "warn": 1, "deny": 2, "forbid": 3}
ON = ("warn", "deny", "forbid")
# Clippy lints that find nothing until clippy.toml lists what they forbid.
LISTED = ("disallowed_methods", "disallowed_types", "disallowed_macros")
LINT_NAME = re.compile(r"[\w:-]+")
CLIPPY_TOKEN = re.compile(r"clippy::[\w-]+")
CRATE_LEVEL = re.compile(r"^[ \t]*#!\[\s*(warn|deny|forbid)\s*\(([^)]*)\)", re.M)
MARKDOWN = (".md", ".mdx")
CLAIM = "Enforced by"
CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
DOCS_MAP_KEY = re.compile(r"""^\s*(?:"([^"]*)"|'([^']*)'|([\w.-]+))\s*=""")
CITATION = re.compile(r"(?<![\w./-])docs/[\w./-]*")
COMMENT_LEADERS = ("#", "//", "/*", "*", "--")
TEMPLATED = "<{*$"
EXCUSE = re.compile(r"\bconsistency/([\w-]+)")
CELL_BORDER = re.compile(r"(?<!\\)\|")
GLOSSARY = ["Term", "Meaning", "Avoid"]
CHANGELOG = "CHANGELOG.md"
ID_NAME = rf"\(({_common.ITEM_NAME})\)"
REQUIREMENT = re.compile(rf"R(\d+) {ID_NAME}")
CITED_ID = re.compile(rf"(?<![A-Za-z]-)\bR\d+(?:\.\d+)?\b(?: {ID_NAME})?")
TEST_OF = re.compile(r"test_R(\d+)_")
RUST_TEST_OF = re.compile(r"test_[rR](\d+)_")
TITLE_OF = re.compile(r"R(\d+) ")
# In code whose strings are masked: a test attribute, or the function it is on.
RUST_TEST = re.compile(r"#\[\s*[\w:]*(?:test|quickcheck)|\bfn\s+(\$?\w+)")
# A TypeScript test call, and what follows its name up to a call or a table:
# `.only(`, `.each<Row>(`, `.each` and a template.
TS_TEST = re.compile(r"(?<![\w$.])(?:[xf]?(?:it|describe)|x?test|suite)(?![\w$])")
TS_CALL = re.compile(
    r"(?:\s*\.\s*(?!(?:todo|step|info)\b)\w+)*\s*(?:<.{0,999}?>\s*)?([(\"])", re.S
)
TS_TITLE = re.compile(r"\s*\"")
NOT_TESTED_YET = re.compile(r"`?planned`?|.*(?:planned: stage|Checked by: review).*")
FENCE = re.compile(r"\s*(`{3,}|~{3,})(.*)")
LINK_TARGET = re.compile(r"\]\([^)]*\)|https?://\S+")
PROSE_WORD = re.compile(r"[^\W_]+")
NAME_WORD = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")
UPPER_ASSIGNED = re.compile(r"[A-Z][A-Z0-9_]*(?=\s*(?::[^=\n]*)?=(?!=))")
COMMENTS = ("//", "/*", "#")


def _template(depth: int) -> str:
    """A TypeScript template literal whose `${...}` holds braces and templates
    nested up to `depth` deep."""
    inside, template = r"(?!)", r"`(?:\\.|[^`\\])*`"
    for _ in range(depth):
        inside = rf"(?:[^`{{}}]|\{{{inside}*\}}|{template})"
        template = rf"`(?:\\.|\$\{{{inside}*\}}|\$(?!\{{)|[^`\\$])*`"
    return template


# Per suffix, its comments, string literals and TypeScript's regex literals, a
# comment being a match that starts with one of COMMENTS, and the statements
# that define a name. A template nested too deep ends at its next backtick, and
# a character class in a regex literal is read up to 200 characters.
TS_LEXER = re.compile(
    r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
    rf"|{_template(4)}|{_template(0)}"
    r"|(?<=[\s(,=:\[!&|?{;])/(?![*/\s>])(?:\\.|\[(?:\\.|[^\]\\\n]){0,200}\]|[^/\\\[\n])+/",
    re.S,
)
TS_DEFINES = re.compile(
    r"\bimport\s+(?:type\s+)?(?:[\w$]+\s*,?\s*)?(?:\{[^}]*\}|\*\s*as\s+[\w$]+)?\s*from\b"
    r"|\bexport\s+(?:type\s+)?(?:\{[^}]*\}|\*(?:\s*as\s+[\w$]+)?)\s*from\b"
    r"|\b(?:function\*?|class|interface|type|enum|const|let|var)\s+(?!enum\b)"
    r"([A-Za-z_$][\w$]*)"
)
LEXERS = {
    ".ts": (TS_LEXER, TS_DEFINES),
    ".tsx": (TS_LEXER, TS_DEFINES),
    ".mts": (TS_LEXER, TS_DEFINES),
    ".cts": (TS_LEXER, TS_DEFINES),
    ".rs": (
        re.compile(
            r"//[^\n]*|/\*(?:[^*/]|\*(?!/)|/(?!\*)|/\*(?:[^*]|\*(?!/))*\*/)*\*/"
            r"|/\*.*?(?:\*/|\Z)|(?<!\w)b?r(#*)\".*?(?:\"\1|\Z)|b?\"(?:\\.|[^\"\\])*\""
            r"|b?'(?:\\.|[^'\\\n])'",
            re.S,
        ),
        re.compile(
            r"\b(?:fn|struct|enum|trait|type|mod|const|static)\s+(?:mut\s+)?"
            r"(?!fn\b)([A-Za-z_]\w*)"
        ),
    ),
    ".toml": (
        re.compile(
            r"#[^\n]*|\"\"\".*?\"\"\"|'''.*?'''|\"(?:\\.|[^\"\\\n])*\"|'[^'\n]*'",
            re.S,
        ),
        None,
    ),
}
READABLE = (*MARKDOWN, ".py", *LEXERS)
TEST_LANGUAGES = (".py", *(suffix for suffix, (_, code) in LEXERS.items() if code))


class Finding(NamedTuple):
    file: str
    line: int
    rule: str
    message: str


class LintTable(NamedTuple):
    """`clippy-driver -W help`, by `rule_key`: each lint's default level, each
    group's members, and the lints and groups that are clippy's."""

    defaults: dict[str, str]
    groups: dict[str, frozenset[str]]
    clippy: frozenset[str]


class Lints(NamedTuple):
    """What decides whether a Rust lint is on: the lint list, the levels the
    project sets and clippy.toml's settings; and where to turn one on, a lints
    table of a Cargo.toml. Without a Cargo.toml, `manifest` is empty; without
    the lint list in a project that has one, no lint can be judged."""

    table: LintTable | None
    levels: dict[str, str]
    config: dict[str, Any]
    manifest: str
    section: str

    @property
    def judged(self) -> bool:
        return self.table is not None or not self.manifest


class Term(NamedTuple):
    """A glossary row: the term, the words to avoid for it and the code names
    that realize it, at its line."""

    term: str
    avoid: tuple[str, ...]
    code: tuple[str, ...]
    file: str
    line: int


class Requirement(NamedTuple):
    """A requirement row (`| R<n> (<name>) |`): its number, its name and its
    Test cell, at its line."""

    number: int
    name: str
    test_cell: str
    file: str
    line: int


Phrase = tuple[str, ...]


class ConsistencyError(Exception):
    """An input the consistency check can't read; its message says how to fix it."""


def parse_lint_list(text: str) -> LintTable:
    defaults: dict[str, str] = {}
    groups: dict[str, frozenset[str]] = {}
    clippy: set[str] = set()
    section = ""
    for line in text.splitlines():
        if line.startswith("Lint "):
            section = "groups" if line.startswith("Lint groups") else "lints"
            continue
        words = line.split(None, 1)
        if len(words) < 2 or words[0] in ("name", "----"):
            continue
        name, rest = _common.rule_key(words[0]), words[1]
        if words[0].startswith("clippy::"):
            clippy.add(name)
        if section == "lints" and rest.split()[0] in LEVELS:
            defaults[name] = rest.split()[0]
        elif section == "groups":
            members = [m.strip() for m in rest.split(",")]
            groups[name] = frozenset(
                _common.rule_key(m) for m in members if LINT_NAME.fullmatch(m)
            )
    return LintTable(defaults, groups, frozenset(clippy))


def lint_on(name: str, lints: Lints) -> bool:
    """Whether a Rust lint is on: set to warn, deny or forbid by its own entry,
    else by a group that holds it (Cargo's `all` is clippy's `default`), else
    by its default level. Without the lint list, none is."""
    key = _common.rule_key(name)
    if lints.table is None:
        return False
    if key in LISTED and not any(
        _common.rule_key(k) == key and v for k, v in lints.config.items()
    ):
        return False
    if key in lints.levels:
        return lints.levels[key] in ON
    set_by_groups = [
        lints.levels[group]
        for group in (
            "all" if g == "default" else g
            for g, members in lints.table.groups.items()
            if key in members
        )
        if group in lints.levels
    ]
    if set_by_groups:
        return any(level in ON for level in set_by_groups)
    return lints.table.defaults.get(key) in ON


@dataclass
class Project:
    root: Path
    principles: dict[str, Any]
    tracked: list[str]
    texts: dict[str, str | None]
    found: dict[str, list[_common.OptOut]]

    def scanned(self, rel: str) -> bool:
        """Whether the check reads the file: not alpha's own, not in a folder the
        answers list as holding no code."""
        return not rel.startswith(ALPHA) and not _common.not_code(rel, self.principles)

    def is_code(self, rel: str) -> bool:
        return any(
            _common.is_source(rel, c) or _common.is_test(rel, c)
            for c in self.principles.get("components", [])
        )

    def text(self, rel: str) -> str | None:
        if rel not in self.texts:
            try:
                self.texts[rel] = (self.root / rel).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                self.texts[rel] = None
        return self.texts[rel]

    def opt_outs(self, rel: str) -> list[_common.OptOut]:
        if rel not in self.found:
            text = (
                self.text(rel)
                if self.scanned(rel) and not rel.endswith(_common.PROSE_SUFFIXES)
                else None
            )
            self.found[rel] = _common.opt_outs(text) if text is not None else []
        return self.found[rel]


def git(
    root: Path, args: list[str], stdin: str = "", ok: tuple[int, ...] = (0,)
) -> str:
    """The output of `git <args>`, run in `root`; exit codes outside `ok` are
    an error that names the command."""
    name = f"`git {args[0]}`"
    try:
        done = subprocess.run(
            ["git", *args],
            cwd=root,
            input=stdin,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=_common.GIT_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ConsistencyError(f"{name} failed in {root}: {e}. {GIT_FIX}") from e
    if done.returncode not in ok:
        raise ConsistencyError(
            f"{name} failed in {root}: {done.stderr.strip()}. {GIT_FIX}"
        )
    return done.stdout


def tracked_files(root: Path) -> list[str]:
    listed = git(root, ["ls-files", "-z", "--cached", "--others", "--exclude-standard"])
    return sorted({p for p in listed.split("\0") if p and os.path.lexists(root / p)})


def read_principles(root: Path) -> dict[str, Any]:
    path = root / _common.PRINCIPLES
    if not path.is_file():
        raise ConsistencyError(
            f"{_common.PRINCIPLES} is missing, so the consistency check can't "
            "tell the project's components: run it from the project's root, or "
            "write the file with /alpha:update."
        )
    try:
        return _common.read_toml(path)
    except (OSError, ValueError) as e:
        raise ConsistencyError(
            f"{_common.PRINCIPLES} can't be read ({e}): fix it, or restore it with "
            "/alpha:update."
        ) from e


def _strongest(
    levels: dict[str, str], table: LintTable | None, tool: str, name: str, level: str
) -> None:
    """Keep the strongest level any manifest or crate gives a lint: an opt-out
    in a crate where the lint is on suppresses something. An entry under the
    other tool (`clippy` or `rust`) sets nothing: rustc ignores a clippy lint it
    is given unprefixed, and clippy a rustc lint."""
    key = _common.rule_key(name)
    known = table is not None and (key in table.defaults or key in table.groups)
    if known and table is not None and (key in table.clippy) != (tool == "clippy"):
        return
    if level in LEVELS and LEVELS[level] >= LEVELS.get(levels.get(key, ""), -1):
        levels[key] = level


def _lint_entries(data: dict[str, Any]) -> Iterator[tuple[str, str, str]]:
    """The tool (`clippy` or `rust`), name and level of each lint the lints
    tables of one Cargo.toml set, a workspace's last."""
    workspace: object = data.get("workspace")
    tables: list[object] = [
        data.get("lints"),
        cast("dict[str, Any]", workspace).get("lints")
        if isinstance(workspace, dict)
        else None,
    ]
    for lints in tables:
        if not isinstance(lints, dict):
            continue
        for tool in ("clippy", "rust"):
            entries: object = cast("dict[str, Any]", lints).get(tool)
            if not isinstance(entries, dict):
                continue
            for name, value in cast("dict[str, Any]", entries).items():
                level: object = (
                    cast("dict[str, Any]", value).get("level")
                    if isinstance(value, dict)
                    else value
                )
                if isinstance(level, str):
                    yield tool, name, level


def configured_levels(
    project: Project, manifests: list[str], table: LintTable | None
) -> dict[str, str]:
    """The lint levels the lints tables of every Cargo.toml and the crate
    attributes in every .rs file set, by `rule_key`."""
    levels: dict[str, str] = {}
    for rel in manifests:
        try:
            data = _common.read_toml(project.root / rel)
        except (OSError, ValueError) as e:
            raise ConsistencyError(f"{rel} can't be read ({e}): fix it.") from e
        for tool, name, level in _lint_entries(data):
            _strongest(levels, table, tool, name, level)
    for rel in project.tracked:
        text = (
            project.text(rel) if rel.endswith(".rs") and project.scanned(rel) else None
        )
        for m in CRATE_LEVEL.finditer(text or ""):
            for item in (i.strip() for i in m[2].split(",")):
                if LINT_NAME.fullmatch(item):
                    tool = "clippy" if item.startswith("clippy::") else "rust"
                    _strongest(levels, table, tool, item, m[1])
    return levels


def clippy_config(project: Project) -> dict[str, Any]:
    config: dict[str, Any] = {}
    for rel in project.tracked:
        if Path(rel).name in CLIPPY_CONFIGS and project.scanned(rel):
            try:
                data = _common.read_toml(project.root / rel)
            except (OSError, ValueError) as e:
                raise ConsistencyError(f"{rel} can't be read ({e}): fix it.") from e
            config.update({k: v for k, v in data.items() if v})
    return config


def lint_list(project: Project, manifest: str) -> LintTable | Finding:
    """The lint list from `clippy-driver -W help`, or the finding that says how
    to install it."""
    setups = [
        str(c.get("commands", {}).get("setup") or "")
        for c in _common.components_for(manifest, project.principles)
    ]
    setup = next((s for s in setups if s), "")
    how = (
        f"run the Rust component's setup command (`{setup}`), which installs "
        "clippy, then run the consistency check again"
        if setup
        else "install clippy (`rustup component add clippy`), then run the "
        "consistency check again"
    )
    try:
        done = subprocess.run(
            ["clippy-driver", "-W", "help"],
            cwd=project.root,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=LINT_LIST_TIMEOUT,
            check=False,
        )
    except FileNotFoundError:
        problem = "clippy-driver isn't on the PATH"
    except (OSError, subprocess.TimeoutExpired) as e:
        problem = f"`clippy-driver -W help` failed ({e})"
    else:
        if done.returncode == 0:
            return parse_lint_list(done.stdout)
        problem = f"`clippy-driver -W help` failed ({done.stderr.strip()})"
    return Finding(
        manifest,
        1,
        "lint-list",
        f"{problem}, so the consistency check can't tell which Rust lints are "
        f"on: {how}.",
    )


def read_lints(project: Project) -> tuple[Lints, list[Finding]]:
    """What decides the project's Rust lints, and the finding when the lint
    list can't be read."""
    manifests = [
        rel
        for rel in project.tracked
        if Path(rel).name == MANIFEST and project.scanned(rel)
    ]
    if not manifests:
        return Lints(None, {}, {}, "", "lints"), []
    listed = lint_list(project, manifests[0])
    table, findings = (None, [listed]) if isinstance(listed, Finding) else (listed, [])
    levels = configured_levels(project, manifests, table)
    workspace = [m for m in manifests if "[workspace" in (project.text(m) or "")]
    lints = Lints(
        table,
        levels,
        clippy_config(project),
        min(workspace or manifests, key=len),
        "workspace.lints" if workspace else "lints",
    )
    return lints, findings


def numbered_rows(text: str) -> list[tuple[int, _common.ExceptionRow]]:
    """The Exceptions table's rows with their lines in CONTRIBUTING.md;
    parse_exceptions keeps the rows in the file's order."""
    lines = text.splitlines()
    found: list[tuple[int, _common.ExceptionRow]] = []
    n = 0
    for row in _common.parse_exceptions(text):
        n = next(i for i in range(n, len(lines)) if lines[i].strip() == row.row) + 1
        found.append((n, row))
    return found


def _named(opt: _common.OptOut) -> tuple[str, ...]:
    """The rules an opt-out names, or its marker when it names none."""
    return opt.rules or (opt.marker,)


def _configures(
    project: Project, rel: str, row: _common.ExceptionRow, rules: set[str]
) -> bool:
    """Whether a config file holds both one of the row's paths and one of its
    rules (a per-file ignore, a tool's exclude list)."""
    text = project.text(rel)
    if text is None or not any(p.rstrip("/") in text for p in _common.row_paths(row)):
        return False
    plain = text.lower().replace("-", "_")
    return any(re.search(rf"(?<!\w){re.escape(rule)}(?!\w)", plain) for rule in rules)


def rust_lints(row: _common.ExceptionRow, table: LintTable | None) -> dict[str, str]:
    """The Rust lints a row's check cell names, each with the Cargo lints
    table (`clippy` or `rust`) that sets it: its `clippy::` tokens, and its
    whole tokens the lint list holds (`dead_code`)."""
    found = {_common.rule_key(t): "clippy" for t in CLIPPY_TOKEN.findall(row.check)}
    for token in _common.cell_tokens(row):
        key = _common.rule_key(token)
        if table is not None and key in table.defaults:
            found.setdefault(key, "clippy" if key in table.clippy else "rust")
    return found


def is_record(rel: str) -> bool:
    """Whether a file is a record, which the claim and glossary rules don't
    read: a task folder's file or a changelog."""
    return rel.startswith(_common.FULL_TRACK_FOLDERS) or Path(rel).name == CHANGELOG


def markdown_lines(text: str) -> Iterator[tuple[int, str]]:
    """A Markdown file's lines outside fenced code blocks, by line number."""
    fence = ""
    for n, line in enumerate(text.splitlines(), 1):
        marker = FENCE.match(line)
        if marker and not fence:
            fence = marker[1]
        elif marker and marker[1].startswith(fence) and not marker[2].strip():
            fence = ""
        elif not fence:
            yield n, line


def claims(project: Project, lints: Lints) -> list[Finding]:
    """The "Enforced by" lines of the Markdown files that aren't records
    whose backticked names name nothing that exists: a Rust lint that is
    off, a path from the root no tracked file matches, or another name (a
    test, a rule, a command) no file but Markdown holds and no tracked path
    holds as whole segments (a path within a crate, `step/tests.rs`, or a
    folder's name). `<path>:<line>` and `<path>::<item>` name `<path>` when it
    holds a `/` or a `.`, and `<path>:<line>` when `<path>` is a tracked
    top-level file or folder (`Makefile:12`); else `crate::module::item`
    names `item`. "Enforced by" inside a backticked name quotes the claim's
    form: such a name is no name, and a line that holds the words only there
    makes no claim."""
    table = lints.table
    top = {rel.split("/")[0] for rel in project.tracked}
    plain = [
        rel
        for rel in project.tracked
        if project.scanned(rel) and not rel.endswith(MARKDOWN)
    ]

    def problem(name: str) -> str | None:
        key = _common.rule_key(name)
        if table is not None and (key in table.defaults or key in table.groups):
            on = lint_on(key, lints)
            return None if on else f"`{name}` is a lint that is off"
        head, _, number = name.partition(":")
        if "/" in head or "." in head or (head in top and number.isdigit()):
            if head.split("/")[0] in top:
                found = any(_common.covers(head, rel) for rel in project.tracked)
                return None if found else f"no tracked file matches `{name}`"
            whole, held = head, name
        else:
            whole = held = name.split("::")[-1]
        segments = f"/{whole.rstrip('/')}/"
        found = any(segments in f"/{rel}/" for rel in project.tracked) or any(
            held in (project.text(rel) or "") for rel in plain
        )
        return None if found else f"no file but Markdown holds `{name}`"

    findings: list[Finding] = []
    for rel in project.tracked:
        if not rel.endswith(MARKDOWN) or is_record(rel) or not project.scanned(rel):
            continue
        for n, line in enumerate((project.text(rel) or "").splitlines(), 1):
            if CLAIM not in CODE_SPAN.sub("", line):
                continue
            spans = [m.group(2) for m in CODE_SPAN.finditer(line)]
            names = [name for name in spans if CLAIM not in name]
            problems = [p for p in map(problem, names) if p]
            if problems:
                findings.append(
                    Finding(
                        rel,
                        n,
                        "enforced-by",
                        f"the claim names what doesn't exist ({'; '.join(problems)}): "
                        "build the check it names, or reword the claim to what "
                        "enforces the rule.",
                    )
                )
    return findings


def docs_map(project: Project) -> tuple[list[Finding], list[str]]:
    """The docs map's entries that name a key or doc no tracked file matches,
    at the key's line in principles.toml, and a note for each component whose
    source files no key matches. An entry whose key is a glob (with `*`) that
    matches no file maps code not written yet, as a new project's do: a note,
    whatever its docs match."""
    mapping: dict[str, Any] = project.principles.get("docs_map", {})
    lines: dict[str, int] = {}
    inside = False
    principles = project.text(_common.PRINCIPLES) or ""
    for n, line in enumerate(principles.splitlines(), 1):
        entry = DOCS_MAP_KEY.match(line)
        if line.startswith("["):
            inside = line.strip() == "[docs_map]"
        elif inside and entry:
            lines.setdefault(next(g for g in entry.groups() if g is not None), n)

    findings: list[Finding] = []
    notes: list[str] = []
    for key, docs in mapping.items():
        globs = [key, *(str(d) for d in docs)]
        missing = [
            g
            for g in globs
            if not any(_common.matches(rel, [g]) for rel in project.tracked)
        ]
        if key in missing and "*" in key:
            notes.append(
                f"the docs map entry `{key}` matches no tracked file yet: it maps "
                "code not written yet."
            )
            continue
        if not missing:
            continue
        names = ", ".join(f"`{g}`" for g in missing)
        fix = (
            "change `documentation.mappings` with /alpha:update so the entry "
            "names files that exist, or drop it"
            if key in missing
            else f"write the doc the entry names ({names}), or change "
            "`documentation.mappings` with /alpha:update"
        )
        findings.append(
            Finding(
                _common.PRINCIPLES,
                lines.get(key, 1),
                "docs-map",
                f"the docs map entry `{key}` names {names}, and no tracked file "
                f"matches: {fix}.",
            )
        )
    for comp in project.principles.get("components", []):
        sources = [
            rel
            for rel in project.tracked
            if project.scanned(rel) and _common.is_source(rel, comp)
        ]
        if sources and not any(_common.matches(rel, list(mapping)) for rel in sources):
            notes.append(
                f"{comp.get('name')} has no docs mapping: no docs map key matches "
                "its source files, so a change to them never asks for a docs "
                "update; map them with /alpha:update (`documentation.mappings`)."
            )
    return findings, notes


def citations(project: Project) -> list[Finding]:
    """The `docs/...` paths cited in files that aren't Markdown (in a code or
    test file, only on its comment lines) that no tracked file or folder is at
    and git doesn't ignore. A path with a placeholder (`docs/<area>.md`) or
    one git can't judge, as it climbs out (`docs/../x`) or runs through a
    symlink or a submodule, isn't one; principles.toml's paths are the docs
    map's."""
    known = {
        "/".join(parts[:k])
        for parts in (rel.split("/") for rel in project.tracked)
        for k in range(1, len(parts) + 1)
    }
    files = set(project.tracked)

    def unjudged(prefix: str) -> bool:
        """Whether git refuses to judge a path through `prefix`: a symlink,
        ignored or not, or a submodule."""
        path = project.root / prefix
        return os.path.islink(path) or (prefix in files and os.path.isdir(path))

    cited: list[tuple[str, int, str]] = []
    for rel in project.tracked:
        if (
            rel == _common.PRINCIPLES
            or rel.endswith(MARKDOWN)
            or not project.scanned(rel)
        ):
            continue
        code = project.is_code(rel)
        for n, line in enumerate((project.text(rel) or "").splitlines(), 1):
            if code and not line.lstrip().startswith(COMMENT_LEADERS):
                continue
            for m in CITATION.finditer(line):
                if m.end() < len(line) and line[m.end()] in TEMPLATED:
                    continue
                token = m[0].rstrip("./")
                parts = token.split("/")
                if not (
                    token in known
                    or ".." in parts
                    or any(
                        unjudged("/".join(parts[:k])) for k in range(1, len(parts) + 1)
                    )
                ):
                    cited.append((rel, n, token))
    asked = sorted({form for _, _, t in cited for form in (t, f"{t}/")})
    ignored: set[str] = set()
    if asked:
        command = ["check-ignore", "--stdin", "-z"]
        ignored = set(git(project.root, command, "\0".join(asked), (0, 1)).split("\0"))
    return [
        Finding(
            rel,
            n,
            "dead-citation",
            f"`{token}` is cited here, but no tracked file or folder is at that "
            "path: point the citation at the doc that replaced it, or remove the "
            "citation.",
        )
        for rel, n, token in cited
        if token not in ignored and f"{token}/" not in ignored
    ]


def table_rows(project: Project) -> Iterator[tuple[str, int, list[str], list[str]]]:
    """The body rows of the Markdown tables outside fenced blocks, in the
    files that aren't records: each row's file and line, its table's header
    cells and its own cells."""
    for rel in project.tracked:
        if not rel.endswith(MARKDOWN) or not project.scanned(rel) or is_record(rel):
            continue
        header: list[str] = []
        for n, line in markdown_lines(project.text(rel) or ""):
            if not line.startswith("|"):
                header = []
                continue
            cells = [
                c.strip().replace("\\|", "|")
                for c in CELL_BORDER.split(line.strip().strip("|"))
            ]
            if not header:
                header = cells
            elif line.strip("|-: "):
                yield rel, n, header, cells


def glossary(project: Project) -> list[Term]:
    """The rows of every glossary table (a Markdown table whose header starts
    `| Term | Meaning | Avoid |`) in the files the glossary rules read."""
    terms: list[Term] = []
    for rel, n, header, cells in table_rows(project):
        if header[:3] == GLOSSARY:
            term, _, avoid, code = (cells + [""] * 3)[:4]
            words = tuple(w.strip() for w in avoid.split(",") if w.strip())
            names = tuple(m[2] for m in CODE_SPAN.finditer(code))
            terms.append(Term(term, words, names, rel, n))
    return terms


def requirements(project: Project) -> dict[int, Requirement]:
    """The requirement rows, by number, of the tables with a `Test` column in
    the files the id rules read: a row whose first cell is `R<n> (<name>)`,
    the name two or three kebab-case words. The first row of a number wins."""
    found: dict[int, Requirement] = {}
    for rel, n, header, cells in table_rows(project):
        row = REQUIREMENT.fullmatch(cells[0])
        if row and "Test" in header:
            test_cell = (cells + [""] * len(header))[header.index("Test")]
            found.setdefault(
                int(row[1]), Requirement(int(row[1]), row[2], test_cell, rel, n)
            )
    return found


@functools.cache
def _python(
    text: str,
) -> tuple[tuple[tuple[int, str], ...], tuple[tuple[int, str], ...]]:
    """Python's prose (its comments, and the strings that are a statement of
    their own: docstrings) and the names it defines (`def`, `class`, a
    module-level `UPPER_CASE` assignment), read by the tokenizer so a string
    stays a string. A file that stops tokenizing keeps what came before.
    Cached, as each rule that reads prose and names reads every file."""
    prose: list[tuple[int, str]] = []
    names: list[tuple[int, str]] = []
    last: tokenize.TokenInfo | None = None
    statement = (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)
    with contextlib.suppress(tokenize.TokenError, SyntaxError):
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                prose.append((tok.start[0], tok.string))
            if tok.type in (tokenize.COMMENT, tokenize.NL):
                continue
            starts = last is None or last.type in statement
            if tok.type == tokenize.STRING and starts:
                lines = tok.string.split("\n")
                prose += [(tok.start[0] + k, part) for k, part in enumerate(lines)]
            elif tok.type == tokenize.NAME and last and last.string in ("def", "class"):
                names.append((tok.start[0], tok.string))
            elif tok.type == tokenize.NAME and starts and tok.start[1] == 0:
                assigned = UPPER_ASSIGNED.match(tok.line)
                if assigned:
                    names.append((tok.start[0], assigned[0]))
            last = tok
    return tuple(prose), tuple(names)


def prose_lines(path: str, text: str) -> list[tuple[int, str]]:
    """A file's prose by line: Markdown outside fenced blocks, code spans and
    link targets; Python's comments and docstrings; the comments of
    TypeScript, Rust and TOML. Other files have none."""
    suffix = Path(path).suffix
    if suffix == ".py":
        return list(_python(text)[0])
    if suffix in MARKDOWN:
        return [
            (n, LINK_TARGET.sub("]", CODE_SPAN.sub("", line)))
            for n, line in markdown_lines(text)
        ]
    found: list[tuple[int, str]] = []
    lexer, _ = LEXERS.get(suffix, (None, None))
    for m in lexer.finditer(text) if lexer else ():
        if m[0].startswith(COMMENTS):
            first = text.count("\n", 0, m.start()) + 1
            found += [(first + k, part) for k, part in enumerate(m[0].split("\n"))]
    return found


def _masked(lexer: re.Pattern[str], text: str) -> str:
    """The text at its length, its comments as spaces and the inside of its
    literals as NULs between double quotes."""

    def mask(m: re.Match[str]) -> str:
        if m[0].startswith(COMMENTS):
            return " " * len(m[0])
        return f'"{chr(0) * (len(m[0]) - 2)}"'

    return lexer.sub(mask, text)


def defined_names(path: str, text: str) -> list[tuple[int, str]]:
    """The names a file defines, by line: Python's `def`, `class` and
    module-level `UPPER_CASE` assignments; TypeScript's `function`, `class`,
    `interface`, `type`, `enum`, `const`, `let` and `var`; Rust's `fn`,
    `struct`, `enum`, `trait`, `type`, `mod`, `const` and `static`. Comments
    and literals are masked first; TypeScript's `import … from` and
    `export … from` name other code's names and are skipped."""
    suffix = Path(path).suffix
    if suffix == ".py":
        return list(_python(text)[1])
    lexer, defines = LEXERS.get(suffix, (None, None))
    if lexer is None or defines is None:
        return []
    return [
        (text.count("\n", 0, m.start()) + 1, m[1])
        for m in defines.finditer(_masked(lexer, text))
        if m[1]
    ]


def _rust_tests(code: str) -> Iterator[int]:
    """Where the name of each function with a test attribute starts."""
    is_test = False
    for m in RUST_TEST.finditer(code):
        if m[1] and is_test:
            yield m.start(1)
        is_test = not m[1]


def _ts_titles(code: str) -> Iterator[int]:
    """Where the title of each test call starts, after the calls and tables
    before it (`.each([...])`, `.skipIf(...)`)."""
    closes: dict[int, int] = {}
    opened: list[int] = []
    for m in re.finditer(r"[()]", code):
        if m[0] == "(":
            opened.append(m.end())
        elif opened:
            closes[opened.pop()] = m.end()
    for name in TS_TEST.finditer(code):
        at: int | None = name.end()
        while at is not None and (call := TS_CALL.match(code, at)):
            title = TS_TITLE.match(code, call.end())
            if call[1] == '"':
                at = code.find('"', call.end()) + 1 or None
            elif title:
                yield title.end()
                break
            else:
                at = closes.get(call.end())


def named_tests(path: str, text: str) -> list[tuple[int, int]]:
    """The requirement numbers a file's tests are named for, by line: Python's
    `def test_R<n>_…`, Rust's `fn test_r<n>_…` with a test attribute, and a
    TypeScript `it`, `test` or `describe` title that starts with `R<n>` and a
    space."""
    suffix = Path(path).suffix
    if suffix == ".py":
        named = ((n, TEST_OF.match(name)) for n, name in defined_names(path, text))
        return [(n, int(m[1])) for n, m in named if m]
    if suffix not in TEST_LANGUAGES:
        return []
    code = _masked(LEXERS[suffix][0], text)
    rust = suffix == ".rs"
    starts = _rust_tests(code) if rust else _ts_titles(code)
    names = ((RUST_TEST_OF if rust else TITLE_OF).match(text, at) for at in starts)
    return [(text.count("\n", 0, m.start()) + 1, int(m[1])) for m in names if m]


def _forms(word: str) -> Phrase:
    return (word, f"{word}s", f"{word}es")


def _index(phrases: Iterable[Phrase]) -> dict[str, list[Phrase]]:
    """The phrases, empty ones left out, by the forms of their first word."""
    index: dict[str, list[Phrase]] = {}
    for p in filter(None, phrases):
        for form in _forms(p[0]) if len(p) == 1 else p[:1]:
            index.setdefault(form, []).append(p)
    return index


def _held(words: list[str], index: dict[str, list[Phrase]]) -> list[Phrase]:
    """The phrases whose words follow each other in `words`, the last of them
    perhaps plural: `modules` holds `module`, `task steps` holds `task step`."""
    return [
        p
        for i, word in enumerate(words)
        for p in index.get(word, ())
        if i + len(p) <= len(words)
        and all(
            words[i + k] in (_forms(part) if k == len(p) - 1 else (part,))
            for k, part in enumerate(p)
        )
    ]


def _name_words(name: str) -> list[str]:
    """A name's snake_case, kebab-case and camelCase words, lowercased."""
    return [w.lower() for w in NAME_WORD.findall(name)]


def _phrase(text: str) -> Phrase:
    return tuple(PROSE_WORD.findall(text.lower()))


class Usage(NamedTuple):
    """What the files the glossary rules read use: the phrases of the terms,
    each outside its own row, and the names defined there or given to a file or
    folder."""

    terms: set[Phrase]
    names: set[str]


def _worded(
    project: Project, rows: Container[tuple[str, int]]
) -> Iterator[tuple[str, int, list[str], str]]:
    """The words of each file and folder name, prose line and defined name the
    glossary rules read, with its file, its line and the name, which is empty
    for prose. Of the glossary `rows`, the Avoid cell is left out."""
    seen: set[str] = set()
    for rel in project.tracked:
        if not project.scanned(rel) or is_record(rel):
            continue
        parts = rel.split("/")
        for k, part in enumerate(parts, 1):
            path = "/".join(parts[:k]) + ("/" if k < len(parts) else "")
            if path not in seen:
                seen.add(path)
                yield path, 1, _name_words(part), part
        text = project.text(rel) if rel.endswith(READABLE) else None
        for n, line in prose_lines(rel, text) if text else ():
            if (rel, n) in rows:
                cells = CELL_BORDER.split(line)
                line = "|".join(cells[:3] + cells[4:])
            yield rel, n, PROSE_WORD.findall(line.lower()), ""
        for n, name in defined_names(rel, text) if text else ():
            yield rel, n, _name_words(name), name


def _read_names(project: Project, terms: list[Term]) -> tuple[list[Finding], Usage]:
    """`avoided-term` for each prose line and name holding a word a term
    avoids, and what those lines and names use."""
    avoided: dict[Phrase, tuple[str, Term]] = {}
    for t in terms:
        for word in t.avoid:
            avoided.setdefault(_phrase(word), (word, t))
    avoid_index = _index(avoided)
    term_index = _index(_phrase(t.term) for t in terms)
    rows = {(t.file, t.line): t for t in terms}
    findings: list[Finding] = []
    usage = Usage(set(), set())
    for rel, n, words, name in _worded(project, rows):
        row = None if name else rows.get((rel, n))
        own = _phrase(row.term) if row else ()
        usage.terms.update(p for p in _held(words, term_index) if p != own)
        if name:
            usage.names.add(name)
        for p in dict.fromkeys(_held(words, avoid_index)):
            word, t = avoided[p]
            what = (
                f"`{word}`, a word the glossary avoids for `{t.term}` "
                f"({t.file}:{t.line})"
            )
            message = (
                f"the name `{name}` holds {what}: rename it with `{t.term}`."
                if name
                else f"{what}, is written here: write `{t.term}` instead."
            )
            findings.append(Finding(rel, n, "avoided-term", message))
    return findings, usage


def _unrealized(project: Project, terms: list[Term], usage: Usage) -> list[Finding]:
    """`glossary-claim` at each row whose code names nothing the project
    defines or tracks, or whose term nothing outside its row uses."""
    findings: list[Finding] = []
    for t in terms:
        missing = [
            name
            for name in t.code
            if name not in usage.names
            and not any(f"/{name.strip('/')}/" in f"/{rel}/" for rel in project.tracked)
        ]
        if missing:
            names = ", ".join(f"`{name}`" for name in missing)
            findings.append(
                Finding(
                    t.file,
                    t.line,
                    "glossary-claim",
                    f"the glossary gives {names} as the code of `{t.term}`, and the "
                    "project defines no such name and tracks no such path: name "
                    "the code that realizes the term, or drop it from the row.",
                )
            )
        if _phrase(t.term) not in usage.terms:
            findings.append(
                Finding(
                    t.file,
                    t.line,
                    "glossary-claim",
                    f"the glossary's `{t.term}` is used by no prose and no name "
                    "outside its row: use it where its concept is meant, or drop "
                    "the row.",
                )
            )
    return findings


def vocabulary(project: Project) -> list[Finding]:
    """Without a glossary, nothing. With one, `avoided-term` for each prose
    line, defined name, file and folder name holding a word a term avoids (a
    glossary row's own Avoid cell aside), and `glossary-claim` at a row whose
    code names nothing the project defines or tracks, or whose term no prose
    or name outside its row uses."""
    terms = glossary(project)
    if not terms:
        return []
    findings, usage = _read_names(project, terms)
    return findings + _unrealized(project, terms, usage)


def _names(path: str, files: Iterable[str]) -> bool:
    """Whether the path is one of the files', which may leave out its first
    folders, as below a `tests/` its doc names."""
    return any(f"/{file}".endswith(f"/{path}") for file in files)


def _untested(
    project: Project, found: dict[int, Requirement], tested: dict[int, set[str]]
) -> list[Finding]:
    """`untested-requirement` at each row no test is named for, unless its Test
    cell says so. Where the cell names test files, each must hold one; a tracked
    file `named_tests` reads no tests in is taken at its word. Code with a space
    is a command unless a tracked file has that path."""
    unread = [p for p in project.tracked if not p.endswith(TEST_LANGUAGES)]
    findings: list[Finding] = []
    for r in found.values():
        if NOT_TESTED_YET.fullmatch(r.test_cell):
            continue
        spans = (m[2].partition("::")[0] for m in CODE_SPAN.finditer(r.test_cell))
        named = [
            path
            for path in spans
            if Path(path).suffix and (" " not in path or _names(path, project.tracked))
        ]
        missing = [
            path
            for path in named
            if not _names(path, itertools.chain(tested[r.number], unread))
        ]
        if not missing and (named or tested[r.number]):
            continue
        files = ", ".join(f"`{path}`" for path in missing)
        which = f" in {files}, which its Test cell names" if missing else ""
        findings.append(
            Finding(
                r.file,
                r.line,
                "untested-requirement",
                f"R{r.number} ({r.name}) has no test{which}: name one for it "
                f"(`test_R{r.number}_<words>` in Python, `test_r{r.number}_<words>` "
                f"in Rust, a TypeScript title that starts with `R{r.number} `), or "
                "correct its Test cell: the test files' paths, `planned` until there "
                "is a test, or `Checked by: review`. The cells of "
                "docs/alpha/specification.md come from alpha's answers: change the "
                "requirement's `test` with `/alpha:update requirements`, and the row "
                "by hand where that leaves it as it was.",
            )
        )
    return findings


def requirement_ids(project: Project) -> list[Finding]:
    """Without named requirements, nothing. With them, `dead-id` for each
    requirement id cited (a whole word `R<n>` or `R<n>.<m>` in prose, or one a
    test is named for) that names no requirement, or whose `(<name>)` after it
    isn't that requirement's name, and `_untested`'s findings. A test counts in
    a test file or, in Rust, also in the `mod tests` of a source file."""
    found = requirements(project)
    if not found:
        return []
    where = ", ".join(sorted({r.file for r in found.values()}))
    components = project.principles.get("components", [])
    tested: dict[int, set[str]] = {number: set() for number in found}
    findings: list[Finding] = []
    for rel in project.tracked:
        if not project.scanned(rel) or is_record(rel) or not rel.endswith(READABLE):
            continue
        text = project.text(rel) or ""
        in_tests = any(_common.is_test(rel, c) for c in components) or (
            rel.endswith(".rs") and project.is_code(rel)
        )
        cited = [
            (n, m[0], m[1])
            for n, line in prose_lines(rel, text)
            for m in CITED_ID.finditer(line)
        ]
        named = named_tests(rel, text)
        cited += [(n, f"R{number}", None) for n, number in named]
        if in_tests:
            for _, number in named:
                tested.setdefault(number, set()).add(rel)
        for n, cited_id, name in dict.fromkeys(cited):
            number = cited_id.partition(" ")[0][1:]
            meant = found.get(int(number)) if number.isdigit() else None
            if "." in number:
                problem = (
                    f"`{cited_id}` is a numbered id, and requirement ids are "
                    "`R<n> (<name>)`: cite the requirement it became by its id"
                )
            elif meant is None:
                problem = (
                    f"`{cited_id}` is cited here, but no requirement in {where} "
                    "has that number: cite one that exists, or add its row; for a "
                    "requirement you dropped, delete the citation or rename the test; "
                    "if it isn't a requirement id, write it as code in Markdown, or "
                    "excuse it with an Exceptions row for `consistency/dead-id`"
                )
            elif name and name != meant.name:
                problem = (
                    f"`{cited_id}` is cited here, but R{number} is "
                    f"`R{number} ({meant.name})` at {meant.file}:{meant.line}: "
                    "cite it by that name or cite the requirement meant; a second "
                    "requirement row needs a number of its own"
                )
            else:
                continue
            findings.append(Finding(rel, n, "dead-id", problem + "."))
    return findings + _untested(project, found, tested)


def row_lint_findings(line: int, rust: dict[str, str], lints: Lints) -> list[Finding]:
    """`lint-off` at an Exceptions row for each of the Rust lints it names that
    is off."""
    if not lints.judged:
        return []
    findings: list[Finding] = []
    for key, tool in rust.items():
        if lint_on(key, lints):
            continue
        shown = f"clippy::{key}" if tool == "clippy" else key
        remove = "remove the opt-out and the row"
        if key in LISTED:
            fix = (
                f"list what it forbids under `{key.replace('_', '-')}` in "
                f"clippy.toml, or {remove}"
            )
        elif lints.manifest:
            fix = (
                f"turn it on in `[{lints.section}.{tool}]` of `{lints.manifest}` "
                f'(`{key} = "warn"`), or {remove}'
            )
        else:
            fix = f"this project tracks no Cargo.toml to turn it on in, so {remove}"
        findings.append(
            Finding(
                _common.CONTRIBUTING,
                line,
                "lint-off",
                f"`{shown}` is off, so the opt-out the row excuses suppresses "
                f"nothing: {fix}.",
            )
        )
    return findings


def row_findings(
    project: Project, numbered: list[tuple[int, _common.ExceptionRow]], lints: Lints
) -> list[Finding]:
    """At each Exceptions row, the first that holds: `exception-path` for paths
    no tracked file matches, `exception-unbacked` when no opt-out there and no
    config file names its rules, or `row_lint_findings`."""
    configs = [
        rel
        for rel in project.tracked
        if project.scanned(rel)
        and not rel.endswith(_common.PROSE_SUFFIXES)
        and Path(rel).name not in (MANIFEST, *CLIPPY_CONFIGS)
        and not project.is_code(rel)
    ]
    findings: list[Finding] = []
    for line, row in numbered:
        paths = _common.row_paths(row)
        missing = [
            path
            for path in paths
            if not any(_common.covers(path, rel) for rel in project.tracked)
        ]
        if missing:
            names = ", ".join(f"`{path}`" for path in missing)
            drop = "the row" if missing == paths else "it from the row"
            findings.append(
                Finding(
                    _common.CONTRIBUTING,
                    line,
                    "exception-path",
                    f"the row's path {names} matches no tracked file: remove "
                    f"{drop}, or add its code first.",
                )
            )
            continue
        rust = rust_lints(row, lints.table)
        rules = _common.row_rules(row) | set(rust)
        if not rules:
            continue
        covered = [rel for rel in project.tracked if _common.rows_for([row], rel)]
        backed = any(
            _common.names_rule(row, rule)
            for rel in covered
            for opt in project.opt_outs(rel)
            for rule in _named(opt)
        ) or any(_configures(project, rel, row, rules) for rel in configs)
        if backed:
            findings += row_lint_findings(line, rust, lints)
            continue
        path_cell, check_cell = _common.row_cells(row)[:2]
        findings.append(
            Finding(
                _common.CONTRIBUTING,
                line,
                "exception-unbacked",
                f"the row excuses {check_cell} in {path_cell}, but no "
                "opt-out there and no config file names it: add the opt-out "
                "to the code, or remove the row.",
            )
        )
    return findings


def opt_out_findings(
    project: Project, rows: list[_common.ExceptionRow]
) -> list[Finding]:
    """`opt-out-without-row` at each opt-out in the code whose rules the
    Exceptions rows for its file don't all name."""
    findings: list[Finding] = []
    for rel in filter(project.is_code, project.tracked):
        for opt in project.opt_outs(rel):
            excusing = _common.rows_for(rows, rel)
            missing = [
                rule
                for rule in _named(opt)
                if not any(_common.names_rule(r, rule) for r in excusing)
            ]
            if missing:
                names = ", ".join(f"`{rule}`" for rule in missing)
                findings.append(
                    Finding(
                        rel,
                        opt.line,
                        "opt-out-without-row",
                        f"{names} suppressed here without an Exceptions row: add a "
                        f"row to {_common.CONTRIBUTING} naming `{rel}` and {names} "
                        "with the reason, or remove the opt-out.",
                    )
                )
    return findings


def scan(root: Path) -> tuple[list[Finding], list[str]]:
    """The findings no Exceptions row excuses, by file and line, and the notes."""
    principles = read_principles(root)
    project = Project(root, principles, tracked_files(root), {}, {})
    numbered = numbered_rows(project.text(_common.CONTRIBUTING) or "")
    rows = [row for _, row in numbered]
    lints, findings = read_lints(project)
    findings += row_findings(project, numbered, lints)
    findings += opt_out_findings(project, rows)
    findings += claims(project, lints)
    mapped, notes = docs_map(project)
    findings += mapped + citations(project) + vocabulary(project)
    findings += requirement_ids(project)
    kept = [
        f
        for f in findings
        if not any(
            f.rule in EXCUSE.findall(row.check)
            for row in _common.rows_for(rows, f.file)
        )
    ]
    return sorted(kept, key=lambda f: (f.file, f.line, f.rule)), notes


def main() -> None:
    _common.check_python(1)
    try:
        findings, notes = scan(Path.cwd())
    except ConsistencyError as e:
        print(f"consistency: {e}", file=sys.stderr)
        sys.exit(1)
    for f in findings:
        print(f"{f.file}:{f.line}: consistency/{f.rule}: {f.message}")
    for note in notes:
        print(f"note: {note}")
    sys.exit(1 if findings else 0)


if __name__ == "__main__":
    main()
