# alpha 3.0, stage 3c (behavior-rows): plan

Status: started unattended on the user's instruction of 2026-12-22 ("Continue … 3a, 3b and 3c on autopilot, without stopping and asking me, I'll have a look tomorrow morning"), built with subagents, in a worktree. The user hasn't approved the plan itself, but answered Q40 to Q45 and approved C75 (requirement-tests) and C76 (consistency-record) on 2026-12-22.
Spec: specification.md · Research: research.md · Built on: `overhaul/behavior-rows`, stacked locally on `overhaul/component-edges` (3b), not pushed

Stage 3c builds what the change list still promises: the five defects of 2.x (F20 (defects-settled)), purge that keeps task folders, a linked requirements doc (F3 (one-spec)), named requirements with tests in every project (F11 (item-names)), the consistency reviewer (F14 (consistency-review)) and the model skill (F15 (model-skill)).

Tasks 1 to 8 are independent of each other. Task 10 needs Task 9's readers of test names. Task 13 needs Task 12's agent. Task 14 needs the names, the columns and the reviewer of Tasks 10 to 13.

## Global constraints

- **Stage gate.** A pin changes only under an approved row. C63 (numbered-ids-named) covers requirement names; C75 (requirement-tests) and C76 (consistency-record) are approved, dated 2026-12-22. No date is written that the user didn't give.
- **This repo stays on 2.14.1.** Never edit `.claude/skills`, `.claude/agents`, `.claude/alpha/hooks`, nor its own answers or `mise.toml`: the sources are `skills/`, `agents/`, `project-files/`.
- **Specs.** Each task sets its Test cells in `docs/specification.md` in its own commit. Requirement text changes only as this plan's Spec changes say. The file stays under 9,000 words; make room by cutting what another rule states, never by raising the limit.
- **Defects fail first.** The test of each defect is run red on the task's parent commit, and the report holds that output: the functions are unchanged since 2.14.1.
- **Errors** name what is wrong and how to go on (Rule 23), and a refusal changes nothing.
- **Complexity.** `uv run ruff check --select C901,PLR0911,PLR0912,PLR0913,PLR0915 --statistics src project-files` stays at or under 80.

## Review Focus

1. `docs/alpha/principles.toml` holds merge-conflict markers while Claude tries to push to main: refused, saying how to restore the file, while an ordinary command and an edit of that file still work. Test: Task 2, `test_R17_the_guards_hold_with_an_invalid_principles_file`.
2. An adopted repo commits with proposals for its own `CLAUDE.md` and `README.md` still unmerged: allowed, with the note, as today. Test: Task 3, `test_R3_proposals_for_the_repos_own_files_dont_stop_the_commit`.
3. A user keeps a note of their own in `docs/alpha/` and purges alpha: the note stays. Test: Task 6, `test_R12_purge_keeps_what_alpha_did_not_render`.
4. A new project with three requirements and no code: `mise run check` passes on day one. Test: Task 10, `test_R1_a_new_projects_planned_requirements_pass`.
5. A consistency finding quotes a sentence that is wrapped over two lines in its file: accepted, since Markdown wraps. Test: Task 12, `test_R30_a_quote_may_wrap`.

## Checkpoints

- After Task 8: Tasks 9 to 14 build on the guards, the sync and the docs render these tasks change.
- After Task 12: Tasks 13 and 14 build on its agent and its record.

## Run needs

None.

## Open questions

The user answered them on 2026-12-22, each as the provisional answer below says; specification.md's Decisions holds the answers.

1. **Q40 (licence-rows).** Rows C75 (requirement-tests) and C76 (consistency-record) need the user's dated approval. Approved 2026-12-22.
2. **Q41 (adoption-proposals).** C51 (commit-unmerged-proposal) says a commit is refused while a proposal is unmerged; R3 (repo-adoption) commits with proposals for the repo's own files. Provisional: refuse only for files alpha wrote. Alternative: refuse for every file, and change R3.
3. **Q42 (model-skill-home).** The spec says a project skill, `/model`, which would replace Claude Code's own model picker. Provisional: a plugin skill, `/alpha:model`. Alternative: a copied skill under another name.
4. **Q43 (requirement-test-cell).** Provisional: `requirements.items[]` gains a required `name` and an optional `test`, shown as `planned` when absent; a planned requirement is never reported as untested. Alternative: no Test column, so a project's requirement ids stay unchecked.
5. **Q44 (consistency-findings-home).** Provisional: `.claude/alpha/state/consistency.json`, beside the tree it judged; its findings are fixed like a review's and don't block a merge. Alternative: the review note, blocking.
6. **Q45 (who-settles-areas).** Provisional: the model skill drafts the glossary, the component map and the requirement trace, the user confirms, and the skill saves the answers. Alternative: it only prints a draft.

