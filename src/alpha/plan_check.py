"""The mechanical part of a plan's self-review: every task has a name, every
path a task lists exists or is new as its verb says, every task reference
names a task the plan has, in an order the build can follow, and every task's
commit subject passes the project's commit-msg hook. What `alpha plan check`
prints."""

import re
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from alpha.shell import git_output, run_command

ITEM_NAME = r"[a-z0-9]+(?:-[a-z0-9]+){1,2}"
TASK_HEADING = re.compile(
    rf"^## Task (?P<number>R?\d+) \((?P<name>{ITEM_NAME})\): (?P<title>.+)$", re.M
)
_SECTION = re.compile(r"^## (.+)$", re.M)
_ANY_TASK = re.compile(r"##\s+Task\s+(?P<number>R?\d+)\b", re.I)
_UNNAMED_TASK = re.compile(r"## Task R?\d+: (?P<title>.+)")
_FIELD = re.compile(r"^- (Files|Interfaces):(.*?)(?=^- |\Z)", re.M | re.S)
_FILES_TOKEN = re.compile(r"`([^`]+)`|\b(create|change|test)s?\b")
_PATH = re.compile(r"[\w.@+/-]+")
_NAMED = r"(?: \([\w-]+\))?"  # a reference may carry the task's name
_REFS = re.compile(
    rf"\bTasks? (R?\d+{_NAMED}(?:(?:,? and |, | or | to |-)R?\d+{_NAMED})*)"
)
_ID = re.compile(rf"(R?\d+){_NAMED}")
_NAMED_ID = re.compile(rf"(R?\d+) \(({ITEM_NAME})\)")
_NAME = re.compile(r"`([^`]+)`")
_FROM = re.compile(r"\((Tasks? (?:[^()]|\([^)]*\))*)\)")
_POSSESSIVE = re.compile(rf"\bTask (R?\d+){_NAMED}'s ((?:`[^`]+`(?:,? and |, )?)+)")
_PRODUCES = re.compile(r"\b(?:produces|defines)\b", re.I)
_CONSUMES = re.compile(r"\bconsumes\b", re.I)
_PRODUCING = re.compile(
    rf"{_PRODUCES.pattern}.*?(?={_CONSUMES.pattern}|\Z)", re.I | re.S
)
_CHECKPOINT = re.compile(rf"^- After Task (R?\d+){_NAMED}:", re.M)
_SUBJECT = re.compile(r"^`([^`\n]+)`[ \t]*$", re.M)
_HOOK = ".claude/alpha/hooks/commit_msg.py"
_HOOK_SECONDS = 10


@dataclass(frozen=True)
class _Section:
    where: str  # "Task 3", "Review Focus", or "The plan's introduction"
    task: str | None  # the task's id, for a task section
    heading: str  # its whole line, empty for the introduction
    text: str


def _sections(plan: str) -> list[_Section]:
    heads = list(_SECTION.finditer(plan))
    found = [
        _Section(
            "The plan's introduction",
            None,
            "",
            plan[: heads[0].start()] if heads else plan,
        )
    ]
    for i, head in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(plan)
        task = _ANY_TASK.match(head.group())
        number = task["number"].upper() if task else None
        found.append(
            _Section(
                f"Task {number}" if number else head.group(1).strip(),
                number,
                head.group().strip(),
                plan[head.end() : end],
            )
        )
    return found


def _is_malformed(heading: str) -> bool:
    """Whether a `##` line starts as a task's heading but isn't one."""
    return bool(_ANY_TASK.match(heading)) and not TASK_HEADING.match(heading)


def malformed_headings(plan: str) -> list[str]:
    """Each line of `plan` that starts as a task's heading but isn't one."""
    lines = [head.group().strip() for head in _SECTION.finditer(plan)]
    return [line for line in lines if _is_malformed(line)]


def task_names(plan: str) -> dict[str, str]:
    """The name of each task, by its number."""
    return {head["number"]: head["name"] for head in TASK_HEADING.finditer(plan)}


def task_numbers(text: str) -> list[str]:
    """The number of each task `text` names."""
    return [i for ref in _REFS.findall(text) for i in _ID.findall(ref)]


