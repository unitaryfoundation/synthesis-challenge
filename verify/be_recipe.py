"""Recipes for block-encoding entries: the verifier builds the circuit from declared data, then counts and checks it.

Trusted code. An entry on a block-encoding task may give, in place of a gate list, a recipe: the name of
a construction this file knows, its integer layout, and its declared data. `build` turns the recipe into
the gate list of `verify/block_encoding.py` (Clifford+T, AND and its inverse, and marks), deterministically,
and that gate list is the circuit. Every figure is counted on it and the block bound is proved on it, by
the same check as for a gate list. Nothing in the recipe is trusted: a wrong table, sign, angle or alpha
gives a circuit whose block is not (H + shift) / alpha, and the check then fails.

This is the model of the certified 100-qubit path (`verify/certified.py`): the entrant declares the
structure, the verifier expands, counts and checks it. It exists for size. A gate list writes every bit of
every lookup table as a CNOT; for FeMoco at 25 angle bits that is of the order of 10^8 lines. A recipe
holds the same tables as packed integers, and the bases as their Givens angles, which is the most compact
form of an orthogonal matrix: about 8.1 MB for FeMoco at 28 basis bits. A recipe may take 16 MiB, twice the
cap of a gate list (the maintainer's decision of 2026-12-26, for the tighter FeMoco task), so up to 57 basis
bits fit there.

TWO REGISTERED CONSTRUCTIONS (`REGISTRY` / `BUILDERS`):

1. `reflected-df-one-orbital-1`: double factorization with the reflection, one orbital rotated at a time,
   in the lean layout with select-swap lookups and no measurement. It is the circuit of
   `spikes/double_factorization.py` (`encode_reflected(..., one_orbital=True, lean=True)`) and of
   `fieldnotes/2026-12-26-block-encoding-model-against-built-circuits.md`, written here from declared data:

     bases     T = 1 + factors orbital bases U_0 (the one-body term) ... U_{T-1}, each as its n(n-1)/2 Givens
               angles at `basis_bits` bits, in the order of `givens` below: angle = 2 pi v / 2^basis_bits.
     outer     the alias table over t: alt (kt bits) and keep (outer coin bits) for each of 2^kt bins.
     inner     for each t, the alias table over the orbital k: alt (ki - 1 bits) and keep (inner coin bits),
               2^(ki - 1) bins each.
     signs     per (t, k): whether the coefficient of n_k in factor t is negative, and whether it is nonzero;
               per t: whether the factor's weight is negative (its sign rides on the first half).
     lookups   the select-swap block bits s and the swap kind ("clean" or "kept") of the three lookups.
     gradient  the Clifford+T word that prepares each qubit of the phase gradient register.

   The angle word of label (t, k) is derived: column k of U_t is rebuilt from the declared angles, and the
   n - 1 Givens angles that turn orbital 0 onto it are quantised to `angle_bits` bits. That derivation uses
   floating point, made deterministic: every cos, sin and atan2 is computed by mpmath (pinned in uv.lock)
   and every other operation is an IEEE double operation in a fixed order, so the same recipe builds the
   same circuit on any machine. Whatever angles come out, the check proves the bound of the circuit built.

2. `pauli-lcu-select-swap-1`: coherent alias-sampled PREPARE + select-swap Clifford SELECT over a packed
   Pauli-string table (`sign`, `pauli_x`, `pauli_z` bits) with no phase-gradient register. Checked via the
   non-staged walk in `block_encoding.check_entry` (trying both `majorana` and `fermion` forms and enforcing
   `max_operations` incrementally).

Other constructions (such as tensor hypercontraction, a whole-basis rotation, measured uncomputation, a spin
swap, or another adder) must be entered as gate lists if they fit, or need a construction of their own here.
Adding one is a trusted change: a builder function, its name in BUILDERS/REGISTRY, its data in the docstring,
and tests that compare its circuits with an independent builder and with the check.
"""

import base64
import binascii
import json
import math
import re

import numpy as np

import block_encoding as be
from block_encoding import Refused, need

MAGIC = "synthesis-block-encoding-recipe 1"
BUILDER = "reflected-df-one-orbital-1"
PAULI_LCU_BUILDER = "pauli-lcu-select-swap-1"
BUILDERS = (BUILDER, PAULI_LCU_BUILDER)
MAX_FILE_BYTES = 16 * 1024 * 1024  # a recipe; a gate list keeps block_encoding.MAX_FILE_BYTES, 8 MiB
INVERSE = {"S": "Sdg", "Sdg": "S", "T": "Tdg", "Tdg": "T", "AND": "AND_UNC", "AND_UNC": "AND",
           "BEGIN": "END", "END": "BEGIN"}  # a COMPARE mark is its own inverse: the second on a coin undoes the first
LETTERS = {"H": "H", "S": "S", "s": "Sdg", "X": "X", "Y": "Y", "Z": "Z", "T": "T", "t": "Tdg"}
SWAP_T = {"clean": 8, "kept": 4}
_CONTEXTS = {}


def _mp(prec):
    """A private mpmath context at `prec` bits, so no other code's precision can change these numbers. Made on first
    use, so that importing this module (as the scope check of the pull-request workflow does) needs no mpmath."""
    got = _CONTEXTS.get(prec)
    if got is None:
        from mpmath.ctx_mp import MPContext
        got = _CONTEXTS[prec] = MPContext()
        got.prec = prec
    return got


def reverse(ops):
    """The exact inverse of a list of operations: reversed, each gate inverted (a FANOUT's CNOTs reversed too)."""
    return [("FANOUT", op[1], op[2][::-1]) if op[0] == "FANOUT" else (INVERSE.get(op[0], op[0]), *op[1:])
            for op in reversed(list(ops))]


