"""alpha baseline show, capture and tighten, and bootstrap's capture, on a
project whose check is a fake tool."""

import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
from helpers import (
    PLUGIN_ROOT,
    complex_function,
    git,
    kit_ruff,
    run_cli,
    shell_recipe,
)

from alpha.baseline import baseline_file, ratchet
from alpha.generate import GenerateError, bootstrap
from alpha.principles import render_principles
from alpha.recipes import load_recipe
from alpha.records import INSTALLED_JSON

FAKE = """\
import pathlib, re, sys
found = 0
for path in sorted(pathlib.Path(sys.argv[1]).rglob("*.py")):
    for n, line in enumerate(path.read_text().splitlines(), 1):
        if "BAD" in line:
            named = re.search(r"BAD:(\\w+)", line)
            print(f"{path.as_posix()}:{n}: {named[1] if named else 'E1'} bad")
            found += 1
sys.exit(1 if found else 0)
"""
PATTERN = r"^(?P<file>[^:\s]+):\d+: (?P<rule>[A-Z]+\d+)"
CHECK = "lint:api"
BASELINE = ".claude/alpha/baselines/lint.api.json"


def typos_pattern() -> str:
    tools = tomllib.loads((PLUGIN_ROOT / "registry" / "tools.toml").read_text())
    return tools["tools"]["typos"]["pin"]["baseline"]["pattern"]


def exceptions(root: Path, *rows: str) -> None:
    (root / "CONTRIBUTING.md").write_text(
        "# Contributing\n\n## Exceptions\n\n| Path | Check | Reason |\n"
        "|---|---|---|\n" + "".join(f"{row}\n" for row in rows)
    )


def _project(tmp_path: Path, components: list[dict[str, Any]] | None = None) -> Path:
    root = tmp_path / "proj"
    for name, folder in (("ratchet.py", "checks"), ("_common.py", "hooks")):
        src = PLUGIN_ROOT / "project-files" / folder / name
        dest = root / ".claude" / "alpha" / folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, dest)
    (root / "bin").mkdir()
    (root / "bin" / "fake.py").write_text(FAKE)
    (root / "api" / "src").mkdir(parents=True)
    (root / "api" / "src" / "app.py").write_text("a = 'BAD'\nb = 'BAD'\n")
    (root / "docs" / "alpha").mkdir(parents=True)
    entry = {
        "id": CHECK,
        "dir": "api",
        "command": "python3 ../bin/fake.py src",
        "pattern": PATTERN,
    }
    principles = {"components": components or [], "baselines": [entry]}
    (root / "docs" / "alpha" / "principles.toml").write_text(
        render_principles(principles)
    )
    git(root, "init", "-q", "-b", "main")
    return root


def _counts(root: Path) -> dict[str, dict[str, int]]:
    return json.loads((root / BASELINE).read_text())["counts"]


def test_show_before_and_after_capture(tmp_path: Path):
    root = _project(tmp_path)
    shown = run_cli("baseline", "show", str(root))
    assert shown.returncode == 0
    assert f"{CHECK}: not captured. Run alpha baseline capture" in shown.stdout
    assert run_cli("baseline", "capture", str(root), "--all").returncode == 0
    shown = run_cli("baseline", "show", str(root), "--json")
    [row] = json.loads(shown.stdout)
    assert row == {
        "check": CHECK,
        "captured": True,
        "total": 2,
        "files": 1,
        "rules": {"E1": 2},
    }


def test_capture_all_creates_missing_only(tmp_path: Path):
    root = _project(tmp_path)
    (root / BASELINE).parent.mkdir(parents=True)
    (root / BASELINE).write_text(json.dumps({"check": CHECK, "counts": {}}))
    done = run_cli("baseline", "capture", str(root), "--all")
    assert done.returncode == 0
    assert "Every baselined check is captured." in done.stdout
    assert _counts(root) == {}


