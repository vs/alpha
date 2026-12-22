"""Python components that call each other as one uv workspace."""

import json
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest
import yaml
from helpers import (
    TODAY,
    clone_component,
    git,
    install,
    place_python_monorepo,
    prove,
    set_calls,
)

from alpha import apply
from alpha.answers import AnswersError
from alpha.apply import Plan, describe
from alpha.cli import PLUGIN_ROOT
from alpha.defaults import Source
from alpha.generate import GenerateError, load_project_principles
from alpha.gitops import commit
from alpha.recipes import load_recipe, render_template

SOURCE = Source(PLUGIN_ROOT, True)
SINGLE = load_recipe("python").templates
WORKSPACE_FILES = {"pyproject.toml", ".python-version"}
Edit = Callable[[dict[str, Any]], None]


def edit(answers: Path, change: Edit) -> None:
    data = json.loads(answers.read_text())
    change(data)
    answers.write_text(json.dumps(data))


def planned(target: Path) -> Plan:
    return apply.plan(target, PLUGIN_ROOT, SOURCE, TODAY)


def installed(target: Path, calls: bool = True) -> Path:
    answers = place_python_monorepo(target, calls)
    install(target)
    commit(target, load_project_principles(target), [])
    return answers


def kinds(p: Plan) -> dict[str, str]:
    return {c.path: c.kind for c in p.changes}


def text_of(p: Plan, path: str) -> str:
    text = next(c.text for c in p.changes if c.path == path)
    assert text is not None
    return text


def save(target: Path, path: str, text: str) -> None:
    file = target / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    git(target, "add", "-A")
    git(target, "commit", "-q", "--no-verify", "-m", f"chore: Save {path}")


def join(data: dict[str, Any]) -> None:
    set_calls(data, {"api": ["core"]})


def leave(data: dict[str, Any]) -> None:
    set_calls(data, {})


def separate(data: dict[str, Any]) -> None:
    data["workspace"] = False


def add_tools(data: dict[str, Any]) -> None:
    clone_component(data, "core", "tools", "tools")


def entries(data: dict[str, Any]) -> list[list[dict[str, Any]]]:
    """Each list of the answers that has one entry per component."""
    lists = [data["components"]]
    for section in data.values():
        if isinstance(section, dict):
            listed: object = cast(dict[str, Any], section).get("components")
            if isinstance(listed, list):
                lists.append(cast(list[dict[str, Any]], listed))
    return lists


def remove_core(data: dict[str, Any]) -> None:
    for listed in entries(data):
        listed[:] = [e for e in listed if e["name"] != "core"]


def rename_core(data: dict[str, Any]) -> None:
    for listed in entries(data):
        for entry in listed:
            if entry["name"] == "core":
                entry["name"] = "kernel"
    set_calls(data, {"api": ["kernel"]})


