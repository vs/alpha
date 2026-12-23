"""Adopted recipes: a repo's own tools, as a recipe."""

import copy
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

import pytest
from helpers import git, run_cli, shell_recipe

from alpha import recipe_cli
from alpha.answers import AnswersError, drafted_recipes
from alpha.recipes import RecipeBook, read_proofs, recipe_hash

KIT = RecipeBook().data("python")


def adopted(**fields: Any) -> dict[str, Any]:
    return {"adopted": True, "extends": "python", **fields}


def load(entry: dict[str, Any], name: str = "api-python") -> Any:
    return drafted_recipes({name: entry})[name]


def test_adopted_needs_its_own_name():
    with pytest.raises(AnswersError, match='e.g. "api-python"'):
        load(adopted(), name="python")


def test_R49_a_recipe_may_name_one_run_command():
    assert load(shell_recipe(), "sh").commands["run"] == ""
    raw = copy.deepcopy(shell_recipe())
    raw["commands"]["run"] = "sh bin/serve.sh"
    assert load(raw, "sh").commands["run"] == "sh bin/serve.sh"
    raw["commands"]["run"] = "sh a.sh\nsh b.sh"
    with pytest.raises(AnswersError, match=r"commands\.run"):
        load(raw, "sh")


def test_adopted_may_have_no_templates():
    raw = shell_recipe()
    raw["templates"] = {}
    with pytest.raises(AnswersError, match="templates: is empty"):
        load(raw, "sh")
    recipe = load({**raw, "adopted": True}, "sh")
    assert recipe.adopted and recipe.templates == {}


def test_adopted_bootstrap_must_be_empty():
    raw = {**shell_recipe(), "adopted": True, "bootstrap": ["pip install x"]}
    with pytest.raises(AnswersError, match="doesn't install tools") as e:
        load(raw, "sh")
    assert "step of the compliance plan" in str(e.value)


def test_adopted_test_may_be_empty():
    raw = copy.deepcopy(shell_recipe())
    raw["commands"]["test"] = ""
    raw["allow"] = []  # its rule named the test command's tool
    with pytest.raises(AnswersError, match=r"commands\.test: is empty"):
        load(raw, "sh")
    assert load({**raw, "adopted": True}, "sh").commands["test"] == ""
    raw["commands"]["setup"] = ""
    with pytest.raises(AnswersError, match=r"commands\.setup: is empty"):
        load({**raw, "adopted": True}, "sh")


def test_extends_fills_from_the_kit():
    recipe = load(adopted())
    kit = RecipeBook().get("python")
    # The kit's [adopt] variants keep alpha's own folder out of the checks.
    assert recipe.commands == {**kit.commands, **KIT["adopt"]["commands"]}
    assert recipe.commands["lint"].endswith("--extend-exclude .claude")
    assert recipe.baselines["lint"].command.endswith("--extend-exclude .claude")
    assert recipe.baselines["lint"].file_command == kit.baselines["lint"].file_command
    assert [r.id for r in recipe.rules] == [r.id for r in kit.rules]
    assert recipe.ignores == kit.ignores
    assert recipe.lockfiles == kit.lockfiles and recipe.ci == kit.ci
    assert set(recipe.baselines) == set(kit.baselines)
    # Nothing that installs or writes into the repo comes along.
    assert recipe.bootstrap == [] and recipe.templates == {} and recipe.why == {}
    assert recipe.coverage == ""


def test_extends_drops_readers_of_changed_steps():
    recipe = load(adopted(commands={"typecheck": "uv run mypy ."}))
    assert recipe.commands["typecheck"] == "uv run mypy ."
    assert recipe.commands["lint"] == KIT["adopt"]["commands"]["lint"]
    assert "typecheck" not in recipe.baselines and "lint" in recipe.baselines
    own = {
        "command": "uv run mypy .",
        "pattern": r"^(?P<file>[^:]+):\d+: error: .*\[(?P<rule>[\w-]+)\]$",
    }
    recipe = load(
        adopted(commands={"typecheck": "uv run mypy ."}, baseline={"typecheck": own})
    )
    assert recipe.baselines["typecheck"].command == "uv run mypy ."


def test_changed_lint_file_drops_the_lint_reader():
    entry = adopted(commands={"lint_file": "uv run ruff check --select E {file}"})
    recipe = load(entry)  # no baseline section needed
    assert "lint" not in recipe.baselines and "typecheck" in recipe.baselines


def test_extends_unknown_stack():
    with pytest.raises(AnswersError, match=r"extends: 'cobol' isn't a kit recipe") as e:
        load(adopted(extends="cobol"))
    assert "python" in str(e.value)


def test_extends_needs_adopted():
    entry = {**shell_recipe(), "extends": "python"}
    with pytest.raises(AnswersError, match="isn't adopted"):
        load(entry, "sh")


def test_adopted_hash_covers_the_entry():
    entry = adopted(commands={"typecheck": "uv run mypy ."})
    proofs = {"api-python": recipe_hash(entry)}
    drafted_recipes({"api-python": entry}, require_proven=True, proofs=proofs)
    changed = {**entry, "extends": "typescript"}
    with pytest.raises(AnswersError, match="not proven since it last changed"):
        drafted_recipes({"api-python": changed}, require_proven=True, proofs=proofs)


