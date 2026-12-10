# Autopilot run needs: plan

Status: approved by the user on 2026-12-10, built by autopilot, in a worktree
Spec: specification.md · Research: research.md

Goal: a full-track build finds what it needs from the user while the plan is written, asks it at approval, meets it in the user's session before the first task, treats every denial as final, and notifies the user at hand-back. The change is text in the plan, execute, autopilot and do skills, one new file beside execute, the spec rows R8.4, R8.5, R8.7 and R8.8, and their tests; no Python code changes. Task 2 defines the `## Run needs` line Task 3's procedure reads; Task 4 runs Task 3's procedure from the launcher; Task 5's launcher option adds a rule as Task 3's procedure does. Tasks 1 and 6 stand alone.

## Global constraints

- The Run needs section: `## Run needs`, after `## Checkpoints` and before the first task; each line `- <kind>: <what> — <tasks> — <cost> — instead: <the alternative, or none> — <answer>`, kind `install`, `dependency`, `permission` or `config`, answer `asks` until the user answers, then `approved by the user on <date>: "<their words>"` or `declined by the user on <date>: "<their words>"`; with none, `None.`.
- Ledger and report lines, verbatim: `Run need: added <rule> to <file>`; `Task <N>: denied — <tool and target> — <reason given>`; `Task <N>: blocked — <action> needs the user's session`; `Run: interrupted — run needs`; a report starting `Interrupted: run needs`.
- Probes, verbatim: `mise install --dry-run-code` and `mise which <tool>` for a tool mise manages, else `command -v <tool>` and `<tool> --version` (verified: `mise install --help`, mise 2026.12.3, "exit with status 1 when anything needs installing"; `command -v` is POSIX).
- A permission rule goes to `.claude/settings.local.json` of the checkout the session started in (`git rev-parse --show-toplevel` before any `EnterWorktree`, noted first by execute section 1 and the launcher), written with the Edit tool, a missing file created with the Write tool since the Edit tool can't create one (verified: `project-files/hooks/_common.py:525` refuses shell writes to the settings files; `project-files/hooks/guard_paths.py:85-97` passes an Edit that leaves the hooks on).
- Auto mode pauses after 3 denials in a row or 20 in total (verified: Claude Code docs, Permission modes, research.md).
- The procedure that meets the needs lives once, in `skills/execute/run-needs.md`; execute section 1's **Run needs.** paragraph and autopilot section 1 point to it. Reason: `skills/execute/SKILL.md`'s body is about 4,400 tokens (17,676 characters / 4), and `agnix --strict` (`mise run check:agent-config`) failed it past the Agent Skills spec's recommended 5,000 (verified: commit ffca48c's message).
- Each change to `skills/*/SKILL.md` updates `docs/specification.md` in the same commit (CONTRIBUTING.md, Documentation). Tests name the requirement they cover, `R8_4`, `R8_5`, `R8_7` or `R8_8` (CONTRIBUTING.md, Testing).
- Commits: conventional, scopes from CLAUDE.md, the description after the prefix at most 50 chars, imperative, capitalized, no trailing period; by the commit skill.
- No change under `src/`, `project-files/` or this repo's own render (`CLAUDE.md`, `.claude/`).

## Review Focus

1. A plan approved before this change has no Run needs section: the build goes on as before, with nothing asked. Test: Task 3, `test_R8_5_the_run_needs_are_met_before_the_first_task` asserts `` no section counts as `None.` ``.
2. The user already had the same rule in `.claude/settings.local.json`: the build neither adds a second copy nor removes it at the end. Test: Task 3, `test_R8_5_the_run_needs_are_met_before_the_first_task` asserts `isn't there already`, and `test_R8_8_a_builds_permission_rules_end_with_it` asserts `never touched`.
3. `.claude/settings.local.json` is missing, or isn't valid JSON: a missing file is created with the rule; an invalid one stops the build before any task, unwritten. Test: Task 3, `test_R8_5_the_run_needs_are_met_before_the_first_task` asserts `missing` and `valid JSON`.
4. A run handed back as `Run: interrupted — run needs` is resumed silently by section 3 step 1, which resumes interrupted runs without asking, and the needs are never asked. Test: Task 4, `test_R8_7_a_converted_plan_with_needs_hands_back_first` asserts `` `run needs` `` comes before `SendMessage` in that step.
5. An Edit is denied and the agent writes the same change with `sed`, or asks the orchestrator to: both are the same outcome another way. Test: Task 5, `test_R8_7_a_denied_action_is_final_for_every_agent` asserts `a script` and `another agent`.

