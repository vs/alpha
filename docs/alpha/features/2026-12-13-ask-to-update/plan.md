# Ask to update: plan

Status: approved by the user on 2026-12-13 (in advance, by standing instruction), built by autopilot, in a worktree
Spec: specification.md · Research: research.md

Make every project notice at session start that it is behind the installed plugin and have Claude ask before updating it, and make `/alpha:update` in a project with feature branches commit on `chore/update-alpha` from main. Task 1 builds the version check and `alpha session-start`; Task 2 wires the plugin's own SessionStart hook to it; Task 3 builds `alpha update-branch`; Task 4 makes the update skill use it. Task 2 needs Task 1; Task 4 needs Task 3; Tasks 1 and 3 are independent.

## Global constraints

- The update branch is `chore/update-alpha`; the main branches are the local ones of `main`, `master` and `origin/HEAD`'s branch, in that order.
- The hook's matcher is `startup|resume|clear` and its `timeout` 10.
- `alpha session-start` exits 0 on every path that reads the project; the hook script exits 0 always.
- `bin/alpha session-start` on a behind project with a `chore/update-alpha` branch: fastest of five runs under 200 ms.
- Versions compare with `numeric_version` (`src/alpha/generate.py`); one that isn't a plain dotted number never asks.
- A change to `src/alpha/cli.py`, `bin/alpha` or `skills/*/SKILL.md` updates `docs/specification.md` in the same commit (CONTRIBUTING.md, Documentation).
- Commit descriptions at most 50 characters, imperative, capitalized, no period; body lines at most 72.

## Review Focus

1. A session started in a subfolder of the project: the question and the update name the project's root, not the subfolder. Test: Task 2, `test_R11_5_the_hook_finds_the_project_from_a_subfolder`.
2. An update branch already merged by a merge commit while the user sits on a feature branch: `update-branch` finds it merged through main, not through HEAD, and answers `renew main`. Test: Task 3, `test_R11_6_update_branch_says_where_an_update_commits`.
3. A project that never answered `git.branching` (an old answers file): updates commit where they are, as before. Test: Task 3, `test_R11_6_update_branch_says_where_an_update_commits`.
4. A waiting branch whose `project.json` doesn't parse: the hook asks as for no branch rather than failing. Test: Task 1, `test_R11_5_session_start_waits_on_the_update_branch`.
5. Untracked files only (no tracked change): `update-branch` doesn't refuse, since they don't move with a branch switch. Test: Task 3, `test_R11_6_update_branch_refuses_what_would_bury_work`.

## Checkpoints

None: 6 tasks or fewer.

## Run needs

None.

## Task 1: Tell a behind project at session start

`feat(alpha): Tell a behind project at session start`

