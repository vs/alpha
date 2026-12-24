# alpha: specification

alpha is a Claude Code plugin that installs a development process into a project: principles, the docs that state them, hooks and checks that enforce them, CI, and a test setup per component, with no app code. This file states what a user of alpha observes; how a skill works is in the skill.

## Concepts

One word per concept; a word in a term's Avoid list is used for nothing in alpha's docs, prompts or code.

| Term | Meaning | Avoid | Code |
|---|---|---|---|
| kit | The versioned content of the plugin: defaults, recipes, registry, and the files alpha copies into a project. | | `PLUGIN_ROOT`, `Source` |
| project | A git repository alpha is installed in. | | |
| folder state | What `alpha status` reports about a folder, which decides what install does. | | `status.py` |
| answers | What the interview settled, by area, in `.claude/alpha/project.json`. | | `Answers`, `answers.py` |
| area | A group of answers with one guide: an install area, done before anything is written, or a product area, open until settled. | | `areas.py` |
| settle | Answer a product area and mark it done. | | |
| component | A part of the project built and checked on its own, with a folder, a kind and a stack. | | `Component` |
| stack | The toolchain a component uses: a kit stack (python, typescript, rust) or an adopted one. | | |
| recipe | Per stack, a component's commands, file globs, templates, CI steps and stack rules: a kit recipe, a drafted one for a stack the kit lacks, or an adopted one running a repo's own tools. | preset | `recipes.py` |
| proof | The record that a drafted or adopted recipe passed `alpha recipe try` in this clone. | | `record_proof` |
| registry | The reviewed list of tools alpha may pin, with versions and review dates. | | `registry.py` |
| defaults | The kit's recommendations and fallbacks for answers, with the user layer on top. | | `defaults.py` |
| user layer | The user's own defaults and recipes in `~/.config/alpha/`, never committed. | global config | `user_dir` |
| principle | A rule the project keeps, with an id, a statement, parameters, the components it applies to and its checkers; active or not. | guideline | `principles.py` |
| override | A project's change to a principle, agreed by the user. | | `Override` |
| principles file | `docs/alpha/principles.toml`: the principles and every setting the hooks, checks and reviewer read. | | `load_principles` |
| stack rule | A rule a recipe gives every component of its stack. | | `StackRule` |
| render | The files alpha would write for a project, computed from the answers, the kit and the project files it reads; also computing them. | | `render` |
| render base | The render alpha last committed on this branch's history, kept in local git; the base of each three-way merge. | | `rendered.py` |
| sync | Render, merge each file three ways against the render base by its owner, and write. | regenerate | `apply.py` |
| owner | Who a file alpha writes belongs to: alpha (replaced by every sync), shared (merged three ways), the user (never written), or alpha's records (written only by alpha's commands). | | |
| proposal | alpha's version of a file it may not write, left in `.claude/alpha/state/update/` for a hand merge. | conflict file | `merge.py` |
| adoption | Installing alpha into an existing repo, on the branch `chore/adopt-alpha`. | onboarding | `adopt.py` |
| compliance plan | An adopted project's ordered steps toward its principles, rendered to `docs/alpha/adoption.md`. | adoption plan | `adoption_doc` |
| compliance step | One step of a compliance plan: a phase, a why, the principles it serves and its acceptance conditions. | plan step | `Step` |
| phase | The group that orders compliance steps, P0 (urgent) to P6 (traceability). | | `PHASE_NAMES` |
| baseline | Per file and per rule, the count of legacy findings a check tolerates. | | `baseline.py` |
| ratchet | The rule that a baseline only falls, and the wrapper that runs a check through it. | | `ratchet.py` |
| wiring | What makes the hooks run: alpha's entries in `.claude/settings.json` and git's `core.hooksPath`, or the chained call. | uninstall | `hooks_wiring.py` |
| chain mode | Wiring where the repo's own hook manager calls alpha's commit-message check between `# alpha:begin` and `# alpha:end`. | | `GIT_HOOKS` |
| hook | A script Claude Code or git runs on an event. | | |
| guard | A hook that refuses a tool call before it runs: the command guard (shell) and the file guard (edits). | blocker | `guard_bash.py`, `guard_paths.py` |
| merge gate | The command guard's rule before a push to main or a pull request merge (Rule 16). | merge guard | `check_review` |
| check | A command that passes or fails on the project: a component check or a repository check. | | |
| component check | A check of one component: format, lint, type check, structure or test suite. | | `commands` |
| repository check | A check of the whole repository, such as secrets, spelling or consistency. | | `repo_checks.py` |
| finding | One problem a check or a review reports at a file and line. | | |
| opt-out | A marker in code that turns a lint rule off at one place or in one file: a noqa, type-ignore or disable comment, a Rust `allow` or `expect` attribute. | suppression | `opt_outs` |
| scanner ignore | An entry that tells the vulnerability or secrets scan to pass one finding, with a reason and a review date. | | `review_dates.py` |
| exception | A row of CONTRIBUTING.md's Exceptions table that excuses one path from one rule, with its reason. | | `ExceptionRow` |
| waiver | Claude's recorded reason that a change needs no test (a test waiver) or no doc update (a doc waiver), valid until the file changes. | untested note | `waiver.py` |
| recorded reason | Any sanctioned departure from a rule (Families: Recorded reasons). | escape hatch | |
| remembered result | A check's or review's result kept so it isn't run again while what it judged is unchanged. | | |
| glossary | A project's terms, each with its meaning, the words to avoid for it and the code names that realize it. | dictionary | `area_docs.py` |
| docs map | Code paths and the docs that must change with them. | | `docs_map` |
| dependency log | `docs/alpha/dependencies.md`: each direct dependency with why it was added and the day it was logged. | | `DEPENDENCY_LOG` |
| not-code folder | A folder the answers list as holding no code of the project, such as examples or fixtures. | | `not_code` |
| protected path | A path the guards refuse writes to. | | `protected_glob` |
| risk path | A path whose findings only the user can accept. | | `on_risk_path` |
| review | One run of the principles reviewer over a change, recorded as a review note. | fix check | `review.py` |
| review note | The git note on the reviewed tree holding a review's findings. | | `review_record.py` |
| brief | What `review.py` hands a reviewer: the change, the principles and rules that apply, and the facts to judge. | | `review.py` |
| part | One slice of a change too large for one reviewer, reviewed by its own reviewer. | chunk | `review.py` |
| track | How a task is worked: the light track (`do`, by a playbook) or the full track (`brainstorm`, `plan`, then `execute` or `autopilot`). | | |
| playbook | How a track works one kind of task: feature, bug fix, refactoring, perf, investigation, prototype, pause, session pickup. | | `skills/do/playbooks/` |
| task folder | `docs/alpha/<features, bug-fixes, refactorings or perf>/<date>-<name>/`: a full-track task's research, spec, plan and build log. | feature folder | |
| product specification | What the project does: `docs/alpha/specification.md`, or the project's own doc it links to. | | |
| task spec | A full-track task's `specification.md`, approved by the user before planning. | design doc | |
| requirement | One behavior a specification promises, with an acceptance check and its tests: `R<n> (<name>)` in a product specification, `F<n> (<name>)` in a task spec. | spec item | |
| acceptance check | A requirement's Given, when, then, which a test runs. | | |
| plan | A full-track task's `plan.md`: its tasks, each one commit. | | `plan_check.py` |
| build | Carrying out a plan, natively, with subagents or by autopilot. | | `run_status.py` |
| ledger | A build's working record, `.claude/alpha/notes/<task folder name>/progress.md`. | | |
| ruling | A decision a build made on its own, with its scope and class, recorded in the ledger. | | |
| question | A ruling or need that waits for the user, `Q<n>` in the ledger. | | |
| checkpoint | A plan task after which the build runs a review before going on. | | |
| heartbeat | The file whose time shows that a build's agents are still at work. | | |
| worktree | A checkout of a branch under `.claude/worktrees/<name>`, where a build runs apart from the user's checkout. | sandbox | |
| scratch | `<git dir>/alpha/tmp/<task folder name>/`: a build's check trees and temporary files. | | `scratch_dir` |
| build log | `build-log.md` in a task folder: the ledger's rulings, questions and review lines, outliving it. | | |
| agent | A Claude Code subagent alpha starts for one job by its alpha agent type: researcher, spec-checker, auditor, implementer, task reviewer, orchestrator, principles reviewer, consistency reviewer. | general-purpose agent | `agents/` |
| main | The default branch: origin/HEAD's, else `main`, else `master`. | | `gitops.py` |

