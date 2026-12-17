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
| check | A command that passes or fails on the project: a component check or a repository check. | lint (for a check in general), verification | |
| component check | A check of one component: format, lint, type check, structure or test suite. | step (for the command slot) | `commands` |
| repository check | A check of the whole repository, such as secrets, spelling or consistency. | repo check (in prose) | `repo_checks.py` |
| finding | One problem a check or a review reports at a file and line. | issue, violation, problem (for the record) | |
| opt-out | A marker in code that turns a rule off at one place: a noqa, type-ignore or disable comment, a Rust `allow` or `expect` attribute. | suppression, skip marker, ignore comment | `opt_outs` |
| scanner ignore | An entry that tells the vulnerability or secrets scan to pass one finding, with a reason and a review date. | security suppression | `osv-scanner.toml`, `.betterleaksignore` |
| exception | A row of CONTRIBUTING.md's Exceptions table that excuses one path from one rule, with its reason. | waiver (for this), suppression row | `ExceptionRow` |
| waiver | Claude's recorded reason that a change needs no test (a test waiver) or no doc update (a doc waiver), valid until the file changes. | untested note | `untested.py` |
| recorded reason | Any sanctioned departure from a rule: an override, an exception, an opt-out, a scanner ignore, a waiver, an accepted finding, a baseline, a `shortcut:` note or a ruling. | escape hatch | |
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

Each table lists every case of its kind; a case not in its table doesn't exist.

### Folder states

| State | When | install does |
|---|---|---|
| `empty` | Nothing but `.DS_Store` and `.claude/settings.local.json`, in a plain folder, a repo with no commits, or a folder inside another repo | Sets up a new project on `main` |
| `interview` | Answers saved, nothing installed | Resumes the interview at the first area not done |
| `existing` | A repo with commits, a clean tree, HEAD on a branch, nothing installed | Adopts it on `chore/adopt-alpha` |
| `adopting` | `chore/adopt-alpha` exists and isn't checked out | Says to switch to it |
| `uncommitted` | Files but no commit, a dirty tree, or a detached HEAD | Refuses, saying to commit or switch to a branch |
| `not-a-repo` | Files but no git repository | Refuses, saying to run `git init` and commit |
| `old-kit` | Set up by an alpha before 1.0 | Refuses, naming the steps by hand |
| `older-kit` | Set up by alpha 2.x | Migrates it to 3.0 by `/alpha:update` |
| `hooks-off` | Installed, wiring not in place (a fresh clone too) | Switches the hooks on, asking nothing |
| `installed` | Installed, hooks on | Carries out the next compliance step, or points to `/alpha:update` |

### Areas

| Area | Kind | Settles |
|---|---|---|
| identity, components, testing, documentation, build, security, dependencies, releases, git, agent workflow | install | what is written at install |
| requirements, architecture (with the glossary), errors, design language, ui, accessibility, observability, data, performance, auth | product | the principles whose `settled_by` names it |

### Files by owner

| Files | Owner | A sync |
|---|---|---|
| `.claude/alpha/hooks/`, `checks/`, `githooks/`, alpha's agents and skills under `.claude/` | alpha | replaces; deletes one the kit retired |
| alpha's hook entries and permissions in `.claude/settings.json` | alpha | replaces those entries, keeps the user's |
| `CLAUDE.md`, `README.md`, `LICENSE`, `CONTRIBUTING.md`, `docs/alpha/*.md`, `docs/alpha/principles.toml`, `mise.toml`, tool configs, CI workflows, component scaffolding | shared | merges three ways; a conflict is a proposal |
| `.gitignore` | shared | merges by lines |
| the answers files under `.claude/alpha/` | alpha's record, written only through `alpha answers write` and the commands | |
| everything else, and a path the repo had before adoption that alpha would own | the user | never writes; proposes for the second |

A merge's outcome per file is one of: `new`, `change`, `merge` (the user's edits kept), `conflict` (a proposal), `deleted` (retired by the kit), `stale` (no longer rendered: the user deletes it), `skipped` (the user deleted it).

### Checks

