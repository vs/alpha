"""Where a project keeps alpha's records, how they are read, and how they
are written whole."""

import json
import os
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, cast

from alpha.validate import AnswersError, string, strings

PROJECT_JSON = ".claude/alpha/project.json"
INSTALLED_JSON = ".claude/alpha/installed.json"
ADOPTION_JSON = ".claude/alpha/adoption.json"
# As the hooks' `_common.RESTORE_PRINCIPLES` says it.
RESTORE_PRINCIPLES = (
    "Fix it with an edit, or restore it with git checkout HEAD -- "
    "docs/alpha/principles.toml, which drops uncommitted edits to it and, in a "
    "merge, the other branch's side."
)
_READ_AS = {
    PROJECT_JSON: "the interview answers",
    INSTALLED_JSON: "alpha's install record",
    ADOPTION_JSON: "the compliance plan",
}


@dataclass(frozen=True)
class Installed:
    """What alpha records of its install: the kit that last wrote the files,
    the day it was installed (the licence's year), every component it has
    set up, the rendered paths the folder held before alpha's first sync, and
    the other files it wrote in the components (the duplication check reads
    them; empty in the record of an alpha older than the list)."""

    kit_version: str
    on: date
    components: tuple[str, ...]
    preexisting: tuple[str, ...]
    generated: tuple[str, ...]


def read_record(target: Path, rel: str) -> dict[str, Any] | None:
    """`target`'s record at `rel` as it is, for a reader that needs more or
    less than finished answers (an interview under way), or None when there
    is none. One that isn't a readable JSON object stops."""
    path = target / rel
    try:
        data: object = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:  # ValueError: bad UTF-8 or bad JSON
        problem: object = e
    else:
        if isinstance(data, dict):
            return cast(dict[str, Any], data)
        problem = "it isn't a JSON object"
    raise _unreadable(target, rel, problem)


def _unreadable(target: Path, rel: str, problem: object) -> AnswersError:
    path = target / rel
    return AnswersError(
        f"{path} can't be read as {_READ_AS[rel]} ({problem}). Restore it "
        f"with git checkout {rel}, or fix it by hand, then retry.",
        rel,
    )


def file_to_fix(e: AnswersError) -> str:
    """The file an answers error names, the record it is located at, or else
    the answers, which locate an error at a key."""
    return e.file or (e.where if e.where in _READ_AS else PROJECT_JSON)


def read_installed(target: Path) -> Installed | None:
    """alpha's install record in `target`, or None when alpha isn't installed."""
    data = read_record(target, INSTALLED_JSON)
    if data is None:
        return None
    try:
        return Installed(
            string(data, "kit_version", ""),
            date.fromisoformat(string(data, "on", "")),
            strings(data, "components", ""),
            strings(data, "preexisting", ""),
            strings(data, "generated", "") if "generated" in data else (),
        )
    except (AnswersError, ValueError) as e:  # ValueError: `on` isn't a date
        raise _unreadable(target, INSTALLED_JSON, e) from None


def chained(target: Path) -> bool:
    """Whether the repo's own hook manager runs git's hooks and calls alpha's
    commit-msg check, as the adoption's `git_hooks` answer says."""
    adoption: object = (read_record(target, PROJECT_JSON) or {}).get("adoption")
    return (
        isinstance(adoption, dict)
        and cast(dict[str, Any], adoption).get("git_hooks") == "chain"
    )


def write_installed(target: Path, record: Installed) -> None:
    write_json(
        target / INSTALLED_JSON,
        {
            "kit_version": record.kit_version,
            "on": record.on.isoformat(),
            "components": list(record.components),
            "preexisting": list(record.preexisting),
            "generated": list(record.generated),
        },
    )


def write_json(path: Path, data: Mapping[str, Any]) -> None:
    """Replace `path` with `data` in one step: an interrupted write leaves the
    old file as it was."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        # mkstemp makes the file owner-only; keep the mode the file had, or the
        # one any other new file would get.
        os.chmod(tmp, _mode_for(path))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _mode_for(path: Path) -> int:
    if path.exists():
        return path.stat().st_mode & 0o777
    umask = os.umask(0)
    os.umask(umask)
    return 0o666 & ~umask
