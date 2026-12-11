# Autopilot run resilience

Date: 2026-12-11
Status: approved by the user on 2026-12-11
Serves: R8.7, R8.8, R8.11, R12.6 and R13.1 in docs/specification.md
Research: research.md · Plan: plan.md

## Why

An autopilot run on a 13-task Rust plan (alpha 2.8.0) stopped, made the user
rescue it, or misled them: it died silently on a usage limit, a temporary
worktree broke its build, alpha's Stop hook blocked the user's own turns on
the orchestrator's work in progress, the hook's cache replayed a failure
already fixed, and `alpha status --run` reported 13 blocked tasks out of 14
long after the block was answered. The plan-time tool check, the run needs
and the denial rule that kept the run from starting were built on 2026-12-10
(`docs/alpha/features/2026-12-10-autopilot-run-needs/`); this change fixes
the rest, so a run gets to its last task with only the questions asked at
plan approval, and a stop it can't avoid is recorded and resumed.

## Requirements

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| F1 | A `Task <N>: blocked` line stops counting once a later line supersedes it. | Given a ledger with `Task 1: blocked`, `Task 2` to `Task 13: blocked`, then `Q1: answered — … — kept`, then `Task 1` to `Task 5: complete`, when `alpha status --run` reads it, then it prints `Tasks: 5 of 13 complete` with no blocked count and no `Blocked:` list; given a `Task 6: blocked` line after the `Q1: answered` line, then it prints `, 1 blocked` and lists Task 6. | `tests/unit/test_run_status.py::test_R8_11_answered_or_complete_supersedes_blocked` (unit) |
| F2 | Rework tasks are counted apart from the plan's tasks. | Given a plan with `## Task 1` to `## Task 13` and `## Task R1` under `## Rework 1`, and a ledger with Tasks 1 to 13 complete, when `alpha status --run` reads it, then it prints `Tasks: 13 of 13 complete` and `Rework: 0 of 1 complete`, and `Current: Task R1: <name>`; given a plan with no rework task, then it prints no `Rework:` line. | `tests/unit/test_run_status.py::test_R8_11_rework_tasks_counted_apart` (unit) |
| F3 | The main session's Stop hook doesn't check a checkout that holds an autopilot run's heartbeat, and says so. | Given a checkout with `.claude/alpha/notes/heartbeat` and an uncommitted source file that fails the component's lint, when the `Stop` hook runs there, then it exits 0 without blocking and prints one line naming the checkout and the run's slug and saying to read the run with `alpha status --run` or `git -C`, not `cd`; when the `SubagentStop` hook runs there for the orchestrator (its `agent_id` is the heartbeat's `orchestrator: <id>`), then it runs the main session's Stop checks (component commands and the untracked-dependency-folder problem included) on every file the worktree changed, not only the orchestrator's own edits, and blocks on that lint failure; after three blocks it lets the orchestrator stop with `alpha: the run's orchestrator still fails its checks after 3 attempts, so it stopped. Nothing checks this worktree at Stop while the run's heartbeat is there, and before main the merge guard asks only for a review and a test pass, so fix them in this worktree before the run ends:` and the problems; for any other agent that edited that file, it blocks as before. (approved by the user on 2026-12-11) | `tests/integration/hooks/test_stop_checks.py::test_R13_1_stop_skips_a_run_worktree` (integration); `tests/integration/hooks/test_stop_checks.py::test_R13_1_the_orchestrator_gives_up_without_a_later_check` (integration) |
| F4 | The Stop hook remembers a component's checks only when they passed. | Given a component whose lint fails, when the Stop hook runs, then fixes the failure outside the hashed files (the command's outcome changes, no tracked file changes) and runs again, then the second run runs the lint and passes, with no `[cached` marker; given a passing lint, then the next run with no file change reuses the result. | `tests/integration/hooks/test_stop_checks.py::test_R13_1_failures_are_not_cached` (integration) |
| F5 | A `StopFailure` hook records why the orchestrator's turn ended on an API error. | Given a worktree of the repository (whichever checkout the hook's `cwd` is in) whose heartbeat says `orchestrator: abc` and a ledger whose last `Run:` line isn't `interrupted`, when `stop_failure.py` gets `agent_id: abc`, `error: rate_limit` and a message containing `You've hit your weekly limit · resets Mon 12:00am`, then the ledger gains `Run: interrupted — usage limit, resets Mon 12:00am`; given an error text with no reset time (none follows `resets`, or the text after it holds no digit, as in `The upstream connection resets.`), then it gains `Run: interrupted — API error <error>: <error_details or message>`, without the `: …` part when both are empty; given no worktree whose heartbeat names that `agent_id`, no `agent_id`, no ledger, or a last `Run:` line already `interrupted`, then the ledger is unchanged; in every case it exits 0. (approved by the user on 2026-12-11) | `tests/integration/hooks/test_stop_failure.py::test_R8_7_api_error_interrupts_the_run` (integration) |
| F6 | alpha's hooks table runs `stop_failure.py` on `StopFailure`, and uninstall, `hooks on` and purge handle it like the other entries. | Given `alpha_hooks()`, then it has a `StopFailure` entry running `stop_failure.py`; given an installed project, when `alpha uninstall` runs, then the entry is gone, and when `alpha hooks on` runs, then it is back. | `tests/unit/test_render_settings.py::test_R8_7_stop_failure_hook_registered` (unit) |
| F7 | The launcher reads a run's state only with `alpha status --run` and `git -C <worktree>`, never by `cd`-ing into the worktree. | Given the autopilot skill, then section 2 says to read the run with `alpha status --run` and `git -C <worktree>`, never `cd`, and why: a `cd` stays in the session and its hooks follow it. | `tests/unit/test_full_track.py::test_R8_7_launcher_never_cds_into_the_run` (unit) |
| F8 | After a usage-limit stop, the launcher schedules the resume, records the stop when the hook couldn't, and doesn't count it as a stuck step. | Given the autopilot skill, then section 3 step 1 says: with a reset time on the ledger's `Run: interrupted — usage limit, resets <time>` line or in the failed notification, resume at once when that time has passed (the launcher's own turn may come only after the reset), else schedule a one-shot `CronCreate` a few minutes after it with `/alpha:autopilot <folder>` and tell the user it fires only while this session is open; with none, tell the user to run `/alpha:autopilot` after the reset, or once the error has cleared; that branch runs only on the orchestrator's failed notification, and a later `/alpha:autopilot` resumes, an `API error` line included, only a usage-limit line whose time hasn't passed scheduling again; a run whose `State:` is `interrupted` is resumed though no task is left; when the orchestrator's failed notification names an API error and the ledger has no `Run: interrupted` line after it, write that line first; and usage-limit and API-error interruptions don't count toward the three resumes interrupted at the same step. (approved by the user on 2026-12-11) | `tests/unit/test_full_track.py::test_R8_8_launcher_resumes_after_a_usage_limit` (unit) |
| F9 | A checkpoint doesn't re-check earlier commits in another tree, and any throwaway check tree has its own build output and is removed. | Given the execute skill, then its Checkpoints paragraph says each task's commit was checked when it was made, so a checkpoint doesn't check earlier commits again in a separate tree; given `do`'s section 3 **Worktrees.**, then it says a throwaway worktree for checking one commit goes in a temporary folder with its own build output (`CARGO_TARGET_DIR=<tree>/target`, `UV_PROJECT_ENVIRONMENT=<tree>/.venv`), never shares a build folder with another checkout, and is removed with `git worktree remove --force` when the check ends. (approved by the user on 2026-12-11) | `tests/unit/test_full_track.py::test_R8_5_checks_never_share_a_build_folder` (unit) |
| F10 | Every answered block resumes the run, and the launcher reads blocks the way `alpha status --run` does. | Given the autopilot skill, then section 4 step 1 says an instruction about a blocked task is written as `Q<n>: answered — <instruction> — rework`, numbered after the ledger's last `Q<n>`; section 4 step 2 continues the orchestrator for any round that answered a blocked task, as for a `rework` line; and sections 1, 3 and 4's loop end take the open questions and the blocked tasks from `alpha status --run`'s `Open questions:` and `Blocked:` lines, not from reading the ledger by hand. | `tests/unit/test_full_track.py::test_R8_8_answered_blocks_resume_the_run` (unit) |

## Design

### The ledger and the status (F1, F2)

`read_ledger` (`src/alpha/run_status.py:59`) walks the ledger's lines in
order; the ledger is append-only, so position is time. `Task <N>: complete`
removes `<N>` from the blocked set, `Task <N>: blocked — <why>` puts it in
with the newest reason, and `Q<n>: answered` clears every block written
before it: an answer resumes the run, which rebuilds what was blocked and
writes a fresh `blocked` line for a task still blocked. `Ledger.blocked`
keeps its type, `dict[str, str]`, holding only the tasks blocked now.

`describe` splits the tasks `plan_tasks` reads into plan tasks (numeric IDs)
and rework tasks (`R<m>`). `Tasks:` counts the plan's tasks; `Rework: <done>
of <total> complete` follows only when the plan has rework tasks. `Current:`
is the first open plan task, else the first open rework task. `State:` is
unchanged: it already prints `interrupted at <text>` from the last
`Run: interrupted — <text>` line, so a usage-limit stop reads
`State: interrupted at usage limit, resets Mon 12:00am`.

### The hooks (F3 to F6)

**The Stop hook in a run's worktree.** `project_root`
(`project-files/hooks/_common.py:170`) takes the hook input's `cwd` first on
purpose: it is how the hooks follow a session EnterWorktree moved into a
worktree, since `CLAUDE_PROJECT_DIR` stays at the folder the session started
in. A `cd` the session keeps looks the same, so the fix is in what the hook
does with a run's worktree, not in how it finds the root. In
`stop_checks.py`'s `main`, for a `Stop` event (never `SubagentStop`), a
checkout with `.claude/alpha/notes/heartbeat` gets no checks: the hook prints
`alpha: <checkout> is the worktree of autopilot run <slug>; the run's agents
check their own work there. Read it with alpha status --run or git -C, not
cd.` without blocking, `<slug>` the folder of the newest ledger beside the
heartbeat (or `unknown` when none). The net that Stop was for moves to the orchestrator: `subagent_stop` tells a subagent
that gives up after three blocks that "the main session's Stop still checks
them", and in a run's worktree the orchestrator is that session. So when the
`SubagentStop` agent is the heartbeat's orchestrator, `subagent_stop` takes
every file the worktree changed since its base as the agent's own, instead of
the files `_common.agent_files` recorded, and runs the main Stop's checks on
them: both take their problems from one function, `stop_problems`, component
commands and the untracked-dependency-folder problem included, since a failing
type check names no file and the other agents' file-filtered checks without
commands could never block on it. Its closing line says `The run's worktree
changed <files>. Fix them; you are this run's main session.`, and after three
blocks it lets the orchestrator stop with the F3 message, which says that
nothing checks the worktree at Stop while the heartbeat is there; other
agents keep today's rule and message. The merge guard and `stop_checks.py tests` are unchanged; the launcher deletes the
heartbeat when its loop ends, which brings the Stop checks back.

