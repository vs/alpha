"""The complexity, duplication and dead-code checks in a generated Python project,
on its real toolchain (spec, R19 (edit-checks), R32 (no-new-clones) and
R35 (not-code)): uv, mise, jscpd and vulture, with network access."""

import os
import subprocess
import tomllib
from pathlib import Path

import pytest
from helpers import (
    complex_function,
    generated_repo,
    git,
    install,
    place_answers,
    total_function,
)

from alpha.generate import bootstrap


@pytest.mark.slow
def test_R19_a_generated_project_blocks_complex_code(tmp_path: Path) -> None:
    place_answers(tmp_path, "python-ml-single")
    install(tmp_path)
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    (tmp_path / "pipeline.py").write_text(complex_function("tangled"))
    [component] = principles["components"]
    done = subprocess.run(
        ["mise", "run", f"check:component:{component['name']}"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    output = done.stdout + done.stderr
    assert done.returncode != 0, output
    assert "C901 `tangled` is too complex (12 > 10)" in output, output


def commit_code(repo: Path, message: str, files: dict[str, str]) -> None:
    for name, text in files.items():
        (repo / name).parent.mkdir(exist_ok=True)
        (repo / name).write_text(text)
    git(repo, "add", *files)
    git(repo, "commit", "-q", "-m", message)


def check_duplication(repo: Path) -> subprocess.CompletedProcess[str]:
    """The check as a pull request into main runs it, on the pinned jscpd."""
    git(repo, "checkout", "-q", "-B", "work")
    return subprocess.run(
        ["mise", "run", "check:duplication"],
        cwd=repo,
        env={**os.environ, "ALPHA_BASE": "main"},
        capture_output=True,
        text=True,
    )


@pytest.mark.slow
def test_R32_a_generated_project_fails_on_a_clone(
    tmp_path: Path, git_env: None
) -> None:
    def leave_out_examples(data: dict[str, object]) -> None:
        data["not_code"] = ["examples"]

    repo = generated_repo(tmp_path, "python-ml-single", leave_out_examples)
    subprocess.run(["mise", "install", "github:kucherenko/jscpd"], cwd=repo, check=True)
    commit_code(repo, "feat: Bill", {"billing.py": total_function("invoice_total")})
    git(repo, "checkout", "-q", "-b", "work")

    docs = f"```python\n{total_function('shown')}```\n"
    left_out = {
        "examples/orders.py": total_function("sample_total"),
        "examples/sales.py": total_function("sales_total"),
        "docs/orders.md": docs,
        "docs/sales.md": docs,
    }
    commit_code(repo, "feat: Show how to bill", left_out)
    passed = check_duplication(repo)
    assert passed.returncode == 0, passed.stdout + passed.stderr

    # Untracked, and read before billing.py.
    (repo / "[0],{1}.py").write_text(total_function("draft_total"))
    commit_code(repo, "feat: Total", {"orders.py": total_function("order_total")})
    failed = check_duplication(repo)
    output = failed.stdout + failed.stderr
    assert failed.returncode == 1, output
    assert "duplication/new-clone: lines 1-14 repeat billing.py:1-14" in output
    assert "examples/" not in output and "docs/" not in output, output


# Code nothing calls by name, with a string that makes Python warn.
ROUTE = """\
import re

from fastapi import FastAPI

app = FastAPI()
DIGITS = re.compile("\\d")


@app.get("/")
def read_root(verbose: bool) -> bool:
    return DIGITS.match("1") is not None


def __getattr__(name: str) -> str:
    return name


def main() -> None:
    print(app)
"""
# A project's own settings, which would hide the unused function.
VULTURE = '\n[tool.vulture]\nmin_confidence = 80\nexclude = ["totals.py"]\n'


@pytest.mark.slow
def test_R32_a_generated_project_fails_on_an_unused_function(
    tmp_path: Path, git_env: None
) -> None:
    repo = generated_repo(tmp_path, "python-ml-single")
    subprocess.run(["mise", "install", "uv", "pipx:vulture"], cwd=repo, check=True)

    def check() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["mise", "run", "check:dead-code"], cwd=repo, capture_output=True, text=True
        )

    hook = "def pytest_configure() -> None:\n    print(1)\n"
    settings = (repo / "pyproject.toml").read_text() + VULTURE
    files = {"server.py": ROUTE, "tests/conftest.py": hook, "pyproject.toml": settings}
    commit_code(repo, "feat: Serve", files)
    passed = check()
    assert passed.returncode == 0, passed.stdout + passed.stderr

    unused = "def old_total() -> int:\n    return 1\n"
    commit_code(repo, "feat: Total", {"totals.py": unused})
    failed = check()
    output = failed.stdout + failed.stderr
    assert failed.returncode == 1, output
    assert "totals.py:1: dead-code/unused-function: unused function 'old_total'" in (
        output
    )

    commit_code(repo, "feat: Break", {"totals.py": "def (\n"})
    broken = check()
    assert broken.returncode == 1
    assert "vulture couldn't judge the code" in broken.stdout + broken.stderr
