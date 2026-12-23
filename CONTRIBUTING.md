# Contributing

## Working with alpha

- `/alpha:install` adopted this repo on `chore/adopt-alpha`; run again, it carries out the next step of `docs/alpha/adoption.md` while one is left.
- `/alpha:update [request]` keeps it current: with no request it brings alpha's files to the installed kit; with one it adds or changes a component or a setup answer, or settles a product area (`/alpha:update performance`).
- `/alpha:do <task>` works a task on the light track: by a playbook, straight into the work, with no spec files.
- `/alpha:brainstorm <task>` starts the full track: research and a design spec the user approves, then `/alpha:plan` writes the plan and `/alpha:execute` builds it and runs the principles review, or `/alpha:autopilot` builds it in the background and asks its questions at the end.
- `/alpha:hooks-off` switches alpha's hooks off and `/alpha:install` switches them back on; `/alpha:purge` removes alpha in one commit.

## One-time setup

```sh
git config core.hooksPath .claude/alpha/githooks
```

Then set up each component:

- `alpha`: `cd . && uv sync`

## Components

Layout: single.

| Name | Path | Kind | Stack | Traits |
|---|---|---|---|---|
| alpha | . | cli | alpha-python | network_calls, nontrivial_logic |

Components do not communicate with each other.

### Tool choices

- alpha-python: the stack's own toolchain. Commands: `uv sync`, `uv run pytest`, `uv run ruff check --extend-exclude .claude`, `uv run ruff format --extend-exclude .claude`, `uv run ruff format --check --extend-exclude .claude`, `uv run pyright`, `uv run deptry . --extend-exclude .claude` (less proven: recipe drafted for this project)

## Checks

```sh
mise install
mise run check
```

`mise install` installs the pinned tools; `mise run check` runs every component's checks and the repository checks below, the same as CI.

The principles in `docs/alpha/principles.toml` name them in `checked_by` as `ci:<name>`: a name in the table is that check, and `ci:tree` is when every CI job ends by checking that the checks left the tree unchanged; `ci:diff-coverage` is when a pull request's job fails when its tests cover less of the changed lines than `testing.diff_coverage`.

| Check | What it checks | Runs |
|---|---|---|
| actions | GitHub Actions workflows (jactionlint) | pull request, at Stop |
| secrets | Secrets in the working tree (betterleaks) | pull request |
| vulns | Known vulnerabilities in locked dependencies (osv-scanner) | pull request, weekly |
| typos | Spelling in code and docs (typos) | pull request, at Stop |
| markdown | Markdown style (rumdl) | pull request, at Stop |
| links | Relative links in docs resolve (lychee) | pull request, at Stop |
| links-online | Links to other sites still work (lychee) | weekly |
| agent-config | CLAUDE.md and .claude/ configuration (agnix) | pull request, at Stop |
| consistency | Exceptions rows, opt-outs, claimed enforcement, the docs map, citations, the glossary's words and requirement ids match the code | pull request, at Stop |
| duplication | A pull request adds no copy of a block of code (jscpd) | pull request |
| dead-code | No unused Python function, no code that never runs (vulture) | pull request |
| review-dates | Scanner ignores past their review date | pull request, weekly |
| toolchain | Pinned tools that have a newer release | weekly |
| registry | Actions in `registry/actions.toml`, which Dependabot can't see, that have a release past the update cooldown (`alpha registry outdated`) | weekly |

## Commit convention

Conventional commits: `type(scope): description`.

- Types: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `build`, `chore`, `perf`, `ci`, `revert`
- Scopes: `alpha`, `hooks`, `recipes`, `defaults`, `spec`, or another area the commit touches
- The description is at most 50 characters, imperative, capitalized, with no trailing period.
- Body lines wrap at 72 characters.

## Testing

| Component | Levels |
|---|---|
| alpha | unit, integration, end-to-end |

Put each level's tests under `tests/<level>/` in the component.

The default run (`uv run pytest`) also checks the CLI on Python 3.11, alpha's minimum, and the version guard on 3.9: uv downloads those interpreters the first time, so that run needs the network once. No test skips when a tool is missing: the slow tests need uv, pnpm, mise and cargo, and fail without them.

A test that covers an acceptance check is named for its requirement: `test_R1_<words>` in Python, `test_r1_<words>` in Rust, a title that starts with `R1` and a space in TypeScript, so each check in docs/specification.md traces to a test.

## Documentation

alpha's docs (the specification, the principles, the dependency log) live in `docs/alpha/`. User-facing documentation lives in README.md.

| When these change | Update |
|---|---|
| `src/alpha/cli.py`, `bin/alpha` | `docs/specification.md` |

The Stop hook blocks a change to these paths that leaves the docs untouched.

## Branching

Feature branches: short-lived branches merged into main through pull requests, each leaving the checks green. Before opening a pull request, rebase the branch on main into small, ordered commits and push it with --force-with-lease; the hooks block a plain --force and any rewrite of main.

