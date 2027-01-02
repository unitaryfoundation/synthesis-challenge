"""The symbolic dirty-register check of spikes/dirty_check.py (issue 471's pilot): it agrees with verify/arithmetic.py
wherever both apply, and with a dense state vector on tiny circuits, measurement branches and phases included."""

import math
import pathlib
import random
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verify"))
sys.path.insert(0, str(ROOT / "spikes"))

import arithmetic  # noqa: E402
import dirty_check as dc  # noqa: E402
import dirty_lookup as dl  # noqa: E402
import qrom_caps_bench as qb  # noqa: E402

BUILDERS = [("select_copy", dl.select_copy, (2,)), ("select_copy_s3", dl.select_copy, (3,)),
            ("select_copy_flags", dl.select_copy_flags, (2,)), ("select_swap_dirty", dl.select_swap_dirty, (2,))]


def merged_verdict(n, inp, out, dirty, ops, table, k, w):
    """Pass or fail from verify/arithmetic.py on a test qrom task."""
    t = qb.task(table, k, w, len(dirty), max_ops=max(1, len(ops)), max_qubits=n)
    if not dirty:
        t["spec"].pop("dirty_bits")
    text = arithmetic.format_circuit(t["id"], n, inp, out, ops, dirty)
    return arithmetic.check_entry(text, t)["passed"]


def spike_verdict(n, inp, out, dirty, ops, table):
    return dc.check(n, ops, inp, dirty, out, table) is None


def _random_circuit(rng, k, w, d, n_anc):
    """As in tests/test_arithmetic_qrom.py: C, a copy into the output (plain or by the dirty toggle), C undone."""
    addr, out = list(range(k)), list(range(k, k + w))
    dirty = list(range(k + w, k + w + d))
    anc = list(range(k + w + d, k + w + d + n_anc))
    fresh, live, c = list(anc), list(addr) + list(dirty), []
    for _ in range(rng.randrange(2, 10)):
        r = rng.random()
        if r < 0.45 and fresh:
            a, b = rng.sample(live, 2)
            t = fresh.pop(0)
            c.append(("AND", a, b, t))
            live.append(t)
        elif r < 0.8:
            src, dst = rng.sample(live, 2)
            c.append(("CNOT", src, dst))
        else:
            c.append(("X", rng.choice(live)))
    values = [q for q in live if q not in dirty]
    copy = []
    for o in out:
        for _ in range(rng.randrange(0, 3)):
            v = rng.choice(values)
            if rng.random() < 0.5:
                z = rng.choice(dirty)
                if z != v:
                    copy += [("CNOT", z, o), ("CNOT", v, z), ("CNOT", z, o), ("CNOT", v, z)]
                    continue
            copy.append(("CNOT", v, o))
    undo = [("AND_UNC", *op[1:]) if op[0] == "AND" else op for op in reversed(c)]
    return k + w + d + n_anc, addr, out, dirty, c + copy + undo


def _table_at_z0(n, inp, out, dirty, ops, k):
    b = arithmetic.run_bits(n, ops, inp + dirty)
    if isinstance(b, str):
        return [0] * (1 << k)
    return [sum(((b[q] >> x) & 1) << j for j, q in enumerate(out)) for x in range(1 << k)]


def _mutants(rng, n, ops, count):
    """Single-gate defects: an op deleted, or one qubit of an op changed."""
    out = []
    for _ in range(count):
        i = rng.randrange(len(ops))
        if rng.random() < 0.5:
            out.append(ops[:i] + ops[i + 1:])
        else:
            op = list(ops[i])
            j = rng.randrange(1, len(op))
            op[j] = rng.randrange(n)
            out.append(ops[:i] + [tuple(op)] + ops[i + 1:])
    return out


def test_random_circuits_and_their_defects_get_the_same_verdict_from_both_checks():
    rng = random.Random(471)
    counts = {"pass": 0, "fail": 0}
    for _ in range(600):
        k, w, d = rng.randrange(2, 5), rng.randrange(1, 4), rng.randrange(1, 4)
        n, inp, out, dirty, ops = _random_circuit(rng, k, w, d, rng.randrange(2, 6))
        table = _table_at_z0(n, inp, out, dirty, ops, k)[:rng.randrange(1, (1 << k) + 1)]
        for circ in [ops] + _mutants(rng, n, ops, 3):
            a = merged_verdict(n, inp, out, dirty, circ, table, k, w)
            b = spike_verdict(n, inp, out, dirty, circ, table)
            assert a == b, (k, w, d, circ)
            counts["pass" if a else "fail"] += 1
    assert counts["pass"] >= 300 and counts["fail"] >= 300, counts


