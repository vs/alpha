import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
from helpers import SCENARIOS, generated_repo, git

from alpha.answers import Answers, load_answers
from alpha.cli import PLUGIN_ROOT
from alpha.defaults import Source, load_defaults
from alpha.principles import build_principles, render_principles
from alpha.registry import load_registry
from alpha.repo_checks import principles_entries, repo_checks

SOURCE = Source(PLUGIN_ROOT, True)
D = load_defaults(SOURCE)
REGISTRY = load_registry(SOURCE)
TABLE = [
    "actions",
    "secrets",
    "vulns",
    "typos",
    "markdown",
    "links",
    "links-online",
    "agent-config",
    "consistency",
    "migrations",
    "squawk",
    "duplication",
    "dead-code",
    "review-dates",
    "toolchain",
]


def scenario(tmp_path: Path, name: str, mutate: Any = None) -> tuple[Answers, Any]:
    data = json.loads((SCENARIOS / f"{name}.json").read_text())
    if mutate:
        mutate(data)
    path = tmp_path / ".claude" / "alpha" / "project.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data))
    return load_answers(path), data


def ids(tmp_path: Path, name: str, mutate: Any = None) -> list[str]:
    a, _ = scenario(tmp_path, name, mutate)
    principles = build_principles(D, a, "0.1.0", registry=REGISTRY)
    return [c.id for c in repo_checks(a, principles, REGISTRY)]


def dbmate(data: dict[str, Any]) -> None:
    data["data"]["components"][0]["migration_tool"] = "dbmate"
    data["data"]["components"][0]["migrations"] = ["api/db/migrations/**"]


def test_R33_every_check_is_wired(tmp_path: Path):
    a, data = scenario(tmp_path, "web-ts-plus-python-api")
    principles = build_principles(D, a, "0.1.0", registry=REGISTRY)
    got = [c.id for c in repo_checks(a, principles, REGISTRY)]
    store = data["data"]["components"][0]
    assert "postgres" in store["storage"].lower()
    # Alembic migrations are Python, and squawk reads only SQL files.
    assert store["migration_tool"] == "Alembic"
    assert got == [i for i in TABLE if i != "squawk"]
    assert principles["data"]["squawk_paths"] == []
    vulns = next(c for c in repo_checks(a, principles, REGISTRY) if c.id == "vulns")
    assert vulns.globs == ("api/uv.lock", "web/pnpm-lock.yaml")


def test_catalog_ml_single(tmp_path: Path):
    got = ids(tmp_path, "python-ml-single")
    assert "migrations" not in got
    assert "squawk" not in got
    assert got == [i for i in TABLE if i not in ("migrations", "squawk")]


def test_squawk_for_postgres_with_sql_migrations(tmp_path: Path):
    a, _ = scenario(tmp_path, "web-ts-plus-python-api", dbmate)
    principles = build_principles(D, a, "0.1.0", registry=REGISTRY)
    assert [c.id for c in repo_checks(a, principles, REGISTRY)] == TABLE
    assert principles["data"]["squawk_paths"] == ["api/db/migrations/**"]


@pytest.mark.parametrize("name", [p.stem for p in SCENARIOS.glob("*.json")])
def test_R32_duplication_is_wired(tmp_path: Path, name: str):
    a, _ = scenario(tmp_path, name)
    principles = build_principles(D, a, "0.1.0", registry=REGISTRY)
    checks = {c.id: c for c in repo_checks(a, principles, REGISTRY)}
    check = checks["duplication"]
    assert check.command == "python3 .claude/alpha/checks/diff_checks.py duplication"
    assert check.runs == {"pr"}
    assert check.tool == "jscpd"
    by_id = {p["id"]: p for p in principles["principles"]}
    assert "ci:duplication" in by_id["lean-structure"]["checked_by"]


@pytest.mark.parametrize(
    ("name", "wired"),
    [
        ("python-ml-single", True),
        ("web-ts-plus-python-api", True),
        ("rust-cli", False),
    ],
)
def test_R32_dead_code_is_wired(tmp_path: Path, name: str, wired: bool):
    a, _ = scenario(tmp_path, name)
    principles = build_principles(D, a, "0.1.0", registry=REGISTRY)
    checks = {c.id: c for c in repo_checks(a, principles, REGISTRY)}
    by_id = {p["id"]: p for p in principles["principles"]}
    # A principle names only a check the project has.
    assert ("dead-code" in checks) is wired
    assert ("ci:dead-code" in by_id["no-dead-code"]["checked_by"]) is wired
    if wired:
        check = checks["dead-code"]
        assert check.command == "python3 .claude/alpha/checks/dead_code.py"
        assert check.runs == {"pr"}
        assert check.tool == "vulture"
        assert check.reader is not None


