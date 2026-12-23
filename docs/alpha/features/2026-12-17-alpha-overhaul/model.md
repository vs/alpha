# alpha as it is: a model

Date: 2026-12-17

What the plugin does and how, at alpha 2.14.1 (main at a5393a7). It describes; it proposes nothing. Section 7 lists where the model is rough, as leads. A claim marked (map) comes from a researcher's reading of the code; the rest I read or ran myself. The detail behind each section is in `research.md`.

## 1. What alpha is

alpha makes Claude Code work under rules a project chose for itself. It writes those rules into the project as principles, and it makes them hold in two ways: hooks that check each change while Claude works, and a reviewer agent that reads a change before it reaches main. Everything else alpha does serves one of three jobs:

1. **Set up:** turn answers about a project into its files (docs, tool configs, CI, hooks) and keep those files current.
2. **Enforce:** check each change against the principles, by hooks and by review.
3. **Work:** give Claude a way to do a task under those rules (the light track and the full track).

## 2. The parts

| Part | Folder | Runs | Job |
|---|---|---|---|
| CLI | `bin/alpha`, `src/alpha/` | On the user's machine, from the plugin | Set up: answers, render, merge, commit, wiring, purge, adoption. Also the bookkeeping of a full-track build |
| Kit data | `defaults/`, `recipes/`, `registry/` | Read by the CLI | The principle catalog and defaults, one recipe per stack, pinned tools |
| Project runtime | `project-files/` | Inside each project, copied there, without the plugin | Enforce: Claude Code hooks, the git hook, check scripts, the reviewer agent |
| Prompts | `skills/`, `agents/` | Claude, from the plugin | Set up (install, update, the interview) and work (do, brainstorm, plan, execute, autopilot) |

The parts meet at four files in the project:

- `.claude/alpha/project.json`: the answers. The prompts write it through the CLI; the CLI renders from it.
- `docs/alpha/principles.toml`: the project's config, rendered by the CLI. It is the one file the project runtime reads: the principles, the components and their commands, the protected and risk paths, the repository checks, the baselines.
- `.claude/settings.json`: which hook runs on which Claude Code event, rendered by the CLI.
- `CLAUDE.md` and `CONTRIBUTING.md`: the rules as Claude and people read them, rendered by the CLI.

The project runtime can't import the CLI, so the two share nothing but those files.

## 3. The concepts

| Concept | What it is |
|---|---|
| Project | A folder alpha is installed in. Its folder state (`empty`, `existing`, `installed`, `hooks-off` and six more) decides what `/alpha:install` does |
| Kit | The versioned content of the plugin: defaults, recipes, registry, the files copied into a project |
| Answers | What the interview settled, by area. Ten install areas must be done; ten product areas stay open until asked |
| Component | A buildable part of the project with a path, a kind and a stack |
| Recipe | Per stack: the commands of a component (setup, format, lint, typecheck, structure, test), its file globs, CI setup and stack rules |
| Principle | A rule with an id, a statement, parameters, the components it applies to, and `checked_by`: who enforces it. Active or inactive |
| Render | The files alpha would write from the answers and the kit. The last one is kept in local git as the base for the next three-way merge |
| Wiring | What switches the hooks on: alpha's entries in `settings.json` and git's `core.hooksPath` |
| Check | A command that passes or fails: a component's (lint, typecheck, test) or a repository check (secrets, typos, links, drift) |
| Guard | A hook that refuses a tool call before it runs |
| Review | One run of the principles reviewer over a change, recorded as a git note on the reviewed tree |
| Finding | One problem a review reports: a principle or lens, a file and line, the problem, the fix; `open`, `fixed` or `accepted` |
| Recorded reason | A sanctioned departure from a rule: an Exceptions row, an override of a principle, an `untested` note, an `Accepts:` trailer, a baseline |
| Track | How a task is worked: light (`do`, by a playbook) or full (`brainstorm`, `plan`, `execute`) |
| Run | One build of a full-track plan, with a ledger of what was done and decided |

## 4. How it sets a project up

```text
interview -> answers -> render -> merge with disk -> write -> bootstrap -> commit

interview   the prompts ask, area by area
answers     .claude/alpha/project.json
render      the CLI, from the answers and the kit
merge       three ways; the base is the last render, kept in git
bootstrap   runs each component's setup and checks
```

- A new project, an adoption of an existing repo, an update and a kit upgrade all run this pipeline. They differ in the base (none for the first two), the branch and how the commit is shaped.
- alpha's own files (hooks, checks, copied agents and skills) are replaced. Files the user may edit are merged three ways, and a conflict becomes a proposal to merge by hand.
- An adoption also records the repo's existing findings as baselines and writes a compliance plan of steps toward the principles.
- `uninstall` takes the wiring out and deletes nothing; `purge` removes alpha in one commit.

## 5. How it enforces the principles

### 5.1 The life of a change

