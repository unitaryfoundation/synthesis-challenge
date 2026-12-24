"""Is stretched N2 on 10 qubits a good task? How its baselines were chosen, and what lies beyond them.

    python spikes/n2_task.py select [lih] [h4]            the formula's rule, chosen on molecules that are not the task
    python spikes/n2_task.py rates                        the same rules on N2, for comparison
    python spikes/n2_task.py layers                       parallel layers of each group with 0, 1 and 2 ancillas
    python spikes/n2_task.py fit <out.json>               fewer steps, with the angles fitted to N2 (a minute)
    python spikes/n2_task.py build <fit.json|general> <single|pair|triple|quad> <ancillas> <precision>
                                                          one circuit, through the verifier (minutes)

BeH2 also served for `select`. It is not in the suite: `select <file.json>` takes any {"n", "t", "terms"}, which
spikes/molecular_candidates.py can write with PySCF.

`fit` frees one angle for each application of a group and each size of coefficient in it, so equal terms stay equal and
can still share rotations. It uses the task's exact unitary, so a circuit built from it is instance_specific.

The four layouts of `build`:
  single  one gridsynth word for each rotation
  pair    two equal rotations as one parity-controlled gate, no ancilla needed for it
  triple  Hamming-weight phasing (arXiv:1902.10673): three equal rotations become two through a full adder on a clean ancilla
  quad    the same for three of four equal rotations. The sum bit and the fourth are then equal, and are paired
Ancillas hold parities for `single` and `pair`, and carries for `triple` and `quad`.
"""

import json
import math
import pathlib
import random
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("verify", "baselines", "spikes")]
import baselines as b  # noqa: E402
import group_circuits as gc  # noqa: E402
import molecular_candidates as mc  # noqa: E402
import verify  # noqa: E402

TASK = "molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3"
LIMIT = b.MAX_ERROR_OVER_EPSILON * 1e-3


def hamiltonian(name):
    """(n, t, terms without the identity) of the task, of a committed molecule or of a file."""
    committed = {"h4": ("h4_chain_sto3g_jw", 0.62), "lih": ("lih_sto3g_fc_2e4o_jw", 0.63),
                 "n2": ("n2_stretched_sto3g_6e6o_jw_tapered", 0.64)}
    if name in committed:
        model, t = committed[name]
        d = json.loads((ROOT / "suite" / "hamiltonians" / f"{model}.json").read_text())
        n, terms = d["num_qubits"], d["terms"]
    else:
        d = json.loads(pathlib.Path(name).read_text())
        n, t, terms = d["n"], d["t"], d["terms"]
    return n, t, [(p, float(c)) for p, c in terms if set(p) != {"I"}]


def shortest_arc_error(phases):
    ph = np.sort(phases)
    return 2 * math.sin((2 * math.pi - np.diff(np.r_[ph, ph[0] + 2 * math.pi]).max()) / 4)


def merged(sequence):
    out = []
    for g, x in sequence:
        if out and out[-1][0] == g:
            out[-1][1] += x
        else:
            out.append([g, x])
    return out


class Exact:
    """The exact error of any sequence of group exponentials, one symmetry block at a time."""

    def __init__(self, n, t, terms, groups):
        self.blocks = []
        for states in mc.invariant_blocks(n, terms):
            w, V = np.linalg.eigh(mc.matrix_on(n, terms, states))
            self.blocks.append(((V * np.exp(-1j * w * t)) @ V.conj().T,
                                [np.linalg.eigh(mc.matrix_on(n, g, states)) for g in groups]))

    def error(self, step, repeat=1):
        phases = []
        for U, eig in self.blocks:
            known, A = {}, np.eye(len(U), dtype=complex)
            for g, x in step:
                key = (g, round(x, 13))
                if key not in known:
                    w, V = eig[g]
                    known[key] = (V * np.exp(-1j * w * x)) @ V.conj().T
                A = known[key] @ A
            phases.extend(np.angle(np.linalg.eigvals(U.conj().T @ np.linalg.matrix_power(A, repeat))))
        return shortest_arc_error(phases)


# --- the rule ---

def estimate(rotations, error):
    """T-count of `rotations` gridsynth words that share what the formula leaves of the limit, or None."""
    if error >= 0.97e-3:
        return None
    precision = math.sqrt(LIMIT ** 2 - error ** 2) / (1.2 * math.sqrt(rotations))
    return round(rotations * (3 * math.log2(1 / precision) + 1))