## Rules

Each rule holds everywhere alpha acts; tables and requirements don't repeat it.

1. **The answers are the source.** Every file alpha writes is its render: computed from the answers, kit, date and project files it reads (lockfiles, dependency log, licence). A file alpha owns changes only through the answers or the kit.
2. **One sync.** Writing alpha's files is a sync: render, find the render base, merge each file by its owner, write, and record the render as the new render base once committed. A new project, an adoption, an update, a kit upgrade and a fresh clone differ only in render base and branch. Without a render base, a missing file is new, one equal to the render unchanged, one that differs a proposal; a component whose folder holds its recipe's manifest, or whose recipe is adopted, isn't new.
3. **Owners.** alpha's own files are replaced by every sync and deleted when the kit retires them. Shared files merge three ways, a conflict becoming a proposal. A path the repo had before adoption, outside alpha's own folders, is the user's: alpha proposes its version, never writes it, and skips it once deleted; in `.claude/settings.json` and `.gitignore` alpha still merges its entries and lines, keeping the user's.
4. **Plan first, then write.** An operation that writes several files (a sync, a purge) works out every write in memory and writes nothing when one fails, naming the file and what to do.
5. **Uncommitted work is the user's.** alpha never commits, overwrites or deletes a file holding changes alpha didn't make, and never stashes or resets; an operation that needs such a file refuses, naming it.
6. **Local records stay local.** Render bases, review notes and `core.hooksPath` live in local git, never pushed; a fresh clone starts with hooks off, no render base and no review.
7. **Areas.** An install area is done before anything is written. A product area stays open until the user settles it, at install or by `/alpha:update <area>` or `/alpha:model`, and a principle it settles stays inactive meanwhile.
8. **Principles.** A principle is active when the project has what it applies to and its settling area is done; an agreed override changes what it demands. Each names its checkers, which run at the scopes the Checks table gives.
9. **Hooks bind Claude; CI binds everyone.** Hooks check Claude's work as it happens and refuse what switches a check off. Checks that must hold before main also run in CI.
10. **Guards stop habits, not evasion.** The guards refuse the habitual ways to skip a check, switch the hooks off or rewrite main. They find the project by `.claude/alpha/hooks/` and work without a readable principles file; then the merge gate blocks. The commands that switch alpha off run only when the user asks.
11. **Each session answers for its own changes.** A session's stop checks only the files its own tool calls and its subagents changed; one that changed nothing stops unchecked. In an autopilot worktree the orchestrator's stop checks every file there and the user's session checks none.
12. **A remembered result lasts while what it judged is unchanged.** It is kept with the content and command it judged and is void once either changes. A failure is remembered only when nothing but that content can cause it.
13. **Every recorded reason is explicit.** It names what it excuses, the rule, why, who granted it and when it lapses. An opt-out outside not-code folders needs an exception naming its path and rule; an exception names a path that exists and a rule that is on.
14. **Claims name what exists.** A doc that says a test, a lint, a path, a term or a requirement enforces or realizes something names one that exists. Records (task folders, `CHANGELOG.md`) aren't read for this.
15. **One vocabulary.** alpha's docs, prompts and the names its code defines use the glossary's terms; a word on an Avoid list is a finding, under Rule 14's carve-out.
16. **Before main.** A change reaches main only when its tree is reviewed with no open findings and the test suites of the components it changed passed on its current files.
17. **A review never loops.** A review covers what changed since the last reviewed tree, leaving out alpha's own writes and records (the install record, each compliance step's status and branch), the build log and not-code folders. Findings get a follow-up review, which judges them and files new ones only on what changed since. A build runs one follow-up per review; what it leaves open the user fixes or accepts. A change too large for one reviewer is reviewed in parts, done once all are recorded.
18. **The user decides product and principle.** Only the user approves a change to what the product does, an override, a dropped or changed requirement, or accepting a finding on a risk path. Everything else that is reversible, Claude decides and records. What is committed or published states the decision, never the user's chat words or a close paraphrase.
19. **Names, not numbers.** Every numbered item alpha keeps (requirement, ruling, question, finding, plan task, compliance step) carries a name of two or three kebab-case words and is shown to the user with it. Branches and worktrees are named for their work, with no date, number or hash; alpha asks when it can't derive one.
20. **A build trusts its record.** A build resumes from its ledger and git, never from memory; a completed task is never redone; every departure from the plan is a ruling, and one touching the product or a principle becomes a question to the user.
21. **A build doesn't wait.** A build stops only for what the Build states and stops table lists; everything else is a ruling.
22. **Named agents.** Every agent alpha starts has an alpha agent type and a description naming its job.
23. **Errors say what to do.** Every refusal and error names the problem and how to proceed. A refusal changes nothing; an unfinished cleanup names what is left.
24. **Outside calls are bounded.** Every outside call has a timeout, and an answer alpha can't get counts as a refusal, never a pass, except at session start, which only advises and stays silent.
25. **Not code isn't checked as code.** Not-code folders are left out of component checks, waivers, review, the consistency, duplication and dead-code checks, never out of the secrets scan or the other repository checks.
26. **Complexity only falls.** New code stays under each function measure its recipe sets; a file's legacy findings, under its baseline, may only fall; a tool's rule the baseline has no entry for yet is captured as legacy once, when a kit update turns it on.
27. **Prompts own procedure.** A skill or agent prompt holds how a job is worked; the product specification holds what a user observes. A test checks that a prompt names only what exists, never its wording, except the ban in Rule 18.

