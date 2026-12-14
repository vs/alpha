import json

import pytest

from alpha.generate import GenerateError
from alpha.merge import Change, classify, merge3, merge_settings, union_lines

BASE = "one\ntwo\nthree\nfour\nfive\nsix\n"


def test_separate_edits_merge_cleanly() -> None:
    ours = BASE.replace("one", "ONE")
    theirs = BASE.replace("five", "FIVE")
    text, conflicted = merge3(BASE, ours, theirs)
    assert not conflicted
    assert "ONE" in text and "FIVE" in text


def test_same_line_conflicts_with_three_labels() -> None:
    text, conflicted = merge3(
        BASE, BASE.replace("two", "mine"), BASE.replace("two", "alpha's")
    )
    assert conflicted
    for marker in ("<<<<<<< yours", "||||||| before", "=======", ">>>>>>> alpha"):
        assert marker in text


def test_untouched_file_takes_alphas_version() -> None:
    theirs = BASE.replace("three", "3")
    assert merge3(BASE, BASE, theirs) == (theirs, False)


def test_non_ascii_survives() -> None:
    base = "Grüße — ok\nb\nc\nd\ne\n"
    ours = base.replace("\nb\n", "\nB — ä\n")
    theirs = base.replace("\ne\n", "\nE\n")
    text, conflicted = merge3(base, ours, theirs)
    assert not conflicted
    assert text == "Grüße — ok\nB — ä\nc\nd\nE\n"


def test_missing_final_newline_survives() -> None:
    text, conflicted = merge3("a\nb", "a\nb", "a\nB")
    assert (text, conflicted) == ("a\nB", False)


def test_merge3_without_git_names_the_fix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "")
    with pytest.raises(GenerateError, match="Install git"):
        merge3("a\n", "b\n", "c\n")


def test_classify_new() -> None:
    assert classify("f", None, "A\n", None) == Change("f", "new", "A\n")


def test_classify_conflict_when_disk_exists_without_before() -> None:
    change = classify("f", None, "A\n", "B\n")
    assert change is not None and change.kind == "conflict"
    assert change.text is not None and "<<<<<<< yours" in change.text


def test_classify_change() -> None:
    assert classify("f", "x\n", "y\n", "x\n") == Change("f", "change", "y\n")


def test_classify_merge() -> None:
    base = BASE
    change = classify(
        "f", base, base.replace("five", "FIVE"), base.replace("one", "ONE")
    )
    assert change is not None and change.kind == "merge"
    assert change.text is not None and "ONE" in change.text and "FIVE" in change.text


def test_classify_conflict() -> None:
    change = classify("f", "x\n", "y\n", "z\n")
    assert change is not None and change.kind == "conflict"
    assert change.text is not None and ">>>>>>> alpha" in change.text


LIST = 'exclude = [\n  "a",\n]\n'


def with_list_line(line: str) -> str:
    return LIST.replace("]\n", f"{line}\n]\n")


