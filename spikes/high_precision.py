"""Would Clifford+Rz families at epsilon = 1e-6 rank anything the open Clifford+T families do not?

    python spikes/high_precision.py <command> <member> ...

    formulas <member> [<epsilon> ...] [t=<time>] [<grouping> ...]   steps and rotations of every formula
    orders <member>                          measured order of every formula
    verify <member> [<formula> <grouping>]   circuits at 1e-6 through verify/verify.py, by default the best two and S4
    tcount <member> [<formula> ...] [<epsilon>]   the same formulas over Clifford+T (minutes)
    fit <member> <formula>x<steps>[-<cycles cut>] ...   every angle freed, from a formula's own (minutes)
    blocks <member>                          error of up to 1,000 repeated blocks
    compilers <member> [<compiler> ...]      public compilers on a fixed formula, in the environment of public_compilers.py
    numerics                                 rounding against 40-digit arithmetic, and the phase search
    ancillas                                 rotation sharing and parity ancillas

A member is a label such as heisenberg-8q-f1 or hubbard-10q. The task is the
open family member with its gate set and epsilon changed in memory; nothing in
the suite changes. Formula errors are exact and use the conserved numbers of
each grouping, so they take seconds, or a minute at 10 qubits. No submission is
written. The figures are in fieldnotes/2026-12-23-high-precision-clifford-rz.md.
"""

import contextlib
import math
import pathlib
import re
import sys
import time
from unittest import mock

import numpy as np
from scipy.sparse.csgraph import connected_components

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "verify"), str(ROOT / "baselines"), str(ROOT / "spikes")]
import baselines  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402

MEMBERS = {**{f"heisenberg-{m}": f"lattice-evolution.heisenberg-chain-{m}-t0.4-eps1e-3"
              for m in ("4q", "6q", "8q-f1", "8q-f2", "8q-f3", "10q-f1", "10q-f2", "10q-f3")},
           **{f"hubbard-{m}": f"lattice-evolution.hubbard-chain-{m}-t0.97-eps1e-3" for m in ("4q", "6q", "8q", "10q")}}
LOG = False
LIMIT = baselines.MAX_ERROR_OVER_EPSILON


def member(name, epsilon=1e-6, **changes):
    task, _ = verify.load_task(MEMBERS[name])
    return {**task, "gate_set": verify.CLIFFORD_RZ, "epsilon": epsilon, **changes}


# --- product formulas ---
#
# A formula is a list of ramps: ramp j applies the groups forwards (j even) or
# backwards (j odd), each for the time ramps[j]. Two-group splittings
# a_1 b_1 a_2 ... carry over to any number of groups through c_i = a_i - d_(i-1),
# d_i = b_i - c_i (the theorem of Ostmeyer, arXiv:2211.02691).

def composed(w):
    """Second-order steps of lengths w_m, ..., w_1, w_0, w_1, ..., w_m, from [w_m, ..., w_1]."""
    w = [*w, 1.0 - 2.0 * math.fsum(w), *reversed(w)]
    return [x / 2.0 for x in w for _ in range(2)]


def splitting(a, b, cycles):
    """The ramps of a symmetric two-group splitting, from the first coefficients of a and b."""
    def mirror(x, count):
        half = count // 2
        x = list(x[:half])
        rest = 1.0 - 2.0 * math.fsum(x)
        return x + ([rest] if count % 2 else []) + x[::-1]
    # With an even count the half has to sum to 1/2, so the last coefficient is fixed by the others.
    if (cycles + 1) % 2 == 0:
        a = [*a, 0.5 - math.fsum(a)]
    if cycles % 2 == 0:
        b = [*b, 0.5 - math.fsum(b)]
    a, b = mirror(a, cycles + 1), mirror(b, cycles)
    ramps, d = [], 0.0
    for x, y in zip(a, b):
        c = x - d
        d = y - c
        ramps += [c, d]
    return ramps


