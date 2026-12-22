"""The opt-outs and public names a change adds, as the review brief lists them
(spec, R28 (brief-facts))."""

import additions
import complexity
import pytest
from helpers import fake_jscpd, total_function

from .conftest import Project, add_rust, put_first_on_path, section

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
        project.root,
        base,
        files or list(after),
        project.principles(),
        list(after),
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
        (
            {"api/src/a.py": "x = 1  # noqa: E501, C901\ny = 2  # noqa: E501, C901\n"},
            {"api/src/a.py": "x = 1  # noqa: E501\ny = 2  # noqa: C901, E501\n"},
        ),
        ({}, {"README.md": f"Write `{NOQA}`.\n", "notes.txt": NOQA}),
    ],
    ids=[
        "moved in a file",
        "reason",
        "moved to a file",
        "file renamed",
        "narrowed",
        "not code",
    ],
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
        "- api/src/b.py:1: # noqa (F401)",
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


def test_R28_an_opt_out_below_the_old_one_is_the_added_one(project: Project) -> None:
    text = listed(
        project,
        {"api/src/a.py": NOQA},
        {"api/src/a.py": f"{NOQA}y = 2  # noqa: E501\n"},
    )
    assert section(text, "Opt-outs added") == ["- api/src/a.py:2: # noqa (E501)"]


def test_R28_a_copied_opt_out_is_added(project: Project) -> None:
    text = listed(
        project,
        {"api/src/a.py": f"{NOQA}y = 2\n"},
        {"api/src/a.py": f"{NOQA}y = 3\n", "api/src/b.py": NOQA},
    )
    assert section(text, "Opt-outs added") == ["- api/src/b.py:1: # noqa (E501)"]


@pytest.mark.parametrize(
    ("suffix", "marker", "named"),
    [
        ("vm/src/{}.rs", "#[allow(dead_code)]\nfn {}() {{}}\n", "#[allow] (dead_code)"),
        ("web/src/{}.ts", "// @ts-expect-error\n{}();\n", "@ts-expect-error"),
    ],
)
def test_R28_a_marker_on_its_own_line_moves_with_the_next(
    project: Project, suffix: str, marker: str, named: str
) -> None:
    add_rust(project)
    a, b, c = (suffix.format(name) for name in "abc")
    text = listed(
        project,
        {a: marker.format("old") + marker.format("moved")},
        {a: "\n", b: marker.format("brand_new"), c: marker.format("moved")},
    )
    assert section(text, "Opt-outs added") == [f"- {b}:1: {named}"]


def test_R28_opt_outs_in_a_components_not_code_folder_are_left_out(
    project: Project,
) -> None:
    project.set_not_code("api/src/examples")
    assert listed(project, {}, {"api/src/examples/a.py": NOQA}).strip() == ""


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
    assert section(text, "New names") == ["- api/src/b.py: Hole (2)"]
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
        "- api/src/a.py: renamed (1), shown (2), LIMIT (3), fetch (7)"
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
        "- web/src/a.tsx: run (3), Shape (4), Color (5), Size (6), Button (8), "
        "styles (9), Props (10), Panel (11)"
    ]


@pytest.mark.parametrize(
    ("export", "names"),
    [
        ("export default Local;", "Local"),
        ("export default memo(forwardRef(Local), same);", "Local"),
        ("export { Local as default };", "Local"),
        ("export { type Local as Public, same };", "Public (1), same (2)"),
        ("export { Local as Kept };", ""),
        ("export default Local.same;", ""),
        ("export default { Local, same };", ""),
    ],
)
def test_R28_an_export_apart_lists_the_public_name(
    project: Project, export: str, names: str
) -> None:
    source = f"class Local {{}}\nconst same = 1;\n{export}\n"
    text = listed(project, {}, {"web/src/a.ts": source})
    shown = names if not names or "(" in names else f"{names} (1)"
    assert text.strip() == (f"## New names\n\n- web/src/a.ts: {shown}" if shown else "")


