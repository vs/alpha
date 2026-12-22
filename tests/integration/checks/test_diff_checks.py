import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest
from helpers import fake_jscpd, git, jscpd_option, total_function

SCRIPT = Path(__file__).parents[3] / "project-files" / "checks" / "diff_checks.py"
PRINCIPLES = (
    '[data]\nmigration_paths = ["migrations/**"]\nsquawk_paths = ["migrations/**"]\n'
)


@pytest.fixture
def repo(tmp_path: Path, git_env: None) -> Path:
    r = tmp_path / "repo"
    (r / "migrations").mkdir(parents=True)
    (r / "docs" / "alpha").mkdir(parents=True)
    (r / "docs" / "alpha" / "principles.toml").write_text(PRINCIPLES)
    (r / "migrations" / "0001.sql").write_text("create table a (id int);\n")
    git(r, "init", "-q", "-b", "main")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "base")
    git(r, "checkout", "-q", "-b", "feature")
    return r


@pytest.fixture
def fake_squawk(tmp_path: Path) -> tuple[Path, Path]:
    bindir = tmp_path / "bin"
    bindir.mkdir()
    log = tmp_path / "squawk.log"
    exe = bindir / "squawk"
    exe.write_text(f'#!/bin/sh\necho "$@" > "{log}"\nexit 0\n')
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return bindir, log


def run(
    repo: Path,
    check: str,
    base: str | None = "main",
    body: str = "",
    path: str | None = None,
):
    env = {k: v for k, v in os.environ.items() if k not in ("ALPHA_BASE", "PR_BODY")}
    if base is not None:
        env["ALPHA_BASE"] = base
    env["PR_BODY"] = body
    if path:
        env["PATH"] = path + os.pathsep + env["PATH"]
    return subprocess.run(
        [sys.executable, str(SCRIPT), check],
        cwd=repo,
        capture_output=True,
        text=True,
        env=env,
    )


def commit(repo: Path) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "change")


@pytest.mark.parametrize("check", ["immutable-migrations", "squawk"])
@pytest.mark.parametrize("base", [None, ""])
def test_diff_checks_without_base_skip(repo: Path, check: str, base: str | None):
    result = run(repo, check, base=base)
    assert result.returncode == 0
    assert "skipped" in result.stdout
    assert "not a pull request" in result.stdout


@pytest.mark.parametrize(
    "check", ["immutable-migrations", "squawk", "duplication", "baselines"]
)
def test_unresolved_base_says_to_fetch_history(repo: Path, check: str):
    result = run(repo, check, base="origin/nope")
    assert result.returncode == 1
    assert f"{check} can't find the base origin/nope" in result.stdout
    assert "git fetch origin" in result.stdout
    assert "fetch-depth: 0" in result.stdout


def test_modified_migration_fails(repo: Path):
    (repo / "migrations" / "0001.sql").write_text("create table b (id int);\n")
    commit(repo)
    result = run(repo, "immutable-migrations")
    assert result.returncode == 1
    out = result.stdout + result.stderr
    assert "migrations/0001.sql" in out
    assert "git checkout" in out
    assert "alpha: migration edit approved" in out


def test_deleted_migration_fails(repo: Path):
    (repo / "migrations" / "0001.sql").unlink()
    commit(repo)
    assert run(repo, "immutable-migrations").returncode == 1


def test_new_migration_passes(repo: Path):
    (repo / "migrations" / "0002.sql").write_text("create table c (id int);\n")
    commit(repo)
    assert run(repo, "immutable-migrations").returncode == 0


def test_escape_marker_passes(repo: Path):
    (repo / "migrations" / "0001.sql").write_text("x\n")
    commit(repo)
    body = "Fixes a typo.\nalpha: migration edit approved\n"
    result = run(repo, "immutable-migrations", body=body)
    assert result.returncode == 0
    assert "approved" in result.stdout


