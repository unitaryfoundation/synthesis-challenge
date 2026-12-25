"""The kit's builders for the method families no entry used: random samples, swap networks, phase folding, and the
meet-in-the-middle controlled rotation. Each against the trusted verifier."""

import itertools
import math
import pathlib
import random
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
import verify  # noqa: E402
from hamiltonian import pauli_matrix  # noqa: E402
from kit import errors, formulas, groups, phases, randomised, rotations, swaps  # noqa: E402

H2 = "molecular-evolution.h2-4q-uncontrolled-t1.5-eps1e-3"
CHAIN = "lattice-evolution.hubbard-chain-4q-t0.97-eps1e-3"
EXACT = rotations.ExactRz()


def unitary(n, gates):
    return verify.simulate_isometry(n, n, [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:]))
                                           for g in gates])[0]


def same_up_to_phase(A, B):
    k = np.unravel_index(np.argmax(abs(B)), B.shape)
    return np.allclose(A * (B[k] / A[k]), B, atol=1e-10)


def controlled(task, t=0.3, epsilon=0.01):
    """A task controlled on qubit 0, small enough to simulate in a test."""
    n = task["system_qubits"]
    return {**task, "controlled": True, "target_qubits": n + 1, "t": t, "epsilon": epsilon}


def ring():
    """A 2x2 Hubbard ring on 6 modes would be too big; this 4-mode ring keeps one long Jordan-Wigner string."""
    task, _ = verify.load_task(CHAIN)
    terms = [["IIII", 1.0], ["XZZX", -0.5], ["YZZY", -0.5], ["XXII", -0.5], ["YYII", -0.5], ["IZZI", 0.5],
             ["IIZZ", 0.3], ["ZIII", -0.2], ["IIIZ", 0.1]]
    return {**task, "terms": terms, "t": 0.5, "epsilon": 0.01}


# --- random samples ---

def test_packing_neighbouring_samples_changes_no_operator():
    rng = random.Random(3)
    samples = [("".join(rng.choice("IXYZ") for _ in range(3)), rng.uniform(-1, 1)) for _ in range(30)]
    samples += [samples[-1]]  # an equal string next to its twin is added up
    runs = randomised.pack(samples)
    assert sum(map(len, runs)) < len(samples)

    def product(factors):
        U = np.eye(8, dtype=complex)
        for p, c in factors:
            P = pauli_matrix(3, p)
            U = (math.cos(c) * np.eye(8) - 1j * math.sin(c) * P) @ U
        return U
    assert np.allclose(product(samples), product([term for run in runs for term in run]))
    for run in runs:
        assert all(groups.b._commute(p, q) for (p, _), (q, _) in itertools.combinations(run, 2))


def test_a_qdrift_sample_is_fixed_by_its_seed_and_has_one_rotation_size():
    task, _ = verify.load_task(H2)
    one, again, other = (randomised.qdrift(task, 40, seed) for seed in (7, 7, 8))
    assert one == again and one != other
    lam = math.fsum(abs(c) for _, c in randomised.sampled_terms(task))
    sizes = {round(abs(c), 12) for run, _ in one for _, c in run}
    # Equal strings next to each other add up, so a size is a multiple of the one step.
    assert all(abs(s / (lam * task["t"] / 40) - round(s / (lam * task["t"] / 40))) < 1e-9 for s in sizes)


def test_qdrift_draws_each_string_in_proportion_to_its_coefficient():
    task, _ = verify.load_task(H2)
    terms, n = randomised.sampled_terms(task), 20000
    lam = math.fsum(abs(c) for _, c in terms)
    tau, drawn = lam * task["t"] / n, {}
    for run, _ in randomised.qdrift(task, n, seed=11):
        for p, c in run:
            drawn[p] = drawn.get(p, 0.0) + abs(c) / tau
    for p, c in terms:
        assert drawn.get(p, 0.0) == pytest.approx(n * abs(c) / lam, abs=4 * math.sqrt(n * abs(c) / lam) + 1)


