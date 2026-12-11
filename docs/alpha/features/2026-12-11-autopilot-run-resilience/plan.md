# Autopilot run resilience: plan

Status: approved by the user on 2026-12-11, built by autopilot, in a worktree
Spec: specification.md · Research: research.md

Goal: an autopilot run reaches its last task with only the questions asked at
plan approval, and a stop it can't avoid is recorded and resumed. The approach:
fix the status reader and the Stop hook's cache, make the main session's Stop
leave a run's worktree to its orchestrator, add a `StopFailure` hook that
records an orchestrator's API-error stop, and change the launcher, execute and
do skills to match. Task 3 produces the run helpers in `_common.py` that
Task 4 consumes; Task 5's skill text names Task 4's ledger line; the other
tasks are independent.

## Global constraints

- The interrupted line's two forms, verbatim: `Run: interrupted — usage limit,
  resets <time>` and `Run: interrupted — API error <error>: <error_details,
  else last_assistant_message>`.
- The Stop hook's skip line, verbatim: `alpha: <checkout> is the worktree of
  autopilot run <slug>; the run's agents check their own work there. Read it
  with alpha status --run or git -C, not cd.`
- The heartbeat is `.claude/alpha/notes/heartbeat` (`_common.NOTES_DIR` +
  `/heartbeat`); its one line is `orchestrator: <agent id>`.
- The status's rework line, verbatim: `Rework: <done> of <total> complete`.
- Hook scripts stay standard-library only and run on the Python the other
  hooks run on (`_common.check_python`).
- Weaken no check: the merge guard, `stop_checks.py tests` and SubagentStop's
  checks of agents other than a run's orchestrator are unchanged.

## Review Focus

1. A ledger whose `blocked` line comes after the last `Q<n>: answered` line:
   it still counts and is listed. Test: Task 1,
   `test_R8_11_answered_or_complete_supersedes_blocked`.
2. A heartbeat file with no `orchestrator:` line (written before the agent ID
   came back): the Stop hook still skips the worktree, and `stop_failure.py`
   writes nothing. Test: Task 3, `test_R13_1_stop_skips_a_run_worktree`;
   Task 4, `test_R8_7_api_error_interrupts_the_run`.
3. A `Stop` event in the main checkout, which has no heartbeat, while a run
   lives in another worktree: the main checkout is checked as before. Test:
   Task 3, `test_R13_1_stop_skips_a_run_worktree`.
4. A usage-limit message whose reset text is followed by more after a `·`
   (`resets Mon 12:00am · /upgrade to …`): the line keeps only
   `resets Mon 12:00am`. Test: Task 4, `test_R8_7_api_error_interrupts_the_run`.
5. A repository check (secrets, typos) that failed: still cached and marked
   `[cached: …]`, since only component checks change. Test: Task 2,
   `test_R13_1_failures_are_not_cached`.

## Checkpoints

None: 6 tasks or fewer.

## Task 1: Count only the blocks still standing

`fix(alpha): Count only blocks still standing`

- Files: change `src/alpha/run_status.py`; test `tests/unit/test_run_status.py`;
  change `docs/specification.md`.
- Interfaces: produces `read_ledger(text: str) -> Ledger` whose `blocked:
  dict[str, str]` holds only the tasks blocked now; `describe(run: Run, now:
  float) -> str` with the `Rework:` line.
- Steps:
  1. Write `test_R8_11_answered_or_complete_supersedes_blocked`, its plan
     and ledger built in the test (`k` stands for a task number):
     - plan: thirteen `## Task <k>: <name>` headings, k from 1 to 13;
     - ledger: `Task <k>: blocked — <why>` for k from 1 to 13, then
       `Q1: Task <1>: decision: install cargo-insta? — …`, then
       `Q1: answered — install it once and pin it — rework`, then
       `Task <k>: complete` for k from 1 to 5 (written with real numbers).
     `describe` prints `Tasks: 5 of 13 complete` with no blocked count, no
     `Blocked:` line, and `Current:` naming task 6. Appending a `blocked`
     line for task 6 after the answer makes it print
     `Tasks: 5 of 13 complete, 1 blocked` and `Blocked: 1` listing task 6
     with its reason. A `complete` line for a blocked task with no answer
     between also clears its block.
  2. Write `test_R8_11_rework_tasks_counted_apart`: a plan of thirteen
     numbered tasks, then `## Rework 1` with one `R1` task named
     `Fix the label`; all thirteen complete. It prints
     `Tasks: 13 of 13 complete`, then `Rework: 0 of 1 complete`, and
     `Current:` naming `R1: Fix the label`. With no `R` task, no line starts
     with `Rework:`.
  3. Replace `test_R8_11_plan_tasks_include_rework_tasks` only if its
     assertion on the total contradicts step 2 (`plan_tasks` still returns
     `R` tasks; `describe` splits them). Run
     `uv run pytest tests/unit/test_run_status.py -q`. Expected: the two new
     tests fail on the old counts.
  4. In `read_ledger`, walk the lines in order: `Task <N>: complete` removes
     `<N>` from `blocked`, `Task <N>: blocked — <why>` sets it, and
     `Q<n>: answered` clears `blocked`. Keep the `(?:- )?` prefix the
     patterns accept. In `describe`, plan tasks are the IDs without `R`;
     `Current:` takes the first open plan task, then the first open `R` task.
  5. Run `uv run pytest tests/unit/test_run_status.py tests/integration/test_status_run.py -q`.
     Expected: all pass.
  6. In `docs/specification.md` R8.11, replace "tasks complete of the plan's
     `## Task` headings (rework tasks included) with the blocked count" with
     "tasks complete of the plan's `## Task` headings with the count of tasks
     blocked now (a `blocked` line stops counting after a later `complete`
     line for its task or a later `Q<n>: answered` line), then
     `Rework: <done> of <total> complete` when the plan has `R<m>` tasks",
     and add both tests to its Test cell. Run `mise run check:markdown`.
     Expected: `Success`.
  7. Commit by the commit skill.
