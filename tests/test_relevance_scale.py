"""The relevance-and-scale spike: its formula, its matrix-free exact error, and that the bound holds."""

import math
import pathlib
import sys

import numpy as np
import pytest
from scipy.linalg import expm

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import relevance_scale as spike  # noqa: E402


def dense(parts, n):
    P = spike.Paulis(n)
    M = np.zeros((1 << n, 1 << n), dtype=complex)
    for p in parts:
        for k, c in p.items():
            perm, ph = P.act(k)
            M[P.idx, perm] += c * ph
    return M


def formula_matrix(parts, n, t, r):
    step = np.eye(1 << n, dtype=complex)
    for f in spike.suzuki4(parts):
        step = expm(-1j * (t / r) * dense([f], n)) @ step
    return np.linalg.matrix_power(step, r)


def test_each_part_gets_weight_one_per_step():
    parts = spike.ops(spike.heisenberg_grid(2, 2))
    total = {}
    for f in spike.suzuki4(parts):
        for k, c in f.items():
            total[k] = total.get(k, 0.0) + c
    H = {k: c for p in parts for k, c in p.items()}
    assert total.keys() == H.keys()
    assert all(math.isclose(total[k], H[k], rel_tol=1e-12) for k in H)


@pytest.mark.parametrize("build,t", [(lambda: spike.heisenberg_grid(2, 2), 0.4), (lambda: spike.tfim_grid(2, 2), 0.4),
                                     (lambda: spike.chain(4, delta=0.5), 0.4)])
@pytest.mark.parametrize("r", [1, 2])
def test_matrix_free_error_matches_dense_and_the_bound_holds(build, t, r):
    parts = spike.ops(build())
    n = 4
    H = dense(parts, n)
    assert np.allclose(H, H.conj().T)
    exact = np.linalg.norm(formula_matrix(parts, n, t, r) - expm(-1j * t * H), 2)
    assert math.isclose(spike.exact_error(parts, t, r, n), exact, rel_tol=1e-3, abs_tol=1e-12)
    rows, _ = spike.rows_of(parts, 10 ** 8)
    assert spike.bound(rows, t, r) >= exact


def test_steps_for_is_the_fewest_that_meet_the_target():
    rows, _ = spike.rows_of(spike.ops(spike.chain(6)), 10 ** 8)
    r = spike.steps_for(rows, 0.4, 5e-4)
    assert spike.bound(rows, 0.4, r) <= 5e-4 < spike.bound(rows, 0.4, r - 1)
