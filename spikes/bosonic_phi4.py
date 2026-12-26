"""Would a small lattice phi^4 task rank split-operator and diagonal-phase methods?

    python spikes/bosonic_phi4.py census [<name> ...]                  terms, spectrum, t by the spectral rule
    python spikes/bosonic_phi4.py steps <name> [--time T]              fewest steps of each formula, exact rotations
    python spikes/bosonic_phi4.py pauli <name> --order 2|4 [--time T] [--grouping v-first|v-last] [--paired]
    python spikes/bosonic_phi4.py split <name> --variant plain|fold|lean|paired [--formula S2] [--time T]
                                                [--limit E] [--out gates.json]
    python spikes/bosonic_phi4.py merged --limit E tune --name P1 ...  spikes/bosonic_task.py with an error limit of E epsilon

A name is a key of MODELS: `phi4-2x4` and `phi4-3x3` follow the digitization of Hariprakash et al.
(arXiv:2312.11637, Section IV) with the parameters of its numerical study, m = 1 and lambda = 32; `issue-2x4` and
`issue-3x3` are the digitization issue 308 quotes, m = lambda = 1 with a field spacing of sqrt(2 pi / N); `P1` and `P2`
are the instances of spikes/bosonic_task.py, the paper's grid with m = lambda = 1 and the momentum spacing as printed.

The model, with a = 1, on an open chain of sites that each hold N = 2^nq field values:

    H = sum_i [pi_i^2 / 2 + (m^2 / 2) phi_i^2 + (lambda / 4!) phi_i^4] + sum_links (phi_i - phi_j)^2 / 2

phi = d_phi (j - (N - 1)/2) for j = 0, ..., N - 1 is diagonal, and pi = FT diag(d_pi (k - (N - 1)/2)) FT^-1 with
d_pi = 2 pi / (N d_phi) unless a model says otherwise, and the symmetric Fourier transform FT_jk = exp(2 pi i j (k - (N - 1)/2) / N) / sqrt(N) of
Klco and Savage (arXiv:1808.10378). Site i is on qubits i nq, ..., i nq + nq - 1, most significant bit first.

`pauli` tunes a Suzuki formula over commuting groups of the Pauli strings of H, as spikes/v03_candidates.py does,
or with `--paired` the same formula with equal rotations paired, so that pairing can be told from the transform.
`split` tunes a split-operator formula: the potential as Z-string rotations, and each kinetic exponential as a
Fourier transform, one ZZ rotation per pair of qubits of a site, and the transform back. Its variants:

    plain    the textbook transform, every controlled phase three rotations, one gridsynth word per rotation
    fold     the plain circuit after research/kit/phases.py has merged the phases of each parity
    lean     the same cancellations made by hand, with the rotations of different sites in one layer
    paired   lean, with equal rotations of a layer paired into one parity-controlled gate (spikes/paired_rotations.py)

Every circuit is tuned by baselines.tune_suzuki and checked by verify/verify.py on a task that exists only in memory,
with the gate cap of the current tasks and no dense-op cap, so that dense ops can be compared with whichever cap is
calibrated. The figures are in fieldnotes/2026-12-25-bosonic-phi4-pilot.md. `census` and `steps` take seconds,
a tuning from one to ten minutes.
"""

import argparse
import itertools
import json
import math
import pathlib
import sys
import time
from unittest import mock

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("verify", "baselines", "spikes", "research")]
import baselines  # noqa: E402
import paired_rotations  # noqa: E402
import v03_candidates as v03  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402
from kit import formulas, phases  # noqa: E402

EPSILON = 1e-3
# The dense-op caps fieldnotes/2026-12-23-v03-hamiltonian-candidates.md compares with, without ancillas.
REFERENCE_CAP = {8: 8000, 9: 5800, 10: 5800}
VARIANTS = ("plain", "fold", "lean", "paired")


def paper_spacing(nq):
    """d_phi = 2 phi_max / (N - 1) with phi_max = N sqrt(2 pi / (2N + 1)), as arXiv:2312.11637 chooses."""
    n = 1 << nq
    return 2.0 * n * math.sqrt(2.0 * math.pi / (2 * n + 1)) / (n - 1)


def issue_spacing(nq):
    return math.sqrt(2.0 * math.pi / (1 << nq))


