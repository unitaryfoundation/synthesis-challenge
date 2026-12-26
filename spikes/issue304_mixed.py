"""Issue #304, second round: mixtures of Clifford+T words per rotation (mixed-unitary synthesis, no measurement).

    OMP_NUM_THREADS=1 python spikes/issue304_mixed.py curve --angles 20 --budget 1e-6 [--seed 1]
    OMP_NUM_THREADS=1 python spikes/issue304_mixed.py exact --mixtures 1000 [--sdp 50] [--out exact.json]
    OMP_NUM_THREADS=1 python spikes/issue304_mixed.py bound <submission id> [--workers 3] [--out mix.json]
    OMP_NUM_THREADS=1 python spikes/issue304_mixed.py time <submission id> mix.json
    OMP_NUM_THREADS=1 python spikes/issue304_mixed.py steps <submission id> [--workers 3] [--out steps.json]
    OMP_NUM_THREADS=1 python spikes/issue304_mixed.py slots <submission id> [--out slots.json]
    OMP_NUM_THREADS=1 python spikes/issue304_mixed.py fit slots.json [--out fit.json] [--plain]
    OMP_NUM_THREADS=1 python spikes/issue304_mixed.py words fit.json [--workers 3] --out words.json
    OMP_NUM_THREADS=1 python spikes/issue304_mixed.py allocate fit.json words.json [--out gates.json]
    OMP_NUM_THREADS=1 python spikes/issue304_mixed.py soundness [--instances 60]

For fieldnotes/2026-12-26-mixed-words-pilot.md, whose criteria fix what each command measures. Not trusted code:
nothing in verify/ imports it.

A mixture for one rotation slot is a list of Clifford+T words U_j with probabilities p_j = n_j / 2^40, one word drawn
afresh each time the slot runs. For an ideal unitary W and E_j = U_j - W (each U_j given the phase that makes W^dag U_j
special unitary with a non-negative trace), half the diamond distance of the averaged channel to W is at most

    delta = ||sum_j p_j E_j|| + 1/2 sum_j p_j ||E_j||^2

(the proof is in fieldnotes/2026-12-25-rotation-count-and-randomized-formulas-pilot.md). The generator takes gridsynth
words for Rz(phi + o) at several precisions and offsets, the words for phi -+ pi/4 completed by T or T^dag, and their
conjugates by S, Z and S^dag, and chooses p by a linear program: the mean's traceless part relative to W is zero, so
the mean's polar factor is W, and delta = 2 sum_j p_j (1 - c_j) is minimised among words of at most a given T-count.
"""

import argparse
import cmath
import json
import math
import multiprocessing
import pathlib
import sys
import time

import numpy as np
from scipy.optimize import linprog, minimize

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "baselines"), str(ROOT / "verify"), str(ROOT / "cli"), str(ROOT / "research")]
import baselines  # noqa: E402
import certified  # noqa: E402

DEN = 2 ** 40  # probabilities are n / DEN with integers n summing to DEN: exact doubles summing to exactly 1
LIMIT = 0.98
U = certified.U
R2 = math.sqrt(0.5)
LETTER = {"H": "H", "S": "S", "Sdg": "s", "X": "X", "Y": "Y", "Z": "Z", "T": "T", "Tdg": "t"}
GATE = {k: np.array(v, dtype=complex) for k, v in certified._GATE.items()}
PAULI = (np.array([[0, 1], [1, 0]], dtype=complex), np.array([[0, -1j], [1j, 0]]), np.array([[1, 0], [0, -1]], dtype=complex))
GRIDSYNTH = baselines.GridSynth()


# --- single-qubit words ---

def word_matrix(word):
    """The 2x2 matrix of a word over H S s X Y Z T t, first letter applied first."""
    M = np.eye(2, dtype=complex)
    for ch in word:
        M = GATE[ch] @ M
    return M


def t_of(word):
    return word.count("T") + word.count("t")


def rz(phi):
    return np.array([[np.exp(-0.5j * phi), 0], [0, np.exp(0.5j * phi)]])


def gridsynth(phi, eta):
    return "".join(LETTER[g] for g in GRIDSYNTH.synthesize_rz(phi, eta))


def conjugates(word):
    """The word conjugated by I, S, Z and S^dag (time order: the inverse first): the same rotation about z, its error
    turned by 0, 90, 180 and 270 degrees about z."""
    return [word, "s" + word + "S", "Z" + word + "Z", "S" + word + "s"]


def candidates(phi, etas, offsets=(-1.0, 0.0, 1.0), shifts=True):
    """Distinct candidate words for Rz(phi): gridsynth at phi + o * eta for each eta, with their z conjugates."""
    out = set()
    for eta in etas:
        for o in offsets:
            out.update(conjugates(gridsynth(phi + o * eta, eta)))
            if shifts:
                out.update(conjugates(gridsynth(phi - math.pi / 4, eta) + "T") if o == 0 else ())
                out.update(conjugates(gridsynth(phi + math.pi / 4, eta) + "t") if o == 0 else ())
    if abs(math.remainder(phi, 2 * math.pi)) < 4 * max(etas):
        out.update(["", "Z", "S", "s"])
    return sorted(out, key=lambda w: (t_of(w), len(w), w))


def su2_coordinates(W, M):
    """(c, s) with W^dag M = e^{i a} (c I - i s . sigma), c >= 0: the relative error of M as a point of SU(2)."""
    A = W.conj().T @ M
    A = A / np.sqrt(np.linalg.det(A))
    if (A[0, 0] + A[1, 1]).real < 0:
        A = -A
    c = 0.5 * (A[0, 0] + A[1, 1]).real
    s = np.array([-0.5 * (A[0, 1] + A[1, 0]).imag, 0.5 * (A[1, 0] - A[0, 1]).real, 0.5 * (A[1, 1] - A[0, 0]).imag])
    return c, s


def one_minus_c(s):
    """1 - c from the traceless part, which keeps the digits of a small error: 1 - sqrt(1 - |s|^2)."""
    q = float(s @ s)
    return q / (1 + math.sqrt(max(0.0, 1 - q)))


# --- the linear program and the certificate of one mixture ---

def solve(W, words, mats=None, cap=None):
    """(probabilities as integers summing to DEN, words) minimising delta with zero mean error, or None."""
    use = [i for i, w in enumerate(words) if cap is None or t_of(w) <= cap]
    if not use:
        return None
    mats = mats if mats is not None else [word_matrix(w) for w in words]
    S, cost = [], []
    for i in use:
        _, s = su2_coordinates(W, mats[i])
        S.append(s)
        cost.append(2 * one_minus_c(s))
    S, cost = np.array(S).T, np.array(cost)
    scale = 1.0 / max(1e-300, float(np.max(np.abs(S))))
    A = np.vstack([S * scale, np.ones(len(use))])
    b = np.array([0.0, 0.0, 0.0, 1.0])
    r = linprog(cost / max(cost.max(), 1e-300), A_eq=A, b_eq=b, bounds=(0, None), method="highs")
    if r.status != 0:
        return None
    p = np.maximum(r.x, 0)
    keep = [k for k in range(len(use)) if p[k] > 1e-12]
    n = [int(round(p[k] / p[keep].sum() * DEN)) for k in keep]
    n[int(np.argmax(n))] += DEN - sum(n)
    pairs = sorted(((n[i], words[use[k]]) for i, k in enumerate(keep) if n[i] > 0), key=lambda x: -x[0])
    return [x for x, _ in pairs], [w for _, w in pairs]


