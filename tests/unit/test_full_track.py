"""The full track: brainstorm, plan, execute and autopilot (spec, R8.3 to R8.9)."""

import re
import tomllib

import pytest

from alpha.cli import PLUGIN_ROOT
from alpha.run_status import check_line

SKILLS = PLUGIN_ROOT / "skills"
FULL_TRACK = ["brainstorm", "plan", "execute", "autopilot"]


def _skill(name: str) -> str:
    return (SKILLS / name / "SKILL.md").read_text()


def _steps(text: str) -> list[str]:
    return re.findall(r"^\d+\. (.*)$", text, re.M)


def _in_order(steps: list[str], starts: list[str]) -> list[int]:
    return [next(i for i, s in enumerate(steps) if s.startswith(x)) for x in starts]


def test_R8_3_brainstorm_designs_before_anything_is_built():
    text = _skill("brainstorm")
    steps = _steps(text)
    order = [
        "Research the code.",
        "Run the playbook's research steps.",
        "Deep research.",
        "Ask what the user wants",
        "Lay out the approaches",
        "Play the design back in sections",
        "Write `specification.md`",
        "Builder check.",
        "Get the user's approval",
        "Hand off to `/alpha:plan`",
    ]
    found = _in_order(steps, order)
    assert found == sorted(found)
    playbook = next(s for s in steps if s.startswith("Run the playbook's research"))
    for step in ("reproduce", "root cause", "baseline", "pin"):
        assert step in playbook, step
    deep = next(s for s in steps if s.startswith("Deep research."))
    assert (
        "`alpha:researcher`" in deep and "`research.md`" in deep and "sources" in deep
    )
    ask = next(s for s in steps if s.startswith("Ask what the user wants"))
    assert "before how" in ask and "one question at a time" in ask
    assert "in a message of their own" in text
    assert "Nothing but the folder is written until the user approves" in text
    approve = next(s for s in steps if s.startswith("Get the user's approval"))
    assert "the branch or the worktree" not in approve
    assert "plan's approval" in approve
    template = text.split("```markdown")[1].split("```")[0]
    assert "| ID | Requirement | Acceptance check | Test |" in template
    for heading in ("Why", "Requirements", "Design", "Decisions", "Out of scope"):
        assert f"## {heading}" in template, heading


def test_R8_3_the_folder_is_named_by_the_playbook():
    text = _skill("brainstorm")
    rows = dict(re.findall(r"^\| (\w[\w ]*) \| `docs/alpha/([a-z-]+)/` \|", text, re.M))
    assert rows == {
        "Feature": "features",
        "Bug fix": "bug-fixes",
        "Refactoring": "refactorings",
        "Perf": "perf",
    }
    assert "`docs/alpha/<folder>/<YYYY-MM-DD>-<slug>/`" in text
    approval = next(s for s in _steps(text) if s.startswith("Get the user's approval"))
    assert "`<type>/<name>`" in approval and "without its date" in approval
    back = next(line for line in text.splitlines() if "no full track" in line)
    assert "`/alpha:do <task>`" in back
    for mode in ("investigation", "prototype", "pause", "session pickup"):
        assert mode in back.lower(), mode


def test_R8_3_the_builder_check_runs_each_check_through_the_design():
    steps = _steps(_skill("brainstorm"))
    check = next(s for s in steps if s.startswith("Builder check."))
    for part in (
        "run each acceptance check through the Design's rules",
        "an empty input",
        "a loop",
        "unreachable code",
        "a cap reached",
        "report each check the Design contradicts",
        "Fix the spec for each check it reports",
    ):
        assert part in check, part
    spec = next(s for s in steps if s.startswith("Write `specification.md`"))
    assert "never a line number" in spec
    agent = (PLUGIN_ROOT / "agents" / "spec-checker.md").read_text()
    assert "only the questions" not in agent
    body = agent.split("---", 2)[2]
    for part in (
        "run each acceptance check through the Design",
        "report each check the Design contradicts or that fails",
        "then the questions",
    ):
        assert part in body, part


def test_R8_3_the_builder_check_runs_concrete_claims():
    """A spec named a step number and a count its acceptance checks never
    matched in the project; the builder check read them and let them pass,
    and the build found the mismatch hours later."""
    check = next(
        s for s in _steps(_skill("brainstorm")) if s.startswith("Builder check.")
    )
    brief = check.split('with this brief: "')[1].split('" Fix the spec')[0]
    agent = _agent("spec-checker")
    for text in (brief, agent):
        claims = _sentence(text, "concrete value")
        for part in (
            "run each concrete value an acceptance check claims",
            "(a step number, a level, a count, an output)",
            "with the project's existing CLI, data or tests",
            "report each mismatch with the command and its output",
        ):
            assert part in claims, part
        assert "never run" not in claims and "don't run" not in claims
    assert '" Fix the spec for each check it reports, and for each mismatch.' in check


def test_R8_4_plan_has_interfaces_expected_output_and_review_focus():
    text = _skill("plan")
    template = text.split("```markdown")[1].split("```")[0]
    for part in ("Spec: specification.md", "## Global constraints", "## Review Focus"):
        assert part in template, part
    task = template.split("## Task <N>:")[1]
    for part in ("Files:", "Interfaces:", "Expected:", "commit skill"):
        assert part in task, part
    assert "git commit -m" not in text
    review = text.split("## 3. Self-review")[1].split("\n## ")[0]
    checks = re.findall(r"^\d+\. \*\*(.+?)\*\*", review, re.M)
    assert checks == [
        "Spec coverage.",
        "Spec trace.",
        "Step scan.",
        "Consistency.",
        "Review Focus.",
        "Checkpoints.",
        "Proportion.",
        "Paths and references.",
        "Outside facts.",
        "Risky algorithms.",
        "Run needs.",
        "Generated files.",
        "First reader.",
        "Principles.",
        "Text checks.",
    ]
    paths = _self_review_check("Paths and references.")
    assert "plan check <folder>" in paths and "`ok:`" in paths
    assert "commit-msg hook" in paths
    steps = next(s for s in _steps(text) if s.startswith("Write each step"))
    for part in (
        "a new test file included",
        "`verified: <the command you ran, or the doc and section>`",
        "`unverified`",
        "a spike",
        "no_credential (unverified)",
    ):
        assert part in steps, part
    assert "plan check" in _autopilot_mode()
    assert "**Native**" in text and "**Subagents**" in text
    assert "with your recommendation" in text
    assert "`/alpha:brainstorm`" in text.split("## 1. ")[1].split("\n## ")[0]
    assert "Hand off to `/alpha:execute`" in text
    assert "**Autopilot**" in text
    assert "`/alpha:autopilot`" in text.split("## 4. ")[1].split("\n## ")[0]
    assert "built native | with subagents | by autopilot, in a worktree" in template
    mode = text.split("## 4. ")[1].split("\n## ")[0]
    for part in ("a new worktree", "this checkout", "Autopilot always", "trunk-based"):
        assert part in mode, part


def _self_review_check(name: str) -> str:
    review = _skill("plan").split("## 3. Self-review")[1].split("\n## ")[0]
    return review.split(f"**{name}**")[1].split("\n")[0]


def test_R8_4_the_plan_self_review_runs_the_text_checks():
    check = _self_review_check("Text checks.")
    for part in (
        "`[[repo_checks]]`",
        'id = "typos"',
        'id = "markdown"',
        "`mise exec -- typos <folder>/plan.md`",
        "`mise exec -- rumdl check <folder>/plan.md`",
        "every finding",
    ):
        assert part in check, part


def test_R8_4_each_item_lands_with_its_first_reader():
    check = _self_review_check("First reader.")
    for part in (
        "field",
        "function",
        "type",
        "export",
        "non-test code",
        "`dead_code`",
        "first task that reads it",
        "Files",
        "run `plan check` again until it prints `ok:`",
    ):
        assert part in check, part


def test_R8_3_brainstorm_runs_the_text_checks_before_approval():
    text = _skill("brainstorm")
    approve = next(s for s in _steps(text) if s.startswith("Get the user's approval"))
    commit = approve.index("commit")
    for part in (
        "`[[repo_checks]]`",
        "`mise exec -- typos <folder>/research.md <folder>/specification.md`",
        "`mise exec -- rumdl check <folder>/research.md <folder>/specification.md`",
    ):
        assert 0 <= approve.find(part) < commit, part


def test_R8_4_every_tool_a_step_runs_is_checked():
    steps = next(s for s in _steps(_skill("plan")) if s.startswith("Write each step"))
    for part in (
        "`missing: <probe and its output>`",
        "`verified: <probe and its output>`",
        "`mise install --dry-run-code`",
        "`mise which <tool>`",
        "`command -v <tool>`",
        "`<tool> --version`",
        "the commands CLAUDE.md lists for a component",
        "the lockfile or the toolchain file pins",
        "an `install` line",
    ):
        assert part in steps, part


def test_R8_4_a_pinned_value_is_written_before_the_code():
    steps = next(s for s in _steps(_skill("plan")) if s.startswith("Write each step"))
    for part in (
        "a value the spec pins",
        "before the code",
        "fail against the old value",
        "the test runner",
        "a tool already installed",
    ):
        assert part in steps, part


def test_R8_4_the_plan_lists_its_run_needs():
    text = _skill("plan")
    template = text.split("```markdown")[1].split("```")[0]
    needs = template.index("## Run needs")
    assert template.index("## Checkpoints") < needs < template.index("## Task <N>:")
    block = template[needs:].split("## Task <N>:")[0]
    line = (
        "- <kind>: <what> — <tasks> — <cost> — instead: <the alternative, or none>"
        " — <answer>"
    )
    assert line in block
    assert "None." in block
    write = text.split("## 2. ")[1].split("\n## ")[0]
    step = next(s for s in _steps(write) if s.startswith("Write Run needs"))
    for part in (
        "`install`",
        "`dependency`",
        "`permission`",
        "`config`",
        "`asks`",
        "version",
        "source",
        "download size",
        "package",
        "reason",
        "narrow",
        "`Edit(...)`",
        "the step that hits it",
        "never `Write(...)`",
        "broad rule",
        "auto mode",
        ".cargo",
        ".husky",
        ".devcontainer",
        ".vscode",
        "`instead:`",
        "`None.`",
    ):
        assert part in step, part
    review = text.split("## 3. Self-review")[1].split("\n## ")[0]
    check = next(s for s in _steps(review) if s.startswith("**Run needs.**"))
    for part in ("`missing`", "replaced", "listed", "dependency"):
        assert part in check, part


