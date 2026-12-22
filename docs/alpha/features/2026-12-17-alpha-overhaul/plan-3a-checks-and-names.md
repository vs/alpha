# alpha 3.0, stage 3a (checks-and-names): plan

Status: approved by the user on 2026-12-21, built with subagents, in a worktree
Spec: specification.md · Research: research.md · Built on: `overhaul/checks-and-names` from `feat/alpha-overhaul` (0aa401d)

Stage 3a builds the new checks and the names. F16 (prompt-tests) goes first, so the later prompt edits are checked by one structural test and no wording test has to change with them. F8 (complexity-checks) turns on each stack's function measures, lets a baseline take a newly enabled rule once, and adds jscpd and vulture as repository checks. F11 (item-names) names plan tasks, rulings, questions and review findings, and F12 (message-names) adds the hook that asks for those names in messages to the user. F13 (brief-deltas) adds the brief's new sections on F8's commands and F11's findings.

Tasks 2 and 3 are F16, Tasks 4 to 9 F8, Tasks 10 to 12 F11, Task 13 F12, Tasks 14 to 16 F13. Task 13 reads the names Tasks 10 to 12 define; Task 14 reads Task 4's and 5's rules; Task 16 runs Task 8's jscpd.

## Global constraints

- **Stage gate.** Pins change only under C71 (complexity-checks) and C72 (named-findings-hook), which Task 1 adds. Each commit that changes a file under `tests/fixtures/golden/` carries a `Change-list: C<n> (<name>)` trailer (F5), and is re-recorded with `ALPHA_GOLDEN=record uv run pytest tests/end-to-end/test_pins.py` (verified: stage 2's Tasks 1 and 5).
- **Complexity only falls** (Rule 26). `uv run ruff check --select C901,PLR0911,PLR0912,PLR0913,PLR0915 --statistics src project-files` reports 83 at 0aa401d (verified: run 2026-12-21). No task raises the count or adds a finding to a function it touches; a new brief section goes in a function of its own, never into `review.brief`.
- **No backward compatibility.** A ledger line, plan heading or review record in the 2.x form is refused, not read.
- **Hooks import nothing of `alpha`.** Copied hooks and checks import neither `alpha` nor a third-party package, run on python3 3.11 or later, and give every subprocess a timeout through `_common.run_command`.
- **This repo stays on 2.14.1 until stage 4.** Its own `pyproject.toml` doesn't take the complexity rules (its 57 findings fall in stage 5, F21), and this plan and its ledger use the 2.14.1 forms the installed CLI checks: `## Task <N>: <title>` and `Q<n>: … (<slug>) …`.
- **Size limit on skill bodies.** A skill body stays under agnix's 5000 tokens, about characters divided by 4.
- **Names.** A test of R<n> is named `test_R<n>_<words>`, and every id shown to the user carries its name.

## Review Focus

1. **An adopted repo whose baselined file holds two legacy `C901` findings gets a third.** The user expects the edit blocked naming the new function, and the two old ones left alone. Test: Task 4, `test_R19_complexity_findings_only_fall`.
2. **A pull request whose only duplicated blocks are in Markdown.** The user expects the duplication check to pass: docs repeat on purpose. Test: Task 8, `test_R32_clones_in_docs_pass`.
3. **A question saying "Ruling 1" while two tasks each have a Ruling 1.** The user expects the hook to name both, `Task 3: Ruling 1 (fnv-hash)` and `Task 5: Ruling 1 (cache-key)`. Test: Task 13, `test_R37_a_repeated_ruling_number_names_every_match`.
4. **A stop that `stop_checks.py` already blocked.** The user expects the names check not to block a second time in that turn, and the session not to loop. Test: Task 13, `test_R37_a_stop_blocks_only_once`.
5. **A brief in a project whose complexity tool isn't installed.** The user expects the section to say the change wasn't measured and why, and the brief to go on. Test: Task 14, `test_R28_a_missing_tool_is_not_measured`.

## Checkpoints

- After Task 3: every later prompt edit relies on the structural test alone.
- After Task 9: the brief tasks read the complexity rules and jscpd that Tasks 4 to 8 wire, and every scenario pin has moved under C71.
- After Task 13: the brief tasks read the named findings, and the hooks table has its new hook.

## Run needs

- **Stages.** In the overhaul spec's Stages table, stage 3 becomes three: 3a (checks-and-names) F8, F11 (but a project's product requirements), F12, F13, F16 and the rows whose wording tests go (C11, C13, C14, C15, C18, C26); 3b (component-edges) F9; 3c (behavior-rows) F3, F14, F15, F20, F11's product requirements and the other changed rows. Gate of each: pins changed only under their rows.
  - Tasks: 1. Cost: three table rows. Instead: none.
  - Answer: approved by the user on 2026-12-21: "Three plans, F9 in 3b (Recommended)"
