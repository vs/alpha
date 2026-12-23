"""Run a baselined check: fail on findings the baseline doesn't hold.

Usage, from anywhere in the project: ratchet.py <check-id> [--file <path>]
[--capture]. The check's command and how its findings read come from its
[[baselines]] entry in docs/alpha/principles.toml; the counts per file and rule
live in .claude/alpha/baselines/<check-id>.json.

Exit 0: no new findings (fewer ones tighten the baseline, except in CI).
Exit 1: new findings, or (in CI) a baseline that could shrink.
Exit 2: the check can't be judged (no entry, no baseline, unreadable output).

Stdlib only. Parses on Python 3.9, like the hooks it runs from.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any, NoReturn, cast

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
import _common

BASELINES = ".claude/alpha/baselines"
TAIL_LINES = 40
GIT_TIMEOUT = 60
SHOWN = 20
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
NONE = "-"
# The checks whose findings name a rule their tool can turn on. The others name
# a test, a word or a URL, so a name they lack is a new finding, never a new rule.
RULE_CHECKS = frozenset(
    {
        "lint",
        "typecheck",
        "structure",
        "actions",
        "agent-config",
        "consistency",
        "dead-code",
        "markdown",
    }
)

Counts = dict[str, dict[str, int]]
Finding = tuple[str, str, str]  # file, rule, the output it came from


class Unreadable(Exception):
    pass


def baseline_path(root: Path, check: str) -> Path:
    return root / BASELINES / (check.replace(":", ".") + ".json")


def normalize_file(raw: str | None, root: Path, cwd: Path) -> str:
    """A finding's file, relative to the project root."""
    if not raw or not raw.strip():
        return NONE
    path = raw.strip()
    if path.startswith("file://"):
        path = path[len("file://") :]
    full = Path(path) if os.path.isabs(path) else cwd / path
    full = Path(os.path.normpath(str(full)))
    for base in _roots(root):
        try:
            return full.relative_to(base).as_posix()
        except ValueError:
            continue
    return path


def _roots(root: Path) -> list[Path]:
    """The root as given and resolved: on macOS /tmp is /private/tmp, and a
    tool may print either."""
    seen: list[Path] = []
    for base in (root, root.resolve()):
        if base not in seen:
            seen.append(base)
    return seen


def normalize_rule(raw: str | None, root: Path) -> str:
    """A finding's rule, without the machine's root path in it (a broken link's
    URL names the absolute file), so CI and laptops count the same rule."""
    if raw is None or not str(raw).strip():
        return NONE
    rule = str(raw).strip()
    for base in _roots(root):
        rule = rule.replace(f"{base.as_posix()}/", "")
    return rule


def parse_lines(output: str, pattern: str, root: Path, cwd: Path) -> list[Finding]:
    compiled = re.compile(pattern)
    found: list[Finding] = []
    for line in _ANSI.sub("", output).splitlines():
        match = compiled.search(line)
        if match is None:
            continue
        found.append(
            (
                normalize_file(match.group("file"), root, cwd),
                normalize_rule(match.group("rule"), root),
                line.strip(),
            )
        )
    return found


def _walk(
    node: object, steps: list[str], keys: list[str]
) -> Iterator[tuple[object, list[str]]]:
    if not steps:
        yield node, keys
        return
    step, rest = steps[0], steps[1:]
    if step == "*":
        if isinstance(node, list):
            for i, item in enumerate(cast("list[object]", node)):
                yield from _walk(item, rest, [*keys, str(i)])
        elif isinstance(node, dict):
            for key, item in cast("dict[str, object]", node).items():
                yield from _walk(item, rest, [*keys, key])
    elif isinstance(node, dict) and step in node:
        yield from _walk(cast("dict[str, object]", node)[step], rest, keys)


def _field(item: object, path: str, keys: list[str]) -> str | None:
    if not path:
        return None
    if path.startswith("@"):
        return keys[int(path[1:])]
    for value, _ in _walk(item, path.split("."), []):
        if isinstance(value, (str, int)) and not isinstance(value, bool):
            return str(value)
    return None


def parse_json(
    stdout: str, spec: dict[str, Any], root: Path, cwd: Path
) -> list[Finding]:
    try:
        data: object = json.loads(stdout)
    except ValueError as e:
        raise Unreadable(f"its output isn't JSON ({e})") from None
    where = cast("dict[str, str]", spec.get("where", {}))
    found: list[Finding] = []
    for item, keys in _walk(data, str(spec["items"]).split("."), []):
        if any(_field(item, k, keys) != v for k, v in where.items()):
            continue
        found.append(
            (
                normalize_file(_field(item, str(spec["file"]), keys), root, cwd),
                normalize_rule(_field(item, str(spec.get("rule", "")), keys), root),
                json.dumps(item, ensure_ascii=False)[:200],
            )
        )
    return found


