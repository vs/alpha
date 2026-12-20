"""Where a project keeps alpha's records, read as they are and written whole."""

import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

from alpha.validate import AnswersError

PROJECT_JSON = ".claude/alpha/project.json"


def read_record(target: Path, rel: str) -> dict[str, Any] | None:
    """`target`'s record at `rel` as it is, for a reader that needs more or
    less than finished answers (an interview under way, the installed record),
    or None when there is none. One that isn't a readable JSON object stops."""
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
    raise AnswersError(
        f"{path} can't be read as the interview answers ({problem}). Restore it "
        f"with git checkout {rel}, or fix it by hand, then retry.",
        str(path),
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
