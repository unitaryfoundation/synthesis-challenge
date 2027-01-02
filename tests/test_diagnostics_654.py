"""Regression tests for diagnostics, cap pressure, and bound tightness fixes (issue #654)."""

import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
for p in (ROOT / "verify", ROOT / "site", ROOT / "research", ROOT / "calibration"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import audit_reordering_depth  # noqa: E402
import bound_tightness  # noqa: E402
import site_data  # noqa: E402
import site_pages  # noqa: E402


def test_audit_reordering_depth_cli_help_and_load_board(monkeypatch):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "research" / "audit_reordering_depth.py"), "--help"],
        check=True, capture_output=True, text=True,
    )
    assert "--check" in proc.stdout

    called = {}

    def fake_load_board(*, cache_dir=None):
        called["cache_dir"] = cache_dir
        return {"tasks": {}}

    monkeypatch.setattr(site_data, "load_board", fake_load_board)
    sentinel = pathlib.Path("/tmp/fake-memo")
    assert audit_reordering_depth._load_board_from_repo(cache_dir=sentinel) == {"tasks": {}}
    assert called["cache_dir"] == sentinel


def test_step_cliff_notes_keys_match_real_tasks():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    task_ids = {t["id"] for t in suite["tasks"]}
    for key in site_pages.STEP_CLIFF_NOTES:
        assert key in task_ids, f"Dead STEP_CLIFF_NOTES key: {key}"


def test_cap_headroom_covers_be_and_arithmetic_receipts():
    be_tb = {
        "task": {"id": "block-encoding.test", "max_qubits": 100, "max_operations": 1000, "max_label_bits": 20},
        "baselines": [],
        "submissions": [{
            "id": "be-1",
            "receipt": {
                "passed": True,
                "resources": {"logical_qubits": 80, "operations": 500, "expanded_gates": 700},
                "block_encoding": {"structure": {"label_bits": 18}},
            },
        }],
        "frontier": ["be-1"],
    }
    be_info = site_pages.task_cap_headroom(be_tb)
    assert set(be_info["frontier_peak"]) == {"qubits", "operations", "label_bits"}
    assert be_info["max_utilization"] == 0.9

    arith_tb = {
        "task": {"id": "arithmetic.test", "max_ops": 50000, "max_qubits": 256},
        "baselines": [],
        "submissions": [{
            "id": "ar-1",
            "receipt": {
                "passed": True,
                "resources": {"and_count": 204, "and_depth": 15, "ancillas": 172},
                "arithmetic": {"op_count": 46533, "qubits": 204, "input_bits": 16, "output_bits": 16},
            },
        }],
        "frontier": ["ar-1"],
    }
    ar_info = site_pages.task_cap_headroom(arith_tb)
    assert set(ar_info["frontier_peak"]) == {"ops", "qubits"}
    assert ar_info["max_utilization"] == round(46533 / 50000, 4)


def test_zero_ancilla_cap_is_design_note_not_exclusion():
    """A zero ancilla cap is stated as what it rules out, not listed as a cap-driven method exclusion."""
    tb = {
        "task": {"id": "nmr-evolution.test", "max_ancillas": 0, "max_gates": 100},
        "baselines": [],
        "submissions": [],
        "frontier": [],
    }
    info = site_pages.task_cap_headroom(tb)
    assert info["exclusions"] == []
    assert info["design_notes"]


def test_bound_tightness_marks_mixed_rows_channel_check_and_pins_certified_sha():
    report = bound_tightness.build_report()
    assert report["certified_py_sha256"] == bound_tightness.certified_sha256()
    mixed_rows = [t for t in report["tasks"] if t["task_id"].endswith("-mixed")]
    assert mixed_rows
    for row in mixed_rows:
        assert row["ratio_status"] == "channel_check"
        assert row["bound_over_exact_ratio"] is None
        assert "exact_vs_bound_ratio" not in row
        assert "max_expansion_order" not in row