P4 = baselines.SUZUKI_P
P6 = 1.0 / (4.0 - 4.0 ** (1.0 / 5.0))
_S4 = [P4, P4, 1.0 - 4.0 * P4, P4, P4]
# name: (order, ramps, source)
FORMULAS = {
    "S2": (2, composed([]), "Strang"),
    "S4": (4, composed([P4, P4]), "Suzuki"),
    "O4": (4, splitting([0.09257547473195787, 0.4627160310210738], [0.2540996315529392, -0.1676517240119692], 5),
           "Ostmeyer, arXiv:2211.02691"),
    "BM4": (4, splitting([0.07920369643119569, 0.353172906049774, -0.0420650803577195],
                         [0.209515106613362, -0.143851773179818], 6), "Blanes and Moan 2002, as given in arXiv:2211.02691"),
    "S6": (6, composed([P6 * x for x in _S4 * 2] + [(1.0 - 4.0 * P6) * x for x in _S4[:2]]), "Suzuki"),
    "Y6": (6, composed([0.78451361047756, 0.235573213359357, -1.17767998417887]), "Yoshida 1990, as given in arXiv:2211.02691"),
    "BM6": (6, splitting([0.0502627644003922, 0.413514300428344, 0.0450798897943977, -0.188054853819569, 0.54196067845078],
                         [0.148816447901042, -0.132385865767784, 0.067307604692185, 0.432666402578175], 10),
            "Blanes and Moan 2002, as given in arXiv:2211.02691"),
    "M8": (8, composed([0.1278336098628411, 0.5614884526635645, -0.384005733014914, 0.1598276220860992,
                        -0.4004911042818011, 0.1866964814954069, 0.2602039423490415, 0.2913738476798666]),
           "Morales et al., arXiv:2210.15817, as given in arXiv:2211.02691"),
}


def schedule(n_groups, t, steps, formula):
    """[group, time] of a formula, with neighbouring factors of one group merged. Same interface as suzuki_schedule."""
    return factors(n_groups, t / steps, FORMULAS[formula][1] * steps)


def factors(n_groups, t, ramps):
    seq = []
    for j, c in enumerate(ramps):
        for k in range(n_groups) if j % 2 == 0 else reversed(range(n_groups)):
            if seq and seq[-1][0] == k:
                seq[-1][1] += c * t
            else:
                seq.append([k, c * t])
    return seq


_ONCE = {}


def conserved(task, compute=baselines.conserved_single_qubit_terms):
    """The terms applied once. They need a dense product, so each Hamiltonian is asked about only once."""
    key = tuple(map(tuple, task["terms"]))
    if key not in _ONCE:
        _ONCE[key] = compute(task)
    return _ONCE[key]


@contextlib.contextmanager
def any_formula():
    """Let the builders of baselines.py take a name from FORMULAS as their `order`."""
    with (mock.patch.object(baselines, "suzuki_schedule", schedule),
          mock.patch.object(baselines, "conserved_single_qubit_terms", conserved)):
        yield


def layout(grouping):
    """The even-odd groupings run each group's rotations in parallel, as the baselines with 0 ancillas do."""
    return 0 if grouping.startswith("even-odd") else None


def circuit(task, formula, grouping, steps):
    with any_formula():
        return baselines.suzuki_circuit(task, baselines.ExactRz(), order=formula, grouping=grouping, steps=steps,
                                        ancillas=layout(grouping))


def groupings(name):
    return ("even-odd", "pauli-type", baselines.BOND_BLOCKS) if name.startswith("heisenberg") else ("even-odd-hopping",)


def split(task, grouping):
    """The groups a baseline builder uses, without the terms it applies once, as lists of (Pauli, coefficient)."""
    n = task["target_qubits"]
    if grouping == baselines.BOND_BLOCKS:
        xy, zz, h = baselines.heisenberg_chain_terms(task)
        mean, groups = math.fsum(h) / n, ([], [])

        def on(q, letters):
            return "I" * q + letters + "I" * (n - q - len(letters))
        for q in range(n - 1):
            d = math.fsum(h[:q + 1]) - (q + 1) * mean
            groups[1 - q % 2].extend([(on(q, "XX"), xy[q]), (on(q, "YY"), xy[q]), (on(q, "ZZ"), zz[q]),
                                      (on(q, "Z"), d), (on(q + 1, "Z"), -d)])
        return groups
    once = {p for p, _ in conserved(task)}
    terms = [(p, float(c)) for p, c in task["terms"] if set(p) != {"I"} and p not in once]
    groups = baselines.split_terms(terms, grouping)
    if layout(grouping) == 0 and len(groups) == 3:  # the parallel layout applies the smallest group most often
        size = [len(g) for g in groups]
        groups.insert(1, groups.pop(size.index(min(size))))
    return groups


def eigenphase_error(phases):
    """The phase-invariant distance 2 sin(w / 4) of a unitary from the identity, w the arc holding its eigenphases."""
    ph = np.sort(np.concatenate(phases))
    w = 2 * math.pi - np.diff(np.r_[ph, ph[0] + 2 * math.pi]).max()
    return 2 * math.sin(w / 4)


