"""Patch spectral norms in the certified bound, for issues #276 and #277.

    OMP_NUM_THREADS=1 uv run --frozen --group dev python spikes/patch_norm.py entries [--width 8] [--rest patch]
    OMP_NUM_THREADS=1 uv run --frozen --group dev python spikes/patch_norm.py small [--only NAME]
    OMP_NUM_THREADS=1 uv run --frozen --group dev python spikes/patch_norm.py grid --only NAME --order 4

For fieldnotes/2026-12-24-patch-norm-bound-pilot.md. Not trusted code: nothing in
verify/ imports it.

The bound of verify/certified.py takes the norm of each row X_m of the expansion
and of each remainder piece, and uses the sum of absolute Pauli coefficients.
Here that norm is replaced by a patch norm: the strings of the operator are
shared out over a fixed family of windows (each at most a few qubits), equally
among the windows that contain a string's support, and the norm is the sum of
the spectral norms of the window operators, plus the absolute coefficient of
every string no window contains. By the triangle inequality this is an upper
bound on the spectral norm, and since each window's spectral norm is at most its
own Pauli norm, it is never above the Pauli norm.

The verifier's rounding allowance carries over unchanged. Each row and the
remainder come with a bound E_m on the summed error of their coefficients, and
for any norm N that is subadditive and at most the Pauli norm, as the patch norm
is, |N(computed) - N(exact)| <= E_m. So the bound is the same sum of
(N(X_m) + SAFETY E_m) / (m + 1), inflated by ROUNDING.

This file mirrors private internals of verify/certified.py (_expansion, whose
loop `expansion` copies, and _commutator, _add, _weight, _norm, _by_qubit,
_touching, _anticommute, _Work). When those change, change it to match:
tests/test_patch_norm.py checks that with the Pauli norm it reproduces the
verifier's rows, error bounds and formula bound exactly.

`rigorous_norm` turns numpy's floating-point eigenvalues into a proven upper
bound with an a posteriori residual and orthogonality check (see its docstring).

- entries: the five committed entries of the two 100-qubit tasks, old and new bound,
  the steps they imply, time and peak memory.
- small: soundness at up to 12 qubits, the new bound against the exact formula error.
- grid: units of work and both bounds for fourth-order Suzuki on 2D lattices at 100 qubits.
"""

import argparse
import json
import math
import pathlib
import resource
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "spikes")]
from verify import certified  # noqa: E402
import relevance_scale as rs  # noqa: E402
import v03_candidates as v3  # noqa: E402

EPS = 1e-3
U = 2.0 ** -53  # unit roundoff of IEEE doubles, round to nearest


def gamma(k):
    """gamma_k = k u / (1 - k u), the usual bound on the relative error of k roundings."""
    return k * U / (1 - k * U)


# --- the expansion of verify/certified.py with the norm as a parameter ---

def expansion(factors, H, order, work, H_error, piece):
    """The loop of certified._expansion, line for line, its error bookkeeping included, but with the rows kept as
    operators and each remainder piece handed to piece(ad, q) instead of having its norm taken.

    Returns (X, E, rest_error): X[m] is row m as {(x, z): coefficient}, E[m] bounds the summed error of its
    coefficients, and rest_error bounds that of the remainder pieces, each divided by its q!.
    """
    X = [{}] + [None] * (order - 1)
    E = [0.0] * order
    rest_error = 0.0
    for B in factors:
        weight = certified._weight(B)
        work.add(sum(len(x) for x in X if x))
        new = [None if x is None else dict(x) for x in X]
        new_E = list(E)
        for m, x in enumerate(X):
            if not x:
                continue
            ad, error = x, E[m]
            for q in range(1, order - m + 1):
                ad, rounding, grow = certified._commutator(B, ad, work, weight)
                error = grow * error + rounding
                if not ad:
                    break
                work.add(len(ad))
                if m + q == order:
                    piece(ad, q)
                    rest_error += error / math.factorial(q)
                else:
                    scale = 1.0 / math.factorial(q)
                    new[m + q], rounding = certified._add(new[m + q] or {}, ad, scale)
                    new_E[m + q] += scale * (1.0 + certified.U) * error + rounding
        new[0], rounding = certified._add(new[0], B)
        new_E[0] += rounding
        X, E = new, new_E
    X[0], rounding = certified._add(X[0], H, -1.0)
    E[0] += H_error + rounding
    return X, E, rest_error


