"""Chain-family product formulas with equal rotations paired into one parity-controlled gate.

    python spikes/paired_rotations.py tune <family> <member> [...]    steps and precision, printed as RECIPE lines
    python spikes/paired_rotations.py build <family> <out> <recipe>   one gate list per member, from RECIPE lines
    python spikes/paired_rotations.py select                          the formula, on Hamiltonians outside the suite

The rule. Within a layer of rotations on distinct qubits, two rotations Rz(a) and Rz(+-a) of equal size
are one rotation by 2a controlled on the parity of the two qubits, since Z1 + Z2 vanishes on odd parity and
Z1 - Z2 on even parity. A parity-controlled e^{-iaZ} is V, CZ, V^dag, CNOT with V^dag Z V an axis in the
XY plane. V only has to get an axis right, so it needs about 2 log2(1/delta) T gates (baselines/axis_words.py)
and the pair about 4 log2(1/delta), where two rotations need about 6 log2(1/delta). No ancilla is used.
Which rotations are paired depends only on their angles, in qubit order.

On the Hubbard chain the rule meets the hopping terms after they are diagonalised, where each spin bond
is Rz(a) and Rz(-a), and the on-site layer, where all angles are equal. On the Heisenberg chain it meets
the ZZ parities and the mean field; exchange and field difference of a bond already share one
parity-controlled gate (the bond blocks of baselines/baselines.py).

The formula is Ostmeyer's fourth-order splitting O4 (arXiv:2211.02691). `select` picks it on three disordered
chains with fresh fields and three Hubbard chains with other U, none of them a task: it needs the fewest
rotations in total at epsilon = 1e-3. The number of steps and one precision per member come from the tuner
of baselines/baselines.py.
"""

import json
import math
import pathlib
import sys
from unittest import mock

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "verify"), str(ROOT / "baselines"), str(ROOT / "spikes")]
import baselines as b  # noqa: E402
import high_precision as hp  # noqa: E402
import verify  # noqa: E402

FORMULA = "O4"
GROUPING = {"heisenberg_chain": b.BOND_BLOCKS, "hubbard_chain": "even-odd-hopping"}


def rotation_layer(rotations, synth, precision):
    """Rz on distinct qubits, given as (qubit, angle), with rotations of equal size paired."""
    def rz(angle, q):
        return [[g, q] for g in synth.synthesize_rz(angle, precision)]

    if isinstance(synth, b.ExactRz):  # the formula's own error: pairing changes no operator
        return [g for q, angle in rotations for g in rz(angle, q)]
    sizes = {}
    for q, angle in rotations:
        sizes.setdefault(round(abs(math.remainder(angle, 2 * math.pi)), 12), []).append((q, angle))
    out = []
    for members in sizes.values():
        for (p, a), (q, c) in zip(members[::2], members[1::2]):
            if abs(math.remainder(a, math.pi / 4)) < 1e-12:  # already a short exact word
                out += rz(a, p) + rz(c, q)
                continue
            v = b._axis_word((math.cos(a), -math.sin(a), 0.0), synth, precision)
            even = [["X", q]] if a * c > 0 else []  # equal signs act on even parity, opposite signs on odd
            out += [["CNOT", p, q], *even, *([g, p] for g in v), ["CZ", q, p],
                    *([g, p] for g in b._inverse_word(v)), ["CNOT", q, p], *even, ["CNOT", p, q]]
        if len(members) % 2:
            out += rz(members[-1][1], members[-1][0])
    return out


def _hopping_layer(group, dt, synth, precision):
    """baselines._hopping_layer with its rotations paired: one CZ removes the Z of both spins of a bond."""
    frame, rotations, coefficient = [], [], {}
    for p, c in group:
        coefficient[next(i for i, ch in enumerate(p) if ch != "I")] = c
    for a in sorted(q for q in coefficient if q % 2 == 0):
        frame.append(["CZ", a + 1, a + 2])
        for q in (a, a + 1):
            x = 2.0 * coefficient[q] * dt
            frame += [["CNOT", q, q + 2], ["H", q], ["CNOT", q, q + 2]]
            rotations += [(q, x), (q + 2, -x)]
    return frame + rotation_layer(sorted(rotations), synth, precision) + b._inverse(frame)


def _diagonal_layer(group, dt, synth, precision):
    frame, rotations = [], []
    for p, c in group:
        support = [q for q, ch in enumerate(p) if ch != "I"]
        if len(support) == 2:
            frame.append(["CNOT", *support])
        rotations.append((support[-1], 2.0 * c * dt))
    return frame + rotation_layer(rotations, synth, precision) + b._inverse(frame)


def _finish(task, gates, submission_id):
    n = task["target_qubits"]
    gates = b.peephole_circuit(n, gates)
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]
    return {"submission_id": submission_id, "task_id": task["id"], "n_qubits": n, "gates": gates}


def _hubbard(task, synth, order, steps, precision):
    once = hp.conserved(task)
    done = {p for p, _ in once}
    groups = b.split_terms([(p, float(c)) for p, c in task["terms"] if set(p) != {"I"} and p not in done],
                           "even-odd-hopping")
    count = [len(g) for g in groups]
    groups.insert(1, groups.pop(count.index(min(count))))  # the middle group is applied most often
    gates = _diagonal_layer(once, float(task["t"]), synth, precision) if once else []
    for k, dt in hp.schedule(len(groups), float(task["t"]), steps, order):
        diagonal = all(set(p) <= {"I", "Z"} for p, _ in groups[k])
        gates += (_diagonal_layer if diagonal else _hopping_layer)(groups[k], dt, synth, precision)
    return gates


