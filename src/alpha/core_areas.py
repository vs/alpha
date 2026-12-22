import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from typing import TYPE_CHECKING, Any

from alpha.validate import (
    NAME,
    as_list,
    boolean,
    choice,
    fail,
    get,
    obj,
    paths,
    per_component,
    relative,
    string,
    strings,
    unmatchable,
)

if TYPE_CHECKING:
    from alpha.answers import Component

CONTRACT_FORMATS: tuple[str, ...] = (
    "openapi",
    "json-schema",
    "protobuf",
    "graphql",
    "other",
    "none",
)
ERROR_FORMATS: tuple[str, ...] = (
    "problem-json",
    "message-and-exit-code",
    "user-message",
    "exceptions",
    "structured-log",
    "other",
)
TEST_LEVELS: tuple[str, ...] = ("unit", "integration", "end-to-end", "contract")
UPDATE_TOOLS: tuple[str, ...] = ("dependabot", "manual")
SCHEDULES: tuple[str, ...] = ("daily", "weekly", "monthly")
LOG_FORMATS: tuple[str, ...] = ("json", "logfmt")
CORRELATION: tuple[str, ...] = ("traceparent", "request-id", "none")
TELEMETRY: tuple[str, ...] = ("none", "opentelemetry", "other")
THEMING: tuple[str, ...] = ("light", "dark", "light-dark", "custom")
PALETTE_CHECKS: tuple[str, ...] = ("off", "advise", "enforce")
A11Y_LEVELS: tuple[str, ...] = ("WCAG 2.2 A", "WCAG 2.2 AA", "WCAG 2.2 AAA")
SCHEMES: tuple[str, ...] = ("semver", "calver", "none")
CHANGELOGS: tuple[str, ...] = ("file", "github-releases", "none")
RELEASE_SCOPES: tuple[str, ...] = ("repo", "component")


@dataclass(frozen=True)
class Package:
    """A folder of a component's code, or a Python module, by its path from
    the component, and the other packages it imports."""

    name: str
    calls: tuple[str, ...]


@dataclass(frozen=True)
class Responsibility:
    name: str
    responsibility: str
    calls: tuple[str, ...]
    packages: tuple[Package, ...] = ()


@dataclass(frozen=True)
class Contracts:
    format: str
    paths: tuple[str, ...]


@dataclass(frozen=True)
class Term:
    term: str
    meaning: str
    avoid: tuple[str, ...] = ()
    code: tuple[str, ...] = ()


@dataclass(frozen=True)
class Architecture:
    components: tuple[Responsibility, ...]
    contracts: Contracts
    glossary: tuple[Term, ...]


@dataclass(frozen=True)
class ErrorFormat:
    name: str
    format: str


@dataclass(frozen=True)
class Errors:
    components: tuple[ErrorFormat, ...]
    categories: tuple[str, ...]


@dataclass(frozen=True)
class TestPlan:
    name: str
    levels: tuple[str, ...]


@dataclass(frozen=True)
class Testing:
    components: tuple[TestPlan, ...]
    diff_coverage: int | None = None
    exhaustive: bool | None = None


@dataclass(frozen=True)
class Security:
    secret_store: str
    extra_protected: tuple[str, ...]


@dataclass(frozen=True)
class Dependencies:
    updates: str
    schedule: str
    cooldown_days: int | None = None


@dataclass(frozen=True)
class LogPlan:
    name: str
    log_format: str
    correlation: str
    telemetry: str


@dataclass(frozen=True)
class Observability:
    components: tuple[LogPlan, ...]


@dataclass(frozen=True)
class Releases:
    scheme: str
    changelog: str
    scope: str
    process: str


@dataclass(frozen=True)
class DataStore:
    name: str
    storage: str
    migration_tool: str
    migrations: tuple[str, ...]
    reversible: bool


@dataclass(frozen=True)
class MlData:
    versioning: str
    seeds: str
    tracking: str


@dataclass(frozen=True)
class Data:
    components: tuple[DataStore, ...]
    ml: MlData | None


@dataclass(frozen=True)
class Budget:
    metric: str
    limit: str
    measured_by: str


