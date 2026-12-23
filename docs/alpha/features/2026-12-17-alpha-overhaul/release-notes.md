# alpha 3.0.0

alpha 3.0 checks more of what it asks for: how complex a function gets, copied and unused code, imports between components, and docs that no longer match the code. **It doesn't read a project set up by 2.x.** Each one is upgraded once, by hand, so read "Upgrading" below before you update the plugin.

## What breaks

- **2.x projects need a manual step.** Updating the plugin affects every project on your machine at once. In a project still on 2.x, 3.0's commands refuse or say alpha isn't installed, and no session offers the update. The hooks already copied into it keep running, but the 3.0 plugin can't switch them off or purge them.

- **Don't run `/alpha:install` in a 2.x project.** It takes the project for an unfinished interview.

- **Commands are renamed,** with no aliases for the old names:

  | 2.x | 3.0 |
  |---|---|
  | `/alpha:uninstall` | `/alpha:hooks-off` |
  | `alpha uninstall` | `alpha hooks off` |
  | `alpha status --run` | `alpha status --build` |
  | `alpha run record` | `alpha build record` |
  | `alpha run clean` | `alpha build clean` |

- **The check `drift` is now `consistency`.** Its rules are `consistency/<rule>`, so Exceptions rows that name `drift/<rule>` need the new name. In a project's hooks, `untested.py` is now `waiver.py`.

- **Requirements need a name,** as in `R1 (share-links)`, and their tests carry the id.

- **New checks can fail on code that passed before.** An adopted repo can keep old findings in a baseline. A project alpha set up from scratch fixes them or records an exception.

## New

- **Complexity limits.** Python, TypeScript and Rust components on alpha's own recipes limit a function's size and its number of arguments, Python and TypeScript its complexity too. They use each tool's default: for Python, complexity 10, 5 arguments and 50 statements. Python and TypeScript check on every edit; Rust now runs Clippy when Claude stops.
- **Copied and unused code.** CI fails a pull request that adds a copy of a block of code, a Python function that nothing uses, or Python code that can never run.
- **Import rules from your architecture.** List which components on the same stack may call each other and, inside a Python or TypeScript component, which packages may. An import that isn't on the list fails the component's structure check, which names it. Adopted repos keep their own import rules.
- **Docs that match the code.** The `consistency` check also reports words your glossary says to avoid, requirement ids that don't exist, and requirements no test names. A new agent, `consistency-reviewer`, looks for contradictions in the specification and glossary. A second agent must confirm each one, and none blocks a merge.
- **`/alpha:model`** drafts a project's requirements, component map and glossary from its code and docs, each item with its source. It saves only what you confirm.
- **Names beside numbers.** Requirements, plan tasks, rulings, questions and review findings all carry a short name. A hook stops Claude from asking you about "Ruling 1" without saying which one that is.
- **More facts for the reviewer.** The review brief lists the complexity findings, copies, new names and lint opt-outs a change adds.

## Fixed

- An update in a fresh clone no longer treats every component as new.
- A push to main or a pull request merge is blocked when `docs/alpha/principles.toml` can't be read. Before, that switched the review gate off.
- `alpha purge` keeps your task folders: specs, plans and build logs. 2.x deleted all of `docs/alpha/`.
- `alpha commit` refuses while a merge proposal for one of alpha's files is still open.
- The secrets scan at stop works when git's `diff.noprefix` is set.
- `alpha recipe save` no longer crashes on a recipe without templates.

## Known limits

- The generated CI runs on pushes to `main`. A project whose default branch has another name gets no run on a push to it.
- The command guard blocks an unreviewed push to main, but misses one that reaches main only through git's own settings or a rare spelling of the command.
- Some comments that switch a check off still need no Exceptions row: ruff's `# ruff: file-ignore[X]`, `disable[X]` and `ignore[X]`, `# mypy: ignore-errors` and `# pyright: <rule>=false`.

## Upgrading

