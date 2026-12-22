"""Python components that call each other as one uv workspace."""

import json
import tomllib
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from helpers import (
    TODAY,
    clone_component,
    entries,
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
from alpha.recipes import Recipe, RecipeBook, load_recipe, render_template

SOURCE = Source(PLUGIN_ROOT, True)
SINGLE = load_recipe("python").templates
WORKSPACE_FILES = {"pyproject.toml", ".python-version"}
FETCH = " && uv run --with import-linter==2.18 lint-imports --version"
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


def environment(folder: Path) -> None:
    (folder / ".venv").mkdir()
    (folder / ".venv/pyvenv.cfg").touch()
    (folder / ".venv/.gitignore").write_text("*\n")  # as uv writes


def edit_notes(p: Plan) -> list[str]:
    return [note for note in p.notes if "holds your edits" in note]


def notes_of(p: Plan, start: str) -> list[str]:
    return [note for note in p.notes if note.startswith(start)]


def join(data: dict[str, Any]) -> None:
    set_calls(data, {"api": ["core"]})


def leave(data: dict[str, Any]) -> None:
    set_calls(data, {})


def separate(data: dict[str, Any]) -> None:
    data["workspace"] = False


def add_tools(data: dict[str, Any]) -> None:
    clone_component(data, "core", "tools", "tools")


def own_stack(data: dict[str, Any]) -> None:
    data["components"][2]["stack"] = "own-python"
    data["recipes"] = {"own-python": {"adopted": True, "extends": "python"}}


def adopt_tools(data: dict[str, Any]) -> None:
    add_tools(data)
    own_stack(data)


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
        # Only core has a contract, whose tool its setup fetches.
        setup = "uv sync --inexact"
        if name == "core":
            setup += FETCH
        assert c["commands"]["setup"] == setup
        runs = [step.get("run") for step in jobs[name]["steps"]]
        assert setup in runs and "uv sync" not in runs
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
    environment(tmp_path / "core")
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
        "core/uv.lock and core/.venv, then run `uv sync --inexact"
        f"{FETCH}` in core/)"
    ) in text
    for name in ("api", "core"):
        assert (
            f"  {name} is now a package its siblings import as leaf_lens_{name}: "
            f"move its code into {name}/src/leaf_lens_{name}/, and import it by "
            "that name in its own code and tests"
        ) in text
    # The version the user chose for one component is every member's choice now.
    assert edit_notes(p) == [
        "api/.python-version holds your edits: carry them into .python-version"
    ]
    # core/uv.lock's folder has a .venv; api has no lockfile on disk.
    assert text.count("now locks its") == 1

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
    depend(tmp_path, "api", {"leaf-lens-core": "{ workspace = true }"})
    environment(tmp_path)

    def and_no_calls(data: dict[str, Any]) -> None:
        change(data)
        if change is remove_core:
            leave(data)

    edit(answers, and_no_calls)
    p = planned(tmp_path)
    changed = kinds(p)
    assert {changed[f] for f in WORKSPACE_FILES} == {"stale"}
    assert changed["api/pyproject.toml"] == "merge"
    assert changed["api/.python-version"] == "new"
    left = ["api"] if change is remove_core else ["api", "core"]
    assert notes_of(p, "stale") == [
        "stale     uv.lock (api now locks its dependencies in api/uv.lock: delete "
        "uv.lock and .venv, then run `uv sync` in api/)"
        if change is remove_core
        else "stale     uv.lock (api and core now lock their dependencies in "
        "api/uv.lock and core/uv.lock: delete uv.lock and .venv, then run `uv sync` "
        "in api/ and core/)"
    ]
    assert [n for n in p.notes if "still joins" in n] == [
        "pyproject.toml still joins the components on disk: delete it before you "
        "run `uv sync`"
    ]
    # core has no code to keep importable, so only api hears about its package.
    assert [n for n in p.notes if "package" in n] == [
        "api is no longer built as a package: in api/pyproject.toml, replace "
        "[tool.uv] `package = false` with the [build-system] table that `git show "
        "HEAD:api/pyproject.toml` has, and keep every file in api/src/leaf_lens_api/"
    ]
    assert edit_notes(p) == [
        f".python-version holds your edits: carry them into {c}/.python-version"
        for c in left
    ]
    assert [n for n in p.notes if "depends on" in n] == [
        "api depends on leaf-lens-core, which left its workspace: in api/, run "
        "`uv remove --frozen leaf-lens-core`"
    ]

    apply.write(tmp_path, p)
    assert (tmp_path / "api/src/leaf_lens_api/orders.py").is_file()
    for name in left:  # as the setup command writes
        (tmp_path / name / "uv.lock").write_text("version = 1\n")
    commit(tmp_path, load_project_principles(tmp_path), [], "Part them.")
    tracked = git(tmp_path, "ls-files").splitlines()
    assert {f"{name}/uv.lock" for name in left} <= set(tracked)