@dataclass(frozen=True)
class PerfPlan:
    name: str
    budgets: tuple[Budget, ...]


@dataclass(frozen=True)
class Performance:
    components: tuple[PerfPlan, ...]
    expected_load: str | None = None


@dataclass(frozen=True)
class Color:
    name: str
    value: str
    use: str


@dataclass(frozen=True)
class DesignLanguage:
    defined: bool
    character: str = ""
    colors: tuple[Color, ...] = ()
    typography: str = ""
    shape: str = ""
    imagery: str = ""
    diagrams: str = ""
    source: str = ""
    palette_check: str = "off"
    third_party: tuple[str, ...] = ()


@dataclass(frozen=True)
class UiPlan:
    name: str
    library: str
    tokens: str
    icons: str
    typography: str
    theming: str
    visual_regression: str


@dataclass(frozen=True)
class Ui:
    components: tuple[UiPlan, ...]


@dataclass(frozen=True)
class A11yCheck:
    name: str
    checks: str


@dataclass(frozen=True)
class Accessibility:
    level: str
    components: tuple[A11yCheck, ...]


def same_stack_calls(
    architecture: Architecture | None, stacks: Mapping[str, str]
) -> dict[str, tuple[str, ...]]:
    """Each component to the components of its own stack it calls, by the name
    of the stack: an adopted or drafted recipe is a stack of its own."""
    entries = architecture.components if architecture else ()
    calls = {
        e.name: tuple(c for c in e.calls if stacks[c] == stacks[e.name])
        for e in entries
    }
    return {name: called for name, called in calls.items() if called}


def find_cycle(calls: Mapping[str, Sequence[str]]) -> tuple[str, ...]:
    """The first cycle, from caller to callee and back to the first; empty
    when there is none."""
    try:
        TopologicalSorter(calls).prepare()
    except CycleError as e:
        # graphlib lists it from callee to caller.
        return tuple(reversed(e.args[1]))
    return ()


def has_contracts(architecture: Architecture | None, talk: bool) -> bool:
    """Whether components keep to a contract; while the architecture is open,
    whether they talk at all."""
    return talk if architecture is None else architecture.contracts.format != "none"


def _calls(
    d: Mapping[str, Any], where: str, names: Collection[str] | None, kind: str
) -> tuple[str, ...]:
    """The entry's calls, each to one of the other `names` when they're known."""
    calls = strings(d, "calls", where)
    others = sorted({*(names or ())} - {d["name"]})
    for call in calls:
        if calls.count(call) > 1:
            raise fail(f"{where}.calls", f"{call!r} is listed twice", "List it once")
        if names is not None and call not in others:
            raise fail(
                f"{where}.calls",
                f"{call!r} is not another {kind}",
                f"Use one of: {', '.join(others) or '(none)'}",
            )
    return calls


def _packages(d: Mapping[str, Any], where: str) -> tuple[Package, ...]:
    """Packages always import each other, so a cycle is refused whatever the
    `workspace` answer says of the components."""
    w = f"{where}.packages"
    raw = [obj(p, f"{w}[{i}]") for i, p in enumerate(as_list(d.get("packages", []), w))]
    names = [string(p, "name", f"{w}[{i}]") for i, p in enumerate(raw)]
    for i, name in enumerate(names):
        if unmatchable(name):
            raise fail(
                f"{w}[{i}].name",
                f"{name!r} must be a folder in the component",
                'Write its path from the component, e.g. "src/billing": no leading '
                '"/" or "./", no trailing "/", no ".." or "//"',
            )
        if names.count(name) > 1:
            raise fail(f"{w}[{i}].name", f"{name!r} is listed twice", "List it once")
        outer = next((n for n in names if name.startswith(f"{n}/")), None)
        if outer is not None:
            raise fail(
                f"{w}[{i}].name",
                f"{name!r} is inside {outer!r}",
                "List the outer package or the ones inside it, not both",
            )
    if len(names) == 1:
        raise fail(
            w,
            "lists one package, which leaves no import to check",
            'List the packages beside it too, or remove "packages"',
        )
    packages = tuple(
        Package(name, _calls(p, f"{w}[{i}]", names, "package"))
        for i, (name, p) in enumerate(zip(names, raw, strict=True))
    )
    cycle = find_cycle({p.name: p.calls for p in packages})
    if cycle:
        raise fail(
            w,
            f"{' → '.join(cycle)} is a cycle",
            "Remove one of these calls, or move what both need into a package of "
            "its own",
        )
    return packages


