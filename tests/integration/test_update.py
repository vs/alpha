import hashlib
import json
import subprocess
import tomllib
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest
from helpers import (
    RETIRED_AGENT,
    RETIRED_SKILL,
    SCENARIOS,
    clone_component,
    generated_repo,
    git,
    install,
    kinds,
    place_answers,
    place_rust_monorepo,
    prove,
    repo_with_a_retired_copy,
    run_cli,
    set_kit_version,
    shell_recipe,
    show_signatures,
    text_of,
)

from alpha import VERSION, apply, gitops
from alpha.answers import DocMapping, write_answers
from alpha.apply import PROPOSALS, UPDATE_STATE, Plan, describe
from alpha.cli import PLUGIN_ROOT
from alpha.defaults import Source
from alpha.generate import GenerateError, load_project_principles
from alpha.gitops import commit_group
from alpha.merge import Change
from alpha.records import (
    INSTALLED_JSON,
    PROJECT_JSON,
    RESTORE_PRINCIPLES,
    read_installed,
)
from alpha.render.ci import DEPENDABOT, WORKFLOW
from alpha.rendered import find_base

SCENARIO = "web-ts-plus-python-api"
SOURCE = Source(PLUGIN_ROOT, True)
TODAY = date(2026, 11, 2)


def answers(target: Path) -> dict[str, Any]:
    return json.loads((target / PROJECT_JSON).read_text(encoding="utf-8"))


def save(target: Path, data: dict[str, Any]) -> None:
    write_answers(target, json.dumps(data))


def plan(target: Path) -> Plan:
    return apply.plan(target, PLUGIN_ROOT, SOURCE, TODAY)


def commit(target: Path, message: str) -> None:
    git(target, "add", "-A")
    git(target, "commit", "-q", "-m", message)


def add_a_risk_path(data: dict[str, Any]) -> None:
    data["agent_workflow"]["extra_risk_paths"].append("infra/**")


def move_component(data: dict[str, Any], name: str, new: str) -> None:
    old = next(c["path"] for c in data["components"] if c["name"] == name)

    def moved(value: Any) -> Any:
        if isinstance(value, str) and value.startswith(f"{old}/"):
            return f"{new}/{value[len(old) + 1 :]}"
        if isinstance(value, list):
            return [moved(v) for v in cast(list[Any], value)]
        if isinstance(value, dict):
            return {k: moved(v) for k, v in cast(dict[str, Any], value).items()}
        return value

    for key in list(data):
        if key != "overrides":
            data[key] = moved(data[key])
    for c in data["components"]:
        if c["name"] == name:
            c["path"] = new


def remove_component(data: dict[str, Any], name: str) -> None:
    data["components"] = [c for c in data["components"] if c["name"] != name]
    for key, section in data.items():
        if key == "overrides" or not isinstance(section, dict):
            continue
        entries: object = cast(dict[str, Any], section).get("components")
        if isinstance(entries, list):
            kept = [
                e for e in cast(list[dict[str, Any]], entries) if e.get("name") != name
            ]
            section["components"] = kept
            for e in kept:
                calls: object = e.get("calls")
                if isinstance(calls, list):
                    e["calls"] = [c for c in cast(list[str], calls) if c != name]
    data["git"]["scopes"] = [s for s in data["git"]["scopes"] if s != name]
    data["components_talk"] = False


def test_refuses_a_folder_alpha_did_not_generate(tmp_path: Path):
    with pytest.raises(GenerateError, match="Run /alpha:install there first"):
        plan(tmp_path)


def test_update_needs_an_installed_project(tmp_path: Path):
    place_answers(tmp_path, SCENARIO)
    out = run_cli("update", str(tmp_path), env={"ALPHA_SOURCE": str(PLUGIN_ROOT)})
    assert out.returncode == 1
    assert "alpha isn't installed in" in out.stderr and "/alpha:install" in out.stderr


def test_commit_group_sorts_paths_by_what_made_them():
    component_of = {"api/pyproject.toml": "api"}
    assert commit_group("api/pyproject.toml", component_of) == "build:api"
    assert commit_group(WORKFLOW, component_of) == "ci"
    assert commit_group(".github/jactionlint.yaml", component_of) == "ci"
    assert commit_group(DEPENDABOT, component_of) == "dependabot"
    assert commit_group("CLAUDE.md", component_of) == "chore"
    assert commit_group(".claude/settings.json", component_of) == "chore"
    assert commit_group("docs/x.md", component_of) == "docs"
    assert commit_group("README.md", component_of) == "docs"
    for tooling in ("mise.toml", "_typos.toml", "lychee.toml", ".betterleaks.toml"):
        assert commit_group(tooling, component_of) == "tooling"