- **C71 (complexity-checks) and C72 (named-findings-hook).** Two new change-list rows, `changed`. C71: the recipes' function measures, Rust's clippy at stop, the `complexity` command each recipe gives the brief, and the `duplication` and `dead-code` repository checks change every scenario's pins. C72: a review finding needs a `name`, and the hooks table gains `message_names.py`, which changes the hooks pins and every scenario's `settings.json`.
  - Tasks: 1. Cost: two rows. Instead: one row for all of 3a.
  - Answer: approved by the user on 2026-12-21: "Add C71 and C72 (Recommended)"
- **Rule 26 (complexity only falls).** It gains: "a rule the baseline has no entry for yet is captured as legacy once".
  - Why: `alpha baseline capture` refuses to grow an existing baseline without an Exceptions row, so an adopted repo couldn't put the new rules' legacy findings under its ratchet.
  - Tasks: 7. Cost: one clause. Instead: an Exceptions row per check in each adopted repo.
  - Answer: approved by the user on 2026-12-21: "New rules capture freely (Recommended)"
- **Checks table.** The lint row reads "on each edit of the component's files (Rust: at stop, as its type check); in CI".
  - Why: clippy lints a crate, never one file, so Rust has no per-edit lint; its stop check becomes `cargo clippy --all-targets --no-deps -- -D warnings`, which does `cargo check`'s work and every lint.
  - Tasks: 6. Cost: one cell. Instead: Rust's complexity fails only in CI.
  - Answer: approved by the user on 2026-12-21: "Clippy at stop (Recommended)"
- **install: Biome 2.6.11**, run once with `pnpm dlx @biomejs/biome@2.6.11` (about 25 MB) to record its output on a complexity finding into `tests/fixtures/baseline-output/biome.txt`. Missing: `command -v biome` prints nothing.
  - Tasks: 5. Instead: none; the fixture must be real output.
  - Answer: approved by the user on 2026-12-21: "Yes, run it (Recommended)"
- **install: jscpd 5.4.4**, `mise use -g github:kucherenko/jscpd@5.4.4` (one binary, about 50 MB), for Task 8's spike and the slow tests. Missing: `command -v jscpd` prints nothing.
  - Tasks: 8, 16. Instead: none.
  - Answer: approved by the user on 2026-12-21: "Yes, install it (Recommended)"
- **install: vulture 2.16**, run with `uvx vulture==2.16` (about 1 MB), for Task 9's spike. Missing: `command -v vulture` prints nothing.
  - Tasks: 9. Instead: none.
  - Answer: approved by the user on 2026-12-21: "Yes, run it (Recommended)"

## Spec changes this plan makes

- **Stages table** (overhaul spec): as Run needs says (Task 1).
- **Change list**: C71 and C72 (Task 1).
- **Rule 26** and the **Checks table**: as Run needs says (Tasks 6, 7).
- **Test names**: F8's, F11's and F13's Test cells in the overhaul spec name tests without their `test_R<n>_` prefix; each becomes `test_R19_…`, `test_R33_…`, `test_R36_…` or `test_R28_…` as built (Task 1).
- **R19, R28, R32, R36, R37** (`docs/specification.md`): each `planned: stage 3` Test cell names its tests (Tasks 4, 8, 10, 13, 14).
- **R4, R8, R13, R26, R35, R40, R43, R49**: their Test cells stop naming the wording test files that go (Task 3).

## Task 1: Plan stage 3a's rows and stages

`docs(spec): Plan stage 3a's rows and stages`

- Files: change `docs/alpha/features/2026-12-17-alpha-overhaul/specification.md`, `docs/alpha/features/2026-12-17-alpha-overhaul/change-list.md`.
- Interfaces: produces the rows `C71 (complexity-checks)` and `C72 (named-findings-hook)`, each `changed` with `Approved` 2026-12-21, which later tasks' `Change-list:` trailers name.
- Steps:
  1. In the overhaul spec, replace the Stages row `3 (behavior-rows)` with the three rows of Run needs, and rename the Test cells as Spec changes says. Add a Decisions row quoting the four answers of Run needs.
  2. Add C71 and C72 to `change-list.md` after C70, in its column form (`| ID | Verdict | Old | New | Why | Approved |`), Old and New citing R19 (edit-checks), R28 (brief-facts), R32 (no-new-clones), R33 (checks-wired) for C71 and R26 (review-notes), R36 (item-names), R37 (message-names) for C72.
  3. Run `uv run pytest tests/integration/test_golden_license.py tests/unit/test_specification.py`, `mise exec -- rumdl check docs/alpha/features/2026-12-17-alpha-overhaul`, `mise exec -- typos docs/alpha/features/2026-12-17-alpha-overhaul`. Expected: all pass, no findings.
  4. Commit by the commit skill.

## Task 2: Check that prompts name only what exists

`test(alpha): Check that prompts name only what exists`

