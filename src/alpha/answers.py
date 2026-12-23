import json
import os
import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, cast

from alpha import core_areas
from alpha.areas import AREAS, PRODUCT_AREAS
from alpha.core_areas import (
    Accessibility,
    Architecture,
    Data,
    Dependencies,
    DesignLanguage,
    Errors,
    Observability,
    Performance,
    Releases,
    Security,
    Testing,
    Ui,
)
from alpha.plan_check import ITEM_NAME
from alpha.recipes import (
    BASELINABLE,
    COMPONENT_STEPS,
    Recipe,
    RecipeBook,
    merged_recipe,
    module_name,
    read_proofs,
    recipe_from_data,
    recipe_hash,
)
from alpha.records import (
    ADOPTION_JSON,
    PROJECT_JSON,
    read_installed,
    read_record,
    write_json,
)
from alpha.render.ci import REPO_JOB
from alpha.repo_checks import CATALOG
from alpha.validate import (
    NAME,
    as_list,
    boolean,
    choice,
    fail,
    get,
    match_parts,
    obj,
    paths,
    per_component,
    prefixed,
    relative,
    sample,
    string,
    strings,
    unmatchable,
)
from alpha.validate import AnswersError as AnswersError

PRINCIPLES_FILE = "docs/alpha/principles.toml"
DEPENDENCY_LOG = "docs/alpha/dependencies.md"
DESIGN_LANGUAGE_DOC = "docs/alpha/design-language.md"
_DESIGN = "design_language"
_COMPONENTS_FIELDS = (
    "layout",
    "workspace",
    "components_talk",
    "components",
    "not_code",
    "recipes",
)


def area_of(where: str) -> str | None:
    head = re.split(r"[.\[]", where, maxsplit=1)[0]
    if head in AREAS:
        return head
    return "components" if head in _COMPONENTS_FIELDS else None


KINDS: frozenset[str] = frozenset(
    {"backend", "frontend", "cli", "mobile", "ml", "library", "worker"}
)
_UI_KINDS = frozenset({"frontend", "mobile"})
LICENSES: frozenset[str] = frozenset({"MIT", "Apache-2.0", "Proprietary"})
EXTERNAL_DOCS: tuple[str, ...] = ("readme", "folder", "elsewhere", "none")
CI_PROVIDERS: tuple[str, ...] = ("github-actions", "none")
ARTIFACTS: tuple[str, ...] = (
    "none",
    "package",
    "container",
    "static-site",
    "binary",
    "app",
    "other",
)
_STATUSES = ("done", "in_progress", "pending", "open")
_LAYOUTS = ("monorepo", "single")
_CHANGES = ("tighten", "loosen", "drop")
_SCOPE = re.compile(r"[a-z0-9-]+")
_TRAITS = (
    "has_ui",
    "deployed",
    "network_calls",
    "persisted_data",
    "ml",
    "nontrivial_logic",
)
_TOP_KEYS = frozenset(
    {
        "schema",
        "areas",
        "identity",
        "layout",
        "workspace",
        "components_talk",
        "components",
        "not_code",
        "git",
        "agent_workflow",
        "architecture",
        "errors",
        "testing",
        "documentation",
        "build",
        "security",
        "dependencies",
        "observability",
        "design_language",
        "ui",
        "releases",
        "data",
        "accessibility",
        "performance",
        "requirements",
        "auth",
        "overrides",
        "recipes",
        "adoption",
    }
)


CHECKED_BY_REVIEW = "Checked by: review"


@dataclass(frozen=True)
class Requirement:
    id: str
    name: str
    text: str
    acceptance: str
    test: str  # its test files or CHECKED_BY_REVIEW; "" when it has no test yet


@dataclass(frozen=True)
class Identity:
    name: str
    slug: str
    value_proposition: str
    license: str
    license_file: str | None
    copyright_holder: str


@dataclass(frozen=True)
class ProductRequirements:
    target_users: str
    items: tuple[Requirement, ...]
    domain_jargon: bool


@dataclass(frozen=True)
class Auth:
    method: str


@dataclass(frozen=True)
class Traits:
    has_ui: bool
    deployed: bool
    network_calls: bool
    persisted_data: bool
    ml: bool
    nontrivial_logic: bool


@dataclass(frozen=True)
class Component:
    name: str
    path: str
    kind: str
    stack: str
    traits: Traits
    run: str | None = None

    @property
    def has_ui(self) -> bool:
        return self.kind in _UI_KINDS or self.traits.has_ui


@dataclass(frozen=True)
class GitPrefs:
    convention: str
    scopes: tuple[str, ...]
    branching: str


@dataclass(frozen=True)
class AgentWorkflow:
    extra_risk_paths: tuple[str, ...]


@dataclass(frozen=True)
class DocMapping:
    paths: tuple[str, ...]
    docs: tuple[str, ...]


@dataclass(frozen=True)
class Documentation:
    external: str
    external_path: str
    external_location: str
    mappings: tuple[DocMapping, ...]
    # The repo's own doc for an area, by area (or "glossary", "dependencies"):
    # alpha's doc refers to it instead of repeating it.
    existing: dict[str, str] = field(default_factory=dict[str, str])


@dataclass(frozen=True)
class BuildTarget:
    name: str
    artifact: str
    hosting: str


@dataclass(frozen=True)
class Build:
    ci: str
    environments: tuple[str, ...]
    components: tuple[BuildTarget, ...]


@dataclass(frozen=True)
class Override:
    principle: str
    scope: str
    change: str
    params: dict[str, Any]
    reason: str


PHASES = ("P0", "P1", "P2", "P3", "P4", "P5", "P6")
STEP_STATUSES = ("pending", "in_progress", "done", "dropped")
CONDITIONS = ("run", "recipe", "no_baseline", "commit_hook", "confirm")
_STEP_KEYS = frozenset(
    {
        "id",
        "phase",
        "title",
        "why",
        "component",
        "principles",
        "depends_on",
        "acceptance",
        "status",
        "branch",
        "reason",
    }
)


@dataclass(frozen=True)
class Condition:
    """One part of a step's acceptance: `kind` is one of
    CONDITIONS; `value` is its command, recipe field, check id or text."""

    kind: str
    value: str
    dir: str = "."


def describe_condition(c: Condition) -> str:
    if c.kind == "run":
        where = "" if c.dir == "." else f" (in {c.dir})"
        return f"`{c.value}` passes{where}"
    if c.kind == "recipe":
        return f"the recipe sets {c.value}"
    if c.kind == "no_baseline":
        return f"{c.value} is no longer baselined (not in adoption.baselines)"
    if c.kind == "commit_hook":
        return "git's commit-msg hook runs alpha's commit check"
    return f"the user confirms: {c.value}"


