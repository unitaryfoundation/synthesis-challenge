"""Fast site-rendering smoke tests runnable on data-only PRs (issue #644).

Covers home, rules, task, family, entry, and export rendering using real-shaped
receipt dictionaries across all tracks: exact evolution, bound-checked formula,
block encoding, approximate arithmetic, exact arithmetic (tolerance 0), and family.
"""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
for p in (ROOT / "verify", ROOT / "site"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import site_exports  # noqa: E402
import site_pages  # noqa: E402
import verify  # noqa: E402


def _make_board():
    suite = verify.load_suite()
    tasks_by_id = {t["id"]: t for t in suite["tasks"]}
    evo_tid = next(t["id"] for t in suite["tasks"] if t.get("track") == "molecular-evolution" and t.get("check") != "bound")
    bound_tid = next(t["id"] for t in suite["tasks"] if t.get("check") == "bound")
    be_tid = next(t["id"] for t in suite["tasks"] if t.get("track") == "block-encoding")
    arith_approx_tid = next(t["id"] for t in suite["tasks"] if t.get("track") == "arithmetic" and t.get("spec", {}).get("tolerance", 0) > 0)
    arith_exact_tid = next(t["id"] for t in suite["tasks"] if t.get("track") == "arithmetic" and t.get("spec", {}).get("tolerance", 0) == 0)
    raw_family = suite["families"][0]
    family = {
        **raw_family,
        "members": [{**m, "task": verify.load_task(m["task_id"])[0]} for m in raw_family["members"]],
    }
    fid = family["id"]

    entries = {}

    def add(sid, tid, resources, error, *, baseline=False, level="significant_record", tags=(), family_id=None, extra_receipt=None):
        receipt = {
            "passed": True,
            "suite_version": suite["version"],
            "resources": resources,
            "error": error,
            **(extra_receipt or {}),
        }
        e = {
            "id": sid,
            "task_id": tid,
            "family_id": family_id,
            "baseline": baseline,
            "baseline_class": "published_single_paper" if baseline else None,
            "level": level,
            "board_advancing": not baseline,
            "significance": {"is_significant": level == "significant_record", "witness": None, "advances_by": []},
            "badges": [],
            "merge_index": len(entries),
            "merged_at": "2026-12-30T12:00:00Z",
            "builds_on": [],
            "built_on_by": [],
            "first_with_tags": [],
            "envelope": {
                "submission_id": sid,
                "authors": ["@tester"],
                "task_ids": [] if family_id else [f"{tid}@sha256:{'0' * 64}"],
                "family_id": family_id,
                "challenge_version": suite["version"],
                "training_regime": "general",
                "method": {"summary": f"smoke {sid}", "tags": list(tags)},
                "provenance": {"source_repository": "unpublished"},
            },
            "receipt": receipt,
            "note": None,
        }
        entries[sid] = e
        return e

    e_evo = add("smoke-evo", evo_tid,
                {"t_count": 100, "t_depth": 40, "ancillas": 0, "cnot_count": 50, "clifford_count": 80,
                 "total_gates": 230, "two_qubit_count": 50, "two_qubit_depth": 20, "pauli_layers": 10},
                {"epsilon_target": 1e-3, "achieved_error": 5e-4, "numerical_upper_bound": 6e-4})
    e_bound = add("smoke-bound", bound_tid,
                  {"t_count": 10000, "t_depth": 1000, "ancillas": 0, "cnot_count": 5000, "clifford_count": 8000,
                   "total_gates": 23000},
                  {"epsilon_target": 1e-3, "achieved_error": 8e-4, "certified": True},
                  extra_receipt={"certified": {"work": 1000, "terms": 100, "steps": 50}})
    e_be = add("smoke-be", be_tid,
               {"alpha_x_t": 1234.5, "t_count": 100, "t_depth": 20, "logical_qubits": 12, "alpha": 12.345,
                "t_per_use": 100, "qpe_uses": 10, "gradient_t_count": 0, "operations": 500, "expanded_gates": 600,
                "and_gadgets": 10, "and_unc_gadgets": 5},
               {"delta_target": 1e-2, "achieved_error": 5e-3, "certified": True},
               extra_receipt={"block_encoding": {"structure": {"label_bits": 8, "flags": 1, "labels": 9}}})
    e_aa = add("smoke-arith-approx", arith_approx_tid,
               {"and_count": 200, "and_depth": 15, "ancillas": 100},
               {"achieved_error": 1.0, "worst_input": 0, "tolerance": 1, "domain_size": 65536, "checked_inputs": 65536, "certified": True},
               extra_receipt={"arithmetic": {"op_count": 4000, "qubits": 120, "input_bits": 16, "output_bits": 16}})
    e_ae = add("smoke-arith-exact", arith_exact_tid,
               {"and_count": 50, "and_depth": 8, "ancillas": 12},
               {"achieved_error": 0, "worst_input": None, "tolerance": 0, "domain_size": 4096, "checked_inputs": 4096, "certified": True},
               extra_receipt={"arithmetic": {"op_count": 500, "qubits": 48, "input_bits": 12, "output_bits": 12}})

    members = family["members"]
    sizes_map = {}
    member_receipts = {}
    for m in members:
        r = {"t_count": 100 * m["size"], "t_depth": 20 * m["size"], "ancillas": 0,
             "two_qubit_count": 50 * m["size"], "two_qubit_depth": 10 * m["size"]}
        member_receipts[m["label"]] = {"task_id": m["task_id"], "passed": True, "resources": r,
                                       "error": {"epsilon_target": 1e-3, "achieved_error": 5e-4}}
        if m["size"] not in sizes_map:
            sizes_map[m["size"]] = {"size": m["size"], "scored": m["scored"], "resources": r, "members": []}
        sizes_map[m["size"]]["members"].append(m["label"])
    e_fam = add("smoke-family", fid,
                {},
                {"epsilon_target": 1e-3, "achieved_error": 5e-4},
                family_id=fid,
                extra_receipt={"sizes": list(sizes_map.values()), "members": member_receipts})

    tasks = {}
    for tid, ent in ((evo_tid, e_evo), (bound_tid, e_bound), (be_tid, e_be), (arith_approx_tid, e_aa), (arith_exact_tid, e_ae)):
        full_task, _ = verify.load_task(tid)
        tasks[tid] = {
            "id": tid,
            "task": full_task,
            "meta": tasks_by_id[tid],
            "baselines": [],
            "submissions": [ent],
            "frontier": [ent["id"]],
            "general_frontier": [ent["id"]],
            "cells": {0: [ent["id"]]} if not full_task.get("max_ancillas") else {},
            "significance_frontier": [ent["id"]],
        }

    families = {
        fid: {
            "id": fid,
            "family": family,
            "baselines": [],
            "submissions": [e_fam],
            "frontier": [e_fam["id"]],
            "general_frontier": [e_fam["id"]],
            "cells": {},
            "significance_frontier": [e_fam["id"]],
        }
    }

    return {
        "suite": suite,
        "tasks": tasks,
        "families": families,
        "entries": entries,
        "contributors": [],
        "fieldnotes": [],
        "merged_order": list(entries),
        "data_release": {"releases": {}, "assets": 0, "bytes": 0},
    }


@pytest.mark.site_render
def test_site_render_smoke_all_tracks():
    board = _make_board()
    for html in (site_pages.home_page(board), site_pages.rules_page(board)):
        assert "<html" in html.lower() and len(html) > 200
    for tid in board["tasks"]:
        html = site_pages.task_page(board, tid)
        assert "<html" in html.lower() and tid in html
    for fid in board["families"]:
        html = site_pages.family_page(board, fid)
        assert "<html" in html.lower() and fid in html
    for sid in board["entries"]:
        html = site_pages.entry_page(board, sid)
        assert "<html" in html.lower() and sid in html
    lb_json = json.loads(site_exports.leaderboard_json(board))
    assert len(lb_json["entries"]) >= len(board["entries"])
    lb_csv = site_exports.leaderboard_csv(board)
    assert "submission_id" in lb_csv
    stats = json.loads(site_exports.stats_json(board))
    assert isinstance(stats, dict)


@pytest.mark.site_render
def test_smoke_render_receipts_renders_added_entries(tmp_path):
    import smoke_render_receipts
    board = _make_board()
    rdir = tmp_path / "receipts"
    sdir = tmp_path / "submissions"
    rdir.mkdir()
    sdir.mkdir()
    assert smoke_render_receipts.smoke_render_receipts(rdir, sdir) == 0
    for sid, ent in board["entries"].items():
        rcpt = {**ent["receipt"]}
        if ent.get("family_id"):
            rcpt["family_id"] = ent["family_id"]
        elif ent.get("task_id"):
            rcpt["task_id"] = ent["task_id"]
        (rdir / f"{sid}.json").write_text(json.dumps(rcpt), encoding="utf-8")
        ed = sdir / sid
        ed.mkdir()
        (ed / "submission.json").write_text(json.dumps(ent["envelope"]), encoding="utf-8")
    assert smoke_render_receipts.smoke_render_receipts(rdir, sdir) == 0
