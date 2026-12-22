import json
import os
import re
import secrets
import string
import subprocess
import sys
import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from helpers import (
    SCENARIOS,
    TODAY,
    add_packages,
    clone_component,
    place_answers,
    place_python_monorepo,
    place_rust_monorepo,
    place_typescript_monorepo,
    set_calls,
)

from alpha.answers import Answers, load_answers
from alpha.apply import locked_versions
from alpha.cli import PLUGIN_ROOT
from alpha.defaults import Source, load_defaults
from alpha.generate import GenerateError, render_project
from alpha.recipes import (
    ComponentEdges,
    Recipe,
    RecipeBook,
    component_checks,
    load_recipe,
)
from alpha.registry import load_registry
from alpha.render.ci import WORKFLOW
from alpha.render.component_edges import UNLISTED, unlisted_calls
from alpha.render.tooling import render_tooling
from alpha.repo_checks import repo_checks

SOURCE = Source(PLUGIN_ROOT, True)
D = load_defaults(SOURCE)
REGISTRY = load_registry(SOURCE)
SECRET_SCAN = PLUGIN_ROOT / "project-files" / "checks" / "secret_scan.py"
INSTA = "aqua:mitsuhiko/insta"


def answers(tmp_path: Path, name: str) -> Answers:
    data = json.loads((SCENARIOS / f"{name}.json").read_text())
    path = tmp_path / ".claude" / "alpha" / "project.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data))
    return load_answers(path)


def texts(tmp_path: Path, name: str) -> dict[str, str]:
    a = answers(tmp_path, name)
    return render_project(tmp_path, a, D, 2026, TODAY, registry=REGISTRY).texts


def mise(tmp_path: Path, name: str) -> dict[str, Any]:
    return tomllib.loads(texts(tmp_path, name)["mise.toml"])


def test_render_tooling_returns_the_tool_configs(tmp_path: Path):
    a = answers(tmp_path, "rust-cli")
    rendered = render_project(tmp_path, a, D, 2026, TODAY, registry=REGISTRY)
    checks = repo_checks(a, rendered.principles, REGISTRY)
    components = rendered.principles["components"]
    out = render_tooling(
        checks,
        REGISTRY,
        ["target/"],
        ["Cargo.lock"],
        components=components,
        book=a.book(),
        ci=True,
        pins={},
        diff_coverage=[],
    )
    assert set(out) == {
        "mise.toml",
        ".rumdl.toml",
        "_typos.toml",
        "lychee.toml",
        ".betterleaks.toml",
    }
    assert set(out) <= set(rendered.texts)
    typos = tomllib.loads(out["_typos.toml"])["files"]["extend-exclude"]
    assert "target/" in typos and "Cargo.lock" in typos


def test_mise_pins_registry_versions(tmp_path: Path):
    a = answers(tmp_path, "web-ts-plus-python-api")
    rendered = render_project(tmp_path, a, D, 2026, TODAY, registry=REGISTRY)
    checks = repo_checks(a, rendered.principles, REGISTRY)
    data = tomllib.loads(rendered.texts["mise.toml"])
    expected: dict[str, str] = {}
    for check in checks:
        if check.tool:
            pin = REGISTRY.tool(check.tool).pin
            assert pin is not None
            expected[pin.mise] = pin.version
    gate: dict[str, str] = {}  # its components have the diff coverage gate
    for tool in ("uv", "diff-cover"):
        pin = REGISTRY.tool(tool).pin
        assert pin is not None
        gate[pin.mise] = pin.version
    assert data["tools"] == {**expected, **gate}
    with_pins = render_tooling(
        checks,
        REGISTRY,
        [],
        [],
        components=rendered.principles["components"],
        book=a.book(),
        ci=True,
        pins={INSTA: "1.49.0"},
        diff_coverage=[],
    )
    tools = tomllib.loads(with_pins["mise.toml"])["tools"]
    assert tools == {**expected, "uv": gate["uv"], INSTA: "1.49.0"}
    typos = REGISTRY.tool("typos").pin
    assert typos is not None
    assert data["tools"]["typos"] == typos.version
    assert "check:typos" in data["tasks"]["ci"]["depends"]


def cargo_lock(folder: Path, insta: str | None) -> None:
    """A Cargo.lock as cargo writes it, locking insta at `insta` if given."""
    packages = [("demo", "0.1.0"), ("serde", "1.0.228")]
    if insta is not None:
        packages.append(("insta", insta))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Cargo.lock").write_text(
        "version = 4\n"
        + "".join(
            f'\n[[package]]\nname = "{name}"\nversion = "{version}"\n'
            for name, version in packages
        )
    )


def pinned(target: Path, a: Answers) -> dict[str, str]:
    """mise.toml's tools, rendered from the locks in `target`."""
    locked = locked_versions(target, a, D)
    out = render_project(target, a, D, 2026, TODAY, registry=REGISTRY, locked=locked)
    return tomllib.loads(out.texts["mise.toml"])["tools"]


