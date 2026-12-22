---
name: update
description: Keep a project alpha installed current - with no request, bring alpha's files to the answers and to a newer alpha kit; with one, add, remove, rename or move a component, change an install area's answer, or settle a product area (requirements, architecture, errors, design language, UI, accessibility, observability, data, performance, auth) - re-asking only what the request affects, merging without overwriting the user's edits, resolving each conflict by hand, and committing. Use when the user asks to update alpha, change a project alpha installed, or settle a product area. Run as /alpha:update [request].
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/bin/alpha" *)
---

# Update

Keep a project alpha installed current. With no request, bring alpha's files to the answers and to this kit. With one, first change what it names: a component, an install area's answer, or a product area to settle. alpha then merges its changes against the render it last committed; where they overlap a user's edit, it leaves a proposal, and this skill merges that by hand. It never writes app code.

Request: `$ARGUMENTS`

Save answers only with `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" answers write <target> --json '<object>'`: one line, the JSON typed straight into the command, never a heredoc or a python3 script (Claude Code would ask on every save). Each top-level key sent replaces that key in project.json, except that `adoption`'s `survey` and `steps` each replace theirs in adoption.json.

Ask one question at a time, as the `alpha:grilling` skill's "Rounds" says: a choice, a yes or no or a confirmation in the `AskUserQuestion` dialog when that tool is in your tool list, a draft for the user to edit in plain text.

## 1. Target and checks

`<target>` is the current working directory; a folder path in `$ARGUMENTS` (absolute, `~/…` or `./…`) is the target, not the request, and an area or a component name is never the target, even where a folder has that name. Run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <target>`:

- `installed` or `hooks-off`: go on.
- Any other state: alpha isn't installed there, or its install isn't finished. Point to `/alpha:install`, and stop.

Then run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update-branch <target>` before any dry run or `answers write`. It says where the update commits:

- It exits 1: show its message to the user, and stop.
- `here`: stay on the current branch; the update commits there, and nothing about chore/update-alpha below applies.
- `new <main>` or `renew <main>`: the project has feature branches, so the update builds on chore/update-alpha from `<main>`. Note the branch it started on (`git branch --show-current`). For `renew`, first run `git branch -D chore/update-alpha` (`update-branch` found it merged). Then run `git switch -c chore/update-alpha <main>`.

The way back, on chore/update-alpha: every exit before step 6's apply (nothing to change, a refusal you stop on, the user declining the update at step 5) runs `git switch <the branch it started on>`, then `git branch -D chore/update-alpha` only when `git rev-list <main>..chore/update-alpha` prints nothing; else name the branch and the commits it keeps. When that switch fails, show git's message and stay. An exit after the apply (such as a bootstrap the user stops at step 7) stays on chore/update-alpha: say the update waits there for its commit.

With a request, run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update <target> --dry-run` before changing any answer, and read it as "Reading a dry run" says. When it lists changes, an earlier change was never applied or this kit is newer: tell the user they are applied together with the request, and step 5 shows them all. If the user doesn't want an earlier answer change, save the earlier answers back as step 5 says for a no, then go on.

## Reading a dry run

Each `update <target> --dry-run` in this skill lists the changes, prints that there is nothing to change, or refuses. Read the first line it prints:

- It refuses because an update is waiting for its commit: that update is applied already. Merge its proposals as step 6 says, commit as step 8 says, then go on where you were. Its files committed by hand still need step 8's commit, which records the render the next update merges against.
- "… not proven since it last changed …": the recipe changed, or a check it takes from the kit's recipe did, or this clone has no proof yet. Run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" recipe try <target> <recipe>`; when it fails, fix the recipe as `alpha:stack-recipe` says and try again. When it lists findings `(to baseline)` for a check with no baseline, add its id, `<step>:<component>`, to `adoption.baselines` (send `adoption` whole with `answers write`), and run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" baseline capture <target> --check <id>` after step 6, before step 8's commit. Then rerun.
- "Revisit the `requirements` area: … has no name …": the requirements were saved by an older alpha, which gave them none. Draft a name for every one of them as the area's guide says, get the user's yes, save the whole `requirements` object with one `answers write` call, nothing else in it changed, then rerun. A test the project has for one goes in its `test` the same way; without it the table shows `planned`.
- "Revisit the `<area>` area: …" otherwise: read that area's guide for this change, then rerun. If the same message comes back twice, show it to the user and ask what to change instead of revisiting the area again.
- "Fix .claude/alpha/project.json: …" or "Fix .claude/alpha/adoption.json: …": fix it with one one-line `answers write` call (ask the user when the fix needs a decision; an area left `in_progress` is finished from its guide first), then rerun.
- Any other refusal (such as files to commit first): show it to the user and do what it says, then rerun.