def formula_expansion(factors, H, order, work, norm=certified._norm, rest_norm=None, H_error=0.0):
    """certified._expansion with `norm` for the rows and `rest_norm` for the remainder pieces: (rows, error bounds)."""
    rest_norm = rest_norm or norm
    rest = []
    X, E, rest_error = expansion(factors, H, order, work, H_error,
                                 lambda ad, q: rest.append(rest_norm(ad) / math.factorial(q)))
    return [norm(x or {}) for x in X] + [math.fsum(rest)], E + [rest_error]


def formula_rows(factors, H, order, work, norm=certified._norm, rest_norm=None):
    """certified.formula_rows, with `norm` for the rows and `rest_norm` for the remainder pieces."""
    return formula_expansion(factors, H, order, work, norm, rest_norm)[0]


def formula_bound(factors, H, order, work, H_error=0.0, norm=certified._norm, rest_norm=None):
    """certified.formula_bound, with `norm` for the rows and `rest_norm` for the remainder pieces."""
    rows, errors = formula_expansion(factors, H, order, work, norm, rest_norm, H_error)
    return scaled_bound(rows, 1, 1, errors)


def _exact_commutator(B, X):
    """certified._commutator in exact rationals: -i [P1, P2] = +-2 P1 P2 for anticommuting strings."""
    at, out = certified._by_qubit(X), {}
    for (x1, z1), cb in B.items():
        for x2, z2 in certified._touching(at, x1, z1):
            if not certified._anticommute(x1, z1, x2, z2):
                continue
            x3, z3 = x1 ^ x2, z1 ^ z2
            e = ((x1 & z1).bit_count() + (x2 & z2).bit_count() - (x3 & z3).bit_count()
                 + 2 * (z1 & x2).bit_count()) % 4
            # -2i i^e is 2 for e = 1 and -2 for e = 3
            c = (2 if e == 1 else -2) * cb * X[(x2, z2)]
            out[(x3, z3)] = out.get((x3, z3), 0) + c
    return {k: c for k, c in out.items() if c}


def exact_rows(factors, H, order):
    """The Pauli-norm rows with every coefficient an exact rational (the doubles of the input taken as they are)."""
    from fractions import Fraction as F
    factors = [{k: F(c) for k, c in B.items()} for B in factors]
    X = [{}] + [None] * (order - 1)
    rest = []
    for B in factors:
        new = [None if x is None else dict(x) for x in X]
        for m, x in enumerate(X):
            if not x:
                continue
            ad = x
            for q in range(1, order - m + 1):
                ad = _exact_commutator(B, ad)
                if not ad:
                    break
                f = F(1, math.factorial(q))
                if m + q == order:
                    rest.append(sum(abs(c) for c in ad.values()) * f)
                else:
                    tgt = new[m + q] if new[m + q] is not None else {}
                    for k, c in ad.items():
                        tgt[k] = tgt.get(k, 0) + c * f
                    new[m + q] = tgt
        for k, c in B.items():
            new[0][k] = new[0].get(k, 0) + c
        X = new
    for k, c in H.items():
        X[0][k] = X[0].get(k, 0) - F(c)
    return [sum((abs(c) for c in (x or {}).values()), F(0)) for x in X] + [sum(rest, F(0))]


# --- windows ---

def chain_windows(n, w, stride=1):
    """Contiguous runs of w qubits every `stride` qubits, in qubit order (Jordan-Wigner order for fermions)."""
    w = min(w, n)
    starts = sorted(set(range(0, n - w + 1, stride)) | {n - w})
    return [((1 << w) - 1) << i for i in starts]


def grid_windows(rows, cols, shapes, per_site=1):
    """Rectangles a x b of sites, every translate, with per_site qubits per site (row-major sites)."""
    out = set()
    for a, b in shapes:
        for r in range(rows - a + 1):
            for c in range(cols - b + 1):
                m = 0
                for i in range(r, r + a):
                    for j in range(c, c + b):
                        for s in range(per_site):
                            m |= 1 << (per_site * (i * cols + j) + s)
                out.add(m)
    return sorted(out)


