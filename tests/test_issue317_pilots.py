"""research/kit/ncf.py and research/kit/halving.py: the circuits are the products they claim, on small systems."""

import math
import pathlib
import sys

import numpy as np
import pytest
import scipy.linalg as sl

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
import verify  # noqa: E402
from hamiltonian import pauli_matrix  # noqa: E402
from kit import errors, formulas, halving, ncf, rotations  # noqa: E402

HUBBARD = "lattice-evolution.hubbard-chain-4q-t0.97-eps1e-3"
EXACT = rotations.ExactRz()


def small_task(controlled):
    task, _ = verify.load_task(HUBBARD)
    terms = [["XXI", 0.5], ["YYI", 0.3], ["ZII", 0.2], ["IZZ", -0.4], ["IIX", 0.35], ["IYZ", 0.25], ["XIY", 0.15]]
    if controlled:
        return {**task, "controlled": True, "system_qubits": 3, "target_qubits": 4, "t": 0.4, "epsilon": 0.01,
                "terms": [["III", 0.7]] + terms}
    return {**task, "controlled": False, "system_qubits": 3, "target_qubits": 3, "t": 0.5, "epsilon": 0.01,
            "terms": terms}


def unitary(n, gates):
    return verify.simulate_isometry(n, n, errors._tuples(gates))[0]


def same_up_to_phase(A, B):
    ov = np.trace(A.conj().T @ B) / A.shape[0]
    return np.linalg.norm(B - ov / abs(ov) * A, 2)


# --- NCF ---

@pytest.mark.parametrize("task_id", [HUBBARD, None])
def test_ncf_groups_fuse_onto_one_qubit(task_id):
    task = verify.load_task(task_id)[0] if task_id else small_task(False)
    _, gs, kinds = ncf.sweep(task)
    assert "fused" in kinds
    for g, kind in zip(gs, kinds):
        strings = [p for p, _ in g]
        if kind == "commuting":
            assert all(not ncf.anticommute(p, q) for p in strings for q in strings)
            continue
        assert len(strings) in (2, 3)
        assert all(ncf.anticommute(p, q) for i, p in enumerate(strings) for q in strings[i + 1:])
        if len(strings) == 3:
            assert ncf.product(strings[0], strings[1]) == strings[2]
        C, q, images = ncf.frame(strings)
        Cm = ncf.unitary(len(strings[0]), C)
        for p, (sign, letter) in zip(strings, images):
            image = "".join(letter if k == q else "I" for k in range(len(p)))
            n = len(p)
            assert np.allclose(Cm @ pauli_matrix(n, p) @ Cm.conj().T, sign * pauli_matrix(n, image))


@pytest.mark.parametrize("steps", [1, 2])
def test_ncf_circuit_is_the_reordered_product_formula(steps):
    task = small_task(False)
    once, gs, _ = ncf.sweep(task)
    n, t = task["target_qubits"], float(task["t"])
    M = np.eye(2 ** n, dtype=complex)
    for p, c in once:
        M = sl.expm(-1j * c * t * pauli_matrix(n, p)) @ M
    for k, pieces in ncf.schedule(len(gs), t, steps, "S2"):
        for forwards, dt in pieces:
            for p, c in (gs[k] if forwards else gs[k][::-1]):
                M = sl.expm(-1j * c * dt * pauli_matrix(n, p)) @ M
    circuit = ncf.circuit(task, ncf.exact, EXACT, formula="S2", steps=steps)
    assert same_up_to_phase(M, ncf.unitary(n, circuit["gates"])) < 1e-12


def test_ncf_unitary_matches_the_verifier():
    task, _ = verify.load_task(HUBBARD)
    circuit = formulas.circuit(task, EXACT, formula="S2", steps=2)
    n = circuit["n_qubits"]
    assert np.allclose(ncf.unitary(n, circuit["gates"]), unitary(n, circuit["gates"]))


