"""Tests for site prose accuracy on mixed-unitary tasks and blob-backed block-encoding tasks (#574)."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "site"))

import site_block  # noqa: E402
import site_pages  # noqa: E402


def test_rules_scope_matches_mixed_unitary_tasks():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    board = {
        "suite": suite,
        "tasks": {},
        "families": {},
        "entries": {},
        "merged_order": [],
        "data_release": {"assets": 3, "bytes": 9_000_000},
    }
    html = site_pages.rules_page(board)
    assert "mixed-unitary synthesis are outside the gate set" not in html
    assert "mixed-unitary synthesis is admitted only on the <code>-mixed</code> tasks" in html


def test_femoco_integrals_text_and_details_link_blob():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    femoco_id = next(t["id"] for t in suite["tasks"] if "femoco" in t["id"])
    femoco = json.loads((ROOT / "suite" / "tasks" / f"{femoco_id}.json").read_text(encoding="utf-8"))
    assert femoco.get("hamiltonian_source") is None
    assert isinstance(femoco.get("data_sha256"), str)

    htext = site_block.hamiltonian_text(femoco)
    assert "inline" not in htext
    assert "suite/blobs.json" in htext
    assert femoco["data_sha256"][:12] in htext

    details = site_pages._block_details(femoco, femoco_id, "../")
    assert "<dt>Integrals</dt>" in details
    assert "pinned data blob" in details
    assert femoco["data_sha256"] in details

    h4_id = next(t["id"] for t in suite["tasks"] if "h4-chain" in t["id"])
    h4 = json.loads((ROOT / "suite" / "tasks" / f"{h4_id}.json").read_text(encoding="utf-8"))
    assert "inline" in site_block.hamiltonian_text(h4)