def test_R31_calling_python_components_form_a_workspace(tmp_path: Path):
    place_python_monorepo(tmp_path)
    files = set(install(tmp_path))
    assert WORKSPACE_FILES <= files
    root = tomllib.loads((tmp_path / "pyproject.toml").read_text())
    assert root == {"tool": {"uv": {"workspace": {"members": ["api", "core"]}}}}
    components = load_project_principles(tmp_path)["components"]
    jobs = yaml.safe_load((tmp_path / ".github/workflows/ci.yml").read_text())["jobs"]
    ignored = (tmp_path / ".gitignore").read_text().splitlines()
    assert ignored.count("/.venv/") == 1
    for c in components:
        name = c["name"]
        assert f"{name}/.python-version" not in files
        member = tomllib.loads((tmp_path / name / "pyproject.toml").read_text())
        assert member["build-system"] == {
            "requires": ["uv_build>=0.13.13,<0.14"],
            "build-backend": "uv_build",
        }
        assert "uv" not in member["tool"]
        for empty in ("__init__.py", "py.typed"):
            path = tmp_path / name / "src" / f"leaf_lens_{name}" / empty
            assert path.read_text() == ""
        assert c["lockfiles"] == ["uv.lock"]
        assert c["manifests"] == [f"{name}/pyproject.toml", "pyproject.toml"]
        assert c["workspace"] == sorted(WORKSPACE_FILES)
        # The members share one .venv, and `mise run check` runs their checks
        # side by side: a plain `uv sync` removes what only a sibling needs.
        assert c["commands"]["setup"] == "uv sync --inexact"
        runs = [step.get("run") for step in jobs[name]["steps"]]
        assert "uv sync --inexact" in runs and "uv sync" not in runs
        globs = [
            s.get("with", {}).get("cache-dependency-glob") for s in jobs[name]["steps"]
        ]
        assert [g for g in globs if g] == ["uv.lock"]
        assert f"{name}/**/__pycache__/" in ignored
        assert f"{name}/**/.venv/" not in ignored
    updates = yaml.safe_load((tmp_path / ".github/dependabot.yml").read_text())
    uv = [u for u in updates["updates"] if u["package-ecosystem"] == "uv"]
    assert [u["directory"] for u in uv] == ["/"]
    contributing = (tmp_path / "CONTRIBUTING.md").read_text()
    assert "Its components form one workspace at the repository root" in contributing
    assert "`uv sync --inexact`" in contributing and "`uv sync`" not in contributing


def test_R31_components_without_calls_stay_apart(tmp_path: Path):
    place_python_monorepo(tmp_path, calls=False)
    files = set(install(tmp_path))
    assert not WORKSPACE_FILES & files
    for c in load_project_principles(tmp_path)["components"]:
        values = {"slug": "leaf-lens", "name": c["name"]}
        for rel, template in SINGLE.items():
            text = (tmp_path / c["path"] / rel).read_text()
            assert text == render_template(template, values)
        assert c["commands"]["setup"] == "uv sync" and "workspace" not in c
        assert not (tmp_path / c["path"] / "src").exists()


def test_R31_workspace_false_keeps_python_components_apart(tmp_path: Path):
    edit(place_python_monorepo(tmp_path), separate)
    assert not WORKSPACE_FILES & set(install(tmp_path))
    components = load_project_principles(tmp_path)["components"]
    assert [c["lockfiles"] for c in components] == [["api/uv.lock"], ["core/uv.lock"]]


def test_R31_a_component_that_calls_nothing_joins_its_stack(tmp_path: Path):
    """The import contracts of the stack read every component of it."""
    edit(place_python_monorepo(tmp_path), add_tools)
    install(tmp_path)
    root = tomllib.loads((tmp_path / "pyproject.toml").read_text())
    assert root["tool"]["uv"]["workspace"]["members"] == ["api", "core", "tools"]


def test_R31_a_component_on_another_stack_stays_out(tmp_path: Path):
    """A recipe of the project's own is another stack than the kit's: alpha
    doesn't write its tool configs."""

    def adopt_tools(data: dict[str, Any]) -> None:
        add_tools(data)
        data["components"][2]["stack"] = "own-python"
        data["recipes"] = {"own-python": {"adopted": True, "extends": "python"}}

    edit(place_python_monorepo(tmp_path), adopt_tools)
    prove(tmp_path)
    a = apply.parse_answers(
        json.loads((tmp_path / ".claude/alpha/project.json").read_text()), tmp_path
    )
    defaults = apply.load_defaults(SOURCE)
    assert apply.workspace_members(a, defaults) == {"api", "core"}


def test_R31_members_with_one_import_name_are_refused(tmp_path: Path):
    """uv reads a run of hyphens as one, so both would be leaf-lens-core-io."""

    def twins(data: dict[str, Any]) -> None:
        clone_component(data, "core", "core-io", "one")
        clone_component(data, "core", "core--io", "two")

    edit(place_python_monorepo(tmp_path), twins)
    with pytest.raises(AnswersError) as e:
        apply.parse_answers(
            json.loads((tmp_path / ".claude/alpha/project.json").read_text()), tmp_path
        )
    assert str(e.value) == (
        "components[3].name: 'core--io' and 'core-io' differ only in repeated "
        "hyphens, which package managers read as one. Give each component its own "
        "name"
    )


