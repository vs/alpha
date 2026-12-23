# alpha

[![Claude Code plugin](https://img.shields.io/badge/Claude_Code-plugin-D97757?logo=claude&logoColor=white)](https://code.claude.com/docs/en/plugins)
[![Python recipe](https://img.shields.io/badge/recipe-Python-3776AB?logo=python&logoColor=white)](recipes/python.toml)
[![TypeScript recipe](https://img.shields.io/badge/recipe-TypeScript-3178C6?logo=typescript&logoColor=white)](recipes/typescript.toml)
[![Rust recipe](https://img.shields.io/badge/recipe-Rust-B7410E?logo=rust&logoColor=white)](recipes/rust.toml)
[![Any stack](https://img.shields.io/badge/recipe-any_stack-555)](skills/stack-recipe/SKILL.md)

alpha is a Claude Code plugin that adds a development process to your
project. The process is built on a set of principles, such as "make the
smallest complete change" and "show evidence before you say it's done". They
all live in one file. Hooks, CI and a reviewer agent check every change
against them before it reaches main. alpha doesn't write your app's code.

```sh
claude plugin marketplace add vs/alpha
claude plugin install alpha@alpha
```

```text
/alpha:install ~/code/my-app
```

## How work goes

There are two ways to give Claude a task. The same checks apply to both.

### Light track: `/alpha:do <task>`

Claude goes straight into the work, with no spec files. It picks a playbook
for the task and follows it step by step. The playbooks are investigation,
feature, bug fix, refactoring, perf, prototype, session pickup and pause.

For a feature, Claude first describes a short design in chat. It writes the
tests and checks that they fail. Then it writes the smallest code that makes
them pass, and updates the docs in the same commit. A bug fix starts by
reproducing the bug, with a test that fails until the fix is in.

### Full track: `/alpha:brainstorm <task>`

Use this when you want to think the work through first. Claude studies the
code and how other projects solve the problem. It asks you one question at a
time. Then it writes a spec with a test for each acceptance check, in
`docs/alpha/<features|bug-fixes|refactorings|perf>/<date>-<slug>/`.

After you approve the spec, `/alpha:plan` writes a plan in which every task
starts with its tests. Then it asks how to build it:

- Native: Claude builds each task itself.
- Subagents: a new subagent builds each task, and another one reviews it.
- Autopilot: an agent builds every task in the background and never stops to
  ask. It saves its questions, and your session asks them all at once when it
  finishes. Your answers start a round of fixes. `/alpha:autopilot <plan file>`
  also works with a plan you wrote yourself.

For native and subagents, Claude then asks where to build: in a new worktree
or in your current checkout. `/alpha:execute` builds the plan without stopping
to check with you. It keeps a log, so it can resume after a break. It writes
each choice it made for you to `build-log.md`. A choice that departs from a
principle, a stack rule or a rule a principle cites keeps the principle in the
build and asks you for the override it would need. It runs the principles
review at the plan's checkpoints and again at the end. `alpha status --build`
shows how a build is going.

### Where decisions go

Claude makes choices that can be undone on its own, writes them down and tells
you. It asks you first only about the product's direction, or about steps that
can't be undone. Each decision goes where it applies:

- What the product does: `docs/alpha/specification.md`.
- How the work is done: `CONTRIBUTING.md`.
- An exception to a check: the Exceptions table in `CONTRIBUTING.md`.
- A review finding that turned out wrong: an `Accepts:` line in the commit
  message.

There are no separate decision records. Git history shows when and why each
change was made.

## What checks the principles

| When | What is checked |
|---|---|
| After every edit | The file is formatted and linted. |
| When Claude stops | No secret was added. Changed code has tests, or a written reason why it needs none. The docs that cover changed code were updated with it. Each new dependency has a written reason. No database migration was changed after the fact. Each changed component passes its type and structure checks. The docs still match the code: each Exceptions row in `CONTRIBUTING.md` has its file and the opt-out it excuses, each opt-out in the code has a row, and each claim of what enforces a rule, each docs map entry and each `docs/` path a file cites names something that exists; no word a glossary term avoids is used, each requirement id cited names a requirement the specification has, and each requirement has a test naming it (the `consistency` check). |
| When Claude asks you something or stops | Each requirement, ruling, question, task and finding it names by its id carries its name, such as `R9 (render-base)`. |
| Every commit, by anyone | The commit message follows the project's convention. Git's `commit-msg` hook checks it. |
| Before main (a push to main, or merging a pull request) | Each changed component runs its full test suite. The principles reviewer reads what changed since its last review, the project rules its principles cite by ID (`(G6, G7)`), the `shortcut:` notes the change adds, the functions whose complexity findings it adds or removes, the opt-outs and Exceptions rows it adds, the new public names no glossary term lists as its code, and the blocks of code it copies. A change over 1,500 diff lines is reviewed in parts, one reviewer each, and counts as reviewed once every part's report is recorded. |
| In CI | Every component's checks. Secrets, vulnerabilities, typos, Markdown, links, pinned actions, agent config and the consistency of the docs with the code. How much of the changed lines the tests cover. A pull request adds no copied block of code, and Python code has no unused function or code that never runs. |

The reviewer saves its result as a git note on the code it reviewed. The note
stays in your local clone. When Claude can show that a finding is wrong, it can
accept the finding with an `Accepts:` line. A finding on a risky path needs
you instead: you reply `accept F-…`. The hooks block the usual ways of
switching them off. The only way is `/alpha:hooks-off`.

Each project also gets a consistency reviewer. It reads the whole specification
and glossary for passages that contradict each other. Claude runs it in a
full-track build and in `/audit`, when either document changed since its last
run, or when you ask for it. A finding counts only with a quote from both places
and a second reviewer's yes, and it never blocks a merge.

## Set up a project

### New project

Run `/alpha:install` in an empty folder. Claude interviews you one question at
a time and recommends an answer for each. It asks only what the process needs:
name, license, components and stacks, tests, docs, CI, releases, git and
secrets.

Then it writes `CLAUDE.md`, `CONTRIBUTING.md` and `README.md`. It puts the
principles, the specification and the dependency log in `docs/alpha/`, and
hooks, the reviewer and skills in `.claude/`. It adds `mise.toml`, GitHub CI,
and lint, type and test setup for each component. The first commit passes
every check.

### Existing repo

Run `/alpha:install` in the repo. alpha works on a new branch,
`chore/adopt-alpha`. It keeps the repo's own tools when they meet the
principles. It never overwrites a file the repo already has: it writes a
proposal for you to merge. It records the problems the repo's checks find
today as a baseline, so only new problems fail the checks. Formatting,
secrets and known vulnerabilities get no baseline. Formatting is fixed once,
in one commit. A secret or vulnerability is fixed, or gets an exception with a
reason. alpha also writes a plan for the rest in
`docs/alpha/adoption.md`. Run `/alpha:install` again to work through it one
step at a time.

### The product

Some parts of the product start open: requirements, architecture, errors,
design language, UI, accessibility, observability, data, performance and auth.
The principles that depend on them stay off for now. When you know an area,
run `/alpha:update <area>`. Claude shows you a few options with their
trade-offs, and you pick one. It then writes that part of the spec and
switches its principles on.

When the project already has code or docs, run `/alpha:model`. Claude drafts the
requirements, the component map and the glossary from them, and shows the file
and line each item comes from. It saves only what you confirm. An adoption offers
the same draft.

For code that must not fail, run `/alpha:update test this exhaustively`. It
adds a principle based on [how SQLite is tested](https://www.sqlite.org/testing.html).
CI then fails any pull request that leaves a changed line or branch untested.

### What you need

alpha needs Python 3.11 or newer, run as `python3`. Python components also
need [uv](https://docs.astral.sh/uv/), TypeScript ones need
[pnpm](https://pnpm.io/), and Rust ones need [rustup](https://rustup.rs/).
[mise](https://mise.jdx.dev/) runs the repository checks. For any other stack,
alpha drafts a recipe with you and tests it before it writes anything.

## Update or remove alpha

```sh
claude plugin marketplace update alpha
claude plugin update alpha@alpha
```

The next session in each project notices it is behind and Claude asks whether
to update it; say yes, or run `/alpha:update` yourself. It merges alpha's newer
files into yours. alpha keeps a copy of what it last wrote in git, so it can
tell your edits from its own. Your edits stay. Where they overlap with alpha's
changes, Claude merges them with you.

`/alpha:update <request>` adds or changes a component or a setup answer. When
you change a default, alpha can save it in `~/.config/alpha/` for your next
projects.

`/alpha:hooks-off` switches alpha's hooks off and deletes nothing.
`/alpha:install` switches them back on. `/alpha:purge` removes alpha in one
commit: the project still builds and tests afterwards, and the task folders in
`docs/alpha/` stay. Claude runs these two only when you ask.

## Develop

```sh
git clone https://github.com/vs/alpha ~/workspace/alpha
claude --plugin-dir ~/workspace/alpha   # this checkout, for this session only
mise install && mise run check   # Python, uv, the tools; every check
uv run pytest -m slow   # real projects; needs pnpm, mise, cargo, network
```

[docs/specification.md](docs/specification.md) describes what alpha does in
full.

## Setup, test and run

### alpha (`./`)

```sh
cd .
uv sync
uv run pytest
bin/alpha --help
```

See [CONTRIBUTING.md](CONTRIBUTING.md) before your first commit.
