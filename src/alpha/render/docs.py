from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from string import Template
from typing import Any

from alpha.answers import (
    CHECKED_BY_REVIEW,
    DESIGN_LANGUAGE_DOC,
    Answers,
    Component,
    Documentation,
    Identity,
)
from alpha.core_areas import has_contracts
from alpha.recipes import OPTIONAL_COMMANDS
from alpha.registry import Registry
from alpha.render import area_docs
from alpha.render.ci import WORKFLOW, diff_coverage_gated
from alpha.render.markdown import row
from alpha.repo_checks import CI_STEPS, Check, repo_checks

LICENSES_DIR = Path(__file__).resolve().parents[1] / "licenses"
_STEPS = ("setup", "test", "lint", "format", "format_check", "typecheck", "structure")
_WORKING_RULES = (
    "- Read the parts of docs/alpha/specification.md and CONTRIBUTING.md that bear "
    "on a change before making it.",
    "- Record decisions by the decision skill; what the product does and a changed "
    "principle need the user's yes.",
    "- Read a file in full before editing it. Look up a dependency's API in its "
    "source or types.",
    "- Ask before removing code or behavior that looks intentional.",
    "- Stage only your own files, by path; never stash or reset others' changes.",
    "- Run `/alpha:hooks-off` or `/alpha:purge` only when the user asks.",
    "- Before a push to main or a merge, run "
    "`python3 .claude/alpha/hooks/stop_checks.py tests`, then "
    "`python3 .claude/alpha/hooks/review.py parts` and one principles-reviewer per "
    "part it lists (`Review part 2 of 3.`).",
)
_GENERATOR_RULE = (
    "- A code generator gets a `generate` task in `mise.toml`, in the `ci` task's "
    "`depends`"
)
_GENERATOR_WITHOUT_CI = "; commit what it writes with the change"
_SCANNER_RULE = "- A scanner ignore needs a reason and a review date."
_COMMUNICATION = (
    "- Answer a question before acting on it.",
    "- On feedback or a review, say first whether you agree, then what you changed.",
    "- Be concise: plain technical prose, no filler, no emojis; define jargon.",
    "- Explain a problem or design as the problem, an example, then the solution.",
    "- End a report of finished work with what you skipped and any risk.",
)
_BRANCHING = {
    "trunk": "Small commits straight to the main branch, each leaving the checks "
    "green.",
    "feature-branches": "Short-lived branches merged into main through pull "
    "requests. Rebase on main into small, ordered commits and push with "
    "--force-with-lease; the hooks block a plain --force and any rewrite of main.",
}


@dataclass(frozen=True)
class Facts:
    """What a render reads from the project and the day. `logged` holds the date
    of each (dependency, component) row of the dependency log, and `locked`, per
    component, the version its lock holds of each dependency its recipe's
    dependency_tools names (apply.locked_versions)."""

    root: Path
    year: int
    today: date
    logged: Mapping[tuple[str, str], date]
    locked: Mapping[str, Mapping[str, str]]


@dataclass(frozen=True)
class _ComponentTools:
    """A component's tools, each with why it has it, and its commands without
    a baseline's ratchet."""

    why: dict[str, str]
    commands: dict[str, str]


def _identity(a: Answers) -> Identity:
    assert a.identity is not None
    return a.identity


def _traits(c: Component) -> str:
    names = [k for k, v in vars(c.traits).items() if v]
    return ", ".join(names) or "none"


def _license(a: Answers, facts: Facts) -> str:
    ident = _identity(a)
    if ident.license_file is not None:
        return (facts.root / ident.license_file).read_bytes().decode("utf-8")
    if ident.license == "Proprietary":
        return (
            f"Copyright (c) {facts.year} {ident.copyright_holder}. "
            "All rights reserved.\n"
        )
    text = (LICENSES_DIR / f"{ident.license}.txt").read_text()
    return Template(text).safe_substitute(
        year=facts.year, holder=ident.copyright_holder
    )


def _documentation(a: Answers) -> Documentation:
    assert a.documentation is not None
    return a.documentation