## Spec changes this plan makes

- **R11 (commit-proposals), R30 (consistency-review), R36 (item-names), R48 (project-agents), R52 (model-skill)** in `docs/specification.md`, each in the task that builds it, to what the questions above settle: R11 names files alpha wrote; R30 names the record; R36 lists requirements; R48 drops `model`; the Commands table has `/alpha:model`.
- **Change list**: C75 (requirement-tests) in Task 10, C76 (consistency-record) in Task 12.

## Task 1: Find secrets under any diff prefix

`fix(hooks): Find secrets under any diff prefix`

- Files: change `project-files/hooks/stop_checks.py`, `docs/specification.md`; test `tests/integration/hooks/test_stop_checks.py`.
- Interfaces: none.
- Steps:
  1. Write `test_R20_a_secret_is_found_under_any_diff_prefix`: with `diff.noprefix=true`, then `diff.mnemonicPrefix=true`, an added secret blocks the stop, naming the file and line; with neither it does as today. Run it. Expected: fails under both settings.
  2. Pass `--src-prefix=a/ --dst-prefix=b/` to the scan's `git diff` (verified: remaining-work.md section 1, run in a scratch repo; `-c diff.noprefix=false` fixes only the first). Search `project-files` for every other reader of `+++ b/` and give each the same prefixes.
  3. Run `uv run pytest`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 2: Hold the guards without readable principles

`fix(hooks): Hold the guards on unreadable principles`

- Files: change `project-files/hooks/guard_bash.py`, `project-files/hooks/guard_paths.py`, `project-files/hooks/_common.py`, `docs/specification.md`; test `tests/integration/hooks/test_guard_bash.py`, `tests/integration/hooks/test_guard_paths.py`.
- Interfaces: none.
- Steps:
  1. Write `test_R22_no_readable_principles_file_blocks_the_merge` (the file missing, then invalid TOML): a push to main is blocked, naming the file and `git checkout HEAD -- docs/alpha/principles.toml`; a push of a task branch isn't. Write `test_R17_the_guards_hold_with_an_invalid_principles_file` in both guard files: a protected path and a skipped hook are refused as with a missing file, and an edit that repairs the principles file is allowed as far as it is with a readable one. Run them. Expected: fail.
  2. Give the guards a reader that answers "none" for a missing and for an invalid file. Every other hook keeps its own way of failing; list each caller of the shared reader in the report.
  3. Run `uv run pytest`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 3: Refuse a commit over an unmerged proposal

`fix(alpha): Refuse to commit unmerged proposals`

- Files: change `src/alpha/gitops.py`, `skills/update/SKILL.md`, `docs/specification.md`; test `tests/integration/test_update.py`, `tests/integration/test_adopt.py`.
- Interfaces: none.
- Steps:
  1. Write `test_R11_an_unmerged_proposal_refuses_the_commit`: after an update left a proposal for a shared file alpha wrote, `alpha commit` exits 1, commits nothing, records no render, and names the file, the proposal and both ways on: merge it, or delete the proposal to decline it. After either, it commits. Write `test_R3_proposals_for_the_repos_own_files_dont_stop_the_commit`. Run them. Expected: the first fails.
  2. Refuse before anything is staged, for proposals whose file isn't in `preexisting` of `installed.json`. Change the two tests of `test_update.py` that commit over a conflict and read the note.
  3. Run `uv run pytest`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 4: Refuse to save a recipe it can't store

`fix(recipes): Refuse to save an incomplete recipe`

- Files: change `src/alpha/recipe_cli.py`, `src/alpha/cli.py`, `skills/install/new-project.md`, `docs/specification.md`; test `tests/integration/test_recipe_cli.py`.
- Interfaces: none.
- Steps:
  1. Write `test_R44_saving_a_recipe_without_templates_is_refused`: `alpha recipe save` of an adopted recipe exits 1, writes nothing and says that it runs one repo's own tools and has no templates to save; a drafted recipe is saved as before. Run it. Expected: fails with `KeyError: 'templates'`.
  2. Refuse it, and give every save refusal exit code 1, as the Commands table says; correct the guide that names 3.
  3. Run `uv run pytest`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 5: Void a proof when the kit recipe changes

