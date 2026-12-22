---
name: model
description: Draft a project's model from its docs, code and tests - its requirements with the tests that prove them, its component map with calls and packages, and its glossary with avoided words and code names - each item with the file and line it comes from, save what the user confirms in alpha's answers, and update the project from them. Use when the user asks to draft, build, fill in or refresh the requirements, the component map or the glossary from what the project already holds. Run as /alpha:model [requirements, components or glossary].
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/bin/alpha" *)
---

# Model

Draft what a project's docs, code and tests already say about it: its requirements, its component map and its glossary. You draft, the user confirms or corrects. It settles the same two areas as `/alpha:update requirements` and `/alpha:update architecture`; here the recommendations come from evidence.

Request: `$ARGUMENTS`: empty for all three parts, else the ones it names.

## 1. Start

`<target>` is the current working directory, or the folder `$ARGUMENTS` names. Run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" status <target>`:

- `installed` or `hooks-off`: read `${CLAUDE_PLUGIN_ROOT}/skills/update/SKILL.md` and do its step 1, reading its dry run as for a request. Then do sections 2 to 6 here.
- `interview`, sent here by `adopt.md` of `/alpha:install`: an adoption. Do sections 2 to 4 only, then go back there.
- Anything else: point to `/alpha:install`, and stop.

Read `<target>/.claude/alpha/project.json` and the guides of the parts, `${CLAUDE_PLUGIN_ROOT}/skills/install/areas/requirements.md` and `${CLAUDE_PLUGIN_ROOT}/skills/install/areas/architecture.md`. They hold the fields, the questions and how to save; section 3 only says what counts as evidence.

## 2. Read the project

List the files with `git ls-files`, leaving out `not_code` folders, lockfiles and generated files. Read in this order: the README, the changelog and any requirements doc or glossary; the other docs; the manifests; each component's entry points and public names (commands, routes, screens, exported functions); the test names; then code, where a draft item needs it.

When that is more than you can read in full (about 200 code files, or 40,000 words of docs), dispatch `alpha:researcher` agents, at most four at a time: one for the docs, described `Model: docs`, and one per component, described `Model: <component>`. Each prompt gives the target, its part, the path of this file with the order to follow section 3, and the result wanted: at most 20 items, each with its `file:line` and that line quoted, and what it didn't read. Then open only the lines they cite.

## 3. Draft

Every item shows its source, `<file>:<line>`. Open that line before you show the item: when it doesn't say what the item says, fix the item or drop it. Where the docs and the code disagree, show both lines and ask. Leave out what a doc marks as planned, later or an idea, unless the user wants it as a planned requirement. A part the project says too little about stays short: say what is missing, never fill it in.

**What is saved stays.** Keep every saved item as it is, its id, name, test and wording included. Change one only to fill a field it leaves empty (`test`, `packages`, `avoid`, `code`, a missing `name`) or where a source contradicts it, and show the change as before and after. Name in one line each saved item you found no source for; it stays unless the user drops it.

**Requirements.**

- A requirement is something a user of the product can observe, the files it writes and the API it offers included, found in a doc, a test or the running behavior. How it is built, a rule for contributors and a tool's setting are none. Mark one found only in code `code only`: it may be an accident.
- One per behavior, at most 20 new ones, the most used first. Say what you left out.
- Write the acceptance check from what the doc promises, before you look for its test, and never narrow it to fit one.
- Tests or docs may already cite ids no saved requirement has. Give each such id to the requirement its test or doc describes, leave a gap where nothing says what one meant, and number the rest after the highest. An id used for something else, such as an experiment, is a finding once requirements are saved: ask what to rename.
- `test` takes only a file holding a test already named for the requirement, as the guide says. When a test runs the acceptance check under another name, show `<file>:<line>` as a rename; `test` takes the file once the user agrees to it, in an adoption only when its step is done. When it runs only a part of the check, leave it `planned` and say what is untested. A test that skips itself without a setting counts: name the setting.

