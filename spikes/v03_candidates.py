"""Which of a 2D lattice, the Schwinger chain and SYK would make v0.3 tasks?

    python spikes/v03_candidates.py census [<name> ...]     terms, spectrum, t and rotations per step
    python spikes/v03_candidates.py step <name> ...         one second-order step: dense ops, gates, T, error
    python spikes/v03_candidates.py estimate <name> ...     fewest steps, and figures estimated at that count
    python spikes/v03_candidates.py tune <name> ...         tuned second- and fourth-order circuits
        [--order 2|4] [--mode plain|parity|share] [--ancillas N]

A name is one of the keys of MODELS. Each model is built here and nowhere else:
no task, cap or baseline is added. Circuits are tuned and checked by
baselines.tune_suzuki and verify/verify.py, on a task that exists only in
memory, with the gate cap of the current tasks and no dense-op cap, so that the
dense ops can be reported against whichever cap is calibrated. The figures are
in fieldnotes/2026-12-23-v03-hamiltonian-candidates.md.

`census` and `step` take seconds up to 8 qubits and minutes at 10. `tune` takes
minutes per formula at 6 qubits and up to half an hour at 9 and 10.
"""

import argparse
import itertools
import math
import pathlib
import sys
import time
from unittest import mock

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "verify"), str(ROOT / "baselines")]
import baselines  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402

EPSILON = 1e-3
MAX_GATES = 400_000  # of every current task
# The calibrated dense-op caps of the open families, by qubits and then ancillas. Nothing is calibrated at 9 qubits.
REFERENCE_CAPS = {6: (20000, 20000, 20000), 8: (8000, 8000, 8000), 9: (5800, 2300, 1100), 10: (5800, 2300, 1100)}
FIELD_SEED = [2018, 9, 1]


def pauli(n, letters):
    """A Pauli string from {qubit: letter}."""
    return "".join(letters.get(q, "I") for q in range(n))


def merged(terms):
    out = {}
    for p, c in terms:
        out[p] = out.get(p, 0.0) + c
    return [(p, c) for p, c in out.items() if abs(c) > 1e-12]


# --- lattices ---

def grid_bonds(rows, cols):
    """The bonds of an open grid, row-major, in up to four colours of disjoint bonds."""
    colours = [[], [], [], []]
    for r in range(rows):
        for c in range(cols):
            if c + 1 < cols:
                colours[c % 2].append((r * cols + c, r * cols + c + 1))
            if r + 1 < rows:
                colours[2 + r % 2].append((r * cols + c, (r + 1) * cols + c))
    return [x for x in colours if x]


def heisenberg_grid(rows, cols):
    """The disordered Heisenberg model of the chain task, on an open grid."""
    n = rows * cols
    field = [round(float(h), 6) for h in np.random.default_rng(FIELD_SEED).uniform(-1, 1, n)]
    groups = [[(pauli(n, {a: g, b: g}), 1.0) for a, b in bonds for g in "XYZ"] for bonds in grid_bonds(rows, cols)]
    return groups + [[(pauli(n, {q: "Z"}), field[q]) for q in range(n)]]


def tv_grid(rows, cols, hop=1.0, v=2.0):
    """Spinless fermions, -hop (c_a^dag c_b + h.c.) + v (n_a - 1/2)(n_b - 1/2), Jordan-Wigner, row-major."""
    n = rows * cols
    groups, diagonal = [], []
    for bonds in grid_bonds(rows, cols):
        group = []
        for a, b in bonds:
            string = {q: "Z" for q in range(a + 1, b)}
            group += [(pauli(n, {a: g, b: g, **string}), -0.5 * hop) for g in "XY"]
            diagonal.append((pauli(n, {a: "Z", b: "Z"}), 0.25 * v))
        groups.append(group)
    return groups + [diagonal]


