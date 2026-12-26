"""spikes/star_track.py: the STAR cost model, the re-reading of runs, qDRIFT's count and the criteria."""

import math
import pathlib
import random
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import star_track as s  # noqa: E402


def test_reduction_is_the_distance_to_a_clifford_angle():
    assert np.allclose(s.reduce([0.01, math.pi / 4 + 0.01, -math.pi / 4 - 0.01, math.pi / 8, 3 * math.pi / 8]),
                       [0.01, 0.01, 0.01, math.pi / 8, math.pi / 8])


def test_model_reproduces_the_digitized_points():
    th, alpha, clk = s.FIG12[:, 0], s.FIG12[:, 1], s.FIG12[:, 2]
    assert np.allclose(s.p_l(th), alpha * th * s.P_PH, rtol=1e-9)
    assert np.allclose(s.clocks(th), clk, rtol=1e-9)
    # held flat past the last point, and at the first alpha below the first
    assert math.isclose(float(s.p_l(0.3)), float(s.p_l(0.1)))
    assert math.isclose(float(s.p_l(1e-9)), 0.0820 * 1e-9 * s.P_PH)


def test_costs_count_t_gates_cliffords_and_angles():
    c = s.costs([math.pi / 8, math.pi / 4, 0.0, 0.01, 0.02], [3, 1, 1, 2, 1])
    assert c["n_t"] == 3 and c["n_rot"] == 6
    assert math.isclose(c["angle_sum"], 0.04)
    assert math.isclose(c["M1"]["P"], s.ALPHA_MAX * 0.04 * s.P_PH + 3 * s.P_M)
    assert math.isclose(c["M3"]["P"], 2 * float(s.p_l(0.01)) + float(s.p_l(0.02)) + 3 * s.P_M)
    assert math.isclose(c["M3"]["K"], c["M3"]["C"] * math.exp(4 * c["M3"]["P"]))


def test_low_angle_of_a_rotation_and_of_a_clifford():
    for phi in (0.003, -0.4, 1.0, 2.5):
        U = s.p304.rz(phi)
        assert math.isclose(s.low_angle(U), float(s.reduce(phi / 2)), abs_tol=1e-9)
    assert s.low_angle(s.p304.word_matrix(["H", "S", "H"])) < 1e-7


def test_low_angle_is_at_most_the_rewritten_angles():
    rng = random.Random(7)
    for _ in range(40):
        names = [rng.choice(["H", "S", "T", "Tdg"]) for _ in range(rng.randint(1, 30))]
        U = s.p304.word_matrix(names)
        gates = s.p304.rewrite_run(U, 0, 0.0)[0]
        up = sum(float(s.reduce(abs(g[2]) / 2)) for g in gates if g[0] == "RZ")
        assert s.low_angle(U) <= up + 1e-9


def test_formula_angles_of_a_committed_entry():
    sub = ROOT / "submissions" / "baseline-heisenberg-chain-100q-bm4-certified"
    formula = s.certified.parse((sub / "circuit.txt").read_text(), "circuit.txt")["formula"]
    angles, steps = s.formula_angles(formula)
    assert steps * len(angles) == s.certified.resources(formula, 100)["rotations"]
    assert math.isclose(float(angles.sum()), math.fsum(abs(c) for f in formula.factors for _, _, c, _ in f))


def test_qdrift_count_is_the_fewest_within_the_bound():
    for lam_t in (0.5, 4.4, 160.0):
        n, angle = s.qdrift(lam_t, 1e-3)
        assert 2 * lam_t ** 2 / n * math.exp(2 * lam_t / n) <= s.LIMIT * 1e-3
        assert n == 1 or 2 * lam_t ** 2 / (n - 1) * math.exp(2 * lam_t / (n - 1)) > s.LIMIT * 1e-3
        assert math.isclose(n * angle, lam_t)


def test_judge_finds_a_reversal_a_leader_change_and_the_frontier():
    def row(i, t, C, P, kind="entry"):
        fig = {"P": P, "C": C, "K": C * math.exp(4 * P)}
        return {"task": "x", "id": i, "kind": kind, "t_count": t, "up": {"M3": fig}, "low": None}

    rows = [row("a", 100, 1000, 0.01), row("b", 200, 500, 0.01), row("construction-S2", None, 400, 0.02, "construction")]
    j = s.judge(rows, "M3")
    assert j["t_leaders"] == ["a"] and j["g1"] == ["b"] and j["reversed"] == [("a", "b")] and j["g2"]
    assert set(j["frontier"]) == {"b", "construction-S2"} and j["g3"] == ["construction-S2"] and j["go"]
    rows[2] = row("construction-S2", None, 600, 0.02, "construction")
    assert not s.judge(rows, "M3")["go"]


def test_judge_keeps_items_that_tie_on_both_figures():
    def row(i, C, P):
        return {"task": "x", "id": i, "kind": "entry", "t_count": 1, "up": {"M3": {"P": P, "C": C, "K": C}}, "low": None}

    rows = [row("a", 100, 0.1 + 1e-17), row("b", 100, 0.1), row("c", 100, 0.2)]
    assert s.judge(rows, "M3")["frontier"] == ["a", "b"]