def test_nothing_to_change_after_generation(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    p = plan(target)
    assert p.changes == ()
    assert describe(p, target) == "alpha update: nothing to change"


def test_invalid_answers_name_the_area_to_revisit(tmp_path: Path, git_env: None):
    generated_repo(tmp_path, SCENARIO)
    data = answers(tmp_path)
    data["components"].append(
        {**data["components"][0], "name": "worker", "path": "worker"}
    )
    data["layout"] = "monorepo"
    save(tmp_path, data)
    with pytest.raises(GenerateError) as err:
        plan(tmp_path)
    assert str(err.value).startswith("Revisit the architecture area:")


def test_R31_a_cycle_in_an_installed_project_names_the_area(
    tmp_path: Path, git_env: None
):
    generated_repo(tmp_path, SCENARIO)
    data = answers(tmp_path)
    clone_component(data, "api", "core", "core")
    for entry in data["architecture"]["components"]:
        entry["calls"] = {"api": ["core"], "core": ["api"], "web": ["api"]}[
            entry["name"]
        ]
    save(tmp_path, data)
    with pytest.raises(GenerateError) as err:
        plan(tmp_path)
    assert str(err.value) == (
        "Revisit the architecture area: architecture.components: api → core → api "
        "is a cycle. Remove one of these calls, move what both need into a "
        'component of its own, or set "workspace": false in the components area '
        "when these calls go over HTTP or a queue"
    )


def test_user_edits_stay_and_the_change_lands(tmp_path: Path, git_env: None):
    """An answer change lands and the user's edit in CLAUDE.md survives."""
    target = generated_repo(tmp_path, SCENARIO)
    claude_md = target / "CLAUDE.md"
    claude_md.write_text(claude_md.read_text() + "Team rule: ask before deploys.\n")
    commit(target, "docs: Add a team rule")
    data = answers(target)
    add_a_risk_path(data)
    data["git"]["scopes"].append("deps")
    save(target, data)
    p = plan(target)
    assert kinds(p)["docs/alpha/principles.toml"] == "change"
    assert kinds(p)["CLAUDE.md"] == "merge"
    apply.write(target, p)
    assert '"infra/**"' in (target / "docs/alpha/principles.toml").read_text()
    text = claude_md.read_text()
    assert text.endswith("Team rule: ask before deploys.\n")
    assert "scopes: api, web, deps," in text


def test_an_update_in_a_later_year_keeps_the_license_s_year(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    assert "(c) 2026 " in (target / "LICENSE").read_text()
    p = apply.plan(target, PLUGIN_ROOT, SOURCE, date(2028, 1, 2))
    assert "(c) 2026 " in p.texts["LICENSE"]
    assert "LICENSE" not in kinds(p)


@pytest.mark.parametrize("tracked", [False, True])
def test_R1_an_update_commits_the_licence_the_answers_name(
    tmp_path: Path, git_env: None, tracked: bool
):
    """A clone without that file couldn't read its answers."""
    target = generated_repo(tmp_path, SCENARIO)
    theirs = target / "legal" / "EULA.txt"
    theirs.parent.mkdir()
    theirs.write_text("A draft.\n")
    if tracked:
        commit(target, "docs: Draft a licence")
    theirs.write_text("Ours.\n")
    data = answers(target)
    data["identity"]["license_file"] = "legal/EULA.txt"
    save(target, data)
    apply.write(target, plan(target))
    gitops.commit(target, load_project_principles(target), [], body="Our licence.")
    assert git(target, "status", "--porcelain") == ""
    assert git(target, "show", "HEAD:legal/EULA.txt") == "Ours."
    assert git(target, "show", "HEAD:LICENSE") == "Ours."
    assert "- docs: LICENSE, legal/EULA.txt" in git(target, "log", "-1", "--format=%b")


def test_R1_a_licence_named_like_a_pattern_commits_no_other_file(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    for name in ("E*.txt", "Eother.txt"):
        (target / name).write_text("Ours.\n")
    data = answers(target)
    data["identity"]["license_file"] = "E*.txt"
    save(target, data)
    apply.write(target, plan(target))
    gitops.commit(target, load_project_principles(target), [], body="Our licence.")
    assert git(target, "status", "--porcelain") == "?? Eother.txt"


def test_R1_an_update_leaves_an_edited_licence_no_answer_names(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    licence = target / "LICENSE"
    licence.write_text(licence.read_text() + "A clause we still discuss.\n")
    data = answers(target)
    add_a_risk_path(data)
    save(target, data)
    apply.write(target, plan(target))
    gitops.commit(target, load_project_principles(target), [], body="Our risks.")
    assert git(target, "status", "--porcelain") == "M LICENSE"


def link_requirements(target: Path, doc: str) -> None:
    data = answers(target)
    data["documentation"]["existing"] = {"requirements": doc}
    save(target, data)


def test_R6_an_update_waits_for_the_linked_docs_commit(tmp_path: Path, git_env: None):
    """A clone without the doc couldn't read its answers. An edit to a
    committed doc stays the user's and stops nothing."""
    target = generated_repo(tmp_path, SCENARIO)
    old, new = target / "docs/reqs.md", target / "docs/our needs.md"
    old.write_text("# Ours\n")
    link_requirements(target, "docs/reqs.md")
    with pytest.raises(GenerateError, match=r"docs/reqs\.md, which the last commit"):
        plan(target)
    commit(target, "docs: Write our requirements")

    git(target, "mv", str(old), str(new))
    link_requirements(target, "docs/our needs.md")
    with pytest.raises(GenerateError) as refused:
        plan(target)
    shown = "git add 'docs/our needs.md' && git commit -m 'docs: Add the linked doc'"
    assert shown in str(refused.value)
    assert subprocess.run(shown, shell=True, cwd=target).returncode == 0
    new.write_text("# Ours, half edited\n")
    apply.write(target, plan(target))
    gitops.commit(target, load_project_principles(target), [], body="Our doc moved.")
    assert git(target, "status", "--porcelain") == 'M "docs/our needs.md"'


SPEC = "docs/alpha/specification.md"


def set_requirement(target: Path, item: int, **fields: str | None) -> None:
    data = answers(target)
    saved = data["requirements"]["items"][item]
    for key, value in fields.items():
        if value is None:
            del saved[key]
        else:
            saved[key] = value
    save(target, data)


def alpha(*args: str) -> str:
    done = run_cli(*args)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def fill_in_the_first_test(target: Path) -> None:
    """What the feature playbook does once the test is written, up to its
    commit."""
    set_requirement(target, 0, test="api/tests/test_embed.py")
    test = target / "api/tests/test_embed.py"
    test.parent.mkdir(parents=True, exist_ok=True)
    test.write_text("def test_R1_embeds() -> None:\n    assert True\n")
    alpha("update", str(target))


def commit_the_fill(target: Path) -> None:
    commit(target, "feat(api): Embed the payload")
    head = git(target, "rev-parse", "HEAD")
    said = alpha("commit", str(target), "--body", "R1 has its test.")
    assert "Recorded this render" in said
    assert git(target, "rev-parse", "HEAD") == head
    assert git(target, "status", "--porcelain") == ""


def update_and_commit(target: Path) -> str:
    """The specification after an update that needs no merge by hand."""
    assert "merge by hand" not in alpha("update", str(target))
    alpha("commit", str(target), "--body", "The requirements changed.")
    return (target / SPEC).read_text()


def test_R8_a_filled_in_test_leaves_later_updates_a_clean_base(
    tmp_path: Path, git_env: None
):
    """alpha writes the cell in the test's own commit and records the render,
    so neither a change to the next row nor taking the test back conflicts."""
    target = generated_repo(tmp_path, SCENARIO)
    assert "nothing to change" in alpha("update", str(target), "--dry-run")
    fill_in_the_first_test(target)
    assert "| `api/tests/test_embed.py` |" in (target / SPEC).read_text()
    commit_the_fill(target)
    assert "nothing to change" in alpha("update", str(target), "--dry-run")

    set_requirement(target, 1, text="A user can check an image.")
    spec = update_and_commit(target)
    assert "A user can check an image." in spec
    assert "| `api/tests/test_embed.py` |" in spec

    set_requirement(target, 0, test=None)
    spec = update_and_commit(target)
    assert "test_embed.py" not in spec and spec.count("| planned |") == 2


def test_R8_a_test_filled_in_beside_a_users_edit_is_merged_once(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    spec = target / SPEC
    theirs = "embed a signed payload (see our wiki)"
    spec.write_text(spec.read_text().replace("embed a signed trust payload", theirs, 1))
    commit(target, "docs: Point at the wiki")
    fill_in_the_first_test(target)
    assert (target / PROPOSALS / SPEC).is_file()
    row = next(r for r in spec.read_text().splitlines() if r.startswith("| R1 "))
    merged = row.replace("| planned |", "| `api/tests/test_embed.py` |")
    spec.write_text(spec.read_text().replace(row, merged))
    commit_the_fill(target)
    assert not (target / PROPOSALS).exists()

    assert "nothing to change" in alpha("update", str(target), "--dry-run")
    assert merged in spec.read_text() and theirs in merged


def test_R8_a_test_saved_while_an_update_waits_is_filled_in_by_it(
    tmp_path: Path, git_env: None
):
    """With other changes waiting, the playbook commits the answers with the
    test and leaves the table to the update that brings them all."""
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    add_a_risk_path(data)
    save(target, data)
    commit(target, "chore: Save our risks")
    assert "nothing to change" not in alpha("update", str(target), "--dry-run")
    set_requirement(target, 0, test="api/tests/test_embed.py")
    commit(target, "feat(api): Embed the payload")
    assert "| `api/tests/test_embed.py` |" in update_and_commit(target)


def test_R36_an_update_says_how_to_name_older_requirements(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    del data["requirements"]["items"][0]["name"]
    save(target, data)
    with pytest.raises(GenerateError) as refused:
        plan(target)
    message = str(refused.value)
    assert message.startswith("Revisit the requirements area: ")
    assert "/alpha:update requirements" in message


@pytest.mark.parametrize("named", ["licence", "doc"])
def test_R1_an_update_refuses_an_ignored_file_the_answers_name(
    tmp_path: Path, git_env: None, named: str
):
    target = generated_repo(tmp_path, SCENARIO)
    ignore = target / ".gitignore"
    ignore.write_text(ignore.read_text() + "ours.*\n")
    commit(target, "chore: Ignore our files")
    (target / "ours.md").write_text("Ours.\n")
    if named == "doc":
        link_requirements(target, "ours.md")
    else:
        data = answers(target)
        data["identity"]["license_file"] = "ours.md"
        save(target, data)
    with pytest.raises(GenerateError, match=r"git ignores ours\.md.*Narrow the rule"):
        plan(target)


def test_settling_an_open_area_applies_it(tmp_path: Path, git_env: None):
    """An area left open at setup is applied once it is settled."""
    path = place_answers(tmp_path, SCENARIO)
    full = json.loads(path.read_text())
    opened = json.loads(path.read_text())
    opened["areas"]["ui"] = "open"
    del opened["ui"]
    path.write_text(json.dumps(opened))
    install(tmp_path)
    git(tmp_path, "init", "-q", "-b", "main")
    gitops.commit(tmp_path, load_project_principles(tmp_path), [])
    spec = tmp_path / "docs/alpha/specification.md"
    assert "## UI" not in spec.read_text()
    visual = next(
        x
        for x in load_project_principles(tmp_path)["principles"]
        if x["id"] == "visual-system"
    )
    assert visual.get("active", True) is False

    data = answers(tmp_path)
    data["areas"]["ui"] = "done"
    data["ui"] = full["ui"]
    save(tmp_path, data)
    apply.write(tmp_path, plan(tmp_path))

    library = full["ui"]["components"][0]["library"]
    assert library in spec.read_text().split("## UI\n")[1]
    visual = next(
        x
        for x in load_project_principles(tmp_path)["principles"]
        if x["id"] == "visual-system"
    )
    assert visual.get("active", True) is True
    assert "settle the UI" not in spec.read_text()


def test_overlapping_edit_leaves_the_file_and_writes_a_proposal(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    principles = target / "docs/alpha/principles.toml"
    edited = principles.read_text().replace(
        "risk_paths = [", 'risk_paths = ["ops/**", ', 1
    )
    principles.write_text(edited)
    commit(target, "docs: Review smaller batches")
    data = answers(target)
    data["agent_workflow"]["extra_risk_paths"].append("infra/**")
    save(target, data)
    p = plan(target)
    assert kinds(p)["docs/alpha/principles.toml"] == "conflict"
    apply.write(target, p)
    assert principles.read_text() == edited
    assert (
        "<<<<<<< yours"
        in (target / PROPOSALS / "docs/alpha/principles.toml").read_text()
    )
    assert "merge by hand" in describe(p, target)


def test_uncommitted_change_in_a_file_alpha_changes_is_refused(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    claude_md = target / "CLAUDE.md"
    claude_md.write_text(claude_md.read_text() + "Draft rule.\n")
    data = answers(target)
    data["git"]["scopes"].append("deps")
    save(target, data)
    with pytest.raises(GenerateError) as err:
        plan(target)
    assert "CLAUDE.md" in str(err.value)
    assert "Commit or stash" in str(err.value)


def test_stale_files_are_listed_not_deleted(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    data["releases"]["changelog"] = "none"
    save(target, data)
    p = plan(target)
    assert kinds(p)["CHANGELOG.md"] == "stale"
    apply.write(target, p)
    assert (target / "CHANGELOG.md").is_file()
    assert "stale     CHANGELOG.md" in describe(p, target)


def test_added_component_gets_templates_ci_and_dated_rows(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    clone_component(data, "api", "worker", "worker")
    save(target, data)
    p = plan(target)
    assert p.new_components == ("worker",)
    assert kinds(p)["worker/pyproject.toml"] == "new"
    assert kinds(p)[WORKFLOW] == "change"
    assert "worker" in text_of(p, WORKFLOW)
    rows = text_of(p, "docs/alpha/dependencies.md").splitlines()
    worker = [r for r in rows if r.startswith("| ") and " | worker | " in r]
    api = [r for r in rows if r.startswith("| ") and " | api | " in r]
    assert worker and all(r.endswith("| 2026-11-02 |") for r in worker)
    assert api and all(r.endswith("| 2026-10-19 |") for r in api)
    assert 'name = "worker"' in text_of(p, "docs/alpha/principles.toml")
    assert "alpha bootstrap" in describe(p, target)


def test_R47_a_row_the_kit_adds_later_is_dated_the_day_it_is_logged(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, "rust-cli")
    (target / "Cargo.lock").write_text(
        'version = 4\n\n[[package]]\nname = "insta"\nversion = "1.49.0"\n'
    )
    commit(target, "build: Lock insta")
    rows = text_of(plan(target), "docs/alpha/dependencies.md").splitlines()
    cli = [r for r in rows if r.startswith("| ") and " | cli | " in r]
    (insta,) = [r for r in cli if r.startswith("| cargo-insta | cli |")]
    assert insta.endswith(f"| {TODAY.isoformat()} |")
    others = [r for r in cli if r != insta]
    assert others and all(r.endswith("| 2026-10-19 |") for r in others)


def test_new_component_folder_with_uncommitted_files_is_refused(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    (target / "worker").mkdir()
    (target / "worker/notes.txt").write_text("mine\n")
    add_worker(target)
    with pytest.raises(GenerateError) as err:
        plan(target)
    assert str(err.value) == (
        "Commit or move your files in worker/ first (worker/notes.txt), then "
        f"run alpha update {target} again."
    )


def test_moved_component_waits_for_its_files(tmp_path: Path, git_env: None):
    generated_repo(tmp_path, SCENARIO)
    data = answers(tmp_path)
    move_component(data, "api", "backend")
    save(tmp_path, data)
    with pytest.raises(GenerateError, match="git mv"):
        plan(tmp_path)


OVERRIDE_ROW = "| observability | loosen | component:api |"


def test_removing_a_component_with_a_scoped_override_plans_cleanly(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    assert data["overrides"][0]["scope"] == "component:api"
    assert OVERRIDE_ROW in (target / "CONTRIBUTING.md").read_text()
    remove_component(data, "api")
    data["architecture"]["contracts"] = {"format": "none", "paths": []}
    save(target, data)
    p = plan(target)
    assert OVERRIDE_ROW in text_of(p, "CONTRIBUTING.md")
    principles = text_of(p, "docs/alpha/principles.toml")
    assert "loosen (component:api)" not in principles
    apply.write(target, p)
    commit_the_update(target)
    data = answers(target)
    add_a_risk_path(data)
    save(target, data)
    assert kinds(plan(target))["docs/alpha/principles.toml"] == "change"


def test_a_removed_components_dependency_folders_are_named(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    (target / "api/.venv").mkdir(parents=True)
    (target / "api/.venv/pyvenv.cfg").write_text("home = /usr/bin\n")
    (target / "api/target").mkdir()  # no CACHEDIR.TAG: not cargo's
    (target / "web/node_modules").mkdir(parents=True)  # web stays
    data = answers(target)
    remove_component(data, "api")
    data["architecture"]["contracts"] = {"format": "none", "paths": []}
    save(target, data)
    text = describe(plan(target), target)
    assert (
        "stale     api/.venv (a dependency folder api left behind in api/: delete it)"
    ) in text
    assert "api/target" not in text and "node_modules" not in text
    assert (target / "api/.venv").is_dir()  # the user's to delete


def test_renaming_a_component_leaves_its_override_inert(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    clone_component(data, "api", "backend", "api")
    remove_component(data, "api")
    data["components_talk"] = True
    next(c for c in data["architecture"]["components"] if c["name"] == "web")[
        "calls"
    ] = ["backend"]
    save(target, data)
    p = plan(target)
    assert "loosen (component:api)" not in text_of(p, "docs/alpha/principles.toml")


def test_override_for_a_component_that_never_existed_is_refused(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    data["overrides"].append({**data["overrides"][0], "scope": "component:ghost"})
    save(target, data)
    with pytest.raises(GenerateError, match="there is no component named 'ghost'"):
        plan(target)


def test_moved_component_without_manifests_waits_for_its_files(
    tmp_path: Path, git_env: None
):
    data = json.loads(place_answers(tmp_path, SCENARIO).read_text())
    recipe: dict[str, Any] = {**shell_recipe(), "manifests": []}
    data["recipes"] = {"shell": recipe}
    next(c for c in data["components"] if c["name"] == "api")["stack"] = "shell"
    (tmp_path / PROJECT_JSON).write_text(json.dumps(data))
    prove(tmp_path)
    install(tmp_path)
    gitops.commit(tmp_path, load_project_principles(tmp_path), [])
    assert (tmp_path / "api/tool.cfg").is_file()
    data = answers(tmp_path)
    move_component(data, "api", "backend")
    save(tmp_path, data)
    with pytest.raises(GenerateError, match="git mv"):
        plan(tmp_path)


def test_moved_component_merges_against_its_old_files(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    git(target, "mv", "api", "backend")
    commit(target, "refactor: Move the API to backend")
    data = answers(target)
    move_component(data, "api", "backend")
    save(target, data)
    p = plan(target)
    assert [c.path for c in p.changes if c.kind == "conflict"] == []
    assert kinds(p).get("backend/pyproject.toml") not in ("new", "conflict")
    assert p.changes


def test_update_refuses_while_an_update_awaits_commit(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    principles = target / "docs/alpha/principles.toml"
    principles.write_text(
        principles.read_text().replace("risk_paths = [", 'risk_paths = ["ops/**", ', 1)
    )
    commit(target, "docs: Review smaller batches")
    data = answers(target)
    data["agent_workflow"]["extra_risk_paths"].append("infra/**")
    save(target, data)
    apply.write(target, plan(target))
    with pytest.raises(
        GenerateError, match="An update is waiting for alpha commit"
    ) as e:
        plan(target)
    assert f"run alpha commit {target} (an update needs --body '<why>')" in str(e.value)
    assert f"Merge or delete any proposals in {PROPOSALS}/" in str(e.value)
    assert (target / UPDATE_STATE).is_file()
    assert (target / PROPOSALS / "docs/alpha/principles.toml").is_file()


def test_update_with_nothing_to_change_writes_nothing(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    before = (target / PROJECT_JSON).read_bytes()
    out = run_cli("update", str(target), env={"ALPHA_SOURCE": str(PLUGIN_ROOT)})
    assert out.returncode == 0, out.stderr
    assert out.stdout == "alpha update: nothing to change\n"
    assert (target / PROJECT_JSON).read_bytes() == before
    assert not (target / UPDATE_STATE).exists()


def test_cli_dry_run_prints_changes_and_writes_nothing(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    add_a_risk_path(data)
    save(target, data)
    out = run_cli(
        "update", str(target), "--dry-run", env={"ALPHA_SOURCE": str(PLUGIN_ROOT)}
    )
    assert out.returncode == 0, out.stderr
    assert "alpha update: 1 file to change" in out.stdout
    assert "--- a/docs/alpha/principles.toml" in out.stdout.splitlines()
    assert git(target, "status", "--porcelain") == f"M {PROJECT_JSON}"


def add_worker(target: Path) -> None:
    data = answers(target)
    clone_component(data, "api", "worker", "worker")
    save(target, data)


WHY = "Add the vm crate for the VM work."
TRAILER = "Co-Authored-By: T <t@example.com>"


def commit_the_update(target: Path) -> tuple[list[str], list[str]]:
    return gitops.commit(target, load_project_principles(target), [], WHY)


def message_of(target: Path) -> tuple[str, str]:
    subject, body = git(target, "log", "-1", "--format=%B").split("\n\n", 1)
    return subject, body


def group_labels(body: str) -> list[str]:
    return [line.split(":")[0] for line in body.splitlines() if line.startswith("- ")]


def place_rust_workspace(target: Path) -> None:
    """Answers for a Cargo workspace of the members model and extract."""
    answers_file = place_rust_monorepo(target)
    data = json.loads(answers_file.read_text())
    for name in ("model", "extract"):
        clone_component(data, "cli", name, name)
    for name in ("cli", "core", "api"):
        remove_component(data, name)
    answers_file.write_text(json.dumps(data))


def commit_the_install(target: Path) -> None:
    (target / "Cargo.lock").write_text("version = 4\n")  # as setup writes it
    gitops.commit(target, load_project_principles(target), [])


def test_commit_update_commits_only_alphas_files_in_one_commit(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    base = git(target, "rev-parse", "HEAD")
    add_worker(target)
    p = plan(target)
    apply.write(target, p)
    (target / "notes.txt").write_text("mine\n")
    hashes, notes = commit_the_update(target)
    assert hashes == [git(target, "rev-parse", "HEAD")]
    assert git(target, "rev-list", "--count", f"{base}..HEAD") == "1"
    subject, body = message_of(target)
    assert subject == "chore: Add the worker component"
    expected = ["- docs", "- Claude Code", "- check tools", "- worker", "- CI"]
    if DEPENDABOT in p.groups:
        expected.append("- dependabot")
    assert group_labels(body) == expected
    assert notes == []
    assert git(target, "status", "--porcelain") == "?? notes.txt"
    assert not (target / UPDATE_STATE).exists()
    assert not (target / PROPOSALS).exists()


def test_commit_update_labels_an_existing_components_files(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    (target / UPDATE_STATE).parent.mkdir(parents=True, exist_ok=True)
    (target / "api/extra.txt").write_text("x\n")
    (target / UPDATE_STATE).write_text(
        json.dumps(
            {
                "groups": {"api/extra.txt": "build:api"},
                "new_components": [],
                "conflicts": {},
                "render_tree": git(target, "rev-parse", "HEAD^{tree}"),
            }
        )
    )
    commit_the_update(target)
    assert message_of(target) == (
        "chore: Update alpha's files",
        f"{WHY}\n\n- api: api/extra.txt",
    )


def test_R11_an_update_is_one_commit_that_builds(tmp_path: Path, git_env: None):
    place_rust_workspace(tmp_path)
    install(tmp_path)
    commit_the_install(tmp_path)
    base = git(tmp_path, "rev-parse", "HEAD")
    data = answers(tmp_path)
    clone_component(data, "model", "vm", "vm")
    save(tmp_path, data)
    apply.write(tmp_path, plan(tmp_path))
    # What alpha bootstrap --component vm leaves: setup rewrote the root lock.
    (tmp_path / "Cargo.lock").write_text("version = 4\n# vm\n")
    (tmp_path / "vm/notes.txt").write_text("made by bootstrap\n")
    done = run_cli("commit", str(tmp_path), "--body", WHY, "--trailer", TRAILER)
    assert done.returncode == 0, done.stderr
    assert git(tmp_path, "rev-list", "--count", f"{base}..HEAD") == "1"
    assert git(tmp_path, "status", "--porcelain") == ""
    subject, body = message_of(tmp_path)
    assert subject == "chore: Add the vm component"
    assert body.startswith(f"{WHY}\n\n- docs: ")
    assert "- rust workspace: Cargo.toml" in body.splitlines()
    assert body.endswith(f"\n\n{TRAILER}")
    changed = git(tmp_path, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert {"Cargo.toml", "Cargo.lock", "vm/Cargo.toml", "vm/notes.txt"} <= set(changed)
    tracked = git(tmp_path, "ls-tree", "-r", "--name-only", "HEAD").splitlines()
    root = tomllib.loads(git(tmp_path, "show", "HEAD:Cargo.toml"))
    members = root["workspace"]["members"]
    assert sorted(members) == ["extract", "model", "vm"]
    assert {f"{m}/Cargo.toml" for m in members} <= set(tracked)


@pytest.mark.parametrize(
    ("names", "subject"),
    [
        (["vm", "db"], "chore: Add the vm and db components"),
        (["vm", "db", "ui"], "chore: Add the vm, db and ui components"),
        (["ingestion", "reporting", "scheduler"], "chore: Add 3 components"),
        (["inventory-reconciliation-services"], "chore: Add 1 component"),
        ([], "chore: Update alpha's files"),
    ],
)
def test_R11_the_update_subject_names_what_it_adds(
    tmp_path: Path, git_env: None, names: list[str], subject: str
):
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    for name in names:
        clone_component(data, "api", name, name)
    if not names:
        add_a_risk_path(data)
    save(target, data)
    apply.write(target, plan(target))
    commit_the_update(target)
    assert message_of(target)[0] == subject


def test_R11_an_update_commit_without_a_why_is_refused(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    head = git(target, "rev-parse", "HEAD")
    add_worker(target)
    apply.write(target, plan(target))
    done = run_cli("commit", str(target))
    assert done.returncode == 1
    assert done.stderr.strip() == (
        "an update's commit needs --body '<why>': say why the change was made"
    )
    assert git(target, "rev-parse", "HEAD") == head
    assert (target / UPDATE_STATE).is_file()


def test_R11_a_kit_sync_is_one_commit(tmp_path: Path, git_env: None):
    place_rust_workspace(tmp_path)
    installed = plan(tmp_path)
    older = installed.texts["clippy.toml"] + "# as an older kit wrote it\n"
    apply.write(
        tmp_path,
        replace(
            installed,
            texts={**installed.texts, "clippy.toml": older},
            changes=tuple(
                Change(c.path, c.kind, older) if c.path == "clippy.toml" else c
                for c in installed.changes
            ),
        ),
    )
    commit_the_install(tmp_path)
    base = git(tmp_path, "rev-parse", "HEAD")
    sync = plan(tmp_path)
    assert kinds(sync) == {"clippy.toml": "change"}
    apply.write(tmp_path, sync)
    (tmp_path / "Cargo.lock").write_text("version = 4\n# synced\n")  # setup's
    commit_the_update(tmp_path)
    assert git(tmp_path, "rev-list", "--count", f"{base}..HEAD") == "1"
    assert message_of(tmp_path) == (
        "chore: Update alpha's files",
        f"{WHY}\n\n- rust workspace: clippy.toml",
    )
    assert git(tmp_path, "status", "--porcelain") == ""


def test_R11_a_new_component_lands_with_its_principles_declined(
    tmp_path: Path, git_env: None
):
    """With alpha's change to docs/alpha/principles.toml declined, the principles
    on disk don't list the new component; its files still go in the one commit."""
    target = generated_repo(tmp_path, SCENARIO)
    principles = target / "docs/alpha/principles.toml"
    lines = principles.read_text().splitlines(keepends=True)
    last = max(i for i, line in enumerate(lines) if line.startswith("[[components]]"))
    after = next(
        i
        for i in range(last + 1, len(lines))
        if lines[i].startswith("[") and not lines[i].startswith(("[components", "[[c"))
    )
    lines[after - 1] = "# mine\n"  # where alpha writes the new component's table
    principles.write_text("".join(lines))
    commit(target, "docs: Note the components")
    data = answers(target)
    clone_component(data, "api", "vm", "vm")
    save(target, data)
    p = plan(target)
    assert kinds(p)["docs/alpha/principles.toml"] == "conflict"
    apply.write(target, p)
    (target / PROPOSALS / "docs/alpha/principles.toml").unlink()
    hashes, notes = commit_the_update(target)
    assert len(hashes) == 1
    changed = git(target, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert "vm/pyproject.toml" in changed
    assert "- vm" in group_labels(message_of(target)[1])
    assert notes == []
    assert git(target, "status", "--porcelain") == ""


def test_R11_a_path_too_long_to_wrap_still_commits(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    assert git(target, "config", "core.hooksPath") == ".claude/alpha/githooks"
    data = answers(target)
    clone_component(
        data, "web", "ledger", "services/payments/reconciliation-ledger-service"
    )
    save(target, data)
    apply.write(target, plan(target))
    hashes, _ = commit_the_update(target)
    assert hashes == [git(target, "rev-parse", "HEAD")]
    long = [line for line in message_of(target)[1].splitlines() if len(line) > 72]
    assert (
        "  services/payments/reconciliation-ledger-service/.dependency-cruiser.cjs,"
        in long
    )


def test_R11_the_body_keeps_its_list_items(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    add_a_risk_path(data)
    save(target, data)
    apply.write(target, plan(target))
    why = (
        "Two deploy scripts broke staging:\n"
        "- the first one\n"
        "* the second one, whose description runs long enough to need a wrap\n"
        "  at 72"
    )
    gitops.commit(target, load_project_principles(target), [], why)
    assert message_of(target)[1].split("\n\n")[0] == (
        "Two deploy scripts broke staging:\n"
        "- the first one\n"
        "* the second one, whose description runs long enough to need a wrap at\n"
        "  72"
    )


def test_R11_the_body_keeps_its_paragraphs(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    add_a_risk_path(data)
    save(target, data)
    apply.write(target, plan(target))
    first = (
        "Infrastructure code now gets the risk-path review, since a broken "
        "deploy script took the staging cluster down twice this month."
    )
    second = "The second paragraph\nkeeps its own place."
    gitops.commit(target, load_project_principles(target), [], f"{first}\n\n{second}\n")
    paragraphs = message_of(target)[1].split("\n\n")
    assert " ".join(paragraphs[0].splitlines()) == first
    assert max(len(line) for line in paragraphs[0].splitlines()) <= 72
    assert len(paragraphs[0].splitlines()) == 2
    assert paragraphs[1] == "The second paragraph keeps its own place."
    assert group_labels(paragraphs[2]) == ["- docs"]


def test_commit_update_without_an_update_is_explained(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    with pytest.raises(GenerateError, match="Nothing to commit: run alpha apply"):
        commit_the_update(target)


def conflicting_update(target: Path) -> Path:
    principles = target / "docs/alpha/principles.toml"
    principles.write_text(
        principles.read_text().replace("risk_paths = [", 'risk_paths = ["ops/**", ', 1)
    )
    commit(target, "docs: Review smaller batches")
    data = answers(target)
    data["agent_workflow"]["extra_risk_paths"].append("infra/**")
    save(target, data)
    apply.write(target, plan(target))
    return principles


def merge_the_proposal(principles: Path, proposal: Path) -> None:
    assert "infra/**" in proposal.read_text()
    text = principles.read_text()
    principles.write_text(text.replace('"ops/**", ', '"ops/**", "infra/**", ', 1))


def decline_the_proposal(principles: Path, proposal: Path) -> None:
    proposal.unlink()


@pytest.mark.parametrize("resolve", [merge_the_proposal, decline_the_proposal])
def test_R11_an_unmerged_proposal_refuses_the_commit(
    tmp_path: Path, git_env: None, resolve: Callable[[Path, Path], None]
):
    target = generated_repo(tmp_path, SCENARIO)
    principles = conflicting_update(target)
    rel = "docs/alpha/principles.toml"
    proposal = target / PROPOSALS / rel

    def git_state() -> list[str]:
        return [
            git(target, "for-each-ref"),
            git(target, "ls-files", "--stage"),
            git(target, "status", "--porcelain"),
        ]

    before = git_state()
    waiting = (target / UPDATE_STATE).read_bytes()
    done = run_cli("commit", str(target), "--body", WHY)
    assert done.returncode == 1
    assert done.stderr.strip() == (
        "Nothing was committed: alpha's change isn't merged into these files yet:\n"
        f"  {rel} (proposal: {PROPOSALS}/{rel})\n"
        "Edit each file to take in alpha's change. To decline the change for good "
        "(alpha won't offer it again), keep your version of the file and delete its "
        f'proposal. Then rerun "alpha commit {target}".'
    )
    assert git_state() == before
    assert (target / UPDATE_STATE).read_bytes() == waiting
    assert proposal.is_file()

    resolve(principles, proposal)
    kept = principles.read_text()
    hashes, notes = commit_the_update(target)
    assert hashes == [git(target, "rev-parse", "HEAD")]
    assert notes == []
    assert principles.read_text() == kept
    assert (rel in message_of(target)[1]) == ("infra/**" in kept)
    assert not (target / PROPOSALS).exists()
    assert plan(target).changes == ()


def test_R11_a_failed_commit_keeps_its_state(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path / "project", SCENARIO)
    principles = conflicting_update(target)
    proposal = target / PROPOSALS / "docs/alpha/principles.toml"
    merge_the_proposal(principles, proposal)
    offered = proposal.read_text()
    waiting = (target / UPDATE_STATE).read_bytes()
    base = git(target, "for-each-ref")
    hooks = git(target, "config", "core.hooksPath")
    refusing = tmp_path / "hooks/commit-msg"
    refusing.parent.mkdir()
    refusing.write_text("#!/bin/sh\necho 'not today' >&2\nexit 1\n")
    refusing.chmod(0o755)
    git(target, "config", "core.hooksPath", str(refusing.parent))

    done = run_cli("commit", str(target), "--body", WHY)
    assert done.returncode == 1
    assert "not today" in done.stderr
    assert (target / UPDATE_STATE).read_bytes() == waiting
    assert proposal.read_text() == offered
    assert git(target, "for-each-ref") == base  # no commit and no render base

    git(target, "config", "core.hooksPath", hooks)
    hashes, notes = commit_the_update(target)
    assert hashes == [git(target, "rev-parse", "HEAD")] and notes == []
    assert not (target / UPDATE_STATE).exists() and not proposal.exists()
    assert plan(target).changes == ()


@pytest.mark.parametrize("left", ["<<<<<<< yours", "||||||| before", ">>>>>>> alpha\r"])
def test_R11_a_conflict_marker_left_in_a_file_refuses_the_commit(
    tmp_path: Path, git_env: None, left: str
):
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    claude = target / "CLAUDE.md"
    purpose = data["identity"]["value_proposition"]
    claude.write_text(claude.read_text().replace(purpose, "Our own words."))
    commit(target, "docs: Reword the purpose")
    data["identity"]["value_proposition"] = "Alpha's new words."
    save(target, data)
    apply.write(target, plan(target))
    proposal = target / PROPOSALS / "CLAUDE.md"
    assert left.strip() in proposal.read_text().splitlines()
    proposal.unlink()  # as `mv` over the file would
    merged = claude.read_text().replace("Our own words.", "Our and alpha's words.")
    claude.write_bytes(f"{merged}{left}\n".encode())
    head = git(target, "rev-parse", "HEAD")
    done = run_cli("commit", str(target), "--body", WHY)
    assert done.returncode == 1
    assert f"  CLAUDE.md (conflict markers left: {left.strip()})\n" in done.stderr
    assert "indent one your text shows as an example" in done.stderr
    assert git(target, "rev-parse", "HEAD") == head

    claude.write_text(f"{merged}\n    {left.strip()}\n\nA heading\n=======\n")
    hashes, notes = commit_the_update(target)
    assert len(hashes) == 1 and notes == []


def test_update_state_labels_conflict_digests(tmp_path: Path, git_env: None):
    # The secrets check scans the state folder too, and reads bare hex next
    # to a path like "...-api-keys.md" as a leaked key.
    target = generated_repo(tmp_path, SCENARIO)
    principles = conflicting_update(target)
    state = json.loads((target / UPDATE_STATE).read_text())
    assert state["conflicts"] == {
        "docs/alpha/principles.toml": "sha256:"
        + hashlib.sha256(principles.read_bytes()).hexdigest()
    }


def test_commit_update_deletes_proposals_of_merged_conflicts(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    principles = conflicting_update(target)
    principles.write_text(principles.read_text().replace('"ops/**", ', "", 1))
    _, notes = commit_the_update(target)
    assert not [n for n in notes if "wasn't merged" in n]
    assert not (target / PROPOSALS).exists()


def test_R11_an_earlier_updates_proposal_doesnt_stop_the_commit(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    left = target / PROPOSALS / "docs/alpha/principles.toml"
    left.parent.mkdir(parents=True)
    left.write_text("as an earlier kit's update left it\n")
    data = answers(target)
    add_a_risk_path(data)
    save(target, data)
    apply.write(target, plan(target))
    hashes, notes = commit_the_update(target)
    assert len(hashes) == 1 and notes == []
    assert left.read_text() == "as an earlier kit's update left it\n"


def test_commit_update_errors_name_commit_update(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch
):
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    add_a_risk_path(data)
    save(target, data)
    apply.write(target, plan(target))
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.delenv(f"GIT_{role}_NAME")
        monkeypatch.delenv(f"GIT_{role}_EMAIL")
    with pytest.raises(GenerateError) as e:
        commit_the_update(target)
    assert f'"alpha commit {target}"' in str(e.value)


def test_commit_update_new_root_component_commits_alphas_files_and_the_lockfile(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, "python-ml-single")
    principles = load_project_principles(target)
    name = principles["components"][0]["name"]
    (target / "tool.txt").write_text("alpha\n")
    (target / "uv.lock").write_text("version = 1\n")  # as uv sync writes
    (target / "notes.txt").write_text("mine\n")
    (target / UPDATE_STATE).parent.mkdir(parents=True, exist_ok=True)
    (target / UPDATE_STATE).write_text(
        json.dumps(
            {
                "kind": "update",
                "groups": {"tool.txt": f"build:{name}"},
                "new_components": [name],
                "conflicts": {},
                "render_tree": git(target, "rev-parse", "HEAD^{tree}"),
            }
        )
    )
    _, notes = gitops.commit(target, principles, [], WHY)
    assert git(target, "status", "--porcelain") == "?? notes.txt"
    assert notes[0] == (
        f"{name} is at the project root, so only alpha's files and its lockfile "
        "were committed; commit any other files its bootstrap made yourself."
    )


def test_commit_update_handles_a_deleted_file_with_a_proposal(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    principles = target / "docs/alpha/principles.toml"
    principles.write_text(
        principles.read_text().replace("risk_paths = [", 'risk_paths = ["ops/**", ', 1)
    )
    commit(target, "docs: Review smaller batches")
    data = answers(target)
    data["agent_workflow"]["extra_risk_paths"].append("infra/**")
    save(target, data)
    apply.write(target, plan(target))
    loaded = load_project_principles(target)
    principles.unlink()
    _, notes = gitops.commit(target, loaded, [], WHY)
    assert not [n for n in notes if "wasn't merged" in n]
    assert not (target / UPDATE_STATE).exists()


def test_update_refuses_a_project_from_a_newer_alpha(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    set_kit_version(target, "99.0.0")
    with pytest.raises(GenerateError, match=r"set up by alpha 99\.0\.0, newer than"):
        plan(target)


def test_update_of_a_current_project_keeps_the_plain_notes(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    (target / "CONTRIBUTING.md").unlink()
    commit(target, "docs: Drop the contributing guide")
    principles = target / "docs/alpha/principles.toml"
    principles.write_text(
        principles.read_text().replace("risk_paths = [", 'risk_paths = ["ops/**", ', 1)
    )
    commit(target, "docs: Review smaller batches")
    add_worker(target)
    commit(target, "chore: Add a worker to the answers")
    data = answers(target)
    data["agent_workflow"]["extra_risk_paths"].append("infra/**")
    save(target, data)
    out = describe(plan(target), target)
    assert (
        "  conflict  docs/alpha/principles.toml (your edits overlap alpha's change: "
        "merge by hand)"
    ) in out
    assert "  skipped   CONTRIBUTING.md (you deleted it: alpha's change to it " in out
    assert "(kit " not in out


def test_a_failed_git_status_says_to_rerun_the_update(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    (target / ".git" / "index").write_bytes(b"not an index")
    data = json.loads((target / ".claude/alpha/project.json").read_text())
    data["git"]["scopes"].append("docs")
    (target / ".claude/alpha/project.json").write_text(json.dumps(data))
    with pytest.raises(GenerateError, match=r'then rerun "alpha update'):
        apply.plan(target, PLUGIN_ROOT, SOURCE, TODAY)


def test_a_failed_git_status_in_a_new_component_names_the_update(
    tmp_path: Path, git_env: None
):
    """The user already committed every file the component adds, so only its
    folder is left to look at."""
    target = generated_repo(tmp_path, SCENARIO)
    add_worker(target)
    p = plan(target)
    for change in p.changes:
        path = target / change.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text_of(p, change.path), encoding="utf-8")
    commit(target, "feat: Add the worker by hand")
    assert plan(target).changes == ()
    (target / ".git" / "index").write_bytes(b"not an index")
    with pytest.raises(GenerateError, match=r'git status failed .*rerun "alpha update'):
        plan(target)


def test_an_open_design_language_area_can_be_settled_later(
    tmp_path: Path, git_env: None
):
    dest = place_answers(tmp_path, SCENARIO)
    data = json.loads(dest.read_text())
    language = data.pop("design_language")
    data["areas"]["design_language"] = "open"
    dest.write_text(json.dumps(data))
    install(tmp_path)
    git(tmp_path, "init", "-q", "-b", "main")
    gitops.commit(tmp_path, load_project_principles(tmp_path), [])
    assert not (tmp_path / "docs/alpha/design-language.md").exists()
    assert "design language" not in (tmp_path / "CLAUDE.md").read_text().lower()
    assert kinds(plan(tmp_path)) == {}

    data = answers(tmp_path)
    data["design_language"] = language
    data["areas"]["design_language"] = "done"
    save(tmp_path, data)
    p = plan(tmp_path)
    found = kinds(p)
    assert found["docs/alpha/design-language.md"] == "new"
    assert found["docs/alpha/principles.toml"] == "change"
    assert "- **One design language**: " in text_of(p, "CLAUDE.md")
    assert '"docs/alpha/design-language.md"' in text_of(p, "docs/alpha/principles.toml")


def test_R9_the_base_survives_a_squash(tmp_path: Path, git_env: None):
    """Squashing alpha's commits with a reset or a squash merge makes a new
    commit that git copies no note to; its tree is the noted commit's."""
    target = generated_repo(tmp_path, SCENARIO)
    start = git(target, "rev-parse", "HEAD")
    data = answers(target)
    add_a_risk_path(data)
    save(target, data)
    apply.write(target, plan(target))
    hashes, _ = commit_the_update(target)
    assert len(hashes) == 1
    render = git(target, "rev-parse", "refs/alpha/rendered")
    git(target, "reset", "-q", "--soft", start)
    commit(target, "chore(alpha): Add a risk path")
    head = git(target, "rev-parse", "HEAD")
    assert head not in git(target, "notes", "--ref=alpha-rendered", "list")
    base = find_base(target)
    assert base is not None and base.commit == render
    assert kinds(plan(target)) == {}


def test_R9_the_base_is_found_when_git_shows_signatures(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    show_signatures(target, tmp_path_factory.mktemp("keys"))
    git(target, "commit", "-q", "--allow-empty", "-m", "chore: Sign a commit")
    base = find_base(target)
    assert base is not None and "CLAUDE.md" in base.texts


def test_R9_a_folder_inside_another_repo_has_no_render_base(
    tmp_path: Path, git_env: None
):
    """git reads the notes of the repository a folder sits in, so a new
    project inside another repo would take that repo's render as its base."""
    outer = generated_repo(tmp_path, SCENARIO)
    inner = outer / "inner"
    place_answers(inner, "rust-cli")
    assert find_base(inner) is None
    assert set(kinds(plan(inner)).values()) == {"new"}


def test_R9_a_project_reached_by_another_path_keeps_its_base(
    tmp_path: Path, git_env: None
):
    """git prints the toplevel with symlinks resolved and the disk's own
    case, which differ from the path a user may type."""
    (tmp_path / "Proj").mkdir()
    real = generated_repo(tmp_path / "Proj", SCENARIO)
    link = tmp_path / "link"
    link.symlink_to(real)
    variant = tmp_path / "proj"
    other_paths = [link, variant] if variant.exists() else [link]
    for path in other_paths:
        assert find_base(path) is not None, path
        assert kinds(plan(path)) == {}, path


def test_R9_a_folder_name_ending_in_a_space_keeps_its_base(
    tmp_path: Path, git_env: None
):
    (tmp_path / "Proj ").mkdir()
    target = generated_repo(tmp_path / "Proj ", SCENARIO)
    assert find_base(target) is not None
    assert kinds(plan(target)) == {}


def test_R9_the_base_is_the_render_alpha_last_committed(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    head = git(target, "rev-parse", "HEAD")
    render = git(target, "notes", "--ref=alpha-rendered", "show", head)
    assert git(target, "rev-parse", "refs/alpha/rendered") == render
    rendered = git(target, "show", f"{render}:docs/alpha/principles.toml")
    assert rendered == (target / "docs/alpha/principles.toml").read_text().rstrip("\n")
    assert "sha256:" not in (target / PROJECT_JSON).read_text()
    data = answers(target)
    add_a_risk_path(data)
    save(target, data)
    assert kinds(plan(target)) == {"docs/alpha/principles.toml": "change"}


def test_R9_a_discarded_update_is_planned_again(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    add_a_risk_path(data)
    save(target, data)
    commit(target, "chore: Add a risk path")
    apply.write(target, plan(target))
    git(target, "checkout", "--", "docs/alpha/principles.toml")
    (target / UPDATE_STATE).unlink()
    assert kinds(plan(target)) == {"docs/alpha/principles.toml": "change"}


def test_R11_an_update_says_alpha_commit_makes_its_commit(
    tmp_path: Path, git_env: None
):
    """A run committed update's file by hand; alpha commit then said it made
    0 commits, though recording the render is its job too."""
    target = generated_repo(tmp_path, SCENARIO)
    data = answers(target)
    add_a_risk_path(data)
    save(target, data)
    commit(target, "chore: Add a risk path")
    env = {"ALPHA_SOURCE": str(PLUGIN_ROOT)}
    out = run_cli("update", str(target), env=env)
    assert out.returncode == 0, out.stderr
    assert out.stdout.splitlines()[-1] == (
        f"Next: \"alpha commit {target} --body '<why>'\" commits these files in "
        "one commit and records this render as the base of the next update; "
        "don't commit them by hand."
    )
    commit(target, "docs: Commit the update by hand")
    waiting = run_cli("update", str(target), "--dry-run", env=env)
    assert "records the render even when the files are already committed" in (
        waiting.stderr
    )
    done = run_cli("commit", str(target), "--body", WHY, env=env)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines()[0] == (
        f"Nothing left to commit in {target}: the update's files are already "
        "committed. Recorded this render as the base of the next update."
    )
    assert kinds(plan(target)) == {}


def test_R9_an_update_ignores_a_render_from_another_branch(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    git(target, "switch", "-q", "-c", "other")
    add_worker(target)
    commit(target, "chore: Add a worker")
    apply.write(target, plan(target))
    commit_the_update(target)
    git(target, "switch", "-q", "main")
    assert kinds(plan(target)) == {}


def test_R9_without_a_render_note_differences_become_proposals(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    git(target, "update-ref", "-d", "refs/notes/alpha-rendered")
    claude = target / "CLAUDE.md"
    claude.write_text(claude.read_text() + "Team rule.\n")
    hook = target / ".claude/alpha/hooks/guard_bash.py"
    hook.write_text(hook.read_text() + "# an edit\n")
    commit(target, "docs: Add a team rule")
    found = kinds(plan(target))
    assert found["CLAUDE.md"] == "conflict"
    assert found[".claude/alpha/hooks/guard_bash.py"] == "change"  # alpha's own


def test_R8_a_kit_change_merges_and_replaces_alphas_files(
    tmp_path: Path, git_env: None
):
    target = generated_repo(tmp_path, SCENARIO)
    contributing = target / "CONTRIBUTING.md"
    contributing.write_text(contributing.read_text() + "\nOur own section.\n")
    retired = target / ".claude/alpha/hooks/user_prompt_old.py"
    retired.write_text("# a hook an older kit shipped\n")
    hook = target / ".claude/alpha/hooks/guard_bash.py"
    hook.write_text(hook.read_text() + "# as an older kit wrote it\n")
    commit(target, "docs: Add our section")
    set_kit_version(target, "0.0.1")
    data = answers(target)
    add_a_risk_path(data)
    (target / PROJECT_JSON).write_text(json.dumps(data))
    commit(target, "chore: As an older kit left it")
    installed = read_installed(target)
    assert installed is not None
    p = plan(target)
    assert p.upgraded_from == "0.0.1"
    found = kinds(p)
    assert found[".claude/alpha/hooks/guard_bash.py"] == "change"
    assert found[".claude/alpha/hooks/user_prompt_old.py"] == "deleted"
    apply.write(target, p)
    assert contributing.read_text().endswith("Our own section.\n")
    assert not retired.exists()
    assert read_installed(target) == replace(installed, kit_version=VERSION)


@pytest.mark.parametrize("retired", [RETIRED_SKILL, RETIRED_AGENT])
def test_R8_a_skill_or_agent_the_kit_retires_is_deleted(
    tmp_path: Path, git_env: None, retired: str
):
    target = repo_with_a_retired_copy(tmp_path, SCENARIO, retired)
    mine = target / ".claude/skills/mine/SKILL.md"
    mine.parent.mkdir()
    mine.write_text("---\nname: mine\n---\n\nOur own skill.\n")
    commit(target, "docs: Add our own skill")
    p = plan(target)
    found = kinds(p)
    assert found[retired] == "deleted"
    assert ".claude/skills/mine/SKILL.md" not in found
    apply.write(target, p)
    assert not (target / retired).exists()
    assert mine.is_file()


def test_R8_a_removed_component_under_claude_skills_is_not_retired(
    tmp_path: Path, git_env: None
):
    target = generated_repo(
        tmp_path,
        SCENARIO,
        lambda data: clone_component(data, "api", "tool", ".claude/skills/tool"),
    )
    data = answers(target)
    talk = data["components_talk"]
    remove_component(data, "tool")
    data["components_talk"] = talk
    save(target, data)
    found = kinds(plan(target))
    theirs = {k for p, k in found.items() if p.startswith(".claude/skills/tool/")}
    assert theirs == {"stale"}


def test_R8_without_a_render_base_no_skill_is_retired(tmp_path: Path, git_env: None):
    project = repo_with_a_retired_copy(tmp_path, SCENARIO)
    clone = cloned(tmp_path, project)
    assert RETIRED_SKILL not in kinds(plan(clone))


def test_R8_a_changed_answer_merges_and_keeps_an_edit(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    claude = target / "CLAUDE.md"
    claude.write_text(claude.read_text() + "Team rule.\n")
    commit(target, "docs: Add a team rule")
    data = answers(target)
    data["git"]["scopes"].append("deps")
    save(target, data)
    apply.write(target, plan(target))
    commit_the_update(target)
    assert claude.read_text().endswith("Team rule.\n")
    assert "deps" in claude.read_text()
    assert describe(plan(target), target) == "alpha update: nothing to change"


def test_R8_a_new_component_merges_and_keeps_an_edit(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    claude = target / "CLAUDE.md"
    claude.write_text(claude.read_text() + "Team rule.\n")
    commit(target, "docs: Add a team rule")
    add_worker(target)
    p = plan(target)
    assert p.new_components == ("worker",)
    apply.write(target, p)
    commit_the_update(target)
    assert (target / "worker/pyproject.toml").is_file()
    assert claude.read_text().endswith("Team rule.\n")
    assert describe(plan(target), target) == "alpha update: nothing to change"


def test_R12_an_added_component_with_its_manifest_is_new(tmp_path: Path, git_env: None):
    target = generated_repo(tmp_path, SCENARIO)
    (target / "worker").mkdir()
    (target / "worker/pyproject.toml").write_bytes(
        (target / "api/pyproject.toml").read_bytes()
    )
    commit(target, "feat(worker): Add the worker package")
    add_worker(target)
    assert find_base(target) is not None
    assert plan(target).new_components == ("worker",)


def cloned(tmp_path: Path, project: Path) -> Path:
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(project), str(clone))
    assert find_base(clone) is None
    return clone


def test_R10_fresh_clone_update_changes_nothing(tmp_path: Path, git_env: None):
    clone = cloned(tmp_path, generated_repo(tmp_path / "project", SCENARIO))
    p = plan(clone)
    assert p.changes == ()
    assert p.new_components == ()
    done = run_cli("update", str(clone), "--dry-run")
    assert done.stdout == "alpha update: nothing to change\n", done.stderr


def test_R10_a_clone_names_only_the_component_it_adds(tmp_path: Path, git_env: None):
    clone = cloned(tmp_path, generated_repo(tmp_path / "project", SCENARIO))
    add_worker(clone)
    assert not (clone / "worker").exists()
    assert plan(clone).new_components == ("worker",)


def test_R10_a_clone_keeps_an_edited_file(tmp_path: Path, git_env: None):
    project = generated_repo(tmp_path / "project", SCENARIO)
    claude = project / "CLAUDE.md"
    claude.write_text(claude.read_text() + "Team rule.\n")
    commit(project, "docs: Add a team rule")
    clone = cloned(tmp_path, project)
    edited = (clone / "CLAUDE.md").read_bytes()
    assert kinds(plan(clone)) == {"CLAUDE.md": "conflict"}
    done = run_cli("update", str(clone))
    assert done.returncode == 0, done.stderr
    assert (clone / "CLAUDE.md").read_bytes() == edited
    assert (clone / PROPOSALS / "CLAUDE.md").is_file()


OWN_PRINCIPLES = """
[[principles]]
id = "fixed-crate-graph"
title = "Fixed crate graph"
components = ["model", "extract"]

[[principles]]
id = "no-bloat"
title = "No bloat"

[[principles]]
id = "vm-sandbox"
title = "The VM runs sandboxed"
components = ["vm"]
"""


def installed_rust_workspace(target: Path, mappings: list[dict[str, Any]]) -> None:
    """An installed workspace of model and extract with these docs-map rows."""
    place_rust_workspace(target)
    answers_file = target / PROJECT_JSON
    data = json.loads(answers_file.read_text())
    data["documentation"]["mappings"] = mappings
    answers_file.write_text(json.dumps(data))
    install(target)
    commit_the_install(target)


def dry_run_adding_vm(target: Path) -> list[str]:
    data = answers(target)
    clone_component(data, "model", "vm", "vm")
    save(target, data)
    out = run_cli(
        "update", str(target), "--dry-run", env={"ALPHA_SOURCE": str(PLUGIN_ROOT)}
    )
    assert out.returncode == 0, out.stderr
    return out.stdout.splitlines()


def notes_about(lines: list[str], words: str) -> list[str]:
    return [line.strip() for line in lines if words in line]


def test_R12_a_new_component_names_the_project_principles_it_misses(
    tmp_path: Path, git_env: None
):
    installed_rust_workspace(tmp_path, [])
    principles = tmp_path / "docs/alpha/principles.toml"
    principles.write_text(principles.read_text() + OWN_PRINCIPLES)
    commit(tmp_path, "docs: Add the project's own principles")
    lines = dry_run_adding_vm(tmp_path)
    assert notes_about(lines, "principles alpha doesn't write") == [
        "vm isn't in the components of these principles alpha doesn't write: "
        "fixed-crate-graph. Add it in docs/alpha/principles.toml to each that "
        "applies to it."
    ]


def test_R12_an_unreadable_principles_file_is_named_not_fatal(
    tmp_path: Path, git_env: None
):
    installed_rust_workspace(tmp_path, [])
    (tmp_path / "docs/alpha/principles.toml").write_text("[[principles]\n")
    git(tmp_path, "commit", "-qam", "docs: Break the principles", "--no-verify")
    lines = dry_run_adding_vm(tmp_path)
    [note] = notes_about(lines, "can't name the principles")
    assert note.startswith("docs/alpha/principles.toml isn't valid TOML (")
    assert note.endswith(
        f"), so alpha can't name the principles vm may need. {RESTORE_PRINCIPLES} "
        "Then run alpha update --dry-run again."
    )


def test_R12_a_new_component_gets_its_docs_map_rows_proposed(
    tmp_path: Path, git_env: None
):
    installed_rust_workspace(
        tmp_path,
        [
            {"paths": ["model/Cargo.toml"], "docs": ["docs/guidelines/model.md"]},
            {
                "paths": ["model/Cargo.toml", "extract/Cargo.toml"],
                "docs": ["docs/guidelines/model.md"],
            },
        ],
    )
    head = git(tmp_path, "rev-parse", "HEAD")
    assert notes_about(dry_run_adding_vm(tmp_path), "Docs map for") == [
        "Docs map for vm, once docs/guidelines/vm.md exist: "
        "vm/Cargo.toml → docs/guidelines/vm.md"
    ]
    git(tmp_path, "checkout", "-q", head, "--", PROJECT_JSON)
    (tmp_path / "docs/guidelines").mkdir(parents=True)
    (tmp_path / "docs/guidelines/vm.md").write_text("# vm\n")
    commit(tmp_path, "docs: Add the vm guidelines")
    assert notes_about(dry_run_adding_vm(tmp_path), "Docs map for") == [
        "Docs map for vm: vm/Cargo.toml → docs/guidelines/vm.md"
    ]


def test_R12_only_per_component_rows_are_proposed():
    mappings = [
        DocMapping(("model/src/record/**",), ("docs/guidelines/model.md",)),
        DocMapping(("model/src/record/**",), ("docs/record.md",)),
        DocMapping(("model/Cargo.toml",), ("docs/specification.md",)),
        DocMapping(("model/Cargo.toml", "extract/Cargo.toml"), ("docs/model/api.md",)),
        DocMapping(("model/build.rs",), ("docs/model/build.md", "docs/build.md")),
        DocMapping(("model/Cargo.toml",), ("docs/guidelines/model.md",)),
        DocMapping(("extract/Cargo.toml",), ("docs/guidelines/extract.md",)),
        DocMapping(("vm/Cargo.toml",), ("docs/guidelines/vm.md",)),
        DocMapping(("core/model/x.rs",), ("docs/model.md",)),
    ]
    folders = {"model": "model", "extract": "extract", "core": "core"}
    assert apply.docs_rows(mappings, folders, {"vm": "crates/vm"}) == [
        ("vm", ["crates/vm/src/record/**"], ["docs/guidelines/vm.md"]),
        ("vm", ["crates/vm/build.rs"], ["docs/vm/build.md", "docs/build.md"]),
        ("vm", ["crates/vm/Cargo.toml"], ["docs/guidelines/vm.md"]),
    ]
    assert apply.docs_rows(mappings, folders, {"vm": "vm"}) == [
        ("vm", ["vm/src/record/**"], ["docs/guidelines/vm.md"]),
        ("vm", ["vm/build.rs"], ["docs/vm/build.md", "docs/build.md"]),
    ]
    same_paths = [
        DocMapping(("model/Cargo.toml",), ("docs/guidelines/model.md",)),
        DocMapping(("model/Cargo.toml",), ("docs/model/deps.md",)),
        DocMapping(("vm/Cargo.toml", "model/Cargo.toml"), ("docs/specification.md",)),
    ]
    assert apply.docs_rows(same_paths, folders, {"vm": "vm"}) == [
        ("vm", ["vm/Cargo.toml"], ["docs/guidelines/vm.md"]),
        ("vm", ["vm/Cargo.toml"], ["docs/vm/deps.md"]),
    ]
    one_saved = [
        *same_paths,
        DocMapping(("vm/Cargo.toml",), ("docs/guidelines/vm.md",)),
    ]
    assert apply.docs_rows(one_saved, folders, {"vm": "vm"}) == [
        ("vm", ["vm/Cargo.toml"], ["docs/vm/deps.md"]),
    ]


def test_R7_settling_areas_writes_their_docs(tmp_path: Path, git_env: None):
    full = json.loads((SCENARIOS / f"{SCENARIO}.json").read_text())

    def open_two(data: dict[str, Any]) -> None:
        for area in ("ui", "performance"):
            data["areas"][area] = "open"
            del data[area]

    target = generated_repo(tmp_path, SCENARIO, open_two)
    spec = target / "docs/alpha/specification.md"
    assert "`/alpha:update UI`" in spec.read_text()
    data = answers(target)
    for area in ("ui", "performance"):
        data["areas"][area] = "done"
        data[area] = full[area]
    save(target, data)
    apply.write(target, plan(target))
    text = spec.read_text()
    assert "## UI" in text and "## Performance" in text
    assert "`/alpha:update UI`" not in text
    assert "`/alpha:update performance`" not in text
    active = {
        p["id"]: p.get("active", True)
        for p in load_project_principles(target)["principles"]
    }
    assert active["visual-system"] and active["perf-budgets"]


def test_R9_the_base_survives_a_rebase(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch
):
    """CONTRIBUTING.md asks for a rebase before each pull request; the render
    note must move with alpha's commit."""
    target = generated_repo(tmp_path, SCENARIO)
    git(target, "switch", "-q", "-c", "work")
    (target / "notes.md").write_text("x\n")
    git(target, "add", "notes.md")
    git(target, "commit", "-q", "-m", "docs: Add notes")
    before = git(target, "rev-parse", "HEAD~1")
    # Within the same second as the commits, a rebase rewrites them to the
    # same hashes.
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2001-01-01T00:00:00Z")
    git(target, "rebase", "-q", "--root", "--force-rebase")
    assert git(target, "rev-parse", "HEAD~1") != before  # alpha's commit, rewritten
    base = find_base(target)
    assert base is not None and "CLAUDE.md" in base.texts


def test_R32_the_install_record_lists_the_components_generated_files(
    tmp_path: Path, git_env: None
):
    """Paths only, so the duplication check can tell alpha's copies of one file
    from the user's. A project from before the list gets it with its next
    update, the one that brings the check that reads it."""
    target = generated_repo(tmp_path, SCENARIO)
    path = target / INSTALLED_JSON
    record = json.loads(path.read_text())
    generated = record.pop("generated")
    assert {"api/tests/test_setup.py", "web/.dependency-cruiser.cjs"} <= set(generated)
    assert all((target / file).is_file() for file in generated)
    assert not {"README.md", "mise.toml"} & set(generated)
    path.write_text(json.dumps(record))
    check = target / ".claude/alpha/checks/diff_checks.py"
    check.write_text("# as an older kit wrote it\n")
    commit(target, "chore: As an older kit left it")
    apply.write(target, plan(target))
    assert json.loads(path.read_text())["generated"] == generated
