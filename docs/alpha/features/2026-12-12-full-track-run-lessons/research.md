# Full-track run lessons: research

Date: 2026-12-12

The input is the feedback from one autopilot run of alpha 2.9.0 on a Rust
workspace of four crates: 11 tasks, checkpoints after Tasks 3 and 7, about
12 hours, 74 commits, 8 questions, 104 rulings, up to 4 review rounds per
task. Each of its 13 items is checked below against main at 3acea43 (alpha
2.9.1). 2.9.1 changed the dependency log's dates and the CONTRIBUTING note on
diff coverage only (`git log v2.9.0..v2.9.1`: d12c96f, 847cafe), and no
skill, agent or hook the items name, so none of them is fixed already.

## The items against the source

### 1. Contradictions caught only during the build: confirmed

- The builder check's brief asks only for "the questions you would still
  have to guess at" (`skills/brainstorm/SKILL.md:66`); nothing asks the
  checker to run each acceptance check through the Design's own rules, so a
  check that contradicts the Design (F16's goal level against the Design's
  highest failing level) or breaks on an input the Design allows (F13's
  "every move is in a class" on unreachable moves) passes.
- The plan's self-review checks that every requirement has a task whose
  tests prove it (`skills/plan/SKILL.md:107`), not that the test file and
  level the spec's Test column names are the ones a task writes. A spec that
  names one test file while the plan puts the test in another passes both
  reviews.
- The spec template invites `file:line` citations (a bug fix's Design holds
  "the root cause with its `file:line`", `skills/brainstorm/SKILL.md:64`) and
  nothing keeps them out of requirements and acceptance checks, where a moved
  line makes the check wrong.

### 2. Spec deviations hidden in rulings: confirmed

