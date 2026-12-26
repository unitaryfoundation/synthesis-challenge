"""Figures for issue 381 (a block-encoding track): the extended check of `select_rotations.py`, H4 to H8 and FeMoco size.

Every circuit is built without measurement, as the track requires: a lookup is erased by running
it again, and every AND_UNC is the unitary inverse of its AND, 4 T gates. T gates per use leave out
the gradient state, which one copy serves for every use.

  chains  H4 (the committed Hamiltonian), H6 and H8 (closed-form integrals, STO-3G at 1 angstrom):
          Pauli strings, the squares expanded into pairs, the reflection with whole-basis rotations
          and the reflection with one orbital rotated at a time. Alpha, T per use, alpha x T, qubits,
          bound and check time, then the cross-checks and two refusals.
  shift   alpha of the reflected encoding of H + f1 N + f2 N^2 with (f1, f2) fitted, and its check.
  large   a random double-factorized Hamiltonian on 54 orbitals (108 system qubits), four factors,
          one orbital at a time, 42 bits of index and coin: alpha, T per use, check time, peak memory.

  python spikes/block_encoding_track.py chains --n 4
"""

import argparse
import math
import pathlib
import resource
import sys
import time

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import double_factorization as df  # noqa: E402
import select_rotations as sr  # noqa: E402


def per_use(tally):
    return sum(t for p, t in tally.items() if p != "phase gradient")


def timed(f, *a, **k):
    t0 = time.process_time()
    out = f(*a, **k)
    return out, time.process_time() - t0


def hamiltonian(n):
    if n == 4:
        terms, _ = df.h4()
        h, g = df.integrals(terms, 4)
    else:
        h, g = df.hydrogen_chain(n)
        terms = df.pauli_strings(h, g)
    return terms, h, g


def build(kind, terms, h, g, n, mu, b):
    """(circuit, alpha, tally, shift) for one kind of encoding."""
    if kind == "Pauli strings":
        c, alpha, tally = df.encode(df.pauli_groups(terms), 2 * n, mu, measure=False)
        return c, alpha, tally, None
    if kind == "expanded":
        c, alpha, tally = df.encode(df.factorize(h, g), 2 * n, mu, b, measure=False)
        return c, alpha, tally, None
    c, alpha, tally, f0 = df.encode_reflected(h, g, mu, mu, b, one_orbital=kind == "one orbital")
    return c, alpha, tally, {"f": (f0, 0.0, 0.0), "electrons": n, "value": f0}


def chains(n, mu, b, eps):
    terms, h, g = hamiltonian(n)
    target = sr.Integrals(h, g, traceless=True)
    lines = [f"H{n}: {len(terms)} strings, {2 * n} system qubits, mu = {mu}, b = {b}, epsilon = {eps:g}"]
    print(lines[0], flush=True)
    for kind in ("Pauli strings", "expanded", "whole basis", "one orbital"):
        (c, alpha, tally, shift), build_time = timed(build, kind, terms, h, g, n, mu, b)
        kw = {"measured": False, "shift": shift}
        r, sec = timed(sr.certify, c, terms, alpha, eps, **kw)
        line = (f"  {kind}: alpha {alpha:.3f}, T per use {per_use(tally)}, alpha x T {alpha * per_use(tally):.3g}, "
                f"{c['n']} qubits, {r['labels']} block qubits of which {r['label_bits'] - r['flags']} enumerated "
                f"and {r['flags']} flags, bound {r['bound']:.2e} ({'pass' if r['passed'] else 'fail'}), "
                f"checked in {sec:.1f} s, built in {build_time:.1f} s")
        if kind != "Pauli strings":
            rf, secf = timed(sr.certify, c, target, alpha, eps, **kw)
            line += f"\n    fermion form: bound {rf['bound']:.2e}, {secf:.1f} s"
            if shift:
                line += f"; f(N0) = f0 = {shift['value']:.6f}"
        # Structured labels against enumeration, on the same kind of circuit with 3 coin bits.
        small, alpha_s, _, _ = build(kind, terms, h, g, n, 3, b)
        sa, ta = timed(sr.certify, small, terms, alpha_s, None, **kw)
        sb, tb = timed(sr.certify, small, terms, alpha_s, None, labels="enumerate", **kw)
        agree = all(math.isclose(sa[k], sb[k], rel_tol=1e-9, abs_tol=1e-14) for k in ("bound", "operator_error"))
        line += (f"\n    at mu = 3, structured labels {sa['label_bits']} bits in {ta:.1f} s, enumerated "
                 f"{sb['label_bits']} bits in {tb:.1f} s: {'the same bound' if agree else 'DIFFERENT'}")
        wrong = sr.verdict(c, terms, alpha * 1.01, eps, **kw)
        altered = sr.verdict(drop_gate(c), terms, alpha, eps, **kw)
        line += f"\n    alpha 1% too large: {wrong}; one gate dropped: {altered}"
        lines.append(line)
        print(line, flush=True)
    return "\n".join(lines)


