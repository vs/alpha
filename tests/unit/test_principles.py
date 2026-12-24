import copy
import json
import re
import tomllib
from dataclasses import replace
from itertools import product
from pathlib import Path
from typing import Any

import _common
import pytest
from helpers import (
    SCENARIOS,
    clone_component,
    prove,
    shell_recipe,
    single_component,
)

from alpha.answers import Answers, AnswersError, load_answers
from alpha.cli import PLUGIN_ROOT
from alpha.defaults import Source, load_defaults
from alpha.principles import (
    build_principles,
    compute_facts,
    render_principles,
)

FIXTURE = Path(__file__).parents[1] / "fixtures" / "answers/valid/project.json"
D = load_defaults(Source(PLUGIN_ROOT, True))
A = load_answers(FIXTURE)


def variant(tmp_path: Path, mutate: Any) -> Answers:
    data = copy.deepcopy(json.loads(FIXTURE.read_text()))
    mutate(data)
    path = tmp_path / ".claude" / "alpha" / "project.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data))
    return load_answers(path)


def principle(out: dict[str, Any], pid: str) -> dict[str, Any]:
    return next(p for p in out["principles"] if p["id"] == pid)


def cli_only(data: dict[str, Any]) -> None:
    traits = dict.fromkeys(
        [
            "has_ui",
            "deployed",
            "network_calls",
            "persisted_data",
            "ml",
            "nontrivial_logic",
        ],
        False,
    )
    tool = {"name": "tool", "path": ".", "kind": "cli", "stack": "python"}
    single_component(data, {**tool, "traits": traits})
    data["git"]["scopes"] = ["tool"]
    data["overrides"] = []


def test_cli_only_project_has_no_visual_system(tmp_path: Path):
    out = build_principles(D, variant(tmp_path, cli_only), "0.1.0")
    assert principle(out, "visual-system")["active"] is False
    assert principle(out, "contracts")["active"] is False
    assert out["components"][0]["source_globs"] == ["**/*.py"]
    assert "**/.*/**" in out["components"][0]["exclude_globs"]
    assert "uv.lock" in out["protected"]["paths"]


def test_two_talking_components_enable_contracts():
    p = principle(build_principles(D, A, "0.1.0"), "contracts")
    assert p["active"] is True
    assert p["components"] == ["api", "web"]


def test_component_scoped_condition(tmp_path: Path):
    def mutate(data: dict[str, Any]) -> None:
        data["components"][1]["traits"]["network_calls"] = False
        data["overrides"] = []

    out = build_principles(D, variant(tmp_path, mutate), "0.1.0")
    assert principle(out, "timeouts")["components"] == ["api"]


def test_drop_for_one_component(tmp_path: Path):
    def mutate(data: dict[str, Any]) -> None:
        data["overrides"][0]["change"] = "drop"

    a = variant(tmp_path, mutate)
    p = principle(build_principles(D, a, "0.1.0"), "observability")
    assert p["components"] == ["web"]
    assert p["active"] is True
    reason = json.loads(FIXTURE.read_text())["overrides"][0]["reason"]
    assert p["override"] == f"drop (component:api): {reason}"


def test_drop_last_component_or_project_deactivates(tmp_path: Path):
    def mutate(data: dict[str, Any]) -> None:
        data["overrides"] = [
            {
                "principle": "safe-migrations",
                "scope": "component:api",
                "change": "drop",
                "params": {},
                "reason": "x",
            },
            {
                "principle": "accessibility",
                "scope": "project",
                "change": "drop",
                "params": {},
                "reason": "x",
            },
        ]

    out = build_principles(D, variant(tmp_path, mutate), "0.1.0")
    assert principle(out, "safe-migrations")["active"] is False
    assert principle(out, "accessibility")["active"] is False


def test_tighten_merges_params(tmp_path: Path):
    def mutate(data: dict[str, Any]) -> None:
        data["overrides"] = [
            {
                "principle": "timeouts",
                "scope": "project",
                "change": "tighten",
                "params": {"seconds": 5},
                "reason": "x",
            }
        ]

    p = principle(build_principles(D, variant(tmp_path, mutate), "0.1.0"), "timeouts")
    assert p["params"] == {"seconds": 5}
    assert p["active"] is True


