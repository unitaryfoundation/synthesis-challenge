"""Tests for DiagonalControlledX structured gauge-theory terms in spikes/structured_gauge_terms.py (#468)."""

import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))
sys.path.insert(0, str(ROOT / "spikes"))

import certified  # noqa: E402
import structured_gauge_terms as sgt  # noqa: E402


def _dense_dcx(term, n_qubits):
    """Build exact 2^n x 2^n matrix of c * D(Z_ctrl) * X_loop for soundness tests."""
    dim = 1 << n_qubits
    M = np.zeros((dim, dim), dtype=complex)
    for s in range(dim):
        d_val = term.diag_fn(s & term.ctrl_mask) if term.diag_fn is not None else 1.0
        M[s ^ term.x_mask, s] = term.coeff * d_val
    return M


def test_diagonal_controlled_x_validation():
    with pytest.raises(ValueError):
        sgt.DiagonalControlledX(1.0, x_mask=0b011, ctrl_mask=0b010)
    with pytest.raises(ValueError):
        sgt.DiagonalControlledX(1.0, x_mask=0b001, ctrl_mask=0b010, max_abs_diag=-0.1)


def test_structured_commutator_bound_is_sound_against_dense():
    n = 6
    # Disjoint loop/control -> exact zero commutator
    a = sgt.DiagonalControlledX(
        0.5, x_mask=0b000011, ctrl_mask=0b000100,
        diag_fn=lambda bits: 1.0 if bits == 0b000100 else 0.0, max_abs_diag=1.0,
    )
    b = sgt.DiagonalControlledX(
        0.7, x_mask=0b011000, ctrl_mask=0b100000,
        diag_fn=lambda bits: 1.0 if bits == 0b100000 else -1.0, max_abs_diag=1.0,
    )
    assert sgt.structured_commutator_bound(a, b) == 0.0
    Ma, Mb = _dense_dcx(a, n), _dense_dcx(b, n)
    assert np.linalg.norm(Ma @ Mb - Mb @ Ma, 2) < 1e-14

    # Overlapping X and control -> strictly bounded by 2 * ||a|| * ||b||
    c = sgt.DiagonalControlledX(
        0.4, x_mask=0b000110, ctrl_mask=0b001001,
        diag_fn=lambda bits: 0.5 if (bits & 0b000001) else 1.0, max_abs_diag=1.0,
    )
    Mc = _dense_dcx(c, n)
    exact_comm = float(np.linalg.norm(Ma @ Mc - Mc @ Ma, 2))
    bound = sgt.structured_commutator_bound(a, c)
    assert exact_comm > 0.0
    assert exact_comm <= bound + 1e-12


def test_structured_work_scales_o_n_squared_not_raw_pauli():
    # 100 plaquettes on a 3D lattice (81 qubits): raw Pauli expansion has ~80k terms and blows past 60M work,
    # whereas structured pair checks take exactly 100 * 99 / 2 = 4,950 work units.
    terms = [
        sgt.DiagonalControlledX(
            0.1, x_mask=0b1111 << (i % 60), ctrl_mask=0b111100000000 << (i % 60), max_abs_diag=1.0
        )
        for i in range(100)
    ]
    w = certified._Work(10_000)
    bound = sgt.structured_first_order_bound(terms, work=w)
    assert w.done == 100 * 99 // 2
    assert bound >= 0.0
