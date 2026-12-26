"""The honeycomb Hubbard spike: its lattice, its Jordan-Wigner terms, the groups it hands the bound, and the bound
against the exact error at 8 qubits."""

import itertools
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "spikes"), str(ROOT / "verify")]
import honeycomb_hubbard as spike  # noqa: E402
import v03_candidates as v3  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402


def test_brick_wall_is_a_honeycomb():
    x, y, z = spike.brick_wall(10, 5)
    assert (len(x), len(y), len(z)) == (20, 20, 23)
    for colour in (x, y, z):  # a colour is a set of disjoint bonds
        sites = [s for bond in colour for s in bond]
        assert len(sites) == len(set(sites))
    bonds = x + y + z
    degree = [sum(s in bond for bond in bonds) for s in range(50)]
    assert set(degree) == {2, 3}
    assert len(bonds) - 50 + 1 == 14  # faces of a connected planar graph: the hexagons
    square = {bond for colour in spike.square_grid(10, 5) for bond in colour}
    assert set(bonds) < square and len(square) == 85
    # every face is a hexagon: the vertical bonds between two rows are two columns apart
    for r in range(9):
        cols = sorted(a % 5 for a, _ in z if a // 5 == r)
        assert all(b - a == 2 for a, b in zip(cols, cols[1:]))


def test_square_grid_is_the_earlier_pilots():
    assert spike.square_grid(10, 5) == v3.grid_bonds(10, 5)
    ours = spike.hubbard_groups(spike.square_grid(10, 5), 50, 2.0)
    theirs = v3.fermi_hubbard_grid(10, 5)
    assert len(ours) == len(theirs) == 5
    for a, b in zip(ours, theirs):
        assert {p: c for p, c in a} == {p: c for p, c in b if set(p) != {"I"}}


def test_honeycomb_terms_are_a_subset_of_the_squares():
    honey, square = spike.task("honeycomb", 4.0), spike.task("square", 4.0)
    assert len(honey["terms"]) == 402 and len(square["terms"]) == 490
    assert len({p for p, _ in honey["terms"]}) == 402
    assert {(p, c) for p, c in honey["terms"]} < {(p, c) for p, c in square["terms"]}
    weights = sorted({len(p) - p.count("I") for p, _ in honey["terms"]})
    assert weights == [1, 2, 3, 11]  # Z, ZZ, a horizontal hop, a vertical hop with nine Z between its ends


def _fermion(n, q):
    """The Jordan-Wigner annihilation operator on qubit q of n, qubit 0 the most significant bit."""
    Z, lower = np.diag([1.0, -1.0]), np.array([[0.0, 1.0], [0.0, 0.0]])
    out = np.array([[1.0]])
    for k in range(n):
        out = np.kron(out, Z if k < q else lower if k == q else np.eye(2))
    return out


def test_terms_are_the_hubbard_model_at_eight_qubits():
    rows, cols, u = 2, 2, 4.0
    tk = spike.task("honeycomb", u, rows, cols)
    n = 2 * rows * cols
    c = [_fermion(n, q) for q in range(n)]
    H = np.zeros((1 << n, 1 << n))
    for colour in spike.brick_wall(rows, cols):
        for i, j in colour:
            for spin in (0, 1):
                hop = c[2 * i + spin].T @ c[2 * j + spin]
                H -= hop + hop.T
    for i in range(rows * cols):
        H += u * (c[2 * i].T @ c[2 * i]) @ (c[2 * i + 1].T @ c[2 * i + 1])
    H -= u * rows * cols / 4 * np.eye(1 << n)  # the identity term that the task drops
    assert np.allclose(hamiltonian_matrix(n, tk["terms"]), H)


@pytest.mark.parametrize("lattice", ["honeycomb", "square"])
def test_groups_are_the_colours_and_commute(lattice):
    tk = spike.task(lattice, 4.0)
    built = spike.hubbard_groups(spike.LATTICES[lattice](10, 5), 50, 4.0)
    with spike.patched(tk):
        groups = spike.baselines.split_terms([(p, c) for p, c in tk["terms"]], spike.GROUPING)
    assert len(groups) == len(spike.GROUP_NAMES[lattice])
    for g, b in zip(groups, built):
        assert sorted(g) == sorted((p, c) for p, c in b)
        assert all(spike.baselines._commute(p, q) for (p, _), (q, _) in itertools.combinations(g, 2))


def test_group_order():
    assert spike.group_order(["x", "y", "z", "U"], 1) == ["x", "y", "z", "U"]
    assert spike.group_order(["x", "y", "z", "U"], 3) == ["x", "U", "y", "z"]


def test_a_permutation_reaches_the_orders_that_middle_does_and_others():
    tk = spike.task("honeycomb", 4.0, rows=2, cols=2)
    by_middle = spike.unit_rows(tk, 4, 3)[0].factors  # x, U, y, z
    assert spike.unit_rows(tk, 4, 0, perm=[0, 3, 1, 2])[0].factors == by_middle
    outermost = spike.unit_rows(tk, 4, 0, perm=[3, 0, 1, 2])[0].factors  # U, x, y, z
    assert {(x, z) for x, z, _, _ in outermost[0]} == {(x, z) for x, z, _, _ in by_middle[1]}
    with pytest.raises(ValueError):
        spike.unit_rows(tk, 4, 0, perm=[0, 1, 2])


@pytest.mark.parametrize("order,factors", [(4, 31), ("bm4", 37)])
def test_both_formulas_are_fourth_order_on_four_groups(order, factors):
    tk = spike.task("honeycomb", 4.0, rows=4, cols=3)
    unit, rows, done = spike.unit_rows(tk, order, 1)
    assert len(unit.factors) == factors and done > 0
    assert max(rows[:4]) < 1e-9 * rows[4]  # the rows below the formula's order cancel


def _matrix(n, factor):
    strings = [("".join("IXZY"[(x >> q & 1) + 2 * (z >> q & 1)] for q in range(n)), c) for x, z, c, _ in factor]
    return hamiltonian_matrix(n, strings)


@pytest.mark.parametrize("order", [4, "bm4"])
def test_bound_is_above_the_exact_error_at_eight_qubits(order):
    steps, n = 6, 8
    tk = spike.task("honeycomb", 4.0, rows=2, cols=2)
    _, rows, _ = spike.unit_rows(tk, order, 1)
    step_task = spike.task("honeycomb", 4.0, rows=2, cols=2, t=spike.T / steps)
    unit, _, _ = spike.unit_rows(step_task, order, 1)
    S = np.eye(1 << n, dtype=complex)
    for factor in unit.factors:
        w, V = np.linalg.eigh(_matrix(n, factor))
        S = (V * np.exp(-1j * w)) @ V.conj().T @ S
    w, V = np.linalg.eigh(hamiltonian_matrix(n, tk["terms"]))
    exact = (V * np.exp(-1j * spike.T * w)) @ V.conj().T
    error = np.linalg.norm(np.linalg.matrix_power(S, steps) - exact, 2)
    assert 1e-9 < error <= spike.bound_at(rows, steps)


def test_kitaev_terms_and_groups():
    tk = spike.kitaev_task()
    assert len(tk["terms"]) == 135 + 300 and len({p for p, _ in tk["terms"]}) == 435
    groups = spike.baselines.split_terms([(p, c) for p, c in tk["terms"]], "pauli-type")
    assert [len(g) for g in groups] == [45 + 100] * 3


def test_the_suites_builder_gives_the_piloted_model():
    """The task lists the spike's terms, hop for hop in the same order, and adds only the identity."""
    import verify
    task, _ = verify.load_task("lattice-evolution.hubbard-honeycomb-100q-t0.97-eps1e-3")
    pilot = spike.task("honeycomb", 4.0)
    assert (task["t"], task["epsilon"], task["max_work"], task["lambda1_t"]) == (
        pilot["t"], pilot["epsilon"], pilot["max_work"], pilot["lambda1_t"])
    assert task["terms"][:252] == pilot["terms"][:252]
    ours = {p: c for p, c in task["terms"] if set(p) != {"I"}}
    assert ours == {p: c for p, c in pilot["terms"]} and len(task["terms"]) == len(ours) + 1
