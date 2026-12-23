import re
import shutil
import sys
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from subprocess import CompletedProcess
from typing import Any, cast

from alpha import toml_write
from alpha.answers import AnswersError, drafted_recipes
from alpha.baseline import Baseline, findings
from alpha.defaults import USER_RECIPES, DefaultsError, Source
from alpha.recipes import (
    Recipe,
    RecipeBook,
    component_checks,
    matches,
    read_proofs,
    recipe_hash,
    record_proof,
    render_template,
)
from alpha.records import PROJECT_JSON, read_record
from alpha.repo_checks import Check
from alpha.shell import Ran, git, run_command
from alpha.validate import obj

_TAIL_LINES = 40
_NOT_FOUND = 127
_TIMEOUT_SECONDS = 600.0
# How sh, bash and zsh name a command they can't find.
_MISSING = re.compile(
    r"(?:^|: )([^\s:]+): (?:command )?not found$|command not found: (\S+)$", re.M
)


def list_recipes() -> list[str]:
    book = RecipeBook()
    lines: list[str] = []
    for stack in book.kit_stacks():
        try:
            proven = book.get(stack).proven
        except AnswersError as e:
            lines.append(f"{stack} (broken: {e})")
            continue
        lines.append(f"{stack} ({'proven' if proven else 'drafted in a project'})")
    return lines


def _drafted(target: Path) -> dict[str, Any]:
    data = read_record(target, PROJECT_JSON)
    if data is None:
        raise AnswersError(
            f"{target / PROJECT_JSON} not found. Run the interview there first, "
            "or pass the project folder."
        )
    raw: object = data.get("recipes", {})
    return cast(dict[str, Any], raw) if isinstance(raw, dict) else {}


def check(target: Path, stack: str) -> dict[str, Any]:
    drafted = _drafted(target)
    if stack not in drafted:
        raise AnswersError(
            f'recipes: no drafted recipe for "{stack}" in {target / PROJECT_JSON}. '
            "Draft it with the stack-recipe skill and save it with answers write."
        )
    drafted_recipes({stack: drafted[stack]})
    return cast(dict[str, Any], drafted[stack])


def _run(command: str, cwd: Path, merge: bool = True) -> Ran | None:
    print(f"alpha: try: {command}", file=sys.stderr, flush=True)
    return run_command(command, cwd, _TIMEOUT_SECONDS, merge=merge)


def _missing_tool(command: str, output: str) -> str:
    found = _MISSING.search(output)
    if found:
        return found.group(1) or found.group(2)
    words = [w for w in command.split() if "=" not in w]
    return words[0] if words else command


def _created_sources(root: Path, recipe: Recipe) -> list[str]:
    found: list[str] = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if (
            path.is_file()
            and rel not in recipe.templates
            and matches(rel, recipe.source_globs)
            and not matches(rel, recipe.test_globs)
            and not matches(rel, recipe.exclude_globs)
        ):
            found.append(rel)
    return found


def _baseline_problem(
    step: str, baseline: Baseline, root: Path, target: Path, stack: str
) -> str | None:
    """On the clean skeleton, a baseline's command must read as no findings:
    a failure it can't read, or a finding, means the reader is wrong."""
    again = f'save it, and run "alpha recipe try {target} {stack}" again.'
    ran = _run(baseline.command, root, merge=False)
    if ran is None:
        return (
            f'"{baseline.command}" took longer than {_TIMEOUT_SECONDS:g}s. Fix the '
            f"recipe's baseline.{step} command, {again}"
        )
    tail = "\n".join((ran.out + ran.err).splitlines()[-_TAIL_LINES:])
    try:
        found = findings(baseline, ran.out, ran.err, root, root)
    except ValueError as e:
        return (
            f'"{baseline.command}" printed output its baseline.{step} reader can\'t '
            f"read ({e}). Last lines:\n{tail}\nFix the recipe's baseline.{step}, "
            + again
        )
    if found:
        lines = "\n".join(f"  {text}" for _, _, text in found[:10])
        return (
            f"baseline.{step} reads findings on the clean skeleton:\n{lines}\n"
            "The checks pass there, so its pattern matches lines that aren't "
            f"findings (such as a summary). Narrow it, {again}"
        )
    if ran.code != 0:
        return (
            f'"{baseline.command}" failed (exit {ran.code}) on the clean '
            f"skeleton, though the {step} check passed. Last lines:\n{tail}\n"
            f"Fix the recipe's baseline.{step} command, {again}"
        )
    return None


