"""Splitting weights fitted once for a whole chain family, then frozen: issue #285.

    python spikes/family_fit.py fit <model> <variant> --out <rows> [--seed <B8 rows>]   fit on training draws only
    python spikes/family_fit.py choose <rows> [--freeze]                     the R the criteria pick, frozen in family_fit_weights.json
    python spikes/family_fit.py check <key> [--scored]                       exact errors of a frozen fit, such as heisenberg-B8
    python spikes/family_fit.py tune <key> <model> <member> [...]            RECIPE lines, as paired_rotations.py prints them
    python spikes/family_fit.py build <key>[,<key>] <model> <out dir> <recipe> ...   one gate list per member

<model> is heisenberg or hubbard and <variant> is A (one formula for the family, both sizes) or B8, B10 (one per
scored size). A formula is a palindromic list of R ramps, R even, run as one step over the member's time, on the
groups of spikes/paired_rotations.py. Every ramp is free apart from their sum; no order condition is imposed.

Training draws are never scored members: Heisenberg fields uniform in [-1, 1] from seeds [285, n, k] with k = 1 to
16 (8 qubits) or 8 (10 qubits), Hubbard U = 1, 1.5, 2.5 and 3. The held-out draws, k = 101 on and U = 1.75 and 2.25,
serve neither the fit nor any choice. The criteria are those of fieldnotes/2026-12-24-family-fitted-splitting-pilot.md.
"""

import argparse
import json
import math
import pathlib
import sys
import time
from unittest import mock

import numpy as np
from scipy.optimize import minimize
from scipy.sparse.csgraph import connected_components

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "verify"), str(ROOT / "baselines"), str(ROOT / "spikes")]
import baselines as b  # noqa: E402
import high_precision as hp  # noqa: E402
import long_time  # noqa: E402  (the cost model)
import paired_rotations as paired  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402

LIMIT = long_time.LIMIT  # 0.98e-3, what the tuner allows
SIZES = (8, 10)
TRAIN = {"heisenberg": {8: range(1, 17), 10: range(1, 9)}, "hubbard": {8: (1.0, 1.5, 2.5, 3.0), 10: (1.0, 1.5, 2.5, 3.0)}}
HELD = {"heisenberg": {8: range(101, 117), 10: range(101, 109)}, "hubbard": {8: (1.75, 2.25), 10: (1.75, 2.25)}}
RAMPS = range(16, 31, 2)
STARTS = ("O4", "BM4", "Y6", "BM6")
SAFETY = 0.9  # the worst training error may use at most this share of LIMIT
WEIGHTS = ROOT / "spikes" / "family_fit_weights.json"  # each fit, as frozen before any scored member was evaluated
FAMILY = {"heisenberg": "lattice-evolution.heisenberg-chain-t0.4-eps1e-3", "hubbard": "lattice-evolution.hubbard-chain-t0.97-eps1e-3"}


# --- Hamiltonians ---

def template(model, n):
    name = f"heisenberg-{n}q" + ("-f1" if n > 6 else "") if model == "heisenberg" else f"hubbard-{n}q"
    return verify.load_task(hp.MEMBERS[name])[0]


def draw(model, n, k):
    """A Hamiltonian of the family's kind that is not a member: field seed k (Heisenberg) or U = k (Hubbard)."""
    task = template(model, n)
    if model == "heisenberg":
        h = np.random.default_rng([285, n, k]).uniform(-1, 1, n)
        fields = {"I" * q + "Z" + "I" * (n - 1 - q): float(round(h[q], 6)) for q in range(n)}
        terms = [[p, fields.get(p, c)] for p, c in task["terms"]]
    else:
        terms = [[p, c * k / 2 if set(p) <= {"I", "Z"} else c] for p, c in task["terms"]]
    return {**task, "id": f"{task['id']}~{k}", "terms": terms}


def groups(task, model):
    """The groups in the order the circuits of paired_rotations.py apply them, without the terms applied once."""
    if model == "heisenberg":
        return hp.split(task, b.BOND_BLOCKS)
    done = {p for p, _ in hp.conserved(task)}
    gs = b.split_terms([(p, float(c)) for p, c in task["terms"] if set(p) != {"I"} and p not in done], "even-odd-hopping")
    count = [len(g) for g in gs]
    gs.insert(1, gs.pop(count.index(min(count))))
    return gs


