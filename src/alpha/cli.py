import argparse
import json
import os
import sys
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

from alpha import (
    VERSION,
    adopt,
    answers,
    apply,
    baseline,
    defaults,
    hooks_wiring,
    purge,
    recipe_cli,
    registry,
    toml_write,
)
from alpha.areas import AREAS
from alpha.generate import (
    GenerateError,
    bootstrap,
    load_project_principles,
)
from alpha.gitops import commit, update_branch
from alpha.plan_check import PlanError, check_plan_file
from alpha.records import PROJECT_JSON
from alpha.run_status import RunError, clean_run, record_line, run_status
from alpha.shell import GitError, git
from alpha.status import print_session_start, status

PLUGIN_ROOT: Path = Path(__file__).resolve().parents[2]

AddParser = Callable[..., argparse.ArgumentParser]
Handler = Callable[[argparse.Namespace], int]


def _exits(code: int, *errors: type[Exception]) -> Callable[[Handler], Handler]:
    """Print any of `errors` a command raises on stderr and exit with `code`."""

    def wrap(run: Handler) -> Handler:
        def handler(args: argparse.Namespace) -> int:
            try:
                return run(args)
            except errors as e:
                print(e, file=sys.stderr)
                return code

        return handler

    return wrap


def _kit_source() -> defaults.Source:
    return defaults.locate_source(PLUGIN_ROOT, os.environ, Path.home())


def _version(_args: argparse.Namespace) -> int:
    print(VERSION)
    return 0


def _add_version(add: AddParser) -> None:
    parser = add("version", help="print the alpha version")
    parser.set_defaults(handler=_version)


@_exits(3, defaults.DefaultsError)
def _defaults_show(args: argparse.Namespace) -> int:
    source = _kit_source()
    merged = defaults.load_defaults(source)
    mine = None if source.user is None else source.user / defaults.USER_OVERRIDES
    has_mine = mine is not None and mine.is_file()
    if args.json:
        info = {
            "path": str(source.path),
            "checkout": source.checkout,
            "user_defaults": str(mine) if has_mine else None,
        }
        print(json.dumps({"source": info, "defaults": merged}, indent=2))
    else:
        where = "alpha checkout (ALPHA_SOURCE)" if source.checkout else "alpha plugin"
        print(f"kit defaults from the {where} at {source.path}")
        if has_mine:
            print(f"with your defaults from {mine}")
        print(toml_write.dumps(merged), end="")
    return 0


@_exits(3, defaults.DefaultsError)
def _defaults_set(args: argparse.Namespace) -> int:
    setting = defaults.Setting(args.key, args.value, args.project, args.reason)
    saved = defaults.set_default(_kit_source(), setting, date.today())
    print(f"saved: {args.key} = {args.value} in {saved}; new projects use it")
    return 0


def _add_defaults(add: AddParser) -> None:
    group = add("defaults", help="show the defaults, or save one of your own")
    sub = group.add_subparsers(dest="defaults_command", required=True)
    show = sub.add_parser("show", help="print the merged kit defaults")
    show.add_argument("--json", action="store_true", help="machine-readable output")
    show.set_defaults(handler=_defaults_show)
    save = sub.add_parser(
        "set", help="save a default for your future projects (after user consent)"
    )
    save.add_argument(
        "--key", required=True, help="dotted key, e.g. testing.diff_coverage"
    )
    save.add_argument("--value", required=True, help="TOML value, or a plain string")
    save.add_argument("--project", required=True, help="project that prompted this")
    save.add_argument("--reason", required=True, help="why the default changes")
    save.set_defaults(handler=_defaults_set)


@_exits(1, answers.AnswersError)
def _answers_check(args: argparse.Namespace) -> int:
    answers.load_answers(args.path, args.area or AREAS)
    print("ok")
    return 0


def _answers_input(given: str | None) -> str:
    if given is not None:
        return given
    how = "Pass the answers as one argument: answers write <target> --json '{...}'"
    if sys.stdin.isatty():
        raise answers.AnswersError(f"input: no answers given. {how}")
    try:
        return sys.stdin.read()
    except UnicodeDecodeError:
        raise answers.AnswersError(
            f"input: the answers aren't valid UTF-8 text. {how}"
        ) from None


