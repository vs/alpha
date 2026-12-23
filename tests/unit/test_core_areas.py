import copy
import json
import time
from pathlib import Path
from typing import Any

import pytest
from helpers import SCENARIOS, add_packages, clone_component, single_component

from alpha import core_areas
from alpha.answers import (
    Answers,
    AnswersError,
    Component,
    Traits,
    load_answers,
    parse_answers,
)
from alpha.core_areas import DesignLanguage
from alpha.recipes import record_proof

FIXTURE = Path(__file__).parents[1] / "fixtures" / "answers/valid/project.json"


def valid() -> dict[str, Any]:
    return copy.deepcopy(json.loads(FIXTURE.read_text()))


def check(tmp_path: Path, data: dict[str, Any]):
    path = tmp_path / "project.json"
    path.write_text(json.dumps(data))
    return load_answers(path)


def answered_testing(tmp_path: Path, data: dict[str, Any]) -> core_areas.Testing:
    answer = check(tmp_path, data).testing
    assert answer is not None
    return answer


def answered_dependencies(
    tmp_path: Path, data: dict[str, Any]
) -> core_areas.Dependencies:
    answer = check(tmp_path, data).dependencies
    assert answer is not None
    return answer


def test_fixture_loads_the_three_areas():
    a = load_answers(FIXTURE)
    assert a.architecture and a.architecture.components[1].calls == ("api",)
    assert a.architecture.contracts.paths == ("api/openapi.yaml",)
    assert a.architecture.glossary[0].term == "Payload"
    assert a.errors and a.errors.components[0].format == "problem-json"
    assert a.testing and a.testing.components[1].levels == ("unit", "end-to-end")


def test_calls_need_components_that_talk(tmp_path: Path):
    d = valid()
    d["components_talk"] = False
    d["architecture"]["contracts"] = {"format": "none", "paths": []}
    d["testing"]["components"][0]["levels"] = ["unit"]
    with pytest.raises(
        AnswersError, match=r"architecture\.components\[1\]\.calls: .*components_talk"
    ):
        check(tmp_path, d)


@pytest.mark.parametrize("call", ["web", "ghost"])
def test_calls_name_other_components(tmp_path: Path, call: str):
    d = valid()
    d["architecture"]["components"][1]["calls"] = [call]
    with pytest.raises(AnswersError, match=r"architecture\.components\[1\]\.calls"):
        check(tmp_path, d)


def test_calls_are_listed_once(tmp_path: Path):
    d = valid()
    d["architecture"]["components"][1]["calls"] = ["api", "api"]
    with pytest.raises(
        AnswersError,
        match=r"architecture\.components\[1\]\.calls: 'api' is listed twice",
    ):
        check(tmp_path, d)


def test_talking_components_need_a_contract(tmp_path: Path):
    d = valid()
    d["architecture"]["contracts"] = {"format": "none", "paths": []}
    with pytest.raises(AnswersError, match=r"architecture\.contracts\.format: "):
        check(tmp_path, d)


NO_CONTRACT: dict[str, Any] = {"format": "none", "paths": []}


def calling(**calls: list[str]) -> dict[str, Any]:
    """The Python components `api` and `core` and the TypeScript `web`, each
    calling the components given for it, with no contract."""
    d = valid()
    clone_component(d, "api", "core", "core")
    for entry in d["architecture"]["components"]:
        entry["calls"] = calls.get(entry["name"], [])
    for entry in d["testing"]["components"]:
        entry["levels"] = ["unit"]
    d["architecture"]["contracts"] = NO_CONTRACT
    return d


def on_stacks(**stacks: str) -> tuple[Component, ...]:
    return tuple(
        Component(name, name, "library", stack, Traits(*[False] * 6))
        for name, stack in stacks.items()
    )


def architecture_of(
    calls: dict[str, list[str]], comps: tuple[Component, ...] | None
) -> core_areas.Architecture:
    entries = [
        {"name": name, "responsibility": "Does the work.", "calls": called}
        for name, called in calls.items()
    ]
    raw = {"components": entries, "contracts": NO_CONTRACT, "glossary": []}
    return core_areas.architecture(raw, comps, talk=True, jargon=False, separate=False)


def test_R31_same_stack_calls_need_no_contract(tmp_path: Path):
    d = calling(api=["core"])
    a = check(tmp_path, d)
    assert a.architecture and a.architecture.contracts.format == "none"
    d["architecture"]["contracts"] = {"format": "openapi", "paths": ["core/api.yaml"]}
    a = check(tmp_path, d)
    assert a.architecture and a.architecture.contracts.paths == ("core/api.yaml",)
    with pytest.raises(
        AnswersError,
        match=r"architecture\.contracts\.format: is none but 'web' \(typescript\) "
        r"calls 'api' \(python\)",
    ):
        check(tmp_path, calling(api=["core"], web=["api"]))


def test_R31_no_contract_lists_no_paths(tmp_path: Path):
    d = calling(api=["core"])
    d["architecture"]["contracts"] = {"format": "none", "paths": ["core/api.yaml"]}
    with pytest.raises(
        AnswersError, match=r"architecture\.contracts\.paths: .*Set paths to \[\]"
    ):
        check(tmp_path, d)


def test_R31_a_cycle_is_refused(tmp_path: Path):
    with pytest.raises(AnswersError) as e:
        check(tmp_path, calling(api=["core"], core=["api"]))
    assert str(e.value) == (
        "architecture.components: api → core → api is a cycle. Remove one of these "
        "calls, move what both need into a component of its own, or set "
        '"workspace": false in the components area when these calls go over HTTP or '
        "a queue"
    )
    d = calling(api=["web"], web=["api"])
    d["architecture"]["contracts"] = {"format": "openapi", "paths": ["api/api.yaml"]}
    assert check(tmp_path, d).architecture


