# Full-track run lessons

Date: 2026-12-12
Status: approved by the user on 2026-12-12 (in advance, by standing instruction)
Serves: R8.3, R8.4, R8.5, R8.7, R8.8, R8.11, R8.12, R12.6 and R13.2 in docs/specification.md
Research: research.md · Plan: plan.md

## Why

One autopilot run of alpha 2.9.0 (11 tasks, 12 hours, 74 commits, 104
rulings, up to 4 review rounds a task) showed where the full track lets
work slip: spec contradictions and algorithmic risk reach the build,
rulings hide spec changes, test-first and review depth depend on the
agent's goodwill, the brief asks for a foreground the harness doesn't give,
and `alpha status --run` can't tell a slow run from a stuck one. Each item
is checked against the source in `research.md`; this change fixes the 13
items there, so the next run finds these problems at the spec, the plan or
the task that causes them, and the launcher reads the run right.

## Requirements

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| F1 | The builder check runs each acceptance check through the Design, and requirements cite no line numbers. | Given the brainstorm skill, then step 8's brief also asks the checker to run each acceptance check through the Design's rules on the inputs the Design allows (an empty input, a loop, unreachable code, a cap reached) and to report each check the Design contradicts or that fails on one of them; and step 7 says a requirement and its acceptance check name files, functions and tests, never a line number, since lines move. | `tests/unit/test_full_track.py::test_R8_3_the_builder_check_runs_each_check_through_the_design` (unit) |
| F2 | The plan's self-review traces each requirement's test to the task that writes it. | Given the plan skill, then its self-review has a **Spec trace** item: each requirement's Test column file and level are a test step and a Files entry of one task at that level; a plan that needs another file or level changes the spec's row and shows the change at the approval. | `tests/unit/test_full_track.py::test_R8_4_the_plan_traces_each_requirements_test` (unit) |
| F3 | An algorithm the spec bounds or claims an invariant for gets a spike step. | Given the plan skill, then step 3 says a spec with an enumeration or search under a cap, an invariant it says holds by construction, or a walk whose cost grows with its input makes the first step of the task that first builds it a spike: a test on the worst input the spec allows (loops, unreachable code, the cap reached) with a time limit, run against a first sketch, its measured time and the invariant's result recorded as a Ruling; and the self-review's **Risky algorithms** item checks each has its spike. | `tests/unit/test_full_track.py::test_R8_4_a_risky_algorithm_gets_a_spike_step` (unit) |
| F4 | The task that builds a behavior pins it, and no test can hang. | Given the plan skill, then step 3 says an end-to-end or slow test that pins a behavior is written in the task that builds the behavior, never a later one, and a test that loops, waits or runs a process has a time limit, so a broken branch fails it instead of hanging it. | `tests/unit/test_full_track.py::test_R8_4_the_task_that_builds_a_behavior_pins_it` (unit) |
| F5 | The task reviewer mutates each new rule's key branch. | Given execute's task-reviewer brief and `agents/task-reviewer.md`, then the reviewer, in its check tree, changes the key branch of each rule the task adds once (a flipped condition, a dropped arm, an early return), runs the task's tests, undoes the change, and reports each change the tests don't catch as a finding. | `tests/unit/test_full_track.py::test_R8_5_the_reviewer_mutates_each_new_rule` (unit) |
| F6 | Test-first is shown by the implementer and checked by the reviewer. | Given execute's `subagents.md` and `agents/implementer.md`, then the implementer's report holds the failing run, from before its code, of each test whose plan step expects it to fail (the command and its output, failing on the missing behavior); a test the plan expects to pass already (a refactoring's pin, a behavior that must not change) needs none. Given the task-reviewer brief and `agents/task-reviewer.md`, then the reviewer runs each such fast test on BASE's code in its check tree (BASE checked out, the test's file and the fixtures and helpers it reads taken from HEAD), checks it fails on the missing behavior, not on a missing fixture, and reports one that passes there, or a report without the failing run, as a finding, never a ruling; a test that shares its file with the code it tests (Rust's `#[cfg(test)]` modules) and a slow or end-to-end test aren't run on BASE: the reviewer reads the implementer's failing run for them instead, and checks it fails on the missing behavior. | `tests/unit/test_full_track.py::test_R8_5_test_first_is_shown_and_checked` (unit) |
| F7 | The plan's self-review catches mismatched widths, estimates and hand-made generated files. | Given the plan skill, then the self-review's **Consistency** covers each value's type and width across the spec and every task; its **Step scan** refuses an `Expected:` holding an estimate ("about 75") in place of the exact value, or a bound with the command that checks it; and a **Generated files** item checks that a file a principle says is generated (fixtures, corpora, snapshots a script builds) names its generator and the `generate` task in `mise.toml` that runs it, never "by hand". | `tests/unit/test_full_track.py::test_R8_4_the_self_review_catches_widths_estimates_and_hand_made_files` (unit) |
| F8 | A plan names every list a new variant grows, and the build logs mechanical follow-ons on the task's line. | Given the plan skill, then step 1 says a task that adds an enum variant, a code, a kind or a role searches for every list, exhaustive match, snapshot and test that counts its siblings, and names each file in its Files; given the execute skill, then a file changed only as such a follow-on goes on the task's `complete` line as `also: <paths>`, not as a Ruling. | `tests/unit/test_full_track.py::test_R8_4_a_new_variant_names_every_list_it_grows` (unit); `tests/unit/test_full_track.py::test_R8_5_mechanical_follow_ons_are_not_rulings` (unit) |
| F9 | A ruling whose cost touches the spec also gets a question, and `alpha status --run` lists the ones still without one. | Given execute's section 2, then a ruling whose cost names a requirement ID, the spec, the owner or the user, in every mode, is followed by a `Q<n>` line whose question quotes the ruling's decision in double quotes, word for word (a `deviation` when it changes what the spec says, else a `confirmation`): Native and Subagents ask it in the reply, Autopilot's launcher in its round; a ruling that only cites the spec as its reason (in its why) is an ordinary ruling. Given a ledger with `Task 3: Ruling: rest states are idle and done — F7 doesn't name them — the owner may read it otherwise`, `Task 4: Ruling: one error type — the spec names one — none` and `Task 5: Ruling: kept the old flag`, when `alpha status --run` reads it, then it prints `Rulings for the user: 1` and the Task 3 line only; after a later `Q2: Task 3: confirmation: are rest states "rest states are idle and done"? — …` line, it prints no `Rulings for the user:` line; a what that holds ` — ` itself is cleared by a quote of the whole what or of a leading run of its ` — ` parts, and a `Q<n> amended:` line clears as a `Q<n>:` line does. Given execute's section 4, then before the review each listed ruling gets its `Q<n>` line. | `tests/unit/test_run_status.py::test_R8_11_rulings_that_touch_the_spec_are_listed_until_asked` (unit); `tests/unit/test_full_track.py::test_R8_7_a_ruling_that_touches_the_spec_is_a_question` (unit) |
| F10 | The autopilot brief matches how the harness runs agents and long commands. | Given the launcher's brief, execute's `subagents.md` and `autopilot.md`, then none says "never … background agents"; they say a subagent runs in the background and its report comes as a notification, that the orchestrator waits for each report before it goes on, that a notification saying the agent hasn't reported yet, is waiting on its own background work, or may be interim is no report, and that a command the harness moved to the background is waited on through its notification, never started again, with no step that needs its result started before it; a long command still gets the Bash timeout 600000, and each still says "never set `run_in_background` or use `Monitor` yourself"; the brief and `autopilot.md` say that a demand to hand back while a subagent the orchestrator dispatched, or a command the harness moved to the background, still runs ends only its turn, with no `Run:` line, and its notification wakes it. Given the autopilot skill's section 3, then an orchestrator notification without its report (a report starts `Folder:` or `Interrupted:`) gets `alpha status --run` and ends the turn, and the questions start only on the report; its resume message (step 1) no longer asks for every command in the foreground and says that an orchestrator still at work replies `still running` and goes on, the message changing nothing, and the launcher then tells the user so and ends the turn; section 1 says `stopped` means no agent's Bash call, commit, edit, ledger line or heartbeat for 20 minutes, which a command the harness moved to the background can cause in a healthy run, so a resume is sent the same way. | `tests/unit/test_full_track.py::test_R8_7_the_brief_matches_the_harness` (unit); `tests/unit/test_full_track.py::test_R8_8_an_interim_notification_is_no_hand_back` (unit) |
| F11 | The hooks keep a run's heartbeat and record the agents running, and `alpha status --run` shows them and the task's age. | Given a checkout with `.claude/alpha/notes/heartbeat`, when `guard_bash.py` checks a Bash command there, then the heartbeat's modification time is now and its text unchanged; with no heartbeat, none is made. Given a checkout with a ledger, when `subagent_start.py` gets `agent_id: a1` and `agent_type: alpha:task-reviewer`, then `.claude/alpha/notes/agents/a1` holds `alpha:task-reviewer`, and when the SubagentStop hook ends a1's checks without a block, the file is gone; with no ledger, or an empty `agent_id` or `agent_type`, nothing is written. Given a run in a worktree whose git dir is `<g>`, then `alpha status --run` prints `Scratch: <g>/alpha/tmp/<slug>/`, and `Scratch: unknown` when git can't give the git dir. Given a run whose `agents/a1` file is 20 minutes old and whose last `complete` line's head commit is 1 h 52 min old, when `alpha status --run` runs, then it prints `Running: alpha:task-reviewer for 20 min` and `Current: Task 7: <name>, 1 h 52 min since Task 6 completed`; with no file, `Running: none`. | `tests/integration/hooks/test_guard_bash.py::test_R8_11_a_bash_call_touches_the_heartbeat` (integration); `tests/integration/hooks/test_session_context.py::test_R8_11_subagents_are_recorded_while_they_run` (integration); `tests/unit/test_run_status.py::test_R8_11_status_names_the_running_agents_and_the_tasks_age` (unit) |
| F12 | Each full-track implementer and reviewer report names its work and round. | Given execute's `subagents.md`, `agents/implementer.md` and `agents/task-reviewer.md`, then in a full-track build each report starts `Task <N>, round <r>:`, `Checkpoint after Task <N>, round <r>:` or `Final, round <r>:` (round 1 the first build or review, each fix round one more), the controller acts only on the newest round's report of each agent, and a `/alpha:do` slice's report is unchanged. | `tests/unit/test_full_track.py::test_R8_5_every_report_names_its_round` (unit) |
| F13 | Check trees and temporary files live in the checkout's git dir, reviewers never stash, and slow suites run in the build's checkout. | Given `agents/task-reviewer.md` and the task-reviewer brief, then they say never `git stash`, since one stash serves every worktree of a repository, and undo a change with `git checkout -- <path>` in the check tree, and the agent changes no file outside `<scratch>`; given `do`'s section 3 **Worktrees.**, then a check tree goes in `mktemp -d "<scratch>/check-XXXXXX"`, `<scratch>` being `<git dir>/alpha/tmp/` (`<git dir>` from `git rev-parse --absolute-git-dir`, made with `mkdir -p` first), and in a full-track build `<git dir>/alpha/tmp/<slug>/`, the `Scratch:` line `alpha status --run` prints; every temporary file an agent makes (a coverage report, a copy for a mutation) goes under `<scratch>`, and the rest of the rule stands (its own build output, never a shared build folder, `git worktree remove --force` when the check ends). Given the execute skill, then the full slow and release suites run in the build's checkout with its own build folder, by the implementer of the task that names them and by the orchestrator, never in a reviewer's check tree, where a reviewer runs only the task's fast tests (F5, F6). | `tests/unit/test_full_track.py::test_R8_5_checks_never_share_a_build_folder` (unit); `tests/unit/test_full_track.py::test_R8_5_reviewers_never_stash` (unit) |
| F14 | `alpha run clean` removes a finished build's notes and temporary files. | Given a worktree holding `.claude/alpha/notes/<slug>/progress.md`, the heartbeat, `.claude/alpha/notes/agents/a1`, a `.claude/alpha/notes/resume-main.md` and a check tree registered under `<git dir>/alpha/tmp/`, when `alpha run clean <folder> <slug>` runs, then `git worktree list` no longer names the check tree under `<git dir>/alpha/tmp/<slug>/` and still names one under `<git dir>/alpha/tmp/` outside it, `<git dir>/alpha/tmp/<slug>/`, the ledger's folder, the agents folder and the heartbeat are gone, the resume note and the other check tree stay, and it prints each path it removed and exits 0; with a locked check tree, or one with untracked files, under `<slug>/` it removes that tree too, and leaves one at `<git dir>/alpha/tmp/<slug>-x/`; with ledgers `2026-12-01-parser` and `2026-12-12-json-parser`, `alpha run clean <folder> parser` names both, asks for the full folder name, removes nothing and exits 1, and `alpha run clean <folder> 2026-12-01-parser` removes only that run's, keeping the heartbeat and `agents/a1`, which the json-parser run still owns; a path it can't remove (an `agents` symlink, a check tree whose files won't delete) it names on stderr with how to proceed, removes the rest and exits 1, keeping the target of the symlink, the scratch while a check tree in it is left and the ledger's folder, so a rerun finds the run; with no such ledger it says where it looked and exits 1. Given the execute skill's section 6 and the autopilot skill's section 4 step 3, then each deletes the ledger with `alpha run clean` after the build log is committed, and when it exits 1 does what it names and calls it once more: with no such ledger then, the run is clean, else it reports what is left. | `tests/integration/test_status_run.py::test_R8_11_run_clean_removes_the_builds_notes_and_scratch` (integration); `tests/integration/test_status_run.py::test_R8_11_run_clean_cleans_only_the_run_it_names` (integration); `tests/integration/test_status_run.py::test_R8_11_run_clean_names_what_it_cant_remove` (integration); `tests/integration/test_status_run.py::test_R8_11_run_clean_keeps_the_scratch_of_a_check_tree_it_cant_remove` (integration); `tests/unit/test_full_track.py::test_R8_5_the_ledger_goes_with_run_clean` (unit); `tests/unit/test_full_track.py::test_R8_8_the_launcher_cleans_up_with_run_clean` (unit) |
| F15 | The build checks diff coverage with the project's own task. | Given the execute skill, then the implementer and task-reviewer briefs say that when `mise.toml` has a `coverage:diff` task, `mise run coverage:diff` is the diff-coverage check, never a coverage run of their own. | `tests/unit/test_full_track.py::test_R8_5_diff_coverage_runs_from_mise` (unit) |
| F16 | The ledger has forms for an amended question and the orchestrator's own commits, and rulings stay short. | Given a ledger with `Q7: Task 5: decision: retry? — provisional: no` and then `Q7 amended: Task 5: decision: retry twice? — provisional: once`, when `alpha status --run` reads it, then its open question 7 is the amended text, and after `Q7: answered — … — kept` none; given the execute skill, then it names `Q<n> amended: <the question as it now stands>` and `Task <N>: orchestrator fix <commit> — <why>` for a commit the orchestrator makes itself (the plan, the spec, the docs; code still goes to an implementer), says a ruling is one line of what, why and cost, each one clause, the cost `none` when nothing is at stake, and its build log copies the `amended` and `orchestrator fix` lines too. | `tests/unit/test_run_status.py::test_R8_11_an_amended_question_replaces_its_text` (unit); `tests/unit/test_full_track.py::test_R8_5_the_ledger_has_forms_for_amendments_and_orchestrator_fixes` (unit) |
| F17 | The commit skill states the limits the commit-msg hook checks. | Given `project-files/skills/commit/SKILL.md` and `project-files/agents/committer.md`, then each says the 50-character limit is on the description after the `type(scope):` prefix, not the whole subject, and that body lines wrap at 72 except a URL, a trailer and a one-word list item, as `commit_msg.py` checks. | `tests/integration/hooks/test_commit_msg.py::test_R13_2_the_commit_skill_states_the_hooks_limits` (integration) |
| F18 | `alpha plan check` wants a consumed name produced by the task named for it. | Given a plan whose Task 1 names `Foo` only in its Steps and produces `Bar`, Task 2 produces `Foo`, and Task 3 consumes `` `Foo` (Task 1) ``, when `alpha plan check` runs, then it prints `Task 3 consumes `Foo` from Task 1, which doesn't produce it; name the task that produces it.` and exits 1; with `(Task 2)` it prints `ok:`. A named task whose Interfaces have no `produces` or `defines` clause counts its whole section but its consumes clause. | `tests/unit/test_plan_check.py::test_R8_12_a_consumed_name_must_be_produced_by_the_named_task` (unit) |

## Design

Most of the change is skill and agent text, pinned by tests that read it
(`tests/unit/test_full_track.py`), as every full-track rule is. The code
changes are in `alpha status --run`, `alpha plan check`, two hooks and one
new CLI command.

### Text (F1 to F10, F12, F13, F15 to F17)

- `skills/brainstorm/SKILL.md`: step 7 gets the no-line-numbers rule; step
  8's brief gets the run-each-check-through-the-Design sentence (F1), which
  `agents/spec-checker.md`, the checker's system prompt, repeats.
- `skills/plan/SKILL.md`: step 1 gets the sibling search (F8); step 3 the
  risky-algorithm spike (F3) and the building task's slow test and test
  time limits (F4); section 3 gets **Spec trace** (F2), **Risky
  algorithms** (F3) and **Generated files** (F7), and its Consistency and
  Step scan items grow (F7); section 4 shows each spec row the plan changed
  at the approval and commits `specification.md` with `plan.md` (F2). The
  template doesn't change.
- `skills/execute/SKILL.md`: section 2 gets the spec-touching ruling rule
  (F9) and the short ruling form (F16); Native step 4 the `also:` field
  (F8); the Subagents paragraph the implementer's failing run (F6), the
  reviewer's BASE run, mutation and no-stash rules (F5, F6, F13), the round
  numbers (F12), the harness wording (F10), `coverage:diff` (F15) and where
  slow suites run (F13), its review checks as a list under it; section 6 the
  new build-log lines (F16) and `alpha run clean` (F14). Rework 1 moved the
  Subagents paragraph, its review list and Agent names into
  `skills/execute/subagents.md`, and Checkpoints into
  `skills/execute/checkpoints.md`, both beside the skill and named in its
  section 3, so the skill stays under the Agent Skills size limit.
- `skills/execute/autopilot.md`: the harness wording replaces the
  foreground rule (F10); the heartbeat paragraph says the hooks now touch
  it on each Bash call and record running agents, so the orchestrator's own
  touches stay as a backstop (F11); the four-stops paragraph names the
  forms of F9 and F16; the hand-back paragraph ends only the turn while a
  subagent or a moved command runs (F10); section 4 queues the listed
  rulings (F9).
- `skills/autopilot/SKILL.md`: the brief (F10), section 1's `stopped`
  explanation (F11), section 3's interim notification (F10), section 4 step
  3's `alpha run clean` (F14).
- `skills/do/SKILL.md` **Worktrees.**: the check tree's place (F13).
- `agents/implementer.md` and `agents/task-reviewer.md`: the report's first
  line (F12), the failing run (F6), the mutation, BASE run and no-stash
  rules (F5, F6, F13).
- `project-files/skills/commit/SKILL.md` and
  `project-files/agents/committer.md`, which carries the same rules: the
  limits (F17). They are alpha's own files, replaced in projects at their
  next `/alpha:update`.

### `alpha status --run` (F9, F11, F16)

`src/alpha/run_status.py`:

- `Ledger` gains `spec_rulings: list[str]`: each `Task <N>: Ruling: <what>
  — <why> — <cost>` line whose cost matches `\b[FR]\d+(\.\d+)?\b`,
  `\bspec(ification)?\b`, `\bowner\b` or `\bthe user\b` (case ignored),
  dropped once a later `Q<n>:` or `Q<n> amended:` line holds `"<what>"`, the
  decision in double quotes, word for word. The split is on ` — `: the first
  part after the `Ruling:` prefix is the what, the last the cost, the rest
  the why; a ruling with fewer than three parts has no cost and is never
  listed. Since a what may hold ` — ` itself, a quote of any leading run of
  the parts before the last two clears it too.
- `read_ledger` reads `Q<n> amended: <text>` lines: the open question `n`
  becomes `Q<n>: <text>`, in the place of the first.
- `Run` gains `running: list[tuple[str, float]]` (agent type, start time)
  from `<worktree>/.claude/alpha/notes/agents/*`, each file's text and
  modification time; `task_start: tuple[str, float] | None`, what the
  current task's age counts from and when: the head of the last `Task <N>:
  complete (commits <base>..<head>` line (`Task <N> completed`), else the
  last commit that changed the plan (`the plan was committed`), each read
  with `git log -1 --format=%ct`, none when git can't read it; and
  `scratch: Path | None`, `<git dir>/alpha/tmp/<slug>/` of the worktree
  holding the ledger, from `scratch_dir(tree, slug)`, none when git can't
  give the git dir.
- `describe` prints `Current: Task <N>: <name>, <age> since Task <M>
  completed` (or `since the plan was committed`) when a task is left and
  `task_start` is known, `Scratch: <path>/` (or `Scratch: unknown`),
  `Running: <type> for <age>` per
  agent (newest first) or `Running: none`, and `Rulings for the user: <n>`
  with the lines, after the open questions. `State:` is unchanged: the
  heartbeat now moves on every Bash call (below), which is what keeps a
  reviewer's 20 minutes from reading as `stopped`; a running-agent file
  doesn't count as activity, since a session that died leaves it behind.
  The comment above `STOPPED_AFTER` changes: a background subagent's command
  can move to the background after 180 s and run on with no hook event, so
  a healthy run can read `stopped`, which the launcher's resume message
  makes harmless (F10).

### The hooks (F11)

- `_common.py` gains `AGENTS_DIR = f"{NOTES_DIR}/agents"`, `beat(root)`,
  which sets the heartbeat's modification time when the file exists and
  never writes it, and `agent_running(root, agent, kind)` and
  `agent_done(root, agent)`, which write and remove `<AGENTS_DIR>/<safe
  id>` (the id made safe by `_safe_id`, which `agent_files_path` now
  shares); each of the three skips an `OSError`, since the record only
  feeds `alpha status --run`, while a failing hook would cost the subagent
  alpha's context and its stop checks.
- `guard_bash.py` calls `beat(root)` for every Bash command, before its
  checks, so a call it blocks counts too: an agent at work is alive.
- `subagent_start.py` calls `agent_running` when `newest_ledger(root)`
  finds a ledger and `agent_id` and `agent_type` are non-empty strings;
  Claude Code's internal agents send an empty type.
- `stop_checks.py`'s `subagent_stop` calls `agent_done` where it exits
  without a block (no problems, or the third block's message), not where it
  blocks, since a blocked subagent goes on working. A subagent that ends its
  turn to wait on a moved command fires SubagentStop, so its file goes
  while it waits, and SubagentStart, which fires when a subagent is
  resumed, writes it again when the command's notification wakes it.

The hook script runs from the main checkout's `.claude/alpha/hooks/`, but
its `cwd` is the subagent's, the run's worktree, which `project_root` already
uses; nothing else changes in the wiring.

### `alpha run clean` (F14)

`src/alpha/run_status.py` gains `clean_run(target, slug) -> tuple[list[Path],
list[str]]`, what it removed and what it couldn't; the
CLI adds `run clean <folder> <slug>` beside `status`. It finds the ledgers
as `find_run` does (a `RunError` with the same message when there is none),
but takes the one whose folder is `<slug>`, else the only one ending in
`-<slug>`: several are a `RunError` naming them and asking for the full
folder name, never the newest, which could be another, live run. Then in
the worktree holding it: it runs `git worktree remove --force --force` (a
locked tree too: it is the run's) for each worktree `git worktree list`
names under the run's scratch, `<git dir>/alpha/tmp/<slug>/`, removes the
scratch, `.claude/alpha/notes/agents/` and the heartbeat when no other
`*/progress.md` is left in that worktree's notes (the hooks write them for
the whole checkout, so another run there keeps its orchestrator ID and agent
records), and the ledger's folder with `shutil.rmtree` and `unlink`, then
runs `git worktree prune`,
and returns what it removed and what it couldn't; a path that isn't there
is skipped. A path it can't remove (a git error, an `OSError`) is named
with how to proceed and the rest goes on, but the scratch stays while a
check tree in it is left, and the ledger's folder while anything is, so a
rerun finds the run; the CLI then exits 1.
`<git dir>` is `git rev-parse --absolute-git-dir` in that worktree, the
worktree's own git dir (`.git` itself in the main checkout), and the
`<slug>` folder keeps a run's scratch apart from a light-track check tree
or another session's in the same checkout. Each git call has the timeout `git_output` already gives it. It
never touches another note, the worktree itself or the branch.

### `alpha plan check` (F18)

`_interface_problems` (`src/alpha/plan_check.py`) checks the name against
the producing part of each named task: every `produces` or `defines`
clause in its Interfaces (`_PRODUCES`), each up to its following
`consumes`, or, when its Interfaces have no such clause, its whole section
without the consumes clause. The message
changes from "which doesn't mention it" to "which doesn't produce it".

### Docs (`docs-with-code`)

Each task that changes a skill, the CLI or a hook updates the rows of
`docs/specification.md` that describe it, in the same commit: R8.3 (F1),
R8.4 (F2 to F4, F7, F8), R8.5 (F5, F6, F8, F12, F13, F15, F16, and the check
tree's place, which replaces the "temporary folder" the user approved on
2026-12-11), R8.7 and the execute and autopilot bullets of the Design's
"update, do and the full track" (F9, F10, whose wording replaces the
foreground rule), R8.8 (F10's resume and interim notification, F14),
R8.11 (F9, F11, F14, F16), R8.12 (F18's "produce" in place of "mention"),
R12.6 (F11's hooks) and R13.2 (F17), the Hooks and checks section (F11) and
the CLI section's helper list (`run clean`). Each Test cell names the
tests of this spec; `test_R8_7_no_subagent_leaves_background_work` is
rewritten as `test_R8_7_the_brief_matches_the_harness`, and the three
`test_plan_check.py` tests that assert "doesn't mention it" take the new
message. CLAUDE.md's dev commands, the project's own text (alpha's render
of CLAUDE.md doesn't hold them), get `bin/alpha run clean <folder> <slug>`
by hand, as ed47e57 added `bin/alpha plan check`, and its `status --run`
line names the new lines.

### Failure paths

- A run whose hooks are off (`alpha status` prints `hooks-off`) gets no
  hook heartbeat and no running agents; the orchestrator's own touches still
  keep it live, as before, and `Running: none` is printed.
- A session that dies leaves its agents' files; `Running:` then lists them
  with their growing age while `State:` says `stopped`, which reads as what
  happened. `alpha run clean` removes them.
- A ruling flagged by a word that isn't about the spec ("the user's
  config") is asked once as a confirmation: a cheap false positive, against
  a hidden spec change.
- `alpha run clean` run on a live run would delete its ledger: the skills
  run it only at the loop's end, after the build log is committed.
- A resume sent to a run that is still working (a moved command outlived
  the 20 minutes) reaches the live orchestrator, which replies `still
  running` and goes on; `SendMessage` reaches a live agent, so no second
  orchestrator is launched.

## Decisions

All calls below were made by Claude: your call, approved in advance by the
user (standing instruction of 2026-12-12: make every call, never ask).

- **Approach: fix each item where it starts, mostly in skill text, with
  code only where a check can be mechanical.** The alternatives were a
  single new "run check" agent that audits the ledger at the end (late: the
  items cost rounds during the build) and new per-stack tools (a mutation
  tool, a coverage wrapper), which add dependencies and run needs to every
  project. The text fixes are pinned by the same skill-text tests as the
  rest of the full track.
- **Item 2: a skill rule plus a flag in `alpha status --run`**, not a
  severity field; the flag matches requirement IDs, "spec", "owner" and
  "the user" in a ruling's why or cost, and drops a ruling once a `Q<n>`
  quotes its decision, so asking it once clears it.
- **Builder check, 2026-12-12**: its eight questions were settled in this
  spec: the BASE run covers only tests the plan expects to fail, fast and
  in their own file (F6); the reviewer runs only fast tests (F13); a
  resume is harmless to a live run (F10); the flag reads the cost only
  and every mode queues a quoted `Q<n>` (F9); the round prefix is
  full-track only (F12); the docs list is above; the scratch is per run
  (F14); and writing under the git dir was probed in this session's
  permission mode (auto mode, no prompt) on 2026-12-12.
- **Item 3: a spike step in the building task**, the shape the plan already
  uses for unverified outside facts, not a separate spike task, which would
  need its own commit and review for throwaway code.
- **Item 4: mutation by hand, one per new rule, by the reviewer**, not
  `cargo mutants` or mutmut: a tool per stack would be a new dependency, and
  mutmut 3.x has no diff mode (research.md).
- **Item 5: the reviewer runs the new tests on BASE's code**, not a
  test-first commit, which would break `clean-history`'s "each commit passes
  the checks"; the implementer also reports its failing run, as superpowers
  asks.
- **Item 6: both** the plan's sibling search and `also:` on the `complete`
  line, so what the search misses costs no ruling.
- **Item 7: describe the harness as it is.** Forcing the foreground needs
  `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`, the user's setting, and would
  stop a timed-out command instead of moving it.
- **Item 8: hooks, not ledger phase lines.** `guard_bash.py` already runs on
  every Bash call of every agent and `subagent_start.py` on every start; a
  phase line per dispatch would add the ledger noise item 12 complains of.
  The round count stays out of the status (F12 puts it in the reports).
- **Item 9: round numbers in reports**; the harness already delivers each
  run's report once (research.md), so one channel needs no change.
- **Item 10: scratch in `<git dir>/alpha/tmp/`**, not the system temp
  folder (a path that can differ between processes) or the checkout's
  `.claude/alpha/notes/` (vitest's default globs don't skip `.claude/`, so
  a check tree there could be collected as tests). A spike on 2026-12-12
  showed `git worktree add` in a linked worktree's git dir works, stays out
  of `git status`, and `git worktree remove --force` clears it.
- **Item 10: a kit command for the clean-up**, `alpha run clean`, scoped to
  the run's notes and scratch, which the skills already had to delete with
  no tool for it.
- **Item 11: name the existing `coverage:diff` task** rather than add one:
  it shipped in 2.9.0.
- **Item 12: no severity field**: a ruling's cost already ranks it, and
  item 6's `also:` takes the mechanical ones off the list.
- **Item 13: the plan check reads the producing part** of a named task's
  Interfaces; a task without such a clause keeps today's looser check, so
  older plans don't fail for their style.

Calls made during the build (autopilot, 2026-12-12). Each changes what this
spec said or settles what it left open; the user approved each, with the
question named with it, on 2026-12-12, in advance, by standing instruction:

- **F17 covers `project-files/agents/committer.md` too.** It carries a
  word-for-word copy of the commit skill's rules, so it misstated the
  hook's limits the same way; both get the same bullets and one test reads
  both (build ruling, Q1; approved by the user on 2026-12-12, in advance,
  by standing instruction).
- **A quote of a leading run of a what's ` — ` parts clears a ruling.** A
  what can hold ` — ` itself, and the split can't tell its end from the
  why's start, so a question quoting the whole what, or any leading run of
  its parts, clears it; exactly three parts would hide rulings whose why
  holds a dash (build ruling, Q2; approved by the user on 2026-12-12, in
  advance, by standing instruction).
- **`Scratch: unknown`** when git can't give the git dir, as the status's
  other lines print `unknown` or `none` (build ruling, Q3; approved by the
  user on 2026-12-12, in advance, by standing instruction).
- **`alpha run clean` refuses an ambiguous slug**, and keeps a shared
  heartbeat and agents folder. An exact folder name wins; several
  `-<slug>` matches are an error naming them, since the newest, as
  `status --run` takes it, deleted a live run's ledger in a review probe.
  The agents folder and the heartbeat go only with the worktree's last
  ledger, since the hooks write them for the whole checkout (build ruling,
  Q4; approved by the user on 2026-12-12, in advance, by standing
  instruction).
- **An orchestrator told to hand back while its subagent or a moved command
  runs ends only its turn**, with no `Run:` line, and the notification
  wakes it: the launcher's answer in this run, which F10 now states (build
  ruling, Q5; approved by the user on 2026-12-12, in advance, by standing
  instruction).

## Out of scope

- A mutation-testing tool, and any per-stack wrapper for one.
- A commit that holds a failing test before its code.
- Forcing subagents or commands into the foreground.
- A timer-driven heartbeat (no hook fires on a timer) and phase lines in
  the ledger.
- Review rounds counted in `alpha status --run`.
- Projects already installed: they get the new skills with the plugin, and
  the hooks, the commit skill and the agents at their next `/alpha:update`.
