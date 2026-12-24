# Contributing

## Working with alpha

`README.md` lists the `/alpha:` commands.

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

- alpha-python: the stack's own toolchain; `CLAUDE.md` lists its commands.

## Checks

```sh
mise install
mise run check
```

`mise run check` runs every component's checks and the repository checks below, but for those that run only weekly.

In `docs/alpha/principles.toml`, `ci:<check>` names a row; `ci:tree` is CI failing when the checks changed the tree, `ci:diff-coverage` when tests cover too few of a pull request's changed lines.

| Check | What it checks | Runs |
|---|---|---|
| actions | Workflows | PR, Stop |
| secrets | Secrets | PR |
| vulns | Locked dependencies | PR, weekly |
| typos | Spelling | PR, Stop |
| markdown | Markdown style | PR, Stop |
| links | Relative links | PR, Stop |
| links-online | Other links | weekly |
| agent-config | CLAUDE.md, .claude/ | PR, Stop |
| consistency | Docs match the code | PR, Stop |
| duplication | Copied code | PR |
| dead-code | Unused Python | PR |
| review-dates | Scanner ignores' dates | PR, weekly |
| toolchain | Newer tool releases | weekly |
| registry | Newer releases in `registry/actions.toml` | weekly |

## Commit convention

Conventional commits: `type(scope): description`.

- Types: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `build`, `chore`, `perf`, `ci`, `revert`
- Scopes: `alpha`, `hooks`, `recipes`, `defaults`, `spec`, or another area the commit touches
- Description: at most 50 characters, imperative, capitalized, no trailing period; body lines wrap at 72.

## Testing

| Component | Levels |
|---|---|
| alpha | unit, integration, end-to-end |

Tests live in `tests/<level>/`. One that covers an acceptance check is named for its requirement: `test_R1_<words>` in Python, `test_r1_<words>` in Rust, a title that starts with `R1` and a space in TypeScript.

The default run downloads Python 3.9 and 3.11. The slow tests need uv, pnpm, mise, cargo and the network.

## Documentation

alpha's docs live in `docs/alpha/`. User-facing documentation lives in README.md.

| When these change | Update |
|---|---|
| `src/alpha/cli.py`, `bin/alpha` | `docs/specification.md` |

The Stop hook blocks a change to these paths without its docs.

## Branching

Short-lived branches merged into main through pull requests. Rebase on main into small, ordered commits and push with --force-with-lease; the hooks block a plain --force and any rewrite of main.

## Build, CI and hosting

### CI

GitHub Actions runs `.github/workflows/ci.yml` on every push to main and every pull request, one job per component.

A `slow` job runs `uv run pytest -m slow`. A pull request that changes only `docs/alpha/`, `.claude/` or the root docs runs only the `repo` job.

### Artifacts and hosting

| Component | Artifact | Hosting |
|---|---|---|
| alpha | other | - |

### Environments

None: nothing is deployed.

## Releases

Semantic versioning (MAJOR.MINOR.PATCH): a breaking change bumps MAJOR, a new feature MINOR, a fix PATCH.

One version for the whole repository.

### Cutting a release

Bump the version in pyproject.toml, src/alpha/__init__.py and .claude-plugin/plugin.json, run uv lock and bin/alpha update ., all in one "chore: Release X.Y.Z" pull request. Once merged, tag vX.Y.Z on main and publish the GitHub release "alpha X.Y.Z" with its notes.

## Security

### Secrets

Locally, secrets live in `.env` files, which git ignores.

### Protected paths

Claude can't edit these; lockfiles change only through the package manager.

- `**/.env`
- `**/.env.*`
- `**/*.pem`
- `**/*.key`
- `uv.lock`

## Exceptions

A check skipped or loosened in one place needs a row here; the checks look for it.

| Path | Check | Reason |
|---|---|---|
| `src/alpha/cli.py` | ruff PLC0415 | `alpha.github` would cost every command 14 of its 200 ms. |
| `src/alpha/status.py` | ruff PLC0415 | `alpha.answers` would cost every session start 30 of its 200 ms. |
| `project-files/hooks/*.py` | ruff PLC0415 | `tomllib` needs Python 3.11; `review.py`'s imports would cost every command 11 ms. |
| `project-files/hooks/_common.py` | ruff UP036 | The hooks run on whatever `python3` a machine has. |
| `defaults/defaults.toml` | `consistency/dead-citation` | It cites a page alpha writes in other projects. |
| `tests/fixtures/**` | `consistency/dead-citation` | They cite files of example projects. |
| `tests/**` | ruff PLR0913, ruff PLR0915 | Fixtures and case values are arguments; a long scenario is one story. |
