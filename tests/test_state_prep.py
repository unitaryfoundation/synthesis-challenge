"""State-preparation spike: the two simulators agree, every builder is exact, and bad circuits are refused."""

import math
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import state_prep as sp  # noqa: E402
import state_prep_methods as m  # noqa: E402

BELL = np.array([1, 0, 0, 1]) / math.sqrt(2)
BELL_OPS = [("H", 0), ("CNOT", 0, 1)]


def both(n_sys, n_anc, ops, psi, **kw):
    a, b = (sp.check(n_sys, n_anc, ops, psi, method=method, **kw) for method in ("dense", "sparse"))
    assert a["passed"] == b["passed"]
    if "error" in a:
        assert a["error"] == pytest.approx(b["error"], abs=1e-12)
        assert a["leakage"] == pytest.approx(b["leakage"], abs=1e-12)
    return b


def test_the_two_simulators_agree_on_random_circuits():
    rng, n = np.random.default_rng(5), 6
    names = sorted(sp.verify.ALLOWED_1Q)
    ops = []
    for _ in range(400):
        a, b = (int(q) for q in rng.choice(n, 2, replace=False))
        ops += [(names[rng.integers(len(names))], a), (("CNOT", "CZ")[rng.integers(2)], a, b)]
    lab, amp, _ = sp.sparse_column(n, ops)
    full = np.zeros(1 << n, dtype=complex)
    full[lab] = amp
    assert np.allclose(full, sp.dense_column(n, ops), atol=1e-12)


def test_the_distance_ignores_only_a_global_phase():
    r = both(2, 0, BELL_OPS, BELL)
    assert r["passed"] and r["error"] < 1e-15
    # X Z X Z = -1 is a global phase, S on one qubit is not.
    assert both(2, 0, [*BELL_OPS, ("X", 0), ("Z", 0), ("X", 0), ("Z", 0)], BELL)["passed"]
    r = both(2, 0, [*BELL_OPS, ("S", 0)], BELL)
    assert not r["passed"] and r["error"] == pytest.approx(math.sqrt(2 - math.sqrt(2)))


def test_the_distance_is_the_one_in_the_contract():
    rng = np.random.default_rng(2)
    psi = sp._unit(rng.random(8))
    ops = [("H", 0), ("T", 0), ("H", 0), ("CNOT", 0, 3), ("H", 1), ("T", 1), ("CNOT", 1, 2)]
    v = sp.dense_column(4, ops)
    want = np.kron(psi, [1, 0])
    best = min(np.linalg.norm(v - np.exp(1j * p) * want) for p in np.linspace(0, 2 * math.pi, 20001))
    assert both(3, 1, ops, psi)["error"] == pytest.approx(best, abs=1e-6)


@pytest.mark.parametrize("ops", [
    [*BELL_OPS, ("CNOT", 0, 2)],   # garbage entangled with the state, as alias sampling leaves it
    [*BELL_OPS, ("X", 2)],         # a dirty ancilla in a product state
    [*BELL_OPS, ("H", 2)],
    [("H", 0)],                    # another state
    [],
])
def test_wrong_states_and_dirty_ancillas_are_refused(ops):
    assert not both(2, 1, ops, BELL)["passed"]


def test_rules_and_caps_are_refused_with_a_reason():
    def reason(ops, n_anc=1, **kw):
        r = sp.check(2, n_anc, ops, BELL, **kw)
        assert not r["passed"]
        return r["reason"]
    assert "not allowed" in reason([("RZ", 0, 0.3)])
    assert "bad qubits" in reason([("CNOT", 0, 0)])
    assert "bad qubits" in reason([("H", 3)])
    assert "cap of 1" in reason(BELL_OPS, max_gates=1)
    assert "live amplitudes" in reason([("H", q) for q in range(3)], max_live=4)
    assert "units of work" in reason(BELL_OPS * 3, max_work=5)
    assert "63-qubit limit" in reason(BELL_OPS, n_anc=62)
    assert "is not 0 AND 1" in reason([*BELL_OPS, ("H", 2), ("AND_UNC", 0, 1, 2)])
    assert "unitary" in reason([("AND_UNC", 0, 1, 2)], method="dense")


def test_a_measured_and_is_accepted_only_when_it_erases_the_and():
    ops = [("H", 0), ("H", 1), ("AND", 0, 1, 2), ("AND_UNC", 0, 1, 2)]
    plus = np.full(4, 0.5)
    for measured in (False, True):
        flat = sp.flatten(ops, measured)
        assert sp.check(2, 1, flat, plus)["passed"]
        assert sp.figures(3, 2, flat)["t_count"] == (4 if measured else 8)
    broken = sp.flatten([*ops[:3], ("X", 0), ops[3]], True)
    assert "AND" in sp.check(2, 1, broken, plus)["reason"]


def test_many_idle_ancillas_cost_nothing():
    # 40 ancillas hold copies of the state and are cleared again: far past any dense check.
    copies = [("CNOT", q % 2, 2 + q) for q in range(40)]
    r = sp.check(2, 40, [*BELL_OPS, *copies, *copies], BELL)
    assert r["passed"] and r["peak_live"] == 2


