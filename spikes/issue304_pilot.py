"""Issue #304: (a) the molecular entries re-read as Clifford+Rz circuits, (b) a channel check for partially randomized
formulas, prototyped on H4.

    OMP_NUM_THREADS=1 uv run --frozen python spikes/issue304_pilot.py reread [--task ID] [--out rows.json]
    OMP_NUM_THREADS=1 uv run --frozen python spikes/issue304_pilot.py rank rows.json
    OMP_NUM_THREADS=1 uv run --frozen python spikes/issue304_pilot.py soundness [--instances 60]
    OMP_NUM_THREADS=1 uv run --frozen python spikes/issue304_pilot.py scan [--out scan.json]
    OMP_NUM_THREADS=1 uv run --frozen python spikes/issue304_pilot.py tune --theta F --formula S2 --steps R \
        [--tau-max X] [--sample-factor K]
    OMP_NUM_THREADS=1 uv run --frozen python spikes/issue304_pilot.py build --theta F --formula S2 --steps R \
        --tau-max X --precision P [--sample-precision Q] [--seed S --out gates.json]
    OMP_NUM_THREADS=1 uv run --frozen python spikes/issue304_pilot.py deterministic --formula S2 --steps R --precision P \
        [--out gates.json]

For fieldnotes/2026-12-25-rotation-count-and-randomized-formulas-pilot.md. Not trusted code: nothing in verify/ imports
it. The criteria of that note fix what each command measures.

(a) `reread` writes every maximal single-qubit run of an entry as C Rz(a) Rx(b) Rz(c), with C the single-qubit Clifford
that needs the fewest non-Clifford angles, snaps angles within tau of a multiple of pi/2, and hands the result to
cli/check_rz.py (the trusted verifier with the gate set changed). tau is the first of TAUS that passes.

(b) A mixture factor is a list of circuits U_j with probabilities p_j, one drawn afresh each time the block runs. The
certificate of a circuit D_M Phi_M ... Phi_1 D_0 is

    B = min_phi || W_hat - e^{i phi} V || + sum_m (b_m + a_m^2 / 2),

with W_m the polar factor of the mean of mixture m, b_m = || mean - W_m ||, a_m = max_j || U_j - W_m || and
W_hat = D_M W_M ... W_1 D_0. It bounds half the diamond distance of the averaged channel to the target (the note gives
the proof). `soundness` compares it with the exact superoperator on small random instances, `scan` picks the parameters
of the H4 construction with exact rotations, `build` synthesizes and certifies one, and writes one seeded sample as a
plain Clifford+T gate list for `cli/synth.py new --dry-run`; `deterministic` is the same construction with every term
deterministic.
"""

import argparse
import bisect
import itertools
import json
import math
import pathlib
import random
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "research"), str(ROOT / "cli")]
from kit import errors, formulas, rotations  # noqa: E402
from kit import groups as grouping  # noqa: E402

import check_rz  # noqa: E402
import verify  # noqa: E402
from hamiltonian import pauli_matrix  # noqa: E402

H4 = "molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3"
LIH = "molecular-evolution.lih-8q-controlled-t0.63-eps1e-3"
N2 = "molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3"
TASKS = (H4, LIH, N2)
TAUS = (1e-3, 1e-4, 1e-5, 0.0)
FIXED_RULE = 54  # T gates per arbitrary rotation: 3 log2(1e5) + 4, a gridsynth word at 1e-5, rounded
T_TOL = 1e-9  # an angle this close to an odd multiple of pi/4 is a T
LIMIT = 0.98  # of epsilon, as the baselines leave
GRIDSYNTH = rotations.GridSynth()

R2 = 1 / math.sqrt(2)
M1 = {"H": np.array([[R2, R2], [R2, -R2]], dtype=complex), "S": np.diag([1, 1j]), "Sdg": np.diag([1, -1j]),
      "X": np.array([[0, 1], [1, 0]], dtype=complex), "Y": np.array([[0, -1j], [1j, 0]]),
      "Z": np.diag([1.0 + 0j, -1]), "T": np.diag([1, np.exp(0.25j * math.pi)]),
      "Tdg": np.diag([1, np.exp(-0.25j * math.pi)])}