def _users(target: Path, stack: str) -> list[str]:
    """The folders of the components project.json gives the stack."""
    comps: object = (read_record(target, PROJECT_JSON) or {}).get("components")
    paths: list[str] = []
    for entry in cast(list[object], comps) if isinstance(comps, list) else []:
        if not isinstance(entry, dict):
            continue
        c = cast(dict[str, object], entry)
        if c.get("stack") == stack and isinstance(c.get("path"), str):
            paths.append(str(c["path"]))
    return paths


def _timed_out(command: str, step: str, again: str) -> str:
    return (
        f'"{command}" took longer than {_TIMEOUT_SECONDS:g}s, so alpha stopped it. '
        f"If it waits for input, make the recipe's {step} command run without "
        f"asking; otherwise find out why it's slow, fix it, and {again}"
    )


def _prove_step(
    check: Check, cwd: Path, tree: Path, again: str
) -> tuple[str | None, str | None]:
    """(problem, report) for one check of an adopted recipe on the repo."""
    step, command, reader = check.id, check.command, check.reader
    ran = _run(command, cwd, merge=False)
    if ran is None:
        return _timed_out(command, step, again), None
    code, out, err = ran.code, ran.out, ran.err
    if code == 0:
        return None, None
    tail = "\n".join((out + err).splitlines()[-_TAIL_LINES:])
    if code == _NOT_FOUND:
        tool = _missing_tool(command, out + err)
        return (
            f'{tool} wasn\'t found running "{command}". Install it, or fix the '
            f"recipe's {step} command, then {again}",
            None,
        )
    if step == "format_check":
        return (
            f"\"{command}\" fails: today's code isn't formatted. Set "
            'commands.format_check to "" for now: the compliance plan formats each '
            f"component in a commit of its own and turns it back on. Then {again}",
            None,
        )
    if reader is None:
        return (
            f'"{command}" fails on today\'s code (exit {code}). Last lines:\n'
            f"{tail}\nAdd [baseline.{step}] (a command with machine-readable "
            "output and a pattern for each finding's file and rule) so its legacy "
            f"findings can be baselined, or fix them first; then {again}",
            None,
        )
    read = _run(reader.command, cwd, merge=False)
    if read is None:
        return _timed_out(reader.command, f"baseline.{step}", again), None
    rout, rerr = read.out, read.err
    rtail = "\n".join((rout + rerr).splitlines()[-_TAIL_LINES:])
    try:
        found = findings(reader, rout, rerr, tree, cwd)
    except ValueError as e:
        return (
            f'"{reader.command}" printed output its baseline.{step} reader can\'t '
            f"read ({e}). Last lines:\n{rtail}\nFix the recipe's "
            f"baseline.{step}, then {again}",
            None,
        )
    if not found:
        return (
            f'"{command}" fails, but baseline.{step} ("{reader.command}") reads no '
            f"findings in its output, so they couldn't be baselined. Last lines:\n"
            f"{rtail}\nFix the reader's pattern against this output, then {again}",
            None,
        )
    files = len({f for f, _, _ in found})
    return None, f"{step}: {len(found)} findings in {files} files"


