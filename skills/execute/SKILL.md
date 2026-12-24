---
name: execute
description: Build an approved full-track plan in a project alpha installed - task by task, test-first, natively or with a fresh subagent and reviewer per task - keeping a ledger it resumes from and ruling on every deviation without checking in, run the principles review at each checkpoint the plan marks and at the end, fix its findings and run the follow-up review. Use for /alpha:execute [folder], after /alpha:plan, or to resume a full-track build after a pause or compaction.
---

<!--
Adapted from the `executing-plans` and `subagent-driven-development` skills in superpowers (https://github.com/obra/superpowers).

MIT License

Copyright (c) 2025 Jesse Vincent

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
-->

# Execute

The last of the full track's three skills: `/alpha:brainstorm` wrote the spec, `/alpha:plan` the plan, this skill builds it. The plan already did the thinking: build it exactly, prove each step with a test you watched fail and then pass, and leave a record that survives your own forgetting.

Folder: `$ARGUMENTS`

**Modes.** The mode the user picked at the plan's approval sets two things. Who builds a task: you, or a fresh implementer per task with you as its controller, as `subagents.md` beside this file says. Whether the user may be asked now: yes, or queued to the end of the run, as `autopilot.md` beside this file says; queued, you are the orchestrator `/alpha:autopilot` launched in the background. Native is (you, now), Subagents (implementer, now) and Autopilot (implementer, queued). Read the file of each branch your mode takes in full before anything else, and `reviews.md` beside this file before the first task: it runs the checkpoints and the final review in every mode. A step that differs names only the branch of its one parameter.

## 1. Check the project, the plan and the ledger

Run section 1 of `${CLAUDE_PLUGIN_ROOT}/skills/do/SKILL.md`, and keep its section 3 rules throughout; section 5 here replaces Done's step 4. First note `git rev-parse --show-toplevel`, the started checkout. Outside a linked worktree, when `git worktree list` already names `.claude/worktrees/<name>` (`<name>` the named folder's name without its date, as `do`'s section 3, Branch says; with no folder named, one that holds a ledger in `.claude/alpha/notes/`), a worktree build is resuming: move the session there with `EnterWorktree` and its path, and go on there. The folder is the one named, else the newest under `docs/alpha/{features,bug-fixes,refactorings,perf}/` with an approved `plan.md`. With no `plan.md`, or one whose Status isn't `approved by the user on <date>`, say which and that `/alpha:plan` makes it, and stop. Queued, do `autopilot.md`'s Convert first, before this check: a draft or a foreign source is converted, not stopped on, and a Status of `converted from <source> by autopilot on <date>` counts as approved. Work on the branch the spec was committed on (`do`'s section 3, Branch). When the plan's Status says `in a worktree` and this session isn't in a linked worktree yet (`git rev-parse --git-dir` differs from `--git-common-dir`), move there first: with a clean tree, `git switch <default branch>` here, then `git worktree add .claude/worktrees/<name> <branch>`, then `EnterWorktree` with its path, and run each component's setup command and its tests, so a red baseline is known. Uncommitted changes in the way are the user's: name them and stop. Subagents start in the session's worktree, so an implementer builds there too.

The ledger is `.claude/alpha/notes/<slug>/progress.md`, `<slug>` the folder's name: gitignored, and the one place under `.claude/alpha/` the hooks let you write. Your conversation doesn't survive compaction; the ledger and `git log` do, so trust them over what you remember.

