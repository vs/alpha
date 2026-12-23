# alpha 3.0, stage 5 (subtract-release): plan

Status: approved by the user on 2026-12-23, built with subagents, in a worktree
Spec: specification.md · Research: research.md · Built on: `overhaul/subtract-release` from `feat/alpha-overhaul` (745ec2c9)

Stage 5 deletes what 3.0 doesn't need, brings alpha's own code under the complexity rules it gives projects, and prepares the 3.0.0 release (F21 (subtraction), F22 (release-3), the rest of F18 (no-old-formats)). Tasks 1 to 8 change behavior or remove code. Tasks 9 to 16 reshape the complex functions behind the pins, one group of files each, and don't depend on each other. Task 17 turns the rules on, and Tasks 18 and 19 write the release. The merge into main, the tag and mental's upgrade come after the build, each at the user's word: see Release steps.

What is left was measured at 745ec2c9:

- **Complexity:** 77 findings in 48 functions, 52 of them of the three rules alpha gives Python projects (`C901` 32, `PLR0913` 12, `PLR0915` 8), 25 of `PLR0912` and `PLR0911`.
- **Clones:** `ALPHA_BASE=origin/main python3 .claude/alpha/checks/diff_checks.py duplication` names 7, so the pull request into main would fail.
- **Dead code:** none; vulture without the tests names only two false positives.
- **Requirements:** no Test cell says `planned`. Main has no commit the branch lacks.

## Global constraints

- **Behavior holds in Tasks 9 to 16.** No file under `tests/fixtures/golden/` and no existing assertion changes there; a test changes only where it calls a changed signature.
- **A pin moves only under its row**, named in a `Change-list:` trailer: C79 (suites-sentence) in Task 5, C81 (commit-count) in Task 8.
- **Split by job, never by length** (`lean-structure`). A new function has a name that says what it decides or returns. When a function has no second job, stop and ask for an Exceptions row instead of cutting it.
- **No new opt-out, config option or dependency**, but for Task 17's one entry for the tests.
- **`docs/specification.md` holds at most 9,000 words** (`wc -w`), and has exactly 9,000 now. Task 4 makes the room.
- **The hooks run on Python 3.9 far enough to say they need 3.11**, and `bin/alpha --help` and `session-start` start within 200 ms.
- **Copies.** The hooks and checks under `.claude/alpha/` change only through `bin/alpha update .` and `bin/alpha commit .`, run before each review, as a commit of its own.

## Review Focus

1. A shell command the guard splits differently after Task 9, such as an unclosed quote, a trailing backslash or `x"y "`: a protected path would slip through. Test: Task 9, `test_R21_bash_words_split_as_bash_does`.
2. A build whose tasks are all done but whose final review died: it must still read `interrupted` when its ledger says so, never `finished`. Test: Task 4, `test_R40_a_build_with_no_task_left_is_finished`.
3. An answers file with two mistakes: the first one reported stays the same, since the skills fix them in that order. Test: Task 12, `test_the_first_problem_reported_stays_first`.
4. An `alpha commit` that fails halfway: the proposals and the state file stay, so a rerun works. Test: Task 16, `test_R11_a_failed_commit_keeps_its_state`.
5. A `# ruff: noqa` inside a string or a Markdown file: no opt-out. Test: Task 6, `test_R21_a_whole_file_opt_out_needs_a_row`.

## Checkpoints

- After Task 8: every behavior change is in; Tasks 9 to 16 must hold it unchanged.
- After Task 11: the hooks and checks that guard the rest of the build are reshaped.
- After Task 14: the render's new input types are what Tasks 15 and 16 call.

## Run needs

None.

## Open questions

The user answered all three on 2026-12-23 as recommended; specification.md's Decisions holds the answers.

1. **Q63 (return-counts).** F21 also asks for no `PLR0911` (more than 6 returns) and `PLR0912` (more than 12 branches) in alpha's code, two rules alpha gives no project. Recommended: hold alpha to the three rules projects get. Every function over the branch count is over `C901` too, and five functions are only over the return count, all lists of early returns that read plainly, such as `merge.classify`. The tests stay outside the rules, as F21 has it: 13 findings there get one Exceptions row. Alternative: keep F21 as it is, and reshape those five as well.
2. **Q64 (release-notes-home).** F22 tests a 3.0.0 entry in `CHANGELOG.md`, but this repo has no such file: CONTRIBUTING.md puts release notes on GitHub. Recommended: write them as `release-notes.md` in this folder, test that file, and publish its text as the GitHub release. Alternative: start a `CHANGELOG.md`, and change the releases answer.
3. **Q65 (small-leftovers).** The earlier stages left a dozen small gaps. Recommended: fix the three a user can meet, in Tasks 6 to 8, and close the rest under Known limits. Alternative: drop Tasks 6 to 8 too.

