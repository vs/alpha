# alpha: specification

alpha is a Claude Code plugin that installs a development process into a project. This file states what its user observes.

## Concepts

A word in an Avoid list is used for nothing in alpha's docs, prompts or code.

| Term | Meaning | Avoid | Code |
|---|---|---|---|
| answers | What the interview settled, by area: `.claude/alpha/project.json`. | | `Answers` |
| recipe | A stack's commands and rules: the kit's, a drafted one, or an adopted one running a repo's own tools. | preset | `recipes.py` |
| user layer | The user's own defaults and recipes in `~/.config/alpha/`. | global config | `user_dir` |
| principle | A rule the project keeps. | guideline | `principles.py` |
| owner | Who a file belongs to: alpha, shared, or the user. | | |
| render base | The render alpha last committed on this branch, the base of each merge. | | `rendered.py` |
| sync | Rendering alpha's files and merging them in. | regenerate | `apply.py` |
| proposal | alpha's version of a file it may not write, left for a hand merge. | conflict file | `merge.py` |
| adoption | Installing alpha into an existing repo. | onboarding | `adopt.py` |
| compliance plan | An adopted project's steps toward its principles: `docs/alpha/adoption.md`. | adoption plan | `adoption_doc` |
| compliance step | One step of it, with acceptance conditions. | plan step | `Step` |
| baseline | The legacy findings a check tolerates, per file and rule. | | `baseline.py` |
| wiring | What makes the hooks run: alpha's entries in `.claude/settings.json`, and `core.hooksPath` or a hook manager's call. | uninstall | `hooks_wiring.py` |
| guard | A hook that refuses a tool call before it runs. | blocker | `guard_bash.py`, `guard_paths.py` |
| merge gate | The guard's rule before main (Rule 16). | merge guard | `check_review` |
| opt-out | A code marker turning a lint rule off. | suppression | `opt_outs` |
| waiver | Claude's reason that a change needs no test or doc. | untested note | `waiver.py` |
| recorded reason | Any sanctioned departure from a rule. | escape hatch | |
| glossary | A project's terms, avoided words and code names. | dictionary | `area_docs.py` |
| not-code folder | A folder the answers say holds no project code. | | `not_code` |
| risk path | A path whose findings only the user can accept. | | `on_risk_path` |
| review | The principles reviewer's run over a change. | fix check | `review.py` |
| part | A slice of a large change. | chunk | `review.py` |
| task folder | A full-track task's files, under `docs/alpha/`. | feature folder | |
| task spec | A full-track task's `specification.md`. | design doc | |
| requirement | One promised behavior: `R<n> (<name>)`, `F<n> (<name>)` in a task spec. | spec item | |
| ledger | A build's working record: `.claude/alpha/notes/<task folder>/progress.md`. | | |
| ruling | A decision a build made on its own. | | |
| worktree | A build's own checkout, under `.claude/worktrees/`. | sandbox | |
| agent | A subagent alpha starts for one job. | general-purpose agent | `agents/` |

## Rules

1. **The answers are the source.** A file alpha owns changes only through the answers or the kit.
2. **One sync.** Install, adoption and update are one operation: render, merge, write.
3. **Owners.** Each file is written as its owner allows (Files by owner).
4. **Plan first, then write.** When one write of a sync or purge would fail, none happens.
5. **Uncommitted work is the user's.** alpha never commits, overwrites, stashes or deletes it.
6. **Local records stay local.** Render bases and review notes are never pushed; a clone starts with its hooks off.
7. **Areas.** Install areas are settled first; a product area may stay open, its principles off.
8. **Principles.** An agreed override changes what a principle demands.
9. **Hooks bind Claude; CI binds everyone.** What main needs also runs in CI.
10. **Guards stop habits, not evasion.** Without a readable principles file they still hold.
11. **Each session answers for its own changes.** In an autopilot worktree the orchestrator answers for all.
12. **A remembered result lasts while what it judged is unchanged.**
13. **Every recorded reason is explicit.** It names what it excuses, the rule and why.
14. **Claims name what exists.** Records (task folders, `CHANGELOG.md`) are exempt.
15. **One vocabulary.** Docs, prompts and code use the glossary's terms.
16. **Before main.** A change needs a review with no open findings and a pass of its components' test suites.
17. **A review never loops.** It covers only what changed since the last reviewed tree.
18. **The user decides product and principle.** Claude decides and records everything else that is reversible. Nothing committed or published holds the user's chat words.
19. **Names, not numbers.** Every numbered item has a two- or three-word name and is shown with it.
20. **A build trusts its record.** It resumes from its ledger and git; each departure from the plan is a ruling.
21. **A build doesn't wait.** It stops only for what Build states and stops lists.
22. **Named agents.** Every agent has an alpha agent type and a description of its job.
23. **Errors say what to do.** A refusal changes nothing.
24. **Outside calls are bounded.** Each has a timeout, and no answer is a refusal, except at session start.
25. **Not code isn't checked as code.** Secrets are still found there.
26. **Complexity only falls.** New code stays under its recipe's limits.
27. **Prompts own procedure.** Tests check what a prompt names, never its wording, except the ban in Rule 18.