def test_sparsifying_is_unbiased_and_keeps_large_terms():
    terms, rng = [("XI", 1.0), ("IZ", -0.2), ("ZZ", 0.05)], random.Random(1)
    draws = [dict(randomised.sparsify(terms, 0.5, rng)) for _ in range(20000)]
    assert all(d["XI"] == 1.0 for d in draws)
    for p, c in terms[1:]:
        assert np.mean([d.get(p, 0.0) for d in draws]) == pytest.approx(c, abs=0.01)


def test_sparsified_with_no_threshold_is_the_deterministic_formula():
    task, _ = verify.load_task(H2)
    factors = randomised.sparsified(task, formula="S2", steps=3, threshold=0.0, seed=1)
    a = formulas.product(task, factors, EXACT)
    b = formulas.circuit(task, EXACT, formula="S2", steps=3, groups=groups.commuting_groups(randomised.sampled_terms(task)))
    assert a == b


@pytest.mark.parametrize("make", [lambda t: t, controlled])
def test_a_qdrift_sample_passes_the_verifier(make):
    task, _ = verify.load_task(H2)
    task = {**make(task), "t": 0.05, "epsilon": 0.04}  # one sample's error falls like lambda t / sqrt(samples)
    circuit = formulas.product(task, randomised.qdrift(task, 100, seed=5), rotations.GridSynth(), 1e-4)
    r = verify.verify_circuit(circuit, task=task)
    assert r["passed"], r["reason"]
    assert errors.check(task, circuit)["error"] == pytest.approx(r["error"]["achieved_error"], abs=2e-9)


def test_a_sample_takes_its_time_only_from_the_task():
    # formulas.opening applies the conserved terms, and a controlled task's identity phase, for task["t"]: a sample
    # for any other time would not match them, so neither builder takes a time of its own.
    task = controlled(verify.load_task(CHAIN)[0], t=0.2)
    assert groups.partition(task)[0] and any(set(p) == {"I"} for p, _ in task["terms"])
    with pytest.raises(TypeError):
        randomised.qdrift(task, 40, 1, t=0.1)
    with pytest.raises(TypeError):
        randomised.sparsified(task, formula="S2", steps=2, threshold=0.0, seed=1, t=0.1)
    lam = math.fsum(abs(c) for _, c in randomised.sampled_terms(task))
    drift = randomised.qdrift(task, 40, 1)
    assert math.fsum(abs(c) for run, _ in drift for _, c in run) == pytest.approx(lam * 0.2)
    sparse, total = randomised.sparsified(task, formula="S2", steps=2, threshold=0.0, seed=1), {}
    for group, dt in sparse:
        total[tuple(group)] = total.get(tuple(group), 0.0) + dt
    assert total and all(v == pytest.approx(0.2) for v in total.values())
    assert errors.error(task, formulas.product(task, sparse, EXACT)) < 0.01


def test_a_sample_is_closer_with_more_samples():
    task, _ = verify.load_task(H2)
    task = {**task, "t": 0.2}
    few, many = (errors.error(task, formulas.product(task, randomised.qdrift(task, n, seed=2), EXACT)) for n in (20, 2000))
    assert many < few / 3


# --- swap networks ---

@pytest.mark.parametrize("n", [2, 3, 4, 5, 8])
def test_the_network_brings_every_pair_together_once(n):
    pairs = {(p, q): (1.0, 0.0) for p in range(n) for q in range(p + 1, n)}
    ops, order = swaps.forward_pass(n, pairs)
    met = [op[2] for op in ops if op[0] == "couple"]
    assert sorted(met) == sorted(pairs)
    assert sorted(order) == list(range(n)) and ops[-1][0] == "couple"  # the swaps after the last coupling are left out


def test_the_terms_of_a_hubbard_task_and_a_refusal():
    task, _ = verify.load_task("lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3")
    couplings, numbers = swaps.fermionic_terms(task)
    assert couplings[(1, 7)] == (-0.5, 0.0) and couplings[(0, 1)] == (0.0, 0.5)
    assert numbers == {}  # the uniform chemical potential is conserved and applied once
    with pytest.raises(ValueError, match="Jordan-Wigner"):
        swaps.fermionic_terms(verify.load_task(H2)[0])


