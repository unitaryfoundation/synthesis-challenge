"""Second function for the arithmetic pilot (issue 205): arcsin(e^(-z/2)) at 16 bits, next to 1/sqrt(x).

Gate set, check and ranked figures are those of `spikes/arith_pilot.py`. This file adds one builder, `build`, for
both functions: a lookup loads the coefficients of a degree 1 or 2 polynomial for a dyadic segment, Horner's rule
evaluates it with truncated products, the last addition goes straight into the output, and the rest is undone.
Every known trick is an option of that builder, so that the baseline and the ideas under test share the same code:

  mult "tree"   all partial products and the constant term in one column-compression tree with one final adder
  mult "rows"   schoolbook rows into a product register, then the constant term
  mult "acc"    schoolbook rows added onto the constant term itself, with no product register
  keep_lookup   keep the lookup's nodes (one qubit and one AND each), or clear them as it goes (two ANDs each once
                everything is undone, few ancillas); a number keeps the nodes of that many index bits only
  keep_arith    the same choice for the adders
  fan           CNOT copies of each index bit, so that many nodes of a level run at once; cleared after use
  share=1 or 2  SelectSwap (Low et al., arXiv:1812.00954) with blocks of 2 or 4 words: the lookup leaves out one or
                two index bits, always the same, and loads the word for 0 and the XORs that turn it into the others
  lanes         how many copies of a SelectSwap control are used at once; 0 is one for every loaded bit if fan > 1
  wide          layers for the partial products of one multiplication, by CNOT copies of its operands; cleared too

The ideas under test:

  mask          the lookup also loads which low input bits lie inside the segment, one AND per bit turns the input
                into the offset inside its segment, and partial products that are 0 on every input are left out
  joint         the joint search over rounded coefficients of the first pilot
  share="siblings"  SelectSwap for two sibling segments of any size: the bit that tells them apart differs from leaf
                to leaf, so the lookup also loads which one it is, one-hot

`independent_check` is a second simulator that shares no code with `arith_pilot.check`, with 40-digit targets.

Run: uv run --frozen --group dev python spikes/arcsin_pilot.py {headline,sweep,refine,lanes,report,timing}
"""

import argparse
import functools
import itertools
import json
import math
import pathlib
import sys
import time

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import arith_pilot as ap  # noqa: E402

K, WOUT = 16, 16  # input and output bits; `set_width` changes the second


def set_width(bits):
    """Give the output another number of bits. The tolerance stays one output step. The sweep and the figures of
    this file are for 16; `spikes/shift_pilot.py` uses fewer."""
    global WOUT
    if bits != WOUT:
        WOUT = bits
        for cached in (spec, fit, plan):
            cached.cache_clear()


# ----------------------------------------------------------------------------------------------------------------
# The two functions. Both decrease in the input X, so every circuit works on Xc = 2^16 - 1 - X, in which they rise.


@functools.lru_cache(maxsize=None)
def spec(name):
    """(exact values, lowest accepted, highest accepted, domain) over the input X, and the size of the Xc domain."""
    X = np.arange(1 << K)
    if name == "asin":
        exact = 2.0 ** (WOUT + 1) / np.pi * np.arcsin(np.exp(-X / 2.0 ** 13))
        domain, size = np.ones(1 << K, dtype=bool), 1 << K
    else:
        exact = 2.0 ** (WOUT + 7) / np.sqrt(np.maximum(X, 1))
        domain, size = X > 1 << 14, ap.N_DOMAIN
    return exact, np.ceil(exact - 1).astype(np.int64), np.floor(exact + 1).astype(np.int64), domain, size


def check(name, c):
    _, lo, hi, domain, _ = spec(name)
    return ap.check(c.n, c.ops, c.k, c.out, lo, hi, domain)


def precise_targets(name, digits=40):
    """The accepted interval of every input, from `mpmath` at `digits` digits; None outside the domain."""
    return _precise_targets(name, digits, WOUT)


@functools.lru_cache(maxsize=None)
def _precise_targets(name, digits, bits):
    import mpmath
    out = []
    with mpmath.workdps(digits):
        for X in range(1 << 16):
            if name == "asin":
                t = 2 ** bits * 2 / mpmath.pi * mpmath.asin(mpmath.exp(-mpmath.mpf(X) / 8192))
            elif X > 1 << 14:
                t = mpmath.mpf(2) ** (bits + 7) / mpmath.sqrt(X)
            else:
                out.append(None)
                continue
            out.append((int(mpmath.ceil(t - 1)), int(mpmath.floor(t + 1))))
    return out


def independent_check(name, n, ops, out):
    """A second simulator: one boolean array per qubit over the inputs, its own depth count, its own targets.
    Returns (ANDs, AND depth, ancillas, inputs with a wrong output); raises if a gate or an ancilla is misused."""
    size = 65536
    value = [np.array([bool(x >> q & 1) for x in range(size)]) if q < 16 else np.zeros(size, bool) for q in range(n)]
    start = [v.copy() for v in value[:16]]
    layer, ands = [0] * n, 0
    for gate, *q in ops:
        if len(set(q)) != len(q):
            raise ValueError("repeated qubit")
        if gate == "X":
            value[q[0]] = np.logical_not(value[q[0]])
            continue
        at = max(layer[i] for i in q)
        if gate == "CNOT":
            value[q[1]] = np.logical_xor(value[q[0]], value[q[1]])
        else:
            both = np.logical_and(value[q[0]], value[q[1]])
            if gate == "AND":
                if value[q[2]].any():
                    raise ValueError("AND onto a target that is not 0")
                value[q[2]] = both
                ands, at = ands + 1, at + 1
            elif gate == "AND_UNC":
                if np.logical_xor(value[q[2]], both).any():
                    raise ValueError("AND_UNC of something else")
                value[q[2]] = np.zeros(size, bool)
            else:
                raise ValueError(gate)
        for i in q:
            layer[i] = at
    if any((value[i] != start[i]).any() for i in range(16)):
        raise ValueError("input changed")
    if any(value[i].any() for i in range(16, n) if i not in out):
        raise ValueError("ancilla not 0")
    y = np.zeros(size, dtype=int)
    for i, q in enumerate(out):
        y += value[q] * 2 ** i
    wrong = sum(t is not None and not t[0] <= v <= t[1] for v, t in zip(y.tolist(), precise_targets(name)))
    return ands, max(layer), n - 16 - len(out), wrong


