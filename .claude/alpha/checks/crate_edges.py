"""The crate check: a Rust component's dependencies on siblings the
architecture doesn't let it call.

Usage, from the component's folder:
crate_edges.py <component> <sibling it may not call>...
Cargo resolves every way to declare a dependency by path: its kind, a target's,
a rename, one inherited from the workspace. Not seen: a sibling's crate taken by
version or git, and a crate of the component that is not in its workspace or,
when it has none, not the one in the component's own folder.
Stdlib only.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import ratchet

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
import _common

# It asks neither the network nor rustup's installer, and reads no crate the
# component depends on.
METADATA = "RUSTUP_AUTO_INSTALL=0 cargo metadata --no-deps --offline --format-version 1"
CARGO_TIMEOUT = 60
UNLISTED = (
    "The architecture doesn't list this call: remove the dependency, or add the "
    "call with /alpha:update architecture (it refuses a cycle)."
)
_QUOTES_AND_SPACES = re.compile(r"[\s\"'\\]")


def crates(component: str) -> list[dict[str, Any]]:
    """The crates cargo finds from the current folder, a workspace's all."""
    try:
        code, output = _common.run_command(METADATA, Path.cwd(), CARGO_TIMEOUT)
    except _common.TimedOut:
        sys.exit(
            f"alpha: cargo didn't finish in {CARGO_TIMEOUT} s listing {component}'s "
            "crates; run the check again."
        )
    if code == _common.NOT_FOUND:
        sys.exit(
            "alpha: cargo is not installed, so the dependencies of "
            f"{component} can't be checked. Install Rust (https://rustup.rs), then "
            "run the check again."
        )
    # Cargo's warnings are in the output too, before its one line of JSON.
    answer = [line for line in output.splitlines() if line.startswith("{")]
    if code != 0 or not answer:
        sys.exit(
            f"alpha: cargo can't list {component}'s crates (exit {code}):\n"
            f"{_common.tail(output)}\n"
            "  Fix what it names, then run the check again."
        )
    return json.loads(answer[0])["packages"]


def line_naming(manifest: str, key: str) -> int:
    """The line that starts a dependency, given as its table and name; 1 when
    none does, as in `dependencies = { … }`."""
    key = _QUOTES_AND_SPACES.sub("", key)
    table = ""
    for number, line in enumerate(manifest.splitlines(), 1):
        code = _QUOTES_AND_SPACES.sub("", line)
        if code.startswith("["):
            table = code[1:].partition("]")[0]
            code = f"{table}="
        elif table:
            code = f"{table}.{code}"
        if code.startswith((f"{key}.", f"{key}=")):
            return number
    return 1


def findings(
    root: Path, principles: dict[str, Any], component: str, unlisted: list[str]
) -> list[str]:
    def owner(rel: str | None) -> str | None:
        found = _common.component_for(rel, principles) if rel else None
        return found["name"] if found else None

    found: list[str] = []
    own = False
    for crate in crates(component):
        manifest = _common.rel_to_root(root, crate["manifest_path"])
        if (
            manifest is None
            or owner(manifest) != component
            or _common.not_code(manifest, principles)
        ):
            continue
        own = True
        text = (root / manifest).read_text(encoding="utf-8")
        for d in crate["dependencies"]:
            sibling = owner(d.get("path") and _common.rel_to_root(root, d["path"]))
            if sibling not in unlisted:
                continue
            table = f"{d['kind']}-dependencies" if d["kind"] else "dependencies"
            if d["target"]:
                table = f"target.'{d['target']}'.{table}"
            name = d["rename"] or d["name"]
            found.append(
                f"{manifest}:{line_naming(text, f'{table}.{name}')}: "
                f"structure/unlisted-call: {component} depends on {sibling} "
                f"([{table}] {name}). {UNLISTED}"
            )
    if not own:
        sys.exit(
            f"alpha: {component} holds no crate cargo knows. Fix the workspace's "
            f"`members` or the component's path in {_common.PRINCIPLES} "
            "(/alpha:update), then run the check again."
        )
    return found


def main(component: str, unlisted: list[str]) -> int:
    root = ratchet.project_root(Path.cwd())
    principles = root and _common.load_principles(root, fail_code=1)
    if not root or not principles:
        sys.exit(
            f"alpha: {_common.PRINCIPLES} is missing, so the crate check can't tell "
            "the project's components: run it in the component's folder."
        )
    found = findings(root, principles, component, unlisted)
    print("\n".join(found), end="\n" if found else "")
    return 1 if found else 0


if __name__ == "__main__":
    _common.check_python(1)
    if len(sys.argv) < 3:
        sys.exit("usage: crate_edges.py <component> <sibling it may not call>...")
    sys.exit(main(sys.argv[1], sys.argv[2:]))