def unitary_momentum_spacing(nq, d_phi):
    """d_pi = 2 pi / (N d_phi): the spacing for which exp(i phi pi) / sqrt(N) is the unitary transform."""
    return 2.0 * math.pi / ((1 << nq) * d_phi)


def printed_momentum_spacing(nq, d_phi):
    """d_pi = 2 pi_max / (N - 1) with pi_max = pi / d_phi, as arXiv:2312.11637 prints it and spikes/bosonic_task.py takes it."""
    return 2.0 * math.pi / (((1 << nq) - 1) * d_phi)


# name: (sites, qubits a site, m, lambda, field spacing[, momentum spacing]); the momentum spacing is the unitary one
# unless given.
MODELS = {
    # P1 and P2 of fieldnotes/2026-12-25-bosonic-task-pilot.md, as spikes/bosonic_task.py builds them.
    "P1": (2, 4, 1.0, 1.0, paper_spacing(4), printed_momentum_spacing(4, paper_spacing(4))),
    "P2": (3, 3, 1.0, 1.0, paper_spacing(3), printed_momentum_spacing(3, paper_spacing(3))),
    "phi4-2x4": (2, 4, 1.0, 32.0, paper_spacing(4)),
    "phi4-3x3": (3, 3, 1.0, 32.0, paper_spacing(3)),
    "issue-2x4": (2, 4, 1.0, 1.0, issue_spacing(4)),
    "issue-3x3": (3, 3, 1.0, 1.0, issue_spacing(3)),
    # Ten qubits, for term counts and step counts only: no circuit of these was tuned.
    "phi4-2x5": (2, 5, 1.0, 32.0, paper_spacing(5)),
    "issue-2x5": (2, 5, 1.0, 1.0, issue_spacing(5)),
    # Small ones, for the tests.
    "phi4-1x3": (1, 3, 1.0, 32.0, paper_spacing(3)),
    "phi4-2x2": (2, 2, 1.0, 32.0, paper_spacing(2)),
}


def parameters(name):
    """(sites, qubits a site, m, lambda, field spacing, momentum spacing) of a model."""
    sites, nq, m, lam, d_phi, *rest = MODELS[name]
    return sites, nq, m, lam, d_phi, rest[0] if rest else unitary_momentum_spacing(nq, d_phi)


# --- one site ---

def field_values(nq, d_phi):
    n = 1 << nq
    return d_phi * (np.arange(n) - (n - 1) / 2)


def momentum_values(nq, d_pi):
    n = 1 << nq
    return d_pi * (np.arange(n) - (n - 1) / 2)


def fourier(nq):
    """The symmetric Fourier transform: field index j in rows, momentum index k in columns."""
    n = 1 << nq
    j, k = np.arange(n)[:, None], np.arange(n)[None, :] - (n - 1) / 2
    return np.exp(2j * math.pi * j * k / n) / math.sqrt(n)


def kinetic_matrix(nq, d_pi):
    """pi^2 / 2 of one site in the field basis. It is real and symmetric."""
    ft = fourier(nq)
    k = (ft * (0.5 * momentum_values(nq, d_pi) ** 2)) @ ft.conj().T
    assert np.abs(k.imag).max() < 1e-12
    return k.real


def pauli_decomposition(matrix, tol=1e-12):
    """[(string, coefficient)] of a real symmetric matrix, by traces. Meant for one site."""
    nq = matrix.shape[0].bit_length() - 1
    out = []
    for letters in itertools.product("IXYZ", repeat=nq):
        p = "".join(letters)
        c = np.trace(hamiltonian_matrix(nq, [(p, 1.0)]) @ matrix) / matrix.shape[0]
        assert abs(c.imag) < tol
        if abs(c.real) > tol:
            out.append((p, float(c.real)))
    return out


# --- sums of Z strings, as {tuple of qubits: coefficient} ---

def z_times(a, b):
    out = {}
    for (p, x), (q, y) in itertools.product(a.items(), b.items()):
        key = tuple(sorted(set(p) ^ set(q)))
        out[key] = out.get(key, 0.0) + x * y
    return out


def z_sum(*parts):
    out = {}
    for scale, poly in parts:
        for key, x in poly.items():
            out[key] = out.get(key, 0.0) + scale * x
    return out


