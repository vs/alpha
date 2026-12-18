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

## 1. Check the project, the plan and the ledger

Run section 1 of `${CLAUDE_PLUGIN_ROOT}/skills/do/SKILL.md`, and keep its section 3 rules throughout; section 5 here replaces Done's step 4. First note `git rev-parse --show-toplevel`, the started checkout. Outside a linked worktree, when `git worktree list` already names `.claude/worktrees/<name>` (`<name>` the named folder's name without its date, as `do`'s section 3, Branch says; with no folder named, one that holds a ledger in `.claude/alpha/notes/`), a worktree build is resuming: move the session there with `EnterWorktree` and its path, and go on there. The folder is the one named, else the newest under `docs/alpha/{features,bug-fixes,refactorings,perf}/` with an approved `plan.md`. With no `plan.md`, or one whose Status isn't `approved by the user on <date>`, say which and that `/alpha:plan` makes it, and stop. In Autopilot mode, do `autopilot.md`'s Convert first, before this check: a draft or a foreign source is converted, not stopped on, and a Status of `converted from <source> by autopilot on <date>` counts as approved. Work on the branch the spec was committed on (`do`'s section 3, Branch). When the plan's Status says `in a worktree` and this session isn't in a linked worktree yet (`git rev-parse --git-dir` differs from `--git-common-dir`), move there first: with a clean tree, `git switch <default branch>` here, then `git worktree add .claude/worktrees/<name> <branch>`, then `EnterWorktree` with its path, and run each component's setup command and its tests, so a red baseline is known. Uncommitted changes in the way are the user's: name them and stop. Subagents start in the session's worktree, so Subagents mode builds there too.

The ledger is `.claude/alpha/notes/<slug>/progress.md`, `<slug>` the folder's name: gitignored, and the one place under `.claude/alpha/` the hooks let you write. Your conversation doesn't survive compaction; the ledger and `git log` do, so trust them over what you remember.

- No ledger: create it with `# Ledger: <plan path>` as its first line. Write every later line with `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" build record <root> <slug>`, the line on stdin in a quoted heredoc (`<<'EOF'`, the line, `EOF`), so no quote or backtick breaks it, never by hand: it checks the line's form, stamps the time, numbers a ruling, moves the heartbeat and prints the line it stored; a line it refuses names its form, so fix the line and record it again. In the rules below, a line reads the same with its stamp or without.
- A ledger whose first line names this plan: a task with a `Task <N>: complete` line is done and never redone, even when you don't remember it; resume at the first task without one. A checkpoint (`checkpoints.md`) with a `complete` line is never run again. One whose task is complete but which has no `complete` line runs before the next task, by its last `review` line: one whose `review` line says `not recorded`, whatever findings it names, goes on from `checkpoints.md`'s step 2, the `not recorded` lines already there counting toward its three reruns, so with four it writes step 2's Ruling and its `complete` line; one whose `review` line names findings fixes those that have no `fixed` line, then runs the follow-up review; one whose `review` line says `none — recorded` writes its `complete` line and never runs the reviewer again.
- Before you resume, look for work a stopped run left: uncommitted changes (`git status`), or commits after the head of the last `complete` line. They belong to the first open step by the rules above: a checkpoint with no `complete` line (its fixes, each with a `fixed` line, and its follow-up review), else the first task without a `complete` line, half done by a subagent that died, else the step of section 4, 5 or the rework the run was at. Never build over them blind and never set them aside outside the repository: rerun that step's tests, keep what fits it, finish it from where the work stops, and write a Ruling naming what you kept. For example, with `Task 6: complete (commits 1a2b3c4..5d6e7f8, …)` last, one commit after 5d6e7f8 and `src/words.rs` modified: when the checkpoint after Task 6 has a `review` line and a `fixed` line but no `complete` line, that commit is its fix, and the checkpoint finishes its fixes and follow-up review before Task 7 starts; with no checkpoint there, Task 7's implementer died mid-task, and the next implementer's brief gets that diff and finishes Task 7 from it.
- A ledger whose first line names another plan isn't yours: leave it, tell the user, and stop.