def test_a_repeated_string_counts_with_its_summed_coefficient_whatever_its_kind():
    task = ring()
    split = [["IIII", 1.0], ["XZZX", -0.25], ["XZZX", -0.25], ["YZZY", -0.5], ["XXII", -0.5], ["YYII", -0.3],
             ["YYII", -0.2], ["IZZI", 0.25], ["IZZI", 0.25], ["IIZZ", 0.3], ["ZIII", -0.1], ["ZIII", -0.1],
             ["IIIZ", 0.1]]
    repeated = {**task, "terms": split}
    assert swaps.fermionic_terms(repeated) == swaps.fermionic_terms(task)
    exact = errors.error(task, swaps.circuit(task, EXACT, steps=2, order=4))
    assert errors.error(repeated, swaps.circuit(repeated, EXACT, steps=2, order=4)) == pytest.approx(exact, abs=1e-12)
    with pytest.raises(ValueError, match="equal"):  # the halves of a hopping are compared after the sum
        swaps.fermionic_terms({**task, "terms": split + [["YZZY", 0.1]]})


def test_a_fermionic_swap_exchanges_two_modes():
    n = 3

    def a(j):  # a_j = Z_0 .. Z_{j-1} (X_j + i Y_j) / 2, with qubit 0 most significant
        z = "Z" * j + "I" * (n - j)
        return pauli_matrix(n, z) @ (pauli_matrix(n, "I" * j + "X" + "I" * (n - j - 1))
                                     + 1j * pauli_matrix(n, "I" * j + "Y" + "I" * (n - j - 1))) / 2
    F = unitary(n, swaps.fermionic_swap(1, 0))
    assert np.allclose(F @ a(1) @ F.conj().T, a(2)) and np.allclose(F @ a(0) @ F.conj().T, a(0))
    assert np.allclose(unitary(n, swaps.fermionic_swap(1, 0, backward=True)), F)


@pytest.mark.parametrize("order", [2, 4])
def test_the_network_has_the_order_of_its_formula(order):
    task = ring()
    coarse, fine = (errors.error(task, swaps.circuit(task, EXACT, steps=s, order=order)) for s in (4, 8))
    assert math.log2(coarse / fine) == pytest.approx(order, abs=0.25)


@pytest.mark.parametrize("make", [lambda t: t, controlled])
def test_a_swap_network_circuit_passes_the_verifier(make):
    task = make(ring())
    circuit = swaps.circuit(task, rotations.GridSynth(), steps=2, order=4, precision=1e-4)
    r = verify.verify_circuit(circuit, task=task)
    assert r["passed"], r["reason"]


def test_a_swap_network_takes_the_uncontrolled_layers():
    task = ring()
    circuit = swaps.circuit(task, rotations.GridSynth(), steps=2, order=4, precision=1e-4,
                            layer=rotations.hamming_weight, ancillas=1)
    r = verify.verify_circuit(circuit, task=task)
    assert r["passed"], r["reason"]
    assert r["resources"]["ancillas"] == 1


# --- phase folding ---

def random_circuit(n, size, seed):
    rng, gates = random.Random(seed), []
    for _ in range(size):
        name = rng.choice(["H", "S", "Sdg", "T", "Tdg", "X", "Y", "Z", "RZ", "RZ", "CNOT", "CNOT", "CZ"])
        q = rng.randrange(n)
        if name in ("CNOT", "CZ"):
            gates.append([name, q, rng.choice([k for k in range(n) if k != q])])
        elif name == "RZ":
            gates.append(["RZ", q, rng.choice([0.3, -0.3, math.pi / 4, 1.1])])
        else:
            gates.append([name, q])
    return {"task_id": "none", "n_qubits": n, "gates": gates}


@pytest.mark.parametrize("seed", range(12))
def test_folding_changes_no_operator(seed):
    circuit = random_circuit(3, 60, seed)
    folded = phases.fold(circuit)
    assert same_up_to_phase(unitary(3, circuit["gates"]), unitary(3, folded["gates"]))
    assert sum(g[0] in ("RZ", "T", "Tdg") for g in folded["gates"]) <= sum(
        g[0] in ("RZ", "T", "Tdg") for g in circuit["gates"])