def _external(docs: Documentation) -> str:
    if docs.external == "readme":
        return "User-facing documentation lives in README.md."
    if docs.external == "folder":
        return f"User-facing documentation lives in `{docs.external_path}/`."
    if docs.external == "elsewhere":
        return (
            "User-facing documentation lives outside this repository: "
            f"{docs.external_location}."
        )
    return "There is no user-facing documentation."


def _docs_section(docs: Documentation) -> list[str]:
    lines = [
        "## Documentation",
        "",
        "alpha's docs live in `docs/alpha/`. " + _external(docs),
        "",
    ]
    if docs.mappings:
        lines += ["| When these change | Update |", "|---|---|"]
        lines += [
            row(_ticked(list(m.paths)), _ticked(list(m.docs))) for m in docs.mappings
        ]
        lines += [
            "",
            "The Stop hook blocks a change to these paths without its docs.",
            "",
        ]
    return lines


def _build_section(a: Answers) -> list[str]:
    assert a.build is not None
    lines = ["## Build, CI and hosting", "", "### CI", ""]
    if a.build.ci == "none":
        lines.append("No CI: see build-hosting-upfront under Overrides below.")
    else:
        lines.append(
            f"GitHub Actions runs `{WORKFLOW}` on every push to main and every "
            "pull request, one job per component."
        )
    lines += ["", "### Artifacts and hosting", "", "| Component | Artifact | Hosting |"]
    lines.append("|---|---|---|")
    lines += [row(t.name, t.artifact, t.hosting or "-") for t in a.build.components]
    lines += ["", "### Environments", ""]
    if a.build.environments:
        lines += [f"- {env}" for env in a.build.environments]
    else:
        lines.append("None: nothing is deployed.")
    return lines


def _ticked(globs: list[str]) -> str:
    return ", ".join(f"`{g}`" for g in globs)


def _not_code(a: Answers) -> list[str]:
    if not a.not_code:
        return []
    folders = ", ".join(f"`{f}/`" for f in a.not_code)
    return [
        f"Not code: {folders}: examples, fixtures and reference data. No format, "
        "lint, duplication, dead-code, test or docs rule and no principles review "
        "applies there; the secrets scan and the repository's text checks (spelling, "
        "Markdown, links) still do.",
        "",
    ]


def _command_table(c: Component, comp: dict[str, Any]) -> list[str]:
    commands: dict[str, str] = comp["commands"]
    rows = [
        f"### {c.name} ({c.stack}, `{c.path}/`)",
        "",
        "| Step | Command |",
        "|---|---|",
    ]
    rows += [
        row(s, f"`{commands[s]}`")
        for s in _STEPS
        if commands.get(s) or s not in OPTIONAL_COMMANDS
    ]
    run = commands["run"]
    rows.append(
        row("run", f"`{run}`") if run else "| run | add when the entry point exists |"
    )
    return rows


def _stack_rules(principles: dict[str, Any]) -> list[str]:
    by_stack: dict[str, list[dict[str, Any]]] = {}
    for comp in principles["components"]:
        by_stack.setdefault(comp["stack"], []).append(comp)
    lines: list[str] = []
    for stack, comps in by_stack.items():
        rules: list[dict[str, str]] = comps[0]["rules"]
        if rules:
            names = ", ".join(c["name"] for c in comps)
            lines += [f"### {stack} ({names})", ""]
            lines += [f"- **{r['id']}**: {r['rule']}" for r in rules] + [""]
    if not lines:
        return []
    return ["## Stack rules", "", *lines]