## Families

Each table lists every case of its kind.

### Folder states

The first row that holds is the state.

| State | When | install does |
|---|---|---|
| `missing` | The path isn't a folder | Creates it, or refuses a file |
| `hooks-off` | Installed, wiring not in place (a fresh clone too) | Switches the hooks on, asking nothing |
| `installed` | Installed, hooks on | Carries out the next compliance step, or points to `/alpha:update` |
| `interview` | Answers or a saved survey, nothing installed | Resumes the interview at the first area not done |
| `empty` | Nothing but `.DS_Store`, `.claude/settings.local.json` and alpha's working data | Sets up a new project on `main` |
| `not-a-repo` | Files but no git repository | Refuses, saying to run `git init` and commit |
| `uncommitted` | Files but no commit, a dirty tree, or a detached HEAD | Refuses, saying to commit or switch to a branch |
| `adopting` | `chore/adopt-alpha` exists and isn't checked out | Says to switch to it |
| `existing` | A repo with commits, a clean tree, HEAD on a branch | Adopts it on `chore/adopt-alpha` |

### Areas

| Area | Kind | Settles |
|---|---|---|
| identity, components, testing, documentation, build, security, dependencies, releases, git, agent workflow | install | what is written at install |
| requirements, architecture (with the glossary), errors, design language, ui, accessibility, observability, data, performance, auth | product | the principles whose `settled_by` names it |

### Files by owner

| Files | Owner | A sync |
|---|---|---|
| `.claude/alpha/hooks/`, `checks/`, `githooks/`, alpha's agents and skills under `.claude/` | alpha | replaces; deletes one the kit retired |
| alpha's hook entries and permissions in `.claude/settings.json` | alpha | replaces those, keeps the user's |
| `CLAUDE.md`, `README.md`, `LICENSE`, `CHANGELOG.md`, `CONTRIBUTING.md`, `docs/alpha/*.md`, the principles file, `mise.toml`, tool configs, CI workflows, component scaffolding | shared | merges three ways; a conflict is a proposal |
| `.gitignore` | shared | merges by lines |
| the answers, alpha's install record, the compliance plan (`project.json`, `installed.json`, `adoption.json` under `.claude/alpha/`), baselines | alpha's records | written by `alpha answers write`, `adopt`, `baseline` and the sync |
| `.claude/alpha/state/`, `.claude/alpha/notes/` | alpha's working data, per clone | never synced; ignored by git; purge deletes it |
| a path the repo had before adoption that alpha would write, and everything else | the user | never writes; proposes for the first |

A merge's outcome per file is one of `new`, `change`, `merge` (the user's edits kept), `conflict` (a proposal), `deleted` (retired by the kit), `stale` (no longer rendered: the user deletes it), `skipped` (the user deleted it).

### Checks

| Check | Runs |
|---|---|
| format, lint (with the complexity measures) | on each edit of the component's files (Rust: at stop, as its type check); in CI |
| type check, structure (with the import contracts of the calls the architecture lists) | at stop; in CI |
| test suite | before main (remembered pass); in CI |
| diff coverage, when the testing answers gate it | in CI on a pull request; `mise run coverage:diff` |
| secrets | at stop on added lines; in CI on pull requests over the tree |
| actions, spelling, Markdown, links, agent config, consistency, palette (once the design language enforces one) | at stop when a changed file matches; in CI on pull requests |
| immutable migrations (once data has migration paths) | at stop; in CI on pull requests |
| SQL lint (once data has migration paths), baselines (once there are any), duplication, dead code (once a component is Python) | in CI on pull requests |
| vulnerabilities, review dates | in CI on pull requests and weekly |
| online links, toolchain freshness | in CI weekly |
| commit message | on each commit (git hook) |

The consistency, duplication, dead-code and Rust crate checks print findings as `<file>:<line>: <check>/<rule>: <what is wrong and how to fix it>` and exit 1.

### Hooks

| Event | Hook | Job |
|---|---|---|
| SessionStart | session start | records the session's start and prunes records unwritten for 30 days; says where the docs, exceptions and overrides are and the code-writing principles; warns when the wiring or the principles file is broken |
| SessionStart (plugin), on startup, resume and clear | plugin session start | asks before updating a project behind the plugin |
| PreToolUse Bash | command guard | refuses what Rule 10 and R21 (command-guard) name and the merge gate's misses; moves the heartbeat |
| PreToolUse Edit, Write, MultiEdit | file guard | refuses writes to protected paths, the wiring and alpha's files, a test skip, loosened strictness, a catch-all handler, an opt-out Rule 13 forbids, and a subagent's edit of Claude Code's settings; asks before an edit of the principles file |
| PreToolUse AskUserQuestion, Stop | names check | refuses a question, or follows up a message, that names an id without its name |
| PostToolUse Edit, Write, MultiEdit, NotebookEdit | post-edit | formats and lints the file, records it for the session |
| PreToolUse, PostToolUse and PostToolUseFailure Bash | shell record | records the files a command changed for the session |
| Stop, SubagentStop | stop checks | runs the stop checks on the session's or subagent's own files, blocking at most three times in a row, for a secret every time |
| SubagentStop of a reviewer | review record, consistency record | records its report |
| SubagentStart, StopFailure | build record | records a build's running agents, gives them the build's rules, and records an orchestrator's API failure |
| UserPromptSubmit | accept | marks a risk-path finding accepted on the user's exact `accept F-<id>` |
| commit-msg (git) | commit message | refuses a message that breaks the convention |