Four new change-list rows, approved with the plan:

| Row | Verdict | What changes |
|---|---|---|
| C78 (finished-state) | changed | `alpha status --build` prints `State: finished` for a quiet build with no task left, instead of `stopped` (Q60 (finished-build)) |
| C79 (suites-sentence) | changed | `CLAUDE.md` says the hooks leave the full test suites "to one moment", not "to one checkpoint" (Q62 (checkpoint-word)) |
| C80 (file-opt-outs) | changed | `# ruff: noqa`, `# flake8: noqa` and `@ts-nocheck`, which turn a whole file's findings off, count as opt-outs that need an Exceptions row |
| C81 (commit-count) | changed | `alpha commit` prints `Committed 1 commit`, not `1 commits` |

## Spec changes this plan makes

With the approval, in the overhaul's `specification.md`: F21's rule list (Q63), F22's file and test name (Q64), and one Decisions row per answer. The four rows go into `change-list.md` with the approval's date.

## Task 1 (old-formats): Drop the last code for 2.x formats

`refactor(alpha): Drop the last 2.x format code`

- Files: change `src/alpha/apply.py`, `src/alpha/answers.py`, `src/alpha/core_areas.py`, `project-files/checks/review_dates.py`, `skills/update/SKILL.md`; test `tests/unit/test_specification.py`, `tests/integration/test_update.py`, `tests/integration/checks/test_review_dates.py`, `tests/unit/test_core_areas.py`, `tests/integration/test_adopt_steps.py`.
- Interfaces: consumes nothing; produces nothing later tasks call. Task 11 reshapes the shorter `check_osv`.
- Steps:
  1. Write `test_no_old_formats` in `tests/unit/test_specification.py`: no `.py` file under `src/` and `project-files/` holds `ignoreUntil`, `mutants`, `proven_hash` or the key `"decisions"`. Run it. Expected: fails, naming `src/alpha/apply.py` among others.
  2. Delete `_osv_renames`, `_effective_until`, `_IGNORE_UNTIL` and their call in `apply.py`; the `ignoreUntil` branch of `check_osv`, so an entry with only that key reads `has no effectiveUntil`; the messages for `decisions`, a step's `decision` and `proven_hash` in `answers.py`, which the unknown-key checks refuse anyway; the `run` and `mutants` messages in `core_areas.testing`; and the `ignoreUntil` bullet of the update skill. The `agent_workflow` message for `review_mode`, `max_lines` and `max_files` goes too, and `testing` and `agent_workflow` refuse unknown keys through `validate.known_keys`. The nameless findings `message_names.py` skips stay: the 2.x review notes are kept (Q56 (old-review-notes)).
  3. Delete the tests of the removed messages, and point `decision`'s case at the unknown-key message. Add one case to `test_review_dates.py`: an entry with `ignoreUntil` alone has no `effectiveUntil`.
  4. Run `uv run pytest tests/unit tests/integration/checks/test_review_dates.py tests/integration/test_update.py tests/integration/test_adopt_steps.py --dist worksteal`. Expected: all pass, `test_no_old_formats` included.
  5. Commit by the commit skill, with the reason C29 (osv-rename-once).

## Task 2 (clone-copies): Keep one copy of each new clone

`refactor(alpha): Keep one copy of seven clones`

- Files: create `tests/fixtures/component-edges/web.cjs.txt`; change `project-files/hooks/_common.py`, `project-files/checks/diff_checks.py`, `project-files/hooks/consistency_record.py`, `project-files/hooks/review_record.py`, `project-files/hooks/guard_bash.py`, `project-files/hooks/session_start.py`, `tests/helpers.py`; test `tests/integration/test_render_tooling.py`, `tests/integration/test_purge.py`, `tests/integration/test_rust_workspace.py`, `tests/integration/test_python_workspace.py`, `tests/integration/test_update.py`, `tests/integration/checks/test_diff_checks.py`.
- Interfaces: consumes nothing; produces `_common.git_output(root: Path, *args: str) -> str | None` (standard output as git wrote it, None when git fails or is missing) and `_common.reviewer_root(inp: dict[str, Any], agent: str) -> Path`, which exits 0 when the input is another agent's or the root is no checkout.
- Steps:
  1. Run `ALPHA_BASE=origin/main python3 .claude/alpha/checks/diff_checks.py duplication`. Expected: exit 1 and the 7 clones; this is the task's failing test.
  2. `diff_checks.py` uses `_common.matches` and loses its two copies. `guard_bash.git_output` moves to `_common`, and `session_start.git_out` goes, its callers stripping the output. Both record hooks open with `_common.check_python()`, `read_input` and `reviewer_root`.
  3. The expected dependency-cruiser config of `test_render_tooling.py` moves to the new fixture, whose `.txt` suffix jscpd doesn't read, compared byte for byte as today. Each block two test files share becomes one helper in `tests/helpers.py`; the one inside `test_purge.py` a function there.
  4. Run step 1's command again. Expected: exit 0. Run the changed test files and `tests/integration/hooks`. Expected: all pass.
  5. Commit by the commit skill.