def norm2(M):
    """The spectral norm of a 2x2 matrix, in closed form."""
    f = float(np.sum(np.abs(M) ** 2))
    det = abs(M[0, 0] * M[1, 1] - M[0, 1] * M[1, 0]) ** 2
    return math.sqrt(max(0.0, 0.5 * (f + math.sqrt(max(0.0, f * f - 4 * det)))))


def aligned(W, M):
    """M times the phase that makes W^dag M special unitary with a non-negative trace."""
    A = W.conj().T @ M
    z = np.sqrt(np.linalg.det(A))
    M = M / z
    if np.trace(W.conj().T @ M).real < 0:
        M = -M
    return M


def _word4(word):
    """The word's matrix as four complex numbers (a, b, c, d), in plain Python as verify/certified.py computes it."""
    a, b, cc, d = 1, 0, 0, 1
    for letter in word:
        (p, q), (r, s) = certified._GATE[letter]
        a, b, cc, d = p * a + q * cc, p * b + q * d, r * a + s * cc, r * b + s * d
    return a, b, cc, d


def _norm4(a, b, c, d):
    f = abs(a) ** 2 + abs(b) ** 2 + abs(c) ** 2 + abs(d) ** 2
    det = abs(a * d - b * c) ** 2
    return math.sqrt(max(0.0, 0.5 * (f + math.sqrt(max(0.0, f * f - 4 * det)))))


def delta(W, counts, words):
    """||mean E|| + 1/2 sum_j p_j ||E_j||^2 with E_j = U_j - W: a bound on half the diamond distance to W.

    Plain Python on four complex numbers per word, as word_error, so that the check stays cheap.
    """
    w0, w1, w2, w3 = (complex(x) for x in np.asarray(W).ravel())
    mean = [0j, 0j, 0j, 0j]
    square = []
    for n, word in zip(counts, words):
        a, b, c, d = _word4(word)
        # A = W^dag M; its determinant is det M / det W, and the phase z makes M / z special unitary relative to W
        detw = w0 * w3 - w1 * w2
        z = cmath.sqrt((a * d - b * c) / detw)
        a, b, c, d = a / z, b / z, c / z, d / z
        trace = (w0.conjugate() * a + w2.conjugate() * c + w1.conjugate() * b + w3.conjugate() * d).real
        if trace < 0:
            a, b, c, d = -a, -b, -c, -d
        e = (a - w0, b - w1, c - w2, d - w3)
        p = n / DEN
        for i in range(4):
            mean[i] += p * e[i]
        square.append(p * _norm4(*e) ** 2)
    return _norm4(*mean) + 0.5 * math.fsum(square)


def mix_slack(words):
    """Floating-point allowance on delta: WORD_SLACK, and three times word_slack's per-letter allowance."""
    return certified.WORD_SLACK + 24 * U * max(len(w) for w in words)


def polar(counts, words, frame=None):
    """The polar factor of the mean of the mixture, each word phase-aligned to `frame` (default: the mean itself)."""
    mats = [word_matrix(w) for w in words]
    ref = frame if frame is not None else mats[0]
    mean = sum((n / DEN) * aligned(ref, M) for n, M in zip(counts, mats))
    X, _, Yh = np.linalg.svd(mean)
    return X @ Yh


def mixture(W, words, budget, mats=None):
    """The cheapest-cap mixture with delta + slack <= budget: (cap, counts, words, delta), or None."""
    mats = mats if mats is not None else [word_matrix(w) for w in words]
    for cap in sorted({t_of(w) for w in words}):
        sol = solve(W, words, mats, cap)
        if sol is None:
            continue
        d = delta(W, *sol)
        if d + mix_slack(sol[1]) <= budget:
            return {"t": max(t_of(w) for w in sol[1]), "counts": sol[0], "words": sol[1], "delta": d}
    return None


def curve(W, words, mats=None):
    """For every T cap: the least delta of a mixture of words of at most that T-count (the slot's cost curve)."""
    mats = mats if mats is not None else [word_matrix(w) for w in words]
    out, best = [], math.inf
    for cap in sorted({t_of(w) for w in words}):
        sol = solve(W, words, mats, cap)
        if sol is None:
            continue
        d = delta(W, *sol)
        if d < best:
            best = d
            out.append({"t": max(t_of(w) for w in sol[1]), "counts": sol[0], "words": sol[1], "delta": d})
    return out


# --- the exact half diamond distance of a single-qubit mixture to a unitary ---

def _vec(M):
    return M.reshape(4)  # row-major vec: |M>> = (M (x) I) |Omega>, Omega = sum_i |ii>


def choi_difference(W, counts, words):
    """J of the averaged channel minus J of W, from the small differences E_j so that no digits cancel."""
    w = _vec(W)
    J = np.zeros((4, 4), dtype=complex)
    mean = np.zeros(4, dtype=complex)
    for n, word in zip(counts, words):
        e = _vec(aligned(W, word_matrix(word)) - W)
        J += (n / DEN) * np.outer(e, e.conj())
        mean += (n / DEN) * e
    return J + np.outer(w, mean.conj()) + np.outer(mean, w.conj())


def _objective(J, r):
    """Half the trace norm of (I (x) sqrt(sigma)) J (I (x) sqrt(sigma)), sigma = (I + r . sigma) / 2."""
    sig = 0.5 * (np.eye(2) + r[0] * PAULI[0] + r[1] * PAULI[1] + r[2] * PAULI[2])
    w, Q = np.linalg.eigh(sig)
    root = (Q * np.sqrt(np.maximum(w, 0))) @ Q.conj().T
    K = np.kron(np.eye(2), root)
    X = K @ J @ K
    return 0.5 * float(np.sum(np.abs(np.linalg.eigvalsh(0.5 * (X + X.conj().T)))))


def choi_lower(W, counts, words):
    """Half the trace distance between the normalised Choi states: the objective at the maximally entangled input."""
    return _objective(choi_difference(W, counts, words), np.zeros(3))


def exact_half_diamond(W, counts, words, starts=6, seed=0):
    """Half the diamond distance, as the maximum of a concave function of the input's reduced state over the Bloch
    ball (Watrous, arXiv:1207.5726): a local maximum is the maximum. Several starts guard the optimiser."""
    J = choi_difference(W, counts, words)
    scale = max(1e-300, float(np.max(np.abs(J))))
    Js = J / scale
    rng = np.random.default_rng(seed)
    best = _objective(Js, np.zeros(3))

    def f(u):
        n = float(np.linalg.norm(u))
        r = u if n <= 1 else u / n
        return -_objective(Js, r)

    for k in range(starts):
        u0 = np.zeros(3) if k == 0 else rng.normal(size=3) * rng.uniform(0, 1) / math.sqrt(3)
        res = minimize(f, u0, method="Nelder-Mead", options={"xatol": 1e-10, "fatol": 1e-14, "maxiter": 4000})
        best = max(best, -res.fun)
    return best * scale


def sdp_half_diamond(W, counts, words):
    """Half the diamond distance from pygridsynth's SCS program, on the same Choi difference, rescaled."""
    from pygridsynth.mixed_synthesis_utils import diamond_norm_choi
    J = choi_difference(W, counts, words)
    scale = 1.0 / max(1e-300, float(np.max(np.abs(J))))
    swap = np.eye(4)[[0, 2, 1, 3]]  # pygridsynth's Choi matrix has the input first: unitary_to_choi(U) = swap |U>><<U| swap
    # diamond_norm_choi returns the full diamond norm (twice its SDP's value) of (choi1 - choi2) * scale, over scale
    return 0.5 * diamond_norm_choi(swap @ J @ swap * scale, np.zeros((4, 4)), scale=1.0) / scale