def depend(target: Path, name: str, sources: dict[str, str], group: str = "") -> None:
    """What `uv add` leaves in the component's pyproject.toml."""
    path = target / name / "pyproject.toml"
    listed = json.dumps(list(sources))
    old = "dev = [" if group else "dependencies = ["
    text = path.read_text().replace(f"{old}]", old + listed[1:], 1)
    rows = "".join(f"{package} = {source}\n" for package, source in sources.items())
    if "[tool.uv.sources]" not in text:
        text += "\n[tool.uv.sources]\n"
    save(target, f"{name}/pyproject.toml", text + rows)


def test_R31_a_sibling_by_path_joins_by_uv_s_command(tmp_path: Path, git_env: None):
    """uv refuses a member that names another member by its path."""
    answers = place_python_monorepo(tmp_path, calls=False)
    edit(answers, adopt_tools)
    prove(tmp_path)
    install(tmp_path)
    save(tmp_path, "tools/pyproject.toml", SINGLE["pyproject.toml"])
    commit(tmp_path, load_project_principles(tmp_path), [])
    # tools stays out of the workspace, so its path source stays right.
    depend(tmp_path, "tools", {"leaf-lens-core": '{ path = "../core" }'})
    # An optional dependency, beside one whose name only begins the same.
    depend(tmp_path, "api", {"leaf-lens-core-extra": '{ path = "../../extra" }'})
    manifest = (tmp_path / "api/pyproject.toml").read_text()
    save(
        tmp_path,
        "api/pyproject.toml",
        manifest
        + 'leaf-lens-core = { path = "../core" }\n\n'
        + '[project.optional-dependencies]\nfast = ["leaf-lens-core"]\n\n'
        + '[tool.uv.sources.other]\npath = "../../other"\n',
    )
    depend(tmp_path, "core", {"leaf-lens-api": '{ path = "../api" }'}, "dev")
    edit(answers, join)
    p = planned(tmp_path)
    assert [n for n in p.notes if "depends on" in n] == [
        "api depends on ../core, now in its workspace: in api/, run "
        "`uv add --frozen --optional fast ../core`",
        "core depends on ../api, now in its workspace: in core/, run "
        "`uv add --frozen --group dev ../api`",
    ]


def test_R31_the_user_s_root_manifest_is_kept(tmp_path: Path, git_env: None):
    answers = installed(tmp_path)
    root = (tmp_path / "pyproject.toml").read_text()
    save(tmp_path, "pyproject.toml", "[tool.black]\nline-length = 90\n\n" + root)
    edit(answers, leave)
    p = planned(tmp_path)
    assert [n for n in p.notes if "pyproject.toml" in n] == [
        "pyproject.toml still joins the components on disk: before you run `uv "
        "sync`, take its workspace tables out and keep the rest (what you added to "
        "those tables goes in each component's own pyproject.toml)"
    ]


def test_R31_an_update_takes_only_the_lockfiles_it_moved(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch
):
    """A newer kit changes each pyproject.toml; no component joined or left."""
    installed(tmp_path, calls=False)
    save(tmp_path, "api/uv.lock", "version = 1\n")
    (tmp_path / "api/uv.lock").write_text("version = 1\n# the user's own work\n")
    (tmp_path / "core/uv.lock").write_text("version = 1\n")
    templates = {**SINGLE, "pyproject.toml": SINGLE["pyproject.toml"] + "# newer\n"}
    newer = replace(load_recipe("python"), templates=templates)

    def get(_book: RecipeBook, _stack: str) -> Recipe:
        return newer

    monkeypatch.setattr(RecipeBook, "get", get)
    apply.write(tmp_path, planned(tmp_path))
    commit(tmp_path, load_project_principles(tmp_path), [], "Bring the kit.")
    changed = git(tmp_path, "show", "--name-only", "--format=").splitlines()
    assert {"api/pyproject.toml", "core/pyproject.toml"} <= set(changed)
    assert not {"api/uv.lock", "core/uv.lock"} & set(changed)


