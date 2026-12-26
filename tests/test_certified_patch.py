"""The patch norm of verify/certified.py: windows, proven window norms, and the bound against dense matrices.

Every check against the exact error builds the whole 2^n x 2^n matrices, at up to 10 qubits.
"""

import json
import math
import pathlib
import sys

import numpy as np
import pytest
import scipy.linalg

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import baselines  # noqa: E402
import certified  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402

sys.path.insert(0, str(ROOT / "suite" / "generate"))
import build_suite  # noqa: E402


def letters(x, z, n):
    return "".join("IXZY"[(x >> q & 1) + 2 * (z >> q & 1)] for q in range(n))


def dense(op, n):
    return hamiltonian_matrix(n, [(letters(x, z, n), c) for (x, z), c in op.items()])


def spectral(op, n):
    """The spectral norm of the whole operator, from its 2^n x 2^n matrix (built as the windows' are, checked below)."""
    if not op:
        return 0.0
    M = certified._window_matrix(np, [(x, z, c) for (x, z), c in op.items()], list(range(n)))
    return float(np.max(np.abs(np.linalg.eigvalsh(M))))


def chain_task(n, model, t, shape, width):
    if model == "heisenberg_chain":
        field = [0.31, -0.84, 0.57, -0.12, 0.93, -0.46, 0.22, -0.65, 0.78, -0.09][:n]
        terms = build_suite.heisenberg_1d(n, fields=field)
    elif model == "heisenberg_ring":
        field = [0.31, -0.84, 0.57, -0.12, 0.93, -0.46, 0.22, -0.65, 0.78, -0.09][:n]
        terms = build_suite.heisenberg_ring(n, fields=field)
    else:
        terms = build_suite.fermi_hubbard_jw(n // 2, [(i, i + 1) for i in range(n // 2 - 1)], 1.0, 2.0)
    terms = [(p, c) for p, c in terms if set(p) != {"I"}]
    return {"id": f"small-{model}", "target_qubits": n, "system_qubits": n, "t": t, "epsilon": 1e-3,
            "terms": [[p, c] for p, c in terms], "max_terms": 5000, "max_work": 10 ** 9, "model": model,
            "check": "bound", "patch_windows": {"shape": shape, "width": width}}


GROUPING = baselines.CERTIFIED_GROUPING


def unit_formula(task, order):
    """Fourth-order Suzuki over the tuner's groups, exact rotations, one step, expanded to `order`."""
    f = baselines.certified_formula(task, baselines.GridSynth(), order=4, grouping=GROUPING[task["model"]],
                                    middle=0, steps=1, precision=None)
    return certified.Formula(1, order, f.factors)


def test_windows_of_a_chain_and_a_ring():
    chain = certified.patch_windows({"target_qubits": 6, "patch_windows": {"shape": "chain", "width": 4}})
    assert chain == [0b001111, 0b011110, 0b111100]
    ring = certified.patch_windows({"target_qubits": 6, "patch_windows": {"shape": "ring", "width": 4}})
    assert len(ring) == 6 and all(m.bit_count() == 4 for m in ring)
    assert 0b110011 in ring and 0b100111 in ring and set(chain) < set(ring)
    assert certified.patch_windows({"target_qubits": 6}) is None
    for bad in ({"shape": "grid", "width": 4}, {"shape": "chain", "width": 1}, {"shape": "chain", "width": 7},
                {"shape": "chain", "width": 11}, {"shape": "chain", "width": 4.0}, {"shape": "chain"},
                {"shape": "chain", "width": 4, "stride": 2}, [4]):
        with pytest.raises(RuntimeError, match="patch_windows"):
            certified.patch_windows({"id": "t", "target_qubits": 6 if bad != {"shape": "chain", "width": 11} else 100,
                                     "patch_windows": bad})


def test_the_window_matrix_is_the_operator():
    rng = np.random.default_rng(3)
    strings = []
    for _ in range(40):
        x, z = int(rng.integers(0, 1 << 5)), int(rng.integers(0, 1 << 5))
        if x | z:
            strings.append((x << 2, z << 2, float(rng.normal())))  # on qubits 2 to 6
    M = certified._window_matrix(np, strings, [2, 3, 4, 5, 6])
    op = {}
    for x, z, c in strings:
        op[(x >> 2, z >> 2)] = op.get((x >> 2, z >> 2), 0.0) + c
    # The window's matrix indexes its first qubit by the lowest bit; hamiltonian_matrix by the highest.
    little = hamiltonian_matrix(5, [(letters(x, z, 5)[::-1], c) for (x, z), c in op.items()])
    assert np.allclose(M, little, atol=1e-12, rtol=0)


@pytest.mark.parametrize("seed", range(4))
def test_a_window_norm_is_proven_above_the_spectral_norm_and_close(seed):
    rng = np.random.default_rng(seed)
    w = 6
    op = {}
    for _ in range(120):
        x, z = int(rng.integers(0, 1 << w)), int(rng.integers(0, 1 << w))
        if x | z:
            op[(x, z)] = float(rng.normal()) * 10.0 ** float(rng.integers(-3, 3))
    strings = [(x, z, c) for (x, z), c in op.items()]
    got = certified._window_norm(np, strings, list(range(w)))
    exact = spectral(op, w)
    assert exact <= got <= exact * (1 + 1e-10)
    assert got <= certified._norm(op) * (1 + 1e-12)


def test_a_window_whose_check_fails_falls_back_to_its_pauli_norm(monkeypatch):
    strings = [(1, 0, 0.5), (0, 1, -0.25), (3, 3, 0.125)]
    l1 = 0.875 * (1 + 4 * certified.U)

    class Broken:
        def __getattr__(self, name):
            return getattr(np, name)

        class linalg:
            LinAlgError = np.linalg.LinAlgError

            @staticmethod
            def eigh(M):
                raise np.linalg.LinAlgError("no convergence")
    assert certified._window_norm(Broken(), strings, [0, 1]) == l1

    class Skewed(Broken):
        class linalg:
            LinAlgError = np.linalg.LinAlgError

            @staticmethod
            def eigh(M):
                lam, Q = np.linalg.eigh(M)
                return lam, 2 * Q  # far from orthonormal: nothing can be proven from it
    assert certified._window_norm(Skewed(), strings, [0, 1]) == l1


def test_round_up():
    for v in (0.0, 1.0, 3.0, 1e-300, 0.1, 2.0 ** -1000, 123456.789, math.pi):
        r = certified._round_up(v)
        assert v <= r <= v * (1 + 2.0 ** -(certified.PATCH_GRID_BITS - 1))
        assert certified._round_up(r) == r
    assert certified._round_up(1.0 + 2.0 ** -40) == 1.0 + 2.0 ** -(certified.PATCH_GRID_BITS - 1)


def _rows_by_both_norms(task, order, checked):
    """The patched rows with every patch norm checked against the dense spectral norm of the row it replaces."""
    n = task["target_qubits"]
    windows = certified.patch_windows(task)
    f = unit_formula(task, order)
    factors = [{(x, z): c for x, z, c, _ in fac} for fac in f.factors]
    H = certified.hamiltonian(task)
    real = certified.patch_norm

    def check(op, ws, work):
        p = real(op, ws, work)
        s = spectral(op, n)
        assert s <= p <= certified._norm(op) * (1 + 1e-12) or p == 0.0
        checked.append((certified._norm(op), p, s))
        return p
    certified.patch_norm = check
    try:
        new = certified.formula_rows(factors, H, order, certified._Work(10 ** 10), windows)
    finally:
        certified.patch_norm = real
    old = certified.formula_rows(factors, H, order, certified._Work(10 ** 10))
    return f, factors, H, old, new


@pytest.mark.parametrize("model,n,shape,width,t", [
    ("heisenberg_chain", 8, "chain", 6, 0.4),
    ("heisenberg_chain", 10, "chain", 8, 0.4),
    ("hubbard_chain", 8, "chain", 6, 0.97),
    ("hubbard_chain", 10, "chain", 8, 0.97),
    ("heisenberg_ring", 8, "ring", 4, 0.4),
])
def test_the_patched_bound_holds_against_dense_matrices_and_is_tighter(model, n, shape, width, t):
    task = chain_task(n, model, t, shape, width)
    checked = []
    f, factors, H, old, new = _rows_by_both_norms(task, 6, checked)
    assert checked, "no row took the patch norm"
    assert all(b <= a * (1 + 1e-12) for a, b in zip(old, new)) and new[-1] == old[-1]
    lead = max(range(6), key=lambda m: old[m] / (m + 1))
    assert new[lead] < 0.8 * old[lead]
    # The exact error of one step at several step counts, against both bounds at that step size.
    Hm = hamiltonian_matrix(n, task["terms"])
    # A Pauli string is a permutation with phases: P S = phase * S[perm], which keeps the product cheap.
    monomial = {}
    for fac in factors:
        for key in fac:
            P = dense({key: 1.0}, n)
            perm = np.argmax(np.abs(P), axis=1)
            monomial[key] = (perm, P[np.arange(2 ** n), perm][:, None])
    for r in (1, 2, 4):
        # The rows are those of one step of the whole time t; a step of t / r scales row m by r^-(m+1).
        S = np.eye(2 ** n, dtype=complex)
        for fac in factors:
            for key, c in fac.items():
                perm, phase = monomial[key]
                S = math.cos(c / r) * S - 1j * math.sin(c / r) * (phase * S[perm])
        exact = float(np.linalg.norm(S - scipy.linalg.expm(-1j * (t / r) * Hm), 2))
        scaled = lambda rows: math.fsum(c / r ** (m + 1) / (m + 1) for m, c in enumerate(rows))  # noqa: E731
        assert exact <= scaled(new) <= scaled(old)


def test_certify_takes_the_patch_norm_from_the_task_and_still_bounds_the_circuit():
    task = chain_task(6, "heisenberg_chain", 0.4, "chain", 4)
    f = baselines.certified_formula(task, baselines.GridSynth(), order=4, grouping="even-odd", middle=2, steps=3,
                                    precision=1e-4)
    plain = {k: v for k, v in task.items() if k != "patch_windows"}
    a, b = certified.certify(f, plain), certified.certify(f, task)
    assert b["formula_bound"] < a["formula_bound"] and b["word_error"] == a["word_error"]
    assert b["work"] > a["work"]
    # The whole circuit, every word between its Clifford, as tests/test_certified.py builds it.
    import test_certified
    exact = test_certified._circuit_error(f, task)
    assert 0 < exact <= b["certified_error"]


def test_the_windows_count_towards_the_work_cap_before_any_is_computed(monkeypatch):
    task = chain_task(8, "heisenberg_chain", 0.4, "chain", 6)
    f = unit_formula(task, 6)
    plain = {k: v for k, v in task.items() if k != "patch_windows"}
    expansion = certified.certify(f, plain)["work"]
    calls = []
    monkeypatch.setattr(certified, "_window_norm", lambda *a: calls.append(1) or 1.0)
    with pytest.raises(certified.WorkCap):
        certified.certify(f, {**task, "max_work": expansion + 1000})
    assert not calls
    assert certified.window_cost(10, 8) == 10 * 256 // certified.PATCH_PLACE + 256 ** 3 // certified.PATCH_FLOPS + 1


def test_a_mixed_task_gets_the_same_formula_bound():
    task = chain_task(6, "heisenberg_chain", 0.4, "chain", 4)
    f = baselines.certified_formula(task, baselines.GridSynth(), order=4, grouping="even-odd", middle=2, steps=3,
                                    precision=1e-4)
    mixed = {**task, "id": task["id"] + "-mixed", "mixtures": True}
    assert certified.certify(f, mixed)["formula_bound"] == certified.certify(f, task)["formula_bound"]


def test_the_suite_puts_windows_on_the_one_dimensional_tasks_only():
    suite = verify.load_suite()
    shapes = {"heisenberg_chain": "chain", "hubbard_chain": "chain", "heisenberg_ring": "ring"}
    seen = 0
    for t in suite["tasks"]:
        if t.get("check") != "bound":
            assert "patch_windows" not in t
            continue
        task, _ = verify.load_task(t["id"])
        if t["model"] in shapes:
            assert task["patch_windows"] == t["patch_windows"] == {"shape": shapes[t["model"]], "width": 8}
            assert len(certified.patch_windows(task)) == (93 if shapes[t["model"]] == "chain" else 100)
            seen += 1
        else:
            assert "patch_windows" not in task and "patch_windows" not in t
    assert seen == 6


def test_the_task_files_record_the_windows_of_suite_json():
    manifest = json.loads((ROOT / "suite" / "tasks" / "MANIFEST.json").read_text())
    for tid in manifest["tasks"]:
        task, _ = verify.load_task(tid)
        if "patch_windows" in task:
            assert certified.patch_windows(task)