def test_R11_2_insertions_at_one_place_keep_both() -> None:
    """List lines both sides inserted at one place keep both, the user's
    first; any other overlap keeps its markers."""
    merged = [
        (
            LIST,
            with_list_line('  "target",'),
            with_list_line('  "mine",'),
            with_list_line('  "mine",\n  "target",'),
        ),
        ("- a\n", "- a\n- target\n", "- a\n- mine\n", "- a\n- mine\n- target\n"),
        (
            "| a |\n",
            "| a |\n| target |\n",
            "| a |\n| mine |\n",
            "| a |\n| mine |\n| target |\n",
        ),
        (
            LIST,
            with_list_line('  "x",'),
            with_list_line('  "x",'),
            with_list_line('  "x",'),
        ),
        (
            LIST,
            with_list_line("  'target',"),
            with_list_line("  'mine',"),
            with_list_line("  'mine',\n  'target',"),
        ),
    ]
    for base, after, disk, expected in merged:
        change = classify("x.toml", base, after=after, disk=disk)
        assert change == Change("x.toml", "merge", expected)

    tool = "[tool.ruff]\n"
    conflicting: list[tuple[str | None, str, str]] = [
        (tool, tool + "line-length = 88\n", tool + "line-length = 100\n"),
        (
            "[tool.a]\nk = 1\n",
            "[tool.a]\nk = 1\n\n[tool.x]\nw = 3\n",
            "[tool.a]\nk = 1\n\n[tool.y]\nz = 2\n",
        ),
        (LIST, with_list_line("line-length = 88"), with_list_line('  "mine",')),
        (LIST, with_list_line('  "target",'), with_list_line('  "mine"')),
        (tool, tool + '"line-length" = "88"\n', tool + '"line-length" = "100"\n'),
        (tool, tool + "'a' = 'y'\n", tool + "'a' = 'x'\n"),
        (
            '{\n  "a": 1,\n  "z": 2\n}\n',
            '{\n  "a": 1,\n  "model": "opus",\n  "z": 2\n}\n',
            '{\n  "a": 1,\n  "model": "sonnet",\n  "z": 2\n}\n',
        ),
        (
            'l = [\n  "a",\n  "b",\n]\n',
            'l = [\n  "a",\n  "b",\n  "t",\n]\n',
            'l = [\n  "a",\n]\n',
        ),
        ("a\n", "a\n\n\n", "a\n\n"),
        (None, '  "target",\n', '  "mine",\n'),
    ]
    for base, after, disk in conflicting:
        change = classify("x.toml", base, after=after, disk=disk)
        assert change is not None and change.kind == "conflict", (base, after, disk)
        assert change.text is not None and "<<<<<<< yours\n" in change.text

    rest = "\n[tool.ruff]\nline-length = 80\n"
    change = classify(
        "x.toml",
        LIST + rest,
        after=with_list_line('  "target",') + rest.replace("80", "88"),
        disk=with_list_line('  "mine",') + rest.replace("80", "100"),
    )
    assert change == Change(
        "x.toml",
        "conflict",
        with_list_line('  "mine",\n  "target",')
        + "\n[tool.ruff]\n"
        + "<<<<<<< yours\nline-length = 100\n"
        + "||||||| before\nline-length = 80\n"
        + "=======\nline-length = 88\n"
        + ">>>>>>> alpha\n",
    )


def test_R11_2_an_unclosed_marker_keeps_its_lines() -> None:
    """A marker line in alpha's render opens no hunk that closes: its lines
    stay, and the file still needs a hand merge."""
    stray = "<<<<<<< yours\n- a\n"
    change = classify(
        "x.toml",
        LIST,
        after=with_list_line('  "target",') + stray,
        disk=with_list_line('  "mine",'),
    )
    assert change == Change(
        "x.toml", "conflict", with_list_line('  "mine",\n  "target",') + stray
    )


def test_R11_2_conflict_markers_the_user_committed_stay() -> None:
    """A conflict an earlier update left and the user committed is theirs to
    resolve: no hunk of the file is resolved for them."""
    keep = 'keep = [\n  "k",\n]\n'
    leftover = keep.replace(
        "]\n",
        '<<<<<<< yours\n  "p",\n||||||| before\n=======\n  "q",\n>>>>>>> alpha\n]\n',
    )
    before = LIST + "\n" + keep
    disk = with_list_line('  "mine",') + "\n" + leftover
    after = with_list_line('  "target",') + "\n" + keep
    change = classify("x.toml", before, after=after, disk=disk)
    assert change == Change("x.toml", "conflict", merge3(before, disk, after)[0])
    assert change is not None and change.text is not None
    assert leftover in change.text


def test_classify_skipped() -> None:
    assert classify("f", "x\n", "y\n", None) == Change("f", "skipped", None)


def test_classify_stale() -> None:
    assert classify("f", "x\n", None, "x\n") == Change("f", "stale", None)


def test_classify_no_change_cases() -> None:
    assert classify("f", None, "A\n", "A\n") is None
    assert classify("f", "x\n", "x\n", "edited\n") is None
    assert classify("f", "x\n", "x\n", None) is None
    assert classify("f", "x\n", None, None) is None


def test_union_lines_keeps_the_repo_and_adds_the_rest() -> None:
    disk = "node_modules/\n.env\n# local\nbuild/"
    merged = union_lines(disk, ".env\n.venv/\n\n.claude/alpha/state/\n")
    assert merged == (
        "node_modules/\n.env\n# local\nbuild/\n"
        "\n# alpha\n.venv/\n.claude/alpha/state/\n"
    )
    assert merged.startswith(disk)


def test_union_lines_nothing_missing_is_unchanged() -> None:
    assert union_lines("a\nb\n", "b\n  a\n") == "a\nb\n"
    assert union_lines("", "a\n") == "# alpha\na\n"