# --- proving an adopted recipe on the repo (alpha recipe try) ---

READER = r"^(?P<file>[^:\s]+):\d+: (?P<rule>E\d+)"


def _repo_with(tmp_path: Path, commands: dict[str, str], **extra: Any) -> Path:
    root = tmp_path / "repo"
    (root / "svc").mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    (root / "svc" / "app.txt").write_text("committed\n")
    (root / "svc" / "findings.txt").write_text("a.py:1: E1\na.py:2: E1\nb.py:1: E2\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "feat: Start")
    recipe: dict[str, Any] = {
        **shell_recipe(),
        "adopted": True,
        "templates": {},
        "allow": [],
    }
    recipe["commands"] = {**recipe["commands"], "test": "true", **commands}
    recipe.update(extra)
    project = root / ".claude/alpha/project.json"
    project.parent.mkdir(parents=True)
    components = [{"name": "svc", "path": "svc", "stack": "svc-sh"}]
    project.write_text(
        json.dumps({"components": components, "recipes": {"svc-sh": recipe}})
    )
    return root


def _try(root: Path, report: list[str] | None = None) -> str | None:
    return recipe_cli.try_recipe(root, "svc-sh", report)


def _worktrees(root: Path) -> int:
    return len(git(root, "worktree", "list").splitlines())


def test_try_adopted_proves_on_head(tmp_path: Path, git_env: None):
    root = _repo_with(tmp_path, {"lint": "grep -q committed app.txt"})
    (root / "svc" / "app.txt").write_text("edited\n")  # not committed: not seen
    report: list[str] = []
    assert _try(root, report) is None
    assert report[0].startswith("on svc at ")
    saved = json.loads((root / ".claude/alpha/project.json").read_text())
    assert "proven_hash" not in saved["recipes"]["svc-sh"]
    assert "svc-sh" in read_proofs(root)
    assert (root / "svc" / "app.txt").read_text() == "edited\n"


def test_try_adopted_reports_legacy_findings(tmp_path: Path, git_env: None):
    reader = {"command": "cat findings.txt", "pattern": READER}
    root = _repo_with(tmp_path, {"lint": "false"}, baseline={"lint": reader})
    report: list[str] = []
    assert _try(root, report) is None
    assert report[1:] == ["svc: lint: 3 findings in 2 files"]
    done = run_cli("recipe", "try", str(root), "svc-sh")
    assert done.returncode == 0, done.stderr
    assert "svc: lint: 3 findings in 2 files (to baseline)" in done.stdout


def test_try_adopted_unreadable_failure(tmp_path: Path, git_env: None):
    reader = {"command": "echo crashed", "pattern": READER}
    root = _repo_with(tmp_path, {"lint": "false"}, baseline={"lint": reader})
    problem = _try(root)
    assert problem is not None and "reads no findings" in problem
    reader = {"command": "echo crashed", "json": {"items": "x.*", "file": "f"}}
    root = _repo_with(tmp_path / "j", {"lint": "false"}, baseline={"lint": reader})
    problem = _try(root)
    assert problem is not None and "isn't JSON" in problem


def test_try_adopted_failing_check_without_a_reader(tmp_path: Path, git_env: None):
    root = _repo_with(tmp_path, {"typecheck": "sh -c 'echo nope; exit 2'"})
    problem = _try(root)
    assert problem is not None
    assert "Add [baseline.typecheck]" in problem and "nope" in problem


@pytest.mark.parametrize(
    ("commands", "problem"),
    [
        ({"setup": "echo no network; exit 3"}, "failed in svc (exit 3)"),
        ({"lint": "false"}, 'svc: "false" fails'),
    ],
    ids=["setup", "check"],
)
def test_a_command_that_fails_leaves_an_adopted_recipe_unproven(
    tmp_path: Path, git_env: None, commands: dict[str, str], problem: str
):
    root = _repo_with(tmp_path, commands)
    found = _try(root)
    assert found is not None and problem in found
    assert read_proofs(root) == {}


def test_a_setup_that_hangs_leaves_an_adopted_recipe_unproven(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(recipe_cli, "_TIMEOUT_SECONDS", 0.5)
    root = _repo_with(tmp_path, {"setup": "sleep 5"})
    found = _try(root)
    assert found is not None and '"sleep 5" took longer than 0.5s' in found
    assert read_proofs(root) == {}


def test_try_adopted_unformatted(tmp_path: Path, git_env: None):
    root = _repo_with(tmp_path, {"format_check": "false"})
    problem = _try(root)
    assert problem is not None and 'commands.format_check to ""' in problem


def test_try_adopted_needs_a_component(tmp_path: Path, git_env: None):
    root = _repo_with(tmp_path, {})
    project = root / ".claude/alpha/project.json"
    data = json.loads(project.read_text())
    data["components"] = []
    project.write_text(json.dumps(data))
    problem = _try(root)
    assert problem is not None and "No component uses the svc-sh recipe" in problem


def test_try_adopted_component_without_a_folder(tmp_path: Path, git_env: None):
    root = _repo_with(tmp_path, {})
    project = root / ".claude/alpha/project.json"
    data = json.loads(project.read_text())
    data["components"][0]["path"] = "planned"
    project.write_text(json.dumps(data))
    problem = _try(root)
    assert problem is not None
    assert "planned has no committed files, so there are no tools to adopt" in problem
    assert "alpha apply then writes its skeleton" in problem
    assert _worktrees(root) == 1


def test_R44_try_adopted_reads_a_checkout_hook_that_isnt_utf8(
    tmp_path: Path, git_env: None
):
    root = _repo_with(tmp_path, {})
    hook = root / ".git/hooks/post-checkout"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nprintf 'caf\\351\\n' >&2\n")
    hook.chmod(0o755)
    assert _try(root) is None


def test_try_adopted_removes_its_worktree(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch
):
    ok = _repo_with(tmp_path / "ok", {})
    assert _try(ok) is None and _worktrees(ok) == 1
    failing = _repo_with(tmp_path / "fail", {"lint": "false"})
    assert _try(failing) is not None and _worktrees(failing) == 1
    monkeypatch.setattr(recipe_cli, "_TIMEOUT_SECONDS", 0.5)
    slow = _repo_with(tmp_path / "slow", {"lint": "sleep 5"})
    problem = _try(slow)
    assert problem is not None and "took longer than" in problem
    assert _worktrees(slow) == 1


@pytest.fixture
def scratch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The temporary folder, behind a link as macOS's is."""
    folder = tmp_path / "scratch"
    folder.mkdir()
    link = tmp_path / "link"
    link.symlink_to(folder)
    monkeypatch.setattr(tempfile, "tempdir", str(link))
    return folder


@pytest.mark.parametrize("stop", [KeyboardInterrupt, OSError])
@pytest.mark.parametrize("during", ["run_command", "git"])
def test_a_stopped_try_adopted_removes_its_worktree(
    tmp_path: Path,
    git_env: None,
    monkeypatch: pytest.MonkeyPatch,
    scratch: Path,
    during: str,
    stop: type[BaseException],
):
    root = _repo_with(tmp_path, {})
    real = getattr(recipe_cli, during)

    def stopped(*args: Any, **options: Any) -> Any:
        done = real(*args, **options)
        if during == "run_command" or "add" in args:
            assert _worktrees(root) == 2
            raise stop
        return done

    monkeypatch.setattr(recipe_cli, during, stopped)
    with pytest.raises(stop):
        _try(root)
    assert _worktrees(root) == 1 and not list(scratch.iterdir())


def test_try_adopted_removes_the_worktree_a_checkout_hook_refuses(
    tmp_path: Path, git_env: None, scratch: Path
):
    root = _repo_with(tmp_path, {})
    hook = root / ".git/hooks/post-checkout"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho no checkout today >&2\nexit 1\n")
    hook.chmod(0o755)
    problem = _try(root)
    assert problem is not None and "git couldn't make a worktree" in problem
    assert "(no checkout today)" in problem
    assert _worktrees(root) == 1 and not list(scratch.iterdir())


def test_an_interrupted_removal_still_forgets_the_worktree(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch, scratch: Path
):
    root = _repo_with(tmp_path, {})
    real = recipe_cli.git
    interrupted: list[str] = []

    def stopped(target: Path, *args: str) -> Any:
        if "remove" in args and not interrupted:
            interrupted.append(args[-1])
            (Path(args[-1]) / ".git").unlink()
            raise KeyboardInterrupt
        return real(target, *args)

    monkeypatch.setattr(recipe_cli, "git", stopped)
    with pytest.raises(KeyboardInterrupt):
        _try(root)
    assert interrupted and _worktrees(root) == 1 and not list(scratch.iterdir())


def test_try_adopted_removes_a_broken_worktree_with_a_read_only_folder(
    tmp_path: Path, git_env: None, scratch: Path
):
    lint = "rm ../.git && mkdir cache && touch cache/a && chmod 500 cache"
    root = _repo_with(tmp_path, {"lint": lint})
    assert _try(root) is None
    assert _worktrees(root) == 1 and not list(scratch.iterdir())


def test_try_adopted_removes_only_its_own_worktree(
    tmp_path: Path, git_env: None, scratch: Path
):
    root = _repo_with(tmp_path, {"lint": "git worktree lock .. && rm ../.git"})
    kept, away = tmp_path / "kept/repo", tmp_path / "away/repo"
    git(root, "worktree", "add", "-q", "--detach", str(kept))
    git(root, "worktree", "add", "-q", "--detach", str(away))
    shutil.move(away, tmp_path / "unmounted")
    assert _try(root) is None
    listed = git(root, "worktree", "list", "--porcelain").splitlines()
    paths = {line.split(" ", 1)[1] for line in listed if line.startswith("worktree ")}
    assert paths == {str(path.resolve()) for path in (root, kept, away)}
    assert not list(scratch.iterdir())
    assert (kept / "svc/app.txt").read_text() == "committed\n"
