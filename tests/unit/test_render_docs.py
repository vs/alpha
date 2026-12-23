import copy
import dataclasses
import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from helpers import TODAY, clone_component, facts, single_component

from alpha.answers import RENDERED_DOCS, Answers, AnswersError, Step, load_answers
from alpha.cli import PLUGIN_ROOT
from alpha.defaults import Source, load_defaults
from alpha.principles import build_principles
from alpha.records import INSTALLED_JSON, Installed, write_installed
from alpha.registry import load_registry
from alpha.render.docs import render_docs

FIXTURE = Path(__file__).parents[1] / "fixtures" / "answers/valid/project.json"
SOURCE = Source(PLUGIN_ROOT, True)
D = load_defaults(SOURCE)
REGISTRY = load_registry(SOURCE)


def load(
    tmp_path: Path, mutate: Callable[[dict[str, Any]], object] | None = None
) -> Answers:
    data = copy.deepcopy(json.loads(FIXTURE.read_text()))
    if mutate:
        mutate(data)
    path = tmp_path / ".claude" / "alpha" / "project.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    return load_answers(path)


def render(a: Answers, root: Path = Path()) -> dict[str, str]:
    principles = build_principles(D, a, "0.1.0")
    return render_docs(a, principles, facts(root), REGISTRY, {})


def cli_only(data: dict[str, Any]) -> None:
    traits = dict.fromkeys(
        ["has_ui", "deployed", "network_calls", "persisted_data", "ml"], False
    )
    traits["nontrivial_logic"] = False
    tool = {"name": "tool", "path": ".", "kind": "cli", "stack": "python"}
    single_component(data, {**tool, "traits": traits})
    data["git"]["scopes"] = ["tool"]
    data["overrides"] = []


def test_claude_md_lists_only_active_principles(tmp_path: Path):
    out = render(load(tmp_path, cli_only))
    md = out["CLAUDE.md"]
    assert "Visual system" not in md
    assert "**Fail fast, fail helpfully**" in md
    assert "docs/alpha/principles.toml" in md
    assert len(md.splitlines()) < 150


def test_claude_md_two_components_under_limit(tmp_path: Path):
    md = render(load(tmp_path))["CLAUDE.md"]
    assert len(md.splitlines()) < 150
    assert "## Definition of done" in md
    assert ".claude/skills/commit/SKILL.md" in md


def test_claude_md_has_commands_per_component(tmp_path: Path):
    md = render(load(tmp_path))["CLAUDE.md"]
    commands = md.split("## Commands")[1].split("\n## ")[0]
    assert "uv run pytest" in commands
    assert "pnpm vitest run" in commands
    assert "add when the entry point exists" in commands


def test_claude_md_says_where_code_and_tests_live(tmp_path: Path):
    md = render(load(tmp_path))["CLAUDE.md"]
    commands = md.split("## Commands")[1].split("\n## ")[0]
    assert "Code: `api/**/*.py`" in commands
    assert "Tests: `api/tests/**/*.py`" in commands
    assert "Code: `web/**/*.ts`, `web/**/*.tsx`" in commands
    assert "`web/**/node_modules/**`" in commands


def test_render_writes_exactly_these_files(tmp_path: Path):
    """The docs say how things are; no decision records are written."""
    out = render(load(tmp_path))
    assert set(out) == {
        "README.md",
        "LICENSE",
        "CONTRIBUTING.md",
        "CLAUDE.md",
        "docs/alpha/specification.md",
        "docs/alpha/dependencies.md",
        "docs/alpha/glossary.md",
        "docs/alpha/design-language.md",
        "CHANGELOG.md",
    }


def test_overrides_are_listed_with_their_reason(tmp_path: Path):
    """Each override is a row of CONTRIBUTING.md's Overrides table, and
    CLAUDE.md marks its principle overridden."""
    out = render(load(tmp_path))
    contributing = out["CONTRIBUTING.md"]
    table = contributing.split("## Overrides\n")[1].split("\n## ")[0]
    assert "| Principle | Change | Scope | Reason |" in table
    assert "| observability | loosen | component:api | The api is a single-process" in (
        table
    )
    assert "\n## Exceptions\n" in contributing
    line = next(
        x for x in out["CLAUDE.md"].splitlines() if x.startswith("- **Observability**")
    )
    assert line.endswith("(overridden: see CONTRIBUTING.md, Overrides)")


def test_no_overrides_means_no_overrides_table(tmp_path: Path):
    def none(data: dict[str, Any]) -> None:
        data["overrides"] = []

    contributing = render(load(tmp_path, none))["CONTRIBUTING.md"]
    assert "## Overrides" not in contributing
    assert "\n## Exceptions\n" in contributing


