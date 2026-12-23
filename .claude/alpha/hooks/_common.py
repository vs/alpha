"""Shared helpers for alpha's Claude Code hooks (stdlib only).

Must parse and import on Python 3.9 (no 3.10+ syntax, no runtime `X | Y`; annotations
are lazy), so that `check_python()` can print its guard message, not a SyntaxError.
"""

from __future__ import annotations

import ast
import contextlib
import fnmatch
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from collections.abc import Collection, Generator
from pathlib import Path
from types import ModuleType
from typing import IO, Any, NamedTuple, NoReturn, cast

STATE_DIR = ".claude/alpha/state"
ALPHA_DIR = ".claude/alpha"
HOOKS_DIR = ".claude/alpha/hooks"
NOTES_DIR = ".claude/alpha/notes"
HEARTBEAT = f"{NOTES_DIR}/heartbeat"
AGENTS_DIR = f"{NOTES_DIR}/agents"
SETTINGS = ".claude/settings.json"
LOCAL_SETTINGS = ".claude/settings.local.json"
HOOKS_OFF = "/alpha:hooks-off"
BASELINE_DIR = ".claude/alpha/baselines"  # only shrinks
PRINCIPLES = "docs/alpha/principles.toml"
INSTALL_RECORD = ".claude/alpha/installed.json"
FULL_TRACK_FOLDERS = tuple(
    f"docs/alpha/{kind}/" for kind in ("features", "bug-fixes", "refactorings", "perf")
)
ITEM_NAME = r"[a-z0-9]+(?:-[a-z0-9]+){1,2}"  # an item's two or three words
NOT_FOUND = 127
TAIL_LINES = 60


class TimedOut(Exception):
    pass


fcntl: ModuleType | None
try:
    import fcntl
except ImportError:  # not POSIX: run heavy commands without slots
    fcntl = None

SLOT_POLL = 0.2


