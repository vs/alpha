# Docs and code drift apart unnoticed: plan

Status: approved by the user on 2026-12-15, built by autopilot, in a worktree
Spec: specification.md · Research: research.md

Fix the six causes the spec names, each with its integration test on a fixture shaped like mental. Task 1 builds the opt-out parser and the guard that uses it, and Task 2 puts the new guard in this checkout's own install, so later tasks can write test strings that name suppressions. Tasks 3 to 5 build the drift check and wire it in as a repository check. Tasks 6 to 8 change the brief, the parts and the fix check. Task 9 adds principle rulings, and Task 10 the text of the reviewer and the skills. Task 11 gives alpha's own legacy opt-outs their rows, brings alpha's install to the finished kit, and checks mental read-only. Tasks 3 to 5 consume Task 1's parser; Tasks 7 and 8 both change the brief record Task 7 reshapes; Task 10 describes what Tasks 6 to 9 built.

This plan, like the spec, names suppression comments in words: until Task 2, this checkout's file guard blocks prose that spells them.

## Global constraints

- A drift finding prints as `<file>:<line>: drift/<rule>: <message>`, the message saying how to fix it; `note:` lines don't fail; exit 1 on any finding.
- Drift rules: `exception-path`, `exception-unbacked`, `lint-off`, `opt-out-without-row`, `enforced-by`, `docs-map`, `dead-citation`, `lint-list`.
- `drift.py` writes nothing, runs only `git` and, with a tracked `Cargo.toml`, `clippy-driver -W help`, and reads nothing under `.claude/`.
- `PART_LINES = 1500` diff lines per part; a file whose own diff is bigger is a part alone.
- Hooks and checks stay stdlib-only and parse on Python 3.9 (late `tomllib` imports, as `stop_checks.py` does).
- Test names start with the spec's ID (`test_F10_…`), behind the ID of the row of `docs/specification.md` that lists them (`test_R18_1_F1_…`), which `tests/unit/test_specification.py` requires; the spec's Test column names them.
- Commit subjects: conventional, scopes alpha, hooks, recipes, defaults or spec, description at most 50 characters, imperative, capitalized, no period.

## Review Focus

1. A multi-line Rust attribute (`#[expect(\n    clippy::print_stdout,\n    reason = "…",\n)]`): the user expects it read as one opt-out naming `clippy::print_stdout` at the attribute's first line. Test: Task 3, `test_R18_1_F3_an_opt_out_without_a_row_fails`.
2. A part's reviewer that records the same part twice (a rerun after a missed hand-back): the user expects the second report to replace the first part's findings, not add to them. Test: Task 7, `test_R19_2_F13_every_part_of_a_big_review_records`.
3. A Cargo lints table that turns a group on and one of its lints off (`pedantic = { level = "warn", priority = -1 }`, `cast_precision_loss = "allow"`): the user expects that lint off. Test: Task 3, `test_R18_2_F1_a_lint_its_group_turns_on_and_its_entry_off_is_off`.
4. An Exceptions row whose path is a glob (`**/tests/**`): the user expects it to cover every matching file, for the path check, the backing and the guard. Test: Task 3, `test_R18_1_F2_a_row_for_a_missing_path_fails`; Task 1, `test_F10_an_opt_out_needs_a_row_naming_its_rule`.
5. A fix check over a finding on a file the fix deleted: the user expects no changed lines for it and no crash. Test: Task 8, `test_R9_3_F14_a_fix_check_files_findings_on_changed_lines`.

## Checkpoints

- After Task 5: Tasks 6 to 11 rely on the drift check's output format, its rules and its wiring as a repository check.
- After Task 8: Tasks 9 to 11 describe the brief, part and record formats Tasks 6 to 8 settle.

## Run needs

None.

## Task 1: One opt-out parser, and a guard that asks per rule

`fix(hooks): Ask for a row naming each added opt-out`

