import argparse
import ast
import copy
import fcntl
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path
from typing import Any, cast

import _common
import pytest

from alpha import apply
from alpha.apply import Plan, plan, write
from alpha.areas import AREAS, PRODUCT_AREAS
from alpha.cli import PLUGIN_ROOT, build_parser
from alpha.defaults import Source
from alpha.generate import copied_files, load_project_principles
from alpha.gitops import commit
from alpha.recipes import load_recipe, record_proof, render_template
from alpha.records import INSTALLED_JSON, PROJECT_JSON
from alpha.render.docs import Facts

GenerateScenario = Callable[[Path, str], list[str]]

SCENARIOS = PLUGIN_ROOT / "tests" / "fixtures" / "scenarios"
SHIM = PLUGIN_ROOT / "bin" / "alpha"
TODAY = date(2026, 10, 19)


def facts(root: Path) -> Facts:
    """The facts of a project at `root` that has no dependency log or lock yet."""
    return Facts(root, TODAY.year, TODAY, logged={}, locked={})


def install(target: Path, today: date = TODAY) -> list[str]:
    """`alpha apply` on a folder that holds finished answers: what it wrote."""
    p = plan(target, PLUGIN_ROOT, Source(PLUGIN_ROOT, True), today)
    write(target, p)
    return sorted({*(c.path for c in p.changes), INSTALLED_JSON})


def kinds(p: Plan) -> dict[str, str]:
    return {c.path: c.kind for c in p.changes}


def text_of(p: Plan, path: str) -> str:
    text = next(c.text for c in p.changes if c.path == path)
    assert text is not None
    return text


def set_kit_version(target: Path, version: str) -> None:
    """`target`'s install record, as if the kit at `version` last wrote it."""
    path = target / INSTALLED_JSON
    data = json.loads(path.read_text())
    data["kit_version"] = version
    path.write_text(json.dumps(data))


def show_signatures(repo: Path, keys: Path) -> None:
    """Sign every later commit in `repo` with a throwaway SSH key that git can
    verify, and turn on log.showSignature: git log then prints a verification
    line beside its own output, as it does for a GitHub squash merge."""
    key = keys / "signing-key"
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True
    )
    signers = keys / "allowed-signers"
    public = key.with_suffix(".pub").read_text()
    signers.write_text(f'* namespaces="git" {public}')
    for name, value in (
        ("gpg.format", "ssh"),
        ("user.signingkey", str(key)),
        ("gpg.ssh.allowedSignersFile", str(signers)),
        ("commit.gpgSign", "true"),
        ("log.showSignature", "true"),
    ):
        git(repo, "config", name, value)


def place_answers(target: Path, scenario: str) -> Path:
    dest = target / ".claude" / "alpha" / "project.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SCENARIOS / f"{scenario}.json", dest)
    return dest


NEEDS_APPROVAL = ("changed", "dropped", "renamed")


def change_rows(change_list: Path) -> list[list[str]]:
    """The cells of each row of an overhaul change list, `| C<n> (<name>) | …`."""
    lines = change_list.read_text("utf-8").splitlines()
    return [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in lines
        if line.startswith("| C")
    ]


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout.strip()


def track_latin1_name(cwd: Path, name: str) -> None:
    """Track a file whose name starts with a byte that isn't UTF-8; only in
    the index, since macOS stores no such name."""
    blob = git(cwd, "hash-object", "-w", "/dev/null")
    entry = f"100644 {blob}\t".encode() + b"caf\xe9-" + name.encode() + b"\0"
    command = ["git", "update-index", "-z", "--index-info"]
    subprocess.run(command, cwd=cwd, input=entry, check=True)


# What git says in a folder that is no repository, translated but in the C locale.
NO_REPOSITORY = """case $LC_ALL in
C) echo 'fatal: not a git repository (or any of the parent directories): .git' >&2;;
*) echo 'Schwerwiegend: Kein Git-Repository' >&2;;
esac
exit 128"""