class Patches:
    """A window family with an index from qubit to the windows that contain it."""

    def __init__(self, windows, rigorous=True, tiny=1e-12):
        self.windows, self.rigorous, self.tiny = list(windows), rigorous, tiny
        self.at = {}
        for k, m in enumerate(self.windows):
            q = 0
            while m >> q:
                if m >> q & 1:
                    self.at.setdefault(q, []).append(k)
                q += 1
        self.calls = self.matrices = 0
        self.seconds = 0.0
        self.max_dim = 0

    def split(self, op):
        """{window: [(x, z, share)]} and the absolute coefficients no window takes."""
        parts, loose = {}, []
        for (x, z), c in op.items():
            s = x | z
            low = (s & -s).bit_length() - 1
            ks = [k for k in self.at.get(low, ()) if s & ~self.windows[k] == 0]
            if not ks:
                loose.append(abs(c))
                continue
            share = c / len(ks)
            for k in ks:
                parts.setdefault(k, []).append((x, z, share))
        return parts, loose

    def norm(self, op):
        pauli = certified._norm(op)
        if pauli < self.tiny:
            # The rows that a fourth-order formula cancels hold only rounding residue: the Pauli norm will do.
            return pauli
        start = time.perf_counter()
        self.calls += 1
        parts, loose = self.split(op)
        norms = []
        for strings in parts.values():
            norms.append(self.window_norm(strings))
        out = math.fsum(norms + loose)
        self.seconds += time.perf_counter() - start
        # fsum of nonnegative numbers is correctly rounded: one more ulp keeps it an upper bound.
        return math.nextafter(out, math.inf) if self.rigorous else out

    def window_norm(self, strings):
        support = 0
        for x, z, _ in strings:
            support |= x | z
        qubits = [q for q in range(support.bit_length()) if support >> q & 1]
        M, l1 = local_matrix(strings, qubits)
        self.matrices += 1
        self.max_dim = max(self.max_dim, M.shape[0])
        if self.rigorous:
            return rigorous_norm(M, l1, len(strings))
        return float(np.max(np.abs(np.linalg.eigvalsh(M))))


def compress(m, qubits):
    return sum(1 << i for i, q in enumerate(qubits) if m >> q & 1)


_PARITY = {}


def parity_table(w):
    if w not in _PARITY:
        j = np.arange(1 << w)
        p = np.zeros(1 << w, dtype=np.int64)
        for b in range(w):
            p ^= (j >> b) & 1
        _PARITY[w] = p
    return _PARITY[w]


def local_matrix(strings, qubits):
    """The dense matrix of sum c i^|x&z| X^x Z^z on the given qubits, and the sum of |c|."""
    w = len(qubits)
    N = 1 << w
    j = np.arange(N)
    par = parity_table(w)
    lx = np.array([compress(x, qubits) for x, _, _ in strings], dtype=np.int64)
    lz = np.array([compress(z, qubits) for _, z, _ in strings], dtype=np.int64)
    # i^|x&z| times c is exact in complex doubles; the sign (-1)^|z & j| is exact too.
    coef = np.array([c * (1j ** (int(a) & int(b)).bit_count()) for (_, _, c), a, b in zip(strings, lx, lz)])
    # X^x Z^z |j> = (-1)^|z & j| |j ^ x>: entry (j ^ x, j)
    vals = coef[:, None] * (1 - 2 * par[np.bitwise_and.outer(lz, j)])
    idx = (np.bitwise_xor.outer(lx, j) * N + j).ravel()
    M = (np.bincount(idx, weights=vals.real.ravel(), minlength=N * N)
         + 1j * np.bincount(idx, weights=vals.imag.ravel(), minlength=N * N)).reshape(N, N)
    return M, math.fsum(abs(c) for _, _, c in strings)


def fro_upper(A):
    """An upper bound on the Frobenius norm of A as stored: the floating-point sum, inflated for its roundings."""
    s = float(np.sqrt(np.sum(np.abs(A) ** 2)))
    return s * (1 + gamma(A.size + 4))


