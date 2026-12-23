"""The figures behind the high-precision Clifford+Rz fieldnote, on members small enough for the test budget."""

import math
import pathlib
import sys

import pytest

import verify

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "spikes"))
import high_precision as hp  # noqa: E402

SMALL = [("heisenberg-4q", g) for g in hp.groupings("heisenberg-4q")] + [("hubbard-4q", "even-odd-hopping")]


@pytest.mark.parametrize("formula", hp.FORMULAS)
def test_published_coefficients_have_their_published_order(formula):
    order, ramps, _ = hp.FORMULAS[formula]
    assert math.fsum(ramps) == pytest.approx(1, abs=1e-14) and ramps == pytest.approx(ramps[::-1], abs=1e-14)
    assert hp.Exact(hp.member("hubbard-6q"), "even-odd-hopping").order(formula) == pytest.approx(order, abs=0.15)


@pytest.mark.parametrize("name, grouping", SMALL)
def test_the_sector_error_is_the_verifiers_error(name, grouping):
    task = hp.member(name)
    f = hp.Exact(task, grouping)
    for formula in ("S4", "BM6", "M8"):
        steps = f.steps(formula, 1e-6)
        r = verify.verify_circuit(hp.circuit(task, formula, grouping, steps), task=task)
        assert r["passed"], r["reason"]
        assert r["error"]["achieved_error"] == pytest.approx(f.error(formula, steps), abs=2e-9)
        assert steps == 1 or f.error(formula, steps - 1) > hp.LIMIT * 1e-6


def test_the_best_formula_changes_with_the_precision():
    """At 1e-3 a fourth-order formula has the fewest rotations at 8 qubits, at 1e-6 one of order 6 or 8."""
    for name in ("heisenberg-8q-f1", "hubbard-8q"):
        grouping = hp.groupings(name)[0]
        f = hp.Exact(hp.member(name), grouping)
        best = {}
        for epsilon in (1e-3, 1e-6):
            count = {k: hp.figures(hp.circuit(hp.member(name), k, grouping, f.steps(k, epsilon)))["rotation_count"]
                     for k in ("S4", "O4", "BM4", "BM6", "M8")}
            best[epsilon] = min(count, key=count.get)
            assert count["S4"] > 1.4 * min(count.values())
        assert hp.FORMULAS[best[1e-3]][0] == 4 and hp.FORMULAS[best[1e-6]][0] > 4


def test_counts_are_linear_in_the_steps():
    task = hp.member("heisenberg-4q")
    want = hp.figures(hp.circuit(task, "S2", "even-odd", hp.LONG + 5))
    got = hp.figures_at(task, "S2", "even-odd", hp.LONG + 5)
    assert all(got[k] == want[k] for k in want if not k.startswith("sum"))


def test_the_verifier_agrees_with_40_digits():
    """The error it reports is above the true one, by far less than the 1e-9 of room at 1e-6."""
    for _, got, true, margin in hp.rounding(formulas=("BM6", "M8")):
        assert -1e-13 < got - true < 1e-9 and margin == pytest.approx(1e-10)


def test_a_circuit_just_over_a_small_epsilon_is_refused():
    task = hp.member("heisenberg-4q")
    circ = hp.circuit(task, "S4", "even-odd", hp.Exact(task, "even-odd").steps("S4", 1e-6))
    e = verify.verify_circuit(circ, task=task)["error"]
    for ratio, ok in ((1.002, True), (0.998, False)):
        assert verify.verify_circuit(circ, task={**task, "epsilon": ratio * e["achieved_error"]})["passed"] is ok


def test_the_fast_phase_search_has_no_room_for_the_margin_at_small_epsilon():
    """The rule test_verifier.py pins for every task holds at 1e-3 and fails at 1e-6 whatever the gate cap."""
    margin, room = hp.fast_path_room(1e-3, 400_000)
    assert margin < room
    margin, room = hp.fast_path_room(1e-6, 0)
    assert margin >= room


def test_ancillas_cost_rotations_when_shared_but_save_depth_as_parity_copies():
    plain, shared, copies = (hp.with_ancillas("heisenberg-4q", a, parity)
                             for a, parity in ((0, False), (2, False), (2, True)))
    assert plain["passed"] and shared["passed"] and copies["passed"]
    count, depth = ([r["resources"][k] for r in (plain, shared, copies)] for k in ("rotation_count", "rotation_depth"))
    assert count[1] > 1.9 * count[0] and depth[1] > depth[0]
    assert count[2] == count[0] and depth[2] < 0.6 * depth[0]


def test_angles_are_folded_onto_the_nearest_clifford():
    assert hp.folded(math.pi / 2 + 0.1) == pytest.approx(0.1) and hp.folded(-math.pi / 4) == pytest.approx(math.pi / 4)
    gates = [["RZ", 0, 0.2], ["H", 0], ["RZ", 0, -0.2]]
    halves = [["RZ", 0, 0.1]] * 2 + [["RZ", 0, -0.1]] * 2
    (a, b), (c, d) = hp.angle_sums(gates), hp.angle_sums(halves)
    assert a == pytest.approx(c) and d == pytest.approx(b / 2, rel=0.01)  # splitting a rotation halves the second sum


def test_fitted_angles_beat_the_formula_they_start_from():
    f = hp.Fit("heisenberg-4q", "BM6x2")
    before = f.spectral(f.generators(f.x)[0])
    err = f.run(12)
    r = verify.verify_circuit(f.circuit(), task=hp.member("heisenberg-4q", 1e-3))
    assert err < before / 3
    assert r["passed"] and r["error"]["achieved_error"] == pytest.approx(err, rel=1e-2)
    assert r["resources"]["rotation_count"] == f.rotations