# --- deterministic numbers ---

def cos_sin(v, bits):
    """cos and sin of 2 pi v / 2^bits, each the double nearest an 80-bit mpmath value."""
    M = _mp(80)
    t = 2 * M.pi * M.mpf(v) / (1 << bits)
    return float(M.cos(t)), float(M.sin(t))


def quantised_atan2(y, x, b):
    """round(-atan2(y, x) 2^b / (4 pi)) mod 2^b, the integer angle of `spikes/double_factorization.quantise`."""
    M = _mp(80)
    t = M.atan2(M.mpf(y), M.mpf(x))
    return int(M.nint(-t * (1 << b) / (4 * M.pi))) % (1 << b)


def givens_planes(n):
    """The planes (r - 1, r) of a full Givens decomposition, in the order the angles are declared."""
    return [(r - 1, r) for c in range(n - 1) for r in range(n - 1, c, -1)]


# --- the same numbers, fast: vectorised, and equal to the definitions above bit for bit ---
#
# `cos_sin` and `quantised_atan2` define the numbers. At FeMoco size they are called millions of times, at
# 30 to 36 us each in mpmath. The fast versions below compute the same values: they evaluate in a precision
# well above what decides the result, and call the definition itself whenever the result is not decided by
# a wide margin. So they return exactly what the definitions return, on every input.

_MARGIN = 2.0 ** -73   # cos_sin: |float(cos_80) - cos| < 2^-74 (t at 80 bits is off by < 2^-75), the fast value < 2^-96
_DD_TABLES = {}


def _two_sum(a, b):
    s = a + b
    bb = s - a
    return s, (a - (s - bb)) + (b - bb)


def _split(a):
    c = 134217729.0 * a  # 2^27 + 1 (Veltkamp)
    hi = c - (c - a)
    return hi, a - hi


def _dd_mul(xh, xl, yh, yl):
    """(xh + xl)(yh + yl) as a normalised double-double, to about 2^-102 for factors of modulus at most 1."""
    p = xh * yh
    ah, al = _split(xh)
    bh, bl = _split(yh)
    e = ((ah * bh - p) + ah * bl + al * bh) + al * bl
    e = e + (xh * yl + xl * yh)
    s = p + e
    return s, e - (s - p)


def _dd_add(xh, xl, yh, yl):
    s, e = _two_sum(xh, yh)
    e = e + (xl + yl)
    t = s + e
    return t, e - (t - s)


def _dd_table(bits, shift, values):
    """e^(2 pi i u 2^shift / 2^bits) for each u, as double-doubles (cos hi, cos lo, sin hi, sin lo), from mpmath at 120 bits."""
    out = np.empty((len(values), 4))
    for i, u in enumerate(values.tolist()):
        key = (bits, shift, u)
        got = _DD_TABLES.get(key)
        if got is None:
            D = _mp(120)
            t = 2 * D.pi * D.mpf(u << shift) / (1 << bits)
            c, s = D.cos(t), D.sin(t)
            ch, sh = float(c), float(s)
            got = _DD_TABLES[key] = (ch, float(c - ch), sh, float(s - sh))
        out[i] = got
    return out


def _decided(h, l):
    """Whether every number within _MARGIN of h + l rounds to the double h."""
    up = (np.nextafter(h, np.inf) - h) / 2
    down = (h - np.nextafter(h, -np.inf)) / 2
    room = np.where(l >= 0, up - l, down + l)
    return (room > _MARGIN) & (np.abs(h) > 2.0 ** -20)


def cos_sin_many(values, bits):
    """`cos_sin(v, bits)` for every v of an integer array: two float arrays, equal to it element by element.

    The angle is split into chunks of at most 16 bits, each looked up as a double-double from mpmath at 120
    bits, and multiplied out in double-double arithmetic (IEEE operations only, so the same on every
    machine). The product is within 2^-96 of the exact value; `cos_sin` is within 2^-74 of it before its
    final rounding. Where a rounding midpoint lies within 2^-73, or the value is below 2^-20, `cos_sin`
    itself is called.
    """
    v = np.asarray(values, dtype=np.int64)
    ch, cl = np.ones(len(v)), np.zeros(len(v))
    sh, sl = np.zeros(len(v)), np.zeros(len(v))
    for shift in range(0, bits, 16):
        u = (v >> shift) & ((1 << min(16, bits - shift)) - 1)
        keys, inv = np.unique(u, return_inverse=True)
        tab = _dd_table(bits, shift, keys)[inv.ravel()]
        a = _dd_mul(ch, cl, tab[:, 0], tab[:, 1])
        b = _dd_mul(sh, sl, tab[:, 2], tab[:, 3])
        c = _dd_mul(ch, cl, tab[:, 2], tab[:, 3])
        d = _dd_mul(sh, sl, tab[:, 0], tab[:, 1])
        (ch, cl), (sh, sl) = _dd_add(a[0], a[1], -b[0], -b[1]), _dd_add(c[0], c[1], d[0], d[1])
    cos, sin = ch.copy(), sh.copy()
    for i in np.flatnonzero(~(_decided(ch, cl) & _decided(sh, sl))).tolist():
        cos[i], sin[i] = cos_sin(int(v[i]), bits)
    return cos, sin


