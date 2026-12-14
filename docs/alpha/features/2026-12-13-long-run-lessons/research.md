# Long-run lessons: research

Date: 2026-12-13

The input is the findings of one autopilot run that built milestone 7 of
the `mental` repo on alpha 2.10.0: 15 tasks, 59 commits, 148 rulings, 4
checkpoint and final reviews, about 16.5 hours. It ranks 11 improvements
and one minor one. Each is checked below against main at 610002d (alpha
2.11.0). 2.11.0 changed how a session asks to update a project behind the
plugin (`git log --oneline` from 285a95d to 610002d: session-start,
`update-branch`, the update skill) and none of the skills, agents, hooks or
CLI commands these items name, so none is fixed already. Item 11's
principles note already exists (since 2.9.0, 31b7983) and worked as
designed in the run; its other parts are open.

## The items against the source

### 1. Scratch grows without bound: confirmed

- A reviewer makes a new check tree for each check, with its own build
  output: `mktemp -d "<scratch>/check-XXXXXX"`, `CARGO_TARGET_DIR=<tree>/target`
  (`agents/task-reviewer.md:11`, `skills/execute/subagents.md:31`,
  `skills/do/SKILL.md:92`). In the run that made 16 trees of 0.7 to 2.3 GB.
- The only thing that removes scratch is `alpha run clean`
  (`src/alpha/run_status.py:366`), which also deletes the ledger, so it
  runs only when the run is over. `rm -rf` is denied by the user's
  settings, so no agent could reclaim space mid-run.
- `alpha status --run` prints `Scratch: <path>/` and nothing about its size
  or the free disk (`src/alpha/run_status.py`, `describe`).

### 2. A subagent can write Claude Code's settings: confirmed

- `guard_paths.py` judges an edit of `.claude/settings.json` or
  `.claude/settings.local.json` only for `disableAllHooks` and alpha's hook
  entries (`project-files/hooks/guard_paths.py:87`, `:145`); an
  `enableAllProjectMcpServers` written by any session passes. Shell writes
  to both files are already blocked for every session
  (`project-files/hooks/_common.py`, `SHELL_WIRING`;
  `project-files/hooks/guard_bash.py:633`).
- The hook reads neither `agent_id` nor `agent_type`; `guard_bash.py:795`,
  `post_edit.py:39` and `stop_checks.py:1011` do.
- The user's own session must keep editing `settings.local.json`:
  `skills/execute/run-needs.md` step 6 adds a permission rule there with the
  Edit tool.

### 3. Long reports wear out the orchestrator's context: confirmed

- `agents/implementer.md` and `agents/task-reviewer.md` set the first line
  of a report and nothing about its length; `subagents.md` asks for the
  failing runs, the mutation results and the findings, all inline.

### 4. "Rulings for the user" is imprecise and never clears: confirmed

- `read_ledger` lists a ruling whose cost clause matches `_SPEC_COST`
  (a requirement ID, "spec", "owner", "the user") until a later `Q<n>`
  line quotes its what in double quotes (`src/alpha/run_status.py:31`,
  `:74`, `:96`). A ruling that changes product behavior without those
  words is never listed; one covered by a question that doesn't quote it
  word for word is listed forever.
- The report's "costliest first, at most ten" (`skills/execute/autopilot.md:45`)
  has no field to sort on.

### 5. Spec and plan drift piles up until section 4: confirmed

- Section 4 step 1 says "Bring the spec and the plan in line with what was
  built" (`skills/execute/SKILL.md:80`) and nothing records, task by task,
  which text changed; the orchestrator rebuilt it from rulings and code at
  the end.
- `alpha plan check` reads only the plan (`src/alpha/plan_check.py`); the
  proposed `--built` grep of Interfaces signatures in the code would compare
  prose like `view(steps, config)` with code like
  `fn view(steps: &[Step], config: &Config)`, which no text match settles.

### 6. The ledger has no timestamps: confirmed

- Every ledger line is written by hand; nothing stamps a time, and the
  orchestrator touches the heartbeat with each line
  (`skills/execute/autopilot.md:32`). The `StopFailure` hook appends
  `Run: interrupted — …` with no time (`project-files/hooks/stop_failure.py`).