def field(site, nq, d_phi):
    """phi of a site: qubit b of the site holds the bit of weight 2^(nq - 1 - b), and Z = 1 - 2 bit."""
    return {(site * nq + b,): -0.5 * d_phi * 2.0 ** (nq - 1 - b) for b in range(nq)}


def potential(sites, nq, m, lam, d_phi):
    """The part of H that is diagonal in the field basis, as {qubits: coefficient}, identity dropped."""
    phi = [field(s, nq, d_phi) for s in range(sites)]
    square = [z_times(x, x) for x in phi]
    parts = []
    for s in range(sites):
        links = (s > 0) + (s < sites - 1)
        parts += [(0.5 * m * m + 0.5 * links, square[s]), (lam / 24.0, z_times(square[s], square[s]))]
    parts += [(-1.0, z_times(phi[s], phi[s + 1])) for s in range(sites - 1)]
    return {key: c for key, c in z_sum(*parts).items() if key and abs(c) > 1e-12}


def groups(name, grouping="v-first"):
    """Commuting groups of the Pauli strings of H: the potential as one group, and the kinetic strings greedily.

    "v-first" puts the potential outermost in a symmetric formula, where it merges across steps, and "v-last" at
    the centre, where it is applied once a step.
    """
    sites, nq, m, lam, d_phi, d_pi = parameters(name)
    n = sites * nq
    diagonal = [(v03.pauli(n, {q: "Z" for q in key}), c) for key, c in potential(sites, nq, m, lam, d_phi).items()]
    site = [(p, c) for p, c in pauli_decomposition(kinetic_matrix(nq, d_pi)) if set(p) != {"I"}]
    kinetic = [("I" * (s * nq) + p + "I" * (n - (s + 1) * nq), c) for s in range(sites) for p, c in site]
    kinetic = baselines.commuting_groups(kinetic)
    if grouping == "v-first":
        return [diagonal, *kinetic]
    if grouping == "v-last":
        return [*kinetic, diagonal]
    raise ValueError(f"unknown grouping {grouping}")


def model(name, t=None, grouping="v-first"):
    """(task, groups). t follows the spectral rule unless given."""
    parts = groups(name, grouping)
    terms = [term for g in parts for term in g]
    n = len(terms[0][0])
    w = np.linalg.eigvalsh(hamiltonian_matrix(n, terms))
    spread = float(w[-1] - w[0])
    if t is None:
        t = float(f"{math.pi / spread:.2g}")
    task = {"id": f"pilot.{name}", "track": "lattice-evolution", "role": "pilot", "system_qubits": n,
            "target_qubits": n, "controlled": False, "max_ancillas": 12 - n, "max_gates": v03.MAX_GATES,
            "max_dense_ops": 10 ** 9, "t": t, "epsilon": EPSILON, "terms": [[p, c] for p, c in terms],
            "spread": spread, "gap": float(w[1] - w[0])}
    return task, parts


def ladder(qubits):
    return [["CNOT", a, b] for a, b in zip(qubits, qubits[1:])]


# --- the Pauli-gadget formula with equal rotations paired ---

def pauli_paired_circuit(task, parts, synth, *, order, steps, precision=None, submission_id="pilot"):
    """The Suzuki formula of v03_candidates.build over the same groups, with equal rotations of a layer paired.

    Each group is cut into layers of disjoint strings, the strings of equal size first so that they meet in a
    layer: the kinetic strings of two sites, and the mirrored strings of a link.
    """
    n = task["target_qubits"]
    kept = [[(p, c) for p, c in g if set(p) != {"I"}] for g in parts]
    layers = [baselines.disjoint_layers(sorted(g, key=lambda term: (-round(abs(term[1]), 9), term[0]))) for g in kept]
    gates = []
    for k, dt in baselines.suzuki_schedule(len(kept), task["t"], steps, order):
        for layer in layers[k]:
            frame, rotations = [], []
            for p, c in layer:
                qubits = [q for q, ch in enumerate(p) if ch != "I"]
                frame += [g for q in qubits for g in baselines._basis_in(p[q], q)] + ladder(qubits)
                rotations.append((qubits[-1], 2.0 * c * dt))
            gates += frame + paired_rotations.rotation_layer(rotations, synth, precision) + baselines._inverse(frame)
    gates = baselines.peephole_circuit(n, gates)
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]
    return {"submission_id": submission_id, "task_id": task["id"], "n_qubits": n, "gates": gates}


