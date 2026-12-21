"""The plugin's skills, agents and the area guides they read (spec,
R4 (compliance-steps), R8 (update-keeps-edits), R13 (update-branch),
R35 (not-code), R43 (named-agents) and R49 (component-run))."""

import re
import tomllib
import types
import typing
from dataclasses import is_dataclass
from pathlib import Path

import pytest
from helpers import CLI, PROMPT_FILES, PROMPT_NAMES, cli_calls, prompt_problems

from alpha import answers, areas, core_areas
from alpha.cli import PLUGIN_ROOT
from alpha.recipes import RecipeBook

SKILLS = PLUGIN_ROOT / "skills"
ALLOWED_CLI = 'Bash("${CLAUDE_PLUGIN_ROOT}/bin/alpha" *)'
ENTRY = ["install", "update", "hooks-off", "purge"]
USER_ONLY = ["install", "hooks-off", "purge"]
TASK_SKILLS = ["do", "brainstorm", "plan", "execute", "autopilot"]
ALL_SKILLS = ["grilling", "stack-recipe", *ENTRY, *TASK_SKILLS]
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
# The answers each guide owns, beyond its area's own status.
OWNED: dict[str, tuple[str, ...]] = {
    "components": ("layout", "components_talk", "components[]", "not_code"),
}
AREA_SECTIONS = [
    "Before you start",
    "Purpose",
    "Fields this area settles",
    "Questions",
    "Writing the answers",
    "Check",
]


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


def _leaves(path: str) -> set[str]:
    hint = _resolve(path)
    if not (isinstance(hint, type) and is_dataclass(hint)):
        return {path}
    out: set[str] = set()
    for name, field_hint in typing.get_type_hints(hint).items():
        element, is_list = _unwrap(field_hint)
        nested = isinstance(element, type) and is_dataclass(element)
        out |= _leaves(f"{path}.{name}" + ("[]" if is_list and nested else ""))
    return out


def _area(guide: str) -> str:
    return Path(guide).stem


def _settled_paths(guide: str) -> list[str]:
    section = _section(guide, "Fields this area settles")
    return re.findall(r"^- `([^`]+)`", section, re.M)


# --- the named acceptance checks ---


def test_R4_install_works_the_plan() -> None:
    row = next(
        line
        for line in _section("install/SKILL.md", "1. Target and state").splitlines()
        if line.startswith("| `installed`")
    )
    assert "compliance plan's next step" in row and "The plan" in row
    plan = _section("install/adopt.md", "The plan")
    order = ["adopt next", "adopt start", "update <target>", "adopt done"]
    found = [plan.index(f"{CLI} {command}") for command in order]
    assert found == sorted(found)
    assert "Never set a step's status any other way" in plan


def test_R8_update_changes_a_component_or_an_install_answer() -> None:
    change = _section("update/SKILL.md", "4. Change a component or an install answer")
    for part in (
        "${CLAUDE_PLUGIN_ROOT}/skills/install/areas/<area>.md",
        "send the whole `overrides` array",
        "`git mv`",
        'as "Reading a dry run" says',
    ):
        assert part in change, part
    text = _text("update/SKILL.md")
    assert f"{CLI} bootstrap <target> --component <name>" in text
    assert "offer the git area" in change


def test_update_reads_every_dry_run_the_same_way() -> None:
    """Each refusal the CLI prints has one instruction, whichever step ran
    the dry run; a no at the preview gives the user a way out."""
    reading = _section("update/SKILL.md", "Reading a dry run")
    for refusal in (
        "an update is waiting for its commit",
        "Revisit the `<area>` area",
        "Fix .claude/alpha/project.json",
        "Any other refusal",
    ):
        assert refusal in reading, refusal
    for title in ("1. Target and checks", "5. Preview and confirm"):
        assert 'as "Reading a dry run" says' in _section("update/SKILL.md", title)
    start = _section("update/SKILL.md", "1. Target and checks")
    assert "applied together with the request" in start
    assert "apply them first" not in start
    assert "an area or a component name is never the target" in start
    preview = _section("update/SKILL.md", "5. Preview and confirm")
    assert "unless step 4 just ran it" not in preview
    assert "On a no" in preview
    assert "git show HEAD:.claude/alpha/project.json" in preview
    assert "check they say what the user settled" in preview
    merge = _section("update/SKILL.md", "6. Apply and merge")
    assert "check they say what the user settled" not in merge
    bootstrap = _section("update/SKILL.md", "7. Bootstrap")
    assert "`path` differs from its `path` in `git show HEAD:" in bootstrap


