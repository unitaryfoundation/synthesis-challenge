"""spikes/family_fit.py: its formulas, its draws and its exact errors against the verifier's."""

import math
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import family_fit as ff  # noqa: E402
import high_precision as hp  # noqa: E402
import verify  # noqa: E402


def test_the_free_half_gives_a_palindrome_that_adds_up_to_one():
    r = ff.full([0.1, -0.3, 0.25])
    assert len(r) == 8 and r == r[::-1] and math.fsum(r) == pytest.approx(1)


@pytest.mark.parametrize("R", [16, 24, 30])
def test_every_start_is_a_whole_number_of_steps_padded_with_nothing(R):
    for label, half in ff.starts(R).items():
        name, steps = label.split("x")
        ramps = list(hp.FORMULAS[name][1]) * int(steps)
        assert len(ff.full(half)) == R
        assert [x for x in ff.full(half) if x != 0.0] == pytest.approx([x for x in ramps if x != 0.0])


def test_draws_are_not_members():
    members = {tuple(map(tuple, verify.load_task(t)[0]["terms"])) for t in hp.MEMBERS.values()}
    for model in ("heisenberg", "hubbard"):
        for n in ff.SIZES:
            for k in [*ff.TRAIN[model][n], *ff.HELD[model][n]]:
                assert tuple(map(tuple, ff.draw(model, n, k)["terms"])) not in members


@pytest.mark.parametrize("model, n, k", [("heisenberg", 4, 3), ("hubbard", 6, 1.5)])
def test_exact_errors_are_the_verifiers(model, n, k):
    """The error of padded and of arbitrary palindromic ramps, against the circuit the entries would use."""
    task = ff.draw(model, n, k)
    exact = ff.Exact(task, model)
    U = verify.target_unitary(task)
    for ramps in (list(hp.FORMULAS["O4"][1]) * 2, ff.full([0.11, 0.2, -0.13, 0.31, 0.05])):
        with pytest.MonkeyPatch.context() as mp:
            mp.setitem(hp.FORMULAS, "_t", (4, ramps, ""))
            circ = ff.paired.circuit(task, ff.b.ExactRz(), order="_t", grouping=ff.paired.GROUPING[f"{model}_chain"],
                                     steps=1)
        gates = [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in circ["gates"]]
        assert exact.of(ramps) == pytest.approx(ff.b._unitary_error(n, gates, U), abs=1e-9)