| Check | Scope | Runs |
|---|---|---|
| format, lint (with the complexity measures) | component | on each edit of its files, in CI |
| type check, structure | component | at a session's stop, in CI |
| test suite | component | before main (remembered pass), in CI |
| diff coverage | component, when the testing answers gate it | in CI on a pull request, `mise run coverage:diff` locally |
| secrets | repository | at stop on added lines, in CI over the tree |
| spelling, Markdown, links, agent config, consistency, review dates | repository | at stop when a changed file matches, in CI |
| duplication, dead code | repository | in CI |
| actions, vulnerabilities, toolchain and registry freshness, online links | repository | in CI, weekly |
| immutable migrations, SQL lint | repository, once data is settled with migration paths | at stop, in CI |
| palette | repository, once the design language enforces one | in CI |
| commit message | git hook | on each commit |

Every check prints its findings as `<file>:<line>: <check>/<rule>: <what is wrong and how to fix it>` and exits 1 on any finding.

### Hooks

| Event | Hook | Job |
|---|---|---|
| SessionStart | session start | records the session's start; says where the docs, exceptions and overrides are and the code-writing principles; warns when the wiring or the principles file is broken |
| SessionStart (plugin) | plugin session start | asks before updating a project behind the plugin |
| PreToolUse Bash | command guard, shell record | refuses what Rule 10 names and the merge gate's misses; notes the files before the command; moves the heartbeat |
| PreToolUse Edit, Write | file guard | refuses writes to protected paths, the wiring and alpha's files, an opt-out without its exception, and a subagent's edit of Claude Code's settings |
| PreToolUse AskUserQuestion, Stop | names check | refuses a question, or asks Claude to follow up a message, that names an id without its name |
| PostToolUse Edit, Write | post-edit | formats and lints the file, records it for the session |
| PostToolUse Bash | shell record | records the files the command changed for the session |
| Stop, SubagentStop | stop checks | runs the stop checks on the session's or subagent's own files, blocking at most three times |
| SubagentStop of a reviewer | review record | records the review note |
| SubagentStart, StopFailure | build record | records a build's running agents and an orchestrator's API failure |
| UserPromptSubmit | accept | marks a risk-path finding accepted on the user's exact `accept F-<id>` |
| commit-msg (git) | commit message | refuses a message that breaks the convention |

### Recorded reasons

| Reason | Kept in | Excuses | Granted by | Lapses when |
|---|---|---|---|---|
| override | the answers | a principle's demand | the user | the user changes it |
| exception | CONTRIBUTING.md's Exceptions table | one path from one rule | Claude, judged by review | its path or rule no longer exists |
| opt-out | the code | one place from one rule | an exception naming it | its rule stops firing |
| scanner ignore | `osv-scanner.toml` beside its lockfile, `.betterleaksignore` | one vulnerability or secret finding | Claude, with a reason and a review date | its review date passes |
| test waiver, doc waiver | `.claude/alpha/state/` | a change from needing a test or a doc | Claude, judged by review | the file changes or reaches main |
| accepted finding | the review note | one finding | Claude by an `Accepts:` trailer the follow-up review upholds; on a risk path only the user | never |
| baseline | `.claude/alpha/baselines/` | legacy findings | the adoption | each count falls |
| `shortcut:` note | the code | a deliberate limit, never a principle | Claude, judged by review | the expected load crosses its limit |
| ruling | the ledger, then the build log | a build's departure from its plan | Claude; the user for product and principle | never |

### Remembered results

| Result | Kept in | Judged | Void when |
|---|---|---|---|
| review note | `refs/notes/alpha-review` | a tree | never; a newer tree needs its own |
| test pass | `.claude/alpha/state/` | a component's files and commands | either changes |
| component check pass | `.claude/alpha/state/` | a component's files and commands | either changes |
| repository check result | `.claude/alpha/state/` | the tree and the command | either changes |
| proof | `.claude/alpha/state/proofs.json` | a recipe | the recipe changes |
| render base | `refs/alpha/rendered`, `refs/notes/alpha-rendered` | the render | the next committed sync |
| brief | `<git common dir>/alpha/briefs.json` | a tree and its parts | the tree is reviewed |

### Build states and stops

| State | When |
|---|---|
| `live` | an agent's shell command, a commit, an edit, a ledger line or the heartbeat moved in the last 20 minutes |
| `stopped` | none moved for 20 minutes, with a task left: autopilot resumes it without asking |
| `interrupted` | the last `Build:` line says so: an API failure, a hand-back, or run needs not yet met |
| done | every task complete or blocked |

