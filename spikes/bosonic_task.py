"""Would a small lattice phi^4 task rank split-operator and diagonal-phase methods? For issue 308.

    python spikes/bosonic_task.py instance [--name P1]          # terms, spectral-rule time, builder checks
    python spikes/bosonic_task.py baselines --name P1           # baselines/baselines.py tune, every variant
    python spikes/bosonic_task.py tune --name P1 --family split --formula S2 [--merge] [--layer plain]
    python spikes/bosonic_task.py steps --name P1 --family split --formula S4   # the formula's own error by steps
    python spikes/bosonic_task.py report                        # the saved figures, cheapest first
    python spikes/bosonic_task.py recheck                       # rebuild every saved circuit and verify it again

For fieldnotes/2026-12-25-bosonic-task-pilot.md, whose criteria were fixed before this file was written.

The instance is lattice phi^4 as Hariprakash et al. digitize it (arXiv:2312.11637, Sec. IV.1, Eqs. 121 to 128):
H = sum over sites of (m/2) phi^2 + (lambda/4!) phi^4 + pi^2/2, plus (phi_j - phi_i)^2 / 2 on each link, with a = 1,
N = 2^nq field values from -phi_max to phi_max, phi_max = 2^nq sqrt(2 pi / (2^(nq+1) + 1)), and pi = FT pi^(p) FT^-1
with pi^(p) diagonal from -pi_max to pi_max, pi_max = pi / delta phi. FT is read as the centred discrete Fourier
transform. The boundary (open), m = 1 and lambda = 1 are this pilot's choices. The encoding is binary: site s holds
qubits nq s to nq s + nq - 1, the first the most significant bit of the field index.

The task dicts are built here in memory, in the shape of a suite task file, with the checks of
suite/generate/build_suite.py; nothing under suite/ is written. Every circuit is judged by verify.verify_circuit.

Two method families:

- Pauli-term Trotter: the variants of baselines.tune, and the formulas of research/kit/formulas.py over its greedy
  commuting groups.
- Split-operator: V (every Z string of H) and K (the kinetic part) as two groups of a product formula. K is a QFT on
  each site, a diagonal phase in the momentum basis and the inverse QFT. Each controlled phase of the QFT is three Z
  rotations, exact where the angle is a multiple of pi/4. With `merge`, every diagonal rotation waits until a gate
  that does not commute with it, so the single-qubit parts of the controlled phases join the diagonal layers next to
  them (idea (a) of the note). `layer` lays out each diagonal layer: plain, paired, or hamming-weight through ancillas
  (idea (b)).

Results go to spikes/bosonic_results/ only when --save is given; the note quotes the printed figures.
"""

import argparse
import json
import math
import pathlib
import sys
import time

import numpy as np
from scipy.linalg import eigh, expm

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [p for p in (str(ROOT / "research"), str(ROOT / "verify"), str(ROOT / "baselines"),
                            str(ROOT / "suite" / "generate")) if p not in sys.path]
import kit  # noqa: E402,F401  puts verify/, baselines/ and spikes/ on the path
import baselines as b  # noqa: E402
import build_suite  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix, pauli_matrix  # noqa: E402
from kit import formulas, rotations  # noqa: E402

EPS = 1e-3
MAX_TOTAL = 12
MAX_GATES = 400_000
# Until a calibration on the pinned runner: the dense-op cap of the existing task of the same width.
DENSE_CAP = {8: 5500, 9: 2500}  # Hubbard 2x2 (8 qubits), Hubbard 1x4 (9 target qubits)
DROP = 1e-12  # Pauli coefficients below this are rounding of the decomposition
HEADROOM = b.MAX_ERROR_OVER_EPSILON  # 0.98
MAX_STEPS = 16

INSTANCES = {
    "P1": {"sites": 2, "nq": 4},
    "P2": {"sites": 3, "nq": 3},
    "tiny": {"sites": 2, "nq": 2},  # for the tests only
}
M, LAMBDA = 1.0, 1.0


# --- the instance ---