def test_squawk_gets_only_added_sql(repo: Path, fake_squawk: tuple[Path, Path]):
    bindir, log = fake_squawk
    (repo / "migrations" / "0001.sql").write_text("changed\n")
    (repo / "migrations" / "0002.sql").write_text("create table c (id int);\n")
    (repo / "migrations" / "notes.md").write_text("hi\n")
    (repo / "other.sql").write_text("select 1;\n")
    commit(repo)
    result = run(repo, "squawk", path=str(bindir))
    assert result.returncode == 0
    assert log.read_text().split() == ["migrations/0002.sql"]


def test_squawk_without_added_files_exits_zero(repo: Path):
    assert run(repo, "squawk").returncode == 0


@pytest.mark.parametrize(
    ("check", "says"),
    [
        ("squawk", "squawk is not installed; run: mise install"),
        ("duplication", "jscpd isn't on this shell's PATH; run: mise install"),
    ],
)
def test_missing_binary_fails_helpfully(
    repo: Path, tmp_path: Path, check: str, says: str
):
    (repo / "migrations" / "0002.sql").write_text("select 1;\n")
    commit(repo)
    env = {k: v for k, v in os.environ.items()}
    env["ALPHA_BASE"] = "main"
    only_git = tmp_path / "only-git"
    only_git.mkdir()
    (only_git / "git").symlink_to(shutil.which("git") or "git")
    env["PATH"] = str(only_git)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), check],
        cwd=repo,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 1
    assert says in result.stdout


@pytest.mark.parametrize(
    ("check", "tool"), [("squawk", "squawk"), ("duplication", "jscpd")]
)
def test_a_tool_that_hangs_fails(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    check: str,
    tool: str,
):
    (repo / "migrations" / "0002.sql").write_text("select 1;\n")
    commit(repo)
    exe = tmp_path / "bin" / tool
    exe.parent.mkdir()
    exe.write_text("#!/bin/sh\nsleep 5\n")
    exe.chmod(0o755)
    checks = _load(SCRIPT, "diff_checks_that_time_out")
    monkeypatch.setattr(checks, "TOOL_TIMEOUT", 0.5)
    monkeypatch.chdir(repo)
    monkeypatch.setenv("ALPHA_BASE", "main")
    monkeypatch.setenv("PATH", f"{exe.parent}{os.pathsep}{os.environ['PATH']}")
    assert checks.main(["diff_checks.py", check]) == 1
    assert "didn't finish in 0.5 s" in capsys.readouterr().out


def test_squawk_findings_are_shown(repo: Path, fake_squawk: tuple[Path, Path]):
    bindir, _ = fake_squawk
    (bindir / "squawk").write_text("#!/bin/sh\necho 'ban-drop-column'\nexit 1\n")
    (repo / "migrations" / "0002.sql").write_text("select 1;\n")
    commit(repo)
    result = run(repo, "squawk", path=str(bindir))
    assert result.returncode == 1
    assert "ban-drop-column" in result.stdout


def test_git_error_fails_closed(repo: Path):
    git(repo, "checkout", "-q", "--orphan", "unrelated")
    (repo / "x.txt").write_text("x\n")
    git(repo, "add", "x.txt")
    git(repo, "commit", "-q", "-m", "orphan")
    for check in ("immutable-migrations", "squawk"):
        result = run(repo, check)
        assert result.returncode == 1
        assert "fetch-depth: 0" in result.stdout


def test_lookalike_marker_does_not_approve(repo: Path):
    (repo / "migrations" / "0001.sql").write_text("x\n")
    commit(repo)
    body = "not alpha: migration edit approved\n"
    assert run(repo, "immutable-migrations", body=body).returncode == 1


def test_unusual_filename_modified_is_caught(repo: Path):
    name = "migrations/0002 caf\u00e9.sql"
    (repo / name).write_text("a\n")
    commit(repo)
    git(repo, "checkout", "-q", "-b", "next")
    git(repo, "branch", "-f", "main", "feature")
    (repo / name).write_text("b\n")
    commit(repo)
    result = run(repo, "immutable-migrations")
    assert result.returncode == 1
    assert name in result.stdout


