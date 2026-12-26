"""Issue 381: the check of `spikes/select_rotations.py` extended toward FeMoco-sized block encodings.

Structured labels, adders by structure, more than 31 system qubits, the reflection, one orbital
rotated at a time and the electron-number shift. Each new path is compared with the old one where
both apply, and with simulation on small cases.
"""

import functools
import math
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import double_factorization as df  # noqa: E402
import select_rotations as sr  # noqa: E402

EPS = 5e-3


@functools.cache
def h4():
    terms, n = df.h4()
    h, g = df.integrals(terms, n)
    return terms, h, g


@functools.cache
def h4_expanded():
    """The circuit of tests/test_select_rotations.py, now with COMPARE hints."""
    terms, h, g = h4()
    c, alpha, _ = df.encode(df.factorize(h, g), 8, 7, 13)
    return c, alpha


@functools.cache
def h2_reflected(one_orbital, mu=1, b=2, pg_delta=1e-1):
    """H2 in STO-3G with the reflection: 4 system qubits, small enough to follow every amplitude."""
    h, g = df.hydrogen_chain(2)
    c, alpha, _, f0 = df.encode_reflected(h, g, mu, mu, b, one_orbital=one_orbital, pg_delta=pg_delta)
    return c, alpha, f0, h, g


@functools.cache
def h4_reflected(one_orbital):
    terms, h, g = h4()
    return df.encode_reflected(h, g, 8, 8, 12, one_orbital=one_orbital)


def shift_of(f0, electrons=4):
    return {"f": (f0, 0.0, 0.0), "electrons": electrons, "value": f0}


def edit(circuit, at, new=(), drop=0):
    ops = circuit["ops"]
    return {**circuit, "ops": [*ops[:at], *new, *ops[at + drop:]]}


def find(circuit, test, nth=0):
    return [i for i, op in enumerate(circuit["ops"]) if test(op)][nth]


def same_result(a, b):
    keys = ("bound", "operator_error", "word_error", "pg_error", "leakage")
    return all(math.isclose(a[k], b[k], rel_tol=1e-9, abs_tol=1e-15) for k in keys)


# --- 1. structured labels ---

def test_structured_labels_agree_with_enumeration():
    c, alpha = h4_expanded()
    terms = h4()[0]
    structured, enumerated = sr.certify(c, terms, alpha, EPS), sr.certify(c, terms, alpha, EPS, labels="enumerate")
    assert structured["passed"] and same_result(structured, enumerated)
    assert structured["label_bits"] == 10 and enumerated["label_bits"] == 16  # 9 index bits and a flag, not 7 coin bits
    for one in (False, True):
        r, alpha_r, f0, h, g = h2_reflected(one, mu=3)
        kw = {"measured": False, "shift": shift_of(f0, 2)}
        a = sr.certify(r, df.pauli_strings(h, g), alpha_r, **kw)
        b = sr.certify(r, df.pauli_strings(h, g), alpha_r, labels="enumerate", **kw)
        assert same_result(a, b) and a["flags"] == 3 and b["flags"] == 0


def test_a_wide_coin_costs_nothing_to_check():
    """Sixteen coin bits on each of the two registers: 39 bits of index and coin, 11 of them enumerated."""
    terms, h, g = h4()
    c, alpha, _, f0 = df.encode_reflected(h, g, 16, 16, 12)
    r = sr.certify(c, sr.Integrals(h, g, traceless=True), alpha, measured=False, shift=shift_of(f0))
    assert r["labels"] == 39 and r["label_bits"] == 10 and r["bound"] < 2e-2


def comparisons(c):
    return [i for i, op in enumerate(c["ops"]) if op[0] == "COMPARE"]