INVERSE = {"S": "Sdg", "Sdg": "S", "T": "Tdg", "Tdg": "T"}


def rz(theta):
    return np.diag([np.exp(-0.5j * theta), np.exp(0.5j * theta)])


def rx(theta):
    c, s = math.cos(theta / 2), math.sin(theta / 2)
    return np.array([[c, -1j * s], [-1j * s, c]])


def word_matrix(names):
    """The 2x2 unitary of single-qubit gates in time order."""
    U = np.eye(2, dtype=complex)
    for g in names:
        U = M1[g] @ U
    return U


def _cliffords():
    """The 24 single-qubit Cliffords up to phase: (matrix, gates in time order), from words in H and S."""
    found, frontier = [], [()]
    seen = []

    def key(U):
        k = np.flatnonzero(np.abs(U.ravel()) > 1e-9)[0]
        V = U * (abs(U.ravel()[k]) / U.ravel()[k])
        return (np.round(V, 9) + 0.0).tobytes()  # + 0.0 turns -0.0 into 0.0

    while frontier:
        nxt = []
        for w in frontier:
            U = word_matrix(w)
            k = key(U)
            if k in seen:
                continue
            seen.append(k)
            found.append((U, list(w)))
            nxt += [w + ("H",), w + ("S",)]
        frontier = nxt
    assert len(found) == 24
    return found


CLIFFORDS = _cliffords()
C_DAG = np.stack([U.conj().T for U, _ in CLIFFORDS])


def euler_zxz(M):
    """(a, b, c) with M = Rz(a) Rx(b) Rz(c) up to a global phase, for a stack of 2x2 unitaries."""
    det = M[..., 0, 0] * M[..., 1, 1] - M[..., 0, 1] * M[..., 1, 0]
    M = M / np.sqrt(det)[..., None, None]
    b = 2 * np.arctan2(np.abs(M[..., 0, 1]), np.abs(M[..., 0, 0]))
    plus = -2 * np.angle(M[..., 0, 0])  # a + c
    minus = -2 * (np.angle(M[..., 0, 1]) + math.pi / 2)  # a - c
    return (plus + minus) / 2, b, (plus - minus) / 2


def _snap(theta, tau):
    """(kept angle or None, k for the Clifford Rz(k pi/2), displacement)."""
    k = round(theta / (math.pi / 2))
    off = theta - k * math.pi / 2
    if abs(off) <= max(tau, verify.CLIFFORD_ANGLE_TOL):
        return None, k % 4, abs(off)
    return math.remainder(theta, 2 * math.pi), None, 0.0


def _rz_gates(theta, q):
    """Rz(theta) as the verifier's Clifford+Rz gates: a Clifford when theta is k pi/2, RZ(k pi/4) exactly for a T."""
    kept, k, _ = _snap(theta, 0.0)
    if kept is None:
        return [[g, q] for g in check_rz.CLIFFORD[k]]
    j = round(kept / (math.pi / 4))
    if j % 2 and abs(kept - j * math.pi / 4) <= T_TOL:
        kept = math.remainder(j * math.pi / 4, 2 * math.pi)
    return [["RZ", q, kept]]


def _is_t(theta):
    j = round(theta / (math.pi / 4))
    return bool(j % 2) and abs(theta - j * math.pi / 4) <= T_TOL


