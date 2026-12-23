"""Can a provable error bound be checked at application size? A spike for a certified track.

    uv run --frozen --group dev python spikes/certified_bound.py

The bound is the one of spikes/error_bounds.py with the Pauli norm, but on
operators kept as sums of Pauli strings, so that it never builds a 2^n matrix.
A string is a pair of bit masks (x, z) standing for i^|x&z| X^x Z^z. Only
strings that share a qubit can fail to commute, so a commutator of two local
operators costs time in proportion to the number of qubits.
"""

import math
import sys
import time

P4 = 1 / (4 - 4 ** (1 / 3))
CUT = 1e-15  # coefficients below this are rounding noise of cancelled terms


def string(pauli):
    x = sum(1 << q for q, c in enumerate(pauli) if c in "XY")
    z = sum(1 << q for q, c in enumerate(pauli) if c in "ZY")
    return x, z


def operator(terms):
    op = {}
    for pauli, c in terms:
        key = string(pauli)
        op[key] = op.get(key, 0.0) + c
    return op


def add(a, b, scale=1.0):
    out = dict(a)
    for k, c in b.items():
        out[k] = out.get(k, 0.0) + scale * c
    return out


def norm(op):
    return sum(abs(c) for c in op.values())


def commutator(B, X):
    """-i [B, X] for Hermitian sums of Pauli strings; the result is Hermitian with real coefficients."""
    at = {}
    for key in X:
        m, q = key[0] | key[1], 0
        while m:
            if m & 1:
                at.setdefault(q, []).append(key)
            m >>= 1
            q += 1
    out = {}
    for (x1, z1), cb in B.items():
        m, q, seen = x1 | z1, 0, set()
        while m:
            if m & 1:
                seen.update(at.get(q, ()))
            m >>= 1
            q += 1
        for x2, z2 in seen:
            if ((x1 & z2).bit_count() + (z1 & x2).bit_count()) % 2 == 0:
                continue
            x3, z3 = x1 ^ x2, z1 ^ z2
            e = ((x1 & z1).bit_count() + (x2 & z2).bit_count() - (x3 & z3).bit_count() + 2 * (z1 & x2).bit_count()) % 4
            c = (-2j * (1j ** e) * cb * X[(x2, z2)]).real  # B X - X B = 2 B X when they anticommute
            out[(x3, z3)] = out.get((x3, z3), 0.0) + c
    return {k: c for k, c in out.items() if abs(c) > CUT}


def formula_bound(factors, H, P):
    """Rows c_0..c_P with |S(s) - e^{-iHs}| <= sum_m c_m s^(m+1) / (m+1) for one step of the formula."""
    X = [{}] + [None] * (P - 1)
    rem = 0.0
    for B in factors:
        new = [None if x is None else dict(x) for x in X]
        for m, x in enumerate(X):
            if not x:
                continue
            ad = x
            for q in range(1, P - m + 1):
                ad = commutator(B, ad)
                if not ad:
                    break
                if m + q == P:
                    rem += norm(ad) / math.factorial(q)
                else:
                    new[m + q] = add(new[m + q] or {}, ad, 1.0 / math.factorial(q))
        new[0] = add(new[0], B)
        X = new
    X[0] = {k: c for k, c in add(X[0], H, -1.0).items() if abs(c) > CUT}
    return [norm(x or {}) for x in X] + [rem]


def bound(rows, t, steps):
    dt = t / steps
    return steps * sum(c * dt ** (m + 1) / (m + 1) for m, c in enumerate(rows))


def symmetric(parts, w):
    head = [{k: w / 2 * c for k, c in p.items()} for p in parts[:-1]]
    return head + [{k: w * c for k, c in parts[-1].items()}] + head[::-1]


def merge(factors):
    """Join neighbours that are the same part, so each factor is one exactly implemented exponential."""
    out = []
    for f in factors:
        if out and set(out[-1]) == set(f):
            out[-1] = add(out[-1], f)
        else:
            out.append(f)
    return out


