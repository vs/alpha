from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, NoReturn, cast

sys.path.insert(0, str(Path(__file__).parent))
import _common
import review
import waiver

TIMEOUT = 600
BUDGET = 1100
MAX_BLOCKS = 3
MAX_SCAN_BYTES = 1_000_000
SNIFF_BYTES = 8192
DEPENDENCY_LOG = "docs/alpha/dependencies.md"
PARSED_LOCKFILES = ("uv.lock", "Cargo.lock")
HASH_CONTENT_BYTES = 1_000_000
BASELINE_DIR = _common.BASELINE_DIR
SECRET_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"),
    re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"xox[abpr]-[A-Za-z0-9-]{10,}"),
    re.compile(
        r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*[\"'][^\"'\s]{12,}[\"']"
    ),
]
HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def git_lines(root: Path, *args: str) -> list[str] | None:
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", *args],
            cwd=root,
            capture_output=True,
            timeout=_common.git_limit(_common.GIT_READ_TIMEOUT),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    # Only \n ends a line for git; text mode and splitlines know more ends.
    out = proc.stdout.decode(errors="replace").removesuffix("\n")
    return out.split("\n") if out else []


def git_paths(root: Path, *args: str) -> list[str] | None:
    """The NUL-separated entries of a git command's -z output, so a path
    with a space or a quote comes through as it is; None when it failed."""
    proc = _common.run_git(root, *args, "-z", limit=_common.GIT_READ_TIMEOUT)
    if proc is None or proc.returncode != 0:
        return None
    return [e for e in proc.stdout.split("\0") if e]


def is_binary(path: Path) -> bool:
    """Whether the file holds no text to read, or can't be read."""
    try:
        with path.open("rb") as f:
            return b"\0" in f.read(SNIFF_BYTES)
    except OSError:
        return True


def is_closed(path: Path) -> bool:
    """Whether the file is there but may not be read."""
    return path.is_file() and not os.access(path, os.R_OK)


def is_scannable(path: Path) -> bool:
    try:
        small = path.is_file() and path.stat().st_size <= MAX_SCAN_BYTES
    except OSError:
        return False
    return small and not is_binary(path)


def whole_file_lines(root: Path, rel: str) -> list[tuple[str, int, str]]:
    path = root / rel
    if not is_scannable(path):
        return []
    text = path.read_text(errors="replace")
    return [(rel, n, line) for n, line in enumerate(text.splitlines(), start=1)]


def is_state(rel: str) -> bool:
    return rel.startswith(_common.STATE_DIR + "/")


def in_history(root: Path, commit: str) -> bool:
    """Whether HEAD's history holds the commit; so too when git doesn't say,
    so what changed since is asked for and its failure named."""
    limit = _common.GIT_READ_TIMEOUT
    asked = ("merge-base", "--is-ancestor", commit, "HEAD")
    proc = _common.run_git(root, *asked, limit=limit)
    return proc is None or proc.returncode == 0


def session_base(root: Path, session: str) -> str | None:
    base = _common.read_baseline(root, session)
    return base if base is not None and in_history(root, base) else None


def head_sha(root: Path) -> str | None:
    lines = git_lines(root, "rev-parse", "--verify", "-q", "HEAD")
    return lines[0] if lines else None


def dependency_folder(
    root: Path, rel: str, markers: dict[str, str], seen: dict[str, bool]
) -> str | None:
    """The dependency folder holding `rel`, if any: one named in the
    principles' `dependency_folders` that holds its marker file."""
    parts = rel.split("/")
    for depth, part in enumerate(parts[:-1], start=1):
        if part not in markers:
            continue
        folder = "/".join(parts[:depth])
        if folder not in seen:
            marker = markers[part]
            seen[folder] = not marker or (root / folder / marker).is_file()
        if seen[folder]:
            return folder
    return None


UNTRACKED = ("ls-files", "--others", "--exclude-standard")


def untracked(
    root: Path, principles: dict[str, Any]
) -> tuple[list[str], list[str]] | None:
    """The untracked files git doesn't ignore, leaving out those in dependency
    folders (node_modules, a virtualenv, cargo's target), which the project
    wouldn't commit; and those folders. None when git can't list them."""
    listed = git_paths(root, *UNTRACKED)
    if listed is None:
        return None
    raw: object = principles.get("dependency_folders")
    markers = (
        {str(k): str(v) for k, v in cast("dict[Any, Any]", raw).items()}
        if isinstance(raw, dict)
        else {}
    )
    seen: dict[str, bool] = {}
    files: list[str] = []
    folders: list[str] = []
    for rel in listed:
        if is_state(rel):
            continue
        folder = dependency_folder(root, rel, markers, seen)
        if folder is None:
            files.append(rel)
        elif folder not in folders:
            folders.append(folder)
    return files, folders


def folder_problem(folder: str) -> str:
    return (
        f"untracked dependency folder {folder}: delete it or ignore it (a "
        f"{Path(folder).name}/ line in .gitignore). alpha's checks skip its files, "
        "and the repository checks wait until it's gone, since their tools would "
        "read every one."
    )


