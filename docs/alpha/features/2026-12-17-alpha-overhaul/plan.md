# alpha 3.0: a compact model, precise enforcement: plan

Status: approved by the user on 2026-12-17, built native, in a worktree
Spec: specification.md · Research: research.md

This plan covers stages A (new-spec) and 0 (output-pins); later stages get their own plans once these are merged. Tasks 1 to 5 write the new specification and its change list in this folder and end with the user's approval of every changed, dropped and renamed row, on the branch `overhaul/new-spec`, merged into `feat/alpha-overhaul` by a pull request. Tasks 6 to 9 pin what a user observes as golden files and add the licence check, on `overhaul/output-pins`, branched from `feat/alpha-overhaul` after that merge. Tasks 2 to 5 build on Task 1's glossary; Tasks 7 to 9 build on Task 6's bundle format.

## Global constraints

- The new specification is `docs/alpha/features/2026-12-17-alpha-overhaul/new-specification.md`, titled `# alpha: specification`, with exactly these second-level headings in this order: `## Concepts`, `## Rules`, `## Families`, `## Requirements`, `## Commands`; at most 9,000 words (`wc -w`); no "approved by the user on".
- Glossary: one table under `## Concepts` with the header `| Term | Meaning | Avoid | Code |`; Meaning one or two sentences; Avoid lists rejected words, comma-separated, possibly empty; Code lists code names that realize the term, possibly empty.
- Requirements: tables with the header `| ID | Requirement | Acceptance check | Test |` under `###` concept headings; ID `R<n> (<name>)`, `<n>` a whole number counted from 1 across the file, `<name>` two or three lowercase kebab-case words; a Test cell names tests as `<file>::test_R<n>_<words>`, or says `planned: stage <n>` or `Checked by: review`.
- Change list: `change-list.md` in the same folder, one table with the header `| ID | Verdict | Old | New | Why | Approved |`; ID `C<n> (<name>)`; Verdict one of `kept`, `merged`, `changed`, `dropped`, `renamed`; Old the old ids or the research section it covers; New `R<n> (<name>)` or empty for dropped; Approved `YYYY-MM-DD` on every changed, dropped and renamed row.
- Pins: text bundles under `tests/fixtures/golden/`; each entry starts with a line `==> <path or command> <==`; dates (`YYYY-MM-DD`), the kit version, commit hashes and temporary paths become `<date>`, `<kit-version>`, `<hash>`, `<tmp>`; any other difference fails. Pinned files leave out alpha's own: `.claude/alpha/`, `.claude/agents/`, `.claude/skills/` and the copied hooks and checks.
- Licence trailer: `Change-list: C<n> (<name>)`.
- Every id named to the user carries its name (`F4 (output-pins)`, `C48 (fresh-clone-update)`).
- Commit subjects: conventional, scopes alpha, hooks, recipes, defaults or spec, description at most 50 characters, imperative, capitalized, no period.

## Review Focus

1. A generated file that holds a hex word that isn't a commit hash, such as a colour `#0b5fff` or a test id: the user expects it compared exactly, not replaced by `<hash>`. Test: Task 6, `test_F4_normalize_keeps_what_isnt_volatile`.
2. One changed byte inside a pinned file: the user expects the pin to fail naming the file and the first differing line. Test: Task 6, `test_F4_one_changed_byte_fails`.
3. An old id named only in a requirement's prose, not as a row id (the old specification cites ids inside other rows): the user expects it accounted for like a row id, since the grep in F2 (change-list) counts every token. Test: Task 5, `test_F2_change_list_accounts_for_every_old_id`.
4. A commit that renames or deletes a golden file: the user expects it to need a licence like an edit. Test: Task 9, `test_F5_a_changed_pin_needs_a_licensed_row`.
5. A merge commit that brings main's fixes into the overhaul branch: the user expects it not to need a licence for changes its parents already licensed. Test: Task 9, `test_F5_a_changed_pin_needs_a_licensed_row`.

## Checkpoints

- After Task 5: Tasks 6 to 9 pin what the approved specification keeps; stage A's pull request needs its review before it merges.
- After Task 6: Tasks 7 to 9 build on the bundle format, the normalizer and the record mode.

## Run needs

- config: `.github/workflows/ci.yml`, the `alpha` job's checkout gets `fetch-depth: 0` — Tasks 5, 9 — CI fetches the whole history (a few MB) on every run — instead: none, since the F2 (change-list) test reads a5393a7 and the F5 (pin-license) test reads the branch's commits — approved by the user on 2026-12-17: "Yes, add it"
- permission: push `feat/alpha-overhaul`, `overhaul/new-spec` and `overhaul/output-pins` to origin and open a pull request into `feat/alpha-overhaul` for each stage — Tasks 5, 9 — none — instead: the user pushes and opens them — approved by the user on 2026-12-17: "Yes, push and open PRs"