1. **Bring each project to 2.14.1.** Finish any running build and any open review findings, and commit your work. `kit_version` in `.claude/alpha/project.json` says which version the project is on. If it is older, clone 2.14.1, start Claude Code in the project with that clone, whichever version of the plugin is installed, run `/alpha:update` and merge it:

   ```sh
   git clone --branch v2.14.1 https://github.com/vs/alpha ~/alpha-2.14.1
   claude --plugin-dir ~/alpha-2.14.1
   ```

2. **Update the plugin:**

   ```sh
   claude plugin marketplace update alpha
   claude plugin update alpha@alpha
   ```

3. **Split alpha's records.** 3.0 keeps your answers in `project.json`, its install record in `installed.json` and an adopted repo's steps in `adoption.json`. Do this in your own terminal, since the 2.x hooks don't let Claude write these files. From the project's root, on an up-to-date main:

   ```sh
   git switch -c chore/update-alpha
   ```

   If the branch already exists, it is left from an earlier update: once that is merged, run `git branch -D chore/update-alpha` and try again. Then run the script. It also takes out a baseline for `drift`, if the project has one; the update offers one for `consistency` instead.

   ```sh
   python3 - <<'EOF' &&
   import json
   import subprocess
   from pathlib import Path

   branch = subprocess.check_output(["git", "branch", "--show-current"], text=True)
   if branch.strip() != "chore/update-alpha":
       raise SystemExit("Nothing changed: switch to chore/update-alpha first.")
   folder = Path(".claude/alpha")
   answers = json.loads((folder / "project.json").read_text("utf-8"))
   installed = answers.pop("installed")
   del installed["mode"]
   installed["components"] = list(installed["components"])
   adoption = answers.get("adoption", {})
   plan = {key: adoption.pop(key) for key in ("survey", "steps") if key in adoption}
   if "drift" in adoption.get("baselines", []):
       adoption["baselines"].remove("drift")
       baseline = folder / "baselines/drift.json"
       if baseline.exists():
           baseline.unlink()
           if not any(baseline.parent.iterdir()):
               baseline.parent.rmdir()
       steps = plan.get("steps", [])
       plan["steps"] = [s for s in steps if s["id"] != "p5-baseline-drift"]


   def write(name, data):
       text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
       (folder / name).write_text(text, "utf-8")


   write("installed.json", installed)
   if plan:
       write("adoption.json", plan)
   write("project.json", answers)
   EOF
   git add .claude/alpha &&
   git commit -m "chore: Split alpha's records"
   ```

4. **Run `/alpha:update`** in a new session on that branch. It asks you to name each requirement, proves your own recipes again, shows what changes and commits it. Then rename the tests to the form `CONTRIBUTING.md` gives, and `drift/<rule>` in its Exceptions table to `consistency/<rule>`.

5. **Check and merge.** Run `mise install` and `mise run ci`, then open a pull request. The new hooks load in the next session.

To switch alpha off or remove it in a project you won't upgrade, use step 1's clone of 2.14.1:

```sh
~/alpha-2.14.1/bin/alpha uninstall <project>   # or:
~/alpha-2.14.1/bin/alpha purge <project>
```

`uninstall` only switches the hooks off. `purge` removes alpha, and in 2.14.1 it deletes your task folders under `docs/alpha/` too, so copy out what you want to keep.

## Every change

Each entry of the overhaul's change list that changed, dropped or renamed something.

### Changed

