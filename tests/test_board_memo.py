"""The board's receipt memo reuses a receipt only while nothing it depends on has changed (site/board_memo.py).

Each test copies the verifier's files, the suite and a few committed entries, one for each path the verifier takes,
into a temporary tree, points the verifier at it, changes one input, and checks which entries are verified again.
"""

import ast
import json
import pathlib
import re
import shutil

import pytest

import board_memo
import envelope_schema
import site_data
import verify

ROOT = pathlib.Path(__file__).resolve().parent.parent

# One committed entry per path, on cheap tasks where one exists.
EXACT = "baseline-h2-4q-parity-ancillas"                 # a baseline, on the smoke task
EXACT_B = "hubbard-2x2-8q-ffft-splitting-word-choice"     # another exact entry, on another task
MIXED = "baseline-h4-chain-8q-multirate-mixed"            # a circuit with mixtures, checked exactly
BOUND = "baseline-tfim-10x10-100q-suzuki4-certified"      # a formula, checked by a bound
FAMILY = "hubbard-chain-family-fitted-splitting"          # a family entry
ENTRIES = (EXACT, EXACT_B, MIXED, BOUND, FAMILY)
ALL = frozenset(ENTRIES)


def _task_of(sid):
    """The task of an entry, or a family entry's family."""
    env = json.loads((ROOT / "submissions" / sid / "submission.json").read_text())
    return env.get("family_id") or env["task_ids"][0].partition("@")[0]


@pytest.fixture
def tree(tmp_path, monkeypatch):
    """A copy of the verifier's inputs and of ENTRIES, with the verifier reading it."""
    root = tmp_path / "repo"
    for rel in (*verify.VERIFIER_FILES, "uv.lock", "pyproject.toml", ".python-version"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, root / rel)
    shutil.copytree(ROOT / "schemas", root / "schemas", dirs_exist_ok=True)
    shutil.copytree(ROOT / "suite" / "tasks", root / "suite" / "tasks", dirs_exist_ok=True)
    for sid in ENTRIES:
        shutil.copytree(ROOT / "submissions" / sid, root / "submissions" / sid)
    monkeypatch.setattr(verify, "ROOT", root)
    monkeypatch.setattr(verify, "SUITE_DIR", root / "suite")
    monkeypatch.setattr(verify, "TASKS_DIR", root / "suite" / "tasks")
    monkeypatch.setattr(envelope_schema, "SCHEMAS", root / "schemas")
    return root


def fake_receipt(d):
    """What the memo needs of a receipt, without verifying anything: the tests of the key run in milliseconds."""
    return {"suite_version": verify.load_suite()["version"], "manifest_sha256": None,
            "evaluator_sha256": verify.verifier_hashes(), "passed": True, "id": pathlib.Path(d).name}


def build(root, cache, verify_dir=fake_receipt, **kw):
    """One build's receipts, as load_board gets them, and the entries it verified."""
    memo = board_memo.Memo(cache, root, verify.load_suite(), site_data.memo_key_paths(), **kw)
    receipts, verified = {}, set()
    for d in sorted((root / "submissions").iterdir()):
        hit = memo.lookup(d.name, d)
        if hit is None:
            verified.add(d.name)
            hit = verify_dir(d)
            memo.store(d.name, hit)
        receipts[d.name] = hit
    return receipts, verified, memo


def warm(root, cache):
    _, verified, _ = build(root, cache)
    assert verified == ALL
    _, verified, _ = build(root, cache)
    assert verified == set()


def edit_json(path, fn):
    data = json.loads(path.read_text())
    fn(data)
    path.write_text(json.dumps(data, indent=1) + "\n")


def edit_suite(root, fn):
    edit_json(root / "suite" / "suite.json", fn)


def repin(root):
    """Pin every task file in MANIFEST.json and MANIFEST.json in suite.json, as the suite builder does."""
    tasks = root / "suite" / "tasks"
    edit_json(tasks / "MANIFEST.json", lambda m: [e.update(sha256=verify.sha256_file(tasks / f"{t}.json"))
                                                  for t, e in m["tasks"].items()])
    edit_suite(root, lambda s: s.update(tasks_manifest_sha256=verify.sha256_file(tasks / "MANIFEST.json")))


def edit_task(root, tid, **fields):
    """Change a task's fields in its file, its MANIFEST.json entry and its suite.json entry, and re-pin."""
    edit_json(root / "suite" / "tasks" / f"{tid}.json", lambda t: t.update(fields))
    edit_json(root / "suite" / "tasks" / "MANIFEST.json",
              lambda m: m["tasks"][tid].update({k: v for k, v in fields.items() if k in m["tasks"][tid]}))
    edit_suite(root, lambda s: [t.update({k: v for k, v in fields.items() if k in t}) for t in s["tasks"]
                                if t["id"] == tid])
    repin(root)


def append(path, text="\n# a change\n"):
    path.write_text(path.read_text() + text)