def test_unusual_filename_added_reaches_squawk(
    repo: Path, tmp_path: Path, fake_squawk: tuple[Path, Path]
):
    bindir, _ = fake_squawk
    name = "migrations/0002 caf\u00e9.sql"
    argv_log = tmp_path / "argv.log"
    exe = bindir / "squawk"
    exe.write_text(
        f'#!/bin/sh\nfor a in "$@"; do printf "%s\\n" "$a" >> "{argv_log}"; done\n'
    )
    (repo / name).write_text("select 1;\n")
    commit(repo)
    assert run(repo, "squawk", path=str(bindir)).returncode == 0
    assert argv_log.read_text().splitlines() == [name]


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_glob_matcher_matches_the_hooks():
    root = SCRIPT.parents[2]
    ours = _load(SCRIPT, "diff_checks_under_test")
    hooks = _load(root / "project-files" / "hooks" / "_common.py", "common_under_test")
    globs = [
        ["**/migrations/**"],
        ["api/migrations/*.sql"],
        ["migrations/**"],
        ["**"],
        ["a/**/c.sql"],
        ["*.sql", "docs/**"],
    ]
    paths = [
        "migrations/0001.sql",
        "migrations",
        "api/migrations/0001.sql",
        "api/migrations/sub/0002.sql",
        "api/migrations/0001.txt",
        "other/migrations/x/y.sql",
        "a/c.sql",
        "a/b/c.sql",
        "a/b/d/c.sql",
        "x.sql",
        "docs/a/b.md",
        "",
    ]
    for g in globs:
        for p in paths:
            assert ours.matches(p, g) == hooks.matches(p, g), (g, p)


# --- baselines: they only shrink ---

BASELINE = ".claude/alpha/baselines/typecheck.api.json"


def contributing(*rows: str) -> str:
    return (
        "# Contributing\n\n## Exceptions\n\n| Path | Check | Reason |\n"
        "|---|---|---|\n" + "".join(f"{row}\n" for row in rows)
    )


ROW = "| `api/a.py` | `typecheck:api` | Two type errors from the vendor's stubs. |"


def _baseline(repo: Path, counts: dict[str, dict[str, int]]) -> None:
    path = repo / BASELINE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"check": "typecheck:api", "counts": counts}))


@pytest.fixture
def baselined(repo: Path) -> Path:
    git(repo, "checkout", "-q", "main")
    _baseline(repo, {"api/a.py": {"E1": 2}})
    commit(repo)
    git(repo, "checkout", "-q", "-B", "feature")
    return repo


@pytest.mark.parametrize(
    "counts",
    [
        {"api/a.py": {"E1": 3}},  # a count rises
        {"api/a.py": {"E1": 3, "E2": 1}},  # a count rises beside a new rule
        {"api/a.py": {"E1": 2}, "api/b.py": {"E1": 1}},  # a new file
        {"api/b.py": {"E1": 2}},  # the findings move to another file
    ],
)
def test_growth_needs_an_exception(baselined: Path, counts: dict[str, dict[str, int]]):
    _baseline(baselined, counts)
    commit(baselined)
    result = run(baselined, "baselines")
    assert result.returncode == 1
    assert "baselines only shrink" in result.stdout
    assert "naming `typecheck:api`" in result.stdout


def test_an_exception_needs_a_row_in_contributing(baselined: Path):
    """A baseline grows only with an Exceptions row naming its check."""
    _baseline(baselined, {"api/a.py": {"E1": 3}})
    (baselined / "CONTRIBUTING.md").write_text(
        contributing("| `api/a.py` | `lint:api` | Another check. |")
    )
    commit(baselined)
    assert run(baselined, "baselines").returncode == 1
    (baselined / "CONTRIBUTING.md").write_text(contributing(ROW))
    commit(baselined)
    result = run(baselined, "baselines")
    assert result.returncode == 0, result.stdout
    assert "accepted by an Exceptions row" in result.stdout


def _installed(repo: Path, record: str | None) -> None:
    path = repo / ".claude/alpha/installed.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    if record is not None:
        path.write_text(record)


OLD_KIT, NEW_KIT = '{"kit_version": "1.0.0"}', '{"kit_version": "1.1.0"}'


