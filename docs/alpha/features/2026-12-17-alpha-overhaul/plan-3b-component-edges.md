# alpha 3.0, stage 3b (component-edges): plan

Status: started unattended on the user's instruction of 2026-12-22 ("Continue … 3a, 3b and 3c on autopilot, without stopping and asking me, I'll have a look tomorrow morning"), built with subagents, in a worktree. The user hasn't seen this plan: its open questions, run needs and spec changes wait for their yes.
Spec: specification.md · Research: research.md · Built on: `overhaul/component-edges` stacked locally on `overhaul/checks-and-names` (3a), not pushed

Stage 3b builds F9 (component-edges): the calls the architecture lists between components of one stack, and between the packages of a component, become import contracts in the component's `structure` check. alpha renders each contract from the answers into a file of its own, so no template changes: `importlinter.toml` for Python, `.component-edges.cjs` for TypeScript, arguments of a small check for Rust.

Task 2 needs Task 1's calls that skip the contract. Tasks 3 to 5 share Task 3's `unlisted_calls`; Task 3 needs Task 2's importable members. Task 6 extends Tasks 3 and 4.

## Global constraints

- **Stage gate.** Pins change only under C73 (component-edges), which Task 5 adds, and only in Tasks 5 and 6. Tasks 1 to 4 move no pin, so every test stays green until then. A commit that changes a file under `tests/fixtures/golden/` carries `Change-list: C73 (component-edges)` and is re-recorded with `ALPHA_GOLDEN=record uv run pytest tests/end-to-end/test_pins.py`.
- **Contracts need a listed call.** A stack's components get contracts, and Python ones a uv workspace, only once the architecture lists a call between two of them. Any other project renders as today, but for the reworded Python rule (Task 6) and the new check file (Task 5).
- **Kit recipes only.** A component on an adopted or drafted recipe gets no contract: alpha doesn't write its tool configs.
- **Same-stack only.** Calls between stacks stay with the `contracts` area.
- **Versions.** import-linter 2.18; `uv_build>=0.13.13,<0.14`, from the registry's uv pin.
- **Fix in every message.** An unlisted edge says: "The architecture doesn't list this call: remove the import, or add the call with /alpha:update architecture (it refuses a cycle)." Rust's says "remove the dependency".
- **Complexity only falls** (Rule 26). `uv run ruff check --select C901,PLR0911,PLR0912,PLR0913,PLR0915 --statistics src project-files` reports 82 at 2f12f8e (run at the end of 3a, 2026-12-22); no task raises it above 3a's final count.
- **This repo stays on 2.14.1 until stage 4.** This plan and its ledger use the 2.14.1 forms the installed CLI checks: `## Task <N>: <title>` and `Q<n>: … (<slug>) …`.
- **Spec wording waits.** A change to a requirement's or rule's approved text in `docs/specification.md` or the overhaul spec is written as a Delta and a `Q<n>` line, not into the file, until the user says yes; Test cells are filled as built.
- Tests are named `test_R31_…`, and every id shown to the user carries its name.

## Review Focus

1. **A project installed long ago gains its first Python call; its code sits outside `src/<module>/`.** The user expects to be told to move it: until then the sibling can't import it and the contract passes without reading it. Test: Task 2, `test_R31_a_first_call_joins_the_components`.
2. **CI runs `core`'s job, where `api` isn't installed.** The user expects clean code to pass. Test: Task 3, `test_R31_a_generated_project_fails_on_an_unlisted_import`, which runs `uv sync` in `core` first.
3. **`ui` sits in `packages/ui`, `web` in `apps/web`.** The user expects `../../packages/ui` to be caught, not hidden by the template's dot-folder exclude. Test: Task 4, `test_R31_typescript_calls_become_path_rules`.
4. **`core` lists `cli` under `[dev-dependencies]`**, which cargo allows even as a cycle. The user expects the check to name it. Test: Task 5, `test_R31_every_kind_of_crate_dependency_is_read`.
5. **Two Python services that call each other over HTTP.** The user expects no uv workspace for components that never import each other. `"workspace": false` keeps them apart. Test: Task 2, `test_R31_workspace_false_keeps_python_components_apart`.

## Checkpoints

None: 6 tasks or fewer.

## Run needs

- **C73 (component-edges).** One new change-list row, `changed`. Old: Python's `import-contracts` rule telling Claude to write import-linter contracts by hand, `components_talk` always asking for a wire contract, no `crate_edges.py`. New: R31 (component-edges).
  - Tasks: 5, 6. Cost: one row. Instead: none; F5 (pin licences) refuses the pin changes without it.
  - Answer: asks; the user hasn't seen it, so the build goes on provisionally as this section's last line says