def rules(name, greedy=(False, True), thresholds=(0, 0.03, 0.1), middles=("light", "heavy"), rates=(1, 2, 3, 4)):
    """{rule: (estimated T-count, steps, rotations, error)} for each grouping, threshold of small terms, group in the
    middle of a step, and number of steps of the large terms for each one of the small terms."""
    n, t, terms = hamiltonian(name)
    top, out = max(abs(c) for _, c in terms), {}
    for in_order in greedy:
        split = b.commuting_groups if in_order else gc.sorted_groups
        for threshold in thresholds:
            large = split([x for x in terms if abs(x[1]) > threshold * top])
            small = split([x for x in terms if abs(x[1]) <= threshold * top])
            if threshold and not small:
                continue
            exact = Exact(n, t, terms, large + small)
            for middle in middles:
                order = sorted(range(len(large)), key=lambda k: math.fsum(abs(c) for _, c in large[k]),
                               reverse=middle == "light")
                tail = [len(large) + k for k in range(len(small))]
                for rate in rates if small else (1,):
                    best = None
                    for steps in range(1, 10):
                        inner = [(g, t / steps / rate / 2) for g in order + order[::-1]] * rate
                        half = len(inner) // 2
                        step = merged(inner[:half] + [(g, t / steps / 2) for g in tail + tail[::-1]] + inner[half:])
                        e = exact.error(step, steps)
                        rotations = sum(len((large + small)[g]) for g, _ in merged(step * steps))
                        cost = estimate(rotations, e)
                        if cost and (best is None or cost < best[0]):
                            best = (cost, steps, rotations, float(f"{e:.3g}"))
                        elif cost:
                            break
                    out["file order" if in_order else "by size", threshold, middle, rate] = best
    return out


def select(names):
    tables = {name: rules(name) for name in names}
    best = {name: min(v[0] for v in t.values() if v) for name, t in tables.items()}
    shared = [k for k in set.intersection(*(set(t) for t in tables.values())) if all(t[k] for t in tables.values())]
    score = {k: sum(math.log(tables[m][k][0] / best[m]) for m in names) / len(names) for k in shared}
    for k in sorted(shared, key=score.get)[:8]:
        print(f"{100 * (math.exp(score[k]) - 1):5.1f}% above the best on average: grouping {k[0]}, small below {k[1]}, "
              f"{k[2]} group in the middle, rate {k[3]}: " + ", ".join(f"{m} {tables[m][k]}" for m in names))


# --- sharing rotations ---

TRIPLE, QUAD = "triple", "quad"


def _independent(members):
    basis = []
    for z, _ in members:
        v = gc._reduce(z, basis)
        if not v:
            return False
        basis.append(v)
    return True


def units(terms, kind):
    """Equal terms in independent sets of three or four, and what is left as pairs (quad) or single rotations."""
    size, out, rest = {TRIPLE: 3, QUAD: 4}[kind], [], []
    classes = {}
    for z, c in terms:
        classes.setdefault(round(abs(c), 12), []).append((z, c))
    for same in classes.values():
        while len(same) >= size:
            chosen = []
            for x in same:
                if len(chosen) < size and _independent([*chosen, x]):
                    chosen.append(x)
            if len(chosen) < size:
                break
            out.append((kind, chosen))
            same = [x for x in same if x not in chosen]
        rest += same
    return out + gc.units(rest, kind == QUAD)


class SharedGroup(gc.Group):
    """A group whose equal rotations share through full adders. Every string of a layer has a qubit of its own."""

    def __init__(self, terms, n, kind, trials=100):
        self.n = n
        self.frame, images = gc.diagonalise([p for p, _ in terms])
        base, best = [(z, s * c) for (z, s), (_, c) in zip(images, terms)], None
        for seed in range(trials):
            order = list(base)
            if seed:
                random.Random(seed).shuffle(order)
            layers = gc._fill(units(order, kind), 0)
            sharing = sum(k == kind for layer in layers for k, _ in layer)
            if best is None or (-sharing, len(layers)) < best[0]:
                best = (-sharing, len(layers)), layers
        self.layers = []
        for layer in best[1]:
            wires, places, _ = gc._assign(layer, n)
            places = iter(places)
            self.layers.append((gc._linear(wires, n), [], [(k, [(next(places), c) for _, c in m]) for k, m in layer]))

    def gates(self, scale, single, pair, ancillas):
        out = list(self.frame)
        for linear, _, slots in self.layers:
            out += linear
            turn = 0
            for kind, members in slots:
                turns = [(q, 2.0 * c * scale) for q, c in members]
                if kind == gc.SINGLE:
                    out += single(turns[0][1], turns[0][0])
                elif kind == gc.PAIR:
                    out += pair(turns)
                else:
                    k = ancillas[turn % len(ancillas)]
                    turn += 1
                    x = turns[0][1]
                    adder = [["X", q] for q, a in turns[:3] if a * x < 0] + b._full_adder(*(q for q, _ in turns[:3]), k)
                    s = turns[2][0]
                    out += adder + (pair([(s, x), turns[3]]) if kind == QUAD else single(x, s))
                    out += single(x, k, 2) + b._inverse(adder)
            out += linear[::-1]
        return out + b._inverse(self.frame)


