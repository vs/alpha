"""alpha purge: alpha out of a project, in one commit (spec,
R18 (purge-removes-alpha)).

Everything is planned in memory first: the files to delete, and for each kept
file alpha wrote an edit that removes only what points at alpha. The result is
scanned, and a kept file that still names a removed path stops purge before
anything is written. Then purge switches the hooks off, writes, drops alpha's
git refs and commits exactly the paths it changed.
"""

import dataclasses
import json
import os
import re
import shlex
import shutil
import tomllib
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any, cast
from urllib.parse import unquote

from alpha import VERSION, rendered, toml_write
from alpha.answers import Answers, parse_answers
from alpha.apply import full_render
from alpha.defaults import Source, load_defaults
from alpha.generate import (
    GenerateError,
    copied_files,
    load_project_principles,
    project_book,
    read_text,
    render_project,
)
from alpha.gitops import UPDATE_STATE, status_paths, update_waiting
from alpha.hooks_wiring import (
    HOOKS_STATE,
    hook_files,
    hooks_off,
    hooks_on,
    marked_block,
    unmarked_calls,
)
from alpha.merge import strip_alpha_hooks
from alpha.owners import ROWS, Row, alpha_files, row_of
from alpha.principles import build_principles
from alpha.records import (
    ADOPTION_JSON,
    PROJECT_JSON,
    chained,
    file_to_fix,
    read_installed,
    read_record,
)
from alpha.registry import load_registry
from alpha.render.claude_settings import render_settings
from alpha.render.docs import CHAIN_BEGIN, CHAIN_END
from alpha.repo_checks import repo_checks
from alpha.shell import git, literal
from alpha.status import CHAIN_STATE, SETTINGS
from alpha.validate import AnswersError

DOCS = "docs/alpha/"
DELETED_FOLDERS = tuple(
    row.pattern for row in ROWS if row.purge in ("delete", "rendered")
)
REVIEW_NOTES = "refs/notes/alpha-review"
RATCHET = re.compile(
    r"python3 (?:\.\./)*\.claude/alpha/checks/ratchet\.py ([\w:.-]+)"
    r"( --coverage| --file \{file\})?"
)
CRATE_EDGES = re.compile(
    r"python3 (?:\.\./)*\.claude/alpha/checks/crate_edges\.py [\w -]+ && "
)
_FENCE = re.compile(r"^\s*(```|~~~)")
_HEADING = re.compile(r"^(#{1,6}) ")
_LINK = re.compile(
    r"\]\(\s*<?([^)\s>#?]+)"
    r"|^ {0,3}\[[^\]]+\]:\s*<?([^\s>#?]+)"
    r'|\bhref="([^"#?]+)'
)


@dataclass(frozen=True)
class Removed:
    """What purge takes away, for telling which lines point at it, and the
    files and folders it keeps in `docs/alpha/`, which a line may name."""

    paths: frozenset[str]
    skills: tuple[str, ...]
    agents: tuple[str, ...]
    kept: tuple[str, ...] = ()

    def named_in(self, text: str) -> bool:
        flat = text.replace("\\", "")  # a regex in a tool config escapes its dots
        for path in self.kept:
            if path in flat:
                flat = re.sub(rf"{re.escape(path)}(?![\w-]|\.\w)", "kept", flat)
        if "/alpha:" in flat or any(d in flat for d in DELETED_FOLDERS):
            return True
        if text.strip() in (CHAIN_BEGIN, CHAIN_END):
            return True
        if any(p in flat for p in self.paths):
            return True
        for skill in self.skills:
            if re.search(rf"\b{re.escape(skill)} skill\b", flat) or re.search(
                rf"(?<![\w/.-])/{re.escape(skill)}\b", flat
            ):
                return True
        return any(
            re.search(rf"\b{re.escape(agent)} agent\b", flat)
            or ("-" in agent and re.search(rf"\b{re.escape(agent)}\b", flat))
            for agent in self.agents
        )


class Uncleanable(GenerateError):
    """A kept file still points at what purge removes."""


# --- pure removers, one per kind of kept file ---


def _fenced(lines: list[str]) -> list[bool]:
    inside = False
    flags: list[bool] = []
    for line in lines:
        if _FENCE.match(line):
            flags.append(True)
            inside = not inside
        else:
            flags.append(inside)
    return flags


