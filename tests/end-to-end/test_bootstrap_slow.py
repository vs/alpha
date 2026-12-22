import json
import os
import re
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml
from helpers import (
    TODAY,
    GenerateScenario,
    add_packages,
    clone_component,
    git,
    install,
    place_answers,
    place_python_monorepo,
    place_rust_monorepo,
    place_typescript_monorepo,
    set_calls,
)

from alpha import apply
from alpha.answers import write_answers
from alpha.cli import PLUGIN_ROOT
from alpha.defaults import Source
from alpha.generate import bootstrap, load_project_principles, project_book
from alpha.gitops import commit
from alpha.registry import load_registry


@pytest.mark.slow
@pytest.mark.parametrize(
    "scenario",
    [
        "python-ml-single",
        "web-ts-plus-python-api",
        "rust-cli",
    ],
)
def test_bootstrap_runs_green(
    tmp_path: Path, scenario: str, generate_scenario: GenerateScenario, git_env: None
):
    """Generate and bootstrap leave a skeleton whose checks all pass."""
    generate_scenario(tmp_path, scenario)
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    for c in principles["components"]:
        for lockfile in project_book(tmp_path).get(c["stack"]).lockfiles:
            assert (tmp_path / c["path"] / lockfile).is_file()

    commit(tmp_path, principles, [])
    assert git(tmp_path, "status", "--porcelain") == ""
    tracked = git(tmp_path, "ls-files").splitlines()
    for c in principles["components"]:
        for lockfile in project_book(tmp_path).get(c["stack"]).lockfiles:
            prefix = "" if c["path"] == "." else f"{c['path']}/"
            assert f"{prefix}{lockfile}" in tracked
    junk = (".venv/", "__pycache__/", ".pytest_cache/", "node_modules/", "target/")
    assert not [f for f in tracked if any(j in f"/{f}" for j in junk)]

    for c in principles["components"]:
        for name in ("lint", "typecheck", "format"):
            command = c["commands"][name]
            done = subprocess.run(
                command,
                shell=True,
                cwd=tmp_path / c["path"],
                capture_output=True,
                text=True,
            )
            output = done.stdout + done.stderr
            assert done.returncode == 0, f"{command}: {output}"
            assert "deprecat" not in output.lower(), f"{command}: {output}"
    assert git(tmp_path, "status", "--porcelain") == ""


UNFORMATTED = {
    "python": ("bad.py", "x  =  1\n"),
    "typescript": ("bad.ts", "const x={a:1}\n"),
}


@pytest.mark.slow
def test_format_check_fails_on_an_unformatted_file(
    tmp_path: Path, generate_scenario: GenerateScenario, git_env: None
):
    generate_scenario(tmp_path, "web-ts-plus-python-api")
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    for c in principles["components"]:
        name, text = UNFORMATTED[c["stack"]]
        bad = tmp_path / c["path"] / name
        bad.write_text(text)
        done = subprocess.run(
            c["commands"]["format_check"],
            shell=True,
            cwd=tmp_path / c["path"],
            capture_output=True,
            text=True,
        )
        assert done.returncode != 0, f"{c['name']}: {done.stdout}{done.stderr}"
        assert bad.read_text() == text, f"{c['name']}: format_check rewrote {name}"


@pytest.mark.slow
def test_typescript_at_the_root_runs_green(tmp_path: Path, git_env: None):
    answers = place_answers(tmp_path, "python-ml-single")
    data = json.loads(answers.read_text())
    data["components"][0].update(stack="typescript", kind="cli")
    answers.write_text(json.dumps(data))
    install(tmp_path)
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    commit(tmp_path, principles, [])
    assert git(tmp_path, "status", "--porcelain") == ""


def mise_run(cwd: Path, task: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["mise", "run", task], cwd=cwd, capture_output=True, text=True
    )


@pytest.mark.slow
@pytest.mark.parametrize(
    "scenario",
    [
        "python-ml-single",
        "web-ts-plus-python-api",
        "rust-cli",
    ],
)
def test_scenarios_pass_repo_checks(
    tmp_path: Path, scenario: str, generate_scenario: GenerateScenario, git_env: None
):
    generate_scenario(tmp_path, scenario)
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)  # raises unless `mise run ci` exits 0
    # commit-skeleton's own git init must leave bootstrap's repository usable.
    git(tmp_path, "init", "-q", "-b", "main")
    commit(tmp_path, principles, [])
    assert git(tmp_path, "status", "--porcelain") == ""
    done = mise_run(tmp_path, "ci")
    assert done.returncode == 0, done.stdout + done.stderr
    assert git(tmp_path, "status", "--porcelain") == ""


def _sh(
    command: str, cwd: Path, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, shell=True, cwd=cwd, capture_output=True, text=True, env=env
    )


@pytest.mark.slow
def test_structure_fails_on_unused_dependency(
    tmp_path: Path, generate_scenario: GenerateScenario, git_env: None
):
    generate_scenario(tmp_path, "web-ts-plus-python-api")
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    unused = {"python": "uv add requests", "typescript": "pnpm add left-pad"}
    for c in principles["components"]:
        cwd = tmp_path / c["path"]
        command = c["commands"]["structure"]

        assert _sh(command, cwd).returncode == 0, c["name"]
        files = [cwd / "pyproject.toml", cwd / "package.json"]
        lockfiles = [cwd / "uv.lock", cwd / "pnpm-lock.yaml"]
        saved = {f: f.read_bytes() for f in [*files, *lockfiles] if f.exists()}
        add = _sh(unused[c["stack"]], cwd)
        assert add.returncode == 0, add.stdout + add.stderr
        done = _sh(command, cwd)
        assert done.returncode != 0, f"{c['name']}: {done.stdout}{done.stderr}"
        for f, data in saved.items():  # revert, so the tree is as it was
            f.write_bytes(data)


@pytest.mark.slow
def test_depcruise_reports_a_cycle(
    tmp_path: Path, generate_scenario: GenerateScenario, git_env: None
):
    generate_scenario(tmp_path, "web-ts-plus-python-api")
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    web = tmp_path / "web"
    command = "pnpm depcruise --config .dependency-cruiser.cjs ."
    assert _sh(command, web).returncode == 0
    seeds = {
        web / "src/a.ts": 'import "./b.js";\nexport const a = 1;\n',
        web / "src/b.ts": 'import "./a.js";\nexport const b = 1;\n',
    }
    try:
        (web / "src").mkdir()
        for path, text in seeds.items():
            path.write_text(text)
        done = _sh(command, web)
        output = done.stdout + done.stderr
        assert done.returncode != 0, output
        assert "no-circular" in output, output
    finally:
        for path in seeds:
            path.unlink(missing_ok=True)
        (web / "src").rmdir()