def test_ncf_synthesised_circuit_is_close_to_its_formula():
    task = small_task(False)
    exact = ncf.circuit(task, ncf.exact, EXACT, formula="S2", steps=2)
    words = ncf.circuit(task, ncf.rz_axis(), rotations.GridSynth(), formula="S2", steps=2, precision=2e-3)
    assert {g[0] for g in words["gates"]} <= {"H", "S", "Sdg", "X", "Y", "Z", "T", "Tdg", "CNOT", "CZ"}
    n = task["target_qubits"]
    assert same_up_to_phase(ncf.unitary(n, exact["gates"]), unitary(n, words["gates"])) < 0.05


def test_rz_axis_meets_its_precision():
    rng = np.random.default_rng(3)
    make = ncf.rz_axis()
    for _ in range(3):
        U, _ = np.linalg.qr(rng.normal(size=(2, 2)) + 1j * rng.normal(size=(2, 2)))
        assert ncf.distance(U, ncf.word_matrix(make(U, 1e-2))) <= 1e-2


def test_distance_is_phase_invariant():
    rng = np.random.default_rng(4)
    U, _ = np.linalg.qr(rng.normal(size=(2, 2)) + 1j * rng.normal(size=(2, 2)))
    V = sl.expm(-1j * 0.01 * pauli_matrix(1, "X")) @ U
    assert math.isclose(ncf.distance(U, -1j * V), 2 * math.sin(0.005), rel_tol=1e-9)


# --- halving ---

@pytest.mark.parametrize("per_step,middle", [(False, "split"), (True, "split"), (False, "controlled")])
@pytest.mark.parametrize("steps", [1, 3])
def test_halving_is_the_controlled_formula(per_step, middle, steps):
    task = small_task(True)
    kit = errors.error(task, formulas.circuit(task, EXACT, formula="S2", steps=steps))
    c = halving.circuit(task, EXACT, formula="S2", steps=steps, per_step=per_step, middle=middle)
    assert math.isclose(errors.error(task, c), kit, rel_tol=1e-9)
    V = unitary(c["n_qubits"], c["gates"])
    half = 2 ** (c["n_qubits"] - 1)
    zero = V[:half, :half]  # control 0
    assert np.linalg.norm(zero - zero[0, 0] * np.eye(half), 2) < 1e-12


def test_halving_uses_one_word_per_uncontrolled_rotation():
    task = small_task(True)
    unc = {**task, "controlled": False, "target_qubits": 3, "terms": task["terms"][1:]}
    rz = lambda c: sum(g[0] == "RZ" for g in c["gates"])  # noqa: E731
    for steps in (2, 4):
        plain = rz(formulas.circuit(unc, EXACT, formula="S2", steps=steps))
        halved = rz(halving.circuit(task, EXACT, formula="S2", steps=steps))
        kit = rz(formulas.circuit(task, EXACT, formula="S2", steps=steps))
        # the identity phase, and the middle factor split in two, are the only extra rotations
        assert halved <= plain + 1 + 4
        assert kit >= 2 * plain


def test_halving_with_words_passes_on_a_small_task():
    task = small_task(True)
    c = halving.circuit(task, rotations.GridSynth(), formula="S2", steps=3, precision=1e-3)
    assert errors.check(task, c)["ok"]


def test_split_refuses_a_non_palindrome():
    with pytest.raises(ValueError):
        halving.split([(0, 0.5), (1, 1.0), (2, 0.5)])


# --- the spike's default tuning range ---

def test_default_range_starts_where_every_word_exists_on_hubbard_2x2():
    """The default range once started at 9.8e-7 for the axis words on Hubbard 2x2, beyond baselines/axis_words.py."""
    sys.path.insert(0, str(ROOT / "spikes"))
    import issue317_pilots as spike

    task, _ = verify.load_task(spike.HUBBARD_2X2)
    lo, hi, info = spike.default_range(task, "ncf-rzaxis", 8)
    assert info["clamped"] and lo == spike.FLOOR["ncf-rzaxis"] < hi
    _, gs, kinds = ncf.sweep(task)
    make = ncf.rz_axis()
    for k, pieces in ncf.schedule(len(gs), float(task["t"]), 8, "S2")[:2 * len(gs)]:
        if kinds[k] == "fused":
            C, q, images = ncf.frame([p for p, _ in gs[k]])
            U = ncf.fused_unitary(images, pieces, gs[k])
            assert ncf.distance(U, ncf.word_matrix(make(U, lo))) <= lo
