# Long-run lessons: plan

Status: approved by the user on 2026-12-13 (in advance, by standing instruction), built by autopilot, in a worktree
Spec: specification.md · Research: research.md

Fix the 13 requirements of the spec: first the code (the ledger's stamp
and readers, ruling scopes in `alpha status --run`, `alpha run record`,
`alpha run clean --scratch`, the `Disk:` line, the subagent settings
guard, the run rules in SubagentStart, the list-line merge), then the
skill and agent text that uses it. Tasks 2 and 3 build on Task 1's
`_STAMP`; Task 3 on Task 2's ruling form; Task 9 names what Tasks 1 to 3
built; Task 10 what Tasks 4 and 5 built; Task 11 what Task 7 built.

## Global constraints

- A ledger stamp is `YYYY-MM-DDTHH:MMZ` (UTC, to the minute) and a space, before the line's form; optional for every reader.
- Ruling form: `Task <N>: Ruling <k> [<scope> <class>]: <what> — <why> — <cost if wrong>`, scope `product` or `build`, class `none`, `low`, `medium` or `high`.
- A question names the rulings it covers in its last clause: `— covers: Task <N> ruling <k>`, comma-separated.
- Delta form: `Task <N>: Delta: <spec|plan> <anchor>: "<before>" -> "<after>"`.
- Disk floor: 10 GiB (`DISK_FLOOR = 10 * 2**30`); `Disk: <n> GiB free`, one decimal.
- Reports: at most 25 lines; detail in `.claude/alpha/notes/<slug>/reports/task-<N>-<role>-round-<r>.md`, `<role>` `implementer` or `reviewer`.
- Run rules in SubagentStart: first in `additionalContext`, under 2,000 characters.
- `bin/alpha --help` stays under its 200 ms startup budget (`tests/end-to-end/test_cli.py`).
- Each task updates the `docs/specification.md` rows the spec's Docs section names for it, in the same commit as the task's change (the spec's Docs section says so).

## Review Focus

1. A ledger line written by hand without a stamp in a ledger otherwise stamped: status, resume rules and the StopFailure check read it as before. Test: Task 1, `test_R8_11_stamped_lines_read_as_unstamped`.
2. Two `run record` calls numbering rulings of a task and of a rework task (ids `3` and `R1`): each counts its own rulings, the rework id apart from `1`. Test: Task 3, `test_R8_11_run_record_refuses_a_line_of_no_known_form`.
3. A subagent's `Write` to a relative path `.claude/settings.local.json` with a `cwd` in a check tree: blocked like an absolute one. Test: Task 6, `test_R12_6_a_subagent_never_edits_claude_settings`.
4. A three-way merge where one side inserts list lines and the other a key at the same place: the hunk keeps its markers, the file stays a `conflict`. Test: Task 8, `test_R11_2_insertions_at_one_place_keep_both`.
5. `run clean --scratch` when the scratch folder doesn't exist (a fresh run): exits 0, removes nothing, the ledger stays. Test: Task 4, `test_R8_11_run_clean_scratch_keeps_the_record`.

## Checkpoints

- After Task 3: the stamped line, the ruling form and `alpha run record` are the record format Tasks 9 to 12 tell every agent to write.
- After Task 8: the last code change; Tasks 9 to 12 are skill text that names the commands and hooks built so far.

## Run needs

None.

## Task 1: Stamped ledger lines

`feat(alpha): Read time-stamped ledger lines`

- Files: change `src/alpha/run_status.py`; change `project-files/hooks/stop_failure.py`; test `tests/unit/test_run_status.py`; test `tests/integration/hooks/test_stop_failure.py`; change `docs/specification.md`.
- Interfaces: produces `_STAMP: str` in `src/alpha/run_status.py`, the regex `(?:\d{4}-\d\d-\d\dT\d\d:\d\dZ )?`, placed after `^(?:- )?` in every line regex there.
- Steps:
  1. Write `test_R8_11_stamped_lines_read_as_unstamped` in `tests/unit/test_run_status.py`: a ledger whose every line after the first is prefixed with the stamp `2026-12-13T10:22Z` and a space (complete, blocked, Q, amended, answered, Run lines, and one stamped build-log list item) gives `read_ledger` the same `complete`, `blocked`, `questions` and `interrupted` as the same ledger unstamped, and so does a ledger mixing stamped and unstamped lines. Run `uv run pytest tests/unit/test_run_status.py -k stamped`. Expected: fails, the stamped lines aren't matched.
  2. Write `test_R8_7_the_stop_line_is_stamped` in `tests/integration/hooks/test_stop_failure.py`: firing a rate-limit StopFailure on a ledger `START` appends a line matching `^\d{4}-\d\d-\d\dT\d\d:\d\dZ Run: interrupted — usage limit, resets 3pm$`; with the ledger ending in a stamped `Run: interrupted — …` line it appends nothing; with an unstamped `Run: interrupted` then a stamped `Run: resumed` it appends one. Run `uv run pytest tests/integration/hooks/test_stop_failure.py -k stamped`. Expected: fails, no stamp.
  3. Add `_STAMP` in `run_status.py` and use `_STAMP` in `_COMPLETE`, `_COMPLETE_HEAD`, `_BLOCKED`, `_QUESTION`, `_ANSWERED`, `_AMENDED`, `_RULING` and `_RUN`.
  4. In `project-files/hooks/stop_failure.py`, prefix the written line with the same stamp format (from `time.gmtime()`), and make `already_interrupted` drop an optional leading list marker and stamp before it looks for `Run:` lines. The hook tests run `project-files/hooks/` (`tests/integration/hooks/conftest.py`'s `HOOKS`); this repo's installed copy under `.claude/alpha/hooks/` is replaced by `alpha update` at the release, as 264c37b did, not here.
  5. Run `uv run pytest tests/unit/test_run_status.py tests/integration/hooks/test_stop_failure.py`. Expected: all pass, including the existing `test_R8_7_api_error_interrupts_the_run`, whose expected lines change to match a stamp with a regex if they compared whole lines.
  6. Update R8.11's and R8.7's rows in `docs/specification.md`: ledger lines may carry a stamp; the StopFailure line is stamped.
  7. Commit by the commit skill.

## Task 2: Ruling scopes in status

`feat(alpha): List product rulings no question covers`

- Files: change `src/alpha/run_status.py`; test `tests/unit/test_run_status.py`; change `docs/specification.md`.
- Interfaces: consumes `_STAMP` (Task 1); produces `Ledger.user_rulings: list[str]` (replacing `spec_rulings`) and `_RULING = re.compile(rf"^(?:- )?{_STAMP}Task (R?\d+): Ruling (\d+) \[(product|build) (none|low|medium|high)\]: (.*)$", re.M)` in `src/alpha/run_status.py`; produces `CLASSES = ("high", "medium", "low", "none")` and the `— covers: Task <N> ruling <k>` clause of a `Q<n>:` or `Q<n> amended:` line, which `read_ledger` reads.
- Steps:
  1. Write `test_R8_11_product_rulings_are_listed_until_covered` in `tests/unit/test_run_status.py` with the spec's F7 ledger: `Task 3: Ruling 1 [product high]: exit_code goes in structuredContent — the spec names no field — a client reads another`, `Task 4: Ruling 1 [product low]: a list keeps two cursors — simpler paging — a reorder later`, `Task 4: Ruling 2 [build high]: one parse error type — the spec names one — a rename`; `describe` prints `Rulings for the user: 2` and the Task 3 line before the Task 4 line; after appending `Q2: Task 3: confirmation: ok? — provisional: as built — affects: Task 3 — covers: Task 3 ruling 1, Task 4 ruling 1` there is no `Rulings for the user:` line; replacing that Q2 with `Q2: Task 3: … — covers: Task 3 ruling 1` and adding `Q2 amended: Task 4: … — covers: Task 4 ruling 1` also clears both; an untagged `Task 5: Ruling: kept the old flag — x — the user` is never listed. Delete `test_R8_11_rulings_that_touch_the_spec_are_listed_until_asked`, `test_R8_11_a_ruling_whose_what_holds_a_dash_is_cleared_by_its_quote` and `test_R8_11_a_ruling_without_a_cost_is_never_listed`, which pin the removed behavior. Run `uv run pytest tests/unit/test_run_status.py -k product_rulings`. Expected: fails, `user_rulings` doesn't exist.
  2. In `read_ledger`, replace the `_SPEC_COST` heuristic and quote matching with: collect `(task, k, class, line)` for each `_RULING` match with scope `product`; collect every `Task (R?\d+) ruling (\d+)` inside the `— covers:` clause of each `Q<n>:` or `Q<n> amended:` line; `user_rulings` is the uncovered ones sorted by `CLASSES.index(class)`, ledger order within a class. Delete `_SPEC_COST`. `describe` prints them under `Rulings for the user: <n>` as today.
  3. Run `uv run pytest tests/unit/test_run_status.py`. Expected: all pass.
  4. Update R8.11's row in `docs/specification.md`: the listed rulings are the uncovered `product` ones, costliest class first.
  5. Commit by the commit skill.

## Task 3: `alpha run record`

`feat(alpha): Record ledger lines with run record`

- Files: change `src/alpha/run_status.py`; change `src/alpha/cli.py`; test `tests/unit/test_run_status.py`; test `tests/integration/test_status_run.py`; change `docs/specification.md`; change `CLAUDE.md`.
- Interfaces: consumes `_STAMP` (Task 1) and `_RULING`, `CLASSES` (Task 2); produces `stamp(now: float) -> str`, returning `time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(now))` (verified: `python3 -c` gives `2025-12-13T10:22Z` for 1765621320.0); `check_line(line: str, ledger_text: str) -> str` (the line to store, ruling numbered, or `RunError` naming the expected form) and `record_line(target: Path, slug: str, line: str, now: float) -> str` in `src/alpha/run_status.py`, and the CLI `alpha run record <folder> <slug>` reading one line from stdin.
- Steps:
  1. Write `test_R8_11_run_record_refuses_a_line_of_no_known_form` in `tests/unit/test_run_status.py`: `check_line` raises `RunError` whose message names the expected form for `Did stuff`, `Task 3: Ruling: x — y — z` (no tag), `Task 3: Ruling [api low]: x — y — z`, `Task 3: Ruling [build huge]: x — y — z`, `Task 3: Ruling [build low]: x — y` (two parts), `Task 3: Ruling 2 [build low]: x — y — z` (number given), `Q4: Task 3: decision: x? — affects: Task 3` (no provisional), `Task 3: Delta: spec F2: before -> after` (unquoted); accepts each form of the spec's Data shape table, and for a rework task's ruling (id `R1`, with a ledger holding only a ruling of the task with id `1`) it returns that line numbered 1; and `stamp(1765621320.0)` is `"2025-12-13T10:22Z"`. Run `uv run pytest tests/unit/test_run_status.py -k no_known_form`. Expected: fails, `check_line` doesn't exist.
  2. Write `test_R8_11_run_record_stamps_numbers_and_beats` in `tests/integration/test_status_run.py`: with a worktree ledger `2026-12-13-parser` holding `# Ledger: p` and `Task 3: Ruling 1 [build low]: a — b — c`, and a heartbeat file `orchestrator: abc` with an old mtime, running `bin/alpha run record <repo> parser` with stdin `Task 3: Ruling [build low]: one parse error — the spec doesn't name two — a rename\n` exits 0, prints and appends a line matching `^\d{4}-\d\d-\d\dT\d\d:\d\dZ Task 3: Ruling 2 \[build low\]: one parse error — the spec doesn't name two — a rename$`, leaves the heartbeat's text `orchestrator: abc` with an mtime within 60 s of now; stdin `Did stuff` exits 1 with the form on stderr and the ledger unchanged; empty stdin and two lines exit 1; a slug with no ledger exits 1 and stderr names `.claude/alpha/notes/<slug>/progress.md` and `# Ledger:`. Run `uv run pytest tests/integration/test_status_run.py -k run_record`. Expected: fails, `run record` isn't a command.
  3. Write `check_line` and `record_line` in `src/alpha/run_status.py`: `record_line` uses `_one_ledger(target, slug)`, `check_line(line, ledger text)`, appends `f"{stamp(now)} {checked}\n"`, sets the heartbeat's mtime with `os.utime` when the file exists, returns the stored line. Add to `_ledgers`' no-ledger message: `A ledger is .claude/alpha/notes/<slug>/progress.md, its first line # Ledger: <plan path>.`; change `_one_ledger`'s "of the one to clean" to "of the run".
  4. Add `record` beside `clean` under `run` in `src/alpha/cli.py` (help: `append one line to a build's ledger, read from stdin: checked, time-stamped, a ruling numbered; moves the heartbeat`), with `_record_run(target, slug)` reading `sys.stdin.read()`, refusing empty input or more than one non-empty line with a message, printing the stored line, exit 1 with the `RunError` on stderr.
  5. Run `uv run pytest tests/unit/test_run_status.py tests/integration/test_status_run.py tests/end-to-end/test_cli.py`. Expected: all pass, the startup budget included.
  6. Add `bin/alpha run record <folder> <slug>` to `CLAUDE.md`'s Dev commands beside `run clean`, and to R8.11's row and the Design's CLI list in `docs/specification.md`.
  7. Commit by the commit skill.

## Task 4: `alpha run clean --scratch`

`feat(alpha): Free a running build's scratch`

- Files: change `src/alpha/run_status.py`; change `src/alpha/cli.py`; test `tests/integration/test_status_run.py`; change `docs/specification.md`; change `CLAUDE.md`.
- Interfaces: produces `clean_run(target: Path, slug: str, scratch_only: bool = False) -> tuple[list[Path], list[str]]` and the CLI flag `alpha run clean <folder> <slug> --scratch`.
- Steps:
  1. Write `test_R8_11_run_clean_scratch_keeps_the_record` in `tests/integration/test_status_run.py`: the spec's F2 setup (ledger, `reports/r.md`, heartbeat, `agents/a1`, a check tree registered at `<git dir>/alpha/tmp/<slug>/review`); `bin/alpha run clean <repo> <slug> --scratch` exits 0, `git worktree list` no longer names the tree, the scratch folder is gone, the ledger, `reports/r.md`, the heartbeat and `agents/a1` exist, stdout names the tree and the scratch; run again with no scratch folder, it exits 0 and prints nothing; with a tree it can't remove (made as `test_R8_11_run_clean_names_what_it_cant_remove` makes one), stderr holds `git worktree remove --force --force` and `--scratch`, and the ledger stays. Run `uv run pytest tests/integration/test_status_run.py -k scratch_keeps`. Expected: fails, `--scratch` is unknown.
  2. Add `scratch_only` to `clean_run`: when set, only the check trees under the scratch and the scratch folder are removed; agents, heartbeat and the ledger's folder are left. Change the problem's how-to-proceed in both modes to `run git worktree remove --force --force <tree>, then rerun alpha run clean <target> <slug>` with the `--scratch` flag added when `scratch_only`.
  3. Add `--scratch` to `run clean` in `src/alpha/cli.py` (help: `remove only the check trees and scratch, keeping the ledger, reports, heartbeat and agent records; run it between tasks, while no subagent checks a commit`).
  4. Run `uv run pytest tests/integration/test_status_run.py`. Expected: all pass; the existing run-clean tests' expected messages change to the new how-to-proceed.
  5. Add `--scratch` to `CLAUDE.md`'s `run clean` line and R8.11's row in `docs/specification.md`.
  6. Commit by the commit skill.

## Task 5: The free-disk line

`feat(alpha): Show the free disk in status --run`

- Files: change `src/alpha/run_status.py`; test `tests/unit/test_run_status.py`; change `docs/specification.md`.
- Interfaces: produces `Run.free_disk: int | None` and `DISK_FLOOR = 10 * 2**30` in `src/alpha/run_status.py`; produces the status line `Disk: <n> GiB free[, under the 10 GiB floor: run alpha run clean <worktree> <slug> --scratch between tasks]`.
- Steps:
  1. Write `test_R8_11_status_names_the_free_disk_and_the_floor` in `tests/unit/test_run_status.py`: `describe` of a `Run` with `free_disk = int(24.1 * 2**30)` prints `Disk: 24.1 GiB free`; with `int(8.2 * 2**30)`, `Disk: 8.2 GiB free, under the 10 GiB floor: run alpha run clean <worktree> <slug> --scratch between tasks` with the run's worktree and slug; with `None`, `Disk: unknown`. Run `uv run pytest tests/unit/test_run_status.py -k free_disk`. Expected: fails, `Run` has no `free_disk`.
  2. Add `free_disk` to `Run`, set in `find_run` from `shutil.disk_usage(tree).free`, `None` on `OSError`; print the line after `Scratch:` in `describe`. Update every `Run(...)` built in tests.
  3. Run `uv run pytest tests/unit/test_run_status.py tests/integration/test_status_run.py`. Expected: all pass.
  4. Update R8.11's row in `docs/specification.md` with the `Disk:` line.
  5. Commit by the commit skill.

## Task 6: No subagent edits settings

`feat(hooks): Refuse a subagent's edit of settings`

- Files: change `project-files/hooks/guard_paths.py`; test `tests/integration/hooks/test_guard_paths.py`; change `docs/specification.md`.
- Interfaces: produces `settings_path(path: Path) -> bool` in `project-files/hooks/guard_paths.py`: true when the resolved path's last two parts are `.claude` and `settings.json` or `settings.local.json`, or it is `Path.home() / ".claude.json"`.
- Steps:
  1. Write `test_R12_6_a_subagent_never_edits_claude_settings` in `tests/integration/hooks/test_guard_paths.py`: with `agent_id: "a1"`, an `Edit` of `.claude/settings.local.json` adding `"enableAllProjectMcpServers": true` is blocked (exit 2) and stderr names the user's session, MCP approvals and stdin and stdout; so are a `Write` of `.claude/settings.json`, a `MultiEdit` of a check tree's `.claude/settings.local.json` given by a relative path with `cwd` in that tree, and a `Write` of `<HOME>/.claude/settings.json` with `HOME` set to a temp folder; without `agent_id`, or with `agent_id: ""`, the first edit passes as today; a subagent's `Write` of `.mcp.json` passes. Run `uv run pytest tests/integration/hooks/test_guard_paths.py -k subagent`. Expected: fails, the edit passes.
  2. In `main`, right after reading `tool_input` and `file_path` and before `checkout_of`, block when `inp.get("agent_id")` is a non-empty string and `settings_path` holds for `file_path` resolved against `cwd`, with: `A subagent may not change Claude Code's settings (<path>): permissions, MCP approvals and hooks are the user's, set in their own session. Test an MCP server by driving its binary over stdin and stdout, and report what you need instead.`
  3. Run `uv run pytest tests/integration/hooks/test_guard_paths.py`. Expected: all pass.
  4. Update R12.6's row in `docs/specification.md`: the file guard refuses a subagent's edit of the settings files.
  5. Commit by the commit skill.

## Task 7: Run rules for every subagent

`feat(hooks): Give a run's subagents its rules`

- Files: change `project-files/hooks/_common.py`; change `project-files/hooks/subagent_start.py`; test `tests/integration/hooks/test_session_context.py`; change `docs/specification.md`.
- Interfaces: produces `run_rules(root: Path, ledger: Path) -> str` in `project-files/hooks/_common.py`.
- Steps:
  1. Write `test_R12_6_a_runs_subagents_get_its_rules` in `tests/integration/hooks/test_session_context.py`: in a project with `.claude/alpha/notes/2026-12-13-parser/progress.md`, SubagentStart's `additionalContext` starts with the run rules, which name `600000`, `run_in_background`, `Monitor`, `notification`, `<git dir>/alpha/tmp/2026-12-13-parser/` (from `git rev-parse --absolute-git-dir`), `.claude/alpha/notes/2026-12-13-parser/reports/` and `settings`, are under 2,000 characters, and are followed by the text `context_text` gives; with no ledger, the context is `context_text`'s alone. Run `uv run pytest tests/integration/hooks/test_session_context.py -k rules`. Expected: fails, no rules.
  2. Write `run_rules` in `_common.py`: one paragraph headed `alpha run rules (<slug>):` saying long commands get the Bash timeout 600000; never set `run_in_background` or use `Monitor`; a command the harness moved to the background is waited on through its notification and never started again; check trees go in the run's scratch, one per role, `<scratch>/<role>`, with their own build output; reports' detail goes in the reports folder; settings, permissions and MCP approvals are the user's. The scratch from `git rev-parse --absolute-git-dir` run with a timeout, `unknown` on failure.
  3. In `subagent_start.py`, build the context as `run_rules(...) + "\n" + context_text(...)` when `newest_ledger(root)` is not None.
  4. Run `uv run pytest tests/integration/hooks/test_session_context.py`. Expected: all pass.
  5. Update R12.6's row in `docs/specification.md`: SubagentStart gives a run's subagents its rules.
  6. Commit by the commit skill.

## Task 8: Keep both list insertions

`feat(alpha): Merge list lines both sides inserted`

- Files: change `src/alpha/merge.py`; test `tests/unit/test_merge.py`; change `docs/specification.md`.
- Interfaces: produces `_resolve_insertions(text: str) -> tuple[str, bool]` in `src/alpha/merge.py`, the text and whether a conflict hunk is left.
- Steps:
  1. Write `test_R11_2_insertions_at_one_place_keep_both` in `tests/unit/test_merge.py`: `classify("x.toml", 'exclude = [\n  "a",\n]\n', after='exclude = [\n  "a",\n  "target",\n]\n', disk='exclude = [\n  "a",\n  "mine",\n]\n')` is a `merge` whose text is `'exclude = [\n  "a",\n  "mine",\n  "target",\n]\n'`; the same with Markdown `- a`/`- mine`/`- target` and table rows `| a |`; both sides inserting the same `"x",` line give one; `line-length = 100` against `line-length = 88` inserted at one place stays a `conflict` with markers; a `[tool.y]` header block against `[tool.x]` stays a `conflict`; a list line on one side and `line-length = 88` on the other, inserted at one place, stays a `conflict`; with `before` `None` and two different files the result is a `conflict` with markers; a file with one list-insertion hunk and one changed-line hunk is a `conflict` whose text has the list lines resolved and markers only around the changed line. Run `uv run pytest tests/unit/test_merge.py -k insertions`. Expected: fails, the list insertion conflicts.
  2. Write `_resolve_insertions` as the spec's Design for `merge.py` says (marker lines exact, list-line pattern `^\s*$`, `^\s*(["']).*\1,?\s*$`, `^\s*([-*+]|\d+\.)\s`, `^\s*\|`); call it in `classify`'s three-way branch when `merge3` reports a conflict, and return `merge` when nothing is left.
  3. Run `uv run pytest tests/unit/test_merge.py tests/integration/test_update.py`. Expected: all pass.
  4. Update R11.2's row in `docs/specification.md`: list lines both sides inserted at one place merge.
  5. Commit by the commit skill.

## Task 9: Ledger lines, rulings and deltas in the skills

`feat(alpha): Write ledger lines through run record`

- Files: change `skills/execute/SKILL.md`; change `skills/execute/autopilot.md`; change `skills/execute/checkpoints.md`; change `skills/execute/run-needs.md`; change `skills/autopilot/SKILL.md`; test `tests/unit/test_full_track.py`; change `docs/specification.md`.
- Interfaces: consumes `alpha run record` (Task 3), the ruling form and `covers:` (Task 2).
- Steps:
  1. Write in `tests/unit/test_full_track.py`: `test_R8_5_ledger_lines_go_through_run_record` (execute's section 1 says every line after `# Ledger:` is written with `alpha run record` from a quoted heredoc, names `Pre-flight: Task <M> consumes Task <N>'s <name>: match`; `checkpoints.md`, `run-needs.md` and the autopilot skill's section 4 step 1 write their lines with it; `autopilot.md` touches the heartbeat only at a dispatch and a completion); `test_R8_5_rulings_carry_scope_and_cost_class` (section 2 gives `Task <N>: Ruling [<scope> <class>]: <what> — <why> — <cost if wrong>`, `product` and `build`, `none`, `low`, `medium`, `high`, a `product` ruling followed by a `Q<n>` line with `— covers: Task <N> ruling <k>` last; section 6 copies every `Task <N>: Ruling` line; `autopilot.md`'s report ranks `high`, `medium`, `low`; the old "whose cost names a requirement ID" rule is gone from execute and `autopilot.md`); `test_R8_5_deltas_are_recorded_and_applied` (Native step 4 writes `Task <N>: Delta: <spec|plan> <anchor>: "<before>" -> "<after>"` with the `complete` line; section 4 step 1 applies each and searches code, tests and docs for each `<before>`; section 6 copies `Delta` lines). Run `uv run pytest tests/unit/test_full_track.py -k "run_record or scope_and_cost or deltas"`. Expected: fails, the text isn't there.
  2. Edit the five skill files as the spec's Text section says for F6, F7 and F8, keeping each SKILL.md within the 5000 tokens `mise run check:agent-config` (`agnix --strict`) allows: move text to a file beside the skill, as `subagents.md` was, when it doesn't fit; update any existing test in `tests/unit/test_full_track.py` that pinned the removed cost-words rule or the per-line heartbeat touch to the new text.
  3. Run `uv run pytest tests/unit/test_full_track.py tests/unit/test_skills.py` and `mise run check:agent-config`. Expected: all pass, agnix with no error.
  4. Update R8.5, R8.7 and R8.8's rows in `docs/specification.md`.
  5. Commit by the commit skill.

