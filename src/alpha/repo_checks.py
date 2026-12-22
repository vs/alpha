"""Repository checks: tools that look at the whole repo, not one component.

Built from the answers, recorded in docs/alpha/principles.toml (all but the scheduled
ones) and pinned in the project's root mise.toml.
"""

import posixpath
import shlex
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from alpha.baseline import Baseline, ratchet_command
from alpha.registry import Pin, Registry, RegistryError

if TYPE_CHECKING:  # answers imports the CI renderer, which imports this module
    from alpha.answers import Answers

# At Stop, in CI on a pull request, in CI on the weekly schedule.
Runs = Literal["stop", "pr", "schedule"]

BETTERLEAKS_CONFIG = ".betterleaks.toml"  # rendered by alpha.render.tooling
_MIGRATIONS = "python3 .claude/alpha/checks/diff_checks.py immutable-migrations"
_SQUAWK = "python3 .claude/alpha/checks/diff_checks.py squawk"
_DUPLICATION = "python3 .claude/alpha/checks/diff_checks.py duplication"
_REVIEW_DATES = "python3 .claude/alpha/checks/review_dates.py"
_BASELINES = "python3 .claude/alpha/checks/diff_checks.py baselines"
_SECRET_SCAN = "python3 .claude/alpha/checks/secret_scan.py"
DEAD_CODE = "dead-code"
PALETTE = "palette"
_PALETTE = "python3 .claude/alpha/checks/palette.py"
CONSISTENCY = "consistency"
# alpha's own check, so its baseline lives here rather than in a registry pin.
CONSISTENCY_BASELINE = Baseline(
    command="python3 .claude/alpha/checks/consistency.py",
    pattern=r"^(?P<file>[^:\n]+):\d+: consistency/(?P<rule>[\w-]+):",
)
# Exact pins never fall behind their own request, so compare against the
# newest release (--bump), and only for the project's tools (--no-global).
TOOLCHAIN = "toolchain"  # CI runs it as its own step, after the weekly scans
TOOLCHAIN_FIX = (
    "Pinned tools have newer releases: run mise upgrade --bump --no-global "
    "and commit mise.toml (then rerun the checks)"
)
_TOOLCHAIN = (
    "mise outdated --no-global --bump --json | python3 -c "
    '"import json,sys; d=json.load(sys.stdin); print(json.dumps(d, indent=2)); '
    f"d and print('{TOOLCHAIN_FIX}'); "
    'sys.exit(1 if d else 0)"'
)


@dataclass(frozen=True)
class Check:
    """A check: what it runs and where, when it runs, and how a baseline reads
    its findings."""

    id: str
    scope: Literal["component", "repository"]
    command: str  # through the ratchet when the check is baselined
    folder: str  # where the command runs, relative to the project root
    runs: frozenset[Runs]
    reader: Baseline | None  # how its findings read; None: it can't be baselined
    unbaselined: str = ""  # why it can't be baselined
    globs: tuple[str, ...] = ()  # paths whose change makes the Stop hook run it
    tool: str | None = None  # the registry id of the tool mise installs for it
    description: str = ""  # what it checks, for CONTRIBUTING.md


@dataclass(frozen=True)
class Listed:
    """A repository check's fields that no answer changes."""

    runs: frozenset[Runs]
    description: str
    tool: str | None = None
    globs: tuple[str, ...] = ()
    unbaselined: str = ""
    reader: Baseline | None = None  # alpha's own check's; a tool's is its pin's


_PR: frozenset[Runs] = frozenset({"pr"})
_STOP_PR: frozenset[Runs] = frozenset({"stop", "pr"})
_PR_WEEKLY: frozenset[Runs] = frozenset({"pr", "schedule"})
_WEEKLY: frozenset[Runs] = frozenset({"schedule"})

# Every repository check, in the order mise, CI and CONTRIBUTING.md list them.
CATALOG: dict[str, Listed] = {
    "actions": Listed(
        _STOP_PR, "GitHub Actions workflows", "jactionlint", (".github/**",)
    ),
    "secrets": Listed(
        _PR,
        "Secrets in the working tree",  # `dir` doesn't read git history
        "betterleaks",
        ("**",),
        "a secret is rotated, or a false positive goes in .betterleaksignore",
    ),
    "vulns": Listed(
        _PR_WEEKLY,
        "Known vulnerabilities in locked dependencies",
        "osv-scanner",
        unbaselined="a known vulnerability gets an osv-scanner.toml exception "
        "with a reason and a review date",
    ),
    "typos": Listed(_STOP_PR, "Spelling in code and docs", "typos", ("**",)),
    "markdown": Listed(_STOP_PR, "Markdown style", "rumdl", ("**/*.md",)),
    "links": Listed(_STOP_PR, "Relative links in docs resolve", "lychee", ("**/*.md",)),
    "links-online": Listed(
        _WEEKLY,
        "Links to other sites still work",
        "lychee",
        unbaselined="it runs on the schedule only; baseline `links` instead",
    ),
    "agent-config": Listed(
        _STOP_PR,
        "CLAUDE.md and .claude/ configuration",
        "agnix",
        ("CLAUDE.md", ".claude/**"),
    ),
    CONSISTENCY: Listed(
        _STOP_PR,
        "Exceptions rows, opt-outs, claimed enforcement, the docs map, "
        "citations, the glossary's words and requirement ids match the code",
        globs=("**",),
        reader=CONSISTENCY_BASELINE,
    ),
    "migrations": Listed(
        _PR,
        "Committed migrations are not edited",
        unbaselined="it checks only a pull request's own changes",
    ),
    "squawk": Listed(
        _PR,
        "Unsafe SQL in migrations",
        "squawk",
        unbaselined="it checks only a pull request's own migrations",
    ),
    "duplication": Listed(
        _PR,
        "A pull request adds no copy of a block of code",
        "jscpd",
        unbaselined="it checks only a pull request's own clones",
    ),
    DEAD_CODE: Listed(
        _PR, "No unused Python function, no code that never runs", "vulture"
    ),
    PALETTE: Listed(
        _STOP_PR,
        "Colors in diagrams, SVG and stylesheets come from the design "
        "language's palette",
        unbaselined='set design_language.palette_check to "advise" while legacy '
        "colors remain",
    ),
    "review-dates": Listed(
        _PR_WEEKLY,
        "Scanner ignores past their review date",
        unbaselined="a lapsed scanner ignore is reviewed, not baselined",
    ),
    TOOLCHAIN: Listed(
        _WEEKLY,
        "Pinned tools that have a newer release",
        unbaselined="an outdated tool is upgraded, not baselined",
    ),
    "baselines": Listed(
        _PR,
        "Baselines only shrink",
        unbaselined="it is the check that keeps baselines from growing",
    ),
}