@_exits(3, answers.AnswersError)
def _answers_write(args: argparse.Namespace) -> int:
    answers.write_answers(args.target, _answers_input(args.json))
    print("ok")
    return 0


def _add_answers(add: AddParser) -> None:
    group = add("answers", help="work with the interview answers file")
    sub = group.add_subparsers(dest="answers_command", required=True)
    check = sub.add_parser("check", help="validate an answers file")
    check.add_argument("path", type=Path, help="usually .claude/alpha/project.json")
    check.add_argument(
        "--area",
        action="append",
        choices=AREAS,
        help="only require this area to be done (repeatable)",
    )
    check.set_defaults(handler=_answers_check)
    write = sub.add_parser(
        "write", help="merge a JSON object from stdin into the answers file"
    )
    write.add_argument("target", type=Path, help="the folder being set up")
    write.add_argument("--json", help="the JSON object to merge (default: stdin)")
    write.set_defaults(handler=_answers_write)


def _recipe_errors(run: Handler) -> Handler:
    @_exits(3, defaults.DefaultsError)
    def handler(args: argparse.Namespace) -> int:
        try:
            return run(args)
        except answers.AnswersError as e:
            print(e, file=sys.stderr)
            return 3 if e.where == PROJECT_JSON else 1
        except OSError as e:
            print(
                f"Could not write {e.filename or 'a file'}: {e.strerror or e}. Check "
                "permissions and free space, then retry.",
                file=sys.stderr,
            )
            return 3

    return handler


@_recipe_errors
def _recipe_list(_args: argparse.Namespace) -> int:
    print("\n".join(recipe_cli.list_recipes()))
    return 0


@_recipe_errors
def _recipe_check(args: argparse.Namespace) -> int:
    recipe_cli.check(args.target, args.stack)
    print("ok")
    return 0


@_recipe_errors
def _recipe_try(args: argparse.Namespace) -> int:
    report: list[str] = []
    problem = recipe_cli.try_recipe(args.target, args.stack, report)
    if problem:
        print(problem, file=sys.stderr)
        return 1
    where = f" {report[0]}" if report else ""
    print(f"ok: {args.stack} recipe proven{where}")
    for line in report[1:]:
        print(f"  {line} (to baseline)")
    return 0


@_recipe_errors
def _recipe_save(args: argparse.Namespace) -> int:
    saved = recipe_cli.save_recipe(args.target, args.stack, _kit_source())
    print(f"saved: {args.stack} recipe in {saved}; new projects can use it")
    return 0


def _add_recipe(add: AddParser) -> None:
    group = add("recipe", help="kit recipes and drafted ones")
    sub = group.add_subparsers(dest="recipe_command", required=True)
    kit = sub.add_parser("list", help="the kit's stacks")
    kit.set_defaults(handler=_recipe_list)
    for name, text, handler in (
        ("check", "validate a drafted recipe", _recipe_check),
        ("try", "prove a drafted recipe in a scratch folder", _recipe_try),
    ):
        drafted = sub.add_parser(name, help=text)
        drafted.add_argument("target", type=Path, help="the folder being set up")
        drafted.add_argument("stack", help="the drafted recipe's stack, e.g. rust")
        drafted.set_defaults(handler=handler)
    save = sub.add_parser(
        "save", help="save a proven drafted recipe for your future projects"
    )
    save.add_argument("target", type=Path, help="the generated project")
    save.add_argument("stack", help="the drafted recipe's stack, e.g. rust")
    save.set_defaults(handler=_recipe_save)


def _registry_errors(run: Handler) -> Handler:
    return _exits(3, defaults.DefaultsError)(_exits(1, answers.AnswersError)(run))


def _print_tools(tools: list[registry.Tool]) -> None:
    for t in tools:
        stacks = ",".join(t.stacks) or "all"
        print(f"{t.id}\t{t.category}\t{t.last_reviewed}\t{stacks}")


@_registry_errors
def _registry_list(args: argparse.Namespace) -> int:
    reg = registry.load_registry(_kit_source())
    _print_tools(reg.for_stack(args.stack) if args.stack else reg.all())
    return 0