**Run needs.** Native and Subagents read `run-needs.md` beside this file in full and meet the plan's needs by it before task 1; in Autopilot the launcher met them before the dispatch.

Read the plan and the spec once and open a todo per task. The spec is the authority the plan argues from. Then the pre-flight: for each task that consumes what an earlier one produces (their Interfaces), one ledger line, `Pre-flight: Task <M> consumes Task <N>'s <name>: match` or `mismatch — <how>`, or `Pre-flight: no shared interfaces`. Rule on each mismatch before task 1.

## 2. Rulings, not stalls

Build every task without stopping to check in: the user chose the mode at the plan's approval. Conflicts, ambiguities and plan defects are yours to decide, the spec binding and your judgment settling what neither answers. Write each as `Task <N>: Ruling [<scope> <class>]: <what> — <why> — <cost if wrong>` in the ledger, in the same step as the work it changes; a deviation with no ruling is a decision made in secret. A ruling is one line: what, why and cost, each one clause. `<scope>` is `product` when it changes what the product does or shows its users, or what the spec says (an API field, a CLI form, an output, a stored format); `principle` when it departs from an active principle (`docs/alpha/principles.toml`), a stack rule (CLAUDE.md's Stack rules) or a rule a principle cites, or adds a `shortcut:` note that breaks one; else `build`; a ruling that only cites the spec as its reason (in its why) is `build`. With a `principle` ruling the build keeps the principle meanwhile, and the ruling asks the user for the override the departure needs. `<class>` is `none` when nothing is at stake, else `low` (a local fix), `medium` (a task's rework) or `high` (rework across tasks, or a change users already rely on). `build record` numbers it, printing `Ruling <k>`. A ruling that changes what the spec says gets built is recorded in the spec in section 4 and asked about in the reply. Every `product` and `principle` ruling, in every mode, is followed in the same step by a `Q<n>: Task <N>: <kind>: <question> — provisional: <what was built> — affects: <tasks and commits>` line whose last clause, `— covers: Task <N> ruling <k>`, after any `— alternatives:` or `— spec before: … — after: …`, names it (one question may cover several, comma-separated), `<kind>` `principle` for a `principle` ruling, its provisional choice keeping the principle and its question asking for the override, else a `deviation` when it changes what the spec says, else a `confirmation`; for example, `Task 3: Ruling [product low]: rest states are idle and done — F7 doesn't name them — the owner may read it otherwise`, stored as `Ruling 1`, is followed by `Q2: Task 3: confirmation: are the rest states idle and done? — provisional: idle and done — affects: Task 3 (a1b2c3d) — covers: Task 3 ruling 1`. Native and Subagents ask it in the reply, Autopilot's launcher in its round. A question that changes later gets `Q<n> amended: <the question as it now stands>`, never an edit of its line. A commit the orchestrator makes itself (the plan, the spec, the docs; code still goes to an implementer) gets `Task <N>: orchestrator fix <commit> — <why>`.

Four things stop you, and only these: an irreversible or destructive operation; a security-sensitive action; a side effect outside the checkout that needs asking first (a push, a merge, a deploy, a message to people); a plan so broken that every path forward is a guess. Ask about those, as `do`'s section 3 says.

In Autopilot mode none of them stops you: there is no one to ask, so each becomes a line for the end of the run (section 3, Autopilot; `never-block-on-the-human`).

## 3. Each task

**Native.**

1. Read the task's section in `plan.md` again, even one you remember: the plan has the exact names and values, your memory a summary. Mark its todo in progress and note BASE, `git rev-parse HEAD`.
2. Work its steps in order. A test step's test is written and run first: watch it fail on the missing behavior; a test that passes before the code exists is a finding about the test. Compare every command's output with its `Expected:` line. It matches: next step. The code is wrong: find the cause as Bug fix steps 2 and 3 do; never patch the symptom to match. The plan is wrong (it contradicts the spec, an interface doesn't match, a command can't work): take the smallest change that satisfies the spec and write the ruling.
3. Update the docs the task's paths move (CONTRIBUTING.md, Documentation), run the task's tests and the component's checks, and commit by the commit skill (`.claude/skills/commit/SKILL.md`; `clean-history`). A change to a part alpha writes (the files `git ls-tree -r --name-only refs/alpha/rendered` lists, such as CLAUDE.md and `docs/alpha/principles.toml`; the decision skill's "A part alpha writes") goes through the answers: `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" answers write . --json '…'`, then `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update .`, for a new component `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" bootstrap . --component <name>` (its toolchain and lockfile, which the commit takes), and `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" commit . --body "<why>"` (the task's reason for the change; alpha commits the update as one commit). Never edit that text by hand, not even to the bytes `update --dry-run` shows: `.claude/alpha/project.json` is its source, and a hand edit leaves the answers saying otherwise. The one exception is the project's own principles the update's note names for a new component (`<name> isn't in the components of these principles alpha doesn't write`): alpha doesn't write them, so add the component to the `components` of each that applies to it by hand in `docs/alpha/principles.toml`, after `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update .` and before its commit; Native and Subagents ask which apply, and Autopilot queues the `decision` `autopilot.md` describes.
4. Complete it only when every test it names exists and ran, the last run passed, every `Expected:` was compared with real output, and every deviation has a ruling (`evidence-before-done`). Then, with the commit, record `Task <N>: complete (commits <base>..<head>, tests: <command> → <result>)` and mark the todo done. With it, record one `Task <N>: Delta: <spec|plan> <anchor>: "<before>" -> "<after>"` per line of the spec or the plan its build differs from, `<anchor>` a requirement ID, `Task <M> Interfaces` or a section heading, `<before>` the text as written and `<after>` as built; section 4 applies them. A file the task changed only as a mechanical follow-on (a list, a count, a snapshot that grows with a new variant) goes on that line, before its `)`, as `also: <paths>`, not as a Ruling.

**Subagents.** Read `${CLAUDE_PLUGIN_ROOT}/skills/execute/subagents.md` in full before the first task and build each task by it: you are the controller, giving each task to a fresh implementer and a fresh task reviewer. Native reads its **Agent names.** too: they name the principles reviews every mode starts.

**Checkpoints.** In Native, Subagents and Autopilot alike, a principles review runs after each task the plan's `## Checkpoints` names: read `${CLAUDE_PLUGIN_ROOT}/skills/execute/checkpoints.md` in full before the first task, and run each checkpoint, and each review the user asks for during the build, by it.

**Autopilot.** You are the orchestrator `/alpha:autopilot` launched in the background, and you can't ask the user. Read `${CLAUDE_PLUGIN_ROOT}/skills/execute/autopilot.md` in full before anything else, and build by it and this skill together: it says how you convert a plan, keep the heartbeat, queue questions instead of stopping, rework and report.

## 4. Bring the docs in line

After the last task, and before the review, so the review covers the final tree. First give each ruling that `Rulings for the user:` lists its `Q<n>` line (`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --build` prints it), as section 2 says, so none reaches the review unasked. Then:

1. Bring the spec and the plan in line with what was built. Apply each `Delta` line of the ledger to the file it names, then search the code, tests and docs for each `<before>` text (`git grep -F`) and update each stale reference it finds, code and tests through an implementer in Subagents and Autopilot. A ruling that changes how it's built goes into `plan.md`; one that changes what it does is recorded in the spec's Decisions with the `decision` skill and needs the user's yes, asked in the reply. Commit both as one `docs` commit.
2. Verify: every test in the spec passes, and each acceptance check is exercised on the real thing where you can (run the CLI, the app, the endpoint) with what happened pasted. A check you couldn't exercise is unverified, not passed.
3. Check Done (`do`'s section 3) steps 1 to 3 hold: everything is committed before the review starts.

## 5. The final principles review

The review the merge guard asks for runs here (`docs/alpha/specification.md`, Review), over what changed since the last checkpoint, or the whole branch when the plan has none; it doesn't run again at the push, and nothing but a review fix and section 6's build log is committed after it.

1. Run the full suites: `python3 .claude/alpha/hooks/stop_checks.py tests`. Fix what fails as section 3 does.
2. Run the principles-reviewer agent once: `python3 .claude/alpha/hooks/review.py parts` lists the review's parts, and you start one principles-reviewer per part, in parallel, each prompt naming its part (`Review part 2 of 3.`), each a fresh one from a session started in the checkout that holds the branch, since the hook records only such a run. When they return, run `python3 .claude/alpha/hooks/review.py parts` again: the review is recorded when it ends `all parts recorded`. Otherwise run a fresh one once more for each part still `waiting`, from the checkout that holds the branch; still waiting, skip steps 3 and 4 and report `Review: not recorded` with why (the reviewer's reply had no json block or named another tree or part, or the session runs outside that checkout).
3. Fix its findings in one pass. Re-grade each by what a user gets if it ships, not by its label. Each fix gets a test written to fail first, then the fix, then the component's checks, then a commit with the docs it moves; write `Final: fixed <id> — <test>` in the ledger. A finding that stands gets a commit trailer `Accepts: <id> <reason>` and a ruling; only the user accepts one on a risk path, by replying `accept <id>`.
4. Run a fresh principles-reviewer per part as the follow-up review, started as step 2 says: it judges those findings and the files changed since. Check `python3 .claude/alpha/hooks/review.py parts` for `all parts recorded` as step 2 does: short of it, run a fresh one once more for each part still `waiting` from the checkout that holds the branch; still waiting, report `Review: not recorded` with why, the findings it was to judge left open. What it leaves open goes to the user in the reply, with its fix or the case for accepting it; never start a third review yourself, a rerun of one that didn't record aside.

## 6. Finish

First remove each rule a `Run need: added` line names from its file with the Edit tool, unless the user's answer said to keep it; a rule without such a line is never touched, and in Autopilot the launcher removes them. Write the build log and commit it, then delete the ledger with `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" build clean <root> <slug>`, which also removes the run's scratch and its check trees, and the heartbeat and agent records when no other run's ledger is in that checkout: the build log and `git log` are the record, the ledger only the working state. When it exits 1, it names what it couldn't remove and how to proceed: do that and call it once more; with no such ledger then, the run is already clean, and when it still exits 1, report what is left. The build log is `build-log.md` beside `plan.md`: a heading, the plan, the mode and the dates, then every `Task <N>: Ruling` line, numbered or not, and every `Delta`, `Checkpoint`, `Final:`, `Q<n>:`, `denied` and `blocked` line of the ledger, with every `amended` and `orchestrator fix` line, as a list item, word for word and in ledger order, stamps kept; the `Task <N>: complete`, pre-flight and `Build:` lines stay out, since `git log` has the commits. Commit it as one `docs` commit by the commit skill. A ledger holding

```text
2026-12-08T14:02Z Task 3: Ruling 1 [build low]: one error — per F2 — a rename
2026-12-08T14:31Z Task 3: complete (commits a1b2c3d..e4f5a6b, tests: 12 passed)
```

gives a `build-log.md` of

```markdown
# Build log: <plan title>

Plan: plan.md · built with subagents · 2026-12-08 to 2026-12-09

- 2026-12-08T14:02Z Task 3: Ruling 1 [build low]: one error — per F2 — a rename
```

In Autopilot mode, hand back the report `autopilot.md` describes instead, and leave the ledger for the launcher.

**Reply:** the folder and the mode, each acceptance check with its test and result, the rulings whose class isn't `none`, ranked as the Autopilot report ranks them, with how many more `build-log.md` holds, each checkpoint's `complete` line, the findings fixed and the deferred ones, what the follow-up review left open, the rulings that change the spec and wait for the user's yes, and what is still ahead before main (the push or pull request).