@dataclass(frozen=True)
class Step:
    """A step of an adopted repo's compliance plan."""

    id: str
    phase: str
    title: str
    why: str
    component: str | None
    principles: tuple[str, ...]
    depends_on: tuple[str, ...]
    acceptance: tuple[Condition, ...]
    status: str
    branch: str | None
    reason: str | None


@dataclass(frozen=True)
class Answers:
    schema: int
    areas: dict[str, str]
    identity: Identity | None
    layout: str | None
    components_talk: bool
    components: tuple[Component, ...]
    git: GitPrefs | None
    agent_workflow: AgentWorkflow | None
    architecture: Architecture | None
    errors: Errors | None
    testing: Testing | None
    documentation: Documentation | None
    build: Build | None
    security: Security | None
    dependencies: Dependencies | None
    observability: Observability | None
    design_language: DesignLanguage | None
    ui: Ui | None
    releases: Releases | None
    data: Data | None
    accessibility: Accessibility | None
    performance: Performance | None
    overrides: tuple[Override, ...]
    recipes: dict[str, Recipe]
    # Checks that run through the ratchet: `<step>:<component>` or
    # a repository check id. Only an adopted project has any.
    baselines: tuple[str, ...] = ()
    # Who runs git's hooks in an adopted repo: alpha ("alpha"), or the repo's
    # own hook manager, which calls alpha's commit-msg check ("chain").
    git_hooks: str | None = None
    # The repo's hook-manager files the survey found, where a chained commit-msg
    # hook calls alpha's check.
    hook_files: tuple[str, ...] = ()
    # The compliance plan of an adopted repo, in order.
    steps: tuple["Step", ...] = ()
    # Whether a monorepo's components of a stack whose recipe has a workspace
    # share it; None takes `defaults.components.workspace`. False also says that
    # components of one stack may call each other in a cycle, over the wire.
    workspace: bool | None = None
    requirements: ProductRequirements | None = None
    auth: Auth | None = None
    # Folders that hold no code of the project (examples, fixtures, reference
    # data): the hooks, the review and the survey leave them out.
    not_code: tuple[str, ...] = ()

    def book(self) -> RecipeBook:
        return RecipeBook(self.recipes)


def workspace_members(a: Answers, defaults: dict[str, Any]) -> frozenset[str]:
    """The components that share their stack's workspace at the repository
    root: in a monorepo, those whose recipe has one, unless
    the answers or the kit's default switch it off. Where the recipe joins only
    components that call each other, one call within the stack joins them all."""
    on = a.workspace
    if on is None:
        on = defaults.get("components", {}).get("workspace") is True
    if not on or a.layout != "monorepo":
        return frozenset()
    book = a.book()
    stacks = {c.name: c.stack for c in a.components}
    calling = {
        stacks[name] for name in core_areas.same_stack_calls(a.architecture, stacks)
    }
    return frozenset(
        c.name
        for c in a.components
        if c.path != "."
        and (workspace := book.get(c.stack).workspace) is not None
        and (c.stack in calling or not workspace.only_with_calls)
    )


def drafted_recipes(
    raw: object,
    require_proven: bool = False,
    generated: bool = False,
    proofs: Mapping[str, str] | None = None,
) -> dict[str, Recipe]:
    kit = set(RecipeBook().kit_stacks())
    drafted: dict[str, Recipe] = {}
    for stack, data in obj(raw, "recipes").items():
        where = f"recipes.{stack}"
        if not NAME.fullmatch(stack):
            raise fail(
                where,
                f"{stack!r} isn't a valid stack name",
                "Use lowercase letters, digits and hyphens, e.g. rust",
            )
        fields = obj(data, where)
        if stack in kit and fields.get("adopted") is True:
            raise fail(
                where,
                f"an adopted recipe can't take the kit's {stack!r} name",
                f'Name it after the component, e.g. "api-{stack}", and set that '
                "as the component's stack",
            )
        if stack in kit and generated:
            continue
        if stack in kit:
            raise fail(
                where,
                f"the kit or your own recipes already have a {stack} recipe",
                "Remove this one; that recipe is used",
            )
        if "proven_hash" in fields:
            raise fail(
                f"{where}.proven_hash",
                "is kept in alpha's local state now, not in the answers",
                f'Remove it and run "alpha recipe try <target> {stack}"',
            )
        if "proven" in fields:
            raise fail(
                f"{where}.proven",
                "is set, but a drafted recipe is always less proven than the kit's",
                'Remove "proven"; alpha marks drafted recipes itself',
            )
        resolved: Mapping[str, Any] = fields
        base = fields.get("extends")
        if base is not None and fields.get("adopted") is True:
            if not isinstance(base, str) or base not in kit:
                raise fail(
                    f"{where}.extends",
                    f"{base!r} isn't a kit recipe",
                    f"Use one of: {', '.join(sorted(kit))}, or leave extends out",
                )
            for key in ("commands", "baseline", "vars"):
                obj(fields.get(key, {}), f"{where}.{key}")
            resolved = merged_recipe(fields)
        drafted[stack] = recipe_from_data(
            stack, resolved, where, None, generated=generated
        )
        if require_proven and (proofs or {}).get(stack) != recipe_hash(fields):
            kit_too = f", or the kit's {base} recipe did" if base else ""
            raise fail(
                where,
                f"not proven since it last changed{kit_too} (or not in this clone yet)",
                f'Run "alpha recipe try <target> {stack}" until it prints ok, or '
                "remove it from recipes if no component uses it",
            )
    return drafted


def _project_root(answers_path: Path) -> Path:
    return answers_path.resolve().parent.parent.parent


def _moved(d: Mapping[str, Any], where: str, keys: tuple[str, ...], why: str) -> None:
    for key in keys:
        if key in d:
            raise fail(f"{where}.{key}", why, "Remove it")


def _links_out(path: Path, base: Path) -> bool:
    """Whether `path` is, or is under, a symlink that leaves `base`: git keeps
    the link, not what it points to."""
    real = Path(os.path.realpath(path))
    return not real.is_relative_to(os.path.realpath(base))


def _identity(raw: object, base: Path) -> Identity:
    where = "identity"
    d = obj(raw, where)
    _moved(
        d,
        where,
        ("target_users", "requirements", "domain_jargon"),
        "belongs to the requirements area, which /alpha:update settles",
    )
    slug = string(d, "slug", where)
    if not NAME.fullmatch(slug):
        raise fail(
            "identity.slug",
            f"{slug!r} is not a valid slug",
            "Use lowercase letters, digits and hyphens, starting with a letter",
        )
    license_file = d.get("license_file")
    if license_file is not None and not isinstance(license_file, str):
        raise fail("identity.license_file", "must be a path or null", "Use a path")
    license_ = string(d, "license", where)
    if license_file is not None:
        relative = PurePosixPath(license_file)
        resolved = base / license_file
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or _links_out(resolved, base)
        ):
            raise fail(
                "identity.license_file",
                f"{license_file!r} is outside the project",
                "Copy the license text into the project (e.g. LICENSE) and give "
                "its path relative to the project root",
            )
        if not resolved.is_file():
            raise fail(
                "identity.license_file",
                f"{resolved} does not exist",
                "Point it at an existing file, or set it to null and pick MIT, "
                "Apache-2.0 or Proprietary",
            )
        try:
            resolved.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise fail(
                "identity.license_file",
                f"{resolved} isn't UTF-8 text",
                "Convert it, e.g. with iconv -f latin1 -t utf-8",
            ) from None
    elif license_ not in LICENSES:
        raise fail(
            "identity.license",
            f"{license_!r} is not a built-in license",
            "Use MIT, Apache-2.0 or Proprietary, "
            "or set license_file to your own license text",
        )
    return Identity(
        name=string(d, "name", where),
        slug=slug,
        value_proposition=string(d, "value_proposition", where),
        license=license_,
        license_file=license_file,
        copyright_holder=string(d, "copyright_holder", where),
    )


