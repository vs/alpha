# alpha 3.0, stage 1 (vocabulary): plan

Status: approved by the user on 2026-12-18, built with subagents, in a worktree
Spec: specification.md · Research: research.md · Built on: `overhaul/vocabulary` from `feat/alpha-overhaul`

Stage 1 gives alpha one vocabulary and puts the new specification in place. The repository check `drift` becomes `consistency` and gains the glossary and requirement-id rules (F10). The new specification replaces `docs/specification.md` and the tests take its ids (F1, C63 (numbered-ids-named)). The docs map stops mapping skills (F17). Every renamed change-list row is carried out, and the check then finds no avoided word and no dead id in alpha (F6).

Tasks 1 to 3 build the check. Task 4 removes the old-kit state before Task 5 removes the section it points to. Task 5 needs Tasks 2 and 3, since R29's cell then names their tests. Tasks 7 to 12 each carry out one renamed row on top of Task 5's ids, and Task 13 proves the whole stage with Task 3's rules.

## Global constraints

- The stage gate: pins change only under renamed rows. Each commit that changes a file under `tests/fixtures/golden/` carries a `Change-list: C<n> (<name>)` trailer naming the row (F5), re-recorded with `ALPHA_GOLDEN=record`.
- This repo's own install stays at 2.14.1 until stage 4. Its rendered files (`CLAUDE.md`, `CONTRIBUTING.md`, `docs/alpha/`, `mise.toml`, `.github/`, `.claude/`) change only through `alpha update` with the installed 2.14.1 kit. Their hand-written parts may change by hand: `git show refs/alpha/rendered:<path>` shows what alpha wrote.
- CONTRIBUTING.md's Exceptions rows keep `drift/dead-citation`, because the installed 2.14.1 `drift` reads them.
- Every finding prints as `<file>:<line>: consistency/<rule>: <what is wrong and how to fix it>`, and the check exits 1 on any.
- A requirement id is `R<n> (<name>)`, the name two or three kebab-case words. A test of R<n> is named `test_R<n>_<words>`.
- Every id shown to the user carries its name.

## Review Focus

1. A project with no glossary table and no `R<n> (<name>)` rows, which is every project alpha generates today: the user expects no new finding, and every pin of a generated project stays the same. Test: Task 2, `test_R29_no_glossary_no_findings`; Task 3, `test_R29_no_named_requirements_no_id_findings`.
2. Another tool's name that holds an avoided word (`contextlib.suppress`, Biome's `"preset"`, Claude Code's `general-purpose` in backticks): the user expects no finding. Test: Task 2, `test_R29_other_codes_names_and_literals_are_not_read`.
3. "R2" meaning something other than a requirement (Cloudflare R2, a register name) in a project that has named requirements: the user expects a finding only where it reads as a requirement id, which is a whole word `R<n>` or `R<n>.<m>`, or a `test_R<n>_` name. Test: Task 3, `test_R29_an_id_inside_a_word_is_not_an_id`.
4. The check on a large repository: the user expects it under 2 s on this repo's 358 files, with Stop not slowed. Test: Task 3, `test_R29_consistency_runs_within_its_budget` (timeout 10 s, asserts under 2 s).
5. A shallow CI checkout running the F2 test once the old spec has left the tree: the user expects the test to fetch the `v2.14.1` tag and pass, or fail saying how to fetch it. Test: Task 5, `test_F2_change_list_accounts_for_every_old_id` run with `GITHUB_BASE_REF` on a depth-1 clone (Task 5 step 6).

## Checkpoints

- After Task 3: Tasks 5 and 13 build on the check's four rules and its finding format.
- After Task 7: Tasks 8 to 13 build on the new ids, the docs map and the first command rename.
- After Task 10: Tasks 11 to 13 finish the renames that Task 13's test judges.

## Run needs

