"""What state a folder is in, for /alpha:install to take the matching path."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

from alpha import VERSION
from alpha.project_json import OLD_KIT_STEPS, PROJECT_JSON, read_project_json
from alpha.shell import git_output
from alpha.validate import AnswersError

HOOKS_PATH = ".claude/alpha/githooks"
SETTINGS = ".claude/settings.json"
CHAIN_STATE = ".claude/alpha/state/chain.json"
ADOPT_BRANCH = "chore/adopt-alpha"
UPDATE_BRANCH = "chore/update-alpha"
ALPHA_HOOKS = ".claude/alpha/hooks/"
# What an empty folder may hold: macOS litter and Claude Code's local settings.
_IGNORED = frozenset({".DS_Store", ".git", ".claude/settings.local.json"})


@dataclass(frozen=True)
class Status:
    name: str
    detail: str = ""


def _entries(target: Path) -> list[str]:
    found: list[str] = []
    for entry in target.iterdir():
        rel = entry.name
        if rel in _IGNORED:
            continue
        if rel == ".claude" and entry.is_dir():
            found += [
                f".claude/{p.name}"
                for p in entry.iterdir()
                if f".claude/{p.name}" not in _IGNORED
            ]
            continue
        found.append(rel)
    return sorted(found)


def is_alpha_hook(entry: object) -> bool:
    """Whether a Claude Code hook entry runs one of alpha's hook scripts."""
    return isinstance(entry, dict) and ALPHA_HOOKS in str(
        cast("dict[str, object]", entry).get("command", "")
    )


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


def hooks_off(target: Path, answers: dict[str, Any]) -> list[str]:
    """What's switched off of alpha's hooks in an installed project."""
    off: list[str] = []
    if not _hooks_wired(target):
        off.append(f"alpha's hook entries in {SETTINGS}")
    adoption: object = answers.get("adoption")
    chained = (
        isinstance(adoption, dict)
        and cast(dict[str, Any], adoption).get("git_hooks") == "chain"
    )
    if chained:
        if (target / CHAIN_STATE).is_file():
            off.append("alpha's call from the hook manager's commit-msg hook")
    elif not alphas_hooks_path(target):
        off.append(f"core.hooksPath ({HOOKS_PATH})")
    return off


def _next_step(target: Path, answers: dict[str, Any]) -> str:
    """What /alpha:install does next in an adopted repo: the step alpha adopt
    next names, or why the plan can't be read."""
    if "adoption" not in answers:
        return ""  # a new project: there is no plan
    from alpha.answers import next_step, parse_answers  # noqa: PLC0415 (startup budget; CONTRIBUTING, Exceptions)

    try:
        steps = parse_answers(answers, target, proven=False).steps
    except AnswersError as e:
        return f"the adoption plan can't be read: {e}"
    found, _ = next_step(steps)
    return f"the adoption plan's next step is {found.id}" if found else ""


def status(target: Path) -> Status:
    if not target.is_dir():
        return Status("missing", f"{target} isn't a folder; create it first")
    try:
        answers = read_project_json(target)
    except AnswersError:
        answers = None  # routes like a folder without one; install says why
    if answers is not None and "installed" in answers:
        off = hooks_off(target, answers)
        if off:
            return Status("hooks-off", "switched off: " + ", ".join(off))
        return Status("installed", _next_step(target, answers))
    if answers is not None and "manifest" in answers:
        return Status(
            "old-kit",
            f"an older alpha set it up; follow {OLD_KIT_STEPS}",
        )
    if answers is not None:
        return Status("interview", "an interview is under way; it resumes")
    entries = _entries(target)
    top = git_output(target, "rev-parse", "--show-toplevel")
    in_repo = top is not None
    head = (
        git_output(target, "rev-parse", "--verify", "-q", "HEAD") if in_repo else None
    )
    inside_another = top is not None and Path(top).resolve() != target.resolve()
    if not entries and (head is None or inside_another):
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


def _kit_version(answers: object) -> object:
    installed: object = (
        cast(dict[str, object], answers).get("installed")
        if isinstance(answers, dict)
        else None
    )
    return (
        cast(dict[str, object], installed).get("kit_version")
        if isinstance(installed, dict)
        else None
    )


def _waiting_version(target: Path) -> object:
    """The kit_version of the update waiting on UPDATE_BRANCH, if any."""
    shown = git_output(target, "show", f"refs/heads/{UPDATE_BRANCH}:{PROJECT_JSON}")
    if shown is None:
        return None
    try:
        return _kit_version(json.loads(shown))
    except ValueError:
        return None


def session_start_output(target: Path) -> dict[str, Any] | None:
    """The plugin's SessionStart hook output for a project behind or ahead of
    the installed plugin; None when there is nothing to say."""
    try:
        answers = read_project_json(target)
    except AnswersError:
        return None
    if answers is None or "installed" not in answers or hooks_off(target, answers):
        return None
    project = _kit_version(answers)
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