def test_mit_license_has_year_and_holder(tmp_path: Path):
    lic = render(load(tmp_path))["LICENSE"]
    assert "Copyright (c) 2026 Semyon Vadishev" in lic
    assert "$" not in lic


def test_apache_and_proprietary_and_custom_license(tmp_path: Path):
    def apache(d: dict[str, Any]) -> None:
        d["identity"]["license"] = "Apache-2.0"

    assert "Apache License" in render(load(tmp_path, apache))["LICENSE"]

    def prop(d: dict[str, Any]) -> None:
        d["identity"]["license"] = "Proprietary"

    lic = render(load(tmp_path / "p", prop))["LICENSE"]
    assert lic.strip() == "Copyright (c) 2026 Semyon Vadishev. All rights reserved."

    custom = tmp_path / "c2" / "MY-LICENSE"
    custom.parent.mkdir()
    custom.write_text("Do what thou wilt.\n")

    def own(d: dict[str, Any]) -> None:
        d["identity"]["license_file"] = "MY-LICENSE"

    a = load(custom.parent, own)
    rendered = render(a, custom.parent)
    assert rendered["LICENSE"] == "Do what thou wilt.\n"


def test_R6_the_requirements_table_names_tests(tmp_path: Path):
    def tested(data: dict[str, Any]) -> None:
        first, second = data["requirements"]["items"]
        first["test"] = "api/tests/test_a.py, ios/App Tests/A.swift"
        second["test"] = "Checked by: review"

    planned = render(load(tmp_path))["docs/alpha/specification.md"]
    head = "| ID | Requirement | Acceptance check | Test |\n|---|---|---|---|\n"
    assert f"{head}| R1 (embed-payload) | A user can embed a signed trust" in planned
    assert planned.count("same payload. | planned |") == 1
    assert "| R2 (verify-image) | A user can verify" in planned
    assert "Journalists and fact-checkers" in planned
    named = render(load(tmp_path, tested))["docs/alpha/specification.md"]
    assert "same payload. | `api/tests/test_a.py`, `ios/App Tests/A.swift` |" in named
    assert "it is intact. | Checked by: review |" in named


def test_R6_contributing_says_how_a_test_names_its_requirement(tmp_path: Path):
    testing = render(load(tmp_path))["CONTRIBUTING.md"].split("## Testing\n")[1]
    for form in (
        "`test_R1_<words>`",
        "`test_r1_<words>`",
        "starts with `R1` and a space",
    ):
        assert form in testing.split("\n## ")[0]


def test_contributing_lists_the_components_and_tools(tmp_path: Path):
    md = render(load(tmp_path))["CONTRIBUTING.md"].split("## Components\n")[1]
    md = md.split("\n## ")[0]
    assert "monorepo" in md
    assert "| api | api | backend | python |" in md
    assert "communicate" in md
    assert "ruff" in md and "biome" in md


def test_dependencies_md_seeded_per_component(tmp_path: Path):
    md = render(load(tmp_path))["docs/alpha/dependencies.md"]
    assert "| Dependency | Component | Why | Added |" in md
    rows = [ln for ln in md.splitlines() if ln.startswith("| ") and "2026" in ln]
    assert len(rows) == 13
    assert any(r.startswith("| pytest | api |") for r in rows)
    assert any(r.startswith("| @biomejs/biome | web |") for r in rows)


def test_contributing_and_readme(tmp_path: Path):
    out = render(load(tmp_path))
    c = out["CONTRIBUTING.md"]
    assert "git config core.hooksPath .claude/alpha/githooks" in c
    assert "50" in c and "72" in c
    assert "`api`" in c and "`feat`" in c
    assert "Trunk-based" in c
    r = out["README.md"]
    assert r.startswith("# Pico Trust")
    assert "uv sync" in r and "pnpm install" in r and "pnpm vitest run" in r


WORKFLOW = [
    "/alpha:install",
    "/alpha:update [request]",
    "/alpha:do <task>",
    "/alpha:hooks-off",
    "/alpha:purge",
]


def adopted_with_a_plan(tmp_path: Path) -> Answers:
    step = {
        "id": "p4-tests",
        "phase": "P4",
        "title": "Test the parser",
        "why": "The parser has no tests.",
        "principles": ["tests-matter"],
        "acceptance": [{"run": "uv run pytest"}],
        "status": "pending",
    }
    plan = tmp_path / ".claude" / "alpha" / "adoption.json"
    plan.parent.mkdir(parents=True)
    plan.write_text(json.dumps({"steps": [step]}))
    return load(tmp_path, lambda data: data.update(adoption={"git_hooks": "alpha"}))