def rewrite_run(U, q, tau):
    """(gates, n_arbitrary, n_t, displacement): the run U as C Rz(a) Rx(b) Rz(c) with the fewest non-Clifford angles."""
    a, b, c = euler_zxz(C_DAG @ U)
    best = None
    for i in range(24):
        kb, kkb, db = _snap(float(b[i]), tau)
        if kb is None and kkb % 2 == 0:  # Rx(0) or Rx(pi) = -iX: the two Z angles merge
            flip = kkb == 2
            merged = float(c[i] - a[i]) if flip else float(a[i] + c[i])
            km, kkm, dm = _snap(merged, tau)
            angles = [merged] if km is not None else []
            kept = [km] if km is not None else []
            plan = ("merged", flip, km if km is not None else kkm * math.pi / 2)
            disp = db + dm
        else:
            parts = [_snap(float(x), tau) for x in (a[i], b[i], c[i])]
            kept = [p[0] for p in parts if p[0] is not None]
            angles = kept
            plan = ("euler", [p[0] if p[0] is not None else p[1] * math.pi / 2 for p in parts])
            disp = sum(p[2] for p in parts)
        n_t = sum(_is_t(x) for x in angles)
        score = (len(kept), disp)
        if best is None or score < best[0]:
            best = (score, i, plan, len(kept) - n_t, n_t)
    (_, disp), i, plan, n_arb, n_t = best
    if plan[0] == "merged":
        _, flip, angle = plan
        gates = _rz_gates(angle, q) + ([["X", q]] if flip else [])
    else:
        ea, eb, ec = plan[1]
        gates = _rz_gates(ec, q) + [["H", q]] + _rz_gates(eb, q) + [["H", q]] + _rz_gates(ea, q)
    gates += [[g, q] for g in CLIFFORDS[i][1]]
    return gates, n_arb, n_t, disp


def reread(sub_dir, tau):
    """The entry's circuit as Clifford+Rz with snapping tolerance tau, and its counts."""
    raw = (sub_dir / "circuit.txt").read_bytes()
    circuit = verify.parse_circuit_text(raw)
    n = circuit["n_qubits"]
    ops = verify.fuse_1q_runs(n, [(g[0], tuple(g[1:])) for g in circuit["gates"]])
    gates, counts, cache = [], {"r_up": 0, "r_low": 0, "f_up": 0, "f_low": 0, "arbitrary": 0, "t": 0, "runs": 0,
                                "displacement": 0.0}, {}
    for op in ops:
        if op[0] != "RUN":
            gates.append([op[0], op[1], op[2]])
            continue
        _, q, names = op
        key = tuple(names)
        if key not in cache:
            cache[key] = rewrite_run(word_matrix(names), 0, tau)
        run, n_arb, n_t, disp = cache[key]
        gates += [[g[0], q, *g[2:]] if len(g) == 3 else [g[0], q] for g in run]
        counts["runs"] += 1
        counts["arbitrary"] += n_arb
        counts["t"] += n_t
        counts["displacement"] += disp
        counts["r_up"] += n_arb + n_t
        counts["r_low"] += 1 if n_arb + n_t else 0
        counts["f_up"] += FIXED_RULE * n_arb + n_t
        counts["f_low"] += FIXED_RULE if n_arb else n_t
    return circuit, gates, counts


def cmd_reread(args):
    rows = []
    tasks = [args.task] if args.task else TASKS
    for tid in tasks:
        task, _ = verify.load_task(tid)
        for sub in sorted((ROOT / "submissions").iterdir()):
            env = json.loads((sub / "submission.json").read_text())
            if [x.split("@")[0] for x in env.get("task_ids", [])] != [tid]:
                continue
            circuit = verify.parse_circuit_text((sub / "circuit.txt").read_bytes())
            n = circuit["n_qubits"]
            res = verify.count_resources(n, n - task["target_qubits"],
                                         [(g[0], tuple(g[1:])) for g in circuit["gates"]])
            row = {"task": tid, "id": sub.name, "regime": env.get("training_regime"), "tags": env["method"]["tags"],
                   "t_count": res["t_count"], "t_depth": res["t_depth"], "ancillas": n - task["target_qubits"]}
            for tau in TAUS:
                t0 = time.perf_counter()
                _, gates, counts = reread(sub, tau)
                c = check_rz.check(task, gates, declared_qubits=n)
                row.update(tau=tau, error=c["error"], passed=c["within_epsilon"], **counts,
                           seconds=round(time.perf_counter() - t0, 1))
                if c["within_epsilon"]:
                    break
            rows.append(row)
            print(json.dumps(row), flush=True)
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps(rows, indent=1) + "\n")
    if not args.task:
        print(json.dumps(rankings(rows), indent=1))


