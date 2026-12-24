"""Longer evolution times on the two chains: which formula leads, at how many steps, and how firmly?

    python spikes/long_time.py sweep <case> [<case> ...] --out <file> [--seconds 55]   exact errors, resumable
    python spikes/long_time.py report <file> ...                                       criteria C1 to C3, every time
    python spikes/long_time.py tune <case> <time> <formula> <grouping> [<ancillas>] --out <file>   a verified circuit

A case is heisenberg-8q-f1, heisenberg-10q-s4 (s: a fresh field, not in the suite), hubbard-8q-u2 (U = 2) and so on.
`sweep` finds, for every formula, grouping and time, the fewest steps whose exact error is at most 0.98 epsilon, and
the errors around it. `report` turns them into T-counts with a model of the word lengths, equal rotations paired as in
paired_rotations.py. The criteria are those of fieldnotes/2026-12-24-v03-longer-time-pilot.md.
"""

import argparse
import json
import math
import pathlib
import sys
import time
from functools import lru_cache
from unittest import mock

import numpy as np
from scipy.sparse.csgraph import connected_components

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "verify"), str(ROOT / "baselines"), str(ROOT / "spikes")]
import baselines  # noqa: E402
import high_precision as hp  # noqa: E402
import paired_rotations as paired  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402

EPSILON, LIMIT = 1e-3, baselines.MAX_ERROR_OVER_EPSILON * 1e-3
RATIO = 1.1
START = {"heisenberg": 0.4, "hubbard": 0.97}
POINTS = 14  # 0.4 to 1.38 and 0.97 to 3.35
FORMULAS = tuple(hp.FORMULAS)
GROUPINGS = {"heisenberg": (baselines.BOND_BLOCKS, "pauli-type"),
             "hubbard": ("middle-even", "middle-odd", "middle-onsite", "free-fermion", "free-fermion-onsite-first")}


def times(model, points=None):
    return [START[model] * RATIO ** k for k in range(points or POINTS)]


def case_task(case, t=None):
    """The task of a case: the family member of that size, with another field or U, and another time."""
    model, size, kind = case.split("-")
    n, k = int(size[:-1]), int(kind[1:])
    task, _ = verify.load_task(hp.MEMBERS[f"heisenberg-{size}" + (f"-f{k if kind[0] == 'f' else 1}" if n > 6 else "")
                                          if model == "heisenberg" else f"hubbard-{size}"])
    terms = task["terms"]
    if kind[0] == "s":
        h = np.random.default_rng([241, n, k]).uniform(-1, 1, n)
        fields = {"I" * q + "Z" + "I" * (n - 1 - q): float(round(h[q], 6)) for q in range(n)}
        terms = [[p, fields.get(p, c)] for p, c in terms]
    if kind[0] == "u":
        terms = [[p, c * k / 2 if set(p) <= {"I", "Z"} else c] for p, c in terms]
    return {**task, "terms": terms, **({} if t is None else {"t": t})}


def groups_of(task, grouping):
    if grouping in (baselines.BOND_BLOCKS, "pauli-type"):
        return hp.split(task, grouping)
    done = {p for p, _ in hp.conserved(task)}
    even, odd, onsite = baselines.split_terms(
        [(p, float(c)) for p, c in task["terms"] if set(p) != {"I"} and p not in done], "even-odd-hopping")
    return {"middle-even": [odd, even, onsite], "middle-odd": [even, odd, onsite], "middle-onsite": [even, onsite, odd],
            "free-fermion": [even + odd, onsite], "free-fermion-onsite-first": [onsite, even + odd]}[grouping]