- Built: the shared `LEDGER` fixture in `tests/unit/test_run_status.py`
  moves `Q1: answered` above `Task 3: blocked`, and two expected outputs take
  F2's counts, since F1 lets the old order's answer clear that block.

## Task 2: Remember component checks only when they pass

`fix(hooks): Cache component checks only on a pass`

- Files: change `project-files/hooks/stop_checks.py`; test
  `tests/integration/hooks/test_stop_checks.py`; change `docs/specification.md`.
- Interfaces: none consumed or produced.
- Steps:
  1. Write `test_R13_1_failures_are_not_cached`: `project.set_commands("api",
     typecheck=<a command that fails while a marker file outside the
     component is absent and passes once it exists>)`; commit; write
     `api/src/a.py` and `api/tests/test_a.py`; the first `run(project)` blocks
     on `api: typecheck failed`; create the marker (an untracked, ignored
     path the key doesn't hash, e.g. under `.claude/alpha/state/`); the
     second run returns `stdout == ""`. A passing typecheck run twice with no
     change leaves `api` in `stop-cache.json` and runs once (count runs with
     `marker_cmd`). A failing `stop = true` repository check is still reported
     with `[cached:` on the second run (`enable_repo_checks`).
  2. Change `test_a_repeated_block_says_which_results_are_cached`: the second
     block still fails `api: typecheck` but without `[cached`, since the check
     reruns; keep its attempt-number assertions. Run
     `uv run pytest tests/integration/hooks/test_stop_checks.py -q -k "cached"`.
     Expected: the new test and the changed one fail on the replayed failure.
  3. In `command_problems`, store a result only when `problems` is empty, for
     both slots; rewrite its docstring's last two sentences to say both slots
     remember only a pass, because a failure can come from outside the files
     the key hashes (a service that was down, a stale build folder).
  4. Run `uv run pytest tests/integration/hooks/test_stop_checks.py -q`.
     Expected: all pass.
  5. In `docs/specification.md`'s Stop bullet, replace "A component's result
     is cached on the content of its files … and its commands;" through "So a
     cached failure never outlives its cause or names a file that's gone;"
     with: a component's pass is cached on the content of its files (the
     manifests and lockfiles it shares from the root included) and its
     commands, and a failure is never cached, since it can come from outside
     those files (a stale build folder); a repository check's result, pass or
     failure, is cached on the content of the whole tree and its command,
     since its tool reads only files; so a cached result never outlives its
     cause. Add `test_R13_1_failures_are_not_cached` to R13.1's Test cell. Run
     `mise run check:markdown`. Expected: `Success`.
  6. Commit by the commit skill.
- Built: a component's cached entry is reused only when it is a pass, so a
  failure an older kit cached reruns (021d5e9,
  `test_a_component_failure_cached_by_an_older_kit_reruns`);
  `test_unchanged_tree_reuses_command_results` now uses a passing marker
  typecheck, since it asserted the replay of a cached failure.