A build stops for: an irreversible or destructive action, a security-sensitive action, a side effect outside the checkout, a plan broken beyond guessing, a run need not met, a denied action, a task blocked after five fix rounds (with the tasks that consume it), and disk under the 10 GiB floor until its scratch is cleaned.

### Ledger lines

Every line after the first `# Ledger: <plan path>` is written by `alpha build record`, which stamps the UTC time, numbers rulings and refuses a line of no known form.

| Line | Form |
|---|---|
| task done | `Task <N> (<name>): complete (commits <a>..<b>, tests: <command> → <result>)` |
| ruling | `Task <N> (<name>): Ruling <k> (<name>) [<product, principle or build> <none, low, medium or high>]: <what> — <why> — <cost if wrong>` |
| delta | `Task <N> (<name>): Delta: <spec or plan> <anchor>: "<before>" -> "<after>"` |
| question | `Q<n> (<name>): <task>: <confirmation, deviation, decision or principle>: <question> — provisional: <what was built> — affects: <tasks> — covers: <rulings>`, amended by `Q<n> amended:`, closed by `Q<n>: answered` |
| blocked, denied, paused | `Task <N> (<name>): blocked — <why>`, `… denied — <tool and target> — <reason>`, `… paused — <branch>` |
| orchestrator fix | `Task <N> (<name>): orchestrator fix <commit> — <why>` |
| pre-flight | `Pre-flight: Task <M> consumes Task <N>'s <name>: match` or `mismatch — <how>` |
| checkpoint | `Checkpoint after Task <N>: review — <findings> — recorded` or `not recorded`, `… fixed <id> — <test>`, `Checkpoint review after Task <N>: complete — …` |
| final review | `Final: fixed <id> — <test>` |
| build state | `Build: interrupted — <why>`, `Build: resumed` |
| run need | `Run need: added <rule> to <file>` |

### Branches and worktrees

| Kind | Name |
|---|---|
| task branch | `<conventional type>/<two to four words>`; a full-track task's is its folder's name without the date |
| update branch | `chore/update-alpha`, from main |
| adoption branch | `chore/adopt-alpha` |
| build worktree | `.claude/worktrees/<branch name without its type>` |
| side-by-side worktree | `.claude/worktrees/<name>-<part>` |
| check tree | `<git dir>/alpha/tmp/<task folder name>/<role>` |

### Stored data

| Where | What |
|---|---|
| committed | the answers, `docs/alpha/`, the root docs, `mise.toml`, tool configs, CI, `.gitignore`, `.claude/settings.json`, alpha's own files, baselines, component scaffolding |
| local git, never pushed | render bases, review notes, `core.hooksPath` |
| gitignored, per clone | `.claude/alpha/state/` (proofs, waivers, saved wiring, proposals, stop counters and remembered results, session records), ledgers and the heartbeat under `.claude/alpha/notes/`, `<git common dir>/alpha/` (briefs and locks), scratch |
| outside the project | the kit, the user layer |

## Requirements

What a user of alpha observes beyond the rules and tables above. A Test cell names the files under `tests/` that hold the requirement's tests, each named `test_R<n>_…`; `planned: stage <n>` marks behavior the overhaul builds in that stage, and `Checked by: review` a requirement no program can test.