- No ledger: create it with `# Ledger: <plan path>` as its first line. Write every later line with `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" build record <root> <slug>`, the line on stdin in a quoted heredoc (`<<'EOF'`, the line, `EOF`), so no quote or backtick breaks it, never by hand: it checks the line's form, stamps the time, numbers a ruling, moves the heartbeat and prints the line it stored; a line it refuses names its form, so fix the line and record it again. In the rules below, a line reads the same with its stamp or without.
- A ledger whose first line names this plan: a task with a `Task <N> (<name>): complete` line is done and never redone, even when you don't remember it; resume at the first task without one, or, when none is left, at the rework of an answer not yet acted on (`autopilot.md`), else at the first step of sections 4 to 6 the build has not done. A checkpoint (`reviews.md`) with a `complete` line is never run again. One whose task is complete but which has no `complete` line runs before the next task, by its last `review` line: one whose `review` line says `not recorded`, whatever findings it names, goes on from `reviews.md`'s step 2, the `review` lines already there that say so counting toward its three reruns, so with four it writes step 2's Ruling and its `complete` line; one whose `review` line names findings fixes those that have no `fixed` line, then runs the follow-up review; one whose `review` line says `none — recorded` writes its `complete` line and never runs the reviewer again.
- Before you resume, look for work a stopped run left: uncommitted changes (`git status`), or commits after the head of the last `complete` line. They belong to the first open step by the rules above: a checkpoint with no `complete` line (its fixes, each with a `fixed` line, and its follow-up review), else the first task without a `complete` line, half done by a subagent that died, else the step of section 4, 5 or the rework the run was at. Never build over them blind and never set them aside outside the repository: rerun that step's tests, keep what fits it, finish it from where the work stops, and write a Ruling naming what you kept. For example, with `Task 6 (word-lists): complete (commits 1a2b3c4..5d6e7f8, …)` last, one commit after 5d6e7f8 and `src/words.rs` modified: when the checkpoint after Task 6 has a `review` line and a `fixed` line but no `complete` line, that commit is its fix, and the checkpoint finishes its fixes and follow-up review before Task 7 starts; with no checkpoint there, Task 7's implementer died mid-task, and the next implementer's brief gets that diff and finishes Task 7 from it.
- A ledger whose first line names another plan isn't yours: leave it, tell the user, and stop.

**Run needs.** Asked now, read `run-needs.md` beside this file in full and meet the plan's needs by it before task 1; queued, the launcher met them before the dispatch.

Read the plan and the spec once and open a todo per task. The spec is the authority the plan argues from. Then the pre-flight: for each task that consumes what an earlier one produces (their Interfaces), one ledger line, `Pre-flight: Task <M> consumes Task <N>'s <name>: match` or `mismatch — <how>`, or `Pre-flight: no shared interfaces`. Rule on each mismatch before task 1.

## 2. Rulings, not stalls

