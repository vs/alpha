"""Where a project keeps alpha's answers, read as they are."""

import json
from pathlib import Path
from typing import Any, cast

from alpha.validate import AnswersError

PROJECT_JSON = ".claude/alpha/project.json"
UPGRADE_SECTION = "Upgrading a project an alpha before 1.0 set up"
OLD_KIT_STEPS = (
    f"the by-hand steps in alpha's docs/specification.md ({UPGRADE_SECTION})"
)


def read_project_json(target: Path) -> dict[str, Any] | None:
    """`target`'s project.json as it is, for a reader that needs more or less
    than finished answers (an interview under way, the installed record), or
    None when there is none. One that isn't a readable JSON object stops."""
    path = target / PROJECT_JSON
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
        f"with git checkout {PROJECT_JSON}, or fix it by hand, then retry.",
        str(path),
    )