## Task 10: One check tree per role and the disk floor

`feat(alpha): Reuse one check tree per role`

- Files: change `agents/task-reviewer.md`; change `skills/execute/subagents.md`; change `skills/execute/autopilot.md`; change `skills/do/SKILL.md`; change `skills/autopilot/SKILL.md`; test `tests/unit/test_full_track.py`; change `docs/specification.md`.
- Interfaces: consumes `alpha run clean <folder> <slug> --scratch` (Task 4) and the `Disk:` line (Task 5).
- Steps:
  1. Write `test_R8_5_each_role_reuses_one_check_tree` (the reviewer agent, `subagents.md` and `do`'s **Worktrees.** name `<scratch>/review`, `git worktree add --detach` when `git worktree list` doesn't name it, `git checkout -- .`, `git clean -fdq`, `git checkout --force --detach`, a build output never shared by two trees, and the light track's `mktemp` tree kept) and `test_R8_7_the_build_stops_below_the_disk_floor` (`subagents.md` reads the `Disk:` line before each dispatch and runs `alpha run clean` with `--scratch` under the floor; `autopilot.md` writes `Run: interrupted — disk: <n> GiB free`; the autopilot skill's section 3 step 1 doesn't resume a `disk` interruption, tells the user, and doesn't count it toward the three resumes) in `tests/unit/test_full_track.py`. Update `test_R8_5_checks_never_share_a_build_folder` and `test_R8_5_reviewers_never_stash`, which pin a new `mktemp` tree per check in a full-track build, to the new rule. Run `uv run pytest tests/unit/test_full_track.py -k "reuses_one or disk_floor"`. Expected: fails.
  2. Edit the five files as the spec's Text section says for F1 and F3, keeping each SKILL.md within agnix's limit as Task 9 says.
  3. Run `uv run pytest tests/unit/test_full_track.py tests/unit/test_do_skill.py` and `mise run check:agent-config`. Expected: all pass, agnix with no error.
  4. Update R8.5, R8.7, R8.8 and R8.10's rows in `docs/specification.md` where they name the check tree.
  5. Commit by the commit skill.

