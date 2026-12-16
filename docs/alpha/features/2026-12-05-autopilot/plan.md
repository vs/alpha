# Autopilot: build a plan to the end, ask only then: plan

Status: approved by the user on 2026-12-05, built native
Spec: specification.md · Research: research.md

Add `/alpha:autopilot`, a launcher skill that starts one background orchestrator subagent running a new **Autopilot** mode of `/alpha:execute`, asks the queued questions when it finishes, and launches rework runs from the answers. Task 1 checks the one premise the research couldn't confirm (a review two layers deep records its note) and fixes which review path the later tasks write. Task 2 adds the mode to execute; task 3 adds the launcher, which consumes task 2's ledger lines and report; task 4 routes `/alpha:plan`, Session pickup and Pause to it; task 5 names it in the docs. Each task depends on the ones before it.

## Global constraints

- Ledger: `.claude/alpha/notes/<slug>/progress.md`; new lines exactly `Q<n>: Task <N>: <question> — provisional: <what was built> — affects: <tasks and commits>`, `Q<n>: answered — <answer> — kept | rework`, `Task <N>: blocked — <why>`, `Task R<m>: complete (...)` in the shape of `Task <N>: complete`, and `Review: not recorded`.
- Plan Status strings: `approved by the user on <date>, built by autopilot`; `converted from <source> by autopilot on <date>`.
- Rework tasks: `R1`, `R2`, … in the plan skill's task shape under `## Rework <n>` in `plan.md`.
- Live-run guard: the ledger changed in the last 15 minutes.
- At most four questions per `AskUserQuestion` dialog; five fix rounds per task; one review and one fix check per run.
- Autopilot never pushes, opens a pull request or merges.
- Every SKILL.md stays at most 150 lines (`tests/unit/test_skills.py::test_docs_stay_short`); the CLI is called only as `"${CLAUDE_PLUGIN_ROOT}/bin/alpha"`; principles are named as (`id`) with ids from `defaults/defaults.toml`.
- New skill files carry superpowers' MIT credit verbatim, as `skills/execute/SKILL.md` lines 6-28 do.
- Commits: `feat(alpha)` for skill changes, `docs(spec)` for spec-only changes, subject at most 50 chars, by the commit skill.
- Tests: `uv run pytest tests/unit/test_full_track.py tests/unit/test_skills.py tests/unit/test_do_skill.py tests/unit/test_render_docs.py -q`; checks `mise run check`.

## Review Focus

1. The user runs `/alpha:autopilot` twice in a row while the first run is going: they expect the second to refuse, not start a second orchestrator on the same ledger. Test: task 3, `test_R8_7_autopilot_launches_one_background_orchestrator` (asserts the 15-minute refusal).
2. A paused autopilot run is picked up in a new session: the user expects it to resume through `/alpha:autopilot`, not `/alpha:execute`, which would ask nothing at the end and delete the ledger. Test: task 4, `test_pause_and_pickup_share_the_resume_note`.
3. The orchestrator finishes with questions and the user's session was closed: the user expects `/alpha:autopilot <folder>` to find the open questions in the ledger and ask them, not rebuild. Test: task 3, `test_R8_8_autopilot_asks_only_at_the_end` (asserts a ledger with every task complete and open questions goes straight to the questions).
4. A forbidden action (a push, a deploy) comes up mid-plan: the user expects it never to be performed and to see it as a question at the end. Test: task 2, `test_R8_7_autopilot_mode_never_stops_and_queues_questions`.
5. An existing `/alpha:execute` user picks Native or Subagents: they expect no change in behavior. Test: the existing `test_R8_5_execute_keeps_a_ledger_and_rules_on_deviations` and `test_R8_6_execute_ends_with_one_principles_review` stay green in task 2 unchanged.

## Task 1: Check the review record two layers deep

`docs(spec): Record the nested review check`

