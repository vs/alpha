# Full-track run lessons: plan

Status: approved by the user on 2026-12-12 (in advance, by standing instruction), built by autopilot, in a worktree
Spec: specification.md · Research: research.md

Goal: fix the 13 items of one autopilot run where they start, so the next
run finds them at the spec, the plan or the task that causes them. Tasks 1
to 6 change code: `alpha plan check` (1), the commit skill (2), `alpha
status --run`'s ledger reading (3), the hooks' heartbeat and agent files
(4), the status's running agents, task age and scratch (5, reading Task 4's
files), and `alpha run clean` (6, using Task 5's scratch path). Tasks 7 to 9
change skill and agent text, each pinned by tests that read it: the
brainstorm and plan skills (7), execute's review and test-first rules with
the agents and `do`'s Worktrees rule (8), and the ledger forms and harness
wording across execute, `autopilot.md` and the autopilot skill (9, which
names the CLI lines Tasks 3, 5 and 6 add). Each task updates the rows of
`docs/specification.md` its paths move.

## Global constraints

- Every rule in a skill or agent file is pinned by a test that reads its
  text, in `tests/unit/test_full_track.py` unless the spec's Test column
  names another file.
- A change to `src/alpha/cli.py`, `bin/alpha` or `skills/*/SKILL.md` updates
  `docs/specification.md` in the same commit (CONTRIBUTING.md,
  Documentation); each task also updates the rows the spec's Docs section
  gives it, and each changed row's Test cell names the task's new tests.
- Commit subjects: conventional commits with a scope of `alpha`, `hooks`,
  `recipes`, `defaults` or `spec`; the description after the `type(scope):`
  prefix at most 50 characters, imperative, capitalized, no period; body
  lines wrapped at 72.
- The hooks keep parsing on Python 3.9: no syntax or stdlib name newer than
  3.9 in `project-files/hooks/`.
- The flag regexes, verbatim: `\b[FR]\d+(\.\d+)?\b`, `\bspec(ification)?\b`,
  `\bowner\b`, `\bthe user\b`, case ignored, matched against a ruling's
  cost only.
- Status lines, verbatim: `Rulings for the user: <n>`, `Running: <type> for
  <age>`, `Running: none`, `Scratch: <path>`, `Current: Task <N>: <name>,
  <age> since Task <M> completed`, `… since the plan was committed`.
- Ledger forms, verbatim: `Q<n> amended: <the question as it now stands>`,
  `Task <N>: orchestrator fix <commit> — <why>`, `also: <paths>` on a
  `complete` line, report prefixes `Task <N>, round <r>:`, `Checkpoint after
  Task <N>, round <r>:`, `Final, round <r>:`.
- The scratch folder: `<git dir>/alpha/tmp/`, and `<git dir>/alpha/tmp/<slug>/`
  in a full-track build, `<git dir>` from `git rev-parse --absolute-git-dir`
  (verified: spike on 2026-12-12, research.md item 10 and the spec's
  Decisions).
- Outside facts the hooks rely on: SubagentStart input holds `agent_id` and
  `agent_type`, and fires when a subagent is resumed; a subagent's
  PreToolUse input holds its own `cwd` (verified:
  <https://code.claude.com/docs/en/hooks>, "SubagentStart input" and the
  common input fields; research.md item 8). Tools: `git` 2.54.0 (verified:
  `command -v git` → `/usr/bin/git`, `git --version` → `git version
  2.54.0`); `git worktree add` in a git dir, `git worktree remove --force`
  and `git rev-parse --absolute-git-dir` (verified: the 2026-12-12 spike).

## Review Focus

1. A ruling with fewer than three ` — ` parts: never listed, no crash; one
   whose what holds ` — ` itself: listed, and cleared by a quote of any
   leading run of its parts. Tests: Task 3,
   `test_R8_11_a_ruling_without_a_cost_is_never_listed` and
   `test_R8_11_a_ruling_whose_what_holds_a_dash_is_cleared_by_its_quote`.
2. An `agent_id` with a path in it (`../x`): its file stays inside
   `.claude/alpha/notes/agents/`. Test: Task 4,
   `test_R8_11_an_agent_id_never_leaves_the_agents_folder`.
3. A `complete` line whose head commit git can't find (a rebase moved it):
   `Current:` prints with no age, and the status doesn't fail. Test: Task 5,
   `test_R8_11_an_unknown_head_gives_no_age`.
4. A check tree the user deleted by hand before `alpha run clean`: the
   clean still prunes it, removes the rest and exits 0. Test: Task 6,
   `test_R8_11_run_clean_survives_a_check_tree_deleted_by_hand`.
5. A plan whose Interfaces put `produces` before `consumes`: the consumes
   text isn't counted as produced. Test: Task 1,
   `test_R8_12_the_producing_part_ends_where_consumes_starts`.

## Checkpoints

- After Task 4: the first task with side effects at the edges (the hooks
  write the heartbeat and agent files), which Tasks 5 and 9 read and name.
- After Task 6: the CLI's new lines and `alpha run clean` are what the skill
  text of Tasks 7 to 9 names.

## Run needs

None.

## Task 1: Want a consumed name from its producer

`fix(alpha): Want consumed names from their producer`

- Files: change `src/alpha/plan_check.py`; change `skills/plan/SKILL.md`;
  change `docs/specification.md`; change `CLAUDE.md`; test
  `tests/unit/test_plan_check.py`.
- Interfaces: produces `alpha plan check`'s message `Task <N> consumes
  `<name>` from Task <M>, which doesn't produce it; name the task that
  produces it.`
- Steps:
  1. Write `test_R8_12_a_consumed_name_must_be_produced_by_the_named_task`:
     a plan whose Task 1 names `Foo` only in its Steps and whose Interfaces
     produce `Bar`, Task 2 produces `Foo`, Task 3 consumes `` `Foo` (Task 1)
     ``; `problems()` is `["Task 3 consumes `Foo` from Task 1, which
     doesn't produce it; name the task that produces it."]`, and with
     `(Task 2)` it is `[]`. Write
     `test_R8_12_the_producing_part_ends_where_consumes_starts`: Task 1
     produces `Foo`, Task 2's Interfaces read "produces `Bar`; consumes
     `Foo` (Task 1)", and Task 3 consumes `` `Foo` (Task 2) ``; `problems()`
     is the same message for Task 3 from Task 2. Write
     `test_R8_12_every_producing_clause_counts`: Task 2's Interfaces read
     "produces `A`; consumes `X` (Task 1); defines `B`", and Task 3 consumes
     `` `B` (Task 2) ``; `problems()` is `[]`. Change the three tests that
     assert "which doesn't mention it"
     (`test_R8_12_task_references_name_tasks_the_plan_has`,
     `test_R8_12_a_consumed_name_must_come_from_the_named_task`,
     `test_R8_12_a_qualified_name_matches_its_parts`, which also gets Task
     3's problem for `parse`) to "which doesn't produce it". Run `uv run
     pytest tests/unit/test_plan_check.py`.
     Expected: the new and changed tests fail on the old message and the
     looser match.
  2. Write `_produced(section: _Section) -> str` in `src/alpha/plan_check.py`:
     every `produces` or `defines` clause (`_PRODUCES`) of the Interfaces,
     each up to its following `consumes`, or, with no such word in the
     Interfaces, the section's text without the Interfaces' consumes clause;
     use it in `_interface_problems` in place of `text[i]`, and change the
     message. In `skills/plan/SKILL.md`, the self-review's **Paths and
     references** item's "one that doesn't name what it consumes" becomes
     "one that doesn't produce what it consumes".
  3. Update R8.12 in `docs/specification.md` ("a task whose section doesn't
     mention it" becomes "a task that doesn't produce it", the producing part
     as step 2 says, the new tests in its Test cell) and CLAUDE.md's dev
     command line for `bin/alpha plan check` ("consumed names come from
     earlier tasks that produce them"). Run `uv run pytest
     tests/unit/test_plan_check.py tests/integration/test_plan_check_cli.py`.
     Expected: all pass.
  4. Commit by the commit skill.

## Task 2: State the commit-msg hook's limits in the commit skill

`fix(alpha): State the commit hook's limits in /commit`

- Files: change `project-files/skills/commit/SKILL.md`; change
  `project-files/agents/committer.md`; change `docs/specification.md`; test
  `tests/integration/hooks/test_commit_msg.py`.
- Interfaces: produces nothing other tasks use.
- Steps:
  1. Write `test_R13_2_the_commit_skill_states_the_hooks_limits` over the
     skill and `project-files/agents/committer.md`, which carries the same
     rules: each text contains "<`commit_msg.MAX_DESC`> characters", "the
     description after the `type(scope):` prefix", "not the whole subject",
     "Wrap at <`commit_msg.MAX_BODY`> characters", and names the exceptions
     "a URL", "a trailer" and "a one-word list item" (`import commit_msg`:
     pytest's `pythonpath` holds `project-files/hooks`). Run `uv run pytest
     tests/integration/hooks/test_commit_msg.py -k skill_states`. Expected:
     fails, the skill says "Limit to 50 characters" for the subject.
  2. Rewrite the "Subject Line Rules" and "Body Rules" bullets of both
     files to say those limits. Name no co-author: the trailer exception
     reads "such as the attribution lines", since
     `tests/unit/test_ported_commit_tools.py` forbids a hard-coded one.
  3. Add to R13.2's acceptance check that the commit skill states the
     hook's limits, and the test to its Test cell. Run the test. Expected:
     passes.
  4. Commit by the commit skill.

## Task 3: List spec rulings and amended questions in the status

`feat(alpha): List spec rulings and amended questions`

- Files: change `src/alpha/run_status.py`; change `docs/specification.md`;
  test `tests/unit/test_run_status.py`.
- Interfaces: produces `Ledger.spec_rulings: list[str]`, the `Q<n>
  amended:` reading of `read_ledger`, and the `Rulings for the user: <n>`
  block of `describe`.
- Steps:
  1. Write `test_R8_11_rulings_that_touch_the_spec_are_listed_until_asked`
     with the spec's F9 ledger (the Task 3, 4 and 5 lines): `spec_rulings`
     is the Task 3 line only, and `describe` prints `Rulings for the user:
     1` then the line indented two spaces, after the open questions; with
     the `Q2: … "rest states are idle and done" …` line added after it,
     `spec_rulings == []` and no such line is printed. Write
     `test_R8_11_a_ruling_without_a_cost_is_never_listed`: `Task 6: Ruling:
     the spec — F2` (two parts) and `Task 7: Ruling: owner` (one part) are
     not listed. Write
     `test_R8_11_a_ruling_whose_what_holds_a_dash_is_cleared_by_its_quote`:
     a ruling whose what holds ` — ` is listed, and a later question quoting
     its whole what, or a leading run of its ` — ` parts, clears it. Write
     `test_R8_11_an_amended_question_replaces_its_text`
     with the spec's F16 ledger: `questions` holds `Q7: Task 5: decision:
     retry twice? — provisional: once` in Q7's place, and after `Q7:
     answered — … — kept`, nothing. Run `uv run pytest
     tests/unit/test_run_status.py`. Expected: the three fail (no
     `spec_rulings`, the old text kept).
  2. In `src/alpha/run_status.py`: `_RULING =
     re.compile(r"^(?:- )?Task (R?\d+): Ruling: (.*)$", re.M)`, `_AMENDED =
     re.compile(r"^(?:- )?Q(\d+) amended: (.*)$", re.M)`, a module-level
     `_SPEC_COST` built from the Global constraints' regexes, and
     `Ledger.spec_rulings` filled in `read_ledger` (the split on ` — `; a
     later `Q<n>:` or `Q<n> amended:` line clears a ruling by quoting its
     whole what or a leading run of its ` — ` parts, as the spec's Design
     says); `describe` prints the block.
  3. Update R8.11 (the rulings line and the amended question, the tests in
     its Test cell). Run `uv run pytest tests/unit/test_run_status.py
     tests/integration/test_status_run.py`. Expected: all pass.
  4. Commit by the commit skill.

## Task 4: Keep a run's heartbeat and agents from the hooks

`feat(hooks): Record a run's agents and heartbeat`

- Files: change `project-files/hooks/_common.py`; change
  `project-files/hooks/guard_bash.py`; change
  `project-files/hooks/subagent_start.py`; change
  `project-files/hooks/stop_checks.py`; change `docs/specification.md`;
  test `tests/integration/hooks/test_guard_bash.py`; test
  `tests/integration/hooks/test_session_context.py`.
- Interfaces: produces `_common.AGENTS_DIR = f"{NOTES_DIR}/agents"`,
  `_common.beat(root: Path) -> None`, `_common.agent_running(root: Path,
  agent: str, kind: str) -> None` and `_common.agent_done(root: Path, agent:
  str) -> None`, and the file `.claude/alpha/notes/agents/<safe id>` whose
  text is the agent type.
- Steps:
  1. Write `test_R8_11_a_bash_call_touches_the_heartbeat` in
     `test_guard_bash.py`: with `.claude/alpha/notes/heartbeat` holding
     `orchestrator: abc` and an mtime an hour old, running `guard_bash.py` on
     `ls` leaves its mtime within a few seconds of now and its text
     `orchestrator: abc`; with no heartbeat, none exists after. Write
     `test_R8_11_subagents_are_recorded_while_they_run` in
     `test_session_context.py`: with a ledger at
     `.claude/alpha/notes/2026-12-12-x/progress.md`, `subagent_start.py` on
     `agent_id: a1`, `agent_type: alpha:task-reviewer` writes
     `.claude/alpha/notes/agents/a1` holding `alpha:task-reviewer`; then
     `stop_checks.py` on `{"hook_event_name": "SubagentStop", "agent_id":
     "a1"}` with a clean tree removes it; with no ledger, or `agent_type:
     ""`, nothing is written. Write
     `test_R8_11_an_agent_id_never_leaves_the_agents_folder`: `agent_id:
     "../x"` writes one file inside `.claude/alpha/notes/agents/` and none
     outside it. Run `uv run pytest tests/integration/hooks/test_guard_bash.py
     tests/integration/hooks/test_session_context.py -k R8_11`. Expected: the
     tests fail (no touch, no file). Also write
     `test_R8_11_a_blocked_subagent_stays_recorded_until_it_gives_up` and
     `test_R8_11_an_agent_record_that_cant_be_written_fails_no_hook`.
  2. Write the four names in `_common.py` (the safe id from `_safe_id`,
     which `agent_files_path` now shares; `beat` sets the time with
     `os.utime`, and `beat`, `agent_running` and `agent_done` each ignore an
     `OSError`); call `beat(root)` in `guard_bash.py`'s `main` before its
     checks; call `agent_running` in `subagent_start.py` when
     `newest_ledger(root)` finds one and `agent_id` and `agent_type` are
     non-empty strings; call `agent_done` in `subagent_stop` where it exits
     without a block (the no-problems exit and the third block's message).
  3. Update R8.11 and R12.6, and the Hooks and checks section's command
     guard and session and subagent context lines, with the tests in the
     Test cells. Run `uv run pytest tests/integration/hooks`. Expected: all
     pass.
  4. Commit by the commit skill.

## Task 5: Show running agents, the task's age and the scratch folder

`feat(alpha): Show running agents and the task's age`

- Files: change `src/alpha/run_status.py`; change `docs/specification.md`;
  test `tests/unit/test_run_status.py`; test
  `tests/integration/test_status_run.py`.
- Interfaces: consumes the agents' files (Task 4's
  `.claude/alpha/notes/agents/<safe id>`); produces `scratch_dir(tree: Path,
  slug: str) -> Path | None`, `Run.running: list[tuple[str, float]]`,
  `Run.task_start: tuple[str, float] | None`, `Run.scratch: Path | None`,
  and the `Running:`, `Scratch:` (`<path>/`, or `unknown`) and age-bearing
  `Current:` lines.
- Steps:
  1. Write `test_R8_11_status_names_the_running_agents_and_the_tasks_age`
     (unit, on `describe`): a `Run` with `running=[("alpha:task-reviewer",
     NOW - 20 * 60)]` and `task_start=("Task 6 completed", NOW - 112 * 60)`
     whose current task is `Task 7: CLI` prints `Running:
     alpha:task-reviewer for 20 min` and `Current: Task 7: CLI, 1 h 52 min
     since Task 6 completed`; with `running=[]`, `Running: none`; with
     `scratch=Path("/g/alpha/tmp/s")`, `Scratch: /g/alpha/tmp/s/`, and with
     `scratch=None`, `Scratch: unknown`. Write
     `test_R8_11_an_unknown_head_gives_no_age` (integration, in
     `test_status_run.py`): a ledger whose last `complete` line names a head
     sha the repository doesn't have prints `Current: Task <N>: <name>` with
     no age and exits 0, also when only the last of two `complete` lines
     names an unknown head. Add to an existing integration test that
     `Scratch:` is `<git rev-parse --absolute-git-dir>/alpha/tmp/<slug>/`,
     and that an agent record in a quiet build leaves it `stopped`. Change
     the fixture `RUN` for the new fields, and have the fixture
     `build_in_a_worktree` commit a `.gitignore` of `.claude/alpha/notes/`,
     as alpha's projects have. Run `uv run pytest
     tests/unit/test_run_status.py tests/integration/test_status_run.py`.
     Expected: the new tests fail (no such lines).
  2. In `src/alpha/run_status.py`: `AGENTS = f"{NOTES}/agents"`;
     `scratch_dir` (`git rev-parse --absolute-git-dir` in `tree` through
     `git_output`, plus `alpha/tmp/<slug>`); `find_run` fills `running`
     (each file's text and mtime, newest first), `task_start` (the head of
     the last `complete` line's `<base>..<head>`, else the last commit that
     changed the plan, each with `git log -1 --format=%ct`), and `scratch`;
     `describe` prints the lines. Rewrite the comment above `STOPPED_AFTER`
     as the spec's Design says.
  3. Update R8.11 (the three lines, the tests). Run the same command.
     Expected: all pass.
  4. Commit by the commit skill.

## Task 6: Add alpha run clean

`feat(alpha): Add run clean for a build's notes`

- Files: change `src/alpha/run_status.py`; change `src/alpha/cli.py`;
  change `docs/specification.md`; change `CLAUDE.md`; test
  `tests/integration/test_status_run.py`.
- Interfaces: consumes `scratch_dir` (Task 5); produces `clean_run(target:
  Path, slug: str) -> tuple[list[Path], list[str]]` (what it removed, what
  it couldn't) and the command `alpha run clean <folder> <slug>`.
- Steps:
  1. Write `test_R8_11_run_clean_removes_the_builds_notes_and_scratch` (in
     `test_status_run.py`, running `bin/alpha` as its other tests do) with
     the spec's F14 setup: a linked worktree holding the ledger, the
     heartbeat, `agents/a1`, `resume-main.md`, a check tree added under
     `<git dir>/alpha/tmp/<slug>/` and another under `<git dir>/alpha/tmp/`
     outside it; after `alpha run clean <worktree> <slug>`, exit 0, each
     removed path printed one per line, `git worktree list --porcelain`
     names the outside tree and not the inside one, and the resume note
     stays. Write `test_R8_11_run_clean_survives_a_check_tree_deleted_by_hand`:
     the inside tree's folder deleted before the clean; exit 0 and `git
     worktree list` doesn't name it. Add to it that with no such ledger the
     command prints the `RunError` message and exits 1. Write
     `test_R8_11_run_clean_cleans_only_the_run_it_names`,
     `test_R8_11_run_clean_names_what_it_cant_remove` and
     `test_R8_11_run_clean_keeps_the_scratch_of_a_check_tree_it_cant_remove`
     with the spec's F14 cases. Run `uv run pytest
     tests/integration/test_status_run.py -k run_clean`. Expected: fails,
     `run` isn't a command.
  2. Write `clean_run` in `src/alpha/run_status.py` as the spec's Design
     says: `_one_ledger` picks the ledger from the `_ledgers` that
     `find_run` also reads (an exact folder name wins, several `-<slug>`
     matches are a `RunError` naming them); `git worktree remove --force
     --force` per tree under the scratch; then the scratch, the agents
     folder and the heartbeat (those two only with the worktree's last
     ledger) and the ledger's folder through `_remove` (`shutil.rmtree` or
     `unlink`), skipping what isn't there, the ledger's folder kept while
     anything failed; then `git worktree prune`. Add the `run` parser with
     its `clean` subcommand in `src/alpha/cli.py`, printing each removed
     path, each problem on stderr, and exiting 1 when there is one.
  3. Add `run clean` to the CLI section's helpers and R8.11's acceptance
     check in `docs/specification.md`, and a dev-command line for `bin/alpha
     run clean <folder> <slug>` beside `bin/alpha status` in CLAUDE.md (the
     project's own text: alpha's render of CLAUDE.md doesn't hold the dev
     commands, `git show refs/alpha/rendered:CLAUDE.md`), and bring its
     `status --run` line up to Tasks 3 and 5's lines. Run `uv run pytest
     tests/integration/test_status_run.py tests/end-to-end/test_cli.py`.
     Expected: all pass, the startup budget included.
  4. Commit by the commit skill.

## Task 7: Catch spec and plan slips before the build

`feat(alpha): Catch spec and plan slips before the build`

- Files: change `skills/brainstorm/SKILL.md`; change `skills/plan/SKILL.md`;
  change `agents/spec-checker.md`; change `docs/specification.md`; test
  `tests/unit/test_full_track.py`.
- Interfaces: produces nothing other tasks use.
- Steps:
  1. Write, each asserting the phrases in quotes:
     `test_R8_3_the_builder_check_runs_each_check_through_the_design` (step
     8's brief: "run each acceptance check through the Design's rules",
     "an empty input", "a loop", "unreachable code", "a cap reached"; step
     7: "never a line number");
     `test_R8_4_the_plan_traces_each_requirements_test` (self-review item
     starting "**Spec trace.**", "Test column", "level", "changes the spec's
     row");
     `test_R8_4_a_risky_algorithm_gets_a_spike_step` (step 3: "a cap", "by
     construction", "a walk whose cost grows", "worst input", "time limit",
     "Ruling"; self-review item "**Risky algorithms.**");
     `test_R8_4_the_task_that_builds_a_behavior_pins_it` (step 3: "slow
     test", "the task that builds the behavior", "never a later one", "time
     limit", "instead of hanging");
     `test_R8_4_the_self_review_catches_widths_estimates_and_hand_made_files`
     (Consistency: "width"; Step scan: "estimate"; item "**Generated
     files.**", "generator", "`generate`", "by hand");
     `test_R8_4_a_new_variant_names_every_list_it_grows` (step 1: "enum
     variant", "exhaustive match", "snapshot", "names each file").
     Run `uv run pytest tests/unit/test_full_track.py -k "R8_3 or R8_4"`.
     Expected: the six new tests fail on the missing text.
  2. Write the text into the two skills where the spec's Design (Text)
     says; keep each sentence in the skills' plain style.
     `agents/spec-checker.md`, the checker's system prompt, says to report
     each failing check as the brief does. The plan skill's section 4 shows each spec row the plan
     changed at the approval and commits `specification.md` with `plan.md`.
  3. Update R8.3 and R8.4 (acceptance checks and Test cells) and the
     brainstorm and plan bullets of the Design's "update, do and the full
     track". Run `uv run pytest tests/unit/test_full_track.py`. Expected:
     all pass.
  4. Commit by the commit skill.

## Task 8: Check test-first and review depth in the build

`feat(alpha): Check test-first and mutate in task reviews`

- Files: change `skills/execute/SKILL.md`; change `skills/do/SKILL.md`;
  change `agents/implementer.md`; change `agents/task-reviewer.md`; change
  `docs/specification.md`; test `tests/unit/test_full_track.py`.
- Interfaces: consumes the `Scratch:` line (Task 5's `scratch_dir`) by
  name in the text.
- Steps:
  1. Write: `test_R8_5_the_reviewer_mutates_each_new_rule` (brief and
     agent: "key branch", "each rule the task adds", "a flipped condition",
     "undo", "finding"); `test_R8_5_test_first_is_shown_and_checked`
     (Subagents and implementer agent: "failing run", "expects it to fail";
     brief and reviewer agent: "on BASE's code", "the fixtures and helpers
     it reads, taken from HEAD", "not on a missing fixture",
     "`#[cfg(test)]`", "slow", "never a ruling");
     `test_R8_5_every_report_names_its_round` (Subagents and both agents:
     "`Task <N>, round <r>:`", "`Checkpoint after Task <N>, round <r>:`",
     "`Final, round <r>:`", "newest round"; and the implementer agent
     scoping it to a full-track build); `test_R8_5_reviewers_never_stash`
     (brief and reviewer agent: "never `git stash`", "every worktree",
     "`git checkout -- <path>`"); `test_R8_5_diff_coverage_runs_from_mise`
     (Subagents: "`mise run coverage:diff`", "never a coverage run of their
     own"); and change `test_R8_5_checks_never_share_a_build_folder`: `do`'s
     Worktrees and the brief and reviewer agent name
     "`<git dir>/alpha/tmp/`", "`git rev-parse --absolute-git-dir`",
     "`mktemp -d \"<scratch>/check-XXXXXX\"`" and "`Scratch:`" in place of
     "temporary folder" and bare "`mktemp -d`", and execute says the full
     slow and release suites run "in the build's checkout", "never in a
     reviewer's check tree". Run `uv run pytest
     tests/unit/test_full_track.py -k R8_5`. Expected: the new and changed
     tests fail on the missing text.
  2. Write the text: execute's Subagents paragraph, `do`'s **Worktrees.**,
     and the two agent files, as the spec's F5, F6, F12, F13 and F15 say.
     The BASE run takes the test's file and the fixtures and helpers it
     reads from HEAD, and checks the test fails on the missing behavior;
     the reviewer agent changes no file outside `<scratch>`.
  3. Update R8.5 (its check tree's place replaces the "temporary folder"
     approved on 2026-12-11, approved again by this spec; the other rules;
     the tests) and the execute bullet of the Design. Run `uv run pytest
     tests/unit/test_full_track.py`. Expected: all pass.
  4. Commit by the commit skill.

## Task 9: Write the ledger forms and the harness as it is

`feat(alpha): Match the autopilot brief to the harness`

- Files: change `skills/execute/SKILL.md`; change
  `skills/execute/autopilot.md`; change `skills/autopilot/SKILL.md`;
  change `docs/specification.md`; test `tests/unit/test_full_track.py`.
- Interfaces: consumes `Rulings for the user:` (Task 3's `spec_rulings`),
  `Running:` (Task 5's `Run.running`) and `alpha run clean` (Task 6's
  `clean_run`) by name in the text.
- Steps:
  1. Write: `test_R8_7_a_ruling_that_touches_the_spec_is_a_question`
     (section 2: "cost names a requirement", "double quotes", "word for
     word", "in its why"; section 4: "`Rulings for the user:`");
     `test_R8_5_mechanical_follow_ons_are_not_rulings` (Native step 4:
     "`also: <paths>`", "not as a Ruling");
     `test_R8_5_the_ledger_has_forms_for_amendments_and_orchestrator_fixes`
     (the two forms verbatim, "one clause", "`none`", and section 6's build
     log list naming "`amended`" and "`orchestrator fix`");
     `test_R8_5_the_ledger_goes_with_run_clean` (execute section 6 and
     autopilot section 4 step 3: "`alpha\" run clean`" or "run clean
     <root> <slug>", after "commit it", and "exits 1", "already clean",
     "report what is left"; the final review's F-bee02b split it into
     this test for execute and
     `test_R8_8_the_launcher_cleans_up_with_run_clean` for the autopilot
     step, eaa8b06);
     `test_R8_7_the_brief_matches_the_harness`, rewriting
     `test_R8_7_no_subagent_leaves_background_work` (the brief, Subagents
     and `autopilot.md` hold no "background agents" and say "in the
     background", "hasn't reported yet", "interim", "moved to the
     background", "never started again", "600000", "never set
     `run_in_background` or use `Monitor` yourself", and the brief that a
     hand-back demand while a subagent or a moved command still runs ends
     the turn without `Run: interrupted`);
     `test_R8_8_an_interim_notification_is_no_hand_back` (autopilot section
     3: "`Folder:`", "`Interrupted:`", "ends the turn"; step 1: "`still
     running`", no "every command in the foreground"; section 1: "Bash
     call", "moved to the background").
     Run `uv run pytest tests/unit/test_full_track.py -k "R8_5 or R8_7 or
     R8_8"`. Expected: the new and rewritten tests fail on the missing text.
  2. Write the text, as the spec's F8 to F11, F14 and F16 say, in execute
     sections 2, 3 (Native step 4, Subagents), 4 and 6, `autopilot.md`'s
     heartbeat, four-stops, hand-back and orchestrator-commits paragraphs,
     and the autopilot skill's brief and sections 1, 3 and 4. The
     Subagents paragraph's review checks become a `-` list under it. The
     brief, Subagents and `autopilot.md` keep "never set `run_in_background`
     or use `Monitor` yourself" beside the harness wording. An orchestrator
     told to hand back while its subagent, or a command the harness moved to
     the background, still runs ends only its turn, with no `Run:` line. When
     `run clean` exits 1, the skill does what it names and calls it once
     more; with no such ledger then, the run is clean, else it reports what
     is left.
  3. Update R8.5, R8.7, R8.8 and R8.11 and the execute and autopilot
     bullets of the Design (the foreground sentences replaced by the
     harness wording), with the tests in the Test cells. Run `uv run pytest
     tests/unit/test_full_track.py`. Expected: all pass.
  4. Commit by the commit skill.

## Rework 1

From `Q7: answered — … — rework`: `mise run check` fails `check:agent-config`
(`agnix --strict`): `skills/execute/SKILL.md:4:4 warning: SKILL.md body is
about 6099 tokens; the Agent Skills spec recommends instructions under 5000
tokens`. Tasks 7 to 9 grew the skill from about 3400 to 4183 words. The fix
keeps the check as it is (no agnix config change, no exception) and drops no
rule the build added.

## Task R1: Move execute's Subagents mode into a side file

`refactor(alpha): Move execute's Subagents and checkpoints out`

- Files: change `skills/execute/subagents.md`; change
  `skills/execute/checkpoints.md`; change `skills/execute/SKILL.md`; change
  `skills/execute/autopilot.md`; change `skills/autopilot/SKILL.md`; change
  `skills/do/SKILL.md`; change `docs/specification.md`; change
  `docs/alpha/features/2026-12-12-full-track-run-lessons/specification.md`;
  test `tests/unit/test_full_track.py`; test `tests/unit/test_skills.py`.
  Built in e977c29 and 48090d7, which created the two side files; the body
  fell from about 4100 to 2800 words, so the Checkpoints part moved too, as
  step 2 allows.
- Interfaces: consumes nothing new. Produces `skills/execute/subagents.md`
  and `skills/execute/checkpoints.md`, named from execute section 3 as
  `${CLAUDE_PLUGIN_ROOT}/skills/execute/<file>.md`, the way `autopilot.md`
  and `run-needs.md` are named.
- Steps:
  1. Write: point `_subagents()` and every test that reads the Subagents
     paragraph, its review list or **Agent names.** at
     `skills/execute/subagents.md`. Add
     `test_R8_5_execute_names_its_subagents_file` (section 3 of `SKILL.md`
     names `${CLAUDE_PLUGIN_ROOT}/skills/execute/subagents.md`, the file
     exists, and `SKILL.md` no longer holds `**Subagents.** You are the
     controller`). Run `uv run pytest tests/unit/test_full_track.py`.
     Expected: the tests that read the new file fail on its absence.
  2. Move the **Subagents.** paragraph, the `-` list of review checks under
     it and the **Agent names.** paragraph out of section 3, word for word,
     into `subagents.md`, under a heading and one line that says which mode
     it belongs to. Section 3 keeps a short **Subagents.** entry that names
     the file and says to read it in full before the first task. If
     `SKILL.md`'s body is still above 3100 words, also move the
     **Checkpoints.** part, with its steps and the paragraph on a review the
     user asks for, into `skills/execute/checkpoints.md` the same way.
     Every other text that points at "execute's Subagents" or "section 3's
     Subagents" (`autopilot.md`, the autopilot skill's brief, agents,
     `skills/do/SKILL.md`) points at the file instead.
  3. Update the spec rows that name where each rule lives (R8.5 names
     execute's Subagents paragraph; R8.6/R8.7 and the Design's execute
     bullet), with the new test in R8.5's Test cell. Run `uv run pytest
     tests/unit/test_full_track.py tests/unit/test_skills.py
     tests/unit/test_specification.py` and `mise run check:agent-config`.
     Expected: all pass, and agnix prints no warning for
     `skills/execute/SKILL.md`.
  4. Commit by the commit skill.