- Files: change `project-files/hooks/_common.py`; change `project-files/hooks/guard_paths.py`; test `tests/integration/hooks/test_guard_paths.py`; change `docs/specification.md`.
- Interfaces: produces, in `_common`: `class OptOut(NamedTuple): line: int; marker: str; rules: tuple[str, ...]`; `def opt_outs(text: str) -> list[OptOut]`; `def rule_key(name: str) -> str` (lowercase, `-` as `_`, no `clippy::` prefix); `def row_rules(row: ExceptionRow) -> set[str]` (the `rule_key`s of the lint tokens in a row's check cell, by the spec's "Rules a row names", markers included, `drift/<rule>` excluded), `def names_rule(row: ExceptionRow, rule: str) -> bool` (`row_rules` or a whole backticked token equal by `rule_key`), `def row_paths(row: ExceptionRow) -> list[str]` (each backticked path; `<path>::<item>` names `<path>`), `def row_cells(row)`, `def cell_tokens(row)` and `def read_toml(path)`; `def rows_for(rows: list[ExceptionRow], rel: str) -> list[ExceptionRow]` (rows whose path, a file, a folder, or a glob when it holds `*`, covers `rel`); `PROSE_SUFFIXES = (".md", ".mdx", ".rst", ".txt", ".adoc")`.
- Steps:
  1. Write `test_F10_an_opt_out_needs_a_row_naming_its_rule`: with a row `` `mentalc/src/main.rs` | `clippy::exit` | x ``, an Edit adding `#[expect(clippy::print_stdout, reason = "x")]` to `mentalc/src/main.rs` is blocked and the reason holds `clippy::print_stdout`; with a second row naming `clippy::print_stdout` it passes; a row `` `**/tests/**` | `clippy::unwrap_used` `` lets an Edit add `#[allow(clippy::unwrap_used)]` to `api/tests/a.rs`. Write `test_F10_prose_is_not_scanned_for_opt_outs`: an Edit adding a Python noqa comment to `docs/notes.md` with no row passes. Run `uv run pytest tests/integration/hooks/test_guard_paths.py -k F10`. Expected: both fail (the Rust edit passes today; the prose edit is blocked today).
  2. Write `opt_outs` in `_common.py` by the spec's "Opt-outs" bullet: a Rust attribute read up to its `)]` across lines and reported at its first line, `reason = …` dropped; Python noqa, type-ignore and pyright-ignore comments; ESLint disable comments, Biome's ignore comment and the TypeScript directives; a marker inside a `"` or `'` string skipped, found by a scan of its line that honors escapes and stops at the marker's comment leader, as is a Rust attribute after an unquoted `//`; ESLint, Biome and TypeScript markers counted only at a comment's start. Write `rule_key`, `row_rules`, `names_rule` and `rows_for`.
  3. In `guard_paths.py`, take the seven suppression labels out of `WEAKENING`; skip files whose suffix is in `PROSE_SUFFIXES`; block when an added opt-out (in `opt_outs(new)` beyond `opt_outs(old)`, compared as `(marker, rules)` counts) has a rule, or its marker when it names none, that no row from `rows_for` names by `names_rule`; the message keeps today's form, `This edit weakens a check (<labels>) in <rel>.`, each label the rule or the marker. The other labels (skip markers, strictness) keep today's rule, a row whose path is exactly the file.
  4. Update the File guard bullet of `docs/specification.md`'s Hooks and checks: a row must name each added opt-out's rule, Rust attributes included, and prose files aren't scanned.
  5. Run `uv run pytest tests/integration/hooks/test_guard_paths.py`. Expected: all pass, the existing ones unchanged.
  6. Run `mise run check`. Expected: exit 0.
  7. Commit by the commit skill.

## Task 2: alpha's own install runs the new guard

`chore(alpha): Update alpha's files to the new guard`

- Files: change `.claude/alpha/hooks/_common.py`; change `.claude/alpha/hooks/guard_paths.py`; change `.claude/skills/decision/SKILL.md`.
- Interfaces: consumes Task 1's `opt_outs` in this checkout's installed hooks.
- Steps:
  1. Run `bin/alpha update . --dry-run`. Expected: it lists `.claude/alpha/hooks/_common.py` and `.claude/alpha/hooks/guard_paths.py` as replaced, and no conflict.
  2. Run `bin/alpha update .`, then `bin/alpha commit . --body "<why: later tasks write test strings that name suppressions, which the old guard blocks>" --trailer "<each attribution line>"`. Expected: one commit holding the two files and the render notes alpha keeps.
  3. Run `mise run check`. Expected: exit 0.

## Task 3: Drift checks rows, opt-outs and lints

`feat(hooks): Check Exceptions rows against the code`