@pytest.fixture
def updated(baselined: Path) -> Path:
    """The branch updates the kit of a baselined project."""
    git(baselined, "checkout", "-q", "main")
    _installed(baselined, OLD_KIT)
    commit(baselined)
    git(baselined, "checkout", "-q", "-B", "feature")
    _installed(baselined, NEW_KIT)
    return baselined


@pytest.mark.parametrize(
    ("start", "now"),
    [
        (OLD_KIT, OLD_KIT),
        (None, OLD_KIT),
        ("not json", NEW_KIT),
        (OLD_KIT, None),
        (OLD_KIT, "not json"),
    ],
)
def test_R3_a_clean_rules_finding_without_an_update_is_growth(
    baselined: Path, start: str | None, now: str | None
):
    git(baselined, "checkout", "-q", "main")
    _installed(baselined, start)
    (baselined / "README.md").write_text("start\n")
    commit(baselined)
    git(baselined, "checkout", "-q", "-B", "feature")
    _installed(baselined, now)
    _baseline(baselined, {"api/a.py": {"E1": 2, "E2": 1}})
    commit(baselined)
    result = run(baselined, "baselines")
    assert result.returncode == 1
    assert "api/a.py E2: 1 findings, 0 before" in result.stdout
    assert "new rules" not in result.stdout


def test_R3_a_rule_a_kit_update_turns_on_joins(updated: Path):
    _baseline(updated, {"api/a.py": {"E1": 2, "E2": 3}, "api/b.py": {"E2": 1}})
    commit(updated)
    result = run(updated, "baselines")
    assert result.returncode == 0, result.stdout
    assert "takes the findings of new rules: E2." in result.stdout


def test_R3_a_rule_joins_an_empty_baseline(updated: Path):
    repo = updated
    git(repo, "checkout", "-q", "main")
    _baseline(repo, {})
    _installed(repo, OLD_KIT)
    commit(repo)
    git(repo, "checkout", "-q", "-B", "feature")
    _installed(repo, NEW_KIT)
    _baseline(repo, {"api/a.py": {"E2": 1}})
    commit(repo)
    result = run(repo, "baselines")
    assert result.returncode == 0, result.stdout
    assert "takes the findings of new rules: E2." in result.stdout


def test_R3_only_the_new_rule_joins_beside_growth(updated: Path):
    _baseline(updated, {"api/a.py": {"E1": 3, "E2": 1}})
    commit(updated)
    result = run(updated, "baselines")
    assert result.returncode == 1
    assert "takes the findings of new rules: E2." in result.stdout
    assert "api/a.py E1: 3 findings, 2 before" in result.stdout
    assert "api/a.py E2" not in result.stdout


@pytest.mark.parametrize(
    ("check", "old", "new"),
    [
        ("test:api", "test_old", "test_new"),
        ("links", "file://docs/old.md", "file://docs/new.md"),
    ],
)
def test_R3_a_new_finding_that_names_no_rule_is_growth(
    updated: Path, check: str, old: str, new: str
):
    repo = updated
    path = (repo / BASELINE).with_name(check.replace(":", ".") + ".json")

    def commit_counts(*names: str) -> None:
        counts = {"a": dict.fromkeys(names, 1)}
        path.write_text(json.dumps({"check": check, "counts": counts}))
        commit(repo)

    git(repo, "checkout", "-q", "main")
    _installed(repo, OLD_KIT)
    commit_counts(old)
    git(repo, "checkout", "-q", "-B", "feature")
    _installed(repo, NEW_KIT)
    commit_counts(old, new)
    result = run(repo, "baselines")
    assert result.returncode == 1
    assert f"a {new}: 1 findings, 0 before" in result.stdout


@pytest.mark.parametrize("name", ["docs/alpha/principles.toml", "CONTRIBUTING.md"])
def test_growth_is_judged_beside_a_file_that_isnt_utf8(baselined: Path, name: str):
    _baseline(baselined, {"a.py": {"E501": 9}})
    (baselined / name).write_bytes(b'name = "\xff"\n')
    commit(baselined)
    result = run(baselined, "baselines")
    assert result.returncode == 1 and "baselines only shrink" in result.stdout


def test_migrations_with_principles_that_arent_utf8_are_not_checked(repo: Path):
    (repo / "docs/alpha/principles.toml").write_bytes(b'name = "\xff"\n')
    commit(repo)
    assert run(repo, "immutable-migrations").returncode == 0