def rigorous_norm(M, l1, terms):
    """A proven upper bound on the spectral norm of the exact Hermitian operator sum c P on the window.

    1. Building M: every entry of each row is one rounded product per string and a
       sum, so |A - M| <= gamma_{terms+3} |c|-weighted counts entrywise, and the
       error matrix E has every row sum at most gamma_{terms+3} l1. As
       ||E||_2 <= sqrt(||E||_1 ||E||_inf), ||A - M||_2 <= gamma_{terms+3} l1.
    2. numpy's eigh gives Q and lambda. With R = M Q - Q Lambda and G = Q*Q - I,
       M = (Q Lambda + R) Q^{-1}, so ||M|| <= (sqrt(1 + ||G||) mu + ||R||) / sqrt(1 - ||G||)
       when ||G|| < 1, with mu = max |lambda_i| (exact: the lambda_i are stored doubles).
    3. R and G are computed in floating point. A complex dot product of length N
       has error at most sqrt(2) gamma_{N+2} times the dot product of the absolute
       values; 2 gamma_{N+4} is used. The absolute products are computed in floating
       point too and inflated by (1 + gamma_{N+4}). Each spectral norm is bounded by
       the Frobenius norm of the computed matrix plus that of its error bound.
    """
    N = M.shape[0]
    build = gamma(terms + 3) * l1
    lam, Q = np.linalg.eigh(M)
    mu = float(np.max(np.abs(lam)))
    aQ = np.abs(Q)
    g = 2 * gamma(N + 4) * (1 + gamma(N + 4))
    R = M @ Q - Q * lam
    dR = g * (np.abs(M) @ aQ + aQ * np.abs(lam))
    r = fro_upper(R) + fro_upper(dR)
    G = Q.conj().T @ Q - np.eye(N)
    dG = g * (aQ.T @ aQ) + U * np.eye(N)
    o = fro_upper(G) + fro_upper(dG)
    if o >= 0.5:
        raise ArithmeticError("eigenvectors too far from orthonormal to certify")
    bound = (math.sqrt(1 + o) * mu + r) / math.sqrt(1 - o) + build
    return bound * (1 + 16 * U)


# --- the committed entries of the two 100-qubit tasks ---

ENTRIES = [
    "baseline-heisenberg-chain-100q-suzuki4-certified",
    "baseline-heisenberg-chain-100q-bm4-certified",
    "heisenberg-chain-100q-fitted-splitting",
    "baseline-hubbard-chain-100q-suzuki4-certified",
    "baseline-hubbard-chain-100q-bm4-certified",
]


def load_entry(sid):
    text = (ROOT / "submissions" / sid / "circuit.txt").read_text()
    parsed = certified.parse(text, sid)
    task = json.loads((ROOT / "suite" / "tasks" / (parsed["task_id"] + ".json")).read_text())
    return parsed["formula"], task


def scaled_bound(rows, r0, r, errors=None):
    """The per-step rows at r0 steps scaled to r steps (row m goes as tau^(m+1)), times r.

    With `errors`, the error bounds of the rows as from formula_expansion, each row carries the verifier's allowance
    SAFETY E_m, scaled as its row: every term of E_m is U times a product of m + 1 coefficients (H_error too, for
    m = 0), bar TINY terms, far below. At r = r0 this is the verifier's formula bound, times r0, to the last bit.
    """
    f = r0 / r
    errors = errors or [0.0] * len(rows)
    return r * (math.fsum((c + certified.SAFETY * e) * f ** (m + 1) / (m + 1)
                          for m, (c, e) in enumerate(zip(rows, errors))) * (1.0 + certified.ROUNDING))


def fewest_steps(rows, r0, per_step_words, target, errors=None):
    """Fewest r with r (formula bound + per_step_words) <= target."""
    ok = lambda r: scaled_bound(rows, r0, r, errors) + r * per_step_words <= target  # noqa: E731
    r = 1
    while not ok(r):
        if r > 10 ** 6:
            return None
        r = max(r + 1, int(r * 1.05))
    while r > 1 and ok(r - 1):
        r -= 1
    return r


def peak_mb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def combine(rows, pieces, row_name, rest_name):
    return list(rows[row_name]) + [math.fsum(p[rest_name] for p in pieces)]