def suzuki(parts, order):
    if order == 2:
        return symmetric(parts, 1.0)
    return merge([f for w in (P4, P4, 1 - 4 * P4, P4, P4) for f in symmetric(parts, w)])


def heisenberg_chain(n, field):
    def at(q, letters):
        return "I" * q + letters + "I" * (n - q - len(letters))
    bonds = [[(at(q, a + a), 1.0) for a in "XYZ"] for q in range(n - 1)]
    even = [t for b in bonds[0::2] for t in b]
    odd = [t for b in bonds[1::2] for t in b]
    return [even, odd, [(at(q, "Z"), h) for q, h in enumerate(field)]]


def hubbard_lattice(lx, ly, u=2.0):
    """Open Fermi-Hubbard lattice, Jordan-Wigner along a snake with the two spins of a site next to each other."""
    n = 2 * lx * ly

    def mode(ix, iy, spin):
        return 2 * (iy * lx + (ix if iy % 2 == 0 else lx - 1 - ix)) + spin

    def hop(a, b):
        a, b = min(a, b), max(a, b)
        return [("I" * a + p + "Z" * (b - a - 1) + p + "I" * (n - b - 1), -0.5) for p in "XY"]
    parts = [[], [], [], [], []]
    for iy in range(ly):
        for ix in range(lx):
            for s in (0, 1):
                if ix + 1 < lx:
                    parts[ix % 2] += hop(mode(ix, iy, s), mode(ix + 1, iy, s))
                if iy + 1 < ly:
                    parts[2 + iy % 2] += hop(mode(ix, iy, s), mode(ix, iy + 1, s))
            a, b = mode(ix, iy, 0), mode(ix, iy, 1)
            for q in ((a,), (b,), (a, b)):  # U n_up n_down, without its constant
                parts[4].append(("".join("Z" if i in q else "I" for i in range(n)), u / 4 * (1 if len(q) == 2 else -1)))
    return parts


def cheapest(rows_by_order, rotations_by_order, t, eps):
    """Per order: (steps, T estimate) with bound + rotations * precision <= eps, at 3 log2(1/precision) + 4 T a rotation."""
    out = {}
    for order, rows in rows_by_order.items():
        best = None
        for steps in range(1, 20000):
            b = bound(rows, t, steps)
            if b >= eps:
                continue
            r = steps * rotations_by_order[order]
            cost = r * (3 * math.log2(r / (eps - b)) + 4)
            if best is not None and cost > best[1]:
                break
            best = (steps, cost, b)
        out[order] = best
    return out


def report(name, parts, t, eps=1e-3):
    ops = [operator(p) for p in parts]
    H = {}
    for o in ops:
        H = add(H, o)
    rows, rotations = {}, {}
    for order, P in ((2, 3), (4, 5)):
        start = time.perf_counter()
        factors = suzuki(ops, order)
        rows[order] = formula_bound(factors, H, P)
        rotations[order] = sum(len(f) for f in factors)
        print(f"  order {order}: {len(factors)} factors, {rotations[order]} rotations a step, bound rows "
              f"{' '.join(f'{c:.3g}' for c in rows[order])}, {time.perf_counter() - start:.1f} s", flush=True)
    for order, best in cheapest(rows, rotations, t, eps).items():
        if best:
            print(f"  {name}, order {order}: {best[0]} steps, bound {best[2]:.2e}, about {best[1]:.3g} T gates")
    return rows


def main():
    import random
    rng = random.Random(2018)
    for n in (10, 100):
        print(f"Heisenberg chain, {n} sites, t = 0.4")
        report(f"heisenberg {n}", heisenberg_chain(n, [rng.uniform(-1, 1) for _ in range(n)]), 0.4)
    for lx, ly in ((2, 2), (4, 4), (8, 8)):
        print(f"Hubbard {lx}x{ly}, {2 * lx * ly} qubits, t = 0.97")
        report(f"hubbard {lx}x{ly}", hubbard_lattice(lx, ly), 0.97)


if __name__ == "__main__":
    sys.exit(main())
