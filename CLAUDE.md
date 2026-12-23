# alpha

alpha is a Claude Code plugin that puts a development process into a project: principles, docs, Claude Code and git hooks, CI and test wiring, with no app code. `/alpha:install` sets up a new project in an empty folder, adopts an existing repo on `chore/adopt-alpha` with baselines for its legacy findings and a compliance plan, or switches the hooks back on. What it does: [docs/specification.md](docs/specification.md).

## Dev commands

- `mise install`, then `mise run check`: every check the kit runs on itself: the repository checks CI runs (`mise run ci`: secrets, vulnerabilities, typos, Markdown, links, agent config, consistency, duplication, dead code, action pins, review dates; the vulnerability scan needs the network), then the component's format, lint, types, deptry and tests.
- `uv run pytest`, `uv run ruff check`, `uv run ruff format`, `uv run pyright`.
- `bin/alpha status <folder>`: the folder's state, which `/alpha:install` routes on (empty, interview, existing, adopting, uncommitted, not-a-repo, hooks-off, installed). `bin/alpha status [<folder>] --build [<slug>]`: how a full-track build is going (tasks, current task and its age, last commit, heartbeat, running agents, scratch folder, open questions, rulings for the user, blocked tasks) and whether it is `live`, `stopped`, `finished` or `interrupted`.
- `bin/alpha session-start <folder>`: what the plugin's SessionStart hook prints for a project behind or ahead of the plugin (a `systemMessage` for the user and an `additionalContext` for Claude, as JSON), or nothing. A behind project gets a question before the first request; one whose update waits on `chore/update-alpha` gets that branch named instead.
- `bin/alpha update-branch <folder>`: where `/alpha:update` commits (`here`, or `new`/`renew` `chore/update-alpha` from main, printed as `new <main>` or `renew <main>`), refusing what would bury work: a detached HEAD, that branch in another worktree or waiting unmerged, no local main branch, uncommitted changes to tracked files. It changes no branch, file or ref.
- `bin/alpha build clean <folder> <slug> [--scratch]`: removes a finished build's ledger folder and scratch with its check trees, and the worktree's agent records and heartbeat once no other ledger there needs them; other notes, the worktree and its branch stay. `--scratch` removes only the check trees and scratch, keeping the ledger, reports, heartbeat and agent records, so a running build frees its disk.
- `bin/alpha build record <folder> <slug>`: appends one line, read from stdin, to that build's ledger: checks its form and that each task, ruling and question in it carries its name, prefixes the UTC time, numbers a ruling and moves the heartbeat; prints the stored line.
- `bin/alpha plan check <folder>`: the plan skill's mechanical self-review: every task has a name, every `change`/`test` path in a task's Files exists or an earlier task creates it, every `create` path is new, every `Task <N>` names a task the plan has, consumed names come from earlier tasks that produce them, no checkpoint follows the last task, and every task's commit subject passes the project's commit-msg hook.
- `bin/alpha apply <folder> [--dry-run]`, then `bin/alpha bootstrap <folder> [--component …] [--capture-baselines]` and `bin/alpha commit <folder> [--body …] [--trailer …]`: writes alpha's files from finished answers (`answers check` first; `answers write <target> --json '…'` saves an area). On an empty folder it sets up a new project; on an existing repo it adopts it on `chore/adopt-alpha`, where every file the repo already has becomes a proposal, except hooks and checks an older alpha left, which are replaced; both commit in groups. On an installed project it is `bin/alpha update <project> [--dry-run]`, committed as one commit with `bin/alpha commit <project> --body '<why>'`. Changes merge three ways against the render alpha last committed, kept in git (commits under `refs/alpha/rendered`, named by notes under `refs/notes/alpha-rendered`), never in alpha's records under `.claude/alpha/`; alpha's own files (hooks, checks, the git hook, the copied agents and skills) are always replaced.
- `bin/alpha hooks off <project>` and `bin/alpha hooks on <project>`: switch alpha's hooks off and back on, deleting no file and committing nothing. Off takes alpha's entries out of `.claude/settings.json` and unsets `core.hooksPath`, or in chain mode moves the call between `# alpha:begin` and `# alpha:end` out of the hook manager's commit-msg file into `.claude/alpha/state/chain.json`; on restores the hooks table as it was when nothing changed since, else merges alpha's entries back.
- `bin/alpha purge <project> [--trailer …]`: alpha out of a project in one commit (`chore: Remove alpha`). It plans everything in memory, refuses while a file it would touch has uncommitted changes, switches the hooks off, deletes `.claude/alpha/`, the files alpha rendered in `docs/alpha/` and alpha's agents and skills (never a path in `preexisting` of `.claude/alpha/installed.json` outside `.claude/alpha/`'s `hooks/`, `checks/` and `githooks/`, nor a task folder or another file of the user's in `docs/alpha/`), removes only what points at them from the kept files alpha wrote, maps ratcheted commands back to plain ones, and drops alpha's refs and notes. A kept file it can't clean stops it before anything is written.
- `bin/alpha recipe list|check|try|save`, `bin/alpha registry list|show|stale|outdated` and `bin/alpha defaults show|set`: the kit's stacks and drafted recipes (a drafted recipe's proof lives in `.claude/alpha/state/proofs.json`), the reviewed tool registry (`stale` names tools not reviewed in 180 days; `outdated` names the actions in `registry/actions.toml` with a release past the update cooldown, which Dependabot can't see; `mise run check:registry` runs it weekly) and the merged defaults.
- `bin/alpha adopt survey <repo> [--save]`: what an existing repo already has, in facts (`--save` keeps it in `.claude/alpha/adoption.json`), leaving out the `not_code` folders an interview saved: candidate components from the recipes' `[detect]` markers, the files `defaults/survey.toml` names, branch, clean tree and commit convention. An adopted recipe (`"adopted": true`, optionally `"extends": "<kit stack>"`) runs the repo's own tools; `alpha recipe try` proves it on a throwaway worktree of the repo's HEAD, where a failing check passes only if its baseline reader reads its findings. A kit recipe's `[adopt]` table holds the command and rule variants an adopted recipe uses, so a root component's tools skip `.claude/` and no rule names what alpha doesn't write there. `adoption.git_hooks` is `alpha` (alpha sets `core.hooksPath`) or `chain` (the repo's hook manager calls alpha's commit-msg check).
- `bin/alpha adopt gaps|next|start|done|drop <repo>`: the compliance plan of an adopted repo, kept in `.claude/alpha/adoption.json` beside the survey and rendered as `docs/alpha/adoption.md`. `gaps [--save]` adds the mechanical steps; `next` names the next ready step; `done` marks a step only when every condition of its acceptance holds (`run`, `recipe`, `no_baseline`, `commit_hook`, `confirm` with `--confirmed-by-user`); `drop --reason '…'` needs the reason the user agreed to.
- `bin/alpha baseline show|capture|tighten <project>`: the per-file, per-rule baselines of legacy findings. Only a project whose answers list `adoption.baselines` has any. The patterns that read each tool's findings are matched against real output in `tests/fixtures/baseline-output/`; re-record those when a pinned tool's version changes.
- The review: `python3 .claude/alpha/hooks/review.py brief` in a project prints what the principles reviewer reviews; `review_record.py` writes its report as a note on the reviewed tree under `refs/notes/alpha-review`, which stays local. The merge gate in `guard_bash.py` asks for it before a push to main or a pull request merge.
- The consistency review: one `consistency-reviewer` agent reads a project's whole specification and glossary for contradictions, a second one judges what it found, and `consistency_record.py` keeps the confirmed findings, each with two verbatim quotes, in `.claude/alpha/state/consistency.json`. `skills/execute/reviews.md` runs the pair at a build's checkpoints and end, and the audit skill once, when either document changed. They block no merge.

## Rules

- Commits use conventional commits with the scopes `git.scopes` lists (alpha, hooks, recipes, defaults, spec). The description after the `type(scope):` prefix is at most 50 chars, imperative, capitalized, no trailing period. Body lines wrap at 72.

## Install and verify

Try alpha without installing it: start Claude Code with the plugin loaded for that session only, then install it into a new folder.

```sh
claude --plugin-dir ~/workspace/alpha
/alpha:install ~/code/my-new-project
```

`/alpha:install ~/code/that-repo` adopts an existing repo (clean tree, committed code) on branch `chore/adopt-alpha`; running it again there carries out the next step of `docs/alpha/adoption.md`, and where the hooks are off it switches them back on. `/alpha:update` brings a project to a newer kit, and `/alpha:update <request>` also changes a component or an install answer or settles product areas; `/alpha:model` drafts the requirements, the component map and the glossary from the project's docs and code and saves what the user confirms; `/alpha:do <task>` works a task by a playbook from `skills/do/playbooks/` on the light track, with no spec files; `/alpha:brainstorm <task>` starts the full track, research and a spec in `docs/alpha/<features|bug-fixes|refactorings|perf>/<date>-<slug>/` the user approves, then `/alpha:plan` and `/alpha:execute` (or `/alpha:autopilot`, which also takes any plan file). `/alpha:hooks-off` and `/alpha:purge` run only when the user asks.

Optional: to stop Claude Code asking before each alpha CLI call during the interview, add `"Bash(<alpha checkout>/bin/alpha *)"` with the absolute path of this checkout to `permissions.allow` in `~/.claude/settings.json` (for an installed plugin, use the `bin/alpha` path the prompt shows).

Install it for every session from GitHub with `claude plugin marketplace add vs/alpha`, then `claude plugin install alpha@alpha`; update with `claude plugin marketplace update alpha` and `claude plugin update alpha@alpha`. `claude plugin validate .claude-plugin/marketplace.json` checks the manifests.

Recipes, defaults and the tool registry come from the plugin itself: the installed copy, or this checkout under `--plugin-dir`. Only `ALPHA_SOURCE` points alpha at another checkout; for a stack both have, that checkout's recipe wins.

The user's own layer is `~/.config/alpha/` (`ALPHA_CONFIG_DIR` overrides it; the tests point it at a temp folder): `overrides.toml` and `CHANGELOG.md` from `alpha defaults set`, and `recipes/` from `alpha recipe save`. It applies on top of the kit, and the kit's recipe wins for a stack both have. Nothing there is committed.

Kit tests: `uv run pytest` runs the fast suite. `uv run pytest -m slow` also bootstraps real projects (needs uv, pnpm, mise and cargo installed, and network access); CI's `slow` job runs it on every pull request that changes code, and on every push to main.

## Principles

- **Simplest sufficient architecture**: As simple as possible, as complex as the problem requires.
- **Fail fast, fail helpfully**: Detect errors as early as possible. Every error message describes the problem and tells the user how to proceed.
- **Tests are as important as the core**: Test design and writing get the same effort and intensity as the logic. Tests trace back to acceptance checks. Risky logic (a branch, a parser, money, security, data writes, a bug fix) gets a test that fails when it breaks: one good test, not coverage. A trivial change (a rename, a constant, wiring) may go without one, with the reason recorded.
- **Docs move with the code**: A change to public behavior updates the docs in the same change.
- **Build and hosting are decided up front**: Build and hosting are decided up front and runnable in CI.
- **Validate at the edges, trust the inside**: External input is parsed into typed data once, at the boundary. Inside, code doesn't re-check what its own modules return; each remaining cast or runtime check says which boundary or invariant it serves.
- **Strict types**: TypeScript `strict`, Python type-checked in strict mode.
- **Logic in the middle, side effects at the edges**: Business logic is kept pure and in the middle; side effects live at the edges.
- **No dead code**: No commented-out code, no speculative options.
- **Code over comments**: A comment stays only for what the code can't say: a license header, a rule set by a dependency, platform or protocol we can't change, a public API's contract, an issue link for a constraint, or a `shortcut: <the limit>, <when to upgrade>` note on a deliberate shortcut. Anything surprising in our own code is fixed by renaming, extracting or retyping it until it reads plainly, not explained in prose.
- **Generated files come from their source**: A generated file changes only by changing its source and running its generator again, never by hand.
- **One vocabulary**: A glossary, and consistent names across code, docs, and UI.
- **One command each to set up, test, and run**: One command each to set up, test, and run, per component, on a fresh machine.
- **Reproducible**: Pinned dependencies and lockfiles. For ML: seeds, data versions, recorded experiment configs.
- **Every external call has a timeout and a failure path**: Every external call has a timeout and a failure path. Retries only on safe-to-repeat operations.
- **No secrets in the repo**: Secrets come from the environment or a secret store.
- **Every new dependency has a recorded reason**: Every new dependency has a recorded reason and is pinned.
- **Clean, readable history**: Each commit is one logical change, holds only the files changed for it, passes checks on its own, and has a message that explains why.
- **Evidence before "done"**: No claim of success without running the check that shows it.
- **Never weaken a check to pass it**: No skipped tests, loosened lint, or catch-all exception handlers, and no mocking the thing under test. A type error from an outdated dependency is fixed by upgrading it, not by removing or downgrading code. If a check is wrong in one place, add a row to CONTRIBUTING.md's Exceptions table that names the path, the rule and why, then make the exception there.
- **Stay in scope**: No drive-by refactors of code the task doesn't touch.
- **Subtract before you add**: In the code a task touches, first remove what's dead there: unused code, redundant checks, stubs. A new internal API replaces the old one in the same change: every caller migrated, the old one deleted, no compatibility layer.
- **Smallest complete change**: Take the first option that fully works: skip what nobody asked for, then reuse what the codebase has, then the standard library or platform, then an installed dependency, then one line a reader gets at a glance, and only then new code. No new dependency for a few lines, and no abstraction, wrapper, option, config or "for later" code nobody asked for; keep values in the form the platform already gives you, and keep the structure the codebase already has. Never cut validation at trust boundaries, error handling that prevents data loss, security, accessibility, or anything the user asked for.
- **Scope before writing**: Before changing code, list every place the change must reach (callers, tests, fixtures, config, exports) and what it could break for users (data lost or exposed, callers that stop working), then finish every part of it. Features nobody asked for aren't scope.
- **Fix bugs at the root**: Before a bug fix, find every caller of the function it touches and fix the root cause once, in the shared code, not in one caller. Code that is moved or merged keeps its error handling and validation.
- **Lean structure**: Near-copies that must change together are merged into one. A function is split by job, never by line count, and never into helpers that only make it shorter. Between options of equal size, the one that is correct on edge cases wins.
- **Never block on the human**: Don't stop to ask about reversible work. When a requirement is ambiguous, make the reasonable choice, write it into the docs, and say what you chose. Ask first only when the choice sets product direction or can't be undone: rewriting the main branch, deploys, deleting data, messages to people.
- **Definition of done**: Tests written and passing, types and lint clean, docs updated, committed per the history principle, reviewed before it reaches main.

`docs/alpha/principles.toml` is the source of truth, with each principle's parameters, rationale and overrides.

## Working rules

- Before you change code, docs or config, read the parts of docs/alpha/specification.md and CONTRIBUTING.md that bear on the change and the principle's parameters in docs/alpha/principles.toml. Follow them.
- A decision updates the docs, as the decision skill says: what the product does goes in docs/alpha/specification.md and needs the user's yes; how the work is done goes in CONTRIBUTING.md, with the reason in the commit; a changed principle is an override in the answers, which the user agrees to first.
- When a requirement is ambiguous, make the reasonable choice, record it with the decision skill and say what you chose; don't stop to ask about reversible work. Ask first only about product direction or what can't be undone (rewriting main, deploys, deleting data, messages to people).
- Read a file in full before you edit it, and every file a wide change touches; search snippets aren't enough.
- Look up a dependency's API in its installed source or types instead of guessing it.
- Remove dead code and replaced internal APIs without asking, but ask before removing code or behavior that looks intentional.
- Commit only the files you changed for the work, staged by path. Other changes in the tree may be the user's or another session's, so don't stage, stash or reset them.
- Subagents work under the same principles, docs and checks.
- Run `/alpha:hooks-off` or `/alpha:purge` only when the user asks for it.
- Before you report work as done, re-read every changed file top to bottom as a stranger would.
- Run the principles-reviewer agent when the merge gate asks for it (before a push to main or a pull request merge), at a checkpoint of the plan `/alpha:execute` builds, or when the user asks, not after each change; it reviews only what changed since its last review. Run `python3 .claude/alpha/hooks/review.py parts` first: a large change is reviewed in parts, so start one principles-reviewer per part, in parallel, each prompt naming its part (`Review part 2 of 3.`), and go on once it prints `all parts recorded`.
- When you add a code generator, add a `generate` task to `mise.toml` and to the `ci` task's `depends`; CI fails when checks change tracked files.
- Never disable a lint rule to pass; an exception names one path and one rule, and a row in CONTRIBUTING.md's Exceptions table names that path, the rule and the reason.
- A scanner ignore (osv-scanner, betterleaks) needs a reason and a review date: in the `osv-scanner.toml` next to the lockfile it applies to, `effectiveUntil` and `reason`; in `.betterleaksignore`, a `# <reason> (review YYYY-MM-DD)` line directly above the entry.

## Communication

- Answer a question before making edits or running commands for it.
- When responding to feedback or a review, say first whether you agree, then what you changed.
- Be concise and direct: plain technical prose, no filler, no emojis. Define jargon you can't avoid.
- Explain a non-trivial problem or design as the problem, a concrete example or short trace, then the solution and why it's needed.
- When you report finished work, end with one or two lines: what you skipped or didn't check, and any risk the user must know.

## Stack rules

### alpha-python (alpha)

- **alpha-python:uv-for-dependencies**: Add and remove dependencies with `uv add` and `uv remove`, never by editing the dependency lists in `pyproject.toml` or with `pip`.
- **alpha-python:typed-boundaries**: Parse external input (JSON, files, environment, requests) into dataclasses or typed models at the boundary; don't pass `dict[str, Any]` inward.
- **alpha-python:import-contracts**: Once a component has more than one package, add import-linter contracts for the layers the architecture in `docs/alpha/specification.md` names, and add `lint-imports` to its `structure` command.

## Commands

### alpha (alpha-python, `./`)

Code: `**/*.py`. Tests: `tests/**/*.py`, `**/test_*.py`, `**/*_test.py`, `**/conftest.py`. Not checked: `**/.*/**`, `**/__pycache__/**`, `**/build/**`, `**/dist/**`.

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

Run every check: `mise run check` (CI runs the same checks).

The hooks leave the full test suites to one checkpoint: before your work reaches main (a push to main, or merging a pull request), run `python3 .claude/alpha/hooks/stop_checks.py tests`. It runs the suite of each component you changed and remembers a pass until those files change. While you work, run the tests your change touches.

## Definition of done

1. Tests written and passing.
2. Types and lint clean.
3. Docs updated.
4. Committed per the commit convention.
5. Reviewed before it reaches main.

## Commits

Follow the commit skill (`.claude/skills/commit/SKILL.md`, which the user runs as /commit). Convention: conventional commits, scopes: alpha, hooks, recipes, defaults, spec, or another area it touches, enforced by the commit-msg hook. Work on a short-lived branch and open a pull request into main; don't commit to main directly.

## Docs

- [Principles](docs/alpha/principles.toml)
- [Specification](docs/alpha/specification.md): what the product does; `/alpha:update <area>` settles each open part, and each full-track task gets a folder in `docs/alpha/features/`, `docs/alpha/bug-fixes/`, `docs/alpha/refactorings/` or `docs/alpha/perf/`
- [Contributing](CONTRIBUTING.md): how the project is built, checked, released and kept secure
- [Dependencies](docs/alpha/dependencies.md)
- [Glossary](docs/alpha/glossary.md)
- [Compliance plan](docs/alpha/adoption.md): the steps that bring this repo's code up to the principles; `/alpha:install` resumes it