def test_component_tighten_keeps_project_params(tmp_path: Path):
    def mutate(data: dict[str, Any]) -> None:
        data["overrides"] = [
            {
                "principle": "timeouts",
                "scope": "component:api",
                "change": "tighten",
                "params": {"seconds": 5},
                "reason": "",
            },
            {
                "principle": "timeouts",
                "scope": "component:web",
                "change": "loosen",
                "params": {"seconds": 30},
                "reason": "x",
            },
        ]

    out = build_principles(D, variant(tmp_path, mutate), "0.1.0")
    p = principle(out, "timeouts")
    assert p["params"] == {}
    assert p["component_params"] == {"api": {"seconds": 5}, "web": {"seconds": 30}}
    assert p["components"] == ["api", "web"]
    reread = principle(tomllib.loads(render_principles(out)), "timeouts")
    assert reread["component_params"] == p["component_params"]


def test_project_tighten_leaves_component_params_empty(tmp_path: Path):
    def mutate(data: dict[str, Any]) -> None:
        data["overrides"] = [
            {
                "principle": "timeouts",
                "scope": "project",
                "change": "tighten",
                "params": {"seconds": 5},
                "reason": "x",
            }
        ]

    p = principle(build_principles(D, variant(tmp_path, mutate), "0.1.0"), "timeouts")
    assert p["component_params"] == {}


def test_component_tighten_without_params_adds_no_table():
    p = principle(build_principles(D, A, "0.1.0"), "observability")
    assert p["component_params"] == {}


def test_unknown_override_principle(tmp_path: Path):
    def mutate(data: dict[str, Any]) -> None:
        data["overrides"][0]["principle"] = "nope"

    with pytest.raises(
        AnswersError,
        match=r"overrides\[0\]\.principle: unknown principle 'nope'. Known ids: ",
    ):
        build_principles(D, variant(tmp_path, mutate), "0.1.0")


def test_lockfiles_become_protected():
    paths = build_principles(D, A, "0.1.0")["protected"]["paths"]
    assert "api/uv.lock" in paths
    assert "web/pnpm-lock.yaml" in paths
    assert "**/.env" in paths


def test_review_settings_come_from_answers(tmp_path: Path):
    def mutate(data: dict[str, Any]) -> None:
        data["agent_workflow"].update(
            extra_risk_paths=["infra/**", "docs/alpha/principles.toml"],
        )

    review = build_principles(D, variant(tmp_path, mutate), "0.1.0")["review"]
    assert "mode" not in review and "max_lines" not in review
    assert review["risk_paths"].count("docs/alpha/principles.toml") == 1
    assert review["risk_paths"][-6:] == [
        "infra/**",
        "api/openapi.yaml",
        "api/migrations/versions/**",
        "web/src/styles/tokens.css",
        "web/src/styles/tokens.css/**",
        "docs/alpha/design-language.md",
    ]


def test_facts():
    facts = compute_facts(A, D)
    assert facts["has_ui"] and facts["communicating_components"]
    assert facts["budgets_set"] and not facts["ml"]


@pytest.mark.parametrize(
    ("web_calls", "contract", "open_area", "expected"),
    [
        ([], "none", False, False),
        ([], "openapi", False, True),
        (["api"], "openapi", False, True),
        ([], "none", True, True),
    ],
)
def test_R31_same_stack_calls_leave_the_contracts_principle_off(
    tmp_path: Path,
    web_calls: list[str],
    contract: str,
    open_area: bool,
    expected: bool,
):
    def mutate(data: dict[str, Any]) -> None:
        clone_component(data, "api", "core", "core")
        calls = {"api": ["core"], "web": web_calls}
        for entry in data["architecture"]["components"]:
            entry["calls"] = calls.get(entry["name"], [])
        paths = [] if contract == "none" else ["api/openapi.yaml"]
        data["architecture"]["contracts"] = {"format": contract, "paths": paths}
        for entry in data["testing"]["components"]:
            entry["levels"] = ["unit"]
        if open_area:
            open_areas("architecture")(data)

    a = variant(tmp_path, mutate)
    assert compute_facts(a, D)["communicating_components"] is expected
    active = principle(build_principles(D, a, "0.1.0"), "contracts")["active"]
    assert active is (expected and not open_area)


