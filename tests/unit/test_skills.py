"""The plugin's prompts: the skills, agents and area guides alpha ships.
Only their structure is tested: frontmatter, size, that every name they use
exists, that a line they have Claude write parses where code reads it, the
credits of ported prompts and the kit defaults the guides recommend from
(spec, R40 (build-record) and R43 (named-agents)). One rule about their wording
is tested too: none asks for the user's chat words (R48 (project-agents))."""

import re
import shlex
import tomllib
import types
import typing
from dataclasses import is_dataclass
from pathlib import Path

import _common
import pytest
from helpers import CLI, PROMPT_FILES, PROMPT_NAMES, git, prompt_problems

from alpha import answers, areas, core_areas, run_status
from alpha.cli import PLUGIN_ROOT
from alpha.recipes import RecipeBook

SKILLS = PLUGIN_ROOT / "skills"
ALLOWED_CLI = 'Bash("${CLAUDE_PLUGIN_ROOT}/bin/alpha" *)'
ENTRY = ["install", "update", "hooks-off", "purge"]
USER_ONLY = ["install", "hooks-off", "purge"]
TASK_SKILLS = ["do", "brainstorm", "plan", "execute", "autopilot"]
ALL_SKILLS = ["grilling", "stack-recipe", "model", *ENTRY, *TASK_SKILLS]
CLI_SKILLS = [s for s in ALL_SKILLS if s not in TASK_SKILLS]
INSTALL_PATHS = ["install/new-project.md", "install/adopt.md"]
INSTALL_GUIDES = [f"install/areas/{a}.md" for a in areas.INSTALL_AREAS]
PRODUCT_GUIDES = [f"install/areas/{a}.md" for a in areas.PRODUCT_AREAS]
GUIDES = INSTALL_GUIDES + PRODUCT_GUIDES
EXECUTE_PARTS = sorted(
    f"execute/{p.name}"
    for p in (SKILLS / "execute").glob("*.md")
    if p.name != "SKILL.md"
)
DOCS = [f"{s}/SKILL.md" for s in ALL_SKILLS] + EXECUTE_PARTS + INSTALL_PATHS + GUIDES


def _text(rel: str) -> str:
    return (SKILLS / rel).read_text()


def _frontmatter(skill: str) -> dict[str, str]:
    lines = _text(f"{skill}/SKILL.md").splitlines()
    assert lines[0] == "---", f"{skill}: SKILL.md must start with frontmatter"
    end = lines.index("---", 1)
    meta: dict[str, str] = {}
    for line in lines[1:end]:
        key, sep, value = line.partition(":")
        assert sep, f"{skill}: frontmatter line {line!r} is not 'key: value'"
        meta[key.strip()] = value.strip()
    return meta


def _section(rel: str, title: str) -> str:
    match = re.search(
        rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", _text(rel), re.M | re.S
    )
    assert match, f"{rel}: missing section '## {title}'"
    return match.group(1)


def _unwrap(hint: object) -> tuple[object, bool]:
    if isinstance(hint, types.UnionType):
        (hint,) = [a for a in typing.get_args(hint) if a is not type(None)]
    if typing.get_origin(hint) is tuple:
        return typing.get_args(hint)[0], True
    return hint, False


def _resolve(path: str) -> object:
    hint: object = answers.Answers
    parts = path.split(".")
    for i, part in enumerate(parts):
        name = part.removesuffix("[]")
        if typing.get_origin(hint) is dict:
            assert name in areas.AREAS, f"{path}: {name!r} is not an area"
            hint = str
            continue
        assert isinstance(hint, type) and is_dataclass(hint), (
            f"{path}: {name!r} has no fields below it"
        )
        hints = typing.get_type_hints(hint)
        assert name in hints, f"{path}: {hint.__name__} has no field {name!r}"
        hint, is_list = _unwrap(hints[name])
        if part.endswith("[]") or i < len(parts) - 1:
            kind = "a list, write it as" if is_list else "not a list, drop the [] in"
            assert part.endswith("[]") == is_list, f"{path}: {name!r} is {kind} {part}"
    return hint


def _settled_paths(guide: str) -> list[str]:
    section = _section(guide, "Fields this area settles")
    return re.findall(r"^- `([^`]+)`", section, re.M)