def drop_gate(c):
    """The first gate inside a rotation block, or without rotations the first CZ onto the system, dropped."""
    begin = [i + 1 for i, op in enumerate(c["ops"]) if op[0] == "BEGIN"]
    at = begin[0] if begin else next(i for i, op in enumerate(c["ops"]) if op[0] == "CZ" and op[2] in c["system"])
    return {**c, "ops": c["ops"][:at] + c["ops"][at + 1:]}


def shifted(h, g, f1, f2):
    n = len(h)
    return h + (f1 + f2) * np.eye(n), g + 2 * f2 * np.einsum("pq,rs->pqrs", np.eye(n), np.eye(n))


def shift(n, mu, b, eps):
    """The reflected alpha of H + f1 N + f2 N^2 over a grid of (f1, f2), then the best one built and checked."""
    from scipy.optimize import minimize
    terms, h, g = hamiltonian(n)
    base = df.reflected_figures(h, g)[0]
    fit = minimize(lambda f: df.reflected_figures(*shifted(h, g, *f))[0], [0.0, 0.0], method="Nelder-Mead",
                   options={"xatol": 1e-6, "fatol": 1e-9})
    f1, f2 = fit.x
    h2, g2 = shifted(h, g, f1, f2)
    c, alpha, tally, f0 = df.encode_reflected(h2, g2, mu, mu, b)
    # The circuit encodes (H + f1 N + f2 N^2 - its trace + f0) / alpha; H itself is traceless.
    trace = sr.number_shift((0.0, f1, f2), 2 * n, sr.MajoranaForm(2 * n))[0, 0]
    f = (f0 - trace, f1, f2)
    value = f[0] + f[1] * n + f[2] * n ** 2
    r, sec = timed(sr.certify, c, terms, alpha, eps, measured=False, shift={"f": f, "electrons": n, "value": value})
    line = (f"H{n}: reflected alpha {base:.3f} without a shift, {alpha:.3f} with f1 = {f1:.4f}, f2 = {f2:.4f}; "
            f"T per use {per_use(tally)}; the check of H + f(N), f(N0 = {n}) = {value:.6f}: bound {r['bound']:.2e} "
            f"({'pass' if r['passed'] else 'fail'} at {eps:g}) in {sec:.1f} s")
    print(line, flush=True)
    return line


def large(n, factors, mu, b, seed, whole):
    t0 = time.process_time()
    h, g = df.random_factorized(n, factors, seed)
    c, alpha, tally, f0 = df.encode_reflected(h, g, mu, mu, b, one_orbital=not whole)
    built = time.process_time() - t0
    target = sr.Integrals(h, g, traceless=True)
    shift = {"f": (f0, 0.0, 0.0), "electrons": n, "value": f0}
    r, sec = timed(sr.certify, c, target, alpha, None, measured=False, shift=shift)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    wrong, sec_wrong = timed(sr.certify, c, target, alpha * 1.01, None, measured=False, shift=shift)
    line = (f"random double factorization, {n} orbitals ({2 * n} system qubits), {factors} factors, seed {seed}, "
            f"{'whole basis' if whole else 'one orbital at a time'}, mu = {mu}, b = {b}: {c['n']} qubits, "
            f"{len(c['ops'])} gates, alpha {alpha:.3f}, T per use {per_use(tally)}, {r['labels']} block qubits of which "
            f"{r['label_bits'] - r['flags']} enumerated and {r['flags']} flags, {r['blocks']} rotation blocks; "
            f"bound {r['bound']:.3e} = {r['bound'] / alpha:.2e} alpha (operator {r['operator_error']:.3e}, pg "
            f"{r['pg_error']:.1e}, rounding {r['rounding']:.0e}), leakage {r['leakage']:.1e}; built in {built:.0f} s, "
            f"checked in {sec:.0f} s CPU, peak memory {peak:.0f} MB; with alpha 1% too large the bound is "
            f"{wrong['bound']:.3e} ({sec_wrong:.0f} s)")
    print(line, flush=True)
    return line


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("part", choices=("chains", "shift", "large"))
    ap.add_argument("--n", type=int, default=4, help="atoms of the chain, or orbitals for large")
    ap.add_argument("--mu", type=int, default=12)
    ap.add_argument("--b", type=int, default=14)
    ap.add_argument("--eps", type=float, default=1e-2)
    ap.add_argument("--factors", type=int, default=4)
    ap.add_argument("--seed", type=int, default=381)
    ap.add_argument("--whole", action="store_true", help="large: rotate the whole basis")
    a = ap.parse_args()
    if a.part == "chains":
        chains(a.n, a.mu, a.b, a.eps)
    elif a.part == "shift":
        shift(a.n, a.mu, a.b, a.eps)
    else:
        large(a.n, a.factors, a.mu, a.b, a.seed, a.whole)
