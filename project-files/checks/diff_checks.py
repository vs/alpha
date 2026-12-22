"""Checks on a pull request's diff against its base (run in CI by mise).

Usage, from the repo root: diff_checks.py <check>, with <check> one of
immutable-migrations, squawk, duplication and baselines.
Stdlib only. ALPHA_BASE is the base ref (empty outside pull requests) and
PR_BODY the pull request description.
"""

import ast
import fnmatch
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from typing import Any, NamedTuple, cast

import ratchet

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
import _common

APPROVAL = "alpha: migration edit approved"
BASELINES = ".claude/alpha/baselines"
# jscpd's names for the languages of the kit's stacks. It has a format of its
# own for .tsx and .jsx.
CODE_FORMATS = "python,typescript,tsx,javascript,jsx,rust"
# The suffixes jscpd reads as those formats.
CODE_SUFFIXES = (
    *(".py", ".pyi", ".pyx", ".pxd", ".rs", ".ts", ".mts", ".cts", ".tsx"),
    *(".js", ".mjs", ".cjs", ".es", ".es6", ".jsx"),
)
JSCPD_MISSING = (
    "jscpd isn't on this shell's PATH; run: mise install, and activate mise in the "
    "shell"
)
MIN_LINES = 5  # the shortest clone jscpd reports
GIT_TIMEOUT = 60
TOOL_TIMEOUT = 300
HUNK = re.compile(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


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


def data_globs(key: str) -> list[str]:
    try:
        with open("docs/alpha/principles.toml", "rb") as f:
            data = tomllib.load(f).get("data", {})
    except (OSError, tomllib.TOMLDecodeError):
        return []
    value = data.get(key, [])
    if not isinstance(value, list):
        return []
    return [str(g) for g in cast(list[Any], value)]


class GitError(Exception):
    pass


def git(*args: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            errors="replace",  # a diff holds files of any encoding
            timeout=GIT_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        raise GitError(
            f"alpha: git {shlex.join(args)} didn't finish in {GIT_TIMEOUT} s; run "
            "the check again."
        ) from None


def resolve_base(check: str) -> str | None:
    base = os.environ.get("ALPHA_BASE", "").strip()
    if not base:
        print(f"alpha: no base ref (not a pull request); {check} skipped")
        return None
    if git("rev-parse", "--verify", "--quiet", f"{base}^{{commit}}").returncode == 0:
        return base
    raise GitError(
        f"alpha: {check} can't find the base {base}.\n"
        "  Fetch the full history (git fetch origin; in CI, actions/checkout with "
        "fetch-depth: 0), then run the check again."
    )


def changes(base: str) -> list[tuple[str, str]]:
    result = git("diff", "--name-status", "--no-renames", "-z", f"{base}...HEAD")
    if result.returncode != 0:
        raise GitError(
            f"alpha: git diff {base}...HEAD failed:\n{result.stderr.strip()}\n"
            "  Fetch the full history: actions/checkout with fetch-depth: 0, "
            f"and make sure {base} shares history with this branch."
        )
    fields = result.stdout.split("\0")
    return [(fields[i][:1], fields[i + 1]) for i in range(0, len(fields) - 1, 2)]


def immutable_migrations() -> int:
    base = resolve_base("immutable-migrations")
    if base is None:
        return 0
    globs = data_globs("migration_paths")
    edited = [p for s, p in changes(base) if s in ("M", "D", "T") and matches(p, globs)]
    if not edited:
        return 0
    body_lines = [ln.strip() for ln in os.environ.get("PR_BODY", "").splitlines()]
    if APPROVAL in body_lines:
        print(
            f"alpha: migration edit approved in the PR description: {', '.join(edited)}"
        )
        return 0
    for path in edited:
        print(f"alpha: {path} is an applied migration, changed or deleted vs {base}.")
        print(f"  Restore it: git checkout {base} -- {shlex.quote(path)}")
        print("  Then put the change in a new migration instead.")
    print(f"  If the edit is intended, add a line `{APPROVAL}` to the PR description.")
    return 1


def squawk() -> int:
    base = resolve_base("squawk")
    if base is None:
        return 0
    globs = data_globs("squawk_paths")
    files = [
        p
        for s, p in changes(base)
        if s == "A" and p.endswith(".sql") and matches(p, globs)
    ]
    if not files:
        return 0
    if shutil.which("squawk") is None:
        print("alpha: squawk is not installed; run: mise install")
        return 1
    command = shlex.join(["squawk", *files])
    try:
        code, output = _common.run_command(command, Path.cwd(), TOOL_TIMEOUT)
    except _common.TimedOut:
        print(f"alpha: squawk didn't finish in {TOOL_TIMEOUT} s; run the check again.")
        return 1
    print(output, end="")
    return code


class Place(NamedTuple):
    file: str
    first: int
    last: int


class Clone(NamedTuple):
    one: Place
    other: Place
    is_new: bool


class Hunk(NamedTuple):
    """Lines the branch added or changed, or with `size` 0 the line it deleted
    others after."""

    first: int
    size: int
    replaced: int  # how many lines it had before


# How much of a place the branch wrote.
NONE, PART, WHOLE = range(3)


class ScanError(Exception):
    """jscpd gave no answer: neither a pass nor a clone."""


def _place(end: dict[str, Any]) -> Place:
    return Place(str(end["name"]), int(end["start"]), int(end["end"]))


def _ignored(path: str) -> str:
    """jscpd's glob for one path, or for all in the folder a `/` ends. A comma
    separates its globs, whatever is around it."""
    literal = re.sub(r"[][{}*?]", r"[\g<0>]", path).replace("\\", "?")
    return f"./{literal.replace(',', '?')}{'**' if path.endswith('/') else ''}"


def _unscanned(root: Path) -> list[str]:
    """The globs jscpd leaves out: alpha's own files, whose copies repeat each
    other, the not-code folders, and the untracked files, which no commit has.
    Its `*` also matches `/`, so the folders' is expanded here."""
    principles = _common.load_principles(root, fail_code=1) or {}
    folders = [
        f"{path.relative_to(root).as_posix()}/"
        for folder in _common.not_code_folders(principles)
        for path in sorted(root.glob(folder))
    ]
    others = (
        "ls-files -z --others --exclude-standard --directory --no-empty-directory"
    ).split()
    untracked = [
        path
        for path in git("-C", str(root), *others).stdout.split("\0")
        if path.endswith(("/", *CODE_SUFFIXES))
    ]
    return [_ignored(path) for path in (".claude/", *folders, *untracked)]


def _clones(root: Path, start: str, timeout: int) -> list[Clone]:
    """The clones in the code, each new or already in `start`'s tree."""
    with tempfile.TemporaryDirectory() as out:
        command = ["jscpd", "--baseline-from-ref", start, "--format", CODE_FORMATS]
        command += ["--min-lines", str(MIN_LINES)]
        command += ["--ignore", ",".join(_unscanned(root))]
        command += ["--reporters", "json", "--output", out, "."]
        try:
            code, output = _common.run_command(shlex.join(command), root, timeout)
        except _common.TimedOut:
            raise ScanError(f"it didn't finish in {timeout} s") from None
        if code != 0:
            raise ScanError(f"it exited {code}:\n{_common.tail(output)}")
        try:
            report = json.loads((Path(out) / "jscpd-report.json").read_text("utf-8"))
            return [
                Clone(_place(c["firstFile"]), _place(c["secondFile"]), bool(c["isNew"]))
                for c in report["duplicates"]
            ]
        except (OSError, ValueError, KeyError, TypeError) as err:
            raise ScanError(f"its JSON report can't be read ({err!r})") from err


def _hunks(root: Path, start: str) -> dict[str, list[Hunk]]:
    """What the commits since `start` changed in each file; a moved file's lines
    are compared with the file it was."""
    options = "--unified=0 --no-color --no-ext-diff --find-renames --dst-prefix=b/"
    quoting = ("-C", str(root), "-c", "core.quotePath=false")
    diff = git(*quoting, "diff", *options.split(), start, "HEAD")
    if diff.returncode != 0:
        raise GitError(f"alpha: git diff {start} HEAD failed:\n{diff.stderr}")
    found: dict[str, list[Hunk]] = {}
    path, header = "", False
    for line in diff.stdout.split("\n"):
        hunk = HUNK.match(line)
        if line.startswith("diff --git "):
            header = True
        elif header and line.startswith("+++ "):
            name = line.removeprefix("+++ ").rstrip("\t")
            # git quotes a name that holds a quote, a backslash or a tab.
            name = str(ast.literal_eval(name)) if name.startswith('"') else name
            path = name.removeprefix("b/")
        elif hunk:
            header = False
            replaced, first, size = hunk.groups(default="1")
            found.setdefault(path, []).append(
                Hunk(int(first), int(size), int(replaced))
            )
    return found


def _written(place: Place, hunks: list[Hunk]) -> int:
    """How much of `place` the branch wrote: NONE, PART or WHOLE. Its first and
    last lines don't count: a clone may share only part of them, so the edit
    that cuts an old clone short is on one. A block long enough to be a clone,
    in a hunk that lengthens the file by as much, is WHOLE: git may take lines
    of a copy for old ones."""
    inside = range(place.first + 1, place.last)
    added = [
        len(set(range(h.first, h.first + h.size)).intersection(inside)) for h in hunks
    ]
    deleted = any(h.size == 0 and h.first in inside[:-1] for h in hunks)
    if not any(added) and not deleted:
        return NONE
    block = any(
        n >= MIN_LINES and h.size - h.replaced >= MIN_LINES
        for h, n in zip(hunks, added, strict=True)
    )
    return WHOLE if block or sum(added) == len(inside) else PART


def added_clones(
    clones: list[Clone], hunks: dict[str, list[Hunk]]
) -> list[tuple[Place, Place]]:
    """The clones the branch adds: the place it wrote more of, then the other.

    A clone is an old one when the branch wrote neither place, or a part of
    each, as the same fix in both copies does. So is one that shares no place
    with a clone jscpd calls new: of several equal clones, jscpd calls as many
    new as there are more than before, whichever they are.
    """
    new = {place for c in clones if c.is_new for place in (c.one, c.other)}
    added: list[tuple[Place, Place]] = []
    for one, other, _ in clones:
        written = [_written(p, hunks.get(p.file, [])) for p in (one, other)]
        old = written in ([NONE, NONE], [PART, PART])
        if not old and (one in new or other in new):
            added.append((one, other) if written[0] >= written[1] else (other, one))
    return added


def _generated(root: Path) -> set[str]:
    """The files alpha wrote in the components, as its install record lists
    them: two components of one stack get the same ones."""
    try:
        record: object = json.loads((root / _common.INSTALL_RECORD).read_text("utf-8"))
    except (OSError, ValueError):
        return set()
    if not isinstance(record, dict):
        return set()
    return set(cast(dict[str, list[str]], record).get("generated", []))


def clones_since(
    root: Path, start: str, timeout: int, files: list[str] | None = None
) -> list[tuple[Place, Place]]:
    """The clones the commits since the commit `start` add, as `added_clones`
    gives them, but not those between two different files alpha wrote. The
    review brief lists them too (additions.py): what those commits changed
    outside its `files`, main's work, counts as there before."""
    hunks = _hunks(root, start)
    if files is not None:
        hunks = {path: found for path, found in hunks.items() if path in files}
    alphas = _generated(root)
    clones = [
        clone
        for clone in _clones(root, start, timeout)
        if clone.one.file == clone.other.file
        or not {clone.one.file, clone.other.file} <= alphas
    ]
    return added_clones(clones, hunks)


def duplication() -> int:
    base = resolve_base("duplication")
    if base is None or not changes(base):
        return 0
    if shutil.which("jscpd") is None:
        print(f"alpha: {JSCPD_MISSING}")
        return 1
    try:
        added = clones_since(Path.cwd(), _merge_base(base), TOOL_TIMEOUT)
    except ScanError as err:
        print(
            f"alpha: jscpd couldn't compare this branch with {base}: {err}\n"
            "  Fix what it names (its settings are in .jscpd.json, if the project "
            "has one), then run the check again."
        )
        return 1
    for here, there in added:
        print(
            f"{here.file}:{here.first}: duplication/new-clone: lines "
            f"{here.first}-{here.last} repeat {there.file}:{there.first}-{there.last}: "
            "keep one copy and use it in both places."
        )
    if added:
        print(
            "  If two copies must stay apart, add a row to the Exceptions table in "
            f"{_common.CONTRIBUTING} naming the file and `duplication`, and why, "
            "then put `jscpd:ignore-start` and `jscpd:ignore-end` comments around "
            "the new copy."
        )
    return 1 if added else 0


def _merge_base(base: str) -> str:
    """Where this branch left the base: baselines are compared there, so a
    branch behind the base isn't held to findings the base fixed since."""
    found = git("merge-base", base, "HEAD")
    return found.stdout.strip() if found.returncode == 0 else base


def _counts_at(ref: str, path: str) -> ratchet.Counts | None:
    """The baseline at `ref`, or None where it didn't exist."""
    shown = git("show", f"{ref}:{path}")
    return ratchet.parse_baseline(shown.stdout) if shown.returncode == 0 else None


def _check_of(path: str) -> str:
    return Path(path).stem.replace(".", ":")


def _held_growth(
    ref: str, path: str, now: ratchet.Counts, before: ratchet.Counts | None
) -> list[tuple[str, str, int, int]]:
    """The growth that needs a newly listed check or an Exceptions row: all of a
    new baseline's, else what `ratchet.held_growth` keeps."""
    grown, _ = ratchet.compare(now, before or {})
    if before is None:
        return grown
    started = git("show", f"{ref}:{_common.INSTALL_RECORD}").stdout
    updated = ratchet.kit_updated(Path.cwd(), started)
    held = ratchet.held_growth(_check_of(path), grown, updated, before)
    joined = sorted({entry[1] for entry in grown if entry not in held})
    if joined:
        print(f"alpha: {path} takes the findings of new rules: {', '.join(joined)}.")
    return held


def _baselined(text: str) -> set[str]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return set()
    entries = cast(list[object], data.get("baselines", []))
    return {
        str(cast(dict[str, object], e).get("id"))
        for e in entries
        if isinstance(e, dict)
    }


def _excepted_here(ref: str, check: str) -> bool:
    """Whether CONTRIBUTING.md's Exceptions table names `check` for a path it
    didn't at `ref`."""
    contributing = _common.CONTRIBUTING
    try:
        now = Path(contributing).read_text(encoding="utf-8")
    except OSError:
        return False
    before = git("show", f"{ref}:{contributing}").stdout
    return _common.newly_excepted(now, before, check)


def baselines() -> int:
    base = resolve_base("baselines")
    if base is None:
        return 0
    ref = _merge_base(base)
    principles = "docs/alpha/principles.toml"
    try:
        listed_now = _baselined(Path(principles).read_text(encoding="utf-8"))
    except OSError:
        listed_now: set[str] = set()
    listed_before = _baselined(git("show", f"{ref}:{principles}").stdout)
    folder = Path(BASELINES)
    paths = {p.as_posix() for p in folder.glob("*.json")}
    listed = git("ls-tree", "--name-only", ref, f"{BASELINES}/")
    paths |= {p for p in listed.stdout.splitlines() if p.endswith(".json")}
    failed = False
    for path in sorted(paths):
        now_path = Path(path)
        check = _check_of(path)
        try:
            now: dict[str, dict[str, int]] = (
                ratchet.read_baseline(now_path) if now_path.is_file() else {}
            )
            before = _counts_at(ref, path)
        except ValueError as e:
            print(f"alpha: {path} can't be read ({e}). Restore it from {base}.")
            failed = True
            continue
        grown = _held_growth(ref, path, now, before)
        if not grown:
            continue
        if check in listed_now and check not in listed_before:
            print(f"alpha: {path} is a new baseline: {check} is listed in this change.")
            continue
        if _excepted_here(ref, check):
            print(f"alpha: {path} grows, accepted by an Exceptions row.")
            continue
        failed = True
        print(f"alpha: {path} grows against {base}; baselines only shrink:")
        for file, rule, n, b in grown:
            print(f"  {file} {rule}: {n} findings, {b} before")
        print(
            "  Fix the new findings, or, if they're right to keep, add a row to "
            f"the Exceptions table in {_common.CONTRIBUTING} naming `{check}` "
            "and why."
        )
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    checks = {
        "immutable-migrations": immutable_migrations,
        "squawk": squawk,
        "duplication": duplication,
        "baselines": baselines,
    }
    if len(argv) != 2 or argv[1] not in checks:
        print(f"usage: {Path(argv[0]).name} {'|'.join(checks)}")
        return 2
    try:
        return checks[argv[1]]()
    except GitError as err:
        print(err)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