def _test_cell(d: Mapping[str, Any], where: str) -> str:
    if "test" not in d:
        return ""
    test = d["test"]
    listed = test.split(",") if isinstance(test, str) else [""]
    files = [f.strip() for f in listed]
    if test != CHECKED_BY_REVIEW and not all(
        PurePosixPath(f).suffix and not unmatchable(f) and not re.search("[`:*|]", f)
        for f in files
    ):
        raise fail(
            f"{where}.test",
            f"{test!r} names no test file",
            "Write each test file's path from the project root, with a comma "
            'between two ("tests/unit/test_links.py"), or '
            f'"{CHECKED_BY_REVIEW}" for what no program can test; while there is '
            'no test, leave "test" out and the table shows it as planned',
        )
    return cast(str, test)


def _requirements(raw: object) -> ProductRequirements:
    where = "requirements"
    d = obj(raw, where)
    items: list[Requirement] = []
    for i, r in enumerate(as_list(get(d, "items", where), f"{where}.items")):
        rw = f"{where}.items[{i}]"
        ro = obj(r, rw)
        rid = string(ro, "id", rw)
        if not re.fullmatch("R[1-9][0-9]*", rid):
            raise fail(
                f"{rw}.id",
                f"{rid!r} isn't a requirement id",
                "Write R and a number, such as R1",
            )
        first = next((k for k, item in enumerate(items) if item.id == rid), None)
        if first is not None:
            raise fail(
                f"{rw}.id",
                f"{rid} is also {where}.items[{first}]'s id",
                "Give this requirement a number of its own, the next one free",
            )
        name = ro.get("name")
        if not isinstance(name, str) or not re.fullmatch(ITEM_NAME, name):
            raise fail(
                f"{rw}.name",
                f"{rid} has no name of two or three lowercase words joined by hyphens",
                f"Name each requirement as in {rid} (share-links): "
                "/alpha:update requirements names the saved ones with the user",
            )
        items.append(
            Requirement(
                rid,
                name,
                string(ro, "text", rw),
                string(ro, "acceptance", rw),
                _test_cell(ro, rw),
            )
        )
    return ProductRequirements(
        target_users=string(d, "target_users", where),
        items=tuple(items),
        domain_jargon=boolean(d, "domain_jargon", where)
        if "domain_jargon" in d
        else False,
    )


def _auth(raw: object) -> Auth:
    return Auth(string(obj(raw, "auth"), "method", "auth"))


def _component(raw: object, i: int, stacks: set[str], drafted: set[str]) -> Component:
    where = f"components[{i}]"
    d = obj(raw, where)
    name = string(d, "name", where)
    if not NAME.fullmatch(name):
        raise fail(
            f"{where}.name",
            f"{name!r} is not a valid name",
            "Use lowercase letters, digits and hyphens, starting with a letter",
        )
    if name == REPO_JOB:
        raise fail(
            f"{where}.name",
            f"{name!r} is reserved: the CI job that runs the repository checks "
            "has that name, and a component's job would replace it",
            'Give the component another name, such as "repo-tools"',
        )
    path = string(d, "path", where)
    if path != "." and unmatchable(path):
        raise fail(
            f"{where}.path",
            f"{path!r} must be relative to the project root",
            'Use a folder like "api" or "apps/api": no leading "/" or "./", '
            'no trailing "/", no ".." or "//"',
        )
    if set(path) & set("*?[\\"):
        raise fail(
            f"{where}.path",
            f"{path!r} has a character (one of * ? [ \\) that means something else "
            "in the glob patterns alpha writes this folder into, so git and the "
            "checks would miss its files",
            "Rename the folder without it (git mv, committed), then write the new "
            "path here",
        )
    stack = string(d, "stack", where)
    if stack not in stacks:
        kit = ", ".join(sorted(stacks - drafted))
        raise fail(
            f"{where}.stack",
            f'"{stack}" has no recipe',
            f"Draft one with the stack-recipe skill, or use one of: {kit}",
        )
    tw = f"{where}.traits"
    t = obj(get(d, "traits", where), tw)
    traits = Traits(**{k: boolean(t, k, tw) for k in _TRAITS})
    kind = choice(d, "kind", where, sorted(KINDS))
    return Component(name, path, kind, stack, traits, _run(d, where))


def _run(d: Mapping[str, Any], where: str) -> str | None:
    if "run" not in d:
        return None
    run: object = d["run"]
    if not isinstance(run, str) or not run.strip() or "\n" in run or "\r" in run:
        raise fail(
            f"{where}.run",
            "must be one line of shell, the command that starts the component",
            'Write it on one line, e.g. "cargo run -p mentalc -- build", or '
            'leave "run" out until the component has an entry point',
        )
    return run


def _distinct_names(comps: Sequence[Component]) -> None:
    seen: dict[str, int] = {}
    for i, c in enumerate(comps):
        if c.name in seen:
            raise fail(
                f"components[{i}].name",
                f"duplicate name {c.name!r} (also components[{seen[c.name]}])",
                "Give each component its own name",
            )
        seen[c.name] = i
        twin = next(
            (
                o.name
                for o in comps[:i]
                if module_name("", o.name) == module_name("", c.name)
            ),
            None,
        )
        if twin is not None:
            raise fail(
                f"components[{i}].name",
                f"{c.name!r} and {twin!r} differ only in repeated hyphens, which "
                "package managers read as one",
                "Give each component its own name",
            )