def _slot_files() -> list[Path] | None:
    """The machine-wide slot lock files, or None when slots can't be used."""
    try:
        count = int(os.environ.get("ALPHA_SLOTS", ""))
    except ValueError:
        count = 0
    if count < 1:
        count = max(1, (os.cpu_count() or 2) // 4)
    folder = Path.home() / ".cache" / "alpha" / "slots"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    return [folder / f"{n}.lock" for n in range(count)]


def _take_slot(files: list[Path], deadline: float) -> IO[str] | None:
    """The first of the lock files that comes free, locked until it is closed,
    or None when `deadline` passed first."""
    assert fcntl is not None  # heavy_slot yields before it takes a slot without it
    while True:
        for path in files:
            try:
                handle = path.open("a")
            except OSError:
                continue
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                handle.close()
                continue
            return handle
        if time.monotonic() >= deadline:
            return None
        time.sleep(SLOT_POLL)


@contextlib.contextmanager
def heavy_slot(deadline: float) -> Generator[bool]:
    """Hold one machine-wide slot while a heavy command runs.

    Several agents' Stop hooks otherwise start typechecks and test suites at
    once and starve each other. Yields True when a slot is held (or none is
    needed: CI, a nested call, no fcntl, no writable HOME) and False when
    `deadline` (a time.monotonic() value) passed while waiting.
    """
    if (
        fcntl is None
        or os.environ.get("CI")
        or os.environ.get("ALPHA_SLOT_HELD") == "1"
    ):
        yield True
        return
    files = _slot_files()
    if files is None:
        yield True
        return
    held = _take_slot(files, deadline)
    if held is None:
        yield False
        return
    with held:
        previous = os.environ.get("ALPHA_SLOT_HELD")
        os.environ["ALPHA_SLOT_HELD"] = "1"  # so nested hook calls don't wait
        try:
            yield True
        finally:
            if previous is None:
                os.environ.pop("ALPHA_SLOT_HELD", None)
            else:
                os.environ["ALPHA_SLOT_HELD"] = previous


def python_problem() -> str | None:
    if sys.version_info >= (3, 11):  # noqa: UP036 (hooks run on whatever python3 exists)
        return None
    found = "{}.{}".format(*sys.version_info[:2])
    return (
        f"alpha needs Python 3.11+ (found {found}). Install a newer one with "
        '"brew install python" or "uv python install 3.12", then retry.'
    )


def check_python(fail_code: int = 0) -> None:
    """Exit with `fail_code` on an old python3: 0 keeps a Claude session usable,
    1 makes a git hook refuse instead of skipping its check."""
    problem = python_problem()
    if problem:
        print(problem, file=sys.stderr)
        sys.exit(fail_code)


def read_input() -> dict[str, Any]:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except ValueError as e:
        print(
            f"alpha: hook input is not valid JSON ({e}); ignoring it. "
            "Check the hook wiring in .claude/settings.json.",
            file=sys.stderr,
        )
        return {}
    if not isinstance(data, dict):
        print("alpha: hook input is not a JSON object; ignoring it.", file=sys.stderr)
        return {}
    return cast("dict[str, Any]", data)


def edited_path(
    inp: dict[str, Any], tools: Collection[str], key: str = "file_path"
) -> tuple[dict[str, Any], str]:
    """The tool's input and the path it edits, which `key` holds. Exits 0 when
    the call is none of these tools, or names no path."""
    tool_input: object = inp.get("tool_input")
    if inp.get("tool_name") not in tools or not isinstance(tool_input, dict):
        sys.exit(0)
    args = cast("dict[str, Any]", tool_input)
    path = args.get(key)
    if not isinstance(path, str) or not path:
        sys.exit(0)
    return args, path


def checkout_of(path: Path) -> Path | None:
    """The alpha project checkout (the main one or a worktree) holding path:
    one with alpha's hooks, even when its principles file is gone."""
    for folder in (path, *path.parents):
        if (folder / ".git").exists():
            alpha = (folder / HOOKS_DIR).is_dir() or (folder / PRINCIPLES).is_file()
            return folder if alpha else None
    return None


def project_root(inp: dict[str, Any], path: str | None = None) -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    cwd = inp.get("cwd")
    here = Path(cwd) if isinstance(cwd, str) and cwd else Path(env or Path.cwd())
    starts = [here / path] if path else []
    for start in [*starts, here]:
        found = checkout_of(start.resolve())
        if found is not None:
            return found
    return Path(env) if env else here


GIT_TIMEOUT = 10
GIT_READ_TIMEOUT = 60  # what reads every file, the history or a whole diff
git_budget = float("inf")  # the seconds all git calls of this hook share
git_ends = float("inf")  # when the last of them must have ended


def limit_git(seconds: float) -> None:
    """End this hook's git calls, all together, within `seconds`: Claude Code
    kills a hook at its own limit, and a killed hook refuses nothing."""
    global git_budget, git_ends
    git_budget = seconds
    git_ends = time.monotonic() + seconds


def git_limit(limit: float) -> float:
    """The seconds a git call may take: `limit`, or less near `git_ends`."""
    return max(0.1, min(limit, git_ends - time.monotonic()))


def run_git(
    root: Path,
    *args: str,
    limit: float | None = None,
    stdin: str | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str] | None:
    """`git <args>` run in root, or None when git is missing or takes longer
    than `limit` seconds, GIT_TIMEOUT by default."""
    try:
        return subprocess.run(
            ["git", *args],
            cwd=root,
            input=stdin,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=git_limit(limit or GIT_TIMEOUT),
            check=False,
            env={**os.environ, **(env or {})},
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def git_error(proc: subprocess.CompletedProcess[str] | None, limit: float) -> str:
    """Why a git call given `limit` seconds has no answer."""
    if proc is None:
        return f"it is missing, or didn't finish in {min(limit, git_budget)} s"
    return proc.stderr.strip() or f"it exited {proc.returncode}"


def no_repository(stderr: str) -> bool:
    """Whether git, run with LC_ALL=C, failed because the folder is in no
    repository. Of a `.git` file that links to a missing one, it says "not a git
    repository: <path>"."""
    return "not a git repository (or any " in stderr


def git_advice(root: Path, *args: str) -> str:
    """How to see that error and go on."""
    shown = shlex.join(["git", *args])
    return f"Run {shown} in {root} to see git's error, fix it, then try again."


def git_output(root: Path, *args: str) -> str | None:
    """What `git <args>` printed in root, as git wrote it, or None when git
    fails, is missing or takes too long."""
    proc = run_git(root, *args)
    return proc.stdout if proc is not None and proc.returncode == 0 else None


def reviewer_root(inp: dict[str, Any], agent: str) -> Path:
    """The checkout whose review the reviewer `agent` just ended. Exits 0 when
    another agent ended, or none of alpha's checkouts holds it."""
    if inp.get("agent_type") != agent:
        sys.exit(0)
    root = project_root(inp)
    if checkout_of(root.resolve()) is None:
        sys.exit(0)
    return root


def read_toml(path: Path) -> dict[str, Any]:
    """A TOML file's tables. Raises OSError, or ValueError when it isn't TOML."""
    import tomllib  # noqa: PLC0415 - absent on 3.9; check_python() has exited by then

    with path.open("rb") as f:
        return tomllib.load(f)


RESTORE_PRINCIPLES = (
    f"Fix it with an edit, or restore it with git checkout HEAD -- {PRINCIPLES}, "
    "which drops uncommitted edits to it and, in a merge, the other branch's side."
)


def not_toml(error: ValueError) -> str:
    """What a hook says about a principles file that doesn't parse."""
    return f"{PRINCIPLES} is not valid TOML: {error}. {RESTORE_PRINCIPLES}"


def load_principles(root: Path, fail_code: int = 0) -> dict[str, Any] | None:
    path = root / "docs" / "alpha" / "principles.toml"
    if not path.is_file():
        return None
    try:
        return read_toml(path)
    except ValueError as e:
        print(not_toml(e), file=sys.stderr)
        sys.exit(fail_code)


def _all(kind: type, value: object) -> bool:
    return isinstance(value, list) and all(
        isinstance(item, kind) for item in cast("list[object]", value)
    )


def _text_table(value: object) -> bool:
    return isinstance(value, dict) and _all(
        str, list(cast("dict[str, object]", value).values())
    )


COMPONENT_LISTS = (
    "source_globs",
    "test_globs",
    "exclude_globs",
    "manifests",
    "lockfiles",
)


def _wrong_type(principles: dict[str, Any]) -> str | None:
    """The first setting the guards read that has another type than alpha
    writes: a string of globs would be read letter by letter."""
    for name in ("protected", "review"):
        if not isinstance(principles.get(name, {}), dict):
            return f"{name} isn't a table"
    for name in ("components", "principles"):
        if not _all(dict, principles.get(name, [])):
            return f"{name} isn't a list of tables"
    components: list[dict[str, Any]] = principles.get("components", [])
    if not all(_text_table(c.get("commands", {})) for c in components):
        return "a component's commands isn't a table of strings"
    docs_map: object = principles.get("docs_map", {})
    if not isinstance(docs_map, dict) or not all(
        _all(str, docs) for docs in cast("dict[str, object]", docs_map).values()
    ):
        return "docs_map isn't a table of lists of strings"
    for where, table, names in (
        ("", principles, ("not_code",)),
        ("protected.", principles.get("protected", {}), ("paths", "extra")),
        ("review.", principles.get("review", {}), ("risk_paths",)),
        *(("a component's ", c, COMPONENT_LISTS) for c in components),
    ):
        for name in names:
            if not _all(str, table.get(name, [])):
                return f"{where}{name} isn't a list of strings"
    return None


def guard_principles(root: Path) -> tuple[dict[str, Any], str | None]:
    """The principles for a hook that must hold without them: the file's
    tables, or why it can't be read and, when only another setting has a wrong
    type, its protected paths, principles and dependency folders."""
    try:
        principles = read_toml(root / PRINCIPLES)
    except FileNotFoundError:
        return {}, "it is missing"
    except OSError as e:
        return {}, str(e.strerror)
    except ValueError as e:
        return {}, f"it isn't valid TOML: {e}"
    problem = _wrong_type(principles)
    if problem is None:
        return principles, None
    kept = {
        name: principles[name]
        for name in ("protected", "principles", "dependency_folders")
        if name in principles and _wrong_type({name: principles[name]}) is None
    }
    return kept, problem


def unreadable_message(root: Path, problem: str, so: str) -> str:
    """What a hook that needs the principles says without them."""
    return (
        f"alpha can't read {PRINCIPLES} in {root} ({problem}), so {so}. "
        f"{RESTORE_PRINCIPLES} If HEAD has none, write it back from the last commit "
        f"that had it (git log -- {PRINCIPLES}). On a branch from before alpha, "
        "merge main in."
    )


def principle_applies(
    principles: dict[str, Any], principle_id: str, component: str | None = None
) -> bool:
    for entry in principles.get("principles", []):
        if not isinstance(entry, dict):
            continue
        p = cast("dict[str, Any]", entry)
        if p.get("id") != principle_id:
            continue
        if p.get("active", True) is False:
            return False
        names = p.get("components")
        if component is None or not isinstance(names, list):
            return True
        return component in cast("list[Any]", names)
    return True


def component_for(rel_path: str, principles: dict[str, Any]) -> dict[str, Any] | None:
    best: dict[str, Any] | None = None
    best_len = -1
    for comp in principles.get("components", []):
        base = str(comp.get("path", ".")).strip("/")
        if base in ("", "."):
            length = 0
        elif rel_path == base or rel_path.startswith(base + "/"):
            length = len(base)
        else:
            continue
        if length > best_len:
            best, best_len = comp, length
    return best


def components_for(rel_path: str, principles: dict[str, Any]) -> list[dict[str, Any]]:
    """The components a change to the file concerns: the one whose folder
    holds it, and each that lists it as a manifest or lockfile (the root files
    of a workspace are every member's)."""
    own = component_for(rel_path, principles)
    found = [] if own is None else [own]
    for comp in principles.get("components", []):
        shared = [*comp.get("manifests", []), *comp.get("lockfiles", [])]
        if comp is not own and rel_path in [str(p) for p in shared]:
            found.append(comp)
    return found


REPLACED = "\ufffd"  # what a byte of a path that isn't UTF-8 is read as


def changed_files(root: Path) -> list[str] | None:
    """The uncommitted files, or None, with git's error on stderr, when git
    can't list them."""
    fix = "Make sure this is a git repository (git init) and git is installed."
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"],
            cwd=root,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=git_limit(GIT_READ_TIMEOUT),
            check=False,
        )
    except OSError as e:
        print(f"alpha: could not run git in {root}: {e}. {fix}", file=sys.stderr)
        return None
    except subprocess.TimeoutExpired:
        print(
            f"alpha: git status didn't finish in {GIT_READ_TIMEOUT} s in {root}. "
            "Run it there to see what holds it up.",
            file=sys.stderr,
        )
        return None
    if proc.returncode != 0:
        print(
            f"alpha: could not list changes in {root}: {proc.stderr.strip()}. {fix}",
            file=sys.stderr,
        )
        return None
    entries = proc.stdout.split("\0")
    files: list[str] = []
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) < 4:
            continue
        status, path = entry[:2], entry[3:]
        if "R" in status or "C" in status:
            i += 1  # the next entry is the rename source
        if path.startswith(STATE_DIR + "/"):
            continue
        files.append(path)
    return files


