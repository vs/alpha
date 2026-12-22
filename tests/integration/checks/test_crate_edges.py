"""The crate check, on what cargo answers: a stand-in for cargo in the fast
suite, which may run without one, and cargo itself in the slow suite."""

import json
import os
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import crate_edges
import pytest
from helpers import git

SCRIPT = Path(__file__).parents[3] / "project-files" / "checks" / "crate_edges.py"
PRINCIPLES = 'not_code = ["core/examples"]\n' + "".join(
    f'\n[[components]]\nname = "{name}"\npath = "{path}"\n'
    for name, path in {"cli": "cli", "core": "core", "ui": "crates/ui"}.items()
)
UNLISTED = (
    "The architecture doesn't list this call: remove the dependency, or add the "
    "call with /alpha:update architecture (it refuses a cycle)."
)
WARNING = "warning: profiles for the non root package will be ignored"

Declared = Mapping[str, Any]
Crates = dict[str, tuple[str, list[Declared]]]
AsksCargo = Callable[[Path, Crates], str]


def package(folder: str) -> str:
    """A manifest's first five lines."""
    name = f"tidy-{Path(folder).name}"
    return f'[package]\nname = "{name}"\nversion = "0.1.0"\nedition = "2024"\n\n'


def dependency(name: str, path: str | None, **fields: str) -> Declared:
    """What cargo says of a dependency; `path` is from the repository's root."""
    blank = {"kind": None, "target": None, "rename": None}
    return {"name": name, "path": path, **blank, **fields}


def fake_cargo(bindir: Path, *does: str) -> str:
    """The PATH with a `cargo` that does what the shell lines say, once asked
    without the network, a toolchain install or the dependencies' own crates."""
    bindir.mkdir()
    exe = bindir / "cargo"
    asked = (
        '[ "$RUSTUP_AUTO_INSTALL $*" = '
        '"0 metadata --no-deps --offline --format-version 1" ] || exit 9'
    )
    exe.write_text("\n".join(["#!/bin/sh", asked, *does, ""]))
    exe.chmod(0o755)
    return f"{bindir}{os.pathsep}{os.environ['PATH']}"


@pytest.fixture(params=["answer", pytest.param("cargo", marks=pytest.mark.slow)])
def cargo(request: pytest.FixtureRequest, tmp_path: Path) -> AsksCargo:
    """Gives the PATH on which `cargo` answers for a repository's crates."""

    def answers(repo: Path, crates: Crates) -> str:
        if request.param == "cargo":
            return os.environ["PATH"]
        packages = [
            {
                "manifest_path": str(repo / folder / "Cargo.toml"),
                "dependencies": [
                    {**d, "path": d["path"] and str(repo / d["path"])} for d in declared
                ],
            }
            for folder, (_, declared) in crates.items()
        ]
        answer = tmp_path / "answer.json"
        answer.write_text(json.dumps({"packages": packages}) + "\n")
        return fake_cargo(tmp_path / "bin", f'echo "{WARNING}" >&2', f'cat "{answer}"')

    return answers


@pytest.fixture
def repo(tmp_path: Path, git_env: None) -> Path:
    r = tmp_path / "tidy up"
    (r / "docs/alpha").mkdir(parents=True)
    (r / "docs/alpha/principles.toml").write_text(PRINCIPLES)
    git(r, "init", "-q", "-b", "main")
    return r


def write(repo: Path, crates: Crates, workspace: bool = True) -> None:
    for folder, (manifest, _) in crates.items():
        (repo / folder / "src").mkdir(parents=True)
        (repo / folder / "src/lib.rs").write_text("")
        (repo / folder / "Cargo.toml").write_text(manifest)
    if workspace:
        (repo / "Cargo.toml").write_text(
            f'[workspace]\nresolver = "3"\nmembers = {json.dumps([*crates])}\n\n'
            "[workspace.dependencies]\n"
            'command = { package = "tidy-cli", path = "cli" }\n'
        )