- Files: change `docs/alpha/features/2026-12-05-autopilot/specification.md` (Decisions).
- Interfaces: consumes nothing; produces the review path tasks 2 and 3 write: `nested` (the orchestrator runs section 5) or `fallback` (the orchestrator reports `Review: not recorded` and the launcher runs section 5). Both are written either way; this task decides which one the spec names as expected.
- Steps:
  1. With the tree clean on `feat/autopilot`, dispatch one background general-purpose subagent with: "Spawn the `principles-reviewer` agent on this checkout and wait for its completion notification before you hand back; report its final json." Wait for it.
  2. Run `git notes --ref=alpha-review show "$(git rev-parse HEAD^{tree})"`. Expected: a json note naming HEAD's tree (path `nested`); `error: no note found` means path `fallback`.
  3. Paste both outputs into the ledger as `Task 1: Ruling: review path <nested|fallback> — <output> — <cost if wrong>`.
  4. Add one line to the spec's Decisions: `Plan task 1 (<date>): a principles-reviewer two layers deep <records|doesn't record> its note; <the orchestrator runs section 5 | the launcher runs section 5>, and the other path stays as the fallback.` Run `mise run check:markdown`. Expected: `Success: No issues found`.
  5. Commit by the commit skill.

## Task 2: Execute's Autopilot mode

`feat(alpha): Add execute's autopilot mode`

- Files: change `skills/execute/SKILL.md`, `docs/specification.md`; test `tests/unit/test_full_track.py`.
- Interfaces: consumes task 1's path. Produces, in `skills/execute/SKILL.md`: a paragraph that starts `**Autopilot.**` at the end of section 3, after `**Subagents.**`; the ledger lines and Status strings of the Global constraints; the report the launcher reads, whose lines are `Folder: <path>`, `Review: recorded | not recorded`, then every `Ruling:`, every open `Q<n>:` and every `blocked` line, then the findings the fix check left open.
- Steps:
  1. Write `test_R8_7_autopilot_mode_never_stops_and_queues_questions` in `tests/unit/test_full_track.py`, with `mode = text.split("**Autopilot.**")[1].split("\n## ")[0]` over `_skill("execute")`. Assert in `mode`: `"one task at a time"`, `"`review-change`"`, `"weakened, skipped or edited to pass"`, `"five fix rounds"`, `"writes no code"`, `"never performed or asked about"`, `"risk path"`, `"`Review: not recorded`"`, `"leaves the ledger"`. Assert in `text`: `"`Q<n>: Task <N>: <question> — provisional: <what was built> — affects: <tasks and commits>`"`, `"`Task <N>: blocked — <why>`"`, `"**Native.**"`, `"**Subagents.**"`. Assert that section 6 (`text.split("## 6. ")[1]`) says `"Autopilot"` and `"report"`.

  2. Write `test_R8_7_autopilot_converts_a_foreign_plan`: in `mode`, assert `"approved in place"`, `"`source.md`"`, `"docs/alpha/<features|bug-fixes|refactorings|perf>/<YYYY-MM-DD>-<slug>/"`, `"empty or unreadable"`, `"Ruling"` and `"Q<n>"`. In `text`, assert the two Status strings of the Global constraints, each wrapped in backticks. In section 1 (`text.split("## 1. ")[1].split("\n## ")[0]`), assert `"converted from"` and `"Autopilot"`.

  3. Run `uv run pytest tests/unit/test_full_track.py -q`. Expected: the two new tests fail on `IndexError` or a missing phrase; the rest pass.

  4. In `skills/execute/SKILL.md`:
     - Section 1: in Autopilot mode, a plan whose Status is `converted from <source> by autopilot on <date>`, or one the launcher approved in place, counts as approved.
     - Section 2, a new paragraph after the four stops: in Autopilot mode none of them stops you (`never-block-on-the-human`).
     - Section 3, the `**Autopilot.**` paragraph (you are the orchestrator, launched by `/alpha:autopilot`, unable to ask the user):
       - Convert first, by F3's acceptance.
       - Run the Subagents loop, with the reviewer's brief adding tests weakened, skipped or edited to pass. The orchestrator writes no code and re-runs each task's tests itself.
       - Each of the four stops is never performed or asked about: it becomes a `Q<n>` or `blocked` line. A ruling that changes what the spec says gets built, and a risk-path finding the fix check leaves open, are `Q<n>` lines too. After five fix rounds a task is `blocked`, and so is each task consuming its Interfaces.
       - A rework run (open `## Rework <n>` tasks, or `Q<n>: answered — … — rework` lines with no `R` task yet): plan each `rework` answer as `R<m>` tasks in the plan skill's task shape, commit them as a `docs` commit, build them, then run section 5 once.
       - Section 5, by task 1's path: when the note isn't on HEAD's tree after the reviewer returns, skip the fixes and the fix check and report `Review: not recorded`.
       - Leave the ledger in place.
     - Section 6: in Autopilot mode, hand back the report (Interfaces) instead of the reply, and leave the ledger.

     Keep the file at most 150 lines.

  5. In `docs/specification.md`: change the `execute` row of the skills table to name the Autopilot mode; add row R8.7 after R8.6: requirement "`autopilot` builds a plan to the end in the background, converting a foreign plan and queuing what only the user can decide", acceptance check from the spec's F2 and F3, tests the two above; add the Autopilot mode's sentence to the execute paragraph under "update, do and the full track".

  6. Run `uv run pytest tests/unit/test_full_track.py tests/unit/test_skills.py -q`. Expected: all pass, including R8.5, R8.6 and `test_docs_stay_short[execute/SKILL.md]`. Run `mise run check`. Expected: exits 0.

  7. Commit by the commit skill.

