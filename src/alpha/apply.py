"""Write alpha's files into a folder: a new project, an adoption, or an update.

All three are one operation (spec, Rule 2, "One sync"): render
the answers with this kit, merge each file three ways (alpha's last render,
the file on disk, the new render), and write. A new project and an adoption
have no base; an update's base is the render alpha last committed
(alpha.rendered). alpha's own files (hooks, checks, the git hook, the copied
agents and skills) are always replaced, never proposed for a hand merge.
"""

import difflib
import re
import tomllib
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any, cast

from alpha import VERSION, adopt
from alpha.answers import (
    DEPENDENCY_LOG,
    Answers,
    DocMapping,
    area_of,
    parse_answers,
)
from alpha.defaults import Source, load_defaults
from alpha.generate import (
    PRINCIPLES_TOML,
    GenerateError,
    Rendered,
    copied_files,
    highest,
    read_text,
    render_project,
)
from alpha.gitops import (
    PROPOSALS,
    UPDATE_STATE,
    commit_group,
    digest,
    git_init,
    set_hooks_path,
    status_paths,
    update_waiting,
)
from alpha.merge import Change, classify, merge3, merge_settings, union_lines
from alpha.owners import ROWS, Row, alpha_files, row_of
from alpha.principles import workspace_members
from alpha.records import (
    ADOPTION_JSON,
    PROJECT_JSON,
    Installed,
    read_installed,
    read_record,
    record_of,
    write_installed,
    write_json,
)
from alpha.registry import load_registry
from alpha.render.docs import CHAIN_BEGIN, CHAIN_END, CHAINED_COMMIT_MSG
from alpha.rendered import Base, find_base, write_tree
from alpha.shell import git
from alpha.status import contents, numeric_version
from alpha.validate import AnswersError, prefixed

OSV_CONFIG = "osv-scanner.toml"
# osv-scanner 2.7.1 replaced an [[IgnoredVulns]] entry's ignoreUntil with
# effectiveUntil, and warns on every scan of a file that still has it.
_IGNORE_UNTIL = re.compile(r"(?m)((?:^|[{,])[ \t]*)ignoreUntil(?=[ \t]*=)")
_WRITES = ("new", "change", "merge", "conflict")
_ORDER = ("new", "change", "merge", "conflict", "deleted", "stale", "skipped")
_NOTES = {
    "merge": " (your edits kept)",
    "conflict": " (your edits overlap alpha's change: merge by hand)",
    "deleted": " (alpha no longer ships it)",
    "stale": " (alpha no longer generates it: delete it if you don't need it)",
    "skipped": " (you deleted it: alpha's change to it is left out)",
}


@dataclass(frozen=True)
class Plan:
    mode: str  # "new", "adopt" or "update"
    changes: tuple[Change, ...]
    texts: Mapping[str, str]  # the whole render, kept as the next base
    executable: frozenset[str]
    new_components: tuple[str, ...]
    groups: dict[str, str]
    installed: Installed
    notes: tuple[str, ...] = ()
    upgraded_from: str | None = None
    git_hooks: str = "alpha"
    branch: tuple[str, bool] | None = None  # where an adoption goes: `adopt.branch_for`


def _project_json(target: Path) -> dict[str, Any]:
    top = read_record(target, PROJECT_JSON)
    if top is None:
        raise GenerateError(
            f"{target} has no alpha answers ({PROJECT_JSON}). Run /alpha:install "
            "there first."
        )
    return top


def _mode(target: Path, top: Mapping[str, Any], installed: Installed | None) -> str:
    if installed is not None:
        return "update"
    adopting = "adoption" in top or (target / ADOPTION_JSON).is_file()
    return "adopt" if adopting else "new"


def _refuse_nonempty(target: Path, a: Answers) -> None:
    """Refuse a new project in a folder that holds more than an interview
    leaves there."""
    license_file = a.identity.license_file if a.identity else None
    found = [rel for rel in contents(target) if rel not in (PROJECT_JSON, license_file)]
    if found:
        raise GenerateError(
            f"{target} is not empty (found: {', '.join(sorted(found))}). A new "
            "project starts in an empty folder; /alpha:install adopts an existing "
            "repo instead (commit its files first)."
        )


def _upgraded_from(target: Path, old: str) -> str | None:
    was, now = numeric_version(old), numeric_version(VERSION)
    if was is None or now is None or was == now:
        return None
    if was > now:
        raise GenerateError(
            f"{target} was set up by alpha {old}, newer than this alpha ({VERSION}). "
            "Update alpha (claude plugin update alpha@alpha), then retry."
        )
    return old


