"""Block-encoding estimates at about 50 orbitals, with no measurement: Pauli strings against double factorization.

For fieldnotes/2026-12-26-block-encoding-estimates-pilot.md, whose criteria section fixes every rule used here.
Nothing here is built as a circuit at 50 orbitals: the T-counts come from a cost model whose parts are the
circuits of `double_factorization.py`, and `validate` checks the model against those circuits on H4 to H8.

- `validate`: V1 (Pauli strings), V2 (T-counts of the built circuits), V3 (angle error against
  `select_rotations.certify`), in about a minute.
- `femoco --fcidump FILE`: V4 and the three encodings on FeMoco. FILE is `FeMoCo_reiher_dense.fcidump` from
  `integrals.zip` of Zenodo record 17066718, read as numbers only. Minutes, and about 2 GB.
- `h50`: the 50-atom chain, from closed-form integrals. Minutes, and about 2 GB.
- `report`: prints the saved figures.

Each run adds its figures to `be_estimates_results.json` next to this file.

The model was corrected after PR 383 (`fieldnotes/2026-12-26-block-encoding-model-against-built-circuits.md`):
`reflected` now counts what `double_factorization.encode_reflected(..., lean=True)` builds, both spins rotated
and 8 or 4 T per controlled swap, and meets it gate for gate; `reflected_383` keeps the merged figures, and
`unitary_plain(..., swaps=("toffoli",))` those of Pauli strings. `be_reconcile.py` recosts the saved instances.
"""

import argparse
import hashlib
import json
import math
import pathlib
import re
import sys
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import double_factorization as df  # noqa: E402
import lookup_pilot  # noqa: E402

RESULTS = HERE / "be_estimates_results.json"
EPS, EPS_COEF, EPS_TRUNC, EPS_JOINT = 0.01, 0.001, 0.006, 0.009
CUT = 1e-10
SENSITIVITY = (12, 16, 20, 24, 28)


# --- integrals ---

def read_fcidump(path):
    """(h, g, constant, orbitals, electrons) from an FCIDUMP file, with the 8-fold symmetry filled in.

    Only the header's NORB and NELEC and the table of numbers are read. Every listed entry must agree with
    the filled tensor, so a file with two values for one integral is refused.
    """
    text = pathlib.Path(path).read_text()
    end = re.search(r"&END|/\s*\n", text)
    head, body = text[:end.start()], text[end.end():]
    n = int(re.search(r"NORB\s*=\s*(\d+)", head, re.I).group(1))
    electrons = int(re.search(r"NELEC\s*=\s*(\d+)", head, re.I).group(1))
    rows = np.array(body.split(), dtype=float).reshape(-1, 5)
    v, (i, j, k, l) = rows[:, 0], rows[:, 1:].astype(int).T
    assert (rows[:, 1:] == np.array([i, j, k, l]).T).all() and i.max() <= n and l.min() >= 0
    two, one, const = (k > 0) & (l > 0), (i > 0) & (k == 0) & (l == 0), (i == 0) & (j == 0) & (k == 0) & (l == 0)
    assert (two | one | const).all() and const.sum() <= 1
    g, h = np.zeros((n,) * 4), np.zeros((n, n))
    a, b, c, d, x = i[two] - 1, j[two] - 1, k[two] - 1, l[two] - 1, v[two]
    for p, q, r, s in ((a, b, c, d), (b, a, c, d), (a, b, d, c), (b, a, d, c),
                       (c, d, a, b), (d, c, a, b), (c, d, b, a), (d, c, b, a)):
        g[p, q, r, s] = x
    h[i[one] - 1, j[one] - 1] = v[one]
    h[j[one] - 1, i[one] - 1] = v[one]
    assert np.array_equal(g[a, b, c, d], x) and np.array_equal(h[i[one] - 1, j[one] - 1], v[one])
    return h, g, float(v[const].sum()), n, electrons


