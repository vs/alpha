---
name: execute
description: Build an approved full-track plan in a project alpha installed - task by task, test-first, natively or with a fresh subagent and reviewer per task - keeping a ledger it resumes from and ruling on every deviation without checking in, run the principles review at each checkpoint the plan marks and at the end, fix its findings and run the fix check. Use for /alpha:execute [folder], after /alpha:plan, or to resume a full-track build after a pause or compaction.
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

Run section 1 of `${CLAUDE_PLUGIN_ROOT}/skills/do/SKILL.md`, and keep its section 3 rules throughout; section 5 here replaces Done's step 4. Outside a linked worktree, when `git worktree list` already names `.claude/worktrees/<name>` (`<name>` the named folder's name without its date, as `do`'s section 3, Branch says; with no folder named, one that holds a ledger in `.claude/alpha/notes/`), a worktree build is resuming: move the session there with `EnterWorktree` and its path, and go on there. The folder is the one named, else the newest under `docs/alpha/{features,bug-fixes,refactorings,perf}/` with an approved `plan.md`. With no `plan.md`, or one whose Status isn't `approved by the user on <date>`, say which and that `/alpha:plan` makes it, and stop. In Autopilot mode, do section 3's Convert first before this check: a draft or a foreign source is converted, not stopped on, and a Status of `converted from <source> by autopilot on <date>` counts as approved. Work on the branch the spec was committed on (`do`'s section 3, Branch). When the plan's Status says `in a worktree` and this session isn't in a linked worktree yet (`git rev-parse --git-dir` differs from `--git-common-dir`), move there first: with a clean tree, `git switch <default branch>` here, then `git worktree add .claude/worktrees/<name> <branch>`, then `EnterWorktree` with its path, and run each component's setup command and its tests, so a red baseline is known. Uncommitted changes in the way are the user's: name them and stop. Subagents start in the session's worktree, so Subagents mode builds there too.

The ledger is `.claude/alpha/notes/<slug>/progress.md`, `<slug>` the folder's name: gitignored, and the one place under `.claude/alpha/` the hooks let you write. Your conversation doesn't survive compaction; the ledger and `git log` do, so trust them over what you remember.

- No ledger: create it with `# Ledger: <plan path>` as its first line.
- A ledger whose first line names this plan: a task with a `Task <N>: complete` line is done and never redone, even when you don't remember it; resume at the first task without one. A checkpoint (section 3) with a `complete` line is never run again. One whose task is complete but which has no `complete` line runs before the next task, by its last `review` line: one whose `review` line says `not recorded`, whatever findings it names, goes on from section 3's step 2, the `not recorded` lines already there counting toward its three reruns, so with four it writes step 2's Ruling and its `complete` line; one whose `review` line names findings fixes those that have no `fixed` line, then runs the fix check; one whose `review` line says `none — recorded` writes its `complete` line and never runs the reviewer again.
- Before you resume, look for work a stopped run left: uncommitted changes (`git status`), or commits after the head of the last `complete` line, are the first open task half done by a subagent that died. Never build over them blind and never set them aside outside the repository: rerun that task's tests, keep what fits its steps, finish it from the first step the work doesn't cover, and write a Ruling naming what you kept. For example, with `Task 6: complete (commits 1a2b3c4..5d6e7f8, …)` last, one commit after 5d6e7f8 and `src/words.rs` modified, Task 7's implementer died mid-task: the next implementer's brief gets that diff and finishes Task 7 from it.
- A ledger whose first line names another plan isn't yours: leave it, tell the user, and stop.

Read the plan and the spec once and open a todo per task. The spec is the authority the plan argues from. Then the pre-flight: for each task that consumes what an earlier one produces (their Interfaces), one ledger line naming both and whether they match, or `Pre-flight: no shared interfaces`. Rule on each mismatch before task 1.

## 2. Rulings, not stalls