def quantised_atan2_many(y, x, b):
    """`quantised_atan2(y, x, b)` for arrays of doubles, equal to it element by element.

    In doubles, -atan2 2^b / (4 pi) is within about 2^(b - 52) of the exact value (atan2 within some
    ulps, and two roundings), and `quantised_atan2` at 80 bits within 2^(b - 75). Where the fraction is
    within 2^(b - 40) of one half, or y or x is 0 (so signed zeros never matter), the definition is called.
    """
    y, x = np.asarray(y, dtype=float), np.asarray(x, dtype=float)
    q = -np.arctan2(y, x) * (1 << b) / (4 * math.pi)
    near = np.abs(q - np.floor(q) - 0.5) < 2.0 ** (b - 40)
    out = np.floor(q + 0.5).astype(np.int64) % (1 << b)
    for i in np.flatnonzero(near | (y == 0) | (x == 0)).tolist():
        out.flat[i] = quantised_atan2(float(y.flat[i]), float(x.flat[i]), b)
    return out


def bases_many(values, n, bits, T):
    """`basis` for T bases at once, as a (T, n, n) array equal to it element by element.

    The same IEEE operations in the same order on each element: c a - s b and s a + c b, one rounding each.
    """
    m = n * (n - 1) // 2
    v = np.asarray(values, dtype=np.int64).reshape(T, m)
    cos, sin = cos_sin_many(v.ravel(), bits)
    cos, sin = cos.reshape(T, m), sin.reshape(T, m)
    W = np.broadcast_to(np.eye(n), (T, n, n)).copy()
    for i, (p, r) in reversed(list(enumerate(givens_planes(n)))):
        c, s = cos[:, i, None], sin[:, i, None]
        a, b_ = W[:, p].copy(), W[:, r].copy()
        W[:, p] = c * a - s * b_
        W[:, r] = s * a + c * b_
    return W


def column_angles_many(W, b):
    """`column_angles` of every column of every basis in W (T, n, n): an integer array (T, n columns, n - 1)."""
    U = np.array(W, dtype=float)
    T, n, _ = U.shape
    out = np.empty((T, n, n - 1), dtype=np.int64)
    for j, r in enumerate(range(n - 1, 0, -1)):
        y, x = U[:, r, :], U[:, r - 1, :]
        out[:, :, j] = quantised_atan2_many(y, x, b)
        U[:, r - 1, :] = np.sqrt(y * y + x * x)
        U[:, r, :] = 0.0
    return out


def basis(values, n, bits):
    """The orthogonal matrix of n(n-1)/2 declared angles: W = G_1^T ... G_m^T, as `givens` reduces it.

    givens(U) turns U into a diagonal of signs by G_m ... G_1, so W holds the columns of U up to sign.
    Rows r - 1 and r get [c, -s; s, c], one IEEE operation each, in a fixed order.
    """
    W = np.eye(n)
    for (p, r), v in reversed(list(zip(givens_planes(n), values))):
        c, s = cos_sin(v, bits)
        a, b = W[p].copy(), W[r].copy()
        W[p] = c * a - s * b
        W[r] = s * a + c * b
    return W


def column_angles(u, b):
    """The integer angles, at b bits, of the n - 1 rotations that turn orbital 0 onto the column u.

    As `column_givens` in the spike: for r from n - 1 down to 1, t = atan2(u[r], u[r - 1]), then the
    pair becomes (hypot, 0). The hypot is sqrt(x * x + y * y) in IEEE doubles.
    """
    u = [float(x) for x in u]
    out = []
    for r in range(len(u) - 1, 0, -1):
        out.append(quantised_atan2(u[r], u[r - 1], b))
        u[r - 1], u[r] = math.sqrt(u[r] * u[r] + u[r - 1] * u[r - 1]), 0.0
    return out


# --- the parts of a circuit, as generators so that a large one is never held at once ---

def unary_iteration(index, work, n_items, leaf, forward=True):
    """Babbush et al. (arXiv:1805.03662): leaf(c, j) with c = 1 exactly when the index register reads j.

    forward=False yields the exact inverse, leaf by leaf, without holding the forward list.
    """
    k = len(index)

    def node(c, level, first):
        if level == k:
            ops = leaf(c, first)
            yield from (ops if forward else reverse(ops))
            return
        half = 1 << (k - level - 1)
        b, t = index[level], work[level - 1]
        if forward:
            yield from (("X", b), ("AND", c, b, t), ("X", b))
            yield from node(t, level + 1, first)
            yield ("CNOT", c, t)
            if first + half < n_items:
                yield from node(t, level + 1, first + half)
            yield ("AND_UNC", c, b, t)
        else:
            yield ("AND", c, b, t)
            if first + half < n_items:
                yield from node(t, level + 1, first + half)
            yield ("CNOT", c, t)
            yield from node(t, level + 1, first)
            yield from (("X", b), ("AND_UNC", c, b, t), ("X", b))

    top = index[0]
    if forward:
        yield ("X", top)
        yield from node(top, 1, 0)
        yield ("X", top)
        if n_items > 1 << (k - 1):
            yield from node(top, 1, 1 << (k - 1))
    else:
        if n_items > 1 << (k - 1):
            yield from node(top, 1, 1 << (k - 1))
        yield ("X", top)
        yield from node(top, 1, 0)
        yield ("X", top)


