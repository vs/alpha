import argparse
import json
import os
import sys
import time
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
_PROJECT_COMMANDS = (
    "apply",
    "bootstrap",
    "commit",
    "update",
    "hooks",
    "purge",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="alpha")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("version", help="print the alpha version")
    d = sub.add_parser("defaults", help="show the defaults, or save one of your own")
    dsub = d.add_subparsers(dest="defaults_command", required=True)
    show = dsub.add_parser("show", help="print the merged kit defaults")
    show.add_argument("--json", action="store_true", help="machine-readable output")
    dset = dsub.add_parser(
        "set", help="save a default for your future projects (after user consent)"
    )
    dset.add_argument(
        "--key", required=True, help="dotted key, e.g. testing.diff_coverage"
    )
    dset.add_argument("--value", required=True, help="TOML value, or a plain string")
    dset.add_argument("--project", required=True, help="project that prompted this")
    dset.add_argument("--reason", required=True, help="why the default changes")
    a = sub.add_parser("answers", help="work with the interview answers file")
    asub = a.add_subparsers(dest="answers_command", required=True)
    check = asub.add_parser("check", help="validate an answers file")
    check.add_argument("path", type=Path, help="usually .claude/alpha/project.json")
    check.add_argument(
        "--area",
        action="append",
        choices=AREAS,
        help="only require this area to be done (repeatable)",
    )
    awrite = asub.add_parser(
        "write", help="merge a JSON object from stdin into the answers file"
    )
    awrite.add_argument("target", type=Path, help="the folder being set up")
    awrite.add_argument("--json", help="the JSON object to merge (default: stdin)")
    r = sub.add_parser("recipe", help="kit recipes and drafted ones")
    rsub = r.add_subparsers(dest="recipe_command", required=True)
    rsub.add_parser("list", help="the kit's stacks")
    for name, text in (
        ("check", "validate a drafted recipe"),
        ("try", "prove a drafted recipe in a scratch folder"),
    ):
        rp = rsub.add_parser(name, help=text)
        rp.add_argument("target", type=Path, help="the folder being set up")
        rp.add_argument("stack", help="the drafted recipe's stack, e.g. rust")
    rsave = rsub.add_parser(
        "save", help="save a proven drafted recipe for your future projects"
    )
    rsave.add_argument("target", type=Path, help="the generated project")
    rsave.add_argument("stack", help="the drafted recipe's stack, e.g. rust")
    reg = sub.add_parser("registry", help="the reviewed tool registry")
    regsub = reg.add_subparsers(dest="registry_command", required=True)
    rlist = regsub.add_parser("list", help="tool ids with their category")
    rlist.add_argument("--stack", help="only this stack's tools and the cross-cutting")
    rshow = regsub.add_parser("show", help="one tool's rationale, limits and pin")
    rshow.add_argument("id", help="a tool id from `alpha registry list`")
    regsub.add_parser("stale", help="tools not reviewed in the last 180 days")
    regsub.add_parser(
        "outdated", help="actions with a newer release past the update cooldown"
    )
    ad = sub.add_parser("adopt", help="bring an existing repo under alpha")
    adsub = ad.add_subparsers(dest="adopt_command", required=True)
    asurvey = adsub.add_parser("survey", help="what the repo already has, as JSON")
    asurvey.add_argument("target", type=Path, help="the repository's root")
    asurvey.add_argument(
        "--save", action="store_true", help="also store it in adoption.json"
    )
    agaps = adsub.add_parser("gaps", help="the compliance steps the answers call for")
    agaps.add_argument("target", type=Path, help="the repository's root")
    agaps.add_argument(
        "--save", action="store_true", help="add the new ones to adoption.steps"
    )
    anext = adsub.add_parser("next", help="the next ready step of the compliance plan")
    anext.add_argument("target", type=Path, help="the adopted repo")
    astart = adsub.add_parser("start", help="mark a step in progress")
    astart.add_argument("target", type=Path, help="the adopted repo")
    astart.add_argument("step", help="the step id")
    adone = adsub.add_parser("done", help="check a step's acceptance; mark it done")
    adone.add_argument("target", type=Path, help="the adopted repo")
    adone.add_argument("step", help="the step id")
    adone.add_argument(
        "--confirmed-by-user",
        action="store_true",
        help="the user confirmed the step's confirm conditions",
    )
    adrop = adsub.add_parser("drop", help="drop a step the user agreed to drop")
    adrop.add_argument("target", type=Path, help="the adopted repo")
    adrop.add_argument("step", help="the step id")
    adrop.add_argument("--reason", required=True, help="why the step isn't needed")
    b = sub.add_parser("baseline", help="an adopted project's baselines")
    bsub = b.add_subparsers(dest="baseline_command", required=True)
    bshow = bsub.add_parser("show", help="the findings each baseline holds")
    bshow.add_argument("target", type=Path, help="the project")
    bshow.add_argument("--json", action="store_true", help="machine-readable output")
    bcap = bsub.add_parser("capture", help="record a check's findings as its baseline")
    bcap.add_argument("target", type=Path, help="the project")
    which = bcap.add_mutually_exclusive_group(required=True)
    which.add_argument("--check", help="the check id, e.g. typecheck:api")
    which.add_argument(
        "--all", action="store_true", help="every listed check not yet captured"
    )
    btight = bsub.add_parser("tighten", help="lower each baseline to what's left")
    btight.add_argument("target", type=Path, help="the project")
    pl = sub.add_parser("plan", help="check a full-track plan")
    plsub = pl.add_subparsers(dest="plan_command", required=True)
    plcheck = plsub.add_parser(
        "check",
        help="every path a task lists exists or is new as its verb says, and every "
        "task reference names a task the plan has",
    )
    plcheck.add_argument("plan", type=Path, help="a full-track folder or its plan.md")
    st = sub.add_parser("status", help="the folder's state, for /alpha:install")
    st.add_argument(
        "target", type=Path, nargs="?", default=Path("."), help="the folder"
    )
    st.add_argument(
        "--build",
        nargs="?",
        const="",
        metavar="SLUG",
        help="instead, the state of the newest full-track build in any of the "
        "repository's worktrees, or of the one whose folder ends in SLUG",
    )
    ss = sub.add_parser(
        "session-start",
        help="print the plugin's SessionStart hook output for the project; the "
        "plugin's hook runs it",
    )
    ss.add_argument("target", type=Path, help="the project's root")
    ub = sub.add_parser(
        "update-branch",
        help="where an update commits: here, or a new chore/update-alpha from main; "
        "refuses what would bury work",
    )
    ub.add_argument("target", type=Path, help="a project alpha is installed in")
    bd = sub.add_parser("build", help="a full-track build's notes")
    bdsub = bd.add_subparsers(dest="build_command", required=True)
    bdclean = bdsub.add_parser(
        "clean",
        help="remove a finished build's ledger and its scratch folder under the "
        "git dir with the check trees in it, and the agent records and heartbeat "
        "once no other ledger is in its worktree; other notes, the worktree and "
        "its branch stay",
    )
    bdclean.add_argument("target", type=Path, help="any worktree of the repository")
    bdclean.add_argument("slug", help="the build's notes folder, or its end")
    bdclean.add_argument(
        "--scratch",
        action="store_true",
        help="remove only the check trees and scratch, keeping the ledger, "
        "reports, heartbeat and agent records; run it between tasks, while no "
        "subagent checks a commit",
    )
    bdrecord = bdsub.add_parser(
        "record",
        help="append one line to a build's ledger, read from stdin: checked, "
        "time-stamped, a ruling numbered; moves the heartbeat",
    )
    bdrecord.add_argument("target", type=Path, help="any worktree of the repository")
    bdrecord.add_argument("slug", help="the build's notes folder, or its end")
    ap = sub.add_parser(
        "apply",
        help="write alpha's files: a new project, an adoption on chore/adopt-alpha, "
        "or an update",
    )
    ap.add_argument("target", type=Path, help="the folder holding the answers")
    ap.add_argument(
        "--dry-run", action="store_true", help="show the changes, write nothing"
    )
    boot = sub.add_parser(
        "bootstrap", help="install toolchains, run the tests and repository checks"
    )
    boot.add_argument("target", type=Path, help="a generated project")
    boot.add_argument(
        "--component",
        action="append",
        default=[],
        help="bootstrap only this component (repeatable); the repository checks "
        "still run",
    )
    boot.add_argument(
        "--capture-baselines",
        action="store_true",
        help="record today's findings as each missing baseline (adopted projects)",
    )
    cm = sub.add_parser("commit", help="commit what apply or update wrote")
    cm.add_argument("target", type=Path, help="the project")
    cm.add_argument(
        "--body",
        help="why the update was made: an update is one commit and needs it; "
        "an install or adoption commits in groups and refuses it",
    )
    cm.add_argument("--trailer", action="append", default=[], help="commit trailer")
    pu = sub.add_parser(
        "purge", help="remove alpha's hooks and files, and commit the removal"
    )
    pu.add_argument("target", type=Path, help="a project alpha is installed in")
    pu.add_argument("--trailer", action="append", default=[], help="commit trailer")
    ho = sub.add_parser("hooks", help="switch alpha's hooks off or back on")
    hosub = ho.add_subparsers(dest="hooks_command", required=True)
    hoff = hosub.add_parser(
        "off", help="switch alpha's hooks off; deletes no file and commits nothing"
    )
    hoff.add_argument("target", type=Path, help="a project alpha is installed in")
    hon = hosub.add_parser("on", help="put back what hooks off took out")
    hon.add_argument("target", type=Path, help="a project alpha is installed in")
    up = sub.add_parser(
        "update", help="bring alpha's files to the answers and this kit"
    )
    up.add_argument("target", type=Path, help="a project alpha is installed in")
    up.add_argument(
        "--dry-run", action="store_true", help="show the changes, write nothing"
    )
    return parser