def test_folding_merges_a_parity_across_cnots_and_an_x():
    gates = [["T", 1], ["CNOT", 0, 1], ["RZ", 1, 0.2], ["CNOT", 0, 1], ["X", 1], ["T", 1], ["CNOT", 0, 1],
             ["RZ", 1, 0.5], ["CNOT", 0, 1]]
    folded = phases.fold({"task_id": "none", "n_qubits": 2, "gates": gates})["gates"]
    # The second T sees the parity after an X, so it is a T^dag of the first; 0.5 sees x0 + x1 + 1, so it is -0.5.
    assert [g for g in folded if g[0] not in ("CNOT", "X")] == [["RZ", 1, pytest.approx(-0.3)]]
    assert same_up_to_phase(unitary(2, gates), unitary(2, folded))


def test_folding_refuses_a_gate_it_does_not_know():
    with pytest.raises(ValueError, match="SWAP"):
        phases.fold({"task_id": "none", "n_qubits": 2, "gates": [["SWAP", 0, 1]]})


def test_a_folded_swap_network_has_fewer_rotations_and_passes():
    # Each pass ends and the next begins with the same pair, and their rotations merge across the swaps.
    task, _ = verify.load_task(CHAIN)
    exact = swaps.circuit(task, EXACT, steps=4, order=4)
    folded = phases.fold(exact)
    assert phases.rotation_count(folded)[0] < 0.8 * phases.rotation_count(exact)[0]
    assert errors.error(task, folded) == pytest.approx(errors.error(task, exact), abs=1e-9)
    circuit = phases.synthesize(folded, rotations.GridSynth(), 3e-5)
    r = verify.verify_circuit(circuit, task=task)
    assert r["passed"], r["reason"]


def test_folding_merges_a_string_on_both_sides_of_a_group_on_other_qubits():
    # On the 8-site chain S2 rotates the end-site density terms ZZIIIIII and IIIIIIZZ on both sides of the hopping
    # group of the middle bonds, which acts on other qubits: over two steps the four pairs become four rotations.
    task, _ = verify.load_task("lattice-evolution.hubbard-chain-8q-t0.97-eps1e-3")
    assert not task["controlled"]
    exact = formulas.circuit(task, EXACT, formula="S2", steps=2)
    folded = phases.fold(exact)
    assert (phases.rotation_count(exact)[0], phases.rotation_count(folded)[0]) == (56, 52)
    assert errors.error(task, folded) == pytest.approx(errors.error(task, exact), abs=1e-9)


def test_folding_merges_on_a_controlled_task_too():
    # The same place as on the uncontrolled chain: each half of a textbook controlled rotation merges with the matching
    # half of the same string's rotation across the middle group. Two halves of one rotation sit on different parities.
    task, _ = verify.load_task("lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3")
    exact = formulas.circuit(task, EXACT, formula="S2", steps=1)
    assert phases.rotation_count(phases.fold(exact))[0] < phases.rotation_count(exact)[0]
    assert errors.error(task, phases.fold(exact)) == pytest.approx(errors.error(task, exact), abs=1e-9)


# --- the meet-in-the-middle controlled rotation ---

def test_the_controlled_rotation_is_v_cz_vdag_cnot_with_fewer_t_than_two_gridsynth_halves():
    precision, angle = 1e-4, 0.37
    gates = rotations.controlled([(1, angle)], 0, rotations.GridSynth(), precision)
    assert [g[0] for g in gates if len(g) == 3] == ["CZ", "CNOT"]
    textbook = rotations.plain([(1, angle / 2)], rotations.GridSynth(), precision) * 2
    assert rotations.t_count(gates) < 0.8 * rotations.t_count(textbook)
    V, idx, _ = verify.simulate_isometry(2, 2, [(g[0], tuple(g[1:])) for g in gates])
    target = np.diag([1, 1, np.exp(-0.5j * angle), np.exp(0.5j * angle)])
    assert verify.phase_invariant_isometry_error(V, idx, target)["achieved_error"] < 4 * precision