def test_each_override_says_its_change_scope_and_reason(tmp_path: Path):
    def two(data: dict[str, Any]) -> None:
        data["overrides"].append(
            {
                "principle": "observability",
                "scope": "component:web",
                "change": "tighten",
                "params": {},
                "reason": "",
            }
        )

    out = build_principles(D, variant(tmp_path, two), "0.1")
    by_id = {x["id"]: x for x in out["principles"]}
    said = by_id["observability"]["override"]
    assert said.startswith("loosen (component:api): ")
    assert said.endswith("; tighten (component:web)")
    assert by_id["timeouts"]["override"] == ""


def test_F5_the_file_holds_no_default(tmp_path: Path):
    def drop(data: dict[str, Any]) -> None:
        reason = "The generated parsers repeat themselves."
        entry = {"principle": "lean-structure", "scope": "project", "change": "drop"}
        data["overrides"].append({**entry, "params": {}, "reason": reason})

    out = build_principles(D, variant(tmp_path, drop), "0.1.0")
    before = copy.deepcopy(out)
    text = render_principles(out)
    assert out == before
    read = tomllib.loads(text)
    assert [p["id"] for p in read["principles"]] == [p["id"] for p in D["principles"]]
    for p in read["principles"]:
        assert not p.keys() & {"rationale", "applies", "core"}, p["id"]
        for key in ("override", "params", "component_params"):
            assert p.get(key, "said") not in ("", {}), (p["id"], key)
    inactive = [p for p in read["principles"] if "active" in p]
    dropped = "drop (project): The generated parsers repeat themselves."
    assert inactive == [
        {"id": "exhaustive-testing", "active": False},
        {"id": "lean-structure", "active": False, "override": dropped},
    ]
    assert f"lean-structure: {dropped}" in _common.overrides_in_effect(read)
    assert render_principles(read) == text
    assert tomllib.loads(render_principles({"schema": 1})) == {"schema": 1}


def test_output_parses_and_is_deterministic():
    s1 = render_principles(build_principles(D, A, "0.1.0"))
    s2 = render_principles(build_principles(D, A, "0.1.0"))
    parsed = tomllib.loads(s1)
    assert s1 == s2 and parsed["schema"] == 1
    assert parsed["docs_map"] == {
        "api/**/routes/**": ["docs/guide/**"],
        "web/**/pages/**": ["docs/guide/**"],
        "**/openapi*.yaml": ["docs/alpha/specification.md"],
    }
    assert parsed["components"][0]["commands"]["test"] == "uv run pytest"
    assert parsed["project"] == {"name": "Pico Trust", "slug": "pico-trust"}


def test_branching_is_recorded():
    assert build_principles(D, A, "0.1.0")["git"]["branching"] == "trunk"


def test_same_glob_in_two_mappings_merges_docs(tmp_path: Path):
    def mutate(data: dict[str, Any]) -> None:
        data["documentation"]["mappings"] = [
            {"paths": ["api/**", "web/**"], "docs": ["docs/a.md", "docs/b.md"]},
            {"paths": ["api/**"], "docs": ["docs/b.md", "docs/c.md"]},
        ]

    out = build_principles(D, variant(tmp_path, mutate), "0.1.0")
    assert out["docs_map"] == {
        "api/**": ["docs/a.md", "docs/b.md", "docs/c.md"],
        "web/**": ["docs/a.md", "docs/b.md"],
    }


@pytest.mark.parametrize(
    "area",
    ["documentation", "build", "releases", "security", "git"],
)
def test_principles_need_documentation_and_build(tmp_path: Path, area: str):
    data = json.loads(FIXTURE.read_text())
    data["areas"][area] = "pending"
    path = tmp_path / "project.json"
    path.write_text(json.dumps(data))
    a = load_answers(path, ["identity"])
    with pytest.raises(AnswersError, match=area):
        build_principles(D, a, "0.1.0")


GATED = {
    "visual-system": "ui",
    "accessibility": "accessibility",
    "observability": "observability",
    "safe-migrations": "data",
    "contracts": "architecture",
    "one-vocabulary": "architecture",
    "design-language": "design_language",
    "perf-budgets": "performance",
}