def stand_in_git(
    bindir: Path, monkeypatch: pytest.MonkeyPatch, does: str | None
) -> None:
    """Leave only `bindir` on the PATH, holding a `git` that runs the shell line
    `does`, or no git, and give git's long reads half a second."""
    bindir.mkdir()
    if does is not None:
        (bindir / "git").write_text(f"#!/bin/sh\n{does}\n")
        (bindir / "git").chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir))
    monkeypatch.setattr(_common, "GIT_READ_TIMEOUT", 0.5)


def fetch_from_origin(what: str, needed: Callable[[], list[str] | None]) -> None:
    """`git fetch <args>` from origin into this checkout, which CI clones at
    depth 1, failing with git's error and the command to run by hand.
    `needed` reads the checkout under the lock and gives the fetch's
    arguments, or None when it has what it needs."""
    git_dir = PLUGIN_ROOT / git(PLUGIN_ROOT, "rev-parse", "--git-common-dir")
    with (git_dir / "alpha-tests-fetch.lock").open("w") as lock:
        # The test workers share this checkout, and git refuses a fetch while
        # another one updates the shallow file.
        fcntl.flock(lock, fcntl.LOCK_EX)
        args = needed()
        if args is None:
            return
        command = ["git", "fetch", "-q", "--no-tags", *args]
        fetch = subprocess.run(
            command, cwd=PLUGIN_ROOT, capture_output=True, text=True, timeout=120
        )
    if fetch.returncode != 0:
        pytest.fail(
            f"can't fetch {what}: {fetch.stderr.strip()}; check the network, "
            f"or run `{' '.join(command)}` by hand, and rerun"
        )


def shallow() -> bool:
    return git(PLUGIN_ROOT, "rev-parse", "--is-shallow-repository") == "true"


def history_file(ref: str, path: str) -> str:
    """The file at `path` in the tag `ref`, fetched first when the checkout
    lacks it: at depth 1 in a shallow checkout, whole in a full one, which a
    depth-1 fetch would make shallow."""
    tag = f"refs/tags/{ref}"

    def needed() -> list[str] | None:
        has_tag = subprocess.run(
            ["git", "rev-parse", "-q", "--verify", tag],
            cwd=PLUGIN_ROOT,
            capture_output=True,
        )
        if has_tag.returncode == 0:
            return None
        depth = ["--depth=1"] if shallow() else []
        return [*depth, "origin", f"{tag}:{tag}"]

    fetch_from_origin(f"the tag {ref}", needed)
    return git(PLUGIN_ROOT, "show", f"{ref}:{path}")


def run_cli(*args: str, env: dict[str, str] | None = None):
    return subprocess.run(
        [sys.executable, str(SHIM), *args],
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
    )


CLI = '"${CLAUDE_PLUGIN_ROOT}/bin/alpha"'


def _subcommands(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    for action in parser._actions:
        if action.nargs == argparse.PARSER:
            return cast(dict[str, argparse.ArgumentParser], action.choices)
    return {}


def _options(parser: argparse.ArgumentParser) -> set[str]:
    return {flag for action in parser._actions for flag in action.option_strings}


def cli_calls(text: str) -> list[str]:
    """What follows each CLI call in a skill or agent prompt, past its frontmatter."""
    body = text.split("\n---\n", 1)[1] if text.startswith("---\n") else text
    return PROMPT_NAMES["CLI call"].findall(body)


PROMPT_NAMES: dict[str, re.Pattern[str]] = {
    "CLI call": re.compile(rf"{re.escape(CLI)} ([^`\n]*)"),
    "plugin path": re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]*[\w/])"),
    "skill": re.compile(r"/alpha:([a-z-]+)"),
    "skill or agent": re.compile(r"`alpha:([a-z-]+)`"),
    "copied file": re.compile(
        r"\.claude/(?:alpha/(?:hooks|checks)|skills|agents)/[\w./-]*\w"
    ),
    "principle": re.compile(r"\(`([a-z]+(?:-[a-z]+)+)`\)"),
    "playbook": re.compile(r"^\| [^|]+ \| `([a-z-]+\.md)` \|", re.M),
}