@pytest.mark.slow
def test_diff_cover_catches_untested_line(
    tmp_path: Path, generate_scenario: GenerateScenario, git_env: None
):
    generate_scenario(tmp_path, "web-ts-plus-python-api")
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    commit(tmp_path, principles, [])
    git(tmp_path, "branch", "-M", "main")  # CI compares against origin/<base>
    git(tmp_path, "switch", "-c", "feature")

    workflow = yaml.safe_load((tmp_path / ".github/workflows/ci.yml").read_text())
    steps = {s.get("name"): s for s in workflow["jobs"]["api"]["steps"]}
    coverage = steps["test with coverage"]["run"]
    # The same command CI runs; the registry pin comes through `uvx` here, since
    # pipx may not be installed, and the base is the local branch.
    diff = (
        steps["diff coverage"]["run"]
        .replace("pipx run", "uvx")
        .replace("origin/${BASE_REF}", "${BASE_REF}")  # no remote here
    )
    diff_env = {**os.environ, "BASE_REF": "main"}  # CI's base_ref; local branch
    pin = load_registry(Source(PLUGIN_ROOT, True)).tool("diff-cover").pin
    assert pin is not None
    assert f"diff-cover=={pin.version}" in diff

    api = tmp_path / "api"
    (api / "app").mkdir(exist_ok=True)
    (api / "app/x.py").write_text(
        "def double(n: int) -> int:\n    total = n * 2\n    return total\n"
    )
    (api / "tests").mkdir(exist_ok=True)
    (api / "tests/helper_unimported.py").write_text("VALUE = 1\n")
    git(tmp_path, "add", "api/app/x.py", "api/tests/helper_unimported.py")
    git(tmp_path, "commit", "-m", "feat(api): Add double", "--no-verify")

    done = _sh(coverage, api)
    assert done.returncode == 0, done.stdout + done.stderr
    report = (api / "coverage.xml").read_text()
    assert 'filename="app/x.py"' in report  # unimported source counts
    assert "helper_unimported" not in report  # tests and helpers don't
    assert "test_setup.py" not in report
    done = _sh(diff, api, diff_env)
    output = done.stdout + done.stderr
    assert done.returncode != 0, output
    assert "x.py" in output, output

    (api / "tests").mkdir(exist_ok=True)
    (api / "tests/test_x.py").write_text(
        "import sys\nfrom pathlib import Path\n\n"
        "sys.path.insert(0, str(Path(__file__).parents[1]))\n"
        "from app.x import double  # noqa: E402\n\n\n"
        "def test_double() -> None:\n    assert double(2) == 4\n"
    )
    git(tmp_path, "add", "api/tests/test_x.py")
    git(tmp_path, "commit", "-m", "test(api): Cover double", "--no-verify")
    assert _sh(coverage, api).returncode == 0
    done = _sh(diff, api, diff_env)
    assert done.returncode == 0, done.stdout + done.stderr
    # The report files are ignored, so CI's tree check still passes.
    assert git(tmp_path, "status", "--porcelain") == ""


@pytest.mark.slow
def test_diff_cover_catches_untested_typescript_line(
    tmp_path: Path, generate_scenario: GenerateScenario, git_env: None
):
    generate_scenario(tmp_path, "web-ts-plus-python-api")
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    commit(tmp_path, principles, [])
    git(tmp_path, "branch", "-M", "main")
    git(tmp_path, "switch", "-c", "feature")

    workflow = yaml.safe_load((tmp_path / ".github/workflows/ci.yml").read_text())
    steps = {s.get("name"): s for s in workflow["jobs"]["web"]["steps"]}
    coverage = steps["test with coverage"]["run"]
    diff = (
        steps["diff coverage"]["run"]
        .replace("pipx run", "uvx")
        .replace("origin/${BASE_REF}", "${BASE_REF}")
    )
    diff_env = {**os.environ, "BASE_REF": "main"}

    web = tmp_path / "web"
    (web / "src").mkdir(exist_ok=True)
    (web / "src/x.ts").write_text(
        "export function double(n: number): number {\n"
        "  const total = n * 2;\n"
        "  return total;\n"
        "}\n"
    )
    (web / "other.config.ts").write_text("export default { name: 'x' };\n")
    git(tmp_path, "add", "web/src/x.ts", "web/other.config.ts")
    git(tmp_path, "commit", "-m", "feat(web): Add double", "--no-verify")

    done = _sh(coverage, web)
    assert done.returncode == 0, done.stdout + done.stderr
    report = (web / "coverage/cobertura-coverage.xml").read_text()
    assert "src/x.ts" in report  # unimported source counts
    assert "other.config" not in report  # config files don't
    assert "setup.test.ts" not in report  # tests don't
    done = _sh(diff, web, diff_env)
    output = done.stdout + done.stderr
    assert done.returncode != 0, output
    assert "x.ts" in output, output

    (web / "tests/x.test.ts").write_text(
        'import { expect, test } from "vitest";\n'
        'import { double } from "../src/x.js";\n\n'
        'test("double", () => {\n  expect(double(2)).toBe(4);\n});\n'
    )
    git(tmp_path, "add", "web/tests/x.test.ts")
    git(tmp_path, "commit", "-m", "test(web): Cover double", "--no-verify")
    assert _sh(coverage, web).returncode == 0
    done = _sh(diff, web, diff_env)
    assert done.returncode == 0, done.stdout + done.stderr
    assert git(tmp_path, "status", "--porcelain") == ""


