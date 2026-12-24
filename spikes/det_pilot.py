"""Pilot for a determinant-loading task: map |k>|0> to a pinned list of Slater determinants, in any order.

The task under test. Given s = 2^r distinct n-bit strings C_0 .. C_(s-1), a circuit on n system qubits (the input
k on qubits 0..r-1, the others 0) and clean ancillas maps every |k>|0> to |C_f(k)>|0> for some bijection f, with no
error. The gates are those of `spikes/arith_pilot.py`:

  ("X", q)               NOT
  ("CNOT", c, t)         t ^= c
  ("AND", a, b, t)       t = a AND b, and t must be 0 on every input (Gidney's 4-T AND, arXiv:1709.06648)
  ("AND_UNC", a, b, t)   t must equal a AND b on every input; t becomes 0 (measure t in the X basis, CZ(a, b) on 1)

Ranked figures: ANDs, AND depth (the rule of `spikes/lookup_pilot.py`) and ancillas (every qubit past the n).

Why a bit check over the s inputs is enough. On a basis input with clean ancillas, X, CNOT and an AND on a clean
target permute basis states, and AND_UNC on a target equal to a AND b removes it with no phase (the argument of
`spikes/arith_pilot.py`). So if the check passes, each |k>|0> goes to one basis state |C_f(k)>|0> with amplitude
+1, the s images are distinct, and by linearity any superposition sum_k a_k |k> becomes sum_k a_k |C_f(k)>: the
circuit is the isometry that sparse state preparation needs after a dense state on r qubits (Fomichev et al.,
arXiv:2310.18410; Rupprecht and Woelk, arXiv:2601.09388). Nothing is said about inputs with other qubits set.

Run `python spikes/det_pilot.py` for the figures of `fieldnotes/2026-12-24-v03-determinant-loading-pilot.md`;
`--help` lists the parts. The lists are pinned in `spikes/det_lists.json`, written by `lists`, which needs PySCF
in an environment of its own (see `make_list`).
"""

import argparse
import functools
import itertools
import json
import math
import multiprocessing
import pathlib
import random
import sys
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import arith_pilot as ap  # noqa: E402
import lookup_pilot  # noqa: E402

LISTS = HERE / "det_lists.json"


# ----------------------------------------------------------------------------------------------------------------
# The check, and a second one that shares no code with it


def check(n, r, ops, strings):
    """None if `ops` maps every |k>|0> (k < 2^r on qubits 0..r-1) to a different string of `strings` on qubits
    0..n-1 with every other qubit back at 0, else the reason."""
    s = 1 << r
    if len(strings) != s or len(set(strings)) != s:
        return "the list must hold 2^r distinct strings"
    width = 1 + max([n - 1] + [q for op in ops for q in op[1:] if isinstance(q, int)])
    b = ap.run_bits(width, ops, r)
    if isinstance(b, str):
        return b
    if any(b[n:]):
        return "ancilla not returned to 0"
    got = np.zeros(s, dtype=object)
    for q in range(n):
        if b[q]:
            got += ap.unpack(b[q], s).astype(object) << q
    if len(set(got.tolist())) != s:
        return "two inputs reach the same string"
    if set(got.tolist()) != set(strings):
        return "a string outside the list"
    return None


def check_independent(n, r, ops, strings):
    """The same check written again with one boolean row per input. It imports nothing from the first."""
    s = 1 << r
    width = 1 + max([n - 1] + [q for op in ops for q in op[1:]])
    state = np.zeros((s, width), dtype=bool)
    state[:, :r] = (np.arange(s)[:, None] >> np.arange(r)[None, :]) & 1
    for i, op in enumerate(ops):
        g, q = op[0], list(op[1:])
        if len(set(q)) != len(q) or {"X": 1, "CNOT": 2, "AND": 3, "AND_UNC": 3}.get(g) != len(q):
            return f"op {i}: malformed"
        if g == "X":
            state[:, q[0]] = ~state[:, q[0]]
        elif g == "CNOT":
            state[:, q[1]] ^= state[:, q[0]]
        elif g == "AND":
            if state[:, q[2]].any():
                return f"op {i}: dirty AND target"
            state[:, q[2]] = state[:, q[0]] & state[:, q[1]]
        else:
            if (state[:, q[2]] != (state[:, q[0]] & state[:, q[1]])).any():
                return f"op {i}: AND_UNC target differs"
            state[:, q[2]] = False
    if state[:, n:].any():
        return "dirty ancilla"
    weights = np.array([1 << q for q in range(n)], dtype=object)
    out = [int(v) for v in (state[:, :n].astype(object) * weights).sum(axis=1)]
    return None if sorted(out) == sorted(strings) and len(set(out)) == s else "wrong strings"


def figures(n, ops):
    """(ANDs, AND depth, ancillas)."""
    width = 1 + max([n - 1] + [q for op in ops for q in op[1:]])
    return sum(op[0] == "AND" for op in ops), lookup_pilot.and_depth(ops, width), width - n


# ----------------------------------------------------------------------------------------------------------------
# Building blocks. A register is a list of qubits, least significant bit first.


class Circuit(ap.Circuit):
    """n system qubits, then ancillas from a free list (`alloc`, `release`)."""

    def __init__(self, n):
        super().__init__(n, 0)

    def cx(self, a, b):
        self.ops.append(("CNOT", a, b))


def parity(v):
    return v.bit_count() & 1


def _fan(c, bit, m):
    """m wires holding `bit`: the bit itself and m - 1 copies by CNOT. `_unfan` clears and frees the copies."""
    copies = c.alloc(max(0, m - 1))
    c.ops += [("CNOT", bit, q) for q in copies]
    return [bit] + copies


def _unfan(c, wires):
    c.ops += [("CNOT", wires[0], q) for q in wires[1:]]
    c.release(wires[1:])


def _prefix_value(prefix, m):
    """The smallest m-bit value whose top bits are `prefix`."""
    v = 0
    for b in prefix:
        v = 2 * v + b
    return v << (m - len(prefix))


def _needed(nonzero, prefix, m):
    lo = _prefix_value(prefix, m)
    return any(nonzero[lo:lo + (1 << (m - len(prefix)))])