## Families

### Folder states

The first that holds decides what install does.

- `missing`: no such folder; it is created.
- `hooks-off`: installed, wiring not in place; the hooks are switched on.
- `installed`: hooks on; the next compliance step is worked.
- `interview`: answers saved, not installed; the interview resumes.
- `empty`: nothing of the user's; a project is set up.
- `not-a-repo`: files without git; refused.
- `uncommitted`: no commit, a dirty tree or a detached HEAD; refused.
- `adopting`: `chore/adopt-alpha` exists but isn't checked out; refused.
- `existing`: a clean repo on a branch; it is adopted.

### Areas

- Install: identity, components, testing, documentation, build, security, dependencies, releases, git, agent workflow.
- Product: requirements, architecture (with the glossary), errors, design language, ui, accessibility, observability, data, performance, auth.

### Files by owner

| Owner | Files | Sync |
|---|---|---|
| alpha | hooks, checks, agents and skills it copied, its entries in `.claude/settings.json` | replaces |
| shared | root docs, `docs/alpha/`, `mise.toml`, tool configs, CI, scaffolding, `.gitignore` | merges; a conflict is a proposal |
| the user | the rest, and what an adopted repo already had | never writes, only proposes; it merges into `.gitignore` and `.claude/settings.json` |

### Checks

- On each edit and in CI: format, lint (Rust lint: at stop).
- At stop and in CI: types, structure, secrets, actions, spelling, Markdown, links, agent config, consistency, palette, migrations.
- Before main and in CI: test suites.
- In CI: SQL lint, baselines, duplication, dead code, diff coverage.
- In CI and weekly: vulnerabilities, review dates.
- Weekly: online links, toolchain.
- On each commit: the commit message.

### Recorded reasons