- Files: create `project-files/checks/drift.py`; create `tests/integration/checks/test_drift.py`; create `tests/fixtures/clippy-lints.txt`.
- Interfaces: consumes Task 1's `opt_outs`, `rule_key`, `row_rules`, `rows_for`. Reuses the helpers `_common` already has for the Exceptions table, the principles file, source and test globs, `not_code` folders and glob matching. Produces in `drift.py`: `class Finding(NamedTuple): file: str; line: int; rule: str; message: str`; `class LintTable(NamedTuple): defaults: dict[str, str]; groups: dict[str, frozenset[str]]; clippy: frozenset[str]`; `def parse_lint_list(text: str) -> LintTable`; `def lint_on(name: str, table: LintTable | None, levels: dict[str, str], clippy_config: dict[str, Any]) -> bool`; `def scan(root: Path) -> tuple[list[Finding], list[str]]` (findings, notes); `def main() -> None`, printing findings then notes, exit 1 on a finding.
- Steps:
  1. Record `tests/fixtures/clippy-lints.txt` with `clippy-driver -W help > tests/fixtures/clippy-lints.txt` (verified: clippy 0.1.100, `clippy-driver -W help` prints `clippy::print-stdout  allow`, the `clippy::pedantic` and `clippy::restriction` group lines, and `dead-code  warn`, 2026-12-15). In `test_drift.py`, a fixture puts an executable `clippy-driver` on `PATH` that prints that file, and a helper builds a git repo with a `docs/alpha/principles.toml` holding one Rust component `mentalc` (path `mentalc`, source globs `mentalc/src/**/*.rs`, test globs `mentalc/tests/**/*.rs`, `mentalc/src/**/tests.rs`), a tracked `Cargo.toml` and a CONTRIBUTING.md with an Exceptions table.
  2. Write `test_R18_1_F1_rows_for_lints_that_are_off_fail`, `test_R18_1_F2_a_row_for_a_missing_path_fails`, `test_R18_1_F3_an_opt_out_without_a_row_fails` and `test_R18_1_F4_rows_that_name_no_lint_need_only_a_path` with the spec's F1 to F4 values: F1's `[workspace.lints.clippy]` `all` and `pedantic` at warn with priority -1, the `print_stderr` and `exit` rows failing `exception-unbacked`, then passing with `print_stderr = "warn"` and the `#[expect]`, then `lint-off` naming `print_stderr` and `[workspace.lints.clippy]` without the table entry; Review Focus 3's `cast_precision_loss = "allow"` makes an `#[expect(clippy::cast_precision_loss)]` with a row fail `lint-off`; F2's `mentalc/src/cache.rs` row and the `**/tests/**` row; F3's `mentalc/src/backend/api.rs:3`, the wrong-rule row, the right-rule row, a suppression inside a string literal ignored, the Review Focus 1 multi-line attribute reported at its first line; F4's `_typos.toml` and slow-test rows. Run `uv run pytest tests/integration/checks/test_drift.py`. Expected: each fails, since `drift.py` doesn't exist.
  3. Write `parse_lint_list` (the lint lines' name and default level, and the group lines' members, names through `rule_key`), and `lint_on` by the spec's "Lints that are on" (Cargo `all` is the `default` group; `disallowed_methods`, `disallowed_types` and `disallowed_macros` by `clippy.toml`'s keys). Read the configured levels from every tracked `Cargo.toml`'s `[lints.clippy]`, `[lints.rust]`, `[workspace.lints.clippy]` and `[workspace.lints.rust]` and from crate attributes in tracked `.rs` files, an explicit lint entry winning over its groups. Run `clippy-driver -W help` only when `git ls-files` lists a `Cargo.toml`, with a timeout of 30 s; when it is missing, one `lint-list` finding naming the setup command.
  4. Write `scan` for the four row and opt-out rules by the spec's Design, files under `.claude/` and `not_code` skipped, opt-outs only in the files a component's source or test globs match. Each message says the fix: remove the row or add its code (`exception-path`), add the opt-out or remove the row (`exception-unbacked`), turn the lint on in the named table or remove the opt-out (`lint-off`), add a row naming the path and the rule (`opt-out-without-row`). Failure paths: a missing or unreadable `docs/alpha/principles.toml` and a failing git command print the problem and how to fix it, and exit 1.
  5. Run `uv run pytest tests/integration/checks/test_drift.py`. Expected: all pass.
  6. Run `mise run check`. Expected: exit 0.
  7. Commit by the commit skill.

## Task 4: Drift checks claims, the docs map and citations

`feat(hooks): Check claims, docs map and citations`