def test_R8_4_run_needs_are_asked_at_approval():
    text = _skill("plan")
    approval = text.split("## 4. ")[1].split("\n## ")[0]
    for part in (
        "Run needs",
        "same round",
        "one dialog per line",
        "`AskUserQuestion`",
        "the need with its cost",
        "the recommended option",
        "`instead:`",
        "when it has one",
        '`approved by the user on <date>: "<their words>"`',
        '`declined by the user on <date>: "<their words>"`',
        "its alternative",
        "a change the user agrees",
        "before the approval completes",
    ):
        assert part in approval, part
    reply = text.strip().splitlines()[-1]
    assert reply.startswith("**Reply:**") and "run needs" in reply


def test_R8_4_where_is_asked_only_after_native_or_subagents():
    approval = _skill("plan").split("## 4. ")[1].split("\n## ")[0]
    for part in (
        "once the user has picked Native or Subagents",
        "its own question",
        "never in the same dialog as the mode",
        "Autopilot never shows it",
    ):
        assert part in approval, part
    assert "Then where, for Native and Subagents" not in approval


def _plan_step(start: str) -> str:
    return next(s for s in _steps(_skill("plan")) if s.startswith(start))


def test_R8_4_the_plan_traces_each_requirements_test():
    check = _self_review_check("Spec trace.")
    for part in (
        "Test column",
        "level",
        "with a test step for it and the file in its Files",
        "changes the spec's row",
        "shows the change at the approval",
    ):
        assert part in check, part
    approval = _skill("plan").split("## 4. ")[1].split("\n## ")[0]
    for part in (
        "each spec row the plan changed",
        "with `specification.md` when the plan changed a row of it",
    ):
        assert part in approval, part


def test_R8_4_a_risky_algorithm_gets_a_spike_step():
    step = _plan_step("Write each step")
    risky = step.split("A risky algorithm gets a spike too")[1].split(". ")[0]
    for part in (
        "a cap",
        "by construction",
        "a walk whose cost grows",
        "worst input",
        "time limit",
        "Ruling",
    ):
        assert part in risky, part
    check = _self_review_check("Risky algorithms.")
    for part in ("spike", "time limit"):
        assert part in check, part


def test_R8_4_the_task_that_builds_a_behavior_pins_it():
    step = _plan_step("Write each step")
    for part in (
        "slow test",
        "the task that builds the behavior",
        "never a later one",
        "time limit",
        "instead of hanging",
    ):
        assert part in step, part


def test_R8_4_the_self_review_catches_widths_estimates_and_hand_made_files():
    assert "width" in _self_review_check("Consistency.")
    assert "estimate" in _self_review_check("Step scan.")
    check = _self_review_check("Generated files.")
    for part in ("generator", "`generate`", "by hand"):
        assert part in check, part


def test_R8_4_a_new_variant_names_every_list_it_grows():
    step = _plan_step("Map the files first")
    for part in (
        "enum variant",
        "a code, a kind or a role",
        "searches for every list",
        "exhaustive match",
        "snapshot",
        "names each file",
    ):
        assert part in step, part


def test_R8_4_an_mcp_server_is_tested_over_stdio():
    """A subagent approved an MCP server in the user's settings to test it;
    only the user's session changes settings, and the server's own binary
    answers the same requests over stdin and stdout."""
    mcp = _sentence(_plan_step("Write each step"), "MCP server")
    for part in (
        "A test of an MCP server drives the server's binary over stdin and stdout",
        "(or the MCP Inspector's CLI mode)",
        "never through Claude Code's MCP approval",
    ):
        assert part in mcp, part


def test_R8_4_timing_limits_hold_under_load():
    """A test's 200 ms limit held alone and failed under the full check run
    on a loaded machine, and a test over the speed budget stopped a task
    that hadn't planned its Exceptions row."""
    step = _plan_step("Write each step")
    load = _sentence(step, "loaded machine")
    for part in (
        "A test's time limit holds under the full check run on a loaded machine",
        "(at least 2 s)",
        "or the test waits on an event rather than a sleep",
    ):
        assert part in load, part
    budget = _sentence(step, "speed budget")
    for part in (
        "When CONTRIBUTING.md holds a test speed budget",
        "the task with a test expected over it names the Exceptions row it adds",
    ):
        assert part in budget, part


def test_R8_4_a_new_component_is_a_run_need():
    """A task that added a component stopped the run on principles only the
    user could pick; a `config` run need asks it at the approval."""
    step = _plan_step("Write Run needs")
    line = _sentence(step, "adds a component")
    assert (
        "a task that adds a component is a `config` line naming the component, "
        "asked at the approval"
    ) in line
    assert (
        "the task then builds on the component the run need added and doesn't "
        "add it again"
    ) in step


def test_R8_9_plan_marks_checkpoints():
    text = _skill("plan")
    template = text.split("```markdown")[1].split("```")[0]
    checkpoints = template.index("## Checkpoints")
    assert template.index("## Review Focus") < checkpoints
    assert checkpoints < template.index("## Task <N>:")
    assert "- After Task <N>: <one-line reason>" in template
    assert "None: 6 tasks or fewer." in template
    assert "None: dropped by the user." in text
    write = text.split("## 2. ")[1].split("\n## ")[0]
    step = next(s for s in _steps(write) if s.startswith("Write Checkpoints"))
    for part in (
        "dependency",
        "public interface",
        "record format",
        "I/O",
        "one interface",
        "6 tasks or fewer",
        "4-6 tasks",
        "last task",
    ):
        assert part in step, part
    review = text.split("## 3. Self-review")[1].split("\n## ")[0]
    check = next(s for s in _steps(review) if s.startswith("**Checkpoints.**"))
    assert "last task" in check
    approval = text.split("## 4. ")[1].split("\n## ")[0]
    assert "accept the checkpoints, move them or drop them" in approval
    reply = text.strip().splitlines()[-1]
    assert reply.startswith("**Reply:**") and "checkpoints" in reply


def test_R8_5_execute_keeps_a_ledger_and_rules_on_deviations():
    text = _skill("execute")
    assert "`.claude/alpha/notes/<slug>/progress.md`" in text
    assert "`# Ledger: <plan path>`" in text
    assert "`Task <N>: complete" in text and "never redone" in text
    assert (
        "`Task <N>: Ruling [<scope> <class>]: <what> — <why> — <cost if wrong>`" in text
    )
    stops = text.split("Four things stop you")[1].split("\n\n")[0]
    for stop in ("irreversible", "security", "outside the checkout", "a guess"):
        assert stop in stops, stop
    subagents = _subagents()
    assert "one task at a time" in subagents
    assert "`review-change`" in subagents and "five fix rounds" in subagents
    assert "`/alpha:plan`" in text.split("## 1. ")[1].split("\n## ")[0]


def test_R8_5_execute_builds_in_the_worktree_the_plan_names():
    check = _skill("execute").split("## 1. ")[1].split("\n## ")[0]
    for part in (
        "`in a worktree`",
        "`git switch <default branch>`",
        "`git worktree add .claude/worktrees/<name> <branch>`",
        "`EnterWorktree`",
        "setup command",
        "linked worktree",
        "already names `.claude/worktrees/<name>`",
    ):
        assert part in check, part
    assert check.index("already names") < check.index("The folder is")


def _execute_file(name: str) -> str:
    """A part of the execute skill kept beside SKILL.md to hold its size."""
    return (SKILLS / "execute" / f"{name}.md").read_text()


def _subagents() -> str:
    """The Subagents paragraph and the list of review rules under it."""
    return _execute_file("subagents").split("**Subagents.**")[1].split("\n\n**")[0]


def test_R8_5_execute_names_its_subagents_file():
    """agnix --strict failed the execute skill at about 6099 tokens, over
    the Agent Skills spec's 5000, so Subagents mode moved beside it."""
    each_task = _execute_section(3)
    for name in ("subagents", "checkpoints"):
        path = f"`${{CLAUDE_PLUGIN_ROOT}}/skills/execute/{name}.md`"
        assert path in each_task, name
        text = _execute_file(name)
        assert text.splitlines()[0] == "<!--", name
        assert "Copyright (c) 2025 Jesse Vincent" in text, name
    assert "# Execute: Subagents mode" in _execute_file("subagents")
    assert "# Execute: checkpoints" in _execute_file("checkpoints")
    assert "**Subagents.** You are the controller" not in _skill("execute")
    assert "**Agent names.** Every agent" not in _skill("execute")
    assert "`- After Task <N>:`" not in _skill("execute")
    assert "`subagents.md`" in _autopilot_mode()
    do_names = _skill("do").split("**Agent names.**")[1].split("\n\n")[0]
    assert "`subagents.md`" in do_names


def _reviewer_brief() -> str:
    return _subagents().split("fresh task reviewer")[1].split("Send the findings")[0]


def _implementer_brief() -> str:
    return _subagents().split("fresh task reviewer")[0]


def _agent(name: str) -> str:
    return (PLUGIN_ROOT / "agents" / f"{name}.md").read_text().split("---", 2)[2]


def test_R8_5_checks_never_share_a_build_folder():
    """A run checked one commit alone in a temporary worktree that shared
    the real tree's Cargo target folder; once it was deleted, the real
    tree's build failed on a build script that kept the deleted path. The
    system temp folder can differ between processes, so check trees live
    in the checkout's git dir, where `alpha status --run` names them."""
    checkpoints = _execute_file("checkpoints").split("**Checkpoints.**")[1]
    checkpoints = checkpoints.split("\n\n")[0]
    for part in (
        "each task's commit was checked when it was made",
        "doesn't check earlier commits again in a separate tree",
    ):
        assert part in checkpoints, part
    worktrees = _worktrees()
    for part in (
        "throwaway worktree for checking one commit",
        "its own build output",
        "`CARGO_TARGET_DIR=<tree>/target`",
        "`UV_PROJECT_ENVIRONMENT=<tree>/.venv`",
        '`mktemp -d "<scratch>/check-XXXXXX"`',
        "`git worktree remove --force`",
        "when the check ends",
        "`mkdir -p`",
        "`<git dir>/alpha/tmp/<slug>/`",
        "Every temporary file an agent makes",
    ):
        assert part in worktrees, part
    scratch = (
        "`<git dir>/alpha/tmp/`",
        "`git rev-parse --absolute-git-dir`",
        "`Scratch:`",
        "`CARGO_TARGET_DIR=<tree>/target`",
        "`UV_PROJECT_ENVIRONMENT=<tree>/.venv`",
    )
    for text in (worktrees, _reviewer_brief(), _agent("task-reviewer")):
        assert "temporary folder" not in text
        assert "`mktemp -d`" not in text
        for part in scratch:
            assert part in text, part
    suites = next(s for s in _subagents().split(". ") if "slow and release" in s)
    for part in ("in the build's checkout", "never in a reviewer's check tree"):
        assert part in suites, part


