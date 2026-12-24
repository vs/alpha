# Compact docs: plan

Status: approved by the user on 2026-12-24, built with subagents, in this checkout
Spec: specification.md · Research: research.md

Bring alpha's core docs to 7,000 words. The finished folders go first, then the kit text gets shorter (Tasks 2 to 5), then alpha's own specification (Tasks 6 and 7), and last this repo's files are updated from the kit and its hand-written docs cut (Tasks 8 and 9). Tasks 2 to 5 each change the pins and build on one another in order; Task 7 needs Task 6; Task 8 needs Tasks 2 to 5; Task 9 needs all.

## Global constraints

- The files in the spec's Targets table hold at most 7,000 words together, counted by whitespace (`wc -w`).
- Every requirement id and name (52), rule number (27) and principle id (37) of v3.0.0 stays.
- No prompt under `skills/`, `agents/` or `project-files/` changes; under `project-files/` only `hooks/review.py` does.
- Cut whole sentences and copies first; reword only what must stay.
- The new wording of principles, working rules and communication rules is the spec's, verbatim.
- A task that changes generated text records the pins in the same commit: `ALPHA_GOLDEN=record uv run pytest tests/end-to-end/test_pins.py`, where each recorded pin's test fails with `recorded <name>` (verified: `tests/end-to-end/test_pins.py`, `check_pin`), then the same without the variable, which passes. Read the pins' diff: a changed line that isn't doc text, a principle or a dropped key is a bug.
- An assertion on old wording changes to the new wording in the same commit; no test of behavior is deleted or loosened, but for Task 1's three.

## Review Focus

1. A project that dropped a principle updates: its override still reaches every session. Test: Task 2, `test_F5_the_file_holds_no_default`.
2. A `principles.toml` still in the 3.0.0 form is read by the new hooks: they decide the same. Test: Task 2, `test_F5_a_principle_without_active_is_reviewed`, both forms.
3. The last compliance step is dropped, not done: its reason still shows. Test: Task 5, `test_F7_a_finished_plan_shows_only_counts`.
4. `alpha purge` runs on a project with the shorter `CONTRIBUTING.md`: no line that names alpha is left and no kept rule is lost. Test: Task 4, `tests/unit/test_purge_removers.py` and `tests/integration/test_purge.py`.
5. A user edited a line the kit shortened: the update proposes a merge and overwrites nothing. Test: `tests/integration/test_update.py`, which has this case; Task 4 runs it.

## Checkpoints

- After Task 5: the kit's text and the principles file's form are final, and Tasks 8 and 9 generate this repo's docs from them.

## Run needs

None.

## Task 1 (drop-folders): Delete the finished task folders

`docs(alpha): Delete the finished task folders`

- Files: create `docs/known-limits.md`; change `docs/alpha/features`, `docs/alpha/bug-fixes`, `tests/helpers.py`, `tests/integration/test_golden_license.py`; test `tests/unit/test_specification.py`.
- Interfaces: consumes nothing; produces nothing.
- Steps:
  1. Write `docs/known-limits.md`, at most 60 words: a title and one bullet for each of guard-on-failure, push-by-config, unread-markers, blocked-final-review and ci-main-name, from the Known limits of `docs/alpha/features/2026-12-17-alpha-overhaul/plan-5-subtract-release.md`. Check each against the code first; one that no longer holds is left out, with a Ruling.
  2. `git rm -r docs/alpha/features docs/alpha/bug-fixes tests/integration/test_golden_license.py`.
  3. In `tests/unit/test_specification.py` delete `test_F2_change_list_accounts_for_every_old_id`, `test_release_notes_name_changed_rows`, `OVERHAUL`, `OLD_ID` and `RENAMED_COMMANDS`, and fix the module docstring. In `tests/helpers.py` delete `NEEDS_APPROVAL`, `change_rows`, `history_file`, `fetch_from_origin` and `shallow`, with imports only they used.
  4. Run `git ls-files docs/alpha/features docs/alpha/bug-fixes`. Expected: no output.
  5. Run `uv run pytest`, `uv run ruff check --extend-exclude .claude`, `uv run pyright` and `mise run ci`. Expected: all exit 0.
  6. Commit by the commit skill; the body says why the three tests went.