def _responsibilities(
    d: Mapping[str, Any], comps: "Sequence[Component] | None", talk: bool
) -> tuple[Responsibility, ...]:
    w = "architecture"
    names = None if comps is None else [c.name for c in comps]
    entries: list[Responsibility] = []
    for i, e in enumerate(as_list(get(d, "components", w), f"{w}.components")):
        ew = f"{w}.components[{i}]"
        eo = obj(e, ew)
        name = string(eo, "name", ew)
        calls = _calls(eo, ew, names, "component")
        if calls and not talk:
            raise fail(
                f"{ew}.calls",
                f"{name!r} calls {', '.join(calls)} but components_talk is false",
                "Set components_talk to true in the components area, or remove "
                "the call",
            )
        responsibility = string(eo, "responsibility", ew)
        entries.append(Responsibility(name, responsibility, calls, _packages(eo, ew)))
    if comps is not None:
        per_component(entries, comps, f"{w}.components", ("responsibility", "calls:[]"))
    if talk and not any(e.calls for e in entries):
        raise fail(
            f"{w}.components",
            "components_talk is true but no component calls another",
            "Add each component's calls, or set components_talk to false in the "
            "components area",
        )
    return tuple(entries)


def _contracts(
    raw: object,
    entries: Sequence[Responsibility],
    stacks: Mapping[str, str],
    talk: bool,
) -> Contracts:
    """`stacks` is empty while the components area is unfinished: then no call
    is known to cross stacks."""
    w = "architecture.contracts"
    d = obj(raw, w)
    fmt = choice(d, "format", w, CONTRACT_FORMATS)
    if fmt != "none":
        if not talk:
            raise fail(
                f"{w}.format",
                f"is {fmt!r} but the components don't call each other",
                'Set format to "none" and paths to []',
            )
        return Contracts(fmt, paths(d, "paths", w))
    if stacks:
        for e in entries:
            for call in e.calls:
                if stacks[e.name] != stacks[call]:
                    raise fail(
                        f"{w}.format",
                        f"is none but {e.name!r} ({stacks[e.name]}) calls {call!r} "
                        f"({stacks[call]}), a component of another stack",
                        "Pick the format their interface is defined in, e.g. "
                        "openapi, or remove the call (with no call left, set "
                        "components_talk to false in the components area)",
                    )
    if strings(d, "paths", w):
        raise fail(
            f"{w}.paths",
            "lists files but format is none",
            "Set paths to [], or format to the format of those files",
        )
    return Contracts(fmt, ())


_WORD = re.compile(r"[^\W_]+")


def _spoken(text: str) -> set[str]:
    """How the consistency check finds a term or an avoided word in prose: its
    words in any case, the last one perhaps plural."""
    words = " ".join(_WORD.findall(text.lower()))
    return {f" {words}{plural} " for plural in ("", "s", "es")} if words else set()


def _check_avoided(terms: Sequence[Term], where: str) -> None:
    """Prose that uses a term may not hold an avoided word, and an avoided word
    gives way to one term."""
    avoided: list[tuple[set[str], Term]] = []
    for i, t in enumerate(terms):
        for j, word in enumerate(t.avoid):
            at, forms = f"{where}[{i}].avoid[{j}]", _spoken(word)
            if not forms or "," in word or "`" in word:
                raise fail(
                    at,
                    f"{word!r} is not one word or phrase of prose",
                    "Write it in letters or digits, with no comma or backtick, and "
                    "each word to avoid as an entry of its own",
                )
            for other in terms:
                if any(form in use for use in _spoken(other.term) for form in forms):
                    raise fail(
                        at,
                        f"{word!r} is in the term {other.term!r}, so every use of "
                        "that term would be a finding",
                        "Leave the word out, or rename the term",
                    )
            rival = next((o for said, o in avoided if said & forms), None)
            if rival is not None:
                raise fail(
                    at,
                    f"{word!r} is avoided for {rival.term!r} already",
                    "Keep it for the one term to write instead",
                )
            avoided.append((forms, t))


