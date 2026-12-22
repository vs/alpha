"""The functions whose complexity a change adds or removes, as the review
brief lists them (spec, R28 (brief-facts))."""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

import complexity
import pytest
from helpers import complex_function

from alpha.recipes import RecipeBook

from .conftest import HOOKS, Project, add_rust, measure_with_ruff, section

WIDE = "def {}(a: int, b: int, c: int, d: int, e: int, g: int) -> None: ...\n"


def table(project: Project, component: str, **changes: Any) -> None:
    data = project.principles()
    comp = next(c for c in data["components"] if c["name"] == component)
    comp["complexity"].update(changes)
    project.write_principles(data)


def commit(project: Project, files: dict[str, str | None]) -> None:
    """Write each file, or delete it for None, and commit them all."""
    for rel, text in files.items():
        if text is None:
            (project.root / rel).unlink()
        else:
            project.write(rel, text)
    project.git("add", "-A")
    project.git("commit", "-q", "-m", "feat: Change code")


def listed(
    project: Project, before: dict[str, str], after: dict[str, str | None]
) -> str:
    """The sections for a change from `before` to `after`."""
    commit(project, {"README.md": "# Base\n", **before})
    base = project.git("rev-parse", "HEAD^{tree}").stdout.strip()
    commit(project, after)
    lines = complexity.sections(project.root, base, list(after), project.principles())
    return "\n".join([*lines, "", ""])


def in_class(name: str, body: str) -> str:
    indented = "".join(f"    {line}\n" for line in body.splitlines())
    return f"class {name}:\n{indented}\n\n"


def test_R28_a_missing_tool_is_not_measured(project: Project) -> None:
    table(project, "api", command="no-such-tool {files}")
    project.set_commands("api", setup="uv sync")
    text = listed(project, {}, {"api/src/a.py": complex_function("f")})
    assert section(text, "Complexity not measured") == [
        "- api: not measured: no-such-tool isn't installed; run its setup command: "
        "uv sync"
    ]
    assert "## Complexity added" not in text


def test_R28_rust_is_not_measured(project: Project) -> None:
    add_rust(project)
    text = listed(project, {}, {"vm/src/run.rs": "fn run() {}\n"})
    assert section(text, "Complexity not measured") == [
        "- vm: not measured: its recipe, rust, has no command that measures "
        "single files"
    ]


@pytest.mark.parametrize(
    ("command", "why"),
    [
        ("sh -c 'echo no config; exit 2' {files}", "sh failed (exit 2): no config"),
        ("sh -c 'echo gibberish; exit 1' {files}", "sh failed (exit 1): gibberish"),
        (
            "echo 'elsewhere.py:1:1: C901 x'; : {files}",
            "echo names api/elsewhere.py, which it wasn't given",
        ),
        ("printf '\\377'; exit 1; : {files}", "printf failed (exit 1): \ufffd"),
        ("sleep 5; : {files}", "sleep took longer than 0.2s"),
    ],
)
def test_R28_a_failing_tool_is_not_measured(
    project: Project, monkeypatch: pytest.MonkeyPatch, command: str, why: str
) -> None:
    table(project, "api", command=command)
    if command.startswith("sleep"):
        monkeypatch.setattr(complexity, "TOOL_TIMEOUT", 0.2)
    text = listed(project, {}, {"api/src/a.py": "x = 1\n"})
    assert section(text, "Complexity not measured") == [f"- api: not measured: {why}"]


def test_R28_an_unchanged_function_is_not_listed(project: Project) -> None:
    measure_with_ruff(project)
    kept = complex_function("kept")
    moved = {"api/src/a.py": f"import os\n\nprint(os.name)\n\n\n{kept}"}
    assert listed(project, {"api/src/a.py": kept}, {**moved}).strip() == ""


