# Components and stacks

## Before you start

`/alpha:install` reads this guide for a new project's or an adoption's interview, and `/alpha:update` when a change revisits this area. `<target>` is their target folder; the answers live in `<target>/.claude/alpha/project.json`. Their rules win over this guide's where they differ. When the user asks to revisit this area outside them, run `/alpha:update` with the request.

## Purpose

Decide which parts the project is made of (a backend, a web frontend, a CLI, an ML pipeline, …), what each is written in, where it lives, and a few plain traits per part. These answers decide which test runner, linter and type checker each part gets, and which principles apply to it. Every later area applies to every component.

Any stack works. The kit has proven recipes for some (`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" recipe list`); for any other stack, the `alpha:stack-recipe` skill drafts a recipe with the user and proves it before this area is done.

## Fields this area settles

- `layout` - `"single"` (one component at the project root) or `"monorepo"` (each component in its own folder).
- `workspace` - optional `true` or `false`, for a monorepo: whether the components of a stack whose recipe has a workspace share it. Leave it out to take `defaults.components.workspace` (on). Today that is Rust, whose components form one Cargo workspace at the repository root, with one `Cargo.lock`, toolchain and `target/`, and Python, whose components form one uv workspace there, with one `uv.lock`, `.venv/` and `.python-version`, once the architecture lists a call between two of them; `false` keeps each a crate or project of its own. For any stack, `false` as saved also says that the project's components are separate services which may call each other over HTTP or a queue, so the architecture area accepts a cycle of calls within one stack; leaving the key out doesn't say so.
- `components_talk` - `true` when components call each other: over HTTP, by messages or shared files, or by importing each other's code.
- `components[].name` - lowercase letters, digits and hyphens, e.g. `api`; also the commit scope.
- `components[].path` - the component's folder relative to the root.
- `components[].kind` - one of `backend`, `frontend`, `cli`, `mobile`, `ml`, `library`, `worker`.
- `components[].stack` - the stack's name, lowercase with hyphens (e.g. `python`, `typescript`, `rust`).
- `components[].traits.has_ui` - it shows a user interface.
- `components[].traits.deployed` - it runs somewhere other than a developer's machine.
- `components[].traits.network_calls` - it calls other services or processes.
- `components[].traits.persisted_data` - it stores data that must survive restarts.
- `components[].traits.ml` - it trains or runs machine-learning models.
- `components[].traits.nontrivial_logic` - it holds real business rules, not just plumbing.
- `components[].run` - optional: the one-line command that starts the component once it has an entry point, e.g. `cargo run -p mentalc -- build`. Leave it out while there is none; the recipe's run command, if it has one, then fills CLAUDE.md and the README, else they say to add it.
- `not_code` - optional list of folders relative to the root that hold files which aren't the project's code (examples, fixtures, reference data, research scripts), e.g. `["examples/report-jobs", "docs/research/*/experiments"]`; `*` matches within one folder name. None may hold a component's folder.
- `areas.components` - `"in_progress"` while you work, `"done"` at the end.

## Questions

Run these with the `alpha:grilling` skill (invoke it with the Skill tool and follow it), as a design tree in rounds. Base recommendations on the value proposition and what the user said about the project.

Round 1:

- **Components** - which parts does the project need? Recommend a list with a name and a kind for each, drawn from what the project must do (e.g. a browser UI needs a `frontend`; an API needs a `backend`). Keep it to the simplest set that does it.

Round 2 (needs the component list):

- **Layout** - with one component, recommend `single`; with more, `monorepo` is required. Rule: `single` means exactly one component, at path `"."`.
- **Stack per component** - recommend `defaults.stacks[kind]`. The user may pick any stack. Say which stacks the kit has proven recipes for (from `recipe list`); for any other, explain in one line that a recipe will be drafted and proven for this project, and that it's less proven.
- **Talk to each other** - ask only when there is more than one component: "Do these components call each other, or import each other's code?" Explain: yes means the architecture area, once settled with `/alpha:update`, lists who calls whom. A call between components of different stacks (e.g. a TypeScript frontend and a Python API) then brings in the "Contracts are the source of truth" principle, so their interface is defined once (e.g. OpenAPI) and checked; components of one stack may import each other without a contract. With one component, set `components_talk` to `false` without asking.