def test_a_comparison_is_checked_and_locked():
    c, alpha = h4_expanded()
    terms = h4()[0]
    first, second = comparisons(c)
    # A wrong comparator: one gate dropped from the first block.
    assert "not the comparison" in sr.verdict(edit(c, first + 3, drop=1), terms, alpha, EPS)
    # The undoing block is not the exact inverse.
    assert "not the inverse" in sr.verdict(edit(c, second + 3, drop=1), terms, alpha, EPS)
    _, coin, limit, flag = c["ops"][first]
    end = find(c, lambda op: op[0] == "ENDCOMPARE")
    w = c["n"]
    grown = {**c, "n": w + 1}
    # A coin read outside the comparison, a limit written while it is open, a hidden carry read.
    assert "coin is used outside" in sr.verdict(edit(grown, end + 1, [("CNOT", coin[0], w), ("CNOT", coin[0], w)]),
                                                terms, alpha, EPS)
    assert "locked" in sr.verdict(edit(c, end + 1, [("X", limit[0]), ("X", limit[0])]), terms, alpha, EPS)
    carry = next(q for op in c["ops"][first + 1:end] if op[0] == "AND" for q in op[3:] if q != flag)
    assert "locked" in sr.verdict(edit(grown, end + 1, [("CNOT", carry, w), ("CNOT", carry, w)]), terms, alpha, EPS)
    # A coin compared a second time, after its first comparison was undone: the two flags would be correlated.
    again = find(c, lambda op: op[0] == "ENDCOMPARE", 1) + 1
    assert "compared once" in sr.verdict(edit(c, again, c["ops"][first:end + 1]), terms, alpha, EPS)
    # The flag may be read: a CZ between it and a label bit is a sign on some labels, which the bound sees.
    signed = edit(c, end + 1, [("CZ", flag, c["block"][0])])
    assert sr.verdict(signed, terms, alpha, EPS).startswith("bound")


# --- 2. adders by structure ---

def test_adders_by_structure_agree_with_truth_tables():
    c, alpha = h4_expanded()
    terms = h4()[0]
    table = sr.certify(c, terms, alpha, EPS, adders="table")
    structure = sr.certify(c, terms, alpha, EPS, adders="structure")
    assert same_result(table, structure)
    begin = find(c, lambda op: op[0] == "BEGIN")
    end = find(c, lambda op: op[0] == "END")
    # The carry chain broken in the middle of an adder.
    at = next(i for i in range(begin, end) if c["ops"][i][0] == "CNOT" and c["ops"][i][1] not in c["system"]
              and c["ops"][i][2] in c["pg"] and i > begin + 20)
    bad = sr.verdict(edit(c, at, drop=1), terms, alpha, EPS, adders="structure")
    assert bad != "pass" and bad == sr.verdict(edit(c, at, drop=1), terms, alpha, EPS, adders="table")


# --- 3. more than 31 system qubits ---

def test_pauli_select_on_40_system_qubits_is_exact():
    rng = np.random.default_rng(381)
    n = 40
    strings = set()
    while len(strings) < 6:  # an even number of Ys, as `pauli_groups` needs
        p = "".join(rng.choice(list("IXYZ"), n))
        if p.count("Y") % 2 == 0 and set(p) != {"I"}:
            strings.add(p)
    terms = [(p, c) for p, c in zip(sorted(strings), (1.0, -0.5, 0.25, 0.25, -1.0, 1.0))]
    c, alpha, _ = df.encode(df.pauli_groups(terms), n, 4, measure=False)
    r = sr.certify(c, terms, alpha, 1e-9, measured=False)
    assert r["passed"] and r["operator_error"] < 1e-12  # dyadic weights: the alias table is exact
    wrong = [(p, x * (1.01 if i == 0 else 1)) for i, (p, x) in enumerate(terms)]
    assert sr.verdict(c, wrong, alpha, 1e-3, measured=False).startswith("bound")


def test_a_factorized_hamiltonian_on_40_system_qubits():
    h, g = df.random_factorized(20, 2, 7)
    c, alpha, _, f0 = df.encode_reflected(h, g, 12, 12, 14)
    target = sr.Integrals(h, g, traceless=True)
    kw = {"measured": False, "shift": shift_of(f0, 20)}
    r = sr.certify(c, target, alpha, 2.0, **kw)  # alpha is about 196 here
    assert len(c["system"]) == 40 and r["form"] == "fermion" and r["passed"]
    for a in (alpha * 1.01, alpha * 0.99):
        assert sr.verdict(c, target, a, 2.0, **kw).startswith("bound")