## Task 3: Leave a run's worktree to its orchestrator

`fix(hooks): Leave a run's worktree to its orchestrator`

- Files: change `project-files/hooks/_common.py`; change
  `project-files/hooks/stop_checks.py`; test
  `tests/integration/hooks/test_stop_checks.py`; change `docs/specification.md`.
- Interfaces: produces in `_common.py`: `HEARTBEAT = f"{NOTES_DIR}/heartbeat"`;
  `heartbeat_orchestrator(root: Path) -> str | None`, the agent ID on the
  heartbeat's `orchestrator: <id>` line, `None` when there is no heartbeat or
  no ID; `newest_ledger(root: Path) -> Path | None`, the newest
  `NOTES_DIR/*/progress.md` by modification time.
- Steps:
  1. Write `test_R13_1_stop_skips_a_run_worktree`:
     - A project with a failing typecheck and a changed `api/src/a.py` and
       test, and `.claude/alpha/notes/heartbeat` holding `orchestrator: abc`,
       and `.claude/alpha/notes/2026-12-11-demo/progress.md`. `run(project)`
       exits 0, prints no `decision`, and its output holds the skip line from
       Global constraints with the checkout and slug `2026-12-11-demo`.
     - The same with a heartbeat holding no `orchestrator:` line: still
       skipped.
     - Without the heartbeat: it blocks on `api: typecheck failed`.
     - `SubagentStop` with `agent_id: abc` (the orchestrator), which edited
       no file itself (no `agent-abc.json`): it blocks, naming `api/src/a.py`.
     - `SubagentStop` with `agent_id: other` and no recorded files: exits 0
       as today.
  2. Run `uv run pytest tests/integration/hooks/test_stop_checks.py -q -k run_worktree`.
     Expected: fails, the Stop event blocks.
  3. Add `HEARTBEAT`, `heartbeat_orchestrator` and `newest_ledger` to
     `_common.py`. In `stop_checks.main`, right after the principles load and
     the SubagentStop branch: for a `Stop` event,
     when `(root / _common.HEARTBEAT).is_file()`, print the skip line the way
     `flag` reports without blocking, and exit 0; `<slug>` is
     `newest_ledger(root).parent.name`, or `unknown` with no ledger. In
     `subagent_stop`, when `agent == _common.heartbeat_orchestrator(root)`,
     `mine` is every file in `changed`, and the closing line says "Fix them;
     you are this run's main session." instead of "Fix the problems in those
     files only; report the rest to the main session."
  4. Run `uv run pytest tests/integration/hooks -q`. Expected: all pass.
  5. In `docs/specification.md`'s Stop bullet, add: in a checkout holding
     an autopilot run's heartbeat, the main session's Stop checks nothing and
     prints the skip line, and the run's orchestrator's SubagentStop checks
     every file the worktree changed; add the test to R13.1's Test cell. Run
     `mise run check:markdown`. Expected: `Success`.
  6. Commit by the commit skill.
- Built: `stop_problems` gives the main Stop and the orchestrator's
  SubagentStop the same checks, component commands and the
  untracked-dependency-folder problem included (3608e82); after three blocks
  the orchestrator stops with its own give-up text
  (`test_R13_1_the_orchestrator_gives_up_without_a_later_check`), and its
  closing line is "The run's worktree changed <files>. Fix them; you are this
  run's main session."

## Task 4: Record an orchestrator's API-error stop

`feat(hooks): Record an orchestrator's API-error stop`

- Files: create `project-files/hooks/stop_failure.py`; change
  `src/alpha/render/claude_settings.py`; create
  `tests/integration/hooks/test_stop_failure.py`; test
  `tests/unit/test_render_settings.py`; change `docs/specification.md`.
- Interfaces: consumes `_common.HEARTBEAT`, `_common.heartbeat_orchestrator`,
  `_common.newest_ledger` from Task 3; produces the hooks-table entry
  `"StopFailure": [_entry(_hook("stop_failure.py"))]` and the ledger line
  Task 5's skill text names.
- Facts about Claude Code: the `StopFailure` event, its input fields `error`,
  `error_details`, `last_assistant_message` and the common `cwd`, and that its
  exit code and output are ignored (verified:
  <https://code.claude.com/docs/en/hooks.md>, events table and StopFailure
  input); whether it fires for a background subagent's turn, and that turn's
  `agent_id` and `cwd` (unverified).
