"""The Clifford+Rz format, its verifier path and its ranking.

No task of the suite uses this gate set yet, so the tests give a copy of a small
family member the gate set.
"""

import argparse
import json
import math
import pathlib
import random
import sys

import numpy as np
import pytest

import baselines
import check_pre_commit
import build
import frontier
import verify
from test_verifier import SMOKE, valid_envelope

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "cli"))
import synth  # noqa: E402

RZ = verify.CLIFFORD_RZ
MEMBERS = {"heisenberg": "lattice-evolution.heisenberg-chain-4q-t0.4-eps1e-3",
           "hubbard": "lattice-evolution.hubbard-chain-4q-t0.97-eps1e-3"}
HEAD = f"synthesis-circuit-rz 1\ntask {MEMBERS['heisenberg']}\nqubits 4\n"


def rz_task(model="heisenberg"):
    task, _ = verify.load_task(MEMBERS[model])
    return {**task, "gate_set": RZ}


def suzuki(task, order, grouping, steps):
    return baselines.build_suzuki_circuit(task, baselines.ExactRz(), order=order, grouping=grouping, steps=steps)


def check(circuit, task):
    text = verify.dumps_circuit(task["id"], circuit["n_qubits"], circuit["gates"], RZ)
    return verify.verify_circuit(verify.parse_circuit_text(text.encode()), task=task)


@pytest.mark.parametrize("model, order, grouping, steps", [
    ("heisenberg", 2, "pauli-type", 24), ("heisenberg", 2, "even-odd", 24), ("heisenberg", 4, "pauli-type", 4),
    ("heisenberg", 4, "even-odd", 4), ("hubbard", 2, "even-odd-hopping", 24), ("hubbard", 4, "even-odd-hopping", 3)])
def test_suzuki_circuits_verify(model, order, grouping, steps):
    task = rz_task(model)
    r = check(suzuki(task, order, grouping, steps), task)
    assert r["passed"], r["reason"]
    assert r["verification"]["method"].startswith("exact Clifford+Rz")
    assert "t_count" not in r["resources"] and "toffoli_equivalents" not in r["resources"]
    assert r["resources"]["rotation_count"] > r["resources"]["rotation_depth"] > 0
    assert verify.figures(r).startswith("rotation count ")


def test_a_circuit_just_over_epsilon_is_refused():
    """One rotation on an empty target: its error 2 sin(theta / 4) is known, and crosses epsilon."""
    task = {**rz_task(), "terms": [["ZIII", 0.0]]}
    for ratio, ok in ((0.999, True), (1.001, False)):
        theta = 4 * math.asin(ratio * task["epsilon"] / 2)
        r = check({"n_qubits": 4, "gates": [["RZ", 0, theta]]}, task)
        assert r["passed"] is ok
        assert r["error"]["achieved_error"] == pytest.approx(ratio * task["epsilon"], rel=1e-9)
        assert ok or "> epsilon" in r["reason"]


def test_rz_means_diag_of_minus_and_plus_half_the_angle():
    for gates in ([(verify.Rz(0.7), (0,))], [("H", (0,)), ("H", (0,)), (verify.Rz(0.7), (0,))]):  # monomial and dense
        V, _, _ = verify.simulate_isometry(1, 1, gates)
        assert np.allclose(V, np.diag(np.exp([-0.35j, 0.35j])), atol=1e-15)
    # Consistent with T, S and Z up to a global phase, in a circuit that permutes the rows as well.
    rng = random.Random(5)
    exact, rotated = [], []
    for _ in range(300):
        q = rng.randrange(3)
        name = rng.choice(["H", "X", "Y", "T", "Tdg", "S", "CNOT", "CZ"])
        gate = (name, (q, (q + 1) % 3) if name in verify.ALLOWED_2Q else (q,))
        exact.append(gate)
        angle = {"T": math.pi / 4, "Tdg": -math.pi / 4, "S": math.pi / 2}.get(name)
        rotated.append(gate if angle is None else (verify.Rz(angle), (q,)))
    A, B = (verify.simulate_isometry(3, 3, g)[0] for g in (exact, rotated))
    phase = np.vdot(A, B) / 8
    assert abs(abs(phase) - 1) < 1e-13 and np.abs(B - phase * A).max() < 1e-13


