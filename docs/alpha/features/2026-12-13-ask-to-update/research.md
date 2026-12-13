# Ask to update: research

Date: 2026-12-13

The question: can a project alpha installed come up to a newer plugin without the user remembering to run `/alpha:update` after each plugin update, and what does a project lose when it stays behind?

## How it works today

- A project records the kit that last wrote it in `.claude/alpha/project.json`'s `installed.kit_version` (`src/alpha/apply.py:589`). The plugin's own version is `alpha.VERSION` (`src/alpha/__init__.py:1`), equal to `.claude-plugin/plugin.json`'s `version` (`tests/end-to-end/test_cli.py::test_version_via_shim`).
- Nothing tells the user a project is behind. `alpha status` prints `installed` whatever `kit_version` says (`src/alpha/status.py:118-128`); the only version comparison is in `alpha update`, which refuses a project newer than the kit (`src/alpha/apply.py:142-152`) and otherwise upgrades silently as part of the merge.
- The project's hooks are copies under `.claude/alpha/hooks/`, wired in the project's `.claude/settings.json` (`src/alpha/render/claude_settings.py:61`). None of them calls `bin/alpha` or reads `CLAUDE_PLUGIN_ROOT` (`grep -rn "CLAUDE_PLUGIN_ROOT\|bin/alpha" project-files` finds nothing), so the project works for teammates and in CI without the plugin, and the copies can't know a newer plugin is installed.
- `alpha update` refuses while a file it would touch has uncommitted changes (`src/alpha/apply.py:563-569`), and the update skill commits on the branch it runs on (`skills/update/SKILL.md`, step 8), whatever `git.branching` says.
- Projects record their branching as `git.branching`, `trunk` or `feature-branches` (`skills/install/areas/git.md:15`); the command guard takes the main branches to be `main`, `master` and `origin/HEAD`'s branch (`project-files/hooks/guard_bash.py:164-169`).
- The README tells users to run `/alpha:update` in each project after `claude plugin update alpha@alpha` (`README.md:147-150`).

## What a project loses when it stays behind