def test_R13_update_commits_on_its_own_branch_from_main() -> None:
    """In a project with feature branches the update builds on
    chore/update-alpha from main; every exit before the apply returns to the
    branch it started on without deleting a commit, and one after it waits
    on the update branch for its commit."""
    calls = cli_calls(_text("update/SKILL.md"))
    assert "update-branch <target>" in calls
    assert calls.index("update-branch <target>") < calls.index(
        "update <target> --dry-run"
    )
    start = _section("update/SKILL.md", "1. Target and checks")
    for part in (
        f"{CLI} update-branch <target>",
        "- It exits 1: show its message to the user, and stop.",
        "- `here`: stay on the current branch",
        "Note the branch it started on (`git branch --show-current`)",
        "For `renew`, first run `git branch -D chore/update-alpha`",
        "Then run `git switch -c chore/update-alpha <main>`",
        "every exit before step 6's apply",
        "runs `git switch <the branch it started on>`, then "
        "`git branch -D chore/update-alpha` only when "
        "`git rev-list <main>..chore/update-alpha` prints nothing; "
        "else name the branch and the commits it keeps",
        "When that switch fails, show git's message and stay",
        "An exit after the apply",
        "stays on chore/update-alpha: say the update waits there for its commit",
    ):
        assert part in start, part
    preview = _section("update/SKILL.md", "5. Preview and confirm")
    for part in (
        "- It prints nothing to change: take step 1's way back",
        "When the user declines the update itself, take step 1's way back",
    ):
        assert part in preview, part
    commit = _section("update/SKILL.md", "8. Commit")
    for part in (
        "while the commit's notes name a proposal still to merge, "
        "the update stays on chore/update-alpha",
        "Otherwise run `git switch <the branch it started on>`; "
        "when it fails, show git's message and stay",
    ):
        assert part in commit, part
    report = _section("update/SKILL.md", "9. Report")
    for part in (
        "After an update committed on chore/update-alpha (`here` included",
        "the branch needs a pull request",
        "offer to push it and open one",
        "once it is merged and main is pulled",
    ):
        assert part in report, part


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
    if skill in ("hooks-off", "purge"):
        assert "Run only when the user asks" in _frontmatter(skill)["description"]


@pytest.mark.parametrize("skill", CLI_SKILLS)
def test_cli_calls_are_pre_approved(skill: str) -> None:
    assert _frontmatter(skill).get("allowed-tools") == ALLOWED_CLI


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


def test_R43_read_only_agents_cannot_edit() -> None:
    for agent in ("researcher", "spec-checker", "auditor"):
        text = (PLUGIN_ROOT / "agents" / f"{agent}.md").read_text()
        front = text.split("---")[1]
        assert f"\nname: {agent}\n" in front, agent
        assert "\nmodel: inherit\n" in front, agent
        assert "\ndisallowedTools: Edit, Write, NotebookEdit\n" in front, agent
        assert "\ntools:" not in front, agent


def test_skills_use_every_cli_command_alpha_needs() -> None:
    calls = [" ".join(c.split()[:2]) for rel in DOCS for c in cli_calls(_text(rel))]
    needed = ["status <target>", "hooks on", "hooks off", "purge <target>"]
    needed += ["defaults show", "defaults set", "answers check", "answers write"]
    needed += ["apply <target>", "update <target>", "bootstrap <target>"]
    needed += ["commit <target>", "recipe list", "recipe check", "recipe try"]
    needed += ["recipe save", "adopt survey", "adopt gaps", "baseline show"]
    for command in needed:
        assert any(c == command or c.startswith(command) for c in calls), command