class Exact:
    """Exact errors of the formulas over one grouping, sector by sector."""

    def __init__(self, task, grouping):
        self.t = float(task["t"])
        self.groups = split(task, grouping)
        H = [hamiltonian_matrix(task["target_qubits"], g).real for g in self.groups]
        count, label = connected_components(sum(np.abs(h) for h in H) > 1e-12, directed=False)
        self.sectors = []
        for s in range(count):
            i = np.ix_(*[np.flatnonzero(label == s)] * 2)
            self.sectors.append(([np.linalg.eigh(h[i]) for h in H], np.linalg.eigh(sum(h[i] for h in H))))
        self.cache = {}

    def difference(self, formula, steps):
        """U^dag V per sector, for V the formula and U the exact evolution."""
        one = schedule(len(self.groups), self.t / steps, 1, formula)
        for parts, (w, v) in self.sectors:
            A = np.eye(len(w), dtype=complex)
            for k, x in one:
                e, q = parts[k]
                A = q @ (np.exp(-1j * x * e)[:, None] * (q.T @ A))
            yield ((v * np.exp(1j * self.t * w)) @ v.T) @ np.linalg.matrix_power(A, steps)

    def error(self, formula, steps):
        if (formula, steps) not in self.cache:
            self.cache[formula, steps] = eigenphase_error(
                [np.angle(np.linalg.eigvals(D)) for D in self.difference(formula, steps)])
        return self.cache[formula, steps]

    def steps(self, formula, epsilon):
        """The fewest steps with an error of at most 0.98 epsilon, up to 4,096."""
        lo, hi = 0, 1
        while self.error(formula, hi) > LIMIT * epsilon:
            lo, hi = hi, 2 * hi
            if hi > 4096:
                return None
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lo, hi = (lo, mid) if self.error(formula, mid) <= LIMIT * epsilon else (mid, hi)
        return hi

    def order(self, formula):
        """The measured order: log2 of the error ratio at the last halving of the step that stays above 1e-10."""
        steps = 1
        while self.error(formula, 4 * steps) > 1e-10 and steps < 256:
            steps *= 2
        return math.log2(self.error(formula, steps) / self.error(formula, 2 * steps))


# --- figures of a circuit ---

def folded(theta):
    """The angle modulo Cliffords: the distance to the nearest multiple of pi/2, at most pi/4 (which is a T gate)."""
    return abs(math.remainder(theta, math.pi / 2))


def angle_sums(gates):
    """(sum of |theta|, sum of sin^2(theta/2)), with each angle taken modulo pi/2."""
    a = [folded(g[2]) for g in gates if g[0] == "RZ"]
    return math.fsum(a), math.fsum(math.sin(x / 2) ** 2 for x in a)


def figures(circ):
    gates = [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in circ["gates"]]
    r = verify.count_resources(circ["n_qubits"], 0, gates, verify.CLIFFORD_RZ)
    r["dense_ops"] = verify.count_dense_ops(circ["n_qubits"], gates)
    r["sum_abs"], r["sum_sin2"] = angle_sums(circ["gates"])
    return r


LONG = 60


def figures_at(task, formula, grouping, steps):
    """The figures of the circuit with this many steps.

    Every count is linear in the steps once the ends no longer matter, so above
    LONG steps they follow from the circuits with 5 and 6 steps, without the angle sums.
    """
    if steps <= LONG:
        return figures(circuit(task, formula, grouping, steps))
    a, b = (figures(circuit(task, formula, grouping, s)) for s in (5, 6))
    return {k: math.nan if k.startswith("sum") else a[k] + (steps - 5) * (b[k] - a[k]) for k in a}


def survey(name, epsilon, only=None, **changes):
    """[(rotations, formula, grouping, steps, error, figures)], cheapest first."""
    out = []
    task = member(name, epsilon, **changes)
    for grouping in only or groupings(name):
        f = Exact(task, grouping)
        for formula in FORMULAS:
            steps = f.steps(formula, epsilon)
            if steps is None:
                continue
            r = figures_at(task, formula, grouping, steps)
            out.append((r["rotation_count"], formula, grouping, steps, f.error(formula, steps), r))
    return sorted(out, key=lambda x: x[0])


def print_survey(name, epsilons=(1e-3, 1e-6), only=None, **changes):
    for epsilon in epsilons:
        print(f"{name} at epsilon {epsilon:g}", *(f"{k} = {v}" for k, v in changes.items()))
        for count, formula, grouping, steps, err, r in survey(name, epsilon, only, **changes):
            print(f"  {formula:4s}{grouping:17s} steps {steps:4d}  R {count:7,d}  D {r['rotation_depth']:6,d}  layers "
                  f"{r['pauli_layers']:6,d}  2q {r['two_qubit_count']:7,d}  dense {r['dense_ops']:7,d}  gates "
                  f"{r['total_gates']:7,d}  sum|a| {r['sum_abs']:7.1f}  sum sin2 {r['sum_sin2']:8.4f}  err/eps "
                  f"{err / epsilon:.3f}", flush=True)