@pytest.mark.parametrize("stack", ["python", "typescript", "rust"])
def test_R31_separate_services_may_call_each_other(tmp_path: Path, stack: str):
    """`"workspace": false` as saved says so, for any stack; a missing key,
    whatever the kit's default, doesn't."""
    d = calling(api=["core"], core=["api"])
    for component in d["components"]:
        if component["name"] != "web":
            component["stack"] = stack
    d["workspace"] = False
    assert check(tmp_path, d).architecture
    d["workspace"] = True
    with pytest.raises(AnswersError, match=r"api → core → api is a cycle"):
        check(tmp_path, d)
    del d["workspace"]
    with pytest.raises(AnswersError, match=r"api → core → api is a cycle"):
        check(tmp_path, d)


def test_R31_a_cycle_names_only_the_calls_in_it():
    calls = {"cli": ["a"], "a": ["b", "d"], "b": ["c"], "c": ["a"], "d": []}
    comps = on_stacks(**dict.fromkeys(calls, "python"))
    with pytest.raises(AnswersError, match=r"components: a → b → c → a is a cycle"):
        architecture_of(calls, comps)


def test_R31_a_long_chain_is_searched_once():
    """Each component calls the next two, so the paths through them outnumber
    any search that walks a component twice."""
    names = [f"c{i}" for i in range(200)]
    calls = {name: names[i + 1 : i + 3] for i, name in enumerate(names)}
    start = time.perf_counter()
    built = architecture_of(calls, on_stacks(**dict.fromkeys(names, "python")))
    assert time.perf_counter() - start < 2
    assert len(built.components) == 200


def test_R31_a_stack_is_the_same_by_its_name():
    """An adopted or drafted recipe has a stack name of its own, so a call
    between it and a kit component crosses stacks."""
    stacks = {"api": "python", "core": "python", "old": "old-python", "bot": "elixir"}
    comps = on_stacks(**stacks, **{"bot-core": "elixir"})
    calls = {"api": ["core"], "core": [], "old": [], "bot": ["bot-core"]}
    built = architecture_of({**calls, "bot-core": []}, comps)
    assert core_areas.same_stack_calls(built, {c.name: c.stack for c in comps}) == {
        "api": ("core",),
        "bot": ("bot-core",),
    }
    with pytest.raises(AnswersError, match=r"'api' \(python\) calls 'old'"):
        architecture_of({**calls, "api": ["old"], "bot-core": []}, comps)


def test_R31_an_open_architecture_has_no_same_stack_calls():
    assert core_areas.same_stack_calls(None, {"api": "python"}) == {}


PACKAGES = {"src/shop/billing": ["src/shop/utils"], "src/shop/utils": []}


def packaged(
    tmp_path: Path, packages: dict[str, list[str]], stack: str = "python"
) -> dict[str, Any]:
    """The `api` component of calling(), on `stack`, with these packages."""
    d = calling(api=["core"])
    for component in d["components"]:
        if component["name"] != "web":
            component["stack"] = stack
    file = "index.ts" if stack == "typescript" else "__init__.py"
    add_packages(tmp_path, d, "api", packages, file)
    return d


def in_project(tmp_path: Path, data: dict[str, Any]) -> Answers:
    """The answers of the project in `tmp_path`, whose files they are read
    against."""
    return parse_answers(data, tmp_path)


@pytest.mark.parametrize("stack", ["python", "typescript"])
def test_R31_packages_are_checked_answers(tmp_path: Path, stack: str):
    a = in_project(tmp_path, packaged(tmp_path, PACKAGES, stack))
    assert a.architecture
    api, web, core = a.architecture.components
    assert api.packages == (
        core_areas.Package("src/shop/billing", ("src/shop/utils",)),
        core_areas.Package("src/shop/utils", ()),
    )
    assert (web.packages, core.packages) == ((), ())


def test_R31_packages_are_optional_and_need_no_call(tmp_path: Path):
    d = valid()
    single_component(d)
    add_packages(tmp_path, d, "api", {})
    a = in_project(tmp_path, d)
    assert a.architecture and a.architecture.components[0].packages == ()
    add_packages(tmp_path, d, "api", {"billing": [], "utils": []})
    a = in_project(tmp_path, d)
    assert a.architecture and len(a.architecture.components[0].packages) == 2


NO_CALLS: list[str] = []


@pytest.mark.parametrize(
    ("packages", "problem"),
    [
        ([("src/a", NO_CALLS)], ": lists one package"),
        (
            [("src/a", NO_CALLS), ("src/a", NO_CALLS)],
            "[0].name: 'src/a' is listed twice",
        ),
        (
            [("src/a", ["src/c"]), ("src/b", NO_CALLS)],
            "[0].calls: 'src/c' is not another package. Use one of: src/b",
        ),
        (
            [("src/a", ["src/a"]), ("src/b", NO_CALLS)],
            "[0].calls: 'src/a' is not another",
        ),
        (
            [("src/a", ["src/b", "src/b"]), ("src/b", NO_CALLS)],
            "[0].calls: 'src/b' is listed twice",
        ),
        (
            [("src/a", NO_CALLS), ("../core/b", NO_CALLS)],
            "[1].name: '../core/b' must be a folder",
        ),
        ([("src/a", NO_CALLS), ("/b", NO_CALLS)], "[1].name: '/b' must be a folder"),
        ([("src/a", NO_CALLS), (".", NO_CALLS)], "[1].name: '.' must be a folder"),
        (
            [("src/a/x", NO_CALLS), ("src/ab", NO_CALLS), ("src/a", NO_CALLS)],
            "[0].name: 'src/a/x' is inside 'src/a'",
        ),
        (
            [("src/a", ["src/b"]), ("src/b", ["src/a"])],
            ": src/a → src/b → src/a is a cycle",
        ),
    ],
)
@pytest.mark.parametrize("workspace", [None, False])
def test_R31_packages_that_make_no_contract_are_refused(
    tmp_path: Path,
    packages: list[tuple[str, list[str]]],
    problem: str,
    workspace: bool | None,
):
    """`"workspace": false` makes components services; packages still import."""
    d = calling(api=["core"])
    d["architecture"]["components"][0]["packages"] = [
        {"name": name, "calls": calls} for name, calls in packages
    ]
    if workspace is not None:
        d["workspace"] = workspace
    with pytest.raises(AnswersError) as e:
        in_project(tmp_path, d)
    assert str(e.value).startswith("architecture.components[0].packages" + problem)


