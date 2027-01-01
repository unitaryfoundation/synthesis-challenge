"""Suite 0.19.0's eps_dominance_5 significance rule (#571), chosen by merge position (#640), never by an entry."""

import json
import os
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
for p in (ROOT / "verify", ROOT / "site"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import frontier  # noqa: E402
import site_data  # noqa: E402


def _evo(sid, t_count, t_depth, ancillas, *, baseline=False, **extra):
    return {"submission_id": sid, "passed": True, "baseline": baseline,
            "resources": {"t_count": t_count, "t_depth": t_depth, "ancillas": ancillas}, **extra}


BASE = _evo("base", 1000, 500, 0, baseline=True)


def test_suite_adopts_versioned_eps_dominance_rule():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    assert suite["version"] == "0.19.0"
    assert "0.18.0" in suite["compatible_versions"]
    assert suite["significance_rule"] == "eps_dominance_5"
    assert "0.19.0" in suite["significance_bar_status"]


def test_without_a_rule_replay_keeps_current_board_5():
    # Trades +2 ancillas for a lower T-count: significant under current_board_5, not under eps_dominance_5.
    trade = _evo("trade", 800, 450, 2)
    lv_default, _ = frontier.replay([BASE], [trade], "0.05")
    lv_v1, _ = frontier.replay([BASE], [trade], "0.05", rule="current_board_5")
    lv_v2, _ = frontier.replay([BASE], [trade], "0.05", rule="eps_dominance_5")
    assert lv_default["trade"] == lv_v1["trade"]
    assert lv_v1["trade"]["level"] == "significant_record"
    assert lv_v2["trade"]["level"] == "record"


def test_eps_dominance_5_rejects_incomparable_and_near_duplicate_points():
    entries = [_evo("higher-anc", 800, 450, 2), _evo("depth-trade", 700, 510, 0),
               _evo("near-dup", 960, 480, 0), _evo("strict-win", 900, 500, 0)]
    levels, _ = frontier.replay([BASE], entries, "0.05", rule="eps_dominance_5")
    assert levels["higher-anc"]["level"] == "record"
    assert levels["depth-trade"]["level"] == "record"
    assert levels["near-dup"]["level"] == "record"
    assert levels["strict-win"]["level"] == "significant_record"
    assert levels["strict-win"]["significance_witness"] == "base"


def _fam(sid, *sizes, baseline=False):
    return {"submission_id": sid, "passed": True, "baseline": baseline,
            "sizes": [{"size": n, "scored": True, "resources": dict(zip(frontier.OBJECTIVES, v))}
                      for n, v in zip((8, 10), sizes)]}


def test_eps_dominance_5_compares_a_family_at_every_scored_size():
    base = _fam("fam-base", (1000, 500, 0), (2000, 1000, 0), baseline=True)
    v = frontier.significance_verdict(_fam("cut", (900, 500, 0), (2000, 1000, 0)), [base], "0.05",
                                      rule="eps_dominance_5")
    assert v["is_significant"] and v["witness"] == "fam-base" and v["advances_at"] == {"t_count": [8]}
    worse = _fam("worse", (900, 500, 0), (2001, 1000, 0))  # one T gate more at 10 qubits: not at least as good
    assert not frontier.significance_verdict(worse, [base], "0.05", rule="eps_dominance_5")["is_significant"]
    assert frontier.significance_verdict(worse, [base], "0.05", rule="current_board_5")["is_significant"]


def test_unknown_significance_rule_raises():
    with pytest.raises(ValueError, match="unknown significance rule"):
        frontier.significance_verdict(BASE, [], "0.05", rule="bogus")


def test_a_significance_rule_key_on_the_entry_changes_nothing():
    """What an author writes, in submission.json or a task id's version suffix, never picks the rule."""
    lenient = _evo("lenient", 800, 450, 2, significance_rule="current_board_5", task_ids=["x@0.18.0"])
    strict = _evo("strict", 800, 450, 2, significance_rule="eps_dominance_5")
    plain = _evo("plain", 800, 450, 2)
    for rule in ("current_board_5", "eps_dominance_5"):
        want, _ = frontier.replay([BASE], [plain], "0.05", rule_for_entry=lambda _e, r=rule: r)
        for entry in (lenient, strict):
            got, _ = frontier.replay([BASE], [entry], "0.05", rule_for_entry=lambda _e, r=rule: r)
            assert got[entry["submission_id"]] == want["plain"]
    # With no rule given, an entry's own key is ignored too: the default applies.
    got, _ = frontier.replay([BASE], [strict], "0.05")
    assert got["strict"]["level"] == "significant_record"


# ---- Merge position, in a repository whose main merges the rule's pull request with a merge commit ----

def _repo(tmp_path):
    """main: `a`; a branch adds suite 0.19.0's rule; `c` merges on main meanwhile; the branch merges; then `d`,
    whose own submission.json asks for the lenient rule. Returns (root, sha of the merge)."""
    root = tmp_path / "repo"
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.org", "HOME": str(tmp_path), "PATH": os.environ["PATH"]}

    def git(*a):
        return subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True, text=True,
                              env=env).stdout.strip()

    def add(sid, envelope=None):
        (root / "submissions" / sid).mkdir(parents=True)
        (root / "submissions" / sid / "submission.json").write_text(json.dumps(envelope or {}) + "\n")
        git("add", "-A")
        git("commit", "-q", "-m", sid)

    root.mkdir()
    git("init", "-q", "-b", "main")
    (root / "suite").mkdir()
    (root / "suite" / "suite.json").write_text(json.dumps({"version": "0.18.0", "significance_bar": "0.05"},
                                                          indent=1) + "\n")
    add("a")
    git("checkout", "-q", "-b", "rule")
    (root / "suite" / "suite.json").write_text(json.dumps(
        {"version": "0.19.0", "significance_bar": "0.05", "significance_rule": "eps_dominance_5"}, indent=1) + "\n")
    git("commit", "-q", "-am", "adopt eps_dominance_5")
    git("checkout", "-q", "main")
    add("c")
    git("merge", "-q", "--no-ff", "-m", "Merge the rule", "rule")
    merge = git("rev-parse", "HEAD")
    add("d", {"significance_rule": "current_board_5", "task_ids": ["x@0.18.0"]})
    return root, merge


