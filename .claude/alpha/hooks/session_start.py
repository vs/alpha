from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
import _common

HOOKS_PATH = ".claude/alpha/githooks"


def git_out(root: Path, *args: str) -> str | None:
    try:
        proc = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, check=False
        )
    except OSError:
        return None
    return proc.stdout.strip() if proc.returncode == 0 else None


def principles_problem(path: Path) -> str | None:
    import tomllib  # noqa: PLC0415 - absent on 3.9; main() has returned by then

    try:
        with path.open("rb") as f:
            tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        return (
            f"docs/alpha/principles.toml is not valid TOML: {e}. Fix the file (it is "
            "the single source of truth for alpha's checks), or restore it with "
            '"git checkout docs/alpha/principles.toml".'
        )
    except OSError as e:
        return f"docs/alpha/principles.toml is unreadable: {e}. Check its permissions."
    return None


def old_python_warning(problem: str) -> None:
    """Tell the user and Claude that the hooks are off; must run on Python 3.9."""
    text = (
        f"alpha: the project's hooks are off. {problem} Until then git refuses "
        "commits and nothing checks protected files or work before stopping; "
        "restart the session once python3 is 3.11+."
    )
    print(
        json.dumps(
            {
                "systemMessage": text,
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": text,
                },
            }
        )
    )


CHAINED = 'sh .claude/alpha/githooks/commit-msg "$1"'


def _lenient_principles(root: Path) -> dict[str, Any]:
    """The principles file, or {} when it doesn't load: principles_problem
    reports that, and this check must not stop the hook first."""
    import tomllib  # noqa: PLC0415 - absent on 3.9; the version check has passed

    try:
        with (root / _common.PRINCIPLES).open("rb") as f:
            return tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def runs_alphas_hooks(root: Path) -> bool:
    """Whether core.hooksPath names alpha's hooks folder: this checkout's, or
    the main checkout's, which Claude Code's worktrees name by absolute path."""
    value = git_out(root, "config", "core.hooksPath")
    if not value:
        return False
    common = git_out(root, "rev-parse", "--git-common-dir") or ".git"
    checkouts = {root, (root / common).resolve().parent}
    configured = (root / Path(value).expanduser()).resolve()
    return any(configured == (c / HOOKS_PATH).resolve() for c in checkouts)


def hook_problem(root: Path, principles: dict[str, Any]) -> str | None:
    """Whether alpha's commit check runs: through core.hooksPath, or, when the
    project's own hook manager is in charge, from its commit-msg hook."""
    if principles.get("git", {}).get("hooks") != "chain":
        if runs_alphas_hooks(root):
            return None
        return f"commit hook not active. Run: git config core.hooksPath {HOOKS_PATH}"
    hooks = Path(git_out(root, "rev-parse", "--git-path", "hooks") or ".git/hooks")
    hook = (hooks if hooks.is_absolute() else root / hooks) / "commit-msg"
    # Git's own hook file, then the hook manager's (husky's .husky/commit-msg,
    # .pre-commit-config.yaml, lefthook.yml), whose launcher git runs.
    managers = [root / str(f) for f in principles.get("git", {}).get("hook_files", [])]
    for path in [hook, *managers]:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if f"{HOOKS_PATH}/commit-msg" in text:
            return None
    return (
        f"commit check not chained: the commit-msg hook git runs ({hook}) doesn't "
        f"call alpha's. Add this line to your hook manager's commit-msg hook: {CHAINED}"
    )


def main() -> None:
    inp = _common.read_input()
    root = _common.project_root(inp)
    principles = root / "docs" / "alpha" / "principles.toml"
    if not principles.is_file():
        sys.exit(0)
    problem = _common.python_problem()
    if problem:
        old_python_warning(problem)
        sys.exit(0)
    warnings: list[str] = []
    if (root / HOOKS_PATH / "commit-msg").is_file():
        problem = hook_problem(root, _lenient_principles(root))
        if problem:
            warnings.append(problem)
    problem = principles_problem(principles)
    if problem:
        warnings.append(problem)
    session = _common.session_of(inp)
    if inp.get("source") == "startup":
        _common.prune_state(root)
    if inp.get("source") == "startup" or _common.read_baseline(root, session) is None:
        head = git_out(root, "rev-parse", "--verify", "-q", "HEAD")
        if head:
            _common.write_baseline(root, head, session)
            _common.session_state(root, "session-start", session).write_text(
                head + "\n"
            )
        _common.session_state(root, "stop-blocks", session).write_text(
            json.dumps({"count": 0})
        )
    parts: list[str] = []
    if problem is None:
        loaded = _common.load_principles(root)
        if loaded is not None:
            parts.append(_common.context_text(root, loaded))
    if warnings:
        parts.append("alpha: " + " ".join(warnings))
    if parts:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "SessionStart",
                        "additionalContext": "\n\n".join(parts),
                    }
                }
            )
        )
    sys.exit(0)


if __name__ == "__main__":
    main()