- C2 (folder-state-routing): `alpha status` no longer has an `old-kit` state.
- C8 (purge-keeps-task-folders): purge keeps your task folders.
- C11 (interview-offer-procedure): the specification no longer describes how the interview offers product areas; the install skill does.
- C13 (settling-product-areas): how an update settles a product area is described in the update skill.
- C14 (light-track-by-review): how `/alpha:do` works is described in its skill.
- C15 (full-track-by-review): how the full track works is described in its skills; the specification keeps what you see of it.
- C18 (named-agents-structural): tests check which agents the prompts name, not how the prompts are worded.
- C26 (update-skill-routing): how `/alpha:update` routes a request is described in its skill.
- C45 (build-stops-family): the specification lists all eight reasons a build stops, not four.
- C48 (fresh-clone-update): an update in a fresh clone finds no new components.
- C49 (gate-without-principles): an unreadable principles file blocks a merge.
- C50 (recipe-save-crash): `alpha recipe save` saves a recipe without templates, or says what is missing.
- C51 (commit-unmerged-proposal): `alpha commit` refuses while a proposal is unmerged.
- C52 (extended-recipe-proof): a recipe that extends one of alpha's is proven again when a check it takes from there changes.
- C53 (noprefix-secret-scan): the secrets scan works under `diff.noprefix`.
- C56 (merge-outcomes-seven): the specification lists all seven outcomes of a merged file, `deleted` included.
- C57 (two-specifications): alpha's own repository has one specification.
- C68 (answers-split): `project.json` is split into `project.json`, `installed.json` and `adoption.json`.
- C70 (own-files-pin): alpha's own output tests leave out the diffs of the files it copies.
- C71 (complexity-checks): complexity limits, and checks for copied and dead code.
- C72 (named-findings-hook): a review finding needs a name, and a hook checks the names in Claude's messages.
- C73 (component-edges): a Rust component's dependencies on its siblings are checked against the architecture.
- C74 (package-rule): alpha writes the import contracts between a Python component's packages.
- C75 (requirement-tests): requirements have a name and a Test column.
- C76 (consistency-record): projects get the `consistency-reviewer` agent and the hook that records its findings.
- C77 (restore-message): the advice for a broken principles file also works during a merge conflict.
- C78 (finished-state): a quiet build with no task left is `finished`, not `stopped`.
- C79 (suites-sentence): `CLAUDE.md` says the full test suites run at one "moment", not one "checkpoint".
- C80 (file-opt-outs): `# ruff: noqa`, `# flake8: noqa` and `@ts-nocheck` need an Exceptions row.
- C81 (commit-count): `alpha commit` and `alpha purge` print `Committed 1 commit`.

### Dropped

- C29 (osv-rename-once): alpha no longer renames `ignoreUntil` in an old `osv-scanner.toml`.
- C36 (dropped-features-history): the specification's notes on features removed before 1.0.
- C37 (decision-records-history): the specification's note on the old decision records.
- C54 (source-layout-section): the specification's outline of the source code.
- C55 (out-of-scope-line): an outdated line on what is out of scope.
- C58 (old-kit-steps): the steps for upgrading a project from before 1.0.
- C59 (decisions-section): the specification's list of past decisions.

### Renamed

- C6 (uninstall-to-hooks-off): `uninstall` is `hooks off`.
- C7 (guards-name-hooks-off): the hooks' messages name `/alpha:hooks-off`.
- C16 (run-to-build): a "run" of a plan is a build, in the commands too.
- C21 (fix-check-to-follow-up): a "fix check" is a follow-up review.
- C41 (drift-to-consistency): the check `drift` is `consistency`.
- C46 (ledger-lines-family): a build's record says `Build:` where it said `Run:`, and its tasks, rulings and questions have names.
- C61 (merge-guard-to-gate): the "merge guard" is the merge gate.
- C62 (untested-to-waiver): an "untested note" is a waiver.
- C63 (numbered-ids-named): alpha's own requirements are `R<n> (<name>)`, not `R<n>.<m>`.
- C64 (plan-step-to-compliance): an adopted repo's "plan steps" are compliance steps.
- C65 (adoption-to-compliance-plan): the "adoption plan" is the compliance plan.
- C66 (suppression-to-scanner-ignore): a "security suppression" is a scanner ignore.
- C69 (glossary-words): "guideline", "blocker", "escape hatch" and a few other words give way to one term each.