## Task 3 (shared-load): Share the tests out between the workers

`test(alpha): Share the tests between idle workers`

- Files: change `pyproject.toml`.
- Interfaces: consumes and produces nothing.
- Steps:
  1. Set `addopts` to `-m 'not slow' -n 4 --dist worksteal`. The worker count stays 4: CI's machines have 4 cores, and an agent's run shares this one.
  2. Run `python3 .claude/alpha/hooks/stop_checks.py tests` with nothing else running. Expected: `tests passed: alpha`, in less time than the 651 s it took without the option (verified on 2026-12-23: 446 s with the option for the same 3,239 tests, though light commands ran beside it). When it isn't faster, revert, and record a Ruling.
  3. Commit by the commit skill, both times in the body.

## Task 4 (finished-state): Tell a finished build from a stopped one

`feat(alpha): Say when a quiet build is finished`

- Files: change `src/alpha/run_status.py`, `docs/specification.md`, `skills/autopilot/SKILL.md`; test `tests/integration/test_status_run.py`.
- Interfaces: consumes nothing; produces `State: finished, no activity for <age>` in `alpha status --build`.
- Steps:
  1. Write `test_R40_a_build_with_no_task_left_is_finished`: an hour after the last activity, a ledger whose every task has a `complete` or `blocked` line prints `State: finished, no activity for 1 h 0 min`; with one task left, or a plan whose tasks can't be counted, `State: stopped, …`; with a last line `Build: interrupted — …`, `State: interrupted at …`; two minutes after the last activity, `State: live, …`. Run it. Expected: fails, the first case prints `stopped`.
  2. Give `Run` the list of tasks left, which `describe` works out today, and let `_state` read it. The order is interrupted, live, finished, stopped.
  3. In the autopilot skill's section 1, `finished` goes the way it now describes by `Current: none, every task is complete or blocked`; `stopped` always resumes.
  4. In the specification: `stopped` is "none moved for 20 minutes and a task is left: autopilot resumes it without asking"; a new row, `finished`, is "quiet as long, with no task left". Make room: drop "(`planned: stage <n>`: the overhaul builds it then)" from the Requirements introduction, which Task 17 makes true, and "; a case not in its table doesn't exist" from the Families one, which "every case" already says.
  5. Run `uv run pytest tests/integration/test_status_run.py tests/unit/test_specification.py` and `wc -w docs/specification.md`. Expected: all pass, at most 9,000.
  6. Commit by the commit skill, naming C78 (finished-state) in the body.

## Task 5 (suites-sentence): Keep checkpoint for a plan's reviews

`docs(alpha): Keep checkpoint to a plan's reviews`

- Files: change `src/alpha/render/docs.py`, `tests/fixtures/golden/adoption/commands.txt`, `tests/fixtures/golden/python-ml-single/files.txt`, `tests/fixtures/golden/rust-cli/files.txt`, `tests/fixtures/golden/web-ts-plus-python-api/files.txt`; test `tests/end-to-end/test_pins.py`.
- Interfaces: consumes and produces nothing.
- Steps:
  1. In the four golden files, change "to one checkpoint: before" to "to one moment: before". Run `uv run pytest tests/end-to-end/test_pins.py`. Expected: fails, naming that line.
  2. Change `_TEST_RUN` the same way. Run it again. Expected: passes. `git grep -n checkpoint -- src project-files skills agents` names only a plan's reviews.
  3. Commit by the commit skill with `Change-list: C79 (suites-sentence)`. Then `bin/alpha update .` and `bin/alpha commit .`, which bring the sentence into this repo's `CLAUDE.md`.

## Task 6 (file-opt-outs): Read opt-outs of a whole file

`fix(hooks): Read opt-outs that cover a whole file`