def test_new_baseline_file_needs_an_exception(repo: Path):
    _baseline(repo, {"api/a.py": {"E1": 1}})
    commit(repo)
    assert run(repo, "baselines").returncode == 1


def test_shrink_passes(baselined: Path):
    _baseline(baselined, {"api/a.py": {"E1": 1}})
    commit(baselined)
    assert run(baselined, "baselines").returncode == 0


def test_deleted_baseline_passes(baselined: Path):
    (baselined / BASELINE).unlink()
    commit(baselined)
    assert run(baselined, "baselines").returncode == 0


def test_baselines_without_base_skip(repo: Path):
    result = run(repo, "baselines", base=None)
    assert result.returncode == 0 and "skipped" in result.stdout


LISTED = PRINCIPLES + '\n[[baselines]]\nid = "typecheck:api"\ndir = "api"\n'


def test_a_newly_listed_check_starts_its_baseline(repo: Path):
    # The adoption's own pull request: the check is listed and captured here.
    (repo / "docs" / "alpha" / "principles.toml").write_text(LISTED)
    _baseline(repo, {"api/a.py": {"E1": 5}})
    commit(repo)
    result = run(repo, "baselines")
    assert result.returncode == 0, result.stdout
    assert "is a new baseline" in result.stdout


def test_a_row_from_before_the_branch_doesnt_accept_growth(baselined: Path):
    git(baselined, "checkout", "-q", "main")
    (baselined / "CONTRIBUTING.md").write_text(contributing(ROW))
    commit(baselined)
    git(baselined, "checkout", "-q", "-B", "feature")
    _baseline(baselined, {"api/a.py": {"E1": 3}})
    commit(baselined)
    assert run(baselined, "baselines").returncode == 1
    # A new row naming it on the branch counts.
    second = "| `api/b.py` | `typecheck:api` | The new finding moved here. |"
    (baselined / "CONTRIBUTING.md").write_text(contributing(ROW, second))
    commit(baselined)
    result = run(baselined, "baselines")
    assert result.returncode == 0, result.stdout
    assert "accepted by an Exceptions row" in result.stdout


def test_a_branch_behind_the_base_is_compared_where_it_started(baselined: Path):
    git(baselined, "checkout", "-q", "main")
    _baseline(baselined, {"api/a.py": {"E1": 1}})  # main tightens it later
    commit(baselined)
    git(baselined, "checkout", "-q", "feature")
    (baselined / "README.md").write_text("unrelated\n")
    commit(baselined)
    result = run(baselined, "baselines")
    assert result.returncode == 0, result.stdout


# --- duplication: the clones a change adds ---


@pytest.fixture
def billing(repo: Path) -> Path:
    git(repo, "checkout", "-q", "main")
    (repo / "src").mkdir()
    (repo / "src" / "billing.py").write_text(total_function("invoice_total"))
    (repo / "src" / "orders.py").write_text("def one() -> int:\n    return 1\n")
    commit(repo)
    git(repo, "checkout", "-q", "-B", "feature")
    return repo


def write_files(repo: Path, files: Mapping[str, str | None]) -> None:
    for name, text in files.items():
        path = repo / name
        if text is None:
            path.unlink()
            continue
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
    commit(repo)


def test_R32_a_new_clone_fails(billing: Path, tmp_path: Path):
    orders = billing / "src" / "orders.py"
    orders.write_text(f"{orders.read_text()}\n\n{total_function('order_total')}")
    (billing / "menu.txt").write_bytes(b"caf\xe9\n")  # latin-1, so not UTF-8
    commit(billing)
    result = run(billing, "duplication", path=fake_jscpd(tmp_path, "new-clone.json"))
    assert result.returncode == 1, result.stdout + result.stderr
    assert (
        "src/orders.py:5: duplication/new-clone: lines 5-18 repeat "
        "src/billing.py:1-14" in result.stdout
    )
    assert "keep one copy" in result.stdout
    assert "add a row to the Exceptions table in CONTRIBUTING.md" in result.stdout


