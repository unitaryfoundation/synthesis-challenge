"""Determinant-loading pilot: the check, a second check, the Clifford+T expansion, the designs and the lists."""

import pathlib
import random
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "spikes"))
import arith_pilot as ap  # noqa: E402
import det_pilot as dp  # noqa: E402
import extsim  # noqa: E402


def small(n=8, s=16, seed=3):
    rng = random.Random(seed)
    return n, s.bit_length() - 1, sorted(rng.sample(range(1 << n), s))


def both(n, r, ops, S):
    a, b = dp.check(n, r, ops, S), dp.check_independent(n, r, ops, S)
    assert (a is None) == (b is None), (a, b)
    return a


def test_the_checks_accept_correct_circuits_and_refuse_each_kind_of_fault():
    n, r, S = small()
    ops, _ = dp.batched(n, r, S)
    assert both(n, r, ops, S) is None
    anc = n + 1
    faults = {
        "AND target": [("CNOT", 0, anc), ("AND", 1, 2, anc)] + ops,  # an AND onto a dirty target
        "is not": [("AND_UNC", 0, 1, anc)] + ops,  # an AND_UNC whose target is not the AND
        "ancilla": ops + [("CNOT", 0, anc)],  # an ancilla left dirty
        "malformed": [("AND", 0, 0, anc)] + ops,
        "outside": ops + [("X", n - 1)],  # a string that is not in the list
    }
    for want, bad in faults.items():
        reason = both(n, r, bad, S)
        assert reason and (want in reason or want == "outside" and "outside" in reason), (want, reason)
    assert "malformed" in dp.check(n, r, [("T", 0)] + ops, S)
    i = next(i for i, op in enumerate(ops) if op[0] == "CNOT" and op[2] < n and op[1] >= n)
    assert both(n, r, ops[:i] + ops[i + 1:], S)  # a CNOT onto the system dropped
    assert "2^r distinct" in dp.check(n, r, ops, S[:-1] + S[:1])
    other = sorted(set(S[:-1]) | {next(x for x in range(1 << n) if x not in S)})
    assert both(n, r, ops, other)


def test_every_design_passes_both_checks_on_a_small_list():
    n, r, S = small(10, 32)
    circuits = [dp.batched(n, r, S)[0], dp.multilevel(S, n, r, 1, dict(t=2), dict(t=None))[0]]
    for kind, a in (("pagh", 0), ("complement", 0), ("complement", 1)):
        for lk in (dict(t=None), dict(t=2), dict(t=2, onehot_kept=False, mux_kept=False, fan=4)):
            ops, info = dp.hash_design(S, n, r, kind, r - 1, lk, lk, a=a, tries=400)
            assert ops is not None, info
            circuits.append(ops)
    for ops in circuits:
        assert both(n, r, ops, S) is None


def test_the_phase_argument_against_a_statevector():
    """The Clifford+T expansion maps each |k>|0> to |C_f(k)>|0> with amplitude exactly 1, and refuses a bad
    AND_UNC as the bit check does."""
    n, r, S = small(8, 16)
    ops, _ = dp.batched(n, r, S)
    width = 1 + max(q for op in ops for q in op[1:])
    assert width <= 14
    cols = [sum((k >> q & 1) << (width - 1 - q) for q in range(r)) for k in range(1 << r)]
    out = extsim.simulate(width, ops, inputs=cols)
    got = set()
    for col in range(1 << r):
        row = int(np.argmax(np.abs(out[:, col])))
        assert abs(out[row, col] - 1) < 1e-9 and np.abs(out[:, col]).sum() == pytest.approx(1)
        x = sum((row >> (width - 1 - q) & 1) << q for q in range(width))
        assert x < 1 << n  # every ancilla is back at 0
        got.add(x)
    assert got == set(S)
    bad = [("AND_UNC", 0, 1, n)] + ops
    with pytest.raises(extsim.BranchError):
        extsim.simulate(width, bad, inputs=cols)
    assert dp.check(n, r, bad, S)


@pytest.mark.parametrize("seed", range(4))
def test_lookups_load_their_table_and_leave_nothing_behind(seed):
    rng = random.Random(seed)
    for _ in range(40):
        m, w = rng.randint(1, 6), rng.randint(1, 5)
        words = [rng.getrandbits(w) if rng.random() < 0.7 else 0 for _ in range(rng.randint(1, 1 << m))]
        st = rng.choice([dict(t=None)] + [dict(t=t, onehot_kept=rng.random() < 0.5, mux_kept=rng.random() < 0.5,
                                               fan=rng.choice([1, 2, 8])) for t in range(4)]
                        + [dict(t=t, mono=True, mux_kept=rng.random() < 0.5) for t in range(4)])
        c = dp.Circuit(m + w)
        dp.lookup_xor(c, list(range(m)), words, list(range(m, m + w)), **st)
        width = max([c.n] + [q + 1 for op in c.ops for q in op[1:]])
        b = ap.run_bits(width, c.ops, m)
        assert not isinstance(b, str), b
        assert not any(b[m + w:]), st
        y = sum(ap.unpack(b[m + i], 1 << m).astype(np.int64) << i for i in range(w))
        assert all(y[x] == words[x] for x in range(len(words))), st