def _describe_tool(t: registry.Tool) -> str:
    lines = [
        f"{t.id}: {t.name} (https://github.com/{t.repo})",
        f"category: {t.category}",
        f"stacks: {', '.join(t.stacks) or 'all'}",
        f"last reviewed: {t.last_reviewed}",
        f"rationale: {t.rationale}",
        f"limitations: {t.limitations}",
    ]
    if t.pin:
        lines += [
            f"mise: {t.pin.mise}@{t.pin.version}",
            f"command: {t.pin.command}",
            f"exit code on a violation: {t.pin.fails_with}",
        ]
    return "\n".join(lines)


@_registry_errors
def _registry_show(args: argparse.Namespace) -> int:
    print(_describe_tool(registry.load_registry(_kit_source()).tool(args.id)))
    return 0


@_registry_errors
def _registry_stale(_args: argparse.Namespace) -> int:
    _print_tools(registry.load_registry(_kit_source()).stale(date.today()))
    return 0


@_registry_errors
def _registry_outdated(_args: argparse.Namespace) -> int:
    source = _kit_source()
    reg = registry.load_registry(source)
    cooldown_days = defaults.load_defaults(source)["dependencies"]["cooldown_days"]

    from alpha import github  # noqa: PLC0415 (startup budget; CONTRIBUTING, Exceptions)

    behind = 0
    try:
        for action in reg.actions():
            newer = registry.newer_release(
                action, github.releases(action.repo), date.today(), cooldown_days
            )
            if newer is not None:
                sha = github.tag_commit(action.repo, newer.tag)
                print(f"{action.repo}\t{action.version}\t{newer.tag}\t{sha}")
                behind += 1
    except github.GitHubError as e:
        print(e, file=sys.stderr)
        return 3
    if behind:
        print(
            f"Registry actions with a release at least {cooldown_days} days old: "
            f"{behind}. Put each one's tag and sha in registry/actions.toml, in "
            "the kit recipes under recipes/ and in the workflows under .github/ "
            "that use it.",
            file=sys.stderr,
        )
    return 1 if behind else 0


def _add_registry(add: AddParser) -> None:
    group = add("registry", help="the reviewed tool registry")
    sub = group.add_subparsers(dest="registry_command", required=True)
    tools = sub.add_parser("list", help="tool ids with their category")
    tools.add_argument("--stack", help="only this stack's tools and the cross-cutting")
    tools.set_defaults(handler=_registry_list)
    show = sub.add_parser("show", help="one tool's rationale, limits and pin")
    show.add_argument("id", help="a tool id from `alpha registry list`")
    show.set_defaults(handler=_registry_show)
    stale = sub.add_parser("stale", help="tools not reviewed in the last 180 days")
    stale.set_defaults(handler=_registry_stale)
    outdated = sub.add_parser(
        "outdated", help="actions with a newer release past the update cooldown"
    )
    outdated.set_defaults(handler=_registry_outdated)


def _adopt_errors(run: Handler) -> Handler:
    refusals = (adopt.AdoptError, answers.AnswersError, GenerateError)
    return _exits(3, defaults.DefaultsError)(_exits(1, *refusals)(run))


@_adopt_errors
def _adopt_survey(args: argparse.Namespace) -> int:
    target: Path = args.target
    result = adopt.survey(target, _kit_source())
    if args.save:
        answers.save_adoption(
            target, {**adopt.saved_adoption(target), "survey": result}
        )
    print(json.dumps(result, indent=2))
    return 0


@_adopt_errors
def _adopt_gaps(args: argparse.Namespace) -> int:
    target: Path = args.target
    source = _kit_source()
    found = adopt.gaps(
        answers.load_answers(target / PROJECT_JSON), defaults.load_defaults(source)
    )
    print(json.dumps(found, indent=2))
    if args.save:
        saved = adopt.saved_adoption(target)
        before = list(saved.get("steps", []))
        steps = adopt.merge_steps(before, found)
        answers.save_adoption(target, {**saved, "steps": steps})
        print(f"Added {len(steps) - len(before)} steps to adoption.steps.")
    return 0


