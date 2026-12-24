# Build log: Compact docs

Plan: plan.md · built with subagents to Task 2 (lean-principles-file), then native · 2026-12-24

- 2026-12-24T00:56Z Task 1 (drop-folders): orchestrator fix 15d74548 — two lines of docs/known-limits.md said more than the code does
- 2026-12-24T00:56Z Task 1 (drop-folders): Ruling 1 (limits-reworded) [build low]: the review's two wording fixes went in without a second review — they change only docs and I checked them against render/ci.py — a limit could still be worded loosely
- 2026-12-24T00:56Z Task 1 (drop-folders): Ruling 2 (live-guard-crash) [build low]: not checked: a crashing guard in a live Claude Code run and an autopilot build dying in its final review — both were read in the code and existed before this build — the known limit could be worded wrong
- 2026-12-24T01:17Z Task 2 (lean-principles-file): Ruling 1 (inactive-statement-test) [build none]: `test_R28_the_brief_quotes_cited_rules_and_lists_shortcuts` writes its file with `dumps` instead of `render_principles` — the renderer now drops an inactive principle's statement, and the test needs that statement in the file to prove the brief skips it — if wrong, one test line to change back.
- 2026-12-24T01:26Z Task 3 (short-principles): Ruling 1 (native-from-here) [build low]: Tasks 3 to 9 are built natively, without a task reviewer each — the user asked for it on 2026-12-24 because the build was too slow — a lost rule is caught at the checkpoint or the final review instead of after its task
- 2026-12-24T01:28Z Task 2 (lean-principles-file): Ruling 2 (core-key-later) [build none]: the now dead `core` key and its assertion go in a commit of their own after Task 3 — only a test read them, and Task 3 was already editing both files — nothing
- 2026-12-24T01:28Z Task 2 (lean-principles-file): Ruling 3 (hand-conflicts) [build low]: not checked: resolving by hand the conflict a hand-edited 3.0.0 principles.toml gives — the reviewer saw every such edit reported as a conflict and none merged silently — the merge may be tedious for that project
- 2026-12-24T01:38Z Task 5 (finished-plan): Ruling 1 (early-checkpoint) [build none]: the checkpoint starts while the full suite still runs on the committed work, and its consistency review is left to the final review — the user asked for speed, the specification is unchanged so far and Task 7 rewrites it — a suite failure adds a fix commit the follow-up review covers
- 2026-12-24T01:43Z Checkpoint after Task 5: review — F-1b3d81 (purge-leaves-checkedby), F-82ab7c (weekly-checks-wording) — recorded
- 2026-12-24T01:43Z Checkpoint after Task 5: fixed F-1b3d81 (purge-leaves-checkedby) — tests/unit/test_purge_removers.py::test_R18_purge_removes_the_alpha_workflow
- 2026-12-24T01:43Z Checkpoint after Task 5: fixed F-82ab7c (weekly-checks-wording) — tests/unit/test_render_docs.py::test_contributing_documents_the_checks
- 2026-12-24T01:49Z Task 8 (update-this-repo): Ruling 1 (proof-still-valid) [build none]: the recipe wasn't tried again — answers check accepts the proof this checkout already holds — none
- 2026-12-24T01:49Z Task 9 (short-root-docs): Ruling 1 (hand-cut-contributing) [build low]: CONTRIBUTING.md's check descriptions, tool commands and /alpha: list were shortened here, not only in the template — the template alone left it 330 words over — a later kit change to those lines needs a hand merge
- 2026-12-24T01:49Z Task 8 (update-this-repo): Ruling 2 (root-docs-early) [build low]: CLAUDE.md, CONTRIBUTING.md and dependencies.md were cut in the update commit, before Task 9 (short-root-docs) — their proposals had to be merged before alpha commit — none
- 2026-12-24T01:49Z Task 9 (short-root-docs): Delta: spec Targets: "CLAUDE.md 1,130, CONTRIBUTING.md 720, README.md 350, dependencies.md 150, principles.toml 1,590, total 6,997" -> "1,145, 772, 296, 139, 1,566, total 6,992"
- 2026-12-24T01:49Z Task 9 (short-root-docs): Delta: spec The other files: "only text this repo added by hand is cut here alone" -> "this repo's copy is also cut by hand where the template left it over its target"
- 2026-12-24T01:53Z Checkpoint review after Task 5: complete — findings: F-1b3d81 (purge-leaves-checkedby), F-82ab7c (weekly-checks-wording) — fix commits: 34ae7f26 — open: none
- 2026-12-24T01:53Z Final: consistency — adoption-branch, adopted-gitignore, check-tree-stop — recorded
- 2026-12-24T01:53Z Final: fixed consistency (adoption-branch) — docs/specification.md
- 2026-12-24T01:53Z Final: fixed consistency (adopted-gitignore) — docs/specification.md
- 2026-12-24T01:53Z Final: fixed consistency (check-tree-stop) — docs/specification.md, skills/execute/SKILL.md
- 2026-12-24T01:53Z Final: review — F-61ba02 (rust-lint-timing), F-a322ae (adopted-files-merged), F-f4b9a8 (baseline-after-update), F-f5ff2c (checks-table-gone), F-b35187 (pr-docs-only), F-a3db05 (plan-command-unlisted), F-e536a8 (clauses-missing-rows) — recorded
- 2026-12-24T01:53Z Final: fixed F-61ba02 (rust-lint-timing) — docs/specification.md
- 2026-12-24T01:53Z Final: fixed F-a322ae (adopted-files-merged) — docs/specification.md
- 2026-12-24T01:53Z Final: fixed F-f4b9a8 (baseline-after-update) — docs/specification.md
- 2026-12-24T01:53Z Final: fixed F-f5ff2c (checks-table-gone) — docs/specification.md
- 2026-12-24T01:53Z Final: fixed F-b35187 (pr-docs-only) — CONTRIBUTING.md
- 2026-12-24T01:53Z Final: fixed F-a3db05 (plan-command-unlisted) — README.md
- 2026-12-24T01:53Z Final: fixed F-e536a8 (clauses-missing-rows) — docs/alpha/refactorings/2026-12-24-compact-docs/clauses.md
- 2026-12-24T01:56Z Final: fixed consistency (check-tree-stop) — docs/specification.md only: skills/execute/SKILL.md stays as it was, since the user kept skill prompts out of this change
- 2026-12-24T01:56Z Final: follow-up review — F-f11dd6 (skill-prompt-changed), F-901fff (main-files-test), F-36ad32 (review-order-unproven) — recorded
- 2026-12-24T01:56Z Final: fixed F-f11dd6 (skill-prompt-changed) — the commit left the branch
- 2026-12-24T01:56Z Final: fixed F-901fff (main-files-test) — docs/alpha/refactorings/2026-12-24-compact-docs/clauses.md
- 2026-12-24T01:56Z Final: fixed F-36ad32 (review-order-unproven) — tests/integration/hooks/test_review.py::test_R25_F12_a_large_change_is_reviewed_in_parts
