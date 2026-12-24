"""Circuits for e^{-i t H_g} of a commuting group H_g, with its rotations side by side and equal ones shared.

A group is diagonalised by one Clifford. After it every term is a Z string, and a set of strings that are independent
over GF(2) can each be put on a qubit of its own by CNOTs, so their rotations run in parallel (van den Berg and Temme,
arXiv:2003.13599). `pack` splits a group into such layers. Between two layers only CNOTs are needed, which are free of
H gates and so of dense ops. Three things can sit in a layer:

  single    one rotation, one gridsynth word;
  pair      two terms of equal size: a rotation by twice the angle on a parity of the two strings, as one
            parity-controlled gate built from an axis word (spikes/paired_rotations.py);
  parity    with clean ancillas, a string that depends on the others of its layer: CNOTs copy it to an ancilla,
            where it is rotated alongside them and erased.

Nothing here looks at the task's unitary: the layout follows from the strings and the sizes of the coefficients.
"""

import math
import random

SINGLE, PAIR = "single", "pair"
PACKING_TRIALS = 100


def masks(pauli):
    n = len(pauli)
    return (sum(1 << (n - 1 - q) for q, ch in enumerate(pauli) if ch in "XY"),
            sum(1 << (n - 1 - q) for q, ch in enumerate(pauli) if ch in "ZY"))


def diagonalise(paulis):
    """(gates C, [(Z mask, sign)]) with C P C^dag = sign * (Z string) for every P of a commuting set.

    Each pass moves the X part of one string onto one qubit and turns it into a Z, so there is at most one H for
    each qubit.
    """
    n = len(paulis[0])
    rows, gates = [[*masks(p), 0] for p in paulis], []

    def apply(name, a, b=None):
        gates.append([name, n - 1 - a] if b is None else [name, n - 1 - a, n - 1 - b])
        for r in rows:
            xa, za = r[0] >> a & 1, r[1] >> a & 1
            if name == "H":
                r[2] ^= xa & za
                if xa != za:
                    r[0] ^= 1 << a
                    r[1] ^= 1 << a
            elif name == "S":
                r[2] ^= xa & za
                r[1] ^= xa << a
            else:
                xb, zb = r[0] >> b & 1, r[1] >> b & 1
                if name == "CNOT":
                    r[2] ^= xa & zb & (xb ^ za ^ 1)
                    r[0] ^= xa << b
                    r[1] ^= zb << a
                else:  # CZ
                    r[2] ^= xa & xb & (za ^ zb)
                    r[1] ^= (xb << a) | (xa << b)

    for row in rows:
        if not row[0]:
            continue
        a = row[0].bit_length() - 1
        for b in range(n):
            if b != a and row[0] >> b & 1:
                apply("CNOT", a, b)
        if row[1] >> a & 1:
            apply("S", a)
        for b in range(n):
            if b != a and row[1] >> b & 1:
                apply("CZ", a, b)
        apply("H", a)
    if any(r[0] for r in rows):
        raise ValueError("the strings do not commute")
    return gates, [(z, -1 if s else 1) for _, z, s in rows]


def _reduce(v, basis):
    for w in basis:
        v = min(v, v ^ w)
    return v


def units(terms, pairing):
    """[(kind, [(mask, coefficient), ...])]: equal sizes paired in the order given, then what is left."""
    if not pairing:
        return [(SINGLE, [x]) for x in terms]
    sizes, out = {}, []
    for z, c in terms:
        sizes.setdefault(round(abs(c), 12), []).append((z, c))
    for same in sizes.values():
        out += [(PAIR, same[i:i + 2]) for i in range(0, len(same) - 1, 2)]
    return out + [(SINGLE, same[-1:]) for same in sizes.values() if len(same) % 2]