ALPHA_STOP = "python3 .claude/alpha/hooks/stop_checks.py"
ALPHA_START = "python3 .claude/alpha/hooks/context.py"
SETTINGS_REPO = {
    "permissions": {"allow": ["Bash(npm test:*)"], "defaultMode": "acceptEdits"},
    "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]},
    "env": {"FOO": "1"},
}
SETTINGS_ALPHA = {
    "permissions": {
        "allow": ["Bash(uv run:*)", "Bash(npm test:*)"],
        "deny": ["Bash(git push --force:*)"],
        "defaultMode": "default",
    },
    "hooks": {
        "Stop": [{"hooks": [{"type": "command", "command": ALPHA_STOP}]}],
        "SessionStart": [{"hooks": [{"type": "command", "command": ALPHA_START}]}],
    },
}


def test_merge_settings_unions_lists_and_objects() -> None:
    result = merge_settings(json.dumps(SETTINGS_REPO), json.dumps(SETTINGS_ALPHA), None)
    assert result is not None
    merged = json.loads(result[0])
    assert merged["permissions"]["allow"] == ["Bash(npm test:*)", "Bash(uv run:*)"]
    assert merged["permissions"]["deny"] == ["Bash(git push --force:*)"]
    assert [e["hooks"][0]["command"] for e in merged["hooks"]["Stop"]] == [
        "mine",
        ALPHA_STOP,
    ]
    assert "SessionStart" in merged["hooks"] and merged["env"] == {"FOO": "1"}
    again = merge_settings(result[0], json.dumps(SETTINGS_ALPHA), None)
    assert again is not None and json.loads(again[0]) == merged  # no duplicates


def test_merge_settings_replaces_alphas_entries() -> None:
    """A renamed hook replaces the old one, and a permission alpha's last
    render had and this one hasn't goes; the user's own entries stay."""
    old = {
        **SETTINGS_ALPHA,
        "permissions": {"allow": ["Bash(uv run:*)", "Bash(cargo mutants:*)"]},
        "hooks": {
            "SessionStart": [
                {
                    "hooks": [
                        {
                            "type": "command",
                            "command": ALPHA_START.replace(
                                "context.py", "session_start.py"
                            ),
                        }
                    ]
                }
            ]
        },
    }
    disk = merge_settings(json.dumps(SETTINGS_REPO), json.dumps(old), None)
    assert disk is not None
    result = merge_settings(disk[0], json.dumps(SETTINGS_ALPHA), json.dumps(old))
    assert result is not None
    merged = json.loads(result[0])
    commands = [
        h["command"] for g in merged["hooks"]["SessionStart"] for h in g["hooks"]
    ]
    assert commands == [ALPHA_START]
    assert "Bash(cargo mutants:*)" not in merged["permissions"]["allow"]
    assert "Bash(npm test:*)" in merged["permissions"]["allow"]
    assert merged["hooks"]["Stop"][0]["hooks"][0]["command"] == "mine"


def test_merge_settings_keeps_repo_scalars_with_a_note() -> None:
    result = merge_settings(json.dumps(SETTINGS_REPO), json.dumps(SETTINGS_ALPHA), None)
    assert result is not None
    text, notes = result
    assert json.loads(text)["permissions"]["defaultMode"] == "acceptEdits"
    assert notes == [
        'permissions.defaultMode: kept yours ("acceptEdits"), alpha\'s is "default"'
    ]


def test_merge_settings_invalid_repo_file() -> None:
    assert merge_settings("{nope", "{}", None) is None
    assert merge_settings("[1]", "{}", None) is None


def test_union_lines_keeps_alphas_negations_last() -> None:
    disk = ".env*\n!.env.example\n"
    merged = union_lines(disk, ".env\n.env.*\n**/.env.*\n!.env.example\n")
    assert merged.startswith(disk)
    tail = merged.split("# alpha\n", 1)[1].splitlines()
    assert tail == [".env", ".env.*", "**/.env.*", "!.env.example"]


def test_crlf_line_endings_survive() -> None:
    """A file a user keeps with CRLF endings must come back with them, or the
    merge rewrites every line."""
    base = BASE.replace("\n", "\r\n")
    ours = base.replace("one", "ONE")
    theirs = base.replace("five", "FIVE")
    text, conflicted = merge3(base, ours, theirs)
    assert not conflicted
    assert text == base.replace("one", "ONE").replace("five", "FIVE")
