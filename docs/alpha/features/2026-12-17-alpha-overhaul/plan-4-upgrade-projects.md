# alpha 3.0, stage 4 (upgrade-projects): plan

Status: approved by the user on 2026-12-23, built native, in a worktree
Spec: specification.md · Research: research.md · Built on: `overhaul/upgrade-projects` from `feat/alpha-overhaul` (df36e94b)

Stage 4 moves this repo from alpha 2.14.1 to 3.0 by hand, and proves the same upgrade of mental on a throwaway copy (F18 (no-old-formats), F19 (upgrade-when-quiet)). Both upgrades were tried on copies on 2026-12-23 and ended with `mise run check` passing, so this plan repeats steps that worked. 3.0 gets no migration code: the conversion scripts are one-off, stay in the gitignored `.claude/alpha/notes/stage4-research/`, and are never committed.

Tasks 1 to 3 fix what the trials found wrong in the kit. Task 4 clears the way for this repo's new records. Task 5 repeats mental's upgrade with the fixed kit. Task 6 upgrades this repo and goes last, since it replaces the hooks and agents the build itself runs on.

## Global constraints

- **No pin moves.** No file under `tests/fixtures/golden/` changes in this stage. A task that would move one stops and asks for a change-list row.
- **mental stays as it is.** Nothing is written to its checkout, and nothing about its content goes into this public repository: its drafts and results stay in the gitignored notes and in messages to the user.
- **No migration code** in `src/` or `project-files/`.
- **Review notes are neither copied nor deleted.** The guard refuses both, and 3.0 reads them.
- **Complexity only falls**: `uv run ruff check --select C901,PLR0911,PLR0912,PLR0913,PLR0915 --statistics src project-files` reports 77 at df36e94b (verified: both trials' kit).
- **The word limit.** `docs/specification.md` is at 8,998 of 9,000 words, and no task needs to change it.
- **Until 3.0.0 is released** the installed plugin is 2.14.1. This plan and its ledger use its forms (`## Task <N>: <title>`, `run record`). From Task 6 on, `/alpha:install`, `/alpha:update` and `/alpha:do` of 2.14.1 aren't run in this repo: they take it for an interview under way (verified: run on the upgraded copy).

## Review Focus

1. An id inside a longer one, such as `F-R14` or `X_R14`: not read as R14, while `(R14)`, `R14.` and `/R14` still are. Test: Task 1, `test_R29_an_id_inside_a_longer_one_is_no_citation`.
2. A file deleted but not committed: the secret scan skips it and still scans the rest. Test: Task 2, `test_secret_scan_skips_deleted_files`.
3. A tracked link whose target is gone: it is still there to scan, so it isn't skipped as deleted. Test: Task 2, the same test.
4. A project that says it has jargon and links its own glossary: no term is asked for; without the link it still is. Test: Task 3, `test_a_linked_glossary_holds_the_jargon`.
5. An answer lost in the conversion: every 2.14.1 value is found in the new files or listed as dropped. Test: Task 6, step 2's comparison, pasted into the build log.

## Checkpoints

None: 6 tasks or fewer.

## Run needs

None. A running session picks up changed agents and hooks (verified: Claude Code's subagents page and hooks guide, the latter saying "normally"), so the final review can follow Task 6 at once. If 3.0's record refuses its report, the review waits for a restart of the session. Stage 5 starts in a new session with `claude --plugin-dir <this checkout>`, which replaces the installed plugin of the same name (verified: Claude Code's plugin loading page; a bug report from June 2026 says it sometimes doesn't, so that session checks first).

## Open questions

The user answered all four on 2026-12-23 as recommended; specification.md's Decisions holds the answers.

1. **Q54 (mental-switch-time).** When does mental's own checkout move to 3.0? Recommended: right after 3.0.0 is released and the plugin updated, as the last step of stage 5; stage 4 proves it on a copy. Before the release, the installed 2.14.1 reads the upgraded project as an interview under way and gives wrong advice. Alternative: now, running no alpha command there until the release.
2. **Q55 (own-spec-settles).** Do `docs/specification.md`'s requirements, components and glossary settle this repo's requirements and architecture areas? Recommended: yes, as links, so `docs/alpha/` only points there. It turns on the One vocabulary principle for this repo. Two texts are new: the target users, "Developers who build with Claude Code and want one development process kept in every project they work on, new or existing.", and the component `alpha`, "Installs the development process into a project, keeps it current, and carries the hooks, checks, skills and agents that hold work to it."
3. **Q56 (old-review-notes).** F18 says the 2.x review notes are deleted so that the trees are reviewed afresh. Recommended: keep them. 3.0 reads them, and without them the review of this branch starts over, in 41 parts, for code each stage already had reviewed. Alternative: delete them after the final merge into main.
4. **Q57 (upgrade-commits).** F19 says one commit. Recommended: one commit of alpha's files, with the project's own edits (renamed tests, reworded docs) in commits of their own beside it, since `alpha commit` takes only alpha's writes.

mental's requirement names, tests and renames were asked in the same round, in the conversation only, and answered as recommended.

## Spec changes this plan makes

In the overhaul's `specification.md`, with the approval: F18 (Q54, Q56), F19 (Q54, Q57), and the gate of stages 4 and 5 (Q54), with one Decisions row per answer.

## Task 1: Read ids only where they stand alone

`fix(alpha): Ignore ids inside longer ids`

- Files: change `project-files/checks/consistency.py`; test `tests/integration/checks/test_consistency.py`.
- Interfaces: consumes nothing; produces nothing later tasks call. Task 5 drops its workaround row because of it.
- Steps:
  1. Write `test_R29_an_id_inside_a_longer_one_is_no_citation`: with a specification that defines R1 only, a doc line with `F-R14` and one with `X_R14` give no `dead-id`; lines with `R14`, `(R14)`, `see R14.` and `docs/R14` each give one. Run `uv run pytest tests/integration/checks/test_consistency.py -k longer_one`. Expected: fails, `F-R14` is reported as R14.
  2. Change `CITED_ID` to refuse a word character or a hyphen before the `R`. Check its other readers in the file for the same misreading.
  3. Run the file's tests. Expected: all pass.
  4. Commit by the commit skill.

## Task 2: Scan for secrets while a deletion waits

`fix(alpha): Skip deleted files in the secret scan`

- Files: change `project-files/checks/secret_scan.py`; test `tests/integration/checks/test_secret_scan.py`.
- Interfaces: consumes nothing; produces nothing later tasks call. Task 6 runs the scan between its update and its commit.
- Steps:
  1. Write `test_secret_scan_skips_deleted_files`: a committed file deleted from the folder only isn't passed to the scanner, a second file is, and so is a tracked link whose target is gone; when every listed file is deleted, it exits 0 as it does for no files. Run it. Expected: fails, the deleted path is passed.
  2. Leave out the paths of `listed_files` that `os.path.lexists` doesn't find.
  3. Run the file's tests. Expected: all pass.
  4. Commit by the commit skill.

## Task 3: Take a linked glossary as the jargon's home

`fix(alpha): Ask no term beside a linked glossary`

- Files: change `src/alpha/answers.py`; test `tests/unit/test_core_areas.py`.
- Interfaces: consumes nothing; produces answers with `requirements.domain_jargon` true, `documentation.existing.glossary` set and an empty `architecture.glossary` that `alpha answers check` accepts. Task 6 writes such answers.
- Steps:
  1. Write `test_a_linked_glossary_holds_the_jargon`: those answers parse; without the link they fail with `is empty but the domain has its own vocabulary`. Run it. Expected: fails with that message in both cases.
  2. Pass `core_areas.architecture` its `jargon` as false when the answers link a glossary. `core_areas.py` doesn't change.
  3. Run `uv run pytest tests/unit/test_core_areas.py tests/unit/test_answers.py tests/unit/test_render_area_docs.py`. Expected: all pass, and a project without a link renders as before.
  4. Commit by the commit skill.

## Task 4: Move the answers fixture off this repo's root

`test(alpha): Give the valid answers a project folder`

- Files: create `tests/fixtures/answers/valid/project.json`; change `tests/integration/checks/test_consistency.py`, `tests/integration/hooks/conftest.py`, `tests/unit/test_answers.py`, `tests/unit/test_core_areas.py`, `tests/unit/test_principles.py`, `tests/unit/test_purge_removers.py`, `tests/unit/test_render_area_docs.py`, `tests/unit/test_render_ci.py`, `tests/unit/test_render_docs.py`, `tests/unit/test_render_settings.py`.
- Interfaces: consumes nothing; produces the fixture's new path. Task 6 needs it: alpha finds a project's root three folders above its answers, so from the old path the tests would read this repo's own new `adoption.json` (verified: 1114 errors on the copy).
- Steps:
  1. `git mv` the file `answers_valid.json` of `tests/fixtures/` to the new path and change each path that names it (`git grep -l answers_valid` lists the files above and one old plan, which stays).
  2. Run the changed test files. Expected: the same count passes as before the move.
  3. Commit by the commit skill. No new test: a moved fixture has no behavior of its own.

## Task 5: Prove mental's upgrade on a copy

`docs(spec): Say how each project is upgraded`

- Files: change `docs/alpha/features/2026-12-17-alpha-overhaul/plan-4-upgrade-projects.md`.
- Interfaces: consumes Tasks 1 to 3 through the kit at HEAD; produces the upgrade steps stage 5 runs on mental's own checkout.
- Steps:
  1. Bring the drafts in the notes in line with the user's answers on names, tests and renames, and drop the workaround for Task 1's bug from the replay.
  2. Replay the upgrade on a fresh copy of mental's main with the kit at HEAD. Expected: `status` prints `installed`, `update --dry-run` prints `nothing to change`, `mise run check` exits 0.
  3. Run its slow tests once on the copy, since the renames touch them; first say in the ledger how long the first ones took, and run them by component. Expected: they pass, or fail the same way on the copy before the upgrade. The tests that call an LLM aren't run.
  4. Write `## Upgrade steps` into this plan: the order and the commands that hold for any 2.14.1 project, with nothing of mental's. Commit by the commit skill.

## Task 6: Upgrade this repo to 3.0

`chore: Update alpha's files`

- Files: create `.claude/alpha/installed.json`, `.claude/alpha/adoption.json`, `docs/alpha/glossary.md`; change `.claude/alpha/project.json`, `.claude/settings.json`, `CLAUDE.md`, `CONTRIBUTING.md`, `mise.toml`, `docs/alpha/adoption.md`, `docs/alpha/principles.toml`, `docs/alpha/specification.md`; test `tests/integration/checks/test_consistency.py`. The update also replaces alpha's copies under `.claude/`.
- Interfaces: consumes Task 2's scan, Task 3's accepted answers and Task 4's fixture path; produces a repo on 3.0.
- Steps:
  1. F19's precondition: no other build here is `live` or `interrupted`, the tree is clean, and `review.py parts` names no open finding.
  2. Run the notes' `convert.py`, then `answers.py` with no glossary term, then `steps.py`. Expected: the comparison finds every old value in the new files, but for the dropped `mode` and install dates; `bin/alpha answers check .claude/alpha/project.json` prints `ok`.
  3. Run `bin/alpha recipe try . alpha-python` with nothing else running. Expected: `ok`. Its limit is 600 s, and the suite takes about 170 s on a quiet machine (verified: 2026-12-22), 651 s beside another build (verified: on the copy).
  4. Run `bin/alpha update . --dry-run`, then `bin/alpha update .`. Expected: three files to merge by hand. `CLAUDE.md`: take alpha's text and add duplication and dead code to its list of checks. `CONTRIBUTING.md`: keep our Python 3.11 and 3.9 paragraph beside alpha's test-naming sentence, and rename the two `drift/dead-citation` rows to `consistency/dead-citation`. `mise.toml`: take it without its second `uv` line, keeping our newer pin.
  5. Run `mise install`, then `mise run ci`. Expected: exit 0; jscpd 5.4.4 and vulture 2.16 are already installed (verified: on the copy).
  6. Commit with `bin/alpha commit . --body '<why>'` and the session's trailers.
  7. In `test_consistency.py`, replace `test_R29_alpha_uses_its_glossary` with `test_R29_alpha_passes_its_own_check`, which runs the whole check on this repo and expects exit 0; delete `RENDERS`, `CHECK_INPUT`, `GLOSSARY_RULES` and their `shortcut:` note. Commit as `test(hooks): Check alpha's own docs whole`.
  8. Verify F18 and F19: `bin/alpha status .` prints `installed`, `bin/alpha update . --dry-run` prints `nothing to change`, `mise run check` and the slow tests pass. On a copy, `hooks off` then `hooks on` leaves a clean tree.
  9. Check that a finding without a name is refused by the record now in force, so the final review runs on 3.0's agent and hooks; when it isn't, stop for a restart.

## Upgrade steps

What worked for both projects, for mental's own checkout after the release. `K` is the 3.0 plugin's `bin/alpha`; the scripts are in the gitignored notes.

1. Check F19 (upgrade-when-quiet): a clean tree, no build `live` or `interrupted`, no open finding. Delete what an earlier update left in `.claude/alpha/state/update/`.
2. Take the branch `K update-branch .` names, from main.
3. Commit the project's own edits first: tests renamed to `test_r<n>_…` or `test_R<n>_…`, and any other id that reads like a requirement's.
4. Run the project's `convert.py`. It moves `installed` to `installed.json` and the survey and the steps to `adoption.json`, adds the requirements' names and tests, and checks that no other value changed. Dropped: `mode` and each component's install date, which 3.0 has no field for.
5. Run `K answers check .claude/alpha/project.json`. A drafted recipe is proven again first, with `K recipe try . <stack>`.
6. Run `K update . --dry-run`, then `K update .`. Merge each proposal by hand and delete it. Expect `CONTRIBUTING.md`'s sentence on test names and `mise.toml`'s tool list: keep the project's newer pins and one line per tool.
7. Run `mise install` and `mise run ci`, then `K commit . --body '<why>'`.
8. Check: `K status .` prints `installed`, `K update . --dry-run` prints `nothing to change`, `mise run check` passes. Then the principles review and the pull request.

## As built

Where the build differs from the tasks above; the rulings and their reasons are in the build log.

- **Task 1.** Only a letter and a hyphen before an id make it part of a longer one, so the range `R1-R3` still cites both.
- **Task 3.** The architecture guide of the interview says it too.
- **Task 5.** The upgrade was repeated on a copy of mental's main with the kit at 98a86d28: all checks and all slow tests pass, those that call an LLM aside.
- **Task 6.** The recipe's proof ran with pytest's `--dist worksteal`, since one worker's queue takes the suite past 10 minutes on this machine. The build's session was started in the main checkout, whose hooks are still 2.14.1, so its final review got 2.x's record, without names; the fix check ran in a session started in this worktree, with 3.0's record.
- **After Task 6.** The first consistency review confirmed seven contradictions. Five hooks now name an old Python, and four texts are corrected; `finished-build-state` and `checkpoint-meaning` go to stage 5.

## Known limits

- CI on GitHub and a live session on the upgraded repo are first seen after Task 6: neither trial could run them.
- `installed.json` says 2.14.1 until the release: the kit's version moves to 3.0.0 in stage 5 (F22 (release-3)), and one more `alpha update` records it.
- Purge refuses in this repo over lines of our own that name alpha's files, as 2.14.1 does.

For stage 5, found in the trials: the final pull request into main would fail the duplication check on 7 clones the overhaul added; a merge proposal for `mise.toml` can hold a tool twice; `alpha recipe try` stops a test suite at 600 s; `--dist worksteal` in this repo's pytest options would share one worker's long queue; the `planned: stage` allowance of the consistency check goes with the last planned row. From the consistency review: the `finished` build state (Q60 (finished-build)), and another word than checkpoint in CLAUDE.md's sentence on the full test suites, which moves pins and needs a change-list row (Q62 (checkpoint-word), open).