- config: the answers' `documentation.mappings` lose `skills/*/SKILL.md`, through `alpha answers write`, `alpha update` and `alpha commit` with the installed 2.14.1 kit, committed on `overhaul/vocabulary` and not on `chore/update-alpha` as `update-branch` would say — Task 6 — CONTRIBUTING.md's docs table and the principles file's `[docs_map]` lose one row — instead: none, F17 asks for it — approved by the user on 2026-12-18: "Approve"
- config: a new change-list row, `C69 (glossary-words)`, renamed, approved by the user: the avoided words no other row covers (guideline, blocker, global config, escape hatch, feature folder, sandbox, design doc, conflict file, and "regenerate" in prose) give way to glossary terms in the kit's prose and names, so the pins that hold them change under it — Task 12 — `defaults/defaults.toml`'s generated-files principle is reworded in every project's `principles.toml` and `CLAUDE.md` — instead: keep those words, and narrow F6 so it ignores them — approved by the user on 2026-12-18: "Approve C69"

## Spec changes this plan makes (approved by the user on 2026-12-18)

- **Stage table:** the `old-kit` state, its messages and the old spec's upgrade section go in stage 1 (Task 4) instead of stage 4, under C2 (folder-state-routing) and C58 (old-kit-steps). Stage 1 removes the section they point to.
- **F10 and Rule 14 (task folders):** every task folder is a record, and so is `CHANGELOG.md`; none is read. Five finished folders have no build log, so "finished" has no marker, and the folder a build is writing is quoted text full of old ids and avoided words.
- **R29:** the compliance step a baseline adds becomes `p5-baseline-consistency`, since the step id comes from the check's id (`src/alpha/adopt.py`). The Test cell names `integration/checks/test_consistency.py`.
- **F2:** after Task 5 the test reads the old spec with `git show v2.14.1:docs/specification.md`, fetching the tag in a shallow checkout. The user's Q1 (no-ci-history) answer covered reading it from the tree only until stage 1.
- **The glossary's waiver row:** the Code cell becomes `waiver.py`, since C62 (untested-to-waiver) renames `untested.py`.

## Task 1: Rename drift to consistency

`refactor(hooks): Rename the drift check to consistency`

- Files:
  - create: `project-files/checks/consistency.py` (by `git mv` from `project-files/checks/drift.py`), `tests/integration/checks/test_consistency.py` (by `git mv` from `test_drift.py`), `tests/fixtures/baseline-output/consistency.txt` (by `git mv` from `drift.txt`).
  - change: `src/alpha/repo_checks.py`, `src/alpha/principles.py`, `src/alpha/baseline.py`, `defaults/defaults.toml`, `project-files/hooks/_common.py`, `skills/install/adopt.md`, `skills/update/SKILL.md`, `README.md`, `CLAUDE.md` (the hand-written dev-commands line only), `tests/fixtures/golden/python-ml-single/files.txt`, `tests/fixtures/golden/python-ml-single/commands.txt`, `tests/fixtures/golden/rust-cli/files.txt`, `tests/fixtures/golden/rust-cli/commands.txt`, `tests/fixtures/golden/web-ts-plus-python-api/files.txt`, `tests/fixtures/golden/web-ts-plus-python-api/commands.txt`, `tests/fixtures/golden/adoption/commands.txt`.
  - test: `tests/integration/test_repo_checks.py`, `tests/integration/test_adopt_steps.py`, `tests/integration/checks/test_ratchet.py`, `tests/unit/test_skills.py`, `tests/integration/test_purge.py`.
- Interfaces:
  - produces `CONSISTENCY = "consistency"` and `CONSISTENCY_BASELINE` in `src/alpha/repo_checks.py`, with the pattern `^(?P<file>[^:\n]+):\d+: consistency/(?P<rule>[\w-]+):`;
  - produces `project-files/checks/consistency.py`, run as `python3 .claude/alpha/checks/consistency.py`, printing `<file>:<line>: consistency/<rule>: <message>`;
  - produces the error prefix `consistency:` and the exception class `ConsistencyError`.
