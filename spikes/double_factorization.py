"""Block encodings with basis rotations inside SELECT, built down to Clifford + AND + measurement.

Every circuit has the published parts: PREPARE by coherent alias sampling from a
lookup, a SELECT that loads its data by lookup, and lookups erased by measurement
(Babbush et al., arXiv:1805.03662; Berry et al., arXiv:1902.02134). Three SELECTs:

- `encode(groups, ...)` with rotations: the double-factorized Hamiltonian. The
  Givens angles of a basis are loaded by a lookup (von Burg et al., arXiv:2007.14460;
  Lee et al., arXiv:2011.03494) and added into a phase gradient register (Gidney,
  arXiv:1709.06648). The squares are expanded into pairs of number operators, without
  the reflection that halves alpha for them in arXiv:2007.14460.
- the same with `words=delta`: each angle is a hard-coded, controlled gridsynth word.
- `pauli_groups(terms)`: no rotations, one Pauli string per index.

They are baselines to measure a verifier on, not tuned circuits. Run the file to print
the figures of the fieldnote; `--only` runs one part (tightness, h4 or scaling).
"""

import argparse
import json
import math
import pathlib
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "verify"), str(ROOT / "baselines"), str(pathlib.Path(__file__).resolve().parent)]
import erasure  # noqa: E402
import oracles  # noqa: E402
import select_rotations as sr  # noqa: E402

INVERSE = {"S": "Sdg", "Sdg": "S", "T": "Tdg", "Tdg": "T", "AND": "AND_UNC", "AND_UNC": "AND",
           "BEGIN": "END", "END": "BEGIN"}


# --- Hamiltonians ---

def h4():
    """The committed H4 Hamiltonian without its identity term, as Pauli strings."""
    d = json.loads((ROOT / "suite/hamiltonians/h4_chain_sto3g_jw.json").read_text())
    return [(p, c) for p, c in d["terms"] if set(p) != {"I"}], 4


def integrals(terms, orbitals):
    """(h, g) with g[p, q, r, s] = (pq|rs), read off the one- and two-electron matrix elements."""
    H = sr.dense(sr.string_terms(terms), 2 * orbitals).real
    e0, up, n = H[0, 0], [1 << 2 * p for p in range(orbitals)], orbitals
    h = np.array([[H[a, b] for b in up] for a in up]) - e0 * np.eye(n)
    pair = [[(up[p] | up[r] << 1, -1 if r < p else 1) for r in range(n)] for p in range(n)]
    g = np.zeros((n,) * 4)
    for p, q, r, s in np.ndindex(g.shape):
        (a, sa), (b, sb) = pair[p][r], pair[q][s]
        g[p, q, r, s] = sa * sb * H[a, b] - (e0 * (p == q) * (r == s) + h[p, q] * (r == s) + h[r, s] * (p == q))
    return h, g


def hydrogen_chain(n, spacing=1.0):
    """(h, g) of n hydrogens in STO-3G, Loewdin orbitals, from the closed formulas for s Gaussians. No constant."""
    from scipy.special import erf
    ex, co = np.array([3.42525091, 0.62391373, 0.16885540]), np.array([0.15432897, 0.53532814, 0.44463454])
    z = np.repeat(np.arange(n) * spacing / 0.52917721092, 3)
    a = np.tile(ex, n)
    d = np.tile(co, n) * (2 * a / math.pi) ** 0.75
    owner = np.repeat(np.eye(n), 3, axis=0)
    p = a[:, None] + a
    mu, R2 = a[:, None] * a / p, (z[:, None] - z) ** 2
    P, K = (a[:, None] * z[:, None] + a * z) / p, np.exp(-mu * R2)

    def boys(t):
        t = np.maximum(t, 1e-14)
        return 0.5 * np.sqrt(math.pi / t) * erf(np.sqrt(t))
    S = (math.pi / p) ** 1.5 * K
    kinetic = mu * (3 - 2 * mu * R2) * S
    nuclear = sum(-2 * math.pi / p * K * boys(p * (P - c) ** 2) for c in z[::3])
    C = d[:, None] * owner
    s, t = C.T @ S @ C, C.T @ (kinetic + nuclear) @ C
    pf, Pf, w = p.ravel(), P.ravel(), (K * d[:, None] * d).ravel()
    pq = pf[:, None] + pf
    V = 2 * math.pi ** 2.5 / (pf[:, None] * pf * np.sqrt(pq)) * boys(pf[:, None] * pf / pq * (Pf[:, None] - Pf) ** 2)
    M = (np.einsum("ip,jq->ijpq", owner, owner).reshape(9 * n * n, n * n) * w[:, None])
    ev, evec = np.linalg.eigh(s)
    X = evec / np.sqrt(ev) @ evec.T
    g = (M.T @ V @ M).reshape((n,) * 4)
    return X @ t @ X, np.einsum("abcd,ap,bq,cr,ds->pqrs", g, X, X, X, X, optimize=True)


