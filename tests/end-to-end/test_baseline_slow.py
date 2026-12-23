"""Baselines end to end: a web+API repo with legacy findings is
adopted and bootstraps green with them baselined, fails on a new one,
tightens when one is fixed, and refuses a pull request that grows a
baseline."""

import json
import os
import subprocess
import tomllib
from pathlib import Path

import pytest
from helpers import existing_repo, git, install, place_answers

from alpha.cli import PLUGIN_ROOT
from alpha.generate import bootstrap
from alpha.gitops import commit

CHECKS = [
    "lint:api",
    "typecheck:api",
    "test:api",
    "lint:web",
    "typecheck:web",
    "test:web",
    "typos",
    "markdown",
    "dead-code",
]
LEGACY = {
    # ruff F401; pyright reportUnusedImport and reportReturnType; an unused function.
    "api/legacy.py": "import os\n\n\ndef double(x: int) -> int:\n    return str(x)\n",
    "api/tests/test_legacy.py": "def test_legacy() -> None:\n    assert 1 == 2\n",
    # tsc TS2322; biome noExplicitAny. The test imports it, so knip sees it used.
    "web/src/legacy.ts": (
        'const n: number = "s";\n\n'
        "export function f(x: any): number {\n  return n + x;\n}\n"
    ),
    "web/tests/legacy.test.ts": (
        'import { expect, test } from "vitest";\n'
        'import { f } from "../src/legacy.js";\n\n'
        'test("legacy", () => {\n  expect(f(1)).toBe(0);\n});\n'
    ),
    "docs/legacy.md": "# Legacy\n\nThis is teh old guide.\n\n\n## Two\n\nMore.\n",
}


def _sh(cwd: Path, command: str, **env: str) -> subprocess.CompletedProcess[str]:
    full = {k: v for k, v in os.environ.items() if k not in ("CI", "ALPHA_BASE")}
    return subprocess.run(
        command,
        shell=True,
        cwd=cwd,
        capture_output=True,
        text=True,
        env={**full, **env},
    )


def _alpha(*args: str) -> subprocess.CompletedProcess[str]:
    return _sh(PLUGIN_ROOT, " ".join([str(PLUGIN_ROOT / "bin" / "alpha"), *args]))


def _counts(root: Path, check: str) -> dict[str, dict[str, int]]:
    path = root / ".claude/alpha/baselines" / f"{check.replace(':', '.')}.json"
    return json.loads(path.read_text())["counts"]


@pytest.mark.slow
def test_legacy_project_runs_green_and_ratchets(tmp_path: Path, git_env: None):
    existing_repo(tmp_path, LEGACY)  # the legacy code, committed on main
    answers = place_answers(tmp_path, "web-ts-plus-python-api")
    data = json.loads(answers.read_text())
    data["adoption"] = {"baselines": CHECKS, "git_hooks": "alpha"}
    answers.write_text(json.dumps(data))
    install(tmp_path)  # on chore/adopt-alpha, with a skeleton for each component
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())

    bootstrap(tmp_path, principles, capture_baselines=True)  # mise run ci passes
    assert _counts(tmp_path, "lint:api") == {"api/legacy.py": {"F401": 1}}
    assert _counts(tmp_path, "typecheck:api")["api/legacy.py"] == {
        "reportUnusedImport": 1,
        "reportReturnType": 1,
    }
    assert _counts(tmp_path, "test:api") == {
        "api/tests/test_legacy.py": {"test_legacy": 1}
    }
    assert _counts(tmp_path, "typecheck:web") == {"web/src/legacy.ts": {"TS2322": 1}}
    assert _counts(tmp_path, "lint:web") == {
        "web/src/legacy.ts": {"lint/suspicious/noExplicitAny": 1}
    }
    assert _counts(tmp_path, "test:web") == {"web/tests/legacy.test.ts": {"legacy": 1}}
    assert _counts(tmp_path, "typos") == {"docs/legacy.md": {"teh": 1}}
    assert _counts(tmp_path, "markdown") == {"docs/legacy.md": {"MD012": 1}}
    dead_code = {"api/legacy.py": {"unused-function": 1}}
    assert _counts(tmp_path, "dead-code") == dead_code
    commit(tmp_path, principles, [])
    assert git(tmp_path, "status", "--porcelain") == ""
    git(tmp_path, "checkout", "-q", "-B", "main")  # the adoption, merged

    # A new type error fails, naming it, and so does a new unused function; the
    # legacy ones still pass.
    legacy = tmp_path / "api/legacy.py"
    legacy.write_text(
        LEGACY["api/legacy.py"] + "\n\ndef triple(x: int) -> int:\n    return str(x)\n"
    )
    done = _sh(tmp_path, "mise run check:component:api")
    assert done.returncode != 0
    assert "reportReturnType: 2 now, 1 in the baseline" in done.stdout + done.stderr
    done = _sh(tmp_path, "mise run check:dead-code")
    assert done.returncode != 0
    assert "unused-function: 2 now, 1 in the baseline" in done.stdout + done.stderr
    legacy.write_text(LEGACY["api/legacy.py"])

    # Fixing a legacy finding: CI fails until the baseline is tightened.
    legacy.write_text("def double(x: int) -> int:\n    return str(x)\n")
    done = _sh(
        tmp_path / "api",
        "python3 ../.claude/alpha/checks/ratchet.py lint:api",
        CI="true",
    )
    assert done.returncode == 1 and "alpha baseline tighten" in done.stderr
    done = _alpha("baseline", "tighten", str(tmp_path))
    assert done.returncode == 0, done.stderr
    assert "tightened: .claude/alpha/baselines/lint.api.json" in done.stdout
    assert _counts(tmp_path, "lint:api") == {}
    assert _counts(tmp_path, "typecheck:api")["api/legacy.py"] == {
        "reportReturnType": 1
    }
    assert _counts(tmp_path, "dead-code") == dead_code  # still unused, lines higher
    done = _sh(tmp_path, "mise run check:dead-code", CI="true")
    assert done.returncode == 0, done.stdout + done.stderr
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "--no-verify", "-m", "fix: Drop an unused import")

    # A pull request that grows a baseline needs a new Exceptions row.
    git(tmp_path, "checkout", "-q", "-b", "feature")
    legacy.write_text(LEGACY["api/legacy.py"])
    done = _alpha("baseline", "capture", str(tmp_path), "--check", "lint:api")
    assert done.returncode == 1 and "would grow its baseline" in done.stderr
    baseline = tmp_path / ".claude/alpha/baselines/lint.api.json"
    baseline.write_text(
        json.dumps({"check": "lint:api", "counts": {"api/legacy.py": {"F401": 1}}})
    )
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "--no-verify", "-m", "chore: Keep the import")
    done = _sh(tmp_path, "mise run check:baselines", ALPHA_BASE="main")
    assert done.returncode != 0
    assert "baselines only shrink" in done.stdout + done.stderr
    contributing = tmp_path / "CONTRIBUTING.md"
    header = "| Path | Check | Reason |\n|---|---|---|\n"
    row = "| `api/legacy.py` | `lint:api` | keeps one F401 until it is rewritten |\n"
    contributing.write_text(contributing.read_text().replace(header, header + row))
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "--no-verify", "-m", "docs: Accept the import")
    done = _sh(tmp_path, "mise run check:baselines", ALPHA_BASE="main")
    assert done.returncode == 0, done.stdout + done.stderr