@pytest.mark.parametrize(
    ("name", "problem"),
    [
        ("src/shop/my-utils", "'my-utils' can't be imported"),
        ("src/shop/v1.2", "'v1.2' can't be imported"),
        ("src/shop/utils.py", "'utils.py' can't be imported"),
        ("src/shop/build/utils", "alpha's checks leave a folder of this name out"),
    ],
)
def test_R31_a_python_package_has_an_import_name(
    tmp_path: Path, name: str, problem: str
):
    d = packaged(tmp_path, {"src/shop/billing": [], name: []})
    with pytest.raises(
        AnswersError, match=r"components\[0\]\.packages\[1\]\.name"
    ) as e:
        in_project(tmp_path, d)
    assert problem in str(e.value)


def test_R31_a_typescript_package_may_have_any_folder_name(tmp_path: Path):
    d = packaged(tmp_path, {"src/my-utils": [], "src/v1.2": []}, "typescript")
    assert in_project(tmp_path, d).architecture
    d = packaged(tmp_path, {"src/a": [], "src/build": []}, "typescript")
    with pytest.raises(
        AnswersError, match="alpha's checks leave a folder of this name out"
    ):
        in_project(tmp_path, d)


def test_R31_a_listed_package_exists(tmp_path: Path):
    """import-linter stops on one that doesn't, and dependency-cruiser passes."""
    d = packaged(tmp_path, PACKAGES)
    package = tmp_path / "api/src/shop/utils"
    (package / "__init__.py").unlink()
    with pytest.raises(AnswersError) as e:
        in_project(tmp_path, d)
    assert str(e.value) == (
        "architecture.components[0].packages[1].name: "
        "api/src/shop/utils/__init__.py doesn't exist. Add it, correct the name, or "
        "take the package off the list"
    )
    # A package may be one module, and each folder above it is a package too.
    package.with_suffix(".py").touch()
    assert in_project(tmp_path, d).architecture
    (package.parent / "__init__.py").unlink()
    d["architecture"]["components"][0]["packages"].reverse()  # the module first
    with pytest.raises(AnswersError, match=r"api/src/shop/__init__\.py doesn't exist"):
        in_project(tmp_path, d)
    # Purge and status run no check, so a package gone since stops neither.
    assert parse_answers(d, tmp_path, proven=False).architecture
    # Nor is it looked for while its component's folder isn't settled.
    d["areas"]["components"] = "in_progress"
    assert parse_answers(d, tmp_path, ["architecture"]).architecture
    d["areas"]["components"] = "done"

    d = packaged(tmp_path, {"src/a": [], "src/b": []}, "typescript")
    (tmp_path / "api/src/b/index.ts").unlink()
    (tmp_path / "api/src/b").rmdir()
    (tmp_path / "api/src/b.ts").touch()
    with pytest.raises(
        AnswersError, match=r"packages\[1\]\.name: api/src/b isn't a folder"
    ):
        in_project(tmp_path, d)
    # A rule on a file's path would match nothing, and pass.
    d["architecture"]["components"][0]["packages"][1]["name"] = "src/b.ts"
    with pytest.raises(AnswersError, match=r"api/src/b\.ts isn't a folder"):
        in_project(tmp_path, d)


@pytest.mark.parametrize("name", ["a", "src/a"])
def test_R31_a_python_module_outside_a_package_is_refused(tmp_path: Path, name: str):
    """import-linter takes no module as a root package."""
    d = packaged(tmp_path, {name: [], "src/b": []})
    folder = tmp_path / "api" / name
    folder.with_suffix(".py").touch()
    # The import finds the package, not the module beside it.
    assert in_project(tmp_path, d).architecture
    (folder / "__init__.py").unlink()
    with pytest.raises(AnswersError) as e:
        in_project(tmp_path, d)
    assert str(e.value) == (
        f"architecture.components[0].packages[0].name: api/{name}.py is a module in "
        "no package, which import-linter can't check. Make it a folder with an "
        "__init__.py, or take it off the list"
    )


def test_R31_a_package_imported_through_src_is_refused(tmp_path: Path):
    d = packaged(tmp_path, {"billing": [], "src/shop/utils": []})
    (tmp_path / "api/src/__init__.py").touch()
    with pytest.raises(AnswersError) as e:
        in_project(tmp_path, d)
    assert str(e.value) == (
        "architecture.components[0].packages[1].name: api/src/__init__.py makes src "
        "a package, and an import of src.shop.utils would go unchecked. Import it as "
        "shop.utils and delete that file, or take the package off the list"
    )
    # Beside src/, or src itself, is imported by the name its contract has.
    d["architecture"]["components"][0]["packages"][1]["name"] = "src"
    assert in_project(tmp_path, d).architecture