- Files: change `tests/helpers.py`, `tests/unit/test_skills.py`, `tests/unit/test_full_track.py`, `tests/unit/test_do_skill.py`, `docs/specification.md`.
- Interfaces: produces `tests/helpers.py::PROMPT_FILES: tuple[Path, ...]` (every `skills/**/*.md`, `agents/*.md`, `project-files/skills/*/SKILL.md` and `project-files/agents/*.md`, 57 files at 0aa401d) and `tests/helpers.py::prompt_problems(path: Path, text: str) -> list[str]`, each problem `<path>: <name> doesn't exist`.
- Steps:
  1. Write `test_prompts_name_only_what_exists` in `tests/unit/test_skills.py`: `prompt_problems` is empty for every file of `PROMPT_FILES`, and `prompt_problems(Path("skills/x/SKILL.md"), "Run `alpha frobnicate` here.")` returns one problem naming `alpha frobnicate`. Run `uv run pytest tests/unit/test_skills.py -k name_only_what_exists`. Expected: fails, `prompt_problems` doesn't exist.
  2. Write `prompt_problems` from the helpers `cli_calls`, `assert_cli_through_plugin_root` and `assert_cli_calls_are_real`, folded into it, plus: a bare `` `alpha <word>` `` code span is a CLI call; `${CLAUDE_PLUGIN_ROOT}/<path>` exists under the plugin root (only in kit prompts; a copied prompt has no plugin root); `/alpha:<s>` names a folder of `skills/`; `` `alpha:<x>` `` names `agents/<x>.md` or `skills/<x>/`; `.claude/alpha/hooks/<f>.py`, `.claude/alpha/checks/<f>.py`, `.claude/skills/…` and `.claude/agents/…` are keys of `alpha.generate.copied_files`; a backticked principle id in parentheses is in `defaults/defaults.toml`; a playbook a router table names exists.
  3. Delete the tests it folds in: `test_skills.py` `cli_through_plugin_root`, `cli_calls_name_real` and the removed-skills half of line 324's test; `test_full_track.py` lines 60, 80-82 and 89-98; `test_do_skill.py` lines 29 and 55. Move `test_full_track.py`'s read-only agent check (lines 73-79) to `test_skills.py` as `test_R43_read_only_agents_cannot_edit`. Point R43's Test cell at `unit/test_skills.py`.
  4. Run `uv run pytest tests/unit`. Expected: all pass, `test_prompts_name_only_what_exists` among them.
  5. Commit by the commit skill.

## Task 3: Drop the tests of prompt wording

`test(alpha): Drop the tests of prompt wording`

- Files: change `tests/unit/test_skills.py`, `tests/unit/test_full_track.py`, `tests/unit/test_do_skill.py`, `tests/unit/test_project_skills.py`, `tests/unit/test_ported_commit_tools.py`, `tests/integration/test_apply.py`, `docs/specification.md`.
- Interfaces: consumes Task 2's `prompt_problems`.
- Steps:
  1. Delete every test that asserts a prompt holds or lacks a phrase, the list in `.claude/alpha/notes/stage3a-research/prompt-tests.md` (a) and its banned-phrase and code-to-prompt sync items (c), about 35 functions; in `test_apply.py`'s R48 test only the phrase asserts, in `test_full_track.py` the reviews.md phrase part of the R43 test. Keep the frontmatter, licence-notice and size-budget tests and `test_project_skills.py`'s reviewer JSON keys test (line 56), the contract between the reviewer prompt and `review_record.py`. Merge the four licence-notice tests into one, `test_every_ported_prompt_credits_its_source`.
  2. Drop the deleted files' names from the Test cells of R4, R8, R13, R26, R35, R40 and R49, and update the module docstrings of `test_skills.py` and `test_full_track.py`; delete `test_full_track.py` if nothing is left in it.
  3. Run `uv run pytest tests/unit tests/integration/test_apply.py tests/unit/test_specification.py`. Expected: all pass; `grep -c "def test_" tests/unit/test_skills.py` falls.
  4. Commit by the commit skill. The body names C11, C13, C14, C15, C18 and C26, whose wording tests go.

## Task 4: Turn on Python complexity rules

`feat(recipes): Turn on Python complexity rules`

