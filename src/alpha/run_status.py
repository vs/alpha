"""The state of a full-track build, read from its ledger in whichever worktree
holds it: what `alpha status --build` prints."""

import contextlib
import os
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from alpha.plan_check import (
    ITEM_NAME,
    TASK_HEADING,
    malformed_headings,
    task_names,
    task_numbers,
)
from alpha.shell import git, git_output, literal

NOTES = ".claude/alpha/notes"
HEARTBEAT = f"{NOTES}/heartbeat"
AGENTS = f"{NOTES}/agents"
# The hooks beat on every agent's Bash call, and edits, commits and ledger
# lines count too. A command the harness moves to the background after
# 180 s runs on with no hook event, so a healthy run can read `stopped`;
# the launcher's resume message makes that harmless.
STOPPED_AFTER = 20 * 60
DISK_FLOOR = 10 * 2**30

_STAMP = r"(?:\d{4}-\d\d-\d\dT\d\d:\d\dZ )?"
_NAME = rf"\({ITEM_NAME}\)"
_TASK = rf"Task (R?\d+) {_NAME}"
_COMPLETE = re.compile(rf"^(?:- )?{_STAMP}{_TASK}: complete\b", re.M)
_COMPLETE_HEAD = re.compile(
    rf"^(?:- )?{_STAMP}(Task R?\d+ {_NAME}): "
    r"complete \(commits [0-9a-f]+\.\.([0-9a-f]+)\b",
    re.M,
)
_BLOCKED = re.compile(rf"^(?:- )?{_STAMP}({_TASK}): blocked — (.*)$", re.M)
_QUESTION = re.compile(rf"^(?:- )?{_STAMP}((Q(\d+) {_NAME}): .*)$", re.M)
_ANSWERED = re.compile(rf"^(?:- )?{_STAMP}Q(\d+): answered\b", re.M)
_AMENDED = re.compile(rf"^(?:- )?{_STAMP}Q(\d+) amended: (.*)$", re.M)
_RULING = re.compile(
    rf"^(?:- )?{_STAMP}(?P<line>(?P<task>Task (?P<n>R?\d+) {_NAME}): "
    rf"Ruling (?P<k>\d+) (?P<name>{_NAME}) "
    r"\[(?P<scope>product|principle|build) (?P<cost>none|low|medium|high)\]: .*)$",
    re.M,
)
_COVERS = re.compile(
    rf"^(?:- )?{_STAMP}Q\d+ (?:{_NAME}|amended): .* — covers: (.*)$", re.M
)
_COVERED = re.compile(rf"{_TASK} ruling (\d+) {_NAME}")
CLASSES = ("high", "medium", "low", "none")
_BUILD = re.compile(rf"^(?:- )?{_STAMP}Build: (interrupted|resumed)(?: — (.*))?$", re.M)