- Steps:
  1. Change the tests first:
     - In `test_repo_checks.py` and `test_adopt_steps.py`, the tests that name drift expect the id `consistency`, the mise task `check:consistency`, `consistency/exception-path` in the Stop reason and the step `p5-baseline-consistency`.
     - `test_ratchet.py` reads `consistency.txt` and expects 2 findings.
     - `test_purge.py` expects `are gone: consistency, migrations, review-dates.`
     - Every test in `test_consistency.py` runs `project-files/checks/consistency.py` and expects `consistency/<rule>`.

     Run `uv run pytest tests/integration/test_repo_checks.py tests/integration/test_adopt_steps.py tests/integration/checks`. Expected: fails, with no `consistency` check.

  2. Rename the check: the script, its rule prefix, `DriftError` to `ConsistencyError`, the `RepoCheck` id and description, the baseline pattern, `REPO_BASELINED`, `[adopt.principles] consistency`, `row_rules`' prefix filter (`consistency/`), and the prompts and docs that name it. The English word "drift" in prose that isn't the check stays.

  3. Run the same command. Expected: passes.

  4. Run `ALPHA_GOLDEN=record uv run pytest tests/end-to-end/test_pins.py`, then `uv run pytest tests/end-to-end/test_pins.py`. Expected: the second run passes, and `git diff --stat tests/fixtures/golden` lists only the pins the research names for C41.

  5. Run `mise run check`. Expected: exit 0. Commit by the commit skill with the trailer `Change-list: C41 (drift-to-consistency)`.

## Task 2: Glossary rules of the consistency check

`feat(hooks): Check the glossary's avoided words and code names`

- Files: change `project-files/checks/consistency.py`; test `tests/integration/checks/test_consistency.py`.
- Interfaces:
  - consumes Task 1's script;
  - produces `def glossary(project: Project) -> list[Term]` (`Term(term: str, avoid: tuple[str, ...], code: tuple[str, ...], file: str, line: int)`, read from every Markdown table whose header starts `| Term | Meaning | Avoid |`);
  - produces `def prose_lines(path: str, text: str) -> list[tuple[int, str]]`;
  - produces `def defined_names(path: str, text: str) -> list[tuple[int, str]]`;
  - produces the rules `consistency/avoided-term` and `consistency/glossary-claim`.
- What it reads:
  - The tracked files, except `.claude/`, not-code folders, task folders under `docs/alpha/{features,bug-fixes,refactorings,perf}/` and `CHANGELOG.md`.

  - Prose is Markdown outside fenced blocks and backtick spans, Python comments and docstrings, and `//`, `/* */` and `#` comments in TypeScript, Rust and TOML.

  - Defined names are file and folder names, plus:
    - Python `def`, `class` and module-level `UPPER_CASE` assignments;
    - TypeScript `function`, `class`, `interface`, `type`, `enum`, `const`, `let` and `var`;
    - Rust `fn`, `struct`, `enum`, `trait`, `type`, `mod`, `const` and `static`.

    A name matches an avoided phrase when its snake_case or camelCase words hold the phrase's words in order.

  - String literals, other code's names and data values aren't read.
- Steps:
  1. Spike. Write `test_R29_consistency_runs_within_its_budget`: run the script on this repository with a 10 s timeout and assert it finishes under 2 s. Run it against a first sketch of `prose_lines` and `defined_names`. Record the time as a Ruling.
  2. Write `test_R29_an_avoided_word_is_a_finding`, on a fixture with a glossary row `| component | A part. | module | |`:
     - the doc line "each module has a recipe" gives `consistency/avoided-term` at that line;
     - `def module_recipe()` gives one at its line;
     - `importlib.import_module("x")` and `"module"` in a string give none.
  3. Write `test_R29_a_glossary_claim_must_hold`: a Code cell naming `missing_name`, which nothing defines, and a term no other prose or name uses each give `consistency/glossary-claim` at the glossary row.
  4. Write `test_R29_no_glossary_no_findings`: a project without such a table gets no `avoided-term` and no `glossary-claim`.
  5. Write `test_R29_other_codes_names_and_literals_are_not_read`: an avoided word `suppression`, with the code `with contextlib.suppress(OSError):`, a JSON `"preset": "x"` and `general-purpose` in a Markdown code span, gives none.
  6. Run `uv run pytest tests/integration/checks/test_consistency.py`. Expected: the new tests fail, with no such rules. Write the rules, and run again. Expected: passes.
  7. Run `ALPHA_GOLDEN=record uv run pytest tests/end-to-end/test_pins.py`. Expected: only `adoption/commands.txt` changes, since it holds the script. Commit with the trailer `Change-list: C41 (drift-to-consistency)`.