def grid(nq, digitization="hariprakash"):
    """(field values, momentum values, FT) of one site.

    "hariprakash": Eqs. 122 to 128 of arXiv:2312.11637, FT centred at c = (N - 1) / 2.
    "malpathak": the real-space grid of arXiv:2508.11865, q_n = (n - N/2) Delta with Delta = sqrt(2 pi / N), and the
    same grid for the momentum, with FT centred at N/2 (its shifted QFT). For comparison only.
    """
    N = 1 << nq
    k = np.arange(N)
    if digitization == "hariprakash":
        phi_max = (1 << nq) * math.sqrt(2.0 * math.pi / ((1 << (nq + 1)) + 1))
        dphi = 2.0 * phi_max / (N - 1)
        phi = -phi_max + dphi * k
        pi_max = math.pi / dphi
        p = -pi_max + (2.0 * pi_max / (N - 1)) * k
        c = (N - 1) / 2.0
    elif digitization == "malpathak":
        delta = math.sqrt(2.0 * math.pi / N)
        phi = (k - N / 2) * delta
        p = (k - N / 2) * delta
        c = N / 2
    else:
        raise ValueError(digitization)
    FT = np.exp(2j * math.pi * np.outer(k - c, k - c) / N) / math.sqrt(N)
    return phi, p, FT


def walsh(values, n):
    """{Z string: coefficient} of the diagonal operator with these values (qubit 0 the most significant bit)."""
    f = np.asarray(values, dtype=float).copy()
    h = 1
    while h < len(f):  # fast Walsh-Hadamard transform, natural order
        for i in range(0, len(f), 2 * h):
            a, c = f[i:i + h].copy(), f[i + h:i + 2 * h].copy()
            f[i:i + h], f[i + h:i + 2 * h] = a + c, a - c
        h *= 2
    f /= len(f)
    out = {}
    for s, c in enumerate(f):
        if abs(c) > DROP:
            out["".join("Z" if (s >> (n - 1 - q)) & 1 else "I" for q in range(n))] = float(c)
    return out


def pauli_decomposition(A, n):
    """{Pauli string: real coefficient} of a Hermitian matrix on n qubits, by the trace with every string."""
    out = {}
    for idx in range(4 ** n):
        s = "".join("IXYZ"[(idx >> (2 * (n - 1 - q))) & 3] for q in range(n))
        c = np.trace(pauli_matrix(n, s) @ A) / (1 << n)
        if abs(c.imag) > 1e-12:
            raise ValueError("the operator is not Hermitian")
        if abs(c.real) > DROP:
            out[s] = float(c.real)
    return out


def potential_values(sites, nq, phi, m=M, lam=LAMBDA):
    """The diagonal of V on all sites (mass, phi^4, open-chain links), indexed by the full basis state."""
    N = 1 << nq
    idx = np.arange(N ** sites)
    vals = np.zeros(len(idx))
    fields = [phi[(idx >> (nq * (sites - 1 - s))) & (N - 1)] for s in range(sites)]
    for f in fields:
        vals += 0.5 * m * f ** 2 + lam / 24.0 * f ** 4
    for s in range(sites - 1):
        vals += 0.5 * (fields[s + 1] - fields[s]) ** 2
    return vals


def kinetic_site(nq, p, FT):
    """pi^2 / 2 on one site in the field basis: FT diag(p^2 / 2) FT^-1."""
    return FT @ np.diag(0.5 * p ** 2) @ FT.conj().T


def phi4_terms(sites, nq, digitization="hariprakash"):
    """The Pauli terms of the instance: identity first, then the Z strings, then each site's kinetic strings."""
    n = sites * nq
    phi, p, FT = grid(nq, digitization)
    diag = walsh(potential_values(sites, nq, phi), n)
    kin = pauli_decomposition(kinetic_site(nq, p, FT), nq)
    terms = dict(diag)
    for s in range(sites):
        for q, c in kin.items():
            if set(q) == {"I"}:
                key = "I" * n
            else:
                key = "I" * (nq * s) + q + "I" * (nq * (sites - 1 - s))
            terms[key] = terms.get(key, 0.0) + c
    ident = "I" * n
    order = sorted(terms, key=lambda s: (s != ident, any(ch in "XY" for ch in s), s))
    return [(s, terms[s]) for s in order if abs(terms[s]) > DROP]