_GAP = "<two-or-three-words>"
# What a line is about: a question's text up to its kind, or a line's own task
_SUBJECT = re.compile(
    r"(?:(Q\d+(?: \([^()]*\)| amended)?: )([^:—]*)|(Task R?\d+(?: \([^()]*\))?)): "
)
_UNNAMED_RULING = re.compile(
    rf"Task R?\d+(?: \([^()]*\))?: Ruling\b(?! (?:\d+ )?{_NAME})"
)
_TAG = r"\[(?:product|principle|build) (?:none|low|medium|high)\]"
_UNNAMED_QUESTION = re.compile(rf"(Q\d+)(?! {_NAME})(?: \([^()]*\))?: (?!answered\b)")
_ASKS = re.compile(rf"Q(\d+) (?:{_NAME}|(amended)): ")
_LEDGER_HEAD = re.compile(r"# Ledger: [^`\s][^`]*\.md")
_RULING_START = re.compile(rf"{_TASK}: Ruling\b")
_RULING_IN = re.compile(
    rf"({_TASK}): Ruling "
    rf"({_NAME} {_TAG}: .+ — .+ — .+)"
)
_RULING_FORM = (
    "`Task <N> (<name>): Ruling (<name>) [<scope> <class>]: <what> — <why> — "
    "<cost if wrong>`, <scope> product, principle or build, <class> none, low, "
    "medium or high, and no number (record numbers it)"
)
_CHECKED = (
    (
        re.compile(rf"{_TASK}: Delta\b"),
        re.compile(rf'{_TASK}: Delta: (?:spec|plan) .+: ".*" -> ".*"'),
        '`Task <N> (<name>): Delta: <spec|plan> <anchor>: "<before>" -> "<after>"`, '
        "both texts in double quotes",
    ),
    (
        re.compile(rf"Q\d+ {_NAME}: (?!answered\b)"),
        re.compile(rf"Q\d+ {_NAME}: .+ — provisional: .+ — affects: .+"),
        "`Q<n> (<name>): <task>: <kind>: <question> — provisional: <what the build "
        "does meanwhile> — affects: <tasks>`, then ` — alternatives: …` or ` — spec "
        "before: … — after: …`, then ` — covers: Task <N> (<name>) ruling <k> "
        "(<name>), …` for the product and principle rulings it asks about",
    ),
)
_UNCHECKED = re.compile(
    rf"{_TASK}: (?:complete\b|blocked — |denied\b|paused\b|orchestrator fix\b)"
    r"|Q\d+ amended: |Q\d+: answered\b"
    r"|Checkpoint after Task R?\d+:|Checkpoint review after Task R?\d+: complete"
    r"|Final:|Pre-flight:|Build: (?:interrupted(?: — .+)?|resumed)$|Run need: added\b"
)
_FORMS = (
    "`Task <N> (<name>): complete (commits <base>..<head>, tests: …)`, "
    "`Task <N> (<name>): Ruling (<name>) [<scope> <class>]: <what> — <why> — "
    "<cost if wrong>`, "
    '`Task <N> (<name>): Delta: <spec|plan> <anchor>: "<before>" -> "<after>"`, '
    "`Task <N> (<name>): blocked|denied|paused|orchestrator fix — …`, "
    "`Q<n> (<name>): <task>: <kind>: <question> — provisional: … — affects: …`, "
    "`Q<n> amended: …`, `Q<n>: answered — … — kept|rework`, "
    "`Checkpoint after Task <N>: …`, `Checkpoint review after Task <N>: complete`, "
    "`Final: …`, `Pre-flight: …`, `Build: interrupted — …`, `Build: resumed`, "
    "`Run need: added …`"
)


class RunError(Exception):
    """No ledger to report on, or a line it can't record."""


@dataclass(frozen=True)
class Ledger:
    plan: str
    complete: frozenset[str]
    blocked: dict[str, str]  # by number, `Task <N> (<name>): <why>`, blocked now
    questions: list[str]  # the open ones, as written or as last amended
    # product and principle rulings no question covers, costliest first
    user_rulings: list[str]
    interrupted: str | None  # the step, when the last Build: line says interrupted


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
    # each one's number, name and title, or why they can't be counted
    tasks: list[tuple[str, str, str]] | str
    last_commit: Commit | None
    heartbeat: float | None
    orchestrator: str | None
    activity: float  # the newest of the heartbeat, ledger, commit and edits
    running: list[tuple[str, float]]  # agent type, start time; newest first
    task_start: tuple[str, float] | None  # what the current task's age counts from
    scratch: Path | None
    free_disk: int | None  # bytes free on the worktree's filesystem

    @property
    def tasks_left(self) -> list[tuple[str, str, str]] | None:
        """The tasks neither complete nor blocked, in plan order, or None
        when they can't be counted."""
        if isinstance(self.tasks, str):
            return None
        done = self.ledger.complete | self.ledger.blocked.keys()
        return [task for task in self.tasks if task[0] not in done]