def test_R8_5_the_reviewer_mutates_each_new_rule():
    """Tests that passed review caught none of a rule's flipped conditions:
    the reviewer read them but never broke the code they guard."""
    for text in (_reviewer_brief(), _agent("task-reviewer")):
        for part in (
            "key branch",
            "each rule the task adds",
            "a flipped condition",
            "undo",
            "finding",
        ):
            assert part in text, part
    reviewer = _agent("task-reviewer")
    assert "change no file outside `<scratch>` and your report's file" in reviewer
    assert "outside your check tree" not in reviewer


def test_R8_5_test_first_is_shown_and_checked():
    """Test-first rested on the implementer's word: a test written after
    its code, passing on BASE, went through review unseen."""
    brief = _implementer_brief()
    assert "failing run" in brief and "expects it to fail" in brief
    implementer = _agent("implementer")
    assert "failing run" in implementer
    assert "each test the brief or plan step expects to fail" in implementer
    for text in (_reviewer_brief(), _agent("task-reviewer")):
        for part in (
            "on BASE's code",
            "the fixtures and helpers it reads, taken from HEAD",
            "not on a missing fixture",
            "`#[cfg(test)]`",
            "slow",
            "never a ruling",
        ):
            assert part in text, part


def test_R8_5_every_report_names_its_round():
    """A late report from an earlier fix round read as the newest, and the
    controller acted on findings already fixed."""
    for text in (_subagents(), _agent("implementer"), _agent("task-reviewer")):
        for part in (
            "`Task <N>, round <r>:`",
            "`Checkpoint after Task <N>, round <r>:`",
            "`Final, round <r>:`",
            "newest round",
        ):
            assert part in text, part
    implementer = _agent("implementer")
    assert "In a full-track build" in implementer
    assert "a `/alpha:do` slice's report" in implementer


def test_R8_5_reviewers_never_stash():
    """A reviewer stashed in its check tree; the stash is the repository's,
    so it landed in every worktree's `git stash list`. The mutation is made
    in the reviewer's one check tree, never a tree of its own."""
    for text in (_reviewer_brief(), _agent("task-reviewer")):
        for part in ("never `git stash`", "every worktree", "`git checkout -- <path>`"):
            assert part in text, part
        mutation = next(s for s in re.split(r"\.\s", text) if "key branch" in s)
        assert "check tree at HEAD" in mutation
        assert "a check tree at head" not in mutation.lower()


def _worktrees() -> str:
    return _skill("do").split("**Worktrees.**")[1].split("\n\n")[0]


def test_R8_5_each_role_reuses_one_check_tree():
    """A long run made a check tree per check and per mutation, each with
    its own Cargo target, and filled the disk with trees no agent could
    remove; a target shared by two trees ran the other tree's stale code."""
    reviewer = (_agent("task-reviewer"), _reviewer_brief())
    roles = (_worktrees(), _execute_file("subagents"))
    for text in (*reviewer, *roles):
        for part in (
            "`<scratch>/review`",
            "`git worktree add --detach`",
            "when `git worktree list` doesn't name it",
            "--scratch` may have removed it",
            "`git checkout -- .`",
            "`git clean -fdq`",
            "`git checkout --force --detach <sha>`",
            "ignored build output",
            "a build output is never shared by two trees",
            "the other tree's stale code",
            "never a tree per check or per mutation",
        ):
            assert part in text, part
        moves = ("`git checkout -- .`", "`git clean -fdq`", "`git checkout --force")
        assert [text.index(m) for m in moves] == sorted(text.index(m) for m in moves)
        assert text.index("`git worktree add --detach`") < text.index(moves[0])
        # git can drop a tree's registration and leave its files, or keep
        # listing a tree whose folder is gone.
        for part in (
            "`git worktree prune` first",
            "unless its folder still exists",
            "report it instead of guessing",
            "never delete it",
        ):
            assert part in text, part
        prune = text.index("`git worktree prune`")
        assert prune < text.index("`git worktree add --detach`")
    for text in reviewer:
        assert "`mktemp" not in text
        assert "`git worktree remove --force`" not in text
    assert "leave it in place for the next reviewer" in reviewer[0]
    for text in roles:
        assert "each role checks commits in one check tree it reuses" in text
        assert "`<scratch>/<role>`" in text
    assert "any other agent that checks a commit alone does the same" in roles[1]
    light = next(s for s in _worktrees().split(". ") if "`mktemp -d" in s)
    for part in ("On the light track", "`git worktree remove --force`", "check ends"):
        assert part in light, part
    assert "full-track" not in light


def test_R8_7_the_build_stops_below_the_disk_floor():
    """Check trees filled the disk mid-run, and the build went on
    dispatching agents whose commands then failed for want of space."""
    subagents = _execute_file("subagents")
    disk = next(p for p in subagents.split("\n\n") if "`Disk:`" in p)
    clean = '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" run clean <root> <slug> --scratch`'
    for part in (
        "Before each dispatch",
        '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --run`',
        "`under the 10 GiB floor`",
        clean,
        "only when its `Running:` line names no agent but `alpha:orchestrator`",
        "wait for each other agent's report first",
        "still under",
        "dispatch nothing",
        "`autopilot.md`",
    ):
        assert part in disk, part
    assert "as none does between dispatches" not in disk
    assert disk.index("`Disk:`") < disk.index(clean) < disk.index("still under")
    stop = next(line for line in _autopilot_mode().splitlines() if "GiB free`" in line)
    line = "Run: interrupted — disk: <n> GiB free"
    for part in (
        f"`{line}`",
        "still under",
        "hand back",
        "`Interrupted: disk",
        "never a `blocked` line",
        "only once the user frees space",
    ):
        assert part in stop, part
    assert check_line(line.replace("<n>", "8.2"), "") == line.replace("<n>", "8.2")
    resume = next(
        s for s in _steps(_launcher_section(3)) if s.startswith("Interrupted:")
    )
    for part in (
        "`Run: interrupted — disk: <n> GiB free`",
        "`Disk:` line",
        "still says `under the 10 GiB floor`",
        "resume nothing",
        "how much is free",
        "`/alpha:autopilot` resumes it once they free space",
        "Usage-limit, API-error and disk interruptions don't count toward the three",
    ):
        assert part in resume, part
    disk = resume.index("`Run: interrupted — disk: <n> GiB free`")
    assert disk < resume.index("Continue the same orchestrator with `SendMessage`")


def test_R8_5_the_controller_clears_an_unlisted_check_tree():
    """git dropped a check tree's registration but left its folder; each
    fresh reviewer reported the folder as told, nobody removed it, and the
    test-first and mutation checks were skipped for the rest of the run."""
    floor = next(p for p in _execute_file("subagents").split("\n\n") if "`Disk:`" in p)
    tree = floor[floor.index("reports that its check tree's folder") :]
    clean = '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" run clean <root> <slug> --scratch`'
    line = "Run: interrupted — check tree <path>"
    for part in (
        "reports that its check tree's folder exists",
        "`git worktree list` doesn't name it",
        f"run {clean} under the same `Running:` rule",
        "still there",
        "dispatch nothing",
        f"in Autopilot, write `{line}`",
        "`Interrupted: check tree <path>`",
        "tell the user which folder to delete",
    ):
        assert part in tree, part
    assert tree.index(clean) < tree.index("still there") < tree.index(line)
    assert check_line(line.replace("<path>", "/s/review"), "").endswith("/s/review")
    resume = next(
        s for s in _steps(_launcher_section(3)) if s.startswith("Interrupted:")
    )
    held = resume.index(f"`{line}` while that folder exists")
    assert resume.index("resume nothing") < held
    assert held < resume.index("Continue the same orchestrator with `SendMessage`")


_REPORT_FILE = "`.claude/alpha/notes/<slug>/reports/task-<N>-<role>-round-<r>.md`"


def _sentence(text: str, part: str) -> str:
    return next(s for s in re.split(r"(?<=\.)\s+", text) if part in s)


def test_R8_5_reports_are_short_and_keep_detail_in_a_file():
    """A long run's orchestrator compacted on reports of a hundred lines
    each, holding failing runs and mutation tables it never needed to
    settle a step, and lost the rulings it had not yet recorded."""
    subagents = _execute_file("subagents")
    ruling = "`Task <N>: Ruling [<scope> <class>]: <what> — <why> — <cost if wrong>`"
    texts = {
        "implementer": (_agent("implementer"), "your status"),
        "reviewer": (_agent("task-reviewer"), "your verdict"),
        "subagents": (subagents, "the verdict or status"),
    }
    for name, (text, verdict) in texts.items():
        short = _sentence(text, "at most 25 lines")
        for part in (
            "In a full-track build",
            "the work and round",
            verdict,
            "the commits",
            "the tests red then green as counts",
            "each finding as `<file>:<line> — <problem> — <fix>`",
            "a `Not checked:` line",
            f"each ruling in the ledger's form, {ruling}",
        ):
            assert part in short, (name, part)
        detail = _sentence(text, _REPORT_FILE)
        for part in ("The full detail", "goes to", "named on the report's last line"):
            assert part in detail, (name, part)
        assert text.index(short) < text.index(detail), name
    roles = {
        "implementer": ("`<role>` `implementer`", "the failing runs"),
        "reviewer": ("`<role>` `reviewer`", "the mutation table"),
        "subagents": (
            "`<role>` `implementer` or `reviewer`",
            "(failing runs, the mutation table, a docs checklist)",
        ),
    }
    for name, parts in roles.items():
        detail = _sentence(texts[name][0], _REPORT_FILE)
        for part in parts:
            assert part in detail, (name, part)
    for name in ("implementer", "subagents"):
        detail = _sentence(texts[name][0], _REPORT_FILE)
        for part in (
            "`checkpoint-<N>-implementer-round-<r>.md`",
            "`final-implementer-round-<r>.md`",
        ):
            assert part in detail, (name, part)
    principles = "the principles reviewer's report is its review record, unchanged"
    assert principles in _sentence(subagents, _REPORT_FILE)
    # The failing run moves to the file: the report gives counts.
    failing = _sentence(_agent("implementer"), "failing run")
    assert "in a full-track build, in the report's file" in failing
    # The reviewer looks for the failing run where the report now puts it.
    for text in (_agent("task-reviewer"), _reviewer_brief()):
        failing = _sentence(text, "without its failing run")
        assert "without its failing run in its report's file" in failing
        assert "(named on its last line)" in failing
    controller = _sentence(subagents, "word for word")
    for part in (
        "Read that file only when the summary doesn't settle a step",
        "record the report's rulings word for word",
    ):
        assert part in controller, part