def parse(
    entry: dict[str, Any], stdout: str, stderr: str, root: Path, cwd: Path
) -> list[Finding]:
    """The findings in a check's output: JSON from stdout alone, lines from both."""
    spec = entry.get("json")
    if isinstance(spec, dict):
        return parse_json(stdout, cast("dict[str, Any]", spec), root, cwd)
    return parse_lines(stdout + "\n" + stderr, str(entry["pattern"]), root, cwd)


def count(findings: list[Finding]) -> Counts:
    counts: Counts = {}
    for file, rule, _ in findings:
        per = counts.setdefault(file, {})
        per[rule] = per.get(rule, 0) + 1
    return counts


def compare(
    now: Counts, before: Counts, only_file: str | None = None
) -> tuple[list[tuple[str, str, int, int]], list[tuple[str, str, int, int]]]:
    """(grown, shrunk), each as (file, rule, now, baseline)."""
    grown: list[tuple[str, str, int, int]] = []
    shrunk: list[tuple[str, str, int, int]] = []
    files = set(now) | set(before)
    if only_file is not None:
        files &= {only_file}
    for file in sorted(files):
        rules = set(now.get(file, {})) | set(before.get(file, {}))
        for rule in sorted(rules):
            n = now.get(file, {}).get(rule, 0)
            b = before.get(file, {}).get(rule, 0)
            if n > b:
                grown.append((file, rule, n, b))
            elif n < b:
                shrunk.append((file, rule, n, b))
    return grown, shrunk


def _kit_version(record: str) -> str | None:
    """The kit version in an install record's text; None when it names none."""
    try:
        data: object = json.loads(record)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    version = cast("dict[str, object]", data).get("kit_version")
    return version if isinstance(version, str) else None


def kit_updated(root: Path, started: str) -> bool:
    """Whether the project's kit version differs from the one in `started`, the
    install record where the change started; False when either can't be told."""
    try:
        now = _kit_version((root / _common.INSTALL_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    before = _kit_version(started)
    return None not in (now, before) and now != before


def held_growth(
    check: str,
    grown: list[tuple[str, str, int, int]],
    updated: bool,
    *baselines: Counts,
) -> list[tuple[str, str, int, int]]:
    """The grown entries that need an Exceptions row: all, but in a change that
    has `updated` the kit those of a tool's rule that none of the `baselines`
    holds, which the update turned on."""
    if not updated or check.split(":")[0] not in RULE_CHECKS:
        return grown
    held = {rule for counts in baselines for per in counts.values() for rule in per}
    return [entry for entry in grown if entry[1] in held | {NONE}]


def _git(root: Path, *args: str) -> str | None:
    """git's output, or None when it fails or can't run."""
    try:
        done = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=GIT_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def branch_point(root: Path) -> str | None:
    """Where HEAD left the default branch (origin's, else main or master)."""
    for ref in ("origin/HEAD", "main", "master"):
        point = _git(root, "merge-base", ref, "HEAD")
        if point is not None:
            return point.strip()
    return None


def _capture_hint(
    root: Path, check: str, grown: list[tuple[str, str, int, int]], before: Counts
) -> list[str]:
    """How to capture the findings, when a kit update may have turned on every
    rule they name."""
    point = branch_point(root)
    started = point and _git(root, "show", f"{point}:{_common.INSTALL_RECORD}")
    if held_growth(check, grown, kit_updated(root, started or ""), before):
        return []
    rules = ", ".join(sorted({entry[1] for entry in grown}))
    return [
        f"This change updates alpha. If that turned on {rules}, alpha baseline "
        f"capture <project> --check {check} takes these findings without a row. First "
        "fix the findings of any rule it didn't turn on."
    ]


def tightened(now: Counts, before: Counts, only_file: str | None = None) -> Counts:
    """The baseline lowered to `now`, never raised; only `only_file` when given."""
    out: Counts = {}
    for file, rules in before.items():
        if only_file is not None and file != only_file:
            out[file] = dict(rules)
            continue
        kept = {r: min(n, now.get(file, {}).get(r, 0)) for r, n in rules.items()}
        kept = {r: n for r, n in kept.items() if n > 0}
        if kept:
            out[file] = kept
    return out


def read_baseline(path: Path) -> Counts:
    return parse_baseline(path.read_text(encoding="utf-8"))


def parse_baseline(text: str) -> Counts:
    """A baseline file's counts; ValueError names what's wrong."""
    data: object = json.loads(text)
    raw = (
        cast("dict[str, object]", data).get("counts")
        if isinstance(data, dict)
        else None
    )
    if not isinstance(raw, dict):
        raise ValueError("it has no `counts` object")
    counts: Counts = {}
    for file, rules in cast("dict[str, object]", raw).items():
        if not isinstance(rules, dict):
            raise ValueError(f"counts[{file!r}] isn't an object")
        counts[file] = {}
        for rule, n in cast("dict[str, object]", rules).items():
            if not isinstance(n, int) or isinstance(n, bool) or n < 1:
                raise ValueError(
                    f"counts[{file!r}][{rule!r}] isn't a positive whole number"
                )
            counts[file][rule] = n
    return counts


def write_baseline(path: Path, check: str, counts: Counts) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"check": check, "counts": counts}, indent=2, sort_keys=True)
    path.write_text(text + "\n", encoding="utf-8")