- Files: change `project-files/checks/drift.py`; test `tests/integration/checks/test_drift.py`.
- Interfaces: consumes Task 3's `scan`, `Finding`, `lint_on`, `LintTable`.
- Steps:
  1. Write `test_R18_3_F5_enforced_by_names_must_exist`, `test_R18_4_F6_docs_map_entries_must_match_files`, `test_R18_4_F7_citations_of_deleted_docs_fail` and `test_R18_1_F8_a_row_excuses_one_path_and_rule` with the spec's F5 to F8 values: F5's `traits_have_two_impls` and `disallowed-types` failing, then passing with the function and the `clippy.toml` list, `Enforced by: reviewer` passing, and `@typescript-eslint/no-explicit-any` found in a tracked config passing; F6's `mentalc/src/mcp.rs` key failing on its `principles.toml` line with `/alpha:update` in the message, and the `mentalvm` note alone exiting 0; F7's doc comment in `model/tests/format.rs` and the `.betterleaksignore` entry failing, the non-comment code line, a token followed by `<`, the gitignored `docs/local/` and a path in `docs/alpha/principles.toml` passing; F8's row leaving only the `.betterleaksignore` finding. Run `uv run pytest tests/integration/checks/test_drift.py -k "F5 or F6 or F7 or F8"`. Expected: each fails on the missing checks.
  2. Add to `scan` the `enforced-by`, `docs-map` and `dead-citation` rules and the note by the spec's Design (full-track folders and `not_code` skipped for claims; comment lines only in code and test files for citations; `git check-ignore` for ignored targets), then drop each finding a row names as `drift/<rule>` for its file.
  3. Run `uv run pytest tests/integration/checks/test_drift.py`. Expected: all pass.
  4. Run `mise run check`. Expected: exit 0.
  5. Commit by the commit skill.

## Task 5: Drift is a repository check, and baselines

`feat(alpha): Run the drift check at Stop and in CI`

- Files: change `src/alpha/repo_checks.py`; change `src/alpha/baseline.py`; change `src/alpha/principles.py`; create `tests/fixtures/baseline-output/drift.txt`; test `tests/integration/checks/test_ratchet.py`; test `tests/integration/test_repo_checks.py`; test `tests/integration/test_adopt_steps.py`; change `docs/specification.md`; change `project-files/checks/drift.py`; change `defaults/defaults.toml`; test `tests/integration/checks/test_drift.py`; test `tests/integration/test_purge.py`.
- Interfaces: consumes Task 4's `drift.py` output. Produces `DRIFT = "drift"` and `DRIFT_BASELINE: Baseline` in `repo_checks.py` (`command` `python3 .claude/alpha/checks/drift.py`, `pattern` `^(?P<file>[^:\n]+):\d+: drift/(?P<rule>[\w-]+):`); `REPO_BASELINED` gains `"drift"`.
- Steps:
  1. Record `tests/fixtures/baseline-output/drift.txt` by running `drift.py` on a repo with an `exception-path` row and a dead citation in `.betterleaksignore`; add `"drift"` to `EXPECTED` in `test_ratchet.py` with those two findings, and to `_kit`, read from `DRIFT_BASELINE`. Write `test_R18_1_F9_drift_is_a_stop_and_ci_check`: a generated project's `principles.toml` has a `[[repo_checks]]` entry `id = "drift"`, `command = "mise run check:drift"`, `stop = true`, `globs = ["**"]`; its `mise.toml` has `check:drift` running `python3 .claude/alpha/checks/drift.py`; with an F2 row committed, the Stop hook blocks naming `drift/exception-path`. Write `test_R18_1_F9_a_drift_baseline_gets_a_plan_step`: answers whose `adoption.baselines` lists `drift` give a `[[baselines]]` entry `id = "drift"` with `DRIFT_BASELINE`'s pattern, and `alpha adopt gaps` lists `p5-baseline-drift`. Run `uv run pytest tests/integration/checks/test_ratchet.py tests/integration/test_repo_checks.py tests/integration/test_adopt_steps.py -k "drift or F9"`. Expected: they fail on the missing check.
  2. Add the `drift` `RepoCheck` (`tool=None`, globs `("**",)`, `stop=True`, `when="pr"`, description `Exceptions rows, opt-outs, claimed enforcement, the docs map and citations match the code`) after `agent-config`; add `drift` to `REPO_BASELINED`; in `_baselines`, take a check without a registry tool's baseline from `DRIFT_BASELINE` when its id is `drift`.
  3. In `docs/specification.md`, add R18.1 to R18.4 (rows and opt-outs; lints that are on; claims; the docs map and citations), each with its Task 3 to 5 tests, and add `drift` to R12.2 and to Hooks and checks' Repository checks line.
  4. Run `uv run pytest`. Expected: all pass; a render or count test that lists the catalog is updated to include `drift`, its file added to this task's commit.
  5. Run `mise run check`. Expected: exit 0.
  6. Commit by the commit skill.