def test_R31_a_first_call_joins_the_components(tmp_path: Path, git_env: None):
    answers = installed(tmp_path, calls=False)
    manifest = (tmp_path / "core/pyproject.toml").read_text()
    save(
        tmp_path,
        "core/pyproject.toml",
        manifest.replace("dev = []", 'dev = [\n    "hypothesis>=6",\n]'),
    )
    save(tmp_path, "core/leaf/prices.py", "PRICE = 3\n")
    save(tmp_path, "core/uv.lock", "version = 1\n")
    save(tmp_path, "api/.python-version", "3.13\n")
    edit(answers, join)

    p = planned(tmp_path)
    changed = kinds(p)
    assert {changed[f] for f in WORKSPACE_FILES} == {"new"}
    assert changed["core/pyproject.toml"] == "merge"
    merged = tomllib.loads(text_of(p, "core/pyproject.toml"))
    assert merged["dependency-groups"]["dev"] == ["hypothesis>=6"]
    assert merged["build-system"]["build-backend"] == "uv_build"
    assert changed["core/.python-version"] == "stale"
    text = describe(p, tmp_path)
    assert (
        "stale     core/uv.lock (core now locks its dependencies in uv.lock: delete "
        "this file and the build output beside it; `uv sync --inexact` writes uv.lock)"
    ) in text
    for name in ("api", "core"):
        assert (
            f"  {name} is now a package its siblings import as leaf_lens_{name}: "
            f"move its code into {name}/src/leaf_lens_{name}/"
        ) in text
    # The version the user chose for one component is every member's choice now.
    assert (
        "  api/.python-version holds your edits: carry them into .python-version\n"
    ) in text
    assert "core/.python-version holds" not in text

    apply.write(tmp_path, p)
    (tmp_path / "uv.lock").write_text("version = 1\n")  # the setup command's
    commit(tmp_path, load_project_principles(tmp_path), [], "Let api import core.")
    tracked = git(tmp_path, "ls-files").splitlines()
    assert {*WORKSPACE_FILES, "uv.lock", "core/leaf/prices.py"} <= set(tracked)
    assert "nothing to change" in describe(planned(tmp_path), tmp_path)


def test_R31_a_package_the_user_made_is_kept(tmp_path: Path, git_env: None):
    answers = installed(tmp_path, calls=False)
    code = '"""Prices."""\n'
    save(tmp_path, "core/src/leaf_lens_core/__init__.py", code)
    edit(answers, join)
    apply.write(tmp_path, planned(tmp_path))
    assert (tmp_path / "core/src/leaf_lens_core/__init__.py").read_text() == code


@pytest.mark.parametrize("change", [leave, separate, remove_core])
def test_R31_leaving_the_workspace_says_what_to_do(
    tmp_path: Path, git_env: None, change: Edit
):
    answers = installed(tmp_path)
    save(tmp_path, "uv.lock", "version = 1\n")
    save(tmp_path, "api/src/leaf_lens_api/orders.py", "TOTAL = 3\n")
    save(tmp_path, ".python-version", "3.13\n")

    def and_no_calls(data: dict[str, Any]) -> None:
        change(data)
        if change is remove_core:
            leave(data)

    edit(answers, and_no_calls)
    p = planned(tmp_path)
    changed = kinds(p)
    assert {changed[f] for f in WORKSPACE_FILES} == {"stale"}
    assert changed["api/pyproject.toml"] == "change"
    assert changed["api/.python-version"] == "new"
    text = describe(p, tmp_path)
    assert (
        "  pyproject.toml still joins the components on disk: delete it before you "
        "run `uv sync`\n"
    ) in text
    assert (
        "  api is no longer a package its siblings import as leaf_lens_api: run "
        "`uv remove` in api/ for each sibling it depends on, and if its tests import "
        "leaf_lens_api, put the [build-system] table back in api/pyproject.toml in "
        "place of `package = false`"
    ) in text
    assert ".python-version holds your edits: carry them into api/.python-version" in (
        text
    )
    assert (
        "stale     uv.lock (api now locks its dependencies in api/uv.lock: delete "
        "this file and the build output beside it; `uv sync` writes api/uv.lock)"
    ) in text

    apply.write(tmp_path, p)
    assert (tmp_path / "api/src/leaf_lens_api/orders.py").is_file()
    (tmp_path / "api/uv.lock").write_text("version = 1\n")  # the setup command's
    commit(tmp_path, load_project_principles(tmp_path), [], "Part them.")
    assert "api/uv.lock" in git(tmp_path, "ls-files").splitlines()