def _adopt_step(report: Callable[[argparse.Namespace], str]) -> Handler:
    """A command on the compliance plan's steps that prints what `report` says.
    It refuses a wrong ALPHA_SOURCE first, as the other adopt commands do."""

    @_adopt_errors
    def handler(args: argparse.Namespace) -> int:
        _kit_source()
        print(report(args))
        return 0

    return handler


_RECORD = (
    "Then run alpha update and alpha commit --body '<why>' so "
    "docs/alpha/adoption.md shows it."
)


@_adopt_step
def _adopt_next(args: argparse.Namespace) -> str:
    a = answers.load_answers(args.target / PROJECT_JSON)
    found, why = answers.next_step(a.steps)
    return f"Next: {adopt.describe_step(found)}" if found else why


@_adopt_step
def _adopt_start(args: argparse.Namespace) -> str:
    started = adopt.start(args.target, args.step)
    return f"{started.id} is in progress on {started.branch}. {_RECORD}"


@_adopt_step
def _adopt_done(args: argparse.Namespace) -> str:
    report = adopt.done(args.target, args.step, args.confirmed_by_user)
    return "\n".join([*report, f"{args.step} is done. {_RECORD}"])


@_adopt_step
def _adopt_drop(args: argparse.Namespace) -> str:
    adopt.drop(args.target, args.step, args.reason)
    return f"{args.step} is dropped. {_RECORD}"


def _add_adopt(add: AddParser) -> None:
    group = add("adopt", help="bring an existing repo under alpha")
    sub = group.add_subparsers(dest="adopt_command", required=True)
    survey = sub.add_parser("survey", help="what the repo already has, as JSON")
    survey.add_argument("target", type=Path, help="the repository's root")
    survey.add_argument(
        "--save", action="store_true", help="also store it in adoption.json"
    )
    survey.set_defaults(handler=_adopt_survey)
    gaps = sub.add_parser("gaps", help="the compliance steps the answers call for")
    gaps.add_argument("target", type=Path, help="the repository's root")
    gaps.add_argument(
        "--save", action="store_true", help="add the new ones to adoption.steps"
    )
    gaps.set_defaults(handler=_adopt_gaps)
    ready = sub.add_parser("next", help="the next ready step of the compliance plan")
    ready.add_argument("target", type=Path, help="the adopted repo")
    ready.set_defaults(handler=_adopt_next)
    start = sub.add_parser("start", help="mark a step in progress")
    start.add_argument("target", type=Path, help="the adopted repo")
    start.add_argument("step", help="the step id")
    start.set_defaults(handler=_adopt_start)
    done = sub.add_parser("done", help="check a step's acceptance; mark it done")
    done.add_argument("target", type=Path, help="the adopted repo")
    done.add_argument("step", help="the step id")
    done.add_argument(
        "--confirmed-by-user",
        action="store_true",
        help="the user confirmed the step's confirm conditions",
    )
    done.set_defaults(handler=_adopt_done)
    drop = sub.add_parser("drop", help="drop a step the user agreed to drop")
    drop.add_argument("target", type=Path, help="the adopted repo")
    drop.add_argument("step", help="the step id")
    drop.add_argument("--reason", required=True, help="why the step isn't needed")
    drop.set_defaults(handler=_adopt_drop)


@_exits(1, baseline.BaselineError)
def _baseline_show(args: argparse.Namespace) -> int:
    rows = baseline.show(args.target)
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        print(baseline.describe(rows, args.target))
    return 0


@_exits(1, baseline.BaselineError)
def _baseline_capture(args: argparse.Namespace) -> int:
    if args.all:
        lines = baseline.capture_missing(args.target)
        print("\n".join(lines) or "Every baselined check is captured.")
    else:
        print(baseline.capture(args.target, args.check))
    return 0


@_exits(1, baseline.BaselineError)
def _baseline_tighten(args: argparse.Namespace) -> int:
    changed, problems = baseline.tighten(args.target)
    for path in changed:
        print(f"tightened: {path} (commit it)")
    if not changed and not problems:
        print("Every baseline already matches its findings.")
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


