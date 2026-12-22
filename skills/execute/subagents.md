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

# Execute: an implementer builds

How a task is built when an implementer builds it, in Subagents and Autopilot.

**The controller.** You are the controller: one task at a time, never two at once. Give a fresh implementer the folder, the task's section from `plan.md` verbatim, the rulings that touch its Interfaces, BASE, and `do`'s section 3 brief; it works the task as `SKILL.md` section 3's steps 2 and 3 say, asks you instead of guessing (your answers are rulings), and reports its commits and test output in the form `${CLAUDE_PLUGIN_ROOT}/agents/implementer.md` gives, its failing runs included. The full slow and release suites run in the build's checkout, with its own build folder, by the implementer of the task that names them and by you in `SKILL.md` section 5, never in a reviewer's check tree. A subagent runs in the background and its report comes as a notification: wait for each report before you go on, since a notification saying the agent hasn't reported yet, is waiting on its own background work, or may be interim is no report. The SubagentStart hook gives every subagent of the run its run rules, under `alpha: run rules (<slug>):` (the Bash timeout 600000 for a long command, never `run_in_background` or `Monitor`, a command the harness moved to the background waited on through its notification and never started again, the scratch with a check tree per role, the reports folder, and that the settings are the user's), so a brief names only the work, its round and its inputs, and repeats those rules only when `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root>` prints `hooks-off`, or when `grep -q 'def run_rules' <root>/.claude/alpha/hooks/_common.py`, run once before the first dispatch, finds nothing: the hooks are the project's copies, and an older kit's give no run rules. Every brief still says that no step that needs a moved command's result starts before it ends, which the run rules don't say. Then give a fresh task reviewer the spec, the task's section, `git diff <BASE>..HEAD` and the implementer's report; it checks a commit alone in its check tree, `<scratch>/review`, as the full-track part of `do`'s **Worktrees.** says, and any other agent that checks a commit alone does the same in its own `<scratch>/<role>`. The reviewer runs the `review-change` skill on that diff and says whether the task meets the spec, nothing missing and nothing extra, and what it found. The rules of the review and its rounds:

- It checks the task's tests in its check tree as `${CLAUDE_PLUGIN_ROOT}/agents/task-reviewer.md` says: failing first on BASE, deep enough to catch a changed branch, and not weakened.
- Both briefs say that when `mise.toml` has a `coverage:diff` task, `mise run coverage:diff` is the diff-coverage check, never a coverage run of their own.
- Each brief names the work and its round: `Task <N>`, `Checkpoint after Task <N>` or `Final`, round 1 the first build or review and each fix round one more. Act only on the newest round's report of each agent, which starts with them, since an earlier round's can arrive late. Send the findings back to the same implementer, for at most five fix rounds; a task with findings still open after them stops as `SKILL.md` section 2 says. Run the task's tests yourself and read its diff before the ledger line of `SKILL.md` section 3's step 4: a subagent's report proves nothing.
- Each implementer and reviewer report takes the form its agent's file gives (`${CLAUDE_PLUGIN_ROOT}/agents/implementer.md`, `${CLAUDE_PLUGIN_ROOT}/agents/task-reviewer.md`): a short summary, its full detail in `.claude/alpha/notes/<slug>/reports/`, in the file its last line names; the principles reviewer's report is its review record, unchanged. Read that file only when the summary doesn't settle a step, and record the report's rulings word for word with `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" build record <root> <slug>`, each `product` or `principle` one followed by its `Q<n>` line, as `SKILL.md` section 2 says. A report that rules `build` on a departure from a principle, a stack rule or a rule a principle cites is recorded as it stands and gets a `principle` ruling of your own after it, with its `Q<n>` line.
- After a fix round, the task reviewer reviews again when the round changed non-test code or behavior; when it changed only docs, comments or tests that already passed, read its diff yourself and record a Ruling instead. Each item of the reviewer's `Not checked:` line goes into the next fix round as a question for the implementer. When the task passes with no fix round to follow, record each item of its `Not checked:` line as its own Ruling instead, so the build log keeps it, for example `Task 4 (page-fetch): Ruling (windows-fixture) [build low]: not checked: the fixture on Windows — the reviewer passed the task without it — a path bug ships unseen`.

**Disk floor.** Before each dispatch, read the `Disk:` line of `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --build`. When it says `under the 10 GiB floor`, run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" build clean <root> <slug> --scratch` only when its `Running:` line names no agent but `alpha:orchestrator`, since the clean removes a running agent's tree: a late report may still be on its way, so wait for each other agent's report first. Then read the line again. When it is still under, dispatch nothing: queued, stop as `autopilot.md` says; asked now, tell the user how much is free and that the build goes on once they free space. When an agent reports that its check tree's folder exists but `git worktree list` doesn't name it, run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" build clean <root> <slug> --scratch` under the same `Running:` rule before the next dispatch; when the folder is still there, dispatch nothing: queued, write `Build: interrupted — check tree <path>` and hand back a report starting `Interrupted: check tree <path>`; asked now, tell the user which folder to delete.

**Agent names.** Every agent you start is named for its role, so the user can tell them apart in Claude Code's agent list: its role as the Agent tool's `subagent_type`, and a `description` that says which task or review it is. An implementer is `alpha:implementer`, `Task <N> (<name>): <title>` as in the plan's heading (a checkpoint's fixes `Fix checkpoint after Task <N>`; a task's fix rounds go back to the same implementer with `SendMessage`); a task reviewer `alpha:task-reviewer`, `Review Task <N> (<name>)`; a principles reviewer as `reviews.md` names it. Any other subagent gets a description of its job too; never `general-purpose` for these roles.