def members_of(root, family_id):
    suite = json.loads((root / "suite" / "suite.json").read_text())
    return [m["task_id"] for f in suite["families"] if f["id"] == family_id for m in f["members"]]


# --- which entries a change recomputes ---

def test_every_entry_is_on_the_path_it_was_picked_for(tree):
    ctx = board_memo.Context(tree, verify.load_suite(), site_data.memo_key_paths())
    runs = {}
    for sid in ENTRIES:
        _, _, deps = board_memo.dependencies(tree / "submissions" / sid, sid, ctx)
        assert "whole" not in deps["verifier"], sid
        runs[sid] = {f for f in board_memo.PATH_MODULES
                     if isinstance(deps["verifier"][f], str) or deps["verifier"][f][0] == "reachable"}
    assert runs == {EXACT: set(), EXACT_B: set(), FAMILY: set(), MIXED: {"verify/mixtures.py"},
                    BOUND: {"verify/certified.py", "verify/mixtures.py"}}


def test_a_change_to_a_tasks_caps_recomputes_only_its_entries(tree, tmp_path):
    cache = tmp_path / "memo"
    warm(tree, cache)
    task = json.loads((tree / "suite" / "tasks" / f"{_task_of(EXACT)}.json").read_text())
    edit_task(tree, _task_of(EXACT), max_gates=task["max_gates"] + 1)
    assert build(tree, cache)[1] == {EXACT}
    edit_task(tree, _task_of(BOUND), max_work=json.loads(
        (tree / "suite" / "tasks" / f"{_task_of(BOUND)}.json").read_text()).get("max_work", 0) + 1)
    assert build(tree, cache)[1] == {BOUND}
    # A change to a family member's task, or to the family in suite.json, recomputes the family's entries.
    member = members_of(tree, _task_of(FAMILY))[0]
    edit_task(tree, member, max_gates=json.loads((tree / "suite" / "tasks" / f"{member}.json").read_text())["max_gates"] - 1)
    assert build(tree, cache)[1] == {FAMILY}
    edit_suite(tree, lambda s: [f.update(description=f["description"] + ".") for f in s["families"]
                                if f["id"] == _task_of(FAMILY)])
    assert build(tree, cache)[1] == {FAMILY}
    # The suite.json entry of a task, its description included, is read with it.
    edit_suite(tree, lambda s: [t.update(description=t["description"] + ".") for t in s["tasks"]
                                if t["id"] == _task_of(EXACT_B)])
    assert build(tree, cache)[1] == {EXACT_B}


@pytest.mark.parametrize("rel, expected", [
    ("verify/verify.py", ALL),
    ("verify/hamiltonian.py", ALL),
    ("verify/frontier.py", ALL),
    ("verify/layout.py", ALL),
    ("verify/envelope_schema.py", ALL),
    ("verify/certified.py", {BOUND}),
    ("verify/mixtures.py", {BOUND, MIXED}),
])
def test_a_change_to_a_verifier_module_recomputes_the_entries_whose_path_runs_it(tree, tmp_path, rel, expected):
    cache = tmp_path / "memo"
    warm(tree, cache)
    if rel == "verify/frontier.py":
        fp = tree / rel
        fp.write_text(fp.read_text().replace('OBJECTIVES = ("t_count", "t_depth", "ancillas")',
                                             'OBJECTIVES = ("t_count", "ancillas", "t_depth")', 1))
    elif rel in ("verify/certified.py", "verify/mixtures.py"):
        append(tree / rel, "\n_MEMO_SENTINEL = 1\n")
    else:
        append(tree / rel)
    assert build(tree, cache)[1] == expected


def test_a_change_to_the_names_another_path_reads_recomputes_every_entry(tree, tmp_path, monkeypatch):
    cache = tmp_path / "memo"
    warm(tree, cache)
    # An entry whose path runs the module holds its file instead, which this does not change.
    monkeypatch.setattr(verify.certified, "MAGIC", "synthesis-formula 2")
    assert build(tree, cache)[1] == ALL - {BOUND}
    monkeypatch.undo()
    monkeypatch.setattr(verify, "ROOT", tree)
    monkeypatch.setattr(verify, "SUITE_DIR", tree / "suite")
    monkeypatch.setattr(verify, "TASKS_DIR", tree / "suite" / "tasks")
    monkeypatch.setattr(envelope_schema, "SCHEMAS", tree / "schemas")
    assert build(tree, cache)[1] == set()  # the earlier receipts are still there
    monkeypatch.setattr(verify.mixtures, "Mixture", type("Mixture", (str,), {}))
    assert build(tree, cache)[1] == ALL - {BOUND, MIXED}


def test_a_module_that_does_more_than_define_names_is_read_on_every_path(tree, tmp_path):
    cache = tmp_path / "memo"
    warm(tree, cache)
    append(tree / "verify" / "mixtures.py", "\nimport numpy\nnumpy.seterr(all='raise')\n")
    assert build(tree, cache)[1] == ALL
    assert board_memo.module_is_inert((ROOT / "verify" / "certified.py").read_text())
    assert board_memo.module_is_inert((ROOT / "verify" / "mixtures.py").read_text())
    for source in ("import verify\n", "x.y = 1\n", "f()\n", "if True:\n    X = 1\n", "a, b = 1, 2\n"):
        assert not board_memo.module_is_inert(source), source


