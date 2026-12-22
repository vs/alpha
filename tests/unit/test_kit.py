"""What the kit ships, as a whole."""

import ast
import contextlib
import functools
import io
import re
import subprocess
import tokenize
import tomllib
from pathlib import Path

import pytest

from alpha import shell
from alpha.cli import PLUGIN_ROOT, build_parser

# `alpha <word> [<word>]` meant as a command: the first word is a subcommand
# or hyphenated, or a cue (run, rerun, then, a quote or backtick) comes first.
MENTION = re.compile(
    r"(?P<cue>(?:\b(?:run|rerun|then) |[\"'`])?)"
    r"\balpha (?P<first>[a-z][a-z-]*)(?: (?P<second>[a-z][a-z-]*))?"
)


def _string_literals(path: Path) -> list[str]:
    """Each string in the module, an f-string's parts joined around {}."""
    found: list[str] = []
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.JoinedStr):
            found.append(
                "".join(
                    v.value
                    if isinstance(v, ast.Constant) and isinstance(v.value, str)
                    else "{}"
                    for v in node.values
                )
            )
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.append(node.value)
    return found


@functools.cache
def _invalid(*words: str) -> bool:
    """Whether the CLI rejects `words` as an unknown (sub)command."""
    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.suppress(SystemExit):
        build_parser().parse_args(list(words))
    return "invalid choice" in err.getvalue()


def test_every_alpha_command_named_in_a_message_exists():
    sources = [
        p
        for folder in ("src/alpha", "project-files")
        for p in (PLUGIN_ROOT / folder).rglob("*.py")
    ]
    wrong: list[str] = []
    for path in sources:
        for text in _string_literals(path):
            for m in MENTION.finditer(text):
                first, second = m["first"], m["second"]
                if _invalid(first):
                    if m["cue"] or "-" in first:
                        wrong.append(f"{path.name}: alpha {first}")
                elif second and _invalid(first, second):
                    wrong.append(f"{path.name}: alpha {first} {second}")
    assert wrong == []


def test_dev_python_is_pinned_once_for_mise_and_uv():
    """mise installs the Python in mise.toml; uv, locally and in CI, runs on
    the one in .python-version. They must be the same."""
    tools = tomllib.loads((PLUGIN_ROOT / "mise.toml").read_text("utf-8"))["tools"]
    pinned = (PLUGIN_ROOT / ".python-version").read_text("utf-8").strip()
    assert tools["python"] == pinned
    assert "uv" in tools


def _comments(path: Path) -> list[tuple[int, str]]:
    """(line, text) of each comment, read as Python reads the file: by
    readline, since str.splitlines also breaks at U+2028 inside strings."""
    with tokenize.open(path) as source:
        return [
            (token.start[0], token.string)
            for token in tokenize.generate_tokens(source.readline)
            if token.type == tokenize.COMMENT
        ]


def test_no_type_check_is_silenced_in_python():
    """never-weaken-checks: narrow an Optional or fix the type instead. Only
    real comments count, not the strings tests use to prove the guard
    blocks such comments."""
    silenced = [
        f"{path.relative_to(PLUGIN_ROOT)}:{line}"
        for folder in ("src", "project-files", "tests")
        for path in (PLUGIN_ROOT / folder).rglob("*.py")
        for line, text in _comments(path)
        if "type: ignore" in text or "pyright: ignore" in text
    ]
    assert silenced == []


GIT_ARGV = re.compile(r'\[\s*"git"\s*,')


def test_every_git_call_in_src_goes_through_the_runner():
    """shell.git runs git under GIT_TIMEOUT and reports a stuck or missing git
    the same way; a direct call can hang a command or end in a traceback. The
    whole text is searched, since the formatter puts a long argv's "git" on
    the line after its bracket."""
    direct = sorted(
        f"{path.relative_to(PLUGIN_ROOT)}:{text.count(chr(10), 0, m.start()) + 1}"
        for path in (PLUGIN_ROOT / "src" / "alpha").rglob("*.py")
        if path.name != "shell.py"
        for text in [path.read_text("utf-8")]
        for m in GIT_ARGV.finditer(text)
    )
    assert direct == []


def test_git_never_hands_a_replaced_byte_on(tmp_path: Path):
    """What git shows of a file can be written back to it, so a byte that isn't
    UTF-8 fails the read; a replacement character would be saved over it."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "menu.txt").write_bytes(b"caf\xe9\n")
    blob = shell.git(tmp_path, "hash-object", "-w", "menu.txt").stdout.strip()
    with pytest.raises(UnicodeDecodeError):
        shell.git(tmp_path, "cat-file", "blob", blob)


def test_no_command_alpha_runs_must_print_utf8():
    """A project's tools, its git hooks and filters, and file names print any
    bytes: a strict read ends a hook in a traceback, which Claude Code takes
    for a pass."""
    strict = [
        f"{path.relative_to(PLUGIN_ROOT)}:{call.lineno}"
        for folder in ("project-files", "src")
        for path in sorted((PLUGIN_ROOT / folder).rglob("*.py"))
        for call in ast.walk(ast.parse(path.read_text("utf-8")))
        if isinstance(call, ast.Call)
        and ast.unparse(call.func).startswith("subprocess.")
        and {"text", "encoding"} & (given := {k.arg for k in call.keywords})
        and "errors" not in given
    ]
    assert strict == []