# --- the generator for a rotation at a budget ---

ETA_FACTORS = (2.0, 1.4, 1.0, 0.7)  # candidate precisions, times sqrt(budget)
MORE_FACTORS = (0.5, 0.35)  # added when the first set finds no mixture within the budget


def rotation_mixture(phi, budget, word=None):
    """A mixture for Rz(phi) with delta + slack <= budget, or the deterministic `word` when none is cheaper."""
    W = rz(phi)
    r = math.sqrt(budget)
    words = candidates(phi, [r * f for f in ETA_FACTORS])
    mix = mixture(W, words, budget)
    if mix is None:
        words = sorted(set(words) | set(candidates(phi, [r * f for f in MORE_FACTORS])), key=lambda w: (t_of(w), w))
        mix = mixture(W, words, budget)
    if word is not None and (mix is None or mix["t"] >= t_of(word)):
        return None
    return mix


# --- Pilot B: the formula entries ---

def load_formula(sub):
    text = (ROOT / "submissions" / sub / "circuit.txt").read_text()
    parsed = certified.parse(text, "circuit.txt")
    task = json.loads((ROOT / "suite" / "tasks" / f"{parsed['task_id']}.json").read_text())
    return text, parsed["formula"], task


def _rotation_job(args):
    c, word = args
    budget = certified.word_error(word, c) + certified.word_slack(word)
    mix = rotation_mixture(2 * c, budget, word)
    return (c, word), {"budget": budget, "mixture": mix}


def mixed_terms(formula, table):
    """For each term of the formula, (counts, words): its mixture, or its own word as a mixture of one."""
    out = []
    for factor in formula.factors:
        for x, z, c, word in factor:
            mix = table[(c, word)]["mixture"]
            out.append(((DEN,), (word,)) if mix is None else (tuple(mix["counts"]), tuple(mix["words"])))
    return out


def term_error(c, counts, words, word):
    """The certificate's term for one rotation: delta + slack of the mixture, or word_error + word_slack for one word."""
    if len(words) == 1 and words[0] == word:
        return certified.word_error(word, c) + certified.word_slack(word)
    return delta(rz(2 * c), counts, words) + mix_slack(words)


def mixed_certify(formula, task, terms):
    """certified.certify with each term's word error replaced by its mixture's delta + slack."""
    work = certified._Work(task["max_work"])
    scale = 1.0 / formula.steps
    H = {k: c * scale for k, c in certified.hamiltonian(task).items()}
    factors = [{(x, z): c for x, z, c, _ in f} for f in formula.factors]
    flat = [(c, word) for f in formula.factors for _, _, c, word in f]
    words = math.fsum(term_error(c, *t, word) for (c, word), t in zip(flat, terms))
    bound = certified.formula_bound(factors, H, formula.order, work, certified.hamiltonian_error(task, formula.steps))
    return {"formula_bound": formula.steps * bound, "word_error": formula.steps * words,
            "certified_error": formula.steps * (bound + words), "work": work.done}


def mixed_resources(formula, terms):
    """T-count and T-depth with every term at its mixture's largest T-count (the most over the circuits drawn)."""
    worst = certified.Formula(formula.steps, formula.order, [
        [(x, z, c, max(t[1], key=t_of)) for (x, z, c, _), t in zip(f, ts)]
        for f, ts in _split(formula.factors, terms)])
    return certified.resources(worst, 100)


def _split(factors, terms):
    i = 0
    for f in factors:
        yield f, terms[i:i + len(f)]
        i += len(f)


def _pool(workers):
    return multiprocessing.get_context("fork").Pool(workers) if workers > 1 else None


def _map(fn, jobs, workers):
    pool = _pool(workers)
    try:
        return list(pool.imap_unordered(fn, jobs, chunksize=1)) if pool else [fn(j) for j in jobs]
    finally:
        if pool:
            pool.close()
            pool.join()


def cmd_bound(args):
    """Every distinct rotation of the entry as a mixture at its word's own budget; the figures, not yet the bound."""
    text, formula, task = load_formula(args.id)
    jobs = sorted({(c, word) for f in formula.factors for _, _, c, word in f})
    t0 = time.perf_counter()
    table = dict(_map(_rotation_job, jobs, args.workers))
    terms = mixed_terms(formula, table)
    base = certified.resources(formula, 100)
    mixed = mixed_resources(formula, terms)
    words = math.fsum(term_error(c, *t, word) for (c, word), t in
                      zip([(c, w) for f in formula.factors for _, _, c, w in f], terms))
    base_words = math.fsum(certified.word_error(w, c) + certified.word_slack(w) for f in formula.factors for _, _, c, w in f)
    out = {"id": args.id, "task": task["id"], "steps": formula.steps, "terms": formula.terms(), "rotations": len(jobs),
           "mixed_rotations": sum(1 for v in table.values() if v["mixture"]),
           "t_count": base["t_count"], "t_depth": base["t_depth"],
           "mixed_t_count": mixed["t_count"], "mixed_t_depth": mixed["t_depth"],
           "cut": 1 - mixed["t_count"] / base["t_count"],
           "word_share_per_step": base_words, "mixed_word_share_per_step": words,
           "synthesis_seconds": round(time.perf_counter() - t0, 1)}
    print(json.dumps(out), flush=True)
    if args.out:
        rows = [{"c": c, "word": w, **v} for (c, w), v in sorted(table.items())]
        pathlib.Path(args.out).write_text(json.dumps({"summary": out, "rotations": rows}) + "\n")


def load_table(path):
    data = json.loads(pathlib.Path(path).read_text())
    return data["summary"], {(r["c"], r["word"]): r for r in data["rotations"]}


def cmd_time(args):
    """certify on the baseline, then the mixed check, alternately; the certificate and the time ratio."""
    _, table = load_table(args.table)
    text, _, task = load_formula(args.id)
    rows = []
    for rep in range(args.repeat):
        t0 = time.perf_counter()
        f = certified.parse(text, "circuit.txt")["formula"]
        certified.structure(f, task)
        base = certified.certify(f, task)
        t1 = time.perf_counter()
        f = certified.parse(text, "circuit.txt")["formula"]
        certified.structure(f, task)
        mixed = mixed_certify(f, task, mixed_terms(f, table))
        t2 = time.perf_counter()
        rows.append({"base_seconds": round(t1 - t0, 2), "mixed_seconds": round(t2 - t1, 2),
                     "base": base, "mixed": mixed})
        print(json.dumps(rows[-1]), flush=True)
    ratio = float(np.median([r["mixed_seconds"] for r in rows]) / np.median([r["base_seconds"] for r in rows]))
    out = {"id": args.id, "epsilon": task["epsilon"], "base_certified": rows[0]["base"]["certified_error"],
           "mixed_certified": rows[0]["mixed"]["certified_error"],
           "passes": rows[0]["mixed"]["certified_error"] <= LIMIT * task["epsilon"], "time_ratio": ratio}
    print(json.dumps(out))
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps({"summary": out, "runs": rows}) + "\n")


def _budget_job(args):
    c, budget = args
    return c, rotation_mixture(2 * c, budget)