- Steps:
  1. Spike. Write a hook that appends its stdin to a scratch file, pass it as
     a `StopFailure` hook in a settings file with
     `claude -p --settings <file> --agents '{"bad": {"description": "spike",
     "prompt": "Say hi.", "model": "claude-nonexistent-0"}}' "Use the bad
     agent to say hi."`, and record what the scratch file holds: whether the
     event fired for the agent's turn, with `agent_id`, `agent_type`, `cwd`
     and `error`. If the agent can't be started that way, record that and
     try a bad `--model` for the main session to record the fields at least.
     Write what it printed into a Ruling. When the event fires for no
     agent's turn, stop this task here: write `Task 4: complete — dropped,
     StopFailure fires for no agent's turn (spike: <evidence>)`, make no
     commit, and Task 5 keeps only the launcher fallback (spec Decisions).
  2. Write `test_R8_7_api_error_interrupts_the_run` in
     `tests/integration/hooks/test_stop_failure.py`, with the `Project`
     fixture and a linked worktree (`project.git("worktree", "add", …)`)
     holding the heartbeat `orchestrator: abc` and a ledger:
     - The hook run from the main checkout with `agent_id: abc`,
       `error: rate_limit`, `last_assistant_message: "You've hit your weekly
       limit · resets Mon 12:00am · /upgrade to keep going"` appends
       `Run: interrupted — usage limit, resets Mon 12:00am` to the worktree's
       ledger.
     - `error: server_error`, `error_details: "529 Overloaded"` appends
       `Run: interrupted — API error server_error: 529 Overloaded`.
     - Unchanged ledger, exit 0: `agent_id: other`; no `agent_id`; a
       heartbeat with no `orchestrator:` line; no ledger; a last `Run:` line
       already `Run: interrupted — …`.
     Run `uv run pytest tests/integration/hooks/test_stop_failure.py -q`.
     Expected: fails, no `stop_failure.py`.
  3. Write `test_R8_7_stop_failure_hook_registered` in
     `tests/unit/test_render_settings.py`: `alpha_hooks()["StopFailure"]` is
     one group with no matcher running `stop_failure.py`, and
     `strip_alpha_hooks(alpha_hooks())` has no `StopFailure` key. Add
     `StopFailure` to `test_R12_6_settings_wire_each_hook`'s expected events.
  4. Write `stop_failure.py`: `main() -> None` reads the input with
     `_common.read_input`, finds the worktrees with `git worktree list
     --porcelain` run from `_common.project_root(inp)`, takes the one whose
     `heartbeat_orchestrator` equals the input's `agent_id`, and appends the
     line to its `newest_ledger` unless that ledger's last `Run:` line starts
     `Run: interrupted`. The reset time is the text after the word `resets` up to a
     `·` or the line's end, trimmed, from `last_assistant_message`, else
     `error_details`. Every path, an `OSError` included, ends in exit 0.
  5. Add the entry to `alpha_hooks()`. Run
     `uv run pytest tests/unit/test_render_settings.py tests/integration/hooks/test_stop_failure.py tests/integration/test_hooks_wiring.py -q`.
     Expected: all pass.
  6. In `docs/specification.md`: R12.6's wired events gain `StopFailure`;
     R8.7's acceptance gains: a `StopFailure` hook appends
     `Run: interrupted — usage limit, resets <time>` or
     `Run: interrupted — API error <error>: <details>` to the ledger of the
     worktree whose heartbeat names the failing agent, only for the run's
     orchestrator and only when the stop isn't already recorded; the hooks
     listing gains `stop_failure.py`; add both tests to the Test cells. Run
     `mise run check:markdown`. Expected: `Success`.
  7. Commit by the commit skill.
- Built: the spike showed `StopFailure` fires for a foreground custom
  agent's turn (`agent_id`, `agent_type`, the session's `cwd`, `error`), so
  the task was built; the ledger is read and appended as UTF-8, the details
  collapse to one line, with no `:` part when both are empty (57a462b); a reset
  time counts only when it holds a digit; `docs/specification.md` gains a
  Stop failure bullet.

## Task 5: Resume autopilot after a usage limit

`feat(alpha): Resume autopilot after a usage limit`

- Files: change `skills/autopilot/SKILL.md`; test
  `tests/unit/test_full_track.py`; change `docs/specification.md`; change
  `README.md`.
