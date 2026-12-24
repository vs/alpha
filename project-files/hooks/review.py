"""alpha's principles review, kept in git notes on the trees it reviewed.

The review runs before work reaches main, and at the checkpoints a
full-track plan marks (alpha's spec, R22 (merge-gate) to
R26 (review-notes)).
Reviewing a tree adds a note to that tree object under refs/notes/alpha-review.
The last review is HEAD's tree's, else the newer of the first noted tree
in the branch's history since main and the newest note recorded for the
branch, which a rebase may have taken out of that history. Only the files
the branch changed since that review are reviewed, and a review's findings
are the only thing that blocks after it: the next review is a follow-up
review, which judges them and reviews afresh only the changed files no
finding names, so a fix never starts another full review. A change too
large for one reviewer is reviewed in parts of at most PART_LINES diff
lines, one reviewer per part, and counts as reviewed once every part is
recorded. The notes stay local; another clone reviews again.

Usage, from the project root: review.py brief [--part <k>], or review.py parts
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any, NamedTuple, cast

sys.path.insert(0, str(Path(__file__).parent))
import _common
import waiver

SCRIPT = ".claude/alpha/hooks/review.py"
NOTES_REF = "alpha-review"
RENDERED_REF = "alpha-rendered"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
MAIN_REFS = (
    "refs/remotes/origin/HEAD",
    "refs/remotes/origin/main",
    "refs/remotes/origin/master",
    "refs/heads/main",
    "refs/heads/master",
)
STATUSES = ("open", "fixed", "accepted")
IDENTITY = {
    "GIT_AUTHOR_NAME": "alpha",
    "GIT_AUTHOR_EMAIL": "alpha@localhost",
    "GIT_COMMITTER_NAME": "alpha",
    "GIT_COMMITTER_EMAIL": "alpha@localhost",
}


class ReviewError(Exception):
    """The review can't run as things are; the message says what to do."""


def _run(
    root: Path, *args: str, stdin: str | None = None, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str] | None:
    # quotepath off: non-ASCII names as they are; showSignature off: no
    # signature checks in log output
    config = ("-c", "core.quotepath=false", "-c", "log.showSignature=false")
    limit = _common.GIT_READ_TIMEOUT
    return _common.run_git(root, *config, *args, limit=limit, stdin=stdin, env=env)


GIVE_A_PLAIN_NO = {"rev-parse", "merge-base", "notes", "grep"}  # by exit 1


def _git(root: Path, *args: str) -> str | None:
    """What git printed, or None for its plain no: a ref, a common commit, a
    note or a match that doesn't exist. Raises ReviewError when git can't
    answer."""
    proc = _run(root, *args)
    if proc is not None and proc.returncode == 0:
        return proc.stdout
    if proc is not None and proc.returncode == 1 and args[0] in GIVE_A_PLAIN_NO:
        return None
    why = _common.git_error(proc, _common.GIT_READ_TIMEOUT)
    # The paths after a `--` can be hundreds.
    shown = args[: args.index("--")] if "--" in args else args
    raise _unanswered(root, args[0], why, *shown)


def _unanswered(root: Path, command: str, why: str, *shown: str) -> ReviewError:
    return ReviewError(
        f"git {command} failed ({why}), so alpha can't tell what there is to "
        f"review. {_common.git_advice(root, *shown)}"
    )


def main_base(root: Path) -> str | None:
    """Where this branch leaves main: the merge base with the first main ref
    that exists, or None when the repository or the branch has none."""
    if not _git(root, "rev-parse", "--verify", "-q", "HEAD"):
        return None
    for ref in MAIN_REFS:
        if _git(root, "rev-parse", "--verify", "-q", ref):
            out = _git(root, "merge-base", "HEAD", ref)
            return out.strip() if out else None
    return None


def tree_of(root: Path, commit: str | None) -> str:
    out = (
        _git(root, "rev-parse", "--verify", "-q", f"{commit}^{{tree}}")
        if commit
        else None
    )
    return out.strip() if out else EMPTY_TREE


def current_branch(root: Path) -> str:
    return (_git(root, "branch", "--show-current") or "").strip()


def _noted(root: Path, ref: str) -> dict[str, str]:
    """The objects a notes ref annotates, each with its note's blob."""
    out = _git(root, "notes", f"--ref={ref}", "list") or ""
    pairs = (line.split() for line in out.splitlines())
    return {p[1]: p[0] for p in pairs if len(p) == 2}


def read_note(root: Path, obj: str) -> dict[str, Any] | None:
    out = _git(root, "notes", f"--ref={NOTES_REF}", "show", obj)
    return _parsed_note(out) if out else None


def _parsed_note(text: str | bytes) -> dict[str, Any] | None:
    """The note, unless an open finding in it has no name, as before alpha
    3.0: that review is run again."""
    try:
        data: object = json.loads(text)
    except ValueError:
        return None
    note = cast("dict[str, Any]", data) if isinstance(data, dict) else None
    return note if all("name" in f for f in open_findings(note)) else None


def write_note(root: Path, tree: str, note: dict[str, Any]) -> None:
    text = json.dumps(note, indent=2, sort_keys=True)
    proc = _run(
        root,
        "notes",
        f"--ref={NOTES_REF}",
        "add",
        "-f",
        "-F",
        "-",
        tree,
        stdin=text,
        env=IDENTITY,
    )
    if proc is None or proc.returncode != 0:
        detail = "it is missing, or took too long" if proc is None else proc.stderr
        raise ReviewError(f"git couldn't record the review on {tree}: {detail.strip()}")