## Task 2 (lean-principles-file): Leave defaults out of principles.toml

`refactor(alpha): Leave defaults out of principles`

- Files: change `src/alpha/principles.py`, `project-files/hooks/review.py`, `defaults/defaults.toml`, `src/alpha/render/docs.py`, `tests/fixtures/golden`; test `tests/unit/test_principles.py`, `tests/integration/test_defaults.py`, `tests/integration/test_update.py`, `tests/integration/hooks/test_review.py`.
- Interfaces: consumes nothing; produces `render_principles(data: dict[str, Any]) -> str`, unchanged in signature, whose text Tasks 3 to 5 and 8 render.
- Steps:
  1. Write `test_F5_the_file_holds_no_default`: from answers with a project-scope `drop` of `lean-structure`, reading `render_principles(build_principles(…))` back gives no principle a `rationale`, `applies`, `core`, empty `override`, empty `params` or empty `component_params`; no active one has `active`; each inactive one's keys are `id` and `active`, and `lean-structure`'s are `id`, `active` and `override`, which `_common.overrides_in_effect` returns; rendering what was read back gives the same text; data with no `principles` renders.
  2. Write `test_F5_a_principle_without_active_is_reviewed`, parametrized over the lean form and the full 3.0.0 form: the brief lists the active reviewer principles and not the inactive ones, the same for both.
  3. Write `test_F4_principles_carry_no_rationale`: 37 principles, none with `rationale`.
  4. Run the three. Expected: they fail on the keys still there, and the lean brief lists no principle.
  5. In `principles.py` drop `rationale`, `applies` and `core` from `_principle`. Write `_lean(p: dict[str, Any]) -> dict[str, Any]`, which `render_principles` applies to each entry of `data["principles"]` when there is one, without changing `data`. Shorten `_HEADER` to one comment line: `# This project's principles and the settings its hooks read.`
  6. In `review.py` a missing `active` counts as true, as in `_common.principle_applies`. Delete each `rationale` under `[[principles]]` in `defaults.toml`. `CLAUDE.md`'s sentence becomes "`docs/alpha/principles.toml` holds their parameters and overrides."
  7. In `test_update.py`, where three tests index `active` on what they read from the file, read it with a default of true.
  8. Record the pins. Run `uv run pytest`, lint and types. Expected: exit 0.
  9. Commit by the commit skill.

## Task 3 (short-principles): Shorten 23 principles

`feat(defaults): Shorten 23 principles`

- Files: change `defaults/defaults.toml`, `tests/fixtures/golden`; test `tests/integration/test_defaults.py`, `tests/integration/hooks/test_session_context.py`.
- Interfaces: consumes nothing new; produces the statements Task 8 brings into this repo.
- Steps:
  1. In `test_defaults.py` change the asserted phrases to ones of the spec's new statements that carry the same rule: `fix-at-the-root` "every caller" and "keeps its error handling and validation"; `code-over-comments` "license", "constraint", "public API", "issue" and "renaming"; the others as they still stand. Run it. Expected: fails on the old statements.
  2. Copy the 23 statements from the spec's Principles table. Compare them by script: parse that table, load `defaults.toml`, and print each id whose statement differs. Expected: no output.
  3. Record the pins. Run `uv run pytest`. Expected: exit 0.
  4. Commit by the commit skill; the body says the rules stay and the examples go.

## Task 4 (short-templates): Shorten the generated docs

`feat(alpha): Shorten the generated docs`