def _fill(items, ancillas):
    """Layers of units, each unit in the first layer that has room for it."""
    layers = []  # [units, basis, dependent strings]
    for unit in items:
        for layer in [*layers, None]:
            if layer is None:
                layer = [[], [], 0]
                layers.append(layer)
            basis, extra = list(layer[1]), layer[2]
            for z, _ in unit[1]:
                v = _reduce(z, basis)
                if v:
                    basis.append(v)
                else:
                    extra += 1
            if extra <= ancillas:
                layer[0].append(unit)
                layer[1:] = basis, extra
                break
    return [layer[0] for layer in layers]


def pack(terms, pairing, ancillas):
    """The fewest layers found for a group's (mask, coefficient) terms.

    A layer holds strings that are independent, and up to `ancillas` more that are not. First fit depends on the
    order of the terms, and so does which equal terms are paired. So it is tried in the given order and in
    PACKING_TRIALS shuffled ones, from fixed seeds. Fewer ancillas never give fewer layers.
    """
    best = pack(terms, pairing, ancillas - 1) if ancillas else None
    for seed in range(PACKING_TRIALS + 1):
        order = list(terms)
        shuffle = random.Random(seed).shuffle if seed else (lambda _: None)
        shuffle(order)
        items = units(order, pairing)
        shuffle(items)
        layers = _fill(items, ancillas)
        if best is None or len(layers) < len(best):
            best = layers
    return best


def _linear(rows, n):
    """CNOTs of a circuit after which Z on qubit q reads what the Z string rows[q] read before it.

    A CNOT from a to b turns Z_b into Z_a Z_b, read backwards. So the CNOTs that reduce the rows to the identity, in
    reverse order, build them up.
    """
    m, ops = list(rows), []
    for q in range(n):
        bit = 1 << (n - 1 - q)
        if not m[q] & bit:
            p = next(k for k in range(q + 1, n) if m[k] & bit)
            m[q] ^= m[p]
            ops.append(["CNOT", p, q])
        for k in range(n):
            if k != q and m[k] & bit:
                m[k] ^= m[q]
                ops.append(["CNOT", q, k])
    return ops[::-1]


def _assign(layer, n):
    """(rows, places, copies): the string on each qubit, the wire of each string, and the parities to copy.

    An independent string gets a qubit it acts on where one is free. A dependent one goes to the next ancilla, as
    the set of wires whose parity it is.
    """
    strings = [z for _, members in layer for z, _ in members]
    chosen, basis = [], []
    for z in strings:
        v = _reduce(z, basis)
        if v:
            basis.append(v)
            chosen.append(z)
    # Reduced echelon form picks a pivot qubit for each chosen string, so that the rest can be completed by single Zs.
    rows, pivots = [], []
    for z in chosen:
        v = z
        for w, p in zip(rows, pivots):
            if v >> p & 1:
                v ^= w
        p = v.bit_length() - 1
        rows = [w ^ v if w >> p & 1 else w for w in rows] + [v]
        pivots.append(p)
    wires = [1 << (n - 1 - q) for q in range(n)]
    where = {}
    for z, p in zip(chosen, pivots):
        wires[n - 1 - p] = z
        where[z] = n - 1 - p
    places, copies, spare, seen = [], [], n, set()
    for z in strings:
        if z in where and z not in seen:
            seen.add(z)
            places.append(where[z])
            continue
        combination = 0  # over the chosen strings, by elimination
        table = []
        for i, w in enumerate(chosen):
            tag = 1 << i
            for u, s in table:
                if w ^ u < w:
                    w, tag = w ^ u, tag ^ s
            table.append((w, tag))
        v = z
        for u, s in table:
            if v ^ u < v:
                v, combination = v ^ u, combination ^ s
        if v:
            raise AssertionError("a dependent string is not in the span")
        copies.append((spare, [where[w] for i, w in enumerate(chosen) if combination >> i & 1]))
        places.append(spare)
        spare += 1
    return wires, places, copies