PROMPT_FILES: tuple[Path, ...] = tuple(
    path.relative_to(PLUGIN_ROOT)
    for pattern in (
        "skills/**/*.md",
        "agents/*.md",
        "project-files/skills/*/SKILL.md",
        "project-files/agents/*.md",
    )
    for path in sorted(PLUGIN_ROOT.glob(pattern))
)


def prompt_problems(path: Path, text: str) -> list[str]:
    """Each name the prompt at `path`, relative to the plugin, gives that
    doesn't exist: `<path>: <name> doesn't exist`. A kit prompt runs where
    the plugin is loaded; a copied one (`project-files/`) in a project,
    which has no plugin root."""
    kit = path.parts[0] != "project-files"
    names = [
        *_missing_commands(text),
        *_cli_outside_plugin_root(text, kit),
        *_missing_plugin_paths(text, kit),
        *_missing_skills_and_agents(text),
        *_missing_copied_files(text),
        *_missing_principles(text),
        *_missing_playbooks(path, text),
    ]
    return [f"{path}: {name} doesn't exist" for name in names]


def _missing_commands(text: str) -> list[str]:
    """The subcommands, options and areas the prompt's CLI calls give that
    argparse lacks: a call through the plugin root, or a code span of a
    bare `alpha` and a lowercase word, which a placeholder or a version
    isn't."""
    calls = cli_calls(text) + re.findall(r"`alpha ([a-z][^`\n]*)`", text)
    return [name for call in calls for name in _missing_in_call(call)]


def _missing_in_call(call: str) -> list[str]:
    parser, command = build_parser(), "alpha"
    words = iter(call.split())
    while choices := _subcommands(parser):
        word = next(words, f"<one of {', '.join(choices)}>")
        command += f" {word}"
        if word not in choices:
            return [command]
        parser = choices[word]
    flags = re.findall(r"(?<!\S)(--[a-z][a-z-]*)", call)
    missing = [f"{command} {flag}" for flag in flags if flag not in _options(parser)]
    areas = re.findall(r"--area (\S+)", call)
    return missing + [f"area {area}" for area in areas if area not in AREAS]


def _cli_outside_plugin_root(text: str, kit: bool) -> list[str]:
    """A kit prompt calls the loaded plugin's CLI: a bare `alpha <cmd>` runs
    whatever alpha the session's PATH holds."""
    names = "|".join(map(re.escape, _subcommands(build_parser())))
    bare = re.findall(rf"(?<![/\w])alpha ({names})\b", text) if kit else []
    missing = [
        f"alpha {word} outside the plugin root (call it {CLI} {word})" for word in bare
    ]
    for match in re.finditer(r"bin/alpha", text):
        start = match.start() - len('"${CLAUDE_PLUGIN_ROOT}/')
        if (written := text[start : match.end() + 1]) != CLI:
            missing.append(f"the CLI as {written!r} (call it {CLI})")
    return missing


def _missing_plugin_paths(text: str, kit: bool) -> list[str]:
    paths = PROMPT_NAMES["plugin path"].findall(text)
    if not kit:
        return [f"${{CLAUDE_PLUGIN_ROOT}}/{p} in a copied prompt" for p in paths]
    return [
        f"${{CLAUDE_PLUGIN_ROOT}}/{p}" for p in paths if not (PLUGIN_ROOT / p).exists()
    ]