def open_areas(*areas: str) -> Any:
    def mutate(data: dict[str, Any]) -> None:
        for area in areas:
            data["areas"][area] = "open"
            del data[area]

    return mutate


def test_R5_open_areas_keep_their_principles_off(tmp_path: Path):
    """A principle waits for the open area that holds its parameters."""
    done = build_principles(D, A, "0.1.0")
    assert all(principle(done, pid)["active"] for pid in GATED)
    a = variant(tmp_path, open_areas(*sorted(set(GATED.values()))))
    out = build_principles(D, a, "0.1.0")
    for pid in GATED:
        assert principle(out, pid)["active"] is False, pid
        assert principle(out, pid)["components"] == [], pid
    assert out["data"] == {"migration_paths": [], "squawk_paths": []}
    assert principle(out, "visual-system")["component_params"] == {}
    assert principle(out, "perf-budgets")["component_params"] == {}


def test_every_gate_in_the_catalog_names_a_spec_area():
    gates = {p["id"]: p["settled_by"] for p in D["principles"] if "settled_by" in p}
    assert gates == GATED


def test_extra_protected_and_contract_paths_reach_the_principles():
    out = build_principles(D, A, "0.1.0")
    assert "api/keys/**" in out["protected"]["paths"]
    assert "api/openapi.yaml" in out["review"]["risk_paths"]


@pytest.mark.parametrize(
    ("glob", "blocked"),
    [
        ("docs/**", "docs/alpha/principles.toml"),
        ("**/*.toml", "docs/alpha/principles.toml"),
        ("**/package.json", "web/package.json"),
        ("docs/guide/**", "docs/guide/**"),
        ("docs/alpha/dependencies.md", "docs/alpha/dependencies.md"),
        ("**/tests/**", "api/tests/**/*.py (tests)"),
        ("web/**/*.test.ts", "web/**/*.test.ts (tests)"),
    ],
)
def test_protecting_what_checks_must_change_is_refused(
    tmp_path: Path, glob: str, blocked: str
):
    def mutate(data: dict[str, Any]) -> None:
        data["security"]["extra_protected"] = ["api/keys/**", glob]

    with pytest.raises(
        AnswersError,
        match=rf"security\.extra_protected\[1\]: .*{re.escape(blocked)}",
    ):
        variant(tmp_path, mutate)


def scenario_answers(tmp_path: Path, name: str, mutate: Any = None) -> Answers:
    data = json.loads((SCENARIOS / f"{name}.json").read_text())
    if mutate:
        mutate(data)
    path = tmp_path / ".claude" / "alpha" / "project.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data))
    return load_answers(path)


def test_perf_budgets_apply_where_budgets_are_set(tmp_path: Path):
    p = principle(build_principles(D, A, "0.1.0"), "perf-budgets")
    assert p["active"] and p["components"] == ["api", "web"]

    def no_web_budgets(data: dict[str, Any]) -> None:
        data["performance"]["components"][1]["budgets"] = []

    out = build_principles(D, variant(tmp_path, no_web_budgets), "0.1.0")
    assert principle(out, "perf-budgets")["components"] == ["api"]
    assert compute_facts(variant(tmp_path / "b", no_web_budgets), D)["budgets_set"]


def test_no_budgets_turn_perf_budgets_off(tmp_path: Path):
    a = scenario_answers(tmp_path, "python-ml-single")
    assert not compute_facts(a, D)["budgets_set"]
    p = principle(build_principles(D, a, "0.1.0"), "perf-budgets")
    assert p["active"] is False and p["components"] == []


def test_budgets_reach_the_principle_per_component():
    p = principle(build_principles(D, A, "0.1.0"), "perf-budgets")
    assert p["component_params"] == {
        "api": {"budgets": ["p95 response time: 300 ms (k6 in CI against staging)"]},
        "web": {
            "budgets": [
                "JavaScript bundle: 200 KB gzipped (the build's size report in CI)"
            ]
        },
    }