@pytest.mark.parametrize("rel", DOCS)
def test_docs_never_save_answers_with_the_file_tools(rel: str) -> None:
    text = _text(rel)
    assert "Write or Edit tool" not in text
    assert "Write tool" not in text.replace("never with the Write tool", "")


@pytest.mark.parametrize("rel", ["install/SKILL.md", "update/SKILL.md"])
def test_entry_skills_ask_one_question_at_a_time(rel: str) -> None:
    text = _text(rel)
    assert (
        'Ask one question at a time, as the `alpha:grilling` skill\'s "Rounds" says:'
        " a choice, a yes or no or "
    ) in text
    assert (
        " in the `AskUserQuestion` dialog when that tool is in your tool list,"
        " a draft for the user to edit in plain text."
    ) in text


@pytest.mark.parametrize("rel", ["install/SKILL.md", "update/SKILL.md"])
def test_answers_are_saved_with_one_line_answers_write(rel: str) -> None:
    text = _text(rel)
    assert f"{CLI} answers write <target> --json '<object>'" in text
    assert "never a heredoc" in text and "<<" not in text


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


# --- install, update, hooks-off, purge ---


def test_new_project_creates_install_areas_pending_and_product_areas_open() -> None:
    start = _section("install/new-project.md", "1. Start or resume")
    for area in areas.INSTALL_AREAS:
        assert f'"{area}": "pending"' in start
    for area in areas.PRODUCT_AREAS:
        assert f'"{area}": "open"' in start


def test_new_project_runs_apply_bootstrap_commit_in_order() -> None:
    text = _text("install/new-project.md")
    order = ["answers check", "apply <target>", "bootstrap <target>", "commit <target>"]
    found = [text.index(f"{CLI} {command}") for command in order]
    assert found == sorted(found)
    assert "Save the <stack> recipe for your future projects?" in text
    assert f"{CLI} recipe save <target> <stack>" in text


def test_the_final_report_names_the_review_at_merge_and_hooks_off() -> None:
    report = _section("install/new-project.md", "6. Final report")
    assert "Before its work reaches main" in report
    assert 'a finding on a risk path needs your "accept"' in report
    assert "batched" not in report
    assert "Only `/alpha:hooks-off` switches these hooks off" in report
    assert "`/alpha:update <area>` request" in report


def test_adopt_installs_in_order() -> None:
    calls = [" ".join(c.split()[:2]) for c in cli_calls(_text("install/adopt.md"))]
    order = ["adopt survey", "adopt gaps", "apply <target>", "bootstrap <target>"]
    order += ["commit <target>"]
    found = [next(i for i, c in enumerate(calls) if c == step) for step in order]
    assert found == sorted(found), calls
    text = _text("install/adopt.md")
    assert text.index("apply <target> --dry-run") < text.index("apply <target>`.")
    assert "--capture-baselines" in text


def test_adopt_records_the_chain_markers_and_existing_docs() -> None:
    interview = _section("install/adopt.md", "4. Interview")
    assert "`# alpha:begin` and `# alpha:end`" in interview
    assert "`documentation.existing`" in interview
    assert "It gets no adopted recipe and no baselines" in interview


def test_hooks_off_and_purge_say_what_they_keep() -> None:
    hooks_off = _text("hooks-off/SKILL.md")
    assert f"{CLI} hooks off <target>" in hooks_off
    assert "deletes no file and commits nothing" in hooks_off
    purge = _text("purge/SKILL.md")
    assert f"{CLI} purge <target> --trailer" in purge
    assert "wait for a clear yes" in purge


# --- area guides ---