def changed_since(
    root: Path, base: str | None, principles: dict[str, Any]
) -> tuple[list[str], str | None]:
    """The files changed since `base`, or without one the uncommitted ones;
    and when git can't list them, the command that shows why."""
    loose = untracked(root, principles)
    unlisted = f"git {' '.join(UNTRACKED)}"
    if base is None:
        uncommitted = _common.changed_files(root)
        if uncommitted is None:
            return [], "git status"
        if loose is None:
            return [], unlisted
        return [
            n for n in uncommitted if not any(n.startswith(f"{f}/") for f in loose[1])
        ], None
    names = git_paths(root, "diff", "--name-only", "--no-renames", base)
    if names is None:
        return [], f"git diff --name-only {base}"
    if loose is None:
        return [], unlisted
    return [n for n in dict.fromkeys([*names, *loose[0]]) if not is_state(n)], None


def unlisted_problem(command: str, so: str) -> str:
    return (
        f"git can't list what changed, so {so}. Run {command} to see git's error "
        "(often a damaged index), fix it, then try again."
    )


def unchecked_problem(command: str, made: list[str]) -> str:
    """What Stop says when git can't list the changes: `made` are the recorded
    files no Stop has passed."""
    what = f"these files: {', '.join(made)}" if made else "what you changed"
    return unlisted_problem(command, f"nothing checked {what}")


def recorded_since_pass(root: Path, session: str) -> list[str]:
    """The files the session's tool calls changed since its Stop last passed,
    or since it started."""
    try:
        base = _common.session_state(root, "session-base", session).stat().st_mtime_ns
    except OSError:
        base = 0
    record = _common.session_files_path(root, session)
    return sorted(_common.recorded_since(record, base))


def own_changes(root: Path, changed: list[str], session: str) -> list[str]:
    """The changed files this session's tool calls made; every one when the
    hook input names no session."""
    if not session:
        return changed
    made = set(_common.recorded_files(_common.session_files_path(root, session)))
    return [rel for rel in changed if rel in made]


def parse_added(diff: list[str]) -> list[tuple[str, int, str]]:
    found: list[tuple[str, int, str]] = []
    current: str | None = None
    old_left = new_left = number = 0
    for line in diff:
        if old_left > 0 or new_left > 0:  # inside a hunk: content, never a header
            if line.startswith("+"):
                if current is not None:
                    found.append((current, number, line[1:]))
                number += 1
                new_left -= 1
            elif line.startswith("-"):
                old_left -= 1
            elif line.startswith(" "):
                old_left -= 1
                new_left -= 1
                number += 1
            continue
        if line.startswith("diff --git "):
            current = None
        elif line.startswith("+++ "):
            current = _common.patched_path(line)
        elif line.startswith("@@"):
            m = HUNK.match(line)
            if m:
                old_left = int(m.group(1) or 1)
                number = int(m.group(2))
                new_left = int(m.group(3) or 1)
    return found


def added_lines(
    root: Path, principles: dict[str, Any], changed: list[str], base: str | None
) -> tuple[list[tuple[str, int, str]], list[str]]:
    """The lines added to the changed files, and the files among them whose
    lines couldn't be read: git couldn't show them, or it names a new file in
    bytes that aren't UTF-8."""
    if head_sha(root) is None:
        found: list[tuple[str, int, str]] = []
        for rel in changed:
            found.extend(whole_file_lines(root, rel))
        return found, [rel for rel in changed if _common.REPLACED in rel]
    # --text: .gitattributes can mark a text file as one git shows no diff of.
    since = base or "HEAD"
    options = ("-U0", "--find-renames", "--diff-filter=d", since)
    kept = git_paths(root, "diff", "--name-only", "--diff-filter=d", since)
    binary = [f":(exclude,literal){rel}" for rel in kept or [] if is_binary(root / rel)]
    diff = git_lines(root, *_common.PATCH, "--text", *options, "--", ".", *binary)
    if diff is None:  # more binary files than one command line can name
        diff = git_lines(root, *_common.PATCH, *options)
    found = parse_added(diff or [])
    loose = untracked(root, principles)
    new = loose[0] if loose is not None else []
    for rel in new:
        found.extend(whole_file_lines(root, rel))
    wanted = set(changed)
    unread = [
        rel
        for rel in (changed if diff is None or loose is None else [])
        if rel not in new and (is_closed(root / rel) or not is_binary(root / rel))
    ]
    unread += [rel for rel in changed if rel in new and _common.REPLACED in rel]
    return [line for line in found if line[0] in wanted], unread


def component_name(rel: str, principles: dict[str, Any]) -> str | None:
    comp = _common.component_for(rel, principles)
    return None if comp is None else str(comp.get("name"))