def dense_hamiltonian(sites, nq, digitization="hariprakash"):
    """H from the matrices directly, without Pauli strings: the cross-check of phi4_terms."""
    N = 1 << nq
    phi, p, FT = grid(nq, digitization)
    H = np.diag(potential_values(sites, nq, phi)).astype(complex)
    K = kinetic_site(nq, p, FT)
    for s in range(sites):
        H += np.kron(np.kron(np.eye(N ** s), K), np.eye(N ** (sites - 1 - s)))
    return H


def make_task(name, *, t=None, digitization="hariprakash"):
    """The task dict, with the builder's checks. `t` None follows the spectral rule."""
    spec = INSTANCES[name]
    sites, nq = spec["sites"], spec["nq"]
    n = sites * nq
    terms = phi4_terms(sites, nq, digitization)
    H = hamiltonian_matrix(n, terms)
    evals, evecs = eigh(H)
    rule = build_suite.spectral_rule_time(evals)
    t = rule if t is None else t
    U_expm = expm(-1j * H * t)
    U_eigh = (evecs * np.exp(-1j * evals * t)) @ evecs.conj().T
    ref = float(np.linalg.norm(U_expm - U_eigh, ord=2))
    id_err = build_suite.identity_error(list(-evals * t))
    tid = f"lattice-evolution.phi4-{sites}x{nq}-{n}q-uncontrolled-t{t:g}-eps1e-3"
    task = {
        "id": tid, "track": "lattice-evolution", "role": "pilot", "model": f"phi4_{sites}x{nq}_{digitization}",
        "system_qubits": n, "controlled": False, "target_qubits": n, "max_ancillas": MAX_TOTAL - n,
        "max_gates": MAX_GATES, "max_dense_ops": DENSE_CAP.get(n, 2500), "t": t, "epsilon": EPS,
        "terms": [[p, c] for p, c in terms],
    }
    checks = {
        "spectral_rule_t": rule, "follows_rule": t == rule, "spread": float(evals[-1] - evals[0]),
        "expm_vs_eigh": ref, "expm_ok": ref < build_suite.REFERENCE_TOL,
        "identity_error": id_err, "floor_ok": id_err >= 10 * EPS,
        "qubits_ok": n + task["max_ancillas"] <= MAX_TOTAL, "terms": len(terms),
        "z_terms": sum(set(p) <= {"I", "Z"} and set(p) != {"I"} for p, _ in terms),
        "kinetic_terms": sum(any(ch in "XY" for ch in p) for p, _ in terms),
        "lambda1": math.fsum(abs(c) for p, c in terms if set(p) != {"I"}),
        "ground_energy": float(evals[0]),
    }
    return task, checks, H


# --- the split-operator circuit ---

def qft_ops(qubits):
    """The textbook QFT on `qubits` (most significant first) without its bit reversal.

    ("H", q) or ("CP", control, target, theta), theta the phase on |11>. With R the reversal of the qubits,
    R times this circuit is the standard QFT, |j> -> sum_k e^(2 pi i j k / N) |k> / sqrt(N).
    """
    ops, n = [], len(qubits)
    for i, q in enumerate(qubits):
        ops.append(("H", q))
        for j in range(i + 1, n):
            ops.append(("CP", qubits[j], q, math.pi / 2 ** (j - i)))
    return ops


def cp_terms(a, b, theta, n):
    """CP(theta) = e^(i theta/4) exp(-i (theta/4 Z_a + theta/4 Z_b - theta/4 Z_a Z_b)), as {Z string: coefficient}."""
    def z(*qs):
        return "".join("Z" if q in qs else "I" for q in range(n))
    return {z(a): theta / 4.0, z(b): theta / 4.0, z(a, b): -theta / 4.0}