def cmd_steps(args):
    """The freed word budget spent on the formula: the fewest steps that still certify, one budget per word."""
    _, formula, task = load_formula(args.id)
    r = formula.steps
    H = {k: c / r for k, c in certified.hamiltonian(task).items()}
    factors = [{(x, z): c for x, z, c, _ in f} for f in formula.factors]
    t0 = time.perf_counter()
    rows = certified.formula_rows(factors, H, formula.order, certified._Work(task["max_work"]))
    rows_seconds = time.perf_counter() - t0
    N, target = formula.terms(), LIMIT * task["epsilon"]
    rng = np.random.default_rng(1)
    coeffs = [c for f in formula.factors for _, _, c, _ in f]
    sample = [float(c) for c in rng.choice(coeffs, size=min(8, len(coeffs)), replace=False)]
    plan = []
    grid = range(r, 0, -1) if r <= 40 else sorted({max(1, round(r * f / 40)) for f in range(40, 4, -1)}, reverse=True)
    for rr in grid:
        scale = r / rr
        per_step = math.fsum(cm * scale ** (m + 1) / (m + 1) for m, cm in enumerate(rows)) * (1 + 1e-6)
        budget = (target / rr - per_step) / N
        if budget <= 2 * certified.WORD_SLACK:
            break
        ts = [rotation_mixture(2 * c * scale, budget)["t"] for c in sample]
        plan.append({"steps": rr, "per_step_bound": per_step, "word_budget": budget,
                     "estimated_t": rr * N * float(np.mean(ts))})
        print(json.dumps(plan[-1]), flush=True)
    best = min(plan, key=lambda x: x["estimated_t"])
    rr, scale = best["steps"], r / best["steps"]
    new = certified.Formula(rr, formula.order, [[(x, z, c * scale, "") for x, z, c, _ in f] for f in formula.factors])
    jobs = sorted({(c, best["word_budget"]) for f in new.factors for _, _, c, _ in f})
    table = dict(_map(_budget_job, jobs, args.workers))
    terms = [(tuple(table[c]["counts"]), tuple(table[c]["words"])) for f in new.factors for _, _, c, _ in f]
    cert = mixed_certify(new, task, terms)
    res = mixed_resources(new, terms)
    _, base_table = load_table(args.table)
    same = mixed_resources(formula, mixed_terms(formula, base_table))
    out = {"id": args.id, "steps": r, "new_steps": rr, "word_budget": best["word_budget"],
           "certified": cert["certified_error"], "formula_bound": cert["formula_bound"],
           "passes": cert["certified_error"] <= target, "t_count": res["t_count"], "t_depth": res["t_depth"],
           "base_t_count": certified.resources(formula, 100)["t_count"], "same_steps_mixed_t_count": same["t_count"],
           "rows_seconds": round(rows_seconds, 1), "plan": plan}
    print(json.dumps(out))
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps(out) + "\n")

def cmd_cost(args):
    """The part of the check that mixtures change, alone: every term's delta + slack against its word_error + slack."""
    _, table = load_table(args.table)
    text, _, task = load_formula(args.id)
    f = certified.parse(text, "circuit.txt")["formula"]
    terms = mixed_terms(f, table)
    flat = [(c, w) for fa in f.factors for _, _, c, w in fa]
    rows = []
    for _ in range(args.repeat):
        t0 = time.perf_counter()
        math.fsum(certified.word_error(w, c) + certified.word_slack(w) for c, w in flat)
        t1 = time.perf_counter()
        math.fsum(term_error(c, *t, w) for (c, w), t in zip(flat, terms))
        t2 = time.perf_counter()
        rows.append((t1 - t0, t2 - t1))
    out = {"id": args.id, "terms": len(flat), "word_seconds": min(r[0] for r in rows),
           "mixture_seconds": min(r[1] for r in rows)}
    print(json.dumps(out))

# --- Pilot A: slots of a simulated entry ---

def _cliffords():
    """The 24 single-qubit Cliffords up to phase, each as (matrix, shortest word over H and S)."""
    found, keys, frontier = [], [], [""]
    while frontier:
        nxt = []
        for w in frontier:
            M = word_matrix(w)
            k = np.flatnonzero(np.abs(M.ravel()) > 1e-9)[0]
            key = (np.round(M * (abs(M.ravel()[k]) / M.ravel()[k]), 9) + 0.0).tobytes()
            if key in keys:
                continue
            keys.append(key)
            found.append((M, w))
            nxt += [w + "H", w + "S"]
        frontier = nxt
    assert len(found) == 24
    return found


CLIFFORDS = _cliffords()
NAME = {v: k for k, v in LETTER.items()}


def split_run(M):
    """(i, j, G) with M = C_i G C_j up to phase, C_i and C_j Cliffords and G as close to diagonal as any such G."""
    best = None
    for i, (Ci, wi) in enumerate(CLIFFORDS):
        L = Ci.conj().T @ M
        for j, (Cj, wj) in enumerate(CLIFFORDS):
            G = L @ Cj.conj().T
            score = (round(abs(G[0, 1]), 12), len(wi) + len(wj))
            if best is None or score < best[0]:
                best = (score, i, j, G)
    return best[1], best[2], best[3]


def rz_part(G):
    """(phi, x, y) with G = Rz(phi) exp(-i (x X + y Y)) up to phase."""
    A = G / np.sqrt(np.linalg.det(G))
    phi = -2 * float(np.angle(A[0, 0]))
    c, s = su2_coordinates(rz(phi), A)
    r = math.asin(min(1.0, float(np.linalg.norm(s))))
    n = s / np.linalg.norm(s) if np.linalg.norm(s) > 0 else s
    return phi, float(r * n[0]), float(r * n[1])


def xy_rotation(x, y):
    r = math.hypot(x, y)
    if r == 0:
        return np.eye(2, dtype=complex)
    return math.cos(r) * np.eye(2) - 1j * math.sin(r) * (x * PAULI[0] + y * PAULI[1]) / r


def cmd_slots(args):
    """Every single-qubit run with a T gate as a slot C_i G C_j, and the rest of the circuit as it is."""
    import verify
    sub = ROOT / "submissions" / args.id
    circuit = verify.parse_circuit_text((sub / "circuit.txt").read_bytes())
    env = json.loads((sub / "submission.json").read_text())
    n = circuit["n_qubits"]
    ops = verify.fuse_1q_runs(n, [(g[0], tuple(g[1:])) for g in circuit["gates"]])
    out, slots = [], []
    for op in ops:
        if op[0] != "RUN":
            out.append([op[0], op[1], op[2]])
            continue
        _, q, names = op
        word = "".join(LETTER[g] for g in names)
        if not t_of(word):
            out.append(["run", q, word])
            continue
        i, j, G = split_run(word_matrix(word))
        phi, x, y = rz_part(G)
        slots.append({"q": q, "left": CLIFFORDS[i][1], "right": CLIFFORDS[j][1], "phi": phi, "x": x, "y": y,
                      "word": word, "t": t_of(word)})
        out.append(["slot", len(slots) - 1])
    data = {"id": args.id, "task": env["task_ids"][0].split("@")[0], "n": n, "ops": out, "slots": slots}
    print(json.dumps({"slots": len(slots), "t": sum(s["t"] for s in slots), "ops": len(out)}))
    pathlib.Path(args.out).write_text(json.dumps(data) + "\n")


