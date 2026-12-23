# Architecture

## Before you start

`/alpha:update` reads this guide when the user asks to settle this area, and `/alpha:install` when the user picks it in the interview; it's a product area, open until then. `<target>` is their target folder; the answers live in `<target>/.claude/alpha/project.json`. Their rules win over this guide's where they differ. Only `/alpha:install`, `/alpha:update` and `/alpha:model`, which drafts the answers from the project's docs and code, settle this area: when the user asks for it elsewhere, point to `/alpha:update <area>`.

## Purpose

Keep the design as simple as the problem allows ("Simplest sufficient architecture"): one sentence of responsibility per component, and the calls between them, and between the packages inside one when it has several. When a component calls one of another stack, their interface is defined once, in a contract file ("Contracts are the source of truth"); alpha treats changes there as risky for review. Components of one stack may import each other, which needs no contract. When there is more than one component, or the domain has its own jargon, a glossary keeps one name per idea across code, docs and UI ("One vocabulary").

## Fields this area settles

- `architecture.components[].name` - one entry per component, by name.
- `architecture.components[].responsibility` - one sentence: what this component owns.
- `architecture.components[].calls` - names of the components it calls or imports; `[]` when none. Calls between components of one stack may not form a cycle, unless `workspace` is `false`.
- `architecture.components[].packages` - optional, for a component on the kit's `python` or `typescript` recipe: two or more folders of its code whose imports of each other are checked, each `{"name", "calls"}`. `name` is the folder's path from the component (`"src/leaf_lens_core/billing"`, `"src/billing"`); in Python a single module inside a package counts too, named without `.py`. `calls` lists the packages it imports, by those names; `[]` when none. Each listed package must exist (in Python with an `__init__.py` in every folder of its path below `src/`, and none in `src/` itself), none may be inside another, and their calls may not form a cycle, whatever `workspace` says. Leave the key out to check none.
- `architecture.contracts.format` - `openapi`, `json-schema`, `protobuf`, `graphql`, `other`, or `none` when no call crosses stacks. Two components are on one stack when their `components[].stack` is the same name, so a component on an adopted or drafted recipe is on another stack than one on the kit's.
- `architecture.contracts.paths` - the contract files or globs, relative to the project root (e.g. `"api/openapi.yaml"`); `[]` with `none`.
- `architecture.glossary[].term` - a term, unique regardless of case.
- `architecture.glossary[].meaning` - what it means here, in one sentence.
- `architecture.glossary[].avoid` - optional: words the project must not use for this term, one word or phrase of prose per entry, such as `["customer", "subscriber"]` for `member`. A word may be neither part of any term nor avoided for a second one; the check below names the clash.
- `architecture.glossary[].code` - optional: the functions, classes, types, constants or paths that realize the term, by their names in the code, such as `["Invoice", "src/billing/"]`.
- `areas.architecture` - `"in_progress"` while you work, `"done"` at the end.

## Questions

Run these with the `alpha:grilling` skill (invoke it with the Skill tool and follow it), as a design tree in rounds. Base recommendations on the value proposition, the requirements (when that area is settled) and the components.

Round 1:

- **Responsibility per component** - draft one sentence each from the requirements, and ask for all of them in one question. Push back on overlap: two components owning the same thing is a sign one is unneeded.
- **Calls** - ask only when `components_talk` is true. Recommend from the kinds (a `frontend` calls the `backend`; a `worker` is called by the `backend` through a queue; a `cli` imports a `library`). Within one stack, the check below refuses a cycle (`api` calls `core`, `core` calls `api`), naming its path: remove one of the calls, move what both need into a component of its own, or, when these calls go over HTTP or a queue, save `"workspace": false` (the components area's field). With `components_talk` false, save `calls: []` for every component without asking.
- **Packages** - ask only for a component on the kit's `python` or `typescript` recipe that has two or more package folders on disk; a new project has none yet, so skip it there. Read which of them import which, and propose the packages and their calls. Explain in one line: the component's structure check then fails when one imports another it doesn't list. Code outside the listed packages (`main.py`, `src/index.ts`) isn't checked, nor is a package left out, so name the ones you leave out. A cycle is refused, naming its path: remove one of the calls, or move what both need into a package of its own. For a Rust component, a part with calls of its own is a component of its own. When the user wants none, leave `packages` out.

Round 2 (needs the calls):

- **Contract** - ask only when a call crosses stacks. Recommend `defaults.architecture.contract_format`, with the file in the called component's folder (e.g. `api/openapi.yaml`). Explain in one line: the interface is written down once, and changes to it are reviewed as risky. When no call crosses stacks, save `{"format": "none", "paths": []}` without asking, but keep a contract saved already unless the user drops it. With `none`, no component keeps `contract` in its testing levels: when the check says to remove it, tell the user in one line and do so. If the user now says no component calls another, `components_talk` was wrong: save `components_talk` as `false` (this is the components area's field), save `calls: []` for every component and the `none` contract, and tell the user in one line.
- **Separate services** - ask only when a call within one stack goes over HTTP or messages (a `backend` and its `worker`, a web app and its API), one question for `workspace` and the contract: are these separate services, and is their interface kept in a contract file? Recommend separate services with no contract file. For separate services, save `"workspace": false`; with a contract file, save its format and paths as above. `false` holds for the whole project: when other components of one stack import each other's code or share a Rust workspace, say so, and leave the key as it is unless the user still wants it. An answer already saved isn't asked again.
- **Glossary** - ask when there is more than one component or `requirements.domain_jargon` is true. Propose 3 to 8 terms drawn from the requirements, each with a one-sentence meaning. With jargon, at least one term is required, unless the project links a glossary of its own. Otherwise save `[]` without asking.
- **Avoided words and code names** - for the terms just agreed, in the same question. Propose `avoid` only where the docs or the code already call one idea by two names, or the user says which word they don't want; propose `code` only from names you found in the code. In a new project save neither: nothing calls an idea by two names yet. When the user names an unwanted word there, say `/alpha:update architecture` adds it once the project has text of its own. Explain in one line: once any term has either, the consistency check fails on an avoided word in any doc, comment or name, on a code name the project doesn't define, and on a term nothing uses. So avoid no word the project also needs in another sense, nor one alpha's own docs use: look each up in the project's CLAUDE.md, CONTRIBUTING.md and `docs/alpha/`, and drop it when a line alpha wrote holds it, as the usual ones do (`user`, `request`, `data`, `file`, `module`, `package`, `product`, `message`, `check`, `change`, `test`). Look each term up too (`git grep -iw`): one found nowhere outside the glossary needs a use, or leaves it. When the user wants none, leave both out.

When `documentation.existing.glossary` names the project's own glossary, these fields change no file: the check reads that doc when its table's header is `| Term | Meaning | Avoid | Code |`. Offer that form there, and leave the doc as it is on a no.

When the contract format differs from `defaults.architecture.contract_format`, follow the grilling skill's override protocol (key `architecture.contract_format`). Responsibilities, calls, packages and terms are per project, not kit defaults, so the override protocol doesn't apply to them.

## Writing the answers

Save every change with one call, the JSON object on one line in single quotes (write each `'` inside it as `'\''`):

`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" answers write <target> --json '{"areas": {…every area, with "architecture": "in_progress"…}}'`

Each top-level key you send replaces that key in project.json; the others stay as they are. So always send `areas` whole, with the entries you aren't changing kept. Never edit project.json directly.

1. Read `<target>/.claude/alpha/project.json`.
2. When you start asking, save `areas` with `architecture` set to `"in_progress"`.
3. When the user confirms the area, save the `architecture` object `{"components": [{"name", "responsibility", "calls", "packages"}], "contracts": {"format", "paths"}, "glossary": [{"term", "meaning", "avoid", "code"}]}`, with one component entry per component, `packages` only where the component has some, and `avoid` and `code` only where the term has some. Keep the exact field names.
4. In the same call, save `areas` with `architecture` set to `"done"`.

## Check

Run:

`"${CLAUDE_PLUGIN_ROOT}/bin/alpha" answers check <target>/.claude/alpha/project.json --area architecture`

It prints `ok`, or one problem with its fix. Fix project.json (ask the user when the fix needs a decision) and re-run until it prints `ok`.