def tune_pauli_paired(task, parts, order, log=print, synth=None):
    def circuit(task, synth, *, order, grouping, ancillas=None, steps, precision=None, submission_id="pilot"):
        return pauli_paired_circuit(task, parts, synth, order=order, steps=steps, precision=precision,
                                    submission_id=submission_id)

    with mock.patch.object(baselines, "suzuki_circuit", circuit):
        return baselines.tune_suzuki(task, synth or baselines.GridSynth(), order, "paired", log=log)


# --- the split-operator circuit ---
#
# A circuit is first a list of gates and of layers ("L", [(qubit, angle), ...]) of Rz(angle) = exp(-i angle Z / 2)
# on distinct qubits. A layer becomes exact RZ gates, gridsynth words, or paired words.

def controlled_phase(a, c, theta):
    """diag(1, 1, 1, e^(i theta)) as three rotations, up to a global phase."""
    return [("L", [(a, theta / 2), (c, theta / 2)]), ["CNOT", a, c], ("L", [(c, -theta / 2)]), ["CNOT", a, c]]


def qft_angle(b, c):
    return 2.0 * math.pi / 2 ** (c - b + 1)


def shift_angle(nq, b):
    """Rz angle on qubit b of a site for diag_j exp(-i pi (N - 1) j / N), which makes the transform symmetric."""
    n = 1 << nq
    return -math.pi * (n - 1) * 2 ** (nq - 1 - b) / n


def momentum_zz(d_pi, a, b):
    """The coefficient of Z_a Z_b in pi^2 / 2, in the basis the transform without swaps leaves: qubit b has weight 2^b."""
    return 0.25 * d_pi * d_pi * 2.0 ** (a + b)


def kinetic_plain(sites, nq, d_pi, tau):
    """exp(-i tau sum_i pi_i^2 / 2), site by site, with the textbook transform."""
    out = []
    for o in range(0, sites * nq, nq):
        out.append(("L", [(o + b, -shift_angle(nq, b)) for b in range(nq)]))
        for b in range(nq):
            out.append(["H", o + b])
            for c in range(b + 1, nq):
                out += controlled_phase(o + b, o + c, -qft_angle(b, c))
        for a, b in itertools.combinations(range(nq), 2):
            out += [["CNOT", o + a, o + b], ("L", [(o + b, 2.0 * momentum_zz(d_pi, a, b) * tau)]),
                    ["CNOT", o + a, o + b]]
        for b in reversed(range(nq)):
            for c in reversed(range(b + 1, nq)):
                out += controlled_phase(o + b, o + c, qft_angle(b, c))
            out.append(["H", o + b])
        out.append(("L", [(o + b, shift_angle(nq, b)) for b in range(nq)]))
    return out


def edge_angles(sites, nq):
    """The single-qubit phases of the plain kinetic block that do not cancel inside it, as (qubit, angle) at its start.

    The block ends with their inverses. They commute with the potential, so between two kinetic blocks they cancel,
    and a whole circuit keeps one layer at its start and one at its end.
    """
    return [(o + c, -shift_angle(nq, c) - sum(qft_angle(b, c) / 2 for b in range(c)))
            for o in range(0, sites * nq, nq) for c in range(nq)]


def kinetic_lean(sites, nq, d_pi, tau):
    """The kinetic block without its edge phases, every site at once: only the ZZ part of each controlled phase."""
    offsets = range(0, sites * nq, nq)

    def zz(a, b, angle):
        return [*(["CNOT", o + a, o + b] for o in offsets), ("L", [(o + b, angle) for o in offsets]),
                *(["CNOT", o + a, o + b] for o in offsets)]

    out = []
    for b in range(nq):
        out += [["H", o + b] for o in offsets]
        for c in range(b + 1, nq):
            out += zz(b, c, qft_angle(b, c) / 2)
    for a, b in itertools.combinations(range(nq), 2):
        out += zz(a, b, 2.0 * momentum_zz(d_pi, a, b) * tau)
    for b in reversed(range(nq)):
        for c in reversed(range(b + 1, nq)):
            out += zz(b, c, -qft_angle(b, c) / 2)
        out += [["H", o + b] for o in offsets]
    return out