`fix(recipes): Tie a proof to the kit recipe`

- Files: change `src/alpha/recipes.py`, `src/alpha/answers.py`, `src/alpha/recipe_cli.py`, `docs/specification.md`; test `tests/integration/test_recipe_cli.py`.
- Interfaces: none.
- Steps:
  1. Write `test_R44_a_kit_recipe_edit_voids_the_proof`: an adopted recipe that extends `python`, proven, is refused by `alpha answers check` once a command it takes from the kit recipe changes, naming `alpha recipe try`; a kit change it doesn't take leaves the proof. Run it. Expected: fails.
  2. Hash the merged recipe instead of the raw entry, in one function its three callers share.
  3. Run `uv run pytest`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 6: Keep task folders on purge

`fix(alpha): Keep task folders when alpha is purged`

- Files: change `src/alpha/owners.py`, `src/alpha/purge.py`, `skills/purge/SKILL.md`, `docs/specification.md`; test `tests/integration/test_purge.py`, `tests/unit/test_owners.py`.
- Interfaces: none.
- Steps:
  1. Write `test_R12_purge_keeps_task_folders`: a committed task folder that names `/alpha:plan` stays byte for byte, and its mentions don't stop the purge; the rendered files of `docs/alpha/` go. Write `test_R12_purge_keeps_what_alpha_did_not_render`. Run them. Expected: fail.
  2. Delete the tracked files under `docs/alpha/` that the render or the render base holds, and nothing else there. `DELETED_FOLDERS` also says what the scan of kept files skips and what counts as a pointer to alpha: the scan keeps skipping the task folders. Say in the skill what stays.
  3. Run `uv run pytest`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 7: Link a project's own requirements

`feat(alpha): Link a project's own requirements doc`

- Files: change `src/alpha/render/docs.py`, `docs/specification.md`; test `tests/unit/test_render_docs.py`.
- Interfaces: none.
- Steps:
  1. Write `test_R6_linked_requirements_render_as_a_link`: with requirements done and `documentation.existing.requirements = "docs/specification.md"`, the specification links to it and holds no requirements table; without the key it is as today. Run it. Expected: fails, a table.
  2. Use the see-line the other linked areas use.
  3. Run `uv run pytest`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 8: Commit a project's own licence

`fix(alpha): Commit a project's own licence file`

- Files: change `src/alpha/gitops.py`; test `tests/integration/test_apply.py`.
- Interfaces: none.
- Steps:
  1. Spike: set up a new project whose answers name their own `license_file`, and record `git status --porcelain` after `alpha commit` (unverified: build-log-2-structural-merges.md, Task 8 Ruling 4 says the file stays untracked). When the tree is clean, stop: the task ends with that Ruling and a test that pins it.
  2. Write `test_R1_a_project_with_its_own_licence_ends_clean`. Run it. Expected: fails on the untracked file.
  3. Commit the file with the group that holds the root docs.
  4. Run `uv run pytest`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 9: Read Rust and TypeScript test names

`feat(hooks): Read Rust and TypeScript test names`

- Files: change `project-files/checks/consistency.py`, `docs/specification.md`; test `tests/integration/checks/test_consistency.py`.
- Interfaces: produces a reader of the requirement ids a test file names, in all three forms.
- Steps:
  1. Write `test_R29_a_rust_test_names_its_requirement` (`fn test_r7_totals()`) and `test_R29_a_typescript_title_names_its_requirement` (`it("R7 adds the totals")`, and with `test(`, `describe(`, `.each` and `.only`): the requirement counts as tested. A title inside a comment or another string doesn't, nor does `R70` for R7. Run them. Expected: fail with `consistency/untested-requirement`.
  2. Read a Rust name from the defined names and a title from the source, since the reader of names blanks strings. Time it on a 5,000-line test file: under one second, in a test with a time limit.
  3. Run `uv run pytest`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 10: Name requirements and their tests

`feat(alpha): Name requirements and their tests`