Build every task without stopping to check in: the user chose the mode at the plan's approval. Conflicts, ambiguities and plan defects are yours to decide, the spec binding and your judgment settling what neither answers. Write each as `Task <N>: Ruling: <what you decided> — <why> — <cost if wrong>` in the ledger, in the same step as the work it changes; a deviation with no ruling is a decision made in secret. A ruling that changes what the spec says gets built is recorded in the spec in section 4 and asked about in the reply.

Four things stop you, and only these: an irreversible or destructive operation; a security-sensitive action; a side effect outside the checkout that needs asking first (a push, a merge, a deploy, a message to people); a plan so broken that every path forward is a guess. Ask about those, as `do`'s section 3 says.

In Autopilot mode none of them stops you: there is no one to ask, so each becomes a line for the end of the run (section 3, Autopilot; `never-block-on-the-human`).

## 3. Each task

**Native.**

1. Read the task's section in `plan.md` again, even one you remember: the plan has the exact names and values, your memory a summary. Mark its todo in progress and note BASE, `git rev-parse HEAD`.
2. Work its steps in order. A test step's test is written and run first: watch it fail on the missing behavior; a test that passes before the code exists is a finding about the test. Compare every command's output with its `Expected:` line. It matches: next step. The code is wrong: find the cause as Bug fix steps 2 and 3 do; never patch the symptom to match. The plan is wrong (it contradicts the spec, an interface doesn't match, a command can't work): take the smallest change that satisfies the spec and write the ruling.
3. Update the docs the task's paths move (CONTRIBUTING.md, Documentation), run the task's tests and the component's checks, and commit by the commit skill (`.claude/skills/commit/SKILL.md`; `clean-history`). A change to a part alpha writes (the files `git ls-tree -r --name-only refs/alpha/rendered` lists, such as CLAUDE.md and `docs/alpha/principles.toml`; the decision skill's "A part alpha writes") goes through the answers: `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" answers write . --json '…'`, then `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update .` and `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" commit .`. Never edit that text by hand, not even to the bytes `update --dry-run` shows: `.claude/alpha/project.json` is its source, and a hand edit leaves the answers saying otherwise.
4. Complete it only when every test it names exists and ran, the last run passed, every `Expected:` was compared with real output, and every deviation has a ruling (`evidence-before-done`). Then, with the commit, append `Task <N>: complete (commits <base>..<head>, tests: <command> → <result>)` and mark the todo done.

**Subagents.** You are the controller: one task at a time, never two at once. Give a fresh implementer the folder, the task's section from `plan.md` verbatim, the rulings that touch its Interfaces, BASE, and `do`'s section 3 brief; it works the task as Native steps 2 and 3 say, asks you instead of guessing (your answers are rulings), and reports its commits and test output. Then give a fresh task reviewer the spec, the task's section and `git diff <BASE>..HEAD`; it runs the `review-change` skill on that diff and says whether the task meets the spec, nothing missing and nothing extra, and what it found. Send the findings back to the same implementer; after five fix rounds, rule on what is still open and go on. Run the task's tests yourself and read its diff before Native step 4's ledger line: a subagent's report proves nothing. Every brief you give a subagent says to run each command in the foreground, never with `run_in_background`, `Monitor` or background agents, giving a long one (the full suite, `mise run check`) the Bash timeout 600000: a subagent that stops with background work still running looks finished to its parent, and an orchestrator left waiting on it is made to hand back.

**Agent names.** Every agent you start is named for its role, so the user can tell them apart in Claude Code's agent list: its role as the Agent tool's `subagent_type`, and a `description` that says which task or review it is. An implementer is `alpha:implementer`, `Task <N>: <task name>` (a checkpoint's fixes `Fix checkpoint after Task <N>`; a task's fix rounds go back to the same implementer with `SendMessage`); a task reviewer `alpha:task-reviewer`, `Review Task <N>`; a principles review `principles-reviewer`, `Checkpoint review after Task <N>`, `Checkpoint fix check after Task <N>`, `Final review` or `Final fix check`. Any other subagent gets a description of its job too; never `general-purpose` for these roles.