- Files: change `src/alpha/status.py`; change `src/alpha/gitops.py`; change `src/alpha/cli.py`; change `docs/specification.md`; change `CLAUDE.md`; create `tests/unit/test_kit_gap.py`; test `tests/integration/test_status.py`; test `tests/end-to-end/test_cli.py`.
- Interfaces: produces `UPDATE_BRANCH: str = "chore/update-alpha"` in `src/alpha/gitops.py`; `KitGap` (frozen dataclass: `state: Literal["behind", "waiting", "ahead"]`, `project: str`, `kit: str`, `waiting: str | None`), `kit_gap(project: object, kit: str, waiting: object) -> KitGap | None`, `gap_messages(gap: KitGap, root: Path) -> tuple[str, str]` (the `systemMessage`, then the `additionalContext`) and `session_start_output(target: Path) -> dict[str, Any] | None` in `src/alpha/status.py`; the CLI command `session-start <folder>`.
- Steps:
  1. Write `tests/unit/test_kit_gap.py::test_R11_5_kit_gap_tells_behind_waiting_and_ahead`: every case of the spec's F1 row, asserting `.state` and, for `waiting`, `.waiting` (`"2.10.0"`, then `"2.9.0"`); `None` for the six `None` cases. Run `uv run pytest tests/unit/test_kit_gap.py -q`. Expected: fails with `ImportError` on `kit_gap`.
  2. Write `KitGap` and `kit_gap` in `src/alpha/status.py` by the spec's Data shape rules, and `UPDATE_BRANCH` in `src/alpha/gitops.py` (`status.py` imports it). Run step 1's command. Expected: `1 passed`.
  3. Write in `tests/integration/test_status.py`, each with `git_env` and `generated_repo(tmp_path / "p", "python-ml-single")`, the `kit_version` set by editing `.claude/alpha/project.json` on disk and the command run with `run_cli("session-start", str(target))`:
     - `test_R11_5_session_start_asks_when_the_project_is_behind`: `kit_version` `0.0.1`; exit 0; stdout parses as one JSON object; `systemMessage` contains `0.0.1`, `alpha.VERSION` and `/alpha:update`; `hookSpecificOutput.hookEventName == "SessionStart"`; `additionalContext` contains `0.0.1`, `alpha.VERSION`, `AskUserQuestion`, `first request`, `/alpha:update or /alpha:install`, `invoke the alpha:update skill`, `/alpha:update <resolved target>`, `don't ask again`, and `don't update`.
     - `test_R11_5_session_start_names_a_plugin_older_than_the_project`: `kit_version` `99.0.0`; exit 0; `systemMessage` contains `99.0.0`, `alpha.VERSION` and `claude plugin update alpha@alpha`; `additionalContext` contains `Don't update the project`.
     - `test_R11_5_session_start_waits_on_the_update_branch`: commit `kit_version` `0.0.1` on `main`; `git branch chore/update-alpha`, switch to it, commit `project.json` with `kit_version` = `alpha.VERSION`, switch back to `main`. Exit 0; `systemMessage` contains `waits on branch chore/update-alpha` and `merge its pull request and pull main`; `additionalContext` contains `Don't ask`; no `AskUserQuestion`. The same from a new branch `feat/x` made from `main`. Then the branch's `kit_version` `0.0.2`: the message names `0.0.2` and `/alpha:update <resolved target> brings the project to <alpha.VERSION>`, still no `AskUserQuestion`. Then `0.0.1` on the branch: `AskUserQuestion` in `additionalContext`. Then the branch's `project.json` replaced by `{` and committed: `AskUserQuestion` in `additionalContext` (Review Focus 4).
     - `test_R11_5_session_start_is_silent_otherwise`: stdout `""` and exit 0 for a project at `alpha.VERSION`; for one after `run_cli("uninstall", str(target))`; for a folder holding only a git repository; for one whose `project.json` is `{`; for one whose `kit_version` is `2.10.0-rc1`.
     Run `uv run pytest tests/integration/test_status.py -q -k R11_5`. Expected: fails with `invalid choice: 'session-start'`.
  4. Write `gap_messages` with these texts (`<root>` the resolved root, `<kit>`, `<project>`, `<waiting>` the versions):
     - `behind`, user: `alpha <kit> is installed; this project is on <project>. Claude asks before your first request whether to update it (/alpha:update).` Claude: `alpha: this project is on alpha <project>; the installed alpha plugin is <kit>. Before you work on the user's first request, ask once with AskUserQuestion whether to update the project now with /alpha:update <root> (recommended) or later; skip the question when that request is /alpha:update or /alpha:install. On yes, invoke the alpha:update skill with <root> as its argument, then go on with the request. On later, don't ask again in this session. When you can't ask the user (no AskUserQuestion, a non-interactive session), don't update; say in your reply that /alpha:update <root> brings the project to <kit>.`
     - `waiting`, user: `The update to alpha <waiting> waits on branch chore/update-alpha: merge its pull request and pull main.`, followed, when `<waiting>` is older than `<kit>`, by a space and `Then /alpha:update <root> brings the project to <kit>.` Claude: `alpha:`, a space, the user's text, a space, and `Don't ask to update and don't run /alpha:update for it.`
     - `ahead`, user: `This project was set up by alpha <project>, newer than the installed <kit>. Update the plugin (claude plugin update alpha@alpha), then start a new session.` Claude: `alpha:`, a space, the user's text, a space, and `Don't update the project.`
     Write `session_start_output(target)`: `None` unless `status(target).name == "installed"`; read `installed.kit_version` with `read_project_json` (an `AnswersError` gives `None`); only when `numeric_version` says it is older than `VERSION`, read `git_output(target, "show", f"{UPDATE_BRANCH}:.claude/alpha/project.json")` and take its `installed.kit_version` (`None` when the output is `None` or isn't a JSON object); return `{"systemMessage": user, "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": claude}}` for a gap, else `None`. Add `session-start` to `build_parser` in `src/alpha/cli.py` (one positional `target: Path`, help `print the plugin's SessionStart hook output for the project; the plugin's hook runs it`) and dispatch it to a `_session_start(target)` that prints `json.dumps(output)` when there is one and returns 0. Run step 3's command. Expected: `4 passed`.
  5. Write `tests/end-to-end/test_cli.py::test_startup_budget_session_start_under_200_ms`: a generated project (`git_env`, `generated_repo`) committed at `kit_version` `0.0.1` with a `chore/update-alpha` branch; run `[str(SHIM), "session-start", str(target)]` five times with `timeout=30`, each exit 0; assert `min(times) < 0.2` with the message form of `test_startup_budget_bin_alpha_help_under_200_ms`. Run `uv run pytest tests/end-to-end/test_cli.py -q -k session_start`. Expected: `1 passed`.
  6. Docs: in `docs/specification.md`, add the row `R11.5` after `R11.4`: requirement "Each session in a project behind the installed plugin asks before updating it; a project newer than the plugin says to update the plugin; an update waiting on `chore/update-alpha` is named instead of asked.", its acceptance check from the spec's F1 to F5 and F7 rows, its tests the five above; add `session-start` to the CLI section's "Helpers the skills call" list. In `CLAUDE.md`'s Dev commands, add `bin/alpha session-start <folder>`: what the plugin's SessionStart hook prints for a project behind or ahead of the plugin, or nothing. Run `uv run pytest tests/unit/test_specification.py -q`. Expected: all pass.
  7. Run `uv run ruff check --extend-exclude .claude && uv run ruff format --check --extend-exclude .claude && uv run pyright`. Expected: no findings, `0 errors`.
  8. Commit by the commit skill.

## Task 2: Ask from the plugin's own SessionStart hook

`feat(alpha): Ask to update from the plugin's hook`