class Circuit:
    """A circuit of CNOT and CZ gates, fixed single-qubit runs and slots, simulated densely on 2^n columns."""

    def __init__(self, data):
        self.n, self.ops, self.slots = data["n"], data["ops"], data["slots"]
        self.dim = 2 ** self.n
        self.fixed = {}
        self.perm = {}
        for op in self.ops:
            if op[0] == "run" and op[2] not in self.fixed:
                self.fixed[op[2]] = word_matrix(op[2])
            elif op[0] in ("CNOT", "CZ"):
                self.perm[tuple(op)] = self._two(op)
        self.left = [word_matrix(s["left"]) for s in self.slots]
        self.right = [word_matrix(s["right"]) for s in self.slots]

        self.program = self._compile()

    def _two(self, op):
        """A CNOT or CZ as (v, sign): Psi -> sign * Psi[v]."""
        idx = np.arange(self.dim)
        c, t = self.n - 1 - op[1], self.n - 1 - op[2]
        if op[0] == "CNOT":
            return np.where((idx >> c) & 1, idx ^ (1 << t), idx), np.ones(self.dim)
        return idx, np.where(((idx >> c) & 1) & ((idx >> t) & 1), -1.0, 1.0)

    def _compile(self):
        """The ops, with each stretch of consecutive two-qubit gates merged into one signed permutation."""
        out = []
        for op in self.ops:
            if op[0] in ("CNOT", "CZ"):
                v2, s2 = self.perm[tuple(op)]
                if out and out[-1][0] == "perm":
                    _, v1, s1 = out[-1]
                    out[-1] = ("perm", v1[v2], s2 * s1[v2])
                else:
                    out.append(("perm", v2, s2))
            else:
                out.append((op[0], op[1], op[2] if len(op) > 2 else None))
        return [(k, v, None if np.all(sg == 1) else sg) if k == "perm" else (k, v, sg) for k, v, sg in out]

    def apply1(self, M, q, Psi):
        return np.matmul(M, Psi.reshape(2 ** q, 2, -1)).reshape(self.dim, -1)

    def mean(self, k, G):
        return self.left[k] @ G @ self.right[k]

    def run(self, means, Psi=None, hook=None):
        """The circuit applied to Psi (default: the identity), with slot k's unitary means[k] (in the slot frame)."""
        Psi = np.eye(self.dim, dtype=complex) if Psi is None else Psi
        for kind, a, b in self.program:
            if kind == "run":
                Psi = self.apply1(self.fixed[b], a, Psi)
            elif kind == "slot":
                Psi = self.apply1(self.mean(a, means[a]), self.slots[a]["q"], Psi)
                if hook:
                    hook(a, Psi)
            else:
                Psi = Psi[a] if b is None else b[:, None] * Psi[a]
        return Psi


def phase_distance(U, V):
    """min over phi of ||U - e^{i phi} V||, from the eigenphases of V^dag U."""
    ph = np.sort(np.angle(np.linalg.eigvals(V.conj().T @ U)))
    w = 2.0 * math.pi - float(np.max(np.diff(np.concatenate([ph, [ph[0] + 2.0 * math.pi]]))))
    return 2.0 * math.sin(w / 4.0)


def slot_means(slots, params=None):
    """Each slot's unitary in its frame, Rz(phi + dz) exp(-i ((x + dx) X + (y + dy) Y))."""
    out = []
    for k, s in enumerate(slots):
        dz, dx, dy = (0.0, 0.0, 0.0) if params is None else params[3 * k:3 * k + 3]
        out.append(rz(s["phi"] + dz) @ xy_rotation(s["x"] + dx, s["y"] + dy))
    return out


def load_task_by_id(tid):
    import verify
    return verify.load_task(tid)[0]


def cmd_fit(args):
    """The means: d of the circuit at the entry's own words, at plain Z rotations, and after the fit."""
    data = json.loads(pathlib.Path(args.slots).read_text())
    task = load_task_by_id(data["task"])
    import verify
    V = verify.target_unitary(task)
    circ = Circuit(data)
    slots = data["slots"]
    own = [word_matrix(s["word"]) for s in slots]
    own_frame = [circ.left[k].conj().T @ M @ circ.right[k].conj().T for k, M in enumerate(own)]
    d_own = phase_distance(circ.run(own_frame), V)
    plain = [{**s, "x": 0.0, "y": 0.0} for s in slots]
    d_plain = phase_distance(circ.run(slot_means(plain)), V)
    print(json.dumps({"d_own_words": d_own, "d_plain_rotations": d_plain}), flush=True)
    result = {"slots": data["slots"], "d_own_words": d_own, "d_plain_rotations": d_plain, "plain": args.plain}
    if args.plain:
        result.update(means=[[s["phi"], 0.0, 0.0] for s in slots], d=d_plain)
    else:
        params, d = fit_means(circ, slots, V, args.rho, args.iterations)
        result.update(means=[[s["phi"] + params[3 * k], s["x"] + params[3 * k + 1], s["y"] + params[3 * k + 2]]
                             for k, s in enumerate(slots)], d=d, rho=args.rho)
    result.update({k: data[k] for k in ("id", "task", "n", "ops")})
    pathlib.Path(args.out).write_text(json.dumps(result) + "\n")


def fit_means(circ, slots, V, rho, iterations, powers=(4, 8, 16)):
    """Minimise the 2p-norm of the centred eigenphases lambda_i of V^dag W_hat, raising p; |x|, |y| <= rho.

    The gradient of a spectral sum is exact from the eigenvectors carried through the circuit: a rotation
    exp(-i theta h) after slot k moves the objective by -theta sum_i f'(lambda_i) <psi_i| h |psi_i>, with psi_i the
    i-th eigenvector of V^dag W_hat carried through the circuit up to and including the slot.
    """
    K = len(slots)
    x0 = np.zeros(3 * K)
    lo, hi = [], []
    for s in slots:
        lo += [-0.05, -rho - s["x"], -rho - s["y"]]
        hi += [0.05, rho - s["x"], rho - s["y"]]
    bounds = list(zip(lo, np.maximum(hi, lo)))
    x0 = np.clip(x0, lo, hi)
    VH = V.conj().T
    best = {"d": math.inf}

    def evaluate(params, p):
        means = slot_means(slots, params)
        W = circ.run(means)
        A = VH @ W
        ev, Q = np.linalg.eig(A)
        Q, _ = np.linalg.qr(Q)  # A is normal: its eigenvectors are orthogonal; QR keeps them orthonormal
        z = np.mean(ev)
        lam = np.angle(ev * (abs(z) / z))
        lam_c = lam - lam.mean()
        scale = max(1e-12, float(np.max(np.abs(lam_c))))
        S = float(np.sum((lam_c / scale) ** (2 * p)))
        F = 1e3 * scale * S ** (1 / (2 * p))  # the 2p-norm of the centred eigenphases, in mrad
        # dF = 1e3 S^(1/(2p) - 1) sum_i (lam_i / scale)^(2p-1) d lam_i, and the mean's derivative cancels
        fprime = 1e3 * S ** (1 / (2 * p) - 1) * (lam_c / scale) ** (2 * p - 1)
        fprime = fprime - fprime.mean()
        d = phase_distance(W, V)
        if d < best["d"]:
            best.update(d=d, params=params.copy())
        grad = np.zeros(3 * K)

        def hook(k, Psi):
            q = slots[k]["q"]
            phi = slots[k]["phi"] + params[3 * k]
            L, R = circ.left[k], rz(phi)
            gens = (L @ PAULI[2] @ L.conj().T / 2, L @ R @ PAULI[0] @ R.conj().T @ L.conj().T,
                    L @ R @ PAULI[1] @ R.conj().T @ L.conj().T)
            P = Psi.reshape(2 ** q, 2, -1)
            cols = Psi.shape[1]
            for a, h in enumerate(gens):
                e = (P.conj() * np.matmul(h, P)).reshape(-1, cols).sum(axis=0).real
                grad[3 * k + a] = -float(fprime @ e)

        circ.run(means, Psi=Q, hook=hook)
        return F, grad, d

    params = x0
    for p in powers:
        def fun(x):
            F, g, _ = evaluate(x, p)
            return F, g
        res = minimize(fun, params, jac=True, method="L-BFGS-B", bounds=bounds,
                       options={"maxiter": iterations, "ftol": 1e-12, "gtol": 1e-10})
        params = res.x
        print(json.dumps({"power": p, "iterations": int(res.nit), "best_d": best["d"]}), flush=True)
    return best["params"], best["d"]


