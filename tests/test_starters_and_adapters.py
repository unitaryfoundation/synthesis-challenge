"""Smoke tests for per-track starter scripts and zero-dependency tool adapters (issue #664)."""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "starter"))

import arithmetic_kernel  # noqa: E402
import be_pauli_lcu  # noqa: E402
import bound_formula  # noqa: E402
import tool_adapters  # noqa: E402


def test_tool_adapters_convert_clifford_t_and_rz():
    ops = [["h", 0], ["cx", 0, 1], ["RZ", 1, 0.25], ["cz", 0, 1]]
    gates = tool_adapters.convert_gate_list(ops, rz_precision=1e-4)
    assert gates[0] == ["H", 0]
    assert gates[1] == ["CNOT", 0, 1]
    assert gates[-1] == ["CZ", 0, 1]
    assert all(g[0] in tool_adapters.CLIFFORD_T_GATES for g in gates)
    with pytest.raises(ValueError, match="unsupported gate"):
        tool_adapters.convert_gate_list([["CCX", 0, 1, 2]])


def test_arithmetic_starter_passes(tmp_path):
    out = tmp_path / "arith.txt"
    receipt, dest, _ = arithmetic_kernel.build_arithmetic_starter(out_path=out)
    assert receipt["passed"] is True, receipt.get("reason")
    assert dest.is_file()


def test_be_pauli_lcu_starter_runs():
    receipt, _, _ = be_pauli_lcu.build_be_starter()
    assert receipt["passed"] is True, receipt.get("reason")


def test_bound_formula_starter_builds_groups():
    formula, task = bound_formula.build_bound_starter("lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3", steps=10)
    assert task["check"] == "bound"
    assert formula["order"] == 4 and formula["groups"]
