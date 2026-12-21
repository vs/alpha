"""The complexity measures in a generated Python project, on its real
toolchain (spec, R19 (edit-checks)): uv and mise, with network access."""

import subprocess
import tomllib
from pathlib import Path

import pytest
from helpers import complex_function, install, place_answers

from alpha.generate import bootstrap


@pytest.mark.slow
def test_R19_a_generated_project_blocks_complex_code(tmp_path: Path) -> None:
    place_answers(tmp_path, "python-ml-single")
    install(tmp_path)
    principles = tomllib.loads((tmp_path / "docs/alpha/principles.toml").read_text())
    bootstrap(tmp_path, principles)
    (tmp_path / "pipeline.py").write_text(complex_function("tangled"))
    [component] = principles["components"]
    done = subprocess.run(
        ["mise", "run", f"check:component:{component['name']}"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    output = done.stdout + done.stderr
    assert done.returncode != 0, output
    assert "C901 `tangled` is too complex (12 > 10)" in output, output