def test_R28_a_moved_file_is_compared_with_its_old_text(project: Project) -> None:
    measure_with_ruff(project)
    old = complex_function("kept") + "\n\n" + complex_function("gone")
    text = listed(
        project,
        {"api/src/a.py": old},
        {"api/src/a.py": None, "api/lib/b.py": old + "\n\n" + WIDE.format("wide")},
    )
    assert section(text, "Complexity added") == ["- api/lib/b.py: wide (PLR0913)"]
    assert "## Complexity removed" not in text


def test_R28_new_and_deleted_files_are_compared(project: Project) -> None:
    measure_with_ruff(project)
    text = listed(
        project,
        {"api/src/old.py": complex_function("f")},
        {"api/src/old.py": None, "api/src/new.py": WIDE.format("wide")},
    )
    assert section(text, "Complexity added") == ["- api/src/new.py: wide (PLR0913)"]
    assert section(text, "Complexity removed") == ["- api/src/old.py: f (C901)"]


def test_R28_a_renamed_function_is_listed_under_both_names(project: Project) -> None:
    measure_with_ruff(project)
    text = listed(
        project,
        {"api/src/a.py": complex_function("before")},
        {"api/src/a.py": complex_function("after")},
    )
    assert section(text, "Complexity added") == ["- api/src/a.py: after (C901)"]
    assert section(text, "Complexity removed") == [
        "- api/src/a.py: before (C901); functions the change adds there: after"
    ]


def test_R28_methods_of_one_name_are_told_apart(project: Project) -> None:
    measure_with_ruff(project)
    simple, tangled = "def run(x): ...\n", complex_function("run")
    text = listed(
        project,
        {"api/src/a.py": in_class("A", tangled) + in_class("B", simple)},
        {"api/src/a.py": in_class("A", simple) + in_class("B", tangled)},
    )
    assert section(text, "Complexity added") == ["- api/src/a.py: B.run (C901)"]
    assert section(text, "Complexity removed") == ["- api/src/a.py: A.run (C901)"]


def test_R28_a_function_with_two_findings_is_one_line(project: Project) -> None:
    measure_with_ruff(project)
    both = complex_function("f").replace("x: int", "x: int, a, b, c, d, e")
    text = listed(project, {"api/src/a.py": "x = 1\n"}, {"api/src/a.py": both})
    assert section(text, "Complexity added") == ["- api/src/a.py: f (C901, PLR0913)"]


def test_R28_added_functions_are_those_of_the_same_file(project: Project) -> None:
    measure_with_ruff(project)
    text = listed(
        project,
        {"api/src/a.py": complex_function("f"), "api/src/b.py": "x = 1\n"},
        {
            "api/src/a.py": "LIMIT = 3\n\n\nclass C: ...\n\n\ndef f(x): ...\n",
            "api/src/b.py": "def elsewhere(): ...\n",
        },
    )
    assert section(text, "Complexity removed") == ["- api/src/a.py: f (C901)"]


def test_R28_any_file_name_reaches_the_tool(project: Project) -> None:
    data = project.principles()
    api = next(c for c in data["components"] if c["name"] == "api")
    api.update(path=".", source_globs=["**/*.py"])
    data["components"] = [api]
    project.write_principles(data)
    measure_with_ruff(project)
    names = ["-lead.py", "a dir/it's a $HOME.py"]
    text = listed(
        project,
        {name: complex_function("f") for name in names},
        {name: complex_function("k") for name in names},
    )
    assert section(text, "Complexity added") == [f"- {n}: k (C901)" for n in names]
    assert len(section(text, "Complexity removed")) == 2


def test_R28_the_older_text_is_measured_by_the_projects_settings(
    project: Project,
) -> None:
    """Settings that set a rule aside for a folder hold for the older text."""
    measure_with_ruff(project)
    settings = '[lint.per-file-ignores]\n"tests/**" = ["C901"]\n'
    text = listed(
        project,
        {"api/ruff.toml": settings, "api/tests/test_a.py": complex_function("f")},
        {"api/tests/test_a.py": "def f(x): ...\n"},
    )
    assert text.strip() == ""


