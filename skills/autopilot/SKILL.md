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

Run section 1 of `${CLAUDE_PLUGIN_ROOT}/skills/do/SKILL.md`, and keep its section 3 rules throughout. First note `git rev-parse --show-toplevel`, the started checkout: a run need's permission rule goes there. Resolve the input; the first match wins:

1. A full-track folder under `docs/alpha/{features,bug-fixes,refactorings,perf}/`: its `plan.md`.
2. A `plan.md`.
3. Any other file: passed on for the orchestrator to convert into a folder and a `plan.md`.
4. Nothing: the folder of the newest ledger in `.claude/alpha/notes/` of any checkout `git worktree list` names whose plan's Status says `by autopilot`, else the newest folder with a `plan.md`, as `/alpha:execute` picks it.

Then the ledger, `.claude/alpha/notes/<slug>/progress.md`, in whichever checkout `git worktree list` names holds it (a run's ledger lives in its worktree):

- Run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --run <slug>` and read its `State:` line, which weighs the newest of the heartbeat the orchestrator touches, the ledger, the branch's last commit and the worktree's uncommitted edits. `live`: a run is working; say so with its `Tasks:`, `Current:` and `Last commit:` lines, and stop, since two orchestrators on one ledger corrupt it. `stopped` (nothing changed for 20 minutes) or `interrupted` (it handed back early): no orchestrator is working; tell the user which and since when, and when its `Current:` line names a task, resume it as section 3 step 1 says, without asking. For example, `State: stopped, no activity for 3 h 5 min` after the laptop slept is an orchestrator that died with the session, and `State: live, last activity 2 min ago` during a 40-minute task is an implementer still editing and committing, though the ledger hasn't changed.
- Its first line names another plan: it isn't yours; leave it, tell the user, and stop.
- Every task has a `complete` or `blocked` line, the ledger's last `Run:` line isn't `Run: interrupted`, and an open question or a `blocked` line is left (an open question is a `Q<n>:` line with no `Q<n>: answered` line): go straight to section 3, so a blocked task reaches the user instead of five more fix rounds.

Whatever matched: a draft `plan.md` is passed on for the orchestrator to approve in place; an approved one built native or with subagents gets its Status mode set to `built by autopilot`, committed as a `docs` commit, so Session pickup routes the run back here.

The run gets its own worktree, so this checkout stays the user's: `.claude/worktrees/<name>` on the plan's branch, the one its spec was committed on, named as `do`'s section 3, Branch says. When `git worktree list` already names a worktree on it (an earlier run, a worktree build), the run goes on there, ledger and all. Otherwise, with a clean tree, `git switch <default branch>` here when this checkout is on it, then `git worktree add .claude/worktrees/<name> <branch>`; uncommitted changes in the way are the user's: name them and stop. A file to convert, or a plan on the default branch (trunk-based), gets a new branch from this checkout's HEAD: `git worktree add .claude/worktrees/<name> -b <type>/<name>`, its type by the playbook the plan reads as and its name from what it builds; when neither the file's title nor its content gives a clear name (a file called `plan.md` or `notes.txt`), ask the user, as that rule says.

Then meet the plan's run needs before the dispatch: read `${CLAUDE_PLUGIN_ROOT}/skills/execute/run-needs.md` in full and work it from inside the run's worktree (`EnterWorktree` and its path, back with `ExitWorktree` and `keep`), its permission rules going to the started checkout; a file to convert gets its needs after its conversion, as section 3 step 1 says. A stop there dispatches nothing: when the ledger exists (step 6 made it), write `Run: interrupted — run needs` in it, so a relaunch meets the needs as section 3 step 1 says instead of reading a run with no orchestrator as live, or as stopped and dispatching one without them; leave the worktree (`ExitWorktree` and `keep`), then say what stopped it and how to go on, and end the turn.

Unless this session runs in auto mode, warn that a background subagent's permission prompt waits for the user and stalls the run until they answer it. Change no settings.

## 2. Launch the orchestrator

Move this session into the run's worktree with `EnterWorktree` and its path, dispatch exactly one background agent there, `alpha:orchestrator` with the description `Orchestrator: <name>`, on the chat's model, with no `isolation` (it would make an `agent-<hash>` worktree of its own), then come back with `ExitWorktree` and `keep`: the orchestrator stays in the worktree it started in, its subagents start there too, and alpha's hooks check that worktree. Right after the dispatch, write the agent ID the Agent tool returned to the run's heartbeat, `<worktree>/.claude/alpha/notes/heartbeat`, as one line `orchestrator: <agent id>` (make the folder first): that starts the heartbeat, and a resume reads the ID there. The brief, filled in:

> You are the orchestrator of an autopilot run, in the worktree `.claude/worktrees/<name>` on branch `<branch>`; work only there. Read `${CLAUDE_PLUGIN_ROOT}/skills/execute/SKILL.md` and `autopilot.md` beside it in full and run it in its Autopilot mode on `<folder, plan.md, or the source file's absolute path>`. The run needs were met in <the commits section 1 made meeting them, or none>: they are no task's work. You can't ask the user: every question goes in the ledger as that mode says. Wait for each subagent's completion notification before you go on, and never hand back while one runs. Run every command in the foreground, never with `run_in_background`, `Monitor` or background agents, and give every subagent the same rule. Follow CLAUDE.md, `docs/alpha/principles.toml`, `docs/alpha/specification.md` and `CONTRIBUTING.md`. Hand back the mode's report.

Then reply and end the turn: the session is the user's again (`never-block-on-the-human`). Its completion arrives later as a notification, and section 3 starts then. When the user asks how the run is going meanwhile, run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --run` and relay its lines; don't read the ledger, `git log` or `ps` by hand.

## 3. The questions

Read the ledger in the worktree the report names (`Worktree: <path>`), not only the report: the report is a summary, the ledger and `git log` are the record (`evidence-before-done`). Every task of a finished run has a `complete` or `blocked` line, and the commits each names exist.

When the hand-back has an open question, a blocked task or a stuck step (step 1), or is a finished run awaiting its round, send one `PushNotification` when the session has the tool, naming the run, tasks done of all, blocked and questions, for example `autopilot-run-needs: 9 of 13 done, 1 blocked, 2 questions`, before the dialogs; an interrupted run you resume gets none.

1. Interrupted: the report starts `Interrupted:`, the ledger's last `Run:` line is `Run: interrupted`, or a task has neither a `complete` nor a `blocked` line. When the step in progress is `run needs`, note `git rev-parse --show-toplevel` first, then meet them by `run-needs.md` from inside the run's worktree, as section 1 does; a stop there resumes nothing and, as there, leaves the worktree (`ExitWorktree` and `keep`) before you say why. Continue the same orchestrator with `SendMessage`, without asking the user: its agent ID is on the `Orchestrator:` line `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --run` prints, so this works after this session compacted too, and the orchestrator keeps its worktree, branch and context. Tell it to resume from its ledger as execute's section 1 says, checking first for uncommitted work or a task half done by a subagent that died (after `run needs`, name the commits you made meeting them: they are no task's work), with every command in the foreground, and relay word for word any subagent report that reached this session because the orchestrator was gone. Only when `SendMessage` can't reach it (the ID is unknown or refused), launch a new one as section 4 step 2 says, with the same check in its brief. When it hands back, run this section again: the questions come only once the run is done. After three resumes in a row that each hand back interrupted at the same step, stop resuming: that step is stuck, and step 3 shows it like a blocked task, with what interrupts it, for the user's answer to decide.
2. When the report says `Review: not recorded` (no note on the branch's tree), this checkout can't review that worktree: say so with the others, and that a session started in the worktree runs the principles-reviewer, which the merge guard asks for anyway.
3. Ask every open question in one round of `AskUserQuestion` dialogs, back to back, by the line's kind. First each `deviation`, one per dialog, its question showing the spec's text before and after so the user sees what the build changed. Then each `decision`, one per dialog, its provisional choice the first, recommended option and its alternatives the others. Then every `confirmation` together, as multi-select questions of up to four options each, up to four questions in one dialog: "Accepted as built unless you tick one to rework", each option a one-line summary with what it affects; an unticked one is `kept`, and a ticked one is asked again on its own as a `decision`. Every option's description says what it affects. The user's own limit on questions per dialog (CLAUDE.md, memory or this conversation) replaces these counts. For example, 15 open lines, 2 deviations, 1 decision and 12 confirmations, take four dialogs: three of one question, then one of three multi-select questions. With them, show each blocked task and why, and what the fix check left open, with its fix or the case for accepting it. An instruction about a blocked task is an answer too. A blocked line that `needs the user's session` (a settings, permissions or hooks edit an answer named) is asked as a `decision`: on a yes, make that edit yourself, in this session, from inside the run's worktree, entered as section 4 step 3 says, and commit it there. A blocked line, or a `Q<n>` decision, that follows its task's `denied` line is asked instead as a `decision` whose options are a narrow rule or the alternative; when the user picks the rule, it is added as `run-needs.md` adds one, before any rework (`git rev-parse --show-toplevel` noted first, then from inside the run's worktree, entered as section 4 step 3 says); then continue the same orchestrator, and when the same action is denied again, start a fresh one in the same worktree as section 4 step 2 says: a running agent may not see the new rule.
4. No open question and nothing blocked: finish as section 4 step 3 says, and go to the reply.

## 4. Rework

1. Write `Q<n>: answered — <answer> — kept | rework` in the run's ledger for each answer, `<answer>` the label and description of the option the user picked, word for word, or their own text: that line is their authority for exactly the edits it names, and the orchestrator acts on no wider one. `kept` when it confirms the provisional choice, `rework` when it doesn't. An answer that changes what the product does is a `rework` answer; the orchestrator records it with the `decision` skill on the run's branch, the answer being the user's yes, so the spec and the build stay on one branch.
2. Any `rework` line, or any answered `deviation`: continue the same orchestrator with `SendMessage`, so it works in its own worktree and ledger. It writes the approvals into the spec in one `docs` commit, which is all a kept deviation needs; for `rework` lines it also plans and builds the rework tasks and runs one review and one fix check. When it can't be reached (this session was closed since), launch a new one in the same worktree as section 2 says: the ledger is there. When it finishes, section 3 again.
3. The loop ends when no question is open and nothing is blocked, or the user says done. Then, from inside the run's worktree (`EnterWorktree` and its path, back with `ExitWorktree` and `keep`), remove each rule a `Run need: added` line names from its file with the Edit tool, unless the user's answer said to keep it (a rule without such a line is never touched), write the build log as `${CLAUDE_PLUGIN_ROOT}/skills/execute/SKILL.md` section 6 says, its `Q<n>:` lines with their `answered` lines, commit it, and delete the ledger's folder and the heartbeat: the build log and `git log` are the record now.

Autopilot never pushes, opens a pull request or merges: the push or pull request and the merge guard stay the user's, from the run's branch. Removing the worktree is theirs too.

**Reply:** at launch, the folder, the run's worktree and branch, the permission warning when it applies, and that the questions come when the run ends, with a notification when the session has `PushNotification`, with a push to their phone only when Remote Control is connected with push turned on in `/config`; at the end of a round, each task with its result, the report's ranked rulings with what each costs if wrong (at most ten; the build log keeps the rest), each answer and what it changed, the questions still open, the blocked tasks, what the fix check left open, each spec line still awaiting the user's yes (the report's `Awaiting yes:`), the worktree and branch the build is on, and what is still ahead before main.
