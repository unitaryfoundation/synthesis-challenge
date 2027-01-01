"""Tests for cap-pressure and method-exclusion reporting on task pages and stats.json (#529)."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "site"))

import site_exports  # noqa: E402
import site_pages  # noqa: E402


def _mock_board():
    n2_task = {
        "id": "chem.n2-4q-t1.0-eps1e-3",
        "max_gates": 2000,
        "max_dense_ops": [1200, 900, 680],
        "max_ancillas": 2,
        "role": "scored",
    }
    n2_entry = {
        "id": "n2-frontier",
        "task_id": n2_task["id"],
        "baseline": False,
        "level": "record",
        "envelope": {"authors": ["@alice"], "method": {"name": "demo", "tags": []}},
        "receipt": {
            "passed": True,
            "resources": {"t_count": 100, "t_depth": 40, "ancillas": 2, "total_gates": 1800, "dense_ops": 600},
            "error": {"achieved_error": 1e-4, "epsilon_target": 1e-3},
        },
    }
    bound_task = {
        "id": "lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3",
        "max_terms": 1000,
        "max_work": 60_000_000,
        "max_ancillas": 0,
        "role": "scored",
    }
    bound_entry = {
        "id": "schwinger-base",
        "task_id": bound_task["id"],
        "baseline": True,
        "level": "record",
        "envelope": {"authors": ["@alice"], "method": {"name": "demo", "tags": []}},
        "receipt": {
            "passed": True,
            "resources": {"t_count": 5000, "t_depth": 500, "ancillas": 0, "terms": 400, "steps": 2, "rotations": 800},
            "error": {"achieved_error": 1e-4, "epsilon_target": 1e-3, "certified": True},
            "bound_work": 30_000_000,
        },
    }
    return {
        "suite": {"version": "0.17.0", "status": "draft", "significance_bar": "0.05", "max_total_qubits": 12},
        "tasks": {
            n2_task["id"]: {"task": n2_task, "baselines": [], "submissions": [n2_entry], "frontier": ["n2-frontier"]},
            bound_task["id"]: {"task": bound_task, "baselines": [bound_entry], "submissions": [], "frontier": ["schwinger-base"]},
        },
        "families": {},
        "entries": {"n2-frontier": n2_entry, "schwinger-base": bound_entry},
        "merged_order": ["n2-frontier"],
        "data_release": {},
    }


def test_cap_pressure_report_computes_per_ancilla_and_bound_caps():
    board = _mock_board()
    report = site_pages.cap_pressure_report(board)
    n2 = report["tasks"]["chem.n2-4q-t1.0-eps1e-3"]
    assert n2["frontier_peak"]["gates"] == {"used": 1800, "cap": 2000, "headroom": 200, "utilization": 0.9}
    assert n2["frontier_peak"]["dense_ops"] == {"used": 600, "cap": 680, "headroom": 80, "utilization": 0.8824}
    assert n2["near_binding"] is True
    assert any("1,406" in x for x in n2["exclusions"])

    schw = report["tasks"]["lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3"]
    assert schw["frontier_peak"]["terms"] == {"used": 400, "cap": 1000, "headroom": 600, "utilization": 0.4}
    assert schw["frontier_peak"]["work"] == {"used": 30_000_000, "cap": 60_000_000, "headroom": 30_000_000, "utilization": 0.5}
    assert schw["near_binding"] is False
    assert any("Ancilla cap is 0:" in x for x in schw["design_notes"])
    assert any("order 4" in x for x in schw["exclusions"])

    assert report["near_binding_tasks"] == ["chem.n2-4q-t1.0-eps1e-3"]
    assert set(report["method_exclusion_tasks"]) == set(board["tasks"])


def test_documented_cap_exclusions_match_real_tasks():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    task_ids = [t["id"] for t in suite["tasks"]]
    for needle, _ in site_pages.DOCUMENTED_CAP_EXCLUSIONS:
        assert any(needle in tid.lower() for tid in task_ids), f"dead exclusion key: {needle}"
    t14_tb = {"task": next(t for t in suite["tasks"] if t["id"].endswith("schwinger-truncated-100q-t14-eps1e-3")),
              "baselines": [], "submissions": [], "frontier": []}
    assert not any("order 4" in x for x in site_pages.task_cap_headroom(t14_tb)["exclusions"])


def test_bound_task_ancilla_text_matches_suite():
    import site_problems
    import site_purpose

    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    bound_tasks = [t for t in suite["tasks"] if t.get("check") == "bound"]
    assert bound_tasks
    for entry in bound_tasks:
        task = json.loads((ROOT / "suite" / "tasks" / f"{entry['id']}.json").read_text(encoding="utf-8"))
        anc = task["max_ancillas"]
        lim = site_problems.limits([task], suite.get("max_total_qubits", 12))
        ask_text = site_problems.ask([task])
        var = site_purpose.variant_text([task], None)
        if anc == 0:
            assert "No ancillas." in lim
            assert "as few ancillas" not in ask_text
            assert "With no ancillas" in var
        else:
            assert f"At most {anc} ancilla" in lim
            assert "No ancillas" not in lim
            assert "as few ancillas" in ask_text
            assert f"Up to {anc} ancilla" in var
            assert "With no ancillas" not in var


def test_cap_pressure_reads_real_verifier_receipt():
    import time
    sys.path.insert(0, str(ROOT / "verify"))
    import certified
    import verify

    task = {
        "id": "lattice-evolution.tiny-bound-test",
        "track": "lattice-evolution",
        "role": "scored",
        "check": "bound",
        "target_qubits": 2,
        "t": 0.5,
        "epsilon": 0.5,
        "max_terms": 100,
        "max_work": 1_000_000,
        "max_ancillas": 0,
        "terms": [["ZZ", 0.5], ["XI", 0.5]],
    }
    formula = certified.Formula(1, 2, [[(0, 3, 0.25, "T"), (1, 0, 0.25, "T")]])
    receipt = verify._certified_receipt(
        formula, task, {"version": "0.18.0"}, time.perf_counter(),
        submission_id="tiny-bound-entry", task_digest="0" * 64,
        manifest_sha256="0" * 64, artifact_sha256="0" * 64,
    )
    assert receipt["passed"] is True
    assert "bound_work" in receipt
    assert receipt["resources"]["terms"] == 2
    tb = {
        "task": task,
        "baselines": [],
        "submissions": [{"id": "tiny-bound-entry", "receipt": receipt}],
        "frontier": ["tiny-bound-entry"],
    }
    info = site_pages.task_cap_headroom(tb)
    assert info["frontier_peak"]["terms"]["used"] == 2
    assert info["frontier_peak"]["terms"]["cap"] == 100
    assert info["frontier_peak"]["work"]["used"] == receipt["bound_work"]
    assert info["frontier_peak"]["work"]["cap"] == 1_000_000
    html = site_pages.cap_headroom_html(tb)
    assert "Terms" in html and "Bound work" in html


def test_cap_headroom_html_renders_table_and_warnings():
    board = _mock_board()
    html = site_pages.cap_headroom_html(board["tasks"]["chem.n2-4q-t1.0-eps1e-3"])
    assert "Cap headroom" in html
    assert "Gates" in html and "Dense ops" in html
    assert "90.0%" in html
    assert "Near-binding cap" in html
    assert "Method exclusions from caps" in html


def test_stats_json_exports_cap_pressure():
    board = _mock_board()
    stats = json.loads(site_exports.stats_json(board))
    assert "cap_pressure" in stats
    assert stats["cap_pressure"]["near_binding_tasks"] == ["chem.n2-4q-t1.0-eps1e-3"]
    assert "tasks" in stats["cap_pressure"]
