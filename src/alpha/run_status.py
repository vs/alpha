"""The state of a full-track build, read from its ledger in whichever worktree
holds it: what `alpha status --run` prints."""

import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from alpha.shell import git, git_output

NOTES = ".claude/alpha/notes"
HEARTBEAT = f"{NOTES}/heartbeat"
AGENTS = f"{NOTES}/agents"
# The hooks beat on every agent's Bash call, and edits, commits and ledger
# lines count too. A command the harness moves to the background after
# 180 s runs on with no hook event, so a healthy run can read `stopped`;
# the launcher's resume message makes that harmless.
STOPPED_AFTER = 20 * 60

_TASK = re.compile(r"^## Task (R?\d+): (.+)$", re.M)
_STAMP = r"(?:\d{4}-\d\d-\d\dT\d\d:\d\dZ )?"
_COMPLETE = re.compile(rf"^(?:- )?{_STAMP}Task (R?\d+): complete\b", re.M)
_COMPLETE_HEAD = re.compile(
    rf"^(?:- )?{_STAMP}Task (R?\d+): complete \(commits [0-9a-f]+\.\.([0-9a-f]+)\b",
    re.M,
)
_BLOCKED = re.compile(rf"^(?:- )?{_STAMP}Task (R?\d+): blocked — (.*)$", re.M)
_QUESTION = re.compile(rf"^(?:- )?{_STAMP}(Q(\d+): .*)$", re.M)
_ANSWERED = re.compile(rf"^(?:- )?{_STAMP}Q(\d+): answered\b", re.M)
_AMENDED = re.compile(rf"^(?:- )?{_STAMP}Q(\d+) amended: (.*)$", re.M)
_RULING = re.compile(rf"^(?:- )?{_STAMP}Task (R?\d+): Ruling: (.*)$", re.M)
_SPEC_COST = re.compile(
    r"\b[FR]\d+(\.\d+)?\b|\bspec(ification)?\b|\bowner\b|\bthe user\b", re.I
)
_RUN = re.compile(rf"^(?:- )?{_STAMP}Run: (interrupted|resumed)(?: — (.*))?$", re.M)


class RunError(Exception):
    """No ledger to report on."""


@dataclass(frozen=True)
class Ledger:
    plan: str
    complete: frozenset[str]
    blocked: dict[str, str]  # only the tasks blocked now
    questions: list[str]  # the open ones, as written or as last amended
    spec_rulings: list[str]  # cost touches the spec, no later question quotes it
    interrupted: str | None  # the step, when the last Run: line says interrupted


@dataclass(frozen=True)
class Commit:
    sha: str
    subject: str
    when: float


@dataclass(frozen=True)
class Run:
    slug: str
    worktree: Path
    branch: str
    ledger: Ledger
    tasks: list[tuple[str, str]] | None  # None: the plan can't be read
    last_commit: Commit | None
    heartbeat: float | None
    orchestrator: str | None
    activity: float  # the newest of the heartbeat, ledger, commit and edits
    running: list[tuple[str, float]]  # agent type, start time; newest first
    task_start: tuple[str, float] | None  # what the current task's age counts from
    scratch: Path | None


