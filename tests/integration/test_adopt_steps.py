"""The compliance plan of an adopted repo."""

import json
import subprocess
import tomllib
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from helpers import (
    PLUGIN_ROOT,
    adoption_answers,
    existing_repo,
    facts,
    git,
    prove,
    run_cli,
)

from alpha import adopt, apply, cli, shell
from alpha.adopt import AdoptError, done, drop, gaps, merge_steps
from alpha.answers import AnswersError, load_answers, next_step
from alpha.defaults import Source, load_defaults
from alpha.generate import GenerateError, load_project_principles, render_project
from alpha.gitops import PROPOSALS, commit
from alpha.principles import build_principles
from alpha.registry import default_registry
from alpha.repo_checks import CONSISTENCY_BASELINE
from alpha.shell import GitError

PROJECT = ".claude/alpha/project.json"
PLAN = ".claude/alpha/adoption.json"


def step(sid: str = "p2-lint-ml", **fields: Any) -> dict[str, Any]:
    return {
        "id": sid,
        "phase": "P2",
        "title": "Add a linter for ml",
        "why": "Nothing checks ml's code style.",
        "component": "ml",
        "principles": ["no-dead-code"],
        "acceptance": [
            {"recipe": "ml.commands.lint"},
            {"run": "mise run check:component:ml"},
        ],
        "status": "pending",
        **fields,
    }


def answers_with(tmp_path: Path, steps: list[dict[str, Any]]) -> Any:
    (tmp_path / "LICENSE").write_text("Ours.\n")
    adoption_answers(tmp_path, steps=steps)
    return load_answers(tmp_path / PROJECT)


def test_steps_load(tmp_path: Path):
    steps = [
        step("p1-format-ml", phase="P1"),
        step(depends_on=["p1-format-ml"], branch="alpha/p2-lint-ml"),
        step(
            "p4-errors",
            phase="P4",
            component=None,
            acceptance=[{"confirm": "Every API error says how to fix it"}],
            status="dropped",
            reason="The CLI has no user-facing errors yet.",
        ),
    ]
    del steps[2]["component"]
    a = answers_with(tmp_path, steps)
    assert [s.id for s in a.steps] == ["p1-format-ml", "p2-lint-ml", "p4-errors"]
    assert a.steps[1].depends_on == ("p1-format-ml",)
    assert a.steps[1].acceptance[1].kind == "run"
    assert a.steps[2].reason == "The CLI has no user-facing errors yet."
    assert a.steps[2].component is None


@pytest.mark.parametrize(
    ("steps", "message"),
    [
        ([step("P2_Lint")], r"steps\[0\]\.id: 'P2_Lint' isn't a lowercase id"),
        ([step(), step()], r"steps\[1\]\.id: p2-lint-ml is used twice"),
        ([step(phase="P9")], r"steps\[0\]\.phase"),
        ([step(status="later")], r"steps\[0\]\.status"),
        ([step(depends_on=["p9-later"])], r"isn't a step listed before this one"),
        ([step(acceptance=[])], r"steps\[0\]\.acceptance: is empty"),
        (
            [step(acceptance=[{"vibes": "ok"}])],
            r"acceptance\[0\]: must name exactly one",
        ),
        (
            [step(acceptance=[{"recipe": "ghost.coverage"}])],
            r"no component named 'ghost'",
        ),
        (
            [step(acceptance=[{"recipe": "ml.commands.deploy"}])],
            r"isn't a recipe field",
        ),
        (
            [step(acceptance=[{"no_baseline": "x", "dir": "a"}])],
            r"dir: only goes with run",
        ),
        ([step(status="dropped")], r"reason: is missing for a dropped step"),
        ([step(component="ghost")], r"steps\[0\]\.component: no component named"),
        (
            [step(owner="me")],
            r"steps\[0\]\.owner: unknown key\. Remove it; allowed keys are acceptance,",
        ),
        ([step(decision=3)], r"steps\[0\]\.decision: unknown key"),
    ],
)
def test_bad_steps_are_named(tmp_path: Path, steps: list[dict[str, Any]], message: str):
    with pytest.raises(AnswersError, match=message):
        answers_with(tmp_path, steps)


# --- alpha adopt gaps ---

DEFAULTS = load_defaults(Source(PLUGIN_ROOT, True))