class Diagonals:
    """A gate list with pending diagonal phases exp(-i sum c Z_S), compiled by kit's formulas.exponential.

    `merge` False: everything pending is compiled before each non-diagonal gate and after each controlled phase.
    `merge` True: only the pending strings that touch a gate's qubits are compiled before it; the rest commute past
    it and wait, so they join later diagonal phases.
    """

    def __init__(self, n, synth, precision, *, merge, layer, ancillas):
        self.n, self.synth, self.precision, self.merge = n, synth, precision, merge
        self.layer, self.ancillas = layer, ancillas
        self.gates, self.pending = [], {}

    def phase(self, terms):
        for s, c in terms.items():
            self.pending[s] = self.pending.get(s, 0.0) + c

    def flush(self, qubits=None):
        take = {s: c for s, c in self.pending.items()
                if qubits is None or any(s[q] == "Z" for q in qubits)}
        for s in take:
            del self.pending[s]
        group = [(s, c) for s, c in sorted(take.items()) if abs(c) > 1e-15]
        if group:
            self.gates += formulas.exponential(group, 1.0, self.synth, self.precision, layer=self.layer,
                                               ancillas=self.ancillas)

    def clifford(self, gate):
        self.flush(gate[1:] if self.merge else None)
        self.gates.append(list(gate))

    def ops(self, ops, inverse=False):
        seq = list(reversed(ops)) if inverse else ops
        for op in seq:
            if op[0] == "H":
                self.clifford(["H", op[1]])
            else:
                _, a, c, theta = op
                self.phase(cp_terms(a, c, -theta if inverse else theta, self.n))
                if not self.merge:
                    self.flush()


def split_parts(task, name, digitization="hariprakash"):
    """(V, E, D, site qubits): V the Z strings of H; E the kinetic phase in the momentum basis, on the reversed
    qubits of each site; D the centring phase of FT in the field basis, as {Z string: coefficient}."""
    spec = INSTANCES[name]
    sites, nq = spec["sites"], spec["nq"]
    n, N = sites * nq, 1 << nq
    V = {p: float(c) for p, c in task["terms"] if set(p) <= {"I", "Z"} and set(p) != {"I"}}
    _, p, _ = grid(nq, digitization)
    e_site = walsh(0.5 * p ** 2, nq)
    c = (N - 1) / 2.0 if digitization == "hariprakash" else N / 2
    # FT = e^(i a) D F D' with D = diag(e^(-2 pi i c j / N)) on the field index j = sum 2^(nq-1-q) b_q.
    # D = e^(i a') exp(-i sum d_q Z_q) with d_q = -pi c 2^(nq-1-q) / N.
    E, D, qubits = {}, {}, []
    for s in range(sites):
        qs = list(range(nq * s, nq * s + nq))
        qubits.append(qs)
        for zs, coef in e_site.items():
            if set(zs) == {"I"}:
                continue
            chars = ["I"] * n
            for q, ch in enumerate(zs):
                if ch == "Z":
                    chars[qs[nq - 1 - q]] = "Z"  # the QFT circuit leaves the momentum bits reversed
            E["".join(chars)] = E.get("".join(chars), 0.0) + coef
        for q in range(nq):
            chars = ["I"] * n
            chars[qs[q]] = "Z"
            D["".join(chars)] = -math.pi * c * 2 ** (nq - 1 - q) / N
    return V, E, D, qubits