def run(
    repo: Path, path: str, component: str, *unlisted: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), component, *unlisted],
        cwd=repo / component,
        env={**os.environ, "PATH": path},
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_R31_an_unlisted_crate_dependency_fails(repo: Path, cargo: AsksCargo):
    # Cargo takes a cycle through dev-dependencies.
    crates: Crates = {
        "cli": (
            package("cli") + '[dependencies]\ntidy-core = { path = "../core" }\n',
            [dependency("tidy-core", "core")],
        ),
        "core": (
            package("core")
            + "[features]\ntidy-cli = []\n\n[dev-dependencies]\n"
            + '# tidy-cli = "1"\ntidy-cli-args = "1"\n'
            + 'tidy-cli = { path = "../cli" }\n\n'
            + "[profile.dev]\nopt-level = 1\n",  # which cargo warns about
            [
                dependency("tidy-cli-args", None, kind="dev"),
                dependency("tidy-cli", "cli", kind="dev"),
            ],
        ),
    }
    write(repo, crates)
    path = cargo(repo, crates)
    done = run(repo, path, "core", "cli", "ui")
    assert (done.returncode, done.stdout, done.stderr) == (
        1,
        "core/Cargo.toml:12: structure/unlisted-call: core depends on cli "
        f"([dev-dependencies] tidy-cli). {UNLISTED}\n",
        "",
    )
    done = run(repo, path, "cli", "ui")
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


def test_R31_a_crate_without_dependencies_passes(repo: Path, cargo: AsksCargo):
    crates: Crates = {"cli": (package("cli"), []), "core": (package("core"), [])}
    write(repo, crates)
    done = run(repo, cargo(repo, crates), "core", "cli")
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


LINUX = 'cfg(any(unix, target_os = "linux"))'


@pytest.mark.parametrize(
    ("before", "after", "fields", "line", "named"),
    [
        (
            "",
            '[dependencies]\ntidy-cli = { path = "../cli", optional = true }\n',
            {},
            7,
            "[dependencies] tidy-cli",
        ),
        (
            "",
            '[build-dependencies]\n"tidy-cli" = { path = "../cli" }\n',
            {"kind": "build"},
            7,
            "[build-dependencies] tidy-cli",
        ),
        (
            "",
            "[target.'cfg(windows)'.dependencies]\n\n"
            "[target.'cfg(unix)'.dependencies]\n"
            'tidy-cli.path = "../cli"\n',
            {"target": "cfg(unix)"},
            9,
            "[target.'cfg(unix)'.dependencies] tidy-cli",
        ),
        (
            "",
            '[target."cfg(any(unix,target_os = \\"linux\\"))".dev-dependencies'
            '.tidy-cli] # tests\npath = "../cli"\n',
            {"kind": "dev", "target": LINUX},
            6,
            f"[target.'{LINUX}'.dev-dependencies] tidy-cli",
        ),
        (
            "",
            '[dependencies]\ncli = { package = "tidy-cli", path = "../cli" }\n',
            {"rename": "cli"},
            7,
            "[dependencies] cli",
        ),
        (
            "",
            "[dependencies]\ncommand.workspace = true\n",
            {"rename": "command"},
            7,
            "[dependencies] command",
        ),
        (
            '\ndependencies.tidy-cli.path = "../cli"\n',
            "",
            {},
            2,
            "[dependencies] tidy-cli",
        ),
        # No line starts with the dependency: the manifest's first is named.
        (
            '\ndependencies = { tidy-cli = { path = "../cli" } }\n',
            "",
            {},
            1,
            "[dependencies] tidy-cli",
        ),
    ],
)
def test_R31_every_kind_of_crate_dependency_is_read(
    repo: Path,
    cargo: AsksCargo,
    before: str,
    after: str,
    fields: dict[str, str],
    line: int,
    named: str,
):
    manifest = before + package("core") + after
    crates: Crates = {
        "cli": (package("cli"), []),
        "core": (manifest, [dependency("tidy-cli", "cli", **fields)]),
    }
    write(repo, crates)
    done = run(repo, cargo(repo, crates), "core", "cli")
    assert done.returncode == 1, done.stdout + done.stderr
    assert done.stdout.startswith(
        f"core/Cargo.toml:{line}: structure/unlisted-call: core depends on cli "
        f"({named}). "
    )