def _heading_problems(section: _Section) -> list[str]:
    if not _is_malformed(section.heading):
        return []
    if unnamed := _UNNAMED_TASK.match(section.heading):
        return [
            f"{section.where} has no name: write ## {section.where} "
            f"(<two-or-three-words>): {unnamed['title']}"
        ]
    return [
        f"{section.where}'s heading `{section.heading}` isn't of its form: write "
        f"## {section.where} (<name>): <title>, the name two or three kebab-case words"
    ]


def _wrong_names(section: _Section, names: dict[str, str]) -> list[str]:
    """Each reference whose name is another task's than its number."""
    named = [n for ref in _REFS.findall(section.text) for n in _NAMED_ID.findall(ref)]
    return [
        f"{section.where} names Task {i} ({name}), but Task {i} is ({names[i]}); "
        "fix the number or the name."
        for i, name in dict.fromkeys(named)
        if name != names.get(i, name)
    ]


def _field(section: _Section, name: str) -> str:
    for match in _FIELD.finditer(section.text):
        if match.group(1) == name:
            return match.group(2)
    return ""


def _without_asides(text: str) -> str:
    """Files text without its parentheses, which name files a task mentions
    rather than writes."""
    while True:
        bare = re.sub(r"\([^()]*\)", "", text)
        if bare == text:
            return text
        text = bare


def _paths(files: str) -> list[tuple[str, str]]:
    """Each path the Files text lists, with the verb before it."""
    verb = "change"
    found: list[tuple[str, str]] = []
    for match in _FILES_TOKEN.finditer(_without_asides(files)):
        if match.group(2):
            verb = match.group(2)
            continue
        token = match.group(1).split("::")[0]
        looks_like_path = "/" in token or re.search(r"\.\w+$", token)
        if _PATH.fullmatch(token) and looks_like_path:
            found.append((verb, token))
    return found


def _covered(path: str, created: set[str]) -> bool:
    """Whether `path` is created, itself or as part of a created folder."""
    return any(path == c or (c.endswith("/") and path.startswith(c)) for c in created)


def _mentions(text: str, name: str) -> bool:
    """Whether `text` names `name` as a whole word, or each part of a
    qualified `A::b` or `A.b`."""

    def word(w: str) -> bool:
        return re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text) is not None

    return word(name) or all(word(p) for p in re.split(r"::|\.", name) if p)


def _path_problems(
    tasks: list[_Section], exists: Callable[[str], bool]
) -> dict[str, list[str]]:
    created: dict[str, str] = {}
    problems: dict[str, list[str]] = {}
    for section in tasks:
        listed = _paths(_field(section, "Files"))
        mine: list[str] = []
        for verb, path in listed:
            if verb != "create":
                continue
            if path in created:
                mine.append(
                    f"{section.where} creates `{path}`, which Task {created[path]} "
                    "already creates; list it under change."
                )
            elif exists(path):
                mine.append(
                    f"{section.where} creates `{path}`, which already exists; list "
                    "it under change."
                )
        own = {path for verb, path in listed if verb == "create"}
        for verb, path in listed:
            if (
                verb != "create"
                and not exists(path)
                and not _covered(path, {*created, *own})
            ):
                mine.append(
                    f"{section.where} {verb}s `{path}`, which doesn't exist and no "
                    "earlier task creates; fix the path, or list it under create."
                )
        for path in own:
            created.setdefault(path, str(section.task))
        problems[section.where] = mine
    return problems


def _consumed(interfaces: str) -> list[tuple[list[str], list[str]]]:
    """Each group of names the Interfaces text consumes, with the tasks it
    names them from."""
    consumes = _PRODUCES.split(interfaces, maxsplit=1)[0]
    groups: list[tuple[list[str], list[str]]] = []
    start = 0
    for match in _FROM.finditer(consumes):
        names = _NAME.findall(consumes[start : match.start()])
        groups.append((names, _ID.findall(match.group(1))))
        start = match.end()
    for match in _POSSESSIVE.finditer(consumes):
        groups.append((_NAME.findall(match.group(2)), [match.group(1)]))
    return groups


def _produced(section: _Section) -> str:
    """The part of a task's section that produces names."""
    interfaces = _field(section, "Interfaces")
    if _PRODUCES.search(interfaces) is None:
        kept = _CONSUMES.split(interfaces, maxsplit=1)[0]
        return section.text.replace(interfaces, kept, 1)
    return "".join(_PRODUCING.findall(interfaces))


