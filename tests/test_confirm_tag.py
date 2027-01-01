"""Tests for synth.py confirm-tag and metadata-only scope classification (issue #656)."""

import json
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cli"))
sys.path.insert(0, str(ROOT / "verify"))

import check_submission_scope as scope
import synth


def test_is_metadata_only():
    assert scope.is_metadata_only(["site/confirmed_tags.json"])
    assert scope.is_metadata_only(["site/baseline_provenance.json"])
    assert scope.is_metadata_only(["site/confirmed_tags.json", "verify/validator_manifest.json"])
    assert not scope.is_metadata_only([])
    assert not scope.is_metadata_only(["verify/validator_manifest.json"])
    assert not scope.is_metadata_only(["site/confirmed_tags.json", "site/site_data.py"])
    assert not scope.is_metadata_only(["site/confirmed_tags.json", "verify/verify.py"])


def test_confirm_tags_validates_and_writes_sorted(tmp_path):
    sub = tmp_path / "submissions" / "my-entry"
    sub.mkdir(parents=True)
    (sub / "submission.json").write_text(json.dumps({
        "id": "my-entry",
        "baseline": False,
        "method": {"tags": ["trotter-product", "lookup-compression"]},
    }), encoding="utf-8")
    site = tmp_path / "site"
    site.mkdir()
    assert synth.confirm_tags("my-entry", ["lookup-compression"], root=tmp_path) == 0
    assert synth.confirm_tags("my-entry", ["lookup-compression", "trotter-product"], root=tmp_path) == 0
    data = json.loads((site / "confirmed_tags.json").read_text(encoding="utf-8"))
    assert data["confirmed"] == {"my-entry": ["lookup-compression", "trotter-product"]}
    assert synth.confirm_tags("my-entry", ["undeclared-tag"], root=tmp_path) == 1
    assert synth.confirm_tags("missing-entry", ["trotter-product"], root=tmp_path) == 1

    base = tmp_path / "submissions" / "baseline-foo"
    base.mkdir(parents=True)
    (base / "submission.json").write_text(json.dumps({
        "id": "baseline-foo",
        "baseline": True,
        "method": {"tags": ["trotter-product"]},
    }), encoding="utf-8")
    assert synth.confirm_tags("baseline-foo", ["trotter-product"], root=tmp_path) == 1


def test_new_method_tags_present_in_suite():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    tags = suite["method_tags"]
    for expected in (
        "polynomial-approximation",
        "shift-and-add",
        "parallel-prefix",
        "carry-save",
        "modular-arithmetic",
        "lookup-compression",
        "tensor-hypercontraction",
    ):
        assert expected in tags, f"missing method tag {expected!r}"
