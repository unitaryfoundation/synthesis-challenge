"""The t = 14 Schwinger spike: its task, its sixth-order schedule, its sums, and the rows it stored."""

import math
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import build_suite  # noqa: E402
import schwinger_t14 as spike  # noqa: E402
from verify import certified  # noqa: E402

LIMIT = 0.98e-3


def test_task_is_the_committed_one_at_t_14():
    tk, short = spike.task(), spike.load(spike.SHORT)
    assert tk["t"] == 14.0 and tk["id"] == "lattice-evolution.schwinger-truncated-100q-t14-eps1e-3"
    assert tk["terms"] == short["terms"] and tk["max_work"] == short["max_work"] == 60_000_000
    assert [[p, float(c)] for p, c in build_suite.schwinger_truncated(50)] == tk["terms"]
    assert tk["lambda1_t"] == pytest.approx(short["lambda1_t"] * 14 / 0.38, rel=1e-6)
    assert short["t"] == 0.38  # the committed task is not changed by task()


def test_s6_schedule_is_symmetric_and_spends_the_time_once_a_group():
    seq = spike.s6_schedule(3, 0.7)
    assert [k for k, _ in seq] == [k for k, _ in reversed(seq)]
    assert [t for _, t in seq] == pytest.approx([t for _, t in reversed(seq)])
    for k in range(3):
        assert math.fsum(t for g, t in seq if g == k) == pytest.approx(0.7)
    assert len(seq) == 5 * (len(spike.baselines.suzuki_schedule(3, 0.7, 1, 4)) - 1) + 1


def small_task():
    return {"id": "x", "model": "schwinger_truncated", "target_qubits": 8, "t": 1.0, "epsilon": 1e-3,
            "max_work": 10 ** 7, "max_terms": 20000, "terms": [[p, float(c)] for p, c in build_suite.schwinger_truncated(4)]}


def test_y4_schedule_is_three_second_order_blocks():
    seq = spike.y4_schedule(3, 0.7)
    assert len(seq) == 13 and [k for k, _ in seq] == [k for k, _ in reversed(seq)]
    for k in range(3):
        assert math.fsum(t for g, t in seq if g == k) == pytest.approx(0.7)


@pytest.mark.parametrize("order,vanishing", [(4, 4), ("y4", 4), ("s6", 6)])
def test_low_rows_vanish_up_to_the_formulas_order(order, vanishing):
    _, rows, _ = spike.rows_of(small_task(), order, 0, 7, 10 ** 8)
    assert max(abs(r) for r in rows[1:vanishing]) < 1e-9 * abs(rows[vanishing])


def test_work_does_not_depend_on_the_time_and_rows_scale():
    a, b = small_task(), dict(small_task(), t=14.0)
    _, ra, wa = spike.rows_of(a, 4, 1, 4, 10 ** 8)
    _, rb, wb = spike.rows_of(b, 4, 1, 4, 10 ** 8)
    assert wa == wb and rb[4] == pytest.approx(ra[4] * 14.0 ** 5)


def test_fewest_steps_is_the_first_that_fits():
    rows = [0.0, 0.0, 0.0, 0.0, 3.0e4]
    n = spike.fewest_steps(rows, 1e-3)
    assert spike.bound_at(rows, n) <= 1e-3 < spike.bound_at(rows, n - 1)


def test_slack_total_is_steps_times_the_sum_over_words():
    f = certified.Formula(7, 4, [[(0, 1, 0.1, "HTH"), (0, 2, 0.1, "T")], [(1, 0, 0.2, "")]])
    want = 7 * (3 * certified.WORD_SLACK + 8 * certified.U * 4)
    assert spike.slack_total(f) == pytest.approx(want, rel=1e-12)


def test_measure_reads_the_verifier_and_refuses_nothing_it_passes():
    tk = small_task()
    f = spike.formula(tk, 4, 0, 6, 1e-6, spike.baselines.GridSynth())
    row = spike.measure(tk, f, {"order": 4, "grouping": spike.GROUPING, "middle": 0, "steps": 6, "rotation_precision": 1e-6})
    cert = certified.certify(f, tk)
    assert row["certified"] == cert["certified_error"] and row["work"] == cert["work"]
    assert row["t_count"] == certified.resources(f, 8)["t_count"] and row["step_share"] == pytest.approx(1 / 6)
    assert row["passed"] == (cert["certified_error"] <= LIMIT)
    assert row["slack"] == pytest.approx(spike.slack_total(f)) and row["bytes"] == len(certified.dumps("x", f))


def test_stored_rows_are_one_line_each_and_the_tuned_ones_are_coherent():
    rows = spike.stored()
    assert rows and all(isinstance(r["kind"], str) for r in rows)
    for r in rows:
        if r["kind"].startswith(("tune-", "fixed-")):
            assert r["passed"] == (r["certified"] <= LIMIT) and r["t"] == 14.0 and r["work"] <= r.get("max_work", 60_000_000)
            assert r["certified"] == pytest.approx(r["formula_bound"] + r["words"], rel=1e-9)
            assert r["t_count"] % r["steps"] == 0 and r["rotations"] % r["steps"] == 0
            assert r["slack_over_eps"] == pytest.approx(r["slack"] / 1e-3)