@pytest.mark.parametrize(
    ("tool", "squawk"),
    [
        ("Alembic", False),
        ("Django migrations", False),
        ("plain SQL files", True),
        ("Flyway", True),
        ("goose", True),
        ("golang-migrate", True),
        ("Atlas", True),
        ("Prisma Migrate", True),
        ("Sqitch", True),
    ],
)
def test_squawk_needs_a_tool_that_writes_sql(tmp_path: Path, tool: str, squawk: bool):
    def with_tool(data: dict[str, Any]) -> None:
        data["data"]["components"][0]["migration_tool"] = tool

    assert ("squawk" in ids(tmp_path, "web-ts-plus-python-api", with_tool)) is squawk


def test_no_squawk_for_a_store_that_is_not_postgres(tmp_path: Path):
    def sqlite(data: dict[str, Any]) -> None:
        dbmate(data)
        data["data"]["components"][0]["storage"] = "SQLite"

    got = ids(tmp_path, "web-ts-plus-python-api", sqlite)
    assert "migrations" in got
    assert "squawk" not in got


def test_no_actions_check_without_github(tmp_path: Path):
    def no_ci(data: dict[str, Any]) -> None:
        data["build"]["ci"] = "none"
        data["overrides"].append(
            {
                "principle": "build-hosting-upfront",
                "scope": "project",
                "change": "loosen",
                "params": {},
                "reason": "No CI yet.",
            }
        )

    got = ids(tmp_path, "rust-cli", no_ci)
    assert "actions" not in got
    assert "typos" in got


def test_checks_use_the_registry_commands(tmp_path: Path):
    a, _ = scenario(tmp_path, "web-ts-plus-python-api")
    principles = build_principles(D, a, "0.1.0", registry=REGISTRY)
    checks = {c.id: c for c in repo_checks(a, principles, REGISTRY)}
    for check in checks.values():
        if check.tool and check.id not in (
            "squawk",
            "duplication",
            "links-online",
            "secrets",
            "vulns",
        ):
            pin = REGISTRY.tool(check.tool).pin
            assert pin is not None
            assert check.command == pin.command
    assert checks["links-online"].command == "lychee --no-progress ."
    vulns = REGISTRY.tool("osv-scanner").pin
    assert vulns is not None
    assert checks["vulns"].command == f"{vulns.command} api web"
    root, _ = scenario(tmp_path / "root", "rust-cli")
    at_root = build_principles(D, root, "0.1.0", registry=REGISTRY)
    assert [c["lockfiles"] for c in at_root["components"]] == [["Cargo.lock"]]
    assert f"{vulns.command} ." in [
        c.command for c in repo_checks(root, at_root, REGISTRY)
    ]
    secrets = REGISTRY.tool("betterleaks").pin
    assert secrets is not None
    assert checks["secrets"].command == (
        f"python3 .claude/alpha/checks/secret_scan.py {secrets.command} "
        "--config .betterleaks.toml"
    )
    assert checks["migrations"].tool is None
    a, _ = scenario(tmp_path / "dbmate", "web-ts-plus-python-api", dbmate)
    principles = build_principles(D, a, "0.1.0", registry=REGISTRY)
    checks = {c.id: c for c in repo_checks(a, principles, REGISTRY)}
    assert checks["squawk"].tool == "squawk"


def _entry(check: str, globs: list[str], *, stop: bool) -> dict[str, Any]:
    return {
        "id": check,
        "command": f"mise run check:{check}",
        "globs": globs,
        "stop": stop,
    }