Build every task without stopping to check in: the user chose the mode at the plan's approval. Conflicts, ambiguities and plan defects are yours to decide, the spec binding and your judgment settling what neither answers. Write each as `Task <N> (<name>): Ruling (<name>) [<scope> <class>]: <what> — <why> — <cost if wrong>` in the ledger, in the same step as the work it changes; a deviation with no ruling is a decision made in secret. No ledger line holds the user's chat words (`do`'s section 3, Chat is private). A ruling is one line: what, why and cost, each one clause. A task's name is its plan heading's; a ruling's and a question's are yours, two or three kebab-case words. `<scope>` is `product` when it changes what the product does or shows its users, or what the spec says (an API field, a CLI form, an output, a stored format); `principle` when it departs from an active principle (`docs/alpha/principles.toml`), a stack rule (CLAUDE.md's Stack rules) or a rule a principle cites, or adds a `shortcut:` note that breaks one; else `build`; a ruling that only cites the spec as its reason (in its why) is `build`. With a `principle` ruling the build keeps the principle meanwhile, and the ruling asks the user for the override the departure needs. `<class>` is `none` when nothing is at stake, else `low` (a local fix), `medium` (a task's rework) or `high` (rework across tasks, or a change users already rely on). `build record` numbers it, printing `Ruling <k>`. A ruling that changes what the spec says gets built is recorded in the spec in section 4 and asked about in the reply.

Every `product` and `principle` ruling is followed in the same step by a question, `Q<n> (<name>): Task <N> (<name>): <kind>: <question> — provisional: <what was built> — affects: <tasks and commits>`, whose last clause, `— covers: Task <N> (<name>) ruling <k> (<name>)`, names the rulings it asks about (one question may cover several, comma-separated). `<kind>` is one of four: `principle` for a `principle` ruling, its provisional choice keeping the principle and its question asking for the override; `deviation` when the build changed what the spec says, the line going on with `— spec before: "<its text>" — after: "<the text as built>"`; `decision` when the provisional choice is a guess between real alternatives, the line going on with `— alternatives: <each one>`; else `confirmation`, the build having done the obvious thing and the line only asking the user to agree. For example, `Task 3 (rest-screen): Ruling (rest-states) [product low]: rest states are idle and done — F7 doesn't name them — the owner may read it otherwise`, stored as `Ruling 1 (rest-states)`, is followed by `Q2 (rest-states): Task 3 (rest-screen): confirmation: are the rest states idle and done? — provisional: idle and done — affects: Task 3 (rest-screen), a1b2c3d — covers: Task 3 (rest-screen) ruling 1 (rest-states)`, and `Q3 (name-digits): Task 6 (word-lists): deviation: may a name hold digits? — provisional: allowed — affects: Task 6 (word-lists), a1b2c3d — spec before: "a name is lowercase words" — after: "a name is lowercase words and digits" — covers: Task 6 (word-lists) ruling 2 (name-digits)`. Asked now, the question goes in the reply; queued, in the launcher's round. A question that changes later gets `Q<n> amended: <the question as it now stands>`, which keeps its name, never an edit of its line.

When an implementer builds, you write no code: you keep the ledger and the summaries, so your context lasts the whole plan. A commit you make yourself that changes a task's work (the plan, the spec or docs during a task, or a checkpoint fix) gets `Task <N> (<name>): orchestrator fix <commit> — <why>`; the run needs' commits, section 4's docs commit and section 6's build log need none.

Eight things stop you, and only these. Five are handled here: an irreversible or destructive operation; a security-sensitive action; a side effect outside the checkout that needs asking first (a push, a merge, a deploy, a message to people); a plan so broken that every path forward is a guess; a task with findings still open after five fix rounds, which is `blocked` with each task that consumes its Interfaces, its commits kept: in every mode, write `Task <N> (<name>): blocked — <why>` for each of them. Asked now, ask about each, as `do`'s section 3 says. Queued, none is performed or asked about: each becomes a `Q<n>` line or a `blocked` line, and the run goes on with the tasks it doesn't block (`never-block-on-the-human`). The other three stop the build as their own steps say: a run need not met (`run-needs.md`), a denied action (`do`'s section 3, Denials) and disk under the 10 GiB floor (`subagents.md`'s **Disk floor.**).

## 3. Each task

When you build, work each task by these steps. When an implementer builds, it works steps 2 and 3 and you keep steps 1 and 4, as `subagents.md` says.

1. Read the task's section in `plan.md` again, even one you remember: the plan has the exact names and values, your memory a summary. Mark its todo in progress and note BASE, `git rev-parse HEAD`.
2. Work its steps in order. A test step's test is written and run first: watch it fail on the missing behavior; a test that passes before the code exists is a finding about the test. Compare every command's output with its `Expected:` line. It matches: next step. The code is wrong: find the cause as Bug fix steps 2 and 3 do; never patch the symptom to match. The plan is wrong (it contradicts the spec, an interface doesn't match, a command can't work): take the smallest change that satisfies the spec and write the ruling.
3. Update the docs the task's paths move (CONTRIBUTING.md, Documentation), run the task's tests and the component's checks, and commit by the commit skill (`.claude/skills/commit/SKILL.md`; `clean-history`). A change to a part alpha writes (the files `git ls-tree -r --name-only refs/alpha/rendered` lists, such as CLAUDE.md and `docs/alpha/principles.toml`; the decision skill's "A part alpha writes") goes through the answers: `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" answers write . --json '…'`, then `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update .`, then the merge of each proposal it prints (below), for a new component `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" bootstrap . --component <name>` (its toolchain and lockfile, which the commit takes), and `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" commit . --body "<why>"` (the task's reason for the change; alpha commits the update as one commit). A requirement's Test cell is the one change committed with the task's own commit instead of the update's: step 7 of the Feature playbook gives its order. Never edit that text by hand, not even to the bytes `update --dry-run` shows: `.claude/alpha/project.json` is its source, and a hand edit leaves the answers saying otherwise. Two edits by hand are exceptions. One is the merge of each `<path>: merge by hand; proposal: …` the update prints: right after `update`, before any other edit of that file, take alpha's change into the real file beside every edit of the user's, leaving no conflict marker line, and ask nothing; where one line can't hold both, a change this task made in the answers wins, else the user's line stays, each with a ruling. Delete a proposal only when the file already holds its change: deleting it drops the change for good. The other is the project's own principles the update's note names for a new component: alpha doesn't write them, so the component joins them by hand, as `run-needs.md`'s **A new component's principles.** says.
4. Complete it only when every test it names exists and ran, the last run passed, every `Expected:` was compared with real output, and every deviation has a ruling (`evidence-before-done`). Then, with the commit, record `Task <N> (<name>): complete (commits <base>..<head>, tests: <command> → <result>)` and mark the todo done. With it, record one `Task <N> (<name>): Delta: <spec|plan> <anchor>: "<before>" -> "<after>"` per line of the spec or the plan its build differs from, `<anchor>` a requirement ID, `Task <M> Interfaces` or a section heading, `<before>` the text as written and `<after>` as built; section 4 applies them. A file the task changed only as a mechanical follow-on (a list, a count, a snapshot that grows with a new variant) goes on that line, before its `)`, as `also: <paths>`, not as a Ruling.

After each task the plan's `## Checkpoints` names, and for each review the user asks for during the build, run a checkpoint by `reviews.md`.

## 4. Bring the docs in line

After the last task, and before the review, so the review covers the final tree. First give each ruling that `Rulings for the user:` lists its `Q<n>` line (`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --build` prints it), as section 2 says, so none reaches the review unasked. Then:

1. Bring the spec and the plan in line with what was built. Apply each `Delta` line of the ledger to the file it names, then search the code, tests and docs for each `<before>` text (`git grep -F`) and update each stale reference it finds, code and tests through an implementer when one builds. A ruling that changes how it's built goes into `plan.md`; one that changes what it does is recorded in the spec's Decisions with the `decision` skill and needs the user's yes, asked in the reply. Commit both as one `docs` commit.
2. Verify: every test in the spec passes, and each acceptance check is exercised on the real thing where you can (run the CLI, the app, the endpoint) with what happened pasted. A check you couldn't exercise is unverified, not passed.
3. Check Done (`do`'s section 3) steps 1 to 3 hold: everything is committed before the review starts.

## 5. The final principles review

The review the merge gate asks for runs here (`docs/alpha/specification.md`, Review), over what changed since the last checkpoint, or the whole branch when the plan has none; it doesn't run again at the push, and nothing but a review fix and section 6's build log is committed after it. First run the full suites, `python3 .claude/alpha/hooks/stop_checks.py tests`, and fix what fails as section 3 does; then run the final review by `reviews.md`.

## 6. Finish

Queued, skip this section: hand back the report `autopilot.md` describes and leave the ledger; the launcher finishes as this section says when its loop ends.

First remove each rule a `Run need: added` line names from its file with the Edit tool, unless the user's answer said to keep it; a rule without such a line is never touched. Write the build log and commit it, then delete the ledger with `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" build clean <root> <slug>`, which also removes the run's scratch and its check trees, and the heartbeat and agent records when no other run's ledger is in that checkout: the build log and `git log` are the record, the ledger only the working state. When it exits 1, it names what it couldn't remove and how to proceed: do that and call it once more; with no such ledger then, the run is already clean, and when it still exits 1, report what is left. The build log is `build-log.md` beside `plan.md`: a heading, the plan, the mode and the dates, then every `Ruling`, `Delta`, `Checkpoint`, `Final:`, `Q<n>`, `denied` and `blocked` line of the ledger, with every `amended` and `orchestrator fix` line, as a list item, word for word and in ledger order, stamps kept; the task `complete`, pre-flight and `Build:` lines stay out, since `git log` has the commits. Commit it as one `docs` commit by the commit skill. A ledger holding

```text
2026-12-08T14:02Z Task 3 (cli-args): Ruling 1 (one-error) [build low]: …
2026-12-08T14:31Z Task 3 (cli-args): complete (commits a1b2c3d..e4f5a6b, …)
```

gives a `build-log.md` of

```markdown
# Build log: <plan title>

Plan: plan.md · built with subagents · 2026-12-08 to 2026-12-09

- 2026-12-08T14:02Z Task 3 (cli-args): Ruling 1 (one-error) [build low]: …
```

**Reply:** the folder and the mode, each acceptance check with its test and result, the rulings whose class isn't `none`, ranked as the Autopilot report ranks them, with how many more `build-log.md` holds, each checkpoint's `complete` line, each blocked task and why, the findings fixed and the deferred ones, what the follow-up review left open, the rulings that change the spec and wait for the user's yes, and what is still ahead before main (the push or pull request).
