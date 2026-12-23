from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from posixpath import relpath
from typing import TYPE_CHECKING, Any, cast

from alpha.baseline import CHECKS_DIR, Baseline, baseline_from_data, checked_pattern
from alpha.defaults import USER_RECIPES, DefaultsError, locate_source
from alpha.repo_checks import Check, Runs
from alpha.validate import AnswersError, obj, unmatchable

if TYPE_CHECKING:
    from alpha.answers import Component

RECIPES_DIR = Path(__file__).resolve().parents[2] / "recipes"
# Each component check, in the order CI runs it, with why a baseline can't
# hold its findings ("" when one can).
COMPONENT_STEPS = {
    "setup": "setup installs the toolchain; it isn't a check of the code",
    "format_check": "formatting is fixed once, in one commit, instead of baselined",
    "lint": "",
    "typecheck": "",
    "structure": "",
    "test": "",
}
BASELINABLE = tuple(step for step, why in COMPONENT_STEPS.items() if not why)
_PR: frozenset[Runs] = frozenset({"pr"})
_STOP_PR: frozenset[Runs] = frozenset({"stop", "pr"})
_AT_STOP = frozenset({"typecheck", "structure"})


@dataclass(frozen=True)
class CiSetup:
    steps: list[dict[str, Any]]
    env: dict[str, str]


@dataclass(frozen=True)
class StackRule:
    id: str
    rule: str


@dataclass(frozen=True)
class Workspace:
    """What a stack's components share in a monorepo: files
    at the repository root, written once, and each member's own files."""

    root_templates: dict[str, str]
    member_templates: dict[str, str]
    member_ignores: list[str]
    # A rule here replaces the recipe's rule of the same id for a member, and a
    # command the recipe's command of the same step.
    rules: list[StackRule]
    commands: dict[str, str]
    # Whether the components share it only once one of them calls another.
    only_with_calls: bool
    # The dependencies only a member has, each with its reason.
    why: dict[str, str]


@dataclass(frozen=True)
class ComponentEdges:
    """The import contracts of a component that may not import every sibling
    of its stack, or whose packages may not all import each other: `check` runs
    before the recipe's structure command, `setup` after its setup command (""
    when the check needs nothing more), and `why` names the tools only they
    run, each with its reason. `check` gets the component as `${name}`, those
    siblings as `${unlisted}` and the folder of alpha's checks as `${checks}`."""

    setup: str
    check: str
    why: dict[str, str]

    def added_to(
        self, commands: Mapping[str, str], c: Mapping[str, Any], unlisted: Sequence[str]
    ) -> dict[str, str]:
        """The commands of component `c`, which may not import `unlisted`."""
        values = {
            "name": c["name"],
            "unlisted": " ".join(unlisted),
            "checks": relpath(CHECKS_DIR, c["path"]),
        }
        check = _VAR.sub(lambda m: values.get(m[1], m[0]), self.check)
        structure = [check, commands.get("structure", "")]
        return {
            **commands,
            "setup": " && ".join(filter(None, [commands["setup"], self.setup])),
            "structure": " && ".join(filter(None, structure)),
        }


@dataclass(frozen=True)
class DependencyTool:
    """A tool a locked dependency needs, pinned in mise.toml to the version
    the component's lock holds: `tool` names its [why] line, `mise` its spec."""

    tool: str
    mise: str


@dataclass(frozen=True)
class Complexity:
    """How the review brief measures the functions of a component's changed
    files, as they are and as they were. `command` gets the files as `{files}`
    and as `{folder}` the nearest folder, from the component's up, with one of
    the `config` files other than `.gitignore`, else the component's.
    `pattern`, matched per line, has `file`, `line` and `rule` groups; a line
    with no rule names a file the tool can't parse. `config` lists the files
    the tool reads its settings from, copied beside the older text."""

    command: str
    pattern: str
    config: list[str]


@dataclass(frozen=True)
class Recipe:
    stack: str
    bootstrap: list[str]
    commands: dict[str, str]
    lockfiles: list[str]
    manifests: list[str]
    source_globs: list[str]
    test_globs: list[str]
    exclude_globs: list[str]
    allow: list[str]
    templates: dict[str, str]
    ignores: list[str]
    dependabot: str
    why: dict[str, str]
    ci: CiSetup
    proven: bool
    rules: list[StackRule]
    # Optional: the command that writes a coverage report, and the report path
    # (relative to the component). A stack with both gets a diff coverage check.
    coverage: str = ""
    coverage_report: str = ""
    workspace: Workspace | None = None
    # How each step's findings read, for a baseline; keyed by step.
    baselines: Mapping[str, Baseline] = field(default_factory=lambda: {})
    # File names whose folder the adoption survey lists as a candidate.
    detect: tuple[str, ...] = ()
    # Runs an existing repo's own tools: no templates or
    # bootstrap of its own, proven on the repo's code.
    adopted: bool = False
    # The folders its package manager or build fills, each with the file that
    # marks one ("" when the name is enough): ignored at any depth, and never
    # read by the Stop checks when git doesn't ignore them.
    dependency_folders: Mapping[str, str] = field(default_factory=lambda: {})
    # Keyed by the locked dependency's package name.
    dependency_tools: Mapping[str, DependencyTool] = field(default_factory=lambda: {})
    # None for a stack whose tools don't measure single files.
    complexity: Complexity | None = None
    # None for a stack without import contracts between its components.
    component_edges: ComponentEdges | None = None