def test_R47_insta_in_the_lock_pins_cargo_insta(tmp_path: Path):
    a = answers(tmp_path, "rust-cli")
    assert INSTA not in pinned(tmp_path, a)
    cargo_lock(tmp_path, None)
    assert INSTA not in pinned(tmp_path, a)
    cargo_lock(tmp_path, "1.49.0")
    assert pinned(tmp_path, a)[INSTA] == "1.49.0"
    (tmp_path / "Cargo.lock").write_text('[[package]\nname = "insta"\n')
    with pytest.raises(GenerateError) as raised:
        pinned(tmp_path, a)
    message = str(raised.value)
    assert message.startswith(f"{tmp_path / 'Cargo.lock'} isn't valid TOML: ")
    assert "; fix it or run cargo generate-lockfile, then run alpha update again" in (
        message
    )

    # Two crates with locks of their own pin the highest, compared as numbers.
    project = tmp_path / "two"
    two = load_answers(place_rust_monorepo(project, workspace=False))
    for core, cli, highest in (
        ("1.48.0", "1.49.0", "1.49.0"),
        ("1.10.0", "1.9.0", "1.10.0"),
    ):
        cargo_lock(project / "core", core)
        cargo_lock(project / "cli", cli)
        assert pinned(project, two)[INSTA] == highest


def test_R47_a_workspace_lock_pins_cargo_insta(tmp_path: Path):
    a = load_answers(place_rust_monorepo(tmp_path, workspace=True))
    cargo_lock(tmp_path / "cli", "1.40.0")  # a member's folder: not the lock
    assert INSTA not in pinned(tmp_path, a)
    cargo_lock(tmp_path, "1.49.0")
    assert pinned(tmp_path, a)[INSTA] == "1.49.0"


def rendered_with(folder: Path, change: dict[str, dict[str, Any]]) -> dict[str, str]:
    """web-ts-plus-python-api's files, with `change` merged into its answer
    areas."""
    data = json.loads((SCENARIOS / "web-ts-plus-python-api.json").read_text())
    for area, values in change.items():
        data[area] = {**data.get(area, {}), **values}
    path = folder / ".claude" / "alpha" / "project.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data))
    a = load_answers(path)
    return render_project(folder, a, D, 2026, TODAY, registry=REGISTRY).texts


def test_R33_diff_coverage_runs_from_mise(tmp_path: Path):
    diff_cover = REGISTRY.tool("diff-cover").pin
    uv = REGISTRY.tool("uv").pin
    assert diff_cover is not None and uv is not None
    out = rendered_with(tmp_path / "gated", {})
    data = tomllib.loads(out["mise.toml"])
    # mise's pipx backend installs with uv, or pipx: neither may be there. It
    # looks uv up by the `uv` key, which also overrides a global `uv` pin.
    assert data["tools"]["pipx:diff-cover"] == diff_cover.version == "11.0.1"
    assert data["tools"]["uv"] == uv.version
    tasks = data["tasks"]
    jobs = yaml.safe_load(out[WORKFLOW])["jobs"]
    for name, report in (("api", "coverage.xml"), ("web", "coverage/cobertura")):
        steps = {s.get("name"): s for s in jobs[name]["steps"]}
        task = tasks[f"coverage:diff:{name}"]
        assert task["dir"] == name
        coverage, diff = task["run"]
        assert coverage == steps["test with coverage"]["run"]
        assert diff.startswith(f"diff-cover {report}")
        assert diff.endswith(" --fail-under=80")
        # CI adds only its pinned runner and the pull request's base branch.
        assert steps["diff coverage"]["run"] == (
            f"pipx run diff-cover=={diff_cover.version} "
            '--compare-branch="origin/${BASE_REF}" ' + diff.removeprefix("diff-cover ")
        )
    assert tasks["coverage:diff"]["depends"] == [
        "coverage:diff:api",
        "coverage:diff:web",
    ]
    # CI runs diff coverage on a pull request only, so `check` leaves it out.
    assert not [t for t in tasks["check"]["depends"] if t.startswith("coverage:")]

    exhaustive = rendered_with(
        tmp_path / "exhaustive", {"testing": {"exhaustive": True}}
    )
    api = tomllib.loads(exhaustive["mise.toml"])["tasks"]["coverage:diff:api"]
    assert api["run"][1] == "diff-cover coverage.xml --fail-under=100 --branch-coverage"

    baselined = rendered_with(
        tmp_path / "baselined", {"adoption": {"baselines": ["test:api"]}}
    )
    tasks = tomllib.loads(baselined["mise.toml"])["tasks"]
    assert tasks["coverage:diff:api"]["run"][0] == (
        "python3 ../.claude/alpha/checks/ratchet.py test:api --coverage"
    )
    assert not tasks["coverage:diff:web"]["run"][0].startswith("python3")

    off = rendered_with(tmp_path / "off", {"testing": {"diff_coverage": 0}})
    data = tomllib.loads(off["mise.toml"])
    assert not [t for t in data["tasks"] if t.startswith("coverage:")]
    assert "pipx:diff-cover" not in data["tools"]


@pytest.mark.parametrize(
    ("name", "pinned"), [("python-ml-single", True), ("rust-cli", False)]
)
def test_R33_mise_can_install_vulture_without_diff_coverage(
    tmp_path: Path, name: str, pinned: bool
):
    a = answers(tmp_path, name)
    assert a.testing is not None
    a = replace(a, testing=replace(a.testing, diff_coverage=0, exhaustive=False))
    out = render_project(tmp_path, a, D, 2026, TODAY, registry=REGISTRY).texts
    tools = tomllib.loads(out["mise.toml"])["tools"]
    assert "pipx:diff-cover" not in tools
    assert ("pipx:vulture" in tools) is pinned
    assert ("uv" in tools) is pinned


