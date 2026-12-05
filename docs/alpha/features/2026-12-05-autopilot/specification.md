# Autopilot: build a plan to the end, ask only then

Date: 2026-12-05
Status: approved by the user on 2026-12-05
Serves: R8 (the full track) in docs/specification.md, as new rows R8.7 and R8.8; docs/alpha/specification.md lists no requirements yet (`/alpha:update requirements` adds them)
Research: research.md · Plan: plan.md

## Why

The user wants to hand alpha a plan and walk away. Today `/alpha:execute` runs in the user's session, occupies it until the end, and still stops for four kinds of action, so a long build waits on the user mid-run. Autopilot builds the whole plan in the background, turns every question it can't settle into a recorded provisional choice, asks only when the run is done, and reworks the build from the answers until it is what the user wants.

## Requirements

<!-- rumdl-disable MD013 -->

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| F1 | `/alpha:autopilot [plan file or folder]` launches one background orchestrator and gives the session back. | Given the autopilot skill, then it runs `do`'s project check; resolves its input (a full-track folder, a `plan.md`, any other plan file, or nothing for the newest folder whose plan isn't built); refuses when that folder's ledger changed in the last 15 minutes; sets an approved plan's Status mode to `built by autopilot`; gives the run its own worktree: one background general-purpose subagent with `isolation: "worktree"`, whose first step is `git switch -c autopilot/<slug> <base>`, `<base>` the session's HEAD (`autopilot/<slug>-<n>` when the branch exists), so the user's checkout and branch stay untouched; warns outside auto mode that permission prompts can stall the run; dispatches exactly one background general-purpose subagent whose brief says to read `${CLAUDE_PLUGIN_ROOT}/skills/execute/SKILL.md` and run its Autopilot mode, that it can't ask the user, and that it waits for every subagent's completion before going on. | `tests/unit/test_full_track.py::test_R8_7_autopilot_launches_one_background_orchestrator` (unit) |
| F2 | Execute's Autopilot mode builds every task without stopping and queues what only the user can decide. | Given the execute skill's Autopilot mode, then it runs the Subagents loop (one task at a time, a fresh implementer, a reviewer running `review-change` whose brief includes tests weakened, skipped or edited to pass, at most five fix rounds); the orchestrator writes no code and re-runs each task's tests itself; none of the four stops is performed or asked about: each becomes a `Q<n>: Task <N>: <question> — provisional: <what was built> — affects: <tasks and commits>` line or a `Task <N>: blocked — <why>` line and the run goes on; a ruling that changes what the spec says gets built, and a finding on a risk path the fix check leaves open, are Questions too; a task still failing after five fix rounds is `blocked`, and each task consuming its Interfaces is skipped with a `blocked` line; it ends with execute's sections 4 and 5 (one review and one fix check per run) and a report listing every Ruling, open Question and blocked line, and leaves the ledger in place. | `tests/unit/test_full_track.py::test_R8_7_autopilot_mode_never_stops_and_queues_questions` (unit) |
| F3 | A plan that isn't an approved alpha `plan.md` is converted without asking. | Given an alpha folder or `plan.md` whose Status is draft, then launching autopilot on it approves it in place (Status `approved by the user on <date>, built by autopilot`) and nothing is converted. Given any other source, then the orchestrator creates `docs/alpha/<features\|bug-fixes\|refactorings\|perf>/<YYYY-MM-DD>-<slug>/` by playbook, copies the source in as `source.md` (the authority in place of a spec), writes `plan.md` in the plan skill's shape with `Status: converted from <source> by autopilot on <date>`, writes each conversion choice as a Ruling and each guess about what to build as a Question; an empty or unreadable source stops it with the reason in its report. | `tests/unit/test_full_track.py::test_R8_7_autopilot_converts_a_foreign_plan` (unit) |
| F4 | The questions come at the end, in one round, from the ledger. | Given the autopilot skill after its orchestrator finishes, then it reads the ledger, not only the report; asks every open `Q<n>:` line (one with no `Q<n>: answered` line) in one round (at most four per `AskUserQuestion` dialog, each with its provisional choice as the recommended option); lists the blocked tasks and what the fix check left open; and, when the orchestrator reports its review wasn't recorded, says that a session started in the worktree runs the principles-reviewer. | `tests/unit/test_full_track.py::test_R8_8_autopilot_asks_only_at_the_end` (unit) |
| F5 | The user's answers drive a rework run until the build is what they want. | Given answers, then the launcher writes `Q<n>: answered — <answer> — kept \| rework` per question in the run's ledger, an answer that changes what the product does being a `rework` one that the orchestrator records through the `decision` skill on the run's branch; it continues the same orchestrator with `SendMessage` (a new one on the next `autopilot/<slug>-<n>` branch, the old ledger's text in its brief, when it can't be reached), which plans each `rework` answer as tasks `R<m>` in the plan skill's task shape under `## Rework <n>` in `plan.md`, commits them as a `docs` commit, builds them (`Task R<m>: complete` lines) and runs execute's section 5 once; the loop ends when no question is open and nothing is blocked, or the user says done, and only then does the launcher delete the ledger; autopilot never pushes, opens a pull request or merges. | `tests/unit/test_full_track.py::test_R8_8_answers_drive_a_rework_run` (unit) |
| F6 | `/alpha:plan` offers Autopilot as a third way to build. | Given the plan skill, then its approval asks for **Native**, **Subagents** or **Autopilot**; Autopilot hands off to `/alpha:autopilot` with the folder; the plan's Status names `built by autopilot`. | `tests/unit/test_full_track.py::test_R8_4_plan_has_interfaces_expected_output_and_review_focus` (unit, extended) |
| F7 | A paused or picked-up autopilot run resumes through autopilot. | Given Session pickup and Pause, then a ledger whose plan's Status says `by autopilot` (built or converted) goes to `/alpha:autopilot` with its folder, any other ledger to `/alpha:execute`. | `tests/unit/test_do_skill.py::test_pause_and_pickup_share_the_resume_note` (unit, extended) |
| F8 | The docs name autopilot wherever they name the full track. | Given a generated project, then CONTRIBUTING.md's full-track line names `/alpha:autopilot`; `docs/specification.md`'s skills table lists `autopilot`, R8.7 and R8.8 are added, and README.md and CLAUDE.md name it. | `tests/unit/test_render_docs.py::test_R8_3_the_docs_name_both_tracks` (unit, extended) |
| F9 | Autopilot credits superpowers like the rest of the full track. | Given the autopilot skill, then its header carries superpowers' MIT credit in full and every principle it names exists in the kit. | `tests/unit/test_full_track.py::test_full_track_credits_superpowers_with_the_full_license`, `::test_principles_the_full_track_names_exist_in_the_kit` (unit, `FULL_TRACK` gains `autopilot`) |
| F10 | A review run two layers deep records its note. | Given autopilot run on a one-task plan in a scratch project made by `bin/alpha apply`, when the orchestrator runs the principles-reviewer, then `git notes --ref=alpha-review show HEAD^{tree}` holds the result; if it doesn't, F4's fallback is the path and the spec records that. | Manual, first plan task, output pasted in the ledger |