# --- circuits ---

def classes(group):
    """The terms of a group by size of coefficient: {size: indices}."""
    out = {}
    for i, (_, c) in enumerate(group):
        out.setdefault(round(abs(c), 9), []).append(i)
    return out


def general():
    """The baselines' own formula, 2 steps, in the form `fit` returns."""
    _, t, terms = hamiltonian("n2")
    groups, schedule = gc.two_rate_schedule(terms, t, 2)
    return {"steps": 2, "schedule": schedule, "scales": [[x] * len(classes(groups[g])) for g, x in schedule]}


def circuit(plan, kind, ancillas, precision, synth=None):
    n, t, terms = hamiltonian("n2")
    groups, _ = gc.two_rate_schedule(terms, t, plan["steps"])
    synth, words, extra = synth or b.GridSynth(), {}, list(range(n, n + ancillas))
    exact = isinstance(synth, b.ExactRz)
    layouts = [SharedGroup(g, n, kind) if kind in (TRIPLE, QUAD) else gc.Group(g, n, pairing=kind == gc.PAIR, ancillas=ancillas)
               for g in groups]
    gates = []
    for (g, _), scales in zip(plan["schedule"], plan["scales"]):
        scale = dict(zip(classes(groups[g]), scales))

        def angle(a):  # the layout passes twice the coefficient, whose size names its angle
            return a * scale[round(abs(a) / 2, 9)]

        def single(a, q, multiple=1):
            return [[x, q] for x in synth.synthesize_rz(multiple * angle(a), precision)]

        def word(axis):
            if axis not in words:
                words[axis] = b._axis_word(axis, synth, precision)
            return words[axis]

        def pair(turns):
            if exact:
                return [x for q, a in turns for x in single(a, q)]
            return gc.parity_controlled([(q, angle(a)) for q, a in turns], word, b._inverse_word)
        shared = (extra,) if kind in (TRIPLE, QUAD) else ()
        gates += layouts[g].gates(1.0, single, pair, *shared)
    gates = b.peephole_circuit(n + ancillas, gates)
    return {"submission_id": "spike", "task_id": TASK, "n_qubits": n + ancillas,
            "gates": [["RZ", x[1], x[0][1]] if isinstance(x[0], tuple) else x for x in gates]}


def layers():
    n, t, terms = hamiltonian("n2")
    for g in gc.two_rate_schedule(terms, t, 2)[0]:
        found = {(p, a): len(gc.Group(g, n, pairing=p, ancillas=a).layers) for p in (False, True) for a in (0, 1, 2)}
        sizes = sorted((len(v) for v in classes(g).values()), reverse=True)
        print(f"{len(g):3d} terms, equal ones {sizes}: layers of single rotations {[found[False, a] for a in (0, 1, 2)]}, "
              f"of pairs {[found[True, a] for a in (0, 1, 2)]}")


# --- fitted angles ---

def mirrored(groups, t):
    """Two steps of the two large groups. The small groups are swept once, forwards on one side of the middle and
    backwards on the other, so the whole is symmetric and they cost one application in all, split in two halves."""
    small = range(2, len(groups))
    return ([[0, t / 4], [1, t / 2]] + [[g, t / 2] for g in small] + [[0, t / 2]] + [[g, t / 2] for g in reversed(small)]
            + [[1, t / 2], [0, t / 4]])


