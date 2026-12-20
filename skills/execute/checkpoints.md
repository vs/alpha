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

# Execute: checkpoints

The execute skill's checkpoints, which section 3 of `SKILL.md` beside this file sends you to, in every mode. Everything in `SKILL.md` still holds unless this file says otherwise.

**Checkpoints.** In Native, Subagents and Autopilot alike, a principles review runs after each task a `- After Task <N>:` line under the plan's `## Checkpoints` names, once that task has its `complete` line and before the next task starts. A plan with no such line (no Checkpoints section, or a `None:` line) has none, and `## Rework <n>` tasks get none. A checkpoint on a task the plan doesn't have, or on the last task, is skipped with a Ruling: `SKILL.md` section 5 reviews the end. One after a blocked task still runs, on what was committed. No full suites run at a checkpoint: each task ran its tests, and `SKILL.md` section 5 runs the suites. Since each task's commit was checked when it was made (`SKILL.md`'s Native step 3), a checkpoint doesn't check earlier commits again in a separate tree. Every ledger line below, the `paused` line included, is written with `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" build record <root> <slug>` from a quoted heredoc, as `SKILL.md` section 1 says, and a checkpoint's Ruling is `Task <N>: Ruling [<scope> <class>]: …`, `<N>` the checkpoint's task, in the form and with the questions `SKILL.md` section 2 gives, never a `Checkpoint after Task <N>:` line, which `build record` doesn't check as a ruling and `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --build` never lists.

1. Check that everything is committed, run `python3 .claude/alpha/hooks/review.py parts`, and run a fresh principles-reviewer from a session started in the checkout that holds the branch, since the hook records only such a run: one principles-reviewer per part, in parallel, each prompt naming its part (`Review part 2 of 3.`); in Autopilot the orchestrator dispatches them. When they return, write `Checkpoint after Task <N>: review — <finding ids, or none> — recorded | not recorded`, recorded when `review.py parts` ends `all parts recorded`.
2. `not recorded`, whatever findings it names: run a fresh principles-reviewer again as step 1 says, one for each part still `waiting`, and go on from this step with its `review` line. After three reruns that don't record (four `not recorded` lines at this checkpoint), write a Ruling, or a `Q<n>` line in Autopilot, saying that no note moved the review's start, so the next recorded review covers its range, then go to step 5. Recorded with no findings: go to step 5; that review is never rerun.
3. Findings: fix them as `SKILL.md` section 5 step 3 says, each fix's test written to fail first. Native fixes them itself; Subagents and Autopilot give them to a fresh implementer. With each fix's commit, write `Checkpoint after Task <N>: fixed <id> — <test>` in place of `SKILL.md` section 5's `Final:` line.
4. Run a fresh principles-reviewer as the follow-up review, one per part as step 1 says, only when there were findings; never start a third review at that checkpoint, not counting unrecorded ones. What it leaves open is a Ruling, or a `Q<n>` line in Autopilot. When it doesn't record, run it again with a fresh reviewer, up to three reruns; after that, the `complete` line's `open:` names its findings, each a Ruling, or a `Q<n>` line in Autopilot.
5. Write `Checkpoint review after Task <N>: complete — findings: <ids or none> — fix commits: <shas or none> — open: <id → Ruling or Q<n>, or none>`, then start the next task.

A review the user asks for during the build is a checkpoint after the task in progress: it starts once that task's `complete` line is written and keeps the same ledger lines, so a resume skips it and `SKILL.md` section 5 starts after it. When a task truly must stop midway, save its work as a commit on a side branch, never as a patch in `/tmp`, a stash or anything else outside the branch's history: `git switch -c <branch>-wip`, commit everything as `chore: Save Task <N> work in progress`, `git switch <branch>`, and write `Task <N>: paused — <branch>-wip`. To resume it, `git cherry-pick --no-commit <branch>-wip`, delete that branch, and go on with the task. For example, the user asks for a review while Task 13's implementer works: Task 13 finishes and commits, the review runs as `Checkpoint after Task 13`, and its findings are fixed before Task 14 starts.