def _code_names(d: Mapping[str, Any], where: str) -> tuple[str, ...]:
    names = strings(d, "code", where) if "code" in d else ()
    for i, name in enumerate(names):
        if not name.strip() or "`" in name:
            raise fail(
                f"{where}.code[{i}]",
                f"{name!r} is not a name in the code",
                "Write a function, class, type or constant the project defines, or "
                "a path, without backticks",
            )
    return names


def architecture(
    raw: object,
    comps: "Sequence[Component] | None",
    talk: bool,
    jargon: bool,
    separate: bool,
) -> Architecture:
    """`separate`: the answers say the components are services of their own,
    which may call each other in a cycle."""
    w = "architecture"
    d = obj(raw, w)
    stacks = {c.name: c.stack for c in comps or ()}
    entries = _responsibilities(d, comps, talk)
    contracts = _contracts(get(d, "contracts", w), entries, stacks, talk)

    terms: list[Term] = []
    seen: set[str] = set()
    for i, t in enumerate(as_list(get(d, "glossary", w), f"{w}.glossary")):
        tw = f"{w}.glossary[{i}]"
        to = obj(t, tw)
        term = string(to, "term", tw)
        if term.casefold() in seen:
            raise fail(f"{tw}.term", f"{term!r} is listed twice", "Keep one entry")
        seen.add(term.casefold())
        avoid = strings(to, "avoid", tw) if "avoid" in to else ()
        terms.append(Term(term, string(to, "meaning", tw), avoid, _code_names(to, tw)))
    _check_avoided(terms, f"{w}.glossary")
    if jargon and not terms:
        raise fail(
            f"{w}.glossary",
            "is empty but the domain has its own vocabulary",
            'Add the domain\'s terms, e.g. {"term": "…", "meaning": "…"}',
        )
    built = Architecture(entries, contracts, tuple(terms))
    cycle = find_cycle(same_stack_calls(built, stacks)) if stacks else ()
    if cycle and not separate:
        raise fail(
            f"{w}.components",
            f"{' → '.join(cycle)} is a cycle",
            "Remove one of these calls, move what both need into a component of "
            'its own, or set "workspace": false in the components area when these '
            "calls go over HTTP or a queue",
        )
    return built


def errors(raw: object, comps: "Sequence[Component] | None") -> Errors:
    w = "errors"
    d = obj(raw, w)
    entries: list[ErrorFormat] = []
    for i, e in enumerate(as_list(get(d, "components", w), f"{w}.components")):
        ew = f"{w}.components[{i}]"
        eo = obj(e, ew)
        entries.append(
            ErrorFormat(string(eo, "name", ew), choice(eo, "format", ew, ERROR_FORMATS))
        )
    if comps is not None:
        per_component(entries, comps, f"{w}.components", ("format",))
    categories = strings(d, "categories", w)
    if not categories:
        raise fail(
            f"{w}.categories",
            "is empty",
            'List the kinds of error, e.g. ["validation", "internal"]',
        )
    for i, category in enumerate(categories):
        if not NAME.fullmatch(category):
            raise fail(
                f"{w}.categories[{i}]",
                f"{category!r} is not a valid category name",
                "Use lowercase letters, digits and hyphens, e.g. not-found",
            )
        if categories.index(category) != i:
            raise fail(
                f"{w}.categories[{i}]", f"{category!r} is listed twice", "Keep one"
            )
    return Errors(tuple(entries), categories)