def test_a_change_to_an_entrys_files_recomputes_that_entry(tree, tmp_path):
    cache = tmp_path / "memo"
    warm(tree, cache)
    append(tree / "submissions" / EXACT_B / "submission.json", " ")
    assert build(tree, cache)[1] == {EXACT_B}
    member = next((tree / "submissions" / FAMILY).glob("circuit.*.txt"))
    member.write_bytes(member.read_bytes() + b"\n")
    assert build(tree, cache)[1] == {FAMILY}
    # A stray file: the entry is not memoized at all.
    (tree / "submissions" / EXACT / "notes.txt").write_text("x\n")
    assert build(tree, cache)[1] == {EXACT}
    assert build(tree, cache)[1] == {EXACT}


def test_suite_metadata_no_receipt_reads_recomputes_nothing(tree, tmp_path):
    cache = tmp_path / "memo"
    warm(tree, cache)

    def unread(s):
        s["tracks"] = {**s["tracks"], "new-track": "A track that has no task yet"}
        s["significance_bar_status"] += " (revised)"
        s["baselines_status"] += "."
        s["method_tags_status"] += "."
        s["dense_op_caps_status"] += "."
        s["method_tags"]["a-new-tag"] = "a tag no entry uses"

    edit_suite(tree, unread)
    assert build(tree, cache)[1] == set()
    # A version bump that keeps every earlier version, as a suite release does.
    edit_suite(tree, lambda s: s.update(version="9.9.9", compatible_versions=[*s["compatible_versions"], s["version"]]))
    receipts, verified, _ = build(tree, cache)
    assert verified == set()
    assert {r["suite_version"] for r in receipts.values()} == {"9.9.9"}
    # A new task, with its file, manifest entry and pin; another baseline id.
    tasks = tree / "suite" / "tasks"
    new_id = _task_of(EXACT) + "-copy"
    data = json.loads((tasks / f"{_task_of(EXACT)}.json").read_text())
    (tasks / f"{new_id}.json").write_text(json.dumps({**data, "id": new_id}, indent=1) + "\n")
    edit_json(tasks / "MANIFEST.json", lambda m: m["tasks"].update({new_id: dict(m["tasks"][_task_of(EXACT)])}))
    edit_suite(tree, lambda s: (s["tasks"].append({**next(t for t in s["tasks"] if t["id"] == _task_of(EXACT)),
                                                   "id": new_id}), s["baselines"].append("baseline-not-here")))
    repin(tree)
    assert build(tree, cache)[1] == set()
    # A pin of another schema in PINS.json.
    edit_json(tree / "schemas" / "PINS.json", lambda p: p.update({"another.schema.json": "0" * 64}))
    assert build(tree, cache)[1] == set()


def test_suite_fields_a_receipt_reads_recompute_the_entries_that_read_them(tree, tmp_path):
    cache = tmp_path / "memo"
    warm(tree, cache)
    # Every receipt reads the numerical margin and the qubit cap.
    edit_suite(tree, lambda s: s["numerical_margin"].update(floor=s["numerical_margin"]["floor"] * 2))
    assert build(tree, cache)[1] == ALL
    edit_suite(tree, lambda s: s.update(max_total_qubits=s["max_total_qubits"] + 1))
    assert build(tree, cache)[1] == ALL
    # A key no list names yet is read whole.
    edit_suite(tree, lambda s: s.update(a_new_rule=1))
    assert build(tree, cache)[1] == ALL
    # Whether an id is a baseline.
    edit_suite(tree, lambda s: s["baselines"].remove(EXACT))
    assert build(tree, cache)[1] == {EXACT}
    # A version no longer accepted, then accepted again.
    declared = json.loads((tree / "submissions" / EXACT_B / "submission.json").read_text())["challenge_version"]
    edit_suite(tree, lambda s: s.update(compatible_versions=[v for v in s["compatible_versions"] if v != declared]))
    first = build(tree, cache)[1]
    assert EXACT_B in first
    edit_suite(tree, lambda s: s["compatible_versions"].append("0.0.1"))  # the reason names the versions accepted
    assert build(tree, cache)[1] == first
    # A tag an entry declares, gone from the vocabulary.
    env = json.loads((tree / "submissions" / EXACT_B / "submission.json").read_text())
    tag = env["method"]["tags"][0]
    users = {sid for sid in ENTRIES if tag in json.loads(
        (tree / "submissions" / sid / "submission.json").read_text())["method"].get("tags", [])}
    edit_suite(tree, lambda s: s["method_tags"].pop(tag))
    assert build(tree, cache)[1] == users
    # The envelope schema.
    append(tree / "schemas" / "submission.schema.json", "\n")
    edit_json(tree / "schemas" / "PINS.json",
              lambda p: p.update({"submission.schema.json": verify.sha256_file(tree / "schemas" / "submission.schema.json")}))
    assert build(tree, cache)[1] == ALL