def test_mise_tasks_install_no_global_tools(tmp_path: Path):
    # Otherwise `mise run` installs every missing tool of the user's global
    # config at each Stop and `mise run ci`.
    data = mise(tmp_path, "rust-cli")
    assert data["settings"] == {"task": {"run_auto_install": False}}


def test_mise_tasks_follow_the_catalog(tmp_path: Path):
    a = answers(tmp_path, "web-ts-plus-python-api")
    rendered = render_project(tmp_path, a, D, 2026, TODAY, registry=REGISTRY)
    checks = repo_checks(a, rendered.principles, REGISTRY)
    tasks = tomllib.loads(rendered.texts["mise.toml"])["tasks"]
    for check in checks:
        assert tasks[f"check:{check.id}"]["run"] == check.command
    assert tasks["ci"]["depends"] == [f"check:{c.id}" for c in checks if "pr" in c.runs]
    # The workflow runs the toolchain check as its own step, after the scans.
    assert tasks["scheduled"]["depends"] == [
        f"check:{c.id}" for c in checks if "schedule" in c.runs and c.id != "toolchain"
    ]
    assert "check:toolchain" in tasks
    assert "check:links-online" not in tasks["ci"]["depends"]
    assert "check:vulns" in tasks["scheduled"]["depends"]
    assert tasks["check"]["depends"] == [
        "ci",
        "check:component:api",
        "check:component:web",
    ]
    for c in rendered.principles["components"]:
        task = tasks[f"check:component:{c['name']}"]
        assert task["dir"] == c["path"]
        own = component_checks(c, a.book().get(c["stack"]))
        assert task["run"] == [check.command for check in own]