def _defaults(args: argparse.Namespace) -> int:
    try:
        source = defaults.locate_source(PLUGIN_ROOT, os.environ, Path.home())
        if args.defaults_command == "set":
            saved = defaults.set_default(
                source, args.key, args.value, args.project, args.reason, date.today()
            )
            print(f"saved: {args.key} = {args.value} in {saved}; new projects use it")
            return 0
        merged = defaults.load_defaults(source)
    except defaults.DefaultsError as e:
        print(e, file=sys.stderr)
        return 3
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


def _answers(args: argparse.Namespace) -> int:
    if args.answers_command == "write":
        try:
            answers.write_answers(args.target, _answers_input(args.json))
        except answers.AnswersError as e:
            print(e, file=sys.stderr)
            return 3
        print("ok")
        return 0
    try:
        answers.load_answers(args.path, args.area or AREAS)
    except answers.AnswersError as e:
        print(e, file=sys.stderr)
        return 1
    print("ok")
    return 0


def _recipe(args: argparse.Namespace) -> int:
    try:
        if args.recipe_command == "list":
            print("\n".join(recipe_cli.list_recipes()))
            return 0
        if args.recipe_command == "check":
            recipe_cli.check(args.target, args.stack)
            print("ok")
            return 0
        if args.recipe_command == "save":
            source = defaults.locate_source(PLUGIN_ROOT, os.environ, Path.home())
            saved = recipe_cli.save_recipe(args.target, args.stack, source)
            print(f"saved: {args.stack} recipe in {saved}; new projects can use it")
            return 0
        report: list[str] = []
        problem = recipe_cli.try_recipe(args.target, args.stack, report)
    except defaults.DefaultsError as e:
        print(e, file=sys.stderr)
        return 3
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
    if problem:
        print(problem, file=sys.stderr)
        return 1
    where = f" {report[0]}" if report else ""
    print(f"ok: {args.stack} recipe proven{where}")
    for line in report[1:]:
        print(f"  {line} (to baseline)")
    return 0