## Checkpoints

None: 6 tasks or fewer.

## Run needs

None.

## Task 1: Check every tool a step runs

`feat(alpha): Check each tool a plan's steps run`

- Files: change `skills/plan/SKILL.md`, `docs/specification.md`; test `tests/unit/test_full_track.py`.
- Interfaces: produces the `verified:` and `missing:` tool marks (F1) and the pinned-value rule (F2), which Task 2's ninth check reads.
- Steps:
  1. Write `test_R8_4_every_tool_a_step_runs_is_checked`: the step starting `Write each step` contains `` `missing: <probe and its output>` ``, `` `verified: <probe and its output>` ``, `` `mise install --dry-run-code` ``, `` `mise which <tool>` ``, `` `command -v <tool>` ``, `` `<tool> --version` ``, `the commands CLAUDE.md lists for a component` and `` an `install` line ``. Write `test_R8_4_a_pinned_value_is_written_before_the_code`: the same step contains `a value the spec pins`, `before the code`, `fail against the old value` and `the test runner`. Run `uv run pytest tests/unit/test_full_track.py -k "tool_a_step or pinned_value"`. Expected: both fail on the first missing phrase. As built, the tests assert more phrases than this step lists: every part of F1 and F2's acceptance checks.
  2. In `skills/plan/SKILL.md` section 2 step 3, after the outside-facts sentences: each tool a step runs, other than the commands CLAUDE.md lists for a component, is an outside fact marked `verified: <probe and its output>` or `missing: <probe and its output>`, by the probes in Global constraints, compared with the version `mise.toml`, the lockfile or the toolchain file pins; a missing tool makes the step need none, or becomes an `install` line in Run needs. Then the pinned-value rule: a value the spec pins (a version, a count, an error text) is written into its test, snapshot or golden file in the test step, before the code, and that run is expected to fail against the old value; a snapshot the spec doesn't determine is updated through the test runner (`INSTA_UPDATE=always` for an insta file snapshot, `UPDATE_EXPECT=1`, `-u`) or a tool already installed, else it is an `install` line. Check 8, **Outside facts.**, also names `missing`.
  3. In `docs/specification.md`, R8.4's acceptance check and the **plan** bullet name the tool marks and the pinned-value rule; R8.4's Test cell lists both new tests.
  4. Run `uv run pytest tests/unit/test_full_track.py` and `mise run check:markdown`. Expected: all pass, `Success: No issues found`.
  5. Commit by the commit skill.

## Task 2: List and ask the run needs in the plan

`feat(alpha): List and ask a plan's run needs`