- **F9 (component-edges), R31 (component-edges) and R12 (new-component).** F9's text says "in one workspace"; TypeScript gets none, and Rust is checked with or without one. R31 gains packages and cycles, as Task 1 writes it.
  - Tasks: 1. Cost: two rows. Instead: build F9 without packages (drop Task 6).
  - Answer: asks; the user hasn't seen it, so the build goes on provisionally as this section's last line says
- **dependency: import-linter 2.18** in generated Python projects with a contract, run by `uv run --with import-linter==2.18`, not added to `pyproject.toml` or the lock. alpha itself gets no dependency.
  - Tasks: 3. Cost: about 7 packages in uv's cache. Instead: a dev dependency, which `alpha update` wouldn't install in existing components.
  - Answer: asks; the user hasn't seen it, so the build goes on provisionally as this section's last line says

Until the user answers: Task 5 adds C73 (component-edges) with its Approved cell empty, so `test_golden_license.py`'s branch test and `test_specification.py`'s change-list test stay red from Task 5 on, and those two tasks are built last; import-linter runs only through `uv run --with` in generated projects and the slow tests, as the approved F9 (component-edges) names it, and nothing is added to alpha's own dependencies.

No tool is missing (verified 2026-12-22: `uv` 0.13.15, `pnpm` 12.30.1, `cargo` 1.100.1, `node` 26.15.1 on PATH).

## Open questions

Each has a provisional answer the plan is written on. The user answered them on 2026-12-22, under the ledger's own numbers, Q27 (import-or-wire) to Q37 (glob-folders): "go with your recommendations on all of them".

1. **Q1 (import-or-wire).** The answers don't say whether a same-stack call is an import or goes over HTTP or a queue. Provisional: it is an import; a project whose components only talk over the wire sets `"workspace": false`, and a wire contract stays allowed. Alternative: a `by: import | wire` field on each call.
2. **Q2 (no-call-stacks).** Two Rust or TypeScript components with no listed call between them aren't checked. Provisional: yes, so an update never fails a project that didn't list its calls. Alternative: check them once the architecture is settled, which is F9 to the letter.
3. **Q3 (cycle-scope).** Provisional: only a cycle among same-stack calls is refused; `web` and `api` calling each other across stacks stays legal. Alternative: refuse every cycle.
4. **Q4 (import-name).** Provisional: `<slug>_<name>` (`leaf_lens_core`), uv's default for the project name `<slug>-<name>`. Alternative: `<name>` with `module-name` set, which can shadow a PyPI module.
5. **Q5 (moving-code).** Provisional: alpha names the folder to move code into and moves nothing. Alternative: the update skill offers `git mv`.
6. **Q6 (cargo-metadata).** Provisional: the Rust check reads `cargo metadata`, not Cargo.toml with tomllib, which would need six tables, renames and the root's `[workspace.dependencies]`. Alternative: tomllib over the plain `path = …` form only, missing the rest.
7. **Q7 (package-names).** Provisional: a package is named by its folder in the component (`src/leaf_lens_core/billing`), and asked only once two exist, because import-linter fails on a listed package that doesn't. Alternative: leave packages out (drop Task 6); the Python rule and C73's pin changes in three files go with it.
8. **Q8 (python-tests).** Python tests that import an unlisted sibling aren't caught. Provisional: accept; they fail in CI unless someone declares the dependency. Alternative: also compare each member's declared workspace dependencies with the map, as for Rust.

## Spec changes this plan makes

- **Change list**: C73 (component-edges) (Task 5).
- **F9** in the overhaul spec: "of one stack in one workspace" becomes "of one stack"; its Test cell names `test_R31_component_calls_become_contracts`; a Decisions row quotes the user's answers (Task 1).
- **R31** in `docs/specification.md` (Task 1): "The calls the architecture lists between components of one stack, and between a component's packages, become import contracts in its structure check: an import the map doesn't list fails naming the edge, and `alpha answers check` refuses a cycle, naming its path." Its Test cell grows task by task.
- **Checks table**: the structure row says "with the import contracts of the calls the architecture lists" (Task 3).

## Task 1: Accept same-stack calls without a contract

`feat(alpha): Accept same-stack calls without a contract`

