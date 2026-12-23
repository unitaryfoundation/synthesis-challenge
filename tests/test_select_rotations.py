"""SELECT with basis rotations: the bound against simulation, and the circuits the check must refuse."""

import functools
import math
import pathlib
import sys

import numpy as np
import pytest
from scipy.stats import ortho_group

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import double_factorization as df  # noqa: E402
import extsim  # noqa: E402
import select_rotations as sr  # noqa: E402

EPS = 5e-3
ANGLE = -4 * math.pi * 3 / 8  # an odd multiple of the step of 3 bits, so every gradient qubit matters


@functools.cache
def h4():
    terms, n = df.h4()
    return terms, df.factorize(*df.integrals(terms, n))


@functools.cache
def h4_circuit():
    """182 qubits; every index value and every coin is covered."""
    c, alpha, _ = df.encode(h4()[1], 8, 7, 13)
    return c, alpha


@functools.cache
def h4_words():
    c, alpha, _ = df.encode(h4()[1], 8, 7, words=3e-5)
    return c, alpha


def edit(circuit, at, new=(), drop=0):
    ops = circuit["ops"]
    return {**circuit, "ops": [*ops[:at], *new, *ops[at + drop:]]}


def find(circuit, test, nth=0):
    return [i for i, op in enumerate(circuit["ops"]) if test(op)][nth]


def refusal(circuit, alpha, terms=None, eps=EPS):
    why = sr.verdict(circuit, terms or h4()[0], alpha, eps)
    assert why != "pass"
    return why


def toy(**kw):
    """Three bases on two spinless orbitals, through alias sampling and measured lookups. About 30 qubits."""
    pairs = [(.4, 0, 1), (.2, 0, 2), (-.3, 0, 3)]
    groups = [(ortho_group.rvs(2, random_state=i), pairs[i % 2:]) for i in range(3)]
    return df.encode(groups, 2, 1, spins=1, **kw)[:2]


# --- the bound is right ---

def test_the_factorization_and_the_integrals_reproduce_h4():
    terms, _ = h4()
    h, g = df.integrals(terms, 4)
    again, want = dict(df.pauli_strings(h, g)), dict(terms)
    assert max(abs(again.get(p, 0) - want.get(p, 0)) for p in again.keys() | want.keys()) < 1e-12
    chain = sr.dense(sr.string_terms(df.pauli_strings(*df.hydrogen_chain(4))), 8)
    assert np.allclose(np.linalg.eigvalsh(chain), np.linalg.eigvalsh(sr.dense(sr.string_terms(terms), 8)), atol=1e-8)


def test_alias_table_draws_the_exact_distribution():
    p = np.random.default_rng(2).random(11)
    alt, keep, counts = df.alias_table(p, 4, 6)
    drawn = np.zeros(16, dtype=int)
    for i in range(16):
        drawn[i] += keep[i]
        drawn[alt[i]] += 64 - keep[i]
    assert (drawn == counts).all() and np.abs(counts[:11] / 1024 - p / p.sum()).max() < 1 / 1024


@pytest.mark.parametrize("delta", (None, 1e-1, 1e-3))
def test_the_bound_holds_against_dense_simulation_at_12_qubits(delta):
    c = df.small(ANGLE, 3, delta)
    assert c["n"] == (12 if delta is None else 4)
    columns = np.array([0, 2, 1, 3]) << (c["n"] - 4)
    V = extsim.simulate(c["n"], [op for op in c["ops"] if op[0] not in sr.MARKS], inputs=columns)
    error = np.linalg.norm(V[columns] - df.small_ideal(ANGLE), 2)
    r = sr.certify(c, df.strings_of(df.small_ideal(ANGLE), 2), 1.0)
    assert error <= r["bound"] <= (1e-5 if delta is None else 10 * delta)
    assert np.allclose(sr.simulate_block(c)[0], V[columns], atol=1e-12)


