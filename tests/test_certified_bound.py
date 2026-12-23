"""The sparse bound of spikes/certified_bound.py agrees with the dense one, and never falls below the true error."""

import pathlib
import sys

import numpy as np
import pytest
import scipy.linalg

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "spikes"), str(ROOT / "verify")]
import certified_bound as cb  # noqa: E402
import error_bounds  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402

FIELD = [0.31, -0.84, 0.57, -0.12, 0.93, -0.46]


def dense(parts, n):
    return [hamiltonian_matrix(n, [(p, c) for p, c in part]) for part in parts]


@pytest.mark.parametrize("order,P", [(2, 3), (4, 5)])
def test_the_sparse_bound_is_the_dense_pauli_bound_and_holds(order, P):
    n = len(FIELD)
    parts = cb.heisenberg_chain(n, FIELD)
    ops = [cb.operator(p) for p in parts]
    H = {}
    for o in ops:
        H = cb.add(H, o)
    rows = cb.formula_bound(cb.suzuki(ops, order), H, P)
    mats = dense(parts, n)
    Hm = sum(mats)
    factors = error_bounds.symmetric(mats) if order == 2 else error_bounds.suzuki4(mats)
    ref = error_bounds.FormulaBound(factors, Hm, [P]).poly[P][:, 1]  # the Pauli-norm column
    assert np.allclose(rows, ref, rtol=1e-9, atol=1e-9)
    for t in (0.1, 0.4):
        S = np.eye(2 ** n, dtype=complex)
        for B in factors:
            S = scipy.linalg.expm(-1j * t * B) @ S
        exact = np.linalg.norm(S - scipy.linalg.expm(-1j * t * Hm), 2)
        assert exact <= cb.bound(rows, t, 1)


def test_a_wrong_formula_gets_a_large_bound():
    """Dropping a term from the formula leaves it in X_0 - H, so the bound grows with t at first order."""
    parts = cb.heisenberg_chain(len(FIELD), FIELD)
    ops = [cb.operator(p) for p in parts]
    H = {}
    for o in ops:
        H = cb.add(H, o)
    broken = [dict(list(ops[0].items())[1:]), *ops[1:]]
    rows = cb.formula_bound(cb.suzuki(broken, 4), H, 5)
    assert rows[0] >= 1.0 - 1e-12