- Files: change `src/alpha/render/docs.py`, `src/alpha/render/area_docs.py`, `src/alpha/repo_checks.py`, `tests/fixtures/golden`; test `tests/unit/test_render_docs.py`, `tests/unit/test_render_area_docs.py`, `tests/unit/test_purge_removers.py`, `tests/integration/test_generate.py`, `tests/integration/test_apply.py`, `tests/integration/test_purge.py`, `tests/integration/test_render_tooling.py`, `tests/integration/test_adopt.py`, `tests/integration/test_update.py`.
- Interfaces: consumes nothing; produces the templates Task 8 renders.
- Steps:
  1. Change `test_claude_md_has_working_rules` to the spec's working and communication rules, exactly and in order, and assert there is no `## Definition of done`. Change the other wording assertions to the text below. Run `uv run pytest tests/unit/test_render_docs.py tests/unit/test_render_area_docs.py`. Expected: they fail on the old text.
  2. `CLAUDE.md` in `docs.py`: the spec's rules, with the generator rule's end still depending on CI; no Definition of done, no `Code: … Tests: … Not checked: …` line, no test-suite paragraph, no "(CI runs the same checks)". Commits: "Follow the commit skill (`.claude/skills/commit/SKILL.md`): <convention> commits, scopes <scopes>; the commit-msg hook checks the form, not the scope.", then with feature branches "Work on a branch and open a pull request into main." Docs: the links alone.
  3. `CONTRIBUTING.md` in `docs.py` and `area_docs.py`:
     - Working with alpha: "`/alpha:install` set up this process." or, with steps, "`/alpha:install` adopted this repo; run again, it carries out the next step of `docs/alpha/adoption.md` while one is left."; "`/alpha:update [request]` updates alpha's files, changes an answer or settles a product area."; "`/alpha:do <task>` works a task straight away."; "`/alpha:brainstorm <task>` specs it first; `/alpha:plan`, then `/alpha:execute` or `/alpha:autopilot`, build it."; "`/alpha:hooks-off` switches the hooks off, `/alpha:install` back on; `/alpha:purge` removes alpha."
     - Checks: "`mise run check` runs every component's checks and the repository checks below, but for the weekly ones.", then "In `checked_by`, `ci:<check>` names a row; `ci:tree` is CI failing when the checks changed the tree, `ci:diff-coverage` when a pull request's tests cover less of its changed lines than `testing.diff_coverage`."
     - Commit convention: types, scopes, and "At most 50 characters, imperative, no trailing period; body lines wrap at 72."
     - Testing: the table, then "Tests live in `tests/<level>/`. One that covers an acceptance check is named for its requirement: `test_R1_<words>` in Python, `test_r1_<words>` in Rust, a title that starts with `R1` and a space in TypeScript."
     - Documentation: "alpha's docs live in `docs/alpha/`.", where user docs live, the table, and "The Stop hook blocks a change to these paths without its docs."
     - Branching: "Small commits straight to the main branch, each leaving the checks green." or "Short-lived branches merged into main through pull requests. Rebase on main into small, ordered commits and push with --force-with-lease; the hooks block a plain --force and any rewrite of main." The reviewer paragraph goes.
     - Build, CI and hosting: one sentence naming the workflow and when it runs; the command table and the closing hosting sentence go.
     - Security: "Locally, secrets live in `.env` files, which git ignores." and "Claude can't edit these; lockfiles change only through the package manager."
  4. `dependencies.md`: Policy is "Every new direct dependency gets a row below, with the reason; the Stop hook checks.", "Lockfiles pin every version; only the package manager changes them." and the upgrading line; the sentence under Log goes. The log's four columns stay.
  5. `docs/alpha/specification.md`: leave out the Errors and Auth sections while their area is open, since Not settled yet lists them.
  6. Record the pins. Run `uv run pytest`, lint and types. Expected: exit 0, purge's tests included.
  7. Commit by the commit skill.

## Task 5 (finished-plan): Show a finished plan as counts

`feat(alpha): Show a finished plan as counts`