def testing(
    raw: object, comps: "Sequence[Component] | None", contracts: bool
) -> Testing:
    w = "testing"
    d = obj(raw, w)
    entries: list[TestPlan] = []
    for i, e in enumerate(as_list(get(d, "components", w), f"{w}.components")):
        ew = f"{w}.components[{i}]"
        eo = obj(e, ew)
        levels = strings(eo, "levels", ew)
        for j, level in enumerate(levels):
            if level not in TEST_LEVELS:
                raise fail(
                    f"{ew}.levels[{j}]",
                    f"{level!r} is not a test level",
                    f"Use one of: {', '.join(TEST_LEVELS)}",
                )
        if "unit" not in levels or len(set(levels)) != len(levels):
            raise fail(
                f"{ew}.levels",
                f"{list(levels)} must include unit, each level once",
                'Use e.g. ["unit", "integration"]',
            )
        if "contract" in levels and not contracts:
            raise fail(
                f"{ew}.levels",
                "has contract tests but no component keeps to a contract",
                "Remove contract, or name their contract file in the architecture area",
            )
        entries.append(TestPlan(string(eo, "name", ew), levels))
    if comps is not None:
        per_component(entries, comps, f"{w}.components", ('levels:["unit"]',))
    diff_coverage: int | None = None
    if "diff_coverage" in d:
        diff_coverage = d["diff_coverage"]
        if (
            not isinstance(diff_coverage, int)
            or isinstance(diff_coverage, bool)
            or not 0 <= diff_coverage <= 100
        ):
            raise fail(
                f"{w}.diff_coverage",
                f"is {diff_coverage!r}, not a whole percentage from 0 to 100",
                "Use e.g. 80, or 0 for no check; leave the field out for the default",
            )
    exhaustive = boolean(d, "exhaustive", w) if "exhaustive" in d else None
    if "run" in d:
        raise fail(
            f"{w}.run",
            "is gone: each changed component's full suite runs once before main",
            "Remove it",
        )
    if "mutants" in d:
        raise fail(
            f"{w}.mutants", "is gone: alpha runs no mutation testing", "Remove it"
        )
    return Testing(tuple(entries), diff_coverage, exhaustive)


def security(raw: object, comps: "Sequence[Component] | None") -> Security:
    w = "security"
    d = obj(raw, w)
    store = string(d, "secret_store", w, blank=True)
    if (
        comps is not None
        and any(c.traits.deployed for c in comps)
        and not store.strip()
    ):
        raise fail(
            f"{w}.secret_store",
            "is empty but a component is deployed",
            "Say where production secrets live, e.g. your host's secret manager",
        )
    protected = strings(d, "extra_protected", w)
    for i, glob in enumerate(protected):
        relative(glob, f"{w}.extra_protected[{i}]")
    if "auth" in d:
        raise fail(
            f"{w}.auth",
            "belongs to the auth area, which /alpha:update settles",
            "Remove it",
        )
    return Security(store, protected)


def dependencies(raw: object) -> Dependencies:
    w = "dependencies"
    d = obj(raw, w)
    cooldown: int | None = None
    if "cooldown_days" in d:
        cooldown = d["cooldown_days"]
        if not isinstance(cooldown, int) or isinstance(cooldown, bool) or cooldown < 0:
            raise fail(
                f"{w}.cooldown_days",
                f"is {cooldown!r}, not a whole number of days, 0 or more",
                "Use e.g. 7, or 0 for no delay; leave the field out for the default",
            )
    return Dependencies(
        choice(d, "updates", w, UPDATE_TOOLS),
        choice(d, "schedule", w, SCHEDULES),
        cooldown,
    )


def observability(raw: object, comps: "Sequence[Component] | None") -> Observability:
    w = "observability"
    d = obj(raw, w)
    entries: list[LogPlan] = []
    for i, e in enumerate(as_list(get(d, "components", w), f"{w}.components")):
        ew = f"{w}.components[{i}]"
        eo = obj(e, ew)
        entries.append(
            LogPlan(
                string(eo, "name", ew),
                choice(eo, "log_format", ew, LOG_FORMATS),
                choice(eo, "correlation", ew, CORRELATION),
                choice(eo, "telemetry", ew, TELEMETRY),
            )
        )
    if comps is not None:
        per_component(
            entries,
            comps,
            f"{w}.components",
            ("log_format", "correlation", "telemetry"),
            only=lambda c: c.traits.deployed,
            reason="isn't deployed",
        )
    if len(entries) > 1:
        for i, e in enumerate(entries):
            if e.correlation == "none":
                raise fail(
                    f"{w}.components[{i}].correlation",
                    "is none but more than one component is deployed",
                    "Use traceparent (or request-id) so a request can be "
                    "followed across components",
                )
    return Observability(tuple(entries))