def read_ledger(text: str) -> Ledger:
    """The ledger is append-only, so a line supersedes the ones above it: a
    task's `complete` line ends its block, and an answer ends every block,
    since the resumed run writes a fresh `blocked` line for a task still
    blocked. A `product` or `principle` ruling waits for the user until the
    `covers:` clause of a question, or of an amended one, names it."""
    first = text.split("\n", 1)[0]
    answered = set(_ANSWERED.findall(text))
    amended = dict(_AMENDED.findall(text))
    builds = _BUILD.findall(text)
    blocked: dict[str, str] = {}
    for line in text.splitlines():
        if complete := _COMPLETE.match(line):
            blocked.pop(complete[1], None)
        elif block := _BLOCKED.match(line):
            blocked[block[2]] = f"{block[1]}: {block[3]}"
        elif _ANSWERED.match(line):
            blocked.clear()
    covered = {
        ruling
        for clause in _COVERS.findall(text)
        for ruling in _COVERED.findall(clause)
    }
    rulings = [
        ruling
        for ruling in _RULING.finditer(text)
        if ruling["scope"] in ("product", "principle")
        and (ruling["n"], ruling["k"]) not in covered
    ]
    rulings.sort(key=lambda ruling: CLASSES.index(ruling["cost"]))
    return Ledger(
        plan=first.removeprefix("# Ledger: ").strip()
        if first.startswith("# Ledger: ")
        else "",
        complete=frozenset(_COMPLETE.findall(text)),
        blocked=blocked,
        questions=[
            f"{question}: {amended[n]}" if n in amended else line
            for line, question, n in _QUESTION.findall(text)
            if n not in answered
        ],
        user_rulings=[ruling["line"] for ruling in rulings],
        interrupted=(builds[-1][1] or "a step it didn't name")
        if builds and builds[-1][0] == "interrupted"
        else None,
    )


def stamp(now: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(now))


def _covers_problem(line: str, ledger_text: str) -> str | None:
    """What keeps the line's `covers:` clause from naming its rulings as the
    ledger does: one it misses would wait for the user as if no question
    asked about it."""
    covers = _COVERS.match(line)
    if covers is None:
        return None
    rulings = {
        (ruling["n"], ruling["k"]): f"{ruling['task']} ruling {ruling['k']} "
        f"{ruling['name']}"
        for ruling in _RULING.finditer(ledger_text)
    }
    if set(covers[1].split(", ")) <= set(rulings.values()):
        return None
    named: list[str | None] = []
    task = ""
    bare = re.sub(r"\([^()]*\)", "", covers[1])
    for ref in re.finditer(r"Task (R?\d+)\b|\b(\d+)\b", bare):
        if ref[1]:
            task = ref[1]
        else:
            named.append(rulings.get((task, ref[2])))
    known = [ruling for ruling in named if ruling]
    if known and len(known) == len(named):
        return (
            "its covers: clause must name each ruling: write — covers: "
            f"{', '.join(known)}"
        )
    return (
        f"its covers: clause, `{covers[1]}`, names a ruling the ledger doesn't have: "
        "write each one as Task <N> (<name>) ruling <k> (<name>), comma-separated"
    )


def _number_problem(line: str, ledger_text: str) -> str | None:
    """Why a question can't take its number, or an amendment find its
    question: an answer closes every question of its number."""
    asks = _ASKS.match(line)
    if asks is None:
        return None
    asked = {n for *_, n in _QUESTION.findall(ledger_text)}
    answered = set(_ANSWERED.findall(ledger_text))
    used = asked | answered
    free = f"Q{max(map(int, used), default=0) + 1}"
    if asks[2]:
        if asks[1] in asked - answered:
            return None
        return (
            f"the ledger has no open question Q{asks[1]} to amend: ask it as {free} "
            f"({_GAP}): …"
        )
    return f"Q{asks[1]} is taken: number it {free}" if asks[1] in used else None