@pytest.mark.parametrize("guide", GUIDES)
def test_guide_has_every_section_in_order(guide: str) -> None:
    for title in AREA_SECTIONS:
        assert _section(guide, title).strip(), f"{guide}: '## {title}' is empty"
    assert re.findall(r"^## (.+)$", _text(guide), re.M) == AREA_SECTIONS
    assert not _text(guide).startswith("---"), "a guide isn't a skill"


@pytest.mark.parametrize("guide", GUIDES)
def test_guide_fields_exist_in_the_answers_contract(guide: str) -> None:
    paths = _settled_paths(guide)
    assert paths, f"{guide}: list the fields as '- `path` ...' bullets"
    for path in paths:
        _resolve(path)


@pytest.mark.parametrize("guide", GUIDES)
def test_guide_lists_every_field_it_owns(guide: str) -> None:
    area = _area(guide)
    expected = {f"areas.{area}"}
    for root in OWNED.get(area, (area,)):
        expected |= _leaves(root)
    assert expected <= set(_settled_paths(guide))


@pytest.mark.parametrize("guide", GUIDES)
def test_guide_saves_and_checks_its_own_area(guide: str) -> None:
    area = _area(guide)
    writing = _section(guide, "Writing the answers")
    assert f"{CLI} answers write <target> --json '" in writing
    assert "<<" not in writing
    check = f"{CLI} answers check <target>/.claude/alpha/project.json --area {area}"
    assert check in _text(guide)


@pytest.mark.parametrize("guide", INSTALL_GUIDES)
def test_install_guides_hand_control_to_install_and_update(guide: str) -> None:
    start = _section(guide, "Before you start")
    assert "`/alpha:install` reads this guide" in start
    assert "`/alpha:update`" in start


@pytest.mark.parametrize(
    "guide",
    [
        "install/areas/design_language.md",
        "install/areas/ui.md",
        "install/areas/accessibility.md",
        "install/areas/data.md",
    ],
)
def test_areas_that_may_not_apply_ask_nothing(guide: str) -> None:
    assert "ask nothing" in _section(guide, "Questions")


def test_data_guide_explains_the_append_only_rule() -> None:
    text = _text("install/areas/data.md")
    assert "append-only" in text and "Stop hook" in text


def test_components_offers_any_stack() -> None:
    text = _text("install/areas/components.md")
    assert f"{CLI} recipe list" in text and "`alpha:stack-recipe`" in text


def test_R35_components_guide_asks_for_not_code() -> None:
    questions = _section("install/areas/components.md", "Questions")
    asked = next(x for x in questions.splitlines() if "**Not code**" in x)
    for kind in ("examples", "fixtures", "reference data", "research"):
        assert kind in asked
    assert "survey" in asked and "secrets" in asked
    assert "`not_code`" in _section(
        "install/areas/components.md", "Writing the answers"
    )
    assert "`not_code`" in _text("install/adopt.md")


def test_R49_components_guide_asks_for_the_run_command() -> None:
    guide = _text("install/areas/components.md")
    assert "`components[].run`" in guide
    question = next(
        line for line in guide.splitlines() if line.startswith("- **Run command**")
    )
    assert "entry point" in question and "`cargo run -p <name>`" in question
    assert "CI never runs it" in question
    assert "set mentalc's run command to" in _text("update/SKILL.md")


def test_agent_workflow_says_the_reviewer_runs_before_main() -> None:
    purpose = _section("install/areas/agent_workflow.md", "Purpose")
    assert "principles-reviewer" in purpose and "before work reaches main" in purpose


def test_design_language_is_the_users_to_skip() -> None:
    questions = _section("install/areas/design_language.md", "Questions")
    assert "Either answer is fine; never argue for one." in questions
    assert 'save `{"defined": false}`' in questions
    assert "Don't suggest colors, typefaces or diagram styles anywhere later" in (
        questions
    )
    purpose = _section("install/areas/design_language.md", "Purpose")
    assert "enforces and recommends nothing" in purpose
    assert "When `design_language.defined` is true" in _section(
        "install/areas/ui.md", "Questions"
    )
    assert "In an adoption, never recommend `enforce`" in questions
    assert "key `design_language.palette_check`" in questions


