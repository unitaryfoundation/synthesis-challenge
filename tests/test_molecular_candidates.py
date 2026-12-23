"""The molecular spike: tapering, group diagonalisation and the counts, checked without PySCF."""

import json
import math
import pathlib
import sys

import numpy as np
import pytest
from scipy.linalg import expm

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import molecular_candidates as mc  # noqa: E402

from hamiltonian import hamiltonian_matrix, pauli_matrix  # noqa: E402

# Committed molecules with their active orbitals' irreps as PySCF ids.
COMMITTED = {"h4_chain_sto3g_jw": ([0, 1, 0, 1], 4), "lih_sto3g_fc_2e4o_jw": ([0, 0, 2, 3], 2)}


def committed(name):
    data = json.loads((ROOT / "suite" / "hamiltonians" / f"{name}.json").read_text())
    return data, [(p, c) for p, c in data["terms"]]


@pytest.mark.parametrize("name", COMMITTED)
def test_tapered_spectrum_is_the_sectors_and_holds_the_ground_state(name):
    irreps, n_electrons = COMMITTED[name]
    data, terms = committed(name)
    n = data["num_qubits"]
    generators, _ = mc.symmetries(len(irreps), irreps, n_electrons)
    tapered, states = mc.taper(n, terms, generators)
    m = n - len(mc.independent_generators(generators, n))
    assert m < n and len(states) == 1 << m
    for mask, bit in generators:
        assert all((b & mask).bit_count() & 1 == bit for b in states)
    full = hamiltonian_matrix(n, terms)
    small = hamiltonian_matrix(m, tapered)
    assert np.abs(small - full[np.ix_(states, states)]).max() < 1e-10  # the matrix itself, not only its spectrum
    assert np.isclose(np.linalg.eigvalsh(small)[0], data["sector_ground_energy"], atol=1e-8)


def test_taper_refuses_a_string_that_is_not_a_symmetry():
    with pytest.raises(ValueError, match="does not commute"):
        mc.taper(2, [("XI", 1.0)], [(0b10, 0)])


def test_matrix_on_refuses_a_set_the_sum_leaves():
    with pytest.raises(ValueError, match="among themselves"):
        mc.matrix_on(2, [("XI", 1.0)], [0])


def test_diagonaliser_maps_commuting_paulis_to_signed_z_strings():
    rng = np.random.default_rng(1)
    for _ in range(30):
        group = []
        while len(group) < 5:
            p = "".join(rng.choice(list("IXYZ"), 4))
            if set(p) != {"I"} and all(mc.baselines._commute(p, q) for q in group):
                group.append(p)
        circuit, diagonal = mc.diagonaliser(group)
        C = np.eye(16, dtype=complex)
        for name, *qs in circuit:
            C = gate_matrix(4, name, qs) @ C
        assert sum(g[0] == "H" for g in circuit) <= 4
        for p, (z, sign) in zip(group, diagonal):
            assert set(z) <= set("IZ")
            assert np.allclose(C @ pauli_matrix(4, p) @ C.conj().T, sign * pauli_matrix(4, z))


def gate_matrix(n, name, qs):
    if len(qs) == 1:
        M = np.eye(1)
        for q in range(n):
            M = np.kron(M, mc.verify.G1Q[name] if q == qs[0] else np.eye(2))
        return M
    a, b = (n - 1 - q for q in qs)
    M = np.zeros((1 << n, 1 << n), dtype=complex)
    for s in range(1 << n):
        if name == "CNOT":
            M[s ^ ((s >> a & 1) << b), s] = 1
        else:
            M[s, s] = -1 if (s >> a & 1) and (s >> b & 1) else 1
    return M


def h2():
    task, _ = mc.verify.load_task("molecular-evolution.h2-4q-uncontrolled-t1.5-eps1e-3")
    return [(p, c) for p, c in task["terms"]], task["t"]


@pytest.mark.parametrize("order", (2, 4))
def test_block_by_block_error_matches_the_full_matrix(order):
    terms, t = h2()
    f = mc.Formula(4, terms, t)
    assert len(f.blocks) > 1
    step = np.eye(16)
    for k, dt in mc.baselines.suzuki_schedule(len(f.groups), t / 3, 1, order):
        step = expm(-1j * dt * hamiltonian_matrix(4, f.groups[k])) @ step
    target = expm(-1j * t * hamiltonian_matrix(4, f.terms))
    phases = np.sort(np.angle(np.linalg.eigvals(target.conj().T @ np.linalg.matrix_power(step, 3))))
    arc = 2 * math.pi - np.diff(np.r_[phases, phases[0] + 2 * math.pi]).max()
    assert np.isclose(f.error(3, order), 2 * math.sin(arc / 4), rtol=1e-6, atol=1e-10)


@pytest.mark.parametrize("style", ("grouped", "diagonalised"))
def test_cost_builds_a_circuit_the_verifier_passes(style):
    terms, t = h2()
    row = mc.cost(4, terms, t, style, 2)
    assert row["passed"] and row["achieved_error"] <= mc.EPSILON


def test_extrapolated_dense_ops_match_the_built_circuit():
    terms, t = h2()
    f = mc.Formula(4, terms, t)
    counts = mc.circuit_counts(f, 6, 2, "diagonalised", mc.Synth(), 1e-4)
    gates = f.circuit(6, 2, "diagonalised", mc.Synth(), 1e-4)
    assert counts["dense_ops"] == mc.verify.count_dense_ops(4, [(g[0], tuple(g[1:])) for g in gates])


def test_pipeline_reproduces_the_committed_lih_hamiltonian():
    pytest.importorskip("pyscf")
    pytest.importorskip("openfermion")
    atoms, group, active, n_electrons = mc.FAMILIES["lih-2e"][2]
    terms, _, casci = mc.molecular_terms(atoms, group, active, n_electrons)
    data, want = committed("lih_sto3g_fc_2e4o_jw")
    assert np.isclose(casci, data["casci_energy"], atol=1e-8)
    assert np.abs(hamiltonian_matrix(8, terms) - hamiltonian_matrix(8, want)).max() < 1e-7


def test_searched_group_order_has_the_error_it_reports_and_passes():
    terms, t = h2()
    greedy = mc.Formula(4, terms, t)
    steps = greedy.steps(2)[0]
    group_order, error = mc.search_order(4, terms, t, steps, rounds=1)
    assert np.isclose(mc.Formula(4, terms, t, group_order).error(steps, 2), error, rtol=1e-6, atol=1e-10)
    assert error <= greedy.error(steps, 2) * (1 + 1e-9)
    row = mc.ordered(4, terms, t, "diagonalised", steps, 1)
    assert row["passed"] and row["ancillas"] == 1


def test_group_order_must_be_a_permutation():
    terms, t = h2()
    with pytest.raises(ValueError, match="permutation"):
        mc.Formula(4, terms, t, [0, 0])


def test_pinned_n2_orbitals_give_the_lower_solution():
    pytest.importorskip("pyscf")
    pytest.importorskip("openfermion")
    atoms, group, active, n_electrons, occupation = mc.MOLECULES["n2-2.0A-6e6o"]
    record, _ = mc.describe(atoms, group, active, n_electrons, occupation)
    assert "warning" not in record and record["variants"]["spin-tapered"]["terms"] == 247
    assert np.isclose(record["correlation_mHa"], -388.3, atol=0.1)