def secret_problems(
    root: Path, principles: dict[str, Any], changed: list[str], base: str | None
) -> tuple[list[str], list[str]]:
    """The secrets in the changed files' added lines, and the problems naming
    the files whose added lines couldn't be read."""

    def applies(rel: str) -> bool:
        name = component_name(rel, principles)
        return _common.principle_applies(principles, "no-secrets", name)

    problems: list[str] = []
    seen: set[tuple[str, int]] = set()
    lines, unread = added_lines(root, principles, changed, base)
    for rel, number, text in lines:
        if (rel, number) in seen or not applies(rel):
            continue
        if any(p.search(text) for p in SECRET_PATTERNS):
            seen.add((rel, number))
            problems.append(
                f"{rel}:{number}: looks like a secret; move it to the environment "
                "and reference it by name."
            )
    unread = [rel for rel in unread if applies(rel)]
    unnamed = [rel for rel in unread if _common.REPLACED in rel]
    unshown = [rel for rel in unread if rel not in unnamed]
    unchecked: list[str] = []
    if unshown:
        unchecked.append(
            "git can't show what changed, so nothing checked these files for "
            f"secrets: {', '.join(unshown)}. Run git diff {base or 'HEAD'} to see "
            "git's error (often a file nobody may read), fix it, then stop again."
        )
    if unnamed:
        unchecked.append(
            "nothing checked these files for secrets, since their names aren't "
            f"UTF-8: {', '.join(unnamed)}. Rename them, then stop again."
        )
    return problems, unchecked


def slot_problem(command: str) -> str:
    return (
        f"waited for other agents' checks until alpha's {BUDGET}s budget ran "
        f"out; run {command} by hand"
    )


def run_step(
    command: str,
    cwd: Path,
    timeout: float | None = None,
    deadline: float | None = None,
) -> tuple[str, str]:
    limit = timeout or TIMEOUT
    wait_until = deadline if deadline is not None else time.monotonic() + limit
    try:
        with _common.heavy_slot(wait_until) as got:
            if not got:
                return "slot", ""
            if deadline is not None:
                limit = max(1.0, min(limit, deadline - time.monotonic()))
            code, output = _common.run_command(command, cwd, limit)
    except _common.TimedOut:
        return "timeout", ""
    if code == _common.NOT_FOUND:
        return "missing", output
    return ("ok" if code == 0 else "failed"), output


COMMAND_PRINCIPLES = {
    "typecheck": "strict-types",
    "structure": "no-dead-code",
    "test": "definition-of-done",
}


