"""Pilot for a lookup board: is there room to improve on the published lookup?

The board would rank AND count, AND depth and ancillas for |j>|0> -> |j>|d_j>,
with every work qubit cleared. This file builds two kinds of circuit and checks
each one exactly with `erasure.check`:

- published: the lookup of `erasure.lookup` (Berry et al., arXiv:1902.02134),
  over block sizes 2^s for the load and 2^s_erase for the fixup, and with
  s = 0 the plain unary iteration of `oracles.qrom_unary`;
- parallel: the same lookup with the load split over 2^p parts that run at the
  same time, each on its own copy of the index bits and its own block registers,
  and with every controlled swap of a level run at once. The parts' leftover
  blocks are erased by the same measured erasure, so they cost no extra AND.

AND depth (a convention for this pilot, not the board's): every qubit carries
a layer counter. An AND puts its three qubits at one more than their largest
counter. A Clifford gate, and a measured AND_UNC, brings its qubits to their
largest counter. A measurement outcome is ready at its qubit's counter, and a
conditioned Z or CZ waits for every outcome it names. The depth is the largest
counter. Ancillas are the qubits beyond the index and the output.

Run it to print every circuit at a small table and at 101,475 words of 32 bits.
"""

import math
import pathlib
import sys
import time

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import erasure  # noqa: E402
import oracles  # noqa: E402