- Files: change `src/alpha/render/area_docs.py`, `tests/fixtures/golden`; test `tests/integration/test_adopt_steps.py`.
- Interfaces: consumes nothing; produces `adoption_doc(a: Answers) -> str | None`, unchanged in signature.
- Steps:
  1. Write `test_F7_a_finished_plan_shows_only_counts`: with one done and one dropped step, the doc has the Progress table with both counts, the dropped step's section and reason, and doesn't name the done step; with a pending step added, the done step's row and section are back; with no steps there is still no doc. Run it. Expected: fails, since the done step is there.
  2. When every step is done or dropped, `adoption_doc` renders the title, "Every step of this plan is settled.", the Progress table and the dropped steps' sections. Record the pins if they change.
  3. Run `uv run pytest`. Expected: exit 0.
  4. Commit by the commit skill.
  5. F10 (clean-update), with no commit of its own: in the build's scratch, `git worktree add --detach` v3.0.0 and, with its `bin/alpha` and the answers of `tests/fixtures/scenarios/python-ml-single.json`, run `apply`, `bootstrap` and `commit` on an empty folder; then run this branch's `bin/alpha update <folder> --dry-run`. Expected: exit 0 and no line that starts with `conflict`. A conflict is a bug to fix in Tasks 2 to 5's code. Remove the worktree.
  6. Run `uv run pytest -m slow`. Expected: exit 0. Record both results in the ledger.

## Task 6 (clause-map): Place every clause of the old requirements

`test(alpha): Prove the clauses no test held`

- Files: create `docs/alpha/refactorings/2026-12-24-compact-docs/clauses.md`; change `tests/unit`, `tests/integration`.
- Interfaces: consumes `docs/specification.md` as it stands; produces `clauses.md`, whose `text` rows Task 7 must state.
- Steps:
  1. Write `clauses.md`: a table `Requirement | Clause | Held by`, with a row for each separate claim in the Requirement and Acceptance check cells of R1 to R52. Held by is either `tests/<file>::<test>`, where the test's body, read and not only its name, asserts the claim, or `text`, for what the shorter specification must say: the row's main promise, and any claim no test can hold (R38, R39, R52).
  2. For a claim with neither, write a test named `test_R<n>_<words>` in the file its Test cell names, asserting the old clause. Expected: it passes at once, since the code already behaves so. If it fails, the old specification was wrong: record a Ruling and a question, and don't change the code.
  3. Prove the references: a script reads every `tests/…::…` in `clauses.md` and prints each whose file lacks `def <test>(`. Expected: no output. Then `grep -c '| *|$' docs/alpha/refactorings/2026-12-24-compact-docs/clauses.md`. Expected: `0`.
  4. Run `uv run pytest`. Expected: exit 0.
  5. Commit by the commit skill. When no test was missing, the subject is `docs(spec): Map the old requirement clauses`.

## Task 7 (short-specification): Rewrite alpha's specification

`docs(spec): Cut the specification to 2,850 words`

- Files: change `docs/specification.md`, `src/alpha/apply.py`, `src/alpha/owners.py`; test `tests/unit/test_specification.py`, `tests/end-to-end/test_cli.py`.
- Interfaces: consumes `clauses.md`'s `text` rows from Task 6; produces the specification Tasks 8 and 9 link to.
- Steps:
  1. In `test_specification.py` add `test_F1_docs_stay_under_their_caps`, parametrized, with `docs/specification.md` at 2,850 words, and take the 9,000 limit out of `test_spec_shape`. Run it. Expected: fails with 8,999.
  2. Rewrite each section to the spec's target: Concepts 520, Rules 380, Families 480, Requirements 1,340, Commands 40. The five `##` headings, the `Term | Meaning | Avoid | Code` header, `<n>. **` rules and `R<n> (<name>)` rows stay; the requirement tables are `ID | Requirement | Test`. Concepts keeps the 22 terms with an Avoid list and answers, owner, render base, baseline, not-code folder, risk path, ledger and ruling. Families keeps Folder states, Areas, Files by owner, Checks, Recorded reasons, Build states and stops, and Branches and worktrees.
  3. Check each `text` row of `clauses.md` against the new text, and add the sentence that is missing.
  4. Compare the ids: `diff <(git show v3.0.0:docs/specification.md | grep -oE '^\| R[0-9]+ \([a-z0-9-]+\)|^[0-9]+\. \*\*') <(grep -oE '^\| R[0-9]+ \([a-z0-9-]+\)|^[0-9]+\. \*\*' docs/specification.md)`. Expected: no output.
  5. Point the docstring of `test_R50_startup_budget_bin_alpha_help_under_200_ms` at R50 (cli-startup) in `docs/specification.md`, and check that the comments in `apply.py` and `owners.py` still name a rule and a table that exist; change them if not.
  6. Run `uv run pytest` and `mise run ci`. Expected: exit 0, with no `glossary-claim`, `avoided-term` or `dead-id` finding.
  7. Commit by the commit skill.

