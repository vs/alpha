import copy
import json
import re
import shutil
import tomllib
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest
from helpers import shell_recipe

from alpha.answers import AnswersError, Component, Traits, drafted_recipes
from alpha.cli import PLUGIN_ROOT
from alpha.defaults import Source
from alpha.recipes import (
    DependencyTool,
    Origin,
    Recipe,
    RecipeBook,
    RecipeError,
    adopted_data,
    component_checks,
    load_recipe,
    module_name,
    recipe_from_data,
    recipe_hash,
    render_component,
    render_template,
    render_workspace,
)
from alpha.registry import BUNDLED, load_registry

FIXTURES = Path(__file__).parents[1] / "fixtures"


def _component(stack: str, kind: str, name: str, path: str) -> Component:
    traits = Traits(False, False, False, False, False, False)
    return Component(name=name, path=path, kind=kind, stack=stack, traits=traits)


def py_component(name: str = "api", path: str = "api") -> Component:
    return _component("python", "backend", name, path)


def ts_component(name: str = "web", path: str = "web") -> Component:
    return _component("typescript", "frontend", name, path)


def test_python_component_files():
    files = render_component(py_component(path="api"), "pico")
    assert set(files) == {
        "api/pyproject.toml",
        "api/tests/test_setup.py",
        "api/.python-version",
    }
    assert files["api/.python-version"] == "3.12\n"
    pp = tomllib.loads(files["api/pyproject.toml"])
    assert pp["tool"]["pyright"]["typeCheckingMode"] == "strict"
    assert pp["project"]["name"] == "pico-api"
    assert pp["tool"]["uv"]["package"] is False


def test_typescript_component_files():
    files = render_component(ts_component(path="web"), "pico")
    assert set(files) == {
        "web/package.json",
        "web/tsconfig.json",
        "web/biome.json",
        "web/tests/setup.test.ts",
        "web/.node-version",
        "web/knip.jsonc",
        "web/pnpm-workspace.yaml",
        "web/.dependency-cruiser.cjs",
    }
    assert files["web/.node-version"] == "26\n"
    tsc = json.loads(files["web/tsconfig.json"])
    assert tsc["compilerOptions"]["strict"] is True
    pkg = json.loads(files["web/package.json"])
    assert pkg["type"] == "module" and pkg["name"] == "pico-web"
    biome = json.loads(files["web/biome.json"])
    # Biome formats YAML since 2.6; the lockfile changes only through pnpm.
    for lockfile in load_recipe("typescript").lockfiles:
        assert f"!**/{lockfile}" in biome["files"]["includes"]
    # A root component would otherwise reformat alpha's own files and the
    # Markdown docs, whose tables Biome (2.6+) aligns.
    assert "!**/.claude" in biome["files"]["includes"]
    assert "!**/*.md" in biome["files"]["includes"]


def test_rust_component_files():
    component = _component("rust", "cli", "cli", "cli")
    files = render_component(component, "pico")
    assert set(files) == {
        "cli/Cargo.toml",
        "cli/clippy.toml",
        "cli/rust-toolchain.toml",
        "cli/tests/setup.rs",
    }
    cargo = tomllib.loads(files["cli/Cargo.toml"])
    assert cargo["package"]["name"] == "pico-cli"
    assert cargo["package"]["edition"] == "2024"
    assert cargo["lints"]["rust"]["unsafe_code"] == "forbid"
    assert cargo["lints"]["clippy"]["pedantic"] == {"level": "warn", "priority": -1}
    toolchain = tomllib.loads(files["cli/rust-toolchain.toml"])["toolchain"]
    # cargo-llvm-cov needs llvm-tools, and the CI step installs this file's.
    assert {"rustfmt", "clippy", "llvm-tools-preview"} <= set(toolchain["components"])
    # The setup test reads the manifest it checks at compile time.
    assert 'include_str!("../Cargo.toml")' in files["cli/tests/setup.rs"]


def test_rust_tools_match_between_bootstrap_and_ci():
    recipe = load_recipe("rust")
    installed = {
        word
        for command in recipe.bootstrap
        if command.startswith("cargo install")
        for word in command.split()
        if "@" in word
    }
    (step,) = [s for s in recipe.ci.steps if "install-action" in s["uses"]]
    assert installed == set(step["with"]["tool"].split(","))


def test_R47_rust_setup_fetches_only_the_hosts_crates():
    assert load_recipe("rust").commands["setup"] == "cargo fetch --target host-tuple"


def test_R19_rust_lints_at_stop():
    rust = load_recipe("rust")
    assert rust.commands["lint_file"] == ""
    assert rust.commands["typecheck"] == rust.commands["lint"]
    comp = {"name": "cli", "path": "cli", "commands": rust.commands}
    checks = {c.id: c for c in component_checks(comp, rust)}
    assert checks["typecheck"].command == rust.commands["lint"]
    assert "stop" in checks["typecheck"].runs


def test_R47_a_dependency_tool_needs_a_why_line():
    rust = load_recipe("rust")
    assert rust.dependency_tools == {
        "insta": DependencyTool(tool="cargo-insta", mise="aqua:mitsuhiko/insta")
    }
    assert "cargo-insta" in rust.why
    insta = {"insta": {"tool": "cargo-insta", "mise": "aqua:mitsuhiko/insta"}}
    with pytest.raises(
        RecipeError, match=r"dependency_tools\.insta\.tool: 'cargo-insta' has no"
    ):
        recipe_from_data(
            "shell", drafted(dependency_tools=insta), "recipes.shell", Origin(None)
        )
    data = drafted(dependency_tools=insta, why={"cargo-insta": "Snapshots"})
    recipe = recipe_from_data("shell", data, "recipes.shell", Origin(None))
    assert recipe.dependency_tools["insta"].mise == "aqua:mitsuhiko/insta"