def split_operator_circuit(task, name, synth, *, formula, steps, precision=None, merge=False,
                           layer=rotations.plain, ancillas=0):
    """A product formula over (V, K) with K = FT E FT^-1 on each site, as one circuit.

    With C the QFT circuit of qft_ops and R the reversal of a site's qubits, FT = D R C D', so a K factor is
    D R C E C^-1 R D^-1 (D' commutes with E). Conjugating the whole product by R only relabels qubits, and R V R is
    V on relabelled qubits, so in time order a K factor is the inverse of R C R (qft_ops on the reversed qubits),
    E on the reversed qubits, then R C R, while V and D keep their labels. The centring phases D of
    FT cancel between K factors, since V is diagonal, so only D^-1 at the start and D at the end remain, merged
    into the first and last V factor (V is the outer group, so a formula starts and ends with V).
    """
    V, E, D, qubits = split_parts(task, name)
    n = task["target_qubits"]
    circ = Diagonals(n, synth, precision, merge=merge, layer=layer, ancillas=range(n, n + ancillas))
    sched = formulas.schedule(2, float(task["t"]), steps, formula)
    if sched[0][0] != 0 or sched[-1][0] != 0:
        raise ValueError("the formula should start and end with V")
    circ.phase({s: -c for s, c in D.items()})
    for k, dt in sched:
        if k == 0:
            circ.phase({s: c * dt for s, c in V.items()})
            continue
        if not merge:
            circ.flush()
        for qs in qubits:
            circ.ops(qft_ops(qs[::-1]), inverse=True)
        circ.phase({s: c * dt for s, c in E.items()})
        if not merge:
            circ.flush()
        for qs in qubits:
            circ.ops(qft_ops(qs[::-1]))
        if not merge:
            circ.flush()
    circ.phase(D)
    circ.flush()
    gates = b.peephole_circuit(n + ancillas, circ.gates)
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]
    return {"task_id": task["id"], "n_qubits": n + ancillas, "gates": gates}


def pauli_circuit(task, synth, *, formula, steps, precision=None, layer=rotations.plain, ancillas=0):
    """The kit's product formula over its greedy commuting groups of the Pauli terms."""
    return formulas.circuit(task, synth, formula=formula, steps=steps, precision=precision, layer=layer,
                            ancillas=ancillas)


# --- tuning, as baselines.tune does it, for any builder ---

def verify_receipt(task, U, circ):
    return verify.verify_circuit(dict(circ, submission_id="pilot"), task=task, U_tgt=U)


def passes(task, res):
    return res is not None and res["passed"] and res["error"]["achieved_error"] <= HEADROOM * task["epsilon"]


def cost(res):
    return (res["resources"]["t_count"], res["resources"]["t_depth"])


def quick(task, circ):
    """What the verifier would say, without its receipt: the caps, the error of kit's routine, and the resources.

    Only used inside the tuning loop; the circuit a step count settles on is verified in full."""
    from kit import errors
    if len(circ["gates"]) > task["max_gates"] or circ["n_qubits"] - task["target_qubits"] > task["max_ancillas"]:
        return None
    gates = errors._tuples(circ["gates"])
    dense = verify.count_dense_ops(circ["n_qubits"], gates)
    if dense > verify.dense_op_cap(task, circ["n_qubits"] - task["target_qubits"]):
        return None
    err = errors.error(task, circ)
    r = verify.count_resources(circ["n_qubits"], circ["n_qubits"] - task["target_qubits"], gates)
    return {"passed": err <= task["epsilon"], "error": {"achieved_error": err}, "resources": r, "dense_ops": dense}