def test_accessibility_level_and_tokens_reach_the_principles():
    out = build_principles(D, A, "0.1.0")
    assert principle(out, "accessibility")["params"]["level"] == "WCAG 2.2 AA"
    assert principle(out, "visual-system")["component_params"] == {
        "web": {"tokens": "web/src/styles/tokens.css"}
    }


def test_no_ui_sets_no_accessibility_level(tmp_path: Path):
    out = build_principles(D, scenario_answers(tmp_path, "rust-cli"), "0.1.0")
    assert "level" not in principle(out, "accessibility")["params"]
    assert principle(out, "visual-system")["component_params"] == {}


def test_migrations_and_tokens_are_risk_paths(tmp_path: Path):
    out = build_principles(D, A, "0.1.0")
    assert out["data"] == {
        "migration_paths": ["api/migrations/versions/**"],
        # PostgreSQL, but Alembic writes Python migrations squawk can't read.
        "squawk_paths": [],
    }
    risk = out["review"]["risk_paths"]
    assert "api/migrations/versions/**" in risk
    assert "web/src/styles/tokens.css" in risk
    assert "web/src/styles/tokens.css/**" in risk
    assert len(risk) == len(set(risk))


def test_no_stored_data_means_no_migration_paths(tmp_path: Path):
    out = build_principles(D, scenario_answers(tmp_path, "rust-cli"), "0.1.0")
    assert out["data"] == {"migration_paths": [], "squawk_paths": []}


def test_project_override_of_level_wins(tmp_path: Path):
    def mutate(data: dict[str, Any]) -> None:
        data["overrides"].append(
            {
                "principle": "accessibility",
                "scope": "project",
                "change": "tighten",
                "params": {"level": "WCAG 2.2 AAA"},
                "reason": "A public-sector client requires AAA.",
            }
        )

    out = build_principles(D, variant(tmp_path, mutate), "0.1.0")
    assert principle(out, "accessibility")["params"]["level"] == "WCAG 2.2 AAA"


def test_ml_answers_reach_the_reproducible_principle(tmp_path: Path):
    a = scenario_answers(tmp_path, "python-ml-single")
    assert a.data and a.data.ml
    name = a.components[0].name
    p = principle(build_principles(D, a, "0.1.0"), "reproducible")
    assert p["component_params"] == {
        name: {
            "data_versioning": a.data.ml.versioning,
            "seeds": a.data.ml.seeds,
            "tracking": a.data.ml.tracking,
        }
    }


def test_only_an_ml_component_gets_the_ml_params(tmp_path: Path):
    a = scenario_answers(tmp_path, "python-ml-single")
    ml = a.components[0]
    plain = replace(ml, name="site", path="site", traits=replace(ml.traits, ml=False))
    out = build_principles(D, replace(a, components=(ml, plain)), "0.1.0")
    p = principle(out, "reproducible")
    assert list(p["component_params"]) == [ml.name]


def test_accessibility_checks_reach_the_principle():
    p = principle(build_principles(D, A, "0.1.0"), "accessibility")
    assert p["params"]["level"] == "WCAG 2.2 AA"
    assert p["component_params"] == {
        "web": {"checks": "axe in the end-to-end tests, plus keyboard-only runs of R2"}
    }


def test_components_carry_their_stacks_rules_with_prefixed_ids():
    comps = {c["name"]: c for c in build_principles(D, A, "0.1.0")["components"]}
    assert comps["api"]["rules"][1] == {
        "id": "python:typed-boundaries",
        "rule": "Parse external input (JSON, files, environment, requests) into "
        "dataclasses or typed models at the boundary; don't pass "
        "`dict[str, Any]` inward.",
    }
    assert [r["id"] for r in comps["web"]["rules"]] == [
        "typescript:top-level-imports",
        "typescript:unknown-at-boundaries",
        "typescript:pnpm-for-dependencies",
    ]
    out = tomllib.loads(render_principles(build_principles(D, A, "0.1.0")))
    assert out["components"][0]["rules"] == comps["api"]["rules"]


def _defaults_with(**testing: Any) -> dict[str, Any]:
    d = copy.deepcopy(D)
    d.pop("testing", None)
    if testing:
        d["testing"] = testing
    return d


