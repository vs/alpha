---
name: autopilot
description: Build any plan to the end in the background in a project alpha installed - launch one orchestrator subagent that builds an approved full-track plan, or any other plan file it converts first, task by task without asking anything, then ask the questions it queued in one round and launch rework runs from the answers until the build is what the user wants. Use for /alpha:autopilot [plan file or folder], when the user picks Autopilot at the plan's approval, or to resume or answer an autopilot run.
---

<!--
Adapted from the `subagent-driven-development` skill in superpowers (https://github.com/obra/superpowers).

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

# Autopilot

The full track's hands-off way to build: `/alpha:plan` offers it beside Native and Subagents, and it takes any plan file. You are the launcher, in the user's session: you start one orchestrator in the background and give the session back; when it finishes, you ask what only the user can decide and start the rework. The orchestrator runs `/alpha:execute` in its Autopilot mode; the ledger is the record between you.

Plan: `$ARGUMENTS`

## 1. Check the project and the input

Run section 1 of `${CLAUDE_PLUGIN_ROOT}/skills/do/SKILL.md`, and keep its section 3 rules throughout. Resolve the input; the first match wins:

1. A full-track folder under `docs/alpha/{features,bug-fixes,refactorings,perf}/`: its `plan.md`.
2. A `plan.md`.
3. Any other file: passed on for the orchestrator to convert into a folder and a `plan.md`.
4. Nothing: the folder of the newest ledger in `.claude/alpha/notes/` whose plan's Status says `by autopilot`, else the newest folder with a `plan.md`, as `/alpha:execute` picks it.

Whatever matched: a draft `plan.md` is passed on for the orchestrator to approve in place; an approved one built native or with subagents gets its Status mode set to `built by autopilot`, committed as a `docs` commit, so Session pickup routes the run back here.

Then the ledger, `.claude/alpha/notes/<slug>/progress.md`, when there is one:

- It changed in the last 15 minutes (`find <ledger> -mmin -15` prints it): a run looks live. Say so and stop; two orchestrators on one ledger corrupt it. Once its session is closed and the ledger is older, run `/alpha:autopilot <folder>` again to resume.
- Its first line names another plan: it isn't yours; leave it, tell the user, and stop.
- Every task has a `complete` or `blocked` line and an open question or a `blocked` line is left (an open question is a `Q<n>:` line with no `Q<n>: answered` line): go straight to section 3, so a blocked task reaches the user instead of five more fix rounds.

The run uses this session's own checkout, on the plan's branch (`do`'s section 3, Branch); a converted plan with no branch gets `git switch -c <slug>`, `<slug>` from the source's file name, when the checkout is on the default branch with a clean tree. Never a separate worktree: the hooks find the project from the session's cwd, so a run elsewhere would point the guards, the Stop checks and the reviewer at the wrong tree. To keep the main checkout free, the user starts this session in a worktree. Tell them not to edit this checkout until the run ends.

Unless this session runs in auto mode, warn that a background subagent's permission prompt waits for the user and stalls the run until they answer it. Change no settings.

## 2. Launch the orchestrator

Dispatch exactly one background general-purpose subagent, on the chat's model, with this brief, filled in:

> You are the orchestrator of an autopilot run in `<checkout>`, on branch `<branch>`. Read `${CLAUDE_PLUGIN_ROOT}/skills/execute/SKILL.md` in full and run it in its Autopilot mode on `<folder, plan.md or source file>`. You can't ask the user: every question goes in the ledger as that mode says. Wait for each subagent's completion notification before you go on, and never hand back while one runs. Follow CLAUDE.md, `docs/alpha/principles.toml`, `docs/alpha/specification.md` and `CONTRIBUTING.md`. Hand back the mode's report.

Then reply and end the turn: the session is the user's again (`never-block-on-the-human`). Its completion arrives later as a notification, and section 3 starts then.

## 3. The questions

Read the ledger, not only the report: the report is a summary, the ledger and `git log` are the record (`evidence-before-done`). Every task has a `complete` or `blocked` line, and the commits each names exist.

1. When the report says `Review: not recorded` (no note on HEAD's tree), run execute's section 5 from this session first: the full suites, the principles-reviewer, its fixes and the fix check. A finding it leaves open on a risk path becomes a question.
2. Ask every open question in one round: `AskUserQuestion`, at most four per dialog, each with its provisional choice as the first, recommended option and what it affects in that option's description; the rest in further dialogs, back to back. With them, show each blocked task and why, and what the fix check left open, with its fix or the case for accepting it. An instruction about a blocked task is an answer too.
3. No open question and nothing blocked: delete the ledger's folder, as section 4 step 3 says, and go to the reply.

## 4. Rework

1. Write `Q<n>: answered — <answer> — kept | rework` in the ledger for each answer: `kept` when it confirms the provisional choice, `rework` when it doesn't. An answer that changes what the product does is recorded with the `decision` skill, the answer being the user's yes: in the spec's Decisions, or for a converted plan in `plan.md`'s Global constraints (its `source.md` stays as given). Commit those as one `docs` commit.
2. Any `rework` line: launch the orchestrator again on the folder, as section 2 says, for a rework run; it plans and builds the rework tasks and runs one review and one fix check. When it finishes, section 3 again.
3. The loop ends when no question is open and nothing is blocked, or the user says done. Then delete the ledger's folder: the git history is the record now.

Autopilot never pushes, opens a pull request or merges: the push or pull request and the merge guard stay the user's.

**Reply:** at launch, the folder, the branch and checkout to leave alone, the permission warning when it applies, and that the questions come when the run ends; at the end of a round, each task with its result, every ruling with what it costs if wrong, each answer and what it changed, the questions still open, the blocked tasks, what the fix check left open, and what is still ahead before main.