def waiting_parts(note: dict[str, Any] | None) -> list[int]:
    """The parts of a review in parts whose reports aren't recorded yet."""
    count: object = note.get("parts") if note else None
    if note is None or not isinstance(count, int):
        return []
    done: object = note.get("recorded_parts")
    recorded = cast("list[object]", done) if isinstance(done, list) else []
    return [k for k in range(1, count + 1) if k not in recorded]


def _complete_notes(root: Path) -> dict[str, dict[str, Any]]:
    """The note of each reviewed object, all read by one git call, but those
    that can't be read and reviews in parts with one not recorded."""
    noted = _noted(root, NOTES_REF)
    try:
        proc = subprocess.run(
            ["git", "cat-file", "--batch"],
            cwd=root,
            input="".join(f"{blob}\n" for blob in noted.values()).encode(),
            capture_output=True,
            timeout=_common.git_limit(_common.GIT_READ_TIMEOUT),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        why = _common.git_error(None, _common.GIT_READ_TIMEOUT)
        raise _unanswered(root, "cat-file", why, "fsck") from None
    if proc.returncode != 0:
        why = proc.stderr.decode("utf-8", "replace").strip()
        raise _unanswered(root, "cat-file", why, "fsck")
    found: dict[str, dict[str, Any]] = {}
    out = proc.stdout
    for obj in noted:
        # `<blob> blob <size>`, a line, then the text; or `<blob> missing`
        header, _, out = out.partition(b"\n")
        size = header.rpartition(b" ")[2]
        if not size.isdigit():
            continue
        text, out = out[: int(size)], out[int(size) + 1 :]
        note = _parsed_note(text)
        if note is not None and not waiting_parts(note):
            found[obj] = note
    return found


def last_review(root: Path) -> tuple[str, dict[str, Any]] | None:
    """The last reviewed tree and its note: HEAD's tree when it has one, else
    the newest recorded of the first commit since main whose tree has one
    (walked newest first in topological order) and the notes recorded for this
    branch. A rebase can give the reviewed commits new trees, or fold a fix
    into the reviewed one, while an older reviewed tree stays in the history;
    the newer review still counts, with its open findings. A note on main's
    history carries nothing into the branch, and a review in parts with a
    part not recorded isn't a review yet."""
    notes = _complete_notes(root)
    if not notes:
        return None
    base = main_base(root)
    walk = _git(
        root, "log", "--topo-order", "--format=%T", f"{base}..HEAD" if base else "HEAD"
    )
    found: tuple[str, dict[str, Any]] | None = None
    trees = (walk or "").split()
    for tree in trees:
        if tree in notes:
            found = (tree, notes[tree])
            break
    if found is not None and found[0] == trees[0]:
        return found  # the review of HEAD's own tree: none can be newer
    branch = current_branch(root)
    on_main: set[str] = (
        set((_git(root, "log", "--format=%T", base) or "").split()) if base else set()
    )
    for obj, note in notes.items():
        if obj in on_main or (found is not None and obj == found[0]):
            continue
        if not branch or note.get("branch") != branch:
            continue
        if found is None or _recorded(note) > _recorded(found[1]):
            found = (obj, note)
    return found


def _recorded(note: dict[str, Any]) -> int:
    stamp = note.get("recorded")
    return stamp if isinstance(stamp, int) else 0


def open_findings(note: dict[str, Any] | None) -> list[dict[str, Any]]:
    raw: object = note.get("findings", []) if note else []
    items = cast("list[object]", raw) if isinstance(raw, list) else []
    return [
        cast("dict[str, Any]", f)
        for f in items
        if isinstance(f, dict) and cast("dict[str, Any]", f).get("status") == "open"
    ]


def finding_label(f: dict[str, Any]) -> str:
    return f"{f['id']} ({f['name']})"


def _blobs(root: Path, treeish: str) -> dict[str, str]:
    """Each file's object in the tree: a blob, or a submodule's commit."""
    out = _git(root, "ls-tree", "-r", "-z", treeish) or ""
    found: dict[str, str] = {}
    for row in out.split("\0"):
        meta, _, path = row.partition("\t")
        parts = meta.split()
        if len(parts) == 3 and parts[1] in ("blob", "commit"):
            found[path] = parts[2]
    return found


def render_blobs(root: Path) -> dict[str, str]:
    """The blobs of alpha's own render at HEAD (alpha.rendered): files equal
    to it are alpha's writes, not the branch's work. None of them when
    git can't read the render, so a review leaves nothing out."""
    try:
        noted = _noted(root, RENDERED_REF)
        if not noted:
            return {}
        for commit in (_git(root, "rev-list", "--topo-order", "HEAD") or "").split():
            if commit in noted:
                render = (_git(root, "cat-file", "blob", noted[commit]) or "").strip()
                return _blobs(root, render) if render else {}
    except ReviewError:
        return {}
    return {}


# A review compares two trees whole: a moved file as deleted and added, and a
# bumped submodule even where git's config ignores it.
WHOLE = ("--no-renames", "--ignore-submodules=none")


def _names(root: Path, old: str, new: str) -> list[str]:
    out = _git(root, "diff", "--name-only", "-z", *WHOLE, old, new) or ""
    return [p for p in out.split("\0") if p]


COMPLIANCE_PLAN = ".claude/alpha/adoption.json"
# execute copies a build's ledger lines into it word for word, after the review.
BUILD_LOG = re.compile(
    f"({'|'.join(map(re.escape, _common.FULL_TRACK_FOLDERS))})[^/]+/build-log\\.md"
)
STEP_RECORDS = ("status", "branch")  # what alpha adopt start and done write


def _plan_at(root: Path, tree: str) -> dict[str, Any] | None:
    blob = _git(root, "rev-parse", "--verify", "-q", f"{tree}:{COMPLIANCE_PLAN}")
    text = _git(root, "cat-file", "blob", blob.strip()) if blob else None
    try:
        data: object = json.loads(text) if text is not None else None
    except ValueError:
        return None
    return cast("dict[str, Any]", data) if isinstance(data, dict) else None


def _decisions(plan: dict[str, Any]) -> dict[str, Any]:
    """The compliance plan without what alpha's CLI records there: each
    step's status and branch."""
    steps: object = plan.get("steps")
    if not isinstance(steps, list):
        return plan
    return {
        **plan,
        "steps": [
            {
                k: v
                for k, v in cast("dict[str, Any]", step).items()
                if k not in STEP_RECORDS
            }
            if isinstance(step, dict)
            else step
            for step in cast("list[object]", steps)
        ],
    }


def _only_alphas_records(root: Path, old: str, new: str) -> bool:
    """Whether the compliance plan changed between the two trees only where
    alpha's CLI records its own state."""
    before, after = _plan_at(root, old), _plan_at(root, new)
    return (
        before is not None
        and after is not None
        and _decisions(before) == _decisions(after)
    )


def files_to_review(root: Path, last_tree: str | None) -> list[str]:
    """What the branch changed since main, and since the last review if any,
    leaving out each file whose content is alpha's render, each build log,
    alpha's install record, and the compliance plan when only alpha's own
    records in it changed."""
    head = tree_of(root, "HEAD")
    base = tree_of(root, main_base(root))
    files = [
        f
        for f in _names(root, base, head)
        if f != _common.INSTALL_RECORD and not BUILD_LOG.fullmatch(f)
    ]
    if last_tree is not None:
        since = set(_names(root, last_tree, head))
        files = [f for f in files if f in since]
    render = render_blobs(root)
    if render:
        current = _blobs(root, head)
        files = [
            f for f in files if render.get(f) is None or render[f] != current.get(f)
        ]
    if COMPLIANCE_PLAN in files and _only_alphas_records(root, last_tree or base, head):
        files.remove(COMPLIANCE_PLAN)
    return files


def without_not_code(
    files: list[str], principles: dict[str, Any]
) -> tuple[list[str], list[str]]:
    """The files to review, and those in not-code folders, which aren't."""
    skipped = [f for f in files if _common.not_code(f, principles)]
    return [f for f in files if f not in skipped], skipped


def dirty(root: Path) -> list[str]:
    out = _git(root, "status", "--porcelain", "--untracked-files=no") or ""
    return [line[3:] for line in out.splitlines() if line.strip()]


def _alpha_dir(root: Path) -> Path:
    """alpha's folder in the git common dir, which every worktree shares."""
    common = _git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    folder = Path(common.strip()) / "alpha" if common else root / ".git" / "alpha"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _briefs_path(root: Path) -> Path:
    return _alpha_dir(root) / "briefs.json"


def repo_lock(root: Path, name: str) -> AbstractContextManager[None]:
    """An exclusive lock every worktree of the repository shares, held while
    the reviewers of a review's parts, running in parallel, read and write
    back what they share."""
    return _common.file_lock(_alpha_dir(root) / f"{name}.lock")


def briefs(root: Path) -> list[dict[str, Any]]:
    try:
        data: object = json.loads(_briefs_path(root).read_text())
    except (OSError, ValueError):
        return []
    items = cast("list[object]", data) if isinstance(data, list) else []
    return [cast("dict[str, Any]", b) for b in items if isinstance(b, dict)]


def _remember(root: Path, brief: dict[str, Any]) -> None:
    """Keep the brief as its tree's one entry, with the parts handed out for
    the same review before it, and the entries of the nine trees before."""
    with repo_lock(root, "briefs"):
        known = briefs(root)
        old = next((b for b in known if b.get("tree") == brief["tree"]), None)
        same = ("base", "kind", "part_files")
        if old is not None and all(old.get(key) == brief[key] for key in same):
            brief["handed"] = sorted({*old.get("handed", []), *brief["handed"]})
        kept = [b for b in known if b.get("tree") != brief["tree"]][-9:]
        _briefs_path(root).write_text(json.dumps([*kept, brief], indent=2))


def on_risk_path(principles: dict[str, Any], path: str) -> bool:
    globs = [str(g) for g in principles.get("review", {}).get("risk_paths", [])]
    return _common.matches(path, globs)


def accepts_since(root: Path, tree: str | None) -> list[str]:
    """The `Accepts:` lines of the branch's commits since the reviewed tree's
    commit, read in one git call."""
    base = main_base(root)
    out = _git(
        root, "log", "--format=%T%x00%B%x1e", f"{base}..HEAD" if base else "HEAD"
    )
    lines: list[str] = []
    for record in (out or "").split("\x1e"):
        found_tree, _, body = record.strip("\n").partition("\x00")
        if found_tree == tree:
            break
        lines += [line for line in body.splitlines() if line.startswith("Accepts: F-")]
    return lines


def _relevant_principles(
    principles: dict[str, Any], files: list[str]
) -> list[dict[str, Any]]:
    touched: set[str] = set()
    outside = False
    for path in files:
        comp = _common.component_for(path, principles)
        if comp is None:
            outside = True
        else:
            touched.add(str(comp.get("name")))
    chosen: list[dict[str, Any]] = []
    for p in principles.get("principles", []):
        if not p.get("active", True) or "reviewer" not in p.get("checked_by", []):
            continue
        names = {str(n) for n in p.get("components", [])}
        if outside or names & touched:
            chosen.append(cast("dict[str, Any]", p))
    return chosen


def _touched(principles: dict[str, Any], files: list[str]) -> set[str] | None:
    touched: set[str] = set()
    for path in files:
        comp = _common.component_for(path, principles)
        if comp is None:
            return None
        touched.add(str(comp.get("name")))
    return touched


def _params(params: dict[str, Any]) -> str:
    return ", ".join(f"{k}={v}" for k, v in params.items())


def _principle_line(p: dict[str, Any], touched: set[str] | None) -> str:
    line = f"- {p.get('id')} ({p.get('title')}): {p.get('statement')}"
    comps = ", ".join(str(c) for c in p.get("components", []))
    line += f" [components: {comps}]"
    params: dict[str, Any] = p.get("params", {}) or {}
    if params:
        line += f" [params: {_params(params)}]"
    per = p.get("component_params", {})
    if isinstance(per, dict):
        for name, extra in cast("dict[str, Any]", per).items():
            if isinstance(extra, dict) and (touched is None or name in touched):
                line += f" [{name}: {_params(cast('dict[str, Any]', extra))}]"
    if p.get("override"):
        line += f" [override: {p['override']}]"
    return line


def _stack_rules(principles: dict[str, Any], touched: set[str] | None) -> list[str]:
    found: dict[str, tuple[str, list[str]]] = {}
    for comp in principles.get("components", []):
        name = str(comp.get("name"))
        if touched is not None and name not in touched:
            continue
        for r in comp.get("rules", []):
            _, names = found.setdefault(str(r.get("id")), (str(r.get("rule")), []))
            names.append(name)
    return [
        f"- {rule_id}: {rule} [components: {', '.join(names)}]"
        for rule_id, (rule, names) in found.items()
    ]


RULE_ID = re.compile(r"\b[A-Z]+[0-9]+\b")
HEADING = re.compile(r"(#{1,6})[ \t]")
FENCES = ("```", "~~~")


def _heading_level(line: str) -> int:
    found = HEADING.match(line)
    return len(found.group(1)) if found else 0


def _section(lines: list[str], start: int) -> list[str]:
    """The Markdown section headed at `start`, to the next heading of its
    level or higher outside a code fence, without trailing blank lines."""
    level = _heading_level(lines[start])
    fenced = False
    end = start + 1
    while end < len(lines):
        if lines[end].lstrip().startswith(FENCES):
            fenced = not fenced
        elif not fenced and 0 < _heading_level(lines[end]) <= level:
            break
        end += 1
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return lines[start:end]


def cited_rules(
    root: Path, principles: list[dict[str, Any]], skip: dict[str, Any]
) -> list[str]:
    """The rules the principles' statements cite by ID (`(G6, G7)`), each the
    section of a tracked Markdown file whose heading starts with the ID, from
    every file that has one, leaving out not-code and full-track folders."""
    ids = list(
        dict.fromkeys(
            rule_id
            for p in principles
            for rule_id in RULE_ID.findall(str(p.get("statement", "")))
        )
    )
    if not ids:
        return []
    pattern = f"^#{{1,6}}[[:space:]]+({'|'.join(ids)})([^[:alnum:]]|$)"
    plain = ("--no-color", "-z", "-n", "-E")
    out = _git(root, "grep", *plain, pattern, "--", "*.md") or ""
    found: dict[str, list[tuple[str, int]]] = {}
    for hit in filter(None, out.split("\n")):
        rel, number, text = hit.split("\0", 2)
        heading = RULE_ID.search(text)
        if (
            heading is None
            or rel.startswith(_common.FULL_TRACK_FOLDERS)
            or _common.not_code(rel, skip)
        ):
            continue
        found.setdefault(heading.group(), []).append((rel, int(number)))
    texts: dict[str, list[str]] = {}
    lines: list[str] = []
    for rule_id in ids:
        for rel, number in found.get(rule_id, []):
            if rel not in texts:
                content = (root / rel).read_text("utf-8", "replace")
                texts[rel] = [line.rstrip("\r") for line in content.split("\n")]
            quoted = (f"> {line}".rstrip() for line in _section(texts[rel], number - 1))
            lines += [f"### {rule_id}, {rel}:{number}", "", *quoted, ""]
    return lines[:-1]


SHORTCUT = re.compile(r"\bshortcut:.*")
HUNK = re.compile(r"@@ -\S+ \+(\d+)")


def _added_lines(
    root: Path, old: str, new: str, files: list[str]
) -> list[tuple[str, int, str]]:
    """Each line the diff adds to `files`, or changes in them: its file, its
    line number in the new tree and its text."""
    if not files:
        return []
    only = [f":(literal){path}" for path in files]
    out = _git(root, *_common.PATCH, *WHOLE, "-U0", old, new, "--", *only) or ""
    found: list[tuple[str, int, str]] = []
    path, number, header = "", 0, False
    for line in out.split("\n"):
        hunk = HUNK.match(line)
        if line.startswith("diff --git "):
            header = True
        elif header and line.startswith("+++ "):
            path = _common.patched_path(line)
        elif hunk:
            header, number = False, int(hunk.group(1))
        elif not header and line.startswith("+"):
            found.append((path, number, line[1:]))
            number += 1
    return found


def added_shortcuts(root: Path, old: str, new: str, files: list[str]) -> list[str]:
    """The `shortcut:` notes the diff adds to `files`, as `<file>:<line>: <text>`."""
    return [
        f"{path}:{number}: {note.group().rstrip()}"
        for path, number, text in _added_lines(root, old, new, files)
        if (note := SHORTCUT.search(text))
    ]


def changed_lines(
    root: Path, old: str, new: str, files: list[str]
) -> dict[str, list[list[int]]]:
    """The `[first, last]` ranges of the lines the diff adds to or changes in
    each of `files`; a file it only deletes from, or deletes, has none."""
    found: dict[str, list[list[int]]] = {}
    for path, number, _ in _added_lines(root, old, new, files):
        ranges = found.setdefault(path, [])
        if ranges and ranges[-1][1] == number - 1:
            ranges[-1][1] = number
        else:
            ranges.append([number, number])
    return found


def line_ranges(ranges: list[list[int]]) -> str:
    """Line ranges as `7, 9-12`."""
    return ", ".join(
        str(first) if first == last else f"{first}-{last}" for first, last in ranges
    )


def _diff_lines(root: Path, old: str, new: str, paths: list[str]) -> list[str]:
    only = [f":(literal){path}" for path in paths]
    out = _git(root, *_common.PATCH, *WHOLE, old, new, "--", *only) or ""
    return out.removesuffix("\n").split("\n") if out else []


def _file_diffs(
    root: Path, old: str, new: str, paths: list[str]
) -> dict[str, list[str]]:
    """Each path's whole diff between the two trees, as git's lines. A path
    git quotes in its `diff --git` header is diffed on its own."""
    if not paths:
        return {}
    headers = {f"diff --git a/{path} b/{path}": path for path in paths}
    found: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in _diff_lines(root, old, new, paths):
        if line.startswith("diff --git "):
            path = headers.get(line)
            current = found.setdefault(path, []) if path is not None else None
        if current is not None:
            current.append(line)
    for path in paths:
        if path not in found:
            found[path] = _diff_lines(root, old, new, [path])
    return found


PART_LINES = 1500


def _in_review_order(principles: dict[str, Any], files: list[str]) -> list[str]:
    """By component, in principles order, files outside any component last;
    within a component source, then tests, then the rest; each by path."""
    components: list[dict[str, Any]] = principles.get("components", [])

    def key(path: str) -> tuple[int, int, str]:
        comp = _common.component_for(path, principles)
        if comp is None:
            return len(components), 0, path
        if _common.is_source(path, comp):
            kind = 0
        else:
            kind = 1 if _common.is_test(path, comp) else 2
        return components.index(comp), kind, path

    return sorted(files, key=key)


def _packed(files: list[str], diffs: dict[str, list[str]]) -> list[list[str]]:
    """The files, in order, in parts of at most PART_LINES diff lines; a file
    whose own diff is bigger is a part alone. Always one part at least."""
    packed: list[list[str]] = []
    size = 0
    for path in files:
        lines = len(diffs[path])
        if not packed or size + lines > PART_LINES:
            packed.append([])
            size = 0
        packed[-1].append(path)
        size += lines
    return packed or [[]]


def part_of(path: str, part_files: dict[str, list[str]]) -> int:
    """The part a file is reviewed in; one in no part (deleted, a lockfile)
    is part 1's."""
    return next((int(k) for k, files in part_files.items() if path in files), 1)


class Scope(NamedTuple):
    """What the next review covers, and its parts."""

    head: str
    base: str
    previous: list[dict[str, Any]]
    fresh: list[str]
    skipped: list[str]
    shown: list[str]
    present: dict[str, str]
    lockfiles: set[str]
    diffs: dict[str, list[str]]
    parts: list[list[str]]

    @property
    def kind(self) -> str:
        return "follow-up" if self.previous else "review"


def _scope(
    root: Path, principles: dict[str, Any], last: tuple[str, dict[str, Any]] | None
) -> Scope:
    head = tree_of(root, "HEAD")
    previous = open_findings(last[1]) if last else []
    files, skipped = without_not_code(
        files_to_review(root, last[0] if last else None), principles
    )
    named = {str(f["file"]) for f in previous}
    base = last[0] if last else tree_of(root, main_base(root))
    shown = sorted({*files, *named})
    present = _blobs(root, head)
    lockfiles = {
        str(lock)
        for comp in principles.get("components", [])
        for lock in comp.get("lockfiles", [])
    }
    diffed = _in_review_order(
        principles, [p for p in shown if p not in lockfiles and p in present]
    )
    diffs = _file_diffs(root, base, head, diffed)
    return Scope(
        head=head,
        base=base,
        previous=previous,
        fresh=[f for f in files if f not in named],
        skipped=skipped,
        shown=shown,
        present=present,
        lockfiles=lockfiles,
        diffs=diffs,
        parts=_packed(diffed, diffs),
    )


def _refuse_unnamed(scope: Scope) -> None:
    """A file git names in bytes that aren't UTF-8 has no diff here: a review of
    the rest would pass its change unseen. A deleted one has nothing to show."""
    unnamed = [p for p in scope.shown if _common.REPLACED in p and p in scope.present]
    if unnamed:
        raise ReviewError(
            f"the name of {', '.join(unnamed)} isn't UTF-8, so its change can't be "
            "shown. Rename it, commit, then run this again."
        )


def parts(root: Path) -> list[list[str]]:
    """The files of each part of the next review, in brief order."""
    principles = _common.load_principles(root) or {}
    return _scope(root, principles, last_review(root)).parts


def _waiting_message(waiting: list[int], count: int) -> str:
    many = len(waiting) > 1
    named = ", ".join(str(k) for k in waiting)
    noun, verb, who = ("Parts", "aren't", "each") if many else ("Part", "isn't", "it")
    return (
        f"{noun} {named} of the review of HEAD's tree {verb} recorded yet: start a "
        f"principles-reviewer for {who}, its prompt naming the part (`Review part "
        f"{waiting[0]} of {count}.`)."
    )


def parts_status(root: Path) -> str:
    """What `review.py parts` prints: each part of the review of HEAD's tree,
    with its diff lines and files, recorded or waiting."""
    head = tree_of(root, "HEAD")
    entry = next(
        (b for b in briefs(root) if b.get("tree") == head and "part_files" in b),
        None,
    )
    note = read_note(root, head)
    if entry is None:
        principles = _common.load_principles(root) or {}
        scope = _scope(root, principles, last_review(root))
        _refuse_unnamed(scope)
        if not scope.shown:
            return f"Tree: {head}\nNothing to review: all parts recorded\n"
        packed, diffs = scope.parts, scope.diffs
    else:
        part_files = cast("dict[str, list[str]]", entry["part_files"])
        packed = [part_files[k] for k in sorted(part_files, key=int)]
        everything = [path for files in packed for path in files]
        diffs = _file_diffs(root, str(entry.get("base")), head, everything)
        if note is not None and any(
            note.get(key) != entry.get(key) for key in ("base", "kind")
        ):
            note = None  # an older review of the same tree
    count = len(packed)
    waiting = list(range(1, count + 1)) if note is None else waiting_parts(note)
    lines = [
        f"Tree: {head}",
        f"Parts of at most {PART_LINES} diff lines; brief part <k> with "
        f"`python3 {SCRIPT} brief --part <k>`:",
        "",
    ]
    for k, files in enumerate(packed, 1):
        size = sum(len(diffs.get(path, [])) for path in files)
        state = "waiting" if k in waiting else "recorded"
        lines.append(
            f"{k} {state}: {size} diff lines: {', '.join(files) or 'no files'}"
        )
    lines += ["", _waiting_message(waiting, count) if waiting else "all parts recorded"]
    return "\n".join(lines) + "\n"


_VISUAL_HINT = re.compile(
    r"#[0-9a-fA-F]{6}\b|\b(?:rgba?|hsla?|oklch|oklab)\(|style=|<style|<svg"
    r"|(?:```|~~~)\s*\{?\.?(?:mermaid|d2|plantuml|puml|dot|graphviz)"
    r"|\.\. (?:mermaid|graphviz|digraph|graph)::"
    r"|\[(?:mermaid|plantuml|graphviz|d2)\b",
    re.IGNORECASE,
)
_PALETTE_CHECK = ".claude/alpha/checks/palette.py"


def _off_palette(root: Path, files: list[str]) -> list[str]:
    """What the palette check finds in the changed files, without failing."""
    if not files or not (root / _PALETTE_CHECK).is_file():
        return []
    try:
        done = subprocess.run(
            [sys.executable, _PALETTE_CHECK, "--advise", *files],
            cwd=root,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=_common.GIT_READ_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    return done.stdout.splitlines() if done.returncode == 0 else []


class Briefed(NamedTuple):
    """One part of a review, which each section of its brief is about."""

    root: Path
    principles: dict[str, Any]
    scope: Scope
    part: int
    shown: list[str]
    changed_lines: dict[str, list[list[int]]]  # in the files with findings

    @property
    def diffed(self) -> list[str]:
        """The files whose diff the part shows: not the deleted ones, nor the
        lockfiles."""
        return self.scope.parts[self.part - 1]

    @property
    def lockfiles(self) -> list[str]:
        return [path for path in self.shown if path in self.scope.lockfiles]

    @property
    def fresh(self) -> list[str]:
        return [path for path in self.scope.fresh if path in self.shown]

    @property
    def findings(self) -> list[dict[str, Any]]:
        """The open findings the part's reviewer checks."""
        return [f for f in self.scope.previous if str(f["file"]) in self.shown]


def _titled(title: str, lines: list[str]) -> list[str]:
    """The lines under their heading; nothing without any."""
    return ["", f"## {title}", "", *lines] if lines else []


def _finding_line(f: dict[str, Any]) -> str:
    place = f"{f['file']}:{f['line']}"
    return f"- {finding_label(f)} {f['principle']} {place}: {f['problem']}"


def _deleted_lines(deleted: list[str], present: dict[str, str]) -> list[str]:
    """The deleted files, a folder deleted whole as one line."""
    kept = {
        path.rsplit("/", i)[0]
        for path in present
        for i in range(1, path.count("/") + 1)
    }
    counts: dict[str, int] = {}
    for path in deleted:
        parts = path.split("/")
        folders = ("/".join(parts[:i]) for i in range(1, len(parts)))
        gone = next((f"{f}/" for f in folders if f not in kept), path)
        counts[gone] = counts.get(gone, 0) + 1
    return [
        f"- {name} ({n} file{'s' if n > 1 else ''})"
        if name.endswith("/")
        else f"- {name}"
        for name, n in counts.items()
    ]


def _listed(items: Iterable[str]) -> list[str]:
    return [f"- {item}" for item in items]


def _what_is_reviewed(b: Briefed) -> list[str]:
    lines = [f"Tree: {b.scope.head}", f"Base: {b.scope.base}", f"Kind: {b.scope.kind}"]
    count = len(b.scope.parts)
    if count > 1:
        lines.append(f"Part: {b.part} of {count}")
    load = str(b.principles.get("review", {}).get("expected_load", "")) or (
        "not recorded: infer it from the README and deploy config, and say "
        "which load you assumed"
    )
    return [*lines, f"Expected load: {load}"]


def _principles_that_apply(b: Briefed) -> list[str]:
    touched = _touched(b.principles, b.shown)
    chosen = _relevant_principles(b.principles, b.shown)
    return ["", "## Principles", "", *(_principle_line(p, touched) for p in chosen)]


def _stack_rules_that_apply(b: Briefed) -> list[str]:
    touched = _touched(b.principles, b.shown)
    return _titled("Stack rules", _stack_rules(b.principles, touched))


def _rules_cited(b: Briefed) -> list[str]:
    chosen = _relevant_principles(b.principles, b.shown)
    cited = cited_rules(b.root, chosen, b.principles)
    return _titled("Rules the principles cite", cited)


def _shortcuts_added(b: Briefed) -> list[str]:
    added = added_shortcuts(b.root, b.scope.base, b.scope.head, b.diffed)
    return _titled("Shortcuts added", _listed(added))


def _changed_visuals(b: Briefed) -> list[str]:
    visuals: dict[str, Any] = b.principles.get("visuals", {})

    def changed(kind: str) -> list[str]:
        globs = [str(g) for g in visuals.get(kind, [])]
        excluded = [str(g) for g in visuals.get("exclude", [])]
        return [
            path
            for path in b.fresh
            if _common.matches(path, globs) and not _common.matches(path, excluded)
        ]

    def touches_a_visual(path: str) -> bool:
        args = (*WHOLE, "-U15", b.scope.base, b.scope.head, "--", f":(literal){path}")
        diff = _git(b.root, *_common.PATCH, *args) or ""
        return any(
            _VISUAL_HINT.search(line)
            for line in diff.splitlines()
            if line[:1] in ("+", " ") and not line.startswith("+++")
        )

    text = [*changed("sources"), *filter(touches_a_visual, changed("carriers"))]
    opaque = changed("opaque")
    advised = visuals.get("palette_check") == "advise"
    off_palette = _off_palette(b.root, b.fresh) if advised else []
    return [
        *_titled(
            "Changed visuals (check each against the design language)", _listed(text)
        ),
        *_titled(
            "Changed visuals that aren't text (name them; can't be read)",
            _listed(opaque),
        ),
        *_titled(
            "Colors outside the palette (judge each: a deliberate exception is fine, "
            "drift is a finding)",
            _listed(off_palette),
        ),
    ]


def _change_facts(b: Briefed) -> list[str]:
    """The sections that compare the changed files with their older texts."""
    # Every Bash call's guard imports this module.
    import additions  # noqa: PLC0415
    import complexity  # noqa: PLC0415

    root, base, principles = b.root, b.scope.base, b.principles
    return [
        *complexity.sections(root, base, b.shown, principles),
        *additions.sections(root, base, b.shown, principles, b.scope.shown),
    ]


def _exceptions_in_effect(b: Briefed) -> list[str]:
    rows = [e.row for e in _common.exception_rows(b.root)]
    return _titled("Exceptions (CONTRIBUTING.md)", rows)


def _findings_to_check(b: Briefed) -> list[str]:
    return _titled(
        "Findings to check (a follow-up review: report each one's status; raise "
        "new findings only on the files under Review afresh and the lines under "
        "Lines the commits since changed)",
        [_finding_line(f) for f in b.findings],
    )


def _accepts_trailers(b: Briefed) -> list[str]:
    accepts = accepts_since(b.root, b.scope.base) if b.findings else []
    return _titled("Accepts trailers since the review", accepts)


def _lines_changed_since(b: Briefed) -> list[str]:
    files = sorted({str(f["file"]) for f in b.findings})
    since = b.changed_lines
    ranges = [f"{path}: {line_ranges(since[path])}" for path in files if path in since]
    return _titled("Lines the commits since changed", ranges)


def _waived(b: Briefed, kind: str) -> list[str]:
    waived = sorted(waiver.waivers(b.root, kind).items())
    return _listed(f"{path}: {reason}" for path, reason in waived if path in b.shown)


def _waived_tests(b: Briefed) -> list[str]:
    title = "Source changes Claude says need no test (check each reason)"
    return _titled(title, _waived(b, "test"))


def _waived_docs(b: Briefed) -> list[str]:
    title = "Changes Claude says need no doc update (check each reason)"
    return _titled(title, _waived(b, "docs"))


def _files_to_read(b: Briefed) -> list[str]:
    present = [path for path in b.fresh if path in b.scope.present]
    changed = [path for path in (*b.diffed, *b.lockfiles) if path in present]
    title = "Review afresh" if b.scope.previous else "Changed files"
    return _titled(title, _listed(changed) or ["(none)"])


def _deleted_files(b: Briefed) -> list[str]:
    deleted = [path for path in b.shown if path not in b.scope.present]
    return _titled(
        "Deleted (not in the diff)", _deleted_lines(deleted, b.scope.present)
    )


def _not_code_files(b: Briefed) -> list[str]:
    """Named once, in the first part."""
    skipped = b.scope.skipped if b.part == 1 else []
    return _titled("Not code (not reviewed)", _listed(skipped))


def _diff(b: Briefed) -> list[str]:
    locks = (
        [f"Lockfiles changed (diff left out): {', '.join(b.lockfiles)}", ""]
        if b.lockfiles
        else []
    )
    diff = [line for path in b.diffed for line in b.scope.diffs[path]]
    return _titled("Diff", [*locks, *(diff or ["(no diff)"])])


SECTIONS = (
    _what_is_reviewed,
    _principles_that_apply,
    _stack_rules_that_apply,
    _rules_cited,
    _shortcuts_added,
    _change_facts,
    _exceptions_in_effect,
    _findings_to_check,
    _accepts_trailers,
    _lines_changed_since,
    _waived_tests,
    _waived_docs,
    _files_to_read,
    _deleted_files,
    _not_code_files,
    _changed_visuals,
    _diff,
)


def brief(root: Path, part: int | None = None) -> str:
    """What the principles-reviewer reviews next: a review of the files the
    branch changed since the last one, or a follow-up review of its open
    findings; for a change of several parts, part `part` of it."""
    stale = dirty(root)
    if stale:
        raise ReviewError(
            f"tracked files have uncommitted changes ({', '.join(stale[:5])}). The "
            "review covers the committed tree: commit or stash them, then run the "
            "brief again."
        )
    principles = _common.load_principles(root) or {}
    scope = _scope(root, principles, last_review(root))
    _refuse_unnamed(scope)
    count = len(scope.parts)
    if part is None and count > 1:
        raise ReviewError(
            f"the change is reviewed in {count} parts of at most {PART_LINES} diff "
            f"lines: run `python3 {SCRIPT} parts` to list them, and start one "
            "principles-reviewer per part, each prompt naming its part, which it "
            f"briefs with `python3 {SCRIPT} brief --part <k>`."
        )
    k = 1 if part is None else part
    if not 1 <= k <= count:
        raise ReviewError(
            f"there is no part {k}: the change is reviewed in {count} "
            f"part{'s' if count > 1 else ''}; `python3 {SCRIPT} parts` lists them."
        )
    head, base = scope.head, scope.base
    part_files = {str(i): files for i, files in enumerate(scope.parts, 1)}
    named = sorted({str(f["file"]) for f in scope.previous})
    since = changed_lines(root, base, head, named)
    _remember(
        root,
        {
            "tree": head,
            "kind": scope.kind,
            "base": base,
            "fresh": scope.fresh,
            "findings": scope.previous,
            "changed_lines": since,
            "branch": current_branch(root),
            "parts": count,
            "part_files": part_files,
            "handed": [k],
        },
    )
    main = main_base(root)
    if main:
        waiver.forget_merged(root, _blobs(root, main))
    shown = [path for path in scope.shown if part_of(path, part_files) == k]
    briefed = Briefed(root, principles, scope, k, shown, since)
    return "\n".join(line for section in SECTIONS for line in section(briefed)) + "\n"


def gate(root: Path, principles: dict[str, Any]) -> str | None:
    """Why the branch can't reach main yet, or None."""
    try:
        return _review_due(root, principles)
    except ReviewError as e:
        return f"alpha can't tell whether what reaches main is reviewed: {e}"


def _review_due(root: Path, principles: dict[str, Any]) -> str | None:
    stale = dirty(root)
    if stale:
        return (
            "Commit or stash the changes to tracked files first "
            f"({', '.join(stale[:5])}): the review covers the committed tree."
        )
    head = tree_of(root, "HEAD")
    partial = read_note(root, head)
    waiting = waiting_parts(partial)
    if partial is not None and waiting:
        return (
            f"{_waiting_message(waiting, int(partial['parts']))} `python3 {SCRIPT} "
            "parts` says `all parts recorded` once each is."
        )
    last = last_review(root)
    previous = open_findings(last[1]) if last else []
    if previous:
        named = ", ".join(map(finding_label, previous))
        risky = [
            finding_label(f)
            for f in previous
            if on_risk_path(principles, str(f["file"]))
        ]
        users = (
            f" {', '.join(risky)} touch risk paths: only the user accepts those, by "
            f'replying "accept {risky[0]}".'
            if risky
            else ""
        )
        return (
            f"Nothing reaches main with open review findings ({named}). Fix them, "
            "or commit why one stands as a trailer, `Accepts: <id> (<name>) <reason>`, "
            f"then run the principles-reviewer to check them.{users}"
        )
    if last is not None and last[0] == head:
        return None
    scope = _scope(root, principles, last)
    if not scope.fresh:
        return None
    noun = "file" if len(scope.fresh) == 1 else "files"
    due = (
        "Nothing reaches main unreviewed: run the principles-reviewer agent first "
        f"({len(scope.fresh)} {noun} changed since the last review)."
    )
    count = len(scope.parts)
    if count > 1:
        due += (
            f" It is reviewed in {count} parts: run `python3 {SCRIPT} parts` and "
            "start one principles-reviewer per part, in parallel, each prompt naming "
            f"its part (`Review part 1 of {count}.`)."
        )
    return due


USAGE = (
    f"Run it as: python3 {SCRIPT} brief [--part <k>], or python3 {SCRIPT} parts, "
    "from the root of an alpha project."
)


def _command(args: list[str]) -> tuple[str, int | None] | None:
    """The command and part the arguments name, or None when they name none."""
    if args in (["brief"], ["parts"]):
        return args[0], None
    if len(args) == 3 and args[:2] == ["brief", "--part"] and args[2].isdigit():
        return "brief", int(args[2])
    return None


def main() -> None:
    _common.check_python()
    root = _common.project_root({"cwd": os.getcwd()})
    command = _command(sys.argv[1:])
    if command is None or _common.checkout_of(root.resolve()) is None:
        print(USAGE, file=sys.stderr)
        sys.exit(1)
    name, part = command
    try:
        print(parts_status(root) if name == "parts" else brief(root, part), end="")
    except ReviewError as e:
        print(f"review.py: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