def _logged(log: str | None) -> dict[tuple[str, str], date]:
    """The date the project's dependency log gives each (dependency,
    component) row, so a row keeps its date and a row the kit adds later gets
    the day it was logged."""
    out: dict[tuple[str, str], date] = {}
    for line in (log or "").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4:
            continue
        try:
            out[(cells[0], cells[1])] = date.fromisoformat(cells[-1])
        except ValueError:
            continue
    return out


def _base_components(base: Base | None) -> dict[str, dict[str, Any]]:
    """The components alpha's last render had, by name, from its principles."""
    if base is None or PRINCIPLES_TOML not in base.texts:
        return {}
    try:
        data = tomllib.loads(base.texts[PRINCIPLES_TOML])
    except tomllib.TOMLDecodeError:
        return {}
    comps: object = data.get("components", [])
    items = cast(list[object], comps) if isinstance(comps, list) else []
    return {
        str(c["name"]): c
        for c in (cast(dict[str, Any], i) for i in items if isinstance(i, dict))
        if "name" in c
    }


def _unbuilt(target: Path, a: Answers) -> set[str]:
    """The components alpha writes the skeleton of: on a kit or drafted recipe,
    with none of its manifests in their folder yet. A component on an adopted
    recipe is the repo's own code."""
    book = a.book()
    return {
        c.name
        for c in a.components
        if not book.get(c.stack).adopted
        and not any(
            (target / c.path / manifest).is_file()
            for manifest in book.get(c.stack).manifests
        )
    }


def _moves(
    target: Path,
    before: Mapping[str, dict[str, Any]],
    base_texts: Mapping[str, str],
    after: Rendered,
    a_paths: Mapping[str, str],
) -> dict[str, tuple[str, str]]:
    """The components whose folder moved since the last render. alpha doesn't
    move app code, so the files it wrote in the old folder must already be in
    the new one; those this render adds can't be."""
    moves: dict[str, tuple[str, str]] = {}
    for name, path in a_paths.items():
        old = before.get(name, {}).get("path")
        if not isinstance(old, str) or old == path:
            continue
        moved = {name: (old, path)}
        theirs = [
            p
            for p, n in after.component_of.items()
            if n == name and _written_as(p, after, moved) in base_texts
        ]
        there = (
            all((target / p).is_file() for p in theirs)
            if theirs
            else (target / path).is_dir()
        )
        if not there:
            raise GenerateError(
                f"The {name} component moves from {old} to {path}. alpha doesn't move "
                "app code: move its files yourself (git mv), commit, then run this "
                "again."
            )
        moves[name] = (old, path)
    return moves


def _written_as(
    path: str, after: Rendered, moves: Mapping[str, tuple[str, str]]
) -> str:
    """Where alpha wrote `path` before: its old place when its component moved."""
    name = after.component_of.get(path)
    if name is None or name not in moves:
        return path
    old, new = moves[name]
    return (PurePosixPath(old) / PurePosixPath(path).relative_to(new)).as_posix()


def _moved_lockfiles(
    target: Path, before: Mapping[str, dict[str, Any]], after: Rendered
) -> list[str]:
    """A note for each lockfile on disk the components stop using: the package
    manager wrote it, so deleting it is the user's."""
    now = {c["name"]: c for c in after.principles["components"]}
    used = {lock for c in now.values() for lock in c["lockfiles"]}
    notes: list[str] = []
    for name, c in before.items():
        for lock in cast(list[str], c.get("lockfiles", [])):
            if name not in now or lock in used or not (target / lock).is_file():
                continue
            new = ", ".join(now[name]["lockfiles"])
            notes.append(
                f"{'stale':<10}{lock} ({name} now locks its dependencies in {new}: "
                f"delete this file and the build output beside it; "
                f"`{now[name]['commands']['setup']}` writes {new})"
                if new
                else f"{'stale':<10}{lock} ({name} has no lockfile any more: delete it)"
            )
    return notes


def _package_folder(texts: Mapping[str, str], path: str) -> PurePosixPath | None:
    """The folder of the package alpha writes for the component at `path`, for
    its siblings to import; None when its recipe writes none."""
    source = PurePosixPath(path, "src")
    inits = (PurePosixPath(t) for t in texts if t.endswith("/__init__.py"))
    return next((i.parent for i in inits if i.parent.parent == source), None)