def _claude_md(a: Answers, principles: dict[str, Any]) -> str:
    ident = _identity(a)
    assert a.git is not None
    has_ci = a.build is not None and a.build.ci != "none"
    lines = [f"# {ident.name}", "", ident.value_proposition, "", "## Principles", ""]
    lines += [
        f"- **{p['title']}**: {p['statement']}"
        + (" (overridden: see CONTRIBUTING.md, Overrides)" if p["override"] else "")
        for p in principles["principles"]
        if p["active"]
    ]
    lines += [
        "",
        "`docs/alpha/principles.toml` holds their parameters and overrides.",
        "",
        "## Working rules",
        "",
        *_WORKING_RULES,
        _GENERATOR_RULE + ("." if has_ci else f"{_GENERATOR_WITHOUT_CI}."),
        _SCANNER_RULE,
        "",
        "## Communication",
        "",
        *_COMMUNICATION,
        "",
        *_stack_rules(principles),
        "## Commands",
        "",
    ]
    for comp in principles["components"]:
        c = next(x for x in a.components if x.name == comp["name"])
        lines += _command_table(c, comp) + [""]
    lines += _not_code(a)
    scopes = ", ".join([*a.git.scopes, "or another area it touches"])
    lines += [
        "Run every check: `mise run check`.",
        "",
        "## Commits",
        "",
        "Follow the commit skill (`.claude/skills/commit/SKILL.md`): "
        f"{a.git.convention} commits, "
        f"scopes {scopes if a.git.scopes else 'any'}; "
        "the commit-msg hook checks the form, not the scope."
        + (
            " Work on a branch and open a pull request into main."
            if a.git.branching == "feature-branches"
            else ""
        ),
        "",
        "## Docs",
        "",
        "- [Principles](docs/alpha/principles.toml)",
        "- [Specification](docs/alpha/specification.md)",
        "- [Contributing](CONTRIBUTING.md)",
        "- [Dependencies](docs/alpha/dependencies.md)",
    ]
    docs = _documentation(a)
    if docs.external == "folder":
        lines.append(f"- User guide: `{docs.external_path}/`")
    if area_docs.glossary(a, principles) is not None:
        lines.append("- [Glossary](docs/alpha/glossary.md)")
    if area_docs.changelog(a) is not None:
        lines.append("- [Changelog](CHANGELOG.md)")
    if area_docs.adoption_doc(a) is not None:
        lines.append("- [Compliance plan](docs/alpha/adoption.md)")
    return "\n".join(lines) + "\n"


def _readme(a: Answers, principles: dict[str, Any]) -> str:
    ident = _identity(a)
    lines = [
        f"# {ident.name}",
        "",
        ident.value_proposition,
        "",
        "## Setup, test and run",
        "",
    ]
    for comp in principles["components"]:
        cmds = comp["commands"]
        run = cmds["run"] or "# run: add the command once the entry point exists"
        lines += [
            f"### {comp['name']} (`{comp['path']}/`)",
            "",
            "```sh",
            f"cd {comp['path']}",
            cmds["setup"],
            cmds["test"],
            run,
            "```",
            "",
        ]
    lines += ["See [CONTRIBUTING.md](CONTRIBUTING.md) before your first commit."]
    return "\n".join(lines) + "\n"


_RUNS = {"pr": "pull request", "schedule": "weekly", "stop": "at Stop"}


def _check_row(c: Check) -> str:
    what = c.description + (f" ({c.tool})" if c.tool else "")
    return row(c.id, what, ", ".join(t for run, t in _RUNS.items() if run in c.runs))


def _coverage_diff(a: Answers, principles: dict[str, Any]) -> list[str]:
    """How to run `ci:diff-coverage` locally, when a component has the gate."""
    gated = [
        f"`{c['name']}`"
        for c in principles["components"]
        if diff_coverage_gated(a.book().get(c["stack"]), principles["testing"])
    ]
    if not gated:
        return []
    return [
        "`mise run coverage:diff` checks locally what `ci:diff-coverage` checks, "
        "against origin/main: it runs the coverage of each component the gate "
        f"covers ({', '.join(gated)}), then diff-cover on the changed lines. "
        "diff-cover is pinned in `mise.toml`, with the uv that mise installs it with.",
        "",
    ]


CHAINED_COMMIT_MSG = 'sh .claude/alpha/githooks/commit-msg "$1"'
CHAIN_BEGIN = "# alpha:begin"
CHAIN_END = "# alpha:end"


