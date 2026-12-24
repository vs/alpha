from collections.abc import Mapping, Sequence
from dataclasses import asdict
from typing import Any

from alpha.answers import (
    DEPENDENCY_LOG,
    DESIGN_LANGUAGE_DOC,
    Answers,
    AnswersError,
    Component,
    Documentation,
    Override,
    workspace_members,
)
from alpha.areas import INSTALL_AREAS
from alpha.baseline import BASELINE_GLOB, ratchet_command
from alpha.core_areas import has_contracts
from alpha.recipes import Recipe, RecipeBook
from alpha.registry import Registry, default_registry
from alpha.render.component_edges import unlisted_calls
from alpha.repo_checks import (
    DEAD_CODE,
    PALETTE,
    Check,
    has_python,
    principles_entries,
    repo_checks,
)
from alpha.toml_write import dumps
from alpha.validate import fail, prefixed

_COMPONENT_FACTS = (
    "has_ui",
    "deployed",
    "network_calls",
    "persisted_data",
    "ml",
    "nontrivial_logic",
    "budgets_set",
)
_PROJECT_ONLY = (
    "multi_component",
    "communicating_components",
    "domain_jargon",
    "exhaustive_testing",
    "design_language",
)
VISUAL_KINDS = ("sources", "carriers", "opaque", "exclude", "palette_files")

_HEADER = """\
# This project's principles and the settings its hooks read.
"""


def _budgets(a: Answers) -> dict[str, list[str]]:
    plans = a.performance.components if a.performance else ()
    return {
        p.name: [f"{b.metric}: {b.limit} ({b.measured_by})" for b in p.budgets]
        for p in plans
        if p.budgets
    }


def component_facts(c: Component, a: Answers) -> dict[str, bool]:
    t = c.traits
    return {
        "has_ui": c.has_ui,
        "deployed": t.deployed,
        "network_calls": t.network_calls,
        "persisted_data": t.persisted_data,
        "ml": t.ml,
        "nontrivial_logic": t.nontrivial_logic,
        "budgets_set": c.name in _budgets(a),
    }


def compute_facts(a: Answers, defaults: dict[str, Any]) -> dict[str, bool]:
    per = [component_facts(c, a) for c in a.components]
    multi = len(a.components) > 1
    facts = {key: any(f[key] for f in per) for key in _COMPONENT_FACTS}
    facts["multi_component"] = multi
    facts["communicating_components"] = has_contracts(a.architecture, a.components_talk)
    facts["domain_jargon"] = a.requirements.domain_jargon if a.requirements else False
    facts["exhaustive_testing"] = exhaustive_testing(a, defaults)
    facts["design_language"] = bool(a.design_language and a.design_language.defined)
    return facts


def _waits_for_area(principle: dict[str, Any], a: Answers) -> bool:
    """Whether the principle is off because the area that holds its
    parameters is still open."""
    area = principle.get("settled_by")
    return area is not None and a.areas[area] == "open"