def _package_note(
    component: Mapping[str, Any], old: PurePosixPath | None, new: PurePosixPath | None
) -> str | None:
    """What to do about code when the component's package changed from `old`:
    alpha doesn't move app code."""
    name, path = component["name"], component["path"]
    if new is None:
        return old and (
            f"{name} is no longer a package its siblings import as {old.name}: run "
            f"`uv remove` in {path}/ for each sibling it depends on, and if its tests "
            f"import {old.name}, put the [build-system] table back in "
            f"{path}/pyproject.toml in place of `package = false`"
        )
    now = f"{name} is now a package its siblings import as {new.name}: move its code"
    if old is None:
        return f"{now} into {new}/"
    if old.name == new.name:
        return None
    return (
        f"{now} from {old}/ into {new}/, and rename it in their imports and "
        "dependencies"
    )


def _workspace_notes(
    target: Path,
    base_texts: Mapping[str, str],
    before: Mapping[str, dict[str, Any]],
    after: Rendered,
) -> list[str]:
    """What only the user can do when a component joins or leaves its stack's
    workspace: delete the root manifest that would still join them, carry
    their edits of a file to where it is read now, and place their code."""
    components: list[dict[str, Any]] = after.principles["components"]
    notes: list[str] = []
    shared = {rel for c in components for rel in c.get("workspace", [])}
    setup = {c["name"]: c["commands"]["setup"] for c in components}
    for name, c in before.items():
        roots = {*c.get("workspace", [])} & {*c.get("manifests", [])} - shared
        notes += [
            f"{rel} still joins the components on disk: delete it before you run "
            f"`{setup[name]}`"
            for rel in sorted(roots)
            if name in setup and (target / rel).is_file()
        ]
    by_path = {c["path"]: c for c in before.values()}
    for c in components:
        was = before.get(c["name"]) or by_path.get(c["path"])
        if was is None:
            continue
        joined: list[str] = c.get("workspace", [])
        left: list[str] = was.get("workspace", [])
        if not (joined or left):
            continue
        moved = [(prefixed(was["path"], rel), rel) for rel in joined if not left]
        moved += [(rel, prefixed(c["path"], rel)) for rel in left if not joined]
        for old, new in moved:
            disk = read_text(target / old)
            if old not in after.texts and disk not in (None, base_texts.get(old)):
                notes.append(f"{old} holds your edits: carry them into {new}")
        note = _package_note(
            c,
            _package_folder(base_texts, was["path"]),
            _package_folder(after.texts, c["path"]),
        )
        if note is not None:
            notes.append(note)
    return list(dict.fromkeys(notes))


def _left_dependency_folders(
    target: Path, before: Mapping[str, dict[str, Any]], after: Rendered
) -> list[str]:
    """A note for each dependency folder (node_modules, a virtualenv, cargo's
    target) in the folder of a component that no longer lives there, removed
    or moved: nothing ignores it any more, and its files would reach every
    check. The package manager wrote it, so deleting it is the user's."""
    markers: dict[str, str] = after.principles["dependency_folders"]
    kept = {c["path"] for c in after.principles["components"]}
    notes: list[str] = []
    for name, c in before.items():
        path = c.get("path")
        if not isinstance(path, str) or path in kept or path == ".":
            continue
        for folder, marker in markers.items():
            found = target / path / folder
            if found.is_dir() and (not marker or (found / marker).is_file()):
                notes.append(
                    f"{'stale':<10}{path}/{folder} (a dependency folder {name} "
                    f"left behind in {path}/: delete it)"
                )
    return notes


def _replaced_on_disk(target: Path) -> list[str]:
    """The files on disk under the folders a sync replaces, so it deletes one
    the kit no longer ships."""
    found: list[str] = []
    for row in ROWS:
        root = target / row.pattern
        if row.sync == "replace" and root.is_dir():
            found += [
                p.relative_to(target).as_posix()
                for p in root.rglob("*")
                if p.is_file() and "__pycache__" not in p.parts
            ]
    return found


