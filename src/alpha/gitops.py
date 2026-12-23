import hashlib
import json
import re
import shlex
import textwrap
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from alpha.baseline import BASELINE_DIR
from alpha.generate import GenerateError
from alpha.merge import markers_left
from alpha.records import (
    ADOPTION_JSON,
    INSTALLED_JSON,
    PROJECT_JSON,
    read_installed,
    read_record,
)
from alpha.render.ci import DEPENDABOT, JACTIONLINT, SCHEDULED, WORKFLOW
from alpha.render.tooling import BETTERLEAKS, LYCHEE, MISE, RUMDL, TYPOS
from alpha.rendered import record
from alpha.shell import git, git_output, literal
from alpha.status import HOOKS_PATH, UPDATE_BRANCH

_TOOLING = [MISE, TYPOS, RUMDL, LYCHEE, BETTERLEAKS]
_TOOLING_SUBJECT = "build: Pin the repository's check tools"
_DOCS_SUBJECT = "docs: Add the specification, principles and process"
_CLAUDE_SUBJECT = "chore: Add Claude Code settings and guardrails"
_CI_SUBJECT = "ci: Run every component's checks in CI"
_DEPENDABOT_SUBJECT = "ci: Schedule dependency updates"
UPDATE_STATE = ".claude/alpha/state/update.json"
PROPOSALS = ".claude/alpha/state/update"
_MAX_DESCRIPTION = 50
_MAX_BODY = 72
_ITEM = ("- ", "* ")
_LABELS = {
    "docs": "docs",
    "chore": "Claude Code",
    "tooling": "check tools",
    "ci": "CI",
    "dependabot": "dependabot",
}


def update_waiting(target: Path, then: str) -> str:
    """Why apply, update or purge refuses while an update awaits alpha commit."""
    return (
        "An update is waiting for alpha commit, which commits its files and "
        "records the render the next update merges against; it records the "
        "render even when the files are already committed. Merge or delete any "
        f"proposals in {PROPOSALS}/, run alpha commit {target} (an update needs --body "
        f"'<why>'), then {then}."
    )