def _components(raw: object, layout: str, book: RecipeBook) -> tuple[Component, ...]:
    stacks = {*book.kit_stacks(), *book.drafted}
    drafted = set(book.drafted)
    comps = [
        _component(c, i, stacks, drafted)
        for i, c in enumerate(as_list(raw, "components"))
    ]
    if not comps:
        raise fail("components", "is empty", "Add at least one component")
    _distinct_names(comps)
    if layout == "single":
        if len(comps) != 1:
            raise fail(
                "layout",
                f"single needs exactly one component, found {len(comps)}",
                'Set layout to "monorepo", or remove components',
            )
        if comps[0].path != ".":
            raise fail(
                "components[0].path",
                f"is {comps[0].path!r} but layout is single",
                'Set path to "." or change layout to "monorepo"',
            )
    for i, c in enumerate(comps):
        for j, o in enumerate(comps[:i]):
            a, b = PurePosixPath(c.path).parts, PurePosixPath(o.path).parts
            if a[: len(b)] == b or b[: len(a)] == a:
                inner, outer = (i, j) if len(a) >= len(b) else (j, i)
                raise fail(
                    f"components[{inner}].path",
                    f"{comps[inner].path!r} is inside (or equal to) "
                    f"components[{outer}].path {comps[outer].path!r}",
                    "Give each component its own folder, not nested in another",
                )
    return tuple(comps)


def _not_code(top: Mapping[str, Any], comps: tuple[Component, ...]) -> tuple[str, ...]:
    folders = strings(top, "not_code", "") if "not_code" in top else ()
    for i, folder in enumerate(folders):
        where = f"not_code[{i}]"
        if folder == ".":
            folder_parts = ["**"]
        else:
            relative(folder, where)
            folder_parts = folder.split("/")
        for c in comps:
            parts = [] if c.path == "." else c.path.split("/")
            if any(match_parts(parts[:k], folder_parts) for k in range(len(parts) + 1)):
                raise fail(
                    where,
                    f"{folder!r} holds component {c.name}'s folder {c.path!r}, so "
                    "none of its code would be checked",
                    "List a folder inside or beside the component, such as "
                    f'"{prefixed(c.path, "tests/fixtures")}"',
                )
    return folders


def _git_prefs(raw: object) -> GitPrefs:
    d = obj(raw, "git")
    scopes = strings(d, "scopes", "git")
    for i, scope in enumerate(scopes):
        if not _SCOPE.fullmatch(scope):
            raise fail(
                f"git.scopes[{i}]",
                f"{scope!r} can't be a commit scope",
                "Use only lowercase letters, digits and hyphens, e.g. "
                '"api" or "deps"; the commit-msg hook rejects anything else',
            )
    return GitPrefs(
        string(d, "convention", "git"), scopes, string(d, "branching", "git")
    )


def _workflow(raw: object) -> AgentWorkflow:
    w = "agent_workflow"
    d = obj(raw, w)
    _moved(
        d,
        w,
        ("review_mode", "max_lines", "max_files"),
        "is gone: the principles review runs at set points, before work reaches "
        "main and at a full-track plan's checkpoints, never by size",
    )
    return AgentWorkflow(strings(d, "extra_risk_paths", w))


# Every doc alpha writes (`render.docs.render_docs`).
RENDERED_DOCS: frozenset[str] = frozenset(
    {
        "README.md",
        "LICENSE",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "CLAUDE.md",
        "docs/alpha/specification.md",
        "docs/alpha/glossary.md",
        "docs/alpha/adoption.md",
        DEPENDENCY_LOG,
        DESIGN_LANGUAGE_DOC,
    }
)
EXISTING_DOC_KEYS: tuple[str, ...] = (*PRODUCT_AREAS, "glossary", "dependencies")


def _alpha_wrote(doc: str, base: Path) -> bool:
    """Whether a doc alpha renders is its own here: one the repo had before
    alpha is the user's."""
    installed = read_installed(base)
    return installed is not None and doc not in installed.preexisting


def _existing_docs(raw: object, base: Path) -> dict[str, str]:
    where = "documentation.existing"
    found: dict[str, str] = {}
    for key, value in obj(raw, where).items():
        if key not in EXISTING_DOC_KEYS:
            raise fail(
                f"{where}.{key}",
                "isn't an area alpha writes a doc for",
                f"Use one of: {', '.join(EXISTING_DOC_KEYS)}",
            )
        if not isinstance(value, str) or unmatchable(value) or "*" in value:
            raise fail(
                f"{where}.{key}",
                f"{value!r} isn't a path relative to the project root",
                'Write the file\'s path, e.g. "docs/design.md"',
            )
        if not (base / value).is_file():
            raise fail(
                f"{where}.{key}",
                f"{value} doesn't exist",
                "Name a file the repo has, or leave the area out",
            )
        if _links_out(base / value, base):
            raise fail(
                f"{where}.{key}",
                f"{value} is a link to a file outside the project",
                "Copy the doc into the project, or leave the area out",
            )
        if value in RENDERED_DOCS and _alpha_wrote(value, base):
            raise fail(
                f"{where}.{key}",
                f"alpha writes {value} itself, so it can't stand in for alpha's doc",
                "Name a doc of the project's own, or leave the area out",
            )
        found[key] = value
    return found


def _documentation(raw: object, base: Path) -> Documentation:
    w = "documentation"
    d = obj(raw, w)
    external = choice(d, "external", w, EXTERNAL_DOCS)
    path = string(d, "external_path", w, blank=True)
    location = string(d, "external_location", w, blank=True)
    if external == "folder":
        parts = path.split("/")
        if unmatchable(path) or len(parts) < 2 or parts[0] != "docs":
            raise fail(
                "documentation.external_path",
                f"{path!r} is not a folder under docs/",
                'Use a folder inside docs/, e.g. "docs/guide"',
            )
        if parts[1] == "alpha" or parts[-1].endswith((".md", ".toml")):
            raise fail(
                "documentation.external_path",
                f"{path!r} isn't a folder of its own: alpha writes its docs under "
                "docs/alpha/",
                'Use a folder of its own, e.g. "docs/guide"',
            )
    elif path:
        raise fail(
            "documentation.external_path",
            f"is {path!r} but external docs are {external!r}",
            'Set it to "" (only the folder choice has a path)',
        )
    if external == "elsewhere" and not location.strip():
        raise fail(
            "documentation.external_location",
            "is empty but external docs live elsewhere",
            "Say where, e.g. a wiki URL",
        )
    if external != "elsewhere" and location:
        raise fail(
            "documentation.external_location",
            f"is {location!r} but external docs are {external!r}",
            'Set it to "" (only the elsewhere choice has a location)',
        )
    mappings: list[DocMapping] = []
    for i, m in enumerate(as_list(get(d, "mappings", w), "documentation.mappings")):
        mw = f"documentation.mappings[{i}]"
        mo = obj(m, mw)
        mappings.append(DocMapping(paths(mo, "paths", mw), paths(mo, "docs", mw)))
    existing = _existing_docs(d.get("existing", {}), base)
    return Documentation(external, path, location, tuple(mappings), existing)