@pytest.mark.parametrize(
    ("record", "code"),
    [
        ({"generated": ["src/billing.py", "src/orders.py"]}, 0),
        # One of the two is the user's copy of a file alpha wrote.
        ({"generated": ["src/billing.py"]}, 1),
        # An older alpha's record, and one nobody can read.
        ({"components": ["api"]}, 1),
        ([], 1),
        (None, 1),
    ],
)
def test_R32_files_alpha_wrote_may_repeat_each_other(
    billing: Path, tmp_path: Path, record: object, code: int
):
    orders = billing / "src" / "orders.py"
    orders.write_text(f"{orders.read_text()}\n\n{total_function('order_total')}")
    installed = billing / ".claude/alpha/installed.json"
    installed.parent.mkdir(parents=True)
    installed.write_text("{" if record is None else json.dumps(record))
    commit(billing)
    result = run(billing, "duplication", path=fake_jscpd(tmp_path, "new-clone.json"))
    assert result.returncode == code, result.stdout + result.stderr
    assert ("duplication/new-clone" in result.stdout) == bool(code)


def test_R32_a_block_repeated_in_one_file_alpha_wrote_fails(
    billing: Path, tmp_path: Path
):
    """alpha repeats no block within a file: the user wrote both copies."""
    orders = billing / "src" / "orders.py"
    orders.write_text(f"{total_function('one')}\n\n{total_function('two')}")
    installed = billing / ".claude/alpha/installed.json"
    installed.parent.mkdir(parents=True)
    installed.write_text(json.dumps({"generated": ["src/orders.py"]}))
    commit(billing)
    places = [
        {"name": "src/orders.py", "start": first, "end": first + 13}
        for first in (1, 17)
    ]
    clone = {"firstFile": places[0], "secondFile": places[1], "isNew": True}
    does = [f"echo '{json.dumps({'duplicates': [clone]})}' > \"$out\""]
    result = run(billing, "duplication", path=fake_jscpd(tmp_path, does=does))
    assert result.returncode == 1, result.stdout + result.stderr
    assert (
        "src/orders.py:1: duplication/new-clone: lines 1-14 repeat "
        "src/orders.py:17-30" in result.stdout
    )


def test_R32_clones_in_docs_pass(billing: Path, tmp_path: Path):
    text = "The release takes these steps, in this order, on every platform.\n" * 12
    (billing / "docs" / "a.md").write_text(text)
    (billing / "docs" / "b.md").write_text(text)
    commit(billing)
    result = run(billing, "duplication", path=fake_jscpd(tmp_path, "no-clone.json"))
    assert result.returncode == 0, result.stdout + result.stderr
    formats = jscpd_option(tmp_path, "--format").split(",")
    code = ["javascript", "jsx", "python", "rust", "tsx", "typescript"]
    assert sorted(formats) == code
    assert jscpd_option(tmp_path, "--min-lines") == "5"


def test_R32_duplication_skips_a_push(billing: Path):
    result = run(billing, "duplication", base=None)
    assert result.returncode == 0
    assert "not a pull request" in result.stdout
    assert "duplication skipped" in result.stdout


def test_R35_duplication_leaves_out_not_code_folders(billing: Path, tmp_path: Path):
    principles = billing / "docs" / "alpha" / "principles.toml"
    principles.write_text('not_code = ["examples", "docs/*/runs"]\n' + PRINCIPLES)
    for folder in ("examples", "docs/a/runs", "docs/a/b/runs"):
        (billing / folder).mkdir(parents=True)
    commit(billing)
    bindir = fake_jscpd(tmp_path, "no-clone.json")
    assert run(billing, "duplication", path=bindir).returncode == 0
    assert jscpd_option(tmp_path, "--ignore") == (
        "./.claude/**,./examples/**,./docs/a/runs/**"
    )