def test_R8_5_briefs_name_only_the_work():
    """Each brief repeated the run's rules, about a third of its length, in
    every dispatch; the SubagentStart hook now gives them to every subagent
    of the run, so a brief repeats them only when the hooks are off."""
    subagents = _execute_file("subagents")
    assert "Every brief you give a subagent says to never set" not in subagents
    hook = _sentence(_subagents(), "SubagentStart")
    for part in (
        "The SubagentStart hook gives every subagent of the run its run rules",
        "`alpha: run rules (<slug>):`",
        "the Bash timeout 600000 for a long command",
        "never `run_in_background` or `Monitor`",
        "waited on through its notification and never started again",
        "so a brief names only the work, its round and its inputs",
        "and repeats those rules only when",
        '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root>` prints `hooks-off`',
        # The skills are the plugin's, the hooks the project's copies: an
        # older kit's SubagentStart hook gives no run rules.
        "or when `grep -q 'def run_rules' <root>/.claude/alpha/hooks/_common.py`",
        "run once before the first dispatch, finds nothing",
    ):
        assert part in hook, part
    # The rule the run rules don't hold stays in every brief.
    kept = _sentence(_subagents(), "no step that needs")
    for part in ("Every brief still says", "starts before it ends"):
        assert part in kept, part


def test_R8_5_a_fix_round_is_re_reviewed_when_it_changes_code():
    """A run sent every fix round back to a fresh review, a docs typo
    included, and dropped what a reviewer said it hadn't checked."""
    subagents = _subagents()
    again, alone = _sentence(subagents, "reviews again").split("; ")
    for part in (
        "After a fix round",
        "the task reviewer reviews again",
        "when the round changed non-test code or behavior",
    ):
        assert part in again, part
    for part in (
        "when it changed only docs, comments or tests that already passed",
        "read its diff yourself",
        "record a Ruling",
    ):
        assert part in alone, part
    not_checked = _sentence(subagents, "`Not checked:` line goes")
    assert "into the next fix round as a question for the implementer" in not_checked


def test_R8_5_a_passed_tasks_not_checked_items_are_rulings():
    """A task reviewer passed a task with items it hadn't checked; no fix
    round followed, so nothing carried them, and the build log lost them."""
    passed = _sentence(_subagents(), "passes with no fix round")
    for part in ("each item of its `Not checked:` line", "own Ruling"):
        assert part in passed, part
    (ruling,) = re.findall(r"`(Task \d+: Ruling [^`]+)`", passed)
    assert check_line(ruling, "").startswith("Task 4: Ruling 1 [build low]: ")


def test_R8_5_diff_coverage_runs_from_mise():
    """Agents wrote coverage runs of their own while the project's
    `coverage:diff` task checks what CI checks."""
    for part in ("`mise run coverage:diff`", "never a coverage run of their own"):
        assert part in _subagents(), part


def test_R8_5_the_final_review_confirms_its_note():
    """Section 5 never checked the final review's note, so a review that
    didn't record looked done; checkpoints and autopilot already did."""
    steps = _steps(_skill("execute").split("## 5. ")[1].split("\n## ")[0])
    for step in (steps[1], steps[3]):
        for part in (
            "`python3 .claude/alpha/hooks/review.py parts`",
            "`all parts recorded`",
            "once more",
            "from the checkout that holds the branch",
            "`Review: not recorded` with why",
        ):
            assert part in step, (step[:40], part)


def test_R8_5_execute_commits_alpha_writes_with_a_why():
    """alpha commit refuses an update without --body, so the route for a
    part alpha writes stopped at its commit."""
    step = next(s for s in _steps(_skill("execute")) if s.startswith("Update the docs"))
    assert '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" commit . --body "<why>"`' in step
    exception = step.split("Never edit that text by hand")[1]
    for part in (
        "isn't in the components of these principles alpha doesn't write",
        "by hand in `docs/alpha/principles.toml`",
        'after `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update .` and before its commit',
        "Native and Subagents ask which apply",
        "Autopilot queues the `decision`",
    ):
        assert part in exception, part
    # A new component's toolchain and lockfile come from its bootstrap, which
    # the update's commit needs: `alpha commit` skips a path that doesn't exist.
    bootstrap = '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" bootstrap . --component <name>`'
    update = step.index('`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update .`')
    commit = step.index('`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" commit . --body "<why>"`')
    assert update < step.find(bootstrap) < commit
    assert len(_skill("execute").splitlines()) <= 150


def test_R8_5_autopilot_queues_the_new_components_principles():
    """Only the user knows which of the project's own principles bind a new
    component, so an autopilot run builds a guess and asks."""
    mode = _autopilot_mode()
    line = next(s for s in mode.splitlines() if "alpha doesn't write" in s)
    for part in (
        "`Q<n>` `decision`",
        "provisional",
        "lists every existing component",
        "`docs/alpha/principles.toml` by hand",
        "before the update's commit",
        "`Docs map for <name>: …`",
        "`answers write`",
        "Ruling",
    ):
        assert part in line, part


def test_R8_5_the_build_log_outlives_the_ledger():
    """The ledger is gitignored: deleting it without the build log loses
    every ruling's reason and cost."""
    finish = _skill("execute").split("## 6. ")[1].split("\n## ")[0]
    for part in (
        "`build-log.md` beside `plan.md`",
        "every `Task <N>: Ruling` line, numbered or not, and every `Delta`, "
        "`Checkpoint`, `Final:`, `Q<n>:`, `denied` and `blocked` line",
        "word for word and in ledger order",
        "one `docs` commit",
        "```markdown\n# Build log: <plan title>",
    ):
        assert part in finish, part
    assert finish.index("Write the build log") < finish.index("delete the ledger")
    end = _launcher_section(4)
    assert "section 6 says" in end and "`answered` lines" in end
    assert end.index("write the build log") < end.index("delete the ledger")
    done = next(s for s in _steps(_launcher_section(3)) if s.startswith("No open"))
    assert "section 4 step 3" in done


def test_R8_5_the_run_needs_are_met_before_the_first_task():
    """A run stopped 20 minutes in on a tool nobody installed and an edit
    the permission check denied; both could have been met before task 1."""
    needs = SKILLS / "execute" / "run-needs.md"
    assert needs.is_file()
    text = needs.read_text()
    assert text.splitlines()[0] == "<!--"
    assert "# Execute: meet the run needs" in text
    steps = [
        "no section counts as `None.`",
        "`asks`",
        "another session",
        "a `dependency` line needs nothing more",
        "a `chore` commit",
        "Edit tool",
        "the answers",
        "the tool check again",
        "before any task starts",
    ]
    for part in steps:
        assert part in text, part
    found = [text.index(part) for part in steps]
    assert found == sorted(found)
    for part in (
        "`.claude/settings.local.json`",
        "`git rev-parse --show-toplevel` before any `EnterWorktree`",
        "isn't there already",
        "missing",
        "`Run need: added <rule> to <file>`",
        "valid JSON",
        "the plan skill's section 4",
        "`docs` commit",
        "only words in this session",
        "the recipe's add command",
        "from its source",
        "on the plan's branch",
        "the exact rule",
        "the user's yes",
        "the checkout the session started in",
        "`# Ledger:`",
        "stop without writing",
        "When it is missing, create it with the Write tool",
        "`<file>` its absolute path",
        "the started checkout `SKILL.md` section 1 noted",
        "uses its own toplevel",
        "alpha doesn't render",
        "`alpha update` keeps",
        "a part alpha writes",
        "by hand in the build's checkout",
        "from the build's checkout",
        "a failed install",
        "the probe's output",
    ):
        assert part in text, part
    check = _skill("execute").split("## 1. ")[1].split("\n## ")[0]
    paragraph = check.split("**Run needs.**")[1].split("\n\n")[0]
    for part in ("`run-needs.md`", "Native and Subagents", "before task 1"):
        assert part in paragraph, part
    assert "the launcher" in paragraph and "before the dispatch" in paragraph
    assert check.index("names another plan") < check.index("**Run needs.**")
    # The rule goes to the checkout the session started in, so its toplevel
    # is noted before section 1 moves the session into a worktree.
    started = check.index("note `git rev-parse --show-toplevel`")
    assert started < check.index("`EnterWorktree`")
    assert started < check.index("`git switch <default branch>`")


def test_R8_7_a_new_components_principles_are_asked_before_the_build():
    """Only the user knows which of the project's own principles bind a new
    component; its `config` run need is the one point, before any task,
    where the dry run's note names them and the user can still answer."""
    text = (SKILLS / "execute" / "run-needs.md").read_text()
    step = next(s for s in _steps(text) if s.startswith("Make each approved `config`"))
    component = step[step.index("A `config` line that adds a component") :]
    order = [
        "`\"${CLAUDE_PLUGIN_ROOT}/bin/alpha\" answers write . --json '…'`",
        '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update . --dry-run`',
        "ask the user which of the principles its "
        "`<name> isn't in the components of these principles alpha doesn't write` "
        "note names the component joins",
        "in one multi-select question recommending those its code will fall under",
        '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update .`,',
        "add the component by hand to the `components` of each principle picked "
        "in `docs/alpha/principles.toml`",
        '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" bootstrap . --component <name>`',
        '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" commit . --body "<why>"`',
        "before any task",
    ]
    found = [component.find(part) for part in order]
    assert -1 not in found, order[found.index(-1)]
    assert found == sorted(found)


def test_R8_8_a_builds_permission_rules_end_with_it():
    """A grant the build added for itself shouldn't outlive it, and a rule
    the user had before must survive it."""
    finish = _skill("execute").split("## 6. ")[1].split("\n## ")[0]
    for part in (
        "`Run need: added`",
        "Edit tool",
        "unless the user's answer said to keep it",
        "never touched",
    ):
        assert part in finish, part
    assert finish.index("`Run need: added`") < finish.index("delete the ledger")
    # In Autopilot the launcher ends the run, so it removes them.
    ends = next(s for s in _steps(_launcher_section(4)) if s.startswith("The loop"))
    for part in (
        "`Run need: added`",
        "Edit tool",
        "unless the user's answer said to keep it",
        "never touched",
    ):
        assert part in ends, part
    assert ends.index("`Run need: added`") < ends.index("delete the ledger")


def test_R8_6_execute_ends_with_one_principles_review():
    text = _skill("execute")
    sync = text.split("## 4. ")[1].split("\n## ")[0]
    assert "`decision` skill" in sync and "Commit" in sync
    review = text.split("## 5. ")[1].split("\n## ")[0]
    steps = _steps(review)
    found = _in_order(
        steps,
        ["Run the full suites", "Run the principles-reviewer", "Fix", "Run a fresh"],
    )
    assert found == sorted(found)
    fixes = next(s for s in steps if s.startswith("Fix"))
    assert "one pass" in fixes and "fail first" in fixes
    assert "fix check" in next(s for s in steps if s.startswith("Run a fresh"))
    assert "third review" in review
    reply = text.strip().splitlines()[-1]
    assert reply.startswith("**Reply:**")
    assert "every ruling" not in reply and "deferred" in reply
    assert "ranked" in reply and "`build-log.md`" in reply