- Files: change `recipes/python/pyproject.toml.tmpl`, `docs/specification.md`; create `tests/end-to-end/test_complexity_slow.py`; test `tests/integration/hooks/test_post_edit.py`, `tests/integration/test_baseline.py`, `tests/integration/checks/test_ratchet.py`, `tests/fixtures/baseline-output/ruff.txt`, `tests/fixtures/golden/python-ml-single/files.txt`, `tests/fixtures/golden/web-ts-plus-python-api/files.txt`, `tests/fixtures/golden/adoption/commands.txt`.
- Interfaces: produces the Python template's ruff `select` with `C901`, `PLR0913` and `PLR0915` at ruff's defaults (complexity 10, 5 arguments, 50 statements; verified: ruff's docs, research note complexity-checks.md).
- Steps:
  1. Both tests lint with alpha's own ruff (`uv run ruff`) and `--config` pointing at the `pyproject.toml` the Python template renders, so they read the template's `select`. Write `test_R19_complexity_blocks_new_code` in `test_post_edit.py`: an edit adding `def tangled(x)` of McCabe complexity 12 is blocked, the reason naming `C901` and `tangled`. Write `test_R19_complexity_findings_only_fall` in `test_baseline.py`: a baseline of two `C901` findings in `a.py`; a third makes the ratchet fail naming `a.py` and `C901`, and removing one tightens it. Run both. Expected: both fail, the template doesn't select `C901`; record the real failing output.
  2. Add the three rules to the template's `select`. Re-record `ruff.txt` with a `C901` finding and add its entry to `test_ratchet.py`'s expected counts.
  3. Write `tests/end-to-end/test_complexity_slow.py::test_R19_a_generated_project_blocks_complex_code` (slow): in a bootstrapped Python project, a function of complexity 12 fails `mise run check:component:<name>` naming `C901`.
  4. Set R19's Test cell to name both tests and the slow file.
  5. Run `ALPHA_GOLDEN=record uv run pytest tests/end-to-end/test_pins.py`, then `git diff --stat tests/fixtures/golden`. Expected: only the Python scenarios' `pyproject.toml` select lines and `adoption/commands.txt` change.
  6. Run `uv run pytest`. Expected: all pass. Commit by the commit skill with the trailer `Change-list: C71 (complexity-checks)`.

## Task 5: Turn on TypeScript complexity rules

`feat(recipes): Turn on TypeScript complexity rules`

- Files: change `recipes/typescript/biome.json.tmpl`; test `tests/fixtures/baseline-output/biome.txt`, `tests/integration/checks/test_ratchet.py`, `tests/fixtures/golden/web-ts-plus-python-api/files.txt`.
- Interfaces: produces Biome's `complexity` block with `noExcessiveCognitiveComplexity`, `useMaxParams` and `noExcessiveLinesPerFunction` at `"error"` (their defaults: 15, 4, 50; two default to info, which `--error-on-warnings` doesn't fail; verified: `biome explain` 2.6.11, research note complexity-checks.md).
- Steps:
  1. Spike: run Biome 2.6.11 (Run needs) with the new block on a function of cognitive complexity 16, `--reporter=github`. Record its output into `biome.txt`, and the line `test_ratchet.py` must read. Expected: one `::error` line titled `lint/complexity/noExcessiveCognitiveComplexity`; a different form gets a Ruling.
  2. Add the expected count to `test_ratchet.py`. Run `uv run pytest tests/integration/checks/test_ratchet.py`. Expected: fails until the template has the block (the fixture's config is the template's).
  3. Add the block to `biome.json.tmpl`. Re-record the pins as Task 4 does. Expected: only `web-ts-plus-python-api/files.txt`'s `biome.json` changes.
  4. Run `uv run pytest`. Expected: all pass. Commit with the trailer `Change-list: C71 (complexity-checks)`.

## Task 6: Lint Rust with clippy at stop

`feat(recipes): Lint Rust with clippy at stop`

- Files: change `recipes/rust.toml`, `docs/specification.md`; test `tests/unit/test_recipes.py`, `tests/fixtures/golden/rust-cli/files.txt`.
- Interfaces: produces Rust's `typecheck` command `cargo clippy --all-targets --no-deps -- -D warnings`, equal to its `lint`, so CI's second run is cargo's no-op.
- Steps:
  1. Write `test_R19_rust_lints_at_stop` in `test_recipes.py`: the Rust recipe's `typecheck` equals its `lint`, and `component_checks` gives a `typecheck` check that runs at stop. Run it. Expected: fails, `typecheck` is `cargo check --all-targets`.
  2. Change `typecheck` in `recipes/rust.toml` and the comment above `[commands]`. Change the Checks table's lint row as Run needs says.
  3. Re-record the pins. Expected: only `rust-cli/files.txt` changes (its principles, `CONTRIBUTING.md` commands table and `mise.toml`).
  4. Run `uv run pytest`. Expected: all pass. Commit with the trailer `Change-list: C71 (complexity-checks)`.

## Task 7: Capture a newly enabled rule's findings

`feat(alpha): Capture a newly enabled rule's findings`

- Files: change `src/alpha/baseline.py`, `docs/specification.md`; test `tests/integration/test_baseline.py`.
- Interfaces: none new; `baseline.capture(target: Path, check: str) -> str` keeps its signature.
- Steps:
  1. Write `test_R3_capture_takes_a_rule_the_baseline_lacks`: a baseline holding `a.py E501: 2`; capture with findings `a.py E501: 2` and `a.py C901: 3` succeeds and records both. And `test_R3_capture_still_refuses_growth_of_a_baselined_rule`: findings `a.py E501: 3` refuse, naming `a.py E501: 3 now, 2 in the baseline`, as today. Run both. Expected: the first fails with "would grow its baseline".
  2. In `capture`, refuse only the grown entries whose rule the old baseline has for some file. Add Rule 26's clause.
  3. Run `uv run pytest tests/integration/test_baseline.py`. Expected: all pass. Commit by the commit skill.