def workflow(contributing: str) -> str:
    return contributing.split("## Working with alpha\n")[1].split("\n## ")[0]


def test_R49_the_docs_show_the_run_command_or_the_placeholder(tmp_path: Path):
    def api_runs(data: dict[str, Any]) -> None:
        data["components"][0]["run"] = "uv run api serve"

    out = render(load(tmp_path, api_runs))
    claude = out["CLAUDE.md"]
    api = claude.split("### api (")[1].split("\n### ")[0]
    web = claude.split("### web (")[1].split("\n## ")[0]
    assert "| run | `uv run api serve` |" in api
    assert "add when the entry point exists" not in api
    assert "| run | add when the entry point exists |" in web
    readme = out["README.md"]
    api_block = readme.split("### api (")[1].split("```\n\n")[0]
    web_block = readme.split("### web (")[1].split("```\n\n")[0]
    assert api_block.rstrip().endswith("uv run api serve")
    assert "# run: add the command once the entry point exists" in web_block


def test_R6_the_docs_name_both_tracks(tmp_path: Path):
    out = render(load(tmp_path))
    section = workflow(out["CONTRIBUTING.md"])
    light = next(line for line in section.splitlines() if "`/alpha:do <task>`" in line)
    assert "light track" in light
    full = next(
        line for line in section.splitlines() if "`/alpha:brainstorm <task>`" in line
    )
    assert "`/alpha:plan`" in full and "`/alpha:execute`" in full
    assert "`/alpha:autopilot`" in full
    docs = out["CLAUDE.md"].split("## Docs\n")[1].split("\n## ")[0]
    spec = next(line for line in docs.splitlines() if "[Specification]" in line)
    for folder in ("features", "bug-fixes", "refactorings", "perf"):
        assert f"`docs/alpha/{folder}/`" in spec, folder


def test_R6_contributing_describes_the_alpha_workflow(tmp_path: Path):
    """The first section tells a reader how alpha runs the project; every
    line names an /alpha: command, so purge's line remover takes it out."""
    new = render(load(tmp_path / "new"))["CONTRIBUTING.md"]
    assert new.startswith("# Contributing\n\n## Working with alpha\n\n")
    section = workflow(new)
    found = [section.index(f"`{command}`") for command in WORKFLOW]
    assert found == sorted(found)
    lines = [line for line in section.splitlines() if line]
    assert lines and all("/alpha:" in line for line in lines)
    assert "adoption.md" not in section
    adopted = workflow(
        render(adopted_with_a_plan(tmp_path / "adopted"))["CONTRIBUTING.md"]
    )
    assert "adopted this repo on `chore/adopt-alpha`" in adopted
    assert "next step of `docs/alpha/adoption.md`" in adopted


def test_R47_a_pinned_cargo_insta_gets_a_dependency_row(tmp_path: Path):
    def two_crates(data: dict[str, Any]) -> None:
        for name in ("core", "cli"):
            clone_component(data, "api", name, name)
            data["components"][-1]["stack"] = "rust"

    a = load(tmp_path, two_crates)
    principles = build_principles(D, a, "0.1.0")

    def insta_rows(locked: dict[str, dict[str, str]]) -> list[str]:
        read = dataclasses.replace(facts(tmp_path), locked=locked)
        md = render_docs(a, principles, read, REGISTRY, {})
        rows = md["docs/alpha/dependencies.md"].splitlines()
        return [r for r in rows if r.startswith("| cargo-insta |")]

    assert insta_rows({}) == []
    (row,) = insta_rows({"core": {"insta": "1.49.0"}})
    assert row.startswith("| cargo-insta | core | ")
    assert row.endswith(f" | {TODAY.isoformat()} |")


def test_R47_a_logged_row_keeps_its_date_and_a_new_one_gets_today(
    tmp_path: Path,
):
    a = load(tmp_path)
    logged = {("pytest", "api"): date(2026, 1, 5)}
    read = dataclasses.replace(facts(tmp_path), logged=logged)
    md = render_docs(a, build_principles(D, a, "0.1.0"), read, REGISTRY, {})
    rows = md["docs/alpha/dependencies.md"].splitlines()
    api = [r for r in rows if r.startswith("| ") and " | api | " in r]
    assert "| pytest | api | Test runner | 2026-01-05 |" in api
    others = [r for r in api if not r.startswith("| pytest |")]
    assert others and all(r.endswith(f"| {TODAY.isoformat()} |") for r in others)