def test_single_layout_path_dot():
    files = render_component(py_component(path="."), "pico")
    assert set(files) == {"pyproject.toml", "tests/test_setup.py", ".python-version"}


def test_command_keys_complete():
    for s in ("python", "rust", "typescript"):
        assert set(load_recipe(s).commands) == {
            "setup",
            "test",
            "lint",
            "format",
            "format_check",
            "typecheck",
            "structure",
            "format_file",
            "lint_file",
            "run",
        }


def test_unknown_stack_says_how_to_fix():
    with pytest.raises(RecipeError, match="Use one of: python, rust, typescript"):
        load_recipe("cobol")


def _ids(recipe: Recipe, **commands: str) -> list[str]:
    comp = {"name": "api", "path": "api", "commands": {**recipe.commands, **commands}}
    return [c.id for c in component_checks(comp, recipe)]


def test_R33_component_checks_keep_the_ci_order():
    recipe = load_recipe("python")
    steps = ["setup", "format_check", "lint", "typecheck", "structure", "test"]
    assert _ids(recipe) == steps
    assert _ids(recipe, structure="") == [s for s in steps if s != "structure"]
    assert _ids(recipe, lint="", format="f") == [s for s in steps if s != "lint"]
    comp = {"name": "api", "path": "api", "commands": recipe.commands}
    # The Stop hook runs typecheck and structure; CI runs every step.
    assert {c.id: c.runs for c in component_checks(comp, recipe)} == {
        "setup": {"pr"},
        "format_check": {"pr"},
        "lint": {"pr"},
        "typecheck": {"stop", "pr"},
        "structure": {"stop", "pr"},
        "test": {"pr"},
    }


def test_R3_a_component_check_carries_its_recipes_reader():
    recipe = load_recipe("python")
    comp = {"name": "api", "path": "api", "commands": recipe.commands}
    checks = {c.id: c for c in component_checks(comp, recipe)}
    toml = tomllib.loads((PLUGIN_ROOT / "recipes" / "python.toml").read_text())
    lint = checks["lint"]
    assert lint.reader is not None
    assert lint.reader.pattern == toml["baseline"]["lint"]["pattern"]
    assert (lint.scope, lint.folder, lint.unbaselined) == ("component", "api", "")
    assert lint.command == recipe.commands["lint"]
    assert checks["setup"].reader is None
    assert checks["setup"].unbaselined == (
        "setup installs the toolchain; it isn't a check of the code"
    )
    assert checks["format_check"].reader is None
    assert checks["format_check"].unbaselined == (
        "formatting is fixed once, in one commit, instead of baselined"
    )
    with pytest.raises(RecipeError) as e:
        recipe_from_data("sh", _with_baseline({"deploy": {}}), "recipe", Origin(None))
    assert str(e.value) == (
        "recipe.baseline.deploy: isn't a step a baseline can hold. "
        "Use one of: lint, typecheck, structure, test"
    )


def test_structure_step_order():
    steps = _ids(load_recipe("typescript"))
    assert steps.index("typecheck") + 1 == steps.index("structure")
    assert steps.index("structure") + 1 == steps.index("test")


def test_structure_commands():
    assert load_recipe("python").commands["structure"] == "uv run deptry ."
    assert load_recipe("typescript").commands["structure"] == (
        "pnpm knip && pnpm depcruise --config .dependency-cruiser.cjs ."
    )


def test_drafted_recipe_without_structure_valid():
    data = drafted()
    assert "structure" not in data["commands"]
    recipe = recipe_from_data("shell", data, "recipes.shell", Origin(None))
    assert recipe.commands["structure"] == ""
    assert "structure" not in _ids(recipe)


@pytest.mark.parametrize("stack", ["python", "rust", "typescript"])
def test_every_recipe_has_every_check_step_and_pinned_ci_actions(stack: str):
    recipe = load_recipe(stack)
    assert _ids(recipe) == [
        "setup",
        "format_check",
        "lint",
        "typecheck",
        "structure",
        "test",
    ]
    assert recipe.ci.steps, f"{stack}: CI needs a step that installs its toolchain"
    for step in recipe.ci.steps:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", step["uses"])
    assert recipe.ignores
    assert all(isinstance(v, str) for v in recipe.ci.env.values())


def test_recipes_name_no_stack_outside_recipes():
    src = PLUGIN_ROOT / "src" / "alpha"
    found = [
        f"{path.relative_to(src)}:{n}"
        for path in sorted(src.rglob("*.py"))
        for n, line in enumerate(path.read_text().splitlines(), 1)
        if re.search(r"[\"'](python|rust|typescript)[\"']", line)
    ]
    assert found == []


PINNED = {"uses": "x/y@" + "a" * 40, "version": "v4"}


def drafted(**changes: Any) -> dict[str, Any]:
    data = copy.deepcopy(shell_recipe())
    for dotted, value in changes.items():
        *parents, leaf = dotted.split("__")
        target = data
        for part in parents:
            target = target[part]
        if value is DELETE:
            del target[leaf]
        else:
            target[leaf] = value
    return data


DELETE = object()


def test_kit_recipes_are_proven_and_carry_their_templates():
    for stack in ("python", "rust", "typescript"):
        recipe = load_recipe(stack)
        assert recipe.proven is True
        assert any(path.startswith("tests/") for path in recipe.templates)


def test_a_drafted_recipe_loads():
    recipe = recipe_from_data("shell", shell_recipe(), "recipes.shell", Origin(None))
    assert recipe.proven is False
    assert recipe.templates["tests/setup.sh"] == "test 1 -eq 1\n"
    assert recipe.rules == []