def test_R31_a_folder_above_a_package_may_be_on_the_import_path(tmp_path: Path):
    """With `app/` on it, code says `import billing`, which a contract on
    `app.billing` passes, so app/__init__.py is no fix there."""
    d = packaged(tmp_path, {"app/billing": [], "app/orders": []})
    (tmp_path / "api/app/__init__.py").unlink()
    with pytest.raises(AnswersError) as e:
        in_project(tmp_path, d)
    assert str(e.value) == (
        "architecture.components[0].packages[0].name: api/app/__init__.py doesn't "
        "exist. Add it if the code imports app.billing. If it imports billing, move "
        "api/app/billing to api/src/billing, put api/src on the import path instead "
        "of api/app, and list src/billing. Or take the package off the list"
    )


def test_R31_only_a_kit_recipe_with_a_contract_file_takes_packages(tmp_path: Path):
    with pytest.raises(AnswersError) as e:
        in_project(tmp_path, packaged(tmp_path, PACKAGES, "rust"))
    assert str(e.value) == (
        "architecture.components[0].packages: is set, but the rust check reads which "
        "crates a component depends on, not the modules inside one. Make the part a "
        'component of its own, or remove "packages"'
    )
    d = packaged(tmp_path, PACKAGES)
    d["components"][0]["stack"] = "old-python"
    d["architecture"]["components"][0]["calls"] = []
    d["architecture"]["contracts"] = NO_CONTRACT
    d["components_talk"] = False
    entry: dict[str, Any] = {"adopted": True, "extends": "python", "why": {}}
    d["recipes"] = {"old-python": entry}
    record_proof(tmp_path, "old-python", entry)
    with pytest.raises(AnswersError) as e:
        in_project(tmp_path, d)
    assert str(e.value) == (
        "architecture.components[0].packages: is set, but alpha writes import "
        "contracts only for its kit's recipes, and old-python isn't one. Remove "
        '"packages", and keep these imports apart with the project\'s own tools'
    )


def test_R31_calls_wait_for_the_components_area():
    """With the components area unfinished no call is known to cross stacks."""
    assert architecture_of({"api": ["core"], "core": []}, None).components


def test_R31_contract_tests_need_a_call_between_stacks(tmp_path: Path):
    d = calling(api=["core"])
    levels = d["testing"]["components"][0]["levels"]
    levels.append("contract")
    with pytest.raises(
        AnswersError,
        match=r"testing\.components\[0\]\.levels: .*Remove contract, "
        r"or name their contract file in the architecture area",
    ):
        check(tmp_path, d)
    d["areas"]["architecture"] = "open"
    del d["architecture"]
    assert check(tmp_path, d).testing


def test_contract_paths_must_match_something(tmp_path: Path):
    d = valid()
    d["architecture"]["contracts"]["paths"] = ["./api/openapi.yaml"]
    with pytest.raises(AnswersError, match=r"architecture\.contracts\.paths\[0\]"):
        check(tmp_path, d)


def test_no_contract_when_components_do_not_talk(tmp_path: Path):
    d = valid()
    d["components_talk"] = False
    d["architecture"]["components"][1]["calls"] = []
    d["testing"]["components"][0]["levels"] = ["unit"]
    with pytest.raises(AnswersError, match=r"architecture\.contracts\.format: "):
        check(tmp_path, d)
    d["architecture"]["contracts"] = {"format": "none", "paths": []}
    assert check(tmp_path, d).architecture


def test_jargon_needs_a_glossary(tmp_path: Path):
    d = valid()
    d["requirements"]["domain_jargon"] = True
    d["architecture"]["glossary"] = []
    with pytest.raises(AnswersError, match=r"architecture\.glossary: "):
        check(tmp_path, d)


def test_a_linked_glossary_holds_the_jargon(tmp_path: Path):
    d = valid()
    d["requirements"]["domain_jargon"] = True
    d["architecture"]["glossary"] = []
    (tmp_path / "ours.md").write_text("# Words\n")
    d["documentation"]["existing"] = {"glossary": "ours.md"}
    folder = tmp_path / ".claude" / "alpha"
    folder.mkdir(parents=True)
    answer = check(folder, d).architecture
    assert answer is not None and answer.glossary == ()


def test_duplicate_glossary_terms(tmp_path: Path):
    d = valid()
    d["architecture"]["glossary"][1]["term"] = "payload"
    with pytest.raises(AnswersError, match=r"architecture\.glossary\[1\]\.term: "):
        check(tmp_path, d)


def terms_of(tmp_path: Path, *terms: dict[str, Any]) -> tuple[core_areas.Term, ...]:
    d = valid()
    d["architecture"]["glossary"] = [{"meaning": "What it is.", **t} for t in terms]
    answer = check(tmp_path, d).architecture
    assert answer is not None
    return answer.glossary


def test_R29_a_term_takes_avoid_and_code(tmp_path: Path):
    [payload, plain] = terms_of(
        tmp_path,
        {"term": "Payload", "avoid": ["blob", "it's|data"], "code": ["Payload", "a/"]},
        {"term": "Intact"},
    )
    assert payload.avoid == ("blob", "it's|data")
    assert payload.code == ("Payload", "a/")
    assert (plain.avoid, plain.code) == ((), ())