- Files: change `skills/plan/SKILL.md`, `docs/specification.md`; test `tests/unit/test_full_track.py`.
- Interfaces: consumes Task 1's `missing:` tool marks; produces the `## Run needs` section, its line and its answers (Global constraints), which Task 3's procedure reads.
- Steps:
  1. Extend `test_R8_4_plan_has_interfaces_expected_output_and_review_focus`: the checks list ends `"Outside facts.", "Run needs."`. Write `test_R8_4_the_plan_lists_its_run_needs`: in the template, `## Run needs` sits after `## Checkpoints` and before `## Task <N>:`, and the template holds the line form and `None.` verbatim from Global constraints; section 2 has a step starting `Write Run needs` that contains `version`, `source`, `download size`, `` `Edit(...)` ``, `` never `Write(...)` ``, `broad rule` and `.cargo`; check 9 starts `**Run needs.**` and contains `missing` and `dependency`. Write `test_R8_4_run_needs_are_asked_at_approval`: section 4 contains `Run needs`, `same round`, `one dialog per line`, `` `instead:` ``, `` `approved by the user on <date>: "<their words>"` ``, `` `declined by the user on <date>: "<their words>"` `` and `before the approval completes`. Run `uv run pytest tests/unit/test_full_track.py -k R8_4`. Expected: three fail, on `Run needs.` and the missing section. As built, the tests assert more phrases than this step lists: every part of F3 and F4's acceptance checks.
  2. In `skills/plan/SKILL.md`: the template gets `## Run needs`, a blank line, the line form, a blank line, `<or instead:> None.`, after the Checkpoints block. Section 2 gets step 7, `Write Run needs`: one line per install (version, source, download size), new dependency (package, reason), permission (one narrow `Edit(...)` or command rule and the step that hits it, never `Write(...)` nor a broad rule, which auto mode drops; a step predictably hits one when it writes under a directory Claude Code protects, such as `.cargo`, `.husky`, `.devcontainer` or `.vscode`, or downloads what the session doesn't allow) and config change, each with its `instead:` alternative, or `None.`. Section 3 gets check 9, `**Run needs.**`: every `missing` tool is replaced or listed, every new dependency listed. Section 4 step 1 asks each line in the same round as the approval, one dialog per line, the need with its cost the recommended option and its `instead:` the other when it has one, and writes the answer on the line; a declined line changes the plan to its alternative, or with none to a change the user agrees, before the approval completes. The Reply line names the run needs.
  3. In `docs/specification.md`, R8.4's acceptance check and the **plan** bullet name the section, the ninth check and the approval's questions; R8.4's Test cell lists both new tests.
  4. Run `uv run pytest tests/unit/test_full_track.py` and `mise run check:markdown`. Expected: all pass.
  5. Run `"/Users/vs/workspace/alpha/bin/alpha" plan check docs/alpha/features/2026-12-10-autopilot-run-needs`. Expected: `ok:` (the new section is not a task).
  6. Commit by the commit skill.

## Task 3: Meet the run needs before the first task

`feat(alpha): Meet a plan's run needs before building`

- Files: create `skills/execute/run-needs.md`; change `skills/execute/SKILL.md`, `docs/specification.md`; test `tests/unit/test_full_track.py`.
- Interfaces: consumes Task 2's `## Run needs` section; produces `skills/execute/run-needs.md` and the `Run need: added <rule> to <file>` ledger line, which Tasks 4 and 5 use.
- Steps:
  1. Write `test_R8_5_the_run_needs_are_met_before_the_first_task`: `skills/execute/run-needs.md` exists and contains `` no section counts as `None.` ``, `` `asks` ``, `another session`, `` a `dependency` line needs nothing more ``, `` a `chore` commit ``, `Edit tool`, `` `.claude/settings.local.json` ``, `` `git rev-parse --show-toplevel` before any `EnterWorktree` ``, `isn't there already`, `missing`, `valid JSON`, `` `Run need: added <rule> to <file>` ``, the answers, `the tool check again` and `before any task starts`; execute section 1 contains `**Run needs.**`, `` `run-needs.md` ``, `Native and Subagents` and `before task 1`. Write `test_R8_8_a_builds_permission_rules_end_with_it`: execute section 6 contains `` `Run need: added` ``, `Edit tool`, `never touched` and comes before `delete the ledger`. Run `uv run pytest tests/unit/test_full_track.py -k "run_needs_are_met or permission_rules"`. Expected: both fail, on the missing file and the missing paragraph. As built, the tests assert more phrases than this step lists: every part of F5 and F6's acceptance checks.
  2. Create `skills/execute/run-needs.md`, titled `# Execute: meet the run needs`, carrying the MIT notice header `autopilot.md` carries, with F5's steps in order: read the plan's Run needs, no section counting as `None.`; ask any line answered `asks` as the plan skill's section 4 does, writing the answer on the line and committing `plan.md` as a `docs` commit; ask one yes before acting on answers given in another session (only words in this session carry the user's authority to the permission check); a `dependency` line needs nothing more, its task adding it with the recipe's add command; install each approved `install` line from its source, committing its pin as it is, a tool line in `mise.toml` that alpha doesn't render and `alpha update` keeps, as a `chore` commit on the plan's branch; for each approved `permission` line, show the exact rule and on the user's yes add it with the Edit tool to `.claude/settings.local.json` of the started checkout execute section 1 noted (a session that started in the build's worktree uses its own toplevel), only when it isn't there already, creating the file with the Write tool when it is missing, writing `Run need: added <rule> to <file>` in the ledger, `<file>` its absolute path so the removal at the end finds it from any checkout (the ledger created first with its `# Ledger:` line when missing), and stop without writing when the file isn't valid JSON; make each `config` line through the answers for a part alpha writes (execute section 3, Native step 3), else by hand in the build's checkout; then run the tool check again from the build's checkout (plan section 2 step 3's probes), and a tool still missing or a failed install stops with the probe's output before any task starts.
  3. In `skills/execute/SKILL.md` section 1, first note `git rev-parse --show-toplevel` as the started checkout, before any `git switch` or `EnterWorktree`; after the ledger bullets: `**Run needs.**` Native and Subagents read `run-needs.md` beside this file in full and meet the plan's needs by it before task 1; in Autopilot the launcher met them before the dispatch. Section 6, before deleting the ledger: remove each rule with a `Run need: added` line from its file with the Edit tool, unless the user's answer said to keep it; a rule without such a line is never touched.
  4. In `docs/specification.md`, R8.5's acceptance check and the **execute** bullet name the procedure and the removal; R8.5's Test cell lists the first new test, R8.8's the second.
  5. Run `uv run pytest tests/unit/test_full_track.py`, `mise run check:markdown` and `mise run check:agent-config`. Expected: all pass, agnix `Found 0 errors, 0 warnings`.
  6. Commit by the commit skill.