### 7. Run-wide rules live in the launcher's prose: confirmed

- The Bash timeout, `run_in_background`, `Monitor` and notification rules
  are written in the launcher's brief (`skills/autopilot/SKILL.md`, section
  2) and `subagents.md` says every brief repeats them.
- `subagent_start.py` already sends each subagent alpha's context
  (`_common.context_text`, 2,457 characters in this repo, measured with the
  hook) and records it when a ledger exists.

### 8. When to re-review a fix round is ambiguous: confirmed

- `subagents.md` says "Send the findings back to the same implementer;
  after five fix rounds, rule on what is still open" (`:36`) and doesn't
  say whether the reviewer sees each fix round.

### 9. A spec's concrete numbers aren't run before approval: confirmed

- The builder check runs each acceptance check through the Design's rules
  (`skills/brainstorm/SKILL.md:62`), not against the project's real data
  or CLI.

### 10. Timing limits in plans are too tight: confirmed

- The plan skill says "A test that loops, waits or runs a process has a
  time limit" (`skills/plan/SKILL.md:49`) and names no floor, so a plan
  wrote 300 ms. No step lists the speed-budget Exceptions rows a slow test
  will need.

### 11. A component run need is met by hand: partly open

- The note naming the project's own principles a new component isn't in,
  and Autopilot's `decision` question for it, exist
  (`skills/execute/SKILL.md` Native step 3, `skills/execute/autopilot.md`).
  What's open: the question reaches the user only at the end, after 15
  tasks built on the provisional choice. The plan skill's Run needs has a
  `config` kind (`skills/plan/SKILL.md:53`) that is asked at the approval,
  but doesn't say a new component is one.
- `merge3` (`src/alpha/merge.py:23`) is `git merge-file --diff3`: two
  insertions at the same point, alpha's line beside the user's in an
  exclude list, conflict, though keeping both is the merge every such
  case wants.
- The dependencies proposal placing tooling rows at the end of the user's
  region is a rendering choice of `docs/alpha/dependencies.md`'s proposal.

### Minor: commit-msg round trips

The commit skill already states both limits the hook checks (F17 of the
2026-12-12 run lessons); the hook's message names the fix. Two rejections
in 59 commits cost two retries.

## How others do it

### Keeping the orchestrator's context lean

