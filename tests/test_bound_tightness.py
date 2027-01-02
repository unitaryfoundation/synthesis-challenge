"""calibration/bound_tightness.py and the "Bound quality" section it feeds (#523, #654)."""

import json
import pathlib
import sys

import numpy as np
import pytest
from scipy.linalg import expm

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "calibration"))
sys.path.insert(0, str(ROOT / "site"))
sys.path.insert(0, str(ROOT / "verify"))

import bound_tightness  # noqa: E402
import certified  # noqa: E402
import site_pages  # noqa: E402

UNMEASURED = set(bound_tightness.MEASURED_KEYS) | {"ratio_status"}


def _fixed(report):
    """What the suite alone determines: every row without its measurements."""
    return [{k: v for k, v in t.items() if k not in UNMEASURED} for t in report["tasks"]]


def test_bound_tightness_json_lists_every_bound_task_as_the_generator_does():
    """The committed file has a row per bound task, with the fields the suite and the baselines determine.

    The measurements are left out: a change to verify/certified.py or to a task makes them stale, which
    `calibration/bound_tightness.py --check` reports, and the weekly refresh takes them again.
    """
    current = json.loads((ROOT / "calibration" / "bound_tightness.json").read_text(encoding="utf-8"))
    assert _fixed(current) == _fixed(bound_tightness.build_report())


def test_mixed_rows_are_channel_checks_and_others_carry_no_copied_ratio():
    current = json.loads((ROOT / "calibration" / "bound_tightness.json").read_text(encoding="utf-8"))
    for row in current["tasks"]:
        assert "exact_vs_bound_ratio" not in row and "reference_note" not in row
        if row["task_id"].endswith("-mixed"):
            assert row["ratio_status"] == "channel_check" and row["bound_over_exact_ratio"] is None
        elif row["bound_over_exact_ratio"] is not None:
            assert row["ratio_status"] == "measured"
            assert row["bound_over_exact_ratio"]["min"] <= row["bound_over_exact_ratio"]["max"]
            assert row["small_instance"]["qubits"] <= 10


def test_check_names_the_measure_command_when_a_measurement_is_stale(monkeypatch, tmp_path):
    suite = json.loads(bound_tightness.SUITE_PATH.read_text(encoding="utf-8"))
    out = tmp_path / "bound_tightness.json"
    monkeypatch.setattr(bound_tightness, "OUT_PATH", out)
    report = bound_tightness.build_report(suite, stored={})
    out.write_text(bound_tightness.dumps(report), encoding="utf-8")
    code, message = bound_tightness.check(suite)
    assert code == 1 and "calibration/bound_tightness.py --measure" in message


def test_check_names_the_write_command_when_the_file_is_out_of_date(monkeypatch, tmp_path):
    suite = json.loads(bound_tightness.SUITE_PATH.read_text(encoding="utf-8"))
    out = tmp_path / "bound_tightness.json"
    monkeypatch.setattr(bound_tightness, "OUT_PATH", out)
    fake = {k: "x" for k in bound_tightness.MEASURED_KEYS} | {"bound_over_exact_ratio": None}
    monkeypatch.setattr(bound_tightness, "inputs_sha256", lambda tid, sid: "x")
    stored = {t["id"]: fake for t in bound_tightness.bound_tasks(suite)}
    report = bound_tightness.build_report(suite, stored)
    out.write_text(bound_tightness.dumps(report), encoding="utf-8")
    assert bound_tightness.check(suite)[0] == 0
    report["tasks"][0]["max_terms"] = -1
    out.write_text(bound_tightness.dumps(report), encoding="utf-8")
    code, message = bound_tightness.check(suite)
    assert code == 1 and "calibration/bound_tightness.py --write" in message


def test_measure_orders_stops_at_the_first_order_over_the_cap(monkeypatch):
    text = certified.dumps("x.task", certified.Formula(3, 4, [[(1, 0, 0.1, "")], [(0, 1, 0.2, "")]]))

    def certify(formula, task):
        if formula.order > 6:
            raise certified.WorkCap("over")
        return {"work": 10 * formula.order}

    monkeypatch.setattr(certified, "certify", certify)
    assert bound_tightness.measure_orders({}, text) == ({"4": 40, "5": 50, "6": 60, "7": "over the cap"}, 6)