def test_capture_growth_needs_an_exceptions_row(tmp_path: Path):
    root = _project(tmp_path)
    assert run_cli("baseline", "capture", str(root), "--check", CHECK).returncode == 0
    (root / "api" / "src" / "app.py").write_text("a = 'BAD'\nb = 'BAD'\nc = 'BAD'\n")
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 1
    assert "would grow its baseline" in done.stderr
    assert "api/src/app.py E1: 3 now, 2 in the baseline" in done.stderr
    assert _counts(root) == {"api/src/app.py": {"E1": 2}}  # left as it was
    assert "Exceptions table in CONTRIBUTING.md" in done.stderr
    exceptions(root, "| `api/src/app.py` | `typos` | Another check. |")
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 1 and f"`{CHECK}`" in done.stderr
    assert _counts(root) == {"api/src/app.py": {"E1": 2}}
    exceptions(root, f"| `api/src/app.py` | `{CHECK}` | The third one is wanted. |")
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 0, done.stderr
    assert _counts(root) == {"api/src/app.py": {"E1": 3}}


def _findings(root: Path, **rules: int) -> None:
    """api/src/app.py with that many findings of each rule."""
    (root / "api" / "src" / "app.py").write_text(
        "".join(f"x = 'BAD:{rule}'\n" * n for rule, n in rules.items())
    )


def _installed(root: Path, version: str) -> None:
    """The install record of a project on that kit version."""
    (root / INSTALLED_JSON).write_text(json.dumps({"kit_version": version}))


def _commit(root: Path) -> None:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "chore: Change")


def _captured(root: Path, check: str = CHECK) -> None:
    """The check's baseline and kit 1.0.0 on main, with a branch off it."""
    done = run_cli("baseline", "capture", str(root), "--check", check)
    assert done.returncode == 0, done.stderr
    _installed(root, "1.0.0")
    _commit(root)
    git(root, "switch", "-q", "-c", "feature")


def test_R3_capture_takes_a_rule_a_kit_update_turns_on(tmp_path: Path, git_env: None):
    root = _project(tmp_path)
    _findings(root, E501=2)
    _captured(root)
    _installed(root, "1.1.0")
    _findings(root, E501=2, C901=3)
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 0, done.stderr
    assert _counts(root) == {"api/src/app.py": {"C901": 3, "E501": 2}}


@pytest.mark.parametrize(
    ("start", "now"),
    [
        ('{"kit_version": "1.0.0"}', '{"kit_version": "1.0.0"}'),
        (None, '{"kit_version": "1.0.0"}'),  # an adoption's own branch
        ("not json", '{"kit_version": "1.0.0"}'),
        ("[]", '{"kit_version": "1.0.0"}'),
        ('{"kit_version": 1}', '{"kit_version": "1.0.0"}'),
        ('{"kit_version": "1.0.0"}', None),
        ('{"kit_version": "1.0.0"}', "not json"),
        ('{"kit_version": "1.0.0"}', "{}"),
    ],
)
def test_R3_capture_refuses_a_clean_rules_finding_without_an_update(
    tmp_path: Path, git_env: None, start: str | None, now: str | None
):
    root = _project(tmp_path)
    record = root / INSTALLED_JSON
    _findings(root, E501=2)
    assert run_cli("baseline", "capture", str(root), "--check", CHECK).returncode == 0
    if start is not None:
        record.write_text(start)
    _commit(root)
    git(root, "switch", "-q", "-c", "feature")
    record.unlink(missing_ok=True)
    if now is not None:
        record.write_text(now)
    _findings(root, E501=2, C901=1)
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 1
    assert "api/src/app.py C901: 1 now, 0 in the baseline" in done.stderr
    assert _counts(root) == {"api/src/app.py": {"E501": 2}}


def test_R3_capture_refuses_a_clean_rules_finding_before_any_commit(tmp_path: Path):
    root = _project(tmp_path)
    _installed(root, "1.0.0")
    _findings(root, E501=2)
    assert run_cli("baseline", "capture", str(root), "--check", CHECK).returncode == 0
    _findings(root, E501=2, C901=1)
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 1
    assert "C901: 1 now, 0 in the baseline" in done.stderr


def test_R3_capture_on_main_takes_a_rule_until_the_update_is_committed(
    tmp_path: Path, git_env: None
):
    root = _project(tmp_path)
    _findings(root, E501=2)
    _captured(root)
    git(root, "switch", "-q", "main")
    _installed(root, "1.1.0")
    _findings(root, E501=2, C901=1)
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 0, done.stderr
    _commit(root)
    _findings(root, E501=2, C901=1, F821=1)
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 1
    assert "F821: 1 now, 0 in the baseline" in done.stderr