def hydrogen_chain(n, spacing=1.0):
    """`double_factorization.hydrogen_chain` with the same formulas, in blocks, so 50 atoms fit in memory."""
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
    g = np.zeros((n,) * 4)
    m = 3 * n
    for i in range(m):  # rows (i, j) of the spike's V for one primitive i, all j
        rows = slice(i * m, (i + 1) * m)
        pr = pf[rows, None]
        pq = pr + pf
        V = 2 * math.pi ** 2.5 / (pr * pf * np.sqrt(pq)) * boys(pr * pf / pq * (Pf[rows, None] - Pf) ** 2)
        V = (V * w).reshape(m, n, 3, n, 3).sum(axis=(2, 4)) * w[rows, None, None]
        g[i // 3] += V.reshape(n, 3, n, n).sum(axis=1)
    ev, evec = np.linalg.eigh(s)
    X = evec / np.sqrt(ev) @ evec.T
    return X @ t @ X, np.einsum("abcd,ap,bq,cr,ds->pqrs", g, X, X, X, X, optimize=True)


# --- Pauli strings, through Majorana monomials ---

def pauli_parts(h, g):
    """Coefficients of H minus its constant on Majorana monomials, as [(array, copies)].

    H = sum h_pq E_pq + 1/2 sum g_pqrs (E_pq E_rs - delta_qr E_ps), real, with 8-fold symmetric g. Each
    monomial is one Jordan-Wigner string (up to a phase), so these are the Pauli coefficients: one-body
    i g_p0 g_q1 for each spin, opposite spins for every (p, q, r, s), same spin for p > r and s > q
    (Koridon et al., arXiv:2103.14753, eq. 11, gives the same 1-norm). Checked against
    `double_factorization.pauli_strings` in V1.
    """
    n = len(h)
    one = 0.5 * (h - 0.5 * np.einsum("prrq->pq", g) + np.einsum("pqrr->pq", g))
    idx = np.arange(n)
    mask = (idx[:, None, None, None] > idx[None, None, :, None]) & (idx[None, None, None, :] > idx[None, :, None, None])
    same = ((g - g.transpose(0, 3, 2, 1)) / 4)[mask]
    return [(one.ravel(), 2), ((g / 4).ravel(), 1), (same, 2)]


def pauli_norm(h, g):
    return math.fsum(c * float(np.abs(a).sum()) for a, c in pauli_parts(h, g))


def standard(h1, g):
    """h from the h1 = h - 1/2 sum_r g_prrq of `double_factorization`."""
    return h1 + 0.5 * np.einsum("prrq->pq", g)


def pauli_strings(h, g, budget=0.0):
    """(alpha, number of strings, 1-norm dropped): strings above CUT, the smallest dropped while their sum <= budget."""
    mags = np.concatenate([np.repeat(np.abs(a[np.abs(a) > CUT]), c) for a, c in pauli_parts(h, g)])
    mags.sort()
    drop = int(np.searchsorted(np.cumsum(mags), budget, side="right")) if budget else 0
    return math.fsum(mags[drop:]), len(mags) - drop, math.fsum(mags[:drop])


# --- double factorization ---

def factors(h, g):
    """(w, f, U, L, h1): g = sum_t w_t L_t (x) L_t with L_t = U_t diag(f_t) U_t^T, weights ascending."""
    n = len(h)
    w, vec = np.linalg.eigh(g.reshape(n * n, n * n))
    L = vec.T.reshape(-1, n, n)
    L = (L + L.transpose(0, 2, 1)) / 2
    f, U = np.linalg.eigh(L)
    return w, f, U, L, h - 0.5 * np.einsum("prrq->pq", g)


def drop_bounds(w, f, L):
    """An upper bound on the Pauli 1-norm of each two-body part (w/2) E(L)^2, without the n^4 tensor."""
    tr, S = np.trace(L, axis1=1, axis2=2), np.abs(L).sum(axis=(1, 2))
    one = np.abs(L * tr[:, None, None] - 0.5 * L @ L).sum(axis=(1, 2))
    return np.abs(w) * (one + 0.5 * S ** 2)


def truncate(w, f, L, budget=EPS_TRUNC):
    """Indices of the kept factors: from the smallest |weight| up, drop while the bounds sum to at most budget."""
    order = np.argsort(np.abs(w))
    bound = drop_bounds(w[order], f[order], L[order])
    drop = int(np.searchsorted(np.cumsum(bound), budget, side="right"))
    return np.sort(order[drop:]), math.fsum(bound[:drop])


def quantised(t, b):
    return -4 * math.pi * np.round(-np.asarray(t) * (1 << b) / (4 * math.pi)) / (1 << b)


def whole_basis(plan, n, b):
    """The rotation that the spike's Givens plan implements with b-bit angles (exact if b is None), up to a sign per column."""
    Q = np.eye(n)
    for p, t in reversed(plan):
        t = t if b is None else float(quantised(t, b))
        c, s = math.cos(t), math.sin(t)
        Q[[p, p + 1]] = np.array([[c, -s], [s, c]]) @ Q[[p, p + 1]]
    return Q


def one_orbital(V, b):
    """Columns of V rebuilt from n - 1 Givens rotations on planes (0, 1), (1, 2), ... applied to mode 0, angles on b bits.

    V has unit columns; so has the result, exactly. With b None the columns come back up to rounding.
    """
    n = V.shape[0]
    tail = np.sqrt(np.maximum(np.cumsum((V ** 2)[::-1], axis=0)[::-1], 0))
    theta = np.arctan2(tail[1:], V[:-1])
    theta[-1] = np.arctan2(V[-1], V[-2])
    if b is not None:
        theta = quantised(theta, b)
    out, run = np.empty_like(V), np.ones(V.shape[1])
    for p in range(n - 1):
        out[p] = run * np.cos(theta[p])
        run = run * np.sin(theta[p])
    out[-1] = run
    return out


class Encoded:
    """The operator a rotated encoding implements, for the kept factors: 'whole' (plain) or 'one' (one-orbital).

    Encoded: E(one~) + sum_kept [(w/2) E(M_t)^2 - w sum(f) E(M_t)], with M_t = Q diag(f) Q^T rebuilt from the
    quantised rotations, against H = E(h1) + sum_all (w/2) E(L_t)^2. `error(b)` is the Pauli 1-norm of the
    difference, the identity left out.
    """

    def __init__(self, w, f, U, L, h1, g, keep, kind):
        n = len(h1)
        self.n, self.kind, self.g, self.h1 = n, kind, g.reshape(n * n, n * n), h1
        self.w, self.f, self.L = w[keep], f[keep], L[keep].reshape(len(keep), n * n)
        self.one = h1 + np.einsum("t,t,tp->p", self.w, self.f.sum(1), self.L).reshape(n, n)
        e, Ue = np.linalg.eigh(self.one)
        self.parts = [(e, Ue)] + [(f[t], U[t]) for t in keep]
        self.plans = [df.givens(V) for _, V in self.parts] if kind == "whole" else None

    def rebuilt(self, i, b):
        f_t, V = self.parts[i]
        Q = whole_basis(self.plans[i], self.n, b) if self.kind == "whole" else one_orbital(V, b)
        return (Q * f_t) @ Q.T

    def error(self, b):
        n = self.n
        one_q = self.rebuilt(0, b)
        M = np.array([self.rebuilt(i, b) for i in range(1, len(self.parts))]).reshape(-1, n * n)
        dg = (M.T @ (self.w[:, None] * M) - self.g).reshape((n,) * 4)
        dh1 = one_q - self.one - np.einsum("t,t,tp->p", self.w, self.f.sum(1), M - self.L).reshape(n, n)
        dg = (dg + dg.transpose(1, 0, 2, 3) + dg.transpose(0, 1, 3, 2) + dg.transpose(1, 0, 3, 2)) / 4
        dg = (dg + dg.transpose(2, 3, 0, 1)) / 2
        return pauli_norm(standard((dh1 + dh1.T) / 2, dg), dg)


def df_model(w, f, L, h1, keep):
    """What the cost model needs from a factorization: alphas and group sizes, in the spike's conventions."""
    one = h1 + np.einsum("t,t,tpq->pq", w[keep], f[keep].sum(1), L[keep])
    e = np.linalg.eigvalsh(one)
    alpha0 = float(np.abs(e).sum())
    sizes, plain = [2 * len(e)], alpha0
    for t in keep[np.argsort(-w[keep])]:  # the spike's order: largest weight first after the one-body group
        x = np.repeat(f[t], 2)
        c = np.abs(w[t] * np.outer(x, x) / 4)[np.tril_indices(len(x), -1)]
        c = c[c > CUT]
        if len(c):
            sizes.append(len(c))
            plain += math.fsum(c)
    reflected = alpha0 + math.fsum(abs(float(w[t])) * np.abs(f[t]).sum() ** 2 / 4 for t in keep)
    return {"alpha_plain": plain, "alpha_reflected": reflected, "alpha_one_body": alpha0, "sizes": sizes,
            "factors": int(len(keep))}


# --- the cost model ---

def ceil_div(a, b):
    return -(-a // b)


def ui(k, d):
    """ANDs of `oracles.unary_iteration` over k index bits and d items."""
    return sum(ceil_div(d, 1 << (k - level)) for level in range(1, k))


def spike_lookup(k, d, w):
    """ANDs of `Builder.lookup` in the spike: its choice of blocks, the load, the swaps and the measured erasure of the junk."""
    _, s, se = min((lookup_pilot.published_formula(d, w, s, se), s, se) for s in range(k - 1) for se in range(1, k - 1))
    if not s:
        return ui(k, d)
    B, Be = 1 << s, 1 << se
    blocks = ceil_div(d, B)
    return ui(k - s, blocks) + w * (B - 1) + (Be - 2) + ui(k - se, ceil_div(blocks * B, Be))


def spike_erase(k, d):
    s = min(range(1, k - 1), key=lambda s: math.ceil(d / (1 << s)) + (1 << s))
    return (1 << s) - 2 + ui(k - s, ceil_div(d, 1 << s))


def layout(sizes, rotated):
    """(kt, kp, k, items) of `encode`: the index split and the length of the item list."""
    kt = max(3, math.ceil(math.log2(len(sizes)))) if rotated else 0
    kp = max(3 - kt, math.ceil(math.log2(max(sizes))))
    return kt, kp, kt + kp, ((len(sizes) - 1) << kp) + sizes[-1]


def measured_plain(sizes, n_sys, mu, b=None, flips=True):
    """T of `encode` as the spike counts it (4 per AND, measured uncomputation free), without the gradient state."""
    rotated = b is not None
    kt, kp, k, d = layout(sizes, rotated)
    width = 1 + n_sys * (2 if flips else 1)
    ands = spike_lookup(k, 1 << k, k + mu) + mu + k + spike_lookup(k, d, width) + spike_erase(k, d) + spike_erase(k, 1 << k)
    if rotated:
        G = (n_sys // 2) * (n_sys // 2 - 1) // 2
        ands += spike_lookup(kt, len(sizes), G * b) + spike_erase(kt, len(sizes)) + 2 * 4 * G * (b - 1)
    return 4 * ands


SWAP_T = {**df.SWAP_T, "toffoli": 7}  # "toffoli": a 7-T Toffoli, as PR 383 counted; the check's gate set has none
BUILDABLE = ("clean", "kept")


def pair(k, d, w, s, swap="clean"):
    """T of a lookup and its exact inverse, blocks of 2^s words, junk kept in between.

    8 T per AND and its AND_UNC, and SWAP_T[swap] per controlled swap each way. swap="toffoli" is the
    count of PR 383 (7 T); "clean" (8 T) and "kept" (4 T, a qubit per swap) are what
    `double_factorization.Builder` builds and `select_rotations.certify` checks.
    """
    return 2 * (8 * ui(k - s, ceil_div(d, 1 << s)) + SWAP_T[swap] * w * ((1 << s) - 1))


def held(k, w, s, swap):
    """Qubits a lookup holds while its output is in use: output, junk words, kept swap qubits or the clean one.

    "toffoli" counts the output and junk words only, as PR 383 did. Work qubits are freed after each load,
    so the callers add the largest work register once.
    """
    q = w << s
    if swap == "toffoli":
        return q
    if s and swap == "kept":
        q += w * ((1 << s) - 1)
    return q + (1 if s and swap == "clean" else 0)


def best(lookups, fixed_t, fixed_q, cap=None, swaps=BUILDABLE):
    """Minimum T over the block sizes and swap kinds of the lookups [(k, d, w, copies)], peak qubits at most cap.

    Ties go to fewer qubits, then to the smaller block, as `Builder(blocks="min_t")` breaks them.
    """
    import itertools
    options = []
    for k, d, w, c in lookups:
        opts = sorted((c * pair(k, d, w, s, sw), held(k, w, s, sw), s, sw) for s in range(0, k) for sw in swaps)
        # keep only choices not dominated in (T, qubits)
        front, q_min = [], None
        for t, q, s, sw in opts:
            if q_min is None or q < q_min:
                front.append((t, q, s, sw))
                q_min = q
        options.append(front)
    top = None
    for combo in itertools.product(*options):
        t = fixed_t + sum(x[0] for x in combo)
        q = fixed_q + sum(x[1] for x in combo)
        if (cap is None or q <= cap) and (top is None or t < top[0]):
            top = (t, q, [x[2] for x in combo], [x[3] for x in combo])
    return top


def mu_for(alpha, share):
    return max(1, math.ceil(math.log2(alpha / share)))


def unitary_plain(sizes, n_sys, alpha, b=None, flips=True, cap=None, swaps=BUILDABLE, mu=None):
    """Pauli strings (b None) or plain double factorization, with no measurement: (T, qubits, blocks, mu).

    swaps=("toffoli",) gives the figures of PR 383.
    """
    rotated = b is not None
    mu = mu or mu_for(alpha, EPS_COEF)
    kt, kp, k, d = layout(sizes, rotated)
    width = 1 + n_sys * (2 if flips else 1)
    lookups = [(k, 1 << k, k + mu, 1), (k, d, width, 1)]
    t, q = 8 * (mu + k), n_sys + k + mu + mu + k + (k - 1)
    if rotated:
        G = (n_sys // 2) * (n_sys // 2 - 1) // 2
        lookups.append((kt, len(sizes), G * b, 1))
        t += 2 * 4 * G * 8 * (b - 1)
        q += b + b - 1
    top = best(lookups, t, q, cap, swaps)
    if top is None:
        return None
    T, Q, s, sw = top
    return {"T": T, "qubits": Q, "blocks": s, "swaps": sw, "mu": mu, "index": k}


def reflected(n, factor_count, alpha, b, cap=None, *, mu=None, spin="both", swaps=BUILDABLE, stages=False):
    """Double factorization with the reflection and one-orbital rotations, no measurement: (T, qubits, ...).

    spin="both" is what `double_factorization.encode_reflected(..., lean=True)` builds: each label rotates
    orbital 0 of both spins, 64 (n - 1)(b - 1) T per half, and one AND sends Z to the spin read, 8 T.
    spin="swap" is the count of PR 383: n controlled swaps of the spin registers each way, then one spin
    rotated, 32 (n - 1)(b - 1) + 2 n SWAP_T + 16 per half. The check cannot follow a swap of system qubits
    controlled by a label, so that variant is not built. mu = (outer, inner) coin bits, by default from
    the coefficient budget; stages=True adds the T of each part, in the parts of the built circuit's tally.
    """
    ng = factor_count + 1
    k1, kk = max(2, math.ceil(math.log2(ng))), max(1, math.ceil(math.log2(n)))
    mu1, mu2 = mu or (mu_for(alpha, EPS_COEF / 2), mu_for(4 * alpha, EPS_COEF / 2))
    d_in, d_ang, w_ang = ng << kk, ((ng - 1) << kk) + n, (n - 1) * b + 2
    m = kk + mu2 + 1
    lookups = [(k1, 1 << k1, k1 + mu1, 1), (k1 + kk, d_in, kk + mu2, 2), (k1 + kk, d_ang, w_ang, 2)]
    if spin == "both":
        rot, pick = 2 * 64 * (n - 1) * (b - 1), 2 * 8
    else:
        rot, pick = 2 * 32 * (n - 1) * (b - 1), 2 * (2 * n * SWAP_T[swaps[0]] + 16)
    fixed = {"PREPARE outer": 8 * (mu1 + k1), "PREPARE inner": 2 * 8 * (mu2 + kk), "SELECT data": pick,
             "SELECT rotations": rot, "reflection": 8 * (m - 1)}
    t = sum(fixed.values())
    # index, coin, carries and swap qubits of both levels; system, gradient, adder carries, lookup work, the Z pick
    q = 2 * n + (k1 + mu1 + mu1 + k1) + (m + mu2 + kk) + b + (b - 1) + (k1 + kk - 1) + 1
    top = best(lookups, t, q, cap, swaps)
    if top is None:
        return None
    T, Q, s, sw = top
    measured = 4 * (spike_lookup(k1, 1 << k1, k1 + mu1) + mu1 + k1 + spike_erase(k1, 1 << k1)
                    + 2 * (spike_lookup(k1 + kk, d_in, kk + mu2) + mu2 + kk + spike_erase(k1 + kk, d_in))
                    + 2 * (spike_lookup(k1 + kk, d_ang, w_ang) + spike_erase(k1 + kk, d_ang) + 2 * n
                           + 4 * (n - 1) * (b - 1) + 2) + (m - 1))
    out = {"T": T, "qubits": Q, "blocks": s, "swaps": sw, "mu": [mu1, mu2], "measured_T": measured,
           "rotation_T": rot}
    if stages:
        names = ("PREPARE outer", "PREPARE inner", "SELECT data")
        for name, (k, d, w, c), si, swi in zip(names, lookups, s, sw):
            fixed[name] += c * pair(k, d, w, si, swi)
        out["stages"] = fixed
    return out


def reflected_383(n, factor_count, alpha, b, cap=None):
    """The model as PR 383 merged it, for the comparison: spin swaps, 7-T Toffolis, k1 at least 3."""
    ng = factor_count + 1
    k1, kk = max(3, math.ceil(math.log2(ng))), math.ceil(math.log2(n))
    mu1, mu2 = mu_for(alpha, EPS_COEF / 2), mu_for(4 * alpha, EPS_COEF / 2)
    d_in, d_ang, w_ang = ng << kk, ((ng - 1) << kk) + n, (n - 1) * b + 2
    m = kk + mu2 + 1
    lookups = [(k1, 1 << k1, k1 + mu1, 1), (k1 + kk, d_in, kk + mu2, 2), (k1 + kk, d_ang, w_ang, 2)]
    t = 8 * (mu1 + k1) + 2 * 8 * (mu2 + kk) + 2 * (14 * n + 32 * (n - 1) * (b - 1) + 16) + 8 * (m - 1)
    q = 2 * n + (k1 + mu1 + mu1 + k1) + (kk + mu2 + 1 + mu2 + kk) + b + (b - 1) + (k1 + kk - 1) + 2
    T, Q, s, _ = best(lookups, t, q, cap, ("toffoli",))
    return {"T": T, "qubits": Q, "blocks": s, "mu": [mu1, mu2]}


# --- validation on the chains ---

def validate():
    """V1 to V3 on H4, H6 and H8, against the spike's own strings, circuits and check."""
    import select_rotations as sr
    out = {}
    for n, mu, b in ((4, 12, 14), (6, 11, 15), (8, 11, 16)):
        h, g = df.hydrogen_chain(n)
        h2, g2 = hydrogen_chain(n)
        row = {"integrals_vs_spike": float(max(np.abs(h - h2).max(), np.abs(g - g2).max()))}
        terms = df.pauli_strings(h, g)
        theirs = np.sort([abs(c) for _, c in terms])
        mags = np.sort(np.concatenate([np.repeat(np.abs(a[np.abs(a) > CUT]), c) for a, c in pauli_parts(h, g)]))
        row["V1"] = {"strings": [len(theirs), len(mags)], "norm": [math.fsum(theirs), math.fsum(mags)],
                     "largest_difference": float(np.abs(theirs - mags).max()) if len(theirs) == len(mags) else None}
        for kind in ("Pauli SELECT", "rotations by adders"):
            groups = df.pauli_groups(terms) if kind == "Pauli SELECT" else df.factorize(h, g)
            circuit, alpha, tally = df.encode(groups, 2 * n, mu, b if kind != "Pauli SELECT" else 0)
            built = sum(t for p, t in tally.items() if p != "phase gradient")
            if kind == "Pauli SELECT":
                model_alpha, sizes, bb = pauli_strings(h, g)[0], [pauli_strings(h, g)[1]], None
            else:
                w, f, U, L, h1 = factors(h, g)
                keep = np.array([t for t in range(len(w)) if (np.abs(w[t] * np.outer(np.repeat(f[t], 2), np.repeat(f[t], 2)) / 4)[np.tril_indices(2 * n, -1)] > CUT).any()])
                m = df_model(w, f, L, h1, keep)
                model_alpha, sizes, bb = m["alpha_plain"], m["sizes"], b
            model = measured_plain(sizes, 2 * n, mu, bb, flips=kind == "Pauli SELECT")
            row[f"V2 {kind}"] = {"alpha": [alpha, model_alpha], "T": [built, model], "qubits": circuit["n"]}
        out[f"H{n}"] = row
        print(f"H{n}: {json.dumps(row)}", flush=True)
    # V3: the exact angle error against the spike's check, on H4 at coarse angles and fine coins.
    h, g = df.hydrogen_chain(4)
    terms = df.pauli_strings(h, g)
    v3 = {}
    groups = df.factorize(h, g)
    mu = 22 - layout([len(items) for _, items in groups], True)[2]  # 22 label bits: certify enumerates them all
    for b in (6, 8, 10):
        circuit, alpha, _ = df.encode(groups, 8, mu, b)
        r = sr.certify(circuit, terms, alpha)
        w, f, U, L, h1 = factors(h, g)
        mine = Encoded(w, f, U, L, h1, g, np.arange(len(w)), "whole").error(b)
        v3[b] = {"certify_pauli_norm": r["operator_pauli_norm"], "model": mine, "alias_allowance": alpha * 2.0 ** -mu, "coin_bits": mu}
        print(f"V3 b={b}: {v3[b]}", flush=True)
    out["V3"] = v3
    return out


# --- the instances ---

def estimate(name, h, g, electrons, extra=None):
    n = len(h)
    t0 = time.time()
    rec = {"orbitals": n, "electrons": electrons, **(extra or {})}
    a_p, L_p, dropped_p = pauli_strings(h, g, EPS_TRUNC)
    a_full, L_full, _ = pauli_strings(h, g)
    rec["pauli"] = {"alpha": a_p, "strings": L_p, "dropped_norm": dropped_p, "alpha_untruncated": a_full,
                    "strings_untruncated": L_full}
    print(f"{name}: Pauli alpha {a_p:.2f} over {L_p} strings ({time.time() - t0:.0f} s)", flush=True)
    w, f, U, L, h1 = factors(h, g)
    keep, bound = truncate(w, f, L)
    enc = {kind: Encoded(w, f, U, L, h1, g, keep, kind) for kind in ("whole", "one")}
    exact_trunc = enc["one"].error(None)
    m = df_model(w, f, L, h1, keep)
    rec["df"] = {**{k: v for k, v in m.items() if k != "sizes"}, "items": int(sum(m["sizes"])),
                 "truncation_bound": bound, "truncation_exact": exact_trunc, "weights_total": int(len(w))}
    print(f"{name}: {len(keep)} of {len(w)} factors kept, bound {bound:.4f}, exact {exact_trunc:.4f}; "
          f"alpha plain {m['alpha_plain']:.2f}, reflected {m['alpha_reflected']:.2f} ({time.time() - t0:.0f} s)", flush=True)
    errors = {"whole": {}, "one": {}}
    for kind in errors:
        for b in range(8, 41):
            errors[kind][b] = enc[kind].error(b)
            if errors[kind][b] <= EPS_JOINT and b >= max(SENSITIVITY):
                break
        print(f"{name}: {kind} errors {{{', '.join(f'{b}: {e:.4f}' for b, e in errors[kind].items())}}} "
              f"({time.time() - t0:.0f} s)", flush=True)
    rec["angle_errors"] = errors
    primary = {kind: min((b for b, e in errors[kind].items() if e <= EPS_JOINT), default=None) for kind in errors}
    rec["primary_b"] = primary
    pauli_sizes = [L_p]
    rows = {}
    for b in sorted({*SENSITIVITY, *(x for x in primary.values() if x), *((primary["one"] + 8,) if primary["one"] else ())}):
        r3 = reflected(n, m["factors"], m["alpha_reflected"], b)
        rp = unitary_plain(m["sizes"], 2 * n, m["alpha_plain"], b, flips=False)
        pc = unitary_plain(pauli_sizes, 2 * n, a_p, None, cap=r3["qubits"])
        rows[b] = {"reflected": r3, "plain": rp, "pauli_capped": pc,
                   "error_one": errors["one"].get(b), "error_whole": errors["whole"].get(b)}
    pauli = unitary_plain(pauli_sizes, 2 * n, a_p, None)
    rec["pauli"]["model"] = pauli
    rec["rows"] = rows
    rec["measured"] = {"pauli_T": measured_plain(pauli_sizes, 2 * n, mu_for(a_p, EPS_COEF)),
                       "reflected_T_at_primary": rows[primary["one"]]["reflected"]["measured_T"] if primary["one"] else None}
    rec["seconds"] = time.time() - t0
    return rec


def shifted(h, g, electrons, rank=None):
    """alpha with an N and N^2 shift (allowed by the track): Pauli 1-norm minimised over (a1, a2), and the
    reflected double factorization with a2 of Rocca et al. (arXiv:2403.03502, eq. 24, the median of g_pprr) and
    a1 the median rule of their eq. 23, and with a2 minimised directly."""
    from scipy.optimize import minimize, minimize_scalar
    n = len(h)
    I = np.eye(n)
    dd = np.einsum("pq,rs->pqrs", I, I)

    def pauli(x):
        return pauli_norm(h + x[0] * I, g + 2 * x[1] * dd)

    def df_alpha(a2):
        w, f, U, L, h1 = factors(h, g - 2 * a2 * dd)
        order = np.argsort(-np.abs(w))
        keep = np.sort(order[:rank]) if rank else truncate(w, f, L)[0]
        one = h1 + np.einsum("t,t,tpq->pq", w[keep], f[keep].sum(1), L[keep])
        e = np.linalg.eigvalsh(one)
        two = math.fsum(abs(float(w[t])) * np.abs(f[t]).sum() ** 2 / 4 for t in keep)
        return float(np.abs(e - np.median(e)).sum()) + two, float(np.abs(e).sum()) + two
    a2_rocca = float(np.median(np.einsum("pprr->pr", g))) / 2
    out = {"reflected_rocca": {"a2": a2_rocca, "alpha": df_alpha(a2_rocca)[0]}, "rank": rank,
           "reflected_unshifted": df_alpha(0.0)[1]}
    print(f"shift: {out}", flush=True)
    if rank:
        return out
    rp = minimize(pauli, [0.0, 0.0], method="Nelder-Mead", options={"xatol": 1e-6, "fatol": 1e-6})
    out["pauli"] = {"alpha": float(rp.fun), "a1": float(rp.x[0]), "a2": float(rp.x[1]), "unshifted": pauli([0, 0])}
    print(f"shift: {out}", flush=True)
    grid = {x * a2_rocca: df_alpha(x * a2_rocca)[0] for x in (0.5, 1.5, 2, 3)}
    grid[a2_rocca], grid[0.0] = out["reflected_rocca"]["alpha"], df_alpha(0.0)[0]
    centre = min(grid, key=grid.get)
    best_a2 = minimize_scalar(lambda a: df_alpha(a)[0], bounds=(centre - 0.5 * abs(a2_rocca), centre + 0.5 * abs(a2_rocca)),
                              method="bounded", options={"xatol": 1e-4})
    out.update({"reflected_grid": grid, "reflected_best": {"a2": float(best_a2.x), "alpha": float(best_a2.fun)}})
    return out


def published_check(h, g):
    """V4: alpha of the reflected double factorization at the published ranks, no truncation inside a factor."""
    w, f, U, L, h1 = factors(h, g)
    order = np.argsort(-np.abs(w))
    out = {}
    for rank in (178, 200, 324, 567, int((w > 0).sum())):
        keep = np.sort(order[:rank])
        out[rank] = df_model(w, f, L, h1, keep)["alpha_reflected"]
    # Rocca et al. also drop the components of each factor below 1e-4; von Burg et al. keep all N^2 factors and
    # drop components with (sum_k |f_k|) |f_j| < 0.00125.
    keep = np.sort(order[:324])
    one = h1 + np.einsum("t,t,tpq->pq", w[keep], f[keep].sum(1), L[keep])
    alpha0 = float(np.abs(np.linalg.eigvalsh(one)).sum())
    out["324, components below 1e-4 dropped"] = alpha0 + math.fsum(
        abs(float(w[t])) * np.abs(f[t][np.abs(f[t] * math.sqrt(abs(w[t]))) >= 1e-4]).sum() ** 2 / 4 for t in keep)
    return out


def plain(x):
    """JSON-ready: string keys, Python numbers."""
    if isinstance(x, dict):
        return {str(k): plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [plain(v) for v in x]
    if isinstance(x, np.generic):
        return x.item()
    return x


def save(key, value):
    data = json.loads(RESULTS.read_text()) if RESULTS.exists() else {}
    data[key] = plain(value)
    RESULTS.write_text(json.dumps(data, indent=1, sort_keys=True, default=float) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("part", choices=("validate", "femoco", "h50", "report"))
    ap.add_argument("--fcidump")
    args = ap.parse_args()
    if args.part == "validate":
        save("validate", validate())
    elif args.part == "femoco":
        raw = pathlib.Path(args.fcidump).read_bytes()
        h, g, const, n, electrons = read_fcidump(args.fcidump)
        sym = float(max(np.abs(g - g.transpose(1, 0, 2, 3)).max(), np.abs(g - g.transpose(2, 3, 0, 1)).max()))
        smallest = float(np.linalg.eigvalsh(g.reshape(n * n, n * n))[0])
        extra = {"sha256": hashlib.sha256(raw).hexdigest(), "constant": const, "symmetry_residual": sym,
                 "smallest_supermatrix_eigenvalue": smallest}
        print(f"FeMoco: {n} orbitals, {electrons} electrons, sha256 {extra['sha256']}", flush=True)
        v4 = published_check(h, g)
        print(f"V4: {v4}", flush=True)
        save("femoco_v4", v4)
        save("femoco", estimate("FeMoco", h, g, electrons, extra))
        shift = shifted(h, g, electrons, rank=324)
        print(f"shift at rank 324: {shift}", flush=True)
        save("femoco_shift_rank324", shift)
        shift = shifted(h, g, electrons)
        print(f"shift at the primary truncation: {shift}", flush=True)
        save("femoco_shift", shift)
    elif args.part == "h50":
        h, g = hydrogen_chain(50)
        save("h50", estimate("H50", h, g, 50))
    else:
        print(RESULTS.read_text())


if __name__ == "__main__":
    main()
