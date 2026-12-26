"""Does a 100-qubit Schwinger model with truncated electric interactions fit the certified bound?

    uv run --frozen --group dev python spikes/schwinger_truncated.py check
    uv run --frozen --group dev python spikes/schwinger_truncated.py census
    uv run --frozen --group dev python spikes/schwinger_truncated.py work [--expansion 4 5 6] [--order 4 bm4]
    uv run --frozen --group dev python spikes/schwinger_truncated.py tune [--expansion 4] [--order 4 bm4]
    uv run --frozen --group dev python spikes/schwinger_truncated.py chains

For fieldnotes/2026-12-25-schwinger-truncated-100q-pilot.md (issue 310). The model is that of
Farrell, Illa, Ciavarella and Savage, "Quantum Simulations of Hadron Dynamics in the Schwinger
Model using 112 Qubits" (arXiv:2401.08044v2, Phys. Rev. D 109, 114510): staggered fermions on 2L
qubits, open boundaries, no background field, Jordan-Wigner,

    H = (m/2) sum_j (-1)^j Z_j + (1/4) sum_j (X_j X_{j+1} + Y_j Y_{j+1}) + H_el(lambda),

with H_el(lambda) the CP-symmetric electric interaction of the Q = 0 sector truncated beyond lambda
spatial sites (their Eq. 5 for even L, the appendix's form for odd L), m = 0.5, g = 0.3. Identity
terms are dropped. Everything else uses the bound of verify/certified.py as it stands (formula_rows,
structure, certify, resources) and the certified tuning of baselines/baselines.py; the task dicts
are built here in memory, in the shape of the 100-qubit task files, and nothing under suite/ is written.

- check:  exact (rational) checks of the builder: Eq. 5 at lambda = 1 against the paper's own Pauli
          form, Eq. 6, for even L; Eq. 5 untruncated against the CP-symmetric form, Eq. 2, and Eq. 2
          against the electric term of Eq. 1, on every Q = 0 basis state, for small L.
- census: terms, their range, lambda_1 and the time of the 10-qubit member by the suite's spectral rule.
- work:   units of work of the bound at 100 qubits for each grouping, formula, middle group and
          expansion order, and the fewest steps for the formula bound to reach epsilon / 2.
- tune:   baselines.tune_certified with real gridsynth words at the given expansion order, checked
          again by structure() and certify().
- chains: the same figures (formula and grouping ratios, distinct angles a step) for the two 100-qubit
          chains, from their committed baselines and one more tuning of the Heisenberg chain.
"""

import argparse
import itertools
import json
import math
import pathlib
import sys
import time
from fractions import Fraction as F
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "verify"), str(ROOT / "baselines")]
from verify import certified  # noqa: E402
import baselines  # noqa: E402

EPS = 1e-3
MAX_WORK = 60_000_000  # the cap of both 100-qubit tasks
MAX_TERMS = 20_000
MASS, COUPLING = F(1, 2), F(3, 10)  # m = 0.5, g = 0.3: "used throughout this work" (arXiv:2401.08044, Sec. II)
LAMBDA = 1  # "lambda-bar = 1 will be used for demonstration purposes in the remainder of this work"
SITES = 50  # spatial sites at 100 qubits; the paper's hardware run has 56
FAMILY_SITES = 5  # the 10-qubit member, whose spectral-rule time the 100-qubit task takes
CHAIN_TASKS = ("lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3", "lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3")


# --- diagonal operators: {frozenset of qubits carrying Z: coefficient} ---

def _mul(a, b):
    out = {}
    for (sa, ca), (sb, cb) in itertools.product(a.items(), b.items()):
        k = sa ^ sb
        out[k] = out.get(k, 0) + ca * cb
    return out


def _lin(*pairs):
    out = {}
    for c, op in pairs:
        for k, v in op.items():
            out[k] = out.get(k, 0) + c * v
    return out


def charge(k):
    """Q_k = -(1/2) [Z_k + (-1)^k]."""
    return {frozenset([k]): F(-1, 2), frozenset(): F(-(-1) ** k, 2)}


def qbar(n):
    return _lin((1, charge(2 * n)), (1, charge(2 * n + 1)))


def dipole(n):
    return _lin((1, charge(2 * n)), (-1, charge(2 * n + 1)))


