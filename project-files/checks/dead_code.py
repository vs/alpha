"""The dead-code check: Python functions nothing uses, and code that never runs.

Usage, from the project root: dead_code.py
vulture reads the Python files git lists in the components, tests included, so
code only a test uses counts as used. It also reports names a framework reads
(fields, enum members, handler arguments, `class Meta`), so only the two kinds
that hold in framework code count, and a decorated function, `main` (what a
script entry point calls) and `__x__` names are taken as used. A migration's
functions are called by its tool. Stdlib only.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import consistency

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
import _common

COMMAND = [
    "vulture",
    # No config file: a project's [tool.vulture] could hide findings.
    *("--config", os.devnull),
    *("--ignore-decorators", "@*"),
    *("--ignore-names", "pytest_*,main,__*__"),
    "--",
]
TOOL_TIMEOUT = 300
NO_DEAD_CODE, DEAD_CODE = 0, 3  # vulture's exit codes when it read every file
FINDING = re.compile(
    r"(?P<place>.+?:\d+): (?P<what>(?:"
    r"(?P<function>unused function )"
    r"|(?P<unreachable>unreachable |unsatisfiable |redundant if-condition)"
    r"|unused (?:attribute|class|import|method|property|variable) "
    r").*) \(\d+% confidence\)"
)


class CheckError(Exception):
    """The check has no answer: neither a pass nor a finding."""


def python_files(root: Path, principles: dict[str, Any]) -> list[str]:
    """The components' Python files, without alpha's own and the not-code folders."""
    code: dict[str, list[str]] = {}
    unmatched: dict[str, list[str]] = {}
    for rel in consistency.tracked_files(root):
        comp = _common.component_for(rel, principles)
        if (
            comp is None
            or not rel.endswith(".py")
            or not any(str(g).endswith(".py") for g in comp["source_globs"])
            or rel.startswith(".claude/")
            or _common.not_code(rel, principles)
            or _common.matches(rel, comp["exclude_globs"])
        ):
            continue
        is_code = _common.is_source(rel, comp) or _common.is_test(rel, comp)
        (code if is_code else unmatched).setdefault(comp["name"], []).append(rel)
    for name, files in unmatched.items():
        if name not in code:
            raise CheckError(
                f"alpha: the source_globs and test_globs of {name} match none of its "
                f"{len(files)} Python files ({files[0]} is one), so it can't be "
                "checked for dead code.\n"
                "  Fix the recipe's globs with /alpha:update, then run the check again."
            )
    return [rel for files in code.values() for rel in files]


def vulture(files: list[str]) -> list[str]:
    """The lines vulture prints for the files."""

    def unjudged(why: str) -> CheckError:
        return CheckError(
            f"alpha: vulture couldn't judge the code: {why}\n"
            "  Fix what it names, then run the check again."
        )

    try:
        done = subprocess.run(
            [*COMMAND, *files],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=TOOL_TIMEOUT,
            # Python's warnings on the code would hide the errors on stderr.
            env={**os.environ, "PYTHONWARNINGS": "ignore"},
        )
    except subprocess.TimeoutExpired:
        raise CheckError(
            f"alpha: vulture didn't finish in {TOOL_TIMEOUT} s; run the check again."
        ) from None
    except OSError as err:
        raise unjudged(str(err)) from err
    # A file it can't read is named on stderr only, when others hold dead code.
    if done.returncode not in (NO_DEAD_CODE, DEAD_CODE) or done.stderr.strip():
        output = _common.tail(done.stdout + done.stderr)
        raise unjudged(f"it exited {done.returncode}:\n{output}")
    lines = done.stdout.splitlines()
    if done.returncode == DEAD_CODE and not lines:
        raise unjudged(f"it exited {DEAD_CODE} but named no finding")
    for line in lines:
        if FINDING.fullmatch(line) is None:
            raise unjudged(f"its output has a line this check can't read:\n{line}")
    return lines


def findings(lines: list[str], migrations: list[str]) -> list[str]:
    found: list[str] = []
    for match in filter(None, map(FINDING.fullmatch, lines)):
        if match["function"]:
            rule = "unused-function"
        elif match["unreachable"]:
            rule = "unreachable-code"
        else:
            continue
        place = match["place"]
        if not _common.matches(place.rpartition(":")[0], migrations):
            found.append(f"{place}: dead-code/{rule}: {match['what']}: remove it.")
    return found


def check(root: Path) -> int:
    principles = _common.load_principles(root, fail_code=1)
    if principles is None:
        raise CheckError(
            f"alpha: {_common.PRINCIPLES} is missing, so the dead-code check can't "
            "tell the project's components: run it from the project's root."
        )
    files = python_files(root, principles)
    if not files:
        print("alpha: the components have no Python files; nothing to check")
        return 0
    if shutil.which("vulture") is None:
        print("alpha: vulture is not installed; run: mise install")
        return 1
    found = findings(vulture(files), principles["data"]["migration_paths"])
    if not found:
        return 0
    print("\n".join(found))
    print(
        "  If code only looks dead (a name only a string or a config file holds), add "
        f"a row to the Exceptions table in {_common.CONTRIBUTING} naming the file "
        "and `V103` (a function) or `V201` (unreachable code), and why, then put "
        "`# noqa: V103` or `# noqa: V201` on its line."
    )
    return 1


def main() -> int:
    try:
        return check(Path.cwd())
    except (CheckError, consistency.ConsistencyError) as err:
        print(err)
        return 1


if __name__ == "__main__":
    sys.exit(main())