def project_root(here: Path) -> Path | None:
    """The checkout holding `here`; before `git init` (a fresh skeleton's
    bootstrap), the nearest folder with docs/alpha/principles.toml."""
    found = _common.checkout_of(here)
    if found is not None:
        return found
    for folder in (here, *here.parents):
        if (folder / _common.PRINCIPLES).is_file():
            return folder
    return None


NOT_FOUND = 127  # the shell's exit code for a command it can't find


def _setup_hint(principles: dict[str, Any], folder: str) -> str:
    for entry in cast("list[object]", principles.get("components", [])):
        if not isinstance(entry, dict):
            continue
        comp = cast("dict[str, Any]", entry)
        if comp.get("path") == folder:
            setup = cast("dict[str, Any]", comp.get("commands", {})).get("setup")
            if setup:
                return f"Run the component's setup first: {setup}"
    return "Install it, or run the component's setup command first."


def _frozen() -> bool:
    return os.environ.get("CI", "").lower() not in ("", "0", "false")


def _tail(text: str) -> str:
    return "\n".join(text.strip().splitlines()[-TAIL_LINES:])


def _entry(principles: dict[str, Any], check: str) -> dict[str, Any] | None:
    for entry in principles.get("baselines", []):
        if not isinstance(entry, dict):
            continue
        found = cast("dict[str, Any]", entry)
        if found.get("id") == check:
            return found
    return None


def _fail(code: int, message: str) -> NoReturn:
    print(message, file=sys.stderr)
    sys.exit(code)


USAGE = "Usage: ratchet.py <check-id> [--file <path> | --coverage] [--capture]"


def _usage() -> tuple[str, str | None, bool, bool]:
    args = sys.argv[1:]
    capture = "--capture" in args
    coverage = "--coverage" in args
    args = [a for a in args if a not in ("--capture", "--coverage")]
    file: str | None = None
    if "--file" in args:
        i = args.index("--file")
        if i + 1 >= len(args):
            _fail(2, f"ratchet.py: --file needs a path. {USAGE}")
        file = args[i + 1]
        del args[i : i + 2]
    if len(args) != 1 or (coverage and file is not None):
        _fail(2, USAGE)
    return args[0], file, capture, coverage


def _unjudged(command: str, done: subprocess.CompletedProcess[str], why: str) -> str:
    return (
        f'"{command}" {why}, so the check can\'t be judged. Last lines:\n'
        f"{_tail(done.stdout + done.stderr)}"
    )


def _cwd_of(root: Path, entry: dict[str, Any]) -> Path:
    """The folder the check runs in."""
    folder = str(entry.get("dir", "."))
    return root if folder in ("", ".") else root / folder


def _command_for(entry: dict[str, Any], file: str | None, coverage: bool) -> str:
    """The command that runs the check: whole, with coverage or on one file."""
    check = entry["id"]
    command = str(entry["command"])
    if coverage:
        # CI runs the tests with coverage on a pull request instead of plain.
        command = str(entry.get("coverage_command", ""))
        if not command:
            _fail(
                2,
                f"ratchet.py: {check} has no coverage_command. Run it without "
                "--coverage.",
            )
    if file is not None:
        template = str(entry.get("file_command", ""))
        if not template:
            _fail(
                2,
                f"ratchet.py: {check} has no file_command, so it can't check one "
                "file. Run it without --file.",
            )
        command = template.replace("{file}", shlex.quote(file))
    return command


def _baseline_of(root: Path, check: str) -> Counts:
    """The check's baseline. Exits 2 when it is missing or can't be read."""
    path = baseline_path(root, check)
    rel = path.relative_to(root).as_posix()
    if not path.is_file():
        _fail(
            2,
            f"No baseline for {check} ({rel} is missing). Capture it with: "
            f"alpha baseline capture {root} --check {check}",
        )
    try:
        return read_baseline(path)
    except (OSError, ValueError) as e:
        _fail(2, f"{rel} can't be read ({e}). Restore it: git checkout {rel}")


