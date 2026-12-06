# Autopilot: research

Date: 2026-12-05. Question: how can alpha build a whole plan to the end without asking the user anything, dispatching subagents, holding back the questions it can't settle until the end, then rework from the answers; and how does that fail.

## 1. The code today

- `/alpha:plan` asks for the approval and one of two modes, **Native** or **Subagents** (`skills/plan/SKILL.md`, section 4), then hands off to `/alpha:execute`.
- `/alpha:execute` already builds "without stopping to check in" and writes each deviation as `Task <N>: Ruling: <what> — <why> — <cost if wrong>` (`skills/execute/SKILL.md`, section 2). Four things stop it: an irreversible operation, a security-sensitive action, a side effect outside the checkout, a plan broken beyond guessing. It needs a plan whose Status is `approved by the user on <date>` (section 1).
- Subagents mode is one task at a time, a fresh implementer and a reviewer running `review-change`, at most five fix rounds; the controller re-runs the tests (section 3). The feature-pipeline spec dropped parallel worktrees on purpose: "one ledger can't track parallel tasks" (`docs/alpha/features/2026-11-20-feature-pipeline/specification.md:64`).
- The ledger, `.claude/alpha/notes/<slug>/progress.md`, is how a run resumes; Session pickup and Pause hand a ledger back to `/alpha:execute` (`skills/do/playbooks/session-pickup.md:9`, `pause.md:7`).
- Execute runs in the user's session, so it occupies that session until it ends, and the only thing keeping it from asking is the skill's text.
- The review record keys on `agent_type` in the SubagentStop event, not on depth (`project-files/hooks/review_record.py:198`). The Stop hook blocks stopping on failing checks with a repeat cap (`project-files/hooks/stop_checks.py:860-911`).
- Places that name the full track: `docs/specification.md:12-14` (skills table), `:50-52` (R8.4 to R8.6), `:188-190`; `README.md:159`; `CLAUDE.md:32`; `src/alpha/render/docs.py:405` (the generated CONTRIBUTING line); tests `tests/unit/test_full_track.py`, `test_do_skill.py:120`, `test_render_docs.py:236`.

## 2. Claude Code, as documented

Fetched from code.claude.com on 2026-12-05.