def test_R8_6_the_report_ranks_the_costly_rulings_and_counts_the_rest():
    """A report of 111 rulings word for word flooded the launcher's context;
    about five of them mattered."""
    report = _report()
    for part in (
        "`Rulings:` with the count per task",
        "whose class isn't `none`, `high` first, then `medium`, then `low`",
        "at most ten",
        "build log keeps every one",
        "Rulings: 111 (Task 1: 3",
    ):
        assert part in report, part
    assert "every `Ruling:`" not in report
    launcher = _skill("autopilot").strip().splitlines()[-1]
    assert "every ruling" not in launcher and "at most ten" in launcher


def test_R8_9_execute_reviews_at_each_checkpoint():
    text = _skill("execute")
    cp = _execute_file("checkpoints").split("**Checkpoints.**")[1]
    for part in (
        "`- After Task <N>:`",
        "`None:`",
        "before the next task",
        "Native, Subagents and Autopilot",
        "everything is committed",
        "fresh principles-reviewer",
        "fail first",
        "fresh implementer",
        "fix check",
        "only when",
        "third review",
        "full suites",
        "skipped with a Ruling",
        "is a Ruling, or a `Q<n>`",
        "`not recorded`",
        "last task",
        "blocked",
        "`## Rework <n>`",
    ):
        assert part in cp, part
    for part in (
        "`not recorded`, whatever findings it names:"
        " run a fresh principles-reviewer again",
        "three reruns that don't record (four `not recorded` lines",
        "no note moved the review's start",
        "never rerun",
    ):
        assert part in cp, part
    launch = next(s for s in _steps(cp) if s.startswith("Check that everything"))
    assert "section 5 step 2" not in launch
    assert (
        "a fresh principles-reviewer from a session started in the checkout"
        " that holds the branch, since the hook records only such a run"
    ) in launch
    fix_check = next(
        s for s in _steps(cp) if s.startswith("Run a fresh principles-reviewer as")
    )
    assert "third review at that checkpoint, not counting unrecorded ones" in fix_check
    assert "When it doesn't record, run it again with a fresh reviewer" in fix_check
    assert "the `complete` line's `open:` names its findings" in fix_check
    convert = next(
        line
        for line in _autopilot_mode().splitlines()
        if line.startswith("- Convert first.")
    )
    assert "checkpoints picked by" in convert
    assert "each checkpoint included, is a Ruling" in convert
    final = text.split("\n## 5. ")[1].split("\n## ")[0]
    assert final.startswith("The final principles review")
    assert "since the last checkpoint" in final
    assert "`Checkpoint`" in text.split("\n## 6. ")[1]
    description = text.split("\ndescription: ")[1].splitlines()[0]
    assert "checkpoint" in description


def test_R8_9_a_review_asked_mid_task_waits_for_the_task_boundary():
    """A review asked for after task 11 paused task 13's implementer and kept
    its work in /tmp/task13-wip.patch, outside the repository."""
    text = _execute_file("checkpoints")
    rule = next(
        line for line in text.splitlines() if line.startswith("A review the user asks")
    )
    for part in (
        "checkpoint after the task in progress",
        "`complete` line is written",
        "never as a patch in `/tmp`, a stash",
        "`git switch -c <branch>-wip`",
        "`chore: Save Task <N> work in progress`",
        "`Task <N>: paused — <branch>-wip`",
        "`git cherry-pick --no-commit <branch>-wip`",
    ):
        assert part in rule, part


def test_R8_9_a_resumed_run_skips_a_finished_checkpoint():
    text = _skill("execute")
    checkpoints = _execute_file("checkpoints")
    for line in (
        "`Checkpoint after Task <N>: review — <finding ids, or none>"
        " — recorded | not recorded`",
        "`Checkpoint after Task <N>: fixed <id> — <test>`",
        "`Checkpoint review after Task <N>: complete — findings: <ids or none>"
        " — fix commits: <shas or none>"
        " — open: <id → Ruling or Q<n>, or none>`",
    ):
        assert line in checkpoints, line
    check = text.split("## 1. ")[1].split("\n## ")[0]
    assert "never run again" in check and "no `fixed` line" in check
    assert "whose `review` line names findings" in check
    assert (
        "says `not recorded`, whatever findings it names,"
        " goes on from `checkpoints.md`'s step 2" in check
    )
    assert "counting toward its three reruns, so with four" in check
    assert "says `none — recorded` writes its `complete` line" in check
    assert "says `none` or `not recorded` writes its `complete` line" not in check


def test_R8_9_no_doc_says_the_review_runs_once():
    forbidden = (
        "runs you once",
        "review runs once",
        "reviewer runs once",
        "agent runs once",
        "principles review once",
        "principles review, once",
        "reviews once before main",
        "only at the merge gate",
        "runs only before work reaches main",
        "only at merge",
    )
    docs = [PLUGIN_ROOT / "README.md", PLUGIN_ROOT / "docs" / "specification.md"]
    for folder in ("project-files", "skills", "src"):
        for pattern in ("*.md", "*.py"):
            docs += sorted((PLUGIN_ROOT / folder).rglob(pattern))
    hits = [
        f"{doc.relative_to(PLUGIN_ROOT)}: {phrase}"
        for doc in docs
        for phrase in forbidden
        if phrase in " ".join(doc.read_text().split())
    ]
    assert hits == []


def _autopilot_mode() -> str:
    """execute's Autopilot mode, kept beside SKILL.md to hold its size."""
    return (SKILLS / "execute" / "autopilot.md").read_text()


def _report() -> str:
    return _autopilot_mode().split("## The report")[1]


def test_R8_7_autopilot_mode_never_stops_and_queues_questions():
    text = _skill("execute")
    mode = _autopilot_mode()
    for part in (
        "one task at a time",
        "`review-change`",
        "weakened, skipped or edited to pass",
        "five fix rounds",
        "writes no code",
        "never performed or asked about",
        "risk path",
        "`Review: not recorded`",
        "leaves the ledger",
    ):
        assert part in mode, part
    question = (
        "`Q<n>: Task <N>: <kind>: <question> — provisional: <what was built>"
        " — affects: <tasks and commits>`"
    )
    for part in (question, "`Task <N>: blocked — <why>`"):
        assert part in mode, part
    for part in ("**Native.**", "**Subagents.**", "`autopilot.md`"):
        assert part in text, part
    finish = text.split("## 6. ")[1]
    assert "Autopilot" in finish and "report `autopilot.md` describes" in finish
    assert "`Worktree: <path>`" in _report() and "`Branch: <branch>`" in _report()
    assert "`git switch -c`" not in mode
    assert "in the worktree the brief names" in mode
    assert "the launcher runs section 5" not in mode


def test_R8_7_autopilot_converts_a_foreign_plan():
    text = _skill("execute")
    mode = _autopilot_mode()
    for part in (
        "approved in place",
        "`source.md`",
        "docs/alpha/<features|bug-fixes|refactorings|perf>/<YYYY-MM-DD>-<slug>/",
        "empty or unreadable",
        "Ruling",
        "Q<n>",
        "`<slug>` the name of the worktree you run in",
    ):
        assert part in mode, part
    assert "`converted from <source> by autopilot on <date>`" in text
    assert "`approved by the user on <date>, built by autopilot`" in mode
    check = text.split("## 1. ")[1].split("\n## ")[0]
    assert "converted from" in check and "Autopilot" in check
    assert "Convert first" in check and "approved in place" not in check


def _launcher_section(n: int) -> str:
    return _skill("autopilot").split(f"## {n}. ")[1].split("\n## ")[0]


def test_R8_7_autopilot_launches_one_background_orchestrator():
    text = _skill("autopilot")
    assert "section 1 of `${CLAUDE_PLUGIN_ROOT}/skills/do/SKILL.md`" in text
    check = _launcher_section(1)
    live = "status <root> --run <slug>"
    for part in (live, "git worktree list", "built by autopilot", "auto mode"):
        assert part in check, part
    assert check.index(live) < check.index("Whatever matched")
    bare = next(s for s in _steps(check) if s.startswith("Nothing:"))
    assert "git worktree list" in bare
    assert check.index(live) < check.index("git worktree add")
    for state in ("`live`", "`stopped`", "`interrupted`", "since when"):
        assert state in check, state
    assert "-mmin" not in check
    assert not [s for s in _steps(check) if "built by autopilot" in s]
    launch = _launcher_section(2)
    for part in (
        "exactly one background",
        "`alpha:orchestrator`",
        "`Orchestrator: <name>`",
        "`${CLAUDE_PLUGIN_ROOT}/skills/execute/SKILL.md`",
        "`autopilot.md`, `subagents.md` and `checkpoints.md` beside it",
        "Autopilot mode",
        "can't ask the user",
        "completion",
        "`EnterWorktree` and its path",
        "`ExitWorktree` and `keep`",
        "no `isolation`",
        "in the worktree `.claude/worktrees/<name>` on branch `<branch>`",
        "absolute path",
    ):
        assert part in launch, part
    for gone in ("git switch -c", "old ledger", "<base>"):
        assert gone not in launch, gone
    place = check.split("Whatever matched")[1]
    for part in (
        "`git worktree add .claude/worktrees/<name> <branch>`",
        "`git worktree add .claude/worktrees/<name> -b <type>/<name>`",
        "already names a worktree on it",
        "ask the user",
        "name them and stop",
    ):
        assert part in place, part


def test_R8_7_the_launcher_meets_the_run_needs_before_dispatch():
    """The orchestrator can't ask, so what the run needs from the user is
    met in the launcher's session, inside the run's worktree, before the
    dispatch; a permission rule goes to the checkout the session started in."""
    check = _launcher_section(1)
    meet = check.index("`${CLAUDE_PLUGIN_ROOT}/skills/execute/run-needs.md`")
    assert check.index("`git worktree add .claude/worktrees/<name> <branch>`") < meet
    assert meet < check.index("Unless this session runs in auto mode")
    paragraph = check[meet:].split("\n\n")[0]
    for part in (
        "from inside the run's worktree",
        "`EnterWorktree` and its path",
        "`ExitWorktree` and `keep`",
        "the started checkout",
        "dispatches nothing",
        "after its conversion",
    ):
        assert part in paragraph, part
    # A stop leaves the worktree first, or the next launch notes it as the
    # started checkout.
    stop = paragraph.split("A stop there")[1]
    assert stop.index("`ExitWorktree` and `keep`") < stop.index("end the turn")
    # Once step 6 has made the ledger, a stop marks it interrupted, so a
    # relaunch meets the needs again instead of refusing a live run that
    # has no orchestrator, or dispatching one that skips them.
    marked = stop.index("`Run: interrupted — run needs`")
    assert marked < stop.index("`ExitWorktree` and `keep`")
    assert "when the ledger exists" in stop
    # The commits that met the needs aren't Task 1 half done.
    brief = next(
        line
        for line in _launcher_section(2).splitlines()
        if line.startswith("> You are the orchestrator")
    )
    for part in (
        "<the commits section 1 made meeting them, or none>",
        "no task's work",
    ):
        assert part in brief, part
    started = check.index("note `git rev-parse --show-toplevel`, the started checkout")
    assert started < check.index("`git switch <default branch>`")
    assert started < check.index("status <root> --run <slug>")


