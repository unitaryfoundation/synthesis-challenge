"""Family baselines: tuned one member at a time, written from the printed recipes, and rebuilt byte for byte."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("verify", "baselines")]
import baselines  # noqa: E402
import verify  # noqa: E402

SUITE = verify.load_suite()
COMMITTED = sorted(d for d in (ROOT / "submissions").glob("baseline-*/") if not (d / verify.CIRCUIT_FILE).exists())
FID = "lattice-evolution.hubbard-chain-t0.97-eps1e-3"


@pytest.fixture
def small_family(monkeypatch):
    """The Hubbard draft family, cut to its two smallest members to keep this quick."""
    suite = verify.load_suite()
    family = next(f for f in suite["families"] if f["id"] == FID)
    family = {**family, "members": [{**m, "scored": True} for m in family["members"][:2]]}
    sid = "baseline-hubbard-chain-suzuki4-even-odd-hopping"
    suite = {**suite, "families": [family], "baselines": [*suite["baselines"], sid]}
    monkeypatch.setattr(verify, "load_suite", lambda: suite)
    return sid


def test_recipes_from_separate_runs_make_one_baseline(small_family, tmp_path, monkeypatch, capsys):
    logs = [tmp_path / "4q.log", tmp_path / "6q.log"]
    baselines.run_family(FID, [4], None, "x", ["4q"], out=tmp_path)
    logs[0].write_text(capsys.readouterr().out)
    # What the same command printed for 6q, which takes longer to tune.
    logs[1].write_text("RECIPE " + json.dumps({"family": FID, "order": 4, "grouping": "even-odd-hopping", "6q": {
        "steps": 3, "rotation_precision": 1.2576302937294422e-05}}) + "\n")
    assert not (tmp_path / small_family).exists()

    baselines.family_from_recipes(FID, logs[:1], "0" * 40, out=tmp_path)
    assert "no recipe for 6q" in capsys.readouterr().out and not (tmp_path / small_family).exists()

    baselines.family_from_recipes(FID, logs, "0" * 40, out=tmp_path)
    d = tmp_path / small_family
    receipt = verify.verify_submission_dir(d)
    assert receipt["passed"] and receipt["baseline"], receipt["reason"]
    limit = baselines.MAX_ERROR_OVER_EPSILON * verify.load_suite()["epsilon"]
    assert all(m["error"]["achieved_error"] <= limit for m in receipt["members"].values())
    # The figures the tuner printed are the verifier's.
    res = receipt["members"]["4q"]["resources"]
    assert f"T={res['t_count']} D={res['t_depth']}" in logs[0].read_text()

    monkeypatch.setattr(baselines, "SUBMISSIONS", tmp_path)
    baselines.rebuild([small_family])
    env = json.loads((d / verify.ENVELOPE_FILE).read_text())
    env["recipe"]["members"]["4q"]["steps"] += 1
    (d / verify.ENVELOPE_FILE).write_text(json.dumps(env))
    with pytest.raises(SystemExit, match="no longer reproduce"):
        baselines.rebuild([small_family])


def test_the_tuner_tries_more_steps_when_no_precision_fits_at_the_fewest(monkeypatch):
    """At the fewest steps the formula's own error can leave no room for any rotation error."""
    task, _ = verify.load_task("lattice-evolution.hubbard-chain-4q-t0.97-eps1e-3")
    real, synthesised = baselines._unitary_error, []

    def error(n, gates, U):
        if not any(isinstance(g[0], verify.Rz) for g in gates):
            synthesised.append(1)
            if len(synthesised) <= 2:  # both rounds at three steps
                return 1.0
        return real(n, gates, U)
    monkeypatch.setattr(baselines, "_unitary_error", error)
    monkeypatch.setattr(baselines, "PRECISION_ROUNDS", 2)
    lines = []
    best = baselines.tune_suzuki(task, baselines.GridSynth(), 4, "even-odd-hopping", log=lines.append)
    assert best is not None and best[2] > 3 and "steps=3: no precision passes" in lines[0]


def test_the_tuner_takes_the_formula_error_from_the_circuit_it_tunes():
    """With ancillas another group can go in the middle of the formula, so the error with exact rotations has to follow."""
    task, _ = verify.load_task("lattice-evolution.heisenberg-chain-8q-f3-t0.4-eps1e-3")
    U, kw = verify.target_unitary(task), {"order": 4, "grouping": "even-odd", "steps": 3}

    def error_and_rotations(c):
        gates = [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in c["gates"]]
        return baselines._circuit_error(c["n_qubits"], gates, U), sum(isinstance(g[0], verify.Rz) for g in gates)
    parallel = error_and_rotations(baselines.suzuki_circuit(task, baselines.ExactRz(), ancillas=0, **kw))
    shared = error_and_rotations(baselines._shared_suzuki_circuit(task, baselines.ExactRz(), ancillas=1, precision=None,
                                                                  submission_id="exact", **kw))
    assert abs(shared[0] - parallel[0]) > 1e-5 and shared[1] < 0.5 * parallel[1]