def fermi_hubbard_grid(rows, cols, hop=1.0, u=2.0):
    """Spinful Hubbard with qubits (site, up), (site, down) interleaved, as in suite/generate/build_suite.py."""
    n = 2 * rows * cols
    groups = []
    for bonds in grid_bonds(rows, cols):
        group = []
        for i, j in bonds:
            for spin in (0, 1):
                a, b = 2 * i + spin, 2 * j + spin
                string = {q: "Z" for q in range(a + 1, b)}
                group += [(pauli(n, {a: g, b: g, **string}), -0.5 * hop) for g in "XY"]
        groups.append(group)
    onsite = []
    for i in range(rows * cols):
        up, down = 2 * i, 2 * i + 1
        onsite += [("I" * n, u / 4), (pauli(n, {up: "Z"}), -u / 4), (pauli(n, {down: "Z"}), -u / 4),
                   (pauli(n, {up: "Z", down: "Z"}), u / 4)]
    return groups + [merged(onsite)]


def taper(terms, symmetry, eigenvalue):
    """Restrict to the sector `symmetry` = `eigenvalue`, a product of Z's on those qubits, and drop one of them.

    CNOTs from the others onto the last qubit p of the product turn it into Z_p.
    Every term commutes with it, so is I or Z on p afterwards, and Z_p becomes
    the eigenvalue.
    """
    *others, p = symmetry
    out = []
    for string, c in terms:
        x = [int(ch in "XY") for ch in string]
        z = [int(ch in "YZ") for ch in string]
        before = sum(a & b for a, b in zip(x, z))
        for q in others:  # CNOT(q, p): X_q -> X_q X_p, Z_p -> Z_q Z_p
            x[p] ^= x[q]
            z[q] ^= z[p]
        # P = i^(x.z) X^x Z^z, and a CNOT keeps that order, so only the power of i changes.
        phase = (1j) ** ((before - sum(a & b for a, b in zip(x, z))) % 4)
        assert x[p] == 0 and abs(phase.imag) < 1e-12, f"{string} does not commute with the symmetry"
        c *= phase.real * (eigenvalue if z[p] else 1)
        out.append(("".join("IXZY"[x[q] + 2 * z[q]] for q in range(len(string)) if q != p), c))
    return merged(out)


def tapered_hubbard(rows, cols):
    """Half filling and Sz = 0 up to one electron: both spin parities are fixed, so two qubits go."""
    groups = fermi_hubbard_grid(rows, cols)
    sites = rows * cols
    up_count = (sites + 1) // 2
    down_count = sites // 2
    for spin, count in ((1, down_count), (0, up_count)):  # down first, so the up qubits keep their places
        symmetry = [2 * i + spin for i in range(sites)]
        groups = [taper(g, symmetry, (-1) ** count) for g in groups]
    return groups


# --- Schwinger chain ---

def schwinger(n, x=1.0, mu=1.0):
    """Staggered Kogut-Susskind lattice QED in 1+1D, open ends, gauge fields eliminated by Gauss's law.

    H = x sum (s+_m s-_{m+1} + h.c.) + (mu/2) sum (-1)^m Z_m + sum_{m<n-1} L_m^2,
    L_m = (1/2) sum_{k<=m} (Z_k + (-1)^k), in units of a g^2 / 2 with x = 1/(a g)^2
    and mu = 2 sqrt(x) m/g. Here a g = 1 and m/g = 1/2, with no background field.
    """
    even, odd = ([(pauli(n, {m: g, m + 1: g}), x / 2) for m in range(start, n - 1, 2) for g in "XY"]
                 for start in (0, 1))
    diagonal = [(pauli(n, {m: "Z"}), mu / 2 * (-1) ** m) for m in range(n)]
    for m in range(n - 1):
        charge = sum((-1) ** k for k in range(m + 1))
        diagonal.append(("I" * n, (m + 1 + charge ** 2) / 4))
        diagonal += [(pauli(n, {k: "Z"}), charge / 2) for k in range(m + 1)]
        diagonal += [(pauli(n, {j: "Z", k: "Z"}), 0.5) for j, k in itertools.combinations(range(m + 1), 2)]
    return [even, odd, merged(diagonal)]


# --- SYK ---

def majorana(n, j):
    q, odd = divmod(j, 2)
    return "Z" * q + "XY"[odd] + "I" * (n - q - 1)


def pauli_product(a, b):
    """(phase, string) of the product of two Pauli strings."""
    phase, out = 1, []
    for x, y in zip(a, b):
        if "I" in (x, y):
            out.append(y if x == "I" else x)
        elif x == y:
            out.append("I")
        else:
            phase *= 1j if x + y in ("XY", "YZ", "ZX") else -1j
            out.append(next(ch for ch in "XYZ" if ch not in (x, y)))
    return phase, "".join(out)


