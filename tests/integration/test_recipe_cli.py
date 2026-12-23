import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
from helpers import (
    SCENARIOS,
    adoption_answers,
    existing_repo,
    git,
    install,
    prove,
    run_cli,
    shell_recipe,
    single_component,
)
from test_defaults import make_source

from alpha import cli, toml_write
from alpha.answers import AnswersError, load_answers
from alpha.defaults import DefaultsError, Source
from alpha.generate import GenerateError, project_book
from alpha.recipe_cli import save_recipe
from alpha.recipes import (
    RECIPES_DIR,
    RecipeBook,
    RecipeError,
    recipe_hash,
    record_proof,
)


def project(tmp_path: Path, recipe: dict[str, Any] | None = None) -> Path:
    path = tmp_path / ".claude/alpha/project.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"recipes": {"shell": recipe or shell_recipe()}}))
    return tmp_path


def recipes_of(target: Path) -> dict[str, Any]:
    return json.loads((target / ".claude/alpha/project.json").read_text())["recipes"]


def test_list_shows_the_kit_stacks(capsys: pytest.CaptureFixture[str]):
    assert cli.main(["recipe", "list"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "python (proven)" in lines and "typescript (proven)" in lines


def test_check_ok_and_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    target = project(tmp_path)
    assert cli.main(["recipe", "check", str(target), "shell"]) == 0
    assert capsys.readouterr().out.strip() == "ok"
    bad = shell_recipe()
    bad["commands"]["test"] = ""
    target = project(tmp_path / "bad", bad)
    assert cli.main(["recipe", "check", str(target), "shell"]) == 1
    assert "recipes.shell.commands.test" in capsys.readouterr().err


def test_check_unknown_stack(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    target = project(tmp_path)
    assert cli.main(["recipe", "check", str(target), "rust"]) == 1
    assert 'no drafted recipe for "rust"' in capsys.readouterr().err


def test_R44_a_drafted_recipe_needs_a_local_proof(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    target = project(tmp_path)
    assert cli.main(["recipe", "try", str(target), "shell"]) == 0
    out = capsys.readouterr()
    assert out.out.strip() == "ok: shell recipe proven"
    assert "alpha: try: sh tests/setup.sh" in out.err
    saved = recipes_of(target)["shell"]
    assert "proven_hash" not in saved
    proofs = json.loads((target / ".claude/alpha/state/proofs.json").read_text())
    assert proofs == {"shell": recipe_hash(saved)}


def leftovers(tmp_path: Path) -> list[str]:
    return [p.name for p in Path(tmp_path).glob("alpha-try-*")]


def test_try_failure_names_the_command_and_cleans_up(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    recipe = shell_recipe()
    recipe["commands"]["lint"] = "sh -c 'echo bad style; exit 3'"
    target = project(tmp_path / "p", recipe)
    assert cli.main(["recipe", "try", str(target), "shell"]) == 1
    err = capsys.readouterr().err
    assert "sh -c 'echo bad style; exit 3'" in err and "bad style" in err
    assert "Fix the recipe's lint command" in err
    assert "proven_hash" not in recipes_of(target)["shell"]
    assert leftovers(tmp_path) == []


def test_try_says_to_install_a_missing_tool(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    recipe = shell_recipe()
    recipe["commands"]["setup"] = "no-such-tool-xyz sync"
    target = project(tmp_path, recipe)
    assert cli.main(["recipe", "try", str(target), "shell"]) == 1
    assert "install no-such-tool-xyz" in capsys.readouterr().err


def test_try_finds_the_missing_tool_after_cd(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    recipe = shell_recipe()
    recipe["commands"]["setup"] = "cd . && no-such-tool-xyz sync"
    target = project(tmp_path, recipe)
    assert cli.main(["recipe", "try", str(target), "shell"]) == 1
    err = capsys.readouterr().err
    assert "no-such-tool-xyz wasn't found: install no-such-tool-xyz" in err
    assert "package manager" in err


def test_try_stops_a_command_that_hangs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr("alpha.recipe_cli._TIMEOUT_SECONDS", 0.5)
    recipe = shell_recipe()
    recipe["commands"]["setup"] = "sh -c 'sleep 5'"
    target = project(tmp_path, recipe)
    assert cli.main(["recipe", "try", str(target), "shell"]) == 1
    err = capsys.readouterr().err
    assert "took longer than 0.5s" in err
    assert "waits for input" in err


def scenario_with_shell(target: Path, recipe: dict[str, Any]) -> None:
    data = json.loads((SCENARIOS / "python-ml-single.json").read_text())
    single_component(data, dict(data["components"][0], stack="shell"))
    data["recipes"] = {"shell": recipe}
    path = target / ".claude/alpha/project.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def test_an_unproven_recipe_is_refused(tmp_path: Path):
    """A drafted recipe is refused until alpha recipe try proves it."""
    scenario_with_shell(tmp_path, shell_recipe())
    with pytest.raises(
        GenerateError, match=r"recipes\.shell: not proven.*alpha recipe try"
    ):
        install(tmp_path)


def test_a_recipe_edited_after_try_is_refused(tmp_path: Path):
    """An edit after the proof makes the recipe unproven again."""
    recipe = shell_recipe()
    edited = {**recipe, "commands": {**recipe["commands"], "lint": "true"}}
    scenario_with_shell(tmp_path, edited)
    record_proof(tmp_path, "shell", recipe)
    with pytest.raises(GenerateError, match=r"not proven since it last changed"):
        install(tmp_path)


def kit_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The recipes folder of a kit whose Python and Rust recipes a test edits."""
    source = make_source(tmp_path / "kit")
    recipes = source.path / "recipes"
    shutil.copytree(RECIPES_DIR, recipes)
    monkeypatch.setenv("ALPHA_SOURCE", str(source.path))
    return recipes


def edit_recipe(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


def adopting_repo(tmp_path: Path) -> Path:
    """A repo whose adopted recipe, extending the kit's Python one, is proven."""
    target = tmp_path / "p"
    adoption_answers(target)
    (target / "LICENSE").write_text("MIT License\n")
    return target


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('typecheck = "uv run pyright"', 'typecheck = "uv run pyright --stats"'),
        ("deptry . --extend-exclude .claude", "deptry src --extend-exclude .claude"),
        ("--output-format concise", "--output-format pylint"),
        ('setup = "uv sync"', 'setup = "uv sync --all-groups"'),
        ("--check --extend-exclude", "--check --quiet --extend-exclude"),
    ],
    ids=["command", "adopt-command", "baseline-reader", "setup", "format-check"],
)
def test_R44_a_kit_recipe_edit_voids_the_proof(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    old: str,
    new: str,
):
    recipes = kit_checkout(tmp_path, monkeypatch)
    target = adopting_repo(tmp_path)
    check = ["answers", "check", str(target / ".claude/alpha/project.json")]
    assert cli.main(check) == 0
    edit_recipe(recipes / "python.toml", old, new)
    assert cli.main(check) == 1
    err = capsys.readouterr().err
    assert "recipes.ml-python: not proven since it last changed, or the kit's" in err
    assert 'Run "alpha recipe try <target> ml-python"' in err
    prove(target)
    assert cli.main(check) == 0


@pytest.mark.parametrize(
    ("stack", "old", "new"),
    [
        ("python", "[commands]", "# Reviewed again.\n[commands]"),
        ("python", "import-linter==2.18", "import-linter==2.19"),
        ("python", "[files]", '[files]\n"extra.toml" = "pyproject.toml.tmpl"'),
        ("python", "uv add --dev", "uv add --quiet --dev"),
        ("rust", "cargo clippy", "cargo clippy --quiet"),
        ("python", 'UV_LOCKED = "1"', 'UV_FROZEN = "1"'),
        ("python", "36300bab3f61b84e19f32b6bd26b7897f3c7e951", "0" * 40),
        ("python", "Add and remove dependencies", "Change dependencies"),
        ("python", 'pyright = "Strict type checking"', 'pyright = "Types"'),
        ("python", "**/*_test.py", "**/*_spec.py"),
        ("python", "ruff format {file}", "ruff format --quiet {file}"),
    ],
    ids=[
        "comment",
        "unused-var",
        "template",
        "bootstrap",
        "another-stack",
        "ci",
        "action-pin",
        "stack-rule",
        "reason",
        "glob",
        "one-file-command",
    ],
)
def test_R44_a_kit_edit_the_try_doesnt_run_keeps_the_proof(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stack: str, old: str, new: str
):
    recipes = kit_checkout(tmp_path, monkeypatch)
    target = adopting_repo(tmp_path)
    edit_recipe(recipes / f"{stack}.toml", old, new)
    assert (
        cli.main(["answers", "check", str(target / ".claude/alpha/project.json")]) == 0
    )


def test_R44_a_step_the_recipe_replaces_keeps_the_proof(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """The kit's own command for it isn't what the project runs."""
    recipes = kit_checkout(tmp_path, monkeypatch)
    entry = {
        "adopted": True,
        "extends": "python",
        "commands": {"typecheck": "uv run mypy ."},
    }
    before = recipe_hash(entry)
    edit_recipe(recipes / "python.toml", "uv run pyright", "uv run pyright --stats")
    assert recipe_hash(entry) == before


def test_R44_a_dated_toolchain_voids_the_proof_once_a_check_uses_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """The kit writes it once, in `vars`: only a CI step of an adopted recipe
    installs it, until one of the checks names it too."""
    rust = kit_checkout(tmp_path, monkeypatch) / "rust.toml"
    entry = {"adopted": True, "extends": "rust"}
    before = recipe_hash(entry)
    edit_recipe(rust, "nightly-2026-11-10", "nightly-2026-12-10")
    assert recipe_hash(entry) == before
    edit_recipe(rust, 'test = "cargo ', 'test = "cargo +${coverage_toolchain} ')
    before = recipe_hash(entry)
    edit_recipe(rust, "nightly-2026-12-10", "nightly-2027-01-10")
    assert recipe_hash(entry) != before


@pytest.mark.parametrize(
    "edit",
    [{"vars": {"unused": "2"}}, {"ci": {"steps": [], "env": {"CI": "1"}}}],
    ids=["unused-var", "ci"],
)
@pytest.mark.parametrize(
    "recipe", [shell_recipe(), {"adopted": True, "extends": "python"}]
)
def test_R44_any_edit_of_the_recipe_itself_voids_the_proof(
    recipe: dict[str, Any], edit: dict[str, Any]
):
    before = recipe_hash({**recipe, "vars": {"unused": "1"}})
    assert recipe_hash({**recipe, "vars": {"unused": "1"}, **edit}) != before


def test_R44_a_proof_doesnt_depend_on_key_order():
    recipe = shell_recipe()
    turned = dict(reversed(recipe.items()))
    turned["commands"] = dict(reversed(recipe["commands"].items()))
    assert recipe_hash(turned) == recipe_hash(recipe)


def proven_project(tmp_path: Path, recipe: dict[str, Any]) -> Path:
    target = drafted_project(tmp_path, recipe)
    prove(target)
    return target


def drafted_project(tmp_path: Path, recipe: dict[str, Any]) -> Path:
    target = project(tmp_path, recipe)
    path = target / ".claude/alpha/project.json"
    data = json.loads(path.read_text())
    data["identity"] = {"slug": "leaf-lens"}
    path.write_text(json.dumps(data))
    return target


def saving_to(src: Source, monkeypatch: pytest.MonkeyPatch) -> Path:
    assert src.user is not None
    monkeypatch.setenv("ALPHA_CONFIG_DIR", str(src.user))
    return src.user / "recipes"


def test_save_writes_the_recipe_to_your_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    src = make_source(tmp_path / "src")
    folder = saving_to(src, monkeypatch)
    target = proven_project(tmp_path / "p", shell_recipe())
    assert save_recipe(target, "shell", src) == folder / "shell.toml"
    assert (
        (folder / "shell.toml")
        .read_text()
        .startswith("# Drafted in the leaf-lens interview and proven there;")
    )
    saved = RecipeBook().get("shell")
    assert saved.proven is False
    assert saved.templates == shell_recipe()["templates"]
    assert saved.commands == {
        **shell_recipe()["commands"],
        "structure": "",
        "run": "",
    }
    assert not (src.path / "recipes").exists()


def test_save_keeps_templates_whose_flat_names_would_collide(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    src = make_source(tmp_path / "src")
    saving_to(src, monkeypatch)
    recipe = shell_recipe()
    recipe["templates"]["tests-setup.sh"] = "echo flat\n"
    target = proven_project(tmp_path / "p", recipe)
    save_recipe(target, "shell", src)
    saved = RecipeBook().get("shell").templates
    assert saved["tests/setup.sh"] == "test 1 -eq 1\n"
    assert saved["tests-setup.sh"] == "echo flat\n"


def test_save_needs_a_folder_for_your_recipes(tmp_path: Path):
    target = proven_project(tmp_path, shell_recipe())
    with pytest.raises(DefaultsError, match="ALPHA_CONFIG_DIR"):
        save_recipe(target, "shell", Source(tmp_path / "plugin", False))


def test_save_refuses_an_unproven_recipe(tmp_path: Path):
    src = make_source(tmp_path / "src")
    target = drafted_project(tmp_path / "p", shell_recipe())
    with pytest.raises(AnswersError, match="not proven"):
        save_recipe(target, "shell", src)


def test_R44_saving_a_recipe_without_templates_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    config = tmp_path / "config"
    monkeypatch.setenv("ALPHA_CONFIG_DIR", str(config))
    adopted = {"adopted": True, "extends": "python"}
    target = proven_project(tmp_path / "p", adopted)
    assert cli.main(["recipe", "save", str(target), "shell"]) == 1
    err = capsys.readouterr().err
    assert "runs one repo's own tools and has no templates to save" in err
    assert not config.exists()


@pytest.mark.parametrize(
    ("answers", "stack", "says"),
    [
        ({"recipes": {"shell": shell_recipe()}}, "rust", "no drafted recipe"),
        ({"recipes": {"shell": shell_recipe()}}, "shell", "not proven"),
        ({"recipes": {"shell": {}}}, "shell", "is missing"),
    ],
)
def test_R44_a_refused_save_exits_1(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    answers: dict[str, Any],
    stack: str,
    says: str,
):
    path = tmp_path / ".claude/alpha/project.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(answers))
    assert cli.main(["recipe", "save", str(tmp_path), stack]) == 1
    assert says in capsys.readouterr().err


@pytest.mark.parametrize("command", ["check", "try", "save"])
def test_R44_unreadable_answers_exit_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str
):
    target = project(tmp_path)
    (target / ".claude/alpha/project.json").write_text("{")
    assert cli.main(["recipe", command, str(target), "shell"]) == 3
    assert "can't be read as the interview answers" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["check", "try", "save"])
@pytest.mark.parametrize("key", ["commands", "baseline", "vars"])
@pytest.mark.parametrize("value", [None, ["x"], [["lint", "x"]], "x"])
def test_R44_a_malformed_adopted_recipe_is_refused_by_name(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    command: str,
    key: str,
    value: object,
):
    entry = {"adopted": True, "extends": "python", key: value}
    target = project(tmp_path, entry)
    assert cli.main(["recipe", command, str(target), "shell"]) == 1
    assert f"recipes.shell.{key}: must be an object" in capsys.readouterr().err


def test_R44_an_extends_that_isnt_text_is_refused_by_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    target = project(tmp_path, {"adopted": True, "extends": 3})
    assert cli.main(["recipe", "check", str(target), "shell"]) == 1
    problem = "recipes.shell.extends: 3 isn't a kit recipe"
    assert capsys.readouterr().err.startswith(problem)


@pytest.mark.parametrize("command", ["check", "try", "save"])
@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("why", {"tool": "half an emoji \ud83d"}),
        ("templates", {"tests/setup.sh": "true\n", "half\ud83d.txt": "x"}),
        ("templates", {"tests/setup.sh": "true\n", "nul\0.txt": "x"}),
        ("rules", [{"id": "no-x", "rule": "nul \0"}]),
    ],
    ids=["surrogate", "surrogate-path", "nul-path", "nul"],
)
def test_R44_text_no_file_can_hold_is_refused_by_name(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
    key: str,
    value: object,
):
    config = tmp_path / "config"
    monkeypatch.setenv("ALPHA_CONFIG_DIR", str(config))
    target = proven_project(tmp_path / "p", {**shell_recipe(), key: value})
    assert cli.main(["recipe", command, str(target), "shell"]) == 1
    assert f"recipes.shell.{key}: holds a character" in capsys.readouterr().err
    assert not config.exists()


def test_R44_an_interrupted_save_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    src = make_source(tmp_path / "src")
    folder = saving_to(src, monkeypatch)
    target = proven_project(tmp_path / "p", shell_recipe())
    write = Path.write_text

    def interrupt(self: Path, *args: Any, **kwargs: Any) -> int:
        if self == folder / "shell.toml":
            raise KeyboardInterrupt
        return write(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", interrupt)
    with pytest.raises(KeyboardInterrupt):
        save_recipe(target, "shell", src)
    assert list(folder.iterdir()) == []


@pytest.mark.parametrize("slug", ["leaf\nlens", "leaf\x00lens", "leaf\ud83dlens"])
def test_R44_a_saved_recipe_loads_whatever_the_projects_name_holds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, slug: str
):
    src = make_source(tmp_path / "src")
    folder = saving_to(src, monkeypatch)
    target = proven_project(tmp_path / "p", shell_recipe())
    path = target / ".claude/alpha/project.json"
    data = {**json.loads(path.read_text()), "identity": {"slug": slug}}
    path.write_text(json.dumps(data))
    save_recipe(target, "shell", src)
    first = (folder / "shell.toml").read_text().splitlines()[0]
    assert first.startswith("# Drafted in the leaf?lens interview")
    assert RecipeBook().get("shell").stack == "shell"


def test_R44_a_drafted_recipe_has_no_adopt_table(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """Only a kit recipe's is read, by the adopted recipes that extend it."""
    target = project(tmp_path, {**shell_recipe(), "adopt": [1]})
    assert cli.main(["recipe", "check", str(target), "shell"]) == 1
    assert "recipes.shell.adopt: is set, but only a kit" in capsys.readouterr().err


def test_R44_saving_names_an_identity_it_cant_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    target = proven_project(tmp_path, shell_recipe())
    path = target / ".claude/alpha/project.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "identity": None}))
    assert cli.main(["recipe", "save", str(target), "shell"]) == 1
    assert "identity: must be an object" in capsys.readouterr().err


def test_save_refuses_a_recipe_you_already_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    src = make_source(tmp_path / "src")
    folder = saving_to(src, monkeypatch)
    target = proven_project(tmp_path / "p", shell_recipe())
    save_recipe(target, "shell", src)
    with pytest.raises(AnswersError, match="the kit or your own recipes already have"):
        save_recipe(target, "shell", src)
    (folder / "shell.toml").unlink()
    with pytest.raises(AnswersError, match="you already saved a shell recipe"):
        save_recipe(target, "shell", src)


def test_save_refuses_a_stack_the_kit_has(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    src = make_source(tmp_path / "src")
    saving_to(src, monkeypatch)
    (src.path / "recipes").mkdir()
    (src.path / "recipes/shell.toml").write_text('stack = "shell"\n')
    monkeypatch.setenv("ALPHA_SOURCE", str(src.path))
    target = proven_project(tmp_path / "p", shell_recipe())
    with pytest.raises(AnswersError, match="the kit or your own recipes already have"):
        save_recipe(target, "shell", src)


def test_save_leaves_nothing_when_a_write_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    src = make_source(tmp_path / "src")
    folder = saving_to(src, monkeypatch)
    target = proven_project(tmp_path / "p", shell_recipe())
    write = Path.write_text

    def full_disk(self: Path, *args: Any, **kwargs: Any) -> int:
        if self.suffix == ".toml" and self.parent == folder:
            raise OSError(28, "No space left on device", str(self))
        return write(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", full_disk)
    assert cli.main(["recipe", "save", str(target), "shell"]) == 3
    assert "No space left on device" in capsys.readouterr().err
    assert not (folder / "shell").exists()
    assert not (folder / "shell.toml").exists()


def test_cli_save_exit_codes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    target = proven_project(tmp_path / "p", shell_recipe())
    monkeypatch.setenv("ALPHA_SOURCE", str(tmp_path / "missing"))
    assert cli.main(["recipe", "save", str(target), "shell"]) == 3
    assert "unset it to use the installed plugin" in capsys.readouterr().err
    monkeypatch.delenv("ALPHA_SOURCE")
    monkeypatch.setenv("ALPHA_CONFIG_DIR", str(tmp_path / "config"))
    assert cli.main(["recipe", "save", str(target), "shell"]) == 0
    saved = tmp_path / "config/recipes/shell.toml"
    assert capsys.readouterr().out == (
        f"saved: shell recipe in {saved}; new projects can use it\n"
    )


def broken_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    src = make_source(tmp_path / "src")
    folder = src.path / "recipes"
    folder.mkdir()
    (folder / "bad.toml").write_text("x = [\n")
    gone = {k: v for k, v in shell_recipe().items() if k != "templates"}
    gone["files"] = {"tests/setup.sh": "setup.sh.tmpl"}
    (folder / "gone.toml").write_text(toml_write.dumps(gone))
    monkeypatch.setenv("ALPHA_SOURCE", str(src.path))
    return folder


def test_a_broken_kit_recipe_is_named_with_its_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    folder = broken_source(tmp_path, monkeypatch)
    with pytest.raises(RecipeError, match=rf"{re.escape(str(folder))}/bad.toml"):
        RecipeBook().get("bad")
    with pytest.raises(RecipeError, match=r"gone\.toml.*setup\.sh\.tmpl"):
        RecipeBook().get("gone")


@pytest.mark.parametrize(
    ("line", "problem"),
    [
        ("rules = 3", "rules: must be a list"),
        ("colour = 1", "unknown key colour"),
        ("rules = [", "can't be read"),
        ('coverage = "\xe9"', "can't be read"),
        ("adopt = 3", "adopt: must be an object"),
        ("adopt.commands = 3", "adopt.commands: must be an object"),
        ("adopt.baseline = 3", "adopt.baseline: must be an object"),
        ("adopt.baseline.lint = 3", "adopt.baseline.lint: must be an object"),
        ('adopt.rules = ["x"]', "adopt.rules[0]: must be an object"),
        ('adopt.command.lint = "x"', "adopt: unknown key command"),
        ('adopt.commands.lnt = "x"', "adopt.commands: unknown key lnt"),
        ('adopt.commands.lint_file = "x"', "adopt.commands.lint_file: doesn't say"),
        ("adopt.baseline.test.file = 1", "adopt.baseline.test: unknown key file"),
    ],
)
def test_R44_a_broken_recipe_an_entry_extends_is_named(
    tmp_path: Path, line: str, problem: str
):
    config = tmp_path / "config"
    broken = config / "recipes/mine.toml"
    broken.parent.mkdir(parents=True)
    reader = {"command": "sh lint.sh", "pattern": "^(?P<file>.+):(?P<rule>.+)$"}
    recipe = {**shell_recipe(), "baseline": {"test": reader}}
    text = f"{line}\n{toml_write.dumps(recipe)}"
    broken.write_bytes(text.encode("latin-1"))
    target = project(tmp_path / "p", {"adopted": True, "extends": "mine"})
    env = {"ALPHA_CONFIG_DIR": str(config)}
    done = run_cli("recipe", "check", str(target), "shell", env=env)
    assert done.returncode == 1, done.stderr
    assert "Traceback" not in done.stderr
    assert done.stderr.startswith(str(broken)) and problem in done.stderr
    listed = run_cli("recipe", "list", env=env)
    assert "mine (broken: " in listed.stdout, listed.stderr


def test_R44_every_command_names_a_broken_recipe_an_entry_extends(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch
):
    config = tmp_path / "config"
    monkeypatch.setenv("ALPHA_CONFIG_DIR", str(config))
    mine = config / "recipes/mine.toml"
    shutil.copytree(RECIPES_DIR / "python", config / "recipes/mine")
    shutil.copy(RECIPES_DIR / "python.toml", mine)
    repo = existing_repo(tmp_path / "repo")
    git(repo, "checkout", "-q", "-b", "chore/adopt-alpha")
    data = adoption_answers(repo)
    data["recipes"]["ml-python"]["extends"] = "mine"
    answers = repo / ".claude/alpha/project.json"
    answers.write_text(json.dumps(data))
    prove(repo)
    install(repo)
    shutil.rmtree(repo / ".claude/alpha/state/update")
    committed = run_cli("commit", str(repo))
    assert committed.returncode == 0, committed.stderr
    mine.write_text("rules = 3\n" + toml_write.dumps(shell_recipe()))
    problem = f"{mine}.rules: must be a list"
    for start, *args in (
        ("", "recipe", "check", str(repo), "ml-python"),
        ("", "recipe", "try", str(repo), "ml-python"),
        ("", "answers", "check", str(answers)),
        (f"Fix {mine}: ", "apply", str(repo)),
        (f"Fix {mine}: ", "update", str(repo)),
        ("", "adopt", "gaps", str(repo)),
        ("", "adopt", "next", str(repo)),
        (f"Fix {mine}: ", "adopt", "start", str(repo), "lint"),
        (f"Fix {mine}, then rerun alpha purge: ", "purge", str(repo)),
    ):
        done = run_cli(*args)
        assert done.returncode == 1, (args, done.stdout, done.stderr)
        assert done.stderr.startswith(start + problem), (args, done.stderr)
    mine.write_text("rules = [\n")
    done = run_cli("apply", str(repo))
    assert done.returncode == 1, (done.stdout, done.stderr)
    assert done.stderr.startswith(f"Fix {mine}: {mine}: can't be read"), done.stderr


def test_R44_a_fault_in_the_entry_itself_names_the_answers(tmp_path: Path):
    entry = {"adopted": True, "extends": "python", "rules": 3}
    scenario_with_shell(tmp_path, entry)
    done = run_cli("apply", str(tmp_path))
    assert done.returncode == 1
    fix = "Fix .claude/alpha/project.json: recipes.shell.rules: must be a list"
    assert done.stderr.startswith(fix)


def test_list_keeps_going_past_a_broken_recipe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    broken_source(tmp_path, monkeypatch)
    assert cli.main(["recipe", "list"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "python (proven)" in lines
    assert any(line.startswith("bad (broken: ") for line in lines)
    assert any(line.startswith("gone (broken: ") for line in lines)


def test_saving_a_recipe_keeps_its_project_working(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    src = make_source(tmp_path / "src")
    saving_to(src, monkeypatch)
    target = tmp_path / "proj"
    scenario_with_shell(target, shell_recipe())
    prove(target)
    install(target)
    save_recipe(target, "shell", src)
    answers = load_answers(target / ".claude/alpha/project.json")
    assert answers.book().get("shell").proven is False
    assert project_book(target).get("shell").templates == shell_recipe()["templates"]


def test_save_writes_nothing_when_the_toml_cannot_be_rendered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    src = make_source(tmp_path / "src")
    folder = saving_to(src, monkeypatch)
    target = proven_project(tmp_path / "p", shell_recipe())

    def fail(_: object) -> str:
        raise TypeError("cannot write <class 'float'> at ci.steps")

    monkeypatch.setattr(toml_write, "dumps", fail)
    with pytest.raises(AnswersError, match="can't be written as TOML"):
        save_recipe(target, "shell", src)
    assert not folder.exists()


def test_try_fails_when_commands_create_source_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    recipe = shell_recipe()
    recipe["commands"]["setup"] = "mkdir -p src && touch src/app.sh"
    target = project(tmp_path, recipe)
    assert cli.main(["recipe", "try", str(target), "shell"]) == 1
    err = capsys.readouterr().err
    assert "created source files (src/app.sh)" in err
    assert "no app code" in err
    assert "proven_hash" not in recipes_of(target)["shell"]


def _baselined(command: str) -> dict[str, Any]:
    recipe = shell_recipe()
    recipe["commands"]["lint"] = "true"
    recipe["baseline"] = {
        "lint": {"command": command, "pattern": r"^(?P<file>\S+):\d+: (?P<rule>E\d+)"}
    }
    return recipe


def test_try_proves_a_baseline_reader(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    target = project(tmp_path, _baselined("echo 'All clean, 0 findings'"))
    assert cli.main(["recipe", "try", str(target), "shell"]) == 0


def test_try_refuses_a_baseline_that_reads_findings_on_the_skeleton(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    target = project(tmp_path, _baselined("echo 'summary.txt:0: E0 found 0'"))
    assert cli.main(["recipe", "try", str(target), "shell"]) == 1
    err = capsys.readouterr().err
    assert "reads findings on the clean skeleton" in err and "summary.txt:0" in err
    assert "proven_hash" not in recipes_of(target)["shell"]


def test_try_refuses_a_failing_baseline_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    target = project(tmp_path, _baselined("sh -c 'echo crashed; exit 4'"))
    assert cli.main(["recipe", "try", str(target), "shell"]) == 1
    err = capsys.readouterr().err
    assert "failed (exit 4) on the clean skeleton" in err and "crashed" in err


def test_try_refuses_unreadable_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    recipe = _baselined("echo nope")
    recipe["baseline"]["lint"] = {
        "command": "echo nope",
        "json": {"items": "diagnostics.*", "file": "file"},
    }
    target = project(tmp_path, recipe)
    assert cli.main(["recipe", "try", str(target), "shell"]) == 1
    assert "isn't JSON" in capsys.readouterr().err


@pytest.mark.parametrize("step", ["lint", "baseline"])
def test_R44_try_reads_output_that_isnt_utf8(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], step: str
):
    bad = "sh -c 'printf \"caf\\351\\n\"; exit 1'"
    recipe = _baselined(bad)
    if step == "lint":
        recipe["commands"]["lint"] = bad
    target = project(tmp_path, recipe)
    assert cli.main(["recipe", "try", str(target), "shell"]) == 1
    assert "caf\ufffd" in capsys.readouterr().err