def run_toolchain(tmp_path: Path, outdated: str) -> subprocess.CompletedProcess[str]:
    """The toolchain task's command, with a stand-in mise printing `outdated`."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "mise").write_text(f"#!/bin/sh\ncat <<'EOF'\n{outdated}\nEOF\n")
    (bin_dir / "mise").chmod(0o755)
    command = mise(tmp_path, "rust-cli")["tasks"]["check:toolchain"]["run"]
    return subprocess.run(
        ["sh", "-c", command],
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"},
    )


def test_toolchain_check_says_how_to_bump_the_pins(tmp_path: Path):
    outdated = '{"typos": {"current": "1.52.0", "latest": "1.53.0"}}'
    done = run_toolchain(tmp_path, outdated)
    assert done.returncode == 1
    assert '"latest": "1.53.0"' in done.stdout
    assert (
        "Pinned tools have newer releases: run mise upgrade --bump --no-global "
        "and commit mise.toml (then rerun the checks)"
    ) in done.stdout


def test_toolchain_check_passes_when_current(tmp_path: Path):
    done = run_toolchain(tmp_path, "{}")
    assert done.returncode == 0
    assert "newer releases" not in done.stdout


def test_root_component_task_runs_at_the_root(tmp_path: Path):
    tasks = mise(tmp_path, "python-ml-single")["tasks"]
    assert tasks["check:component:ml"]["dir"] == "."
    assert "check:migrations" not in tasks
    assert "check:squawk" not in tasks


def test_repo_checks_skip_vendored_dirs(tmp_path: Path):
    out = texts(tmp_path, "web-ts-plus-python-api")
    typos = tomllib.loads(out["_typos.toml"])["files"]["extend-exclude"]
    rumdl = tomllib.loads(out[".rumdl.toml"])["global"]["exclude"]
    lychee = tomllib.loads(out["lychee.toml"])["exclude_path"]
    for globs in (typos, rumdl):
        assert "web/**/node_modules/" in globs
        assert "api/**/.venv/" in globs
        assert ".claude/alpha/state/" in globs
        assert "api/uv.lock" in globs
        assert "web/pnpm-lock.yaml" in globs
        assert not any(g.startswith("!") for g in globs)
    assert "CHANGELOG.md" in typos
    assert "CHANGELOG.md" not in rumdl

    # lychee takes regular expressions, matched against the file path.
    def skipped(path: str) -> bool:
        return any(re.search(rx, path) for rx in lychee)

    assert skipped("./web/node_modules/pkg/README.md")
    assert skipped("./web/src/node_modules/pkg/README.md")
    assert skipped("./api/.venv/lib/README.md")
    assert skipped("./.claude/alpha/state/notes.md")
    assert not skipped("./docs/architecture.md")
    assert not skipped("./web/README.md")
    assert not skipped("./CHANGELOG.md")


def betterleaks_skipped(config: str) -> Any:
    data = tomllib.loads(config)
    assert data["extend"] == {"useDefault": True}  # the default rules, extended
    (allowlist,) = data["allowlists"]
    paths: list[str] = allowlist["paths"]
    # betterleaks 1.10's re2 engine never matches through a `(?:$|/)` group.
    assert not any("(?:$|/)" in rx for rx in paths)

    def skipped(path: str) -> bool:
        return any(re.search(rx, path) for rx in paths)

    return skipped


def test_secrets_allowlist_holds_only_the_lockfiles(tmp_path: Path):
    # What git ignores never reaches betterleaks: secret_scan.py leaves it out.
    out = texts(tmp_path, "web-ts-plus-python-api")
    skipped = betterleaks_skipped(out[".betterleaks.toml"])
    assert skipped("api/uv.lock")
    assert skipped("web/pnpm-lock.yaml")
    for path in (".env", ".env.example", "api/uv.lock.md", "docs/x.md"):
        assert not skipped(path), path


def test_secrets_check_reads_the_config(tmp_path: Path):
    a = answers(tmp_path, "rust-cli")
    rendered = render_project(tmp_path, a, D, 2026, TODAY, registry=REGISTRY)
    tasks = tomllib.loads(rendered.texts["mise.toml"])["tasks"]
    pin = REGISTRY.tool("betterleaks").pin
    assert pin is not None
    assert tasks["check:secrets"]["run"] == (
        f"python3 .claude/alpha/checks/secret_scan.py {pin.command} "
        "--config .betterleaks.toml"
    )


@pytest.mark.slow
def test_real_betterleaks_passes_ignored_secrets_only(tmp_path: Path, git_env: None):
    project = tmp_path / "project"
    out = texts(tmp_path, "web-ts-plus-python-api")
    project.mkdir()
    (project / ".betterleaks.toml").write_text(out[".betterleaks.toml"])
    (project / ".gitignore").write_text(out[".gitignore"])
    key = "AKIA" + "".join(
        secrets.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567") for _ in range(16)
    )
    secret = "".join(
        secrets.choice(string.ascii_letters + string.digits) for _ in range(40)
    )
    leak = f"AWS_ACCESS_KEY_ID={key}\nAWS_SECRET_ACCESS_KEY={secret}\n"
    (project / ".superpowers/sdd").mkdir(parents=True)
    (project / ".superpowers/sdd/.gitignore").write_text("*\n")
    for rel in (
        ".env",
        "api/.env.local",
        "api/.venv/lib/x.py",
        ".superpowers/sdd/notes.md",
    ):
        (project / rel).parent.mkdir(parents=True, exist_ok=True)
        (project / rel).write_text(leak)
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    pin = REGISTRY.tool("betterleaks").pin
    assert pin is not None
    command = f"{pin.command} --config .betterleaks.toml".split()
    run = [
        sys.executable, str(SECRET_SCAN),
        "mise", "exec", f"{pin.mise}@{pin.version}", "--", *command,
    ]  # fmt: skip
    clean = subprocess.run(run, cwd=project, capture_output=True, text=True)
    assert clean.returncode == 0, clean.stdout + clean.stderr
    assert "no leaks found" in clean.stdout + clean.stderr
    (project / "docs").mkdir()
    (project / "docs/deploy.md").write_text(leak)
    found = subprocess.run(run, cwd=project, capture_output=True, text=True)
    assert found.returncode == pin.fails_with, found.stdout + found.stderr
    assert "leaks found: 1" in found.stdout + found.stderr


def test_R33_lychee_retries_rate_limited_links(tmp_path: Path):
    # readthedocs and github.com answer a weekly run from a shared runner with
    # 429 or 503 now and then; lychee's default (3 retries, 1 s apart) gives up.
    config = tomllib.loads(texts(tmp_path, "python-ml-single")["lychee.toml"])
    assert config["max_retries"] == 5
    assert config["retry_wait_time"] == 5


def test_root_component_excludes_match_any_depth(tmp_path: Path):
    out = texts(tmp_path, "python-ml-single")
    typos = tomllib.loads(out["_typos.toml"])["files"]["extend-exclude"]
    lychee = tomllib.loads(out["lychee.toml"])["exclude_path"]
    assert ".venv/" in typos
    assert any(re.search(rx, "./sub/.venv/x.md") for rx in lychee)
    assert not any(re.search(rx, "./venv.md") for rx in lychee)


def test_rumdl_skips_the_git_dir(tmp_path: Path):
    # rumdl 0.3.2 reads Markdown under .git/, where a full-track run keeps
    # its check trees (<git dir>/alpha/tmp/<slug>/); typos and lychee don't.
    out = texts(tmp_path, "rust-cli")
    assert ".git/" in tomllib.loads(out[".rumdl.toml"])["global"]["exclude"]


def test_rumdl_leaves_paragraph_length_alone(tmp_path: Path):
    # alpha writes one line per paragraph on purpose; headings and code
    # blocks keep the 80-column limit.
    text = texts(tmp_path, "rust-cli")[".rumdl.toml"]
    assert tomllib.loads(text)["MD013"] == {"paragraphs": False}
    assert "one line per paragraph" in text


def test_no_ci_wording_without_ci(tmp_path: Path):
    data = json.loads((SCENARIOS / "rust-cli.json").read_text())
    data["build"]["ci"] = "none"
    data["overrides"].append(
        {
            "principle": "build-hosting-upfront",
            "scope": "project",
            "change": "loosen",
            "params": {},
            "reason": "Checks run locally before each commit.",
        }
    )
    path = tmp_path / ".claude" / "alpha" / "project.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data))
    out = render_project(
        tmp_path, load_answers(path), D, 2026, TODAY, registry=REGISTRY
    )
    assert not re.search(r"\bCI\b", out.texts["mise.toml"])
    assert "CI runs" not in out.texts["CLAUDE.md"]
    assert "CI fails" not in out.texts["CLAUDE.md"]
    assert "commit what the generator writes with the change." in out.texts["CLAUDE.md"]
    tasks = tomllib.loads(out.texts["mise.toml"])["tasks"]
    assert tasks["ci"]["description"] == "Run the repository checks"
    assert "Run every check: `mise run check`." in out.texts["CLAUDE.md"]


def test_ci_wording_with_ci(tmp_path: Path):
    out = texts(tmp_path, "rust-cli")
    assert "(CI runs the same checks)" in out["CLAUDE.md"]
    assert "what CI runs on a pull request" in out["mise.toml"]
    assert "CI fails when checks change tracked files." in out["CLAUDE.md"]


CONTRACT = (
    "PYTHONPATH=src uv run --with import-linter==2.18 lint-imports --no-logo "
    "importlinter.toml && uv run deptry ."
)
CONTRACT_SETUP = (
    "uv sync --inexact && uv run --with import-linter==2.18 lint-imports --version"
)


def python_monorepo(
    tmp_path: Path, calls: dict[str, list[str]], **changes: Any
) -> dict[str, str]:
    """The rendered files of the Python components `api`, `core` and `tools`
    with these calls and top-level answers."""
    path = place_python_monorepo(tmp_path)
    data = json.loads(path.read_text())
    clone_component(data, "core", "tools", "libs/tools")
    set_calls(data, calls)
    data.update(changes)
    path.write_text(json.dumps(data))
    a = load_answers(path)
    return dict(render_project(tmp_path, a, D, 2026, TODAY, registry=REGISTRY).texts)


def structure_checks(out: dict[str, str]) -> dict[str, set[str]]:
    """Each component's structure command, wherever the project keeps it."""
    principles = tomllib.loads(out["docs/alpha/principles.toml"])
    tasks = tomllib.loads(out["mise.toml"])["tasks"]
    jobs = yaml.safe_load(out[WORKFLOW])["jobs"]
    return {
        c["name"]: {
            c["commands"]["structure"],
            *(r for r in tasks[f"check:component:{c['name']}"]["run"] if "deptry" in r),
            *(
                s["run"]
                for s in jobs[c["name"]]["steps"]
                if "deptry" in s.get("run", "")
            ),
        }
        for c in principles["components"]
    }


