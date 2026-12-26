"""spikes/sector_pilot.py: the sector check is the verifier's norm on fewer columns, and H' equals H on the sector."""

import math
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import sector_pilot as sp  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402

RNG = np.random.default_rng(303)
GATES_1Q = ["H", "S", "Sdg", "T", "Tdg", "X", "Y", "Z"]


def random_gates(n, count):
    out = []
    for _ in range(count):
        r = RNG.random()
        if r < 0.5:
            out.append([GATES_1Q[RNG.integers(len(GATES_1Q))], int(RNG.integers(n))])
        elif r < 0.6:
            out.append(["RZ", int(RNG.integers(n)), float(RNG.normal())])
        else:
            a, c = (int(x) for x in RNG.choice(n, 2, replace=False))
            out.append(["CNOT" if r < 0.8 else "CZ", a, c])
    return out


@pytest.mark.parametrize("n_qubits,n_tgt", [(4, 4), (5, 3)])
def test_simulate_columns_is_the_verifiers_simulation_cut_to_columns(n_qubits, n_tgt):
    gates = sp.errors._tuples(random_gates(n_qubits, 120))
    V, _, _ = verify.simulate_isometry(n_qubits, n_tgt, gates)
    cols = np.array([0, 3, 5, (1 << n_tgt) - 1])
    assert np.allclose(sp.simulate_columns(n_qubits, n_tgt, gates, cols), V[:, cols], atol=1e-13)


def test_restricted_error_on_every_column_is_the_verifiers_error():
    n = 4
    gates = sp.errors._tuples(random_gates(n, 80))
    V, idx, _ = verify.simulate_isometry(n, n, gates)
    # a target close to V, so that the error is small, as for a real entry
    from scipy.linalg import expm
    A = RNG.normal(size=(16, 16)) + 1j * RNG.normal(size=(16, 16))
    U = V @ expm(1e-3j * (A + A.conj().T)) * np.exp(0.7j)
    full = verify.phase_invariant_isometry_error(V, idx, U)["achieved_error"]
    mine = sp.restricted_error(V, sp.target_columns(U, n, n, np.arange(16)))["error"]
    assert abs(full - mine) < 1e-10
    some = sp.restricted_error(V[:, :5], sp.target_columns(U, n, n, np.arange(5)))["error"]
    assert some <= full + 1e-12


def test_sectors_count_as_the_suite_does():
    t1, t2 = sp.load("T1"), sp.load("T2")
    assert len(sp.system_states(t1)) == 36 and len(sp.columns(t1)) == 72
    assert len(sp.system_states(t2)) == 400
    for task in (t1, t2):
        H = hamiltonian_matrix(task["system_qubits"], task["terms"])
        states = sp.system_states(task)
        ground = np.linalg.eigvalsh(H[np.ix_(states, states)])[0]
        assert ground == pytest.approx(task["ground_state_energy"], abs=1e-8)
        # H conserves the sector: nothing leaves it
        others = np.setdiff1d(np.arange(H.shape[0]), states)
        assert np.abs(H[np.ix_(others, states)]).max() < 1e-12


def test_the_reduced_hamiltonian_equals_h_on_the_sector_and_drops_hubbards_number_terms():
    t1 = sp.load("T1")
    terms, c = sp.reduced_terms(t1)
    singles = [p for p, _ in terms if sum(ch != "I" for ch in p) == 1]
    assert singles == [] and abs(c) < 1e-12
    for task in (t1, sp.load("T2")):
        assert sp.check_reduction(task) < 1e-10


def test_sector_error_of_a_controlled_circuit_counts_the_relative_phase():
    """A circuit wrong only by a phase on the control's |1> branch fails on the sector as on the full space."""
    task = sp.load("T1")
    n = task["target_qubits"]
    # an Rz on the control against the identity: only a phase between the two control values
    W = sp.target_columns(np.eye(1 << n), n, n, sp.columns(task))
    V = sp.simulate_columns(n, n, sp.errors._tuples([["RZ", 0, 0.01]]), sp.columns(task))
    assert sp.restricted_error(V, W)["error"] == pytest.approx(2 * math.sin(0.01 / 4), rel=1e-6)


def test_scaled_caps_change_only_the_dense_op_cap():
    t2 = sp.load("T2")
    scaled = sp.scaled_caps(t2, 2.56)
    assert scaled["max_dense_ops"] == [int(c * 2.56) for c in t2["max_dense_ops"]]
    assert {k: v for k, v in scaled.items() if k != "max_dense_ops"} == {k: v for k, v in t2.items()
                                                                          if k != "max_dense_ops"}
    assert sp.scaled_caps(t2, 1) is t2


def test_the_tuned_rows_rebuild_with_their_errors():
    """The figures of a tuned row are those of the circuit its recipe builds (one cheap row: S2 with few steps)."""
    task = sp.load("T1")
    build = sp.builder(task, "S2-greedy-sector")
    c = build(sp.EXACT, 2, None)
    e_s, e_f = sp.sector_error(task, c), sp.errors.error(task, c)
    assert e_s < e_f  # H' is wrong off the sector
    assert sp.independent_sector_error(task, c) == pytest.approx(e_s, abs=1e-9)