def test_unary_iteration_with_a_control():
    m, w = 4, 3
    words = [5, 0, 0, 7, 7, 7, 7, 1, 0, 0, 0, 0, 2, 2, 2, 2]
    c = dp.Circuit(m + 1 + w)
    dp.unary_xor(c, list(range(m)), words, list(range(m + 1, m + 1 + w)), ctl=m)
    b = ap.run_bits(max(c.n, m + 1 + w), c.ops, m + 1)
    y = sum(ap.unpack(b[m + 1 + i], 1 << (m + 1)).astype(np.int64) << i for i in range(w))
    assert all(y[x] == (words[x & 15] if x >> m else 0) for x in range(1 << (m + 1)))
    assert not any(b[m + 1 + w:])


def test_the_published_figures_are_reproduced_at_s_1024():
    """The baseline rebuilds of the earlier search, on the pinned H8 list."""
    S, n, r = dp.strings("h8", 1024), 16, 10
    ops, _ = dp.batched(n, r, S)
    assert dp.figures(n, ops) == (2560, 2560, 9) and dp.check(n, r, ops, S) is None
    ops, info = dp.hash_design(S, n, r, "complement", 9, dict(t=3, fan=64), dict(t=3, fan=64))
    assert dp.check(n, r, ops, S) is None and dp.check_independent(n, r, ops, S) is None
    assert dp.figures(n, ops) == (321, 17, 280)


def test_the_lists_are_pinned_and_ordered():
    L = dp.lists()
    assert {"h8", "h10", "n2", "n2-alt", "h8-lowdin"} <= set(L)
    for name, item in L.items():
        e = item["entries"]
        assert item["residual"] < 1e-12 and abs(item["s2"]) < 1e-12
        a = [abs(c) for _, c in e]
        assert all(x >= y - dp.TIE for x, y in zip(a, a[1:]))
        n, ne = item["n"], item["recipe"]["electrons"] // 2
        for x, _ in e[:64]:
            assert bin(x & int("01" * (n // 2), 2)).count("1") == ne == bin(x >> 1 & int("01" * (n // 2), 2)).count("1")
    # ties are broken by the string's value
    assert dp.order([(0.5, 9), (-0.5, 3), (0.7, 1)]) == [(0.7, 1), (-0.5, 3), (0.5, 9)]


def test_the_random_controls_stay_in_the_sector():
    S = dp.strings("h8", 256)
    sector = set(dp.sector("h8"))
    assert set(S) <= sector and len(sector) == dp.lists()["h8"]["sector"]
    for closed in (False, True):
        R = dp.random_list("h8", 256, seed=1, closed=closed)
        assert len(set(R)) == 256 and set(R) <= sector
    R = set(dp.random_list("h8", 256, seed=1, closed=True))
    norb = 8
    flip = [dp.interleave(sum((x >> 2 * p + 1 & 1) << p for p in range(norb)),
                          sum((x >> 2 * p & 1) << p for p in range(norb)), norb) for x in R]
    assert set(flip) == R


def test_the_monomial_one_hot_saves_m_minus_1_ands():
    for m in range(2, 8):
        words = list(range(1, (1 << m) + 1))
        tree = dp.lookup_alone(m, words, m + 1, dict(t=0))[0]
        mono = dp.lookup_alone(m, words, m + 1, dict(t=0, mono=True))[0]
        assert (tree, mono) == ((1 << m) - 2, (1 << m) - m - 1)


def test_twisted_buckets_and_the_local_search_give_valid_circuits_when_they_succeed():
    n, r, S = small(10, 32, seed=5)
    for kw in (dict(twists=2), dict(search="evict", steps=20000)):
        h = dp.solve_hash(S, r, "complement", r - 1, a=1, tries=400, **kw)
        assert h is not None
        ops = dp.build_hash(h, n, dict(t=2), dict(t=1))
        assert both(n, r, ops, S) is None


def test_the_searches_find_three_bits_that_split_the_h8_list_into_equal_parts():
    """The a = 3 of the balanced design, for the molecule and for a random list of its sector. The searches are
    randomised, so this is what they find, not a proof that a fourth bit does not exist."""
    S = dp.strings("h8", 1024)
    assert dp.max_balanced(S) == 3
    assert dp.quadratic_balanced(S, pool=10)[0] == 3
    assert dp.max_balanced(dp.random_list("h8", 1024, seed=1)) == 3


def test_the_headline_table_rebuilds():
    dp.run_headline(dp.HEADLINE[:2])
