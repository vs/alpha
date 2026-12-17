# alpha: specification

alpha is a Claude Code plugin that installs a development process into a project: principles, the docs that state them, hooks and checks that enforce them, CI, and a test setup per component, with no app code. This file states what a user of alpha observes; how a skill works through a task is in the skill.

## Concepts

One word per concept. A word in a term's Avoid list is not used for it in alpha's docs, prompts or code.

| Term | Meaning | Avoid | Code |
|---|---|---|---|
| kit | The versioned content of the plugin: defaults, recipes, registry, and the files alpha copies into a project. | plugin (for the content), alpha version | `PLUGIN_ROOT`, `Source` |
| project | A git repository alpha is installed in. | repo (for an installed one), target | |
| folder state | What `alpha status` reports about a folder, which decides what install does. | state (alone), status (alone) | `status.py` |
| answers | What the interview settled about a project, by area, in `.claude/alpha/project.json`. | config, settings | `Answers`, `answers.py` |
| area | A group of answers with one guide: an install area, done before anything is written, or a product area, open until settled. | section, topic | `areas.py`, `skills/install/areas/` |
| settle | Answer a product area and mark it done. | close, decide | |
| component | A part of the project built and checked on its own, with a folder, a kind and a stack. | module, package, service (for the general idea) | `components` |
| stack | The toolchain a component uses: a kit stack (python, typescript, rust) or an adopted one. | language | `stack` |
| recipe | Per stack, a component's commands, file globs, templates, CI steps and stack rules. A kit recipe ships with the kit; a drafted recipe is written for a stack the kit lacks; an adopted recipe runs a repo's own tools. | preset, template (for the whole) | `recipes.py`, `recipes/` |
| proof | The record that a drafted or adopted recipe passed `alpha recipe try` in this clone. | proven hash | `record_proof` |
| registry | The reviewed list of tools alpha may pin, with versions and review dates. | catalog | `registry.py`, `registry/` |
| defaults | The kit's recommendations and fallbacks for answers, with the user layer on top. | presets | `defaults.py`, `defaults/` |
| user layer | The user's own defaults and recipes in `~/.config/alpha/`, never committed. | global config | `ALPHA_CONFIG_DIR` |
| principle | A rule the project keeps, with an id, a statement, parameters, the components it applies to and its checkers; active or not. | guideline, policy | `principles.py` |
| override | A project's change to a principle, agreed by the user. | exception (for this) | `overrides` |
| principles file | `docs/alpha/principles.toml`: the principles and every setting the hooks, checks and reviewer read. | principles (for the file), config | `load_principles` |
| stack rule | A rule a recipe gives every component of its stack. | | `rules` |
| render | The files alpha would write for a project, computed from the answers, the kit and the project files it reads; also the act of computing them. | generate, output | `render/`, `generate.py` |
| render base | The render alpha last committed on this branch's history, found in local git; the base of each three-way merge. | base (alone), manifest, snapshot | `rendered.py` |
| sync | Render, merge each file three ways against the render base by its owner, and write. Install, adoption, update and a kit upgrade are each a sync. | apply (for the operation), regenerate | `apply.py` |
| owner | Who a file alpha renders belongs to: alpha (replaced by every sync), shared (merged three ways) or the user (never written). | managed, generated | |
| proposal | A file sync couldn't merge, left in `.claude/alpha/state/update/` for a hand merge. | conflict file, hand merge (for the file) | `merge.py` |
| adoption | Installing alpha into an existing repo, on the branch `chore/adopt-alpha`. | onboarding | `adopt.py` |
| compliance plan | An adopted project's ordered steps toward its principles, in the answers and rendered to `docs/alpha/adoption.md`. | adoption plan | `adoption.steps` |
| compliance step | One step of a compliance plan: a phase, a why, the principles it serves and its acceptance conditions. | plan step, step (alone) | `Step` |
| phase | The group of a compliance step, P0 (wiring) to P6 (the rest), which orders the plan. | stage | `adopt.py` |
| baseline | Per file and per rule, the count of legacy findings a check tolerates. | allowlist, snapshot | `baseline.py`, `.claude/alpha/baselines/` |
| ratchet | The rule that a baseline only falls, and the wrapper that runs a check through it. | | `ratchet.py` |
| wiring | What makes the hooks run: alpha's hook entries in `.claude/settings.json` and git's `core.hooksPath`, or the chained call. | installation, hooks (for on and off) | `hooks_wiring.py` |
| chain mode | Wiring where the repo's own hook manager calls alpha's commit-message check between `# alpha:begin` and `# alpha:end`; alpha mode sets `core.hooksPath` instead. | | `adoption.git_hooks` |
| hook | A script Claude Code or git runs on an event. | | `project-files/hooks/` |
| guard | A hook that refuses a tool call before it runs: the command guard (shell) and the file guard (edits). | blocker | `guard_bash.py`, `guard_paths.py` |
| merge gate | The command guard's rule before a push to main or a pull request merge: the tree is reviewed with no open findings and its suites passed. | merge guard | `check_review` |
| check | A command that passes or fails on the project: a component check or a repository check. | gate, lint (for a check in general), verification | |
| component check | A check of one component: format, lint, type check, structure or test suite. | step (for the command slot) | `commands` |
| repository check | A check of the whole repository, such as secrets, spelling or consistency. | repo check (in prose) | `repo_checks.py` |
| finding | One problem a check or a review reports at a file and line. | issue, violation, problem (for the record) | |
| opt-out | A marker in code that turns a rule off at one place: a noqa, type-ignore or disable comment, a Rust `allow` or `expect` attribute. | suppression, skip marker, ignore comment | `opt_outs` |
| exception | A row of CONTRIBUTING.md's Exceptions table that excuses one path from one rule, with its reason. | waiver (for this), suppression row | `ExceptionRow` |
| waiver | Claude's recorded reason that a change needs no test (a test waiver) or no doc update (a doc waiver), valid until the file changes. | untested note | `untested.py` |
| recorded reason | Any sanctioned departure from a rule: an override, an exception, an opt-out, a waiver, an accepted finding, a baseline, a `shortcut:` note or a ruling. | escape hatch | |
| remembered result | A check's or review's result kept so it isn't run again while what it judged is unchanged. | cache (alone), evidence | |
| glossary | A project's terms, each with its meaning, the words to avoid for it and the code names that realize it. | dictionary | `area_docs.glossary` |
| docs map | Code paths and the docs that must change with them. | | `docs_map` |
| dependency log | `docs/alpha/dependencies.md`: each direct dependency with the reason it was added and the day it was logged. | | `dependency_log` |
| not-code folder | A folder the answers list as holding no code of the project, such as examples or fixtures. | | `not_code` |
| protected path | A path the guards refuse writes to. | | `protected` |
| risk path | A path whose findings only the user can accept. | | `risk_paths` |
| review | One run of the principles reviewer over a change, recorded as a review note; a follow-up review judges the last review's open findings. | fix check, audit (for this) | `review.py` |
| review note | The git note under `refs/notes/alpha-review` on the reviewed tree holding a review's findings. | review record | `review_record.py` |
| brief | What `review.py` hands a reviewer: the change, the principles and rules that apply, and the facts to judge. | prompt (for this) | `review.py brief` |
| part | One slice of a change too large for one reviewer, reviewed by its own reviewer. | chunk | `review.py parts` |
| track | How a task is worked: the light track (`do`, by a playbook) or the full track (`brainstorm`, `plan`, then `execute` or `autopilot`). | flow, mode (for this) | |
| playbook | How `do` and the full track work one kind of task: feature, bug fix, refactoring, perf, investigation, prototype, pause, session pickup. | recipe (for this) | `skills/do/playbooks/` |
| task folder | `docs/alpha/<features, bug-fixes, refactorings or perf>/<date>-<name>/`, holding a full-track task's research, spec, plan and build log. | feature folder, spec folder | |
| product specification | What the project does: `docs/alpha/specification.md`, or the project's own doc it links to. | spec (alone) | |
| task spec | A full-track task's `specification.md`, approved by the user before planning. | design doc | |
| requirement | One behavior a specification promises, with an acceptance check and its tests: `R<n> (<name>)` in a product specification, `F<n> (<name>)` in a task spec. | spec item, story | |
| acceptance check | A requirement's Given, when, then, which a test runs. | criterion | |
| plan | A full-track task's `plan.md`: its tasks, each one commit. | | `plan_check.py` |
| build | Carrying out a plan, natively, with subagents or by autopilot. | run (for this) | `run_status.py` |
| ledger | A build's record of what it did and decided, in `.claude/alpha/notes/<task folder name>/progress.md`. | progress file, notes (for this) | |
| ruling | A decision a build made on its own, with its scope and class, recorded in the ledger. | deviation (for the record) | |
| question | A ruling or need that waits for the user, `Q<n>` in the ledger. | | |
| checkpoint | A plan task after which the build runs a review before going on. | | |
| heartbeat | The file whose time shows that a build's agents are still at work. | | `.claude/alpha/notes/heartbeat` |
| worktree | A checkout of a branch under `.claude/worktrees/<name>`, where a build runs apart from the user's checkout. | sandbox | |
| scratch | `<git dir>/alpha/tmp/<task folder name>/`: a build's check trees and temporary files. | | `alpha run clean --scratch` |
| build log | `build-log.md` in a task folder: the ledger's rulings, questions and review lines, kept when the ledger is deleted. | | |
| agent | A Claude Code subagent alpha starts for one job, by its alpha agent type: researcher, spec-checker, auditor, implementer, task reviewer, orchestrator, principles reviewer, consistency reviewer. | general-purpose agent | `agents/`, `project-files/agents/` |
| main | The first of `origin/HEAD`, `origin/main`, `origin/master`, `main`, `master` that exists. | trunk (for the branch) | |

