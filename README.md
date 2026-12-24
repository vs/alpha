# alpha

[![Claude Code plugin](https://img.shields.io/badge/Claude_Code-plugin-D97757?logo=claude&logoColor=white)](https://code.claude.com/docs/en/plugins)

alpha is a Claude Code plugin that adds a development process to your project: a set of principles, and the hooks, CI and reviewer that check every change against them before it reaches main. It writes no app code.

## Install

```sh
claude plugin marketplace add vs/alpha
claude plugin install alpha@alpha
```

Then `/alpha:install <folder>` interviews you and sets up an empty folder, or adopts an existing repo on the branch `chore/adopt-alpha`. It never overwrites the repo's files; today's problems become a baseline, except formatting, secrets and vulnerabilities, which are fixed. To skip the permission prompts, allow `Bash(<alpha>/bin/alpha *)`.

You need Python 3.11 or newer as `python3`, [mise](https://mise.jdx.dev/), and per stack [uv](https://docs.astral.sh/uv/) (Python), [pnpm](https://pnpm.io/) (TypeScript) or [rustup](https://rustup.rs/) (Rust). For another stack alpha drafts a recipe with you.

## Work

- `/alpha:do <task>`: the light track, straight into the work, tests first, with no spec files.
- `/alpha:brainstorm <task>`: the full track. You approve a spec, then the plan `/alpha:plan` writes; `/alpha:execute` builds it, or `/alpha:autopilot` in the background.
- `/alpha:update <area>` settles a part of the product, such as requirements or performance; `/alpha:model` drafts the requirements and glossary from your code.
- `/alpha:update test this exhaustively` makes CI fail on any untested changed line or branch.

Claude asks before it changes the product's direction or does what can't be undone. A review finding on a risky path waits for your `accept F-<id>`.

## Update or remove

```sh
claude plugin marketplace update alpha
claude plugin update alpha@alpha
```

Each project then asks whether to update, and keeps your edits. `/alpha:hooks-off` switches the hooks off, `/alpha:install` back on. `/alpha:purge` removes alpha in one commit.

## Develop

```sh
mise install && mise run check
claude --plugin-dir .
```

- [Specification](docs/specification.md)
- [Contributing](CONTRIBUTING.md)
- [Known limits](docs/known-limits.md)