def _without_empty_fences(lines: list[str]) -> list[str]:
    out: list[str] = []
    for line in lines:
        if (
            _FENCE.match(line)
            and out
            and _FENCE.match(out[-1])
            and line.strip()
            in (
                "```",
                "~~~",
            )
        ):
            out.pop()
            continue
        out.append(line)
    return out


def _without_empty_headings(lines: list[str]) -> list[str]:
    while True:
        fenced = _fenced(lines)
        heads = [
            (i, len(m.group(1)))
            for i, line in enumerate(lines)
            if not fenced[i] and (m := _HEADING.match(line))
        ]
        level_at = dict(heads)
        empty = None
        for i, level in heads:
            j = next((k for k in range(i + 1, len(lines)) if lines[k].strip()), None)
            if j is None or (j in level_at and level_at[j] <= level):
                empty = i
                break
        if empty is None:
            return lines
        lines = lines[:empty] + lines[empty + 1 :]


def _squeezed(lines: list[str]) -> str:
    out: list[str] = []
    for line in lines:
        if not line.strip() and (not out or not out[-1].strip()):
            continue
        out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return "\n".join(out) + "\n"


def clean_markdown(text: str, removed: Removed, checks: tuple[str, ...] = ()) -> str:
    """Lines that name alpha, table rows of removed `checks`, and the code
    blocks and headings left empty, out of a Markdown file."""
    rows = tuple(f"| {c} |" for c in checks)
    lines = [
        line
        for line in text.splitlines()
        if not removed.named_in(line) and not line.startswith(rows or ("\0",))
    ]
    return _squeezed(_without_empty_headings(_without_empty_fences(lines)))


def clean_lines(text: str, removed: Removed) -> str:
    """Lines that name alpha out of a file of independent lines (.gitignore)."""
    kept = [
        line for line in text.splitlines(keepends=True) if not removed.named_in(line)
    ]
    return "".join(kept)


_RULE_COMMENT = re.compile(r'^[ \t]*comment:\s*"[^"\n]*",\r?\n', re.MULTILINE)


def clean_rule_comments(text: str, removed: Removed) -> str:
    """The comments naming alpha out of dependency-cruiser's rules, each a whole
    property, whether or not its text has a line of its own."""
    return _RULE_COMMENT.sub(
        lambda m: "" if removed.named_in(m.group()) else m.group(), text
    )


def _clean_array_line(line: str, keep: Callable[[str], bool]) -> str:
    """A one-line `key = [...]` with the entries `keep` rejects taken out; the
    line as it was when it isn't one."""
    try:
        data = tomllib.loads(line)
    except tomllib.TOMLDecodeError:
        return line
    if len(data) != 1:
        return line
    key, value = next(iter(data.items()))
    if not isinstance(value, list):
        return line
    items = cast(list[object], value)
    kept = [v for v in items if not isinstance(v, str) or keep(v)]
    return line if kept == items else toml_write.dumps({key: kept})


def clean_toml_arrays(text: str, removed: Removed) -> str:
    """Array entries naming alpha out of a tool config's one-line arrays."""
    return "".join(
        _clean_array_line(line, lambda v: not removed.named_in(v))
        if removed.named_in(line)
        else line
        for line in text.splitlines(keepends=True)
    )


_TEXT_CLEANERS = {
    "toml-arrays": clean_toml_arrays,
    "lines": clean_lines,
    "rule-comments": clean_rule_comments,
}

# The secrets check's wrapper scans only the files git lists, so local
# secrets in ignored files (.env) don't fail it; the same pipeline in the
# shell mise runs tasks in keeps that without alpha's script.
SECRET_SCAN = "python3 .claude/alpha/checks/secret_scan.py "
LISTED_FILES = (
    "git rev-parse --git-dir >/dev/null && "
    "git ls-files -z --cached --others --exclude-standard | xargs -0 -r "
)


def unwrapped_secret_scan(text: str) -> str:
    """The secrets task's command without alpha's wrapper script."""
    return re.sub(
        re.escape(SECRET_SCAN) + r'([^"\n]*)',
        lambda m: f"{LISTED_FILES}{m.group(1)} --",
        text,
    )


def without_crate_edges(text: str) -> str:
    """The structure commands without alpha's crate check before them, and a
    list of commands naming once those that are now the same."""

    def cleaned(line: str) -> str:
        kept, dropped = CRATE_EDGES.subn("", line)
        return re.sub(r"(`[^`]+`)(?:, \1)+", r"\1", kept) if dropped else line

    return "".join(map(cleaned, text.splitlines(keepends=True)))