def _missing_skills_and_agents(text: str) -> list[str]:
    """`/alpha:<skill>` names a skill; `` `alpha:<name>` `` a skill or an
    agent type; every agent alpha starts is one of its own."""
    skills = {p.name for p in (PLUGIN_ROOT / "skills").iterdir() if p.is_dir()}
    agents = {p.stem for p in (PLUGIN_ROOT / "agents").glob("*.md")}
    missing = [
        f"/alpha:{name}"
        for name in PROMPT_NAMES["skill"].findall(text)
        if name not in skills
    ]
    missing += [
        f"alpha:{name}"
        for name in PROMPT_NAMES["skill or agent"].findall(text)
        if name not in skills | agents
    ]
    generic = re.findall(r"(?<!never `)general-purpose", text)
    return missing + ["the alpha agent type general-purpose" for _ in generic]


def _missing_copied_files(text: str) -> list[str]:
    """A project's hooks, checks, skills and agents are the files alpha
    copies into it."""
    copied = copied_files(PLUGIN_ROOT)
    paths = PROMPT_NAMES["copied file"].findall(text)
    return [
        path
        for path in paths
        if not any(key == path or key.startswith(f"{path}/") for key in copied)
    ]


def _missing_principles(text: str) -> list[str]:
    kit = tomllib.loads((PLUGIN_ROOT / "defaults" / "defaults.toml").read_text())
    ids = {p["id"] for p in kit["principles"]}
    named = PROMPT_NAMES["principle"].findall(text)
    return [f"principle {name}" for name in named if name not in ids]


def _missing_playbooks(path: Path, text: str) -> list[str]:
    """A router, a prompt beside a `playbooks/` folder, names a playbook
    there in its table."""
    folder = PLUGIN_ROOT / path.parent / "playbooks"
    if not folder.is_dir():
        return []
    rows = PROMPT_NAMES["playbook"].findall(text)
    return [f"playbooks/{name}" for name in rows if not (folder / name).is_file()]


def setup_only(data: dict[str, Any]) -> None:
    """Answers as install leaves them: every product area open."""
    for area in PRODUCT_AREAS:
        data["areas"][area] = "open"
        data.pop(area, None)
    data["overrides"] = []


def generated_repo(
    tmp_path: Path,
    scenario: str,
    edit: Callable[[dict[str, Any]], None] | None = None,
) -> Path:
    path = place_answers(tmp_path, scenario)
    if edit is not None:
        data = json.loads(path.read_text())
        edit(data)
        path.write_text(json.dumps(data))
    install(tmp_path)
    commit(tmp_path, load_project_principles(tmp_path), [])
    return tmp_path


RETIRED_SKILL = ".claude/skills/old/SKILL.md"
RETIRED_AGENT = ".claude/agents/old.md"


def repo_with_a_retired_copy(
    tmp_path: Path, scenario: str, retired: str = RETIRED_SKILL
) -> Path:
    """A project installed by a kit that also copied `retired`, a skill or an
    agent the kit has since retired."""
    old = tmp_path / "old-kit" / Path(retired).name
    old.parent.mkdir(parents=True)
    old.write_text("---\nname: old\n---\n\nWhat an older kit shipped.\n")

    def older_kit(plugin_root: Path) -> dict[str, Path]:
        return {**copied_files(plugin_root), retired: old}

    with pytest.MonkeyPatch.context() as m:
        m.setattr(apply, "copied_files", older_kit)
        return generated_repo(tmp_path / "project", scenario)


def entries(data: dict[str, Any]) -> list[list[dict[str, Any]]]:
    """Each list of the answers that has one entry per component."""
    lists = [data["components"]]
    for section in data.values():
        if isinstance(section, dict):
            listed: object = cast(dict[str, Any], section).get("components")
            if isinstance(listed, list):
                lists.append(cast(list[dict[str, Any]], listed))
    return lists


def clone_component(data: dict[str, Any], source: str, name: str, path: str) -> None:
    comp = next(c for c in data["components"] if c["name"] == source)
    data["components"].append({**copy.deepcopy(comp), "name": name, "path": path})
    for listed in entries(data)[1:]:
        for entry in list(listed):
            if entry.get("name") == source:
                listed.append({**copy.deepcopy(entry), "name": name})
    if name not in data["git"]["scopes"]:
        data["git"]["scopes"].append(name)
    data["layout"] = "monorepo"


