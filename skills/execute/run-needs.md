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

# Execute: meet the run needs

What the plan's `## Run needs` section asks of the user, met in the user's own session so no task stops on it: a build whose user may be asked now runs this before task 1, as `SKILL.md` beside this file says, and `/alpha:autopilot`'s launcher before it dispatches the orchestrator. Work the steps in order.

1. Read the plan's `## Run needs` section. A plan approved before the section existed has none: no section counts as `None.`, and with `None.` there is nothing to meet, so the build goes on.
2. Ask each line still answered `asks` as the plan skill's section 4 does, one dialog per line, write the answer on the line in place of `asks`, and commit `plan.md` as one `docs` commit by the commit skill.
3. Before you act on answers given in another session (at the plan's approval, or an earlier launch), show the lines you will act on and ask one yes for them all: only words in this session carry the user's authority to the permission check. A line declined in step 2, or a no here, stops before anything is installed or added: say the plan needs the line's alternative, made with `/alpha:plan`.
4. Once approved, a `dependency` line needs nothing more: its task adds the package with the recipe's add command and logs its reason, as any task does.
5. Install each approved `install` line from its source, at its version. Once it installs, commit the pin it adds as it is, a tool line in `mise.toml` that alpha doesn't render and updates keep, as a `chore` commit on the plan's branch by the commit skill.
6. For each approved `permission` line, show the user the exact rule and the file it goes to, and on the user's yes add it to `permissions.allow` with the Edit tool, never a shell command, which alpha's hooks refuse for that file. The file is `.claude/settings.local.json` of the checkout the session started in (`git rev-parse --show-toplevel` before any `EnterWorktree`), the started checkout `SKILL.md` section 1 noted, or the one the launcher notes before it enters the run's worktree; a session that started in the build's worktree uses its own toplevel. Claude Code reads project settings from there, and subagents inherit them. Read it first. When it isn't valid JSON, stop without writing: name the file and the parse error. When it is missing, create it holding only that rule. Add the rule only when it isn't there already: a rule the user had stays theirs, with no ledger line. After each rule you add, write `Run need: added <rule> to <file>` in the ledger with `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" build record <root> <slug>` from a quoted heredoc, as `SKILL.md` section 1 says, `<file>` its absolute path so the removal at the end finds it from any checkout, creating the ledger first, with its `# Ledger:` line naming the plan, when it is missing.
7. Make each approved `config` line: a part alpha writes (the files `git ls-tree -r --name-only refs/alpha/rendered` lists) through the answers, as `SKILL.md` section 3, step 3 says; any other file by hand in the build's checkout, committed as a `chore` commit by the commit skill. A `config` line that adds a component goes through the answers too: `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" answers write . --json '…'`, then `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update . --dry-run`; settle its principles as the paragraph below says; run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update .`, merge each proposal it prints as that step 3 says, add the component to the principles picked, run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" bootstrap . --component <name>`, which installs its toolchain and writes its lockfile for the commit to take, then commit the update with `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" commit . --body "<why>"`, all before any task.
8. Run the tool check again from the build's checkout: the plan skill's section 2 step 3 probes for each tool the plan marks `missing` and each `install` line. A tool still missing, or a failed install, stops with the probe's output before any task starts.

**A new component's principles.** An update that adds a component, here or in a task's step 3, prints a note in its dry run, `<name> isn't in the components of these principles alpha doesn't write: <ids>. …`. Asked now, ask the user which of them the component joins, in one multi-select question recommending those its code will fall under. Queued, write one `Q<n>` `decision`: its provisional choice is each named principle that lists every existing component, its alternatives the other picks. After `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update .` and the merge of its proposals, and before its commit, add the component by hand to the `components` of each principle picked in `docs/alpha/principles.toml`: those principles are the project's own, not a part alpha writes, so updates keep the edit.