- Files: change `src/alpha/answers.py`, `src/alpha/render/docs.py`, `src/alpha/render/area_docs.py`, `project-files/checks/consistency.py`, `skills/install/areas/requirements.md`, `skills/brainstorm/SKILL.md`, `skills/plan/SKILL.md`, `skills/do/playbooks/feature.md`, `docs/specification.md`, `docs/alpha/features/2026-12-17-alpha-overhaul/change-list.md`; test `tests/unit/test_answers.py`, `tests/unit/test_render_docs.py`, `tests/integration/checks/test_consistency.py`, `tests/end-to-end/test_install_slow.py`, `tests/fixtures/answers_valid.json`, `tests/fixtures/golden/python-ml-single/files.txt`, `tests/fixtures/golden/web-ts-plus-python-api/files.txt`.
- Interfaces: consumes Task 9's reader. Produces `Requirement.name: str` and `Requirement.test: str`, `""` when no test exists yet.
- Steps:
  1. Write `test_R36_a_product_requirement_needs_a_name`: no name, one word, four words or a capital is refused, saying how to write it; an id that isn't `R<n>`, or one listed twice, is refused. Write `test_R6_the_requirements_table_names_tests`: columns ID, Requirement, Acceptance check, Test; the first cell is `R1 (share-links)`; an absent test shows `planned`. Write `test_R29_a_planned_requirement_needs_no_test`. In `test_install_slow.py`, `test_R1_a_new_projects_planned_requirements_pass`. Run them. Expected: fail.
  2. Parse, render, and let the check accept a bare `planned`. Correct CONTRIBUTING's Testing sentence and each guide that shows a requirement.
  3. Add C75 (requirement-tests) to the change list. Re-record the pins. Expected: only requirement tables and the Testing sentence change; list every changed file and compare it with this task's Files.
  4. Run `uv run pytest`. Expected: all pass. Commit with the trailer `Change-list: C75 (requirement-tests)`.

## Task 11: Give glossary terms avoided words

`feat(alpha): Give glossary terms avoided words`

- Files: change `src/alpha/core_areas.py`, `src/alpha/render/area_docs.py`, `skills/install/areas/architecture.md`, `docs/specification.md`; test `tests/unit/test_core_areas.py`, `tests/unit/test_render_area_docs.py`, `tests/integration/checks/test_consistency.py`.
- Interfaces: produces `Term.avoid: tuple[str, ...]` and `Term.code: tuple[str, ...]`, both empty by default.
- Steps:
  1. Write `test_R29_a_term_takes_avoid_and_code`: both optional; a word that is another term, or avoided by two terms, is refused. Write `test_R29_the_glossary_lists_avoid_and_code`: the columns are there when any term has one, else the table is as today. Write `test_R29_a_projects_avoided_word_is_a_finding` on a rendered glossary. Run them. Expected: fail.
  2. Parse, render in the form the consistency check reads, and tell the guide when to ask.
  3. Run `uv run pytest`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 12: Record consistency reviews

`feat(hooks): Record consistency reviews`

- Files: create `project-files/agents/consistency-reviewer.md`, `project-files/hooks/consistency_record.py`, `tests/integration/hooks/test_consistency_record.py`; change `project-files/hooks/review_record.py`, `project-files/hooks/_common.py`, `project-files/hooks/guard_bash.py`, `src/alpha/generate.py`, `src/alpha/render/claude_settings.py`, `docs/specification.md`, `docs/alpha/features/2026-12-17-alpha-overhaul/change-list.md`; test `tests/unit/test_render_settings.py`, `tests/integration/test_apply.py`, `tests/fixtures/golden/python-ml-single/files.txt`, `tests/fixtures/golden/web-ts-plus-python-api/files.txt`, `tests/fixtures/golden/adoption/commands.txt`.
- Interfaces: produces the agent `consistency-reviewer` and `.claude/alpha/state/consistency.json`: the judged tree and, per finding, its name, both quotes with their files, what contradicts, and the confirming run.
- Steps:
  1. Write in `test_consistency_record.py`: `test_R30_a_quote_not_in_its_file_is_refused` (naming the quote and the file), `test_R30_a_quote_may_wrap`, `test_R30_a_finding_needs_a_second_agents_yes`, `test_R30_the_same_agent_cant_confirm_itself`, `test_R30_a_confirmed_finding_is_recorded`, `test_R30_a_rejected_finding_is_dropped`, `test_R30_a_changed_tree_voids_the_record`. Run them. Expected: fail, no such hook.
  2. Write the hook on SubagentStop: a first run's findings are kept as unconfirmed; a run with another `agent_id` confirms or rejects each. Move what it shares with `review_record.py` (the last turn, the json block, sending back with a retry limit) into one module both use; copy nothing.
  3. Write the agent: it reads the whole specification and glossary, reports only contradictions with two verbatim quotes, and edits nothing. The command guard holds it read-only as it does the principles reviewer.
  4. Add C76 (consistency-record) to the change list and re-record the pins. Expected: the settings entry and the two files in the three pin files, nothing else.
  5. Run `uv run pytest`. Expected: all pass. Commit with the trailer `Change-list: C76 (consistency-record)`.

