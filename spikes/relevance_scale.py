"""How tight is the certified bound on lattices other than chains, and what would it cost at 100 qubits?

    OMP_NUM_THREADS=2 uv run --frozen --group dev python spikes/relevance_scale.py tight
    OMP_NUM_THREADS=2 uv run --frozen --group dev python spikes/relevance_scale.py scale [--only NAME]
        [--order 5] [--formula 2 --order 3]

For fieldnotes/2026-12-24-relevance-and-scale.md. Both commands use the bound of
verify/certified.py itself (formula_rows, with its work counter), on a fourth-order
Suzuki formula over commuting groups, expanded to order 6 as the 100-qubit
baselines are.

- tight: at 12 qubits, the bound against the formula's exact error ||S^r - e^{-iHt}||,
  computed without the 2^n x 2^n matrix: rotations act on vectors and the norm comes
  from Lanczos on A^dag A. No phase is minimised; every H here is traceless.
- scale: at 100 qubits (and on two smaller grids), the units of work of one bound (the board caps them at
  60,000,000), the time it takes on this machine, and the steps and an estimate of the
  T gates a certified entry needs, at 3 log2(1/precision) + 4 T a rotation, as in
  spikes/certified_bound.py.

Exact rotations only: no word errors enter the comparison in `tight`.
"""

import argparse
import math
import pathlib
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "spikes"), str(ROOT / "verify"), str(ROOT / "baselines")]
from verify import certified  # noqa: E402
import v03_candidates as v3  # noqa: E402

EPS = 1e-3
P4 = 1 / (4 - 4 ** (1 / 3))
ORDER = 6
RNG_SEED = 2018


def key(p):
    x = sum(1 << q for q, ch in enumerate(p) if ch in "XY")
    z = sum(1 << q for q, ch in enumerate(p) if ch in "ZY")
    return x, z


def ops(groups):
    """Groups of (string, c) as operators {(x, z): c}, without identity terms."""
    out = []
    for g in groups:
        op = {}
        for p, c in g:
            if set(p) != {"I"}:
                op[key(p)] = op.get(key(p), 0.0) + c
        if op:
            out.append(op)
    return out


def suzuki2(parts):
    """Factors of one second-order step of unit length."""
    K = len(parts)
    seq = [(k, 0.5) for k in range(K - 1)] + [(K - 1, 1.0)] + [(k, 0.5) for k in reversed(range(K - 1))]
    return [{q: c * s for q, c in parts[k].items()} for k, s in seq]


def suzuki4(parts):
    """Factors of one fourth-order Suzuki step of unit length, neighbours that are the same part merged."""
    out = []
    for w in (P4, P4, 1 - 4 * P4, P4, P4):
        seq = [(k, w / 2) for k in range(len(parts) - 1)] + [(len(parts) - 1, w)]
        seq += [(k, w / 2) for k in reversed(range(len(parts) - 1))]
        for k, s in seq:
            if out and out[-1][0] == k:
                out[-1] = (k, out[-1][1] + s)
            else:
                out.append((k, s))
    return [{q: c * s for q, c in parts[k].items()} for k, s in out]


# --- models ---

def field(n, rng):
    return [round(float(h), 6) for h in rng.uniform(-1, 1, n)]


def chain(n, delta=1.0, seed=RNG_SEED):
    """The disordered chain of the board's Heisenberg tasks (Pauli couplings 1, 1, delta; h_j in [-1, 1])."""
    h = field(n, np.random.default_rng(seed))
    bond = lambda q, a, c: (v3.pauli(n, {q: a, q + 1: a}), c)  # noqa: E731
    even = [bond(q, a, c) for q in range(0, n - 1, 2) for a, c in (("X", 1.0), ("Y", 1.0), ("Z", delta))]
    odd = [bond(q, a, c) for q in range(1, n - 1, 2) for a, c in (("X", 1.0), ("Y", 1.0), ("Z", delta))]
    return [even, odd, [(v3.pauli(n, {q: "Z"}), h[q]) for q in range(n)]]


