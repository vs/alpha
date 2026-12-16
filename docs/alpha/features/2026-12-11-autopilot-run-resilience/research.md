# Autopilot run resilience: research

Date: 2026-12-11

The user ran `/alpha:autopilot` (alpha 2.8.0) on a 13-task plan in a Rust
workspace. The run stopped or made noise for five reasons. Items 1, 2 and 4 of
the request, the push half of item 10, and part of item 3 were built on
2026-12-10 (`docs/alpha/features/2026-12-10-autopilot-run-needs/`, merged as
`49a71ac`). This research covers the rest: the usage-limit stop, the
temporary worktree, the Stop hook in the launcher's session, the hook's cache
and the status counts.

## How it works today

### The status counts

- `read_ledger` (`src/alpha/run_status.py:59-73`) collects every
  `Task <N>: blocked — …` line into `blocked`, whatever comes after it in the
  ledger. A later `Task <N>: complete` line or `Q<n>: answered` line never
  takes a task out of `blocked`.
- `describe` (`run_status.py:108-114`) counts a task as blocked when its ID is
  in `blocked`, so a task with both a `complete` and a `blocked` line counts
  twice. That is the run's "13 blocked" after Tasks 1-5 were done: Task 1
  blocked, Tasks 2-13 blocked behind it, then an answer and five `complete`
  lines that changed nothing in the count.
- `plan_tasks` (`run_status.py:76-77`) matches `^## Task (R?\d+): `, so a
  rework task `R1` under `## Rework 1` counts toward the plan's total: 14 for
  a 13-task plan.
- The ledger is append-only, so a line's position in it is its time. Nothing
  else in `run_status.py` depends on `blocked` being every line ever written.

### The Stop hook in the launcher's session

- `project_root` (`project-files/hooks/_common.py:170-179`) takes the hook
  input's `cwd` first, and falls back to `CLAUDE_PROJECT_DIR` only when `cwd`
  is missing.

- Claude Code's docs:
  - `cwd` is the current working directory when the hook runs. It moves with
    a `cd` and with EnterWorktree.
  - `CLAUDE_PROJECT_DIR` is "the project root where the session started" and
    stays there after EnterWorktree.

  Sources: <https://code.claude.com/docs/en/hooks.md> (common input fields),
  <https://code.claude.com/docs/en/worktrees.md> ("Hook paths don't follow the
  worktree").

- So preferring `cwd` is what makes the hooks follow a session that
  EnterWorktree moved into a worktree, the way Native and Subagents builds
  work in a worktree. `CLAUDE_PROJECT_DIR` would check the main checkout
  instead. A `cd` that stays in the session looks the same as EnterWorktree
  to the hook, and no field tells them apart.

- In the user's run, the launcher ran `cd <worktree> && git log …`. The
  harness carries a `cd` into later calls when it ends inside the working
  directories, and the run's worktree is under `.claude/worktrees/`. The main
  session's Stop hook (`stop_checks.py:969-1024`) then checked the run's
  worktree, uncommitted edits included. That is the orchestrator's work in
  progress, and its own stops go through the SubagentStop path
  (`stop_checks.py:931-966`).

- An autopilot run's worktree holds `.claude/alpha/notes/heartbeat`
  (`run_status.py:12`). The launcher writes it at dispatch
  (`skills/autopilot/SKILL.md` section 2) and deletes it when the loop ends
  (section 4 step 3). No other mode writes one.

- The launcher skill already says to read a run's progress with
  `alpha status --run`, not by hand (section 2's last paragraph). Nothing says
  not to `cd`.

### The hook's cache

- `command_problems` (`stop_checks.py:407-434`) caches a component's Stop
  checks under a key of the component's files and commands (`steps_key`, 340;
  `tree_hash`, 274). It caches failures as well as passes.
- The test slot caches only a pass, for this stated reason: "a failure can
  come from outside the files (a service that was down), so the next run
  tries again" (`stop_checks.py:413-416`, 432).
- The Stop slot has the same exposure, and the run hit it: a stale build
  script in `target/` is outside the files the key hashes. So the cache
  replayed a failure that `cargo clean -p mental-mentalc` had already fixed,
  three times.
- The repository checks' cache (`repo_check_problems`, 597-660) runs tools
  that read only files (secrets, typos, Markdown), so a key of the files holds
  for them.

### The temporary worktree

- No alpha skill tells an agent to make a temporary worktree. The orchestrator
  made `/private/tmp/m5-f1-check` itself, to check one commit alone at a
  checkpoint. `clean-history` asks that each commit "passes checks on its own"
  (`docs/alpha/principles.toml:498`).
