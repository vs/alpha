# Long-run lessons

Date: 2026-12-13
Status: approved by the user on 2026-12-13 (in advance, by standing instruction)
Serves: R8.3, R8.4, R8.5, R8.7, R8.8, R8.11, R11.2 and R12.6 in docs/specification.md
Research: research.md · Plan: plan.md

## Why

One autopilot run of alpha 2.10.0 (15 tasks, 16.5 hours, 148 rulings)
filled the disk with check trees no agent could remove, let a subagent
approve an MCP server in the user's settings, compacted the orchestrator
on long reports, listed the wrong rulings for the user, and left the spec
and plan drift and the time of each step to be rebuilt at the end. Each
item is checked against 2.11.0 in `research.md`; this change fixes them
where they start, so the next long run stays within its disk, its rights
and its context, and its record says what happened when.

## Requirements

| ID | Requirement | Acceptance check | Test |
|---|---|---|---|
| F1 | In a full-track build each role checks commits in one check tree it reuses, with its own build output; no tree per check or per mutation, and no build output shared by two trees. | Given `agents/task-reviewer.md`, `skills/execute/subagents.md` and `do`'s section 3 **Worktrees.**, then a full-track build's reviewer checks every commit in one tree, `<scratch>/review`, made with `git worktree add --detach` when `git worktree list` doesn't name it (each reviewer is fresh, and `run clean --scratch` may have removed it) and otherwise moved to each commit with `git checkout -- .` and `git clean -fdq` (undoing mutations and removing untracked files, but not the ignored `target`/`.venv`), then `git checkout --force --detach <sha>`; any other agent that checks a commit alone does the same in `<scratch>/<role>`; each says a build output is never shared by two trees, since Cargo would run the other tree's stale code; the light track keeps its `mktemp` tree per check, removed when the check ends. | `tests/unit/test_full_track.py::test_R8_5_each_role_reuses_one_check_tree` (unit) |
| F2 | `alpha run clean <folder> <slug> --scratch` frees a running build's scratch and keeps its record. | Given a worktree holding `.claude/alpha/notes/<slug>/progress.md`, `.claude/alpha/notes/<slug>/reports/r.md`, the heartbeat, `.claude/alpha/notes/agents/a1` and a check tree registered under `<git dir>/alpha/tmp/<slug>/review`, when `alpha run clean <folder> <slug> --scratch` runs, then `git worktree list` no longer names the check tree, `<git dir>/alpha/tmp/<slug>/` is gone, the ledger, the report, the heartbeat and `agents/a1` stay, it prints each path it removed and exits 0; a check tree it can't remove is named on stderr with how to proceed, never a command that would delete the ledger, and it exits 1: while `git worktree list` still names it, `git worktree remove --force --force <tree>`, and once git dropped it but its files stayed, that git dropped its registration, why, and to fix that and delete the tree by hand (approved by the user on 2026-12-14); either way then the same command with `--scratch`; without `--scratch` it behaves as today. | `tests/integration/test_status_run.py::test_R8_11_run_clean_scratch_keeps_the_record` (integration) |
| F3 | `alpha status --run` shows the free disk and says when it is under the floor; the build stops dispatching below it. | Given a run whose worktree's filesystem has 24.1 GiB free, then `alpha status --run` prints `Disk: 24.1 GiB free`; with 8.2 GiB free, `Disk: 8.2 GiB free, under the 10 GiB floor: run alpha run clean <worktree> <slug> --scratch between tasks`. Given execute's `subagents.md` and `autopilot.md`, then before each dispatch the controller reads that line, and under the floor runs `alpha run clean … --scratch` while no subagent runs, and when still under writes `Run: interrupted — disk: <n> GiB free` and hands back; given the autopilot skill's section 3 step 1, then a run interrupted at `disk` is not resumed: the launcher tells the user how much is free and that `/alpha:autopilot` resumes once they free space, and it doesn't count toward the three resumes. | `tests/unit/test_run_status.py::test_R8_11_status_names_the_free_disk_and_the_floor` (unit); `tests/unit/test_full_track.py::test_R8_7_the_build_stops_below_the_disk_floor` (unit) |
| F4 | No subagent edits Claude Code's settings, in any checkout or the user's own. | Given a PreToolUse input with a non-empty `agent_id` and an `Edit`, `Write` or `MultiEdit` of `.claude/settings.json` or `.claude/settings.local.json` in any checkout (the main one, a run's worktree or a check tree), or of the user's `~/.claude/settings.json`, `~/.claude/settings.local.json` or `~/.claude.json`, then `guard_paths.py` blocks it with a message saying only the user's session changes settings (permissions, MCP approvals, hooks), that an MCP server is tested by driving its binary over stdin and stdout, and to report the need instead; the same edit with no `agent_id` is judged as today. Given the plan skill's step 3, then a test of an MCP server drives the server's binary over stdin and stdout (or the MCP Inspector's CLI mode), never through Claude Code's MCP approval. | `tests/integration/hooks/test_guard_paths.py::test_R12_6_a_subagent_never_edits_claude_settings` (integration); `tests/unit/test_full_track.py::test_R8_4_an_mcp_server_is_tested_over_stdio` (unit) |
| F5 | Implementers and task reviewers hand back a short report and keep the detail in a file. | Given `agents/implementer.md`, `agents/task-reviewer.md` and `subagents.md`, then in a full-track build a report is at most 25 lines: the work and round, the verdict or status, the commits, the tests red then green as counts, each finding as `<file>:<line> — <problem> — <fix>`, a `Not checked:` line, and each ruling in the ledger's form; the full detail (failing runs, the mutation table, a docs checklist) goes to `.claude/alpha/notes/<slug>/reports/task-<N>-<role>-round-<r>.md`, `<role>` `implementer` or `reviewer` (a checkpoint's or the final review's fix implementer writes `checkpoint-<N>-implementer-round-<r>.md` or `final-implementer-round-<r>.md`; the principles reviewer's report is its review record, unchanged), named on the report's last line; the controller reads that file only when the summary doesn't settle a step, and records the report's rulings word for word. | `tests/unit/test_full_track.py::test_R8_5_reports_are_short_and_keep_detail_in_a_file` (unit) |
| F6 | `alpha run record` writes every ledger line: it checks the line's form, stamps the time, numbers rulings and moves the heartbeat. | Given a ledger for `<slug>`, when `alpha run record <folder> <slug>` reads `Task 3: Ruling [build low]: one parse error — the spec doesn't name two — a rename` as one line from stdin (a quoted heredoc, so no quoting breaks the line) at 10:22 UTC on 2026-12-13 with one earlier Task 3 ruling, then the ledger's last line is `2026-12-13T10:22Z Task 3: Ruling 2 [build low]: one parse error — the spec doesn't name two — a rename`, it prints that line, the heartbeat's modification time is now and its text unchanged, and it exits 0. A line of no known form, a ruling with no `[<scope> <class>]` tag, a scope other than `product` or `build`, a class other than `none`, `low`, `medium` or `high`, fewer than three ` — ` parts, or a number already given; a `Q<n>:` question without `— provisional:` and `— affects:`; and a `Delta` without its `"<before>" -> "<after>"` are refused with the expected form, nothing written, exit 1; so is empty input or more than one line; with no ledger it says where it looked and that a ledger starts with its `# Ledger: <plan path>` line, exit 1; with several ledgers matching it names them and asks for the full folder name, exit 1. Given `alpha status --run`, execute section 1's resume rules and the `StopFailure` hook's check for an earlier interruption, then a stamped line reads as the same line unstamped (a ledger whose stamped last `Run:` line is `Run: interrupted` gets no second one). Given the `StopFailure` hook, then its `Run: interrupted — …` line carries the same stamp. Given execute's section 1, then a pre-flight line is `Pre-flight: Task <M> consumes Task <N>'s <name>: match` (or `mismatch — <how>`) or `Pre-flight: no shared interfaces`; given section 6, then the build log copies every `Task <N>: Ruling` line, numbered or not. Given the execute and autopilot skills, then every ledger line after the first is written with `alpha run record`, and the orchestrator no longer touches the heartbeat with each line. | `tests/integration/test_status_run.py::test_R8_11_run_record_stamps_numbers_and_beats` (integration); `tests/unit/test_run_status.py::test_R8_11_run_record_refuses_a_line_of_no_known_form` (unit); `tests/unit/test_run_status.py::test_R8_11_stamped_lines_read_as_unstamped` (unit); `tests/integration/hooks/test_stop_failure.py::test_R8_7_the_stop_line_is_stamped` (integration); `tests/unit/test_full_track.py::test_R8_5_ledger_lines_go_through_run_record` (unit) |
| F7 | A ruling states its reach and cost class; the user sees every product ruling no question covers, costliest first. | Given the execute skill, then a ruling is `Task <N>: Ruling [<scope> <class>]: <what> — <why> — <cost if wrong>`, scope `product` when it changes what the product does or shows its users or what the spec says (an API field, a CLI form, an output, a stored format), else `build`, class `none` only when nothing is at stake; every `product` ruling is followed in the same step by a `Q<n>` line whose last clause, `— covers: Task <N> ruling <k>`, after any `— alternatives:` or `— spec before: … — after: …`, names it (one question may cover several, comma-separated). Given a ledger with `Task 3: Ruling 1 [product high]: exit_code goes in structuredContent — …`, `Task 4: Ruling 1 [product low]: …`, `Task 4: Ruling 2 [build high]: …`, then `alpha status --run` prints `Rulings for the user: 2`, the Task 3 line first; after `Q2: Task 3: confirmation: … — provisional: … — affects: … — covers: Task 3 ruling 1, Task 4 ruling 1` it prints none; a `Q<n> amended:` line covers as a `Q<n>:` line does; an untagged ruling is never listed. Given the Autopilot report, then its at most ten rulings are the non-`none` ones, `high` first, then `medium`, then `low`. | `tests/unit/test_run_status.py::test_R8_11_product_rulings_are_listed_until_covered` (unit); `tests/unit/test_full_track.py::test_R8_5_rulings_carry_scope_and_cost_class` (unit) |
| F8 | Each task records how its build changed the spec's and the plan's text, and section 4 applies those deltas and the stale references they leave. | Given the execute skill, then a task whose build differs from a line of the spec or the plan writes, with its `complete` line, one `Task <N>: Delta: <spec\|plan> <anchor>: "<before>" -> "<after>"` per change, `<anchor>` a requirement ID, `Task <M> Interfaces` or a section heading; section 4 step 1 applies each delta, then searches the code, tests and docs for each `<before>` text and updates each stale reference it finds (code and tests through an implementer in Subagents and Autopilot) before the review; the build log copies the Delta lines. | `tests/unit/test_full_track.py::test_R8_5_deltas_are_recorded_and_applied` (unit) |
| F9 | Every subagent of a run gets the run's rules from the SubagentStart hook, and briefs name only the work. | Given a checkout with `.claude/alpha/notes/<slug>/progress.md`, when `subagent_start.py` runs, then its `additionalContext` starts with the run rules, then alpha's context, so a context over Claude Code's 10,000-character cap still shows the rules in its 2,000-character preview; the rules, under 2,000 characters, are: the Bash timeout 600000 for a long command, never `run_in_background` or `Monitor`, a command the harness moved to the background is waited on through its notification and never started again, the run's scratch `<git dir>/alpha/tmp/<slug>/` with its check tree per role, the report folder `.claude/alpha/notes/<slug>/reports/`, and that settings changes are the user's; with no ledger, no run rules. Given `subagents.md`, then a brief names the work, its round and its inputs, and repeats the run rules only when `alpha status` prints `hooks-off` or the project's `.claude/alpha/hooks/_common.py`, checked once before the first dispatch, has no `run_rules` (hooks from an older kit; approved by the user on 2026-12-14). | `tests/integration/hooks/test_session_context.py::test_R12_6_a_runs_subagents_get_its_rules` (integration); `tests/unit/test_full_track.py::test_R8_5_briefs_name_only_the_work` (unit) |
| F10 | The rule for re-reviewing a fix round is stated. | Given `subagents.md`, then after a fix round the task reviewer reviews again when the round changed non-test code or behavior; when it changed only docs, comments or tests that already passed, the controller reads the diff itself and records a Ruling; and each item of the reviewer's `Not checked:` line goes into the next fix round as a question for the implementer. | `tests/unit/test_full_track.py::test_R8_5_a_fix_round_is_re_reviewed_when_it_changes_code` (unit) |
| F11 | The builder check runs a spec's concrete claims against the project before approval. | Given the brainstorm skill's step 8 brief and `agents/spec-checker.md`, then the checker also runs each concrete value an acceptance check claims (a step number, a level, a count, an output) with the project's existing CLI, data or tests where they can show it, and reports each mismatch with the command and its output. | `tests/unit/test_full_track.py::test_R8_3_the_builder_check_runs_concrete_claims` (unit) |
| F12 | Plans give timing tests limits that hold under load, list the speed-budget exceptions they expect, and ask about a new component up front. | Given the plan skill, then step 3 says a test's time limit holds under the full check run on a loaded machine (at least 2 s) or the test waits on an event rather than a sleep, and when CONTRIBUTING.md holds a test speed budget, the task with a test expected over it names the Exceptions row it adds; and step 7 says a task that adds a component is a `config` line naming the component, asked at the approval; given `run-needs.md` step 7, then meeting that line runs `answers write`, then `alpha update . --dry-run`, and asks the user which of the principles its `isn't in the components of these principles` note names the component joins, adds it to those by hand, then commits the update, before any task. | `tests/unit/test_full_track.py::test_R8_4_timing_limits_hold_under_load` (unit); `tests/unit/test_full_track.py::test_R8_4_a_new_component_is_a_run_need` (unit); `tests/unit/test_full_track.py::test_R8_7_a_new_components_principles_are_asked_before_the_build` (unit) |
| F13 | An update merges two insertions of list lines at the same place by keeping both. | Given a base `exclude = [\n  "a",\n]\n`, the user's file adding `"mine",` after `"a",` and alpha's render adding `"target",` there, when `classify` merges them against that base, then the result holds `"a",`, `"mine",` and `"target",` in that order, with no conflict markers, and is a `merge`; the same with Markdown list items or table rows. Each of these still conflicts with its markers: a hunk where either side inserted any other line (`line-length = 100` against `line-length = 88`, a `[tool.y]` header), a hunk where either side changed or removed a base line, and the whole file when there is no base (`classify`'s path for a file alpha didn't render before); in a file with both kinds, the list insertions resolve and the rest keep their markers. | `tests/unit/test_merge.py::test_R11_2_insertions_at_one_place_keep_both` (unit) |

