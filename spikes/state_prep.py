"""Prototype check for state preparation, for a possible v0.3 track. Not trusted code.

Contract: a circuit V on n system and a ancilla qubits passes when

    min_phi || V|0^(n+a)> - e^(i phi) |psi>|0^a> ||_2  +  margin  <=  epsilon,

so a wrong amplitude, a wrong relative phase and an ancilla left dirty all count as
error. Only one column is simulated, in one of two ways that must agree:

- `dense_column`: the pinned verifier's own simulator, with 2^(n+a) amplitudes;
- `sparse_column`: only the nonzero amplitudes, each with its basis label. An ancilla
  that holds a function of the system register then costs nothing, so circuits with
  many ancillas can be checked, up to 63 qubits in all.

Gates are pairs or triples of names and qubits, as in the board's circuits, plus the
measured uncomputation ("AND_UNC", a, b, t) of `extsim.py`. The big-endian qubit order of
the verifier is used, ancillas last.

A circuit with measurements ends in one state per record of outcomes. The check keeps one state y,
from which every amplitude with t != a AND b has been removed. Let x be the true state of one record,
scaled by 2^(m/2) after m measurements, and let tau be the norm of the part of y removed by the next one.

- Every record. If |x - y| <= B before a measurement, then |x' - y'| <= sqrt(2) B + tau after it: an outcome
  maps the parts with t = a AND b and t != a AND b each isometrically, up to a sign, but onto the same
  states, so the two halves of an old error can add up. An error can thus grow by sqrt(2) per
  measurement, in a record that is as much less likely.
- On average. The states of all records together, each with its outcomes written down, form one vector of norm 1.
  A measurement acts on it as an isometry, so its distance D to the ideal (the target in every record, all
  records equally likely) grows by at most tau. The error of the normalised output, averaged as a root mean
  square over the records, is then at most sqrt(2) D. A single record can be much worse.

`check` applies the first bound unless it is told `every_branch=False`.

Run the file to measure the cost per gate that the caps follow from.
"""

import argparse
import math
import pathlib
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "verify"), str(ROOT / "baselines"), str(pathlib.Path(__file__).resolve().parent)]
import extsim  # noqa: E402
import verify  # noqa: E402

# Smaller amplitudes are dropped, and their norm is added to the margin: later gates preserve it, so the
# bound is rigorous. Approximate rotations on ancillas leave many such amplitudes, which would multiply.
PRUNE = 1e-7
# A measured uncomputation whose target differs from a AND b by more amplitude than this is refused outright.
MAX_MISMATCH = 1e-3
MAX_QUBITS = 63
MARGIN_FLOOR, MARGIN_PER_GATE = 1e-9, 1e-15


class Refused(ValueError):
    """The circuit breaks a rule or a cap, whatever its error is."""


# --- targets ---

def _unit(v):
    return v / np.linalg.norm(v)


def gaussian(n, half_width=5.0):
    """exp(-x^2 / 2) at the midpoints of 2^n cells of [-half_width, half_width]."""
    x = ((np.arange(1 << n) + 0.5) / (1 << n) * 2 - 1) * half_width
    return _unit(np.exp(-x * x / 2))


def dicke(n, k):
    """The uniform superposition of the n-bit strings of weight k."""
    return _unit(np.array([float(j.bit_count() == k) for j in range(1 << n)]))


def lcu_weights(atoms):
    """Square roots of the Pauli weights of a hydrogen chain (STO-3G, 1 angstrom), strings in alphabetical order."""
    import double_factorization as df
    c = np.abs([c for _, c in df.pauli_strings(*df.hydrogen_chain(atoms))])
    v = np.zeros(1 << math.ceil(math.log2(len(c))))
    v[:len(c)] = np.sqrt(c)
    return _unit(v)


# --- simulation ---