def cmd_rank(args):
    """The rankings of the criteria, from the rows `reread --out` wrote."""
    print(json.dumps(rankings(json.loads(pathlib.Path(args.rows).read_text())), indent=1))


def rankings(rows):
    """For each task: the leaders under T, R and F, and the significant and robustly reversed pairs."""
    out = {}
    for tid in TASKS:
        es = [r for r in rows if r["task"] == tid]
        leader = min(es, key=lambda r: r["t_count"])
        res = {"leader_t": leader["id"], "leader_r_up": min(es, key=lambda r: r["r_up"])["id"],
               "leader_f_up": min(es, key=lambda r: r["f_up"])["id"]}
        for up, low in (("r_up", "r_low"), ("f_up", "f_low")):
            pairs = [(a, b) for a in es for b in es if a["t_count"] <= 0.95 * b["t_count"]]
            rev = [(a["id"], b["id"]) for a, b in pairs if b[up] <= 0.95 * a[low]]
            res[up[0]] = {"significant": len(pairs), "reversed": rev,
                          "a1": [b["id"] for b in es if b[up] <= 0.95 * leader[low]]}
        out[tid] = res
    return out


# --- (b) mixture factors and their certificate ---

def unitary(n, gates):
    """The 2^n unitary of a gate list with RZ gates, qubit 0 the most significant; single-qubit runs fused."""
    U = np.eye(2 ** n, dtype=complex).reshape([2] * n + [2 ** n])
    pending = {}

    def flush(q):
        M = pending.pop(q, None)
        if M is not None:
            nonlocal U
            U = np.moveaxis(np.tensordot(M, U, axes=([1], [q])), 0, q)

    for g in gates:
        if g[0] in ("CNOT", "CZ"):
            c, t = g[1], g[2]
            flush(c)
            flush(t)
            U = np.moveaxis(U, (c, t), (0, 1)).copy()
            if g[0] == "CNOT":
                U[1] = U[1][::-1].copy()
            else:
                U[1, 1] *= -1
            U = np.moveaxis(U, (0, 1), (c, t))
        else:
            q = g[1]
            M = rz(g[2]) if g[0] == "RZ" else M1[g[0]]
            pending[q] = M @ pending.get(q, np.eye(2))
    for q in list(pending):
        flush(q)
    return U.reshape(2 ** n, 2 ** n)


def phase_distance(U, V):
    """min over phi of ||U - e^{i phi} V||, the board's metric, from the eigenphases of V^dag U."""
    ph = np.sort(np.angle(np.linalg.eigvals(V.conj().T @ U)))
    w = 2.0 * math.pi - float(np.max(np.diff(np.concatenate([ph, [ph[0] + 2.0 * math.pi]]))))
    return 2.0 * math.sin(w / 4.0)


def align(U, ideal):
    """U times the global phase that brings it closest to `ideal` in the spectral norm (to first order)."""
    z = np.trace(ideal.conj().T @ U)
    return U * (abs(z) / z) if abs(z) > 1e-12 else U


def mixture_certificate(elements, probs):
    """(W, b, a) of one mixture factor: W the polar factor of the mean, b = ||mean - W||, a = max_j ||U_j - W||."""
    mean = sum(p * U for p, U in zip(probs, elements))
    X, s, Yh = np.linalg.svd(mean)
    W = X @ Yh
    b = float(np.max(np.abs(1 - s)))
    a = max(float(np.linalg.norm(U - W, 2)) for U in elements)
    return W, b, a


def certify(n, pieces, V):
    """B for pieces in time order: ("gates", list) or ("mix", key) with key into a dict of (W, b, a) given as
    pieces[-1] when it is a dict. Returns (B, d, sum of b + a^2/2, number of mixture slots)."""
    mixtures = pieces[-1]
    M = np.eye(2 ** n, dtype=complex)
    noise, slots = 0.0, 0
    for kind, x in pieces[:-1]:
        if kind == "gates":
            M = unitary(n, x) @ M
        else:
            W, b, a = mixtures[x]
            M = W @ M
            noise += b + a * a / 2
            slots += 1
    d = phase_distance(M, V)
    return d + noise, d, noise, slots