def gap_answers(tmp_path: Path, **adoption: Any) -> Any:
    (tmp_path / "LICENSE").write_text("Ours.\n")
    data = adoption_answers(tmp_path, **adoption)
    return data


def _load(tmp_path: Path, data: dict[str, Any]) -> Any:
    (tmp_path / PROJECT).write_text(json.dumps(data))
    prove(tmp_path)
    return load_answers(tmp_path / PROJECT)


def test_gaps_from_baselines_and_recipe(tmp_path: Path):
    data = gap_answers(tmp_path, baselines=["typecheck:ml", "typos"])
    recipe = {
        "adopted": True,
        "extends": "python",
        "commands": {"format_check": "", "lint": "", "lint_file": ""},
    }
    data["recipes"] = {"ml-python": recipe}
    found = gaps(_load(tmp_path, data), DEFAULTS)
    assert [s["id"] for s in found] == [
        "p1-format-ml",
        "p2-lint-ml",
        "p2-coverage-ml",
        "p5-baseline-typecheck-ml",
        "p5-baseline-typos",
    ]
    by_id = {s["id"]: s for s in found}
    assert by_id["p5-baseline-typecheck-ml"]["depends_on"] == ["p1-format-ml"]
    assert by_id["p5-baseline-typecheck-ml"]["principles"] == ["strict-types"]
    assert by_id["p5-baseline-typos"]["principles"] == ["docs-with-code"]
    assert by_id["p2-lint-ml"]["acceptance"] == [
        {"recipe": "ml.commands.lint"},
        {"run": "mise run check:component:ml"},
    ]
    # They're valid steps as they stand.
    (tmp_path / PLAN).write_text(json.dumps({"steps": found}))
    assert [s.id for s in _load(tmp_path, data).steps] == list(by_id)


def test_R29_F9_a_consistency_baseline_gets_a_compliance_step(tmp_path: Path):
    a = _load(tmp_path, gap_answers(tmp_path, baselines=["consistency"]))
    principles = build_principles(DEFAULTS, a, "0.1.0")
    assert principles["baselines"] == [
        {"id": "consistency", "dir": ".", **CONSISTENCY_BASELINE.to_data()}
    ]
    assert CONSISTENCY_BASELINE.pattern == (
        r"^(?P<file>[^:\n]+):\d+: consistency/(?P<rule>[\w-]+):"
    )
    found = {s["id"]: s for s in gaps(a, DEFAULTS)}
    assert found["p5-baseline-consistency"]["acceptance"] == [
        {"no_baseline": "consistency"}
    ]
    assert found["p5-baseline-consistency"]["principles"] == ["docs-with-code"]


def test_R32_a_dead_code_baseline_gets_a_compliance_step(tmp_path: Path):
    a = _load(tmp_path, gap_answers(tmp_path, baselines=["dead-code"]))
    found = {s["id"]: s for s in gaps(a, DEFAULTS)}
    assert found["p5-baseline-dead-code"]["principles"] == ["no-dead-code"]


def test_chain_gap(tmp_path: Path):
    data = gap_answers(tmp_path, git_hooks="chain")
    found = gaps(_load(tmp_path, data), DEFAULTS)
    assert found[0]["id"] == "p0-chain-commit-hook"
    assert found[0]["acceptance"] == [{"commit_hook": True}]


def test_no_gaps_for_a_compliant_project(tmp_path: Path):
    data = gap_answers(tmp_path)
    recipe = {
        "adopted": True,
        "extends": "python",
        "coverage": "uv run pytest --cov",
        "coverage_report": "coverage.xml",
    }
    data["recipes"] = {"ml-python": recipe}
    assert gaps(_load(tmp_path, data), DEFAULTS) == []


def test_gaps_save_adds_only_new_steps(tmp_path: Path):
    old = step("p2-coverage-ml", status="in_progress", title="Our own words")
    found = [step("p2-coverage-ml"), step("p5-baseline-typos", phase="P5")]
    merged = merge_steps([old], found)
    assert merged == [old, found[1]]