def test_the_environment_recomputes_every_entry(tree, tmp_path, monkeypatch):
    cache = tmp_path / "memo"
    warm(tree, cache)
    # Dev-only lockfile changes do not invalidate verified receipts.
    append(tree / "uv.lock")
    assert build(tree, cache)[1] == set()
    real = board_memo.environment
    monkeypatch.setattr(board_memo, "environment", lambda r, p: {**real(r, p), "numpy": "0.0.0"})
    assert build(tree, cache)[1] == ALL
    monkeypatch.setattr(board_memo, "environment", lambda r, p: {**real(r, p), "mpmath": "0.0.0"})
    assert build(tree, cache)[1] == ALL
    # A file added to memo_key_paths is in every key.
    monkeypatch.setattr(board_memo, "environment", real)
    extra = tree / "verify" / "verify_changed.py"
    extra.write_text("one\n")
    keys = site_data.memo_key_paths
    monkeypatch.setattr(site_data, "memo_key_paths", lambda: (*keys(), "verify/verify_changed.py"))
    assert build(tree, cache)[1] == ALL
    extra.write_text("two\n")
    assert build(tree, cache)[1] == ALL


def test_frontier_replay_edit_and_dead_certified_helper_keep_memo_valid(tree, tmp_path):
    cache = tmp_path / "memo"
    warm(tree, cache)
    # Editing replay / adding an uncalled helper in frontier.py keeps every receipt valid.
    append(tree / "verify" / "frontier.py", "\ndef _unused_rule_helper():\n    return 42\n")
    assert build(tree, cache)[1] == set()
    # Adding an uncalled helper at the end of certified.py keeps every receipt valid.
    append(tree / "verify" / "certified.py", "\ndef _unused_certified_helper():\n    return 99\n")
    assert build(tree, cache)[1] == set()
    # Changing frontier.OBJECTIVES (which verify.py actually reads) invalidates every entry.
    fp = tree / "verify" / "frontier.py"
    src = fp.read_text()
    old = 'OBJECTIVES = ("t_count", "t_depth", "ancillas")'
    new = 'OBJECTIVES = ("t_count", "ancillas", "t_depth")'
    assert old in src
    fp.write_text(src.replace(old, new, 1))
    assert build(tree, cache)[1] == ALL


def test_the_names_verify_py_reads_from_frontier_are_in_always_sliced_modules():
    tree = ast.parse((ROOT / "verify" / "verify.py").read_text())
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "frontier":
            used.add(node.attr)
    assert used <= set(board_memo.ALWAYS_SLICED_MODULES["verify/frontier.py"])


def test_a_misplaced_or_stale_memo_file_is_never_served(tree, tmp_path):
    cache = tmp_path / "memo"
    warm(tree, cache)
    files = sorted(cache.glob("*.json"))
    for f in files:  # every file holds another entry's memo
        data = json.loads(f.read_text())
        data["receipt"]["evaluator_sha256"]["verify/verify.py"] = "0" * 64
        f.write_text(json.dumps(data))
    assert build(tree, cache)[1] == ALL
    for f in sorted(cache.glob("*.json")):
        data = json.loads(f.read_text())
        data["deps"]["envelope_sha256"] = "0" * 64
        f.write_text(json.dumps(data))
    assert build(tree, cache)[1] == ALL


def test_a_format_3_memo_is_taken_once_then_kept_in_format_4(tree, tmp_path):
    """The first build after this change reads the memo the last build saved, instead of starting cold."""
    cache = tmp_path / "memo"
    cache.mkdir()
    ctx = board_memo.Context(tree, verify.load_suite(), site_data.memo_key_paths())
    for sid in ENTRIES:
        d = tree / "submissions" / sid
        receipt = fake_receipt(d)
        (cache / f"{board_memo.legacy_key(d, sid, ctx)}.json").write_text(json.dumps(receipt))
    receipts, verified, memo = build(tree, cache)
    assert verified == set() and memo.stats["adopted"] == len(ENTRIES)
    assert memo.prune() == len(ENTRIES)  # the format-3 files
    assert build(tree, cache)[1] == set()
    # A format-3 file from before a change to the verifier is not taken.
    shutil.rmtree(cache)
    cache.mkdir()
    for sid in ENTRIES:
        d = tree / "submissions" / sid
        (cache / f"{board_memo.legacy_key(d, sid, ctx)}.json").write_text(json.dumps(fake_receipt(d)))
    append(tree / "verify" / "certified.py")
    assert build(tree, cache)[1] == ALL