def test_a_drafted_recipe_carries_its_rules():
    rules = [{"id": "quote-variables", "rule": "Quote every `$var`."}]
    recipe = recipe_from_data(
        "shell", drafted(rules=rules), "recipes.shell", Origin(None)
    )
    assert [(r.id, r.rule) for r in recipe.rules] == [
        ("quote-variables", "Quote every `$var`.")
    ]


def test_kit_recipes_carry_stack_rules():
    assert [r.id for r in load_recipe("python").rules] == [
        "uv-for-dependencies",
        "typed-boundaries",
        "import-contracts",
    ]
    assert [r.id for r in load_recipe("typescript").rules] == [
        "top-level-imports",
        "unknown-at-boundaries",
        "pnpm-for-dependencies",
    ]
    assert [r.id for r in load_recipe("rust").rules] == [
        "cargo-for-dependencies",
        "typed-boundaries",
        "errors-with-context",
        "tests-beside-code",
    ]


@pytest.mark.parametrize(
    ("changes", "where"),
    [
        ({"commands__setup": ""}, r"recipes\.shell\.commands\.setup"),
        ({"commands__test": DELETE}, r"recipes\.shell\.commands\.test"),
        ({"commands__typecheck": DELETE}, r"recipes\.shell\.commands\.typecheck"),
        ({"commands__format_file": "fmt"}, r"recipes\.shell\.commands\.format_file"),
        ({"bootstrap": "make"}, r"recipes\.shell\.bootstrap"),
        ({"source_globs": ["./src/**"]}, r"recipes\.shell\.source_globs\[0\]"),
        ({"lockfiles": ["/abs.lock"]}, r"recipes\.shell\.lockfiles\[0\]"),
        ({"ignores": ["/out"]}, r"recipes\.shell\.ignores\[0\]"),
        ({"dependency_folders": ["out"]}, r"recipes\.shell\.dependency_folders"),
        ({"dependency_folders": {"a/b": ""}}, r"dependency_folders\.a/b: .*plain"),
        ({"dependency_folders": {"out": "*.tag"}}, r"dependency_folders\.out"),
        ({"why": {"tool": 3}}, r"recipes\.shell\.why"),
        (
            {"ci__steps": [{"uses": "owner/repo@main"}]},
            r"recipes\.shell\.ci\.steps\[0\]",
        ),
        ({"ci__steps": [{"run": "x"}]}, r"recipes\.shell\.ci\.steps\[0\]"),
        ({"ci__env": {"A": 1}}, r"recipes\.shell\.ci\.env"),
        ({"dependabot": 1}, r"recipes\.shell\.dependabot"),
        ({"proven": "yes"}, r"recipes\.shell\.proven"),
        ({"templates": {}}, r"recipes\.shell\.templates"),
        ({"templates": {"tool.cfg": "x"}}, r"recipes\.shell\.templates: .*setup test"),
        ({"templates": {"../x": "y", "tests/a.sh": "z"}}, r"recipes\.shell\.templates"),
        ({"rules": {"id": "a"}}, r"recipes\.shell\.rules: must be a list"),
        ({"rules": ["no x"]}, r"recipes\.shell\.rules\[0\]: must be an object"),
        ({"rules": [{"id": "No X", "rule": "x"}]}, r"recipes\.shell\.rules\[0\]\.id"),
        ({"rules": [{"id": "a", "rule": " "}]}, r"recipes\.shell\.rules\[0\]\.rule"),
        ({"rules": [{"id": "a", "rule": "x\ny"}]}, r"rules\[0\]\.rule: .*line break"),
        ({"rules": [{"id": "a", "rule": "x", "why": "y"}]}, r"rules\[0\]: .*why"),
        (
            {"rules": [{"id": "a", "rule": "x"}, {"id": "a", "rule": "y"}]},
            r"recipes\.shell\.rules\[1\]\.id: 'a' is used twice",
        ),
    ],
)
def test_malformed_recipes_name_the_field(changes: dict[str, Any], where: str):
    with pytest.raises(RecipeError, match=where):
        recipe_from_data("shell", drafted(**changes), "recipes.shell", Origin(None))


@pytest.mark.parametrize(
    ("changes", "where"),
    [
        ({"ignores": ["out/\nsecret"]}, r"recipes\.shell\.ignores\[0\]"),
        ({"dependency_folders": {"o\nut": ""}}, r"recipes\.shell\.dependency_folders"),
        ({"source_globs": ["src/**\n"]}, r"recipes\.shell\.source_globs\[0\]"),
        ({"bootstrap": ["a\nb"]}, r"recipes\.shell\.bootstrap\[0\]"),
        ({"commands__test": "sh a\nsh b"}, r"recipes\.shell\.commands\.test"),
        ({"why": {"tool": "fast\nand small"}}, r"recipes\.shell\.why\.tool"),
        ({"why": {"to\nol": "fast"}}, r"recipes\.shell\.why"),
    ],
)
def test_recipe_text_fields_are_one_line(changes: dict[str, Any], where: str):
    with pytest.raises(RecipeError, match=rf"{where}: .*line break"):
        recipe_from_data("shell", drafted(**changes), "recipes.shell", Origin(None))


@pytest.mark.parametrize(
    "uses",
    [
        "actions/checkout@" + "b" * 40,
        "dtolnay/rust-toolchain@" + "a" * 40,
    ],
)
def test_pinned_ci_actions_are_accepted(uses: str):
    step = {"uses": uses, "version": "v1.2.3"}
    data = drafted(ci__steps=[step])
    assert recipe_from_data("shell", data, "recipes.shell", Origin(None)).ci.steps == [
        step
    ]


