# Research: how docs and code drifted apart in an adopted project

Date: 2026-12-15

Case study: `/Users/vs/workspace/mental` (alpha 2.13.1, adopted 2026-11-18), read only. "pre" is commit 25b267c, before the manual cleanup; "post" is 7ebc311, the merge of that cleanup (PR #64). Every claim below names its command or its `file:line`. Scratch scripts used for the counts are outside both repositories.

## 1. Claimed enforcement that never existed

### What mental shows

- At pre, `docs/guidelines/*.md` hold 139 `- **Enforced by:** …` lines; the cleanup removed or rewrote 8 lines and every claim naming a tidy test (28), clippy `disallowed-*` (12), mutation testing (7), fuzzing (3), nextest or `insta --check` (3) (`git grep -h "Enforced by:" <rev> -- docs/guidelines`).
- None of the 21 tidy tests they named existed: `model/tests/tidy.rs` isn't in the tree, and `git grep` finds none of `traits_have_two_impls`, `edges_are_listed`, `banned_crates`, `no_async`, `file_length`, `lockfile_allowlist` and the rest at pre.
- `clippy.toml` at pre holds only `allow-unwrap-in-tests` and `allow-dbg-in-tests`: no `disallowed-methods` or `disallowed-types` list (`git show 25b267c:clippy.toml`). `[workspace.lints.clippy]` enables `all`, `pedantic`, `unwrap_used`, `dbg_macro`, `todo`, `allow_attributes` and `allow_attributes_without_reason`; not `print_stdout`, `print_stderr` or `exit`, which are restriction lints, off unless named (`git show 25b267c:Cargo.toml`; `cargo clippy -- -W help` lists `clippy::print-stdout allow` and the restriction group).
- CONTRIBUTING.md's Exceptions table at pre has 34 rows. 21 name `clippy::disallowed_methods`, `print_stderr`, `exit` or `print_stdout` for files under `mentalc/`, `mentalvm/`, `mentaldbg/` and the test folders. None of those lints is on, and no row's file holds a matching `#[expect(…)]` or `#[allow(…)]` (`git grep -nE "#!?\[(expect|allow)\(clippy::(print_stdout|print_stderr|exit|disallowed_methods)" 25b267c` finds only research notes and guideline prose).
- The first 11 rows came in edf69f4 ("register project principles and lint exceptions", 2026-11-18), when the only `.rs` files were three `tests/setup.rs` and a research harness: every row path was future code.
- The other 13 rows hold: three tool excludes (`docs/research/*/experiments/results/` for typos, markdown and links) are in `_typos.toml:5`, `.rumdl.toml:6` and `lychee.toml:4`, and ten "heavy test" rows match real `RUN_SLOW_TESTS`/`RUN_LLM_TESTS` gating in their files.
- The reverse also fails: at pre these opt-outs have no row: `mentalc/src/backend/api.rs:156` (`clippy::cast_precision_loss`), eight `dead_code` allows in `mentalc/src/stage4/tests.rs`, `mentalc/tests/stage4.rs:717`, `model/src/record/fact.rs:520`.
- M6 ("Identity is the key", `docs/guidelines/model.md`) claimed "Enforced by: checker fixture". No `duplicate-id` code exists at pre or HEAD (`git grep -nE "duplicate-id|DuplicateId|duplicate_id" 25b267c -- ':!docs' ':!*.md'` is empty), and `model/src/jsonl.rs:118` compares with a strict `>`, so equal IDs pass. The plan that would have built it (`docs/plans/model.md` D7) was replaced in 5fbf69a on adoption day; the adoption step `p4-guidelines-refs` (d398b1a) reworded the rule's citation and kept the claim.

### What alpha does today

- The file guard lets a weakening edit through when any Exceptions row names the file, whatever the row's check (`project-files/hooks/guard_paths.py`, `recorded_exception`). A row written ahead of the code therefore pre-authorizes every future opt-out in that file.
- The guard's weakening patterns have no Rust attribute: `#[allow(`, `#[expect(` and `#![allow(` aren't in `WEAKENING` (`project-files/hooks/guard_paths.py`), so a Rust opt-out is never asked for a row.
- The guard matches its patterns in every file of a component, prose included: writing this file was blocked once because it named TypeScript's expect-error directive (2026-12-15). That is a false positive of the same guard, not one of the six causes.
- The reviewer judges only a row's reason (`project-files/agents/principles-reviewer.md`, the Exceptions bullet). `diff_checks.py` reads the table only when a baseline grows.
- Nothing reads "Enforced by" lines or any other claim that a named test or lint exists.

### How other tools handle it

- Python and TypeScript tools already fail an inline opt-out for a rule that is off or doesn't fire: ruff RUF100 reports `(non-enabled: …)` and unused codes; pyright `reportUnnecessaryTypeIgnoreComment`; mypy `--warn-unused-ignores`; ESLint `reportUnusedDisableDirectives`; TypeScript's unused expect-error directive ([RUF100](https://docs.astral.sh/ruff/rules/unused-suppression-comment/), [ESLint](https://eslint.org/docs/latest/use/configure/rules), [TS 3.9](https://www.typescriptlang.org/docs/handbook/release-notes/typescript-3-9.html)). The kit's Python recipe already selects RUF100 and sets `reportUnnecessaryTypeIgnoreComment = "error"` (`recipes/python/pyproject.toml.tmpl`).
- Rust doesn't. `#[expect(lint)]` "will be fulfilled, if a `#[warn(lint)]` attribute at the same location would result in a lint emission" ([reference](https://doc.rust-lang.org/reference/attributes/diagnostics.html#the-expect-attribute)): tested with clippy 0.1.100, `#[expect(clippy::print_stdout)]` on a printing function passes with `print_stdout` off. An `#[expect(clippy::disallowed_methods)]` with no configured list is unfulfilled, since the lint never fires. Config-level opt-outs (ruff `per-file-ignores`, Cargo `[lints]`) aren't checked by any tool found.
- `cargo clippy -- -W help` prints every lint's default level and each group's members; it ran in 0.1 s on a built scratch crate. Cargo has no print-config for the effective lint levels.
- Two-way registries are an established check: rust-lang's tidy fails when an exempted error code has a test after all ([error_codes.rs](https://github.com/rust-lang/rust/blob/main/src/tools/tidy/src/error_codes.rs)); ESLint's `Makefile.js` checks each rule has its doc and test file; pre-commit's `check-useless-excludes` fails an exclude that matches no file ([pre-commit](https://pre-commit.com/)).

## 2. A shortcut that overrode a principle

- `mentalvm/src/run.rs:83` at pre: `/// shortcut: not cryptographic; switch to blake3 if run files are shared between machines.` above a hand-written FNV-1a `model_hash` (14c685b).
- The active principle `deterministic-output` says "stable blake3 hashes over canonical bytes" (`git show 25b267c:docs/alpha/principles.toml`, line 892). Its `components` were `["model", "extract", "mentalc", "mentaldbg"]` at every tree: `mentalvm` was never in them, though the statement cites V6, a `mentalvm` rule.
- The milestone 5 spec recorded "Not blake3 ([G7]…), as the plan set: `mentalvm` depends on no hashing crate; with a `shortcut:` note in `run.rs`" as the implementer's own ruling (`git show 25b267c:docs/alpha/features/2026-12-10-milestone-5-run/specification.md`, line 247).
- The milestone 5 review (note on tree 283e8442, PR #51) saw it. The reviewer read `run.rs` whole and wrote "At that load the `shortcut:` notes hold: … and the FNV model hash in `run.rs`" (its transcript under `~/.claude/projects/-Users-vs-workspace-mental/1dbbf953-…/subagents/`).
- The rule it applied: "A deliberate shortcut marked `shortcut: …` is a decision, not a finding, unless the project's expected load already crosses its limit" (`project-files/agents/principles-reviewer.md`, the shortcut bullet; the same sentence is in `project-files/skills/audit/SKILL.md`). It weighs load only, never whether the shortcut breaks a principle.
- `execute` lets the builder rule on "conflicts, ambiguities and plan defects", the spec binding and the builder's judgment settling the rest (`skills/execute/SKILL.md`, section 2). A ruling's scope is `product` or `build`; nothing classes a ruling that departs from an active principle, so it never reaches the user. `plan`'s self-review has no step that compares a task with the principles (`skills/plan/SKILL.md`).
- Root cause: three rules together. The reviewer exempts a shortcut on load alone; `execute` lets the builder waive a principle as a `build` ruling; and a principle's `components` can silently leave out the component a cited rule is about.

## 3. A diff-only review, cut at 1,500 lines

- `review.py` cuts the brief's diff at `DIFF_LINES = 1500` (`project-files/hooks/review.py`, `_diff`), in path order, and lists the rest as "read the remaining files directly". The reviewer is told "Code that didn't change isn't in scope, unless the change breaks it".
- Every milestone merge was 10-16k added lines: PR #48 +16,261, #51 +15,273, #54 +10,660, #57 +14,672 (`git diff --shortstat <merge>^1 <merge>`). Each had 7-10 review notes, and every large brief was cut: 283e8442 (milestone 5) had 125 of 147 files past the cut; 5d59be00 (milestone 4) a 14.3k-line diff with 68 files past it.
- Path order put `docs/`, `CHANGELOG.md` and `CONTRIBUTING.md` first, so source files were the ones past the cut: in 283e8442 all of `mentalvm/src/{minimize,replay,run,search,step,trace}.rs`; in f5b2d3c4 (milestone 7) `mentaldbg/src/{command,index,journal,lib,main,session}.rs`.
- The cut is not what let either case through. The reviewers did read past-cut files by hand: milestone 5 read `run.rs` and judged the hash a valid shortcut (section 2); milestone 7 read `mentaldbg/src/session.rs` whole and never mentioned the `HashSet` at line 317.
- The `HashSet` passed because the reviewer never saw G6's text. The brief prints each principle's id, title, statement, components, params and override (`review.py`, `_principle_line`): "ordered collections only … (G6, …)". G6 itself says "no `HashMap` or `HashSet` anywhere" (`git show f5b2d3c4:docs/guidelines/README.md`, lines 117-122). The set only tests membership, with output order from a `Vec`, so no wrong output followed; and "Every finding needs a concrete case … No case, no finding" and "When you're unsure … leave it out" kept a bare rule violation from being filed.
- G6 also claimed "Enforced by: clippy `disallowed-types`", which `clippy.toml` didn't configure (section 1).
- The reviewer reads `docs/alpha/principles.toml`, `docs/alpha/specification.md` and CONTRIBUTING.md, never the project docs that define the rule IDs its principles cite.
- A second gap: files whose content equals alpha's render are left out of the review (`review.py`, `files_to_review`). In milestone 7's first review the reviewer noted "Files outside the brief's list (`mentaldbg/*`, `ci.yml`, `CLAUDE.md`, `docs/alpha/specification.md`) were not reviewed". This is by design (R10.3: alpha's own writes) and isn't one of the six causes.
- 80 passages in the review reports say a seen problem was "out of scope" because its lines didn't change: G3 naming a test that doesn't exist (283e8442), stale rule IDs in `model/tests/facts.rs` (48600f50), an old run command in CLAUDE.md (4ddba501).

### How other reviewers handle large changes

- Recall falls steeply with size: F1 drops about 28 points from PRs of 50 lines or fewer to PRs of 1,000 lines or more, "driven almost entirely by recall collapse … uniform across tools" ([CodeReviewBench](https://arxiv.org/html/2611.26942v1)); recall drops from 38% with one issue per PR to 9% with five or more ([SWR-Bench](https://arxiv.org/html/2509.01494)).
- PR-Agent clips patches to a token budget and, with `enable_large_pr_chunking`, reviews up to three chunks and reports `files_not_reviewed` and `files_partially_reviewed` ([review.md](https://raw.githubusercontent.com/qodo-ai/pr-agent/main/docs/docs/commands/review.md)). Anthropic's managed Code Review gives large changes "more agents and a deeper read" ([blog](https://claude.com/blog/code-review)). `claude-code-security-review` falls back to "use the file exploration tools", the same as alpha's cut, with the same failure.
- Rules are picked by changed-file path everywhere (CodeRabbit `path_instructions`, Greptile scoped rules, Copilot `applyTo`); none checks rules against unchanged lines of a file as a guarantee.
- Options, with cost: one agent, no cap (cheap, recall falls with size); fan out one reviewer per part under a line budget (cost grows with the change, recall holds, cross-part problems need care); rule-centric passes (cost grows with rules times size); mechanical rules for what a pattern can catch (near free per run); coverage accounting on any of them (trivial).

## 4. The fix check can't file what it sees

- The reviewer is told "Raise no new finding on a file a checked finding names" (`project-files/agents/principles-reviewer.md`, the fix-check bullet), the brief says "raise new findings only on the files under Review afresh" (`review.py`, `brief`), and `review_record.py` refuses any fix-check finding whose file isn't in the brief's `fresh` list. R9.3 in `docs/specification.md` requires this.
- Fix commit 6e6275d (2026-12-15) put a wrong claim ("the classes … equal the static ones") into CONTRIBUTING.md while fixing finding F-10293d on that file. The fix check on tree ddce236f wrote "The CONTRIBUTING.md L7 row uses the same 'equal' wording. I raise no finding there, because in a fix check a file named by a checked finding gets no new findings", and marked F-10293d fixed. CONTRIBUTING.md was corrected only because the main agent acted on that prose in 9df12bc while fixing F-8bc4ea on another file.

## 5. Docs drift has no detector

- `stop_checks.py` matches each `docs_map` key on its own, but mental's doc lists were whole folders: 6 of its 10 mappings list `docs/specification/**`, so an edit to any of the spec's 15 chapters satisfies every one of them (`git show 25b267c:docs/alpha/principles.toml`, `[docs_map]`).
- `docs_map` keys `mentalc/src/mcp.rs` and `mentalc/src/config.rs` matched no file from b224a88 (2026-11-18) to ae35e9a (2026-12-15); `git log --all` shows they never existed.
- `mentalvm/` had no mapping at all, not even its `Cargo.toml` to `docs/guidelines/mentalvm.md`; `mentalc` had 3 of 44 source files mapped, `mentaldbg` 3 of 15.
- `docs/specification.md:3` at pre said "milestones 1 to 4 of seven are built … **Date:** 2026-12-10" after milestones 5, 6 and 7 merged (075cf84, 586516a, 0005036), and the spec's own milestone table already marked them done.
- Deleting feature specs and plans in 7ebc311 left citations in non-Markdown files: `model/tests/format.rs:228` (`docs/plans/milestone-3-sample.md`), `.betterleaksignore:6-12`, `.rumdl.toml:6`, `_typos.toml:5`, `lychee.toml:4` and `docs/alpha/principles.toml:8` (`docs/research/…`). Prose citations with no path survived too: `mentaldbg/src/mcp.rs:40` "as the feature spec names them", `osv-scanner.toml:4` "(milestone 4 spec, Decisions)". lychee checks Markdown links only.
- A naive "path-looking token that doesn't exist" scan over every tracked file gives 1,426 hits at HEAD, 665 of them in `examples/`. Limited to `docs/…` tokens in non-Markdown files outside `.claude/`, comment lines only in code files, it gives 1 hit (`.gitignore`'s ignored `docs/local/`) and still catches every real case above. `git ls-files --error-unmatch` is the cheap existence test, and skipping gitignored paths removes the rest.

## 6. Adoption took aspirational docs as truth

- `skills/install/adopt.md` steps 4 and 5 read the repo's docs, run the auditor against the principles, and save findings as plan steps. No step checks a project rule's claimed enforcement against the code, and the auditor's brief has no lens for it (`agents/auditor.md`, `project-files/skills/audit/SKILL.md`).
- Mental's adoption step `p4-project-principles` (edf69f4) copied the guidelines' own principles into `docs/alpha/principles.toml` as reviewer-checked principles citing rule IDs (`deterministic-output` (G6, G7, G8, M7, X16, V6, T18), `fail-rather-than-degrade` (G11, …) and six more). Its acceptance was greps over the docs.
- No step of mental's adoption plan, in any version of project.json, builds the promised enforcement: the steps were `p4-ty-banned-crates`, `p4-guidelines-refs`, `p4-plan-layout`, `p4-timeouts`, `p4-trim-later`, `p4-golden-model`, `p4-project-principles`, `p4-diagrams`, `p4-glossary-verdicts` and three `p5-baseline-*`. `p4-ty-banned-crates` even treats "G16's banned_crates tidy test" as real.
- The guidelines' own "Mapping to alpha" table says which rules restate alpha's: G11 = `fail-helpfully` (registered again as `fail-rather-than-degrade`), T1 = `rust:tests-beside-code`, G15 = `dependency-reasons`, T2 = `tests-first-class`, G21 = `validate-at-edges`, G4, G5, C2, C4, X5, V1, V16 = `pure-core`. T16 cites alpha's `ci:mutants`, which alpha had removed three days before the adoption (49e3bf4).
- Adoption ran when the repo had four `.rs` files, so the Exceptions rows it added were for files that didn't exist yet (section 1).

## Options considered

| Cause | Option | Cost | Rules out |
|---|---|---|---|
| 1, 5 | One new mechanical check (`drift.py`) run at Stop on what changed and in CI on the whole tree | A stdlib script plus `cargo clippy -- -W help` where a Rust row needs it | Nothing; a reviewer-only fix keeps the miss rate the notes show |
| 1 | Check only that a row's path exists | Trivial | Misses mental's rows, whose paths existed by pre |
| 1 | Ask each tool for its effective config (`ruff --show-settings`, `eslint --print-config`) | One tool call per row, unstable output formats | Python and TypeScript tools already flag an opt-out for a rule that is off |
| 3 | Raise the cap, one reviewer | Cheap | Recall falls with size; doesn't give the reviewer the rule text |
| 3 | Split the brief into parts under a line budget, one reviewer per part, the tree reviewed when every part records | A part count in the brief, part-aware recording and gate | Cross-part problems need the reviewer to read callers, as it already must |
| 3 | Put the text of each cited rule in the brief | A heading scan of tracked Markdown | Nothing |
| 4 | Let the fix check file findings on the lines the fix commits changed | A hunk check in `review_record.py` | Reopening whole files, which would let a review loop |
| 2, 6 | Skill and agent text: shortcuts against a principle are findings; builders escalate; adoption verifies claims | Text and skill tests | Nothing |
