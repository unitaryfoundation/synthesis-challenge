"""spikes/family_fit.py: its formulas, its draws and its exact errors against the verifier's."""

import math
import pathlib
import sys

import numpy as np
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
        ramps = [x / int(steps) for x in hp.FORMULAS[name][1]] * int(steps)
        assert len(ff.full(half)) == R
        assert [x for x in ff.full(half) if abs(x) > 1e-12] == pytest.approx([x for x in ramps if abs(x) > 1e-12])


def test_draws_are_not_members():
    members = {tuple(map(tuple, verify.load_task(t)[0]["terms"])) for t in hp.MEMBERS.values()}
    for model in ("heisenberg", "hubbard"):
        for n in ff.SIZES:
            for k in [*ff.TRAIN[model][n], *ff.HELD[model][n]]:
                assert tuple(map(tuple, ff.draw(model, n, k)["terms"])) not in members


def _near_o4(R=22, shift=0.01):
    """Two steps of O4 padded to R ramps, moved a little: a valid formula that is not a textbook one."""
    half = ff.starts(R)["O4x2"]
    return [x + shift * (-1) ** i for i, x in enumerate(half)]


@pytest.mark.parametrize("model, n, k", [("heisenberg", 4, 3), ("hubbard", 6, 1.5)])
def test_exact_errors_are_the_verifiers(model, n, k):
    """The error of textbook and of moved ramps, against the circuit the entries would use, with exact rotations."""
    task = ff.draw(model, n, k)
    exact = ff.Exact(task, model)
    U = verify.target_unitary(task)
    for ramps in ([x / 2 for x in hp.FORMULAS["O4"][1]] * 2, ff.full(_near_o4())):
        with pytest.MonkeyPatch.context() as mp:
            mp.setitem(hp.FORMULAS, "_t", (4, ramps, ""))
            circ = ff.paired.circuit(task, ff.b.ExactRz(), order="_t", grouping=ff.paired.GROUPING[f"{model}_chain"],
                                     steps=1)
        gates = [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in circ["gates"]]
        assert exact.of(ramps) == pytest.approx(ff.b._unitary_error(n, gates, U), abs=1e-9)


@pytest.mark.parametrize("model, n, k", [("heisenberg", 4, 3), ("hubbard", 4, 2.5)])
def test_the_gradient_is_the_finite_difference(model, n, k):
    exact, half, h = ff.Exact(ff.draw(model, n, k), model), np.array(_near_o4()), 1e-6
    _, g = exact.of(ff.full(list(half)), gradient=True)
    got = g @ ff.free(2 * (len(half) + 1))
    for i in range(len(half)):
        step = h * np.eye(len(half))[i]
        fd = (exact.of(ff.full(list(half + step))) - exact.of(ff.full(list(half - step)))) / (2 * h)
        assert got[i] == pytest.approx(fd, rel=1e-4, abs=1e-9)


def test_frozen_fits_are_palindromes_that_add_up_to_one():
    for key in ("heisenberg-A", "hubbard-B8", "hubbard-B10"):
        w = ff.frozen(key)
        assert len(w["ramps"]) == w["R"] and w["ramps"] == w["ramps"][::-1]
        assert math.fsum(w["ramps"]) == pytest.approx(1)
