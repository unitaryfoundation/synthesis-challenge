"""Pilot for a quantum-arithmetic track (issue 205): is there room to improve on the published circuits?

The gate set has four operations, on qubits numbered from 0:

  ("X", q)               NOT
  ("CNOT", c, t)         t ^= c
  ("AND", a, b, t)       t = a AND b, and t must be 0 on every input (Gidney's 4-T AND, arXiv:1709.06648)
  ("AND_UNC", a, b, t)   t must equal a AND b on every input; t becomes 0 (measure t in the X basis, CZ(a, b) on 1)

`check` runs a circuit on every input at once, with one Python integer per
qubit whose bit j is the qubit's value on input j. It accepts the circuit
when every input qubit ends as it started, every output lies within the
accepted bounds on the input domain, and every other qubit ends at 0 on every
input, inside the domain or not.

Why a bit check is enough. X and CNOT permute basis states. On a basis state
with t = 0, Gidney's AND gives |a, b, ab> exactly (`spikes/extsim.py` expands
it to Clifford+T, and the tests compare). AND_UNC on a basis state with
t = f gives outcome m with the factor (-1)^(m f) (-1)^(m ab): no phase at all
when f = ab, and the check demands f = ab on every input. So on the inputs
with clean ancillas every gate maps a basis state to a basis state with no
phase, the whole circuit maps |x>|0> to |x>|y(x)>|0>, and by linearity it does
so on any superposition of inputs. A function y(x) that the circuit computes is
deterministic by construction.

What the gate set leaves out: measurement of a whole register followed by a
phase fixup, the erasure of Berry et al. (arXiv:1902.02134, appendix C) that
`spikes/erasure.py` checks. Here every intermediate value must be uncomputed
by gates. `lookup_with_erasure` builds the published lookup that uses it, for
comparison only.

Ranked figures: ANDs, AND depth (the rule of `spikes/lookup_pilot.py`: an AND
puts its three qubits one layer past the latest of them, a CNOT or AND_UNC
brings its qubits to the latest of theirs) and ancillas (qubits beyond the
input and the output).

Run it to print the circuits of `fieldnotes/2026-12-23-v02-arithmetic-pilot.md`. `strong` runs the comparison its
verdict rests on; `rsqrt` keeps the smaller set of settings that the note's first version used.
"""

import functools
import itertools
import math
import multiprocessing
import pathlib
import sys
import time

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import erasure  # noqa: E402
import lookup_pilot  # noqa: E402

INV = {"AND": "AND_UNC", "AND_UNC": "AND", "X": "X", "CNOT": "CNOT"}
ARITY = {"X": 1, "CNOT": 2, "AND": 3, "AND_UNC": 3}


# ----------------------------------------------------------------------------------------------------------------
# The check


def index_bits(k):
    """Bit i of the input, over all 2^k inputs, as one 2^k-bit integer per bit (least significant bit first)."""
    size, out = 1 << k, []
    for i in range(k):
        h = 1 << i
        pat, width = ((1 << h) - 1) << h, 2 * h
        while width < size:
            pat |= pat << width
            width *= 2
        out.append(pat)
    return out