def _build(
    raw: object, comps: tuple[Component, ...] | None, overrides: tuple[Override, ...]
) -> Build:
    w = "build"
    d = obj(raw, w)
    ci = choice(d, "ci", w, CI_PROVIDERS)
    if ci == "none" and not any(
        o.principle == "build-hosting-upfront"
        and o.scope == "project"
        and o.change in ("loosen", "drop")
        for o in overrides
    ):
        raise fail(
            "build.ci",
            "is none, which loosens the build-hosting-upfront principle",
            "Add an override loosening build-hosting-upfront with the reason "
            "there is no CI",
        )
    environments = strings(d, "environments", w)
    for i, env in enumerate(environments):
        if not NAME.fullmatch(env):
            raise fail(
                f"build.environments[{i}]",
                f"{env!r} is not a valid environment name",
                "Use lowercase letters, digits and hyphens, e.g. production",
            )
    targets: list[BuildTarget] = []
    for i, t in enumerate(as_list(get(d, "components", w), "build.components")):
        tw = f"build.components[{i}]"
        to = obj(t, tw)
        targets.append(
            BuildTarget(
                string(to, "name", tw),
                choice(to, "artifact", tw, ARTIFACTS),
                string(to, "hosting", tw, blank=True),
            )
        )
    if comps is not None:
        per_component(targets, comps, "build.components", ("artifact", "hosting"))
        by_name = {c.name: c for c in comps}
        for i, t in enumerate(targets):
            if by_name[t.name].traits.deployed and not t.hosting.strip():
                raise fail(
                    f"build.components[{i}].hosting",
                    f"component {t.name!r} is deployed but has no hosting",
                    "Say where it runs, e.g. a cloud service or your own servers",
                )
        if not environments and any(c.traits.deployed for c in comps):
            raise fail(
                "build.environments",
                "is empty but a component is deployed",
                'Name at least one environment, e.g. ["production"]',
            )
    return Build(ci, environments, tuple(targets))


def _check_protected(
    security: Security,
    comps: tuple[Component, ...],
    documentation: Documentation | None,
    book: RecipeBook,
) -> None:
    needed = [(p, p) for p in (PRINCIPLES_FILE, DEPENDENCY_LOG)]
    if documentation is not None:
        needed += [(d, d) for m in documentation.mappings for d in m.docs]
    for c in comps:
        recipe = book.get(c.stack)
        needed += [(m, m) for m in (prefixed(c.path, m) for m in recipe.manifests)]
        needed += [
            (f"{t} (tests)", sample(t))
            for t in (prefixed(c.path, g) for g in recipe.test_globs)
        ]
    for i, glob in enumerate(security.extra_protected):
        for shown, path in needed:
            if match_parts(path.split("/"), glob.split("/")):
                raise fail(
                    f"security.extra_protected[{i}]",
                    f"{glob!r} covers {shown}, which alpha's checks may require "
                    "changing",
                    f"Protect something narrower: alpha's checks must be able to "
                    f"change {shown}",
                )


_MISSING_PACKAGE = "Add it, correct the name, or take the package off the list"


def _check_packages(
    architecture: Architecture,
    comps: Sequence[Component],
    book: RecipeBook,
    base: Path | None,
) -> None:
    """Each package is one its component's import contract can name: a missing
    one stops import-linter, and dependency-cruiser passes it unread. Without
    `base`, only that the component's recipe has such a contract."""
    by_name = {c.name: c for c in comps}
    for i, entry in enumerate(architecture.components):
        if not entry.packages:
            continue
        where = f"architecture.components[{i}].packages"
        component = by_name[entry.name]
        recipe = book.get(component.stack)
        edges = recipe.component_edges
        if edges is None:
            raise fail(
                where,
                "is set, but alpha writes import contracts only for its kit's "
                f"recipes, and {recipe.stack} isn't one",
                'Remove "packages", and keep these imports apart with the '
                "project's own tools",
            )
        if "${unlisted}" in edges.check:
            raise fail(
                where,
                f"is set, but the {recipe.stack} check reads which crates a "
                "component depends on, not the modules inside one",
                'Make the part a component of its own, or remove "packages"',
            )
        if base is None:
            continue
        for j, package in enumerate(entry.packages):
            _check_package(package.name, f"{where}[{j}].name", component, recipe, base)


def _check_package(
    name: str, where: str, component: Component, recipe: Recipe, base: Path
) -> None:
    if any(match_parts(name.split("/"), g.split("/")) for g in recipe.exclude_globs):
        raise fail(
            where,
            f"{name!r} can't be checked: alpha's checks leave a folder of this name "
            "out",
            "Rename it, or take the package off the list",
        )
    folder = base / component.path
    if any(g.endswith(".py") for g in recipe.source_globs):
        _check_python_package(name, where, component.path, folder)
    elif not (folder / name).is_dir():
        shown = prefixed(component.path, name)
        raise fail(where, f"{shown} isn't a folder", _MISSING_PACKAGE)


def _check_python_package(name: str, where: str, path: str, folder: Path) -> None:
    """`folder` is the component's, at `path`. import-linter reads a package by
    one import name, and passes code that imports it by another."""
    parts = name.removeprefix("src/").split("/")
    source = name.removesuffix("/".join(parts))
    module = ".".join(parts)
    for part in parts:
        if not part.isidentifier():
            raise fail(
                where,
                f"{part!r} can't be imported in Python",
                "Write the folder's or module's import name, with no .py; "
                "rename one with a hyphen or a dot in it",
            )
    if source and (folder / "src/__init__.py").is_file():
        raise fail(
            where,
            f"{prefixed(path, 'src/__init__.py')} makes src a package, and an import "
            f"of src.{module} would go unchecked",
            f"Import it as {module} and delete that file, or take the package off "
            "the list",
        )
    for k in range(1, len(parts)):
        above = source + "/".join(parts[:k])
        if not (folder / above / "__init__.py").is_file():
            inner = "/".join(parts[k:])
            raise fail(
                where,
                f"{prefixed(path, above)}/__init__.py doesn't exist",
                f"Add it if the code imports {module}. If it imports "
                f"{'.'.join(parts[k:])}, move {prefixed(path, name)} to "
                f"{prefixed(path, f'src/{inner}')}, put {prefixed(path, 'src')} on "
                f"the import path instead of {prefixed(path, above)}, and list "
                f"src/{inner}. Or take the package off the list",
            )
    if (folder / name / "__init__.py").is_file():
        return
    if not (folder / f"{name}.py").is_file():
        missing = prefixed(path, f"{name}/__init__.py")
        raise fail(where, f"{missing} doesn't exist", _MISSING_PACKAGE)
    if len(parts) == 1:
        raise fail(
            where,
            f"{prefixed(path, name)}.py is a module in no package, which "
            "import-linter can't check",
            "Make it a folder with an __init__.py, or take it off the list",
        )


