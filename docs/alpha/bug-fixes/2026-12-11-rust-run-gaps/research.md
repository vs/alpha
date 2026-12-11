# Rust run gaps: research

Ten problems an autopilot run of alpha 2.8.0 hit on a Rust Cargo workspace (the `mental` project: `model`, `extract`, `mentalc`), each checked against `main` at e67e30f. Paths are from the repository root.

## 1. `alpha commit` after an update: commits that don't build alone

Holds.

- `commit_group` sorts each written path: a component's file to `build:<name>`, the workflows to `ci`, `mise.toml` and the text-check configs to `tooling`, `CLAUDE.md` and `.claude/` to `chore`, everything else to `docs` (`src/alpha/gitops.py:38-49`). So `.gitignore` and `docs/alpha/principles.toml` land in "docs: Update the docs".
- `gitops.commit` commits the groups in a fixed order: docs, chore, tooling, one per component in the answers' order, ci, dependabot (`src/alpha/gitops.py:209-263`). `docs/specification.md:148` documents that order.
- A workspace's root files (root `Cargo.toml`, `clippy.toml`, `rust-toolchain.toml`) are named after the stack's first member, "for a collision's message" (`src/alpha/generate.py:158-164`), and the same map drives the grouping (`generate.py:195-200`). So the root `Cargo.toml` that lists the new member commits as `build(model): Update toolchain settings` (`gitops.py:162-168`, `:254`), with `Cargo.lock` (`:231-234`), before `build(<new>)` creates `<new>/Cargo.toml` (`:251-252`). `mise.toml`'s `check:component:<new>` task commits even earlier, in tooling (`:220`; the task comes from `src/alpha/render/tooling.py:102-106`).
- No body: the message is the subject and the trailers (`gitops.py:156`); `alpha commit` takes only `--trailer` (`src/alpha/cli.py:191-193`). The update skill asks for something the CLI can't do: "Say why the change was made in the message of the commit step 8 makes" (`skills/update/SKILL.md:59`), while step 8 is `alpha commit`.
- Tests: `tests/integration/test_update.py:469-494` pins the five update subjects for an added python component; `test_update.py:497-516` the update subject; `tests/integration/test_scenarios.py:143-145,202-204` and `tests/integration/test_generate.py:740-753` pin bare messages. No test adds a member to an existing Cargo workspace; `tests/integration/test_rust_workspace.py:179-206` (separate crates into a workspace) splits the same way and asserts only tracked files.
- Precedent: no generator found guarantees that each of several commits builds. Nx (`nx migrate --create-commits`, <https://nx.dev/docs/reference/nx-commands>) and Angular (`ng update --create-commits`, <https://angular.dev/cli/update>) commit per step with no build check; Renovate deliberately keeps one commit per branch (<https://docs.renovatebot.com/updating-rebasing/>); copier leaves the change uncommitted (<https://copier.readthedocs.io/en/stable/updating/>). The kernel's rule for a series is that each patch builds (<https://docs.kernel.org/process/submitting-patches.html>), checked with `git rebase -x`.

Options: (a) one commit for an update, its subject from the request and a body saying why and what; (b) keep the groups and order them by dependency, with the root files and lockfile in the new member's commit and the tooling and ci after the components; (c) one commit only when a component is added, removed, renamed or moved, groups otherwise. (b) still can't split `mise.toml` or the workflow, which change for several components at once.

## 2. Add component misses project principles and docs-map rows

Holds, as missing features.

- Principles: only the kit's principles get a `components` list, worked out from each principle's `applies` (`src/alpha/principles.py:274-293`, `:89-99`). The answers have no principles key (`src/alpha/answers.py:110-144`); a project's own principle is a hand edit to `docs/alpha/principles.toml` that the three-way merge keeps (`src/alpha/merge.py:52-74`). Nothing updates its `components`. `mental`'s principles.toml has eight such principles (`fixed-crate-graph`, `deterministic-output`, `fail-rather-than-degrade`, `no-bloat`, `one-canonical-form`, `extractors-never-guess`, `one-judge-for-every-backend`, `semantics-stay-in-the-step`). The reviewer picks a principle only when its `components` includes a touched component (`project-files/hooks/review.py:371-378`), so a principle that doesn't list the new crate is never reviewed for it.
- Docs map: CONTRIBUTING's "When these change | Update" table renders from the answers' `documentation.mappings` (`src/alpha/render/docs.py:143-162`, `src/alpha/answers.py:738-744`). `mental` has one mapping per crate, `<crate>/Cargo.toml` → `docs/guidelines/<crate>.md` (its `.claude/alpha/project.json`), so alpha can copy one for a new crate. The add-component route goes to the components guide only (`skills/update/SKILL.md:56,62`).

## 3. Setup and checks need the network

Narrower than reported.

- Every `check:component:<name>` task starts with the component's `setup` (`src/alpha/render/tooling.py:102-106`, `CHECK_STEPS` at `src/alpha/recipes.py:22`); Rust's setup is `cargo fetch` (`recipes/rust.toml:56`). CI's component job and bootstrap run it too (`src/alpha/render/ci.py:87-91`, `src/alpha/generate.py:437-440`). Nothing in alpha passes `--offline` to cargo.
- `cargo fetch` with no `--target` downloads every platform's dependencies ("If `--target` is not specified, then all target dependencies are fetched", `cargo help fetch`; <https://doc.rust-lang.org/cargo/commands/cargo-fetch.html>), while `cargo build`, `test` and `clippy` download only the host's.
- Run here (scratchpad crate depending on `tempfile = "3"`, own `CARGO_HOME`, the network cut with a dead proxy `HTTPS_PROXY=http://127.0.0.1:9`):
  - after one online `cargo fetch`: `cargo fetch` and `CARGO_NET_OFFLINE=true cargo fetch` both succeed with no network;
  - with only the crates `cargo build` downloaded: both fail, `failed to download windows-sys` ("Couldn't connect to server", or "--offline was specified");
  - `cargo fetch --offline --target host-tuple` succeeds on the host-only cache; `cargo build --offline`, `CARGO_NET_OFFLINE=true cargo test --locked` and `cargo clippy --offline --locked` succeed on it.
- So the checks work offline once setup ran online against the current `Cargo.lock`. They fail when the cache holds only what a build fetched: a task added a dependency, the hooks' `cargo test` fetched its host crates, and the check task's `cargo fetch` then wants every other platform's.
- Unfiltered `cargo metadata` also needs every platform's crates (cargo #8704, #9273); cargo-insta 1.49.0 calls it (`cargo-insta/src/cli.rs`, `handle_target_args`), so `cargo insta test` needs a full fetch or the network. cargo-llvm-cov 0.9.1 ran offline on the host-only cache.
- Bootstrap's network use is setup by nature: `rustup`, `cargo install` (`recipes/rust.toml:7-11`), `mise install`. Its `mise run ci` runs no cargo command; `ci` depends on the repository checks only (`src/alpha/render/tooling.py:107-114`), of which `check:vulns` needs the network by design (`docs/specification.md:74`, R12.2).

## 4. cargo-insta isn't pinned

Holds.

- `insta` and `cargo-insta` appear nowhere in `recipes/`, `registry/` or `src/`. A recipe has no key for a mise tool (`_RECIPE_KEYS`, `src/alpha/recipes.py:92-120`); tools reach `mise.toml` only as repository-check pins (`src/alpha/render/tooling.py:94-100`). Nothing at render time reads a project's lockfile; `render_project`'s only read of the target is a license file (`src/alpha/render/docs.py:115-118`). dependencies.md rows come from a recipe's static `[why]` (`src/alpha/render/docs.py:619-642`).
- The Stop hook already parses `Cargo.lock` for direct dependencies (`project-files/hooks/stop_checks.py:725-798`).
- mise: the short name `cargo-insta` resolves to `aqua:mitsuhiko/insta` (`mise registry cargo-insta`), a prebuilt, sha256-checked binary for macOS, Linux and Windows; `mise ls-remote aqua:mitsuhiko/insta` lists 1.49.0. `cargo:cargo-insta` compiles it unless cargo-binstall is installed (<https://mise.jdx.dev/dev-tools/backends/cargo.html>).
- Versions: cargo-insta 1.49.0's manifest pins `insta = "=1.49.0"` and switches behavior on the tested crate's insta version (`insta_version >= 1.41.0`); insta's docs state no matching rule (<https://insta.rs/docs/cli/>). Matching the two is the safe convention.
- The autopilot run-needs work merged on 2026-12-10 makes `/alpha:plan` probe every tool its steps use and ask at approval (R8.11), which would have asked about cargo-insta before the run; the user ran 2.8.0, which predates it.

## 5. diff-cover can't run locally without a download

Holds for diff-cover; cargo-llvm-cov is already pinned.

- The registry pins `pipx:diff-cover` 11.0.1 (`registry/tools.toml:687-699`); CI runs `pipx run diff-cover==11.0.1 <report> --compare-branch="origin/${BASE_REF}" --fail-under=<n>` (`src/alpha/render/ci.py:80-115`). It isn't a repository check, so it never reaches `mise.toml`. No `coverage:diff` task exists.
- cargo-llvm-cov 0.9.1 and the coverage nightly are installed by bootstrap (`cargo install --locked cargo-llvm-cov@0.9.1`, `rustup toolchain install ${coverage_toolchain}`, `recipes/rust.toml:9-10`) and in CI by taiki-e/install-action at the same version (`recipes/rust.toml:116-119`); `tests/unit/test_recipes.py:106-116` keeps the two equal. After bootstrap it runs offline.
- mise: `pipx:` is an alias of the `pypi:` backend, installed with uv when uv is available, else pipx (<https://mise.jdx.dev/dev-tools/backends/pypi.html>). diff-cover reads Cobertura or lcov (`diff-cover --help`).

## 6. Plan subjects over the commit-msg limit

Holds.

- The hook rejects a description (the text after `type(scope)!: `) over 50 characters: `MAX_DESC = 50`, `HEADER` regex (`project-files/hooks/commit_msg.py:27,29,114-115`). The same 50 is `_MAX_DESCRIPTION` in `src/alpha/gitops.py:25`.
- `alpha plan check` (`src/alpha/plan_check.py`) parses tasks (`:13`, `:33-51`), their Files and Interfaces (`:14`, `:54-83`), task references and checkpoints; it never reads the subject line under a task heading. Tests: `tests/unit/test_plan_check.py` (9 `test_R8_12_*`), `tests/integration/test_plan_check_cli.py:16`; spec R8.12 (`docs/specification.md:59`).
- The plan template's subject line is `` `<type>(<scope>): <commit subject>` `` (`skills/plan/SKILL.md:90`).

## 7. Plan self-review runs no text checks

Holds.

- The self-review (`skills/plan/SKILL.md:103-115`) has no typos or Markdown step. A generated project has `mise run check:typos` (`typos`) and `mise run check:markdown` (`rumdl check .`) (`src/alpha/repo_checks.py:135-153`, `registry/tools.toml:122-126,479-483`). `typos <file>` and `rumdl check <file>` check one file (`typos --help`, `rumdl check --help`).
- The Stop hook runs both on changed files (`project-files/hooks/stop_checks.py:597-664`), but the plan skill commits `plan.md` (`skills/plan/SKILL.md:129`) and autopilot then switches the user's checkout back to the default branch (`skills/autopilot/SKILL.md:55`), so no Stop sees it; the run's worktree has no session base, so only uncommitted files count there (`project-files/hooks/_common.py:249`).

## 8. Plan gives a task fields no code reads yet

Holds. Nothing in the plan skill speaks of fields, unused code or `-D warnings`; Rust's lint is `cargo clippy --all-targets --no-deps -- -D warnings` (`recipes/rust.toml:58`), so an unread `pub(crate)` field fails `dead_code`.

## 9. How to check a commit alone

Mostly fixed already. The run-resilience work merged today (e67e30f) added to `do`'s section 3 **Worktrees.**: a throwaway worktree for checking one commit goes in `mktemp -d` with its own build output (`CARGO_TARGET_DIR=<tree>/target`, `UV_PROJECT_ENVIRONMENT=<tree>/.venv`) and is removed with `git worktree remove --force` (`skills/do/SKILL.md:92`), and to execute that a checkpoint doesn't check earlier commits again in a separate tree (`skills/execute/SKILL.md:74`); spec R8.5, test `tests/unit/test_full_track.py:296-317`. execute and its implementer brief reach the rule through `do`'s section 3 (`skills/execute/SKILL.md:40,70`); the task-reviewer brief (the spec, the task's section and the diff, `skills/execute/SKILL.md:70`) and `agents/task-reviewer.md` don't, though `review-change` asks a bug finding to be run (`project-files/skills/review-change/SKILL.md:56`).

## 10. The principles-reviewer can't confirm its note

Partly holds.

- The reviewer ends with one json block "and nothing after it" (`project-files/agents/principles-reviewer.md:86`); `:35` says alpha's hooks record the report. The file is 99 lines against a 100-line cap (`tests/unit/test_project_skills.py:56-76`).
- `review_record.py` prints nothing on success (`project-files/hooks/review_record.py:211-216`) and sends a bad report back to the reviewer as `{"decision":"block",…}` (`:35-37`). A SubagentStop hook's output reaches only the subagent; to add context to the parent, Claude Code's hooks docs name a PostToolUse hook on the `Agent` tool, which gets the result of a foreground call only (<https://code.claude.com/docs/en/hooks>, SubagentStop).
- The callers: execute's checkpoints check `git notes --ref=alpha-review show HEAD^{tree}` (`skills/execute/SKILL.md:76`), autopilot's final review too (`skills/execute/autopilot.md:38`); execute's section 5, the final review of Native and Subagents, doesn't (`skills/execute/SKILL.md:99`).

## Docs and changelog

The product spec is `docs/specification.md`; a change to `skills/*/SKILL.md` or `src/alpha/cli.py` must touch it (`CONTRIBUTING.md:85-89`). This repo has no `CHANGELOG.md`: each version's changes go in its GitHub release notes (`CONTRIBUTING.md:123-133`). There is no `evals/` folder; skill behavior is pinned by text tests (`tests/unit/test_full_track.py`, `tests/unit/test_skills.py`, `tests/unit/test_project_skills.py`), with a 150-line cap per SKILL.md (`tests/unit/test_skills.py:361-363`; plan is 132 lines, execute 124).