# --- (b) exact superoperators, for the soundness check on small systems ---

def superop(U):
    """The superoperator of rho -> U rho U^dag on row-major vec(rho): U (x) conj(U)."""
    return np.kron(U, U.conj())


def choi_distance(S1, S2, d):
    """Half the trace distance of the normalised Choi states of two superoperators: a lower bound on half their
    diamond distance."""
    def choi(S):
        # S[(i,j),(k,l)] = <i|Phi(|k><l|)|j>; Choi J[(i,k),(j,l)] = S[(i,j),(k,l)] / d
        return S.reshape(d, d, d, d).transpose(0, 2, 1, 3).reshape(d * d, d * d) / d
    J = choi(S1) - choi(S2)
    return 0.5 * float(np.sum(np.abs(np.linalg.eigvalsh((J + J.conj().T) / 2))))


def pauli_rotation_gates(p, angle, word):
    """exp(-i angle/2 P) with the given Rz word (names in time order, or ("RZ", x)) on the string's pivot qubit.

    `angle` fixes only the sign: a positive one uses the word, a negative one its inverse.
    """
    frame, images = grouping.diagonalise([p])
    sign, zs = images[0]
    qs = [q for q, ch in enumerate(zs) if ch == "Z"]
    *others, last = qs
    parity = [["CNOT", q, last] for q in others]
    forward = (angle * sign) > 0
    if isinstance(word, tuple) and word and word[0] == "RZ":
        core = [["RZ", last, word[1] if forward else -word[1]]]
    else:
        names = list(word) if forward else [INVERSE.get(g, g) for g in reversed(word)]
        core = [[g, last] for g in names]
    return frame + parity + core + parity[::-1] + grouping.inverse(frame)


def sampled_word(tau, precision):
    """The word for Rz(2 |tau|), or the exact rotation when precision is None."""
    if precision is None:
        return ("RZ", 2 * abs(tau))
    return tuple(GRIDSYNTH.synthesize_rz(2 * abs(tau), precision))


def plain(gates):
    """The kit's gates with its exact rotations, [("RZ", x), q], written as ["RZ", q, x]."""
    return [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]


def element_gates(p, sgn, tau, word):
    return pauli_rotation_gates(p, sgn * tau, word)


# --- (b) the partially randomized construction on a task ---

def split(task, theta):
    """(deterministic groups, random terms, lambda_R) with terms under theta * max |c| random."""
    once, _ = grouping.partition(task)
    done = {p for p, _ in once}
    terms = [(p, float(c)) for p, c in task["terms"] if set(p) != {"I"} and p not in done]
    cmax = max(abs(c) for _, c in terms)
    det = [(p, c) for p, c in terms if abs(c) >= theta * cmax]
    ran = [(p, c) for p, c in terms if abs(c) < theta * cmax]
    groups = grouping.commuting_groups(det)
    if len(groups) == 3 and not ran:  # the kit's rule (groups.partition), so that theta = 0 is formulas.circuit
        groups.insert(1, groups.pop(min(range(3), key=lambda k: len(groups[k]))))
    return groups, ran, math.fsum(abs(c) for _, c in ran)


def plan(task, theta, formula, steps, tau_max):
    """The factors in time order: ("det", group, dt) and ("mix", tau) per sample, with the random terms."""
    groups, ran, lam = split(task, theta)
    n_groups = len(groups) + (1 if ran else 0)
    out = []
    for k, dt in formulas.schedule(n_groups, float(task["t"]), steps, formula):
        if k < len(groups):
            out.append(("det", groups[k], dt))
        else:
            n = max(1, math.ceil(lam * abs(dt) / tau_max - 1e-12))
            out += [("mix", math.copysign(lam * abs(dt) / n, dt))] * n
    return out, ran, lam


