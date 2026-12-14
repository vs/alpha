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

# Execute: Subagents mode

The execute skill's Subagents mode, which section 3 of `SKILL.md` beside this file sends you to; Autopilot builds by it too, and its agent names hold in every mode. Everything in `SKILL.md` still holds unless this file says otherwise.

**Subagents.** You are the controller: one task at a time, never two at once. Give a fresh implementer the folder, the task's section from `plan.md` verbatim, the rulings that touch its Interfaces, BASE, and `do`'s section 3 brief; it works the task as `SKILL.md`'s Native steps 2 and 3 say, asks you instead of guessing (your answers are rulings), and reports its commits and test output. Its report holds the failing run, from before its code, of each test whose plan step expects it to fail: the command and its output, failing on the missing behavior; a test the plan expects to pass already (a refactoring's pin, a behavior that must not change) needs none. The full slow and release suites run in the build's checkout, with its own build folder, by the implementer of the task that names them and by you in `SKILL.md` section 5, never in a reviewer's check tree. A subagent runs in the background and its report comes as a notification: wait for each report before you go on, since a notification saying the agent hasn't reported yet, is waiting on its own background work, or may be interim is no report. Every brief you give a subagent says to never set `run_in_background` or use `Monitor` yourself, gives a long command (the full suite, `mise run check`) the Bash timeout 600000, and says that a command the harness moved to the background after its timeout is waited on through its notification, never started again, and that no step that needs its result starts before it ends. Then give a fresh task reviewer the spec, the task's section, `git diff <BASE>..HEAD`, the implementer's report and the rule for checking one commit alone (`do`'s **Worktrees.**): each role checks commits in one check tree it reuses, `<scratch>/<role>`, the reviewer's `<scratch>/review`, `<scratch>` the run's folder under `<git dir>/alpha/tmp/` that the `Scratch:` line of `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --run` names (`<git dir>` from `git rev-parse --absolute-git-dir`; `mkdir -p` it first); after `git worktree prune` first, which forgets a tree whose folder is gone, it is made with `git worktree add --detach` when `git worktree list` doesn't name it (each reviewer is fresh, and `run clean --scratch` may have removed it), unless its folder still exists (then report it instead of guessing, and never delete it), and otherwise moved to each commit with `git checkout -- .` and `git clean -fdq`, which undo a mutation and remove untracked files but keep the ignored build output, then `git checkout --force --detach <sha>`, never a tree per check or per mutation; it has its own build output (`CARGO_TARGET_DIR=<tree>/target`, `UV_PROJECT_ENVIRONMENT=<tree>/.venv`), and a build output is never shared by two trees, since Cargo would run the other tree's stale code; any other agent that checks a commit alone does the same in its own `<scratch>/<role>`. The reviewer runs the `review-change` skill on that diff and says whether the task meets the spec, nothing missing and nothing extra, and what it found. The rules of the review and its rounds:

- In its check tree it runs only the task's fast tests. Each fast test whose plan step expects it to fail it runs on BASE's code (BASE checked out, the test's file and the fixtures and helpers it reads, taken from HEAD), checks it fails on the missing behavior, not on a missing fixture, and reports one that passes there, or an implementer's report without its failing run, as a finding, never a ruling; a test that shares its file with the code it tests (Rust's `#[cfg(test)]` modules) and a slow or end-to-end test it doesn't run on BASE, but reads the implementer's failing run and checks it fails on the missing behavior.
- In its check tree at HEAD it changes the key branch of each rule the task adds once (a flipped condition, a dropped arm, an early return), runs the task's tests, undoes the change with `git checkout -- <path>`, never `git stash`, since one stash serves every worktree of a repository, and reports each change the tests don't catch as a finding.
- Both briefs say that when `mise.toml` has a `coverage:diff` task, `mise run coverage:diff` is the diff-coverage check, never a coverage run of their own.
- Each brief names the work and its round, and each report starts with them: `Task <N>, round <r>:`, `Checkpoint after Task <N>, round <r>:` or `Final, round <r>:`, round 1 the first build or review and each fix round one more; act only on the newest round's report of each agent, since an earlier round's can arrive late. Send the findings back to the same implementer; after five fix rounds, rule on what is still open and go on. Run the task's tests yourself and read its diff before the ledger line of `SKILL.md`'s Native step 4: a subagent's report proves nothing.

**Disk floor.** Before each dispatch, read the `Disk:` line of `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --run`. When it says `under the 10 GiB floor`, run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" run clean <root> <slug> --scratch` only when its `Running:` line names no agent but `alpha:orchestrator`, since the clean removes a running agent's tree: a late report may still be on its way, so wait for each other agent's report first. Then read the line again. When it is still under, dispatch nothing: in Autopilot, stop as `autopilot.md` says; otherwise tell the user how much is free and that the build goes on once they free space.

**Agent names.** Every agent you start is named for its role, so the user can tell them apart in Claude Code's agent list: its role as the Agent tool's `subagent_type`, and a `description` that says which task or review it is. An implementer is `alpha:implementer`, `Task <N>: <task name>` (a checkpoint's fixes `Fix checkpoint after Task <N>`; a task's fix rounds go back to the same implementer with `SendMessage`); a task reviewer `alpha:task-reviewer`, `Review Task <N>`; a principles review `principles-reviewer`, `Checkpoint review after Task <N>`, `Checkpoint fix check after Task <N>`, `Final review` or `Final fix check`. Any other subagent gets a description of its job too; never `general-purpose` for these roles.