## Task 1: Concepts and rules

`docs(spec): Write the concepts and rules of 3.0`

- Files: create `docs/alpha/features/2026-12-17-alpha-overhaul/new-specification.md`.
- Interfaces: produces the glossary table and the `## Rules` list that Tasks 2 to 5 cite by term and rule number.
- Steps:
  1. Write the file's title, a two-sentence purpose, and the five headings in order, each empty but `## Concepts` and `## Rules`.
  2. Under `## Concepts`, write the glossary: one row per concept of `model.md` section 3, and one per term `research.md` 1.3 lists as undefined (component, stack, recipe, registry, defaults, baseline, ratchet, override, protected path, docs map, phase). Each synonym group of research 1.3 keeps one term with the others in Avoid; each homonym of 1.3 ("check", "run", "step", "note", "base", "plan", "status") keeps its word for one sense only, every other sense getting its own term. Fill Code from `src/alpha/`, `project-files/` and `skills/` names that realize the term, as they are today.
  3. Under `## Rules`, write the general rules, numbered, one or two sentences each, in the glossary's terms only: the rules the specification audit drew (research 1.4) and one rule per unification of research section 2. A rule is general: no rule names a single file, command or flag unless the rule is about it.
  4. Run `python3 -c "import re,sys;t=open(sys.argv[1]).read();print([h for h in re.findall(r'^## .+',t,re.M)])" docs/alpha/features/2026-12-17-alpha-overhaul/new-specification.md`. Expected: `['## Concepts', '## Rules', '## Families', '## Requirements', '## Commands']`.
  5. Run `mise exec -- typos docs/alpha/features/2026-12-17-alpha-overhaul` and `mise exec -- rumdl check docs/alpha/features/2026-12-17-alpha-overhaul`. Expected: no findings.
  6. Commit by the commit skill.

## Task 2: Family tables

`docs(spec): Write the family tables of 3.0`

- Files: change `docs/alpha/features/2026-12-17-alpha-overhaul/new-specification.md`.
- Interfaces: consumes Task 1's glossary and rules; produces the tables Task 3's requirements cite.
- Steps:
  1. Under `## Families`, write one `###` section and one table per family of research 1.4 and section 2: files by owner (alpha's, shared, the user's) with the merge strategy of each; checks (id, scope, command, when it runs, how its findings are read); recorded reasons (subject, rule, reason, who may grant it, when it lapses: the ten kinds of 1.4); remembered results (what was checked, on which tree, where it is kept, when it is void: the seven kinds); run interruptions (the ten kinds, each with what the run does); ledger lines (the sixteen forms, one grammar); worktrees (the four kinds). Every case of the old specification that the table holds is a row; a case no row holds is either covered by a Task 1 rule or noted for the change list as dropped.
  2. Run `wc -w docs/alpha/features/2026-12-17-alpha-overhaul/new-specification.md`. Expected: at most 5,000.
  3. Run the two text checks of Task 1 step 5. Expected: no findings.
  4. Commit by the commit skill.

## Task 3: Requirements and commands

`docs(spec): Write the requirements of 3.0`

- Files: change `docs/alpha/features/2026-12-17-alpha-overhaul/new-specification.md`.
- Interfaces: consumes Tasks 1 and 2; produces the `R<n> (<name>)` ids Task 4's change list maps to.
- Steps:
  1. Under `## Requirements`, one `###` heading per concept, write each requirement as what a user observes, with an acceptance check a test runs from outside (a command, a hook's input, a generated file). Cover every behavior of the old specification that Tasks 1 and 2 don't already state, every requirement F1 to F22 of `specification.md` that changes what a user observes, and each defect of research 1.7 and each error or silence of 1.4 with the behavior 3.0 settles on. A requirement no program can test gets `Checked by: review`; a kept requirement's Test cell names its test under the name stage 1 gives it (`test_R<n>_…`, in the file its old test is in); new behavior says `planned: stage <n>` with the stage of `specification.md`'s Design.
  2. Under `## Commands`, one table `| Command | Arguments | Prints | Exit codes |`, one row per `bin/alpha` command and per skill a user types.
  3. Run `wc -w docs/alpha/features/2026-12-17-alpha-overhaul/new-specification.md`. Expected: at most 9,000.
  4. Run `grep -c "approved by the user on" docs/alpha/features/2026-12-17-alpha-overhaul/new-specification.md`. Expected: `0`.
  5. Run the two text checks of Task 1 step 5. Expected: no findings.
  6. Commit by the commit skill.

## Task 4: The change list

`docs(spec): Account for every old rule in a change list`

- Files: create `docs/alpha/features/2026-12-17-alpha-overhaul/change-list.md`.
- Interfaces: consumes Task 3's ids; produces the `C<n> (<name>)` rows Task 5 gets approved and Task 9's licences name.
- Steps:
  1. Write one row per change, by the Global constraints' form: every old `R<n>.<m>` id in `git show a5393a7:docs/specification.md` in exactly one row; one row per carve-out family of research 1.4; one per defect of 1.7 (its New the requirement Task 3 wrote, its Why the defect's evidence); one per error or silence of 1.4; one `renamed` row per glossary term whose Avoid list holds a word that appears today in a file alpha renders or in a command name (`uninstall`, "merge guard"); one `changed` row named `fresh-clone-update` for the defect F7 (structural-merges) fixes. Leave Approved empty.
  2. Run `git show a5393a7:docs/specification.md | grep -oE '\bR[0-9]+\.[0-9]+\b' | sort -u | wc -l` and the same count over `change-list.md`'s Old cells. Expected: `70` both.
  3. Run the two text checks of Task 1 step 5. Expected: no findings.
  4. Commit by the commit skill.

