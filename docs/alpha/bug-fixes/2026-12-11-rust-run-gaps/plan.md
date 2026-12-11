# Rust run gaps: plan

Status: approved by the user on 2026-12-11, built by autopilot, in a worktree
Spec: specification.md · Research: research.md

Fix the ten gaps the Rust autopilot run hit (F1-F14), each in its own `fix` or `feat` commit with its test. Tasks 1-3 change the full-track skills and `alpha plan check`; Tasks 4-6 the Rust recipe and the rendered `mise.toml`; Tasks 7-8 how `alpha commit` and `alpha update` handle an update. Task 2 relies on Task 1's subject check, Task 6 reuses the render input Task 5 adds, and Task 8's skill text uses Task 7's `--body`; the rest stand alone.

## Global constraints

- A commit description (after `type(scope): `) is at most 50 characters, imperative, capitalized, no trailing period; body lines wrap at 72.
- Tests that cover an acceptance check carry its requirement ID in their name (`test_R11_4_…`), as the spec's Test column names them.
- Each `skills/*/SKILL.md` stays at most 150 lines (`tests/unit/test_skills.py:361-363`); `project-files/agents/principles-reviewer.md` at most 100 (`tests/unit/test_project_skills.py:56-76`).
- A change to `skills/*/SKILL.md`, `src/alpha/cli.py` or `bin/alpha` updates `docs/specification.md` in the same commit (`CONTRIBUTING.md:85-89`).
- No new dependency: `tomllib`, `subprocess` and `tempfile` are the standard library.
- Edit `project-files/`, never the generated copies under `.claude/` (`generated-from-source`).

## Review Focus