def test_R8_7_a_converted_plan_with_needs_hands_back_first():
    """A converted plan's run needs can only be met in the user's session,
    so the orchestrator hands back before building, and the launcher meets
    them before the silent resume sends it back to work."""
    convert = next(
        line for line in _autopilot_mode().splitlines() if line.startswith("- Convert")
    )
    for part in (
        "`## Run needs`",
        "`## Run needs` section written by the plan skill's rules",
        "isn't `None.`",
        "right after the conversion commit",
        "`Run: interrupted — run needs`",
        "`Interrupted: run needs`",
        "with those lines",
    ):
        assert part in convert, part
    assert convert.index("`## Run needs`") < convert.index("`Interrupted: run needs`")
    resume = next(
        s for s in _steps(_launcher_section(3)) if s.startswith("Interrupted")
    )
    for part in ("`run needs`", "`run-needs.md`", "from inside the run's worktree"):
        assert part in resume, part
        assert resume.index(part) < resume.index("`SendMessage`"), part
    # After compaction section 1's note may be gone, so the step notes again.
    noted = resume.index("note `git rev-parse --show-toplevel` first")
    assert noted < resume.index("`run-needs.md`")
    stop = resume.split("a stop there resumes nothing")[1]
    assert stop.index("`ExitWorktree` and `keep`") < stop.index("`SendMessage`")
    # The launcher's answer and pin commits aren't Task 1 half done.
    for part in ("the commits you made meeting them", "no task's work"):
        assert part in resume, part
        assert resume.index("`SendMessage`") < resume.index(part), part


def test_R8_7_a_denied_action_is_final_for_every_agent():
    """An implementer's denied edit came back as the orchestrator's
    "ruling" allowing it, denied again: the same outcome another way."""
    rules = _skill("do").split("## 3. ")[1].split("\n## ")[0]
    assert rules.index("**Two failures, one premise.**") < rules.index("**Denials.**")
    denials = rules.split("**Denials.**")[1].split("\n\n")[0]
    for part in (
        "never try it another way",
        "another tool",
        "a script",
        "an environment variable",
        "another path",
        "another agent",
        "asking someone else",
        "ruling, ledger line or brief",
        "only the user does, in their session",
        "Recently blocked",
        "`/permissions`",
        "a settings rule",
        "A retry counts",
        "3 denials in a row or 20 in total",
        "what was denied",
        "the reason given",
        "needs no permission",
        "keeps every check",
        "Ruling",
        "stop that work",
        "ask the user in your own session",
        "whoever dispatched",
    ):
        assert part in denials, part


def test_R8_7_a_denial_is_recorded_and_never_granted():
    """No line an agent can write carries the user's yes, so a denial
    reaches the user, who grants a narrow rule or picks the alternative."""
    mode = _autopilot_mode()
    stops = mode.index("four stops are never performed")
    denial = next(line for line in mode.splitlines() if "a subagent reports" in line)
    assert stops < mode.index(denial)
    for part in (
        "`Task <N>: denied — <tool and target> — <reason given>`",
        "or one of your own",
        "`<N>` the task or step in progress",
        "`decision`",
        "its `alternatives:` naming the narrow rule",
        "needs no permission",
        "`Task <N>: blocked — <action> needs the user's session`",
        "consumes its Interfaces",
        "never sends a subagent a grant",
    ):
        assert part in denial, part
    assert denial.index("denied —") < denial.index("blocked —")
    ask = next(s for s in _steps(_launcher_section(3)) if s.startswith("Ask every"))
    for part in (
        "A blocked line, or a `Q<n>` decision, that follows its task's `denied` line",
        "is asked instead as a `decision`",
        "when the user picks the rule",
        "before any rework",
        "noted first, then from inside the run's worktree",
        "`denied`",
        "narrow rule",
        "added as `run-needs.md` adds one",
        "the alternative",
        "continue the same orchestrator",
        "denied again",
        "a fresh one in the same worktree",
        "section 4 step 2",
    ):
        assert part in ask, part
    assert ask.index("continue the same orchestrator") < ask.index("denied again")


def test_R8_11_the_heartbeat_tells_a_live_run_from_a_dead_one():
    """A 40-minute task left the ledger untouched while the run worked, and a
    run that died in a laptop's sleep looked the same: the heartbeat, the
    commits and the edits tell them apart."""
    launch = _launcher_section(2)
    assert "`orchestrator: <agent id>`" in launch
    assert "`<worktree>/.claude/alpha/notes/heartbeat`" in launch
    assert "status <root> --run`" in launch and "by hand" in launch
    beat = next(line for line in _autopilot_mode().splitlines() if "heartbeat" in line)
    for part in (
        "`touch .claude/alpha/notes/heartbeat`",
        "dispatch and completion",
        "ledger line",
        "every brief",
        "Never rewrite it",
        "every Bash call",
        "`Running:`",
        "backstop",
    ):
        assert part in beat, part
    assert "heartbeat" in _launcher_section(4)


def test_R8_8_autopilot_asks_only_at_the_end():
    questions = _launcher_section(3)
    for part in (
        "ledger",
        "one round",
        "`AskUserQuestion`",
        "four",
        "provisional",
        "recommended",
        "blocked",
        "fix check",
        "`Review: not recorded`",
        "a session started in the worktree runs the principles-reviewer",
    ):
        assert part in questions, part
    assert "an open question or a `blocked` line" in _launcher_section(1)


def test_R8_8_answers_drive_a_rework_run():
    rework = _launcher_section(4)
    for part in (
        "`Q<n>: answered — <answer> — kept | rework`",
        "`decision` skill",
        "again",
        "delete",
        "ledger",
        "never pushes, opens a pull request or merges",
        "`SendMessage`",
        "in the same worktree",
    ):
        assert part in rework, part
    for gone in ("<slug>-<n>", "cleanupPeriodDays", "old ledger"):
        assert gone not in rework, gone
    mode = _autopilot_mode()
    assert "`## Rework <n>`" in mode and "`Task R<m>: complete" in mode
    reply = _skill("autopilot").strip().splitlines()[-1]
    assert reply.startswith("**Reply:**") and "question" in reply


def test_R8_8_an_answer_carries_the_users_authority_into_the_rework():
    """An orchestrator refused the CLAUDE.md edit the user's picked option
    named, and hand-edited files alpha writes instead of updating them."""
    answer = next(s for s in _steps(_launcher_section(4)) if s.startswith("Write"))
    for part in ("label and description", "word for word", "exactly the edits"):
        assert part in answer, part
    mode = _autopilot_mode()
    authority = next(
        line for line in mode.splitlines() if "authorizes exactly the edits" in line
    )
    for part in ("CLAUDE.md", "`Q12: answered — ", "no other change"):
        assert part in authority, part
    # The ledger is writable by every agent in the run, so a line in it can't
    # carry the user's yes for a permission change.
    assert "settings, principle" not in authority and "never refuse" not in authority
    for part in ("`.claude/settings.json`", "needs the user's session", "blocked"):
        assert part in authority, part
    blocked = next(s for s in _steps(_launcher_section(3)) if s.startswith("Ask every"))
    assert "needs the user's session" in blocked and "this session" in blocked
    step = next(s for s in _steps(_skill("execute")) if s.startswith("Update the docs"))
    for part in (
        "`git ls-tree -r --name-only refs/alpha/rendered`",
        "answers write . --json",
        "update .`",
        'commit . --body "<why>"`',
        "Never edit that text by hand",
        "`update --dry-run`",
    ):
        assert part in step, part


def test_R8_8_spec_deviations_come_first_and_their_approval_is_written_back():
    """Rulings loosened an approved spec and were built on; the user saw them
    only in the last round, and 16 Decisions rows still waited for a yes."""
    mode = _autopilot_mode()
    for part in (
        "`deviation`",
        "`decision`",
        "`— alternatives: <each one>`",
        "`confirmation`",
        '`— spec before: "<its text>" — after: "<the text as built>"`',
        "`Q3: Task 6: deviation: ",
        "`approved by the user on <date>`",
        "feature spec and product spec alike",
        "one `docs` commit",
    ):
        assert part in mode, part
    assert "`Awaiting yes:`" in _report() and "`Awaiting yes: none`" in _report()
    ask = next(s for s in _steps(_launcher_section(3)) if s.startswith("Ask every"))
    assert ask.index("each `deviation`") < ask.index("each `decision`")
    assert "before and after" in ask
    rework = _launcher_section(4)
    assert "any answered `deviation`" in rework and "approvals" in rework
    assert "`Awaiting yes:`" in _skill("autopilot").strip().splitlines()[-1]


def test_R8_8_confirmations_are_one_multi_select_and_decisions_one_by_one():
    """15 questions in 4 dialogs, 13 of them confirming the provisional
    choice: asking each confirmation alone costs more than it decides."""
    ask = next(s for s in _steps(_launcher_section(3)) if s.startswith("Ask every"))
    for part in (
        "each `decision` and `principle`, one per dialog",
        "or the override a `principle` asks for, the others",
        "every `confirmation` together, as multi-select questions of up to four",
        "unticked one is `kept`",
        "asked again on its own as a `decision`",
        "The user's own limit on questions per dialog",
        "15 open lines",
    ):
        assert part in ask, part
    assert ask.index("each `deviation`") < ask.index("every `confirmation`")


