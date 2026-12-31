"""Family entries: one circuit per member, from `synth new` through the pull-request checks to the board.

These tests put a small family of their own in a copy of the suite: a
Heisenberg chain with one 2-qubit member that is not scored, two 3-qubit
members and one 4-qubit member.
"""

import copy
import csv
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

import baselines
import board_memo
import build
import check_added_blobs
import check_pr_duplicates
import check_pre_commit
import check_prose
import check_size_budget
import check_submission_scope
import check_submission_tree
import check_submissions_format
import frontier
import layout
import site_charts
import site_data
import site_pages
import verify
import verify_changed

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cli"))
import synth  # noqa: E402

FAMILY = "lattice-evolution.heisenberg-chain-t0.20-eps1e-3"
MEMBERS = {"2q": (2, (0.3, -0.5)), "3q-f1": (3, (0.3, -0.5, 0.8)), "3q-f2": (3, (-0.9, 0.1, 0.4)),
           "4q": (4, (0.3, -0.5, 0.8, -0.2))}


def task_id(label):
    return f"lattice-evolution.heisenberg-{label}-t0.20-eps1e-3"


def member_task(label):
    n, fields = MEMBERS[label]
    pauli = lambda at: "".join(at.get(q, "I") for q in range(n))  # noqa: E731
    terms = [[pauli({q: p, q + 1: p}), 1.0] for q in range(n - 1) for p in "XYZ"]
    terms += [[pauli({q: "Z"}), h] for q, h in enumerate(fields)]
    return {"id": task_id(label), "suite_version": "0.2.0", "track": "lattice-evolution", "role": "family",
            "description": "test member", "system_qubits": n, "controlled": False, "target_qubits": n,
            "max_ancillas": 1, "max_gates": 400000, "max_dense_ops": 100000, "t": 0.2, "epsilon": 1e-3, "terms": terms}


@pytest.fixture(scope="module")
def suite_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("family") / "suite"
    shutil.copytree(ROOT / "suite", d)
    manifest = json.loads((d / "tasks" / "MANIFEST.json").read_text())
    for label in MEMBERS:
        f = d / "tasks" / f"{task_id(label)}.json"
        f.write_text(json.dumps(member_task(label)))
        manifest["tasks"][task_id(label)] = {"sha256": verify.sha256_file(f)}
    (d / "tasks" / "MANIFEST.json").write_text(json.dumps(manifest))
    suite = json.loads((d / "suite.json").read_text())
    suite["baselines"] = []
    suite["tasks_manifest_sha256"] = verify.sha256_file(d / "tasks" / "MANIFEST.json")
    suite["families"] = [{
        "id": FAMILY, "track": "lattice-evolution", "role": "scored", "description": "test family",
        "members": [{"label": k, "task_id": task_id(k), "size": n, "scored": n > 2} for k, (n, _) in MEMBERS.items()]}]
    (d / "suite.json").write_text(json.dumps(suite))
    return d


@pytest.fixture
def family_suite(suite_dir, monkeypatch):
    monkeypatch.setattr(verify, "SUITE_DIR", suite_dir)
    monkeypatch.setattr(verify, "TASKS_DIR", suite_dir / "tasks")
    return verify.load_suite()


@pytest.fixture(scope="module")
def gate_lists():
    """{steps: {member: gates}} for second-order Trotter at two step counts."""
    gridsynth = baselines.GridSynth()
    return {steps: {k: baselines.build_trotter_circuit(member_task(k), gridsynth, steps=steps, precision=1e-6,
                                                       variant="trotter2-gridsynth", submission_id="x")["gates"]
                    for k in MEMBERS} for steps in (10, 12)}


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    (root / "submissions").mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@example.org")
    git(root, "config", "user.name", "t")
    git(root, "commit", "-qm", "base", "--allow-empty")
    git(root, "switch", "-qc", "pr")
    monkeypatch.setattr(synth, "ROOT", root)
    return root


def new(root, tmp_path, sid, gates, *extra):
    argv = ["new", FAMILY, sid, "--author", "someone", "--method", "second-order Trotter", "--tag", "trotter-product",
            "--training-regime", "general", *extra]
    for label, g in gates.items():
        f = tmp_path / f"{sid}-{label}.json"
        f.write_text(json.dumps(g))
        argv += ["--member", f"{label}={f}"]
    return synth.main(argv)


