"""State-preparation spike: the two simulators agree, the builders work, and bad circuits are refused."""

import itertools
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


def records(n, ops):
    """[(probability, normalised state)] for every record of measurement outcomes, by a dense simulation."""
    live = [np.eye(1, 1 << n, dtype=complex).reshape([2] * n)]
    for op in ops:
        name, qs = op[0], op[1:]
        out = []
        for v in live:
            v = np.moveaxis(v, qs, range(len(qs))).copy()
            if name == "AND_UNC":  # a, b, t come first
                for sign in (1, -1):
                    w = np.zeros_like(v)
                    w[:, :, 0] = (v[:, :, 0] + sign * v[:, :, 1]) / math.sqrt(2)
                    w[1, 1] *= sign
                    out.append(np.moveaxis(w, range(3), qs))
                continue
            if name == "CNOT":
                v[1] = v[1, ::-1].copy()
            elif name == "CZ":
                v[1, 1] *= -1
            else:
                v = np.tensordot(sp.verify.G1Q[name], v, 1)
            out.append(np.moveaxis(v, range(len(qs)), qs))
        live = out
    return [(np.linalg.norm(v) ** 2, v.reshape(-1) / np.linalg.norm(v)) for v in live]


def record_errors(n_sys, n_anc, ops, psi):
    """(worst error of one record, root mean square over the records), each up to its own phase."""
    want = np.kron(psi, np.eye(1, 1 << n_anc)[0])
    p, d = np.array([(p, math.sqrt(max(0.0, 2 - 2 * abs(np.vdot(want, v)))))
                     for p, v in records(n_sys + n_anc, ops)]).T
    assert p.sum() == pytest.approx(1)
    return d.max(), math.sqrt(p @ d ** 2)


def piled_up(later, tau):
    """A small wrong part, on which every later measurement has a target that is not the AND: |+> instead of |0>.

    Qubit 0 is the system, 1 and 2 stay 0, 3 gets the wrong amplitude tau and flags it on qubit 0.
    """
    ops = m.words([m.ry(3, 2 * tau)], tau / 8) + [("CNOT", 3, 0), ("AND_UNC", 1, 2, 3)]
    for t in range(4, 4 + later):
        controlled_h = [("S", t), ("H", t), ("T", t), ("CNOT", 0, t), ("Tdg", t), ("H", t), ("Sdg", t)]
        ops += [*controlled_h, ("AND_UNC", 1, 2, t)]
    return 3 + later, ops


def test_a_wrong_part_that_piles_up_in_one_record_is_refused():
    # The first version of the check charged 2 tau = 8e-4 and accepted this, for every record.
    zero, tau, later = np.array([1.0, 0.0]), 4e-4, 4
    n_anc, ops = piled_up(later, tau)
    worst, mean = record_errors(1, n_anc, ops, zero)
    assert worst > 1.5e-3 and mean < 5e-4
    r = sp.check(1, n_anc, ops, zero)
    assert not r["passed"] and r["error"] + r["margin"] >= worst
    average = sp.check(1, n_anc, ops, zero, every_branch=False)
    assert average["passed"] and mean <= math.sqrt(2) * (average["error"] + average["margin"])


def test_both_bounds_hold_on_random_circuits_with_measurements():
    rng = np.random.default_rng(4)
    for _ in range(6):
        ops = []
        for _ in range(4):
            a, b = (int(q) for q in rng.permutation(3)[:2])
            tilt = m.words([m.ry(3, float(rng.uniform(2e-4, 1e-3)))], 1e-5)
            ops += [("H", a), ("T", a), ("H", b), ("CNOT", a, b), *tilt, ("AND", a, b, 3), ("AND_UNC", a, b, 3)]
        flat = sp.flatten(ops, True)
        lab, amp, _ = sp.sparse_column(4, flat)
        psi = np.zeros(8, dtype=complex)
        psi[lab >> 1] = amp  # the state the check keeps, with the ancilla clear, is the target here
        worst, mean = record_errors(3, 1, flat, sp._unit(psi))
        every, average = (sp.check(3, 1, flat, sp._unit(psi), 1.0, every_branch=e) for e in (True, False))
        assert worst <= every["error"] + every["margin"]
        assert mean <= math.sqrt(2) * (average["error"] + average["margin"])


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