def packed_table(data, w):
    """The words of a table as bytes, most significant bit first: an (items, ceil(w / 8)) uint8 array."""
    L = -(-w // 8)
    return np.frombuffer(b"".join(int(x).to_bytes(L, "big") for x in data), dtype=np.uint8).reshape(len(data), L)


def table_bits(packed, w, rows):
    """The bits of the given rows, bit i of a row being the word's bit w - 1 - i: a (len(rows), w) uint8 array."""
    return np.unpackbits(packed[rows], axis=1)[:, 8 * packed.shape[1] - w:]


def select_swap(hi, lo, words, work, tmp, data, w, kept, forward, packed=None):
    """Select-swap (Low, Kliuchnikov and Schaeffer, arXiv:1812.00954) without measurement, or its inverse.

    With `packed` (the table of `packed_table`), each leaf's CNOTs come as one ("FANOUT", control, targets)
    in the same order, which `expand_fanouts` turns back into the CNOTs.
    """
    B = len(words)
    blocks = -(-len(data) // B)
    if packed is not None:
        grid = np.array(words, dtype=np.int64)

    def leaf(c, j):
        if packed is not None:
            rows = np.arange(j * B, min(len(data), (j + 1) * B))
            got = grid[:len(rows)][table_bits(packed, w, rows).astype(bool)]
            return [("FANOUT", c, got)] if len(got) else []
        return [("CNOT", c, words[r][i]) for r in range(B) if j * B + r < len(data)
                for i in range(w) if data[j * B + r] >> (w - 1 - i) & 1]

    def swaps():
        spare = iter(kept or ())
        for lev in range(len(lo)):
            half = B >> (lev + 1)
            for r in range(half):
                for p, q in zip(words[r], words[r + half]):
                    if kept is None:
                        yield [("CNOT", p, q), ("AND", lo[lev], q, tmp), ("CNOT", tmp, p),
                               ("AND_UNC", lo[lev], q, tmp), ("CNOT", p, q)]
                    else:
                        t = next(spare)
                        yield [("CNOT", p, q), ("AND", lo[lev], q, t), ("CNOT", t, p), ("CNOT", p, q)]
    if forward:
        yield from unary_iteration(hi, work, blocks, leaf, True)
        for group in swaps():
            yield from group
    else:
        for group in reversed(list(swaps())):
            yield from reverse(group)
        yield from unary_iteration(hi, work, blocks, leaf, False)


def expand_fanouts(ops):
    """The operations with each ("FANOUT", c, targets) written out as its CNOTs, in order."""
    for op in ops:
        if op[0] == "FANOUT":
            yield from (("CNOT", op[1], t) for t in op[2].tolist())
        else:
            yield op


class Lookup:
    """One lookup, or its erasure, as a single item of the built circuit: `ops` yields its operations.

    kind "unary": unary iteration over `index` that XORs data[j] into `words[0]` (s = 0); the erasure is the
    same circuit again. kind "swap": select-swap with 2^s words of w bits, `forward` or its exact inverse.
    The item is what the staged check (`verify/be_staged.py`) proves and applies; `ops(fanouts=False)` is the
    plain gate list, exactly as built before items existed.
    """
    __slots__ = ("kind", "index", "words", "kept", "work", "tmp", "data", "w", "s", "forward", "packed")

    def __init__(self, kind, index, words, kept, work, tmp, data, w, s, forward, packed):
        self.kind, self.index, self.words, self.kept, self.work, self.tmp = kind, tuple(index), words, kept, work, tmp
        self.data, self.w, self.s, self.forward, self.packed = data, w, s, forward, packed

    def ops(self, fanouts=True):
        k, w, data = len(self.index), self.w, self.data
        if self.kind == "swap":
            gen = select_swap(self.index[:k - self.s], self.index[k - self.s:], self.words, self.work, self.tmp,
                              data, w, self.kept, self.forward, self.packed)
        else:
            out = np.array(self.words[0], dtype=np.int64)

            def leaf(c, j):
                got = out[table_bits(self.packed, w, [j])[0].astype(bool)]
                return [("FANOUT", c, got)] if len(got) else []
            gen = unary_iteration(self.index, self.work, len(data), leaf)
        return gen if fanouts else expand_fanouts(gen)


class Builder:
    """Qubits and operations. sink(op) receives every operation in order; with items=True, a lookup arrives
    as one ("LOOKUP", Lookup) item instead of its operations."""

    def __init__(self, sink, items=False):
        self.n, self.free, self.sink, self.held, self.items = 0, [], sink, {}, items
        self.tables = {}  # id of a data list: (the list, its packed table)

    def take(self, m):
        got = [self.free.pop() for _ in range(min(m, len(self.free)))]
        fresh = m - len(got)
        self.n += fresh
        return got + list(range(self.n - fresh, self.n))

    def give(self, qubits):
        self.free += qubits

    def add(self, ops):
        for op in ops:
            self.sink(op)

    def packed(self, data, w):
        got = self.tables.get(id(data))
        if got is None or got[0] is not data:
            got = self.tables[id(data)] = (data, packed_table(data, w))
        return got[1]

    def emit(self, item):
        if self.items:
            self.sink(("LOOKUP", item))
        else:
            self.add(item.ops(fanouts=False))

    def lookup(self, index, data, w, layout):
        """|j>|0> -> |j>|data[j]>, by unary iteration (s = 0) or select-swap with blocks of 2^s words."""
        k = len(index)
        s, swap = layout
        need(0 <= s < k, f"a lookup over {k} index bits takes block bits 0 to {k - 1}, not {s}")
        if s:
            words = [self.take(w) for _ in range(1 << s)]
            kept = self.take(w * ((1 << s) - 1)) if swap == "kept" else None
            work, tmp = self.take(max(k - s - 1, 0)), (self.take(1)[0] if kept is None else None)
            self.emit(Lookup("swap", index, words, kept, work, tmp, data, w, s, True, self.packed(data, w)))
            self.give(work + ([tmp] if tmp is not None else []))
            self.held[tuple(words[0])] = (s, words, kept)
            return words[0]
        out, work = self.take(w), self.take(k - 1)
        self.emit(Lookup("unary", index, [out], None, work, None, data, w, 0, True, self.packed(data, w)))
        self.give(work)
        return out

    def erase(self, index, out, data):
        k, w = len(index), len(out)
        if tuple(out) in self.held:  # select-swap: its exact inverse, junk and all
            s, words, kept = self.held.pop(tuple(out))
            work, tmp = self.take(max(k - s - 1, 0)), (self.take(1)[0] if kept is None else None)
            self.emit(Lookup("swap", index, words, kept, work, tmp, data, w, s, False, self.packed(data, w)))
            self.give(work + ([tmp] if tmp is not None else []) + [q for word in words for q in word] + (kept or []))
            return
        work = self.take(k - 1)  # unary iteration again clears its output
        self.emit(Lookup("unary", index, [list(out)], None, work, None, data, w, 0, True, self.packed(data, w)))
        self.give(work + out)


def alias_sample(B, index, coin, lookup_index, table, layout):
    """Coherent alias sampling: index is swapped with alt[index] when coin >= keep[index]. Returns the undo."""
    k, mu = len(index), len(coin)
    loaded = B.lookup(lookup_index, table, k + mu, layout)
    other, limit = loaded[:k], loaded[k:]
    carry, tmp = B.take(mu), B.take(k)
    compare = [("X", q) for q in coin]
    lo_c, lo_l = coin[::-1], limit[::-1]
    compare.append(("AND", lo_c[0], lo_l[0], carry[0]))
    for i in range(1, mu):
        c = carry[i - 1]
        compare += [("CNOT", c, lo_c[i]), ("CNOT", c, lo_l[i]), ("AND", lo_c[i], lo_l[i], carry[i]),
                    ("CNOT", c, carry[i])]
    compare.append(("X", carry[-1]))
    hint = ("COMPARE", tuple(coin), tuple(limit), carry[-1])
    swap = []
    for q, o, x in zip(index, other, tmp):
        swap += [("CNOT", q, o), ("AND", carry[-1], o, x), ("CNOT", x, q)]
    B.add([hint, *compare, ("ENDCOMPARE",), *swap])

    def undo():
        B.add([*reverse(swap), hint, *reverse(compare), ("ENDCOMPARE",)])
        B.give(carry + tmp)
        B.erase(lookup_index, loaded, table)
    return undo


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
    x, z, k = be.pmul(be.majorana(a), be.majorana(b))
    sign = 1 if (k + 1 - (x & z).bit_count()) % 4 == 0 else -1
    on = [q for q in range(n) if (x | z) >> q & 1]
    gates = []
    for q in on:
        if x >> q & 1:
            gates += [("Sdg", system[q])] * (z >> q & 1) + [("H", system[q])]
    return gates + [("CNOT", system[q], system[on[-1]]) for q in on[:-1]], system[on[-1]], sign


def rotations_by_adder(planes, angle, pg, carry, system, forward):
    """exp(t g_a g_b / 2) for every plane, both spins and both kinds, with t = -4 pi v / 2^b, v read from angle[j]."""
    rot = [(j, 2 * (2 * p + s) + kind, 2 * (2 * (p + 1) + s) + kind)
           for j, p in enumerate(planes) for s in range(2) for kind in (0, 1)]
    for j, a, b in rot[::1 if forward else -1]:
        gates, q, sign = axis(a, b, system)
        flip = [("X", q)] if (sign > 0) != forward else []
        turn = [("CNOT", q, p) for p in pg]
        yield from (*gates, *flip, ("BEGIN",), *turn, *adder(angle[j], pg, carry), *turn, ("END",), *flip,
                    *reverse(gates))


# --- the recipe ---

class RecipeBuilder:
    """Explicit extension point for deterministic block-encoding recipe constructions."""

    def __init__(self, name, schema_version, data_names, data_shapes, check_layout, build):
        self.name = name
        self.schema_version = schema_version
        self.data_names = tuple(data_names)
        self.data_shapes = data_shapes
        self.check_layout = check_layout
        self.build = build


REGISTRY = {}


def register_builder(spec):
    """Register a RecipeBuilder by name."""
    need(isinstance(spec, RecipeBuilder), "builder must be a RecipeBuilder")
    need(spec.name not in REGISTRY, f"builder {spec.name!r} is already registered")
    REGISTRY[spec.name] = spec
    return spec


def get_builder(name):
    """Look up a registered RecipeBuilder by name, raising Refused if unknown."""
    if not isinstance(name, str) or name not in REGISTRY:
        raise Refused(f"layout: builder must be one of {list(REGISTRY)}")
    return REGISTRY[name]


LAYOUT_KEYS = {"builder", "orbitals", "bases", "outer_coin_bits", "inner_coin_bits", "angle_bits", "basis_bits",
               "lookups", "gradient"}
DATA = ("outer_alt", "outer_keep", "inner_alt", "inner_keep", "coef_negative", "active", "factor_negative", "basis")

LAYOUT_KEYS_LCU = {"builder", "schema_version", "system_qubits", "terms", "coin_bits", "lookups"}
DATA_LCU = ("alt", "keep", "sign", "pauli_x", "pauli_z")


def index_bits(T, n):
    return max(2, math.ceil(math.log2(T))), max(2, math.ceil(math.log2(2 * n)))


def lcu_index_bits(L):
    return max(2, math.ceil(math.log2(L)))


def _df_data_shapes(layout):
    n, T = layout["orbitals"], layout["bases"]
    kt, ki = index_bits(T, n)
    per = T << (ki - 1)
    return {"outer_alt": (1 << kt, kt), "outer_keep": (1 << kt, layout["outer_coin_bits"]),
            "inner_alt": (per, ki - 1), "inner_keep": (per, layout["inner_coin_bits"]),
            "coef_negative": (per, 1), "active": (per, 1), "factor_negative": (T, 1),
            "basis": (T * n * (n - 1) // 2, layout["basis_bits"])}


def _lcu_data_shapes(layout):
    L, N, mu = layout["terms"], layout["system_qubits"], layout["coin_bits"]
    k = lcu_index_bits(L)
    return {"alt": (1 << k, k), "keep": (1 << k, mu), "sign": (L, 1),
            "pauli_x": (L * N, 1), "pauli_z": (L * N, 1)}


def data_shapes(layout):
    """{name: (count, bits)} of every data array the layout needs."""
    spec = get_builder(layout.get("builder", BUILDER))
    return spec.data_shapes(layout)


def pack(values, bits):
    """Unsigned integers of `bits` bits, most significant first, as standard base64 of the bytes (spare bits 0)."""
    v = np.asarray(values, dtype=np.uint64)
    assert bits <= 63 and (v < np.uint64(1) << np.uint64(bits)).all()
    shifts = np.arange(bits - 1, -1, -1, dtype=np.uint64)
    flat = ((v[:, None] >> shifts) & np.uint64(1)).astype(np.uint8).ravel()
    return base64.b64encode(np.packbits(flat).tobytes()).decode()


def unpack(text, count, bits, what):
    try:
        raw = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        raise Refused(f"{what}: not base64") from None
    need(base64.b64encode(raw).decode() == text, f"{what}: not in canonical base64")
    need(len(raw) == -(-count * bits // 8), f"{what}: {len(raw)} bytes, not {-(-count * bits // 8)}")
    flat = np.unpackbits(np.frombuffer(raw, dtype=np.uint8))
    need(not flat[count * bits:].any(), f"{what}: padding bits are not 0")
    shifts = np.arange(bits - 1, -1, -1, dtype=np.uint64)
    m = flat[:count * bits].reshape(count, bits).astype(np.uint64)
    return [int(x) for x in (m << shifts).sum(axis=1, dtype=np.uint64)]


def _check_df_layout(layout, system_qubits):
    need(isinstance(layout, dict) and set(layout) == LAYOUT_KEYS,
         f"layout: needs exactly the keys {sorted(LAYOUT_KEYS)}")
    need(layout["builder"] == BUILDER, f"layout: builder must be one of {list(REGISTRY)}")
    ints = ("orbitals", "bases", "outer_coin_bits", "inner_coin_bits", "angle_bits", "basis_bits")
    need(all(type(layout[k]) is int for k in ints), "layout: the sizes must be integers")
    need(2 * layout["orbitals"] == system_qubits, f"layout: {layout['orbitals']} orbitals for {system_qubits} system qubits")
    need(2 <= layout["orbitals"] <= 128 and 1 <= layout["bases"] <= 1 << 16, "layout: orbitals or bases out of range")
    need(all(1 <= layout[k] <= 32 for k in ("outer_coin_bits", "inner_coin_bits")), "layout: coin bits are 1 to 32")
    need(3 <= layout["angle_bits"] <= 40 and 3 <= layout["basis_bits"] <= 48, "layout: angle bits 3 to 40, basis 3 to 48")
    look = layout["lookups"]
    need(isinstance(look, dict) and set(look) == {"outer", "inner", "angles"} and all(
        isinstance(v, list) and len(v) == 2 and type(v[0]) is int and v[1] in SWAP_T for v in look.values()),
        "layout: lookups gives [block bits, 'clean' or 'kept'] for outer, inner and angles")
    grad = layout["gradient"]
    need(isinstance(grad, list) and len(grad) == layout["angle_bits"] and all(
        isinstance(w, str) and re.fullmatch(r"[HSsXYZTt]{1,100000}", w) for w in grad),
        "layout: gradient gives one word over HSsXYZTt per angle bit")
    return layout


def _check_lcu_layout(layout, system_qubits):
    need(isinstance(layout, dict) and set(layout) == LAYOUT_KEYS_LCU,
         f"layout: needs exactly the keys {sorted(LAYOUT_KEYS_LCU)}")
    need(layout["builder"] == PAULI_LCU_BUILDER, f"layout: builder must be one of {list(REGISTRY)}")
    need(type(layout["schema_version"]) is int and layout["schema_version"] == 1,
         "layout: schema_version must be 1")
    ints = ("system_qubits", "terms", "coin_bits")
    need(all(type(layout[k]) is int for k in ints), "layout: the sizes must be integers")
    need(layout["system_qubits"] == system_qubits,
         f"layout: {layout['system_qubits']} system_qubits for {system_qubits} system qubits")
    need(1 <= layout["system_qubits"] <= 256, "layout: system_qubits out of range")
    need(1 <= layout["terms"] <= 1 << 20, "layout: terms out of range")
    need(1 <= layout["coin_bits"] <= 32, "layout: coin_bits are 1 to 32")
    look = layout["lookups"]
    need(isinstance(look, dict) and set(look) == {"prepare", "select"} and all(
        isinstance(v, list) and len(v) == 2 and type(v[0]) is int and v[1] in SWAP_T for v in look.values()),
        "layout: lookups gives [block bits, 'clean' or 'kept'] for prepare and select")
    return layout


def check_layout(layout, system_qubits):
    need(isinstance(layout, dict), "layout: must be an object")
    spec = get_builder(layout.get("builder"))
    return spec.check_layout(layout, system_qubits)


def parse(text):
    """{"task", "declaration", "layout", "data_lines"} from a recipe file. Raises Refused.

        synthesis-block-encoding-recipe 1
        task <task id>
        declare <the declaration, JSON on one line, as for a gate list>
        layout <the layout, JSON on one line>
        data <name> <count> <bits> <base64>      one line per array, in the builder's data order
    """
    need(isinstance(text, str) and len(text.encode()) <= MAX_FILE_BYTES, f"the file is over {MAX_FILE_BYTES} bytes")
    need(text.isascii() and "\r" not in text and text.endswith("\n"), "the file must be ASCII with LF line endings")
    lines = text[:-1].split("\n")
    need(len(lines) >= 4, "a recipe needs at least 4 header lines")
    need(lines[0] == MAGIC, f"the first line must be {MAGIC!r}")
    f = lines[1].split(" ")
    need(len(f) == 2 and f[0] == "task" and re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,127}", f[1]), "line 2: task <id>")
    need(lines[2].startswith("declare "), "line 3: declare <JSON>")
    dec = be.check_declaration(be._strict_json(lines[2][8:], "line 3"))
    need(lines[3].startswith("layout "), "line 4: layout <JSON>")
    layout = be._strict_json(lines[3][7:], "line 4")
    need(isinstance(layout, dict), "line 4: the layout is an object")
    spec = get_builder(layout.get("builder"))
    need(len(lines) == 4 + len(spec.data_names), f"a {spec.name} recipe has {4 + len(spec.data_names)} lines")
    return {"task": f[1], "declaration": dec, "layout": layout, "data_lines": lines[4:]}


def read_data(recipe, system_qubits):
    layout = check_layout(recipe["layout"], system_qubits)
    spec = get_builder(layout["builder"])
    shapes = spec.data_shapes(layout)
    data = {}
    for i, (line, name) in enumerate(zip(recipe["data_lines"], spec.data_names), start=5):
        f = line.split(" ")
        count, bits = shapes[name]
        need(len(f) == 5 and f[0] == "data" and f[1] == name and f[2] == str(count) and f[3] == str(bits),
             f"line {i}: data {name} {count} {bits} <base64>")
        data[name] = unpack(f[4], count, bits, f"line {i}")
    return layout, data


def dumps(task_id, declaration, layout, data):
    """The canonical text of a recipe."""
    spec = get_builder(layout.get("builder", BUILDER))
    out = [MAGIC, f"task {task_id}",
           "declare " + json.dumps(declaration, sort_keys=True, separators=(",", ":"), allow_nan=False),
           "layout " + json.dumps(layout, sort_keys=True, separators=(",", ":"), allow_nan=False)]
    shapes = spec.data_shapes(layout)
    for name in spec.data_names:
        count, bits = shapes[name]
        assert len(data[name]) == count, name
        out.append(f"data {name} {count} {bits} {pack(data[name], bits)}")
    return "\n".join(out) + "\n"


def derived_angles_reference(layout, data):
    """The angle word of every (t, k) for k < n, by the definitions one number at a time (for the tests)."""
    n, T, c, b = layout["orbitals"], layout["bases"], layout["basis_bits"], layout["angle_bits"]
    m = n * (n - 1) // 2
    out = []
    for t in range(T):
        W = basis(data["basis"][t * m:(t + 1) * m], n, c)
        out.append([column_angles(W[:, k], b) for k in range(n)])
    return out


def derived_angles(layout, data, chunk=128):
    """The angle word of every (t, k) for k < n: n - 1 integers at angle_bits, from the declared bases.

    The same integers as `derived_angles_reference`, computed `chunk` bases at a time by the vectorised
    functions above.
    """
    n, T, c, b = layout["orbitals"], layout["bases"], layout["basis_bits"], layout["angle_bits"]
    m = n * (n - 1) // 2
    out = []
    for t0 in range(0, T, chunk):
        t1 = min(T, t0 + chunk)
        W = bases_many(data["basis"][t0 * m:t1 * m], n, c, t1 - t0)
        out += column_angles_many(W, b).tolist()
    return out


def _build_df(layout, data, sink, angles=None, items=False):
    """Emits the circuit of `reflected-df-one-orbital-1` to sink(op). Returns its roles: n, block, system, pg.

    `angles`, if given, are those of `derived_angles` (computed once by the caller). items=True emits each
    lookup as one ("LOOKUP", Lookup) item (see `Builder`).
    """
    n, T = layout["orbitals"], layout["bases"]
    mu_out, mu_in, b = layout["outer_coin_bits"], layout["inner_coin_bits"], layout["angle_bits"]
    N = 2 * n
    kt, ki = index_bits(T, n)
    look = {k: tuple(v) for k, v in layout["lookups"].items()}
    if angles is None:
        angles = derived_angles(layout, data)
    planes = [r - 1 for r in range(n - 1, 0, -1)]  # those of `column_angles`, the same for every label
    B = Builder(sink, items)
    oi, oc = B.take(kt), B.take(mu_out)
    ii, ic = B.take(ki), B.take(mu_in)
    system = B.take(N)
    pg = B.take(b)
    words = [[(LETTERS[ch], q) for ch in w] for w, q in zip(layout["gradient"], pg)]
    B.add(op for w in words for op in w)

    outer_table = [a << mu_out | v for a, v in zip(data["outer_alt"], data["outer_keep"])]
    inner_table = [a << mu_in | v for a, v in zip(data["inner_alt"], data["inner_keep"])]
    sampled = ii[:-1]
    angle_index = oi + ii[:-1]
    K = 1 << (ki - 1)
    word = [[sum(v << (len(planes) - 1 - j) * b for j, v in enumerate(angles[t][k])) if k < n else 0
             for k in range(K)] for t in range(T)]

    def lean_words(second):
        width = 2 + len(planes) * b
        out = []
        for t in range(T):
            for k in range(K):
                i = t * K + k
                on = int(bool(data["active"][i]) and not (second and t == 0))
                neg = bool(data["coef_negative"][i])
                sign = int(bool(on) and neg != (bool(data["factor_negative"][t]) and not second))
                out.append(sign << (width - 1) | on << (width - 2) | word[t][k])
        while out and not out[-1]:
            out.pop()
        return out, width

    def half(second):
        undo_inner = alias_sample(B, sampled, ic, oi + sampled, inner_table, look["inner"])
        B.add([("SCOPE", tuple(oi + ii))])
        table, width = lean_words(second)
        loaded = B.lookup(angle_index, table, width, look["angles"])
        pieces = [loaded[2 + j * b:2 + (j + 1) * b] for j in range(len(planes))]
        work = B.take(b - 1)
        B.add(rotations_by_adder(planes, pieces, pg, work, system, True))
        sign, on, spin, z1 = loaded[0], loaded[1], ii[-1], B.take(1)[0]
        pick = [("AND", on, spin, z1), ("CNOT", z1, on)]
        B.add([*pick, ("Z", sign), ("CZ", on, system[0]), ("CZ", z1, system[1]), *reverse(pick)])
        B.give([z1])
        B.add(rotations_by_adder(planes, pieces, pg, work, system, False))
        B.give(work)
        B.erase(angle_index, loaded, table)
        B.add([("ENDSCOPE",)])
        undo_inner()

    B.add(("H", q) for q in oi + oc)
    unprepare = alias_sample(B, oi, oc, oi, outer_table, look["outer"])
    B.add(("H", q) for q in ii + ic)
    half(False)
    reg = ii + ic
    ladder_q = B.take(len(reg) - 1)
    ladder = [("AND", reg[0], reg[1], ladder_q[0])] + [
        ("AND", ladder_q[j - 1], reg[j + 1], ladder_q[j]) for j in range(1, len(reg) - 1)]
    top = ladder_q[-1]
    middle = [*(("X", q) for q in reg), *ladder, ("X", top), ("Z", top), ("X", top), *reverse(ladder),
              *(("X", q) for q in reg)]
    B.add([("REFLECT", tuple(reg)), *(("H", q) for q in reg), *middle, *(("H", q) for q in reg), ("ENDREFLECT",)])
    B.give(ladder_q)
    half(True)
    B.add(("H", q) for q in ii + ic)
    unprepare()
    B.add(("H", q) for q in oi + oc)
    B.add(reverse(op for w in words for op in w))
    return {"n": B.n, "block": tuple(oi + oc + ii + ic), "system": tuple(system), "pg": tuple(pg)}


def _build_pauli_lcu(layout, data, sink, angles=None, items=False):
    """Emits the circuit of `pauli-lcu-select-swap-1` to sink(op). Returns its roles: n, block, system, pg.

    Implements a Pauli linear combination of unitaries using coherent alias sampling (prepare)
    and a select-swap lookup table of packed Pauli descriptors (sign, X bits, Z bits).
    For each system qubit q, CNOT(x_q, s_q) followed by CZ(z_q, s_q) applies Z^{z_q} X^{x_q};
    for real-symmetric Hamiltonians (even number of Y factors per term), the resulting
    (-1)^{#Y / 2} sign is carried in `sign`.
    """
    L, N, mu = layout["terms"], layout["system_qubits"], layout["coin_bits"]
    k = lcu_index_bits(L)
    look = {name: tuple(v) for name, v in layout["lookups"].items()}
    B = Builder(sink, items)
    index = B.take(k)
    coin = B.take(mu)
    system = B.take(N)

    prepare_table = [a << mu | v for a, v in zip(data["alt"], data["keep"])]
    width = 1 + 2 * N
    px = data["pauli_x"]
    pz = data["pauli_z"]
    sg = data["sign"]
    pauli_table = []
    for j in range(L):
        off = j * N
        word = int(bool(sg[j])) << (2 * N)
        for q in range(N):
            bit = N - 1 - q
            if px[off + q]:
                word |= 1 << (N + bit)
            if pz[off + q]:
                word |= 1 << bit
        pauli_table.append(word)
    while pauli_table and not pauli_table[-1]:
        pauli_table.pop()

    B.add(("H", q) for q in index + coin)
    unprepare = alias_sample(B, index, coin, index, prepare_table, look["prepare"])
    B.add([("SCOPE", tuple(index))])
    loaded = B.lookup(index, pauli_table, width, look["select"])
    sign_q = loaded[0]
    x_qs = loaded[1:1 + N]
    z_qs = loaded[1 + N:]
    B.add([("Z", sign_q)])
    for q in range(N):
        B.add([("CNOT", x_qs[q], system[q]), ("CZ", z_qs[q], system[q])])
    B.erase(index, loaded, pauli_table)
    B.add([("ENDSCOPE",)])
    unprepare()
    B.add(("H", q) for q in index + coin)
    return {"n": B.n, "block": tuple(index + coin), "system": tuple(system), "pg": ()}


register_builder(RecipeBuilder(
    name=BUILDER,
    schema_version=None,
    data_names=DATA,
    data_shapes=_df_data_shapes,
    check_layout=_check_df_layout,
    build=_build_df,
))
register_builder(RecipeBuilder(
    name=PAULI_LCU_BUILDER,
    schema_version=1,
    data_names=DATA_LCU,
    data_shapes=_lcu_data_shapes,
    check_layout=_check_lcu_layout,
    build=_build_pauli_lcu,
))


def build(layout, data, sink, angles=None, items=False):
    """Emits the circuit for layout['builder'] to sink(op). Returns its roles: n, block, system, pg."""
    spec = get_builder(layout.get("builder", BUILDER))
    return spec.build(layout, data, sink, angles=angles, items=items)


def circuit(text, system_qubits):
    """(task id, declaration, the built circuit as a dict for `block_encoding.certify`)."""
    recipe = parse(text)
    layout, data = read_data(recipe, system_qubits)
    ops = []
    roles = build(layout, data, ops.append)
    return recipe["task"], recipe["declaration"], {**roles, "ops": ops}
