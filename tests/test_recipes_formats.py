"""Fast unit tests for arithmetic/BE rebuild recipe serialization, recipe-init, and PR missing-notes reminder (issue #658)."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "recipes"))
sys.path.insert(0, str(ROOT / "cli"))
sys.path.insert(0, str(ROOT / "verify"))

import arithmetic
import pr_diagnosis_comment as pdc
import rebuild
import synth


def test_rebuild_dumps_arithmetic_round_trip():
    task = {"id": "arithmetic.rsqrt-10b"}
    ops = [("X", 0), ("AND", 0, 1, 2), ("CNOT", 2, 3), ("AND_UNC", 0, 1, 2)]
    text = rebuild.dumps(task, ("arithmetic", 4, [0, 1], [3], ops))
    assert text == arithmetic.format_circuit(task["id"], 4, [0, 1], [3], ops)
    parsed = arithmetic.parse(text)
    assert parsed["task_id"] == task["id"]
    assert parsed["n_qubits"] == 4


def test_rebuild_dumps_raw_string_passthrough():
    raw = "synthesis-circuit 1\ntask foo\nqubits 1\n"
    assert rebuild.dumps({"id": "foo"}, raw) == raw


def test_recipe_init_creates_scaffold(tmp_path):
    sub = tmp_path / "submissions" / "my-arith"
    sub.mkdir(parents=True)
    (sub / "submission.json").write_text(json.dumps({
        "id": "my-arith",
        "task_ids": ["arithmetic.rsqrt-10b@0.18.0"],
    }), encoding="utf-8")
    params = tmp_path / "params.json"
    params.write_text(json.dumps({"steps": 4, "seed": 7}), encoding="utf-8")
    out = synth.recipe_init("my-arith", params, root=tmp_path)
    content = out.read_text(encoding="utf-8")
    assert "TASK = 'arithmetic.rsqrt-10b'" in content
    assert "'steps': 4" in content
    assert "def build(task, baselines, synth):" in content


def test_render_passing_flags_missing_note_for_frontier_entry():
    items = [{
        "submission_id": "new-frontier",
        "target": "t1",
        "sizes": [{"size": None, "scored": True, "figures": {"t_count": 10, "t_depth": 5, "ancillas": 0}}],
        "matched_or_beaten_by": [],
    }]
    body = pdc.render_passing(items, "a" * 40, "https://example.org/run/1", missing_notes=("new-frontier",))
    assert "Frontier-moving entry without a write-up yet" in body
    assert "`notes/new-frontier.md`" in body
    body_with_note = pdc.render_passing(items, "a" * 40, "https://example.org/run/1", missing_notes=())
    assert "Frontier-moving entry without a write-up yet" not in body_with_note