_DESIGN_TEXTS = ("character", "typography", "shape", "imagery", "diagrams")


def design_language(raw: object) -> DesignLanguage:
    w = "design_language"
    d = obj(raw, w)
    if not boolean(d, "defined", w):
        extra = sorted(k for k in d if k != "defined")
        if extra:
            raise fail(
                f"{w}.{extra[0]}",
                "is set but defined is false",
                'Set defined to true, or send only {"defined": false} to skip the '
                "design language",
            )
        return DesignLanguage(False)
    colors: list[Color] = []
    seen: set[str] = set()
    for i, c in enumerate(as_list(get(d, "colors", w), f"{w}.colors")):
        cw = f"{w}.colors[{i}]"
        co = obj(c, cw)
        name = string(co, "name", cw)
        if name.casefold() in seen:
            raise fail(f"{cw}.name", f"{name!r} is listed twice", "Keep one entry")
        seen.add(name.casefold())
        colors.append(Color(name, string(co, "value", cw), string(co, "use", cw)))
    if not colors:
        raise fail(
            f"{w}.colors",
            "is empty",
            'Add the palette, e.g. {"name": "accent", "value": "#0B5FFF", "use": '
            '"links and primary actions"}, or set defined to false to skip the '
            "design language",
        )
    texts = {key: string(d, key, w) for key in _DESIGN_TEXTS}
    third_party = strings(d, "third_party", w)
    for i, glob in enumerate(third_party):
        relative(glob, f"{w}.third_party[{i}]")
    return DesignLanguage(
        True,
        colors=tuple(colors),
        source=string(d, "source", w, blank=True),
        palette_check=choice(d, "palette_check", w, PALETTE_CHECKS),
        third_party=third_party,
        **texts,
    )


def _has_ui(c: "Component") -> bool:
    return c.has_ui


def ui(raw: object, comps: "Sequence[Component] | None") -> Ui:
    w = "ui"
    d = obj(raw, w)
    entries: list[UiPlan] = []
    for i, e in enumerate(as_list(get(d, "components", w), f"{w}.components")):
        ew = f"{w}.components[{i}]"
        eo = obj(e, ew)
        tokens = string(eo, "tokens", ew, blank=True)
        relative(tokens, f"{ew}.tokens")
        entries.append(
            UiPlan(
                string(eo, "name", ew),
                string(eo, "library", ew),
                tokens,
                string(eo, "icons", ew),
                string(eo, "typography", ew),
                choice(eo, "theming", ew, THEMING),
                string(eo, "visual_regression", ew),
            )
        )
    if comps is not None:
        per_component(
            entries,
            comps,
            f"{w}.components",
            (
                "library",
                "tokens",
                "icons",
                "typography",
                "theming",
                "visual_regression",
            ),
            only=_has_ui,
            reason="has no UI",
        )
    return Ui(tuple(entries))


def accessibility(raw: object, comps: "Sequence[Component] | None") -> Accessibility:
    w = "accessibility"
    d = obj(raw, w)
    level = get(d, "level", w)
    entries: list[A11yCheck] = []
    for i, e in enumerate(as_list(get(d, "components", w), f"{w}.components")):
        ew = f"{w}.components[{i}]"
        eo = obj(e, ew)
        entries.append(A11yCheck(string(eo, "name", ew), string(eo, "checks", ew)))
    if comps is not None:
        per_component(
            entries,
            comps,
            f"{w}.components",
            ("checks",),
            only=_has_ui,
            reason="has no UI",
        )
        if any(_has_ui(c) for c in comps):
            if level not in A11Y_LEVELS:
                raise fail(
                    f"{w}.level",
                    f"{level!r} is not a target level",
                    f"Use one of: {', '.join(A11Y_LEVELS)} (WCAG 2.2 AA is the "
                    "usual target)",
                )
        elif level != "":
            raise fail(
                f"{w}.level",
                f"is {level!r} but no component has a UI",
                'Set level to ""',
            )
    elif level != "" and level not in A11Y_LEVELS:
        raise fail(
            f"{w}.level",
            f"{level!r} is not a target level",
            f'Use one of: {", ".join(A11Y_LEVELS)}, or "" without a UI',
        )
    return Accessibility(level, tuple(entries))