def test_R31_the_build_table_put_back_stays(tmp_path: Path, git_env: None):
    """What the note on leaving a workspace advises survives later updates."""
    answers = installed(tmp_path)
    member = (tmp_path / "api/pyproject.toml").read_text()
    edit(answers, leave)
    apply.write(tmp_path, planned(tmp_path))
    commit(tmp_path, load_project_principles(tmp_path), [], "Part them.")
    save(tmp_path, "api/pyproject.toml", member)
    assert "nothing to change" in describe(planned(tmp_path), tmp_path)


def test_R31_a_member_added_to_a_workspace_moves_no_code(tmp_path: Path, git_env: None):
    answers = installed(tmp_path)
    assert "is now a package" not in describe(planned(tmp_path), tmp_path)
    edit(answers, add_tools)
    p = planned(tmp_path)
    assert '"tools"' in text_of(p, "pyproject.toml")
    assert p.new_components == ("tools",)
    assert "package" not in describe(p, tmp_path)


def test_R31_a_member_removed_leaves_the_others_joined(tmp_path: Path, git_env: None):
    answers = place_python_monorepo(tmp_path)
    edit(answers, add_tools)
    install(tmp_path)
    commit(tmp_path, load_project_principles(tmp_path), [])

    def without_core(data: dict[str, Any]) -> None:
        remove_core(data)
        set_calls(data, {"api": ["tools"]})

    edit(answers, without_core)
    p = planned(tmp_path)
    assert 'members = ["api", "tools"]' in text_of(p, "pyproject.toml")
    assert kinds(p)["core/pyproject.toml"] == "stale"
    assert "still joins" not in describe(p, tmp_path)


def test_R31_a_renamed_member_names_both_packages(tmp_path: Path, git_env: None):
    answers = installed(tmp_path)
    save(tmp_path, "core/src/leaf_lens_core/prices.py", "PRICE = 3\n")
    edit(answers, rename_core)
    p = planned(tmp_path)
    changed = kinds(p)
    assert changed["core/src/leaf_lens_kernel/__init__.py"] == "new"
    assert changed["core/src/leaf_lens_core/__init__.py"] == "stale"
    assert (
        "  kernel is now a package its siblings import as leaf_lens_kernel: move its "
        "code from core/src/leaf_lens_core/ into core/src/leaf_lens_kernel/, and "
        "rename it in their imports and dependencies"
    ) in describe(p, tmp_path)


def test_R31_a_component_joins_and_moves_in_one_update(tmp_path: Path, git_env: None):
    """The package files a join adds can't be in the new folder yet, so the
    move once waited for them for good."""
    answers = installed(tmp_path, calls=False)

    def join_and_move(data: dict[str, Any]) -> None:
        join(data)
        data["components"][1]["path"] = "libs/core"

    edit(answers, join_and_move)
    with pytest.raises(GenerateError, match="moves from core to libs/core"):
        planned(tmp_path)
    (tmp_path / "libs").mkdir()
    git(tmp_path, "mv", "core", "libs/core")
    git(tmp_path, "commit", "-q", "--no-verify", "-m", "chore: Move core")
    p = planned(tmp_path)
    assert kinds(p)["libs/core/src/leaf_lens_core/py.typed"] == "new"
    assert "move its code into libs/core/src/leaf_lens_core/" in describe(p, tmp_path)
