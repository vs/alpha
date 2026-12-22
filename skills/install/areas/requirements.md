# Requirements

## Before you start

`/alpha:update` reads this guide when the user asks to settle this area, and `/alpha:install` when the user picks it in the interview; it's a product area, open until then. `<target>` is their target folder; the answers live in `<target>/.claude/alpha/project.json`. Their rules win over this guide's where they differ. Only `/alpha:install`, `/alpha:update` and `/alpha:model`, which drafts the answers from the project's docs and code, settle this area: when the user asks for it elsewhere, point to `/alpha:update <area>`.

## Purpose

Say who the product is for and what it must do, each requirement with an acceptance check that tests trace back to ("Tests are as important as the core"). A check is "Given …, when …, then …" and describes something observable a test can verify. When the domain has its own vocabulary, saying so turns on "One vocabulary": a glossary, and the same names across code, docs and UI. The answers become the Requirements section of `docs/alpha/specification.md`.

## Fields this area settles

- `requirements.target_users` - who uses it and what they need, in a sentence or two.
- `requirements.items[].id` - `R1`, `R2`, … in order; ids stay once given, so a dropped requirement leaves a gap.
- `requirements.items[].name` - two or three lowercase words joined by hyphens that say what it is about, such as `share-links`. A name stays once given: docs and tests cite the requirement as `R1 (share-links)`.
- `requirements.items[].text` - one requirement in plain words.
- `requirements.items[].acceptance` - its acceptance check: "Given …, when …, then …".
- `requirements.items[].test` - the test files that prove it, each a path from the project root, with a comma between two (`tests/unit/test_links.py`); or `Checked by: review` for what no program can test. Each file holds a test named for the requirement, as CONTRIBUTING.md's Testing says. Leave the field out while there is no test, as for every requirement of a new project: the table then shows `planned`, and the commit that writes the test fills it in.
- `requirements.domain_jargon` - `true` when the domain has its own vocabulary newcomers would trip over.
- `areas.requirements` - `"in_progress"` while you work, `"done"` at the end.

## Questions

Run these with the `alpha:grilling` skill (invoke it with the Skill tool and follow it), as a design tree in rounds. Facts first: read the value proposition, the README and any docs the project already has (an existing repo's docs often state the users and requirements); never ask what they answer.

When the project already keeps its requirements in a doc of its own, recommend linking it instead of copying them: `docs/alpha/specification.md` then holds a link where the table would be. Settle only the target users and the jargon question, and save `items` as `[]`. Once linked, a requirement is added or changed in that doc, with the user's yes. alpha checks the doc's ids and tests as it does its own table's only where it has a table with a `Test` column whose first cells read `R1 (share-links)`; offer that form, and leave the doc as it is on a no.

Round 1:

- **Target users** - draft from the value proposition and what the user said, and ask them to correct it.

Round 2 (needs the target users):

- **Requirements** - draft the few the value proposition implies, numbered after the last one already saved, and give each its name. A saved one with no name comes from an older alpha: draft one for each from its text, show them all in one list for the user to correct, and change nothing else in it. Turn each into one acceptance check, and rework any the user rejects until they agree. Keep each one observable: "the app is fast" is a performance budget, not a requirement.
- **Domain jargon** - "Does this domain have its own vocabulary that newcomers would trip over?" Explain in one line what yes turns on.

Requirements and users are per project, not kit defaults, so the override protocol doesn't apply to them.

## Writing the answers

Save every change with one call, the JSON object on one line in single quotes (write each `'` inside it as `'\''`):

`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" answers write <target> --json '{"areas": {…every area, with "requirements": "in_progress"…}}'`

Each top-level key you send replaces that key in project.json; the others stay as they are. So always send `areas` whole, with the entries you aren't changing kept. Never edit project.json directly.

1. Read `<target>/.claude/alpha/project.json`.
2. When you start asking, save `areas` with `requirements` set to `"in_progress"`.
3. When the user confirms the area, save the `requirements` object `{"target_users", "items": [{"id", "name", "text", "acceptance", "test"}], "domain_jargon"}`, every requirement already saved kept with its `test`, and `test` left out of one with no test. Keep the exact field names. For a project's own requirements doc, first copy into it, with the user's yes, each saved requirement it lacks; then `items` is `[]`, and the same call saves the whole `documentation` object with `existing.requirements` set to the doc's path from the project root. The file has to exist, committed: when it moves, commit it and save its new path.
4. In the same call, save `areas` with `requirements` set to `"done"`.

## Check

Run:

`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" answers check <target>/.claude/alpha/project.json --area requirements`

It prints `ok`, or one problem with its fix. Fix project.json (ask the user when the fix needs a decision) and re-run until it prints `ok`.