<!-- rumdl-enable MD013 -->

## Design

**The run.** `/alpha:autopilot` (the launcher, in the user's session) checks the project, resolves the input, picks the checkout, and dispatches one background general-purpose subagent, the orchestrator. The orchestrator reads `skills/execute/SKILL.md` and runs its Autopilot mode: convert the source when needed (F3), build task by task with an implementer and a reviewer per task (F2), bring the spec and plan in line and run the principles review and its fix check (execute's sections 4 and 5), and hand back its report. Every user-only decision becomes a Question, so the end-of-run round holds all of them: what to build, a spec change, an action it may not take, a risk-path finding to accept or fix. The launcher is notified, reads the ledger, asks the questions (F4), writes the answers to the run's ledger, and continues the orchestrator, which turns them into rework tasks and spec decisions (F5). Subagents two layers below the session are allowed by Claude Code (up to three) and never get `AskUserQuestion`, so the orchestrator can't block on the user (research.md, sections 2 and 3).

**The data.** The ledger `.claude/alpha/notes/<slug>/progress.md` keeps its shape and gains three line types: `Q<n>: Task <N>: <question> — provisional: <what was built> — affects: <tasks and commits>`, `Q<n>: answered — <answer> — kept | rework` (written by the launcher; a question without one is open), and `Task <N>: blocked — <why>`. The ledger lives across rework rounds: the orchestrator never deletes it, the launcher does when the loop ends. A Ruling is a reversible call the orchestrator owns; a Question is a call only the user can make (product behavior, an action it may not take), built on provisionally; both are listed at the end, and the `affects` part tells the rework run what to redo. Rework tasks are `R1`, `R2`, … in the plan skill's task shape under `## Rework <n>` in `plan.md`, planned and committed by the orchestrator, completed with `Task R<m>: complete`, so a resumed run finds the first one without that line. The plan's Status gains `built by autopilot` and, for a converted plan, `converted from <source> by autopilot on <date>`; launching autopilot on a file is the user's approval of that file; a draft alpha plan is approved in place, not converted.

**Where the code goes.**

- `skills/autopilot/SKILL.md`, new: the launcher, the questions round and the rework loop.
- `skills/execute/SKILL.md`: a third mode, **Autopilot**, beside Native and Subagents; section 1 accepts a converted plan in this mode; the reply in this mode is the report the launcher reads. Native and Subagents don't change.
- `skills/plan/SKILL.md`, section 4: the third choice and the hand-off to `/alpha:autopilot`.
- `skills/do/playbooks/session-pickup.md` and `pause.md`: route an autopilot ledger to `/alpha:autopilot`.
- `docs/specification.md` (skills table, R8.7, R8.8, the full-track paragraph), `README.md`, `CLAUDE.md`, `src/alpha/render/docs.py` (the generated CONTRIBUTING line) and the tests in the Requirements table.

No new agent file, no new CLI command and no Python logic beyond the rendered docs line.