### Install and adoption

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| R1 (new-project) | install in an empty folder sets up a new project from the install answers. | Given an empty folder and finished install answers, when `alpha apply`, `alpha bootstrap` and `alpha commit` run, then the tree holds the files the Files by owner table names and no app code, every check passes, and the tree is clean on `main`. | `integration/test_apply.py`, `end-to-end/test_install_slow.py` |
| R2 (folder-states) | `alpha status` tells each folder state apart. | Given a folder in each state of the Folder states table, when `alpha status <folder>` runs, then it prints that state, and for a refusal what to do; a worktree running the main checkout's hooks is `installed`. | `integration/test_status.py` |
| R3 (repo-adoption) | An adoption installs on its own branch with the repo's legacy findings baselined, and never overwrites the repo's own files. | Given a clean repo with legacy lint findings and its own `CLAUDE.md`, `README.md` and `LICENSE`, when `alpha apply`, `alpha bootstrap --capture-baselines` and `alpha commit` run, then alpha's files are committed on `chore/adopt-alpha`, the legacy findings pass, a new finding fails, the three files are unchanged with alpha's version as proposals, and the plan is `docs/alpha/adoption.md`. | `integration/test_adopt.py`, `end-to-end/test_adopt_slow.py` |
| R4 (compliance-steps) | An adopted project's compliance plan is worked one step at a time, and a step is done only when its acceptance holds. | Given a pending step, then `alpha status` prints `installed` with the step `alpha adopt next` names, or why the plan can't be read; `alpha adopt done` refuses while any acceptance condition fails, and `alpha adopt drop` needs a reason. | `integration/test_status.py`, `integration/test_adopt_steps.py` |
| R5 (install-areas) | The install needs only the install areas; a product area stays open unless the user picks it, and its principles stay inactive. | Given answers with the ten install areas done and every product area open, or one settled, then `alpha answers check` prints ok; an install area left open is refused, naming it; given ui and accessibility open, `visual-system` and `accessibility` are inactive. | `unit/test_answers.py`, `unit/test_principles.py` |
| R6 (docs-layout) | alpha writes the process into `CONTRIBUTING.md`, generates the root docs, and puts every other doc under `docs/alpha/`, linking to the project's own doc for an area that has one. | Given a generated project, then `CONTRIBUTING.md` opens with how alpha runs the project, `README.md` holds the name, purpose and each component's commands, `LICENSE` the chosen licence, and no other file under `docs/` is alpha's; given answers naming `docs/GLOSSARY.md` and `docs/deps.md`, alpha's glossary links to the first and the stop checks read the second as the dependency log. | `unit/test_render_docs.py`, `integration/test_apply.py`, `integration/hooks/test_stop_checks.py` |
| R7 (product-areas) | `/alpha:update <area>` settles a product area: its sections appear and its principles turn on. | Given ui and performance open, when both are answered, marked done and `alpha update` runs, then `docs/alpha/specification.md` has their sections and no longer lists them open, and their principles are active. | `integration/test_update.py` |

### Sync

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| R8 (update-keeps-edits) | An update applies a changed answer or a newer kit and keeps the user's edits. | Given a hand edit in `CLAUDE.md`, when a component is added or the commit scopes change and the update is committed, then the change is applied, the edit survives, and a second `alpha update --dry-run` prints nothing to change; given a kit that changes another part of `CONTRIBUTING.md` and renames a hook, then both changes merge and the old hook file is gone; when both sides inserted list lines at one place, both are kept, the user's first. | `integration/test_update.py`, `unit/test_merge.py` |
| R9 (render-base) | The render base follows the branch's history and survives a squash; a discarded update is offered again. | Given an update discarded before `alpha commit`, then the next dry run lists its changes again; an update on branch B ignores a render committed only on branch A; after alpha's commits are squashed, the squash's tree finds the render; `log.showSignature` doesn't break the search. | `integration/test_update.py` |
| R10 (fresh-clone) | A clone without a render base syncs like the clone it came from. | Given a `git clone` of a generated project, when `alpha update --dry-run` runs, then it prints nothing to change and names no new component. | planned: stage 2 |
| R11 (commit-groups) | `alpha commit` commits an install in groups and an update as one commit with a why, and refuses while a proposal is unmerged. | Given an added component, when `alpha commit --body "<why>"` runs, then one commit holds alpha's writes, the component's folder and its lockfile, with the subject `chore: Add the <name> component` and one `- <label>: <paths>` line per group; without `--body` it commits nothing and says so; with a proposal unmerged it refuses, naming it, and records no render. | `integration/test_update.py`, `integration/test_generate.py`, `end-to-end/test_bootstrap_slow.py`; the refusal: planned: stage 3 |
| R12 (new-component) | Adding a component names the project's own principles that leave it out and proposes its docs-map rows. | Given a principle alpha doesn't write with `components = ["model", "extract"]`, when `vm` is added, then the dry run names that principle and how to add `vm`, and proposes `vm`'s docs-map rows from an existing component's; an unreadable principles file is named in a note. | `integration/test_update.py` |
| R13 (update-branch) | In a project with feature branches an update commits on `chore/update-alpha` from main, and never resets, buries or lands beside another update. | Given each case of `alpha update-branch`'s refusals (a waiting update, a detached HEAD, the branch in another worktree or unmerged, no main branch, uncommitted tracked files), then it exits 1 naming what to do; otherwise it prints `here`, `new <main>` or `renew <main>` and changes nothing. | `integration/test_status.py` |
| R14 (version-gap) | A session in a project behind the plugin asks before updating it; a project ahead says to update the plugin; a waiting update is named. | Given a project at `0.0.1`, then `alpha session-start` prints a `systemMessage` naming both versions and an `additionalContext` telling Claude to ask once before the first request; at `99.0.0` it names `claude plugin update alpha@alpha`; with a newer update on `chore/update-alpha`, it names that branch. | `unit/test_kit_gap.py`, `integration/test_status.py`, `integration/test_plugin_hook.py` |
| R15 (format-migration) | `/alpha:update` migrates a project set up by 2.x once to 3.0's formats, and refuses what a migration can't carry. | Given each scenario generated by 2.14.1 with named requirements, when `alpha update` runs, then the files equal a fresh 3.0 project's, `osv-scanner.toml`'s `ignoreUntil` is `effectiveUntil`, and the checks pass under baselines; given a live build, an open finding or an unknown key, it exits 1 naming it and writes nothing. | planned: stage 4 |