## Task 3: Requirement-id rules of the consistency check

`feat(hooks): Check that requirement ids exist and are tested`

- Files: change `project-files/checks/consistency.py`; test `tests/integration/checks/test_consistency.py`.
- Interfaces:
  - consumes Task 2's `prose_lines` and `defined_names`;
  - produces `def requirements(project: Project) -> dict[int, Requirement]` (`Requirement(number: int, name: str, test_cell: str, file: str, line: int)`, from Markdown table rows matching `^\| R(\d+) \(([a-z0-9]+(?:-[a-z0-9]+){1,2})\) \|` in a table whose header holds `Test`);
  - produces the rules `consistency/dead-id` and `consistency/untested-requirement`.
- What it reads:
  - An id cited is a whole word `R<n>` or `R<n>.<m>` in prose, or the `R<n>` of a defined name `test_R<n>_…`.
  - It is dead when no requirement has number `n`, or when it has the form `R<n>.<m>`.
  - A requirement is untested when no test file (`_common.is_test`) defines `test_R<n>_…` and its Test cell holds neither `planned: stage` nor `Checked by: review`.
  - With no requirements found, both rules are silent.
- Steps:
  1. Write `test_R29_a_dead_id_is_a_finding`:
     - with a spec row `| R3 (fresh-clone-update) | … | … | planned: stage 2 |`, `CLAUDE.md` citing "R7 (pin-graph)" gives `consistency/dead-id` at that line;
     - `R1.4` in a comment gives one;
     - `def test_R9_x()` gives one.
  2. Write `test_R29_an_untested_requirement_is_a_finding`: R3 with the Test cell `integration/test_update.py` and no `test_R3_` anywhere gives `consistency/untested-requirement` at its row. With `def test_R3_x()` in `tests/test_x.py` it gives none. With the cell `Checked by: review` it gives none.
  3. Write `test_R29_no_named_requirements_no_id_findings`: a project whose spec rows are `| R1 | … |` gets neither rule, even citing R9.
  4. Write `test_R29_an_id_inside_a_word_is_not_an_id`: `ER2`, `R2D2`, `r2` and `test_ER2_x` give none.
  5. Run `uv run pytest tests/integration/checks/test_consistency.py`. Expected: the new tests fail. Write the rules, and run again. Expected: passes. `uv run pytest tests/integration/checks/test_consistency.py -k budget` still passes.
  6. Re-record the pins as Task 2 step 7 did. Commit with the trailer `Change-list: C41 (drift-to-consistency)`.

## Task 4: Remove the old-kit state

`refactor(alpha): Drop the old-kit state and its upgrade steps`

- Files:
  - change: `src/alpha/project_json.py`, `src/alpha/status.py`, `src/alpha/adopt.py`, `src/alpha/answers.py`, `src/alpha/apply.py`, `skills/install/SKILL.md`, `README.md`;
  - test: `tests/unit/test_specification.py`, `tests/integration/test_status.py`, `tests/unit/test_skills.py`.
- Interfaces: removes `UPGRADE_SECTION` and `OLD_KIT_STEPS`, and the `old-kit` value `alpha status` printed.
- Steps:
  1. Change `test_status.py`'s old-kit case to expect a project whose `kit_version` is `0.8.0` to be reported by the row that holds without the old-kit row. Read `status.py` for which row that is, and pin it. Delete `test_the_old_kit_messages_point_to_a_section_the_spec_has`, and drop `old-kit` from `test_skills.py`'s state list. Run `uv run pytest tests/integration/test_status.py tests/unit/test_skills.py`. Expected: fails, because status still prints `old-kit`.
  2. Delete the constants, the state, the four messages' old-kit branches, the install skill's `old-kit` row and README.md's upgrade sentence. Each caller then reads the project as it reads any other.
  3. Run the same tests and `mise run check`. Expected: pass, exit 0.
  4. Commit with the trailers `Change-list: C2 (folder-state-routing)` and `Change-list: C58 (old-kit-steps)`.

## Task 5: The new specification and its ids

`docs(spec): Put the new specification in place`