def _effective_until(text: str) -> str | None:
    """`text` with each [[IgnoredVulns]] entry's ignoreUntil named
    effectiveUntil (`text` itself when no entry has one), or None when
    renaming the keys where they are written would change anything else (an
    entry with both keys)."""
    try:
        before = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return text  # the review-dates check names what's wrong with it
    raw: object = before.get("IgnoredVulns")
    entries = cast(list[object], raw) if isinstance(raw, list) else []
    if not any(isinstance(e, dict) and "ignoreUntil" in e for e in entries):
        return text
    expected = {
        **before,
        "IgnoredVulns": [
            {
                "effectiveUntil" if key == "ignoreUntil" else key: value
                for key, value in cast(dict[str, Any], entry).items()
            }
            if isinstance(entry, dict)
            else entry
            for entry in entries
        ],
    }
    renamed = _IGNORE_UNTIL.sub(r"\1effectiveUntil", text)
    try:
        after = tomllib.loads(renamed)
    except tomllib.TOMLDecodeError:
        return None
    return renamed if after == expected else None


def _osv_renames(target: Path, notes: list[str]) -> list[Change]:
    """A change for each tracked osv-scanner.toml that still names ignoreUntil."""
    done = git(target, "ls-files", "-z", "--", f":(glob)**/{OSV_CONFIG}")
    if done.returncode != 0:
        raise GenerateError(
            f"git ls-files failed in {target} ({done.stderr.strip()}), so alpha "
            f"can't find its {OSV_CONFIG} files. Fix that (is it a git repository "
            f'with a readable index?), then rerun "alpha update {target}".'
        )
    changes: list[Change] = []
    for rel in sorted(filter(None, done.stdout.split("\0"))):
        text = read_text(target / rel)
        if text is None or "ignoreUntil" not in text:
            continue
        renamed = _effective_until(text)
        if renamed is None:
            notes.append(
                f"{rel}: rename each ignoreUntil to effectiveUntil by hand "
                "(osv-scanner 2.7.1 deprecated it); alpha can't rename it here "
                "without changing anything else."
            )
        elif renamed != text:
            notes.append(f"{rel}: ignoreUntil renamed to effectiveUntil.")
            changes.append(Change(rel, "change", renamed))
    return changes


def _replaced(path: str, after: str | None, disk: str | None) -> Change | None:
    """alpha's own file brought to the render whole, or deleted once the kit
    no longer ships it."""
    if after is None:
        return Change(path, "deleted", None) if disk is not None else None
    if disk == after:
        return None
    return Change(path, "new" if disk is None else "change", after)


def _proposed(
    path: str, before: str | None, after: str | None, disk: str | None
) -> Change | None:
    """The user's file, which alpha never writes: alpha's change to it as a
    proposal, merged into the user's text where it can be."""
    if after is None or after in (before, disk):
        return None
    if disk is None:
        return Change(path, "skipped", None)
    return Change(path, "conflict", merge3(before or "", disk, after)[0])


def _change(
    path: str,
    before: str | None,
    after: str | None,
    disk: str | None,
    row: Row,
    notes: list[str],
) -> Change | None:
    if row.sync == "replace":
        return _replaced(path, after, disk)
    if row.sync == "never":
        return _proposed(path, before, after, disk)
    if after is not None and disk is not None and row.sync == "settings":
        merged = merge_settings(disk, after, before)
        if merged is not None:
            text, kept = merged
            notes += [f"{path}: {note}" for note in kept]
            return None if text == disk else Change(path, "merge", text)
    if (
        after is not None
        and disk is not None
        and before is None
        and row.sync == "lines"
    ):
        text = union_lines(disk, after)
        return None if text == disk else Change(path, "merge", text)
    return classify(path, before, after, disk)


def locked_versions(
    target: Path, a: Answers, defaults: dict[str, Any]
) -> dict[str, dict[str, str]]:
    """Per component, the version its lockfiles hold of each dependency its
    recipe's dependency_tools names. A workspace member's lock is the root's."""
    members = workspace_members(a, defaults)
    out: dict[str, dict[str, str]] = {}
    for c in a.components:
        recipe = a.book().get(c.stack)
        if not recipe.dependency_tools:
            continue
        found: dict[str, list[str]] = {}
        for lock in recipe.lockfiles:
            path = target / prefixed("." if c.name in members else c.path, lock)
            text = read_text(path)
            if text is None:
                continue
            try:
                packages: object = tomllib.loads(text).get("package", [])
            except tomllib.TOMLDecodeError as e:
                raise GenerateError(
                    f"{path} isn't valid TOML: {e}; fix it or run cargo "
                    "generate-lockfile, then run alpha update again."
                ) from None
            if not isinstance(packages, list):
                continue
            for package in cast(list[object], packages):
                if not isinstance(package, dict):
                    continue
                entry = cast(dict[str, object], package)
                name, version = entry.get("name"), entry.get("version")
                if name in recipe.dependency_tools and isinstance(version, str):
                    found.setdefault(cast(str, name), []).append(version)
        if found:
            out[c.name] = {name: highest(v) for name, v in found.items()}
    return out