- Interfaces: consumes Task 4's ledger line forms (Global constraints).
- Steps:
  1. Write `test_R8_7_launcher_never_cds_into_the_run`: section 2 of the
     autopilot skill holds `git -C <worktree>`, `alpha status --run` and
     `never` with `cd`, and says a `cd` stays in the session and its hooks
     follow it.
  2. Write `test_R8_8_launcher_resumes_after_a_usage_limit`: section 3
     step 1 holds `usage limit, resets <time>`, `resume at once` (or the
     words the text uses for it) when the time has passed, `CronCreate` with
     `/alpha:autopilot <folder>` and that it fires only while this session is
     open, the no-time case telling the user to run `/alpha:autopilot` after
     the reset, writing `Run: interrupted` itself when the failed
     notification names an API error and the ledger has none after it, and
     that usage-limit and API-error interruptions don't count toward the
     three resumes.
  3. Write `test_R8_8_answered_blocks_resume_the_run`: section 4 step 1
     writes an instruction about a blocked task as `Q<n>: answered —
     <instruction> — rework`, numbered after the ledger's last `Q<n>`;
     step 2 continues the orchestrator for any round that answered a blocked
     task; sections 1 and 3 and section 4's loop end name `Open questions:`
     and `Blocked:` from `alpha status --run`. Run
     `uv run pytest tests/unit/test_full_track.py -q -k "cds_into or usage_limit or answered_blocks"`.
     Expected: the three fail.
  4. Edit `skills/autopilot/SKILL.md` as the spec's F7, F8 and F10 say, in
     the sections they name, keeping its other rules and their tests green.
  5. Run `uv run pytest tests/unit/test_full_track.py -q` and
     `mise run check:agent-config`. Expected: all pass, `0 errors`.
  6. In `docs/specification.md`, R8.7's acceptance gains the no-`cd` rule
     and R8.8's the usage-limit resume, the fallback line, the stuck-step
     exception and F10's rules; add the three tests to the Test cells. In
     `README.md`'s autopilot paragraph, one sentence: after a usage limit the
     run records why it stopped and the launcher resumes it after the reset,
     scheduling the resume while the session stays open. Run
     `mise run check:markdown`. Expected: `Success`.
  7. Commit by the commit skill.
- Built: the usage-limit test is
  `test_R8_8_launcher_resumes_after_a_usage_limit`, in R8.8's Test cell;
  `skills/execute/autopilot.md` also gives each task blocked before the
  answers a `complete` or fresh `blocked` line after them; the schedule-or-tell
  branch runs only on the orchestrator's failed notification, and section 1
  also resumes a run whose `State:` is `interrupted` (b0fb054); the skill
  calls the CLI as `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --run`.

## Task 6: Keep check trees off the run's build

`fix(alpha): Keep check trees off the run's build`

- Files: change `skills/execute/SKILL.md`; change `skills/do/SKILL.md`; test
  `tests/unit/test_full_track.py`; change `docs/specification.md`.
- Interfaces: none consumed or produced.
- Steps:
  1. Write `test_R8_5_checks_never_share_a_build_folder`: execute's
     Checkpoints paragraph says each task's commit was checked when it was
     made, so a checkpoint doesn't check earlier commits again in a separate
     tree; `do`'s **Worktrees.** paragraph names a throwaway worktree for
     checking one commit, a temporary folder, its own build output with
     `CARGO_TARGET_DIR=<tree>/target` and `UV_PROJECT_ENVIRONMENT=<tree>/.venv`,
     never sharing a build folder with another checkout, and
     `git worktree remove` when the check ends. Run
     `uv run pytest tests/unit/test_full_track.py -q -k build_folder`.
     Expected: fails.
  2. Add the two sentences to `skills/execute/SKILL.md` (Checkpoints) and
     `skills/do/SKILL.md` (**Worktrees.**).
  3. Run `uv run pytest tests/unit/test_full_track.py -q` and
     `mise run check:agent-config`. Expected: all pass, `0 errors`.
  4. In `docs/specification.md`, R8.5's acceptance gains both rules, with
     the test in its Test cell. Run `mise run check:markdown`. Expected:
     `Success`.
  5. Commit by the commit skill.
- Built: execute's sentence points to "(Native step 3)"; do's names
  `mktemp -d` for the temporary folder; a check tree is removed with
  `git worktree remove --force` (cfff103).