def test_diff_coverage_answer_overrides_the_default(tmp_path: Path):
    def mutate(data: dict[str, Any]) -> None:
        data["testing"]["diff_coverage"] = 55

    out = build_principles(D, variant(tmp_path, mutate), "0.1.0")
    assert out["testing"] == {"diff_coverage": 55}


def test_diff_coverage_zero_answer_beats_the_default(tmp_path: Path):
    def mutate(data: dict[str, Any]) -> None:
        data["testing"]["diff_coverage"] = 0

    out = build_principles(D, variant(tmp_path, mutate), "0.1.0")
    assert out["testing"] == {"diff_coverage": 0}


def test_diff_coverage_defaults_when_not_answered():
    assert A.testing is not None and A.testing.diff_coverage is None
    out = build_principles(D, A, "0.1.0")
    assert out["testing"] == {"diff_coverage": D["testing"]["diff_coverage"]}


def test_diff_coverage_missing_from_defaults_says_how_to_fix():
    with pytest.raises(AnswersError) as e:
        build_principles(_defaults_with(), A, "0.1.0")
    assert "[testing] diff_coverage is missing" in str(e.value)
    assert "diff_coverage = 80" in str(e.value)


@pytest.mark.parametrize("value", [80.5, "80", True, 101, -1])
def test_diff_coverage_bad_default_says_how_to_fix(value: object):
    with pytest.raises(AnswersError) as e:
        build_principles(_defaults_with(diff_coverage=value), A, "0.1.0")
    assert f"diff_coverage is {value!r}" in str(e.value)
    assert "0 to 100" in str(e.value)


def test_ci_checks_reach_the_built_principles():
    by_id = {p["id"]: p for p in build_principles(D, A, "0.1.0")["principles"]}
    assert "ci:secrets" in by_id["no-secrets"]["checked_by"]
    assert "ci:tree" in by_id["generated-from-source"]["checked_by"]
    assert "ci:migrations" in by_id["safe-migrations"]["checked_by"]
    assert "ci:" not in "".join(by_id["dependency-reasons"]["checked_by"])


def _exhaustive(data: dict[str, Any]) -> None:
    data["testing"]["exhaustive"] = True


def test_exhaustive_testing_is_off_unless_asked_for():
    out = build_principles(D, A, "0.1.0")
    off = principle(out, "exhaustive-testing")
    assert off["active"] is False and off["components"] == []
    assert "exhaustive" not in out["testing"]


def test_exhaustive_answer_switches_the_principle_on(tmp_path: Path):
    out = build_principles(D, variant(tmp_path, _exhaustive), "0.1.0")
    on = principle(out, "exhaustive-testing")
    assert on["active"] is True
    assert on["components"] == [c["name"] for c in out["components"]]
    assert out["testing"] == {"diff_coverage": 100, "exhaustive": True}


def test_exhaustive_default_applies_until_the_answer_says_no(tmp_path: Path):
    defaults = _defaults_with(diff_coverage=80, exhaustive=True)
    out = build_principles(defaults, A, "0.1.0")
    assert principle(out, "exhaustive-testing")["active"] is True
    assert out["testing"] == {"diff_coverage": 100, "exhaustive": True}

    def standard(data: dict[str, Any]) -> None:
        data["testing"]["exhaustive"] = False

    out = build_principles(defaults, variant(tmp_path, standard), "0.1.0")
    assert principle(out, "exhaustive-testing")["active"] is False
    assert out["testing"] == {"diff_coverage": 80}


def test_exhaustive_refuses_a_lower_diff_coverage(tmp_path: Path):
    def lower(data: dict[str, Any]) -> None:
        data["testing"]["diff_coverage"] = 60

    def lower_and_exhaustive(data: dict[str, Any]) -> None:
        data["testing"] |= {"diff_coverage": 60, "exhaustive": True}

    by_default = _defaults_with(diff_coverage=80, exhaustive=True)
    for defaults, a in (
        (D, variant(tmp_path / "answer", lower_and_exhaustive)),
        (by_default, variant(tmp_path / "default", lower)),
    ):
        with pytest.raises(AnswersError) as e:
            build_principles(defaults, a, "0.1.0")
        assert "testing.diff_coverage: is 60 but exhaustive testing" in str(e.value)
        assert 'set "exhaustive": false' in str(e.value)
        assert e.value.where == "testing.diff_coverage"