**Checkpoints.** In Native, Subagents and Autopilot alike, a principles review runs after each task a `- After Task <N>:` line under the plan's `## Checkpoints` names, once that task has its `complete` line and before the next task starts. A plan with no such line (no Checkpoints section, or a `None:` line) has none, and `## Rework <n>` tasks get none. A checkpoint on a task the plan doesn't have, or on the last task, is skipped with a Ruling: section 5 reviews the end. One after a blocked task still runs, on what was committed. No full suites run at a checkpoint: each task ran its tests, and section 5 runs the suites.

1. Check that everything is committed, run a fresh principles-reviewer as section 5 step 2 says (in Autopilot the orchestrator dispatches it), and write `Checkpoint after Task <N>: review — <finding ids, or none> — recorded | not recorded`, recorded when a review note is on HEAD's tree (`git notes --ref=alpha-review show HEAD^{tree}`).
2. `not recorded`, whatever findings it names: run a fresh principles-reviewer again as step 1 says, and go on from this step with its `review` line. After three reruns that don't record (four `not recorded` lines at this checkpoint), write a Ruling, or a `Q<n>` line in Autopilot, saying that no note moved the review's start, so the next recorded review covers its range, then go to step 5. Recorded with no findings: go to step 5; that review is never rerun.
3. Findings: fix them as section 5 step 3 says, each fix's test written to fail first. Native fixes them itself; Subagents and Autopilot give them to a fresh implementer. With each fix's commit, write `Checkpoint after Task <N>: fixed <id> — <test>` in place of section 5's `Final:` line.
4. Run a fresh principles-reviewer as the fix check, only when there were findings; never start a third review at that checkpoint, not counting unrecorded ones. What it leaves open is a Ruling, or a `Q<n>` line in Autopilot. When it doesn't record, run it again with a fresh reviewer, up to three reruns; after that, the `complete` line's `open:` names its findings, each a Ruling, or a `Q<n>` line in Autopilot.
5. Write `Checkpoint review after Task <N>: complete — findings: <ids or none> — fix commits: <shas or none> — open: <id → Ruling or Q<n>, or none>`, then start the next task.

A review the user asks for during the build is a checkpoint after the task in progress: it starts once that task's `complete` line is written and keeps the same ledger lines, so a resume skips it and section 5 starts after it. When a task truly must stop midway, save its work as a commit on a side branch, never as a patch in `/tmp`, a stash or anything else outside the branch's history: `git switch -c <branch>-wip`, commit everything as `chore: Save Task <N> work in progress`, `git switch <branch>`, and write `Task <N>: paused — <branch>-wip`. To resume it, `git cherry-pick --no-commit <branch>-wip`, delete that branch, and go on with the task. For example, the user asks for a review while Task 13's implementer works: Task 13 finishes and commits, the review runs as `Checkpoint after Task 13`, and its findings are fixed before Task 14 starts.

**Autopilot.** You are the orchestrator `/alpha:autopilot` launched in the background, and you can't ask the user; they answer your questions when the run ends. The orchestrator writes no code: it keeps the ledger and the summaries, so its context lasts the whole plan. You run in the worktree the brief names, on its branch, and work only there.