## Task 11: Short reports, short briefs, re-reviews

`feat(alpha): Keep subagent reports short`

- Files: change `agents/implementer.md`; change `agents/task-reviewer.md`; change `skills/execute/subagents.md`; test `tests/unit/test_full_track.py`; change `docs/specification.md`.
- Interfaces: consumes the run rules (Task 7).
- Steps:
  1. Write in `tests/unit/test_full_track.py`: `test_R8_5_reports_are_short_and_keep_detail_in_a_file` (both agents and `subagents.md`: `at most 25 lines`, `Not checked:`, `<file>:<line> — <problem> — <fix>`, `.claude/alpha/notes/<slug>/reports/task-<N>-<role>-round-<r>.md`, named on the last line; the controller reads it only when the summary doesn't settle a step and records rulings word for word); `test_R8_5_briefs_name_only_the_work` (`subagents.md` says the SubagentStart hook gives the run rules and a brief repeats them only when `alpha status` prints `hooks-off`; the "Every brief you give a subagent says to never set `run_in_background`" sentence is gone); `test_R8_5_a_fix_round_is_re_reviewed_when_it_changes_code` (`subagents.md`: re-review when a fix round changes non-test code or behavior, the controller reads a docs-, comments- or passing-tests-only round's diff and records a Ruling, `Not checked:` items go into the fix round as questions). Run `uv run pytest tests/unit/test_full_track.py -k "reports_are_short or briefs_name or re_reviewed"`. Expected: fails.
  2. Edit the three files as the spec's Text section says for F5, F9 and F10; update existing tests in `tests/unit/test_full_track.py` that pinned the removed brief sentence.
  3. Run `uv run pytest tests/unit/test_full_track.py`. Expected: all pass.
  4. Update R8.5's row in `docs/specification.md`.
  5. Commit by the commit skill.