## Task 4: Meet the run needs in the autopilot launcher

`feat(alpha): Meet run needs before autopilot runs`

- Files: change `skills/autopilot/SKILL.md`, `skills/execute/autopilot.md`, `docs/specification.md`; test `tests/unit/test_full_track.py`.
- Interfaces: consumes Task 3's `skills/execute/run-needs.md` and `Run need: added` line.
- Steps:
  1. Write `test_R8_7_the_launcher_meets_the_run_needs_before_dispatch`: launcher section 1 contains `` `run-needs.md` `` before `## 2.` and the text names that a stop there dispatches nothing. Write `test_R8_7_a_converted_plan_with_needs_hands_back_first`: Autopilot mode's Convert first bullet contains `` `## Run needs` ``, `` `Run: interrupted — run needs` `` and `` `Interrupted: run needs` ``; launcher section 3's step starting `Interrupted` contains `` `run needs` `` and `` `run-needs.md` ``, and `run needs` comes before `SendMessage` in it. Extend `test_R8_8_a_builds_permission_rules_end_with_it`: launcher section 4 step 3 contains `` `Run need: added` `` and `never touched`. Run `uv run pytest tests/unit/test_full_track.py -k "launcher_meets or converted_plan_with_needs or permission_rules"`. Expected: all three fail. As built, the tests assert more phrases than this step lists: every part of F7's and F8's acceptance checks and of F6's launcher part.
  2. In `skills/autopilot/SKILL.md`: section 1 first notes `git rev-parse --show-toplevel` as the started checkout; after the worktree paragraph and before the auto-mode warning, it enters the run's worktree (`EnterWorktree` and its path) and meets the run needs there by `${CLAUDE_PLUGIN_ROOT}/skills/execute/run-needs.md`, then leaves with `ExitWorktree` and `keep`; a stop there leaves the worktree the same way and dispatches nothing. Section 2's dispatch brief names the commits that met the run needs as no task's work. Section 3 step 1: when the step in progress is `run needs`, note the started checkout again, meet them by `run-needs.md` from inside the worktree first (a stop leaves it and resumes nothing), then resume as written, the resume message naming those commits as no task's work. Section 4 step 3 removes the rules as execute section 6 does.
  3. In `skills/execute/autopilot.md`, Convert first: a converted plan gets a `## Run needs` section by the plan skill's rules; when any line isn't `None.`, write `Run: interrupted — run needs` right after the conversion commit and hand back a report starting `Interrupted: run needs` with those lines.
  4. In `docs/specification.md`, R8.7's and R8.8's acceptance checks and the **autopilot** bullet name the launch step, the converted plan's hand-back and the removal; their Test cells list the new tests.
  5. Run `uv run pytest tests/unit/test_full_track.py tests/unit/test_run_status.py`, `mise run check:markdown` and `mise run check:agent-config`. Expected: all pass (`test_run_status.py` shows `Run: interrupted — run needs` reads as `interrupted at run needs` unchanged).
  6. Commit by the commit skill.