def verify_best(name, epsilon=1e-6, chosen=None):
    """Circuits checked by verify.verify_circuit from their text form: the two cheapest and Suzuki's S4, or `chosen`.

    `chosen` lists (formula, grouping) pairs.
    """
    task = member(name, epsilon)
    if chosen is None:
        rows = survey(name, epsilon)
        chosen = [r[1:3] for r in rows[:2] + [next(r for r in rows if r[1] == "S4")]]
    for formula, grouping in chosen:
        f = Exact(task, grouping)
        steps = f.steps(formula, epsilon)
        err = f.error(formula, steps)
        circ = circuit(task, formula, grouping, steps)
        text = verify.dumps_circuit(task["id"], circ["n_qubits"], circ["gates"], verify.CLIFFORD_RZ)
        r = verify.verify_circuit(verify.parse_circuit_text(text.encode()), task=task)
        if "error" not in r:
            print(f"{name} {formula} {grouping} {steps} steps: refused, {r['reason']}")
            continue
        e = r["error"]
        print(f"{name} {formula} {grouping} {steps} steps: passed {r['passed']}, R {r['resources']['rotation_count']}, "
              f"error {e['achieved_error']:.6e} (sectors {err:.6e}), margin {e['numerical_margin']:.1e}, drift "
              f"{e['unitarity_drift']:.1e}, search {e['phase_search']}, dense {r['dense_ops']} of "
              f"{verify.dense_op_cap(task, 0)}, {r['verify_seconds']:.1f} s", flush=True)
        yield formula, r, err


# --- the same formulas over Clifford+T ---

def t_counts(name, epsilon=1e-3, only=None):
    """[(T-count, T-depth, rotations, formula, grouping, steps)] of every formula, tuned like the family baselines."""
    task = {k: v for k, v in member(name, epsilon).items() if k != "gate_set"}
    out, synth = [], baselines.GridSynth()
    for grouping in (g for g in groupings(name) if g != "pauli-type"):
        for formula in only or FORMULAS:
            with any_formula():
                found = baselines.tune_suzuki(task, synth, formula, grouping, log=lambda *_: None,
                                              ancillas=layout(grouping))
            if found is None:
                print(f"{name} {formula} {grouping}: nothing within the caps", flush=True)
                continue
            _, r, steps, precision = found
            count = figures_at(task, formula, grouping, steps)["rotation_count"]
            out.append((r["resources"]["t_count"], r["resources"]["t_depth"], count, formula, grouping, steps))
            print(f"{name} {formula:4s}{grouping:17s} T {out[-1][0]:7,d}  T-depth {out[-1][1]:7,d}  rotations {count:5,d}  "
                  f"steps {steps}  precision {precision:.2e}", flush=True)
    return sorted(out)


# --- fitted angles ---