def grouping_name(model, n):
    """The name long_time.py's cost model gives these groups."""
    if model == "heisenberg":
        return b.BOND_BLOCKS
    return "middle-odd" if n == 8 else "middle-onsite"


def stages(n_groups, R):
    """[(group, [ramp indices])]: the exponentials of R ramps, as hp.factors merges them, whatever the ramps are."""
    seq = []
    for j in range(R):
        for k in range(n_groups) if j % 2 == 0 else reversed(range(n_groups)):
            if seq and seq[-1][0] == k:
                seq[-1][1].append(j)
            else:
                seq.append((k, [j]))
    return seq


class Exact:
    """The exact error of one step of any ramps, and its gradient, with each conserved sector diagonalised once.

    The product is the one of long_time.Errors. The error is 2 sin(spread / 4), the spread being that of the
    eigenphases of e^{iHt} times the product over every sector. An eigenphase theta of e^{iHt} P, with P = E_S ... E_1
    and E_j = exp(-i x_j H_j), moves by -<w|H_j|w> dx_j, where w = E_(j-1) ... E_1 v and v is its eigenvector.
    """

    def __init__(self, task, model):
        n, gs = task["target_qubits"], groups(task, model)
        self.count, self.t = len(gs), float(task["t"])
        H = [hamiltonian_matrix(n, g).real for g in gs]
        parts, label = connected_components(sum(np.abs(h) for h in H) > 1e-12, directed=False)
        self.sectors = []
        for s in range(parts):
            i = np.ix_(*[np.flatnonzero(label == s)] * 2)
            e, q = zip(*(np.linalg.eigh(h[i]) for h in H))
            w, v = np.linalg.eigh(sum(h[i] for h in H))
            self.sectors.append((e, q, {(a, c): q[a].T @ q[c] for a in range(len(q)) for c in range(len(q)) if a != c},
                                 (v * np.exp(1j * self.t * w)) @ v.T))

    def _product(self, sector, seq):
        e, q, turn, back = sector
        k, x = seq[0]
        A = np.multiply(np.exp(-1j * x * e[k])[:, None], q[k].T, order="C")
        for j, x in seq[1:]:
            A = np.exp(-1j * x * e[j])[:, None] * (turn[j, k] @ A.view(float)).view(complex)
            k = j
        return back @ (q[k] @ A.view(float)).view(complex)

    def _moves(self, sector, seq, u):
        """-<w_j|H_j|w_j> for every stage j, from the eigenvector u."""
        e, q, turn, _ = sector
        k, x = seq[0]
        y = q[k].T @ u
        out = [-np.dot(e[k], np.abs(y) ** 2)]
        y = np.exp(-1j * x * e[k]) * y
        for j, x in seq[1:]:
            y = turn[j, k] @ y
            out.append(-np.dot(e[j], np.abs(y) ** 2))
            y = np.exp(-1j * x * e[j]) * y
            k = j
        return np.array(out)

    def of(self, ramps, gradient=False):
        """The error of one step of `ramps` over the task's time; with gradient, also d error / d ramps."""
        shape = stages(self.count, len(ramps))
        seq = [(k, self.t * math.fsum(ramps[j] for j in js)) for k, js in shape]
        D = [self._product(sec, seq) for sec in self.sectors]
        phase = np.exp(-1j * np.angle(sum(np.trace(d) for d in D)))
        lo = hi = None
        for s, d in enumerate(D):
            d = d * phase
            # D is unitary, so the eigenvectors of its Hermitian part (D - D^dag) / 2i are its own, and their phases
            # are its eigenphases at any distance from the identity.
            v = np.linalg.eigh((d - d.conj().T) / 2j)[1]
            theta = np.angle(np.einsum("ij,ij->j", v.conj(), d @ v))
            order = np.argsort(theta)
            theta, v = theta[order], v[:, order]
            if hi is None or theta[-1] > hi[0]:
                hi = (theta[-1], s, v[:, -1])
            if lo is None or theta[0] < lo[0]:
                lo = (theta[0], s, v[:, 0])
        spread = hi[0] - lo[0]
        error = 2 * math.sin(spread / 4)
        if not gradient:
            return error
        dx = self._moves(self.sectors[hi[1]], seq, hi[2]) - self._moves(self.sectors[lo[1]], seq, lo[2])
        dr = np.zeros(len(ramps))
        for (_, js), g in zip(shape, dx):
            dr[js] += self.t * g
        return error, 0.5 * math.cos(spread / 4) * dr


