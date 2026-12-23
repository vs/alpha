---
name: purge
description: Remove alpha from a project altogether - switch its hooks off, delete its files, the docs it wrote, its agents and skills, take out what points at them from the files kept, and commit the removal as one commit. Run only when the user asks, as /alpha:purge [folder].
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/bin/alpha" *)
---

# Purge

Remove alpha from a project in one commit. The components' scaffolding (manifests, configs, tests, CI) stays, so the project still builds and tests; git history keeps everything purge deletes.

Folder argument: `$ARGUMENTS`

1. `<target>` is the folder given above, else the current working directory.
2. Tell the user what goes: `.claude/alpha/` with everything in it, the files alpha wrote in `docs/alpha/` (the specification, principles, dependency log, glossary, design language and compliance plan, edited or not), alpha's agents and skills, alpha's entries in `.claude/settings.json`, and the lines and tasks in kept files that point at them; the repository checks that ran alpha's scripts go too (the secrets check stays, without alpha's script), and in an adopted repo the baselined checks report their legacy findings again. Tell them what stays, unchanged: the task folders in `docs/alpha/` (`features/`, `bug-fixes/`, `refactorings/`, `perf/`), as records, and any other file there that alpha didn't write. Ask: "Remove alpha from <target> in one commit?" and wait for a clear yes.
3. Run `"${CLAUDE_PLUGIN_ROOT}/bin/alpha" purge <target> --trailer "<line>"` with one `--trailer` per attribution line from this session's Claude Code attribution instructions for commits. Never invent co-author lines.
4. If it refuses, show its message: a file with uncommitted changes it would touch, one in `.claude/alpha/` that git doesn't have (theirs to move or delete), or a kept file it can't clean (the file and line to fix by hand). Then run it again. When it stopped halfway, fix the cause, run the command it printed as it is, and only then purge again.
5. Report the commit it printed and its notes: the checks gone, the checks that now report legacy findings, what stays in `docs/alpha/`, and the lines whose links to a deleted file make `mise run check:links` fail. Offer to fix them, in the task folders too.
