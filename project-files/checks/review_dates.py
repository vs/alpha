"""Fail when a scanner ignore has no review date or its date passed.

Usage, from the repo root: review_dates.py [--today YYYY-MM-DD]
Stdlib only. Reads every osv-scanner.toml git would track (osv-scanner loads
the one next to each lockfile) and .betterleaksignore; a missing file passes.
Prints one `file:line: problem. fix` per problem and exits 1; exits 2 when git
can't list the files.
"""

import argparse
import os
import re
import sys
import tomllib
from datetime import date, datetime
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
import _common

OSV = "osv-scanner.toml"
BETTERLEAKS = ".betterleaksignore"
# Betterleaks stops honoring an entry that has a trailing comment, so the
# reason and date go on the line above it.
BL_FORM = "# <reason, 2+ words> (review YYYY-MM-DD)"
REVIEW = re.compile(r"^#\s*(?P<reason>.*?)\s*\(review (?P<date>[^)]*)\)\s*$")
HEADER = re.compile(r"^\s*\[\[\s*(\"IgnoredVulns\"|IgnoredVulns)\s*\]\]\s*(#.*)?$")
ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
# Outside a git repository, the walk skips these folders, which hold other
# projects' files.
SKIP_DIRS = frozenset({".git", "node_modules", ".venv", "target", "__pycache__"})
# When a `.git` file links to a repository that is gone, git instead says "not a
# git repository: <path>".
NO_REPOSITORY = "not a git repository (or any "