## 2. Route the request

| Request | Job |
|---|---|
| Empty | Sync: go to step 5. |
| A product area: requirements (target users, requirements with acceptance checks, domain jargon), architecture (with the glossary), errors, design language, UI, accessibility, observability, data, performance, auth; e.g. "let's specify performance" | Settle it: step 3. |
| A component or an install answer: add, remove, rename or move a component, or an answer of identity, components, testing, documentation, build, security, dependencies, releases, git or agent workflow; e.g. "add a worker component", "set mentalc's run command to `cargo run -p mentalc -- build`", "test exhaustively" | Change it: step 4. |
| Several of these | Each job in turn, in the order given; then steps 5 to 9 once. |
| Unclear | Ask one question: which area it belongs to, recommending one. Then route the answer. |

## 3. Settle a product area

For each area the request names, in the order given (an area that is `done` is revisited: its answers are the recommendations):

1. Read its guide, `${CLAUDE_PLUGIN_ROOT}/skills/install/areas/<area>.md`, with the Read tool.
2. Research first: what the project's code and docs already imply for it (a doc the project has for the area, the stack's usual choice, an approved spec under `docs/alpha/features/`, `bug-fixes/`, `refactorings/` or `perf/`), and the kit default from `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" defaults show --json`. Answers a feature spec already records are the user's: save them without asking again.
3. Lay out two or three options for its main decision, each in a line with its trade-off, recommending one.
4. Settle the guide's questions with `alpha:grilling`, save with `answers write`, mark the area `done`, and run the guide's check until it prints `ok`.

## 4. Change a component or an install answer

Pick the install area: `components` to add, remove, rename or move a component; else the area that owns the answer. Read its guide, `${CLAUDE_PLUGIN_ROOT}/skills/install/areas/<area>.md`, with the Read tool, and follow it with `<target>` as its target. These rules win over the guide's own:

- Use the current answers as the recommendations and ask only what the change affects. Keep every other answer as it is.
- Keep every existing entry of `overrides` unchanged. `answers write` replaces each top-level key, so send the whole `overrides` array: every existing entry verbatim, plus any new one. An override for a removed or renamed component stops applying; if it should carry over, add a new override for the new name, with its reason.
- Moving a component's folder (e.g. a root CLI moving to `cli/` so a second component can be added) means moving app code, which alpha doesn't do. The user moves it with `git mv` and commits (you can do that as ordinary work), then continues.

Then run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update <target> --dry-run` until it lists the changes with no problem, handling each refusal as "Reading a dry run" says. After a component change, also offer the git area, so the commit scopes cover the component.

For a new component, act on the notes that dry run prints:

- `<name> isn't in the components of these principles alpha doesn't write: <ids>. …`: these are the project's own principles. Read each in `docs/alpha/principles.toml` and ask which apply to the component in one multi-select question, recommending those its code will fall under; step 6 adds it to the ones picked.
- `Docs map for <name>: <paths> → <docs>`: a row another component's docs have. Offer it; on a yes, save it with `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" answers write <target> --json '{"documentation": …}'`, the whole `documentation` object with every existing mapping kept and the row added, then run the dry run again.
- `Docs map for <name>, once <docs> exist: …`: leave it out, as the Stop hook would ask for a doc nobody wrote, and name it in step 9's report as a row to add once the doc is written.