def test_the_margin_covers_rounding_with_arbitrary_angles():
    """The circuit followed by its mirror image is the identity, so what is left is rounding alone."""
    rng, n, gates = random.Random(11), 5, []
    for _ in range(6000):
        q = rng.randrange(n)
        kind = rng.choice(["H", "S", "RZ", "RZ", "CNOT"])
        gates.append(("CNOT", (q, (q + 1) % n)) if kind == "CNOT" else
                     (verify.Rz(rng.uniform(-3.1, 3.1)) if kind == "RZ" else kind, (q,)))
    inverse = [(verify.Rz(-g) if isinstance(g, verify.Rz) else {"S": "Sdg"}.get(g, g), qs) for g, qs in reversed(gates)]
    V, idx, cost = verify.simulate_isometry(n, n, gates + inverse)
    err = verify.phase_invariant_isometry_error(V, idx, np.eye(1 << n))
    m = verify.load_suite()["numerical_margin"]
    margin = max(m["floor"], m["drift_factor"] * err["unitarity_drift"] + m["per_gate"] * 2 * len(gates))
    assert cost["dense_ops"] > 1500 and err["achieved_error"] < margin / 10


# --- the text ---

@pytest.mark.parametrize("angle, why", [
    ("0.10", "must be written 0.1"), ("1e-1", "must be written 0.1"), (".5", "plain decimal"), ("5.", "plain decimal"),
    ("+0.5", "plain decimal"), ("0.5 ", "plain decimal"), ("1", "must be written 1.0"), ("0x1", "plain decimal"),
    ("0.30000000000000004441", "must be written 0.30000000000000004"), ("0.00001", "must be written 1e-05"),
    ("1E-5", "plain decimal"), ("1_0.0", "plain decimal"), ("", "plain decimal"),
    ("nan", "plain decimal"), ("inf", "plain decimal"), ("-inf", "plain decimal"), ("1e999", "angle"),
    ("3.2", "outside"), ("-3.2", "outside"), ("6.283185307179586", "outside"), ("-3.141592653589793", "outside"),
    ("0.0", "multiple of pi/2"), ("-0.0", "multiple of pi/2"), ("1e-13", "multiple of pi/2"),
    ("1.5707963267948966", "multiple of pi/2"), ("-1.5707963267948966", "multiple of pi/2"),
    ("1.5707963267958", "multiple of pi/2"), ("3.141592653589793", "multiple of pi/2"),
])
def test_an_angle_with_a_second_spelling_or_out_of_place_is_refused(angle, why):
    raw = (HEAD + f"0 HR({angle})\n").encode()
    with pytest.raises(ValueError, match="line 4") as e:
        verify.parse_circuit_text(raw)
    assert why.replace("plain decimal", "is not a plain decimal") in str(e.value)
    assert check_pre_commit.check_circuit_bytes(raw).startswith("line 4: angle")
    assert not verify.verify_circuit_bytes(raw)["passed"]


@pytest.mark.parametrize("theta", [math.nan, math.inf, 0.0, 4.0, math.pi, 1, "0.5", None, True])
def test_a_gate_list_with_a_bad_angle_is_refused(theta):
    with pytest.raises(ValueError, match="malformed gate"):
        verify.dumps_circuit("t", 1, [["RZ", 0, theta]], RZ)
    r = verify.verify_circuit({"task_id": "t", "n_qubits": 4, "gates": [["RZ", 0, theta]]}, task={**rz_task(), "id": "t"})
    assert not r["passed"] and "angle" in r["reason"]


@pytest.mark.parametrize("body", ["0 T\n", "0 R(0.3)t\n", "0 R0.3\n", "0 R(0.3\n", "0 R(0.3)\n0 H\n", "0 r(0.3)\n",
                                  "4 R(0.3)\n", "RZ 0 0.3\n"])
def test_malformed_rotation_lines_are_refused(body):
    raw = (HEAD + body).encode()
    with pytest.raises(ValueError, match="line"):
        verify.parse_circuit_text(raw)
    assert check_pre_commit.check_circuit_bytes(raw)


