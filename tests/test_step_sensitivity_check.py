"""research/step_sensitivity.py --check: it computes no bound, and names the command that brings it up to date."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
import step_sensitivity  # noqa: E402

REPORT = {"suite_version": "0.0.0", "max_cliff_steps": 20, "prev_step_cliff_ratio": 1.5, "targets": []}


def test_check_compares_the_document_with_the_report(monkeypatch, tmp_path):
    monkeypatch.setattr(step_sensitivity, "analyze", lambda root, **kw: REPORT)
    doc = tmp_path / "STEP_SENSITIVITY.md"
    doc.write_text(step_sensitivity.render_markdown(REPORT), encoding="utf-8")
    assert step_sensitivity.check(tmp_path, doc, tmp_path / "bounds.json")[0] == 0
    doc.write_text("edited by hand\n", encoding="utf-8")
    code, message = step_sensitivity.check(tmp_path, doc, tmp_path / "bounds.json")
    assert code == 1 and "research/step_sensitivity.py --write" in message


def test_check_never_computes_a_bound(monkeypatch, tmp_path):
    def analyze(root, **kw):
        assert kw["stored_only"] is True
        raise step_sensitivity.StaleBounds("some-entry")

    monkeypatch.setattr(step_sensitivity, "analyze", analyze)
    code, message = step_sensitivity.check(tmp_path, tmp_path / "doc.md", tmp_path / "bounds.json")
    assert code == 1 and "some-entry" in message and "research/step_sensitivity.py --write" in message


def test_stored_bounds_are_dropped_when_certified_changes(tmp_path):
    path = tmp_path / "bounds.json"
    path.write_text(step_sensitivity.dump_bounds({"x": {"prev_step_bound": 1.0}}), encoding="utf-8")
    assert step_sensitivity.load_bounds(path) == {"x": {"prev_step_bound": 1.0}}
    data = json.loads(path.read_text(encoding="utf-8"))
    data["certified_py_sha256"] = "0" * 64
    path.write_text(json.dumps(data), encoding="utf-8")
    assert step_sensitivity.load_bounds(path) == {}


def test_a_segmented_formula_has_no_single_step_count(tmp_path):
    d = tmp_path / "entry"
    d.mkdir()
    (d / "circuit.txt").write_text(step_sensitivity.certified.MAGIC_SEGMENTS + "\ntask x\nshare 1/2\nsteps 3\norder 4\n")
    assert step_sensitivity.read_formula_meta(d) == {"steps": None, "expansion_order": None}