- Files: change `project-files/hooks/_common.py`, `docs/specification.md`; test `tests/integration/hooks/test_guard_paths.py`, `tests/integration/checks/test_consistency.py`, `tests/integration/hooks/test_common.py`.
- Interfaces: consumes nothing; `_common.opt_outs` keeps its signature, so the file guard, the consistency check and the brief all read the new markers.
- Steps:
  1. Write `test_R21_a_whole_file_opt_out_needs_a_row`: an edit that adds `# ruff: noqa`, `# ruff: noqa: F401`, `# flake8: noqa` or `// @ts-nocheck` is blocked, naming the marker; the same edit with an Exceptions row for the path and rule passes; the text inside a string literal, or in a `.md` file, isn't an opt-out. Add one case to the consistency check's `opt-out-without-row` test. Run both. Expected: fails, the edits pass.
  2. Extend `_OPT_OUT` with the three markers, their rules read as `noqa`'s are; one without rules needs a row that names the marker, as a bare `noqa` does today.
  3. Say "at one place or in one file" in the glossary's `opt-out` row. Run the three test files and `python3 project-files/checks/consistency.py`. Expected: all pass, no finding in this repo.
  4. Commit by the commit skill, naming C80 (file-opt-outs) in the body.

## Task 7 (broken-recipe): Name a broken recipe an entry extends

`fix(recipes): Name a broken recipe an entry extends`

- Files: change `src/alpha/recipes.py`; test `tests/integration/test_recipe_cli.py`.
- Interfaces: consumes nothing; `RecipeBook.data(stack) -> dict[str, Any]` keeps its signature and now raises `RecipeError` for a recipe that doesn't validate.
- Steps:
  1. Write `test_R44_a_broken_recipe_an_entry_extends_is_named`: with `rules = 3` in a recipe of the user's own folder, `alpha recipe check` of an adopted entry that extends it exits non-zero, prints that file's path and `rules`, and no traceback. Run it. Expected: fails with a traceback.
  2. `data` validates the recipe as `get` does before returning its TOML, through one shared function that finds and reads the file.
  3. Run `uv run pytest tests/integration/test_recipe_cli.py tests/integration/test_adopted_recipes.py tests/unit/test_recipes.py`. Expected: all pass.
  4. Commit by the commit skill.

## Task 8 (commit-count): Count one commit as one

`fix(alpha): Print one commit in the singular`

- Files: change `src/alpha/cli.py`, `tests/fixtures/golden/python-ml-single/commands.txt`, `tests/fixtures/golden/rust-cli/commands.txt`, `tests/fixtures/golden/web-ts-plus-python-api/commands.txt`; test `tests/end-to-end/test_pins.py`.
- Interfaces: consumes and produces nothing.
- Steps:
  1. Change `Committed 1 commits` to `Committed 1 commit` in the three golden files, two places each. Run the pins. Expected: fails there.
  2. Fix the message in `_show_commits`, which `alpha purge` prints through too. Run the pins. Expected: pass; the adoption pin still says `Committed 5 commits`.
  3. Commit by the commit skill with `Change-list: C81 (commit-count)`.

## Task 9 (hook-entries): Split the hooks' entries by job

`refactor(hooks): Split each hook's entry by job`

- Files: change `project-files/hooks/_common.py`, `project-files/hooks/accept.py`, `project-files/hooks/commit_msg.py`, `project-files/hooks/guard_bash.py`, `project-files/hooks/guard_paths.py`, `project-files/hooks/post_edit.py`, `project-files/hooks/session_start.py`; test `tests/integration/hooks/test_guard_bash.py`.
- Interfaces: consumes `_common.git_output` from Task 2; produces `_common.edited_path(inp: dict[str, Any], tools: Collection[str], key: str = "file_path") -> tuple[dict[str, Any], str]`, the tool's input and the path it edits, exiting 0 when the call is none of these tools.
- Steps:
  1. Write `test_R21_bash_words_split_as_bash_does`: a table of commands and words (`x"y "z`, `a#b #c`, `'a;b'&&c`, a trailing backslash, `"a\"b"`, a newline as `;`, an unclosed quote giving None), and 200,000 characters of each of `'`, `\` and `a"'` within 2 s. Run it. Expected: passes on today's code; it pins the behavior.
  2. `bash_words` becomes one pattern matched from token to token: blanks and comments, a newline, a run of operators, or a word made of plain characters, escapes and closed quotes; no match means an open quote. Verified on 2026-12-23: 6,973,474 random commands of up to 14 characters split the same as today's code, and step 1's long inputs take at most 0.01 s.
  3. `heavy_slot`: `_take_slot(files, deadline)` returns the locked file or None, and the context manager only holds and releases it.
  4. `commit_msg.check`: the header's rules and the body's rules are two functions.
  5. `guard_paths.main` and `post_edit.main` start with `edited_path`. The first then runs three guards in today's order: the wiring (`_guard_wiring`), the principles file, the weakened check (`_guard_checks`). The second loops over `_run_file_command(comp, key, …)`.
  6. `session_start.main`: `_start_session(root, inp)` records the session's base, and `_warnings(root, unreadable)` collects what is wrong.
  7. Run `uv run pytest tests/integration/hooks --dist worksteal` and the pins. Expected: all pass. `uv run ruff check --select C901,PLR0913,PLR0915` on the six files finds nothing.
  8. Commit by the commit skill.