def random_gates(rng, n, count):
    out = []
    for _ in range(count):
        q = rng.randrange(n)
        kind = rng.choice(["H", "S", "Sdg", "X", "RZ", "CNOT", "CZ"])
        out.append(["RZ", q, rng.uniform(-3, 3)] if kind == "RZ" else
                   [kind, q, (q + rng.randrange(1, n)) % n] if kind in ("CNOT", "CZ") else [kind, q])
    return out


def shuffled(rng, gates):
    """The same circuit with gates on disjoint qubits swapped at random."""
    gates = list(gates)
    qubits = lambda g: set(g[1:2] if g[0] == "RZ" else g[1:])  # noqa: E731
    for _ in range(20 * len(gates)):
        i = rng.randrange(len(gates) - 1)
        if not qubits(gates[i]) & qubits(gates[i + 1]):
            gates[i], gates[i + 1] = gates[i + 1], gates[i]
    return gates


def test_reordering_commuting_gates_gives_the_same_text_and_figures():
    rng = random.Random(3)
    for _ in range(20):
        gates = random_gates(rng, 5, 60)
        text = verify.dumps_circuit("t", 5, gates, RZ)
        other = shuffled(rng, gates)
        assert verify.dumps_circuit("t", 5, other, RZ) == text
        parsed = verify.parse_circuit_text(text.encode())
        assert verify.dumps_circuit("t", 5, parsed["gates"], RZ) == text and parsed["gate_set"] == RZ
        assert check_pre_commit.check_circuit_bytes(text.encode()) is None
        task = {**rz_task(), "id": "t", "target_qubits": 5}
        runs = [verify.validate_circuit_structure({"task_id": "t", "n_qubits": 5, "gates": g}, task, verify.load_suite())
                for g in (gates, parsed["gates"])]
        a, b = (verify.count_resources(*r, RZ) for r in runs)
        a.pop("pauli_layers"), b.pop("pauli_layers")
        assert a == b and verify.count_dense_ops(5, runs[0][2]) == verify.count_dense_ops(5, runs[1][2])
        A, B = (verify.simulate_isometry(5, 5, r[2])[0] for r in runs)
        assert np.abs(A - B).max() < 1e-12


def test_two_qubit_gates_out_of_order_are_refused():
    good, bad = "CNOT 0 1\nCNOT 2 3\n", "CNOT 2 3\nCNOT 0 1\n"
    assert verify.parse_circuit_text((HEAD + good).encode())
    with pytest.raises(ValueError, match="line 4.*ordered by layer"):
        verify.parse_circuit_text((HEAD + bad).encode())
    assert "line 4" in check_pre_commit.check_circuit_bytes((HEAD + bad).encode())
    # The Clifford+T format keeps the submitted order.
    head = HEAD.replace("synthesis-circuit-rz 1", "synthesis-circuit 2")
    assert all(verify.parse_circuit_text((head + body).encode()) for body in (good, bad))


# --- the two gate sets stay apart ---

def test_a_circuit_over_the_other_gate_set_is_refused():
    task = rz_task()
    plain, _ = verify.load_task(task["id"])
    t_text = verify.dumps_circuit(task["id"], 4, [["H", 0]])
    rz_text = verify.dumps_circuit(task["id"], 4, [["H", 0]], RZ)
    for text, against in ((t_text, task), (rz_text, plain)):
        r = verify.verify_circuit(verify.parse_circuit_text(text.encode()), task=against)
        assert "the circuit is written over" in r["reason"]
    assert "forbidden gate 'T'" in verify.verify_circuit({"task_id": task["id"], "n_qubits": 4, "gates": [["T", 0]]},
                                                         task=task)["reason"]
    assert "forbidden gate 'RZ'" in verify.verify_circuit(
        {"task_id": task["id"], "n_qubits": 4, "gates": [["RZ", 0, 0.3]]}, task=plain)["reason"]


def entry(sid, axes, *v):
    return {"submission_id": sid, "passed": True, "resources": dict(zip(axes, v))}