def test_cold_recomputes_everything_and_prune_keeps_only_what_was_used(tree, tmp_path):
    cache = tmp_path / "memo"
    warm(tree, cache)
    (cache / ("0" * 64 + ".json")).write_text("{}\n")
    _, verified, memo = build(tree, cache, cold=True)
    assert verified == ALL
    assert memo.prune() == 1
    assert len(list(cache.glob("*.json"))) == len(ENTRIES)
    append(tree / "verify" / "certified.py", "\n_MEMO_SENTINEL = 1\n")
    _, verified, memo = build(tree, cache)
    assert verified == {BOUND} and memo.prune() == 1


# --- a reused receipt is the receipt a fresh run gives ---

def test_a_reused_receipt_equals_a_fresh_one_after_changes_it_does_not_depend_on(tree, tmp_path):
    """The memo's claim, checked against the real verifier on one entry of each path."""
    cache = tmp_path / "memo"
    picked = tree / "picked"
    picked.mkdir()
    for sid in ENTRIES:
        (tree / "submissions" / sid).rename(picked / sid)
    (tree / "submissions").rmdir()
    picked.rename(tree / "submissions")
    first, verified, _ = build(tree, cache, verify.verify_submission_dir)
    assert verified == ALL and all(r["passed"] for r in first.values())

    # The suite moves on: a release, another task's caps, the text of the tracks, another schema's pin.
    edit_suite(tree, lambda s: s.update(version="9.9.9", compatible_versions=[*s["compatible_versions"], s["version"]]))
    edit_suite(tree, lambda s: s.update(tracks={**s["tracks"], "new-track": "x"}))
    task = json.loads((tree / "suite" / "tasks" / f"{_task_of(EXACT_B)}.json").read_text())
    edit_task(tree, _task_of(EXACT_B), max_gates=task["max_gates"] + 1)
    edit_json(tree / "schemas" / "PINS.json", lambda p: p.update({"another.schema.json": "0" * 64}))
    reused, verified, _ = build(tree, cache, verify.verify_submission_dir)
    assert verified == {EXACT_B}
    for sid in ALL - {EXACT_B}:
        fresh = verify.verify_submission_dir(tree / "submissions" / sid)
        assert board_memo._same(reused[sid], fresh) == [], sid
        assert list(reused[sid]) == list(fresh) and reused[sid]["suite_version"] == "9.9.9"

    # A module the exact path does not run changes.
    append(tree / "verify" / "certified.py", "\n_MEMO_SENTINEL = 1\n")
    memo = board_memo.Memo(cache, tree, verify.load_suite(), site_data.memo_key_paths())
    assert memo.lookup(BOUND, tree / "submissions" / BOUND) is None
    reused = memo.lookup(EXACT, tree / "submissions" / EXACT)
    fresh = verify.verify_submission_dir(tree / "submissions" / EXACT)
    assert board_memo._same(reused, fresh) == [] and list(reused) == list(fresh)
    assert reused["evaluator_sha256"] == verify.verifier_hashes() != first[EXACT]["evaluator_sha256"]


def test_the_audit_finds_a_receipt_that_differs_from_a_fresh_one(tree, tmp_path):
    cache, fresh = tmp_path / "memo", tmp_path / "fresh"
    fresh.mkdir()
    first, _, _ = build(tree, cache)
    for sid, r in first.items():
        (fresh / f"{sid}.receipt.json").write_text(json.dumps(r))
    suite = verify.load_suite()
    assert board_memo.audit(cache, fresh, tree, suite, site_data.memo_key_paths()) == (len(ENTRIES), [])
    (fresh / f"{EXACT}.receipt.json").write_text(json.dumps({**first[EXACT], "passed": False}))
    compared, bad = board_memo.audit(cache, fresh, tree, suite, site_data.memo_key_paths())
    assert compared == len(ENTRIES) and [sid for sid, _ in bad] == [EXACT]
    assert board_memo._same({"x": 1.0, "verify_seconds": 1}, {"x": 1.0, "verify_seconds": 2}) == []
    assert board_memo._same({"x": 1}, {"x": True}) != []


# Two receipts of h4-chain-8q-fitted-angles-pauli-merging from one machine, one computed with a BLAS thread per core
# and one with a single thread (issue #429): the last bits of every float figure differ.
NOISY = ({"epsilon_target": 0.001, "achieved_error": 0.0009978475106147968,
          "numerical_lower_bound": 0.0009978473863660445, "numerical_margin": 8.401210998765734e-10,
          "numerical_upper_bound": 0.0009978483507358967, "optimal_global_phase": -2.62162319730195,
          "unitarity_drift": 6.31242060382581e-13, "phase_search": "fast"},
         {"epsilon_target": 0.001, "achieved_error": 0.0009978475105628943,
          "numerical_lower_bound": 0.0009978473863656823, "numerical_margin": 8.401209652778637e-10,
          "numerical_upper_bound": 0.0009978483506838595, "optimal_global_phase": -2.6216231973020783,
          "unitarity_drift": 6.312420622795058e-13, "phase_search": "fast"})