# --- every skill ---


@pytest.mark.parametrize("skill", ALL_SKILLS)
def test_frontmatter_names_and_describes_the_skill(skill: str) -> None:
    meta = _frontmatter(skill)
    assert meta.get("name") == skill
    assert len(meta.get("description", "")) > 40


@pytest.mark.parametrize("skill", ALL_SKILLS)
def test_only_install_hooks_off_and_purge_are_user_invoked_only(skill: str) -> None:
    flag = _frontmatter(skill).get("disable-model-invocation")
    assert flag == ("true" if skill in USER_ONLY else None)


@pytest.mark.parametrize("skill", CLI_SKILLS)
def test_cli_calls_are_pre_approved(skill: str) -> None:
    assert _frontmatter(skill).get("allowed-tools") == ALLOWED_CLI


# --- the user's chat stays private ---

_WORDS = r"(?:the |a )?(?:user|owner|their)(?:'s)? (?:own |exact |chat )*"
_ASKS_FOR_CHAT = re.compile(
    rf"\b(?:in|quot\w+|record\w*|cop\w+|writ\w+|keep\w*) {_WORDS}(?:words|reply|text)\b"
    rf"|\bquot\w+ {_WORDS}(?:agreement|approval|answer|message|yes)\b"
    rf"|<{_WORDS}(?:words|reply|text|reason)>"
    r"|\bagreement\b[^.]*\bquot\w+"
    r"|\bor their own text\b",
    re.I,
)


def _asks_for_chat(text: str) -> list[str]:
    """The sentences that ask for the user's words, a `never` before the
    words turning the ask into a ban."""
    return [
        sentence
        for sentence in re.split(r"(?<=[.!?])\s+|\n", text)
        for ask in _ASKS_FOR_CHAT.finditer(sentence)
        if not re.search(r"\bnever\b", sentence[: ask.end()], re.I)
    ]


def test_R48_no_prompt_asks_for_the_users_words() -> None:
    """The kit's prompts, and the copies rendered into this repo."""
    installed = [
        path.relative_to(PLUGIN_ROOT)
        for pattern in (".claude/skills/*/SKILL.md", ".claude/agents/*.md")
        for path in sorted(PLUGIN_ROOT.glob(pattern))
    ]
    assert installed
    asks = {
        str(path): found
        for path in (*PROMPT_FILES, *installed)
        if (found := _asks_for_chat((PLUGIN_ROOT / path).read_text()))
    }
    assert asks == {}


@pytest.mark.parametrize(
    "text",
    [
        "It changes only with the user's agreement: quote it in the commit message.",
        "It must have the user's agreement, quoted in the commit message.",
        'Write `approved by the user on <date>: "<their words>"`.',
        "`<answer>` the option the user picked, word for word, or their own text.",
        "Where a component runs, in the user's words.",
        "Pick one. Record the user's words.",
        'Send `"reason": "<the user\'s reason>"`.',
        "Never guess. Quote the owner's exact words.",
        "Quote the user's agreement in the commit message.",
        "Quote their answer in the plan.",
    ],
)
def test_R48_an_ask_for_the_users_words_is_found(text: str) -> None:
    assert len(_asks_for_chat(text)) == 1


@pytest.mark.parametrize(
    "text",
    [
        "State the reason neutrally, never in the user's words.",
        "Ask in plain text when only the user's own words can answer.",
        "Say in your own words the user's goal.",
    ],
)
def test_R48_a_ban_or_a_question_is_no_ask(text: str) -> None:
    assert _asks_for_chat(text) == []


@pytest.mark.parametrize("path", ["skills/commit/SKILL.md", "agents/committer.md"])
def test_R48_a_project_gets_the_rule(path: str) -> None:
    text = (PLUGIN_ROOT / "project-files" / path).read_text()
    assert "Chat with the user is private: never put their words" in text


@pytest.mark.parametrize("rel", DOCS)
def test_docs_stay_short(rel: str) -> None:
    assert len(_text(rel).splitlines()) <= 150