def read_ledger(text: str) -> Ledger:
    """The ledger is append-only, so a line supersedes the ones above it: a
    task's `complete` line ends its block, and an answer ends every block,
    since the resumed run writes a fresh `blocked` line for a task still
    blocked. A ruling `<what> — <why> — <cost>` whose cost touches the spec
    waits for the user until a later question quotes its what, which may
    hold ` — ` itself: a quote of any leading run of its parts clears it."""
    first = text.split("\n", 1)[0]
    answered = set(_ANSWERED.findall(text))
    amended = dict(_AMENDED.findall(text))
    runs = _RUN.findall(text)
    blocked: dict[str, str] = {}
    rulings: list[tuple[list[str], str]] = []
    for line in text.splitlines():
        if complete := _COMPLETE.match(line):
            blocked.pop(complete[1], None)
        elif block := _BLOCKED.match(line):
            blocked[block[1]] = block[2]
        elif _ANSWERED.match(line):
            blocked.clear()
        if ruling := _RULING.match(line):
            parts = ruling[2].split(" — ")
            if len(parts) >= 3 and _SPEC_COST.search(parts[-1]):
                rulings.append((parts, f"Task {ruling[1]}: Ruling: {ruling[2]}"))
        elif _QUESTION.match(line) or _AMENDED.match(line):
            rulings = [
                (parts, r)
                for parts, r in rulings
                if not any(
                    f'"{" — ".join(parts[:k])}"' in line
                    for k in range(1, len(parts) - 1)
                )
            ]
    return Ledger(
        plan=first.removeprefix("# Ledger: ").strip()
        if first.startswith("# Ledger: ")
        else "",
        complete=frozenset(_COMPLETE.findall(text)),
        blocked=blocked,
        questions=[
            f"Q{n}: {amended[n]}" if n in amended else line
            for line, n in _QUESTION.findall(text)
            if n not in answered
        ],
        spec_rulings=[r for _, r in rulings],
        interrupted=(runs[-1][1] or "a step it didn't name")
        if runs and runs[-1][0] == "interrupted"
        else None,
    )


def plan_tasks(text: str) -> list[tuple[str, str]]:
    return [(n, name.strip()) for n, name in _TASK.findall(text)]


def _age(seconds: float) -> str:
    minutes = int(max(seconds, 0) // 60)
    if minutes < 1:
        return "under a minute"
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60} min"


def _state(run: Run, now: float) -> str:
    if run.ledger.interrupted is not None:
        return f"interrupted at {run.ledger.interrupted}"
    quiet = now - run.activity
    if quiet < STOPPED_AFTER:
        return f"live, last activity {_age(quiet)} ago"
    return f"stopped, no activity for {_age(quiet)}"


def describe(run: Run, now: float) -> str:
    ledger = run.ledger
    lines = [
        f"Run: {run.slug}",
        f"Worktree: {run.worktree} (branch {run.branch})",
        f"Scratch: {run.scratch}/" if run.scratch else "Scratch: unknown",
        f"Plan: {ledger.plan or 'not named on the ledger first line'}",
    ]
    if run.tasks is None:
        lines += ["Tasks: unknown, the plan can't be read", "Current: unknown"]
    else:
        planned = [t for t in run.tasks if not t[0].startswith("R")]
        rework = [t for t in run.tasks if t[0].startswith("R")]
        done = sum(n in ledger.complete for n, _ in planned)
        blocked = sum(n in ledger.blocked for n, _ in planned)
        lines.append(
            f"Tasks: {done} of {len(planned)} complete"
            + (f", {blocked} blocked" if blocked else "")
        )
        if rework:
            redone = sum(n in ledger.complete for n, _ in rework)
            lines.append(f"Rework: {redone} of {len(rework)} complete")
        left = [
            (n, name)
            for n, name in planned + rework
            if n not in ledger.complete and n not in ledger.blocked
        ]
        since = (
            f", {_age(now - run.task_start[1])} since {run.task_start[0]}"
            if run.task_start
            else ""
        )
        lines.append(
            f"Current: Task {left[0][0]}: {left[0][1]}{since}"
            if left
            else "Current: none, every task is complete or blocked"
        )
    commit = run.last_commit
    lines += [
        f"Last commit: {commit.sha} {commit.subject} ({_age(now - commit.when)} ago)"
        if commit
        else "Last commit: none",
        f"Heartbeat: {_age(now - run.heartbeat)} ago"
        if run.heartbeat is not None
        else "Heartbeat: none",
        f"Orchestrator: {run.orchestrator or 'not recorded'}",
        *(
            [f"Running: {kind} for {_age(now - start)}" for kind, start in run.running]
            or ["Running: none"]
        ),
        f"State: {_state(run, now)}",
    ]
    if ledger.questions:
        lines.append(f"Open questions: {len(ledger.questions)}")
        lines += [f"  {q}" for q in ledger.questions]
    if ledger.spec_rulings:
        lines.append(f"Rulings for the user: {len(ledger.spec_rulings)}")
        lines += [f"  {r}" for r in ledger.spec_rulings]
    if ledger.blocked:
        lines.append(f"Blocked: {len(ledger.blocked)}")
        lines += [f"  Task {n}: {why}" for n, why in ledger.blocked.items()]
    return "\n".join(lines)