def _schedule(n, ops):
    """Yield (gate, runs): each gate on two or more qubits, with the maximal 1-qubit runs that follow it.

    `runs` maps a qubit of the gate to the names of its 1-qubit gates up to its next
    larger gate. The first item has no gate and holds the runs from the start. So the
    result depends only on the order of gates that share a qubit, as in the board's files.
    """
    out = [(None, {})]
    latest = [out[0][1]] * n
    for op in ops:
        name, qs = op[0], op[1:]
        arity = 1 if name in verify.ALLOWED_1Q else 2 if name in verify.ALLOWED_2Q else 3 if name == "AND_UNC" else 0
        if not arity:
            raise Refused(f"gate {name!r} is not allowed")
        if len(qs) != arity or len(set(qs)) != arity or not all(0 <= q < n for q in qs):
            raise Refused(f"bad qubits in {op!r}")
        if arity == 1:
            latest[qs[0]].setdefault(qs[0], []).append(name)
        else:
            out.append((op, {}))
            for q in qs:
                latest[q] = out[-1][1]
    return out


BLOCH = {g: np.array([[np.trace(a @ U @ b @ U.conj().T).real / 2 for b in (verify.G1Q[p] for p in "XYZ")]
                      for a in (verify.G1Q[p] for p in "XYZ")]) for g, U in verify.G1Q.items()}


def _split(names, a0, a1):
    """How many gates of a run to apply at once, so that its qubit then waits as close to a basis state as it can.

    For each setting of the other qubits the qubit has a Bloch vector r of length w.
    The sum of r r^T / w gives the weight on the Z axis after any prefix of the run.
    """
    c = np.conj(a0) * a1
    w = np.abs(a0) ** 2 + np.abs(a1) ** 2
    r = np.array([2 * c.real, 2 * c.imag, np.abs(a0) ** 2 - np.abs(a1) ** 2])
    M, R = (r / np.maximum(w, 1e-300)) @ r.T, np.eye(3)
    best, cut = M[2, 2], 0
    for i, g in enumerate(names, 1):
        R = BLOCH[g] @ R
        if g == "H" and R[2] @ M @ R[2] > best + 1e-9:
            best, cut = R[2] @ M @ R[2], i
    return cut


def _matrix(names):
    U = np.eye(2, dtype=complex)
    for g in names:
        U = verify.G1Q[g] @ U
    return U


def dense_column(n, ops):
    """V|0^n> as a full vector, by the pinned verifier's simulator."""
    gates = [(op[0], tuple(op[1:])) for op in ops]
    if any(g not in verify.ALLOWED_GATES for g, _ in gates):
        raise Refused("the dense check takes unitary Clifford+T circuits only")
    return verify.simulate_isometry(n, 0, gates)[0][:, 0]


