"""Tests for the unranked general-method frontier alongside the overall frontier (#521)."""

import json
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "site"))

import site_data  # noqa: E402
import site_exports  # noqa: E402
import site_pages  # noqa: E402


def _entry(sid, *, task_id="t1", baseline=False, regime=None, t_count=100, t_depth=20, ancillas=0, level="valid"):
    return {
        "id": sid,
        "task_id": task_id,
        "family_id": None,
        "baseline": baseline,
        "level": level,
        "board_advancing": False,
        "badges": [],
        "builds_on": [],
        "built_on_by": [],
        "first_with_tags": [],
        "merge_index": 0,
        "merged_at": "2026-12-29T00:00:00Z",
        "envelope": {
            "authors": ["@tester"],
            "method": {"tags": []},
            **({"training_regime": regime} if regime is not None else {}),
            "provenance": {"source_repository": "unpublished"},
        },
        "receipt": {
            "passed": True,
            "resources": {
                "t_count": t_count,
                "t_depth": t_depth,
                "ancillas": ancillas,
                "cnot_count": 0,
                "clifford_count": 0,
                "total_gates": t_count,
                "two_qubit_count": 0,
                "two_qubit_depth": 0,
                "pauli_layers": 0,
            },
            "error": {"achieved_error": 1e-4, "numerical_upper_bound": 1e-4},
        },
    }


def _board(entries, frontier_ids, general_frontier_ids, *, tid="t1"):
    by_id = {e["id"]: e for e in entries}
    tb = {
        "id": tid,
        "task": {"id": tid, "role": "scored", "track": "small-exact", "max_ancillas": 2},
        "baselines": [e for e in entries if e["baseline"]],
        "submissions": [e for e in entries if not e["baseline"]],
        "frontier": frontier_ids,
        "general_frontier": general_frontier_ids,
        "cells": {0: frontier_ids},
        "significance_frontier": frontier_ids,
    }
    return {
        "suite": {"version": "0.17.0", "status": "draft", "significance_bar": "0.05"},
        "tasks": {tid: tb},
        "families": {},
        "entries": by_id,
        "merged_order": [e["id"] for e in entries if not e["baseline"]],
        "contributors": [],
    }


def test_general_frontier_differs_from_overall():
    base = _entry("base", baseline=True, t_count=200, t_depth=40, level="record")
    gen = _entry("gen", regime="general", t_count=150, t_depth=30, level="valid")
    inst = _entry("inst", regime="instance_specific", t_count=100, t_depth=20, level="record")
    board = _board([base, gen, inst], frontier_ids=["inst"], general_frontier_ids=["gen"])

    data = json.loads(site_exports.leaderboard_json(board))
    assert data["general_frontiers"]["t1"] == ["gen"]
    rows = {r["submission_id"]: r for r in data["entries"]}
    assert rows["inst"]["on_frontier"] is True
    assert rows["inst"]["on_general_frontier"] is False
    assert rows["gen"]["on_frontier"] is False
    assert rows["gen"]["on_general_frontier"] is True
    assert rows["base"]["on_general_frontier"] is False

    html = site_pages.general_frontier_section(board["tasks"]["t1"], board["entries"], ("t_count", "t_depth", "ancillas"))
    assert "General-method frontier" in html
    assert "unranked" in html
    assert "self-reported" in html
    assert "gen" in html
    assert "Coincides" not in html


def test_general_frontier_coincides_with_overall():
    base = _entry("base", baseline=True, t_count=200, t_depth=40, level="valid")
    gen = _entry("gen", regime="general", t_count=120, t_depth=25, level="record")
    board = _board([base, gen], frontier_ids=["gen"], general_frontier_ids=["gen"])

    data = json.loads(site_exports.leaderboard_json(board))
    assert data["general_frontiers"]["t1"] == ["gen"]
    rows = {r["submission_id"]: r for r in data["entries"]}
    assert rows["gen"]["on_frontier"] is True
    assert rows["gen"]["on_general_frontier"] is True

    html = site_pages.general_frontier_section(board["tasks"]["t1"], board["entries"], ("t_count", "t_depth", "ancillas"))
    assert "Coincides with the overall Pareto frontier above." in html
    assert "unranked" in html


def test_a_baseline_declaring_instance_specific_is_left_out_of_the_general_view():
    """#657: a baseline counts as general unless it declares `instance_specific`; one that declares nothing counts."""
    fitted = _entry("fitted-base", baseline=True, regime="instance_specific", t_count=50, t_depth=10)
    plain = _entry("plain-base", baseline=True, t_count=200, t_depth=40)
    assert not site_data.counts_as_general(fitted)
    assert site_data.counts_as_general(plain)
    assert site_data.counts_as_general(_entry("gen", regime="general"))
    assert not site_data.counts_as_general(_entry("unset"))
    board = _board([fitted, plain], frontier_ids=["fitted-base"], general_frontier_ids=["plain-base"])
    cheapest = site_data.cheapest_reference(board["tasks"]["t1"], ("t_count", "t_depth", "ancillas"))
    assert {e["id"] for e in cheapest.values()} == {"plain-base"}
