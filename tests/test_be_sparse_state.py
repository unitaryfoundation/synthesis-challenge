"""Tests for spikes/be_sparse_state.py sparse-state check and Pauli-string FOQCS-LCU builder (#459)."""

import pathlib
import sys

from mpmath import mpf
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))

import be_sparse_state as bss  # noqa: E402


def test_binary_and_unary_demos_match_dense():
    for builder, expected_stencils in ((bss.binary_demo, 3), (bss.unary_demo, 7)):
        m, n, prepare, select, terms, alpha = builder()
        res = bss.check(m, n, prepare, select, terms, alpha, delta=mpf("1e-9"))
        assert res["passed"] is True
        assert res["stencils"] == expected_stencils
        B_dense = bss.joint_block(m, n, prepare, select)
        assert bss.max_diff(bss.dense_from_pauli(res["B"], n), B_dense) < mpf("1e-30")
        assert bss.max_diff(B_dense, bss.dense_from_pauli(res["T"], n)) <= res["bound"]


def test_wrong_select_sign_fails():
    m, n, prepare, select, terms, alpha = bss.unary_demo()
    bad_select = [(c, p, -s) for c, p, s in select[:1]] + list(select[1:])
    res = bss.check(m, n, prepare, bad_select, terms, alpha, delta=mpf("1e-9"))
    assert res["passed"] is False
    assert res["exact"] > mpf("0.5")


def test_validate_pauli_target_and_signed_foqcs_builder():
    terms = [("ZZII", 1.0), ("XIII", -0.5), ("IXIX", 0.25), ("IYYI", -0.75)]
    m, n, prepare, select, clean, alpha = bss.build_foqcs_lcu_unary(terms, 4)
    assert m == 4 and n == 4
    assert alpha == 2.5
    res = bss.check(m, n, prepare, select, clean, alpha, delta=mpf("1e-9"))
    assert res["passed"] is True
    assert res["stencils"] == 5

    with pytest.raises(ValueError):
        bss.validate_pauli_target([], 4)
    with pytest.raises(ValueError):
        bss.validate_pauli_target([("XYZ", 1.0)], 4)
    with pytest.raises(ValueError):
        bss.validate_pauli_target([("ABCD", 1.0)], 4)
    with pytest.raises(ValueError):
        bss.validate_pauli_target([("IIII", True)], 4)
