---
name: do
description: Do a task in a project alpha installed on the light track, straight into the work with no spec files, by a playbook that keeps the project's principles, docs and checks - investigation, feature (research the code, a short design in chat, tests first, code), bug fix, refactoring, perf, prototype, session pickup, pause. Use for /alpha:do [task], or when the user asks for rigorous work on a feature, bug, refactor, slowness or question in such a project; the full track with a spec and a plan is /alpha:brainstorm.
---

<!--
Adapted from the `poteto-mode` skill and its playbooks in pstack (https://github.com/cursor/plugins/tree/main/pstack).

MIT License

Copyright (c) 2026 Lauren Tan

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

# Do

Do one task in a project alpha installed, step by step, by the playbook that fits it. The playbooks say how to work; the project says what is right. Its principles, docs and checks win over anything written here.

This is the light track: no research, spec or plan file, straight into the work. The full track, research and a design spec and a plan the user approves, then the build, starts with `/alpha:brainstorm <task>` and goes on with `/alpha:plan` and `/alpha:execute`. The command the user types picks the track; when they ask `/alpha:do` for a brainstorm, a spec or a plan, point them to `/alpha:brainstorm <task>`.

Task: `$ARGUMENTS`

## 1. Check the project

`<root>` is the repository root (`git rev-parse --show-toplevel`).

- No `<root>/.claude/alpha/installed.json`: alpha isn't installed in this repo, or its install isn't finished, so there are no principles to follow. Point to `/alpha:install`, and stop.
- Run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root>`. When it prints `hooks-off`, tell the user which hooks it names after `switched off:`, say `/alpha:install` switches them back on, then go on.
- With `installed`, read before the first step:
  - project.json's `areas`: a product area marked `open` isn't settled yet, so its section is missing and the principles it gates are off; docs/alpha/specification.md lists them under "Not settled yet". Only `/alpha:update` settles one, when the user asks: a task that needs one names it to the user with its `/alpha:update <area>` request, and keeps its own choices in its own spec.
  - `docs/alpha/principles.toml`: the active principles and their parameters. Use the ids it gives (`fix-at-the-root`, `smallest-change`) when you name one. A playbook step that names a principle the project dropped, or one that isn't active for the component you change (its `active` and `components`), stays in the todo list as `skip: <id> off`; where the project changed a principle's parameters, they replace the playbook's wording.
  - The parts of `docs/alpha/specification.md` and `CONTRIBUTING.md` that bear on the task, including CONTRIBUTING's Overrides and Exceptions.
  - CLAUDE.md: each component's commands, the definition of done, the commit convention and how to talk to the user.
  - `docs/alpha/adoption.md`, when it exists: a task never leaves more findings in a file than its baseline allows; the plan's own steps shrink baselines, not unrelated tasks (`stay-in-scope`).

## 2. Pick the playbook

Match the task to one playbook and read its file in this skill's `playbooks/` folder in full.

| Playbook | File | For |
|---|---|---|
| Investigation | `investigation.md` | A read-only question: how does X work, why is Y built this way, are we sure, X or Y. |
| Feature | `feature.md` | New or changed behavior: research the code, a short design in chat, tests first, code. |
| Bug fix | `bug-fix.md` | A defect to reproduce, trace to its root cause and fix with a test that fails without the fix. |
| Refactoring | `refactoring.md` | A change to structure that keeps behavior: rename, extract, inline, merge, move. |
| Perf | `perf.md` | A measured slowness, or a push on one metric, against a baseline. |
| Prototype | `prototype.md` | A throwaway sketch to settle a design question by looking at it instead of asking. |
| Session pickup | `session-pickup.md` | Resuming work an earlier session left: a branch, a resume note, a full-track ledger or spec. |
| Pause | `pause.md` | Stopping work cleanly so a later session can resume it. |

- Open a todo list whose first items are the playbook's steps, copied in as written, before any task-specific items. A step you skip stays in the list as `skip: <reason>`.
- A bug found in a feature or refactoring, or asked for with one, is fixed on its own first, by the Bug fix playbook. A redesign found during a refactoring is a feature.
- No playbook fits: take the closest one, say which steps you changed and why.

## 3. Rules every playbook keeps

**First message.** Say in your own words the user's goal, the problem behind it and, when the task changes code, the smallest change you expect to meet it. Then go on; don't wait for a confirmation, except where a playbook asks for an approval. When the evidence rules out what the user asked for, show it and stop.

**Facts are yours, decisions are the user's.** Never ask what you can look up or run. A question whose answer you could observe (behavior, output, timing, layout) goes to the Prototype playbook, not to the user. On reversible work, make the reasonable choice, record it with the `decision` skill and say what you chose (`never-block-on-the-human`). Ask first only about product direction or what can't be undone: deleting data, rewriting main, deploys, messages to people. A change that contradicts what the docs say changes those docs first, as the `decision` skill says.

**Questions.** Ask one question at a time, as the `alpha:grilling` skill's "Rounds" says: a choice, a yes or no or the spec's approval in the `AskUserQuestion` dialog when that tool is in your tool list, a draft for the user to edit in plain text.

**Chat is private.** Never put the user's chat words, quoted or closely paraphrased, into anything committed or published (commit messages, trailers, PR titles and bodies, docs, specs, plans, build logs, code comments). State the decision neutrally instead, e.g. "The owner approved the six requirements on 2026-12-24." A build's ledger counts as published: the build log copies its lines.

**Evidence.** Every claim carries its evidence in the same sentence: you ran it (paste the command and its output), you read it (`file:line`), or it's a guess (say so). Prove a change on the real thing: run the CLI, the test, the app (the component's `run` command in CLAUDE.md), read the actual value. "It compiles" and a subagent's report prove nothing. Never hand the user a check you could run (`evidence-before-done`).

**Two failures, one premise.** When two fixes that share an assumption fail the same check, write the assumption down and test it directly before trying a third.

**Denials.** A call the permission check denies is final: never try it another way, with another tool, a script, an environment variable, another path, another agent, or a message asking someone else to. No ruling, ledger line or brief grants it; only the user does, in their session (the Recently blocked tab in `/permissions`, or a settings rule). A retry counts toward auto mode's pause after 3 denials in a row or 20 in total. Record what was denied and the reason given, then take a path that needs no permission and keeps every check, with a Ruling; with none, stop that work and ask the user in your own session, or report it to whoever dispatched you.

**Subagents.** Give bulk reading, searching and independent slices of work to subagents; keep their summaries, not their raw output. Each brief restates the user's goal, names the files and the result wanted, and says to follow CLAUDE.md, `docs/alpha/principles.toml`, `docs/alpha/specification.md` and `CONTRIBUTING.md`. A subagent runs on this chat's model unless the user names another. Two subagents never edit the same files at once. You own what they return: read their diff yourself and check its claims before building on it.

**Agent names.** Every agent you start is named for its job, so the user can tell agents apart in Claude Code's agent list: its alpha agent type as the Agent tool's `subagent_type`, and a `description` that says what it does. Reading, searching, research and lookups go to `alpha:researcher` (`Research: <question>`, `Map: <slice>`, `Lookup: <what>`); a slice of work that changes files to `alpha:implementer` (`Slice: <what it builds>`); the builder check to `alpha:spec-checker`, an adopted repo's audit to `alpha:auditor`, and a full-track build's roles as `execute`'s `subagents.md` names them; never `general-purpose`.

**Branch.** Before the first commit, follow CONTRIBUTING.md's Branching: with feature branches, work on a short-lived branch `<type>/<name>` (`git switch -c <type>/<name>`) or in a worktree; trunk-based, commit on the main branch. `<type>` is the work's conventional-commit type (`feat`, `fix`, `refactor`, `perf`, `docs`, `chore`); `<name>` says what the work is in two to four lowercase words joined by `-` (`feat/readable-names`), with no date, number, hash or tool-made id. On the full track `<name>` is the folder's name without its date, and the type follows the folder: `features` `feat`, `bug-fixes` `fix`, `refactorings` `refactor`, `perf` `perf`. When the task gives no clear name, or the name is taken by other work, ask the user, with the name you propose as the recommended option; never fall back to a hash or a number.

**Worktrees.** A feature, a refactoring across many files, or work you'll leave running can go in its own git worktree, so the user's checkout stays untouched. Already in a linked worktree (`git rev-parse --git-dir` differs from `--git-common-dir`, outside a submodule): stay there. Otherwise follow the user's stated preference (CLAUDE.md, memory, this conversation), or offer it once with your recommendation. Create it as `.claude/worktrees/<name>` on the work's branch (Branch, above): `git worktree add .claude/worktrees/<name> -b <type>/<name>` from the default branch, or without `-b` for a branch that exists, then move the session there with `EnterWorktree` and its path (generated projects ignore `.claude/worktrees/`; check with `git check-ignore`). Never let a tool name it: `EnterWorktree` given a name makes a `worktree-<name>` branch, and the Agent tool's `isolation: "worktree"` an `agent-<hash>` worktree. Then run each component's setup command and its tests, so a red baseline is known before you change anything. Subagents running side by side each get their own worktree, made the same way as `.claude/worktrees/<name>-<part>` on `<type>/<name>-<part>`, `<part>` what that subagent does: move the session there, launch the subagent, and go back (`ExitWorktree` with `keep`, or `EnterWorktree` with the path you came from); a subagent stays in the worktree it started in. The branch reaches main as CLAUDE.md says; leave removing the worktree to the user. A throwaway worktree for checking one commit is different, and lives in `<scratch>`: `<git dir>/alpha/tmp/` (`<git dir>` from `git rev-parse --absolute-git-dir`, the checkout's own git dir; make `<scratch>` with `mkdir -p` first), and in a full-track build `<git dir>/alpha/tmp/<slug>/`, the `Scratch:` line `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <root> --build` prints, so it stays out of `git status` and the test runners' globs. On the light track each check gets its own tree, in `mktemp -d "<scratch>/check-XXXXXX"`, removed with `git worktree remove --force` when the check ends, since it holds nothing to keep. In a full-track build each role checks commits in one check tree it reuses, `<scratch>/<role>`, the reviewer's `<scratch>/review`: after `git worktree prune` first, which forgets a tree whose folder is gone, made with `git worktree add --detach` when `git worktree list` doesn't name it (each agent is fresh, and `build clean --scratch` may have removed it), unless its folder still exists: report it instead of guessing, and never delete it; otherwise moved to each commit with `git checkout -- .` and `git clean -fdq`, which undo a mutation and remove untracked files but keep the ignored build output, then `git checkout --force --detach <sha>`; never a tree per check or per mutation, and left in place for the next agent of its role. Either tree has its own build output, `CARGO_TARGET_DIR=<tree>/target` for Rust and `UV_PROJECT_ENVIRONMENT=<tree>/.venv` for Python (TypeScript's `node_modules` already lives in the tree), and a build output is never shared by two trees, since Cargo would run the other tree's stale code. Every temporary file an agent makes (a coverage report, a copy for a mutation) goes under `<scratch>` too.

**Done.** A playbook that changes files finishes with the project's definition of done in CLAUDE.md:

1. The checks of every component you changed pass (the commands in CLAUDE.md, or `mise run check`), and the tests your change touches run green. A source change that needs no test gets a test waiver, its reason recorded with `python3 .claude/alpha/hooks/waiver.py "<why>" <path>…` (`tests-first-class`); the reviewer checks each reason.
2. The docs that move with the changed paths (the table in CONTRIBUTING.md) are updated in the same change; a mapped path that needs no doc change gets a doc waiver, `waiver.py --docs "<why>" <path>…`. A new dependency gets its reason in the dependency log, the file `dependency_log` in `docs/alpha/principles.toml` names (`dependency-reasons`).
3. Commit by following the commit skill (`.claude/skills/commit/SKILL.md`; it runs only when the user types it, so read the file), one logical change per commit, each passing the checks on its own.
4. Don't run the principles reviewer or review the whole branch yourself: the principles review runs when the work reaches main, as the merge gate asks, and its findings are fixed or accepted there. On the full track, `/alpha:execute` runs it at its plan's checkpoints and at the end.

**Reply.** Follow CLAUDE.md's communication rules and the playbook's reply line. Name each principle that changed a choice, and the choice. When the work is committed, say what is still ahead before it reaches main: the push or pull request, the full test suites (`python3 .claude/alpha/hooks/stop_checks.py tests`) and the principles review. End with what you skipped or couldn't check, and any risk the user must know.