def _registry_outdated(reg: registry.Registry, cooldown_days: int) -> int:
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


def _registry(args: argparse.Namespace) -> int:
    try:
        source = defaults.locate_source(PLUGIN_ROOT, os.environ, Path.home())
        reg = registry.load_registry(source)
        if args.registry_command == "outdated":
            cooldown = defaults.load_defaults(source)["dependencies"]["cooldown_days"]
            return _registry_outdated(reg, cooldown)
        if args.registry_command == "show":
            print(_describe_tool(reg.tool(args.id)))
            return 0
        if args.registry_command == "list":
            tools = reg.for_stack(args.stack) if args.stack else reg.all()
        else:
            tools = reg.stale(date.today())
    except defaults.DefaultsError as e:
        print(e, file=sys.stderr)
        return 3
    except answers.AnswersError as e:
        print(e, file=sys.stderr)
        return 1
    for t in tools:
        stacks = ",".join(t.stacks) or "all"
        print(f"{t.id}\t{t.category}\t{t.last_reviewed}\t{stacks}")
    return 0


def _adopt_gaps(target: Path, save: bool, source: defaults.Source) -> None:
    found = adopt.gaps(
        answers.load_answers(target / PROJECT_JSON), defaults.load_defaults(source)
    )
    print(json.dumps(found, indent=2))
    if save:
        saved = adopt.saved_adoption(target)
        before = list(saved.get("steps", []))
        steps = adopt.merge_steps(before, found)
        answers.save_adoption(target, {**saved, "steps": steps})
        print(f"Added {len(steps) - len(before)} steps to adoption.steps.")