## Task 3: The autopilot launcher

`feat(alpha): Add the autopilot skill`

- Files: create `skills/autopilot/SKILL.md`; change `docs/specification.md`; test `tests/unit/test_full_track.py`, `tests/unit/test_skills.py`.
- Interfaces: consumes task 2's `**Autopilot.**` mode, ledger lines and report. Produces the skill `autopilot` (frontmatter `name: autopilot`, a description over 40 chars that starts "Build any plan to the end in the background", no `disable-model-invocation`) with sections `## 1. Check the project and the input`, `## 2. Launch the orchestrator`, `## 3. The questions`, `## 4. Rework`, and a last line starting `**Reply:**`.
- Steps:
  1. In `tests/unit/test_full_track.py`, set `FULL_TRACK = ["brainstorm", "plan", "execute", "autopilot"]`. In `tests/unit/test_skills.py`, set `TASK_SKILLS = ["do", "brainstorm", "plan", "execute", "autopilot"]`.

  2. Write `test_R8_7_autopilot_launches_one_background_orchestrator`, with `section(n)` returning `## n.`'s text from `_skill("autopilot")`:
     - In the whole text: `"section 1 of `${CLAUDE_PLUGIN_ROOT}/skills/do/SKILL.md`"`.
     - In section 1: `"15 minutes"`, `"built by autopilot"`, `"auto mode"`, and no `"git worktree add"` (task 6 replaces the checkout assertions).
     - In section 2: `"exactly one background"`, `"general-purpose"`, `"`${CLAUDE_PLUGIN_ROOT}/skills/execute/SKILL.md`"`, `"Autopilot mode"`, `"can't ask the user"`, `"completion"`.

  3. Write `test_R8_8_autopilot_asks_only_at_the_end`. In section 3, assert: `"ledger"`, `"one round"`, `"`AskUserQuestion`"`, `"four"`, `"provisional"`, `"recommended"`, `"blocked"`, `"fix check"`, `"`Review: not recorded`"`, `"section 5"`. In section 1, assert `"open question"` (a ledger with open questions and no task left goes straight to section 3).

  4. Write `test_R8_8_answers_drive_a_rework_run`. In section 4, assert: `"`Q<n>: answered — <answer> — kept | rework`"`, `"`decision` skill"`, `"again"`, `"delete"` and `"ledger"`, and `"never pushes, opens a pull request or merges"`. In `_skill("execute")`'s Autopilot paragraph, assert `"`## Rework <n>`"` and `"`Task R<m>: complete"`. The last line of the autopilot skill starts with `"**Reply:**"` and contains `"question"`.

  5. Run `uv run pytest tests/unit/test_full_track.py tests/unit/test_skills.py -q`. Expected: fails with `FileNotFoundError` on `skills/autopilot/SKILL.md`.

  6. Write `skills/autopilot/SKILL.md`: superpowers' credit; the task line `Plan: `$ARGUMENTS``; the four sections by F1, F4 and F5 of the spec, naming (`never-block-on-the-human`) and (`evidence-before-done`) (the ledger, not the report, is the evidence). Section 1 resolves the input in this order:
     - a full-track folder;
     - a `plan.md`;
     - any other file, passed on for conversion;
     - nothing: the newest folder whose plan isn't built.

     Whatever matched, a draft `plan.md` is passed on for the orchestrator to approve in place (task 2's mode does it, so one place approves drafts), and an approved one gets its Status mode set to `built by autopilot`, so pickup routes it back here. A ledger with an open question or a `blocked` line and no task left goes to section 3. The skill is at most 150 lines.

  7. In `docs/specification.md`: add an `autopilot` row to the skills table after `execute`; append the launcher test to R8.7's tests and add F1's acceptance to it; add row R8.8 ("autopilot asks only when the run is done, and reworks from the answers", acceptance from F4 and F5, the two R8_8 tests); add an `autopilot` paragraph under "update, do and the full track"; add `autopilot` to the `skills/` line of the layout block.

  8. Run `uv run pytest tests/unit/test_full_track.py tests/unit/test_skills.py -q`. Expected: all pass. Run `mise run check`. Expected: exits 0.

  9. Commit by the commit skill.

## Task 4: Route plan, pickup and pause to autopilot

`feat(alpha): Offer autopilot from plan and pickup`

- Files: change `skills/plan/SKILL.md`, `skills/do/playbooks/session-pickup.md`, `skills/do/playbooks/pause.md`, `docs/specification.md`; test `tests/unit/test_full_track.py`, `tests/unit/test_do_skill.py`.
- Interfaces: consumes `/alpha:autopilot <folder>` (task 3) and the Status string `built by autopilot` (task 2).
- Steps:
  1. Extend `test_R8_4_plan_has_interfaces_expected_output_and_review_focus`: assert `"**Autopilot**"` in the text, `"`/alpha:autopilot`"` in section 4, and `"built native | with subagents | by autopilot"` in the template.
  2. Extend `test_pause_and_pickup_share_the_resume_note`: assert `"`/alpha:autopilot`"` and `"by autopilot"` in the pickup playbook, and `"`/alpha:autopilot`"` in the pause playbook.
  3. Run `uv run pytest tests/unit/test_full_track.py tests/unit/test_do_skill.py -q`. Expected: the two extended tests fail on the missing phrases.
  4. In `skills/plan/SKILL.md` section 4, add the third bullet `**Autopilot**`: a background orchestrator builds every task with a subagent and a reviewer each, never asks, and asks the queued questions only when it's done; your session stays free. Picking it hands off to `/alpha:autopilot` with the folder instead of `/alpha:execute`. Template Status: `built native | with subagents | by autopilot`. In `session-pickup.md` step 5, a ledger whose plan's Status says `by autopilot` (built or converted) goes to `/alpha:autopilot`. In `pause.md` step 3, an autopilot run's ledger resumes with `/alpha:autopilot`.
  5. In `docs/specification.md`: the `plan` row of the skills table and R8.4 name the third choice; the `plan` paragraph names it; the `do` paragraph's Session pickup sentence names autopilot ledgers.
  6. Run `uv run pytest tests/unit/test_full_track.py tests/unit/test_do_skill.py tests/unit/test_skills.py -q`. Expected: all pass. Run `mise run check`. Expected: exits 0.
  7. Commit by the commit skill.

## Task 5: Name autopilot in the docs

`feat(alpha): Name autopilot in the docs`

- Files: change `src/alpha/render/docs.py`, `README.md`, `CLAUDE.md`; test `tests/unit/test_render_docs.py`.
- Interfaces: consumes the command `/alpha:autopilot` (task 3).
- Steps:
  1. Extend `test_R8_3_the_docs_name_both_tracks`: assert `"`/alpha:autopilot`"` in the `/alpha:brainstorm <task>` line of the rendered CONTRIBUTING.md.
  2. Run `uv run pytest tests/unit/test_render_docs.py -q`. Expected: the extended test fails on the missing phrase.
  3. In `src/alpha/render/docs.py` (the `/alpha:brainstorm <task>` bullet, around line 404), end the sentence with: "or `/alpha:autopilot` builds it in the background and asks its questions at the end." In `README.md`, after the paragraph that ends "runs the principles review once at the end.", add one paragraph: pick Autopilot at the plan's approval, or run `/alpha:autopilot <plan file>` on any plan; it builds in the background without asking, then asks what only you can decide and reworks from your answers. In `CLAUDE.md`, line 32, after "then `/alpha:plan` and `/alpha:execute`", add "(or `/alpha:autopilot`, which also takes any plan file)".
  4. Run `uv run pytest -q`. Expected: all pass. Run `mise run check`. Expected: exits 0. This repo's own CONTRIBUTING.md picks the line up at the next `/alpha:update` after the release, as `c9f5ca8` did; it isn't hand-edited (`generated-from-source`).
  5. Commit by the commit skill.

## Task 6: Run autopilot in its own worktree

`feat(alpha): Run autopilot in its own worktree`

Added after the principles review, at the user's request: each run gets its own worktree so the user's checkout stays free. Spike 2 (research.md section 3) showed alpha's hooks and the orchestrator's subagents follow an isolated subagent's worktree.

- Files: change `skills/autopilot/SKILL.md`, `skills/execute/SKILL.md`, `docs/specification.md`, `specification.md`, `research.md`; test `tests/unit/test_full_track.py`.
- Interfaces: consumes task 2's report and task 3's launcher. Produces the branch `autopilot/<slug>` (`autopilot/<slug>-<n>` when it exists) at `<base>`, the report lines `Worktree: <path>` and `Branch: <branch>`, and the ledger in the run's worktree.
- Steps:
  1. In the launcher test, assert `"git worktree list"` in section 1, the live-run check before `"Whatever matched"`, and `'isolation: "worktree"'` and `` "`git switch -c autopilot/<slug> <base>`" `` in section 2. In the mode test, assert `` "`Worktree: <path>`" `` and `` "`Branch: <branch>`" `` in section 6 and `` "`git switch -c`" `` in the mode. In the rework test, assert `` "`SendMessage`" `` and `` "`cleanupPeriodDays`" `` in section 4. Assert the not-recorded fallback says `"a session started in the worktree runs the principles-reviewer"`. Run `uv run pytest tests/unit/test_full_track.py -q`. Expected: those tests fail on the missing phrases.
  2. Launcher: find the ledger in any checkout `git worktree list` names; check for a live run before the Status commit; dispatch the orchestrator with `isolation: "worktree"` and a brief that starts with `git switch -c autopilot/<slug> <base>`; read and write the ledger in the run's worktree; continue the same orchestrator with `SendMessage` for a rework, else a new one on the next branch with the old ledger's text in its brief, then delete the old ledger's folder; a file to convert also travels as text in the brief; tell the user to open the pull request before Claude Code's `cleanupPeriodDays` sweep. Execute's Autopilot mode starts with the brief's `git switch -c` line and reports `Worktree:` and `Branch:`.
  3. Bring the feature spec (F1, F4, F5, Design, Decisions), research.md and `docs/specification.md` (R8.7, R8.8, the autopilot paragraph) in line.
  4. Run `uv run pytest tests/unit -q` and `mise run check`. Expected: all pass, exit 0.
  5. Commit by the commit skill.

## Task 7: Ask where Native and Subagents build

`feat(alpha): Ask where Native and Subagents build`

Added at the user's request after task 6: the plan's approval asks where, not only how, so Native and Subagents can build in a worktree too (spec F11).

- Files: change `skills/plan/SKILL.md`, `skills/execute/SKILL.md`, `skills/brainstorm/SKILL.md`, `docs/specification.md`, `README.md`, `specification.md`; test `tests/unit/test_full_track.py`.
- Interfaces: consumes the plan Status of task 4. Produces the Status suffix `, in a worktree` or `, in this checkout`, which execute's section 1 reads.
- Steps:
  1. Extend `test_R8_3_brainstorm_designs_before_anything_is_built` (the approval step names the plan's approval, not "the branch or the worktree") and `test_R8_4_plan_has_interfaces_expected_output_and_review_focus` (the template's Status ends `by autopilot, in a worktree`; section 4 says `a new worktree`, `this checkout` and `Autopilot always`); write `test_R8_5_execute_builds_in_the_worktree_the_plan_names` (section 1 names `` `in a worktree` ``, `` `git switch <default branch>` ``, `` `git worktree add .claude/worktrees/<slug> <branch>` ``, `` `EnterWorktree` ``, `setup command` and `linked worktree`). Run `uv run pytest tests/unit/test_full_track.py -q`. Expected: the three fail on the missing phrases.
  2. Plan section 4 asks where after the mode; execute section 1 moves the session into the worktree before the ledger; brainstorm's approval step takes only the branch.
  3. Bring `docs/specification.md` (plan row, R8.4, R8.5, the plan and execute paragraphs), README.md and the feature spec (F11, Decisions) in line.
  4. Run `uv run pytest tests/unit -q` and `mise run check`. Expected: all pass, exit 0.
  5. Commit by the commit skill.