@pytest.mark.parametrize("kw", ({"b": 3, "pg_delta": 1e-1}, {"words": 1e-1}), ids=("adders", "words"))
def test_the_derived_operator_matches_simulation_through_lookups_and_measurements(kw):
    c, alpha = toy(**kw)
    for seed in (0, 1):  # two sets of measurement outcomes
        B, leak = sr.simulate_block(c, np.random.default_rng(seed))
        r = sr.certify(c, df.strings_of(alpha * B, 2), alpha)
        assert r["operator_error"] <= r["word_error"] + r["pg_error"] + r["rounding"]
        assert alpha * leak <= r["leakage"] + 1e-12


def test_random_defects_never_get_a_bound_below_the_true_error():
    rng = np.random.default_rng(189)
    names, judged, refused = ["X", "Z", "H", "T", "S"], 0, 0
    bases = [df.small(ANGLE), df.small(ANGLE, delta=1e-1)]
    terms = df.strings_of(df.small_ideal(ANGLE), 2)
    for trial in range(240):
        c = bases[trial % 2]
        at, kind = int(rng.integers(len(c["ops"]))), int(rng.integers(4))
        a, b = (int(q) for q in rng.choice(c["n"], 2, replace=False))
        new = [[], [(names[rng.integers(5)], a)], [("CNOT", a, b)], [("CZ", a, b)]][kind]
        bad = edit(c, at, new, drop=kind == 0)
        try:
            r = sr.certify(bad, terms, 1.0)
        except sr.Refused:
            refused += 1
            continue
        judged += 1
        B, leak = sr.simulate_block(bad)
        assert np.linalg.norm(B - df.small_ideal(ANGLE), 2) <= r["bound"] + 1e-12, (trial, at, new)
        assert leak <= r["leakage"] + 1e-12, (trial, at, new)
    assert judged > 40 and refused > 40


def test_h4_passes_far_past_the_dense_limit():
    c, alpha = h4_circuit()
    r = sr.certify(c, h4()[0], alpha, EPS)
    assert r["passed"] and r["qubits"] > 150 and r["blocks"] == 48 and r["word_error"] == 0
    assert r["t_count"] == sr.t_count(c["ops"])
    c, alpha = h4_words()
    r = sr.certify(c, h4()[0], alpha, EPS)
    assert r["passed"] and r["blocks"] == 528 and 0 < r["word_error"] < r["word_error_worst_label"]


def test_truncating_the_factorization_shows_up_in_the_bound():
    terms, groups = h4()
    c, alpha, _ = df.encode(groups[:3], 8, 7, 13)
    dropped = [(None, [it for _, items in groups[3:] for it in items])]
    assert sr.certify(c, terms, alpha)["operator_error"] > 0.05 * sum(abs(x) for x, _, _ in dropped[0][1])


def test_paulis_at_two_places_of_a_rotation_multiply():
    c = df.small(ANGLE)
    at = find(c, lambda op: op[0] == "END", 0) + 1
    both = edit(edit(c, find(c, lambda op: op[0] == "END", -1) + 1, [("CNOT", 0, 3), ("CZ", 1, 2)]), at, [("CZ", 0, 3)])
    B, _ = sr.simulate_block(both)
    r = sr.certify(both, df.strings_of(B, 2), 1.0)
    assert r["bound"] < 1e-5 and not np.allclose(B, df.small_ideal(ANGLE), atol=0.1)


# --- defects ---

def test_a_wrong_angle_is_refused():
    terms, groups = h4()
    c, s = math.cos(0.05), math.sin(0.05)
    turn = np.eye(4)
    turn[1:3, 1:3] = [[c, -s], [s, c]]
    bad = [groups[0], (turn @ groups[1][0], groups[1][1]), *groups[2:]]
    circuit, alpha, _ = df.encode(bad, 8, 7, 13)
    assert refusal(circuit, alpha).startswith("bound")
    # A bit changed in the loaded angles, but not in the table that erases them.
    c, alpha = h4_circuit()
    scope = find(c, lambda op: op[0] == "SCOPE")
    angle = next(q for op in c["ops"][find(c, lambda op: op[0] == "BEGIN"):] if op[0] == "AND" for q in op[1:2])
    at = max(i for i in range(scope, find(c, lambda op: op[0] == "BEGIN"))
             if c["ops"][i][0] == "CNOT" and c["ops"][i][2] == angle)
    assert "leaves a phase" in refusal(edit(c, at, drop=1), alpha)