class Errors:
    """Exact errors at any time, with the matrices of each conserved sector diagonalised once."""

    def __init__(self, task, grouping):
        n = task["target_qubits"]
        self.count = len(groups_of(task, grouping))
        H = [hamiltonian_matrix(n, g).real for g in groups_of(task, grouping)]
        parts, label = connected_components(sum(np.abs(h) for h in H) > 1e-12, directed=False)
        self.sectors = []
        for s in range(parts):
            i = np.ix_(*[np.flatnonzero(label == s)] * 2)
            e, q = zip(*(np.linalg.eigh(h[i]) for h in H))
            w, v = np.linalg.eigh(sum(h[i] for h in H))
            self.sectors.append((e, q, {(a, b): q[a].T @ q[b] for a in range(len(q)) for b in range(len(q)) if a != b}, w, v))

    def error(self, formula, steps, t):
        seq = hp.schedule(self.count, t / steps, 1, formula)
        D = []
        for e, q, turn, w, v in self.sectors:
            k, x = seq[0]
            A = np.multiply(np.exp(-1j * x * e[k])[:, None], q[k].T, order="C")
            for j, x in seq[1:]:
                A = np.exp(-1j * x * e[j])[:, None] * (turn[j, k] @ A.view(float)).view(complex)
                k = j
            A = (q[k] @ A.view(float)).view(complex)
            D.append(((v * np.exp(1j * t * w)) @ v.T) @ np.linalg.matrix_power(A, steps))
        phase = np.exp(-1j * np.angle(sum(np.trace(d) for d in D)))
        size = max(np.abs(d * phase - np.eye(len(d))).sum(axis=1).max() for d in D)
        if size > 0.9:  # far from the identity: use the eigenphases themselves
            return hp.eigenphase_error([np.angle(np.linalg.eigvals(d)) for d in D])
        w = [np.arcsin(np.clip(np.linalg.eigvalsh(((d * phase).conj().T - d * phase) / 2j), -1, 1)) for d in D]
        return 2 * math.sin((max(x[-1] for x in w) - min(x[0] for x in w)) / 4)

    def least_steps(self, formula, t, guess):
        """(steps, {steps: error}): the fewest steps within the limit, from a guess and the formula's order."""
        order, seen, r = hp.FORMULAS[formula][0], {}, max(1, round(guess))
        while True:
            if r not in seen:
                seen[r] = self.error(formula, r, t)
            good, bad = [s for s in seen if seen[s] <= LIMIT], [s for s in seen if seen[s] > LIMIT]
            hi, lo = min(good, default=None), max(bad, default=0)
            if hi is not None and hi - lo <= 1:
                return hi, seen
            near = r * (seen[r] / LIMIT) ** (1 / order)
            r = math.ceil(near) if seen[r] > LIMIT else math.ceil(near) - 1
            r = max(r, lo + 1) if hi is None else min(max(r, lo + 1), hi - 1)
            r = min(r, 4 * lo) if hi is None and lo else r


def sweep(cases, out, seconds, only=None, points=POINTS):
    start, out = time.perf_counter(), pathlib.Path(out)
    done = {(r["case"], r["grouping"], r["formula"], r["k"]) for r in map(json.loads, out.read_text().splitlines())} \
        if out.exists() else set()
    for case in cases:
        model = case.split("-")[0]
        for grouping in only or GROUPINGS[model]:
            todo = [(f, k) for f in FORMULAS for k in range(points) if (case, grouping, f, k) not in done]
            if not todo:
                continue
            errors, guess = Errors(case_task(case), grouping), {}
            for f, k in todo:
                if time.perf_counter() - start > seconds:
                    print("time is up; run again to go on", flush=True)
                    return
                t = times(model, points)[k]
                r, seen = errors.least_steps(f, t, guess.get(f, 2) * RATIO ** (1 + 1 / hp.FORMULAS[f][0]))
                guess[f] = r
                with out.open("a") as fh:
                    fh.write(json.dumps({"case": case, "grouping": grouping, "formula": f, "k": k, "t": t, "steps": r,
                                         "errors": {str(s): e for s, e in sorted(seen.items())}}) + "\n")
    print("complete", flush=True)


# --- the cost model ---
#
# A rotation takes 3 L + 2.6 T gates and a word that only turns an axis 2 L - 1.2, with L = log2(1 / precision): means
# over random angles at precisions from 1e-4 to 1e-5. A layer is (axis words, rotations, exact T gates).