@pytest.mark.parametrize("name, build, args", BUILDERS)
def test_the_constructions_and_their_defects_get_the_same_verdict_from_both_checks(name, build, args):
    rng = random.Random(name)
    for k, w, size in ((5, 2, 29), (6, 3, 64), (7, 2, 100)):
        table = [rng.randrange(1 << w) for _ in range(size)]
        n, inp, out, dirty, ops = build(table, k, w, *args)
        if k + len(dirty) > arithmetic.MAX_PATTERN_BITS:
            continue
        assert merged_verdict(n, inp, out, dirty, ops, table, k, w)
        assert spike_verdict(n, inp, out, dirty, ops, table)
        wrong = [table[0] ^ 1] + table[1:]
        assert not merged_verdict(n, inp, out, dirty, ops, wrong, k, w)
        assert not spike_verdict(n, inp, out, dirty, ops, wrong)
        refused = 0
        for circ in _mutants(rng, n, ops, 60):
            a = merged_verdict(n, inp, out, dirty, circ, table, k, w)
            assert a == spike_verdict(n, inp, out, dirty, circ, table)
            refused += not a
        assert refused >= 20


# Dense state vectors: no use of the check's reasoning.

class Dense:
    def __init__(self, nn, rng):
        self.nn, self.rng, self.outcomes, self.probs = nn, rng, [], []

    def run(self, psi, ops):
        for op in ops:
            psi = getattr(self, op[0].lower())(psi, *op[1:])
        return psi

    @staticmethod
    def _sl(nn, q, v):
        s = [slice(None)] * nn
        s[q] = v
        return tuple(s)

    def x(self, psi, q):
        return np.flip(psi, axis=q).copy()

    def cnot(self, psi, c, t):
        psi = psi.copy()
        s = self._sl(self.nn, c, 1)
        psi[s] = np.flip(psi[s], axis=t - (t > c)).copy()
        return psi

    def _ctrl2(self, psi, a, b, fn):
        psi = psi.copy()
        s = [slice(None)] * self.nn
        s[a], s[b] = 1, 1
        sub = psi[tuple(s)]
        psi[tuple(s)] = fn(sub, sorted([a, b]))
        return psi

    def and_(self, psi, a, b, t):
        return self._ctrl2(psi, a, b, lambda sub, ab: np.flip(sub, axis=t - sum(q < t for q in ab)).copy())

    def cz(self, psi, a, b):
        return self._ctrl2(psi, a, b, lambda sub, ab: -sub)

    def z(self, psi, a):
        psi = psi.copy()
        psi[self._sl(self.nn, a, 1)] *= -1
        return psi

    def _mx(self, psi, q):
        m = self.rng.randrange(2)
        v = (psi[self._sl(self.nn, q, 0)] + (-1) ** m * psi[self._sl(self.nn, q, 1)]) / math.sqrt(2)
        p = float(np.vdot(v, v).real)
        self.probs.append(p)
        new = np.zeros_like(psi)
        new[self._sl(self.nn, q, 0)] = v / math.sqrt(p) if p > 1e-15 else v
        return new, m

    def mx(self, psi, q):
        psi, m = self._mx(psi, q)
        self.outcomes.append(m)
        return psi

    def and_unc(self, psi, a, b, t):
        psi, m = self._mx(psi, t)
        return self.cz(psi, a, b) if m else psi

    def _parity(self, mask):
        return sum(m for i, m in enumerate(self.outcomes) if mask >> i & 1) & 1

    def z_if(self, psi, a, mask):
        return self.z(psi, a) if self._parity(mask) else psi

    def cz_if(self, psi, a, b, mask):
        return self.cz(psi, a, b) if self._parity(mask) else psi


setattr(Dense, "and", Dense.and_)  # op names lower-cased: "and" is a keyword


def dense_agrees(n, inp, out, dirty, ops, table, seed, branches=6):
    """Every sampled branch maps a random state of address, dirty register and an outside qubit E entangled with
    it to |x>|z>|e>|table[x]>|0>, up to one global phase, with every measurement at probability 1/2."""
    k, d = len(inp), len(dirty)
    nn = n + 1
    rng = random.Random(seed)
    c = np.array([complex(rng.gauss(0, 1), rng.gauss(0, 1)) for _ in range(1 << (k + d + 1))])
    c /= np.linalg.norm(c)
    psi, ideal = np.zeros([2] * nn, complex), np.zeros([2] * nn, complex)
    full = table + [None] * ((1 << k) - len(table))
    ok = True
    for idx, amp in enumerate(c):
        x, z, e = idx & ((1 << k) - 1), (idx >> k) & ((1 << d) - 1), idx >> (k + d)
        if full[x] is None:
            continue  # the outputs off the domain are free; keep the state on the domain
        bits = [0] * nn
        for i, q in enumerate(inp):
            bits[q] = (x >> i) & 1
        for i, q in enumerate(dirty):
            bits[q] = (z >> i) & 1
        bits[n] = e
        psi[tuple(bits)] = amp
        for j, q in enumerate(out):
            bits[q] = (full[x] >> j) & 1
        ideal[tuple(bits)] = amp
    norm = np.linalg.norm(psi)
    psi, ideal = psi / norm, ideal / norm
    for _ in range(branches):
        sim = Dense(nn, rng)
        got = sim.run(psi, ops)
        overlap = abs(np.vdot(ideal, got)) / (np.linalg.norm(ideal) * np.linalg.norm(got))
        if abs(overlap - 1) > 1e-9 or any(abs(p - 0.5) > 1e-9 for p in sim.probs):
            ok = False
    return ok