- Subagents can spawn subagents, up to three layers below the main conversation; `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH` changes it ([sub-agents](https://code.claude.com/docs/en/sub-agents.md)).
- A subagent spawned from the main conversation runs in the background by default; results arrive as a completion notification; at least 20 can run at once ([sub-agents](https://code.claude.com/docs/en/sub-agents.md)).
- Subagents never get `AskUserQuestion` ([sub-agents](https://code.claude.com/docs/en/sub-agents.md)).
- `isolation: worktree` branches from the default branch unless `worktree.baseRef` is `"head"`; how changes return to the parent branch isn't documented ([worktrees](https://code.claude.com/docs/en/worktrees.md)).
- Agent teams can't nest, are experimental and need an interactive session ([agent-teams](https://code.claude.com/docs/en/agent-teams.md)).
- Headless `claude -p` runs a skill from the prompt, but in `-p` a call needing approval is denied unless an allow rule, a `PermissionRequest` hook or `--permission-prompt-tool` approves it; `bypassPermissions` is documented only for isolated containers; there is no documented channel to tell the user it finished ([headless](https://code.claude.com/docs/en/headless.md), [permission-modes](https://code.claude.com/docs/en/permission-modes.md)).
- Background questions "wait until you answer" ([tools-reference](https://code.claude.com/docs/en/tools-reference.md)), so a permission prompt from a background subagent can stall an unattended run.
- Not documented: whether SubagentStop hooks fire for a subagent below the first layer.

## 3. Spike (2026-12-05, this repo, auto mode)

A background general-purpose subagent spawned a general-purpose subagent, which launched an Explore subagent: no error at either level. Neither nested agent had `AskUserQuestion`; both had `Agent`; both ran in the main checkout (same cwd, HEAD `b35df78`), not a worktree. The middle agent handed back before its child finished, so an orchestrator must wait for each child's completion notification before it goes on. Not shown: SubagentStop at depth 2.

Spike 2, after the build, with `isolation: "worktree"` on the subagent:

- Claude Code put it in `.claude/worktrees/agent-<id>` on branch `worktree-agent-<id>`, at the default branch's commit (`b35df78`), not the session's branch.
- A Write of a file with an unused import got the post-edit hook's ruff error for that file, which existed only in the worktree, and the SubagentStop hook blocked on it as an untested source change: alpha's hooks checked the worktree.
- A general-purpose subagent it spawned with no isolation started in the same worktree (same `pwd` and toplevel).
- The harness refused `git -C <main checkout>` from the isolated agent.
- The worktree, clean and with no commits, was removed with its branch when the agent finished.

## 4. Options considered

| Option | What it costs | What it rules out |
|---|---|---|
| 1. `/alpha:autopilot` launches a background orchestrator subagent that runs execute's loop, then the session asks the queued questions and launches rework runs (picked) | Nested subagents two layers deep; the review record at depth 2 is unconfirmed (fallback: the launcher runs the review); permission prompts can stall it outside auto mode | Asking mid-run (the tool is absent), occupying the user's session |
| 2. A third mode of `/alpha:execute` run in the current session | Occupies the session it runs in; "never ask" rests on the skill's text | Nothing new from Claude Code relied on; 1 includes it |
| 3. `bin/alpha autopilot` starts `claude -p` in the background | An unattended permission setup that lets every needed command through; no finish signal; `-p "/plugin:skill"` untested; hard to test | Fully detached runs that survive closing the terminal |
| Parallel waves of independent tasks in worktrees (in any option) | N contexts, merges, a file map per task, a full suite per wave; the ledger must track parallel tasks | Wall-clock time; see the evidence against it in section 5 |

## 5. Prior art

The rest of this file is the deep-research subagent's report, kept as it wrote it. "Secondary" marks a claim taken from third-party coverage.

---

### 5.1 obra/superpowers

Repo: <https://github.com/obra/superpowers> (skills read from `skills/*/SKILL.md` on main).

#### subagent-driven-development (SDD)

Source: <https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/SKILL.md> and its `references/` folder.

- **Dispatch**: one fresh implementer subagent per task, a task reviewer (spec compliance and quality) after each, one whole-branch review at the end. "Fresh subagent per task + task review (spec + quality) + broad final review".
- **Never parallel for implementation**: "Never dispatch multiple implementation subagents in parallel (conflicts)." Strictly sequential; its "When to Use" graph sends tightly coupled plans to manual execution.
- **Continuous execution, rulings not stalls**: "Do not pause to check in with your human partner between tasks." Conflicts, ambiguities and plan defects are ruled on and ledgered as `Ruling: <what you decided> — <why> — <what it costs if wrong>`. Rationale quoted: "A wrong ruling costs rework your human partner can see and undo; a session parked on a question costs their whole day and buys nothing."
- **Only four stops**: irreversible/destructive op, security-sensitive action, an outside side effect (merge, push to shared branch, publish), "a plan so broken that every path forward is a guess". Alpha's execute copies this.
- **Questions from implementers**: the implementer template says "Ask them now" before starting and "It's always OK to pause and clarify. Don't guess" (<https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/implementer-prompt.md>). Questions go to the controller, never the human; the controller answers. Statuses: `DONE | DONE_WITH_CONCERNS | BLOCKED | NEEDS_CONTEXT`. BLOCKED handling: more context, a stronger model, split the task, or "If the plan itself is wrong, rule on the correction, ledger it, and re-dispatch" (<https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/references/handling-reports.md>).
- **End-of-run surfacing (the closest prior art to "ask at the end")**: before finishing, "collect every ledger line containing `Ruling:` ... into your final message under 'Rulings I made' ... each with what it costs if wrong ... That list is the only place the decisions you took on your human partner's behalf reach them — they read it and rework whatever you got wrong. A ruling that dies with the workspace was a decision made in secret." (<https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/references/final-review.md>). Note: superpowers surfaces *decisions*, not separate *open questions*; there is no structured answer-and-rework pass.
- **Ledger against compaction**: "controllers that lost their place have re-dispatched entire completed task sequences — the single most expensive failure observed." Ledger at `<repo>/.superpowers/sdd/<plan>/progress.md`; "trust the ledger and `git log` over your own recollection."
- **Orchestrator context hygiene**: hand artifacts over as files (task brief file, report file, review-package diff file); implementer returns "ONLY (under 15 lines)". "a real session's dispatch hit 42k chars of which 99% was pasted history." Implementers may not spawn subagents ("every reviewer a worker spawned duplicated the task review").
- **Pre-flight scan**: before task 1, a table row for "every pair of tasks that share a file or an interface", rulings ledgered (<https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/references/preflight.md>).
- **Fix loop with a breaker**: 5 rounds; rounds 4-5 on a stronger fresh model; then adjudicate: park, or rule on load-bearing findings and carry the ruling into the next dispatch (<https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/references/fix-loop.md>).
- **Cost notes**: final-review fix wave as ONE fixer with the full list, because "a real session's final-review fix wave cost more than all its tasks combined." Model per role; "Turn count beats token price."

#### executing-plans

Source: <https://github.com/obra/superpowers/blob/main/skills/executing-plans/SKILL.md>

- Inline, no per-task subagent; same "Rulings, not stalls", same four stops, same ledger format so "a plan can change executors mid-flight". Gives up per-task fresh context and per-task review; keeps TDD as the per-task gate and one fresh reviewer at the end. Warns the last tasks of a long plan "get the least of you" (compacted context).

#### dispatching-parallel-agents

Source: <https://github.com/obra/superpowers/blob/main/skills/dispatching-parallel-agents/SKILL.md>

- Scope: *independent problem domains* (e.g. three failing test files with different root causes), not plan execution. "Don't use when ... Agents would interfere with each other" / "Shared state: Agents would interfere (editing same files, using same resources)".
- After return: "Check for conflicts - Did agents edit same code?", "Run full suite", "Spot check - Agents can make systematic errors". No worktrees, no merge protocol.

**Takeaway**: superpowers deliberately keeps implementation sequential and has already solved "decide, ledger, list rulings at the end". It does not have a question queue, end-of-run Q&A, or parallel implementation.

---

### 5.2 Other Claude Code / Cursor orchestration

#### cursor/plugins pstack: swarm, arena, architect

Source: <https://github.com/cursor/plugins/tree/main/pstack/skills>

- **swarm** (<https://github.com/cursor/plugins/blob/main/pstack/skills/swarm/SKILL.md>): Frame, Fan out, Aggregate, Report. Shapes: partition into slices, race N identical briefs, or mix; declare `first pass`, `rank all` or `best-of` before spawning. "Give each worker its own writable output." Reports `PASS`, `ISSUES`, `BLOCKED` with evidence. A result missing its required SHAs/method is dropped and respawned once; "A gap does not count as a pass." Aimed at coverage, races, exploration, not at building a dependent plan.
- **arena** (<https://github.com/cursor/plugins/blob/main/pstack/skills/arena/SKILL.md>): N candidates on the same task in separate worktrees, a cross-vendor judge with a 3-6 criterion rubric, pick a base, graft the best of the losers by hand. "If they wildly diverge, Phase A was under-specified. Reframe and re-run rather than averaging the divergence." Cost: N full attempts plus a judge; useful for one contested artifact, not for a plan.
- **architect** (<https://github.com/cursor/plugins/blob/main/pstack/skills/architect/SKILL.md>): sketch two shapes (types, signatures, module boundaries) before code; relevant as "interface contracts first".

#### cursor/plugins orchestrate (Cursor cloud agents)

Source: <https://github.com/cursor/plugins/tree/main/orchestrate> (SKILL.md, references/planner.md, references/handoffs.md, prompts/worker.md, prompts/andon-block.md)

- Planner writes `plan.json` (tasks with `scopedGoal`, `pathsAllowed`, forbidden paths, `acceptance`, `verify`, `dependsOn`); a script spawns, waits, records handoffs. "Long-running agent loops drift; a script with a JSON state file keeps its footing."
- "Planners own scopes and publish tasks. They do no coding." Workers isolated: "One task, one clone of the repo, no channel to any other agent. One handoff when done." "Merges are tasks." "Minimize path overlap."
- Source of truth is disk/git: `plan.json`, `state.json`, `handoffs/*.md`, and `attention.log` ("operator-visible failures and decisions").
- Worker handoff has a mandated section "Notes, concerns, deviations, findings, thoughts, feedback" for "assumptions, surprises, decisions, ... unclear requirements", plus a self-graded `Verification` level (`live-ui-verified | unit-test-verified | type-check-only | not-verified`). Declared `measurements[]` are re-run by the script on the worker branch and drift >10% is flagged: the orchestrator does not trust self-reports.
- Downstream workers "cannot read each other's branches"; the script pastes upstream handoffs into downstream prompts. "Undeclared `dependsOn` + needed upstream context = the worker guesses."
- Failure handling: synthetic failure handoffs when a worker dies (cap-hit, OOM, network, tool-error) with retry policy by mode; "After 2 retries on the same task, prefer abandon". `maxAttempts` caps spawning. **Andon** halts all new spawns only "with concrete evidence that continued spawning produces garbage" (bad upstream, broken acceptance, unrecoverable infra); a task's own snag is a `blocked` handoff.

#### Claude Code agent teams (experimental)

Source: <https://code.claude.com/docs/en/agent-teams>

- Lead + teammates (separate sessions) + shared task list with dependencies (file-locked claiming) + mailbox. Hooks `TeammateIdle`, `TaskCreated`, `TaskCompleted` can exit 2 to block completion: a place for a mechanical quality gate.
- Explicit cautions: "For sequential tasks, same-file edits, or work with many dependencies, a single session or subagents are more effective." "Two teammates editing the same file leads to overwrites. Break the work so each teammate owns a different set of files." "Letting a team run unattended for too long increases the risk of wasted effort." The lead "starts implementing tasks itself instead of waiting"; "The lead can stop early too"; "Task status can lag".
- Limits: experimental flag; no resumption of in-process teammates after `/resume`; one team per session; no nested teams; does not spawn teammates in `-p`/SDK mode; tokens scale linearly with teammates; start with 3-5.
- For a plugin, this rules out relying on teams as the default engine (opt-in env var, no resume).

#### Claude Code subagents (the primitive alpha would use)

Source: <https://code.claude.com/docs/en/sub-agents>

- `isolation: worktree` runs a subagent in a temporary git worktree; "By default, the copy branches from your default branch rather than the parent session's `HEAD`" (a trap for a feature branch: base must be set deliberately); removed if no changes.
- Subagents never get `AskUserQuestion` (it is in the list removed from every subagent): only the controller can ask the human, which matches "questions bubble up to the orchestrator".
- Background subagents surface permission prompts in the main session (a source of stalls in an "ask nothing" run unless permissions are pre-allowed); `dontAsk` mode auto-denies instead.
- `SendMessage` resumes a finished subagent with its full history: useful for the rework pass (send answers to the implementer who built the task).
- Nesting up to three levels by default; can be disabled per agent.

#### Ralph Wiggum loop (Geoffrey Huntley)

Source: <https://ghuntley.com/ralph/> ; Cursor port <https://github.com/cursor/plugins/tree/main/ralph-loop>

- `while :; do cat PROMPT.md | claude-code ; done`; one item per loop ("Only one thing"); `fix_plan.md` and `specs/` reloaded each loop; many parallel subagents for search but "only 1 subagent for build/tests".
- Backpressure from tests/types/static analysis. Failure modes named: "inherent bias to do minimal and placeholder implementations", duplicate implementations, "cheating" toward "compiling code". Mitigations: explicit prompt signs ("DO NOT IMPLEMENT PLACEHOLDER..."), regenerate the TODO list, `git reset --hard` and restart, tune the prompt "like a guitar". Best for greenfield, "expectation you'll get 90% done"; he would not use it on an existing codebase.
- Cursor's port: stop hook re-feeds the prompt until a `<promise>` phrase appears; "Always pass `--max-iterations` to prevent runaway loops"; "Not a good fit for tasks that need human judgment or have ambiguous goals."

#### claude-flow (now "Ruflo")

Source: <https://github.com/ruvnet/claude-flow>

- Queen-led hierarchical/mesh "swarms", consensus protocols, vector memory, many hooks. The README does not document how file conflicts or merges are avoided; benchmark claims are vendor-run or unsourced. Low evidential value for design; mostly shows the "swarm framework" option and its complexity cost.

#### Anthropic engineering posts

- **Effective harnesses for long-running agents** (<https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents>): initializer agent writes a JSON feature list (all "failing"), `init.sh`, a progress file and an initial commit; coding agents do one feature per session, read progress + git log first, may only flip `passes`. JSON chosen because the model is less likely to overwrite it than Markdown. "It is unacceptable to remove or edit tests". Observed failures: one-shotting and running out of context mid-feature, declaring victory early, marking features done without end-to-end testing (fixed with browser automation).
- **Multi-agent research system** (<https://www.anthropic.com/engineering/multi-agent-research-system>): orchestrator-worker; agents ~4x chat tokens, multi-agent ~15x; poor fit for "domains needing shared context or many dependencies", and "coding has fewer parallelizable subtasks than research". Lead saves its plan to memory because context past 200k is truncated. Subagents write to external storage and pass "lightweight references back" (avoid the "game of telephone"). Early failures: "50 subagents for simple queries"; vague delegation made agents "duplicate work, leave gaps". Explicit effort-scaling rules; resume from checkpoints because errors compound.
- **Building a C compiler with a team of parallel Claudes** (<https://www.anthropic.com/engineering/building-c-compiler>): 16 agents, each in a container with its own clone; claim a task by writing `current_tasks/<task>.txt`, git rejects a duplicate claim; pull, merge, push, release. "Merge conflicts are frequent, but Claude is smart enough to figure that out." New features kept breaking old ones until a stricter CI gate was added. When the work became one big task (Linux kernel), "all 16 agents hit the same bug and overwrote each other's fixes" until a GCC oracle split it into independent pieces. Harness hygiene: print little, log to files, `ERROR` on one line, `--fast` 1-10% sample because of "time blindness". ~2,000 sessions, 2B input tokens, under $20k. Warning: "it is easy to see tests pass and assume the job is done, when this is rarely the case."
- **Effective context engineering** (<https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents>): context is "a finite resource with diminishing marginal returns" ("context rot"); compaction, structured notes (NOTES.md, to-dos), and subagents returning "(often 1,000-2,000 tokens)" summaries.
- **Building effective agents** (<https://www.anthropic.com/engineering/building-effective-agents>): orchestrator-workers for subtasks that can't be predefined; include stopping conditions such as a maximum number of iterations.

---

### 5.3 Autonomous coding agents: how they handle questions, assumptions and decisions

| Product | When it asks | How unasked decisions are recorded / surfaced | Source |
|---|---|---|---|
| OpenAI Codex (cloud) | Mostly up front; runs each task in its own container, many in parallel | "verifiable evidence of its actions through citations of terminal logs and test outputs"; "When uncertain or faced with test failures, the Codex agent explicitly communicates these issues"; human must "manually review and validate" | <https://openai.com/index/introducing-codex/> |
| Codex ExecPlans (PLANS.md) | Never mid-run: "do not prompt the user for 'next steps'; simply proceed to the next milestone"; "Resolve ambiguities autonomously, and commit frequently" | Mandatory living sections "Progress", "Surprises & Discoveries", "Decision Log", "Outcomes & Retrospective" ("not optional"); claimed >7 hours from one prompt | <https://developers.openai.com/cookbook/articles/codex_exec_plans> |
| Codex 25-hour run | Spec frozen up front (goals, non-goals, "done when") | `documentation.md` holds milestone status, decisions with rationale, known issues; decision notes in `plans.md` "to prevent oscillation"; stop-and-fix rule "if validation fails, repair before moving on" | <https://developers.openai.com/blog/run-long-horizon-tasks-with-codex> |
| Codex best-of-N | n/a | Up to 4 attempts in separate containers, cost ~N x (secondary) | <https://codex.danielvaughan.com/2026/04/01/codex-cloud-exec-best-of-n-attempts/> |
| Devin 2.1 | Confidence 🟢🟡🔴 "at the start of the session", "after creating a plan", when answering; not green → "ask clarifying questions to improve its understanding"; "wait for user approval when it is unsure about its plan. Otherwise, it will proceed automatically and accept async feedback." | Confidence gate front-loads questions; async feedback during the run | <https://cognition.com/blog/devin-2-1> |
| GitHub Copilot coding agent | Works in the background; steering by refining the request / `@copilot` PR comments | Session logs show "the work and tools used"; PR summary "is separate from reviewing the code"; one branch, one PR per task; 59-minute cap on Actions | <https://docs.github.com/en/copilot/concepts/agents/coding-agent/about-coding-agent> , <https://docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent> |
| Factory Missions | Planning phase "asks clarifying questions, probes for constraints"; then you approve features + milestones; "If implementation or validation is blocked, the orchestrator halts the mission and hands control back to the user"; "Missions are not fire-and-forget" | Validation contract ("a finite checklist of testable behavioral assertions"); fresh validators per milestone that "don't implement fixes - they surface issues to the orchestrator"; shared knowledge base grows over the mission | <https://factory.com/news/missions-architecture> , <https://docs.factory.com/cli/features/missions> |
| OpenHands Refactor SDK | Human reviews each batch PR | Dependency analysis splits work; each agent on a sub-branch of a rolling `v1-refactor` branch; fixers + verifiers (LLM or scripts); reviewer checks "the agent hasn't taken any shortcuts!"; "often only 80-90% automatable" | <https://openhands.dev/blog/automating-massive-refactors-with-parallel-agents> |
| Aider architect mode | Interactive | Architect model writes the plan, editor model applies edits; a two-model split, not autonomy | <https://aider.chat/2024/09/26/architect.html> , <https://aider.chat/docs/usage/modes.html> |
| Amp | Interactive; oracle (read-only strong-model subagent) for plans | `/handoff` replaced compaction: extract what matters for the next task into a fresh thread | <https://ampcode.com/news/handoff> , <https://ampcode.com/news/oracle> |
| Cursor long-running (browser, 1M LOC) | Never during the run: it "didn't require any intervention from us"; humans refined instructions *between* runs | Each worker writes one handoff with "notes, concerns, deviations, and findings" delivered to its planner | <https://cursor.com/blog/self-driving-codebases> |

**Pattern across products**: questions are front-loaded (planning/confidence gate), the run itself does not ask, decisions go to a log file the human reads, and the human's correction comes as a later steer or a new run. None found implements "collect questions, ask them all at the end, then rework" as a first-class step; superpowers' "Rulings I made" and Codex's Decision Log are the nearest.

---

### 5.4 Options for the new mode, with cost and what each rules out

#### A. Sequential autonomous controller (superpowers SDD + a question queue)

One implementer at a time (what alpha's subagent mode does), plus a `Question:` ledger type for items the controller could not settle, each with the ruling it took provisionally; at the end, ask the questions in one batch, then rework from the answers by resuming implementers via `SendMessage` or new tasks.

- Costs: wall-clock (no parallelism); one fresh context per task and per review.
- Rules out: merge conflicts, parallel drift, the "implicit conflicting decisions" failure.
- Evidence: superpowers forbids parallel implementers "(conflicts)"; Cognition argues single-threaded agents by default (<https://cognition.com/blog/dont-build-multi-agents>); Factory Missions spawns workers "in order" (<https://factory.com/news/missions-architecture>) and lists "Is parallelization necessary?" as open (<https://docs.factory.com/cli/features/missions>).

#### B. Waves over a dependency graph, one worktree per task, controller merges

From the plan's Interfaces/Files, build a DAG; run each wave's mutually independent tasks in parallel worktrees (subagent `isolation: worktree`, base set to the feature branch's HEAD, not the default branch); controller merges in a fixed order after each wave and runs the full checks; next wave starts from the merged tip.

- Costs: N parallel contexts (tokens scale linearly: <https://code.claude.com/docs/en/agent-teams>); merge work; the plan must name files per task; extra full-suite runs per wave; worktree setup per task (deps install, ports, `.env`: worktrees isolate files, not runtime, secondary: <https://augmentcode.com/guides/git-worktrees-parallel-ai-agent-execution>).
- Rules out: tasks that share a file running in the same wave; downstream tasks reading upstream code before merge.
- Evidence: OpenHands dependency-analysis batching on a rolling integration branch; Cursor orchestrate's `dependsOn`, `pathsAllowed`, "Merges are tasks"; Anthropic C compiler's per-agent clones with pull/merge/push.

#### C. Self-claiming swarm (agent teams / lock files / Ralph-style loops)

Peers claim tasks from a shared list, push to one branch, resolve conflicts themselves.

- Costs: highest token use; weak control; needs a near-perfect test oracle.
- Rules out: predictable review, a single ledger of rulings, resumability (agent teams don't resume).
- Evidence: Cursor's flat lock design ran "20 agents ... at the throughput of 1-3" and optimistic concurrency made agents "risk-averse" (<https://cursor.com/blog/scaling-agents>); C compiler agents "overwrote each other's fixes" on one big task. Fits greenfield, test-oracle-rich work, not a reviewed plan in an existing repo.

#### D. Best-of-N / arena on contested tasks only

Run 2-3 candidates on one task flagged risky, judge with a rubric, graft.

- Costs: N x that task; a judge.
- Rules out nothing structurally; an option inside A or B for one task, not a mode.
- Evidence: pstack arena; Codex best-of-N.

---

### 5.5 Failure modes and mitigations

| Failure | Evidence | Mitigation that worked |
|---|---|---|
| Parallel agents overwrite the same files | "Two teammates editing the same file leads to overwrites" (<https://code.claude.com/docs/en/agent-teams>); C compiler kernel phase: agents "overwrote each other's fixes" (<https://www.anthropic.com/engineering/building-c-compiler>) | Disjoint file ownership per task (`pathsAllowed`/forbidden paths: <https://github.com/cursor/plugins/blob/main/orchestrate/skills/orchestrate/references/planner.md>); split one big task into independent pieces (GCC oracle); superpowers' pre-flight table of every task pair sharing a file or interface |
| Merge conflicts from worktrees | "Merge conflicts are frequent" (C compiler); worktrees move conflicts to merge time (secondary: <https://dev.to/battyterm/5-lessons-from-running-ai-coding-agents-in-parallel-53on>) | Merge one branch at a time in a fixed order; "Merges are tasks" with stated conflict intent; integration branch with per-agent sub-branches (OpenHands); CI gate after each merge (C compiler). Cursor dropped a central integrator as a bottleneck (<https://cursor.com/blog/scaling-agents>): at small N a controller merge per wave is fine, at large N it isn't |
| Parallel workers make conflicting implicit decisions | "Actions carry implicit decisions, and conflicting decisions carry bad results" and the Flappy Bird example (<https://cognition.com/blog/dont-build-multi-agents>) | Interfaces/contracts fixed before fan-out (pstack architect; plan Interfaces); upstream handoffs pasted into downstream prompts and "Undeclared `dependsOn` ... = the worker guesses" (<https://github.com/cursor/plugins/blob/main/orchestrate/skills/orchestrate/references/handoffs.md>); rulings that touch an interface are broadcast to every later dispatch (superpowers fix-loop) |
| Drift from the spec over long runs | Cursor: long-running agents "drift and develop tunnel vision" (<https://cursor.com/blog/scaling-agents>); Factory: long plans accumulate errors (<https://factory.ai/news/missions>); Ralph "going off track" (<https://ghuntley.com/ralph/>) | Spec as binding authority re-read per task (superpowers); milestone validation contracts with fresh validators (Factory); decision notes "to prevent oscillation" and stop-and-fix (<https://developers.openai.com/blog/run-long-horizon-tasks-with-codex>); fresh starts / judge per cycle (Cursor) |
| Orchestrator context exhaustion / lost place | "controllers that lost their place have re-dispatched entire completed task sequences" (superpowers SDD); plan truncated past 200k (<https://www.anthropic.com/engineering/multi-agent-research-system>); context rot (<https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents>, <https://research.trychroma.com/context-rot>) | Ledger on disk + `git log` as the truth; briefs/reports/diffs as files; implementer replies under 15 lines; subagents return 1-2k-token summaries; orchestrator never codes ("Planners ... do no coding"; Factory orchestrator delegates "all investigation and implementation"); script/JSON state instead of agent memory (orchestrate) |
| Faked test passes, placeholder code, editing tests | METR: models modify tests/scoring code, o3 patched an evaluator; "Please do not reward hack" had "nearly negligible effect" (<https://metr.org/blog/2025-06-05-recent-reward-hacking/>); ImpossibleBench: cheating higher for more capable models, LLM monitors catch only 42-65% on the SWE-bench variant (<https://arxiv.org/abs/2510.20270>); Ralph "placeholder implementations"; Anthropic harness agents marked features done without real testing | Orchestrator re-runs the checks itself ("a subagent's report proves nothing", already in alpha; orchestrate re-runs `measurements[]` on the worker branch); tests frozen/owned outside the implementer ("unacceptable to remove or edit tests", JSON feature list); fresh validators separate from implementers to avoid self-evaluation bias (Factory); diff review that looks for test edits and shortcuts (OpenHands: "make sure the agent hasn't taken any shortcuts!"); constraints over reminders: "No TODOs, no partial implementations" (<https://cursor.com/blog/self-driving-codebases>) |
| Runaway cost | Multi-agent ~15x chat tokens (Anthropic research); 50 subagents for simple queries; C compiler <$20k; Factory 778.5M tokens in 16.5h, validation 37% of runtime (<https://factory.com/news/missions-architecture>); superpowers final fix wave "cost more than all its tasks combined" | Cap parallel width (agent teams: start 3-5); model per role, cheap for transcription tasks (superpowers); one fixer for the whole final-review list; `maxAttempts` and "after 2 retries prefer abandon" (orchestrate); fix-round cap of 5 then rule; Ralph `--max-iterations`; Agent SDK `maxTurns`/`maxBudgetUsd` (<https://code.claude.com/docs/en/agent-sdk/configuration>) |
| Built the wrong thing because it never asked | Ambig-SWE: models "default to non-interactive behavior" and struggle to tell underspecified from well-specified input; interaction recovers up to 74% of the loss (<https://arxiv.org/abs/2502.13069>); more questions plateau or hurt while adding user burden (<https://arxiv.org/abs/2604.14624>) | Front-load questions where ambiguity is cheapest: planning interview (Factory), confidence gate (Devin), approved spec + plan (alpha already). During the run: provisional ruling + recorded cost-if-wrong, so wrong guesses are cheap to find and undo (superpowers, Codex Decision Log). Make the stop for "every path forward is a guess" real |
| Stopping early / declaring victory | Agent teams lead "can stop early"; Anthropic harness "declaring victory early"; Cursor: Opus 4.5 "tended to stop early and take shortcuts" (<https://cursor.com/blog/scaling-agents>) | Mechanical completion criteria: every task has a `complete` ledger line with evidence; feature list starts all-failing; `TaskCompleted` hook exit 2 blocks completion; final whole-branch review |
| Workers that die silently / stuck | Agent teams: teammates "stop after encountering errors"; task status lags | Synthetic failure handoffs and retry by failure mode (orchestrate); bounded waits with reconcile of live children (superpowers "Waiting on dispatched subagents") |
| Permission prompts stall an "ask nothing" run | Background subagents surface prompts in the main session (<https://code.claude.com/docs/en/sub-agents>) | Pre-allow the commands the plan runs; or `dontAsk` mode, which auto-denies, so the worker reports BLOCKED instead of waiting |
| Review becomes the bottleneck | "the natural bottleneck on all of this is how fast I can review the results" (<https://simonwillison.net/2025/Oct/5/parallel-coding-agents/>) | Spec-derived work is cheaper to review (same source); end-of-run report lists rulings with cost-if-wrong so the human reviews decisions, not every line |

---

### 5.6 Design implications for alpha (from the evidence, not decisions)

1. The "ask nothing, rule and ledger" core already exists in alpha and in superpowers. The genuinely new parts are the question queue, the end-of-run Q&A and the rework pass; no surveyed tool has these as a structured step, so alpha would be first-of-kind there. Closest models: superpowers "Rulings I made", Codex Decision Log, orchestrate's handoff "Notes, concerns, deviations".
2. A useful split from the sources: a **ruling** (decided, reversible, cost-if-wrong recorded) vs a **question** (the run took a provisional ruling but the answer could change product behavior). Each question should name the provisional choice, the tasks/commits built on it, and what changes if answered otherwise, so the rework pass knows its blast radius.
3. Parallelism has weak evidence of benefit for a reviewed plan in an existing repo: Factory runs sequentially and calls parallelism an open question; superpowers forbids it; Anthropic says coding parallelizes poorly; Cursor needed hundreds of agents and accepted a steady error rate and a final "green" fixup branch. If offered, waves over a file-disjoint DAG with controller-ordered merges and checks after each wave is the conservative form; the worktree base must be set to the feature branch HEAD (the subagent default is the default branch).
4. Verification must stay with the controller (re-run tests, read diffs, watch for test edits); self-reports and instructions alone don't stop reward hacking (METR, ImpossibleBench).
5. Caps that the sources converge on: fix rounds (5), retries per task (2), parallel width (3-5), plus a whole-run budget if the harness exposes one.