def test_prompts_name_only_what_exists() -> None:
    """A prompt naming a command, file, skill, agent, principle or playbook
    that doesn't exist fails only when an agent follows it. The task reviewer
    was told to run a bare `alpha status --build`, which ran the alpha on the
    session's PATH, not the loaded plugin: there it was 2.13.1, which has no
    `--build`."""
    problems = [
        problem
        for path in PROMPT_FILES
        for problem in prompt_problems(path, (PLUGIN_ROOT / path).read_text())
    ]
    assert problems == []
    assert prompt_problems(
        Path("skills/x/SKILL.md"), "Run `alpha frobnicate` here."
    ) == ["skills/x/SKILL.md: alpha frobnicate doesn't exist"]


@pytest.mark.parametrize(
    ("path", "text", "name"),
    [
        ("skills/x/SKILL.md", f"{CLI} recipe frob <target>", "alpha recipe frob"),
        ("skills/x/SKILL.md", f"{CLI} status <target> --frob", "alpha status --frob"),
        ("skills/x/SKILL.md", f"{CLI} answers check --area frob", "area frob"),
        (
            "skills/x/SKILL.md",
            "Run alpha status here.",
            f"alpha status outside the plugin root (call it {CLI} status)",
        ),
        ("skills/x/SKILL.md", "Run ~/alpha/bin/alpha status.", "the CLI as"),
        ("skills/x/SKILL.md", "${CLAUDE_PLUGIN_ROOT}/skills/frob.md", "skills/frob.md"),
        ("project-files/agents/x.md", f"{CLI} status", "in a copied prompt"),
        ("skills/x/SKILL.md", "Then `/alpha:frob <task>`.", "/alpha:frob"),
        ("skills/x/SKILL.md", "Then `/alpha:researcher`.", "/alpha:researcher"),
        ("skills/x/SKILL.md", "Dispatch `alpha:frob`.", "alpha:frob"),
        ("skills/x/SKILL.md", "Start a general-purpose agent.", "general-purpose"),
        ("skills/x/SKILL.md", "Run .claude/alpha/hooks/frob.py.", "hooks/frob.py"),
        ("skills/x/SKILL.md", "Read .claude/skills/comm/ first.", "skills/comm"),
        ("skills/x/SKILL.md", "Follow it (`frob-principle`).", "frob-principle"),
        ("skills/do/SKILL.md", "| Frob | `frob.md` | Frobs. |", "playbooks/frob.md"),
    ],
)
def test_prompt_problems_find_each_kind_of_name(path: str, text: str, name: str):
    (problem,) = prompt_problems(Path(path), text)
    assert problem.startswith(f"{path}: ") and name in problem, problem
    assert problem.endswith("doesn't exist"), problem


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("skills/x/SKILL.md", "Run `alpha <cmd>` for each step."),
        ("skills/x/SKILL.md", "Since `alpha 3.0` the hooks changed."),
        ("skills/x/SKILL.md", "Read .claude/skills/commit/ first."),
        ("skills/execute/SKILL.md", "| Reviews | `reviews.md` | The reviews. |"),
    ],
)
def test_prompt_problems_pass_what_exists(path: str, text: str):
    assert prompt_problems(Path(path), text) == []


@pytest.mark.parametrize("kind", PROMPT_NAMES)
def test_prompts_write_each_kind_of_name_as_it_is_checked(kind: str):
    """A prompt that changed how it writes a name would leave its check
    matching nothing."""
    text = "\n".join((PLUGIN_ROOT / path).read_text() for path in PROMPT_FILES)
    assert PROMPT_NAMES[kind].search(text), kind


def test_R40_the_launcher_writes_the_heartbeat_its_readers_parse(
    tmp_path: Path, git_env: None
) -> None:
    """The hooks and `alpha status --build` find a run's orchestrator on the
    heartbeat line the autopilot launcher writes: a line they can't parse
    leaves an orchestrator's API failure unmarked."""
    launcher = _text("autopilot/SKILL.md")
    assert f"`<worktree>/{_common.HEARTBEAT}`" in launcher
    (line,) = re.findall(r"`([^`]*<agent id>[^`]*)`", launcher)
    git(tmp_path, "init", "-q")
    (tmp_path / run_status.NOTES / "parser").mkdir(parents=True)
    (tmp_path / run_status.NOTES / "parser/progress.md").write_text(
        "# Ledger: plan.md\n"
    )
    (tmp_path / _common.HEARTBEAT).write_text(line.replace("<agent id>", "a1b2"))
    assert _common.heartbeat_orchestrator(tmp_path) == "a1b2"
    assert run_status.find_run(tmp_path, None).orchestrator == "a1b2"