def tree_hash(
    root: Path, comp: dict[str, Any], principles: dict[str, Any]
) -> str | None:
    """Hash of the component's files (a root component's: the whole tree):
    the tracked ones and the untracked ones the project could commit, and
    the manifests and lockfiles it shares from outside its folder (a
    workspace's root Cargo.toml and Cargo.lock)."""
    base = str(comp.get("path", ".")).strip("/")
    args = ["git", "ls-files", "-z", "--cached"]
    if base not in ("", "."):
        args += ["--", f":(literal){base}"]
    try:
        proc = subprocess.run(
            args,
            cwd=root,
            capture_output=True,
            timeout=_common.git_limit(_common.GIT_READ_TIMEOUT),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    untracked_files = untracked(root, principles)
    if proc.returncode != 0 or untracked_files is None:
        return None
    tracked = os.fsdecode(proc.stdout).split("\0")
    loose = [
        f for f in untracked_files[0] if base in ("", ".") or f.startswith(f"{base}/")
    ]
    excluded = [str(g) for g in comp.get("exclude_globs", [])]
    shared = [str(f) for f in [*comp.get("manifests", []), *comp.get("lockfiles", [])]]
    files = {
        rel
        for rel in [*tracked, *loose]
        if rel and not is_state(rel) and not _common.matches(rel, excluded)
    } | set(shared)
    return files_hash(root, list(files))


def read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return cast("dict[str, Any]", data) if isinstance(data, dict) else {}


TESTS = ("test",)
# `stop_checks.py tests` is a command Claude runs, not a hook: the suite gets
# a day, not the Stop hook's limits.
TESTS_LIMIT = 24 * 3600
TESTS_COMMAND = "python3 .claude/alpha/hooks/stop_checks.py tests"


def component_label(comp: dict[str, Any]) -> str:
    return str(comp.get("name", comp.get("path", ".")))


def step_commands(
    comp: dict[str, Any], principles: dict[str, Any], keys: tuple[str, ...]
) -> dict[str, str]:
    commands: dict[str, Any] = comp.get("commands", {})
    name = component_label(comp)
    return {
        key: command
        for key in keys
        if _common.principle_applies(principles, COMMAND_PRINCIPLES[key], name)
        and isinstance(command := commands.get(key), str)
        and command
    }


def judged(
    root: Path,
    principles: dict[str, Any],
    files: str | None,
    command: str | dict[str, str],
) -> str | None:
    """What a result holds for, as one hash: the hash of the files it read
    and the command that read them, and the baselines when the project has
    any. None when the files couldn't be hashed: nothing is remembered."""
    if files is None:
        return None
    seen = [files, command]
    if principles.get("baselines"):
        seen.append(baselines_hash(root, principles))
    return hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()


RESULTS = "results.json"
CACHED = (
    "[cached: nothing it reads changed since this result; it reruns when a file "
    "it reads changes]"
)


def mark_cached(problem: str) -> str:
    first, newline, rest = problem.partition("\n")
    if not newline:
        return f"{problem} {CACHED}"
    return f"{first.removesuffix(':')} {CACHED}:\n{rest}"


def remembered(root: Path, slot: str, judged: str | None) -> list[str] | None:
    """The problems remembered for this slot on what `judged` hashes, or None
    when nothing is remembered on it."""
    entry: object = read_json(_common.state_path(root, RESULTS)).get(slot)
    if judged is None or not isinstance(entry, dict):
        return None
    record = cast("dict[str, Any]", entry)
    problems: object = record.get("problems")
    if record.get("judged") != judged or not isinstance(problems, list):
        return None
    return [str(p) for p in cast("list[Any]", problems)]


def remember(
    root: Path, principles: dict[str, Any], results: dict[str, dict[str, Any]]
) -> None:
    """Add these slots' results to the remembered ones, keeping only the
    slots of the components and checks the principles still have: a removed
    one's results go with it. Under a lock, re-reading the file first, since
    `stop_checks.py tests` and other agents' hooks write it at the same
    time."""
    names = [component_label(c) for c in principles.get("components", [])]
    entries: object = principles.get("repo_checks")
    listed = cast("list[object]", entries) if isinstance(entries, list) else []
    checks = [cast("dict[str, Any]", c) for c in listed if isinstance(c, dict)]
    live = {
        *names,
        *(f"test:{n}" for n in names),
        *(f"repo:{c.get('id', c.get('command'))}" for c in checks),
    }
    path = _common.state_path(root, RESULTS)
    with _common.state_lock(root, RESULTS):
        merged = {**read_json(path), **results}
        kept = {slot: entry for slot, entry in merged.items() if slot in live}
        fresh = path.with_name(f"{RESULTS}.{os.getpid()}")
        fresh.write_text(json.dumps(kept))
        fresh.replace(path)


def command_problems(
    comp: dict[str, Any],
    principles: dict[str, Any],
    root: Path,
    deadline: float,
    keys: tuple[str, ...],
) -> list[str]:
    """Run the component's steps named by `keys`, reusing the last pass
    while its files and commands are unchanged. The test suite on its own
    (`TESTS`) is remembered apart from the Stop checks. Both remember only a
    pass: a failure can come from outside the files the key hashes (a
    service that was down, a stale build folder), so the next run tries
    again."""
    steps = step_commands(comp, principles, keys)
    if not steps:
        return []
    name = component_label(comp)
    slot = f"test:{name}" if keys == TESTS else name
    key = judged(root, principles, tree_hash(root, comp, principles), steps)
    if remembered(root, slot, key) == []:
        return []
    alone = keys == TESTS
    problems, complete = run_steps(
        comp, steps, root, deadline, TESTS_LIMIT if alone else TIMEOUT
    )
    if key is not None and complete and not problems:
        remember(root, principles, {slot: {"judged": key, "problems": problems}})
    return problems


def runs_commands(comp: dict[str, Any], files: list[str]) -> bool:
    """Whether a change to these files of the component can change what its
    checks say: source, tests or a manifest."""
    manifests = [str(m) for m in comp.get("manifests", [])]
    return any(
        _common.is_source(f, comp)
        or _common.is_test(f, comp)
        or _common.matches(f, manifests)
        for f in files
    )


def components_to_test(
    root: Path, principles: dict[str, Any]
) -> tuple[list[dict[str, Any]], str | None]:
    """The components this checkout changed since it left main; every one
    when the repository has no main to compare against. When git can't list the
    changes, none, and a problem that says so."""
    try:
        base = review.main_base(root)
    except review.ReviewError as e:
        return [], str(e)
    names, failed = changed_since(root, base, principles)
    tracked = git_paths(root, "ls-files") if base is None and not failed else []
    if tracked is None:
        failed = "git ls-files"
    if failed:
        return [], unlisted_problem(failed, "alpha can't tell which tests must pass")
    if tracked:
        names = sorted({*tracked, *names})
    by_comp: dict[str, list[str]] = {}
    found: dict[str, dict[str, Any]] = {}
    for rel in names:
        if _common.not_code(rel, principles):
            continue
        for comp in _common.components_for(rel, principles):
            name = component_label(comp)
            found[name] = comp
            by_comp.setdefault(name, []).append(rel)
    changed = [c for name, c in found.items() if runs_commands(c, by_comp[name])]
    return changed, None


def untested_problem(root: Path, principles: dict[str, Any]) -> str | None:
    """Why this checkout's work can't reach main yet: a changed component's
    test suite hasn't passed on the files as they are now."""
    waiting: list[str] = []
    components, problem = components_to_test(root, principles)
    if problem:
        return f"Nothing reaches main untested: {problem}"
    for comp in components:
        steps = step_commands(comp, principles, TESTS)
        key = judged(root, principles, tree_hash(root, comp, principles), steps)
        slot = f"test:{component_label(comp)}"
        if steps and remembered(root, slot, key) != []:
            waiting.append(component_label(comp))
    if not waiting:
        return None
    return (
        f"Nothing reaches main untested: the tests of {', '.join(waiting)} haven't "
        f"passed on the files as they are now. Run {TESTS_COMMAND} from the "
        "project root (it runs each changed component's full test suite and "
        "remembers a pass), fix what fails, then retry."
    )


def run_tests() -> NoReturn:
    """`stop_checks.py tests`: run each changed component's test suite and
    remember the result for the checkpoint before main."""
    root = _common.project_root({"cwd": os.getcwd()})
    principles, problem = _common.guard_principles(root)
    if problem:
        so = "it can't tell which tests to run"
        print(_common.unreadable_message(root, problem, so), file=sys.stderr)
        sys.exit(1)
    deadline = time.monotonic() + TESTS_LIMIT
    components, problem = components_to_test(root, principles)
    problems = [problem] if problem else []
    names: list[str] = []
    for comp in components:
        names.append(component_label(comp))
        problems += command_problems(comp, principles, root, deadline, TESTS)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        sys.exit(1)
    print(f"tests passed: {', '.join(names) or 'no component changed'}")
    sys.exit(0)


def run_steps(
    comp: dict[str, Any],
    steps: dict[str, str],
    root: Path,
    deadline: float,
    limit: float,
) -> tuple[list[str], bool]:
    commands: dict[str, Any] = comp.get("commands", {})
    base = str(comp.get("path", ".")).strip("/")
    cwd = root if base in ("", ".") else root / base
    name = str(comp.get("name", base))
    problems: list[str] = []
    complete = True
    for key, command in steps.items():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            complete = False
            problems.append(
                f"{name}: {key} skipped \u2014 alpha's {BUDGET}s check budget ran "
                f"out. Run it by hand: {command}"
            )
            continue
        timeout = min(limit, remaining)
        status, output = run_step(command, cwd, timeout, deadline)
        if status == "ok":
            continue
        if status == "slot":
            complete = False
            problems.append(f"{name}: {key} {slot_problem(command)}")
        elif status == "timeout":
            complete = False
            problems.append(
                f"{name}: {key} took longer than {int(timeout)}s ({command}). Run it "
                "by hand to see why, or tell the user."
            )
        elif status == "missing":
            complete = False
            setup = commands.get("setup") or "the component's setup step"
            problems.append(
                f"{_common.first_word(command)} is not installed for component "
                f"{name}. Run its setup command: {setup}"
            )
        else:
            problems.append(
                f"{name}: {key} failed ({command}):\n{_common.tail(output)}"
            )
    return problems, complete


MISSING_MISE = (
    "mise is not installed or the tool is missing. Run: mise install "
    "(install mise from https://mise.jdx.dev)"
)


def baselines_hash(root: Path, principles: dict[str, Any]) -> str:
    """The baselines and their [[baselines]] entries: a baselined check's
    verdict changes with them even when no checked file does."""
    folder = root / BASELINE_DIR
    files = sorted(
        p.relative_to(root).as_posix() for p in folder.glob("*.json") if p.is_file()
    )
    entries = json.dumps(principles.get("baselines", []), sort_keys=True)
    return json.dumps([files_hash(root, files), entries])


def files_hash(root: Path, files: list[str]) -> str:
    """Hash of the given files' paths and contents."""
    digest = hashlib.sha256()
    for rel in sorted(files):
        digest.update(os.fsencode(rel) + b"\0")
        path = root / rel
        try:
            info = path.stat()
            if info.st_size <= HASH_CONTENT_BYTES:
                digest.update(hashlib.sha256(path.read_bytes()).digest())
            else:
                digest.update(f"{info.st_size}:{info.st_mtime_ns}".encode())
        except OSError:
            digest.update(b"-")  # deleted from the working tree
    return digest.hexdigest()


def repo_check_problems(
    root: Path, principles: dict[str, Any], changed: list[str], deadline: float
) -> list[str]:
    """Run the `stop = true` repository checks whose globs match a changed
    file, in catalog order. Their tools read the whole tree, not only the
    matched files, so a result is reused only while neither the tree nor the
    command changed. None runs while an untracked dependency folder is
    in the tree, whose every file their tools would read: the Stop names the
    folder instead."""
    entries = principles.get("repo_checks")
    loose = untracked(root, principles)
    if not isinstance(entries, list) or (loose is not None and loose[1]):
        return []
    whole_tree: str | None = None
    results: dict[str, dict[str, Any]] = {}
    problems: list[str] = []
    for raw in cast("list[Any]", entries):
        if not isinstance(raw, dict):
            continue
        check = cast("dict[str, Any]", raw)
        command = check.get("command")
        if check.get("stop") is not True or not isinstance(command, str):
            continue
        check_id = str(check.get("id", command))
        globs = [str(g) for g in check.get("globs", [])]
        hit = [f for f in changed if _common.matches(f, globs)]
        if not hit:
            continue
        whole_tree = whole_tree or tree_hash(root, {"path": "."}, principles)
        key = judged(root, principles, whole_tree, command)
        name = f"repo:{check_id}"
        cached = remembered(root, name, key)
        if cached is not None:
            problems += [mark_cached(p) for p in cached]
            continue
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            problems.append(
                f"repo check {check_id} skipped \u2014 alpha's {BUDGET}s check "
                f"budget ran out. Run it by hand: {command}"
            )
            continue
        timeout = min(TIMEOUT, remaining)
        status, output = run_step(command, root, timeout, deadline)
        if status == "missing":  # installing the tool doesn't change the files
            problems.append(MISSING_MISE)
            break
        if status == "ok":
            found: list[str] = []
        elif status == "slot":
            found = [f"repo check {check_id}: " + slot_problem(command)]
        elif status == "timeout":
            found = [
                f"repo check {check_id} took longer than {int(timeout)}s "
                f"({command}). Run it by hand to see why, or tell the user."
            ]
        else:
            found = [
                f"repo check {check_id} failed ({command}):\n{_common.tail(output)}"
            ]
        problems += found
        if key is not None and status in ("ok", "failed"):
            results[name] = {"judged": key, "problems": found}
    if results:
        remember(root, principles, results)
    return problems


def read_count(path: Path) -> int:
    try:
        count = json.loads(path.read_text())["count"]
    except (OSError, ValueError, KeyError, TypeError):
        return 0
    return count if isinstance(count, int) else 0


def write_count(path: Path, count: int) -> None:
    path.write_text(json.dumps({"count": count}))


def session_start(root: Path, base: str | None, session: str) -> str | None:
    try:
        start = (
            _common.session_state(root, "session-start", session).read_text().strip()
        )
    except OSError:
        start = ""
    if start and in_history(root, start):
        return start
    return base or head_sha(root)


def migration_problems(
    root: Path,
    principles: dict[str, Any],
    changed: list[str],
    base: str | None,
    session: str,
) -> list[str]:
    data = principles.get("data")
    raw = (
        cast("dict[str, Any]", data).get("migration_paths")
        if isinstance(data, dict)
        else None
    )
    globs = [str(g) for g in cast("list[Any]", raw)] if isinstance(raw, list) else []
    ref = session_start(root, base, session)
    if not globs or ref is None:
        return []
    # Without renames, a moved migration counts as its old path deleted. An
    # added one didn't exist at `ref`.
    options = ("--name-only", "--no-renames", "--diff-filter=MDT", ref)
    moved = git_paths(root, "diff", *options)
    if moved is None:
        so = "nothing checked the migrations"
        return [unlisted_problem(f"git diff {' '.join(options)}", so)]
    problems: list[str] = []
    for rel in moved:
        if (
            rel not in changed
            or not _common.matches(rel, globs)
            or not _common.principle_applies(
                principles, "safe-migrations", component_name(rel, principles)
            )
        ):
            continue
        problems.append(
            f"{rel} existed before this session and was changed. Migrations "
            f"are append-only: put it back (git checkout {ref} -- "
            f"{shlex.quote(rel)}) and add a new migration instead. Principle "
            "safe-migrations."
        )
    return problems


def _own(package: dict[str, Any]) -> bool:
    """The project's own package: uv marks it virtual or editable, Cargo
    gives workspace members no source."""
    source: object = package.get("source")
    if source is None:
        return True
    if not isinstance(source, dict):
        return False
    return bool({"virtual", "editable"} & set(cast("dict[str, Any]", source)))


def _names(entries: object) -> set[str]:
    """The names in a dependency list: uv.lock lists tables
    (`{ name = "httpx" }`), Cargo.lock strings (`"serde 1.0.1"`)."""
    if not isinstance(entries, list):
        return set()
    names: set[str] = set()
    for entry in cast("list[object]", entries):
        name: object = None
        if isinstance(entry, dict):
            name = cast("dict[str, Any]", entry).get("name")
        elif isinstance(entry, str):
            name = entry.split(" ")[0]
        if isinstance(name, str):
            names.add(name)
    return names


def _direct_dependencies(text: str) -> set[str] | None:
    """What the project's own packages depend on directly, dev and optional
    groups included, or None when the lockfile doesn't parse."""
    import tomllib  # noqa: PLC0415 - absent on 3.9; check_python() has exited by then

    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return None
    packages: object = data.get("package")
    if not isinstance(packages, list):
        return set()
    own = [
        cast("dict[str, Any]", p)
        for p in cast("list[object]", packages)
        if isinstance(p, dict) and _own(cast("dict[str, Any]", p))
    ]
    names: set[str] = set()
    for package in own:
        names |= _names(package.get("dependencies"))
        for table in ("optional-dependencies", "dev-dependencies"):
            groups: object = package.get(table)
            if isinstance(groups, dict):
                for entries in cast("dict[str, object]", groups).values():
                    names |= _names(entries)
    return names - {package.get("name") for package in own}


def dependencies_added(root: Path, ref: str | None, rel: str) -> bool:
    """Whether a lockfile change gives the project a new direct dependency:
    a version move, a removal or a new transitive package doesn't. A
    lockfile the hook can't read counts every change."""
    if ref is None or Path(rel).name not in PARSED_LOCKFILES:
        return True
    before = git_lines(root, "show", f"{ref}:{rel}")
    try:
        now = (root / rel).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return True
    if before is None:
        return True
    old = _direct_dependencies("\n".join(before))
    new = _direct_dependencies(now)
    return old is None or new is None or bool(new - old)


def is_behavior(rel: str, principles: dict[str, Any], docs: list[str]) -> bool:
    if _common.matches(rel, docs) or _common.not_code(rel, principles):
        return False
    comp = _common.component_for(rel, principles)
    if comp is None:
        return True
    excluded = [str(g) for g in comp.get("exclude_globs", [])]
    return not _common.is_test(rel, comp) and not _common.matches(rel, excluded)


def find_problems(
    root: Path,
    principles: dict[str, Any],
    changed: list[str],
    base: str | None,
    session: str,
    deadline: float | None,
) -> list[str]:
    """The problems of the changed files; without a deadline, only those found
    without running a command."""
    problems: list[str] = []
    components: list[dict[str, Any]] = []
    by_comp: dict[str, list[str]] = {}
    for rel in changed:
        if _common.not_code(rel, principles):
            continue
        for comp in _common.components_for(rel, principles):
            key = str(comp.get("name"))
            if key not in by_comp:
                components.append(comp)
            by_comp.setdefault(key, []).append(rel)

    waived = waiver.waivers(root)
    for comp in components:
        name = str(comp.get("name"))
        if not _common.principle_applies(principles, "tests-first-class", name):
            continue
        files = by_comp[name]
        src = [f for f in files if _common.is_source(f, comp) and f not in waived]
        if src and not any(_common.is_test(f, comp) for f in files):
            problems.append(
                f"{comp.get('name')}: source changed ({', '.join(src)}) but no tests "
                "changed. Principle tests-first-class: add or update tests. If a "
                "file needs none (a rename, a constant, wiring), say why in a test "
                'waiver: python3 .claude/alpha/hooks/waiver.py "<why>" <path> ...; '
                "the principles-reviewer checks the reason."
            )

    log = str(principles.get("dependency_log", DEPENDENCY_LOG))
    if log not in changed:
        since = base or head_sha(root)
        for comp in components:
            name = str(comp.get("name"))
            if not _common.principle_applies(principles, "dependency-reasons", name):
                continue
            # Only lockfiles count: a manifest also holds tool settings, whose
            # edits need no log entry.
            lockfiles = [str(lock) for lock in comp.get("lockfiles", [])]
            for rel in by_comp[str(comp.get("name"))]:
                problem = (
                    f"Dependencies added ({rel}) without an entry in "
                    f"{log}. Record what was added and why."
                )
                # A workspace's lockfile is every member's: report it once.
                if (
                    rel in lockfiles
                    and problem not in problems
                    and dependencies_added(root, since, rel)
                ):
                    problems.append(problem)

    problems += migration_problems(root, principles, changed, base, session)

    docs_map: dict[str, Any] = principles.get("docs_map", {})
    every_doc = [str(d) for docs in docs_map.values() for d in docs]
    no_docs = waiver.waivers(root, "docs")
    for glob, docs in docs_map.items():
        doc_list = [str(d) for d in docs]
        hit = [
            f
            for f in changed
            if _common.matches(f, [glob])
            and f not in no_docs
            and is_behavior(f, principles, every_doc)
            and _common.principle_applies(
                principles, "docs-with-code", component_name(f, principles)
            )
        ]
        if hit and not any(_common.matches(f, doc_list) for f in changed):
            for rel in hit:
                problems.append(
                    f"{rel} changed but {', '.join(doc_list)} did not. Principle "
                    "docs-with-code: update them. If the change alters no documented "
                    "behavior, say why in a doc waiver: python3 "
                    '.claude/alpha/hooks/waiver.py --docs "<why>" <path> ...; the '
                    "principles-reviewer checks the reason."
                )

    if deadline is None:
        return problems
    keys = tuple(key for key in COMMAND_PRINCIPLES if key not in TESTS)
    for comp in components:
        if runs_commands(comp, by_comp[str(comp.get("name"))]):
            problems.extend(command_problems(comp, principles, root, deadline, keys))
    problems += repo_check_problems(root, principles, changed, deadline)
    return problems


def flag(text: str) -> NoReturn:
    print(json.dumps({"systemMessage": text}))
    print(text, file=sys.stderr)
    sys.exit(0)


def block(listing: str, attempt: int | None = None) -> NoReturn:
    """Block the stop. `attempt` counts the blocks in a row; None for a
    secret, which blocks every time."""
    which = "" if attempt is None else f" (attempt {attempt} of {MAX_BLOCKS})"
    print(
        json.dumps(
            {
                "decision": "block",
                "reason": f"alpha checks before stopping{which}:\n{listing}",
            }
        )
    )
    sys.exit(0)


def numbered(problems: list[str]) -> str:
    return "\n".join(f"{n}. {p}" for n, p in enumerate(problems, start=1))


def stop_problems(
    root: Path,
    principles: dict[str, Any],
    changed: list[str],
    base: str | None,
    session: str,
    deadline: float,
) -> tuple[list[str], list[str]]:
    """The main session's Stop checks on the files it changed: the secrets
    found, which block every time, and every other problem. An untracked
    dependency folder is named only then, since it holds back the repository
    checks of a change."""
    if not changed:
        return [], []
    secrets, unread = secret_problems(root, principles, changed, base)
    found = find_problems(root, principles, changed, base, session, deadline)
    others = [*unread, *found]
    loose = untracked(root, principles)
    others += [folder_problem(f) for f in (loose[1] if loose is not None else [])]
    return secrets, others


UNCHECKED = "it checked this work for secrets only"


def subagent_stop(root: Path, agent: str, session: str, deadline: float) -> NoReturn:
    """Check the files the subagent edited. A run's orchestrator gets the
    main session's Stop checks on every file the run's worktree changed,
    which that Stop leaves to it."""
    principles, problem = _common.guard_principles(root)
    orchestrator = agent == _common.heartbeat_orchestrator(root)
    files = _common.agent_files(root, agent)
    base = session_base(root, session)
    changed, failed = changed_since(root, base, principles)
    mine = changed if orchestrator else [f for f in changed if f in files]
    record = _common.agent_files_path(root, agent)
    counter = _common.state_path(root, record.stem + "-blocks")
    if orchestrator:
        secrets, others = stop_problems(
            root, principles, changed, base, session, deadline
        )
    elif mine:
        secrets, unread = secret_problems(root, principles, mine, base)
        found = find_problems(
            root,
            principles,
            own_changes(root, changed, session),
            base,
            session,
            deadline=None,
        )
        others = unread + [p for p in found if any(f in p for f in mine)]
        others += repo_check_problems(root, principles, mine, deadline)
    else:
        secrets, others = [], []
    if failed and (orchestrator or files):
        others.append(unchecked_problem(failed, files))
    if problem and mine and (orchestrator or _common.PRINCIPLES in mine):
        others.append(_common.unreadable_message(root, problem, UNCHECKED))
    problems = secrets + others
    if not problems:
        record.unlink(missing_ok=True)
        counter.unlink(missing_ok=True)
        _common.agent_done(root, agent)
        sys.exit(0)
    listing = numbered(problems)
    if orchestrator:
        listing += (
            f"\nThe run's worktree changed {', '.join(mine)}. " if mine else "\n"
        ) + "Fix them; you are this run's main session."
    else:
        listing += (
            f"\nYou edited {', '.join(mine or files)}. Fix the problems in those files "
            "only; report the rest to the main session."
        )
    if secrets:
        block(listing)
    count = read_count(counter)
    if count >= MAX_BLOCKS:
        write_count(counter, 0)
        _common.agent_done(root, agent)
        flag(
            "alpha: the run's orchestrator still fails its checks after 3 "
            "attempts, so it stopped. Nothing checks this worktree at Stop while "
            "the run's heartbeat is there, and before main the merge gate asks "
            "only for a review and a test pass, so fix them in this worktree "
            f"before the run ends:\n{listing}"
            if orchestrator
            else "alpha: a subagent's checks still fail after 3 attempts, so it "
            "stopped; the main session's Stop still checks them before the "
            f"turn ends:\n{listing}"
        )
    write_count(counter, count + 1)
    block(listing, count + 1)


def session_stop(root: Path, session: str, deadline: float) -> NoReturn:
    """Check the files the session changed."""
    principles, problem = _common.guard_principles(root)
    base = session_base(root, session)
    listed, failed = changed_since(root, base, principles)
    changed = own_changes(root, listed, session)
    made = recorded_since_pass(root, session)
    unchecked = (
        [unchecked_problem(failed, made)] if failed and (made or not session) else []
    )
    if problem and not changed and not unchecked:
        with contextlib.suppress(OSError):
            _common.load_principles(root)  # says so when it isn't valid TOML
        sys.exit(0)
    counter = _common.session_state(root, "stop-blocks", session)
    secrets, others = stop_problems(root, principles, changed, base, session, deadline)
    others += unchecked
    if problem:
        others.append(_common.unreadable_message(root, problem, UNCHECKED))
    problems = secrets + others
    accepted = _common.session_state(root, "stop-accepted", session)
    if not problems:
        write_count(counter, 0)
        accepted.unlink(missing_ok=True)
        head = head_sha(root)
        if head is not None:
            _common.write_baseline(root, head, session)
        sys.exit(0)
    listing = numbered(problems)
    if secrets:
        block(listing)
    # A result read from the cache is the same finding as the run that made it.
    plain = listing.replace(f" {CACHED}", "")
    fingerprint = hashlib.sha256(plain.encode()).hexdigest()
    try:
        given_up = accepted.read_text().strip() == fingerprint
    except OSError:
        given_up = False
    if given_up:
        flag(
            "alpha: still open; the user was told after 3 attempts, so alpha won't "
            f"block on these again until they change:\n{listing}"
        )
    count = read_count(counter)
    if count >= MAX_BLOCKS:
        write_count(counter, 0)
        accepted.write_text(fingerprint + "\n")
        flag(
            "alpha: checks still failing after 3 attempts; stopping so the user can "
            f"decide:\n{listing}"
        )
    write_count(counter, count + 1)
    block(listing, count + 1)


def main() -> None:
    _common.check_python()
    if sys.argv[1:] == ["tests"]:
        run_tests()
    inp = _common.read_input()
    root = _common.project_root(inp)
    if _common.checkout_of(root.resolve()) is None:
        sys.exit(0)
    deadline = time.monotonic() + BUDGET
    _common.limit_git(BUDGET + 50)
    session = _common.session_of(inp)
    if inp.get("hook_event_name") == "SubagentStop":
        agent = inp.get("agent_id")
        if not isinstance(agent, str) or not agent:
            sys.exit(0)
        subagent_stop(root, agent, session, deadline)
    if (root / _common.HEARTBEAT).is_file():
        ledger = _common.newest_ledger(root)
        slug = "unknown" if ledger is None else ledger.parent.name
        flag(
            f"alpha: {root} is the worktree of autopilot run {slug}; the run's "
            "agents check their own work there. Read it with alpha status --build "
            "or git -C, not cd."
        )
    session_stop(root, session, deadline)


if __name__ == "__main__":
    main()