@dataclass(frozen=True)
class Origin:
    """Where a recipe comes from, which decides what it may hold.
    `template_dir` is the folder of a kit's or the user's recipe, None for a
    drafted one. `generated`: its project is already generated, maybe before
    actions had to be pinned to a commit SHA. `checkout` is an alpha checkout
    older than the plugin, whose recipe replaces the plugin's."""

    template_dir: Path | None
    generated: bool = False
    checkout: Path | None = None


class RecipeError(AnswersError):
    pass


COMMAND_KEYS = (*COMPONENT_STEPS, "format", "format_file", "lint_file", "run")
OPTIONAL_COMMANDS = frozenset({"structure", "run"})
_RECIPE_KEYS = frozenset(
    {
        "stack",
        "proven",
        "bootstrap",
        "commands",
        "complexity",
        "component_edges",
        "lockfiles",
        "manifests",
        "source_globs",
        "test_globs",
        "exclude_globs",
        "ignores",
        "dependency_folders",
        "dependency_tools",
        "allow",
        "why",
        "ci",
        "dependabot",
        "templates",
        "files",
        "rules",
        "coverage",
        "coverage_report",
        "vars",
        "workspace",
        "baseline",
        "detect",
        "adopted",
        "extends",
        "adopt",
    }
)
_STEP_KEYS = frozenset({"uses", "version", "with", "name", "id", "env"})
# Dependabot's package-ecosystem values (its config schema, 2026-10).
DEPENDABOT_ECOSYSTEMS = frozenset(
    {
        "bazel",
        "bun",
        "bundler",
        "cargo",
        "composer",
        "conda",
        "deno",
        "devcontainers",
        "docker",
        "docker-compose",
        "dotnet-sdk",
        "elm",
        "github-actions",
        "gitsubmodule",
        "gomod",
        "gradle",
        "helm",
        "julia",
        "maven",
        "mix",
        "nix",
        "npm",
        "nuget",
        "opentofu",
        "pip",
        "pre-commit",
        "pub",
        "rust-toolchain",
        "sbt",
        "swift",
        "terraform",
        "uv",
        "vcpkg",
    }
)
_RESERVED = (".git", ".claude", ".github")
_ALLOW = re.compile(r"Bash\(([A-Za-z0-9_.-]+)((?: [A-Za-z0-9_.=/-]+)*):\*\)")
_ACTION = re.compile(r"[\w.-]+/[\w.-]+(/[\w./-]+)?@(v\d+(\.\d+){0,2}|[0-9a-f]{40})")
_SHA_ACTION = re.compile(r"[\w.-]+/[\w.-]+(/[\w./-]+)?@[0-9a-f]{40}")
_RULE_ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_TEMPLATE_NAMES = "name|slug|members|root|module"
_TEMPLATE_VALUE = re.compile(
    rf"(?<!\$)\$(?:\{{({_TEMPLATE_NAMES})\}}|({_TEMPLATE_NAMES})\b)"
)
_VAR = re.compile(r"\$\{([a-z][a-z0-9_]*)\}")
_VAR_NAME = re.compile(r"[a-z][a-z0-9_]*")
# `${dir}` is the component's folder in a CI step, `${checks}` and `${unlisted}`
# are ComponentEdges'; the rest fill templates.
_RESERVED_VARS = frozenset({"dir", "checks", "unlisted", *_TEMPLATE_NAMES.split("|")})


def matches(path: str, globs: list[str]) -> bool:

    def parts(p: list[str], g: list[str]) -> bool:
        if not g:
            return not p
        if g[0] == "**":
            return any(parts(p[k:], g[1:]) for k in range(len(p) + 1))
        return bool(p) and fnmatch.fnmatchcase(p[0], g[0]) and parts(p[1:], g[1:])

    return any(parts(path.split("/"), glob.split("/")) for glob in globs)


def _fail(where: str, problem: str, fix: str) -> RecipeError:
    return RecipeError(f"{where}: {problem}. {fix}")


def _texts(value: object, where: str, *, globs: bool = False) -> list[str]:
    if not isinstance(value, list):
        raise _fail(where, "must be a list", "Write it as a JSON list of strings")
    out: list[str] = []
    for i, item in enumerate(cast("list[object]", value)):
        here = f"{where}[{i}]"
        if not isinstance(item, str) or not item.strip():
            raise _fail(here, "must be non-empty text", "Remove it or fill it in")
        _one_line(item, here)
        if globs and unmatchable(item):
            raise _fail(
                here,
                f"{item!r} must be relative to the component folder",
                'Write e.g. "src/**" or "Cargo.lock": no leading "/" or "./", no '
                'trailing "/", no ".." or "//"',
            )
        if not globs and item.startswith("/"):
            raise _fail(here, f"{item!r} starts with /", "Make it relative")
        out.append(item)
    return out


def _one_line(text: str, where: str) -> None:
    """Commands, globs and reasons land in one line of .gitignore, a shell
    or a Markdown table, where a line break would split them."""
    if "\n" in text or "\r" in text:
        raise _fail(where, f"{text!r} has a line break", "Write it on one line")


def _plain(value: object) -> bool:
    if isinstance(value, bool | int | str):
        return not isinstance(value, float)
    if isinstance(value, list):
        return all(_plain(v) for v in cast("list[object]", value))
    if isinstance(value, dict):
        items = cast("dict[object, object]", value).items()
        return all(isinstance(k, str) and _plain(v) for k, v in items)
    return False


