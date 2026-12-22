"""The opt-outs and public names a change adds, as the review brief lists them
(spec, R28 (brief-facts))."""

import additions
import pytest

from .conftest import Project, add_rust, section

GLOSSARY = (
    "| Term | Meaning | Avoid | Code |\n|---|---|---|---|\n| kept | Old. | | `Kept` |\n"
)
CONTRIBUTING = (
    "# Contributing\n\n## Exceptions\n\n| Path | Check | Why |\n|---|---|---|\n"
)
NOQA = "x = 1  # noqa: E501\n"


def commit(project: Project, files: dict[str, str | bytes | None]) -> None:
    """Write each file, or delete it for None, and commit them all."""
    for rel, text in files.items():
        if text is None:
            (project.root / rel).unlink()
        elif isinstance(text, bytes):
            project.write(rel).write_bytes(text)
        else:
            project.write(rel, text)
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "feat: Change code")


def listed(
    project: Project,
    before: dict[str, str | bytes | None],
    after: dict[str, str | bytes | None],
    files: list[str] | None = None,
) -> str:
    """The sections on `files`, else on all of them, for a change from
    `before` to `after`."""
    commit(project, {"docs/terms.md": GLOSSARY, **before})
    base = project.git("rev-parse", "HEAD^{tree}").stdout.strip()
    commit(project, after)
    lines = additions.sections(
        project.root, base, files or list(after), project.principles()
    )
    return "\n".join([*lines, "", ""])


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ({"api/src/a.py": NOQA}, {"api/src/a.py": f"y = 2\n{NOQA}"}),
        (
            {"api/src/a.py": "x = 1  # noqa: E501 - a link\n"},
            {"api/src/a.py": "x = 1  # noqa: E501 - a long link\n"},
        ),
        (
            {"api/src/a.py": NOQA, "api/src/b.py": "y = 2\n"},
            {"api/src/a.py": "z = 3\n", "api/src/b.py": f"y = 2\n{NOQA}"},
        ),
        (
            {"api/src/a.py": NOQA + "y = 2\n" * 9},
            {"api/src/a.py": None, "api/src/b.py": NOQA + "y = 2\n" * 9},
        ),
        ({}, {"README.md": f"Write `{NOQA}`.\n", "notes.txt": NOQA}),
    ],
    ids=["moved in a file", "reason", "moved to a file", "file renamed", "not code"],
)
def test_R28_an_opt_out_that_was_there_isnt_added(
    project: Project,
    before: dict[str, str | bytes | None],
    after: dict[str, str | bytes | None],
) -> None:
    assert listed(project, before, after).strip() == ""


def test_R28_opt_outs_added_name_their_line_and_rules(project: Project) -> None:
    text = listed(
        project,
        {"api/src/a.py": NOQA, "api/src/b.py": f"{NOQA}y = 2  # noqa: E501\n"},
        {
            "api/src/a.py": f"new = 0  # noqa: E501\n{NOQA}z = 3  # noqa\n",
            "api/src/b.py": "y = 2  # noqa: E501, F401\n",
            "api/tests/test_a.py": "y = 2  # type: ignore[attr-defined]\n",
        },
    )
    assert section(text, "Opt-outs added") == [
        "- api/src/a.py:1: # noqa (E501)",
        "- api/src/a.py:3: # noqa",
        "- api/src/b.py:1: # noqa (E501, F401)",
        "- api/tests/test_a.py:1: # type: ignore (attr-defined)",
    ]


def test_R28_one_moved_opt_out_excuses_one(project: Project) -> None:
    """Of two copies one is new, and an opt-out on another line isn't the one
    that left."""
    text = listed(
        project,
        {"api/src/a.py": f"{NOQA}w = 0  # noqa: F401\n"},
        {
            "api/src/a.py": "z = 3\n",
            "api/src/b.py": NOQA,
            "api/src/c.py": f"{NOQA}v = 0  # noqa: F401\n",
        },
    )
    assert section(text, "Opt-outs added") == [
        "- api/src/c.py:1: # noqa (E501)",
        "- api/src/c.py:2: # noqa (F401)",
    ]


def test_R28_an_opt_out_leaving_a_not_code_folder_is_added(project: Project) -> None:
    project.set_not_code("examples")
    moved = NOQA + "y = 2\n" * 9
    text = listed(
        project,
        {"examples/a.py": moved},
        {"examples/a.py": None, "api/src/a.py": moved},
    )
    assert section(text, "Opt-outs added") == ["- api/src/a.py:1: # noqa (E501)"]


def test_R28_exceptions_rows_are_added_by_path_and_check(project: Project) -> None:
    text = listed(
        project,
        {"CONTRIBUTING.md": f"{CONTRIBUTING}| `a.py` | ruff `E501` | A link. |\n"},
        {
            "CONTRIBUTING.md": f"{CONTRIBUTING}| `a.py` | ruff `E501` | Reworded. |\n"
            "| `untouched.py` | `# noqa: F401` | Loaded. |\n"
        },
    )
    assert section(text, "Opt-outs added") == [
        "- CONTRIBUTING.md: a row for `untouched.py`: `# noqa: F401`"
    ]


