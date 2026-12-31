"""Every recipe under recipes/ still rebuilds its entry byte for byte."""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "recipes"))
import rebuild  # noqa: E402


def test_there_are_recipes_and_each_names_an_entry():
    assert rebuild.recipe_ids()
    for sid in rebuild.recipe_ids():
        assert (ROOT / "submissions" / sid / "circuit.txt").is_file(), sid


@pytest.mark.recipe
@pytest.mark.parametrize("sid", rebuild.recipe_ids())
def test_the_recipe_rebuilds_the_entry(sid):
    assert rebuild.matches(sid)