def test_gaps_cli_prints_and_saves(tmp_path: Path):
    gap_answers(tmp_path, baselines=["typos"])
    done = run_cli("adopt", "gaps", str(tmp_path), "--save")
    assert done.returncode == 0, done.stderr
    assert "Added 2 steps to adoption.steps." in done.stdout  # coverage, typos
    assert len(json.loads((tmp_path / PLAN).read_text())["steps"]) == 2
    answers = json.loads((tmp_path / PROJECT).read_text())
    assert answers["adoption"]["baselines"] == ["typos"]
    again = run_cli("adopt", "gaps", str(tmp_path), "--save")
    assert "Added 0 steps" in again.stdout


# --- next, start, done, drop ---


def plan_repo(tmp_path: Path, steps: list[dict[str, Any]], **adoption: Any) -> Path:
    root = existing_repo(tmp_path / "repo")
    adoption_answers(root, steps=steps, **adoption)
    return root


def statuses(root: Path) -> dict[str, str]:
    saved = json.loads((root / PLAN).read_text())["steps"]
    return {s["id"]: s["status"] for s in saved}


def ok(sid: str, phase: str = "P2", **fields: Any) -> dict[str, Any]:
    return step(sid, phase=phase, acceptance=[{"run": "true"}], **fields)


def test_next_follows_phase_order_and_dependencies(tmp_path: Path, git_env: None):
    root = plan_repo(
        tmp_path,
        [
            ok("p5-later", "P5"),
            ok("p1-first", "P1", status="done"),
            ok("p2-needs-first", depends_on=["p1-first"]),
        ],
    )
    found, _ = next_step(load_answers(root / PROJECT).steps)
    assert found is not None and found.id == "p2-needs-first"
    done = run_cli("adopt", "next", str(root))
    assert done.stdout.startswith("Next: p2-needs-first (P2)")
    assert (
        "`true` passes" in done.stdout and "Branch: alpha/p2-needs-first" in done.stdout
    )


def test_next_when_all_done_or_empty(tmp_path: Path, git_env: None):
    root = plan_repo(
        tmp_path,
        [
            ok("p1-a", "P1", status="dropped", reason="Not needed."),
            ok("p2-b", status="done"),
        ],
    )
    _, why = next_step(load_answers(root / PROJECT).steps)
    assert why == "Every step of the compliance plan is done or dropped."
    root = plan_repo(tmp_path / "empty", [])
    _, why = next_step(load_answers(root / PROJECT).steps)
    assert "alpha adopt gaps --save" in why


def test_done_needs_every_condition(tmp_path: Path, git_env: None):
    conditions = [
        {"run": "true"},
        {"run": "sh -c 'echo broken; exit 3'"},
        {"run": "no-such-tool --check"},
        {"recipe": "ml.coverage"},
        {"no_baseline": "typos"},
        {"commit_hook": True},
    ]
    root = plan_repo(
        tmp_path, [step(acceptance=conditions)], baselines=["typos"], git_hooks="chain"
    )
    with pytest.raises(AdoptError) as e:
        done(root, "p2-lint-ml")
    report = str(e.value)
    assert "ok   `true` passes" in report
    assert "exit 3" in report and "broken" in report
    assert "no-such-tool" in report and "exit 127" in report
    assert "ml-python's coverage is still empty" in report
    assert "typos is still in adoption.baselines" in report
    assert "doesn't run alpha's commit check" in report
    assert statuses(root) == {"p2-lint-ml": "pending"}


def test_run_condition_times_out(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch
):
    root = plan_repo(tmp_path, [step(acceptance=[{"run": "sleep 30"}])])
    monkeypatch.setattr(adopt, "RUN_TIMEOUT", 0.5)
    with pytest.raises(AdoptError) as e:
        done(root, "p2-lint-ml")
    assert "`sleep 30` took longer than 0.5s, so alpha stopped it." in str(e.value)
    assert statuses(root) == {"p2-lint-ml": "pending"}


def test_R4_a_step_is_done_only_when_its_acceptance_holds(
    tmp_path: Path, git_env: None
):
    root = plan_repo(tmp_path, [ok("p2-a")])
    result = run_cli("adopt", "done", str(root), "p2-a")
    assert result.returncode == 0, result.stderr
    assert "p2-a is done" in result.stdout and "alpha update" in result.stdout
    assert statuses(root) == {"p2-a": "done"}