def place_rust_monorepo(
    target: Path, workspace: bool | None = None, **testing: object
) -> Path:
    """The rust-cli scenario as a monorepo: the Rust components `cli` and
    `core`, and the Python component `api`. `workspace` sets the components
    answer of that name; `testing` sets answers of the testing area."""
    answers = place_answers(target, "rust-cli")
    data = json.loads(answers.read_text())
    data["components"][0]["path"] = "cli"
    clone_component(data, "cli", "core", "core")
    clone_component(data, "cli", "api", "api")
    data["components"][2]["stack"] = "python"
    data["testing"].update(testing)
    if workspace is not None:
        data["workspace"] = workspace
    answers.write_text(json.dumps(data))
    return answers


def place_python_monorepo(target: Path, calls: bool = True) -> Path:
    """The python-ml-single scenario as a monorepo: the Python components
    `api` and `core`, `api` calling `core` unless `calls` is false."""
    answers = place_answers(target, "python-ml-single")
    data = json.loads(answers.read_text())
    single = data["components"][0]["name"]
    for name in ("api", "core"):
        clone_component(data, single, name, name)
    for listed in entries(data):
        listed[:] = [e for e in listed if e["name"] != single]
    data["git"]["scopes"] = ["api", "core"]
    set_calls(data, {"api": ["core"]} if calls else {})
    answers.write_text(json.dumps(data))
    return answers


def place_typescript_monorepo(target: Path, calls: dict[str, list[str]]) -> Path:
    """The web-ts-plus-python-api scenario with the TypeScript components `web`
    (apps/web), `web-admin` (apps/web-admin) and `ui` (packages/ui) beside the
    Python component `api`, and these calls."""
    answers = place_answers(target, "web-ts-plus-python-api")
    data = json.loads(answers.read_text())
    data["components"][1]["path"] = "apps/web"
    clone_component(data, "web", "web-admin", "apps/web-admin")
    clone_component(data, "web", "ui", "packages/ui")
    set_calls(data, calls)
    answers.write_text(json.dumps(data))
    return answers


def set_calls(data: dict[str, Any], calls: dict[str, list[str]]) -> None:
    """Make `calls`, each component to those it calls, the answers' only ones."""
    data["components_talk"] = bool(calls)
    for entry in data["architecture"]["components"]:
        entry["calls"] = calls.get(entry["name"], [])


def install_calling_crates(target: Path, workspace: bool | None = None) -> None:
    """Installs place_rust_monorepo's components with `core` under crates/
    beside a third crate, `extra`, and `cli` calling both."""
    answers = place_rust_monorepo(target, workspace)
    data = json.loads(answers.read_text())
    data["components"][1]["path"] = "crates/core"
    clone_component(data, "cli", "extra", "crates/extra")
    set_calls(data, {"cli": ["core", "extra"]})
    answers.write_text(json.dumps(data))
    install(target)


def add_packages(
    target: Path,
    data: dict[str, Any],
    component: str,
    calls: dict[str, list[str]],
    file: str = "__init__.py",
) -> None:
    """List these packages of `component`, each with those it calls, in the
    answers, and put `file` in each one's folder and, for Python, above it."""
    entry = next(
        e for e in data["architecture"]["components"] if e["name"] == component
    )
    entry["packages"] = [{"name": n, "calls": called} for n, called in calls.items()]
    path = next(c["path"] for c in data["components"] if c["name"] == component)
    for name in calls:
        folder = target / path / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / file).touch()
        parent = folder.parent
        while file == "__init__.py" and parent not in (
            target / path,
            target / path / "src",
        ):
            (parent / file).touch()
            parent = parent.parent