def test_the_audit_takes_last_bit_noise_in_an_error_block_and_nothing_else():
    a, b = NOISY
    receipt = {"passed": True, "resources": {"t_count": 10, "toffoli_equivalents": 2.5}, "verify_seconds": 1.0}
    assert board_memo._same({**receipt, "error": a}, {**receipt, "error": b}) == []
    family = {"members": {"6q": {"error": a, "verify_seconds": 1.0}}}
    assert board_memo._same(family, {"members": {"6q": {"error": b, "verify_seconds": 2.0}}}) == []
    # A real change to a figure, a verdict or anything outside an error block is found.
    eps = a["epsilon_target"]
    for k in ("achieved_error", "numerical_upper_bound", "numerical_margin", "unitarity_drift"):
        moved = {**a, k: a[k] + 2 * board_memo.FLOAT_TOL * eps}
        assert board_memo._same({"error": a}, {"error": moved}) == [f"/error/{k}: {a[k]!r} and {moved[k]!r}"]
    assert board_memo._same({**receipt, "error": a}, {**receipt, "passed": False, "error": a}) != []
    assert board_memo._same({"error": a}, {"error": {**a, "epsilon_target": eps * (1 + 1e-12)}}) != []
    assert board_memo._same({"error": a}, {"error": {**a, "phase_search": "exhaustive"}}) != []
    noise = {**receipt, "resources": {"t_count": 10, "toffoli_equivalents": 2.5 + 1e-15}}
    assert board_memo._same(receipt, noise) != []
    assert board_memo._same({"error": a}, {"error": {**a, "achieved_error": float("nan")}}) != []
    # The tolerance covers what the margin can move by on a passing entry, ten times a drift of at most the unitarity
    # tolerance, on every task, and stays a millionth of epsilon.
    suite = verify.load_suite()
    tasks = [json.loads(p.read_text()) for p in (ROOT / "suite" / "tasks").glob("*.json") if p.name != "MANIFEST.json"]
    reach = suite["numerical_margin"]["drift_factor"] * suite["numerical_unitarity_tol"]
    # (A block-encoding task has a delta and no dense simulation, so no drift.)
    assert all(reach <= board_memo.FLOAT_TOL * t["epsilon"] * (1 + 1e-9) for t in tasks if "epsilon" in t)
    assert board_memo.FLOAT_TOL <= 1e-6


# Two receipts of one member of heisenberg-chain-pyzx-default, with the same verifier code, from two of the board's
# builds on GitHub's runners (27 December 2026): the drift moved by 8%, and the margin and the bound with it.
CROSS_RUNNER = ({"epsilon_target": 0.001, "numerical_upper_bound": 0.000977806349999772,
                 "numerical_margin": 3.5399301857468197e-09, "unitarity_drift": 2.413501857468197e-11},
                {"epsilon_target": 0.001, "numerical_upper_bound": 0.000977806370275695,
                 "numerical_margin": 3.560187757550392e-09, "unitarity_drift": 2.6160775755039217e-11})


def test_the_audit_takes_the_noise_between_two_runners():
    a, b = CROSS_RUNNER
    assert board_memo._same({"error": a}, {"error": b}) == []
    assert board_memo._same({"error": a}, {"error": {**b, "numerical_upper_bound": 0.000977808}}) != []


def test_the_audit_inherits_scale_into_nested_error_dicts_and_tolerates_block_error_drift():
    # reverify run 52459315552: mpmath_recheck/bound inherits delta_target from its parent error dict.
    be_a = {"delta_target": 0.01, "mpmath_recheck": {"passed": True, "bound": 0.0027648419495854143}}
    be_b = {"delta_target": 0.01, "mpmath_recheck": {"passed": True, "bound": 0.0027648419506169086}}
    assert board_memo._same({"error": be_a}, {"error": be_b}) == []
    # A real change in the nested bound or verdict is still caught.
    assert board_memo._same({"error": be_a}, {"error": {**be_b, "mpmath_recheck": {"passed": True, "bound": 0.0028}}}) != []
    assert board_memo._same({"error": be_a}, {"error": {**be_b, "mpmath_recheck": {"passed": False, "bound": be_b["mpmath_recheck"]["bound"]}}}) != []
    # reverify run 52459315552: ring100-paired-singlets (4240 steps, 100 qubits).
    r_a = {"epsilon_target": 0.001, "achieved_error": 0.0008805898246728382, "block_error": 8.487422637444514e-05}
    r_b = {"epsilon_target": 0.001, "achieved_error": 0.0008805920280159563, "block_error": 8.487642971756324e-05}
    assert board_memo._same({"error": r_a}, {"error": r_b}) == []
    assert board_memo._same({"error": r_a}, {"error": {**r_b, "achieved_error": 0.0009}}) != []


# --- the lists in board_memo.py stay true to what the verifier reads ---

VERIFIER_MODULES = [f for f in verify.VERIFIER_FILES if f.endswith(".py")]
_SUITE = r'(?:\bsuite|load_suite\(\))'
SUITE_READ = _SUITE + r'''(?:\[["'](\w+)["']\]|\.get\(["'](\w+)["'])'''
# Any other use of the suite's dictionary: a computed key, items(), keys() or values().
SUITE_OTHER = _SUITE + r'''(?:\[(?!["'])|\.(?:items|keys|values)\b|\.get\((?!["']))'''


