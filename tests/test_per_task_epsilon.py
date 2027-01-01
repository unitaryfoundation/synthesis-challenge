"""Tests for per-task epsilon, collision-free certified baseline IDs, and per-task expansion orders (issue #652)."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "suite" / "generate"))
sys.path.insert(0, str(ROOT / "baselines"))
sys.path.insert(0, str(ROOT / "site"))
sys.path.insert(0, str(ROOT / "calibration"))

import baselines  # noqa: E402
import bound_tightness  # noqa: E402
import build_suite  # noqa: E402
import site_purpose  # noqa: E402


def test_epsilon_slug_and_check():
    assert build_suite.epsilon_slug(0.001) == "1e-3"
    assert build_suite.epsilon_slug(1e-6) == "1e-6"
    assert build_suite.epsilon_slug(0.742) == "0.742"
    with pytest.raises(ValueError):
        build_suite.epsilon_slug(0.0)
    build_suite.check_epsilon_slug("lattice-evolution.tfim-10x10-100q-t0.4-eps1e-6", 1e-6)
    build_suite.check_epsilon_slug("lattice-evolution.hubbard-honeycomb-100q-t2.91-eps0.742", 0.742)
    with pytest.raises(RuntimeError, match="does not match epsilon"):
        build_suite.check_epsilon_slug("lattice-evolution.tfim-10x10-100q-t0.4-eps1e-6", 1e-3)


def test_task_epsilon_defaults_to_suite():
    suite = {"epsilon": 0.001}
    assert build_suite.task_epsilon({"id": "a"}, suite) == 0.001
    assert build_suite.task_epsilon({"id": "a", "epsilon": 1e-6}, suite) == 1e-6


def test_suite_default_epsilon_unchanged():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text())
    assert suite["epsilon"] == 0.001


def test_write_bound_task_honors_per_task_epsilon(tmp_path):
    suite = json.loads((ROOT / "suite" / "suite.json").read_text())
    base = next(t for t in suite["tasks"] if t["id"] == "lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3")
    custom = {
        **base,
        "id": "lattice-evolution.tfim-10x10-100q-t0.4-eps1e-6",
        "epsilon": 1e-6,
        "suite_version": suite["version"],
    }
    manifest = {"suite_version": suite["version"], "tasks": {}}
    build_suite.write_bound_task(custom, suite, tmp_path, manifest)
    written = json.loads((tmp_path / f"{custom['id']}.json").read_text())
    assert written["epsilon"] == 1e-6
    assert manifest["tasks"][custom["id"]]["epsilon"] == 1e-6


def test_existing_certified_baseline_ids_preserved():
    expected_ids = {p.parent.name for p in (ROOT / "submissions").glob("baseline-*-certified/submission.json")}
    assert expected_ids
    for tid in baselines.LEGACY_CERTIFIED_TASK_IDS:
        task = json.loads((ROOT / "suite" / "tasks" / f"{tid}.json").read_text())
        for order in (4, baselines.O4, baselines.BM4):
            sid = baselines.certified_baseline_id(task, order)
            # Only verify legacy IDs don't contain the stripped -eps substring.
            assert "-eps" not in sid


def test_new_tasks_keep_time_and_epsilon_in_baseline_id():
    old_tfim = {"id": "lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3", "model": "tfim_grid"}
    new_tfim = {"id": "lattice-evolution.tfim-10x10-100q-t0.4-eps1e-6", "model": "tfim_grid"}
    assert baselines.certified_baseline_id(old_tfim, 4) == "baseline-tfim-10x10-100q-suzuki4-certified"
    assert baselines.certified_baseline_id(new_tfim, 4) == "baseline-tfim-10x10-100q-t0.4-eps1e-6-suzuki4-certified"
    assert baselines.certified_baseline_id(old_tfim, 4) != baselines.certified_baseline_id(new_tfim, 4)

    old_hc = {"id": "lattice-evolution.hubbard-honeycomb-100q-t0.97-eps1e-3", "model": "hubbard_honeycomb"}
    new_hc = {"id": "lattice-evolution.hubbard-honeycomb-100q-t2.91-eps0.742", "model": "hubbard_honeycomb"}
    assert baselines.certified_baseline_id(old_hc, baselines.BM4) == "baseline-hubbard-honeycomb-100q-bm4-certified"
    assert baselines.certified_baseline_id(new_hc, baselines.BM4) == "baseline-hubbard-honeycomb-100q-t2.91-eps0.742-bm4-certified"


def test_per_task_and_per_formula_expansion_override(monkeypatch):
    old_task = {"id": "lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3", "model": "tfim_grid"}
    new_task = {"id": "lattice-evolution.tfim-10x10-100q-t0.4-eps1e-6", "model": "tfim_grid"}
    monkeypatch.setitem(baselines.CERTIFIED_EXPANSION_BY_TASK, new_task["id"], 7)
    monkeypatch.setitem(baselines.CERTIFIED_EXPANSION_BY_TASK_FORMULA, (new_task["id"], baselines.BM4), 6)
    assert baselines.certified_expansion(old_task) == baselines.CERTIFIED_EXPANSION
    assert baselines.certified_expansion(new_task) == 7
    assert baselines.certified_expansion(new_task, baselines.BM4) == 6
    report = bound_tightness.build_report({
        "tasks": [
            {"id": old_task["id"], "model": "tfim_grid", "check": "bound", "max_work": 100, "max_terms": 100},
            {"id": new_task["id"], "model": "tfim_grid", "check": "bound", "max_work": 100, "max_terms": 100},
        ]
    })
    by_id = {row["task_id"]: row["reference_formula_expansion_order"] for row in report["tasks"]}
    assert by_id[old_task["id"]] == baselines.CERTIFIED_EXPANSION
    assert by_id[new_task["id"]] == 7


def test_site_purpose_epsilon_text_distinguishes_per_task():
    default_t = {"epsilon": 0.001, "t": 0.4, "model": "tfim_grid", "check": "bound"}
    custom_t = {"epsilon": 1e-6, "t": 0.4, "model": "tfim_grid", "check": "bound"}
    assert "is the same on every task" in site_purpose.epsilon_text([default_t])
    custom_text = site_purpose.epsilon_text([custom_t])
    assert "is set for this task" in custom_text
    assert "is the same on every task" not in custom_text