- Files:
  - change: `docs/specification.md`, by `git mv` of `docs/alpha/features/2026-12-17-alpha-overhaul/new-specification.md` over it;
  - change: `tests/unit/test_specification.py`, `tests/helpers.py`, `src/alpha/hooks_wiring.py`, `src/alpha/purge.py`, `src/alpha/apply.py`, `project-files/hooks/accept.py`, `project-files/hooks/review.py`, `project-files/hooks/untested.py`, `docs/alpha/features/2026-12-17-alpha-overhaul/specification.md`, `tests/fixtures/golden/adoption/commands.txt`;
  - change: every test file that defines a `test_R<n>_<m>_` test (the research lists them).
- Interfaces:
  - consumes Task 3's rules;
  - produces `def history_file(ref: str, path: str) -> str` in `tests/helpers.py`, which reads the file at a tag, fetching `refs/tags/<ref>` at depth 1 with a 120 s timeout in a shallow checkout and failing with the fetch's error and how to fetch it by hand. verified: a depth-1 clone fetched `refs/tags/v2.14.1` with exit 0 on 2026-12-18.
- Steps:
  1. Write `test_spec_shape` in `tests/unit/test_specification.py`:
     - `docs/specification.md`'s `##` headings are exactly Concepts, Rules, Families, Requirements, Commands, in order;
     - it has at most 9,000 words, split on whitespace;
     - it has no "approved by the user on";
     - every requirement row's id matches `R\d+ \([a-z0-9]+(-[a-z0-9]+){1,2}\)`;
     - every glossary row has a non-empty Term and Meaning and an Avoid cell.

  2. Rewrite `test_each_requirement_names_tests_that_exist`. Each requirement row's Test cell names files under `tests/` that exist and each define a `test_R<n>_` test, or holds `planned: stage <n>` or `Checked by: review`, each part separated by `;`.

  3. Change `test_F2_change_list_accounts_for_every_old_id` to read the old spec with `history_file("v2.14.1", "docs/specification.md")`, and the new one from `docs/specification.md`. Run `uv run pytest tests/unit/test_specification.py`. Expected: fails on the old spec's shape.

  4. Move the new spec into place, and rename every `test_R<n>_<m>_<words>` test to `test_R<k>_<words>`:
     - `<k>` is the requirement the change list maps the old id to;
     - where a row maps to several, it is the one whose acceptance check the test asserts;
     - each such choice is a Ruling.

     Delete the tests whose row's Why says the wording test goes: C2, C5, C11, C13, C14, C15, C18, C26 and C35. Delete the tests of the dropped rows: C29, C36 and C37.

     Update each Test cell so it names the files that hold the renamed tests. Name R50's tests (the startup budgets, the pyguard tests, `test_common.py`'s) `test_R50_…`.

     Replace the old ids in the docstrings of `src/` and `project-files/` with the new ids. Set R29's cell to `integration/checks/test_consistency.py`, `integration/test_repo_checks.py`, `integration/test_adopt_steps.py` (a Test cell's parts are separated by `;`, and one part lists backticked files separated by commas) and its acceptance check's step to `p5-baseline-consistency`.

     Point the task spec's mentions of `new-specification.md` at `docs/specification.md`.

  5. Run `uv run pytest tests/unit/test_specification.py`, then the full suite with `uv run pytest`. Expected: both pass. Run `python3 project-files/checks/consistency.py` in the repo. Expected: no `dead-id` and no `untested-requirement` finding outside the 2.14.1 renders the Global constraints name.

  6. Run `test_F2_change_list_accounts_for_every_old_id` in a depth-1 clone of the branch with `GITHUB_BASE_REF=feat/alpha-overhaul`. Expected: it fetches the tag and passes.

  7. Re-record the pins (the project-files docstrings change). Run `mise run check`. Expected: exit 0. Commit with the trailer `Change-list: C63 (numbered-ids-named)`.

## Task 6: The docs map leaves skills out

`chore: Stop mapping skills to the specification`