def test_every_family_has_a_baseline_and_every_one_is_listed():
    named = {json.loads((d / verify.ENVELOPE_FILE).read_text())["family_id"] for d in COMMITTED}
    assert named == {f["id"] for f in SUITE["families"]}
    assert {d.name for d in COMMITTED} <= set(SUITE["baselines"])


@pytest.mark.parametrize("d", COMMITTED, ids=lambda d: d.name)
def test_a_committed_family_baseline_verifies_with_headroom(d):
    env = json.loads((d / verify.ENVELOPE_FILE).read_text())
    r = verify.verify_submission_dir(d)
    assert r["passed"] and r["baseline"], r["reason"]
    assert set(env["method"]["tags"]) <= set(SUITE["method_tags"])
    assert env["recipe"]["max_error_over_epsilon"] == baselines.MAX_ERROR_OVER_EPSILON
    for m in r["members"].values():
        assert m["error"]["achieved_error"] <= baselines.MAX_ERROR_OVER_EPSILON * SUITE["epsilon"]


def test_clifford_rz_family_baseline_tunes_verifies_and_rebuilds(small_family, tmp_path, monkeypatch):
    real_load_task = verify.load_task
    monkeypatch.setattr(verify, "load_task", lambda tid: ({**real_load_task(tid)[0], "gate_set": verify.CLIFFORD_RZ},
                                                          real_load_task(tid)[1]))
    baselines.run_family(FID, [4], None, "0" * 40, out=tmp_path)
    d = tmp_path / small_family
    receipt = verify.verify_submission_dir(d)
    assert receipt["passed"] and receipt["baseline"], receipt["reason"]
    assert receipt["verification"]["method"].startswith("exact Clifford+Rz")
    assert all("rotation_count" in m["resources"] and "t_count" not in m["resources"]
               for m in receipt["members"].values())
    monkeypatch.setattr(baselines, "SUBMISSIONS", tmp_path)
    baselines.rebuild([small_family])


@pytest.mark.parametrize("model, grouping", [("heisenberg", "even-odd"), ("hubbard", "even-odd-hopping")])
def test_shared_circuits_keep_the_formula_and_cost_less(model, grouping):
    """Every layout applies the same kind of formula, so the errors stay small and only the cost changes."""
    family = next(f for f in SUITE["families"] if model in f["id"])
    task = verify.load_family(SUITE, family["id"])["members"][0]["task"]
    U, synth, cost = verify.target_unitary(task), baselines.GridSynth(), {}
    for ancillas in (None, 0, 1, 2):
        c = baselines.suzuki_circuit(task, synth, order=4, grouping=grouping, steps=3, ancillas=ancillas, precision=1e-5)
        r = verify.verify_circuit(c, task=task, U_tgt=U)
        assert r["passed"] and r["resources"]["ancillas"] == (ancillas or 0), r["reason"]
        cost[ancillas] = r["resources"]["t_count"], r["resources"]["t_depth"]
    assert cost[0][0] <= cost[None][0] and cost[0][1] < 0.75 * cost[None][1]
    assert cost[1][0] < 0.9 * cost[0][0] and cost[2][1] <= cost[1][1]


def test_an_ancilla_baseline_is_written_from_recipes_and_rebuilds(small_family, tmp_path, monkeypatch, capsys):
    sid = small_family + "-1-ancilla"
    suite = verify.load_suite()
    monkeypatch.setattr(verify, "load_suite", lambda: {**suite, "baselines": [*suite["baselines"], sid]})
    baselines.run_family(FID, [4], None, "x", ["4q", "6q"], out=tmp_path, ancillas=1)
    log = tmp_path / "run.log"
    log.write_text(capsys.readouterr().out)
    baselines.family_from_recipes(FID, [log], "0" * 40, out=tmp_path)
    receipt = verify.verify_submission_dir(tmp_path / sid)
    assert receipt["passed"] and receipt["baseline"], receipt["reason"]
    env = json.loads((tmp_path / sid / verify.ENVELOPE_FILE).read_text())
    assert env["recipe"]["ancillas"] == 1 and "hamming-weight-phasing" in env["method"]["tags"]
    monkeypatch.setattr(baselines, "SUBMISSIONS", tmp_path)
    baselines.rebuild([sid])


def test_ancilla_sharing_refuses_what_it_does_not_cover():
    task, _ = verify.load_task("lattice-evolution.hubbard-chain-4q-t0.97-eps1e-3")
    kw = {"order": 4, "steps": 1, "ancillas": 1}
    with pytest.raises(ValueError, match="Clifford\\+T only"):
        baselines.suzuki_circuit(task, baselines.ExactRz(), grouping="even-odd-hopping", **kw)
    with pytest.raises(ValueError, match="no shared circuit"):
        baselines.suzuki_circuit(task, baselines.GridSynth(), grouping="pauli-type", precision=1e-3, **kw)