def entries(widths, rest_stride, only, rigorous=True, stride=1):
    """Both bounds on the committed entries, from one expansion; rows patched with windows of each width in `widths`."""
    rest_width = widths[-1]
    print(f"rows: windows of {widths} qubits every {stride}; remainder pieces: "
          f"{'windows of %d every %d' % (rest_width, rest_stride) if rest_stride else 'Pauli norm only'}; "
          f"rigorous {rigorous}", flush=True)
    print("entry | steps | variant | formula bound | old / new | words | r (f <= eps/2) | r (own words) | "
          "secs (expansion + norms) | matrices | peak MB", flush=True)
    for sid in ENTRIES:
        if only and only not in sid:
            continue
        formula, task = load_entry(sid)
        n = task["target_qubits"]
        r0 = formula.steps
        # As certified.certify builds them.
        scale = 1.0 / r0
        H = {k: c * scale for k, c in certified.hamiltonian(task).items()}
        H_error = certified.hamiltonian_error(task, r0)
        factors = [{(x, z): c for x, z, c, _ in f} for f in formula.factors]
        words = math.fsum(certified.word_error(wd, c) + certified.word_slack(wd)
                          for f in formula.factors for _, _, c, wd in f)
        Ps = {f"w{w}": Patches(chain_windows(n, w, stride), rigorous=rigorous) for w in widths}
        Q = Patches(chain_windows(n, rest_width, rest_stride), rigorous=rigorous) if rest_stride else None
        t0 = time.perf_counter()
        norms_rows = {"pauli": certified._norm, **{k: P.norm for k, P in Ps.items()}}
        pieces_norms = {"pauli": certified._norm}
        if Q:
            pieces_norms["patch"] = Q.norm
        rows, pieces, errors = formula_rows_split(factors, H, formula.order, certified._Work(task["max_work"]),
                                                  norms_rows, pieces_norms, H_error)
        total = time.perf_counter() - t0
        base = total - sum(P.seconds for P in Ps.values()) - (Q.seconds if Q else 0.0)
        variants = [("Pauli norm (verifier)", "pauli", "pauli", 0.0, 0)]
        variants += [(f"rows by windows of {k[1:]}", k, "pauli", P.seconds, P.matrices) for k, P in Ps.items()]
        if Q:
            k = f"w{rest_width}"
            variants.append((f"rows and pieces by windows of {rest_width}", k, "patch", Ps[k].seconds + Q.seconds,
                             Ps[k].matrices + Q.matrices))
        # The same error bounds serve every norm: see the module docstring.
        old = combine(rows, pieces, "pauli", "pauli")
        bo = scaled_bound(old, r0, r0, errors)
        for label, rn, pn, secs, mats in variants:
            v = combine(rows, pieces, rn, pn)
            b = scaled_bound(v, r0, r0, errors)
            r1 = fewest_steps(v, r0, 0.0, EPS / 2, errors)
            r2 = fewest_steps(v, r0, words, EPS, errors)
            print(f"{sid} | {r0} | {label} | {b:.4g} | {bo / b:.2f} | {r0 * words:.3g} | {r1} | {r2} | "
                  f"{base:.0f} + {secs:.0f} | {mats} | {peak_mb():.0f}", flush=True)
            print("  rows:", " ".join(f"{c:.3g}" for c in v), flush=True)


def formula_rows_split(factors, H, order, work, row_norms, piece_norms, H_error=0.0):
    """One expansion as in formula_rows, every norm of `row_norms` taken of each row and every norm of
    `piece_norms` of each remainder piece: ({name: [row norms]}, [{name: piece norm / q!}], error bounds),
    the error bounds those of formula_expansion, which hold for every norm."""
    rows, pieces = {}, []
    X, E, rest_error = expansion(
        factors, H, order, work, H_error,
        lambda ad, q: pieces.append({k: f(ad) / math.factorial(q) for k, f in piece_norms.items()}))
    for x in X:
        for k, f in row_norms.items():
            rows.setdefault(k, []).append(f(x or {}))
    return rows, pieces, E + [rest_error]


# --- small systems: soundness against the exact error ---

def hubbard_chain(sites, hop=1.0, u=2.0):
    """The Hubbard chain of the board: a 1 x sites grid in the layout of suite/generate/build_suite.py."""
    return v3.fermi_hubbard_grid(1, sites, hop, u)