def test_done_confirm_needs_the_flag(tmp_path: Path, git_env: None):
    root = plan_repo(
        tmp_path, [step(acceptance=[{"confirm": "every error says how to fix it"}])]
    )
    with pytest.raises(AdoptError, match="--confirmed-by-user"):
        done(root, "p2-lint-ml")
    done(root, "p2-lint-ml", confirmed=True)
    assert statuses(root) == {"p2-lint-ml": "done"}


def test_drop_needs_a_reason_and_keeps_it(tmp_path: Path, git_env: None):
    """A dropped step keeps the reason the user agreed to."""
    root = plan_repo(tmp_path, [ok("p2-a")])
    with pytest.raises(AdoptError, match="--reason"):
        drop(root, "p2-a", "  ")
    drop(root, "p2-a", " The repo has no stored data. ")
    saved = json.loads((root / PLAN).read_text())["steps"][0]
    assert saved["status"] == "dropped"
    assert saved["reason"] == "The repo has no stored data."


def test_start_sets_in_progress_and_branch(tmp_path: Path, git_env: None):
    root = plan_repo(tmp_path, [ok("p2-a")])
    result = run_cli("adopt", "start", str(root), "p2-a")
    assert "p2-a is in progress on alpha/p2-a" in result.stdout
    saved = json.loads((root / PLAN).read_text())["steps"][0]
    assert saved["status"] == "in_progress" and saved["branch"] == "alpha/p2-a"


def test_a_step_that_cant_be_saved_says_why(tmp_path: Path, git_env: None):
    root = plan_repo(tmp_path, [ok("p2-a")])
    folder = (root / PROJECT).parent
    folder.chmod(0o555)
    try:
        result = run_cli("adopt", "start", str(root), "p2-a")
    finally:
        folder.chmod(0o755)
    assert result.returncode == 1 and "Traceback" not in result.stderr
    assert "Check the folder's permissions and free space" in result.stderr


def test_R4_answers_write_keeps_step_records_in_adoption_json(
    tmp_path: Path, git_env: None
):
    """A step started by alpha adopt start can be reworded with answers write,
    but only alpha adopt done marks it done, after checking its acceptance."""
    root = plan_repo(tmp_path, [])
    plan = root / PLAN
    started = ok("p2-a", status="in_progress", branch="alpha/p2-a")
    plan.write_text(json.dumps({"survey": {}, "steps": [started]}))
    reworded = {**started, "title": "Lint ml"}
    sent = json.dumps({"adoption": {"steps": [reworded]}})
    saved = run_cli("answers", "write", str(root), "--json", sent)
    assert saved.returncode == 0, saved.stderr
    assert json.loads(plan.read_text())["steps"] == [reworded]
    before = plan.read_bytes()
    sent = json.dumps({"adoption": {"steps": [{**reworded, "status": "done"}]}})
    refused = run_cli("answers", "write", str(root), "--json", sent)
    assert refused.returncode == 3
    assert "adoption.steps[0].status: is 'done'" in refused.stderr
    assert plan.read_bytes() == before


def test_unknown_step_lists_the_ids(tmp_path: Path, git_env: None):
    root = plan_repo(tmp_path, [ok("p2-a")])
    result = run_cli("adopt", "done", str(root), "p9")
    assert result.returncode == 1 and "steps: p2-a" in result.stderr


def _steps_left_in_answers(root: Path) -> None:
    """A 2.x project.json, which kept the compliance plan."""
    path = root / PROJECT
    data = json.loads(path.read_text())
    data["adoption"]["steps"] = []
    path.write_text(json.dumps(data))


def _unreadable_plan(root: Path) -> None:
    (root / PLAN).write_text("{not json")


@pytest.mark.parametrize("command", ["apply", "adopt drop"])
@pytest.mark.parametrize(
    ("spoil", "record", "problem"),
    [
        (_steps_left_in_answers, PROJECT, "adoption.steps: unknown key"),
        (_unreadable_plan, PLAN, "can't be read as the compliance plan"),
    ],
)
def test_an_answers_error_names_the_record_it_is_in(
    tmp_path: Path,
    git_env: None,
    command: str,
    spoil: Any,
    record: str,
    problem: str,
):
    root = plan_repo(tmp_path, [ok("p2-a")])
    spoil(root)
    with pytest.raises((GenerateError, AdoptError)) as err:
        if command == "apply":
            apply.plan(root, PLUGIN_ROOT, SOURCE, TODAY)
        else:
            drop(root, "p2-a", "Not needed.")
    message = str(err.value)
    assert message.startswith(f"Fix {record}: ")
    assert problem in message