Claude runs the principles reviewer and each changed component's full test suite before its work reaches main: a push to main, or merging a pull request. People can push by hand.

## Build, CI and hosting

### CI

GitHub Actions runs `.github/workflows/ci.yml` on every push to main and every pull request: one job per component, running its checks in order.

| Component | Checks |
|---|---|
| alpha | `uv sync`, `uv run ruff format --check --extend-exclude .claude`, `uv run ruff check --extend-exclude .claude`, `uv run pyright`, `uv run deptry . --extend-exclude .claude`, `uv run pytest` |

A `slow` job also runs `uv run pytest -m slow`: the end-to-end tests the default run leaves out, which bootstrap real projects with uv, pnpm, mise and cargo and need the network.

A pull request that changes only docs and this repo's own install (`docs/alpha/`, `.claude/`, `README.md`, `CLAUDE.md`, `CONTRIBUTING.md`) runs only the `repo` job, which checks them; a `changes` job decides, and a push to main always runs every job.

### Artifacts and hosting

| Component | Artifact | Hosting |
|---|---|---|
| alpha | other | - |

### Environments

None: nothing is deployed.

Hosting is decided and documented here; alpha creates no cloud resources and no deploy jobs.

## Releases

Semantic versioning (MAJOR.MINOR.PATCH): a breaking change bumps MAJOR, a new feature MINOR, a fix PATCH.

One version for the whole repository.

Changes are written up in the GitHub release notes for each version.

### Cutting a release

Bump the version in pyproject.toml, src/alpha/__init__.py and .claude-plugin/plugin.json (then uv lock), and run bin/alpha update . from this checkout, which is the new kit, so this repo records the new kit_version in the same "chore: Release X.Y.Z" pull request; after it merges, tag vX.Y.Z on main and publish a GitHub release titled "alpha X.Y.Z" with the notes. Users get it with claude plugin marketplace update alpha, then claude plugin update alpha@alpha.

## Security

### Secrets

Nothing is deployed.

Locally, secrets live in `.env` files, which git ignores; never commit them. Claude can't edit them, and the Stop hook blocks a change that adds a secret to the repository.

### Protected paths

Claude can't edit these. Lockfiles change only through the package manager; change the others by hand.

- `**/.env`
- `**/.env.*`
- `**/*.pem`
- `**/*.key`
- `uv.lock`

## Exceptions

A check skipped or loosened in one place, or a baseline loosened, needs a row here naming the path and the check, with the reason; the checks look for it.

| Path | Check | Reason |
|---|---|---|
| `src/alpha/cli.py` | ruff PLC0415 (import outside the top level) | `registry outdated` imports `alpha.github` only when it runs: its urllib, ssl and http.client imports cost about 14 ms, and every other command would pay it against the 200 ms startup budget `tests/end-to-end/test_cli.py::test_R50_startup_budget_bin_alpha_help_under_200_ms` holds. |
| `src/alpha/status.py` | ruff PLC0415 (import outside the top level) | `status` imports `alpha.answers` only to name an adopted repo's next step: with its recipes, core areas and CI rendering it costs about 30 ms, which `alpha session-start` would pay before every session against the 200 ms startup budget `tests/end-to-end/test_cli.py::test_R50_startup_budget_session_start_under_200_ms` holds. |
| `project-files/hooks/*.py` | ruff PLC0415 (import outside the top level) | The hooks run on whatever `python3` a project's machine has, and `tomllib` is missing before 3.11: each hook imports it inside the function that reads TOML, which runs only after the version check (`_common.python_problem`) has told the user how to install a newer Python, instead of crashing at import. `review.py` imports `additions` and `complexity` inside `_change_facts`, their only user: `guard_bash.py` imports `review.py` on every Bash call, which would pay about 11 ms for them. |
| `project-files/hooks/_common.py` | ruff UP036 (version block outdated for the target) | `python_problem` checks `sys.version_info >= (3, 11)` because the hooks run on whatever `python3` a project's machine has, which may be older than the 3.11 `pyproject.toml` requires; ruff judges it by that minimum and calls the check dead. |
| `defaults/defaults.toml` | `consistency/dead-citation` | The design-language principle cites `docs/alpha/design-language.md`, the page alpha writes in a project that settles its design language, not a file of this repo. |
| `tests/fixtures/**` | `consistency/dead-citation` | Answers and tool output of example projects, whose `docs/…` paths are files of those projects, not of this repo. |
| `tests/**` | ruff PLR0913 (more than 5 arguments), ruff PLR0915 (more than 50 statements) | A parametrized test takes each fixture and each case value as an argument, a helper takes each field of a hook call the same way, and a long scenario is one story whose steps each need the state the last one left: a bundle of arguments or a split would only hide what the test checks. C901 (complexity) holds in the tests too. |