def test_the_check_depends_only_on_the_order_of_gates_that_share_a_qubit():
    # The board's file format merges 1-qubit runs and moves them next to the following two-qubit gate.
    total, ops = m.dicke_split(5, 2, True)
    flat = sp.flatten(m.words(ops, 1e-3))
    text = sp.verify.dumps_circuit("x", total, [list(g) for g in flat])
    merged = [tuple(g) for g in sp.verify.parse_circuit_text(text.encode())["gates"]]
    assert merged != flat
    a, b = (sp.sparse_column(total, c) for c in (flat, merged))
    assert a[2] == b[2] and (a[0] == b[0]).all() and (a[1] == b[1]).all()


def test_a_cleared_ancilla_stays_clear_until_it_is_used_again():
    # H on the ancilla ends one use and starts the next: fused into one run, they would cancel.
    use = [("H", 1), ("CZ", 0, 1), ("H", 1)]
    _, _, stats = sp.sparse_column(2, [("H", 0), *use, *use, *use, *use])
    assert stats["peak_live"] == 4
    ops = [("H", 0), ("H", 1), *[g for _ in range(4) for g in (("AND", 0, 1, 2), ("AND_UNC", 0, 1, 2))]]
    assert sp.sparse_column(3, sp.flatten(ops))[2]["peak_live"] == 8


def test_what_is_dropped_bounds_the_change():
    total, ops = m.dicke_amplified(4, 1)
    flat = sp.flatten(m.words(ops, 1e-4))
    full = sp.dense_column(total, flat)
    for prune in (1e-7, 1e-4):
        lab, amp, stats = sp.sparse_column(total, flat, prune=prune)
        v = np.zeros_like(full)
        v[lab] = amp
        assert np.linalg.norm(v - full) <= stats["dropped"] + 1e-12
    assert stats["dropped"] > 0


@pytest.mark.parametrize("n,k", [(2, 1), (3, 2), (5, 2), (6, 3), (7, 3), (8, 2)])
def test_dicke_circuits_are_exact(n, k):
    psi = sp.dicke(n, k)
    for total, ops in (m.dicke_chain(n, k), m.dicke_chain(n, k, True), m.dicke_split(n, k),
                       m.dicke_split(n, k, True), m.dicke_split(n, k, True, True)):
        assert m.exact_error(total, sp.flatten(ops), psi) < 1e-12


@pytest.mark.parametrize("n,k,merge", [(4, 2, True), (5, 2, True), (6, 1, False)])
def test_amplified_dicke_circuits_are_exact(n, k, merge):
    total, ops = m.dicke_amplified(n, k, merge)
    assert m.exact_error(total, sp.flatten(ops), sp.dicke(n, k)) < 1e-11


def test_tree_and_matrix_product_circuits():
    psi = sp.gaussian(8)
    assert m.exact_error(8, m.tree(psi, 1e-9), psi) < 1e-8
    kept = m.tree(psi, 1e-3)
    assert m.exact_error(8, kept, psi) <= 1e-3 and m.rotations(kept) < 80
    one, three = (m.exact_error(8, m.matrix_product(psi, layers), psi) for layers in (1, 3))
    assert three < one < 0.05
    # Bond dimension 2 is exact for a product of two-qubit states, so one layer is too.
    ghz = np.zeros(32)
    ghz[[0, 31]] = [0.6, 0.8]
    assert m.exact_error(5, m.matrix_product(ghz, 1), ghz) < 1e-9


@pytest.mark.parametrize("swap", [0, 1])
def test_loaded_angles_reach_their_resolution(swap):
    psi = sp._unit(np.random.default_rng(1).random(32))
    total, ops = m.loaded_tree(psi, 5, 3, swap)
    # Each angle is off by at most pi / 2^6, and turns the state by at most half of that.
    assert m.exact_error(total, sp.flatten(ops), psi) < 2 * math.pi / 2 ** 7


def test_a_fit_starts_from_the_tree_and_stays_within_its_budget():
    psi = sp.gaussian(7)
    ops, err = m.fitted_gaussian(psi, 2e-3, seconds=5)
    assert err <= 2e-3 and m.exact_error(7, ops, psi) == pytest.approx(err, abs=1e-6)


def test_the_gradient_matches_finite_differences():
    n, rng = 4, np.random.default_rng(3)
    gens, psi = m.pool(n, 2)[::9], sp.gaussian(4)
    t, start = rng.normal(size=len(gens)), np.eye(1, 16)[0]
    f, g = m.overlap_and_gradient(t, gens, start, psi)
    for i in range(len(t)):
        step = np.eye(1, len(t), i)[0] * 1e-6
        up, down = (m.overlap_and_gradient(t + s * step, gens, start, psi)[0] for s in (1, -1))
        assert g[i] == pytest.approx((up - down) / 2e-6, abs=1e-6)


def test_clifford_t_circuits_pass_end_to_end_and_a_dropped_gate_fails():
    n, k = 5, 2
    psi, (total, ops) = sp.dicke(n, k), m.dicke_split(n, k)
    figures, receipt, flat = m.tune(total, n, ops, psi)
    assert receipt["passed"] and figures["t_count"] > 0
    i = next(i for i, g in enumerate(flat) if g[0] == "T")
    assert not sp.check(n, total - n, flat[:i] + flat[i + 1:], psi)["passed"]