def test_kit_recipes_pin_shas():
    book = RecipeBook()
    registry = load_registry(Source(BUNDLED, False))
    for stack in book.kit_stacks():
        for step in book.get(stack).ci.steps:
            assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", step["uses"])
            assert step.get("version"), f"{stack}: {step['uses']} has no version"
            repo, sha = step["uses"].split("@")
            action = registry.action(repo)
            assert (sha, step["version"]) == (action.sha, action.version)


def test_drafted_recipe_tag_refused():
    data = drafted(ci__steps=[{"uses": "x/y@v4"}])
    with pytest.raises(RecipeError, match="full commit SHA") as e:
        recipe_from_data("shell", data, "recipes.shell", Origin(None))
    assert "git ls-remote" in str(e.value)
    raw = {"shell": data}
    with pytest.raises(AnswersError, match="full commit SHA"):
        drafted_recipes(raw)
    # a project generated earlier keeps working
    assert drafted_recipes(raw, generated=True)["shell"].ci.steps == [
        {"uses": "x/y@v4"}
    ]


def test_drafted_recipe_sha_needs_a_version():
    data = drafted(ci__steps=[{"uses": "x/y@" + "c" * 40}])
    with pytest.raises(RecipeError, match="version"):
        recipe_from_data("shell", data, "recipes.shell", Origin(None))


def test_render_template_substitutes_only_the_values_it_is_given():
    text = "$name $slug $HOME ${name} $$x $name_y ${slug}-z $root $members"
    values = {"name": "api", "slug": "pico"}
    assert (
        render_template(text, values)
        == "api pico $HOME api $$x $name_y pico-z $root $members"
    )
    assert render_template(
        "../$root/x [$members]", {"root": "..", "members": '"a"'}
    ) == ('../../x ["a"]')


def test_a_drafted_recipe_cannot_claim_to_be_proven():
    with pytest.raises(AnswersError, match=r"recipes\.shell\.proven: .*less proven"):
        drafted_recipes({"shell": drafted(proven=True)})


@pytest.mark.parametrize(
    "path",
    [".git/hooks/pre-commit", ".claude/settings.json", ".github/workflows/x.yml"],
)
def test_templates_stay_out_of_alpha_and_git_folders(path: str):
    data = drafted(templates={path: "x", "tests/setup.sh": "true\n"})
    with pytest.raises(
        RecipeError, match=rf"recipes\.shell\.templates: .*{re.escape(path)}"
    ):
        recipe_from_data("shell", data, "recipes.shell", Origin(None))


@pytest.mark.parametrize(
    "rule", ["Bash", "Bash(*)", "WebFetch", "Bash(curl:*)", "Read(**)"]
)
def test_allow_rules_are_narrow_and_name_the_recipes_tools(rule: str):
    with pytest.raises(RecipeError, match=r"recipes\.shell\.allow\[0\]"):
        recipe_from_data("shell", drafted(allow=[rule]), "recipes.shell", Origin(None))


def test_an_allow_rule_may_name_a_tool_only_the_bootstrap_runs():
    raw = drafted(bootstrap=["make init"], allow=["Bash(make init:*)"])
    recipe = recipe_from_data("shell", raw, "recipes.shell", Origin(None))
    assert recipe.allow == ["Bash(make init:*)"]


def test_a_drafted_recipe_s_files_are_not_read_from_disk():
    """Only a kit's or a saved recipe has template files; `alpha recipe save`
    moves a drafted one's templates there."""
    raw = drafted(files={"tests/setup.sh": "no-such-file.tmpl"})
    recipe = recipe_from_data("shell", raw, "recipes.shell", Origin(None))
    assert recipe.templates == raw["templates"]


def test_kit_allow_rules_pass_the_same_check():
    for stack in ("python", "rust", "typescript"):
        assert load_recipe(stack).allow


@pytest.mark.parametrize(
    ("changes", "where"),
    [
        ({"ci__steps": [{"uses": "a/b@v1", "with": {"x": None}}]}, r"ci\.steps\[0\]"),
        ({"ci__steps": [{"uses": "a/b@v1", "with": {"x": 1.5}}]}, r"ci\.steps\[0\]"),
        ({"ci__steps": [{"uses": "a/b@v1", "run": "curl x | sh"}]}, r"ci\.steps\[0\]"),
        ({"dependabot": "rust"}, r"dependabot: .*cargo"),
        ({"ci__step": []}, r"recipes\.shell\.ci: .*step"),
        ({"comands": {}}, r"recipes\.shell: .*comands"),
        ({"commands__tst": "x"}, r"recipes\.shell\.commands: .*tst"),
        ({"commands__lint": 3}, r"commands\.lint: must be text"),
        ({"ci__steps": 3}, r"ci\.steps: must be a list"),
        ({"ci__steps": [{**PINNED, "run": "x"}]}, r"ci\.steps\[0\]: unknown key run"),
        ({"ci__steps": [{**PINNED, "with": {"x": 1.5}}]}, r"\[0\]: has a value that"),
        ({"ci__steps": [{**PINNED, "version": 4}]}, r"\[0\]: `version` must be text"),
        ({"ci__steps": [{**PINNED, "version": "v\n4"}]}, r"\[0\]\.version: .*break"),
        ({"coverage_report": "c.xml"}, r"shell\.coverage: is empty"),
        (
            {"coverage": "sh c.sh", "coverage_report": "../c.xml"},
            r"coverage_report: .* must be relative",
        ),
    ],
)
def test_recipe_shape_is_strict(changes: dict[str, Any], where: str):
    with pytest.raises(RecipeError, match=where):
        recipe_from_data("shell", drafted(**changes), "recipes.shell", Origin(None))