def tune(task, U, build, log=print, max_steps=MAX_STEPS):
    """The cheapest passing (steps, precision) by T-count then T-depth: bisection on baselines.PRECISION_GRID,
    REFINE_STEPS of refinement and the LOOSER_SCAN, as baselines.tune does, step counts upwards until two in a row
    are no cheaper. The loop uses quick(); the circuit chosen at each step count is then verified by
    verify.verify_circuit and counts only if that receipt passes at 0.98 epsilon."""
    best, worse = None, 0

    def attempt(steps, precision):
        circ = build(steps, precision)
        return circ, quick(task, circ)

    for steps in range(1, max_steps + 1):
        lo, hi, found = 0, len(b.PRECISION_GRID) - 1, None
        while lo <= hi:
            mid = (lo + hi) // 2
            circ, res = attempt(steps, b.PRECISION_GRID[mid])
            if passes(task, res):
                found, hi = (mid, circ, res), mid - 1
            else:
                lo = mid + 1
        if found is not None:
            mid, circ, res = found
            precision = b.PRECISION_GRID[mid]
            if mid > 0:
                lo_ok, hi_bad = math.log10(b.PRECISION_GRID[mid]), math.log10(b.PRECISION_GRID[mid - 1])
                for _ in range(b.REFINE_STEPS):
                    trial = 0.5 * (lo_ok + hi_bad)
                    c2, r2 = attempt(steps, 10.0 ** trial)
                    if passes(task, r2):
                        lo_ok, circ, res, precision = trial, c2, r2, 10.0 ** trial
                    else:
                        hi_bad = trial
            base = precision
            for factor in b.LOOSER_SCAN:
                c2, r2 = attempt(steps, base * factor)
                if passes(task, r2) and cost(r2) < cost(res):
                    circ, res, precision = c2, r2, base * factor
            res = verify_receipt(task, U, circ)
            if not passes(task, res):
                log(f"    steps={steps:2d}: the verifier refuses the chosen circuit: {res['reason']}")
                found = None
        if found is None:
            log(f"    steps={steps:2d}: no passing precision on the grid")
            if best is not None:
                worse += 1
                if worse >= 2:
                    break
            continue
        log(f"    steps={steps:2d}: precision={precision:.3e} T={res['resources']['t_count']} "
            f"T-depth={res['resources']['t_depth']} err/eps={res['error']['achieved_error'] / EPS:.3f} "
            f"dense={res['dense_ops']} gates={res['resources']['total_gates']} {res['verify_seconds']:.1f}s")
        if best is None or cost(res) < cost(best[1]):
            best, worse = (circ, res, steps, precision), 0
        else:
            worse += 1
            if worse >= 2:
                break
    return best


def summary(res, steps, precision, **extra):
    r = res["resources"]
    return {"t_count": r["t_count"], "t_depth": r["t_depth"], "ancillas": r["ancillas"], "steps": steps,
            "precision": precision, "error": res["error"]["achieved_error"], "passed": res["passed"],
            "dense_ops": res["dense_ops"], "total_gates": r["total_gates"], "verify_seconds": res["verify_seconds"],
            **extra}


def rebuild(task, name, e):
    """The circuit of a saved entry, from its method, steps and precision."""
    synth, words = b.GridSynth(), e["method"].split()
    if words[0] == "baselines.tune":
        return b.build_trotter_circuit(task, synth, steps=e["steps"], precision=e["precision"], variant=words[1],
                                       small_term_threshold=e.get("small_term_threshold"))
    layer, ancillas = LAYERS[words[-2]], int(words[-1][3:])
    if words[0] == "pauli":
        return pauli_circuit(task, synth, formula=words[2], steps=e["steps"], precision=e["precision"],
                             layer=layer, ancillas=ancillas)
    return split_operator_circuit(task, name, synth, formula=words[1], steps=e["steps"], precision=e["precision"],
                                  merge=words[2] == "merged", layer=layer, ancillas=ancillas)


RESULTS = ROOT / "spikes" / "bosonic_results"


def save(name, key, entry):
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{name}.json"
    data = json.loads(path.read_text()) if path.exists() else {}
    data[key] = entry
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")


