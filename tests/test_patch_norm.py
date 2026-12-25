"""The patch-norm spike: it reproduces the verifier's bound, its norms are upper bounds, and the bound holds."""

import math
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import patch_norm as spike  # noqa: E402
import relevance_scale as rs  # noqa: E402
from verify import certified  # noqa: E402


def hamiltonian(parts):
    H = {}
    for p in parts:
        for k, c in p.items():
            H[k] = H.get(k, 0.0) + c
    return H


def test_pauli_norm_reproduces_the_verifier():
    parts = rs.ops(rs.chain(6))
    H = hamiltonian(parts)
    a = certified.formula_rows(rs.suzuki4(parts), H, 6, certified._Work(10 ** 9))
    b = spike.formula_rows(rs.suzuki4(parts), H, 6, certified._Work(10 ** 9))
    assert a == b
    # The rows' error bounds and the bound with its rounding allowance, to the last bit, H's own error included.
    H_error = 1e-15
    rows, errors = certified._expansion(rs.suzuki4(parts), H, 6, certified._Work(10 ** 9), H_error)
    assert spike.formula_expansion(rs.suzuki4(parts), H, 6, certified._Work(10 ** 9), H_error=H_error) == (rows, errors)
    assert all(e > 0 for e in errors)
    bound = certified.formula_bound(rs.suzuki4(parts), H, 6, certified._Work(10 ** 9), H_error)
    assert spike.formula_bound(rs.suzuki4(parts), H, 6, certified._Work(10 ** 9), H_error) == bound
    assert spike.scaled_bound(rows, 1, 1, errors) == bound > spike.scaled_bound(rows, 1, 1)


def test_local_matrix_is_the_operator():
    n = 4
    rng = np.random.default_rng(3)
    op = {}
    for _ in range(12):
        x, z = int(rng.integers(0, 16)), int(rng.integers(0, 16))
        if x | z:
            op[(x, z)] = float(rng.normal())
    M, l1 = spike.local_matrix([(x, z, c) for (x, z), c in op.items()], list(range(n)))
    P = rs.Paulis(n)
    D = np.zeros((16, 16), dtype=complex)
    for k, c in op.items():
        perm, ph = P.act(k)
        D[P.idx, perm] += c * ph
    assert np.allclose(M, D) and np.allclose(M, M.conj().T)
    assert math.isclose(l1, sum(abs(c) for c in op.values()))


def test_rigorous_norm_is_above_the_eigenvalues_and_close():
    rng = np.random.default_rng(5)
    A = rng.normal(size=(64, 64)) + 1j * rng.normal(size=(64, 64))
    A = A + A.conj().T
    top = float(np.max(np.abs(np.linalg.eigvalsh(A))))
    b = spike.rigorous_norm(A, float(np.abs(A).sum()), 64)
    assert top <= b <= top * (1 + 1e-9) + 1e-9 * float(np.abs(A).sum())


@pytest.mark.parametrize("build,windows", [
    (lambda: rs.chain(8), lambda: spike.chain_windows(8, 6)),
    (lambda: spike.hubbard_chain(4), lambda: spike.chain_windows(8, 6)),
    (lambda: rs.heisenberg_grid(2, 3), lambda: spike.grid_windows(2, 3, [(2, 2)])),
])
def test_patch_norm_lies_between_spectral_and_pauli_norms(build, windows):
    groups = build()
    n = len(groups[0][0][0])
    parts = rs.ops(groups)
    P = spike.Patches(windows())
    seen = []

    def check(op):
        p = P.norm(op)
        s = spike.dense_norm(op, n)
        assert s * (1 - 1e-12) <= p <= certified._norm(op) * (1 + 1e-9) + 1e-300
        seen.append(p)
        return p
    spike.unit_rows(parts, 5, check)
    assert len(seen) > 10


def test_windows():
    assert spike.chain_windows(5, 3) == [0b111, 0b1110, 0b11100]
    w = spike.grid_windows(3, 3, [(2, 2)])
    assert len(w) == 4 and all(bin(m).count("1") == 4 for m in w)
    assert spike.grid_windows(2, 2, [(1, 1)], per_site=2) == [0b11, 0b1100, 0b110000, 0b11000000]


@pytest.mark.parametrize("build,t", [(lambda: rs.chain(6), 0.4), (lambda: rs.heisenberg_grid(2, 3), 0.4),
                                     (lambda: spike.hubbard_chain(3), 0.97)])
@pytest.mark.parametrize("r", [1, 2])
def test_the_patch_bound_holds_and_is_tighter(build, t, r):
    parts = rs.ops(build())
    n = 6
    P = spike.Patches(spike.chain_windows(n, 4))
    new = spike.unit_rows(parts, 6, P.norm)
    old = spike.unit_rows(parts, 6)
    exact = spike.dense_error(parts, n, t, r)
    assert exact <= rs.bound(new, t, r) <= rs.bound(old, t, r)


def test_fewest_steps_rescales_rows():
    parts = rs.ops(rs.chain(6))
    rows = spike.unit_rows(parts, 6)
    # rows at one unit step of t = 0.4, given as the rows of r0 = 3 steps
    r0 = 3
    per_step = [c * (0.4 / r0) ** (m + 1) for m, c in enumerate(rows)]
    r = spike.fewest_steps(per_step, r0, 0.0, 5e-4)
    assert r == rs.steps_for(rows, 0.4, 5e-4)
    assert math.isclose(spike.scaled_bound(per_step, r0, r), rs.bound(rows, 0.4, r), rel_tol=1e-12)


def test_split_expansion_matches_the_verifier():
    parts = rs.ops(rs.chain(6))
    H = hamiltonian(parts)
    a, errors = certified._expansion(rs.suzuki4(parts), H, 6, certified._Work(10 ** 9), 1e-15)
    rows, pieces, e = spike.formula_rows_split(rs.suzuki4(parts), H, 6, certified._Work(10 ** 9),
                                               {"pauli": certified._norm}, {"pauli": certified._norm}, 1e-15)
    assert spike.combine(rows, pieces, "pauli", "pauli") == a
    assert e == errors