def _tiny():
    """13 words of 2 bits over 4 address bits: a domain short of 2^4."""
    rng = random.Random(7)
    return [rng.randrange(4) for _ in range(13)]


@pytest.mark.parametrize("name, build, args", [b for b in BUILDERS if b[0] != "select_copy_s3"])
def test_the_dirty_constructions_are_the_ideal_state_on_every_branch(name, build, args):
    k, w = 4, 1
    table = [v & 1 for v in _tiny()]
    n, inp, out, dirty, ops = build(table, k, w, *args)
    assert spike_verdict(n, inp, out, dirty, ops, table)
    assert dense_agrees(n, inp, out, dirty, ops, table, seed=name)


def test_the_measured_erasure_lookup_is_the_ideal_state_on_every_branch():
    table = _tiny()
    n, inp, out, dirty, ops = dl.clean(table, 4, 2, 1, 2)
    assert spike_verdict(n, inp, out, dirty, ops, table)
    assert dense_agrees(n, inp, out, dirty, ops, table, seed=1)


def _dirty_phase_cases():
    """Small circuits on a lookup with a dirty register, each with a measurement or a phase the merged check cannot
    express. (name, extra ops, expected verdict of the spike check)."""
    table = [v & 1 for v in _tiny()]
    n, inp, out, dirty, ops = dl.select_copy(table, 4, 1, 2)
    t = n  # one more clean qubit
    z0, z1, a0 = dirty[0], dirty[1], inp[0]
    cases = [
        # Copy z0 to t, measure t, and undo the phase (-1)^(m z0) with a Z on z0 itself: valid.
        ("measured copy of a dirty bit, fixed", [("CNOT", z0, t), ("MX", t), ("Z_IF", z0, 1)], True),
        ("measured copy of a dirty bit, not fixed", [("CNOT", z0, t), ("MX", t)], False),
        ("fixed on the wrong dirty bit", [("CNOT", z0, t), ("MX", t), ("Z_IF", z1, 1)], False),
        ("a Z on a dirty bit", [("Z", z0)], False),
        ("a CZ of address and dirty bits", [("CZ", a0, z0)], False),
        ("the same Z twice", [("Z", z0), ("Z", z0)], True),
        # t = z0 AND a0, measured; fixed by CZ_IF(z0, a0): valid.
        ("measured AND of dirty and address, fixed", [("AND", z0, a0, t), ("MX", t), ("CZ_IF", z0, a0, 1)], True),
        ("measured AND of dirty and address, fixed by Z", [("AND", z0, a0, t), ("MX", t), ("Z_IF", z0, 1)], False),
        ("a global phase", [("X", t), ("Z", t), ("Z_IF", t, 0), ("X", t)], True),
        ("a measured dirty qubit", [("MX", z0)], False),
    ]
    return table, n + 1, inp, out, dirty, ops, cases


@pytest.mark.parametrize("case", range(10))
def test_phases_on_the_dirty_register_match_the_dense_state(case):
    table, n, inp, out, dirty, ops, cases = _dirty_phase_cases()
    name, extra, want = cases[case]
    verdict = dc.check(n, ops + extra, inp, dirty, out, table)
    assert (verdict is None) == want, (name, verdict)
    if extra[-1][0] == "MX" and extra[-1][1] in dirty:
        return  # refused on its face: the borrowed qubit is not given back
    assert dense_agrees(n, inp, out, dirty, ops + extra, table, seed=case) == want, name


def test_costs_follow_the_published_formulas():
    rng = random.Random(3)
    for k, w, size, s in ((8, 4, 256, 2), (8, 4, 200, 3), (9, 6, 400, 3)):
        table = [rng.randrange(1 << w) for _ in range(size)]
        n, inp, out, dirty, ops = dl.select_copy(table, k, w, s)
        assert dc.check(n, ops, inp, dirty, out, table) is None
        assert len(dirty) == w * ((1 << s) - 1)
        assert abs(dc.figures(n, ops, k, w, len(dirty))[0] - dl.formula_select_copy(size, w, 1 << s)) <= 4
        n, inp, out, dirty, ops = dl.select_swap_dirty(table, k, w, s)
        assert dc.check(n, ops, inp, dirty, out, table) is None
        assert abs(dc.figures(n, ops, k, w, len(dirty))[0] - dl.formula_select_swap(size, w, 1 << s)) <= 4