## Task 12: The builder check and the plan's rules

`feat(alpha): Check concrete claims and timing limits`

- Files: change `skills/brainstorm/SKILL.md`; change `agents/spec-checker.md`; change `skills/plan/SKILL.md`; change `skills/execute/run-needs.md`; test `tests/unit/test_full_track.py`; change `docs/specification.md`.
- Interfaces: none.
- Steps:
  1. Write in `tests/unit/test_full_track.py`: `test_R8_3_the_builder_check_runs_concrete_claims` (step 8's brief and `agents/spec-checker.md` say to run each concrete value an acceptance check claims with the project's existing CLI, data or tests and report each mismatch with the command and its output); `test_R8_4_an_mcp_server_is_tested_over_stdio` (plan step 3: an MCP server's test drives its binary over stdin and stdout or the MCP Inspector's CLI mode, never Claude Code's MCP approval); `test_R8_4_timing_limits_hold_under_load` (step 3: at least 2 s or an event, and the Exceptions row a test over the speed budget adds); `test_R8_4_a_new_component_is_a_run_need` (step 7: a task that adds a component is a `config` line); `test_R8_7_a_new_components_principles_are_asked_before_the_build` (`run-needs.md` step 7: `answers write`, `alpha update . --dry-run`, asks which principles the `isn't in the components of these principles` note names it joins, edits them by hand, then commits). Run `uv run pytest tests/unit/test_full_track.py -k "concrete_claims or over_stdio or under_load or new_component"`. Expected: fails.
  2. Edit the four files as the spec's Text section says for F4's plan line, F11 and F12, keeping each SKILL.md within agnix's limit as Task 9 says.
  3. Run `uv run pytest tests/unit/test_full_track.py tests/unit/test_skills.py` and `mise run check:agent-config`. Expected: all pass, agnix with no error.
  4. Update R8.3, R8.4 and R8.7's rows in `docs/specification.md`.
  5. Commit by the commit skill.

## As built

How the build differs from the tasks above; each line's ruling is in the
build log.

- Task 4: a check tree whose remove fails after git dropped its
  registration gets `delete <tree> by hand, then rerun` instead of the git
  command (approved by the user on 2026-12-14, Q1).
- Task 5: the `Disk:` value is rounded to the nearest tenth, and capped at
  9.9 under the floor so it never reads as 10.0.
- Task 6: the settings guard compares paths case-folded, fails closed when
  a path can't be resolved, and covers a linked home folder.
- Task 8: a quoted list entry merges only with its trailing comma, and a
  conflict hunk the user already committed keeps its markers.
- Task 10: each role runs `git worktree prune` before reusing its check
  tree, reports an unregistered folder instead of deleting it, and the
  disk clean waits until `Running:` names no agent but the orchestrator.
- Task 11: a brief also repeats the run rules when the project's hooks
  have no `run_rules` (an older kit), approved by the user on 2026-12-14 (Q4).
- Task 12: a component a run need adds is bootstrapped before its commit,
  in `run-needs.md` and execute's Native step 3 alike.