def unratcheted(text: str, plain: Mapping[str, str], where: str) -> str:
    """Each command that ran through alpha's ratchet, back to the plain one."""
    problems: list[str] = []

    def swap(match: re.Match[str]) -> str:
        key = match.group(1) + (match.group(2) or "")
        command = plain.get(key)
        if command is None or any(c in command for c in "\"'\\"):
            problems.append(match.group(0))
            return match.group(0)
        return command

    out = RATCHET.sub(swap, text)
    if problems:
        raise Uncleanable(
            f"{where}: alpha can't put {problems[0]} back to the plain command. "
            "Replace it with the command it checks by hand, then rerun alpha purge."
        )
    return out


def _task_name(header: str) -> str | None:
    match = re.match(r'^\[tasks\.(?:"([^"]+)"|([\w:-]+))\]\s*$', header)
    return (match.group(1) or match.group(2)) if match else None


def clean_mise(text: str, removed: Removed) -> tuple[str, list[str]]:
    """mise.toml without the tasks whose `run` names alpha, nor their names in
    any `depends`; returns the text and the removed task names."""
    blocks: list[list[str]] = [[]]
    for line in text.splitlines(keepends=True):
        if line.startswith("[") and blocks[-1]:
            blocks.append([])
        blocks[-1].append(line)
    gone: list[str] = []
    kept: list[list[str]] = []
    for block in blocks:
        name = _task_name(block[0]) if block else None
        if name is not None:
            try:
                task = tomllib.loads("".join(block[1:]))
            except tomllib.TOMLDecodeError:
                task = {}
            run: object = task.get("run", "")
            runs = cast(list[object], run) if isinstance(run, list) else [run]
            if any(removed.named_in(str(r)) for r in runs):
                gone.append(name)
                continue
        kept.append(block)
    lines = [line for block in kept for line in block]
    out = "".join(
        _clean_array_line(line, lambda v: v not in gone)
        if line.lstrip().startswith("depends")
        else line
        for line in lines
    )
    return out, gone


def clean_workflow(text: str, gone_tasks: list[str]) -> str:
    """A CI workflow without the steps that run a removed mise task."""
    if not gone_tasks:
        return text
    runs = re.compile(
        r"mise run (?:--\S+ )*(?:"
        + "|".join(map(re.escape, gone_tasks))
        + r")(?![\w:-])"
    )
    lines = text.splitlines(keepends=True)
    out: list[str] = []
    i = 0
    while i < len(lines):
        step = re.match(r"^(\s*)- ", lines[i])
        if step is None:
            out.append(lines[i])
            i += 1
            continue
        indent = len(step.group(1))
        j = i + 1
        while j < len(lines):
            rest = lines[j]
            depth = len(rest) - len(rest.lstrip())
            if rest.strip() and depth <= indent:
                break
            j += 1
        block = lines[i:j]
        if not any(runs.search(line) for line in block):
            out += block
        i = j
    return "".join(out)


def clean_settings(
    settings: dict[str, object], alpha_permissions: Mapping[str, list[str]]
) -> dict[str, object]:
    """settings.json without alpha's hook entries and permission rules, and
    without a table left empty."""
    out = dict(settings)
    if "hooks" in out:
        hooks = strip_alpha_hooks(out["hooks"])
        if hooks:
            out["hooks"] = hooks
        else:
            del out["hooks"]
    perms: object = out.get("permissions")
    if isinstance(perms, dict):
        kept: dict[str, object] = {}
        for kind, rules in cast(dict[str, object], perms).items():
            if not isinstance(rules, list):
                kept[kind] = rules
                continue
            left = [
                r
                for r in cast(list[object], rules)
                if r not in alpha_permissions.get(kind, [])
            ]
            if left:
                kept[kind] = left
        if kept:
            out["permissions"] = kept
        else:
            del out["permissions"]
    return out


def leftovers(rel: str, text: str, removed: Removed) -> list[str]:
    """`file:line` of each line in a kept file that names a removed path."""
    flat = dataclasses.replace(removed, skills=(), agents=())
    return [
        f"{rel}:{n}"
        for n, line in enumerate(text.splitlines(), 1)
        if flat.named_in(line)
    ]