def syk(n, per_majorana=None, binary=False, seed=1):
    """sum J_abcd chi_a chi_b chi_c chi_d on 2n Majoranas, {chi, chi} = 2 delta, <J^2> = 6 / N^3.

    With per_majorana = k, k N of the quartets are kept and <J^2> grows by the
    inverse of the fraction kept (the sparse model of arXiv:2008.02303). With
    `binary`, every coupling has the same magnitude and a random sign.
    """
    size = 2 * n
    rng = np.random.default_rng([seed, n])
    quartets = list(itertools.combinations(range(size), 4))
    keep = len(quartets) if per_majorana is None else per_majorana * size
    chosen = sorted(rng.choice(len(quartets), keep, replace=False).tolist())
    sigma = math.sqrt(6 / size ** 3 * len(quartets) / keep)
    values = sigma * (rng.choice([-1.0, 1.0], keep) if binary else rng.standard_normal(keep))
    terms = []
    for i, value in zip(chosen, values):
        phase, string = 1, "I" * n
        for j in quartets[i]:
            step, string = pauli_product(string, majorana(n, j))
            phase *= step
        terms.append((string, float(value * phase.real)))
    return baselines.commuting_groups(terms)


MODELS = {
    "heisenberg-2x2": lambda: heisenberg_grid(2, 2),
    "heisenberg-2x3": lambda: heisenberg_grid(2, 3),
    "heisenberg-2x4": lambda: heisenberg_grid(2, 4),
    "heisenberg-3x3": lambda: heisenberg_grid(3, 3),
    "tv-2x3": lambda: tv_grid(2, 3),
    "tv-2x4": lambda: tv_grid(2, 4),
    "tv-3x3": lambda: tv_grid(3, 3),
    "hubbard-2x3-tapered": lambda: tapered_hubbard(2, 3),
    "schwinger-6q": lambda: schwinger(6),
    "schwinger-8q": lambda: schwinger(8),
    "schwinger-10q": lambda: schwinger(10),
    "syk-8q": lambda: syk(8),
    "syk-10q": lambda: syk(10),
    **{f"syk-sparse-{n}q": (lambda n=n: syk(n, per_majorana=4)) for n in (6, 8, 10)},
    **{f"syk-binary-{n}q": (lambda n=n: syk(n, per_majorana=4, binary=True)) for n in (6, 8, 10)},
}


def spectrum(n, terms):
    return np.linalg.eigvalsh(hamiltonian_matrix(n, terms))


def model(name, t=None):
    """(task, groups). t follows the spectral rule unless given."""
    groups = [g for g in MODELS[name]() if g]
    terms = [term for g in groups for term in g]
    n = len(terms[0][0])
    spread = None
    if t is None:
        w = spectrum(n, terms)
        spread = float(w[-1] - w[0])
        t = float(f"{math.pi / spread:.2g}")
    task = {"id": f"pilot.{name}", "track": "lattice-evolution", "role": "pilot", "system_qubits": n,
            "target_qubits": n, "controlled": False, "max_ancillas": 12 - n, "max_gates": MAX_GATES,
            "max_dense_ops": 10 ** 9, "t": t, "epsilon": EPSILON, "terms": [[p, c] for p, c in terms],
            "spread": spread}
    return task, groups


# --- circuits ---

def hop_layer(group, dt, rz, ancillas):
    """The hopping terms c (X Z..Z X + Y Z..Z Y) of disjoint bonds, their rotations in parallel and shared.

    CNOT and H turn the two terms into Z_a and -Z_a Z_b times the string, which
    CNOTs put on a and b. Equal angles then share through one ancilla.
    """
    bonds = {}
    for p, c in group:
        ends = tuple(q for q, ch in enumerate(p) if ch in "XY")
        string = tuple(q for q, ch in enumerate(p) if ch == "Z")
        bonds.setdefault((ends, string), []).append(c)
    frame, rotations = [], []
    for ((a, b), string), cs in sorted(bonds.items()):
        assert len(cs) == 2 and cs[0] == cs[1], "a bond needs XX and YY with one coefficient"
        x = 2.0 * cs[0] * dt
        frame += [["CNOT", a, b], ["H", a], *(["CNOT", s, a] for s in string), ["CNOT", a, b]]
        rotations += [(a, x), (b, -x)]
    equal = len({abs(x) for _, x in rotations}) == 1
    return frame + baselines._equal_rotations(rotations, rz, ancillas if equal else ()) + baselines._inverse(frame)