@pytest.mark.parametrize("broken_now", [False, True])
def test_R28_a_file_the_tool_cant_parse_is_not_measured(
    project: Project, broken_now: bool
) -> None:
    measure_with_ruff(project)
    texts = ["def (\n" + complex_function("f"), complex_function("f")]
    before, after = reversed(texts) if broken_now else texts
    text = listed(
        project,
        {"api/src/a.py": before, "api/src/b.py": ""},
        {"api/src/a.py": after, "api/src/b.py": complex_function("k")},
    )
    assert section(text, "Complexity added") == ["- api/src/b.py: k (C901)"]
    assert section(text, "Complexity not measured") == [
        "- api/src/a.py: not measured: the linter can't parse it"
    ]
    assert "## Complexity removed" not in text


@pytest.mark.parametrize("latin_now", [False, True])
def test_R28_a_file_that_isnt_utf8_is_not_measured(
    project: Project, latin_now: bool
) -> None:
    """Both linters skip such a file without failing."""
    measure_with_ruff(project)
    path = project.write("api/src/a.py")
    texts = [complex_function("f").encode(), b"# caf\xe9\n"]
    before, after = texts if latin_now else reversed(texts)
    path.write_bytes(before)
    commit(project, {})
    base = project.git("rev-parse", "HEAD^{tree}").stdout.strip()
    path.write_bytes(after)
    commit(project, {})
    lines = complexity.sections(
        project.root, base, ["api/src/a.py"], project.principles()
    )
    assert lines == [
        "",
        "## Complexity not measured",
        "",
        "- api/src/a.py: not measured: it isn't UTF-8",
    ]


def test_R28_a_base_git_cant_read_is_not_measured(
    project: Project,
) -> None:
    commit(project, {"api/src/a.py": "x = 1\n"})
    base = project.git("rev-parse", "HEAD^{tree}").stdout.strip()
    commit(project, {"api/src/a.py": "x = 2\n"})
    files, principles = ["api/src/a.py"], project.principles()
    lines = complexity.sections(project.root, "0" * 40, files, principles)
    assert lines[3].startswith("- api: not measured: `git diff` failed in ")
    assert f"fatal: bad object {'0' * 40}" in lines[3]
    blob = project.git("rev-parse", "HEAD~1:api/src/a.py").stdout.strip()
    (project.root / ".git/objects" / blob[:2] / blob[2:]).unlink()
    lines = complexity.sections(project.root, base, files, principles)
    assert lines[3].startswith("- api: not measured: git checkout-index failed (exit ")


def test_R28_a_missing_file_is_not_measured(project: Project) -> None:
    measure_with_ruff(project)
    (project.root / "api/src").mkdir(parents=True)
    (project.root / "api/src/a.py").symlink_to("gone.py")
    text = listed(project, {}, {"api/src/b.py": "x = 1\n"})
    assert text.strip() == ""
    (project.root / "api/src/a.py").unlink()
    (project.root / "api/src/a.py").symlink_to("elsewhere.py")
    base = project.git("rev-parse", "HEAD^{tree}").stdout.strip()
    commit(project, {})
    lines = complexity.sections(
        project.root, base, ["api/src/a.py"], project.principles()
    )
    assert lines[1] == "## Complexity not measured"
    assert lines[3].startswith("- api: not measured: ")


def test_R28_a_test_file_is_measured_and_a_file_of_another_part_isnt(
    project: Project,
) -> None:
    measure_with_ruff(project)
    commit(project, {"README.md": "# Base\n"})
    base = project.git("rev-parse", "HEAD^{tree}").stdout.strip()
    wide = WIDE.format("wide")
    commit(project, {"api/tests/test_a.py": wide, "api/src/b.py": wide})
    lines = complexity.sections(
        project.root, base, ["api/tests/test_a.py"], project.principles()
    )
    assert lines[3:] == ["- api/tests/test_a.py: wide (PLR0913)"]


def test_R28_only_a_components_code_is_measured(project: Project) -> None:
    table(project, "api", command="no-such-tool {files}")
    text = listed(project, {}, {"api/notes.md": "x\n", "scripts/a.py": "x = 1\n"})
    assert text.strip() == ""