### Wiring

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| R16 (hooks-off) | `alpha hooks off` removes alpha's wiring and nothing else; in chain mode the repo's hook manager keeps its `core.hooksPath`. | Given a `settings.json` with the user's own hook and permissions, when it runs, then no hook names `.claude/alpha/hooks/`, the user's hook and permissions stay, `core.hooksPath` is unset, no file is deleted and HEAD is unchanged; in chain mode the marked snippet moves out and a bad commit message passes; without markers it names the line to remove by hand. | `integration/test_hooks_wiring.py` |
| R17 (hooks-on) | `alpha hooks on` restores the wiring as it was, asking nothing. | Given a project after `alpha hooks off` in either mode, when it runs, then the hook entries are back with the user's entries unchanged and `core.hooksPath` or the snippet is restored. | `integration/test_hooks_wiring.py` |
| R18 (wiring-guards) | The guards block every habitual way to switch the hooks off but `alpha hooks off`, with the principles file present or not. | Given an installed project, each is blocked naming `/alpha:hooks-off`: an edit removing an alpha hook entry, `disableAllHooks`, an edit under `.claude/alpha/`, a shell write, `git rm`, `git mv`, `git checkout <rev> --` or `git restore --source` on the wiring or the principles file, and `git config core.hooksPath`; an edit adding a permission passes, and so does `alpha hooks off`. | `integration/hooks/test_guard_bash.py`, `integration/hooks/test_guard_paths.py` |
| R19 (purge-removes-alpha) | `alpha purge` removes alpha in one commit, keeps the project building and every kept file clean of alpha, and never touches the user's work. | Given a generated project with two components and edited alpha files, when it runs, then alpha's files and the rendered docs under `docs/alpha/` are gone, the task folders stay, no kept file names a removed path, every check passes, and HEAD is one `chore: Remove alpha` commit; given an uncommitted change to a file it touches it refuses naming it, and a file it can't clean stops it before anything is written. | `integration/test_purge.py`, `unit/test_purge_removers.py`, `end-to-end/test_purge_slow.py`; keeping task folders: planned: stage 3 |

