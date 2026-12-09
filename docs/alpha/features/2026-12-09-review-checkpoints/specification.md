# Principles-review checkpoints in long plans

Date: 2026-12-09
Status: approved by the user on 2026-12-09
Serves: R8 (the full track) in docs/specification.md, as a new row R8.9 with R8.4, R8.6 and R9.1 reworded; docs/alpha/specification.md lists no requirements yet (`/alpha:update requirements` adds them)
Research: research.md · Plan: plan.md

## Why

`/alpha:execute` runs the principles-reviewer once, after the last task. On a long plan, later tasks build on earlier tasks' interfaces, so a violation found only at the end (dead code, an unrecorded exception, I/O outside a named edge, a banned dependency) means rework across every task that depends on it, and the final diff is large. Example: in a 16-task plan, an exception added in task 5 is first questioned after task 16, when tasks 6-15 already depend on it. A few reviews at phase boundaries catch it while the fix is still cheap, at a fraction of the cost of a review after every task.

## Requirements

<!-- rumdl-disable MD013 -->

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| F1 | `/alpha:plan` marks checkpoints in `plan.md`. | Given the plan skill, then its template has a `## Checkpoints` section after `## Review Focus`, each line `- After Task <N>: <one-line reason>`, or `None: 6 tasks or fewer.`, or `None: dropped by the user.` when the user drops them all at approval; its writing steps place checkpoints after the last task adding a dependency, public interface or record format later tasks consume, after the first task bringing in I/O or side effects at the edges, and before a stretch of tasks that all build on one interface; a plan of 6 tasks or fewer has none, a longer one at least one and about one per 4-6 tasks, never one after the last task; self-review has a sixth check, **Checkpoints.**; the approval shows the checkpoints, and the user can accept, move or drop them. | `tests/unit/test_full_track.py::test_R8_4_plan_has_interfaces_expected_output_and_review_focus` (unit, extended); `tests/unit/test_full_track.py::test_R8_9_plan_marks_checkpoints` (unit) |
| F2 | `/alpha:execute` runs a principles review at each checkpoint, in every mode, before the next task starts. | Given the execute skill, then after a task its plan names under Checkpoints is complete, and before the next task starts, it runs a fresh principles-reviewer; with findings, it fixes them as the final review's are fixed (each fix's test failing first, or an `Accepts:` trailer), by itself in Native and by a fresh implementer in Subagents and Autopilot, then runs a fresh reviewer as the fix check; with no findings, no fix check; never a third review at that checkpoint; it runs no full suites there; this holds in Native, Subagents and Autopilot. | `tests/unit/test_full_track.py::test_R8_9_execute_reviews_at_each_checkpoint` (unit) |
| F3 | The ledger records each checkpoint, and a resumed run skips one that passed. | Given the execute skill, then a checkpoint writes `Checkpoint after Task <N>: review — <finding ids, or none> — recorded \| not recorded` when the reviewer returns, `Checkpoint after Task <N>: fixed <id> — <test>` with each fix's commit, and `Checkpoint review after Task <N>: complete — findings: <ids or none> — fix commits: <shas or none> — open: <id → Ruling or Q<n>, or none>` when it ends; a checkpoint with a `complete` line is never run again; one whose task is complete but which has no `complete` line runs before the next task, and with a `review` line already, it fixes the findings that have no `fixed` line and runs the fix check; the reply copies every `Checkpoint` line. | `tests/unit/test_full_track.py::test_R8_9_a_resumed_run_skips_a_finished_checkpoint` (unit) |
| F4 | The final review covers only what changed after the last checkpoint. | Given a branch where a checkpoint review found F-1 on `a.py`, a fix commit and a fix check recorded F-1 `fixed`, then a later task changed `b.py`, when `review.py brief` runs, then its Kind is `review`, its Base is the fix check's tree, and its changed files are `b.py` only; given the execute skill, then section 5 says the final review covers what changed since the last checkpoint. | `tests/integration/hooks/test_review.py::test_R8_9_the_final_review_starts_after_the_last_checkpoint` (integration, a pin: it passes before any change, since the hooks already behave so); `tests/unit/test_full_track.py::test_R8_9_execute_reviews_at_each_checkpoint` (unit) |
| F5 | A checkpoint never stops the run to ask. | Given the execute skill, then a finding a checkpoint's fix check leaves open is a `Ruling` in Native and Subagents and a `Q<n>` line in Autopilot, listed in the reply or the report; an unrecorded checkpoint review is noted `not recorded` and the run goes on; a checkpoint naming a task the plan doesn't have, or the last task, is skipped with a Ruling; a checkpoint after a blocked Autopilot task still runs. | `tests/unit/test_full_track.py::test_R8_9_execute_reviews_at_each_checkpoint` (unit) |
| F6 | Plans without checkpoints build as before. | Given the execute skill, then only `- After Task <N>:` lines under `## Checkpoints` are checkpoints, so a plan with no such section (one approved before this change) or a `None:` line has none; a rework run's `## Rework <n>` tasks get none; an autopilot-converted plan picks its checkpoints by F1's rules, each written as a Ruling. | `tests/unit/test_full_track.py::test_R8_9_execute_reviews_at_each_checkpoint` (unit) |
| F7 | No doc says the principles review runs only once. | Given the kit's shipped files and docs (`project-files/`, `skills/`, `src/`, `README.md`, `docs/specification.md`), then none holds `runs you once`, `review runs once`, `reviewer runs once`, `agent runs once`, `principles review once`, `principles review, once`, `reviews once before main` or `only at the merge gate`, while a line about rework runs or the merge gate's own review ("one review and one fix check", "run section 5 once") may stay; the reviewer prompt, the `review.py` docstring, the generated CLAUDE.md rule, `do`'s Done step 4, the agent_workflow area, `skills/install/new-project.md`, the README (both places), execute's frontmatter description and the specification (intro, the execute row, R8.2's check, R8.4, R8.6, R9.1, the plan and execute bullets, Review's "When") name the checkpoints a long plan marks; R8.9 is added. | `tests/unit/test_render_docs.py::test_claude_md_has_working_rules` (unit, the rule's text updated); `tests/unit/test_full_track.py::test_R8_9_no_doc_says_the_review_runs_once` (unit) |
| F8 | A real run shows the checkpoint lines. | Given the first plan of more than 6 tasks built with this kit, then its ledger holds a `Checkpoint review after Task <N>: complete` line for each checkpoint, with the fix commits it names in `git log`, and the final brief's Base is the last checkpoint's tree. | Manual, after the release: the ledger and the brief's header pasted in that run's reply |

<!-- rumdl-enable MD013 -->

## Design

**The data.** `plan.md` gains a `## Checkpoints` section after Review Focus:

```markdown
## Checkpoints

- After Task 4: tasks 5-9 consume the model types and the record format it fixes.
- After Task 11: first I/O task; tasks 13-15 build backends on its driver.
```

A plan of 6 tasks or fewer writes `None: 6 tasks or fewer.`; a longer one whose checkpoints the user dropped, `None: dropped by the user.`. Execute reads only the `- After Task <N>:` lines. The ledger (`.claude/alpha/notes/<slug>/progress.md`) gains three line types: `Checkpoint after Task <N>: review — …` when the reviewer returns, `Checkpoint after Task <N>: fixed <id> — <test>` per fix (as section 5's `Final: fixed` lines), and `Checkpoint review after Task <N>: complete — …` when the checkpoint ends (F3). No state is added to the review hooks. The checkpoint's note on its tree under `refs/notes/alpha-review` is what moves the next review's start, since `last_review` and `files_to_review` already start from the last reviewed tree (`project-files/hooks/review.py:148-185`, `:281-299`).

**The plan skill** (`skills/plan/SKILL.md`): the template section; a writing step that picks checkpoints by the placement rules and the count rule (F1); a sixth self-review check, **Checkpoints.**, which checks that the count rule holds, each checkpoint has its reason and none follows the last task; the approval message lists the checkpoints with the tasks, and the user's move or drop edits the plan before it is committed.

**The execute skill** (`skills/execute/SKILL.md`):

- Section 1, the ledger: the resume rules for checkpoints (F3); a plan with no Checkpoints section has none (F6).
- Section 3: one checkpoint step shared by Native, Subagents and Autopilot, run after the named task's `complete` line and before the next task. (1) Check that everything is committed, run a fresh principles-reviewer as section 5 step 2 says (from the session started in the checkout that holds the branch; in Autopilot the orchestrator dispatches it), write the `review` line. (2) No findings, or not recorded: write the `complete` line and go on. (3) Findings: fix them as section 5 step 3 says; Native fixes them itself; Subagents and Autopilot give them to a fresh implementer. (4) Run a fresh reviewer as the fix check; what it leaves open is a Ruling, or a `Q<n>` in Autopilot. (5) Write the `complete` line.
- Autopilot: "one review and one fix check per run" becomes the final review's, plus one review per checkpoint; a converted plan's checkpoints are Rulings; rework runs get none.
- Section 5 becomes "The final principles review": it covers what changed since the last checkpoint, and nothing else in how it runs changes.
- Section 6 and the reply copy the `Checkpoint` lines, and so does the Autopilot report. The autopilot launcher (`skills/autopilot/SKILL.md`) is unchanged: a checkpoint's open finding reaches its questions round as a `Q<n>` line, as a final one does.

**Docs** (F7): `docs/specification.md` (intro, the execute row, R8.4 and R8.6 reworded, R8.9 added, R9.1 reworded to say the hooks never ask for a review at Stop or after a task, the plan and execute bullets, Review's "When" naming the checkpoints); `project-files/agents/principles-reviewer.md` ("alpha runs you before work reaches main, and at the checkpoints a long plan marks"); the `project-files/hooks/review.py` docstring; the CLAUDE.md working rule in `src/alpha/render/docs.py`; `skills/do/SKILL.md` Done step 4; `skills/install/areas/agent_workflow.md`; `skills/install/new-project.md`; `README.md` (the hooks list and the full-track paragraph); execute's frontmatter description. This repo's own render (`CLAUDE.md`, the `.claude/` copies) is regenerated by `/alpha:update` after the release, as for 2.4.0 and 2.5.0.

**For callers.** Plans approved before this change and ledgers from 2.5.0 runs build as before (F6). Generated projects get the new CLAUDE.md rule and reviewer prompt at their next `/alpha:update`. The merge gate doesn't change: the final fix check still leaves its note on HEAD's tree. A 16-task plan with 3 checkpoints adds 3 to 6 reviewer runs.

**Failure paths.** Each is in F5: an unrecorded review moves on and leaves the range to the next recorded review; a checkpoint on a missing or last task is skipped with a Ruling; a checkpoint after a blocked Autopilot task runs on what was committed; an open finding becomes a Ruling or a `Q<n>`. One known limit, recorded and not fixed: a finding still open after a checkpoint's fix check makes the next review a fix check, which refuses new findings on the file that finding names (`project-files/hooks/review_record.py:150-155`). Until it is resolved, later changes to that file draw no new principles finding. In Subagents and Autopilot the per-task reviewer still sees those diffs.

## Decisions

- **Plan-marked checkpoints, review hooks unchanged** (the user, 2026-12-09). Rejected: execute picking checkpoints at run time by size, because size doesn't see the interfaces later tasks depend on and it takes the choice away from the user (superpowers dropped a fixed batch, research.md); a hook asking past a threshold, because it breaks R9.1 and fires outside full-track runs.
- **Placement and count rules as the user proposed** (the user). Research found no support for a fixed cadence and support for reviewing an interface before what builds on it (research.md), so the placement rules lead and "about one per 4-6 tasks" is a guide.
- **A finding left open after a checkpoint's fix check: record the limit, hooks unchanged** (the user, 2026-12-09). Rejected: a fix check that reviews named files afresh, because it reopens the loop R9.3 prevents; stopping to settle the finding before the next task, because it goes against execute's rulings-not-stalls rule.
- **A `review` line and the user's `complete` line** (my call, confirmed by the user): the first lets a resume tell a half-done checkpoint from one not started.
- **A `fixed` line per checkpoint fix, like section 5's `Final: fixed`** (my call, from the builder check): finding ids are content hashes no commit carries, so a resume needs the ledger to tell fixed findings from open ones.
- **`None: dropped by the user.` when the user drops every checkpoint; execute reads only `- After Task <N>:` lines** (my call, from the builder check): the drop overrides the count rule and the plan says so.
- **The autopilot launcher stays unchanged; the docs test forbids eight exact phrases** (my call, from the builder check; the plan added `agent runs once` and `principles review, once` to catch `agent_workflow.md`, execute's section 5 heading and R8.6): open checkpoint findings already reach the launcher as `Q<n>` lines; exact phrases keep true lines about rework runs and the merge gate.
- **`## Checkpoints` as a section, `None: 6 tasks or fewer.` when empty, never after the last task** (my call, confirmed): the plan's other parts are sections; an empty section reads as a choice; a checkpoint after the last task duplicates the final review.
- **Fix check only when the checkpoint review had findings; no full suites at a checkpoint** (my call, confirmed): a clean review has nothing to check; each task already ran its tests and checks, and section 5 runs the suites once.
- **An unrecorded checkpoint review moves on; a checkpoint after a blocked Autopilot task still runs; rework runs get no checkpoints** (my call, confirmed): none of these should stall a run; a rework run already ends in one review and a fix check.

## Out of scope

- A fresh principles review of a file an open checkpoint finding names (the limit above).
- Changes to the review hooks (`review.py`, `review_record.py`, `guard_bash.py`) beyond the docstring.
- Checkpoints in `/alpha:do` (R8.2 still holds: the light track has no whole-branch review) or in rework runs.
- A size-based trigger (lines or files since the last review).
- Changes to the final review's procedure or to the per-task reviewer.