def test_exhaustive_accepts_a_diff_coverage_of_100(tmp_path: Path):
    def full(data: dict[str, Any]) -> None:
        data["testing"] |= {"diff_coverage": 100, "exhaustive": True}

    out = build_principles(D, variant(tmp_path, full), "0.1.0")
    assert out["testing"] == {"diff_coverage": 100, "exhaustive": True}


def test_a_defined_design_language_switches_its_principle_on():
    out = build_principles(D, A, "0.1.0")
    p = principle(out, "design-language")
    assert p["active"] is True and p["components"] == ["api", "web"]
    assert p["params"] == {"language": "docs/alpha/design-language.md"}
    assert "docs/alpha/design-language.md" in out["review"]["risk_paths"]


def test_a_skipped_design_language_enforces_nothing(tmp_path: Path):
    out = build_principles(D, scenario_answers(tmp_path, "rust-cli"), "0.1.0")
    p = principle(out, "design-language")
    assert p["active"] is False and p["components"] == [] and p["params"] == {}
    assert "docs/alpha/design-language.md" not in out["review"]["risk_paths"]


def test_defaults_older_than_the_design_language_say_how_to_proceed():
    older = {
        **D,
        "principles": [p for p in D["principles"] if p["id"] != "design-language"],
    }
    with pytest.raises(
        AnswersError, match="design-language principle or its .*unset ALPHA_SOURCE"
    ):
        build_principles(older, A, "0.1.0")


def test_a_defined_design_language_lists_the_visual_files(tmp_path: Path):
    visuals = build_principles(D, A, "0.1.0")["visuals"]
    assert visuals["palette_check"] == "advise"
    assert visuals["palette"][2] == "#0B5FFF"
    for glob in ("**/*.mmd", "**/*.svg", "**/*.css", "**/*.tokens.json"):
        assert glob in visuals["sources"]
    assert "**/*.md" in visuals["carriers"] and "**/*.tsx" in visuals["carriers"]
    assert "**/*.png" in visuals["opaque"] and "**/*.woff2" in visuals["opaque"]
    assert "**/node_modules/**" in visuals["exclude"]
    assert visuals["exclude"][-1] == "docs/partners/**"
    assert set(visuals["palette_files"]) <= {*visuals["sources"], *visuals["carriers"]}
    kinds = [visuals[kind] for kind in ("sources", "carriers", "opaque")]
    assert sum(map(len, kinds)) == len({glob for kind in kinds for glob in kind})
    skipped = build_principles(D, scenario_answers(tmp_path, "rust-cli"), "0.1.0")
    assert "visuals" not in skipped


def test_the_palette_check_runs_only_when_enforced(tmp_path: Path):
    def enforce(data: dict[str, Any]) -> None:
        data["design_language"]["palette_check"] = "enforce"

    advised = build_principles(D, A, "0.1.0")
    assert "palette" not in [c["id"] for c in advised["repo_checks"]]
    assert principle(advised, "design-language")["checked_by"] == ["reviewer"]
    enforced = build_principles(D, variant(tmp_path, enforce), "0.1.0")
    check = next(c for c in enforced["repo_checks"] if c["id"] == "palette")
    assert check["command"] == "mise run check:palette" and check["stop"] is True
    assert "**/*.svg" in check["globs"]
    assert principle(enforced, "design-language")["checked_by"] == [
        "reviewer",
        "ci:palette",
    ]


def test_defaults_without_the_visuals_list_say_how_to_proceed():
    older = {k: v for k, v in D.items() if k != "design_language"}
    with pytest.raises(
        AnswersError, match=r"\[design_language.visuals\] list is missing"
    ):
        build_principles(older, A, "0.1.0")


def test_a_single_component_is_no_workspace_member(tmp_path: Path):
    out = build_principles(D, variant(tmp_path, _exhaustive), "0.1.0")
    assert all("workspace" not in c for c in out["components"])


