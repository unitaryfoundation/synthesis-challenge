"""The families in suite.json: pinned fields, one time per family, caps per ancilla count, calibration."""

import json
import math
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("verify", "suite/generate", "calibration", "tests")]
import build_suite  # noqa: E402
import calibrate_caps  # noqa: E402
import verify  # noqa: E402

SUITE = verify.load_suite()
FAMILIES = {f["model"]: f for f in SUITE["families"]}
MEMBERS = [(f, m) for f in SUITE["families"] for m in f["members"]]


def test_the_committed_fields_reproduce_from_their_seeds_and_differ():
    members = FAMILIES["heisenberg_chain"]["members"]
    for m in members:
        assert m["field"] == build_suite.heisenberg_field(m["field_seed"], m["size"]), m["label"]
        task, _ = verify.load_task(m["task_id"])
        # The task carries the committed numbers, not a new draw.
        singles = {p.index("Z"): c for p, c in task["terms"] if p.count("I") == len(p) - 1}
        assert [singles[q] for q in range(m["size"])] == m["field"]
    assert len({tuple(m["field"]) for m in members}) == len(members)


def test_the_couplings_family_has_every_coupling_at_every_size():
    family = FAMILIES["hubbard_chain_couplings"]
    by_size = {}
    for m in family["members"]:
        by_size.setdefault(m["size"], []).append(m["U"])
        assert m["label"] == f"{m['size']}q-u{m['U']:g}" and f"-{m['size']}q-u{m['U']:g}-" in m["task_id"]
        task, _ = verify.load_task(m["task_id"])
        assert task["description"].endswith(f"Member {m['label']}. U = {m['U']:g}.")
        # The task's on-site terms carry the committed U: U/4 on each Z_up Z_down, n/2 U/4 on the identity.
        terms = dict(task["terms"])
        assert terms["I" * m["size"]] == pytest.approx(m["size"] // 2 * m["U"] / 4, abs=1e-12)
        assert {c for p, c in terms.items() if p.count("Z") == 2 and set(p) <= {"I", "Z"}} == {m["U"] / 4}
    assert len(set(map(tuple, by_size.values()))) == 1 and len(by_size[10]) == len(set(by_size[10])) > 1


def test_the_couplings_family_at_u2_is_the_hubbard_chain_family():
    """Its U = 2 members are the same Hamiltonians as the 0.2.0 Hubbard chain's, at the same time."""
    old = {m["size"]: verify.load_task(m["task_id"])[0] for m in FAMILIES["hubbard_chain"]["members"]}
    new = FAMILIES["hubbard_chain_couplings"]
    assert new["t"] == FAMILIES["hubbard_chain"]["t"]
    for m in new["members"]:
        task, _ = verify.load_task(m["task_id"])
        assert (sorted(map(tuple, task["terms"])) == sorted(map(tuple, old[m["size"]]["terms"]))) == (m["U"] == 2), m["label"]


@pytest.mark.parametrize("family", SUITE["families"], ids=lambda f: f["model"])
def test_members_share_time_precision_and_version(family):
    tasks = [verify.load_task(m["task_id"])[0] for m in family["members"]]
    assert {(t["t"], t["epsilon"], t["controlled"]) for t in tasks} == {(family["t"], SUITE["epsilon"], False)}
    assert {t["suite_version"] for t in tasks} == {family["suite_version"]}
    assert family["status"] == "open"
    # Two scored sizes at least, or there is nothing to compare across sizes.
    assert len({m["size"] for m in family["members"] if m["scored"]}) >= 2


@pytest.mark.parametrize("family, member", MEMBERS, ids=lambda x: x.get("label", x["id"] if "id" in x else None))
def test_member_caps(family, member):
    task, _ = verify.load_task(member["task_id"])
    caps = [verify.dense_op_cap(task, a) for a in range(task["max_ancillas"] + 1)]
    assert task["max_ancillas"] > 0 and all(0 < c <= task["max_gates"] for c in caps)
    assert caps == sorted(caps, reverse=True)
    assert task["target_qubits"] + task["max_ancillas"] <= SUITE["max_total_qubits"]


def test_the_dense_cap_follows_the_ancillas_a_circuit_uses():
    task = {**verify.load_task(FAMILIES["hubbard_chain"]["members"][0]["task_id"])[0], "max_dense_ops": [3, 2, 1]}

    def circuit(n_anc, dense):
        gates = [g for _ in range(dense) for g in (["H", 0], ["CZ", 0, 1])]
        return {"submission_id": "x", "task_id": task["id"], "n_qubits": 4 + n_anc, "gates": gates}

    for n_anc, cap in enumerate([3, 2, 1]):
        verify.validate_circuit_structure(circuit(n_anc, cap), task, SUITE)
        with pytest.raises(ValueError, match=f"dense-op cap {cap} with {n_anc} ancillas"):
            verify.validate_circuit_structure(circuit(n_anc, cap + 1), task, SUITE)


@pytest.mark.parametrize("family_budget, want_rc", [(1e6, 0), (0.0, 1)])
def test_calibration_measures_members_at_each_width_and_totals_the_family(
        tmp_path, monkeypatch, capsys, family_budget, want_rc):
    monkeypatch.setattr(calibrate_caps, "_error_seconds", lambda task, U, n: 0.1)
    real = calibrate_caps._sim_seconds

    def sim(n, n_tgt, circ):  # charge a fixed cost: this tests the bookkeeping, not the machine
        cost = real(n, n_tgt, circ)[1]
        return 1e-5 * len(circ["gates"]) + 1e-3 * cost["dense_ops"], cost
    monkeypatch.setattr(calibrate_caps, "_sim_seconds", sim)
    family = FAMILIES["hubbard_chain"]
    member = family["members"][0]
    task, _ = verify.load_task(member["task_id"])
    listed = {**task, "max_dense_ops": [30, 20, 10]}
    monkeypatch.setattr(verify, "load_task", lambda tid: (listed, None))
    out = tmp_path / "caps.json"
    rc = calibrate_caps.main(["--only", member["task_id"], "--budget", "1e6", "--family-budget", str(family_budget),
                              "--monomial-sample", "100", "--dense-sample", "3", "--out", str(out)])
    assert rc == want_rc and (f"::error::{family['id']}" in capsys.readouterr().out) == bool(want_rc)
    caps = json.loads(out.read_text())
    assert [(r["ancillas"], r["draft_dense_op_cap"]) for r in caps["rows"]] == [(0, 30), (1, 20), (2, 10)]
    # The family is charged once for each member, at its slowest width.
    slowest = max(r["worst_case_s_at_draft_caps"] for r in caps["rows"])
    assert caps["family_worst_case_s"] == {family["id"]: pytest.approx(slowest, abs=0.06)}


def test_a_dense_cap_list_must_cover_every_ancilla_count(tmp_path, monkeypatch):
    import shutil
    suite_dir = tmp_path / "suite"
    shutil.copytree(ROOT / "suite" / "hamiltonians", suite_dir / "hamiltonians")
    family = json.loads(json.dumps(FAMILIES["hubbard_chain"]))
    family["members"] = family["members"][:1]
    family["members"][0]["max_dense_ops"] = [10, 5]
    (suite_dir / "suite.json").write_text(json.dumps({**SUITE, "tasks": [], "families": [family]}))
    monkeypatch.setattr(build_suite, "SUITE", suite_dir)
    with pytest.raises(RuntimeError, match="one for each ancilla count"):
        build_suite.main()