def shared_layers(group, dt, rz, ancillas):
    """A group's rotations with equal angles shared through ancillas, or None where no rule applies.

    Diagonal groups share within equal |coefficient|, exchange bonds XX + YY + ZZ
    rotate the AND of their two qubits, and hopping bonds XX + YY go to hop_layer.
    """
    if all(set(p) <= {"I", "Z"} and p.count("Z") <= 2 for p, _ in group):
        classes = {}
        for p, c in group:
            classes.setdefault(abs(c), []).append((p, c))
        return [g for same in classes.values() for layer in baselines.disjoint_layers(same)
                for g in baselines._diagonal_layer(layer, dt, rz, ancillas)]
    bonds = {}
    for p, c in group:
        ends = tuple(q for q, ch in enumerate(p) if ch in "XY")
        bonds.setdefault(ends, []).append((p, c))
    exchange = all(p.count("I") == len(p) - 2 for p, _ in group)
    if exchange and any("Z" in p for p, _ in group):
        pairs = {}
        for p, c in group:
            pairs.setdefault(tuple(q for q, ch in enumerate(p) if ch != "I"), []).append((p, c))
        if all(sorted(ch for p, _ in x for ch in p if ch != "I") == list("XXYYZZ") and len({c for _, c in x}) == 1
               for x in pairs.values()):
            return baselines._bond_layer(group, dt, rz, ancillas)
        return None
    hopping = all(len(ends) == 2 and len(x) == 2 and x[0][1] == x[1][1]
                  and sorted(p[ends[0]] + p[ends[1]] for p, _ in x) == ["XX", "YY"]
                  and x[0][0].count("Z") == x[1][0].count("Z")
                  and [ch == "Z" for ch in x[0][0]] == [ch == "Z" for ch in x[1][0]]
                  for ends, x in bonds.items())
    if not hopping:
        return None
    return [g for layer in hop_classes(group) for g in hop_layer(layer, dt, rz, ancillas)]


def hop_classes(group):
    """The bonds of a group in layers whose supports, strings included, are disjoint."""
    layers = []
    bonds = {}
    for p, c in group:
        bonds.setdefault(tuple(q for q, ch in enumerate(p) if ch != "I"), []).append((p, c))
    for qubits, terms in sorted(bonds.items()):
        for layer in layers:
            if not layer[0] & set(qubits):
                layer[0].update(qubits)
                layer[1].extend(terms)
                break
        else:
            layers.append((set(qubits), list(terms)))
    return [terms for _, terms in layers]


def build(task, synth, *, groups, order, steps, mode="plain", ancillas=0, precision=None, submission_id="pilot"):
    """A Suzuki formula over the given groups.

    mode "plain" uses no ancillas; "parity" rotates qubit-wise-commuting terms in
    parallel on parity ancillas, which lowers T-depth; "share" shares equal
    angles through ancillas where shared_layers knows how, which lowers T-count.
    """
    n = task["target_qubits"]
    free = list(range(n, n + ancillas))
    once = {p for p, _ in baselines.conserved_single_qubit_terms(task)}
    identity = {p for g in groups for p, _ in g if set(p) == {"I"}}
    kept = [[(p, c) for p, c in g if p not in once | identity] for g in groups]
    kept = [g for g in kept if g]

    def rz(angle, q):
        return [[g, q] for g in synth.synthesize_rz(angle, precision)]

    gates = []
    for p, c in ((p, c) for g in groups for p, c in g if p in once):
        gates += baselines.pauli_gadget(p, 2.0 * c * task["t"], synth, precision)
    if mode == "parity":
        layers = [baselines.parity_chunks(g, ancillas) for g in kept]
    else:
        layers = [baselines.disjoint_layers(g) for g in kept]
    for k, dt in baselines.suzuki_schedule(len(kept), task["t"], steps, order):
        shared = shared_layers(kept[k], dt, rz, free) if mode == "share" else None
        if shared is not None:
            gates += shared
            continue
        for layer in layers[k]:
            if mode == "parity":
                gates += baselines.parity_chunk_gadget(layer, 2.0 * dt, synth, precision, free)
            else:
                for p, c in layer:
                    gates += baselines.pauli_gadget(p, 2.0 * c * dt, synth, precision, balanced_tree=True)
    gates = baselines.peephole_circuit(n + ancillas, gates)
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]
    return {"submission_id": submission_id, "task_id": task["id"], "n_qubits": n + ancillas, "gates": gates}