## Task 8: Fail CI on clones a change adds

`feat(alpha): Fail CI on clones a change adds`

- Files: change `registry/tools.toml`, `src/alpha/repo_checks.py`, `project-files/checks/diff_checks.py`, `defaults/defaults.toml`, `docs/specification.md`; test `tests/integration/checks/test_diff_checks.py`, `tests/integration/test_repo_checks.py`, `tests/helpers.py`, `tests/end-to-end/test_complexity_slow.py`, `tests/fixtures/golden/python-ml-single/files.txt`, `tests/fixtures/golden/rust-cli/files.txt`, `tests/fixtures/golden/web-ts-plus-python-api/files.txt`, `tests/fixtures/golden/adoption/commands.txt`.
- Interfaces: produces the registry pin `jscpd` (`mise = "github:kucherenko/jscpd"`, `version = "5.4.4"`, `fails_with = 1`), the repository check `duplication` (runs on pull requests, unbaselined: "it checks only a pull request's own clones"), and `diff_checks.duplication() -> int`.
- Steps:
  1. Spike: with jscpd 5.4.4 (Run needs), run `jscpd --baseline-from-ref <base> --fail-on-new-clones --format python,typescript,javascript,rust --reporters json --output <tmp> .` on a repo whose branch adds a 60-token block copied from another file, and on one whose only clone is in Markdown. Record the exit codes, the JSON fields and the message naming both places (unverified: these flags and fields, research.md). Expected: exit 1 and both places named on the first, 0 on the second; a different form gets a Ruling.
  2. Write `test_R32_a_new_clone_fails` and `test_R32_clones_in_docs_pass` in `test_diff_checks.py`, with a stub `jscpd` on `PATH` replaying the spike's output, and `test_R32_duplication_skips_a_push` (no `ALPHA_BASE`: exit 0 and a line saying it checks pull requests only). Add a `duplication` seed to `tests/helpers.py`'s `REPO_SEEDS`, and `test_R32_duplication_is_wired` to `test_repo_checks.py`. Run them. Expected: fail, the check doesn't exist.
  3. Add the registry entry with its rationale and limitations, `duplication` to `CATALOG` and to `repo_checks`'s commands for every project, the `duplication` subcommand to `diff_checks.py` on the pattern of `squawk`, and `ci:duplication` to the principle's `checked_by` in `defaults.toml`.
  4. Add `test_R32_a_generated_project_fails_on_a_clone` to `test_complexity_slow.py`. Set R32's Test cell.
  5. Re-record the pins. Expected: every scenario's `mise.toml`, `CONTRIBUTING.md` checks list and `principles.toml` change, and nothing else.
  6. Run `uv run pytest`. Expected: all pass. Commit with the trailer `Change-list: C71 (complexity-checks)`.

## Task 9: Fail CI on dead Python code

`feat(alpha): Fail CI on dead Python code`