def uv_python(version: str) -> str:
    """An interpreter of `version`: uv finds an installed one or downloads it
    once."""
    done = subprocess.run(
        [
            "uv",
            "run",
            "--python",
            version,
            "--no-project",
            "python",
            "-c",
            "import sys; print(sys.executable)",
        ],
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def old_python() -> str:
    """Python 3.9, older than alpha supports: the shim and the hooks still
    parse on it, so they can say which Python alpha needs."""
    return uv_python("3.9")


def union_annotations(tree: ast.Module) -> list[int]:
    """Lines whose annotations use `X | Y`, which 3.9 evaluates at runtime."""
    lazy = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "__future__"
        and any(a.name == "annotations" for a in node.names)
        for node in tree.body
    )
    if lazy:
        return []
    annotations: list[ast.expr] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            args = node.args
            every = [*args.posonlyargs, *args.args, *args.kwonlyargs]
            every += [a for a in (args.vararg, args.kwarg) if a is not None]
            annotations += [a.annotation for a in every if a.annotation is not None]
            if node.returns is not None:
                annotations.append(node.returns)
        elif isinstance(node, ast.AnnAssign):
            annotations.append(node.annotation)
    return [
        sub.lineno
        for ann in annotations
        for sub in ast.walk(ann)
        if isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.BitOr)
    ]


def single_component(
    data: dict[str, Any], component: dict[str, Any] | None = None
) -> None:
    comp = component or data["components"][0]
    name = comp["name"]
    data["components"] = [comp]
    data["components_talk"] = False
    data["architecture"]["components"] = [
        {"name": name, "responsibility": "Does the work.", "calls": []}
    ]
    data["architecture"]["contracts"] = {"format": "none", "paths": []}
    data["errors"]["components"] = [{"name": name, "format": "exceptions"}]
    data["testing"]["components"] = [{"name": name, "levels": ["unit"]}]
    hosting = "Fly.io" if comp["traits"]["deployed"] else ""
    data["build"]["components"] = [
        {"name": name, "artifact": "package", "hosting": hosting}
    ]
    log = {"log_format": "json", "correlation": "none", "telemetry": "none"}
    deployed = comp["traits"]["deployed"]
    data["observability"]["components"] = [{"name": name, **log}] if deployed else []
    ui = comp["traits"]["has_ui"] or comp["kind"] in ("frontend", "mobile")
    for area in ("ui", "accessibility"):
        if area in data:
            entries = data[area]["components"]
            data[area]["components"] = [{**entries[0], "name": name}] if ui else []
    if "accessibility" in data and not ui:
        data["accessibility"]["level"] = ""
    if "data" in data:
        stores = data["data"]["components"]
        stored = comp["traits"]["persisted_data"] and stores
        data["data"]["components"] = [{**stores[0], "name": name}] if stored else []
    if "performance" in data:
        budgets = data["performance"]["components"][0]["budgets"]
        data["performance"]["components"] = [{"name": name, "budgets": budgets}]
    if "releases" in data:
        data["releases"]["scope"] = "repo"


def shell_recipe() -> dict[str, Any]:
    return {
        "bootstrap": [],
        "commands": {
            "setup": "true",
            "test": "sh tests/setup.sh",
            "lint": "",
            "format": "",
            "format_check": "",
            "typecheck": "",
            "format_file": "",
            "lint_file": "",
        },
        "lockfiles": [],
        "manifests": ["tool.cfg"],
        "source_globs": ["**/*.sh"],
        "test_globs": ["tests/**"],
        "exclude_globs": ["**/.*/**"],
        "ignores": ["out/"],
        "allow": ["Bash(sh:*)"],
        "why": {},
        "ci": {"steps": [], "env": {}},
        "dependabot": "",
        "templates": {
            "tool.cfg": "name = $slug-$name\n",
            "tests/setup.sh": "test 1 -eq 1\n",
        },
    }