@pytest.mark.parametrize("n,k,start", [(6, 3, "even"), (7, 2, "even"), (7, 3, "even"), (6, 1, "tilted")])
def test_dicke_circuits_without_rotations_leave_every_ancilla_clean(n, k, start):
    for measured in (False, True):
        total, ops = m.dicke_exact(n, k, start, measured)
        flat = sp.flatten(ops, measured)
        lab, amp, _ = sp.sparse_column(total, flat)
        spare = total - n - 1  # the first ancilla holds the short word; the others are exactly clean
        assert np.linalg.norm(amp[lab & ((1 << spare) - 1) != 0]) < 1e-12
        r = sp.check(n, total - n, flat, sp.dicke(n, k))
        assert r["passed"] and bool(r["measurements"]) == measured
        if not measured and total <= 15:
            assert sp.check(n, total - n, flat, sp.dicke(n, k), method="dense")["error"] == pytest.approx(r["error"], abs=1e-7)


@pytest.mark.parametrize("n,k", [(8, 2), (10, 3)])
def test_dicke_circuits_with_one_or_two_ancillas(n, k):
    for ancillas in (1, 2):
        total, ops = m.dicke_frugal(n, k, ancillas, (1e-3,))
        dense, sparse = (sp.check(n, ancillas, ops, sp.dicke(n, k), method=method) for method in ("dense", "sparse"))
        assert total == n + ancillas and dense["passed"] and sparse["passed"]
        assert abs(dense["error"] - sparse["error"]) <= sparse["margin"]
    with pytest.raises(ValueError, match="land"):
        m.dicke_frugal(8, 4, grid=(1e-3,))


def test_the_figures_of_the_correction_on_14_qubits():
    # T-count, T-depth, ancillas. The circuits of the first version took (1730, 324, 13) and (2618, 1114, 2).
    total, ops = m.dicke_exact(14, 4)
    flat = sp.flatten(ops)
    assert sp.check(14, total - 14, flat, sp.dicke(14, 4))["passed"]
    frugal = m.dicke_frugal(14, 4, grid=(10 ** -2.7,))  # returned only if it passes the check
    for (n, gates), want in (((total, flat), (425, 72, 11)), (frugal, (664, 514, 2))):
        f = sp.figures(n, 14, gates)
        assert (f["t_count"], f["t_depth"], f["ancillas"]) == want


def test_the_word_and_counter_helpers():
    for t, z, word in m.one_qubit_words(5):
        for i in range(len(z)):
            U = sp._matrix(word(i))
            assert sum(g == "T" for g in word(i)) == t
            assert abs(U[0, 0]) ** 2 - abs(U[1, 0]) ** 2 == pytest.approx(z[i])
    for n, parity in itertools.product((4, 5, 6, 7), (0, 1)):
        ops, bits = m.popcount(range(n), iter(range(n, 2 * n)), parity)
        for x in range(1 << n):
            if x.bit_count() % 2 == parity:
                b = [x >> q & 1 for q in range(n)] + [0] * n
                for g in ops:
                    if g[0] == "AND":
                        assert b[g[3]] == 0  # every target is clean when it is used
                    b[g[-1]] ^= 1 if g[0] == "X" else b[g[1]] if g[0] == "CNOT" else b[g[1]] & b[g[2]]
                assert sum(b[q] << i for i, q in enumerate(bits)) == x.bit_count() >> 1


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


@pytest.mark.parametrize("swap,merge", [(0, False), (1, False), (0, True), (1, True)])
def test_loaded_angles_reach_their_resolution(swap, merge):
    psi = sp._unit(np.random.default_rng(1).random(32))
    total, ops = m.loaded_tree(psi, 5, 3, swap, merge)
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