SMALL = {
    # name: (builder, t, windows(n), n)
    "heisenberg-chain-8": (lambda: rs.chain(8), 0.4, lambda n, w: chain_windows(n, w)),
    "heisenberg-chain-10": (lambda: rs.chain(10), 0.4, lambda n, w: chain_windows(n, w)),
    "hubbard-chain-8": (lambda: hubbard_chain(4), 0.97, lambda n, w: chain_windows(n, w)),
    "hubbard-chain-10": (lambda: hubbard_chain(5), 0.97, lambda n, w: chain_windows(n, w)),
    "heisenberg-3x3": (lambda: rs.heisenberg_grid(3, 3), 0.4, lambda n, w: grid_windows(3, 3, [(2, 2), (2, 3), (3, 2)])),
    "heisenberg-3x4": (lambda: rs.heisenberg_grid(3, 4), 0.4,
                       lambda n, w: grid_windows(3, 4, [(2, 3), (3, 2), (2, 4), (3, 3)])),
    "tfim-3x4": (lambda: rs.tfim_grid(3, 4), 0.4, lambda n, w: grid_windows(3, 4, [(2, 3), (3, 2), (2, 4), (3, 3)])),
    "hubbard-2x3": (lambda: v3.fermi_hubbard_grid(2, 3), 0.97, lambda n, w: chain_windows(n, w)),
    "heisenberg-chain-12": (lambda: rs.chain(12), 0.4, lambda n, w: chain_windows(n, w)),
    "hubbard-chain-12": (lambda: hubbard_chain(6), 0.97, lambda n, w: chain_windows(n, w)),
}


def parts_of(name):
    groups = SMALL[name][0]()
    n = len(groups[0][0][0])
    return rs.ops(groups), n


def unit_rows(parts, order, norm=certified._norm, rest_norm=None):
    H = {}
    for p in parts:
        for q, c in p.items():
            H[q] = H.get(q, 0.0) + c
    return formula_rows(rs.suzuki4(parts), H, order, certified._Work(10 ** 10), norm, rest_norm)


def dense_error(parts, n, t, r):
    """||S^r - e^{-iHt}|| from dense matrices: each rotation applied to the identity, the step raised to r.

    Above 10 qubits, the matrix-free Lanczos estimate of spikes/relevance_scale.py instead.
    """
    if n > 10:
        return rs.exact_error(parts, t, r, n)
    from scipy.linalg import eigh
    P = rs.Paulis(n)
    N = 1 << n
    H = np.zeros((N, N), dtype=complex)
    for p in parts:
        for k, c in p.items():
            perm, ph = P.act(k)
            H[P.idx, perm] += c * ph
    w, V = eigh(H)
    exact = (V * np.exp(-1j * t * w)) @ V.conj().T
    del H
    S = np.eye(N, dtype=complex)
    for f in rs.suzuki4(parts):
        for k, c in f.items():
            perm, ph = P.act(k)
            a = c * t / r
            S = math.cos(a) * S - 1j * math.sin(a) * ph[:, None] * S[perm, :]
    S = np.linalg.matrix_power(S, r)
    return float(np.linalg.norm(S - exact, 2))


def dense_norm(op, n):
    """The spectral norm of the whole operator, from its 2^n x 2^n matrix."""
    if not op:
        return 0.0
    M, _ = local_matrix([(x, z, c) for (x, z), c in op.items()], list(range(n)))
    return float(np.max(np.abs(np.linalg.eigvalsh(M))))