# --- the plan ---


@dataclass(frozen=True)
class Purge:
    deletions: tuple[str, ...]  # tracked paths
    edits: Mapping[str, str]
    gone_checks: tuple[str, ...]  # mise tasks removed, as check ids, and crate checks
    plain_checks: tuple[str, ...]  # checks that ran through the ratchet
    kept_docs: tuple[str, ...]  # the names left in docs/alpha/
    subject: str


def _tracked(target: Path) -> list[str]:
    done = git(target, "ls-files", "-z")
    if done.returncode != 0:
        raise GenerateError(
            f"git ls-files failed in {target} ({done.stderr.strip()}). Fix that, "
            "then rerun alpha purge."
        )
    return [p for p in done.stdout.split("\0") if p]


def _kept_docs(target: Path, deletions: Collection[str]) -> tuple[str, ...]:
    """What stays in `docs/alpha/`, files and folders: the task folders and
    whatever else alpha didn't render."""
    files = [
        p.relative_to(target).as_posix()
        for p in (target / DOCS).rglob("*")
        if p.is_symlink() or not p.is_dir()
    ]
    kept = {
        up.as_posix()
        for rel in files
        if rel not in deletions
        for up in (PurePosixPath(rel), *PurePosixPath(rel).parents)
    }
    # A longer path comes before the folders it is in.
    return tuple(sorted((p for p in kept if p.startswith(DOCS)), reverse=True))


def broken_links(target: Path, deletions: Collection[str]) -> list[str]:
    """`file:line` of each link in the project's Markdown to a file or folder
    purge has deleted."""
    gone = {*deletions, *(up.as_posix() for p in deletions for up in Path(p).parents)}
    found: list[str] = []
    for rel in _tracked(target):
        if not rel.endswith(".md") or not (target / rel).is_file():
            continue
        text = (target / rel).read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        for n, (line, fenced) in enumerate(zip(lines, _fenced(lines), strict=True), 1):
            links = [] if fenced else ["".join(x) for x in _LINK.findall(line)]
            to = [
                os.path.normpath(
                    x.lstrip("/") if x.startswith("/") else Path(rel).parent / x
                )
                for x in map(unquote, links)
            ]
            if any(x in gone and not (target / x).exists() for x in to):
                found.append(f"{rel}:{n}")
    return found


def _plain_commands(a: Answers, source: Source) -> dict[str, str]:
    """Each baselined check, with --coverage or --file {file} for those forms,
    mapped to the command it runs without the ratchet."""
    if not a.baselines:
        return {}
    plain = dataclasses.replace(a, baselines=())
    registry = load_registry(source)
    principles = build_principles(
        load_defaults(source), plain, "purge", registry=registry
    )
    by_name = {c["name"]: c for c in principles["components"]}
    stacks = {c.name: c.stack for c in a.components}
    runs = {c.id: c.command for c in repo_checks(plain, principles, registry)}
    out: dict[str, str] = {}
    for check in a.baselines:
        step, _, name = check.partition(":")
        if not name:
            out[check] = runs[check]
            continue
        commands = by_name[name]["commands"]
        # The recipe's own: the ratchet stood in for it alone.
        out[check] = a.book().get(stacks[name]).commands[step]
        if commands.get("lint_file"):
            out[check + " --file {file}"] = commands["lint_file"]
        coverage = a.book().get(stacks[name]).coverage
        if coverage:
            out[check + " --coverage"] = coverage
    return out