def test_R32_untracked_files_are_left_out(billing: Path, tmp_path: Path):
    """No commit has them. A name's glob characters stand for themselves."""
    files = ("src/[id].ts", "src/{a,b}?.py", "src/sp ace.rs", "src/notes.txt")
    for name in (*files, "drafts/a.py", "drafts/deep/b.py"):
        (billing / name).parent.mkdir(parents=True, exist_ok=True)
        (billing / name).write_text("x = 1\n")
    git(billing, "commit", "-q", "--allow-empty", "-m", "change")
    (billing / "src/orders.py").write_text("def one() -> int:\n    return 2\n")
    git(billing, "commit", "-q", "-a", "-m", "change")
    bindir = fake_jscpd(tmp_path, "no-clone.json")
    assert run(billing, "duplication", path=bindir).returncode == 0
    assert jscpd_option(tmp_path, "--ignore").split(",") == [
        "./.claude/**",
        "./drafts/**",
        "./src/[[]id[]].ts",
        "./src/sp ace.rs",
        "./src/[{]a?b[}][?].py",
    ]


INVOICE, ORDER = total_function("invoice_total"), total_function("order_total")
EDITED_ORDER = ORDER.replace("> 10", "> 12").replace("// 2", "// 3")
AUDIT = """\
    if discount > total:
        audit.record("discount", total, discount, reason="too large")
        discount = max(0, total - minimum_charge(lines))
    for line in lines:
        if line["quantity"] == 0:
            audit.record("empty", line["price"], line["quantity"])
            raise EmptyLine(line["price"], line["quantity"])
"""
HELP = """\
def usage() -> None:
    print("Usage: bill <file>")
    print("Reads the lines of one invoice.")
    print("Prints the total of the lines.")
    print("Takes the discount from the file.")
    print("Fails on a negative total.")
"""


def rewritten(text: str) -> str:
    """`text` with two variables renamed, on six lines in a row and one more."""
    return text.replace("quantity", "count").replace("price", "cost")


OLD = {"src/a.py": INVOICE, "src/b.py": f"X = 1\n\n\n{ORDER}"}

# Per case: main's files, the files the branch writes (None: deletes), and the
# clone the check names, if any. `clones/<case>.json` is what jscpd 5.4.4 wrote
# for that branch.
CLONES: dict[str, tuple[dict[str, str], dict[str, str | None], str]] = {
    # jscpd marks the pair a.py and b.py as the new one.
    "third-copy": (
        OLD,
        {"src/ab.py": total_function("third_total")},
        "src/ab.py:1: duplication/new-clone: lines 1-14 repeat src/a.py:1-14",
    ),
    "odd-path": (
        {"src/a.py": INVOICE},
        {'my dir/b "1".py': ORDER},
        'my dir/b "1".py:1: duplication/new-clone: lines 1-14 repeat src/a.py:1-14',
    ),
    # A one-line edit just before the clone's last line.
    "edit-completes-a-copy": (
        {"src/a.py": INVOICE, "src/b.py": ORDER.replace("negative", "bad")},
        {"src/b.py": ORDER},
        "src/b.py:1: duplication/new-clone: lines 1-14 repeat src/a.py:1-14",
    ),
    "deletion-completes-a-copy": (
        {
            "src/a.py": INVOICE,
            "src/b.py": ORDER.replace("    if total", "    log()\n    if total"),
        },
        {"src/b.py": ORDER},
        "src/b.py:1: duplication/new-clone: lines 1-14 repeat src/a.py:1-14",
    ),
    "two-new-copies": (
        {"README.md": "Billing.\n"},
        {"src/a.py": INVOICE, "src/b.py": ORDER},
        "src/a.py:1: duplication/new-clone: lines 1-14 repeat src/b.py:1-14",
    ),
    # git takes lines of the copy for lines of the function it copies, so which
    # of the two is the copy isn't known.
    "edited-then-copied-below": (
        {"src/a.py": INVOICE},
        {
            "src/a.py": EDITED_ORDER.replace("order_total", "invoice_total")
            + f"\n\n{EDITED_ORDER}"
        },
        "src/a.py:1: duplication/new-clone: lines 1-14 repeat src/a.py:17-30",
    ),
    "same-block-into-both": (
        OLD,
        {
            name: text.replace("    if total", f"{AUDIT}    if total")
            for name, text in OLD.items()
        },
        "src/a.py:1: duplication/new-clone: lines 1-21 repeat src/b.py:4-24",
    ),
    # What is left of the old clone ends, or starts, inside the edited line.
    "edit-cuts-the-end": (
        OLD,
        {"src/b.py": OLD["src/b.py"].replace("discount // 2", "discount // 3 + 1")},
        "",
    ),
    "edit-cuts-the-start": (
        OLD,
        {"src/b.py": OLD["src/b.py"].replace("total = 0", "total = 7 * 0")},
        "",
    ),
    "same-fix-in-both": (
        OLD,
        {name: text.replace("> 10", "> 12") for name, text in OLD.items()},
        "",
    ),
    # The same six lines in a row rewritten in both, beside a new function in one.
    "same-rewrite-in-both": (
        OLD,
        {
            "src/a.py": f"{rewritten(OLD['src/a.py'])}\n\n{HELP}",
            "src/b.py": rewritten(OLD["src/b.py"]),
        },
        "",
    ),
    "moved-and-edited": (
        OLD,
        {
            "src/b.py": None,
            "lib/c.py": OLD["src/b.py"].replace("discount // 2", "discount // 3 + 1"),
        },
        "",
    ),
    # jscpd doesn't call it new, though git has every line of it as added.
    "function-moved": (
        OLD,
        {"src/b.py": "X = 1\n", "src/c.py": f"Y = 2\n\n\n{ORDER}"},
        "",
    ),
}