def _workflow_section(a: Answers) -> list[str]:
    """How alpha runs the project. Every line names an /alpha: command, so
    purge's line remover takes the whole section out."""
    install = (
        "- `/alpha:install` adopted this repo; run again, it carries out the next "
        "step of `docs/alpha/adoption.md` while one is left."
        if a.steps
        else "- `/alpha:install` set up this process."
    )
    return [
        "## Working with alpha",
        "",
        install,
        "- `/alpha:update [request]` updates alpha's files, changes an answer or "
        "settles a product area.",
        "- `/alpha:do <task>` works a task straight away.",
        "- `/alpha:brainstorm <task>` specs it first; `/alpha:plan`, then "
        "`/alpha:execute` or `/alpha:autopilot`, build it.",
        "- `/alpha:hooks-off` switches the hooks off, `/alpha:install` back on; "
        "`/alpha:purge` removes alpha.",
    ]


def _contributing(
    a: Answers,
    principles: dict[str, Any],
    checks: list[Check],
    component_tools: Mapping[str, _ComponentTools],
) -> str:
    assert a.git is not None
    git = principles["git"]
    branching = _BRANCHING.get(a.git.branching, f"Branching model: {a.git.branching}.")
    lines = ["# Contributing", "", *_workflow_section(a), "", "## One-time setup", ""]
    if git.get("hooks") == "chain":
        lines += [
            "The project's own git hook manager runs alpha's commit check "
            "(`.claude/alpha/githooks/commit-msg`): its commit-msg hook must call it, "
            "between the lines that mark it as alpha's:",
            "",
            "```sh",
            CHAIN_BEGIN,
            CHAINED_COMMIT_MSG,
            CHAIN_END,
            "```",
        ]
    else:
        lines += ["```sh", "git config core.hooksPath .claude/alpha/githooks", "```"]
    lines += ["", "Then set up each component:", ""]
    lines += [
        f"- `{c['name']}`: `cd {c['path']} && {c['commands']['setup']}`"
        for c in principles["components"]
    ]
    lines += ["", *_components_section(a, principles, component_tools)]
    lines += [
        "",
        "## Checks",
        "",
        "```sh",
        "mise install",
        "mise run check",
        "```",
        "",
        "`mise run check` runs every component's checks and the repository checks "
        "below, but for those that run only weekly.",
        "",
        "In `docs/alpha/principles.toml`, `ci:<check>` names a row; "
        + ", ".join(f"`ci:{k}` {v}" for k, v in CI_STEPS.items())
        + ".",
        "",
        "| Check | What it checks | Runs |",
        "|---|---|---|",
        *(_check_row(c) for c in checks),
        "",
        *_coverage_diff(a, principles),
        "## Commit convention",
        "",
        f"{a.git.convention.capitalize()} commits: `type(scope): description`.",
        "",
        "- Types: " + ", ".join(f"`{t}`" for t in git["types"]),
        "- Scopes: "
        + ", ".join(
            [*(f"`{s}`" for s in git["scopes"]), "or another area the commit touches"]
        ),
        "- Description: at most 50 characters, imperative, no trailing period; body "
        "lines wrap at 72.",
        "",
        *area_docs.testing_section(a, principles),
        *_docs_section(_documentation(a)),
        "## Branching",
        "",
        branching,
        "",
        *_build_section(a),
        "",
        *area_docs.releases_section(a),
        "",
        *area_docs.security_section(a, principles),
        "",
        *area_docs.data_rules_sections(a, principles),
        *_overrides_section(a),
        *EXCEPTIONS_SECTION,
    ]
    return "\n".join(lines).rstrip("\n") + "\n"


def _test_shown(test: str) -> str:
    if test in ("", CHECKED_BY_REVIEW):
        return test or "planned"
    return ", ".join(f"`{path.strip()}`" for path in test.split(","))


