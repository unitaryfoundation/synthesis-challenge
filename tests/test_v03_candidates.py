"""The v0.3 candidate pilot: its Hamiltonians and circuits."""

import itertools
import math
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import v03_candidates as pilot  # noqa: E402
import baselines  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402

SMALL = ("heisenberg-2x3", "tv-2x3", "schwinger-6q", "syk-sparse-6q", "syk-binary-6q")


def flat(groups):
    return [term for g in groups for term in g]


@pytest.mark.parametrize("name", SMALL + ("tv-3x3", "schwinger-10q", "hubbard-2x3-tapered", "syk-8q"))
def test_every_group_commutes_and_the_sum_is_hermitian(name):
    for group in pilot.MODELS[name]():
        assert all(baselines._commute(a, b) for (a, _), (b, _) in itertools.combinations(group, 2))
        assert all(isinstance(c, float) for _, c in group)


def test_dense_syk_keeps_every_quartet_and_the_sparse_one_four_per_majorana():
    assert len(flat(pilot.MODELS["syk-8q"]())) == math.comb(16, 4)
    assert len(flat(pilot.MODELS["syk-sparse-6q"]())) == 4 * 12
    assert len({abs(c) for _, c in flat(pilot.MODELS["syk-binary-6q"]())}) == 1


def test_majoranas_anticommute():
    ops = [hamiltonian_matrix(3, [(pilot.majorana(3, j), 1.0)]) for j in range(6)]
    for (i, a), (j, b) in itertools.combinations_with_replacement(enumerate(ops), 2):
        assert np.allclose(a @ b + b @ a, 2 * (i == j) * np.eye(8))


def test_schwinger_is_the_gauss_law_hamiltonian():
    n = 6
    H = hamiltonian_matrix(n, flat(pilot.schwinger(n, x=0.7, mu=0.3)))
    for b in range(1 << n):
        z = [1 - 2 * ((b >> (n - 1 - q)) & 1) for q in range(n)]
        fields = [sum(z[k] + (-1) ** k for k in range(m + 1)) / 2 for m in range(n - 1)]
        mass = 0.3 / 2 * sum((-1) ** m * z[m] for m in range(n))
        assert H[b, b].real == pytest.approx(mass + sum(e ** 2 for e in fields))
    assert H[0b010101, 0b100101] == pytest.approx(0.7)
    assert np.allclose(H, H.conj().T)


@pytest.mark.parametrize("sites", [(2, 2), (1, 3)])
def test_tapering_keeps_the_spectrum_of_the_sector(sites):
    rows, cols = sites
    n = 2 * rows * cols
    full = hamiltonian_matrix(n, flat(pilot.fermi_hubbard_grid(rows, cols)))
    up, down = (rows * cols + 1) // 2, rows * cols // 2
    keep = [b for b in range(1 << n)
            if bin(b & int("10" * (n // 2), 2)).count("1") % 2 == up % 2
            and bin(b & int("01" * (n // 2), 2)).count("1") % 2 == down % 2]
    tapered = hamiltonian_matrix(n - 2, flat(pilot.tapered_hubbard(rows, cols)))
    assert np.allclose(np.linalg.eigvalsh(tapered), np.linalg.eigvalsh(full[np.ix_(keep, keep)]))


def circuit_error(task, circuit):
    V, _, _ = verify.simulate_isometry(circuit["n_qubits"], task["target_qubits"],
                                       [(g[0], tuple(g[1:])) if g[0] != "RZ" else (verify.Rz(g[2]), (g[1],))
                                        for g in circuit["gates"]])
    U = verify.target_unitary(task)
    return verify.phase_invariant_isometry_error(V, np.arange(1 << task["target_qubits"]) <<
                                                 (circuit["n_qubits"] - task["target_qubits"]), U)


@pytest.mark.parametrize("name", SMALL)
def test_exact_rotation_circuits_are_the_formula(name):
    task, groups = pilot.model(name)
    circuit = pilot.build(task, baselines.ExactRz(), groups=groups, order=2, steps=2)
    got = circuit_error(task, circuit)["achieved_error"]
    assert got == pytest.approx(pilot.formula_error(task, groups, 2, 2), abs=1e-8)


@pytest.mark.parametrize("name", ("heisenberg-2x3", "tv-2x3", "schwinger-6q"))
@pytest.mark.parametrize("mode, ancillas", [("parity", 3), ("share", 1)])
def test_ancilla_circuits_implement_the_same_formula(name, mode, ancillas):
    task, groups = pilot.model(name)
    synth = baselines.GridSynth()
    plain = pilot.build(task, synth, groups=groups, order=2, steps=2, precision=1e-6)
    other = pilot.build(task, synth, groups=groups, order=2, steps=2, precision=1e-6, mode=mode, ancillas=ancillas)
    a, b = circuit_error(task, plain), circuit_error(task, other)
    assert b["achieved_error"] == pytest.approx(a["achieved_error"], abs=1e-3)
    assert b["ancilla_leakage"] < 1e-4


def test_a_tuned_circuit_passes_the_verifier():
    task, groups = pilot.model("heisenberg-2x2")
    circuit, receipt, _, _ = pilot.tune(task, groups, 4, log=lambda _: None)
    assert receipt["passed"] and receipt["resources"]["t_count"] > 0