def test_dense_step_is_the_product_of_pauli_exponentials():
    X, Y, Z, I2 = (np.array(m, dtype=complex) for m in ([[0, 1], [1, 0]], [[0, -1j], [1j, 0]], [[1, 0], [0, -1]],
                                                          [[1, 0], [0, 1]]))
    # qubit q is bit q of the index: qubit 0 is the last factor of the Kronecker product
    terms = [(0b01, 0b01, 0.3, ""), (0b10, 0b00, -0.7, ""), (0b00, 0b11, 0.2, "")]  # Y_0, X_1, Z_0 Z_1
    mats = [np.kron(I2, Y), np.kron(X, I2), np.kron(Z, Z)]
    expected = np.eye(4, dtype=complex)
    for (_, _, c, _), m in zip(terms, mats):
        expected = expm(-1j * c * m) @ expected
    assert np.allclose(bound_tightness._dense_step(2, [terms[:2], terms[2:]]), expected)
    H = {(x, z): c for x, z, c, _ in terms}
    assert np.allclose(bound_tightness._dense_h(2, H), sum(c * m for (_, _, c, _), m in zip(terms, mats)))


def test_fewest_finds_the_first_step_count():
    assert bound_tightness._fewest(lambda r: r >= 37) == 37
    assert bound_tightness._fewest(lambda r: True) == 1


@pytest.mark.parametrize("model", ["heisenberg_chain", "tfim_grid", "hubbard_kagome_open"])
def test_small_instances_fit_a_dense_check(model):
    suite = json.loads(bound_tightness.SUITE_PATH.read_text(encoding="utf-8"))
    task = next(t for t in bound_tightness.bound_tasks(suite) if t["model"] == model)
    what, terms = bound_tightness.small_instance(bound_tightness.load_task(task["id"], suite))
    assert what and 4 <= len(terms[0][0]) <= 10


def _row(**kw):
    return {"task_id": "x.bound", "patch_windows": {"shape": "chain", "width": 8}, "ratio_status": "measured",
            "reference_formula": "submissions/baseline-x/", "measured_on": "2027-01-02",
            "max_expansion_order_at_work_cap": 7,
            "bound_over_exact_ratio": {"min": 8.66, "max": 23.93},
            "small_instance": {"lattice": "open chain of 10 qubits", "at_exact_steps": {"steps": 3},
                               "at_bound_steps": {"steps": 6}}, **kw}


def test_bound_quality_html_renders_the_measurements(tmp_path):
    path = tmp_path / "bound_tightness.json"
    path.write_text(json.dumps({"tasks": [_row(), _row(task_id="x.mixed", ratio_status="channel_check",
                                                       bound_over_exact_ratio=None, small_instance=None,
                                                       max_expansion_order_at_work_cap=None)]}))
    assert site_pages.bound_quality_html({"id": "x", "check": "exact"}, path) == ""
    html = site_pages.bound_quality_html({"id": "x.bound", "check": "bound"}, path)
    assert "8.66 to 23.93 times" in html and "open chain of 10 qubits" in html and "at 3 and 6 steps" in html
    assert "<dd>7 within max_work, for <a" in html and "submissions/baseline-x/" in html and "2027-01-02" in html
    assert "<section" not in html
    mixed = site_pages.bound_quality_html({"id": "x.mixed", "check": "bound"}, path)
    assert "channel check" in mixed and "not measured" in mixed
    missing = site_pages.bound_quality_html({"id": "x.none", "check": "bound"}, path)
    assert "Missing calibration" in missing and "<section" not in missing


def test_every_bound_task_page_has_a_bound_quality_row():
    suite = json.loads(bound_tightness.SUITE_PATH.read_text(encoding="utf-8"))
    for t in bound_tightness.bound_tasks(suite):
        assert "Missing calibration" not in site_pages.bound_quality_html(t)