def build(task, theta, formula, steps, tau_max, precision, sample_precision=None, *, seed=None):
    """The certificate and figures of one construction; with a seed, also one drawn sample as Clifford+T gates.

    precision None means exact rotations throughout.
    """
    n = task["target_qubits"]
    synth = rotations.ExactRz() if precision is None else GRIDSYNTH
    sp = precision if sample_precision is None else sample_precision
    factors, ran, lam = plan(task, theta, formula, steps, tau_max)
    kw = formulas.options(task)
    probs = [abs(c) / lam for _, c in ran] if ran else []
    pieces, cur = [], plain(formulas.opening(task, synth, precision, **kw))
    mixtures, words = {}, {}
    rng = random.Random(seed) if seed is not None else None
    edges = list(itertools.accumulate(probs))
    sample_gates = list(cur)
    t_fixed, t_samples, slot_t, check_seconds = 0, 0, [], 0.0
    for f in factors:
        if f[0] == "det":
            g = plain(formulas.exponential(f[1], f[2], synth, precision, **kw))
            cur += g
            sample_gates += g
            continue
        tau = f[1]
        key = round(tau, 15)
        if key not in mixtures:
            word = sampled_word(tau, None if precision is None else sp)
            t_mix = time.perf_counter()  # the check's share: simulating each element and the certificate
            words[key] = word
            els, gl = [], []
            for p, c in ran:
                gates = element_gates(p, math.copysign(1.0, c), tau, word)
                ideal = math.cos(tau) * np.eye(2 ** n) - 1j * math.sin(tau) * math.copysign(1.0, c) * pauli_matrix(n, p)
                els.append(align(unitary(n, gates), ideal))
                gl.append(gates)
            mixtures[key] = (*mixture_certificate(els, probs), gl)
            check_seconds += time.perf_counter() - t_mix
        pieces.append(("gates", cur))
        cur = []
        pieces.append(("mix", key))
        wt = 0 if precision is None else rotations.t_count([[g, 0] for g in words[key]])
        slot_t.append(wt)
        if rng is not None:
            u = rng.random() * edges[-1]  # one call of random() per draw, as research/kit/randomised.py does
            j = min(len(edges) - 1, bisect.bisect_right(edges, u))
            sample_gates += mixtures[key][3][j]
    pieces.append(("gates", cur))
    t_fixed = sum(rotations.t_count(x) for kind, x in pieces if kind == "gates")
    t_samples = sum(slot_t)
    V = verify.target_unitary(task)
    t0 = time.perf_counter()
    B, d, noise, slots = certify(n, pieces + [{k: v[:3] for k, v in mixtures.items()}], V)
    seconds = time.perf_counter() - t0
    fixed_only = [g for kind, x in pieces if kind == "gates" for g in x]
    fixed_depth = verify.count_resources(n, 0, errors._tuples(fixed_only))["t_depth"]
    out = {"theta": theta, "formula": formula, "steps": steps, "tau_max": tau_max, "precision": precision,
           "sample_precision": sp, "random_terms": len(ran), "lambda_R_t": lam * float(task["t"]),
           "samples": slots, "B": B, "d": d, "noise": noise, "passes": B <= LIMIT * task["epsilon"],
           "t_count": t_fixed + t_samples, "t_depth_bound": fixed_depth + t_samples,
           "certificate_seconds": round(seconds + check_seconds, 2)}
    if rng is not None:
        out["sample"] = formulas.finish(task, sample_gates)
    return out