- Anthropic's multi-agent research system has subagents "store their work
  in external systems, then pass lightweight references back to the
  coordinator", which "reduces token overhead from copying large outputs
  through conversation history"
  (<https://www.anthropic.com/engineering/multi-agent-research-system>).
- Anthropic's context-engineering post: a subagent "returns only a
  condensed, distilled summary of its work (often 1,000-2,000 tokens)", and
  warns that "overly aggressive compaction can result in the loss of subtle
  but critical context"
  (<https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents>).
- Claude Code's subagent docs: "Running many subagents that each return
  detailed results can consume significant context"; no output cap exists
  (<https://code.claude.com/docs/en/sub-agents>).
- superpowers' subagent-driven-development (commit 522986d) has the
  implementer write its full report to `task-N-report.md` and return "ONLY
  (under 15 lines — the detail lives in the report file)"
  (`skills/subagent-driven-development/implementer-prompt.md:130-148`); its
  commit 4298eac credits file hand-offs and the ledger with cutting two
  evals' cost from $16.07 to about $13.5 and $20.98 to $14.99. Its reviewer
  isn't line-capped but returns "no preamble, no process narration".
- OpenHands condenses old events with an LLM summary; SWE-agent replaces
  old tool output with "(n lines omitted)"; Aider's architect sees the
  editor's work as one line (sources in the researcher's report: docs.openhands.dev,
  `sweagent/agent/history_processors.py:85-108`, `aider/coders/architect_coder.py`).

What it rules out: an uncapped inline report. What a cap costs: detail the
orchestrator needs must be read from the file, which superpowers found
workable.

### Ledgers

- superpowers' `progress.md` has prescribed line shapes, no timestamps and
  no validation (`references/fix-loop.md:53`). OpenHands events are typed
  models with an `id` and a `timestamp`
  (`openhands-sdk/openhands/sdk/event/base.py:21-34`). Anthropic's
  long-running harness chose JSON for its feature list because "the model is
  less likely to inappropriately change or overwrite JSON files"
  (<https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents>).

A CLI that validates and stamps each line sits between free text and a
typed store: the ledger stays a readable text file the resume logic
already parses.

### Build output across check trees

- Two worktrees sharing one `CARGO_TARGET_DIR` run stale code: tested with
  cargo 1.100.1, worktree B printed worktree A's output with no rebuild,
  because Cargo hashes paths relative to the workspace root and judges
  freshness by mtime (cargo `src/compiler/fingerprint/mod.rs:237-240`,
  `:303-306`). Concurrent builds wait on one `target/.cargo-lock`.
- uv: sharing `UV_PROJECT_ENVIRONMENT` across projects overwrites the
  environment, "only recommended for use for a single project in CI or
  Docker images" (<https://docs.astral.sh/uv/concepts/projects/config/>).
- One tree reused with `git checkout --detach <sha>`: tested, it rebuilt
  only the changed crate and ran the new code, since git writes only the
  files that differ, with new mtimes. cargo-mutants reuses one copy for
  every mutant the same way (`book/src/how-it-works.md:14-15`) and warns
  that "Rust `target` directories can commonly be 2GB or more"
  (`book/src/parallelism.md:39`).
- Free disk: `shutil.disk_usage` reports it correctly at once. Size: a walk
  of a 56 GB, 110,259-file target took 2.1 s warm and 4.4 s cold with
  `du -sk`, about 20 µs a file, and APFS clones are counted twice, so a
  walk overstates uv and pnpm trees.

So: one check tree per role, moved between commits, each with its own
build output, bounds the scratch to one target per role; a shared target
is ruled out.

### Hooks and settings

- PreToolUse input carries `agent_id` and `agent_type` when a subagent
  calls the tool; `agent_type` is also set in a main session started with
  `--agent`, so `agent_id` is the one to test (Claude Code 2.1.69
  changelog; <https://code.claude.com/docs/en/hooks>, common input fields).
  In-process teammates carry `agent_id` too.
- `enableAllProjectMcpServers`, `enabledMcpjsonServers` and
  `disabledMcpjsonServers` are honored in any settings file; Claude Code
  writes the first to `settings.local.json` when the user approves, and
  since 2.1.211 a session in a worktree reads and writes `settings.local.json`
  at the main checkout's root, and settings files are reloaded mid-session
  (<https://code.claude.com/docs/en/settings>, settings reference). A
  subagent's write there is the user's own approval in effect.
- SubagentStart's `additionalContext` is added before the subagent's first
  prompt; above 10,000 characters it is saved to a file with a 2,000-character
  preview (<https://code.claude.com/docs/en/hooks>, SubagentStart and common
  output).
- An MCP stdio server is tested without Claude Code by newline-delimited
  JSON-RPC on stdin and stdout, or `npx @modelcontextprotocol/inspector --cli
  <server> --method tools/list`
  (<https://modelcontextprotocol.io/docs/tools/inspector>; MCP spec
  2025-06-18, basic/transports, stdio).

## Options

1. **Text only.** Every item as a rule in the skills and agents. Cheapest;
   leaves the failures prose already didn't prevent: a ruling's reach
   judged from words, no time on any line, no sanctioned way to free disk,
   a subagent's settings write caught by nobody.
2. **Text, plus the few checks a rule can't hold** (recommended): one
   check tree per role and capped reports as text; a CLI command that
   validates, stamps and numbers ledger lines; a typed ruling scope and
   cost class `alpha status --run` reads; a `--scratch` mode for
   `alpha run clean` and a free-disk line; the subagent settings guard; run
   rules injected by SubagentStart; adjacent insertions merged. Each code
   change is small and sits in code that exists.
3. **Every proposal as written.** Adds a generated `rules.md` with
   permission rules parsed from settings, `plan check --built` grepping
   signatures, per-task durations in status, five ruling tags, and
   `update --component` asking principles. The signature grep can't match
   prose to code; the rest adds code nobody's failure needs.