# `git diff` as the hooks and checks parse it, whatever the user's git config.
PATCH = (
    "diff",
    "--no-color",
    "--no-ext-diff",
    "--no-textconv",
    "--src-prefix=a/",
    "--dst-prefix=b/",
    "--inter-hunk-context=0",
    "--submodule=short",
)


def patched_path(line: str) -> str:
    """The path a PATCH's `+++ ` line names: git quotes one that holds a quote,
    a backslash or a control character, and ends one that holds a space with a
    tab."""
    name = line.removeprefix("+++ ").rstrip("\t")
    if name.startswith('"'):
        name = str(ast.literal_eval(name))
    return name.removeprefix("b/")


def _match_parts(path: list[str], pat: list[str]) -> bool:
    if not pat:
        return not path
    if pat[0] == "**":
        return any(_match_parts(path[k:], pat[1:]) for k in range(len(path) + 1))
    if not path:
        return False
    return fnmatch.fnmatchcase(path[0], pat[0]) and _match_parts(path[1:], pat[1:])


def matches(rel_path: str, globs: list[str]) -> bool:
    parts = rel_path.split("/")
    return any(_match_parts(parts, g.split("/")) for g in globs)


def not_code_folders(principles: dict[str, Any]) -> list[str]:
    """The folders the answers list as holding no code; `*` matches within one
    folder name."""
    return [str(f) for f in principles.get("not_code", [])]


def not_code(rel_path: str, principles: dict[str, Any]) -> bool:
    """Whether the file is in a folder the answers list as holding no code."""
    folders = not_code_folders(principles)
    return matches(rel_path, [*folders, *(f"{f}/**" for f in folders)])


def _globs(comp: dict[str, Any], key: str) -> list[str]:
    return [str(g) for g in comp.get(key, [])]


def is_test(rel_path: str, comp: dict[str, Any]) -> bool:
    return matches(rel_path, _globs(comp, "test_globs")) and not matches(
        rel_path, _globs(comp, "exclude_globs")
    )


def is_source(rel_path: str, comp: dict[str, Any]) -> bool:
    return (
        matches(rel_path, _globs(comp, "source_globs"))
        and not matches(rel_path, _globs(comp, "test_globs"))
        and not matches(rel_path, _globs(comp, "exclude_globs"))
    )


def rel_to_root(root: Path, path: str) -> str | None:
    base = root.resolve()
    p = Path(path)
    try:
        return (
            (p if p.is_absolute() else base / p).resolve().relative_to(base).as_posix()
        )
    except ValueError:
        return None


def block(message: str) -> NoReturn:
    print(message, file=sys.stderr)
    sys.exit(2)


SETTINGS_NAMES = {"settings.json", "settings.local.json"}


