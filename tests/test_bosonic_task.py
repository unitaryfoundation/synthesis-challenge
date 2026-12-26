"""The bosonic-task spike of issue 308: the phi^4 instance, the QFT, and the split-operator circuit."""

import math
import pathlib
import sys

import numpy as np
import pytest
from scipy.linalg import expm

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import bosonic_task as spike  # noqa: E402
import verify  # noqa: E402
from kit import errors, rotations  # noqa: E402


def unitary(circ, n):
    V, _, _ = verify.simulate_isometry(circ["n_qubits"], n, errors._tuples(circ["gates"]))
    return V


def same_up_to_phase(A, B, tol=1e-10):
    M = B.conj().T @ A
    return np.allclose(np.abs(np.linalg.eigvals(M)), 1, atol=tol) and np.ptp(np.angle(np.linalg.eigvals(M))) < tol


def test_grid_follows_the_printed_equations():
    for nq in (2, 3, 4):
        phi, p, FT = spike.grid(nq)
        N = 1 << nq
        phi_max = 2 ** nq * math.sqrt(2 * math.pi / (2 ** (nq + 1) + 1))  # Eq. 128
        assert phi[0] == pytest.approx(-phi_max) and phi[-1] == pytest.approx(phi_max)
        assert np.allclose(np.diff(phi), 2 * phi_max / (N - 1))  # Eq. 123
        assert p[-1] == pytest.approx(math.pi / (2 * phi_max / (N - 1)))  # Eq. 126
        assert np.allclose(FT @ FT.conj().T, np.eye(N))


@pytest.mark.parametrize("name", ["tiny", "P2", "P1"])
def test_pauli_terms_are_the_hamiltonian(name):
    s = spike.INSTANCES[name]
    n = s["sites"] * s["nq"]
    H = verify.hamiltonian_matrix(n, spike.phi4_terms(s["sites"], s["nq"]))
    assert np.abs(H - spike.dense_hamiltonian(s["sites"], s["nq"])).max() < 1e-11


def test_kinetic_term_has_no_diagonal_strings_and_potential_no_odd_ones():
    terms = spike.phi4_terms(3, 3)
    for p, _ in terms:
        if set(p) <= {"I", "Z"} and set(p) != {"I"}:
            assert p.count("Z") % 2 == 0  # phi -> -phi flips every bit
    _, p, FT = spike.grid(3)
    kin = spike.pauli_decomposition(spike.kinetic_site(3, p, FT), 3)
    assert all(s == "III" or any(ch in "XY" for ch in s) for s in kin)


def test_qft_circuit_with_reversal_is_the_dft():
    nq, N = 3, 8
    d = spike.Diagonals(nq, rotations.ExactRz(), None, merge=False, layer=rotations.plain, ancillas=())
    d.ops(spike.qft_ops(list(range(nq))))
    d.flush()
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in d.gates]
    C = unitary({"n_qubits": nq, "gates": gates}, nq)
    R = np.zeros((N, N))
    for j in range(N):
        R[int(format(j, "03b")[::-1], 2), j] = 1
    k = np.arange(N)
    assert same_up_to_phase(R @ C, np.exp(2j * np.pi * np.outer(k, k) / N) / math.sqrt(N))


def formula_matrix(H, t, steps, ramps):
    V = np.diag(np.diag(H))
    K = H - V
    step = np.eye(len(H), dtype=complex)
    for k, dt in spike.formulas.schedule(2, t / steps, 1, ramps):
        step = expm(-1j * (V if k == 0 else K) * dt) @ step
    return np.linalg.matrix_power(step, steps)


@pytest.mark.parametrize("name", ["tiny", "P2"])
@pytest.mark.parametrize("formula", ["S2", "S4"])
@pytest.mark.parametrize("merge", [False, True])
def test_split_operator_circuit_is_the_formula(name, formula, merge):
    task, _, H = spike.make_task(name)
    n = task["target_qubits"]
    for steps in (1, 2):
        circ = spike.split_operator_circuit(task, name, rotations.ExactRz(), formula=formula, steps=steps, merge=merge)
        assert same_up_to_phase(unitary(circ, n), formula_matrix(H, task["t"], steps, formula))


def test_merging_removes_rotations_and_keeps_the_operator():
    task, _, _ = spike.make_task("P2")
    counts = {}
    for merge in (False, True):
        circ = spike.split_operator_circuit(task, "P2", rotations.ExactRz(), formula="S2", steps=3, merge=merge)
        counts[merge] = sum(g[0] == "RZ" for g in circ["gates"])
    assert counts[True] < counts[False]


def test_task_follows_the_builder_rules():
    task, checks, _ = spike.make_task("P2")
    assert checks["follows_rule"] and checks["floor_ok"] and checks["qubits_ok"]
    assert f"-t{task['t']:g}-" in task["id"]
    assert task["max_ancillas"] == 3 and task["max_dense_ops"] == 2500


def test_tuned_split_operator_circuit_passes_the_verifier():
    task, _, _ = spike.make_task("tiny")
    U = verify.target_unitary(task)
    synth = rotations.GridSynth()
    best = spike.tune(task, U, lambda steps, precision: spike.split_operator_circuit(
        task, "tiny", synth, formula="S2", steps=steps, precision=precision), log=lambda *_: None, max_steps=4)
    circ, res, steps, precision = best
    again = spike.verify_receipt(task, U, circ)
    assert again["passed"] and again["error"]["achieved_error"] <= 0.98 * task["epsilon"]


def test_hamming_weight_layer_keeps_its_ancilla_clean():
    task, _, _ = spike.make_task("tiny")
    U = verify.target_unitary(task)
    circ = spike.split_operator_circuit(task, "tiny", rotations.GridSynth(), formula="S2", steps=2, precision=1e-4,
                                        merge=True, layer=rotations.hamming_weight, ancillas=1)
    res = spike.verify_receipt(task, U, circ)
    assert res["error"]["ancilla_leakage"] < 1e-3
