---
name: plan
description: Write the implementation plan of an approved full-track spec in a project alpha installed - tasks an engineer who hasn't seen the code can build, each with its files, interfaces, test-first steps and expected output - self-review it, get it approved with the choice of native or subagent execution, then hand off to /alpha:execute. Use for /alpha:plan [folder], after /alpha:brainstorm, or when the user asks to plan a spec they approved.
---

<!--
Adapted from the `writing-plans` skill in superpowers (https://github.com/obra/superpowers).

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

# Plan

The second of the full track's three skills: `/alpha:brainstorm` wrote the research and the spec, this skill writes `plan.md` beside them, `/alpha:execute` builds it. A plan is the set of decisions the builder can't make alone: which files, which names and signatures, which values from the spec, which tests prove each task. Write it for an engineer who hasn't seen this code or this spec and writes idiomatic code once they know the exact interface and the exact test.

Folder: `$ARGUMENTS`

## 1. Check the project and the spec

Run section 1 of `${CLAUDE_PLUGIN_ROOT}/skills/do/SKILL.md`, and keep its section 3 rules throughout. The folder is the one named, else the newest under `docs/alpha/{features,bug-fixes,refactorings,perf}/` whose `specification.md` has no `plan.md` beside it. With no `specification.md`, or one whose Status isn't `approved by the user on <date>`, say which file is missing or unapproved and that `/alpha:brainstorm` makes it, and stop; a spec the user wrote by hand is planned once they approve it. Read the spec, `research.md` and the task's playbook in `${CLAUDE_PLUGIN_ROOT}/skills/do/playbooks/` in full.

## 2. Write the plan

1. Map the files first: which are created or changed and what each is responsible for. Keep the structure the codebase has; files that change together live together. A task that adds an enum variant, a code, a kind or a role searches for every list, exhaustive match, snapshot and test that counts its siblings, and names each file in its Files.
2. Cut the tasks. Each has a number and a name of two or three kebab-case words, as in `## Task 3 (pin-outputs): Pin outputs`. A task is the smallest unit with its own test cycle that a reviewer could reject while approving its neighbor, and it ends in one commit that passes the checks (`clean-history`). Fold setup, config and the docs that move with its paths (CONTRIBUTING.md, Documentation) into the task that needs them (`docs-with-code`).
   - A product requirement the work serves gets its Test cell filled in by the task that writes its test, as step 7 of the Feature playbook says: when its row says `planned` or names other files, that task has the step, and its Files `change` `.claude/alpha/project.json` and `docs/alpha/specification.md` (or only the project's own requirements doc).
   - Bug fix: one task, the test and the fix in one `fix` commit (the Bug fix playbook), unless the spec says otherwise.
   - Refactoring: the subtraction commit first (`subtract-first`), then small reshapes that each keep the pin green.
   - Perf: one task per hypothesis, cheapest first in the playbook's order, each with its keep rule: kept only when the number moves past the noise with the tests green, else reverted in full.
3. Write each step so the builder can write exactly one reasonable thing from it. A test step: the test's name, as CONTRIBUTING.md's Testing names tests (`R<n>` when the work serves a product requirement), and its assertions, with the spec's exact values. A code step: the signature (name, parameters, return type), its file, and the values the spec pins; a body only for an algorithm the signature and tests don't determine. A verification step: the command and the `Expected:` output that means it passed; a test step's run is expected to fail on the missing behavior. A step that uses another task's work points to that task's Interfaces instead of repeating it. Files names each path from the repository root: `create` for a file or folder that doesn't exist yet, a new test file included, `change` and `test` for one that does or that an earlier task creates. Every fact about an outside tool that a step or test relies on (an output field's name, an error code, a flag, an exit status) says where it came from: `verified: <the command you ran, or the doc and section>` or `unverified`. An unverified one makes the first step of the task that first uses it a spike: run the tool, record what it really prints, and let later steps follow the real output, with a Ruling where it differs. For example, `the CLI reports a missing sign-in as error subtype no_credential (unverified)` makes that task's step 1 `Run claude -p hi with no credential; record the error's subtype`. A risky algorithm gets a spike too: when the spec has an enumeration or search under a cap, an invariant it says holds by construction, or a walk whose cost grows with its input, the first step of the task that first builds it is a test on the worst input the spec allows (loops, unreachable code, the cap reached) with a time limit, run against a first sketch, its measured time and the invariant's result recorded as a Ruling. Each tool a step runs, other than the commands CLAUDE.md lists for a component, is such a fact too, marked `verified: <probe and its output>` or `missing: <probe and its output>`: probe a tool mise manages with `mise install --dry-run-code` and `mise which <tool>`, any other with `command -v <tool>` and `<tool> --version`, and compare its version with the one `mise.toml`, the lockfile or the toolchain file pins. A missing tool changes the step to need none, or becomes an `install` line in Run needs. In the test step, a value the spec pins (a version, a count, an error text) is written into its test, snapshot or golden file, before the code, and that run is expected to fail against the old value; a snapshot the spec doesn't determine is updated through the test runner (`INSTA_UPDATE=always` for an insta file snapshot, `UPDATE_EXPECT=1`, `-u`) or a tool already installed, else it is an `install` line. An end-to-end or slow test that pins a behavior is written in the task that builds the behavior, never a later one. A test that loops, waits or runs a process has a time limit, so a broken branch fails it instead of hanging it. A test's time limit holds under the full check run on a loaded machine (at least 2 s), or the test waits on an event rather than a sleep. When CONTRIBUTING.md holds a test speed budget, the task with a test expected over it names the Exceptions row it adds, with CONTRIBUTING.md in its Files. A test of an MCP server drives the server's binary over stdin and stdout (or the MCP Inspector's CLI mode), never through Claude Code's MCP approval, which only the user's session gives.
4. Write Global constraints: the spec's project-wide requirements (versions, limits, naming, copy), one line each, values verbatim. Every task includes them.
5. Write Review Focus: the five inputs or failure modes the spec implies but no task's tests exercise that are likeliest to bite a user, most likely first, each with what a reasonable user expects. Then add each one's test to the task that owns the code.
6. Write Checkpoints: the tasks after which `/alpha:execute` runs a principles review, so a violation is caught before later tasks build on it. Place one after the last task that adds a dependency, a public interface or a record format that later tasks consume; after the first task that brings in I/O or side effects at the edges; before a stretch of tasks that all build on one interface. A plan of 6 tasks or fewer has none and writes `None: 6 tasks or fewer.`; a longer one has at least one, about one per 4-6 tasks, and never one after the last task, which the final review covers. Each line is `- After Task <N>: <one-line reason>`, the reason naming what the later tasks build on. When the user drops every checkpoint at approval, the section says `None: dropped by the user.`
7. Write Run needs: what the build will need from the user, so section 4 asks it at the approval and no task stops on it. One line per need in the template's form, its answer `asks` until the user answers: `install` for a tool step 3 marked missing that its step can't do without (its version, source and download size); `dependency` for a new package a task adds (the package and its reason); `permission` for one narrow `Edit(...)` or command rule and the step that hits it, never `Write(...)` nor a broad rule, which auto mode drops (a step predictably hits one when it writes under a directory Claude Code protects, such as `.cargo`, `.husky`, `.devcontainer` or `.vscode`, or downloads what the session doesn't allow); `config` for a change to the project's config the build needs, with its file; a task that adds a component is a `config` line naming the component, asked at the approval, so `${CLAUDE_PLUGIN_ROOT}/skills/execute/run-needs.md` asks which of the project's own principles it joins before any task; the task then builds on the component the run need added and doesn't add it again. Each line's `instead:` is the plan change that needs nothing from the user, or `none`. With no needs, the section says `None.`

Plan shape:

<!-- rumdl-disable MD013 -->
<!-- The template's long lines are literal text Claude copies. -->

```markdown
# <Title>: plan

Status: draft | approved by the user on YYYY-MM-DD, built native | with subagents | by autopilot, in a worktree | in this checkout
Spec: specification.md · Research: research.md

<Goal in one sentence; the approach in two or three. Which tasks depend on which.>

## Global constraints

- <constraint, value verbatim from the spec>

## Review Focus

1. <input or condition>: <what a reasonable user expects>. Test: <task, test name>.

## Checkpoints

- After Task <N>: <one-line reason>

<or instead, in a plan of 6 tasks or fewer:> None: 6 tasks or fewer.

## Run needs

- <kind>: <what> — <tasks> — <cost> — instead: <the alternative, or none> — <answer>

<or instead:> None.

## Task <N> (<name>): <title>

`<type>(<scope>): <commit subject>`

- Files: create `<path>`; change `<path>`; test `<path>`.
- Interfaces: consumes <exact names and types from earlier tasks>; produces <exact names and types later tasks use>.
- Steps:
  1. Write `<test name>`: <assertions with the spec's values>. Run `<command>`. Expected: fails with <the missing behavior>.
  2. Write `<signature>` in `<path>`: <one line on the approach when the test leaves a choice>.
  3. Run `<command>`. Expected: <passing output>.
  4. Commit by the commit skill.
```

<!-- rumdl-enable MD013 -->

## 3. Self-review

Read the spec again with fresh eyes and check the plan against it; fix what you find in place.

1. **Spec coverage.** Every requirement and acceptance check has a task whose tests prove it; add a task for one that doesn't.
2. **Spec trace.** Each requirement's Test column names a test file and a level; one task writes that test at that level, with a test step for it and the file in its Files. A plan that needs another file or level changes the spec's row and shows the change at the approval.
3. **Step scan.** No step decides nothing ("handle edge cases", "add validation", "TBD", a name no task defines), and none carries a body the signature and tests already determine. No `Expected:` holds an estimate ("about 75"): it holds the exact value, or a bound with the command that checks it.
4. **Consistency.** Names, signatures and types match across the spec and every task, each value's type and width too: a function called one thing in task 3 and another in task 7 is a bug, and so is a count that is `u32` in the spec and `u16` in a task.
5. **Review Focus.** Each line has its test in the owning task; an empty section means you looked and found none.
6. **Checkpoints.** The count rule holds (none in a plan of 6 tasks or fewer, else at least one, about one per 4-6 tasks), each checkpoint has its reason, and none follows the last task.
7. **Proportion.** A plan several times longer than its spec has written the code instead: replace bodies with signatures and assertions.
8. **Paths and references.** Run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" plan check <folder>` and fix every problem it prints until it prints `ok:`: a task without its name, a `change` or `test` path that doesn't exist and no earlier task creates, a `create` path that exists, a `Task <N>` that isn't in the plan or carries another task's name (left after a reorder), a task consuming from a later task or from one that doesn't produce what it consumes, a checkpoint after a missing or the last task, a task without its subject line or whose subject the project's commit-msg hook refuses.
9. **Outside facts.** Every fact about an outside tool says `verified: <source>`, `missing: <probe and its output>` or `unverified`, and each unverified one has its spike step.
10. **Risky algorithms.** Each enumeration or search under a cap, invariant held by construction and walk whose cost grows with its input has its spike step, on the worst input with a time limit, in the task that first builds it.
11. **Run needs.** Every `missing` tool is replaced in its step or listed as an `install` line, every new dependency is listed as a `dependency` line, and each line has its `instead:`.
12. **Generated files.** A file a principle says is generated (fixtures, corpora, snapshots a script builds) is made by its generator: its task names the generator and the `generate` task in `mise.toml` that runs it, and never makes the file by hand.
13. **First reader.** Every field, function, type or export a task adds is read by that task's non-test code, since a lint like Rust's `dead_code` under `-D warnings` doesn't count a test as a reader; else it moves to the first task that reads it, and that task's Files names the file that holds it. After a move, run `plan check` again until it prints `ok:`.
14. **Principles.** Read each task against the active principles and the rules they cite (`docs/alpha/principles.toml`, CLAUDE.md's Stack rules, the rule sections their statements name). A task that would break one is rewritten to keep it; when the spec needs the break, the plan asks the user at the approval for an override with the decision skill, never a `shortcut:` note.
15. **Text checks.** When `docs/alpha/principles.toml`'s `[[repo_checks]]` has `id = "typos"`, run `mise exec -- typos <folder>/plan.md`; when it has `id = "markdown"`, run `mise exec -- rumdl check <folder>/plan.md`. Fix every finding before you ask for the approval; this check comes last because every fix above edits the plan.

## 4. Approval and the mode

1. Get the user's approval of the plan, every time, and their choice of how to build it and, for Native or Subagents, where. Show the plan's path, its tasks in one line each, its checkpoints with the task each follows, its run needs, each override a task needs (self-review's Principles) and each spec row the plan changed, then ask for the approval and the mode, with your recommendation and one sentence of why (how many tasks, how much they depend on each other's interfaces, what a shipped mistake would cost):
   - **Native**: you build every task yourself in this session, test-first, with a ledger. Cheapest and fastest.
   - **Subagents**: a fresh subagent builds each task, one at a time, and a fresh reviewer checks it against the spec before the next starts. More thorough; costs a fresh context per task and per review.
   - **Autopilot**: a background orchestrator builds every task with a subagent and a reviewer each, never asks, and asks the questions it queued only when it's done; the user's session stays free. The thorough mode's cost, without the waiting.

   Only once the user has picked Native or Subagents, ask where as its own question, never in the same dialog as the mode, so Autopilot never shows it: **a new worktree**, recommended, so the user's checkout stays free while the build runs (the checkout goes back to the default branch and the session moves into a worktree on the plan's branch), or **this checkout**. Autopilot always gets its own worktree. A session already in a linked worktree builds there, and a trunk-based project (CONTRIBUTING.md's Branching) builds in this checkout, since its plan's branch is the default branch: both without the question.

   The user can accept the checkpoints, move them or drop them: a move or a drop edits the plan's Checkpoints section, and dropping them all writes `None: dropped by the user.` there. On changes, edit the plan and ask again.

   Ask each Run needs line that says `asks` in the same round as the approval, one dialog per line (`AskUserQuestion` when it's in your tool list): the need with its cost the recommended option, and its `instead:` the other when it has one. Write the answer on the line in place of `asks`: `approved by the user on <date>` or `declined by the user on <date>`, followed by `: <what it settles>` only when the answer sets a condition, stated neutrally and never in the user's words. A declined line changes the plan to its alternative, or, with none, to a change the user agrees to, before the approval completes.

2. Set its Status, and commit `plan.md`, with `specification.md` when the plan changed a row of it, as one `docs` commit by the commit skill (`.claude/skills/commit/SKILL.md`).

3. Hand off to `/alpha:execute` with the folder: invoke the `alpha:execute` skill, and no other. With Autopilot, hand off to `/alpha:autopilot` with the folder instead: invoke the `alpha:autopilot` skill.

**Reply:** the plan's path, its tasks in one line each, the Review Focus, the checkpoints, the run needs with their answers, the mode the user chose, and the hand-off to `/alpha:execute` or `/alpha:autopilot`.