def heisenberg_grid(rows, cols, seed=RNG_SEED):
    n = rows * cols
    h = field(n, np.random.default_rng(seed))
    groups = [[(v3.pauli(n, {a: g, b: g}), 1.0) for a, b in bonds for g in "XYZ"] for bonds in v3.grid_bonds(rows, cols)]
    return groups + [[(v3.pauli(n, {q: "Z"}), h[q]) for q in range(n)]]


def tfim_grid(rows, cols, j=1.0, g=3.0):
    """-J sum ZZ - g sum X on an open grid: two commuting groups."""
    n = rows * cols
    zz = [(v3.pauli(n, {a: "Z", b: "Z"}), -j) for bonds in v3.grid_bonds(rows, cols) for a, b in bonds]
    return [zz, [(v3.pauli(n, {q: "X"}), -g) for q in range(n)]]


MODELS = {
    # name: (builder, t)
    "heisenberg-chain-12": (lambda: chain(12), 0.4),
    "xxz-chain-12": (lambda: chain(12, delta=0.5), 0.4),
    "heisenberg-3x4": (lambda: heisenberg_grid(3, 4), 0.4),
    "tfim-3x4": (lambda: tfim_grid(3, 4), 0.4),
    "hubbard-2x3": (lambda: v3.fermi_hubbard_grid(2, 3), 0.97),
    "tv-3x4": (lambda: v3.tv_grid(3, 4), 0.97),
    "schwinger-12": (lambda: v3.schwinger(12), 0.034),
}

LARGE = {
    "heisenberg-chain-100": (lambda: chain(100), 0.4),
    "xxz-chain-100": (lambda: chain(100, delta=0.5), 0.4),
    "tfim-10x10": (lambda: tfim_grid(10, 10), 0.4),
    "heisenberg-10x10": (lambda: heisenberg_grid(10, 10), 0.4),
    "tv-10x10": (lambda: v3.tv_grid(10, 10), 0.97),
    "hubbard-10x5": (lambda: v3.fermi_hubbard_grid(10, 5), 0.97),
    "schwinger-100": (lambda: v3.schwinger(100), 0.034),
    "heisenberg-3x4": (lambda: heisenberg_grid(3, 4), 0.4),
    "heisenberg-6x6": (lambda: heisenberg_grid(6, 6), 0.4),
}


def rows_of(parts, cap, order=ORDER, formula=suzuki4):
    H = {}
    for p in parts:
        for q, c in p.items():
            H[q] = H.get(q, 0.0) + c
    work = certified._Work(cap)
    rows = certified.formula_rows(formula(parts), H, order, work)
    return rows, work.done


def bound(rows, t, r):
    tau = t / r
    return r * math.fsum(c * tau ** (m + 1) / (m + 1) for m, c in enumerate(rows)) * (1 + certified.ROUNDING)


def steps_for(rows, t, target, limit=100000):
    r = 1
    while bound(rows, t, r) > target and r < limit:
        r = max(r + 1, int(r * 1.05))
    while r > 1 and bound(rows, t, r - 1) <= target:
        r -= 1
    return r


# --- exact formula error, matrix-free ---

class Paulis:
    def __init__(self, n):
        self.n, self.idx, self.cache = n, np.arange(1 << n), {}

    def act(self, k):
        if k not in self.cache:
            x, z = k
            parity = np.array([bin(int(j) & z).count("1") & 1 for j in self.idx ^ x])
            self.cache[k] = (self.idx ^ x, (1j) ** (x & z).bit_count() * (1 - 2 * parity))
        return self.cache[k]