def _name_problem(line: str, names: dict[str, str] | None) -> str | None:
    """What keeps an item the line names from having its name, with the form
    to write. `names` are the plan's task names by number, None when the plan
    can't be read."""
    subject = _SUBJECT.match(line)
    asked, field, own = subject.groups("") if subject else ("", "", "")
    about = re.sub(r"\btask", "Task", field) + own
    tasks = {n: f"Task {n} ({(names or {}).get(n, _GAP)})" for n in task_numbers(about)}
    about_task = f"{' and '.join(tasks.values())}: " if tasks else ""
    if _UNNAMED_RULING.match(line):
        tag = re.search(_TAG, line)
        return (
            f"a ruling needs its name: {about_task}Ruling ({_GAP}) "
            f"{tag[0] if tag else '[<scope> <class>]'}: …"
        )
    if question := _UNNAMED_QUESTION.match(line):
        return f"a question needs its name: {question[1]} ({_GAP}): {about_task}…"
    missing = [n for n in tasks if names is not None and n not in names]
    if missing:
        known = ", ".join(f"Task {n} ({name})" for n, name in (names or {}).items())
        return (
            f"the plan has no heading `## Task {missing[0]} (<name>): <title>`: write "
            f"one of its tasks ({known or 'it has none'}), or fix the plan first"
        )
    named = "|".join(map(re.escape, tasks.values())) if names else _TASK
    if tasks and task_numbers(re.sub(named, "", about)):
        return f"a task needs its name: {asked}{about_task}…"
    return None


def check_line(line: str, ledger_text: str, names: dict[str, str] | None) -> str:
    """The line as the ledger stores it, unstamped: one of the forms status
    reads, each item in it named, a ruling numbered one more than its task's
    last in `ledger_text`. Two rulings may share a name: the task and the
    number tell them apart."""
    refused = f"Nothing recorded: `{line}`"
    problem = (
        _name_problem(line, names)
        or _number_problem(line, ledger_text)
        or _covers_problem(line, ledger_text)
    )
    if problem:
        raise RunError(f"{refused}, since {problem}")
    if _RULING_START.match(line):
        ruling = _RULING_IN.fullmatch(line)
        if ruling is None:
            raise RunError(f"{refused} isn't a ruling. Write it as {_RULING_FORM}.")
        task, number, rest = ruling.groups()
        last = max(
            (int(r["k"]) for r in _RULING.finditer(ledger_text) if r["n"] == number),
            default=0,
        )
        return f"{task}: Ruling {last + 1} {rest}"
    for start, form, expected in _CHECKED:
        if start.match(line):
            if not form.fullmatch(line):
                raise RunError(f"{refused} isn't of its form. Write it as {expected}.")
            return line
    if _UNCHECKED.match(line):
        return line
    raise RunError(
        f"{refused} is no ledger line. Write it without a time stamp (record "
        f"adds it) in one of these forms, <N> a task number or R<m>: {_FORMS}."
    )


def plan_tasks(text: str | None) -> list[tuple[str, str, str]] | str:
    """Each task's number, name and title in plan order, or why they can't be
    counted: a task left out would make an unfinished build look finished."""
    if text is None:
        return "the plan can't be read"
    if malformed := malformed_headings(text):
        return (
            f"the plan's heading `{malformed[0]}` isn't of its form: write "
            "## Task <N> (<name>): <title>"
        )
    tasks = [(n, name, title.strip()) for n, name, title in TASK_HEADING.findall(text)]
    return tasks or "the plan has no task"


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
    state = "finished" if run.tasks_left == [] else "stopped"
    return f"{state}, no activity for {_age(quiet)}"


def _disk(run: Run) -> str:
    if run.free_disk is None:
        return "Disk: unknown"
    gib = round(run.free_disk / 2**30, 1)
    floor = DISK_FLOOR // 2**30
    if run.free_disk >= DISK_FLOOR:
        return f"Disk: {gib:.1f} GiB free"
    return (
        f"Disk: {min(gib, floor - 0.1):.1f} GiB free, under the {floor} GiB "
        f"floor: run alpha build clean {run.worktree} {run.slug} --scratch "
        "between tasks"
    )