LAYERS = {"plain": rotations.plain, "paired": rotations.paired, "hamming-weight": rotations.hamming_weight}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("instance", "baselines", "tune", "steps", "report", "recheck"))
    ap.add_argument("--name", default=None, choices=sorted(INSTANCES))
    ap.add_argument("--family", choices=("pauli", "split"), default="split")
    ap.add_argument("--formula", default="S2")
    ap.add_argument("--merge", action="store_true")
    ap.add_argument("--layer", default="plain", choices=sorted(LAYERS))
    ap.add_argument("--ancillas", type=int, default=0)
    ap.add_argument("--variant", default=None)
    ap.add_argument("--time", type=float, default=None, help="evolution time; default the spectral rule")
    ap.add_argument("--save", action="store_true")
    args = ap.parse_args()
    names = [args.name] if args.name else sorted(INSTANCES)

    if args.command == "instance":
        for name in names:
            for dig in ("hariprakash", "malpathak"):
                task, checks, _ = make_task(name, t=args.time, digitization=dig)
                print(f"{name} {dig}: {task['id']}")
                print("   ", json.dumps(checks))
        return

    if args.command == "report":
        for path in sorted(RESULTS.glob("*.json")):
            data = json.loads(path.read_text())
            print(path.stem)
            for key, e in sorted(data.items(), key=lambda kv: (kv[1]["ancillas"], kv[1]["t_count"])):
                print(f"  {key:45s} steps={e['steps']:2d} T={e['t_count']:7d} T-depth={e['t_depth']:6d} "
                      f"anc={e['ancillas']} err/eps={e['error'] / EPS:.3f} dense={e['dense_ops']} "
                      f"gates={e['total_gates']} verify={e['verify_seconds']:.1f}s")
        return

    if args.command == "recheck":
        for name in names:
            path = RESULTS / f"{name}.json"
            if not path.exists():
                continue
            task, _, _ = make_task(name)
            U = verify.target_unitary(task)
            for key, e in sorted(json.loads(path.read_text()).items()):
                res = verify_receipt(task, U, rebuild(task, name, e))
                same = (res["resources"]["t_count"], res["resources"]["t_depth"]) == (e["t_count"], e["t_depth"])
                print(f"{name} {key:45s} passed={res['passed']} err/eps={res['error']['achieved_error'] / EPS:.3f} "
                      f"T={res['resources']['t_count']} T-depth={res['resources']['t_depth']} "
                      f"{'as saved' if same else 'DIFFERS from the saved ' + str((e['t_count'], e['t_depth']))}")
        return

    for name in names:
        task, checks, _ = make_task(name, t=args.time)
        U = verify.target_unitary(task)
        tag = "" if args.time is None else f"@t{args.time:g}"
        print(f"{name}: {task['id']}  terms={checks['terms']}")
        synth = b.GridSynth()
        if args.command == "baselines":
            variants = [args.variant] if args.variant else [v for v in b.VARIANTS if b.applies_to(v, task)]
            for variant in variants:
                thresholds = b.SMALL_TERM_GRID if variant == "trotter2-gridsynth-multirate" else (None,)
                for theta in thresholds:
                    t0 = time.time()
                    print(f"  {variant} {theta or ''}")
                    best = b.tune(task, U, None, synth, variant, log=print, small_term_threshold=theta)
                    if best is None:
                        print("    nothing passes")
                        continue
                    circ, res, steps, precision, _ = best
                    entry = summary(res, steps, precision, family="pauli", method=f"baselines.tune {variant}",
                                    small_term_threshold=theta, seconds=round(time.time() - t0))
                    print("   ", json.dumps(entry))
                    if args.save:
                        save(name, f"baseline {variant}{' ' + str(theta) if theta else ''}{tag}", entry)
            continue
        layer = LAYERS[args.layer]
        if args.family == "pauli":
            def build(steps, precision, synth=synth):
                return pauli_circuit(task, synth, formula=args.formula, steps=steps, precision=precision,
                                     layer=layer, ancillas=args.ancillas)
            label = f"pauli kit {args.formula} {args.layer} anc{args.ancillas}"
        else:
            def build(steps, precision, synth=synth):
                return split_operator_circuit(task, name, synth, formula=args.formula, steps=steps,
                                              precision=precision, merge=args.merge, layer=layer,
                                              ancillas=args.ancillas)
            label = f"split {args.formula} {'merged' if args.merge else 'plain-qft'} {args.layer} anc{args.ancillas}"
        if args.command == "steps":
            from kit import errors
            exact = rotations.ExactRz()
            for steps in range(1, MAX_STEPS + 1):
                e = errors.error(task, build(steps, None, synth=exact))
                print(f"  {label} steps={steps:2d}: formula error / eps = {e / EPS:.3f}")
                if e < 0.3 * EPS:
                    break
            continue
        t0 = time.time()
        print(f"  {label}")
        best = tune(task, U, build)
        if best is None:
            print("    nothing passes")
            continue
        circ, res, steps, precision = best
        entry = summary(res, steps, precision, family=args.family, method=label, seconds=round(time.time() - t0))
        print("   ", json.dumps(entry))
        if args.save:
            save(name, label + tag, entry)


if __name__ == "__main__":
    main()
