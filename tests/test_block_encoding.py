"""The trusted check of the block-encoding track, verify/block_encoding.py (issue 381, step 3).

The circuits come from the untrusted builders in spikes/, written to the entry grammar and read
back, so every test also checks that the file says what the builder meant. The spike's own check,
spikes/select_rotations.py, is the reference the trusted copy must agree with.
"""

import functools
import json
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
sys.path.insert(0, str(ROOT / "verify"))
import block_encoding as be  # noqa: E402
import double_factorization as df  # noqa: E402
import envelope_schema  # noqa: E402
import select_rotations as sr  # noqa: E402

TASK = {"id": "block-encoding.h2-test", "system_qubits": 4, "max_qubits": 400, "electrons": 2, "delta": 0.01}


@functools.cache
def h2(mu=6, b=10, pg_delta=1e-6, one_orbital=True):
    """H2 in STO-3G with the reflection, which passes the spike's check at 0.01 Ha."""
    h, g = df.hydrogen_chain(2)
    c, alpha, _, f0 = df.encode_reflected(h, g, mu, mu, b, one_orbital=one_orbital, pg_delta=pg_delta)
    return c, alpha, f0, h, g


def declaration(alpha, f0, **extra):
    return {"alpha": alpha, "family": "reflected-double-factorization", "parameters": {"coin_bits": 6},
            "shift": {"f": [f0, 0.0, 0.0], "f_at_electrons": f0}, **extra}


def entry(c, dec, task=TASK):
    return be.dumps(task["id"], c, dec)


def target(h, g):
    return be.Integrals(h, g, traceless=True)


@functools.cache
def _strings(n):
    h, g = df.hydrogen_chain(n)
    return df.pauli_strings(h, g)


def strings(h, g):
    """The Pauli strings of H2, the target the tight Pauli-coefficient bound needs at 0.01 Ha."""
    return _strings(2)


def edit(text, old, new, count=1):
    assert old in text
    return text.replace(old, new, count)


# --- the gadget and the figures ---

def test_the_and_expansion_is_exact_and_costs_4_t_each_way():
    be.self_test()
    for gates in (be.AND_GATES, be.ANDDG_GATES):
        assert sum(g[0] in ("T", "Tdg") for g in gates) == 4
        assert {g[0] for g in gates} <= {"H", "S", "Sdg", "T", "Tdg", "CNOT"}
    c = {"n": 3, "pg": (), "ops": [("AND", 0, 1, 2), ("AND_UNC", 0, 1, 2)]}
    fig = be.resources(c)
    assert fig["t_per_use"] == 8 and fig["and_gadgets"] == 2 and fig["t_depth"] == 4


def test_a_broken_expansion_is_caught(monkeypatch):
    monkeypatch.setattr(be, "AND_GATES", be.AND_GATES[:-1])  # the final S dropped: a phase on a AND b
    with pytest.raises(AssertionError, match="AND expansion"):
        be.self_test()


def test_t_depth_and_the_gradient_state_follow_the_pinned_rule():
    c = {"n": 4, "pg": (3,), "ops": [("H", 3), ("T", 3), ("T", 0), ("T", 1), ("CNOT", 0, 1), ("T", 1),
                                     ("BEGIN",), ("CNOT", 2, 3), ("END",)]}
    fig = be.resources(c)
    # The words on pg outside its blocks prepare the gradient state, once for every use.
    assert fig["gradient_t_count"] == 1 and fig["t_per_use"] == 3 and fig["t_depth"] == 2
    assert fig["t_count"] == 4 and fig["logical_qubits"] == 4


# --- the trusted copy agrees with the spike ---

@pytest.mark.parametrize("one_orbital", (False, True), ids=("whole basis", "one orbital"))
def test_the_file_round_trip_and_the_bound_match_the_spike(one_orbital):
    c, alpha, f0, h, g = h2(one_orbital=one_orbital)
    text = entry(c, declaration(alpha, f0))
    back = be.parse(text)
    assert back["ops"] == [tuple(tuple(a) if isinstance(a, list) else a for a in op) for op in c["ops"]]
    assert be.dumps(TASK["id"], back, back["declaration"]) == text
    shift = {"f": (f0, 0.0, 0.0), "electrons": 2, "value": f0}
    for spike_target, ours in ((sr.Integrals(h, g, traceless=True), target(h, g)), (strings(h, g),) * 2):
        want = sr.certify(c, spike_target, alpha, 0.01, measured=False, shift=shift)
        got = be.check_entry(text, TASK, ours)
        assert got["passed"] == want["passed"]
        assert got["error"]["bound"] == want["bound"] and got["error"]["leakage"] == want["leakage"]
    assert got["passed"] and got["error"]["form"] == "majorana"
    assert got["resources"]["t_count"] == want["t_count"]
    assert got["resources"]["alpha_x_t"] == alpha * got["resources"]["t_per_use"]
    json.dumps(got)  # the verdict is plain JSON


