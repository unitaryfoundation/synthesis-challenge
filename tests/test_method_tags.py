"""research/method_tags.py, which research/OPEN_PROBLEMS.md is refreshed with."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
import method_tags  # noqa: E402


def _write(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf-8")


def test_every_target_is_listed_and_every_tag_is_used_or_unused():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    use = method_tags.tag_use()
    assert list(use) == [t["id"] for t in suite["tasks"]] + [f["id"] for f in suite["families"]]
    for u in use.values():
        assert sorted([*u["tags"], *u["unused"], *u["inapplicable"]]) == sorted(suite["method_tags"])
        assert all(0 < n <= u["entries"] for n in u["tags"].values())


def test_family_members_count_once_for_their_family(tmp_path):
    _write(tmp_path / "suite" / "suite.json", {
        "method_tags": {"a": "", "b": "", "c": ""},
        "tasks": [{"id": "x.task"}],
        "families": [{"id": "x.fam", "members": [{"task_id": "x.fam-4q"}, {"task_id": "x.fam-6q"}]}],
    })
    _write(tmp_path / "submissions" / "one" / "submission.json",
           {"task_ids": ["x.task@0.1.0"], "method": {"tags": ["a", "a"]}})
    _write(tmp_path / "submissions" / "two" / "submission.json",
           {"task_ids": ["x.fam-4q@0.2.0", "x.fam-6q@0.2.0"], "method": {"tags": ["b"]}})
    assert method_tags.tag_use(tmp_path) == {
        "x.task": {"entries": 1, "tags": {"a": 1}, "unused": ["b", "c"], "inapplicable": []},
        "x.fam": {"entries": 1, "tags": {"b": 1}, "unused": ["a", "c"], "inapplicable": []},
    }


def test_tags_that_cannot_apply_drop_out_of_unused(tmp_path):
    """Applicability is read from the task's fields in suite.json and its task file, never from its id."""
    tags = ["mixed-unitary", "time-quadrature", "control-fanout", "pauli-lcu", "shift-and-add", "trotter-product",
            "search"]
    _write(tmp_path / "suite" / "suite.json", {
        "method_tags": {g: "" for g in tags},
        "tasks": [
            {"id": "a", "track": "lattice-evolution", "controlled": False, "max_ancillas": 2},
            {"id": "b", "track": "lattice-evolution", "controlled": True, "max_ancillas": 2, "mixtures": True},
            {"id": "c", "track": "lattice-evolution", "controlled": True, "max_ancillas": 0},
            {"id": "d", "track": "block-encoding"},
            {"id": "e", "track": "arithmetic", "max_ancillas": 100},
        ],
        "families": [{"id": "f", "track": "lattice-evolution",
                      "members": [{"task_id": "f-4q", "max_ancillas": 0}, {"task_id": "f-6q", "max_ancillas": 2}]}],
    })
    _write(tmp_path / "suite" / "tasks" / "c.json", {"id": "c", "drive": [["Z", 1.0, 0.0, 1.0]]})
    _write(tmp_path / "submissions" / "one" / "submission.json",
           {"task_ids": ["a@0.1.0"], "method": {"tags": ["pauli-lcu"]}})  # a declared tag always counts as used
    use = method_tags.tag_use(tmp_path)
    assert use["a"]["tags"] == {"pauli-lcu": 1}
    assert use["a"]["unused"] == ["trotter-product", "search"]
    assert use["b"]["unused"] == ["mixed-unitary", "control-fanout", "trotter-product", "search"]
    assert use["c"]["unused"] == ["time-quadrature", "trotter-product", "search"]
    assert use["d"]["unused"] == ["pauli-lcu", "search"]
    assert use["e"]["unused"] == ["shift-and-add", "search"]
    assert use["f"]["unused"] == ["trotter-product", "search"]
    assert use["c"]["inapplicable"] == ["mixed-unitary", "control-fanout", "pauli-lcu", "shift-and-add"]


def test_real_suite_keeps_structural_tags_where_they_apply():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    use = method_tags.tag_use()
    for t in suite["tasks"]:
        unused = use[t["id"]]["unused"]
        if not t.get("mixtures"):
            assert "mixed-unitary" not in unused
        if t["track"] != "block-encoding":
            assert not {"pauli-lcu", "double-factorization", "qrom-lookup", "electron-number-shift"} & set(unused)
        if not (t.get("controlled") and t.get("max_ancillas")):
            assert "control-fanout" not in unused


def test_cli_prints_one_task(capsys):
    task = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))["tasks"][1]["id"]
    assert method_tags.main(["--task", task, "--json"]) == 0
    assert list(json.loads(capsys.readouterr().out)) == [task]