## Design

Most of the change is skill and agent text, pinned by tests that read it
(`tests/unit/test_full_track.py`), as every full-track rule is. The code
changes are in `src/alpha/run_status.py` and `src/alpha/cli.py`
(`run record`, `run clean --scratch`, the `Disk:` line, ruling scopes),
`src/alpha/merge.py`, and three hooks.

### Data shape

A ledger line is `[<stamp> ]<form>`, `<stamp>` `YYYY-MM-DDTHH:MMZ` (UTC,
to the minute), optional so ledgers written before this change and the
build log's list items (`- <line>`) still read. The forms `alpha run record`
accepts, each as a prefix after the stamp:

| Form | Checked beyond its prefix |
|---|---|
| `Task <N>: complete (…)` | none |
| `Task <N>: Ruling [<scope> <class>]: <what> — <why> — <cost>` | scope `product`/`build`, class `none`/`low`/`medium`/`high`, at least three ` — ` parts, no number given; record inserts `<k>`, one more than the task's last ruling: `Task <N>: Ruling <k> [<scope> <class>]: …` |
| `Task <N>: Delta: <spec\|plan> <anchor>: "<before>" -> "<after>"` | the quoted pair |
| `Task <N>: blocked — <why>` | the ` — ` after `blocked`, which status reads the reason from |
| `Task <N>: denied`, `Task <N>: paused`, `Task <N>: orchestrator fix` | none |
| `Q<n>: <task>: <kind>: <question> — provisional: … — affects: …[ — alternatives: … \| — spec before: … — after: …][ — covers: …]` | `— provisional:` and `— affects:` |
| `Q<n> amended: …`, `Q<n>: answered — … — kept\|rework` | none |
| `Checkpoint after Task <N>:`, `Checkpoint review after Task <N>: complete`, `Final:`, `Pre-flight:` (`Pre-flight: Task <M> consumes Task <N>'s <name>: match`, `… mismatch — <how>` or `Pre-flight: no shared interfaces`), `Run need: added` | none |
| `Run: interrupted[ — <step>]`, `Run: resumed` | the whole line: nothing but a space and `— <step>` follows `interrupted`, and nothing follows `resumed`, so status reads each |