def fit(seconds=60, log=print):
    """Gauss-Newton on the generator of U^dag V, over one angle for each application of a group and size of coefficient."""
    n, t, terms = hamiltonian("n2")
    groups, _ = gc.two_rate_schedule(terms, t, 1)
    schedule = mirrored(groups, t)
    kinds = [list(classes(g).values()) for g in groups]
    start, blocks, rng = time.perf_counter(), [], np.random.default_rng(1)
    for states in mc.invariant_blocks(n, terms):
        w, V = np.linalg.eigh(mc.matrix_on(n, terms, states))
        parts = []
        for g, ks in zip(groups, kinds):
            _, W = np.linalg.eigh(sum(rng.normal() * mc.matrix_on(n, [(p, 1.0)], states) for p, _ in g))
            parts.append((W, np.array([np.einsum("ij,ij->j", W.conj(), mc.matrix_on(n, [g[i] for i in k], states) @ W).real
                                       for k in ks])))
        blocks.append(((V * np.exp(-1j * w * t)) @ V.conj().T, parts))
    ends = np.cumsum([0, *(len(kinds[g]) for g, _ in schedule)])
    theta = np.concatenate([[x] * len(kinds[g]) for g, x in schedule])

    def evaluate(theta, slope):
        phases, N, rhs = [], np.zeros((len(theta),) * 2), np.zeros(len(theta))
        trace, total, size = np.zeros(len(theta)), 0.0, 0
        for U, parts in blocks:
            A, J = np.eye(len(U), dtype=complex), []
            for j, (g, _) in enumerate(schedule):
                W, d = parts[g]
                M = W.conj().T @ A
                if slope:  # what each angle generates, pulled back to the start of the circuit
                    J += [(M.conj().T * row) @ M for row in d]
                A = W @ (np.exp(-1j * (theta[ends[j]:ends[j + 1]] @ d))[:, None] * M)
            w, Q = np.linalg.eig(U.conj().T @ A)
            phases.extend(np.angle(w))
            if slope:
                K = (Q * np.angle(w)) @ np.linalg.inv(Q)
                K = (K + K.conj().T) / 2
                flat = np.array([np.r_[x.real.ravel(), x.imag.ravel()] for x in J], dtype=np.float32)
                N += flat @ flat.T
                rhs += flat @ np.r_[K.real.ravel(), K.imag.ravel()].astype(np.float32)
                trace += [np.trace(x).real for x in J]
                total, size = total + np.trace(K).real, size + len(U)
        if not slope:
            return shortest_arc_error(phases), None, None
        # A shift of every eigenphase is a global phase, so it is projected out.
        return shortest_arc_error(phases), N - np.outer(trace, trace) / size, rhs - trace * total / size

    damping, first = 1e-3, None
    while True:
        e, N, rhs = evaluate(theta, True)
        first = first or e
        for _ in range(4):
            trial = theta + np.linalg.solve(N + damping * np.diag(np.diag(N)) + 1e-9 * np.eye(len(theta)), rhs)
            new = evaluate(trial, False)[0]
            if new < e:
                break
            damping *= 10
        else:
            break
        theta, damping = trial, damping / 5
        log(f"  error {new:.3e}", flush=True)
        if new > 0.99 * e or time.perf_counter() - start > seconds:
            break
    error = min(e, new)
    rotations = sum(len(groups[g]) for g, _ in schedule)
    log(f"{rotations} rotations, {len(theta)} free angles: error {first:.3e} -> {error:.3e}", flush=True)
    return {"steps": 1, "schedule": schedule, "error": error,
            "scales": [theta[ends[j]:ends[j + 1]].tolist() for j in range(len(schedule))]}


def report(plan, kind, ancillas, precision):
    task, _ = verify.load_task(TASK)
    c = circuit(plan, kind, ancillas, precision)
    dense = verify.count_dense_ops(c["n_qubits"], [(g[0], tuple(g[1:])) for g in c["gates"]])
    r = verify.verify_circuit(c, task=task)
    if "error" not in r:
        return print(f"{kind} {ancillas} ancillas: {r['reason']}, {dense} dense ops")
    x = r["resources"]
    print(f"{kind} {ancillas} ancillas, precision {precision:.3e}: {'passed' if r['passed'] else 'FAILED'}, error "
          f"{r['error']['achieved_error']:.3e}, T-count {x['t_count']}, T-depth {x['t_depth']}, {dense} dense ops, "
          f"{x['total_gates']} gates", flush=True)


def main(argv):
    command, *args = argv or [""]
    if command == "select":
        select(args or ["lih", "h4"])
    elif command == "rates":
        for k, v in sorted(rules("n2").items(), key=lambda kv: kv[1][0] if kv[1] else math.inf)[:8]:
            print(k, v)
    elif command == "layers":
        layers()
    elif command == "fit":
        pathlib.Path(args[0]).write_text(json.dumps(fit()) + "\n")
    elif command == "build":
        plan = general() if args[0] == "general" else json.loads(pathlib.Path(args[0]).read_text())
        report(plan, args[1], int(args[2]), float(args[3]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