def test_the_derived_operator_matches_simulation_of_the_file():
    c, alpha, f0, h, g = h2(mu=1, b=2, pg_delta=1e-1)
    back = be.parse(entry(c, declaration(alpha, f0)))
    B, _ = sr.simulate_block({**back, **{k: list(back[k]) for k in ("block", "system", "pg")}})
    r = be.certify(back, df.strings_of(alpha * B, 4), alpha, form="majorana")
    assert r["reflection"] == -1 and r["operator_error"] <= r["pg_error"] + r["rounding"] + 1e-12


# --- what must be right ---

def test_alpha_and_the_shift_must_be_right():
    c, alpha, f0, h, g = h2()
    T = strings(h, g)
    assert be.check_entry(entry(c, declaration(alpha, f0)), TASK, T)["passed"]
    for a, f in ((alpha * 1.01, f0), (alpha * 0.99, f0), (alpha, f0 + 0.01)):
        r = be.check_entry(entry(c, declaration(a, f)), TASK, T)
        assert not r["passed"] and r["reason"].startswith("bound")
    no_shift = {k: v for k, v in declaration(alpha, f0).items() if k != "shift"}
    assert not be.check_entry(entry(c, no_shift), TASK, T)["passed"]
    wrong_value = declaration(alpha, f0)
    wrong_value["shift"]["f_at_electrons"] = f0 + 1e-3
    assert "not f(N0)" in be.check_entry(entry(c, wrong_value), TASK, T)["reason"]
    # The electrons are the task's, never the entry's.
    poly = declaration(alpha, f0 - 0.2)
    poly["shift"] = {"f": [f0 - 0.2, 0.1, 0.0], "f_at_electrons": f0}
    assert be.check_entry(entry(c, poly), TASK, T)["passed"] is False
    assert be.check_entry(entry(c, poly), {**TASK, "electrons": 3}, T)["passed"] is False


def test_a_changed_gate_is_refused_or_fails():
    c, alpha, f0, h, g = h2()
    text = entry(c, declaration(alpha, f0))
    T = strings(h, g)
    lines = text.split("\n")
    at = next(i for i, x in enumerate(lines) if x.startswith("ANDDG "))
    dropped = "\n".join(lines[:at] + lines[at + 1:])
    assert "not 0" in be.check_entry(dropped, TASK, T)["reason"] or not be.check_entry(dropped, TASK, T)["passed"]
    first_and = next(i for i, x in enumerate(lines) if x.startswith("AND "))
    doubled = "\n".join(lines[:first_and + 1] + [lines[first_and]] + lines[first_and + 1:])
    assert "not clean" in be.check_entry(doubled, TASK, T)["reason"]
    at = lines.index("BEGIN") + 1
    turned = "\n".join(lines[:at] + lines[at + 1:])
    assert not be.check_entry(turned, TASK, T)["passed"]


# --- the BLISS shift: H + O (N - N0) ---

def test_the_shift_operator_vanishes_on_the_sector_and_is_exact():
    rng = np.random.default_rng(381)
    xi = rng.normal(size=(2, 2))
    xi = (xi + xi.T) / 2
    kappa, N0 = 0.7, 2
    op = be.shift_operator((xi, kappa), 4, N0)
    M = sr.dense(be.fermion_to_pauli(op), 4)
    # The same operator built from matrices: E_pq = sum_s a_(p s)^dag a_(q s), N = sum E_pp.
    a = []
    for i in range(4):
        z = np.diag([1, -1])
        f = np.eye(1)
        for j in range(4):
            f = np.kron(np.array([[0, 1], [0, 0]]) if j == i else z if j < i else np.eye(2), f)
        a.append(f)
    E = [[a[2 * p].T @ a[2 * q] + a[2 * p + 1].T @ a[2 * q + 1] for q in range(2)] for p in range(2)]
    N = E[0][0] + E[1][1]
    O = sum(xi[p, q] * E[p][q] for p in range(2) for q in range(2)) + kappa * np.eye(16)
    assert np.abs(M - O @ (N - N0 * np.eye(16))).max() < 1e-12
    sector = np.flatnonzero([bin(i).count("1") == N0 for i in range(16)])
    assert np.abs(M[np.ix_(sector, sector)]).max() < 1e-12
    with pytest.raises(be.Refused, match="symmetric"):
        be.shift_operator((xi + np.array([[0, 0.1], [0, 0]]), kappa), 4, N0)