# ----------------------------------------------------------------------------------------------------------------
# Segments and coefficients


def _kept(v, r, b, drop):
    """The truncated product, before the shift by b: every partial product v_i r_j with i + j >= drop."""
    out = np.zeros(np.broadcast_shapes(v.shape, r.shape), dtype=np.int64)
    for i in range(b):
        low = max(0, drop - i)
        out += ((v >> i) & 1) * (((r >> low) << low) << i)
    return out


@functools.lru_cache(maxsize=None)
def fit(name, start, size, d, F, guard, b, mask, joint, cap):
    """(c0, ..., cd) for one segment of Xc, integers in units of 2^-F, or None if no choice stays in the tolerance.

    The multiplier reads v = the low b bits of Xc, or with `mask` only those that vary in the segment. Least squares,
    then the higher coefficients rounded from the top down, each lower one fitted again after it, and c0 centred in
    what the tolerance leaves. c0 may be negative: the circuit works modulo 2^F. With `joint`, every combination
    within ap.SEARCH[d] units is tried, and the one that leaves c0 the most room wins. `cap`, if not 0, bounds the
    bits of the multiplicand of the last product: a steep segment is then split rather than given a wide slope.
    """
    exact, lo, hi, domain, _ = spec(name)
    unit = 1 << (F - WOUT)
    xc = np.arange(start, start + size)
    X = (1 << K) - 1 - xc
    keep = domain[X]
    v = xc & (min(size, 1 << b) - 1 if mask else (1 << b) - 1)
    r_lo = np.maximum(lo[X], 0) * unit
    r_hi = (np.minimum(hi[X], (1 << WOUT) - 1) + 1) * unit - 1
    f, u = exact[X] * unit, v / 2.0 ** b
    deg = min(d, size - 1)
    reach = ap.SEARCH[d] if joint else 0

    def around(x, k):
        return [0] if k > deg else sorted({max(0, round(x) + e) for e in range(-reach, reach + 1)})

    trials = []
    if d == 1:
        s = np.polyfit(u - u[0], f, 1)[0] if deg else 0
        trials = [(c1,) for c1 in around(s, 1)]
    else:
        q = np.polyfit(u - u[0], f, 2)[0] if deg == 2 else 0
        for c2 in around(q, 2):
            s = np.polyfit(u - u[0], f - c2 * u * u, 1)[0] if deg else 0
            c1s = [round(s) + e for e in range(-reach, reach + 1)] if deg else [0]
            trials += [(c1, c2) for c1 in c1s]
    T = np.array(trials, dtype=np.int64)
    r = np.repeat(T[:, -1:], size, axis=1)
    ok = np.ones(len(T), dtype=bool)
    if d == 2:
        r = (_kept(v[None, :], r, b, b - guard) >> b) + T[:, :1]
        ok &= (r >= 0).all(axis=1)
        r = np.maximum(r, 0)
    if cap:
        ok &= (r < 1 << cap).all(axis=1)
    p = _kept(v[None, :], r, b, b - guard) >> b
    smin, smax = (r_lo - p)[:, keep].max(axis=1), (r_hi - p)[:, keep].min(axis=1)
    room = np.where(ok, smax - smin, -1)
    i = int(room.argmax())
    if room[i] < 0:
        return None
    return (int(smin[i] + smax[i]) // 2, *(int(x) for x in T[i]))


def segments(name, d, F, guard, b, mask, joint, cap=0, most=0):
    """Dyadic segments of at most 2^b values of Xc: one that the fit misses is split in two. None past `most`, which
    is 480 unless given, or 700 when b < 8 already needs 512 for arcsin."""
    most = most or (480 if b >= 8 else 700)
    out, todo = [], [(j << b, 1 << b) for j in reversed(range(spec(name)[4] >> b))]
    while todo:
        if len(out) + len(todo) > most:
            return None
        start, size = todo.pop()
        cs = fit(name, start, size, d, F, guard, b, mask, joint, cap)
        if cs is not None:
            out.append((start, size, cs))
        elif size == 1:
            return None
        else:
            todo += [(start + size // 2, size // 2), (start, size // 2)]
    return out


# ----------------------------------------------------------------------------------------------------------------
# Circuit parts


def xor(c, qs, t):
    c.ops += [("CNOT", q, t) for q in qs]


def with_copies(c, pairs, targets, layers):
    """targets[k] = AND of pairs[k], in about `layers` AND layers by CNOT copies of the controls (0: no copies, in
    as many layers as the busiest control needs). The copies are cleared."""
    uses = {}
    for p in pairs:
        for q in p:
            uses[q] = uses.get(q, 0) + 1
    T = layers or max(uses.values(), default=1)
    lanes = {q: [q] + c.alloc(math.ceil(m / T) - 1) for q, m in uses.items()}
    fan = [("CNOT", q, x) for q, ls in lanes.items() for x in ls[1:]]
    busy, plan = {x: set() for ls in lanes.values() for x in ls}, []
    for (a, b), t in zip(pairs, targets):
        at, x, y = next((at, x, y) for at in itertools.count() for x in lanes[a] if at not in busy[x]
                        for y in lanes[b] if at not in busy[y])
        busy[x].add(at)
        busy[y].add(at)
        plan.append((at, x, y, t))
    c.ops += fan + [("AND", x, y, t) for _, x, y, t in sorted(plan)] + fan
    for ls in lanes.values():
        c.release(ls[1:])


def kept_lookup(c, index, leaves, words, w, fan, levels=K):
    """A w-qubit register with words[j] when the index starts with leaves[j]: one AND and one kept qubit per node,
    as `ap.unary_split`, but level by level, with the copies of each index bit cleared after their level. Below the
    first `levels` index bits the nodes are cleared as they go instead, on work qubits shared by all subtrees."""
    ids = {p: j for j, p in enumerate(leaves)}
    inner = {p[:i] for p in leaves for i in range(1, len(p))}
    r1, r0 = c.alloc(2)
    c.ops += [("CNOT", index[0], r1), ("CNOT", index[0], r0), ("X", r0)]
    ctl = {(0,): r0, (1,): r1}
    depth = max(len(p) for p in leaves)
    for level in range(1, min(levels, depth)):
        nodes = sorted(p for p in inner if len(p) == level)
        if not nodes:
            continue
        b = index[level]
        lanes = [b] + c.alloc(max(1, min(fan, len(nodes))) - 1)
        # a node ANDs with NOT b; the X gates bracket the whole level
        copy = [("CNOT", b, q) for q in lanes[1:]]
        flip = [("X", q) for q in lanes]
        c.ops += copy + flip
        for i, p in enumerate(nodes):
            t = c.alloc(1)[0]
            c.ops += [("AND", ctl[p], lanes[i % len(lanes)], t), ("CNOT", t, ctl[p])]
            ctl[p + (0,)], ctl[p + (1,)] = t, ctl[p]
        c.ops += flip + copy
        c.release(lanes[1:])
    out, work = c.alloc(w), c.alloc(max(0, depth - levels))
    every = inner | set(ids)

    def walk(q, p):
        if p in ids:
            c.ops += [("CNOT", q, out[i]) for i in range(w) if words[ids[p]] >> i & 1]
            return
        b, t = index[len(p)], work[len(p) - levels]
        c.ops += [("X", b), ("AND", q, b, t), ("X", b)]
        if p + (0,) in every:
            walk(t, p + (0,))
        c.g("CNOT", q, t)
        if p + (1,) in every:
            walk(t, p + (1,))
        c.g("AND_UNC", q, b, t)
    for p in sorted(every):
        if p in ctl and (p in ids or len(p) == levels):
            walk(ctl[p], p)
    c.release(work)
    return out


def compress(c, cols, top):
    """Full adders, one AND each, until no column below `top` holds more than two bits; each takes the three bits
    that are ready first. Carries out of the top column are dropped, so the sum is modulo 2^top."""
    when = [0] * c.n
    for op in c.ops:
        if op[0] != "X":
            at = max(when[q] for q in op[1:]) + (op[0] == "AND")
            for q in op[1:]:
                when[q] = at
    ready = {q: when[q] for col in cols.values() for q in col}
    cols = {w: list(col) for w, col in cols.items() if w < top}
    while any(len(col) > 2 for col in cols.values()):
        new = {w: [] for w in cols}
        for w in sorted(cols):
            col = sorted(cols[w], key=lambda q: ready[q])
            while len(col) >= 3:
                x, y, z = col[:3]
                col = col[3:]
                at = max(ready[x], ready[y], ready[z])
                c.ops += [("CNOT", x, y), ("CNOT", x, z)]
                if w + 1 < top:
                    carry = c.alloc(1)[0]
                    c.ops += [("AND", y, z, carry), ("CNOT", x, carry)]
                    at += 1
                    ready[carry] = at
                    new.setdefault(w + 1, []).append(carry)
                    c.ops += [("CNOT", y, z), ("CNOT", x, z)]
                else:  # x, x^y, x^z: their XOR is x^y^z
                    c.ops += [("CNOT", y, z), ("CNOT", x, z)]
                ready[z] = at
                new[w].append(z)
            new[w] += col
        cols = new
    return cols


def ripple(c, cols, top, out=None, lo=0):
    """The sum of at most two bits per column, modulo 2^top. With `out`, its bits from column `lo` go there and the
    carries are cleared; otherwise the carries stay, and the register of the sum's columns 0..top-1 is returned."""
    start, carry, sums = len(c.ops), None, {}
    c.mark = start
    mine = []
    for w in range(min(cols), top):
        bits = list(cols.get(w, [])) + ([carry] if carry is not None else [])
        carry = None
        if w + 1 < top and len(bits) > 1:
            t = c.alloc(1)[0]
            mine.append(t)
            if len(bits) == 2:
                c.g("AND", *bits, t)
            else:
                y, z, x = bits
                c.ops += [("CNOT", x, y), ("CNOT", x, z), ("AND", y, z, t), ("CNOT", x, t)]
            carry = t
        sums[w] = bits  # their XOR is the sum bit, in every case
    if out is not None:
        fwd = c.ops[start:]
        for j, o in enumerate(out):
            xor(c, sums.get(lo + j, []), o)
        c.ops += ap.reverse(fwd)
        c.release(mine)
        return None
    reg = []
    for w in range(top):
        bits = sums.get(w, [])
        if not bits:
            reg += c.alloc(1)
        else:  # onto the bit that is no carry, or else the only one there is
            xor(c, bits[1:], bits[0])
            reg.append(bits[0])
    return reg


def add_window(c, a, b, keep):
    (ap.add_keep if keep else ap.add)(c, a, b[:max(len(a), len(b))])


# ----------------------------------------------------------------------------------------------------------------
# The whole circuit


@functools.lru_cache(maxsize=4)
def plan(name, d, F, guard, b, mask, joint, cap=0, most=0):
    """Everything the circuit needs to know about the fit: register widths, words, masks and needed products."""
    segs = segments(name, d, F, guard, b, mask, joint, cap, most)
    if segs is None:
        return None
    n = spec(name)[4]
    seg_of = np.repeat(np.arange(len(segs)), [size for _, size, _ in segs])
    C = np.array([cs for _, _, cs in segs], dtype=np.int64)
    low = np.array([min(size, 1 << b) - 1 for _, size, _ in segs])
    v = np.arange(n) & (low[seg_of] if mask else (1 << b) - 1)
    r = C[seg_of, d].copy()
    products, partial, regs = {}, {}, {d: int(r.max()).bit_length()}
    for k in reversed(range(d)):
        cut = F if k == 0 else 62
        need, sums, acc = set(), [], np.zeros(n, dtype=np.int64)
        for i in range(b):
            on = np.bitwise_or.reduce(np.where((v >> i) & 1, r, 0))
            js = [j for j in range(regs[k + 1]) if on >> j & 1 and i + j >= b - guard and i + j - b < cut]
            need |= {(i, j) for j in js}
            acc += ((v >> i) & 1) * (r & sum(1 << j for j in js)) << i
            sums.append(int(acc.max()).bit_length() - b)  # columns the rows so far can fill
        products[k], partial[k] = need, sums
        if k:
            r = (acc >> b) + C[seg_of, k]
            regs[k] = int(r.max()).bit_length()
    regs[0] = F
    # which offset bits need the mask: those that would otherwise reach a product they must not
    top = np.where((C[:, 1:] != 0).any(axis=1), low, (1 << b) - 1)
    masked = [i for i in range(b) if mask and (top >> i & 1 == 0).any()]
    fields = []  # (register, bit) of every loaded bit that is 1 in some word
    for k in range(d + 1):
        cs = C[:, k] % (1 << regs[k])
        fields += [(k, j, (cs >> j) & 1) for j in range(regs[k]) if ((cs >> j) & 1).any()]
    fields += [("mask", i, top >> i & 1) for i in masked]
    return dict(segs=segs, regs=regs, products=products, partial=partial, masked=masked, fields=fields)


def prefix(start, size):
    depth = K - size.bit_length() + 1
    return tuple(int(ch) for ch in format(start // size, f"0{depth}b")) if depth else ()


def fold(leaves, levels):
    """The leaves of a lookup that ignores the index bits `levels`, and for each value of those bits a map from the
    new leaves to the old: the coarsest prefix code that refines the old one at every value."""
    maps = []
    for value in itertools.product((0, 1), repeat=len(levels)):
        short = {}
        for l in leaves:
            if all(at >= len(l) or l[at] == x for at, x in zip(levels, value)):
                short[tuple(x for at, x in enumerate(l) if at not in levels)] = l
        maps.append(short)
    every = set().union(*maps)
    inner = {q[:i] for q in every for i in range(len(q))}
    new = sorted(every - inner)
    return new, [{q: next((m[q[:i]] for i in range(len(q) + 1) if q[:i] in m), None) for q in new} for m in maps]


@functools.lru_cache(maxsize=16)
def best_levels(leaves, m):
    """The m index bits whose removal leaves the fewest leaves."""
    return min(itertools.combinations(range(max(map(len, leaves))), m), key=lambda ls: len(fold(leaves, ls)[0]))


def load(c, p, keep, fan, share, lanes=0):
    """The loaded bits, as {(register, bit): qubit}. `share` is described in the module docstring."""
    index, fields = c.inp[::-1], p["fields"]
    w = len(fields)
    leaves = tuple(prefix(start, size) for start, size, _ in p["segs"])
    columns = np.array([f[2] for f in fields])  # one row per field, one column per segment
    of = {l: sum(1 << int(i) for i in np.flatnonzero(columns[:, j])) for j, l in enumerate(leaves)}
    of[None] = 0  # outside the domain
    switches = []  # (what makes the control, difference words by leaf)
    if not share:
        new, words = list(leaves), dict(of)
    elif share == "siblings":
        twins = {l[:-1] for l in leaves if len(l) > 1 and l[-1] == 0 and l[:-1] + (1,) in of}
        new = sorted(twins | {l for l in leaves if l[:-1] not in twins})
        words = {l: of[l + (0,)] if l in twins else of[l] for l in new}
        switches.append(("level", {l: of[l + (0,)] ^ of[l + (1,)] if l in twins else 0 for l in new}))
    else:
        levels = best_levels(leaves, share)
        new, maps = fold(leaves, levels)
        table = [{l: of[m[l]] for l in new} for m in maps]
        words = table[0]
        if share == 1:
            switches.append(((levels[0],), {l: table[0][l] ^ table[1][l] for l in new}))
        else:  # w00 ^ y (w00 ^ w01) ^ x (w00 ^ w10) ^ x y (all four)
            switches += [((levels[1],), {l: table[0][l] ^ table[1][l] for l in new}),
                         ((levels[0],), {l: table[0][l] ^ table[2][l] for l in new}),
                         (levels, {l: table[0][l] ^ table[1][l] ^ table[2][l] ^ table[3][l] for l in new})]
        index = [q for at, q in enumerate(index) if at not in levels]
    full, at, places = dict(words), w, []
    for control, diff in switches:
        used = [i for i in range(w) if any(x >> i & 1 for x in diff.values())]
        for l in new:
            full[l] |= sum(1 << (at + n) for n, i in enumerate(used) if diff[l] >> i & 1)
        places.append((control, used, at))
        at += len(used)
    if share == "siblings":
        depths = sorted({len(l) for l in new if l in twins})
        for l in twins:
            full[l] |= 1 << (at + depths.index(len(l)))
        hot, at = at, at + len(depths)
    if keep:
        reg = kept_lookup(c, index, new, [full[l] for l in new], at, fan, K if keep is True else keep)
    else:
        reg = c.alloc(at)
        ap.unary_prefix(c, index, new, lambda ctl, j: [("CNOT", ctl, reg[i]) for i in range(at)
                                                       if full[new[j]] >> i & 1])
    for control, used, first in places:
        if control == "level":  # the input bit just below the shared prefix, picked by the one-hot level
            parts = c.alloc(len(depths))
            c.ops += [("AND", reg[hot + n], index[depth], t) for n, (depth, t) in enumerate(zip(depths, parts))]
            xor(c, parts[1:], parts[0])
            x = parts[0]
        elif len(control) == 1:
            x = c.inp[::-1][control[0]]
        else:
            x = c.alloc(1)[0]
            c.g("AND", *(c.inp[::-1][level] for level in control), x)
        flips = c.alloc(len(used))
        layers = math.ceil(len(used) / lanes) if lanes else int(fan > 1)  # 0 is one lane, the input bit itself
        start = len(c.ops)
        with_copies(c, [(x, reg[first + n]) for n in range(len(used))], flips, layers)
        ands = c.ops[start:]
        c.ops += [("CNOT", t, reg[i]) for t, i in zip(flips, used)]
        if keep is not True:
            c.ops += ap.reverse(ands)
            c.release(flips)
    return {f[:2]: q for f, q in zip(fields, reg)}


def build(name, d, F, guard, b, mask=False, joint=False, cap=0, share=0, mult="tree",
          keep_lookup=True, keep_arith=True, fan=1, wide=0, most=0, lanes=0):
    """One circuit, or None if the fit needs too many segments (see `segments`). Options: see the module docstring."""
    p = plan(name, d, F, guard, b, mask, joint, cap, most)
    if p is None:
        return None
    c = ap.Circuit(K, WOUT)
    ap.complement(c)
    got = load(c, p, keep_lookup, fan, share, lanes)
    v = list(c.inp[:b])
    if p["masked"]:
        fresh = c.alloc(len(p["masked"]))
        c.ops += [("AND", c.inp[i], got["mask", i], q) for i, q in zip(p["masked"], fresh)]
        for i, q in zip(p["masked"], fresh):
            v[i] = q
    r = {j: got[d, j] for j in range(p["regs"][d]) if (d, j) in got}
    for k in reversed(range(d)):
        top, need = p["regs"][k], p["products"][k]
        need = sorted((i, j) for i, j in need if j in r and i + j - b < top)
        const = {j: got[k, j] for j in range(top) if (k, j) in got}
        out = c.out if k == 0 else None
        lo = F - WOUT
        if mult == "tree":
            t = c.alloc(len(need))
            with_copies(c, [(v[i], r[j]) for i, j in need], t, wide)
            cols = {}
            for (i, j), q in zip(need, t):
                cols.setdefault(i + j - b, []).append(q)
            for j, q in const.items():
                cols.setdefault(j, []).append(q)
            r = ripple(c, compress(c, cols, top), top, out, lo)
        else:
            r = _by_rows(c, v, r, need, const, p["partial"][k], b, guard, top, mult, keep_arith, out, lo)
        if r is not None:
            r = dict(enumerate(r))
    c.ops += ap.reverse(c.ops[:c.mark])  # everything before the last addition, which cleared up after itself
    return c


def _by_rows(c, v, r, need, const, partial, b, guard, top, mult, keep, out, lo):
    """v * r + const modulo 2^top by schoolbook rows. The register's qubit q has column q - guard."""
    rows = {}
    for i, j in need:
        rows.setdefault(i, []).append(j)
    held = [const.get(j) for j in range(top)]
    zeros = iter(c.alloc(sum(q is None for q in held)))
    held = [next(zeros) if q is None else q for q in held]
    acc = c.alloc(guard) + (held if mult == "acc" else c.alloc(max(0, min(max(partial), top))))
    first = mult == "rows"
    last = max(rows)
    for i in sorted(rows):
        js = list(range(min(rows[i]), max(rows[i]) + 1))
        low = i + js[0] - b + guard
        t = None
        wanted = [(v[i], r[j]) if j in rows[i] else None for j in js]
        if first:
            with_copies(c, [pair for pair in wanted if pair],
                        [acc[low + n] for n, pair in enumerate(wanted) if pair], 1)
            first = False
            continue
        t = c.alloc(len(js))
        start = len(c.ops)
        with_copies(c, [pair for pair in wanted if pair], [q for pair, q in zip(wanted, t) if pair], 1)
        ands = c.ops[start:]
        if mult == "acc" and i == last and out is not None:
            c.mark = len(c.ops)
            ap.add_out(c, t, acc[low:], out, lo + guard - low)
            return None
        end = len(acc) if mult == "acc" else min(len(acc), max(partial[i] + guard, low + len(js)))
        add_window(c, t, acc[low:end], keep)
        if not keep:
            c.ops += ap.reverse(ands)
            c.release(t)
    if mult == "acc":
        return acc[guard:]
    if out is not None:
        c.mark = len(c.ops)
        ap.add_out(c, acc[guard:], held, out, lo)
        return None
    add_window(c, acc[guard:], held, keep)
    return held


# ----------------------------------------------------------------------------------------------------------------
# The plain lookup


def words_and_leaves(name):
    """One word for every largest dyadic block of Xc whose accepted intervals share a value."""
    _, lo, hi, domain, size = spec(name)
    X = (1 << K) - 1 - np.arange(1 << K)
    low = np.where(domain[X], np.maximum(lo[X], 0), 0)
    high = np.where(domain[X], np.minimum(hi[X], (1 << WOUT) - 1), 1 << WOUT)
    out, todo = [], [(j << 14, 1 << 14) for j in reversed(range(size >> 14))]
    while todo:
        start, n = todo.pop()
        a, b = int(low[start:start + n].max()), int(high[start:start + n].min())
        if a <= b:
            out.append((prefix(start, n), min((a + b) // 2, (1 << WOUT) - 1)))
        else:
            todo += [(start + n // 2, n // 2), (start, n // 2)]
    return out


def lookup(name, s=0):
    """The function as a table. s = 0: unary iteration straight into the output, one word per block of
    `words_and_leaves`. s > 0: SelectSwap with blocks of 2^s words, undone after the copy."""
    c = ap.Circuit(K, WOUT)
    index = c.inp[::-1]
    if s == 0:
        pairs = words_and_leaves(name)
        ap.complement(c)
        ap.unary_prefix(c, index, [l for l, _ in pairs],
                        lambda ctl, j: [("CNOT", ctl, c.out[i]) for i in range(WOUT) if pairs[j][1] >> i & 1])
        ap.complement(c)
        return c
    exact, _, _, _, size = spec(name)
    table = [int(v) for v in np.minimum(np.round(exact[(1 << K) - 1 - np.arange(size)]), (1 << WOUT) - 1)]
    ap.bennett(c, lambda c: (ap.complement(c), ap.load(c, index, table, WOUT, s))[1])
    return c


# ----------------------------------------------------------------------------------------------------------------
# The sweep

# The first pass builds each setting in five ways; the second rebuilds the settings that came close in every way.
BUILDS = [dict(mult="tree", fan=32), dict(mult="rows", fan=32, keep_arith=False),
          dict(mult="tree", keep_lookup=False), dict(mult="rows", keep_lookup=False, keep_arith=False),
          dict(mult="acc", keep_lookup=False, keep_arith=False)]
REFINED = ([dict(mult="tree", fan=32, wide=1)]
           + [dict(mult=mult, fan=32, keep_lookup=keep, keep_arith=mult == "tree")
              for mult in ("tree", "rows", "acc") for keep in (True, 15, 11, 10, 9, 8, 7, 6, 4, False)])
REFINED += [dict(options, lanes=8) for options in REFINED]  # the third pass
SHARES = (0, 1, 2, "siblings")


def grid(name):
    """Every (name, degree, F, guard, multiplier bits, mask, joint, cap) of the first pass. For arcsin at degree 1 the
    cap also takes the values that allow slopes of up to 2^7, 2^6 and 2^5 output steps per input step.

    The baseline gets the whole grid. The other families leave out what was never within 5% of the baseline's
    frontier: 11 bits without the mask, most of degree 2, and no cap at all."""
    fg = [(16, 1), (16, 2), (16, 3)] + [(F, g) for F in (17, 18, 19) for g in range(4 if F == 17 else 3)]
    slopes = (7, 6, 5) if name == "asin" else ()
    jobs = []
    for mask, joint in itertools.product((False, True), repeat=2):
        plain = not mask and not joint
        for b in (7, 8, 9, 10) + ((11,) if name == "asin" and (mask or plain) else ()):
            jobs += [(name, 1, F, g, b, mask, joint, cap) for F, g in fg
                     for cap in ([0] if plain or not slopes else []) + [x + b + F - 16 for x in slopes]]
        if name == "asin":
            bits = (9, 10, 11) if not joint else (9,)
        else:
            bits = (9, 10, 11) if not mask else ()
        jobs += [(name, 2, F, g, b, mask, joint, 0) for b in bits for F, g in fg if F > 16 and g < 3]
    return jobs


def run_job(job, shares=SHARES, builds=BUILDS, picks=None):
    """The figures of every circuit of one job, as [ANDs, AND depth, ancillas, share, index in `builds`]."""
    if plan(*job) is None:
        return []
    rows = []
    for share, n in picks or itertools.product(shares, range(len(builds))):
        c = build(*job[:7], cap=job[7], share=share, **builds[n])
        rows.append([*ap.figures(c.n, c.ops, K, WOUT), share, n])
    return rows


def near(folder, name, margin=0.05):
    """The (job, share) pairs with a first-pass circuit within `margin` of its own family's frontier on every axis,
    for some family of `FAMILIES`."""
    rows, out = read(folder, name), set()
    for allowed in FAMILIES.values():
        mine = [r for r in rows if allowed(r[3][5], r[3][6], r[4])]
        edge = np.array([p[:3] for p in front(mine)])
        for r in mine:
            if (np.array(r[:3]) <= (1 + margin) * edge).all(axis=1).any():
                out.add((r[3], r[4]))
    return sorted(out, key=str)


def laned(folder, name):
    """What the third pass rebuilds with 8 lanes, as {job: [(share, index of the build)]}: every second-pass circuit
    with SelectSwap that is within 5% of its own family's frontier in ANDs and depth, and 30% in ancillas."""
    rows, out = read(folder / "second", name), {}
    for allowed in FAMILIES.values():
        mine = [r for r in rows if allowed(r[3][5], r[3][6], r[4])]
        edge = np.array([p[:3] for p in front(mine)]) * (1.05, 1.05, 1.3)
        for r in mine:
            if r[4] and (np.array(r[:3]) <= edge).all(axis=1).any():
                out.setdefault(r[3], set()).add((r[4], r[5] + len(REFINED) // 2))
    return {job: sorted(picks, key=str) for job, picks in out.items()}


def file_name(job):
    return "_".join(str(int(x) if isinstance(x, bool) else x) for x in job) + ".json"


PASSES = {"sweep": "", "refine": "second", "lanes": "third"}


def sweep(folder, seconds, part, parts, which="sweep"):
    """Work through one pass for at most `seconds`, one JSON file per job, skipping the ones already there."""
    first, folder = pathlib.Path(folder), pathlib.Path(folder) / PASSES[which]
    folder.mkdir(parents=True, exist_ok=True)
    if which == "sweep":
        todo = {job: {} for job in grid("asin") + grid("rsqrt")}
    elif which == "refine":
        todo = {}
        for name in ("asin", "rsqrt"):
            for job, share in near(first, name):
                todo.setdefault(job, dict(shares=[], builds=REFINED[:len(REFINED) // 2]))["shares"].append(share)
    else:
        todo = {job: dict(picks=picks, builds=REFINED) for name in ("asin", "rsqrt")
                for job, picks in laned(first, name).items()}
    left = [(job, options) for job, options in list(todo.items())[part::parts]
            if not (folder / file_name(job)).exists()]
    t0 = time.time()
    for n, (job, options) in enumerate(left):
        if time.time() - t0 > seconds:
            print(f"part {part}: {len(left) - n} of {len(todo)} jobs left")
            return
        (folder / file_name(job)).write_text(json.dumps(dict(job=job, rows=run_job(job, **options))))
    print(f"part {part}: done, {len(todo)} jobs in all")


# What each family may use. "baseline" has every piece the first pilot counted as published, and SelectSwap. "strict"
# adds the two ideas found published since: the mask, for classical hardware, and the coefficient search.
FAMILIES = {
    "baseline": lambda mask, joint, share: not mask and not joint and share != "siblings",
    "mask": lambda mask, joint, share: not joint and share != "siblings",
    "siblings": lambda mask, joint, share: not mask and not joint,
    "joint": lambda mask, joint, share: not mask and share != "siblings",
    "strict": lambda mask, joint, share: share != "siblings",
    "all": lambda mask, joint, share: True,
}


def read(folder, name):
    """Every circuit of one pass for one function, as (ANDs, AND depth, ancillas, job, share, index of the build)."""
    rows, jobs = [], set(grid(name))
    for path in sorted(pathlib.Path(folder).glob(name + "_*.json")):
        got = json.loads(path.read_text())
        job = tuple(got["job"])
        rows += [(*r[:3], job, r[3], r[4]) for r in got["rows"] if job in jobs]
    return rows


def front(rows):
    """The frontier, one circuit per point, by ANDs."""
    out, lowest = [], []  # (depth, ancillas) of the points so far, which all have at most as many ANDs
    for r in sorted(rows, key=lambda r: r[:3]):
        if not any(d <= r[1] and n <= r[2] for d, n in lowest):
            out.append(r)
            lowest.append(r[1:3])
    return out


def family(rows, which):
    return front([r for r in rows if FAMILIES[which](r[3][5], r[3][6], r[4])])


def rebuild(row):
    _, _, _, job, share, n = row
    return build(*job[:7], cap=job[7], share=share, **REFINED[n])


def label(row):
    (_, d, F, g, b, mask, joint, cap), share, n = row[3:]
    return (f"d={d} F={F} guard={g} bits={b} cap={cap} mask={int(mask)} joint={int(joint)} share={share} "
            + " ".join(f"{k}={v}" for k, v in REFINED[n].items()))


def gain(p, q):
    """The saving of p over q on each axis, in percent."""
    return ", ".join(f"{100 * (1 - p[i] / q[i]):.0f}%" for i in range(3))


def report(folder):
    seen = {name: read(pathlib.Path(folder) / "second", name) + read(pathlib.Path(folder) / "third", name)
            for name in ("asin", "rsqrt")}
    for name, rows in seen.items():
        fronts = {k: family(rows, k) for k in FAMILIES}
        print(f"{name}: {len({r[3] for r in rows})} jobs, {len(rows)} circuits in the second and third pass")
        for k, f in fronts.items():
            print(f"  {k}: {len(f)} frontier points, wins {len(ap.wins(f, fronts['baseline']))} against the baseline, "
                  f"{len(ap.wins(f, fronts['strict']))} against strict; {sum(r[3][1] == 2 for r in f)} of degree 2, "
                  f"{sum(r[3][5] for r in f)} with the mask, {sum(r[4] == 'siblings' for r in f)} with siblings")
        for k in ("baseline", "strict", "all"):
            print(f"  -- {k}")
            for r in fronts[k]:
                print(f"    {r[:3]}  {label(r)}")
        for new, old in [(k, "baseline") for k in FAMILIES if k != "baseline"] + [("all", "strict")]:
            pairs = ap.wins(fronts[new], fronts[old])
            best = sorted(max(1 - p[i] / q[i] for i in range(3)) for p, q in pairs)
            size = [f"{100 * x:.1f}%" for x in (best[0], best[-1], np.median(best))] if best else ["-"] * 3
            print(f"  -- wins of {new} against {old}: {len(pairs)}, the best axis better by {size[0]} to {size[1]}, "
                  f"median {size[2]}")
            for p, q in pairs:
                print(f"    {p[:3]} against {q[:3]}: {gain(p, q)}  {label(p)}")
    first = {name: read(folder, name) for name in seen}  # every setting of the grid, for both functions
    for a, b in (("asin", "rsqrt"), ("rsqrt", "asin")):
        m = moved(first[a], first[b])
        print(f"{a}'s settings on {b}: {sum(x <= 0.05 for x in m)} of {len(m)} frontier points matched within 5%, "
              f"{sum(x <= 0.1 for x in m)} within 10%")


def moved(rows, target):
    """How well one function's settings serve the other: for every frontier point of `target`, the least margin m
    such that some circuit built with a frontier setting of `rows` is within a factor 1 + m of it on every axis.
    A setting is everything but the slope cap, which only arcsin was given. For first-pass circuits."""
    settings = {(*r[3][1:7], r[4], r[5]) for r in family(rows, "all")}
    carried = [r for r in target if (*r[3][1:7], r[4], r[5]) in settings]
    return sorted(min(max(q[i] / p[i] for i in range(3)) - 1 for q in carried) for p in family(target, "all"))


# Every circuit the note quotes: function, options of `build`, (ANDs, AND depth, ancillas).
HEADLINES = [
    # arcsin, baseline
    ("asin", dict(d=1, F=17, guard=2, b=8, cap=15, share=2, fan=32), (455, 40, 581)),
    ("asin", dict(d=1, F=17, guard=3, b=8, cap=16, share=2, fan=32, keep_lookup=11), (578, 79, 482)),
    ("asin", dict(d=1, F=17, guard=2, b=8, cap=15, share=2, mult="rows", fan=32,
                  keep_lookup=9, keep_arith=False, lanes=8), (787, 352, 283)),
    ("asin", dict(d=1, F=17, guard=2, b=7, cap=15, share=2, mult="acc", fan=32,
                  keep_lookup=False, keep_arith=False, lanes=8), (953, 647, 160)),
    ("asin", dict(d=1, F=19, guard=0, b=9, cap=18, share=1, mult="rows", fan=32,
                  keep_lookup=4, keep_arith=False, lanes=8), (967, 684, 142)),
    ("asin", dict(d=1, F=18, guard=2, b=9, cap=17, share=1, mult="rows", fan=32,
                  keep_lookup=4, keep_arith=False), (979, 677, 155)),
    ("asin", dict(d=1, F=17, guard=2, b=7, cap=14, share=1, mult="acc", fan=32,
                  keep_lookup=False, keep_arith=False, lanes=8), (1155, 964, 98)),
    ("asin", dict(d=1, F=18, guard=0, b=7, cap=15, mult="acc", fan=32,
                  keep_lookup=False, keep_arith=False), (1739, 1612, 64)),
    # arcsin, mask
    ("asin", dict(d=1, F=19, guard=1, b=9, mask=True, cap=19, share=1, mult="rows", fan=32,
                  keep_lookup=False, keep_arith=False, lanes=8), (909, 639, 145)),
    ("asin", dict(d=1, F=19, guard=0, b=10, mask=True, cap=20, mult="rows", fan=32,
                  keep_lookup=False, keep_arith=False), (1103, 915, 91)),
    # arcsin, joint
    ("asin", dict(d=1, F=16, guard=3, b=7, joint=True, cap=13, share=2, mult="rows", fan=32,
                  keep_lookup=False, keep_arith=False, lanes=8), (883, 603, 154)),
    # arcsin, strict
    ("asin", dict(d=1, F=18, guard=1, b=9, mask=True, joint=True, cap=18, share=1, fan=32), (452, 39, 542)),
    ("asin", dict(d=1, F=18, guard=1, b=9, mask=True, joint=True, cap=18, share=1, fan=32,
                  keep_lookup=15), (496, 40, 498)),
    ("asin", dict(d=1, F=17, guard=3, b=9, mask=True, joint=True, cap=17, share=1, fan=32,
                  keep_lookup=11), (533, 101, 471)),
    ("asin", dict(d=1, F=17, guard=2, b=9, mask=True, joint=True, cap=16, share=1, mult="rows", fan=32,
                  keep_lookup=9, keep_arith=False, lanes=8), (749, 375, 273)),
    ("asin", dict(d=1, F=18, guard=1, b=9, mask=True, joint=True, cap=18, share=1, mult="rows", fan=32,
                  keep_lookup=False, keep_arith=False, lanes=8), (875, 626, 139)),
    ("asin", dict(d=1, F=19, guard=0, b=10, mask=True, joint=True, cap=20, mult="rows", fan=32,
                  keep_lookup=False, keep_arith=False), (1081, 893, 91)),
    ("asin", dict(d=1, F=17, guard=1, b=7, joint=True, cap=14, mult="acc", fan=32,
                  keep_lookup=False, keep_arith=False), (1693, 1566, 63)),
    # arcsin, all
    ("asin", dict(d=1, F=17, guard=2, b=9, mask=True, joint=True, cap=16, share="siblings", fan=32), (435, 40, 519)),
    ("asin", dict(d=1, F=17, guard=3, b=9, mask=True, joint=True, cap=16, share="siblings", fan=32,
                  keep_lookup=11), (497, 86, 469)),
    ("asin", dict(d=1, F=17, guard=2, b=9, mask=True, joint=True, cap=17, share="siblings", mult="rows", fan=32,
                  keep_lookup=8, keep_arith=False, lanes=8), (709, 357, 261)),
    ("asin", dict(d=1, F=17, guard=2, b=9, mask=True, joint=True, cap=17, share="siblings", mult="rows", fan=32,
                  keep_lookup=False, keep_arith=False, lanes=8), (830, 592, 138)),
    # 1/sqrt(x), baseline
    ("rsqrt", dict(d=1, F=18, guard=1, b=9, share=1, fan=32), (257, 31, 317)),
    ("rsqrt", dict(d=1, F=18, guard=1, b=9, share=1, fan=32, keep_lookup=15), (285, 32, 289)),
    ("rsqrt", dict(d=1, F=18, guard=1, b=9, share=1, fan=32, keep_lookup=6), (317, 94, 257)),
    ("rsqrt", dict(d=1, F=18, guard=2, b=8, share=1, fan=32, keep_lookup=6), (353, 141, 246)),
    ("rsqrt", dict(d=1, F=17, guard=2, b=9, share=1, mult="rows", fan=32,
                   keep_lookup=False, keep_arith=False, lanes=8), (518, 353, 89)),
    ("rsqrt", dict(d=1, F=18, guard=2, b=9, mult="rows", fan=32, keep_lookup=4, keep_arith=False), (597, 451, 81)),
    ("rsqrt", dict(d=1, F=17, guard=2, b=9, mult="rows", fan=32, keep_lookup=False, keep_arith=False), (620, 499, 63)),
    ("rsqrt", dict(d=1, F=17, guard=2, b=8, mult="acc", fan=32, keep_lookup=False, keep_arith=False), (807, 714, 57)),
    # 1/sqrt(x), joint
    ("rsqrt", dict(d=1, F=18, guard=1, b=9, joint=True, share=1, fan=32), (252, 31, 312)),
    ("rsqrt", dict(d=1, F=18, guard=0, b=9, joint=True, share=1, fan=32, keep_lookup=6), (337, 133, 237)),
    ("rsqrt", dict(d=1, F=16, guard=3, b=8, joint=True, share=1, mult="rows", fan=32,
                   keep_lookup=False, keep_arith=False, lanes=8), (539, 402, 80)),
    ("rsqrt", dict(d=1, F=16, guard=3, b=8, joint=True, mult="rows", fan=32,
                   keep_lookup=False, keep_arith=False), (709, 614, 55)),
]


LOOKUPS = [("asin", 0, (18084, 18084, 15)), ("rsqrt", 0, (20604, 20604, 15)),
           ("asin", 6, (4060, 2056, 2047)), ("rsqrt", 6, (3550, 1546, 2047))]


def headline(part=0, parts=1):
    for name, options, want in HEADLINES[part::parts]:
        t0 = time.perf_counter()
        c = build(name, **options)
        verdict, t1 = check(name, c) or "pass", time.perf_counter()
        second = independent_check(name, c.n, c.ops, c.out)
        print(f"{name} {want}, {len(c.ops)} ops: {verdict}; second simulator {second[:3]}, "
              f"{second[3]} wrong outputs ({t1 - t0:.1f} s)", flush=True)
        assert verdict == "pass" and second == (*want, 0) and ap.figures(c.n, c.ops, K, WOUT) == want
    for name, s, want in LOOKUPS[part::parts]:
        c = lookup(name, s)
        verdict = check(name, c) or "pass"
        print(f"{name} as a lookup, blocks of {1 << s} words: {want}: {verdict}", flush=True)
        assert verdict == "pass" and ap.figures(c.n, c.ops, K, WOUT) == want


def timing():
    """Seconds for the check alone, on the plain lookup and on a passing circuit at the proposed caps."""
    c = lookup("asin")
    t0 = time.perf_counter()
    verdict = check("asin", c)
    print(f"plain lookup, {len(c.ops)} ops on {c.n} qubits: {time.perf_counter() - t0:.1f} s, {verdict or 'pass'}")
    dt, m, verdict = ap.worst_case_timing(16, 1_000_000, 4096)
    print(f"{m} ops on 4096 qubits: {dt:.1f} s, {verdict or 'pass'}")


if __name__ == "__main__":
    ps = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ps.add_argument("what", choices=["headline", *PASSES, "report", "timing"])
    ps.add_argument("--folder", default="arcsin-sweep")
    ps.add_argument("--seconds", type=float, default=55)
    ps.add_argument("--part", type=int, default=0)
    ps.add_argument("--parts", type=int, default=1)
    a = ps.parse_args()
    if a.what in PASSES:
        sweep(a.folder, a.seconds, a.part, a.parts, a.what)
    elif a.what == "report":
        report(a.folder)
    else:
        dict(headline=lambda: headline(a.part, a.parts), timing=timing)[a.what]()