def principles_missing(
    principles: Mapping[str, Any], kit_ids: Collection[str], name: str
) -> list[str]:
    """The ids of the project's own principles (those the kit doesn't write)
    that list their components and leave `name` out."""
    raw: object = principles.get("principles", [])
    ids: list[str] = []
    for entry in cast(list[object], raw) if isinstance(raw, list) else []:
        if not isinstance(entry, dict):
            continue
        p = cast(dict[str, object], entry)
        pid, components = p.get("id"), p.get("components")
        if (
            isinstance(pid, str)
            and pid not in kit_ids
            and isinstance(components, list)
            and name not in components
        ):
            ids.append(pid)
    return ids


def _owner(path: str, folders: Mapping[str, str]) -> str | None:
    """The component whose folder holds `path`, the innermost one; a root
    component's folder holds every path, so it names none."""
    holding = [
        (len(folder), name)
        for name, folder in folders.items()
        if folder != "." and path.startswith(f"{folder}/")
    ]
    return max(holding)[1] if holding else None


def _renamed(doc: str, old: str, new: str) -> str:
    """`doc` with each folder and the file stem named `old` named `new`."""
    *folders, file = doc.split("/")
    if PurePosixPath(file).stem == old:
        file = PurePosixPath(file).with_stem(new).as_posix()
    return "/".join([*(new if f == old else f for f in folders), file])


def docs_rows(
    mappings: Sequence[DocMapping], folders: Mapping[str, str], new: Mapping[str, str]
) -> list[tuple[str, list[str], list[str]]]:
    """Each new component's copy of a docs-map row of one existing component
    (`folders`, by name): every path in that component's folder and a doc
    that names it, as a folder or a file stem. A row whose paths and docs
    the map already has is left out."""
    mapped = {(path, doc) for m in mappings for path in m.paths for doc in m.docs}
    rows: list[tuple[str, list[str], list[str]]] = []
    for m in mappings:
        owners = {_owner(path, folders) for path in m.paths}
        owner = owners.pop() if len(owners) == 1 else None
        if owner is None:
            continue
        cut = len(folders[owner]) + 1
        for name, folder in new.items():
            docs = [_renamed(doc, owner, name) for doc in m.docs]
            paths = [prefixed(folder, path[cut:]) for path in m.paths]
            row = (name, paths, docs)
            pairs = {(path, doc) for path in paths for doc in docs}
            if docs != list(m.docs) and not pairs <= mapped and row not in rows:
                rows.append(row)
    return rows


def _new_component_notes(
    target: Path, a: Answers, kit_ids: Collection[str], new: Sequence[str]
) -> list[str]:
    """What only the user can settle for the new components: the project's
    own principles that leave them out, and the docs-map rows to copy."""
    notes: list[str] = []
    text = read_text(target / PRINCIPLES_TOML)
    if text is not None:
        try:
            principles = tomllib.loads(text)
        except tomllib.TOMLDecodeError as e:
            notes.append(
                f"{PRINCIPLES_TOML} isn't valid TOML ({e}), so alpha can't name the "
                f"principles {', '.join(new)} may need: fix it, then run alpha "
                "update --dry-run again."
            )
        else:
            for name in new:
                ids = principles_missing(principles, kit_ids, name)
                if ids:
                    notes.append(
                        f"{name} isn't in the components of these principles alpha "
                        f"doesn't write: {', '.join(ids)}. Add it in "
                        f"{PRINCIPLES_TOML} to each that applies to it."
                    )
    mappings = a.documentation.mappings if a.documentation else ()
    folders = {c.name: c.path for c in a.components}
    rows = docs_rows(
        mappings,
        {n: f for n, f in folders.items() if n not in new},
        {n: folders[n] for n in new},
    )
    for name, paths, docs in rows:
        row = f"{', '.join(paths)} → {', '.join(docs)}"
        missing = [doc for doc in docs if not (target / doc).is_file()]
        notes.append(
            f"Docs map for {name}, once {', '.join(missing)} exist: {row}"
            if missing
            else f"Docs map for {name}: {row}"
        )
    return notes