def test_R31_component_calls_become_contracts(tmp_path: Path):
    out = python_monorepo(tmp_path, {"api": ["core", "tools"]})
    assert tomllib.loads(out["core/importlinter.toml"]) == {
        "root_packages": ["leaf_lens_core"],
        "include_external_packages": True,
        "contracts": [
            {
                "name": "core (src/leaf_lens_core/) calls only what the "
                "architecture lists",
                "type": "forbidden",
                "source_modules": ["leaf_lens_core"],
                "forbidden_modules": ["leaf_lens_api", "leaf_lens_tools"],
                "allow_indirect_imports": True,
                "broken_contract_guidance": "The architecture doesn't list this "
                "call: remove the import, or add the call with /alpha:update "
                "architecture (it refuses a cycle).",
            }
        ],
    }
    tools = tomllib.loads(out["libs/tools/importlinter.toml"])["contracts"][0]
    assert tools["forbidden_modules"] == ["leaf_lens_api", "leaf_lens_core"]
    # api may import every sibling.
    assert "api/importlinter.toml" not in out
    assert structure_checks(out) == {
        "api": {"uv run deptry ."},
        "core": {CONTRACT},
        "tools": {CONTRACT},
    }
    log = out["docs/alpha/dependencies.md"].splitlines()
    assert [r.split(" | ")[1] for r in log if r.startswith("| import-linter |")] == [
        "core",
        "tools",
    ]
    assert [r.split(" | ")[1] for r in log if r.startswith("| uv_build |")] == [
        "api",
        "core",
        "tools",
    ]
    choices = next(
        line
        for line in out["CONTRIBUTING.md"].splitlines()
        if line.startswith("- python: ")
    )
    assert "deptry, uv_build, import-linter. Commands:" in choices
    # api runs the plain commands, core and tools those of a contract.
    for command in ("uv sync --inexact", CONTRACT_SETUP, "uv run deptry .", CONTRACT):
        assert choices.count(f"`{command}`") == 1
    comment = out["core/importlinter.toml"].split("\n\n")[0]
    assert "importlib" in comment and "__import__" in comment


@pytest.mark.parametrize(
    ("calls", "changes"),
    [
        ({}, {}),
        # Separate services: none is a package another could import.
        ({"api": ["core"]}, {"workspace": False}),
    ],
)
def test_R31_no_listed_call_no_contract(
    tmp_path: Path, calls: dict[str, list[str]], changes: dict[str, Any]
):
    out = python_monorepo(tmp_path, calls, **changes)
    assert not [path for path in out if path.endswith("importlinter.toml")]
    assert set().union(*structure_checks(out).values()) == {"uv run deptry ."}
    log = out["docs/alpha/dependencies.md"]
    assert "import-linter" not in log and "uv_build" not in log


def test_R31_a_baselined_structure_check_keeps_its_contract(tmp_path: Path):
    """The ratchet reads deptry's findings alone, so it stands in for deptry
    and not for the contract before it."""
    baselines = {"baselines": ["structure:core"]}
    out = python_monorepo(tmp_path, {"api": ["core"]}, adoption=baselines)
    ratchet = "python3 ../.claude/alpha/checks/ratchet.py structure:core"
    core = tomllib.loads(out["docs/alpha/principles.toml"])["components"][1]
    assert core["commands"]["structure"] == CONTRACT.replace("uv run deptry .", ratchet)


