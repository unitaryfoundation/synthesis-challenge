"""Schema and arithmetic-page invariant tests for board exports (issue #653)."""

import csv
import io
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
for p in (ROOT / "verify", ROOT / "site"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import frontier  # noqa: E402
import site_exports  # noqa: E402
import site_pages  # noqa: E402
import verify  # noqa: E402


def _make_board():
    suite = verify.load_suite()
    tasks_by_id = {t["id"]: t for t in suite["tasks"]}
    evo_tid = next(t["id"] for t in suite["tasks"] if t.get("track") == "molecular-evolution" and t.get("check") != "bound")
    be_tid = next(t["id"] for t in suite["tasks"] if t.get("track") == "block-encoding")
    arith_approx_tid = next(t["id"] for t in suite["tasks"] if t.get("track") == "arithmetic" and t.get("spec", {}).get("tolerance", 0) > 0)
    arith_exact_tid = next(t["id"] for t in suite["tasks"] if t.get("track") == "arithmetic" and t.get("spec", {}).get("tolerance", 0) == 0)

    entries = {}

    def add(sid, tid, resources, error, *, witness=None, tags=("trotter",), regime="general"):
        e = {
            "id": sid,
            "task_id": tid,
            "family_id": None,
            "baseline": False,
            "baseline_class": None,
            "level": "significant_record",
            "board_advancing": True,
            "significance": {"is_significant": True, "witness": witness, "advances_by": []},
            "badges": [],
            "merge_index": len(entries),
            "merged_at": "2026-12-30T12:00:00Z",
            "builds_on": [],
            "built_on_by": [],
            "first_with_tags": [],
            "envelope": {
                "submission_id": sid,
                "authors": ["@tester"],
                "task_ids": [f"{tid}@sha256:{'0' * 64}"],
                "challenge_version": suite["version"],
                "training_regime": regime,
                "method": {"summary": f"test {sid}", "tags": list(tags)},
                "provenance": {"source_repository": "unpublished"},
            },
            "receipt": {"passed": True, "suite_version": suite["version"], "resources": resources, "error": error},
            "note": None,
        }
        entries[sid] = e
        return e

    e_evo = add("exp-evo", evo_tid,
                {"t_count": 100, "t_depth": 40, "ancillas": 0, "pauli_layers": 10,
                 "two_qubit_count": 50, "two_qubit_depth": 20},
                {"epsilon_target": 1e-3, "achieved_error": 5e-4}, witness="baseline-evo")
    e_be = add("exp-be", be_tid,
               {"alpha_x_t": 1234.5, "t_count": 100, "t_depth": 20, "logical_qubits": 12,
                "alpha": 12.345, "t_per_use": 100, "qpe_uses": 10, "gradient_t_count": 0,
                "and_gadgets": 10, "and_unc_gadgets": 5},
               {"delta_target": 1e-2, "achieved_error": 5e-3, "certified": True}, witness="baseline-be")
    e_aa = add("exp-arith-approx", arith_approx_tid,
               {"and_count": 204, "and_depth": 15, "ancillas": 172},
               {"achieved_error": 1.0, "tolerance": 1, "domain_size": 65536, "checked_inputs": 65536, "certified": True},
               witness="baseline-aa", tags=("trotter",))
    e_aa2 = add("exp-arith-approx-2", arith_approx_tid,
                {"and_count": 240, "and_depth": 12, "ancillas": 200},
                {"achieved_error": 1.0, "tolerance": 1, "domain_size": 65536, "checked_inputs": 65536, "certified": True},
                tags=("trotter",), regime="instance_specific")
    e_ae = add("exp-arith-exact", arith_exact_tid,
               {"and_count": 50, "and_depth": 8, "ancillas": 12},
               {"achieved_error": 0, "tolerance": 0, "domain_size": 4096, "checked_inputs": 4096, "certified": True})

    tasks = {}
    for tid, ents in ((evo_tid, [e_evo]), (be_tid, [e_be]),
                      (arith_approx_tid, [e_aa, e_aa2]), (arith_exact_tid, [e_ae])):
        full_task, _ = verify.load_task(tid)
        tasks[tid] = {
            "id": tid,
            "task": full_task,
            "meta": tasks_by_id[tid],
            "baselines": [],
            "submissions": ents,
            "frontier": [e["id"] for e in ents],
            "general_frontier": [ents[0]["id"]],
            "cells": {},
            "significance_frontier": [ents[0]["id"]],
        }
    return {
        "suite": suite,
        "tasks": tasks,
        "families": {},
        "entries": entries,
        "contributors": [],
        "fieldnotes": [],
        "merged_order": list(entries),
        "data_release": {"releases": {}, "assets": 0, "bytes": 0},
    }


def test_leaderboard_exports_include_ranked_axes_tolerances_and_witness():
    board = _make_board()
    rows = site_exports.leaderboard_rows(board)
    by_id = {r["submission_id"]: r for r in rows}

    for sid, e in board["entries"].items():
        row = by_id[sid]
        res = e["receipt"]["resources"]
        for axis in frontier.objectives(res):
            assert axis in row and isinstance(row[axis], (int, float)) and not isinstance(row[axis], bool), (sid, axis)
        assert row["error_target"] is not None, sid
        assert row["witness"] == e["significance"]["witness"]

    assert by_id["exp-arith-approx"]["and_count"] == 204
    assert by_id["exp-arith-approx"]["and_depth"] == 15
    assert by_id["exp-arith-approx"]["tolerance"] == 1
    assert by_id["exp-arith-approx"]["error_target"] == 1
    assert by_id["exp-arith-approx"]["error_kind"] == "output_units"
    assert by_id["exp-arith-exact"]["tolerance"] == 0
    assert by_id["exp-arith-exact"]["error_target"] == 0
    assert by_id["exp-be"]["and_unc_gadgets"] == 5
    assert by_id["exp-be"]["t_per_use_meas_eq"] is not None

    csv_text = site_exports.leaderboard_csv(board)
    reader = csv.DictReader(io.StringIO(csv_text))
    assert set(reader.fieldnames) == set(rows[0].keys())
    parsed = list(reader)
    assert len(parsed) == len(rows)
    json_data = json.loads(site_exports.leaderboard_json(board))
    assert len(json_data["entries"]) == len(rows)


def test_arith_task_page_has_frontier_cells_and_no_dead_circuit_columns():
    board = _make_board()
    approx_tid = board["entries"]["exp-arith-approx"]["task_id"]
    exact_tid = board["entries"]["exp-arith-exact"]["task_id"]

    html_approx = site_pages.arith_task_page(board, approx_tid)
    assert "<h2 id=frontier>Pareto frontier</h2>" in html_approx
    assert "Ancilla budget cells" in html_approx
    assert f"suite/tasks/{approx_tid}.json" in html_approx
    assert "data-filterable" in html_approx
    assert "Filter by method tag:" in html_approx
    assert "Filter by regime:" in html_approx
    assert "Pauli layers" not in html_approx
    assert "2q gates" not in html_approx
    assert "2q depth" not in html_approx
    assert "Error / tol" in html_approx

    html_exact = site_pages.arith_task_page(board, exact_tid)
    assert "<h2 id=frontier>Pareto frontier</h2>" in html_exact
    assert "0 (exact)" in html_exact
    assert ">exact<" in html_exact