# --- 4. the reflection, against simulation ---

@pytest.mark.parametrize("one_orbital", (False, True), ids=("whole basis", "one orbital"))
def test_the_reflection_rule_matches_simulation(one_orbital):
    c, alpha, f0, h, g = h2_reflected(one_orbital)
    B, leak = sr.simulate_block(c)
    r = sr.certify(c, df.strings_of(alpha * B, 4), alpha, measured=False)
    assert r["reflection"] == -1 and r["operator_error"] <= r["pg_error"] + r["rounding"] + 1e-12
    assert alpha * leak <= r["leakage"] + 1e-12
    # Against the Hamiltonian: the bound holds and is near the true error.
    terms = df.pauli_strings(h, g)
    error = np.linalg.norm(alpha * B - sr.dense(sr.string_terms(terms), 4) - f0 * np.eye(16), 2)
    for target, form in ((terms, "majorana"), (sr.Integrals(h, g, traceless=True), "fermion")):
        bound = sr.certify(c, target, alpha, measured=False, shift=shift_of(f0, 2))["bound"]
        assert error <= bound <= (1.1 if form == "majorana" else 4) * error


def test_the_two_forms_derive_the_same_operator():
    terms, h, g = h4()
    c, alpha, _, f0 = h4_reflected(True)
    kw = {"measured": False, "shift": shift_of(f0), "keep": True}
    m = sr.certify(c, terms, alpha, **kw)
    f = sr.certify(c, sr.Integrals(h, g, traceless=True), alpha, **kw)
    a, b = sr.pauli_terms(m["derived"]), sr.fermion_to_pauli(f["derived"])
    assert max(abs(a.get(p, 0) - b.get(p, 0)) for p in a.keys() | b.keys()) < 1e-12
    assert m["passed"] is None and m["bound"] <= f["bound"]


def test_centred_form_is_exact_and_bounds_the_norm():
    rng = np.random.default_rng(5)
    N, n = 4, 2
    A = {}

    def centred(i, j):
        if (i, j) not in A:
            A[i, j] = sr.fermion_to_pauli(sr.Fermion(N, -0.5 * (i == j), np.outer(np.eye(N)[i], np.eye(N)[j]) + 0j))
        return A[i, j]

    def times(p, q):
        out = {}
        for (x1, z1), c1 in p.items():
            for (x2, z2), c2 in q.items():
                x, z, k = sr.pmul((x1, z1, (x1 & z1).bit_count()), (x2, z2, (x2 & z2).bit_count()))
                out[x, z] = out.get((x, z), 0) + c1 * c2 * 1j ** ((k - (x & z).bit_count()) % 4)
        return out

    for _ in range(4):
        op = sr.Fermion(N, rng.normal(), rng.normal(size=(N, N)) + 0j,
                        {(s, t): rng.normal(size=(n,) * 4) for s in (0, 1) for t in (0, 1)})
        c, hh, Q, M = sr.centred_parts(op)
        rebuilt = {(0, 0): c}
        parts = [(hh[i, j], centred(i, j)) for i in range(N) for j in range(N)]
        parts += [(q[a, b, x, y], times(centred(2 * a + s, 2 * b + s), centred(2 * x + s, 2 * y + s)))
                  for s, q in Q.items() for a, b, x, y in np.ndindex(q.shape)]
        parts += [(M[a, b, x, y], times(centred(2 * a, 2 * b), centred(2 * x + 1, 2 * y + 1))) for a, b, x, y in np.ndindex(M.shape)]
        for w, p in parts:
            for key, v in p.items():
                rebuilt[key] = rebuilt.get(key, 0) + w * v
        want = sr.fermion_to_pauli(op)
        assert max(abs(want.get(k, 0) - rebuilt.get(k, 0)) for k in want.keys() | rebuilt.keys()) < 1e-12
        assert np.linalg.norm(sr.dense(want, N), 2) <= sr.fermion_distance(op, sr.Fermion(N)) + 1e-12