def test_R8_7_the_brief_matches_the_harness():
    """The brief asked for a foreground the harness doesn't give: a subagent
    always runs in the background, and a command past its timeout moves
    there too, so agents took an interim notification for a report and
    started a moved command a second time."""
    brief = next(
        line
        for line in _launcher_section(2).splitlines()
        if line.startswith("> You are the orchestrator")
    )
    for text in (brief, _subagents(), _autopilot_mode()):
        assert "background agents" not in text
        assert "in the foreground" not in text
        for part in (
            "in the background",
            "a notification",
            "before you go on",
            "hasn't reported yet",
            "its own background work",
            "interim",
            "moved to the background",
            "never started again",
            "600000",
        ):
            assert part in text, (part, text[:40])
    # The orchestrator's own commands; its subagents get the run rules.
    for text in (brief, _autopilot_mode()):
        assert "never set `run_in_background` or use `Monitor` yourself" in text
    # The brief told the orchestrator to repeat those rules to every
    # subagent, against `subagents.md`, which repeats them only when the
    # hooks give none.
    assert "Give every subagent the same rules" not in brief
    assert "Brief every subagent as `subagents.md` says." in brief
    # A hand-back demand while a subagent or a moved command still runs
    # ends only the orchestrator's turn.
    for part in (
        "or a command the harness moved to the background, still runs",
        "end the turn",
        "`Run: interrupted`",
    ):
        assert part in brief, part


def test_R8_8_an_interim_notification_is_no_hand_back():
    """The launcher read an orchestrator's interim notification as its
    hand-back, and a resume asked a live run to restart its commands."""
    questions = _launcher_section(3)
    interim = next(p for p in questions.split("\n\n") if "`Folder:`" in p)
    for part in (
        "Of the orchestrator's notifications, only its report starts this section",
        "`Interrupted:`",
        '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --run`',
        "ends the turn",
        "only on the report",
    ):
        assert part in interim, part
    assert questions.index("`Folder:`") < questions.index("Read the ledger")
    resume = next(s for s in _steps(questions) if s.startswith("Interrupted"))
    assert "every command in the foreground" not in resume
    for part in ("`still running`", "changing nothing"):
        assert part in resume, part
    live = resume.split("On `still running`")[1].split(". ")[0]
    for part in ("the run is still working", "end the turn"):
        assert part in live, part
    dead = next(
        line for line in _launcher_section(1).splitlines() if "`stopped`" in line
    )
    for part in ("Bash call", "moved to the background", "healthy run"):
        assert part in dead, part
    # The harness may ask the orchestrator to hand back while its subagent
    # works: only its turn ends, and the subagent's notification wakes it.
    end = next(
        line
        for line in _autopilot_mode().splitlines()
        if line.startswith("- When the run is made to end")
    )
    for part in (
        "or a command the harness moved to the background, still runs",
        "end the turn",
        "no `Run:` line",
        "ended without its report (a failed notification, not an interim one)",
    ):
        assert part in end, part
    assert "stopped early" not in end


def _execute_section(n: int) -> str:
    return _skill("execute").split(f"## {n}. ")[1].split("\n## ")[0]


def test_R8_7_a_ruling_that_touches_the_spec_is_a_question():
    """Rulings whose cost was a spec change reached the user only in the
    build log: the ledger said a ruling where only a question would ask."""
    rulings = _execute_section(2)
    for part in (
        "Every `product` and `principle` ruling, in every mode",
        "`deviation`",
        "`confirmation`",
        "in its why",
        "`Q<n>: Task <N>: <kind>: <question> — provisional: <what was built>"
        " — affects: <tasks and commits>`",
    ):
        assert part in rulings, part
    assert "the form `autopilot.md` gives" not in rulings
    docs = _execute_section(4)
    assert "give each ruling that `Rulings for the user:` lists its `Q<n>` line" in docs
    assert docs.index("`Rulings for the user:`") < docs.index("Bring the spec")
    stops = next(
        line for line in _autopilot_mode().splitlines() if "four stops" in line
    )
    assert "Every `product` and `principle` ruling (`SKILL.md` section 2)" in stops


def test_R8_5_mechanical_follow_ons_are_not_rulings():
    """A sibling list that grew with a new variant cost a ruling each time,
    burying the rulings that mattered."""
    step = next(s for s in _steps(_execute_section(3)) if s.startswith("Complete it"))
    for part in ("`also: <paths>`", "not as a Ruling", "mechanical follow-on"):
        assert part in step, part


def test_R8_5_the_ledger_has_forms_for_amendments_and_orchestrator_fixes():
    """A changed question and the orchestrator's own commits had no ledger
    form, so they were written as rulings of a paragraph each."""
    rulings = _execute_section(2)
    for part in (
        "`Q<n> amended: <the question as it now stands>`",
        "`Task <N>: orchestrator fix <commit> — <why>`",
        "code still goes to an implementer",
        "one line",
        "one clause",
        "`none` when nothing is at stake",
    ):
        assert part in rulings, part
    log = next(
        s
        for s in _execute_section(6).split(". ")
        if "word for word and in ledger order" in s
    )
    for part in ("`amended`", "`orchestrator fix`"):
        assert part in log, part
    mode = _autopilot_mode()
    assert "`Task <N>: orchestrator fix <commit> — <why>`" in mode
    stops = next(line for line in mode.splitlines() if "four stops" in line)
    assert "`Q<n> amended: <the question as it now stands>`" in stops


_RECORD = '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" run record <root> <slug>`'


def test_R8_5_ledger_lines_go_through_run_record():
    """Lines written by hand carried no time, broke on a quote in a ruling
    and numbered nothing, and the orchestrator touched the heartbeat with
    each one."""
    check = _execute_section(1)
    for part in (
        _RECORD,
        "every later line",
        "quoted heredoc",
        "never by hand",
        "`Pre-flight: Task <M> consumes Task <N>'s <name>: match`",
        "`mismatch — <how>`",
        "`Pre-flight: no shared interfaces`",
    ):
        assert part in check, part
    assert check.index("`# Ledger: <plan path>`") < check.index(_RECORD)
    for name in ("checkpoints", "run-needs"):
        assert _RECORD in _execute_file(name), name
    answered = next(s for s in _steps(_launcher_section(4)) if s.startswith("Write"))
    for part in ("run record <worktree> <slug>`", "quoted heredoc", "sections 1 and 3"):
        assert part in answered, part
    beat = next(line for line in _autopilot_mode().splitlines() if "heartbeat" in line)
    assert "at each subagent dispatch and completion only" in beat
    assert "`run record` moves it with each ledger line" in beat
    assert "and with each ledger line" not in beat


def test_R8_5_rulings_carry_scope_and_cost_class():
    """Status listed the rulings whose cost words named the spec, which
    missed product rulings worded otherwise, and matched questions by quote,
    which failed when one question covered several rulings."""
    rulings = _execute_section(2)
    for part in (
        "`Task <N>: Ruling [<scope> <class>]: <what> — <why> — <cost if wrong>`",
        "`product`",
        "`principle`",
        "the build keeps the principle",
        "`build`",
        "`none`",
        "`low`",
        "`medium`",
        "`high`",
        "is followed in the same step by",
        "`— covers: Task <N> ruling <k>`",
        "last clause",
        "comma-separated",
    ):
        assert part in rulings, part
    ruling, question = re.findall(r"`((?:Task \d+: Ruling|Q\d+:) [^`]+)`", rulings)
    assert "[product " in ruling and check_line(ruling, "").startswith(
        "Task 3: Ruling 1 [product "
    )
    assert check_line(question, "") == question
    assert question.rsplit(" — ", 1)[1] == "covers: Task 3 ruling 1"
    stops = next(
        line for line in _autopilot_mode().splitlines() if "four stops" in line
    )
    covers = "`— covers: Task <N> ruling <k>`, comma-separated, last"
    assert covers in stops
    assert "`principle` for a `principle` ruling" in stops
    assert "each `product` or `principle` one followed by its `Q<n>` line" in (
        _execute_file("subagents")
    )
    for agent in ("implementer", "task-reviewer"):
        text = (PLUGIN_ROOT / "agents" / f"{agent}.md").read_text()
        assert "`<scope>` `product`, `principle` or `build`" in text, agent
    deviation = next(q for q in re.findall(r"`(Q\d+: [^`]+)`", stops) if "Q3" in q)
    assert check_line(deviation, "") == deviation
    assert deviation.rsplit(" — ", 1)[1].startswith("covers: ")
    checkpoint = _execute_file("checkpoints").split("**Checkpoints.**")[1]
    assert (
        "a checkpoint's Ruling is `Task <N>: Ruling [<scope> <class>]: …`, "
        "`<N>` the checkpoint's task" in checkpoint
    )
    for text in (rulings, _autopilot_mode()):
        assert "cost names a requirement ID" not in text
    log = next(
        s
        for s in _execute_section(6).split(". ")
        if "word for word and in ledger order" in s
    )
    assert "every `Task <N>: Ruling` line, numbered or not" in log
    report = _report()
    assert report.index("`high` first") < report.index("`medium`")
    assert report.index("`medium`") < report.index("`low`")
    example = report.split("```text")[1].split("```")[0]
    stored = re.compile(
        r"\d{4}-\d\d-\d\dT\d\d:\d\dZ Task \d+: Ruling \d+ "
        r"\[(?:product|build) (?:high|medium|low)\]: .+ — .+ — .+"
    )
    for line in example.strip().splitlines()[1:]:
        assert stored.fullmatch(line), line


def test_R8_5_deltas_are_recorded_and_applied():
    """A long run's spec and plan drift was rebuilt from memory at the end,
    and the old text stayed in code, tests and docs."""
    delta = '`Task <N>: Delta: <spec|plan> <anchor>: "<before>" -> "<after>"`'
    complete = next(
        s for s in _steps(_execute_section(3)) if s.startswith("Complete it")
    )
    for part in (
        "With it, record one " + delta,
        "requirement ID",
        "`Task <M> Interfaces`",
        "section heading",
    ):
        assert part in complete, part
    assert complete.index("`Task <N>: complete") < complete.index(delta)
    apply = _steps(_execute_section(4))[0]
    for part in (
        "`Delta`",
        "`<before>`",
        "the code, tests and docs",
        "stale reference",
        "through an implementer",
    ):
        assert part in apply, part
    log = next(
        s
        for s in _execute_section(6).split(". ")
        if "word for word and in ledger order" in s
    )
    assert "`Delta`" in log


_RUN_CLEAN = '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" run clean <root> <slug>`'


def _assert_cleans_up_with_run_clean(text: str) -> None:
    assert _RUN_CLEAN in text
    assert text.index("commit it") < text.index(_RUN_CLEAN)
    for part in ("exits 1", "already clean", "report what is left"):
        assert part in text, part
    assert "run it again" not in text


def test_R8_5_the_ledger_goes_with_run_clean():
    """The skills deleted the ledger by hand and left the heartbeat, the
    agent records and the check trees behind."""
    _assert_cleans_up_with_run_clean(_execute_section(6))