def test_every_key_of_suite_json_a_verifier_module_reads_is_in_the_key():
    """A new read of suite.json fails here until board_memo.py says how the key holds it."""
    read, other = set(), []
    for rel in VERIFIER_MODULES:
        text = (ROOT / rel).read_text()
        read |= {a or b for a, b in re.findall(SUITE_READ, text)}
        other += [f"{rel}: {m}" for m in re.findall(SUITE_OTHER, text)]
    assert other == [], "suite.json read other than by a literal key: the key cannot tell what is read"
    assert read and not read & board_memo.UNREAD_SUITE_KEYS
    assert read - board_memo.NARROWED_SUITE_KEYS == {"max_total_qubits", "numerical_margin", "numerical_unitarity_tol"}
    suite = json.loads((ROOT / "suite" / "suite.json").read_text())
    assert board_memo.UNREAD_SUITE_KEYS <= set(suite)


def test_the_names_verify_py_reads_from_a_path_module_are_known():
    """verify.py reads these from certified.py and mixtures.py. Those it reads on a path that does not run the module
    must be in PATH_MODULES; a new one fails here until it is placed."""
    tree = ast.parse((ROOT / "verify" / "verify.py").read_text())
    used = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in ("certified",
                                                                                                         "mixtures"):
            used.setdefault(node.value.id, set()).add(node.attr)
    # Read only once the path runs the module: a formula's task or file, or a circuit with mixtures.
    only_when_run = {"certified": {"certify", "has_mixtures", "parse", "resources", "Segmented", "structure",
                                   "WorkCap"},
                     "mixtures": {"aligned", "delta", "dumps", "from_pairs", "matrix", "parse", "RUN_TOKEN_RE", "slack"}}
    for name, attrs in used.items():
        listed = set(board_memo.PATH_MODULES[f"verify/{name}.py"])
        assert attrs == listed | only_when_run[name], name
        assert not listed & only_when_run[name]
    # The other verifier modules import no path module but certified.py importing mixtures.py, which the key covers.
    for rel in VERIFIER_MODULES:
        names = {a.name for n in ast.walk(ast.parse((ROOT / rel).read_text())) if isinstance(n, ast.Import)
                 for a in n.names} | {n.module for n in ast.walk(ast.parse((ROOT / rel).read_text()))
                                      if isinstance(n, ast.ImportFrom)}
        imports = names & {"certified", "mixtures"}
        # local_blocks.py imports certified.py inside the functions certified.py calls, and is held whole on every path.
        assert imports == {"verify/verify.py": {"certified", "mixtures"}, "verify/certified.py": {"mixtures"},
                           "verify/local_blocks.py": {"certified"}}.get(rel, set()), rel


def test_the_schema_pin_is_the_only_one_the_verifier_reads():
    # blobs.py also checks the pin of the schema of suite/blobs.json. That pin, and that schema, can only make the pin
    # file load or raise, never change a verdict, so the key holds the envelope schema's pin alone.
    for rel in VERIFIER_MODULES:
        text = (ROOT / rel).read_text()
        # block_encoding.py reads its declaration schema, a verifier file whole, whose pin the memo checks when it starts.
        assert re.findall(r"envelope_schema\.load\(([^)]*)\)", text) in (
            [], [""], *([["SCHEMA_NAME"]] if rel == "verify/blobs.py" else []),
            *([['"block_encoding_declaration.schema.json"']] if rel == "verify/block_encoding.py" else [])), rel
        assert "PINS.json" not in text or rel in ("verify/envelope_schema.py", "verify/verify.py", "verify/blobs.py"), rel


def test_the_keys_the_memo_narrows_are_read_where_it_says():
    """Each read of a key the memo holds in part, by the function of verify.py that reads it. A new read fails here
    until board_memo._suite_view is checked against it."""
    src = (ROOT / "verify" / "verify.py").read_text()
    reads = {}
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.FunctionDef):
            keys = {a or b for a, b in re.findall(SUITE_READ, ast.get_source_segment(src, node))}
            if keys & board_memo.NARROWED_SUITE_KEYS:
                reads[node.name] = keys & board_memo.NARROWED_SUITE_KEYS
    assert reads == {
        "load_task": {"tasks_manifest_sha256"},          # the pin, checked by load_board on every task
        "load_family": {"families", "tasks"},            # the entry's family, and whether a member is a task too
        "check_envelope": {"tasks"},                     # the entry's own task
        "accepted_suite_versions": {"version", "compatible_versions"},  # whether the declared version is accepted
        "_envelope_problem": {"baselines", "method_tags"},  # whether the id is a baseline, the tags are known
        "read_family_entry": {"baselines"},              # only for a new entry (new_entry), never on the board
        "structural_family_entry": {"baselines"},        # not on the path of verify_submission_dir
        "_verify_family_dir": {"baselines"},             # whether the id is a baseline
        "verify_submission_dir": {"baselines"},          # the same
        "_rejection": {"version"},                       # the suite version a receipt records, restamped
        "_certified_receipt": {"version"},
        "_arithmetic_receipt": {"version"},
        "_block_encoding_receipt": {"version"},
        "heavy_task_ids": {"tasks"},                     # which CI step verifies an entry, never its receipt
        "verify_circuit": {"version"},
    }