@pytest.mark.parametrize(
    ("first", "second", "problem"),
    [
        ({"avoid": ["INTACT"]}, {}, r"\[0\]\.avoid\[0\]: 'INTACT'.*term 'Intact'"),
        ({"avoid": ["intacts"]}, {}, r"\[0\]\.avoid\[0\]: .*term 'Intact'"),
        ({}, {"term": "Trust  blob", "avoid": ["blob"]}, r"\.avoid\[0\]: .*'Trust"),
        ({"avoid": ["blob"]}, {"term": "Blobs of data"}, r"\.avoid\[0\]: .*'Blobs"),
        ({"avoid": ["a blob"]}, {"avoid": ["A-Blobs"]}, r"\[1\].*'Payload' already"),
        ({"avoid": ["blob", "blob"]}, {}, r"\[0\]\.avoid\[1\]: .*already"),
        ({"avoid": ["blob, lump"]}, {}, r"\[0\]\.avoid\[0\]: 'blob, lump'"),
        ({"avoid": ["`blob`"]}, {}, r"\[0\]\.avoid\[0\]: '`blob`'"),
        ({"avoid": ["--"]}, {}, r"\[0\]\.avoid\[0\]: '--'"),
        ({"avoid": "blob"}, {}, r"\[0\]\.avoid: must be a list"),
        ({"code": ["`Payload`"]}, {}, r"\[0\]\.code\[0\]: '`Payload`'"),
        ({"code": [" "]}, {}, r"\[0\]\.code\[0\]: ' '"),
    ],
)
def test_R29_an_avoided_word_has_one_meaning(
    tmp_path: Path, first: dict[str, Any], second: dict[str, Any], problem: str
):
    with pytest.raises(AnswersError, match=r"^architecture\.glossary.*" + problem):
        terms_of(tmp_path, {"term": "Payload", **first}, {"term": "Intact", **second})


def test_R29_a_term_may_hold_part_of_an_avoided_phrase(tmp_path: Path):
    [plan, step] = terms_of(
        tmp_path,
        {"term": "plan"},
        {"term": "compliance step", "avoid": ["plan step", "stepping", "lan"]},
    )
    assert plan.avoid == () and step.avoid == ("plan step", "stepping", "lan")


@pytest.mark.parametrize("value", [[], ["Not Found"], ["internal", "internal"]])
def test_error_categories_rules(tmp_path: Path, value: list[str]):
    d = valid()
    d["errors"]["categories"] = value
    with pytest.raises(AnswersError, match=r"errors\.categories"):
        check(tmp_path, d)


def test_bad_error_format_lists_choices(tmp_path: Path):
    d = valid()
    d["errors"]["components"][0]["format"] = "xml"
    with pytest.raises(AnswersError, match=r"errors\.components\[0\]\.format: .*"):
        check(tmp_path, d)


@pytest.mark.parametrize(
    ("levels", "where"),
    [
        (["integration"], "levels"),
        ([], "levels"),
        (["unit", "unit"], "levels"),
        (["unit", "smoke"], r"levels\[1\]"),
    ],
)
def test_levels_rules(tmp_path: Path, levels: list[str], where: str):
    d = valid()
    d["testing"]["components"][0]["levels"] = levels
    with pytest.raises(AnswersError, match=rf"testing\.components\[0\]\.{where}"):
        check(tmp_path, d)


def test_contract_tests_need_components_that_talk(tmp_path: Path):
    d = valid()
    d["components_talk"] = False
    d["architecture"]["components"][1]["calls"] = []
    d["architecture"]["contracts"] = {"format": "none", "paths": []}
    with pytest.raises(
        AnswersError, match=r"testing\.components\[0\]\.levels: .*contract"
    ):
        check(tmp_path, d)


@pytest.mark.parametrize("area", ["architecture", "errors", "testing"])
def test_per_component_areas_follow_renames(tmp_path: Path, area: str):
    d = valid()
    d["components"][1]["name"] = "site"
    d["git"]["scopes"] = ["api", "site"]
    d["build"]["components"][1]["name"] = "site"
    for other in ("architecture", "errors", "testing"):
        if other != area:
            d[other]["components"][1]["name"] = "site"
    d["architecture"]["components"][1]["calls"] = ["api"]
    with pytest.raises(AnswersError, match=rf"{area}\.components"):
        check(tmp_path, d)


def test_fixture_loads_security_dependencies_observability():
    a = load_answers(FIXTURE)
    assert a.security and a.security.extra_protected == ("api/keys/**",)
    assert a.dependencies and a.dependencies.updates == "dependabot"
    assert a.observability
    assert [c.name for c in a.observability.components] == ["api", "web"]


def test_deployed_projects_need_a_secret_store(tmp_path: Path):
    d = valid()
    d["security"]["secret_store"] = " "
    with pytest.raises(AnswersError, match=r"security\.secret_store: "):
        check(tmp_path, d)


def test_auth_names_a_method(tmp_path: Path):
    d = valid()
    a = check(tmp_path, d)
    assert a.auth is not None and a.auth.method
    d["auth"]["method"] = None
    with pytest.raises(AnswersError, match=r"auth\.method"):
        check(tmp_path, d)


@pytest.mark.parametrize("glob", ["/etc/**", "keys/", "./keys/**", ""])
def test_extra_protected_globs_must_match_something(tmp_path: Path, glob: str):
    d = valid()
    d["security"]["extra_protected"] = [glob]
    with pytest.raises(AnswersError, match=r"security\.extra_protected\[0\]"):
        check(tmp_path, d)


@pytest.mark.parametrize(
    ("key", "value"), [("updates", "renovate"), ("schedule", "hourly")]
)
def test_update_tool_and_schedule_choices(tmp_path: Path, key: str, value: str):
    d = valid()
    d["dependencies"][key] = value
    with pytest.raises(AnswersError, match=rf"dependencies\.{key}: "):
        check(tmp_path, d)


def test_observability_covers_exactly_the_deployed_components(tmp_path: Path):
    d = valid()
    d["observability"]["components"].pop(0)
    with pytest.raises(AnswersError, match=r"observability\.components: .*'api'"):
        check(tmp_path, d)
    d = valid()
    d["components"][1]["traits"]["deployed"] = False
    d["build"]["components"][1]["hosting"] = ""
    with pytest.raises(
        AnswersError, match=r"observability\.components\[1\]\.name: .*isn't deployed"
    ):
        check(tmp_path, d)