# --- Pilot A: words, budget and certificate ---

SLOT_ETAS = (2.4e-3, 1.7e-3, 1.2e-3, 8.5e-4, 6e-4, 4.2e-4, 3e-4)


def _slot_job(args):
    k, (phi, x, y) = args
    G = rz(phi) @ xy_rotation(x, y)
    words = candidates(phi, SLOT_ETAS)
    return k, curve(G, words)


def cmd_words(args):
    fit = json.loads(pathlib.Path(args.fit).read_text())
    jobs = list(enumerate(fit["means"]))
    if args.limit:
        jobs = jobs[:args.limit]
    t0 = time.perf_counter()
    curves = dict(_map(_slot_job, jobs, args.workers))
    print(json.dumps({"slots": len(curves), "seconds": round(time.perf_counter() - t0, 1),
                      "infeasible": sum(1 for c in curves.values() if not c)}))
    pathlib.Path(args.out).write_text(json.dumps({str(k): v for k, v in sorted(curves.items())}) + "\n")


def choose(curves, budget):
    """One point of each slot's curve, at the least total T-count with sum delta <= budget (a Lagrange multiplier)."""
    def pick(lam):
        out = [min(c, key=lambda r: r["t"] + lam * r["delta"]) for c in curves]
        return out, math.fsum(r["delta"] for r in out)
    lo, hi = 0.0, 1.0
    while pick(hi)[1] > budget:
        hi *= 2
        if hi > 1e30:
            return None
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if pick(mid)[1] > budget:
            lo = mid
        else:
            hi = mid
    return pick(hi)[0]


def names(word):
    return [NAME[ch] for ch in word]


def drawn_gates(data, elements):
    """The gate list in which slot k holds elements[k] (a word in its frame)."""
    gates = []
    for op in data["ops"]:
        if op[0] == "run":
            gates += [[g, op[1]] for g in names(op[2])]
        elif op[0] == "slot":
            s = data["slots"][op[1]]
            gates += [[g, s["q"]] for g in names(s["right"] + elements[op[1]] + s["left"])]
        else:
            gates.append([op[0], op[1], op[2]])
    return gates


def certificate(data, chosen, V):
    """B = d(W_hat) + sum_k delta_k, with W_k the polar factor of slot k's mean and delta_k taken against it."""
    circ = Circuit(data)
    polars, deltas = [], []
    for k, r in enumerate(chosen):
        s = data["slots"][k]
        W = polar(r["counts"], r["words"], frame=rz(s["phi"]))
        polars.append(W)
        deltas.append(delta(W, r["counts"], r["words"]))
    d = phase_distance(circ.run(polars), V)
    return d, math.fsum(deltas), d + math.fsum(deltas)


def cmd_allocate(args):
    import verify
    fit = json.loads(pathlib.Path(args.fit).read_text())
    curves_by = json.loads(pathlib.Path(args.words).read_text())
    task = load_task_by_id(fit["task"])
    V = verify.target_unitary(task)
    slots = [{**s, "phi": m[0], "x": m[1], "y": m[2]} for s, m in zip(fit["slots"], fit["means"])]
    data = {"n": fit["n"], "ops": fit["ops"], "slots": slots}
    curves = [curves_by[str(k)] for k in range(len(slots))]
    target = LIMIT * task["epsilon"]
    budget = target - fit["d"]
    for attempt in range(20):
        chosen = choose(curves, budget)
        if chosen is None:
            print(json.dumps({"budget": budget, "infeasible": True}))
            return
        longest = drawn_gates(data, [max(r["words"], key=len) for r in chosen])
        margin = 1e-10 + 1e-14 * len(longest)
        d, noise, B = certificate(data, chosen, V)
        row = {"budget": budget, "d": d, "noise": noise, "B": B, "margin": margin,
               "passes": B + margin <= target, "t_count": sum(r["t"] for r in chosen)}
        print(json.dumps(row), flush=True)
        if row["passes"]:
            break
        budget -= (B + margin - target) * 1.05 + 1e-9
    worst = drawn_gates(data, [max(r["words"], key=t_of) for r in chosen])
    res = verify.count_resources(fit["n"], 0, [(g[0], tuple(g[1:])) for g in worst])
    row.update(t_count_check=res["t_count"], t_depth=res["t_depth"], fitted_d=fit["d"],
               support=max(len(r["words"]) for r in chosen),
               t_per_slot=sum(r["t"] for r in chosen) / len(chosen))
    print(json.dumps(row))
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps({"summary": row, "chosen": chosen}) + "\n")


def cmd_draw(args):
    """One seeded draw of the mixture as one fixed circuit: its error as a unitary, and its figures."""
    import random
    import verify
    fit = json.loads(pathlib.Path(args.fit).read_text())
    chosen = json.loads(pathlib.Path(args.alloc).read_text())["chosen"]
    task = load_task_by_id(fit["task"])
    slots = [{**s, "phi": m[0], "x": m[1], "y": m[2]} for s, m in zip(fit["slots"], fit["means"])]
    data = {"n": fit["n"], "ops": fit["ops"], "slots": slots}
    rng = random.Random(args.seed)
    pick = [r["words"][rng.choices(range(len(r["words"])), weights=r["counts"])[0]] for r in chosen]
    circ = Circuit(data)
    frame = [word_matrix(w) for w in pick]
    d = phase_distance(circ.run(frame), verify.target_unitary(task))
    gates = drawn_gates(data, pick)
    res = verify.count_resources(fit["n"], 0, [(g[0], tuple(g[1:])) for g in gates])
    print(json.dumps({"seed": args.seed, "error": d, "passes": d <= task["epsilon"], "t_count": res["t_count"],
                      "t_depth": res["t_depth"]}))
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps(gates) + "\n")

# --- checks of the certificate ---

def _embed(M, q, n):
    return np.kron(np.kron(np.eye(2 ** q), M), np.eye(2 ** (n - 1 - q)))