# A mistake in each section and in each check between sections, in the order
# `recipe_from_data` reports them: how the error starts, and the changes to a
# drafted recipe that make it.
MISTAKES: tuple[tuple[str, dict[str, Any]], ...] = (
    ("recipe: unknown key colour", {"colour": 1}),
    ("recipe.files: holds a character", {"files": {"a": "\0"}}),
    ("recipe.adopt: is set", {"adopt": {}}),
    ("recipe.vars: 'dir'", {"vars": {"dir": "x"}}),
    ("recipe.adopted: must be true", {"adopted": "yes"}),
    ("recipe.extends: is set", {"extends": "python"}),
    ("recipe.bootstrap[0]: must be non-empty", {"bootstrap": [" "]}),
    ("recipe.bootstrap: must be empty", {"adopted": True, "bootstrap": ["sh x"]}),
    ("recipe.commands.setup: is empty", {"commands": {"setup": ""}}),
    ("recipe.commands.lint_file: doesn't", {"commands": {"lint_file": "x"}}),
    ("recipe.lockfiles: must be a list", {"lockfiles": "x"}),
    ("recipe.manifests: must be a list", {"manifests": "x"}),
    ("recipe.source_globs: must be a list", {"source_globs": "x"}),
    ("recipe.test_globs: must be a list", {"test_globs": "x"}),
    ("recipe.exclude_globs: must be a list", {"exclude_globs": "x"}),
    ("recipe.allow: must be a list", {"allow": "x"}),
    ("recipe.ignores: must be a list", {"ignores": "x"}),
    ("recipe.why: must be an object", {"why": 3}),
    ("recipe.ci.steps[0]: must be an object", {"ci": {"steps": ["x"]}}),
    ("recipe.ci.env: must map", {"ci": {"env": {"A": 1}}}),
    ("recipe.dependabot: 'rust'", {"dependabot": "rust"}),
    ("recipe.coverage_report: is empty", {"coverage": "sh cover.sh"}),
    ("recipe.proven: must be true", {"proven": "yes"}),
    ("recipe.templates: is empty", {"templates": {}}),
    ("recipe.workspace: is set", {"workspace": {}}),
    ("recipe.templates: has no setup test", {"test_globs": ["none/**"]}),
    ("recipe.allow[0]: 'Bash'", {"allow": ["Bash"]}),
    ("recipe.rules: must be a list", {"rules": 3}),
    ("recipe.baseline: must be an object", {"baseline": 3}),
    ("recipe.detect: must be an object", {"detect": 3}),
    ("recipe.dependency_folders: must be", {"dependency_folders": 3}),
    ("recipe.dependency_tools: must be", {"dependency_tools": 3}),
    ("recipe.complexity: must be an object", {"complexity": 3}),
    ("recipe.component_edges: is set", {"component_edges": {}}),
)


def reported(*mistakes: dict[str, Any]) -> str:
    raw = drafted()
    for mistake in mistakes:
        for key, value in mistake.items():
            if key == "bootstrap":
                raw[key] = [*raw[key], *value]
            elif key in ("commands", "ci"):
                raw[key] = {**raw[key], **value}
            else:
                raw[key] = value
    with pytest.raises(RecipeError) as e:
        recipe_from_data("sh", raw, "recipe", Origin(None))
    return str(e.value)


@pytest.mark.parametrize(
    ("first", "second"),
    list(pairwise(MISTAKES)),
    ids=[f"{a} before {b}" for (a, _), (b, _) in pairwise(MISTAKES)],
)
def test_the_first_problem_reported_stays_first(
    first: tuple[str, dict[str, Any]], second: tuple[str, dict[str, Any]]
):
    """The skills fix the problems in the order alpha reports them."""
    assert reported(first[1], second[1]).startswith(first[0])
    assert reported(second[1]).startswith(second[0])


def test_a_workspace_without_a_setup_test_is_reported_before_the_recipe():
    raw = {**RecipeBook().data("python"), "test_globs": ["none/**"]}
    with pytest.raises(RecipeError) as e:
        recipe_from_data("python", raw, "python", Origin(PLUGIN_ROOT / "recipes"))
    assert str(e.value).startswith("python.workspace.member_files: has no setup test")


def test_older_checkouts_tagged_kit_recipe_says_to_update_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # A live checkout from before SHA pins: its python recipe wins over the
    # plugin's, so the fix is updating the checkout, not pinning by hand.
    checkout = tmp_path / "alpha"
    kit = checkout / "recipes"
    kit.mkdir(parents=True)
    shutil.copytree(PLUGIN_ROOT / "recipes" / "python", kit / "python")
    text = (PLUGIN_ROOT / "recipes" / "python.toml").read_text()
    (kit / "python.toml").write_text(
        re.sub(r"setup-uv@[0-9a-f]{40}", "setup-uv@v10", text)
    )
    monkeypatch.setattr(
        "alpha.recipes.kit_dirs", lambda: [kit, PLUGIN_ROOT / "recipes"]
    )
    with pytest.raises(RecipeError) as e:
        RecipeBook().get("python")
    message = str(e.value)
    assert "isn't pinned to a full commit SHA" in message
    assert f"The alpha checkout at {checkout} is older than the plugin" in message
    assert f"git -C {checkout} pull" in message
    assert "unset ALPHA_SOURCE" in message
    assert "Pin it" not in message


def test_saved_recipe_with_a_tag_still_says_to_pin_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # A recipe saved from an earlier project: the plugin has no copy of it.
    kit = tmp_path / "alpha" / "recipes"
    kit.mkdir(parents=True)
    shutil.copytree(PLUGIN_ROOT / "recipes" / "python", kit / "shellish")
    text = (PLUGIN_ROOT / "recipes" / "python.toml").read_text()
    (kit / "shellish.toml").write_text(
        re.sub(r"setup-uv@[0-9a-f]{40}", "setup-uv@v10", text)
    )
    monkeypatch.setattr(
        "alpha.recipes.kit_dirs", lambda: [kit, PLUGIN_ROOT / "recipes"]
    )
    with pytest.raises(RecipeError, match="Pin it to the commit SHA"):
        RecipeBook().get("shellish")


