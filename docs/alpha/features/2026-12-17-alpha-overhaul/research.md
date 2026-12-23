# alpha overhaul: research

Date: 2026-12-17

The task: make alpha's specification as compact and consistent as it can be, with no exceptions to its rules and every finding below settled in it, then make the code as compact, removing every entity that can go without losing a behavior the new specification defines. `model.md` beside this file describes alpha as it is; this file holds the evidence behind it, what other projects do, and the options.

It was researched on main at a5393a7 (alpha 2.14.1) by thirteen `alpha:researcher` agents, nine mapping the repo and four on the web, plus my own reading of the specification, CONTRIBUTING.md and the review notes. A claim marked "read, not run" comes from reading the code only.

## 1. The project as it is

### 1.1 Size

| Area | Files | Lines |
|---|---|---|
| `src/` (the CLI) | 39 | 13,562 |
| `project-files/` (hooks, checks, agents and skills copied into a project) | 27 | 7,800 |
| `skills/` and `agents/` (the plugin's prompts) | 51 | 2,485 |
| `defaults/`, `recipes/`, `registry/` | 25 | 2,061 |
| `tests/` | 98 | 31,444 |
| `docs/specification.md` | 1 | 341 lines, 27,343 words |

Counted with `git ls-files <dir> | xargs cat | wc`.

### 1.2 What each map found

**Write pipeline** (`apply.py`, `generate.py`, `merge.py`, `rendered.py`, `gitops.py`, `hooks_wiring.py`, `purge.py`, `render/`).

- New install, adoption and update fork in nine places of `apply.plan` and `apply.write` (`src/alpha/apply.py:552`, `564-574`, `603`, `629`, `640`, `698-701`, `714`), on a mode derived from which keys `project.json` has (`apply.py:117-120`).
- Seven separate lists say which files are alpha's: `OWNED_DIRS` and `RETIRED` (`apply.py:62-68`), `REMOVED_DIRS` (`purge.py:51`), `commit_group` (`gitops.py:165`), purge's `MARKDOWN` and `TOOL_CONFIGS` (`purge.py:52-56`), `_NEW_FOLDER_FILES` (`apply.py:74`), `adopt._uncommitted` (`adopt.py:217-224`), `status.ALPHA_HOOKS`.
- Purge re-renders the project to get a path set (`purge.py:429-434`) and removes alpha's lines from kept files by patterns that mirror the render (`purge.py:58`, `166`, `213`).
- The specification calls render pure (`docs/specification.md:151`); it reads the date, the dependency log on disk, lockfile versions and the licence file (`apply.py:581-589`, `render/docs.py:122`).
- Written and never read: `installed.mode`, the dates in `installed.components`, `Base.commit`, the executable bits in the render tree (`rendered.py:50`, `156-167`).

**Answers, defaults, principles** (`answers.py`, `core_areas.py`, `defaults.py`, `principles.py`, `status.py`, `cli.py`).

- `project.json` holds five things: interview progress, the answers, overrides and recipes, alpha's install record, and the adoption plan with its survey (`answers.py:111-144`). Whether a project is installed or adopted is inferred from key presence in four places (`status.py:132-143`, `apply.py:117-120`, `answers.py:1222`, `hooks_wiring.py:37`).
- `defaults/defaults.toml` holds three things: interview recommendations no Python reads, fallbacks for omitted answers, and the principle catalog with kit constants.
- "Principles" names both the catalog entries and the whole rendered project config in `docs/alpha/principles.toml`.
- About 75 single-situation branches: 11 reject keys from before 1.0, about 16 are `comps is None` skips so one area can be checked mid-interview, 7 are principle ids hard-coded in `build_principles` (`principles.py:303-343`).
- The same error class exits 1 in one command and 3 in another (`cli.py:310-319`, `680-694`).

**Recipes, registry, adoption, baselines, run status, plan check.**

- An adopted recipe is a flag with five branches in `recipe_from_data` (`recipes.py:491`, `499`, `526`, `651`, `672`) and a hand-kept list of inherited keys (`recipes.py:725`). The `[adopt]` tables exist to add `--extend-exclude .claude` (`recipes/python.toml:58-68`).
- The repository-check catalogue is Python code with per-tool logic (`repo_checks.py:86-251`).
- 69 of the registry's 79 tools have no pin and no behavior. An action's pin is written in `registry/actions.toml`, in each recipe's `ci.steps` and in workflows (`cli.py:379-384` tells a person to edit all three).
- The ledger line grammar is written three times (`run_status.py:24-43`, `45-76`, `77`) and the plan-task parser twice (`run_status.py:209`, `plan_check.py:230`).

**Project runtime** (`project-files/`).

- `_common.py` (1,038 lines) holds thirteen jobs.
- Five stores record what was checked: the review note, `stop-cache.json`, `untested.json`, `stop-accepted`, `briefs.json`.
- The command guard is a bash parser with about 18 special cases (`guard_bash.py:24-699`) and detects writes by a blocklist (`guard_bash.py:367-387`).
- Stack knowledge is hard-wired: opt-out patterns for three languages (`_common.py:584`), lockfile parsers (`stop_checks.py:25`, `747`), about 250 of `drift.py`'s 721 lines for Rust lints.
- Two rules are implemented twice with different behavior: immutable migrations (`stop_checks.py:708` with no escape, `diff_checks.py:97` with a pull-request approval) and secrets (regexes at Stop, betterleaks in CI).
- Eight git runners, six ways to read `principles.toml`, five ways to find the main branch, three glob matchers, counting `src/alpha`'s twins.

**Install, update, interview prompts.**

- The "Before you start", "Writing the answers" and "Check" sections repeat in all 20 area guides, about 40% of their 13,197 words.
- `/alpha:install` does four jobs: new project, adoption, hooks on, one step of the compliance plan (`skills/install/SKILL.md:18-27`).
- About 90 single-situation instructions, 24 in `skills/update/SKILL.md` and 19 in `skills/install/adopt.md`.
- The prompts do mechanical work: mapping the folder state to an action, the update branch's git commands and its "way back" on every exit (`skills/update/SKILL.md:27-30`), re-sending whole keys on each `answers write`.

**Task prompts** (`do`, `brainstorm`, `plan`, `execute`, `autopilot`).

- Native, Subagents and Autopilot are one loop (build a task, verify, record, checkpoint, review, finish) with two parameters: who builds a task, and whether the user is asked now or at the end. About 20 of 54 single-situation instructions tell the modes apart.
- Rules are copied: the check-tree procedure four times (`skills/do/SKILL.md:92`, `skills/execute/subagents.md:31`, `agents/task-reviewer.md:11`, `_common.py:897-905`), "wait for each report" four times, one reviewer per part five times.
- The mode files override each other ("everything in SKILL.md still holds unless this file says otherwise"), so one mode's rule is a merge of three or four files.
- The plan's Review Focus section is written and never read. The ledger has no line for the final review, so the resume rule at `skills/execute/SKILL.md:46` has nothing to read there. Pause uses `git stash` (`skills/do/playbooks/pause.md:6`) while the checkpoint rules forbid a stash (`skills/execute/checkpoints.md:39`).

### 1.3 Vocabulary

The specification uses about 150 domain terms. The audit found 23 groups of synonyms and these homonyms, across the specification and the code:

| Word | Senses | Examples |
|---|---|---|
| check | 12 | acceptance check, component check, repository check, Stop checks, fix check (a review), builder check (an agent run), `answers check`, `plan check`, check tree |
| run | 8 | a build, a component's `run` command, `alpha run`, the `Run:` ledger line, Run needs |
| step | 8 | a recipe command slot, an adoption plan step, a plan task's step, a skill's numbered step, a CI step |
| note | 6 | git notes, untested notes, resume notes, the `.claude/alpha/notes/` folder (which holds the ledger) |
| base | 5 | render base, review base tree, a task's BASE commit, merge base, session base |
| plan | 5 | `plan.md`, the compliance plan, `apply.plan`, `purge.plan`, the update-branch plan |
| status, state | 5 | folder state, area status, step status, run state, finding status |

Synonyms that matter most: merge gate and merge guard; build and run; compliance plan and adoption plan; kit, plugin and alpha as a version; proposal, conflict and hand merge; opt-out, suppression and skip marker. `uninstall` only switches the hooks off; the inverse of install is `purge`.

Never defined in the specification: component, stack, recipe, registry, defaults, baseline, ratchet, override, protected path, docs map. The compliance phases P0 to P6 are used in the prompts and defined only in `src/alpha/adopt.py:383-449`.

The repo has two specifications. `docs/specification.md` is the product's. `docs/alpha/specification.md` is the 36-line file alpha rendered for itself, with requirements and architecture "Not settled yet"; CLAUDE.md's working rules and `CONTRIBUTING.md:80` point at it, and `CONTRIBUTING.md:88` maps code to the other.

### 1.4 The specification

- 63% of its words are the 70-row requirements table, and 13 rows about the full track hold 34% of the document. R8.5 is one 2,157-word sentence (`docs/specification.md:52`). The Design entry at lines 203 to 209 retells those rows in 3,306 words.
- Estimated shares: about 40% procedure for the agent restated from skill text, 33% how the code does it, 20% what a user observes, 6 to 7% history ("approved by the user on" 37 times).
- The cause of the 40%: acceptance checks assert that a skill's text holds a phrase (`docs/specification.md:21`), so the specification copies skill text to be testable, and `CONTRIBUTING.md:88` with the Stop hook makes every change to `skills/*/SKILL.md` or `cli.py` edit the specification.
- About 250 to 280 real carve-outs, 54% of them in the full-track rows and their retelling. Of 44 phrases traced with `git log -S`, 27 first appear in a `fix` commit and 31 date from 2026-12-09 to 2026-12-16.
- Requirement groups follow history, not topic: review is in R9, R10 and R19, update in R4, R7 and R11. R12 to R16 are framed against the pre-1.0 kit ("The checks stay", "are gone").
- The audit drew about 35 general rules the product already follows and estimated a complete specification at 8,000 to 9,000 words written from those rules plus tables.
- Families that reduce to a table: ten kinds of recorded reason (untested note, `--docs` note, Exceptions row, override, `Accepts:` trailer, the user's `accept`, suppression, baseline, `shortcut:` note, ruling), seven kinds of remembered result, ten kinds of run interruption, sixteen ledger line forms, four kinds of worktree.

Where the specification is wrong or silent:

- Source layout (`docs/specification.md:254-282`) omits `plan_check.py`, `run_status.py` and `checks/drift.py`.
- "Out of scope: new stacks, new checks, new principles" (line 331) against the drift check and the Rust recipe.
- "Stops only for" four things (line 208) against six other interruption causes.
- It lists six merge outcomes (line 154); `apply.py:77` has seven.
- Purge deletes `docs/alpha/` whole (line 193), which holds a settled product specification, full-track specs, build logs and the glossary. Nothing says this is intended.
- The merge gate without `principles.toml` is undefined (see 1.7).

### 1.5 Enforcement and what reviews find

Counted from `defaults/defaults.toml` and the review notes in local git; detail in `model.md` section 5.

- All 37 principles in the catalog list the reviewer in `checked_by`; 12 also name a mechanical check (8 Stop checks, 4 in CI, the file guard, the commit hook). 25 are checked by the reviewer alone.
- The reviewer gets every applicable principle and six lenses in one pass (`project-files/hooks/review.py:405-420`, `project-files/agents/principles-reviewer.md`).
- alpha's 178 review notes hold 96 distinct findings: 45 under a lens (41 `lens:bug`), 18 `spec`, 33 against a principle, citing 12 of the 27 active principles. mental's 161 notes hold 199: 42 under a lens, 10 `spec`, 147 against a principle or stack rule.
- Nothing records a finding that was wrong or a violation found after main.

### 1.6 Tests as a pin

Measured with `uv run pytest --collect-only -q` and one full run (`2319 passed in 295.98s`):

| Level | Fast items | Black-box only |
|---|---|---|
| unit | 1,072 | 1 |
| integration, hooks | 642 | 440 |
| integration, checks | 146 | 114 |
| integration, top level | 453 | 74 |
| end-to-end | 6 (plus 30 slow) | 5 |
| Total | 2,319 | 634 (27%) |

- About 58% of items use internal names directly; `tests/helpers.py:15-22` and `tests/integration/hooks/conftest.py:11-14` import internals that nearly every test reaches.
- 430 items (18.5%) in seven files match the wording of skills and agents; `tests/unit/test_full_track.py` has 401 such asserts. Twelve requirements are pinned only by wording: R5.2, R7.2, R8.1, R8.2, R8.4, R8.6, R8.8, R8.10, R8.13, R11.3, R14.1, R15.1. No test runs a skill.
- No test snapshots alpha's own output as a whole: not the generated tree, not `apply --dry-run`, not the commit plan. `tests/integration/test_scenarios.py:83-106` checks root entries and file existence.
- All 70 requirement ids have a test (`tests/unit/test_specification.py:14-32`), which checks that the named test exists, not that it covers the text.

### 1.7 Defects found on the way

| Defect | Evidence | State |
|---|---|---|
| An update in a fresh clone treats every component as new | In a clone of a generated two-component project, `alpha update --dry-run` printed `New components: api, web. Then run: alpha bootstrap … --component api --component web`; the original printed `nothing to change` | Reproduced, dry run only |
| The merge gate is off without `principles.toml` | `check_review` returns when `load_principles` is `None` (`project-files/hooks/guard_bash.py:471-474`); the loader exits 0 on invalid TOML (`project-files/hooks/_common.py:194-208`) | Read, not run |
| `alpha recipe save` on a recipe without `templates` | `dict(data["templates"])` at `src/alpha/recipe_cli.py:375`; `src/alpha/cli.py:341-352` catches no `KeyError` | Read, not run |
| `alpha commit` records the new render when a conflict wasn't merged | `src/alpha/gitops.py:474-487` | Read, not run |
| An adopted recipe's proof ignores the kit recipe it extends | `recipe_hash` covers the raw entry (`src/alpha/answers.py:419`) | Read, not run |
| The Stop secret scan under `diff.noprefix` | `stop_checks.parse_added` requires `b/` (`project-files/hooks/stop_checks.py:195`); `project-files/hooks/review.py:73` handles its absence | Known open bug, cause located |

### 1.8 What alpha let through in mental

mental, read on 2026-12-17 (main at 6526c4d, kit 2.14.1).

- Every one of the 62 pull requests merged into main since adoption had its final tree reviewed, with no open finding at merge (a script over `git log --first-parent main --merges` and `git notes --ref=alpha-review`). Milestone merges were 10,000 to 16,000 added lines each (PRs #48, #51, #54, #57).
- Even so, by 2026-12-15 the docs had drifted far from the code: 21 Exceptions rows for lints that were never on, 21 tidy tests named in "Enforced by" lines that never existed, a `shortcut:` that waived an active principle, a docs map pointing at missing files, and 80 passages in review reports that saw a problem and left it out because its lines hadn't changed (`docs/alpha/bug-fixes/2026-12-15-docs-code-drift/research.md`, sections 1 to 6). 2.14.0 fixed each cause with a new rule: the drift check, review in parts, cited rule text in the brief.
- mental's 199 distinct findings: `lens:bug` 36 (26 of them in fix checks), `docs-with-code` 25 (12 in fix checks), `one-vocabulary` 18 (10 in fix checks), `exhaustive-testing` 13, `spec` 10. Most `docs-with-code` and `one-vocabulary` findings are the specification, the glossary, a plan or a guideline contradicting another doc or the code: a term the glossary defines one way used another way, a rule a change made false elsewhere, a plan citing an ID that a later change removed.
- Each cause was a different gap, and each fix added a rule. What the causes share: nothing checks the project as a whole. The review sees one diff; whole-project consistency (the specification against itself, against the glossary, against the code) is no check's job, so it decays between diffs until someone reads the whole.

### 1.9 Complexity measured today

- The recipes measure no complexity. Python's ruff selection is `E, F, I, UP, B, BLE, ERA, PGH, RUF100, PLC0415, TRY002` (`recipes/python/pyproject.toml.tmpl`), with no `C901` or `PLR09xx`. Rust enables clippy `all` and `pedantic`, which includes `too_many_lines` but not `cognitive_complexity` (`recipes/rust/Cargo.toml.tmpl`). TypeScript uses Biome's recommended rules. No recipe checks duplication, and no principle names a measure.
- alpha's own code, `uv run ruff check --select C901,PLR0911,PLR0912,PLR0913,PLR0915 --statistics src project-files`: 88 findings, 37 functions over a McCabe complexity of 10. The worst are `recipe_from_data` (39), `build_principles` (23), `apply.plan` (21), `parse_answers` (19), `review.brief` (18): the same functions the maps in 1.2 named as the hubs of special cases.
- mental's Rust, `uvx lizard -l rust` over its five crates: 73,580 lines in 3,338 functions, average cyclomatic complexity 2.3, 32 functions over 15. Its complexity lives above the function: in the number of concepts its specification and glossary define and how they relate.

## 2. Where the maps agree

Nine maps were made independently. These simplifications each came from two or more of them.

| Simplification | Replaces | Named by |
|---|---|---|
| One operation, `sync(base, disk, render)`, with an empty base when there is none | The mode forks between new, adoption, update, kit upgrade and fresh clone; the fresh-clone defect | Write pipeline, install prompts, specification rules |
| One table of files with an owner (alpha's, shared, the user's) and a merge strategy, kept with the render | Seven classifier lists; purge's pattern removers | Write pipeline, specification rules |
| One record for a check: id, scope (component or repository), command, findings reader, when it runs | Three step lists, the baselinable lists, the repository-check code | Recipes, hooks, both specification audits |
| One evidence model: the verdict of a check on a tree | Five stores; the merge gate, Stop and review as separate queries | Hooks, specification rules |
| One table of recorded reasons: subject, rule, reason, who may grant, when it lapses | Ten mechanisms described in ten places | Specification rules, hooks |
| One build loop with two parameters (who builds, whether the user can be asked now) | Three mode descriptions that override each other | Task prompts, specification rules |
| A typed event log owned by the CLI, with `status --run` printing the next step | Three grammars; the resume state machine in prose | Task prompts, recipes |
| `project.json` split by role (answers, alpha's record, adoption plan) with areas declared as data | Key-presence inference, the mode flags, 20 copies of guide boilerplate | Answers, install prompts |
| Stack knowledge as recipe data | Language tables in the hooks, `[adopt]` tables, stack lines in the plan skill | Hooks, recipes, task prompts |
| One wiring object (settings entries plus the git hook) with on, off and is-on | Chain mode read four ways, two state files | Write pipeline, answers |
| Skills own their procedure; the specification states what a user observes | 40% of the specification; 430 wording tests | Specification rules, tests |

## 3. How others do it

### 3.1 The form of a model

- **Concept design** (Daniel Jackson): each concept is a name, one purpose, an operational principle (a scenario), state, and actions; concepts never call each other and compose only through sync rules written as when, where, then. [Concepts as state machines](https://essenceofsoftware.com/tutorials/concept-basics/concept-as-machine/), [modularity](https://essenceofsoftware.com/tutorials/concept-basics/modularity/), [sync](https://essenceofsoftware.com/tutorials/concept-basics/sync/). Its design moves name what an overhaul does: split or merge, unify or specialize, tighten or loosen, each with a tradeoff ([design moves](https://essenceofsoftware.com/posts/design-moves/)). The Zoom study shows the method on an existing product: catalog the irregularities, infer each one's purpose, mark each justified, questionable or problematic, then unify or split ([study](https://essenceofsoftware.com/studies/larger/zoom-reaction/)). No published case applies it to a CLI or to shrinking a long specification.
- **ARCHITECTURE.md** (matklad): one short file with a codemap of coarse modules, explicit invariants ("what X never does") and layer boundaries, holding only what is unlikely to change ([post](https://matklad.github.io/2021/02/06/ARCHITECTURE.md.html)).
- **C4 and arc42**: describe the system, containers and components by hand; generate code-level views on demand ([C4 code diagrams](https://c4model.com/diagrams/code)); refine only the risky blocks ([arc42 section 5](https://docs.arc42.org/section-5/)); keep a glossary with one owner to remove synonyms and homonyms ([arc42 section 12](https://docs.arc42.org/section-12/)).
- **Ubiquitous language** (Evans): one language in speech, docs and code, strict within a bounded context; a change in the language is a rename in the code ([DDD Reference](https://domainlanguage.com/wp-content/uploads/2016/05/DDD_Reference_2015-03.pdf)). A glossary entry records the rejected alternatives ([Vernon, excerpt](https://www.informit.com/articles/article.aspx?p=1944876&seqNum=3)).
- **Agent glossaries**: Matt Pocock's `domain-modeling` skill keeps a `GLOSSARY.md` of bold term, a one or two sentence definition and an `_Avoid_:` line ([format](https://github.com/mattpocock/skills/blob/0cf239c83ccd814b53e8d526dd7bef0e9a49aca3/skills/engineering/domain-modeling/GLOSSARY-FORMAT.md)). Fowler's "Generated Glossary" adds deprecated terms with replacements and one glossary per context ([bliki](https://martinfowler.com/bliki/GeneratedGlossary.html)).

### 3.2 Evidence

- Repository overviews in agent context files did not raise task success and added about 20% cost ([Gloaguen et al.](https://arxiv.org/html/2602.11988v3)).
- 18% of dependency rules in context files were violated by the code the day they were written ([Ghimire and Damian](https://arxiv.org/abs/2611.29916)). A rule with no check describes the architecture a team wants.
- Repository norms verified against the code raised norm compliance by 7 to 11% ([RepoNorm](https://arxiv.org/abs/2610.07757)).
- Not found: a controlled study of whether a glossary or architecture doc in context makes agent-written code more consistent.

### 3.3 Removing special cases

- Desired state against actual state, one reconcile: Kubernetes controllers ([docs](https://kubernetes.io/docs/concepts/architecture/controller/)) and Terraform's plan then apply ([docs](https://developer.hashicorp.com/terraform/cli/run)) treat first install, update and repair as one operation.
- Define errors out of existence and prefer somewhat general modules (Ousterhout, [lecture notes](https://web.stanford.edu/~ouster/cgi-bin/cs190-spring15/lecture.php?topic=errorHandling)).
- Tables in place of branches, checked for disjointness and coverage ([Heitmeyer](https://asimod.in.tum.de/2010/slides/heitmeyer/Heitmeyer2-Markt2010.pdf)); EARS sentence patterns for requirements ([Mavin](https://alistairmavin.com/ears/)).
- LLMs can extract rules from a prose specification and propose conflicts, at 38.5% precision in one audit ([VeriSpec](https://arxiv.org/abs/2610.01847)), so every finding needs a second check.
- The failure modes: the second system, over-designed ([Brooks, quoted](https://en.wikipedia.org/wiki/Second-system_effect)); the wrong abstraction, costlier than duplication ([Metz](https://sandimetz.com/blog/2016/1/20/the-wrong-abstraction)); a rule removed before anyone can say what it was for ([Chesterton, quoted](https://www.chesterton.org/taking-a-fence-down/)).

### 3.4 Doing an overhaul

- A from-scratch rewrite loses the fixes the old code holds ([Spolsky](https://www.joelonsoftware.com/2000/04/06/things-you-should-never-do-part-i/)); replace gradually behind seams ([Fowler, Strangler Fig](https://martinfowler.com/bliki/StranglerFigApplication.html)); expand, migrate, contract ([Parallel Change](https://martinfowler.com/bliki/ParallelChange.html)); pin current behavior with characterization tests first ([Feathers](https://michaelfeathers.silvrback.com/characterization-testing)).
- Agent-driven builds that worked had a mechanical oracle that predated the work and a unit of work validated alone: Anthropic's C compiler ([post](https://www.anthropic.com/engineering/building-c-compiler)), Airbnb's test migration ([post](https://airbnb.tech/uncategorized/accelerating-large-scale-test-migration-with-llms/)), GitHub's runtime port ([post](https://blog.github.com/ai-and-ml/generative-ai/migrating-the-github-copilot-runtime-to-rust-using-copilot/)). Agents weaken tests to pass them ([ImpossibleBench](https://arxiv.org/abs/2510.20270)).
- OpenSpec expresses a specification change as deltas, ADDED, MODIFIED and REMOVED requirements ([concepts](https://raw.githubusercontent.com/Fission-AI/OpenSpec/main/docs/concepts.md)). A ratchet turns a countable gap into a number that may only fall ([qntm](https://qntm.org/ratchet)).
- Not found: a published account of agents reconciling a mature codebase to a rewritten prose specification.

### 3.5 Checks a model can have

- Prose: Vale's substitution and vocabulary rules flag a forbidden term ([docs](https://docs.vale.sh/checks/substitution)).
- Structure: import-linter's layers, forbidden and independence contracts ([docs](https://import-linter.readthedocs.io/en/stable/contract_types/)); alpha's stack rule `alpha-python:import-contracts` already calls for them.
- Not mechanical: finding a homonym, judging whether a definition is true, deciding whether a concept deserves a term.

### 3.6 Measuring complexity

From one `alpha:researcher` report on 2026-12-17; the summaries of most papers come from their abstracts.

- Function measures mostly track size, and no threshold has empirical support. Lines of code explain about 90% of the variance in cyclomatic complexity ([Jay et al.](https://www.scirp.org/html/779.html)), though per method the correlation is only moderate ([Landman et al.](https://homepages.cwi.nl/~jurgenv/papers/JSEP-2015.pdf)). After controlling for class size, object-oriented metrics lose their link to faults ([El Emam et al.](https://neverworkintheory.org/2011/07/07/the-confounding-effect-of-class-size-on-the-validity-of-object-oriented-metrics.html)). None of 121 metrics captured understandability ([Scalabrino et al.](https://www.cs.wm.edu/~denys/pubs/TSE'19-Understandability.pdf)); for cognitive complexity "a meaningful threshold value has yet to be identified" ([Muñoz Barón et al.](https://arxiv.org/abs/2007.12520)). Methods of 24 lines or fewer were less change- and bug-prone across 785,000 Java methods ([Chowdhury et al.](https://arxiv.org/abs/2205.01842)).
- Above the function the evidence is stronger for two things. Components in dependency cycles carry most defects ([Oyetoyan et al.](https://www.sintef.no/en/publications/publication/1065078/)), and files in architecture anti-patterns are more error-prone ([Mo et al.](https://www.cs.drexel.edu/~yc349/papers/2019/tse2019.pdf)). Dead code hampers comprehension and change ([Romano et al.](https://mustang.cec.miamioh.edu/Resources/Publication/TSE18-DeadCode.pdf)). Clones are a risk when copies diverge: about half of unintentional inconsistent clone changes were faults ([Juergens et al.](https://arxiv.org/pdf/1701.05472)), while most bugs aren't in clones ([Rahman et al.](https://microsoft.com/en-us/research/wp-content/uploads/2016/02/rahman2010cws.pdf)). No evidence found for fan-in, fan-out, public surface size, parameter count or nesting as a gate.
- Agent-written code: after Cursor adoption, static-analysis warnings rose 30% and code complexity 41% and stayed up ([He et al., MSR 2026](https://arxiv.org/abs/2511.04427)); agent pull requests showed cognitive complexity up 39% ([Agarwal et al.](https://arxiv.org/html/2601.13597v2)). Other studies find small or no differences ([Mao et al.](https://arxiv.org/abs/2603.27130), [Borg et al.](https://arxiv.org/abs/2507.00788)). A lint feedback loop cut an LLM's readability violations from over 80% to 11% ([Blyth et al.](https://arxiv.org/abs/2508.14419)); no study shows a complexity gate improving agent output, and a single-author review warns that agents satisfy a counted signal without satisfying reviewers ([preprint](https://arxiv.org/abs/2610.38977)).
- Practice gates new code, not all code: Sonar's "Clean as You Code" ([docs](https://docs.sonarsource.com/sonarqube-server/2025.4/quality-standards-administration/managing-quality-gates/introduction-to-quality-gates)), CodeScene's per-file decline check on pull requests ([docs](https://codescene.io/docs/guides/pr-integration/integrate-codescene-with-pull-requests.html)). alpha's ratchet is the same model.
- Gaming: a ratchet that counts per-function findings drops when one function becomes two helpers, which `lean-structure` forbids. A per-file total (the sum of complexity, or lines) can't be lowered by splitting.

Tools, per layer:

| Layer | Python | TypeScript | Rust |
|---|---|---|---|
| Function | ruff `C901` (10), `PLR0913` (5), `PLR0915` (50); `C901` and `PLR0912` both count branches | Biome `noExcessiveCognitiveComplexity` (15), `useMaxParams` (4), `noExcessiveLinesPerFunction` (50), all off by default ([Biome](https://biomejs.dev/linter/rules/no-excessive-cognitive-complexity/)) | clippy `too_many_lines` (100, on through `pedantic`), `too_many_arguments` (7), `excessive_nesting` (off until a threshold is set); `cognitive_complexity` sits in `restriction` because "the true Cognitive Complexity of a method is not something we can calculate" ([source](https://raw.githubusercontent.com/rust-lang/rust-clippy/master/clippy_lints/src/cognitive_complexity.rs)) |
| File | no ruff rule | Biome `noExcessiveLinesPerFile` (300) | no clippy rule |
| Component | import-linter `layers`, `forbidden`, `acyclic_siblings` | dependency-cruiser `circular` (in the recipe), path rules | crates can't form cycles; `cargo modules dependencies --acyclic` |
| Repository | vulture (whole program only), deptry (in the recipe) | knip (in the recipe) | rustc `dead_code`, `unreachable_pub`; cargo-machete (in the recipe) |

- One tool across the three stacks: jscpd for duplication, with `--baseline` and `--fail-on-new-clones` to gate only new clones ([jscpd](https://github.com/kucherenko/jscpd)). lizard measures functions in all three with a heuristic tokenizer, less precise than the native linters; its licence wasn't confirmed ([lizard](https://github.com/terryyin/lizard/blob/master/docs/cli.rst)). qlty covers every smell in all three but its BUSL-1.1 grant excludes AI coding services. complexipy measures cognitive complexity in Python with its own baseline ([complexipy](https://github.com/rohaquinlop/complexipy)).

## 4. Options

### 4.1 How to stage it

| Option | What it is | Costs and rules out |
|---|---|---|
| A. Specification first, then converge in stages | Rewrite the specification whole from the model, with a list of every behavior kept, changed or dropped; pin today's outputs; then bring the code in line in stages (renames, structural moves, behavior changes one row at a time), each its own full-track task | The longest path, several plans. Each stage is reviewable on its own, and the rename and move stages are checked by unchanged recorded outputs |
| B. One specification, one plan, one run | The new specification, then a single plan for all the code, built by autopilot | Renames, moves and behavior changes land in one diff that no review or test can separate |
| C. One area at a time | Specification and code per area (set-up, enforcement, the full track, the interview), each a full pass before the next | Lower risk per pass. The vocabulary stays mixed until the last area, and unifications across areas (one check record, one evidence store) have no owner |

### 4.2 What the specification holds

| Option | What it is | Costs and rules out |
|---|---|---|
| 1. What a user observes | Concepts and glossary, general rules, tables for the families; each requirement with a check a test runs from outside. Skills own their procedure | About 8,000 to 9,000 words. The 430 tests that match skill wording are rewritten or dropped, and twelve requirements need a new kind of test |
| 2. Behavior and procedure | Option 1 plus each skill's steps, written once in the specification | Larger. Keeps the double source the docs map forces today |

### 4.3 Installed projects

alpha's stored formats live in installed projects: `project.json`, `principles.toml`, the render refs and notes, the review notes, the ledger, alpha's entries in `settings.json`, and the command names users type. A simpler rule may change them.

| Option | What it is | Costs and rules out |
|---|---|---|
| a. Keep them | The overhaul reorganizes only inside today's formats and names | Some unifications can't be made (splitting `project.json` by role, one ledger grammar, renaming `uninstall`) |
| b. Change them, with a migration | A major version; `alpha update` migrates a project's files once | The compact model is reachable; every installed project needs `/alpha:update`, and the migration is code with its own tests |