def potential_plain(v, tau):
    """exp(-i tau V), one Z string after another."""
    out = []
    for key, c in v.items():
        out += ladder(key) + [("L", [(key[-1], 2.0 * c * tau)])] + ladder(key)[::-1]
    return out


def potential_layers(v):
    """The Z strings in layers of disjoint supports, equal sizes first so that they meet in a layer."""
    order = sorted(v.items(), key=lambda item: (-round(abs(item[1]), 9), item[0]))
    layers = []
    for key, c in order:
        for support, layer in layers:
            if not support & set(key):
                support.update(key)
                layer.append((key, c))
                break
        else:
            layers.append((set(key), [(key, c)]))
    return [layer for _, layer in layers]


def potential_lean(v, tau):
    out = []
    for layer in potential_layers(v):
        cnots = [g for key, _ in layer for g in ladder(key)]
        out += cnots + [("L", [(key[-1], 2.0 * c * tau) for key, c in layer])] + cnots[::-1]
    return out


def flatten(items, layer):
    out = []
    for item in items:
        out += layer(item[1]) if item[0] == "L" else [item]
    return out


def exact_layer(rotations):
    return [["RZ", q, angle] for q, angle in rotations if abs(math.remainder(angle, 4 * math.pi)) > 1e-15]


def split_circuit(task, name, synth, *, formula="S2", steps, variant="plain", precision=None, submission_id="pilot"):
    """A product formula over (potential, kinetic term), the kinetic exponentials through a Fourier transform.

    `formula` is a name of research/kit/formulas.py: its first group, the potential, is outermost. With
    baselines.ExactRz the rotations stay exact, which gives the formula's own error.
    """
    sites, nq, m, lam, d_phi, d_pi = parameters(name)
    n = sites * nq
    v = potential(sites, nq, m, lam, d_phi)
    lean = variant in ("lean", "paired")
    items = [("L", edge_angles(sites, nq))] if lean else []
    for k, dt in formulas.schedule(2, task["t"], steps, formula):
        if k == 0:
            items += potential_lean(v, dt) if lean else potential_plain(v, dt)
        else:
            items += kinetic_lean(sites, nq, d_pi, dt) if lean else kinetic_plain(sites, nq, d_pi, dt)
    if lean:
        items.append(("L", [(q, -angle) for q, angle in edge_angles(sites, nq)]))
    circuit = {"submission_id": submission_id, "task_id": task["id"], "n_qubits": n}
    if isinstance(synth, baselines.ExactRz) or variant == "fold":
        circuit["gates"] = flatten(items, exact_layer)
        if variant == "fold":
            circuit = phases.fold(circuit)
        if isinstance(synth, baselines.ExactRz):
            return circuit
        return phases.synthesize(circuit, synth, precision)
    if variant == "paired":
        def layer(rotations):
            return paired_rotations.rotation_layer(rotations, synth, precision)
    else:
        def layer(rotations):
            return [[g, q] for q, angle in rotations for g in synth.synthesize_rz(angle, precision)]
    circuit["gates"] = baselines.peephole_circuit(n, flatten(items, layer))
    return circuit


def rotation_count(circuit):
    """Rotations of an exact circuit that are not Clifford+T gates themselves."""
    return sum(g[0] == "RZ" and abs(math.remainder(g[2], math.pi / 4)) > 1e-12 for g in circuit["gates"])


def exact_error(task, circuit):
    gates = [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in circuit["gates"]]
    return baselines._unitary_error(task["target_qubits"], gates, verify.target_unitary(task))


def tune_split(task, name, formula, variant, limit=None, log=print, synth=None):
    """baselines.tune_suzuki with the circuits of split_circuit. `limit` is the largest error allowed, over epsilon."""
    def circuit(task, synth, *, order, grouping, ancillas=None, steps, precision=None, submission_id="pilot"):
        return split_circuit(task, name, synth, formula=order, steps=steps, variant=grouping, precision=precision,
                             submission_id=submission_id)

    with mock.patch.object(baselines, "suzuki_circuit", circuit), \
            mock.patch.object(baselines, "MAX_ERROR_OVER_EPSILON", limit or baselines.MAX_ERROR_OVER_EPSILON):
        return baselines.tune_suzuki(task, synth or baselines.GridSynth(), formula, variant, log=log)