def main_branches(target: Path) -> list[str]:
    """The local main branches an update can start from: origin/HEAD's branch,
    main and master, those that exist, in that order."""
    remote = git_output(target, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    tracked = (remote or "").partition("/")[2]
    return [
        name
        for name in dict.fromkeys([tracked, "main", "master"])
        if name and _branch_exists(target, name)
    ]


def _branch_exists(target: Path, name: str) -> bool:
    return (
        git(target, "rev-parse", "--verify", "-q", f"refs/heads/{name}").returncode == 0
    )


@dataclass(frozen=True)
class UpdateState:
    """What decides where an update commits. `current` is None on a detached
    HEAD, `pending` says an applied update waits for its commit (UPDATE_STATE),
    `exists` and `merged` say UPDATE_BRANCH does and its tip is in one of
    `mains`, and `checked_out_at` is another worktree that has it checked out,
    never the current one: on it, `current` is UPDATE_BRANCH."""

    branching: str | None
    current: str | None
    pending: bool
    mains: list[str]
    exists: bool
    merged: bool
    checked_out_at: Path | None
    dirty: list[str]


def update_branch_plan(state: UpdateState) -> str:
    """Where an update commits: `here`, or `new`/`renew` UPDATE_BRANCH from a
    main branch; refuses what would reset, bury or sit beside another update.
    On UPDATE_BRANCH itself the answer is `here`."""
    if state.branching in (None, "trunk") or state.current == UPDATE_BRANCH:
        return "here"
    again = "then run /alpha:update again."
    if state.pending:
        raise GenerateError(
            f"An update is applied and waits for its commit ({UPDATE_STATE}): "
            "finish it on the branch it was applied on (merge or delete its proposals, "
            f"then commit it as /alpha:update's step 8 says), {again}"
        )
    if state.current is None:
        raise GenerateError(f"HEAD is detached: switch to a branch, {again}")
    if state.checked_out_at is not None:
        remove = f"git worktree remove {shlex.quote(str(state.checked_out_at))}"
        raise GenerateError(
            f"{UPDATE_BRANCH} is checked out in {state.checked_out_at}: finish or "
            f"remove the update there ({remove}), {again}"
        )
    main = state.mains[0] if state.mains else "main"
    if state.exists and not state.merged:
        raise GenerateError(
            f"An update waits on {UPDATE_BRANCH}: merge its pull request and pull "
            f"{main}, {again} If a squash or rebase merge merged it already, pull "
            f"{main} and delete it with git branch -D {UPDATE_BRANCH}."
        )
    if not state.mains:
        raise GenerateError(
            "No local main branch (looked for origin/HEAD's branch, main and "
            "master): the update starts its branch from one. Create or fetch it, "
            f"{again}"
        )
    if state.dirty:
        raise GenerateError(
            f"Commit or stash your changes to {', '.join(state.dirty)} first: the "
            f"update builds on its own branch, {UPDATE_BRANCH}, from {main}."
        )
    return f"{'renew' if state.exists else 'new'} {main}"


def update_branch(target: Path) -> str:
    """update_branch_plan's answer for `target`'s answers and git state."""
    answers = read_record(target, PROJECT_JSON) or {}
    prefs: object = answers.get("git")
    branching = (
        cast(dict[str, object], prefs).get("branching")
        if isinstance(prefs, dict)
        else None
    )
    command = "update-branch"
    current = _check(target, "branch", "--show-current", command=command) or None
    mains = main_branches(target)
    exists = _branch_exists(target, UPDATE_BRANCH)
    ref = f"refs/heads/{UPDATE_BRANCH}"
    merged = exists and any(
        git(target, "merge-base", "--is-ancestor", ref, f"refs/heads/{m}").returncode
        == 0
        for m in mains
    )
    listing = _check(target, "worktree", "list", "--porcelain", command=command)
    checked_out_at = next(
        (
            Path(entry.splitlines()[0].removeprefix("worktree "))
            for entry in listing.split("\n\n")
            if f"branch {ref}" in entry.splitlines()
        ),
        None,
    )
    dirty = status_paths(target, command=command, untracked="no")
    return update_branch_plan(
        UpdateState(
            branching=branching if isinstance(branching, str) else None,
            current=current,
            pending=(target / UPDATE_STATE).exists(),
            mains=mains,
            exists=exists,
            merged=merged,
            checked_out_at=checked_out_at,
            dirty=dirty,
        )
    )


def commit_group(path: str, component_of: Mapping[str, str]) -> str:
    if path in component_of:
        return f"build:{component_of[path]}"
    if path in (WORKFLOW, SCHEDULED, JACTIONLINT):
        return "ci"
    if path in _TOOLING:
        return "tooling"
    if path == DEPENDABOT:
        return "dependabot"
    if path == "CLAUDE.md" or path.startswith(".claude/"):
        return "chore"
    return "docs"


def status_paths(
    target: Path,
    *paths: str,
    command: str,
    untracked: str = "all",
    ignored: bool = False,
) -> list[str]:
    """The paths `git status` lists, limited to `paths` when given, with
    untracked files shown as `untracked` says (normal: folders, all: every
    file), and the ones git ignores when `ignored`."""
    done = git(
        target,
        "status",
        "--porcelain",
        "-z",
        f"-u{untracked}",
        *(["--ignored"] if ignored else []),
        "--",
        *map(literal, paths),
    )
    if done.returncode != 0:
        raise GenerateError(
            f"git status failed in {target} ({done.stderr.strip()}), so alpha "
            "can't tell uncommitted edits from its own files. Fix that (is it a "
            f'git repository with a readable index?), then rerun "alpha {command} '
            f'{target}".'
        )
    # Unstripped: each entry starts with its status column, often a space.
    fields = done.stdout.split("\0")
    found: list[str] = []
    i = 0
    while i < len(fields):
        entry = fields[i]
        i += 1
        if not entry:
            continue
        found.append(entry[3:])
        if entry[0] in "RC":  # a rename or copy: its source path comes next
            i += 1
    return found


def _check(target: Path, *args: str, command: str = "commit") -> str:
    done = git(target, *args)
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip()
        raise GenerateError(
            f"git {args[0]} failed in {target}: {detail}\n"
            f'Fix that, then rerun "alpha {command} {target}".'
        )
    return done.stdout.strip()


def _check_identity(target: Path, command: str = "commit") -> None:
    for role in ("AUTHOR", "COMMITTER"):
        done = git(
            target,
            "-c",
            "user.useConfigOnly=true",
            "var",
            f"GIT_{role}_IDENT",
        )
        if done.returncode != 0:
            raise GenerateError(
                "git doesn't know who you are, so the skeleton's commits would "
                "carry a guessed author (like you@your-mac.local). Set your "
                'identity with git config --global user.name "Your Name" and '
                'git config --global user.email "you@example.com", then rerun '
                f'"alpha {command} {target}".'
            )


def _build_subject(component: dict[str, Any], scopes: list[str]) -> str:
    name, stack = component["name"], component["stack"]
    if not scopes or name in scopes:
        return f"build({name}): Set up {stack} toolchain and tests"
    description = f"Set up {name} toolchain and tests"
    if len(description) > _MAX_DESCRIPTION:
        description = f"Set up {stack} toolchain and tests"
    return f"build: {description}"


def _workspace_subject(stack: str) -> str:
    return f"build: Set up the {stack} workspace and tests"


def _commit_groups(
    target: Path,
    groups: list[tuple[str, list[str]]],
    trailers: list[str],
    command: str,
) -> list[str]:
    """One commit per group: its message, then the trailers."""
    hashes: list[str] = []
    for message, paths in groups:
        present = [p for p in paths if (target / p).exists() or _tracked(target, p)]
        if not present:
            continue
        only = [literal(p) for p in present]
        _check(target, "add", "-A", "--", *only, command=command)
        staged = git(target, "diff", "--cached", "--quiet", "--", *only)
        if staged.returncode == 0:
            continue
        if staged.returncode != 1:
            _check(target, "diff", "--cached", "--quiet", "--", *only, command=command)
        full = message + ("\n\n" + "\n".join(trailers) if trailers else "")
        _check(target, "commit", "-q", "-m", full, "--", *only, command=command)
        hashes.append(_check(target, "rev-parse", "HEAD", command=command))
    return hashes


def _adopted_subject(name: str, scopes: list[str]) -> str:
    """An adoption's commit of the files alpha adds to a component the repo
    already had."""
    if not scopes or name in scopes:
        return f"build({name}): Update toolchain settings"
    description = f"Update {name} toolchain settings"
    if len(description) > _MAX_DESCRIPTION:
        description = "Update toolchain settings"
    return f"build: {description}"


def _update_subject(new_components: list[str]) -> str:
    if not new_components:
        return "chore: Update alpha's files"
    *earlier, last = new_components
    names = f"{', '.join(earlier)} and {last}" if earlier else last
    description = f"Add the {names} component{'s' if earlier else ''}"
    if len(description) > _MAX_DESCRIPTION:
        description = f"Add {len(new_components)} component{'s' if earlier else ''}"
    return f"chore: {description}"


def _wrap(text: str, indent: str = "") -> str:
    return textwrap.fill(
        text,
        _MAX_BODY,
        subsequent_indent=indent,
        break_long_words=False,
        break_on_hyphens=False,
    )


def _wrap_paragraph(paragraph: str) -> str:
    """Prose joined and wrapped; a line starting with `- ` or `* ` starts an
    item of its own, its wrapped lines indented under it."""
    items: list[str] = []
    for line in paragraph.splitlines():
        if not items or line.lstrip().startswith(_ITEM):
            items.append(line.strip())
        else:
            items[-1] += f" {line.strip()}"
    return "\n".join(_wrap(i, "  " if i.startswith(_ITEM) else "") for i in items)


def _update_body(
    why: str, by_group: Mapping[str, str], principles: dict[str, Any]
) -> str:
    """The why, wrapped paragraph by paragraph, then one line per group of
    the files alpha wrote, in the order an install commits its groups."""
    components = principles["components"]
    known = [
        "docs",
        "chore",
        "tooling",
        *(f"build:{c['name']}" for c in components),
        "ci",
        "dependabot",
    ]
    # A component the principles on disk don't list yet (their merge is left
    # to the user) comes after the known groups.
    rank = {group: i for i, group in enumerate(known)}
    workspace = {
        path: f"{c['stack']} workspace"
        for c in components
        for path in c.get("workspace", [])
    }
    by_label: dict[str, list[str]] = {}
    for path, group in sorted(
        by_group.items(), key=lambda item: (rank.get(item[1], len(rank)), item[0])
    ):
        label = (
            workspace.get(path) or _LABELS.get(group) or group.removeprefix("build:")
        )
        by_label.setdefault(label, []).append(path)
    parts = [_wrap_paragraph(p) for p in re.split(r"\n\s*\n", why.strip())]
    if by_label:
        lines = [_wrap(f"- {k}: {', '.join(v)}", "  ") for k, v in by_label.items()]
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def _remove_proposal(target: Path, path: str) -> None:
    folder = target / PROPOSALS
    proposal = folder / path
    proposal.unlink(missing_ok=True)
    parent = proposal.parent
    while parent != folder.parent and parent.is_dir() and not any(parent.iterdir()):
        parent.rmdir()
        parent = parent.parent


def _unedited(target: Path, conflicts: Mapping[str, str]) -> list[str]:
    """The files still as they were when alpha left the proposals beside them."""
    return [
        path
        for path, recorded in sorted(conflicts.items())
        if (target / path).is_file()
        and digest((target / path).read_bytes()) == recorded
    ]


def _refuse_unmerged(
    target: Path, unmerged: list[str], marked: Mapping[str, str]
) -> None:
    """Refuse to record alpha's change to a file alpha wrote as taken while it
    isn't merged; a file the repo had before alpha never stops a commit."""
    if not unmerged and not marked:
        return
    installed = read_installed(target)
    theirs = installed.preexisting if installed else ()
    waiting = [
        f"  {p} (proposal: {PROPOSALS}/{p})\n" for p in unmerged if p not in theirs
    ]
    half_merged = [
        f"  {p} (conflict markers left: {found})\n"
        for p, found in marked.items()
        if p not in theirs
    ]
    if not waiting and not half_merged:
        return
    markers = (
        " and leave no conflict marker line (indent one your text shows as an example)"
        if half_merged
        else ""
    )
    raise GenerateError(
        "Nothing was committed: alpha's change isn't merged into these files "
        f"yet:\n{''.join(waiting + half_merged)}Edit each file to take in alpha's "
        f"change{markers}. To decline the change for good (alpha won't offer it "
        "again), keep your version of the file and delete its proposal. Then rerun "
        f'"alpha commit {target}".'
    )


@dataclass(frozen=True)
class _Pending:
    """What `alpha apply` or `alpha update` wrote and left to commit."""

    by_group: dict[str, str]
    new_components: list[str]
    left_workspace: list[str]
    conflicts: dict[str, str]
    render_tree: str
    kind: str | None  # "new", "adopt" or "update"

    def paths_of(self, group: str) -> list[str]:
        return sorted(p for p, g in self.by_group.items() if g == group)


def _pending_commit(target: Path) -> _Pending:
    state_file = target / UPDATE_STATE
    if not state_file.is_file():
        raise GenerateError(f"Nothing to commit: run alpha apply {target} first.")
    try:
        state: dict[str, Any] = json.loads(state_file.read_text(encoding="utf-8"))
        return _Pending(
            by_group=state["groups"],
            new_components=state["new_components"],
            left_workspace=state.get("left_workspace", []),
            conflicts=state["conflicts"],
            render_tree=state["render_tree"],
            kind=state.get("kind"),
        )
    except (OSError, ValueError, KeyError, TypeError):
        raise GenerateError(
            f"{state_file} is unreadable. Delete it and {target / PROPOSALS}, "
            f"then run alpha update {target} again."
        ) from None


def _component_paths(target: Path, c: dict[str, Any], pending: _Pending) -> list[str]:
    """The files of one component's group, and the lockfiles its setup command
    wrote. That rewrote a workspace's lockfile, which is outside the members'
    folders, when the update changed its root files or added or renamed a
    member; it wrote one for a component that left."""
    own = pending.paths_of(f"build:{c['name']}")
    workspace = c.get("workspace", [])
    rewritten = set(own) & set(workspace) or (
        workspace and c["name"] in pending.new_components
    )
    left = c["name"] in pending.left_workspace
    return own + [
        lock
        for lock in c["lockfiles"]
        if lock not in own and (rewritten or (left and _new(target, lock)))
    ]


def _component_group(
    c: dict[str, Any], own: list[str], new: bool, scopes: list[str]
) -> tuple[str, list[str]]:
    """One component's commit of its files `own`: a new one's takes its whole
    folder, but at the project's root only its lockfiles."""
    if not new:
        return _adopted_subject(c["name"], scopes), own
    if c["path"] == ".":
        return _build_subject(c, scopes), [*own, *c["lockfiles"]]
    return _build_subject(c, scopes), [c["path"], *own]


def _groups(
    target: Path, principles: dict[str, Any], pending: _Pending
) -> tuple[list[tuple[str, list[str]]], list[str]]:
    """The commits an install or an adoption makes, in order, each its subject
    and paths; and a note for each new component at the project's root."""
    scopes = [str(s) for s in principles.get("git", {}).get("scopes", [])]
    # Captured or tightened baselines are alpha's writes too.
    baselines = [BASELINE_DIR] if (target / BASELINE_DIR).is_dir() else []
    records = [PROJECT_JSON, INSTALLED_JSON, ADOPTION_JSON]
    groups: list[tuple[str, list[str]]] = [
        (_DOCS_SUBJECT, pending.paths_of("docs")),
        (_CLAUDE_SUBJECT, [*pending.paths_of("chore"), *baselines, *records]),
        (_TOOLING_SUBJECT, pending.paths_of("tooling")),
    ]
    notes: list[str] = []
    new_members = Counter(
        c["stack"]
        for c in principles["components"]
        if c["name"] in pending.new_components and c.get("workspace")
    )
    workspaces: dict[str, list[str]] = {}
    for c in principles["components"]:
        own = _component_paths(target, c, pending)
        stack = c["stack"]
        new = c["name"] in pending.new_components
        at_root = c["path"] == "."
        if new and not at_root and new_members[stack] > 1:
            # One commit: the workspace's root files list every member, so they
            # pass their checks only together.
            if stack not in workspaces:
                workspaces[stack] = []
                groups.append((_workspace_subject(stack), workspaces[stack]))
            workspaces[stack] += [c["path"], *own]
        else:
            groups.append(_component_group(c, own, new, scopes))
        if new and at_root and pending.kind != "new":
            notes.append(
                f"{c['name']} is at the project root, so only alpha's files and "
                "its lockfile were committed; commit any other files its "
                "bootstrap made yourself."
            )
    groups += [
        (_CI_SUBJECT, pending.paths_of("ci")),
        (_DEPENDABOT_SUBJECT, pending.paths_of("dependabot")),
    ]
    return groups, notes


def _settle(
    target: Path,
    conflicts: Mapping[str, str],
    unmerged: list[str],
    marked: Mapping[str, str],
) -> list[str]:
    """Remove the proposals the commit took in; a note for each one left and
    for each file with conflict markers left."""
    notes: list[str] = []
    for path in sorted(conflicts):
        if path in unmerged:
            notes.append(
                f"{path}: alpha's change wasn't merged in (proposal: "
                f"{PROPOSALS}/{path})."
            )
        else:
            _remove_proposal(target, path)
    return notes + [
        f"{path}: conflict markers left: {found}. Finish the merge and commit it."
        for path, found in marked.items()
    ]


def commit(
    target: Path,
    principles: dict[str, Any],
    trailers: list[str],
    body: str | None = None,
) -> tuple[list[str], list[str]]:
    """Commit what `alpha apply` or `alpha update` wrote, an install or an
    adoption in groups and an update in one commit whose body is `body`, then
    record the render as alpha's base for the next update. The state file goes
    last, so a rerun picks up a commit that failed."""
    pending = _pending_commit(target)
    in_groups = pending.kind in ("new", "adopt")
    if in_groups and body is not None:
        raise GenerateError(
            "--body is for an update's one commit; an install or adoption commits "
            "in groups"
        )
    if not in_groups and (body is None or not body.strip()):
        raise GenerateError(
            "an update's commit needs --body '<why>': say why the change was made"
        )
    unedited = _unedited(target, pending.conflicts)
    unmerged = [path for path in unedited if (target / PROPOSALS / path).is_file()]
    marked = {
        path: ", ".join(found)
        for path in sorted(pending.conflicts)
        if path not in unedited
        and (target / path).is_file()
        and (found := markers_left((target / path).read_bytes()))
    }
    _refuse_unmerged(target, unmerged, marked)
    _check_identity(target, "commit")
    groups, notes = _groups(target, principles, pending)
    if not in_groups:
        assert body is not None  # refused above when missing
        changed = {p: g for p, g in pending.by_group.items() if p not in unedited}
        # One commit: a group alone may not build, such as a workspace's root
        # Cargo.toml listing a new member before that member's files.
        message = (
            f"{_update_subject(pending.new_components)}\n\n"
            f"{_update_body(body, changed, principles)}"
        )
        staged = [*pending.by_group, *(p for _, paths in groups for p in paths)]
        groups = [(message, list(dict.fromkeys(staged)))]
    hashes = _commit_groups(target, [g for g in groups if g[1]], trailers, "commit")
    notes += _settle(target, pending.conflicts, unmerged, marked)
    record(target, pending.render_tree)
    (target / UPDATE_STATE).unlink()
    return hashes, notes


def _new(target: Path, path: str) -> bool:
    """Whether `path` is a file git neither tracks nor ignores."""
    found = git(
        target, "ls-files", "--others", "--exclude-standard", "--", literal(path)
    )
    return bool(found.stdout.strip())


def _tracked(target: Path, path: str) -> bool:
    """Whether git tracks `path` (a file alpha deleted is staged by it)."""
    return bool(git(target, "ls-files", "--", literal(path)).stdout.strip())


def digest(data: bytes) -> str:
    """A labelled digest, kept only in alpha's gitignored state: a bare hex
    string next to a path reads as a leaked key to a secrets check."""
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def git_init(target: Path) -> None:
    """Make `target` a repository on main, unless it is one."""
    if not (target / ".git").exists():
        _check(target, "init", "-q", "-b", "main", command="apply")


def set_hooks_path(target: Path, command: str = "apply") -> None:
    _check(target, "config", "core.hooksPath", HOOKS_PATH, command=command)


def unset_hooks_path(target: Path, command: str) -> None:
    _check(target, "config", "--unset", "core.hooksPath", command=command)