`<N>` is a task number or `R<m>`. The `# Ledger:` first line is written
by hand when the ledger is made, as today.

`Ledger.spec_rulings` becomes `user_rulings: list[str]`: each `product`
ruling (`Ruling <k> [product <class>]`) not named by a `covers:` clause of
any `Q<n>:` or `Q<n> amended:` line (`Task <N> ruling <k>`, comma-separated),
sorted `high`, `medium`, `low`, `none`, ledger order within a class. The
`_SPEC_COST` regex and the quote matching go (`subtract-first`); an
untagged ruling from an older ledger is never listed.

### `src/alpha/run_status.py` and the CLI

- A shared `_STAMP = r"(?:\d{4}-\d\d-\d\dT\d\d:\d\dZ )?"` goes after the
  `^(?:- )?` of every line regex, so every reader takes stamped and
  unstamped lines alike.
- `record_line(target, slug, line, now) -> str` finds the ledger as
  `clean_run` does (`_one_ledger`), validates the form (a `RunError`
  naming the expected form), numbers a ruling, appends `<stamp> <line>\n`,
  sets the heartbeat's modification time when the file exists (never
  writing it, as the hooks' `beat` does) and returns the line. CLI:
  `alpha run record <folder> <slug>`, the line read from stdin (one line;
  empty input or a second line is refused), printing the stored line,
  exit 1 with the message on stderr on a `RunError`. Stdin, so a skill
  passes the line in a quoted heredoc and an apostrophe or a backtick in a
  ruling needs no escaping.