1. A kit sync that adds no component but changes a workspace's root files: one commit, subject `chore: Update alpha's files`, the root files labelled `rust workspace`, a clean tree. Test: Task 7, `test_R11_4_a_kit_sync_is_one_commit`.
2. A `--body` of two paragraphs: the blank line between them survives the wrap at 72. Test: Task 7, `test_R11_4_the_body_keeps_its_paragraphs`.
3. A docs-map mapping with a glob path (`model/src/record/**`) or with docs that name no component (`docs/specification.md`): the glob row is copied with the folder swapped only when its docs name the component; the other is never proposed. Test: Task 8, `test_R4_1_only_per_component_rows_are_proposed`.
4. A workspace member whose `Cargo.lock` is the workspace root's: insta locked there pins cargo-insta. Test: Task 5, `test_R12_1_a_workspace_lock_pins_cargo_insta`.
5. A rework task (numbered `R1`) with an over-long subject: reported like any task. Test: Task 1, `test_R8_12_a_rework_task_subject_is_checked`.

## Checkpoints

- After Task 5: the recipe's new `[dependency_tools]` table and the first read of the project's own files at render time; Task 6 builds on the same render inputs.
- After Task 7: `alpha commit --body` and the one-commit update are the interface Task 8's skill text and execute's rule call. As built, its review found that a body line listing one path over 72 characters failed the commit-msg hook, so the hook now passes a body line that is one word after an indent or a list marker (8acd58e, R13.2).

## Task 1: Check plan subjects with the commit hook

`fix(alpha): Check plan subjects with the commit hook`

- Files: change `src/alpha/plan_check.py`; test `tests/unit/test_plan_check.py`; change `docs/specification.md`. As built, also `tests/integration/test_plan_check_cli.py`, `tests/helpers.py`, `src/alpha/cli.py` (the `ok:` line names commit subjects) and `CLAUDE.md`'s `plan check` line.
- Interfaces: produces `subject_problems(root: Path, tasks: Sequence[tuple[str, str]]) -> list[str]` in `src/alpha/plan_check.py`, `tasks` each task's id (`"2"`, `"R1"`) and section text, and `plan_tasks(plan: str) -> list[tuple[str, str]]`, which builds them from the plan's text. As built, `check_plan` stays pure and the edge `check_plan_file` calls `subject_problems` after it, running the hook with the plan's repository root as its working folder, so subject problems print after the path and reference problems.
- Steps:
  1. Add a subject line (`` `fix(alpha): Do the thing` ``) under each task heading of the fixture plans in `tests/unit/test_plan_check.py:7-33`, and copy `project-files/hooks/commit_msg.py` with its imports (`project-files/hooks/_common.py`) into each test's root `.claude/alpha/hooks/` through a fixture. Write `test_R8_12_a_subject_the_hook_rejects_is_a_problem`: Task 2's subject `feat(alpha):` plus a space and a 51-character description gives a problem starting `Task 2: commit subject "feat(alpha):` and containing `fails the commit-msg hook: commit-msg: the description is 51 chars; keep it to 50 or fewer`; at 50 characters, no problem. Write `test_R8_12_a_task_without_a_subject_is_a_problem` (`Task 3 has no commit subject line`), `test_R8_12_a_missing_hook_is_a_problem` (no hook file: `no commit-msg hook at .claude/alpha/hooks/commit_msg.py; run /alpha:update`, once, not per task) and `test_R8_12_a_rework_task_subject_is_checked` (a rework task numbered `R1` gets its problem like any task). Run `uv run pytest tests/unit/test_plan_check.py`. Expected: the new tests fail with no subject problem reported.
  2. Write `subject_problems`: the subject is the first line of the section that is exactly one backticked span; write it to a `tempfile.NamedTemporaryFile`, run `[sys.executable, <root>/.claude/alpha/hooks/commit_msg.py, <file>]` with `timeout=10`, and on a non-zero exit take the first stderr line (verified: the hook prints `commit-msg: <rule>. <example>` to stderr and exits 1, `project-files/hooks/commit_msg.py:57-58`). A timeout is `Task <N>: commit subject "<s>": the commit-msg hook timed out after 10 s`.
  3. Run `uv run pytest tests/unit/test_plan_check.py tests/integration/test_plan_check_cli.py`. Expected: all pass.
  4. Add to R8.12's acceptance check in `docs/specification.md` that each task's subject line is run through the project's commit-msg hook, a missing line or hook being a problem, and the new tests to its Test column.
  5. Commit by the commit skill.

## Task 2: Self-review plans and specs for text and readers

`fix(alpha): Check plan text and first readers`

- Files: change `skills/plan/SKILL.md`; change `skills/brainstorm/SKILL.md`; test `tests/unit/test_full_track.py`; change `docs/specification.md`.
- Interfaces: consumes Task 1's subject check (the self-review's **Paths and references** step names it).
- Steps:
  1. Update the exact self-review list in `tests/unit/test_full_track.py:90-104` to add **Text checks** and **First reader** after **Outside facts** (as built, after **Run needs.**, as steps 10 **First reader** and 11 **Text checks**, so the text checks run on the final text). Write `test_R8_4_the_plan_self_review_runs_the_text_checks` (the plan skill names `mise exec -- typos`, `mise exec -- rumdl check`, `plan.md` and `[[repo_checks]]`), `test_R8_4_each_item_lands_with_its_first_reader` (it names `field`, `non-test code` and `first task that reads it`) and `test_R8_3_brainstorm_runs_the_text_checks_before_approval` (brainstorm's step 9 names `mise exec -- typos`, `mise exec -- rumdl check`, `research.md` and `specification.md`, before `commit`). Run `uv run pytest tests/unit/test_full_track.py`. Expected: the four fail.
  2. In `skills/plan/SKILL.md` section 3: extend **Paths and references** to say `plan check` also runs each task's subject line through the project's commit-msg hook; add **Text checks** (when `docs/alpha/principles.toml`'s `[[repo_checks]]` has `typos` or `markdown`, run `mise exec -- typos <folder>/plan.md` and `mise exec -- rumdl check <folder>/plan.md` and fix every finding before asking) and **First reader** (every field, function, type or export a task adds is read by that task's non-test code, since lints like Rust's `dead_code` under `-D warnings` don't count a test; else it moves to the first task that reads it, and that task's Files names its file, since an item left in place is still dead in its own commit; as built, `plan check` runs again after such a move). In `skills/brainstorm/SKILL.md` step 9, before the commit, the same two commands on `research.md` and `specification.md`.
  3. Run `uv run pytest tests/unit/test_full_track.py tests/unit/test_skills.py`. Expected: all pass; both skills at most 150 lines.
  4. Name the new steps in R8.3's and R8.4's acceptance checks in `docs/specification.md`, with the tests.
  5. Commit by the commit skill.

## Task 3: Give the reviewers their check tree and note check

`fix(alpha): Name check trees and note checks for reviewers`

- Files: change `skills/execute/SKILL.md`; change `skills/execute/autopilot.md`; change `agents/task-reviewer.md`; change `project-files/agents/principles-reviewer.md`; test `tests/unit/test_full_track.py`; test `tests/unit/test_project_skills.py`; change `docs/specification.md`.
- Interfaces: none.
- Steps:
  1. Extend `test_R8_5_checks_never_share_a_build_folder` (`tests/unit/test_full_track.py:296-317`) to assert `agents/task-reviewer.md` names `mktemp -d`, `CARGO_TARGET_DIR=<tree>/target`, `UV_PROJECT_ENVIRONMENT=<tree>/.venv` and `git worktree remove --force`, and that execute's task-reviewer brief names the throwaway check tree. Write `test_R8_5_the_final_review_confirms_its_note`: execute's section 5 names `git notes --ref=alpha-review show HEAD^{tree}` in the final review's and the fix check's steps, and `Review: not recorded`. Write `test_R10_1_the_reviewer_names_the_callers_note_check` in `tests/unit/test_project_skills.py`: the reviewer says its caller checks the note with `git notes --ref=alpha-review show <tree>`. Run `uv run pytest tests/unit/test_full_track.py tests/unit/test_project_skills.py`. Expected: the three fail.
  2. Edit the task-reviewer brief at `skills/execute/SKILL.md:70` and add the rule's line to `agents/task-reviewer.md`; in execute's section 5, steps 2 and 4 check the note, rerun a fresh reviewer once from the checkout that holds the branch when it's missing, else report `Review: not recorded` with why; rewrite `project-files/agents/principles-reviewer.md:35` in place as the spec's Design says. As built, `skills/execute/autopilot.md` reports `Review: not recorded — <why>` only after section 5's one rerun, and that rerun doesn't count toward section 5's two-review limit.
  3. Run `uv run pytest tests/unit`. Expected: all pass; execute at most 150 lines, the reviewer at most 100.
  4. Update R8.5's and R10.1's acceptance checks in `docs/specification.md`.
  5. Commit by the commit skill.

## Task 4: Fetch only the host's crates in Rust setup

`fix(recipes): Fetch only the host's crates in Rust setup`

- Files: change `recipes/rust.toml`; test `tests/unit/test_recipes.py`; test `tests/integration/test_rust_workspace.py`; test `tests/end-to-end/test_bootstrap_slow.py`; test `tests/integration/test_adopt.py`; change `docs/specification.md`.
- Interfaces: none.
- Steps:
  1. Spike: in a scratch crate depending on `tempfile = "3"` with its own `CARGO_HOME`, run `cargo +1.99.1 fetch --target host-tuple`, then `cargo +1.99.1 build`, then with `HTTPS_PROXY=http://127.0.0.1:9` `cargo +1.99.1 fetch --target host-tuple` (unverified on 1.99.1; verified on 1.100.1 by the research). Record the output. When 1.99.1 refuses `host-tuple`, raise `recipes/rust/rust-toolchain.toml.tmpl`'s channel to the first version that accepts it (a Ruling) and add `recipes/rust/rust-toolchain.toml.tmpl` to this task's Files. As built, the spike passed on 1.99.1 (`cargo fetch --target host-tuple` fetched no windows-sys and exits 0 behind a dead proxy, where a plain `cargo fetch` exits 101), so the toolchain pin stays 1.99.1.
  2. Write `test_R12_1_rust_setup_fetches_only_the_hosts_crates` in `tests/unit/test_recipes.py`: the Rust recipe's `setup` is `cargo fetch --target host-tuple`. Write `test_R12_1_rust_checks_run_offline_after_a_build` in `tests/end-to-end/test_bootstrap_slow.py`: a generated Rust project whose crate adds `tempfile = "3"`, after `cargo build` online, passes `CARGO_NET_OFFLINE=true mise run check:component:<name>`. As built, the test gives cargo its own `CARGO_HOME` and sets `MISE_DISABLE_TOOLS=rust`, so mise doesn't install rust into that home and repoint the user's. Run `uv run pytest tests/unit/test_recipes.py`. Expected: fails on `cargo fetch`.
  3. Set `setup = "cargo fetch --target host-tuple"` in `recipes/rust.toml:56` and rewrite the comment at `:50-51` (it still writes a missing `Cargo.lock`; a build fetches only the host's crates, and a full fetch would ask the network for every platform's). Update the expected note text in `tests/integration/test_rust_workspace.py:199` and every other test that quotes the command (`tests/integration/test_adopt.py:413`, `tests/end-to-end/test_bootstrap_slow.py:611`).
  4. Run `uv run pytest` and `uv run pytest -m slow -k "rust_checks_run_offline"`. Expected: all pass.
  5. Note the setup command in R12.1's acceptance check in `docs/specification.md`.
  6. Commit by the commit skill.

## Task 5: Pin cargo-insta when a crate locks insta

`feat(recipes): Pin cargo-insta when a crate locks insta`

- Files: change `src/alpha/recipes.py`; change `recipes/rust.toml`; change `registry/tools.toml`; change `src/alpha/apply.py`; change `src/alpha/generate.py`; change `src/alpha/render/tooling.py`; change `src/alpha/render/docs.py`; test `tests/integration/test_render_tooling.py`; test `tests/unit/test_render_docs.py`; test `tests/unit/test_recipes.py`; test `tests/integration/test_registry.py`; change `docs/specification.md`.
- Interfaces: produces `DependencyTool(tool: str, mise: str)` (frozen dataclass) and `Recipe.dependency_tools: Mapping[str, DependencyTool]` in `src/alpha/recipes.py`; `locked_versions(target: Path, a: Answers, defaults: dict[str, Any]) -> dict[str, dict[str, str]]` in `src/alpha/apply.py` (component name to locked dependency to version, only the names its recipe's `dependency_tools` lists; as built it takes `defaults` too, since whether a member reads its own lock or the workspace root's comes from `workspace_members(a, defaults)`); `render_project(…, locked: Mapping[str, Mapping[str, str]] | None = None)` in `src/alpha/generate.py`; `render_tooling(…, pins: Mapping[str, str])` in `src/alpha/render/tooling.py` (extra mise tools, added to `[tools]`); `numeric_version(text: object) -> tuple[int, ...] | None` and `highest(versions: Iterable[str]) -> str` in `src/alpha/generate.py` (as built, `apply._version` moved there as `numeric_version`, since `generate` can't import `apply`).
- Steps:
  1. Write `test_R12_1_insta_in_the_lock_pins_cargo_insta` in `tests/integration/test_render_tooling.py`: a Rust component locked at insta 1.49.0 renders `"aqua:mitsuhiko/insta" = "1.49.0"`; without insta, or with no lock, no such key; two components at 1.48.0 and 1.49.0 pin 1.49.0; a `Cargo.lock` that isn't TOML raises `GenerateError` with `<path> isn't valid TOML:` and `fix it or run cargo generate-lockfile, then run alpha update again`. Write `test_R12_1_a_workspace_lock_pins_cargo_insta` (a member's lock is the workspace root's `Cargo.lock`). Write `test_R12_1_a_pinned_cargo_insta_gets_a_dependency_row` in `tests/unit/test_render_docs.py`, and in `tests/unit/test_recipes.py` that a `[dependency_tools]` entry whose `tool` has no `[why]` line is refused. Extend `tests/integration/test_render_tooling.py:67-82` to allow the `pins`. Run `uv run pytest tests/integration/test_render_tooling.py tests/unit/test_render_docs.py tests/unit/test_recipes.py`. Expected: the new tests fail.
  2. Parse `[dependency_tools.<dependency>]` (`tool`, `mise`) into `Recipe.dependency_tools`, add the key to `_RECIPE_KEYS`, and refuse a `tool` missing from `why`. Add `[dependency_tools.insta]` (`tool = "cargo-insta"`, `mise = "aqua:mitsuhiko/insta"`; verified: `mise ls-remote aqua:mitsuhiko/insta` lists 1.49.0, research) and a `cargo-insta` `[why]` line to `recipes/rust.toml`; `_dependencies` skips a `dependency_tools` tool's row unless the component locks it. Add a reviewed `[tools.cargo-insta]` entry with no pin to `registry/tools.toml`.
  3. Write `locked_versions` (reads each component's lockfiles from its recipe with `tomllib`, `[[package]]` name and version) and call it in `apply.plan` before `render_project`; the render pins the highest version across components, compared with `highest`, and adds the dependencies.md row for each component that locks it.
  4. Run `uv run pytest` and `uv run pyright`. Expected: all pass, 0 errors.
  5. Name the conditional pin in R12.1's acceptance check in `docs/specification.md`.
  6. Commit by the commit skill.

## Task 6: Run diff coverage locally from mise

`feat(alpha): Run diff coverage locally from mise`

- Files: change `src/alpha/render/ci.py`; change `src/alpha/render/tooling.py`; change `src/alpha/generate.py`; change `registry/tools.toml`; test `tests/integration/test_render_tooling.py`; test `tests/unit/test_render_ci.py`; test `tests/integration/test_registry.py`; change `docs/specification.md`.
- Interfaces: consumes Task 5's `render_tooling(…, pins: Mapping[str, str])`. Produces `coverage_run(component: dict[str, Any], principles: dict[str, Any], coverage: str) -> str` (the renamed `_coverage_run`) and `diff_cover_args(report: str, testing: Mapping[str, Any]) -> str` (`<report> --fail-under=<n>`, plus `--branch-coverage` when exhaustive) in `src/alpha/render/ci.py`, and, as built, `diff_coverage_gated(recipe: Recipe, testing: Mapping[str, Any]) -> bool` there, the gate `_job` and `render_project` share; `DiffCoverage(name: str, path: str, run: str, args: str)` and `render_tooling(…, diff_coverage: Sequence[DiffCoverage])` in `src/alpha/render/tooling.py`.
- Steps:
  1. Spike: in a temporary folder, run `mise install pipx:diff-cover@11.0.1` with a `PATH` holding only mise's own folder (no uv, no pipx), and record the output (unverified: mise's `pipx:` backend installs with uv when it is there, else pipx, research). When it fails, this task also pins `aqua:astral-sh/uv` at its latest release beside diff-cover and adds a reviewed `[tools.uv]` entry to `registry/tools.toml` (a Ruling; add the file to Files). As built, it failed (`pipx is required … but was not found`), so uv is pinned at 0.13.13 (the newest past the 7-day cooldown) under mise's `uv` key, the registry's `[tools.uv.pin]` having `mise = "uv"`: the `pipx:` backend finds its installer by that key, and keyed `aqua:astral-sh/uv` with a global `uv` pin, bootstrap's `mise install` fails (spec Decisions, Q3).
  2. Write `test_R12_2_diff_coverage_runs_from_mise` in `tests/integration/test_render_tooling.py`: with a gated component `api`, `mise.toml` pins `"pipx:diff-cover" = "11.0.1"`, has `coverage:diff:api` with `dir` the component's path and `run` `[<coverage run>, "diff-cover <report> --fail-under=<n>"]`, and `coverage:diff` depending on `coverage:diff:api`, not in `check`'s `depends`; a baselined `test:api` runs the coverage through the ratchet; with `testing.diff_coverage = 0`, none of them. Keep the CI test at `tests/unit/test_render_ci.py:255-280` passing unchanged. Run `uv run pytest tests/integration/test_render_tooling.py`. Expected: fails with no `coverage:diff` task.
  3. Extract `diff_cover_args` from `_job` and use it there, rename `_coverage_run` to `coverage_run`; in `render_project` build one `DiffCoverage` per gated component and add the diff-cover pin to `pins`; `render_tooling` writes the tasks.
  4. Run `uv run pytest` and `uv run pyright`. Expected: all pass, 0 errors.
  5. Name the `coverage:diff` tasks in R12.2's acceptance check in `docs/specification.md`.
  6. Commit by the commit skill.

## Task 7: Commit an update as one commit

`fix(alpha): Commit an update as one commit that builds`

- Files: change `src/alpha/gitops.py`; change `src/alpha/cli.py`; change `skills/update/SKILL.md`; change `skills/execute/SKILL.md`; test `tests/integration/test_update.py`; test `tests/integration/test_scenarios.py`; test `tests/integration/test_generate.py`; test `tests/unit/test_full_track.py`; test `tests/end-to-end/test_bootstrap_slow.py`; change `docs/specification.md`.
- Interfaces: produces `commit(target: Path, principles: dict[str, Any], trailers: list[str], body: str | None = None) -> tuple[list[str], list[str]]` in `src/alpha/gitops.py` and `alpha commit <target> [--body TEXT] [--trailer …]`.
- Steps:
  1. Write in `tests/integration/test_update.py`: `test_R11_4_an_update_is_one_commit_that_builds` (the spec's F1 setup with `place_rust_monorepo`-style members `model` and `extract`, adding `vm`; one commit, subject `chore: Add the vm component`, body the why then `- rust workspace: Cargo.toml…`, a clean tree; at that commit every member the root `Cargo.toml` lists has `<member>/Cargo.toml` in `git ls-tree -r`), `test_R11_4_the_update_subject_names_what_it_adds` (F2's three cases), `test_R11_4_an_update_commit_without_a_why_is_refused` (F3: exit 1, the message, nothing committed, `update.json` kept), `test_R11_4_a_kit_sync_is_one_commit` and `test_R11_4_the_body_keeps_its_paragraphs`; an install given `--body` is refused with F1's message. In `tests/end-to-end/test_bootstrap_slow.py`, `test_R11_4_an_added_member_builds_at_its_commit` runs `cargo metadata --offline --no-deps --format-version 1` at the update's commit (verified exit 0 without the network, research). Write `test_R8_5_execute_commits_alpha_writes_with_a_why` (execute's route for a part alpha writes passes `--body`). Rewrite the update subject list at `tests/integration/test_update.py:469-494` and `:497-516` to the one commit. Run `uv run pytest tests/integration/test_update.py`. Expected: the new tests fail with several commits.
  2. In `gitops.commit`, keep the grouped path for `kind` `new` or `adopt` (refusing `body`) and for any other kind require `body` and make one commit staging what the groups staged (spec Design, `src/alpha/gitops.py:229-252`), subject from `_update_subject(new_components: list[str]) -> str` (replacing the old `_update_subject`, whose existing-component subject stays as `_adopted_subject` for an adoption's groups) and body from `_update_body(why: str, by_group: Mapping[str, str], principles: dict[str, Any]) -> str` with the spec's labels. Remove the update-only subjects. Add `--body` to the `commit` parser and pass it through `_commit`.
  3. `grep -rn 'bin/alpha" commit' skills/`: every call that commits an update passes `--body "<why>"` (`skills/update/SKILL.md` step 8, which replaces the "Say why …" line at `:59`, and execute's rule for a part alpha writes); install and adoption calls stay as they are. As built, also `skills/install/adopt.md` (its plan steps commit an update), `README.md`'s pre-1.0 upgrade, `src/alpha/cli.py`'s `Next:` lines, `CLAUDE.md`'s dev-commands line, `tests/unit/test_skills.py` and `tests/integration/test_rust_workspace.py`, each of which quoted or made a body-less update commit.
  4. Run `uv run pytest` and `uv run pyright`. Expected: all pass, 0 errors.
  5. Rewrite `docs/specification.md:148` (groups for an install or adoption, one commit with a why for an update) and R11.3, R11.4 and R8.5 for `--body`.
  6. Commit by the commit skill.

## Task 8: Name a new component's principles and docs rows

`feat(alpha): Name a new component's principles and docs rows`

- Files: change `src/alpha/apply.py`; change `skills/update/SKILL.md`; change `skills/execute/SKILL.md`; change `skills/execute/autopilot.md`; test `tests/integration/test_update.py`; test `tests/unit/test_skills.py`; test `tests/unit/test_full_track.py`; change `docs/specification.md`.
- Interfaces: consumes Task 7's `alpha commit <target> [--body TEXT] [--trailer …]`. Produces `principles_missing(principles: Mapping[str, Any], kit_ids: Collection[str], name: str) -> list[str]` (as built, one new component at a time, one note each) and `docs_rows(mappings: Sequence[DocMapping], folders: Mapping[str, str], new: Mapping[str, str]) -> list[tuple[str, list[str], list[str]]]` (new component, paths, docs; as built, it takes the parsed mappings and leaves out a row whose every path-and-doc pair the map already has) in `src/alpha/apply.py`.
- Steps:
  1. Write `test_R4_1_a_new_component_names_the_project_principles_it_misses` and `test_R4_1_a_new_component_gets_its_docs_map_rows_proposed` in `tests/integration/test_update.py` with F4's and F5's values and notes, and `test_R4_1_only_per_component_rows_are_proposed` (Review Focus 3). Write `test_R11_4_update_asks_about_the_new_components_principles` in `tests/unit/test_skills.py` (the update skill names the principles note, a multi-select, `docs/alpha/principles.toml` before `alpha commit`, and `answers write documentation`), and extend `test_R8_5_execute_commits_alpha_writes_with_a_why` or add a test in `tests/unit/test_full_track.py` that autopilot queues the principles as a `decision` whose provisional choice adds the component to each principle that lists every existing component. Run `uv run pytest tests/integration/test_update.py tests/unit/test_skills.py tests/unit/test_full_track.py`. Expected: the new tests fail.
  2. Write both functions pure; in `apply.plan`, when `new_components` isn't empty, read the target's current `docs/alpha/principles.toml` and check each proposed doc's existence at the edge, and append the spec's notes. The kit ids come from `load_defaults(source)["principles"]`.
  3. Write the update skill's section 4 step and execute's Autopilot `decision` as the spec's Design says. As built, execute's step 3 also gains the exception that a new component is added by hand to a project-own principle the update's note names.
  4. Run `uv run pytest` and `uv run pyright`. Expected: all pass, 0 errors.
  5. Name the notes in R4.1's acceptance check and the skill's step in R11.4's in `docs/specification.md`.
  6. Commit by the commit skill.