**The cache.** `command_problems` (`stop_checks.py:407`) stores a result only
when it has no problems, for the Stop slot as for the test slot, and reuses
a component's cached entry only when it is a pass, so a failure an older kit
cached reruns; its docstring gives the reason for both: a failure can come from outside the
files the key hashes, such as a service that was down or a stale build
folder. The repository checks' cache (`repo_check_problems`) runs tools that
read only files and stays as it is.

**`project-files/hooks/stop_failure.py`.** A new hook script, stdlib only like
the others, using `_common.project_root` and `_common.read_input`. It finds
the run by the input's `agent_id`: among the worktrees `git worktree list
--porcelain` names from the hook's `cwd` (so it doesn't matter which checkout
Claude Code reports), the one whose `.claude/alpha/notes/heartbeat` says
`orchestrator: <agent_id>`. It acts only when one does and its newest ledger
(`.claude/alpha/notes/*/progress.md`, by modification time, as
`run_status.find_run` picks it) has no `Run: interrupted` as its last `Run:`
line. It appends one line, reading and writing the ledger as UTF-8:
`Run: interrupted — usage limit, resets <time>` when `last_assistant_message`
or `error_details` contains `resets <time>` (the text after the word `resets`
up to a `·` or the line's end, trimmed, taken only when it holds a digit, as
Claude Code's reset times do), else `Run: interrupted — API error <error>:
<error_details, else last_assistant_message>`, the details collapsed to one
line, since the status reads the ledger line by line, and the `: …` part
dropped when both are empty. It always exits 0; Claude Code ignores this event's
exit code and output. `alpha_hooks()` (`src/alpha/render/claude_settings.py`)
gains `"StopFailure": [_entry(_hook("stop_failure.py"))]` with no matcher, so
every error type is recorded.

### The skills (F7 to F9)

- `skills/autopilot/SKILL.md` section 2, last paragraph: read the run only
  with `alpha status --run` and `git -C <worktree>`, never by `cd`-ing into
  it, because a `cd` stays in this session and its hooks follow it.
- Section 3 step 1: the usage-limit resume (at once when the reset has
  passed, else scheduled), the fallback line and the stuck-step exception, as
  F8 says. The schedule-or-tell branch runs only on the orchestrator's failed
  notification; a later `/alpha:autopilot` resumes, and section 1 resumes a
  run whose `State:` is `interrupted` though no task is left, such as a stop
  in the final review.
- Section 4: a blocked-task instruction gets its own `Q<n>: answered … —
  rework` line, any round that answered a blocked task continues the
  orchestrator, and sections 1, 3 and 4 take open questions and blocked tasks
  from `alpha status --run` (F10), so the launcher and the status agree. The scheduled prompt is
  `/alpha:autopilot <folder>`, which resumes through the normal path
  (`SendMessage` to the same orchestrator).
- `skills/execute/SKILL.md` Checkpoints paragraph: each task's commit was
  checked when it was made (Native step 3), so a checkpoint doesn't check
  earlier commits again in a separate tree.
- `skills/do/SKILL.md` section 3 **Worktrees.**: the throwaway check tree
  rule, as F9 says, its temporary folder made with `mktemp -d`. TypeScript needs no variable: `node_modules` lives in the
  tree.
- `docs/specification.md`: R8.7, R8.8, R8.11 and R13.1's acceptance checks
  gain these behaviors, with F1 to F10's tests; R12.6's list of hooks gains
  `StopFailure`; the hooks listing names
  `stop_failure.py`. README's autopilot paragraph mentions the scheduled
  resume.

### Failure paths

- `stop_failure.py` writes nothing when there's no heartbeat or ledger, the
  turn isn't the orchestrator's, or the stop is already recorded; when it
  can't write, it gives up silently, and `alpha status --run` still reports
  the run `stopped` after 20 quiet minutes.
- No reset time in the error: the `API error` form, and the launcher tells
  the user to resume after the reset, or once the error has cleared, instead
  of scheduling.
- No `CronCreate`, or the session closes before it fires: the ledger holds the
  stop, and `/alpha:autopilot` resumes from it.
- A heartbeat left behind by a launcher that died: the Stop hook keeps
  skipping that worktree and says so at every turn, naming the run; it goes
  when the loop ends or the user removes the worktree. The merge guard still
  needs the tests before main.
- A failing component check reruns at every Stop until it passes: slower
  turns while it fails, within the hook's time limit, still capped by the
  three-blocks rule.

## Decisions

- Built from the user's request of 2026-12-11; items 1, 2, 4, the push in
  item 10 and the independent-task part of item 3 were built on 2026-12-10,
  and the side-branch stacking in item 3 was turned down then (user's call).
- Every area takes the recommended approach (user's call, 2026-12-11): ledger
  read in order; the main session's Stop skips a run's worktree, plus the
  no-`cd` rule; the cache keeps only passes; a `StopFailure` hook records the
  stop and the launcher schedules the resume; isolated check trees.
- Skip while the heartbeat exists, not only while the run is live, so a run
  stopped by a usage limit with half-written files doesn't block the user
  either (my call; the user accepted it with the recommended option).
- `project_root` keeps preferring `cwd`: `CLAUDE_PROJECT_DIR` would point the
  hooks of a Native or Subagents build in a worktree at the main checkout
  (my call, from the docs in research.md).
- `stop_failure.py` acts only on the orchestrator's own turn: a subagent's
  failure while the orchestrator lives is the orchestrator's to handle, and
  marking that run interrupted would let the launcher start a second
  orchestrator on the same ledger (my call; the user confirmed the section).
- An answer clears every block before it, rather than tying blocks to
  questions: a `blocked` line doesn't name its question, and a task still
  blocked after the resume gets a fresh line (my call; confirmed).
- Hashing the build output into the cache key was rejected: hashing `target/`
  at every Stop is far over the hook's budget (my call).
- A recipe field for the build-output variable was rejected for skill text
  naming the two stacks that have one: smallest complete change (my call).
- Usage-limit and API-error interruptions don't count toward the three stuck
  resumes: they aren't the step's fault (my call; confirmed).
- Builder check, settled by the user's "approve the fixes with the
  recommendations" (2026-12-11): the launcher resumes at once when the reset
  has passed and schedules only when it hasn't, since during an account-wide
  limit its own turn may come only after the reset; every answered block
  resumes the run and the launcher reads blocks from `alpha status --run`
  (F10), so F1's "an answer clears the blocks before it" holds; the hook finds
  the run by `agent_id` across worktrees, so its `cwd` doesn't matter; the
  orchestrator's SubagentStop checks every changed file of its worktree, the
  net the main session's Stop gave; an older Claude Code that rejects the
  unknown `StopFailure` key is an accepted risk, as alpha's other hook events
  carry the same one.
- Verified by Task 4's spike (`claude -p` 2.1.345, a custom agent on a model
  that doesn't exist): `StopFailure` fires for a foreground custom agent's
  turn, with its `agent_id`, `agent_type`, the session's `cwd` and `error`, so
  `stop_failure.py`, its table entry, F5 and F6 are built. Whether it fires
  for a background agent's turn is still unverified, so F8's launcher
  fallback, which writes the line when the hook didn't, stays.
- After three blocks the orchestrator's SubagentStop lets it stop with its
  own message, saying that nothing checks the worktree at Stop while the
  heartbeat is there and that before main the merge guard asks only for a
  review and a test pass: the subagents' message promised a Stop check that
  no longer runs there. Its checks are the main Stop's, component commands
  and the untracked-dependency-folder problem included, since a failing type
  check names no file and the file-filtered checks could never block on it
  (build ruling, Q1; approved by the user on 2026-12-11).
- A reset time is the text after `resets` only when it holds a digit (`3pm`,
  `Mon 12:00am`): `The upstream connection resets.` gives the API-error
  form, so the launcher never schedules on a junk time; the `: <details>`
  part is dropped when neither `error_details` nor a message is there (build
  ruling, Q2; approved by the user on 2026-12-11).
- The launcher's schedule-or-tell branch runs only on the orchestrator's
  failed notification; a later `/alpha:autopilot`, the user's or the
  scheduled one, resumes, an `API error` line included, and only a
  usage-limit line whose time hasn't passed schedules again; a run whose
  `State:` is `interrupted` with no task left is resumed too; with no reset
  time the user is told to resume after the reset or once the error has
  cleared: otherwise a no-time API-error stop looped on telling the user,
  and a stop in the final review started a fresh orchestrator (build ruling,
  Q3; approved by the user on 2026-12-11).
- A throwaway check tree is removed with `git worktree remove --force`: a
  plain remove refuses a tree with a rewritten lockfile or test artifacts,
  and the tree holds nothing to keep (build ruling, Q4; approved by the user
  on 2026-12-11).

## Out of scope

- Stacking later tasks on a blocked task's wip commit (turned down on
  2026-12-10).
- Recording a usage-limit stop of the user's own session or of a Native or
  Subagents build: no heartbeat, no run to record it in.
- Resuming without the session open (launchd, cloud scheduled tasks).
- Changing how `project_root` finds the root, or the SubagentStop checks of
  agents other than a run's orchestrator.