@pytest.mark.parametrize(
    ("calls", "workspace", "rust_edges", "unlisted"),
    [
        (
            {"cli": ["core"], "api": ["worker"]},
            True,
            True,
            {"core": ("cli",), "worker": ("api",)},
        ),
        # A stack with no listed call, and one whose recipe has no contracts.
        ({"api": ["worker"]}, True, True, {"worker": ("api",)}),
        (
            {"cli": ["core"], "api": ["worker"]},
            True,
            False,
            {"worker": ("api",)},
        ),
        # Separate crates still depend on each other by path.
        ({"cli": ["core"], "api": ["worker"]}, False, True, {"core": ("cli",)}),
    ],
)
def test_R31_each_stack_has_its_own_contracts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    calls: dict[str, list[str]],
    workspace: bool,
    rust_edges: bool,
    unlisted: dict[str, tuple[str, ...]],
):
    path = place_rust_monorepo(tmp_path, workspace)
    data = json.loads(path.read_text())
    clone_component(data, "api", "worker", "worker")
    set_calls(data, calls)
    path.write_text(json.dumps(data))
    a = load_answers(path)
    edges = ComponentEdges(setup="", check="crate-edges", why={})
    rust = replace(load_recipe("rust"), component_edges=edges if rust_edges else None)
    get = RecipeBook.get

    def patched(book: RecipeBook, stack: str) -> Recipe:
        return rust if stack == rust.stack else get(book, stack)

    monkeypatch.setattr(RecipeBook, "get", patched)
    assert unlisted_calls(a, D) == unlisted
    rendered = render_project(tmp_path, a, D, 2026, TODAY, registry=REGISTRY)
    commands = {c["name"]: c["commands"] for c in rendered.principles["components"]}
    assert commands["core"]["structure"] == (
        "crate-edges && cargo machete" if "core" in unlisted else "cargo machete"
    )
    assert commands["core"]["setup"] == commands["cli"]["setup"]
    # A recipe whose check reads no contract file gets none.
    files = [path for path in rendered.texts if path.endswith("importlinter.toml")]
    assert files == [f"{c}/importlinter.toml" for c in unlisted if c == "worker"]


EDGES_CHECK = (
    "pnpm depcruise --config .component-edges.cjs --output-type err-long . && "
    "pnpm knip && pnpm depcruise --config .dependency-cruiser.cjs ."
)
# As Biome formats it, or the component's format check fails.
UI_CONTRACT = r"""/** @type {import("dependency-cruiser").IConfiguration} */
module.exports = {
  forbidden: [
    {
      name: "ui-calls-web",
      severity: "error",
      comment:
        "UNLISTED",
      from: {},
      to: {
        path: "^\\.\\./\\.\\./apps/web/",
      },
    },
    {
      name: "ui-calls-web-admin",
      severity: "error",
      comment:
        "UNLISTED",
      from: {},
      to: {
        path: "^\\.\\./\\.\\./apps/web\\-admin/",
      },
    },
  ],
  options: {
    // A sibling's own imports are its own check's.
    doNotFollow: { path: "^\\.\\./" },
    // Only of this component: an import of a sibling's dist/ counts.
    exclude: {
      path: [
        "^(?!\\.\\./)(|.*/)(\\.[^/]+|node_modules|dist|build|coverage)/",
        "^(?!\\.\\./).*\\.config\\.m?ts$",
      ],
    },
    parser: "swc",
    tsPreCompilationDeps: true,
    tsConfig: { fileName: "tsconfig.json" },
    // Finds a linked sibling's file as tsc does, its build output or not.
    enhancedResolveOptions: {
      exportsFields: ["exports"],
      conditionNames: ["types", "import", "require", "node", "default"],
      mainFields: ["types", "main"],
    },
  },
};
""".replace("UNLISTED", UNLISTED)


def typescript_monorepo(
    tmp_path: Path, calls: dict[str, list[str]], **changes: Any
) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    """The rendered files of place_typescript_monorepo's components and a
    second Python one, `worker`, with these calls and top-level answers, and
    each component's commands."""
    path = place_typescript_monorepo(tmp_path, {})
    data = json.loads(path.read_text())
    clone_component(data, "api", "worker", "worker")
    set_calls(data, calls)
    data.update(changes)
    path.write_text(json.dumps(data))
    a = load_answers(path)
    out = render_project(tmp_path, a, D, 2026, TODAY, registry=REGISTRY)
    return out.texts, {c["name"]: c["commands"] for c in out.principles["components"]}


def contracts(out: dict[str, str]) -> set[str]:
    names = (".component-edges.cjs", "importlinter.toml")
    return {path for path in out if path.endswith(names)}


