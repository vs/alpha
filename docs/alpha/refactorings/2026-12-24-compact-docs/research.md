# Compact docs: research

Read at main 51197320 on 2026-12-24. "Checked" marks what the main session confirmed itself; the rest comes from three researcher reports.

## Where the words are

| File | Words | Source | Target |
|---|---|---|---|
| `docs/alpha/features/`, `docs/alpha/bug-fixes/` | 210,948 | by hand, finished work | 0 |
| `docs/specification.md` | 8,999 | by hand; a test caps it at 9,000 | 2,810 |
| `CLAUDE.md` | 3,490 | lines 5-48 by hand, the rest from the kit | 1,130 |
| `docs/alpha/principles.toml` | 3,430 | `defaults/defaults.toml` | 1,590 |
| `README.md` | 1,676 | by hand | 350 |
| `CONTRIBUTING.md` | 1,625 | the kit, with hand edits | 720 |
| `docs/alpha/adoption.md` | 973 | `.claude/alpha/adoption.json`; all 15 steps done | 50 |
| `docs/alpha/dependencies.md`, `specification.md`, `glossary.md` | 389 | the kit | 287 |

## What repeats

- `CLAUDE.md`'s Dev commands (1,149 words) restate the spec's rules and requirements and `bin/alpha --help`.
- The active principles stand word for word in `CLAUDE.md` and `principles.toml`. Both copies are used: Claude loads the first, the hooks and the reviewer read the second (`project-files/hooks/review.py:490`, `project-files/hooks/_common.py:1015`).
- The spec states one fact as a rule, a table and a requirement: owners, not-code folders, review scope, the merge gate, item names, recorded reasons, folder states.
- Ten long acceptance checks compared with their tests' names repeat most clauses. The other 42 weren't compared.
- `rationale` (666 words) is copied into `principles.toml` by `src/alpha/principles.py:270` and read by nothing else (checked). The `rationale` of `registry/tools.toml` is another field, which `alpha registry show` prints.

## Facts with only one home

These must survive: `ALPHA_SOURCE`, `ALPHA_CONFIG_DIR` and which recipe wins; the permission rule for `bin/alpha`; `claude plugin validate`; re-recording `tests/fixtures/baseline-output/` when a pinned tool changes; adopted recipe keys, `[detect]` and `[adopt]`; acceptance condition kinds; `review.py parts` and `stop_checks.py tests`; scanner ignore formats; the communication rules; the release procedure; the interpreters the default test run downloads; docs-only pull requests; the `core.hooksPath` command; the seven Exceptions rows; stack prerequisites; what an adoption baselines; `/alpha:update test this exhaustively`; exit codes; the build, stop and review limits.

## Wrong today

| Claim | Fact |
|---|---|
| `CLAUDE.md`: the commit hook enforces the scopes | `project-files/hooks/commit_msg.py` checks only the type (checked) |
| `CLAUDE.md` lists eight folder states | `missing` is the ninth, `src/alpha/status.py:167` (checked) |
| `CONTRIBUTING.md`: `mise run check` runs the table's checks, the same as CI | it leaves out the weekly ones and CI's `slow` job (checked in `mise.toml`) |
| `docs/alpha/dependencies.md`: about 3,300 tests | 3,589 collected |
| `tests/end-to-end/test_cli.py:61` cites the Performance section of `docs/alpha/specification.md` | it has none; the budget is R50 (cli-startup) |

## What a rewrite must respect

1. `test_golden_license.py` fails a commit that changes a pin under `tests/fixtures/golden/` unless it names a row of the overhaul's `change-list.md`. The pins hold the full rendered text, so any kit text change trips it.
2. Three tests read the overhaul's folder: `test_F2_change_list_accounts_for_every_old_id`, `test_release_notes_name_changed_rows`, `test_F5_this_branch_licenses_its_pin_changes`. No shipped code reads this repo's folders.
3. `docs/specification.md` keeps its path, its five `##` headings, the `Term | Meaning | Avoid` header, and rows `R<n> (<name>)` with a last `Test` column.
4. A dropped or renumbered requirement breaks its tests and citations. Rules 2, 3 and 24 are cited in code comments.
5. A glossary term's Avoid words are checked only while its row stands, and each term must be used outside its row.
6. Prompts name these headings: Exceptions, Overrides, Testing, Documentation, Branching, Stack rules, Commands, Definition of done, Not settled yet, Performance.
7. `## Exceptions` keeps `Path | Check | Reason`; the whole rows are injected at every session and subagent start (`project-files/hooks/_common.py:1028`).
8. Purge deletes each line that names an alpha path, so a rule a project keeps never shares a line with one.
9. The dependency log keeps its columns, the date last. The kit keeps 37 principle ids and each `checked_by`.
10. Tests assert exact sentences of the rendered docs and phrases of seven principle statements; they change with the text.
11. `CLAUDE.md` and `README.md` are `preexisting` here, so an update only proposes them: edit them by hand to match the kit.
12. `bin/alpha update .` needs `bin/alpha recipe try . alpha-python` first in this clone (checked).

## How short is right

- Anthropic targets under 200 lines per `CLAUDE.md` and only what Claude can't work out from the code ([memory](https://code.claude.com/docs/en/memory), [best practices](https://code.claude.com/docs/en/best-practices)). No measurement is given.
- Compliance was 60.0%, 65.2%, 67.7% and 64.0% at 25, 100, 250 and 500 lines, no detectable effect, with one trivial instruction ([McMillan](https://arxiv.org/abs/2605.10039)).
- Generated context files didn't raise task success and cost 20 to 23% more; they mostly repeated other docs ([Gloaguen et al.](https://arxiv.org/html/2602.11988)).
- Removing duplicated text was the safest cut. The recurring failure was dropping an example that was itself the specification ([SkillReducer](https://arxiv.org/html/2603.29919)).
- Cutting whole sentences held success where a model's rewrite lowered it, on 40 tasks with small models ([Xu and Wu](https://arxiv.org/html/2607.03048)).
- No study found compares rules with and without their reasons.

## Options

The user capped the core docs at 7,000 words together on 2026-12-24.

| Option | Core docs | Costs and rules out |
|---|---|---|
| Trim in place | about 15,000 words | Every duplicate stays |
| One home per fact | about 13,700 words | Over the cap |
| Tests as the spec, short principles, lean `principles.toml` | 7,000 words | No acceptance checks in alpha's own specification, 42 fewer terms, fewer examples in the principles |

A principle missing from `principles.toml` counts as active (`project-files/hooks/_common.py`, `principle_applies`), so an inactive one can't simply be left out (checked).