@pytest.fixture(scope="module")
def built():
    """Holds the entry `synth new` wrote, so that it is built once."""
    return {}


@pytest.fixture
def entry(family_suite, repo, tmp_path, gate_lists, built):
    d = repo / "submissions" / "chain-a"
    if not built:
        assert new(repo, tmp_path, "chain-a", gate_lists[12]) == 0
        built.update({p.name: p.read_bytes() for p in d.iterdir()})
    else:
        d.mkdir()
        for name, data in built.items():
            (d / name).write_bytes(data)
    return d


def commit(root):
    git(root, "add", "-A")
    git(root, "commit", "-qm", "entry")


# --- from the command line to the board ---

def test_a_family_entry_goes_from_new_to_the_board(entry, repo, tmp_path, gate_lists, monkeypatch, capsys):
    assert sorted(p.name for p in entry.iterdir()) == [
        "circuit.2q.txt", "circuit.3q-f1.txt", "circuit.3q-f2.txt", "circuit.4q.txt", "submission.json"]
    commit(repo)
    assert check_submission_scope.main(["--root", str(repo), "--base", "main"]) == 0
    assert check_submissions_format.main(["--root", str(repo), "--base", "main"]) == 0
    assert check_submission_tree.problems(repo) == []
    assert check_size_budget.audit(str(repo)) == 0
    assert verify_changed.main(["--root", str(repo), "--base", "main", "--out-dir", str(tmp_path / "r")]) == 0
    assert "ok    chain-a: 2 qubits (not scored)" in capsys.readouterr().out

    r = json.loads((tmp_path / "r" / "chain-a.receipt.json").read_text())
    assert r["passed"] and r["family_id"] == FAMILY and list(r["members"]) == list(MEMBERS)
    by_size = {s["size"]: s for s in r["sizes"]}
    assert [by_size[n]["scored"] for n in (2, 3, 4)] == [False, True, True]
    for axis in verify.RANKED_AXES:  # the worst field counts
        assert by_size[3]["resources"][axis] == max(r["members"][m]["resources"][axis] for m in ("3q-f1", "3q-f2"))

    # A better entry on top: fewer steps at every size.
    git(repo, "switch", "-qC", "main")
    assert new(repo, tmp_path, "chain-b", gate_lists[10]) == 0
    assert "beats chain-a" in capsys.readouterr().out
    commit(repo)
    assert synth.main(["frontier", FAMILY, "--json"]) == 0
    assert [e["submission_id"] for e in json.loads(capsys.readouterr().out)["frontier"]] == ["chain-b"]
    assert synth.main(["tasks", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["families"][0]["entries"] == 2
    assert synth.main(["verify", "chain-a"]) == 0
    assert "dominated by chain-b" in capsys.readouterr().out

    cache = tmp_path / "cache"
    board = build.build(tmp_path / "site", root=repo, cache_dir=cache)
    fam = board["families"][FAMILY]
    assert fam["frontier"] == ["chain-b"] and board["entries"]["chain-a"]["level"] == "valid"
    assert [e["id"] for e in fam["submissions"]] == ["chain-a", "chain-b"]
    page = (tmp_path / "site" / "entries" / "chain-a.html").read_text()
    assert FAMILY in page and "circuit.3q-f2.txt" in page and f"{by_size[4]['resources']['t_count']:,}" in page
    assert all(site_pages.sci(m["error"]["achieved_error"]) in page for m in r["members"].values())
    check_family_page_and_exports(tmp_path / "site", board, r, by_size)

    assert "<h2>Families</h2>" in (tmp_path / "site" / "rules.html").read_text()

    # The memo serves a family entry, and is not used once a stray file is there.
    monkeypatch.setattr(verify, "verify_submission_dir", lambda *a, **k: pytest.fail("not served from the memo"))
    again = site_data.load_board(repo, cache_dir=cache)
    assert again["entries"]["chain-b"]["receipt"] == board["entries"]["chain-b"]["receipt"]
    monkeypatch.undo()
    (entry / "stray.txt").write_text("x\n")
    assert board_memo.dependencies(entry, "chain-a", None) is None


def check_family_page_and_exports(site, board, receipt, by_size):
    page = (site / "families" / f"{FAMILY}.html").read_text()
    # T-count and T-depth; every circuit here uses no ancillas, so that axis gets a sentence and no chart.
    assert page.count("<svg class=\"chart sizechart\"") == 2 and "T-count against number of qubits" in page
    assert "<h3>Ancillas</h3><p>Every circuit uses no ancillas at every size.</p>" in page
    assert "stroke-dasharray=&quot;" not in page  # a quoting slip would draw the key's dashes solid
    assert "cannot prove" in page and "2 qubits (not scored)" in page and "At 3 qubits the family has several" in page
    # The chart and the table carry the worst member at each size, and the unscored size is hollow.
    for size, s in by_size.items():
        t = s["resources"]["t_count"]
        hollow = "" if s["scored"] else " (not scored)"
        assert f"chain-a: T-count {t:,} at {size} qubits{hollow}</title>" in page
        d = s["resources"]["t_depth"]
        assert (
            f"<span class=mstack>"
            f"<span class=mrow><span class=mlbl>T</span><span class=mval>{t:,}</span></span>"
            f"<span class=mrow><span class=mlbl>depth</span><span class=mval>{d:,}</span></span>"
            f"<span class=mrow><span class=mlbl>anc</span><span class=mval>0</span></span>"
            f"</span></td>"
        ) in page
    row = {sid: page.split("<h2>Entries</h2>")[1].split(f">{sid}</a>")[1].split("</tr>")[0] for sid in ("chain-a", "chain-b")}
    assert "record" in row["chain-b"] and "'Leads at'>3, 4 qubits</td>" in row["chain-b"] and "class='num lead'" in row["chain-b"]
    assert "record" not in row["chain-a"] and "'Leads at'>-</td>" in row["chain-a"]
    assert f"families/{FAMILY}.html" in (site / "index.html").read_text()
    assert f"families/{FAMILY}.html" in (site / "entries" / "chain-a.html").read_text()
    assert f"families/{FAMILY}.html" in (site / "sitemap.xml").read_text()

    rows = [x for x in json.loads((site / "leaderboard.json").read_text())["entries"] if x["submission_id"] == "chain-a"]
    assert [x["member"] for x in rows] == list(MEMBERS) and {x["family_id"] for x in rows} == {FAMILY}
    for x in rows:
        m = receipt["members"][x["member"]]
        assert (x["task_id"], x["size"], x["scored"]) == (m["task_id"], m["size"], m["scored"])
        assert all(x[k] == m["resources"][k] for k in ("t_count", "t_depth", "ancillas", "two_qubit_count"))
        assert x["achieved_error"] == pytest.approx(m["error"]["achieved_error"])
        assert x["rotation_count"] is None and x["on_frontier"] is False
    assert {x["member"] for x in rows if x["size"] == 3 and "t_count" in x["worst_at_size"]} == {
        k for k in ("3q-f1", "3q-f2") if receipt["members"][k]["resources"]["t_count"] == by_size[3]["resources"]["t_count"]}
    csv_rows = [x for x in csv.DictReader((site / "leaderboard.csv").open()) if x["submission_id"] == "chain-a"]
    assert [(x["member"], x["t_count"], x["worst_at_size"]) for x in csv_rows] == [
        (x["member"], str(x["t_count"]), " ".join(x["worst_at_size"])) for x in rows]
    b_rows = [x for x in json.loads((site / "leaderboard.json").read_text())["entries"] if x["submission_id"] == "chain-b"]
    assert [x["member"] for x in b_rows] == list(MEMBERS)
    assert all(x["scored"] is not None and x["on_frontier"] is True for x in b_rows)
    b_csv = [x for x in csv.DictReader((site / "leaderboard.csv").open()) if x["submission_id"] == "chain-b"]
    assert all(x["on_frontier"] == "True" and x["scored"] in ("True", "False") for x in b_csv)
    assert json.loads((site / "stats.json").read_text())["families"] == 1


def test_a_record_at_one_size_only_says_where_it_leads():
    e = lambda sid, *v: {"id": sid, "receipt": result(sid, *v)}  # noqa: E731
    board = {"baselines": [e("base", (1000, 1000, 1), (2000, 2000, 1))],
             "submissions": [e("small", (900, 1000, 1), (3000, 2000, 1)), e("tie", (1000, 1000, 1), (2000, 2000, 1))]}
    assert site_data.leading_sizes(board) == {"base": [10], "small": [8], "tie": [10]}
    board["submissions"].append(e("beaten", (1000, 1000, 1), (2001, 2000, 1)))
    assert "beaten" not in site_data.leading_sizes(board)


def test_the_size_chart_plots_from_zero_and_survives_all_zero_values():
    line = {"id": "<x>", "colour": "#000000", "baseline": True, "points": [(4, 0), (8, 0)]}
    svg = site_charts.size_chart_svg([line], "ancillas", "Ancillas", {4: False, 8: True})
    assert "&lt;x&gt;: Ancillas 0 at 4 qubits (not scored)" in svg and "<x>" not in svg and "nan" not in svg
    assert [site_charts._ceiling(v) for v in (0, 1, 3, 11, 26, 5001)] == [1, 1, 3, 15, 30, 6000]


def test_a_draft_family_takes_baselines_only(entry, family_suite, suite_dir, monkeypatch):
    draft = copy.deepcopy(family_suite)
    draft["families"][0]["status"] = "draft"
    monkeypatch.setattr(verify, "load_suite", lambda: draft)
    assert "is a draft" in reason(entry)
    assert verify.verify_submission_dir(entry)["passed"]  # what the board would say of a committed one
    draft["baselines"] = ["chain-a"]
    edit_envelope(entry, lambda e: e.update(baseline=True))
    assert verify.verify_submission_dir(entry, new_entry=True)["passed"]


def test_new_needs_one_circuit_for_every_member(family_suite, repo, tmp_path, gate_lists):
    gates = dict(gate_lists[12])
    del gates["4q"]
    with pytest.raises(SystemExit, match="needs one --member"):
        new(repo, tmp_path, "short", gates)
    with pytest.raises(SystemExit, match="is a family"):
        synth.main(["new", FAMILY, "x", "--gates", "g.json", "--author", "a", "--method", "m",
                    "--training-regime", "general"])
    with pytest.raises(SystemExit, match="is not a family"):
        synth.main(["new", family_suite["smoke_task"], "x", "--member", "2q=g.json", "--author", "a", "--method", "m",
                    "--training-regime", "general"])
    with pytest.raises(SystemExit, match="single tasks only"):
        synth.main(["targets", FAMILY])


# --- what the verifier refuses ---

def edit_envelope(d, change):
    env = json.loads((d / "submission.json").read_text())
    change(env)
    (d / "submission.json").write_text(json.dumps(env, indent=1) + "\n")


def rehash(d):
    """Make the envelope agree with the circuits, so that only the circuits are at fault."""
    hashes = {p.name: verify.sha256_file(p) for p in d.iterdir() if p.name != "submission.json"}
    edit_envelope(d, lambda env: env.update(artifact=verify.family_artifact(hashes)))


def reason(d):
    r = verify.verify_submission_dir(d, new_entry=True)
    assert not r["passed"] and "sizes" not in r
    return r["reason"]


def test_a_missing_member_or_an_extra_file_is_refused(entry):
    (entry / "circuit.4q.txt").rename(entry / "circuit.5q.txt")
    assert "missing ['circuit.4q.txt'], unexpected ['circuit.5q.txt']" in reason(entry)
    (entry / "circuit.5q.txt").rename(entry / "circuit.4q.txt")
    (entry / "extra.txt").write_text("x\n")
    assert "unexpected ['extra.txt']" in reason(entry)


def test_swapped_members_are_refused(entry):
    a, b = entry / "circuit.3q-f1.txt", entry / "circuit.3q-f2.txt"
    texts = a.read_text(), b.read_text()
    a.write_text(texts[1])
    b.write_text(texts[0])
    rehash(entry)
    assert "circuit.3q-f1.txt: the circuit names task" in reason(entry)
    # Relabelled to match, each circuit is simply wrong for the other field.
    a.write_text(texts[1].replace(task_id("3q-f2"), task_id("3q-f1")))
    b.write_text(texts[0].replace(task_id("3q-f1"), task_id("3q-f2")))
    rehash(entry)
    why = reason(entry)
    assert "member 3q-f1: error" in why and "member 3q-f2: error" in why and "4q" not in why


def test_one_member_over_epsilon_fails_the_entry_even_if_unscored(entry):
    p = entry / "circuit.2q.txt"
    p.write_text(verify.dumps_circuit(task_id("2q"), 2, [["T", 0]]))
    rehash(entry)
    assert reason(entry).startswith("member 2q: error")
    r = verify.verify_submission_dir(entry)
    assert [m for m, v in r["members"].items() if v["passed"]] == ["3q-f1", "3q-f2", "4q"]
    assert r["evidence"] == ["structurally_valid"]


@pytest.mark.parametrize("change, why", [
    (lambda e: e.update(family_id="lattice-evolution.other"), "unknown family id"),
    (lambda e: e.update(family_id=["x"]), "unknown family id"),
    (lambda e: e.pop("family_id"), "unknown family id"),
    (lambda e: e["task_ids"].pop(), "the family's members in order"),
    (lambda e: e["task_ids"].reverse(), "the family's members in order"),
    (lambda e: e.update(track_id="molecular-evolution"), "track_id"),
    (lambda e: e["artifact"].update(sha256="0" * 64), "does not match the circuit files"),
    (lambda e: e["artifact"]["files"].update({"circuit.2q.txt": "0" * 64}), "artifact.files"),
    (lambda e: e["artifact"].pop("files"), "artifact.files"),
    (lambda e: e["artifact"].update(kind="synthesis-circuit"), "circuit.txt is missing"),
    (lambda e: e.pop("training_regime"), "training_regime is required"),
    (lambda e: e.update(baseline=True), "baseline must be true exactly"),
])
def test_a_bad_envelope_is_refused(entry, change, why):
    edit_envelope(entry, change)
    assert why in reason(entry)


def test_a_symlinked_or_malformed_member_is_refused(entry, tmp_path):
    p = entry / "circuit.4q.txt"
    text = p.read_text()
    p.write_text(text + "\n")
    assert reason(entry).startswith("circuit.4q.txt: line")
    p.write_text(text[:-1])
    assert reason(entry) == "circuit.4q.txt: the file must end with a newline"
    p.unlink()
    (tmp_path / "elsewhere.txt").write_text(text)
    p.symlink_to(tmp_path / "elsewhere.txt")
    assert "must be a regular file" in reason(entry)


def test_a_member_is_not_a_task_of_its_own(entry, family_suite, tmp_path):
    raw = (entry / "circuit.4q.txt").read_bytes()
    d = tmp_path / "submissions" / "alone"
    d.mkdir(parents=True)
    (d / "circuit.txt").write_bytes(raw)
    env = json.loads((entry / "submission.json").read_text())
    env.update(submission_id="alone", task_ids=[f"{task_id('4q')}@{family_suite['version']}"],
               artifact={"kind": "synthesis-circuit", "path": "circuit.txt", "sha256": verify.sha256_bytes(raw)})
    (d / "submission.json").write_text(json.dumps(env))
    assert "unknown task" in reason(d)


@pytest.mark.parametrize("change", [
    lambda f: f["members"][1].update(scored=False),  # one of the two 3-qubit members
    lambda f: f["members"][0].update(size=5),
    lambda f: f["members"][0].update(label="Not A Label"),
    lambda f: f["members"][0].update(label="4q"),
    lambda f: f["members"][0].update(task_id=task_id("4q"), size=4, scored=True),
    lambda f: [m.update(scored=False) for m in f["members"]],
    lambda f: f.update(members=f["members"][-1:]),
    lambda f: f.update(track="molecular-evolution"),
    lambda f: f.update(status="closed"),
])
def test_a_malformed_family_in_the_suite_is_a_fault(family_suite, change):
    suite = copy.deepcopy(family_suite)
    assert verify.load_family(suite, FAMILY)
    change(suite["families"][0])
    with pytest.raises(RuntimeError, match="suite.json: family"):
        verify.load_family(suite, FAMILY)


# --- records ---

def result(sid, *sizes, unscored=(1, 1, 0)):
    """A passed family receipt with (t_count, t_depth, ancillas) at 8 and 10 qubits, and at 4 qubits unscored."""
    row = lambda size, scored, v: {"size": size, "scored": scored,  # noqa: E731
                                   "resources": dict(zip(frontier.OBJECTIVES, v))}
    return {"submission_id": sid, "passed": True, "task_role": "scored",
            "sizes": [row(4, False, unscored), *(row(n, True, v) for n, v in zip((8, 10), sizes))]}


BASE = result("base", (1000, 1000, 1), (2000, 2000, 1))


def level(*sizes, **kw):
    levels, _ = frontier.replay([BASE], [result("new", *sizes, **kw)], "0.05")
    return levels["new"]


def test_a_family_record_compares_every_scored_size_and_nothing_else():
    assert level((1000, 1000, 1), (1999, 2000, 1))["level"] == "record"
    assert level((999, 1000, 1), (3000, 2000, 1))["level"] == "record"  # a trade between sizes
    assert level((1000, 1000, 1), (2000, 2000, 1))["board_advancing"] is False  # a tie
    assert level((1000, 1000, 1), (2001, 2000, 1), unscored=(0, 0, 0))["level"] == "valid"
    assert level((999, 1000, 1), (1999, 2000, 1), unscored=(9, 9, 1))["level"] == "record"


def test_a_significant_record_gains_at_one_size_and_loses_little_at_the_others():
    one = level((950, 1000, 1), (2000, 2000, 1))
    assert one["level"] == "significant_record" and one["advances_at"] == {"t_count": [8]}
    assert one["reason"].startswith("at 8 qubits: T-count 950")
    assert level((951, 1000, 1), (2000, 2000, 1))["level"] == "record"
    # Exactly 5% worse on both axes at the other size is allowed, one gate more is not.
    assert level((950, 1000, 1), (2100, 2100, 1))["level"] == "significant_record"
    assert level((950, 1000, 1), (2101, 2000, 1))["level"] == "record"
    assert level((950, 1000, 1), (2000, 2101, 1))["level"] == "record"
    both = level((950, 1000, 1), (2000, 1900, 1))
    assert both["advances_by"] == ["t_count", "t_depth"]
    assert both["advances_at"] == {"t_count": [8], "t_depth": [10]}


def test_a_significant_record_needs_one_point_that_fits_its_ancillas_at_every_size():
    assert level((900, 1000, 1), (2000, 2000, 0))["level"] == "record"
    # One point supports the gain and another the other size: no single point supports both.
    other = result("other", (1200, 1200, 1), (1500, 1500, 1))
    levels, _ = frontier.replay([BASE, other], [result("new", (950, 1000, 1), (2101, 2000, 1))], "0.05")
    assert levels["new"]["level"] == "record"


def test_cells_use_the_most_ancillas_at_any_scored_size_and_sizes_must_match():
    a, b = result("a", (10, 10, 0), (10, 10, 2)), result("b", (20, 20, 0), (20, 20, 0), unscored=(1, 1, 3))
    cells = frontier.cell_frontiers([a, b], 2)
    assert [[e["submission_id"] for e in cells[k]] for k in (0, 1, 2)] == [["b"], ["b"], ["a", "b"]]
    with pytest.raises(ValueError, match="cannot be compared"):
        frontier.dominates(a, result("c", (1, 1, 1)))


# --- the checks around the verifier ---

def test_layout_accepts_the_two_kinds_of_entry_only():
    env, one = "submission.json", "circuit.txt"
    assert layout.problem([env, one]) is None
    assert layout.problem([env, "circuit.8q.txt", "circuit.10q-f1.txt"]) is None
    for names in ([env], [one], [env, "circuit.8q.txt"], [env, one, "circuit.8q.txt"], [env, one, "x"],
                  [env, "circuit.8q.txt", "circuit.10q.txt", "x"], [env, "circuit.8Q.txt", "circuit.10q.txt"],
                  ["circuit.8q.txt", "circuit.10q.txt"], [env, "circuit.-a.txt", "circuit.b.txt"]):
        assert layout.problem(names), names


def test_the_fingerprint_is_what_sha256sum_would_give():
    a, b = hashlib.sha256(b"a").hexdigest(), hashlib.sha256(b"b").hexdigest()
    assert layout.fingerprint({"circuit.txt": a}) == a
    want = hashlib.sha256(f"{b}  circuit.10q.txt\n{a}  circuit.8q.txt\n".encode()).hexdigest()
    assert layout.fingerprint({"circuit.8q.txt": a, "circuit.10q.txt": b}) == want


def test_the_scope_check_refuses_a_half_family(entry, repo, capsys):
    (entry / "circuit.txt").write_text("x\n")
    commit(repo)
    assert check_submission_scope.main(["--root", str(repo), "--base", "main"]) == 1
    assert "one circuit.<member>.txt per member" in capsys.readouterr().out
    assert any("circuit.2q.txt" in p for p in check_submission_tree.problems(repo))


def test_the_pre_commit_check_reads_every_member(entry, repo, capsys):
    git(repo, "add", "-A")
    assert check_pre_commit.main(["--root", str(repo), "--base", "main"]) == 0
    assert "5 staged submission file(s)" in capsys.readouterr().out
    p = entry / "circuit.3q-f2.txt"
    p.write_text(p.read_text() + "0 Q\n")
    git(repo, "add", "-A")
    assert check_pre_commit.main(["--root", str(repo), "--base", "main"]) == 1
    assert "circuit.3q-f2.txt: line" in capsys.readouterr().out


def test_a_fieldnote_may_name_a_family_or_a_member(suite_dir):
    ids = check_prose.suite_task_ids(str(suite_dir.parent))
    assert {FAMILY, task_id("4q")} <= ids and verify.SUITE_DIR == ROOT / "suite"


@pytest.mark.parametrize("text", ["[]", "null", '"x"', "{", '{"artifact": []}', '{"artifact": {"kind": ["x"]}}'])
def test_an_envelope_of_the_wrong_shape_is_refused_not_a_crash(entry, text):
    (entry / "submission.json").write_text(text)
    assert reason(entry)


def test_member_circuits_get_the_circuit_size_cap():
    big = check_size_budget.MAX_CIRCUIT_FILE_BYTES
    assert check_size_budget.file_cap("circuit.8q.txt") == big
    assert check_added_blobs.size_cap("submissions/a/circuit.8q.txt", 1, big, 2)[0] == big
    assert check_added_blobs.size_cap("submissions/a/circuit.8q.bin", 1, big, 2)[0] == 1


def test_a_family_is_a_duplicate_only_if_every_scored_circuit_is(entry, repo, suite_dir, monkeypatch):
    monkeypatch.setattr(check_pr_duplicates, "SUITE_FILE", str(suite_dir / "suite.json"))
    shutil.copytree(suite_dir, repo / "suite")
    commit(repo)
    git(repo, "branch", "-f", "main")
    copy_dir = repo / "submissions" / "chain-copy"
    shutil.copytree(entry, copy_dir)
    commit(repo)
    mine = {p: (repo / p).read_bytes() for p in check_pr_duplicates.changed_circuits(str(repo), "main")}
    assert len(mine) == 4
    on_base = check_pr_duplicates.base_circuits(str(repo), "main")
    found = check_pr_duplicates.base_collisions(check_pr_duplicates.fingerprints(mine), on_base)
    assert found == [("submissions/chain-copy/", "submissions/chain-a/")]
    assert "the same gates at every scored size" in check_pr_duplicates.verdict([], 1, {}, found)[1][0]
    assert any("duplicate" in p for p in check_submission_tree.problems(repo))
    # An unscored circuit does not make a new entry.
    p = copy_dir / "circuit.2q.txt"
    p.write_bytes(p.read_bytes() + b"0 T\n")
    mine["submissions/chain-copy/circuit.2q.txt"] = p.read_bytes()
    assert check_pr_duplicates.base_collisions(check_pr_duplicates.fingerprints(mine), on_base) == found
    assert any("at every scored size" in p for p in check_submission_tree.problems(repo))
    # A scored one does.
    p = copy_dir / "circuit.4q.txt"
    p.write_bytes(p.read_bytes() + b"0 T\n")
    mine["submissions/chain-copy/circuit.4q.txt"] = p.read_bytes()
    assert check_pr_duplicates.base_collisions(check_pr_duplicates.fingerprints(mine), on_base) == []
    assert check_submission_tree.problems(repo) == []


def test_an_entry_that_moves_nothing_is_flagged(entry, repo, tmp_path, monkeypatch, capsys):
    commit(repo)
    git(repo, "branch", "-f", "main")
    monkeypatch.setattr(verify, "ROOT", repo)
    monkeypatch.setattr(verify, "verifier_hashes", lambda: {})
    copy_dir = repo / "submissions" / "chain-copy"
    shutil.copytree(entry, copy_dir)
    edit_envelope(copy_dir, lambda e: e.update(submission_id="chain-copy"))
    commit(repo)
    assert verify_changed.main(["--root", str(repo), "--base", "main"]) == 0
    assert "would not move the frontier: chain-a" in capsys.readouterr().out