- Each task's commit is already checked when it is made: execute's step 3 runs
  the task's tests and the component's checks before the commit
  (`skills/execute/SKILL.md:67`).
- alpha's own throwaway worktree, `alpha recipe try`
  (`src/alpha/recipe_cli.py:246-248`), sits in a fresh temporary folder and
  never touches the project's build output.
- Cargo reuses a compiled build script whenever its fingerprint matches, and a
  build script that reads `env!("CARGO_MANIFEST_DIR")` keeps the path it was
  compiled with. A temporary tree sharing a target folder poisons the real
  tree's builds once the temporary tree is deleted. The run's symptom was
  "cannot hash the source of mentalc: `Cargo.toml`: No such file or
  directory". Every stack has its own variable for the build-output folder:
  `CARGO_TARGET_DIR` for Rust, and for Python, uv's
  `UV_PROJECT_ENVIRONMENT`.

### The usage-limit stop

- When the account's limit hits, no agent can take another turn: not the
  orchestrator, its subagents or the launcher. So no skill text can record why
  the run stopped. Only code that runs without the model can.

- Claude Code has a `StopFailure` hook event. It fires when "the turn ends due
  to an API error", and the docs list these inputs:
  - the common fields;
  - `error`, which is also the matcher: `rate_limit`, `billing_error`,
    `server_error`, `authentication_failed` and others;
  - optionally, `error_details` (e.g. `429 Too Many Requests`) and
    `last_assistant_message` (the rendered error string).

  It only observes: its exit code and output are ignored. The docs don't say
  whether it fires for a subagent's turn, and give no reset-time field.
  Source: <https://code.claude.com/docs/en/hooks.md> (events table, StopFailure
  input).

- A plan-limit message carries its reset time in the text, e.g. "You've hit
  your weekly limit · resets Mon 12:00am"
  (<https://code.claude.com/docs/en/errors.md>). A capacity 429 has none.

- A background subagent that dies on an API error is marked failed, and the
  parent gets a completion notification that names the error, with the
  subagent's last output (<https://code.claude.com/docs/en/sub-agents.md>).

- `CronCreate` schedules a prompt in the session, one-shot or recurring. It
  fires only while Claude Code is running and idle. A missed fire runs once
  when the session is next idle, and `--resume` restores the session's
  scheduled tasks (<https://code.claude.com/docs/en/scheduled-tasks.md>). What
  happens to a fire during a usage limit isn't documented.

- `alpha status --run` already prints the reason a run was interrupted:
  `_state` (`run_status.py:89-95`) shows `interrupted at <text>` from the last
  `Run: interrupted — <text>` line.

## Options

| Problem | Option | Cost | Rules out |
|---|---|---|---|
| Status counts | Read the ledger in order: a task's latest line decides, and an answer clears the blocks written before it; count `R<m>` tasks apart | A small change to `read_ledger`, with tests | Nothing |
| Hook in the launcher's session | A: the main session's Stop skips a checkout that holds a run's heartbeat, with one line saying why | A stat in the hook | Nothing: the run's agents get their own SubagentStop checks, and `stop_checks.py tests` still runs before main |
| | B: use `CLAUDE_PROJECT_DIR` for Stop | One line | Native and Subagents builds in a worktree: their checks would look at the main checkout |
| | C: only the launcher rule (never `cd`) | Skill text | Nothing, but a single slip blocks the user's turns again |
| Hook cache | A: cache only passes in the Stop slot, like the test slot | Failing checks rerun at each Stop until they pass | Nothing |
| | B: hash the build output into the key | Hashing `target/` (gigabytes) at every Stop | Too slow for the hook's budget |
| | C: keep caching failures, with a "rerun" flag | A new command for the user to learn | The stale failure still blocks first |
| Temporary worktree | A: a rule in `do`'s Worktrees: a check tree gets its own build output (Rust `CARGO_TARGET_DIR`) and is removed; and execute says commits were checked when made, so nobody re-checks them in another tree | Skill text | Nothing |
| | B: a recipe field naming the build-output variable | New config across recipes | Nothing; but more than the problem needs |
| Usage limit | A: a `StopFailure` hook writes `Run: interrupted — usage limit: <message>` into the ledger of the run whose worktree the failing turn ran in; the launcher, on the failed notification, schedules a resume with `CronCreate` at the reset time | A new hook script and a spike: does it fire for a subagent, with which `cwd` and `agent_id` | Nothing |
| | B: only the launcher records the reason, when the failed notification reaches it | Skill text | A weekly limit: the launcher can't take a turn either until the reset, so nothing gets recorded until then |