- By the user: an override (the answers), an accepted finding on a risk path (the review note).
- By Claude, judged by review: an exception (`CONTRIBUTING.md`), which each opt-out needs; a waiver (`.claude/alpha/state/`, until the file changes); a `shortcut:` note (the code); any other accepted finding.
- By Claude, with a review date: a scanner ignore (the scanner's file).
- By a build: a ruling (the ledger, then the build log).
- By the adoption, or a kit update that adds a check: a baseline (`.claude/alpha/baselines/`).

### Build states and stops

A build is `live`, `stopped` (20 quiet minutes with a task left), `finished` or `interrupted`. It stops for a destructive or security-sensitive action, a side effect outside the checkout, a plan broken beyond guessing, an unmet run need, a denied action, a task blocked after five fix rounds, a check tree it can't remove, and under 10 GiB of free disk.

### Branches and worktrees

- Task: `<type>/<two to four words>`; its worktree: `.claude/worktrees/<those words>`.
- Update: `chore/update-alpha`. Adoption: `chore/adopt-alpha`, unless started off main.

## Requirements

A Test cell names the main files under `tests/` with `test_R<n>_…` tests; `Checked by: review` marks what no program can test.

### Install and adoption

| ID | Requirement | Test |
|---|---|---|
| R1 (new-project) | install sets up a new project in an empty folder from the answers. | `integration/test_apply.py`, `end-to-end/test_install_slow.py` |
| R2 (folder-states) | `alpha status` tells each folder state apart. | `integration/test_status.py` |
| R3 (repo-adoption) | An adoption commits on `chore/adopt-alpha`, or the user's branch when off main, tolerates legacy findings only, and never overwrites the repo's own files. | `integration/test_adopt.py`, `integration/test_baseline.py`, `end-to-end/test_adopt_slow.py` |
| R4 (compliance-steps) | Compliance steps are worked one at a time, each done only when its acceptance holds. | `integration/test_adopt_steps.py`, `integration/test_status.py` |
| R5 (install-areas) | install needs only the install areas. | `unit/test_answers.py`, `unit/test_principles.py` |
| R6 (docs-layout) | The process goes in `CONTRIBUTING.md`, every other doc under `docs/alpha/`; a doc the project already has is linked instead. | `unit/test_render_docs.py`, `integration/test_apply.py` |
| R7 (product-areas) | Settling a product area adds its doc sections and turns its principles on. | `integration/test_update.py` |

### Sync

| ID | Requirement | Test |
|---|---|---|
| R8 (update-keeps-edits) | An update applies new answers or a newer kit and keeps the user's edits. | `integration/test_update.py`, `unit/test_merge.py` |
| R9 (render-base) | The render base follows the branch's history; a discarded update is offered again. | `integration/test_update.py` |
| R10 (fresh-clone) | A fresh clone has nothing to update. | `integration/test_update.py` |
| R11 (commit-groups) | An update is one commit with its why, component folder and lockfile; an unmerged proposal refuses it. | `integration/test_update.py`, `integration/test_generate.py` |
| R12 (new-component) | Adding a component names the project's own principles that miss it and proposes its docs-map rows. | `integration/test_update.py` |
| R13 (update-branch) | `alpha update-branch` says where an update commits, or refuses what would bury work. | `integration/test_status.py` |
| R14 (version-gap) | A session in a project behind the plugin asks before updating; one ahead says to update the plugin; a waiting update is named. | `unit/test_kit_gap.py`, `integration/test_status.py`, `integration/test_plugin_hook.py` |

### Wiring

| ID | Requirement | Test |
|---|---|---|
| R15 (hooks-off) | `alpha hooks off` removes only alpha's wiring and commits nothing; a hook manager keeps its `core.hooksPath`. | `integration/test_hooks_wiring.py` |
| R16 (hooks-on) | `alpha hooks on` restores the wiring as it was. | `integration/test_hooks_wiring.py` |
| R17 (wiring-guards) | The guards block edits of the wiring, with or without the principles file; `alpha hooks off` passes. | `integration/hooks/test_guard_bash.py`, `integration/hooks/test_guard_paths.py` |
| R18 (purge-removes-alpha) | `alpha purge` removes alpha in one `chore: Remove alpha` commit; the project still builds and tests, and the user's work is untouched. | `integration/test_purge.py`, `unit/test_purge_removers.py`, `end-to-end/test_purge_slow.py` |

### Enforcement

| ID | Requirement | Test |
|---|---|---|
| R19 (edit-checks) | Each edit is formatted and linted. | `integration/hooks/test_post_edit.py`, `end-to-end/test_complexity_slow.py` |
| R20 (stop-checks) | A stop checks the session's own files: secrets under any diff prefix, unwaived missing tests and docs, unlogged dependencies, types, structure and fast repository checks; never a suite or review. | `integration/hooks/test_stop_checks.py`, `integration/hooks/test_bash_files.py` |
| R21 (command-guard) | Refused: `--no-verify`, a plain force push, rewriting main, a subagent writing Claude Code's settings, a reviewer writing anything, and a command alpha can't parse. | `integration/hooks/test_guard_bash.py` |
| R22 (merge-gate) | A push to main or a pull request merge waits for a review and a test pass, and is blocked when alpha can't tell. | `integration/hooks/test_review.py`, `integration/hooks/test_worktrees.py`, `integration/hooks/test_guard_bash.py` |
| R23 (review-scope) | The last reviewed tree is found in the branch's history. | `integration/hooks/test_review.py` |
| R24 (follow-up-review) | A follow-up review covers only what is new and lists the open findings. | `integration/hooks/test_review.py`, `integration/hooks/test_review_record.py` |
| R25 (review-parts) | A change over 1,500 diff lines is reviewed in parts, each file whole. | `integration/hooks/test_review.py` |
| R26 (review-notes) | A review is a git note on the reviewed tree, recorded only by its hook, from any worktree. | `integration/hooks/test_review_record.py`, `integration/hooks/test_guard_bash.py` |
| R27 (risk-accept) | Only the user's exact prompt `accept F-<id>` accepts a finding on a risk path. | `integration/hooks/test_accept.py` |
| R28 (brief-facts) | The reviewer's brief quotes the rules principles cite and lists shortcuts, waivers, complexity changes, new names, clones and opt-outs. | `integration/hooks/test_review.py`, `integration/hooks/test_additions.py`, `integration/hooks/test_complexity.py` |
| R29 (consistency-check) | `consistency` fails on an opt-out without an exception, an exception for a lint that is off, an "Enforced by" name that doesn't exist, a docs-map key that matches nothing, a dead cited path, an avoided word, a dead id and an untested requirement. | `integration/checks/test_consistency.py`, `integration/test_repo_checks.py` |
| R30 (consistency-review) | At checkpoints, a build's end and an audit, the specification and glossary are read for contradictions; a finding needs two exact quotes and a second agent's yes, and blocks no merge. | `integration/hooks/test_consistency_record.py`, `unit/test_skills.py` |
| R31 (component-edges) | An import between components or packages that the architecture doesn't list fails, naming the edge; a cycle is refused with its path unless `workspace` is `false`. | `unit/test_core_areas.py`, `integration/test_python_workspace.py`, `integration/checks/test_crate_edges.py`, `end-to-end/test_bootstrap_slow.py` |
| R32 (no-new-clones) | A new duplicated block, unused function or unreachable code fails, naming its place. | `integration/checks/test_diff_checks.py`, `integration/checks/test_dead_code.py` |
| R33 (checks-wired) | Every check under Checks is wired and fails on a seeded finding. | `integration/test_repo_checks.py`, `unit/test_render_ci.py`, `end-to-end/test_install_slow.py` |
| R34 (commit-message) | A commit message that breaks the convention is refused, for any committer. | `integration/hooks/test_commit_msg.py` |
| R35 (not-code) | Not-code folders are left out as Rule 25 says, and named in the docs. | `unit/test_answers.py`, `unit/test_render_docs.py`, `integration/hooks/test_stop_checks.py` |
| R36 (item-names) | A requirement, ruling, question, finding or plan task without a name is refused. | `unit/test_answers.py`, `unit/test_plan_check.py`, `integration/test_status_run.py`, `integration/hooks/test_review_record.py` |
| R37 (message-names) | A question naming an id without its name is blocked with the full form; a last message is checked at stop. | `integration/hooks/test_message_names.py` |

### Tracks

| ID | Requirement | Test |
|---|---|---|
| R38 (light-track) | `do` writes no spec files, asks for no branch review, and names the full track. | Checked by: review |
| R39 (full-track) | A task spec and a plan are approved in turn; the build is reviewed at checkpoints and its end, and leaves a build log. | Checked by: review |
| R40 (build-record) | `alpha status --build` prints a build's progress and state; `alpha build record` refuses a line of no known form. | `unit/test_run_status.py`, `integration/test_status_run.py`, `integration/hooks/test_session_context.py` |
| R41 (build-clean) | `alpha build clean` removes a build's ledger, scratch and check trees; `--scratch` keeps the ledger. | `integration/test_status_run.py` |
| R42 (plan-check) | `alpha plan check` prints a plan's defects, or `ok:`. | `unit/test_plan_check.py`, `integration/test_plan_check_cli.py` |
| R43 (named-agents) | Every agent type a prompt names exists, and read-only agents can't edit files. | `unit/test_skills.py` |

### Kit

| ID | Requirement | Test |
|---|---|---|
| R44 (recipe-proofs) | A drafted or adopted recipe needs a proof made in this clone, void once edited; saving one without templates is refused. | `integration/test_recipe_cli.py` |
| R45 (registry-freshness) | `alpha registry` names tools not reviewed in 180 days and actions with a release past the cooldown. | `integration/test_registry.py`, `unit/test_registry_outdated.py` |
| R46 (user-defaults) | A default in the user layer wins over the kit's, and interviews recommend it. | `integration/test_defaults.py` |
| R47 (stack-tools) | A recipe's checks run offline after setup; a lockfile's new tool gets a dependency-log row. | `integration/test_render_tooling.py`, `integration/test_update.py`, `end-to-end/test_bootstrap_slow.py` |
| R48 (project-agents) | A project gets the principles reviewer, consistency reviewer and committer, and the commit, decision, review-change and audit skills; none asks for the user's chat words. | `integration/test_apply.py`, `unit/test_skills.py` |
| R49 (component-run) | A component's run command, from the answers, else its recipe, is shown in the docs. | `unit/test_answers.py`, `unit/test_principles.py`, `unit/test_render_docs.py` |
| R50 (cli-startup) | The CLI and hooks ask for Python 3.11; `alpha --help` and `alpha session-start` finish within 200 ms. | `unit/test_pyguard.py`, `integration/hooks/test_common.py`, `end-to-end/test_cli.py` |
| R51 (no-snapshots) | No committed file alpha writes holds a file hash or tree snapshot. | `integration/test_apply.py` |
| R52 (model-skill) | `/alpha:model` drafts the glossary, component map and requirements, each item with its source, and saves only what the user confirms. | `unit/test_skills.py`; what it drafts: Checked by: review |

## Commands

`alpha --help` lists the CLI's commands. Exit codes: 0 done, 1 a refusal, finding or error, 3 unusable input, kit or outside service.