def test_R3_capture_still_refuses_growth_of_a_baselined_rule(
    tmp_path: Path, git_env: None
):
    root = _project(tmp_path)
    _findings(root, E501=2)
    _captured(root)
    _installed(root, "1.1.0")
    _findings(root, E501=3, C901=3)
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 1
    assert "would grow its baseline" in done.stderr
    assert "api/src/app.py E501: 3 now, 2 in the baseline" in done.stderr
    assert "C901" not in done.stderr  # a new rule isn't growth
    assert _counts(root) == {"api/src/app.py": {"E501": 2}}  # left as it was
    # A rule another file has is baselined too: a new file of it is growth.
    (root / "api" / "src" / "other.py").write_text("x = 'BAD:E501'\n")
    _findings(root, E501=2)
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 1
    assert "api/src/other.py E501: 1 now, 0 in the baseline" in done.stderr


@pytest.mark.parametrize(
    ("check", "output", "pattern"),
    [
        (
            "test:api",
            "FAILED {file}::{found}",
            load_recipe("python").baselines["test"].pattern,
        ),
        (
            "typos",
            "{file}:1:1: error: `{found}` should be `x`",
            typos_pattern(),
        ),
        ("unheard-of", "{file}:1: {found}", r"^(?P<file>[^:]+):1: (?P<rule>\w+)"),
    ],
)
def test_R3_capture_refuses_a_new_finding_that_names_no_rule(
    tmp_path: Path, git_env: None, check: str, output: str, pattern: str
):
    root = _project(tmp_path)
    entry = {"id": check, "dir": ".", "command": "cat found.txt", "pattern": pattern}
    (root / "docs/alpha/principles.toml").write_text(
        render_principles({"components": [], "baselines": [entry]})
    )

    def found(*names: str) -> None:
        lines = [output.format(file=f"{name}.py", found=name) for name in names]
        (root / "found.txt").write_text("\n".join(lines))

    found("test_old")
    _captured(root, check)  # the first capture takes everything
    _installed(root, "1.1.0")
    found("test_old", "test_new")
    done = run_cli("baseline", "capture", str(root), "--check", check)
    assert done.returncode == 1
    assert "would grow its baseline" in done.stderr
    assert "test_new.py" in done.stderr


def test_R3_capture_refuses_a_linters_finding_without_a_rule(
    tmp_path: Path, git_env: None
):
    root = _project(tmp_path)
    data = _principles(root)
    data["baselines"][0]["pattern"] = PATTERN + "?"
    (root / "docs/alpha/principles.toml").write_text(render_principles(data))
    _findings(root, E501=2)
    _captured(root)
    _installed(root, "1.1.0")
    _findings(root, E501=2, nameless=1)
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 1
    assert "api/src/app.py -: 1 now, 0 in the baseline" in done.stderr


@pytest.mark.parametrize("version", ["1.0.0", "1.1.0"])
def test_R3_capture_refuses_a_rule_fixed_on_the_branch(
    tmp_path: Path, git_env: None, version: str
):
    # The pull request check compares with where the branch started.
    root = _project(tmp_path)
    _findings(root, E501=2)
    _captured(root)
    _installed(root, version)
    _findings(root)
    assert run_cli("baseline", "tighten", str(root)).returncode == 0
    assert _counts(root) == {}
    _findings(root, E501=4, C901=1)
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 1
    assert "api/src/app.py E501: 4 now, 0 in the baseline" in done.stderr
    assert ("C901" in done.stderr) == (version == "1.0.0")
    assert _counts(root) == {}


def test_R3_capture_refuses_an_unreadable_start(tmp_path: Path, git_env: None):
    root = _project(tmp_path)
    path = root / BASELINE
    path.parent.mkdir(parents=True)
    path.write_text("not a baseline")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "chore: Start")
    git(root, "switch", "-q", "-c", "feature")
    path.write_text(json.dumps({"check": CHECK, "counts": {}}))
    old = path.read_bytes()
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 1
    assert f"{BASELINE} can't be read where this branch started" in done.stderr
    assert path.read_bytes() == old