def test_R33_contributing_says_how_to_run_diff_coverage_locally(tmp_path: Path):
    on = render(load(tmp_path / "on"))["CONTRIBUTING.md"]
    assert (
        "`mise run coverage:diff` checks locally what `ci:diff-coverage` checks, "
        "against origin/main: it runs the coverage of each component the gate "
        "covers (`api`"
    ) in on
    assert "diff-cover is pinned in `mise.toml`, with the uv" in on

    def no_gate(data: dict[str, Any]) -> None:
        data["testing"]["diff_coverage"] = 0

    off = render(load(tmp_path / "off", no_gate))["CONTRIBUTING.md"]
    assert "coverage:diff" not in off


def test_dependencies_md_dates_each_row_in_full(tmp_path: Path):
    md = render(load(tmp_path))["docs/alpha/dependencies.md"]
    assert f"| pytest | api | Test runner | {TODAY.isoformat()} |" in md


def no_ci(data: dict[str, Any]) -> None:
    data["build"]["ci"] = "none"
    data["overrides"].append(
        {
            "principle": "build-hosting-upfront",
            "scope": "project",
            "change": "loosen",
            "params": {},
            "reason": "A throwaway prototype with no shared repository.",
        }
    )


def build_section(out: dict[str, str]) -> str:
    text = out["CONTRIBUTING.md"]
    return text.split("## Build, CI and hosting\n")[1].split("\n## ")[0]


def test_build_section_lists_ci_checks_artifacts_and_environments(tmp_path: Path):
    doc = build_section(render(load(tmp_path)))
    assert "`.github/workflows/ci.yml`" in doc
    assert "every push to main and every pull request" in doc
    assert (
        "| api | `uv sync`, `uv run ruff format --check`, `uv run ruff check`, "
        "`uv run pyright`, `uv run deptry .`, `uv run pytest` |"
    ) in doc
    assert "| api | container | Fly.io |" in doc
    assert "| web | static-site | Cloudflare Pages |" in doc
    assert "### Environments\n\n- production\n" in doc
    assert "alpha creates no cloud resources" in doc


def test_build_section_without_ci_points_at_the_override(tmp_path: Path):
    doc = build_section(render(load(tmp_path, no_ci)))
    assert "No CI: see build-hosting-upfront under Overrides below." in doc
    assert "ci.yml" not in doc


def test_build_section_without_deployed_components(tmp_path: Path):
    def undeployed(data: dict[str, Any]) -> None:
        for c in data["components"]:
            c["traits"]["deployed"] = False
        data["build"]["environments"] = []
        for t in data["build"]["components"]:
            t["hosting"] = ""
        data["observability"]["components"] = []

    doc = build_section(render(load(tmp_path, undeployed)))
    assert "### Environments\n\nNone: nothing is deployed.\n" in doc
    assert "| api | container | - |" in doc


def test_contributing_documents_where_docs_live_and_the_mappings(tmp_path: Path):
    text = render(load(tmp_path))["CONTRIBUTING.md"]
    section = text.split("## Documentation\n")[1].split("\n## ")[0]
    assert "live in `docs/alpha/`" in section
    assert "User-facing documentation lives in `docs/guide/`." in section
    assert "| When these change | Update |" in section
    assert "| `api/**/routes/**` | `docs/guide/**` |" in section
    assert "The Stop hook blocks" in section
    assert text.index("## Documentation") < text.index("## Branching")


def test_external_folder_is_named_but_not_written(tmp_path: Path):
    """alpha writes nothing into docs/ but docs/alpha/."""
    out = render(load(tmp_path))
    assert not [k for k in out if k.startswith("docs/guide")]
    assert "- User guide: `docs/guide/`" in out["CLAUDE.md"]
    assert "- [Contributing](CONTRIBUTING.md)" in out["CLAUDE.md"]


def test_readme_external_docs_add_no_folder(tmp_path: Path):
    def readme(data: dict[str, Any]) -> None:
        data["documentation"].update(external="readme", external_path="")
        data["documentation"]["mappings"] = []

    out = render(load(tmp_path, readme))
    assert not [k for k in out if k.startswith("docs/guide")]
    section = out["CONTRIBUTING.md"].split("## Documentation\n")[1]
    assert "User-facing documentation lives in README.md." in section
    assert "When these change" not in section
    assert "User guide" not in out["CLAUDE.md"]


def test_elsewhere_and_no_external_docs(tmp_path: Path):
    def elsewhere(data: dict[str, Any]) -> None:
        data["documentation"].update(
            external="elsewhere",
            external_path="",
            external_location="https://wiki.example.com/pico",
        )

    text = render(load(tmp_path, elsewhere))["CONTRIBUTING.md"]
    assert "outside this repository: https://wiki.example.com/pico." in text