def test_R43_read_only_agents_cannot_edit() -> None:
    for agent in ("researcher", "spec-checker", "auditor"):
        text = (PLUGIN_ROOT / "agents" / f"{agent}.md").read_text()
        front = text.split("---")[1]
        assert f"\nname: {agent}\n" in front, agent
        assert "\nmodel: inherit\n" in front, agent
        assert "\ndisallowedTools: Edit, Write, NotebookEdit\n" in front, agent
        assert "\ntools:" not in front, agent


CONSISTENCY_CALLERS = [
    SKILLS / "execute" / "reviews.md",
    PLUGIN_ROOT / "project-files" / "skills" / "audit" / "SKILL.md",
]


@pytest.mark.parametrize("path", CONSISTENCY_CALLERS, ids=["reviews", "audit"])
def test_R30_reviews_and_audit_name_the_consistency_reviewer(
    tmp_path: Path, git_env: None, path: Path
) -> None:
    text = path.read_text()
    assert "`consistency-reviewer`" in text
    assert "`Judge the waiting findings.`" in text
    assert "`.claude/alpha/state/consistency.json`" in text and "`waiting`" in text

    [asks] = re.findall(r"`(git diff [^`]*docs/alpha/glossary\.md)`", text)
    spec = tmp_path / "docs/alpha/specification.md"
    spec.parent.mkdir(parents=True)

    def commit(file: Path, content: str) -> str:
        file.write_text(content)
        git(tmp_path, "add", "-A")
        git(tmp_path, "commit", "-qm", "test: Save")
        return git(tmp_path, "rev-parse", "HEAD^{tree}").strip()

    git(tmp_path, "init", "-q")
    tree = commit(spec, "One.\n")
    words = shlex.split(asks.replace("<tree>", tree))[1:]
    commit(tmp_path / "code.py", "x = 1\n")
    assert git(tmp_path, *words) == ""
    commit(spec, "Two.\n")
    assert git(tmp_path, *words).split() == ["docs/alpha/specification.md"]


def test_R30_the_ledger_takes_the_consistency_lines() -> None:
    text = CONSISTENCY_CALLERS[0].read_text()
    lines = re.findall(r"`((?:Checkpoint after|Final:)[^`]*consistency[^`]*)`", text)
    assert len(lines) == 4
    for line in lines:
        said = line.replace("<N>", "3")
        assert run_status.check_line(said, "", None) == said


def test_R52_adoption_names_the_model_skill() -> None:
    assert "${CLAUDE_PLUGIN_ROOT}/skills/model/SKILL.md" in _text("install/adopt.md")
    assert "`consistency-reviewer`" in _text("model/SKILL.md")
    for guide in ("requirements", "architecture"):
        assert "`/alpha:model`" in _text(f"install/areas/{guide}.md"), guide


REMOVED_DOCS = re.compile(
    r"docs/(product|architecture|build|security|releases|ui|data|performance"
    r"|observability)\.md"
)


def test_no_kit_file_names_a_removed_doc_or_a_missing_skill() -> None:
    """Beyond the prompts: the code, recipes, defaults and docs that tell
    the user which skill to run (`# alpha:begin` is a hook marker)."""
    shipped = [
        p
        for folder in ("skills", "project-files", "recipes", "src", "defaults")
        for p in (PLUGIN_ROOT / folder).rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    ]
    assert len(shipped) > 50
    named = [str(p) for p in shipped if REMOVED_DOCS.search(p.read_text())]
    assert not named, named
    known = {p.name for p in SKILLS.iterdir() if p.is_dir()}
    known |= {p.stem for p in (PLUGIN_ROOT / "agents").glob("*.md")}
    docs = [PLUGIN_ROOT / "README.md", PLUGIN_ROOT / "docs" / "specification.md"]
    missing = [
        f"{p}: alpha:{name}"
        for p in [*shipped, *docs]
        for name in re.findall(r"(?<!# )\balpha:([a-z-]+)", p.read_text())
        if name not in known
    ]
    assert missing == []