def test_capture_unknown_check(tmp_path: Path):
    root = _project(tmp_path)
    done = run_cli("baseline", "capture", str(root), "--check", "typos")
    assert done.returncode == 1 and f"baselined: {CHECK}" in done.stderr


@pytest.mark.parametrize("command", ["show", "tighten"])
def test_a_folder_without_principles_exits_1(tmp_path: Path, command: str):
    done = run_cli("baseline", command, str(tmp_path))
    assert done.returncode == 1
    message = f"{tmp_path}/docs/alpha/principles.toml can't be read "
    assert done.stderr.startswith(message)


def test_R3_the_ratchet_only_tightens(tmp_path: Path):
    root = _project(tmp_path)
    run_cli("baseline", "capture", str(root), "--all")
    done = run_cli("baseline", "tighten", str(root))
    assert done.returncode == 0
    assert "Every baseline already matches" in done.stdout
    (root / "api" / "src" / "app.py").write_text("a = 'BAD'\n")
    done = run_cli("baseline", "tighten", str(root), env={"CI": "true"})
    assert done.returncode == 0, done.stderr  # tightening never runs frozen
    assert f"tightened: {BASELINE} (commit it)" in done.stdout
    assert _counts(root) == {"api/src/app.py": {"E1": 1}}


def test_R19_complexity_findings_only_fall(tmp_path: Path):
    root = _project(tmp_path)
    api = root / "api"
    reader = load_recipe("python").baselines["lint"]
    ruff = kit_ruff(api)
    entry = {
        "id": CHECK,
        "dir": "api",
        "command": reader.command.replace("uv run ruff check", ruff),
        "file_command": reader.file_command.replace("uv run ruff check", ruff),
        "pattern": reader.pattern,
    }
    (root / "docs/alpha/principles.toml").write_text(
        render_principles({"components": [], "baselines": [entry]})
    )

    def ratchet_check(
        functions: tuple[str, ...], *options: str
    ) -> subprocess.CompletedProcess[str]:
        """The lint check on an `a.py` of these complex functions."""
        (api / "a.py").write_text("\n\n".join(map(complex_function, functions)))
        script = root / ".claude/alpha/checks/ratchet.py"
        return subprocess.run(
            [sys.executable, str(script), CHECK, *options],
            cwd=api,
            capture_output=True,
            text=True,
        )

    assert ratchet_check(("one", "two")).returncode == 2  # nothing captured yet
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 0, done.stderr
    assert _counts(root) == {"api/a.py": {"C901": 2}}
    # The route post-edit takes on a baselined component: one file.
    done = ratchet_check(("one", "two", "three"), "--file", "a.py")
    assert done.returncode == 1
    assert "api/a.py C901: 3 now, 2 in the baseline" in done.stderr
    assert "`three` is too complex" in done.stderr
    assert _counts(root) == {"api/a.py": {"C901": 2}}
    done = ratchet_check(("one",))
    assert done.returncode == 0, done.stderr
    assert _counts(root) == {"api/a.py": {"C901": 1}}


def test_tighten_reports_a_new_finding(tmp_path: Path):
    root = _project(tmp_path)
    run_cli("baseline", "capture", str(root), "--all")
    (root / "api" / "src" / "app.py").write_text("x = 'BAD'\n" * 3)
    done = run_cli("baseline", "tighten", str(root))
    assert done.returncode == 1 and "3 now, 2 in the baseline" in done.stderr


def _component(setup: str) -> dict[str, Any]:
    ratchet = f"python3 ../.claude/alpha/checks/ratchet.py {CHECK}"
    return {
        "name": "api",
        "path": "api",
        "stack": "shell",
        "commands": {"setup": setup, "lint": ratchet, "test": "true"},
    }


def _with_recipe(root: Path) -> None:
    path = root / ".claude" / "alpha" / "project.json"
    path.write_text(json.dumps({"recipes": {"shell": shell_recipe()}}))