def _worktrees(target: Path) -> list[tuple[Path, str]]:
    out = git_output(target, "worktree", "list", "--porcelain") or ""
    found: list[tuple[Path, str]] = []
    for block in out.split("\n\n"):
        fields = dict(line.split(" ", 1) for line in block.splitlines() if " " in line)
        if "worktree" in fields:
            branch = fields.get("branch", "").removeprefix("refs/heads/")
            found.append((Path(fields["worktree"]), branch or "detached HEAD"))
    return found


def _mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _last_commit(tree: Path) -> Commit | None:
    out = git_output(tree, "log", "-1", "--format=%h%x00%s%x00%ct")
    if not out:
        return None
    sha, subject, when = out.split("\0")
    return Commit(sha, subject, float(when))


def scratch_dir(tree: Path, slug: str) -> Path | None:
    """Where a run's check trees and temporary files go: under the git dir of
    the worktree holding its ledger, out of `git status` and every test glob."""
    git_dir = git_output(tree, "rev-parse", "--absolute-git-dir")
    return Path(git_dir) / "alpha" / "tmp" / slug if git_dir else None


def _running(tree: Path) -> list[tuple[str, float]]:
    """The agents the hooks recorded in the worktree, newest first."""
    agents: list[tuple[str, float]] = []
    for path in (tree / AGENTS).glob("*"):
        kind, start = _read(path), _mtime(path)
        if kind is not None and start is not None:
            agents.append((kind.strip(), start))
    return sorted(agents, key=lambda agent: agent[1], reverse=True)


def _task_start(tree: Path, ledger_text: str, plan: str) -> tuple[str, float] | None:
    """The head commit of the last `complete` line, else the plan's last
    commit; none when git can't read it (a rebase moved the head)."""
    heads = _COMPLETE_HEAD.findall(ledger_text)
    if heads:
        task, head = heads[-1]
        label, args = f"Task {task} completed", (head, "--")
    elif plan:
        label, args = "the plan was committed", ("--", plan)
    else:
        return None
    when = git_output(tree, "log", "-1", "--format=%ct", *args)
    return (label, float(when)) if when else None


def _edits(tree: Path) -> list[float]:
    """When each uncommitted file in the worktree last changed."""
    out = git_output(tree, "status", "--porcelain", "-z", "-uall") or ""
    times = [_mtime(tree / entry[3:]) for entry in out.split("\0") if len(entry) > 3]
    return [t for t in times if t is not None]


def _ledgers(target: Path, slug: str | None) -> list[tuple[Path, Path, str]]:
    """Every ledger in any worktree of `target`'s repository, or those whose
    folder is `slug` or ends in `-<slug>`, each with its worktree and branch."""
    found = [
        (ledger, tree, branch)
        for tree, branch in _worktrees(target)
        for ledger in (tree / NOTES).glob("*/progress.md")
        if slug is None
        or ledger.parent.name == slug
        or ledger.parent.name.endswith(f"-{slug}")
    ]
    if not found:
        named = f" for {slug}" if slug else ""
        raise RunError(
            f"No build ledger{named} in {NOTES}/ of any worktree `git worktree "
            f"list` names from {target}. Start a build with /alpha:execute or "
            "/alpha:autopilot, or name the folder of one that is running."
        )
    return found


