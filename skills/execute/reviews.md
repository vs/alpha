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

# Execute: reviews

The principles reviews of a build, in every mode: a checkpoint after each task a `- After Task <N>:` line under the plan's `## Checkpoints` names, and the final review of `SKILL.md` section 5. Both run the steps below. Every ledger line here, the `paused` line included, is written with `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" build record <root> <slug>` from a quoted heredoc, as `SKILL.md` section 1 says.

**Checkpoints.** A checkpoint runs once its task has its `complete` line and before the next task starts. A plan with no such line (no Checkpoints section, or a `None:` line) has none, and `## Rework <n>` tasks get none. A checkpoint on a task the plan doesn't have, or on the last task, is skipped with a Ruling on the plan's last task: the final review covers the end. One after a blocked task still runs, on what was committed. No full suites run at a checkpoint: each task ran its tests, and `SKILL.md` section 5 runs the suites. Since each task's commit was checked when it was made (`SKILL.md` section 3, step 3), a checkpoint doesn't check earlier commits again in a separate tree. A checkpoint's Ruling is `Task <N> (<name>): Ruling (<name>) [<scope> <class>]: …`, `<N>` the checkpoint's task, in the form and with the questions `SKILL.md` section 2 gives, never a `Checkpoint after Task <N>:` line, which `build record` doesn't check as a ruling and `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --build` never lists.

**Agent names.** Each principles reviewer is a `principles-reviewer`, its description `Checkpoint review after Task <N>`, `Checkpoint follow-up review after Task <N>`, `Final review` or `Final follow-up review`, with `, part <k> of <n>` added for each part of a review in parts.

1. Check that everything is committed and run `python3 .claude/alpha/hooks/review.py parts`. Start one principles-reviewer per part, in parallel, each prompt naming its part (`Review part 2 of 3.`), each a fresh one from a session started in the checkout that holds the branch, since the hook records only such a run; queued, the orchestrator starts them. When they return, run `review.py parts` again: the review is recorded when it ends `all parts recorded`. A checkpoint writes `Checkpoint after Task <N>: review — <findings, or none> — recorded | not recorded`. A finding is always written `F-<id> (<name>)`, as `review.py` prints it: in a ledger line, a trailer, a brief and the reply.
2. Not recorded, whatever findings it names: as step 1 says, run a fresh one again for each part still `waiting`, at most three times, a checkpoint writing a `review` line after each. Still not recorded after the third (at a checkpoint, four `not recorded` lines): a checkpoint writes a Ruling, queued a `Q<n>` line, saying that no note moved the review's start, so the next recorded review covers its range, and goes to step 5; the final review skips steps 3 and 4 and reports `Review: not recorded` with why (the reviewer's reply had no json block or named another tree or part, or the session runs outside that checkout). Recorded with no findings: go to step 5; that review is never rerun.
3. Findings: fix them in one pass. Re-grade each by what a user gets if it ships, not by its label. Each fix gets a test written to fail first, then the fix, then the component's checks, then a commit with the docs it moves, and with that commit `Checkpoint after Task <N>: fixed F-<id> (<name>) — <test>` or `Final: fixed F-<id> (<name>) — <test>`. When you build, you fix them; when an implementer builds, a fresh implementer does. A finding that stands gets a commit trailer `Accepts: F-<id> (<name>) <reason>` and a ruling; only the user accepts one on a risk path, by replying `accept F-<id> (<name>)`.
4. Only when there were findings, run a fresh principles-reviewer as the follow-up review, one per part as step 1 says, rerun as step 2 says with no `review` line: it judges those findings and the files changed since. Still not recorded, a checkpoint's `complete` line names its findings under `open:`, each a Ruling, queued a `Q<n>` line, and the final review reports `Review: not recorded` with why, the findings it was to judge left open. What it leaves open is, at a checkpoint, a Ruling, queued a `Q<n>` line; after the final review it goes to the user in the reply with its fix or the case for accepting it, and queued, one on a risk path is a `Q<n>` line. Never start a third review, a rerun of one that didn't record aside.
5. A checkpoint writes `Checkpoint review after Task <N>: complete — findings: <findings, or none> — fix commits: <shas or none> — open: <finding → Ruling or Q<n>, or none>`, then the next task starts; the final review goes on to `SKILL.md` section 6.

A review the user asks for during the build is a checkpoint after the task in progress: it starts once that task's `complete` line is written and keeps the same ledger lines, so a resume skips it and `SKILL.md` section 5 starts after it. When a task truly must stop midway, save its work as a commit on a side branch, never as a patch in `/tmp`, a stash or anything else outside the branch's history: `git switch -c <branch>-wip`, commit everything as `chore: Save Task <N> work in progress`, `git switch <branch>`, and write `Task <N> (<name>): paused — <branch>-wip`. To resume it, `git cherry-pick --no-commit <branch>-wip`, delete that branch, and go on with the task. For example, the user asks for a review while Task 13's implementer works: Task 13 finishes and commits, the review runs as `Checkpoint after Task 13`, and its findings are fixed before Task 14 starts.
