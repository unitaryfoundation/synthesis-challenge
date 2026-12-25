"""TRACKS.md lists every task and family of the suite, so the docs do not drift from suite/suite.json."""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_tracks_lists_every_task_and_family():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    tracks = (ROOT / "TRACKS.md").read_text(encoding="utf-8")
    ids = [t["id"] for t in suite["tasks"]] + [f["id"] for f in suite.get("families", [])]
    missing = [i for i in ids if f"| `{i}` |" not in tracks]
    assert not missing, f"TRACKS.md has no table row for {missing}"