# --- grilling and stack-recipe ---


EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿⬀-⯿️]")


def test_grilling_credits_its_source_with_the_full_license() -> None:
    text = _text("grilling/SKILL.md")
    credit = re.search(r"<!--(.*?)-->", text, re.S)
    assert credit and "mattpocock/skills" in credit.group(1)
    assert "Permission is hereby granted, free of charge" in credit.group(1)
    assert 'THE SOFTWARE IS PROVIDED "AS IS"' in credit.group(1)


def test_grilling_asks_one_question_at_a_time() -> None:
    rounds = _section("grilling/SKILL.md", "Rounds")
    assert "asked **one question at a time**" in rounds
    assert (
        "headless, and no person is waiting), ask the whole round in one message"
        in (rounds)
    )
    dialog, plain = rounds.split("### A choice: in the dialog")[1].split(
        "### A draft: in plain text"
    )
    assert "the `AskUserQuestion` tool is in your tool list" in dialog
    for limit in ("One question per call.", "2 to 4 options", "at most 12 characters"):
        assert limit in dialog
    assert '" (Recommended)"' in dialog and 'Never add an "Other" option' in dialog
    assert "when the tool isn't in your tool list" in plain


def test_grilling_plain_text_question_ends_with_the_recommendation() -> None:
    rounds = _section("grilling/SKILL.md", "Rounds")
    template = re.search(r"```text\n(.*?)```", rounds, re.S)
    assert template
    lines = template.group(1).strip().splitlines()
    assert len(re.findall(r"\*\*Q\d+\.", template.group(1))) == 1
    assert lines[-1].startswith("Recommended: ")
    assert not EMOJI.search(rounds)
    assert "End the question with the `Recommended:` line" in rounds


def test_grilling_override_protocol_reads_the_exit_codes() -> None:
    text = _text("grilling/SKILL.md")
    assert "Make this the default for future projects too?" in text
    for code in ("exits 0", "exits 3"):
        assert code in text
    protocol = _section("grilling/SKILL.md", "When the user overrides a default")
    assert f"{CLI} answers write <target> --json" in protocol


def test_stack_recipe_drafts_checks_tries_and_adopts() -> None:
    text = _text("stack-recipe/SKILL.md")
    assert "/alpha:install" in _frontmatter("stack-recipe")["description"]
    for call in ("recipe check <target> <stack>", "recipe try <target> <stack>"):
        assert f"{CLI} {call}" in text
    for field in ("bootstrap", "commands", "templates", "test_globs", "ci"):
        assert f"`{field}`" in text
    assert "less proven" in text
    adopting = _section("stack-recipe/SKILL.md", "Adopting a repo's tools")
    for needed in ('"adopted": true', '"extends"', "[baseline.<step>]", "recipe try"):
        assert needed in adopting, needed
    steps = _section("stack-recipe/SKILL.md", "Steps")
    assert f"{CLI} registry list --stack <stack>" in steps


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


# --- the copied reviewer ---


@pytest.mark.parametrize(
    ("path", "source"),
    [
        ("project-files/skills/review-change/SKILL.md", "ponytail-review"),
        ("project-files/skills/audit/SKILL.md", "ponytail-audit"),
        ("project-files/agents/principles-reviewer.md", "ponytail-review"),
    ],
)
def test_ponytail_adaptations_credit_it_with_the_full_license(
    path: str, source: str
) -> None:
    text = (PLUGIN_ROOT / path).read_text()
    credit = re.search(r"<!--(.*?)-->", text, re.S)
    assert credit and f"`{source}` skill" in credit.group(1)
    assert "Copyright (c) 2026 DietrichGebert" in credit.group(1)
    assert 'THE SOFTWARE IS PROVIDED "AS IS"' in credit.group(1)