def test_R33_every_check_record_says_when_it_runs(tmp_path: Path):
    a, _ = scenario(tmp_path, "web-ts-plus-python-api", dbmate)
    principles = build_principles(D, a, "0.1.0", registry=REGISTRY)
    checks = repo_checks(a, principles, REGISTRY)
    assert all(c.runs for c in checks)
    assert all(c.scope == "repository" and c.folder == "." for c in checks)
    assert [c.id for c in checks if "stop" in c.runs] == [
        "actions",
        "typos",
        "markdown",
        "links",
        "agent-config",
        "consistency",
    ]
    # The [[repo_checks]] the hooks read: every check CI runs on a pull request.
    assert principles_entries(checks) == principles["repo_checks"]
    assert principles["repo_checks"] == [
        _entry("actions", [".github/**"], stop=True),
        _entry("secrets", ["**"], stop=False),
        _entry("vulns", ["api/uv.lock", "web/pnpm-lock.yaml"], stop=False),
        _entry("typos", ["**"], stop=True),
        _entry("markdown", ["**/*.md"], stop=True),
        _entry("links", ["**/*.md"], stop=True),
        _entry("agent-config", ["CLAUDE.md", ".claude/**"], stop=True),
        _entry("consistency", ["**"], stop=True),
        _entry("migrations", [], stop=False),
        _entry("squawk", [], stop=False),
        _entry("duplication", [], stop=False),
        _entry("dead-code", [], stop=False),
        _entry("review-dates", [], stop=False),
    ]


def test_principles_file_round_trips_repo_checks(tmp_path: Path):
    a, _ = scenario(tmp_path, "web-ts-plus-python-api")
    principles = build_principles(D, a, "0.1.0", registry=REGISTRY)
    read = tomllib.loads(render_principles(principles))
    assert read["repo_checks"] == principles["repo_checks"]
    assert read["data"] == principles["data"]


def test_palette_check_joins_the_catalog_only_when_enforced(tmp_path: Path):
    def enforce(data: dict[str, Any]) -> None:
        data["design_language"]["palette_check"] = "enforce"

    assert "palette" not in ids(tmp_path / "a", "web-ts-plus-python-api")
    assert "palette" not in ids(tmp_path / "b", "rust-cli")
    got = ids(tmp_path / "c", "web-ts-plus-python-api", enforce)
    assert got.index("palette") == got.index("review-dates") - 1


# A `mise` that runs a task's command from the project's mise.toml: the
# consistency task for real, every other task (their tools aren't installed here)
# as a pass.
FAKE_MISE = """\
#!{python}
import subprocess, sys, tomllib
task = sys.argv[2]
if task != "check:consistency":
    sys.exit(0)
with open("mise.toml", "rb") as f:
    run = tomllib.load(f)["tasks"][task]["run"]
sys.exit(subprocess.run(run, shell=True).returncode)
"""


def test_R29_F9_consistency_is_a_stop_and_ci_check(tmp_path: Path, git_env: None):
    # Its docs map names routes and a guide that aren't written yet.
    repo = generated_repo(tmp_path / "p", "web-ts-plus-python-api")
    principles = tomllib.loads((repo / "docs/alpha/principles.toml").read_text())
    entry = next(e for e in principles["repo_checks"] if e["id"] == "consistency")
    assert entry == {
        "id": "consistency",
        "command": "mise run check:consistency",
        "globs": ["**"],
        "stop": True,
    }
    tasks = tomllib.loads((repo / "mise.toml").read_text())["tasks"]
    assert tasks["check:consistency"]["run"] == (
        "python3 .claude/alpha/checks/consistency.py"
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "mise").write_text(FAKE_MISE.format(python=sys.executable))
    (bin_dir / "mise").chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "HOME": str(tmp_path / "home"),
        "CLAUDE_PROJECT_DIR": str(repo),
    }

    def stop() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, ".claude/alpha/hooks/stop_checks.py"],
            cwd=repo,
            env=env,
            input=json.dumps({"hook_event_name": "Stop", "stop_hook_active": False}),
            capture_output=True,
            text=True,
        )

    fresh = subprocess.run(
        tasks["check:consistency"]["run"], shell=True, cwd=repo, capture_output=True
    )
    assert fresh.returncode == 0, fresh.stdout  # a new project has no finding
    clean = stop()  # and the Stop starts from HEAD
    assert clean.returncode == 0 and clean.stdout == "", clean.stdout + clean.stderr
    contributing = repo / "CONTRIBUTING.md"
    text = contributing.read_text()
    header = "| Path | Check | Reason |\n|---|---|---|\n"
    assert header in text
    row = "| `api/src/cache.py` | `typos` | generated words |\n"
    contributing.write_text(text.replace(header, header + row, 1))
    git(repo, "commit", "-qam", "docs: Except the cache ahead of its code")
    done = stop()
    assert done.returncode == 0, done.stderr
    blocked = json.loads(done.stdout)
    assert blocked["decision"] == "block"
    assert "consistency/exception-path" in blocked["reason"]
    assert "`api/src/cache.py`" in blocked["reason"]