WORKING_RULES = [
    "- Before you change code, docs or config, read the parts of "
    "docs/alpha/specification.md and CONTRIBUTING.md that bear on the change and the "
    "principle's parameters in docs/alpha/principles.toml. Follow them.",
    "- A decision updates the docs, as the decision skill says: what the product "
    "does goes in docs/alpha/specification.md and needs the user's yes; how the work "
    "is done goes in CONTRIBUTING.md, with the reason in the commit; a changed "
    "principle is an override in the answers, which the user agrees to first.",
    "- When a requirement is ambiguous, make the reasonable choice, record it "
    "with the decision skill and say what you chose; don't stop to ask about "
    "reversible work. Ask first only about product direction or what can't be "
    "undone (rewriting main, deploys, deleting data, messages to people).",
    "- Read a file in full before you edit it, and every file a wide change "
    "touches; search snippets aren't enough.",
    "- Look up a dependency's API in its installed source or types instead of "
    "guessing it.",
    "- Remove dead code and replaced internal APIs without asking, but ask "
    "before removing code or behavior that looks intentional.",
    "- Commit only the files you changed for the work, staged by path. Other "
    "changes in the tree may be the user's or another session's, so don't stage, "
    "stash or reset them.",
    "- Subagents work under the same principles, docs and checks.",
    "- Run `/alpha:hooks-off` or `/alpha:purge` only when the user asks for it.",
    "- Before you report work as done, re-read every changed file top to bottom "
    "as a stranger would.",
    "- Run the principles-reviewer agent when the merge gate asks for it "
    "(before a push to main or a pull request merge), at a checkpoint of the plan "
    "`/alpha:execute` builds, or when the user asks, not after each change; it "
    "reviews only what changed since its last review. Run "
    "`python3 .claude/alpha/hooks/review.py parts` first: a large change is "
    "reviewed in parts, so start one principles-reviewer per part, in parallel, "
    "each prompt naming its part (`Review part 2 of 3.`), and go on once it "
    "prints `all parts recorded`.",
    "- When you add a code generator, add a `generate` task to `mise.toml` and to "
    "the `ci` task's `depends`; CI fails when checks change tracked files.",
    "- Never disable a lint rule to pass; an exception names one path and one "
    "rule, and a row in CONTRIBUTING.md's Exceptions table names that path, "
    "the rule and the reason.",
    "- A scanner ignore (osv-scanner, betterleaks) needs a reason and a "
    "review date: in the `osv-scanner.toml` next to the lockfile it applies "
    "to, `effectiveUntil` and `reason`; in "
    "`.betterleaksignore`, a `# <reason> (review YYYY-MM-DD)` line directly "
    "above the entry.",
]
COMMUNICATION = [
    "- Answer a question before making edits or running commands for it.",
    "- When responding to feedback or a review, say first whether you agree, "
    "then what you changed.",
    "- Be concise and direct: plain technical prose, no filler, no emojis. "
    "Define jargon you can't avoid.",
    "- Explain a non-trivial problem or design as the problem, a concrete example "
    "or short trace, then the solution and why it's needed.",
    "- When you report finished work, end with one or two lines: what you skipped "
    "or didn't check, and any risk the user must know.",
]


def test_claude_md_has_working_rules(tmp_path: Path):
    md = render(load(tmp_path))["CLAUDE.md"]
    section = md.split("## Working rules\n\n")[1].split("\n\n## ")[0]
    assert section.splitlines() == WORKING_RULES
    talk = md.split("## Communication\n\n")[1].split("\n\n## ")[0]
    assert talk.splitlines() == COMMUNICATION
    headings = ("## Principles", "## Working rules", "## Communication", "## Commands")
    order = [md.index(h) for h in headings]
    assert order == sorted(order)


def test_contributing_says_when_the_review_runs(tmp_path: Path):
    text = render(load(tmp_path))["CONTRIBUTING.md"]
    branching = text.split("## Branching\n")[1]
    assert (
        "Claude runs the principles reviewer and each changed component's full "
        "test suite before its work reaches main: a push to main, or merging a "
        "pull request. People can push by hand." in branching
    )


def test_docs_say_when_the_full_test_suite_runs(tmp_path: Path):
    at_merge = render(load(tmp_path))
    assert (
        "before your work reaches main (a push to main, or merging a pull "
        "request), run `python3 .claude/alpha/hooks/stop_checks.py tests`."
        in at_merge["CLAUDE.md"]
    )


def feature_branches(data: dict[str, Any]) -> None:
    data["git"]["branching"] = "feature-branches"