def _add_baseline(add: AddParser) -> None:
    group = add("baseline", help="an adopted project's baselines")
    sub = group.add_subparsers(dest="baseline_command", required=True)
    show = sub.add_parser("show", help="the findings each baseline holds")
    show.add_argument("target", type=Path, help="the project")
    show.add_argument("--json", action="store_true", help="machine-readable output")
    show.set_defaults(handler=_baseline_show)
    capture = sub.add_parser(
        "capture", help="record a check's findings as its baseline"
    )
    capture.add_argument("target", type=Path, help="the project")
    which = capture.add_mutually_exclusive_group(required=True)
    which.add_argument("--check", help="the check id, e.g. typecheck:api")
    which.add_argument(
        "--all", action="store_true", help="every listed check not yet captured"
    )
    capture.set_defaults(handler=_baseline_capture)
    tighten = sub.add_parser("tighten", help="lower each baseline to what's left")
    tighten.add_argument("target", type=Path, help="the project")
    tighten.set_defaults(handler=_baseline_tighten)


@_exits(1, PlanError)
def _plan_check(args: argparse.Namespace) -> int:
    problems = check_plan_file(args.plan)
    for problem in problems:
        print(problem, file=sys.stderr)
    if not problems:
        print(
            "ok: every path, task reference and commit subject in the plan checks out"
        )
    return 1 if problems else 0


def _add_plan(add: AddParser) -> None:
    group = add("plan", help="check a full-track plan")
    sub = group.add_subparsers(dest="plan_command", required=True)
    check = sub.add_parser(
        "check",
        help="every path a task lists exists or is new as its verb says, and every "
        "task reference names a task the plan has",
    )
    check.add_argument("plan", type=Path, help="a full-track folder or its plan.md")
    check.set_defaults(handler=_plan_check)


@_exits(1, RunError)
def _status(args: argparse.Namespace) -> int:
    if args.build is not None:
        print(run_status(args.target, args.build or None))
        return 0
    found = status(args.target)
    print(found.name + (f": {found.detail}" if found.detail else ""))
    return 0


def _add_status(add: AddParser) -> None:
    parser = add("status", help="the folder's state, for /alpha:install")
    parser.add_argument(
        "target", type=Path, nargs="?", default=Path("."), help="the folder"
    )
    parser.add_argument(
        "--build",
        nargs="?",
        const="",
        metavar="SLUG",
        help="instead, the state of the newest full-track build in any of the "
        "repository's worktrees, or of the one whose folder ends in SLUG",
    )
    parser.set_defaults(handler=_status)


def _session_start(args: argparse.Namespace) -> int:
    return print_session_start(args.target)


def _add_session_start(add: AddParser) -> None:
    parser = add(
        "session-start",
        help="print the plugin's SessionStart hook output for the project; the "
        "plugin's hook runs it",
    )
    parser.add_argument("target", type=Path, help="the project's root")
    parser.set_defaults(handler=_session_start)


@_exits(1, GenerateError, answers.AnswersError)
def _update_branch(args: argparse.Namespace) -> int:
    print(update_branch(args.target))
    return 0


def _add_update_branch(add: AddParser) -> None:
    parser = add(
        "update-branch",
        help="where an update commits: here, or a new chore/update-alpha from main; "
        "refuses what would bury work",
    )
    parser.add_argument("target", type=Path, help="a project alpha is installed in")
    parser.set_defaults(handler=_update_branch)


@_exits(1, RunError)
def _build_clean(args: argparse.Namespace) -> int:
    removed, problems = clean_run(args.target, args.slug, args.scratch)
    for path in removed:
        print(path)
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


@_exits(1, RunError)
def _build_record(args: argparse.Namespace) -> int:
    how = (
        "Pass exactly one ledger line on stdin, in a quoted heredoc so no quoting "
        f"breaks it: alpha build record {args.target} {args.slug} <<'EOF'"
    )
    try:
        lines = [line.strip() for line in sys.stdin.read().splitlines()]
    except UnicodeDecodeError:
        print(f"Nothing recorded: stdin isn't UTF-8 text. {how}", file=sys.stderr)
        return 1
    given = [line for line in lines if line]
    if len(given) != 1:
        print(
            f"Nothing recorded: stdin held {len(given)} lines. {how}", file=sys.stderr
        )
        return 1
    print(record_line(args.target, args.slug, given[0], time.time()))
    return 0