def test_nothing_deployed_needs_no_observability_or_secret_store(tmp_path: Path):
    d = valid()
    for c in d["components"]:
        c["traits"]["deployed"] = False
    for t in d["build"]["components"]:
        t["hosting"] = ""
    d["build"]["environments"] = []
    d["security"]["secret_store"] = ""
    d["observability"]["components"] = []
    a = check(tmp_path, d)
    assert a.observability and a.observability.components == ()


def test_correlation_none_only_with_one_deployed_component(tmp_path: Path):
    d = valid()
    d["observability"]["components"][0]["correlation"] = "none"
    with pytest.raises(
        AnswersError, match=r"observability\.components\[0\]\.correlation: "
    ):
        check(tmp_path, d)


@pytest.mark.parametrize("field", ["log_format", "correlation", "telemetry"])
def test_observability_choices(tmp_path: Path, field: str):
    d = valid()
    d["observability"]["components"][0][field] = "text"
    with pytest.raises(AnswersError, match=rf"observability\.components\[0\]\.{field}"):
        check(tmp_path, d)


def test_talking_components_need_a_call(tmp_path: Path):
    d = valid()
    d["architecture"]["components"][1]["calls"] = []
    with pytest.raises(
        AnswersError,
        match=r"architecture\.components: .*no component calls another.*"
        r"set components_talk to false",
    ):
        check(tmp_path, d)


def test_contract_error_says_how_to_turn_talking_off(tmp_path: Path):
    d = valid()
    d["architecture"]["contracts"] = {"format": "none", "paths": []}
    with pytest.raises(AnswersError, match=r"contracts\.format: .*components_talk"):
        check(tmp_path, d)


def test_one_component_cannot_talk(tmp_path: Path):
    d = valid()
    single_component(d)
    d["components_talk"] = True
    with pytest.raises(AnswersError, match=r"components_talk: .*only one component"):
        check(tmp_path, d)


def scenario(name: str) -> dict[str, Any]:
    return json.loads((SCENARIOS / f"{name}.json").read_text())


def test_fixture_loads_ui_and_accessibility():
    a = load_answers(FIXTURE)
    assert a.ui and [c.name for c in a.ui.components] == ["web"]
    web = a.ui.components[0]
    assert web.tokens == "web/src/styles/tokens.css"
    assert web.theming == "light-dark"
    assert a.accessibility and a.accessibility.level == "WCAG 2.2 AA"
    assert a.accessibility.components[0].checks.startswith("axe")


@pytest.mark.parametrize("area", ["ui", "accessibility"])
def test_ui_areas_refuse_components_without_a_ui(tmp_path: Path, area: str):
    d = valid()
    entry = copy.deepcopy(d[area]["components"][0])
    entry["name"] = "api"
    d[area]["components"].insert(0, entry)
    with pytest.raises(
        AnswersError, match=rf"{area}\.components\[0\]\.name: .*has no UI"
    ):
        check(tmp_path, d)


@pytest.mark.parametrize("name", ["python-ml-single", "rust-cli"])
def test_projects_without_a_ui_have_empty_ui_answers(tmp_path: Path, name: str):
    a = check(tmp_path, scenario(name))
    assert a.ui and a.ui.components == ()
    assert a.accessibility and a.accessibility.level == ""
    assert a.accessibility.components == ()


def test_a_ui_needs_an_accessibility_level(tmp_path: Path):
    d = valid()
    d["accessibility"]["level"] = ""
    with pytest.raises(AnswersError, match=r"accessibility\.level: .*WCAG 2\.2 AA"):
        check(tmp_path, d)


def test_no_ui_means_no_accessibility_level(tmp_path: Path):
    d = scenario("rust-cli")
    d["accessibility"]["level"] = "WCAG 2.2 AA"
    with pytest.raises(AnswersError, match=r"accessibility\.level: .*no component"):
        check(tmp_path, d)


def test_bad_theming_lists_choices(tmp_path: Path):
    d = valid()
    d["ui"]["components"][0]["theming"] = "neon"
    with pytest.raises(
        AnswersError, match=r"ui\.components\[0\]\.theming: .*light-dark"
    ):
        check(tmp_path, d)


@pytest.mark.parametrize("tokens", ["./web/tokens.css", "/tokens.css", ""])
def test_tokens_must_be_a_relative_path(tmp_path: Path, tokens: str):
    d = valid()
    d["ui"]["components"][0]["tokens"] = tokens
    with pytest.raises(AnswersError, match=r"ui\.components\[0\]\.tokens"):
        check(tmp_path, d)


@pytest.mark.parametrize(
    ("area", "field"),
    [
        ("ui", "library"),
        ("ui", "icons"),
        ("ui", "typography"),
        ("ui", "visual_regression"),
        ("accessibility", "checks"),
    ],
)
def test_ui_text_fields_are_required(tmp_path: Path, area: str, field: str):
    d = valid()
    d[area]["components"][0][field] = " "
    with pytest.raises(AnswersError, match=rf"{area}\.components\[0\]\.{field}"):
        check(tmp_path, d)


def test_ui_areas_follow_renames(tmp_path: Path):
    for area in ("ui", "accessibility"):
        d = valid()
        d["components"][1]["name"] = "site"
        d["git"]["scopes"] = ["api", "site"]
        for other in ("architecture", "errors", "testing", "build", "observability"):
            d[other]["components"][1]["name"] = "site"
        d["architecture"]["components"][1]["calls"] = ["api"]
        for other in ("ui", "accessibility"):
            if other != area:
                d[other]["components"][0]["name"] = "site"
        with pytest.raises(AnswersError, match=rf"{area}\.components"):
            check(tmp_path, d)