def exact_error(parts, t, r, n):
    import scipy.sparse as sp
    from scipy.sparse.linalg import LinearOperator, eigsh, expm_multiply
    P = Paulis(n)
    factors = suzuki4(parts)
    tau = t / r
    seq = [(k, c * tau) for f in factors for k, c in f.items()]
    H = sp.csr_matrix((1 << n, 1 << n), dtype=complex)
    for p in parts:
        for k, c in p.items():
            perm, ph = P.act(k)
            H = H + sp.csr_matrix((c * ph, (P.idx, perm)), shape=H.shape)
    H = H.tocsr()

    def S(v, sign):
        order = seq if sign > 0 else seq[::-1]
        for _ in range(r):
            for k, a in order:
                perm, ph = P.act(k)
                v = math.cos(a) * v - 1j * sign * math.sin(a) * ph * v[perm]
        return v

    def mv(v):
        v = v.ravel().astype(complex)
        a = S(v, 1) - expm_multiply(-1j * t * H, v)
        return S(a, -1) - expm_multiply(1j * t * H, a)

    M = LinearOperator((1 << n, 1 << n), matvec=mv, dtype=complex)
    lam = eigsh(M, k=1, which="LA", tol=1e-4, ncv=16, return_eigenvectors=False)[0]
    return math.sqrt(max(lam.real, 0.0))


def tight(names):
    print("model | qubits | t | lambda1 t | r by bound (eps/2) | bound / exact at that r | r by exact (eps/2) | secs")
    for name in names:
        build, t = MODELS[name]
        start = time.perf_counter()
        groups = build()
        n = len(groups[0][0][0])
        parts = ops(groups)
        lam = t * sum(abs(c) for p in parts for c in p.values())
        rows, _ = rows_of(parts, 10 ** 9)
        rb = steps_for(rows, t, EPS / 2)
        eb = exact_error(parts, t, rb, n)
        # Fourth order: the error falls as r^-4. Guess the fewest steps the exact error needs, then check it.
        re_ = max(1, math.ceil(rb * (eb / (EPS / 2)) ** 0.25))
        e = exact_error(parts, t, re_, n) if re_ != rb else eb
        while e > EPS / 2:
            re_ += 1
            e = exact_error(parts, t, re_, n)
        print(f"{name} | {n} | {t} | {lam:.1f} | {rb} | {bound(rows, t, rb):.3g} / {eb:.3g} = {bound(rows, t, rb) / eb:.1f} "
              f"| {re_} (exact {e:.3g}) | {time.perf_counter() - start:.0f}", flush=True)


def scale(names, cap, order=ORDER, formula=suzuki4):
    print("model | qubits | terms | lambda1 t | rotations/step | work units | secs | r (bound <= eps/2) | T estimate")
    for name in names:
        build, t = LARGE[name]
        start = time.perf_counter()
        groups = build()
        n = len(groups[0][0][0])
        parts = ops(groups)
        terms = sum(len(p) for p in parts)
        lam = t * sum(abs(c) for p in parts for c in p.values())
        rot = sum(len(f) for f in formula(parts))
        try:
            rows, work = rows_of(parts, cap, order, formula)
        except certified.WorkCap:
            print(f"{name} | {n} | {terms} | {lam:.1f} | {rot} | over {cap} | {time.perf_counter() - start:.0f} | - | -", flush=True)
            continue
        r = steps_for(rows, t, EPS / 2, limit=10 ** 6)
        rotations = r * rot
        tcount = rotations * (3 * math.log2(rotations / (EPS / 2)) + 4)
        print(f"{name} | {n} | {terms} | {lam:.1f} | {rot} | {work} | {time.perf_counter() - start:.0f} | {r} | {tcount:.3g}",
              flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["tight", "scale"])
    ap.add_argument("--only", default="")
    ap.add_argument("--cap", type=int, default=60_000_000, help="units of work at which `scale` gives up")
    ap.add_argument("--order", type=int, default=ORDER, help="order of the bound's expansion in `scale`")
    ap.add_argument("--formula", type=int, choices=[2, 4], default=4, help="order of the Suzuki formula in `scale`")
    a = ap.parse_args(argv)
    table = MODELS if a.command == "tight" else LARGE
    names = [k for k in table if a.only == k] or [k for k in table if a.only in k]
    formula = suzuki4 if a.formula == 4 else suzuki2
    (tight if a.command == "tight" else lambda n: scale(n, a.cap, a.order, formula))(names)


if __name__ == "__main__":
    sys.exit(main())