def test_kit_recipe_with_a_tag_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    kit = tmp_path / "recipes"
    kit.mkdir()
    shutil.copytree(PLUGIN_ROOT / "recipes" / "python", kit / "python")
    text = (PLUGIN_ROOT / "recipes" / "python.toml").read_text()
    text = re.sub(r"setup-uv@[0-9a-f]{40}", "setup-uv@v10", text)
    (kit / "python.toml").write_text(text)
    monkeypatch.setattr("alpha.recipes.kit_dirs", lambda: [kit])
    with pytest.raises(RecipeError, match=r"ci\.steps\[0\].*full commit SHA"):
        RecipeBook().get("python")


def _with_baseline(baseline: dict[str, Any], **commands: str) -> dict[str, Any]:
    raw = shell_recipe()
    raw["commands"].update(commands)
    raw["baseline"] = baseline
    return raw


LINE = r"^(?P<file>[^:]+):\d+: (?P<rule>\w+)"


def test_baseline_pattern_needs_file_and_rule_groups():
    raw = _with_baseline(
        {"lint": {"command": "lint -q", "pattern": r"^(?P<file>\S+)"}}, lint="lint"
    )
    with pytest.raises(RecipeError, match=r"baseline\.lint\.pattern.*\(\?P<rule>"):
        recipe_from_data("sh", raw, "recipe", Origin(None))
    raw["baseline"]["lint"]["pattern"] = "("
    with pytest.raises(RecipeError, match="isn't a valid regular expression"):
        recipe_from_data("sh", raw, "recipe", Origin(None))


def test_baseline_needs_one_reader():
    both = {"command": "x", "pattern": LINE, "json": {"items": "*", "file": "f"}}
    for entry in ({"command": "x"}, both):
        raw = _with_baseline({"lint": entry}, lint="lint")
        with pytest.raises(RecipeError, match="exactly one of `pattern` and `json`"):
            recipe_from_data("sh", raw, "recipe", Origin(None))


def test_baseline_step_must_exist():
    entry = {"command": "tc --json", "pattern": LINE}
    with pytest.raises(RecipeError, match=r"commands\.typecheck is empty"):
        recipe_from_data(
            "sh", _with_baseline({"typecheck": entry}), "recipe", Origin(None)
        )
    raw = _with_baseline({"format_check": entry}, format_check="fmt --check")
    with pytest.raises(RecipeError, match="formatting is fixed once"):
        recipe_from_data("sh", raw, "recipe", Origin(None))
    with pytest.raises(RecipeError, match="Use one of: lint, typecheck"):
        recipe_from_data(
            "sh", _with_baseline({"deploy": entry}), "recipe", Origin(None)
        )


def test_lint_file_command_needs_file_slot():
    entry = {"command": "lint -q", "pattern": LINE}
    raw = _with_baseline({"lint": entry}, lint="lint", lint_file="lint {file}")
    with pytest.raises(RecipeError, match=r"baseline\.lint\.file_command.*missing"):
        recipe_from_data("sh", raw, "recipe", Origin(None))
    entry["file_command"] = "lint -q"
    with pytest.raises(RecipeError, match="doesn't say where the file goes"):
        recipe_from_data("sh", raw, "recipe", Origin(None))
    entry["file_command"] = "lint -q {file}"
    recipe = recipe_from_data("sh", raw, "recipe", Origin(None))
    assert recipe.baselines["lint"].file_command == "lint -q {file}"


def test_json_reader_names_a_walked_key():
    entry = {"command": "x", "json": {"items": "map.*", "file": "@1"}}
    with pytest.raises(RecipeError, match="doesn't name one of the 1 `\\*` steps"):
        recipe_from_data(
            "sh", _with_baseline({"lint": entry}, lint="l"), "r", Origin(None)
        )


def test_kit_recipes_have_baselines():
    book = RecipeBook()
    assert set(book.get("python").baselines) == {
        "lint",
        "typecheck",
        "structure",
        "test",
    }
    assert set(book.get("typescript").baselines) == {"lint", "typecheck", "test"}
    for stack in ("python", "typescript"):
        assert "{file}" in book.get(stack).baselines["lint"].file_command


def test_drafted_recipe_carries_its_baseline():
    raw = _with_baseline({"lint": {"command": "lint -q", "pattern": LINE}}, lint="l")
    recipe = drafted_recipes({"sh": raw})["sh"]
    assert recipe.baselines["lint"].pattern == LINE
    changed = copy.deepcopy(raw)
    changed["baseline"]["lint"]["pattern"] = LINE + "x"
    assert recipe_hash(changed) != recipe_hash(raw)


def test_R28_kit_recipes_measure_complexity():
    """Each pattern reads its tool's recorded output; a file the tool can't
    parse has no rule."""
    recorded = {
        "python": (
            "ruff.txt",
            {("pkg/bad.py", "5", "C901"), ("pkg/syn.py", "1", None)},
        ),
        "typescript": (
            "biome.txt",
            {("/ROOT/src/bad.ts", "6", "noExcessiveCognitiveComplexity")},
        ),
    }
    for stack, (output, expected) in recorded.items():
        reader = load_recipe(stack).complexity
        assert reader is not None
        text = (FIXTURES / "baseline-output" / output).read_text()
        read = re.finditer(reader.pattern, text, re.MULTILINE)
        found = {(m["file"], m["line"], m["rule"]) for m in read}
        assert found >= expected
        assert {rule for *_, rule in found} == {rule for *_, rule in expected}
    assert load_recipe("rust").complexity is None