# --- formulas ---

def full(half):
    """The palindromic ramps of the free first half, whose last entry makes them add up to 1."""
    half = [*half, 0.5 - math.fsum(half)]
    return half + half[::-1]


def starts(R):
    """Whole steps of the textbook formulas with at most R ramps, padded in the middle with passes of length 0."""
    out = {}
    for name in STARTS:
        ramps = hp.FORMULAS[name][1]
        for steps in range(1, 4):
            r = [x / steps for x in ramps] * steps
            if len(r) % 2:
                continue
            if len(r) <= R:
                half = r[:len(r) // 2] + [0.0] * ((R - len(r)) // 2)
                out[f"{name}x{steps}"] = half[:-1]
    return out


def free(R):
    """d ramps / d free half: the matrix of full(), which is affine."""
    m = R // 2
    J = np.zeros((R, m - 1))
    for i in range(m - 1):
        J[i, i] = J[R - 1 - i, i] = 1.0
    J[m - 1, :] = J[m, :] = -1.0
    return J


def fit_one(exacts, half0, box=0.05, budget=600, iterations=60):
    """(first half, worst error over LIMIT): min s subject to log(error / LIMIT) <= s for every draw.

    SLSQP with exact gradients, within a box of +-`box` around the current point: a trust region that doubles after
    a round that gains and shrinks fourfold after one that does not, down to 1e-4. Without it SLSQP can leave for a
    region where every error is near 2 and the gradient vanishes. It stops after `budget` evaluations.
    """
    J, memo, count = free(2 * (len(half0) + 1)), {}, [0]

    def at(x):
        key = x.tobytes()
        if key not in memo:
            r = full(list(x))
            got = [e.of(r, gradient=True) for e in exacts]
            v = np.array([g[0] for g in got])
            count[0] += 1
            memo.clear()
            memo[key] = (np.log(v / LIMIT), np.array([g[1] @ J for g in got]) / v[:, None])
        return memo[key]

    x, size = np.array(half0, float), box
    worst = at(x)[0].max()
    while count[0] < budget:
        res = minimize(lambda z: z[-1], np.append(x, worst), jac=lambda z: np.eye(len(z))[-1], method="SLSQP",
                       bounds=[(c - size, c + size) for c in x] + [(None, None)],
                       options={"maxiter": iterations, "ftol": 1e-10},
                       constraints=[{"type": "ineq", "fun": lambda z: z[-1] - at(z[:-1])[0],
                                     "jac": lambda z: np.hstack([-at(z[:-1])[1], np.ones((len(exacts), 1))])}])
        got = at(res.x[:-1])[0].max()
        if got < worst - 1e-3:
            x, worst, size = res.x[:-1], got, min(2 * size, box)
            continue
        if got < worst:
            x, worst = res.x[:-1], got
        size /= 4
        if size < 1e-4:
            break
    return list(map(float, x)), float(math.exp(worst))


def estimate(model, n, ramps, error):
    """long_time.py's T-count estimate for one step of these ramps at this error."""
    name = "fit" + json.dumps([round(r, 15) for r in ramps])
    hp.FORMULAS.setdefault(name, (4, list(ramps), "fit"))
    return long_time.t_count(model, n, grouping_name(model, n), name, 1, error)


def sizes_of(variant):
    return SIZES if variant == "A" else (int(variant[1:]),)


def fit(model, variant, out, ramps=RAMPS, seconds=math.inf, seed_rows=None, log=print):
    """One row per R and start, appended to `out`; a rerun skips the rows already there.

    `seed_rows` is the file of the 8-qubit fit. A fit with 10-qubit draws skips the R where it fails, and on
    Heisenberg starts from it (on Hubbard the 10-qubit groups are in another order, so it is no start).
    """
    begin, out = time.perf_counter(), pathlib.Path(out)
    done = {(r["R"], r["start"]) for r in map(json.loads, out.read_text().splitlines())} if out.exists() else set()
    sizes = sizes_of(variant)
    exacts, seeds = None, best_rows(seed_rows) if seed_rows else {}
    for R in ramps:
        # The estimate grows with the error, so an R whose estimate at no error at all exceeds that of a fit already
        # eligible can never be chosen: skipping it leaves the choice of `choose` unchanged.
        eligible = [r for r in best_rows(out).values() if all(e <= SAFETY * LIMIT for e in r["worst_error"].values())] \
            if out.exists() else []
        floor = sum(estimate(model, n, full([0.0] * (R // 2 - 1)), 0.0) for n in sizes)
        if eligible and floor >= min(sum(r["estimate"].values()) for r in eligible):
            log(f"R={R} pruned: {floor:,.0f} T even without formula error")
            continue
        todo = starts(R)
        below = best_rows(out).get(R - 2) if out.exists() else None
        nested = {f"R-2 fit from {below['start']}": below["ramps"][:R // 2 - 1]} if below else {}
        seed = seeds.get(R)  # the 8-qubit fit at this R, None where it was pruned
        if 10 in sizes and seed and max(seed["worst_error"].values()) > LIMIT:
            # To save time, an R that fails at 8 qubits is not tried at 10. This assumes 10-qubit errors are the
            # larger: true on Hubbard, not quite on Heisenberg (see the fieldnote).
            log(f"R={R} skipped: the 8-qubit fit fails, with {max(seed['worst_error'].values()) / LIMIT:.2f} of the limit")
            continue
        if 10 in sizes:
            # A 10-qubit error costs 8 (Hubbard) to 40 (Heisenberg) 8-qubit ones: start from the best textbook start,
            # the fit with two ramps fewer and, on Heisenberg, the 8-qubit fit. On Hubbard the 10-qubit groups come
            # in another order, so the 8-qubit fit is no start there.
            seed = seed if model == "heisenberg" else None
            if exacts is None:
                exacts = {n: [Exact(draw(model, n, k), model) for k in TRAIN[model][n]] for n in sizes}
            textbook = min(todo, key=lambda k: max(e.of(full(todo[k])) for e in exacts[10]))
            todo = {textbook: todo[textbook],
                    **({f"8q fit from {seed['start']}": seed["ramps"][:R // 2 - 1]} if seed else {})}
        # The best fit with two ramps fewer, padded with a pass of length zero each way: a larger R never does worse.
        todo |= nested
        for label, half0 in todo.items():
            if (R, label) in done:
                continue
            if time.perf_counter() - begin > seconds:
                log("time is up; run again to go on")
                return False
            if exacts is None:
                exacts = {n: [Exact(draw(model, n, k), model) for k in TRAIN[model][n]] for n in sizes}
            # A 10-qubit Heisenberg evaluation takes seconds: a quarter of the budget, from starts that are already close.
            x, worst = fit_one([e for n in sizes for e in exacts[n]], half0,
                               budget=(150 if model == "heisenberg" else 400) if 10 in sizes else 600)
            r = full(x)
            per = {n: max(e.of(r) for e in exacts[n]) for n in sizes}
            row = {"model": model, "variant": variant, "R": R, "start": label, "ramps": r,
                   "start_error": {str(n): max(e.of(full(half0)) for e in exacts[n]) for n in sizes},
                   "worst_error": {str(n): per[n] for n in sizes},
                   "estimate": {str(n): estimate(model, n, r, per[n]) for n in sizes}}
            log(f"R={R} from {label}: worst {worst:.3f} of the limit, from {max(row['start_error'].values()) / LIMIT:.3f}; "
                f"estimate {row['estimate']}")
            with out.open("a") as fh:
                fh.write(json.dumps(row) + "\n")
    log("complete")
    return True


def best_rows(rows_file):
    """{R: the row with the lowest worst training error}."""
    best = {}
    for r in map(json.loads, pathlib.Path(rows_file).read_text().splitlines()):
        if r["R"] not in best or max(r["worst_error"].values()) < max(best[r["R"]]["worst_error"].values()):
            best[r["R"]] = r
    return best


def choose(rows_file, freeze=False, log=print):
    """The rule of the criteria: per R the start with the lowest worst error, then the R with the lowest estimate
    (summed over the sizes) among those whose worst training error is within SAFETY of LIMIT."""
    best = best_rows(rows_file)
    for R, r in sorted(best.items()):
        log(f"R={R} from {r['start']}: worst " + ", ".join(f"{n}q {e:.3e}" for n, e in r["worst_error"].items())
            + " | estimate " + ", ".join(f"{n}q {e:,.0f}" for n, e in r["estimate"].items()))
    ok = [r for r in best.values() if all(e <= SAFETY * LIMIT for e in r["worst_error"].values())]
    if not ok:
        log("no fit meets the safety margin")
        return None
    choice = min(ok, key=lambda r: sum(r["estimate"].values()))
    log(f"chosen: R={choice['R']}, from {choice['start']}")
    if freeze:
        weights = json.loads(WEIGHTS.read_text()) if WEIGHTS.exists() else {}
        key = f"{choice['model']}-{choice['variant']}"
        if key in weights:
            raise SystemExit(f"{key} is already frozen")
        weights[key] = {k: choice[k] for k in ("model", "variant", "R", "start", "ramps", "worst_error", "estimate")}
        WEIGHTS.write_text(json.dumps(weights, indent=1) + "\n")
    return choice


def frozen(key):
    """{"model", "variant", "R", "ramps", ...} of a frozen fit, such as heisenberg-B8."""
    return json.loads(WEIGHTS.read_text())[key]


def check(key, scored=False, log=print):
    """Exact errors of a frozen fit on the training, held-out and (with scored) the family's own members."""
    w = frozen(key)
    model, r, sizes = w["model"], w["ramps"], sizes_of(w["variant"])
    out = {}
    for n in sizes:
        for kind, draws in (("train", TRAIN[model][n]), ("held", HELD[model][n])):
            out[f"{n}q {kind}"] = [Exact(draw(model, n, k), model).of(r) for k in draws]
    if scored:
        for m in verify.load_family(verify.load_suite(), FAMILY[model])["members"]:
            if w["variant"] != "A" and m["size"] not in sizes and not (w["variant"] == "B8" and m["size"] < 8):
                continue
            out[m["label"]] = [Exact(m["task"], model).of(r)]
    for k, v in out.items():
        log(f"{k}: worst {max(v):.3e}, " + " ".join(f"{e:.2e}" for e in v))
    return out


# --- circuits ---

def register(key):
    """The frozen ramps as a formula the builders of paired_rotations.py and the tuner of baselines.py accept."""
    w = frozen(key)
    name = f"FIT-{w['model']}-{w['variant']}-R{w['R']}"
    hp.FORMULAS[name] = (4, list(w["ramps"]), key)
    return name, w


def tune(key, model, labels, log=print):
    name, _ = register(key)
    with mock.patch.object(paired, "FORMULA", name):
        paired.tune(FAMILY[model], labels, formula=name)


def build(keys, model, out, recipe_files):
    """The gate list of every member from RECIPE lines; `keys` names the frozen fits they use, comma-separated."""
    for key in keys.split(","):
        register(key)
    paired.build(FAMILY[model], out, recipe_files)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("fit", "choose", "check", "tune", "build"))
    ap.add_argument("names", nargs="+")
    ap.add_argument("--out")
    ap.add_argument("--ramps", type=int, nargs="+", default=list(RAMPS))
    ap.add_argument("--seed", help="rows of the 8-qubit fit, for Heisenberg fits with 10-qubit draws")
    ap.add_argument("--seconds", type=float, default=math.inf, help="start no new fit after this long")
    ap.add_argument("--freeze", action="store_true", help="write the choice to family_fit_weights.json")
    ap.add_argument("--scored", action="store_true", help="also the family's own members: only once the fit is frozen")
    args = ap.parse_args(argv)
    if args.command == "fit":
        fit(args.names[0], args.names[1], args.out, args.ramps, args.seconds, args.seed)
    elif args.command == "choose":
        choose(args.names[0], args.freeze)
    elif args.command == "check":
        check(args.names[0], args.scored)
    elif args.command == "tune":
        tune(args.names[0], args.names[1], args.names[2:])
    else:
        build(args.names[0], args.names[1], args.names[2], args.names[3:])


if __name__ == "__main__":
    main()