def tune(task, groups, order, mode="plain", ancillas=0, log=print, synth=None):
    """baselines.tune_suzuki with the circuits of `build`."""
    def circuit(task, synth, *, order, grouping, ancillas, steps, precision=None, submission_id="pilot"):
        return build(task, synth, groups=groups, order=order, steps=steps, mode=mode, ancillas=ancillas or 0,
                     precision=precision, submission_id=submission_id)

    # tune_suzuki takes the formula's own error from _shared_suzuki_circuit when there are ancillas.
    with mock.patch.object(baselines, "suzuki_circuit", circuit), \
            mock.patch.object(baselines, "_shared_suzuki_circuit", circuit):
        return baselines.tune_suzuki(task, synth or baselines.GridSynth(), order, mode, log=log,
                                     ancillas=ancillas or None)


# --- one step, counted without synthesising every angle ---

class Placeholder:
    """Stands in for gridsynth when only the layout is counted: one word with an H per rotation."""

    def __init__(self):
        self.angles = []

    def synthesize_rz(self, theta, precision=None):
        self.angles.append(theta)
        return ("T", "H", "T")


def layout(task, groups, order=2, steps=1, sample=40):
    """Figures of a formula without synthesising every angle: T and gate counts use the mean word of `sample` of them."""
    synth = Placeholder()
    circuit = build(task, synth, groups=groups, order=order, steps=steps)
    n = task["target_qubits"]
    gates = [(g[0], tuple(g[1:])) for g in circuit["gates"]]
    rotations = len(synth.angles)
    precision = EPSILON / math.sqrt(rotations)
    angles = np.random.default_rng(0).choice(synth.angles, min(sample, rotations), replace=False)
    gridsynth = baselines.GridSynth()
    words = [gridsynth.synthesize_rz(float(a), precision) for a in angles]
    t_word = float(np.mean([sum(g in ("T", "Tdg") for g in w) for w in words]))
    length = float(np.mean([len(w) for w in words]))
    return {"rotations": rotations, "dense_ops": verify.count_dense_ops(n, gates),
            "t_count": round(rotations * t_word), "gates": round(len(gates) + rotations * (length - 3)),
            "precision": precision}


def formula_error(task, groups, order, steps):
    """The formula's own error: exact rotations, applied to the whole unitary without building a circuit."""
    n = task["target_qubits"]
    index = np.arange(1 << n)
    V = np.eye(1 << n, dtype=np.complex128)
    kept = [[(p, c) for p, c in g if set(p) != {"I"}] for g in groups]
    kept = [g for g in kept if g]
    actions = {}

    def action(p):
        """P V = phase[:, None] * V[index ^ flip]."""
        if p not in actions:
            flip = sum(1 << (n - 1 - q) for q, ch in enumerate(p) if ch in "XY")
            sign = sum(1 << (n - 1 - q) for q, ch in enumerate(p) if ch in "YZ")
            parity = np.array([bin(int(b) & sign).count("1") & 1 for b in index ^ flip])
            actions[p] = flip, (1j) ** p.count("Y") * (1 - 2 * parity)
        return actions[p]

    for k, dt in baselines.suzuki_schedule(len(kept), task["t"], steps, order):
        for p, c in kept[k]:
            flip, phase = action(p)
            V = math.cos(c * dt) * V - 1j * math.sin(c * dt) * phase[:, None] * V[index ^ flip]
    U = verify.target_unitary(task)
    ph = np.sort(np.angle(np.linalg.eigvals(U.conj().T @ V)))
    w = 2 * math.pi - float(np.max(np.diff(np.concatenate([ph, [ph[0] + 2 * math.pi]]))))
    return 2 * math.sin(w / 4)