_HALF_TESTED_BRANCH = {
    "api": (
        "app/clamp.py",
        "def clamp(n: int) -> int:\n"
        "    total = n\n"
        "    if n < 0:\n"
        "        total = 0\n"
        "    return total\n",
        "tests/test_clamp.py",
        "import sys\nfrom pathlib import Path\n\n"
        "sys.path.insert(0, str(Path(__file__).parents[1]))\n"
        "from app.clamp import clamp\n\n\n"
        "def test_clamp() -> None:\n    assert clamp(-1) == 0\n",
        "\n\ndef test_clamp_keeps() -> None:\n    assert clamp(2) == 2\n",
    ),
    "web": (
        "src/clamp.ts",
        "export function clamp(n: number): number {\n"
        "  let total = n;\n"
        "  if (n < 0) {\n"
        "    total = 0;\n"
        "  }\n"
        "  return total;\n"
        "}\n",
        "tests/clamp.test.ts",
        'import { expect, test } from "vitest";\n'
        'import { clamp } from "../src/clamp.js";\n\n'
        'test("clamp", () => {\n  expect(clamp(-1)).toBe(0);\n});\n',
        '\ntest("clamp keeps", () => {\n  expect(clamp(2)).toBe(2);\n});\n',
    ),
}


@pytest.mark.slow
def test_exhaustive_gate_catches_a_half_tested_branch(tmp_path: Path, git_env: None):
    answers = place_answers(tmp_path, "web-ts-plus-python-api")
    data = json.loads(answers.read_text())
    data["testing"]["exhaustive"] = True
    answers.write_text(json.dumps(data))
    install(tmp_path)
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    commit(tmp_path, principles, [])
    git(tmp_path, "branch", "-M", "main")
    git(tmp_path, "switch", "-c", "feature")
    workflow = yaml.safe_load((tmp_path / ".github/workflows/ci.yml").read_text())
    diff_env = {**os.environ, "BASE_REF": "main"}

    for name, (source, code, test, one_side, other_side) in _HALF_TESTED_BRANCH.items():
        steps = {s.get("name"): s for s in workflow["jobs"][name]["steps"]}
        coverage = steps["test with coverage"]["run"]
        assert steps["diff coverage"]["run"].endswith("--branch-coverage")
        diff = (
            steps["diff coverage"]["run"]
            .replace("pipx run", "uvx")
            .replace("origin/${BASE_REF}", "${BASE_REF}")
        )
        folder = tmp_path / name
        (folder / source).parent.mkdir(exist_ok=True)
        (folder / source).write_text(code)
        (folder / test).write_text(one_side)
        git(tmp_path, "add", f"{name}/{source}", f"{name}/{test}")
        git(tmp_path, "commit", "-m", f"feat({name}): Add clamp", "--no-verify")

        done = _sh(coverage, folder)
        assert done.returncode == 0, done.stdout + done.stderr
        # Every line ran, so only the untaken side of the `if` fails the gate.
        lines_only = _sh(diff.removesuffix(" --branch-coverage"), folder, diff_env)
        assert lines_only.returncode == 0, lines_only.stdout + lines_only.stderr
        done = _sh(diff, folder, diff_env)
        output = done.stdout + done.stderr
        assert done.returncode != 0, output
        assert "clamp" in output, output

        (folder / test).write_text(one_side + other_side)
        git(tmp_path, "add", f"{name}/{test}")
        git(tmp_path, "commit", "-m", f"test({name}): Cover both sides", "--no-verify")
        assert _sh(coverage, folder).returncode == 0
        done = _sh(diff, folder, diff_env)
        assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.slow
def test_rust_checks_fail_on_their_violations(
    tmp_path: Path, generate_scenario: GenerateScenario, git_env: None
):
    generate_scenario(tmp_path, "rust-cli")
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    commit(tmp_path, principles, [])
    (cli,) = principles["components"]
    commands = cli["commands"]
    cwd = tmp_path / cli["path"]
    saved = {f: f.read_bytes() for f in (cwd / "Cargo.toml", cwd / "Cargo.lock")}

    def fails(step: str) -> str:
        done = _sh(commands[step], cwd)
        output = done.stdout + done.stderr
        assert done.returncode != 0, f"{step}: {output}"
        return output

    bad = cwd / "tests/bad.rs"
    bad.write_text("#[test]\nfn  t( ) {}\n")
    fails("format_check")
    assert bad.read_text() == "#[test]\nfn  t( ) {}\n"
    bad.unlink()

    (cwd / "src").mkdir()
    (cwd / "src/lib.rs").write_text(
        '//! x\n\n#[must_use]\npub fn n() -> u8 {\n    "1".parse().unwrap()\n}\n'
    )
    assert "clippy::unwrap_used" in fails("lint")
    (cwd / "src/lib.rs").unlink()
    (cwd / "src").rmdir()

    assert _sh("cargo add itoa@1", cwd).returncode == 0
    assert "itoa" in fails("structure")
    for f, data in saved.items():
        f.write_bytes(data)
    assert git(tmp_path, "status", "--porcelain") == ""


_SCRATCH = """\
//! Scratch files.

/// Opens an anonymous temporary file.
///
/// # Errors
///
/// Fails when the system has no temporary folder to write to.
pub fn scratch() -> std::io::Result<std::fs::File> {
    tempfile::tempfile()
}
"""


@pytest.mark.slow
def test_R47_rust_checks_run_offline_after_a_build(
    tmp_path: Path,
    tmp_path_factory: pytest.TempPathFactory,
    generate_scenario: GenerateScenario,
    git_env: None,
):
    generate_scenario(tmp_path, "rust-cli")
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    commit(tmp_path, principles, [])
    (cli,) = principles["components"]
    cwd = tmp_path / cli["path"]
    # A cache of its own holds only what this test's build fetches; the cargo
    # subcommands bootstrap installed stay in the user's cargo home. mise,
    # where it manages rust, would install rust again into the new cargo home
    # and point its own install there.
    cache = tmp_path_factory.mktemp("cargo-home")
    installed = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo")) / "bin"
    env = {
        **os.environ,
        "CARGO_HOME": str(cache),
        "PATH": f"{installed}{os.pathsep}{os.environ['PATH']}",
        "MISE_DISABLE_TOOLS": "rust",
    }
    (cwd / "src").mkdir()
    (cwd / "src/lib.rs").write_text(_SCRATCH)
    # tempfile needs windows-sys on Windows only.
    for command in ("cargo add tempfile@3", "cargo build"):
        done = _sh(command, cwd, env)
        assert done.returncode == 0, f"{command}: {done.stdout}{done.stderr}"
    assert 'name = "windows-sys"' in (cwd / "Cargo.lock").read_text()
    assert not list(cache.glob("registry/cache/*/windows-sys-*.crate"))
    offline = {**env, "CARGO_NET_OFFLINE": "true"}
    full = _sh("cargo fetch", cwd, offline)
    assert full.returncode != 0 and "windows-sys" in full.stderr, full.stderr

    done = _sh(f"mise run check:component:{cli['name']}", tmp_path, offline)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.slow