The rule exists: "A ruling that changes what the spec says gets built is
recorded in the spec in section 4 and asked about in the reply"
(`skills/execute/SKILL.md:55`), and in Autopilot such a ruling is a `Q<n>`
line (`skills/execute/autopilot.md:34`). Nothing tells a ruling that
reinterprets or narrows a requirement apart from one that doesn't, and
nothing checks the ledger for it: `read_ledger` reads rulings not at all
(`src/alpha/run_status.py:59`). The four rulings the run hid each name a
requirement, the spec or the owner in their cost or why ("F4 says the exact
count", "open finding for the owner", "the owner may reword").

### 3. Algorithmic risk reached the build unspiked: confirmed

The plan makes a spike only for an unverified fact about an outside tool
(`skills/plan/SKILL.md:49`, "An unverified one makes the first step of the
task that first uses it a spike"). An enumeration with a cap, an invariant
claimed "by construction" or a walk whose cost grows with its input gets
nothing, so the exponential walk, the loop that hit the cap and the panic on
unreachable code were found by reviews and slow tests.

### 4. Review depth: confirmed

The reviewer brief runs `review-change` on the task's diff
(`skills/execute/SKILL.md:70`; `agents/task-reviewer.md:9`); it asks for no
mutation, so a rule whose key branch no test pins passes at 100% branch
coverage. The plan says nothing about where an end-to-end or slow test that
pins a behavior goes (`skills/plan/SKILL.md:49`), so Task 8's bug waited for
Task 10's slow test, and nothing asks a test that loops, waits or runs a
process to have a timeout, so a broken branch hung Task 11's test.

### 5. Test-first slipped: confirmed

Native step 2 says a test step's test is written and run first
(`skills/execute/SKILL.md:66`), but the implementer "reports its commits and
test output" (`skills/execute/SKILL.md:70`, `agents/implementer.md:9`) with
no failing run, and the reviewer has no check of the order, so a slip was
logged afterwards as a ruling. The plan's self-review has no check that a
file a principle says is generated (`generated-from-source`) names its
generator, so Task 7's "by hand" fixtures were built by a throwaway script
instead.

### 6. Plan file lists always short: confirmed

"Map the files first" (`skills/plan/SKILL.md:44`) says nothing about the
lists, exhaustive matches, snapshots and counting tests a new enum variant,
code, kind or role must reach. Each such file then became a "files outside
the plan's list" ruling, since every deviation is a ruling
(`skills/execute/SKILL.md:55`).

### 7. Foreground brief vs background harness: confirmed

The launcher's brief says "Run every command in the foreground, never with
`run_in_background`, `Monitor` or background agents"
(`skills/autopilot/SKILL.md:65`), and execute's Subagents paragraph says the
same for every subagent brief (`skills/execute/SKILL.md:70`); the test
`tests/unit/test_full_track.py::test_R8_7_no_subagent_leaves_background_work`
pins those words. Claude Code 2.1.346 doesn't work that way (the
researcher's report, below):

- A subagent spawned from an interactive session starts in the background;
  the Agent tool offers no `run_in_background` there, and only
  `CLAUDE_CODE_FORK_SUBAGENT=0` or `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`
  lets Claude wait for one
  (<https://code.claude.com/docs/en/sub-agents>, "Which subagents run in the
  background").
- A subagent that stops with work of its own still running sends its parent
  an interim notification ("This agent stopped with background work of its
  own still running … the result below may be interim", or "This agent has
  not reported yet"), and the same task ID notifies again with the real
  report, which replaces it (strings in the 2.1.346 binary; not in the
  public docs).
- A foreground Bash command that reaches its timeout moves to the
  background instead of being killed, and a background subagent's command
  can move after 180 s whatever its timeout; the tool result says so, names
  the task and says not to start a step that needs its result or a second
  copy (<https://code.claude.com/docs/en/tools-reference>, "Foreground
  commands that move to the background"). The Bash timeout 600000 the brief
  asks for doesn't keep a command in the foreground.

So the orchestrator's waits on its subagents and on moved commands are
normal, the launcher's five early notifications were interim ones, and the
brief's rule can't be kept. What can be kept: wait for each report, treat an
interim notification as no report, and never start a step that needs a moved
command's result or a second copy of it.

### 8. `alpha status --run` can't tell slow from stuck: confirmed

`State:` is `live` while the newest of the heartbeat, the ledger, the last
commit and the uncommitted edits is under 20 minutes old
(`src/alpha/run_status.py:101-107`, `STOPPED_AFTER` at line 16). The
heartbeat is touched by hand, by the orchestrator at each dispatch,
completion and ledger line and by subagents before long commands
(`skills/execute/autopilot.md:32`). A reviewer that reads and runs tests for
20 minutes touches none of those, so the run reads `stopped`, and the
launcher's section 1 resumes a stopped run without asking
(`skills/autopilot/SKILL.md:49`), which would send a second resume into a
healthy run. Nothing names the phase or how long the task has run: the
`Current:` line is the first task without a `complete` or `blocked` line
(`src/alpha/run_status.py:131-140`).

What the hooks can see (the researcher's report, below): `PreToolUse` fires
for every tool call a subagent makes, with its `agent_id`, `agent_type` and
its own `cwd`; `SubagentStart` gets `agent_id` and `agent_type`, and
`SubagentStop` the same plus the transcript; nothing fires on a timer
(<https://code.claude.com/docs/en/hooks>, "SubagentStart input",
"SubagentStop input", "PreToolUse"). alpha already runs `guard_bash.py` on
every Bash call (`src/alpha/render/claude_settings.py:62-63`) and
`subagent_start.py` on every start (line 69), which today writes nothing
(`project-files/hooks/subagent_start.py:11-28`). A Python hook costs about
34 ms a call (`guard_bash.py`, five runs, median 34.3 ms).

### 9. Each report arrives twice: partly confirmed

With background tasks on, `SendMessage` to a finished subagent resumes it as
a new run under the same task ID; the tool result only acknowledges the
send, and the run's report comes as a task notification, one channel per run
(<https://code.claude.com/docs/en/sub-agents#resume-subagents>; binary
strings). An agent that reports through its hand-back gets a notification
that points at the message instead of repeating it, and an interim
notification can come first. So the same report isn't delivered twice, but a
parent sees a message, a notification and maybe an interim one per round,
and the briefs give no way to tell which round a report answers: neither the
implementer nor the reviewer is asked to number its rounds
(`skills/execute/SKILL.md:70`).

### 10. Agent rules the run broke: confirmed

- `git stash`: nothing in `agents/task-reviewer.md` or the reviewer brief
  forbids it. A stash is one ref, `refs/stash`, shared by every worktree of
  a repository (`git help worktree`, "refs are shared"), so a stash made in
  a throwaway check tree lands in the user's `git stash list`.
- Temporary files: the check tree goes in `mktemp -d`
  (`skills/do/SKILL.md:92`, `agents/task-reviewer.md:11`) and is removed with
  `git worktree remove --force`, but coverage reports and mutation copies go
  wherever the agent puts them, and nothing removes those. With `rm -rf`
  denied in this user's settings, they stay.
- Build folders: check trees already get their own build output
  (`CARGO_TARGET_DIR=<tree>/target`, since 2.9.0). What is missing is who
  runs the slow and release suites where: a reviewer that runs a release
  suite in a fresh check tree rebuilds everything.

### 11. Diff coverage has no command: refuted, with a gap

Since 2.9.0 a project with the diff-coverage gate gets `mise run
coverage:diff` and a `coverage:diff:<name>` task per gated component
(`src/alpha/render/tooling.py:145-155`, commit 0233dfd, tag v2.9.0), and
2.9.1 says so in CONTRIBUTING.md (847cafe). The gap: the execute skill and
the reviewer brief don't name it, so each implementer and reviewer built its
own `llvm-cov` and `diff-cover` run.

### 12. Ledger format: confirmed

The ledger has `Q<n>:` and `Q<n>: answered` lines
(`src/alpha/run_status.py:21-22`) and no form to amend a question, so a
correction is a free-form line `alpha status --run` lists as a new question
or not at all. The orchestrator writes no code
(`skills/execute/autopilot.md:29`), but it commits the plan, the spec and the
docs itself (sections 4 and 6, rework planning), and those commits have no
ledger form. Rulings have no length rule; mechanical ones (item 6) are most
of the 104.

### 13. Small slips: confirmed

- The commit skill says "Subject Line Rules … Limit to 50 characters"
  (`project-files/skills/commit/SKILL.md:77`), but the hook limits the
  description after the `type(scope):` prefix to 50 (`MAX_DESC`,
  `project-files/hooks/commit_msg.py:30,119`). Its body rule ("Wrap at 72",
  line 85) leaves out the hook's exceptions (URLs, trailers, one-word list
  items, lines 125-131).
- `alpha plan check` accepts a consumed name when the named task's section
  mentions it anywhere (`src/alpha/plan_check.py:174`, `_mentions` over the
  whole section text), its own consumes clause and steps included, so "from
  Task 1" passes when Task 1 only uses what Task 2 makes.
- The self-review's Consistency checks names, signatures and types across
  tasks (`skills/plan/SKILL.md:109`), not the width of a value the spec pins
  (a cap as `u32` in one task and `u64` in another), and the step scan
  (line 108) lets an `Expected:` hold an estimate ("about 75").

## How others solve it

- **Test-first proof.** superpowers, which the full track is adapted from,
  has its implementer report "RED: command run, relevant failing output
  before implementation, and why the failure was expected; GREEN: …"
  ([implementer-prompt.md
  L135-137](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/subagent-driven-development/implementer-prompt.md#L135)),
  and its reviewer takes that evidence as given and is told not to re-run
  the suite ([task-reviewer-prompt.md
  L75-82](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/subagent-driven-development/task-reviewer-prompt.md#L75)).
  Its plan commits test and code together (writing-plans L135). spec-kit's
  tasks template says tests "MUST be written and FAIL before
  implementation" as prose (`templates/tasks-template.md` L182). No workflow
  found checks the order: none commits the test first, and no reviewer runs
  the new tests against the old code. A test-first commit would break this
  repo's `clean-history` (each commit passes the checks), so the check that
  fits is the reviewer running the task's new tests on BASE's code.
- **Mutation in review.** Google's review-time mutation testing makes at
  most one mutant per changed, covered line, shows each survivor as a
  review finding, and found 82% of them productive, at a median of 7
  mutants per change and a few minutes each
  ([arXiv 2102.11378](https://arxiv.org/abs/2102.11378)). superpowers asks
  the test author to "mentally mutate the production code" (wrong branch
  handler, empty return, missing validation;
  [writing-good-tests.md
  L157-169](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/test-driven-development/writing-good-tests.md#L157)).
  Tools scope to a diff: `cargo mutants --in-diff <diff>`
  ([mutants.rs/in-diff](https://mutants.rs/in-diff.html)), Stryker.NET
  `--since:<committish>`, Infection `--git-diff-lines`; mutmut 3.x has no
  diff mode ([docs](https://mutmut.readthedocs.io/en/latest/)), and each
  costs a build and a test run per mutant
  ([mutants.rs/performance](https://mutants.rs/performance.html)). A tool
  per stack would be a new dependency and a run need in every project; a
  reviewer flipping the key branch of each new rule by hand, Google's "one
  mutant per line" cut down to one per rule, needs neither.
- **Spec against design, plan against spec.** superpowers' builder check
  asks only where a builder would guess
  ([builder-check-prompt.md](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/brainstorming/builder-check-prompt.md)),
  as alpha's does. spec-kit's `/analyze` maps each task to requirements and
  flags "Conflicting requirements" and an "untestable acceptance criterion"
  (`templates/commands/analyze.md` L118, L157-171); GSD's plan checker fails
  a plan whose test task doesn't "reference the same test file path"
  ([gsd-plan-checker.md
  L438-478](https://github.com/gsd-build/get-shit-done/blob/bdcaab2c752d9a33a1a1ca9acf3a3c81fb991815/agents/gsd-plan-checker.md)).
  None runs acceptance checks through the design's own rules; the nearest is
  BMAD's "Nothing contradicts … the architecture"
  ([validate-checks.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/5b9138e610fb5f9d16e302b4be3f5f031f440864/skills/method/bmad-agent-po/references/validate-checks.md)).
- **Spikes.** Every source makes a spike optional or on request:
  superpowers offers one in brainstorming
  ([SKILL.md L216-222](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/brainstorming/SKILL.md#L216)),
  GSD's `/gsd:spike` orders feasibility questions "by risk — most likely to
  kill the idea runs first", BMAD's spike ticket has a time box and an exit
  threshold, and XP's spike "stop[s] … as soon as it answers that question"
  ([James Shore](https://www.jamesshore.com/v2/books/aoad1/spike_solutions)).
  None names algorithmic triggers; alpha's plan already turns an unverified
  outside fact into a spike step, and the same shape fits a cap, an
  invariant "by construction" or a growing walk.

## Options

| Item | Options | Picked |
|---|---|---|
| 2 | A skill rule only; a rule plus a flag in `alpha status --run`; a ledger field for severity | Rule plus flag: the flag is mechanical and the launcher already asks from `status --run` |
| 7 | Keep the foreground rule and fight the harness; describe the harness as it is | Describe it: the rule can't be kept (`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS` is the user's setting, not alpha's) |
| 8 | Orchestrator writes phase lines in the ledger; hooks record running agents and touch the heartbeat | Hooks: mechanical, no extra ledger noise, works when the orchestrator forgets |
| 10 | A scratch folder in the checkout's notes; one in the system temp folder; one in the checkout's git dir | Git dir: a check tree in `.claude/alpha/notes/` can be collected by a test runner whose default globs don't skip `.claude/` (vitest), and the system temp folder (`$TMPDIR`) can differ between processes; every runner skips `.git` |
| 12 | Severity field on rulings; mechanical follow-ons off the ruling list | Follow-ons on the `complete` line; the cost `none` already ranks rulings |