- Files: change `registry/tools.toml`, `src/alpha/repo_checks.py`, `defaults/defaults.toml`, `docs/specification.md`; test `tests/integration/test_repo_checks.py`, `tests/helpers.py`, `tests/fixtures/golden/python-ml-single/files.txt`, `tests/fixtures/golden/web-ts-plus-python-api/files.txt`, `tests/fixtures/golden/adoption/commands.txt`.
- Interfaces: produces the registry pin `vulture` (`mise = "pipx:vulture"`, `version = "2.16"`) and the repository check `dead-code` over the Python components' folders, at vulture's default confidence.
- Steps:
  1. Spike: run `uvx vulture==2.16 <folder>` (Run needs) on a module with an unused function and on a clean one. Record the exit codes and output. Expected: 3 with `unused function` and the file and line, 0 clean (unverified: research note complexity-checks.md); a different code gets a Ruling and `fails_with` takes the real one.
  2. Write `test_R32_dead_code_is_wired` (a project with a Python component gets `dead-code` over its folder; a Rust-only project doesn't) and add a `dead-code` seed. Run it. Expected: fails.
  3. Add the registry entry, `dead-code` to `CATALOG` (pull requests, baselinable) and to `repo_checks` when a component is Python, and `ci:dead-code` to `checked_by`. Extend R32's Test cell.
  4. Re-record the pins. Expected: the Python scenarios' `mise.toml`, checks list and principles change.
  5. Run `uv run pytest`. Expected: all pass. Commit with the trailer `Change-list: C71 (complexity-checks)`.

## Task 10: Refuse a plan task without its name

`feat(alpha): Refuse a plan task without its name`

- Files: change `src/alpha/plan_check.py`, `src/alpha/run_status.py`, `skills/plan/SKILL.md`, `skills/execute/SKILL.md`, `docs/specification.md`; test `tests/unit/test_plan_check.py`, `tests/integration/test_status_run.py`, `tests/end-to-end/test_pins.py`.
- Interfaces: produces `alpha.plan_check.TASK_HEADING: re.Pattern[str]`, matching `## Task <N> (<name>): <title>` with groups `number`, `name`, `title`, `<N>` a number or `R<m>`, `<name>` two or three kebab-case words; `run_status.plan_tasks` reads it in place of its own `_TASK`.
- Steps:
  1. Write `test_R36_a_task_needs_a_name`: `plan check` on a plan with `## Task 3: Pin outputs` reports `Task 3 has no name: write ## Task 3 (<two-or-three-words>): Pin outputs`, and on `## Task 3 (pin-outputs): Pin outputs` reports nothing. Write `test_R36_status_counts_named_tasks` in `test_status_run.py`. Run them. Expected: fail, a named heading isn't a task today.
  2. Define `TASK_HEADING`, use it in both modules, delete `run_status._TASK`. Change the plan template's heading and the execute skill's references.
  3. Give the fixture plan in `test_pins.py` named headings; its pinned `ok:` stays.
  4. Run `uv run pytest`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 11: Name rulings and questions in the ledger

`feat(alpha): Name rulings and questions in the ledger`

- Files: change `src/alpha/run_status.py`, `skills/execute/SKILL.md`, `skills/execute/autopilot.md`, `skills/execute/reviews.md`, `skills/autopilot/SKILL.md`; test `tests/unit/test_run_status.py`, `tests/integration/test_status_run.py`.
- Interfaces: consumes Task 10's `TASK_HEADING`. Produces the ledger forms of `docs/specification.md`'s Ledger lines table: every task line `Task <N> (<name>): …`; a ruling written as `Task <N> (<name>): Ruling (<name>) [<scope> <class>]: …` and stored as `Ruling <k> (<name>)`; a question `Q<n> (<name>): …`.
- Steps:
  1. Write `test_R36_rulings_and_questions_have_names`: `alpha build record` exits 1 on `Task 3 (pin-outputs): Ruling [build low]: a — b — c`, saying `a ruling needs its name: Task 3 (pin-outputs): Ruling (<two-or-three-words>) [build low]: …`; on `Q2: Task 3: confirmation: …` likewise; on a task name the plan's heading doesn't have, naming the plan's. With names it stores `Ruling 1 (fnv-hash)`, and `alpha status --build` prints each ruling and question with its name. Run it. Expected: fails.
  2. Change the ledger regexes, `check_line`'s numbering and refusals, and `read_ledger`'s rebuilt line. Change each prompt's example lines to the new forms; Task 2's test keeps them naming real commands.
  3. Run `uv run pytest`. Expected: all pass. Commit by the commit skill.

## Task 12: Refuse a review finding without its name

`feat(hooks): Refuse a review finding without its name`

- Files: change `project-files/hooks/review_record.py`, `project-files/hooks/review.py`, `project-files/hooks/accept.py`, `project-files/agents/principles-reviewer.md`; test `tests/integration/hooks/test_review_record.py`, `tests/integration/hooks/test_review.py`, `tests/unit/test_project_skills.py`, `tests/fixtures/golden/hooks/cases.json`, `tests/fixtures/golden/hooks/decisions.txt`.
- Interfaces: produces a finding's `name` key (two or three kebab-case words), shown as `F-<6 hex> (<name>)` wherever a finding is printed; `accept F-<6 hex>` keeps working with or without the name.
- Steps:
  1. Write `test_R36_a_finding_needs_a_name`: a report whose finding has no `name`, or `name: "Bad Name"`, is sent back saying how to write it; with `name: "rule2-unquoted"` it records, and the gate's message shows `F-043108 (rule2-unquoted)`. Run it. Expected: fails.
  2. Add `name` to `_TEXT_KEYS` with its check, to the kept finding, to `CONTRACT` and to the reviewer prompt's JSON example; show it in `_finding_line`, the gate message and `accept.py`; let `accept`'s regex take an optional `(<name>)`. Keep `test_project_skills.py`'s reviewer keys test in step with `_TEXT_KEYS`.
  3. Re-record the pins. Expected: only `hooks/cases.json` and `hooks/decisions.txt` change.
  4. Run `uv run pytest`. Expected: all pass. Commit with the trailer `Change-list: C72 (named-findings-hook)`.

## Task 13: Ask for names of ids in messages

`feat(hooks): Ask for names of ids in messages`

- Files: create `project-files/hooks/message_names.py`, `tests/integration/hooks/test_message_names.py`; change `src/alpha/render/claude_settings.py`, `docs/specification.md`; test `tests/fixtures/golden/python-ml-single/files.txt`, `tests/fixtures/golden/rust-cli/files.txt`, `tests/fixtures/golden/web-ts-plus-python-api/files.txt`, `tests/fixtures/golden/adoption/commands.txt`, `tests/fixtures/golden/hooks/cases.json`, `tests/fixtures/golden/hooks/decisions.txt`.
- Interfaces: consumes Task 10's `TASK_HEADING`, Task 11's ledger forms and Task 12's finding `name`. Produces `message_names.known(root: Path) -> dict[str, set[str]]`, each id (`R9`, `C48`, `Task 3`, `Ruling 1`, `Q4`, `F-043108`) to the full forms it has, read from every `<ID> (<name>)` in `docs/specification.md`, `docs/alpha/specification.md`, the newest ledger and the `.md` files of its plan's folder, and the last review's findings; and `message_names.unnamed(text: str, known: dict[str, set[str]]) -> list[str]`.
- Steps:
  1. Write the tests: `test_R37_a_question_without_names_is_blocked` (a ledger with `Task 3 (pin-outputs): Ruling 1 (fnv-hash)`; PreToolUse `AskUserQuestion` whose question says "Ruling 1" exits 2 naming `Task 3: Ruling 1 (fnv-hash)`); `test_R37_named_or_unknown_ids_pass` ("Ruling 1 (fnv-hash)" passes, and so does "R2" that no item has); `test_R37_a_repeated_ruling_number_names_every_match`; `test_R37_the_last_message_is_checked_at_stop` (Stop with `last_assistant_message` naming `F-043108` alone prints `{"decision": "block", …}`); `test_R37_a_stop_blocks_only_once` (`stop_hook_active` true: passes). Run them. Expected: fail, the hook doesn't exist.
  2. Write `message_names.py` on `_common`'s helpers and `consistency.py`'s `ID_NAME` regex; a question's text is every string under `tool_input.questions`. Wire it in `claude_settings.py`'s hooks table: PreToolUse matcher `AskUserQuestion` and Stop, each with a 10 s timeout. Set R37's Test cell.
  3. Re-record the pins. Expected: every scenario's `settings.json` and `adoption/commands.txt` gain the entries; the hooks pins gain the new hook's table.
  4. Run `uv run pytest`. Expected: all pass. Commit with the trailer `Change-list: C72 (named-findings-hook)`.

## Task 14: List complexity added and removed in the brief

`feat(hooks): List complexity added and removed in the brief`

- Files: change `project-files/hooks/review.py`, `project-files/agents/principles-reviewer.md`, `recipes/python.toml`, `recipes/typescript.toml`, `src/alpha/recipes.py`, `docs/specification.md`; test `tests/integration/hooks/test_review.py`, `tests/unit/test_recipes.py`, `tests/fixtures/golden/python-ml-single/files.txt`, `tests/fixtures/golden/web-ts-plus-python-api/files.txt`, `tests/fixtures/golden/adoption/commands.txt`.
- Interfaces: consumes Task 4's and Task 5's rules. Produces each recipe's `[complexity]` table, `command` (files as `{files}`), `stdin` (one file read from stdin, as `{file}`) and `pattern` (a regex with groups `file`, `line`, `rule`), rendered into the principles file's components as `complexity`; Rust has none. Produces `review.complexity_sections(root: Path, base: str, files: list[str], principles: dict[str, Any]) -> list[str]`, the `## Complexity added` and `## Complexity removed` sections.
- Steps:
  1. Write `test_R28_the_brief_lists_complexity_and_names` (complexity half): a change that removes `C901` from `f` in `a.py` and adds `g` and `h` there gives `## Complexity removed` naming `a.py: f` and the added `g`, `h`; one that adds a complex `k` gives `## Complexity added` naming `a.py: k`. Write `test_R28_a_missing_tool_is_not_measured` (a command not found: the section says `not measured: <command> isn't installed; run its setup command`) and `test_R28_rust_is_not_measured`. Run them. Expected: fail.
  2. Add the tables to the Python and TypeScript recipes (Python `uv run ruff check --select C901,PLR0913,PLR0915 --output-format concise {files}` and its `--stdin-filename {file} -` form, verified: research note brief-deltas.md; TypeScript from Task 5's spike), render them, and write `complexity_sections`: head from `command`, base from `git cat-file -p <base>:<path>` through `stdin`, a finding's function the defined name at or above its line by `consistency.defined_names`, each run through `_common.run_command` with a timeout. Call it from `brief` after Shortcuts added. Add the reviewer prompt's bullet: a removed finding whose function was only split into helpers that shorten it is a `lean-structure` finding.
  3. Re-record the pins. Expected: the Python and TypeScript scenarios' principles gain `complexity`. Set R28's Test cell.
  4. Run `uv run pytest`. Expected: all pass, and `review.brief`'s own findings don't rise. Commit with the trailer `Change-list: C71 (complexity-checks)`.

## Task 15: List opt-outs and new names in the brief

`feat(hooks): List opt-outs and new names in the brief`

- Files: change `project-files/hooks/review.py`, `project-files/agents/principles-reviewer.md`; test `tests/integration/hooks/test_review.py`.
- Interfaces: consumes Task 14's `complexity_sections` call site. Produces `review.added_opt_outs(root: Path, base: str, files: list[str]) -> list[str]` and `review.new_names(root: Path, base: str, files: list[str]) -> list[str]`.
- Steps:
  1. Write the names half of `test_R28_the_brief_lists_complexity_and_names`: a new public class `Gap` in a source file and a glossary table (`Term | Meaning | Avoid | Code`) not listing it gives `## New names` with `Gap`; a private `_gap` isn't listed; with no glossary table of code names the section is left out. Write `test_R28_the_brief_lists_added_opt_outs`: an added `# noqa: E501` and an added Exceptions row each appear under `## Opt-outs added`; one moved within a file doesn't. Run them. Expected: fail.
  2. Write both from `consistency.defined_names` and `consistency.glossary` (public: no leading `_` in Python, `export` in TypeScript, `pub` in Rust) and `_common.opt_outs` and `newly_excepted`, compared base to head as `guard_paths.unexcused_opt_outs` does. Add the reviewer prompt's bullets: a new name no term lists is judged under `one-vocabulary`, an added opt-out under `never-weaken-checks`.
  3. Run `uv run pytest`. Expected: all pass. Commit by the commit skill.

## Task 16: List clones a change adds in the brief

`feat(hooks): List clones a change adds in the brief`

- Files: change `project-files/hooks/review.py`, `project-files/agents/principles-reviewer.md`; test `tests/integration/hooks/test_review.py`.
- Interfaces: consumes Task 8's `jscpd` pin and its spike's JSON fields. Produces `review.added_clones(root: Path, files: list[str], changed: dict[str, set[int]]) -> list[str]`, the `## Clones added` section.
- Steps:
  1. Write `test_R28_the_brief_lists_added_clones` with a stub `jscpd` replaying Task 8's JSON: a clone overlapping a changed line is listed with both places; one wholly in unchanged lines isn't; jscpd missing gives `not measured`. Run it. Expected: fails.
  2. Write `added_clones` on `changed_lines`, running the project's pinned `jscpd` command with `--reporters json --output <tmp>` through `_common.run_command`. Add the reviewer prompt's bullet: a clone added is judged under `lean-structure`.
  3. Run `uv run pytest`, then `uv run ruff check --select C901,PLR0911,PLR0912,PLR0913,PLR0915 --statistics src project-files`. Expected: all pass, and the count is at most 83. Commit by the commit skill.

## As built

Where the build differs from the tasks above; the rulings and their reasons are in the build log.

- **Task 7.** A capture takes a new rule's findings freely only for a tool's rule and only when a kit update turned it on (Q18 (uncaptured-or-clean), Q19 (tool-rule-wording)).
- **Task 8.** The check leaves out not-code folders (Q20 (not-code-clones)). `diff_checks.clones_since` judges the clones for the check and for Task 16's list.
- **Task 9.** vulture isn't used: 48 of its 49 findings on framework code were false. `project-files/checks/dead_code.py` reports unused functions and unreachable code only.
- **Task 13.** A ruling's full form is `Task 3 (pin-outputs): Ruling 1 (fnv-hash)`. An id counts as named when one of its own names stands anywhere in the message.
- **Task 14.** `project-files/hooks/complexity.py` holds the sections. A recipe's `[complexity]` table is `command`, `pattern` and `config`, with no `stdin`: Biome prints no finding on stdin, so both sides are read from files.
- **Tasks 15 and 16.** `project-files/hooks/additions.py` holds the opt-outs, new names and clones, called with `complexity.py` from `review._change_facts`, so the guard of every Bash call loads neither. New names are listed only where `one-vocabulary` is active.

Spec wording the build needs and the user hasn't approved; the specs keep the approved text until then:

- Q21 (dead-code-kinds): R32 (no-new-clones) and F8 (complexity-checks) name the kinds the dead-code check covers, and F8 no longer names vulture.
- Q22 (dead-code-not-code): Rule 25 lists the dead-code check beside the duplication check.
- Q23 (accept-with-name): the Commands table and R27 (risk-accept) say `accept F-<id>` works with or without the name; the Ledger lines table shows `fixed F-<id> (<name>)`.
- Q24 (names-check-leniency): what the message check lets pass.
- Q25 (complexity-limits): what the brief's complexity sections don't tell apart or measure.
- Q26 (widen-complexity-row): C71 (complexity-checks) also covers `additions.py`.

## Left for later stages

- **3b (component-edges).** F9, with its four questions: a uv workspace for Python monorepos, packages within a component, TypeScript workspaces, a Python member's import name.
- **3c (behavior-rows).** F11's product requirements: a project's own requirements gain names, with F15 (model-skill), which writes them, and the scenario pins of their tables. The brief's `## New names` reaches a generated project once its glossary has code names (F15).
- **Stage 4.** A 2.14.1 base has no `installed.json`, so `capture` refuses the new rules there: alpha and mental need Exceptions rows or fixes when they move to 3.0.
- **Stage 5.** Opt-outs of a whole file (`# ruff: noqa`, `@ts-nocheck`) that no check reads; the slow patterns `TS_LEXER` and `TS_DEFINES` in `consistency.py`; the ledger line checks in `run_status.py`, which grew with each refusal.