def _interface_problems(
    section: _Section, order: dict[str, int], produced: dict[str, str]
) -> list[str]:
    problems: list[str] = []
    for names, ids in _consumed(_field(section, "Interfaces")):
        known = [i for i in ids if i in order]
        for name in names:
            sources = " and ".join(f"Task {i}" for i in known)
            late = [i for i in known if order[i] >= order[str(section.task)]]
            if late:
                problems.append(
                    f"{section.where} consumes `{name}` from {sources}, which comes "
                    "after it; reorder the tasks or fix the reference."
                )
            if known and not any(_mentions(produced[i], name) for i in known):
                problems.append(
                    f"{section.where} consumes `{name}` from {sources}, which doesn't "
                    "produce it; name the task that produces it."
                )
    return problems


def check_plan(plan: str, exists: Callable[[str], bool]) -> list[str]:
    """Every problem in `plan`, in plan order; `exists` says whether a path
    is in the repository now."""
    sections = _sections(plan)
    tasks = [s for s in sections if s.task is not None]
    order = {str(s.task): i for i, s in enumerate(tasks)}
    produced = {str(s.task): _produced(s) for s in tasks}
    paths = _path_problems(tasks, exists)
    names = task_names(plan)
    problems: list[str] = []
    for section in sections:
        problems += _heading_problems(section)
        problems += _wrong_names(section, names)
        problems += paths.get(section.where, [])
        if section.where != "Checkpoints":
            problems += [
                f"{section.where} names Task {i}, which the plan doesn't have."
                for i in dict.fromkeys(task_numbers(section.text))
                if i not in order
            ]
        if section.task is not None:
            problems += _interface_problems(section, order, produced)
        if section.where == "Checkpoints":
            for i in _CHECKPOINT.findall(section.text):
                if i not in order:
                    problems.append(
                        f"The checkpoint after Task {i} names a task the plan "
                        "doesn't have."
                    )
                elif order[i] == len(tasks) - 1:
                    problems.append(
                        f"The checkpoint after Task {i} follows the last task, which "
                        "the final review covers; move or drop it."
                    )
    return problems


def plan_tasks(plan: str) -> list[tuple[str, str]]:
    """Each task's id and section text, in plan order."""
    return [(str(s.task), s.text) for s in _sections(plan) if s.task is not None]


def _subject_problem(root: Path, task: str, subject: str) -> str | None:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt") as message:
        message.write(subject + "\n")
        message.flush()
        argv = [sys.executable, str(root / _HOOK), message.name]
        ran = run_command(argv, root, _HOOK_SECONDS, merge=False)
    if ran is None:
        return (
            f'Task {task}: commit subject "{subject}": the commit-msg hook timed '
            f"out after {_HOOK_SECONDS} s"
        )
    if ran.code == 0:
        return None
    said = ran.err.splitlines() or [f"it exited {ran.code} and printed nothing"]
    return (
        f'Task {task}: commit subject "{subject}" fails the commit-msg hook: {said[0]}'
    )


def subject_problems(root: Path, tasks: Sequence[tuple[str, str]]) -> list[str]:
    """Each task's commit subject line that is missing or that the project's
    commit-msg hook rejects; the hook runs in `root`, where it reads the
    project's principles."""
    hook = (root / _HOOK).is_file()
    problems = [] if hook else [f"no commit-msg hook at {_HOOK}; run /alpha:update"]
    for task, text in tasks:
        subject = _SUBJECT.search(text)
        if subject is None:
            problems.append(f"Task {task} has no commit subject line")
        elif hook and (problem := _subject_problem(root, task, subject.group(1))):
            problems.append(problem)
    return problems


class PlanError(Exception):
    """The plan can't be read."""


def check_plan_file(given: Path) -> list[str]:
    plan = given / "plan.md" if given.is_dir() else given
    try:
        text = plan.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise PlanError(
            f"Can't read {plan} ({e}). Give a full-track folder or its plan.md."
        ) from None
    top = git_output(plan.parent, "rev-parse", "--show-toplevel")
    root = Path(top) if top else plan.parent
    return check_plan(text, lambda path: (root / path).exists()) + subject_problems(
        root, plan_tasks(text)
    )