def soundness_instance(seed):
    """A random 3- or 4-qubit circuit of slots, Clifford runs and CNOTs: (B, Choi lower bound of the exact channel)."""
    rng = np.random.default_rng(seed)
    n = 3 + seed % 2
    ops, slots = [], []
    for _ in range(int(rng.integers(6, 12))):
        kind = rng.choice(["cnot", "run", "slot", "slot"])
        q = int(rng.integers(n))
        if kind == "cnot":
            t = int((q + rng.integers(1, n)) % n)
            ops.append(["CNOT", q, t])
        elif kind == "run":
            ops.append(["run", q, CLIFFORDS[int(rng.integers(24))][1]])
        else:
            slots.append({"q": q, "left": CLIFFORDS[int(rng.integers(24))][1],
                          "right": CLIFFORDS[int(rng.integers(24))][1], "phi": float(rng.uniform(-3, 3)),
                          "x": 0.0, "y": 0.0})
            ops.append(["slot", len(slots) - 1])
    if not slots:
        return soundness_instance(seed + 1000)
    data = {"n": n, "ops": ops, "slots": slots}
    circ = Circuit(data)
    shifted = [rz(s["phi"] + float(rng.normal(0, 3e-3))) for s in slots]
    V = circ.run(shifted)
    chosen = []
    for s in slots:
        budget = float(10 ** rng.uniform(-5, -2.5))
        chosen.append(rotation_mixture(s["phi"], budget))
    d, noise, B = certificate(data, chosen, V)
    # the exact averaged channel, as a superoperator on row-major vec(rho)
    S = np.eye(4 ** n, dtype=complex)
    for op in ops:
        if op[0] == "run":
            M = _embed(word_matrix(op[2]), op[1], n)
            S = np.kron(M, M.conj()) @ S
        elif op[0] == "slot":
            s, r = slots[op[1]], chosen[op[1]]
            mix = sum((c / DEN) * np.kron(M, M.conj()) for c, M in
                      ((c, _embed(circ.mean(op[1], word_matrix(w)), s["q"], n)) for c, w in zip(r["counts"], r["words"])))
            S = mix @ S
        else:
            M = Circuit({"n": n, "ops": [op], "slots": []}).run([])
            S = np.kron(M, M.conj()) @ S
    D = 2 ** n

    def choi(Sop):
        return Sop.reshape(D, D, D, D).transpose(0, 2, 1, 3).reshape(D * D, D * D) / D
    J = choi(S) - choi(np.kron(V, V.conj()))
    lower = 0.5 * float(np.sum(np.abs(np.linalg.eigvalsh(0.5 * (J + J.conj().T)))))
    return {"seed": seed, "n": n, "slots": len(slots), "d": d, "noise": noise, "B": B, "lower": lower,
            "ratio": B / lower if lower else None, "sound": B >= lower * (1 - 1e-9)}


def cmd_soundness(args):
    rows = _map(soundness_instance, list(range(args.seed, args.seed + args.instances)), args.workers)
    for r in rows:
        print(json.dumps(r))
    ratios = [r["ratio"] for r in rows if r["ratio"]]
    print(json.dumps({"instances": len(rows), "all_sound": all(r["sound"] for r in rows),
                      "ratio_min": min(ratios), "ratio_median": float(np.median(ratios)), "ratio_max": max(ratios)}))


def _exact_job(seed):
    rng = np.random.default_rng(seed)
    phi = float(rng.uniform(-math.pi, math.pi))
    budget = float(10 ** rng.uniform(-12, -4))
    mix = rotation_mixture(phi, budget)
    W = rz(phi)
    d = delta(W, mix["counts"], mix["words"])
    t0 = time.perf_counter()
    ex = exact_half_diamond(W, mix["counts"], mix["words"], seed=seed)
    row = {"seed": seed, "phi": phi, "budget": budget, "t": mix["t"], "support": len(mix["words"]), "delta": d,
           "exact": ex, "lower": choi_lower(W, mix["counts"], mix["words"]),
           "exact_seconds": round(time.perf_counter() - t0, 3),
           "deterministic_t": t_of(gridsynth(phi, budget))}
    if seed % 20 == 0:
        row["sdp"] = sdp_half_diamond(W, mix["counts"], mix["words"])
    return row


def cmd_exact(args):
    rows = _map(_exact_job, list(range(args.mixtures)), args.workers)
    rows.sort(key=lambda r: r["seed"])
    bad_low = [r["seed"] for r in rows if r["exact"] < r["lower"] * (1 - 1e-9)]
    bad_high = [r["seed"] for r in rows if r["exact"] > r["delta"]]
    sdp = [abs(r["sdp"] - r["exact"]) / r["exact"] for r in rows if "sdp" in r]
    out = {"mixtures": len(rows), "below_lower": bad_low, "above_delta": bad_high,
           "delta_over_exact_max": max(r["delta"] / r["exact"] for r in rows),
           "delta_over_exact_median": float(np.median([r["delta"] / r["exact"] for r in rows])),
           "exact_over_lower_max": max(r["exact"] / r["lower"] for r in rows),
           "sdp_checked": len(sdp), "sdp_relative_difference_max": max(sdp) if sdp else None,
           "exact_seconds_max": max(r["exact_seconds"] for r in rows)}
    print(json.dumps(out))
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps({"summary": out, "rows": rows}) + "\n")


def _argmax_r(W, counts, words, seed=0):
    """The input (Bloch vector of the reduced state) at which exact_half_diamond's search ends."""
    J = choi_difference(W, counts, words)
    Js = J / max(1e-300, float(np.max(np.abs(J))))
    best = (_objective(Js, np.zeros(3)), np.zeros(3))
    rng = np.random.default_rng(seed)
    for k in range(6):
        u0 = np.zeros(3) if k == 0 else rng.normal(size=3) * rng.uniform(0, 1) / math.sqrt(3)
        res = minimize(lambda u: -_objective(Js, u if np.linalg.norm(u) <= 1 else u / np.linalg.norm(u)), u0,
                       method="Nelder-Mead", options={"xatol": 1e-10, "fatol": 1e-14, "maxiter": 4000})
        if -res.fun > best[0]:
            u = res.x if np.linalg.norm(res.x) <= 1 else res.x / np.linalg.norm(res.x)
            best = (-res.fun, u)
    return best[1]


def high_precision(phi, counts, words, r, dps=40):
    """delta and the exact objective at input r, both in mpmath at dps digits."""
    import mpmath
    with mpmath.workdps(dps):
        h = mpmath.sqrt(2) / 2
        w8 = mpmath.exp(1j * mpmath.pi / 4)
        gate = {"H": mpmath.matrix([[h, h], [h, -h]]), "S": mpmath.matrix([[1, 0], [0, 1j]]),
                "s": mpmath.matrix([[1, 0], [0, -1j]]), "X": mpmath.matrix([[0, 1], [1, 0]]),
                "Y": mpmath.matrix([[0, -1j], [1j, 0]]), "Z": mpmath.matrix([[1, 0], [0, -1]]),
                "T": mpmath.matrix([[1, 0], [0, w8]]), "t": mpmath.matrix([[1, 0], [0, mpmath.conj(w8)]])}
        ph = mpmath.mpf(phi)
        W = mpmath.matrix([[mpmath.exp(-0.5j * ph), 0], [0, mpmath.exp(0.5j * ph)]])

        def opnorm(M):
            return max(mpmath.svd_c(M, compute_uv=False))
        Es, ps = [], [mpmath.mpf(n) / DEN for n in counts]
        for word in words:
            M = mpmath.eye(2)
            for ch in word:
                M = gate[ch] * M
            A = W.H * M
            z = mpmath.sqrt(mpmath.det(A))
            M = M / z
            if mpmath.re((W.H * M)[0, 0] + (W.H * M)[1, 1]) < 0:
                M = -M
            Es.append(M - W)
        mean = sum((p * E for p, E in zip(ps, Es)), mpmath.zeros(2))
        d = opnorm(mean) + sum(p * opnorm(E) ** 2 for p, E in zip(ps, Es)) / 2
        vec = lambda M: mpmath.matrix([M[0, 0], M[0, 1], M[1, 0], M[1, 1]])  # noqa: E731
        J = vec(W) * vec(mean).H + vec(mean) * vec(W).H
        for p, E in zip(ps, Es):
            J += p * vec(E) * vec(E).H
        sig = mpmath.matrix([[1 + r[2], r[0] - 1j * r[1]], [r[0] + 1j * r[1], 1 - r[2]]]) / 2
        ev, Q = mpmath.eighe(sig)
        root = Q * mpmath.diag([mpmath.sqrt(max(x, 0)) for x in ev]) * Q.H
        K = mpmath.zeros(4)
        for i in range(2):
            for a in range(2):
                for b in range(2):
                    K[2 * i + a, 2 * i + b] = root[a, b]
        X = K * J * K
        X = (X + X.H) / 2
        obj = sum(abs(x) for x in mpmath.eighe(X, eigvals_only=True)) / 2
        return float(d), float(obj)