### Enforcement

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| R20 (edit-checks) | Each edit is formatted and linted, complexity measures included. | Given an edit of a source file, then post-edit formats and lints it; given a new Python function of McCabe complexity 12, then the hook blocks naming `C901`. | `integration/hooks/test_post_edit.py`; complexity: planned: stage 3 |
| R21 (stop-checks) | At its stop a session's own changed files are checked: secrets, a test or doc not changed without a waiver, a new dependency without a log entry, an edited migration, the type and structure checks, and the stop repository checks; never a review or a test suite. | Given changed source with no test, the stop blocks until a test changes or a test waiver names the file; given two sessions, each checks only its own files; given 2,000 unreviewed lines, it asks for no review; a secret added under `diff.noprefix` is found. | `integration/hooks/test_stop_checks.py`, `integration/hooks/test_bash_files.py`; `diff.noprefix`: planned: stage 3 |
| R22 (command-guard) | The command guard refuses `--no-verify`, a plain force push, any rewrite of main, writes to the review notes and moving them between clones, and a subagent's write to Claude Code's settings; a command it can't parse is refused with what to rewrite. | Given each, when the guard sees it, then it blocks with its reason; `git push --force-with-lease` to a feature branch passes. | `integration/hooks/test_guard_bash.py`, `integration/hooks/test_guard_paths.py` |
| R23 (merge-gate) | A push to main or a pull request merge needs a review of the HEAD tree with no open findings and a remembered test pass, and is blocked when the gate can't tell. | Given unreviewed files, the gate blocks naming the reviewer; given a clean note and a test pass, it passes; given nothing to review, it passes; given a PR head that differs from local HEAD, or `gh` that can't say, it blocks; given no readable principles file, it blocks. | `integration/hooks/test_review.py`, `integration/hooks/test_worktrees.py`; no principles file: planned: stage 3 |
| R24 (review-scope) | A review covers the files changed since the last reviewed tree, found in history. | Given notes on B's tree and commits after, then the brief holds only the files changed since B, not main's merged files, not alpha's writes, not not-code folders; deleted files by name only; with no note, the branch since its merge base with main; a rebase finds the newest note for the branch. | `integration/hooks/test_review.py` |
| R25 (follow-up-review) | A review with findings gets one follow-up review that judges them and files new findings only on what changed since. | Given open findings F-1 on `a.py` and F-2, and commits that fix F-1 at line 1, accept F-2 by trailer and add `c.py`, then the brief lists both findings, reviews `c.py` and lists `a.py: 1`; a new finding on another line of `a.py` is sent back. | `integration/hooks/test_review.py`, `integration/hooks/test_review_record.py` |
| R26 (review-parts) | A change over 1,500 diff lines is reviewed in parts, each whole, source before tests before docs, and counts as reviewed once every part is recorded. | Given 2,424 diff lines with one 1,606-line file, then `review.py parts` lists 2 parts, that file alone; plain `review.py brief` refuses; when part 1 records, the gate blocks naming part 2. | `integration/hooks/test_review.py`, `integration/hooks/test_review_record.py` |
| R27 (review-notes) | A review is recorded only by its hook as a note on the reviewed tree, from any worktree, and never leaves the clone. | Given a reviewer's json for a tree a brief handed out, then the note holds it; a tree no brief handed out is refused; Claude's `git notes` writes on the ref and pushes of `refs/notes/` are blocked. | `integration/hooks/test_review_record.py`, `integration/hooks/test_guard_bash.py` |
| R28 (risk-accept) | Only the user accepts a finding on a risk path, by the exact prompt `accept F-<id>`. | Given an open risk-path finding, then a trailer leaves it open, the exact prompt marks it accepted, and a longer prompt accepts nothing and says so. | `integration/hooks/test_accept.py` |
| R29 (brief-facts) | The brief hands the reviewer facts to judge: the rules each principle cites, `shortcut:` notes added, waivers, complexity findings added and removed with the functions beside them, new clones, names no glossary term lists, opt-outs added. | Given a principle citing `(G6)` and a doc heading `G6. Ordered collections only`, then the brief quotes it; given a change removing a `C901` finding from `f` and adding `g`, then `## Complexity removed` names them. | `integration/hooks/test_review.py`; complexity and names: planned: stage 3 |
| R30 (consistency-check) | The repository check `consistency` holds Rule 13, Rule 14 and Rule 15. | Given an opt-out without an exception, an exception for a lint that is off, an "Enforced by" name that doesn't exist, a docs-map key that matches nothing, a dead cited doc path, a word on an Avoid list, a dead requirement id or a requirement no test names, then it fails with one finding each. | `integration/checks/test_drift.py`, `integration/test_repo_checks.py`; the glossary and id rules: planned: stage 1 |
| R31 (consistency-review) | The consistency reviewer reads the whole specification and glossary, and a finding is recorded only with two verbatim quotes and a second agent's confirmation. | Given a finding whose quote isn't in its file, or with no confirmation, then the record refuses it. | planned: stage 3 |
| R32 (component-edges) | The calls between components of one stack and workspace become import contracts. | Given `api` calling `core`, when `core` imports `api`, then the structure check fails naming the edge. | planned: stage 3 |
| R33 (no-new-clones) | A change that adds a duplicated block or dead code fails in CI. | Given a 60-token block identical to one elsewhere, then CI fails naming both places. | planned: stage 3 |
| R34 (checks-wired) | Every check of the Checks table is wired and fails on a seeded violation. | Given a generated project, then `mise.toml` has a task per check and CI runs them; each fails on its seed (vulnerabilities and freshness need the network and are checked for wiring); a component with diff coverage gets `coverage:diff`. | `integration/test_repo_checks.py`, `integration/test_render_tooling.py`, `unit/test_render_ci.py`, `end-to-end/test_install_slow.py` |
| R35 (commit-message) | The commit-message hook refuses a message that breaks the convention, for any committer. | Given a description over 50 characters, or a body line over 72 that isn't a URL, a trailer or a one-word list item, then the commit is refused. | `integration/hooks/test_commit_msg.py`, `integration/test_apply.py` |
| R36 (not-code) | Not-code folders are left out of code checks and review, never of the secrets scan. | Given `not_code = ["examples"]`, then an edit there isn't linted, a stop needs no test for it, the brief lists it as not reviewed, and a secret added there blocks; an entry that holds a component's folder fails `alpha answers check`. | `unit/test_answers.py`, `unit/test_principles.py`, `integration/hooks/test_stop_checks.py`, `integration/hooks/test_review.py` |
| R37 (item-names) | alpha refuses a numbered item without its name. | Given a ruling, a question, a finding or a plan task with no name, then `alpha build record`, the review record or `alpha plan check` refuses it, saying how to write it. | planned: stage 3 |
| R38 (message-names) | A question or message to the user that names a known id without its name is caught. | Given a ledger with `Ruling 1 (fnv-hash)`, then a question saying `Ruling 1` alone is blocked naming the full form. | planned: stage 3 |