def settings_path(path: Path) -> bool:
    """Whether path is a Claude Code settings file in any folder, or the
    user's ~/.claude.json, as named or where a symlink leads, without case
    as macOS and Windows file systems compare names. Raises OSError or
    RuntimeError when the path can't be resolved."""

    def names(p: Path, user_config: Path) -> bool:
        return (
            p.parent.name.casefold() == ".claude"
            and p.name.casefold() in SETTINGS_NAMES
        ) or str(p).casefold() == str(user_config).casefold()

    user_config = Path.home() / ".claude.json"
    return names(path, user_config) or names(path.resolve(), user_config.resolve())


def refuse_settings_write(target: Path) -> None:
    """Block a subagent's write to target when it is one of Claude Code's
    settings, or when its path can't be resolved to tell."""
    try:
        settings = settings_path(target)
    except (OSError, RuntimeError) as e:
        block(
            f"A subagent's edit of {target} is refused: its path can't be "
            f"resolved ({e}), so alpha's guard can't tell whether it is one "
            "of Claude Code's settings. Fix the path, or report what you need "
            "instead."
        )
    if settings:
        block(
            f"A subagent may not change Claude Code's settings ({target}): "
            "permissions, MCP approvals and hooks are the user's, set in their "
            "own session. Test an MCP server by driving its binary over stdin "
            "and stdout, and report what you need instead."
        )


def state_path(root: Path, name: str) -> Path:
    directory = root / STATE_DIR
    directory.mkdir(parents=True, exist_ok=True)
    return directory / name


@contextlib.contextmanager
def file_lock(path: Path) -> Generator[None]:
    """Hold an exclusive lock on path while what it guards is read and
    written back; without fcntl, none."""
    if fcntl is None:
        yield
        return
    with path.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def state_lock(root: Path, name: str) -> contextlib.AbstractContextManager[None]:
    """Hold an exclusive lock for a state file while it is read and written
    back."""
    return file_lock(state_path(root, f"{name}.lock"))


KILLED_WAIT = 5


def run_command(command: str, cwd: Path, timeout: float) -> tuple[int, str]:
    try:
        proc = subprocess.Popen(
            command,
            shell=True,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            start_new_session=True,
        )
    except OSError as err:
        return NOT_FOUND, str(err)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()
        # A child in a session of its own outlives the kill, its output open.
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.communicate(timeout=KILLED_WAIT)
        raise TimedOut from None
    return proc.returncode, out


def tail(output: str) -> str:
    return "\n".join(output.rstrip("\n").splitlines()[-TAIL_LINES:])


def first_word(command: str) -> str:
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    return next((word for word in words if "=" not in word), command)


def session_of(inp: dict[str, Any]) -> str:
    """The hook input's session, as a file-name-safe ID; "" when the input
    names none, whose Stop then checks the whole checkout."""
    session = inp.get("session_id")
    return _safe_id(session) if isinstance(session, str) else ""


def session_state(root: Path, name: str, session: str) -> Path:
    """A state file of one session: `<name>-<session>`, so sessions sharing
    a checkout keep apart; plain `<name>` without a session."""
    return state_path(root, f"{name}-{session}" if session else name)


SESSION_STATE = (
    "session-base",
    "session-start",
    "session-files",
    "stop-blocks",
    "stop-accepted",
)
STALE_DAYS = 30


def prune_state(root: Path) -> None:
    """Remove the sessions', subagents' and shell commands' records that no
    hook wrote for STALE_DAYS: a session or subagent that crashed never
    removes its own, and another session's live ones must stay."""
    folder = root / STATE_DIR
    cutoff = time.time() - STALE_DAYS * 86400
    patterns = ["agent-*", "bash-*", *(f"{name}-*" for name in SESSION_STATE)]
    for pattern in patterns:
        for path in folder.glob(pattern):
            with contextlib.suppress(OSError):
                if path.stat().st_mtime < cutoff:
                    path.unlink()


def read_baseline(root: Path, session: str) -> str | None:
    try:
        text = session_state(root, "session-base", session).read_text().strip()
    except OSError:
        return None
    return text or None


def write_baseline(root: Path, sha: str, session: str) -> None:
    session_state(root, "session-base", session).write_text(sha + "\n")


CONTRIBUTING = "CONTRIBUTING.md"


class ExceptionRow(NamedTuple):
    """A row of CONTRIBUTING.md's Exceptions table: a path, a check and why the
    check doesn't hold there."""

    path: str
    check: str
    row: str


def parse_exceptions(text: str) -> list[ExceptionRow]:
    """The rows of the Exceptions table in a CONTRIBUTING.md's text."""
    found: list[ExceptionRow] = []
    inside = False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.strip() == "## Exceptions"
        elif (
            inside and line.startswith("|") and not line.startswith(("| Path", "|---"))
        ):
            cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
            if len(cells) >= 2:
                found.append(ExceptionRow(cells[0], cells[1], line.strip()))
    return found