# --- area guides ---


@pytest.mark.parametrize("guide", GUIDES)
def test_guide_fields_exist_in_the_answers_contract(guide: str) -> None:
    paths = _settled_paths(guide)
    assert paths, f"{guide}: list the fields as '- `path` ...' bullets"
    for path in paths:
        _resolve(path)


# --- the kit defaults the guides recommend from ---


def test_every_kind_has_its_defaults() -> None:
    kit = tomllib.loads((PLUGIN_ROOT / "defaults" / "defaults.toml").read_text())
    stacks: dict[str, str] = kit["stacks"]
    assert answers.KINDS <= set(stacks)
    assert {stacks[kind] for kind in answers.KINDS} <= set(RecipeBook().kit_stacks())
    assert answers.KINDS <= set(kit["documentation"]["public_paths"])
    artifacts = kit["build"]["artifacts"]
    assert {artifacts[kind] for kind in answers.KINDS} <= set(answers.ARTIFACTS)
    formats, levels = kit["errors"]["formats"], kit["testing"]["levels"]
    assert {formats[k] for k in answers.KINDS} <= set(core_areas.ERROR_FORMATS)
    for kind in answers.KINDS:
        assert "unit" in levels[kind]
        assert set(levels[kind]) <= set(core_areas.TEST_LEVELS)
        for budget in kit["performance"]["budgets"][kind]:
            assert " < " in budget, f"{kind}: write budgets as '<metric> < <limit>'"


def test_every_default_is_a_choice_the_guides_offer() -> None:
    kit = tomllib.loads((PLUGIN_ROOT / "defaults" / "defaults.toml").read_text())
    assert kit["build"]["ci"] in answers.CI_PROVIDERS
    assert kit["documentation"]["external"] in answers.EXTERNAL_DOCS
    assert kit["architecture"]["contract_format"] in core_areas.CONTRACT_FORMATS
    assert kit["dependencies"]["updates"] in core_areas.UPDATE_TOOLS
    assert kit["dependencies"]["schedule"] in core_areas.SCHEDULES
    obs = kit["observability"]
    assert obs["log_format"] in core_areas.LOG_FORMATS
    assert obs["correlation"] in core_areas.CORRELATION
    assert obs["telemetry"] in core_areas.TELEMETRY
    assert kit["ui"]["theming"] in core_areas.THEMING
    assert kit["accessibility"]["level"] in core_areas.A11Y_LEVELS
    releases = kit["releases"]
    assert releases["scheme"] in core_areas.SCHEMES
    assert releases["changelog"] in core_areas.CHANGELOGS
    assert releases["scope"] in core_areas.RELEASE_SCOPES
    assert kit["design_language"]["palette_check"] in core_areas.PALETTE_CHECKS


# --- ported prompts ---


@pytest.mark.parametrize(
    ("path", "source", "holder"),
    [
        ("skills/grilling/SKILL.md", "mattpocock/skills", "2026 Matt Pocock"),
        ("skills/do/SKILL.md", "pstack", "2026 Lauren Tan"),
        *(
            (f"skills/{skill}/SKILL.md", "superpowers", "2025 Jesse Vincent")
            for skill in ("brainstorm", "plan", "execute", "autopilot")
        ),
        *(
            (path, "DietrichGebert/ponytail", "2026 DietrichGebert")
            for path in (
                "project-files/skills/review-change/SKILL.md",
                "project-files/skills/audit/SKILL.md",
                "project-files/agents/principles-reviewer.md",
            )
        ),
    ],
)
def test_every_ported_prompt_credits_its_source(path: str, source: str, holder: str):
    """Each prompt adapted from an MIT-licensed one keeps its notice."""
    credit = re.search(r"<!--(.*?)-->", (PLUGIN_ROOT / path).read_text(), re.S)
    assert credit and source in credit.group(1), path
    assert f"Copyright (c) {holder}" in credit.group(1), path
    assert "Permission is hereby granted, free of charge" in credit.group(1), path
    assert 'THE SOFTWARE IS PROVIDED "AS IS"' in credit.group(1), path