@contextmanager
def _scratch_tree(target: Path) -> Generator[tuple[Path, CompletedProcess[str]]]:
    """A worktree of the repo's HEAD, removed at the end, and how git's making
    of it went."""
    scratch = tempfile.TemporaryDirectory(prefix="alpha-try-")
    tree = Path(scratch.name) / "repo"
    add = ("worktree", "add", "--detach", "--quiet", str(tree), "HEAD")
    # git finds a worktree whose folder is gone only by its path without links.
    remove = ("worktree", "remove", "--force", "--force", str(tree.resolve()))
    try:
        with scratch:
            try:
                yield tree, git(target, *add)
            finally:
                git(target, *remove)
    finally:
        # git keeps the record of a worktree it couldn't remove, or was stopped
        # removing, until its folder is gone; `git worktree prune` would also
        # forget the user's own.
        git(target, *remove)


def _prove_component(
    path: str, recipe: Recipe, tree: Path, again: str, report: list[str]
) -> str | None:
    """Why the recipe doesn't pass on the component at `path`, or None;
    `report` gets the findings of each check that has a baseline reader."""
    cwd = tree / path
    if not cwd.is_dir():
        return (
            f"{path} has no committed files, so there are no tools to "
            "adopt. Set the component's stack to the kit's recipe "
            "(alpha recipe list) or to one drafted without "
            '"adopted", and remove this recipe: alpha apply '
            "then writes its skeleton."
        )
    for check in component_checks({"path": path, "commands": recipe.commands}, recipe):
        if check.id == "setup":
            ran = _run(check.command, cwd)
            if ran is None:
                return _timed_out(check.command, check.id, again)
            if ran.code != 0:
                tail = "\n".join(ran.out.splitlines()[-_TAIL_LINES:])
                return (
                    f'"{check.command}" failed in {path} (exit {ran.code}). Last '
                    f"lines:\n{tail}\nFix the recipe's setup command, then {again}"
                )
            continue
        problem, line = _prove_step(check, cwd, tree, again)
        if problem:
            return f"{path}: {problem}"
        if line:
            report.append(f"{path}: {line}")
    return None


def _try_adopted(
    target: Path, stack: str, recipe: Recipe, report: list[str]
) -> str | None:
    """Prove an adopted recipe on a worktree of the repo's HEAD."""
    again = f'run "alpha recipe try {target} {stack}" again.'
    paths = _users(target, stack)
    if not paths:
        return (
            f"No component uses the {stack} recipe yet, so alpha doesn't know where "
            "to prove it. Save the components (with this stack) first, then " + again
        )
    head = git(target, "rev-parse", "--short", "HEAD")
    if head.returncode != 0:
        return (
            f"{target} has no commit to prove the recipe on "
            f"({head.stderr.strip()}). Commit the code, then " + again
        )
    with _scratch_tree(target) as (tree, added):
        if added.returncode != 0:
            return (
                f"git couldn't make a worktree of {target} to prove the recipe on "
                f"({added.stderr.strip()}). Fix that, then " + again
            )
        for path in paths:
            problem = _prove_component(path, recipe, tree, again, report)
            if problem:
                return problem
    report.insert(0, f"on {', '.join(paths)} at {head.stdout.strip()}")
    return None