### Recorded reasons

| Reason | Kept in | Excuses | Granted by | Lapses when |
|---|---|---|---|---|
| override | the answers | a principle's demand | the user | the user changes it |
| exception | CONTRIBUTING.md's Exceptions table | one path from one rule | Claude, judged by review | its path or rule is gone |
| opt-out | the code | one place or file from lint rules | an exception naming it, or a not-code folder | its rule stops firing |
| scanner ignore | `osv-scanner.toml` beside its lockfile, `.betterleaksignore` | one vulnerability or secret finding | Claude, with a reason and a review date | its review date passes |
| test waiver, doc waiver | `.claude/alpha/state/` | a change from needing a test or a doc | Claude, judged by review | the file changes or reaches main |
| accepted finding | the review note | one finding | Claude by an `Accepts:` trailer the follow-up review upholds; on a risk path only the user | never |
| baseline | `.claude/alpha/baselines/` | legacy findings | the adoption, or the user when a kit upgrade adds a check | each count falls |
| `shortcut:` note | the code | a deliberate limit, never a principle | Claude, judged by review | the load crosses its limit |
| ruling | the ledger, then the build log | a build's departure from its plan | Claude; the user for product and principle | never |

### Remembered results

| Result | Kept in | Judged | Void when |
|---|---|---|---|
| review note | `refs/notes/alpha-review` | a tree | never |
| consistency findings | `.claude/alpha/state/consistency.json` | HEAD's tree | it changes |
| test pass, component check pass, repository check result | `.claude/alpha/state/` | the files and the command | either changes |
| proof | `.claude/alpha/state/proofs.json` | a recipe and its checks from the kit recipe it extends | either changes |
| render base | `refs/alpha/rendered`, `refs/notes/alpha-rendered` | the render | the next committed sync |
| brief | `<git common dir>/alpha/briefs.json` | a tree and its parts | the tree is reviewed |

### Build states and stops

| State | When |
|---|---|
| `live` | an agent's shell command, a commit, an edit, a ledger line or the heartbeat moved in the last 20 minutes |
| `stopped` | none moved for 20 minutes and a task is left: autopilot resumes it without asking |
| `finished` | quiet as long, with no task left |
| `interrupted` | the last `Build:` line says so: an API failure, a hand-back, or run needs not yet met |

A build stops for: an irreversible or destructive action, a security-sensitive action, a side effect outside the checkout, a plan broken beyond guessing, a run need not met, a denied action, a task blocked after five fix rounds (with the tasks that consume it), and disk under the 10 GiB floor until its scratch is cleaned.

### Ledger lines

The first line is `# Ledger: <plan path>`; a hook writes an API failure's when it can, and `alpha build record` every other, stamping the UTC time, numbering rulings and refusing unknown forms.

| Line | Form |
|---|---|
| task done | `Task <N> (<name>): complete (commits <a>..<b>, tests: <command> → <result>[; also: <paths>])` |
| ruling | `Task <N> (<name>): Ruling <k> (<name>) [<product, principle or build> <none, low, medium or high>]: <what> — <why> — <cost if wrong>` |
| delta | `Task <N> (<name>): Delta: <spec or plan> <anchor>: "<before>" -> "<after>"` |
| question | `Q<n> (<name>): <task>: <confirmation, deviation, decision or principle>: <question> — provisional: <what was built> — affects: <tasks> — covers: <rulings>`; `Q<n> amended: <question>`; `Q<n>: answered — <answer> — <kept or rework>` |
| blocked, denied, paused | `Task <N> (<name>): blocked — <why>`, `… denied — <tool and target> — <reason>`, `… paused — <branch>` |
| orchestrator fix | `Task <N> (<name>): orchestrator fix <commit> — <why>` |
| pre-flight | `Pre-flight: Task <M> consumes Task <N>'s <name>: match` or `mismatch — <how>`; `Pre-flight: no shared interfaces` |
| checkpoint | `Checkpoint after Task <N>: <review or consistency> — <findings> — recorded` or `not recorded`, `… fixed <id or consistency> (<name>) — <test or document>`, `Checkpoint review after Task <N>: complete — …` |
| final review | `Final: …`, its consistency and fixed lines as a checkpoint's |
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
| committed | alpha's records, `docs/alpha/`, the root docs, `mise.toml`, tool configs, CI, `.gitignore`, `.claude/settings.json`, alpha's own files, component scaffolding |
| local git, never pushed | `refs/alpha/rendered`, `refs/notes/alpha-rendered`, `refs/notes/alpha-review`, `core.hooksPath` |
| gitignored, per clone | `.claude/alpha/state/` (proofs, waivers, saved wiring, proposals, remembered results, session records), `.claude/alpha/notes/` (ledgers, heartbeat, reports), `<git common dir>/alpha/` (briefs, locks), scratch |
| outside the project | the kit, the user layer |

## Requirements

A Test cell names the files under `tests/` holding the requirement's tests, each named for it: `test_R<n>_…` in Python, `test_r<n>_…` in Rust, a TypeScript title that starts with `R<n>` and a space; `planned` marks one with no test yet, never reported as untested; `Checked by: review` one no program can test.