def describe(run: Run, now: float) -> str:
    ledger = run.ledger
    lines = [
        f"Build: {run.slug}",
        f"Worktree: {run.worktree} (branch {run.branch})",
        f"Scratch: {run.scratch}/" if run.scratch else "Scratch: unknown",
        _disk(run),
        f"Plan: {ledger.plan or 'not named on the ledger first line'}",
    ]
    if isinstance(run.tasks, str):
        lines += [f"Tasks: unknown, {run.tasks}", "Current: unknown"]
    else:
        planned = [t for t in run.tasks if not t[0].startswith("R")]
        rework = [t for t in run.tasks if t[0].startswith("R")]
        done = sum(n in ledger.complete for n, *_ in planned)
        blocked = sum(n in ledger.blocked for n, *_ in planned)
        lines.append(
            f"Tasks: {done} of {len(planned)} complete"
            + (f", {blocked} blocked" if blocked else "")
        )
        if rework:
            redone = sum(n in ledger.complete for n, *_ in rework)
            lines.append(f"Rework: {redone} of {len(rework)} complete")
        since = (
            f", {_age(now - run.task_start[1])} since {run.task_start[0]}"
            if run.task_start
            else ""
        )
        if run.tasks_left:
            n, name, title = run.tasks_left[0]
            lines.append(f"Current: Task {n} ({name}): {title}{since}")
        else:
            lines.append("Current: none, every task is complete or blocked")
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
    if ledger.user_rulings:
        lines.append(f"Rulings for the user: {len(ledger.user_rulings)}")
        lines += [f"  {r}" for r in ledger.user_rulings]
    if ledger.blocked:
        lines.append(f"Blocked: {len(ledger.blocked)}")
        lines += [f"  {task}" for task in ledger.blocked.values()]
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
        label, args = f"{task} completed", (head, "--")
    elif plan:
        label, args = "the plan was committed", ("--", literal(plan))
    else:
        return None
    when = git_output(tree, "log", "-1", "--format=%ct", *args)
    return (label, float(when)) if when else None


def _free_disk(tree: Path) -> int | None:
    try:
        return shutil.disk_usage(tree).free
    except OSError:
        return None


def _edits(tree: Path) -> list[float]:
    """When each uncommitted file in the worktree last changed."""
    out = git_output(tree, "status", "--porcelain", "-z", "-uall") or ""
    times = [_mtime(tree / entry[3:]) for entry in out.split("\0") if len(entry) > 3]
    return [t for t in times if t is not None]


def _ledger_text(path: Path) -> str:
    text = _read(path)
    if text is None:
        raise RunError(
            f"{path} can't be read as text. Check its permissions, then retry."
        )
    return text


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
            f"list` names from {target}. A ledger is {NOTES}/<slug>/progress.md, "
            "its first line # Ledger: <plan path>. Start a build with "
            "/alpha:execute or /alpha:autopilot, or name the folder of one that "
            "is running."
        )
    return found


def find_run(target: Path, slug: str | None) -> Run:
    """The newest of the ledgers `slug` matches."""
    found = _ledgers(target, slug)
    ledger_path, tree, branch = max(found, key=lambda f: _mtime(f[0]) or 0.0)
    text = _ledger_text(ledger_path)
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
        tasks=plan_tasks(plan_text),
        last_commit=commit,
        heartbeat=beat,
        orchestrator=agent,
        activity=max([t for t in times if t is not None] + _edits(tree)),
        running=_running(tree),
        task_start=_task_start(tree, text, ledger.plan),
        scratch=scratch_dir(tree, ledger_path.parent.name),
        free_disk=_free_disk(tree),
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
            "folder name of the run."
        )
    ledger, tree, _ = matches[0]
    return ledger, tree