## Task 10 (stop-and-brief): Split the stop checks and the brief

`refactor(hooks): Build stop checks and brief in parts`

- Files: change `project-files/hooks/stop_checks.py`, `project-files/hooks/review.py`; test `tests/integration/hooks/test_stop_checks.py`, `tests/integration/hooks/test_review.py`.
- Interfaces: consumes nothing; produces `file_problems(root, principles, changed, base, session) -> list[str]`, the checks that run no command, and `run_problems(root, principles, changed, deadline) -> list[str]`, the commands and the repository checks. They replace `find_problems` and its `run_commands` flag: a subagent's stop calls only the first.
- Steps:
  1. `file_problems` joins four checks, each a function of its own: tests missing, dependency reasons, migrations (there already) and docs with code. They share one `Changed` tuple: the components changed and each one's files.
  2. `repo_check_problems`: `_wanted_checks(principles, changed)` picks the entries, and `_repo_check_result` turns one run's status into problems.
  3. `parse_added` reads hunks through one generator, `_added_lines(diff)`, that yields the path, line number and text.
  4. `review.brief`: picking the part and remembering the brief stay. Each section of the text is a function that returns its lines or none, listed in one tuple in today's order, all taking one `Briefed` record: the scope, the part's files, the principles and the root. `_section(title, lines)` writes the heading.
  5. Run `uv run pytest tests/integration/hooks --dist worksteal` and the pins. Expected: all pass, the brief's text unchanged. The three rules find nothing in the two files.
  6. Commit by the commit skill.

## Task 11 (check-scripts): Split the check scripts by job

`refactor(hooks): Split the check scripts by job`