### Install and adoption

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| R1 (new-project) | install in an empty folder sets up a new project from the install answers. | Given an empty folder and finished install answers, when `alpha apply`, `alpha bootstrap` and `alpha commit` run, then the tree holds the files of the Files by owner table and no app code, every check passes, and the tree is clean on `main`. | `integration/test_apply.py`, `end-to-end/test_install_slow.py` |
| R2 (folder-states) | `alpha status` tells each folder state apart. | Given a folder in each state of the Folder states table, then `alpha status <folder>` prints that state; a worktree running the main checkout's hooks is `installed`. | `integration/test_status.py` |
| R3 (repo-adoption) | An adoption installs on its own branch with the repo's legacy findings baselined, and never writes the repo's own files. | Given a clean repo with legacy lint findings and its own `CLAUDE.md`, `README.md` and `LICENSE`, when `alpha apply`, `alpha bootstrap --capture-baselines` and `alpha commit` run, then alpha's files are committed on `chore/adopt-alpha`, the legacy findings pass, a new finding fails, fixing one lowers its baseline, the three files are unchanged with alpha's versions as proposals, and the plan is `docs/alpha/adoption.md`. | `integration/test_adopt.py`, `integration/test_baseline.py`, `integration/checks/test_diff_checks.py`, `integration/checks/test_ratchet.py`, `end-to-end/test_adopt_slow.py` |
| R4 (compliance-steps) | An adopted project's compliance plan is worked one step at a time, and a step is done only when its acceptance holds. | Given a pending step, then `alpha status` prints `installed` with the step `alpha adopt next` names, or why the plan can't be read; `alpha adopt done` refuses while any acceptance condition fails; `alpha adopt drop` needs a reason. | `integration/test_status.py`, `integration/test_adopt_steps.py` |
| R5 (install-areas) | Install needs only the install areas. | Given the ten install areas done and every product area open, or one settled, then `alpha answers check` prints ok; an open install area is refused, naming it; given a component with a UI and ui and accessibility open, `visual-system` and `accessibility` are inactive. | `unit/test_answers.py`, `unit/test_principles.py` |
| R6 (docs-layout) | alpha writes the process into `CONTRIBUTING.md`, renders the root docs, and puts every other doc under `docs/alpha/`, linking to the project's own doc for an area that has one. | Given a generated project, then `CONTRIBUTING.md` opens with how alpha runs the project, `README.md` holds the name, purpose and each component's commands, `LICENSE` the chosen licence, and no other file under `docs/` is alpha's; given answers naming `docs/GLOSSARY.md` and `docs/deps.md`, alpha's glossary links to the first and the stop checks read the second as the dependency log. | `unit/test_render_docs.py`, `integration/test_apply.py`, `integration/hooks/test_stop_checks.py` |
| R7 (product-areas) | `/alpha:update <area>` settles a product area: its sections appear and its principles turn on. | Given ui and performance open, when both are answered, marked done and `alpha update` runs, then `docs/alpha/specification.md` has their sections and no longer lists them open, and their principles are active. | `integration/test_update.py` |

### Sync

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| R8 (update-keeps-edits) | An update applies a changed answer or a newer kit and keeps the user's edits. | Given a hand edit in `CLAUDE.md`, when a component is added or the commit scopes change and the update is committed, then the change is applied, the edit survives, and a second `alpha update --dry-run` prints nothing to change; given a kit that changes another part of `CONTRIBUTING.md` and renames a hook, both changes merge and the old hook file is gone; list lines both sides inserted at one place are both kept, the user's first. | `integration/test_update.py`, `unit/test_merge.py` |
| R9 (render-base) | The render base follows the branch's history and survives a squash; a discarded update is offered again. | Given an update discarded before `alpha commit`, the next dry run lists its changes again; an update on branch B ignores a render committed only on branch A; after alpha's commits are squashed, the squash's tree finds the render; `log.showSignature` doesn't break the search; a folder inside another repository has no render base, and a project reached by another path (a symlink, another letter case) or whose folder name ends in a space keeps its base. | `integration/test_update.py` |
| R10 (fresh-clone) | A clone without a render base syncs like the clone it came from. | Given a `git clone` of a generated project, when `alpha update --dry-run` runs, then it prints nothing to change and names no new component. | `integration/test_update.py` |
| R11 (commit-groups) | `alpha commit` commits an install in groups and an update as one commit with a why, and refuses while a proposal for a file alpha wrote is unmerged. | Given an added component, `alpha commit --body "<why>"` makes one commit of alpha's writes, the component's folder and its lockfile, subject `chore: Add the <name> component` (`Add the <a> and <b> components`, `Add <n> components`; with none `chore: Update alpha's files`) and one `- <label>: <paths>` line per group; an update without `--body`, or an install with it, exits 1 committing nothing; files committed by hand first still get their render recorded; with such a proposal unmerged it refuses, naming it. | `integration/test_update.py`, `integration/test_generate.py`, `end-to-end/test_bootstrap_slow.py` |
| R12 (new-component) | Adding a component names the project's own principles that leave it out and proposes its docs-map rows. | Given a principle alpha doesn't write with `components = ["model", "extract"]`, when `vm` is added, then the dry run names that principle and how to add `vm`, and proposes `vm`'s docs-map rows from an existing component's; an unreadable principles file is named in a note. | `integration/test_update.py` |
| R13 (update-branch) | In a project with feature branches an update commits on `chore/update-alpha` from main, and never resets, buries or lands beside another update. | Given each refusal of `alpha update-branch` (a waiting update, a detached HEAD, the branch in another worktree or unmerged, no local main, uncommitted tracked files), it exits 1 naming what to do; otherwise it prints `here`, `new <main>` or `renew <main>` and changes nothing. | `integration/test_status.py` |
| R14 (version-gap) | A session in a project behind the plugin asks before updating it; one ahead says to update the plugin; a waiting update is named. | Given a project behind the plugin, `alpha session-start` prints a `systemMessage` naming both versions and an `additionalContext` telling Claude to ask once before the first request; ahead, it names `claude plugin update alpha@alpha`; with a newer update on `chore/update-alpha`, it names that branch. The plugin's hook runs only where `project.json` exists, finds it from a subfolder, and is silent when Python fails. | `unit/test_kit_gap.py`, `integration/test_status.py`, `integration/test_plugin_hook.py` |