def test_bootstrap_names_a_missing_baseline(tmp_path: Path):
    root = _project(tmp_path, [_component("touch ../setup.marker")])
    _with_recipe(root)
    principles: dict[str, Any] = json.loads(json.dumps(_principles(root)))
    with pytest.raises(GenerateError, match="--capture-baselines") as e:
        bootstrap(root, principles)
    assert CHECK in str(e.value)
    assert not (root / "setup.marker").exists()  # stopped before any step


def test_bootstrap_captures_after_setup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # The fake tool fails unless setup ran first: capture needs the toolchain.
    root = _project(tmp_path, [_component("touch ../setup.marker")])
    _fake_mise(root, monkeypatch)
    _with_recipe(root)
    data = _principles(root)
    data["baselines"][0]["command"] = (
        "test -f ../setup.marker && python3 ../bin/fake.py src"
    )
    (root / "docs" / "alpha" / "principles.toml").write_text(render_principles(data))
    bootstrap(root, data, capture_baselines=True)
    assert _counts(root) == {"api/src/app.py": {"E1": 2}}


def test_bootstrap_captures_each_component_s_own_baselines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """web's tool is there only after web's setup, which runs after api's checks."""
    web = {
        "name": "web",
        "path": "web",
        "stack": "shell",
        "commands": {"setup": "touch ../web.marker", "test": "true"},
    }
    root = _project(tmp_path, [_component("true"), web])
    (root / "web").mkdir()
    _fake_mise(root, monkeypatch)
    _with_recipe(root)
    data = _principles(root)
    command = "test -f ../web.marker && python3 ../bin/fake.py ../api/src"
    data["baselines"].append(
        {"id": "lint:web", "dir": "web", "command": command, "pattern": PATTERN}
    )
    (root / "docs" / "alpha" / "principles.toml").write_text(render_principles(data))
    bootstrap(root, data, capture_baselines=True)
    assert _counts(root) == {"api/src/app.py": {"E1": 2}}
    assert baseline_file(root, "lint:web").is_file()


def test_bootstrap_captures_the_repository_checks_baselines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    root = _project(tmp_path)
    _fake_mise(root, monkeypatch)
    _with_recipe(root)
    data = _principles(root)
    data["baselines"] = [
        {
            "id": "typos",
            "dir": ".",
            "command": "python3 bin/fake.py api",
            "pattern": PATTERN,
        }
    ]
    (root / "docs" / "alpha" / "principles.toml").write_text(render_principles(data))
    bootstrap(root, data, capture_baselines=True)
    captured = json.loads(baseline_file(root, "typos").read_text())
    assert captured["counts"] == {"api/src/app.py": {"E1": 2}}


def _fake_mise(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The repository checks pass: an empty mise.toml and a mise that succeeds."""
    (root / "mise.toml").write_text("")
    bin_dir = root.parent / "fakebin"
    bin_dir.mkdir()
    (bin_dir / "mise").write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / "mise").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")


def _principles(root: Path) -> dict[str, Any]:
    return tomllib.loads((root / "docs" / "alpha" / "principles.toml").read_text())


def test_capture_needs_a_row_new_to_the_branch(tmp_path: Path, git_env: None):
    root = _project(tmp_path)
    run_cli("baseline", "capture", str(root), "--check", CHECK)
    exceptions(root, f"| `api/src/app.py` | `{CHECK}` | An older finding. |")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "chore: Start")
    git(root, "switch", "-q", "-c", "feature")
    (root / "api" / "src" / "app.py").write_text("x = 'BAD'\n" * 3)
    done = run_cli("baseline", "capture", str(root), "--check", CHECK)
    assert done.returncode == 1 and "would grow its baseline" in done.stderr


def test_bootstrap_runs_a_just_captured_check_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    root = _project(tmp_path, [_component("true")])
    _fake_mise(root, monkeypatch)
    _with_recipe(root)
    data = _principles(root)
    data["baselines"][0]["command"] = (
        "echo run >> ../runs.log; python3 ../bin/fake.py src"
    )
    (root / "docs" / "alpha" / "principles.toml").write_text(render_principles(data))
    bootstrap(root, data, capture_baselines=True)
    assert (root / "runs.log").read_text().splitlines() == ["run"]


def test_the_ratchet_module_is_loaded_once():
    assert ratchet() is ratchet()