# Prints Biome's github line for each line of a file marked `// complex`; Biome
# reports an arrow function at the line of its `=>`.
FAKE_BIOME = """\
import json, sys
folder, *files = sys.argv[1:]
json.load(open(folder + "/biome.json"))
found = 0
for path in files:
    for n, line in enumerate(open(path), 1):
        if "// complex" in line:
            found = 1
            print(
                "::error title=lint/complexity/noExcessiveCognitiveComplexity,"
                f"file={path.replace(',', '%2C')},line={n},endLine={n}::Excessive"
            )
sys.exit(found)
"""
TYPESCRIPT = """\
export class Cart {
  private total(): number { // complex
    const inner = 1;
    return inner;
  }

  handle = async (event: Event) => { // complex
  };

  async price<T>(
    item: T,
  ): Promise<number> {
    if (item) {
      retry(() => { // complex
      });
    }
  }
}

export const arrow = (x: number): number => { // complex
};

export function plain(x: number) { // complex
}

describe("cart", () => { // complex
});

export const Panel = ({
  x,
}: { x: number }) => { // complex
};

class Till {
  static open = async (
    x: number,
  ) => { // complex
  };
}

function closed() {
}

setup({
  a: 1,
}, () => { // complex
});

const limit = 1;
describe(
  "till",
  () => { // complex
  },
);
"""


def test_R28_names_tell_typescript_functions_from_calls() -> None:
    text = """\
type Handler = (event: Event) => void;
const ids = items.map((item) => item.id);
const total = (a + b) * 2;
export const many = (
  a: number,
) => {
  if (a) {
  }
};
const api = {
  load: async () => {
    fetch(
      url,
    );
  },
  limit: 3,
  save(item: Item): void {
  },
};
"""
    found = [n.qualified for n in complexity.names("a.ts", text) if n.function]
    assert found == ["many", "api.load", "api.save"]


METHODS = """\
class Store {
  shape(): { a: number } {
  }
  generic<T>(x: T): Promise<Map<string, T>> {
  }
  union(x: number): string | null {
  }
  predicate(x: unknown): x is Store {
  }
  fallback(x = load(1)) {
  }
  later(
    x: number,
  ): { a: number } {
  }
}
"""
CALLS = """\
function load(x: number) {
  if (x) {
  } else if (ready(x)) {
  }
  while (
    x
  ) {
  }
  expect(load(1)).toEqual({
    a: 1,
  });
  send(x ? load(1) : {
    a: 1,
  });
  fetch(
    url,
  ).then((x) => {
  });
}
"""


def test_R28_only_a_return_type_stands_before_a_methods_body() -> None:
    def functions(text: str) -> list[str]:
        return [n.qualified for n in complexity.names("a.ts", text) if n.function]

    methods = ["shape", "generic", "union", "predicate", "fallback", "later"]
    assert functions(METHODS) == [f"Store.{name}" for name in methods]
    assert functions(CALLS) == ["load"]


@pytest.mark.parametrize(
    "text",
    [
        "function f() {\n  send(\n" + "    value,\n" * 200 + "  );\n}\n",
        "function f() {\n  a(b)" + " a()" * 80_000 + "\n}\n",
    ],
    ids=["arguments on their own lines", "long line"],
)
def test_R28_names_are_read_in_time(text: str) -> None:
    """In a process of its own: a pattern that backtracks can't be stopped."""
    code = "import complexity, sys; n = complexity.names('a.ts', sys.stdin.read())"
    done = subprocess.run(
        [
            sys.executable,
            "-c",
            f"{code}; print([x.qualified for x in n if x.function])",
        ],
        input=text,
        env={**os.environ, "PYTHONPATH": str(HOOKS)},
        capture_output=True,
        text=True,
        timeout=3,
    )
    assert done.stdout.strip() == "['f']", done.stderr