def test_adding_unused_method_tag_keeps_memo_keys(tree, tmp_path):
    cache = tmp_path / "memo"
    warm(tree, cache)
    edit_suite(tree, lambda s: s["method_tags"].update({"unused-new-tag-for-test": "never used by existing entries"}))
    _, verified, _ = build(tree, cache)
    assert verified == set()



def test_the_reachable_roots_are_every_name_a_verifier_file_reads():
    """The roots of certified.py and mixtures.py are scanned from every verifier file, not only verify.py: the scan
    finds the names read today, and gives up (the module then in every key whole) on a read it cannot follow."""
    reads = {rel: board_memo.verifier_reads(rel) for rel in board_memo.REACHABLE_MODULES}
    assert None not in reads.values(), "a verifier file reaches a path module in a way the scan cannot follow"
    assert "rotation" in reads["verify/mixtures.py"]            # certified.py, for a mixture term's error
    assert "_window_matrix" in reads["verify/certified.py"]     # local_blocks.py
    for rel in VERIFIER_MODULES:
        for node in ast.walk(ast.parse((ROOT / rel).read_text())):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in (
                    "certified", "mixtures") and f"verify/{node.value.id}.py" != rel:
                assert node.attr in reads[f"verify/{node.value.id}.py"], (rel, node.attr)


@pytest.mark.parametrize("line", ["import mixtures as mx\n", "from mixtures import *\n",
                                  "def _f():\n    return getattr(mixtures, 'rotation')\n"])
def test_a_read_the_scan_cannot_follow_puts_the_module_in_every_key_whole(tree, line):
    append(tree / "verify" / "verify.py", "\n" + line)
    assert board_memo.verifier_reads("verify/mixtures.py") is None
    ctx = board_memo.Context(tree, verify.load_suite(), site_data.memo_key_paths())
    assert "verify/mixtures.py" not in ctx.reachable_digests
    _, _, deps = board_memo.dependencies(tree / "submissions" / BOUND, BOUND, ctx)
    assert deps["verifier"]["verify/mixtures.py"] == ctx.vhashes["verify/mixtures.py"]


BOUND_MIXED = "baseline-tfim-10x10-100q-suzuki4-certified-mixed"  # a formula with mixtures, checked by a bound


def test_an_edit_to_mixtures_rotation_changes_the_key_of_a_mixed_bound_entry(tree):
    shutil.copytree(ROOT / "submissions" / BOUND_MIXED, tree / "submissions" / BOUND_MIXED)

    def keys():
        ctx = board_memo.Context(tree, verify.load_suite(), site_data.memo_key_paths())
        return {sid: board_memo.dependencies(tree / "submissions" / sid, sid, ctx)[0] for sid in (BOUND_MIXED, EXACT)}

    before = keys()
    path = tree / "verify" / "mixtures.py"
    src = path.read_text()
    old = "return complex(math.cos(c), -math.sin(c)), 0j, 0j, complex(math.cos(c), math.sin(c))"
    assert old in src
    path.write_text(src.replace(old, "return complex(math.cos(c), math.sin(c)), 0j, 0j, complex(math.cos(c), -math.sin(c))"))
    after = keys()
    assert after[BOUND_MIXED] != before[BOUND_MIXED]
    assert after[EXACT] == before[EXACT]  # a path that never runs mixtures.py holds only its interface


def test_the_bound_shards_verify_in_the_worker_pool_and_memoize_what_they_verify(tree, tmp_path, monkeypatch):
    """site.yml's bound jobs run memoize_bound with jobs > 1: it must hand verify_submission_dir to the pool.

    The pool is replaced by a serial stand-in, so no entry is verified for real, but the call is the one site.yml
    makes. A call to a pool function that does not exist once broke every bound shard on main.
    """
    import worker_pool
    other = "baseline-heisenberg-6x6-36q-bm4-certified"
    shutil.copytree(ROOT / "submissions" / other, tree / "submissions" / other)
    calls = []

    def serial(fn, items, jobs, check=None):
        calls.append((fn, [pathlib.Path(d).name for d in items], jobs))
        return (fake_receipt(d) for d in items)

    monkeypatch.setattr(worker_pool, "map_in_processes", serial)
    cache = tmp_path / "memo"
    done = site_data.memoize_bound(tree, cache_dir=cache, jobs=2)
    assert sorted(done) == sorted([BOUND, other])
    assert calls == [(verify.verify_submission_dir, sorted([BOUND, other]), 2)]
    assert site_data.memoize_bound(tree, cache_dir=cache, jobs=2) == []  # the second run finds both in the memo