# --- docs/alpha/adoption.md ---

SOURCE = Source(PLUGIN_ROOT, True)
TODAY = date(2026, 11, 11)
COMPLIANCE_STEPS = [
    step("p1-format-ml", phase="P1", status="done", title="Format ml in one commit"),
    step("p2-lint-ml", depends_on=["p1-format-ml"], status="in_progress"),
    step(
        "p4-errors",
        phase="P4",
        status="dropped",
        reason="The CLI prints no errors of its own.",
        title="Say how to fix each error",
        acceptance=[{"confirm": "every CLI error says how to fix it"}],
    ),
]


def rendered(root: Path) -> dict[str, str]:
    a = load_answers(root / PROJECT)
    return render_project(a, DEFAULTS, facts(root), default_registry()).texts


def test_adoption_doc_lists_steps_by_phase(tmp_path: Path, git_env: None):
    root = plan_repo(tmp_path, COMPLIANCE_STEPS)
    doc = rendered(root)["docs/alpha/adoption.md"]
    assert doc.startswith("# Compliance plan\n")
    assert "| P1 Normalize | 1 | 1 |" in doc and "| P4 Rework | 1 | 1 |" in doc
    assert doc.index("## P1 Normalize") < doc.index("## P2 Close tool gaps")
    assert "| `p2-lint-ml` | ml | in progress |" in doc
    assert (
        "After `p1-format-ml`." in doc
        and "Dropped: The CLI prints no errors of its own." in doc
    )
    assert "- the recipe sets ml.commands.lint" in doc
    assert "- the user confirms: every CLI error says how to fix it" in doc


def test_F7_a_finished_plan_shows_only_counts(tmp_path: Path, git_env: None):
    settled = [s for s in COMPLIANCE_STEPS if s["status"] != "in_progress"]
    doc = rendered(plan_repo(tmp_path / "settled", settled))["docs/alpha/adoption.md"]
    assert "Every step of this plan is settled." in doc
    assert "| P1 Normalize | 1 | 1 |" in doc and "| P4 Rework | 1 | 1 |" in doc
    assert "### `p4-errors`: Say how to fix each error" in doc
    assert "Dropped: The CLI prints no errors of its own." in doc
    assert "p1-format-ml" not in doc and "## P1 Normalize" not in doc

    left = [*settled, step("p2-lint-ml")]
    doc = rendered(plan_repo(tmp_path / "left", left))["docs/alpha/adoption.md"]
    assert "is settled" not in doc
    assert "### `p1-format-ml`: Format ml in one commit" in doc


def test_no_adoption_doc_without_steps(tmp_path: Path, git_env: None):
    root = plan_repo(tmp_path, [])
    texts = rendered(root)
    assert "docs/alpha/adoption.md" not in texts
    assert "Compliance plan" not in texts["CLAUDE.md"]


def test_claude_md_points_to_the_plan(tmp_path: Path, git_env: None):
    root = plan_repo(tmp_path, COMPLIANCE_STEPS)
    assert "- [Compliance plan](docs/alpha/adoption.md)" in rendered(root)["CLAUDE.md"]


def test_update_refreshes_the_doc(tmp_path: Path, git_env: None):
    root = plan_repo(tmp_path, [ok("p2-a"), ok("p2-b")])
    plan = apply.plan(root, PLUGIN_ROOT, SOURCE, TODAY)
    apply.write(root, plan)
    for c in plan.changes:
        if c.kind == "conflict":
            (root / c.path).write_text((root / PROPOSALS / c.path).read_text())
    commit(root, load_project_principles(root), [])
    done(root, "p2-a")
    update = apply.plan(root, PLUGIN_ROOT, SOURCE, TODAY)
    assert [c.path for c in update.changes] == ["docs/alpha/adoption.md"]
    apply.write(root, update)
    assert "| `p2-a` | ml | done |" in (root / "docs/alpha/adoption.md").read_text()