_RECORD = (
    "Then run alpha update and alpha commit --body '<why>' so "
    "docs/alpha/adoption.md shows it."
)


def _adopt_step(args: argparse.Namespace) -> str:
    target: Path = args.target
    if args.adopt_command == "next":
        a = answers.load_answers(target / PROJECT_JSON)
        found, why = answers.next_step(a.steps)
        return f"Next: {adopt.describe_step(found)}" if found else why
    if args.adopt_command == "start":
        started = adopt.start(target, args.step)
        return f"{started.id} is in progress on {started.branch}. {_RECORD}"
    if args.adopt_command == "done":
        report = adopt.done(target, args.step, args.confirmed_by_user)
        return "\n".join([*report, f"{args.step} is done. {_RECORD}"])
    adopt.drop(target, args.step, args.reason)
    return f"{args.step} is dropped. {_RECORD}"


def _adopt(args: argparse.Namespace) -> int:
    target: Path = args.target
    try:
        source = defaults.locate_source(PLUGIN_ROOT, os.environ, Path.home())
        if args.adopt_command == "gaps":
            _adopt_gaps(target, args.save, source)
            return 0
        if args.adopt_command in ("next", "start", "done", "drop"):
            print(_adopt_step(args))
            return 0
        result = adopt.survey(target, source)
        if args.save:
            answers.save_adoption(
                target, {**adopt.saved_adoption(target), "survey": result}
            )
    except (adopt.AdoptError, answers.AnswersError, GenerateError) as e:
        print(e, file=sys.stderr)
        return 1
    except defaults.DefaultsError as e:
        print(e, file=sys.stderr)
        return 3
    print(json.dumps(result, indent=2))
    return 0


def _baseline(args: argparse.Namespace) -> int:
    target: Path = args.target
    try:
        if args.baseline_command == "show":
            rows = baseline.show(target)
            if args.json:
                print(json.dumps(rows, indent=2))
            else:
                print(baseline.describe(rows, target))
            return 0
        if args.baseline_command == "capture":
            if args.all:
                lines = baseline.capture_missing(target)
                print("\n".join(lines) or "Every baselined check is captured.")
            else:
                print(baseline.capture(target, args.check))
            return 0
        changed, problems = baseline.tighten(target)
    except baseline.BaselineError as e:
        print(e, file=sys.stderr)
        return 1
    for path in changed:
        print(f"tightened: {path} (commit it)")
    if not changed and not problems:
        print("Every baseline already matches its findings.")
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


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


def _bootstrap(target: Path, only: list[str], capture: bool) -> None:
    principles = load_project_principles(target)
    bootstrap(target, principles, only, capture)
    names = ", ".join(only or [c["name"] for c in principles["components"]])
    print(f"Bootstrapped {names}: toolchains installed, tests green.")


def _show_commits(target: Path, hashes: list[str]) -> None:
    noun = "commit" if len(hashes) == 1 else "commits"
    print(f"Committed {len(hashes)} {noun} in {target}:")
    if hashes:
        print(git(target, "show", "-s", "--format=%h %s", *hashes).stdout, end="")


def _commit(target: Path, trailers: list[str], body: str | None) -> None:
    hashes, notes = commit(target, load_project_principles(target), trailers, body)
    if hashes:
        _show_commits(target, hashes)
    else:
        print(
            f"Nothing left to commit in {target}: the update's files are already "
            "committed. Recorded this render as the base of the next update."
        )
    for note in notes:
        print(note)


def _apply(target: Path, dry_run: bool, updating: bool) -> None:
    source = defaults.locate_source(PLUGIN_ROOT, os.environ, Path.home())
    plan = apply.plan(target, PLUGIN_ROOT, source, date.today())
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


