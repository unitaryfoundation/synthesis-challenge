"""The lattice phi^4 pilot: its Hamiltonian and its split-operator circuits."""

import itertools
import math
import pathlib
import sys

import numpy as np
import pytest
from scipy.linalg import expm

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import bosonic_phi4 as pilot  # noqa: E402
import baselines  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402


def unitary(n, items):
    gates = pilot.flatten(items, pilot.exact_layer)
    gates = [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in gates]
    return verify.simulate_isometry(n, n, gates)[0]


def distance(u, v):
    """The phase-invariant spectral distance of two unitaries."""
    ph = np.sort(np.angle(np.linalg.eigvals(u.conj().T @ v)))
    w = 2 * math.pi - float(np.max(np.diff(np.concatenate([ph, [ph[0] + 2 * math.pi]]))))
    return 2 * math.sin(w / 4)


def dense_hamiltonian(name):
    """H from the matrices of one site, without any Pauli string, traceless."""
    sites, nq, m, lam, d_phi, d_pi = pilot.parameters(name)
    size = 1 << nq
    phi, kinetic = np.diag(pilot.field_values(nq, d_phi)), pilot.kinetic_matrix(nq, d_pi)

    def at(site, matrix):
        return np.kron(np.kron(np.eye(size ** site), matrix), np.eye(size ** (sites - site - 1)))

    h = sum(at(s, kinetic + 0.5 * m * m * phi @ phi + lam / 24 * np.linalg.matrix_power(phi, 4)) for s in range(sites))
    for s in range(sites - 1):
        link = at(s, phi) - at(s + 1, phi)
        h = h + 0.5 * link @ link
    return h - np.trace(h) / h.shape[0] * np.eye(h.shape[0])


def test_the_paper_spacing():
    assert pilot.paper_spacing(3) * 7 / 2 == pytest.approx(8 * math.sqrt(2 * math.pi / 17))
    assert pilot.paper_spacing(4) * 15 / 2 == pytest.approx(16 * math.sqrt(2 * math.pi / 33))


@pytest.mark.parametrize("nq", (2, 3, 4))
def test_the_fourier_transform_is_unitary_and_the_momentum_is_hermitian(nq):
    ft, d_phi = pilot.fourier(nq), pilot.paper_spacing(nq)
    d_pi = pilot.unitary_momentum_spacing(nq, d_phi)
    assert np.allclose(ft @ ft.conj().T, np.eye(1 << nq))
    momentum = (ft * pilot.momentum_values(nq, d_pi)) @ ft.conj().T
    assert np.allclose(momentum, momentum.conj().T)
    assert np.allclose(0.5 * momentum @ momentum, pilot.kinetic_matrix(nq, d_pi))
    # The largest momentum is (pi / d_phi)(N - 1)/N, as Klco and Savage state, or pi / d_phi as the paper prints it.
    assert pilot.momentum_values(nq, d_pi)[-1] == pytest.approx(math.pi / d_phi * (1 - 2.0 ** -nq))
    printed = pilot.printed_momentum_spacing(nq, d_phi)
    assert pilot.momentum_values(nq, printed)[-1] == pytest.approx(math.pi / d_phi)


@pytest.mark.parametrize("nq", (2, 3, 4))
def test_the_field_is_its_z_strings(nq):
    d_phi = pilot.paper_spacing(nq)
    strings = [("".join("Z" if q in key else "I" for q in range(nq)), c) for key, c in pilot.field(0, nq, d_phi).items()]
    assert np.allclose(np.diag(hamiltonian_matrix(nq, strings)), pilot.field_values(nq, d_phi))


@pytest.mark.parametrize("name", ("phi4-1x3", "phi4-2x2", "phi4-2x4", "issue-3x3", "P1", "P2"))
def test_the_pauli_strings_reproduce_the_matrix(name):
    parts = pilot.groups(name)
    terms = [term for g in parts for term in g]
    h = hamiltonian_matrix(len(terms[0][0]), terms)
    assert np.allclose(h, h.conj().T)
    assert np.abs(h - dense_hamiltonian(name)).max() < 1e-9
    for group in parts:
        assert all(baselines._commute(a, b) for (a, _), (b, _) in itertools.combinations(group, 2))
    assert sorted(p for p, _ in terms) == sorted(p for g in pilot.groups(name, "v-last") for p, _ in g)


def test_the_issue_digitization_gives_the_figures_the_issue_quotes():
    for name, terms, t in (("issue-2x4", 82, 0.027), ("issue-3x3", 51, 0.045)):
        task, _ = pilot.model(name)
        assert (len(task["terms"]), task["t"]) == (terms, t)