## Task 5: Review and the user's approval

`test(spec): Check the change list against the old spec`

- Files: change `docs/alpha/features/2026-12-17-alpha-overhaul/new-specification.md`; change `docs/alpha/features/2026-12-17-alpha-overhaul/change-list.md`; test `tests/unit/test_specification.py`; change `.github/workflows/ci.yml`.
- Interfaces: consumes Task 4's rows; produces the approved `change-list.md` that Task 9 reads.
- Steps:
  1. Write `test_F2_change_list_accounts_for_every_old_id`: it reads `git show a5393a7:docs/specification.md` and `change-list.md`; every `\bR[0-9]+\.[0-9]+\b` token of the old file appears in the Old cell of exactly one row; every `changed`, `dropped` or `renamed` row has an Approved cell matching `\d{4}-\d{2}-\d{2}`; every row that isn't dropped has a New cell whose `R<n>` heads a row of `new-specification.md`. Run `uv run pytest tests/unit/test_specification.py -k F2`. Expected: fails on the empty Approved cells.
  2. Dispatch a fresh `alpha:spec-checker`, described `Builder check: new-specification`, with the brief of the brainstorm skill's builder check over `new-specification.md` and `change-list.md`, adding: "Also report each behavior of `git show a5393a7:docs/specification.md` that neither the new specification nor a dropped row accounts for." Fix each finding in the two files.
  3. Show the user every `changed`, `dropped` and `renamed` row, grouped by the new specification's `###` concept, each with its old text and its new text, one concept per question. Write the user's date in each row they approve; rework each row they reject and show it again.
  4. Add `fetch-depth: 0` to the `alpha` job's checkout in `.github/workflows/ci.yml`.
  5. Run `uv run pytest tests/unit/test_specification.py`. Expected: all pass.
  6. Run `mise run check`. Expected: exit 0.
  7. Commit by the commit skill; push `overhaul/new-spec` and open its pull request into `feat/alpha-overhaul`.

## Task 6: Pins of the generated files

`test(alpha): Pin the files alpha generates`

- Files: create `tests/end-to-end/test_pins.py`; create `tests/fixtures/golden/python-ml-single/files.txt`; create `tests/fixtures/golden/web-ts-plus-python-api/files.txt`; create `tests/fixtures/golden/rust-cli/files.txt`.
- Interfaces: produces, in `tests/end-to-end/test_pins.py`: `def normalize(text: str, root: Path) -> str`; `def bundle(entries: dict[str, str]) -> str` (entries sorted by key, each `==> <key> <==` then its text); `def check_pin(name: str, entries: dict[str, str]) -> None`, which compares `bundle(entries)` with `tests/fixtures/golden/<name>.txt` and fails naming the first differing entry and line; with `ALPHA_GOLDEN=record` it writes the file and fails with `recorded <name>: rerun without ALPHA_GOLDEN`.
- Steps:
  1. Write `test_F4_normalize_keeps_what_isnt_volatile`: `normalize` turns `2026-10-19`, the version in `.claude-plugin/plugin.json`, a 7 to 40 character lowercase hex word containing a digit and a letter, and the `root` path into `<date>`, `<kit-version>`, `<hash>`, `<tmp>`, and leaves `#0b5fff`, `deadline` and `R12` unchanged. Write `test_F4_one_changed_byte_fails`: `check_pin` on entries whose one byte differs from a recorded bundle fails naming that entry and line. Run `uv run pytest tests/end-to-end/test_pins.py`. Expected: fails, the functions missing.
  2. Write `normalize`, `bundle` and `check_pin`.
  3. Write `test_F4_generated_files_match_their_pins`, parametrized over the three scenarios: `generated_repo` from `tests/helpers.py`, then `check_pin("<scenario>/files", …)` over every file `git ls-files` lists except those under `.claude/alpha/`, `.claude/agents/` and `.claude/skills/`. Run it with `ALPHA_GOLDEN=record`, then without. Expected: the second run passes.
  4. Run `mise run check`. Expected: exit 0; when `drift` or another repository check reports a bundle, add the Exceptions row in CONTRIBUTING.md naming `tests/fixtures/golden/**` and that check, with CONTRIBUTING.md in this commit.
  5. Commit by the commit skill.