def _unknown(
    keys: object, allowed: frozenset[str] | tuple[str, ...], where: str
) -> None:
    extra = sorted(
        str(k) for k in cast("dict[object, object]", keys) if k not in allowed
    )
    if extra:
        raise _fail(
            where,
            f"unknown {'key' if len(extra) == 1 else 'keys'} {', '.join(extra)}",
            f"Use only: {', '.join(sorted(allowed))}",
        )


def _first_word(command: str) -> str:
    words = [w for w in command.split() if "=" not in w]
    return words[0] if words else ""


def _writable(value: object) -> bool:
    """Whether a UTF-8 file, and a command line or path, can hold its text:
    JSON may also carry NUL and half of a surrogate pair."""
    if isinstance(value, str):
        return not any(c == "\0" or "\ud800" <= c <= "\udfff" for c in value)
    if isinstance(value, list):
        return all(_writable(v) for v in cast("list[object]", value))
    if isinstance(value, dict):
        items = cast("dict[object, object]", value).items()
        return all(_writable(k) and _writable(v) for k, v in items)
    return True


def _required(data: Mapping[str, Any], key: str, where: str) -> object:
    if key not in data:
        raise _fail(f"{where}.{key}", "is missing", f'Add "{key}"')
    return data[key]


def _flag(data: Mapping[str, Any], key: str, where: str) -> bool:
    value = data.get(key, False)
    if not isinstance(value, bool):
        raise _fail(f"{where}.{key}", "must be true or false", "Use true or false")
    return value