def onehot(c, bits, nonzero, fan=1):
    """Kept one-hot: wires[v] = [bits == v] (bits lsb first) for each v with nonzero[v], None for the others.

    The binary-to-unary map of Berry et al. (arXiv:1902.02134, figures 8 to 10, and `erasure.unary`): one AND
    for each node below the two roots whose subtree holds a wanted value, and none undone, so that the inverse
    costs no AND. `fan` copies of each bit let that many ANDs of a level run at once.
    """
    m = len(bits)
    nonzero = list(nonzero) + [False] * ((1 << m) - len(nonzero))
    if m == 0:
        q = c.alloc(1)[0]
        c.g("X", q)
        return [q]
    top = bits[-1]
    level = []
    for bit in (0, 1):
        if _needed(nonzero, (bit,), m):
            q = c.alloc(1)[0]
            c.ops += [("CNOT", top, q)] + [("X", q)] * (1 - bit)
            level.append(((bit,), q))
    for depth in range(1, m):
        b = bits[m - 1 - depth]
        live = level
        copies = _fan(c, b, max(1, min(fan, len(live))))
        nxt = []
        for i, (p, w) in enumerate(live):
            bb = copies[i * len(copies) // len(live)]
            zero, one = _needed(nonzero, p + (0,), m), _needed(nonzero, p + (1,), m)
            t = c.alloc(1)[0]
            if zero:
                c.ops += [("X", bb), ("AND", w, bb, t), ("X", bb)]  # t = w AND NOT b
                nxt.append((p + (0,), t))
                if one:
                    c.g("CNOT", t, w)  # w = w AND b
                    nxt.append((p + (1,), w))
            else:
                c.g("AND", w, bb, t)
                nxt.append((p + (1,), t))
        _unfan(c, copies)
        level = nxt
    out = [None] * (1 << m)
    for p, w in level:
        out[_prefix_value(p, m)] = w
    return out


def onehot_monomial(c, bits, nonzero):
    """The same kept one-hot from the products of the address bits: e_v is the XOR of the monomials over every
    superset of v's ones, so a full one-hot over m bits costs 2^m - m - 1 ANDs, one per monomial of degree two or
    more, and CNOTs, against 2^m - 2 for the tree. Each monomial is the product of the two halves of its bits."""
    m = len(bits)
    nonzero = list(nonzero) + [False] * ((1 << m) - len(nonzero))
    need = set()
    for v in range(1 << m):
        if nonzero[v]:
            free = [i for i in range(m) if not v >> i & 1]
            for k in range(1 << len(free)):
                need.add(v | sum(1 << free[j] for j in range(len(free)) if k >> j & 1))

    def halves(T):
        idx = [i for i in range(m) if T >> i & 1]
        lo = sum(1 << i for i in idx[:len(idx) // 2])
        return lo, T ^ lo
    closure, stack = set(), list(need)
    while stack:
        T = stack.pop()
        if T in closure:
            continue
        closure.add(T)
        if T.bit_count() >= 2:
            stack += list(halves(T))
    w = {}
    for T in sorted(closure, key=lambda T: (T.bit_count(), T)):
        q = c.alloc(1)[0]
        if T == 0:
            c.g("X", q)
        elif T.bit_count() == 1:
            c.g("CNOT", bits[T.bit_length() - 1], q)
        else:
            lo, hi = halves(T)
            c.g("AND", w[lo], w[hi], q)
        w[T] = q
    for i in range(m):
        for T in sorted(w):
            if not T >> i & 1 and T | 1 << i in w:
                c.g("CNOT", w[T | 1 << i], w[T])
    return [w[v] if nonzero[v] else None for v in range(1 << m)]


def unary_xor(c, addr, words, target, ctl=None):
    """target ^= words[addr] by clean unary iteration (Babbush et al., arXiv:1805.03662): one AND for each internal
    node of the tree, undone at once by AND_UNC, so nothing is left to undo. An aligned block of equal words is
    one leaf and an all-zero block is skipped. With `ctl`, only where ctl is 1."""
    m = len(addr)
    words = list(words) + [0] * ((1 << m) - len(words))
    index = addr[::-1]  # most significant first

    def block(prefix):
        lo = _prefix_value(prefix, m)
        return words[lo:lo + (1 << (m - len(prefix)))]

    def write(q, v):
        c.ops += [("CNOT", q, target[i]) for i in range(len(target)) if v >> i & 1]

    def node(q, prefix):  # q is 1 exactly where the address starts with prefix
        bl = block(prefix)
        if not any(bl):
            return
        if len(set(bl)) == 1:
            write(q, bl[0])
            return
        b = index[len(prefix)]
        zero, one = any(block(prefix + (0,))), any(block(prefix + (1,)))
        t = c.alloc(1)[0]
        if zero:
            c.ops += [("X", b), ("AND", q, b, t), ("X", b)]
            node(t, prefix + (0,))
            if one:
                c.g("CNOT", q, t)
                node(t, prefix + (1,))
                c.g("AND_UNC", q, b, t)
            else:
                c.ops += [("X", b), ("AND_UNC", q, b, t), ("X", b)]
        else:
            c.g("AND", q, b, t)
            node(t, prefix + (1,))
            c.g("AND_UNC", q, b, t)
        c.release([t])

    if ctl is not None:
        node(ctl, ())
        return
    if not any(words):
        return
    if len(set(words)) == 1:
        c.ops += [("X", target[i]) for i in range(len(target)) if words[0] >> i & 1]
        return
    if m == 0:
        return
    c.g("X", index[0])
    node(index[0], (0,))
    c.g("X", index[0])
    node(index[0], (1,))


def lookup_xor(c, addr, words, target, t=None, onehot_kept=True, mux_kept=True, fan=1, extra=0, inside=None,
               mono=False):
    """target ^= words[addr]; every other qubit it uses ends clean.

    t = None: clean unary iteration (`unary_xor`), the fewest ancillas.
    t >= 0: SelectSwap (Low, Kliuchnikov and Schaeffer, arXiv:1812.00954). The high bits of addr pick a block of
    2^t words, written into 2^t rows; a multiplexer on the low t bits brings the wanted row to the front; it is
    copied to the target and everything else is undone. `onehot_kept` keeps the block one-hot (one AND per node,
    none to undo) rather than rerunning a clean unary iteration to clear the rows; `mux_kept` keeps one qubit
    per controlled swap rather than undoing it at once, which halves the multiplexer's ANDs. `fan` copies of each
    selector bit (and of each one-hot bit) let the ANDs of one level run at once.

    extra > 0: each word has `extra` more bits on top, which are not copied: inside(c, wires) runs while wires
    hold them, before everything is undone. mono: the kept one-hot from monomials (`onehot_monomial`).
    """
    if t is None:
        if not extra:
            unary_xor(c, addr, words, target)
            return
        J = c.alloc(extra)
        unary_xor(c, addr, words, list(target) + J)
        inside(c, J)
        unary_xor(c, addr, [x >> len(target) for x in words], J)
        c.release(J)
        return
    w = len(target) + extra
    t = min(t, len(addr))
    free0, n0, start = list(c.free), c.n, len(c.ops)
    hi, lo = addr[t:], addr[:t]
    B = 1 << t
    n_blocks = -(-len(words) // B)
    blocks = [[words[v * B + j] if v * B + j < len(words) else 0 for j in range(B)] for v in range(n_blocks)]
    rows = [c.alloc(w) for _ in range(B)]
    if onehot_kept:
        hot = (onehot_monomial(c, hi, [any(bl) for bl in blocks]) if mono else
               onehot(c, hi, [any(bl) for bl in blocks], fan))
        for v, bl in enumerate(blocks):
            for j, x in enumerate(bl):
                c.ops += [("CNOT", hot[v], rows[j][i]) for i in range(w) if x >> i & 1]
    else:
        flat = [sum(x << (j * w) for j, x in enumerate(bl)) for bl in blocks]
        unary_xor(c, hi, flat, [q for row in rows for q in row])
    for lev, sel in enumerate(lo):
        step = 1 << lev
        pairs = [(p, q) for j in range(0, B, 2 * step) for p, q in zip(rows[j], rows[j + step])]
        ctl = _fan(c, sel, max(1, min(fan, len(pairs))))
        for i, (p, q) in enumerate(pairs):
            x = ctl[i * len(ctl) // len(pairs)]
            z = c.alloc(1)[0]
            c.ops += [("CNOT", p, q), ("AND", x, q, z), ("CNOT", z, p)]  # p becomes q where sel is 1
            if not mux_kept:
                c.ops += [("AND_UNC", x, q, z), ("CNOT", p, q)]
                c.release([z])
        _unfan(c, ctl)
    fwd = c.ops[start:]
    c.ops += [("CNOT", q, o) for q, o in zip(rows[0], target)]
    if extra:
        inside(c, rows[0][len(target):])
    c.ops += ap.reverse(fwd)
    c.free = free0 + list(range(c.n - 1, n0 - 1, -1))


# ----------------------------------------------------------------------------------------------------------------
# Coordinates. The strings span an affine space of dimension d <= n; c(x), d bits, are the bits of x XOR x_0 at d
# pivot positions, and x is a linear function of c. Every design below works on c.


class Span:
    def __init__(self, strings):
        self.off = strings[0]
        piv = {}
        for x in strings:
            y = x ^ self.off
            for p in sorted(piv, reverse=True):
                if y >> p & 1:
                    y ^= piv[p]
            if y:
                p = y.bit_length() - 1
                for q in piv:
                    if piv[q] >> p & 1:
                        piv[q] ^= y
                piv[p] = y
        self.pivots = sorted(piv)
        self.basis = [piv[p] for p in self.pivots]  # basis[i] has a 1 at pivots[i] and 0 at the other pivots
        self.d = len(self.pivots)

    def coords(self, x):
        y = x ^ self.off
        return sum((y >> p & 1) << i for i, p in enumerate(self.pivots))


def solve_gf2(rows, d):
    """For masks rows[j] over d bits with rank d: comb[i], a set of rows (bit j = row j) whose XOR is bit i."""
    red = {}
    for j, m in enumerate(rows):
        tag = 1 << j
        for p in sorted(red, reverse=True):
            if m >> p & 1:
                m, tag = m ^ red[p][0], tag ^ red[p][1]
        if m:
            p = m.bit_length() - 1
            for q in list(red):
                if red[q][0] >> p & 1:
                    red[q] = (red[q][0] ^ m, red[q][1] ^ tag)
            red[p] = (m, tag)
    if len(red) < d:
        raise ValueError("the wires do not determine c")
    return [red[i][1] for i in range(d)]


def finish(c, n, span, wires):
    """`wires` maps a qubit to the mask of c it holds, and spans c. Write x into the system qubits 0..n-1 and clear
    every wire, with CNOTs only. The wires may include system qubits."""
    qs = list(wires)
    comb = solve_gf2([wires[q] for q in qs], span.d)
    cw = c.alloc(span.d)
    for i in range(span.d):
        c.ops += [("CNOT", qs[j], cw[i]) for j in range(len(qs)) if comb[i] >> j & 1]
    for q in qs:
        c.ops += [("CNOT", cw[i], q) for i in range(span.d) if wires[q] >> i & 1]
    for q in range(n):
        c.ops += [("CNOT", cw[i], q) for i in range(span.d) if span.basis[i] >> q & 1]
        if span.off >> q & 1:
            c.g("X", q)
    for i, p in enumerate(span.pivots):
        c.g("CNOT", p, cw[i])
        if span.off >> p & 1:
            c.g("X", cw[i])
    c.release(cw)


# ----------------------------------------------------------------------------------------------------------------
# Hash and displace (Pagh, "Hash and displace", 1999; with XOR displacements). The label of c is
# k(c) = L c XOR T[key(c)] for a linear L and bucket keys key(c); T is chosen so that k is a bijection onto 2^r.


def rand_rows(rng, count, d):
    return [rng.getrandbits(d) for _ in range(count)]


def mat(rows, v):
    return sum(parity(m & v) << i for i, m in enumerate(rows))


def transvect(tv, j, x):
    """Apply, in order, the transvections x[p] ^= x[u] of tv that the bits of j select."""
    for i, (p, u) in enumerate(tv):
        if j >> i & 1:
            x ^= (x >> u & 1) << p
    return x


def displace(xs, keys, r, low=0, tv=(), rng=None):
    """T with labels R_j(xs[i]) ^ D all different in 0..2^r - 1, where T[key] = (D, j) and D's low `low` bits are 0;
    or None. Greedy over the buckets, largest first. Without tv, j = 0 and free slots are tried in increasing
    order; with tv, in a random order, each with every j."""
    size = 1 << r
    bk = {}
    for x, h in zip(xs, keys):
        bk.setdefault(h, []).append(x)
    used = bytearray(size)
    lowm = (1 << low) - 1
    T = {}
    for h, v in sorted(bk.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if not tv:
            if len(set(v)) < len(v):
                return None
            for f in range(v[0] & lowm, size, 1 << low):
                if used[f]:
                    continue
                D = f ^ v[0]
                if all(not used[y ^ D] for y in v):
                    break
            else:
                return None
            T[h] = (D, 0)
            for y in v:
                used[y ^ D] = 1
            continue
        shapes = []
        for jj in range(1 << len(tv)):
            w = [transvect(tv, jj, y) for y in v]
            if len(set(w)) == len(w):
                shapes.append((jj, w))
        slots = [f for f in range(size) if not used[f]]
        rng.shuffle(slots)
        for f in slots:
            hit = next(((jj, w) for jj, w in shapes if not (f ^ w[0]) & lowm
                        and all(not used[y ^ f ^ w[0]] for y in w)), None)
            if hit:
                break
        else:
            return None
        jj, w = hit
        D = f ^ w[0]
        T[h] = (D, jj)
        for y in w:
            used[y ^ D] = 1
    return T


def displace_evict(xs, keys, r, low=0, rng=None, steps=100000, noise=1.0):
    """The same T by local search: a bucket takes the displacement that hits the fewest placed strings, with
    random noise in that count, and the buckets it hits go back in the queue; a bucket may not return at once to
    the displacement it was evicted from. New here. Returns T or None; `displace_evict.fewest` is the fewest
    buckets left unplaced along the way."""
    rng = rng or random.Random(0)
    size = 1 << r
    bk = {}
    for x, h in zip(xs, keys):
        bk.setdefault(h, []).append(x)
    if any(len(set(v)) < len(v) for v in bk.values()):
        displace_evict.fewest = None
        return None
    names = sorted(bk, key=lambda h: (-len(bk[h]), h))
    V = [np.array(bk[h]) for h in names]
    W = np.array([len(v) for v in V])
    lowm = (1 << low) - 1
    owner = np.full(size, -1)
    D, tabu, queue = {}, {}, list(range(len(names)))
    fewest = len(queue)
    for _ in range(steps):
        if not queue:
            displace_evict.fewest = 0
            return {names[i]: (D[i], 0) for i in D}
        i = queue.pop(rng.randrange(len(queue)) if rng.random() < 0.3 else 0)
        v = V[i]
        Ds = np.arange(int(v[0]) & lowm, size, 1 << low) ^ int(v[0])
        own = owner[v[:, None] ^ Ds[None, :]]
        cost = np.where(own >= 0, W[np.maximum(own, 0)], 0).sum(0) + noise * np.array(
            [rng.random() for _ in range(len(Ds))])
        if i in tabu:
            cost[Ds == tabu[i]] = np.inf
        pick = int(np.argmin(cost))
        d = int(Ds[pick])
        for o in set(own[:, pick][own[:, pick] >= 0].tolist()):
            owner[V[o] ^ D[o]] = -1
            tabu[o] = D.pop(o)
            queue.append(o)
        D[i] = d
        owner[v ^ d] = i
        fewest = min(fewest, len(queue))
    displace_evict.fewest = fewest
    return None


def balanced_functionals(cs, d, want, rng, tries=2000):
    """Up to `want` independent functionals l over d bits whose every nonzero combination is 1 on exactly half of
    the coordinate vectors cs, so that they split the list into 2^want equal parts: their joint values can be bits
    of k as they stand. They are zeros of the Walsh spectrum of the list."""
    f = np.zeros(1 << d, np.int64)
    f[list(cs)] = 1
    h = 1
    while h < len(f):
        f = f.reshape(-1, 2, h)
        f = np.stack([f[:, 0] + f[:, 1], f[:, 0] - f[:, 1]], 1).reshape(-1)
        h *= 2
    zero = f == 0
    Z = np.flatnonzero(zero)
    best = []
    for _ in range(tries):
        if not len(Z):
            break
        sp, B, C = [0], [], Z
        while len(C) and len(B) < want:
            v = int(C[rng.randrange(len(C))])
            B.append(v)
            new = [x ^ v for x in sp]
            sp += new
            ok = np.ones(len(C), bool)
            for x in new:
                ok &= zero[C ^ x]
            C = C[ok]
        if len(B) > len(best):
            best = B
        if len(best) == want:
            break
    return best


def completion(rows, d):
    """Unit vectors that complete `rows` to rank d."""
    ech, out = {}, []

    def red(v):
        while v and v.bit_length() - 1 in ech:
            v ^= ech[v.bit_length() - 1]
        return v
    for m in rows:
        v = red(m)
        if v:
            ech[v.bit_length() - 1] = v
    for i in range(d):
        v = red(1 << i)
        if v:
            ech[v.bit_length() - 1] = v
            out.append(1 << i)
    return out


LOOKUP = dict(t=None, onehot_kept=True, mux_kept=True, fan=1)


def solve_hash(strings, r, kind, b, a=0, seed=0, tries=40, rows=None, twists=0, search="greedy", steps=200000):
    """The hash-and-displace family: choose the labels.

    kind "pagh":       load all d coordinates of c from k, compute the b-bit hash H = M2 c by CNOTs, then
                       k ^= T[H] turns k into M1 c, and c is a linear function of the registers.
    kind "complement": load only H = M2 c and the coordinates that M1 and M2 leave open (Li et al.,
                       arXiv:2607.28260, section 4.1, "the remaining address coordinates").
    a > 0:             the first a rows of M1 are balanced functionals, so k's low a bits are linear in c as they
                       stand: T has a fewer output bits and is addressed by those a bits too.
    twists = q > 0:    each bucket also picks one of 2^q linear maps R_j, products of q fixed transvections of
                       k's high bits, so its label is R_j(L c) XOR D: T loads (D, j), and q ANDs undo R_j while
                       j is still in the lookup's register. New here.
    search:            "greedy" (largest bucket first) or "evict" (`displace_evict`).
    Returns a dict for `build_hash`, or None.
    """
    span = Span(strings)
    d = span.d
    cs = [span.coords(x) for x in strings]
    rng = random.Random(seed)
    KA = balanced_functionals(cs, d, a, rng) if a else []
    if len(KA) < a:
        return None
    for attempt in range(tries):
        if rows is not None:
            M1, M2 = rows
        else:
            M1 = KA + rand_rows(rng, r - a, d)
            M2 = rand_rows(rng, b - a, d)
        xs = [mat(M1, v) for v in cs]
        lowm = (1 << a) - 1
        keys = [(x & lowm) | mat(M2, v) << a for x, v in zip(xs, cs)]
        tv = [(rng.randrange(a, r), rng.randrange(a, r)) for _ in range(twists)]
        tv = [(p, u) for p, u in tv if p != u]
        if len(tv) < twists:
            continue
        if search == "evict":
            T = displace_evict(xs, keys, r, low=a, rng=rng, steps=steps)
            if T is not None and sorted(transvect(tv, 0, x) ^ T[h][0] for x, h in zip(xs, keys)) != list(range(1 << r)):
                T = None
        else:
            T = displace(xs, keys, r, low=a, tv=tv, rng=rng)
        if T is not None:
            break
        if rows is not None:
            return None
    else:
        return None
    M3 = completion(M1 + M2, d) if kind != "pagh" else []
    label = {v: transvect(tv, T[h][1], x) ^ T[h][0] for v, x, h in zip(cs, xs, keys)}
    assert sorted(label.values()) == list(range(1 << r))
    if kind == "pagh":
        width1, words1 = d, [0] * (1 << r)
        for v, k in label.items():
            words1[k] = v
    else:
        width1, words1 = (b - a) + len(M3), [0] * (1 << r)
        for v, k in label.items():
            words1[k] = mat(M2, v) | mat(M3, v) << (b - a)
    words2 = [(T[key][0] >> a | T[key][1] << (r - a)) if key in T else 0 for key in range(1 << b)]
    return dict(kind=kind, span=span, r=r, a=a, b=b, M1=M1, M2=M2, M3=M3, tv=tv, attempt=attempt,
                width1=width1, words1=words1, words2=words2)


def build_hash(h, n, lk1=None, lk2=None):
    """The circuit for the labels of `solve_hash`, with the two lookups' settings lk1 and lk2."""
    lk1, lk2 = {**LOOKUP, **(lk1 or {})}, {**LOOKUP, **(lk2 or {})}
    span, r, a, b, M1, M2, M3, tv = (h[k] for k in ("span", "r", "a", "b", "M1", "M2", "M3", "tv"))
    d = span.d
    c = Circuit(n)
    K = list(range(r))
    wires = {K[i]: M1[i] for i in range(r)}
    R = c.alloc(h["width1"])
    lookup_xor(c, K, h["words1"], R, **lk1)
    if h["kind"] == "pagh":  # R holds c itself
        H = c.alloc(b - a)
        for i, m in enumerate(M2):
            c.ops += [("CNOT", R[j], H[i]) for j in range(d) if m >> j & 1]
        wires.update({R[j]: 1 << j for j in range(d)})
        wires.update({H[i]: M2[i] for i in range(b - a)})
    else:
        H = R[:b - a]
        wires.update({R[j]: (M2 + M3)[j] for j in range(len(R))})

    def untwist(c, J):  # K holds R_j(L c): undo the transvections, last first
        for i in reversed(range(len(tv))):
            p, u = tv[i]
            z = c.alloc(1)[0]
            c.ops += [("AND", J[i], K[u], z), ("CNOT", z, K[p]), ("AND_UNC", J[i], K[u], z)]
            c.release([z])
    lookup_xor(c, K[:a] + H, h["words2"], K[a:], **lk2, extra=len(tv), inside=untwist)
    finish(c, n, span, wires)
    return c.ops


def hash_design(strings, n, r, kind, b, lk1=None, lk2=None, **kw):
    """`solve_hash` then `build_hash`: (ops, info), or (None, reason)."""
    h = solve_hash(strings, r, kind, b, **kw)
    if h is None:
        return None, "no displacement"
    return build_hash(h, n, lk1, lk2), dict(d=h["span"].d, attempt=h["attempt"], a=h["a"], width1=h["width1"])


# ----------------------------------------------------------------------------------------------------------------
# The plain lookup: load c from k, then erase k with a lookup keyed on c itself, over the 2^d coordinate values,
# of which s hold a label. Unary iteration skips the empty subtrees, so it costs about one AND per node of the
# binary tree of the list.


def plain(strings, n, r, lk1=None, lk2=None):
    lk1, lk2 = {**LOOKUP, **(lk1 or {})}, {**LOOKUP, **(lk2 or {})}
    span = Span(strings)
    d = span.d
    cs = sorted(span.coords(x) for x in strings)
    c = Circuit(n)
    K = list(range(r))
    U = c.alloc(d)
    lookup_xor(c, K, cs, U, **lk1)
    table = [0] * (1 << d)
    for k, v in enumerate(cs):
        table[v] = k
    lookup_xor(c, U, table, K, **lk2)
    finish(c, n, span, {U[j]: 1 << j for j in range(d)})
    return c.ops


def tune_plain(strings, n, r):
    out = []
    for lk1 in (dict(t=3, fan=64, mono=True), dict(t=None)):
        for lk2 in [dict(t=None)] + [dict(t=t, fan=64, mono=True) for t in range(1, 5)]:
            ops = plain(strings, n, r, lk1, lk2)
            assert check(n, r, ops, strings) is None
            out.append((figures(n, ops), dict(design="plain", lk1=lk1, lk2=lk2)))
    return pareto(out)


# ----------------------------------------------------------------------------------------------------------------
# Batched zeroing (Rupprecht and Woelk, arXiv:2601.09388, section 2, with the restricted partial unary iteration of
# their section 3). Built backwards, as the map from the strings into the subspace of qubits 0..r-1, then inverted.


def batched(n, r, strings, m=None, order=None):
    """Up to m strings at a time are each moved by CNOTs to |k>|e_j>, with one 1 outside the subspace, at qubit
    j of the batch's m qubits; one partial unary iteration over the batch's addresses k then clears those 1s.
    m defaults to the largest power of two at most n - r, as in the paper. `order` permutes the strings first.
    Returns (ops, extra), where extra counts the Toffolis spent when no string has a 1 on a fresh qubit."""
    t = [strings[i] for i in (order or range(len(strings)))]
    s = len(t)
    m = m or 1 << int(math.log2(n - r))
    if m > n - r or m & (m - 1):
        raise ValueError("a batch needs m <= n - r qubits, m a power of two")
    lm = int(math.log2(m))
    ops, extra = [], 0
    perm = list(range(n))  # logical qubit -> physical qubit

    def cn(a, q):
        ops.append(("CNOT", perm[a], perm[q]))
        for i, x in enumerate(t):
            t[i] = x ^ ((x >> a & 1) << q)

    def swap(a, b):
        perm[a], perm[b] = perm[b], perm[a]
        for i, x in enumerate(t):
            if (x >> a ^ x >> b) & 1:
                t[i] = x ^ (1 << a) ^ (1 << b)

    def partial_unary(base, leaves, anc):
        """Flag the aligned block of m addresses at `base`, then split it; leaves maps an address to the qubit
        to flip there."""
        o = []
        cur, stack, a = None, [], anc
        for q in range(lm, r):
            v = base >> q & 1
            if cur is None:
                cur = (perm[q], v)
                continue
            pre = [("X", perm[q])] * (1 - v) + ([("X", cur[0])] if not cur[1] else [])
            o.extend(pre + [("AND", cur[0], perm[q], a)] + pre)
            stack.append((pre, cur[0], perm[q], a))
            cur, a = (a, 1), a + 1
        if cur is None:  # the batch is the whole subspace
            o.append(("X", anc))
            cur, flip = (anc, 1), [("X", anc)]
            a = anc + 1
        else:
            flip = []
            if not cur[1]:
                o.append(("X", cur[0]))
                flip = [("X", cur[0])]

        def rec(ctrl, level, addr, a):
            if not any(addr <= x < addr + (1 << level) for x in leaves):
                return
            if level == 0:
                o.append(("CNOT", ctrl, perm[leaves[addr]]))
                return
            q, half = perm[level - 1], 1 << (level - 1)
            o.extend([("AND", ctrl, q, a), ("CNOT", ctrl, a)])  # a = ctrl AND NOT q
            rec(a, level - 1, addr, a + 1)
            o.append(("CNOT", ctrl, a))  # a = ctrl AND q
            rec(a, level - 1, addr + half, a + 1)
            o.append(("AND_UNC", ctrl, q, a))
        rec(cur[0], lm, base, a)
        o.extend(flip)
        for pre, c_, q, a_ in reversed(stack):
            o.extend(pre + [("AND_UNC", c_, q, a_)] + pre)
        return o

    for base in range(0, 1 << r, m):
        done = {i for i, x in enumerate(t) if not x >> r}
        if len(done) == s:
            break
        taken = {t[i] for i in done}
        leaves, batch = {}, {}
        for addr in range(base, base + m):
            if addr in taken:
                continue
            rest = [i for i, x in enumerate(t) if x >> r and i not in batch]
            if not rest:
                break
            lq = r + len(leaves)
            cand = [(i, q) for i in rest for q in range(lq, n) if t[i] >> q & 1][:1]
            if not cand:  # every remaining 1 is on a qubit of this batch: one Toffoli makes a fresh one
                i = rest[0]
                j = next(q for q in range(r, lq) if t[i] >> q & 1)
                bi = next(k for k in batch if batch[k][1] == j)
                u = next(q for q in range(r) if (t[i] ^ t[bi]) >> q & 1)
                v = t[i] >> u & 1
                pre = [("X", perm[u])] * (1 - v)
                ops.extend(pre + [("AND", perm[u], perm[j], n), ("CNOT", n, perm[lq]),
                                  ("AND_UNC", perm[u], perm[j], n)] + pre)
                extra += 1
                for k, x in enumerate(t):
                    if (x >> u & 1) == v and x >> j & 1:
                        t[k] = x ^ (1 << lq)
                cand = [(i, lq)]
            i, q = cand[0]
            if q != lq:
                swap(q, lq)
            for q in range(n):
                if q != lq and (t[i] >> q & 1) != ((addr >> q & 1) if q < r else 0):
                    cn(lq, q)
            leaves[addr] = lq
            batch[i] = (addr, lq)
        ops.extend(partial_unary(base, leaves, n))
        for i, x in enumerate(t):  # other strings at these addresses flip too
            low = x & ((1 << r) - 1)
            if low in leaves:
                t[i] = x ^ 1 << leaves[low]
    assert sorted(t) == list(range(s))
    # the subspace's bit i is on physical qubit perm[i]: move the input there first, with CNOT swaps
    loc, pre = list(range(r)), []
    for i in range(r):
        x, y = loc[i], perm[i]
        if x != y:
            pre += [("CNOT", x, y), ("CNOT", y, x), ("CNOT", x, y)]
            loc = [y if p == x else x if p == y else p for p in loc]
    return pre + ap.reverse(ops), extra


# ----------------------------------------------------------------------------------------------------------------
# Multilevel hashing (Li, Ou, Wang, Yao, Yuan and Zhang, arXiv:2607.28260, algorithms 3.1, 3.2 and 4.1): load c from
# k, then erase k with the inverse of their promised sparse QROM, whose level i hashes the strings not yet
# resolved into 2^m_i buckets and resolves those alone in their bucket. Never built before here.


def multilevel(strings, n, r, slack=1, lk1=None, lk_level=None, seed=0, tries=20, direct=True, smallest=1):
    """slack: m_i = ceil(log2 s_i) + slack (the paper takes ceil(log2(2 s_i)), slack 1). direct: write each level's
    labels into k at once and undo the flags with lookups of the flag alone, rather than the paper's temporary
    label register that is copied out and undone with everything else. Returns (ops, info)."""
    lk1 = {**LOOKUP, **(lk1 or {})}
    span = Span(strings)
    d = span.d
    cs = [span.coords(x) for x in strings]
    rng = random.Random(seed)
    unresolved, levels = list(cs), []
    while unresolved:
        mi = max(smallest, math.ceil(math.log2(len(unresolved))) + slack)
        best = None
        for _ in range(tries):
            h = rand_rows(rng, mi, d)
            count = {}
            for v in unresolved:
                count[mat(h, v)] = count.get(mat(h, v), 0) + 1
            single = [v for v in unresolved if count[mat(h, v)] == 1]
            if best is None or len(single) > len(best[1]):
                best = (h, single)
        if not best[1]:
            continue
        levels.append(best)
        done = set(best[1])
        unresolved = [v for v in unresolved if v not in done]
    labels, k = {}, 0
    for h, single in levels:
        for v in single:
            labels[v] = k
            k += 1
    sizes = [len(h) for h, _ in levels]
    lks = [{**LOOKUP, **((lk_level[i] if isinstance(lk_level, list) else lk_level) or {})} for i in range(len(levels))]
    c = Circuit(n)
    K = list(range(r))
    U = c.alloc(d)
    words = [0] * (1 << r)
    for v, kk in labels.items():
        words[kk] = v
    lookup_xor(c, K, words, U, **lk1)
    A0 = c.alloc(1)[0]
    c.g("X", A0)
    T = K if direct else c.alloc(r)
    persistent = []

    def levels_ops(with_labels):
        start = len(c.ops)
        A = A0
        for i, (h, single) in enumerate(levels):
            H = c.alloc(len(h)) if with_labels else persistent[i][0]
            C = c.alloc(1)[0] if with_labels else persistent[i][1]
            for j, m in enumerate(h):
                c.ops += [("CNOT", U[q], H[j]) for q in range(d) if m >> q & 1]
            table = [0] * (2 << len(h))
            for v in single:
                table[1 << len(h) | mat(h, v)] = 1 | (labels[v] << 1 if with_labels else 0)
            lookup_xor(c, H + [A], table, [C] + (T if with_labels else []), **lks[i])
            An = c.alloc(1)[0] if with_labels else persistent[i][2]
            c.ops += [("X", C), ("AND", A, C, An), ("X", C)]  # still active: active AND NOT resolved here
            for j, m in enumerate(h):
                c.ops += [("CNOT", U[q], H[j]) for q in range(d) if m >> q & 1]
            if with_labels:
                persistent.append((H, C, An))
            A = An
        return c.ops[start:]
    full = levels_ops(True)
    if direct:
        flags = levels_ops(False)
        del c.ops[len(c.ops) - len(flags):]
        c.ops += ap.reverse(flags)
    else:
        c.ops += [("CNOT", T[i], K[i]) for i in range(r)]
        c.ops += ap.reverse(full)
    c.g("X", A0)
    finish(c, n, span, {U[j]: 1 << j for j in range(d)})
    return c.ops, dict(d=d, levels=len(levels), sizes=sizes, resolved=[len(v) for _, v in levels])


# ----------------------------------------------------------------------------------------------------------------
# The lists. A list is the s determinants of largest |coefficient| in a ground state, as interleaved occupation
# strings: bit 2p is the alpha spin orbital of active orbital p, bit 2p + 1 its beta partner.

N2_OCCUPATION = {"Ag": 6, "B1u": 4, "B3u": 2, "B2g": 2, "B2u": 0, "B3g": 0}  # as in molecular_candidates.py


def _chain(k):
    return [("H", (0.0, 0.0, 1.0 * i)) for i in range(k)]


_N2 = [("N", (0.0, 0.0, 0.0)), ("N", (0.0, 0.0, 2.0))]
# orbitals "canonical": RHF orbitals adapted to D2h; "lowdin": symmetrically orthogonalised atomic orbitals.
# active: RHF orbitals by energy, counted from 0. N2's orbitals 10 to 16 lie within 0.25 Ha of each other, so the
# active space (10e, 10o) takes 10 and 11 by energy alone; "n2-alt" takes 12 in place of 11, 8 mHa higher.
RECIPES = {
    "h8": dict(atoms=_chain(8), basis="sto-3g", orbitals="canonical", active=list(range(8)), electrons=8),
    "h8-lowdin": dict(atoms=_chain(8), basis="sto-3g", orbitals="lowdin", active=list(range(8)), electrons=8),
    "h10": dict(atoms=_chain(10), basis="sto-3g", orbitals="canonical", active=list(range(10)), electrons=10),
    "n2": dict(atoms=_N2, basis="6-31g", orbitals="canonical", occupation=N2_OCCUPATION,
               active=list(range(2, 12)), electrons=10),
    "n2-alt": dict(atoms=_N2, basis="6-31g", orbitals="canonical", occupation=N2_OCCUPATION,
                   active=list(range(2, 11)) + [12], electrons=10),
}
KEEP = 4100  # strings stored per list, enough for s = 4096 and the gap after it
TIE = 1e-8  # coefficients this close count as tied; a tie is broken by the string's integer value


def make_list(name):
    """The list's recipe run through PySCF, which the locked environment does not have:

        uv venv build/chem --python 3.12
        VIRTUAL_ENV=build/chem uv pip install pyscf==2.15.0 numpy==2.4.6 scipy==1.17.1
        build/chem/bin/python spikes/det_pilot.py lists

    CASCI with the spin fixed to a singlet, then Lanczos from the solver's vector inside its symmetry sector, to a
    residual near rounding: PySCF's own vector has a residual near 1e-6, as large as some gaps at the cuts."""
    import scipy.sparse.linalg as sla
    from pyscf import fci, gto, lo, mcscf, scf
    from pyscf.fci import direct_spin1

    R = RECIPES[name]
    sym = R["orbitals"] == "canonical"
    mol = gto.M(atom=R["atoms"], basis=R["basis"], unit="Angstrom", symmetry="D2h" if sym else False, verbose=0)
    mf = scf.RHF(mol)
    mf.conv_tol = 1e-12
    if R.get("occupation"):
        mf.irrep_nelec = R["occupation"]
    mf.kernel()
    assert mf.converged
    ncas, nel = len(R["active"]), R["electrons"]
    ne = (nel // 2, nel // 2)
    cas = mcscf.CASCI(mf, ncas, nel)
    cas.fcisolver.conv_tol = 1e-14
    cas.fix_spin_(ss=0)
    mo = cas.sort_mo([i + 1 for i in R["active"]], base=1) if sym else lo.orth_ao(mol, "lowdin")
    e, _, ci, _, _ = cas.kernel(mo)
    h1, ecore = cas.get_h1eff(mo)
    h2a = direct_spin1.absorb_h1e(h1, cas.get_h2eff(mo), ncas, ne, 0.5)
    strs = fci.cistring.make_strings(range(ncas), ne[0])
    osym = None
    if sym:  # the sector of the state: irrep(alpha string) XOR irrep(beta string) is that of the largest entry
        ncore = (mol.nelectron - nel) // 2
        osym = [int(v) for v in scf.hf_symm.get_orbsym(mol, mo)[ncore:ncore + ncas]]
        ir = np.array([functools.reduce(lambda a, p: a ^ osym[p], [p for p in range(ncas) if int(x) >> p & 1], 0)
                       for x in strs])
        big = np.unravel_index(np.argmax(np.abs(ci)), ci.shape)
        mask = (ir[:, None] ^ ir[None, :]) == (ir[big[0]] ^ ir[big[1]])
        assert np.abs(ci[~mask]).max(initial=0) < 1e-12
    else:
        mask = np.ones(ci.shape, bool)
    shape = ci.shape

    def mv(v):
        return (direct_spin1.contract_2e(h2a, v.reshape(shape), ncas, ne) * mask).ravel()
    w, v = sla.eigsh(sla.LinearOperator((ci.size, ci.size), matvec=mv, dtype=float), k=1, which="SA",
                     v0=ci.ravel(), tol=1e-15, ncv=40)
    new = v[:, 0].reshape(shape) * mask
    new /= np.linalg.norm(new)
    new *= np.sign((new * ci).sum())
    assert abs(w[0] + ecore - e) < 1e-8 and (new * ci).sum() > 1 - 1e-8
    residual = float(np.linalg.norm(mv(new.ravel()) - w[0] * new.ravel()))
    s2 = float(fci.spin_op.spin_square0(new, ncas, ne)[0])
    ent = [(float(new[i, j]), interleave(int(strs[i]), int(strs[j]), ncas)) for i, j in np.argwhere(mask)]
    ent = order(ent)
    return dict(recipe={k: v for k, v in R.items() if k != "atoms"}, atoms=R["atoms"], n=2 * ncas,
                energy=float(w[0] + ecore), residual=residual, s2=s2, orbital_irreps=osym,
                sector=len(ent), nonzero=sum(abs(c) > 1e-10 for c, _ in ent),
                entries=[[x, float("%.12g" % c)] for c, x in ent[:KEEP]])


def interleave(sa, sb, norb):
    return sum(((sa >> p & 1) << 2 * p) | ((sb >> p & 1) << 2 * p + 1) for p in range(norb))


def order(ent):
    """Largest |c| first; a run of coefficients within TIE of its first is ordered by the string's value."""
    ent = sorted(ent, key=lambda v: -abs(v[0]))
    out, i = [], 0
    while i < len(ent):
        j = i
        while j + 1 < len(ent) and abs(ent[i][0]) - abs(ent[j + 1][0]) < TIE:
            j += 1
        out += sorted(ent[i:j + 1], key=lambda v: v[1])
        i = j + 1
    return out


@functools.cache
def lists():
    return json.loads(LISTS.read_text())


def strings(name, s):
    """The pinned list: the first s strings, sorted."""
    return sorted(x for x, _ in lists()[name]["entries"][:s])


def sector(name):
    """Every determinant with the list's electron counts and, for symmetry-adapted orbitals, its point-group
    sector: what a list could hold if the coefficients were ignored."""
    L = lists()[name]
    norb, ne = L["n"] // 2, L["recipe"]["electrons"] // 2
    osym = L["orbital_irreps"]
    strs = [sum(1 << p for p in c) for c in itertools.combinations(range(norb), ne)]

    def irrep(x):
        return functools.reduce(lambda a, p: a ^ osym[p], [p for p in range(norb) if x >> p & 1], 0)
    top = L["entries"][0][0]
    if osym is None:
        return [interleave(a, b, norb) for a in strs for b in strs]
    want = irrep(sum((top >> 2 * p & 1) << p for p in range(norb))) ^ irrep(
        sum((top >> 2 * p + 1 & 1) << p for p in range(norb)))
    return sorted(interleave(a, b, norb) for a in strs for b in strs if irrep(a) ^ irrep(b) == want)


def random_list(name, s, seed=0, closed=False):
    """s strings drawn at random from the list's sector. closed: drawn in pairs closed under exchanging the two
    spins, with closed shells drawn alone, in the proportion the molecule's list has, as the molecular lists are."""
    rng = random.Random(seed)
    pool = sector(name)
    if not closed:
        return sorted(rng.sample(pool, s))
    norb = lists()[name]["n"] // 2

    def flip(x):
        return spin_flip(x, norb)
    shells = sum(x == flip(x) for x in strings(name, s))
    shells += (s - shells) % 2  # the rest must come in pairs
    singles = [x for x in pool if x == flip(x)]
    pairs = sorted({min(x, flip(x)) for x in pool if x != flip(x)})
    out = rng.sample(singles, shells)
    for x in rng.sample(pairs, (s - shells) // 2):
        out += [x, flip(x)]
    assert len(set(out)) == s
    return sorted(out)


def main_lists(names):
    out = json.loads(LISTS.read_text()) if LISTS.exists() else {}
    for name in names or RECIPES:
        t0 = time.time()
        out[name] = make_list(name)
        L = out[name]
        print(f"{name}: E = {L['energy']:.10f} Ha, residual {L['residual']:.1e}, S^2 {L['s2']:.1e}, "
              f"{L['nonzero']} of {L['sector']} in the sector nonzero, {time.time() - t0:.0f} s", flush=True)
        LISTS.write_text(json.dumps(out, separators=(",", ":")) + "\n")



# ----------------------------------------------------------------------------------------------------------------
# Tuning. The two lookups of a hash design are tuned apart, on their own frontiers, then combined; every
# combination on the predicted frontier is built in full and checked.

FANS = (1, 2, 4, 8, 16, 64)


def lookup_grid(max_t=6, fans=FANS):
    grid = [dict(t=None)]
    grid += [dict(t=t, onehot_kept=True, mux_kept=mk, fan=fan, mono=True) for t in range(max_t + 1)
             for mk in (True, False) for fan in (1, max(fans))]
    for t in range(max_t + 1):
        for ok in (True, False):
            for mk in (True, False):
                for fan in fans:
                    grid.append(dict(t=t, onehot_kept=ok, mux_kept=mk, fan=fan))
    return grid


def lookup_alone(m, words, width, setting, extra=0):
    """(ANDs, AND depth, qubits beyond address and target) of one lookup on its own."""
    c = Circuit(m + width)
    lookup_xor(c, list(range(m)), words, list(range(m, m + width)), **setting, extra=extra,
               inside=lambda c, J: c.ops.extend(("CNOT", q, J[0]) for q in J[1:2]) if extra else None)
    return figures(m + width, c.ops)


def pareto(rows, key=lambda row: row[0]):
    """The rows that no other row matches or beats on every figure, keeping one of equal figures."""
    out, seen = [], set()
    for row in sorted(rows, key=key):
        f = key(row)
        if tuple(f) in seen:
            continue
        if not any(all(x <= y for x, y in zip(key(o), f)) for o in out):
            out.append(row)
            seen.add(tuple(f))
    return out


def tune_hash(strings, n, r, kind, b, a=0, grid=None, seed=0, check_all=True, **kw):
    """Every checked circuit on the predicted frontier of one hash design: [(figures, params)]."""
    h = solve_hash(strings, r, kind, b, a=a, seed=seed, **kw)
    if h is None:
        return []
    grid = grid or lookup_grid()
    f1 = pareto([(lookup_alone(r, h["words1"], h["width1"], st), st) for st in grid])
    f2 = pareto([(lookup_alone(b, h["words2"], r - a, st, extra=len(h["tv"])), st) for st in grid])
    pers = h["width1"] + (b - a if kind == "pagh" else 0)
    guess = [((x[0] + y[0], x[1] + y[1], pers + max(x[2], y[2])), (s1, s2)) for x, s1 in f1 for y, s2 in f2]
    out = []
    for _, (s1, s2) in pareto(guess):
        ops = build_hash(h, n, s1, s2)
        if check_all:
            assert check(n, r, ops, strings) is None
        out.append((figures(n, ops), dict(design=kind if not a else "balanced", a=a, b=b, lk1=s1, lk2=s2,
                                          seed=seed, twists=len(h["tv"]), search=kw.get("search", "greedy"))))
    return pareto(out)



PUBLISHED = ("batched", "pagh", "complement", "multilevel", "plain")  # "balanced" is the earlier search's idea


def max_balanced(strings, cap=8, tries=3000):
    span = Span(strings)
    cs = [span.coords(x) for x in strings]
    return len(balanced_functionals(cs, span.d, cap, random.Random(1), tries))


def tune_batched(strings, n, r, seeds=3):
    out = []
    ms = [1 << j for j in range(1, int(math.log2(n - r)) + 1)]
    orders = [None] + [random.Random(sd).sample(range(len(strings)), len(strings)) for sd in range(seeds)]
    for m in ms:
        for oi, order in enumerate(orders):
            ops, extra = batched(n, r, strings, m=m, order=order)
            assert check(n, r, ops, strings) is None
            out.append((figures(n, ops), dict(design="batched", m=m, order=oi)))
    return pareto(out)


def tune_multilevel(strings, n, r):
    out = []
    loads = [dict(t=t, fan=64) for t in range(2, 6)] + [dict(t=t, fan=1, onehot_kept=False, mux_kept=False)
                                                      for t in range(2, 5)] + [dict(t=None)]
    for slack in (0, 1):
        for direct in (True, False):
            for lev in ([dict(t=None)] + [dict(t=t, fan=64) for t in range(1, 5)]):
                for load in loads:
                    ops, info = multilevel(strings, n, r, slack, load, lev, direct=direct)
                    assert check(n, r, ops, strings) is None
                    out.append((figures(n, ops), dict(design="multilevel", slack=slack, direct=direct,
                                                      lk1=load, lk_level=lev, levels=info["sizes"])))
    return pareto(out)


def _job(job):
    name, strings, n, r, what, fans = job
    t0 = time.time()
    if what[0] == "batched":
        rows = tune_batched(strings, n, r)
    elif what[0] == "plain":
        rows = tune_plain(strings, n, r)
    elif what[0] == "multilevel":
        rows = tune_multilevel(strings, n, r)
    else:
        kind, a, b, extra = what
        rows = []
        for seed in range(3):  # a few hashes, as a displacement is found with some
            rows = tune_hash(strings, n, r, kind, b, a=a, seed=seed, grid=lookup_grid(min(6, r), fans), tries=600,
                             **extra)
            if rows:
                break
    return name, what, rows, time.time() - t0


def sweep(lists_, workers=2, out=None, designs=None, fans=FANS, a_list=None, b_list=None):
    """Tune every design on each (name, strings, n): {name: [(figures, params)]} of all checked circuits."""
    jobs = []
    for name, S, n in lists_:
        r = len(S).bit_length() - 1
        a_max = max_balanced(S)
        cfg = [("batched",), ("multilevel",), ("plain",)]
        for b in b_list or (r - 1, r):
            cfg += [("pagh", 0, b, {}), ("complement", 0, b, {})]
            cfg += [("complement", a, b, {}) for a in (a_list or range(1, min(a_max, b) + 1)) if a <= a_max]
        jobs += [(name, S, n, r, c, fans) for c in cfg if designs is None or c[0] in designs]
    res = {}
    with multiprocessing.Pool(workers) as pool:
        for name, what, rows, dt in pool.imap_unordered(_job, jobs):
            res.setdefault(name, []).extend(rows)
            best = min((f for f, _ in rows), default=None)
            print(f"  {name} {what[:3]}: {len(rows)} frontier circuits, fewest ANDs {best}, {dt:.0f} s", flush=True)
            if out:
                pathlib.Path(out).write_text(json.dumps(res))
    return res



# ----------------------------------------------------------------------------------------------------------------
# Facts about the lists, the random controls, and the dense step the task leaves out


def spin_flip(x, norb):
    alpha = sum((x >> 2 * p & 1) << p for p in range(norb))
    beta = sum((x >> 2 * p + 1 & 1) << p for p in range(norb))
    return interleave(beta, alpha, norb)


def list_facts(name, s):
    L = lists()[name]
    e, norb = L["entries"], L["n"] // 2
    S = set(x for x, _ in e[:s])
    a = [abs(c) for _, c in e]
    cut = a[s - 1]
    tie = [i for i, v in enumerate(a) if abs(v - cut) < TIE]
    return dict(name=name, s=s, n=L["n"], sector=L["sector"], d=Span(sorted(S)).d,
                weight=sum(v * v for v in a[:s]), cut=cut, gap=cut - a[s] if s < len(a) else None,
                tie_inside=sum(i < s for i in tie), tie_size=len(tie),
                closed=sum(spin_flip(x, norb) in S for x in S), shells=sum(spin_flip(x, norb) == x for x in S))


def b_feasible(strings, r, b, a, seconds, seed=5):
    """How many random hash pairs (M1, M2) out of how many tried admit a greedy displacement in `seconds`."""
    span = Span(strings)
    cs = [span.coords(x) for x in strings]
    KA = balanced_functionals(cs, span.d, a, random.Random(1)) if a else []
    if len(KA) < a:
        return 0, 0
    rng, t0, ok, tried = random.Random(seed), time.time(), 0, 0
    while time.time() - t0 < seconds:
        tried += 1
        M1, M2 = KA + rand_rows(rng, r - a, span.d), rand_rows(rng, b - a, span.d)
        xs = [mat(M1, v) for v in cs]
        keys = [(x & ((1 << a) - 1)) | mat(M2, v) << a for x, v in zip(xs, cs)]
        ok += displace(xs, keys, r, low=a) is not None
    return ok, tried


def dense_estimate(r, bits, grid=None):
    """ANDs of a rotation tree (Low, Kliuchnikov and Schaeffer, arXiv:1812.00954) on r qubits: at level l, a
    lookup of 2^l angles of `bits` bits, built and counted here at its fewest ANDs, then a phase-gradient
    addition of bits - 1 ANDs (Gidney, arXiv:1709.06648), counted, not built. Clean, no garbage."""
    rng = random.Random(0)
    grid = grid or lookup_grid(min(6, r))
    per = []
    for level in range(r):
        words = [rng.getrandbits(bits) for _ in range(1 << level)]
        best = min(lookup_alone(level, words, bits, st)[0] for st in grid) if level else 0
        per.append(best + bits - 1)
    return sum(per), per



# ----------------------------------------------------------------------------------------------------------------
# Reports


def label_of(params):
    p = params
    if p["design"] == "batched":
        return f"batched m={p['m']}"
    if p["design"] == "multilevel":
        return f"multilevel slack={p['slack']} direct={p['direct']}"
    if p["design"] == "plain":
        p = {**p, "a": 0, "b": 0}
    lk = lambda st: ("unary" if st["t"] is None else  # noqa: E731
                     f"t={st['t']}{'' if st.get('onehot_kept', True) else ' clean'}"
                     f"{'' if st.get('mux_kept', True) else ' cleanmux'}{' mono' if st.get('mono') else ''}"
                     f" fan={st.get('fan', 1)}")
    return f"{p['design']} a={p['a']} b={p['b']} [{lk(p['lk1'])}; {lk(p['lk2'])}]"


def report(rows, published=PUBLISHED):
    """The frontier of all designs, the frontier of the published ones, and the wins of the others over it."""
    rows = [(tuple(f), p) for f, p in rows]
    pub = pareto([r for r in rows if r[1]["design"] in published])
    new = pareto([r for r in rows if r[1]["design"] not in published])
    allf = pareto(rows)
    print(f"  frontier of every design: {len(allf)} points; published designs alone: {len(pub)}")
    by = {}
    for f, p in allf:
        by.setdefault(p["design"], []).append(f)
    for d, fs in sorted(by.items()):
        print(f"    {d}: {len(fs)} points, e.g. {sorted(fs)[:3]}")
    w = ap.wins([f for f, _ in new], [f for f, _ in pub])
    print(f"  points of the other designs that beat the published frontier by 5% (the stricter test): {len(w)}")
    for p, q in sorted(w)[:8]:
        print(f"    {p} beats {q}")
    return allf, pub, new, w


def run_sweep(name, s, kind="mol", workers=2, out=None, light=False):
    """light: hash designs only, b = r - 1, fans 1 and 64: for s = 4096 and for the random controls."""
    n = lists()[name]["n"]
    S = strings(name, s) if kind == "mol" else random_list(name, s, seed=1, closed=kind == "closed")
    r = s.bit_length() - 1
    print(f"== {name}, s = {s}, {kind}: d = {Span(S).d}, balanced functionals {max_balanced(S)}", flush=True)
    kw = dict(designs=("pagh", "complement"), fans=(1, 64), b_list=(r - 1,)) if light else {}
    res = sweep([(name, S, n)], workers=workers, out=out, **kw)
    if light and kind == "mol":
        t0 = time.time()
        ops, _ = batched(n, r, S)
        assert check(n, r, ops, S) is None
        res[name].append((figures(n, ops), dict(design="batched", m=1 << int(math.log2(n - r)), order=0)))
        print(f"  batched: {figures(n, ops)}, {time.time() - t0:.0f} s")
    allf, pub, new, w = report(res[name])
    print("  fewest ANDs by design:")
    best = {}
    for f, p in res[name]:
        key = (p["design"], p.get("a", 0), p.get("b", 0))
        if key not in best or tuple(f) < best[key][0]:
            best[key] = (tuple(f), p)
    for key, (f, p) in sorted(best.items()):
        print(f"    {f} {label_of(p)}")
    for band in (16, 32, 64, 128, 256):
        cand = [f for f, _ in allf if f[2] <= band]
        print(f"    at most {band} ancillas: fewest ANDs {min(cand) if cand else None}")
    return allf, pub, new, w


def run_facts():
    for name, s in (("h8", 256), ("h8", 1024), ("h8-lowdin", 1024), ("h10", 256), ("h10", 1024), ("h10", 4096),
                    ("n2", 256), ("n2", 1024), ("n2", 4096), ("n2-alt", 1024)):
        f = list_facts(name, s)
        print(f"  {name} s={s}: n={f['n']}, sector {f['sector']}, affine dimension d={f['d']}, weight "
              f"{f['weight']:.6f}, cut |c|={f['cut']:.3e}, gap to next {f['gap']:.1e}, tied at the cut "
              f"{f['tie_inside']} of {f['tie_size']} inside, spin-flip closed {f['closed']}/{s}, closed shells "
              f"{f['shells']}", flush=True)
    for x, y in (("h8", "h8-lowdin"), ("n2", "n2-alt")):
        for s in (256, 1024):
            print(f"  {x} and {y} share {len(set(strings(x, s)) & set(strings(y, s)))} of {s} strings")


def run_controls(seconds=20, names=("h8", "n2", "h10"), kinds=("mol", "random", "closed")):
    """Molecular lists against random ones from the same sector, with and without spin-flip pairs."""
    for name, s in ((x, 1024) for x in names):
        n = lists()[name]["n"]
        r = s.bit_length() - 1
        for kind in kinds:
            S = strings(name, s) if kind == "mol" else random_list(name, s, seed=1, closed=kind == "closed")
            am = max_balanced(S)
            feas = {(a, b): b_feasible(S, r, b, a, seconds) for a in (0, am) for b in (r - 1, r - 2)}
            for a_used in range(am, -1, -1):  # the largest a with a displacement, as in the sweep
                rows = []
                for seed in range(3):
                    rows = rows or tune_hash(S, n, r, "complement", r - 1, a=a_used, grid=lookup_grid(6, (1, 64)),
                                             seed=seed, tries=600)
                if rows:
                    break
            best = (min(f for f, _ in rows), a_used)
            print(f"  {name} s={s} {kind:6}: d={Span(S).d}, balanced {am}, greedy displacements found "
                  + ", ".join(f"a={a} b={b}: {ok}/{t}" for (a, b), (ok, t) in feas.items())
                  + f"; fewest ANDs at b={r - 1} and the largest a that has a displacement: {best[0]}, a={best[1]}",
                  flush=True)



def walsh(f):
    f = f.copy()
    h = 1
    while h < len(f):
        f = f.reshape(-1, 2, h)
        f = np.stack([f[:, 0] + f[:, 1], f[:, 0] - f[:, 1]], 1).reshape(-1)
        h *= 2
    return f


def quadratic_balanced(strings, want=8, pool=60, seed=0):
    """Greedily, bits of the form l0(c) + l1(c) l2(c) (one AND each to erase; l1 = 0 for a linear bit) that split
    every cell of the bits found so far exactly in half. Returns the bits found and how many are quadratic."""
    span = Span(strings)
    d = span.d
    cs = np.array([span.coords(x) for x in strings])
    rng = random.Random(seed)

    def par(m):
        return np.array([(int(v) & m).bit_count() & 1 for v in cs])
    units = [1 << i for i in range(d)]
    cands = [(0, 0)] + list(itertools.combinations(units, 2)) + [(rng.getrandbits(d), rng.getrandbits(d))
                                                                 for _ in range(pool)]
    cell, bits = np.zeros(len(cs), np.int64), []
    while len(bits) < want:
        found = None
        for l1, l2 in cands:
            q = par(l1) & par(l2) if l1 else np.zeros(len(cs), np.int64)
            ok = None
            for v in np.unique(cell):
                f = np.zeros(1 << d)
                f[cs[cell == v]] = (-1.0) ** q[cell == v]
                z = np.abs(walsh(f)) < 0.5
                ok = z if ok is None else ok & z
                if not ok.any():
                    break
            if ok is not None and ok.any():
                found = (int(rng.choice(list(np.flatnonzero(ok)))), l1, l2)
                break
        if not found:
            break
        l0, l1, l2 = found
        cell = 2 * cell + (par(l0) ^ (par(l1) & par(l2) if l1 else 0))
        bits.append(found)
    return len(bits), sum(1 for b in bits if b[1])


def displacement_milp(strings, r, b, a=0, seed=1, seconds=300):
    """Exact cover of the 2^r labels by the translated buckets of one random hash, as an integer program (HiGHS,
    through scipy): True, False (proved impossible) or None (time limit)."""
    import scipy.sparse as sps
    from scipy.optimize import Bounds, LinearConstraint, milp
    span = Span(strings)
    cs = [span.coords(x) for x in strings]
    rng = random.Random(seed)
    KA = balanced_functionals(cs, span.d, a, random.Random(1)) if a else []
    M1, M2 = KA + rand_rows(rng, r - a, span.d), rand_rows(rng, b - a, span.d)
    xs = [mat(M1, v) for v in cs]
    keys = [(x & ((1 << a) - 1)) | mat(M2, v) << a for x, v in zip(xs, cs)]
    bk = {}
    for x, h in zip(xs, keys):
        bk.setdefault(h, []).append(x)
    if any(len(set(v)) < len(v) for v in bk.values()):
        return False
    rows, cols, nvar = [], [], 0
    for i, h in enumerate(sorted(bk)):
        v = np.array(bk[h])
        for f in range(int(v[0]) & ((1 << a) - 1), 1 << r, 1 << a):
            rows += [i] + list(len(bk) + (v ^ (f ^ int(v[0]))))
            cols += [nvar] * (1 + len(v))
            nvar += 1
    A = sps.csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(len(bk) + (1 << r), nvar))
    res = milp(np.zeros(nvar), constraints=LinearConstraint(A, 1, 1), integrality=np.ones(nvar),
               bounds=Bounds(0, 1), options=dict(time_limit=seconds, disp=False))
    return True if res.status == 0 else False if res.status == 2 else None


def run_redteam(seconds=40):
    """The attempts that did not help, so that each negative claim of the note can be rerun."""
    for name, s in (("h8", 1024), ("n2", 1024)):
        S = strings(name, s)
        r = s.bit_length() - 1
        for kind in ("mol", "random", "closed"):
            L = S if kind == "mol" else random_list(name, s, seed=1, closed=kind == "closed")
            print(f"  {name} {kind}: bits that split it equally, linear or one AND each: "
                  f"{quadratic_balanced(L)}", flush=True)
        for a, b, q in ((2, r - 2, 2), (2, r - 2, 3), (2, r - 2, 4), (0, r - 2, 3)):
            t0, tried, ok = time.time(), 0, False
            while time.time() - t0 < seconds and not ok:
                tried += 1
                ok = solve_hash(S, r, "complement", b, a=a, seed=tried, tries=1, twists=q) is not None
            print(f"  {name}: a={a}, b={b}, {q} twists: {'found' if ok else 'none'} in {tried} hashes", flush=True)
        for a in (0, 2):
            for seed in (1, 2, 3):
                t0 = time.time()
                ok = solve_hash(S, r, "complement", r - 2, a=a, seed=seed, tries=1, search="evict", steps=60000)
                print(f"  {name}: a={a}, b={r - 2}, local search, hash {seed}: {'found' if ok else 'none'}, fewest "
                      f"buckets left {displace_evict.fewest} ({time.time() - t0:.0f} s)", flush=True)
    t0 = time.time()
    print(f"  h8: a=0, b=8, integer program: {displacement_milp(strings('h8', 1024), 10, 8)} "
          f"({time.time() - t0:.0f} s; None is the time limit)", flush=True)


def run_dense():
    for r in (8, 10, 12):
        for bits in (12, 15):
            tot, per = dense_estimate(r, bits, grid=lookup_grid(6, (1,)))
            print(f"  r={r}, {bits}-bit angles: {tot} ANDs, plus up to {r * bits} if each rotation needs a "
                  f"controlled addition; per level {per}")



def rebuild(strings_, n, params):
    """The circuit a sweep row describes, rebuilt from its parameters."""
    r = len(strings_).bit_length() - 1
    p = params
    if p["design"] == "batched":
        order = None if not p["order"] else random.Random(p["order"] - 1).sample(range(len(strings_)), len(strings_))
        return batched(n, r, strings_, m=p["m"], order=order)[0]
    if p["design"] == "multilevel":
        return multilevel(strings_, n, r, p["slack"], p["lk1"], p["lk_level"], direct=p["direct"])[0]
    if p["design"] == "plain":
        return plain(strings_, n, r, p["lk1"], p["lk2"])
    kind = "pagh" if p["design"] == "pagh" else "complement"
    h = solve_hash(strings_, r, kind, p["b"], a=p["a"], seed=p["seed"], tries=p.get("tries", 600),
                   search=p.get("search", "greedy"), twists=p.get("twists", 0))
    return build_hash(h, n, p["lk1"], p["lk2"])


def _st(t, kept=True, mux=True, fan=64, mono=False):
    return dict(t=t, onehot_kept=kept, mux_kept=mux, fan=fan, mono=mono)


def _hash(design, a, b, lk1, lk2, seed=0, **kw):
    return dict(design=design, a=a, b=b, lk1=lk1, lk2=lk2, seed=seed, **kw)


# The circuits the note quotes, with the settings the sweeps found. Each is rebuilt, checked by both checks, and
# its figures printed by `python spikes/det_pilot.py`, in a few minutes, most of them batched at s = 4096.
_U = dict(t=None)
HEADLINE = [
    ('h8', 1024, dict(design='batched', m=4, order=0)),
    ('h8', 1024, _hash('complement', 0, 9, _U, _U, seed=0)),
    ('h8', 1024, _hash('pagh', 0, 9, _st(3, mono=True), _st(3, mono=True), seed=0)),
    ('h8', 1024, _hash('complement', 0, 9, _st(3, mono=True), _st(3, mono=True), seed=0)),
    ('h8', 1024, _hash('complement', 0, 9, _st(3), _st(3), seed=0)),
    ('h8', 1024, dict(design='multilevel', slack=1, direct=True, lk1=_st(3), lk_level=_st(4))),
    ('h8', 1024, _hash('balanced', 3, 9, _st(4, mono=True), _st(3, mono=True), seed=0)),
    ('h8', 1024, _hash('balanced', 3, 9, _st(4), _st(3), seed=0)),
    ('h8', 1024, _hash('balanced', 3, 9, _st(4, fan=1, mono=True), _st(3, mono=True), seed=0)),
    ('h8', 1024, _hash('balanced', 1, 9, _U, _U, seed=0)),
    ('h8', 1024, _hash('balanced', 3, 9, _st(3, kept=False, mux=False, fan=8), _st(2, kept=False, fan=16), seed=0)),
    ('h8', 1024, _hash('balanced', 3, 9, _st(3, kept=False), _st(3, mux=False, fan=1, mono=True), seed=0)),
    ('h10', 1024, dict(design='batched', m=8, order=1)),
    ('h10', 1024, _hash('complement', 0, 9, _st(3, mono=True), _st(3, mono=True), seed=0)),
    ('h10', 1024, _hash('balanced', 2, 9, _st(4, mono=True), _st(3, mono=True), seed=0)),
    ('h10', 1024, dict(design='multilevel', slack=1, direct=True, lk1=_st(3), lk_level=_st(4))),
    ('n2', 1024, dict(design='batched', m=8, order=0)),
    ('n2', 1024, _hash('complement', 0, 9, _st(3, mono=True), _st(3, mono=True), seed=0)),
    ('n2', 1024, _hash('balanced', 3, 9, _st(4, mono=True), _st(3, mono=True), seed=4, tries=40)),
    ('n2', 1024, dict(design='multilevel', slack=1, direct=True, lk1=_st(3), lk_level=_st(4))),
    ('h10', 4096, _hash('complement', 0, 11, _st(4, mono=True), _st(4, mono=True), seed=0)),
    ('h10', 4096, _hash('balanced', 3, 11, _st(4, mono=True), _st(4, mono=True), seed=0)),
    ('n2', 4096, _hash('complement', 0, 11, _st(4, mono=True), _st(4, mono=True), seed=0)),
    ('n2', 4096, _hash('balanced', 3, 11, _st(4, mono=True), _st(4, mono=True), seed=0)),
    ('h8', 256, _hash('complement', 0, 7, _st(3, mono=True), _st(2, mono=True), seed=0)),
    ('h8', 256, _hash('balanced', 2, 7, _st(3, mono=True), _st(2, mono=True), seed=0)),
    ('h10', 256, _hash('complement', 0, 7, _st(2, mono=True), _st(2, mono=True), seed=0)),
    ('h10', 256, _hash('balanced', 2, 7, _st(2, mono=True), _st(2, mono=True), seed=0)),
    ('n2', 256, _hash('complement', 0, 7, _st(2, mono=True), _st(2, mono=True), seed=0)),
    ('n2', 256, _hash('balanced', 1, 7, _st(3, mono=True), _st(2, mono=True), seed=0)),
    ('h8', 1024, _hash('complement', 0, 9, _st(3, fan=1), _st(3, fan=1), seed=0)),
    ('h8', 1024, dict(design='plain', lk1=_U, lk2=_U)),
    ('n2', 1024, dict(design='plain', lk1=_U, lk2=_U)),
    ('h10', 4096, dict(design='batched', m=8, order=0)),
    ('n2', 4096, dict(design='batched', m=8, order=0)),
    ('h8', 1024, _hash('complement', 0, 8, _st(3, mono=True), _st(2, mono=True), seed=138, twists=3, tries=1)),
]


def run_headline(items=None):
    for name, s, params in items or HEADLINE:
        S, n = strings(name, s), lists()[name]["n"]
        r = s.bit_length() - 1
        ops = rebuild(S, n, params)
        t0 = time.perf_counter()
        v1 = check(n, r, ops, S)
        t1 = time.perf_counter()
        v2 = check_independent(n, r, ops, S)
        t2 = time.perf_counter()
        print(f"  {name} s={s} {label_of({**dict(a=0, b=0, lk1={}, lk2={}), **params})}: {figures(n, ops)}, "
              f"{len(ops)} ops; check {v1 or 'pass'} ({t1 - t0:.2f} s), second check {v2 or 'pass'} "
              f"({t2 - t1:.2f} s)", flush=True)


def main():
    ap_ = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap_.add_argument("part", nargs="?", default="headline",
                     choices=["headline", "facts", "sweep", "controls", "dense", "redteam", "lists"])
    ap_.add_argument("args", nargs="*", help="sweep: NAME S [mol|random|closed]; lists: names")
    ap_.add_argument("--workers", type=int, default=2)
    ap_.add_argument("--light", action="store_true", help="sweep: a smaller grid, for s = 4096 and the controls")
    ap_.add_argument("--out", help="sweep: write every frontier circuit's figures and settings here (JSON)")
    a = ap_.parse_args()
    if a.part == "lists":
        main_lists(a.args)
    elif a.part == "facts":
        run_facts()
    elif a.part == "sweep":
        run_sweep(a.args[0], int(a.args[1]), a.args[2] if len(a.args) > 2 else "mol", a.workers, a.out, a.light)
    elif a.part == "controls":
        run_controls(names=a.args or ("h8", "n2", "h10"))
    elif a.part == "dense":
        run_dense()
    elif a.part == "redteam":
        run_redteam()
    else:
        run_headline()


if __name__ == "__main__":
    main()