def small(names, order, width, steps):
    """At each step count from 1 to the fewest the exact error needs (and any in `steps`), both bounds against it."""
    print(f"order {order}, chain window width {width}")
    print("model | qubits | t | r | exact error | new bound | old bound | new/exact | old/exact | check")
    for name in names:
        build, t, wins = SMALL[name]
        start = time.perf_counter()
        parts, n = parts_of(name)
        P = Patches(wins(n, width))
        checked_norms = []

        def checked(op):
            # Every patch norm against the exact spectral norm of the operator it replaces.
            pn = P.norm(op)
            if n <= 10:
                sn = dense_norm(op, n)
                checked_norms.append((certified._norm(op), pn, sn))
                assert pn >= sn * (1 - 1e-12), (name, pn, sn)
            return pn
        H = {}
        for p in parts:
            for q, c in p.items():
                H[q] = H.get(q, 0.0) + c
        norms = {"pauli": certified._norm, "patch": checked}
        # The rows alone, as spikes/relevance_scale.py bounds them: the allowance only raises the bound.
        rows, pieces, _ = formula_rows_split(rs.suzuki4(parts), H, order, certified._Work(10 ** 10), norms, norms)
        old, new = combine(rows, pieces, "pauli", "pauli"), combine(rows, pieces, "patch", "patch")
        rb_new = rs.steps_for(new, t, EPS / 2)
        rb_old = rs.steps_for(old, t, EPS / 2)
        re_, r, seen = None, 0, set()
        while re_ is None or r < max(steps, default=0):
            r += 1
            e = dense_error(parts, n, t, r)
            bn, bo = rs.bound(new, t, r), rs.bound(old, t, r)
            # The Lanczos estimate above 10 qubits is a Ritz value, a lower estimate: ask for a 1% margin there.
            ok = bn >= e * (1.01 if n > 10 else 1.0)
            print(f"{name} | {n} | {t} | {r} | {e:.4g} | {bn:.4g} | {bo:.4g} | {bn / e:.2f} | {bo / e:.2f} | "
                  f"{'ok' if ok else 'VIOLATED'}", flush=True)
            assert ok, (name, r, bn, e)
            if e <= EPS / 2 and re_ is None:
                re_ = r
        lead = next((m for m, c in enumerate(old) if c > 1e-9), None)
        line = (f"{name} | steps to eps/2: exact {re_}, new bound {rb_new}, old bound {rb_old} | "
                f"leading row {lead}: Pauli {old[lead]:.4g}, patch {new[lead]:.4g}")
        if n <= 10 and lead < order:
            # the rows are the last order + 1 norms taken; the full spectral norm of the leading row:
            full_rows = [sn for _, _, sn in checked_norms[-order:]]
            line += f", full spectral {full_rows[lead]:.4g}; {len(checked_norms)} patch norms checked against dense"
        print(line + f" | {time.perf_counter() - start:.0f} s", flush=True)


# --- 2D lattices at 100 qubits ---

def heisenberg_grid_xyz(rows, cols, seed=rs.RNG_SEED):
    """The same disordered 2D Heisenberg model in three commuting groups: every XX bond, every YY bond, and ZZ with the field."""
    groups = rs.heisenberg_grid(rows, cols, seed)
    bonds = [t for g in groups[:-1] for t in g]
    by = {g: [(p, c) for p, c in bonds if g in p] for g in "XY"}
    return [by["X"], by["Y"], [(p, c) for p, c in bonds if "Z" in p] + groups[-1]]


GRIDS = {
    # name: (builder, t, windows)
    "heisenberg-10x10": (lambda: rs.heisenberg_grid(10, 10), 0.4,
                         lambda: grid_windows(10, 10, [(2, 3), (3, 2), (2, 4), (4, 2), (3, 3)])),
    "hubbard-10x5": (lambda: v3.fermi_hubbard_grid(10, 5), 0.97, lambda: chain_windows(100, 10)),
    "heisenberg-xyz-10x10": (lambda: heisenberg_grid_xyz(10, 10), 0.4,
                             lambda: grid_windows(10, 10, [(2, 3), (3, 2), (2, 4), (4, 2), (3, 3)])),
    "heisenberg-xyz-6x6": (lambda: heisenberg_grid_xyz(6, 6), 0.4,
                           lambda: grid_windows(6, 6, [(2, 3), (3, 2), (2, 4), (4, 2), (3, 3)])),
    "heisenberg-xyz-4x4": (lambda: heisenberg_grid_xyz(4, 4), 0.4,
                           lambda: grid_windows(4, 4, [(2, 3), (3, 2), (2, 4), (4, 2), (3, 3)])),
    "heisenberg-6x6": (lambda: rs.heisenberg_grid(6, 6), 0.4,
                       lambda: grid_windows(6, 6, [(2, 3), (3, 2), (2, 4), (4, 2), (3, 3)])),
    "heisenberg-4x4": (lambda: rs.heisenberg_grid(4, 4), 0.4,
                       lambda: grid_windows(4, 4, [(2, 3), (3, 2), (2, 4), (4, 2), (3, 3)])),
}