### Tracks

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| R39 (light-track) | `do` works a task by its playbook with no spec files and no whole-branch review, and names the full track. | The do skill and its playbooks write no `research.md`, `specification.md` or `plan.md` and ask for no review of the branch. | Checked by: review |
| R40 (full-track) | `brainstorm` gets a spec approved before anything is built; `plan` gets a plan approved with its mode; `execute` and `autopilot` build it, review at its checkpoints and at the end, and write the build log. | A full-track task leaves a task folder holding `research.md`, an approved `specification.md`, an approved `plan.md` and `build-log.md`, and a review note on the branch's final tree. | Checked by: review |
| R41 (build-record) | `alpha build record` keeps a build's ledger well formed, and `alpha status --build` says how the build is going. | Given a ledger, then `status --build` prints the tasks complete of all, the current task and its age, the last commit, the running agents, the scratch, the disk with the 10 GiB floor, the open questions, the rulings for the user, the blocked tasks and the build state; `alpha build record` refuses a line of no known form, naming the forms. | `unit/test_run_status.py`, `integration/test_status_run.py`, `integration/hooks/test_session_context.py` |
| R42 (build-clean) | `alpha build clean` removes a finished build's ledger, scratch and check trees, and with `--scratch` only the scratch. | Given a finished build, then it removes them and keeps the worktree and branch; with another ledger in the checkout, the heartbeat stays. | `integration/test_status_run.py` |
| R43 (plan-check) | `alpha plan check` reports the plan defects a reader misses. | Given a plan with a `change` path that doesn't exist, a `create` path that does, a stale `Task <N>`, a consumed name no earlier task produces, a checkpoint after the last task, or a subject the commit hook refuses, then it prints each and exits 1; a sound plan prints `ok:`. | `unit/test_plan_check.py`, `integration/test_plan_check_cli.py` |
| R44 (named-agents) | Every agent alpha's prompts start has an alpha agent type, and the read-only ones can't edit files. | Given the plugin's agents, then `researcher`, `spec-checker` and `auditor` disallow `Edit`, `Write` and `NotebookEdit`, and every agent type a prompt names exists. | `unit/test_skills.py` |