def plan(target: Path, plugin_root: Path, source: Source, today: date) -> Purge:
    top = read_record(target, PROJECT_JSON)
    installed = read_installed(target)
    if top is None or installed is None:
        raise GenerateError(
            f"alpha isn't installed in {target}, so there is nothing to purge."
        )
    if (target / UPDATE_STATE).exists():
        raise GenerateError(update_waiting(target, "run purge again"))
    try:
        a = parse_answers(top, target, former=installed.components, proven=False)
    except AnswersError as e:
        then = "then" if e.file else "commit it, then"
        raise GenerateError(
            f"Fix {file_to_fix(e)}, {then} rerun alpha purge: {e}"
        ) from None
    copies = copied_files(plugin_root)
    rendered_paths = set(
        full_render(
            render_project(
                target,
                a,
                load_defaults(source),
                today.year,
                today,
                registry=load_registry(source),
            ),
            copies,
        )[0].texts
    )
    preexisting = set(installed.preexisting)
    base = rendered.find_base(target)
    ours = set(base.texts) if base else set[str]()
    if base is None or installed.kit_version == VERSION:
        # A fresh clone has no last render, and a squash merge can hide one.
        ours |= rendered_paths
    alphas = alpha_files((), ours)
    rows = {p: row_of(p, alphas, preexisting) for p in _tracked(target)}
    deletions = [
        p
        for p, row in rows.items()
        if row.purge == "delete" or (row.purge == "rendered" and p in ours)
    ]
    removed = Removed(
        frozenset(deletions),
        tuple(
            sorted(
                {p.split("/")[2] for p in deletions if p.startswith(".claude/skills/")}
            )
        ),
        tuple(
            sorted({Path(p).stem for p in deletions if p.startswith(".claude/agents/")})
        ),
        _kept_docs(target, deletions),
    )
    plain = _plain_commands(a, source)
    principles = load_project_principles(target)
    cleaned, checks = _cleaned(target, rows, removed, plain, principles)
    deletions += [rel for rel, text in cleaned.items() if text is None]
    edits = {rel: text for rel, text in cleaned.items() if text is not None}
    checks += tuple(
        f"{c['name']}'s calls to other crates"
        for c in principles["components"]
        if CRATE_EDGES.match(c["commands"].get("structure", ""))
    )
    chain = _chain_edit(target)
    if chain is not None:
        edits[chain[0]] = chain[1]
    edits = {
        rel: new
        for rel, new in edits.items()
        if rel in rows and new != read_text(target / rel)
    }
    kept = sorted(
        rel
        for rel in rendered_paths | set(edits)
        if rel not in deletions and not rel.startswith(DELETED_FOLDERS)
    )
    calls = (
        unmarked_calls(hook_files(target)) if chained(target) and chain is None else []
    )
    _refuse_leftovers(target, kept, edits, removed, calls)
    git = cast(dict[str, Any], principles.get("git", {}))
    conventional = git.get("convention", "conventional") == "conventional"
    return Purge(
        tuple(sorted(deletions)),
        edits,
        checks,
        tuple(sorted(check for check in plain if " " not in check)),
        tuple(
            f"{p.removeprefix(DOCS)}{'/' if (target / p).is_dir() else ''}"
            for p in sorted(removed.kept)
            if p.count("/") == DOCS.count("/")
        ),
        "chore: Remove alpha" if conventional else "Remove alpha",
    )


def _cleaned(
    target: Path,
    rows: Mapping[str, Row],
    removed: Removed,
    plain: Mapping[str, str],
    principles: dict[str, Any],
) -> tuple[dict[str, str | None], tuple[str, ...]]:
    """Each tracked file purge keeps, cleaned by the cleaner its row names
    (None for a settings.json with nothing of the user's left, which goes),
    and the repository checks whose mise tasks ran alpha's scripts. A file
    beside the workflows that GitHub doesn't run stays as it is."""
    mise_first = sorted(rows.items(), key=lambda item: item[1].purge != "mise")
    out: dict[str, str | None] = {}
    gone: list[str] = []
    checks: tuple[str, ...] = ()
    for rel, row in mise_first:
        cleaner = row.purge
        if cleaner == "workflow" and not rel.endswith((".yml", ".yaml")):
            cleaner = "keep"
        if (
            cleaner in ("delete", "rendered", "keep")
            or (text := read_text(target / rel)) is None
        ):
            continue
        text = without_crate_edges(text)
        match cleaner:
            case "mise":
                out[rel], gone = _purged_mise(rel, text, removed, plain)
                checks = tuple(t.removeprefix("check:") for t in gone)
            case "markdown":
                out[rel] = clean_markdown(
                    text, removed, checks if rel == "CONTRIBUTING.md" else ()
                )
            case "toml-arrays" | "lines" | "rule-comments":
                out[rel] = _TEXT_CLEANERS[cleaner](text, removed)
            case "workflow":
                out[rel] = clean_workflow(unratcheted(text, plain, rel), gone)
            case "settings":
                out[rel] = _purged_settings(
                    target, rel, text, principles, own=row.owner == "user"
                )
    return out, checks