def _override(raw: object, i: int, names: set[str] | None) -> Override:
    where = f"overrides[{i}]"
    d = obj(raw, where)
    change = choice(d, "change", where, _CHANGES)
    scope = string(d, "scope", where)
    if scope != "project":
        name = (
            scope.removeprefix("component:") if scope.startswith("component:") else None
        )
        if name is None:
            raise fail(
                f"{where}.scope",
                f"{scope!r} is not a valid scope",
                'Use "project" or "component:<name>"',
            )
        if names is not None and name not in names:
            raise fail(
                f"{where}.scope",
                f"there is no component named {name!r}",
                f"Use one of: {', '.join(sorted(names)) or '(none)'}",
            )
    reason = d.get("reason", "")
    if not isinstance(reason, str):
        raise fail(f"{where}.reason", "must be text", "Write the reason as a string")
    if change in ("loosen", "drop") and not reason.strip():
        raise fail(
            f"{where}.reason",
            f"a reason is required when you {change} a principle",
            "Explain why this project is an exception",
        )
    params = d.get("params", {})
    return Override(
        string(d, "principle", where),
        scope,
        change,
        dict(obj(params, f"{where}.params")),
        reason,
    )


def _known_keys(keys: Iterable[str]) -> None:
    for key in keys:
        if key == "decisions":
            raise fail(
                "decisions",
                "isn't part of the answers: a decision updates the docs it governs",
                "Remove it, after putting each rule still in force into docs/alpha/ "
                "or CONTRIBUTING.md",
            )
        if key not in _TOP_KEYS:
            raise fail(
                key,
                "unknown key",
                f"Remove it; allowed keys are {', '.join(sorted(_TOP_KEYS))}",
            )


_ADOPTION_KEYS = ("baselines", "git_hooks")
_PLAN_KEYS = ("survey", "steps")
GIT_HOOKS = ("alpha", "chain")


def _baseline_id(
    check: object, where: str, comps: tuple[Component, ...] | None, book: RecipeBook
) -> str:
    if not isinstance(check, str) or not check:
        raise fail(where, "must be a check id", 'Write e.g. "typecheck:api" or "typos"')
    step, sep, name = check.partition(":")
    if not sep:
        if check not in CATALOG:
            baselinable = [c for c, listed in CATALOG.items() if not listed.unbaselined]
            raise fail(
                where,
                f"{check!r} isn't a check a baseline can hold",
                "Use <step>:<component> (steps: "
                f"{', '.join(BASELINABLE)}) or one of: {', '.join(baselinable)}",
            )
        if CATALOG[check].unbaselined:
            raise fail(
                where,
                f"{check} can't be baselined: {CATALOG[check].unbaselined}",
                "Remove it",
            )
        return check
    if COMPONENT_STEPS.get(step):
        raise fail(
            where, f"{step} can't be baselined: {COMPONENT_STEPS[step]}", "Remove it"
        )
    if step not in BASELINABLE:
        raise fail(
            where,
            f"{step!r} isn't a step a baseline can hold",
            f"Use one of: {', '.join(BASELINABLE)}",
        )
    if comps is None:
        return check
    comp = next((c for c in comps if c.name == name), None)
    if comp is None:
        raise fail(
            where,
            f"no component named {name!r}",
            f"Use one of: {', '.join(c.name for c in comps)}",
        )
    if step not in book.get(comp.stack).baselines:
        raise fail(
            where,
            f"the {comp.stack} recipe has no [baseline.{step}], so alpha can't read "
            f"its {step} findings",
            f"Add [baseline.{step}] to the recipe (the stack-recipe skill), or remove "
            "this entry",
        )
    return check


def _hook_files(plan: Mapping[str, Any]) -> tuple[str, ...]:
    survey = obj(plan.get("survey", {}), "adoption.survey")
    git: object = survey.get("git", {})
    found: object = (
        cast(dict[str, Any], git).get("hook_managers", [])
        if isinstance(git, dict)
        else []
    )
    items = cast(list[object], found) if isinstance(found, list) else []
    return tuple(str(f) for f in items if isinstance(f, str))


def _git_hooks(raw: object) -> str | None:
    d = obj(raw, "adoption")
    return choice(d, "git_hooks", "adoption", GIT_HOOKS) if "git_hooks" in d else None


def _adoption(
    raw: object, comps: tuple[Component, ...] | None, book: RecipeBook
) -> tuple[str, ...]:
    d = obj(raw, "adoption")
    for key in d:
        if key not in _ADOPTION_KEYS:
            raise fail(
                f"adoption.{key}",
                "unknown key",
                f"Remove it; allowed keys are {', '.join(_ADOPTION_KEYS)}",
            )
    checks = as_list(d.get("baselines", []), "adoption.baselines")
    out: list[str] = []
    for i, check in enumerate(checks):
        where = f"adoption.baselines[{i}]"
        found = _baseline_id(check, where, comps, book)
        if found in out:
            raise fail(where, f"{found} is listed twice", "Remove one")
        out.append(found)
    return tuple(out)


def _condition(
    raw: object, where: str, comps: tuple[Component, ...] | None, book: RecipeBook
) -> Condition:
    d = obj(raw, where)
    kinds = [k for k in d if k in CONDITIONS]
    extra = [k for k in d if k not in CONDITIONS and k != "dir"]
    if len(kinds) != 1 or extra:
        raise fail(
            where,
            "must name exactly one condition",
            f"Use one of {', '.join(CONDITIONS)}, e.g. "
            '{"run": "mise run check:component:api"}',
        )
    kind = kinds[0]
    if kind == "commit_hook":
        if d[kind] is not True:
            raise fail(f"{where}.commit_hook", "must be true", "Write true")
        return Condition(kind, "")
    value = string(d, kind, where)
    if "dir" in d and kind != "run":
        raise fail(f"{where}.dir", "only goes with run", "Remove it")
    folder = string(d, "dir", where) if "dir" in d else "."
    if kind == "recipe" and comps is not None:
        name, _, field_ = value.partition(".")
        comp = next((c for c in comps if c.name == name), None)
        if comp is None:
            raise fail(
                f"{where}.recipe",
                f"no component named {name!r}",
                f"Use <component>.<field> with one of: "
                f"{', '.join(c.name for c in comps)}",
            )
        group, _, step = field_.partition(".")
        known = field_ == "coverage" or (
            group == "commands" and step in book.get(comp.stack).commands
        )
        if not known:
            raise fail(
                f"{where}.recipe",
                f"{field_!r} isn't a recipe field alpha can check",
                "Use commands.<step> (e.g. commands.typecheck) or coverage",
            )
    return Condition(kind, value, folder)


