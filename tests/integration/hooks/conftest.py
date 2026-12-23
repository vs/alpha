import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
from helpers import fake_jscpd

from alpha.answers import load_answers
from alpha.cli import PLUGIN_ROOT
from alpha.defaults import Source, load_defaults
from alpha.principles import build_principles, render_principles
from alpha.recipes import RecipeBook

REPO = Path(__file__).resolve().parents[3]
HOOKS = REPO / "project-files" / "hooks"
FIXTURE = REPO / "tests" / "fixtures" / "answers/valid/project.json"


STUB = 'python3 -c "import sys; sys.exit(0)"'
OLD_PYTHON = [
    sys.executable,
    "-c",
    "import runpy, sys; sys.version_info = (3, 9, 6, 'final', 0); "
    "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')",
]


class Project:
    def __init__(self, root: Path) -> None:
        self.root = root

    def git(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args], cwd=self.root, capture_output=True, text=True, check=True
        )

    def write(self, rel: str, text: str = "") -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def principles(self) -> dict[str, Any]:
        with (self.root / "docs" / "alpha" / "principles.toml").open("rb") as f:
            return tomllib.load(f)

    def write_principles(self, data: dict[str, Any]) -> None:
        self.write("docs/alpha/principles.toml", render_principles(data))

    def set_commands(self, component: str, **commands: str) -> None:
        data = self.principles()
        known = [c["name"] for c in data["components"]]
        if component not in known:
            raise KeyError(f"unknown component {component!r}; known: {known}")
        for comp in data["components"]:
            if comp["name"] == component:
                comp["commands"].update(commands)
        self.write_principles(data)

    def run_tests(self, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        """`stop_checks.py tests`, as Claude runs it before a merge."""
        return subprocess.run(
            [sys.executable, str(HOOKS / "stop_checks.py"), "tests"],
            cwd=cwd or self.root,
            capture_output=True,
            text=True,
        )

    def set_not_code(self, *folders: str) -> None:
        data = self.principles()
        data["not_code"] = list(folders)
        self.write_principles(data)

    def drop_principle(self, principle: str, component: str | None = None) -> None:
        data = self.principles()
        found = [p for p in data["principles"] if p["id"] == principle]
        if not found:
            raise KeyError(f"unknown principle {principle!r}")
        for p in found:
            if component is None:
                p["active"] = False
            else:
                p["components"] = [n for n in p["components"] if n != component]
        self.write_principles(data)

    def run_hook(
        self,
        script: str,
        payload: dict[str, Any],
        cwd: Path | None = None,
        env: dict[str, str | None] | None = None,
        python: list[str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        full: dict[str, str] = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)}
        for key, value in (env or {}).items():
            if value is None:
                full.pop(key, None)
            else:
                full[key] = value
        return subprocess.run(
            [*(python or [sys.executable]), str(HOOKS / script)],
            cwd=cwd or self.root,
            env=full,
            input=json.dumps(payload),
            capture_output=True,
            text=True,
        )


PRINCIPLES = "docs/alpha/principles.toml"
UNREADABLE: dict[str, bytes | None] = {
    "missing": None,
    "conflict": b"<<<<<<< HEAD\nschema = 1\n=======\nschema = 2\n>>>>>>> topic\n",
    "not-utf-8": b'name = "\xff"\n',
    "protected-text": b'protected = "**/.env"\n',
    "paths-text": b'[protected]\npaths = "**/.env"\n',
    "paths-numbers": b"[protected]\npaths = [1]\n",
    "risk-paths-text": b'[review]\nrisk_paths = "**/auth/**"\n',
    "not-code-text": b'not_code = "examples"\n',
    "review-text": b'review = "strict"\n',
    "extra-text": b'[protected]\nextra = "config/**"\n',
    "components-number": b"components = 3\n",
    "principles-table": b'[principles]\nid = "no-secrets"\n',
    "docs-map-text": b'docs_map = "docs/api.md"\n',
    "docs-map-value-text": b'[docs_map]\n"api/src/**" = "docs/api.md"\n',
    "docs-map-value-number": b'[docs_map]\n"api/src/**" = 3\n',
    "commands-text": b'[[components]]\nname = "api"\ncommands = "make"\n',
    "command-list": b'[[components]]\n[components.commands]\ntest = ["pytest"]\n',
    "globs-text": b'[[components]]\nname = "api"\nsource_globs = "**/*.py"\n',
    "tests-text": b'[[components]]\ntest_globs = "tests/**"\n',
    "excluded-text": b'[[components]]\nexclude_globs = "dist/**"\n',
    "manifests-text": b'[[components]]\nmanifests = "pyproject.toml"\n',
    "lockfiles-text": b'[[components]]\nlockfiles = "uv.lock"\n',
}


@pytest.fixture(params=[*UNREADABLE, "no-permission"])
def unreadable(project: Project, request: pytest.FixtureRequest) -> Project:
    """A committed project whose principles file its guards can't read."""
    project.write(".claude/alpha/hooks/stop_checks.py")
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "chore: Baseline")
    path = project.root / PRINCIPLES
    how: str = request.param
    if how == "no-permission":
        path.chmod(0)
        return project
    content = UNREADABLE[how]
    if content is None:
        path.unlink()
    else:
        path.write_bytes(content)
    return project