**Component map.**

- A component's responsibility says what its code does, in one sentence.
- A call is a dependency in the manifest, an import, a request to the other's address, a message on a queue it reads, or a start of its program: one source line each. The check then allows an import of it too, so say so when the project's docs forbid one. Two components that only read and write the same files don't call each other: name the files in their responsibilities. A dependency only tests use counts for a Rust component, whose check reads the manifest.
- List apart each dependency nothing imports and, where calls are saved, each one found but not saved or saved but not found.

**Glossary.**

- At most 8 new terms, those a newcomer would misread first.
- A term is a word the project's docs or code use in a sense of their own. A word in its everyday sense or a library's isn't one, nor is a component's name.
- The meaning is the one the docs give, else what the code does, marked `code only`. When a word is used in two senses, show both lines and ask which one keeps it.
- Draft `avoid` only where the project calls one idea by two names, with a line for each. Look the word up as the guide says, count the lines that hold it, inside names too, with `git grep -ic <word> -- ':!.claude'`, and show the count: each use is a finding until it is renamed.
- Draft `code` only from a definition you opened, spelled as it is there.

**A doc of the project's own** (`documentation.existing`) holds its part itself: draft only what it lacks or gets wrong, as edits in its own form, and offer the table the guide names. The checks read avoided words, code names and tests only from that table: when the user doesn't take it, leave those out.

## 4. Confirm and save

Go part by part: requirements, components, glossary. Show the draft in groups of at most ten items, each with its source and `new` or `changed`, as the `alpha:grilling` skill's plain-text draft; then ask what the part's guide still needs (target users, domain jargon, packages, contract). Save after each area, as its guide's "Writing the answers" says, and run its check.

Save only what the user confirmed, beside everything already saved. An item they pass over isn't saved; name it in the report. When the check asks for something they didn't confirm, such as a responsibility for each component when they took only terms, save the confirmed items and set the area back to `open`, unless it was `done` before: the docs don't show them yet, and the next run starts from them. That one stays `done`, since reopening it takes its settled text out of the docs and switches its principles off: leave out what the check refuses, and name it in the report. Never leave an area `in_progress`: no update runs while one is.

In an adoption, change no code and no doc: each agreed rename, and each edit to the project's own doc, becomes a P6 step in the form `adopt.md`'s section 5 gives, saved in `adoption.steps` when it is agreed, with the steps already there. When a term has `avoid` or `code`, recommend adding `consistency` to `adoption.baselines`, so the uses the repo has today pass.

## 5. Update the project

1. Do the update skill's step 5. When the dry run prints nothing to change though the user confirmed something (items of an area left `open`, edits to the project's own doc), don't take its way back: go on, leaving out step 6's update and step 8's commit command, which have nothing to do, and commit a changed `.claude/alpha/project.json` by hand with point 2's edits.
2. After the user's yes, make the edits they agreed to outside alpha's files: rename the tests, replace the avoided words, edit the project's own doc. Run the tests you renamed, and commit the edits as step 6 there commits stale files.
3. Do its step 6, then run `python3 .claude/alpha/checks/consistency.py` from the project's root. Fix each finding it prints: in the project's file, committed after point 4, or, when the draft was wrong, in the answer and in the same cell of the doc by hand, since the next update waits for this one's commit.
4. Do its steps 7 and 8, but do point 5 before the switch back to another branch.
5. When your agent list has `consistency-reviewer`, have two of them look for contradictions, as section 2 of the project's `.claude/skills/audit/SKILL.md` says. Settle each confirmed finding with the user, in the doc or through the answers, do points 1 to 4 once more for what changed, and only then switch back. When the list lacks it, the agent is new here: say that a new session can run it, when the user asks for a consistency review.

## 6. Report

As the update skill's step 9, and: what was saved, by part; what the user passed over; the requirements still `planned`; and what you didn't read.