@pytest.mark.parametrize("case", CLONES)
def test_R32_only_the_clones_a_branch_adds_fail(repo: Path, tmp_path: Path, case: str):
    before, after, named = CLONES[case]
    git(repo, "checkout", "-q", "main")
    write_files(repo, before)
    git(repo, "checkout", "-q", "-B", "feature")
    write_files(repo, after)
    bindir = fake_jscpd(tmp_path, f"clones/{case}.json")
    result = run(repo, "duplication", path=bindir)
    found = [ln for ln in result.stdout.splitlines() if "duplication/" in ln]
    assert [
        ln.removesuffix(": keep one copy and use it in both places.") for ln in found
    ] == ([named] if named else []), result.stdout + result.stderr
    assert result.returncode == (1 if named else 0)


def test_R32_clones_are_compared_where_the_branch_started(
    billing: Path, tmp_path: Path
):
    start = git(billing, "rev-parse", "main")
    git(billing, "checkout", "-q", "main")
    (billing / "src" / "orders.py").unlink()  # main drops a copy later
    commit(billing)
    git(billing, "checkout", "-q", "feature")
    (billing / "README.md").write_text("unrelated\n")
    commit(billing)
    bindir = fake_jscpd(tmp_path, "no-clone.json")
    assert run(billing, "duplication", path=bindir).returncode == 0
    assert jscpd_option(tmp_path, "--baseline-from-ref") == start


@pytest.mark.parametrize(
    ("does", "says"),
    [
        (["echo 'config file .jscpd.json line 1: bad key' >&2", "exit 1"], "bad key"),
        ([], "JSON report can't be read"),  # it exits 0 and writes no report
        (["echo '{' > \"$out\""], "JSON report can't be read"),
        (['echo null > "$out"'], "JSON report can't be read"),
        (['echo \'{"duplicates": [{}]}\' > "$out"'], "JSON report can't be read"),
    ],
)
def test_R32_a_failing_jscpd_is_neither_a_pass_nor_a_clone(
    billing: Path, tmp_path: Path, does: list[str], says: str
):
    (billing / "README.md").write_text("unrelated\n")
    commit(billing)
    result = run(billing, "duplication", path=fake_jscpd(tmp_path, does=does))
    assert result.returncode == 1
    assert "jscpd couldn't compare" in result.stdout
    assert says in result.stdout
    assert "duplication/new-clone" not in result.stdout


def test_R32_a_base_that_shares_no_history_fails(repo: Path, tmp_path: Path):
    git(repo, "checkout", "-q", "--orphan", "unrelated")
    commit(repo)
    result = run(repo, "duplication", path=fake_jscpd(tmp_path, "no-clone.json"))
    assert result.returncode == 1
    assert "fetch-depth: 0" in result.stdout