def _dedupe(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _applicable(applies: list[str], a: Answers, project: dict[str, bool]) -> list[str]:
    names: list[str] = []
    for c in a.components:
        facts = component_facts(c, a)
        for cond in applies:
            if cond == "always" or (
                project[cond] if cond in _PROJECT_ONLY else facts.get(cond, False)
            ):
                names.append(c.name)
                break
    return names


def _docs_map(documentation: Documentation) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for m in documentation.mappings:
        for glob in m.paths:
            out[glob] = _dedupe([*out.get(glob, []), *m.docs])
    return out


def exhaustive_testing(a: Answers, defaults: dict[str, Any]) -> bool:
    """The answer when the interview set one, else the kit's default."""
    if a.testing is not None and a.testing.exhaustive is not None:
        return a.testing.exhaustive
    return defaults.get("testing", {}).get("exhaustive") is True


def diff_coverage(a: Answers, defaults: dict[str, Any]) -> int:
    """Every changed line under exhaustive testing; otherwise the answer when
    the interview set one, else the kit's default."""
    answer = a.testing.diff_coverage if a.testing is not None else None
    if exhaustive_testing(a, defaults):
        if answer not in (None, 100):
            raise fail(
                "testing.diff_coverage",
                f"is {answer} but exhaustive testing covers every line a pull "
                "request changes",
                'Leave diff_coverage out, or set "exhaustive": false in testing',
            )
        return 100
    if answer is not None:
        return answer
    try:
        value = defaults["testing"]["diff_coverage"]
    except KeyError:
        raise AnswersError(
            "defaults: [testing] diff_coverage is missing (the defaults checkout "
            "is older than this kit). Add 'diff_coverage = 80' under [testing] in "
            "defaults/defaults.toml, or update the checkout."
        ) from None
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100:
        raise AnswersError(
            f"defaults: [testing] diff_coverage is {value!r}, not a whole "
            "percentage from 0 to 100. Fix it in defaults/defaults.toml, e.g. "
            "'diff_coverage = 80'."
        )
    return value


# Migration tools whose migrations are SQL files: squawk lints only added
# `.sql` files, so a tool that writes Python (Alembic, Django) gets no squawk
# check. A tool counts when its name, lowercased, contains one of these.
SQL_MIGRATION_TOOLS = (
    "sql",
    "flyway",
    "dbmate",
    "goose",
    "golang-migrate",
    "migrate",
    "atlas",
    "prisma",
    "sqitch",
)


def writes_sql(migration_tool: str) -> bool:
    """Whether the migration tool's migrations are SQL files squawk can lint."""
    tool = migration_tool.lower()
    return any(name in tool for name in SQL_MIGRATION_TOOLS)


def _tokens(a: Answers) -> dict[str, str]:
    """Each UI component's design tokens path."""
    return {u.name: u.tokens for u in a.ui.components} if a.ui else {}


def _data(a: Answers) -> dict[str, list[str]]:
    data = a.data.components if a.data else ()
    return {
        "migration_paths": _dedupe([g for d in data for g in d.migrations]),
        "squawk_paths": _dedupe(
            [
                g
                for d in data
                if "postgres" in d.storage.lower() and writes_sql(d.migration_tool)
                for g in d.migrations
            ]
        ),
    }


def _review(
    defaults: dict[str, Any], a: Answers, migration_paths: list[str]
) -> dict[str, Any]:
    assert a.agent_workflow is not None
    defined_language = a.design_language is not None and a.design_language.defined
    review = dict(defaults["review"])
    if a.performance is not None and a.performance.expected_load:
        review["expected_load"] = a.performance.expected_load
    review["risk_paths"] = _dedupe(
        [
            *defaults["review"]["risk_paths"],
            *a.agent_workflow.extra_risk_paths,
            *(a.architecture.contracts.paths if a.architecture else ()),
            *migration_paths,
            *(p for t in _tokens(a).values() for p in (t, f"{t}/**")),
            *([DESIGN_LANGUAGE_DOC] if defined_language else []),
        ]
    )
    return review


def _component(c: Component, recipe: Recipe, member: bool) -> dict[str, Any]:
    """`member`: whether it shares its stack's workspace."""
    # A workspace's lockfile and its own manifest are at the repository
    # root, shared by every member.
    lockfiles = [prefixed("." if member else c.path, x) for x in recipe.lockfiles]
    manifests = [prefixed(c.path, m) for m in recipe.manifests]
    rules = {r.id: r.rule for r in recipe.rules}
    commands = dict(recipe.commands)
    shared: list[str] = []
    if member:
        assert recipe.workspace is not None  # workspace_members checked it
        manifests += recipe.manifests
        rules.update({r.id: r.rule for r in recipe.workspace.rules})
        commands.update(recipe.workspace.commands)
        shared = sorted(recipe.workspace.root_templates)
    return {
        "name": c.name,
        "path": c.path,
        "kind": c.kind,
        "stack": c.stack,
        "manifests": manifests,
        "lockfiles": lockfiles,
        "source_globs": [prefixed(c.path, g) for g in recipe.source_globs],
        "test_globs": [prefixed(c.path, g) for g in recipe.test_globs],
        "exclude_globs": [prefixed(c.path, g) for g in recipe.exclude_globs],
        "commands": {**commands, "run": c.run or commands["run"]},
        **({"complexity": asdict(recipe.complexity)} if recipe.complexity else {}),
        "rules": [
            {"id": f"{c.stack}:{rule_id}", "rule": rule}
            for rule_id, rule in rules.items()
        ],
        # The files at the repository root that alpha writes for the
        # workspace this component is a member of.
        **({"workspace": shared} if member else {}),
    }


def _principle(
    p: dict[str, Any], a: Answers, project: dict[str, bool]
) -> dict[str, Any]:
    names = [] if _waits_for_area(p, a) else _applicable(list(p["applies"]), a, project)
    return {
        "id": p["id"],
        "title": p["title"],
        "statement": p["statement"],
        "checked_by": list(p["checked_by"]),
        "active": bool(names),
        "components": names,
        "override": "",
        "params": dict(p.get("params", {})),
        "component_params": {},
    }


def _visuals(defaults: dict[str, Any], a: Answers) -> dict[str, Any]:
    """What the palette check reads; empty without a defined design language."""
    language = a.design_language
    if language is None or not language.defined:
        return {}
    ids = {p["id"] for p in defaults["principles"]}
    listed = defaults.get("design_language", {}).get("visuals")
    if "design-language" not in ids or listed is None:
        raise AnswersError(
            "defaults: the design-language principle or its "
            "[design_language.visuals] list is missing (the defaults checkout "
            "is older than this kit). Update the checkout, or unset "
            "ALPHA_SOURCE to use the installed kit's defaults."
        )
    visuals = {
        "palette_check": language.palette_check,
        "palette": [c.value for c in language.colors],
        **{kind: list(listed[kind]) for kind in VISUAL_KINDS},
    }
    visuals["exclude"] = _dedupe([*visuals["exclude"], *language.third_party])
    return visuals


def _component_params(a: Answers) -> dict[str, dict[str, dict[str, Any]]]:
    """By principle, the parameters each component's answers give it."""
    checked = a.accessibility.components if a.accessibility else ()
    params: dict[str, dict[str, dict[str, Any]]] = {
        "perf-budgets": {name: {"budgets": b} for name, b in _budgets(a).items()},
        "visual-system": {name: {"tokens": t} for name, t in _tokens(a).items()},
        "accessibility": {c.name: {"checks": c.checks} for c in checked},
    }
    if a.data is not None and a.data.ml is not None:
        ml = {
            "data_versioning": a.data.ml.versioning,
            "seeds": a.data.ml.seeds,
            "tracking": a.data.ml.tracking,
        }
        params["reproducible"] = {c.name: dict(ml) for c in a.components if c.traits.ml}
    return params


def _override(p: dict[str, Any], o: Override, component: str | None) -> None:
    """Apply an override to its principle, for one component or, with None,
    for the project."""
    if o.change in ("tighten", "loosen"):
        if component is None:
            p["params"].update(o.params)
        elif o.params:
            p["component_params"].setdefault(component, {}).update(o.params)
    elif component is not None:
        p["components"] = [n for n in p["components"] if n != component]
        if not p["components"]:
            p["active"] = False
    else:
        p["active"] = False
    said = f"{o.change} ({o.scope})" + (f": {o.reason}" if o.reason else "")
    p["override"] = "; ".join(filter(None, [p["override"], said]))


def _apply_overrides(by_id: dict[str, dict[str, Any]], a: Answers) -> None:
    present = {c.name for c in a.components}
    for i, o in enumerate(a.overrides):
        if o.principle not in by_id:
            raise AnswersError(
                f"overrides[{i}].principle: unknown principle '{o.principle}'. "
                f"Known ids: {', '.join(sorted(by_id))}."
            )
        component = o.scope.removeprefix("component:") if o.scope != "project" else None
        if component is None or component in present:
            _override(by_id[o.principle], o, component)


def _git(defaults: dict[str, Any], a: Answers) -> dict[str, Any]:
    assert a.git is not None
    git: dict[str, Any] = {
        "convention": a.git.convention,
        "types": list(defaults["git"]["types"]),
        "scopes": list(a.git.scopes),
        "branching": a.git.branching,
    }
    if a.git_hooks == "chain":  # the repo's hook manager calls alpha's check
        git["hooks"] = "chain"
        if a.hook_files:
            git["hook_files"] = list(a.hook_files)
    return git


def _dependency_folders(a: Answers, book: RecipeBook) -> dict[str, str]:
    """Every stack's, the project's or not: a removed component's folders
    stay on disk after its stack leaves the project."""
    stacks = dict.fromkeys([*book.kit_stacks(), *(c.stack for c in a.components)])
    return {
        name: marker
        for stack in stacks
        for name, marker in book.get(stack).dependency_folders.items()
    }


def _add_edge_checks(
    components: list[dict[str, Any]],
    unlisted: Mapping[str, Sequence[str]],
    book: RecipeBook,
) -> None:
    """Check in its commands that a component imports no sibling in `unlisted`."""
    for c in components:
        edges = book.get(c["stack"]).component_edges
        if c["name"] in unlisted and edges is not None:
            c["commands"] = edges.added_to(c["commands"], c, unlisted[c["name"]])


def build_principles(
    defaults: dict[str, Any],
    a: Answers,
    kit_version: str,
    *,
    registry: Registry | None = None,
) -> dict[str, Any]:
    missing = [
        area for area in INSTALL_AREAS if area != "components" and not getattr(a, area)
    ]
    if missing:
        raise AnswersError(
            f"Answers are incomplete: {', '.join(missing)} must be done. Finish "
            "the interview areas, then retry."
        )
    assert a.documentation and a.identity and a.security
    data = _data(a)
    book = a.book()
    members = workspace_members(a, defaults)
    components = [
        _component(c, book.get(c.stack), c.name in members) for c in a.components
    ]
    project = compute_facts(a, defaults)
    principles = [_principle(p, a, project) for p in defaults["principles"]]
    by_id = {p["id"]: p for p in principles}
    if a.accessibility is not None and a.accessibility.level:
        by_id["accessibility"]["params"]["level"] = a.accessibility.level
    visuals = _visuals(defaults, a)
    if visuals:
        by_id["design-language"]["params"]["language"] = DESIGN_LANGUAGE_DOC
        if visuals["palette_check"] == "enforce":
            by_id["design-language"]["checked_by"].append(f"ci:{PALETTE}")
    if has_python(components):
        by_id["no-dead-code"]["checked_by"].append(f"ci:{DEAD_CODE}")
    for principle, params in _component_params(a).items():
        by_id[principle]["component_params"].update(params)
    _apply_overrides(by_id, a)

    lockfiles = [lock for c in components for lock in c["lockfiles"]]
    extra = a.security.extra_protected
    out: dict[str, Any] = {
        "schema": 1,
        "kit_version": kit_version,
        "project": {"name": a.identity.name, "slug": a.identity.slug},
        "review": _review(defaults, a, data["migration_paths"]),
        "protected": {
            "paths": _dedupe([*defaults["protected"]["paths"], *lockfiles, *extra]),
            "extra": list(extra),
        },
        "git": _git(defaults, a),
        "docs_map": _docs_map(a.documentation),
        "dependency_log": a.documentation.existing.get("dependencies", DEPENDENCY_LOG),
        "data": data,
        "testing": {
            "diff_coverage": diff_coverage(a, defaults),
            **({"exhaustive": True} if project["exhaustive_testing"] else {}),
        },
        "components": components,
        "dependency_folders": _dependency_folders(a, book),
        "not_code": list(a.not_code),
        "principles": principles,
    }
    if visuals:
        out["visuals"] = visuals
    checks = repo_checks(a, out, registry or default_registry())
    out["repo_checks"] = principles_entries(checks)
    if a.baselines:
        out["baselines"] = _baselines(a, out, book, checks)
    # After the ratchet, which reads the recipe's own findings only.
    _add_edge_checks(components, unlisted_calls(a, defaults), book)
    return out


def _baselines(
    a: Answers,
    out: dict[str, Any],
    book: RecipeBook,
    checks: list[Check],
) -> list[dict[str, Any]]:
    """The [[baselines]] entries the ratchet reads, with each baselined check's
    commands pointed at it."""
    out["protected"]["paths"] = _dedupe([*out["protected"]["paths"], BASELINE_GLOB])
    out["review"]["risk_paths"] = _dedupe([*out["review"]["risk_paths"], BASELINE_GLOB])
    by_name = {c["name"]: c for c in out["components"]}
    stacks = {c.name: c.stack for c in a.components}
    repo = {c.id: c for c in checks}
    entries: list[dict[str, Any]] = []
    for i, check in enumerate(a.baselines):
        where = f"adoption.baselines[{i}]"
        step, _, name = check.partition(":")
        if name:
            comp = by_name[name]
            baseline = book.get(stacks[name]).baselines[step]
            commands = comp["commands"]
            commands[step] = ratchet_command(check, comp["path"])
            if step == "lint" and commands.get("lint_file"):
                commands["lint_file"] = (
                    ratchet_command(check, comp["path"]) + " --file {file}"
                )
            entry = {"id": check, "dir": comp["path"], **baseline.to_data()}
            coverage = book.get(stacks[name]).coverage
            if step == "test" and coverage:
                # CI runs the tests with coverage on a pull request instead.
                entry["coverage_command"] = coverage
            entries.append(entry)
            continue
        found = repo.get(check)
        if found is None:
            raise AnswersError(
                f"{where}: the project has no {check} check (its answers don't "
                "switch it on). Remove it.",
                where,
            )
        if found.reader is None:
            raise AnswersError(
                f"{where}: the registry doesn't say how {check}'s findings read "
                "(no pin.baseline), so it can't be baselined. Remove it.",
                where,
            )
        entries.append({"id": check, "dir": ".", **found.reader.to_data()})
    return entries


_READ_AS_DEFAULT: dict[str, Any] = {
    "active": True,
    "override": "",
    "params": {},
    "component_params": {},
}


def _lean(p: dict[str, Any]) -> dict[str, Any]:
    """The principle without what its readers assume; an inactive one keeps its
    stub, since a missing principle counts as active."""
    if p.get("active", True):
        return {
            key: value
            for key, value in p.items()
            if key not in _READ_AS_DEFAULT or value != _READ_AS_DEFAULT[key]
        }
    said = {"override": p["override"]} if p.get("override") else {}
    return {"id": p["id"], "active": False, **said}


def render_principles(data: dict[str, Any]) -> str:
    if "principles" in data:
        data = {**data, "principles": [_lean(p) for p in data["principles"]]}
    return _HEADER + "\n" + dumps(data)