def _purged_mise(
    rel: str, text: str, removed: Removed, plain: Mapping[str, str]
) -> tuple[str, list[str]]:
    """mise.toml with alpha's tasks gone and the ratcheted and wrapped
    commands plain, and the tasks it removed."""
    kept = unwrapped_secret_scan(unratcheted(text, plain, rel))
    out, gone = clean_mise(kept, removed)
    dangling = _dangling_depends(out, gone)
    if dangling:
        raise Uncleanable(
            f"{rel} still lists {', '.join(dangling)} under a `depends` alpha "
            "couldn't rewrite (it isn't on one line), so purge wrote nothing. "
            "Remove those names from it by hand, then rerun alpha purge."
        )
    return out, gone


def _purged_settings(
    target: Path, rel: str, text: str, principles: dict[str, Any], *, own: bool
) -> str | None:
    """settings.json without alpha's entries; None when nothing is left and the
    file wasn't the repo's own before the adoption."""
    try:
        settings: object = json.loads(text)
    except ValueError:
        settings = None
    if not isinstance(settings, dict):
        raise Uncleanable(
            f"{rel} isn't a JSON object, so alpha can't take its entries "
            "out. Fix its JSON, then rerun alpha purge."
        )
    perms = cast(
        dict[str, list[str]],
        render_settings(principles, project_book(target))["permissions"],
    )
    if own:
        perms = _without_own_rules(target, perms)
    cleaned = clean_settings(cast(dict[str, object], settings), perms)
    return json.dumps(cleaned, indent=2) + "\n" if cleaned or own else None


def _refuse_leftovers(
    target: Path,
    kept: list[str],
    edits: Mapping[str, str],
    removed: Removed,
    calls: list[str],
) -> None:
    """Stop purge when a file it keeps still points at what it removes."""
    problems = calls + [
        found
        for rel in kept
        for found in leftovers(
            rel,
            edits[rel] if rel in edits else (read_text(target / rel) or ""),
            removed,
        )
    ]
    if problems:
        raise Uncleanable(
            "alpha can't take out every pointer to what purge removes, so it wrote "
            f"nothing. Remove these lines by hand, then rerun alpha purge: "
            f"{', '.join(problems)}"
        )


def _chain_edit(target: Path) -> tuple[str, str] | None:
    """The hook manager's file that holds alpha's marked call, without it."""
    if not chained(target):
        return None
    for hook in hook_files(target):
        lines = (read_text(hook.path) or "").splitlines(keepends=True)
        block = marked_block(lines)
        if block is not None:
            return hook.rel, "".join(lines[: block[0]] + lines[block[1] + 1 :])
    return None


def _dangling_depends(text: str, gone: list[str]) -> list[str]:
    """The removed tasks a `depends` still lists."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return []
    tasks = cast(dict[str, Any], data.get("tasks", {}))
    return sorted(
        {
            str(name)
            for task in tasks.values()
            if isinstance(task, dict)
            for name in cast(
                list[object], cast(dict[str, Any], task).get("depends", [])
            )
            if str(name) in gone
        }
    )


def _without_own_rules(
    target: Path, perms: dict[str, list[str]]
) -> dict[str, list[str]]:
    """alpha's permission rules less the ones the repo's own settings.json had
    when the adoption surveyed it."""
    plan = read_record(target, ADOPTION_JSON) or {}
    survey = cast(dict[str, Any], plan.get("survey", {}))
    head = cast(dict[str, Any], survey.get("git", {})).get("head")
    if not isinstance(head, str):
        return perms
    done = git(target, "show", f"{head}:{SETTINGS}")
    try:
        before: object = json.loads(done.stdout) if done.returncode == 0 else {}
    except ValueError:
        before = {}
    own: object = (
        cast(dict[str, Any], before).get("permissions", {})
        if isinstance(before, dict)
        else {}
    )
    had = cast(dict[str, list[str]], own) if isinstance(own, dict) else {}
    return {
        kind: [r for r in rules if r not in had.get(kind, [])]
        for kind, rules in perms.items()
    }


def _unsaved(target: Path) -> list[str]:
    """The files under `.claude/alpha/` git has no copy of, less alpha's working
    data: purge deletes that folder whole."""
    return [
        p
        for p in status_paths(target, ".claude/alpha", command="purge", ignored=True)
        if row_of(p, (), ()).owner != "working"
        and not {"__pycache__", ".DS_Store"} & {*PurePosixPath(p).parts}
    ]


def _refuse_loss(target: Path, p: Purge) -> None:
    """Refuse before the first write when purge would delete or edit work git
    can't give back."""
    dirty = status_paths(
        target, *p.deletions, *p.edits, command="purge", untracked="no"
    )
    if dirty:
        raise GenerateError(
            f"{', '.join(sorted(dirty))} has uncommitted changes, and purge "
            "would edit or delete it. Commit or stash those changes, then "
            "rerun alpha purge."
        )
    unsaved = _unsaved(target)
    if unsaved:
        raise GenerateError(
            f"{', '.join(unsaved)} isn't in git, and purge deletes .claude/alpha/ "
            "whole. Move it elsewhere or delete it, then rerun alpha purge."
        )
    nested = [rel for rel in p.deletions if (target / rel).is_dir()]
    if nested:
        raise GenerateError(
            f"{', '.join(nested)} is a repository of its own (a git submodule), and "
            "purge would delete it. Move it with git mv or remove it with git rm, "
            "commit that, then rerun alpha purge."
        )


