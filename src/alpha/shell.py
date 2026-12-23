"""Running a tool's command under a time limit."""

import contextlib
import io
import os
import signal
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

GIT_TIMEOUT = 120.0  # seconds: a git command (and its hooks) that runs longer is stuck
KILLED_WAIT = 5.0  # seconds: what a killed command's output may still take


class GitError(Exception):
    """git couldn't start, or ran longer than GIT_TIMEOUT."""


def git(
    target: Path,
    *args: str,
    stdin: str | None = None,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """git `args` in `target`, under GIT_TIMEOUT, with paths in its output
    left unquoted and no signature checks mixed into log or show output.
    stderr, where the repo's hooks and filters print too, reads with
    replacement characters; stdout, which may be a file's text, must be UTF-8."""
    try:
        done = subprocess.run(
            [
                "git",
                "-c",
                "core.quotepath=false",
                "-c",
                "log.showSignature=false",
                *args,
            ],
            cwd=target,
            input=None if stdin is None else stdin.encode(),
            capture_output=True,
            timeout=GIT_TIMEOUT,
            env={**os.environ, **env} if env else None,
        )
    except OSError as e:
        raise GitError(f"Cannot run git ({e}). Install git, then retry.") from e
    except subprocess.TimeoutExpired:
        raise GitError(
            f"git {args[0]} took longer than {GIT_TIMEOUT:g}s in {target}, so alpha "
            "stopped it. Run it yourself to see what it waits for, then retry."
        ) from None
    return subprocess.CompletedProcess(
        done.args,
        done.returncode,
        io.TextIOWrapper(io.BytesIO(done.stdout), encoding="utf-8").read(),
        done.stderr.decode(errors="replace"),
    )


def literal(path: str) -> str:
    """The git pathspec of `path` alone, whatever pattern characters it holds."""
    return f":(literal){path}"


def git_output(target: Path, *args: str) -> str | None:
    """git's stripped output, or None when it fails or can't run."""
    try:
        done = git(target, *args)
    except GitError:
        return None
    return done.stdout.strip() if done.returncode == 0 else None


@dataclass(frozen=True)
class Ran:
    code: int
    out: str
    err: str  # "" when stderr was merged into out


def run_command(
    command: str | Sequence[str],
    cwd: Path,
    timeout: float,
    *,
    merge: bool = True,
    env: Mapping[str, str] | None = None,
) -> Ran | None:
    """Run `command` (a shell line, or an argv list) with no stdin, so a prompt
    fails instead of waiting. After `timeout` seconds its whole process group
    is killed and the result is None. Output that isn't text in the locale's
    encoding reads with replacement characters. Raises OSError when it can't
    start."""
    proc = subprocess.Popen(
        command,
        shell=isinstance(command, str),
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT if merge else subprocess.PIPE,
        text=True,
        errors="replace",
        start_new_session=True,
    )
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        # macOS refuses the kill when the command has ended.
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, signal.SIGKILL)
        # A child in a session of its own outlives the kill, its output open.
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.communicate(timeout=KILLED_WAIT)
        return None
    return Ran(proc.returncode, out, err or "")