def _mapping(value: object, where: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise _fail(where, "must be an object of text values", 'Write e.g. {"a": "b"}')
    data = cast("dict[object, object]", value)
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
        raise _fail(where, "must map text to text", 'Write e.g. {"a": "b"}')
    return cast("dict[str, str]", data)


def _reasons(value: object, where: str) -> dict[str, str]:
    why = _mapping(value, where)
    for tool, reason in why.items():
        _one_line(tool, where)
        _one_line(reason, f"{where}.{tool}")
    return why


def _rules(value: object, where: str) -> list[StackRule]:
    if not isinstance(value, list):
        raise _fail(
            where, "must be a list", 'Write e.g. [{"id": "no-x", "rule": "Don\'t x."}]'
        )
    rules: list[StackRule] = []
    for i, item in enumerate(cast("list[object]", value)):
        here = f"{where}[{i}]"
        if not isinstance(item, dict):
            raise _fail(here, "must be an object", 'Write {"id": "…", "rule": "…"}')
        data = cast("dict[str, object]", item)
        _unknown(data, ("id", "rule"), here)
        rule_id, text = data.get("id"), data.get("rule")
        if not isinstance(rule_id, str) or not _RULE_ID.fullmatch(rule_id):
            raise _fail(
                f"{here}.id",
                f"{rule_id!r} isn't a lowercase id with hyphens",
                'Write e.g. "typed-boundaries"',
            )
        if any(r.id == rule_id for r in rules):
            raise _fail(f"{here}.id", f"{rule_id!r} is used twice", "Rename one")
        if not isinstance(text, str) or not text.strip():
            raise _fail(f"{here}.rule", "must be non-empty text", "Write the rule")
        _one_line(text, f"{here}.rule")
        rules.append(StackRule(id=rule_id, rule=text))
    return rules


def _baselines(
    value: object, where: str, commands: Mapping[str, str]
) -> dict[str, Baseline]:
    if not isinstance(value, dict):
        raise _fail(where, "must be an object", "Key each entry by its step, e.g. lint")
    out: dict[str, Baseline] = {}
    for step, entry in cast("dict[str, object]", value).items():
        here = f"{where}.{step}"
        if COMPONENT_STEPS.get(step):
            raise _fail(
                here, f"can't be baselined: {COMPONENT_STEPS[step]}", "Remove it"
            )
        if step not in BASELINABLE:
            raise _fail(
                here,
                "isn't a step a baseline can hold",
                f"Use one of: {', '.join(BASELINABLE)}",
            )
        if not commands.get(step):
            raise _fail(
                here,
                f"is set, but commands.{step} is empty",
                f"Give commands.{step}, or remove this entry",
            )
        file_slot = step == "lint" and bool(commands.get("lint_file"))
        out[step] = baseline_from_data(entry, here, _fail, file_slot=file_slot)
    return out


_GLOB_CHARS = frozenset("*?[]{}")


def _expanded(data: Mapping[str, Any], where: str) -> Mapping[str, Any]:
    """The recipe with each `${name}` of its `vars` table filled in, so a
    value several commands share (a dated toolchain) is written once."""
    if "vars" not in data:
        return data
    names = _mapping(data["vars"], f"{where}.vars")
    for name, text in names.items():
        if not _VAR_NAME.fullmatch(name) or name in _RESERVED_VARS:
            raise _fail(
                f"{where}.vars",
                f"{name!r} isn't a free lowercase name",
                "Use lowercase letters, digits and underscores, and none of: "
                f"{', '.join(sorted(_RESERVED_VARS))}",
            )
        _one_line(text, f"{where}.vars.{name}")

    def fill(value: object) -> object:
        if isinstance(value, str):
            return _VAR.sub(lambda m: names.get(m.group(1), m.group(0)), value)
        if isinstance(value, list):
            return [fill(v) for v in cast("list[object]", value)]
        if isinstance(value, dict):
            return {k: fill(v) for k, v in cast("dict[str, object]", value).items()}
        return value

    return {k: v if k == "vars" else fill(v) for k, v in data.items()}


def _template_paths(templates: Mapping[str, str], where: str) -> None:
    for rel in templates:
        if unmatchable(rel):
            raise _fail(
                where,
                f"{rel!r} isn't a path inside the component",
                'Use relative paths like "tests/setup.sh"',
            )
        if rel.split("/")[0] in _RESERVED:
            raise _fail(
                where,
                f"{rel!r} is inside {rel.split('/')[0]}/, which belongs to git, "
                "alpha or its CI",
                "Leave it out; alpha writes those files itself",
            )


def _template_files(value: object, where: str, folder: Path) -> dict[str, str]:
    """The text of each template a kit recipe names, by the path it renders to."""
    names = _mapping(value, where)
    return {rel: (folder / name).read_text() for rel, name in names.items()}


def _templates(
    data: Mapping[str, Any], where: str, folder: Path | None, adopted: bool
) -> dict[str, str]:
    """`folder` holds a kit recipe's template files; a drafted recipe has the
    text itself."""
    if folder is not None and "files" in data:
        templates = _template_files(data["files"], f"{where}.files", folder)
    else:
        raw = (
            data.get("templates", {})
            if adopted
            else _required(data, "templates", where)
        )
        templates = _mapping(raw, f"{where}.templates")
    if not templates and not adopted:
        raise _fail(
            f"{where}.templates", "is empty", "Give the manifest and a setup test"
        )
    _template_paths(templates, f"{where}.templates")
    return templates


def _needs_setup_test(
    templates: Mapping[str, str], test_globs: list[str], where: str
) -> None:
    if not any(matches(rel, test_globs) for rel in templates):
        raise _fail(
            where,
            "has no setup test (no template matches test_globs)",
            "Add a test that checks the toolchain itself, e.g. tests/setup.<ext>",
        )


def _workspace(value: object, where: str, folder: Path | None) -> Workspace:
    if folder is None:
        raise _fail(
            where,
            "is set, but only a kit recipe shares a workspace",
            "Remove it; each component of a drafted recipe is a package of its own",
        )
    if not isinstance(value, dict):
        raise _fail(where, "must be a table", "Give files and member_files")
    data = cast("dict[str, object]", value)
    keys = (
        "files",
        "member_files",
        "member_ignores",
        "rules",
        "commands",
        "only_with_calls",
        "why",
    )
    _unknown(data, keys, where)
    only_with_calls = _flag(data, "only_with_calls", where)
    read: dict[str, dict[str, str]] = {}
    for key in ("files", "member_files"):
        names = _required(data, key, where)
        read[key] = _template_files(names, f"{where}.{key}", folder)
        if not read[key]:
            raise _fail(f"{where}.{key}", "is empty", "Name its templates")
        _template_paths(read[key], f"{where}.{key}")
    return Workspace(
        root_templates=read["files"],
        member_templates=read["member_files"],
        member_ignores=_texts(
            data.get("member_ignores", []), f"{where}.member_ignores"
        ),
        rules=_rules(data.get("rules", []), f"{where}.rules"),
        commands=_member_commands(data.get("commands", {}), f"{where}.commands"),
        only_with_calls=only_with_calls,
        why=_reasons(data.get("why", {}), f"{where}.why"),
    )


def _component_edges(value: object, where: str, kit: bool) -> ComponentEdges | None:
    if value is None:
        return None
    if not kit:
        raise _fail(
            where,
            "is set, but only a kit recipe has import contracts",
            "Remove it; alpha doesn't write this recipe's tool configs",
        )
    if not isinstance(value, dict):
        raise _fail(where, "must be a table", "Give check and why")
    data = cast("dict[str, object]", value)
    _unknown(data, ("setup", "check", "why"), where)
    texts = _mapping({k: data.get(k, "") for k in ("setup", "check")}, where)
    for key, text in texts.items():
        _one_line(text, f"{where}.{key}")
    if not texts["check"].strip():
        raise _fail(
            f"{where}.check",
            "is missing",
            "Write the command that checks a component's import contract",
        )
    return ComponentEdges(**texts, why=_reasons(data.get("why", {}), f"{where}.why"))


def _member_commands(value: object, where: str) -> dict[str, str]:
    commands = _mapping(value, where)
    _unknown(commands, COMMAND_KEYS, where)
    for step, command in commands.items():
        _one_line(command, f"{where}.{step}")
        if not command.strip():
            raise _fail(
                f"{where}.{step}", "is empty", "Remove it to keep the recipe's own"
            )
    return commands


def _file_names(value: object, where: str, fix: str) -> list[str]:
    names = _texts(value, where)
    for i, name in enumerate(names):
        if "/" in name or set(name) & _GLOB_CHARS:
            raise _fail(f"{where}[{i}]", f"{name!r} isn't a plain file name", fix)
    return names


def _detect(value: object, where: str) -> tuple[str, ...]:
    if not isinstance(value, dict):
        raise _fail(where, "must be an object", 'Write {"markers": ["Cargo.toml"]}')
    data = cast("dict[str, object]", value)
    _unknown(data, ("markers",), where)
    fix = 'Name the file itself, e.g. "Cargo.toml": its folder is the component'
    return tuple(_file_names(data.get("markers", []), f"{where}.markers", fix))


def _complexity(value: object, where: str) -> Complexity | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise _fail(where, "must be an object", "Give command, pattern and config")
    data = cast("dict[str, object]", value)
    _unknown(data, ("command", "pattern", "config"), where)
    texts = _mapping({k: data.get(k, "") for k in ("command", "pattern")}, where)
    for key, text in texts.items():
        _one_line(text, f"{where}.{key}")
    if "{files}" not in texts["command"]:
        raise _fail(
            f"{where}.command", "doesn't say where the files go", "Put {files} in it"
        )
    groups = ("file", "line", "rule")
    fix = 'Name the file itself, e.g. "ruff.toml": it is copied from every folder'
    return Complexity(
        command=texts["command"],
        pattern=checked_pattern(texts["pattern"], f"{where}.pattern", _fail, groups),
        config=_file_names(data.get("config", []), f"{where}.config", fix),
    )


def _dependency_folders(value: object, where: str) -> dict[str, str]:
    folders = _mapping(value, where)
    for name, marker in folders.items():
        _one_line(name, where)
        _one_line(marker, f"{where}.{name}")
        names = [name, marker] if marker else [name]
        if any(not n or "/" in n or set(n) & _GLOB_CHARS for n in names):
            raise _fail(
                f"{where}.{name}",
                "must map a folder's plain name to a plain file name",
                'Write e.g. {"target": "CACHEDIR.TAG"}, or "" for the file when '
                "the folder's name is enough",
            )
    return folders


def _dependency_tools(
    value: object, where: str, why: Mapping[str, str]
) -> dict[str, DependencyTool]:
    example = '{"insta": {"tool": "cargo-insta", "mise": "aqua:mitsuhiko/insta"}}'
    if not isinstance(value, dict):
        raise _fail(where, "must be an object", f"Write e.g. {example}")
    out: dict[str, DependencyTool] = {}
    for dependency, entry in cast("dict[str, object]", value).items():
        here = f"{where}.{dependency}"
        _one_line(dependency, where)
        data = _mapping(entry, here)
        _unknown(data, ("tool", "mise"), here)
        for key in ("tool", "mise"):
            if not data.get(key, "").strip():
                raise _fail(f"{here}.{key}", "is missing", f"Write e.g. {example}")
            _one_line(data[key], f"{here}.{key}")
        if data["tool"] not in why:
            raise _fail(
                f"{here}.tool",
                f"{data['tool']!r} has no [why] line",
                f"Add {data['tool']} to [why] with the reason the project needs it",
            )
        out[dependency] = DependencyTool(tool=data["tool"], mise=data["mise"])
    return out


def _commands(value: object, where: str, adopted: bool) -> dict[str, str]:
    if not isinstance(value, dict):
        raise _fail(where, "must be an object", "List each step's command")
    data = cast("dict[str, object]", value)
    _unknown(data, COMMAND_KEYS, where)
    # An adopted repo may have no tests: a step of the compliance plan adds them.
    needed = ("setup",) if adopted else ("setup", "test")
    commands: dict[str, str] = {}
    for key in COMMAND_KEYS:
        here = f"{where}.{key}"
        if key not in data and key in OPTIONAL_COMMANDS:
            commands[key] = ""
            continue
        if key not in data:
            raise _fail(here, "is missing", 'Add it; use "" when the stack has none')
        command = data[key]
        if not isinstance(command, str):
            raise _fail(here, "must be text", "Write the shell command")
        _one_line(command, here)
        if key in needed and not command.strip():
            raise _fail(
                here, "is empty", "Every stack needs a setup and a test command"
            )
        if key in ("format_file", "lint_file") and command and "{file}" not in command:
            raise _fail(here, "doesn't say where the file goes", "Put {file} in it")
        commands[key] = command
    return commands


def _pinned(uses: object, where: str, stack: str, origin: Origin) -> None:
    """Refuses an action that isn't pinned to a full commit SHA; one a project
    was generated with may still name a release tag."""
    pin = _ACTION if origin.generated else _SHA_ACTION
    if isinstance(uses, str) and pin.fullmatch(uses):
        return
    problem = f"uses {uses!r}, which isn't pinned to a full commit SHA"
    if origin.checkout is not None:
        raise _fail(
            where,
            problem,
            f"The alpha checkout at {origin.checkout} is older than the plugin, and "
            f"its {stack} recipe replaces the plugin's. Update it (git -C "
            f"{origin.checkout} pull) or unset ALPHA_SOURCE, then retry",
        )
    raise _fail(
        where,
        problem,
        "Pin it to the commit SHA of the latest release tag "
        "(`git ls-remote https://github.com/<owner>/<repo> "
        "refs/tags/<tag>`, the peeled `^{}` line for an annotated tag) "
        "as owner/repo@<40 hex digits>, and put the tag in `version`",
    )


def _ci_step(value: object, where: str, stack: str, origin: Origin) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _fail(where, "must be an object", 'Write {"uses": "owner/repo@v1"}')
    step = cast("dict[str, Any]", value)
    _unknown(step, _STEP_KEYS, where)
    if not _plain(step):
        raise _fail(
            where,
            "has a value that isn't text, a whole number or true/false",
            "Write every value as text (quote numbers like versions)",
        )
    _pinned(step.get("uses"), where, stack, origin)
    version = step.get("version")
    if version is None and not origin.generated:
        raise _fail(
            where,
            "has no `version`",
            'Add the release tag the SHA belongs to, e.g. "version": "v4.2.1"',
        )
    if version is not None:
        if not isinstance(version, str):
            raise _fail(where, "`version` must be text", "Write the release tag")
        _one_line(version, f"{where}.version")
    return step


def _ci(value: object, where: str, stack: str, origin: Origin) -> CiSetup:
    if not isinstance(value, dict):
        raise _fail(where, "must be an object", 'Write {"steps": [], "env": {}}')
    data = cast("dict[str, object]", value)
    _unknown(data, ("steps", "env"), where)
    steps = data.get("steps", [])
    if not isinstance(steps, list):
        raise _fail(f"{where}.steps", "must be a list", "List GitHub Actions steps")
    return CiSetup(
        steps=[
            _ci_step(step, f"{where}.steps[{i}]", stack, origin)
            for i, step in enumerate(cast("list[object]", steps))
        ],
        env=_mapping(data.get("env", {}), f"{where}.env"),
    )


def _dependabot(value: object, where: str) -> str:
    if not isinstance(value, str):
        raise _fail(where, "must be text", 'Name the ecosystem, or ""')
    if value and value not in DEPENDABOT_ECOSYSTEMS:
        raise _fail(
            where,
            f"{value!r} isn't a Dependabot ecosystem",
            f'Use one of: {", ".join(sorted(DEPENDABOT_ECOSYSTEMS))}, or ""',
        )
    return value


def _coverage(data: Mapping[str, Any], where: str) -> tuple[str, str]:
    """The command that writes the coverage report, and the report's path:
    both, or neither."""
    command = data.get("coverage", "")
    report = data.get("coverage_report", "")
    for key, value in (("coverage", command), ("coverage_report", report)):
        if not isinstance(value, str):
            raise _fail(f"{where}.{key}", "must be text", 'Write it, or "" for none')
        _one_line(value, f"{where}.{key}")
    if bool(command) != bool(report):
        missing = "coverage_report" if command else "coverage"
        raise _fail(
            f"{where}.{missing}",
            "is empty but its pair is set",
            "Give both the coverage command and the report path it writes, or neither",
        )
    if report and unmatchable(report):
        raise _fail(
            f"{where}.coverage_report",
            f"{report!r} must be relative to the component folder",
            'Write e.g. "coverage.xml"',
        )
    return command, report


def _allow(rules: list[str], where: str, commands: Sequence[str]) -> None:
    """Refuses a permission rule that isn't narrow, or that names a tool none
    of the recipe's commands run."""
    tools = {_first_word(c) for c in commands if c}
    for i, rule in enumerate(rules):
        found = _ALLOW.fullmatch(rule)
        if found is None or found.group(1) not in tools:
            raise _fail(
                f"{where}[{i}]",
                f"{rule!r} isn't a narrow rule for one of the recipe's own tools",
                f"Write Bash(<tool> <args>:*) for a tool its commands use "
                f"({', '.join(sorted(tools))}), e.g. Bash({sorted(tools)[0]} test:*)",
            )


def recipe_from_data(
    stack: str, data: Mapping[str, Any], where: str, origin: Origin
) -> Recipe:
    """The recipe, its sections read in the order their problems are reported."""
    _unknown(data, _RECIPE_KEYS, where)
    for key, value in data.items():
        if not _writable(value):
            raise _fail(
                f"{where}.{key}",
                "holds a character no file can hold (NUL, or half of an emoji)",
                "Remove it",
            )
    if "adopt" in data and origin.template_dir is None:
        raise _fail(
            f"{where}.adopt",
            "is set, but only a kit recipe has commands for the repos that adopt it",
            "Remove it",
        )
    data = _expanded(data, where)
    adopted = _flag(data, "adopted", where)
    if "extends" in data and not adopted:
        raise _fail(
            f"{where}.extends",
            "is set on a recipe that isn't adopted",
            'Only an adopted recipe extends a kit one: add "adopted": true, or '
            "remove extends",
        )
    bootstrap = _texts(_required(data, "bootstrap", where), f"{where}.bootstrap")
    if adopted and bootstrap:
        raise _fail(
            f"{where}.bootstrap",
            "must be empty in an adopted recipe: adopting a repo doesn't install "
            "tools into it",
            "Remove the commands; adding a missing tool is a step of the "
            "compliance plan",
        )
    commands = _commands(
        _required(data, "commands", where), f"{where}.commands", adopted
    )
    lists = {
        key: _texts(_required(data, key, where), f"{where}.{key}", globs=key != "allow")
        for key in (
            "lockfiles",
            "manifests",
            "source_globs",
            "test_globs",
            "exclude_globs",
            "allow",
        )
    }
    ignores = _texts(_required(data, "ignores", where), f"{where}.ignores")
    why = _reasons(_required(data, "why", where), f"{where}.why")
    ci = _ci(_required(data, "ci", where), f"{where}.ci", stack, origin)
    dependabot = _dependabot(
        _required(data, "dependabot", where), f"{where}.dependabot"
    )
    coverage, coverage_report = _coverage(data, where)
    proven = _flag(data, "proven", where)
    folder = None if origin.template_dir is None else origin.template_dir / stack
    templates = _templates(data, where, folder, adopted)
    workspace = (
        _workspace(data["workspace"], f"{where}.workspace", folder)
        if "workspace" in data
        else None
    )
    if workspace is not None:
        _needs_setup_test(
            workspace.member_templates,
            lists["test_globs"],
            f"{where}.workspace.member_files",
        )
    if not adopted:
        _needs_setup_test(templates, lists["test_globs"], f"{where}.templates")
    _allow(lists["allow"], f"{where}.allow", [*bootstrap, *commands.values()])
    return Recipe(
        stack=stack,
        bootstrap=bootstrap,
        commands=commands,
        lockfiles=lists["lockfiles"],
        manifests=lists["manifests"],
        source_globs=lists["source_globs"],
        test_globs=lists["test_globs"],
        exclude_globs=lists["exclude_globs"],
        allow=lists["allow"],
        templates=templates,
        ignores=ignores,
        dependabot=dependabot,
        why=why,
        ci=ci,
        proven=proven,
        rules=_rules(data.get("rules", []), f"{where}.rules"),
        coverage=coverage,
        coverage_report=coverage_report,
        workspace=workspace,
        baselines=_baselines(data.get("baseline", {}), f"{where}.baseline", commands),
        detect=_detect(data.get("detect", {}), f"{where}.detect"),
        adopted=adopted,
        dependency_folders=_dependency_folders(
            data.get("dependency_folders", {}), f"{where}.dependency_folders"
        ),
        dependency_tools=_dependency_tools(
            data.get("dependency_tools", {}), f"{where}.dependency_tools", why
        ),
        complexity=_complexity(data.get("complexity"), f"{where}.complexity"),
        component_edges=_component_edges(
            data.get("component_edges"),
            f"{where}.component_edges",
            kit=folder is not None,
        ),
    )


# What an adopted recipe takes from the kit recipe it extends: not what
# installs or writes into the repo (bootstrap and its reasons, templates) nor
# coverage, which needs a plugin the repo may not have.
_INHERITED = (
    "lockfiles",
    "manifests",
    "source_globs",
    "test_globs",
    "exclude_globs",
    "ignores",
    "dependency_folders",
    "allow",
    "ci",
    "dependabot",
)


def adopted_data(entry: Mapping[str, Any], kit: Mapping[str, Any]) -> dict[str, Any]:
    """An adopted recipe's entry over the kit recipe it extends.
    A step whose command the entry changes drops the kit's baseline reader for
    it, which reads the kit's tool; a changed `lint_file` drops the lint
    reader too, whose `file_command` runs the kit's. A changed `lint` drops
    the complexity command, which runs the kit's lint tool."""
    merged: dict[str, Any] = {k: kit[k] for k in _INHERITED if k in kit}
    merged.update({"bootstrap": [], "why": {}, "templates": {}})
    # The kit's [adopt] variants: commands that keep alpha's own folder out
    # of a repo whose tool configs don't exclude it, and rules for what alpha
    # doesn't write there.
    adopt = cast("dict[str, Any]", kit.get("adopt", {}))
    rules = {rule["id"]: rule for rule in adopt.get("rules", [])}
    merged["rules"] = [rules.get(rule["id"], rule) for rule in kit.get("rules", [])]
    kit_commands = {
        **cast("dict[str, str]", kit.get("commands", {})),
        **cast("dict[str, str]", adopt.get("commands", {})),
    }
    commands = {**kit_commands, **cast("dict[str, str]", entry.get("commands", {}))}
    variants = cast("dict[str, dict[str, Any]]", adopt.get("baseline", {}))
    readers: dict[str, Any] = {}
    for step, reader in cast("dict[str, Any]", kit.get("baseline", {})).items():
        if commands.get(step) != kit_commands.get(step):
            continue
        if step == "lint" and commands.get("lint_file") != kit_commands.get(
            "lint_file"
        ):
            continue  # its file_command runs the kit's lint_file
        readers[step] = {**cast("dict[str, Any]", reader), **variants.get(step, {})}
    readers.update(cast("dict[str, Any]", entry.get("baseline", {})))
    if "complexity" in kit and commands.get("lint") == kit_commands.get("lint"):
        merged["complexity"] = kit["complexity"]
    combined = ("commands", "baseline", "vars")
    merged.update({k: v for k, v in entry.items() if k not in combined})
    merged["commands"] = commands
    merged["vars"] = {**kit.get("vars", {}), **entry.get("vars", {})}
    if readers:
        merged["baseline"] = readers
    return merged


def _check_adopt(stack: str, kit: Mapping[str, Any], where: str) -> None:
    """Adopts the recipe with nothing changed, once the [adopt] table has the
    shape that takes."""
    adopt = obj(kit["adopt"], where)
    _unknown(adopt, ("commands", "baseline", "rules"), where)
    obj(adopt.get("commands", {}), f"{where}.commands")
    _rules(adopt.get("rules", []), f"{where}.rules")
    for step, reader in obj(adopt.get("baseline", {}), f"{where}.baseline").items():
        obj(reader, f"{where}.baseline.{step}")
    recipe_from_data(stack, adopted_data({"adopted": True}, kit), where, Origin(None))


def kit_dirs() -> list[Path]:
    dirs: list[Path] = []
    try:
        source = locate_source(RECIPES_DIR.parent, os.environ, Path.home())
    except DefaultsError:
        source = None
    if source is not None and source.checkout:
        checkout = source.path / "recipes"
        if checkout.is_dir() and checkout.resolve() != RECIPES_DIR.resolve():
            dirs.append(checkout)
    dirs.append(RECIPES_DIR)
    if source is not None and source.user is not None:
        mine = source.user / USER_RECIPES
        if mine.is_dir():
            dirs.append(mine)
    return dirs


def _kit_recipe(stack: str) -> tuple[dict[str, Any], Recipe] | None:
    """The first of the kit's and the user's recipes for the stack: its TOML
    as written, and the recipe read from it."""
    for folder in kit_dirs():
        path = folder / f"{stack}.toml"
        if path.is_file():
            try:
                data = tomllib.loads(path.read_text())
                bundled = (RECIPES_DIR / f"{stack}.toml").is_file()
                older = bundled and folder.resolve() != RECIPES_DIR.resolve()
                origin = Origin(folder, checkout=folder.parent if older else None)
                recipe = recipe_from_data(stack, data, str(path), origin)
                if "adopt" in data:
                    _check_adopt(stack, data, f"{path}.adopt")
            except AnswersError as e:
                raise RecipeError(str(e), file=str(path)) from None
            except (tomllib.TOMLDecodeError, UnicodeDecodeError, OSError) as e:
                raise RecipeError(
                    f"{path}: can't be read ({e}). Fix it, or remove the "
                    f"{stack} recipe from {folder}, then retry.",
                    file=str(path),
                ) from None
            return data, recipe
    return None


class RecipeBook:
    def __init__(self, drafted: Mapping[str, Recipe] | None = None) -> None:
        self.drafted: dict[str, Recipe] = dict(drafted or {})

    def kit_stacks(self) -> list[str]:
        return sorted({p.stem for d in kit_dirs() for p in d.glob("*.toml")})

    def data(self, stack: str) -> dict[str, Any]:
        """A kit recipe's TOML as written, for an adopted recipe to extend."""
        found = _kit_recipe(stack)
        if found is None:
            raise RecipeError(
                f'No kit recipe "{stack}" to extend. Use one of: '
                f"{', '.join(self.kit_stacks())}, or leave out extends and write the "
                "whole recipe."
            )
        return found[0]

    def get(self, stack: str) -> Recipe:
        found = _kit_recipe(stack)
        if found is not None:
            return found[1]
        if stack in self.drafted:
            return self.drafted[stack]
        raise RecipeError(
            f'No recipe for stack "{stack}". Use one of: '
            f"{', '.join(self.kit_stacks())}, or draft one with the stack-recipe "
            "skill."
        )


def load_recipe(stack: str) -> Recipe:
    return RecipeBook().get(stack)


def render_template(text: str, values: Mapping[str, str]) -> str:
    """The template with `$name`, `$slug`, `$members`, `$root` and `$module`
    filled in; one the caller has no value for stays as written."""
    return _TEMPLATE_VALUE.sub(
        lambda m: values.get(m.group(1) or m.group(2), m.group(0)), text
    )


def component_checks(comp: Mapping[str, Any], recipe: Recipe) -> list[Check]:
    """The component's checks in the order CI runs them, each step with a
    command; `comp["commands"]` already runs a baselined one through the
    ratchet."""
    commands: Mapping[str, str] = comp["commands"]
    return [
        Check(
            id=step,
            scope="component",
            command=commands[step],
            folder=comp["path"],
            runs=_STOP_PR if step in _AT_STOP else _PR,
            reader=recipe.baselines.get(step),
            unbaselined=why,
        )
        for step, why in COMPONENT_STEPS.items()
        if commands.get(step)
    ]


def module_name(slug: str, name: str) -> str:
    """The import name of the project `<slug>-<name>`, as uv derives it: a run
    of hyphens is one underscore."""
    return re.sub("-+", "_", f"{slug}-{name}")


def package_module(name: str) -> str:
    """The import name of the package at `name` in a Python component: `src/`
    is on the import path, not a package."""
    return name.removeprefix("src/").replace("/", ".")


def render_component(
    component: Component,
    project_slug: str,
    recipe: Recipe | None = None,
    *,
    member: bool = False,
) -> dict[str, str]:
    """The component's own files; `member` when it shares its stack's
    workspace, whose root is the repository's."""
    recipe = recipe or load_recipe(component.stack)
    base = Path(component.path)
    templates = recipe.templates
    values = {"name": component.name, "slug": project_slug}
    if member:
        assert recipe.workspace is not None  # only its members are rendered so
        templates = recipe.workspace.member_templates
        values["root"] = "/".join(".." for _ in base.parts)
        values["module"] = module_name(project_slug, component.name)
    return {
        (base / render_template(relpath, values)).as_posix(): render_template(
            text, values
        )
        for relpath, text in templates.items()
    }


def render_workspace(
    recipe: Recipe, members: list[str], project_slug: str
) -> dict[str, str]:
    """The files at the repository root that the stack's members share;
    `members` are their folders."""
    assert recipe.workspace is not None  # only a stack with members gets here
    listed = ", ".join(json.dumps(path) for path in members)
    values = {"slug": project_slug, "members": listed}
    return {
        relpath: render_template(text, values)
        for relpath, text in recipe.workspace.root_templates.items()
    }


def merged_recipe(entry: Mapping[str, Any]) -> Mapping[str, Any]:
    """A drafted or adopted recipe with what it takes from the kit recipe it
    extends."""
    base = entry.get("extends")
    return entry if base is None else adopted_data(entry, RecipeBook().data(base))


def recipe_hash(entry: Mapping[str, Any]) -> str:
    """Changes with any edit of the recipe, and with what `alpha recipe try`
    runs from the kit recipe it extends: each check's command and baseline."""
    data: dict[str, Any] = dict(entry)
    if entry.get("extends") is not None:
        merged = _expanded(merged_recipe(entry), "recipe")
        checks = [
            [merged["commands"].get(step), merged.get("baseline", {}).get(step)]
            for step in COMPONENT_STEPS
        ]
        data = {"entry": data, "checks": checks}
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


# A recipe's proof: its hash when `alpha recipe try` proved it, kept in the
# project's gitignored state, never in a committed file.
PROOFS = ".claude/alpha/state/proofs.json"


def read_proofs(project: Path) -> dict[str, str]:
    try:
        data: object = json.loads((project / PROOFS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): str(v) for k, v in cast(dict[object, object], data).items()}


def record_proof(project: Path, stack: str, data: Mapping[str, Any]) -> None:
    proofs = {**read_proofs(project), stack: recipe_hash(data)}
    path = project / PROOFS
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(proofs, indent=2, sort_keys=True) + "\n")