def _pairs(count):
    return np.array([2 * (count // 2), count % 2, 0])


def layer(model, n, grouping, group):
    """What one application of a group costs, with equal rotations paired."""
    if model == "heisenberg":
        if grouping == baselines.BOND_BLOCKS:
            bonds = (n - 1 + (group == 0)) // 2 if n % 2 else (n // 2 - 1 if group == 0 else n // 2)
            return np.array([2 * bonds, 0, 0]) + _pairs(bonds)
        return _pairs(n - 1) + np.array([0, n if group == 2 else 0, 0])
    sites = n // 2
    if grouping.startswith("free-fermion"):
        if (group == 1) == (grouping == "free-fermion"):
            return _pairs(sites)
        # The basis change, there and back: after two exact splitters per spin the reflection-odd and -even orbitals
        # are separate, and each block of m orbitals takes m (m - 1) / 2 Givens rotations of one pair each.
        even, odd = sites - sites // 2, sites // 2
        givens = 2 * (even * (even - 1) // 2 + odd * (odd - 1) // 2)
        return np.array([4 * givens + 2 * 2 * (sites // 2), 0, 8 * 2 * (sites // 2) // 2])
    name = {"middle-even": "oes", "middle-odd": "eos", "middle-onsite": "eso"}[grouping][group]
    return _pairs(sites) if name == "s" else np.array([4 * (sites // 2 if name == "e" else (sites - 1) // 2), 0, 0])


@lru_cache(None)
def content(model, n, grouping, formula, steps):
    count = 2 if grouping in (baselines.BOND_BLOCKS,) or grouping.startswith("free") else 3
    total = _pairs(n) if grouping != "pauli-type" else np.zeros(3, int)  # the conserved terms, once
    for k, _ in hp.schedule(count, 1.0, steps, formula):
        total = total + layer(model, n, grouping, k)
    return total


SPREAD = 2.0  # error that synthesis adds, over precision times the root of the number of words: measured, within a factor of 2


def t_count(model, n, grouping, formula, steps, error):
    left = LIMIT ** 2 - error ** 2
    if left <= 0:
        return math.inf
    axis, single, exact = content(model, n, grouping, formula, steps)
    L = math.log2(SPREAD * math.sqrt(axis / 2 + single) / math.sqrt(left))
    return float(axis * (2 * L - 1.2) + single * (3 * L + 2.6) + exact)


def costs(row):
    """{steps: T-count} from the fewest steps up, with errors beyond the computed ones from the formula's order."""
    model, size, _ = row["case"].split("-")
    r0, order = row["steps"], hp.FORMULAS[row["formula"]][0]
    e0 = row["errors"][str(r0)]
    return {r: t_count(model, int(size[:-1]), row["grouping"], row["formula"], r,
                       row["errors"].get(str(r), e0 * (r0 / r) ** order)) for r in range(r0, r0 + 5)}


def smooth(row):
    """The cost if the steps could be fractional: the smallest cost over real step counts, without rounding."""
    model, size, _ = row["case"].split("-")
    n, order, r0 = int(size[:-1]), hp.FORMULAS[row["formula"]][0], row["steps"]
    C = row["errors"][str(r0)] * r0 ** order
    least = (C / LIMIT) ** (1 / order)
    best = math.inf
    a = content(model, n, row["grouping"], row["formula"], 4).astype(float)
    slope = content(model, n, row["grouping"], row["formula"], 5) - a
    for x in np.linspace(1.001, 2.5, 150):
        r = least * x
        axis, single, exact = a + (r - 4) * slope
        L = math.log2(SPREAD * math.sqrt(axis / 2 + single) / math.sqrt(LIMIT ** 2 - (C / r ** order) ** 2))
        best = min(best, axis * (2 * L - 1.2) + single * (3 * L + 2.6) + exact)
    return best


def table(rows):
    """{(case, k): {formula: (cost, steps, grouping, cost of one step more, cost without rounding)}}."""
    out = {}
    for row in rows:
        c = costs(row)
        r = min(c, key=c.get)
        more = c.get(r + 1, c[r] * (r + 1) / r)
        entry = (c[r], r, row["grouping"], more, smooth(row))
        cell = out.setdefault((row["case"], row["k"]), {})
        if row["formula"] not in cell or entry[0] < cell[row["formula"]][0]:
            cell[row["formula"]] = entry
    return out


def judge(cells, cases, k):
    """C1 to C3 for a set of cases at time index k. The first case is the reference."""
    conditions = [(c, j) for c in cases for j in (k - 1, k, k + 1)]
    if any(c not in cells or len(cells[c]) < len(FORMULAS) for c in conditions):
        return None
    ref = cells[cases[0], k]
    order = sorted(ref, key=lambda f: ref[f][0])
    lead = order[0]
    leaders, steps = [], []
    for c in conditions:
        best = min(cells[c], key=lambda f: cells[c][f][0])
        leaders.append(best)
        steps.append(cells[c][best][1])
    behind = max(cells[c][lead][0] / min(x[0] for x in cells[c].values()) - 1 for c in conditions)
    flips = []
    for i, a in enumerate(FORMULAS):
        for b in FORMULAS[i + 1:]:
            ratio = [cells[c][a][0] / cells[c][b][0] for c in conditions]
            if min(ratio) < 1 / 1.05 and max(ratio) > 1.05:
                flips.append(f"{a}/{b}")
    step = ref[lead][3] / ref[lead][0] - 1
    other = next((f for f in order if ref[f][0] > 1.05 * ref[lead][0]), None)
    gap = ref[other][0] / ref[lead][0] - 1
    return {"lead": lead, "steps": ref[lead][1], "order": order, "ref": ref, "min_steps": min(steps),
            "leaders": {f: leaders.count(f) for f in set(leaders)}, "behind": behind, "flips": flips,
            "step": step, "other": other, "gap": gap,
            "C1": min(steps) >= 3, "C2": behind <= 0.05 and not flips, "C3": step <= gap / 2}


def report(files):
    rows = [json.loads(x) for f in files for x in pathlib.Path(f).read_text().splitlines()]
    cells = table(rows)
    sets = {}
    for case, _ in cells:
        sets.setdefault(case.rsplit("-", 1)[0], set()).add(case)
    for name, cases in sorted(sets.items()):
        model = name.split("-")[0]
        cases = sorted(cases, key=lambda c: (c.rsplit("-", 1)[1] not in ("f1", "u2"), c))
        print(f"\n{name}: {', '.join(cases)}")
        points = 1 + max(k for _, k in cells)
        for k in range(1, points - 1):
            j = judge(cells, cases, k)
            if j is None:
                continue
            ref = j["ref"]
            print(f"t={times(model, points)[k]:.2f} " + " ".join(f"{f}:{ref[f][0] / 1000:.1f}k/{ref[f][1]}" for f in j["order"][:6]))
            print(f"    C1 {'ok' if j['C1'] else 'NO'} least steps {j['min_steps']} | C2 {'ok' if j['C2'] else 'NO'} leaders "
                  f"{j['leaders']} {j['lead']} at most {j['behind']:.1%} behind, flips {','.join(j['flips']) or 'none'} | C3 "
                  f"{'ok' if j['C3'] else 'NO'} one step {j['step']:.1%}, gap to {j['other']} {j['gap']:.1%}")


# --- real circuits ---

@lru_cache(None)
def _word(axis, precision):
    return WORDS(axis, precision)


# Every step repeats the same rotations, so a word is looked for once. Angles that differ only by rounding share it.
WORDS = baselines._AXIS_WORDS.synthesize
CACHED = mock.Mock(synthesize=lambda axis, precision: _word(tuple(round(float(x), 13) for x in axis), precision))

def paired_circuit(task, synth, *, order, grouping, steps, precision=None, ancillas=None, submission_id="long"):
    """The circuits of paired_rotations.py, with any group of the Hubbard chain in the middle of the formula.

    With an ancilla count it is the shared circuit of the baselines, which does not pair rotations.
    """
    if ancillas is not None:
        with hp.any_formula():
            return baselines._shared_suzuki_circuit(
                task, synth, order=order, grouping="even-odd" if grouping == baselines.BOND_BLOCKS else "even-odd-hopping",
                steps=steps, ancillas=ancillas, precision=precision, submission_id=submission_id)
    if grouping == baselines.BOND_BLOCKS:
        return paired.circuit(task, synth, order=order, grouping=grouping, steps=steps, precision=precision)
    once, groups = hp.conserved(task), groups_of(task, grouping)
    gates = paired._diagonal_layer(once, float(task["t"]), synth, precision)
    for k, dt in hp.schedule(len(groups), float(task["t"]), steps, order):
        diagonal = all(set(p) <= {"I", "Z"} for p, _ in groups[k])
        gates += (paired._diagonal_layer if diagonal else paired._hopping_layer)(groups[k], dt, synth, precision)
    return paired._finish(task, gates, submission_id)


def tune(case, t, formula, grouping, ancillas, out, synth=None):
    """The cheapest passing circuit, over the steps the model finds cheapest and one more, and a verified receipt.

    For each, four bisections of the precision between a third of and twice the value the model expects, the
    same for every formula. baselines.tune_suzuki searches wider and takes many times longer.
    """
    start, task, synth = time.perf_counter(), case_task(case, t), synth or baselines.GridSynth()
    model, n, errors, best = case.split("-")[0], task["target_qubits"], Errors(task, grouping), None
    U, suite = verify.target_unitary(task), verify.load_suite()
    least = errors.least_steps(formula, t, 3)[0]
    errs = {r: errors.error(formula, r, t) for r in range(least, least + 4)}
    expected = {r: t_count(model, n, grouping, formula, r, e) for r, e in errs.items()}
    first = min(expected, key=expected.get)
    row = {"case": case, "t": t, "formula": formula, "grouping": grouping, "ancillas": ancillas or 0,
           "model": round(expected[first]), "model_steps": first}
    with mock.patch.object(baselines, "_AXIS_WORDS", CACHED):
        for r in (first, first + 1):
            axis, single, _ = content(model, n, grouping, formula, r)
            guess = math.log10(math.sqrt(LIMIT ** 2 - errors.error(formula, r, t) ** 2) / SPREAD / math.sqrt(axis / 2 + single))
            lo, hi = guess - math.log10(3), guess + math.log10(2)
            for _ in range(4):
                mid = (lo + hi) / 2
                c = paired_circuit(task, synth, order=formula, grouping=grouping, steps=r, precision=10 ** mid, ancillas=ancillas)
                _, _, gates = verify.validate_circuit_structure(c, task, suite)
                if baselines._circuit_error(c["n_qubits"], gates, U) > LIMIT:
                    hi = mid
                    continue
                lo = mid
                res = verify.count_resources(c["n_qubits"], ancillas or 0, gates)
                if best is None or (res["t_count"], res["t_depth"]) < best[0]:
                    best = (res["t_count"], res["t_depth"]), c, r, 10 ** mid
    if best is not None:
        _, c, r, precision = best
        got = verify.verify_circuit(c, task=task, U_tgt=U)
        row |= {"steps": r, "precision": precision, "passed": got["passed"], "t_count": best[0][0], "t_depth": best[0][1],
                "gates": got["resources"]["total_gates"], "dense": got["dense_ops"],
                "dense_cap": verify.dense_op_cap(task, ancillas or 0), "error": got["error"]["achieved_error"]}
    row["seconds"] = round(time.perf_counter() - start)
    print(json.dumps(row), flush=True)
    with pathlib.Path(out).open("a") as fh:
        fh.write(json.dumps(row) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("sweep", "report", "tune"))
    ap.add_argument("names", nargs="+")
    ap.add_argument("--out")
    ap.add_argument("--seconds", type=float, default=55)
    ap.add_argument("--groupings", nargs="+", help="leave out groupings that never win")
    ap.add_argument("--points", type=int, default=POINTS, help="how many times, each 1.1 times the one before")
    args = ap.parse_args(argv)
    if args.command == "tune":
        case, t, formula, grouping, *rest = args.names
        tune(case, float(t), formula, grouping, int(rest[0]) if rest else None, args.out)
    elif args.command == "sweep":
        sweep(args.names, args.out, args.seconds, args.groupings, args.points)
    else:
        report(args.names)


if __name__ == "__main__":
    main()