| Moment | What runs | What it can catch | Effect |
|---|---|---|---|
| Session start | `session_start.py` | Broken wiring or principles file | Warns; puts four writing principles, the Exceptions rows and overrides into Claude's context |
| Before an edit | `guard_paths.py` | A write to a protected path or to the wiring; a new opt-out or loosened strictness with no Exceptions row | Blocks |
| After an edit | `post_edit.py` | Format and lint of that file | Blocks |
| Before a shell command | `guard_bash.py` | `--no-verify`, a force push, a rewrite of main, a shell write to protected paths or wiring | Blocks |
| Commit | `commit-msg` git hook | The commit convention | Blocks |
| Claude stops | `stop_checks.py` | On the session's own changed files: a secret in added lines, source changed with no test change, a mapped doc not updated, a new dependency with no log entry, an edited migration; type check and structure check of changed components; the repository checks marked `stop` | Blocks up to three times, then flags |
| Push to main, or merging a pull request | The merge gate in `guard_bash.py` | No review of this tree, open findings, or no remembered pass of the changed components' test suites | Blocks |
| The review itself | `review.py brief`, the `principles-reviewer` agent, `review_record.py` | Whatever a reader of the diff finds against the principles, the stack rules, the specification, and six lenses (bug, risk, scale, missing test, speed, lean) | Findings; a fix check judges them once, with no third review |
| CI | `mise run ci` | Every component check and repository check again, plus diff coverage | Fails the pull request |

The hooks and the merge gate bind Claude only. A person can push by hand; CI is what binds everyone.

### 5.2 Who checks each principle

The kit's catalog has 37 principles (`defaults/defaults.toml`). Every one lists the reviewer in `checked_by`. Twelve also name a mechanical check:

| Mechanical check | Principles |
|---|---|
| Stop checks (8) | `tests-first-class`, `docs-with-code`, `strict-types`, `no-dead-code`, `no-secrets`, `dependency-reasons`, `definition-of-done`, `safe-migrations` |
| CI (4) | `exhaustive-testing` (`ci:diff-coverage`), `generated-from-source` (`ci:tree`), `safe-migrations` (`ci:migrations`), `no-secrets` (`ci:secrets`) |
| File guard (1) | `never-weaken-checks` |
| Commit hook (1) | `clean-history` |

The other 25 are checked by the reviewer alone, among them `simplest-architecture`, `fail-helpfully`, `validate-at-edges`, `pure-core`, `one-vocabulary`, `timeouts`, `stay-in-scope`, `smallest-change`, `scope-first`, `fix-at-the-root` and `lean-structure`. In this repo 27 principles are active and 16 of them are reviewer-only.

A mechanical check is a proxy for its principle, not the principle. `tests-first-class` at Stop means "source changed and no test file changed, and no `untested` note"; whether the test is a good one is left to the reviewer.

### 5.3 What the reviewer is given

`review.py brief` hands one reviewer, in one pass: every active principle that applies to the changed components (`review.py:405-420`), with parameters and overrides; the stack rules; the rules the principles cite; the Exceptions rows; the `untested` notes to judge; and the whole diff of the files changed since the last reviewed tree. The agent's prompt adds the six lenses. A change over 1,500 diff lines is split into parts, one reviewer each, all with the same list of principles.

### 5.4 What the reviews have found

From the review notes kept in local git (`git notes --ref=alpha-review`), counting each finding id once:

| Repo | Review notes | Distinct findings | Under a lens (not a principle) | `spec` | Against a principle or stack rule | Distinct rules ever cited |
|---|---|---|---|---|---|---|
| alpha | 178 (113 reviews, 65 fix checks) | 96 | 45 (41 `lens:bug`) | 18 | 33 | 12 of 27 active principles |
| mental | 161 (87 reviews, 74 fix checks) | 199 | 42 (36 `lens:bug`) | 10 | 147 | 28, of 39 active principles plus stack rules |

In alpha, two findings in three were not principle violations: they were bugs the reviewer found by reading, or product changes made without the user's agreement. The principles cited most were `docs-with-code` (7) and `tests-first-class` (5). In mental the principles cited most were `docs-with-code` (25), `one-vocabulary` (18) and the project's own `exhaustive-testing` (13).

These counts say what reviews reported. They don't say how many reports were wrong, or what the reviews missed: nothing in alpha records either.

## 6. How it does work

- **Light track** (`/alpha:do`): one of eight playbooks (feature, bug fix, refactoring, perf, investigation, prototype, pause, session pickup), straight into the work, ending with the definition of done.
- **Full track**: `brainstorm` writes research and a spec the user approves; `plan` writes tasks; `execute` builds them, natively, with a subagent and a reviewer per task, or as a background run (`autopilot`) that queues its questions. It keeps a ledger, runs the principles review at checkpoints and at the end, and fixes the findings.

Both tracks rely on the enforcement of section 5; they add a per-task review (`review-change`) and the ledger.

## 7. Where the model is rough

Leads for the next step, not decisions.

### 7.1 Precision of enforcement

- Two thirds of the principles have one enforcer: a single reader of a diff, at the end of a branch, holding every principle and six lenses at once.
- The mechanical checks are proxies, and each proxy has an escape Claude writes itself (an `untested` note, an Exceptions row), which only the reviewer judges later.
- Nothing measures the review: no record of a finding that was wrong, and none of a violation found after main.
- Enforcement stops at Claude. The merge gate is a Claude Code hook, and the review notes are local, so a reviewed tree is known only on the machine that reviewed it.
- A missing or unreadable `principles.toml` switches the merge gate off (`guard_bash.py:471-474`, read, not run).
- The same rule exists twice with different behavior for migrations and for secrets (Stop and CI) (map).

### 7.2 Compactness

- Set-up has five variants of one pipeline, told apart by which keys `project.json` has (map).
- "Check" names about twelve things; what was checked is recorded in five separate stores (map).
- The three ways `execute` builds are one loop written three times (map).
- The specification restates the prompts, because tests assert on prompt wording: about 40% of its 27,343 words (map).
- The project runtime and the CLI share no code, so git access, reading `principles.toml` and finding the main branch each exist several times (map).