def _specification(a: Answers) -> str:
    """What the product does, in one file; full-track tasks add their own specs
    in docs/alpha/<features|bug-fixes|refactorings|perf>/."""
    ident = _identity(a)
    req = a.requirements
    theirs = area_docs.linked_doc(a, "requirements")
    lines = [
        f"# {ident.name}: specification",
        "",
        "## Value proposition",
        "",
        ident.value_proposition,
        "",
        "## Target users",
        "",
        req.target_users if req else area_docs.not_settled("requirements"),
        "",
        "## Requirements",
        "",
    ]
    if theirs:
        lines.append(area_docs.see(theirs))
    elif req and req.items:
        lines += [
            "| ID | Requirement | Acceptance check | Test |",
            "|---|---|---|---|",
        ]
        lines += [
            row(f"{r.id} ({r.name})", r.text, r.acceptance, _test_shown(r.test))
            for r in req.items
        ]
    elif req:
        lines.append(
            "None yet: `/alpha:update requirements` adds them, with their "
            "acceptance checks."
        )
    else:
        lines.append(area_docs.not_settled("requirements"))
    open_areas = [
        (title, request)
        for area, (title, request) in area_docs.SETTLE_REQUESTS.items()
        if a.areas[area] == "open" and area_docs.could_apply(area, a)
    ]
    if open_areas:
        lines += [
            "",
            "## Not settled yet",
            "",
            "These parts of the specification stay open until you settle them. "
            "Until then their principles are off.",
            "",
        ]
        for area, (title, request) in area_docs.SETTLE_REQUESTS.items():
            if (title, request) not in open_areas:
                continue
            theirs = area_docs.existing_doc(a, area)
            documented = (
                f" (the project documents it so far in {area_docs.link(theirs)})"
                if theirs
                else ""
            )
            lines.append(f"- {title}: `{request}`{documented}")
    sections = [
        ("architecture", area_docs.architecture_section(a)),
        ("errors", area_docs.errors_section(a)),
        ("auth", area_docs.auth_section(a)),
        ("ui", area_docs.ui_section(a)),
        ("data", area_docs.data_section(a)),
        ("performance", area_docs.performance_section(a)),
        ("observability", area_docs.observability_section(a)),
    ]
    for area, section in sections:
        if section is None:
            continue
        theirs = area_docs.linked_doc(a, area)
        if theirs:
            section = [section[0], "", area_docs.see(theirs)]
        lines += ["", *section]
    return "\n".join(lines) + "\n"


def _component_tools(
    a: Answers, principles: dict[str, Any], unlisted: Mapping[str, Sequence[str]]
) -> dict[str, _ComponentTools]:
    """By component; `unlisted` holds the siblings each may not import."""
    out: dict[str, _ComponentTools] = {}
    for c in principles["components"]:
        recipe = a.book().get(c["stack"])
        why, commands = dict(recipe.why), dict(recipe.commands)
        if c.get("workspace") and recipe.workspace is not None:
            why.update(recipe.workspace.why)
            commands.update(recipe.workspace.commands)
        if c["name"] in unlisted and recipe.component_edges is not None:
            why.update(recipe.component_edges.why)
            commands = recipe.component_edges.added_to(commands, c, unlisted[c["name"]])
        out[c["name"]] = _ComponentTools(why, commands)
    return out