class Fit:
    """The gates of a formula with every angle free, fitted to the exact evolution from the formula's own angles.

    One free angle per XX + YY (or hopping) gate, which costs two rotations, and
    one per ZZ or Z gate, which costs one. Gates that commute with everything
    are exact and left out. The fit is damped Gauss-Newton on tr G^(2p) for the
    error generator G, sector by sector: first p = 1, then p = 3, which is closer
    to the spectral norm the verifier takes.
    """

    def __init__(self, name, start):
        """`start` is a formula and its steps, such as "BM6x2", or with cycles cut from its end, "BM6x2-3"."""
        formula, steps, cut = re.fullmatch(r"(\w+)x(\d+)(?:-(\d+))?", start).groups()
        ramps = FORMULAS[formula][1] * int(steps)
        ramps = ramps[:len(ramps) - 2 * int(cut or 0)]
        ramps = [x / math.fsum(ramps) for x in ramps]
        self.task = member(name)
        grouping = groupings(name)[0]
        self.exact = Exact(self.task, grouping)
        n, t = self.task["target_qubits"], float(self.task["t"])
        self.gates, self.x = [], []  # (Pauli strings), angle per unit coefficient
        for k, dt in factors(len(self.exact.groups), t, ramps):
            found = {}
            for p, c in self.exact.groups[k]:
                key = tuple(q for q, ch in enumerate(p) if ch != "I"), set(p) <= {"I", "Z"}
                found.setdefault((key[0], key[1]), []).append((p, c))
            for terms in found.values():
                assert len({c for _, c in terms}) == 1
                self.gates.append(tuple(p for p, _ in terms))
                self.x.append(terms[0][1] * dt)
        self.x = np.array(self.x)
        self.once = conserved(self.task)
        self.rotations = sum(map(len, self.gates)) + len(self.once)
        dense = {g: hamiltonian_matrix(n, [(p, 1.0) for p in g]).real for g in set(self.gates)}
        H = [hamiltonian_matrix(n, g).real for g in self.exact.groups]
        count, label = connected_components(sum(np.abs(h) for h in H) > 1e-12, directed=False)
        self.parts = []
        for s in range(count):
            i = np.ix_(*[np.flatnonzero(label == s)] * 2)
            w, v = np.linalg.eigh(sum(h[i] for h in H))
            ops = {}
            for g, M in dense.items():
                m = M[i]
                if len(g) == 1:
                    ops[g] = np.diag(m).copy()
                else:
                    a, b = np.nonzero(np.triu(m))
                    ops[g] = a, b, m[a, b]
            self.parts.append((ops, (v * np.exp(1j * t * w)) @ v.T))
        self.dimension = sum(len(u) ** 2 for _, u in self.parts)

    def generators(self, x, jacobian=False):
        """Per sector G with U^dag V = e^{-iG}, up to a common phase, and dG/dx."""
        out, D = [], []
        for ops, Ud in self.parts:
            V, J = np.eye(len(Ud), dtype=complex), []
            for g, angle in zip(self.gates, x):
                op = ops[g]
                if isinstance(op, tuple):
                    a, b, m = op
                    c, s = np.cos(m * angle)[:, None], -1j * np.sin(m * angle)[:, None]
                    A, B = V[a], V[b]
                    V[a], V[b] = c * A + s * B, s * A + c * B
                    if jacobian:
                        K = V[a].conj().T @ (m[:, None] * V[b])
                        J.append(K + K.conj().T)
                else:
                    V *= np.exp(-1j * angle * op)[:, None]
                    if jacobian:
                        J.append(V.conj().T @ (op[:, None] * V))
            D.append(Ud @ V)
            out.append(J)
        phase = np.angle(sum(np.trace(d) for d in D))
        G = []
        for d in D:  # d is close to a multiple of the identity, so G is the arcsine of its anti-Hermitian part
            d = d * np.exp(-1j * phase)
            w, S = np.linalg.eigh((d.conj().T - d) / 2j)
            G.append((np.arcsin(np.clip(w, -1, 1)), S))
        return G, out

    @staticmethod
    def spectral(G):
        lo, hi = min(w[0] for w, _ in G), max(w[-1] for w, _ in G)
        return 2 * math.sin((hi - lo) / 4)

    def run(self, iterations=40, target=0.0, log=None):
        """Fit for at most this many iterations per stage; returns the spectral error and keeps the angles."""
        best = self.spectral(self.generators(self.x)[0]), self.x
        for power in (1, 3):
            x, damping = best[1].copy(), 1e-3
            G, _ = self.generators(x)

            def size(G):
                return sum(float((w ** (2 * power)).sum()) for w, _ in G) ** (1 / power)
            f = size(G)
            for it in range(iterations):
                if best[0] <= target:
                    break
                _, J = self.generators(x, True)
                top = max(np.abs(w).max() for w, _ in G)
                A, b = 0.0, 0.0
                for (w, S), j in zip(G, J):
                    weight = (np.abs(w) / top) ** (power - 1) + 0.01 * (power > 1)
                    W = (S * weight) @ S.conj().T
                    j = (W @ np.array(j)).reshape(len(x), -1).view(float)
                    A = A + j @ j.T
                    b = b + j @ ((S * (weight * w)) @ S.conj().T).ravel().view(float)
                for _ in range(10):
                    y = x - np.linalg.solve(A + damping * np.trace(A) / len(x) * np.eye(len(x)), b)
                    G2, _ = self.generators(y)
                    f2 = size(G2)
                    if f2 < f:
                        break
                    damping *= 8
                else:
                    break
                gain, x, G, f, damping = 1 - f2 / f, y, G2, f2, max(damping / 8, 1e-14)
                best = min(best, (self.spectral(G), x), key=lambda z: z[0])
                if log:
                    log(power, it, f"{best[0]:.3e} {math.sqrt(f):.3e} {damping:.0e}")
                if gain < 0.01:
                    break
        self.x = best[1]
        return best[0]

    def circuit(self):
        n, synth, gates = self.task["target_qubits"], baselines.ExactRz(), []
        for p, c in self.once:
            gates += baselines.pauli_gadget(p, 2.0 * c * float(self.task["t"]), synth, None)
        for g, angle in zip(self.gates, self.x):
            for p in g:
                gates += baselines.pauli_gadget(p, 2.0 * float(angle), synth, None)
        gates = baselines.peephole_circuit(n, gates)
        return {"task_id": self.task["id"], "n_qubits": n,
                "gates": [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]}