def test_R28_a_part_lists_its_own_files_only(project: Project) -> None:
    """What left a file of another part isn't new in this one."""
    text = listed(
        project,
        {"api/src/a.py": f"class Gap: ...\n{NOQA}"},
        {
            "api/src/a.py": "z = 3\n",
            "api/src/b.py": f"class Gap: ...\nclass Hole: ...\n{NOQA}",
            "api/src/c.py": "class Other: ...  # noqa: F401\n",
            "CONTRIBUTING.md": f"{CONTRIBUTING}| `a.py` | ruff `E501` | A link. |\n",
        },
        ["api/src/b.py"],
    )
    assert section(text, "New names") == ["- api/src/b.py:2: Hole"]
    assert "## Opt-outs added" not in text


def test_R28_new_python_names_are_the_modules_public_ones(project: Project) -> None:
    text = listed(
        project,
        {"api/src/a.py": "def old(): ...\ndef _shown(): ...\n"},
        {
            "api/src/a.py": "def renamed(): ...\ndef shown(): ...\nLIMIT = 3\n"
            "_LOW = 1\nclass Kept:\n    def method(self): ...\n"
            "async def fetch(): ...\n",
            "api/tests/test_a.py": "def test_a(): ...\n",
        },
    )
    assert section(text, "New names") == [
        "- api/src/a.py:1: renamed",
        "- api/src/a.py:2: shown",
        "- api/src/a.py:3: LIMIT",
        "- api/src/a.py:7: fetch",
    ]


def test_R28_new_typescript_names_are_the_exported_ones(project: Project) -> None:
    source = """\
export { Elsewhere } from "./elsewhere";
export * as every from "./every";
export const run = () => { const inner = 1; return inner; };
export abstract class Shape {}
export const enum Color { Red }
export type Size = number;
const hidden = 1;
function Button() { const Inner = 1; }
const variants = {};
type Props = {};
function Panel() {}
export default memo(Panel);
export {
  Button,
  variants as styles,
};
export type { Props };
"""
    text = listed(project, {}, {"web/src/a.tsx": source})
    assert section(text, "New names") == [
        "- web/src/a.tsx:3: run",
        "- web/src/a.tsx:4: Shape",
        "- web/src/a.tsx:5: Color",
        "- web/src/a.tsx:6: Size",
        "- web/src/a.tsx:8: Button",
        "- web/src/a.tsx:9: variants",
        "- web/src/a.tsx:10: Props",
        "- web/src/a.tsx:11: Panel",
    ]


def test_R28_new_rust_names_are_the_pub_ones(project: Project) -> None:
    add_rust(project)
    source = (
        "pub struct Gap;\nstruct Hidden;\npub(crate) fn fill() {}\n"
        "impl Gap {\n    pub fn size(&self) {}\n}\n"
    )
    text = listed(project, {}, {"vm/src/run.rs": source})
    assert section(text, "New names") == [
        "- vm/src/run.rs:1: Gap",
        "- vm/src/run.rs:3: fill",
    ]


@pytest.mark.parametrize(
    "table",
    [
        "| Term | Meaning |\n|---|---|\n| kept | Old. |\n",
        GLOSSARY.replace("`Kept`", ""),
    ],
    ids=["two columns", "no code names"],
)
def test_R28_without_code_names_in_a_glossary_none_are_new(
    project: Project, table: str
) -> None:
    after: dict[str, str | bytes | None] = {
        "docs/terms.md": table,
        "api/src/a.py": "class Gap: ...\n",
    }
    assert listed(project, {}, after).strip() == ""


@pytest.mark.parametrize("now", [True, False], ids=["now", "before"])
def test_R28_a_file_that_isnt_utf8_is_not_read(project: Project, now: bool) -> None:
    latin, text = b"class Gap: ...  # noqa: E501, \xe9\n", "class Gap: ...\n"
    shown = listed(
        project,
        {"api/src/a.py": text if now else latin},
        {"api/src/a.py": latin if now else text, "api/src/b.py": NOQA},
    )
    assert section(shown, "Opt-outs and names not read") == [
        "- api/src/a.py: not read: it isn't UTF-8"
    ]
    assert section(shown, "Opt-outs added") == ["- api/src/b.py:1: # noqa (E501)"]
    assert "## New names" not in shown


def test_R28_a_link_adds_nothing(project: Project) -> None:
    commit(
        project, {"docs/terms.md": GLOSSARY, "api/src/a.py": f"class Gap: ...\n{NOQA}"}
    )
    base = project.git("rev-parse", "HEAD^{tree}").stdout.strip()
    (project.root / "api/src/b.py").symlink_to("a.py")
    commit(project, {})
    files = ["api/src/b.py"]
    found = additions.sections(project.root, base, files, project.principles())
    assert found == []


def test_R28_additions_say_when_git_fails(project: Project) -> None:
    commit(project, {"api/src/a.py": NOQA})
    files = ["api/src/a.py"]
    lines = additions.sections(project.root, "0" * 40, files, project.principles())
    assert lines[1] == "## Opt-outs and names not read"
    assert lines[3].startswith("- not read: git diff failed (exit ")