- Files: create `hooks/hooks.json`; create `hooks/session-start.sh`; create `tests/integration/test_plugin_hook.py`; change `docs/specification.md`; change `README.md`.
- Interfaces: consumes `session-start <folder>` and `gap_messages`'s texts from Task 1; produces the plugin hook `hooks/hooks.json` → `hooks/session-start.sh`.
- Steps:
  1. Write in `tests/integration/test_plugin_hook.py` (`PLUGIN_ROOT` from `alpha.cli`; the script run as `subprocess.run(["sh", str(PLUGIN_ROOT / "hooks/session-start.sh")], cwd=…, env=…, capture_output=True, text=True, timeout=30)`, with `CLAUDE_PLUGIN_ROOT` unset in its environment):
     - `test_R11_5_the_plugin_wires_its_session_start_hook`: `json.loads(hooks/hooks.json)` equals `{"hooks": {"SessionStart": [{"matcher": "startup|resume|clear", "hooks": [{"type": "command", "command": "sh \"${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh\"", "timeout": 10}]}]}}` (format verified: <https://code.claude.com/docs/en/plugins-reference>, Hooks, via the brainstorm's research; and `claude plugin validate .` below).
     - `test_R11_5_the_hook_runs_no_python_outside_alpha_projects`: a folder `bin` in `tmp_path` holding an executable `python3` stub (`#!/bin/sh` + `touch "$MARKER"; exit 1`) and symlinks to `git`, `dirname` and `sh` from `shutil.which`; `PATH` that folder only, `MARKER` a path in `tmp_path`. Run in a fresh `git init` repository: stdout `""`, exit 0, marker absent.
     - `test_R11_5_a_failing_check_stays_silent`: the same stub `PATH`, run in a behind generated project (`kit_version` `0.0.1` on disk): stdout `""`, stderr `""`, exit 0, marker present.
     - `test_R11_5_the_hook_finds_the_project_from_a_subfolder`: real `PATH`, run with `cwd` a new subfolder `src/x` of a behind generated project: exit 0, stdout's JSON has `additionalContext` containing `/alpha:update <resolved project root>` and not the subfolder's path.
     Run `uv run pytest tests/integration/test_plugin_hook.py -q`. Expected: fails with `FileNotFoundError` on `hooks/hooks.json` and the script.
  2. Write `hooks/hooks.json` as the first test's object, and `hooks/session-start.sh` (POSIX sh): `plugin="${CLAUDE_PLUGIN_ROOT:-$(dirname "$0")/..}"`; `root=$(git rev-parse --show-toplevel 2>/dev/null) || root=$(pwd)`; `[ -f "$root/.claude/alpha/project.json" ] || exit 0`; `python3 "$plugin/bin/alpha" session-start "$root" 2>/dev/null`; `exit 0`. Run step 1's command. Expected: `4 passed`.
  3. Run `claude plugin validate .` (verified: Claude Code 2.1.346 prints `✔ Validation passed with warnings` on this checkout before the change). Expected: `Validation passed`, with no warning that names `hooks/`.
  4. Docs: in `docs/specification.md`, add the four tests to the R11.5 row's Test cell and F6's check to its acceptance check, and under "Hooks and checks" one line: the plugin ships its own SessionStart hook (`hooks/hooks.json`, `hooks/session-start.sh`), apart from the project's copied hooks, which runs `alpha session-start` only where `.claude/alpha/project.json` exists and never fails a session. In `README.md`'s "Update or remove alpha", replace "Then run `/alpha:update` in each project." with "The next session in each project notices it is behind and Claude asks whether to update it; say yes, or run `/alpha:update` yourself." keeping the rest of the paragraph. Run `uv run pytest tests/unit/test_specification.py -q && mise exec -- rumdl check README.md docs/specification.md`. Expected: all pass, no issues.
  5. Commit by the commit skill.

## Task 3: Say which branch an update commits on

`feat(alpha): Say which branch an update commits on`

- Files: change `src/alpha/gitops.py`; change `src/alpha/cli.py`; change `docs/specification.md`; change `CLAUDE.md`; test `tests/integration/test_status.py`.
- Interfaces: consumes `UPDATE_BRANCH` from Task 1; produces `main_branches(target: Path) -> list[str]`, `update_branch_plan(branching: str | None, current: str | None, mains: list[str], exists: bool, merged: bool, checked_out_at: Path | None, dirty: list[str]) -> str` and `update_branch(target: Path) -> str` in `src/alpha/gitops.py` (the last two raise `GenerateError`); the CLI command `update-branch <folder>`, printing `here`, `new <main>` or `renew <main>`.
- Steps:
  1. Write in `tests/integration/test_status.py` (`git_env`; projects from `generated_repo(…, "python-ml-single", edit)` with `edit` setting `data["git"]["branching"]`; `run_cli("update-branch", str(target))`):
     - `test_R11_6_update_branch_says_where_an_update_commits`: `trunk` → stdout `here`; `branching` removed from `git` → `here` (Review Focus 3); `feature-branches` on `main` with no update branch → `new main`; on a new branch `feat/x` → `new main`; with `chore/update-alpha` made at `main`'s tip → `renew main`; with `chore/update-alpha` holding one commit merged into `main` by `git merge --no-ff` while the user is on `feat/x` made before that merge → `renew main` (Review Focus 2); on `chore/update-alpha` itself → `here`; each exit 0.
     - `test_R11_6_update_branch_refuses_what_would_bury_work`: `feature-branches`; detached HEAD → exit 1, stderr contains `HEAD is detached`; `chore/update-alpha` with a commit `main` lacks → exit 1, stderr contains `An update waits on chore/update-alpha`, `merge its pull request and pull main` and `git branch -D chore/update-alpha`, also from `feat/x`; the branch checked out in a worktree at `tmp_path / "wt"` → exit 1, stderr contains that path; `main` renamed to `trunk-line` with no `master` and no `origin` → exit 1, stderr contains `No local main branch`; a tracked file edited and left uncommitted → exit 1, stderr names it and contains `Commit or stash`; only an untracked file → exit 0, `new main` (Review Focus 5). After each run, `git rev-parse HEAD`, `git branch --list` and `git status --porcelain` are what they were before.
     Run `uv run pytest tests/integration/test_status.py -q -k R11_6`. Expected: fails with `invalid choice: 'update-branch'`.
  2. Write `main_branches(target)`: the names among `main`, `master` and `origin/HEAD`'s branch (`git_output(target, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")`, the part after the first `/`) that exist as `refs/heads/<name>`, in that order, without repeats. Write `update_branch_plan` with the spec's F8 checks in F8's order and these messages (`<main>` is `mains[0]`, or `main` when `mains` is empty):
     - (3) `HEAD is detached: switch to a branch, then run /alpha:update again.`
     - (4) `chore/update-alpha is checked out in <path>: finish or remove the update there (git worktree remove <path>), then run /alpha:update again.`
     - (5) `An update waits on chore/update-alpha: merge its pull request and pull <main>, then run /alpha:update again. If a squash or rebase merge merged it already, pull <main> and delete it with git branch -D chore/update-alpha.`
     - (6) `No local main branch (looked for main, master and origin/HEAD's branch): the update starts its branch from one. Create or fetch it, then run /alpha:update again.`
     - (7) `Commit or stash your changes to <files, comma-separated> first: the update builds on its own branch, chore/update-alpha, from <main>.`
     Write `update_branch(target)`: `branching` from `read_project_json(target)["git"]["branching"]` (absent or not a string: `None`); `current` from `git branch --show-current` (empty: `None`); `exists` from `git rev-parse --verify -q refs/heads/chore/update-alpha`; `merged` when `git merge-base --is-ancestor chore/update-alpha <m>` exits 0 for some `m` in `mains`; `checked_out_at` from `git worktree list --porcelain`, the `worktree` path of the entry whose `branch` is `refs/heads/chore/update-alpha` and whose path isn't `target`'s top folder; `dirty` from `status_paths(target, command="update-branch", untracked="no")`. Add `update-branch` to `build_parser` (one positional `target: Path`, help `where an update commits: here, or a new chore/update-alpha from main; refuses what would bury work`) and dispatch it to `_update_branch(target)`: print the answer and return 0, or print a `GenerateError` to stderr and return 1. Run step 1's command. Expected: `2 passed`.
  3. Docs: in `docs/specification.md`, add the row `R11.6` after `R11.5`: requirement "An update in a project with feature branches commits on `chore/update-alpha`, started from main, and never resets, buries or lands beside another update.", its acceptance check from the spec's F8 row, its tests the two above; add `update-branch` to the CLI section's helpers list. In `CLAUDE.md`'s Dev commands, add `bin/alpha update-branch <folder>`: where `/alpha:update` commits (`here`, or `new`/`renew` `chore/update-alpha` from main), refusing what would bury work. Run `uv run pytest tests/unit/test_specification.py tests/unit/test_kit.py -q`. Expected: all pass.
  4. Run `uv run ruff check --extend-exclude .claude && uv run ruff format --check --extend-exclude .claude && uv run pyright`. Expected: no findings, `0 errors`.
  5. Commit by the commit skill.

## Task 4: Build feature-branch updates off main

`feat(alpha): Build feature-branch updates off main`

- Files: change `skills/update/SKILL.md`; change `docs/specification.md`; test `tests/unit/test_skills.py`.
- Interfaces: consumes `update-branch <folder>` and its answers from Task 3.
- Steps:
  1. Write `tests/unit/test_skills.py::test_R11_6_update_commits_on_its_own_branch_from_main` with `_section` and `_calls`: section "1. Target and checks" calls `update-branch <target>` before its first `update <target> --dry-run`, and holds `git switch -c chore/update-alpha <main>`, `git branch -D chore/update-alpha` (for `renew`), `here`, `the branch it started on`; the skill's text holds `git rev-list <main>..chore/update-alpha`, `git switch <the branch it started on>`, and, in section "9. Report", `needs a pull request`, `push it and open one` and `once it is merged and main is pulled`; section "8. Commit" or "9. Report" holds `proposal still to merge` and `stays on chore/update-alpha`. Run `uv run pytest tests/unit/test_skills.py -q -k R11_6`. Expected: fails on the missing `update-branch <target>` call.
  2. Write in `skills/update/SKILL.md`, by the spec's F9 row: in step 1, after the status check and before the request's dry run, the branch step (`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" update-branch <target>`; exit 1: show and stop; `here`: stay, the rest of this rule doesn't apply; `renew <main>`: `git branch -D chore/update-alpha`; `new <main>` or `renew <main>`: note the branch it started on, `git switch -c chore/update-alpha <main>`), and the way back: every exit before the update's commit runs `git switch <the branch it started on>`, then `git branch -D chore/update-alpha` only when `git rev-list <main>..chore/update-alpha` prints nothing, else names the branch and the commits it keeps; in step 5, the no that ends the update (the user declines it once the earlier answers are back) and "nothing to change" take the way back; in step 8, after the files committed by hand: while `alpha commit` names a proposal still to merge, it stays on chore/update-alpha and says to finish the merge and switch back, else `git switch <the branch it started on>`, showing git's message and staying when it fails; in step 9, after an update on `chore/update-alpha`: it needs a pull request, offer to push it and open one, and the updated hooks load in a new session once it is merged and main is pulled. Keep the skill at most 150 lines. Run `uv run pytest tests/unit/test_skills.py -q`. Expected: all pass, `test_cli_calls_name_real_subcommands_and_options` included.
  3. Docs: in `docs/specification.md`, add this test to the R11.6 row's Test cell and F9's check to its acceptance check, and in "update, do and the full track"'s **update** bullet one sentence: in a project with feature branches, `alpha update-branch` runs first and the update commits on `chore/update-alpha` from main, switching back on every exit. Run `uv run pytest tests/unit/test_specification.py -q && mise exec -- rumdl check skills/update/SKILL.md docs/specification.md && mise exec -- typos skills/update/SKILL.md docs/specification.md`. Expected: all pass, no issues.
  4. Commit by the commit skill.

## As built

What the build changed from the tasks above; the rulings and their reasons are in `build-log.md`.

- Task 1: `kit_gap`'s test adds `("2.8.0", "2.10.0-rc1", None)` as its sixth `None` case, and the waiting branch is read as `refs/heads/chore/update-alpha`. `test_startup_budget_session_start_under_200_ms` is cited in R11.5's acceptance text, since a Test cell names only `test_R11_5_` tests. A fix round pins the waiting text at equal versions and the resolved root through a symlink.
- Task 2: the stub `PATH` also holds `touch`, and the stub writes to stderr, so dropping `2>/dev/null` fails a test. `hooks/` joins the specification's source tree.
- Task 3: `checked_out_at` takes the first worktree on the branch, check (2) answering `here` for the current one; `update-branch` also exits 1 on a `project.json` that doesn't parse; the worktree command in check (5)'s message quotes the path. A fix round pins the main branch picked and F8's order.
- Task 4: `update_branch_plan` takes `pending: bool` after `current`, and refuses while `.claude/alpha/state/update.json` exists (F8's new check (3), accepted by the launcher; the spec's Decisions). The way back covers exits before step 6's apply and stays when its switch fails (F9, accepted by the launcher); step 9's pull-request line covers a `here` update on `chore/update-alpha`; step 8 names "the commit's notes", since the skill test refuses a bare `alpha commit`. The skill test asserts each rule in its own section.

## Rework 1

CI on PR #132 fails `tests/end-to-end/test_cli.py::test_startup_budget_session_start_under_200_ms` at 204 ms on the GitHub runner, about twice as slow as a local run (about 95 ms). The budget stays at 200 ms (`never-weaken-a-check`); `session-start` gets faster.

## Task R1: Start session-start under budget on CI

`perf(alpha): Start session-start in less time`

- Files: change `src/alpha/status.py`; change `src/alpha/gitops.py`; change `src/alpha/cli.py` and `bin/alpha` as the measurement needs; change `docs/specification.md` (CONTRIBUTING.md, Documentation) and `CONTRIBUTING.md`'s Exceptions table when a new exception is needed; test `tests/end-to-end/test_cli.py`, `tests/integration/test_status.py`, `tests/integration/test_plugin_hook.py`, `tests/unit/test_kit_gap.py`.
- Interfaces: consumes `session_start_output`, `kit_gap`, `UPDATE_BRANCH`; keeps `alpha session-start <folder>`'s output byte for byte and every R11.5 test unchanged.
- Steps:
  1. Measure the baseline: `python3 -X importtime bin/alpha session-start <behind project with chore/update-alpha> 2>&1 >/dev/null | sort -t'|' -k2 -n | tail -25`, and the fastest of five wall-clock runs. Record both.
  2. Cut import cost: `alpha.status` imports nothing heavy for the session-start path (no `alpha.gitops`, `alpha.generate`, render or rendered modules): `UPDATE_BRANCH` and `numeric_version` move to, or are imported from, a module that is cheap to import, the old homes importing them from there (no copy, no compatibility layer). A `session-start` path that doesn't import every CLI module, when that is the remaining cost: a function-level import in `bin/alpha` or `cli.py` gets `# noqa: PLC0415 (startup budget; CONTRIBUTING, Exceptions)` and a row in CONTRIBUTING.md's Exceptions table naming the path and rule, as `registry outdated`'s row does.
  3. Cut run cost where it is cheap and keeps behavior: `project.json` read once on the session-start path; no git call that the answer doesn't need.
  4. Measure again as in step 1. Expected: the fastest of five well under 70 ms locally; `uv run pytest tests/end-to-end/test_cli.py tests/integration/test_status.py tests/integration/test_plugin_hook.py tests/unit/test_kit_gap.py -q` all pass; ruff, ruff format --check, pyright clean; `uv run pytest -q` passes.
  5. Commit by the commit skill.