class Group:
    """The layout of one commuting group, given as [(pauli, coefficient), ...]."""

    def __init__(self, terms, n, *, pairing=False, ancillas=0):
        self.n = n
        self.frame, images = diagonalise([p for p, _ in terms])
        self.layers = []
        for layer in pack([(z, s * c) for (z, s), (_, c) in zip(images, terms)], pairing, ancillas):
            wires, places, copies = _assign(layer, n)
            slots, k = [], 0
            for kind, members in layer:
                slots.append((kind, [(places[k + i], c) for i, (_, c) in enumerate(members)]))
                k += len(members)
            self.layers.append((_linear(wires, n), copies, slots))

    def gates(self, time, single, pair):
        """Gates of exp(-i time sum c P). single(angle, q) and pair([(q, angle), (q, angle)]) return gates for Rz."""
        out = list(self.frame)
        for linear, copies, slots in self.layers:
            fan = [["CNOT", q, a] for a, qs in copies for q in qs]
            out += linear + fan
            for kind, members in slots:
                turns = [(q, 2.0 * c * time) for q, c in members]
                out += single(turns[0][1], turns[0][0]) if kind == SINGLE else pair(turns)
            out += fan[::-1] + linear[::-1]
        inverse = {"S": "Sdg", "Sdg": "S"}
        return out + [[inverse.get(g[0], g[0]), *g[1:]] for g in reversed(self.frame)]


def parity_controlled(turns, axis_word, inverse_word):
    """Rz(a) on p and Rz(+-a) on q as one gate: Z_p + Z_q vanishes on odd parity, and Z_p - Z_q on even.

    A controlled e^{-iaZ} is V, CZ, V^dag, CNOT, with V^dag Z V = cos(a) X - sin(a) Y.
    """
    (p, a), (q, c) = turns
    even = [["X", q]] if a * c > 0 else []
    v = axis_word((math.cos(a), -math.sin(a), 0.0))
    return [["CNOT", p, q], *even, *([g, p] for g in v), ["CZ", q, p], *([g, p] for g in inverse_word(v)),
            ["CNOT", q, p], *even, ["CNOT", p, q]]


# --- the product formula: large terms at every step, small ones at every other ---

SMALL_TERMS = 0.1  # terms of at most this fraction of the largest are small


def _size(term):
    return round(abs(term[1]), 9)


def sorted_groups(terms):
    """Greedy commuting groups over the terms from the largest to the smallest, ties in the order of their strings."""
    groups = []
    for term in sorted(terms, key=lambda t: (-_size(t), t[0])):
        x, z = masks(term[0])
        for g, seen in groups:
            if all(((x & b).bit_count() + (z & a).bit_count()) % 2 == 0 for a, b in seen):
                g.append(term)
                seen.append((x, z))
                break
        else:
            groups.append(([term], [(x, z)]))
    return [g for g, _ in groups]


def two_rate_schedule(terms, t, steps):
    """(groups, [[group, time], ...]) of a symmetric second-order formula with two rates.

    A step is two second-order steps of the large terms, each with the heaviest group in the middle, where it is
    applied least. The small terms, forwards and then backwards, sit between the two.
    """
    top = max(_size(x) for x in terms)
    weight = lambda g: math.fsum(abs(c) for _, c in g)  # noqa: E731
    large = sorted(sorted_groups([x for x in terms if _size(x) > SMALL_TERMS * top]), key=weight)
    small = sorted_groups([x for x in terms if _size(x) <= SMALL_TERMS * top])
    dt, k = t / steps, len(large)
    inner = [(g, dt / 4) for g in [*range(k), *reversed(range(k))]]
    outer = [(k + g, dt / 2) for g in [*range(len(small)), *reversed(range(len(small)))]]
    merged = []
    for g, x in (inner + outer + inner) * steps:
        if merged and merged[-1][0] == g:
            merged[-1][1] += x
        else:
            merged.append([g, x])
    return large + small, merged