def sparse_column(n, ops, max_live=1 << 21, max_work=None, prune=PRUNE):
    """(labels, amplitudes, stats) of the nonzero part of V|0^n>.

    stats["work"] sums the live amplitudes over all fused gates, the figure a cap would be on.
    stats["dropped"] bounds the error from pruning and from measured uncomputations, on average over the
    outcomes, and stats["branch"] bounds it for every record of outcomes. Without measurements they agree.
    """
    if n > MAX_QUBITS:
        raise Refused(f"{n} qubits is over the {MAX_QUBITS}-qubit limit of the sparse check")
    lab, amp = np.zeros(1, dtype=np.int64), np.ones(1, dtype=complex)
    work = dense = 0
    dropped, peak = 0.0, 1
    branch, measured = 0.0, 0
    waiting = {}  # qubit -> the rest of its run, applied just before its next larger gate

    def bit(q):
        return (lab >> (n - 1 - q)) & 1

    def spend():
        nonlocal work
        work += len(lab)
        if max_work is not None and work > max_work:
            raise Refused(f"more than {max_work} units of work")

    def pairs(q):
        """The two amplitudes of qubit q for each setting of the others."""
        flag = 1 << (n - 1 - q)
        key, one = lab & ~flag, (lab & flag) != 0
        if one.all() or not one.any():
            return (key, 0 * amp, amp) if one.all() else (key, amp, 0 * amp)
        order = np.argsort(key, kind="stable")
        key, val, one = key[order], amp[order], one[order]
        first = np.r_[True, key[1:] != key[:-1]]
        group = np.cumsum(first) - 1
        a0, a1 = np.zeros((2, int(group[-1]) + 1), dtype=complex)
        a0[group[~one]], a1[group[one]] = val[~one], val[one]
        return key[first], a0, a1

    def run(q, names, split):
        nonlocal lab, amp, dense, dropped, branch, peak
        if "H" not in names:  # a phase per value, and perhaps a flip
            if names and not split:
                spend()
                U, one = _matrix(names), bit(q) == 1
                flip = abs(U[0, 0]) < 0.5
                amp = amp * np.where(one, U[0, 1] if flip else U[1, 1], U[1, 0] if flip else U[0, 0])
                if flip:
                    lab = lab ^ (1 << (n - 1 - q))
            return names if split else []
        spend()
        key, a0, a1 = pairs(q)
        cut = _split(names, a0, a1) if split else len(names)
        if cut:
            dense += 1
            U = _matrix(names[:cut])
            lab = np.concatenate([key, key | 1 << (n - 1 - q)])
            amp = np.concatenate([U[0, 0] * a0 + U[0, 1] * a1, U[1, 0] * a0 + U[1, 1] * a1])
            keep = np.abs(amp) > prune
            lost = float(np.linalg.norm(amp[~keep]))
            dropped, branch = dropped + lost, branch + lost
            lab, amp = lab[keep], amp[keep]
            peak = max(peak, len(lab))
            if peak > max_live:
                raise Refused(f"more than {max_live} live amplitudes")
        return names[cut:]

    for op, runs in _schedule(n, ops):
        if op is not None:
            name, qs = op[0], op[1:]
            for q in sorted(qs):
                run(q, waiting.pop(q, []), False)
            spend()
            if name == "CNOT":
                lab = lab ^ (bit(qs[0]) << (n - 1 - qs[1]))
            elif name == "CZ":
                amp = np.where(bit(qs[0]) & bit(qs[1]), -amp, amp)
            else:
                a, b, t = qs
                f = bit(a) & bit(b)
                keep = bit(t) == f
                bad = float(np.linalg.norm(amp[~keep]))
                if bad > MAX_MISMATCH:
                    raise Refused(f"amplitude {bad:.1e} where qubit {t} is not {a} AND {b}")
                dropped += bad
                # All rounding so far is charged again here, since it too can grow in one branch.
                branch = math.sqrt(2) * (branch + MARGIN_PER_GATE * len(ops)) + bad
                measured += 1
                lab, amp = (lab ^ (f << (n - 1 - t)))[keep], amp[keep]
        for q, names in sorted(runs.items()):
            waiting[q] = run(q, names, True)
    for q, names in sorted(waiting.items()):
        run(q, names, False)
    return lab, amp, {"work": work, "dense_ops": dense, "peak_live": peak, "dropped": dropped,
                      "branch": branch, "measurements": measured}


# --- the check ---

def check(n_sys, n_anc, ops, psi, eps=1e-3, *, max_gates=None, method="sparse", every_branch=True, **caps):
    """Judge a circuit. Returns a receipt; a circuit that breaks a rule gets "passed": False and a reason.

    With measurements, the bound holds for every record of outcomes, or only on average with `every_branch=False`.
    """
    n, ops = n_sys + n_anc, list(ops)
    psi = np.asarray(psi)
    if len(psi) != 1 << n_sys or abs(np.linalg.norm(psi) - 1) > 1e-12:
        raise RuntimeError("the target is not a unit vector on the system register")
    try:
        if max_gates is not None and len(ops) > max_gates:
            raise Refused(f"{len(ops)} gates is over the cap of {max_gates}")
        stats = {"dropped": 0.0, "branch": 0.0}
        if method == "dense":
            amp = dense_column(n, ops)
            lab = np.arange(1 << n)
        else:
            lab, amp, stats = sparse_column(n, ops, **caps)
    except Refused as e:
        return {"passed": False, "reason": str(e)}
    clean = lab & ((1 << n_anc) - 1) == 0
    v = np.zeros(1 << n_sys, dtype=complex)
    v[lab[clean] >> n_anc] = amp[clean]
    leak = float(np.linalg.norm(amp[~clean]))
    overlap = np.vdot(psi, v)
    phase = overlap / abs(overlap) if abs(overlap) > 0 else 1.0
    # The distance itself, not sqrt(2 - 2|overlap|), which loses everything below 1e-8.
    err = math.hypot(float(np.linalg.norm(v - phase * psi)), leak)
    drift = abs(float(np.linalg.norm(amp)) - 1)
    margin = max(MARGIN_FLOOR, 10 * drift + MARGIN_PER_GATE * len(ops)) + stats["branch" if every_branch else "dropped"]
    if stats.get("measurements") and every_branch:  # from the scaled state of a record to the normalised one
        margin = 2 * math.sin(math.asin(min(1.0, err + margin)) / 2) - err if err + margin < 1 else 2.0
    return {"passed": err + margin <= eps, "error": err, "leakage": leak, "margin": margin, **stats}