def build_exact(task, theta, formula, steps, tau_max):
    """B of the construction with exact rotations, from matrix exponentials instead of gates: the same value as
    build(..., precision=None), much faster. Also the number of deterministic rotations and of samples."""
    n = task["target_qubits"]
    if task["controlled"]:
        raise ValueError("build_exact takes an uncontrolled task")
    factors, ran, lam = plan(task, theta, formula, steps, tau_max)
    once, _ = grouping.partition(task)
    P = {}

    def pm(p):
        if p not in P:
            P[p] = pauli_matrix(n, p)
        return P[p]

    eig = {}

    def expo(group, dt):
        key = tuple(group)
        if key not in eig:
            eig[key] = np.linalg.eigh(sum(c * pm(p) for p, c in group))
        w, Q = eig[key]
        return (Q * np.exp(-1j * dt * w)) @ Q.conj().T

    M = expo(once, float(task["t"])) if once else np.eye(2 ** n, dtype=complex)
    mixtures, noise, slots, det_rotations = {}, 0.0, 0, len(once)
    probs = [abs(c) / lam for _, c in ran] if ran else []
    for f in factors:
        if f[0] == "det":
            M = expo(f[1], f[2]) @ M
            det_rotations += len(f[1])
            continue
        key = round(f[1], 15)
        if key not in mixtures:
            tau = f[1]
            els = [math.cos(tau) * np.eye(2 ** n) - 1j * math.sin(tau) * math.copysign(1.0, c) * pm(p) for p, c in ran]
            mixtures[key] = mixture_certificate(els, probs)
        W, b, a = mixtures[key]
        M = W @ M
        noise += b + a * a / 2
        slots += 1
    d = phase_distance(M, verify.target_unitary(task))
    return {"theta": theta, "formula": formula, "steps": steps, "tau_max": tau_max, "random_terms": len(ran),
            "lambda_R_t": lam * float(task["t"]), "samples": slots, "det_rotations": det_rotations,
            "B": d + noise, "d": d, "noise": noise}


def cmd_build(args):
    task, _ = verify.load_task(args.task)
    r = build(task, args.theta, args.formula, args.steps, args.tau_max, args.precision, args.sample_precision,
              seed=args.seed)
    sample = r.pop("sample", None)
    print(json.dumps(r))
    if sample is not None and args.out:
        pathlib.Path(args.out).write_text(json.dumps(sample["gates"]) + "\n")
        c = errors.check(task, sample)
        print(json.dumps({"seeded_sample": args.seed, **c}))


PRECISIONS = (3e-5, 2e-5, 1.5e-5, 1e-5, 7e-6, 5e-6, 3e-6, 2e-6)


def cmd_tune(args):
    """The loosest of PRECISIONS (one for every word, or the sampled word ten times tighter) whose B passes."""
    task, _ = verify.load_task(args.task)
    for precision in PRECISIONS:
        r = build(task, args.theta, args.formula, args.steps, args.tau_max, precision,
                  precision / args.sample_factor)
        print(json.dumps(r), flush=True)
        if r["passes"]:
            break


def cmd_deterministic(args):
    """The same construction with every term deterministic (theta = 0): the kit's greedy groups, tuned like B."""
    task, _ = verify.load_task(args.task)
    r = build(task, 0.0, args.formula, args.steps, 1.0, args.precision)
    print(json.dumps(r))
    if args.out:
        c = formulas.circuit(task, GRIDSYNTH, formula=args.formula, steps=args.steps, precision=args.precision)
        pathlib.Path(args.out).write_text(json.dumps(c["gates"]) + "\n")
        print(json.dumps(errors.check(task, c)))


def cmd_scan(args):
    """Exact rotations: B for each theta, formula, steps and tau_max, with the rotation and sample counts."""
    task, _ = verify.load_task(args.task)
    rows = []
    for theta in args.thetas:
        for formula in args.formulas:
            for steps in range(1, args.max_steps + 1):
                for tau_max in (args.taus if theta else [1.0]):
                    r = build_exact(task, theta, formula, steps, tau_max)
                    rows.append(r)
                    print(json.dumps(r), flush=True)
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps(rows, indent=1) + "\n")


def random_instance(rng, n, n_terms):
    letters = "IXYZ"
    terms = {}
    while len(terms) < n_terms:
        p = "".join(rng.choice(letters) for _ in range(n))
        if set(p) != {"I"}:
            terms[p] = rng.choice([-1, 1]) * 10 ** rng.uniform(-2, 0)
    return list(terms.items())