def fit_curve(name, starts, iterations=40, log=None):
    """Fits from starts such as "BM4x2", one line each."""
    for start in starts:
        t0, f = time.perf_counter(), Fit(name, start)
        before = f.spectral(f.generators(f.x)[0])
        err = f.run(iterations, log=log)
        print(f"{name}: {start:8s} {f.rotations:5d} rotations, {len(f.x):4d} free angles (group dimension "
              f"{f.dimension:,}): error {before:.2e} before the fit, {err:.3e} after, {time.perf_counter() - t0:.0f} s",
              flush=True)
        for epsilon in (1e-6, 1e-3):
            if err <= LIMIT * epsilon:
                r = verify.verify_circuit(f.circuit(), task=member(name, epsilon))
                print(f"  verify.py at epsilon {epsilon:g}: passed {r['passed']}, R {r['resources']['rotation_count']}, "
                      f"D {r['resources']['rotation_depth']}, error {r['error']['achieved_error']:.4e}", flush=True)
                break
        yield f, err


# --- can the verifier be trusted at 1e-6? ---

def precise_error(task, gates, digits=40):
    """The error of a gate list without ancillas, with every gate and the exact evolution in multiple precision."""
    import mpmath as mp
    with mp.workdps(digits):
        n = task["target_qubits"]
        d = 1 << n
        r = mp.sqrt(mp.mpf(1) / 2)
        one = {"H": (r, r, r, -r), "S": (1, 0, 0, mp.j), "Sdg": (1, 0, 0, -mp.j), "X": (0, 1, 1, 0),
               "Y": (0, -mp.j, mp.j, 0), "Z": (1, 0, 0, -1)}
        V = [[mp.mpc(i == j) for j in range(d)] for i in range(d)]
        for g in gates:
            bit = 1 << (n - 1 - g[1])
            if g[0] in ("CNOT", "CZ"):
                other = 1 << (n - 1 - g[2])
                for i in range(d):
                    if i & bit and i & other:
                        if g[0] == "CZ":
                            V[i] = [-x for x in V[i]]
                        else:
                            V[i], V[i ^ other] = V[i ^ other], V[i]
                continue
            a, b, c, e = ((mp.expj(-mp.mpf(g[2]) / 2), 0, 0, mp.expj(mp.mpf(g[2]) / 2)) if g[0] == "RZ" else one[g[0]])
            for i in range(d):
                if not i & bit:
                    p, q = V[i], V[i | bit]
                    V[i] = [a * x + b * y for x, y in zip(p, q)] if b else [a * x for x in p]
                    V[i | bit] = [c * x + e * y for x, y in zip(p, q)] if c else [e * y for y in q]
        # The coefficients are the doubles the verifier reads; Pauli matrices have entries 0, 1, -1, i, -i.
        H = mp.zeros(d)
        for p, c in task["terms"]:
            P = hamiltonian_matrix(n, [(p, 1.0)])
            for i, j in zip(*np.nonzero(P)):
                H[int(i), int(j)] += mp.mpf(float(c)) * mp.mpc(complex(P[i, j]))
        U = mp.expm(-mp.j * H * mp.mpf(float(task["t"])), method="taylor")
        D = U.H * mp.matrix(V)
        phase = mp.expj(-mp.arg(sum(D[i, i] for i in range(d))))
        # What is left is small, so doubles hold it to full relative precision.
        G = np.array([[complex((mp.conj(phase * D[j, i]) - phase * D[i, j]) / 2j) for j in range(d)] for i in range(d)])
    w = np.arcsin(np.linalg.eigvalsh(G))
    return 2 * math.sin((w[-1] - w[0]) / 4)


def rounding(name="heisenberg-4q", epsilon=1e-6, formulas=("S4", "BM6", "M8")):
    """(formula, verifier's error, 40-digit error, margin) for circuits near epsilon."""
    task, grouping = member(name, epsilon), groupings(name)[0]
    f = Exact(task, grouping)
    for formula in formulas:
        circ = circuit(task, formula, grouping, f.steps(formula, epsilon))
        e = verify.verify_circuit(circ, task=task)["error"]
        yield formula, e["achieved_error"], precise_error(task, circ["gates"]), e["numerical_margin"]


def phase_search_excess(qubits, epsilon, trials=5, seed=1):
    """How far above the true error the verifier lands when a random generator is off by about epsilon."""
    rng, d, worst = np.random.default_rng(seed), 1 << qubits, 0.0
    for _ in range(trials):
        q, _ = np.linalg.qr(rng.normal(size=(d, d)) + 1j * rng.normal(size=(d, d)))
        w = rng.uniform(-1, 1, d) ** 3 + rng.uniform(-1, 1)
        w *= 2 * epsilon / (w.max() - w.min())
        true = 2 * math.sin((w.max() - w.min()) / 4)
        U, _ = np.linalg.qr(rng.normal(size=(d, d)) + 1j * rng.normal(size=(d, d)))
        V = U @ (np.eye(d) + (q * np.expm1(-1j * w)) @ q.conj().T)
        got = verify.phase_invariant_isometry_error(V, np.arange(d), U, accept_below=0.999 * epsilon, reject_above=epsilon)
        worst = max(worst, abs(got["achieved_error"] - true))
    return worst