def test_a_reflection_that_is_not_one_is_refused():
    c, alpha, f0, h, g = h2_reflected(False, mu=6, b=10, pg_delta=1e-6)
    terms, kw = df.pauli_strings(h, g), {"measured": False, "shift": shift_of(f0, 2)}
    assert sr.verdict(c, terms, alpha, 0.02, **kw) == "pass"
    start, end = find(c, lambda op: op[0] == "REFLECT"), find(c, lambda op: op[0] == "ENDREFLECT")
    z = next(i for i in range(start, end) if c["ops"][i][0] == "Z")
    # Without the sign flip around Z, D is 1 - 2|0><0|: a valid reflection, but the wrong one.
    assert sr.verdict(edit(c, z - 1, [("Z", c["ops"][z][1])], drop=3), terms, alpha, 0.02, **kw).startswith("bound")
    # One AND of the ladder missing: the phase is no longer that of a reflection.
    ladder = [i for i in range(start, z) if c["ops"][i][0] == "AND"]
    assert sr.verdict(edit(c, ladder[-1], drop=1), terms, alpha, 0.02, **kw) != "pass"
    # A missing Hadamard, a qubit left depending on the reflected labels, a measurement.
    assert "starts and ends with H" in sr.verdict(edit(c, start + 1, drop=1), terms, alpha, 0.02, **kw)
    inner = c["ops"][start][1]
    w = c["n"]
    dirty = edit({**c, "n": w + 1}, start, [("CNOT", inner[0], w)])
    dirty = edit(dirty, find(dirty, lambda op: op[0] == "ENDREFLECT") + 1, [("CNOT", inner[0], w)])
    assert "depends on the reflected labels" in sr.verdict(dirty, terms, alpha, 0.02, **kw)
    assert "measurement" in sr.verdict(edit(c, 0, [("MX", w)]) | {"n": w + 1}, terms, alpha, 0.02, **kw)


def test_alpha_and_the_shift_must_be_right():
    c, alpha, f0, h, g = h2_reflected(True, mu=6, b=10, pg_delta=1e-6)
    terms, kw = df.pauli_strings(h, g), {"measured": False}
    assert sr.verdict(c, terms, alpha, 0.01, shift=shift_of(f0, 2), **kw) == "pass"
    for a, f in ((alpha * 1.01, f0), (alpha * 0.99, f0), (alpha, f0 + 0.01), (alpha, f0 - 0.01)):
        assert sr.verdict(c, terms, a, 0.01, shift=shift_of(f, 2), **kw).startswith("bound")
    assert sr.verdict(c, terms, alpha, 0.01, **kw).startswith("bound")  # no shift declared
    with pytest.raises(sr.Refused, match="not f"):
        sr.certify(c, terms, alpha, shift={"f": (f0, 0, 0), "electrons": 2, "value": f0 + 1e-3}, **kw)


# --- 5. one orbital at a time ---

def test_one_orbital_at_a_time_checks_and_costs_less():
    terms, h, g = h4()
    whole, one = h4_reflected(False), h4_reflected(True)
    cost = [sum(t for p, t in x[2].items() if p != "phase gradient") for x in (whole, one)]
    assert cost[1] < cost[0]
    for c, alpha, _, f0 in (whole, one):
        r = sr.certify(c, terms, alpha, 1e-2, measured=False, shift=shift_of(f0))
        assert r["passed"] and r["reflection"] == -1
    # A wrong orbital: the basis of the one-body term turned by 0.05 in one plane.
    e, U0, facs = df.factors(h, g)
    turn = np.eye(4)
    turn[1:3, 1:3] = [[math.cos(0.05), -math.sin(0.05)], [math.sin(0.05), math.cos(0.05)]]
    real = df.factors
    try:
        df.factors = lambda *a, **k: (e, turn @ U0, facs)
        c, alpha, _, f0 = df.encode_reflected(h, g, 8, 8, 12)
    finally:
        df.factors = real
    assert sr.verdict(c, terms, alpha, 1e-2, measured=False, shift=shift_of(f0)).startswith("bound")


