# alpha

[![Claude Code plugin](https://img.shields.io/badge/Claude_Code-plugin-D97757?logo=claude&logoColor=white)](https://code.claude.com/docs/en/plugins)
[![Python recipe](https://img.shields.io/badge/recipe-Python-3776AB?logo=python&logoColor=white)](recipes/python.toml)
[![TypeScript recipe](https://img.shields.io/badge/recipe-TypeScript-3178C6?logo=typescript&logoColor=white)](recipes/typescript.toml)
[![Rust recipe](https://img.shields.io/badge/recipe-Rust-B7410E?logo=rust&logoColor=white)](recipes/rust.toml)
[![Any stack](https://img.shields.io/badge/recipe-any_stack-555)](skills/stack-recipe/SKILL.md)

alpha puts a development process into a project for Claude Code to work
under. One file holds the principles, from *smallest complete change* to
*evidence before "done"*; hooks, CI and a reviewer agent hold every change to
them before it reaches main. alpha writes no app code.

```sh
claude plugin marketplace add vs/alpha
claude plugin install alpha@alpha
```

```text
/alpha:install ~/code/my-app
```

## How work goes

Every task takes one of two tracks, and the same checks hold both.

**Light track: `/alpha:do <task>`.** Claude picks a playbook (investigation,
feature, bug fix, refactoring, perf, prototype, session pickup or pause) and
follows it step by step. For a feature that is a short design in chat, tests
written first and seen failing, the smallest code that passes them, and the
docs in the same commit; a bug fix starts from a reproduction and a test that
fails without the fix. No spec files.

**Full track: `/alpha:brainstorm <task>`**, for work you want thought through
first. It researches the code and how other projects solve the problem, asks
you one question at a time, and writes a spec with a test for each acceptance
check to `docs/alpha/<features|bug-fixes|refactorings|perf>/<date>-<slug>/`.
Once you approve it, `/alpha:plan` writes a plan of test-first tasks and asks
how to build it:

- **Native:** Claude builds each task.
- **Subagents:** a fresh subagent builds each task and another reviews it.
- **Autopilot:** a background orchestrator builds every task and never asks;
  when it's done, your session asks the questions it queued in one round, and
  your answers drive a rework run. `/alpha:autopilot <plan file>` takes a plan
  of your own too.

For native and subagents, it then asks where: a new worktree or this checkout.
`/alpha:execute` builds the plan without stopping to check in, keeps a ledger
it resumes from, writes each call it made for you to `build-log.md`, and runs
the principles review at the plan's checkpoints and at the end.
`alpha status --run` shows how a build is going.

**Decisions live in the docs.** Claude makes a reversible call itself, records
it and says so; it asks first only about product direction or what can't be
undone. What the product does goes in `docs/alpha/specification.md`, how the
work is done in `CONTRIBUTING.md`, an exception to a check in its Exceptions
table, and an accepted review finding in an `Accepts:` commit trailer. There
are no decision records: git history keeps when and why.

## What holds the principles

| When | What is checked |
|---|---|
| Every edit | the file is formatted and linted |
| Claude stops | no secret added; changed source has its tests, or a recorded reason it needs none; mapped docs move with their code; a new dependency is logged with its reason; no migration is edited after the fact; each changed component's types and structure pass |
| Every commit, by anyone | the commit convention, through git's `commit-msg` hook |
| Before main (a push to main, or merging a pull request) | each changed component's full test suite, and the principles reviewer on what changed since its last review |
| CI | every component's checks; secrets, vulnerabilities, typos, Markdown, links, action pins and agent config; and how much of the changed lines the tests cover |

The reviewer's result is a git note on the tree it reviewed, kept in your
clone. Claude may accept a finding it disproves with an `Accepts:` trailer,
but a finding on a risky path needs your `accept F-…`. The hooks block every
habitual way of switching them off except `/alpha:uninstall`.

## Set up a project

- **New project:** `/alpha:install` in an empty folder interviews you, one
  question at a time with a recommended answer, about only what the process
  needs: name, license, components and stacks, tests, docs, CI, releases, git
  and secrets. It writes `CLAUDE.md`, `CONTRIBUTING.md`, `README.md`,
  `docs/alpha/` (principles, specification, dependency log), `.claude/` (hooks,
  the reviewer, skills), `mise.toml` and GitHub CI, plus each component's
  lint, type and test setup. The first commit passes every check.
- **Existing repo:** `/alpha:install` adopts it on `chore/adopt-alpha`. It
  keeps the repo's own tools where they meet the principles, turns each file
  the repo already has into a proposal to merge, and baselines today's
  findings so only new ones fail. A compliance plan in `docs/alpha/adoption.md`
  remains; run `/alpha:install` again to work through it one step at a time.
- **The product:** requirements, architecture, errors, design language, UI,
  accessibility, observability, data, performance and auth start open, with
  the principles they gate off. `/alpha:update <area>` settles one when you
  know it: options with trade-offs, your choice, the section written and its
  principles switched on. `/alpha:update test this exhaustively` adds a
  principle modeled on [how SQLite is tested](https://www.sqlite.org/testing.html),
  and CI then fails a pull request that leaves a changed line or branch
  uncovered.

alpha needs Python 3.11 or newer as `python3`, [uv](https://docs.astral.sh/uv/)
and [pnpm](https://pnpm.io/) for Python and TypeScript components,
[rustup](https://rustup.rs/) for Rust, and [mise](https://mise.jdx.dev/) for
the repository checks. For another stack, alpha drafts a recipe with you and
proves it before it writes anything.

## Keep it current, or remove it

```sh
claude plugin marketplace update alpha
claude plugin update alpha@alpha
```

Then run `/alpha:update` in each project. It merges alpha's newer files into
yours against the version it last wrote, which it keeps in git objects; your
edits stay, and where they overlap alpha's change, the skill merges them with
you. `/alpha:update <request>` adds or changes a component or a setup answer.
A default you override can be kept for your next projects in
`~/.config/alpha/`.

`/alpha:uninstall` switches alpha's hooks off, deleting nothing; `/alpha:install`
switches them back on. `/alpha:purge` removes alpha in one commit and leaves a
project that still builds and tests. Claude runs neither unless you ask.

## Develop

```sh
git clone https://github.com/vs/alpha ~/workspace/alpha
claude --plugin-dir ~/workspace/alpha   # this checkout, for this session only
mise install && mise run check   # Python, uv, the tools; every check
uv run pytest -m slow   # real projects; needs pnpm, mise, cargo, network
```

What alpha does, in full, and how to upgrade a project an alpha before 1.0
set up: [docs/specification.md](docs/specification.md).

## Setup, test and run

### alpha (`./`)

```sh
cd .
uv sync
uv run pytest
bin/alpha --help
```

See [CONTRIBUTING.md](CONTRIBUTING.md) before your first commit.