def parse_date(text: str) -> date | None:
    """A real date written exactly as YYYY-MM-DD, else None."""
    if not ISO.fullmatch(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def date_problem(text: str, today: date) -> str | None:
    d = parse_date(text)
    if d is None:
        return f"{text!r} is not a real date (write YYYY-MM-DD)"
    if d < today:
        return f"review date passed ({d.isoformat()})"
    return None


def read_utf8(path: Path) -> str | None:
    """File text, or None after printing a not-UTF-8 problem."""
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        print(f"{path}: not valid UTF-8. Fix: save it as UTF-8")
        return None


def words(reason: str) -> int:
    return len(reason.split())


def osv_files() -> list[str]:
    """Every osv-scanner.toml git tracks or would track, as sorted relpaths."""
    root = Path.cwd()
    limit = _common.GIT_READ_TIMEOUT
    listing = ("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    done = _common.run_git(root, *listing, limit=limit, env={"LC_ALL": "C"})
    if done is not None and done.returncode == 0:
        listed = done.stdout.split("\0")
    elif done is not None and NO_REPOSITORY in done.stderr:
        listed: list[str] = []
        for folder, dirs, files in os.walk("."):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            listed += [os.path.join(folder, f) for f in files]
    else:
        print(
            f"review_dates: git ls-files failed: {_common.git_error(done, limit)}. "
            f"{_common.git_advice(root, 'ls-files')}",
            file=sys.stderr,
        )
        sys.exit(2)
    found = {
        Path(rel).as_posix().removeprefix("./")
        for rel in listed
        if rel and Path(rel).name == OSV and Path(rel).is_file()
    }
    return sorted(found)


def _toml_problems(rel: str, text: str, error: tomllib.TOMLDecodeError) -> list[str]:
    """Why the file doesn't parse: each effectiveUntil that is no real date,
    else what the parser says."""
    found: list[str] = []
    for n, line in enumerate(text.splitlines(), 1):
        m = re.match(r"\s*effectiveUntil\s*=\s*(\d{4}-\d+-\d+)", line)
        if m and parse_date(m.group(1)) is None:
            found.append(
                f"{rel}:{n}: effectiveUntil is not a real date; write "
                "YYYY-MM-DD. Fix: set a real date, for example "
                "effectiveUntil = 2026-12-31, or remove the [[IgnoredVulns]] "
                "entry"
            )
    if found:
        return found
    at = re.search(r"line (\d+)", str(error))
    if at:
        loc = f"{rel}:{at.group(1)}"
    elif "end of document" in str(error):
        loc = f"{rel}:{max(len(text.splitlines()), 1)}"
    else:
        loc = rel
    return [
        f"{loc}: not valid TOML ({error}). Fix: correct the syntax, or remove "
        "the scanner ignore"
    ]


def _entry_problems(where: str, entry: dict[str, Any], today: date) -> list[str]:
    """What an [[IgnoredVulns]] entry lacks: a review date to come, a reason."""
    problems: list[str] = []
    vid = entry.get("id", "?")
    fix = (
        "Fix: set effectiveUntil to a new real date and a reason of at "
        "least two words, or remove the scanner ignore"
    )
    until: Any = entry.get("effectiveUntil")
    if until is None:
        problems.append(f"{where}: {vid} has no effectiveUntil. {fix}")
    else:
        if isinstance(until, datetime):
            until_text = until.date().isoformat()
        elif isinstance(until, date):
            until_text = until.isoformat()
        else:
            until_text = str(until)
        bad = date_problem(until_text, today)
        if bad:
            problems.append(f"{where}: {vid} effectiveUntil: {bad}. {fix}")
    reason: Any = entry.get("reason")
    if not isinstance(reason, str) or words(reason) < 2:
        problems.append(f"{where}: {vid} needs a reason of at least two words. {fix}")
    return problems


def check_osv(rel: str, today: date) -> list[str]:
    path = Path(rel)
    if not path.is_file():
        return []
    text = read_utf8(path)
    if text is None:
        return [f"{rel}: unreadable"]
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        return _toml_problems(rel, text, e)
    headers = [n for n, line in enumerate(text.splitlines(), 1) if HEADER.match(line)]
    raw_entries: Any = data.get("IgnoredVulns", [])
    if not isinstance(raw_entries, list):
        return [
            f"{rel}: IgnoredVulns must be an array of tables. Fix: write each "
            "scanner ignore as [[IgnoredVulns]], or remove it"
        ]
    entries = cast(list[Any], raw_entries)
    aligned = len(headers) == len(entries)
    problems: list[str] = []
    for i, raw in enumerate(entries):
        entry = cast(dict[str, Any], raw) if isinstance(raw, dict) else {}
        where = f"{rel}:{headers[i]}" if aligned else f"{rel}: entry {i + 1}"
        problems += _entry_problems(where, entry, today)
    return problems


def check_betterleaks(today: date) -> list[str]:
    path = Path(BETTERLEAKS)
    if not path.is_file():
        return []
    text = read_utf8(path)
    if text is None:
        return [f"{BETTERLEAKS}: unreadable"]
    lines = text.splitlines()
    problems: list[str] = []
    for n, line in enumerate(lines, 1):
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        where = f"{BETTERLEAKS}:{n}"
        fix = (
            f"Fix: put `{BL_FORM}` on the line above the entry, or remove "
            "the scanner ignore"
        )
        if re.search(r"[ \t]#", entry):
            problems.append(
                f"{where}: a trailing comment stops betterleaks honoring "
                f"the entry. Move the reason and date to the line above. {fix}"
            )
            continue
        above = lines[n - 2].strip() if n >= 2 else ""
        m = REVIEW.match(above)
        if m is None:
            problems.append(
                f"{where}: {entry} has no review comment on the line above. {fix}"
            )
            continue
        bad = date_problem(m.group("date"), today)
        if bad:
            problems.append(f"{where}: {bad}. {fix}")
        if words(m.group("reason")) < 2:
            problems.append(f"{where}: the reason needs at least two words. {fix}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--today", default=None, help="YYYY-MM-DD (default: today)")
    args = parser.parse_args()
    today = date.today()
    if args.today:
        parsed = parse_date(args.today)
        if parsed is None:
            print(
                f"--today {args.today!r} is not a real date (write YYYY-MM-DD)",
                file=sys.stderr,
            )
            return 1
        today = parsed
    problems = [p for rel in osv_files() for p in check_osv(rel, today)]
    problems += check_betterleaks(today)
    for p in problems:
        print(p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