def test_rotations_are_ranked_like_t_gates_and_never_against_them():
    axes = frontier.AXES[RZ]
    base = entry("base", axes, 1000, 1000, 0)
    levels, _ = frontier.replay([base], [entry("a", axes, 950, 1050, 0), entry("b", axes, 951, 1049, 0)], "0.05")
    assert levels["a"]["level"] == "significant_record" and levels["a"]["advances_by"] == ["rotation_count"]
    assert levels["a"]["reason"].startswith("rotation count 950 <= 19/20 x 1000 with rotation depth 1050")
    assert levels["b"]["level"] == "record"
    t = entry("t", frontier.OBJECTIVES, 1, 1, 0)
    for mixed in (lambda: frontier.replay([base], [t], "0.05"), lambda: frontier.dominates(t, base),
                  lambda: frontier.significance_verdict(t, [base], "0.05")):
        with pytest.raises(ValueError, match="different gate sets"):
            mixed()


def test_the_cli_and_the_board_show_a_single_clifford_rz_task(tmp_path, monkeypatch, capsys):
    """The smoke task and its one entry, moved to the other gate set."""
    real_task, suite = verify.load_task, dict(verify.load_suite(), baselines=[])

    def load_task(tid):
        task, sha = real_task(tid)
        return ({**task, "gate_set": RZ, "role": "scored"} if tid == SMOKE else task), sha
    monkeypatch.setattr(verify, "load_task", load_task)
    monkeypatch.setattr(verify, "load_suite", lambda: suite)
    monkeypatch.setattr(synth, "ROOT", tmp_path)
    circuit = {"task_id": SMOKE, "n_qubits": 4, "gates": [["RZ", 0, 0.3], ["CNOT", 0, 1], ["RZ", 1, 0.2]]}
    text = verify.dumps_circuit(SMOKE, 4, circuit["gates"], RZ)
    d = tmp_path / "submissions" / "rz-entry"
    d.mkdir(parents=True)
    (d / verify.CIRCUIT_FILE).write_text(text)
    (d / verify.ENVELOPE_FILE).write_text(json.dumps(valid_envelope("rz-entry", circuit, text), indent=1) + "\n")

    def run(command, as_json):
        assert command(argparse.Namespace(task_id=SMOKE, json=as_json)) == 0
        out = capsys.readouterr().out
        return json.loads(out) if as_json else out
    row = next(t for t in run(synth.cmd_tasks, True)["tasks"] if t["task_id"] == SMOKE)
    assert (row["best_rotation_count"], row["best_rotation_depth"]) == (2, 2) and "best_t_count" not in row
    assert "R 2" in run(synth.cmd_tasks, False)
    figures = {"rotation_count": 2, "rotation_depth": 2, "ancillas": 0}
    assert figures.items() <= run(synth.cmd_frontier, True)["frontier"][0].items()
    assert "(rotation count, rotation depth, ancillas)" in (shown := run(synth.cmd_frontier, False)) and "R=" in shown
    monkeypatch.setattr(synth, "significance_points", lambda _tid, entries: entries)
    cell = run(synth.cmd_targets, True)["tasks"][0]["cells"]["0"]
    assert figures.items() <= cell["advance"][0].items()
    assert [b["axis"] for b in cell["significant"]] == ["rotation_count", "rotation_depth"]
    assert (cell["significant"][0]["max_rotation_count"], cell["significant"][0]["max_rotation_depth"]) == (1, 2)
    assert "on rotation count or rotation depth" in run(synth.cmd_targets, False)

    # The board: this circuit misses epsilon, so give its receipt a pass to have it listed.
    receipt = verify.verify_submission_dir
    monkeypatch.setattr(verify, "verify_submission_dir", lambda *a, **k: {**receipt(*a, **k), "passed": True, "reason": None})
    build.build(tmp_path / "site", root=tmp_path)
    page = (tmp_path / "site" / "tasks" / f"{SMOKE}.html").read_text()
    assert "Best rotation count so far" in page and "<th class=num>Rotation count</th>" in page
    assert "T-count</th>" not in page and '<svg class="chart progress"' in page
    assert "<dt>Best rotation count</dt><dd>2</dd>" in (tmp_path / "site" / "index.html").read_text()