def test_R31_each_crate_of_a_component_is_read(repo: Path, cargo: AsksCargo):
    """A component's folder may hold several crates; a crate elsewhere, one of
    a registry and one of a not-code folder are no call of the component."""
    to_args = '[dependencies]\ntidy-args = { path = "../../cli/args" }\n'
    calls_cli = [dependency("tidy-args", "cli/args")]
    crates: Crates = {
        "cli/args": (package("args"), []),
        "core": (
            package("core") + "[dependencies]\n"
            'tidy-shared = { path = "../shared" }\n'
            'tidy-macros = { path = "macros" }\n'
            'tidy-ui = "1"\n',
            [
                dependency("tidy-shared", "shared"),
                dependency("tidy-macros", "core/macros"),
                dependency("tidy-ui", None),
            ],
        ),
        "core/examples": (package("examples") + to_args, calls_cli),
        "core/macros": (package("macros") + to_args, calls_cli),
        "shared": (package("shared") + to_args.replace("../../", "../"), calls_cli),
    }
    write(repo, crates)
    done = run(repo, cargo(repo, crates), "core", "cli", "ui")
    assert done.returncode == 1, done.stdout + done.stderr
    (finding,) = done.stdout.splitlines()
    assert finding.startswith("core/macros/Cargo.toml:7: structure/unlisted-call: ")


def test_R31_a_separate_crate_needs_no_sibling_on_disk(repo: Path, cargo: AsksCargo):
    crates: Crates = {
        "core": (
            package("core") + '[dependencies]\ntidy-ui = { path = "../crates/ui" }\n',
            [dependency("tidy-ui", "crates/ui")],
        )
    }
    write(repo, crates, workspace=False)
    done = run(repo, cargo(repo, crates), "core", "cli", "ui")
    assert done.returncode == 1, done.stdout + done.stderr
    assert "core/Cargo.toml:7: structure/unlisted-call: core depends on ui" in (
        done.stdout
    )


@pytest.mark.slow
def test_R31_cargo_names_what_it_cant_read(repo: Path):
    write(repo, {"core": (package("core") + "[dependencies\n", [])})
    done = run(repo, os.environ["PATH"], "core", "cli")
    assert done.returncode == 1
    assert "cargo can't list core's crates" in done.stderr
    assert "Cargo.toml:6:14" in done.stderr
    assert "Fix what it names, then run the check again." in done.stderr


@pytest.mark.parametrize(
    ("does", "problem"),
    [
        (["echo 'error: no such table' >&2", "exit 101"], "error: no such table"),
        (["echo 'nothing to see'"], "nothing to see"),
        # The manifest found belongs to no crate of the component.
        (["echo '{\"packages\":[]}'"], "holds no crate cargo knows"),
    ],
)
def test_R31_cargo_without_an_answer_fails(
    repo: Path, tmp_path: Path, does: list[str], problem: str
):
    write(repo, {"core": (package("core"), [])})
    done = run(repo, fake_cargo(tmp_path / "bin", *does), "core", "cli")
    assert done.returncode == 1 and problem in done.stderr
    assert "Fix " in done.stderr and "Traceback" not in done.stderr


def test_R31_a_missing_cargo_fails(repo: Path, tmp_path: Path):
    write(repo, {"core": (package("core"), [])})
    done = run(repo, str(tmp_path / "nowhere"), "core", "cli")
    assert done.returncode == 1
    assert "cargo is not installed" in done.stderr and "rustup.rs" in done.stderr


def test_R31_a_cargo_that_hangs_fails(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    write(repo, {"core": (package("core"), [])})
    monkeypatch.setenv("PATH", fake_cargo(tmp_path / "bin", "sleep 30"))
    monkeypatch.setattr(crate_edges, "CARGO_TIMEOUT", 0.2)
    monkeypatch.chdir(repo / "core")
    with pytest.raises(SystemExit, match=r"didn't finish in 0\.2 s"):
        crate_edges.main("core", ["cli"])


def test_R31_the_crate_check_needs_the_principles(repo: Path, tmp_path: Path):
    write(repo, {"core": (package("core"), [])})
    (repo / "docs/alpha/principles.toml").unlink()
    done = run(repo, os.environ["PATH"], "core", "cli")
    assert done.returncode == 1
    assert "docs/alpha/principles.toml is missing" in done.stderr