def flatten(ops, measured=False):
    """Write each AND as its 4-T circuit, and each AND_UNC as the inverse of it unless `measured`."""
    import oracles
    out = []
    for op in ops:
        if op[0] == "AND":
            out += extsim.and_gates(*op[1:])
        elif op[0] == "AND_UNC" and not measured:
            out += oracles.inverse(extsim.and_gates(*op[1:]))
        else:
            out.append(op)
    return out


def figures(n, n_sys, ops):
    """T-count, T-depth by the board's counter rule, ancillas and gates of a flat circuit."""
    r = extsim.resources(n, ops)
    return {"t_count": r["t_count"], "t_depth": r["t_depth"], "ancillas": n - n_sys, "gates": len(ops)}


# --- caps ---

def cost(n, seconds=1.0):
    """Milliseconds per monomial gate and per dense op of the pinned simulator, for one column of n qubits.

    Each stream leaves a permutation and phases pending before every H, the worst case.
    The best of three timings, since other programs share the machine.
    """
    def stream(dense, m):
        return [g for k in range(m) for a, b in [(k % n, (k + 1) % n)] for g in
                ([("H", a), ("CNOT", a, b), ("T", b)] if dense else [("CNOT", a, b), ("T", b), ("CZ", a, b)])]

    def timed(ops):
        t = time.perf_counter()
        dense_column(n, ops)
        return time.perf_counter() - t
    out = []
    for dense in (False, True):
        m = 8
        while timed(stream(dense, m)) < seconds / 4 and m < 1 << 14:
            m *= 2
        out.append(1e3 * min(timed(stream(dense, m)) for _ in range(3)) / m)
    mono = out[0] / 3
    return mono, out[1] - 2 * mono


def sparse_cost(n, ops=24):
    """Nanoseconds per unit of work of the sparse check at its worst: every live gate a dense op on a full state."""
    layer = [g for q in range(n) for g in (("H", q), ("T", q), ("H", q))]
    mix = [("CNOT", q, q + 1) for q in range(0, n - 1, 2)]  # keeps the labels out of order
    stream = layer + mix + [g for k in range(ops) for q in [k % n] for g in (("H", q), ("T", q), ("H", q))]
    best = math.inf
    for _ in range(3):
        t = time.perf_counter()
        work = sparse_column(n, stream)[2]["work"]
        best = min(best, (time.perf_counter() - t) / work)
    return 1e9 * best


def main():
    ap = argparse.ArgumentParser(description="measure the cost per gate and what fits a time budget")
    ap.add_argument("--budget", type=float, default=40.0, help="seconds")
    a = ap.parse_args()
    for n in (12, 14, 16, 18, 20):
        mono, dense = cost(n)
        # Three quarters of the budget to monomial gates, a quarter to dense ops.
        print(f"{n} qubits: {mono:.3f} ms per monomial gate, {dense:.3f} ms more per dense op; "
              f"400,000 gates with 20,000 dense ops: {(4e5 * mono + 2e4 * dense) / 1e3:.0f} s; "
              f"{a.budget:g} s buys {750 * a.budget / mono:,.0f} gates with {250 * a.budget / dense:,.0f} dense ops",
              flush=True)
    for n in (12, 16, 18, 20):
        ns = sparse_cost(n)
        print(f"sparse check, {n} live qubits: {ns:.0f} ns per unit of work; {a.budget:g} s buys "
              f"{a.budget / ns * 1e9:.1e} units", flush=True)


if __name__ == "__main__":
    main()