def complex_function(name: str) -> str:
    """A function of McCabe complexity 12, over the limit of 10 ruff's C901
    and the kit's Python recipe set."""
    branches = "".join(f"    if x == {n}:\n        return {n}\n" for n in range(11))
    return f"def {name}(x: int) -> int:\n{branches}    return -1\n"


def total_function(name: str) -> str:
    """A function of 90 tokens: two of them are a clone to jscpd, which reports
    50 tokens and up."""
    return f"""\
def {name}(lines: list[dict[str, int]], discount: int) -> int:
    total = 0
    for line in lines:
        quantity = line["quantity"]
        price = line["price"]
        if quantity > 10:
            total += quantity * price - discount
        elif quantity > 5:
            total += quantity * price - discount // 2
        else:
            total += quantity * price
    if total < 0:
        raise ValueError("negative total")
    return total
"""


# What jscpd 5.4.4 wrote for a branch that appends `order_total`, a copy of
# `invoice_total`, and for one whose only clone is in Markdown.
JSCPD = Path(__file__).parent / "fixtures" / "jscpd"


def fake_jscpd(
    tmp_path: Path, report: str | None = None, does: Sequence[str] = ()
) -> str:
    """A folder whose `jscpd` logs its arguments, then writes the report it is
    given, or does what the shell lines `does` say with `$out` as the report."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    lines = ["#!/bin/sh", f'printf "%s\\n" "$@" > "{tmp_path / "jscpd.log"}"']
    lines += [
        'while [ "$1" != --output ]; do shift; done',
        'out="$2/jscpd-report.json"',
        *([f'cp "{JSCPD / report}" "$out"'] if report else does),
    ]
    exe = bindir / "jscpd"
    exe.write_text("\n".join([*lines, ""]))
    exe.chmod(0o755)
    return str(bindir)


def jscpd_option(tmp_path: Path, name: str) -> str:
    args = (tmp_path / "jscpd.log").read_text().splitlines()
    return args[args.index(name) + 1]


def kit_ruff(folder: Path) -> str:
    """`ruff check` by alpha's own ruff, configured by the pyproject.toml the
    kit's Python recipe renders, which this writes into `folder`."""
    config = folder / "pyproject.toml"
    template = load_recipe("python").templates["pyproject.toml"]
    config.write_text(render_template(template, {"name": "api", "slug": "pico"}))
    ruff = f"{shlex.quote(sys.executable)} -m ruff check"
    return f"{ruff} --config {shlex.quote(str(config))}"


def prove(target: Path) -> None:
    """What `alpha recipe try` records for each drafted recipe in the
    project's answers once it passes: its proof, in local state."""
    data = json.loads((target / PROJECT_JSON).read_text())
    for stack, fields in data.get("recipes", {}).items():
        record_proof(target, stack, fields)


# --- an existing repo to adopt ---

EXISTING: dict[str, str] = {
    "pyproject.toml": '[project]\nname = "legacy"\nversion = "1.0"\n',
    "src/legacy/__init__.py": "",
    "src/legacy/core.py": "def double(x):\n    return x * 2\n",
    "tests/test_core.py": "from legacy.core import double\n\n\n"
    "def test_double():\n    assert double(2) == 4\n",
    "README.md": "# Legacy\n\nOur service. Run it with `make run`.\n",
    "LICENSE": "Copyright the legacy authors. All rights reserved.\n",
    ".gitignore": "__pycache__/\n.venv/\n*.log\n",
    ".github/workflows/ci.yml": "on: push\njobs:\n  test:\n    runs-on: ubuntu-latest\n"
    "    steps:\n      - run: make test\n",
    ".claude/settings.json": (
        '{\n  "permissions": {"allow": ["Bash(make test:*)"]}\n}\n'
    ),
    "docs/decisions/0001-use-postgres.md": "# 0001. Use Postgres\n\nStatus: accepted\n",
}


def place_commit_hook(root: Path) -> None:
    """alpha's commit-msg hook, with what it imports, where a project has it."""
    hooks = root / ".claude/alpha/hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    for name in ("commit_msg.py", "_common.py"):
        shutil.copy(PLUGIN_ROOT / "project-files/hooks" / name, hooks / name)