def test_a_wrong_word_and_a_wrong_control_are_refused():
    c, alpha = h4_words()
    t = find(c, lambda op: op[0] == "T")
    assert refusal(edit(c, t, [("Tdg", c["ops"][t][1])], drop=1), alpha).startswith("bound")
    begin = find(c, lambda op: op[0] == "BEGIN", 30)
    at = next(i for i in range(begin, len(c["ops"])) if c["ops"][i][0] == "CNOT")
    _, _, target = c["ops"][at]
    # Controlled by an index bit instead of the unary flag: right for some index values only.
    assert refusal(edit(c, at, [("CNOT", c["block"][0], target)], drop=1), alpha).startswith("bound")


def test_dirty_work_qubits_are_refused():
    c, alpha = h4_circuit()
    work = c["ops"][find(c, lambda op: op[0] == "AND")][3]
    last_h = find(c, lambda op: op == ("H", c["block"][0]), -1)
    assert "is not 0" in refusal(edit(c, last_h, [("CNOT", c["block"][0], work)]), alpha)
    # Dirty on entry to the scope, on a carry that only adder blocks use and that they assume clean.
    begin = find(c, lambda op: op[0] == "BEGIN")
    carry = next(op[3] for op in c["ops"][begin:] if op[0] == "AND")
    scope, end = (find(c, lambda op, m=m: op[0] == m) for m in ("SCOPE", "ENDSCOPE"))
    flip = [("CNOT", c["block"][8], carry)]
    assert "enters the scope dirty" in refusal(edit(edit(c, end + 1, flip), scope, flip), alpha)


def test_a_block_cannot_reach_outside_itself():
    c, alpha = h4_circuit()
    begin = find(c, lambda op: op[0] == "BEGIN")
    q = c["ops"][begin + 1][1]
    other = next(s for s in c["system"] if s != q)
    assert "one system qubit" in refusal(edit(c, begin + 1, [("CZ", q, other)]), alpha)
    data = c["block"][0]
    assert "not restored" in refusal(edit(c, begin + 1, [("CNOT", q, data)]), alpha)
    w, alpha = h4_words()
    begin = find(w, lambda op: op[0] == "BEGIN")
    at = next(i for i in range(begin, len(w["ops"])) if w["ops"][i][0] == "CNOT")
    _, control, target = w["ops"][at]
    assert "does not belong" in refusal(edit(w, at, [("CNOT", target, control)]), alpha)


def test_moving_dropping_or_nesting_the_hints_gains_nothing():
    c, alpha = h4_circuit()
    begin, end = find(c, lambda op: op[0] == "BEGIN"), find(c, lambda op: op[0] == "END")
    b, e = c["ops"][begin], c["ops"][end]
    moved = edit(edit(c, end, drop=1), end - 3, [e])
    assert "pg register" in refusal(moved, alpha)
    assert "nest" in refusal(edit(c, begin + 1, [b]), alpha)
    assert "empty block" in refusal(edit(c, begin, [b, e]), alpha)
    assert "pg register" in refusal({**c, "ops": [op for op in c["ops"] if op[0] not in ("BEGIN", "END")]}, alpha)
    # T gates count wherever they stand, and outside a block they are refused.
    extra = edit(c, begin, [("T", c["system"][0]), ("Tdg", c["system"][0])])
    assert sr.t_count(extra["ops"]) == sr.t_count(c["ops"]) + 2
    assert "outside a rotation block" in refusal(extra, alpha)
    # The system register may not be used outside the scope, and a scope may not read a block qubit in H.
    scope = find(c, lambda op: op[0] == "SCOPE")
    assert "outside the scope" in refusal(edit(c, scope, [("Z", c["system"][0])]), alpha)
    assert "in H" in refusal(edit(c, 0, [c["ops"][scope]]), alpha)