def _add_build(add: AddParser) -> None:
    group = add("build", help="a full-track build's notes")
    sub = group.add_subparsers(dest="build_command", required=True)
    clean = sub.add_parser(
        "clean",
        help="remove a finished build's ledger and its scratch folder under the "
        "git dir with the check trees in it, and the agent records and heartbeat "
        "once no other ledger is in its worktree; other notes, the worktree and "
        "its branch stay",
    )
    clean.add_argument("target", type=Path, help="any worktree of the repository")
    clean.add_argument("slug", help="the build's notes folder, or its end")
    clean.add_argument(
        "--scratch",
        action="store_true",
        help="remove only the check trees and scratch, keeping the ledger, "
        "reports, heartbeat and agent records; run it between tasks, while no "
        "subagent checks a commit",
    )
    clean.set_defaults(handler=_build_clean)
    record = sub.add_parser(
        "record",
        help="append one line to a build's ledger, read from stdin: checked, "
        "time-stamped, a ruling numbered; moves the heartbeat",
    )
    record.add_argument("target", type=Path, help="any worktree of the repository")
    record.add_argument("slug", help="the build's notes folder, or its end")
    record.set_defaults(handler=_build_record)


def _project_command(
    command: str,
) -> Callable[[Callable[[argparse.Namespace], None]], Handler]:
    """A command that writes to a project, and names `command` as the one to
    rerun when it can't write a file."""

    def wrap(run: Callable[[argparse.Namespace], None]) -> Handler:
        @_exits(
            1,
            GenerateError,
            answers.AnswersError,
            defaults.DefaultsError,
            adopt.AdoptError,
        )
        def handler(args: argparse.Namespace) -> int:
            try:
                run(args)
            except OSError as e:
                print(
                    f"Could not write {e.filename or args.target}: {e.strerror or e}. "
                    "Check permissions and free space, then rerun "
                    f'"alpha {command} {args.target}".',
                    file=sys.stderr,
                )
                return 1
            return 0

        return handler

    return wrap


def _write_render(target: Path, dry_run: bool, updating: bool) -> None:
    plan = apply.plan(target, PLUGIN_ROOT, _kit_source(), date.today())
    if updating and plan.mode != "update":
        raise GenerateError(
            f"alpha isn't installed in {target}, so there is nothing to update. "
            "Run /alpha:install there."
        )
    flags = "--capture-baselines" if plan.mode == "adopt" else ""
    print(apply.describe(plan, target, flags))
    if dry_run:
        print(apply.plan_diff(plan, target), end="")
        return
    if plan.mode == "update" and not plan.changes and not plan.new_components:
        return
    for note in apply.write(target, plan):
        print(note)
    if plan.mode != "update":
        print(f'Next: "alpha bootstrap {target}", then "alpha commit {target}".')
    else:
        print(
            f"Next: \"alpha commit {target} --body '<why>'\" commits these files in "
            "one commit and records this render as the base of the next update; "
            "don't commit them by hand."
        )


@_project_command("apply")
def _apply(args: argparse.Namespace) -> None:
    _write_render(args.target, args.dry_run, updating=False)


def _add_apply(add: AddParser) -> None:
    parser = add(
        "apply",
        help="write alpha's files: a new project, an adoption on chore/adopt-alpha, "
        "or an update",
    )
    parser.add_argument("target", type=Path, help="the folder holding the answers")
    parser.add_argument(
        "--dry-run", action="store_true", help="show the changes, write nothing"
    )
    parser.set_defaults(handler=_apply)


@_project_command("update")
def _update(args: argparse.Namespace) -> None:
    _write_render(args.target, args.dry_run, updating=True)


def _add_update(add: AddParser) -> None:
    parser = add("update", help="bring alpha's files to the answers and this kit")
    parser.add_argument("target", type=Path, help="a project alpha is installed in")
    parser.add_argument(
        "--dry-run", action="store_true", help="show the changes, write nothing"
    )
    parser.set_defaults(handler=_update)