- `_ledgers`' no-ledger message adds that a ledger is
  `.claude/alpha/notes/<slug>/progress.md`, its first line `# Ledger: <plan
  path>`, and `_one_ledger`'s several-match message says "the full folder
  name of the run", not "of the one to clean", since `record` shares it.
- `clean_run(target, slug, scratch_only=False)`: with `scratch_only`, only
  the check trees under the run's scratch and the scratch folder; the
  ledger's folder, its reports, the heartbeat and agent records stay. CLI:
  `alpha run clean <folder> <slug> [--scratch]`. Its how-to-proceed for a
  tree it can't remove becomes `git worktree remove --force --force
  <tree>` while `git worktree list` still names the tree, else (git 2.54
  drops a tree it fails to delete) that git dropped its registration, why
  its files stayed, and to fix that and delete the tree by hand; then the
  same command with the same flags, so a mid-run retry never deletes the
  ledger.
- `Run` gains `free_disk: int | None`, `shutil.disk_usage(worktree).free`
  (None on `OSError`); `describe` prints `Disk: <n> GiB free` with one
  decimal, adding `, under the 10 GiB floor: run alpha run clean
  <worktree> <slug> --scratch between tasks` below `DISK_FLOOR = 10 *
  2**30`, and `Disk: unknown` for None. No scratch size: a walk costs
  seconds on a large tree and APFS clones count twice (research.md).

### The hooks

- `guard_paths.py`: right after reading the input, before it looks for an
  alpha checkout, an input with a non-empty string `agent_id` whose
  resolved path ends in `.claude/settings.json` or
  `.claude/settings.local.json` (in any folder), or is `~/.claude.json`,
  is blocked with F4's message. Committed `settings.json` too: a task that
  needs a permission, a hook or an MCP approval there is a Run need the
  user's session meets. `agent_id`, not
  `agent_type`, since a main session started with `--agent` carries a
  type too. `.mcp.json` stays writable: it declares servers, which a task
  may ship; approving them lives in the settings files.
- `subagent_start.py`: when `newest_ledger(root)` finds a ledger, the
  `additionalContext` is the run rules from a new
  `_common.run_rules(root, ledger)` followed by `context_text(...)`, rules
  first so Claude Code's 2,000-character preview of an oversized context
  still holds them, with the scratch from `git
  rev-parse --absolute-git-dir` and the ledger's folder name (`unknown`
  when git can't say). The rules text is about 1,200 characters.
- `stop_failure.py`: its `Run: interrupted — …` line gets the stamp, written
  in place (the hooks can't import `alpha`), and `already_interrupted`
  strips an optional stamp before it looks for `Run:` lines.

### Text

- `agents/task-reviewer.md`, `agents/implementer.md`: the reused check
  tree (F1), the short report and the report file (F5).
- `skills/execute/subagents.md`: the reused tree (F1), the disk check
  before each dispatch (F3), the report and its file (F5), briefs naming
  only the work (F9), the re-review rule (F10).
- `skills/execute/SKILL.md`: section 1 creates the ledger and records every
  later line with `alpha run record` (F6), and names the pre-flight line's
  form (F6); section 2's ruling form, scope,
  class and `covers:` replace the cost-words rule (F7); Native step 4 the
  Delta lines (F8); section 4 step 1 applies them and searches for stale
  references (F8); section 6's build log copies Delta lines (F8) and every `Task <N>:
  Ruling` line, numbered or not (F7).
- `skills/execute/autopilot.md`: the heartbeat backstop narrows to
  dispatch and completion (F6), the disk stop (F3), the report's ranking by
  class (F7), the four-stops paragraph's forms, `covers:` last (F7).
- `skills/execute/checkpoints.md` and `run-needs.md`: their ledger lines
  through `alpha run record` (F6); `run-needs.md` step 7 asks which
  principles a new component joins (F12).
- `skills/autopilot/SKILL.md`: section 3 step 1's `disk` interruption (F3),
  section 4 step 1's `answered` lines through `alpha run record` (F6).
- `skills/do/SKILL.md` **Worktrees.**: the full-track tree per role (F1).
- `skills/brainstorm/SKILL.md` step 8 and `agents/spec-checker.md` (F11).
- `skills/plan/SKILL.md` steps 3 and 7 (F4, F12).

### `src/alpha/merge.py`

`merge3` is unchanged, its three labels defined once for it and the
markers. In `classify`'s three-way branch (a `before` exists), when
`merge3` reports a conflict and the user's file holds no
`<<<<<<< yours` line (a conflict an earlier update left and the user
committed stays theirs to resolve), a new pure function
`_resolve_insertions(text) -> tuple[str, bool]` walks the hunks between
the exact marker lines `<<<<<<< yours`, `||||||| before`, `=======` and
`>>>>>>> alpha`. A hunk whose `before` part is empty, whose every line
on both sides is a list line (blank; one quoted string with no quote of
its kind inside and a trailing comma, so a quoted key and
value such as `"model": "opus",` is not one; a Markdown list item `-`,
`*`, `+` or `1.`; or a table row starting `|`) and that isn't all blank
becomes the yours block, then alpha's block, whole; any other hunk
keeps its markers. Two identical insertions never reach it: git merges
them. It returns the text and whether a hunk is left, which decides
`merge` or `conflict`. Not on the no-base path (`merge3("", disk, after)`), where git
makes the whole file one empty-base hunk. Only list lines, since two
inserted keys (`line-length = 100`, `line-length = 88`) kept side by side
are invalid TOML, and a block split line by line loses its header's body.

### Failure paths

- `run record` with no ledger, an ambiguous slug, or a bad line: exit 1,
  nothing written, the message naming the fix.
- `run clean --scratch` can't remove a tree: named with how to proceed,
  exit 1, the rest removed, the ledger untouched.
- The disk floor reached mid-task: the check is before each dispatch, so a
  task in progress finishes or fails on its own; the next dispatch stops.
- A run whose plugin updates mid-run: untagged rulings are no longer
  listed, and unstamped lines still read.

### Docs (`docs-with-code`)

Each task updates the rows of `docs/specification.md` that describe what it
changes, in the same commit: R8.3 (F11), R8.4 (F4, F12), R8.5 (F1, F5 to
F10), R8.7 and R8.8 (F3, F6), R8.11 (F2, F3, F6, F7), R11.2 (F13), R12.6
(F4, F9), and the Design's CLI list, `CLAUDE.md`'s dev commands (`run
record`, `run clean --scratch`) and `README.md` where they list the run
commands.

## Decisions

All calls below are Claude's, made without the user by their standing
instruction for this run (record each choice with its reason).

- Approach: text plus the few checks a rule can't hold (research.md,
  option 2), over text only, which leaves the failures prose didn't
  prevent, and every proposal as written, whose signature grep can't match
  prose to code.
- One check tree per role instead of one shared target: a target shared by
  two trees runs stale code (research.md, tested).
- Reports go in the ledger's folder, not the scratch, so `run clean
  --scratch` never deletes one the controller may still need.
- `Disk:` shows only free space, with a 10 GiB floor: the decision needs
  only that; a size walk costs seconds and overcounts clones.
- A disk stop is `Run: interrupted — disk`, not `blocked`: it isn't a
  task's fault, and the launcher hands it to the user instead of resuming.
- Two ruling scopes, `product` and `build`, instead of five tags: status
  needs only "for the user or not"; four cost classes make the report's
  ranking mechanical.
- Rulings get numbers from `run record`, and questions name them in
  `covers:`, replacing quote matching, which failed when one question
  covered several rulings.
- The stamp is a line prefix to the minute in UTC, so every reader strips
  one optional group; the build log keeps the stamps.
- No per-task durations in status: the stamped lines in the ledger and
  build log answer when each step ran.
- `.mcp.json` isn't guarded: it declares servers a task may ship;
  approvals live in the settings files. Both project settings files and
  the user's own are guarded for subagents, the committed one too: a
  permission or hook a subagent adds there outlives the run.
- `run record` reads its line from stdin, so no quoting breaks a ruling.
- The principles reviewer's report stays its review record: it can't
  write files, and its findings already live in a git note.
- A new component's principles are asked when its `config` run need is
  met, the one point where `update --dry-run`'s note can name them.
- Adjacent insertions merge only when every line is a list line, and
  never without a base, after the builder check showed two inserted keys
  and a split header block.
- Run rules in the SubagentStart hook, not a generated `rules.md` with
  parsed permissions: the hook already sends context, and denials are
  reported as they happen.
- The launcher's brief to the orchestrator keeps its rules: the
  orchestrator can start before the ledger exists.
- Drift as Delta lines, no `plan check --built`.
- Item 11: a new component becomes a `config` run need asked at the
  approval, instead of `update --component` asking; adjacent insertions
  merge in every three-way merge.

## Out of scope

- The dependencies proposal's row placement (item 11): a rendering
  change of `docs/alpha/dependencies.md` with no failure beyond a hand
  move.
- `alpha commit --check-msg` (minor): the commit skill states the limits
  and the hook names the fix.
- Per-task durations in `alpha status --run`, a scratch size line, and
  denied commands parsed from the permission settings.