def fast_path_room(epsilon, max_gates):
    """(largest margin a circuit may have, room the fast phase search leaves), as test_verifier.py pins for 1e-3."""
    suite = verify.load_suite()
    m = suite["numerical_margin"]
    return max(m["floor"], m["drift_factor"] * suite["numerical_unitarity_tol"] + m["per_gate"] * max_gates), 0.001 * epsilon


# --- ancillas ---

def _parity_bond_layer(group, dt, rz, ancillas):
    """baselines._bond_layer with the parity of each bond copied to an ancilla, so that its three rotations are parallel."""
    gates, bonds = [], {}
    for p, c in group:
        bonds[tuple(q for q, ch in enumerate(p) if ch != "I")] = c
    for i, ((a, b), c) in enumerate(sorted(bonds.items())):
        x, k, frame = 2.0 * c * dt, ancillas[i % len(ancillas)], [["CNOT", a, b], ["H", a]]
        copy = [["CNOT", a, k], ["CNOT", b, k]]
        gates += frame + copy + rz(x, a) + rz(x, b) + rz(-x, k) + copy + [["H", a], ["CNOT", a, b]]
    return gates


def with_ancillas(name, ancillas, parity=False, formula="S4", epsilon=1e-6):
    """A receipt for the family baselines' ancilla circuit with T written as RZ, or for parity copies instead of ANDs."""
    task = member(name, epsilon, max_ancillas=ancillas, max_dense_ops=10 ** 6)
    grouping = groupings(name)[0]
    steps = Exact(task, grouping).steps(formula, epsilon)
    layer = _parity_bond_layer if parity else baselines._bond_layer
    with any_formula(), mock.patch.object(baselines, "_bond_layer", layer):
        c = baselines._shared_suzuki_circuit(task, baselines.ExactRz(), order=formula, grouping=grouping, steps=steps,
                                             ancillas=ancillas, precision=None, submission_id="spike")
    t = {"T": math.pi / 4, "Tdg": -math.pi / 4}
    c["gates"] = [["RZ", g[1], t[g[0]]] if g[0] in t else g for g in c["gates"]]
    return verify.verify_circuit(c, task=task)


# --- repeated blocks ---

def repeated(name, formula, grouping, epsilon=1e-6, counts=(1, 10, 100, 1000)):
    """[(blocks, error of that many blocks in a row)] for a formula whose single block passes at epsilon."""
    f = Exact(member(name, epsilon), grouping)
    steps = f.steps(formula, epsilon)
    pairs = [((v * np.exp(-1j * f.t * w)) @ v.T, D)
             for (_, (w, v)), D in zip(f.sectors, f.difference(formula, steps))]
    out = []
    for k in counts:
        out.append((k, eigenphase_error([np.angle(np.linalg.eigvals(
            np.linalg.matrix_power(U, k).conj().T @ np.linalg.matrix_power(U @ D, k))) for U, D in pairs])))
    return steps, out


# --- public compilers at a fixed formula ---