def test_R31_an_ignored_lockfile_stays_out(tmp_path: Path, git_env: None):
    answers = installed(tmp_path)
    ignored = (tmp_path / ".gitignore").read_text()
    save(tmp_path, ".gitignore", f"{ignored}uv.lock\n")
    edit(answers, leave)
    apply.write(tmp_path, planned(tmp_path))
    (tmp_path / "api/uv.lock").write_text("version = 1\n")
    commit(tmp_path, load_project_principles(tmp_path), [], "Part them.")
    assert "api/uv.lock" not in git(tmp_path, "ls-files").splitlines()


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
    save(tmp_path, "api/.python-version", "3.13\n")  # uv reads the root's
    save(tmp_path, "uv.lock", "version = 1\n")
    edit(answers, add_tools)
    p = planned(tmp_path)
    assert edit_notes(p) == [] and p.left_workspace == ()
    assert '"tools"' in text_of(p, "pyproject.toml")
    assert notes_of(p, "stale") == []  # every member still uses uv.lock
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

    depend(tmp_path, "api", {"leaf-lens-core": "{ workspace = true }"})
    depend(tmp_path, "tools", {"leaf-lens-api": "{ workspace = true }"})  # stays
    edit(answers, without_core)
    p = planned(tmp_path)
    assert 'members = ["api", "tools"]' in text_of(p, "pyproject.toml")
    assert kinds(p)["core/pyproject.toml"] == "stale"
    assert [n for n in p.notes if not n.startswith("stale")] == [
        "api depends on leaf-lens-core, which left its workspace: in api/, run "
        "`uv remove --frozen leaf-lens-core`",
        "uv.lock lists the packages that changed: last, run `uv sync --inexact` in "
        "api/",
    ]


def test_R31_a_member_that_changes_stack_leaves_the_root_alone(
    tmp_path: Path, git_env: None
):
    answers = place_python_monorepo(tmp_path)
    edit(answers, add_tools)
    install(tmp_path)
    commit(tmp_path, load_project_principles(tmp_path), [])
    save(tmp_path, "tools/src/leaf_lens_tools/orders.py", "TOTAL = 3\n")
    edit(answers, own_stack)
    prove(tmp_path)
    p = planned(tmp_path)
    assert p.left_workspace == ("tools",)
    assert 'members = ["api", "core"]' in text_of(p, "pyproject.toml")
    assert not [n for n in p.notes if "still joins" in n]
    # alpha stops writing tools/pyproject.toml, so its [build-system] stays.
    assert not [n for n in p.notes if "no longer built as a package" in n]


def test_R31_a_renamed_member_names_both_packages(tmp_path: Path, git_env: None):
    answers = place_python_monorepo(tmp_path)
    edit(answers, add_tools)
    install(tmp_path)
    commit(tmp_path, load_project_principles(tmp_path), [])
    depend(tmp_path, "tools", {"leaf-lens-api": "{ workspace = true }"})  # stays
    save(tmp_path, "core/src/leaf_lens_core/prices.py", "PRICE = 3\n")
    save(tmp_path, "uv.lock", "version = 1\n")
    depend(tmp_path, "api", {"leaf-lens-core": "{ workspace = true }"})
    edit(answers, rename_core)
    p = planned(tmp_path)
    changed = kinds(p)
    assert changed["core/src/leaf_lens_kernel/__init__.py"] == "new"
    assert changed["core/src/leaf_lens_core/__init__.py"] == "stale"
    assert (
        "  kernel is now a package its siblings import as leaf_lens_kernel: move its "
        "code from core/src/leaf_lens_core/ into core/src/leaf_lens_kernel/, and "
        "import it by that name everywhere"
    ) in describe(p, tmp_path)
    assert [n for n in p.notes if "depends on" in n] == [
        "api depends on leaf-lens-core, which left its workspace: in api/, run "
        "`uv remove --frozen leaf-lens-core`",
        "api depends on ../core, now in its workspace: in api/, run "
        "`uv add --frozen ../core`",
    ]
    assert p.notes[-1].startswith("uv.lock lists the packages that changed: last")
    apply.write(tmp_path, p)
    (tmp_path / "uv.lock").write_text("version = 1\n# kernel\n")  # as uv writes
    commit(tmp_path, load_project_principles(tmp_path), [], "Rename core.")
    assert "uv.lock" not in git(tmp_path, "status", "--porcelain")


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
    assert edit_notes(planned(tmp_path)) == []
    save(tmp_path, "libs/core/.python-version", "3.13\n")
    p = planned(tmp_path)
    assert kinds(p)["libs/core/src/leaf_lens_core/py.typed"] == "new"
    assert "move its code into libs/core/src/leaf_lens_core/" in describe(p, tmp_path)
    assert edit_notes(p) == [
        "libs/core/.python-version holds your edits: carry them into .python-version"
    ]


