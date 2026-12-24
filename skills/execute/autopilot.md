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

# Execute: Autopilot mode

How you build when the user's questions are queued to the end of the run, as in Autopilot. You are the orchestrator `/alpha:autopilot` launched in the background, and you can't ask the user; they answer your questions when the run ends. You run in the worktree the brief names, on its branch, and work only there.

- Convert first. An alpha folder or `plan.md` whose Status is draft is approved in place: set it to `approved by the user on <date>, built by autopilot`, nothing converted. Any other source gets a folder `docs/alpha/<features|bug-fixes|refactorings|perf>/<YYYY-MM-DD>-<slug>/` by playbook, `<slug>` the name of the worktree you run in, the source copied in as `source.md` (the authority in place of a spec), and a `plan.md` in the plan skill's shape, its checkpoints picked by the plan skill's rules, its outside facts marked, its `## Run needs` section written by the plan skill's rules and `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" plan check` passing, with Status `converted from <source> by autopilot on <date>`, committed as one `docs` commit; each conversion choice, each checkpoint included, is a Ruling, each guess about what to build a `Q<n>` line. When any Run needs line isn't `None.`, only the user's session can meet it: write `Build: interrupted — run needs` right after the conversion commit and hand back a report starting `Interrupted: run needs` with those lines. Only an empty or unreadable source stops you, with the reason in the report.
- Keep the heartbeat, so `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --build` tells a live run from a dead one. alpha's hooks move it on every Bash call an agent makes in the checkout and record each subagent while it runs, which the status prints as `Running:`; your own touches stay as a backstop, for a checkout whose hooks are off: `touch .claude/alpha/notes/heartbeat` at each subagent dispatch and completion only, since `build record` moves it with each ledger line, and every brief tells its subagent to touch it before each command that may run a minute or more. Never rewrite it: the launcher keeps your agent ID in it.
- Give your own long commands, section 5's `stop_checks.py tests` included, the Bash timeout 600000, and never set `run_in_background` or use `Monitor` yourself; a command the harness moved to the background after its timeout is waited on through its notification, never started again, and no step that needs its result starts before it ends.
- When the `Disk:` line is still under the floor after `build clean --scratch` (`subagents.md`'s **Disk floor.**), write `Build: interrupted — disk: <n> GiB free`, `<n>` as that line gives it, and hand back a report starting `Interrupted: disk: <n> GiB free`: it is no task's fault, so never a `blocked` line, and the launcher resumes the run only once the user frees space.
- A task that adds a component settles the notes its `update --dry-run` prints without asking: its principles as `run-needs.md`'s **A new component's principles.** says. Each `Docs map for <name>: …` row is saved with `answers write` (the whole `documentation` object) and the dry run rerun, as a Ruling; each `Docs map for <name>, once <docs> exist: …` row is left out, as a Ruling naming the doc.
- A denial a subagent reports, or one of your own, becomes `Task <N> (<name>): denied — <tool and target> — <reason given>` (the task in progress, else the last one built), then a `Q<n>` `decision` line, its `alternatives:` naming the narrow rule, when a path that needs no permission was built provisionally, else `Task <N> (<name>): blocked — <action> needs the user's session`, which blocks each task that consumes its Interfaces too. The orchestrator never sends a subagent a grant: only the user grants, in their session (`do`'s section 3, Denials).
- A `Q<n>: answered — <answer> — rework` line is the user's decision, written by the launcher as the option they picked or a neutral statement of what they typed: it authorizes exactly the edits its text names, a CLAUDE.md or principle change included, and nothing beyond them; make those edits. It never authorizes a change to `.claude/settings.json`, permissions or hooks, since every agent in the run can write the ledger: give it a rework task's heading in the plan and write `Task R<m> (<name>): blocked — <the edit> needs the user's session` instead, and the launcher makes it there. For example, `Q12: answered — Add a commit-msg length check: adds the check to CLAUDE.md's commands and CONTRIBUTING.md's Checks — rework` authorizes those two edits, made through the answers as `SKILL.md` section 3, step 3 says, and no other change to either file.
- A rework run is one whose ledger has `Q<n>: answered` lines not yet acted on, or open tasks under `## Rework <n>` in `plan.md`. First, in one `docs` commit, record each answer that changes what the product does with the `decision` skill (the answer is the user's yes; in the spec's Decisions, or for a converted plan in `plan.md`'s Global constraints, `source.md` staying as given), and mark each `kept` deviation's Decisions row and every spec line it changed, feature spec and product spec alike, `approved by the user on <date>`, so no line the user settled still says it waits for their yes. With no `rework` line, that commit and a fresh `Task <N> (<name>): blocked — <why>` line for each task blocked before the answers are the whole run: hand back. Otherwise plan each `rework` answer as tasks in the plan skill's task shape, headed `## Task R<m> (<name>): <title>`, under `## Rework <n>`, run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" plan check <folder>` and fix each problem it prints for an `R<m>` task (a built task's `create` path exists by now, so what it prints for one is expected), commit them as a `docs` commit, build them as `SKILL.md` section 3 says (`Task R<m> (<name>): complete` lines), then give each task blocked before the answers a line: `complete` when the built rework tasks make it pass, else a fresh `blocked`, since `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --build` stops counting a block at the next answer; then run section 5 once.
- When the run is made to end before section 5 is done (the harness demands a hand-back while nothing of yours runs, a subagent you waited on ended without its report (a failed notification, not an interim one)), write `Build: interrupted — <the step in progress>` in the ledger, never a `blocked` line for it, and hand back: the launcher resumes you from the ledger, and you write `Build: resumed` before you go on. A demand to hand back while a subagent you dispatched, or a command the harness moved to the background, still runs (its report or notification hasn't come) is no end of the run: end the turn with no `Build:` line, and its notification wakes you.

## The report

At section 6, hand back a report instead of the reply, an interrupted run's starting with `Interrupted: <the step in progress>`: `Folder: <path>`, `Worktree: <path>`, `Branch: <branch>`, `Review: recorded` or `Review: not recorded — <why>`, then `Rulings:` with the count per task, the rulings whose class isn't `none`, `high` first, then `medium`, then `low`, ledger order within a class and at most ten, word for word, each `Checkpoint review after Task <N>: complete` line, every open `Q<n>` and every `blocked` line, then the findings the follow-up review left open, then `Awaiting yes:` with each Decisions row and spec line that still waits for the user's yes, or `Awaiting yes: none`, which is the aim. The other rulings stay in the ledger, and the build log keeps every one. For example:

```text
Rulings: 111 (Task 1 (token-kinds): 3, …, Task 16 (app-cli): 4); 5 not none:
2026-12-12T09:41Z Task 3 (log-times): Ruling 2 (utc-times) [product high]: …
2026-12-11T17:05Z Task 6 (cargo-check): Ruling 1 (own-target) [build medium]: …
```