- Files: change `.claude/alpha/project.json` (via `alpha answers write`), then `alpha update` renders `docs/alpha/principles.toml` and `CONTRIBUTING.md`; test `tests/unit/test_specification.py`.
- Steps:
  1. Write `test_docs_map_leaves_skills_out`: `.claude/alpha/project.json`'s `documentation.mappings` paths hold `src/alpha/cli.py` and `bin/alpha` and no path under `skills/`. Run `uv run pytest tests/unit/test_specification.py -k docs_map`. Expected: fails on `skills/*/SKILL.md`.
  2. In this worktree, run `alpha recipe try . alpha-python` with the installed 2.14.1 `bin/alpha`, since its proof exists only in the main checkout. Then save the `documentation` area without `skills/*/SKILL.md` with `alpha answers write . --json '…'`, keeping every other key of the area as it is. Run `alpha update . --dry-run`. Expected: `2 files to change`, `change docs/alpha/principles.toml`, `merge CONTRIBUTING.md (your edits kept)`.
  3. Run `alpha update .`, then the test. Expected: passes. Commit with `alpha commit . --body '<why>'`, which makes `chore: Update alpha's files`; the test follows in its own commit, `test(spec): Check the docs map leaves skills out`.

## Task 7: alpha hooks off

`feat(alpha)!: Rename uninstall to hooks off`

- Files:
  - change: `src/alpha/cli.py`, `src/alpha/hooks_wiring.py`, `src/alpha/purge.py`, `src/alpha/render/docs.py`;
  - change: `project-files/hooks/_common.py`, `project-files/hooks/guard_bash.py`, `project-files/hooks/guard_paths.py`;
  - change: `skills/uninstall/` (moved by `git mv` to `skills/hooks-off/`), `skills/purge/SKILL.md`, `skills/install/new-project.md`, `README.md`, `CLAUDE.md` (hand-written lines only);
  - change: the pins under `tests/fixtures/golden/`;
  - test: `tests/integration/test_hooks_wiring.py`, `tests/integration/hooks/test_guard_bash.py`, `tests/integration/hooks/test_guard_paths.py`, `tests/integration/test_purge.py`, `tests/integration/test_status.py`, `tests/unit/test_render_docs.py`, `tests/unit/test_skills.py`, `tests/end-to-end/test_pins.py`.
- Interfaces: produces `alpha hooks off <project>`, beside `alpha hooks on`, and `def hooks_off(target: Path) -> …` in `hooks_wiring.py` (renamed from `uninstall`, same return). `alpha uninstall` is removed. The skill is `/alpha:hooks-off`.
- Steps:
  1. Change the tests to call `hooks off`, and the guard tests to expect `/alpha:hooks-off` in each message that named `/alpha:uninstall`. Change `test_pins.py`'s command list to run `hooks off`. Run them. Expected: they fail, with no `off` subcommand.
  2. Rename the command, the function, the constant (`HOOKS_OFF`), the messages, the skill and the docs. Run the tests. Expected: pass.
  3. Re-record the pins. Expected: changes only in the entries research section 4 lists for C6 and C7. Run `mise run check`. Expected: exit 0. Commit with the trailers `Change-list: C6 (uninstall-to-hooks-off)` and `Change-list: C7 (guards-name-hooks-off)`.

## Task 8: Builds, not runs

`feat(alpha)!: Rename run commands and lines to build`

- Files:
  - change: `src/alpha/cli.py`, `src/alpha/run_status.py`, `project-files/hooks/stop_failure.py`, `project-files/hooks/_common.py`, `project-files/hooks/stop_checks.py`;
  - change: `skills/autopilot/SKILL.md`, `skills/execute/SKILL.md`, `skills/execute/autopilot.md`, `skills/execute/checkpoints.md`, `skills/execute/subagents.md`, `skills/execute/run-needs.md`, `skills/do/SKILL.md`, `agents/task-reviewer.md`, `README.md`, `CLAUDE.md` (hand-written lines only);
  - change: `tests/fixtures/golden/adoption/commands.txt`, `tests/fixtures/golden/hooks/decisions.txt`;
  - test: `tests/integration/test_status_run.py`, `tests/unit/test_run_status.py`, `tests/unit/test_full_track.py`, `tests/integration/hooks/test_stop_failure.py`, `tests/integration/hooks/test_session_context.py`, `tests/integration/hooks/test_stop_checks.py`.