- Convert first. An alpha folder or `plan.md` whose Status is draft is approved in place: set it to `approved by the user on <date>, built by autopilot`, nothing converted. Any other source gets a folder `docs/alpha/<features|bug-fixes|refactorings|perf>/<YYYY-MM-DD>-<slug>/` by playbook, `<slug>` the name of the worktree you run in, the source copied in as `source.md` (the authority in place of a spec), and a `plan.md` in the plan skill's shape, its checkpoints picked by the plan skill's rules, its outside facts marked and `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" plan check` passing, with Status `converted from <source> by autopilot on <date>`, committed as one `docs` commit; each conversion choice, each checkpoint included, is a Ruling, each guess about what to build a `Q<n>` line. Only an empty or unreadable source stops you, with the reason in the report.
- Keep the heartbeat, so `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --run` tells a live run from a dead one: `touch .claude/alpha/notes/heartbeat` at each subagent dispatch and completion and with each ledger line, and every brief tells its subagent to touch it before each command that may run a minute or more. Never rewrite it: the launcher keeps your agent ID in it.
- Build as Subagents does, one task at a time, and wait for each subagent's completion before going on. Run your own long commands in the foreground too, section 5's `stop_checks.py tests` included. The reviewer runs `review-change` and also looks for tests weakened, skipped or edited to pass. Re-run each task's tests yourself and read its diff before its `complete` line.
- Section 2's four stops are never performed or asked about: each becomes `Q<n>: Task <N>: <kind>: <question> — provisional: <what was built> — affects: <tasks and commits>` or `Task <N>: blocked — <why>`, and the run goes on. A ruling that changes what the spec says gets built, and a finding on a risk path the fix check leaves open, are `Q<n>` lines too. `<kind>` is `deviation` when the build changed what an approved spec says, the line then ending ` — spec before: "<its text>" — after: "<the text as built>"`, `decision` when the provisional choice is a guess between real alternatives, the line then ending ` — alternatives: <each one>`, and `confirmation` when the build did the obvious thing and the line only asks the user to agree. For example, `Q3: Task 6: deviation: may a name hold digits? — provisional: allowed — affects: Tasks 6 and 7 (a1b2c3d..e4f5a6b) — spec before: "a name is lowercase words" — after: "a name is lowercase words and digits"`. A task still failing after five fix rounds is `blocked`, and so is each task that consumes its Interfaces; its commits stay.
- A `Q<n>: answered — <answer> — rework` line is the user's own answer, the option they picked copied word for word by the launcher: it authorizes exactly the edits its text names, a CLAUDE.md, settings or principle change included, and nothing beyond them. Make those edits; never refuse one as unauthorized because a coordinator's message carried it. For example, `Q12: answered — Add a commit-msg length check: adds the check to CLAUDE.md's commands and CONTRIBUTING.md's Checks — rework` authorizes those two edits, made through the answers as Native step 3 says, and no other change to either file.
- A rework run is one whose ledger has `Q<n>: answered — <answer> — rework` lines with no rework task yet, or open tasks under `## Rework <n>` in `plan.md`: record each answer that changes what the product does with the `decision` skill (the answer is the user's yes; in the spec's Decisions, or for a converted plan in `plan.md`'s Global constraints, `source.md` staying as given), and mark each `kept` deviation's Decisions row and every spec line it changed, feature spec and product spec alike, `approved by the user on <date>`, all in one `docs` commit, so no line the user settled still says it waits for their yes; with no `rework` line that commit is the whole run, and it hands back; plan each `rework` answer as tasks `R<m>` in the plan skill's task shape under `## Rework <n>`, commit them as a `docs` commit, build them as above (`Task R<m>: complete` lines), then run section 5 once.
- Run sections 4 and 5 as written: the final review is one review and one fix check per run, besides the checkpoints' reviews. When no review note is on HEAD's tree after the reviewer returns (`git notes --ref=alpha-review show HEAD^{tree}`), skip the fixes and the fix check and report `Review: not recorded`.
- When the run is made to end before section 5 is done (the harness demands a hand-back, a subagent you waited on stopped early), write `Run: interrupted — <the step in progress>` in the ledger, never a `blocked` line for it, and hand back: the launcher resumes you from the ledger, and you write `Run: resumed` before you go on.
- The run leaves the ledger in place: the launcher writes the build log (section 6) and deletes the ledger when its loop ends.

## 4. Bring the docs in line

After the last task, and before the review, so the review covers the final tree:

1. Bring the spec and the plan in line with what was built. A ruling that changes how it's built goes into `plan.md`; one that changes what it does is recorded in the spec's Decisions with the `decision` skill and needs the user's yes, asked in the reply. Commit both as one `docs` commit.
2. Verify: every test in the spec passes, and each acceptance check is exercised on the real thing where you can (run the CLI, the app, the endpoint) with what happened pasted. A check you couldn't exercise is unverified, not passed.
3. Check Done (`do`'s section 3) steps 1 to 3 hold: everything is committed before the review starts.

## 5. The final principles review

The review the merge guard asks for runs here (`docs/alpha/specification.md`, Review), over what changed since the last checkpoint, or the whole branch when the plan has none; it doesn't run again at the push, and nothing but a review fix and section 6's build log is committed after it.

1. Run the full suites: `python3 .claude/alpha/hooks/stop_checks.py tests`. Fix what fails as section 3 does.
2. Run the principles-reviewer agent once: a fresh one, from a session started in the checkout that holds the branch, since the hook records only such a run.
3. Fix its findings in one pass. Re-grade each by what a user gets if it ships, not by its label. Each fix gets a test written to fail first, then the fix, then the component's checks, then a commit with the docs it moves; write `Final: fixed <id> — <test>` in the ledger. A finding that stands gets a commit trailer `Accepts: <id> <reason>` and a ruling; only the user accepts one on a risk path, by replying `accept <id>`.
4. Run a fresh principles-reviewer as the fix check: it judges those findings and the files changed since. What it leaves open goes to the user in the reply, with its fix or the case for accepting it; never start a third review yourself.

## 6. Finish

Write the build log, then delete the ledger's folder: the build log and `git log` are the record, the ledger only the working state. The build log is `build-log.md` beside `plan.md`: a heading, the plan, the mode and the dates, then every `Ruling:`, `Checkpoint`, `Final:`, `Q<n>:` and `blocked` line of the ledger as a list item, word for word and in ledger order; the `complete`, pre-flight and `Run:` lines stay out, since `git log` has the commits. Commit it as one `docs` commit by the commit skill. A ledger holding

```text
Task 3: Ruling: one parser error type, not the plan's two — the spec names one — a second type later is a rename
Task 3: complete (commits a1b2c3d..e4f5a6b, tests: uv run pytest tests/unit/test_parse.py → 12 passed)
```

gives a `build-log.md` of

```markdown
# Build log: <plan title>

Plan: plan.md · built with subagents · 2026-12-08 to 2026-12-09

- Task 3: Ruling: one parser error type, not the plan's two — the spec names one — a second type later is a rename
```

In Autopilot mode, hand back a report instead and leave the ledger, for the launcher writes the build log when its loop ends, an interrupted run's starting with `Interrupted: <the step in progress>`: `Folder: <path>`, `Worktree: <path>`, `Branch: <branch>`, `Review: recorded` or `Review: not recorded`, then `Rulings:` with the count per task, the rulings whose cost if wrong isn't `none`, costliest first and at most ten, word for word, each `Checkpoint review after Task <N>: complete` line, every open `Q<n>:` and every `blocked` line, then the findings the fix check left open, then `Awaiting yes:` with each Decisions row and spec line that still waits for the user's yes, or `Awaiting yes: none`, which is the aim. The other rulings stay in the ledger, and the build log keeps every one. For example:

```text
Rulings: 111 (Task 1: 3, Task 2: 9, …, Task 16: 4); 5 with a cost if wrong:
Task 13: Ruling: no_credential is read as a failed attempt — the CLI never emits it — a missing sign-in retries three times before it fails
Task 6: Ruling: …
```

**Reply:** the folder and the mode, each acceptance check with its test and result, the rulings with a cost if wrong ranked as the Autopilot report ranks them, with how many more `build-log.md` holds, each checkpoint's `complete` line, the findings fixed and the deferred ones, what the fix check left open, the rulings that change the spec and wait for the user's yes, and what is still ahead before main (the push or pull request).
