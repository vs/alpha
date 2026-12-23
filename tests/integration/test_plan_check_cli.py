"""alpha plan check on a plan in a real repository (spec,
R42 (plan-check))."""

from pathlib import Path

from helpers import existing_repo, place_commit_hook, run_cli

PLAN = """# App: plan

## Task 1 (text-parser): Parser

`feat(app): Parse the input`

- Files: create `src/parser.py`; change `{changed}`.
- Interfaces: produces `parse`.
"""


def test_R42_plan_check_reads_paths_from_the_repository_root(
    tmp_path: Path, git_env: None
):
    repo = existing_repo(tmp_path / "repo", {"src/app.py": "x = 1\n"})
    place_commit_hook(repo)
    folder = repo / "docs/alpha/features/2026-12-09-parser"
    folder.mkdir(parents=True)
    (folder / "plan.md").write_text(PLAN.format(changed="src/app.py"))
    ok = run_cli("plan", "check", str(folder))
    assert ok.returncode == 0, ok.stderr
    assert ok.stdout.startswith("ok:")
    (folder / "plan.md").write_text(PLAN.format(changed="format.json"))
    bad = run_cli("plan", "check", str(folder / "plan.md"))
    assert bad.returncode == 1
    assert bad.stderr.splitlines() == [
        "Task 1 changes `format.json`, which doesn't exist and no earlier task "
        "creates; fix the path, or list it under create."
    ]
    missing = run_cli("plan", "check", str(tmp_path / "nowhere"))
    assert missing.returncode == 1 and "Give a full-track folder" in missing.stderr


def test_R42_plan_check_runs_the_commit_hook_of_the_plans_repository(
    tmp_path: Path, git_env: None
):
    only_feat = '[git]\ntypes = ["feat"]\n'
    repo = existing_repo(
        tmp_path / "repo",
        {"src/app.py": "x = 1\n", "docs/alpha/principles.toml": only_feat},
    )
    place_commit_hook(repo)
    plan = repo / "plan.md"
    plan.write_text(
        PLAN.format(changed="src/app.py").replace("`feat(app):", "`fix(app):")
    )
    bad = run_cli("plan", "check", str(plan))
    assert bad.returncode == 1
    assert bad.stderr.splitlines() == [
        'Task 1: commit subject "fix(app): Parse the input" fails the commit-msg '
        'hook: commit-msg: unknown type "fix"; use one of: feat. Example: '
        '"feat(api): Add token refresh"'
    ]