def measure_with_fake_biome(project: Project, tmp_path: Path) -> None:
    fake = tmp_path / "biome.py"
    fake.write_text(FAKE_BIOME)
    data = project.principles()
    web = next(c for c in data["components"] if c["name"] == "web")
    command = f"{shlex.quote(sys.executable)} {shlex.quote(str(fake))}"
    web["complexity"] = {
        **RecipeBook().data("typescript")["complexity"],
        "command": command + " {folder} {files}",
    }
    project.write_principles(data)


def test_R28_a_file_moved_in_is_measured_by_its_components_settings(
    project: Project, tmp_path: Path
) -> None:
    measure_with_fake_biome(project, tmp_path)
    kept = "export function kept() { // complex\n}\n"
    text = listed(
        project,
        {"web/biome.json": "{}", "shared/a.ts": kept},
        {"shared/a.ts": None, "web/src/a.ts": kept},
    )
    assert text.strip() == ""


def test_R28_a_config_above_the_component_is_found(
    project: Project, tmp_path: Path
) -> None:
    """The fake reads its config from the folder it is given; an ignore file in
    the component's own folder is no config."""
    measure_with_fake_biome(project, tmp_path)
    tangled = "export function {}() {{ // complex\n}}\n"
    text = listed(
        project,
        {
            "biome.json": "{}",
            "web/.gitignore": "dist\n",
            "web/src/a.ts": tangled.format("before"),
        },
        {"web/src/a.ts": tangled.format("after")},
    )
    rule = "(noExcessiveCognitiveComplexity)"
    assert section(text, "Complexity added") == [f"- web/src/a.ts: after {rule}"]
    assert section(text, "Complexity removed") == [
        f"- web/src/a.ts: before {rule}; functions the change adds there: after"
    ]


def test_R28_typescript_functions_are_named(project: Project, tmp_path: Path) -> None:
    measure_with_fake_biome(project, tmp_path)
    before = {
        "web/biome.json": json.dumps({}),
        "web/src/a, b.ts": "export function plain() { // complex\n}\n",
        "web/src/b.ts": "class Old {\n  run() { // complex\n  }\n}\n",
    }
    split = (
        "class Old {\n  run() {\n    this.half();\n  }\n\n  half() {\n  }\n}\n"
        "const Half = ({\n  x,\n}: { x: number }) => {\n};\n"
    )
    text = listed(
        project, before, {"web/src/a, b.ts": TYPESCRIPT, "web/src/b.ts": split}
    )
    rule = "(noExcessiveCognitiveComplexity)"
    assert section(text, "Complexity added") == [
        f"- web/src/a, b.ts: Cart.total {rule}",
        f"- web/src/a, b.ts: Cart.handle {rule}",
        f"- web/src/a, b.ts: Cart.price {rule}",
        f"- web/src/a, b.ts: arrow {rule}",
        "- web/src/a, b.ts: an unnamed function "
        f"({', '.join(['noExcessiveCognitiveComplexity'] * 3)})",
        f"- web/src/a, b.ts: Panel {rule}",
        f"- web/src/a, b.ts: Till.open {rule}",
    ]
    assert section(text, "Complexity removed") == [
        f"- web/src/b.ts: Old.run {rule}; functions the change adds there: Old.half, "
        "Half"
    ]


def test_R28_older_files_longer_than_a_command_line_are_read(
    project: Project, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Together the paths pass macOS's 1 MB for a command, and Linux's 128 KB."""
    project.write("a.py", "x = 1\n")
    blob = project.git("hash-object", "-w", "a.py").stdout.strip()
    paths = [f"{'long' * 50}_{i}.py" for i in range(5500)]
    listing = "".join(f"100644 {blob}\t{path}\n" for path in paths)
    subprocess.run(
        ["git", "update-index", "--index-info"],
        cwd=project.root,
        input=listing,
        text=True,
        check=True,
    )
    tree = project.git("write-tree").stdout.strip()
    older = tmp_path_factory.mktemp("older") / "tree"
    complexity.check_out(project.root, tree, paths, older)
    assert (older / paths[-1]).read_text() == "x = 1\n"