SUITE = {"significance_rule": "eps_dominance_5"}


def test_the_rule_applies_from_the_merge_that_adopts_it(tmp_path, monkeypatch):
    root, _ = _repo(tmp_path)
    monkeypatch.setattr(frontier, "RULE_BOUNDARIES", ())
    rule = site_data.significance_rule_lookup(root, SUITE)
    # `c` merged on main after the branch's own commit but before the merge: it keeps the old rule.
    assert [rule({"submission_id": s}) for s in ("a", "c")] == ["current_board_5"] * 2
    # `d` merged after it, and asks for the lenient rule in its own files: eps_dominance_5 judges it.
    assert rule({"submission_id": "d", "significance_rule": "current_board_5", "task_ids": ["x@0.18.0"]}) \
        == "eps_dominance_5"
    assert rule({"submission_id": None}) == "eps_dominance_5"  # the next entry to merge


def test_the_new_rule_follows_the_pr_632_boundary(tmp_path, monkeypatch):
    root, merge = _repo(tmp_path)
    # A stand-in for PR 632's boundary (current_board_5_be_budget): the commit that merged `c`.
    c_commit = subprocess.run(["git", "-C", str(root), "rev-parse", f"{merge}^1"], check=True,
                              capture_output=True, text=True).stdout.strip()
    monkeypatch.setattr(frontier, "RULE_BOUNDARIES", ((c_commit, "current_board_5_be_budget"),))
    rule = site_data.significance_rule_lookup(root, SUITE)
    assert [rule({"submission_id": s}) for s in ("a", "c", "d")] == \
        ["current_board_5", "current_board_5_be_budget", "eps_dominance_5"]


def test_replay_by_merge_position_judges_the_same_trade_two_ways(tmp_path, monkeypatch):
    """A trade of T-depth for T-count is significant before the boundary and not after it."""
    root, _ = _repo(tmp_path)
    monkeypatch.setattr(frontier, "RULE_BOUNDARIES", ())
    rule = site_data.significance_rule_lookup(root, SUITE)
    base = _evo("base", 100, 100, 0, baseline=True)
    before = _evo("c", 90, 104, 0)  # cuts T-count 10%, raises T-depth 4%
    after = _evo("d", 80, 108, 0, significance_rule="current_board_5")  # the same trade again against `c`
    assert frontier.significance_verdict(after, [base, before], "0.05", rule="current_board_5")["is_significant"]
    levels, _ = frontier.replay([base], [before, after], "0.05", rule_for_entry=rule)
    assert levels["c"]["level"] == "significant_record" and levels["c"]["significance_witness"] == "base"
    assert levels["d"]["level"] == "record" and levels["d"]["significance_witness"] is None
    # After the boundary, an entry at least as good on all three axes that cuts one by the bar still counts.
    levels, _ = frontier.replay([base], [before, _evo("d", 85, 104, 0)], "0.05", rule_for_entry=rule)
    assert levels["d"]["level"] == "significant_record" and levels["d"]["significance_witness"] == "c"


def test_targets_give_eps_dominance_boxes_for_the_next_entry():
    """`cli/synth.py targets` under eps_dominance_5: a box's corner is significant, one step past it is not."""
    sys.path.insert(0, str(ROOT / "cli"))
    import synth
    old, fan = _evo("old", 1001, 501, 0), _evo("fan", 1001, 301, 2)
    cells = synth.targets([old, fan], [old, fan], 2, "0.05", rule="eps_dominance_5")
    boxes = [(k, b) for k, cell in cells.items() for b in cell["significant"]]
    assert boxes and all("max_ancillas" in b for _, b in boxes)
    for k, b in boxes:
        corner = (b["max_t_count"], b["max_t_depth"], b["max_ancillas"])
        assert corner[2] <= k
        v = frontier.significance_verdict(_evo("x", *corner), [old, fan], "0.05", rule="eps_dominance_5")
        assert v["is_significant"] and b["axis"] in v["advances_by"]
        witness = next(p for p in (old, fan) if p["submission_id"] == b["witness"])
        for i in range(3):
            past = [x + (j == i) for j, x in enumerate(corner)]
            got = frontier.significance_verdict(_evo("x", *past), [witness], "0.05", rule="eps_dominance_5")
            assert b["axis"] not in got["advances_by"]