# --- 6. the shift identity ---

def test_an_electron_number_shift_is_proved_coefficient_by_coefficient():
    terms, h, g = h4()
    f1, f2 = 0.3, -0.2
    # H + f1 N + f2 N^2 as integrals: N = sum E_pp, N^2 = sum E_pp E_qq.
    n = len(h)
    g2 = g + 2 * f2 * np.einsum("pq,rs->pqrs", np.eye(n), np.eye(n))
    h2 = h + (f1 + f2) * np.eye(n)
    c, alpha, _ = df.encode(df.factorize(h2, g2), 8, 7, 13, measure=False)
    # The circuit drops the identity, so f0 is minus the identity part of f1 N + f2 N^2.
    f0 = -sr.number_shift((0.0, f1, f2), 8, sr.MajoranaForm(8))[0, 0]
    shift = {"f": (f0, f1, f2), "electrons": 4, "value": f0 + 4 * f1 + 16 * f2}
    kw = {"measured": False, "shift": shift}
    assert sr.verdict(c, terms, alpha, 2e-2, **kw) == "pass"
    assert sr.verdict(c, sr.Integrals(h, g, traceless=True), alpha, 2e-1, **kw) == "pass"
    wrong = {**shift, "f": (f0, f1, f2 + 0.01), "value": f0 + 4 * f1 + 16 * (f2 + 0.01)}
    assert sr.verdict(c, terms, alpha, 2e-2, measured=False, shift=wrong).startswith("bound")
    with pytest.raises(sr.Refused, match="not f"):
        sr.certify(c, terms, alpha, measured=False, shift={**shift, "value": shift["value"] + 0.1})
    # With the reflection: f2 < 0 makes one factor negative, and its sign rides on the first half.
    e, _, facs = df.factors(h2, g2)
    assert any(w < 0 for w, _, _ in facs)
    rc, ralpha, _, rf0 = df.encode_reflected(h2, g2, 10, 10, 13)
    rshift = {"f": (rf0 + f0, f1, f2), "electrons": 4, "value": rf0 + f0 + 4 * f1 + 16 * f2}
    assert sr.verdict(rc, terms, ralpha, 1e-2, measured=False, shift=rshift) == "pass"
    # On the sector of 4 electrons, alpha B is H + f(4) within the bound.
    r = sr.certify(c, terms, alpha, measured=False, shift=shift, keep=True)
    H = sr.dense(sr.string_terms(terms), 8)
    sector = np.flatnonzero(np.array([bin(i).count("1") for i in range(256)]) == 4)
    want = H[np.ix_(sector, sector)] + shift["value"] * np.eye(len(sector))
    got = alpha * sr.dense(sr.pauli_terms(r["derived"]), 8)
    assert np.linalg.norm(got[np.ix_(sector, sector)] - want, 2) <= r["bound"]


# --- 7. no measurement ---

def test_measurement_is_refused_and_unitary_uncomputation_is_paid():
    c, alpha = h4_expanded()
    with pytest.raises(sr.Refused, match="measurement"):
        sr.certify(c, h4()[0], alpha, measured=False)
    free, alpha_free, tally = df.encode(df.factorize(*h4()[1:]), 8, 7, 13, measure=False)
    r = sr.certify(free, h4()[0], alpha_free, EPS, measured=False)
    assert r["passed"] and not any(op[0] in sr.MEASURED for op in free["ops"])
    ands = sum(op[0] in ("AND", "AND_UNC") for op in free["ops"])
    assert r["t_count"] == 4 * ands + sum(op[0] in ("T", "Tdg") for op in free["ops"])