## Task 6: The brief quotes cited rules and lists shortcuts

`feat(hooks): Quote cited rules and shortcuts in the brief`

- Files: change `project-files/hooks/review.py`; test `tests/integration/hooks/test_review.py`; change `docs/specification.md`; change `project-files/hooks/_common.py`; change `project-files/checks/drift.py`; change `README.md`.
- Interfaces: produces in `review.py`: `def cited_rules(root: Path, principles: list[dict[str, Any]], skip: dict[str, Any]) -> list[str]` (the brief lines of `## Rules the principles cite`); `def added_shortcuts(root: Path, old: str, new: str, files: list[str]) -> list[str]` (`<file>:<line>: <text>` lines).
- Steps:
  1. Write `test_F11_the_brief_quotes_cited_rules_and_lists_shortcuts` (with removed, kept and added shortcut lines and an unlisted principle citing G8), `test_F11_shortcut_paths_hold_without_diff_prefixes` and `test_F11_a_cited_rule_is_found_at_gits_line` with the spec's F11 values: a principle whose statement ends `(G6, G7)`, `docs/guidelines/README.md` with `#### G6. Ordered collections only` and `#### G7. Stable hashes` sections and a following `#### G8.` section, a commit adding `/// shortcut: not cryptographic; switch later` to `mentalvm/src/run.rs`; the brief holds both sections' text under `## Rules the principles cite`, not G8's, and `mentalvm/src/run.rs:<its line>: shortcut: not cryptographic; switch later` under `## Shortcuts added`. Run `uv run pytest tests/integration/hooks/test_review.py -k F11`. Expected: fails, no such sections.
  2. Write `cited_rules` by the spec's "Cited rules" bullet: IDs by `[A-Z]+[0-9]+` in each listed principle's statement, headings found with one `git grep -nE` over tracked `.md` files outside `not_code` and the full-track folders, each section read to the next heading of its level or higher, an ID defined twice quoted from both. Write `added_shortcuts` from `git diff -U0` of the files under review. Put both sections in the brief after Stack rules.
  3. Update the Review section's Brief bullet in `docs/specification.md`.
  4. Run `uv run pytest tests/integration/hooks`. Expected: all pass.
  5. Run `mise run check`. Expected: exit 0.
  6. Commit by the commit skill.

## Task 7: A large change is reviewed in parts

`feat(hooks): Review a large change in parts`

