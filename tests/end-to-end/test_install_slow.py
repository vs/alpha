"""install on an empty folder, on real toolchains (spec, R1 (new-project)
and R33 (checks-wired)): uv, pnpm and mise, with network access."""

import json
import os
import subprocess
import tomllib
from collections.abc import Iterator
from pathlib import Path

import pytest
from helpers import REPO_SEEDS as SEEDS
from helpers import git, install, place_answers, run_cli

from alpha.cli import PLUGIN_ROOT
from alpha.defaults import Source
from alpha.generate import bootstrap
from alpha.registry import load_registry

SCENARIO = "web-ts-plus-python-api"


def mise_run(cwd: Path, task: str, base: str = "") -> subprocess.CompletedProcess[str]:
    """The mise task as CI runs it, on a pull request into `base` if given."""
    env = {**os.environ, "ALPHA_BASE": base}
    return subprocess.run(
        ["mise", "run", task], cwd=cwd, capture_output=True, text=True, env=env
    )


@pytest.mark.slow
def test_R1_empty_folder_becomes_a_checked_project(
    tmp_path: Path, git_env: None
) -> None:
    target = tmp_path / "app"
    place_answers(target, SCENARIO)
    for step in ("apply", "bootstrap", "commit"):
        done = run_cli(step, str(target))
        assert done.returncode == 0, f"alpha {step}: {done.stdout}{done.stderr}"
    assert git(target, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert git(target, "status", "--porcelain") == ""
    principles = tomllib.loads((target / "docs/alpha/principles.toml").read_text())
    for component in principles["components"]:
        done = mise_run(target, f"check:component:{component['name']}")
        assert done.returncode == 0, done.stdout + done.stderr
    done = mise_run(target, "ci")
    assert done.returncode == 0, done.stdout + done.stderr
    assert git(target, "status", "--porcelain") == ""
    tracked = git(target, "ls-files").splitlines()
    sources = [p for p in tracked if p.startswith(("api/src/", "web/src/"))]
    assert sources == [], "no app code"


@pytest.mark.slow
def test_R1_a_new_projects_planned_requirements_pass(
    tmp_path: Path, git_env: None
) -> None:
    target = tmp_path / "app"
    path = place_answers(target, "python-ml-single")
    data = json.loads(path.read_text())
    [first] = data["requirements"]["items"]
    data["requirements"]["items"] += [
        {**first, "id": f"R{n}", "name": name}
        for n, name in ((2, "explain-verdict"), (3, "keep-history"))
    ]
    path.write_text(json.dumps(data))
    for step in ("apply", "bootstrap", "commit"):
        done = run_cli(step, str(target))
        assert done.returncode == 0, f"alpha {step}: {done.stdout}{done.stderr}"
    spec = (target / "docs/alpha/specification.md").read_text()
    assert spec.count("| planned |") == 3
    done = mise_run(target, "check")
    assert done.returncode == 0, done.stdout + done.stderr
    (target / "tests/unit").mkdir(parents=True, exist_ok=True)
    test = target / "tests/unit/test_history.py"
    test.write_text("def test_R3_history_is_kept() -> None:\n    assert True\n")
    spec_path = target / "docs/alpha/specification.md"
    row = next(line for line in spec.splitlines() if line.startswith("| R3 "))
    tested = row.replace("| planned |", "| `tests/unit/test_history.py` |")
    spec_path.write_text(spec.replace(row, tested))
    done = mise_run(target, "check")
    assert done.returncode == 0, done.stdout + done.stderr
    test.write_text("def test_history_is_kept() -> None:\n    assert True\n")
    done = mise_run(target, "check:consistency")
    assert done.returncode == 1 and "R3 (keep-history) has no test" in done.stdout


@pytest.fixture(scope="module")
def bootstrapped_web(tmp_path_factory: pytest.TempPathFactory) -> Path:
    target = tmp_path_factory.mktemp("web")
    place_answers(target, SCENARIO)
    install(target)
    bootstrap(
        target, tomllib.loads((target / "docs/alpha/principles.toml").read_text())
    )
    return target


@pytest.fixture
def seeded(
    bootstrapped_web: Path, request: pytest.FixtureRequest, git_env: None
) -> Iterator[tuple[str, Path]]:
    """The seed's check and the bootstrapped project with the seed as its last
    commit, dropped afterwards."""
    check: str = request.param
    _, rel, change, _ = SEEDS[check]

    def commit_all(message: str) -> None:
        git(bootstrapped_web, "add", "-A")
        git(bootstrapped_web, "commit", "-q", "--allow-empty", "-m", message)

    commit_all("chore: Set up the project")
    path = bootstrapped_web / rel
    before = path.read_text() if path.exists() else None
    after = change(before)
    assert after != before, f"the {check} seed changed nothing"
    path.write_text(after)
    commit_all("chore: Seed a finding")
    yield check, bootstrapped_web
    git(bootstrapped_web, "reset", "-q", "--hard", "HEAD~1")


@pytest.mark.slow
@pytest.mark.parametrize("seeded", list(SEEDS), indirect=True)
def test_R33_each_check_fails_on_its_seed(seeded: tuple[str, Path]) -> None:
    check, project = seeded
    pin = load_registry(Source(PLUGIN_ROOT, True)).tool(SEEDS[check][0]).pin
    assert pin is not None
    done = mise_run(project, f"check:{check}", base="HEAD~1")
    output = done.stdout + done.stderr
    # mise run passes the task's exit code through unchanged.
    assert done.returncode == pin.fails_with, output
    assert SEEDS[check][3] in output, output
