"""Tests for versioned significance rules and merge-position dispatch (issue #640)."""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
for p in (ROOT / "verify", ROOT / "site"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import frontier  # noqa: E402
import site_data  # noqa: E402


def _be(sid, axt, depth, qubits, *, baseline=False):
    return {
        "submission_id": sid,
        "passed": True,
        "baseline": baseline,
        "resources": {"alpha_x_t": float(axt), "t_depth": depth, "logical_qubits": qubits},
    }


def _evo(sid, t_count, t_depth, ancillas, *, baseline=False, extra=None):
    return {
        "submission_id": sid,
        "passed": True,
        "baseline": baseline,
        "resources": {"t_count": t_count, "t_depth": t_depth, "ancillas": ancillas},
        **(extra or {}),
    }


def test_unknown_rule_raises():
    b = _evo("base", 100, 100, 0, baseline=True)
    c = _evo("cand", 80, 100, 0)
    with pytest.raises(ValueError, match="unknown significance rule"):
        frontier.significance_verdict(c, [b], "0.05", rule="not_a_real_rule")


def test_entry_dict_cannot_select_its_own_rule():
    b = _be("base-be", 1000.0, 100, 20, baseline=True)
    # Candidate uses fewer qubits (16 < 20) and cuts alpha_x_t by 10%.
    # Under current_board_5 (strict fits_budget), it is NOT significant.
    # Under current_board_5_be_budget, it IS significant.
    c = _be("cand-be", 900.0, 100, 16)
    c["significance_rule"] = "current_board_5_be_budget"

    v_pre = frontier.significance_verdict(c, [b], "0.05", rule="current_board_5")
    assert not v_pre["is_significant"]

    v_post = frontier.significance_verdict(c, [b], "0.05", rule="current_board_5_be_budget")
    assert v_post["is_significant"]
    assert v_post["witness"] == "base-be"


def test_replay_dispatches_rule_per_entry_by_merge_position():
    b = _be("base-be", 1000.0, 100, 20, baseline=True)
    old_entry = _be("old-be", 900.0, 100, 16)
    new_entry = _be("new-be", 800.0, 100, 12)
    rules = {"old-be": "current_board_5", "new-be": "current_board_5_be_budget"}
    levels, _ = frontier.replay([b], [old_entry, new_entry], "0.05",
                                rule_for_entry=lambda e: rules[e["submission_id"]])
    assert levels["old-be"]["level"] == "valid"  # beaten by new-be, NOT significant under rule before PR 632
    assert levels["old-be"]["board_advancing"] is True
    assert levels["old-be"]["significance_witness"] is None
    assert levels["new-be"]["level"] == "significant_record"
    assert levels["new-be"]["significance_witness"] == "base-be"


def test_eps_dominance_5_rejects_large_tradeoff_on_evolution():
    b = _evo("base", 100, 100, 0, baseline=True)
    # Cuts t_count by 10% (90) and raises t_depth by 4% (104):
    # allowed under current_board_5, rejected under eps_dominance_5 (does not weakly dominate).
    c = _evo("cand", 90, 104, 0)
    assert frontier.significance_verdict(c, [b], "0.05", rule="current_board_5")["is_significant"]
    assert not frontier.significance_verdict(c, [b], "0.05", rule="eps_dominance_5")["is_significant"]


def test_git_rule_lookup_keeps_pre_632_entries_on_current_board_5():
    lookup = site_data.significance_rule_lookup(ROOT)
    # h4-reto-d10-91q existed before PR #632 (341d729)
    assert lookup({"submission_id": "h4-reto-d10-91q"}) == "current_board_5"
    # A hypothetical newly merged entry gets the newest rule: suite 0.19.0's eps_dominance_5 (#571)
    assert lookup({"submission_id": "hypothetical-brand-new-entry-xyz"}) == "eps_dominance_5"


def _git_repo(tmp_path):
    """A repository with two merges on main: `a` before the commit returned, `b` in it."""
    import os
    import subprocess
    root = tmp_path / "repo"
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.org", "HOME": str(tmp_path), "PATH": os.environ["PATH"]}

    def git(*a):
        return subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True, text=True,
                              env=env).stdout.strip()
    root.mkdir()
    git("init", "-q", "-b", "main")
    for sid in ("a", "b"):
        (root / "submissions" / sid).mkdir(parents=True)
        (root / "submissions" / sid / "submission.json").write_text("{}\n")
        git("add", "-A")
        git("commit", "-q", "-m", sid)
    return root, git("rev-parse", "HEAD"), git


def test_a_boundary_in_history_splits_entries_by_merge_position(tmp_path, monkeypatch):
    root, boundary, _ = _git_repo(tmp_path)
    monkeypatch.setattr(frontier, "RULE_BOUNDARIES", ((boundary, "current_board_5_be_budget"),))
    rule = site_data.significance_rule_lookup(root, {})
    assert rule({"submission_id": "a"}) == "current_board_5"
    assert rule({"submission_id": "b"}) == "current_board_5_be_budget"
    assert rule({"submission_id": "a-later-entry"}) == "current_board_5_be_budget"


def test_a_boundary_missing_from_a_full_history_has_no_entry_before_it(tmp_path, recwarn):
    root, _, _ = _git_repo(tmp_path)  # the real boundary commit is not part of this repository
    rule = site_data.significance_rule_lookup(root, {})
    assert rule({"submission_id": "a"}) == frontier.RULE_BOUNDARIES[-1][1]
    assert not [w for w in recwarn if "rule boundary" in str(w.message)]


def test_a_shallow_clone_cut_after_the_boundary_warns_and_uses_the_newest_rule(tmp_path, monkeypatch):
    import subprocess
    root, boundary, _ = _git_repo(tmp_path)
    clone = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "1", root.resolve().as_uri(), str(clone)], check=True)
    monkeypatch.setattr(frontier, "RULE_BOUNDARIES", ((boundary, "current_board_5_be_budget"),))
    with pytest.warns(UserWarning, match="shallow clone lacks the history before rule boundary"):
        rule = site_data.significance_rule_lookup(clone, {})
    assert rule({"submission_id": "a"}) == "current_board_5_be_budget"
    # The full clone still keeps `a` on the rule it merged under.
    assert site_data.significance_rule_lookup(root, {})({"submission_id": "a"}) == "current_board_5"


def test_a_boundary_present_but_unreadable_fails_the_build(tmp_path, monkeypatch):
    root, boundary, git = _git_repo(tmp_path)
    git("rm", "-q", "-r", "submissions")
    git("commit", "-q", "-m", "empty")
    (root / "x").write_text("x\n")
    git("add", "x")
    git("commit", "-q", "-m", "x")
    # The parent of this boundary has no submissions directory to list.
    monkeypatch.setattr(frontier, "RULE_BOUNDARIES", ((git("rev-parse", "HEAD"), "current_board_5_be_budget"),))
    with pytest.raises(RuntimeError, match="cannot read submissions before rule boundary"):
        site_data.significance_rule_lookup(root, {})
