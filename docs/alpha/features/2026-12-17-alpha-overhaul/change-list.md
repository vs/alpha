# alpha 3.0: change list

Every requirement of the 2.14.1 specification (`git show a5393a7:docs/specification.md`), every carve-out family, defect and error the research found, and every rename the glossary makes, with what the new specification, now `docs/specification.md`, does with it.

- **kept**: the new specification states the same behavior.
- **merged**: the behavior is kept, stated together with others in the requirement, rule or table New names.
- **changed**: the behavior changes, or leaves the specification for a skill or the code; the user approves the row.
- **dropped**: the behavior or statement is gone; the user approves the row.
- **renamed**: the behavior is kept under a new word that reaches files or commands users see; the user approves the row.

A test that only matched a skill's wording goes with its row: the behavior it pinned stays in the skill, judged by review (Rule 27).

| ID | Verdict | Old | New | Why | Approved |
|---|---|---|---|---|---|
| C1 (new-project-setup) | kept | R1.1 | R1 (new-project) | | |
| C2 (folder-state-routing) | changed | R1.2 | R2 (folder-states) | The pre-1.0 `old-kit` state is dropped: 3.0 keeps no code for older formats, and alpha and mental are upgraded by hand (the user, 2026-12-17); how install acts in each state moves to the install skill, so its wording test goes | 2026-12-17 |
| C3 (adoption-and-root-files) | merged | R1.3, R6.3 | R3 (repo-adoption) | One requirement for what an adoption commits and what it leaves | |
| C4 (compliance-plan-steps) | merged | R1.5, R12.3 | R4 (compliance-steps), R3 (repo-adoption) | The next step and the acceptance rule are one behavior; the ratchet's tightening joins the adoption it serves | |
| C5 (hooks-back-on) | kept | R1.4 | R16 (hooks-on) | The skill's "asks nothing" wording test goes | |
| C6 (uninstall-to-hooks-off) | renamed | R2.1, R2.2 | R15 (hooks-off) | `uninstall` only switches the hooks off; the command becomes `alpha hooks off` and `/alpha:hooks-off`, beside `alpha hooks on`, and purge is the inverse of install | 2026-12-17 |
| C7 (guards-name-hooks-off) | renamed | R2.3, R2.4 | R17 (wiring-guards) | The guards' messages name `/alpha:hooks-off` | 2026-12-17 |
| C8 (purge-keeps-task-folders) | changed | R3.1, R3.2, R3.3, R3.4, research 1.4 (purge deletes `docs/alpha/` whole) | R18 (purge-removes-alpha) | purge deletes the files alpha renders under `docs/alpha/` but keeps the task folders, which hold the user's specs, plans and build logs, as records its kept-file scan doesn't read; 2.x deleted `docs/alpha/` whole | 2026-12-17 |
| C9 (update-and-kit-upgrade) | merged | R4.1, R11.2 | R8 (update-keeps-edits), R12 (new-component) | An answer change and a kit upgrade are the same sync (Rule 2); the new-component notes become their own requirement; the skill's wording test goes | |
| C10 (install-areas-only) | merged | R5.1, R5.3 | R5 (install-areas) | | |
| C11 (interview-offer-procedure) | changed | R5.2 | Rule 7 | How the interview offers each product area moves to the install skill; the specification keeps that areas stay open until settled | 2026-12-17 |
| C12 (docs-layout-together) | merged | R6.1, R6.2, R6.4 | R6 (docs-layout) | | |
| C13 (settling-product-areas) | changed | R7.1, R7.2 | R7 (product-areas) | How update researches and grills an area moves to the update skill; that only install and update settle areas is Rule 7 | 2026-12-17 |
| C14 (light-track-by-review) | changed | R8.1, R8.2 | R38 (light-track) | The light track's procedure is the do skill's; the requirement is checked by review, and its wording tests go | 2026-12-17 |
| C15 (full-track-by-review) | changed | R8.3, R8.4, R8.5, R8.6, R8.7, R8.8, R8.9, R8.10 | R39 (full-track), R40 (build-record), Rule 19, Rule 20, Rule 21 | About 11,000 words of skill procedure leave the specification for the skills; what a user observes is the task folder, the approvals and the review note; branch and worktree names are Rule 19; the wording tests go | 2026-12-17 |
| C16 (run-to-build) | renamed | R8.11 | R40 (build-record), R41 (build-clean) | A build is no longer a "run": `alpha status --run` becomes `--build`, and `alpha run record` and `clean` become `alpha build record` and `clean` | 2026-12-17 |
| C17 (plan-check-kept) | kept | R8.12 | R42 (plan-check) | | |
| C18 (named-agents-structural) | changed | R8.13 | R43 (named-agents), Rule 22 | The structural part stays tested; the wording part goes | 2026-12-17 |
| C19 (stop-and-edit-checks) | merged | R9.1, R13.1 | R19 (edit-checks), R20 (stop-checks) | | |
| C20 (merge-gate-kept) | merged | R9.2 | R22 (merge-gate) | | |
| C21 (fix-check-to-follow-up) | renamed | R9.3 | R24 (follow-up-review) | "Check" keeps one sense: a fix check becomes a follow-up review, in the brief, the notes and the prompts | 2026-12-17 |
| C22 (risk-path-accept) | kept | R9.4 | R27 (risk-accept) | | |
| C23 (review-notes-local) | merged | R10.1, R10.4 | R26 (review-notes) | | |
| C24 (review-covers-changes) | merged | R10.2, R10.3 | R23 (review-scope) | | |
| C25 (render-base-history) | merged | R11.1 | R9 (render-base), R11 (commit-groups) | | |
| C26 (update-skill-routing) | changed | R11.3, R11.4 | R11 (commit-groups) | How the update skill routes a request and merges proposals moves to the skill; the commit form stays tested | 2026-12-17 |
| C27 (version-gap-kept) | kept | R11.5 | R14 (version-gap) | | |
| C28 (update-branch-kept) | kept | R11.6 | R13 (update-branch) | | |
| C29 (osv-rename-once) | dropped | R11.7 | | 3.0 rewrites no file an older kit wrote; alpha and mental are upgraded by hand, and the review-dates finding for `ignoreUntil` goes with it | 2026-12-17 |
| C30 (setup-data-split) | merged | R12.1 | R44 (recipe-proofs), R45 (registry-freshness), R46 (user-defaults), R47 (stack-tools) | One requirement per thing a user observes | |
| C31 (checks-wired-kept) | merged | R12.2 | R33 (checks-wired), R22 (merge-gate) | The remembered test pass is the merge gate's | |
| C32 (ci-render-wired) | merged | R12.4 | R33 (checks-wired) | Per-stack permissions and lychee's retries stay, pinned by their tests | |
| C33 (project-agents-kept) | merged | R12.5 | R48 (project-agents) | | |
| C34 (hooks-wired-table) | merged | R12.6 | R21 (command-guard), R20 (stop-checks), R33 (checks-wired), R40 (build-record) | Which hook runs on which event is the Hooks table | |
| C35 (commit-message-kept) | kept | R13.2 | R34 (commit-message) | The commit skill's wording test goes | |
| C36 (dropped-features-history) | dropped | R14.1 | | History: the mutation gate, `/debt` and the evals were removed before 1.0 | 2026-12-18 |
| C37 (decision-records-history) | dropped | R15.1 | | History; the answers already refuse unknown keys | 2026-12-18 |
| C38 (no-snapshots-kept) | kept | R16.1 | R51 (no-snapshots) | | |
| C39 (not-code-kept) | kept | R17.1 | R35 (not-code) | | |
| C40 (component-run-kept) | kept | R17.2 | R49 (component-run) | | |
| C41 (drift-to-consistency) | renamed | R18.1, R18.2, R18.3, R18.4 | R29 (consistency-check) | The repository check `drift` becomes `consistency`, its rules `consistency/<rule>`, and it gains the glossary and id rules | 2026-12-17 |
| C42 (review-parts-kept) | merged | R19.1, R19.2 | R25 (review-parts) | | |
| C43 (recorded-reasons-family) | merged | research 1.4 (ten kinds of recorded reason) | Rule 13, Families: Recorded reasons | | |
| C44 (remembered-results-family) | merged | research 1.4 (seven kinds of remembered result) | Rule 12, Families: Remembered results | | |
| C45 (build-stops-family) | changed | research 1.4 (ten kinds of run interruption; "stops only for" four) | Rule 21, Families: Build states and stops | The specification said a build stops for four things; it stops for eight, all now listed | 2026-12-17 |
| C46 (ledger-lines-family) | renamed | research 1.4 (sixteen ledger line forms) | Families: Ledger lines | One grammar; `Run:` lines become `Build:` lines, and every task, ruling and question carries its name | 2026-12-17 |
| C47 (worktrees-family) | merged | research 1.4 (four kinds of worktree) | Rule 19, Families: Branches and worktrees | | |
| C48 (fresh-clone-update) | changed | research 1.7 (an update in a fresh clone treats every component as new) | R10 (fresh-clone) | Rule 2: without a render base, a component whose folder holds its recipe's manifest, or whose recipe is adopted, isn't new | 2026-12-21 |
| C49 (gate-without-principles) | changed | research 1.7 (the merge gate is off without `principles.toml`), research 1.4 (undefined in the specification) | R22 (merge-gate), Rule 10 | The gate blocks when it can't read the principles file | 2026-12-17 |
| C50 (recipe-save-crash) | changed | research 1.7 (`alpha recipe save` on a recipe without templates) | R44 (recipe-proofs) | It saves the recipe or exits 1 naming what is missing | 2026-12-18 |
| C51 (commit-unmerged-proposal) | changed | research 1.7 (`alpha commit` records the render with a conflict unmerged) | R11 (commit-groups) | `alpha commit` refuses while a proposal is unmerged | 2026-12-17 |
| C52 (extended-recipe-proof) | changed | research 1.7 (an adopted recipe's proof ignores the kit recipe it extends) | R44 (recipe-proofs) | The proof covers the kit recipe it extends | 2026-12-18 |
| C53 (noprefix-secret-scan) | changed | research 1.7 (the stop secret scan under `diff.noprefix`) | R20 (stop-checks) | Secrets are found whatever the user's diff prefixes | 2026-12-17 |
| C54 (source-layout-section) | dropped | research 1.4 (the source layout omits three modules) | | Code structure is derived when needed, never kept as prose | 2026-12-18 |
| C55 (out-of-scope-line) | dropped | research 1.4 ("out of scope: new stacks, new checks, new principles") | | It was untrue the day the drift check and the Rust recipe landed | 2026-12-18 |
| C56 (merge-outcomes-seven) | changed | research 1.4 (six merge outcomes against the code's seven) | Families: Files by owner | All seven are listed, `deleted` included | 2026-12-18 |
| C57 (two-specifications) | changed | research 1.3 (two specifications) | Rule 7 | alpha's `docs/alpha/specification.md` links to `docs/specification.md` (F3 (one-spec)) | 2026-12-17 |
| C58 (old-kit-steps) | dropped | the section "Upgrading a project an alpha before 1.0 set up" | | No project from before 1.0 remains, and 3.0 has no `old-kit` state | 2026-12-17 |
| C59 (decisions-section) | dropped | the Decisions section | | Each decision's rule is in the Rules, the tables or a requirement; its history stays in the commits | 2026-12-18 |
| C60 (design-section) | merged | the Design section (layout, answers, the pipeline, install, wiring, purge, review, hooks, CLI, storage) | Rule 1, Rule 2, Rule 3, Families: Files by owner, Commands | The design's rules and tables are the new specification's | |
| C61 (merge-guard-to-gate) | renamed | the words "merge guard" | Rule 16, R22 (merge-gate) | One name for one rule, in `CLAUDE.md`, the prompts and the code | 2026-12-17 |
| C62 (untested-to-waiver) | renamed | the words "untested note" and `untested.py` | Rule 13, R20 (stop-checks) | "Note" keeps one sense, a git note; Claude's reason that a change needs no test or doc is a waiver | 2026-12-17 |
| C63 (numbered-ids-named) | renamed | the ids `R<n>.<m>` | Rule 19 | Every requirement is `R<n> (<name>)`; tests are renamed `test_R<n>_…` by this list | 2026-12-17 |
| C64 (plan-step-to-compliance) | renamed | the words "plan step" for an adoption's steps | R4 (compliance-steps) | "Plan" keeps one sense, a full-track plan; `docs/alpha/adoption.md` says compliance step | 2026-12-17 |
| C65 (adoption-to-compliance-plan) | renamed | the words "adoption plan" in `CLAUDE.md` and `docs/alpha/adoption.md` | R4 (compliance-steps) | The plan an adoption works through is the compliance plan; "plan" keeps one sense | 2026-12-17 |
| C66 (suppression-to-scanner-ignore) | renamed | the words "security suppression" in `CLAUDE.md`, `CONTRIBUTING.md` and the decision skill | Rule 13, Families: Recorded reasons | A scanner's ignore entry is a recorded reason of its own, with its review date; "suppression" named both it and an opt-out | 2026-12-17 |
| C68 (answers-split) | changed | `.claude/alpha/project.json` holding the answers, the `installed` record and `adoption.steps` | Families: Files by owner | The answers stay in `project.json`; alpha's install record moves to `installed.json` and the compliance plan to `adoption.json` (F7 (structural-merges)) | 2026-12-17 |
| C69 (glossary-words) | renamed | the words guideline, blocker, global config, escape hatch, feature folder, sandbox, design doc and conflict file, and "regenerate" in prose | Rule 15 | The avoided words no other row covers give way to the glossary's terms in the kit's prose and names, the generated-files principle included | 2026-12-18 |
| C70 (own-files-pin) | changed | the adoption pin's `alpha apply --dry-run` entry holding the full diff of each of alpha's own copied files | F4 (output-pins) | The entry keeps each own file's outcome line but not its diff body, as F4 already leaves alpha's own files out of the files pins, so hook edits change no pin | 2026-12-21 |
| C71 (complexity-checks) | changed | R19 (edit-checks), R28 (brief-facts), R32 (no-new-clones), R33 (checks-wired) as 2.14.1 builds them: each recipe's lint without function measures, Rust's `cargo check` at stop, no `complexity` command for the brief, no `duplication` or `dead-code` repository check | R19 (edit-checks), R28 (brief-facts), R32 (no-new-clones), R33 (checks-wired) | F8 (complexity-checks): each recipe turns on its function measures at the tool's default, Rust's at stop with `cargo clippy --all-targets --no-deps -- -D warnings`, since clippy lints a crate, never one file; each recipe gives the brief its `complexity` command; jscpd and vulture join the repository checks; every scenario's pinned ruff select, Biome config, `mise.toml` and repository-checks list change; `complexity.py` and `additions.py`, which the brief reads, join every project's hooks | 2026-12-21 |
| C72 (named-findings-hook) | changed | R26 (review-notes) recording a finding with no name, R36 (item-names) and R37 (message-names) unbuilt, and a hooks table without `message_names.py` | R26 (review-notes), R36 (item-names), R37 (message-names) | F11 (item-names) and F12 (message-names): `review_record.py` sends back a finding without its `name`, which changes the pinned hook decisions, and the hooks table gains `message_names.py`, which changes the hooks pins and every scenario's `settings.json` | 2026-12-21 |
| C73 (component-edges) | changed | R31 (component-edges) unbuilt for Rust: a project's checks folder without `crate_edges.py` | R31 (component-edges) | F9 (component-edges): the structure check of a Rust component runs `crate_edges.py`, which fails a dependency on a sibling the architecture doesn't let it call. Every project gets the file with alpha's other checks, so the adoption pin's two `alpha apply --dry-run` entries each count one file more and list it | 2026-12-22 |
| C74 (package-rule) | changed | the Python recipe's `import-contracts` rule in a project's `CLAUDE.md` and principles file, which says to write import-linter contracts by hand and add `lint-imports` to the `structure` command | R31 (component-edges) | F9 (component-edges): alpha renders the contracts from the packages the architecture lists, so the rule says to list them with `/alpha:update architecture`; the two pins of a scenario with a Python component, `python-ml-single/files.txt` and `web-ts-plus-python-api/files.txt`, show the new text; the adoption pin keeps the old one, since alpha refuses `packages` for an adopted recipe and renders no contracts there | 2026-12-22 |
| C75 (requirement-tests) | changed | a project's requirements table with a bare id and no `Test` column, and CONTRIBUTING.md's Testing sentence that a test names its requirement id | R36 (item-names), R29 (consistency-check), R6 (docs-layout) | F11 (item-names): a requirement in the answers needs a `name` and may name its `test`, so the table's first cell reads `R1 (share-links)` and a `Test` column shows the test files, or `planned` while there are none, and the Testing sentence gives the form of a test's name per language. Only the table's header, divider and requirement rows and that sentence change, in the four pins that show them: `python-ml-single/files.txt`, `web-ts-plus-python-api/files.txt`, `rust-cli/files.txt` and `adoption/commands.txt` | 2026-12-22 |
| C76 (consistency-record) | changed | R30 (consistency-review) unbuilt, a project without a consistency reviewer, and a hooks table without `consistency_record.py` | R30 (consistency-review), R48 (project-agents), R21 (command-guard) | F14 (consistency-review): every project gets the agent `consistency-reviewer.md` and the hook `consistency_record.py`, which keeps its findings in `.claude/alpha/state/consistency.json`; they are fixed like a review's and never block a merge. The new SubagentStop entry shows in `settings.json` in the four pins that hold it, `python-ml-single/files.txt`, `web-ts-plus-python-api/files.txt`, `rust-cli/files.txt` and `adoption/commands.txt`, and the last one's two `alpha apply --dry-run` entries list the two new files and count them | 2026-12-22 |
| C77 (restore-message) | changed | the messages about a principles file that can't be read which say to fix the file or run `git checkout docs/alpha/principles.toml` | Rule 23, R20 (stop-checks), R34 (commit-message) | Git refuses that command in a merge conflict. Every such message says to fix the file with an edit, or to restore it with `git checkout HEAD -- docs/alpha/principles.toml`, and what that drops; the pinned `principles-not-toml` cases of the commit-msg hook, `session_start.py` and `stop_checks.py` change | 2026-12-22 |