# Biome 2.6.11's line for a rule the project's biome.json doesn't set.
NOTICE = (
    "::notice title=lint/complexity/noExcessiveCognitiveComplexity,"
    "file=/ROOT/src/bad.ts,line=7,endLine=7,col=9,endColumn=16::Excessive "
    "complexity of 17 detected (max: 15)."
)


def test_R28_a_rule_biomes_config_leaves_out_is_read():
    reader = load_recipe("typescript").complexity
    assert reader is not None
    found = re.match(reader.pattern, NOTICE)
    assert found is not None
    assert found.groupdict() == {
        "rule": "noExcessiveCognitiveComplexity",
        "file": "/ROOT/src/bad.ts",
        "line": "7",
    }


COMPLEXITY = {
    "command": "measure {files}",
    "pattern": r"^(?P<file>[^:]+):(?P<line>\d+): (?P<rule>\w+)",
    "config": ["measure.toml"],
}


@pytest.mark.parametrize(
    ("changes", "where"),
    [
        ({"command": "measure"}, r"complexity\.command: .*\{files\}"),
        ({"pattern": "^(?P<file>.+)"}, r"complexity\.pattern: .*\(\?P<line>"),
        ({"config": ["conf/x.toml"]}, r"complexity\.config\[0\]: .*conf/x\.toml"),
        ({"stdin": "x"}, r"complexity: unknown key stdin"),
    ],
)
def test_R28_a_malformed_complexity_table_names_the_field(
    changes: dict[str, Any], where: str
):
    table = {**COMPLEXITY, **changes}
    with pytest.raises(RecipeError, match=where):
        recipe_from_data("sh", drafted(complexity=table), "recipe", Origin(None))


def test_R28_an_adopted_recipe_measures_with_the_lint_tool_it_keeps():
    kit = RecipeBook().data("python")
    entry: dict[str, Any] = {"adopted": True, "extends": "python"}
    assert adopted_data(entry, kit)["complexity"] == kit["complexity"]
    other = {**entry, "commands": {"lint": "flake8"}}
    assert "complexity" not in adopted_data(other, kit)
    own = {**other, "complexity": COMPLEXITY}
    assert adopted_data(own, kit)["complexity"] == COMPLEXITY


def test_kit_recipes_detect():
    book = RecipeBook()
    assert {"pyproject.toml", "setup.py", "requirements.txt"} <= set(
        book.get("python").detect
    )
    assert {"package.json", "tsconfig.json"} <= set(book.get("typescript").detect)
    assert book.get("rust").detect == ("Cargo.toml",)


@pytest.mark.parametrize("marker", ["src/pyproject.toml", "*.toml"])
def test_detect_must_be_file_names(marker: str):
    raw = shell_recipe()
    raw["detect"] = {"markers": [marker]}
    with pytest.raises(RecipeError, match=r"detect\.markers\[0\].*plain file name"):
        recipe_from_data("sh", raw, "recipe", Origin(None))


def test_vars_fill_every_value_that_names_them():
    raw = shell_recipe()
    raw["vars"] = {"pin": "tool-2026-11-10"}
    raw["bootstrap"] = ["sh install ${pin}"]
    raw["commands"]["test"] = "sh +${pin} test ${other}"
    step = {"uses": "a/b@v1", "with": {"version": "${pin}", "path": "${dir}."}}
    raw["ci"]["steps"] = [step]
    recipe = recipe_from_data(
        "shellish", raw, "recipes.shellish", Origin(None, generated=True)
    )
    assert recipe.bootstrap == ["sh install tool-2026-11-10"]
    # A name the table doesn't hold stays as written, as `${dir}` must.
    assert recipe.commands["test"] == "sh +tool-2026-11-10 test ${other}"
    assert recipe.ci.steps[0]["with"] == {
        "version": "tool-2026-11-10",
        "path": "${dir}.",
    }


@pytest.mark.parametrize("name", ["dir", "name", "root", "Pin", "a-b"])
def test_vars_refuse_a_reserved_or_malformed_name(name: str):
    raw = shell_recipe()
    raw["vars"] = {name: "x"}
    with pytest.raises(RecipeError, match=r"vars: .* isn't a free lowercase name"):
        recipe_from_data(
            "shellish", raw, "recipes.shellish", Origin(None, generated=True)
        )


def test_drafted_recipe_cannot_define_a_workspace():
    raw = shell_recipe()
    raw["workspace"] = {"files": {}, "member_files": {}}
    with pytest.raises(RecipeError, match="only a kit recipe shares a workspace"):
        recipe_from_data(
            "shellish", raw, "recipes.shellish", Origin(None, generated=True)
        )


def test_rust_workspace_member_files():
    recipe = load_recipe("rust")
    nested = _component("rust", "library", "core", "crates/core")
    files = render_component(nested, "pico", recipe, member=True)
    assert set(files) == {"crates/core/Cargo.toml", "crates/core/tests/setup.rs"}
    # The setup test reads the root manifest from wherever the member is.
    assert 'include_str!("../../../Cargo.toml")' in files["crates/core/tests/setup.rs"]
    root = render_workspace(recipe, ["crates/core", "cli"], "pico")
    assert set(root) == {"Cargo.toml", "clippy.toml", "rust-toolchain.toml"}
    members = tomllib.loads(root["Cargo.toml"])["workspace"]["members"]
    assert members == ["crates/core", "cli"]