def test_fixture_loads_releases_data_and_performance():
    a = load_answers(FIXTURE)
    assert a.releases and (a.releases.scheme, a.releases.scope) == ("semver", "repo")
    assert a.data and [c.name for c in a.data.components] == ["api"]
    assert a.data.components[0].migrations == ("api/migrations/versions/**",)
    assert a.data.components[0].reversible is True
    assert a.data.ml is None
    assert a.performance
    assert [c.name for c in a.performance.components] == ["api", "web"]
    assert a.performance.components[0].budgets[0].limit == "300 ms"


def test_release_scope_component_needs_several_components(tmp_path: Path):
    d = valid()
    single_component(d)
    d["releases"]["scope"] = "component"
    with pytest.raises(
        AnswersError, match=r"releases\.scope: .*more than one component"
    ):
        check(tmp_path, d)
    d = valid()
    d["releases"]["scope"] = "component"
    assert check(tmp_path, d).releases


@pytest.mark.parametrize(
    ("key", "value", "problem"),
    [
        ("scope", "component", "per-component tags need version numbers"),
        ("changelog", "github-releases", "GitHub releases need version tags"),
    ],
)
def test_no_version_numbers_rules_out_tags(
    tmp_path: Path, key: str, value: str, problem: str
):
    d = valid()
    d["releases"].update({"scheme": "none", key: value})
    with pytest.raises(AnswersError, match=rf"releases\.{key}: .*{problem}"):
        check(tmp_path, d)


@pytest.mark.parametrize(
    ("key", "value"),
    [("scheme", "romver"), ("changelog", "wiki"), ("scope", "team"), ("process", "")],
)
def test_release_fields(tmp_path: Path, key: str, value: str):
    d = valid()
    d["releases"][key] = value
    with pytest.raises(AnswersError, match=rf"releases\.{key}: "):
        check(tmp_path, d)


def test_data_entries_need_a_component_that_stores_data(tmp_path: Path):
    d = valid()
    entry = {**d["data"]["components"][0], "name": "web"}
    d["data"]["components"].append(entry)
    with pytest.raises(
        AnswersError, match=r"data\.components\[1\]\.name: .*doesn't store data"
    ):
        check(tmp_path, d)


def test_migrations_are_needed_with_a_migration_tool(tmp_path: Path):
    d = valid()
    d["data"]["components"][0]["migrations"] = []
    with pytest.raises(AnswersError, match=r"data\.components\[0\]\.migrations: "):
        check(tmp_path, d)
    d["data"]["components"][0]["migration_tool"] = "none"
    assert check(tmp_path, d).data


@pytest.mark.parametrize("glob", ["./api/migrations/**", "/migrations/**"])
def test_migration_globs_must_match_something(tmp_path: Path, glob: str):
    d = valid()
    d["data"]["components"][0]["migrations"] = [glob]
    with pytest.raises(AnswersError, match=r"data\.components\[0\]\.migrations\[0\]"):
        check(tmp_path, d)


def test_ml_data_follows_the_ml_trait(tmp_path: Path):
    d = scenario("python-ml-single")
    a = check(tmp_path, d)
    assert a.data and a.data.components == () and a.data.ml
    assert a.data.ml.versioning == "DVC"
    d["data"]["ml"] = None
    with pytest.raises(AnswersError, match=r"data\.ml: .*ML"):
        check(tmp_path, d)
    d = valid()
    d["data"]["ml"] = {"versioning": "DVC", "seeds": "fixed", "tracking": "MLflow"}
    with pytest.raises(AnswersError, match=r"data\.ml: .*no component does ML"):
        check(tmp_path, d)


@pytest.mark.parametrize("field", ["versioning", "seeds", "tracking"])
def test_ml_data_fields_are_required(tmp_path: Path, field: str):
    d = scenario("python-ml-single")
    d["data"]["ml"][field] = ""
    with pytest.raises(AnswersError, match=rf"data\.ml\.{field}"):
        check(tmp_path, d)


@pytest.mark.parametrize("field", ["metric", "limit", "measured_by"])
def test_budget_fields_are_required(tmp_path: Path, field: str):
    d = valid()
    d["performance"]["components"][0]["budgets"][0][field] = " "
    with pytest.raises(
        AnswersError,
        match=rf"performance\.components\[0\]\.budgets\[0\]\.{field}",
    ):
        check(tmp_path, d)


def test_empty_budgets_are_fine(tmp_path: Path):
    d = valid()
    d["performance"]["components"][1]["budgets"] = []
    a = check(tmp_path, d)
    assert a.performance and a.performance.components[1].budgets == ()


@pytest.mark.parametrize("area", ["build", "observability", "data", "performance"])
def test_later_areas_follow_renames(tmp_path: Path, area: str):
    d = valid()
    d["components"][0]["name"] = "server"
    d["git"]["scopes"] = ["server", "web"]
    d["architecture"]["components"][1]["calls"] = ["server"]
    d["overrides"][0]["scope"] = "component:server"
    renamed = ("architecture", "errors", "testing", "build", "observability")
    for other in (*renamed, "data", "performance"):
        if other != area:
            d[other]["components"][0]["name"] = "server"
    with pytest.raises(AnswersError, match=rf"{area}\.components"):
        check(tmp_path, d)


