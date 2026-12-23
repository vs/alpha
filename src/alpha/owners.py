"""Who owns each file alpha writes, how a sync treats it and how purge takes
it out (spec, Rule 3 and the Files by owner table)."""

import re
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Literal, cast

Owner = Literal["alpha", "shared", "record", "working", "user"]
Sync = Literal["replace", "merge", "settings", "lines", "write", "never"]
PurgeAs = Literal[
    "delete",
    "rendered",
    "markdown",
    "toml-arrays",
    "mise",
    "lines",
    "rule-comments",
    "workflow",
    "settings",
    "keep",
]


@dataclass(frozen=True)
class Row:
    """One row of the table: `pattern` is a path, a folder when it ends in `/`,
    or a file name in any folder after `**/`. Purge deletes a `rendered` path
    only when alpha rendered it."""

    pattern: str
    owner: Owner
    sync: Sync
    purge: PurgeAs


_HOOKS = Row(".claude/alpha/hooks/", "alpha", "replace", "delete")
ROWS: tuple[Row, ...] = (
    _HOOKS,
    Row(".claude/alpha/checks/", "alpha", "replace", "delete"),
    Row(".claude/alpha/githooks/", "alpha", "replace", "delete"),
    Row(".claude/settings.json", "shared", "settings", "settings"),
    Row(".gitignore", "shared", "lines", "lines"),
    Row("CLAUDE.md", "shared", "merge", "markdown"),
    Row("CONTRIBUTING.md", "shared", "merge", "markdown"),
    Row("README.md", "shared", "merge", "markdown"),
    Row("_typos.toml", "shared", "merge", "toml-arrays"),
    Row(".rumdl.toml", "shared", "merge", "toml-arrays"),
    Row("lychee.toml", "shared", "merge", "toml-arrays"),
    Row("mise.toml", "shared", "merge", "mise"),
    Row(".github/workflows/", "shared", "merge", "workflow"),
    Row("**/importlinter.toml", "shared", "merge", "lines"),
    Row("**/.component-edges.cjs", "shared", "merge", "rule-comments"),
    Row("docs/alpha/", "shared", "merge", "rendered"),
    Row(".claude/alpha/", "record", "write", "delete"),
    Row(".claude/alpha/state/", "working", "never", "delete"),
    Row(".claude/alpha/notes/", "working", "never", "delete"),
)
_KEEPS_THE_USERS = ("settings", "lines")
_COPIED_SKILL_OR_AGENT = re.compile(r"\.claude/(?:skills/[^/]+/SKILL|agents/[^/]+)\.md")


def _matches(pattern: str, path: str) -> bool:
    if pattern.startswith("**/"):
        return PurePosixPath(path).name == pattern.removeprefix("**/")
    return path.startswith(pattern) if pattern.endswith("/") else path == pattern


def alpha_files(copies: Collection[str], rendered: Collection[str]) -> set[str]:
    """The paths of alpha's own files: the kit's `copies`, and the skills and
    agents the kit copied into the render alpha last committed (`rendered`,
    empty without one), so one the kit has since retired is still alpha's to
    delete. A component's files under `.claude/skills/` stay shared."""
    return {
        *copies,
        *(p for p in rendered if _COPIED_SKILL_OR_AGENT.fullmatch(p)),
    }


def row_of(path: str, alphas: Collection[str], preexisting: Collection[str]) -> Row:
    """The row `path` falls under. `alphas`: alpha's own files wherever they
    are (`alpha_files`). A path in `preexisting` is the user's, unless it is in
    a folder of alpha's own, where an alpha removed by hand left it: a sync
    never writes the user's but merges entries or lines into it, and purge
    cleans it but never deletes it. Otherwise the longest pattern that matches
    wins, and a path none matches is a shared file that merges."""
    row = max(
        (r for r in ROWS if _matches(r.pattern, path)),
        key=lambda r: len(r.pattern),
        default=Row(path, "shared", "merge", "keep"),
    )
    if row.owner == "alpha":
        return row
    if path in alphas:
        row = Row(path, "alpha", "replace", "delete")
    if path not in preexisting:
        return row
    return Row(
        path,
        "user",
        row.sync if row.sync in _KEEPS_THE_USERS else "never",
        "keep" if row.purge in ("delete", "rendered") else row.purge,
    )


def is_alpha_hook(entry: object) -> bool:
    """Whether a Claude Code hook entry runs one of alpha's hook scripts: the
    entries of `.claude/settings.json` that are alpha's."""
    return isinstance(entry, dict) and _HOOKS.pattern in str(
        cast("dict[str, object]", entry).get("command", "")
    )
