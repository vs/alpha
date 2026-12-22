"""What an update leaves to the user when components join, leave or are renamed
in their stack's workspace: alpha moves no app code and runs no package manager."""

import os
import re
import tomllib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, cast

from alpha.generate import read_text
from alpha.validate import prefixed

# Each note says what changed, then what to do.
NOTES = {
    "joined": "{name} is now a package its siblings import as {module}: move its "
    "code into {new}/, and import it by that name in its own code and tests",
    "renamed": "{name} is now a package its siblings import as {module}: move its "
    "code from {old}/ into {new}/, and import it by that name everywhere",
    "left": "{name} is no longer built as a package: in {path}/pyproject.toml, "
    "replace [tool.uv] `package = false` with the [build-system] table that `git "
    "show HEAD:{path}/pyproject.toml` has, and keep every file in {old}/",
    "add": "{name} depends on {sibling}, now in its workspace: in {path}/, run "
    "`{command}`",
    "remove": "{name} depends on {sibling}, which left its workspace: in {path}/, run "
    "`{command}`",
    "root": "{root} still joins the components on disk: delete it before you run "
    "`{setup}`",
    "own root": "{root} still joins the components on disk: before you run "
    "`{setup}`, take its workspace tables out and keep the rest (what you added to "
    "those tables goes in each component's own {root})",
    "lock": "{lock} lists the packages that changed: last, run `{setup}` in {path}/",
    "edits": "{old} holds your edits: carry them into {new}",
}


@dataclass(frozen=True)
class Move:
    """A component before and after the update, as the principles file has it,
    with the folder of the package alpha writes for it, if it writes one; the
    user has moved both to where the component is now."""

    was: Mapping[str, Any]
    now: Mapping[str, Any]
    old: PurePosixPath | None
    new: PurePosixPath | None

    @property
    def left(self) -> list[str]:
        return [] if self.now.get("workspace") else self.was.get("workspace", [])

    @property
    def joined(self) -> list[str]:
        return [] if self.was.get("workspace") else self.now.get("workspace", [])


def _package_folder(texts: Mapping[str, str], path: str) -> PurePosixPath | None:
    source = PurePosixPath(path, "src")
    inits = (PurePosixPath(t) for t in texts if t.endswith("/__init__.py"))
    return next((i.parent for i in inits if i.parent.parent == source), None)


def _project(folder: PurePosixPath) -> str:
    """The project name uv gives the package in `folder`."""
    return folder.name.replace("_", "-")


def component_moves(
    before: Mapping[str, Mapping[str, Any]],
    components: list[dict[str, Any]],
    base_texts: Mapping[str, str],
    texts: Mapping[str, str],
) -> list[Move]:
    """Each component that was there before, by its name or, renamed, by its
    folder."""
    by_path = {c["path"]: c for c in before.values()}
    return [
        Move(
            was,
            c,
            old and PurePosixPath(c["path"], "src", old.name),
            _package_folder(texts, c["path"]),
        )
        for c in components
        if (was := before.get(c["name"]) or by_path.get(c["path"])) is not None
        for old in [_package_folder(base_texts, was["path"])]
    ]


def _code_notes(target: Path, m: Move) -> Iterator[str]:
    names = {"name": m.now["name"], "path": m.now["path"], "old": m.old, "new": m.new}
    if m.new is not None:
        if m.old is None or m.old.name != m.new.name:
            kind = "renamed" if m.old else "joined"
            yield NOTES[kind].format(**names, module=m.new.name)
    elif (
        m.old is not None
        and m.was["stack"] == m.now["stack"]
        and any(f.stat().st_size for f in (target / m.old).rglob("*.py"))
    ):
        yield NOTES["left"].format(**names)


def _edit_notes(
    target: Path, m: Move, base_texts: Mapping[str, str], texts: Mapping[str, str]
) -> Iterator[str]:
    """The user's edits of a file that the workspace's root or the component
    had and the other has now; the root manifest has notes of its own."""
    was, now = m.was["path"], m.now["path"]
    moved = [(prefixed(was, r), prefixed(now, r), r) for r in m.joined]
    moved += [(r, r, prefixed(now, r)) for r in m.left if r not in m.was["manifests"]]
    for before, old, new in moved:
        disk = read_text(target / old)
        if old not in texts and disk not in (None, base_texts.get(before)):
            yield NOTES["edits"].format(old=old, new=new)