def test_a_frontend_has_a_ui_whatever_its_trait_says(tmp_path: Path):
    d = valid()
    d["components"][1]["traits"]["has_ui"] = False
    a = check(tmp_path, d)
    assert a.ui and [c.name for c in a.ui.components] == ["web"]
    d["ui"]["components"] = []
    with pytest.raises(AnswersError, match=r"ui\.components: no entry .*'web'"):
        check(tmp_path, d)


@pytest.mark.parametrize(
    ("area", "hint"),
    [
        ("data", '"migrations": [], "reversible": true'),
        ("testing", '"levels": ["unit"]'),
        ("architecture", '"responsibility": "…", "calls": []'),
        ("performance", '"budgets": []'),
    ],
)
def test_missing_entry_hint_shows_each_field_as_its_type(
    tmp_path: Path, area: str, hint: str
):
    d = valid()
    d[area]["components"] = [e for e in d[area]["components"] if e["name"] != "api"]
    with pytest.raises(AnswersError) as e:
        check(tmp_path, d)
    assert "no entry for component 'api'" in str(e.value)
    assert hint in str(e.value)


@pytest.mark.parametrize("value", [-1, "7", True, 1.5])
def test_cooldown_answer_validated(tmp_path: Path, value: object):
    d = valid()
    d["dependencies"]["cooldown_days"] = value
    with pytest.raises(AnswersError, match=r"dependencies\.cooldown_days: "):
        check(tmp_path, d)


def test_cooldown_answer_is_optional(tmp_path: Path):
    d = valid()
    d["dependencies"].pop("cooldown_days", None)
    assert answered_dependencies(tmp_path, d).cooldown_days is None
    d["dependencies"]["cooldown_days"] = 0
    assert answered_dependencies(tmp_path, d).cooldown_days == 0


@pytest.mark.parametrize("value", [101, -1, "80", True, 80.5])
def test_diff_coverage_answer_validated(tmp_path: Path, value: object):
    d = valid()
    d["testing"]["diff_coverage"] = value
    with pytest.raises(AnswersError, match=r"testing\.diff_coverage: "):
        check(tmp_path, d)


@pytest.mark.parametrize("key", ["run", "mutants"])
def test_removed_testing_fields_are_refused(tmp_path: Path, key: str):
    d = valid()
    d["testing"][key] = "cargo mutants"
    with pytest.raises(AnswersError, match=rf"testing\.{key}: is gone"):
        check(tmp_path, d)


def test_diff_coverage_answer_is_optional(tmp_path: Path):
    d = valid()
    d["testing"].pop("diff_coverage", None)
    assert answered_testing(tmp_path, d).diff_coverage is None
    for value in (0, 100):
        d["testing"]["diff_coverage"] = value
        assert answered_testing(tmp_path, d).diff_coverage == value


def test_exhaustive_answer_is_optional(tmp_path: Path):
    d = valid()
    assert answered_testing(tmp_path, d).exhaustive is None
    for value in (True, False):
        d["testing"]["exhaustive"] = value
        assert answered_testing(tmp_path, d).exhaustive is value


def test_exhaustive_answer_must_be_a_boolean(tmp_path: Path):
    d = valid()
    d["testing"]["exhaustive"] = "yes"
    with pytest.raises(AnswersError, match=r"testing\.exhaustive: must be true or"):
        check(tmp_path, d)


def test_fixture_loads_the_design_language():
    language = load_answers(FIXTURE).design_language
    assert language and language.defined
    assert [c.name for c in language.colors] == ["surface", "text", "accent", "danger"]
    assert language.colors[2].value == "#0B5FFF"
    assert language.diagrams.startswith("Mermaid in Markdown")
    assert language.source == ""


def test_a_skipped_design_language_holds_nothing_else(tmp_path: Path):
    d = valid()
    d["design_language"] = {"defined": False}
    assert check(tmp_path, d).design_language == DesignLanguage(defined=False)
    d["design_language"] = {"defined": False, "typography": "Inter"}
    with pytest.raises(
        AnswersError,
        match=r"design_language\.typography: is set but defined is false.*to skip",
    ):
        check(tmp_path, d)


@pytest.mark.parametrize(
    "field", ["character", "typography", "shape", "imagery", "diagrams"]
)
def test_a_defined_design_language_needs_every_part(tmp_path: Path, field: str):
    d = valid()
    d["design_language"][field] = " "
    with pytest.raises(
        AnswersError, match=rf"design_language\.{field}: must be a non-empty string"
    ):
        check(tmp_path, d)


def test_a_defined_design_language_needs_a_palette(tmp_path: Path):
    d = valid()
    d["design_language"]["colors"] = []
    with pytest.raises(
        AnswersError,
        match=r"design_language\.colors: is empty.*set defined to false to skip",
    ):
        check(tmp_path, d)


def test_palette_colors_are_named_once(tmp_path: Path):
    d = valid()
    d["design_language"]["colors"].append(
        {"name": "Accent", "value": "#FF00AA", "use": "badges"}
    )
    with pytest.raises(
        AnswersError,
        match=r"design_language\.colors\[4\]\.name: 'Accent' is listed twice",
    ):
        check(tmp_path, d)


def test_the_palette_check_is_one_of_three_strengths(tmp_path: Path):
    d = valid()
    d["design_language"]["palette_check"] = "strict"
    with pytest.raises(
        AnswersError,
        match=r"design_language\.palette_check: 'strict' is not allowed.*advise",
    ):
        check(tmp_path, d)


def test_third_party_visuals_are_paths_inside_the_project(tmp_path: Path):
    d = valid()
    language = check(tmp_path, d).design_language
    assert language and language.third_party == ("docs/partners/**",)
    d["design_language"]["third_party"] = ["/Users/me/logos"]
    with pytest.raises(AnswersError, match=r"design_language\.third_party\[0\]"):
        check(tmp_path, d)