def _preexisting(
    target: Path, installed: Installed | None, texts: Mapping[str, str]
) -> tuple[str, ...]:
    """The rendered paths the folder held before alpha's first sync: the user's
    for good. Once alpha's files are on disk too, only the record can tell."""
    if installed is not None:
        return installed.preexisting
    return tuple(sorted(rel for rel in texts if (target / rel).exists()))


def _refuse_uncommitted(
    target: Path, touched: Collection[str], a: Answers, new: Collection[str]
) -> None:
    """Refuse a sync over uncommitted work: in a file alpha writes or deletes,
    or in the folder of a new component, whose files the user must place."""
    dirty = status_paths(target, *touched, command="apply") if touched else []
    if dirty:
        raise GenerateError(
            f"Commit or stash your changes to {', '.join(dirty)} first: alpha "
            "merges its changes into the committed files."
        )
    for c in a.components:
        if c.name in new and c.path != ".":
            theirs = status_paths(target, c.path, command="update")
            if theirs:
                raise GenerateError(
                    f"Commit or move your files in {c.path}/ first "
                    f"({', '.join(theirs[:5])}), then run alpha update "
                    f"{target} again."
                )


def full_render(
    after: Rendered, copies: Mapping[str, Path]
) -> tuple[Rendered, frozenset[str]]:
    """Every file alpha writes: the render `after` with the kit's copied
    files (`generate.copied_files`) added, and which of them are executable."""
    texts = dict(after.texts)
    for rel, src in copies.items():
        if rel in texts or rel in after.component_of:
            raise GenerateError(
                f"{rel} is both rendered and copied by the kit. Report this bug."
            )
        texts[rel] = src.read_text(encoding="utf-8")
    executable = frozenset(
        rel for rel, src in copies.items() if src.stat().st_mode & 0o111
    )
    return replace(after, texts=texts), executable


def plan(target: Path, plugin_root: Path, source: Source, today: date) -> Plan:
    """What `write` would change, and why. Writes nothing."""
    if not target.is_dir():
        raise GenerateError(
            f"{target} is not a folder. Create it, then run /alpha:install."
        )
    top = _project_json(target)
    installed = read_installed(target)
    mode = _mode(target, top, installed)
    if (target / UPDATE_STATE).exists():
        raise GenerateError(update_waiting(target, "run this again"))
    prior = installed or Installed(VERSION, today, (), ())
    upgraded_from = _upgraded_from(target, prior.kit_version)
    base = find_base(target)
    before_comps = _base_components(base)
    try:
        # A scoped override may outlive its component; it then applies to nothing.
        a = parse_answers(top, target, former={*before_comps, *prior.components})
    except AnswersError as e:
        area = area_of(e.where)
        raise GenerateError(
            f"Revisit the {area} area: {e}"
            if area
            else f"Fix {record_of(e.where)}: {e}"
        ) from None
    if mode == "new":
        _refuse_nonempty(target, a)
    if mode == "adopt":
        adopt.check_adoptable(target, top)
    branch = adopt.branch_for(target) if mode == "adopt" else None
    defaults = load_defaults(source)
    copies = copied_files(plugin_root)
    after, executable = full_render(
        render_project(
            target,
            a,
            defaults,
            prior.on.year,
            today,
            _logged(read_text(target / DEPENDENCY_LOG)),
            registry=load_registry(source),
            locked=locked_versions(target, a, defaults),
        ),
        copies,
    )
    texts = after.texts
    preexisting = _preexisting(target, installed, texts)
    keep = set(preexisting)
    notes: list[str] = []
    changes: list[Change] = []
    on_disk = set(_replaced_on_disk(target))
    base_texts = base.texts if base else {}
    moves = _moves(
        target,
        before_comps,
        base_texts,
        after,
        {c.name: c.path for c in a.components},
    )
    alphas = alpha_files(copies, base_texts)
    for path in sorted(set(texts) | set(base_texts) | on_disk):
        row = row_of(path, alphas, keep)
        before = base_texts.get(_written_as(path, after, moves))
        disk = read_text(target / path)
        change = _change(path, before, texts.get(path), disk, row, notes)
        if change is not None and (change.text is None or change.text != disk):
            changes.append(change)
    if mode == "update":
        changes += _osv_renames(target, notes)
    touched = [c.path for c in changes if c.kind in (*_WRITES, "deleted")]
    fresh = (
        {c.name for c in a.components} - before_comps.keys()
        if base is not None
        else _unbuilt(target, a)
    )
    new_components = tuple(c.name for c in a.components if c.name in fresh)
    if mode != "new":
        _refuse_uncommitted(target, touched, a, new_components)
    record = Installed(
        VERSION,
        prior.on,
        tuple(dict.fromkeys([*prior.components, *(c.name for c in a.components)])),
        preexisting,
    )
    return Plan(
        mode=mode,
        changes=tuple(changes),
        texts=texts,
        executable=executable,
        new_components=new_components,
        groups={p: commit_group(p, after.component_of) for p in touched},
        installed=record,
        notes=tuple(
            notes
            + _moved_lockfiles(target, before_comps, after)
            + _left_dependency_folders(target, before_comps, after)
            + _workspace_notes(target, base_texts, before_comps, after)
            + (
                _new_component_notes(
                    target, a, {p["id"] for p in defaults["principles"]}, new_components
                )
                if new_components
                else []
            )
        ),
        upgraded_from=upgraded_from,
        git_hooks=a.git_hooks or "alpha",
        branch=branch,
    )


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")