@pytest.mark.parametrize("nq", (2, 3, 4))
@pytest.mark.parametrize("sites", (1, 2))
def test_the_kinetic_block_is_the_exact_exponential_before_synthesis(nq, sites):
    if sites * nq > 6:
        pytest.skip("covered at one site")
    d_pi, tau = pilot.printed_momentum_spacing(nq, pilot.paper_spacing(nq)), 0.37
    one = expm(-1j * tau * pilot.kinetic_matrix(nq, d_pi))
    target = one if sites == 1 else np.kron(one, one)
    n = sites * nq
    assert distance(target, unitary(n, pilot.kinetic_plain(sites, nq, d_pi, tau))) < 1e-12
    edge = pilot.edge_angles(sites, nq)
    lean = [("L", edge), *pilot.kinetic_lean(sites, nq, d_pi, tau), ("L", [(q, -a) for q, a in edge])]
    assert distance(target, unitary(n, lean)) < 1e-12


def test_the_potential_block_is_the_exact_exponential():
    sites, nq, m, lam, d_phi, _ = pilot.parameters("phi4-2x2")
    v = pilot.potential(sites, nq, m, lam, d_phi)
    strings = [("".join("Z" if q in key else "I" for q in range(4)), c) for key, c in v.items()]
    target = expm(-0.01j * hamiltonian_matrix(4, strings))
    assert distance(target, unitary(4, pilot.potential_plain(v, 0.01))) < 1e-12
    assert distance(target, unitary(4, pilot.potential_lean(v, 0.01))) < 1e-12
    for layer in pilot.potential_layers(v):
        qubits = [q for key, _ in layer for q in key]
        assert len(qubits) == len(set(qubits))
    assert sorted(key for layer in pilot.potential_layers(v) for key, _ in layer) == sorted(v)


@pytest.mark.parametrize("name", ("phi4-2x2", "phi4-1x3"))
@pytest.mark.parametrize("formula", ("S2", "BM4"))
def test_the_variants_are_one_unitary_and_folding_matches_the_cancellations_made_by_hand(name, formula):
    task, _ = pilot.model(name, t=0.02)
    circuits = {v: pilot.split_circuit(task, name, baselines.ExactRz(), formula=formula, steps=2, variant=v)
                for v in pilot.VARIANTS}
    errors = {v: pilot.exact_error(task, c) for v, c in circuits.items()}
    assert max(errors.values()) - min(errors.values()) < 1e-10
    counts = {v: pilot.rotation_count(c) for v, c in circuits.items()}
    assert counts["fold"] == counts["lean"] <= counts["plain"]
    if name == "phi4-1x3":  # with two qubits a site every phase of the transform is a T gate or a Clifford
        assert counts["lean"] < counts["plain"]


def test_the_split_formula_converges_at_second_order():
    name = "phi4-1x3"
    task, _ = pilot.model(name, t=0.005)  # the spread is 758, so a longer time is not yet in the asymptotic regime
    errors = [pilot.exact_error(task, pilot.split_circuit(task, name, baselines.ExactRz(), steps=s, variant="lean"))
              for s in (4, 8)]
    assert errors[0] / errors[1] == pytest.approx(4, rel=0.1)


@pytest.mark.parametrize("variant", pilot.VARIANTS)
def test_a_synthesised_circuit_passes_the_verifier(variant):
    name = "phi4-2x2"
    task, _ = pilot.model(name, t=0.02)
    circuit = pilot.split_circuit(task, name, baselines.GridSynth(), steps=2, variant=variant, precision=1e-4)
    receipt = verify.verify_circuit(circuit, task=task, U_tgt=verify.target_unitary(task))
    assert receipt["passed"], receipt.get("reason")
    assert receipt["resources"]["ancillas"] == 0


def test_the_paired_pauli_formula_is_the_formula_of_the_candidates_spike():
    name = "phi4-2x2"
    task, parts = pilot.model(name, t=0.02)
    exact = pilot.pauli_paired_circuit(task, parts, baselines.ExactRz(), order=2, steps=2)
    assert pilot.exact_error(task, exact) == pytest.approx(pilot.v03.formula_error(task, parts, 2, 2), rel=1e-6)
    circuit = pilot.pauli_paired_circuit(task, parts, baselines.GridSynth(), order=2, steps=2, precision=1e-4)
    assert verify.verify_circuit(circuit, task=task, U_tgt=verify.target_unitary(task))["passed"]


@pytest.mark.parametrize("name", ("P1", "P2"))
def test_p1_and_p2_are_the_instances_of_the_merged_pilot(name):
    import bosonic_task as merged
    task, _ = pilot.model(name)
    theirs, _, _ = merged.make_task(name)
    mine = dict((p, c) for p, c in task["terms"])
    other = {p: c for p, c in theirs["terms"] if set(p) != {"I"}}
    assert sorted(mine) == sorted(other)
    assert max(abs(mine[p] - other[p]) for p in mine) < 1e-9
    assert task["t"] == theirs["t"] == {"P1": 0.009, "P2": 0.016}[name]