### Wiring

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| R15 (hooks-off) | `alpha hooks off` removes alpha's wiring and nothing else; in chain mode the hook manager keeps its `core.hooksPath`. | Given a `settings.json` with the user's own hook and permissions, then no hook names `.claude/alpha/hooks/`, the user's entries stay, `core.hooksPath` is unset, no file is deleted and HEAD is unchanged; in chain mode the marked snippet moves out and a bad commit message passes; without markers it names the line to remove by hand. | `integration/test_hooks_wiring.py` |
| R16 (hooks-on) | `alpha hooks on` restores the wiring as it was. | Given a project after `alpha hooks off` in either mode, then the hook entries are back with the user's unchanged and `core.hooksPath` or the snippet is restored. | `integration/test_hooks_wiring.py` |
| R17 (wiring-guards) | The guards block every habitual way to switch the hooks off but `alpha hooks off`, with or without the principles file. | Each is blocked naming `/alpha:hooks-off`: an edit removing an alpha hook entry, `disableAllHooks`, an edit under `.claude/alpha/` outside `notes/`, a shell write, `git rm`, `git mv`, `git checkout <rev> --` or `git restore --source` on the wiring or the principles file, and `git config core.hooksPath`; adding a permission passes, and so does `alpha hooks off`. | `integration/hooks/test_guard_bash.py`, `integration/hooks/test_guard_paths.py` |
| R18 (purge-removes-alpha) | `alpha purge` removes alpha in one commit, keeps the project building and every kept file alpha wrote clean of alpha, and never touches the user's work. | Given a generated project with two components and edited alpha files, then alpha's files, its refs and notes, and the rendered docs under `docs/alpha/` are gone, `settings.json` too when only alpha's entries were in it, the task folders stay as records, no kept file alpha wrote names a removed path, every check passes, and HEAD is one `chore: Remove alpha` commit; it names the baselined checks that report legacy findings again; an uncommitted change to a file it touches, an unfinished update, or a file it can't clean stops it. | `integration/test_purge.py`, `unit/test_purge_removers.py`, `end-to-end/test_purge_slow.py`, `unit/test_owners.py` |

### Enforcement

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| R19 (edit-checks) | Each edit is formatted and linted, complexity measures included. | Given an edit of a source file, post-edit formats and lints it; given a new Python function of McCabe complexity 12, it blocks naming `C901`. | `integration/hooks/test_post_edit.py`, `integration/test_baseline.py`, `unit/test_recipes.py`, `end-to-end/test_complexity_slow.py` |
| R20 (stop-checks) | At its stop a session's own changed files are checked: secrets, a test or doc not changed without a waiver, a dependency without a log entry, an edited migration, the type and structure checks, and the stop repository checks; never a review or a test suite. | Given changed source with no test, the stop blocks until a test changes or a waiver names the file; two sessions each check only their own files; 2,000 unreviewed lines ask for no review; a dependency folder git doesn't ignore is skipped and named once, and the repository checks wait; a secret added under `diff.noprefix` is found; changed files block while the principles file, or git's diff to scan, can't be read. | `integration/hooks/test_stop_checks.py`, `integration/hooks/test_bash_files.py` |
| R21 (command-guard) | The command guard refuses `--no-verify`, a plain force push, any rewrite of main, writes to review notes and moving them between clones, a subagent's write to Claude Code's settings, and any write by the principles or consistency reviewer; a command it can't parse is refused with what to rewrite. | Given each, the guard blocks with its reason; `git push --force-with-lease` to a feature branch passes. | `integration/hooks/test_guard_bash.py`, `integration/hooks/test_guard_paths.py` |
| R22 (merge-gate) | The merge gate holds Rule 16 before a push to main or a pull request merge, and blocks when it can't tell. | Given unreviewed files, the gate blocks naming the reviewer; a clean note and a test pass let it through, and so does nothing to review; uncommitted tracked files, a PR whose branch isn't checked out here, a PR head that differs from HEAD, `gh` that can't say, or no readable principles file block it. | `integration/hooks/test_review.py`, `integration/hooks/test_worktrees.py`, `integration/hooks/test_guard_bash.py` |
| R23 (review-scope) | A review's scope is Rule 17's, its last reviewed tree found in history. | Given notes on B's tree and commits after, the brief holds only files changed since B, not main's merged files nor what Rule 17 leaves out; deleted files by name only; a bumped submodule as changed; with no note, the branch since its merge base with main; after a rebase, the newest note for the branch. | `integration/hooks/test_review.py` |
| R24 (follow-up-review) | A follow-up review works as Rule 17 says. | Given open findings F-1 on `a.py` and F-2, and commits that fix F-1 at line 1, accept F-2 by trailer and add `c.py`, the brief lists both findings, reviews `c.py` and lists `a.py: 1`; a new finding on another line of `a.py` is sent back. | `integration/hooks/test_review.py`, `integration/hooks/test_review_record.py` |
| R25 (review-parts) | A change over 1,500 diff lines is reviewed in parts, each file whole, source before tests before docs. | Given 2,424 diff lines with one 1,606-line file, `review.py parts` lists 2 parts, that file alone; plain `review.py brief` refuses; when part 1 records, the gate blocks naming part 2. | `integration/hooks/test_review.py`, `integration/hooks/test_review_record.py` |
| R26 (review-notes) | A review is recorded only by its hook, as a note on the reviewed tree from any worktree. | Given a reviewer's json for a tree a brief handed out, the note holds it; a tree no brief handed out is refused; Claude's `git notes` writes on the ref, pushes of `refs/notes/`, and Bash runs of either record hook are blocked. | `integration/hooks/test_review_record.py`, `integration/hooks/test_guard_bash.py` |
| R27 (risk-accept) | Only the user accepts a finding on a risk path, by the exact prompt `accept F-<id>`, with or without its name; a wrong name accepts nothing. | Given an open risk-path finding, a trailer leaves it open, the exact prompt accepts it, any other accepts nothing, and a short near miss says so. | `integration/hooks/test_accept.py` |
| R28 (brief-facts) | The brief hands the reviewer facts to judge: the rules each principle cites, `shortcut:` notes, waivers, complexity findings added and removed with the functions beside them, new clones, names no glossary term lists, opt-outs added. | Given a principle citing `(G6)` and a doc heading `G6. Ordered collections only`, the brief quotes it; given a change removing a `C901` finding from `f` and adding `g`, `## Complexity removed` names them. | `integration/hooks/test_review.py`, `integration/hooks/test_complexity.py`, `integration/hooks/test_additions.py`, `unit/test_recipes.py` |
| R29 (consistency-check) | The repository check `consistency` holds Rules 13 to 15. | Given an opt-out without an exception, an exception for a lint that is off, an "Enforced by" name that doesn't exist, a docs-map key that matches nothing, a dead cited doc path, a word on an Avoid list, a dead requirement id or a requirement no test names, it fails with one finding each; a baseline for it adds the compliance step `p5-baseline-consistency`. | `unit/test_core_areas.py`, `unit/test_render_area_docs.py`, `integration/checks/test_consistency.py`, `integration/test_repo_checks.py`, `integration/test_adopt_steps.py` |
| R30 (consistency-review) | At a build's checkpoints and end, and in an audit, the consistency reviewer reads the whole specification and glossary if either changed; a finding is recorded only with two verbatim quotes and a second agent's confirmation, and blocks no merge. | Given a finding whose quote isn't in its file, or judged only by its own agent, or after HEAD's tree changed, the record refuses it; given another agent's yes, `consistency.json` holds it. | `unit/test_skills.py`, `integration/hooks/test_consistency_record.py`, `integration/hooks/test_guard_bash.py` |
| R31 (component-edges) | The calls the architecture lists between components of one stack, and between a component's packages, become import contracts in its structure check: an import the map doesn't list fails naming the edge, and `alpha answers check` refuses a cycle, naming its path, unless `workspace` is `false`. | Given `api` calling `core`, when `core` imports `api`, the structure check fails naming the edge. | `unit/test_core_areas.py`, `unit/test_principles.py`, `unit/test_recipes.py`, `unit/test_render_area_docs.py`, `integration/test_python_workspace.py`, `integration/test_rust_workspace.py`, `integration/test_update.py`, `integration/test_render_tooling.py`, `integration/test_purge.py`, `integration/checks/test_crate_edges.py`, `unit/test_owners.py`, `unit/test_purge_removers.py`, `integration/hooks/test_common.py`, `end-to-end/test_bootstrap_slow.py` |
| R32 (no-new-clones) | A change that adds a duplicated block, an unused function or unreachable code fails in CI. | Given a 60-token block identical to one elsewhere, CI fails naming both places; given a function nothing uses, it fails naming its line. | `integration/checks/test_diff_checks.py`, `integration/checks/test_dead_code.py`, `integration/test_repo_checks.py`, `integration/test_update.py`, `integration/test_adopt_steps.py`, `end-to-end/test_complexity_slow.py` |
| R33 (checks-wired) | Every check of the Checks table is wired and fails on a seeded finding. | Given a generated project, `mise.toml` has a task per repository check and per component and CI runs them; each fails on its seed (network checks are checked for wiring); diff coverage gets `coverage:diff`; `settings.json` allows each stack's commands; lychee retries, and scheduled scans get the token. | `integration/test_repo_checks.py`, `integration/test_render_tooling.py`, `unit/test_render_ci.py`, `unit/test_render_settings.py`, `unit/test_render_docs.py`, `end-to-end/test_install_slow.py` |
| R34 (commit-message) | The commit-message hook refuses a message that breaks the convention, for any committer. | Given a description over 50 characters, or a body line over 72 that isn't a URL, a trailer or a one-word list item, the commit is refused. | `integration/hooks/test_commit_msg.py`, `integration/test_apply.py` |
| R35 (not-code) | Not-code folders are left out as Rule 25 says, and named in the docs. | Given `not_code = ["examples"]`, an edit there isn't linted, its opt-out passes, a stop needs no test for it, the survey skips it, the brief lists it as not reviewed, a clone there passes, the docs name it, and a secret added there blocks; an entry holding a component's folder fails `alpha answers check`. | `unit/test_answers.py`, `unit/test_principles.py`, `unit/test_render_docs.py`, `integration/test_adopt_survey.py`, `integration/hooks/test_post_edit.py`, `integration/hooks/test_guard_paths.py`, `integration/hooks/test_stop_checks.py`, `integration/hooks/test_review.py`, `integration/checks/test_diff_checks.py`, `integration/checks/test_dead_code.py` |
| R36 (item-names) | alpha refuses a numbered item without its name. | Given a ruling, question, finding, plan task or product requirement with no name, `alpha build record`, the review record, `alpha plan check` or `alpha answers check` refuses it, saying how to write it. | `unit/test_answers.py`, `unit/test_plan_check.py`, `unit/test_run_status.py`, `integration/test_status_run.py`, `integration/hooks/test_review_record.py` |
| R37 (message-names) | A question or message to the user naming a known id with its name nowhere in it is caught. | Given a ledger with `Ruling 1 (fnv-hash)`, a question saying `Ruling 1` alone is blocked naming the full form. | `integration/hooks/test_message_names.py` |

