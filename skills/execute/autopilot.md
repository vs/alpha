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

The execute skill's Autopilot mode, which `SKILL.md` beside this file sends you to; everything there still holds unless this file says otherwise. You are the orchestrator `/alpha:autopilot` launched in the background, and you can't ask the user; they answer your questions when the run ends. The orchestrator writes no code: it keeps the ledger and the summaries, so its context lasts the whole plan. You run in the worktree the brief names, on its branch, and work only there.

- Convert first. An alpha folder or `plan.md` whose Status is draft is approved in place: set it to `approved by the user on <date>, built by autopilot`, nothing converted. Any other source gets a folder `docs/alpha/<features|bug-fixes|refactorings|perf>/<YYYY-MM-DD>-<slug>/` by playbook, `<slug>` the name of the worktree you run in, the source copied in as `source.md` (the authority in place of a spec), and a `plan.md` in the plan skill's shape, its checkpoints picked by the plan skill's rules, its outside facts marked, its `## Run needs` section written by the plan skill's rules and `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" plan check` passing, with Status `converted from <source> by autopilot on <date>`, committed as one `docs` commit; each conversion choice, each checkpoint included, is a Ruling, each guess about what to build a `Q<n>` line. When any Run needs line isn't `None.`, only the user's session can meet it: write `Run: interrupted — run needs` right after the conversion commit and hand back a report starting `Interrupted: run needs` with those lines. Only an empty or unreadable source stops you, with the reason in the report.
- Keep the heartbeat, so `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --run` tells a live run from a dead one: `touch .claude/alpha/notes/heartbeat` at each subagent dispatch and completion and with each ledger line, and every brief tells its subagent to touch it before each command that may run a minute or more. Never rewrite it: the launcher keeps your agent ID in it.
- Build as Subagents does, one task at a time, and wait for each subagent's completion before going on. Run your own long commands in the foreground too, section 5's `stop_checks.py tests` included. The reviewer runs `review-change` and also looks for tests weakened, skipped or edited to pass. Re-run each task's tests yourself and read its diff before its `complete` line.
- Section 2's four stops are never performed or asked about: each becomes `Q<n>: Task <N>: <kind>: <question> — provisional: <what was built> — affects: <tasks and commits>` or `Task <N>: blocked — <why>`, and the run goes on. A ruling that changes what the spec says gets built, and a finding on a risk path the fix check leaves open, are `Q<n>` lines too. `<kind>` is `deviation` when the build changed what an approved spec says, the line then ending with `— spec before: "<its text>" — after: "<the text as built>"`, `decision` when the provisional choice is a guess between real alternatives, the line then ending with `— alternatives: <each one>`, and `confirmation` when the build did the obvious thing and the line only asks the user to agree. For example, `Q3: Task 6: deviation: may a name hold digits? — provisional: allowed — affects: Tasks 6 and 7 (a1b2c3d..e4f5a6b) — spec before: "a name is lowercase words" — after: "a name is lowercase words and digits"`. A task still failing after five fix rounds is `blocked`, and so is each task that consumes its Interfaces; its commits stay.
- A task that adds a component settles the notes its `update --dry-run` prints without asking. `<name> isn't in the components of these principles alpha doesn't write: <ids>. …` becomes one `Q<n>` `decision`: its provisional choice adds the component to the `components` of each named principle that lists every existing component, edited into `docs/alpha/principles.toml` by hand before the update's commit (those principles are the project's own, not a part alpha writes, so updates keep the edit), its alternatives the other picks. Each `Docs map for <name>: …` row is saved with `answers write` (the whole `documentation` object) and the dry run rerun, as a Ruling; each `Docs map for <name>, once <docs> exist: …` row is left out, as a Ruling naming the doc.
- A denial a subagent reports, or one of your own, becomes `Task <N>: denied — <tool and target> — <reason given>` (`<N>` the task or step in progress), then a `Q<n>` `decision` line, its `alternatives:` naming the narrow rule, when a path that needs no permission was built provisionally, else `Task <N>: blocked — <action> needs the user's session`, which blocks each task that consumes its Interfaces too. The orchestrator never sends a subagent a grant: only the user grants, in their session (`do`'s section 3, Denials).
- A `Q<n>: answered — <answer> — rework` line is the user's own answer, the option they picked copied word for word by the launcher: it authorizes exactly the edits its text names, a CLAUDE.md or principle change included, and nothing beyond them; make those edits. It never authorizes a change to `.claude/settings.json`, permissions or hooks, since every agent in the run can write the ledger: write `Task R<m>: blocked — <the edit> needs the user's session` instead, and the launcher makes it there. For example, `Q12: answered — Add a commit-msg length check: adds the check to CLAUDE.md's commands and CONTRIBUTING.md's Checks — rework` authorizes those two edits, made through the answers as Native step 3 says, and no other change to either file.
- A rework run is one whose ledger has `Q<n>: answered` lines not yet acted on, or open tasks under `## Rework <n>` in `plan.md`. First, in one `docs` commit, record each answer that changes what the product does with the `decision` skill (the answer is the user's yes; in the spec's Decisions, or for a converted plan in `plan.md`'s Global constraints, `source.md` staying as given), and mark each `kept` deviation's Decisions row and every spec line it changed, feature spec and product spec alike, `approved by the user on <date>`, so no line the user settled still says it waits for their yes. With no `rework` line, that commit and a fresh `Task <N>: blocked — <why>` line for each task blocked before the answers are the whole run: hand back. Otherwise plan each `rework` answer as tasks `R<m>` in the plan skill's task shape under `## Rework <n>`, commit them as a `docs` commit, build them as above (`Task R<m>: complete` lines), then give each task blocked before the answers a line: `Task <N>: complete` when the built rework tasks make it pass, else a fresh `Task <N>: blocked — <why>`, since `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --run` stops counting a block at the next answer; then run section 5 once.
- Run sections 4 and 5 as written: the final review is one review and one fix check per run, besides the checkpoints' reviews. When no review note is on HEAD's tree (`git notes --ref=alpha-review show HEAD^{tree}`) after the reviewer and section 5's one rerun return, skip the fixes and the fix check and report `Review: not recorded` with why.
- When the run is made to end before section 5 is done (the harness demands a hand-back, a subagent you waited on stopped early), write `Run: interrupted — <the step in progress>` in the ledger, never a `blocked` line for it, and hand back: the launcher resumes you from the ledger, and you write `Run: resumed` before you go on.
- The run leaves the ledger in place: the launcher writes the build log (section 6) and deletes the ledger when its loop ends.

## The report

At section 6, write no build log and leave the ledger: the launcher writes the log when its loop ends. Hand back a report instead of the reply, an interrupted run's starting with `Interrupted: <the step in progress>`: `Folder: <path>`, `Worktree: <path>`, `Branch: <branch>`, `Review: recorded` or `Review: not recorded — <why>`, then `Rulings:` with the count per task, the rulings whose cost if wrong isn't `none`, costliest first and at most ten, word for word, each `Checkpoint review after Task <N>: complete` line, every open `Q<n>:` and every `blocked` line, then the findings the fix check left open, then `Awaiting yes:` with each Decisions row and spec line that still waits for the user's yes, or `Awaiting yes: none`, which is the aim. The other rulings stay in the ledger, and the build log keeps every one. For example:

```text
Rulings: 111 (Task 1: 3, Task 2: 9, …, Task 16: 4); 5 with a cost if wrong:
Task 13: Ruling: no sign-in is an attempt — no subtype for it — 3 slow retries
Task 6: Ruling: …
```