def test_R8_8_the_launcher_cleans_up_with_run_clean():
    """The skills deleted the ledger by hand and left the heartbeat, the
    agent records and the check trees behind."""
    end = next(s for s in _steps(_launcher_section(4)) if s.startswith("The loop"))
    _assert_cleans_up_with_run_clean(end)


def test_R8_8_an_interrupted_run_is_resumed_without_asking():
    mode = _autopilot_mode()
    assert "`Run: interrupted — <the step in progress>`" in mode
    assert "never a `blocked` line" in mode
    assert "`Run: resumed`" in mode
    assert "`Interrupted: <the step in progress>`" in _report()
    steps = _steps(_launcher_section(3))
    resume = next(s for s in steps if s.startswith("Interrupted:"))
    for part in (
        "`SendMessage`",
        "without asking",
        "relay",
        "again",
        "last `Run:` line is `Run: interrupted`",
        "three resumes in a row",
    ):
        assert part in resume, part
    for part in ("`Orchestrator:` line", "compacted", "half done", "Only when"):
        assert part in resume, part
    check = _launcher_section(1)
    assert "`Run: interrupted`" in check
    dead = next(line for line in check.splitlines() if "`stopped`" in line)
    assert "section 3 step 1" in dead and "without asking" in dead
    left = next(
        line
        for line in _skill("execute").splitlines()
        if line.startswith("- Before you resume")
    )
    for part in ("`git status`", "half done", "outside the repository", "Ruling"):
        assert part in left, part
    # Leftover work after a complete task may be a checkpoint's fix, which the
    # checkpoint rule above finishes before the next task starts.
    for part in ("first open step", "checkpoint", "`fixed`", "before Task 7"):
        assert part in left, part
    asks = next(i for i, s in enumerate(steps) if s.startswith("Ask every"))
    assert steps.index(resume) < asks


def test_R8_8_the_launcher_notifies_at_hand_back():
    """A run blocked 20 minutes in waited for a user away from the terminal,
    who learned of it only on coming back."""
    questions = _launcher_section(3)
    assert questions.index("`PushNotification`") < questions.index("\n1. Interrupted:")
    paragraph = next(p for p in questions.split("\n\n") if "`PushNotification`" in p)
    for part in (
        "an open question",
        "a blocked task",
        "a stuck step",
        "a finished run awaiting its round",
        "send one `PushNotification`",
        "when the session has the tool",
        "the run, tasks done of all, blocked and questions",
        "`autopilot-run-needs: 9 of 13 done, 1 blocked, 2 questions`",
        "before the dialogs",
        "an interrupted run you resume gets none",
    ):
        assert part in paragraph, part
    reply = _skill("autopilot").strip().splitlines()[-1]
    launch = reply.split("at launch")[1].split("at the end of a round")[0]
    for part in (
        "when the session has `PushNotification`, with a push to their phone",
        "Remote Control",
        "push turned on in `/config`",
    ):
        assert part in launch, part


def test_R8_7_launcher_never_cds_into_the_run():
    """A launcher ran `cd <worktree> && git log`, the session stayed there,
    and its Stop hook blocked the user's turns on the orchestrator's work in
    progress."""
    rule = next(p for p in _launcher_section(2).split("\n\n") if "`cd`" in p)
    for part in (
        '`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --run`',
        "`git -C <worktree>`",
        "never by `cd`-ing into it",
        "a `cd` stays in the session",
        "its hooks follow it",
    ):
        assert part in rule, part


def test_R8_8_launcher_resumes_after_a_usage_limit():
    """A run died on a weekly usage limit with nothing on its ledger, and
    waited, looking stuck, until the user came back to it."""
    resume = next(
        s for s in _steps(_launcher_section(3)) if s.startswith("Interrupted")
    )
    for part in (
        "`Run: interrupted — usage limit, resets <time>`",
        "failed notification",
        "resume at once when that time has passed",
        "only after the reset",
        "one-shot `CronCreate`",
        "`/alpha:autopilot <folder>`",
        "fires only while this session is open",
        "run `/alpha:autopilot` after the reset",
        "`Run: interrupted — API error <error>: <the message it gives>`",
        "no `Run: interrupted` line after it",
    ):
        assert part in resume, part
    # The hook can miss the stop (no heartbeat ID yet, a write that failed),
    # so the launcher records it before it acts on it.
    fallback = resume.index("no `Run: interrupted` line after it")
    assert fallback < resume.index("one-shot `CronCreate`")
    assert resume.index("one-shot `CronCreate`") < resume.index("`SendMessage`")
    # Telling the user to run /alpha:autopilot, then taking the same branch
    # on the run they start, would never resume a stop with no reset time.
    later = resume.index(
        "A later `/alpha:autopilot`, the user's or the scheduled one, resumes"
        " as the rest of this step says, an `API error` line included"
    )
    assert resume.index("one-shot `CronCreate`") < later < resume.index("`SendMessage`")
    assert "whose time hasn't passed schedules again" in resume[later:]
    stuck = resume.split("three resumes in a row")[1]
    assert "Usage-limit, API-error and disk interruptions don't count" in stuck
    # A stop in the final review leaves no task open, so the State decides.
    dead = next(
        line for line in _launcher_section(1).splitlines() if "`stopped`" in line
    )
    assert "names a task, or its `State:` is `interrupted`" in dead


def test_R8_8_answered_blocks_resume_the_run():
    """`alpha status --run` stops counting a block at the next answer, since
    the resumed run writes a fresh one; an answered round that left the
    orchestrator idle made a blocked task look open and the loop look done."""
    steps = _steps(_launcher_section(4))
    write = next(s for s in steps if s.startswith("Write"))
    for part in (
        "`Q<n>: answered — <instruction> — rework`",
        "numbered after the ledger's last `Q<n>`",
    ):
        assert part in write, part
    resume = next(s for s in steps if s.startswith("Any `rework` line"))
    for part in (
        "while a task was blocked",
        "a fresh `blocked` line",
    ):
        assert part in resume, part
    assert resume.index("while a task was blocked") < resume.index("`SendMessage`")
    rerun = next(
        line
        for line in _autopilot_mode().splitlines()
        if line.startswith("- A rework run")
    )
    # A task is settled only once the rework is built, never in the first
    # docs commit.
    idle = rerun.split("With no `rework` line")[1].split("Otherwise")[0]
    assert "a fresh `Task <N>: blocked — <why>`" in idle
    built = rerun.split("Otherwise")[1]
    assert built.index("build them as above") < built.index("`Task <N>: complete`")
    assert built.index("`Task <N>: complete`") < built.index("section 5 once")
    check = next(
        line for line in _launcher_section(1).splitlines() if "go straight" in line
    )
    record = next(p for p in _launcher_section(3).split("\n\n") if "Read the" in p)
    end = next(s for s in steps if s.startswith("The loop ends"))
    for text in (check, record, end):
        for part in ("`Open questions:`", "`Blocked:`", "status"):
            assert part in text, (part, text[:40])
    assert "with no `Q<n>: answered` line" not in check


@pytest.mark.parametrize("name", FULL_TRACK)
def test_full_track_credits_superpowers_with_the_full_license(name: str):
    credit = re.search(r"<!--(.*?)-->", _skill(name), re.S)
    assert credit and "superpowers" in credit.group(1)
    assert "Copyright (c) 2025 Jesse Vincent" in credit.group(1)
    assert 'THE SOFTWARE IS PROVIDED "AS IS"' in credit.group(1)


def test_principles_the_full_track_names_exist_in_the_kit():
    kit = tomllib.loads((PLUGIN_ROOT / "defaults" / "defaults.toml").read_text())
    ids = {p["id"] for p in kit["principles"]}
    for name in FULL_TRACK:
        named = set(re.findall(r"\(`([a-z]+(?:-[a-z]+)+)`\)", _skill(name)))
        assert named, f"{name}: name principles as (`id`)"
        assert named <= ids, (name, named - ids)


def test_R8_5_every_agent_is_named_for_its_role():
    names = _execute_file("subagents").split("**Agent names.**")[1].split("\n\n")[0]
    for part in (
        "`subagent_type`",
        "`description`",
        "`alpha:implementer`",
        "`Task <N>: <task name>`",
        "`alpha:task-reviewer`",
        "`Review Task <N>`",
        "`principles-reviewer`",
        "`Checkpoint review after Task <N>`",
        "`Checkpoint fix check after Task <N>`",
        "`Final review`",
        "`Final fix check`",
        "never `general-purpose`",
    ):
        assert part in names, part
    assert "`Fix Task <N>`" not in names
    pointer = _execute_section(3).split("**Subagents.**")[1].split("\n\n")[0]
    assert "**Agent names.**" in pointer and "Native" in pointer
    for skill in ("execute", "autopilot"):
        assert "general-purpose subagent" not in _skill(skill), skill
    for agent in ("orchestrator", "implementer", "task-reviewer"):
        text = (PLUGIN_ROOT / "agents" / f"{agent}.md").read_text()
        front = text.split("---")[1]
        assert f"\nname: {agent}\n" in front, agent
        assert "\nmodel: inherit\n" in front and "tools:" not in front, agent


def test_R8_13_every_agent_alpha_starts_is_named():
    """Research and builder-check agents showed as "general-purpose" in
    Claude Code's agent list, while the build's roles had names."""
    names = _skill("do").split("**Agent names.**")[1].split("\n\n")[0]
    for part in (
        "`subagent_type`",
        "`description`",
        "`alpha:researcher`",
        "`alpha:implementer`",
        "never `general-purpose`",
    ):
        assert part in names, part
    for agent in ("researcher", "spec-checker", "auditor"):
        text = (PLUGIN_ROOT / "agents" / f"{agent}.md").read_text()
        front = text.split("---")[1]
        assert f"\nname: {agent}\n" in front, agent
        assert "\nmodel: inherit\n" in front, agent
        assert "\ndisallowedTools: Edit, Write, NotebookEdit\n" in front, agent
        assert "\ntools:" not in front, agent
    implementer = (PLUGIN_ROOT / "agents" / "implementer.md").read_text()
    assert "slice" in implementer.split("---")[1]
    brainstorm = _steps(_skill("brainstorm"))
    deep = next(s for s in brainstorm if s.startswith("Deep research."))
    assert "`alpha:researcher`" in deep
    check = next(s for s in brainstorm if s.startswith("Builder check."))
    assert "`alpha:spec-checker`" in check
    investigation = (SKILLS / "do" / "playbooks" / "investigation.md").read_text()
    assert "`alpha:researcher`" in investigation
    assert "`alpha:researcher`" in _skill("grilling")
    assert "`alpha:auditor`" in (SKILLS / "install" / "adopt.md").read_text()
    for path in sorted(SKILLS.rglob("*.md")):
        text = path.read_text().replace("never `general-purpose`", "")
        assert "general-purpose" not in text, path