## 5. Preview and confirm

Run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update <target> --dry-run`, and read it as "Reading a dry run" says.

- It prints nothing to change: take step 1's way back, tell the user the project is up to date, and stop.
- Before the summary, when it lists the root `pyproject.toml` as `new` or `conflict` and says a component `… is now a package …`: the update joins the Python components into one workspace that wasn't there. Unless the request or a saved `workspace` settles it, ask one question first: do these components import each other's code, or are they separate services that call each other over HTTP or a queue? For separate services save `"workspace": false` and preview again; it holds for the whole project, so when other components import each other's code or share a Rust workspace, say so first, and save it only if the user still wants it.
- Unless there was nothing to change, summarize the list: the upgrade its first line names (e.g. `(kit 1.0.0 to 1.1.0)`), the files alpha adds, changes, merges and deletes, and each `conflict  <path>` that needs a hand merge. Show the diffs of `CLAUDE.md`, `CONTRIBUTING.md`, `docs/alpha/principles.toml` and `docs/alpha/specification.md`: for a settled area, the sections and principles it changes: read them and check they say what the user settled, and when they don't, revise the answers and preview again before asking. When a request comes with an upgrade, say that the list holds files the request doesn't touch. Ask whether to apply it, and wait for a clear yes. Write nothing to alpha's files before it; the answers in project.json are already saved. On a no, ask what to change: revise the answers with `answers write` and preview again, or put the earlier answers back, reading them from `git show HEAD:.claude/alpha/project.json` and sending each changed top-level key with one `answers write`, so the next request doesn't find them waiting. When the user declines the update itself, take step 1's way back once the earlier answers are back, and stop.

## 6. Apply and merge

Run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update <target>`.

- For each conflict, printed as `<path>: merge by hand; proposal: .claude/alpha/state/update/<path>`, read that proposal: it holds the user's version, the version before, and alpha's. Edit the real file so it keeps both sides: every edit of the user's, and alpha's change added. Never take only alpha's side, and leave no conflict marker line. Show the user each merged file. When the file already holds alpha's change, leave it and delete its proposal. Do the same when the user declines the change, but tell them first that alpha won't offer it again.
- Add each new component to the `components` of each principle picked in step 4, editing `docs/alpha/principles.toml` by hand: alpha doesn't write those principles, so the edit is the project's own, step 8's commit takes it with alpha's changes, and later updates keep it.
- `<path>: rename each ignoreUntil to effectiveUntil by hand …`: in each `[[IgnoredVulns]]` entry of that file, rename `ignoreUntil` to `effectiveUntil`, or delete it where the entry has `effectiveUntil` already; commit it after step 8 as the stale files below say (e.g. `chore: Rename osv-scanner's ignoreUntil`).
- A component joined or left its stack's workspace (`… is now a package …`, `… is no longer built as a package …`, `… depends on …`, `… holds your edits …`, `… still joins the components on disk …`, `… now locks its dependencies in …`, `… lists the packages that changed …`): do what each note says with the user, before step 7, the setup command last: step 8's commit takes the lockfile it writes. Move code with `git mv`, and commit what you moved, deleted and edited in the user's files after step 8.
- Stale files: ask before deleting any. Step 8's commit takes only alpha's writes, so `git rm` each one the user lets go and commit the deletion yourself after step 8: a conventional message (e.g. `docs: Remove CHANGELOG.md`; description at most 50 chars, imperative, capitalized, no trailing period; body lines at most 72 chars), ending with the same attribution lines as step 8, as trailer lines.

## 7. Bootstrap

For each new component the update lists, and each component whose `path` differs from its `path` in `git show HEAD:.claude/alpha/project.json` (moved by this request or by an earlier run step 1 picked up), run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" bootstrap <target> --component <name>` (`git mv` leaves ignored env folders such as node_modules or .venv behind). Tell the user first that this installs the component's toolchain, runs its tests, then runs the whole-repo checks (`mise run ci`), and can take a few minutes. Those checks can fail on the user's own files; show the message (it names `mise run check:<id>` to rerun one check), fix the cause with them, and rerun the step.