- Files: change `project-files/hooks/review.py`; change `project-files/hooks/review_record.py`; change `src/alpha/render/docs.py`; change `project-files/hooks/_common.py`; test `tests/integration/hooks/test_review.py`; test `tests/integration/hooks/test_review_record.py`; test `tests/unit/test_render_docs.py`; change `docs/specification.md`.
- Interfaces: consumes Task 6's brief sections. Produces in `review.py`: `PART_LINES = 1500`; `def parts(root: Path) -> list[list[str]]` (the files of each part, in brief order); `def brief(root: Path, part: int | None = None) -> str`; `def parts_status(root: Path) -> str` (what `review.py parts` prints); the CLI forms `review.py brief`, `review.py brief --part <k>`, `review.py parts`. The `briefs.json` entry per tree gains `parts: int`, `part_files: dict[str, list[str]]` and `handed: list[int]`; a note reviewed in parts gains `parts: int`, `recorded_parts: list[int]`, and each finding `part: int`.
- Steps:
  1. Write `test_R19_1_F12_a_large_change_is_reviewed_in_parts` with the spec's F12 values: 2,400 diff lines across `api/src/`, `api/tests/` and `docs/`; `review.parts` gives 2 or more parts of at most 1,500 diff lines, each file in exactly one, a 1,600-line file alone; `review.brief(root)` raises `ReviewError` naming `review.py parts`; `review.brief(root, 1)` starts `Tree:` and holds `Part: 1 of <n>`, its files' whole diff, no `diff truncated`, and `api/src/` before `api/tests/` before `docs/`; a 10-line change gives one part and today's brief. Write `test_R19_2_F13_a_partial_review_keeps_the_merge_blocked`: recording part 1 through `review_record.py` leaves the gate blocked naming the parts not recorded, `parts_status` shows `1 recorded` and `2 waiting`; recording the last part with no findings and a test pass lets the gate through and `parts_status` ends `all parts recorded`; a report without `"part"` is sent back. In `test_review_record.py`, write `test_R19_2_F13_every_part_of_a_big_review_records`: 12 parts, all 12 briefs handed out, then part 1's report records; part 2 recorded twice keeps only the second report's findings (Review Focus 2). In `test_render_docs.py`, write `test_F16_claude_md_says_to_review_in_parts`: the generated CLAUDE.md line says to run `review.py parts` and start one principles-reviewer per part. Run `uv run pytest tests/integration/hooks tests/unit/test_render_docs.py -k "F12 or F13 or F16"`. Expected: they fail.
  2. Write `parts` by the spec's "Parts" bullet (order by component in principles order, files outside any component last, then source, tests, the rest, each by path; greedy packing; a file over `PART_LINES` alone); `brief(root, part)` with the per-part sections and the part-1-only lists; `parts_status`; drop `DIFF_LINES` and the truncation line; `_remember` keeps one entry per tree and merges `handed`; `last_review` skips a note whose `recorded_parts` lacks a part; `gate` names the parts not recorded, and, when a review is due with more than one part, their count and `review.py parts`.
  3. In `review_record.py`, require `"part"` when the tree's brief has `parts > 1`, refuse a part not in `handed`, and read, merge and write the note under `review.repo_lock(root, "review-note")`, a lock in `<git common dir>/alpha/`, replacing that part's findings.
  4. Change the reviewer line `render/docs.py` writes into CLAUDE.md to say to run `review.py parts` and start one principles-reviewer per part, its prompt naming the part.
  5. In `docs/specification.md`, add R19.1 (parts) and R19.2 (a partial note blocks) with their tests, and update the Review section's Brief and Record bullets.
  6. Run `uv run pytest`. Expected: all pass.
  7. Run `mise run check`. Expected: exit 0.
  8. Commit by the commit skill.

## Task 8: A fix check files findings on the lines it changed

`fix(hooks): Let a fix check file on lines it changed`

- Files: change `project-files/hooks/review.py`; change `project-files/hooks/review_record.py`; test `tests/integration/hooks/test_review.py`; test `tests/integration/hooks/test_review_record.py`; change `docs/specification.md`.
- Interfaces: consumes Task 7's `briefs.json` entry. Produces its field `changed_lines: dict[str, list[list[int]]]` (per file an open finding names, the `[first, last]` line ranges the diff from the reviewed tree to HEAD adds or changes) and the brief section `## Lines the commits since changed`, one `<file>: <ranges>` line per file, ranges written `7` or `7-9`.
- Steps:
  1. Write `test_R9_3_F14_a_fix_check_files_findings_on_changed_lines` with the spec's F14 values: F-1 on `CONTRIBUTING.md`, a fix commit rewriting its line 7; the brief lists `CONTRIBUTING.md: 7`; a report finding on `CONTRIBUTING.md:7` is recorded open; one on `CONTRIBUTING.md:2` is sent back naming `7`; one on `README.md`, unchanged since, is sent back; a finding on a file the fix deleted gives that file no ranges and no error (Review Focus 5). Update `test_R9_3_a_fix_check_reviews_only_whats_new` and `test_R9_3_a_fix_check_record_refuses_new_findings_on_reviewed_files` to F14's rule: the second now files on a changed line and is recorded, and one on an unchanged line is sent back. Run `uv run pytest tests/integration/hooks -k "F14 or R9_3"`. Expected: they fail.
  2. Compute `changed_lines` from `git diff -U0 <base> <head> -- <file>` hunk headers in `brief`, store it, print the section; in `review_record.py`, accept a fix-check finding on a fresh file or on a named file at a line inside its ranges, else send it back naming the fresh files and the ranges.
  3. In `docs/specification.md`, change R9.3's requirement and acceptance check, the Record bullet, and the Decisions line on fix checks to F14's rule.
  4. Run `uv run pytest tests/integration/hooks`. Expected: all pass.
  5. Run `mise run check`. Expected: exit 0.
  6. Commit by the commit skill.