# --- commands ---

def census(name):
    task, parts = model(name)
    sites, nq, m, lam, d_phi, d_pi = parameters(name)
    terms = [term for g in parts for term in g]
    diagonal = sum(set(p) <= {"I", "Z"} for p, _ in terms)
    lambda1 = sum(abs(c) for _, c in terms)
    phi = field_values(nq, d_phi)
    print(f"{name}: n={task['system_qubits']} m={m:g} lambda={lam:g} d_phi={d_phi:.4f} phi_max={phi[-1]:.4f} "
          f"pi_max={momentum_values(nq, d_pi)[-1]:.4f}")
    print(f"  terms={len(terms)} (diagonal {diagonal}, kinetic {len(terms) - diagonal}) groups={len(parts)} "
          f"largest |c|={max(abs(c) for _, c in terms):.4g} lambda1={lambda1:.5g}")
    print(f"  spread={task['spread']:.5g} pi/spread={math.pi / task['spread']:.4g} t={task['t']:g} "
          f"lambda1*t={lambda1 * task['t']:.3g} lowest gap={task['gap']:.4g}")


def least_steps(error, limit, most=64):
    for steps in range(1, most + 1):
        e = error(steps)
        if e <= limit:
            return steps, e
    return None, None


def steps(name, t):
    """The fewest steps whose error with exact rotations is within 0.98 epsilon, and the rotations of that circuit."""
    limit = baselines.MAX_ERROR_OVER_EPSILON * EPSILON
    for grouping in ("v-first", "v-last"):
        task, parts = model(name, t, grouping)
        for order in (2, 4):
            r, e = least_steps(lambda s: v03.formula_error(task, parts, order, s), limit)
            synth = v03.Placeholder()
            if r is not None:
                v03.build(task, synth, groups=parts, order=order, steps=r)
            print(f"{name} t={task['t']:g} pauli {grouping} S{order}: steps={r} error/eps="
                  f"{'-' if e is None else f'{e / EPSILON:.3f}'} rotations={len(synth.angles)}", flush=True)
    task, _ = model(name, t)
    for formula in ("S2", "S4", "O4", "BM4"):
        def error(s):
            return exact_error(task, split_circuit(task, name, baselines.ExactRz(), formula=formula, steps=s,
                                                   variant="lean"))
        r, e = least_steps(error, limit)
        line = f"{name} t={task['t']:g} split {formula}: steps={r} error/eps={'-' if e is None else f'{e / EPSILON:.3f}'}"
        if r is not None:
            counts = {v: rotation_count(split_circuit(task, name, baselines.ExactRz(), formula=formula, steps=r,
                                                      variant=v)) for v in ("plain", "fold", "lean")}
            line += " rotations " + " ".join(f"{v}={c}" for v, c in counts.items())
        print(line, flush=True)


def report(label, task, best, start):
    if best is None:
        print(f"  RESULT {label}: nothing passes under the gate cap", flush=True)
        return None
    circuit, receipt, r, precision = best
    res, n = receipt["resources"], task["system_qubits"]
    print(f"  RESULT {label} t={task['t']:g} steps={r} precision={precision:.3e} ancillas={res['ancillas']} "
          f"T={res['t_count']} Tdepth={res['t_depth']} gates={res['total_gates']} "
          f"error={receipt['error']['achieved_error']:.4e} dense={receipt['dense_ops']} "
          f"(reference cap {REFERENCE_CAP.get(n, '-')}) passed={receipt['passed']} ({time.time() - start:.0f} s)",
          flush=True)
    return circuit


def merged(argv):
    """spikes/bosonic_task.py with its headroom replaced: `merged --limit E [--min-steps N] <its own arguments>`.

    With --min-steps the tuner does not search step counts below N. Use the fewest steps that pass with exact
    rotations (`steps`): below them no precision passes, and the search there is only time.
    """
    import bosonic_task
    assert argv[0] == "--limit"
    bosonic_task.HEADROOM = float(argv[1])
    argv = argv[2:]
    if argv[0] == "--min-steps":
        least, argv = int(argv[1]), argv[2:]
        quick, tune = bosonic_task.quick, bosonic_task.tune

        def tune_from(task, U, build, **kwargs):
            return tune(task, U, lambda steps, precision: build(steps, precision) if steps >= least else None, **kwargs)

        bosonic_task.quick = lambda task, circ: None if circ is None else quick(task, circ)
        bosonic_task.tune = tune_from
    sys.argv = ["bosonic_task.py", *argv]
    bosonic_task.main()