def _plan_names(
    ledger: Path, tree: Path, text: str, line: str
) -> dict[str, str] | None:
    """The plan's task names by number, None while it can't be read, as before
    a conversion writes it: `line` may rule then, but complete no task."""
    first = text.split("\n", 1)[0]
    fix = f"fix the first line of {ledger}, then record the line again"
    if not _LEDGER_HEAD.fullmatch(first.rstrip()):
        raise RunError(
            f"Nothing recorded: `{first}` isn't `# Ledger: <plan path>`, the path from "
            f"the worktree's root, as in # Ledger: docs/alpha/features/<name>/plan.md: "
            f"{fix}."
        )
    path = tree / read_ledger(text).plan
    plan = _read(path)
    if plan is None and _COMPLETE.match(line):
        raise RunError(
            f"Nothing recorded: `{line}` completes a task, and alpha can't read the "
            f"plan {path}: {fix}."
        )
    return None if plan is None else task_names(plan)


def record_line(target: Path, slug: str, line: str, now: float) -> str:
    """Append `line`, checked and stamped, to the ledger of the run `slug`
    names, and move the heartbeat as the hooks do: its time, never its text."""
    ledger, tree = _one_ledger(target, slug)
    text = _ledger_text(ledger)
    names = _plan_names(ledger, tree, text, line)
    stored = f"{stamp(now)} {check_line(line, text, names)}"
    try:
        with ledger.open("a", encoding="utf-8") as out:
            out.write(("" if text.endswith("\n") else "\n") + stored + "\n")
    except OSError as e:
        raise RunError(
            f"Can't append to {ledger}: {e.strerror or e}. Check its permissions "
            "and free space, then retry."
        ) from None
    with contextlib.suppress(OSError):
        os.utime(tree / HEARTBEAT, (now, now))
    return stored


def _remove(path: Path) -> OSError | None:
    try:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
    except OSError as e:
        return e
    return None


def _remove_check_trees(
    tree: Path, scratch: Path, again: str
) -> tuple[list[Path], list[str]]:
    """Remove the check trees in `scratch`; return those it removed, and what
    is wrong with each other one and how to go on, up to the rerun `again`."""
    removed: list[Path] = []
    problems: list[str] = []
    for check, _ in _worktrees(tree):
        if not check.resolve().is_relative_to(scratch.resolve()):
            continue
        # git wants --force twice for a locked tree; this one is the run's.
        done = git(tree, "worktree", "remove", "--force", "--force", str(check))
        if done.returncode == 0:
            removed.append(check)
            continue
        why = done.stderr.strip()
        if check in (listed for listed, _ in _worktrees(tree)):
            fix = f"{why}; run `git worktree remove --force --force {check}`"
        else:
            fix = (
                "git dropped its registration but couldn't delete its files "
                f"({why}); fix that and delete {check} by hand"
            )
        problems.append(f"can't remove the check tree {check}: {fix}, then {again}")
    return removed, problems


def clean_run(
    target: Path, slug: str, scratch_only: bool = False
) -> tuple[list[Path], list[str]]:
    """Remove a finished build's check trees, scratch and ledger folder, and
    the worktree's agent records and heartbeat when no other ledger there
    owns them; return what it removed and what it couldn't. The scratch
    stays while a check tree in it does, and the ledger while anything does,
    so a rerun finds the run. Every other note, the worktree and its branch
    stay. `scratch_only` removes only the check trees and the scratch, so a
    running build keeps its record."""
    ledger, tree = _one_ledger(target, slug)
    scratch = scratch_dir(tree, ledger.parent.name)
    flag = " --scratch" if scratch_only else ""
    again = f"rerun `alpha build clean {target} {slug}{flag}`"
    rerun = f"remove it by hand, then {again}"
    removed: list[Path] = []
    problems: list[str] = []
    if scratch is not None:
        removed, problems = _remove_check_trees(tree, scratch, again)
    others = [p for p in (tree / NOTES).glob("*/progress.md") if p != ledger]
    shared = [] if others else [tree / AGENTS, tree / HEARTBEAT]
    paths = [] if scratch_only else [*shared, ledger.parent]
    if scratch is not None and not problems:
        paths.insert(0, scratch)
    for path in paths:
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