def and_depth(ops, n):
    """AND depth under the convention in the module docstring."""
    t = [0] * n
    outcome = []
    for op in ops:
        name = op[0]
        if name == "AND":
            v = max(t[op[1]], t[op[2]], t[op[3]]) + 1
            t[op[1]] = t[op[2]] = t[op[3]] = v
        elif name in ("CNOT", "CZ", "AND_UNC"):
            v = max(t[q] for q in op[1:])
            for q in op[1:]:
                t[q] = v
        elif name == "MX":
            outcome.append(t[op[1]])
        elif name in ("Z_IF", "CZ_IF"):
            mask, qs = op[-1], op[1:-1]
            raw = np.frombuffer(mask.to_bytes(max(1, (len(outcome) + 7) // 8), "little"), dtype=np.uint8)
            on = np.flatnonzero(np.unpackbits(raw, bitorder="little", count=len(outcome)))
            v = max(t[q] for q in qs)
            if len(on):
                v = max(v, int(np.asarray(outcome)[on].max()))
            for q in qs:
                t[q] = v
        elif name not in ("X", "Z"):
            raise ValueError(f"no depth rule for {name}")
    return max(t)


def figures(n, ops, k, w):
    """(ANDs, AND depth, ancillas)."""
    return erasure.ands(ops), and_depth(ops, n), n - k - w


def published_formula(d, w, s, s_erase):
    """ANDs from the paper's formulas with clean ancillas: load and swap, then erase the leftover words."""
    B, Be = 1 << s, 1 << s_erase
    return math.ceil(d / B) + w * (B - 1) + (math.ceil(d / Be) + Be if s else 0)


def _controlled_unary(ctrl, bits, work, n_items, leaf, first=0):
    """leaf(c, first + j) with c = 1 exactly when ctrl = 1 and `bits` read j < n_items. len(bits) clean work qubits."""
    ops = []

    def node(c, level, start):
        if level == len(bits):
            ops.extend(leaf(c, first + start))
            return
        half = 1 << (len(bits) - level - 1)
        b, t = bits[level], work[level]
        ops.extend([("X", b), ("AND", c, b, t), ("X", b)])
        node(t, level + 1, start)
        ops.append(("CNOT", c, t))
        if start + half < n_items:
            node(t, level + 1, start + half)
        ops.append(("AND_UNC", c, b, t))

    node(ctrl, 0, 0)
    return ops


def _bits(v, w):
    """Word v as one bit per register qubit, qubit i holding bit w - 1 - i."""
    return int(format(v, f"0{w}b")[::-1], 2)


def parallel_lookup(data, k, w, s, p, s_erase):
    """The lookup with its load over 2^p parallel parts and all swaps of a level at once. Returns (n, ops).

    Layout: k index, w output (word 0 of copy 0), then the other registers.
    Needs 1 <= p <= k - s - 1, so that each part iterates over at least one bit.
    """
    B, h, P = 1 << s, k - s, 1 << p
    assert 1 <= p <= h - 1
    lo, top, rest = list(range(h, k)), list(range(p)), list(range(p, h))
    n_blocks = math.ceil(len(data) / B)
    per_part = 1 << (h - p)
    parts = [q for q in range(P) if q * per_part < n_blocks]
    nxt = k

    def take(m):
        nonlocal nxt
        out = list(range(nxt, nxt + m))
        nxt += m
        return out

    copies = {q: [take(w) for _ in range(B)] for q in parts}  # copy 0, word 0 is the output
    idx = {q: (rest if q == 0 else take(len(rest))) for q in parts}
    work = {q: take(len(rest)) for q in parts}
    onehot = take(P)
    pairs_max = (B >> 1) * w
    tmp, ctl = take(pairs_max), take(pairs_max)
    # Qubits that are clean again before the erasure, which reuses them.
    pool = [x for q in parts if q for x in idx[q]] + [x for q in parts for x in work[q]] + onehot + tmp + ctl
    need = (1 << s_erase) + k - s_erase - 1
    if len(pool) < need:
        pool += take(need - len(pool))
    n = nxt

    ops = [("CNOT", a, b) for q in parts if q for a, b in zip(rest, idx[q])]  # each part reads its own index bits
    encode, decode = erasure.unary(top, onehot)
    ops += encode
    for q in parts:
        regs, items = copies[q], min(per_part, n_blocks - q * per_part)

        def leaf(c, j, regs=regs):
            return [("CNOT", c, regs[r][i]) for r in range(B) if j * B + r < len(data)
                    for i in range(w) if data[j * B + r] >> (w - 1 - i) & 1]
        ops += _controlled_unary(onehot[q], idx[q], work[q], items, leaf, first=q * per_part)
    ops += decode
    for q in parts:
        if q:
            ops += [("CNOT", a, b) for a, b in zip(rest, idx[q])]
            ops += [("CNOT", x, y) for r in range(B) for x, y in zip(copies[q][r], copies[0][r])]
    words = copies[0]
    for lev in range(s):
        half = B >> (lev + 1)
        pairs = [(x, y) for r in range(half) for x, y in zip(words[r], words[r + half])]
        c_used = ctl[:len(pairs)]
        ops += [("CNOT", lo[lev], c) for c in c_used]
        ops += [("CNOT", x, y) for x, y in pairs]
        ops += [("AND", c, y, tm) for (x, y), c, tm in zip(pairs, c_used, tmp)]
        ops += [("CNOT", tm, x) for (x, y), tm in zip(pairs, tmp)]
        ops += [("AND_UNC", c, y, tm) for (x, y), c, tm in zip(pairs, c_used, tmp)]
        ops += [("CNOT", x, y) for x, y in pairs]
        ops += [("CNOT", lo[lev], c) for c in c_used]

    # What is left for each index j: words 1.. of copy 0 after the swaps, and, if j's part q is not 0, copy q's block.
    others = [q for q in parts if q]
    junk_qubits = [x for r in range(1, B) for x in words[r]] + [x for q in others for r in range(B) for x in copies[q][r]]
    offset = {q: (B - 1) * w + i * B * w for i, q in enumerate(others)}
    junk = []
    for j in range(n_blocks * B):
        start = j - j % B
        block = [data[x] if x < len(data) else 0 for x in range(start, start + B)]
        loaded = list(block)
        for lev in range(s):
            half = B >> (lev + 1)
            if j >> (s - 1 - lev) & 1:
                block[:2 * half] = block[half:2 * half] + block[:half]
        v = sum(_bits(x, w) << (r * w) for r, x in enumerate(block[1:]))
        q = (j >> s) // per_part
        if q:
            v |= sum(_bits(x, w) << (r * w) for r, x in enumerate(loaded)) << offset[q]
        junk.append(v)
    ops += erasure.erase(junk_qubits, junk, k, s_erase, pool)
    return n, ops


def frontier(points):
    """The points whose first three entries no other point matches or beats on all three."""
    return [a for a in points
            if not any(b[:3] != a[:3] and all(y <= x for x, y in zip(a[:3], b[:3])) for b in points)]


def run(data, k, w, published_grid, parallel_grid):
    """Build and check every circuit. Returns a list of (ands, depth, ancillas, label, verdict)."""
    builds = ([(f"published s={s} s_erase={se}", lambda s=s, se=se: (oracles.qrom_unary(data, k, w) if s == 0
                                                        else erasure.lookup(data, k, w, s, se)))
               for s, se in published_grid]
              + [(f"parallel s={s} p={p} s_erase={se}", lambda s=s, p=p, se=se: parallel_lookup(data, k, w, s, p, se))
                 for s, p, se in parallel_grid])
    out = []
    for label, build in builds:
        t0 = time.perf_counter()
        n, ops = build()
        verdict = erasure.check(n, ops, k, {}, erasure.register(data, k, w)) or "pass"
        a, dep, anc = figures(n, ops, k, w)
        out.append((a, dep, anc, label, verdict))
        print(f"  {label}: ANDs {a}, AND depth {dep}, ancillas {anc}: {verdict} ({time.perf_counter() - t0:.0f} s)",
              flush=True)
    return out


def report(rows, d, w):
    good = [r for r in rows if r[4] == "pass"]
    s = min(range(1, 12), key=lambda s: math.ceil(d / (1 << s)) + w * ((1 << s) - 1))
    se = min(range(1, 12), key=lambda s: math.ceil(d / (1 << s)) + (1 << s))
    print(f"  fewest ANDs checked: {min(r[0] for r in good)}; the paper's formulas at the best powers of two: "
          f"{published_formula(d, w, s, se)}; with block sizes free to be any real number: "
          f"{2 * math.sqrt(d * w) + 2 * math.sqrt(d) - w:.0f}")
    print("  frontier (ANDs, AND depth, ancillas):")
    for r in sorted(frontier(good)):
        print(f"    {r[0]}, {r[1]}, {r[2]}  {r[3]}")


if __name__ == "__main__":
    rng = np.random.default_rng(55)
    small = [int(x) for x in rng.integers(0, 1 << 8, 1000)]
    print("table of 1,000 words of 8 bits, 10 index bits")
    rows = run(small, 10, 8, [(0, 0)] + [(s, se) for s in range(1, 5) for se in range(2, 7)],
               [(s, p, se) for s in (2, 3) for p in (1, 2, 3, 4) for se in (4, 5)])
    report(rows, 1000, 8)
    rng = np.random.default_rng(55)
    big = [int(x) for x in rng.integers(0, 1 << 32, 101_475)]
    print("table of 101,475 words of 32 bits, 17 index bits")
    rows = run(big, 17, 32, [(0, 0)] + [(s, se) for s in (4, 5, 6, 7) for se in (7, 8, 9)],
               [(5, 2, 8), (5, 4, 8), (6, 2, 8), (6, 4, 8), (6, 6, 9)])
    report(rows, 101_475, 32)