def test_feature_branches_merge_through_pull_requests(tmp_path: Path):
    out = render(load(tmp_path, feature_branches))
    branching = out["CONTRIBUTING.md"].split("## Branching\n")[1]
    assert "Feature branches: short-lived branches merged into main through " in (
        branching
    )
    assert "rebase the branch on main into small, ordered commits" in branching
    assert "--force-with-lease" in branching
    commits = out["CLAUDE.md"].split("## Commits\n")[1].split("\n## ")[0]
    assert "open a pull request into main" in commits


def test_trunk_commits_straight_to_main(tmp_path: Path):
    out = render(load(tmp_path))
    assert "Trunk-based" in out["CONTRIBUTING.md"]
    commits = out["CLAUDE.md"].split("## Commits\n")[1].split("\n## ")[0]
    assert "pull request" not in commits


def _cells(row: str) -> int:
    return row.replace("\\|", "").count("|") - 1


def test_pipes_and_line_breaks_in_answers_stay_inside_table_cells(tmp_path: Path):
    odd = "a | b\nc\u2028d\x85e\x0bf\x0cg"

    def mutate(data: dict[str, Any]) -> None:
        data["requirements"]["items"][0]["text"] = odd
        data["requirements"]["items"][0]["acceptance"] = odd
        data["architecture"]["components"][0]["responsibility"] = odd
        data["architecture"]["glossary"][0]["meaning"] = odd
        data["build"]["components"][0]["hosting"] = odd
        data["ui"]["components"][0]["library"] = odd
        data["data"]["components"][0]["storage"] = odd
        data["performance"]["components"][0]["budgets"][0]["measured_by"] = odd

    out = render(load(tmp_path, mutate))
    checked = 0
    for name, text in out.items():
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if line.startswith("|") and i and not lines[i - 1].startswith("|"):
                header = _cells(line)
                for row in lines[i + 1 :]:
                    if not row.startswith("|"):
                        break
                    assert _cells(row) == header, f"{name}: {row}"
                    checked += 1
        assert "a | b" not in text, name
    assert checked > 20


def test_claude_md_lists_each_stacks_rules_once(tmp_path: Path):
    md = render(
        load(tmp_path, lambda d: clone_component(d, "api", "worker", "worker"))
    )["CLAUDE.md"]
    section = md.split("## Stack rules\n\n")[1].split("\n## ")[0]
    assert section.splitlines() == [
        "### python (api, worker)",
        "",
        "- **python:uv-for-dependencies**: Add and remove dependencies with "
        "`uv add` and `uv remove`, never by editing the dependency lists in "
        "`pyproject.toml` or with `pip`.",
        "- **python:typed-boundaries**: Parse external input (JSON, files, "
        "environment, requests) into dataclasses or typed models at the "
        "boundary; don't pass `dict[str, Any]` inward.",
        "- **python:import-contracts**: Once a component has more than one "
        "package, list its packages and their calls with "
        "`/alpha:update architecture`; alpha renders them into import contracts, "
        "which its `structure` check runs.",
        "",
        "### typescript (web)",
        "",
        "- **typescript:top-level-imports**: Import at the top of the file only: "
        'no `await import()` and no `import("pkg").Type` in types.',
        "- **typescript:unknown-at-boundaries**: External data (JSON, request "
        "bodies, environment) enters as `unknown` and is narrowed by a schema or "
        "a type guard, never by `as`.",
        "- **typescript:pnpm-for-dependencies**: Add and remove dependencies with "
        "`pnpm add` and `pnpm remove`, and don't approve a dependency's install "
        "scripts (`pnpm approve-builds`) without asking the user.",
    ]
    headings = ("## Communication", "## Stack rules", "## Commands")
    assert [md.index(h) for h in headings] == sorted(md.index(h) for h in headings)


def test_claude_md_has_no_stack_rules_section_without_rules(tmp_path: Path):
    a = load(tmp_path)
    principles = build_principles(D, a, "0.1.0")
    for comp in principles["components"]:
        comp["rules"] = []
    md = render_docs(a, principles, facts(tmp_path), REGISTRY, {})["CLAUDE.md"]
    assert "## Stack rules" not in md
    assert "## Communication" in md and "## Commands" in md


def test_claude_md_says_how_to_run_every_check(tmp_path: Path):
    md = render(load(tmp_path))["CLAUDE.md"]
    assert "Run every check: `mise run check` (CI runs the same checks)" in md
    assert md.index("Run every check") > md.index("## Commands")
    assert md.index("Run every check") < md.index("## Definition of done")