def _steps(
    plan: Mapping[str, Any], comps: tuple[Component, ...] | None, book: RecipeBook
) -> tuple[Step, ...]:
    steps: list[Step] = []
    for i, entry in enumerate(as_list(plan.get("steps", []), "adoption.steps")):
        where = f"adoption.steps[{i}]"
        e = obj(entry, where)
        for key in e:
            if key == "decision":
                raise fail(
                    f"{where}.decision",
                    "is gone: alpha keeps no decision records to link a step to",
                    "Remove it",
                )
            if key not in _STEP_KEYS:
                raise fail(
                    f"{where}.{key}",
                    "unknown key",
                    f"Use only: {', '.join(sorted(_STEP_KEYS))}",
                )
        sid = string(e, "id", where)
        if not NAME.fullmatch(sid):
            raise fail(
                f"{where}.id",
                f"{sid!r} isn't a lowercase id with hyphens",
                'Write e.g. "p2-typecheck-api"',
            )
        if any(s.id == sid for s in steps):
            raise fail(f"{where}.id", f"{sid} is used twice", "Rename one")
        known = {s.id for s in steps}
        depends = strings(e, "depends_on", where) if "depends_on" in e else ()
        for dep in depends:
            if dep not in known:
                raise fail(
                    f"{where}.depends_on",
                    f"{dep!r} isn't a step listed before this one",
                    "List a step after the steps it depends on",
                )
        component = string(e, "component", where) if "component" in e else None
        if component is not None and comps is not None:
            if component not in {c.name for c in comps}:
                raise fail(
                    f"{where}.component",
                    f"no component named {component!r}",
                    f"Use one of: {', '.join(c.name for c in comps)}",
                )
        acceptance = tuple(
            _condition(c, f"{where}.acceptance[{j}]", comps, book)
            for j, c in enumerate(
                as_list(get(e, "acceptance", where), f"{where}.acceptance")
            )
        )
        if not acceptance:
            raise fail(
                f"{where}.acceptance",
                "is empty",
                "Name what proves the step done, e.g. a command that must pass",
            )
        status = choice(e, "status", where, STEP_STATUSES)
        reason = string(e, "reason", where) if "reason" in e else None
        if status == "dropped" and reason is None:
            raise fail(
                f"{where}.reason",
                "is missing for a dropped step",
                "Drop it with alpha adopt drop --reason, saying why it isn't needed",
            )
        steps.append(
            Step(
                id=sid,
                phase=choice(e, "phase", where, PHASES),
                title=string(e, "title", where),
                why=string(e, "why", where),
                component=component,
                principles=strings(e, "principles", where) if "principles" in e else (),
                depends_on=depends,
                acceptance=acceptance,
                status=status,
                branch=string(e, "branch", where) if "branch" in e else None,
                reason=reason,
            )
        )
    return tuple(steps)


def _compliance_plan(
    base: Path, comps: tuple[Component, ...] | None, book: RecipeBook
) -> tuple[tuple[str, ...], tuple[Step, ...]]:
    """adoption.json's hook files and steps; an error in it is located at
    that record."""
    try:
        plan = read_record(base, ADOPTION_JSON) or {}
        return _hook_files(plan), _steps(plan, comps, book)
    except AnswersError as e:
        raise AnswersError(str(e), ADOPTION_JSON) from None


FINISHED = ("done", "dropped")


def next_step(steps: Sequence[Step]) -> tuple[Step | None, str]:
    """The next ready step, phase by phase, or None and why none is. A step
    depends only on steps listed before it, so while any is unfinished, one
    is ready."""
    finished = {s.id for s in steps if s.status in FINISHED}
    by_phase = sorted(steps, key=lambda s: PHASES.index(s.phase))  # stable
    for s in by_phase:
        if s.id not in finished and set(s.depends_on) <= finished:
            return s, ""
    if not steps:
        return None, "The plan has no steps: run alpha adopt gaps --save first."
    return None, "Every step of the compliance plan is done or dropped."


def load_answers(path: Path, require_areas: Sequence[str] = AREAS) -> Answers:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        raise fail(
            str(path),
            "file not found or unreadable",
            "Run the alpha interview first, or pass the right path",
        ) from None
    except UnicodeDecodeError:
        raise fail(
            str(path),
            "is not UTF-8 text",
            "Save it as UTF-8, or delete it and run the alpha interview again",
        ) from None
    try:
        data: object = json.loads(text)
    except json.JSONDecodeError as e:
        raise fail(
            str(path), f"not valid JSON ({e.msg} at line {e.lineno})", "Fix the syntax"
        ) from None
    top = obj(data, str(path))
    return parse_answers(top, _project_root(path), require_areas)