def pauli_strings(h, g):
    """The Jordan-Wigner strings of (h, g), interleaved spins, from products of ladder operators. No identity."""
    n = len(h)

    def ladder(q, sign):  # a = (g_2q + i g_2q+1) / 2, and its adjoint
        return {1 << 2 * q: 0.5, 1 << 2 * q + 1: 0.5j * sign}
    E = {}
    for p, q in np.ndindex(n, n):
        E[p, q] = {}
        for spin in (0, 1):
            for m, c in sr.multiply(ladder(2 * p + spin, -1), ladder(2 * q + spin, 1)).items():
                E[p, q][m] = E[p, q].get(m, 0) + c
    total = {}
    h1 = h - 0.5 * np.einsum("prrq->pq", g)
    for p, q in np.ndindex(n, n):
        inner = {}
        for r, s in np.ndindex(n, n):
            for m, c in E[r, s].items():
                inner[m] = inner.get(m, 0) + 0.5 * g[p, q, r, s] * c
        inner[0] = inner.get(0, 0) + h1[p, q]
        for m, c in sr.multiply(E[p, q], inner).items():
            total[m] = total.get(m, 0) + c
    out = []
    for (x, z), c in sr.pauli_terms(total).items():
        if (x or z) and abs(c) > 1e-10:
            out.append(("".join("IXZY"[(x >> i & 1) + 2 * (z >> i & 1)] for i in range(2 * n)), c.real))
    return sorted(out)


def factorize(h, g, cut=1e-10):
    """Groups (U, [(coefficient, x mask, z mask)]): in the basis U, the group is a sum of Z_i and Z_i Z_j.

    H = sum_t w_t / 2 (sum_k f_k n_k)^2 + one-body, with n = (2 - Z_up - Z_down) / 2 in the
    orbitals of factor t. Products with the same Z twice are constants and are dropped, and
    the parts linear in Z join the one-body group. Factors and pairs below `cut` are dropped.
    """
    n = len(h)
    w, vec = np.linalg.eigh(g.reshape(n * n, n * n))
    one = h - 0.5 * np.einsum("prrq->pq", g)
    groups = []
    for wt, v in zip(w, vec.T):
        L = v.reshape(n, n)
        f, U = np.linalg.eigh((L + L.T) / 2)
        one = one + wt * f.sum() * (L + L.T) / 2
        f = np.repeat(f, 2)
        items = [(wt * f[i] * f[j] / 4, 0, 1 << i | 1 << j) for i in range(2 * n) for j in range(i)]
        items = [it for it in items if abs(it[0]) > cut]
        if items:
            groups.append((U, items))
    e, U = np.linalg.eigh(one)
    return [(U, [(-e[k] / 2, 0, 1 << 2 * k + s) for k in range(n) for s in (0, 1)]), *groups[::-1]]