def find_run(target: Path, slug: str | None) -> Run:
    """The newest of the ledgers `slug` matches."""
    found = _ledgers(target, slug)
    ledger_path, tree, branch = max(found, key=lambda f: _mtime(f[0]) or 0.0)
    text = _read(ledger_path)
    if text is None:
        raise RunError(
            f"{ledger_path} can't be read as text. Check its permissions, then retry."
        )
    ledger = read_ledger(text)
    plan_text = _read(tree / ledger.plan) if ledger.plan else None
    beat = _mtime(tree / HEARTBEAT)
    heartbeat = (_read(tree / HEARTBEAT) or "").strip()
    agent = heartbeat.removeprefix("orchestrator:").strip() or None
    commit = _last_commit(tree)
    times = [beat, _mtime(ledger_path), commit.when if commit else None]
    return Run(
        slug=ledger_path.parent.name,
        worktree=tree,
        branch=branch,
        ledger=ledger,
        tasks=plan_tasks(plan_text) if plan_text is not None else None,
        last_commit=commit,
        heartbeat=beat,
        orchestrator=agent,
        activity=max([t for t in times if t is not None] + _edits(tree)),
        running=_running(tree),
        task_start=_task_start(tree, text, ledger.plan),
        scratch=scratch_dir(tree, ledger_path.parent.name),
    )


def run_status(target: Path, slug: str | None) -> str:
    return describe(find_run(target, slug), time.time())


def _one_ledger(target: Path, slug: str) -> tuple[Path, Path]:
    """The ledger whose folder is `slug`, else the only one ending in
    `-<slug>`: the newest of several could be another, live run."""
    found = _ledgers(target, slug)
    matches = [f for f in found if f[0].parent.name == slug] or found
    if len(matches) > 1:
        folders = ", ".join(str(ledger.parent) for ledger, _, _ in matches)
        raise RunError(
            f"{len(matches)} build ledgers match {slug}: {folders}. Pass the full "
            "folder name of the one to clean."
        )
    ledger, tree, _ = matches[0]
    return ledger, tree


def _remove(path: Path) -> OSError | None:
    try:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
    except OSError as e:
        return e
    return None


def clean_run(target: Path, slug: str) -> tuple[list[Path], list[str]]:
    """Remove a finished build's check trees, scratch and ledger folder, and
    the worktree's agent records and heartbeat when no other ledger there
    owns them; return what it removed and what it couldn't. The scratch
    stays while a check tree in it does, and the ledger while anything does,
    so a rerun finds the run. Every other note, the worktree and its branch
    stay."""
    ledger, tree = _one_ledger(target, slug)
    scratch = scratch_dir(tree, ledger.parent.name)
    rerun = f"remove it by hand, then rerun `alpha run clean {target} {slug}`"
    removed: list[Path] = []
    problems: list[str] = []
    if scratch is not None:
        for check, _ in _worktrees(tree):
            if not check.resolve().is_relative_to(scratch.resolve()):
                continue
            # git wants --force twice for a locked tree; this one is the run's.
            done = git(tree, "worktree", "remove", "--force", "--force", str(check))
            if done.returncode == 0:
                removed.append(check)
            else:
                why = done.stderr.strip()
                problems.append(f"can't remove the check tree {check}: {why}; {rerun}")
    others = [p for p in (tree / NOTES).glob("*/progress.md") if p != ledger]
    paths = [] if others else [tree / AGENTS, tree / HEARTBEAT]
    if scratch is not None and not problems:
        paths.insert(0, scratch)
    for path in [*paths, ledger.parent]:
        if path == ledger.parent and problems:
            break
        if not path.exists():
            continue
        if (error := _remove(path)) is None:
            removed.append(path)
        else:
            problems.append(f"can't remove {path}: {error}; {rerun}")
    git_output(tree, "worktree", "prune")
    return removed, problems