## Task 9: A ruling against a principle waits for the user

`feat(alpha): Make principle rulings wait for the user`

- Files: change `src/alpha/run_status.py`; test `tests/integration/test_status_run.py`; change `skills/execute/SKILL.md`; change `skills/execute/autopilot.md`; change `skills/execute/subagents.md`; change `skills/autopilot/SKILL.md`; change `agents/implementer.md`; change `agents/task-reviewer.md`; change `docs/specification.md`; test `tests/unit/test_full_track.py`; test `tests/unit/test_run_status.py`.
- Interfaces: produces the ruling scope `principle` in `_RULING`, `_RULING_IN` and `_RULING_FORM`; `Ledger.user_rulings` holds uncovered `product` and `principle` rulings, each printed with its scope.
- Steps:
  1. Write `test_F15_a_principle_ruling_waits_for_the_user`: `alpha run record` stores `Task 2: Ruling [principle medium]: FNV hash, not blake3 — plan says no hashing crate — rehash every run file` as `Ruling 1`; `alpha status --run` lists it under `Rulings for the user` as `[principle medium]`; after a `Q1: Task 2: principle: may deterministic-output allow FNV here? — provisional: blake3 — affects: Task 2 — covers: Task 2 ruling 1` line it no longer does. Run `uv run pytest tests/integration/test_status_run.py -k F15`. Expected: fails, the record refuses the scope.
  2. Add `principle` to the three patterns and keep it beside `product` in `read_ledger`'s filter.
  3. In `skills/execute/SKILL.md` section 2, define the `principle` scope by the spec's execute bullet (the build keeps the principle; the ruling gets a `Q<n>` line of kind `principle` in every mode); in `autopilot.md` and `subagents.md`, name `principle` where they name `product` rulings. Update R8.5 in `docs/specification.md`.
  4. Run `uv run pytest`. Expected: all pass.
  5. Run `mise run check`. Expected: exit 0.
  6. Commit by the commit skill.

## Task 10: The reviewer and the skills say the new rules

`feat(alpha): Teach the reviewer and skills the drift rules`

- Files: change `project-files/agents/principles-reviewer.md`; change `project-files/skills/audit/SKILL.md`; change `skills/plan/SKILL.md`; change `skills/execute/SKILL.md`; change `skills/execute/checkpoints.md`; change `skills/install/adopt.md`; change `skills/update/SKILL.md`; change `skills/execute/autopilot.md`; change `skills/execute/subagents.md`; change `skills/autopilot/SKILL.md`; change `docs/specification.md`; test `tests/unit/test_skills.py`; test `tests/unit/test_full_track.py`.
- Interfaces: consumes the brief sections of Tasks 6 to 8, `review.py parts` and `brief --part` of Task 7, and the `principle` scope of Task 9.
- Steps:
  1. Write `test_F16_the_kit_says_the_drift_rules`, asserting each phrase of the spec's F16 row in its file: the reviewer's shortcut rule (a finding unless an override allows it), rule violations needing no harm case, made-false statements, `--part`, and F14's fix-check rule; the audit's shortcut rule; plan's principles self-review item; execute section 5's and `checkpoints.md`'s one reviewer per part and `all parts recorded`; `adopt.md`'s auditor lens (claims, rows with no opt-out, restating rules), its `drift` baseline offer and no row ahead of code; `update/SKILL.md`'s run of `drift.py` and the baseline offer. Run `uv run pytest tests/unit/test_skills.py -k F16`. Expected: fails.
  2. Write the text by the spec's "The reviewer and the skills" and "Starters" bullets.
  3. Run `uv run pytest tests/unit`. Expected: all pass.
  4. Run `mise run check`. Expected: exit 0.
  5. Commit by the commit skill.

## Task 11: alpha runs its own drift check, and mental is checked

`chore(alpha): Run the drift check on alpha itself`