def _shown(target: Path, *args: str) -> str:
    """A git command the user can paste into a shell in any folder, with its
    paths read as they are written."""
    folder = shlex.quote(str(target))
    return f"git -C {folder} --literal-pathspecs {shlex.join(args)}"


def _write(target: Path, p: Purge) -> None:
    """Write the edits and delete the files, and each folder that empties."""
    try:
        for rel, text in p.edits.items():
            (target / rel).write_text(text, encoding="utf-8")
        for rel in p.deletions:
            (target / rel).unlink(missing_ok=True)
        for rel in p.deletions:
            _remove_empty((target / rel).parent, target)
    except OSError as e:
        raise GenerateError(
            f"purge stopped halfway and committed nothing: {e}. Fix that, put its "
            "files back as they were committed with this command, then rerun alpha "
            "purge (alpha's hooks are off until then):\n"
            f"  {_shown(target, 'restore', '--', *p.deletions, *p.edits)}"
        ) from None
    shutil.rmtree(target / ".claude/alpha", ignore_errors=True)  # its local state
    _remove_empty(target / ".claude", target)


def _remove_empty(folder: Path, target: Path) -> None:
    """Remove `folder` and each folder above it that this leaves empty."""
    while folder != target and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent


def purge(
    target: Path, plugin_root: Path, source: Source, today: date, trailers: list[str]
) -> tuple[str, list[str]]:
    """Plan, then switch the hooks off, write and commit; returns the commit
    and notes."""
    was_off = (target / HOOKS_STATE).exists() or (target / CHAIN_STATE).exists()
    if was_off:
        hooks_on(target, "purge")  # put back what hooks off took out, so it's committed
    planned = False
    try:
        p = plan(target, plugin_root, source, today)
        _refuse_loss(target, p)
        planned = True
    finally:
        if was_off and not planned:  # a refusal of any kind leaves them off
            hooks_off(target, "purge")
    notes = hooks_off(target, "purge")
    _write(target, p)
    rendered.forget(target)
    git(target, "update-ref", "-d", REVIEW_NOTES)
    paths = [*p.deletions, *p.edits]
    args = ["commit", "-q", "-m", p.subject]
    for trailer in trailers:
        args += ["--trailer", trailer]
    done = git(target, *args, "--", *map(literal, paths))
    if done.returncode != 0:
        raise GenerateError(
            f"git commit failed in {target}: {(done.stderr or done.stdout).strip()}\n"
            "alpha's files are removed but not committed. Fix that, then commit "
            f"them yourself:\n  {_shown(target, *args, '--', *paths)}"
        )
    head = git(target, "rev-parse", "HEAD").stdout.strip()
    if p.plain_checks:
        notes.append(
            "These checks ran through alpha's ratchet and now report the legacy "
            f"findings again: {', '.join(p.plain_checks)}."
        )
    if p.gone_checks:
        notes.append(
            "These repository checks ran alpha's scripts and are gone: "
            f"{', '.join(p.gone_checks)}."
        )
    if p.kept_docs:
        notes.append(
            f"These stay in {DOCS}, since alpha didn't write them: "
            f"{', '.join(p.kept_docs)}."
        )
    broken = broken_links(target, p.deletions)
    if broken:
        notes.append(
            "`mise run check:links` fails until you fix or drop the links to files "
            f"purge removed: {', '.join(broken)}."
        )
    return head, notes