def test_R35_not_code_reaches_the_principles(tmp_path: Path):
    assert build_principles(D, A, "0.1.0")["not_code"] == []
    folders = ["examples/report-jobs", "docs/research/*/experiments"]

    def with_not_code(data: dict[str, Any]) -> None:
        data["not_code"] = folders

    a = variant(tmp_path, with_not_code)
    out = build_principles(D, a, "0.1.0")
    assert out["not_code"] == folders
    assert tomllib.loads(render_principles(out))["not_code"] == folders


def _shell_project(tmp_path: Path, recipe_run: str | None, run: str | None) -> Answers:
    """A single component on a drafted shell recipe, with the recipe's
    commands.run and the component's run answer as given."""
    data = copy.deepcopy(json.loads(FIXTURE.read_text()))
    comp = {**data["components"][0], "stack": "shell", "path": "."}
    if run is not None:
        comp["run"] = run
    single_component(data, comp)
    data["layout"] = "single"
    recipe = shell_recipe()
    if recipe_run is not None:
        recipe["commands"]["run"] = recipe_run
    data["recipes"] = {"shell": recipe}
    path = tmp_path / ".claude" / "alpha" / "project.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data))
    prove(tmp_path)
    return load_answers(path)


@pytest.mark.parametrize(
    ("recipe_run", "run", "expected"),
    [
        (None, None, ""),  # neither: no entry point yet
        ("sh bin/serve.sh", None, "sh bin/serve.sh"),  # the recipe's
        (
            "sh bin/serve.sh",
            "sh bin/serve.sh --port 8000",
            "sh bin/serve.sh --port 8000",
        ),
        (None, "sh bin/serve.sh --port 8000", "sh bin/serve.sh --port 8000"),
    ],
)
def test_R49_the_run_command_comes_from_the_answer_then_the_recipe(
    tmp_path: Path, recipe_run: str | None, run: str | None, expected: str
):
    out = build_principles(D, _shell_project(tmp_path, recipe_run, run), "0.1.0")
    assert out["components"][0]["commands"]["run"] == expected
    saved = tomllib.loads(render_principles(out))["components"][0]["commands"]
    assert saved["run"] == expected


def test_a_drafted_recipe_s_dependency_folders_are_listed(tmp_path: Path):
    a = _shell_project(tmp_path, None, None)
    recipe = replace(a.recipes["shell"], dependency_folders={"vendor": "vendor.lock"})
    out = build_principles(D, replace(a, recipes={"shell": recipe}), "0.1.0")
    kit = build_principles(D, A, "0.1.0")["dependency_folders"]
    assert out["dependency_folders"] == {**kit, "vendor": "vendor.lock"}


SECTIONS = (
    "schema kit_version project review protected git docs_map dependency_log data "
    "testing components dependency_folders not_code principles visuals repo_checks "
    "baselines"
).split()


@pytest.mark.parametrize("settled", [True, False], ids=["settled", "open"])
def test_the_sections_keep_their_order_in_every_mix_of_answers(settled: bool):
    """`alpha update` merges principles.toml line by line, so a key that moves
    shows up as a change to every project's file."""
    assert A.testing and A.performance and A.design_language
    for language, load, exhaustive, chained, hook_files, baselined in product(
        (True, False), repeat=6
    ):
        a = replace(
            A,
            design_language=A.design_language if language else None,
            performance=replace(A.performance, expected_load="9 rps") if load else None,
            testing=replace(A.testing, exhaustive=exhaustive),
            git_hooks="chain" if chained else "alpha",
            hook_files=("lefthook.yml",) if hook_files else (),
            baselines=("typos",) if baselined else (),
        )
        if not settled:
            a = replace(a, data=None, ui=None, accessibility=None, architecture=None)
        out = build_principles(D, a, "0.1.0")
        written = {**dict.fromkeys(SECTIONS, True), "visuals": language}
        written["baselines"] = baselined
        assert list(out) == [key for key in SECTIONS if written[key]]
        assert list(out["review"]) == ["risk_paths", *(["expected_load"] * load)]
        assert list(out["testing"]) == ["diff_coverage", *(["exhaustive"] * exhaustive)]
        assert list(out["git"]) == [
            *("convention", "types", "scopes", "branching"),
            *(["hooks"] * chained),
            *(["hook_files"] * (chained and hook_files)),
        ]