- Interfaces:
  - produces `alpha status <folder> --build [<slug>]`, `alpha build record <folder> <slug>` and `alpha build clean <folder> <slug> [--scratch]`, which replace `--run` and `alpha run`;
  - the ledger lines `Build: interrupted — …` and `Build: resumed` replace `Run:`. `Run need:` stays.
- Steps:
  1. Change the tests to the new forms. Run them. Expected: they fail on the unknown `--build` and `build`.
  2. Rename the options, the subcommand, the writer's and parser's line prefix, and the skills' calls. Run the tests. Expected: pass.
  3. Re-record the pins. Run `mise run check`. Expected: exit 0. Commit with the trailers `Change-list: C16 (run-to-build)` and `Change-list: C46 (ledger-lines-family)`.

## Task 9: Follow-up reviews

`refactor(hooks): Call a fix check a follow-up review`

- Files:
  - change: `project-files/hooks/review.py`, `project-files/hooks/review_record.py`, `project-files/agents/principles-reviewer.md`;
  - change: `skills/execute/SKILL.md`, `skills/execute/checkpoints.md`, `skills/execute/autopilot.md`, `skills/execute/subagents.md`, `skills/autopilot/SKILL.md`;
  - change: `tests/fixtures/golden/hooks/cases.json`, `tests/fixtures/golden/hooks/decisions.txt`, `tests/fixtures/golden/adoption/commands.txt`;
  - test: `tests/integration/hooks/test_review.py`, `tests/integration/hooks/test_review_record.py`, `tests/unit/test_full_track.py`, `tests/unit/test_project_skills.py`, `tests/unit/test_skills.py`, `tests/integration/test_apply.py`.
- Interfaces: the brief and note kind `follow-up` replaces `fix-check`; the brief's heading names a follow-up review. Notes recorded with `fix-check` aren't read (F18 (no-old-formats)).
- Steps:
  1. Change the tests and the hook case `finding-outside-fix-check` (renamed `finding-outside-follow-up`) to the new kind and wording. Run them. Expected: fail.
  2. Rename the kind, the messages and the prompts. Run the tests. Expected: pass.
  3. Re-record the pins. Run `mise run check`. Expected: exit 0. Commit with the trailer `Change-list: C21 (fix-check-to-follow-up)`.

## Task 10: Waivers

`refactor(hooks): Call an untested note a waiver`