def exception_rows(root: Path) -> list[ExceptionRow]:
    try:
        return parse_exceptions((root / CONTRIBUTING).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return []


def added_exceptions(now: str, before: str) -> list[ExceptionRow]:
    """The rows of the Exceptions table in `now` whose path and check no row in
    `before` has: rewording an older row's reason doesn't count."""
    old = {(e.path, e.check) for e in parse_exceptions(before)}
    return [e for e in parse_exceptions(now) if (e.path, e.check) not in old]


def newly_excepted(now: str, before: str, check: str) -> bool:
    """Whether the Exceptions table in `now` names `check` for a path the table
    in `before` didn't."""
    return any(e.check == check for e in added_exceptions(now, before))


def covers(path: str, rel: str) -> bool:
    """Whether a row's path covers `rel`: the file itself, a folder holding it,
    or a glob (a path with `*`) matching it. A path without `*` is literal, so
    `web/[id].tsx` names that file only."""
    folder = path.rstrip("/")
    if "*" in path:
        return matches(rel, [path, f"{folder}/**"])
    return rel == folder or rel.startswith(f"{folder}/")


_BACKTICKED = re.compile(r"`([^`]+)`")


def row_cells(row: ExceptionRow) -> list[str]:
    """A row's cells as written, backticks kept."""
    return [c.strip() for c in row.row.strip().strip("|").split("|")]


def row_paths(row: ExceptionRow) -> list[str]:
    """The paths a row's path cell names: each backticked one, or the whole
    cell when none is. `<path>::<item>` (a test in a file) names `<path>`."""
    cell = row_cells(row)[0]
    return [p.strip().split("::")[0] for p in _BACKTICKED.findall(cell) or [cell]]


def rows_for(rows: list[ExceptionRow], rel: str) -> list[ExceptionRow]:
    """The rows with a path that covers `rel`."""
    return [r for r in rows if any(covers(p, rel) for p in row_paths(r))]


PROSE_SUFFIXES = (".md", ".mdx", ".rst", ".txt", ".adoc")


class OptOut(NamedTuple):
    """An opt-out in code: its line, its marker and the rules it names."""

    line: int
    marker: str
    rules: tuple[str, ...]


_OPT_OUT = re.compile(
    r"#\s*(?P<py>(?:(?P<file>ruff|flake8)[ \t]*:[ \t]*)?(?i:noqa)"
    r"|type:\s*ignore|pyright:\s*ignore)(?![\w-])"
    r"|(?P<js>eslint-(?:disable-next-line|disable-line|disable)"
    r"|biome-(?:ignore-all|ignore-start|ignore)|@ts-(?:expect-error|ignore)"
    r"|(?P<nocheck>(?i:@ts-nocheck)))(?![\w-])"
    r"|#(?P<bang>!?)\[\s*(?P<rs>allow|expect)\s*\("
)
_JS_COMMENT = re.compile(r"(?://|/\*+)\s*$")
_RUFF_READS = re.compile(r"[ \t]*:[ \t]*[A-Z]+[0-9]|(?![ \t]*:)(?:[\s#]|$)")
_PYTHON_TOKEN = re.compile(
    r"""(?P<alone>(?m:^)[ \t\f\ufeff]*#[^\n]*)|#[^\n]*"""
    r"""|(?P<triple>"{3}|'{3})(?:\\.|(?!(?P=triple))[^\\])*(?P=triple)"""
    r"""|(?P<quote>["'])(?:\\.|(?!(?P=quote))[^\\\n])*(?P=quote)?""",
    re.DOTALL,
)
_TS_NOCHECK = re.compile(
    r"\ufeff?(?:#!.*\n)?(?:\s|//.*\n|/\*(?:[^*]|\*(?!/))*\*/)*"
    r"///?\s*@ts-nocheck(?![^\s:])",
    re.IGNORECASE,
)
_NOQA_CODES = re.compile(r"[ \t]*:\s*([A-Z]+[0-9]+(?:[\s,]+[A-Z]+[0-9]+)*)")
_BRACKETED = re.compile(r"\[([^\]\n]*)\]")
_BIOME_RULE = re.compile(r"[ \t]+([^\s:]+)")
_ATTRIBUTE_ARGS = re.compile(r'((?:"(?:\\.|[^"\\])*"|[^")])*)\)')
_STRING = re.compile(r'"(?:\\.|[^"\\])*"')
_RUST_LINT = re.compile(r"[\w:]+")


def _marker(m: re.Match[str]) -> str:
    if m["py"]:
        return "# " + re.sub(r"\s*:\s*", ": ", m["py"].lower())
    if m["js"]:
        return m["js"].lower()
    return f"#{m['bang']}[{m['rs']}]"


def _rules(m: re.Match[str], text: str) -> tuple[str, ...]:
    end = m.end()
    if m["rs"]:
        args = _ATTRIBUTE_ARGS.match(text, end)
        items = _STRING.sub("", args[1]).split(",") if args else []
        return tuple(i.strip() for i in items if _RUST_LINT.fullmatch(i.strip()))
    newline = text.find("\n", end)
    rest = text[end : None if newline < 0 else newline]
    if m["py"] and m["py"].lower().endswith("noqa"):
        codes = _NOQA_CODES.match(rest)
        return tuple(codes[1].replace(",", " ").split()) if codes else ()
    if m["py"]:
        listed = _BRACKETED.match(rest)
        items = listed[1].split(",") if listed else []
        return tuple(i.strip() for i in items if i.strip())
    if m["js"].startswith("eslint"):
        rest = rest.split("*/")[0].split("--")[0]
        return tuple(r.strip() for r in rest.split(",") if r.strip())
    rule = _BIOME_RULE.match(rest) if m["js"].startswith("biome") else None
    return (rule[1],) if rule else ()


def _context(prefix: str, comment: str) -> str:
    """Where the end of `prefix` lies: `string` inside a `"` or `'` string,
    `comment` after an unquoted `comment` leader (`#` in Python, `//` in JS,
    TS and Rust), where a quote opens nothing, else `code`."""
    quote = ""
    escaped = False
    for i, char in enumerate(prefix):
        if escaped:
            escaped = False
        elif quote and char == "\\":
            escaped = True
        elif char == quote:
            quote = ""
        elif quote:
            continue
        elif prefix.startswith(comment, i):
            return "comment"
        elif char in "\"'":
            quote = char
    return "string" if quote else "code"


def _obeyed_ends(text: str, found: list[re.Match[str]]) -> set[int]:
    """Where the whole-file markers their tools obey end: ruff reads `# ruff:
    noqa` and `# flake8: noqa` in a comment on its own line, where a colon after
    them needs codes; TypeScript reads `@ts-nocheck` in a `//` comment above the
    first statement."""
    ends: set[int] = set()
    files = [m for m in found if m["file"]]
    if files:
        alone = {t.start() for t in _PYTHON_TOKEN.finditer(text) if t["alone"]}
        ends = {
            m.end()
            for m in files
            if text.rfind("\n", 0, m.start()) + 1 in alone
            and _RUFF_READS.match(text, m.end())
        }
    head = _TS_NOCHECK.match(text) if any(m["nocheck"] for m in found) else None
    return ends | {head.end()} if head else ends


def opt_outs(text: str) -> list[OptOut]:
    """The opt-outs in a file's text: Python's noqa, type-ignore and
    pyright-ignore comments, ruff's whole-file noqa comments, ESLint's disable
    comments, Biome's ignore comment, the TypeScript directives and Rust's allow
    and expect attributes, each at its first line. One inside a string literal
    isn't one, nor is a Rust attribute inside a comment or a whole-file marker
    its tool ignores."""
    matches = list(_OPT_OUT.finditer(text))
    obeyed = _obeyed_ends(text, matches)
    found: list[OptOut] = []
    for m in matches:
        start = text.rfind("\n", 0, m.start()) + 1
        prefix = text[start : m.start()]
        context = _context(prefix, "#" if m["py"] else "//")
        if (
            context == "string"
            or (m["rs"] and context == "comment")
            or (m["js"] and not _JS_COMMENT.search(prefix))
            or ((m["file"] or m["nocheck"]) and m.end() not in obeyed)
        ):
            continue
        line = text.count("\n", 0, m.start()) + 1
        found.append(OptOut(line, _marker(m), _rules(m, text)))
    return found


def rule_key(name: str) -> str:
    """A rule's name as rows and opt-outs compare it: `-` and `_` alike, with or
    without `clippy::`."""
    return name.strip().lower().replace("-", "_").removeprefix("clippy::")


_LINT_TOKEN = re.compile(r"clippy::[\w-]+|\b[A-Z]+[0-9]{3,}\b|\breport[A-Z]\w*")
_PLUGIN_RULE = re.compile(r"@?[\w-]+(?:/[\w-]+)+")


def cell_tokens(row: ExceptionRow) -> list[str]:
    """The backticked tokens of a row's check cell, the only form in which a
    bare name (`dead_code`, `no-console`, a `plugin/rule`) counts: a plain word
    of prose (`deprecated`, `ruff excludes all of it`) isn't one."""
    return [t.strip() for t in _BACKTICKED.findall(row_cells(row)[1])]


def row_rules(row: ExceptionRow) -> set[str]:
    """The rules a row's check cell names by a lint's form (`clippy::exit`,
    `PLC0415`, `reportUnknownMemberType`, a backticked `plugin/rule`) or an
    opt-out marker; an empty set for a row about no lint (a tool's
    exclude, a slow test, a `consistency/<rule>` excuse). A ruff, flake8 or
    TypeScript code has three digits or more, so a cited rule's `T19` isn't
    one, and a link's target (`docs/testing.md`) isn't a `plugin/rule`."""
    plugin = [t for t in cell_tokens(row) if _PLUGIN_RULE.fullmatch(t)]
    tokens = [
        t
        for t in [*_LINT_TOKEN.findall(row.check), *plugin]
        if not t.startswith("consistency/")
    ]
    markers = [_marker(m) for m in _OPT_OUT.finditer(row.check)]
    return {rule_key(t) for t in [*tokens, *markers]}


def names_rule(row: ExceptionRow, rule: str) -> bool:
    """Whether a row's check cell names the rule: by `row_rules`, or by a
    backticked token equal to the rule by `rule_key`, the only form a rustc
    lint (`dead_code`), an ESLint core rule (`no-console`) or a mypy code has."""
    key = rule_key(rule)
    return key in row_rules(row) or key in {rule_key(t) for t in cell_tokens(row)}


def overrides_in_effect(principles: dict[str, Any]) -> list[str]:
    return [
        f"{p.get('id')}: {p['override']}"
        for p in principles.get("principles", [])
        if p.get("override")
    ]


WRITING = ("smallest-change", "scope-first", "fix-at-the-root", "lean-structure")


def writing_principles(principles: dict[str, Any]) -> list[str]:
    """The code-writing principles in effect, to steer code as it's written,
    not only at review."""
    found: list[str] = []
    for entry in principles.get("principles", []):
        if not isinstance(entry, dict):
            continue
        p = cast("dict[str, Any]", entry)
        if p.get("id") in WRITING and p.get("active", True) is not False:
            found.append(f"- {p.get('title')}: {p.get('statement')}")
    return found


def context_text(root: Path, principles: dict[str, Any]) -> str:
    lines = [
        "alpha: what the product does is in docs/alpha/specification.md and how the "
        "work is done in CONTRIBUTING.md; read the parts that bear on your change "
        "before changing anything, and record a decision there with the decision "
        "skill."
    ]
    exceptions = exception_rows(root)
    if exceptions:
        lines += ["Exceptions in effect (CONTRIBUTING.md):"]
        lines += [e.row for e in exceptions]
    overrides = overrides_in_effect(principles)
    if overrides:
        lines += ["Principle overrides:", *(f"- {o}" for o in overrides)]
    writing = writing_principles(principles)
    if writing:
        lines += [
            "Write code by these principles (docs/alpha/principles.toml):",
            *writing,
        ]
    return "\n".join(lines)


def _safe_id(agent_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", agent_id)


def agent_files_path(root: Path, agent_id: str) -> Path:
    return state_path(root, f"agent-{_safe_id(agent_id)}.json")


def agent_state_path(root: Path, agent_id: str, name: str) -> Path:
    return state_path(root, f"agent-{_safe_id(agent_id)}-{name}")


def session_files_path(root: Path, session: str) -> Path:
    return session_state(root, "session-files", session)


def bash_snapshot_path(root: Path, tool_use_id: str) -> Path:
    return state_path(root, f"bash-{_safe_id(tool_use_id)}.json")


def _record(path: Path) -> tuple[list[str], dict[str, int]]:
    """A session's or subagent's record: its files in the order first
    recorded, and when each was last recorded (time.time_ns)."""
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return [], {}
    if not isinstance(data, dict):
        return [], {}
    record = cast("dict[str, Any]", data)
    files: object = record.get("files")
    listed = cast("list[Any]", files) if isinstance(files, list) else []
    at: object = record.get("at")
    times = cast("dict[str, Any]", at) if isinstance(at, dict) else {}
    return (
        [str(f) for f in listed],
        {str(k): v for k, v in times.items() if isinstance(v, int)},
    )


def recorded_files(path: Path) -> list[str]:
    """The files a session's or subagent's record lists."""
    return _record(path)[0]


def recorded_since(path: Path, since: int) -> set[str]:
    """The files a record got, again or for the first time, at or after
    `since` (time.time_ns)."""
    return {rel for rel, at in _record(path)[1].items() if at >= since}


def agent_files(root: Path, agent_id: str) -> list[str]:
    return recorded_files(agent_files_path(root, agent_id))


def record_files(path: Path, rels: list[str]) -> None:
    """Add files to a record, under a lock: a session's parallel tool calls
    and its subagents write the same record at once."""
    with file_lock(path.with_name(f"{path.name}.lock")):
        files, at = _record(path)
        files += [rel for rel in dict.fromkeys(rels) if rel not in files]
        at.update(dict.fromkeys(rels, time.time_ns()))
        path.write_text(json.dumps({"files": files, "at": at}))


def record_edit(root: Path, inp: dict[str, Any], rels: list[str]) -> None:
    """Record files a tool call changed: for its session's Stop, and for its
    subagent's SubagentStop when a subagent made it."""
    session = session_of(inp)
    if session:
        record_files(session_files_path(root, session), rels)
    agent = inp.get("agent_id")
    if isinstance(agent, str) and agent:
        record_files(agent_files_path(root, agent), rels)


def heartbeat_orchestrator(root: Path) -> str | None:
    """The agent ID on the heartbeat's `orchestrator: <id>` line."""
    try:
        text = (root / HEARTBEAT).read_text()
    except (OSError, UnicodeDecodeError):
        return None
    for line in text.splitlines():
        name, colon, agent = line.partition(":")
        if colon and name.strip() == "orchestrator" and agent.strip():
            return agent.strip()
    return None


def beat(root: Path) -> None:
    """Move a run's heartbeat to now; a checkout without one gets none."""
    with contextlib.suppress(OSError):
        os.utime(root / HEARTBEAT)


def agent_running(root: Path, agent: str, kind: str) -> None:
    """Record a run's subagent while it works: the file's text is its type,
    its modification time when it started or was resumed. A record that
    can't be written is skipped: it only feeds `alpha status --build`."""
    folder = root / AGENTS_DIR
    with contextlib.suppress(OSError):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / _safe_id(agent)).write_text(kind)


def agent_done(root: Path, agent: str) -> None:
    with contextlib.suppress(OSError):
        (root / AGENTS_DIR / _safe_id(agent)).unlink()


def newest_ledger(root: Path) -> Path | None:
    """The newest run's ledger in this checkout, by modification time."""
    ledgers = list((root / NOTES_DIR).glob("*/progress.md"))
    return max(ledgers, key=lambda p: p.stat().st_mtime) if ledgers else None


def run_rules(root: Path, ledger: Path) -> str:
    """The rules every subagent of the run that `ledger` records works by, so
    its brief names only the work. The scratch is alpha.run_status's
    scratch_dir: the hooks run without the alpha package."""
    slug = ledger.parent.name
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--absolute-git-dir"],
            cwd=root,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=GIT_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        scratch = "unknown"
    else:
        git_dir = proc.stdout.strip()
        scratch = f"{git_dir}/alpha/tmp/{slug}/" if proc.returncode == 0 else "unknown"
    return (
        f"alpha: run rules ({slug}): Give a long command (a full test suite, a "
        "build) the Bash timeout 600000. Never set run_in_background and never "
        "use Monitor. A command the harness moved to the background is waited "
        "on through its notification and never started again. Check trees go in "
        f"the run's scratch ({scratch}), one per role at <scratch>/<role>, each "
        "with its own build output, never shared by two trees. A report's "
        f"detail goes in the reports folder, {NOTES_DIR}/{slug}/reports/. "
        "The settings, permissions and MCP approvals are the user's: report a "
        "need for one instead of changing them."
    )


STATE_GLOB = f"{STATE_DIR}/**"
ALPHA_GLOB = f"{ALPHA_DIR}/**"
# What a shell command may not write, besides alpha's own folder: the files
# whose change switches alpha's hooks off. An edit of the settings files is
# judged entry by entry (guard_paths), a shell write can't be.
SHELL_WIRING = (SETTINGS, LOCAL_SETTINGS, PRINCIPLES)


def _covers(rel: str, folder: str) -> bool:
    return rel == folder or rel.startswith(f"{folder}/") or folder.startswith(f"{rel}/")


def protected_glob(
    rel: str, principles: dict[str, Any], shell: bool = False
) -> str | None:
    """The protection `rel` falls under, or None. `shell`: a shell command's
    write, which may not touch the hook wiring at all."""
    rel = rel.rstrip("/")
    if _covers(rel, STATE_DIR):
        return STATE_GLOB
    if rel.startswith(f"{BASELINE_DIR}/"):
        for glob in principles.get("protected", {}).get("paths", []):
            if matches(rel, [str(glob)]):
                return str(glob)
    if rel.startswith(f"{NOTES_DIR}/"):
        return None  # a paused session's resume notes, gitignored
    if _covers(rel, ALPHA_DIR):
        return ALPHA_GLOB
    if shell and any(rel == w or w.startswith(f"{rel}/") for w in SHELL_WIRING):
        return rel
    for glob in principles.get("protected", {}).get("paths", []):
        if matches(rel, [str(glob)]):
            return str(glob)
    return None


def alpha_hook_entries(text: str) -> list[str] | None:
    """alpha's hook entries in a settings file's text, as comparable strings
    (event, matcher, command), or None when it isn't a JSON object."""
    try:
        data: object = json.loads(text) if text.strip() else {}
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    found: list[str] = []
    hooks: object = cast("dict[str, Any]", data).get("hooks")
    events = cast("dict[str, Any]", hooks) if isinstance(hooks, dict) else {}
    for event, groups in events.items():
        listed = cast("list[object]", groups) if isinstance(groups, list) else []
        for group in listed:
            if not isinstance(group, dict):
                continue
            g = cast("dict[str, Any]", group)
            raw: object = g.get("hooks")
            entries = cast("list[object]", raw) if isinstance(raw, list) else []
            for entry in entries:
                command: object = (
                    cast("dict[str, Any]", entry).get("command")
                    if isinstance(entry, dict)
                    else None
                )
                if isinstance(command, str) and f"{HOOKS_DIR}/" in command:
                    found.append(f"{event}\t{g.get('matcher', '')}\t{command}")
    return sorted(found)


def disables_hooks(text: str) -> bool:
    try:
        data: object = json.loads(text) if text.strip() else {}
    except ValueError:
        return False
    return isinstance(data, dict) and bool(
        cast("dict[str, Any]", data).get("disableAllHooks")
    )


def protected_message(rel: str, glob: str, principles: dict[str, Any]) -> str:
    if glob == ALPHA_GLOB:
        how = (
            " Change the answers with alpha answers write, then alpha update."
            if rel.endswith(("project.json", "adoption.json"))
            else " alpha update rewrites alpha's own files."
        )
        return (
            f"{rel} is alpha's own ({ALPHA_DIR}/): its hooks, checks and answers, "
            f"which only {HOOKS_OFF} switches off.{how} Ask the user if it's wrong."
        )
    if rel in SHELL_WIRING:
        return (
            f"{rel} wires alpha's hooks, so a shell command may not write it; only "
            f"{HOOKS_OFF} switches the hooks off. Edit it with the Edit tool (a "
            "permission, say), or ask the user."
        )
    if glob == STATE_GLOB:
        return (
            f"{rel} is protected: alpha's hooks keep their state there "
            f"({STATE_DIR}/), and nothing else may "
            f"write or delete it; only {HOOKS_OFF} switches alpha's hooks off. "
            "Read it if you need to; ask the user if it's wrong."
        )
    head = (
        f"{rel} is protected (`{glob}` in docs/alpha/principles.toml), so Claude can't "
        "edit it."
    )
    if rel.startswith(f"{BASELINE_DIR}/"):
        return (
            f"{head} Baselines shrink by themselves: running the check tightens "
            "the file when findings are fixed, and you commit it. To keep a new "
            "finding, add a row to CONTRIBUTING.md's Exceptions table naming the "
            "check and why, then run alpha baseline capture <project> --check <id>; "
            "findings of a rule an alpha update turned on need no row until the update "
            "is merged, but fix every other new finding first."
        )
    protected = principles.get("protected", {})
    if glob in [str(g) for g in protected.get("extra", [])]:
        return f"{head} Ask the user to change it by hand."
    comp = next(
        (
            c
            for c in components_for(rel, principles)
            if rel in [str(p) for p in c.get("lockfiles", [])]
        ),
        None,
    )
    if comp is not None:
        setup = comp.get("commands", {}).get("setup")
        hint = setup if isinstance(setup, str) and setup else "your package manager"
        return (
            f"{head} Lockfiles change only through the package manager (e.g. {hint})."
        )
    return f"{head} Secrets belong in the environment, never in files Claude edits."


# --- a reviewer's report, read when it stops ---

# The block ends at a fence that starts or ends a line: one inside a JSON string,
# which holds no line break, does neither.
_JSON_BLOCK = re.compile(
    r"```json[ \t]*\n(.*?)(?:(?<=\n)[ \t]*```|```[ \t]*(?=[\r\n]|\Z))", re.S
)
# Claude Code may still be appending the reviewer's last entry to its
# transcript when the hook starts, so a report not there yet is looked for
# again this many times, this many seconds apart.
TRANSCRIPT_TRIES = 5
TRANSCRIPT_WAIT = 0.25


class ReportError(Exception):
    """A report its hook can't use; the message says what is wrong with it."""


def send_back(problem: str, contract: str) -> NoReturn:
    print(json.dumps({"decision": "block", "reason": f"{problem} {contract}"}))
    sys.exit(0)


def _is_prompt(entry: dict[str, Any]) -> bool:
    """A message the reviewer was sent: its task, or a later request."""
    if entry.get("type") != "user" or entry.get("isMeta"):
        return False
    content: object = cast("dict[str, Any]", entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return True
    blocks = cast("list[object]", content) if isinstance(content, list) else []
    return not any(
        cast("dict[str, Any]", b).get("type") == "tool_result"
        for b in blocks
        if isinstance(b, dict)
    )


def _said(entry: dict[str, Any]) -> list[str]:
    """What an assistant entry says: its text, and the text its tool calls
    carry, such as the report of a hand-back."""
    content: object = cast("dict[str, Any]", entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return [content]
    said: list[str] = []
    for raw in cast("list[object]", content) if isinstance(content, list) else []:
        block = cast("dict[str, Any]", raw) if isinstance(raw, dict) else {}
        if block.get("type") == "text":
            said.append(str(block.get("text", "")))
        elif block.get("type") == "tool_use" and isinstance(block.get("input"), dict):
            values = cast("dict[str, object]", block["input"]).values()
            said += [v for v in values if isinstance(v, str)]
    return said


def _latest_turn(path: object) -> str:
    """What the reviewer said since it was last asked, from its transcript:
    the report can end in a hand-back instead of a last message."""
    if not isinstance(path, str):
        return ""
    try:
        # A line still being written may end mid-character, and won't parse.
        lines = Path(path).read_bytes().decode("utf-8", "replace").splitlines()
    except OSError:
        return ""
    said: list[str] = []
    for line in lines:
        try:
            raw: object = json.loads(line)
        except ValueError:
            continue
        entry = cast("dict[str, Any]", raw) if isinstance(raw, dict) else {}
        if _is_prompt(entry):
            said = []
        elif entry.get("type") == "assistant":
            said += _said(entry)
    return "\n".join(said)


def report_text(inp: dict[str, Any]) -> str:
    """The report of the reviewer whose SubagentStop input this is."""
    message = inp.get("last_assistant_message")
    text = message if isinstance(message, str) else ""
    for attempt in range(TRANSCRIPT_TRIES):
        if _JSON_BLOCK.search(text):
            break
        if attempt:
            time.sleep(TRANSCRIPT_WAIT)
        text = _latest_turn(inp.get("agent_transcript_path")) or text
    return text


def report_json(text: str) -> dict[str, Any]:
    """The object in the report's last json block."""
    blocks = _JSON_BLOCK.findall(text)
    if not blocks:
        raise ReportError("Your report has no json block.")
    try:
        data: object = json.loads(blocks[-1])
    except ValueError as e:
        raise ReportError(f"The json block isn't valid JSON ({e}).") from e
    if not isinstance(data, dict):
        raise ReportError("The json block must be an object.")
    return cast("dict[str, Any]", data)