def _heisenberg(task, synth, order, steps, precision):
    """baselines.build_bond_block_circuit, with the ZZ rotations of a layer taken together."""
    xy, zz, h = b.heisenberg_chain_terms(task)
    n, t = task["target_qubits"], float(task["t"])
    mean = math.fsum(h) / n
    diff = [math.fsum(h[:q + 1]) - (q + 1) * mean for q in range(n - 1)]
    words = {}

    def word(axis):
        if axis not in words:
            words[axis] = b._axis_word(axis, synth, precision)
        return words[axis]

    gates = rotation_layer([(q, 2.0 * mean * t) for q in range(n)], synth, precision)
    for k, dt in hp.schedule(2, t, steps, order):
        bonds = range(1 - k, n - 1, 2)
        gates += [["CNOT", q, q + 1] for q in bonds]
        gates += rotation_layer([(q + 1, 2.0 * zz[q] * dt) for q in bonds], synth, precision)
        for q in bonds:
            # The block without its ZZ rotation, and without its opening CNOT, which is above.
            gates += b._bond_block(q, xy[q] * dt, 0.0, diff[q] * dt, word, lambda angle, p: [])[1:]
    return gates


def circuit(task, synth, *, order, grouping, steps, precision=None, ancillas=None, submission_id="paired"):
    """The interface of baselines.suzuki_circuit, so that baselines.tune_suzuki can tune it."""
    build = _heisenberg if grouping == b.BOND_BLOCKS else _hubbard
    return _finish(task, build(task, synth, order, steps, precision), submission_id)


def _family(family_id):
    return verify.load_family(verify.load_suite(), family_id)


def tune(family_id, labels, formula=FORMULA):
    family = _family(family_id)
    for m in family["members"]:
        if labels and m["label"] not in labels:
            continue
        with mock.patch.object(b, "suzuki_circuit", circuit):
            best = b.tune_suzuki(m["task"], b.GridSynth(), formula, GROUPING[family["model"]], log=lambda s: None)
        if best is None:
            print(m["label"], "no passing circuit within the caps", flush=True)
            continue
        _, r, steps, precision = best
        print("RECIPE", json.dumps({"member": m["label"], "formula": formula, "steps": steps, "precision": precision,
                                    "t_count": r["resources"]["t_count"], "t_depth": r["resources"]["t_depth"]}),
              flush=True)


def build(family_id, out, recipe_files):
    family = _family(family_id)
    recipes = {}
    for path in recipe_files:
        for line in pathlib.Path(path).read_text().splitlines():
            if line.startswith("RECIPE "):
                rec = json.loads(line[len("RECIPE "):])
                recipes[rec["member"]] = rec
    pathlib.Path(out).mkdir(parents=True, exist_ok=True)
    for m in family["members"]:
        rec = recipes[m["label"]]
        c = circuit(m["task"], b.GridSynth(), order=rec["formula"], grouping=GROUPING[family["model"]],
                    steps=rec["steps"], precision=rec["precision"])
        (pathlib.Path(out) / f"{m['label']}.json").write_text(json.dumps(c["gates"]))


def _heldout():
    """(label, task, grouping): three Heisenberg chains with fresh fields, three Hubbard chains with other U."""
    heisenberg, _ = verify.load_task(hp.MEMBERS["heisenberg-8q-f1"])
    hubbard, _ = verify.load_task(hp.MEMBERS["hubbard-8q"])
    for seed in (1, 2, 3):
        h = np.random.default_rng(seed).uniform(-1, 1, 8)
        fields = {"I" * q + "Z" + "I" * (7 - q): float(round(h[q], 6)) for q in range(8)}
        terms = [[p, fields.get(p, c)] for p, c in heisenberg["terms"]]
        yield f"heisenberg-seed{seed}", {**heisenberg, "terms": terms}, b.BOND_BLOCKS
    for scale in (0.5, 1.5, 2.0):
        terms = [[p, c * scale if set(p) <= {"I", "Z"} else c] for p, c in hubbard["terms"]]
        yield f"hubbard-U-times-{scale}", {**hubbard, "terms": terms}, "even-odd-hopping"


def select():
    total = {}
    for label, task, grouping in _heldout():
        exact, row = hp.Exact(task, grouping), []
        for name in ("S4", "O4", "BM4", "S6", "Y6", "BM6"):
            steps = exact.steps(name, task["epsilon"])
            count = hp.figures(hp.circuit(task, name, grouping, steps))["rotation_count"]
            total[name] = total.get(name, 0) + count
            row.append(f"{name} {count} ({steps} steps)")
        print(label, *row, sep="  ", flush=True)
    print("total", total)


def main(argv):
    if argv[:1] == ["select"]:
        select()
    elif argv[:1] == ["tune"]:
        tune(argv[1], argv[2:])
    elif argv[:1] == ["build"]:
        build(argv[1], argv[2], argv[3:])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
