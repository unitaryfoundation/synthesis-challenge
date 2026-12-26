"""The 2D Heisenberg spike: its instance, its groups and their orders, and the bound against the exact error."""

import itertools
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "spikes")]
import heisenberg_2d as spike  # noqa: E402


def test_the_instance_is_the_pinned_one():
    tk = spike.task()
    assert tk["id"] == "lattice-evolution.heisenberg-6x6-36q-t0.4-eps1e-3"
    couplings, fields = tk["terms"][:180], tk["terms"][180:]
    assert len(tk["terms"]) == len({p for p, _ in tk["terms"]}) == 216
    assert all(c == 1.0 for _, c in couplings)
    bonds = {}
    for p, _ in couplings:
        a, b = (q for q, ch in enumerate(p) if ch != "I")
        assert b - a == 6 or (b - a == 1 and a % 6 != 5)
        bonds.setdefault((a, b), []).append(p[a] + p[b])
    assert len(bonds) == 60 and all(letters == ["XX", "YY", "ZZ"] for letters in bonds.values())
    assert [p.index("Z") for p, _ in fields] == list(range(36))
    assert [c for _, c in fields][:3] == [0.373022, -0.90782, 0.635211]  # the committed draw, seed [2018, 36, 1]
    assert max(abs(c) for _, c in fields) <= 1


def test_the_suites_task_is_the_piloted_one():
    import verify
    task, _ = verify.load_task("lattice-evolution.heisenberg-6x6-36q-t0.4-eps1e-3")
    pilot = spike.task()
    for key in ("model", "system_qubits", "t", "epsilon", "max_terms", "max_work"):
        assert task[key] == pilot[key], key
    assert [list(x) for x in task["terms"]] == [list(x) for x in pilot["terms"]]


def test_terms_are_the_heisenberg_model_on_a_small_lattice():
    n, paulis = 4, {"X": np.array([[0, 1], [1, 0]]), "Y": np.array([[0, -1j], [1j, 0]]), "Z": np.diag([1, -1])}

    def on(q, g):
        out = np.eye(1)
        for k in range(n):
            out = np.kron(out, paulis[g] if k == q else np.eye(2))
        return out
    tk = spike.task(2, 2)
    fields = [c for _, c in tk["terms"][-n:]]
    H = sum(on(a, g) @ on(b, g) for a, b in ((0, 1), (2, 3), (0, 2), (1, 3)) for g in "XYZ")
    H = H + sum(h * on(q, "Z") for q, h in enumerate(fields))
    assert np.allclose(spike.hamiltonian_matrix(n, tk["terms"]), H)


@pytest.mark.parametrize("grouping,sizes", [("letters", [60, 60, 96]), ("colours", [54, 36, 54, 36, 36])])
def test_groups_commute_and_hold_every_term(grouping, sizes):
    tk = spike.task()
    groups = spike.groups_of(tk, grouping)
    assert [len(g) for g in groups] == sizes
    assert sorted(t for g in groups for t in g) == sorted((p, c) for p, c in tk["terms"])
    for g in groups:
        assert all(spike.baselines._commute(p, q) for (p, _), (q, _) in itertools.combinations(g, 2))


def test_orders_cover_every_order_up_to_the_symmetry():
    assert spike.all_orders("letters") == [(0, 1, 2), (0, 2, 1), (2, 0, 1)]
    colours = spike.all_orders("colours")
    assert len(colours) == 60
    assert len({p for q in colours for p in (q, tuple(spike.MIRROR["colours"][k] for k in q))}) == 120
    assert spike.default_orders("letters") == [(1, 0, 2), (0, 1, 2), (0, 2, 1)]
    with pytest.raises(ValueError):
        spike.orders("letters", ["01"])


def test_mirrored_orders_take_the_same_work():
    tk = spike.task(3, 3)
    for grouping, perm in (("letters", (0, 2, 1)), ("colours", (0, 4, 1, 3, 2))):
        mirrored = tuple(spike.MIRROR[grouping][k] for k in perm)
        assert spike.unit_rows(tk, grouping, 4, perm)[2] == spike.unit_rows(tk, grouping, 4, mirrored)[2]


def test_two_steps_written_as_one_are_a_longer_formula_with_the_same_product():
    tk = spike.task(2, 2)
    assert [len(spike.unit_rows(tk, "letters", o, (0, 1, 2))[0].factors) for o in (4, "bm4", "4x2", "bm4x2")] == \
        [21, 25, 41, 49]
    one, two = (spike.exact_error(tk, "letters", o, (0, 1, 2), s) for o, s in ((4, 2), ("4x2", 1)))
    assert one > 1e-6 and abs(one - two) < 1e-12


@pytest.mark.parametrize("size", [(2, 4), (3, 3)])
@pytest.mark.parametrize("grouping,perm", [("letters", (0, 1, 2)), ("letters", (2, 0, 1)), ("colours", (0, 1, 2, 3, 4))])
@pytest.mark.parametrize("order", [4, "bm4"])
def test_bound_is_above_the_exact_error(size, grouping, perm, order):
    tk = spike.task(*size)
    _, rows, _ = spike.unit_rows(tk, grouping, order, perm)
    assert max(rows[:4]) < 1e-9 * rows[4]  # a fourth-order formula: the rows below its order cancel
    for steps in (2, 6):
        assert 1e-9 < spike.exact_error(tk, grouping, order, perm, steps) <= spike.bound_at(rows, steps)