def unpack(v, size):
    raw = np.frombuffer(v.to_bytes(max(1, (size + 7) // 8), "little"), dtype=np.uint8)
    return np.unpackbits(raw, bitorder="little", count=size)


def run_bits(n, ops, k):
    """The value of every qubit over all 2^k inputs, or an error string."""
    b = index_bits(k) + [0] * (n - k)
    for i, op in enumerate(ops):
        name = op[0]
        qs = op[1:]
        if ARITY.get(name) != len(qs) or len(set(qs)) != len(qs) or not all(
                isinstance(q, int) and 0 <= q < n for q in qs):
            return f"op {i}: malformed {op!r}"
        if name == "X":
            b[qs[0]] = ~b[qs[0]] & ((1 << (1 << k)) - 1)
        elif name == "CNOT":
            b[qs[1]] ^= b[qs[0]]
        elif name == "AND":
            if b[qs[2]]:
                return f"op {i}: AND target {qs[2]} is not clean"
            b[qs[2]] = b[qs[0]] & b[qs[1]]
        else:
            if b[qs[2]] != b[qs[0]] & b[qs[1]]:
                return f"op {i}: qubit {qs[2]} is not {qs[0]} AND {qs[1]}"
            b[qs[2]] = 0
    return b


def check(n, ops, k, out, lo, hi, domain=None):
    """None if the circuit maps every input x to an output in [lo[x], hi[x]] with clean ancillas, else the reason.

    Qubits 0..k-1 hold the input (bit i on qubit i); `out` lists the output qubits, least significant first.
    `lo`, `hi` and `domain` are arrays over the 2^k inputs; outside `domain` any output is accepted.
    """
    b = run_bits(n, ops, k)
    if isinstance(b, str):
        return b
    if b[:k] != index_bits(k):
        return "input changed"
    if any(b[q] for q in range(k, n) if q not in set(out)):
        return "ancilla not returned to 0"
    size = 1 << k
    y = np.zeros(size, dtype=np.int64)
    for i, q in enumerate(out):
        y |= unpack(b[q], size).astype(np.int64) << i
    bad = (y < lo) | (y > hi)
    if domain is not None:
        bad &= domain
    if bad.any():
        x = int(np.flatnonzero(bad)[0])
        return f"wrong output {int(y[x])} at input {x}, accepted [{int(lo[x])}, {int(hi[x])}]"
    return None


def figures(n, ops, k, w):
    """(ANDs, AND depth, ancillas)."""
    return sum(op[0] == "AND" for op in ops), lookup_pilot.and_depth(ops, n), n - k - w


# ----------------------------------------------------------------------------------------------------------------
# Building blocks. Registers are lists of qubits, least significant bit first.


class Circuit:
    """Ops on k input qubits (0..k-1), then w output qubits (k..k+w-1), then ancillas drawn from a free list."""

    def __init__(self, k, w):
        self.k, self.n, self.ops, self.free = k, k + w, [], []
        self.inp, self.out = list(range(k)), list(range(k, k + w))

    def alloc(self, m):
        got = [self.free.pop() for _ in range(min(m, len(self.free)))]
        new = m - len(got)
        got += list(range(self.n, self.n + new))
        self.n += new
        return got

    def release(self, qs):
        self.free.extend(reversed(qs))

    def g(self, *op):
        self.ops.append(op)


def reverse(ops):
    """The inverse: reversed order, AND and AND_UNC swapped. Valid whenever `ops` passes the check."""
    return [(INV[op[0]], *op[1:]) for op in reversed(ops)]


def bennett(c, compute):
    """Run compute(c), which returns a register; copy it to c.out; undo the rest. Costs the ANDs and AND_UNCs of
    compute, since undoing an AND_UNC is an AND."""
    start = len(c.ops)
    res = compute(c)
    fwd = c.ops[start:]
    c.ops += [("CNOT", q, o) for q, o in zip(res, c.out)]
    c.ops += reverse(fwd)


def add(c, a, b):
    """b += a modulo 2^len(b), with Gidney's adder (arXiv:1709.06648). len(b) - 1 ANDs and as many AND_UNCs.

    `a` may be shorter than `b`; its missing high bits read as 0.
    """
    m, n = len(b), len(a)
    assert n <= m
    if n == 0:
        return
    if m == 1:
        c.g("CNOT", a[0], b[0])
        return
    car = c.alloc(m - 1)
    C = [None] + car  # C[i]: carry into bit i
    for i in range(m - 1):
        if i == 0:
            c.g("AND", a[0], b[0], C[1])
        elif i < n:
            c.ops += [("CNOT", C[i], a[i]), ("CNOT", C[i], b[i]), ("AND", a[i], b[i], C[i + 1]),
                      ("CNOT", C[i], C[i + 1])]
        else:
            c.g("AND", b[i], C[i], C[i + 1])
    c.g("CNOT", C[m - 1], b[m - 1])
    if m - 1 < n:
        c.g("CNOT", a[m - 1], b[m - 1])
    for i in reversed(range(m - 1)):
        if i == 0:
            c.ops += [("AND_UNC", a[0], b[0], C[1]), ("CNOT", a[0], b[0])]
        elif i < n:
            c.ops += [("CNOT", C[i], C[i + 1]), ("AND_UNC", a[i], b[i], C[i + 1]), ("CNOT", C[i], a[i]),
                      ("CNOT", a[i], b[i])]
        else:
            c.ops += [("AND_UNC", b[i], C[i], C[i + 1]), ("CNOT", C[i], b[i])]
    c.release(car)


def sub(c, a, b):
    """b -= a modulo 2^len(b): ~(~b + a)."""
    c.ops += [("X", q) for q in b]
    add(c, a, b)
    c.ops += [("X", q) for q in b]


def add_keep(c, a, b):
    """b += a modulo 2^len(b), keeping every carry: len(b) - 1 ANDs and no AND_UNC, so it costs half as much as
    `add` inside `bennett`, for len(b) - 1 more garbage qubits. `a` is left modified (garbage too)."""
    m, n = len(b), len(a)
    assert n <= m
    if n == 0:
        return
    if m == 1:
        c.g("CNOT", a[0], b[0])
        return
    C = [None] + c.alloc(m - 1)
    for i in range(m - 1):
        if i == 0:
            c.ops += [("AND", a[0], b[0], C[1]), ("CNOT", a[0], b[0])]
        elif i < n:
            c.ops += [("CNOT", C[i], a[i]), ("CNOT", C[i], b[i]), ("AND", a[i], b[i], C[i + 1]),
                      ("CNOT", C[i], C[i + 1]), ("CNOT", a[i], b[i]), ("CNOT", C[i], b[i])]
        else:
            c.ops += [("AND", b[i], C[i], C[i + 1]), ("CNOT", C[i], b[i])]
    c.g("CNOT", C[m - 1], b[m - 1])
    if m - 1 < n:
        c.g("CNOT", a[m - 1], b[m - 1])


def add_out(c, a, b, out, lo):
    """out[j] ^= bit lo + j of a + b, for a no longer than b; missing high bits read as 0. lo + len(out) - 1 ANDs.

    Gidney's adder with the sum copied out before the carries are cleared (the out-of-place form is in
    arXiv:1709.06648 too). As the last step after a computation that is then undone, its ANDs are paid once.
    """
    top, n = lo + len(out) - 1, len(a)
    assert 0 < n <= len(b) and top <= len(b)
    C = [None] + c.alloc(top)
    fwd = [("AND", a[0], b[0], C[1])]
    for i in range(1, top):
        if i < n:
            fwd += [("CNOT", C[i], a[i]), ("CNOT", C[i], b[i]), ("AND", a[i], b[i], C[i + 1]),
                    ("CNOT", C[i], C[i + 1])]
        else:
            fwd.append(("AND", b[i], C[i], C[i + 1]))
    c.ops += fwd
    for j, o in enumerate(out):  # below the top, C[i] was added to both a[i] and b[i], so it cancels
        i = lo + j
        c.ops += [("CNOT", q[i], o) for q, m in ((a, n), (b, len(b)), (C, top + 1)) if 0 <= i < m and q[i] is not None]
    c.ops += reverse(fwd)
    c.release(C[1:])


def mul(c, a, b, drop=0, p=None, keep=False):
    """p = a * b out of place, schoolbook: one controlled addition of b per bit of a.

    Leaves out every partial product a_i b_j with i + j < drop. Returns p, whose qubit q has weight 2^(q + drop).
    `p`, if given, is the clean register to use.
    """
    la, lb = len(a), len(b)
    top = la + lb
    p = c.alloc(top - drop) if p is None else p
    first = True
    for i in range(la):
        js = [j for j in range(lb) if i + j >= drop]
        if not js:
            continue
        if first:
            c.ops += [("AND", a[i], b[j], p[i + j - drop]) for j in js]
            first = False
            continue
        t = c.alloc(len(js))
        c.ops += [("AND", a[i], b[j], q) for j, q in zip(js, t)]
        window = p[i + js[0] - drop:min(i + lb + 1, top) - drop]  # the sum so far is below 2^(i + lb + 1)
        if keep:
            add_keep(c, t, window)
            continue
        add(c, t, window)
        c.ops += [("AND_UNC", a[i], b[j], q) for j, q in zip(js, t)]
        c.release(t)
    return p


def square(c, a, drop=0, p=None):
    """p = a^2 out of place: the diagonal bits by CNOT, then one controlled addition of a[i+1:] per bit a_i."""
    n = len(a)
    p = c.alloc(2 * n - drop) if p is None else p
    c.ops += [("CNOT", a[i], p[2 * i - drop]) for i in range(n) if 2 * i >= drop]
    for i in range(n - 1):
        js = [j for j in range(i + 1, n) if i + j + 1 >= drop]
        if not js:
            continue
        t = c.alloc(len(js))
        c.ops += [("AND", a[i], a[j], q) for j, q in zip(js, t)]
        add(c, t, p[i + js[0] + 1 - drop:])
        c.ops += [("AND_UNC", a[i], a[j], q) for j, q in zip(js, t)]
        c.release(t)
    return p


def square_tight(c, a, p=None):
    """p = a^2 out of place, with the diagonal folded into the rows: row i adds a_i (2^2i + sum_j>i a_j 2^(i+j+1)).

    Rows 0..i sum to a_lo (2a - a_lo) < 2^(n+i+2), with a_lo the low i+1 bits of a, so row i needs an adder only up
    to bit n + i + 1, and row 0 goes straight into the clean p.
    """
    n = len(a)
    p = c.alloc(2 * n) if p is None else p
    c.g("CNOT", a[0], p[0])
    c.ops += [("AND", a[0], a[j], p[j + 1]) for j in range(1, n)]
    for i in range(1, n):
        t = c.alloc(n - i - 1)
        c.ops += [("AND", a[i], a[j], q) for j, q in zip(range(i + 1, n), t)]
        z = c.alloc(1)  # the word's bit 2i + 1 is 0
        x = c.alloc(1)
        c.g("CNOT", a[i], x[0])  # bit 2i is a_i itself
        add(c, x + z + t, p[2 * i:min(n + i + 2, 2 * n)])
        c.g("CNOT", a[i], x[0])
        c.ops += [("AND_UNC", a[i], a[j], q) for j, q in zip(range(i + 1, n), t)]
        c.release(x + z + t)
    return p


def add_sparse(c, a, b):
    """`add` for an addend with holes: a[i] = None reads as 0 and takes no qubit. a[0] must be a qubit."""
    m = len(b)
    a, C = list(a) + [None] * (m - len(a)), [None] + c.alloc(m - 1)
    c.g("AND", a[0], b[0], C[1])
    for i in range(1, m - 1):
        if a[i] is None:
            c.g("AND", b[i], C[i], C[i + 1])
        else:
            c.ops += [("CNOT", C[i], a[i]), ("CNOT", C[i], b[i]), ("AND", a[i], b[i], C[i + 1]),
                      ("CNOT", C[i], C[i + 1])]
    c.ops += [("CNOT", q, b[m - 1]) for q in (C[m - 1], a[m - 1]) if q is not None]
    for i in reversed(range(1, m - 1)):
        if a[i] is None:
            c.ops += [("AND_UNC", b[i], C[i], C[i + 1]), ("CNOT", C[i], b[i])]
        else:
            c.ops += [("CNOT", C[i], C[i + 1]), ("AND_UNC", a[i], b[i], C[i + 1]), ("CNOT", C[i], a[i]),
                      ("CNOT", a[i], b[i])]
    c.ops += [("AND_UNC", a[0], b[0], C[1]), ("CNOT", a[0], b[0])]
    c.release(C[1:])


def wallace(c, a, b=None, drop=0, keep=False):
    """p = a * b (or a^2 if b is None) out of place by a column-compression tree, leaving garbage behind.

    Partial products by AND, then full adders (one AND each: the carry is the majority) until every column holds
    at most two bits, rows of the two-row sum then added by `add`. Every gate up to that adder leaves its inputs
    as garbage, so the caller must undo it (see `bennett`).
    """
    n = len(a)
    width = 2 * n - drop if b is None else n + len(b) - drop
    cols = [[] for _ in range(width + 1)]
    if b is None:
        for i in range(n):
            if 2 * i >= drop:
                cols[2 * i - drop].append(a[i])
            for j in range(i + 1, n):
                if i + j + 1 >= drop:
                    t = c.alloc(1)[0]
                    c.g("AND", a[i], a[j], t)
                    cols[i + j + 1 - drop].append(t)
    else:
        for i in range(n):
            for j in range(len(b)):
                if i + j >= drop:
                    t = c.alloc(1)[0]
                    c.g("AND", a[i], b[j], t)
                    cols[i + j - drop].append(t)
    while max(len(col) for col in cols) > 2:
        new = [[] for _ in cols]
        for w, col in enumerate(cols):
            col = list(col)
            while len(col) >= 3:
                x, y, z = col.pop(), col.pop(), col.pop()
                carry = c.alloc(1)[0]
                # carry = MAJ(x, y, z) = (x ^ y)(x ^ z) ^ x; sum ends on z
                c.ops += [("CNOT", x, y), ("CNOT", x, z), ("AND", y, z, carry), ("CNOT", x, carry),
                          ("CNOT", y, z), ("CNOT", x, z)]
                new[w].append(z)
                if w + 1 < len(cols):
                    new[w + 1].append(carry)
            new[w] += col
        cols = new
    row_a, row_b = [], c.alloc(width)
    for w in range(width):
        col = cols[w]
        if col:
            c.g("CNOT", col[0], row_b[w])
        if len(col) == 2:
            row_a.append(col[1])
        else:
            t = c.alloc(1)
            row_a += t
    # row_b += row_a; zero placeholders in row_a are clean qubits
    (add_keep if keep else add)(c, row_a, row_b)
    return row_b


def unary_prefix(c, index, leaves, leaf, keep=False):
    """leaf(ctl, j) for each prefix leaves[j] of the index (most significant bit first), with ctl = 1 exactly when
    the index starts with that prefix. The prefixes must form a complete prefix code over the inputs that matter;
    a subtree with no leaf is skipped. Costs one AND per internal node below the root, as in Babbush et al.
    (arXiv:1805.03662). With keep, no node is uncomputed: two garbage qubits per node and no AND_UNC, which halves
    the cost inside `bennett`."""
    ids = {p: j for j, p in enumerate(leaves)}
    work = c.alloc(max(0, max(len(p) for p in leaves) - 1))
    prefixes = {p[:i] for p in leaves for i in range(1, len(p) + 1)}

    def has(prefix):
        return prefix in prefixes

    def node_keep(ctl, prefix):
        if prefix in ids:
            c.ops += leaf(ctl, ids[prefix])
            return
        b = index[len(prefix)]
        t0, t1 = c.alloc(2)
        c.ops += [("X", b), ("AND", ctl, b, t0), ("X", b), ("CNOT", ctl, t1), ("CNOT", t0, t1)]
        if has(prefix + (0,)):
            node_keep(t0, prefix + (0,))
        if has(prefix + (1,)):
            node_keep(t1, prefix + (1,))

    def node(ctl, prefix):
        if keep:
            return node_keep(ctl, prefix)
        if prefix in ids:
            c.ops += leaf(ctl, ids[prefix])
            return
        b, t = index[len(prefix)], work[len(prefix) - 1]
        zero, one = has(prefix + (0,)), has(prefix + (1,))
        c.ops += [("X", b), ("AND", ctl, b, t), ("X", b)]
        if zero:
            node(t, prefix + (0,))
        if one:
            c.g("CNOT", ctl, t)
            node(t, prefix + (1,))
            c.g("AND_UNC", ctl, b, t)
        else:
            c.ops += [("X", b), ("AND_UNC", ctl, b, t), ("X", b)]

    b0 = index[0]
    if has((0,)):
        c.g("X", b0)
        if (0,) in ids:
            c.ops += leaf(b0, ids[(0,)])
        else:
            node(b0, (0,))
        c.g("X", b0)
    if has((1,)):
        if (1,) in ids:
            c.ops += leaf(b0, ids[(1,)])
        else:
            node(b0, (1,))
    c.release(work)


def unary_split(c, index, leaves, leaf, fan=1):
    """`unary_prefix` with every node kept, at one garbage qubit per node: t = ctl AND NOT b, then ctl ^= t leaves
    ctl AND b in the parent's own qubit.

    Not new: it is the binary-to-unary map of Berry et al. (arXiv:1902.02134, figures 8 to 10, and `erasure.unary`)
    on a prefix tree. `fan` copies of each index bit, by CNOT, let that many nodes of a level run at once.
    """
    ids = {p: j for j, p in enumerate(leaves)}
    prefixes = {p[:i] for p in leaves for i in range(1, len(p) + 1)}
    levels = {}
    for p in sorted(prefixes - set(ids)):
        levels.setdefault(len(p), []).append(p)
    bit = {}
    for level, nodes in levels.items():
        m = max(1, min(fan, len(nodes)))
        copies = [index[level]] + c.alloc(m - 1)
        c.ops += [("CNOT", index[level], q) for q in copies[1:]]
        bit.update({p: copies[i * m // len(nodes)] for i, p in enumerate(nodes)})

    def node(ctl, prefix):
        if prefix in ids:
            c.ops += leaf(ctl, ids[prefix])
            return
        b, t = bit[prefix], c.alloc(1)[0]
        c.ops += [("X", b), ("AND", ctl, b, t), ("X", b), ("CNOT", t, ctl)]
        for q, child in ((t, prefix + (0,)), (ctl, prefix + (1,))):
            if child in prefixes:
                node(q, child)
    r1, r0 = c.alloc(2)
    c.ops += [("CNOT", index[0], r1), ("CNOT", index[0], r0), ("X", r0)]
    for q, child in ((r0, (0,)), (r1, (1,))):
        if child in prefixes:
            node(q, child)


def load(c, index, words, w, s=0, leaves=None, keep=False, fan=0):
    """A w-qubit register holding words[j] when the index (most significant bit first) reads j, plus garbage.

    s = 0: unary iteration straight into the register. s > 0: SelectSwap (Low, Kliuchnikov, Schaeffer,
    arXiv:1812.00954): load blocks of 2^s words, then swap the wanted one to the front, every swap of a level at
    once. `leaves`, with s = 0 only, gives prefixes of different lengths in place of every full index value.
    `fan` > 0, with s = 0 only, uses `unary_split` with that many copies of each index bit.
    """
    if s == 0:
        out = c.alloc(w)

        def leaf(ctl, j):
            return [("CNOT", ctl, out[i]) for i in range(w) if words[j] >> i & 1]
        if leaves is None:
            leaves = [tuple(int(ch) for ch in format(j, f"0{len(index)}b")) for j in range(len(words))]
        if fan:
            unary_split(c, index, leaves, leaf, fan)
        else:
            unary_prefix(c, index, leaves, leaf, keep)
        return out
    B, hi, lo = 1 << s, index[:-s], index[-s:]
    regs = [c.alloc(w) for _ in range(B)]
    n_blocks = math.ceil(len(words) / B)

    def block_leaf(ctl, j):
        return [("CNOT", ctl, regs[r][i]) for r in range(B) if j * B + r < len(words)
                for i in range(w) if words[j * B + r] >> i & 1]
    unary_prefix(c, hi, [tuple(int(ch) for ch in format(j, f"0{len(hi)}b")) for j in range(n_blocks)], block_leaf)
    for lev in range(s):
        half = B >> (lev + 1)
        pairs = [(p, q) for r in range(half) for p, q in zip(regs[r], regs[r + half])]
        tmp, ctl = c.alloc(len(pairs)), c.alloc(len(pairs) - 1)
        ctl = [lo[lev]] + ctl  # copies of the control, so the swaps of a level share no qubit
        fan = [("CNOT", lo[lev], q) for q in ctl[1:]]
        c.ops += fan + [("CNOT", p, q) for p, q in pairs]
        c.ops += [("AND", x, q, t) for (p, q), t, x in zip(pairs, tmp, ctl)]
        c.ops += [("CNOT", t, p) for (p, q), t in zip(pairs, tmp)]
        c.ops += [("AND_UNC", x, q, t) for (p, q), t, x in zip(pairs, tmp, ctl)]
        c.ops += [("CNOT", p, q) for p, q in pairs] + fan
        c.release(ctl[1:])
        c.release(tmp)
    return regs[0]


# ----------------------------------------------------------------------------------------------------------------
# Primitive 1: 1/sqrt(x) at 16 bits
#
# Input: X, 16 bits, x = X / 2^14, domain 2^14 < X < 2^16, so 1 < x < 4: at x = 1 the exact value 1 would not fit.
# Output: Y, 16 bits, y = Y / 2^16, accepted when |Y - 2^23 / sqrt(X)| <= 1, which is |y - 1/sqrt(x)| <= 2^-16.
# Every circuit first takes the complement Xc = 2^16 - 1 - X (X gates), so the domain is 0 <= Xc < 49152 and
# Xc's low bits are 1 - (low bits of x) within a segment: every polynomial below has nonnegative coefficients.

K = 16
WOUT = 16
N_DOMAIN = 49152


def rsqrt_spec(tol=1):
    """(lo, hi, domain) over the 2^16 inputs."""
    X = np.arange(1 << K)
    with np.errstate(divide="ignore"):
        exact = 2.0 ** 23 / np.sqrt(np.maximum(X, 1))
    return np.ceil(exact - tol).astype(np.int64), np.floor(exact + tol).astype(np.int64), X > 1 << 14


def rsqrt_table(tol=1):
    """The word for each Xc < 49152: the exact value rounded, clipped into the 16-bit output."""
    Xc = np.arange(N_DOMAIN)
    return [int(v) for v in np.minimum(np.round(2.0 ** 23 / np.sqrt((1 << K) - 1 - Xc)), (1 << WOUT) - 1)]


def complement(c):
    c.ops += [("X", q) for q in c.inp]


def rsqrt_lookup(s=0):
    """The plain table: every Xc has its own word. s = 0 is unary iteration, with no undo; s > 0 SelectSwap."""
    c = Circuit(K, WOUT)
    table = rsqrt_table()
    index = c.inp[::-1]
    if s == 0:
        complement(c)
        unary_prefix(c, index, [tuple(int(ch) for ch in format(j, "016b")) for j in range(N_DOMAIN)],
                     lambda ctl, j: [("CNOT", ctl, c.out[i]) for i in range(WOUT) if table[j] >> i & 1])
        complement(c)
    else:
        bennett(c, lambda c: (complement(c), load(c, index, table, WOUT, s))[1])
    return c


def lookup_with_erasure(s, s_erase):
    """For comparison only: the published lookup that erases its leftover words by measurement (outside the gate
    set). Returns (ANDs, AND depth, ancillas) and the exact check's verdict."""
    table = rsqrt_table()
    words = [int(format(v, "016b"), 2) for v in table]  # erasure.lookup puts the most significant bit first
    n, ops = erasure.lookup(words, K, WOUT, s, s_erase)
    verdict = erasure.check(n, ops, K, {}, erasure.register(words, K, WOUT))
    return lookup_pilot.figures(n, ops, K, WOUT), verdict


def _pipeline(v, coeffs, b, drop):
    """Horner's rule in integers, as the circuit computes it: r = c_d; r = trunc(r * v) >> b + c_k."""
    r = coeffs[-1].copy()
    for ck in reversed(coeffs[:-1]):
        kept = np.zeros_like(r)
        for i in range(b):
            lo_j = max(0, drop - i)
            kept += ((v >> i) & 1) * (((r >> lo_j) << lo_j) << i)
        r = (kept >> b) + ck
    return r


SEARCH = {1: 12, 2: 6}  # the joint search's reach, in units of the last place, by degree


def fit_poly(segs, d, F, guard, bits_v, joint=False):
    """Coefficients for each segment, as integers with F fractional bits of y, or None if the tolerance fails.

    segs: list of (start, size) over Xc, with size a power of two at most 2^bits_v; within a segment the
    multiplier reads v = the low bits_v bits of Xc. Least squares on Horner's form, then c0 moved so the
    error of the truncated pipeline sits inside the tolerance.

    joint: instead of rounding each coefficient on its own, try every combination of c1..cd within SEARCH[d] of the
    fit, run the truncated pipeline on each, and keep the one that leaves c0 the most room. Searching over rounded
    coefficients is classical (Brisebarre, Muller, Tisserand, ACM Trans. Math. Softw. 32(2), 2006, for the
    polynomial alone; here the truncated multiplier is in the loop).
    """
    out = []
    for start, size in segs:
        cs = _fit_segment(start, size, d, F, guard, bits_v, joint)
        if cs is None:
            return None
        out.append(list(cs))
    return out


@functools.lru_cache(maxsize=None)
def _fit_segment(start, size, d, F, guard, bits_v, joint):
    unit = 1 << (F - 16)  # one output step, in units of r
    lo_all, hi_all, _ = _spec_once()
    xc = np.arange(start, start + size)
    X = (1 << K) - 1 - xc
    v = xc & ((1 << bits_v) - 1)
    A = np.vander(v / 2.0 ** bits_v, d + 1, increasing=True)
    sol = np.linalg.lstsq(A, 2.0 ** 23 / np.sqrt(X) * unit, rcond=None)[0]
    cs = [int(max(0, round(x))) for x in sol]
    # floor(r / unit) must lie in [lo, hi] and below 2^16: r in [lo * unit, (hi + 1) * unit - 1]
    keep = X > 1 << 14
    r_lo = lo_all[X] * unit
    r_hi = (np.minimum(hi_all[X], (1 << WOUT) - 1) + 1) * unit - 1
    reach = range(-SEARCH[d], SEARCH[d] + 1) if joint else (0,)
    trials = np.array([[cs[0]] + [max(0, x + dx) for x, dx in zip(cs[1:], offsets)]
                       for offsets in itertools.product(reach, repeat=d)], dtype=np.int64)
    # one row per trial, one column per input of the segment; r stays below 2^(F + 2), so 32 bits often do
    small = np.int32 if F + 2 + bits_v < 31 and trials.max() < 1 << (F + 1) else np.int64
    r = _pipeline(v.astype(small), [np.repeat(col[:, None], size, axis=1).astype(small) for col in trials.T], bits_v,
                  bits_v - guard).astype(np.int64)
    smin, smax = (r_lo - r)[:, keep].max(axis=1), (r_hi - r)[:, keep].min(axis=1)
    room = np.where(cs[0] + smin >= 0, smax - smin, -1)
    i = int(room.argmax())
    if room[i] < 0:
        return None
    return (cs[0] + max(-cs[0], int(smin[i] + smax[i]) // 2), *(int(x) for x in trials[i, 1:]))


_spec_once = functools.lru_cache(maxsize=1)(rsqrt_spec)


def adaptive_segments(d, bits_v, F, guard, min_bits=2, joint=False, most=None):
    """Dyadic segments, largest first: a segment of 2^bits_v values of Xc that the fit misses is split in two,
    and so on. The analogue on dyadic segments of the adaptive partition of Häner et al., which places each border
    by binary search. Returns None if some segment of 2^min_bits still misses, or past `most` segments."""
    out, todo = [], [(j << bits_v, 1 << bits_v) for j in range(N_DOMAIN >> bits_v)]
    while todo:
        if most and len(out) + len(todo) > most:
            return None
        start, size = todo.pop(0)
        if fit_poly([(start, size)], d, F, guard, bits_v, joint) is not None:
            out.append((start, size))
        elif size <= 1 << min_bits:
            return None
        else:
            todo[:0] = [(start, size // 2), (start + size // 2, size // 2)]
    return out


def uniform_segments(bits_v):
    return [(j << bits_v, 1 << bits_v) for j in range(N_DOMAIN >> bits_v)]


def octave_segments(bits_fine, bits_coarse):
    """Segments of 2^bits_coarse in 2 <= x < 4 (Xc < 2^15) and of 2^bits_fine in 1 <= x < 2."""
    return ([(j << bits_coarse, 1 << bits_coarse) for j in range((1 << 15) >> bits_coarse)]
            + [((1 << 15) + (j << bits_fine), 1 << bits_fine) for j in range((1 << 14) >> bits_fine)])


@functools.lru_cache(maxsize=16)
def _layout(segs, d, F, guard, bits_v, joint):
    """(register widths, c0 first; the lookup's word for each segment; its bit prefix), or None if the fit misses."""
    coeffs = fit_poly(segs, d, F, guard, bits_v, joint)
    if coeffs is None:
        return None
    drop = bits_v - guard
    # register widths: c_d, then each c_k must hold c_k + (r * v) >> b; take the largest over the domain
    widths = [max(cs[k] for cs in coeffs).bit_length() for k in range(d + 1)]
    v_all = np.arange(N_DOMAIN, dtype=np.int64)
    seg_of = np.zeros(N_DOMAIN, dtype=np.int64)
    for j, (start, size) in enumerate(segs):
        seg_of[start:start + size] = j
    C = np.array(coeffs, dtype=np.int64)[seg_of]
    r = C[:, d].copy()
    for k in reversed(range(d)):
        kept = np.zeros_like(r)
        v = v_all & ((1 << bits_v) - 1)
        for i in range(bits_v):
            lo_j = max(0, drop - i)
            kept += ((v >> i) & 1) * (((r >> lo_j) << lo_j) << i)
        r = (kept >> bits_v) + C[:, k]
        widths[k] = max(widths[k], int(r.max()).bit_length(), widths[k + 1])
    words = [sum(cs[k] << sum(widths[:k]) for k in range(d + 1)) for cs in coeffs]
    leaves = []
    for start, size in segs:
        depth = K - int(math.log2(size))
        leaves.append(tuple(int(ch) for ch in format(start >> (K - depth), f"0{depth}b")))
    return widths, words, leaves


def rsqrt_poly(d, bits_v, F, guard, segs=None, s=0, mult="rows", keep=False, fan=0, out_of_place=False,
               joint=False):
    """Piecewise polynomial (Häner, Roetteler, Svore, arXiv:1805.12445): coefficients looked up by segment,
    Horner's rule with truncated schoolbook multiplications, everything undone after the copy.

    mult: "rows" (schoolbook) or "tree" (`wallace`). keep: no local clean-up anywhere (`add_keep`, kept lookup
    nodes), which halves the ANDs for more ancillas; "lookup" or "arith" keeps the garbage of that part only.
    fan > 0: kept lookup nodes take one qubit each, with that many copies of each index bit (`unary_split`).
    out_of_place: the last addition goes straight into the output (`add_out`), so it is not undone.
    joint: coefficients by the joint search of `fit_poly`; `segs` should then come from the same search.
    Returns (circuit, segments) or None if the fit misses.
    """
    keep_lookup, keep_arith = keep in (True, "lookup"), keep in (True, "arith")
    segs = segs or uniform_segments(bits_v)
    layout = _layout(tuple(segs), d, F, guard, bits_v, joint)
    if layout is None:
        return None
    widths, words, leaves = layout
    drop = bits_v - guard
    c = Circuit(K, WOUT)

    def compute(c):
        complement(c)
        index = c.inp[::-1]
        if s:
            reg = load(c, index[:K - bits_v], words, sum(widths), s)
        else:
            reg = load(c, index, words, sum(widths), leaves=leaves, keep=keep_lookup,
                       fan=fan if keep_lookup else 0)
        regs, at = [], 0
        for wk in widths:
            regs.append(reg[at:at + wk])
            at += wk
        v = c.inp[:bits_v]
        r = regs[d]
        for k in reversed(range(d)):
            p = mul(c, v, r, drop, keep=keep_arith) if mult == "rows" else wallace(c, v, r, drop, keep_arith)
            if k == 0 and out_of_place:
                return p[bits_v - drop:], regs[0]
            (add_keep if keep_arith else add)(c, p[bits_v - drop:], regs[k])
            r = regs[k]
        return r[F - 16:F]
    if out_of_place:
        addends = compute(c)
        fwd = list(c.ops)
        add_out(c, *addends, c.out, F - 16)
        c.ops += reverse(fwd)
    else:
        bennett(c, compute)
    return c, segs


def tune_bias(build, spec, top):
    """The first bias in 0, -1, 1, -2, ... up to +-top whose circuit passes, or (None, last verdict)."""
    verdict = None
    for bias in sorted(range(-top, top + 1), key=lambda b: (abs(b), b)):
        c = build(bias)
        verdict = check(c.n, c.ops, c.k, c.out, *spec)
        if verdict is None:
            return bias, c
    return None, verdict


def haner_intervals(d, budget=0.8):
    """M: intervals of the partition of Häner et al. (arXiv:1805.12445, section IV) for 1 < x < 4: from the left,
    the largest interval (in whole input steps, by binary search) whose degree-d least-squares fit stays within
    `budget` output steps peak to peak. Float only: their label circuit costs 4 M n Toffoli gates (appendix B)."""
    X = np.arange((1 << 14) + 1, 1 << 16)
    f = 2.0 ** 23 / np.sqrt(X)
    M, i = 0, 0
    while i < len(X):
        lo_n, hi_n = 1, len(X) - i
        while lo_n < hi_n:
            m = (lo_n + hi_n + 1) // 2
            u = (X[i:i + m] - X[i]) / max(1, m - 1)
            A = np.vander(u, d + 1)
            err = A @ np.linalg.lstsq(A, f[i:i + m], rcond=None)[0] - f[i:i + m]
            if np.ptp(err) <= budget:
                lo_n = m
            else:
                hi_n = m - 1
        i += lo_n
        M += 1
    return M


def rsqrt_newton(bits_t, F0, F, iters=1, guard=2, store_square=True, s=0, bias=0, keep=False, safety=8):
    """Newton's iteration y <- y + y (1 - x y^2) / 2 from a table guess that never exceeds 1/sqrt(x).

    The guess: y0 = 1/sqrt(x) at the right end of its segment of 2^bits_t values of Xc, rounded down to F0
    bits. With bits_t = 14 the segments are 1 <= x < 2 and 2 <= x < 4 and y0 is a power-of-two-like guess, the
    choice of Häner, Roetteler and Svore (arXiv:1805.12445, appendix C); Jones et al. (arXiv:1204.0567,
    appendix B) and Bhaskar et al. (arXiv:1511.08253) use the same iteration. From below, each step stays below.
    With store_square, the table also holds y0^2, which saves the first squaring.

    Fixed point: y has F fractional bits; e = 1 - x y^2 is the complement of the low F bits of x y^2.
    `bias`, in units of 2^-F, is added in the last step to offset the truncations; every earlier step subtracts
    `safety` units, so that rounding never lifts y above 1/sqrt(x), where e would wrap around.
    """
    segs = uniform_segments(bits_t)
    y0 = []
    for start, size in segs:
        X = (1 << K) - 1 - start  # the right end of the segment in x, where 1/sqrt is smallest
        y0.append(math.floor(2.0 ** F0 * 2 ** 7 / math.sqrt(X)))
    w0 = max(y0).bit_length()
    sq = [v * v for v in y0]  # 2 * F0 fractional bits
    wsq = max(sq).bit_length()
    c = Circuit(K, WOUT)

    def compute(c):
        complement(c)
        index = c.inp[::-1][:K - bits_t]
        words = [a | (b << w0) for a, b in zip(y0, sq)] if store_square else y0
        reg = load(c, index, words, w0 + (wsq if store_square else 0), s, keep=keep)
        complement(c)
        y, yf = reg[:w0], F0  # y holds y with yf fractional bits
        ysq, sqf = (reg[w0:], 2 * F0) if store_square else (None, None)
        for it in range(iters):
            if ysq is None:
                ysq, sqf = square(c, y), 2 * yf
            # t = x * y^2 with x = X / 2^14: keep the bits of weight 2^-(F + guard) and up
            frac = 14 + sqf
            drop = max(0, frac - (F + guard))
            t = mul(c, c.inp, ysq, drop, keep=keep)  # weight of t[q]: 2^(q + drop - frac)
            low = t[:frac - drop]  # fractional bits of t; t < 1 so the integer bits are 0
            e = low[len(low) - F:] if len(low) >= F else low  # top F fractional bits: weight 2^(q - F)
            c.ops += [("X", q) for q in e]  # e = 1 - t - 2^-F
            # y + y e / 2: product has yf + F fractional bits; keep F + 1 of them, shift by one more for the /2
            pd = max(0, yf + F - (F + guard))
            p = mul(c, e, y, pd, keep=keep)
            # p[q] weight 2^(q + pd - yf - F); want a register with F fractional bits holding y + p / 2
            shift = yf + F + 1 - pd - F  # drop this many low bits of p for weight 2^-F after the halving
            ynew = c.alloc(F + 2)
            c.ops += [("CNOT", y[i], ynew[i + F - yf]) for i in range(len(y)) if 0 <= i + F - yf < F + 2]
            b_it = bias if it == iters - 1 else -safety
            if b_it < 0:
                const = c.alloc(F + 2)
                c.ops += [("X", const[i]) for i in range(F + 2) if -b_it >> i & 1]
                sub(c, const, ynew)  # ynew holds the copy of y: subtract before adding the step
            elif b_it:
                free_bits = F - yf  # the copy of y left these low bits of ynew at 0
                if b_it < 1 << free_bits:
                    c.ops += [("X", ynew[i]) for i in range(free_bits) if b_it >> i & 1]
                else:
                    const = c.alloc(F + 2)
                    c.ops += [("X", const[i]) for i in range(F + 2) if b_it >> i & 1]
                    (add_keep if keep else add)(c, const, ynew)
            (add_keep if keep else add)(c, p[shift:] if shift >= 0 else p, ynew)
            y, yf, ysq = ynew, F, None
            c.ops += [("X", q) for q in e]
        return y[yf - 16:yf]
    bennett(c, compute)
    return c


# ----------------------------------------------------------------------------------------------------------------
# Primitive 2: n-bit multiplication and squaring, exact


def product_spec(n, squaring):
    k = n if squaring else 2 * n
    x = np.arange(1 << k, dtype=np.int64)
    want = x * x if squaring else (x & ((1 << n) - 1)) * (x >> n)
    return k, want


def mult_schoolbook(n):
    """a * b with one controlled addition per bit of a (the add-and-shift multiplier of Muñoz-Coreas and Thapliyal,
    arXiv:1706.05113, with Gidney's adder): out of place, no undo needed."""
    c = Circuit(2 * n, 2 * n)
    mul(c, c.inp[:n], c.inp[n:], p=c.out)
    return c


def mult_wallace(n, squaring=False):
    """A column-compression (Wallace) tree, then one adder, undone after the copy."""
    c = Circuit(n if squaring else 2 * n, 2 * n)
    a, b = c.inp[:n], (None if squaring else c.inp[n:])
    bennett(c, lambda c: wallace(c, a, b))
    return c


def mult_karatsuba(n, base=None):
    """One level of Karatsuba (as in Gidney, arXiv:1904.07356, and Parent, Roetteler, Mosca, arXiv:1706.03419):
    a b = P0 + (P1 - P0 - P2) 2^h + P2 2^2h with P0 = a0 b0, P2 = a1 b1, P1 = (a0 + a1)(b0 + b1).
    The products are schoolbook and are undone after they are added into the output."""
    h = n // 2
    c = Circuit(2 * n, 2 * n)
    a, b = c.inp[:n], c.inp[n:]
    start = len(c.ops)
    p0 = mul(c, a[:h], b[:h])
    p2 = mul(c, a[h:], b[h:])
    sa, sb = c.alloc(n - h + 1), c.alloc(n - h + 1)
    c.ops += [("CNOT", q, t) for q, t in zip(a[h:], sa)] + [("CNOT", q, t) for q, t in zip(b[h:], sb)]
    add(c, a[:h], sa)
    add(c, b[:h], sb)
    p1 = mul(c, sa, sb)
    fwd = c.ops[start:]
    out = c.out
    c.ops += [("CNOT", q, o) for q, o in zip(p0, out[:2 * h])]
    c.ops += [("CNOT", q, o) for q, o in zip(p2, out[2 * h:])]
    add(c, p1[:len(out) - h], out[h:])
    sub(c, p0, out[h:])
    sub(c, p2, out[h:])
    c.ops += reverse(fwd)
    return c


def square_schoolbook(n):
    c = Circuit(n, 2 * n)
    square(c, c.inp, p=c.out)
    return c


def square_rows_tight(n):
    c = Circuit(n, 2 * n)
    square_tight(c, c.inp, p=c.out)
    return c


def square_plan(n, fold):
    """The rows of `square_inner`: a list of (low column, top column, {column: bit} placed, {column: bit} added).

    a^2 is the sum of a_i 2^2i and a_i a_j 2^(i+j+1) for i < j. A bit is a pair (i, j), or (i, i) for a_i. With
    fold, a_i 2^2i + a_(i-1) a_i 2^2i becomes (a_i AND NOT a_(i-1)) 2^2i + a_(i-1) a_i 2^(2i+1), one AND for both, as
    classical squarers do; these bits, one per column, are the last row. Column k then needs floor((bits + carries
    in) / 2) carries out, and the rows are the windows that give each column exactly that many. Every carry out of a
    row lands on an output bit that is still 0, so no row leaves garbage.
    """
    pool = {k: [] for k in range(2, 2 * n)}
    for i in range(n):
        for j in range(i + (2 if fold else 1), n):
            pool[i + j + 1].append((i, j))
        if i and not fold:
            pool[2 * i].append((i, i))
    last = {2 * i + b: (i, i) if b == 0 else (i - 1, i) for i in range(1, n) for b in (0, 1)} if fold else {}
    out = [0, 0]  # carries out of each column
    for k in range(2, 2 * n - 1):
        out.append((len(pool[k]) + (k in last) + out[-1]) // 2)
    out.append(0)
    lows = [k for k in range(2, 2 * n) if out[k] > out[k - 1]]
    tops = [k for k in range(2, 2 * n) if out[k] < out[k - 1]]
    rows, used = [], set()
    for r, (low, top) in enumerate(zip(lows[::-1] if fold else lows, tops)):  # fold: narrow rows first
        final = fold and r == len(lows) - 1
        placed = {k: pool[k].pop() for k in range(low, top) if k not in used and pool[k]}
        if final:
            placed.update({k: last[k] for k in range(2, low)})
            added = {k: last[k] for k in range(low, top + 1)}
        else:
            added = {k: pool[k].pop() for k in range(low, top) if pool[k]}
        used |= set(range(low, top + 1))
        rows.append((low, top, placed, added))
    assert not any(pool.values())
    return rows


def square_inner(n, fold=True, wide=False):
    """a^2 out of place with no garbage and every AND paid once, by the rows of `square_plan`.

    fold=False is our reading of Cho, Lee and Seo (Quantum Inf. Process. 24:35, 2025, figure 10): for even n, n/2
    adders of n - 1 ANDs each, shifted by two columns; n^2 - n ANDs in all, at any n. fold=True saves one or two
    more. wide computes every product in one AND layer, from CNOT copies of the input, and holds them all, as they
    do; otherwise each row's products are computed for its addition and cleared after it.
    """
    c = Circuit(n, 2 * n)
    x, out = c.inp, c.out
    c.g("CNOT", x[0], out[0])
    rows, product = square_plan(n, fold), {}

    def is_folded(r):
        return fold and r == len(rows) - 1

    def split(r):
        """The products of row r: those written straight onto the output, and those that need an ancilla."""
        low, _, placed, added = rows[r]
        if is_folded(r):  # its placed bits below `low` are copied from the folded row
            return ([(b, out[k]) for k, b in placed.items() if k >= low and b[0] != b[1]],
                    [(i - 1, i) for i in range(1, n)])
        return [(b, out[k]) for k, b in placed.items() if b[0] != b[1]], [b for b in added.values() if b[0] != b[1]]

    def compute(which):
        onto, beside = [], []
        for r in which:
            o, b = split(r)
            onto, beside = onto + o, beside + b
        product.update(zip(beside, c.alloc(len(beside))))
        pairs = onto + [(b, product[b]) for b in beside]
        if wide:
            copies = [[q] + c.alloc(n - 2) for q in x]  # bit i is in n - 1 products
            fan = [("CNOT", qs[0], q) for qs in copies for q in qs[1:]]
            turn = [iter(qs) for qs in copies]
            c.ops += fan + [("AND", next(turn[i]), next(turn[j]), q) for (i, j), q in pairs] + fan
            for qs in copies:
                c.release(qs[1:])
        else:
            c.ops += [("AND", x[i], x[j], q) for (i, j), q in pairs]
        return beside

    def clear(beside):
        c.ops += [("AND_UNC", x[i], x[j], product[i, j]) for i, j in reversed(beside)]
        c.release([product[b] for b in beside])

    def bit(b):
        return x[b[0]] if b[0] == b[1] else product[b]
    held = compute(range(len(rows))) if wide else []
    for r, (low, top, placed, added) in enumerate(rows):
        beside = [] if wide else compute([r])
        # folded: x_i becomes x_i AND NOT x_(i-1) in place, until the row is added
        folds = [("CNOT", product[i - 1, i], x[i]) for i in range(1, n)] if is_folded(r) else []
        c.ops += folds
        c.ops += [("CNOT", bit(b), out[k]) for k, b in placed.items() if b[0] == b[1] or (is_folded(r) and k < low)]
        add_sparse(c, [bit(added[k]) if k in added else None for k in range(low, top + 1)], out[low:top + 1])
        c.ops += folds
        clear(beside)
    clear(held)
    return c


def square_lookup(n, s=0):
    c = Circuit(n, 2 * n)
    table = [j * j for j in range(1 << n)]
    if s == 0:
        unary_prefix(c, c.inp[::-1], [tuple(int(ch) for ch in format(j, f"0{n}b")) for j in range(1 << n)],
                     lambda ctl, j: [("CNOT", ctl, c.out[i]) for i in range(2 * n) if table[j] >> i & 1])
    else:
        bennett(c, lambda c: load(c, c.inp[::-1], table, 2 * n, s))
    return c


# ----------------------------------------------------------------------------------------------------------------
# Driver


def frontier(rows):
    return lookup_pilot.frontier(rows)


def measure(label, c, spec_args, w):
    """Check one circuit and return (ANDs, AND depth, ancillas, label, verdict, seconds)."""
    t0 = time.perf_counter()
    verdict = check(c.n, c.ops, c.k, c.out, *spec_args) or "pass"
    dt = time.perf_counter() - t0
    a, dep, anc = figures(c.n, c.ops, c.k, w)
    print(f"  {label}: ANDs {a}, AND depth {dep}, ancillas {anc}, ops {len(c.ops)}: {verdict} ({dt:.1f} s)",
          flush=True)
    return (a, dep, anc, label, verdict, dt)


def improvements(new, published, margin=0.05):
    """The points of `new` that no published point comes within `margin` of on every axis at once: a point counts
    as beating the published circuits only if each published point is worse by more than the margin somewhere."""
    good = [p for p in published if p[4] == "pass"]
    return [t for t in new if t[4] == "pass" and not any(
        all(p[i] <= (1 + margin) * t[i] for i in range(3)) for p in good)]


def report(rows):
    good = [r for r in rows if r[4] == "pass"]
    print("  frontier (ANDs, AND depth, ancillas):")
    for r in sorted(frontier(good)):
        print(f"    {r[0]}, {r[1]}, {r[2]}  {r[3]}")


def haner_poly_toffolis(d, n=16):
    """A lower bound on the Toffoli count of Häner et al.'s piecewise polynomial (arXiv:1805.12445, appendix B),
    compute only: T_poly(n, d, p) + d T_extra(M) + 4 M n at p = 0, where every p term is nonnegative. n = 16 is the
    input width, below what their fixed point needs."""
    M = haner_intervals(d)
    t_poly = 1.5 * n * n * d + 3.5 * n * d - d
    t_extra = 2 * M * (4 * math.ceil(math.log2(M)) - 8) if M > 1 else 0
    return M, round(t_poly + d * max(0, t_extra) + 4 * M * n)


def haner_newton_toffolis(n, m):
    """Häner et al.'s count for m Newton steps at width n (appendix C), compute only, at p = 0."""
    return round(3 * n * n + 5 * n + m * (7.5 * n * n + 11.5 * n - 2))


def _poly_configs():
    """(degree, multiplier bits, segments label, segments builder)."""
    out = []
    for d, uniform, adaptive in [(1, (6, 7), (8, 9)), (2, (9, 10, 11), (11, 12)), (3, (11, 12, 13), (13, 14))]:
        out += [(d, b, "uniform", lambda F, g, b=b: uniform_segments(b)) for b in uniform]
        out += [(d, b, "adaptive", lambda F, g, b=b, d=d: adaptive_segments(d, b, F, g)) for b in adaptive]
    return out


def run_rsqrt():
    spec = rsqrt_spec()
    rows = []
    print("1/sqrt(x): 16-bit input X, x = X / 2^14 on 1 < x < 4; 16-bit output Y, |Y - 2^23 / sqrt(X)| <= 1")
    rows.append(measure("lookup, unary iteration", rsqrt_lookup(0), spec, WOUT))
    for s in (3, 4, 5, 6, 7):
        rows.append(measure(f"lookup, SelectSwap s={s}", rsqrt_lookup(s), spec, WOUT))
    for bits_t, F0, F, iters in [(14, 8, 20, 4), (7, 10, 20, 1), (6, 10, 20, 1), (5, 11, 21, 1)]:
        for store, keep in [(False, False), (True, False), (True, True)]:
            bias, c = tune_bias(lambda b: rsqrt_newton(bits_t, F0, F, iters, store_square=store, bias=b,
                                                       keep=keep), spec, 24)
            label = (f"Newton, {N_DOMAIN >> bits_t} guesses, {iters} step(s), F0={F0} F={F}, y0^2 stored={store}, "
                     f"keep={keep}, bias={bias}")
            if bias is None:
                print(f"  {label}: no bias passes: {c}")
                continue
            rows.append(measure(label, c, spec, WOUT))
    for d, bits_v, kind, segs_of in _poly_configs():
        for F, guard in [(20, 2), (20, 3), (21, 3), (22, 3)]:
            segs = segs_of(F, guard)
            if segs is not None and fit_poly(segs, d, F, guard, bits_v) is not None:
                break
        else:
            print(f"  piecewise polynomial d={d}, {kind} segments up to 2^{bits_v}: misses the tolerance")
            continue
        for mult in ("rows", "tree"):
            for keep in (False, "lookup", "arith", True):
                c, segs = rsqrt_poly(d, bits_v, F, guard, segs=segs, mult=mult, keep=keep)
                label = (f"piecewise polynomial d={d}, {len(segs)} {kind} segments up to 2^{bits_v}, F={F} "
                         f"guard={guard}, {mult}, keep={keep}")
                rows.append(measure(label, c, spec, WOUT))
    report(rows)
    published = [r for r in rows if ", tree," not in r[3]]
    print("  published constructions only (everything but the tree multipliers):")
    report(published)
    new = improvements([r for r in rows if ", tree," in r[3]], published)
    print(f"  tree-multiplier points with no published point within 5% on every axis: {len(new)}")
    for r in new:
        print(f"    {r[0]}, {r[1]}, {r[2]}  {r[3]}")
    print("  published counts, compute only, Toffoli gates (lower bounds at p = 0, n = 16):")
    for d in (1, 2, 3):
        M, t = haner_poly_toffolis(d)
        print(f"    Häner et al. piecewise polynomial d={d}: M = {M} intervals, at least {t}")
    print(f"    Häner et al. Newton, 4 steps at n = 20: {haner_newton_toffolis(20, 4)}")
    for s, se in [(6, 7)]:
        t0 = time.perf_counter()
        (a, dep, anc), verdict = lookup_with_erasure(s, se)
        print(f"  outside the gate set: lookup with measured erasure s={s} s_erase={se}: ANDs {a}, "
              f"AND depth {dep}, ancillas {anc}: {verdict or 'pass'} ({time.perf_counter() - t0:.0f} s)")
    return rows


STRONG_MOST = 400  # segments: each costs an AND or two, so more only buys the last few ancillas
STRONG_GRID = [(1, 8), (1, 9), (1, 10), (2, 9), (2, 10), (2, 11), (2, 12)]  # (degree, multiplier bits)


def strong_job(job):
    """Every circuit of the strengthened sweep for one (degree, multiplier bits, F, guard, joint). Figures only: the
    caller checks the ones it quotes. Rows are (ANDs, AND depth, ancillas, label, arguments). The segments are
    adaptive, which gives the uniform ones wherever those fit."""
    d, bits_v, F, guard, joint = job
    segs = adaptive_segments(d, bits_v, F, guard, joint=joint, most=STRONG_MOST)
    if segs is None:
        return []
    rows = []
    for mult, arith, fan in itertools.product(("rows", "tree"), (True, False), (0, 1, 2, 4, 8, 16)):
        keep = {(True, True): True, (True, False): "lookup", (False, True): "arith", (False, False): False}[
            fan > 0, arith]
        args = dict(d=d, bits_v=bits_v, F=F, guard=guard, segs=segs, mult=mult, keep=keep, fan=fan, out_of_place=True,
                    joint=joint)
        c, _ = rsqrt_poly(**args)
        label = (f"d={d}, {len(segs)} segments up to 2^{bits_v}, F={F} guard={guard}, {mult}, keep={keep}, "
                 f"fan={fan}, joint={joint}")
        rows.append((*figures(c.n, c.ops, c.k, WOUT), label, args))
    return rows


def wins(new, old, bar=0.05):
    """Pairs (p, q): p in `new` is no worse than q in `old` on any axis and better by at least `bar` on one, and no
    point of `old` comes within `bar` of p on every axis at once. q is the closest such point."""
    out = []
    for p in new:
        if any(all(q[i] <= (1 + bar) * p[i] for i in range(3)) for q in old):
            continue
        beaten = [q for q in old if all(p[i] <= q[i] for i in range(3))
                  and any(p[i] <= (1 - bar) * q[i] for i in range(3))]
        if beaten:
            out.append((p, min(beaten, key=lambda q: max(1 - p[i] / q[i] for i in range(3)))))
    return out


def run_strong(workers=4):
    """The strengthened baseline (one-qubit nodes, index fan-out, out-of-place last addition, either multiplier, the
    whole grid of F and guard) with coefficients rounded one by one, against the same grid with the joint search."""
    jobs = [(*g, F, guard, joint) for joint in (False, True) for g in STRONG_GRID for F in (16, 17, 18, 19)
            for guard in range(5)]
    rows = {False: [], True: []}
    with multiprocessing.Pool(workers) as pool:
        for part in pool.imap_unordered(strong_job, jobs):
            for r in part:
                rows[r[4]["joint"]].append(r)
    fronts = {}
    for joint, all_rows in rows.items():
        fronts[joint] = sorted({r[:3]: r for r in frontier(all_rows)}.values(), key=lambda r: r[:3])
        print(f"joint={joint}: {len(all_rows)} circuits, {len(fronts[joint])} points on the frontier, each checked:")
        for a, dep, anc, label, args in fronts[joint]:
            c, _ = rsqrt_poly(**args)
            print(f"  {a}, {dep}, {anc}  {label}: {check(c.n, c.ops, c.k, c.out, *_spec_once()) or 'pass'}",
                  flush=True)
    print("joint-search points no worse than a baseline point and 5% better on an axis, with none within 5%:")
    for p, q in wins(fronts[True], fronts[False]):
        print(f"  {p[:3]} against {q[:3]}")
    return fronts


def run_products(n):
    rows = []
    k, want = product_spec(n, False)
    print(f"{n}-bit multiplication, 2n-bit exact product")
    for label, build in [("schoolbook", mult_schoolbook), ("Wallace tree", mult_wallace),
                         ("Karatsuba, one level", mult_karatsuba)]:
        rows.append(measure(label, build(n), (want, want), 2 * n))
    report(rows)
    rows2 = []
    k, want = product_spec(n, True)
    print(f"{n}-bit squaring")
    for label, build in [("schoolbook squaring", lambda: square_schoolbook(n)),
                         ("squaring, diagonal folded and tight windows", lambda: square_rows_tight(n)),
                         ("Cho, Lee and Seo's rows, products held", lambda: square_inner(n, False, True)),
                         ("Cho, Lee and Seo's rows, products cleared per row", lambda: square_inner(n, False)),
                         ("folded rows, products held", lambda: square_inner(n, True, True)),
                         ("folded rows, products cleared per row", lambda: square_inner(n)),
                         ("Wallace squaring", lambda: mult_wallace(n, True)),
                         ("multiplication by a copy, schoolbook", lambda: square_by_copy(n)),
                         ("lookup, unary iteration", lambda: square_lookup(n, 0)),
                         ("lookup, SelectSwap s=2", lambda: square_lookup(n, 2)),
                         ("lookup, SelectSwap s=3", lambda: square_lookup(n, 3))]:
        rows2.append(measure(label, build(), (want, want), 2 * n))
    report(rows2)
    return rows, rows2


def square_by_copy(n):
    """a^2 as a * a with the multiplier above, on a CNOT copy of a."""
    c = Circuit(n, 2 * n)
    cp = c.alloc(n)
    c.ops += [("CNOT", a, b) for a, b in zip(c.inp, cp)]
    mul(c, c.inp, cp, p=c.out)
    c.ops += [("CNOT", a, b) for a, b in zip(c.inp, cp)]
    return c


def worst_case_timing(k, n_ops, n_qubits, seed=0):
    """Seconds for `check` on a circuit of n_ops ops over n_qubits qubits, every op an AND, AND_UNC or CNOT on
    qubits that hold data, at 2^k inputs. The circuit passes, so every op runs."""
    rng = np.random.default_rng(seed)
    ops, half = [], (n_qubits - k) // 2
    # fill qubits with data first, then pairs of AND and AND_UNC on the data
    data = list(range(k, k + half))
    ops += [("CNOT", int(rng.integers(k)), q) for q in data]
    while len(ops) < n_ops // 2:
        a, b, x, y = (int(v) for v in rng.choice(half, 4, replace=False) + k)
        t = int(rng.integers(k + half, n_qubits))
        ops += [("AND", a, b, t), ("CNOT", t, x), ("CNOT", t, y), ("AND_UNC", a, b, t)]
    # uncompute the data: undo every op in reverse
    ops += reverse(ops)
    size = 1 << k
    t0 = time.perf_counter()
    verdict = check(n_qubits, ops, k, [], np.zeros(size, np.int64), np.zeros(size, np.int64))
    return time.perf_counter() - t0, len(ops), verdict


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("rsqrt", "all"):
        run_rsqrt()
    if which in ("strong", "all"):
        run_strong()
    if which in ("products", "all"):
        for n in (8, 10, 12):
            run_products(n)
    if which in ("timing", "all"):
        for k, n_ops, n_qubits in [(16, 1_000_000, 4096), (16, 2_000_000, 4096), (24, 20_000, 400)]:
            dt, m, verdict = worst_case_timing(k, n_ops, n_qubits)
            print(f"timing: 2^{k} inputs, {m} ops on {n_qubits} qubits: {dt:.1f} s, {verdict or 'pass'}")