def electric_truncated(L, lam):
    """H_el^(Q=0)(lambda) of arXiv:2401.08044: Eq. 5 for even L, the form of its appendix for odd L. With g^2/2."""
    terms = []  # (coefficient, operator a, operator b) for coefficient a b

    def add(c, a, b):
        terms.append((F(c), a, b))
    if L % 2 == 0:
        h = L // 2
        for n in range(h):
            add(F(L) - F(5, 4) - 2 * n, qbar(n), qbar(n))
            add(F(1, 2), qbar(n), dipole(n))
            add(F(1, 4), dipole(n), dipole(n))
            add(F(3, 4) + 2 * n, qbar(h + n), qbar(h + n))
            add(F(-1, 2), qbar(h + n), dipole(h + n))
            add(F(1, 4), dipole(h + n), dipole(h + n))
        for n in range(h - 1):
            for m in range(n + 1, min(h - 1, n + lam) + 1):
                add(2 * (L - 1 - 2 * m), qbar(n), qbar(m))
                add(1, qbar(n), dipole(m))
                add(2 * (1 + 2 * n), qbar(h + n), qbar(h + m))
                add(-1, qbar(h + m), dipole(h + n))
    else:
        h, c = (L + 1) // 2, (L - 1) // 2
        for n in range((L - 3) // 2 + 1):
            add(F(L) - F(5, 4) - 2 * n, qbar(n), qbar(n))
            add(F(1, 2), qbar(n), dipole(n))
            add(F(1, 4), dipole(n), dipole(n))
            add(F(7, 4) + 2 * n, qbar(h + n), qbar(h + n))
            add(F(-1, 2), qbar(h + n), dipole(h + n))
            add(F(1, 4), dipole(h + n), dipole(h + n))
        add(F(1, 4), qbar(c), qbar(c))
        add(F(1, 4), dipole(c), dipole(c))
        for n in range((L - 5) // 2 + 1):
            for m in range(n + 1, min((L - 3) // 2, n + lam) + 1):
                add(2 * (L - 1 - 2 * m), qbar(n), qbar(m))
                add(1, qbar(n), dipole(m))
                add(2 * (2 + 2 * n), qbar(h + n), qbar(h + m))
                add(-1, qbar(h + m), dipole(h + n))
        for n in range(1, min(c, lam) + 1):
            add(F(1, 2), qbar(c - n), qbar(c))
            add(F(1, 2), qbar(c - n), dipole(c))
            add(F(1, 2), qbar(c + n), qbar(c))
            add(F(-1, 2), qbar(c + n), dipole(c))
    g2 = COUPLING ** 2 / 2
    return _lin(*((g2 * c, _mul(a, b)) for c, a, b in terms))


def electric_eq6(L):
    """The paper's Pauli form of the lambda = 1 interaction, Eq. 6, identity dropped. Even L >= 4."""
    out, h = {}, L // 2

    def z(*qs, c):
        k = frozenset(qs)
        out[k] = out.get(k, 0) + F(c)
    for n in range(h):
        z(2 * n, 2 * n + 1, c=F(L, 2) - F(3, 4) - n)
        z(L + 2 * n, L + 2 * n + 1, c=n + F(1, 4))
    for n in range(1, h - 1):
        for q, c in ((2 * n, 2), (2 * n + 1, 1), (L + 2 * n, -1), (L + 2 * n + 1, -2)):
            z(q, c=F(c, 2))
    for q, c in ((0, 2), (1, 1), (L - 2, 1), (L + 1, -1), (2 * L - 2, -1), (2 * L - 1, -2)):
        z(q, c=F(c, 2))
    for n in range(h - 1):
        for a in (2 * n, 2 * n + 1):
            z(a, 2 * n + 2, c=F(L, 2) - F(5, 4) - n)
            z(a, 2 * n + 3, c=F(L, 2) - F(7, 4) - n)
        for a in (L + 2 * n + 2, L + 2 * n + 3):
            z(a, L + 2 * n, c=n + F(1, 4))
            z(a, L + 2 * n + 1, c=n + F(3, 4))
    g2 = COUPLING ** 2 / 2
    return {k: g2 * v for k, v in out.items() if v}


def electric_cp(L):
    """Eq. 2: the CP-symmetric electric interaction of the Q = 0 sector, untruncated."""
    def sq(ks):
        s = _lin(*((1, charge(k)) for k in ks))
        return _mul(s, s)
    parts = [(1, sq(range(j + 1))) for j in range(L - 1)]
    parts += [(1, sq(range(j, 2 * L))) for j in range(L + 1, 2 * L)]
    parts += [(F(1, 2), sq(range(L))), (F(1, 2), sq(range(L, 2 * L)))]
    return _lin(*((COUPLING ** 2 / 2 * c, op) for c, op in parts))


def electric_full(L):
    """The electric term of Eq. 1, (g^2/2) sum_{j <= 2L-2} (sum_{k <= j} Q_k)^2."""
    parts = []
    for j in range(2 * L - 1):
        s = _lin(*((1, charge(k)) for k in range(j + 1)))
        parts.append((COUPLING ** 2 / 2, _mul(s, s)))
    return _lin(*parts)


def value(op, bits):
    """The diagonal entry of op on a basis state, bits[q] = 1 for Z_q = -1."""
    return sum(c * (-1) ** sum(bits[q] for q in k) for k, c in op.items())


def without_identity(op):
    return {k: v for k, v in op.items() if k and v}


def check():
    for L in (4, 6, 8, 12, 50):
        a, b = without_identity(electric_truncated(L, 1)), electric_eq6(L)
        print(f"L = {L}: Eq. 5 at lambda = 1 equals Eq. 6 term by term: {a == b} ({len(a)} terms)")
        assert a == b
    for L in (3, 4, 5, 6):
        trunc, cp, full = electric_truncated(L, L), electric_cp(L), electric_full(L)
        worst = [F(0)] * 2
        for bits in itertools.product((0, 1), repeat=2 * L):
            if sum(bits) != L:  # Q = -(1/2) sum Z_k = 0 means as many 1s as 0s
                continue
            worst[0] = max(worst[0], abs(value(trunc, bits) - value(cp, bits)))
            worst[1] = max(worst[1], abs(value(cp, bits) - value(full, bits)))
        print(f"L = {L}: on Q = 0, |Eq. 5 untruncated - Eq. 2| <= {worst[0]}, |Eq. 2 - Eq. 1| <= {worst[1]}")
        assert worst == [0, 0]


# --- the task ---

def pauli(n, letters):
    return "".join(letters.get(q, "I") for q in range(n))


def colours(pairs):
    """Greedy colouring of supports into sets of disjoint ones, so that file order gives a shallow T-depth layout."""
    layers = []
    for p in sorted(pairs, key=lambda s: (max(s) - min(s), min(s))):
        for layer in layers:
            if not any(set(p) & set(o) for o in layer):
                layer.append(p)
                break
        else:
            layers.append([p])
    return [p for layer in layers for p in layer]


def terms(L, lam=LAMBDA, mass=MASS):
    """The Pauli terms, without identity: hops by parity of the bond, then single Z, then ZZ in colours."""
    n = 2 * L
    out = []
    for parity in (0, 1):
        for j in range(parity, n - 1, 2):
            out += [[pauli(n, {j: "X", j + 1: "X"}), 0.25], [pauli(n, {j: "Y", j + 1: "Y"}), 0.25]]
    diag = without_identity(_lin((1, electric_truncated(L, lam)),
                                 *((mass / 2 * (-1) ** j, {frozenset([j]): F(1)}) for j in range(n))))
    out += [[pauli(n, {q: "Z"}), float(diag[frozenset([q])])] for q in range(n) if frozenset([q]) in diag]
    pairs = [tuple(sorted(k)) for k in diag if len(k) == 2]
    assert all(len(k) <= 2 for k in diag)
    out += [[pauli(n, {a: "Z", b: "Z"}), float(diag[frozenset(p)])] for p in colours(pairs) for a, b in [p]]
    return out


def spectral_time(L):
    import numpy as np
    from hamiltonian import hamiltonian_matrix
    H = hamiltonian_matrix(2 * L, [(p, c) for p, c in terms(L)])
    ev = np.linalg.eigvalsh(H)
    n = 2 * L
    sector = [i for i in range(1 << n) if bin(i).count("1") == L]
    ev0 = np.linalg.eigvalsh(H[np.ix_(sector, sector)])
    return (float(f"{math.pi / (ev[-1] - ev[0]):.2g}"), float(ev[-1] - ev[0]), float(ev0[-1] - ev0[0]))


def task(L=SITES, t=None):
    ts = terms(L)
    t = t if t is not None else spectral_time(FAMILY_SITES)[0]
    return {"id": f"lattice-evolution.schwinger-truncated-{2 * L}q-t{t}-eps1e-3", "model": "schwinger_truncated",
            "target_qubits": 2 * L, "system_qubits": 2 * L, "controlled": False, "check": "bound",
            "max_ancillas": 0, "max_terms": MAX_TERMS, "max_work": MAX_WORK, "t": t, "epsilon": EPS, "terms": ts,
            "lambda1_t": round(t * math.fsum(abs(c) for _, c in ts), 7)}


def census():
    t, spread, spread0 = spectral_time(FAMILY_SITES)
    print(f"10-qubit member (L = 5): full-space spread {spread:.6f}, t = pi / spread = {math.pi / spread:.6f} -> {t}; "
          f"Q = 0 sector spread {spread0:.6f} (pi / spread = {math.pi / spread0:.4f})")
    for L in (3, 4, 6):
        tl, s, s0 = spectral_time(L)
        print(f"  L = {L} ({2 * L} qubits): spectral-rule t = {tl} (spread {s:.4f}, Q = 0: {s0:.4f})")
    tk = task()
    kinds = {}
    for p, c in tk["terms"]:
        sup = [q for q, ch in enumerate(p) if ch != "I"]
        key = ("".join(sorted(set(p) - {"I"})) + str(len(sup)), sup[-1] - sup[0])
        kinds[key] = kinds.get(key, 0) + 1
    coeffs = sorted({c for _, c in tk["terms"]})
    print(f"100 qubits: {len(tk['terms'])} terms; by (letters+weight, range): {sorted(kinds.items())}")
    print(f"  distinct coefficients {len(coeffs)}, from {coeffs[0]} to {coeffs[-1]}; lambda_1 = "
          f"{math.fsum(abs(c) for _, c in tk['terms']):.6f}, lambda_1 t = {tk['lambda1_t']} at t = {tk['t']}")
    full = without_identity(electric_full(SITES))
    print(f"  untruncated electric term (Eq. 1) at 100 qubits: {len(full)} Z and ZZ terms")


# --- groupings, bound and tuning ---

GROUPINGS = ("pauli-type", "even-odd-diagonal")
_split = baselines.split_terms


def split_terms(ts, grouping):
    """baselines.split_terms, plus "even-odd-diagonal": even hops, odd hops, then every Z and ZZ term."""
    if grouping != "even-odd-diagonal":
        return _split(ts, grouping)
    groups = [[], [], []]
    for p, c in ts:
        sup = [q for q, ch in enumerate(p) if ch != "I"]
        groups[2 if set(p) <= {"I", "Z"} else sup[0] % 2].append((p, c))
    return [g for g in groups if g]


def unit_rows(tk, order, grouping, middle, expansion, cap=10 ** 9):
    with mock.patch.object(baselines, "split_terms", split_terms), \
            mock.patch.object(baselines, "CERTIFIED_EXPANSION", expansion), \
            mock.patch.dict(baselines.CERTIFIED_EXPANSION_BY_MODEL, {"schwinger_truncated": expansion}):
        unit = baselines.certified_formula(tk, None, order=order, grouping=grouping, middle=middle, steps=1,
                                           precision=None)
    work = certified._Work(cap)
    rows = certified.formula_rows([{(x, z): c for x, z, c, _ in f} for f in unit.factors],
                                  certified.hamiltonian(tk), expansion, work)
    return unit, rows, work.done


def bound_at(rows, steps):
    return steps * math.fsum(c / (m + 1) / steps ** (m + 1) for m, c in enumerate(rows)) * (1.0 + certified.ROUNDING)


def fewest_steps(rows, target):
    r = 1
    while bound_at(rows, r) > target:
        r += 1
    return r


def _order(text):
    return int(text) if text.isdigit() else text


def work(expansions, orders, groupings, middles=None, cap=4 * MAX_WORK):
    tk = task()
    for grouping, order, expansion in itertools.product(groupings, orders, expansions):
        for middle in middles if middles is not None else range(3):
            t0 = time.perf_counter()
            try:
                unit, rows, done = unit_rows(tk, order, grouping, middle, expansion, cap=cap)
            except certified.WorkCap:
                print(f"{grouping} {order} middle={middle} expansion {expansion}: over {cap:,} units "
                      f"after {time.perf_counter() - t0:.0f} s", flush=True)
                continue
            print(f"{grouping} {order} middle={middle} expansion {expansion}: {len(unit.factors)} factors, "
                  f"{unit.terms()} rotations a step, work {done:,} ({done / MAX_WORK:.1%} of the cap), "
                  f"{time.perf_counter() - t0:.0f} s; steps for bound <= eps/2: {fewest_steps(rows, EPS / 2)}, "
                  f"<= 0.98 eps: {fewest_steps(rows, 0.98 * EPS)}; rows {[f'{r:.3g}' for r in rows]}", flush=True)


def distinct_angles(formula):
    return len({abs(c) for f in formula.factors for _, _, c, _ in f})


def report(tk, formula, recipe, seconds):
    formula = certified.parse(certified.dumps(tk["id"], formula), "the tuned formula")["formula"]  # as a file reads
    certified.structure(formula, tk)
    cert = certified.certify(formula, tk)
    res = certified.resources(formula, tk["target_qubits"])
    print(f"  {recipe}: steps {res['steps']}, factors {res['factors']}, T {res['t_count']:,}, T-depth "
          f"{res['t_depth']:,}, rotations {res['rotations']:,}, distinct angles a step {distinct_angles(formula)}, "
          f"certified {cert['certified_error']:.4e} (formula {cert['formula_bound']:.3e}, words "
          f"{cert['word_error']:.3e}), work {cert['work']:,}, passed {cert['certified_error'] <= 0.98 * EPS}; "
          f"{seconds:.0f} s", flush=True)
    return res, cert


def tune(expansion, orders, groupings, t=None):
    tk = task(t=t)
    print(f"{tk['id']}: {len(tk['terms'])} terms, t = {tk['t']}, expansion {expansion}")
    for grouping, order in itertools.product(groupings, orders):
        t0 = time.perf_counter()
        with mock.patch.object(baselines, "split_terms", split_terms), \
                mock.patch.object(baselines, "CERTIFIED_EXPANSION", expansion), \
                mock.patch.dict(baselines.CERTIFIED_EXPANSION_BY_MODEL, {"schwinger_truncated": expansion}):
            formula, recipe = baselines.tune_certified(tk, order, grouping, log=lambda m: print(m, flush=True))
        report(tk, formula, recipe, time.perf_counter() - t0)


def chains(tune_heisenberg, certify=False):
    vmod = baselines.verify
    for tid in CHAIN_TASKS:
        tk, _ = vmod.load_task(tid)
        print(f"{tid}: {len(tk['terms'])} terms, t = {tk['t']}, lambda1 t = {tk['lambda1_t']}")
        for sub in sorted((ROOT / "submissions").glob(f"*{tid.split('.')[1].split('-t')[0]}*")):
            text = (sub / "circuit.txt").read_text()
            formula = certified.parse(text, sub.name)["formula"]
            res = certified.resources(formula, 100)
            env = json.loads((sub / "submission.json").read_text())
            cert = ""
            if certify:
                t0 = time.perf_counter()
                c = certified.certify(formula, tk)
                cert = (f", expansion {formula.order}, work {c['work']:,} ({c['work'] / MAX_WORK:.1%} of the cap), "
                        f"certified {c['certified_error']:.4e}, {time.perf_counter() - t0:.0f} s")
            print(f"  {sub.name}: steps {res['steps']}, factors {res['factors']}, T {res['t_count']:,}, T-depth "
                  f"{res['t_depth']:,}, rotations {res['rotations']:,}, distinct angles a step "
                  f"{distinct_angles(formula)}, recipe {env.get('recipe', {}).get('grouping')} "
                  f"{env.get('recipe', {}).get('order')}{cert}", flush=True)
    if tune_heisenberg:
        tk, _ = vmod.load_task(CHAIN_TASKS[0])
        t0 = time.perf_counter()
        formula, recipe = baselines.tune_certified(tk, 4, "pauli-type", log=lambda m: print(m, flush=True))
        report(tk, formula, recipe, time.perf_counter() - t0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["check", "census", "work", "tune", "chains"])
    ap.add_argument("--expansion", type=int, nargs="+", default=[4, 5, 6])
    ap.add_argument("--order", nargs="+", default=["4", "bm4"])
    ap.add_argument("--grouping", nargs="+", default=list(GROUPINGS))
    ap.add_argument("--middle", type=int, nargs="+")
    ap.add_argument("--time", type=float)
    ap.add_argument("--cap", type=int, default=4 * MAX_WORK, help="work: stop a bound past this many units")
    ap.add_argument("--tune-heisenberg", action="store_true")
    ap.add_argument("--certify", action="store_true", help="chains: certify each committed entry, for its work")
    a = ap.parse_args()
    orders = [_order(o) for o in a.order]
    if a.command == "check":
        check()
    elif a.command == "census":
        census()
    elif a.command == "work":
        work(a.expansion, orders, a.grouping, a.middle, a.cap)
    elif a.command == "tune":
        tune(a.expansion[0], orders, a.grouping, a.time)
    else:
        chains(a.tune_heisenberg, a.certify)


if __name__ == "__main__":
    main()