- Almost every release changes rendered files. Over the last 19 releases, 16 changed something alpha renders into projects, 13 of them the copied hooks, checks, agents or skills under `project-files/` (`git diff --name-only <prev> <tag> -- project-files src/alpha/render src/alpha/principles.py defaults recipes`, per tag pair from v1.0.0 to v2.10.0). Releases came about one every one to two days.
- Hook fixes don't arrive: for example 2.3.2's `git log showSignature` fix (PR #99) and 2.5.0's current-state fixes (PRs #109-#111) reach a project only through an update.
- Plugin skills drift from the project's copies. 2.10.0's autopilot reads a heartbeat only 2.10.0's copied hooks write (`45491dc`, first in `v2.10.0`); on an older project `alpha status --run` prints `Heartbeat: none` and judges liveness from the ledger, commits and edits alone (`src/alpha/run_status.py:315-326`).
- Catching up late costs nothing extra: `update` merges against the render it last committed, read from git (`docs/specification.md`, "Writing files: one pipeline"), so one update after ten releases ends where ten updates would.

## Claude Code: what a plugin can do on update

Sources: the Claude Code docs and issues, read by a researcher agent on 2026-12-13.

- There is no plugin install or update event. Requests for one were closed as not planned or duplicates: anthropics/claude-code#9394 (postInstall/postUpdate in plugin.json), #48986 (Install/Update/Uninstall events), #11240, #13704 and #58882 ("post-update migration hook").
- A plugin can ship its own hooks in `hooks/hooks.json` at its root; they register when a session loads the plugin and fire in every project where the plugin is enabled (<https://code.claude.com/docs/en/plugins-reference>, Hooks; <https://code.claude.com/docs/en/plugins/components.md>, "When plugin hooks fire").
- The documented way to react to a new version is a `SessionStart` hook that compares something in `${CLAUDE_PLUGIN_ROOT}` with a stored copy (<https://code.claude.com/docs/en/plugins/components.md>, "Install dependencies into the data directory"). `${CLAUDE_PLUGIN_ROOT}` is the installed version's folder and changes with each version.
- SessionStart's `source` is `startup`, `resume`, `clear`, `compact` or `fork`, and its matcher filters on it (<https://code.claude.com/docs/en/hooks>, SessionStart).
- A SessionStart hook can't block or ask: it adds `additionalContext` for Claude and a `systemMessage` shown to the user (<https://code.claude.com/docs/en/hooks>, JSON output). A command hook times out after 600 s unless its entry sets `timeout`.
- "If a plugin finishes loading after the session starts, your prompt can reach Claude without the context from that plugin's hooks" (<https://code.claude.com/docs/en/hooks>).
- Auto-update is off by default for third-party marketplaces such as alpha's; a new version loads in the next session or after `/reload-plugins`, and a running session keeps the old version's hooks until then (<https://code.claude.com/docs/en/plugins/loading.md>, "When auto-update runs"; <https://code.claude.com/docs/en/discover-plugins>). Older versions' folders stay for 14 days.

## How other tools keep rendered files current

Sources: read by a researcher agent on 2026-12-13.

| Pattern | How it works | Costs and failure modes |
|---|---|---|
| Explicit update with a three-way merge: Copier, cruft | `copier update` / `cruft update` diff the old render against the new and merge into the project; `cruft check` exits 1 when the project is behind, for CI (<https://copier.readthedocs.io/en/stable/updating/>, <https://cruft.github.io/cruft/>) | Both refuse a dirty tree ("Destination repository is dirty"); the user runs them. alpha's `update` is this pattern. |
| Regenerate on every run: projen | Deletes and re-synthesizes its files from `.projenrc` on each run; CI fails if synthesis changes a file (<https://github.com/projen/projen/blob/main/ARCHITECTURE.md>) | Possible only because generated files are read-only; users can't hand-edit them. Rules out alpha's merged files. |
| Hooks run from the installed tool: pre-commit, husky, lefthook | The repo holds config; the hook code comes from the installed tool or a pinned cache (<https://pre-commit.com/>, <https://typicode.github.io/husky/how-to.html>, <https://lefthook.dev/>) | Updates never conflict, but a clone without the tool fails the commit (pre-commit's stub: "`pre-commit` not found") or skips the checks silently; skew moves to each teammate's tool version. |
| Migration runners: `ng update`, `nx migrate`, `rails app:update` | Explicit commands; refuse a dirty tree or prompt per file; can commit per migration (<https://angular.dev/cli/update>, <https://nx.dev/docs/guides/tips-n-tricks/advanced-update>, <https://guides.rubyonrails.org/upgrading_ruby_on_rails.html>) | None applies itself. |
| Bot pull requests: Renovate's Copier manager, scheduled cruft/Copier workflows | A scheduled job runs the update and opens a pull request (<https://docs.renovatebot.com/modules/manager/copier/>, <https://cruft.github.io/cruft/>) | Needs the tool in CI and a token with workflow scope; conflicts land as markers in the pull request; noisy at a high release rate, which Renovate and Dependabot answer with schedules and cooldowns. |

No tool found applies updates on its own to tracked files users may edit: the one that regenerates automatically (projen) forbids edits, and every tool that merges refuses a dirty tree.

## Options for alpha

| Option | What it costs | What it rules out |
|---|---|---|
| A plugin SessionStart hook compares `alpha.VERSION` with `installed.kit_version`; Claude asks once before the first request and runs `/alpha:update` on a yes | One hook in every project the plugin is enabled in, which must exit fast and quietly outside alpha projects; the first request waits for one question while the project is behind | Nothing: the update stays the user's confirmed act |
| Check only in alpha's skills (`do`, `brainstorm`, `plan`, `execute`, `autopilot`) | No new hook | Sessions that use no alpha skill, most of them, never ask, while their stale hooks run |
| Scheduled update pull request from CI | The kit in CI, a token, a pull request per project per release | Hand merges of conflicts by Claude; quiet projects |
| Run alpha's hooks from the plugin instead of copies | Large rework of the hook wiring and the git hook | A project that works without the plugin: teammates, CI and a fresh clone lose the hooks |
| Apply alpha's own files silently at session start | No question | The user's confirmation, which they require; writes and commits on whatever branch and tree state the session starts with |

The user picked the first.