def grid(names, order, cap, patch, formula):
    print(f"order {order}, cap {cap}, formula {formula}")
    print("model | qubits | terms | factors | work | old secs | r old (eps/2) | r new | patch secs | peak MB")
    for name in names:
        build, t, wins = GRIDS[name]
        groups = build()
        n = len(groups[0][0][0])
        parts = rs.ops(groups)
        fs = rs.suzuki4(parts) if formula == 4 else rs.suzuki2(parts)
        H = {}
        for p in parts:
            for q, c in p.items():
                H[q] = H.get(q, 0.0) + c
        start = time.perf_counter()
        work = certified._Work(cap)
        try:
            old = formula_rows(fs, H, order, work)
        except certified.WorkCap:
            print(f"{name} | {n} | {len(H)} | {len(fs)} | over {cap} | {time.perf_counter() - start:.0f} | - | - | - | "
                  f"{peak_mb():.0f}", flush=True)
            continue
        t_old = time.perf_counter() - start
        ro = rs.steps_for(old, t, EPS / 2, limit=10 ** 6)
        rot = ro * sum(len(f) for f in fs)
        # T gates as in spikes/relevance_scale.py: 3 log2(1/precision) + 4 a rotation, half of epsilon for the words
        tcount = rot * (3 * math.log2(rot / (EPS / 2)) + 4)
        line = f"{name} | {n} | {len(H)} | {len(fs)} | {work.done} | {t_old:.0f} | {ro} (T ~ {tcount:.2g})"
        if patch:
            P = Patches(wins())
            new = formula_rows(fs, H, order, certified._Work(cap), norm=P.norm)
            rn = rs.steps_for(new, t, EPS / 2, limit=10 ** 6)
            line += f" | {rn} | {P.seconds:.0f}"
            print("  rows new:", " ".join(f"{c:.3g}" for c in new), flush=True)
        else:
            line += " | - | -"
        print("  rows old:", " ".join(f"{c:.3g}" for c in old), flush=True)
        print(line + f" | {peak_mb():.0f}", flush=True)


def exact(names, order):
    """The verifier's rows in doubles against the same rows in exact rationals: deviation and time."""
    print("model | qubits | order | float secs | exact secs | largest relative deviation of a row above 1e-9 | of the bound")
    for name in names:
        parts, n = parts_of(name)
        H = {}
        for p in parts:
            for q, c in p.items():
                H[q] = H.get(q, 0.0) + c
        fs = rs.suzuki4(parts)
        t0 = time.perf_counter()
        a = formula_rows(fs, H, order, certified._Work(10 ** 10))
        t1 = time.perf_counter()
        b = exact_rows(fs, H, order)
        t2 = time.perf_counter()
        dev = max(float(abs(x - y) / y) for x, y in zip(a, b) if y > 1e-9)
        ba = math.fsum(x / (m + 1) for m, x in enumerate(a))
        bb = sum(y / (m + 1) for m, y in enumerate(b))
        print(f"{name} | {n} | {order} | {t1 - t0:.1f} | {t2 - t1:.1f} | {dev:.2g} | {float(abs(ba - bb) / bb):.2g}",
              flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["entries", "small", "grid", "exact"])
    ap.add_argument("--only", default="")
    ap.add_argument("--width", type=int, default=8, help="window width in qubits on chains")
    ap.add_argument("--widths", default="", help="in `entries`, several window widths for the rows, comma-separated")
    ap.add_argument("--stride", type=int, default=1, help="qubits between the starts of chain windows")
    ap.add_argument("--rest-stride", type=int, default=0,
                    help="in `entries`, also patch the remainder pieces, with windows this far apart (0: no)")
    ap.add_argument("--plain", action="store_true", help="floating-point eigenvalues without the rigorous bound")
    ap.add_argument("--order", type=int, default=6)
    ap.add_argument("--cap", type=int, default=60_000_000)
    ap.add_argument("--formula", type=int, choices=[2, 4], default=4)
    ap.add_argument("--patch", action="store_true", help="in `grid`, also compute the patch-norm bound")
    ap.add_argument("--steps", default="", help="in `small`, extra step counts to check, comma-separated")
    a = ap.parse_args(argv)
    if a.command == "entries":
        entries([int(w) for w in a.widths.split(",") if w] or [a.width], a.rest_stride, a.only, rigorous=not a.plain,
                stride=a.stride)
    elif a.command == "small":
        names = [k for k in SMALL if a.only == k] or [k for k in SMALL if a.only in k]
        small(names, a.order, a.width, [int(s) for s in a.steps.split(",") if s])
    elif a.command == "exact":
        exact([k for k in SMALL if a.only == k] or [k for k in SMALL if a.only in k], a.order)
    else:
        names = [k for k in GRIDS if a.only == k] or [k for k in GRIDS if a.only in k]
        grid(names, a.order, a.cap, a.patch, a.formula)


if __name__ == "__main__":
    sys.exit(main())