## Task 13: Run the consistency review where it counts

`feat(alpha): Run the consistency review in builds`

- Files: change `skills/execute/reviews.md`, `project-files/skills/audit/SKILL.md`, `docs/specification.md`; test `tests/unit/test_skills.py`.
- Interfaces: consumes Task 12's agent and record.
- Steps:
  1. Write `test_R30_reviews_and_audit_name_the_consistency_reviewer`. Run it. Expected: fails.
  2. At a checkpoint and at a build's end, when the specification or the glossary changed since the last recorded tree, start one consistency reviewer, then a second to judge its findings; fix what is confirmed as review findings are fixed. The audit skill runs the same pair once.
  3. Run `uv run pytest`. Expected: all pass; when the audit skill's text moves a pin, stop and report it. Commit by the commit skill.

## Task 14: Draft a project's model

`feat(alpha): Draft a project's model from its code`

- Files: create `skills/model/SKILL.md`; change `skills/install/adopt.md`, `skills/install/areas/requirements.md`, `skills/install/areas/architecture.md`, `README.md`, `docs/specification.md`; test `tests/unit/test_skills.py`.
- Interfaces: consumes Task 10's names and tests, Task 11's columns, Task 12's reviewer.
- Steps:
  1. Write `test_R52_adoption_names_the_model_skill`, and add the skill to the list `test_prompts_name_only_what_exists` reads. Run them. Expected: fail.
  2. Write the skill: read the project's docs and code; draft the glossary with avoided words and code names, the component map with calls and packages, and each requirement with the tests that name it; show the draft; save each part the user confirms with `alpha answers write`; then run an update by the update skill's steps. In an adoption it drafts before `alpha apply`, runs the consistency check after it, and leaves the consistency review to the next session, since hooks load when a session starts.
  3. Try it once on `~/workspace/mental`'s docs as a reader only, writing the draft to scratch: record in the report what it got wrong and fix the skill.
  4. Run `uv run pytest`. Expected: all pass, no pin changes. Commit by the commit skill.

## As built

Where the build differs from the tasks above; the rulings and their reasons are in the build log.

- **Task 1.** Every reader of a git patch shares one command and one path reader in `_common.py`. The scan also covers text files that `.gitattributes` hides, and Stop says so when git can't show the changes.
- **Task 2.** With an unreadable principles file the merge gate blocks, and Stop blocks a session that changed files, after scanning for secrets. C77 (restore-message) gives every such message one text.
- **Task 3.** A file that still holds one of alpha's conflict markers is refused too, and a deleted proposal declines its change. The execute skill merges proposals in an unattended build.
- **Task 5.** Only the checks an adopted recipe takes from the kit recipe count, not its CI steps or rules.
- **Task 6.** Its tests are named for R18 (purge-removes-alpha). Purge stops at a file of the user's in `.claude/alpha/` that git has no copy of, and lists links to what it deleted. Hooks left by an older alpha are replaced at install and update.
- **Task 8.** An update commits the licence file the answers name, and a linked doc must be committed first.
- **Task 9.** C74 (package-rule) went in after it; an adopted repo keeps the old text.
- **Task 10.** C75 (requirement-tests) moved four pin files. `alpha update` writes a requirement's Test cell, in the commit that adds the test.
- **Task 12.** C76 (consistency-record) moved four pin files. The shared report reading is in `_common.py`, and neither record hook runs from Bash.
- **Task 13.** The pair of agents runs before the principles review, once per checkpoint and once at the end.
- **Checkpoints.** One ran, after Task 9; the final review covers the rest.

## Known limits

- A requirement left at `planned` is never reported as untested.
- alpha's and mental's own requirements get names and tests in stage 4, when both move to 3.0.
- The consistency review judges prose; a contradiction it misses isn't caught by any check.