def test_R11_an_added_member_builds_at_its_commit(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory, git_env: None
):
    """An update's commits once split the workspace's root Cargo.toml, which
    lists the new member, from the member's own files: that commit didn't
    build alone."""
    answers = place_rust_monorepo(tmp_path)
    install(tmp_path)
    commit(tmp_path, load_project_principles(tmp_path), [])
    data = json.loads(answers.read_text())
    clone_component(data, "cli", "vm", "vm")
    write_answers(tmp_path, json.dumps(data))
    apply.write(
        tmp_path, apply.plan(tmp_path, PLUGIN_ROOT, Source(PLUGIN_ROOT, True), TODAY)
    )
    commit(tmp_path, load_project_principles(tmp_path), [], "Add the vm crate.")
    checkout = tmp_path_factory.mktemp("update-commit")
    archive = subprocess.run(
        ["git", "archive", "HEAD"], cwd=tmp_path, capture_output=True, check=True
    )
    subprocess.run(["tar", "-x", "-C", str(checkout)], input=archive.stdout, check=True)
    done = subprocess.run(
        ["cargo", "metadata", "--offline", "--no-deps", "--format-version", "1"],
        cwd=checkout,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    members = {p["name"] for p in json.loads(done.stdout)["packages"]}
    assert members == {"tidy-cli", "tidy-core", "tidy-vm"}


@pytest.mark.slow
def test_diff_cover_catches_untested_rust_line(
    tmp_path: Path, generate_scenario: GenerateScenario, git_env: None
):
    generate_scenario(tmp_path, "rust-cli")
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    commit(tmp_path, principles, [])
    git(tmp_path, "branch", "-M", "main")
    git(tmp_path, "switch", "-c", "feature")

    workflow = yaml.safe_load((tmp_path / ".github/workflows/ci.yml").read_text())
    steps = {s.get("name"): s for s in workflow["jobs"]["cli"]["steps"]}
    coverage = steps["test with coverage"]["run"]
    diff = (
        steps["diff coverage"]["run"]
        .replace("pipx run", "uvx")
        .replace("origin/${BASE_REF}", "${BASE_REF}")
    )
    diff_env = {**os.environ, "BASE_REF": "main"}

    (tmp_path / "src").mkdir()
    (tmp_path / "src/lib.rs").write_text("//! Tidy.\n\npub mod double;\n")
    (tmp_path / "src/double.rs").write_text(
        "//! Doubling.\n\n/// Twice `n`.\n#[must_use]\n"
        "pub fn double(n: u32) -> u32 {\n    n * 2\n}\n"
    )
    git(tmp_path, "add", "src")
    git(tmp_path, "commit", "-m", "feat(cli): Add double", "--no-verify")

    done = _sh(coverage, tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    report = (tmp_path / "coverage.xml").read_text()
    assert 'filename="src/double.rs"' in report
    assert "setup.rs" not in report
    done = _sh(diff, tmp_path, diff_env)
    output = done.stdout + done.stderr
    assert done.returncode != 0, output
    assert "double.rs" in output, output

    with (tmp_path / "src/double.rs").open("a") as f:
        f.write("\n#[cfg(test)]\nmod tests;\n")
    (tmp_path / "src/double").mkdir()
    (tmp_path / "src/double/tests.rs").write_text(
        "use super::double;\n\n"
        "#[test]\nfn doubles() {\n    assert_eq!(double(2), 4);\n}\n"
    )
    git(tmp_path, "add", "src")
    git(tmp_path, "commit", "-m", "test(cli): Cover double", "--no-verify")
    assert _sh(coverage, tmp_path).returncode == 0
    report = (tmp_path / "coverage.xml").read_text()
    assert "tests.rs" not in report  # test modules aren't code to cover
    done = _sh(diff, tmp_path, diff_env)
    assert done.returncode == 0, done.stdout + done.stderr
    for step in ("format_check", "lint", "test"):
        command = principles["components"][0]["commands"][step]
        done = _sh(command, tmp_path)
        assert done.returncode == 0, f"{step}: {done.stdout}{done.stderr}"
    assert git(tmp_path, "status", "--porcelain") == ""


_SIDE = (
    "//! Sides of zero.\n\n"
    "/// Which side of zero `n` is on: -1 below it, 1 at or above it.\n"
    "#[must_use]\n"
    "pub fn side(n: i32) -> i32 {\n"
    "    if n < 0 { -1 } else { 1 }\n"
    "}\n\n"
    "#[cfg(test)]\nmod tests;\n"
)
_SIDE_BELOW = (
    "use super::side;\n\n#[test]\nfn below() {\n    assert_eq!(side(-1), -1);\n}\n"
)
_SIDE_AT = "\n#[test]\nfn at() {\n    assert_eq!(side(0), 1);\n}\n"
_TWICE = (
    "//! Doubling.\n\n"
    "/// Twice the side of zero `n` is on.\n"
    "#[must_use]\n"
    "pub fn twice(n: i32) -> i32 {\n"
    "    tidy_core::side::side(n) * 2\n"
    "}\n\n"
    "#[cfg(test)]\nmod tests;\n"
)
_TWICE_TEST = (
    "use super::twice;\n\n#[test]\nfn doubles() {\n    assert_eq!(twice(-1), -2);\n}\n"
)


def _ci_steps(project: Path, job: str) -> dict[str, str]:
    """The pull-request steps of a component's CI job as local commands: the
    pinned diff-cover through `uvx`, and the base as a local branch."""
    workflow = yaml.safe_load((project / ".github/workflows/ci.yml").read_text())
    return {
        s["name"]: s["run"]
        .replace("pipx run", "uvx")
        .replace("origin/${BASE_REF}", "${BASE_REF}")
        for s in workflow["jobs"][job]["steps"]
        if "name" in s
    }


def _commit(project: Path, message: str, *paths: str) -> None:
    git(project, "add", *paths)
    git(project, "commit", "-m", message, "--no-verify")


def _add_side(crate: Path) -> None:
    """A module whose `if` only one test side reaches, on one line: every
    line runs, and only branch coverage tells the sides apart."""
    (crate / "src/side").mkdir(parents=True)
    (crate / "src/lib.rs").write_text("//! Tidy.\n\npub mod side;\n")
    (crate / "src/side.rs").write_text(_SIDE)
    (crate / "src/side/tests.rs").write_text(_SIDE_BELOW)


@pytest.mark.slow
def test_exhaustive_gate_catches_a_half_tested_rust_branch(
    tmp_path: Path, git_env: None
):
    """Decision 0028: diff-cover reads the branches cargo-llvm-cov records
    on the recipe's nightly."""
    answers = place_answers(tmp_path, "rust-cli")
    data = json.loads(answers.read_text())
    data["testing"]["exhaustive"] = True
    answers.write_text(json.dumps(data))
    install(tmp_path)
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    commit(tmp_path, principles, [])
    git(tmp_path, "branch", "-M", "main")
    git(tmp_path, "switch", "-c", "feature")
    steps = _ci_steps(tmp_path, "cli")
    coverage, diff = steps["test with coverage"], steps["diff coverage"]
    assert diff.endswith("--branch-coverage")
    env = {**os.environ, "BASE_REF": "main"}

    _add_side(tmp_path)
    _commit(tmp_path, "feat(cli): Add side", "src")
    done = _sh(coverage, tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "condition-coverage" in (tmp_path / "coverage.xml").read_text()
    # Every line ran, so only the untaken side of the `if` fails the gate.
    lines_only = _sh(diff.removesuffix(" --branch-coverage"), tmp_path, env)
    assert lines_only.returncode == 0, lines_only.stdout + lines_only.stderr
    done = _sh(diff, tmp_path, env)
    output = done.stdout + done.stderr
    assert done.returncode != 0, output
    assert "side.rs" in output, output

    (tmp_path / "src/side/tests.rs").write_text(_SIDE_BELOW + _SIDE_AT)
    _commit(tmp_path, "test(cli): Cover both sides", "src")
    assert _sh(coverage, tmp_path).returncode == 0
    done = _sh(diff, tmp_path, env)
    assert done.returncode == 0, done.stdout + done.stderr
    for step in ("format_check", "lint", "test"):
        command = principles["components"][0]["commands"][step]
        done = _sh(command, tmp_path)
        assert done.returncode == 0, f"{step}: {done.stdout}{done.stderr}"
    assert git(tmp_path, "status", "--porcelain") == ""


@pytest.mark.slow
def test_rust_workspace_monorepo_holds_its_gates(tmp_path: Path, git_env: None):
    """Two Rust components in one Cargo workspace beside a Python one, with
    exhaustive testing, on real tools."""
    answers = place_rust_monorepo(tmp_path, exhaustive=True)
    data = json.loads(answers.read_text())
    set_calls(data, {"cli": ["core"]})
    answers.write_text(json.dumps(data))
    install(tmp_path)
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)  # every component's commands, from setup on
    commit(tmp_path, principles, [])
    assert git(tmp_path, "status", "--porcelain") == ""
    tracked = git(tmp_path, "ls-files").splitlines()
    assert {"Cargo.toml", "Cargo.lock", "rust-toolchain.toml"} <= set(tracked)
    assert not [f for f in tracked if f.startswith("target/")]
    for member in ("cli", "core"):
        assert not (tmp_path / member / "Cargo.lock").exists()
        assert not (tmp_path / member / "target").exists()
        assert not (tmp_path / member / "rust-toolchain.toml").exists()
    by_name = {c["name"]: c for c in principles["components"]}
    cli, core = tmp_path / "cli", tmp_path / "core"
    env = {**os.environ, "BASE_REF": "main"}
    git(tmp_path, "branch", "-M", "main")
    git(tmp_path, "switch", "-c", "feature")

    def passes(name: str, step: str) -> None:
        command = by_name[name]["commands"][step]
        done = _sh(command, tmp_path / name)
        assert done.returncode == 0, f"{name} {step}: {done.stdout}{done.stderr}"

    def fails(name: str, step: str) -> str:
        done = _sh(by_name[name]["commands"][step], tmp_path / name)
        output = done.stdout + done.stderr
        assert done.returncode != 0, f"{name} {step}: {output}"
        return output

    # A branch covered on one side only fails the exhaustive gate.
    steps = _ci_steps(tmp_path, "core")
    coverage, diff = steps["test with coverage"], steps["diff coverage"]
    assert diff.endswith("--branch-coverage")
    (core / "src/side").mkdir(parents=True)
    (core / "src/lib.rs").write_text("//! Tidy's core.\n\npub mod side;\n")
    (core / "src/side.rs").write_text(_SIDE)
    (core / "src/side/tests.rs").write_text(_SIDE_BELOW)
    _commit(tmp_path, "feat(core): Add side", "core/src")
    done = _sh(coverage, core)
    assert done.returncode == 0, done.stdout + done.stderr
    report = (core / "coverage.xml").read_text()
    assert 'filename="core/src/side.rs"' in report  # paths from the repo root
    assert "condition-coverage" in report  # the nightly recorded branches
    # Every line ran, so only the untaken side of the `if` fails the gate.
    lines_only = _sh(diff.removesuffix(" --branch-coverage"), core, env)
    assert lines_only.returncode == 0, lines_only.stdout + lines_only.stderr
    done = _sh(diff, core, env)
    assert done.returncode != 0, done.stdout + done.stderr
    assert "side.rs" in done.stdout + done.stderr

    (core / "src/side/tests.rs").write_text(_SIDE_BELOW + _SIDE_AT)
    _commit(tmp_path, "test(core): Cover both sides", "core/src")
    assert _sh(coverage, core).returncode == 0
    done = _sh(diff, core, env)
    assert done.returncode == 0, done.stdout + done.stderr

    # One component depends on the other; every command still passes from
    # each folder, and the report of one leaves the other's files out.
    manifest = (cli / "Cargo.toml").read_text()
    assert "[dependencies]\n" in manifest
    (cli / "Cargo.toml").write_text(
        manifest.replace(
            "[dependencies]\n", '[dependencies]\ntidy-core = { path = "../core" }\n'
        )
    )
    (cli / "src/twice").mkdir(parents=True)
    (cli / "src/lib.rs").write_text("//! Tidy's command line.\n\npub mod twice;\n")
    (cli / "src/twice.rs").write_text(_TWICE)
    (cli / "src/twice/tests.rs").write_text(_TWICE_TEST)
    assert _sh(by_name["cli"]["commands"]["setup"], cli).returncode == 0
    _commit(tmp_path, "feat(cli): Add twice", "cli", "Cargo.lock")
    for name in ("cli", "core", "api"):
        for step in ("format_check", "lint", "typecheck", "structure", "test"):
            passes(name, step)
    steps = _ci_steps(tmp_path, "cli")
    assert _sh(steps["test with coverage"], cli).returncode == 0
    assert "core/src" not in (cli / "coverage.xml").read_text()
    done = _sh(steps["diff coverage"], cli, env)
    assert done.returncode == 0, done.stdout + done.stderr
    assert git(tmp_path, "status", "--porcelain") == ""

    # Each command covers only the member it runs in.
    saved = {f: f.read_bytes() for f in (core / "Cargo.toml", tmp_path / "Cargo.lock")}
    side = (core / "src/side.rs").read_text()
    (core / "src/side.rs").write_text(side.replace("pub fn side(", "pub fn  side("))
    fails("core", "format_check")
    passes("cli", "format_check")
    (core / "src/side.rs").write_text(
        side
        + '\n/// One.\n#[must_use]\npub fn one() -> u8 {\n    "1".parse().unwrap()\n}\n'
    )
    assert "clippy::unwrap_used" in fails("core", "lint")
    passes("cli", "lint")
    (core / "src/side.rs").write_text(side)
    assert _sh("cargo add itoa@1", core).returncode == 0
    assert "itoa" in fails("core", "structure")
    passes("cli", "structure")
    # R31 (component-edges): cli may call core, not core cli, which cargo takes
    # under dev-dependencies.
    (core / "Cargo.toml").write_bytes(saved[core / "Cargo.toml"])
    assert _sh("cargo add --dev --path ../cli", core).returncode == 0
    output = fails("core", "structure")
    assert "structure/unlisted-call: core depends on cli ([dev-dependencies]" in output
    assert "tidy-cli" in mise_run(tmp_path, "check:component:core").stdout
    passes("cli", "structure")
    for f, content in saved.items():
        f.write_bytes(content)
    assert git(tmp_path, "status", "--porcelain") == ""


_PRICE = """\
def price(cents: int) -> str:
    return f"{cents / 100:.2f}"
"""
_PRICE_TEST = """\
from leaf_lens_core.prices import price


def test_price():
    assert price(250) == "2.50"
"""
_ORDER = """\
import httpx
from leaf_lens_core.prices import price


def order(cents: int) -> str:
    return str(httpx.URL("https://shop.test", params={"total": price(cents)}))
"""
_ORDER_TEST = """\
from leaf_lens_api.orders import order


def test_order():
    assert order(250) == "https://shop.test?total=2.50"
"""


@pytest.mark.slow
def test_R31_python_members_import_each_other(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory, git_env: None
):
    """Two Python components in one uv workspace, `api` importing `core`, on
    real tools: from each one's folder, side by side, and in CI's jobs."""
    place_python_monorepo(tmp_path)
    install(tmp_path)
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    commit(tmp_path, principles, [])
    assert git(tmp_path, "status", "--porcelain") == ""
    tracked = git(tmp_path, "ls-files").splitlines()
    assert {"pyproject.toml", "uv.lock", ".python-version"} <= set(tracked)
    assert not [f for f in tracked if ".venv/" in f]
    api, core = tmp_path / "api", tmp_path / "core"
    for member in (api, core):
        assert not (member / "uv.lock").exists()
        assert not (member / ".venv").exists()
    git(tmp_path, "branch", "-M", "main")
    git(tmp_path, "switch", "-c", "feature")

    done = _sh("uv add ../core httpx", api)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "leaf-lens-core = { workspace = true }" in (
        (api / "pyproject.toml").read_text()
    )
    (core / "src/leaf_lens_core/prices.py").write_text(_PRICE)
    (core / "tests/test_prices.py").write_text(_PRICE_TEST)
    (api / "src/leaf_lens_api/orders.py").write_text(_ORDER)
    (api / "tests/test_orders.py").write_text(_ORDER_TEST)
    _commit(tmp_path, "feat(api): Add orders", "api", "core", "uv.lock")

    done = mise_run(tmp_path, "check:component:api")
    assert done.returncode == 0, done.stdout + done.stderr
    # core's checks leave what only api needs in the .venv they share: `mise
    # run check` runs the two components' checks at the same time.
    done = mise_run(tmp_path, "check:component:core")
    assert done.returncode == 0, done.stdout + done.stderr
    done = _sh(".venv/bin/python -c 'import httpx, leaf_lens_api'", tmp_path)
    assert done.returncode == 0, done.stderr
    done = mise_run(tmp_path, "check")
    assert done.returncode == 0, done.stdout + done.stderr
    assert git(tmp_path, "status", "--porcelain") == ""

    # A CI job has a fresh clone and installs one component.
    env = {**os.environ, "UV_LOCKED": "1", "BASE_REF": "main"}
    for name in ("core", "api"):
        clone = tmp_path_factory.mktemp(name) / "clone"
        git(tmp_path, "clone", "-q", str(tmp_path), str(clone))
        git(clone, "branch", "main", "origin/main")
        steps = _ci_steps(clone, name)
        assert steps["setup"].startswith("uv sync --inexact")
        for step, command in steps.items():
            done = _sh(command, clone / name, env)
            assert done.returncode == 0, f"{name} {step}: {done.stdout}{done.stderr}"
        report = (clone / name / "coverage.xml").read_text()
        assert f'filename="src/leaf_lens_{name}/' in report
        assert git(clone, "status", "--porcelain") == ""


@pytest.mark.slow
def test_R31_a_generated_project_fails_on_an_unlisted_import(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory, git_env: None
):
    """`api` calls `core`, and `core` starts to import `api`, which its own CI
    job doesn't install."""
    place_python_monorepo(tmp_path)
    install(tmp_path)
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    commit(tmp_path, principles, [])
    core = tmp_path / "core"
    done = _sh("uv sync", core)  # without --inexact: core alone, as in CI
    assert done.returncode == 0, done.stderr
    assert _sh("uv run python -c 'import leaf_lens_api'", core).returncode != 0

    # A fresh machine has uv's cache empty: setup fetches what the check needs.
    commands = principles["components"][1]["commands"]
    fresh = {**os.environ, "UV_CACHE_DIR": str(tmp_path_factory.mktemp("cache"))}
    done = _sh(commands["setup"], core, fresh)
    assert done.returncode == 0, done.stderr
    done = _sh(commands["structure"], core, {**fresh, "UV_OFFLINE": "1"})
    assert done.returncode == 0, done.stdout + done.stderr

    done = mise_run(tmp_path, "check:component:core")
    assert done.returncode == 0, done.stdout + done.stderr
    # The passing check says which folder it read.
    assert "core (src/leaf_lens_core/) calls only what" in done.stdout
    assert git(tmp_path, "status", "--porcelain") == ""

    report = core / "src/leaf_lens_core/report.py"
    report.write_text("from leaf_lens_api.orders import total\n\nprint(total)\n")
    for installed in (False, True):
        if installed:  # declared, so deptry passes and only the contract is left
            done = _sh("uv add ../api", core)
            assert done.returncode == 0, done.stderr
            assert _sh("uv run deptry .", core).returncode == 0
        done = _sh(commands["structure"], core)
        assert done.returncode == 1, done.stdout + done.stderr
        output = " ".join(done.stdout.split())  # the tool wraps the text
        assert "leaf_lens_core is not allowed to import leaf_lens_api:" in output
        assert "leaf_lens_core.report -> leaf_lens_api (l.1)" in output
        assert (
            "The architecture doesn't list this call: remove the import, or add the "
            "call with /alpha:update architecture (it refuses a cycle)."
        ) in output
    # mise stops at the first failing step: pyright, while total doesn't exist.
    (tmp_path / "api/src/leaf_lens_api/orders.py").write_text("total = 3\n")
    done = mise_run(tmp_path, "check:component:core")
    assert done.returncode != 0
    assert "leaf_lens_core.report -> leaf_lens_api (l.1)" in done.stdout + done.stderr


@pytest.mark.slow
def test_R31_a_typescript_import_of_an_unlisted_sibling_fails(
    tmp_path: Path, git_env: None
):
    """`web` and `web-admin` call `ui`, and `ui` starts to import them."""
    answers = place_typescript_monorepo(tmp_path, {"web": ["ui"], "web-admin": ["ui"]})
    # Its line in ui's contract is wider than Biome's limit, and Biome judges it.
    admin = "apps/customer-facing-storefront/administration-web"
    text = answers.read_text().replace('"apps/web-admin"', f'"{admin}"')
    answers.write_text(text)
    install(tmp_path)
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    web, ui = tmp_path / "apps/web", tmp_path / "packages/ui"
    for folder, name in ((web, "label"), (ui, "button"), (tmp_path / "shared", "own")):
        (folder / "src").mkdir(parents=True)
        (folder / f"src/{name}.ts").write_text(f'export const {name} = "x";\n')
        (folder / f"tests/{name}.test.ts").parent.mkdir(exist_ok=True)
    # Knip wants each file used: a test is an entry.
    for folder, imports in {
        web: ["../src/label.js", "../../../packages/ui/src/button.js"],
        ui: ["../src/button.js", "../../../shared/src/own.js"],
    }.items():
        test = 'import { expect, test } from "vitest";\n'
        names = [Path(path).stem for path in imports]
        pairs = sorted(zip(imports, names, strict=True), reverse=True)
        test += "".join(f'import {{ {n} }} from "{path}";\n' for path, n in pairs)
        test += '\ntest("values", () => {\n'
        test += "".join(f'  expect({n}).toBe("x");\n' for n in names) + "});\n"
        (folder / "tests/values.test.ts").write_text(test)
    commit(tmp_path, principles, [])
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "feat: Add a label")

    # A listed call and a file of no component pass, the contract's own format
    # and lint too.
    for name in ("web", "ui"):
        done = mise_run(tmp_path, f"check:component:{name}")
        assert done.returncode == 0, done.stdout + done.stderr
    assert git(tmp_path, "status", "--porcelain") == ""

    # The contracts repeat each other, which no pull request adding them can help.
    edges = git(tmp_path, "ls-files", "*/.component-edges.cjs").splitlines()
    assert len(edges) == 3
    git(tmp_path, "rm", "-q", "--cached", *edges)
    git(tmp_path, "commit", "-q", "-m", "chore: Drop the contracts")
    git(tmp_path, "add", *edges)
    git(tmp_path, "commit", "-q", "-m", "chore: Add the contracts")
    env = {**os.environ, "ALPHA_BASE": "HEAD~1"}
    done = _sh("mise run check:duplication", tmp_path, env)
    assert done.returncode == 0, done.stdout + done.stderr

    config = ui / "tsconfig.json"
    options = '"compilerOptions": {'
    alias = f'{options}\n    "paths": {{ "@web/*": ["../../apps/web/src/*"] }},'
    config.write_text(config.read_text().replace(options, alias))
    manifest = web / "package.json"
    exports = {".": {"types": "./src/label.ts", "default": "./dist/label.js"}}
    package = {**json.loads(manifest.read_text()), "exports": exports}
    manifest.write_text(json.dumps(package, indent=2) + "\n")
    done = _sh("pnpm add ../../apps/web", ui)
    assert done.returncode == 0, done.stdout + done.stderr
    structure = next(
        c["commands"]["structure"]
        for c in principles["components"]
        if c["name"] == "ui"
    )
    source = "../../../apps/web/src/label.js"
    bad = {
        "src/relative.ts": f'export {{ label }} from "{source}";\n',
        "src/typed.ts": f'export type Label = typeof import("{source}").label;\n',
        "src/dynamic.tsx": f'export const load = () => import("{source}");\n',
        "src/old.js": f'module.exports = require("{source}");\n',
        "src/alias.ts": 'export { label } from "@web/label.js";\n',
        # The package's build output isn't there: only its types say the file.
        "src/linked.ts": 'export { label } from "pico-trust-web";\n',
        "tests/bad.test.ts": f'import "{source}";\n',
    }
    for path, text in bad.items():
        (ui / path).write_text(text)
    done = _sh(structure, ui)
    assert done.returncode != 0
    found = re.findall(r"error ui-calls-web: (\S+) → (\S+)", done.stdout)
    assert sorted(found) == [(p, "../../apps/web/src/label.ts") for p in sorted(bad)]
    message = (
        "The architecture doesn't list this call: remove the import, or add the call "
        "with /alpha:update architecture (it refuses a cycle)."
    )
    assert " ".join(done.stdout.split()).count(message) == len(bad)
    assert "ui-calls-web-admin" not in done.stdout

    for path in bad:
        (ui / path).unlink()
    (web / "src/label.ts").rename(tmp_path / admin / "label.ts")
    (ui / "src/button.ts").write_text(
        f'export {{ label as button }} from "../../../{admin}/label.js";\n'
    )
    done = mise_run(tmp_path, "check:component:ui")
    assert done.returncode != 0
    output = done.stdout + done.stderr
    assert "error ui-calls-web-admin: src/button.ts" in output
    assert "ui-calls-web:" not in output


def packages_added(target: Path, answers: Path, *packages: Any) -> dict[str, Any]:
    """Bootstrap and commit the project, then list these packages of a component
    (add_packages) and update it; returns its principles."""
    install(target)
    path = target / "docs/alpha/principles.toml"
    principles = tomllib.loads(path.read_text())
    bootstrap(target, principles)
    commit(target, principles, [])
    data = json.loads(answers.read_text())
    add_packages(target, data, *packages)
    answers.write_text(json.dumps(data))
    install(target)
    return tomllib.loads(path.read_text())


@pytest.mark.slow
def test_R31_an_unlisted_package_import_fails(tmp_path: Path, git_env: None):
    """In a single Python component whose packages sit at its root, beside code
    of no package."""
    answers = place_answers(tmp_path, "python-ml-single")
    calls = {"billing": ["utils"], "orders": [], "utils": ["orders"]}
    packages_added(tmp_path, answers, "ml", calls)
    (tmp_path / "orders/total.py").write_text("TOTAL = 3\n")
    (tmp_path / "utils/money.py").write_text(
        "from orders.total import TOTAL as TOTAL\n"
    )
    (tmp_path / "billing/bill.py").write_text(
        "from utils.money import TOTAL as TOTAL\n"
    )
    # Not in a package, so it may import them all.
    (tmp_path / "report.py").write_text(
        "from billing.bill import TOTAL\nfrom orders import total\n\n"
        "print(TOTAL, total)\n"
    )
    done = mise_run(tmp_path, "check:component:ml")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "orders calls only what the architecture lists KEPT" in done.stdout

    (tmp_path / "billing/bill.py").write_text("TOTAL = 4\n")
    (tmp_path / "orders/total.py").write_text(
        "from billing.bill import TOTAL as TOTAL\n"
    )
    done = mise_run(tmp_path, "check:component:ml")
    assert done.returncode != 0
    output = " ".join((done.stdout + done.stderr).split())
    assert "orders is not allowed to import billing:" in output
    assert "orders.total -> billing.bill (l.1)" in output
    assert "add the call with /alpha:update architecture" in output


@pytest.mark.slow
def test_R31_an_unlisted_typescript_package_import_fails(tmp_path: Path, git_env: None):
    """However the import is written, but not of a folder whose name only starts
    the same, nor by code of no package."""
    answers = place_typescript_monorepo(tmp_path, {})
    data = json.loads(answers.read_text())
    data["architecture"]["contracts"] = {"format": "none", "paths": []}
    for entry in data["testing"]["components"]:
        entry["levels"] = ["unit"]
    answers.write_text(json.dumps(data))
    calls = {"src/order": ["src/orders"], "src/orders": ["src/c++"], "src/c++": []}
    # Biome breaks the contract's list of folders, as it is wider than a line.
    wide = "src/" + "x" * 60
    calls[wide] = []
    principles = packages_added(tmp_path, answers, "ui", calls, "index.ts")
    ui = tmp_path / "packages/ui"
    (ui / "src/c++/index.ts").write_text('export const kit = "x";\n')
    (ui / "src/orders/index.ts").write_text(
        'export { kit as all } from "../c++/index.js";\n'
    )
    (ui / "src/order/index.ts").write_text(
        'export { all as one } from "../orders/index.js";\n'
    )
    (ui / "src/index.ts").write_text('export { one } from "./order/index.js";\n')
    (ui / "tests/values.test.ts").write_text(
        'import { expect, test } from "vitest";\n'
        'import { one } from "../src/index.js";\n'
        f'import "../{wide}/index.js";\n\n'
        'test("values", () => {\n  expect(one).toBe("x");\n});\n'
    )
    done = mise_run(tmp_path, "check:component:ui")
    assert done.returncode == 0, done.stdout + done.stderr

    config = ui / "tsconfig.json"
    options = '"compilerOptions": {'
    alias = f'{options}\n    "paths": {{ "@/*": ["./src/*"] }},'
    config.write_text(config.read_text().replace(options, alias))
    source = "../order/index.js"
    bad = {
        "src/orders/bad.ts": f'export {{ one }} from "{source}";\n',
        "src/orders/bad.test.ts": f'import "{source}";\n',
        "src/c++/alias.ts": 'export { one } from "@/order/index.js";\n',
        "src/c++/typed.ts": f'export type One = typeof import("{source}").one;\n',
        # Through code of no package: not seen, as the contract's comment says.
        "src/c++/through.ts": 'export { one } from "../index.js";\n',
    }
    for path, text in bad.items():
        (ui / path).write_text(text)
    structure = next(
        c["commands"]["structure"]
        for c in principles["components"]
        if c["name"] == "ui"
    )
    done = _sh(structure, ui)
    assert done.returncode != 0
    found = re.findall(r"error (\S+)-calls-unlisted: (\S+) → (\S+)", done.stdout)
    assert sorted(found) == [
        (str(Path(p).parent), p, "src/order/index.ts")
        for p in sorted(bad)
        if "through" not in p
    ]

    # The rules of a folder that isn't there under its listed name match nothing.
    for path in bad:
        (ui / path).unlink()
    assert _sh(structure, ui).returncode == 0
    src = ui / "src"
    (src / "orders").rename(src / "gone")
    for change in ("gone", "link", "case"):
        if change == "link":
            (src / "orders").symlink_to("gone")
        if change == "case":
            (src / "orders").unlink()
            (src / "gone").rename(src / "Orders")
        done = _sh(structure, ui)
        assert done.returncode != 0, change
        assert (
            "src/orders isn't a folder of this name: put it back, or correct the "
            "architecture's list of packages."
        ) in done.stdout + done.stderr
