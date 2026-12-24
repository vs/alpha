# alpha

alpha is a Claude Code plugin that installs a development process into a project. What it does: [docs/specification.md](docs/specification.md).

## This repo

- `bin/alpha --help` lists the CLI's commands.
- `uv run pytest -m slow` bootstraps real projects.
- `claude plugin validate .claude-plugin/marketplace.json` checks the manifests.
- `ALPHA_SOURCE` points alpha at another checkout, whose recipe wins. `ALPHA_CONFIG_DIR` moves the user layer from `~/.config/alpha/`, where the kit's recipe wins.
- Re-record `tests/fixtures/baseline-output/` when a pinned tool's version changes.

## Principles

- **Simplest sufficient architecture**: As simple as possible, as complex as the problem requires.
- **Fail fast, fail helpfully**: Detect errors early. Each message names the problem and how to proceed.
- **Tests are as important as the core**: Tests trace back to acceptance checks. Risky logic gets one good test that fails when it breaks; a trivial change may go without one, with the reason recorded.
- **Docs move with the code**: A change to public behavior updates the docs in the same change.
- **Build and hosting are decided up front**: Both are runnable in CI.
- **Validate at the edges, trust the inside**: Parse external input into typed data once, at the boundary. Each cast or runtime check inside names the boundary or invariant it serves.
- **Strict types**: TypeScript `strict`, Python type-checked in strict mode.
- **Logic in the middle, side effects at the edges**: Business logic is pure; side effects live at the edges.
- **No dead code**: No commented-out code, no speculative options.
- **Code over comments**: A comment says only what the code can't: a license, an outside constraint, a public API's contract, an issue link, or `shortcut: <the limit>, <when to upgrade>`. Fix unclear code by renaming, extracting or retyping it.
- **Generated files come from their source**: Change the source and rerun the generator, never edit by hand.
- **One vocabulary**: A glossary, and consistent names across code, docs, and UI.
- **One command each to set up, test, and run**: Per component, on a fresh machine.
- **Reproducible**: Pinned dependencies and lockfiles. For ML: seeds, data versions, recorded experiment configs.
- **Every external call has a timeout and a failure path**: Retry only what is safe to repeat.
- **No secrets in the repo**: Secrets come from the environment or a secret store.
- **Every new dependency has a recorded reason**: Log the reason and pin the version.
- **Clean, readable history**: Each commit is one logical change with only its files, passes checks on its own, and says why.
- **Evidence before "done"**: No claim of success without running the check that shows it.
- **Never weaken a check to pass it**: No skipped tests, loosened lint, catch-all handlers or mocking the thing under test; upgrade an outdated dependency, don't work around it. An exception first gets a row in CONTRIBUTING.md's Exceptions table that names the path, the rule and why.
- **Stay in scope**: No drive-by refactors of code the task doesn't touch.
- **Subtract before you add**: First remove what's dead in the code you touch. A new internal API replaces the old one in the same change, with no compatibility layer.
- **Smallest complete change**: Take the first that fully works: no change, existing code, the standard library or platform, an installed dependency, one readable line, new code. No new dependency for a few lines, and no abstraction, option or config nobody asked for. Never cut validation at trust boundaries, data-loss handling, security, accessibility or what the user asked for.
- **Scope before writing**: First list every place the change must reach (callers, tests, fixtures, config, exports) and what it could break for users, then finish all of it.
- **Fix bugs at the root**: Check every caller, then fix the cause once, in the shared code. Moved code keeps its error handling and validation.
- **Lean structure**: Merge near-copies that must change together. Split a function by job, never by line count. Between equals, the one correct on edge cases wins.
- **Never block on the human**: On reversible work, choose, write it into the docs and say what you chose. Ask first only about product direction or what can't be undone (rewriting main, deploys, deleting data, messages to people).
- **Definition of done**: Tests, types and lint pass, docs are updated, the work is committed, and it is reviewed before main.

`docs/alpha/principles.toml` holds their parameters and overrides.

## Working rules

- Read the parts of docs/alpha/specification.md and CONTRIBUTING.md that bear on a change before making it.
- Record decisions by the decision skill; what the product does and a changed principle need the user's yes.
- Read a file in full before editing it. Look up a dependency's API in its source or types.
- Ask before removing code or behavior that looks intentional.
- Stage only your own files, by path; never stash or reset others' changes.
- Run `/alpha:hooks-off` or `/alpha:purge` only when the user asks.
- Before a push to main or a merge, run `python3 .claude/alpha/hooks/stop_checks.py tests`, then `python3 .claude/alpha/hooks/review.py parts` and one principles-reviewer per part it lists (`Review part 2 of 3.`).
- A code generator gets a `generate` task in `mise.toml`, in the `ci` task's `depends`.
- A scanner ignore needs a reason and a review date.

## Communication

- Answer a question before acting on it.
- On feedback or a review, say first whether you agree, then what you changed.
- Be concise: plain technical prose, no filler, no emojis; define jargon.
- Explain a problem or design as the problem, an example, then the solution.
- End a report of finished work with what you skipped and any risk.

## Stack rules

### alpha-python (alpha)

- **alpha-python:uv-for-dependencies**: Add and remove dependencies with `uv add` and `uv remove`, never by editing the dependency lists in `pyproject.toml` or with `pip`.
- **alpha-python:typed-boundaries**: Parse external input (JSON, files, environment, requests) into dataclasses or typed models at the boundary; don't pass `dict[str, Any]` inward.
- **alpha-python:import-contracts**: Once a component has more than one package, add import-linter contracts for the layers the architecture in `docs/alpha/specification.md` names, and add `lint-imports` to its `structure` command.

## Commands

### alpha (alpha-python, `./`)

| Step | Command |
|---|---|
| setup | `uv sync` |
| test | `uv run pytest` |
| lint | `uv run ruff check --extend-exclude .claude` |
| format | `uv run ruff format --extend-exclude .claude` |
| format_check | `uv run ruff format --check --extend-exclude .claude` |
| typecheck | `uv run pyright` |
| structure | `uv run deptry . --extend-exclude .claude` |
| run | `bin/alpha <command>` (`bin/alpha --help` lists them) |

Run every check: `mise run check`.

## Commits

Follow the commit skill (`.claude/skills/commit/SKILL.md`). Work on a branch and open a pull request into main.

## Docs

- [Principles](docs/alpha/principles.toml)
- [Specification](docs/alpha/specification.md)
- [Contributing](CONTRIBUTING.md)
- [Dependencies](docs/alpha/dependencies.md)
- [Glossary](docs/alpha/glossary.md)
- [Compliance plan](docs/alpha/adoption.md)
