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


def test_measurement_rules_state_arithmetic_exception():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    faq = (ROOT / "FAQ.md").read_text(encoding="utf-8")
    assert "Measurement, feed-forward and catalysis are outside the gate set." not in readme
    assert "The board forbids measurement and feed-forward" not in faq
    assert "arithmetic" in readme and "AND_UNC" in readme
    assert "ANDDG" in faq and "AND_UNC" in faq and "and_gadgets" in faq


def test_arith_task_page_explains_measurement_and_costing():
    import sys
    sys.path.insert(0, str(ROOT / "site"))
    import site_pages

    suite = json.loads((ROOT / "suite" / "suite.json").read_text(encoding="utf-8"))
    tid = next(t["id"] for t in suite["tasks"] if t.get("track") == "arithmetic")
    task = json.loads((ROOT / "suite" / "tasks" / f"{tid}.json").read_text(encoding="utf-8"))
    board = {"suite": suite, "tasks": {tid: {"task": task, "baselines": [], "submissions": []}}}
    html = site_pages.arith_task_page(board, tid)
    for token in ("measurement", "AND_UNC", "and_count", "and_depth"):
        assert token in html, f"arith_task_page missing {token!r}"

