"""Docs task inventories stay in sync with suite/suite.json (issue #576)."""

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
_WORDS = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six"}


def test_tracks_lists_every_task_and_family():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    tracks = (ROOT / "TRACKS.md").read_text(encoding="utf-8")
    ids = [t["id"] for t in suite["tasks"]] + [f["id"] for f in suite.get("families", [])]
    missing = [i for i in ids if f"| `{i}` |" not in tracks]
    assert not missing, f"TRACKS.md has no table row for {missing}"


def test_docs_agree_with_suite_track_count():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    word = _WORDS[len(suite["tracks"])]
    for name in ("README.md", "TRACKS.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert f"{word} tracks group the tasks" in text, f"{name} does not say '{word} tracks group the tasks'"


def test_tracks_evolution_task_parameters_match_suite():
    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    tracks = (ROOT / "TRACKS.md").read_text(encoding="utf-8")
    mismatches = []
    for t in suite["tasks"]:
        if t.get("track") in ("arithmetic", "block-encoding"):
            continue
        tid = t["id"]
        m = re.search(rf"^\| `{re.escape(tid)}` \| ([^|]+)\| ([^|]+)\| ([^|]+)\| ([^|]+)\|", tracks, re.M)
        if not m:
            mismatches.append(f"{tid}: missing row")
            continue
        _, q_str, anc_str, t_str = (x.strip() for x in m.groups())
        exp_q = t.get("target_qubits", t["system_qubits"] + (1 if t.get("controlled") else 0))
        if int(q_str) != exp_q:
            mismatches.append(f"{tid}: target_qubits {q_str!r} != {exp_q!r}")
        if int(anc_str) != t["max_ancillas"]:
            mismatches.append(f"{tid}: max_ancillas {anc_str!r} != {t['max_ancillas']!r}")
        if float(t_str) != float(t["t"]):
            mismatches.append(f"{tid}: t {t_str!r} != {t['t']!r}")
    assert not mismatches, "TRACKS.md disagrees with suite/suite.json:\n" + "\n".join(mismatches)


def test_pr_template_covers_all_artifact_kinds():
    tpl = (ROOT / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    for token in ("circuit.txt", "synthesis-formula", "block-encoding", "circuit.<member>.txt", "synthesis-arithmetic", "blob"):
        assert token in tpl, f"PR template missing artifact kind {token!r}"