**What changes for callers.** `/alpha:plan` asks one more option; `/alpha:execute` with Native or Subagents behaves as today; generated projects' CONTRIBUTING.md names autopilot after `/alpha:update`.

**Failure paths.**

- Session closed, orchestrator killed, or its context compacted: the ledger and `git log` survive; `/alpha:autopilot <folder>` resumes at the first task without a `complete` line. A ledger changed in the last 15 minutes makes the launcher refuse ("a run looks live"), since two orchestrators on one ledger would corrupt it; it can't see a run in another session, so this is a heuristic.
- The checkout: the run gets its own worktree from the Agent tool's `isolation: "worktree"`. The hooks find the project from the cwd in their input (`project-files/hooks/_common.py:170-178`), and in an isolated subagent that is its worktree: the post-edit lint and the SubagentStop checks acted on the worktree's file, and the subagents it spawned started in the same worktree (research.md section 3, spike 2). The worktree starts from the default branch, so the orchestrator first switches to `autopilot/<slug>` at `<base>`. The ledger lives in the worktree; the launcher finds it with `git worktree list`. Claude Code sweeps leftover agent worktrees after `cleanupPeriodDays`; the commits stay on the branch, and the reply says to open the pull request before then.
- Permission prompts: outside auto mode the launcher warns at the start that a background prompt waits for the user and can stall the run; it changes no settings.
- Forbidden actions (push, merge, deploy, deleting data, a security-sensitive change, any side effect outside the checkout): never performed; a Question or a blocked line.
- A task still failing after five fix rounds, or a hook that keeps refusing: `blocked`, its dependents skipped, the run goes on; its commits stay and the report names what's missing.
- Fake passes: the orchestrator re-runs the task's tests and reads its diff before `complete`; the reviewer looks for weakened tests.
- The review record doesn't fire two layers deep: the orchestrator sees no note on HEAD's tree after its reviewer returns, skips the fixes and the fix check and reports `Review: not recorded`; this checkout can't review the worktree's tree, so the launcher says a session started in the worktree runs the principles-reviewer (F4, F10). Plan task 1 found the record does fire two layers deep.
- A vague source: a best-guess plan with every guess as a Question; only an empty or unreadable source stops it.
- Cost: five fix rounds per task, one review and one fix check per run, one rework run per round of answers; no budget cap.

## Decisions

- Approach 1 of research.md section 4: a launcher command and a background orchestrator subagent running a mode of execute. Option 2 (an execute mode in the current session) occupies that session; option 3 (headless `claude -p`) needs an unattended permission setup, has no finish signal and is hard to test (the user's call).
- Input is any plan file; a foreign one is converted without asking (the user's call).
- One task at a time, no parallel waves: superpowers forbids parallel implementers, Cursor's 20-agent swarm got the throughput of 1 to 3, and alpha already chose this because one ledger can't track parallel tasks (research.md 5.1, 5.4; Claude's call, confirmed by the user).
- Questions and blocked tasks are ledger lines, rework tasks live in `plan.md`: no new state file (Claude's call, confirmed).
- Each run gets its own worktree, on a new branch `autopilot/<slug>`, so the user keeps working in their checkout (the user's call, 2026-12-05, after the build). An earlier version used the session's own checkout, on the guess that the hooks would check the wrong tree in a worktree; spike 2 showed they follow an isolated subagent's worktree, and so do its subagents.
- A rework continues the same orchestrator with `SendMessage`, keeping its worktree and ledger; a new orchestrator, when the old one can't be reached, starts the next `autopilot/<slug>-<n>` branch from the newest one, since git won't check out one branch in two worktrees. An isolated agent can't read outside its worktree (spike 2), so the launcher puts the old ledger's text, and a source file's text, in the brief, then deletes the old ledger's folder so one ledger names the plan (Claude's call, from the fix check).
- The launcher checks for a live run before it commits the `built by autopilot` Status, so a refused launch commits nothing (Claude's call, from the fix check's note).
- Each run, first or rework, runs execute's section 5 once: one review and one fix check; "never a third review" holds per run (Claude's call).
- Questions have ids `Q<n>` and an `answered` line; the launcher writes the answers, the orchestrator the spec decisions, the orchestrator plans and builds the rework tasks in full task shape (Claude's call).
- A draft alpha plan is approved in place by launching autopilot on it, not converted (Claude's call).
- The live-run guard is a 15-minute ledger age (Claude's call, confirmed).
- No new agent file: a general-purpose subagent that reads the execute skill (`smallest-change`; Claude's call, confirmed).
- The orchestrator runs on the chat's model, as `do`'s section 3 says (Claude's call).
- Plan task 1 (2026-12-05): a principles-reviewer two layers deep records its note (`git notes --ref=alpha-review show HEAD^{tree}` held kind `review` for tree `aea7c51`); the orchestrator runs section 5.

## Out of scope

- Parallel tasks in worktrees, and best-of-N attempts on one task.
- A headless or cloud run that survives closing the session; a phone or desktop notification when the run ends.
- A token or money budget cap.
- Changing the user's permission settings to make a run unattended.
- Autopilot from a bare description with no plan: that is `/alpha:brainstorm`, then `/alpha:plan`.