def test_R31_python_member_template_matches_the_single_one():
    """The member's pyproject.toml is a copy, so a setting changed in one is
    changed in both; only a member is built, for its siblings to import."""
    recipe = load_recipe("python")
    assert recipe.workspace is not None
    single = recipe.templates["pyproject.toml"]
    member = recipe.workspace.member_templates["pyproject.toml"]
    build = tomllib.loads(member)["build-system"]
    table = (
        f'[build-system]\nrequires = ["{build["requires"][0]}"]\n'
        'build-backend = "uv_build"\n'
    )
    assert single == member.replace(table, "[tool.uv]\npackage = false\n")
    uv = load_registry(Source(PLUGIN_ROOT, True)).tool("uv").pin
    assert uv is not None
    major, minor, patch = map(int, uv.version.split("."))
    # The backend's version is uv's: a new minor of the pinned uv moves both.
    low, high = build["requires"][0].removeprefix("uv_build>=").split(",<")
    assert high == f"{major}.{minor + 1}"
    assert low.startswith(f"{major}.{minor}.") and int(low.split(".")[2]) <= patch


@pytest.mark.parametrize(
    ("slug", "name", "module"),
    [
        ("leaf-lens", "core", "leaf_lens_core"),
        ("leaf--lens", "core--io", "leaf_lens_core_io"),
        ("leaf-", "core", "leaf_core"),
        ("tidy", "class", "tidy_class"),
        ("tidy", "2d", "tidy_2d"),
        ("tidy", "json", "tidy_json"),
    ],
)
def test_R31_module_name_is_the_one_uv_builds(slug: str, name: str, module: str):
    assert module_name(slug, name) == module
    files = render_component(
        py_component(name), slug, load_recipe("python"), member=True
    )
    assert f"api/src/{module}/__init__.py" in files


@pytest.mark.parametrize(
    ("field", "value", "problem"),
    [
        ("only_with_calls", "yes", "only_with_calls: must be true or false"),
        ("commands", {"set-up": "uv sync"}, "commands: unknown key set-up"),
        ("commands", {"setup": "a\nb"}, "commands.setup: 'a\\nb' has a line break"),
        ("commands", {"setup": " "}, "commands.setup: is empty"),
    ],
)
def test_R31_a_malformed_workspace_is_refused(field: str, value: object, problem: str):
    data = copy.deepcopy(RecipeBook().data("python"))
    data["workspace"][field] = value
    with pytest.raises(RecipeError) as e:
        recipe_from_data("python", data, "python", Origin(PLUGIN_ROOT / "recipes"))
    assert str(e.value).startswith(f"python.workspace.{problem}")


@pytest.mark.parametrize(
    ("table", "problem"),
    [
        ("lint-imports", ": must be a table"),
        ({"why": {}}, ".check: is missing"),
        ({"check": " ", "why": {}}, ".check: is missing"),
        ({"check": "a\nb"}, ".check: 'a\\nb' has a line break"),
        ({"check": "a", "setup": "a\nb"}, ".setup: 'a\\nb' has a line break"),
        ({"check": "a", "setup": 1}, ": must map text to text"),
        ({"check": "a", "whys": {}}, ": unknown key whys"),
        ({"check": "a", "why": {"a": "b\nc"}}, ".why.a: 'b\\nc' has"),
    ],
)
def test_R31_a_malformed_component_edges_table_is_refused(table: object, problem: str):
    data = copy.deepcopy(RecipeBook().data("python"))
    data["component_edges"] = table
    with pytest.raises(RecipeError) as e:
        recipe_from_data("python", data, "python", Origin(PLUGIN_ROOT / "recipes"))
    assert str(e.value).startswith(f"python.component_edges{problem}")


def test_R31_only_a_kit_recipe_has_component_edges():
    """alpha doesn't write the tool configs of an adopted or drafted recipe."""
    raw = shell_recipe()
    raw["component_edges"] = {"check": "make edges", "why": {}}
    with pytest.raises(RecipeError, match="only a kit recipe has import contracts"):
        recipe_from_data(
            "shellish", raw, "recipes.shellish", Origin(None, generated=True)
        )
    adopted = adopted_data(
        {"adopted": True, "extends": "python"}, RecipeBook().data("python")
    )
    assert "component_edges" not in adopted


def test_an_adopted_recipe_has_the_kit_s_rules_for_adopted_repos():
    """alpha renders no import contracts there, so nobody is sent to the
    architecture for them; a kit component is."""
    kit = RecipeBook().data("python")
    rules = {r["id"]: r["rule"] for r in kit["rules"]}
    adopted = adopted_data({"adopted": True, "extends": "python"}, kit)
    changed = {r["id"]: r["rule"] for r in adopted["rules"]}
    assert "/alpha:update architecture" in rules["import-contracts"]
    assert "add import-linter contracts" in changed["import-contracts"]
    assert list(changed) == list(rules)
    assert {**changed, "import-contracts": rules["import-contracts"]} == rules


def test_adopted_recipe_inherits_the_kit_s_vars():
    kit = RecipeBook().data("rust")
    merged = adopted_data({"adopted": True, "extends": "rust"}, kit)
    recipe = recipe_from_data("api-rust", merged, "recipes.api-rust", Origin(None))
    assert "${coverage_toolchain}" not in json.dumps(recipe.ci.steps)


def test_an_adopted_recipe_s_vars_add_to_the_kit_s():
    kit = RecipeBook().data("rust")
    entry = {"adopted": True, "extends": "rust", "vars": {"mine": "1"}}
    merged = adopted_data(entry, kit)
    assert merged["vars"] == {**kit["vars"], "mine": "1"}
    entry["vars"] = {"coverage_toolchain": "nightly-2027-01-10"}
    recipe = recipe_from_data("api-rust", adopted_data(entry, kit), "r", Origin(None))
    assert "nightly-2027-01-10" in json.dumps(recipe.ci.steps)