## Task 8 (update-this-repo): Update this repo from the kit

`chore: Update alpha's files`

- Files: change `.claude/alpha/project.json`, `.claude/alpha/hooks/review.py`, `docs/alpha/principles.toml`, `docs/alpha/specification.md`, `docs/alpha/dependencies.md`, `docs/alpha/adoption.md`, `CONTRIBUTING.md`.
- Interfaces: consumes the kit as Tasks 2 to 5 left it; produces this repo's generated docs, which Task 9 trims by hand.
- Steps:
  1. Run `bin/alpha recipe try . alpha-python` in the build's checkout, since a proof is per checkout. Expected: exit 0 (verified: it passed in this checkout on 2026-12-24); it runs the whole default test suite, so give it ten minutes.
  2. Shorten the release steps with `bin/alpha answers write . --json`, sending the `releases` area whole, `process` being: "Bump the version in pyproject.toml, src/alpha/__init__.py and .claude-plugin/plugin.json, run uv lock and bin/alpha update ., all in one \"chore: Release X.Y.Z\" pull request. Once merged, tag vX.Y.Z on main and publish the GitHub release \"alpha X.Y.Z\" with its notes."
  3. Run `bin/alpha update . --dry-run`, then `bin/alpha update .`. Merge each proposal by hand: the new kit text, with this repo's own lines (the `slow` job, docs-only pull requests, the interpreters the tests download, the Exceptions rows). `CLAUDE.md` and `README.md` are only proposed; leave them to Task 9.
  4. Run `bin/alpha update . --dry-run`. Expected: only `CLAUDE.md` and `README.md` left, if anything.
  5. Run `mise run ci`. Expected: exit 0.
  6. Commit with `bin/alpha commit . --body '<why>'` and the attribution trailers. If it refuses over the two proposals, move them to Task 9 as a Ruling and stage the written files by path instead.

## Task 9 (short-root-docs): Cut the hand-written docs

`docs(alpha): Cut the root docs to the word limit`

- Files: change `CLAUDE.md`, `README.md`, `CONTRIBUTING.md`, `docs/alpha/dependencies.md`; test `tests/unit/test_specification.py`.
- Interfaces: consumes the generated docs of Task 8 and the specification of Task 7; produces the final word counts.
- Steps:
  1. Add `CLAUDE.md` at 1,200 and `README.md` at 400 to `test_F1_docs_stay_under_their_caps`. Run it. Expected: both fail.
  2. `CLAUDE.md`: the kit's text, then this repo's own lines as the spec lists them: a pointer to `bin/alpha --help` and `docs/specification.md`, `ALPHA_SOURCE`, `ALPHA_CONFIG_DIR`, re-recording `tests/fixtures/baseline-output/` when a pinned tool changes, `claude plugin validate .claude-plugin/marketplace.json`. Target 1,130.
  3. `README.md`: what alpha is, install, the two tracks in a sentence each, update, remove, prerequisites per stack, and a link to the specification. Target 350.
  4. `CONTRIBUTING.md`: one clause of reason per Exceptions row, path and check unchanged; this repo's own lines trimmed. Target 720. `dependencies.md`: a shorter why per row and no test count. Target 150.
  5. Read research.md's "Facts with only one home" and "Wrong today" and find each fact's place or its row in the spec's "What is lost", and each claim corrected or gone. A fact with neither goes back in, at the cost of other words.
  6. Run `wc -w docs/specification.md docs/alpha/principles.toml CLAUDE.md CONTRIBUTING.md README.md docs/alpha/dependencies.md docs/alpha/specification.md docs/known-limits.md docs/alpha/glossary.md docs/alpha/adoption.md`. Expected: `total` at most 7000.
  7. Run `uv run pytest`, `mise run ci` and `claude plugin validate .claude-plugin/marketplace.json`. Expected: exit 0.
  8. Commit by the commit skill.