- Files: change `docs/alpha/features/2026-12-17-alpha-overhaul/specification.md`, `docs/specification.md`, `src/alpha/core_areas.py`, `src/alpha/principles.py`, `src/alpha/render/area_docs.py`, `skills/install/areas/architecture.md`, `skills/install/areas/components.md`, `skills/install/areas/testing.md`; test `tests/unit/test_core_areas.py`, `tests/unit/test_principles.py`, `tests/unit/test_render_area_docs.py`.
- Interfaces: produces `core_areas.same_stack_calls(architecture: Architecture | None, stacks: Mapping[str, str]) -> dict[str, tuple[str, ...]]`, each component to the components of its own stack it calls.
- Steps:
  1. Report the wording changes "Spec changes" lists for F9 and R31 as rulings, for the controller's question; write only Test cells into the specs.
  2. Write in `test_core_areas.py`, on Python components `api` and `core`:
     - `test_R31_same_stack_calls_need_no_contract`: `api` calls `core`, contracts `{"format": "none", "paths": []}`: accepted. With `openapi` and a path: accepted too. A `web` (TypeScript) calling `api` with `none`: refused at `architecture.contracts.format`, as today.
     - `test_R31_a_cycle_is_refused`: `api` calls `core`, `core` calls `api`: refused with `architecture.components: api → core → api is a cycle`, the fix "Remove one of these calls, or move what both need into a component of its own". `web` and `api` calling each other: accepted. A chain of 200 components without a cycle: accepted within 2 s.
     - `test_R31_contract_tests_need_a_call_between_stacks`: testing level `contract` with only same-stack calls and format `none`: refused with "Remove contract".
     And in `test_principles.py`, `test_R31_same_stack_calls_leave_the_contracts_principle_off`: `communicating_components` is false with only same-stack calls and format `none`, true with a call between stacks or a contract. In `test_render_area_docs.py`, `test_R31_no_contract_is_explained`: the Contracts section says "No contracts: components of one stack import each other, and no call crosses stacks."
     Run `uv run pytest tests/unit/test_core_areas.py tests/unit/test_principles.py tests/unit/test_render_area_docs.py -k R31`. Expected: they fail; the first on "is none but the components call each other".
  3. Write `same_stack_calls` and a cycle search (depth-first, each component visited once) as functions of their own; `architecture()` calls them and asks for a contract only when a call crosses stacks. The architecture area being open, `components_talk` keeps deciding the fact.
  4. Guides: `components.md` says components also talk by importing each other; `architecture.md` asks for a contract only when a call crosses stacks, and names the cycle rule; `testing.md` recommends `contract` only there.
  5. Run `uv run pytest`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 2: Join Python components that call each other

`feat(recipes): Join Python components that call each other`

- Files: create `recipes/python/workspace/pyproject.toml.tmpl`, `recipes/python/workspace/member.pyproject.toml.tmpl`, `recipes/python/workspace/empty.tmpl`, `tests/integration/test_python_workspace.py`; change `recipes/python.toml`, `src/alpha/recipes.py`, `src/alpha/principles.py`, `src/alpha/apply.py`, `skills/install/areas/components.md`, `docs/specification.md`; test `tests/helpers.py`, `tests/unit/test_recipes.py`, `tests/end-to-end/test_bootstrap_slow.py`.
- Interfaces: consumes `same_stack_calls` (Task 1). Produces `Workspace.only_with_calls: bool`; the template value `$module`, filled in template paths too (`recipes.module_name(slug: str, name: str) -> str`: `leaf-lens` and `core` give `leaf_lens_core`, a run of hyphens one underscore, as uv normalizes it); and `tests/helpers.py::place_python_monorepo(target: Path, calls: bool = True) -> Path`, Python components `api` and `core`, `api` calling `core`.
- Steps:
  1. Write in `test_python_workspace.py`:
     - `test_R31_calling_python_components_form_a_workspace`: the root `pyproject.toml` holds `members = ["api", "core"]` and no `[project]`; the root has `.python-version`, the members none; each member has `[build-system]` with `uv_build>=0.13.13,<0.14`, no `[tool.uv] package`, and `src/leaf_lens_<name>/__init__.py` and `py.typed`; both lockfiles are `uv.lock`; `.gitignore` has `/.venv/`; Dependabot has one uv entry at `/`; each CI job's `cache-dependency-glob` is `uv.lock`.
     - `test_R31_components_without_calls_stay_apart`: `calls=False` renders no root `pyproject.toml`, and each member's `pyproject.toml` equals the single template's render.
     - `test_R31_workspace_false_keeps_python_components_apart`.
     - `test_R31_a_first_call_joins_the_components`: installed and committed without calls, with a dev dependency added by hand and `core/leaf/prices.py`; after the call is added the plan has `merge` for `core/pyproject.toml` with the dependency kept, `stale` for `core/.python-version` and `core/uv.lock`, and the note `core is now a package its siblings import as leaf_lens_core: move its code into core/src/leaf_lens_core/`. A project that began as a workspace gets no such note.
     Run `uv run pytest tests/integration/test_python_workspace.py`. Expected: fail, no workspace is rendered.
  2. Add `[workspace]` to `python.toml` with `only_with_calls = true`, `member_ignores`, `files` and `member_files`. The member template is the single one with `[build-system]` for `[tool.uv] package = false`; `test_recipes.py::test_R31_python_member_template_matches_the_single_one` holds them equal but for that.
  3. Read `only_with_calls` in `recipes._workspace`, fill `$module` in `render_component`, and add the condition to `workspace_members`. Write the note in `apply.py`, beside `_moved_lockfiles`.
  4. Write `test_bootstrap_slow.py::test_R31_python_members_import_each_other` (slow): in a bootstrapped `api` and `core`, after `uv add ../core` in `api`, `from leaf_lens_core.prices import price` passes `mise run check:component:api`.
  5. Run `uv run pytest`, then `uv run pytest -m slow -k R31`. Expected: all pass, no pin changes (verified on a prototype: 142 passed, spikes.md 1.9). Commit by the commit skill.