def cmd_recheck(args):
    """The mixtures where the exact value came out above delta, recomputed at 40 digits."""
    data = json.loads(pathlib.Path(args.exact).read_text())
    rows = {r["seed"]: r for r in data["rows"]}
    for seed in data["summary"]["above_delta"]:
        r = rows[seed]
        mix = rotation_mixture(r["phi"], r["budget"])
        W = rz(r["phi"])
        x = _argmax_r(W, mix["counts"], mix["words"], seed=seed)
        d, obj = high_precision(r["phi"], mix["counts"], mix["words"], x)
        print(json.dumps({"seed": seed, "delta_float": r["delta"], "exact_float": r["exact"], "delta_40": d,
                          "objective_40": obj, "ordered": obj <= d, "slack": mix_slack(mix["words"])}), flush=True)

def cmd_curve(args):
    """Mixtures against single gridsynth words at the same per-rotation budget, on random angles."""
    rng = np.random.default_rng(args.seed)
    rows = []
    for _ in range(args.angles):
        phi = float(rng.uniform(-math.pi, math.pi))
        mix = rotation_mixture(phi, args.budget)
        det = gridsynth(phi, args.budget)
        rows.append({"phi": phi, "mixed_t": mix["t"], "deterministic_t": t_of(det), "delta": mix["delta"],
                     "support": len(mix["words"])})
        print(json.dumps(rows[-1]), flush=True)
    print(json.dumps({"budget": args.budget, "mixed_t_mean": float(np.mean([r["mixed_t"] for r in rows])),
                      "deterministic_t_mean": float(np.mean([r["deterministic_t"] for r in rows]))}))


def _pygs_job(args):
    seed, eps, M = args
    from pygridsynth.mixed_synthesis import mixed_synthesis_sequential
    rng = np.random.default_rng(seed)
    phi = float(rng.uniform(-math.pi, math.pi))
    W = rz(phi)
    t0 = time.perf_counter()
    res = mixed_synthesis_sequential(W, 1, eps, M, seed=seed)
    seconds = time.perf_counter() - t0
    if res is None:
        return {"seed": seed, "phi": phi, "failed": True}
    circuits, _, probs, _, _ = res
    keep = [k for k, x in enumerate(probs) if x > 1e-12]
    words = ["".join(ch for ch in circuits[k].to_simple_str() if ch != "W") for k in keep]
    n = [int(round(probs[k] / sum(probs[i] for i in keep) * DEN)) for k in keep]
    n[int(np.argmax(n))] += DEN - sum(n)
    d = delta(W, n, words)
    ours = rotation_mixture(phi, d + mix_slack(words))
    return {"seed": seed, "phi": phi, "eps": eps, "M": M, "pygridsynth_t": max(t_of(w) for w in words),
            "pygridsynth_support": len(words), "pygridsynth_delta": d, "pygridsynth_seconds": round(seconds, 1),
            "ours_t": ours["t"], "ours_delta": ours["delta"], "deterministic_t": t_of(gridsynth(phi, d))}


def cmd_pygs(args):
    """pygridsynth 2.0.0's own mixed synthesis on random angles, against this generator at the same delta."""
    rows = _map(_pygs_job, [(s, args.eps, args.M) for s in range(args.angles)], args.workers)
    for r in rows:
        print(json.dumps(r))
    ok = [r for r in rows if not r.get("failed")]
    print(json.dumps({"angles": len(rows), "failed": len(rows) - len(ok),
                      "pygridsynth_t_mean": float(np.mean([r["pygridsynth_t"] for r in ok])),
                      "ours_t_mean": float(np.mean([r["ours_t"] for r in ok])),
                      "deterministic_t_mean": float(np.mean([r["deterministic_t"] for r in ok]))}))

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("curve")
    p.add_argument("--angles", type=int, default=20)
    p.add_argument("--budget", type=float, required=True)
    p.add_argument("--seed", type=int, default=1)
    p = sub.add_parser("exact")
    p.add_argument("--mixtures", type=int, default=1000)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--out")
    for name in ("bound", "steps"):
        p = sub.add_parser(name)
        p.add_argument("id")
        p.add_argument("--workers", type=int, default=1)
        p.add_argument("--out")
        if name == "steps":
            p.add_argument("--table", required=True)
    p = sub.add_parser("time")
    p.add_argument("id")
    p.add_argument("table")
    p.add_argument("--repeat", type=int, default=2)
    p.add_argument("--out")
    p = sub.add_parser("cost")
    p.add_argument("id")
    p.add_argument("table")
    p.add_argument("--repeat", type=int, default=3)
    p = sub.add_parser("slots")
    p.add_argument("id")
    p.add_argument("--out", required=True)
    p = sub.add_parser("fit")
    p.add_argument("slots")
    p.add_argument("--out", required=True)
    p.add_argument("--plain", action="store_true")
    p.add_argument("--rho", type=float, default=3e-4)
    p.add_argument("--iterations", type=int, default=60)
    p = sub.add_parser("words")
    p.add_argument("fit")
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--limit", type=int)
    p.add_argument("--out", required=True)
    p = sub.add_parser("allocate")
    p.add_argument("fit")
    p.add_argument("words")
    p.add_argument("--out")
    p = sub.add_parser("draw")
    p.add_argument("fit")
    p.add_argument("alloc")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out")
    p = sub.add_parser("recheck")
    p.add_argument("exact")
    p = sub.add_parser("pygs")
    p.add_argument("--angles", type=int, default=20)
    p.add_argument("--eps", type=float, default=1e-3)
    p.add_argument("--M", type=int, default=16)
    p.add_argument("--workers", type=int, default=1)
    p = sub.add_parser("soundness")
    p.add_argument("--instances", type=int, default=60)
    p.add_argument("--seed", type=int, default=304)
    p.add_argument("--workers", type=int, default=1)
    args = ap.parse_args(argv)
    {"curve": cmd_curve, "exact": cmd_exact, "bound": cmd_bound, "time": cmd_time, "slots": cmd_slots, "fit": cmd_fit,
     "words": cmd_words, "allocate": cmd_allocate, "soundness": cmd_soundness, "pygs": cmd_pygs, "recheck": cmd_recheck, "draw": cmd_draw, "cost": cmd_cost,
     "steps": cmd_steps}[args.cmd](args)


if __name__ == "__main__":
    main()
