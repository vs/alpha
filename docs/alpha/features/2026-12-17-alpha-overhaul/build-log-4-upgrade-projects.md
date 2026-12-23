# Build log: alpha 3.0, stage 4 (upgrade-projects)

Plan: plan-4-upgrade-projects.md · built native · 2026-12-23

- 2026-12-23T00:41Z Task 1: Ruling 1 [build low]: an id after a letter and a hyphen isn't read, while one after a digit and a hyphen still is — R1-R3 is a range that cites both — an id such as P6-R9 is still read as R9
- 2026-12-23T00:56Z Task 6: Ruling 1 [build low]: the recipe's proof ran with pytest's --dist worksteal and six workers — one worker's queue takes the plain run past the 600 s limit on this machine — the same tests, only shared out differently
- 2026-12-23T00:56Z Task 6: Ruling 2 [build none]: the final review runs on the 3.0 hooks and agent the update brought — a running session picks both up — a restart if the record refuses it
- 2026-12-23T00:56Z Task 6: Ruling 3 [build medium]: the complete line above is wrong about the slow suite, which had 23 failures and 8 errors at 0ca7844e — it was recorded before the result was read — Task 6 is reopened until they pass
- 2026-12-23T00:59Z Task 6: Ruling 4 [build low]: the slow suite's failures came from PYTEST_ADDOPTS reaching the generated projects, not from the upgrade — the rerun with the options on the command line passes — none
- 2026-12-23T00:59Z Final: fixed F-e9c812 (old-notes-row) — the row, no test
- 2026-12-23T00:59Z Final: fixed the CONTRIBUTING.md:112 finding (docs-skip-reason) — the line and ci.yml's comment, no test
- 2026-12-23T00:59Z Task 6: Ruling 5 [build low]: the fix check waits for a session started in this worktree — this one runs the main checkout's 2.14.1 hooks, whose record has no names and 3.0 refuses it — a restart
- 2026-12-23T01:21Z Final: review on tree b7fe7507 in two parts, by 3.0's hooks — none — recorded
- 2026-12-23T01:21Z Final: consistency — missing-folder, preexisting-hooks, capital-description, checkpoint-meaning, finished-build-state, long-accept-prompt, silent-old-python — recorded
- 2026-12-23T01:21Z Final: fixed consistency (silent-old-python) — test_R50_other_hooks_are_silent_no_ops_on_old_python, five new cases
- 2026-12-23T01:21Z Final: fixed consistency (missing-folder) — docs/specification.md
- 2026-12-23T01:21Z Final: fixed consistency (preexisting-hooks) — docs/specification.md, Rule 3
- 2026-12-23T01:21Z Final: follow-up review on tree e9a31534 — spec-change-unagreed, the two corrections above lacked the user's yes — recorded
- 2026-12-23T01:21Z Final: fixed the spec-change-unagreed finding — the yes is quoted in specification.md's Decisions, no test
- 2026-12-23T01:21Z Q58: answered — (spec-corrections) the user on 2026-12-23: "Yes, both (Recommended)" — kept
- 2026-12-23T01:21Z Q59: answered — (commit-capital) the user on 2026-12-23: "Capitalized (Recommended)" — CONTRIBUTING.md corrected
- 2026-12-23T01:21Z Q60: answered — (finished-build) the user on 2026-12-23: "Add `finished` (Recommended)" — stage 5
- 2026-12-23T01:21Z Q61: answered — (long-accept) the user on 2026-12-23: "Correct the spec (Recommended)" — R27 (risk-accept) corrected
- 2026-12-23T01:21Z Q62: (checkpoint-word) may CLAUDE.md's sentence on the full test suites use another word than checkpoint, moving four golden pins? — provisional: no change until stage 5, under a change-list row
- 2026-12-23T01:36Z Q62: answered — (checkpoint-word) the user on 2026-12-23: "Yes, another word" — stage 5