def test_R31_typescript_calls_become_path_rules(tmp_path: Path):
    out, commands = typescript_monorepo(tmp_path, {"web": ["ui", "web-admin"]})
    # web may import every sibling of its stack.
    assert contracts(out) == {
        "packages/ui/.component-edges.cjs",
        "apps/web-admin/.component-edges.cjs",
    }
    header, _, contract = out["packages/ui/.component-edges.cjs"].partition("/**")
    assert "/**" + contract == UI_CONTRACT
    assert all(line.startswith("// ") for line in header.splitlines())
    assert "vi.importActual" in header and "createRequire" in header
    admin = out["apps/web-admin/.component-edges.cjs"]
    assert re.findall(r'(?:name|path): ("\S+calls\S+"|"\^\S+/"),', admin) == [
        '"web-admin-calls-ui"',
        r'"^\\.\\./\\.\\./packages/ui/"',
        '"web-admin-calls-web"',
        r'"^\\.\\./web/"',
    ]
    template = PLUGIN_ROOT / "recipes/typescript/dependency-cruiser.cjs.tmpl"
    assert out["packages/ui/.dependency-cruiser.cjs"] == template.read_text()
    assert commands["ui"]["structure"] == EDGES_CHECK
    assert commands["ui"]["setup"] == "pnpm install"
    assert commands["web"]["structure"] == EDGES_CHECK.partition(" && ")[2]
    for file in ("mise.toml", WORKFLOW):
        assert out[file].count(EDGES_CHECK) == 2


def test_R31_a_typescript_rule_escapes_a_siblings_path(tmp_path: Path):
    path = place_typescript_monorepo(tmp_path, {"web": ["ui"]})
    data = json.loads(path.read_text())
    data["components"][1]["path"] = "libs/c++ {kit} (v1.0)/" + "x" * 40
    path.write_text(json.dumps(data))
    a = load_answers(path)
    out = render_project(tmp_path, a, D, 2026, TODAY, registry=REGISTRY).texts
    # Biome keeps a short key and its value on one line at any width.
    assert (
        r'        path: "^\\.\\./\\.\\./libs/c\\+\\+\\ \\{kit\\}\\ \\(v1\\.0\\)/'
        + "x" * 40
        + '/",\n'
    ) in out["packages/ui/.component-edges.cjs"]


@pytest.mark.parametrize(
    ("calls", "changes", "files"),
    [
        # The only calls are between stacks, or in the other one.
        ({"web": ["api"]}, {}, set[str]()),
        ({"api": ["worker"]}, {}, {"worker/importlinter.toml"}),
        (
            {"web": ["ui", "web-admin"], "api": ["worker"]},
            {},
            {
                "packages/ui/.component-edges.cjs",
                "apps/web-admin/.component-edges.cjs",
                "worker/importlinter.toml",
            },
        ),
        # Separate TypeScript services can still import each other by path.
        (
            {"web": ["ui", "web-admin"], "api": ["worker"]},
            {"workspace": False},
            {
                "packages/ui/.component-edges.cjs",
                "apps/web-admin/.component-edges.cjs",
            },
        ),
    ],
)
def test_R31_typescript_contracts_need_a_typescript_call(
    tmp_path: Path,
    calls: dict[str, list[str]],
    changes: dict[str, Any],
    files: set[str],
):
    out, commands = typescript_monorepo(tmp_path, calls, **changes)
    assert contracts(out) == files
    assert {name for name, c in commands.items() if "edges" in c["structure"]} == {
        Path(file).parent.name for file in files if file.endswith(".cjs")
    }
    for file in files:
        # No component of the other stack is named in a contract.
        others = r"\bapi\b|worker" if file.endswith(".cjs") else r"\bweb|\bui\b"
        assert not re.search(others, out[file])


def test_R31_a_baselined_typescript_component_keeps_its_contract(tmp_path: Path):
    checks = ["lint:ui", "typecheck:ui", "test:ui"]
    _, commands = typescript_monorepo(
        tmp_path, {"web": ["ui"]}, adoption={"baselines": checks}
    )
    assert commands["ui"]["structure"] == EDGES_CHECK
    ratchet = "python3 ../../.claude/alpha/checks/ratchet.py "
    assert [commands["ui"][c.partition(":")[0]] for c in checks] == [
        ratchet + check for check in checks
    ]


def packaged(
    tmp_path: Path,
    answers: Path,
    component: str,
    calls: dict[str, list[str]],
    **changes: Any,
) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    """The rendered files of these answers with the component's packages, and
    each component's commands."""
    data = json.loads(answers.read_text())
    data.update(changes)
    add_packages(tmp_path, data, component, calls)
    answers.write_text(json.dumps(data))
    a = load_answers(answers)
    out = render_project(tmp_path, a, D, 2026, TODAY, registry=REGISTRY)
    return out.texts, {c["name"]: c["commands"] for c in out.principles["components"]}


def forbidden(contract: str) -> dict[tuple[str, ...], list[str]]:
    return {
        tuple(c["source_modules"]): c["forbidden_modules"]
        for c in tomllib.loads(contract)["contracts"]
    }