def measure_with_ruff(project: Project) -> None:
    """Give `api` the kit's complexity command back, on this suite's own ruff."""
    data = project.principles()
    api = next(c for c in data["components"] if c["name"] == "api")
    table = RecipeBook().data("python")["complexity"]
    command = table["command"].removeprefix("uv run ")
    api["complexity"] = {**table, "command": command}
    project.write_principles(data)


def add_rust(project: Project) -> None:
    """Add a component `vm` on the kit's Rust recipe."""
    data = project.principles()
    api = next(c for c in data["components"] if c["name"] == "api")
    rust = {**api, "name": "vm", "path": "vm", "stack": "rust"}
    del rust["complexity"]
    globs = RecipeBook().get("rust").source_globs
    rust["source_globs"] = [f"vm/{glob}" for glob in globs]
    data["components"].append(rust)
    project.write_principles(data)


def section(brief: str, heading: str) -> list[str]:
    return brief.split(f"## {heading}\n\n")[1].split("\n\n")[0].splitlines()


@pytest.fixture
def project(tmp_path: Path) -> Project:
    p = Project(tmp_path)
    p.git("init", "-q", "-b", "main")
    p.git("config", "user.name", "Test")
    p.git("config", "user.email", "test@example.com")
    defaults = load_defaults(Source(PLUGIN_ROOT, True))
    data = build_principles(defaults, load_answers(FIXTURE), "0.1.0")
    for comp in data["components"]:
        comp["commands"] = dict.fromkeys(comp["commands"], STUB)
        if "complexity" in comp:
            comp["complexity"]["command"] = STUB
    for check in data.get("repo_checks", []):  # nor the real repository checks
        check["stop"] = False
    p.write_principles(data)
    return p


def put_first_on_path(monkeypatch: pytest.MonkeyPatch, folder: str) -> None:
    monkeypatch.setenv("PATH", folder + os.pathsep + os.environ["PATH"])


def stub_git(folder: Path, answer: str) -> str:
    """A PATH whose git runs the shell line `answer`, then the real git."""
    real = shutil.which("git")
    folder.mkdir()
    exe = folder / "git"
    exe.write_text(f'#!/bin/sh\n{answer}\nexec "{real}" "$@"\n')
    exe.chmod(0o755)
    return f"{folder}{os.pathsep}{os.environ['PATH']}"


def failing_on(question: str) -> str:
    """The shell line of a git that fails when an argument matches the `case`
    pattern `question`, as on a damaged object."""
    return (
        f'for a in "$@"; do case "$a" in {question}) '
        "echo 'fatal: bad object' >&2; exit 128;; esac; done"
    )


@pytest.fixture(autouse=True)
def no_clones(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A `jscpd` that finds none, whether or not the machine has the real one."""
    folder = fake_jscpd(tmp_path_factory.mktemp("jscpd"), "no-clone.json")
    put_first_on_path(monkeypatch, folder)


@pytest.fixture(autouse=True)
def isolated_home(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Keep hook subprocesses off the real ~/.cache/alpha/slots.

    Git keeps the user's own ~/.gitconfig (or the test's GIT_CONFIG_GLOBAL).
    """
    real = Path.home() / ".gitconfig"
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    # A Stop hook running this suite holds a slot and exports this; the hooks
    # under test would then skip slots.
    monkeypatch.delenv("ALPHA_SLOT_HELD", raising=False)
    if "GIT_CONFIG_GLOBAL" not in os.environ and real.is_file():
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(real))
    return home
