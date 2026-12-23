"""What state a folder is in, for /alpha:install to take the matching path."""

import json
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

from alpha import VERSION
from alpha.owners import is_alpha_hook, row_of
from alpha.records import (
    ADOPTION_JSON,
    INSTALLED_JSON,
    PROJECT_JSON,
    chained,
    read_installed,
    read_record,
)
from alpha.shell import git_output
from alpha.validate import AnswersError

HOOKS_PATH = ".claude/alpha/githooks"
SETTINGS = ".claude/settings.json"
CHAIN_STATE = ".claude/alpha/state/chain.json"
ADOPT_BRANCH = "chore/adopt-alpha"
UPDATE_BRANCH = "chore/update-alpha"
# What an empty folder may hold besides alpha's working data and macOS's
# .DS_Store files: git's folder and Claude Code's local settings.
_IGNORED = frozenset({".git", ".claude/settings.local.json"})
_WALKED = frozenset({".claude", ".claude/alpha"})


@dataclass(frozen=True)
class Status:
    name: str
    detail: str = ""


def contents(target: Path, opened: Collection[str] = ()) -> list[str]:
    """What `target` holds that an empty folder doesn't, by path from it; for
    a folder in `opened`, what that folder holds."""
    found: list[str] = []

    def walk(folder: Path) -> None:
        for entry in folder.iterdir():
            rel = entry.relative_to(target).as_posix()
            if (
                entry.name == ".DS_Store"
                or rel in _IGNORED
                or row_of(f"{rel}/", (), ()).owner == "working"
            ):
                continue
            if (
                (rel in _WALKED or rel in opened)
                and entry.is_dir()
                and not entry.is_symlink()
            ):
                walk(entry)
            else:
                found.append(rel)

    walk(target)
    return sorted(found)


