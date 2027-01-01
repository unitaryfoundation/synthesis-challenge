"""Replay tests for budget-reducing block-encoding entries (#573)."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))

import frontier  # noqa: E402


def test_block_encoding_fewer_logical_qubits_can_witness_cost_win():
    base = {
        "submission_id": "baseline-be-h4-chain-8q-pauli-lcu",
        "passed": True,
        "baseline": True,
        "resources": {"alpha_x_t": 79267.93, "t_depth": 5227, "logical_qubits": 78},
    }
    cand = {
        "submission_id": "h4-chain-pauli-orbits",
        "passed": True,
        "baseline": False,
        "resources": {"alpha_x_t": 1242.08, "t_depth": 30, "logical_qubits": 74},
    }
    levels, _ = frontier.replay([base], [cand], bar="0.05", rule="current_board_5_be_budget")
    res = levels["h4-chain-pauli-orbits"]
    assert res["level"] == "significant_record"
    assert res["significance_witness"] == base["submission_id"]
    assert res["advances_by"] == ["alpha_x_t", "t_depth"]


def test_block_encoding_qubit_reduction_alone_is_not_significant():
    base = {
        "submission_id": "base",
        "passed": True,
        "baseline": True,
        "resources": {"alpha_x_t": 1000.0, "t_depth": 100, "logical_qubits": 80},
    }
    cand = {
        "submission_id": "fewer-qubits-only",
        "passed": True,
        "baseline": False,
        "resources": {"alpha_x_t": 1000.0, "t_depth": 100, "logical_qubits": 70},
    }
    levels, _ = frontier.replay([base], [cand], bar="0.05")
    assert levels["fewer-qubits-only"]["level"] == "record"


def test_block_encoding_more_logical_qubits_uses_fits_budget():
    base = {
        "submission_id": "base",
        "passed": True,
        "baseline": True,
        "resources": {"alpha_x_t": 1000.0, "t_depth": 100, "logical_qubits": 70},
    }
    cand = {
        "submission_id": "more-qubits",
        "passed": True,
        "baseline": False,
        "resources": {"alpha_x_t": 500.0, "t_depth": 50, "logical_qubits": 80},
    }
    levels, _ = frontier.replay([base], [cand], bar="0.05")
    assert levels["more-qubits"]["level"] == "significant_record"


def test_evolution_track_keeps_strict_ancilla_budget_rule():
    base = {
        "submission_id": "evo-base",
        "passed": True,
        "baseline": True,
        "resources": {"t_count": 1000, "t_depth": 100, "ancillas": 2},
    }
    cand = {
        "submission_id": "evo-fewer-anc",
        "passed": True,
        "baseline": False,
        "resources": {"t_count": 500, "t_depth": 50, "ancillas": 0},
    }
    levels, _ = frontier.replay([base], [cand], bar="0.05")
    assert levels["evo-fewer-anc"]["level"] == "record"
