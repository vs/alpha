# alpha 3.0, stage 2 (structural-merges): plan

Status: approved by the user on 2026-12-21, built with subagents, in a worktree
Spec: specification.md · Research: research.md · Built on: `overhaul/structural-merges` from `feat/alpha-overhaul`

Stage 2 builds F7 (structural-merges): near-copies become one. `project.json` splits by role into the answers, `installed.json` and `adoption.json` (C68 (answers-split)). Writing alpha's files becomes one sync whose cases differ only in render base and branch, which fixes the fresh clone (C48 (fresh-clone-update)). One table says who owns each file, and purge plans from it. One record describes a check. One store with one key form holds the remembered results. `execute` keeps one build loop with two parameters.

Task 1 comes first because every later hook edit would otherwise rewrite the adoption pin. Tasks 2 to 4 split the records, and the sync tasks 5 to 10 read `installed.json`. Tasks 11 to 13 build the owners table on the sync's shared render (Task 10). Tasks 14 and 15 merge the check descriptions, Task 16 the remembered-results store, and Tasks 17 and 18 the build loop's prompts.

## Global constraints

- **Stage gate.** Pins change only under C48 (fresh-clone-update), and under C70 (own-files-pin) in Task 1. Each commit that changes a file under `tests/fixtures/golden/` carries a `Change-list: C<n> (<name>)` trailer (F5), and is re-recorded with `ALPHA_GOLDEN=record uv run pytest tests/end-to-end/test_pins.py` (verified: stage 1's Tasks 7 to 12).
- **Complexity only falls** (Rule 26). `uv run ruff check --select C901,PLR0911,PLR0912,PLR0913,PLR0915 --statistics src project-files` reports 91 at 7c86cdd (verified: run 2026-12-21). No task raises the count or adds a finding to a function it touches, and Task 16 ends below 91.
- **No backward compatibility.** Nothing reads the 2.x shapes: the `installed` key in `project.json`, the step records in `project.json`, `stop-cache.json`. An old key is refused as unknown by the answers' existing check.
- **Plan first, then write** (Rule 4). Every refusal of a sync or a purge fires while planning, so a dry run shows it and nothing is written.
- **This repo stays on 2.14.1 until stage 4.**
  - The rendered files change only through `alpha update` with the installed 2.14.1 kit.
  - After Task 3, `bin/alpha status` run on this checkout says `interview`, because its 2.14.1 install record is still the `installed` key. Stage 4 upgrades it by hand. CI doesn't run alpha on itself.
- **Hooks import nothing of `alpha`.** Copied hooks import neither `alpha` nor a new third-party package, and run on python3 3.11 or later.
- **Size limit on skill bodies.** A skill body stays under agnix's 5000 tokens, about characters divided by 4 (verified: probe in the scratchpad, 2026-12-21). `skills/autopilot/SKILL.md` has about 2 tokens of room, so an edit there must shrink it.
- **Names.** A test of R<n> is named `test_R<n>_<words>`, and every id shown to the user carries its name.

## Review Focus

1. **A fresh clone of a project whose `CLAUDE.md` the user edited.** The user expects the edit kept: the update proposes the render and never writes the file. Test: Task 5, `test_R10_a_clone_keeps_an_edited_file`.
2. **A new project made in a folder inside another repository.** The user expects every file to be written as `new`, none `skipped` because of the outer repository's render. Test: Task 6, `test_R9_a_folder_inside_another_repo_has_no_render_base`.
3. **An adoption whose `chore/adopt-alpha` branch already exists, or whose HEAD is detached.** The user expects the dry run to refuse it and say what to do, with nothing written. Test: Task 7, `test_R3_a_dry_run_refuses_an_existing_adopt_branch`.
4. **A purge in a project with the user's own skill under `.claude/skills/mine/`.** The user expects their skill to stay and alpha's skills to go. Test: Task 12, `test_R18_purge_keeps_the_users_own_skill`.
5. **A changed test command after a remembered pass.** The user expects the merge gate to ask for the suite again. Test: Task 16, `test_R22_a_test_pass_is_void_after_the_test_command_changes`.

## Checkpoints

- After Task 4: the sync, purge and owners tasks read `installed.json`, `adoption.json` and `records.py`.
- After Task 10: Tasks 11 to 13 build on the shared render, the branch decided in the plan and the preexisting paths recorded once.
- After Task 14: Task 15 builds on the `Check` record. Task 16 is the first hook change since Task 4.

## Run needs

- **C70 (own-files-pin).** A new change-list row: `changed`, approved by the user. The adoption pin's `alpha apply --dry-run` entry keeps the outcome line of each of alpha's own files but not its diff body, as F4 (output-pins) already leaves alpha's own files out of the files pins. Hook edits in Tasks 3, 4 and 16 then change no pin.
  - Tasks: 1.
  - Cost: entry 02 of `tests/fixtures/golden/adoption/commands.txt` loses its own-file hunks, about 8000 lines.
  - Instead: license each hook edit under its own row (C68 (answers-split) for Tasks 3 and 4, and a new row for Task 16).
  - Answer: approved by the user on 2026-12-21: "Add C70 (Recommended)"
- **Rule 2 (one sync).** Change its last clause in `docs/specification.md` from "a component whose folder exists isn't new" to "a component whose folder holds its recipe's manifest, or whose recipe is adopted, isn't new".
  - Why: a root component's folder `.` always exists, so the literal rule would stop a new project's root component from being new, and its lockfile would lose its commit (R1 (new-project)).
  - Tasks: 5.
  - Cost: one clause.
  - Instead: none. The literal rule breaks R1 (new-project).
  - Answer: approved by the user on 2026-12-21: "Reword it (Recommended)"
- **Files by owner.** Add a row to the table in `docs/specification.md`: "`.claude/alpha/state/`, `.claude/alpha/notes/` | alpha's working data, per clone | never synced; ignored by git; purge deletes it".
  - Why: the code treats these paths as a fifth kind today: neither synced nor the user's, but deleted by purge. The table has no row for them.
  - Tasks: 11.
  - Cost: one row.
  - Instead: count them as alpha's records, which the table says are committed. They aren't.
  - Answer: approved by the user on 2026-12-21: "Add the row (Recommended)"

## Spec changes this plan makes (approved by the user on 2026-12-21)

- **R10 (fresh-clone).** Its Test cell changes from `planned: stage 2` to `integration/test_update.py` (Task 5).
- **Rule 2.** Its last clause changes as in Run needs (Task 5).
- **Files by owner.** It gains the working-data row in Run needs (Task 11).
- **Change list.** It gains C70 (own-files-pin) (Task 1).

## Spec changes the build made (approved by the user on 2026-12-21)

- **F4 (output-pins).** An apply dry run's diff bodies of alpha's own files are left out (Task 1, Q11 (f4-own-diffs)).
- **Folder states.** `interview` counts a saved survey (Task 4, Q12 (interview-survey)); `empty` allows alpha's working data (Task 11, Q17 (empty-row-wording)).
- **R9 (render-base).** Its acceptance names a folder inside another repository and a project reached by another path (Task 6, Q13 (nested-no-base)).
- **Rule 3 (owners).** It names its one exception, the merges into a `.claude/settings.json` and `.gitignore` the repo had, and that an update skips a preexisting file the user deleted (Task 11, Q15 (settings-merge-kept), Q16 (preexisting-proposed)).

## Left for later stages

- **Stage 3 (behavior rows).** The hooks still keep their own check-step lists and their own secret and migration checks. To read when each check runs from the records, `runs` has to be rendered into the principles file, which changes every scenario's files pin, so it needs its own changed row.
- **Stage 5 (subtraction).** The osv `ignoreUntil` rename, C29 (osv-rename-once).

## Task 1: Pin alpha's own files by outcome

`test(alpha): Pin alpha's own files by their outcome`

- Files: change `tests/end-to-end/test_pins.py`; change `docs/alpha/features/2026-12-17-alpha-overhaul/change-list.md`; test `tests/fixtures/golden/adoption/commands.txt`.
- Interfaces: produces `without_own_diffs(text: str) -> str` in `tests/end-to-end/test_pins.py`.
- Steps:
  1. Write `test_F4_a_dry_run_pins_alphas_own_files_by_outcome`. Input: a dry-run text with outcome lines for `.claude/alpha/hooks/x.py` and `CLAUDE.md`, and a `--- a/` / `+++ b/` / `@@` block for each. `without_own_diffs` keeps both outcome lines and the `CLAUDE.md` block, and drops the `x.py` block up to the next `--- a/`. A path under `ALPHAS_OWN` counts as alpha's own. Run `uv run pytest tests/end-to-end/test_pins.py -k own_files`. Expected: fails, `without_own_diffs` is not defined.
  2. Write `without_own_diffs` and apply it to entry 02 in `test_F4_adoption_commands_match_their_pin`.
  3. Add the row `C70 (own-files-pin)` (changed, F4 (output-pins), date of the user's approval) after C69 in `change-list.md`, worded as in Run needs.
  4. Run `ALPHA_GOLDEN=record uv run pytest tests/end-to-end/test_pins.py`, then `git diff -U0 tests/fixtures/golden/adoption/commands.txt | grep '^+' | grep -v '^+++'`. Expected: no output, since the pin only lost lines.
  5. Run `uv run pytest tests/end-to-end/test_pins.py tests/integration/test_golden_license.py`. Expected: all pass.
  6. Commit by the commit skill with the trailer `Change-list: C70 (own-files-pin)`.

## Task 2: Rename the records module

`refactor(alpha): Rename project_json to records`

- Files: create `src/alpha/records.py` (by `git mv` from `src/alpha/project_json.py`); change `src/alpha/answers.py`, `src/alpha/adopt.py`, `src/alpha/apply.py`, `src/alpha/status.py`, `src/alpha/gitops.py`, `src/alpha/generate.py`, `src/alpha/hooks_wiring.py`, `src/alpha/purge.py`, `src/alpha/recipe_cli.py`, `src/alpha/cli.py`; test `tests/helpers.py`.
- Interfaces: produces `alpha.records` with `PROJECT_JSON`, `read_record(target: Path, rel: str) -> dict[str, Any] | None` (replacing `read_project_json`) and `write_json(path: Path, data: Mapping[str, Any]) -> None` (moved from `answers.py` with `_mode_for`).
- Steps:
  1. No new test: a move and a rename with no behavior change; the reason goes in the commit body. Keep the error text "can't be read as the interview answers": four tests match it.
  2. Run `uv run pytest`. Expected: all pass. Run `uv run pyright`. Expected: 0 errors.
  3. Commit by the commit skill.

## Task 3: Keep the install record in installed.json

`refactor(alpha): Keep the install record in installed.json`

- Files: change `src/alpha/records.py`, `src/alpha/apply.py`, `src/alpha/status.py`, `src/alpha/adopt.py`, `src/alpha/hooks_wiring.py`, `src/alpha/purge.py`, `src/alpha/answers.py`, `src/alpha/gitops.py`, `project-files/hooks/review.py`, `skills/do/SKILL.md`, `CLAUDE.md`, `docs/specification.md`; test `tests/helpers.py`, `tests/integration/test_status.py`, `tests/integration/test_adopt.py`, `tests/integration/test_generate.py`, `tests/unit/test_answers.py`, `tests/integration/hooks/test_review.py`, `tests/integration/test_update.py`.
- Interfaces:
  - Consumes Task 2's `read_record` and `write_json`.
  - Produces in `src/alpha/records.py`:
    - `INSTALLED_JSON = ".claude/alpha/installed.json"`
    - `@dataclass(frozen=True) class Installed: kit_version: str; on: date; components: tuple[str, ...]; preexisting: tuple[str, ...]`
    - `read_installed(target: Path) -> Installed | None`
    - `write_installed(target: Path, record: Installed) -> None`
  - `apply.Plan.answers` becomes `Plan.installed: Installed`. `parse_answers` loses its `generated` parameter and reads whether `installed.json` exists.
- Steps:
  1. Write the tests below. Run `uv run pytest -k "installed_json"`. Expected: they fail, since `project.json` still holds `installed`.
     - `test_R2_installed_json_marks_a_project_installed` in `tests/integration/test_status.py`. A generated repo has `installed.json` and no `installed` key in `project.json`, and its status is `installed`. With `installed.json` deleted, the status is `interview`.
     - `test_R3_apply_records_the_install_in_installed_json` in `tests/integration/test_adopt.py`, replacing the `installed.mode` assertion. The keys are exactly `kit_version`, `on`, `components` and `preexisting`; `components` is a list of names.
     - `test_R11_the_install_commits_installed_json` in `tests/integration/test_generate.py`. `installed.json` is in the commit `chore: Add Claude Code settings and guardrails`.
     - `test_R23_installed_json_needs_no_review` in `tests/integration/hooks/test_review.py`. After a commit that only bumps `kit_version`, `files_to_review` returns `[]`.
  2. Build the change:
     - `apply.plan` writes `installed.json` through `write_installed`, and stops writing `project.json`. The dead `mode` field and the component dates go.
     - Every site that keys on `"installed" in top` reads `read_installed(target) is not None` instead: `status.py`, `adopt.py`, `hooks_wiring.py`, `purge.py`, `answers.py`.
     - `status`'s read of the update branch shows `INSTALLED_JSON`.
     - `gitops` commits `INSTALLED_JSON` with alpha's files.
     - `review.py` leaves `installed.json` out of review and drops its `installed` filter.
     - `answers.py` drops `installed` from its allowed top-level keys.
     - Point the docs at the new file: `skills/do/SKILL.md`, the hand-written lines of `CLAUDE.md`, and Rule 17's text in `docs/specification.md`.
  3. Change the helpers that build `installed` by hand to write `installed.json` (`tests/helpers.py`, `set_kit_version` in `tests/integration/test_status.py`). Delete `tests/unit/test_answers.py`'s cases that only tested the `installed` key.
  4. Run `uv run pytest` and `uv run pytest tests/end-to-end/test_pins.py`. Expected: all pass, and no pin changes.
  5. Commit by the commit skill.

## Task 4: Keep the compliance plan in adoption.json

`refactor(alpha): Keep the compliance plan in adoption.json`

- Files: change `src/alpha/records.py`, `src/alpha/answers.py`, `src/alpha/adopt.py`, `src/alpha/apply.py`, `src/alpha/status.py`, `src/alpha/hooks_wiring.py`, `src/alpha/purge.py`, `src/alpha/cli.py`, `src/alpha/gitops.py`, `project-files/hooks/review.py`, `skills/install/SKILL.md`, `skills/install/adopt.md`, `skills/update/SKILL.md`, `CLAUDE.md`; test `tests/helpers.py`, `tests/integration/test_status.py`, `tests/integration/test_adopt.py`, `tests/integration/test_adopt_steps.py`, `tests/integration/hooks/test_review.py`, `tests/unit/test_answers.py`.
- Interfaces:
  - Consumes Task 3's `read_installed`.
  - Produces in `src/alpha/records.py`: `ADOPTION_JSON = ".claude/alpha/adoption.json"` and `chained(target: Path) -> bool`, which merges the three reads of chain mode in `status.py`, `hooks_wiring.py` and `purge.py`.
  - Produces in `src/alpha/answers.py`: `save_adoption(target: Path, data: Mapping[str, Any]) -> Path`.
  - `adoption.json` holds `survey` and `steps`. `git_hooks` and `baselines` are answers and stay in `project.json`'s `adoption` table.
- Steps:
  1. Write the tests below. Run `uv run pytest -k "adoption_json or saved_survey"`. Expected: they fail.
     - `test_R2_a_saved_survey_is_an_interview` in `tests/integration/test_status.py`. A repo holding only `adoption.json` after `alpha adopt survey --save` reports `interview`.
     - `test_R3_survey_and_gaps_save_to_adoption_json` in `tests/integration/test_adopt.py`. `survey` and `steps` are in `adoption.json`, and `project.json`'s `adoption` holds neither.
     - `test_R4_answers_write_keeps_step_records_in_adoption_json` in `tests/integration/test_adopt_steps.py`. An `answers write` that sets a step's `status` to `done` is refused, and `adoption.json` is byte-identical.
     - `test_R23_a_steps_status_needs_no_review` in `tests/integration/hooks/test_review.py`. A commit that only changes a step's `status` gives `files_to_review` `[]`, while a change to a step's `reason` is reviewed.
  2. Build the change:
     - `write_answers` sends `adoption.survey` and `adoption.steps` to `save_adoption`, after the step-records guard.
     - `adopt survey --save`, `adopt gaps --save` and `adopt start`, `adopt done` and `adopt drop` write through `save_adoption`.
     - `parse_answers` reads the steps from `adoption.json`.
     - `status` counts `project.json` or `adoption.json` as an interview.
     - `adopt._uncommitted` and `_MUST_TRACK` cover `adoption.json`.
     - `gitops` commits `ADOPTION_JSON`.
     - `review.py` applies its step-status filter to `adoption.json`.
     - Point `skills/install/SKILL.md`, `skills/install/adopt.md`, `skills/update/SKILL.md` and the hand-written lines of `CLAUDE.md` at the new file.
  3. Change `adoption_answers` in `tests/helpers.py` and `installed_with` in `tests/integration/test_status.py` to write both files.
  4. Run `uv run pytest` and `uv run pytest tests/end-to-end/test_pins.py`. Expected: all pass, and no pin changes.
  5. Commit by the commit skill.

## Task 5: Keep built components out of new ones

`fix(alpha): Keep built components out of new ones`

- Files: change `src/alpha/apply.py`, `src/alpha/adopt.py`, `docs/specification.md`; test `tests/integration/test_update.py`, `tests/fixtures/golden/python-ml-single/commands.txt`, `tests/fixtures/golden/rust-cli/commands.txt`, `tests/fixtures/golden/web-ts-plus-python-api/commands.txt`.
- Interfaces: produces `apply._unbuilt(target: Path, a: Answers) -> set[str]`, moved from `adopt.new_components`. It returns the components on a kit or drafted recipe whose folder holds none of the recipe's manifests.
- Steps:
  1. Write the tests below in `tests/integration/test_update.py`. Run `uv run pytest tests/integration/test_update.py -k R10`. Expected: the first two fail; today a clone names every component new.
     - `test_R10_fresh_clone_update_changes_nothing`. `git clone` a `generated_repo`; `plan(clone).changes == ()` and `plan(clone).new_components == ()`. `run_cli("update", clone, "--dry-run").stdout == "alpha update: nothing to change\n"`.
     - `test_R10_a_clone_names_only_the_component_it_adds`. In the clone, add a `worker` component (kit stack `python`, path `worker`, no folder yet) to `project.json`. Then `plan(clone).new_components == ("worker",)`.
     - `test_R10_a_clone_keeps_an_edited_file`. Commit a hand edit to `CLAUDE.md` in the project, then clone it. In the clone, `CLAUDE.md`'s change is a proposal (kind `conflict`), and after `alpha update` the file is byte-identical.
  2. In `apply.plan`, a component is new when it isn't in the render base's components and, with no render base, it is in `_unbuilt`. Delete `adopt.new_components` and its adopt-only branch.
  3. Change Rule 2's last clause and R10's Test cell in `docs/specification.md` as Spec changes says.
  4. Run `ALPHA_GOLDEN=record uv run pytest tests/end-to-end/test_pins.py`, then `git diff --stat tests/fixtures/golden`. Expected: only the three scenario `commands.txt` files change. Their entry 06 reads `alpha update: nothing to change`.
  5. Run `uv run pytest`. Expected: all pass.
  6. Commit by the commit skill with the trailer `Change-list: C48 (fresh-clone-update)`.

## Task 6: Find the render base in every sync

`refactor(alpha): Find the render base in every sync`

- Files: change `src/alpha/rendered.py`, `src/alpha/apply.py`; test `tests/integration/test_update.py`.
- Interfaces: `rendered.find_base(target: Path) -> Base | None` returns `None` when `git rev-parse --show-toplevel` isn't `target` resolved. `apply.plan` calls it in every sync.
- Steps:
  1. Write `test_R9_a_folder_inside_another_repo_has_no_render_base`. Make `outer = generated_repo(...)` and `inner = outer / "inner"`, and give `inner` the answers with `place_answers(inner, "rust-cli")`. Then `find_base(inner) is None`, and every change in `plan(inner)` has kind `new`. Run `uv run pytest tests/integration/test_update.py -k R9_a_folder`. Expected: fails, since `find_base(inner)` returns the outer repository's render.
  2. Add the toplevel guard. Call `find_base` in every sync, with the mode fork at the base lookup removed.
  3. Run `uv run pytest tests/integration tests/end-to-end/test_pins.py`. Expected: all pass, and no pin changes.
  4. Commit by the commit skill.

## Task 7: Decide the adoption branch in the plan

`refactor(alpha): Decide the adoption branch in the plan`

- Files: change `src/alpha/adopt.py`, `src/alpha/apply.py`; test `tests/integration/test_adopt.py`.
- Interfaces:
  - Produces `adopt.branch_for(target: Path) -> tuple[str, bool]`: the branch, and whether to create it. It raises `GenerateError` with today's refusal texts.
  - Produces the field `apply.Plan.branch: tuple[str, bool] | None` (the branch and whether to create it), and `adopt.switch_to(target, branch, create) -> str`, which `apply.write` calls; `switch_branch` goes.
- Steps:
  1. Write the tests below. Run `uv run pytest tests/integration/test_adopt.py -k dry_run_refuses`. Expected: both fail, since the refusals fire only in `write`.
     - `test_R3_a_dry_run_refuses_an_existing_adopt_branch`. `run_cli("apply", repo, "--dry-run")` exits 1, and its stderr holds "already exists. Switch to it".
     - `test_R3_a_dry_run_refuses_a_detached_head`. Same command and exit code; stderr holds "HEAD is detached".
  2. Call `branch_for` in `plan`; `write` switches branches before its first file. Point the two existing refusal tests in `tests/integration/test_adopt.py` at `plan`. "On branch …" stays `write`'s first note.
  3. Run `uv run pytest tests/integration tests/end-to-end/test_pins.py`. Expected: all pass, and no pin changes.
  4. Commit by the commit skill.

## Task 8: Record the preexisting paths once

`refactor(alpha): Record preexisting paths on the first sync`

- Files: change `src/alpha/apply.py`; test `tests/integration/test_adopt.py`.
- Interfaces:
  - Consumes Task 3's `Installed.preexisting`.
  - Produces `apply._preexisting(target: Path, installed: Installed | None, texts: Mapping[str, str]) -> tuple[str, ...]`. It returns the recorded list when there is an install record, and otherwise the rendered paths the folder already holds.
- Steps:
  1. Write `test_R3_preexisting_paths_are_recorded_once`. After an adoption is written and committed, `plan(repo).installed.preexisting` equals the adoption's list, and holds no path under `.claude/alpha/hooks/`. Run `uv run pytest tests/integration/test_adopt.py -k preexisting`. Expected: passes, since it pins what the move must keep; the task's `complete` line says so.
  2. Compute the list in `_preexisting` for every sync, with the adopt-only branch removed. Key it on the install record, never on a missing key.
  3. Run `uv run pytest tests/integration tests/end-to-end/test_pins.py`. Expected: all pass.
  4. Commit by the commit skill.

## Task 9: Refuse uncommitted files once per sync

`refactor(alpha): Check uncommitted files once per sync`

- Files: change `src/alpha/apply.py`; test `tests/integration/test_update.py`, `tests/integration/test_adopt.py`.
- Interfaces: produces `apply._refuse_uncommitted(target: Path, touched: Collection[str], a: Answers, new: Collection[str]) -> None`. It replaces the two checks in `plan` (the files alpha changes, and a new component's folder), and runs whenever the folder is a repository.
- Steps:
  1. No new test: the adoption's clean-tree check already refuses what the merged check would, so the change is a merge with no new behavior; the reason goes in the commit body. `test_new_component_folder_with_uncommitted_files_is_refused` and `test_uncommitted_change_in_a_file_alpha_changes_is_refused` guard it. Run `uv run pytest tests/integration/test_update.py tests/integration/test_adopt.py -k uncommitted`. Expected: all pass.
  2. Write `_refuse_uncommitted` and call it once in `plan`.
  3. Run `uv run pytest tests/integration tests/end-to-end/test_pins.py`. Expected: all pass.
  4. Commit by the commit skill.

## Task 10: Share the full render with purge

`refactor(alpha): Share the full render with purge`

- Files: change `src/alpha/apply.py`, `src/alpha/purge.py`; test `tests/integration/test_purge.py`.
- Interfaces: produces `apply.full_render(after: Rendered, copies: Mapping[str, Path]) -> tuple[Rendered, frozenset[str]]`, which adds the kit's copies to a render each caller makes and returns it with the executable paths; purge renders without lock versions, log dates or the install year. `apply.plan` and `purge.plan` both call it.
- Steps:
  1. No new behavior. The existing `test_R18_*` tests in `tests/integration/test_purge.py` guard the paths purge finds. Run them first. Expected: all pass.
  2. Extract `full_render` from `apply.plan`, and replace purge's own render and `copied_files` call with it.
  3. Run `uv run pytest tests/integration tests/unit tests/end-to-end/test_pins.py`, then the complexity command from Global constraints. Expected: all pass, and `apply.plan` has no C901 or PLR0912 finding.
  4. Commit by the commit skill.

## Task 11: Say which files are alpha's in one table

`refactor(alpha): Say which files are alpha's in one table`

- Files: create `src/alpha/owners.py`; create `tests/unit/test_owners.py`; change `src/alpha/apply.py`, `src/alpha/status.py`, `src/alpha/adopt.py`, `src/alpha/merge.py`, `docs/specification.md`; test `tests/end-to-end/test_pins.py`, `tests/integration/test_status.py`.
- Interfaces: produces `alpha.owners` (standard library only):
  - `Owner = Literal["alpha", "shared", "record", "working", "user"]`
  - `Sync = Literal["replace", "merge", "settings", "lines", "write", "never"]`
  - `PurgeAs = Literal["delete", "markdown", "toml-arrays", "mise", "lines", "workflow", "settings", "keep"]`
  - `@dataclass(frozen=True) class Row: pattern: str; owner: Owner; sync: Sync; purge: PurgeAs`, where a pattern ending `/` is a folder.
  - `ROWS: tuple[Row, ...]`
  - `row_of(path: str, alphas: Collection[str], preexisting: Collection[str]) -> Row`. Precedence: a preexisting path is the user's; a path in `alphas` is alpha's; otherwise the longest matching pattern; otherwise a shared file that merges.
  - It replaces `apply.OWNED_DIRS`, `RETIRED`, `_owned_on_disk` and `_NEW_FOLDER_FILES`, plus the path tests in `apply._change`, which then takes a `Row` in place of `owned`. It also replaces `status._IGNORED`, `status.ALPHA_HOOKS` (kept as the hook-entry rule the table's settings row names), `adopt._uncommitted`'s path list and `test_pins.ALPHAS_OWN`.
- Steps:
  1. Write the tests below in `tests/unit/test_owners.py`. Run `uv run pytest tests/unit/test_owners.py`. Expected: fails, `alpha.owners` doesn't exist.
     - `test_R8_alphas_hooks_are_replaced`: `row_of(".claude/alpha/hooks/x.py", …)` is `alpha` with `replace`.
     - `test_R8_the_most_specific_row_wins`:
       - `.claude/alpha/project.json` is a `record`;
       - `.claude/settings.json` syncs as `settings`;
       - `.gitignore` syncs as `lines`;
       - `.claude/alpha/state/x` is `working` and `never`.
     - `test_R3_a_path_the_repo_had_is_the_users`: `CLAUDE.md` in `preexisting` is `user`.
     - `test_R17_the_guard_protects_alphas_rows`: for every row under `.claude/alpha/` except the `working` ones, `_common.protected_glob(row.pattern + "x", {})` is not `None`. The hooks are on pytest's path.
  2. Write `test_R2_an_empty_folder_holds_only_working_files` in `tests/integration/test_status.py`. A folder holding only `.claude/.DS_Store` and `.claude/alpha/state/x` has status `empty`, and `apply`'s new-folder check accepts it. Run it. Expected: fails, since `status` and `apply` disagree today.
  3. Write `owners.py` and migrate every caller named in Interfaces. Add the working-data row to the Files by owner table in `docs/specification.md`.
  4. Run `uv run pytest` and `uv run pytest tests/end-to-end/test_pins.py`. Expected: all pass, and no pin changes.
  5. Commit by the commit skill.

## Task 12: Plan purge from the owners table

`refactor(alpha): Plan purge from the file owners table`

- Files: change `src/alpha/purge.py`; test `tests/integration/test_purge.py`.
- Interfaces:
  - Consumes Task 11's `ROWS` and `row_of`, and Task 10's `full_render`.
  - `purge.plan` deletes each tracked path whose row has purge `delete` and which isn't preexisting. It cleans each remaining path by the cleaner its row names.
  - `REMOVED_DIRS`, `MARKDOWN`, `TOOL_CONFIGS`, `MISE`, `GITIGNORE` and `WORKFLOWS` go. The line patterns in `Removed` stay.
- Steps:
  1. Write the tests below. Run `uv run pytest tests/integration/test_purge.py -k "table or own_skill"`. Expected: both pass, since they pin what the rewrite must keep; the task's `complete` line says so.
     - `test_R18_purge_deletes_what_the_table_deletes`: `plan(...).deletions` equals the tracked paths whose row has purge `delete` and which aren't preexisting.
     - `test_R18_purge_keeps_the_users_own_skill`: a committed `.claude/skills/mine/SKILL.md` survives the purge.
  2. Rewrite `purge.plan` on the table.
  3. Run `uv run pytest tests/integration/test_purge.py tests/unit/test_purge_removers.py tests/end-to-end/test_pins.py`, then the complexity command. Expected: all pass, and `purge.plan` has no PLR0912 or PLR0915 finding.
  4. Commit by the commit skill.

## Task 13: Delete the skills and agents the kit retires

`fix(alpha): Delete the skills and agents the kit retires`

- Files: change `src/alpha/owners.py`, `src/alpha/apply.py`; test `tests/integration/test_update.py`.
- Interfaces:
  - Consumes Task 11's `row_of`.
  - `alphas` holds the copied files, plus the render base's paths of the shape the kit copies (`.claude/skills/<n>/SKILL.md`, `.claude/agents/<n>.md`). The special row for the `debt` skill goes.
- Steps:
  1. Write `test_R8_a_skill_the_kit_retires_is_deleted`. Install with `copied_files` patched to add `.claude/skills/old/SKILL.md`, commit, then plan without it. The file's kind is `deleted`, and a committed `.claude/skills/mine/SKILL.md` gets no change. Run `uv run pytest tests/integration/test_update.py -k retires`. Expected: fails with kind `stale`.
  2. Build it.
  3. Run `uv run pytest tests/integration tests/end-to-end/test_pins.py`. Expected: all pass.
  4. Commit by the commit skill.

## Task 14: Describe each repository check once

`refactor(alpha): Describe each repository check once`

- Files: change `src/alpha/repo_checks.py`, `src/alpha/baseline.py`, `src/alpha/principles.py`, `src/alpha/answers.py`, `src/alpha/render/docs.py`, `src/alpha/render/tooling.py`, `src/alpha/render/ci.py`, `src/alpha/purge.py`; test `tests/unit/test_baselines_render.py`, `tests/integration/test_repo_checks.py`, `tests/integration/test_defaults.py`.
- Interfaces: produces in `src/alpha/repo_checks.py`:
  - `Runs = Literal["stop", "pr", "schedule"]`
  - `@dataclass(frozen=True) class Check`, with these fields:
    - `id: str`
    - `scope: Literal["component", "repository"]`
    - `command: str`, already through the ratchet when the check is baselined
    - `folder: str`
    - `runs: frozenset[Runs]`
    - `reader: Baseline | None`
    - `unbaselined: str = ""`
    - `globs: tuple[str, ...] = ()`
    - `tool: str | None = None`
    - `description: str = ""`
  - `CATALOG`: the static fields per repository check id.
  - `repo_checks(...)` returns `list[Check]`.
  - These go: `RepoCheck`, `_through_ratchet`, `CONSISTENCY_BASELINE`'s special case in `principles.py`, and `baseline.REPO_BASELINED` and `REPO_NOT_BASELINED`.
- Steps:
  1. Write the tests below. Run `uv run pytest tests/unit/test_baselines_render.py tests/integration/test_repo_checks.py -k "reader or says_when"`. Expected: fails, `Check` doesn't exist.
     - `test_R3_only_a_check_with_a_reader_is_baselinable`: parametrized over every catalogue id with all conditions on. Building with `adoption.baselines=[id]` succeeds if and only if `reader is not None`; otherwise it raises `AnswersError` at `adoption.baselines[0]` with the record's `unbaselined` text.
     - `test_R33_every_check_record_says_when_it_runs`:
       - every record's `runs` is non-empty;
       - the ids that run at stop are exactly `actions`, `typos`, `markdown`, `links`, `agent-config` and `consistency`;
       - `principles_entries` returns the same keys and values as today.
  2. Build the record and migrate every reader named in Files. CONTRIBUTING's "when" column comes from `runs`.
  3. Run `uv run pytest` and `uv run pytest tests/end-to-end/test_pins.py`. Expected: all pass, and no pin changes: the renders are byte-identical.
  4. Commit by the commit skill.

## Task 15: Describe each component check once

`refactor(alpha): Describe each component check once`

- Files: change `src/alpha/recipes.py`, `src/alpha/baseline.py`, `src/alpha/adopt.py`, `src/alpha/principles.py`, `src/alpha/render/ci.py`, `src/alpha/render/tooling.py`, `src/alpha/render/docs.py`, `src/alpha/generate.py`, `src/alpha/recipe_cli.py`; test `tests/unit/test_recipes.py`.
- Interfaces:
  - Consumes Task 14's `Check`.
  - Produces `recipes.component_checks(comp: Mapping[str, Any], recipe: Recipe) -> list[Check]`, replacing `check_commands`. It yields `setup` as a step with `reader=None`, since CI and bootstrap run it.
  - These go: `CHECK_STEPS`, `OPTIONAL_STEPS`, `baseline.BASELINE_STEPS` and `NOT_BASELINED`, and `adopt._CHECK_STEPS`. The ratchet is applied once, in the record.
- Steps:
  1. Write the tests below in `tests/unit/test_recipes.py`. Run `uv run pytest tests/unit/test_recipes.py -k "ci_order or recipes_reader"`. Expected: fails.
     - `test_R33_component_checks_keep_the_ci_order`: the ids are `setup`, `format_check`, `lint`, `typecheck`, `structure`, `test` in that order, and `structure` is left out when its command is empty.
     - `test_R3_a_component_check_carries_its_recipes_reader`: the python `lint` reader's pattern equals `recipes/python.toml`'s `[baseline.lint]` pattern; `setup` and `format_check` have `reader is None` and today's reasons.
  2. Build it.
  3. Run `uv run pytest` and `uv run pytest tests/end-to-end/test_pins.py`. Expected: all pass, and no pin changes.
  4. Commit by the commit skill.

## Task 16: Judge every remembered result one way

`refactor(hooks): Judge every remembered result one way`

- Files: change `project-files/hooks/stop_checks.py`; test `tests/integration/hooks/test_stop_checks.py`, `tests/integration/hooks/test_baselined_hooks.py`, `tests/integration/hooks/test_guard_bash.py`.
- Interfaces: produces in `project-files/hooks/stop_checks.py`:
  - `RESULTS = "results.json"` under `.claude/alpha/state/`
  - `judged(root: Path, principles: dict[str, Any], files: str | None, command: str | dict[str, str]) -> str | None`: the sha256 of the files and the command, with the baselines hash when there are baselines.
  - `remembered(root: Path, slot: str, judged: str | None) -> list[str] | None`
  - `remember(root: Path, principles: dict[str, Any], results: dict[str, dict[str, Any]]) -> None`
  - A record is `{"<slot>": {"judged": "<sha256 hex>", "problems": [...]}}`.
  - These go: `CACHE`, `cached_entry`, `cached_problems`, `store_results`, and the key building in `steps_key` and `repo_check_problems`.
- Steps:
  1. Write the tests below. Run `uv run pytest tests/integration/hooks -k "remembered or void or old_stop_cache or hash_not"`. Expected: they fail, except the void tests, which already hold for components.
     - `test_R20_a_remembered_result_is_void_after_its_files_or_command_change`, parametrized over a component check and a repository check. A marker counts 1 on the first run, 1 again with nothing changed, 2 after a file it reads changes, and 3 after its command changes.
     - `test_R22_a_test_pass_is_void_after_the_test_command_changes`. After `stop_checks.py tests` passes, the component's test command changes, `untested_problem` names the component, and a push is refused.
     - `test_R20_an_old_stop_cache_is_not_read`. A `stop-cache.json` seeded with a pass under the old key is ignored: the step runs.
     - `test_R20_a_result_is_kept_as_a_hash_not_its_command`. Every `judged` value matches `^[0-9a-f]{64}$`, and no command text appears in `results.json`.
  2. Build it. Delete `test_a_component_failure_cached_by_an_older_kit_reruns`, which tests an older kit. Point the tests' `stop-cache.json` paths at `results.json`.
  3. Run these and compare:
     - `uv run pytest`: all pass.
     - `uv run pytest tests/end-to-end/test_pins.py`: no pin changes; C70 (own-files-pin) leaves out the hook's text.
     - The complexity command from Global constraints: the total is below 91.
  4. Commit by the commit skill.

## Task 17: Build every execute mode in one loop

`refactor(alpha): Build every execute mode in one loop`

- Files: change `skills/execute/SKILL.md`, `skills/execute/subagents.md`, `skills/execute/checkpoints.md` (moved by `git mv` to `skills/execute/reviews.md`), `skills/execute/autopilot.md`, `skills/execute/run-needs.md`, `skills/autopilot/SKILL.md`, `agents/task-reviewer.md`; test `tests/unit/test_skills.py`, `tests/unit/test_full_track.py`.
- Interfaces:
  - `skills/execute/SKILL.md` states the two parameters once: who builds a task (the controller itself, or a fresh implementer) and whether the user may be asked now (yes, or queued to the end). Native is (itself, now), Subagents (implementer, now) and Autopilot (implementer, queued).
  - Each step names only the branch of its one parameter.
  - `reviews.md` holds one principles-review procedure for checkpoints and the final review: one reviewer per part, and a fresh one again for each part still waiting, at most three times.
- Steps:
  1. Change `tests/unit/test_skills.py`'s list of execute parts to every `skills/execute/*.md`, so the CLI-call and avoided-word checks read all of them. Move F16's per-part phrase checks to `reviews.md` alone. Run `uv run pytest tests/unit/test_skills.py`. Expected: fails on `run-needs.md`'s "Write tool" wording and on the missing `reviews.md`.
  2. Rewrite the prompts:
     - Remove the three "everything in SKILL.md still holds unless" lines.
     - Define the question kinds once, with all four, as the spec's Ledger lines table has them.
     - Give the new component's principles question one home, `run-needs.md`.
     - Make a task still failing after five fix rounds `blocked`, with the tasks that consume it, as the spec's Build states and stops say, in place of "rule and go on".
     - Move the check for weakened tests to `agents/task-reviewer.md`'s duties, so every mode has it.
     - Make `skills/autopilot/SKILL.md`'s brief and finish point at execute's loop and section 6, so it shrinks.
  3. Run these and compare:
     - `uv run pytest tests/unit/test_skills.py tests/unit/test_full_track.py tests/unit/test_do_skill.py`: all pass.
     - `mise run check:agent-config`: no AS-021 finding (verified: researcher's probe 2026-12-21).
     - `mise exec -- rumdl check skills/execute skills/autopilot`: no findings.
     - `wc -w skills/execute/*.md`: below 8779 in total.
  4. Commit by the commit skill.

## Task 18: Give each copied build rule one home

`refactor(alpha): Give each copied build rule one home`

- Files: change `agents/task-reviewer.md`, `agents/implementer.md`, `skills/execute/subagents.md`, `skills/do/SKILL.md`; test `tests/unit/test_full_track.py`.
- Interfaces: each rule gets one home.
  - The check-tree procedure lives in `skills/do/SKILL.md`; `agents/task-reviewer.md` points to it.
  - "Wait for each report" lives in `skills/execute/subagents.md`.
  - The implementer's report form lives in `agents/implementer.md`.
  - `project-files/hooks/_common.py`'s `run_rules` stays as it is.
- Steps:
  1. Write `test_R43_agent_prompts_call_real_commands` in `tests/unit/test_full_track.py`: every `alpha <command>` in `agents/*.md` is a real CLI command, read the way `tests/unit/test_skills.py` reads skills. Run it. Expected: fails on `agents/task-reviewer.md`'s bare `alpha status --build`.
  2. Remove the copies, leave a pointer in each place, and give the reviewer's command its full path form.
  3. Run `uv run pytest tests/unit` and `mise run check:agent-config`. Expected: all pass, and no AS-021 finding.
  4. Commit by the commit skill.