def test_R31_the_workspace_s_first_member_moves(tmp_path: Path, git_env: None):
    """The root's files are the first member's in the render, and stay put."""
    answers = installed(tmp_path)
    root = (tmp_path / "pyproject.toml").read_text()
    save(tmp_path, "pyproject.toml", "[tool.black]\nline-length = 90\n\n" + root)
    git(tmp_path, "rm", "-q", ".python-version")  # the user's to delete
    git(tmp_path, "mv", "api", "backend")
    git(tmp_path, "commit", "-q", "-m", "chore: Move api")

    def move(data: dict[str, Any]) -> None:
        data["components"][0]["path"] = "backend"

    edit(answers, move)
    p = planned(tmp_path)
    changed = kinds(p)
    assert changed["pyproject.toml"] == "merge"
    merged = tomllib.loads(text_of(p, "pyproject.toml"))["tool"]
    assert merged["uv"]["workspace"]["members"] == ["backend", "core"]
    assert merged["black"] == {"line-length": 90}
    assert not [path for path in changed if path.startswith("backend/")]


CONTRACT_FILE = "core/importlinter.toml"


def test_R31_a_contract_no_longer_needed_is_named(tmp_path: Path, git_env: None):
    answers = installed(tmp_path)
    assert (tmp_path / CONTRACT_FILE).is_file()
    edit(answers, leave)
    p = planned(tmp_path)
    assert kinds(p)[CONTRACT_FILE] == "stale"
    assert "importlinter.toml" not in text_of(p, "docs/alpha/principles.toml")
    assert "import-linter" not in text_of(p, "docs/alpha/dependencies.md")


def test_R31_an_edited_contract_keeps_the_edit(tmp_path: Path, git_env: None):
    """The contract merges as every tool config does: an edit stays, and a new
    component is still forbidden, or the two are left to merge by hand."""
    answers = installed(tmp_path)
    text = (tmp_path / CONTRACT_FILE).read_text()
    save(tmp_path, CONTRACT_FILE, text + 'exclude_type_checking_imports = "True"\n')
    assert "nothing to change" in describe(planned(tmp_path), tmp_path)
    edit(answers, add_tools)
    p = planned(tmp_path)
    assert kinds(p)[CONTRACT_FILE] == "merge"
    merged = tomllib.loads(text_of(p, CONTRACT_FILE))["contracts"][0]
    assert merged["forbidden_modules"] == ["leaf_lens_api", "leaf_lens_tools"]
    assert merged["exclude_type_checking_imports"] == "True"

    save(tmp_path, CONTRACT_FILE, text.replace('["leaf_lens_api"]', "[]"))
    assert kinds(planned(tmp_path))[CONTRACT_FILE] == "conflict"


def test_R31_contracts_of_the_user_s_own_are_kept(tmp_path: Path, git_env: None):
    """The Python rule had them write contracts and run lint-imports in the
    structure command, before alpha rendered any."""
    answers = installed(tmp_path, calls=False)
    own = "[importlinter]\nroot_package = leaf\n"
    save(tmp_path, "core/.importlinter", own)
    save(tmp_path, CONTRACT_FILE, 'root_packages = ["leaf"]\n')
    principles = (tmp_path / "docs/alpha/principles.toml").read_text()
    theirs = principles.replace("deptry .", "deptry . && uv run lint-imports")
    save(tmp_path, "docs/alpha/principles.toml", theirs)
    edit(answers, join)
    p = planned(tmp_path)
    changed = kinds(p)
    assert "core/.importlinter" not in changed
    assert changed[CONTRACT_FILE] == "conflict"
    assert changed["docs/alpha/principles.toml"] == "conflict"
    apply.write(tmp_path, p)
    assert (tmp_path / CONTRACT_FILE).read_text() == 'root_packages = ["leaf"]\n'