@_project_command("bootstrap")
def _bootstrap(args: argparse.Namespace) -> None:
    only: list[str] = args.component
    principles = load_project_principles(args.target)
    bootstrap(args.target, principles, only, args.capture_baselines)
    names = ", ".join(only or [c["name"] for c in principles["components"]])
    print(f"Bootstrapped {names}: toolchains installed, tests green.")


def _add_bootstrap(add: AddParser) -> None:
    parser = add(
        "bootstrap", help="install toolchains, run the tests and repository checks"
    )
    parser.add_argument("target", type=Path, help="a generated project")
    parser.add_argument(
        "--component",
        action="append",
        default=[],
        help="bootstrap only this component (repeatable); the repository checks "
        "still run",
    )
    parser.add_argument(
        "--capture-baselines",
        action="store_true",
        help="record today's findings as each missing baseline (adopted projects)",
    )
    parser.set_defaults(handler=_bootstrap)


def _show_commits(target: Path, hashes: list[str]) -> None:
    noun = "commit" if len(hashes) == 1 else "commits"
    print(f"Committed {len(hashes)} {noun} in {target}:")
    print(git(target, "show", "-s", "--format=%h %s", *hashes).stdout, end="")


@_project_command("commit")
def _commit(args: argparse.Namespace) -> None:
    target: Path = args.target
    hashes, notes = commit(
        target, load_project_principles(target), args.trailer, args.body
    )
    if hashes:
        _show_commits(target, hashes)
    else:
        print(
            f"Nothing left to commit in {target}: the update's files are already "
            "committed. Recorded this render as the base of the next update."
        )
    for note in notes:
        print(note)


def _add_commit(add: AddParser) -> None:
    parser = add("commit", help="commit what apply or update wrote")
    parser.add_argument("target", type=Path, help="the project")
    parser.add_argument(
        "--body",
        help="why the update was made: an update is one commit and needs it; "
        "an install or adoption commits in groups and refuses it",
    )
    parser.add_argument("--trailer", action="append", default=[], help="commit trailer")
    parser.set_defaults(handler=_commit)


@_project_command("purge")
def _purge(args: argparse.Namespace) -> None:
    head, notes = purge.purge(
        args.target, PLUGIN_ROOT, _kit_source(), date.today(), args.trailer
    )
    _show_commits(args.target, [head])
    for note in notes:
        print(note)


def _add_purge(add: AddParser) -> None:
    parser = add("purge", help="remove alpha's hooks and files, and commit the removal")
    parser.add_argument("target", type=Path, help="a project alpha is installed in")
    parser.add_argument("--trailer", action="append", default=[], help="commit trailer")
    parser.set_defaults(handler=_purge)


@_project_command("hooks off")
def _hooks_off(args: argparse.Namespace) -> None:
    done = hooks_wiring.hooks_off(args.target, "hooks off")
    print("\n".join(done) or "alpha's hooks were already off.")


@_project_command("hooks on")
def _hooks_on(args: argparse.Namespace) -> None:
    done = hooks_wiring.hooks_on(args.target, "hooks on")
    print("\n".join(done) or "alpha's hooks were already on.")


def _add_hooks(add: AddParser) -> None:
    group = add("hooks", help="switch alpha's hooks off or back on")
    sub = group.add_subparsers(dest="hooks_command", required=True)
    off = sub.add_parser(
        "off", help="switch alpha's hooks off; deletes no file and commits nothing"
    )
    off.add_argument("target", type=Path, help="a project alpha is installed in")
    off.set_defaults(handler=_hooks_off)
    on = sub.add_parser("on", help="put back what hooks off took out")
    on.add_argument("target", type=Path, help="a project alpha is installed in")
    on.set_defaults(handler=_hooks_on)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="alpha")
    add = parser.add_subparsers(dest="command", required=True).add_parser
    _add_version(add)
    _add_defaults(add)
    _add_answers(add)
    _add_recipe(add)
    _add_registry(add)
    _add_adopt(add)
    _add_baseline(add)
    _add_plan(add)
    _add_status(add)
    _add_session_start(add)
    _add_update_branch(add)
    _add_build(add)
    _add_apply(add)
    _add_bootstrap(add)
    _add_commit(add)
    _add_purge(add)
    _add_hooks(add)
    _add_update(add)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except GitError as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