## Task 3: Fail Python imports the map doesn't list

`feat(alpha): Fail Python imports the map leaves out`

- Files: create `src/alpha/render/component_edges.py`; change `recipes/python.toml`, `src/alpha/recipes.py`, `src/alpha/principles.py`, `src/alpha/generate.py`, `src/alpha/render/docs.py`, `registry/tools.toml`, `docs/specification.md`; test `tests/integration/test_render_tooling.py`, `tests/unit/test_recipes.py`, `tests/end-to-end/test_bootstrap_slow.py`.
- Interfaces: consumes `same_stack_calls`, `module_name`, `place_python_monorepo`. Produces the recipe table `[component_edges]` (`structure`: the command that replaces `commands.structure` in a component with a contract; `why`: its tools' reasons, logged only then), read as `Recipe.component_edges: ComponentEdges | None`; `component_edges.unlisted_calls(a: Answers, defaults: dict[str, Any]) -> dict[str, tuple[str, ...]]`, each component to the sorted siblings of its stack it may not import, only for stacks with a listed call and a `[component_edges]` table; and `component_edges.contract_files(a: Answers, principles: dict[str, Any], unlisted: Mapping[str, tuple[str, ...]]) -> dict[str, tuple[str, str]]`, path to text and component.
- Steps:
  1. Write in `test_render_tooling.py`, `test_R31_component_calls_become_contracts`: `core/importlinter.toml` parses to `root_packages = ["leaf_lens_core"]`, `include_external_packages = true` and one contract, `type = "forbidden"`, `source_modules = ["leaf_lens_core"]`, `forbidden_modules = ["leaf_lens_api"]`, `allow_indirect_imports = true`, its guidance the constraint's message; `core`'s structure command in `principles.toml`, `mise.toml` and `ci.yml` is `PYTHONPATH=src uv run --with import-linter==2.18 lint-imports --no-logo importlinter.toml && uv run deptry .`; `api`, which may import every sibling, has neither; `docs/alpha/dependencies.md` logs import-linter for `core` only. And `test_R31_no_listed_call_no_contract`. Run them. Expected: fail, no file is rendered.
  2. Write the module, the recipe table and its reader. The contract comes before deptry, which fails on the same undeclared import and would hide the message (verified: spikes.md 1.7). Siblings are external packages because a CI job installs only its own component (verified: spikes.md 1.4, 1.5).
  3. Record in the registry entry what the spike showed: 2.18, exit 1 on a broken contract and on a missing module, tests not read.
  4. Write `test_bootstrap_slow.py::test_R31_a_generated_project_fails_on_an_unlisted_import` (slow), F9's acceptance: after `uv sync` in `core`, clean code passes `mise run check:component:core`; with `from leaf_lens_api.orders import total` in `core/src/leaf_lens_core/report.py` it exits non-zero, the output holding `leaf_lens_core is not allowed to import leaf_lens_api:` and `leaf_lens_core.report -> leaf_lens_api (l.1)` (verified: spikes.md 1.5).
  5. Run `uv run pytest`, then `uv run pytest -m slow -k R31`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 4: Fail TypeScript imports the map doesn't list

`feat(alpha): Fail TypeScript imports the map omits`

- Files: change `recipes/typescript.toml`, `src/alpha/render/component_edges.py`, `docs/specification.md`; test `tests/integration/test_render_tooling.py`, `tests/end-to-end/test_bootstrap_slow.py`.
- Interfaces: consumes `unlisted_calls`, `contract_files`. Produces TypeScript's `[component_edges]`, structure `pnpm knip && pnpm depcruise --config .component-edges.cjs --output-type err-long .`.
- Steps:
  1. Write `test_R31_typescript_calls_become_path_rules`: components `web` (`apps/web`) and `ui` (`packages/ui`), `web` calling `ui`: `packages/ui/.component-edges.cjs` has `extends: "./.dependency-cruiser.cjs"`, one rule `ui-calls-web` with `from: { pathNot: "^\\.\\./" }`, `to: { path: "^\\.\\./\\.\\./apps/web/" }`, and `options.exclude` with `\\.[^./][^/]*` where the template has `\\.[^/]+`; `.dependency-cruiser.cjs` equals the template. Run it. Expected: fails, no such file.
  2. Render it, sibling paths by `posixpath.relpath`, escaped as regular expressions. The long `comment` goes on the line after its key, as Biome formats it (verified: spikes.md 2.3).
  3. Write `test_R31_a_typescript_import_of_an_unlisted_sibling_fails` (slow): in `ui`, clean code passes `mise run check:component:ui`; an import of `web` by relative path, and by a tsconfig alias, each fail it with `error ui-calls-web:` and the message (verified: spikes.md 2.2).
  4. Run `uv run pytest`, then `uv run pytest -m slow -k R31`. Expected: all pass, no pin changes. Commit by the commit skill.

## Task 5: Fail Rust dependencies the map doesn't list

`feat(alpha): Fail Rust dependencies the map omits`

- Files: create `project-files/checks/crate_edges.py`, `tests/integration/checks/test_crate_edges.py`; change `docs/alpha/features/2026-12-17-alpha-overhaul/change-list.md`, `recipes/rust.toml`, `src/alpha/render/component_edges.py`, `docs/specification.md`; test `tests/integration/test_rust_workspace.py`, `tests/fixtures/golden/adoption/commands.txt`.
- Interfaces: consumes `unlisted_calls`. Produces `crate_edges.py <component> <unlisted sibling>…`, run from the component's folder, and Rust's `[component_edges]`, structure `python3 ${checks}/crate_edges.py ${name} ${unlisted} && cargo machete`, `${checks}` the path to `.claude/alpha/checks` from the component, as `ratchet_command` builds its own.
- Steps:
  1. Write in `test_crate_edges.py`, with real `cargo` on two crates that depend only on each other (no network):
     - `test_R31_an_unlisted_crate_dependency_fails`: `core` with `tidy-cli = { path = "../cli" }` under `[dev-dependencies]`: exit 1 and `core/Cargo.toml:1: structure/unlisted-call: core depends on cli ([dev-dependencies] tidy-cli)` with the constraint's message; `cli`, whose call to `core` is listed: exit 0.
     - `test_R31_every_kind_of_crate_dependency_is_read`: `[build-dependencies]`, `[target.'cfg(unix)'.dependencies]`, a `package =` rename and `cli.workspace = true` each fail.
     - `test_R31_cargo_without_an_answer_fails`: cargo missing, or a broken Cargo.toml: exit 1 saying what to fix.
     And in `test_rust_workspace.py`, `test_R31_rust_calls_reach_the_structure_check`: `core`'s structure is `python3 ../.claude/alpha/checks/crate_edges.py core cli && cargo machete`, `cli`'s is `cargo machete`; the same with `workspace=False`. Run them. Expected: fail.
  2. Write the check on `cargo metadata --no-deps --offline --format-version 1`, each dependency's `path` matched to a component's folder from the principles file, through `_common.run_command` with a timeout (verified: spikes.md 3).
  3. Add C73 (component-edges) to the change list with its Approved cell empty. Re-record the pins. Expected: only `adoption/commands.txt` changes, two counts and two `new .claude/alpha/checks/crate_edges.py` lines (verified: spikes.md 4).
  4. Run `uv run pytest`. Expected: all pass but the two tests that wait for C73's approval. Commit with the trailer `Change-list: C73 (component-edges)`.

## Task 6: Check calls between a component's packages

`feat(alpha): Check calls between a component's packages`

- Files: change `src/alpha/core_areas.py`, `src/alpha/answers.py`, `src/alpha/render/component_edges.py`, `src/alpha/render/area_docs.py`, `recipes/python.toml`, `skills/install/areas/architecture.md`, `docs/specification.md`; test `tests/unit/test_core_areas.py`, `tests/unit/test_render_area_docs.py`, `tests/unit/test_render_docs.py`, `tests/integration/test_render_tooling.py`, `tests/end-to-end/test_bootstrap_slow.py`, `tests/fixtures/golden/python-ml-single/files.txt`, `tests/fixtures/golden/web-ts-plus-python-api/files.txt`, `tests/fixtures/golden/adoption/commands.txt`.
- Interfaces: consumes Task 1's cycle search and `contract_files`. Produces `core_areas.Package(name: str, calls: tuple[str, ...])` and `Responsibility.packages: tuple[Package, ...] = ()`.
- Steps:
  1. Write `test_R31_packages_are_checked_answers` in `test_core_areas.py`: accepted without `packages`; refused, each naming its place: one package alone, a name listed twice, a call to a package not listed, a path outside the component, one package inside another, a cycle (`src/a → src/b → src/a`), and packages on a Rust or adopted component ("a Rust component is one crate: make the part a component of its own").
  2. Write `test_R31_package_calls_become_contracts` in `test_render_tooling.py`: `billing` calling `utils`, `utils` calling `orders`, under `src/leaf_lens_core/`: one forbidden contract per package with unlisted ones, `billing`'s forbidding `leaf_lens_core.orders` only, `allow_indirect_imports = true`; packages at a single component's root give `root_packages = ["billing", "orders", "utils"]`; TypeScript gets `from: { path: "^src/billing/" }`, `to: { path: "^src/(orders)/" }`. In `test_render_area_docs.py`, `test_R31_the_specification_lists_package_calls`. Run them. Expected: fail.
  3. Parse, render, and list the packages under the Responsibilities table. A leading `src/` is dropped from a Python module's name.
  4. In `architecture.md`, ask for packages only when a component has two or more package folders on disk, and say that a listed package must exist. Reword Python's `import-contracts` rule: "Once a component has more than one package, list its packages and their calls with `/alpha:update architecture`; alpha renders them into import contracts, which its `structure` check runs." `test_render_docs.py::test_claude_md_lists_each_stacks_rules_once` quotes the rule and changes with it.
  5. Write `test_R31_an_unlisted_package_import_fails` (slow): in a bootstrapped single Python component, `orders` importing `billing` fails its structure check with `orders is not allowed to import billing:`.
  6. Re-record the pins. Expected: only the rule's lines change, in the three files.
  7. Run `uv run pytest`, `uv run pytest -m slow -k R31` and the complexity count of Global constraints. Expected: all pass but the two tests that wait for C73's approval, the count no higher. Commit with the trailer `Change-list: C73 (component-edges)`.

## As built

Where the build differs from the tasks above; the rulings and their reasons are in the build log.

- **Task 1.** `"workspace": false` on any stack says the components are separate services, and lifts the cycle refusal.
- **Task 2.** One listed call joins every kit Python component. Members run `uv sync --inexact`, since they share one `.venv`. `src/alpha/workspace_notes.py` holds what an update tells the user when a component joins, leaves, moves or is renamed, and `/alpha:update` asks before the first join.
- **Task 3.** `[component_edges]` has the keys `setup`, `check` and `why`: the check runs before the recipe's own structure command, after any ratchet, and setup fetches its tool.
- **Task 4.** `.component-edges.cjs` stands alone, with no `extends`. The duplication check skips clones between two files alpha wrote, which `installed.json` lists under `generated`; a component folder with a glob character is refused.
- **Task 5.** C73 (component-edges) went in approved on 2026-12-22, for the new check file alone. Purge takes the Rust check away and says so.
- **Task 6.** The answers accept only packages a contract can read: on disk, in no excluded folder, importable by one name. The Python rule's rewording waits for a row of its own, C74 (package-rule).

## Known limits

- A package nobody listed isn't checked, nor are dynamic imports, nor a Python test's import of a sibling (Q8 (python-tests)).
- Claude can edit `importlinter.toml` or `.component-edges.cjs`, as it can `.dependency-cruiser.cjs` today; an update keeps the edit until alpha's own version changes, and the review reads it.
- A container build of one Python member needs the root `uv.lock` and its siblings' folders.