def test_claude_md_rules_for_generators_lint_and_scanner_ignores(tmp_path: Path):
    md = render(load(tmp_path))["CLAUDE.md"]
    for line in (
        "- When you add a code generator, add a `generate` task to `mise.toml` and "
        "to the `ci` task's `depends`; CI fails when checks change tracked files.",
        "- Never disable a lint rule to pass; an exception names one path and one "
        "rule, and a row in CONTRIBUTING.md's Exceptions table names that path, "
        "the rule and the reason.",
        "- A scanner ignore (osv-scanner, betterleaks) needs a reason and a "
        "review date: in the `osv-scanner.toml` next to the lockfile it applies "
        "to, `effectiveUntil` and `reason`; in "
        "`.betterleaksignore`, a `# <reason> (review YYYY-MM-DD)` line directly "
        "above the entry.",
    ):
        assert line in md
    assert "trailing comment" not in md


def test_claude_md_points_at_the_commit_skill(tmp_path: Path):
    # The skill is user-invoked only, so this line is how Claude finds it.
    md = render(load(tmp_path))["CLAUDE.md"]
    assert "Follow the commit skill (`.claude/skills/commit/SKILL.md`" in md
    assert md.index("## Commits") < md.index("commit skill")


def test_contributing_documents_the_checks(tmp_path: Path):
    md = render(load(tmp_path))["CONTRIBUTING.md"]
    section = md[md.index("## Checks") :].split("\n## ")[0]
    assert "mise install" in section
    assert "mise run check" in section
    assert "| Check | What it checks | Runs |" in section
    rows = section.splitlines()
    assert (
        "| secrets | Secrets in the working tree (betterleaks) | pull request |" in rows
    )
    assert (
        "| typos | Spelling in code and docs (typos) | pull request, at Stop |" in rows
    )
    assert (
        "| links-online | Links to other sites still work (lychee) | weekly |" in rows
    )
    assert (
        "| vulns | Known vulnerabilities in locked dependencies (osv-scanner) "
        "| pull request, weekly |"
    ) in rows
    assert "`ci:tree` is when every CI job ends by checking" in section


def test_contributing_lists_no_data_checks_without_data(tmp_path: Path):
    md = render(load(tmp_path, cli_only))["CONTRIBUTING.md"]
    section = md[md.index("## Checks") :].split("\n## ")[0]
    assert "| typos |" in section
    assert "| migrations |" not in section and "| squawk |" not in section


def test_claude_md_points_visual_work_at_the_design_language(tmp_path: Path):
    out = render(load(tmp_path))
    md = out["CLAUDE.md"]
    assert (
        "- **One design language**: Every visual the project makes (a diagram, "
        "a chart, an image, the UI) is built from the design language in "
        "docs/alpha/design-language.md: read it before making or changing one. A "
        "visual may step outside it for a stated reason; it may not drift "
        "from it." in md
    )
    assert md.count("design-language.md") == 1