- Files: change `project-files/checks/consistency.py`, `project-files/checks/ratchet.py`, `project-files/checks/review_dates.py`; test `tests/integration/checks/test_consistency.py`, `tests/integration/checks/test_ratchet.py`, `tests/integration/checks/test_review_dates.py`.
- Interfaces: consumes Task 1's shorter `check_osv`; produces nothing other tasks call.
- Steps:
  1. `consistency.scan`: a `Lints` record (the lint list, the configured levels, clippy's config, where to turn one on) is built by `read_lints(project)`. Then `row_findings`, `row_lint_findings` and `opt_out_findings` each return findings, and `scan` joins them and drops the excused ones.
  2. `configured_levels`: `_lint_entries(data)` yields the tool, name and level of one Cargo.toml's tables. `vocabulary`: a `Usage` record holds the terms and names used, `_read_names` fills it with the avoided-term findings, and `_unrealized` returns the glossary-claim ones.
  3. `ratchet.main`: `_command_for(entry, …)` chooses the command, `_run_findings` runs it and refuses unreadable output, and `_judge` compares with the baseline. Every exit code and message stays.
  4. `review_dates.check_osv`: `_toml_problem` explains a file that doesn't parse, and `_entry_problems` judges one entry.
  5. Run `uv run pytest tests/integration/checks tests/integration/test_baseline.py --dist worksteal` and the pins. Expected: all pass. The three rules find nothing in the three files.
  6. Commit by the commit skill. Then `bin/alpha update .` and `bin/alpha commit .` bring Tasks 1 to 11 into this repo's copies before the checkpoint's review.

## Task 12 (answer-parsers): Parse the answers area by area

`refactor(alpha): Parse the answers area by area`

- Files: change `src/alpha/answers.py`, `src/alpha/core_areas.py`, `src/alpha/validate.py`; test `tests/unit/test_answers.py`, `tests/unit/test_core_areas.py`.
- Interfaces: consumes Task 1's shorter parsers; produces `validate.Only(applies: Callable[[C], bool], reason: str)`, the last argument of `per_component` in place of `only` and `reason`. `parse_answers` keeps its signature.
- Steps:
  1. Write `test_the_first_problem_reported_stays_first`: for each pair of neighboring areas in `parse_answers`' order, answers with a mistake in both report the first one's. Run it. Expected: passes on today's code; it pins the order.
  2. `parse_answers`: `_area_states(top, require_areas)` reads and judges the areas' statuses. One local function, `area(name, parse)`, replaces the repeated `parse(get(top, …)) if active(…) else None`, and `Answers` is built with keywords. `_needs_glossary` and `_components_talk` become functions of their own.
  3. `drafted_recipes`: `_drafted_recipe(stack, fields, …)` reads one entry, and `_extended` merges what it extends. `_steps` and `core_areas.testing` stay whole: Task 1 (old-formats) brought them under the limits.
  4. Run `uv run pytest tests/unit tests/integration/test_adopt_steps.py tests/integration/test_adopted_recipes.py --dist worksteal` and the pins. Expected: all pass. The three rules find nothing in the three files.
  5. Commit by the commit skill.

## Task 13 (recipe-parser): Read a recipe section by section

`refactor(recipes): Read a recipe section by section`

- Files: change `src/alpha/recipes.py`, `src/alpha/recipe_cli.py`; test `tests/unit/test_recipes.py`, `tests/integration/test_recipe_cli.py`.
- Interfaces: consumes Task 7's shared reader; produces `Origin(template_dir: Path | None, generated: bool = False, checkout: Path | None = None)`, the last argument of `recipe_from_data(stack, data, where, origin)`.
- Steps:
  1. `recipe_from_data` keeps the cross-section rules. Reading moves to one function per section, beside the ones the file has: `_commands`, `_ci`, `_ci_step`, `_pinned`, `_coverage`, `_templates` and `_allow`. Messages and their order stay.
  2. `recipe_cli._try_adopted`: a context manager `_scratch_tree(target)` adds the worktree and always removes it, and `_prove_component(…)` proves one path.
  3. Bring the tests' calls to `Origin`. Run `uv run pytest tests/unit/test_recipes.py tests/integration/test_recipe_cli.py tests/integration/test_adopted_recipes.py --dist worksteal` and the pins. Expected: all pass. The three rules find nothing in the two files.
  4. Commit by the commit skill.

## Task 14 (render-inputs): Give the render named inputs

`refactor(alpha): Give the render named inputs`

- Files: change `src/alpha/generate.py`, `src/alpha/principles.py`, `src/alpha/render/docs.py`, `src/alpha/render/tooling.py`, `src/alpha/render/ci.py`, `src/alpha/apply.py`, `src/alpha/purge.py`; test `tests/unit/test_principles.py`, `tests/unit/test_render_docs.py`, `tests/unit/test_render_ci.py`, `tests/unit/test_render_area_docs.py`, `tests/integration/test_render_tooling.py`, `tests/integration/test_generate.py`, `tests/integration/test_repo_checks.py`.
- Interfaces: consumes nothing; produces, all frozen dataclasses:
  - `Facts(root: Path, year: int, today: date, logged: Mapping[tuple[str, str], date], locked: Mapping[str, Mapping[str, str]])` in `render/docs.py`: what a render reads from the project and the day.
  - `Toolchain(components, book, ci, pins, diff_coverage)` in `render/tooling.py`, today's keyword arguments of `render_tooling`.
  - `render_project(a, defaults, facts, registry)`, `render_docs(a, principles, facts, registry, unlisted)`, `render_tooling(checks, registry, ignored, lockfiles, toolchain)`, `render_dependabot(principles, dependencies: Dependencies, ci, book, cooldown_days)`.
- Steps:
  1. Change the signatures and every caller, `apply.py` and `purge.py` included.
  2. `render_project`: `_pins` and `_diff_coverage` work out mise's pins, and `_component_files` renders the components and their workspaces.
  3. `build_principles`: one function per section of the file (`_review`, `_component`, `_principle`, `_visuals`, `_component_params`, `_override`, `_git`), joined in today's key order, which the pins hold.
  4. `_principles_problem`: `_component_problem(raw, where)` and `_baselines_problem`. `bootstrap`: `_bootstrap_steps` checks and plans, `_bootstrap_component` runs one.
  5. Run `uv run pytest tests/unit tests/integration/test_generate.py tests/integration/test_render_tooling.py tests/integration/test_repo_checks.py tests/integration/test_purge.py tests/integration/test_update.py --dist worksteal` and the pins. Expected: all pass. The three rules find nothing in the first five files.
  6. Commit by the commit skill.

## Task 15 (command-table): Keep each command beside its parser

`refactor(alpha): Keep each command by its parser`

- Files: change `src/alpha/cli.py`, `src/alpha/defaults.py`; test `tests/end-to-end/test_cli.py`, `tests/integration/test_defaults.py`.
- Interfaces: consumes nothing; produces `defaults.Setting(key: str, value: str, project: str, reason: str)` and `set_default(source, setting, today)`.
- Steps:
  1. `build_parser` calls one function per command group (`_add_recipe(sub.add_parser)`, `_add_adopt(sub.add_parser)`, …). Each registers its handler with `set_defaults(handler=…)`, and `main` calls `args.handler(args)`, so `_dispatch` and its unreachable last line go.
  2. `set_default` takes a `Setting`.
  3. Run `uv run pytest tests/end-to-end/test_cli.py tests/end-to-end/test_pins.py tests/integration/test_defaults.py tests/unit/test_skills.py`. Expected: all pass, both 200 ms budgets included. Compare `bin/alpha --help` and each subcommand's with the commit before. Expected: no difference. The three rules find nothing in the two files.
  4. Commit by the commit skill.

## Task 16 (write-paths): Split what writes to a project

`refactor(alpha): Split what writes to a project`

- Files: change `src/alpha/gitops.py`, `src/alpha/apply.py`, `src/alpha/run_status.py`, `src/alpha/status.py`, `src/alpha/adopt.py`; test `tests/integration/test_update.py`.
- Interfaces: consumes Task 4's tasks left on `Run`; produces `UpdateState`, a frozen dataclass of today's eight arguments of `update_branch_plan(state)`.
- Steps:
  1. Write `test_R11_a_failed_commit_keeps_its_state`: a commit-msg hook that refuses makes `alpha commit` exit 1; `update.json` and the proposals are still there, no render base is recorded, and a second run with the hook gone commits. Run it. Expected: passes on today's code; it pins the order of writes.
  2. `gitops.commit`: `_pending_commit(target)` reads and judges the state file, `_groups(…)` returns the groups in today's order with their notes, `_component_group` returns one component's, and `_settle(…)` removes merged proposals. Recording the render and deleting the state file stay last, in `commit`.
  3. `apply`: `_write_change` writes one change; `locked_versions` reads one lockfile through `_locked(path, tools)`; `_change` takes `(texts: Versions, row, notes)`, `Versions` the path with its text before, after and on disk.
  4. `run_status.clean_run`: `_remove_check_trees(…)`. `status.status`: `_repo_state(target)` for a folder with no alpha in it. `adopt`: `_run_problem` and `_recipe_problem` out of `_problem`; `_gap` goes, each caller writing its step's table and `_pending(step)` adding the status.
  5. Run `uv run pytest tests/integration --dist worksteal` and the pins. Expected: all pass. The three rules find nothing in the five files.
  6. Commit by the commit skill.

## Task 17 (complexity-gate): Hold alpha's code to its own rules

`build(alpha): Hold alpha's code to its own rules`

- Files: change `pyproject.toml`, `CONTRIBUTING.md`, `project-files/checks/consistency.py`; test `tests/unit/test_specification.py`, `tests/integration/checks/test_consistency.py`.
- Interfaces: consumes the clean code Tasks 9 to 16 leave; produces the lint rules the release is checked by.
- Steps:
  1. Write `test_nothing_is_planned`: no Test cell of `docs/specification.md` holds `planned`, and `NO_TEST` accepts only `Checked by: review`. Point the `planned: stage 2` cases of `test_consistency.py` at a finding. Run both files. Expected: the consistency cases fail.
  2. Take `planned: stage` out of `NOT_TESTED_YET`; a bare `planned` stays, for projects.
  3. Add `C901`, `PLR0913` and `PLR0915` to ruff's `select`, with a `per-file-ignores` entry for `tests/**`: the 15 findings there, of `PLR0913` and `PLR0915` only, are outside F21 (ten parametrized tests and a helper of 6 or 7 arguments, four long scenarios) and get one Exceptions row in `CONTRIBUTING.md` naming the path, the rules and the reason. Run `uv run ruff check --extend-exclude .claude`. Expected: `All checks passed!`.
  4. Run `ALPHA_BASE=origin/main python3 .claude/alpha/checks/diff_checks.py duplication`, `mise run ci`, the full suite, then the slow one. Expected: no clone, every check and test passes.
  5. Commit by the commit skill.

## Task 18 (release-notes): Write the 3.0.0 notes

`docs(alpha): Write the 3.0.0 release notes`

- Files: create `docs/alpha/features/2026-12-17-alpha-overhaul/release-notes.md`; test `tests/unit/test_specification.py`.
- Interfaces: consumes the approved change list; produces the text of the GitHub release.
- Steps:
  1. Write `test_release_notes_name_changed_rows`: each changed, dropped and renamed row of `change-list.md` is in the notes as `C<n> (<name>)`, and so are the renamed commands `/alpha:hooks-off`, `alpha hooks off`, `alpha status --build`, `alpha build record` and `alpha build clean`. Run it. Expected: fails, the file is missing.
  2. Write the notes for someone who uses alpha: what is new, what changed, the renamed commands beside their old names, that 3.0 reads no 2.x project and how one is upgraded, then every row in a last section. Nothing about mental's content goes in.
  3. Run the test, `mise exec -- typos` and `mise exec -- rumdl check .`. Expected: all pass.
  4. Commit by the commit skill.

## Task 19 (release-bump): Set the version to 3.0.0

`chore: Release 3.0.0`

- Files: change `pyproject.toml`, `src/alpha/__init__.py`, `.claude-plugin/plugin.json`, `uv.lock`, `.claude/alpha/installed.json`, `docs/alpha/principles.toml`; test `tests/end-to-end/test_cli.py`.
- Interfaces: consumes Task 17's checks and Task 18's notes; produces the tree main receives.
- Steps:
  1. Follow CONTRIBUTING.md's Cutting a release: the three version files, `uv lock`, then commit those four.
  2. Run `bin/alpha update .` and `bin/alpha commit .`, which record the new kit version. Expected: `bin/alpha status .` prints `installed`, and `bin/alpha update . --dry-run` prints `nothing to change`.
  3. Run `bin/alpha version`. Expected: `3.0.0`. Run `claude plugin validate .claude-plugin/marketplace.json`. Expected: it passes.

## Release steps

After the build and its final review. Each step that leaves this machine waits for the user's word.

1. Push `overhaul/subtract-release`, open its pull request into `feat/alpha-overhaul`, and merge it once CI passes.
2. Merge main into `feat/alpha-overhaul` if it has moved, then open the pull request into main. It runs the duplication check against main for the first time in CI. The trees are the reviewed ones, so the merge gate needs no new review unless main moved.
3. Merge it, tag `v3.0.0` on main, and publish the GitHub release `alpha 3.0.0` with the text of `release-notes.md`.
4. Update the installed plugin (`claude plugin marketplace update alpha`, `claude plugin update alpha@alpha`), and start a new session.
5. Upgrade mental by plan-4-upgrade-projects.md's Upgrade steps, on its own branch, with its own review and pull request. Then report its two test gaps to the user.
6. Bring the main checkout to main, and remove this worktree and the merged `overhaul/` branches once the user agrees. `archive/*` stays.

## Known limits

Closed without a fix, with Q65 (small-leftovers); each is rare and shows itself:

- A TypeScript file with 20,000 repeats of an opening token takes seconds to check.
- Files changed through Bash while git itself is broken aren't recorded for Stop.
- A file name that isn't UTF-8 is an error message about git, not about the file.
- A component name ending in a hyphen is accepted; a component heading over 80 columns is a Markdown finding.
- A misspelt id in a kit recipe's `[[adopt.rules]]` is ignored; only alpha's own recipes have that table.
- A merge proposal for `mise.toml` can show one tool twice, for the hand merge to settle.
- The command guard misses a push that reaches main only through git's settings or a rare spelling (Q70 (push-by-config)), and asks for a review of a few wildcard pushes that can't reach it.
- Purge refuses answers without requirement names; no project will have such answers after mental's upgrade.
- A check that floods its output can hold a stop past its time limit, since alpha keeps all of it in memory.
- Nothing ties an Exceptions row to the lint config entry it explains; the review checks that by reading.
- `alpha commit` fails when `.claude/alpha/baselines/` was emptied by hand; delete the folder.
- A command guard that crashes or runs out of time lets the command run (Q69 (guard-on-failure)).
- Ruff's newer opt-out comments, `# mypy: ignore-errors` and `# pyright: <rule>=false` need no Exceptions row (Q71 (unread-markers)).
- An autopilot build that dies in its final review while a task is blocked can lose that review; the merge gate still asks for one (Q77 (blocked-final-review)).
- The generated CI and the coverage check name `main`, whatever the project's default branch (Q79 (ci-main-name)).
- `alpha status` takes a 2.x project for an unfinished interview; the release notes warn (Q82 (misread-old-projects)).
- The project's session-start hook can wrongly say the commit hook is off when git times out halfway.