### Tracks

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| R38 (light-track) | `do` works a task by its playbook with no spec files and no whole-branch review, and names the full track. | The do skill and its playbooks write no `research.md`, `specification.md` or `plan.md` and ask for no review of the branch. | Checked by: review |
| R39 (full-track) | `brainstorm` gets a task spec approved before anything is built; `plan` gets a plan approved with its mode; `execute` and `autopilot` build it, review at its checkpoints and at the end, and write the build log. | A full-track task leaves a task folder with `research.md`, an approved `specification.md`, an approved `plan.md` and `build-log.md`, and a review note on the branch's tree before the build log. | Checked by: review |
| R40 (build-record) | `alpha build record` keeps a build's ledger well formed, and `alpha status --build` says how the build is going. | Given a ledger, `status --build` prints the tasks complete of all, the current task and its age, the last commit, the running agents, the scratch, the disk against the 10 GiB floor, the open questions, the rulings for the user, the blocked tasks and the build state, and exits 1 with no ledger; `build record` refuses a line of no known form, naming the forms; an orchestrator's API failure marks the build interrupted; a build's subagents get its rules in under 2,000 characters. | `unit/test_run_status.py`, `unit/test_render_settings.py`, `unit/test_skills.py`, `integration/test_status_run.py`, `integration/hooks/test_session_context.py`, `integration/hooks/test_stop_failure.py`, `integration/hooks/test_guard_bash.py` |
| R41 (build-clean) | `alpha build clean` removes a finished build's ledger, scratch and check trees, and with `--scratch` only the scratch. | Given a finished build, it removes them and keeps the worktree and branch; with another ledger in the checkout, the heartbeat stays. | `integration/test_status_run.py` |
| R42 (plan-check) | `alpha plan check` reports the plan defects a reader misses. | Given a `change` path that doesn't exist, a `create` path that does, a stale `Task <N>`, a consumed name no earlier task produces, a checkpoint after the last task, or a subject the commit hook refuses, it prints each and exits 1; a sound plan prints `ok:`. | `unit/test_plan_check.py`, `integration/test_plan_check_cli.py` |
| R43 (named-agents) | Rule 22 holds in alpha's prompts, and the read-only agents can't edit files. | `researcher`, `spec-checker` and `auditor` disallow `Edit`, `Write` and `NotebookEdit`, and every agent type a prompt names exists. | `unit/test_skills.py` |