def parse_answers(
    top: Mapping[str, Any],
    base: Path,
    require_areas: Sequence[str] = AREAS,
    former: Collection[str] = (),
    proven: bool = True,
) -> Answers:
    """`proven`: a drafted recipe must be proven in this clone, and a listed
    package be on disk where its contract can check it, as anything that renders
    and runs the commands needs; purge, which runs none, doesn't."""
    _known_keys(top)
    for area in require_areas:
        if area not in AREAS:
            raise fail(
                "area", f"{area!r} is not an area", f"Use one of: {', '.join(AREAS)}"
            )
    schema = get(top, "schema", "")
    if schema != 1:
        raise fail("schema", f"{schema!r} is not supported", "Set schema to 1")
    areas_raw = obj(get(top, "areas", ""), "areas")
    areas: dict[str, str] = {
        a: choice(areas_raw, a, "areas", _STATUSES) if a in areas_raw else "pending"
        for a in AREAS
    }
    for area, status in areas.items():
        if status == "open" and area not in PRODUCT_AREAS:
            raise fail(
                f"areas.{area}",
                "is open, but only a product area can stay open "
                f"({', '.join(PRODUCT_AREAS)}); {area} is set up by install",
                f"Finish the {area} part of the interview, then retry",
            )
    # The whole project may leave product areas open; a check of one area
    # (an area skill's own) needs it done.
    whole = set(require_areas) == set(AREAS)
    for area in require_areas:
        status = areas[area]
        if status == "done" or (whole and status == "open"):
            continue
        if area in PRODUCT_AREAS and status == "pending":
            fix = (
                f'Set areas.{area} to "open": a product area the user didn\'t pick '
                "stays open, for /alpha:update to settle when the user asks"
            )
        else:
            fix = f"Finish the {area} part of the interview, then retry"
        raise fail(f"areas.{area}", f"is {status}, not done", fix)

    def active(area: str) -> bool:
        return areas[area] == "done"

    drafted = drafted_recipes(
        top.get("recipes", {}),
        require_proven=proven and active("components"),
        proofs=read_proofs(base),
        generated=read_installed(base) is not None,
    )
    identity = _identity(get(top, "identity", ""), base) if active("identity") else None
    layout: str | None = None
    comps: tuple[Component, ...] = ()
    not_code: tuple[str, ...] = ()
    if active("components"):
        layout = choice(top, "layout", "", _LAYOUTS)
        comps = _components(get(top, "components", ""), layout, RecipeBook(drafted))
        not_code = _not_code(top, comps)
    git = _git_prefs(get(top, "git", "")) if active("git") else None
    workflow = (
        _workflow(get(top, "agent_workflow", "")) if active("agent_workflow") else None
    )
    names = {c.name for c in comps} | set(former) if active("components") else None
    overrides = tuple(
        _override(o, i, names)
        for i, o in enumerate(as_list(top.get("overrides", []), "overrides"))
    )
    talk = top.get("components_talk", False)
    if not isinstance(talk, bool):
        raise fail("components_talk", "must be true or false", "Use true or false")
    if talk and active("components") and len(comps) == 1:
        raise fail(
            "components_talk",
            "is true but there is only one component",
            "Set components_talk to false",
        )
    workspace = boolean(top, "workspace", "") if "workspace" in top else None
    comps_or_none = comps if active("components") else None
    requirements = (
        _requirements(get(top, "requirements", "")) if active("requirements") else None
    )
    auth = _auth(get(top, "auth", "")) if active("auth") else None
    documentation = (
        _documentation(get(top, "documentation", ""), base)
        if active("documentation")
        else None
    )
    linked_glossary = documentation is not None and "glossary" in documentation.existing
    jargon = (
        requirements is not None and requirements.domain_jargon and not linked_glossary
    )
    architecture = (
        core_areas.architecture(
            get(top, "architecture", ""),
            comps_or_none,
            talk,
            jargon,
            separate=workspace is False,
        )
        if active("architecture")
        else None
    )
    if architecture is not None and comps:
        _check_packages(
            architecture, comps, RecipeBook(drafted), base if proven else None
        )
    errors = (
        core_areas.errors(get(top, "errors", ""), comps_or_none)
        if active("errors")
        else None
    )
    testing = (
        core_areas.testing(
            get(top, "testing", ""),
            comps_or_none,
            core_areas.has_contracts(architecture, talk),
        )
        if active("testing")
        else None
    )
    build = (
        _build(
            get(top, "build", ""), comps if active("components") else None, overrides
        )
        if active("build")
        else None
    )
    security = (
        core_areas.security(get(top, "security", ""), comps_or_none)
        if active("security")
        else None
    )
    if security is not None and active("components"):
        _check_protected(security, comps, documentation, RecipeBook(drafted))
    dependencies = (
        core_areas.dependencies(get(top, "dependencies", ""))
        if active("dependencies")
        else None
    )
    observability = (
        core_areas.observability(get(top, "observability", ""), comps_or_none)
        if active("observability")
        else None
    )
    design_language: DesignLanguage | None = None
    if active(_DESIGN):
        design_language = core_areas.design_language(get(top, _DESIGN, ""))
    ui = core_areas.ui(get(top, "ui", ""), comps_or_none) if active("ui") else None
    releases = (
        core_areas.releases(get(top, "releases", ""), comps_or_none)
        if active("releases")
        else None
    )
    data_area = (
        core_areas.data(get(top, "data", ""), comps_or_none) if active("data") else None
    )
    accessibility = (
        core_areas.accessibility(get(top, "accessibility", ""), comps_or_none)
        if active("accessibility")
        else None
    )
    performance = (
        core_areas.performance(get(top, "performance", ""), comps_or_none)
        if active("performance")
        else None
    )
    hook_files, steps = _compliance_plan(base, comps_or_none, RecipeBook(drafted))
    return Answers(
        1,
        areas,
        identity,
        layout,
        talk,
        comps,
        git,
        workflow,
        architecture,
        errors,
        testing,
        documentation,
        build,
        security,
        dependencies,
        observability,
        design_language,
        ui,
        releases,
        data_area,
        accessibility,
        performance,
        overrides,
        drafted,
        _adoption(top.get("adoption", {}), comps_or_none, RecipeBook(drafted)),
        _git_hooks(top.get("adoption", {})),
        hook_files,
        steps,
        workspace,
        requirements,
        auth,
        not_code,
    )


def write_answers(target: Path, text: str) -> Path:
    """Save the JSON object `text`: each key replaces that key in project.json,
    but `adoption`'s survey and steps each replace theirs in adoption.json."""
    try:
        update: object = json.loads(text)
    except json.JSONDecodeError as e:
        raise fail(
            "input",
            f"not valid JSON ({e.msg} at line {e.lineno})",
            "Fix the syntax: pass one object on one line in single quotes, "
            "writing each ' inside it as '\\''",
        ) from None
    if not isinstance(update, dict):
        raise fail(
            "input",
            f"expected a JSON object, got {type(update).__name__}",
            'Send the keys to save as one object, e.g. {"layout": "single"}',
        )
    fields = cast(dict[str, Any], update)
    _known_keys(fields)
    data = read_record(target, PROJECT_JSON) or {}
    sent: object = fields.get("adoption")
    if isinstance(sent, dict):
        adoption = cast(dict[str, Any], sent)
        saved = read_record(target, ADOPTION_JSON) or {}
        _keep_step_records(saved, adoption)
        plan = {key: adoption.pop(key) for key in _PLAN_KEYS if key in adoption}
        if plan:
            save_adoption(target, {**saved, **plan})
        if not adoption:
            del fields["adoption"]
    data.update(fields)
    return _save(target / PROJECT_JSON, data)


def save_adoption(target: Path, data: Mapping[str, Any]) -> Path:
    """Replace `target`'s compliance plan, its survey and steps, with `data`."""
    return _save(target / ADOPTION_JSON, data)


def _save(path: Path, data: Mapping[str, Any]) -> Path:
    """Replace the record at `path` with `data`, or stop saying why not."""
    try:
        write_json(path, data)
    except OSError as e:
        raise fail(
            str(path),
            f"could not save it ({e.strerror or e})",
            "Check the folder's permissions and free space, then retry",
        ) from None
    return path


def _step_list(adoption: object) -> list[object]:
    steps: object = (
        cast(dict[str, Any], adoption).get("steps")
        if isinstance(adoption, dict)
        else None
    )
    return cast(list[object], steps) if isinstance(steps, list) else []


def _keep_step_records(saved: object, update: object) -> None:
    """Refuse an adoption update that changes a step's status or branch, or
    adds a step that isn't pending: only alpha adopt start, done and drop set
    those, done after checking the step's acceptance, so the review can
    trust them as alpha's records."""
    before = {
        str(s.get("id")): s
        for s in (
            cast(dict[str, Any], e) for e in _step_list(saved) if isinstance(e, dict)
        )
    }
    for i, entry in enumerate(_step_list(update)):
        if not isinstance(entry, dict):
            continue
        step = cast(dict[str, Any], entry)
        old = before.get(str(step.get("id")))
        new_step = {"status": "pending", "branch": None}
        for key in ("status", "branch"):
            was = old.get(key) if old is not None else new_step[key]
            now = step.get(key, None if old is not None else was)
            if now != was:
                raise fail(
                    f"adoption.steps[{i}].{key}",
                    f"is {now!r}, but only alpha adopt start, done and drop "
                    f"change it (saved: {was!r})",
                    "Keep it as saved, and run alpha adopt start, done or drop "
                    "for the step",
                )