def _root_notes(
    target: Path, m: Move, base_texts: Mapping[str, str], texts: Mapping[str, str]
) -> Iterator[str]:
    for root in m.left:
        disk = read_text(target / root)
        if root in m.was["manifests"] and root not in texts and disk is not None:
            kind = "root" if disk == base_texts.get(root) else "own root"
            yield NOTES[kind].format(root=root, setup=m.now["commands"]["setup"])


def _table(data: Mapping[str, Any], *keys: str) -> dict[str, Any]:
    for key in keys:
        value: object = data.get(key)
        data = cast("dict[str, Any]", value) if isinstance(value, dict) else {}
    return dict(data)


def _flags(manifest: Mapping[str, Any], package: str) -> list[str]:
    """uv's option for each list of a pyproject.toml that has `package`."""
    project = _table(manifest, "project")
    lists: dict[str, object] = {"": project.get("dependencies")}
    for option, groups in (
        ("--optional", _table(project, "optional-dependencies")),
        ("--group", _table(manifest, "dependency-groups")),
    ):
        lists.update({f"{option} {name}": entries for name, entries in groups.items()})
    named = re.compile(rf"{re.escape(package)}(?![\w.-])")
    return [
        flag
        for flag, entries in lists.items()
        if isinstance(entries, list)
        and any(named.match(str(e)) for e in cast("list[object]", entries))
    ]


@dataclass(frozen=True)
class Packages:
    """The packages alpha writes, each to its component's folder: before the
    update and after it, and those it renames to the component's folder."""

    before: Mapping[str, str]
    after: Mapping[str, str]
    renamed: Mapping[str, str]


def _repairs(
    m: Move, sources: Mapping[str, Any], packages: Packages
) -> Iterator[tuple[str, str, str]]:
    """For each sibling the component's uv sources name in a way uv refuses
    after the update (by path in one workspace, or as a member of a workspace
    that doesn't hold it), what to do, the package its lists name now, and the
    folder to add."""
    folders = {folder: package for package, folder in packages.after.items()}
    for package in sources:
        source = _table(sources, package)
        by_path = source.get("path")
        if isinstance(by_path, str):
            folder = os.path.normpath(f"{m.now['path']}/{by_path}")
            if m.new is not None and folder in folders:
                yield "add", package, folder
        elif source.get("workspace") is True and package in packages.before:
            if m.new is not None and package in packages.after:
                continue
            yield "remove", package, ""
            if m.new is not None and package in packages.renamed:
                yield "add", package, packages.renamed[package]


def _source_notes(target: Path, m: Move, packages: Packages) -> Iterator[str]:
    """The uv command for each such sibling. `--frozen` changes the file alone,
    so one command doesn't fail on what the next one repairs."""
    path = m.now["path"]
    try:
        text = read_text(target / path / "pyproject.toml")
        manifest = tomllib.loads(text or "")
    except tomllib.TOMLDecodeError:
        return  # uv names what's wrong with it
    sources = _table(manifest, "tool", "uv", "sources")
    for kind, package, folder in _repairs(m, sources, packages):
        what = os.path.relpath(folder, path) if folder else package
        for flag in _flags(manifest, package):
            yield NOTES[kind].format(
                name=m.now["name"],
                path=path,
                sibling=what,
                command=" ".join(filter(None, [f"uv {kind} --frozen", flag, what])),
            )


def workspace_notes(
    target: Path,
    moves: list[Move],
    before: Mapping[str, Mapping[str, Any]],
    base_texts: Mapping[str, str],
    texts: Mapping[str, str],
) -> list[str]:
    old = ((_package_folder(base_texts, c["path"]), c["path"]) for c in before.values())
    packages = Packages(
        before={_project(package): path for package, path in old if package},
        after={_project(m.new): m.now["path"] for m in moves if m.new},
        renamed={_project(m.old): m.now["path"] for m in moves if m.old and m.new},
    )
    notes: list[str] = []
    for m in moves:
        notes += _root_notes(target, m, base_texts, texts)
        notes += _edit_notes(target, m, base_texts, texts)
        notes += _code_notes(target, m)
        if packages.before.keys() != packages.after.keys():
            notes += _source_notes(target, m, packages)
    stayed = next((m.now for m in moves if m.old and m.new), None)
    if stayed is not None and packages.before.keys() - packages.after.keys():
        notes.append(
            NOTES["lock"].format(
                lock=stayed["lockfiles"][0],
                setup=stayed["commands"]["setup"],
                path=stayed["path"],
            )
        )
    return list(dict.fromkeys(notes))