### Kit

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| R44 (recipe-proofs) | A drafted or adopted recipe is used only once proven in this clone, and saving one never crashes. | Given a drafted recipe, `alpha answers check` refuses it until `alpha recipe try` proves it, and again after an edit of it or of a check from the kit recipe it extends; `alpha recipe save` of a recipe without templates saves it or names what is missing, and refuses an adopted one, saying why. | `integration/test_recipe_cli.py` |
| R45 (registry-freshness) | The registry names stale tools and outdated actions. | Given a tool reviewed 181 days ago, `alpha registry stale` lists it; given an action release older than the cooldown, `alpha registry outdated` names it, and not a younger one. | `integration/test_registry.py`, `unit/test_registry_outdated.py` |
| R46 (user-defaults) | `alpha defaults set` puts the user's value over the kit's. | Given `alpha defaults set <key> <value>`, `alpha defaults show` prints it and a new interview recommends it. | `integration/test_defaults.py` |
| R47 (stack-tools) | Each recipe's tools work offline after setup, and the dependency log keeps up with the lockfiles. | Given a Rust crate with a Windows-only dependency, the component check passes offline after setup; given `insta` in `Cargo.lock`, `mise.toml` pins `cargo-insta` at its version and the log has its row; logged rows keep their date and a new one gets today; a tool a lockfile adds needs its why; an invalid `Cargo.lock` stops the render naming it. | `unit/test_render_docs.py`, `unit/test_recipes.py`, `integration/test_render_tooling.py`, `integration/test_update.py`, `end-to-end/test_bootstrap_slow.py` |
| R48 (project-agents) | A project gets the principles reviewer, the consistency reviewer, the committer and the skills commit, decision, review-change and audit. | Given a generated project, `.claude/agents/` and `.claude/skills/` hold them; none asks for the user's chat words. | `integration/test_apply.py`, `unit/test_skills.py` |
| R49 (component-run) | A component may record how it starts, from the answers or its recipe, and the docs listing its commands show it. | Given `components[].run`, or none and a recipe's `commands.run`, the principles file, `CLAUDE.md` and the README show it and neither CI nor `mise.toml` runs it; an empty or multi-line `run` fails `alpha answers check`. | `unit/test_answers.py`, `unit/test_principles.py`, `unit/test_render_docs.py`, `integration/test_adopted_recipes.py`, `integration/test_rust_workspace.py` |
| R50 (cli-startup) | The CLI and the hooks need Python 3.11 and say so; the CLI starts fast. | Given Python 3.9, `bin/alpha` and each hook print that alpha needs Python 3.11 or newer; `alpha --help` and `alpha session-start` finish within 200 ms. | `unit/test_pyguard.py`, `integration/hooks/test_common.py`, `end-to-end/test_cli.py` |
| R51 (no-snapshots) | No committed file alpha writes holds a file hash or a tree snapshot. | Given a generated, updated and adopted project, no file alpha wrote holds a `sha256:` digest, a 40- or 64-hex digest, or a list of files with hashes. | `integration/test_apply.py` |
| R52 (model-skill) | `/alpha:model` drafts a project's glossary, component map and requirement trace from its code and docs, each item with its source, and saves only what the user confirms. | Every command and agent the skill names exists, and adoption names it. | `unit/test_skills.py`; what it drafts: Checked by: review |

## Commands

Exit codes: 0 done, 1 a refusal, finding or error, 3 (where listed) unusable input, kit or outside service.

| Command | Arguments | Prints | Exit codes |
|---|---|---|---|
| `/alpha:install` | `[folder]` | what the folder state calls for | |
| `/alpha:update` | `[request]` | a sync, after changing a component or install answer or settling product areas | |
| `/alpha:model` | `[part]` | the drafted model; once confirmed, a sync | |
| `/alpha:do`, `/alpha:brainstorm`, `/alpha:plan`, `/alpha:execute`, `/alpha:autopilot` | `<task>` or `[folder]` | the light and the full track | |
| `/alpha:hooks-off`, `/alpha:purge` | | alpha switched off or removed, when the user asks | |
| `/audit`, `/commit`, `/review-change`, `/decision` | | the project's own skills | |
| `alpha status` | `<folder> [--build [<name>]]` | the folder state, or a build's progress | 0, 1 |
| `alpha session-start` | `<folder>` | the plugin's session-start JSON, or nothing | 0 |
| `alpha apply`, `alpha update` | `<folder> [--dry-run]` | the sync's writes by outcome | 0, 1 |
| `alpha bootstrap` | `<folder> [--component …] [--capture-baselines]` | each component's setup and checks | 0, 1 |
| `alpha commit` | `<folder> [--body …] [--trailer …]` | the commits | 0, 1 |
| `alpha update-branch` | `<folder>` | `here`, `new <main>` or `renew <main>` | 0, 1 |
| `alpha hooks on`, `alpha hooks off` | `<folder>` | what changed in the wiring | 0, 1 |
| `alpha purge` | `<folder> [--trailer …]` | the commit | 0, 1 |
| `alpha answers check`, `alpha answers write` | `<file>`; `<folder> [--json …]` | `ok` or the problems | 0, 1; 0, 1, 3 |
| `alpha build record`, `alpha build clean` | `<folder> <name> [--scratch]` | the stored line, or what was removed | 0, 1 |
| `alpha plan check` | `<folder>` | `ok:` or the defects | 0, 1 |
| `alpha adopt` | `survey, gaps, next, start, done or drop <folder>` | the compliance plan | 0, 1, 3 |
| `alpha baseline` | `show, capture or tighten <folder>` | the baselines | 0, 1 |
| `alpha recipe`, `alpha registry`, `alpha defaults` | `list, check, try, save`; `list, show, stale, outdated`; `show, set` | the kit and the user layer | 0, 1, 3 |
| `alpha version` | | the kit version | 0 |
