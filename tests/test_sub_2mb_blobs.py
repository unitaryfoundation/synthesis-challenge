"""Tests for sub-2MB contributor blob threshold, synth.py blob packager, and size_budget headroom (issue #646)."""

import gzip
import hashlib
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))
sys.path.insert(0, str(ROOT / "site"))
sys.path.insert(0, str(ROOT / "cli"))

import blobs  # noqa: E402
import check_size_budget  # noqa: E402
import site_exports  # noqa: E402
import synth  # noqa: E402


def _make_art(data, url="https://github.com/alice/repo/releases/download/v1/circuit.txt.gz"):
    gz = gzip.compress(data, compresslevel=9, mtime=0)
    return {
        "blob": True,
        "encoding": "gzip",
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "compressed_sha256": hashlib.sha256(gz).hexdigest(),
        "compressed_size": len(gz),
        "url": url,
    }


def test_contributor_blob_floor_boundary():
    release = blobs.default_release(ROOT / "suite" / "blobs.json")
    data_300k = b"H 0\n" * (300_000 // 4)
    art_300k = _make_art(data_300k)
    entry, _ = blobs.artifact_pin(art_300k, release, min_uncompressed=blobs.MIN_CONTRIBUTOR_BLOB_BYTES)
    assert entry["uncompressed_size"] == len(data_300k)
    # Default suite pin floor (2 MB) remains unchanged.
    with pytest.raises(ValueError, match="in-git cap"):
        blobs.artifact_pin(art_300k, release)

    data_100k = b"H 0\n" * (100_000 // 4)
    art_100k = _make_art(data_100k)
    with pytest.raises(ValueError, match="in-git cap"):
        blobs.artifact_pin(art_100k, release, min_uncompressed=blobs.MIN_CONTRIBUTOR_BLOB_BYTES)


def test_package_blob_is_deterministic_and_updates_envelope(tmp_path):
    sub_dir = tmp_path / "demo-entry"
    sub_dir.mkdir()
    data = b"H 0\n" * (300_000 // 4)
    (sub_dir / "circuit.txt").write_bytes(data)
    (sub_dir / "submission.json").write_text(json.dumps({"artifact": {"kind": "synthesis-circuit"}}) + "\n")
    url = "https://github.com/alice/repo/releases/download/v1/demo.txt.gz"
    out1 = tmp_path / "out1"
    out2 = tmp_path / "out2"
    gz1, env1 = synth.package_blob(sub_dir, url=url, out_dir=out1, tag="contributor-blobs")
    # Reset envelope to test second run independently.
    (sub_dir / "submission.json").write_text(json.dumps({"artifact": {"kind": "synthesis-circuit"}}) + "\n")
    gz2, env2 = synth.package_blob(sub_dir, url=url, out_dir=out2, tag="contributor-blobs", remove_circuit_file=True)
    assert gz1.read_bytes() == gz2.read_bytes()
    assert env1 == env2
    assert env2["artifact"]["blob"] is True
    assert env2["artifact"]["encoding"] == "gzip"
    assert env2["artifact"]["tag"] == "contributor-blobs"
    assert not (sub_dir / "circuit.txt").exists()


def test_size_budget_report_matches_check_size_budget():
    tracked = check_size_budget.tracked_files(str(ROOT))
    report = site_exports.size_budget_report(ROOT)
    expected_sub = sum(sz for rel, sz in tracked.items() if rel.startswith("submissions/"))
    expected_tree = sum(tracked.values())
    assert report["submissions_bytes"] == expected_sub
    assert report["submissions_budget_bytes"] == check_size_budget.SUBMISSIONS_BUDGET_BYTES
    assert report["submissions_remaining_bytes"] == check_size_budget.SUBMISSIONS_BUDGET_BYTES - expected_sub
    assert report["tree_bytes"] == expected_tree
    assert report["tree_budget_bytes"] == check_size_budget.TREE_BUDGET_BYTES