def merged_one(argv):
    """One circuit of spikes/bosonic_task.py, not tuned, verified: `one --steps N --precision P --formula F --time T
    [--merge] [--layer L] [--ancillas A]`, on P1."""
    import bosonic_task as bt
    parser = argparse.ArgumentParser()
    parser.add_argument("--steps", type=int, required=True)
    parser.add_argument("--precision", type=float, required=True)
    parser.add_argument("--formula", default="S2")
    parser.add_argument("--time", type=float, required=True)
    parser.add_argument("--merge", action="store_true")
    parser.add_argument("--layer", default="plain", choices=sorted(bt.LAYERS))
    parser.add_argument("--ancillas", type=int, default=0)
    parser.add_argument("--name", default="P1")
    a = parser.parse_args(argv)
    task, _, _ = bt.make_task(a.name, t=a.time)
    task["max_dense_ops"] = REFERENCE_CAP[task["target_qubits"]]
    circ = bt.split_operator_circuit(task, a.name, baselines.GridSynth(), formula=a.formula, steps=a.steps,
                                     precision=a.precision, merge=a.merge, layer=bt.LAYERS[a.layer], ancillas=a.ancillas)
    res = bt.verify_receipt(task, bt.verify.target_unitary(task), circ)
    r = res.get("resources", {})
    print(f"  ONE {a.name} split {a.formula} {'merged' if a.merge else 'plain'} {a.layer} t={a.time:g} steps={a.steps} "
          f"precision={a.precision:.3e} ancillas={r.get('ancillas')} T={r.get('t_count')} Tdepth={r.get('t_depth')} "
          f"gates={r.get('total_gates')} error={res.get('error', {}).get('achieved_error')} dense={res.get('dense_ops')} "
          f"passed={res['passed']} {res.get('reason', '')}")


def main():
    if sys.argv[1:2] == ["merged"]:
        return merged(sys.argv[2:])
    if sys.argv[1:2] == ["one"]:
        return merged_one(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=("census", "steps", "pauli", "split"))
    parser.add_argument("names", nargs="*", metavar="name")
    parser.add_argument("--time", type=float, help="the evolution time, instead of the spectral rule's")
    parser.add_argument("--order", type=int, choices=(2, 4), default=2)
    parser.add_argument("--grouping", choices=("v-first", "v-last"), default="v-first")
    parser.add_argument("--formula", default="S2", choices=("S2", "S4", "O4", "BM4"))
    parser.add_argument("--variant", choices=VARIANTS, default="plain")
    parser.add_argument("--paired", action="store_true", help="for pauli: pair the equal rotations of a layer")
    parser.add_argument("--limit", type=float, help="the largest error allowed, over epsilon (default 0.98)")
    parser.add_argument("--out", help="write the gate list of the tuned circuit here, as JSON")
    args = parser.parse_args()
    for name in args.names or ("phi4-2x4", "phi4-3x3", "issue-2x4", "issue-3x3"):
        start = time.time()
        if args.command == "census":
            census(name)
            continue
        if args.command == "steps":
            steps(name, args.time)
            continue

        def log(s):
            print(s, flush=True)
        if args.command == "pauli":
            task, parts = model(name, args.time, args.grouping)
            label = f"{name} pauli {args.grouping} S{args.order}{' paired' if args.paired else ''}"
            print(label + ":", flush=True)
            with mock.patch.object(baselines, "MAX_ERROR_OVER_EPSILON", args.limit or baselines.MAX_ERROR_OVER_EPSILON):
                best = (tune_pauli_paired if args.paired else v03.tune)(task, parts, args.order, log=log)
        else:
            task, _ = model(name, args.time)
            label = f"{name} split {args.variant} {args.formula}"
            print(label + ":", flush=True)
            best = tune_split(task, name, args.formula, args.variant, limit=args.limit, log=log)
        circuit = report(label, task, best, start)
        if args.out and circuit is not None:
            pathlib.Path(args.out).write_text(json.dumps(circuit["gates"]))


if __name__ == "__main__":
    main()