# CI steps that aren't repository checks, which `checked_by` names as
# `ci:<step>`. The other `ci:` names are repository check ids.
CI_STEPS = {
    "tree": "every CI job ends by checking that the checks left the tree unchanged",
    "diff-coverage": (
        "a pull request's job fails when its tests cover less of the changed "
        "lines than `testing.diff_coverage`"
    ),
}


def _pin(registry: Registry, tool: str) -> Pin:
    pin = registry.tool(tool).pin
    if pin is None:
        raise RegistryError(
            f"Tool {tool!r} has no [tools.{tool}.pin] in registry/tools.toml, so "
            "alpha can't run it as a repository check. Add the pin (mise spec, "
            "version, command, fails_with) after verifying it."
        )
    return pin


def _without_offline(command: str) -> str:
    return " ".join(part for part in command.split() if part != "--offline")


def has_python(components: list[dict[str, Any]]) -> bool:
    """Whether one of the principles file's components holds Python code."""
    return any(g.endswith(".py") for c in components for g in c["source_globs"])


def repo_checks(
    a: "Answers", principles: dict[str, Any], registry: Registry
) -> list[Check]:
    """The project's repository checks, in the catalog's order."""
    lychee = _pin(registry, "lychee").command
    # secret_scan passes only the files git doesn't ignore: local secrets
    # belong in .env files. The config skips the lockfiles.
    betterleaks = _pin(registry, "betterleaks").command
    commands = {
        "secrets": f"{_SECRET_SCAN} {betterleaks} --config {BETTERLEAKS_CONFIG}",
        "typos": _pin(registry, "typos").command,
        "markdown": _pin(registry, "rumdl").command,
        "links": lychee,
        "links-online": _without_offline(lychee),
        "agent-config": _pin(registry, "agnix").command,
        CONSISTENCY: CONSISTENCY_BASELINE.command,
        "duplication": _DUPLICATION,
        "review-dates": _REVIEW_DATES,
        TOOLCHAIN: _TOOLCHAIN,
    }
    globs: dict[str, tuple[str, ...]] = {}
    if a.build is not None and a.build.ci == "github-actions":
        commands["actions"] = _pin(registry, "jactionlint").command
    lockfiles = tuple(
        dict.fromkeys(lock for c in principles["components"] for lock in c["lockfiles"])
    )
    if lockfiles:
        # osv-scanner applies the .gitignore of an enclosing repo, so a walk
        # finds nothing in a worktree under an ignored folder
        # (.claude/worktrees/). The pin scans with --no-ignore and without -r:
        # only the lockfiles' own folders, never the ignored ones below them.
        folders = dict.fromkeys(posixpath.dirname(lock) or "." for lock in lockfiles)
        osv = _pin(registry, "osv-scanner").command
        commands["vulns"] = f"{osv} {shlex.join(folders)}"
        globs["vulns"] = lockfiles
    if has_python(principles["components"]):
        commands[DEAD_CODE] = _pin(registry, "vulture").command
    data = principles["data"]
    if data["migration_paths"]:
        commands["migrations"] = _MIGRATIONS
    if data["squawk_paths"]:
        _pin(registry, "squawk")  # mise installs it, so it needs a pin
        commands["squawk"] = _SQUAWK
    visuals: dict[str, Any] = principles.get("visuals", {})
    if visuals.get("palette_check") == "enforce":
        commands[PALETTE] = _PALETTE
        globs[PALETTE] = tuple(visuals["palette_files"])
    if a.baselines:
        commands["baselines"] = _BASELINES
    return [
        _check(check, commands[check], globs.get(check), registry, a.baselines)
        for check in CATALOG
        if check in commands
    ]


def _check(
    check: str,
    command: str,
    globs: tuple[str, ...] | None,
    registry: Registry,
    baselined: tuple[str, ...],
) -> Check:
    listed = CATALOG[check]
    reader = listed.reader
    if listed.tool is not None and not listed.unbaselined:
        reader = _pin(registry, listed.tool).baseline
    return Check(
        id=check,
        scope="repository",
        command=ratchet_command(check) if check in baselined else command,
        folder=".",
        runs=listed.runs,
        reader=reader,
        unbaselined=listed.unbaselined,
        globs=listed.globs if globs is None else globs,
        tool=listed.tool,
        description=listed.description,
    )


def principles_entries(checks: list[Check]) -> list[dict[str, Any]]:
    """The `[[repo_checks]]` of docs/alpha/principles.toml: every check CI runs on a
    pull request, as the mise task that runs it."""
    return [
        {
            "id": c.id,
            "command": f"mise run check:{c.id}",
            "globs": list(c.globs),
            "stop": "stop" in c.runs,
        }
        for c in checks
        if "pr" in c.runs
    ]