def write(target: Path, p: Plan) -> list[str]:
    """Write the plan; returns notes for the user."""
    notes: list[str] = []
    if p.mode == "new":
        git_init(target)
    if p.branch is not None:
        notes.append(f"On branch {adopt.switch_to(target, *p.branch)}.")
    for c in p.changes:
        path = target / c.path
        if c.kind == "deleted":
            path.unlink(missing_ok=True)
        elif c.kind == "conflict" and c.text is not None:
            _write(target / PROPOSALS / c.path, c.text)
        elif c.kind in _WRITES and c.text is not None:
            _write(path, c.text)
            if c.path in p.executable:
                path.chmod(0o755)
    tree = write_tree(target, p.texts, set(p.executable))
    write_installed(target, p.installed)
    if p.mode in ("new", "adopt"):
        if p.git_hooks == "alpha":
            set_hooks_path(target)
        else:
            notes.append(
                "Your hook manager stays in charge of git's hooks: its commit-msg "
                f"hook must call `{CHAINED_COMMIT_MSG}`, between `{CHAIN_BEGIN}` "
                f"and `{CHAIN_END}` lines."
            )
    write_json(
        target / UPDATE_STATE,
        {
            "kind": p.mode,
            "groups": p.groups,
            "new_components": list(p.new_components),
            "conflicts": {
                c.path: digest((target / c.path).read_bytes())
                for c in p.changes
                if c.kind == "conflict" and (target / c.path).is_file()
            },
            "render_tree": tree,
        },
    )
    for c in p.changes:
        if c.kind == "conflict":
            notes.append(f"{c.path}: merge by hand; proposal: {PROPOSALS}/{c.path}")
    return notes


def describe(p: Plan, target: Path, bootstrap_flags: str = "") -> str:
    count = sum(c.kind in (*_WRITES, "deleted") for c in p.changes)
    if not p.changes and not p.new_components and p.mode == "update":
        return "alpha update: nothing to change"
    verb = {"new": "alpha apply", "adopt": "alpha apply (adoption)"}.get(
        p.mode, "alpha update"
    )
    kit = f" (kit {p.upgraded_from} to {VERSION})" if p.upgraded_from else ""
    lines = [f"{verb}{kit}: {count} file{'' if count == 1 else 's'} to change"]
    for c in sorted(p.changes, key=lambda c: (_ORDER.index(c.kind), c.path)):
        lines.append(f"  {c.kind:<10}{c.path}{_NOTES.get(c.kind, '')}")
    lines += [f"  {note}" for note in p.notes]
    if p.new_components and p.mode != "new":
        flags = bootstrap_flags or " ".join(
            f"--component {n}" for n in p.new_components
        )
        lines.append(
            f"New components: {', '.join(p.new_components)}. Then run: "
            f"alpha bootstrap {target} {flags}"
        )
    return "\n".join(lines)


def plan_diff(p: Plan, target: Path) -> str:
    out: list[str] = []
    for c in p.changes:
        if c.kind not in ("new", "change", "merge") or c.text is None:
            continue
        disk = read_text(target / c.path) or ""
        out += difflib.unified_diff(
            disk.splitlines(keepends=True),
            c.text.splitlines(keepends=True),
            f"a/{c.path}",
            f"b/{c.path}",
        )
    return "".join(out)
