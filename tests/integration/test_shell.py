import contextlib
import os
import signal
import time
from pathlib import Path

import pytest

from alpha.shell import run_command

# `set -m` gives each background job a process group of its own.
DAEMON = "set -m; sleep 30 & echo $! > pid"


def _ended(pid: int, within: float) -> bool:
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.02)
    return False


def test_a_command_past_its_limit_is_killed_with_its_child(tmp_path: Path):
    command = "sleep 30 & echo $$ $! > pids; wait"
    assert run_command(command, tmp_path, 1.5) is None
    pids = [int(pid) for pid in (tmp_path / "pids").read_text().split()]
    alive = [pid for pid in pids if not _ended(pid, 5)]
    for pid in alive:
        os.kill(pid, signal.SIGKILL)
    assert len(pids) == 2 and not alive


@pytest.mark.parametrize("then", ["", "; sleep 30"])
def test_a_command_past_its_limit_isnt_waited_for_through_its_daemon(
    tmp_path: Path, then: str
):
    """The kill misses a child in a process group of its own, which keeps
    stdout, whether the command itself ended or not."""
    started = time.monotonic()
    try:
        ran = run_command(["bash", "-c", DAEMON + then], tmp_path, 1.5)
    finally:
        waited = time.monotonic() - started
        with contextlib.suppress(ProcessLookupError):  # it ended while we waited
            os.kill(int((tmp_path / "pid").read_text()), signal.SIGKILL)
    assert ran is None
    assert waited < 15