def _wiring(target: Path, on: bool) -> None:
    done = (
        hooks_wiring.hooks_on(target, "hooks on")
        if on
        else hooks_wiring.hooks_off(target, "hooks off")
    )
    state = "on" if on else "off"
    print("\n".join(done) if done else f"alpha's hooks were already {state}.")


def _purge(target: Path, trailers: list[str]) -> None:
    source = defaults.locate_source(PLUGIN_ROOT, os.environ, Path.home())
    head, notes = purge.purge(target, PLUGIN_ROOT, source, date.today(), trailers)
    _show_commits(target, [head])
    for note in notes:
        print(note)


def _plan(given: Path) -> int:
    try:
        problems = check_plan_file(given)
    except PlanError as e:
        print(e, file=sys.stderr)
        return 1
    for problem in problems:
        print(problem, file=sys.stderr)
    if not problems:
        print(
            "ok: every path, task reference and commit subject in the plan checks out"
        )
    return 1 if problems else 0


def _status(target: Path, build: str | None) -> int:
    if build is not None:
        try:
            print(run_status(target, build or None))
        except RunError as e:
            print(e, file=sys.stderr)
            return 1
        return 0
    found = status(target)
    print(found.name + (f": {found.detail}" if found.detail else ""))
    return 0


def _update_branch(target: Path) -> int:
    try:
        print(update_branch(target))
    except (GenerateError, answers.AnswersError) as e:
        print(e, file=sys.stderr)
        return 1
    return 0


def _clean_build(target: Path, slug: str, scratch_only: bool) -> int:
    try:
        removed, problems = clean_run(target, slug, scratch_only)
    except RunError as e:
        print(e, file=sys.stderr)
        return 1
    for path in removed:
        print(path)
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


def _record_build(target: Path, slug: str) -> int:
    how = (
        "Pass exactly one ledger line on stdin, in a quoted heredoc so no quoting "
        f"breaks it: alpha build record {target} {slug} <<'EOF'"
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
    try:
        print(record_line(target, slug, given[0], time.time()))
    except RunError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


def _project(args: argparse.Namespace) -> int:
    target: Path = args.target
    command = f"hooks {args.hooks_command}" if args.command == "hooks" else args.command
    rerun = f'"alpha {command} {target}"'
    try:
        if args.command in ("apply", "update"):
            _apply(target, args.dry_run, args.command == "update")
        elif args.command == "bootstrap":
            _bootstrap(target, args.component, args.capture_baselines)
        elif args.command == "purge":
            _purge(target, args.trailer)
        elif args.command == "hooks":
            _wiring(target, args.hooks_command == "on")
        else:
            _commit(target, args.trailer, args.body)
    except (
        GenerateError,
        answers.AnswersError,
        defaults.DefaultsError,
        adopt.AdoptError,
    ) as e:
        print(e, file=sys.stderr)
        return 1
    except OSError as e:
        print(
            f"Could not write {e.filename or target}: {e.strerror or e}. Check "
            f"permissions and free space, then rerun {rerun}.",
            file=sys.stderr,
        )
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _dispatch(args)
    except GitError as e:
        print(e, file=sys.stderr)
        return 1


def _dispatch(args: argparse.Namespace) -> int:
    if args.command == "version":
        print(VERSION)
        return 0
    if args.command == "defaults":
        return _defaults(args)
    if args.command == "answers":
        return _answers(args)
    if args.command == "recipe":
        return _recipe(args)
    if args.command == "registry":
        return _registry(args)
    if args.command == "baseline":
        return _baseline(args)
    if args.command == "adopt":
        return _adopt(args)
    if args.command == "plan":
        return _plan(args.plan)
    if args.command == "status":
        return _status(args.target, args.build)
    if args.command == "session-start":
        return print_session_start(args.target)
    if args.command == "update-branch":
        return _update_branch(args.target)
    if args.command == "build" and args.build_command == "record":
        return _record_build(args.target, args.slug)
    if args.command == "build":
        return _clean_build(args.target, args.slug, args.scratch)
    if args.command in _PROJECT_COMMANDS:
        return _project(args)
    return 2  # unreachable: argparse rejects unknown commands


if __name__ == "__main__":
    sys.exit(main())