def test_an_encoding_of_h_plus_bliss_passes_against_h():
    h, g = df.hydrogen_chain(2)
    n, N0 = len(h), 2
    xi = np.array([[0.05, 0.02], [0.02, -0.03]])
    kappa = 0.04
    # H + O (N - N0) as integrals: sum xi_pq E_pq N = 1/2 sum (xi_pq d_rs + d_pq xi_rs) E_pq E_rs.
    g2 = g + np.einsum("pq,rs->pqrs", xi, np.eye(n)) + np.einsum("pq,rs->pqrs", np.eye(n), xi)
    h2_ = h + xi - N0 * xi + kappa * np.eye(n)
    c, alpha, _, f0 = df.encode_reflected(h2_, g2, 6, 6, 10, pg_delta=1e-6)
    # The circuit drops the identity part of what it encodes, so f0 takes back that of O (N - N0).
    f0 -= be.shift_operator((xi, kappa), 2 * n, N0).trace().real
    dec = declaration(alpha, f0)
    dec["shift"]["o"] = {"one_body": xi.tolist(), "constant": kappa}
    r = be.check_entry(entry(c, dec), TASK, target(h, g))
    assert r["passed"], r["reason"]
    off = json.loads(json.dumps(dec))
    off["shift"]["o"]["one_body"][0][1] = off["shift"]["o"]["one_body"][1][0] = 0.03
    assert not be.check_entry(entry(c, off), TASK, target(h, g))["passed"]
    off["shift"]["o"]["one_body"][0][1] = 0.02 + 1e-9  # not symmetric
    assert "symmetric" in be.check_entry(entry(c, off), TASK, target(h, g))["reason"]


# --- the grammar and the declaration ---

def good():
    c, alpha, f0, _, _ = h2(mu=1, b=2, pg_delta=1e-1)
    return entry(c, declaration(alpha, f0))


@pytest.mark.parametrize("change, why", [
    (lambda t: t.replace("synthesis-block-encoding 1", "synthesis-circuit 2", 1), "first line"),
    (lambda t: t.replace("\n", "\r\n"), "LF"),
    (lambda t: t + "MX 3\n", "not an operation"),
    (lambda t: t + "AND_UNC 0 1 2\n", "written ANDDG"),
    (lambda t: t + "CNOT 3 3\n", "repeated qubit"),
    (lambda t: t + "H 400\n", "out of range"),
    (lambda t: t + "H 07\n", "plain index"),
    (lambda t: t + "\n", "not an operation"),
    (lambda t: t + "COMPARE 1 2 / 3\n", "COMPARE"),
    (lambda t: edit(t, '"alpha":', '"alpha":1,"alpha":'), "duplicate key"),
    (lambda t: edit(t, '"family":"reflected-double-factorization"', '"family":"mine"'), "must be one of"),
    (lambda t: edit(t, '"parameters":{', '"extra":1,"parameters":{'), "not allowed"),
    (lambda t: edit(t, '"coin_bits":6', '"coin_bits":"six"'), "type number"),
    (lambda t: edit(t, '"f":[', '"f":[NaN,'), "not a number"),
    (lambda t: edit(t, '"f":[', '"f":[1,'), "three"),
], ids=["magic", "crlf", "measurement", "and_unc", "repeated", "range", "leading zero", "blank", "compare",
        "duplicate", "family", "extra key", "parameter type", "nan", "f length"])
def test_the_grammar_and_the_declaration_refuse(change, why):
    h, g = df.hydrogen_chain(2)
    r = be.check_entry(change(good()), {**TASK, "max_qubits": 400}, target(h, g))
    assert not r["passed"] and why in r["reason"], r["reason"]


def test_the_task_is_the_tasks():
    h, g = df.hydrogen_chain(2)
    text = good()
    n = be.parse(text)["n"]
    assert "not block-encoding.other" in be.check_entry(text, {**TASK, "id": "block-encoding.other"}, target(h, g))["reason"]
    assert "more than the task's" in be.check_entry(text, {**TASK, "max_qubits": n - 1}, target(h, g))["reason"]
    assert "system qubits" in be.check_entry(text, {**TASK, "system_qubits": 6}, target(h, g))["reason"]


def test_the_declaration_schema_is_pinned_and_supported():
    schema = envelope_schema.load("block_encoding_declaration.schema.json")
    assert set(schema["properties"]["family"]["enum"]) == set(be.FAMILIES)
    assert not envelope_schema.errors(declaration(1.5, 0.1), schema)