def test_R28_new_rust_names_are_the_pub_ones(project: Project) -> None:
    add_rust(project)
    source = (
        "pub struct Gap;\nstruct Hidden;\npub(crate) fn fill() {}\n"
        "impl Gap {\n    pub fn size(&self) {}\n}\n"
    )
    text = listed(project, {}, {"vm/src/run.rs": source})
    assert section(text, "New names") == ["- vm/src/run.rs: Gap (1), fill (3)"]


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


def test_R28_without_one_vocabulary_no_names_are_listed(project: Project) -> None:
    project.drop_principle("one-vocabulary")
    assert listed(project, {}, {"api/src/a.py": "class Gap: ...\n"}).strip() == ""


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
    found = additions.sections(project.root, base, files, project.principles(), files)
    assert found == []


def test_R28_additions_say_when_git_fails(project: Project) -> None:
    commit(project, {"api/src/a.py": NOQA})
    files = ["api/src/a.py"]
    lines = additions.sections(
        project.root, "0" * 40, files, project.principles(), files
    )
    assert lines[1] == "## Opt-outs and names not read"
    assert lines[3].startswith("- not read: `git diff` failed in ")
    assert "fatal: " in lines[3]


ORDERS = "def one() -> int:\n    return 1\n"
COPIED: dict[str, str | bytes | None] = {
    "src/orders.py": f"{ORDERS}\n\n{total_function('order_total')}"
}


def clones_listed(project: Project, files: list[str]) -> str:
    before: dict[str, str | bytes | None] = {
        "src/billing.py": total_function("invoice_total"),
        "src/orders.py": ORDERS,
    }
    return listed(project, before, COPIED, files)


@pytest.mark.parametrize(
    ("files", "count"), [(["src/orders.py"], 1), (["src/billing.py"], 0)]
)
def test_R28_a_clone_is_listed_with_the_file_that_holds_the_copy(
    project: Project,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    files: list[str],
    count: int,
) -> None:
    folder = tmp_path_factory.mktemp("clones")
    put_first_on_path(monkeypatch, fake_jscpd(folder, "new-clone.json"))
    assert clones_listed(project, files).count("## Clones added") == count


def test_R28_without_jscpd_clones_are_not_measured(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    text = clones_listed(project, ["src/orders.py"])
    assert section(text, "Clones not measured") == [
        "- not measured: jscpd isn't on this shell's PATH; run: mise install, and "
        "activate mise in the shell"
    ]


def test_R28_without_code_nothing_is_measured(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    before: dict[str, str | bytes | None] = {"src/old.py": ORDERS}
    after: dict[str, str | bytes | None] = {"README.md": "x\n", "src/old.py": None}
    assert listed(project, before, after).strip() == ""


def test_R28_without_a_duplication_check_clones_are_not_measured(
    project: Project,
) -> None:
    data = project.principles()
    data["repo_checks"] = [c for c in data["repo_checks"] if c["id"] != "duplication"]
    project.write_principles(data)
    text = clones_listed(project, ["src/orders.py"])
    assert section(text, "Clones not measured") == [
        "- not measured: the project has no duplication check"
    ]


@pytest.mark.parametrize(
    ("does", "says"),
    [
        (
            ["echo 'bad key' >&2", "exit 1"],
            "jscpd gave no answer: it exited 1: bad key",
        ),
        (["sleep 60"], "jscpd gave no answer: it didn't finish in 5 s"),
        (["printf '\\351'", "exit 1"], "jscpd gave no answer: it exited 1: \ufffd"),
    ],
    ids=["fails", "hangs", "not UTF-8"],
)
def test_R28_a_failing_jscpd_says_why(
    project: Project,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    does: list[str],
    says: str,
) -> None:
    monkeypatch.setattr(complexity, "TOOL_TIMEOUT", 5)
    folder = tmp_path_factory.mktemp("clones")
    put_first_on_path(monkeypatch, fake_jscpd(folder, does=does))
    text = clones_listed(project, ["src/orders.py"])
    [line] = section(text, "Clones not measured")
    assert line.startswith(f"- not measured: {says}")