def _components_section(
    a: Answers,
    principles: dict[str, Any],
    component_tools: Mapping[str, _ComponentTools],
) -> list[str]:
    members = [c for c in principles["components"] if c.get("workspace")]
    lines = [
        "## Components",
        "",
        f"Layout: {a.layout}.",
        "",
        "| Name | Path | Kind | Stack | Traits |",
        "|---|---|---|---|---|",
    ]
    lines += [row(c.name, c.path, c.kind, c.stack, _traits(c)) for c in a.components]
    if not a.components_talk:
        talk = "Components do not communicate with each other."
    elif has_contracts(a.architecture, a.components_talk):
        talk = "Components communicate with each other; keep their contract explicit."
    elif a.workspace is False:
        talk = "Components of one stack call each other without a contract."
    else:
        talk = "Components of one stack communicate by importing each other."
    lines += ["", talk, "", *_not_code(a), "### Tool choices", ""]
    book = a.book()
    for stack in dict.fromkeys(c.stack for c in a.components):
        recipe = book.get(stack)
        used = [component_tools[c.name] for c in a.components if c.stack == stack]
        names = ", ".join(dict.fromkeys(tool for u in used for tool in u.why))
        names = names or "the stack's own toolchain"
        shared = [
            f"`{f}`" for c in members if c["stack"] == stack for f in c["workspace"]
        ]
        commands = [
            command
            for s in _STEPS
            for command in dict.fromkeys(u.commands.get(s) for u in used)
            if command
        ]
        line = f"- {stack}: {names}. Commands: "
        line += ", ".join(f"`{c}`" for c in commands)
        if shared:
            line += (
                ". Its components form one workspace at the repository root "
                f"({', '.join(dict.fromkeys(shared))}, one lockfile); each "
                "command covers the component it runs in"
            )
        if not recipe.proven:
            line += " (less proven: recipe drafted for this project)"
        lines.append(line)
    return lines


def _dependencies(
    a: Answers, facts: Facts, component_tools: Mapping[str, _ComponentTools]
) -> str:
    theirs = area_docs.existing_doc(a, "dependencies")
    if theirs is not None:
        return (
            "# Dependencies\n\nThis project logs each dependency it adds, with the "
            f"reason, in {area_docs.link(theirs)}.\n"
        )
    lines = [
        "# Dependencies",
        "",
        *area_docs.dependency_policy(a),
        "## Log",
        "",
        "| Dependency | Component | Why | Added |",
        "|---|---|---|---|",
    ]
    for c in a.components:
        recipe = a.book().get(c.stack)
        unlocked = {
            t.tool
            for dependency, t in recipe.dependency_tools.items()
            if dependency not in facts.locked.get(c.name, {})
        }
        lines += [
            row(
                tool,
                c.name,
                why,
                facts.logged.get((tool, c.name), facts.today).isoformat(),
            )
            for tool, why in component_tools[c.name].why.items()
            if tool not in unlocked
        ]
    return "\n".join(lines) + "\n"


def _overrides_section(a: Answers) -> list[str]:
    """Each principle the project tightened, loosened or dropped, with the
    reason the principles require."""
    if not a.overrides:
        return []
    lines = [
        "## Overrides",
        "",
        "| Principle | Change | Scope | Reason |",
        "|---|---|---|---|",
    ]
    lines += [row(o.principle, o.change, o.scope, o.reason or "-") for o in a.overrides]
    return [*lines, ""]


# Agents add rows under the header by hand; alpha update keeps them.
EXCEPTIONS_SECTION = (
    "## Exceptions",
    "",
    "A check skipped or loosened in one place, or a baseline loosened, needs a row "
    "here naming the path and the check, with the reason; the checks look for it.",
    "",
    "| Path | Check | Reason |",
    "|---|---|---|",
)


def render_docs(
    a: Answers,
    principles: dict[str, Any],
    facts: Facts,
    registry: Registry,
    unlisted: Mapping[str, Sequence[str]],
) -> dict[str, str]:
    checks = repo_checks(a, principles, registry)
    component_tools = _component_tools(a, principles, unlisted)
    out = {
        "README.md": _readme(a, principles),
        "LICENSE": _license(a, facts),
        "CONTRIBUTING.md": _contributing(a, principles, checks, component_tools),
        "CLAUDE.md": _claude_md(a, principles),
        "docs/alpha/specification.md": _specification(a),
        "docs/alpha/dependencies.md": _dependencies(a, facts, component_tools),
    }
    optional = {
        DESIGN_LANGUAGE_DOC: area_docs.design_language_doc(a),
        "CHANGELOG.md": area_docs.changelog(a),
        "docs/alpha/adoption.md": area_docs.adoption_doc(a),
    }
    out.update({path: text for path, text in optional.items() if text is not None})
    glossary = area_docs.glossary(a, principles)
    if glossary is not None:
        out["docs/alpha/glossary.md"] = glossary
    return out
