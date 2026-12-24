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
        assert sorted([*u["tags"], *u["unused"]]) == sorted(suite["method_tags"])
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
        "x.task": {"entries": 1, "tags": {"a": 1}, "unused": ["b", "c"]},
        "x.fam": {"entries": 1, "tags": {"b": 1}, "unused": ["a", "c"]},
    }


def test_cli_prints_one_task(capsys):
    task = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))["tasks"][1]["id"]
    assert method_tags.main(["--task", task, "--json"]) == 0
    assert list(json.loads(capsys.readouterr().out)) == [task]