def pauli_groups(terms):
    """One group without a rotation. Needs an even number of Ys per string, as for a real Hamiltonian."""
    items = []
    for (x, z), c in sr.string_terms(terms).items():
        ys = (x & z).bit_count()
        assert ys % 2 == 0
        items.append((c * (-1) ** (ys // 2), x, z))
    return [(None, items)]


def givens(U):
    """Plane rotations (p, t) on orbitals p, p + 1 that turn g_k into sum_p U[p, k] g_p, up to a sign per k."""
    U, out = np.array(U, dtype=float), []
    for c in range(len(U) - 1):
        for r in range(len(U) - 1, c, -1):
            t = math.atan2(U[r, c], U[r - 1, c])
            U[[r - 1, r]] = np.array([[math.cos(t), math.sin(t)], [-math.sin(t), math.cos(t)]]) @ U[[r - 1, r]]
            out.append((r - 1, t))
    return out


# --- circuits ---

class Builder:
    def __init__(self):
        self.n, self.free, self.ops, self.mx, self.part, self.tally = 0, [], [], 0, None, {}

    def take(self, m):
        got = [self.free.pop() for _ in range(min(m, len(self.free)))]
        fresh = m - len(got)
        self.n += fresh
        return got + list(range(self.n - fresh, self.n))

    def give(self, qubits):
        self.free += qubits

    def add(self, ops):
        ops = list(ops)
        self.ops += ops
        self.tally[self.part] = self.tally.get(self.part, 0) + sr.t_count(ops)

    def placed(self, ops, qubits):
        """Ops on 0, 1, ... moved to `qubits`, with outcomes numbered from here."""
        out = []
        for op in ops:
            if op[0] in ("Z_IF", "CZ_IF"):
                out.append((op[0], *(qubits[q] for q in op[1:-1]), op[-1] << self.mx))
            else:
                out.append((op[0], *(qubits[q] for q in op[1:])))
        self.add(out)
        self.mx += sum(op[0] == "MX" for op in ops)

    def lookup(self, index, data, w):
        """|j>|0> -> |j>|data[j]>, with the block size that costs the fewest ANDs."""
        import lookup_pilot
        k = len(index)
        _, s, se = min((lookup_pilot.published_formula(len(data), w, s, se), s, se)
                       for s in range(k - 1) for se in range(1, k - 1))
        n, ops = erasure.lookup(data, k, w, s, se) if s else oracles.qrom_unary(data, k, w)
        out, rest = self.take(w), self.take(n - k - w)
        self.placed(ops, [*index, *out, *rest])
        self.give(rest)
        return out

    def erase(self, index, out, data):
        k, w = len(index), len(out)
        s = min(range(1, k - 1), key=lambda s: math.ceil(len(data) / (1 << s)) + (1 << s))
        n, ops = erasure.lookup_erasure(data, k, w, s)
        rest = self.take(n - k - w)
        self.placed(ops, [*index, *out, *rest])
        self.give(rest + out)


def reverse(ops):
    return [(INVERSE.get(op[0], op[0]), *op[1:]) for op in reversed(ops)]


def alias_table(p, k, mu):
    """Integers (alt, keep) per bin of 2^mu, so that index i is drawn with probability c_i / 2^(k + mu)."""
    size, total = 1 << k, 1 << (k + mu)
    want = np.zeros(size)
    want[:len(p)] = np.asarray(p) / np.sum(p) * total
    c = np.floor(want).astype(int)
    c[np.argsort(c - want)[:total - c.sum()]] += 1
    alt, keep, left = list(range(size)), [0] * size, c.tolist()
    small, large = [i for i in range(size) if left[i] < 1 << mu], [i for i in range(size) if left[i] > 1 << mu]
    while small:
        i, j = small.pop(), large[-1]
        keep[i], alt[i] = left[i], j
        left[j] -= (1 << mu) - left[i]
        if left[j] <= 1 << mu:
            large.pop()
            if left[j] < 1 << mu:
                small.append(j)
    return alt, keep, c


def adder(a, x, carry):
    """x += a mod 2^b, lists with the top bit first, b - 1 ANDs (Gidney, arXiv:1709.06648)."""
    a, x, b = a[::-1], x[::-1], len(x)
    up = [("AND", a[0], x[0], carry[0])]
    for i in range(1, b - 1):
        up += [("CNOT", carry[i - 1], a[i]), ("CNOT", carry[i - 1], x[i]), ("AND", a[i], x[i], carry[i]),
               ("CNOT", carry[i - 1], carry[i])]
    down = [("CNOT", carry[b - 2], x[b - 1])]
    for i in range(b - 2, 0, -1):
        down += [("CNOT", carry[i - 1], carry[i]), ("AND_UNC", a[i], x[i], carry[i]), ("CNOT", carry[i - 1], a[i])]
    down += [("AND_UNC", a[0], x[0], carry[0])]
    return up + down + [("CNOT", p, q) for p, q in zip(a, x)]


def axis(a, b, system):
    """Clifford gates that turn Z on a qubit into i g_a g_b. Returns (gates, qubit, sign)."""
    n = len(system)
    x, z, k = sr.pmul(sr.majorana(a), sr.majorana(b))
    sign = 1 if (k + 1 - (x & z).bit_count()) % 4 == 0 else -1
    on = [q for q in range(n) if (x | z) >> q & 1]
    gates = []
    for q in on:
        if x >> q & 1:
            gates += [("Sdg", system[q])] * (z >> q & 1) + [("H", system[q])]
    return gates + [("CNOT", system[q], system[on[-1]]) for q in on[:-1]], system[on[-1]], sign


def undo(gates):
    return [(INVERSE.get(g[0], g[0]), *g[1:]) for g in reversed(gates)]


def plane_rotations(plan, spins=2):
    """(j, a, b) for each plane rotation j of `plan`, on every spin and both kinds of Majorana operator."""
    return [(j, 2 * (spins * p + s) + kind, 2 * (spins * (p + 1) + s) + kind)
            for j, (p, _) in enumerate(plan) for s in range(spins) for kind in (0, 1)]


def rotations_by_adder(plan, angle, pg, carry, system, forward, spins=2):
    """exp(t g_a g_b / 2) for every plane rotation, with t = -4 pi v / 2^b and v read from angle[j]."""
    ops = []
    for j, a, b in plane_rotations(plan, spins)[::1 if forward else -1]:
        gates, q, sign = axis(a, b, system)
        flip = [("X", q)] if (sign > 0) != forward else []
        turn = [("CNOT", q, p) for p in pg]
        ops += [*gates, *flip, ("BEGIN",), *turn, *adder(angle[j], pg, carry), *turn, ("END",), *flip, *undo(gates)]
    return ops


def quantise(t, b):
    return round(-t * (1 << b) / (4 * math.pi)) % (1 << b)


_SYNTH = {}


def word(theta, delta):
    import baselines
    key = (round(theta, 13), delta)
    if key not in _SYNTH:
        _SYNTH.setdefault("synth", baselines.GridSynth())
        _SYNTH[key] = list(_SYNTH["synth"].synthesize_rz(theta, delta))
    return _SYNTH[key]


def rotations_by_words(plan, c, system, delta, forward, spins=2, ideal=None):
    """The same rotations, each a word for half the angle, a CNOT from c, the inverse word and the CNOT again.

    The way back is the exact inverse, so the angle errors of the words cancel in pairs.
    `ideal` collects (gates, control, angle) for the bound that takes declared angles.
    """
    ops, blocks = [], []
    for j, a, b in plane_rotations(plan, spins):
        gates, q, sign = axis(a, b, system)
        theta = plan[j][1] * sign
        half = [(g, q) for g in word(theta / 2, delta)]
        block = [*half, ("CNOT", c, q), *undo(half), ("CNOT", c, q)]
        blocks.append((block if forward else undo(block), c, theta if forward else -theta))
        ops += [*gates, ("BEGIN",), *block, ("END",), *undo(gates)]
    if ideal is not None:
        ideal += blocks
    return ops if forward else undo(ops)


def gradient(pg, delta):
    """One-qubit words for the phase gradient state."""
    ops = []
    for i, q in enumerate(pg):
        ops.append(("H", q))
        ops += [("Z", q)] if i == 0 else [("Sdg", q)] if i == 1 else [("Tdg", q)] if i == 2 else [
            (g, q) for g in word(-2 * math.pi / (1 << (i + 1)), delta)]
    return ops


def encode(groups, n_sys, mu, b=0, *, words=None, pg_delta=1e-5, spins=2, ideal=None):
    """The whole circuit. Returns (circuit, alpha, T gates by part)."""
    B = Builder()
    rotated = groups[0][0] is not None
    kt = max(3, math.ceil(math.log2(len(groups)))) if rotated else 0
    kp = max(3 - kt, math.ceil(math.log2(max(len(items) for _, items in groups))))
    k = kt + kp
    items = [(0.0, 0, 0)] * (len(groups) << kp)
    for t, (_, group) in enumerate(groups):
        items[t << kp:(t << kp) + len(group)] = group
    while items[-1][0] == 0:
        items.pop()
    alpha = math.fsum(abs(c) for c, _, _ in items)
    alt, keep, _ = alias_table([abs(c) for c, _, _ in items], k, mu)

    index, coin, system = B.take(k), B.take(mu), B.take(n_sys)
    pg = B.take(b) if rotated and words is None else []
    B.part = "phase gradient"
    B.add(gradient(pg, pg_delta))
    B.part = "PREPARE"
    B.add(("H", q) for q in index + coin)
    table = [a << mu | v for a, v in zip(alt, keep)]
    loaded = B.lookup(index, table, k + mu)
    other, limit = loaded[:k], loaded[k:]
    carry, tmp = B.take(mu), B.take(k)
    # limit + (2^mu - 1 - coin) carries out exactly when coin < limit. The carries stay until the end.
    compare = [("X", q) for q in coin]
    lo_c, lo_l = coin[::-1], limit[::-1]
    compare.append(("AND", lo_c[0], lo_l[0], carry[0]))
    for i in range(1, mu):
        c = carry[i - 1]
        compare += [("CNOT", c, lo_c[i]), ("CNOT", c, lo_l[i]), ("AND", lo_c[i], lo_l[i], carry[i]),
                    ("CNOT", c, carry[i])]
    compare.append(("X", carry[-1]))
    for q, o, x in zip(index, other, tmp):
        compare += [("CNOT", q, o), ("AND", carry[-1], o, x), ("CNOT", x, q)]
    B.add(compare)

    B.part = "SELECT data"
    B.add([("SCOPE", tuple(index))])
    flips = any(x for _, x, _ in items)
    width = 1 + n_sys * (2 if flips else 1)
    masks = [(c < 0) << (width - 1) | (x << n_sys if flips else 0) | z for c, x, z in items]
    data = B.lookup(index, masks, width)
    if rotated:
        plans = [givens(U) for U, _ in groups]
        plan = plans[0]
        if words is None:
            angles = [sum(quantise(t, b) << (len(p) - 1 - j) * b for j, (_, t) in enumerate(p)) for p in plans]
            angle = B.lookup(index[:kt], angles, len(plan) * b)
            pieces = [angle[j * b:(j + 1) * b] for j in range(len(plan))]
            work = B.take(b - 1)
            turn = [rotations_by_adder(plan, pieces, pg, work, system, f, spins) for f in (True, False)]
        else:
            work = B.take(kt - 1)
            turn = [oracles.unary_iteration(index[:kt], work, len(groups), lambda c, t, f=f: rotations_by_words(
                plans[t], c, system, words, f, spins, ideal)) for f in (True, False)]
        B.part = "SELECT rotations"
        B.add(turn[0])
    B.part = "SELECT data"
    B.add([("Z", data[0])])
    B.add(("CZ", data[-1 - i], system[i]) for i in range(n_sys))
    if flips:
        B.add(("CNOT", data[-1 - n_sys - i], system[i]) for i in range(n_sys))
    if rotated:
        B.part = "SELECT rotations"
        B.add(turn[1])
        B.give(work)
        B.part = "SELECT data"
        if words is None:
            B.erase(index[:kt], angle, angles)
    B.erase(index, data, masks)
    B.add([("ENDSCOPE",)])

    B.part = "PREPARE"
    B.add(reverse(compare))
    B.give(carry + tmp)
    B.erase(index, loaded, table)
    B.add(("H", q) for q in index + coin)
    B.part = "phase gradient"
    B.add(undo(gradient(pg, pg_delta)))
    tally = {p: t for p, t in B.tally.items() if t}
    return {"n": B.n, "block": index + coin, "system": system, "pg": pg, "ops": B.ops}, alpha, tally


# --- the bound the issue proposes, for comparison ---

def declared_bound(ideal, alpha, bases):
    """alpha times the sum of block errors against declared angles, for the worst basis.

    A control that is 0 leaves the identity exactly, so a basis only collects its own blocks.
    """
    total = [0.0] * bases
    size = len(ideal) // (2 * bases)
    for i, (block, _, theta) in enumerate(ideal):
        V = np.eye(2)
        for name, *qs in block:
            V = sr.MAT["X" if name == "CNOT" else name] @ V
        total[i // size % bases] += np.linalg.norm(V - np.diag(np.exp([-0.5j * theta, 0.5j * theta])), 2)
    return alpha * max(total)


# --- a 12-qubit case that dense simulation can judge ---

def small(t, b=3, delta=None):
    """Two system qubits, two uniform block qubits. Block bit 0 picks the basis (angle t or 0), bit 1 picks Z_0 or Z_1.

    With delta the rotation is a word, otherwise an adder on b bits. Returns the circuit; alpha is 1.
    """
    block, system = [0, 1], [2, 3]
    plan, ops, work, pg, n = [(0, t)], [("H", 0), ("H", 1)], [], [], 4
    if delta is None:
        pg, angle, work = [4 + i for i in range(b)], [4 + b + i for i in range(b)], [4 + 2 * b + i for i in range(b - 1)]
        n = 3 + 3 * b
        load = [("CNOT", 0, q) for i, q in enumerate(angle) if quantise(t, b) >> (b - 1 - i) & 1]
        there, back = (load + rotations_by_adder(plan, [angle], pg, work, system, f, 1) + load for f in (True, False))
    else:
        there, back = (rotations_by_words(plan, 0, system, delta, f, 1) for f in (True, False))
    ops += [*gradient(pg, 1e-3), *there, ("X", 1), ("CZ", 1, 2), ("X", 1), ("CZ", 1, 3), *back,
            *undo(gradient(pg, 1e-3)), ("H", 0), ("H", 1)]
    return {"n": n, "block": block, "system": system, "pg": pg, "ops": ops}


# --- measurements ---

def timed(f, *a, **k):
    t0 = time.process_time()
    r = f(*a, **k)
    return r, time.process_time() - t0


def describe(label, circuit, alpha, tally, terms, eps):
    r, sec = timed(sr.certify, circuit, terms, alpha, eps)
    query = sum(t for p, t in tally.items() if p != "phase gradient")
    return r, (f"{label}: {r['qubits']} qubits, {r['labels']} labels, alpha {alpha:.3f}, T per use {query}, "
               f"alpha x T {alpha * query:.0f}\n    {tally}\n    bound {r['bound']:.2e} (operator "
               f"{r['operator_error']:.2e}, its Pauli norm {r['operator_pauli_norm']:.2e}, words {r['word_error']:.2e} on average over labels "
               f"and {r['word_error_worst_label']:.2e} at worst, "
               f"pg {r['pg_error']:.1e}, rounding {r['rounding']:.0e}), leakage {r['leakage']:.1e}: "
               f"{'pass' if r['passed'] else 'fail'} at {eps:g}; {r['blocks']} blocks, {len(circuit['ops'])} ops, "
               f"checked in {sec:.1f} s CPU")


def tuned(kind, eps=1e-3):
    """The cheapest H4 encoding of one kind over the coin bits, the angle bits or the word precision."""
    terms, n = h4()
    if kind == "Pauli SELECT":
        groups, grid = pauli_groups(terms), [(m, {}) for m in range(6, 13)]
    else:
        groups = factorize(*integrals(terms, n))
        if kind == "rotations by adders":
            grid = [(m, {"b": b, "pg_delta": 3e-5}) for m in (9, 10, 11) for b in range(12, 17)]
        else:
            grid = [(m, {"words": w}) for m in (9, 10) for w in (1e-5, 7e-6, 5e-6)]
    best = None
    for mu, kw in grid:
        ideal = [] if "words" in kw else None
        built = encode(groups, 8, mu, ideal=ideal, **kw)
        r, text = describe(f"H4, {kind}, mu={mu} {kw}", *built, terms, eps)
        cost = r["t_count"]
        if r["passed"] and (best is None or cost < best[0]):
            best = cost, text + (f"\n    declared angles, block errors summed: "
                                 f"{declared_bound(ideal, built[1], len(groups)):.2e} for the words alone" if ideal else "")
    return best[1] if best else f"H4, {kind}: nothing passes"


def chain(n, kind, mu, b):
    """A hydrogen chain of n atoms at one fixed precision."""
    h, g = hydrogen_chain(n)
    terms = pauli_strings(h, g)
    groups = pauli_groups(terms) if kind == "Pauli SELECT" else factorize(h, g)
    published = ""
    if kind != "Pauli SELECT":
        w, vec = np.linalg.eigh(g.reshape(n * n, n * n))
        # (von Burg et al., arXiv:2007.14460): |one-body| + 1/4 sum |L|^2, the reflection halving the squares.
        lam = sum(abs(c) for c, _, _ in groups[0][1]) + sum(
            wt * np.abs(np.linalg.eigvalsh(v.reshape(n, n))).sum() ** 2 for wt, v in zip(w, vec.T) if wt > 1e-10) / 4
        published = f"\n    alpha with the published reflection, from its formula: {lam:.3f}"
    return describe(f"H{n}, {kind}, {len(terms)} strings, {len(groups)} bases, mu={mu} b={b}",
                    *encode(groups, 2 * n, mu, b), terms, 1e-2)[1] + published


def small_ideal(t):
    """The operator `small` stands for, from matrix exponentials: the mean of Z_0, Z_1 and both rotated."""
    from scipy.linalg import expm
    R = np.eye(4)
    for _, a, b in plane_rotations([(0, t)], 1):
        x, z, k = sr.pmul(sr.majorana(a), sr.majorana(b))
        R = expm(t / 2 * sr.dense({(x, z): 1j ** (k - (x & z).bit_count())}, 2)) @ R
    Z = [sr.dense({(0, 1 << q): 1.0}, 2) for q in (0, 1)]
    return sum(M for z in Z for M in (z, R.conj().T @ z @ R)) / 4


def strings_of(M, n):
    """A matrix in the numbering of `select_rotations.dense`, as Pauli strings."""
    out = []
    for x, z in np.ndindex(1 << n, 1 << n):
        c = np.trace(sr.dense({(x, z): 1.0}, n) @ M) / (1 << n)
        if abs(c) > 1e-14:
            out.append(("".join("IXZY"[(x >> i & 1) + 2 * (z >> i & 1)] for i in range(n)), c))
    return out


def tightness():
    """Bound against dense simulation at 12 qubits for adders, and at 4 for words."""
    import extsim
    out = []
    for label, delta in (("adders, 3 bits", None), ("words 1e-1", 1e-1), ("words 1e-2", 1e-2), ("words 1e-3", 1e-3)):
        errors, bounds = [], []
        for t in np.random.default_rng(3).uniform(-3, 3, 12):
            c = small(t, 3, delta)
            columns = np.array([0, 2, 1, 3]) << (c["n"] - 4)  # system qubit i as bit i
            B = extsim.simulate(c["n"], [op for op in c["ops"] if op[0] not in sr.MARKS], inputs=columns)[columns]
            ideal = small_ideal(t if delta else -4 * math.pi * quantise(t, 3) / 8)
            errors.append(float(np.linalg.norm(B - ideal, 2)))
            bounds.append(sr.certify(c, strings_of(ideal, 2), 1.0)["bound"])
            assert errors[-1] <= bounds[-1]
        ratios = [b / e for b, e in zip(bounds, errors) if e > 1e-12]
        out.append(f"{label}, {c['n']} qubits: largest error {max(errors):.1e}, largest bound {max(bounds):.1e}"
                   + (f", bound / error {min(ratios):.1f} to {max(ratios):.1f}" if ratios else ""))
    return "\n".join(out)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    kinds = ("Pauli SELECT", "rotations by adders", "rotations by words")
    parts = {"tightness": [(tightness,)], "h4": [(tuned, k) for k in kinds],
             "scaling": [(chain, n, k, mu, b) for n, mu, b in ((4, 12, 14), (6, 11, 15), (8, 11, 16)) for k in kinds[:2]]}
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=parts)
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    with ProcessPoolExecutor(args.jobs) as pool:
        jobs = [pool.submit(*job) for name, js in parts.items() if args.only in (None, name) for job in js]
        for job in jobs:
            print(job.result(), flush=True)