@pytest.mark.slow
def test_adoption_doc_passes_rumdl(tmp_path: Path, git_env: None):
    root = plan_repo(tmp_path, COMPLIANCE_STEPS)
    texts = rendered(root)
    for rel in (
        "docs/alpha/adoption.md",
        "docs/alpha/principles.toml",
        ".rumdl.toml",
        "_typos.toml",
    ):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(texts[rel])
    registry = default_registry()
    for tool in ("rumdl", "typos", "lychee"):
        pin = registry.tool(tool).pin
        assert pin is not None
        command = f"mise x {pin.mise}@{pin.version} -- {pin.command}"
        if tool != "lychee":
            command += " docs/alpha/adoption.md"
        else:
            command = command.replace(" .", " docs/alpha/adoption.md")
        done_ = subprocess.run(
            command, shell=True, cwd=root, capture_output=True, text=True
        )
        assert done_.returncode == 0, f"{tool}: {done_.stdout}{done_.stderr}"


def _husky(root: Path, line: str) -> None:
    """husky v9's layout: git runs .husky/_/commit-msg, a launcher, which runs
    the user's .husky/commit-msg."""
    for folder, name in (
        ("githooks", "commit-msg"),
        ("hooks", "commit_msg.py"),
        ("hooks", "_common.py"),
    ):
        src = PLUGIN_ROOT / "project-files" / folder / name
        dest = root / ".claude" / "alpha" / folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(src.read_bytes())
        dest.chmod(0o755)
    launcher = root / ".husky" / "_" / "commit-msg"
    launcher.parent.mkdir(parents=True)
    launcher.write_text('#!/bin/sh\nexec sh .husky/commit-msg "$@"\n')
    launcher.chmod(0o755)
    (root / ".husky" / "commit-msg").write_text(f"echo checking the message\n{line}\n")
    git(root, "config", "core.hooksPath", ".husky/_")


@pytest.mark.parametrize("before", ["", "printf 'caf\\351\\n'; "])
def test_commit_hook_runs_through_a_hook_manager(
    tmp_path: Path, git_env: None, before: str
):
    """The manager's own output may not be UTF-8."""
    root = plan_repo(
        tmp_path, [step(acceptance=[{"commit_hook": True}])], git_hooks="chain"
    )
    _husky(root, before + 'sh .claude/alpha/githooks/commit-msg "$1"')
    done(root, "p2-lint-ml")
    assert statuses(root) == {"p2-lint-ml": "done"}


def test_commit_hook_missing_from_the_hook_manager(tmp_path: Path, git_env: None):
    root = plan_repo(
        tmp_path, [step(acceptance=[{"commit_hook": True}])], git_hooks="chain"
    )
    _husky(root, "exit 0")
    with pytest.raises(AdoptError, match="doesn't run alpha's commit check"):
        done(root, "p2-lint-ml")


@pytest.mark.parametrize("hook", ["#!/bin/sh\nsleep 30\n", "#!/no/such/shell\n"])
def test_a_commit_hook_that_hangs_or_cant_start_leaves_the_step_open(
    tmp_path: Path, git_env: None, monkeypatch: pytest.MonkeyPatch, hook: str
):
    monkeypatch.setattr(adopt, "HOOK_TIMEOUT", 0.1)
    root = plan_repo(
        tmp_path, [step(acceptance=[{"commit_hook": True}])], git_hooks="chain"
    )
    _husky(root, "exit 0")
    (root / ".husky/_/commit-msg").write_text(hook)
    with pytest.raises(AdoptError, match="doesn't run alpha's commit check"):
        done(root, "p2-lint-ml")
    assert statuses(root) == {"p2-lint-ml": "pending"}


def test_survey_hook_files_reach_the_principles(tmp_path: Path, git_env: None):
    survey = {"git": {"hook_managers": [".husky/commit-msg"]}}
    root = plan_repo(tmp_path, [], git_hooks="chain", survey=survey)
    principles = tomllib.loads(rendered(root)["docs/alpha/principles.toml"])
    assert principles["git"]["hook_files"] == [".husky/commit-msg"]


def test_a_hung_git_stops_with_a_fix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "git").write_text("#!/bin/sh\nsleep 30\n")
    (bin_dir / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    monkeypatch.setattr(shell, "GIT_TIMEOUT", 0.5)
    with pytest.raises(GitError, match=r"git status took longer than 0\.5s"):
        shell.git(tmp_path, "status")
    assert cli.main(["adopt", "survey", str(tmp_path)]) == 1
    assert "took longer than 0.5s" in capsys.readouterr().err