## Task 5: Treat a denied action as final

`feat(alpha): Treat a denied action as final`

- Files: change `skills/do/SKILL.md`, `skills/execute/autopilot.md`, `skills/execute/SKILL.md`, `skills/autopilot/SKILL.md`, `docs/specification.md`; test `tests/unit/test_full_track.py`.
- Interfaces: consumes Task 3's `skills/execute/run-needs.md` (the launcher adds a rule as it does).
- Steps:
  1. Write `test_R8_7_a_denied_action_is_final_for_every_agent`: `do`'s section 3 has a paragraph starting `**Denials.**` that contains `another tool`, `a script`, `an environment variable`, `another path`, `another agent`, `asking someone else`, `ruling, ledger line or brief`, `3 denials in a row or 20 in total`, `the reason given`, `needs no permission`, `keeps every check`, `Ruling` and `whoever dispatched`. Write `test_R8_7_a_denial_is_recorded_and_never_granted`: Autopilot mode contains `` `Task <N>: denied — <tool and target> — <reason given>` ``, `` `Task <N>: blocked — <action> needs the user's session` `` and `never sends a subagent a grant`; launcher section 3's step starting `Ask every` contains `denied`, `narrow rule`, `` `run-needs.md` `` and `denied again`. Extend `test_R8_5_the_build_log_outlives_the_ledger`: section 6 names `` `Q<n>:`, `denied` and `blocked` ``. Run `uv run pytest tests/unit/test_full_track.py -k "denied or denial or build_log"`. Expected: all three fail. As built, the tests assert more phrases than this step lists: every part of F9 and F10's acceptance checks.
  2. In `skills/do/SKILL.md` section 3, after **Two failures, one premise.**: `**Denials.**`, F9's rule from the spec, with the user's two ways to grant (the Recently blocked tab in `/permissions`, a settings rule).
  3. In `skills/execute/autopilot.md`, after the four-stops bullet: a denial a subagent reports, or one of the orchestrator's own, becomes the `denied` line, `<N>` the task or step in progress, then a `Q<n>` decision, its `alternatives:` naming the narrow rule, when a permission-free path was built provisionally, else the `blocked` line; the orchestrator never sends a subagent a grant. In `skills/autopilot/SKILL.md` section 3's `Ask every` step: a blocked line, or a `Q<n>` decision, that follows its task's `denied` line is asked as a `decision` whose options are a narrow rule or the alternative; a picked rule is added as `run-needs.md` adds one, before any rework, with `git rev-parse --show-toplevel` noted first and from inside the run's worktree, entered as section 4 step 3 says; then continue the same orchestrator, and start a fresh one in the same worktree (section 4 step 2) when the same action is denied again. In `skills/execute/SKILL.md` section 6, the build log's kinds become `` `Ruling:`, `Checkpoint`, `Final:`, `Q<n>:`, `denied` and `blocked` ``.
  4. In `docs/specification.md`, R8.7's acceptance check, the **do**, **execute** and **autopilot** bullets name the rule and the lines; R8.5's names `denied` among the build log's kinds; Test cells list the new tests.
  5. Run `uv run pytest tests/unit/test_full_track.py tests/unit/test_do_skill.py`, `mise run check:markdown` and `mise run check:agent-config`. Expected: all pass.
  6. Commit by the commit skill.

## Task 6: Notify the user at hand-back

`feat(alpha): Notify the user when autopilot hands back`

- Files: change `skills/autopilot/SKILL.md`, `docs/specification.md`; test `tests/unit/test_full_track.py`.
- Interfaces: none.
- Steps:
  1. Write `test_R8_8_the_launcher_notifies_at_hand_back`: launcher section 3 contains `` `PushNotification` ``, `when the session has the tool`, `blocked`, `question` and `before the dialogs`, and names that a run it resumes gets none; the `**Reply:**` line contains `Remote Control` and `` `/config` ``. Run `uv run pytest tests/unit/test_full_track.py -k notifies`. Expected: fails on `PushNotification`. As built, the tests assert more phrases than this step lists: every part of F11's acceptance checks.
  2. In `skills/autopilot/SKILL.md`, at the start of section 3, after reading the ledger: when the hand-back has an open question, a blocked task, a stuck step or a finished run awaiting its round, send one `PushNotification` when the session has the tool, naming the run, tasks done of all, blocked and questions (for example `autopilot-run-needs: 9 of 13 done, 1 blocked, 2 questions`), before the dialogs; none for an interrupted run it resumes. The Reply's launch part says, when the session has `PushNotification`, that a phone push needs Remote Control with push turned on in `/config`.
  3. In `docs/specification.md`, R8.8's acceptance check and the **autopilot** bullet name the notification; R8.8's Test cell lists the test.
  4. Run `uv run pytest tests/unit/test_full_track.py` and `mise run check:markdown`. Expected: all pass.
  5. Commit by the commit skill.

## Rework 1

## Task R1: Ask where only after Native or Subagents

`fix(alpha): Ask where to build only for Native or Subagents`

- Files: change `skills/plan/SKILL.md`, `docs/specification.md`; test `tests/unit/test_full_track.py`.
- Interfaces: none.
- Steps:
  1. Write `test_R8_4_where_is_asked_only_after_native_or_subagents`: section 4 of `skills/plan/SKILL.md` says where to build is asked only once the user has picked Native or Subagents, as its own question, never in the same dialog as the mode, so Autopilot never shows it; assert `once the user has picked Native or Subagents`, `its own question`, `never in the same dialog as the mode` and `Autopilot never shows it`, and that `Then where, for Native and Subagents` is gone. Keep `test_R8_4_plan_has_interfaces_expected_output_and_review_focus`'s `a new worktree`, `this checkout`, `Autopilot always`, `trunk-based` checks passing. Run `uv run pytest tests/unit/test_full_track.py -k where_is_asked`. Expected: fails on `once the user has picked Native or Subagents`.
  2. In `skills/plan/SKILL.md` section 4 step 1, replace the "Then where, for Native and Subagents: …" paragraph: once the user has picked Native or Subagents, ask where as its own question, never in the same dialog as the mode, so Autopilot never shows it: **a new worktree**, recommended (…the reasons as now…), or **this checkout**. Autopilot always gets its own worktree; a session already in a linked worktree builds there, and a trunk-based project builds in this checkout: both without the question. Keep the first sentence's "how and where" accurate.
  3. In `docs/specification.md`, R8.4's acceptance check and the **plan** bullet say the same: where is asked only after Native or Subagents, as its own question, never beside the mode; R8.4's Test cell lists the new test.
  4. Run `uv run pytest tests/unit/test_full_track.py`, `mise run check:markdown` and `mise run check:agent-config`. Expected: all pass, agnix `Found 0 errors, 0 warnings`.
  5. Commit by the commit skill.

## Rework 2

## Task R2: Say where is asked only for Native or Subagents

`docs: Say where is asked only for Native or Subagents`

- Files: change `README.md`.
- Interfaces: none.
- Steps:
  1. In `README.md`'s full-track paragraph, reword the sentence on `/alpha:plan` so it asks where to build only once you have picked native or subagents, as its own question: a new worktree so your checkout stays free, or this checkout. Keep the paragraph's voice and line wrap; leave the other sentences alone.
  2. No test reads `README.md` (CONTRIBUTING.md names it among the files no test reads), so this task has no test. Run `mise run check:markdown` and `mise run check:typos`. Expected: no issues.
  3. Commit by the commit skill.
