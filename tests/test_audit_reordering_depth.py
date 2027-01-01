"""Tests for schedule-independent Pauli layers display and depth audit (#527)."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "site"))
sys.path.insert(0, str(ROOT / "research"))

import audit_reordering_depth  # noqa: E402
import site_pages  # noqa: E402


def _entry(sid, *, t_count, t_depth, ancillas, pauli_layers, baseline=False,
           merge_index=None, board_advancing=False, level="valid"):
    return {
        "id": sid,
        "task_id": "demo-task",
        "baseline": baseline,
        "merge_index": merge_index,
        "board_advancing": board_advancing,
        "level": level,
        "envelope": {"authors": ["@alice"], "method": {"name": "demo", "tags": []}},
        "receipt": {
            "passed": True,
            "resources": {
                "t_count": t_count,
                "t_depth": t_depth,
                "ancillas": ancillas,
                "pauli_layers": pauli_layers,
                "two_qubit_count": 4,
                "two_qubit_depth": 2,
            },
            "error": {"achieved_error": 1e-4, "epsilon_target": 1e-3},
        },
    }


def test_detects_same_pauli_layers_frontier_move():
    base = _entry("base", t_count=10, t_depth=6, ancillas=0, pauli_layers=3, baseline=True)
    # Same (t_count, ancillas, pauli_layers), only submitted t_depth improved.
    same_pl = _entry(
        "same-pl", t_count=10, t_depth=4, ancillas=0, pauli_layers=3,
        merge_index=0, board_advancing=True, level="significant_record",
    )
    # More Pauli layers than base while lowering submitted t_depth.
    more_pl = _entry(
        "more-pl", t_count=10, t_depth=3, ancillas=0, pauli_layers=4,
        merge_index=1, board_advancing=True, level="record",
    )
    # Genuinely improves pauli_layers as well.
    genuine = _entry(
        "genuine", t_count=10, t_depth=3, ancillas=0, pauli_layers=2,
        merge_index=2, board_advancing=True, level="significant_record",
    )

    entries = [base, same_pl, more_pl, genuine]
    assert site_pages.pauli_layer_matches(entries) == {
        "same-pl": "same Pauli layers as base",
        "more-pl": "no fewer Pauli layers than base",
    }

    report = audit_reordering_depth.audit_board(
        {"tasks": {"demo-task": {"baselines": [base], "submissions": [same_pl, more_pl, genuine]}}}
    )
    assert report["total_dominated_under_pauli_layers"] == 2
    assert report["total_same_canonical_depth_pairs"] == 1
    item = report["tasks"][0]["dominated_under_pauli_layers"][0]
    assert item["submission_id"] == "same-pl"
    assert item["dominated_under_pauli_layers_by"] == ["base"]


def test_frontier_table_exposes_pauli_layers_and_factual_badge():
    head = site_pages.table_head()
    assert "Pauli layers" in head
    e = _entry(
        "same-pl", t_count=10, t_depth=4, ancillas=0, pauli_layers=7,
        merge_index=0, board_advancing=True, level="record",
    )
    row_plain = site_pages.entry_row(e)
    assert "Pauli layers" in row_plain
    assert ">7<" in row_plain
    assert "same Pauli layers as" not in row_plain

    row_flagged = site_pages.entry_row(e, pauli_layer_note="same Pauli layers as base")
    assert "same Pauli layers as base" in row_flagged
    assert "ordering-only" not in row_flagged


def test_entry_strip_shows_pauli_layers_and_witness():
    base = _entry("base", t_count=10, t_depth=6, ancillas=0, pauli_layers=3, baseline=True)
    same_pl = _entry(
        "same-pl", t_count=10, t_depth=4, ancillas=0, pauli_layers=3,
        merge_index=0, board_advancing=True, level="record",
    )
    board = {
        "tasks": {"demo-task": {"baselines": [base], "submissions": [same_pl], "frontier": ["same-pl"]}},
        "families": {},
        "entries": {"base": base, "same-pl": same_pl},
        "merged_order": ["same-pl"],
    }
    strip = site_pages.entry_strip(board, same_pl)
    assert "Pauli rotation layers: 3 (assumes measurement, not ranked)" in strip
    assert "Same Pauli layers as base" in strip
    assert "ordering-only" not in strip


def test_audit_skips_entries_without_pauli_layers():
    be = {
        "id": "be-entry",
        "task_id": "femoco",
        "baseline": False,
        "merge_index": 0,
        "board_advancing": True,
        "level": "record",
        "envelope": {"authors": ["@alice"]},
        "receipt": {
            "passed": True,
            "resources": {"alpha_x_t": 100.0, "t_depth": 50, "logical_qubits": 108},
        },
    }
    assert site_pages.pauli_layer_matches([be]) == {}
    rep = audit_reordering_depth.audit_board({"tasks": {"femoco": {"baselines": [], "submissions": [be]}}})
    assert rep["tasks_checked"] == 0
    assert rep["total_dominated_under_pauli_layers"] == 0
