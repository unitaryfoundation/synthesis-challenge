"""Tests for task admission templates, source provenance validation, and proposal hygiene helper (issue #663)."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))

import check_task_proposals as ctp  # noqa: E402


def test_task_proposal_template_and_idea_template():
    tp = (ROOT / ".github" / "ISSUE_TEMPLATE" / "task-proposal.yml").read_text(encoding="utf-8")
    assert "labels: [task-proposal, enhancement]" in tp
    for field in ("fieldnote", "verdict", "t1_lever", "t2_reference", "data_license", "sibling_ladder_and_baselines"):
        assert f"id: {field}" in tp
    idea = (ROOT / ".github" / "ISSUE_TEMPLATE" / "idea.yml").read_text(encoding="utf-8")
    assert "task-proposal" in idea and "pre-pilot" in idea


def test_validate_task_source(tmp_path):
    assert ctp.validate_task_source({"citation": "arXiv:2401.08044", "license": "CC-BY-4.0"}, root=tmp_path) == []
    errs = ctp.validate_task_source({"citation": "arXiv:2401.08044", "license": "NOASSERTION"}, root=tmp_path)
    assert any("license_note" in e for e in errs)
    assert ctp.validate_task_source(
        {"citation": "arXiv:2401.08044", "license": "NOASSERTION", "license_note": "maintainer approved"},
        root=tmp_path,
    ) == []
    errs = ctp.validate_task_source({"citation": "", "license": ""}, root=tmp_path)
    assert len(errs) == 2
    errs = ctp.validate_task_source(
        {"citation": "childs2018toward", "license": "Apache-2.0", "derivation": "missing.py"},
        root=tmp_path,
    )
    assert any("derivation" in e for e in errs)
    (tmp_path / "gen.py").write_text("# ok\n", encoding="utf-8")
    assert ctp.validate_task_source(
        {"citation": "childs2018toward", "license": "Apache-2.0", "derivation": "gen.py"},
        root=tmp_path,
    ) == []


def test_find_landed_ids():
    ids = ["lattice-evolution.hubbard-kagome-open-96q-t12.8-eps1e-3", "other-task"]
    assert ctp.find_landed_ids("See lattice-evolution.hubbard-kagome-open-96q-t12.8-eps1e-3.", ids) == [ids[0]]
    assert ctp.find_landed_ids("Unrelated text", ids) == []
