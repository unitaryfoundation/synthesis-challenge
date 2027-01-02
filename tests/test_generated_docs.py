"""The generated research documents against their generators (issue 654), run by the `generated docs` job.

They follow the board, which every merged entry moves, so they are not part of the ordinary test run: each test runs
only when the environment variable GENERATED_DOCS names it (pr-checks.yml sets it for a pull request that changes
that document, its generator or what the generator stores). refresh-generated-docs.yml brings them up to date each
week. On a failure, the message names the command to run.

    GENERATED_DOCS="open-problems step-sensitivity bound-tightness" uv run --frozen pytest tests/test_generated_docs.py
"""

import os
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
sys.path.insert(0, str(ROOT / "calibration"))

WANTED = set(os.environ.get("GENERATED_DOCS", "").split())


def _wanted(name):
    return pytest.mark.skipif(name not in WANTED, reason=f"GENERATED_DOCS does not name {name}")


@_wanted("open-problems")
def test_open_problems_is_fresh(capsys):
    import refresh_open_problems
    code = refresh_open_problems.main(["--check"])
    assert code == 0, capsys.readouterr().err


@_wanted("step-sensitivity")
def test_step_sensitivity_is_fresh():
    import step_sensitivity
    code, message = step_sensitivity.check()
    assert code == 0, message


@_wanted("bound-tightness")
def test_bound_tightness_is_fresh():
    import bound_tightness
    code, message = bound_tightness.check()
    assert code == 0, message
