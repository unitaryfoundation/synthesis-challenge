"""Tests for versioned significance rule dispatch and suite 0.19.0 adoption (#571)."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))

import frontier  # noqa: E402


def test_suite_adopts_versioned_eps_dominance_rule():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    assert suite["version"] == "0.19.0"
    assert "0.18.0" in suite["compatible_versions"]
    assert suite["significance_rule"] == "eps_dominance_5"
    assert "0.19.0" in suite["significance_bar_status"]


def test_historical_default_rule_matches_current_board_5():
    base = {"submission_id": "base", "passed": True, "baseline": True,
            "resources": {"t_count": 1000, "t_depth": 500, "ancillas": 0}}
    # Trades +2 ancillas for lower T-count: significant under v1, NOT under eps_dominance_5.
    trade = {"submission_id": "trade", "passed": True, "baseline": False,
             "resources": {"t_count": 800, "t_depth": 450, "ancillas": 2}}
    lv_default, _ = frontier.replay([base], [trade], bar="0.05")
    lv_v1, _ = frontier.replay([base], [trade], bar="0.05", rule="current_board_5")
    assert lv_default["trade"]["level"] == lv_v1["trade"]["level"] == "significant_record"


def test_eps_dominance_5_rejects_incomparable_and_near_duplicate_points():
    base = {"submission_id": "base", "passed": True, "baseline": True,
            "resources": {"t_count": 1000, "t_depth": 500, "ancillas": 0}}
    higher_anc = {"submission_id": "higher-anc", "passed": True, "baseline": False,
                  "significance_rule": "eps_dominance_5",
                  "resources": {"t_count": 800, "t_depth": 450, "ancillas": 2}}
    depth_trade = {"submission_id": "depth-trade", "passed": True, "baseline": False,
                   "significance_rule": "eps_dominance_5",
                   "resources": {"t_count": 700, "t_depth": 510, "ancillas": 0}}
    near_dup = {"submission_id": "near-dup", "passed": True, "baseline": False,
                "significance_rule": "eps_dominance_5",
                "resources": {"t_count": 960, "t_depth": 480, "ancillas": 0}}
    strict_win = {"submission_id": "strict-win", "passed": True, "baseline": False,
                  "significance_rule": "eps_dominance_5",
                  "resources": {"t_count": 900, "t_depth": 500, "ancillas": 0}}
    levels, _ = frontier.replay([base], [higher_anc, depth_trade, near_dup, strict_win], bar="0.05")
    assert levels["higher-anc"]["level"] == "record"
    assert levels["depth-trade"]["level"] == "record"
    assert levels["near-dup"]["level"] == "record"
    assert levels["strict-win"]["level"] == "significant_record"
    assert levels["strict-win"]["significance_witness"] == "base"


def test_unknown_significance_rule_raises():
    base = {"submission_id": "base", "passed": True, "baseline": True,
            "resources": {"t_count": 1000, "t_depth": 500, "ancillas": 0}}
    with pytest.raises(ValueError, match="unknown significance rule"):
        frontier.significance_verdict(base, [], "0.05", rule="bogus")