def cmd_soundness(args):
    """B against the Choi lower bound of the exact averaged channel, on small random partially randomized formulas."""
    rng = random.Random(args.seed)
    worst = None
    for i in range(args.instances):
        n = 3 if i % 2 == 0 else 4
        terms = random_instance(rng, n, rng.randint(5, 9))
        cmax = max(abs(c) for _, c in terms)
        task = {"id": "toy", "controlled": False, "system_qubits": n, "target_qubits": n, "t": rng.uniform(0.3, 1.0),
                "epsilon": 1.0, "terms": [[p, c] for p, c in terms]}
        theta = rng.choice([0.2, 0.4, 0.7])
        theta = max(theta, sorted(abs(c) for _, c in terms)[1] / cmax + 1e-9)  # at least two random terms
        formula = rng.choice(["S2", "S4"])
        steps = rng.randint(1, 2)
        tau_max = rng.choice([0.05, 0.1, 0.2])
        precision = rng.choice([None, 3e-2, 1e-2, 3e-3])
        sp = None if precision is None else rng.choice([precision, 3 * precision])
        r = build(task, theta, formula, steps, tau_max, precision, sp)
        # the exact averaged channel, from the same pieces
        factors, ran, lam = plan(task, theta, formula, steps, tau_max)
        synth = rotations.ExactRz() if precision is None else GRIDSYNTH
        kw = formulas.options(task)
        S = superop(unitary(n, plain(formulas.opening(task, synth, precision, **kw))))
        probs = [abs(c) / lam for _, c in ran]
        for f in factors:
            if f[0] == "det":
                S = superop(unitary(n, plain(formulas.exponential(f[1], f[2], synth, precision, **kw)))) @ S
            else:
                word = sampled_word(f[1], None if precision is None else sp)
                mix = sum(p * superop(unitary(n, element_gates(q, math.copysign(1.0, c), f[1], word)))
                          for p, (q, c) in zip(probs, ran))
                S = mix @ S
        V = verify.target_unitary(task)
        lower = choi_distance(S, superop(V), 2 ** n)
        row = {"n": n, "terms": len(terms), "random": len(ran), "formula": formula, "steps": steps,
               "precision": precision, "samples": r["samples"], "B": r["B"], "lower": lower,
               "ratio": r["B"] / lower if lower else None, "sound": r["B"] >= lower * (1 - 1e-9)}
        print(json.dumps(row), flush=True)
        if worst is None or (row["ratio"] or 1e9) < (worst["ratio"] or 1e9):
            worst = row
    print(json.dumps({"tightest": worst}))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("reread")
    p.add_argument("--task")
    p.add_argument("--out")
    p = sub.add_parser("rank")
    p.add_argument("rows")
    p = sub.add_parser("soundness")
    p.add_argument("--instances", type=int, default=60)
    p.add_argument("--seed", type=int, default=304)
    p = sub.add_parser("scan")
    p.add_argument("--task", default=H4)
    p.add_argument("--thetas", type=float, nargs="+", default=[0.0, 0.01, 0.03, 0.05, 0.1])
    p.add_argument("--formulas", nargs="+", default=["S2", "S4"])
    p.add_argument("--max-steps", type=int, default=6)
    p.add_argument("--taus", type=float, nargs="+", default=[3e-3, 1e-2, 3e-2])
    p.add_argument("--out")
    p = sub.add_parser("tune")
    p.add_argument("--task", default=H4)
    p.add_argument("--theta", type=float, required=True)
    p.add_argument("--formula", default="S2")
    p.add_argument("--steps", type=int, required=True)
    p.add_argument("--tau-max", type=float, default=1.0)
    p.add_argument("--sample-factor", type=float, default=1.0)
    for name in ("build", "deterministic"):
        p = sub.add_parser(name)
        p.add_argument("--task", default=H4)
        p.add_argument("--formula", default="S2")
        p.add_argument("--steps", type=int, required=True)
        p.add_argument("--precision", type=float, required=True)
        p.add_argument("--out")
        if name == "build":
            p.add_argument("--theta", type=float, required=True)
            p.add_argument("--tau-max", type=float, required=True)
            p.add_argument("--sample-precision", type=float)
            p.add_argument("--seed", type=int)
    args = ap.parse_args(argv)
    {"reread": cmd_reread, "rank": cmd_rank, "soundness": cmd_soundness, "scan": cmd_scan, "build": cmd_build, "tune": cmd_tune,
     "deterministic": cmd_deterministic}[args.cmd](args)


if __name__ == "__main__":
    main()