## Rules

Each rule holds everywhere alpha acts. The tables and requirements below don't repeat them.

1. **The answers are the source.** Every file alpha writes is its render: computed from the answers, the kit, the date and the project files it reads (lockfiles, the dependency log, the licence file). A file alpha owns changes only through the answers or the kit.
2. **One sync.** Writing alpha's files is always a sync: render, find the render base, merge each file three ways by its owner, write, and record the render as the new render base when the result is committed. A new project, an adoption, an update, a kit upgrade and a fresh clone differ only in their render base and their branch. Without a render base, a file equal to the render is unchanged, a file that differs is a proposal, and a component whose folder exists isn't new.
3. **Owners.** Alpha's own files (its hooks, checks, git hook, copied agents and skills, and its entries in `.claude/settings.json`) are replaced by every sync and deleted when the kit retires them. Shared files are merged three ways, and a conflict becomes a proposal. A file the repo had before adoption is shared, never alpha's.
4. **Plan first, then write.** An operation that writes several files (a sync, a purge, a migration) works out every write in memory first and writes nothing when any of them fails, naming the file and what to do.
5. **Uncommitted work is the user's.** alpha never commits, overwrites or deletes a file with uncommitted changes, and never stashes or resets; an operation that needs such a file refuses, naming it.
6. **Local records stay local.** Render bases, review notes and `core.hooksPath` live in local git and are never pushed; a fresh clone starts with its hooks off, finds no render base and reviews afresh. Nothing alpha commits holds file hashes or a tree snapshot.
7. **Areas.** An install area is done before anything is written. A product area stays open until the user settles it, by install's offer or `/alpha:update <area>`, and a principle an area settles stays inactive while that area is open. Where the project has its own doc for an area, alpha's file links to it.
8. **Principles.** A principle is active when the project has what it applies to and its settling area is done; an override the user agreed to changes what it demands. Each principle names its checkers, and each checker runs at one scope: an edit, a commit, a session's stop, a change before main, or the whole project in CI.
9. **Hooks bind Claude; CI binds everyone.** Hooks check Claude's work as it happens and refuse what would switch a check off. A check that must hold before main also runs in CI.
10. **Guards stop habits, not evasion.** The guards refuse the habitual ways to skip a check, switch the hooks off or rewrite main. They find the project by `.claude/alpha/hooks/`, keep working when the principles file is missing, and then treat every change as needing a review. The commands that switch alpha off run only when the user asks.
11. **Each session answers for its own changes.** A session's stop checks only the files its own tool calls and its subagents changed; a session that changed nothing stops without a check.
12. **A remembered result lasts while what it judged is unchanged.** A result is kept with the content and the command it judged, and is void once either changes. A failure is remembered only when its cause can be nothing but that content.
13. **Every recorded reason is explicit.** A recorded reason names what it excuses, the rule, why, who may grant it and when it lapses. An opt-out needs an exception naming its path and its rule; an exception names a path that exists and a rule that is on.
14. **Claims name what exists.** A doc that says a test, a lint, a path or a term enforces or realizes something names one that exists: Exceptions rows, "Enforced by" lines, the docs map, cited doc paths, glossary code names and cited requirement ids.
15. **One vocabulary.** alpha's docs, prompts and code use the glossary's terms; a word on a term's Avoid list is a finding.
16. **Before main.** A change reaches main only when its tree is reviewed with no open findings and the test suites of the components it changed passed on its current files.
17. **A review never loops.** A review covers what changed since the last reviewed tree, leaving out alpha's own writes and not-code folders. A review with findings gets one follow-up review, which judges those findings and files new ones only on what changed since. A change too large for one reviewer is split into parts, and counts as reviewed once every part is recorded.
18. **The user decides product and principle.** Only the user approves a change to what the product does, an override, a dropped or changed requirement, or the acceptance of a finding on a risk path. Everything else that is reversible, Claude decides and records.
19. **Names, not numbers.** Every numbered item alpha keeps (a requirement, a ruling, a question, a finding, a plan task, a compliance step) carries a name of two or three kebab-case words, and is shown to the user with it. Branches and worktrees are named for their work, with no date, number or hash; alpha asks when it can't derive a name.
20. **A build trusts its record.** A build resumes from its ledger and git, never from memory; a completed task is never redone; every departure from the plan is a ruling, and a ruling that touches the product or a principle becomes a question to the user.
21. **A build doesn't wait.** A build stops only for an irreversible or security-sensitive action, a side effect outside the checkout, or a plan broken beyond guessing; everything else is a ruling.
22. **Named agents.** Every agent alpha starts has an alpha agent type and a description naming its job.
23. **Errors say what to do.** Every refusal and error names what is wrong and how to proceed, and a refusal changes nothing.
24. **Outside calls are bounded.** Every call outside the process has a timeout, and an answer alpha can't get counts as a refusal, never a pass.
25. **Not code isn't checked as code.** Not-code folders are left out of component checks, waivers and review, but not of the secrets scan or the repository checks.
26. **Complexity only falls.** New code stays under each function measure its recipe sets; a file's legacy findings, under its baseline, may only fall.
27. **Prompts own procedure.** A skill or agent prompt holds how a job is worked; the product specification holds what a user observes. A test checks that a prompt names only what exists, never its wording.

## Families

## Requirements

## Commands