### Kit

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| R45 (recipe-proofs) | A drafted or adopted recipe is used only once proven in this clone, and saving one never crashes. | Given a drafted recipe, then `alpha answers check` refuses it until `alpha recipe try` proves it, and again after an edit of it or of the kit recipe it extends; `alpha recipe save` of a recipe without templates saves it or exits 1 saying what is missing. | `integration/test_recipe_cli.py`, `integration/test_adopted_recipes.py`; the extended recipe and save: planned: stage 3 |
| R46 (registry-freshness) | The registry names stale tools and outdated actions. | Given a tool reviewed 181 days ago, then `alpha registry stale` lists it; given an action with a release older than the cooldown, `alpha registry outdated` names it, and not a younger one. | `integration/test_registry.py`, `unit/test_registry_outdated.py` |
| R47 (user-defaults) | `alpha defaults set` puts the user's value over the kit's. | Given `alpha defaults set <key> <value>`, then `alpha defaults show` prints it and a new project's interview recommends it. | `integration/test_defaults.py` |
| R48 (stack-tools) | Each recipe's tools and setup work offline after setup, and a tool a lockfile adds is pinned and logged. | Given a Rust crate with a Windows-only dependency, then the component check passes offline after setup; given `insta` in `Cargo.lock`, then `mise.toml` pins `cargo-insta` at its version and the dependency log has its row. | `integration/test_render_tooling.py`, `end-to-end/test_bootstrap_slow.py` |
| R49 (project-agents) | A project gets the principles reviewer, the consistency reviewer, the committer and the skills commit, decision, review-change, audit and model. | Given a generated project, then `.claude/agents/` and `.claude/skills/` hold them. | `integration/test_apply.py`; the consistency reviewer and model: planned: stage 3 |
| R50 (component-run) | A component may record how it starts, and the docs that list its commands show it; nothing runs it. | Given `components[].run`, then the principles file, `CLAUDE.md` and the README show it and neither CI nor `mise.toml` runs it; an empty or multi-line `run` fails `alpha answers check`. | `unit/test_answers.py`, `unit/test_render_docs.py`, `integration/test_adopted_recipes.py`, `integration/test_rust_workspace.py` |
| R51 (cli-startup) | The CLI runs on Python 3.11 or newer and starts fast; the hooks run on 3.9. | Given Python 3.10, then `bin/alpha` says which Python it needs; `alpha --help` and `alpha session-start` finish within 200 ms; every hook parses on 3.9. | `end-to-end/test_cli.py` |
| R52 (no-snapshots) | No committed file alpha writes holds a file hash or a tree snapshot. | Given a generated, updated and adopted project, then no file alpha wrote holds a `sha256:` digest, a 40- or 64-hex digest, or a list of files with hashes. | `integration/test_apply.py` |
| R53 (model-skill) | The model skill drafts a project's glossary, component map and requirement trace from its code and docs. | Given the skill, then every command and agent it names exists, and adoption names it. | planned: stage 3; what it drafts: Checked by: review |

## Commands

| Command | Does | Exit |
|---|---|---|
| `/alpha:install [folder]` | Acts on the folder state | |
| `/alpha:update [request]` | Syncs; with a request first changes a component or an install answer, or settles product areas | |
| `/alpha:do <task>`, `/alpha:brainstorm <task>`, `/alpha:plan`, `/alpha:execute`, `/alpha:autopilot` | The light and the full track | |
| `/alpha:hooks-off`, `/alpha:purge` | Switch alpha off; only when the user asks | |
| `/audit`, `/model`, `/commit`, `/review-change`, `/decision` | The project's own skills | |
| `alpha status <folder> [--build [<name>]]` | The folder state, or a build's progress | 0 |
| `alpha session-start <folder>` | The plugin's session start | 0 |
| `alpha apply`, `alpha update` `<folder> [--dry-run]` | A sync | 0, 1 refused |
| `alpha bootstrap <folder> [--component …] [--capture-baselines]` | Runs each component's setup and checks | 0, 1 failed |
| `alpha commit <folder> [--body …] [--trailer …]` | Commits a sync and records its render base | 0, 1 refused |
| `alpha update-branch <folder>` | Where an update commits | 0, 1 refused |
| `alpha hooks on`, `alpha hooks off` `<folder>` | The wiring | 0, 1 refused |
| `alpha purge <folder> [--trailer …]` | Removes alpha | 0, 1 refused |
| `alpha answers check`, `alpha answers write <folder> --json …` | The answers | 0, 1 invalid |
| `alpha build record`, `alpha build clean [--scratch]` `<folder> <name>` | A build's ledger and scratch | 0, 1 refused |
| `alpha plan check <folder>` | R43 (plan-check) | 0, 1 defects |
| `alpha adopt survey, gaps, next, start, done, drop <folder>` | The compliance plan | 0, 1 refused |
| `alpha baseline show, capture, tighten <folder>` | Baselines | 0, 1 refused |
| `alpha recipe list, check, try, save`, `alpha registry list, show, stale, outdated`, `alpha defaults show, set` | The kit and the user layer | 0, 1 refused |
| `alpha version` | The kit version | 0 |