def estimate(task, groups, order):
    """The fewest steps whose exact-rotation error leaves a tenth of epsilon to synthesis, and that circuit's figures."""
    for steps in range(1, baselines.MAX_STEPS * 2):
        error = formula_error(task, groups, order, steps)
        if error <= 0.9 * EPSILON:
            return {"steps": steps, "formula_error": error, **layout(task, groups, order, steps)}
    return None


def census(name):
    task, groups = model(name)
    terms = [term for g in groups for term in g]
    n = task["system_qubits"]
    synth = Placeholder()
    build(task, synth, groups=groups, order=2, steps=1)
    lambda1 = sum(abs(c) for p, c in terms if set(p) != {"I"})
    print(f"{name}: n={n} terms={sum(set(p) != {'I'} for p, _ in terms)} groups={len(groups)} "
          f"spread={task['spread']:.4g} t={task['t']:g} lambda1*t={lambda1 * task['t']:.3g} "
          f"rotations/S2-step={len(synth.angles)}")
    if name.startswith("schwinger"):  # the choice of a family's shared t
        H = hamiltonian_matrix(n, terms)
        neutral = [b for b in range(1 << n) if bin(b).count("1") == n // 2]
        w, inner = np.linalg.eigvalsh(H), np.linalg.eigvalsh(H[np.ix_(neutral, neutral)])
        line = f"  zero-charge spread={inner[-1] - inner[0]:.4g} t={math.pi / (inner[-1] - inner[0]):.2g}"
        for t in (0.034, 0.062):
            ph = np.sort(np.mod(-w * t, 2 * math.pi))
            gap = np.max(np.diff(np.concatenate([ph, [ph[0] + 2 * math.pi]])))
            line += f" | at t={t}: identity error {2 * math.sin((2 * math.pi - gap) / 4):.3f}, span {(w[-1] - w[0]) * t:.2f}"
        print(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=("census", "step", "estimate", "tune"))
    parser.add_argument("names", nargs="*", metavar="name")
    parser.add_argument("--order", type=int, choices=(2, 4))
    parser.add_argument("--mode", choices=("plain", "parity", "share"), default="plain")
    parser.add_argument("--ancillas", type=int, default=0)
    args = parser.parse_args()
    if bool(args.ancillas) != (args.mode != "plain"):
        parser.error("--ancillas goes with --mode parity or share")
    for name in args.names or MODELS:
        start = time.time()
        if args.command == "census":
            census(name)
            continue
        task, groups = model(name)
        if args.command == "step":
            r = layout(task, groups)
            error = formula_error(task, groups, 2, 1)
            print(f"{name}: t={task['t']:g} " + " ".join(f"{k}={v:.3g}" if k == "precision" else f"{k}={v}"
                                                      for k, v in r.items())
                  + f" S2-one-step-error/eps={error / EPSILON:.3g} ({time.time() - start:.0f} s)", flush=True)
            continue
        if args.command == "estimate":
            for order in (args.order,) if args.order else (2, 4):
                r = estimate(task, groups, order)
                print(f"{name} S{order}: " + ("no step count found" if r is None else
                      f"steps={r['steps']} rotations={r['rotations']} dense_ops={r['dense_ops']} T~{r['t_count']} "
                      f"gates~{r['gates']}") + f" ({time.time() - start:.0f} s)", flush=True)
            continue
        for order in (args.order,) if args.order else (2, 4):
            print(f"{name} S{order} {args.mode} a={args.ancillas}:", flush=True)
            best = tune(task, groups, order, args.mode, args.ancillas, log=lambda s: print(s, flush=True))
            if best is None:
                print("  nothing passes under the gate cap", flush=True)
                continue
            _, receipt, steps, _ = best
            res = receipt["resources"]
            print(f"  RESULT {name} S{order} {args.mode} a={args.ancillas} steps={steps} T={res['t_count']} "
                  f"Tdepth={res['t_depth']} gates={res['total_gates']} dense={receipt['dense_ops']} "
                  f"({time.time() - start:.0f} s)", flush=True)


if __name__ == "__main__":
    main()
