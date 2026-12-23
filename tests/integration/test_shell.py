import contextlib
import os
import signal
import sys
import time
from pathlib import Path

import pytest

from alpha.shell import run_command


@pytest.mark.parametrize("then", ["", "; import time; time.sleep(30)"])
def test_a_command_past_its_limit_isnt_waited_for_through_its_daemon(
    tmp_path: Path, then: str
):
    """The kill misses a child in a session of its own, which keeps stdout,
    whether the command itself ended or not."""
    start = (
        "import subprocess; print(subprocess.Popen(['sleep', '30'], "
        "start_new_session=True).pid, file=open('pid', 'w'))"
    )
    started = time.monotonic()
    try:
        ran = run_command([sys.executable, "-c", start + then], tmp_path, 1.5)
    finally:
        waited = time.monotonic() - started
        with contextlib.suppress(ProcessLookupError):  # it ended while we waited
            os.kill(int((tmp_path / "pid").read_text()), signal.SIGKILL)
    assert ran is None
    assert waited < 15