Round 3 (needs the layout):

- **Workspace** - only when a `monorepo` has a Rust component, or two Python components that talk to each other: say in one line that its Rust components form one Cargo workspace at the root (one lockfile, toolchain and build folder, dependencies pinned once), or that its Python components will form one uv workspace (one lockfile, `.venv/` and Python version, each component a package its siblings import as `<slug>_<name>` from `src/`) once the architecture area lists a call between them, and recommend it. Save `"workspace": false` only when the user wants separate crates or projects, through the grilling skill's override protocol (key `components.workspace`).
- **Path per component** - with `single`, the path is `"."` (don't ask). With `monorepo`, recommend the component's name as its folder; folders must not be nested in each other, and none has `*`, `?`, `[` or a backslash in its path.
- **Traits per component** - ask all six for each component in one question, recommending answers from its kind and what the user said. Explain each in one sentence:
  - *Has a UI* - the visual-system and accessibility principles apply once the ui and accessibility areas are settled with `/alpha:update`. (The design language is separate: any project may define one, with or without a UI.)
  - *Deployed* - turns on config from the environment; observability (structured logs) applies once that area is settled.
  - *Makes network calls* - every external call then needs a timeout and a failure path.
  - *Stores data* - once the data area is settled, every schema change must be a migration, reversible where possible.
  - *Machine learning* - adds reproducibility rules for seeds, data versions and experiment configs.
  - *Non-trivial logic* - keeps business rules pure, with side effects at the edges, so they're easy to test.
- **Run command** - for each component with an entry point (a CLI, a server, an app; not a library), ask how it starts, recommending the stack's usual form: `cargo run -p <name>` for a Rust workspace member (`cargo run` for a single crate), `uv run <name>` for a Python script entry point, the `dev` or `start` script for TypeScript. Add the arguments it needs, e.g. `cargo run -p mentalc -- build`. Explain in one line: it goes into CLAUDE.md's and the README's commands, so Claude and people can launch the component; CI never runs it. A component with no entry point yet leaves `run` out without asking again.
- **Not code** - ask whether the repo holds examples, fixtures, reference data or research scripts that aren't the project's code, such as a sample app with deliberate bugs or golden files the tests compare against. Recommend listing each such folder, and every survey candidate that sits in one instead of making it a component. Explain in one line: alpha's hooks don't format, lint or ask for tests and docs there, and the principles review and the duplication and dead-code checks leave those files out, but the secrets scan and the spelling, Markdown and link checks still read them. A folder inside a component of the same stack also needs that tool's own exclude (e.g. ruff's `extend-exclude`) for CI. With nothing to list, leave `not_code` out without asking again.

When a stack differs from `defaults.stacks[kind]`, follow the grilling skill's override protocol (key `stacks.<kind>`, e.g. `stacks.backend`).

## Writing the answers

Save every change with one call, the JSON object on one line in single quotes (write each `'` inside it as `'\''`):

`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" answers write <target> --json '{"areas": {…every area, with "components": "in_progress"…}}'`

Each top-level key you send replaces that key in project.json; the others stay as they are. So always send `areas` whole, with the entries you aren't changing kept. Never edit project.json directly.

1. Read `<target>/.claude/alpha/project.json`.
2. When you start asking, save `areas` with `components` set to `"in_progress"`.
3. When the user confirms the area, save `layout`, `components_talk` and the `components` list, plus `"workspace": false` only when the user declined the workspace, and `not_code` when the user listed folders. Each component is `{"name", "path", "kind", "stack", "traits": {"has_ui", "deployed", "network_calls", "persisted_data", "ml", "nontrivial_logic"}}`, with every trait `true` or `false`, plus `"run"` for a component that has a run command. Keep the exact field names.
4. For each stack that `recipe list` doesn't name, invoke `alpha:stack-recipe` with the Skill tool for it before marking the area done.
5. In the same call as step 3 (or after the recipes are proven), save `areas` with `components` set to `"done"`.

## Check

Run:

`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" answers check <target>/.claude/alpha/project.json --area components`

It prints `ok`, or one problem with its fix. Fix project.json (ask the user when the fix needs a decision) and re-run until it prints `ok`.