# --- defects the 2n x 2n matrix or a loose convention would miss ---

def verdict_small(bad, eps=1e-3):
    return sr.verdict(bad, df.strings_of(df.small_ideal(ANGLE), 2), 1.0, eps)


def test_a_full_turn_is_a_sign_and_is_not_missed():
    c = df.small(ANGLE)
    assert verdict_small(c) == "pass"
    begin = find(c, lambda op: op[0] == "BEGIN")
    top, q = c["pg"][0], c["system"][0]
    # x -> x + 2^(b-1): exp(i pi) on both values of q, a global sign.
    assert verdict_small(edit(c, begin, [("BEGIN",), ("CNOT", q, top), ("X", top), ("CNOT", q, top), ("END",)])
                         ).startswith("bound 2.0")
    # For one index value only, it is a sign on that branch.
    one = [("BEGIN",), ("CNOT", 1, top), ("CNOT", q, top), ("CNOT", q, top), ("END",)]
    assert verdict_small(edit(c, begin, one)).startswith("bound")


def test_global_phases_count():
    c = df.small(ANGLE)
    begin, q = find(c, lambda op: op[0] == "BEGIN"), c["system"][0]
    # (S H)^3 is exp(i pi / 4) times the identity: every Pauli comes back, the phase does not.
    why = verdict_small(edit(c, begin, [(g, q) for _ in range(3) for g in ("H", "S")]))
    assert why.startswith("bound 7.") and "e-01" in why
    # A measured qubit whose fixup leaves the same phase on every label is still a sign on half the branches.
    w = c["n"]
    extra = [("X", w), ("Z_IF", w, 1), ("X", w)]
    at = find(c, lambda op: op == ("X", 1))
    assert "leaves a phase" in verdict_small({**edit(c, at, [("MX", w), *extra]), "n": w + 1})


def test_a_wrong_or_abandoned_gradient_state_is_refused():
    c = df.small(ANGLE)
    t = find(c, lambda op: op[0] == "Tdg")
    assert verdict_small(edit(c, t, drop=1)) != "pass"
    end = find(c, lambda op: op[0] == "END", -1)
    left = [op for i, op in enumerate(c["ops"]) if i <= end or not set(sr.qubits_of(op)) & set(c["pg"])]
    assert "leakage" in verdict_small({**c, "ops": left})


def test_a_rotation_that_is_not_undone_is_charged_in_full():
    c = df.small(ANGLE)
    begin, end = find(c, lambda op: op[0] == "BEGIN", -1), find(c, lambda op: op[0] == "END", -1)
    bad = edit(c, begin, drop=end + 1 - begin)
    r = sr.certify(bad, df.strings_of(df.small_ideal(ANGLE), 2), 1.0)
    assert np.linalg.norm(sr.simulate_block(bad)[0] - df.small_ideal(ANGLE), 2) <= r["bound"] and r["bound"] > 0.1


def test_an_axis_outside_the_free_fermion_group_is_refused():
    c = df.small(ANGLE, delta=1e-1)
    # Rotating about X on the second qubit alone is one Majorana operator with a string, not a pair.
    word = [("H", 3), ("BEGIN",), ("T", 3), ("END",), ("H", 3)]
    assert "pair of Majorana" in verdict_small(edit(c, 2, word))


def test_a_large_declared_alpha_buys_nothing():
    c, alpha = h4_circuit()
    assert sr.verdict(c, h4()[0], alpha * 1.01, EPS).startswith("bound")
    assert sr.verdict(c, h4()[0], alpha * 0.99, EPS).startswith("bound")