def compiled(name, compiler, formula, steps, epsilon):
    """A receipt for a compiler's output on the gadgets of a formula, stopped at Rz rotations.

    TKET and PyZX get the list of Pauli gadgets, Qiskit the circuit of this file. Needs the environment of
    spikes/public_compilers.py.
    """
    import public_compilers as pc
    task, grouping = member(name, epsilon), groupings(name)[0]
    n, t = task["target_qubits"], float(task["t"])
    if compiler == "qiskit":
        from qiskit import QuantumCircuit, transpile
        names = {"H": "h", "S": "s", "Sdg": "sdg", "X": "x", "Y": "y", "Z": "z", "CNOT": "cx", "CZ": "cz"}
        qc = QuantumCircuit(n)
        for g in circuit(task, formula, grouping, steps)["gates"]:
            qc.rz(g[2], g[1]) if g[0] == "RZ" else getattr(qc, names[g[0]])(*g[1:])
        out = transpile(qc, basis_gates=[*names.values(), "rz"], seed_transpiler=0, qubits_initially_zero=False)
        back = {v: k for k, v in names.items()}
        where = out.layout.routing_permutation() if out.layout else list(range(n))
        assert where == list(range(n)), "the compiler relabelled the qubits"
        gates = []
        for i in out.data:
            qs = [out.find_bit(q).index for q in i.qubits]
            if i.operation.name == "rz":
                gates += [[g, *qs] for g in baselines.ExactRz().synthesize_rz(float(i.operation.params[0]))]
            else:
                gates.append([back[i.operation.name], *qs])
    else:
        gadgets = [(p, 2.0 * c * t) for p, c in conserved(task)]
        groups = split(task, grouping)
        gadgets += [(p, 2.0 * c * dt) for k, dt in schedule(len(groups), t, steps, formula) for p, c in groups[k]]
        with mock.patch.object(pc, "suzuki2", lambda *_: gadgets):
            gates = pc.COMPILERS[compiler](n, None, t, steps, baselines.ExactRz())(None)
    gates = baselines.peephole_circuit(n, gates)
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]
    return verify.verify_circuit({"task_id": task["id"], "n_qubits": n, "gates": gates}, task=task)


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:]
    t0 = time.perf_counter()
    if cmd == "formulas":
        only = [x for x in rest[1:] if x in groupings(rest[0])]
        t = {"t": float(x[2:]) for x in rest if x.startswith("t=")}
        print_survey(rest[0], tuple(float(x) for x in rest[1:] if x not in only and "=" not in x) or (1e-3, 1e-6), only, **t)
    elif cmd == "verify":
        list(verify_best(rest[0], chosen=list(zip(rest[1::2], rest[2::2])) or None))
    elif cmd == "tcount":
        only = [x for x in rest[1:] if x in FORMULAS]
        t_counts(rest[0], *[float(x) for x in rest[1:] if x not in FORMULAS], only=only)
    elif cmd == "fit":
        list(fit_curve(rest[0], rest[1:], log=print if LOG else None))
    elif cmd == "numerics":
        for formula, got, true, margin in rounding():
            print(f"heisenberg-4q {formula}: verifier {got:.12e}, 40 digits {true:.12e}, apart {abs(got - true):.1e}, "
                  f"margin {margin:.1e}")
        for n, eps in ((6, 1e-3), (6, 1e-6), (8, 1e-3), (8, 1e-6)):
            print(f"phase search, {n} qubits, epsilon {eps:g}: at most {phase_search_excess(n, eps):.1e} from the true error")
        for eps, cap in ((1e-3, 400_000), (1e-6, 400_000), (1e-6, 80_000)):
            print("epsilon {:g}, {:,} gates: largest margin {:.2e}, room {:.1e}".format(eps, cap, *fast_path_room(eps, cap)))
    elif cmd == "ancillas":
        for name, ancillas, parity in (("heisenberg-4q", 0, False), ("heisenberg-4q", 1, False), ("heisenberg-4q", 2, False),
                                       ("heisenberg-4q", 2, True), ("hubbard-6q", 0, False), ("hubbard-6q", 1, False),
                                       ("hubbard-6q", 2, False), ("heisenberg-8q-f1", 0, False),
                                       ("heisenberg-8q-f1", 2, False), ("heisenberg-8q-f1", 4, True)):
            r = with_ancillas(name, ancillas, parity)
            print(f"{name}, {ancillas} ancillas{', parity copies' if parity else ''}: passed {r['passed']}, R "
                  f"{r['resources']['rotation_count']:,}, D {r['resources']['rotation_depth']:,}", flush=True)
    elif cmd == "blocks":
        for formula in ("S4", "BM6", "M8"):
            steps, rows = repeated(rest[0], formula, groupings(rest[0])[0])
            print(f"{rest[0]} {formula} {steps} steps: " + ", ".join(
                f"{k} blocks {e:.2e} ({e / (k * rows[0][1]):.2f} of linear)" for k, e in rows), flush=True)
    elif cmd == "compilers":
        for formula in ("S4", "BM6"):
            for epsilon in (1e-3, 1e-6):
                f = Exact(member(rest[0], epsilon), groupings(rest[0])[0])
                steps = f.steps(formula, epsilon)
                own = figures(circuit(member(rest[0]), formula, groupings(rest[0])[0], steps))
                print(f"{rest[0]} {formula} {steps} steps, epsilon {epsilon:g}: this file R {own['rotation_count']}, D "
                      f"{own['rotation_depth']}, 2q {own['two_qubit_count']}; error {f.error(formula, steps):.6e}")
                for c in rest[1:] or ("qiskit", "tket", "pyzx"):
                    r = compiled(rest[0], c, formula, steps, epsilon)
                    x = r.get("resources", {})
                    print(f"  {c}: passed {r['passed']}, R {x.get('rotation_count')}, D {x.get('rotation_depth')}, 2q "
                          f"{x.get('two_qubit_count')}, error {r.get('error', {}).get('achieved_error')} {r['reason'] or ''}",
                          flush=True)
    elif cmd == "orders":
        f = Exact(member(rest[0]), groupings(rest[0])[0])
        for k in FORMULAS:
            print(k, FORMULAS[k][0], round(f.order(k), 2), sum(FORMULAS[k][1]))
    print(f"{time.perf_counter() - t0:.0f} s")