## Task 7: Pins of the commands

`test(alpha): Pin what alpha's commands print`

- Files: change `tests/end-to-end/test_pins.py`; create `tests/fixtures/golden/python-ml-single/commands.txt`; create `tests/fixtures/golden/web-ts-plus-python-api/commands.txt`; create `tests/fixtures/golden/rust-cli/commands.txt`.
- Interfaces: consumes Task 6's `check_pin` and `normalize`.
- Steps:
  1. Write `test_F4_commands_match_their_pins`, parametrized over the three scenarios: on a `generated_repo`, run with `run_cli` from `tests/helpers.py`, in this order, and pin each command's stdout, stderr and exit code as one entry keyed `$ alpha <args> (exit <code>)`: `status`, `update --dry-run`; then edit one answer (add a git scope `docs`) and run `update --dry-run`, `update`, `commit --body pin`; then in a `git clone` of the project `update --dry-run`; then `session-start`, `update-branch`, `plan check` on a two-task plan the test writes, `uninstall`, `hooks on`, `purge`. Separately, on a repository made by `existing_repo` and `adoption_answers` from `tests/helpers.py`, `adopt survey`, `apply --dry-run`, `apply`, `commit`. Run it with `ALPHA_GOLDEN=record`, then without. Expected: the second run passes, and the fresh clone's entry holds `New components:` (today's defect, which C<n> (fresh-clone-update) changes in stage 2).
  2. Run `mise run check`. Expected: exit 0.
  3. Commit by the commit skill.

## Task 8: Pins of the hooks

`test(hooks): Pin each hook's decisions`

- Files: change `tests/end-to-end/test_pins.py`; create `tests/fixtures/golden/hooks/cases.json`; create `tests/fixtures/golden/hooks/decisions.txt`.
- Interfaces: consumes Task 6's `check_pin`.
- Steps:
  1. Write `tests/fixtures/golden/hooks/cases.json`: for each script `.claude/settings.json` of the python-ml-single scenario wires, and for `githooks/commit-msg`, one case per distinct message the script can print to block, warn or inform (found by reading the script's calls that emit), and one case it passes; a case is the hook input JSON, or the commit message, and the files to write before it runs.
  2. Write `test_F4_hooks_match_their_pins`: on a `generated_repo` of python-ml-single, run each case's script with its input on stdin and pin its stdout, stderr and exit code, keyed `<script> <case name>`. Run it with `ALPHA_GOLDEN=record`, then without. Expected: the second run passes.
  3. Run `mise run check`. Expected: exit 0.
  4. Commit by the commit skill.

## Task 9: A pin changes only under a licence

`test(alpha): Require a licence for a changed pin`

- Files: create `tests/integration/test_golden_license.py`.
- Interfaces: consumes `change-list.md` from Task 5 and the bundles of Tasks 6 to 8; produces `def licence_problems(repo: Path, base: str, change_list: Path) -> list[str]`.
- Steps:
  1. Write `test_F5_a_changed_pin_needs_a_licensed_row` on a fixture repository with a `change-list.md` holding `C1 (kept-row)` kept and `C2 (renamed-row)` renamed and approved: a commit modifying `tests/fixtures/golden/a.txt` with no trailer gives one problem naming the commit and the file; with `Change-list: C2 (renamed-row)`, none; with `Change-list: C1 (kept-row)`, one; a commit that only adds `tests/fixtures/golden/b.txt`, none; a commit deleting or renaming a golden file without a trailer, one; a merge commit, none. Run `uv run pytest tests/integration/test_golden_license.py`. Expected: fails, `licence_problems` missing.
  2. Write `licence_problems`: the non-merge commits of `git log <base>..HEAD` that modify, delete or rename a path under `tests/fixtures/golden/`, each needing a `Change-list:` trailer naming a row whose verdict is changed, dropped or renamed and whose Approved cell holds a date.
  3. Write `test_F5_this_branch_licenses_its_pin_changes`: `licence_problems` on this repository with base `origin/$GITHUB_BASE_REF` when that variable is set (in a shallow checkout it first fetches that branch with `--unshallow`), else the merge base with `main`, and the folder's `change-list.md`, returns `[]`.
  4. Run `uv run pytest tests/integration/test_golden_license.py`. Expected: all pass.
  5. Run `mise run check`. Expected: exit 0.
  6. Commit by the commit skill; push `overhaul/output-pins` and open its pull request into `feat/alpha-overhaul`.