def try_recipe(target: Path, stack: str, report: list[str] | None = None) -> str | None:
    """Prove a drafted recipe; `report` collects what an adopted one found."""
    data = check(target, stack)
    recipe = drafted_recipes({stack: data})[stack]
    if recipe.adopted:
        problem = _try_adopted(target, stack, recipe, [] if report is None else report)
        if problem is None:
            record_proof(target, stack, data)
        return problem
    with tempfile.TemporaryDirectory(prefix="alpha-try-") as scratch:
        root = Path(scratch)
        for rel, text in recipe.templates.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(render_template(text, {"name": stack, "slug": "try"}))
        steps = [("bootstrap", c) for c in recipe.bootstrap]
        comp = {"path": ".", "commands": recipe.commands}
        steps += [(c.id, c.command) for c in component_checks(comp, recipe)]
        for step, command in steps:
            ran = _run(command, root)
            if ran is None:
                return (
                    f'"{command}" took longer than {_TIMEOUT_SECONDS:g}s, so alpha '
                    f"stopped it. If it waits for input, make the recipe's {step} "
                    "command run without asking; otherwise find out why it's slow, "
                    f'fix it, and run "alpha recipe try {target} {stack}" again.'
                )
            code, output = ran.code, ran.out
            if code == 0:
                continue
            tail = "\n".join(output.splitlines()[-_TAIL_LINES:])
            tool = _missing_tool(command, output)
            fix = (
                f"{tool} wasn't found: install {tool} (with your system's package "
                f"manager or the tool's own installer), or fix the recipe's {step} "
                "command"
                if code == _NOT_FOUND
                else f"Fix the recipe's {step} command"
            )
            return (
                f'"{command}" failed (exit {code}). Last lines of its output:\n'
                f"{tail}\n{fix}, save it, and run "
                f'"alpha recipe try {target} {stack}" again.'
            )
        for step, baseline in recipe.baselines.items():
            problem = _baseline_problem(step, baseline, root, target, stack)
            if problem:
                return problem
        created = _created_sources(root, recipe)
        if created:
            return (
                f"The recipe's commands created source files ({', '.join(created)}). "
                "The skeleton holds no app code: remove the step that creates them "
                f'(e.g. an init command), save it, and run "alpha recipe try {target} '
                f'{stack}" again.'
            )
    record_proof(target, stack, data)
    return None


def _template_name(rel: str) -> str:
    return rel + ".tmpl"


def save_recipe(target: Path, stack: str, source: Source) -> Path:
    if source.user is None:
        raise DefaultsError(
            "Cannot save a recipe: there is no folder for your alpha recipes. Set "
            "ALPHA_CONFIG_DIR to one, then retry."
        )
    data = check(target, stack)
    if data.get("adopted"):
        raise AnswersError(
            f"recipes.{stack}: an adopted recipe runs one repo's own tools and has "
            "no templates to save for new projects. Keep it in this project; for "
            "new ones, draft a recipe for the stack with the stack-recipe skill, "
            'without "adopted".'
        )
    if read_proofs(target).get(stack) != recipe_hash(data):
        raise AnswersError(
            f'recipes.{stack}: not proven since it last changed. Run "alpha recipe '
            f'try {target} {stack}" until it prints ok, then save it.'
        )
    folder = source.user / USER_RECIPES
    saved = folder / f"{stack}.toml"
    if saved.exists() or (folder / stack).exists():
        raise AnswersError(
            f"recipes.{stack}: you already saved a {stack} recipe in {folder}. Keep "
            f"using it, or remove {saved} and {folder / stack} to save this one."
        )
    answers = read_record(target, PROJECT_JSON) or {}
    slug = str(obj(answers.get("identity", {}), "identity").get("slug") or target.name)
    shown = "".join(c if c.isprintable() else "?" for c in slug)
    templates: dict[str, str] = dict(data["templates"])
    fields = {k: v for k, v in data.items() if k not in ("templates", "proven")}
    toml = {"stack": stack, "proven": False, **fields}
    toml["files"] = {rel: _template_name(rel) for rel in templates}
    try:
        text = (
            f"# Drafted in the {shown} interview and proven there; less proven than "
            "the kit's own.\n" + toml_write.dumps(toml)
        )
    except TypeError as e:
        raise AnswersError(
            f"recipes.{stack}: can't be written as TOML ({e}). Fix that value in "
            "the drafted recipe, try it again, then save it."
        ) from None
    try:
        (folder / stack).mkdir(parents=True)
        for rel, template in templates.items():
            path = folder / stack / _template_name(rel)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(template)
        saved.write_text(text)
    except BaseException:
        shutil.rmtree(folder / stack, ignore_errors=True)
        saved.unlink(missing_ok=True)
        raise
    return saved