def existing_repo(target: Path, files: dict[str, str] | None = None) -> Path:
    """A committed repo alpha didn't make, on main."""
    target.mkdir(parents=True, exist_ok=True)
    git(target, "init", "-q", "-b", "main")
    for rel, text in (EXISTING if files is None else files).items():
        path = target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(target, "add", "-A")
    git(target, "commit", "-q", "-m", "feat: Start the legacy service")
    return target


def adoption_answers(target: Path, **adoption: Any) -> dict[str, Any]:
    """The ML scenario's answers, fitted to `existing_repo`: its one component
    runs an adopted recipe, and the repo's LICENSE is kept. `survey` and
    `steps` go to the compliance plan, the rest of `adoption` to the answers."""
    data: dict[str, Any] = json.loads((SCENARIOS / "python-ml-single.json").read_text())
    data["components"][0]["stack"] = "ml-python"
    data["identity"]["license_file"] = "LICENSE"
    data["recipes"] = {"ml-python": {"adopted": True, "extends": "python"}}
    plan = {key: adoption.pop(key) for key in ("survey", "steps") if key in adoption}
    data["adoption"] = {"git_hooks": "alpha", **adoption}
    folder = target / ".claude" / "alpha"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "project.json").write_text(json.dumps(data, indent=2))
    (folder / "adoption.json").write_text(json.dumps(plan, indent=2))
    prove(target)
    return data


# --- a seeded violation per repository check ---


def _aws_key_pair(_: str | None) -> str:
    # Random, so the scanner can't skip it as a well-known example key.
    key_id = "AKIA" + "".join(
        secrets.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567") for _ in range(16)
    )
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789/+"
    secret = "".join(secrets.choice(alphabet) for _ in range(40))
    return f"# Deploy\n\nAWS_ACCESS_KEY_ID={key_id}\nAWS_SECRET_ACCESS_KEY={secret}\n"


def _append(extra: str) -> Callable[[str | None], str]:
    return lambda text: (text or "") + extra


# check id -> (registry tool, the file it changes, how it changes it, what the
# failing output says: proof that the tool found the seed rather than crashed)
REPO_SEEDS: dict[str, tuple[str, str, Callable[[str | None], str], str]] = {
    "actions": (
        "jactionlint",
        ".github/workflows/ci.yml",
        lambda text: re.sub(r"@[0-9a-f]{40}", "@v7", text or "", count=1),
        'action "actions/checkout@v7" must be pinned',
    ),
    # betterleaks names no file without --verbose, only the count.
    "secrets": ("betterleaks", "docs/x.md", _aws_key_pair, "leaks found: 1"),
    "typos": ("typos", "README.md", _append("\nteh\n"), "`teh` should be `the`"),
    "markdown": (
        "rumdl",
        "docs/x.md",
        lambda _: "# Notes\n\n### Skips a level\n\nText.\n",
        "docs/x.md:3:1: [MD001]",
    ),
    "links": (
        "lychee",
        "README.md",
        _append("\nSee [notes](docs/missing.md).\n"),
        "docs/missing.md (at ",
    ),
    "agent-config": (
        "agnix",
        ".claude/agents/committer.md",
        lambda text: (text or "").replace("model: inherit\n", "model: [inherit\n", 1),
        "committer.md:5:8 error: Failed to parse agent frontmatter",
    ),
    "duplication": (
        "jscpd",
        "api/tests/test_setup.py",
        _append(f"\n\n{total_function('one')}\n\n{total_function('two')}"),
        "duplication/new-clone",
    ),
    "dead-code": (
        "vulture",
        "api/tests/test_setup.py",
        _append("\n\ndef unused_total() -> int:\n    return 1\n"),
        "dead-code/unused-function: unused function 'unused_total'",
    ),
}