- Files: change `CONTRIBUTING.md`; change `README.md`; change `docs/alpha/principles.toml`; change `mise.toml`; change `.github/workflows/ci.yml`; change `CLAUDE.md`; change `.claude/alpha/hooks/review.py`; change `.claude/alpha/hooks/review_record.py`; change `.claude/agents/principles-reviewer.md`.
- Interfaces: consumes every earlier task.
- Steps:
  1. Run `python3 project-files/checks/drift.py` from the repo root. Expected: findings only for `project-files/hooks/*.py` (ruff PLC0415), `project-files/hooks/_common.py` (ruff UP036), `defaults/defaults.toml` and `tests/fixtures/**` (`dead-citation`); any other finding is fixed at its root, with a Ruling.
  2. Add the four Exceptions rows the spec's Docs section names to CONTRIBUTING.md, each with its reason. Run `python3 project-files/checks/drift.py`. Expected: exit 0.
  3. Run `bin/alpha update . --dry-run`, then `bin/alpha update .`. Expected: `drift` joins `docs/alpha/principles.toml`, `mise.toml` and CI, the reviewer, hooks and CLAUDE.md take the kit's new text, no conflict. Then `mise run check:drift`. Expected: exit 0.
  4. Say in README.md what the drift check, the review in parts and the principle rulings do, where it lists alpha's checks and review.
  5. Run `mise run check`. Expected: exit 0.
  6. Commit CONTRIBUTING.md and README.md (two commits) before step 3: `update` refuses uncommitted changes to a file it merges; then the update with `bin/alpha commit . --body "<why>" --trailer "<each attribution line>"`.
  7. Check mental read-only: `bin/alpha update /Users/vs/workspace/mental --dry-run`. Expected: the drift check, its mise task and CI step, the new hooks and reviewer listed, no file written (`git -C /Users/vs/workspace/mental status --porcelain` unchanged). Then run `python3 project-files/checks/drift.py` with `/Users/vs/workspace/mental` as the working directory and record what it reports, per rule, for the reply; it writes nothing there.

## Rework 1

The user's answers of 2026-12-15 keep every choice the build made but two: Q11 adds `drift` to CLAUDE.md's list of what `mise run ci` runs (final-review finding F-e1349b), and Q6 rewrites the branch so its history never holds the `.idea/` files the spec commit took. R2 rewrites the commits R1 makes, so it runs last.

## Task R1: CLAUDE.md names drift among the checks CI runs

`docs: Name drift among the checks CI runs`

- Files: change `CLAUDE.md`.
- Interfaces: none.
- Steps:
  1. Run `git grep -n "action pins, review dates"`. Expected: only `CLAUDE.md:7`, so the line is hand-written and no render source in `src/alpha/render/` changes with it.
  2. In `CLAUDE.md` line 7, write "drift" after "agent config" in the list of what `mise run ci` runs. No test: a one-word docs edit, which `mise run check:markdown` checks.
  3. Run `mise run check:markdown`. Expected: exit 0.
  4. Commit by the commit skill, the body naming the user's answer to Q11 and the finding F-e1349b it closes.

## Task R2: The branch's history holds no IDE files

`docs(spec): Spec the fix for docs and code drift`

- Files: none; the history only. The rewritten spec commit keeps 1ae0a5d's subject and message, and no new commit is made.
- Interfaces: consumes Task R1's commit, which the rewrite replays.
- Steps:
  1. In the worktree, with a clean tree, note `before=$(git rev-parse HEAD^{tree})` and `count=$(git rev-list --count main..HEAD)`.
  2. Build the spec commit without `.idea/`: in a temporary index under the run's scratch, `GIT_INDEX_FILE=<scratch>/index git read-tree 1ae0a5d`, then `GIT_INDEX_FILE=<scratch>/index git rm -r --cached -q .idea`, then `tree=$(GIT_INDEX_FILE=<scratch>/index git write-tree)`; then `fixed=$(git log -1 --format=%B 1ae0a5d | GIT_AUTHOR_NAME=… GIT_AUTHOR_EMAIL=… GIT_AUTHOR_DATE=… git commit-tree "$tree" -p 1ae0a5d^)`, the author fields from `git log -1 --format='%an%n%ae%n%aI' 1ae0a5d`.
  3. Replay the rest onto it, non-interactively: `git rebase --empty=drop --onto "$fixed" 1ae0a5d fix/docs-code-drift`. bd95375, which only removed `.idea/`, becomes empty and is dropped.
  4. Check: `git rev-parse HEAD^{tree}` equals `$before`; `git rev-list --count main..HEAD` is `$count - 1`; `git log --oneline main..HEAD -- .idea` prints nothing; `git show --stat HEAD~$((count - 2))` lists only the spec's `research.md` and `specification.md`. Expected: all four hold; on any other result, `git reset --hard ORIG_HEAD` restores the branch.
  5. Push nothing: the rewrite is local, and the branch has never been pushed. The main checkout's untracked `.idea/` stays as it is.