def _hooks_wired(target: Path) -> bool:
    try:
        settings: object = json.loads((target / SETTINGS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    hooks: object = (
        cast(dict[str, object], settings).get("hooks")
        if isinstance(settings, dict)
        else None
    )
    if not isinstance(hooks, dict):
        return False
    for groups in cast(dict[str, object], hooks).values():
        for group in cast(list[object], groups) if isinstance(groups, list) else []:
            entries: object = (
                cast(dict[str, object], group).get("hooks")
                if isinstance(group, dict)
                else None
            )
            items = cast(list[object], entries) if isinstance(entries, list) else []
            if any(is_alpha_hook(h) for h in items):
                return True
    return False


def alphas_hooks_path(target: Path) -> bool:
    """Whether core.hooksPath runs alpha's git hooks: this checkout's folder,
    or the main checkout's, which Claude Code's worktrees name by absolute
    path. A relative path is git's, from the checkout's root."""
    value = git_output(target, "config", "--get", "core.hooksPath")
    if not value:
        return False
    configured = (target / Path(value).expanduser()).resolve()
    if configured == (target / HOOKS_PATH).resolve():
        return True
    common = git_output(target, "rev-parse", "--git-common-dir") or ".git"
    return configured == ((target / common).resolve().parent / HOOKS_PATH).resolve()


def hooks_off(target: Path) -> list[str]:
    """What's switched off of alpha's hooks in an installed project."""
    off: list[str] = []
    if not _hooks_wired(target):
        off.append(f"alpha's hook entries in {SETTINGS}")
    if chained(target):
        if (target / CHAIN_STATE).is_file():
            off.append("alpha's call from the hook manager's commit-msg hook")
    elif not alphas_hooks_path(target):
        off.append(f"core.hooksPath ({HOOKS_PATH})")
    return off


def _next_step(target: Path, answers: dict[str, Any]) -> str:
    """What /alpha:install does next in an adopted repo: the step alpha adopt
    next names, or why the plan can't be read."""
    if not (target / ADOPTION_JSON).is_file():
        return ""  # a new project: there is no plan
    from alpha.answers import next_step, parse_answers  # noqa: PLC0415 (startup budget; CONTRIBUTING, Exceptions)

    try:
        steps = parse_answers(answers, target, proven=False).steps
    except AnswersError as e:
        return f"the compliance plan can't be read: {e}"
    found, _ = next_step(steps)
    return f"the compliance plan's next step is {found.id}" if found else ""


def _repo_state(target: Path) -> Status:
    """The state of a folder with no alpha in it: whether install can set up a
    new project there or adopt a repo's code, or what must come first."""
    held = contents(target)
    top = git_output(target, "rev-parse", "--show-toplevel")
    in_repo = top is not None
    head = (
        git_output(target, "rev-parse", "--verify", "-q", "HEAD") if in_repo else None
    )
    inside_another = top is not None and Path(top).resolve() != target.resolve()
    if not held and (head is None or inside_another):
        return Status("empty")
    if not in_repo:
        return Status(
            "not-a-repo", "run git init and commit the files, then install again"
        )
    if head is None:
        return Status("uncommitted", "commit the files, then install again")
    branch = git_output(target, "branch", "--show-current") or ""
    if not branch:
        return Status("uncommitted", "HEAD is detached; switch to a branch first")
    if git_output(target, "status", "--porcelain"):
        return Status("uncommitted", "commit or stash the changes first")
    if branch != ADOPT_BRANCH and git_output(
        target, "rev-parse", "--verify", "-q", f"refs/heads/{ADOPT_BRANCH}"
    ):
        return Status(
            "adopting", f"switch to it (git switch {ADOPT_BRANCH}) and install again"
        )
    return Status("existing")


def status(target: Path) -> Status:
    if not target.is_dir():
        return Status("missing", f"{target} isn't a folder; create it first")
    try:
        answers = read_record(target, PROJECT_JSON)
        installed = read_installed(target)
    except AnswersError:
        # Routes like a folder without them; install says why.
        answers = installed = None
    if answers is not None and installed is not None:
        off = hooks_off(target)
        if off:
            return Status("hooks-off", "switched off: " + ", ".join(off))
        return Status("installed", _next_step(target, answers))
    if answers is not None or (target / ADOPTION_JSON).is_file():
        return Status("interview", "an interview is under way; it resumes")
    return _repo_state(target)


def numeric_version(text: object) -> tuple[int, ...] | None:
    """A dotted version as numbers, so 1.10.0 sorts above 1.9.0; None for
    anything else (a pre-release tag)."""
    if not isinstance(text, str):
        return None
    try:
        return tuple(int(part) for part in text.split("."))
    except ValueError:
        return None


@dataclass(frozen=True)
class KitGap:
    state: Literal["behind", "waiting", "ahead"]
    project: str
    kit: str
    waiting: str | None


def kit_gap(project: object, kit: str, waiting: object) -> KitGap | None:
    """How a project's kit_version stands to the installed plugin's, given the
    kit_version an update waiting on UPDATE_BRANCH carries; None when they
    match or either isn't a plain dotted number."""
    have, want = numeric_version(project), numeric_version(kit)
    if not isinstance(project, str) or have is None or want is None or have == want:
        return None
    if have > want:
        return KitGap("ahead", project, kit, None)
    pending = numeric_version(waiting)
    if isinstance(waiting, str) and pending is not None and pending > have:
        return KitGap("waiting", project, kit, waiting)
    return KitGap("behind", project, kit, None)


def gap_messages(gap: KitGap, root: Path) -> tuple[str, str]:
    """What the SessionStart hook tells the user, then Claude, about a gap."""
    update = f"/alpha:update {root}"
    if gap.state == "behind":
        return (
            f"alpha {gap.kit} is installed; this project is on {gap.project}. "
            "Claude asks before your first request whether to update it "
            "(/alpha:update).",
            f"alpha: this project is on alpha {gap.project}; the installed alpha "
            f"plugin is {gap.kit}. Before you work on the user's first request, "
            "ask once with AskUserQuestion whether to update the project now "
            f"with {update} (recommended) or later; skip the question when that "
            "request is /alpha:update or /alpha:install. On yes, invoke the "
            f"alpha:update skill with {root} as its argument, then go on with the "
            "request. On later, don't ask again in this session. When you can't "
            "ask the user (no AskUserQuestion, a non-interactive session), don't "
            f"update; say in your reply that {update} brings the project to "
            f"{gap.kit}.",
        )
    if gap.state == "waiting":
        user = (
            f"The update to alpha {gap.waiting} waits on branch {UPDATE_BRANCH}: "
            "merge its pull request and pull main."
        )
        if (numeric_version(gap.waiting) or ()) < (numeric_version(gap.kit) or ()):
            user += f" Then {update} brings the project to {gap.kit}."
        return user, (
            f"alpha: {user} Don't ask to update and don't run /alpha:update for it."
        )
    user = (
        f"This project was set up by alpha {gap.project}, newer than the "
        f"installed {gap.kit}. Update the plugin (claude plugin update "
        "alpha@alpha), then start a new session."
    )
    return user, f"alpha: {user} Don't update the project."


def _waiting_version(target: Path) -> object:
    """The kit_version of the update waiting on UPDATE_BRANCH, if any."""
    shown = git_output(target, "show", f"refs/heads/{UPDATE_BRANCH}:{INSTALLED_JSON}")
    if shown is None:
        return None
    try:
        record: object = json.loads(shown)
    except ValueError:
        return None
    return (
        cast(dict[str, object], record).get("kit_version")
        if isinstance(record, dict)
        else None
    )


def session_start_output(target: Path) -> dict[str, Any] | None:
    """The plugin's SessionStart hook output for a project behind or ahead of
    the installed plugin; None when there is nothing to say."""
    try:
        answers = read_record(target, PROJECT_JSON)
        installed = read_installed(target)
    except AnswersError:
        return None
    if answers is None or installed is None or hooks_off(target):
        return None
    project = installed.kit_version
    gap = kit_gap(project, VERSION, None)
    if gap is not None and gap.state == "behind":
        gap = kit_gap(project, VERSION, _waiting_version(target))
    if gap is None:
        return None
    user, claude = gap_messages(gap, target.resolve())
    return {
        "systemMessage": user,
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": claude,
        },
    }


def print_session_start(target: Path) -> int:
    """alpha session-start: the hook output as one JSON line, or nothing."""
    output = session_start_output(target)
    if output is not None:
        print(json.dumps(output))
    return 0