def test_R6_an_existing_doc_is_referred_to(tmp_path: Path):
    for rel in ("docs/design.md", "docs/GLOSSARY.md", "docs/deps.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("# Theirs\n")

    def existing(data: dict[str, Any]) -> None:
        data["documentation"]["existing"] = {
            "architecture": "docs/design.md",
            "glossary": "docs/GLOSSARY.md",
            "dependencies": "docs/deps.md",
        }

    a = load(tmp_path, existing)
    principles = build_principles(D, a, "0.1.0")
    out = render_docs(a, principles, facts(tmp_path), REGISTRY, {})
    spec = out["docs/alpha/specification.md"]
    assert "## Responsibilities\n\nSee [docs/design.md](../../docs/design.md)." in spec
    assert "## Contracts" not in spec
    assert "## Errors\n\nEvery error a user sees" in spec  # errors has no doc
    assert "[docs/GLOSSARY.md](../../docs/GLOSSARY.md)" in out["docs/alpha/glossary.md"]
    assert "| Term |" not in out["docs/alpha/glossary.md"]
    deps = out["docs/alpha/dependencies.md"]
    assert "[docs/deps.md](../../docs/deps.md)" in deps and "## Log" not in deps
    assert principles["dependency_log"] == "docs/deps.md"


def test_R6_a_link_to_a_doc_with_a_space_in_its_name_works(tmp_path: Path):
    doc = "docs/our own.md"
    (tmp_path / "docs").mkdir()
    (tmp_path / doc).write_text("# Theirs\n")

    def existing(data: dict[str, Any]) -> None:
        keys = ("requirements", "glossary", "dependencies", "ui")
        data["documentation"]["existing"] = dict.fromkeys(keys, doc)
        data["areas"]["ui"] = "open"
        del data["ui"]

    out = render(load(tmp_path, existing))
    link = f"[{doc}](<../../{doc}>)"
    assert out["docs/alpha/specification.md"].count(link) == 2
    assert link in out["docs/alpha/glossary.md"]
    assert link in out["docs/alpha/dependencies.md"]


@pytest.mark.parametrize("items", ["none", "saved"])
def test_R6_linked_requirements_render_as_a_link(tmp_path: Path, items: str):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/specification.md").write_text("# Theirs\n")

    def linked(data: dict[str, Any]) -> None:
        data["documentation"]["existing"] = {"requirements": "docs/specification.md"}
        if items == "none":
            data["requirements"]["items"] = []

    out = render(load(tmp_path, linked))
    spec = out["docs/alpha/specification.md"]
    link = "See [docs/specification.md](../../docs/specification.md)."
    assert f"## Requirements\n\n{link}\n\n## " in spec
    assert "Acceptance check |" not in spec and "None yet" not in spec
    assert "Journalists and fact-checkers" in spec  # target users stay
    assert "each check in docs/specification.md traces" in out["CONTRIBUTING.md"]


def test_open_requirements_name_the_projects_own_doc(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/specification.md").write_text("# Theirs\n")

    def still_open(data: dict[str, Any]) -> None:
        data["documentation"]["existing"] = {"requirements": "docs/specification.md"}
        data["areas"]["requirements"] = "open"
        del data["requirements"]

    spec = render(load(tmp_path, still_open))["docs/alpha/specification.md"]
    assert "## Requirements\n\nNot settled yet" in spec
    assert "so far in [docs/specification.md](../../docs/specification.md)" in spec


def test_an_existing_doc_must_be_there(tmp_path: Path):
    def missing(data: dict[str, Any]) -> None:
        data["documentation"]["existing"] = {"architecture": "docs/nope.md"}

    with pytest.raises(AnswersError, match=r"existing\.architecture: docs/nope\.md"):
        load(tmp_path, missing)


def test_R6_a_linked_doc_is_the_projects_own(tmp_path: Path):
    """A file alpha writes would link to itself; one the repo had before alpha
    is the user's."""
    a = load(tmp_path)
    step = Step(
        "p4-b", "P4", "Step", "Why.", None, (), (), (), "not_started", None, None
    )
    written = set(render(dataclasses.replace(a, steps=(step,))))
    assert written == RENDERED_DOCS
    for doc in RENDERED_DOCS:
        path = tmp_path / doc
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Ours\n")

        def link(data: dict[str, Any], doc: str = doc) -> None:
            data["documentation"]["existing"] = {"architecture": doc}

        def record(*preexisting: str) -> None:
            installed = Installed("3.0.0", TODAY, (), preexisting, ())
            write_installed(tmp_path, installed)

        (tmp_path / INSTALLED_JSON).unlink(missing_ok=True)
        load(tmp_path, link)
        record(doc)
        load(tmp_path, link)
        record()
        with pytest.raises(AnswersError, match=rf"architecture: alpha writes {doc}"):
            load(tmp_path, link)


def test_R6_root_docs_are_generated(tmp_path: Path):
    out = render(load(tmp_path))
    readme = out["README.md"]
    assert readme.startswith("# Pico Trust\n\nHide short trust signals")
    assert "## Setup, test and run" in readme
    for setup, test in (("uv sync", "uv run pytest"), ("pnpm install", "vitest")):
        assert setup in readme and test in readme
    assert "# run: add the command once the entry point exists" in readme
    assert out["LICENSE"].startswith("MIT License")
    assert out["CLAUDE.md"].startswith("# Pico Trust")


def test_R35_docs_name_the_not_code_folders(tmp_path: Path):
    plain = render(load(tmp_path / "plain"))
    assert "Not code" not in plain["CLAUDE.md"]
    assert "Not code" not in plain["CONTRIBUTING.md"]

    def with_not_code(data: dict[str, Any]) -> None:
        data["not_code"] = ["examples", "fixtures"]

    out = render(load(tmp_path / "with", with_not_code))
    commands = out["CLAUDE.md"].split("## Commands")[1].split("\n## ")[0]
    components = out["CONTRIBUTING.md"].split("## Components\n")[1].split("\n## ")[0]
    for section in (commands, components):
        line = next(x for x in section.splitlines() if x.startswith("Not code:"))
        assert "`examples/`, `fixtures/`" in line
        assert "principles review" in line and "secrets" in line
        assert "duplication" in line and "dead-code" in line


def test_F16_claude_md_says_to_review_in_parts(tmp_path: Path):
    md = render(load(tmp_path))["CLAUDE.md"]
    rule = next(
        line
        for line in md.splitlines()
        if line.startswith("- Run the principles-reviewer agent")
    )
    assert "`python3 .claude/alpha/hooks/review.py parts`" in rule
    assert "one principles-reviewer per part" in rule
    assert "`Review part 2 of 3.`" in rule and "`all parts recorded`" in rule
