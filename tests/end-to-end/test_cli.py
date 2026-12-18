import json
import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path

from helpers import generated_repo, git, uv_python

from alpha import pyguard

ROOT = Path(__file__).resolve().parents[2]
SHIM = ROOT / "bin" / "alpha"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SHIM), *args], capture_output=True, text=True
    )


def test_version_via_shim():
    out = run("version")
    assert out.returncode == 0
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert out.stdout.strip() == plugin["version"] == project["version"]


def test_unknown_command_explains_usage():
    out = run("nope")
    assert out.returncode == 2
    assert "usage" in out.stderr.lower()


def test_every_module_imports_and_the_cli_runs_on_python_3_11():
    # The dev venv may run a newer Python whose lazy annotations hide names
    # used only under TYPE_CHECKING; users run alpha on 3.11 too.
    python = uv_python(".".join(str(n) for n in pyguard.MIN_PYTHON))
    load_all = (
        "import importlib, pkgutil, alpha; "
        "[importlib.import_module(f'alpha.{m.name}') "
        "for m in pkgutil.walk_packages(alpha.__path__)]"
    )
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run(
        [python, "-c", load_all], capture_output=True, text=True, env=env
    )
    assert done.returncode == 0, done.stderr
    done = subprocess.run(
        [python, str(SHIM), "recipe", "list"],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert "python (proven)" in done.stdout


def test_R50_startup_budget_bin_alpha_help_under_200_ms():
    """docs/alpha/specification.md, Performance: bin/alpha starts in under 200 ms.
    The best of five runs, so one slow scheduler tick on a busy machine
    doesn't fail it."""
    shim = ROOT / "bin" / "alpha"
    times: list[float] = []
    for _ in range(5):
        started = time.perf_counter()
        done = subprocess.run([str(shim), "--help"], capture_output=True, timeout=30)
        times.append(time.perf_counter() - started)
        assert done.returncode == 0, done.stderr
    assert min(times) < 0.2, f"bin/alpha --help took {min(times) * 1000:.0f} ms at best"


def test_R50_startup_budget_session_start_under_200_ms(tmp_path: Path, git_env: None):
    """The plugin's SessionStart hook runs it before every session in an alpha
    project, so it holds bin/alpha's budget on the slowest path: a behind
    project with an update branch to read."""
    target = generated_repo(tmp_path / "p", "python-ml-single")
    answers = target / ".claude/alpha/project.json"
    data = json.loads(answers.read_text())
    data["installed"]["kit_version"] = "0.0.1"
    answers.write_text(json.dumps(data))
    git(target, "commit", "-qam", "chore: Pin an old kit")
    git(target, "branch", "chore/update-alpha")
    times: list[float] = []
    for _ in range(5):
        started = time.perf_counter()
        done = subprocess.run(
            [str(SHIM), "session-start", str(target)], capture_output=True, timeout=30
        )
        times.append(time.perf_counter() - started)
        assert done.returncode == 0, done.stderr
    assert min(times) < 0.2, (
        f"bin/alpha session-start took {min(times) * 1000:.0f} ms at best"
    )


def test_session_start_runs_without_the_other_commands(tmp_path: Path):
    """The shim runs exactly `session-start <folder>` without loading the CLI,
    which holds its startup budget; any other form gets argparse's answer."""
    done = run("session-start", "--help")
    assert done.returncode == 0 and "usage" in done.stdout, done.stderr
    assert run("session-start", str(tmp_path), "extra").returncode == 2
    done = subprocess.run(
        [sys.executable, "-X", "importtime", str(SHIM), "session-start", str(tmp_path)],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    imported = {line.rsplit("|", 1)[-1].strip() for line in done.stderr.splitlines()}
    assert "alpha.status" in imported
    assert not imported & {"alpha.cli", "alpha.answers"}