def releases(raw: object, comps: "Sequence[Component] | None") -> Releases:
    w = "releases"
    d = obj(raw, w)
    scheme = choice(d, "scheme", w, SCHEMES)
    changelog = choice(d, "changelog", w, CHANGELOGS)
    scope = choice(d, "scope", w, RELEASE_SCOPES)
    if scope == "component" and comps is not None and len(comps) < 2:
        raise fail(
            f"{w}.scope",
            "is component but versioning per component needs more than one component",
            'Set scope to "repo"',
        )
    if scheme == "none" and scope == "component":
        raise fail(
            f"{w}.scope",
            "is component, but per-component tags need version numbers and the "
            "scheme is none",
            'Set scope to "repo", or pick a scheme',
        )
    if scheme == "none" and changelog == "github-releases":
        raise fail(
            f"{w}.changelog",
            "is github-releases, but GitHub releases need version tags and the "
            "scheme is none",
            'Use "file" or "none", or pick a scheme',
        )
    return Releases(scheme, changelog, scope, string(d, "process", w))


def data(raw: object, comps: "Sequence[Component] | None") -> Data:
    w = "data"
    d = obj(raw, w)
    entries: list[DataStore] = []
    for i, e in enumerate(as_list(get(d, "components", w), f"{w}.components")):
        ew = f"{w}.components[{i}]"
        eo = obj(e, ew)
        tool = string(eo, "migration_tool", ew)
        if tool.strip().lower() == "none":
            migrations = strings(eo, "migrations", ew)
            for j, glob in enumerate(migrations):
                relative(glob, f"{ew}.migrations[{j}]")
        else:
            migrations = paths(eo, "migrations", ew)
        entries.append(
            DataStore(
                string(eo, "name", ew),
                string(eo, "storage", ew),
                tool,
                migrations,
                boolean(eo, "reversible", ew),
            )
        )
    if comps is not None:
        per_component(
            entries,
            comps,
            f"{w}.components",
            ("storage", "migration_tool", "migrations:[]", "reversible:true"),
            only=lambda c: c.traits.persisted_data,
            reason="doesn't store data",
        )
    raw_ml = get(d, "ml", w)
    ml: MlData | None = None
    if raw_ml is not None:
        mw = f"{w}.ml"
        mo = obj(raw_ml, mw)
        ml = MlData(
            string(mo, "versioning", mw),
            string(mo, "seeds", mw),
            string(mo, "tracking", mw),
        )
    if comps is not None:
        does_ml = any(c.traits.ml for c in comps)
        if does_ml and ml is None:
            raise fail(
                f"{w}.ml",
                "is null but a component does ML",
                'Add {"versioning": "…", "seeds": "…", "tracking": "…"}: how '
                "data is versioned, how seeds are fixed, where experiments are "
                "tracked",
            )
        if ml is not None and not does_ml:
            raise fail(f"{w}.ml", "is set but no component does ML", "Set it to null")
    return Data(tuple(entries), ml)


def performance(raw: object, comps: "Sequence[Component] | None") -> Performance:
    w = "performance"
    d = obj(raw, w)
    entries: list[PerfPlan] = []
    for i, e in enumerate(as_list(get(d, "components", w), f"{w}.components")):
        ew = f"{w}.components[{i}]"
        eo = obj(e, ew)
        budgets: list[Budget] = []
        for j, b in enumerate(as_list(get(eo, "budgets", ew), f"{ew}.budgets")):
            bw = f"{ew}.budgets[{j}]"
            bo = obj(b, bw)
            budgets.append(
                Budget(
                    string(bo, "metric", bw),
                    string(bo, "limit", bw),
                    string(bo, "measured_by", bw),
                )
            )
        entries.append(PerfPlan(string(eo, "name", ew), tuple(budgets)))
    if comps is not None:
        per_component(entries, comps, f"{w}.components", ("budgets:[]",))
    load = string(d, "expected_load", w) if "expected_load" in d else None
    return Performance(tuple(entries), load)