def _run_findings(
    command: str, entry: dict[str, Any], root: Path, principles: dict[str, Any]
) -> list[Finding]:
    """The findings the command prints. Exits 2 when it didn't run, or when
    what it printed can't be read."""
    cwd = _cwd_of(root, entry)
    # No time limit here: whoever runs the ratchet (a hook, CI or alpha's CLI)
    # bounds it, and stops its whole process group.
    done = subprocess.run(
        command,
        shell=True,
        cwd=cwd,
        capture_output=True,
        text=True,
        errors="replace",
    )
    try:
        findings = parse(entry, done.stdout, done.stderr, root, cwd)
    except Unreadable as e:
        _fail(2, _unjudged(command, done, f"printed output that can't be read ({e})"))
    if done.returncode == NOT_FOUND and not findings:
        _fail(
            2,
            f"\"{command}\" couldn't run: {_common.first_word(command)} isn't "
            f"installed (exit {NOT_FOUND}). "
            f"{_setup_hint(principles, str(entry.get('dir', '.')))}",
        )
    if done.returncode != 0 and not findings:
        _fail(
            2,
            _unjudged(
                command,
                done,
                f"failed (exit {done.returncode}) and none of its output reads as "
                "a finding",
            )
            + f"\nFix what it reports in {cwd}. If its output format changed, "
            f"update the {entry['id']} pattern in the recipe or registry.",
        )
    return findings


def _judge(
    root: Path,
    check: str,
    findings: list[Finding],
    before: Counts,
    only_file: str | None,
) -> None:
    """Exits 1 on findings the baseline `before` doesn't hold; writes it lower
    when some are fixed, or in CI exits 1."""
    path = baseline_path(root, check)
    rel = path.relative_to(root).as_posix()
    now = count(findings)
    grown, shrunk = compare(now, before, only_file)
    if grown:
        lines = [f"{check}: new findings the baseline ({rel}) doesn't hold:"]
        for file, rule, n, b in grown:
            lines.append(f"  {file} {rule}: {n} now, {b} in the baseline")
            shown = [text for f, r, text in findings if f == file and r == rule]
            lines += [f"    {text}" for text in shown[:SHOWN]]
        lines.append(
            "Fix the new ones (the baselined ones may stay). If a finding is "
            "wrong, add a row to CONTRIBUTING.md's Exceptions table naming the "
            f"files, `{check}` and why, then run alpha baseline capture <project> "
            f"--check {check}."
        )
        lines += _capture_hint(root, check, grown, before)
        _fail(1, "\n".join(lines))
    if not shrunk:
        return
    if _frozen():
        _fail(
            1,
            f"{check}: {len(shrunk)} baselined findings are fixed, but {rel} still "
            "holds them. Run alpha baseline tighten <project> (or this check "
            f"outside CI) and commit {rel}.",
        )
    write_baseline(path, check, tightened(now, before, only_file))
    print(f"{check}: {len(shrunk)} baselined findings are fixed. Commit {rel}.")


def main() -> None:
    _common.check_python(2)  # a check that can't run must fail, not skip
    check, file_arg, capture, coverage = _usage()
    root = project_root(Path.cwd().resolve())
    if root is None:
        _fail(
            2,
            f"ratchet.py: {Path.cwd()} isn't in an alpha project (no "
            "docs/alpha/principles.toml here or above). Run it inside the project.",
        )
    principles = _common.load_principles(root, fail_code=2) or {}
    entry = _entry(principles, check)
    if entry is None:
        ids = [str(e.get("id")) for e in principles.get("baselines", [])]
        _fail(
            2,
            f"ratchet.py: {check!r} isn't a baselined check in "
            f"docs/alpha/principles.toml (baselined: {', '.join(ids) or 'none'}). "
            "Use one of those ids.",
        )
    command = _command_for(entry, file_arg, coverage)
    only_file: str | None = None
    if file_arg is not None:
        only_file = normalize_file(file_arg, root, _cwd_of(root, entry))
    if capture and only_file is not None:
        _fail(2, "ratchet.py: --capture records the whole check; drop --file.")
    before: Counts = {} if capture else _baseline_of(root, check)
    findings = _run_findings(command, entry, root, principles)
    if only_file is not None:
        findings = [f for f in findings if f[0] == only_file]
    if capture:
        path = baseline_path(root, check)
        now = count(findings)
        write_baseline(path, check, now)
        total = sum(n for rules in now.values() for n in rules.values())
        rel = path.relative_to(root).as_posix()
        print(f"{check}: captured {total} findings in {len(now)} files into {rel}")
        return
    _judge(root, check, findings, before, only_file)


if __name__ == "__main__":
    main()