- Files:
  - create: `project-files/hooks/waiver.py` (by `git mv` from `untested.py`);
  - change: `project-files/hooks/stop_checks.py`, `project-files/hooks/review.py`, `project-files/hooks/guard_bash.py`, `pyproject.toml`, `skills/do/SKILL.md`, `docs/specification.md` (the waiver row's Code cell);
  - change: the pins under `tests/fixtures/golden/`;
  - test: `tests/integration/hooks/test_stop_checks.py`, `tests/integration/hooks/test_review.py`, `tests/integration/hooks/test_guard_bash.py`.
- Interfaces:
  - produces `python3 .claude/alpha/hooks/waiver.py "<why>" <path> ...` and `waiver.py --docs`;
  - the state file `waivers.json` replaces `untested.json`;
  - `untested_blocker` becomes `untested_problem`, since it reports a suite that hasn't passed, which no waiver satisfies.
- Steps:
  1. Change the tests to the new script, state file and messages ("waiver" for "untested note"), and rename the two test names that say "untested note". Run them. Expected: fail.
  2. Rename the script, the state file, the function, the messages and every caller. Run the tests. Expected: pass.
  3. Re-record the pins. Run `mise run check`. Expected: exit 0. Commit with the trailer `Change-list: C62 (untested-to-waiver)`.

## Task 11: Merge gate, compliance plan, scanner ignore

`refactor(alpha): Use the glossary's names for gates and plans`

- Files:
  - change: `project-files/hooks/stop_checks.py`, `project-files/hooks/review.py`, `project-files/checks/review_dates.py`;
  - change: `src/alpha/render/docs.py`, `src/alpha/render/area_docs.py`, `src/alpha/cli.py`, `src/alpha/answers.py`, `src/alpha/status.py`, `src/alpha/recipes.py`, `src/alpha/recipe_cli.py`, `src/alpha/repo_checks.py`, `src/alpha/baseline.py`, `defaults/defaults.toml`;
  - change: `skills/install/SKILL.md`, `skills/install/adopt.md`, `skills/purge/SKILL.md`, `skills/stack-recipe/SKILL.md`, `skills/autopilot/SKILL.md`, `skills/do/SKILL.md`, `skills/execute/SKILL.md`, `CLAUDE.md` (hand-written lines only);
  - change: the pins under `tests/fixtures/golden/`;
  - test: `tests/unit/test_render_docs.py`, `tests/integration/hooks/test_stop_checks.py`, `tests/integration/test_status.py`, `tests/integration/test_adopt_steps.py`, `tests/integration/test_adopted_recipes.py`, `tests/unit/test_skills.py`, `tests/integration/checks/test_review_dates.py`.
- Steps:
  1. Change the tests: "merge gate" for "merge guard"; "compliance plan" and "compliance step" for "adoption plan" and "plan step", including `docs/alpha/adoption.md`'s heading `# Compliance plan`; "scanner ignore" for "security suppression". Run them. Expected: fail.
  2. Rename in the messages, the renders and the prompts. Run the tests. Expected: pass.
  3. Re-record the pins. Run `mise run check`. Expected: exit 0. Commit with the trailers `Change-list: C61 (merge-guard-to-gate)`, `Change-list: C64 (plan-step-to-compliance)`, `Change-list: C65 (adoption-to-compliance-plan)` and `Change-list: C66 (suppression-to-scanner-ignore)`.

## Task 12: The remaining avoided words

`refactor(alpha): Use glossary terms for the remaining words`

- Files:
  - change: `defaults/defaults.toml`, `src/alpha/generate.py`, `src/alpha/render/docs.py`, `src/alpha/render/tooling.py`;
  - change: `project-files/hooks/_common.py`, `project-files/hooks/stop_checks.py`, `project-files/agents/committer.md`, `project-files/skills/commit/SKILL.md`;
  - change: `skills/stack-recipe/SKILL.md`, `skills/purge/SKILL.md`, `agents/implementer.md`, `agents/task-reviewer.md`, `skills/execute/subagents.md`;
  - change: the pins under `tests/fixtures/golden/`;
  - test: `tests/unit/test_specification.py`, plus the test files whose names hold an avoided word: `tests/integration/test_update.py`, `tests/integration/test_status.py`, `tests/integration/test_adopt_steps.py`, `tests/unit/test_full_track.py`, `tests/integration/hooks/test_common.py`, `tests/integration/hooks/test_review.py`.
- Steps:
  1. Run `uv run pytest tests/unit/test_specification.py`. Expected: passes, so row `C69 (glossary-words)`, added with the plan's approval, is approved and accounted for.
  2. Run `python3 project-files/checks/consistency.py` in the repository. Expected: it lists the remaining `avoided-term` findings, and the ones under the 2.14.1 renders the Global constraints name are left for stage 4.
  3. Rename each in prose and in the names the code defines, the full-track sense of "plan step" included ("task step").
  4. Run the copy again. Expected: no `avoided-term` finding.
  5. Re-record the pins. Run `mise run check`. Expected: exit 0. Commit with the trailer `Change-list: C69 (glossary-words)`.

## Task 13: alpha keeps its glossary

`test(alpha): Check alpha against its own glossary`

- Files: test `tests/integration/checks/test_consistency.py`.
- Interfaces: consumes Task 3's rules and Tasks 7 to 12's renames.
- Steps:
  1. Write `test_alpha_uses_its_glossary`:
     - copy the tracked files of this repository into a temporary git repository, except the 2.14.1 renders named in the Global constraints;
     - run `consistency.py` there with a 60 s timeout;
     - assert it reports no `consistency/avoided-term`, `consistency/dead-id` or `consistency/untested-requirement` finding.

     The list of renders is a `shortcut:` note: those files are upgraded in stage 4, which deletes the list.

  2. Run `uv run pytest tests/integration/checks/test_consistency.py -k glossary`. Expected: passes. Each finding it reports instead goes back to the task whose row covers it, fixed there.

  3. Run `mise run check`. Expected: exit 0. Commit by the commit skill.