def test_the_reviewer_needs_a_concrete_case_and_checks_visuals() -> None:
    text = (PLUGIN_ROOT / "project-files/agents/principles-reviewer.md").read_text()
    assert "No case, no finding." in text
    for lens in ("lens:bug", "lens:risk", "lens:scale", "lens:speed", "lens:lean"):
        assert lens in text
    assert "When the brief lists `design-language`" in text
    assert "The design language guides, it isn't a wall" in text


def test_F16_the_kit_says_the_drift_rules() -> None:
    """In an adopted project the docs drifted from the code while every check,
    hook and review passed: the reviewer, the audit and the skills each say
    the rule that would have caught their part of it."""
    reviewer = (PLUGIN_ROOT / "project-files/agents/principles-reviewer.md").read_text()
    for part in (
        "a finding against that principle unless its override allows it",
        "needs no harm case: its case is the rule's text and the line that breaks it",
        "a statement anywhere that the change makes false",
        "older drift the change doesn't touch stays out",
        "`python3 .claude/alpha/hooks/review.py brief --part <k>`",
        'add `"part": <k>`',
        "naming a part isn't narrowing it",
        "the lines under `## Lines the commits since changed`",
        "`## Rules the principles cite`",
        "`## Shortcuts added`",
    ):
        assert part in reviewer, part
    for skill in ("audit", "review-change"):
        text = (PLUGIN_ROOT / f"project-files/skills/{skill}/SKILL.md").read_text()
        assert (
            "a decision only when it breaks no principle, stack rule or rule a "
            "principle cites and the expected load doesn't cross its limit; otherwise "
            "it is a finding against that principle unless its override allows it"
        ) in text, skill
        assert "is a decision, not a finding" not in text, skill
    review = _section("plan/SKILL.md", "3. Self-review")
    for part in (
        "**Principles.**",
        "the active principles and the rules they cite",
        "asks the user at the approval for an override with the decision skill",
        "never a `shortcut:` note",
    ):
        assert part in review, part
    assert "the build keeps the principle" in _section(
        "execute/SKILL.md", "2. Rulings, not stalls"
    )
    reviews = _text("execute/reviews.md")
    for part in (
        "`python3 .claude/alpha/hooks/review.py parts`",
        "one principles-reviewer per part, in parallel",
        "`all parts recorded`",
        "a fresh one again for each part still `waiting`, at most three times",
        "as the follow-up review, one per part as step 1 says,",
    ):
        assert part in reviews, part
    for rel in ["execute/SKILL.md", *EXECUTE_PARTS]:
        assert "alpha-review show" not in _text(rel), rel
    adopt = _text("install/adopt.md")
    checks = next(b for b in adopt.splitlines() if b.startswith("- Repository checks:"))
    for part in (
        "and `consistency` when its docs claim checks or list exceptions",
        "`bootstrap --capture-baselines`",
        "`p5-baseline-consistency`",
    ):
        assert part in checks, part
    assert "before its file and its opt-out exist" in adopt
    assessment = _section("install/adopt.md", "5. Assessment")
    for part in (
        "an `Enforced by` line",
        "an Exceptions row with no opt-out behind it",
        "a repo rule that restates an alpha principle or stack rule",
        "by reading and searching",
        "build the named check or reword the claim",
        "for each Exceptions row with no opt-out, whether to remove it; each answer "
        "is a P4 step",
        "`= alpha <id>`",
        "never a new principle",
    ):
        assert part in assessment, part
    update = _text("update/SKILL.md")
    for part in (
        "`python3 .claude/alpha/checks/consistency.py`",
        "adding `consistency` to `adoption.baselines`",
        f"`{CLI} adopt gaps <target> --save`",
        "then step 6's update again,",
        f"`{CLI} baseline capture <target> --check consistency`",
        "fix each finding in the update's branch",
    ):
        assert part in update, part