## 8. Commit

In an adopted repo with baselines (project.json's `adoption` has `baselines`), first settle what an upgrade's new rules find, when `kit_version` in `.claude/alpha/installed.json` differs from the one in `git show HEAD:.claude/alpha/installed.json`:

1. Run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" baseline tighten <target>`: it runs every baselined check and names its new findings.
2. Fix every new finding of a rule the upgrade didn't turn on, with the user, and run it again until only rules the upgrade turned on are left: `git diff HEAD` shows the tools' settings and versions it changed. A capture takes every finding there is, so a bug left here would pass as legacy.
3. For each check with findings left, tell the user the rules and their counts, then run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" baseline capture <target> --check <id>`. It takes them only until the update is merged, or on main until it is committed; afterwards they need an Exceptions row. The commit below takes the baselines too.

Run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" commit <target> --body "<why>" --trailer "<line>"` with one `--trailer` per attribution line from this session's Claude Code attribution instructions for commits. Never invent co-author lines. The update is one commit, so every file it changes lands together and the commit builds; alpha names what it adds in the subject and lists the files under the body. `<why>` is why the change was made, in the user's terms (the request, or the kit upgrade for a sync), in one or two short paragraphs; without it the commit is refused. It also refuses, committing nothing, while a proposal for a file alpha wrote is unmerged or a merged one still holds conflict markers: settle each file it names as step 6 says, then run it again. Relay its notes: a file the repo had before alpha, whose "alpha's change wasn't merged in (proposal: …)", still needs the merge (the proposal is kept until you delete it), one with "conflict markers left" needs them resolved and committed, and a root component's bootstrap files must be committed by hand.

When the update added `.claude/alpha/checks/consistency.py`, run `python3 .claude/alpha/checks/consistency.py` from the project's root; when it added the task `check:dead-code` to `mise.toml` (a project with Python code), run `mise install`, then `mise run check:dead-code`: CI, and for `consistency.py` the Stop hook too, now fails on each finding it prints. When the update added or changed a component's `importlinter.toml` or `.component-edges.cjs`, or put `crate_edges.py` into its `structure` command in docs/alpha/principles.toml, run `mise run check:component:<name>` for that component: for each import or dependency it names, ask the user whether to remove it or to add its call (step 3's `architecture` area, then this update again); no baseline takes these. In an adopted repo (project.json has `adoption`) with findings, recommend adding the check's id, `consistency` or `dead-code`, to `adoption.baselines`, so its legacy findings become a step of `docs/alpha/adoption.md` and only new ones fail: send `adoption` whole with `answers write`, run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" adopt gaps <target> --save` (it adds `p5-baseline-<id>`), then step 6's update again, `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" baseline capture <target> --check <id>` and the commit above with its own `--body "<why>"`. Elsewhere, fix each finding in the update's branch, committed as the stale files are (a row for a real opt-out, a dead row or docs-map entry removed), and ask the user about any that needs a product choice.

On chore/update-alpha, after this commit, the fixes of those checks' findings, the stale-file commits and the files committed by hand: while the commit's notes name a proposal still to merge or conflict markers left, the update stays on chore/update-alpha; say so, and tell the user to finish the merge, commit it and switch back. Otherwise run `git switch <the branch it started on>`; when it fails, show git's message and stay.

## 9. Report

Say what changed and which commits were made. Name the product areas still open, each with its `/alpha:update <area>` request. Name each docs-map row step 4 left out, with the doc it waits for. Tell the user to start a new Claude Code session (or run `/clear`) so Claude loads the updated hooks and rules. After an update committed on chore/update-alpha (`here` included, when the update started there), say instead that the branch needs a pull request, offer to push it and open one, and say the updated hooks load in a new session once it is merged and main is pulled. If a recipe was drafted (not an adopted one, which stays in its repo), offer to save it: `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" recipe save <target> <stack>`.