def test_R31_package_calls_become_contracts(tmp_path: Path):
    place = place_python_monorepo(tmp_path)
    module = "src/leaf_lens_core/"
    calls = {
        f"{module}billing": [f"{module}utils"],
        f"{module}orders": [],
        f"{module}utils": [f"{module}orders"],
    }
    out, _ = packaged(tmp_path, place, "core", calls)
    core = out["core/importlinter.toml"]
    assert tomllib.loads(core)["root_packages"] == ["leaf_lens_core"]
    assert forbidden(core) == {
        ("leaf_lens_core",): ["leaf_lens_api"],
        ("leaf_lens_core.billing",): ["leaf_lens_core.orders"],
        ("leaf_lens_core.orders",): ["leaf_lens_core.billing", "leaf_lens_core.utils"],
        ("leaf_lens_core.utils",): ["leaf_lens_core.billing"],
    }
    billing = tomllib.loads(core)["contracts"][1]
    assert billing == {
        "name": "src/leaf_lens_core/billing calls only what the architecture lists",
        "type": "forbidden",
        "source_modules": ["leaf_lens_core.billing"],
        "forbidden_modules": ["leaf_lens_core.orders"],
        "allow_indirect_imports": True,
        "broken_contract_guidance": UNLISTED,
    }
    comment = core.split("\n\n")[0]
    assert "main.py" in comment and "does not exist" in comment
    assert "correct the architecture's list" in " ".join(comment.split("\n# "))
    assert "/alpha:" not in comment
    # api may import its only sibling and has no packages.
    assert "api/importlinter.toml" not in out


@pytest.mark.parametrize(
    ("calls", "roots", "contract"),
    [
        (
            {"billing": ["utils"], "orders": [], "utils": ["orders"]},
            ["billing", "orders", "utils"],
            {
                ("billing",): ["orders"],
                ("orders",): ["billing", "utils"],
                ("utils",): ["billing"],
            },
        ),
        # src/ is no package: each folder in it is a top one.
        (
            {"src/billing/deep": [], "src/orders": ["src/billing/deep"]},
            ["billing", "orders"],
            {("billing.deep",): ["orders"]},
        ),
    ],
)
def test_R31_a_single_python_component_checks_its_packages(
    tmp_path: Path,
    calls: dict[str, list[str]],
    roots: list[str],
    contract: dict[tuple[str, ...], list[str]],
):
    path = place_answers(tmp_path, "python-ml-single")
    out, commands = packaged(tmp_path, path, "ml", calls)
    assert tomllib.loads(out["importlinter.toml"])["root_packages"] == roots
    assert forbidden(out["importlinter.toml"]) == contract
    assert commands["ml"]["structure"] == CONTRACT
    assert commands["ml"]["setup"] == CONTRACT_SETUP.replace(" --inexact", "")
    assert structure_checks(out) == {"ml": {CONTRACT}}
    assert "| import-linter | ml |" in out["docs/alpha/dependencies.md"]
    assert CONTRACT in out["CONTRIBUTING.md"]


def test_R31_separate_services_still_check_their_packages(tmp_path: Path):
    path = place_python_monorepo(tmp_path)
    calls = {"billing": [], "orders": ["billing"]}
    out, commands = packaged(tmp_path, path, "core", calls, workspace=False)
    assert forbidden(out["core/importlinter.toml"]) == {("billing",): ["orders"]}
    assert contracts(out) == {"core/importlinter.toml"}
    assert commands["api"]["structure"] == "uv run deptry ."


def test_R31_typescript_packages_become_path_rules(tmp_path: Path):
    path = place_typescript_monorepo(tmp_path, {"web": ["ui"], "web-admin": ["ui"]})
    calls = {"src/order": ["src/c++"], "src/orders": [], "src/c++": ["src/orders"]}
    out, commands = packaged(tmp_path, path, "ui", calls)
    contract = out["packages/ui/.component-edges.cjs"]
    rules = contract.partition("forbidden: [\n")[2].partition("\n  ],")[0]
    assert rules.count("severity") == 5  # two siblings, three packages
    assert (
        r"""    {
      name: "src/order-calls-unlisted",
      severity: "error",
      comment:
        "UNLISTED",
      from: {
        path: "^src/order/",
      },
      to: {
        path: "^(src/orders)/",
      },
    },
""".replace("UNLISTED", UNLISTED)
        in rules
    )
    assert re.findall(r'        path: "(\^\S*src\S+)",', rules) == [
        "^src/order/",
        "^(src/orders)/",
        "^src/orders/",
        r"^(src/order|src/c\\+\\+)/",
        r"^src/c\\+\\+/",
        "^(src/order)/",
    ]
    header = contract.partition("/**")[0]
    assert "src/index.ts" in header and "this component, its tests included" in header
    assert "own dist/" in header and "folder is gone" not in header
    assert 'const folders = ["src/order", "src/orders", "src/c++"];\nfor (' in contract
    # Purge can't clean a comment that names alpha's command.
    assert "/alpha:" not in header
    assert commands["ui"]["structure"] == EDGES_CHECK

    # Packages alone, with no sibling to forbid.
    data = json.loads(path.read_text())
    set_calls(data, {})
    data["architecture"]["contracts"] = {"format": "none", "paths": []}
    for entry in data["testing"]["components"]:
        entry["levels"] = ["unit"]
    path.write_text(json.dumps(data))
    calls["src/order"] += ["src/orders"]  # every other one, so it needs no rule
    out, commands = packaged(tmp_path, path, "ui", calls)
    assert contracts(out) == {"packages/ui/.component-edges.cjs"}
    alone = out["packages/ui/.component-edges.cjs"]
    assert "folders" not in out["packages/ui/.dependency-cruiser.cjs"]
    assert "ui-calls-web" not in alone and alone.count("severity") == 2
    assert "tests included" not in alone.partition("/**")[0]
    assert commands["ui"]["structure"] == EDGES_CHECK
