"""Issue #304: would a track scored by the STAR architecture's angle-weighted rotation cost reorder the lattice methods?

    OMP_NUM_THREADS=1 uv run --frozen python spikes/star_track.py model
    OMP_NUM_THREADS=1 uv run --frozen python spikes/star_track.py certified [--task ID] --out rows100.json
    OMP_NUM_THREADS=1 uv run --frozen python spikes/star_track.py simulated [--task ID] --out rows_sim.json
    OMP_NUM_THREADS=1 uv run --frozen python spikes/star_track.py rank rows100.json rows_sim.json
    OMP_NUM_THREADS=1 uv run --frozen python spikes/star_track.py table rows100.json rows_sim.json

For fieldnotes/2026-12-26-star-angle-weighted-track-pilot.md, whose criteria fix what each command measures. Not trusted
code: nothing in verify/ imports it.

The cost model. A rotation R_P(theta) = e^{i theta P} has, on STAR ver. 3 (arXiv:2603.22778, Eqs. 38, 39, 43; and
arXiv:2603.22891, Eq. 39),

    P_L(theta) = alpha(theta) theta p_ph,  C(theta) clocks,  K = C_total e^{4 P_total},

with alpha and C digitized from Fig. 12(a), (b) of arXiv:2603.22778 (accuracy prioritized, p_ph = 1e-3, d = 21). M1 is
the linear model, alpha = 0.1 and one clock a rotation. A board term (P, c) for a time tau is e^{-i c tau P}, STAR
angle |c tau|; the verifier's RZ(phi) is e^{-i phi Z / 2}, STAR angle |phi| / 2.

`certified` reads the 100-qubit formula entries and builds S2, S4 and BM4 with exact rotations at the fewest steps the
bound of verify/certified.py allows, plus qDRIFT from Campbell's bound (arXiv:1811.08017, Eq. B12). `simulated` re-reads
the lattice entries as Clifford+Rz with spikes/issue304_pilot.py and builds S2 and S4 with research/kit, each checked by
cli/check_rz.py. `rank` applies the criteria, and `table` prints every item's figures.
"""

import argparse
import json
import math
import pathlib
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
for sub in ("verify", "baselines", "research", "cli", "spikes"):
    sys.path.insert(0, str(ROOT / sub))
import baselines as b  # noqa: E402
import certified  # noqa: E402
import check_rz  # noqa: E402
import issue304_pilot as p304  # noqa: E402
import verify  # noqa: E402
from kit import formulas  # noqa: E402
from kit import groups as grouping  # noqa: E402

P_PH = 1e-3
P_M = 2e-9  # a cultivated magic state's error, arXiv:2603.22891
T_CLOCKS = 10.0  # a magic state's preparation time in clocks, arXiv:2603.22891 Sec. III.4
ALPHA_MAX = 0.1  # arXiv:2603.22891, d = 21 and theta_th = 0.01
CLIFFORD_TOL, T_TOL = 1e-12, 1e-9
LIMIT = 0.98
BAR = 0.95

# Fig. 12(a), (b) of arXiv:2603.22778, blue points (p_ph = 1e-3): theta, alpha_RUS, C_smm.
FIG12 = np.array([
    (1.00e-7, 0.0820, 1.86), (1.78e-7, 0.0801, 1.86), (3.16e-7, 0.0788, 1.86), (5.62e-7, 0.0783, 1.90),
    (1.00e-6, 0.0783, 1.91), (1.78e-6, 0.0788, 1.96), (3.16e-6, 0.0792, 2.06), (5.62e-6, 0.0801, 2.12),
    (1.00e-5, 0.0811, 2.15), (1.78e-5, 0.0801, 2.19), (3.16e-5, 0.0783, 2.42), (5.62e-5, 0.0775, 2.68),
    (1.00e-4, 0.0757, 3.3), (1.78e-4, 0.0749, 4.6), (3.16e-4, 0.0740, 6.8), (5.62e-4, 0.0724, 11.7),
    (1.00e-3, 0.0699, 21.8), (1.78e-3, 0.0624, 20.8), (3.16e-3, 0.0495, 40.6), (5.62e-3, 0.0321, 87.0),
    (1.00e-2, 0.0176, 87.0), (1.78e-2, 0.00959, 87.0), (3.16e-2, 0.00529, 87.0), (5.62e-2, 0.00290, 87.0),
    (1.00e-1, 0.00178, 87.0)])
_LT, _LA, _LC = np.log10(FIG12[:, 0]), np.log10(FIG12[:, 1]), np.log10(FIG12[:, 2])
THETA_MIN, THETA_MAX = FIG12[0, 0], FIG12[-1, 0]

CERTIFIED_TASKS = ("lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3", "lattice-evolution.hubbard-chain-100q-t0.97-eps1e-3",
                   "lattice-evolution.heisenberg-ring-100q-t100-eps1e-3", "lattice-evolution.tfim-10x10-100q-t0.4-eps1e-3",
                   "lattice-evolution.hubbard-10x5-100q-t0.97-eps1e-3",
                   "lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3")
BM4_TASKS = CERTIFIED_TASKS[:2] + CERTIFIED_TASKS[5:]
# Each simulated task, and the circuit file of an entry for it: circuit.txt, or a family member's own file.
SIMULATED = {"lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3": "circuit.txt",
             "lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3": "circuit.txt",
             "lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3": "circuit.txt",
             "lattice-evolution.heisenberg-chain-10q-f1-t0.4-eps1e-3": "circuit.10q-f1.txt",
             "lattice-evolution.hubbard-chain-10q-t0.97-eps1e-3": "circuit.10q.txt"}


# --- the cost model ---

def reduce(theta):
    """|theta| reduced mod pi/4 to [0, pi/8], as a numpy array: the distance to the nearest Clifford angle."""
    th = np.abs(np.asarray(theta, dtype=float))
    return np.abs(th - np.round(th / (math.pi / 4)) * (math.pi / 4))


def p_l(theta):
    """M3's logical error of analog rotations of reduced angle theta (array), p_ph included."""
    th = np.asarray(theta, dtype=float)
    clamped = np.clip(th, THETA_MIN, THETA_MAX)
    alpha = 10 ** np.interp(np.log10(clamped), _LT, _LA)
    return np.where(th > THETA_MAX, alpha * THETA_MAX, alpha * th) * P_PH


def clocks(theta):
    """M3's clocks of analog rotations of reduced angle theta (array)."""
    clamped = np.clip(np.asarray(theta, dtype=float), THETA_MIN, THETA_MAX)
    return 10 ** np.interp(np.log10(clamped), _LT, _LC)


def costs(angles, weights=None):
    """The figures of a circuit from its STAR angles (one per non-Clifford rotation, with optional multiplicities)."""
    th = reduce(angles)
    w = np.ones_like(th) if weights is None else np.asarray(weights, dtype=float)
    is_t = np.abs(th - math.pi / 8) <= T_TOL
    analog = (th > CLIFFORD_TOL) & ~is_t
    n_t, n_a = float(w[is_t].sum()), float(w[analog].sum())
    ang = float((w * th)[analog].sum())
    p3 = float((w * p_l(th))[analog].sum()) + n_t * P_M
    c3 = float((w * clocks(th))[analog].sum()) + n_t * T_CLOCKS
    p1 = ALPHA_MAX * ang * P_PH + n_t * P_M
    n_rot = n_a + n_t
    return {"n_rot": n_rot, "n_t": n_t, "angle_sum": ang,
            "M3": {"P": p3, "C": c3, "K": c3 * math.exp(4 * p3)},
            "M1": {"P": p1, "C": n_rot, "K": n_rot * math.exp(4 * p1)},
            "M0": {"P": 4 * P_PH / 15 * n_a + n_t * P_M}}


def cmd_model(args):
    """The model on a grid of angles, and the checks the criteria name: P_L non-decreasing and concave in theta."""
    th = np.logspace(-8, math.log10(math.pi / 8), 400)
    p = p_l(th)
    slope = np.diff(p) / np.diff(th)
    print(json.dumps({"p_l_non_decreasing": bool(np.all(np.diff(p) >= -1e-18)),
                      "p_l_slopes_non_increasing": bool(np.all(np.diff(slope) <= 1e-12 * slope[:-1].max())),
                      "table": [{"theta": float(x), "P_L": float(p_l(x)), "C": float(clocks(x)),
                                 "P_L/theta": float(p_l(x) / x)} for x in (1e-6, 1e-4, 1e-3, 3e-3, 1e-2, 3e-2, 0.1, 0.3)]},
                     indent=1))


# --- the 100-qubit tasks ---

def formula_angles(formula):
    """(per-step STAR angles, steps) of a parsed certified.Formula."""
    return np.array([abs(c) for f in formula.factors for _, _, c, _ in f]), formula.steps


def certified_entries(tid):
    rows = []
    for sub in sorted((ROOT / "submissions").iterdir()):
        env = json.loads((sub / "submission.json").read_text())
        if [x.split("@")[0] for x in env.get("task_ids", [])] != [tid]:
            continue
        formula = certified.parse((sub / "circuit.txt").read_text(), "circuit.txt")["formula"]
        angles, steps = formula_angles(formula)
        res = certified.resources(formula, 100)
        rows.append({"task": tid, "id": sub.name, "kind": "entry", "regime": env.get("training_regime"),
                     "t_count": res["t_count"], "steps": steps,
                     "up": costs(angles, np.full(len(angles), steps)), "low": None})
    return rows


def committed_middles(tid, order):
    """The middle groups of the committed baselines of this task and formula (see the note's changes of method)."""
    out = set()
    for sub in sorted((ROOT / "submissions").glob("baseline-*-certified")):
        env = json.loads((sub / "submission.json").read_text())
        recipe = env.get("recipe", {})
        if [x.split("@")[0] for x in env.get("task_ids", [])] == [tid] and recipe.get("order") == order:
            out.add(recipe["middle"])
    return sorted(out)


def fewest_steps(task, order, expansion, log, middles=None):
    """(steps, middle, bound, per-step angles) of the cheapest formula of `order`, exact rotations, over `middles`
    (every middle group if None)."""
    H = certified.hamiltonian(task)
    limit = LIMIT * task["epsilon"]
    best = None
    every = range(len(b.certified_groups(task, b.CERTIFIED_GROUPING[task["model"]], 0)))
    for middle in every if middles is None else middles:
        unit = b.certified_formula(task, None, order=order, grouping=b.CERTIFIED_GROUPING[task["model"]], middle=middle,
                                   steps=1, precision=None)
        t0 = time.perf_counter()
        try:
            rows = certified.formula_rows([{(x, z): c for x, z, c, _ in f} for f in unit.factors], H, expansion,
                                          certified._Work(task["max_work"]))
        except certified.WorkCap:
            log(f"    {order} middle={middle}: over the work cap")
            continue
        def over(s):
            return math.fsum(c / (m + 1) / s ** m for m, c in enumerate(rows)) * (1 + certified.ROUNDING) > limit

        lo, steps = 0, 1  # lo always fails (or is 0), steps is the first that passes
        while over(steps):
            lo, steps = steps, max(steps + 1, int(steps * 1.05))
        while lo + 1 < steps:
            mid = (lo + steps) // 2
            if over(mid):
                lo = mid
            else:
                steps = mid
        # The bound itself at that step count, with the rounding of H, as certify() computes it without words.
        while True:
            f = b.certified_formula(task, None, order=order, grouping=b.CERTIFIED_GROUPING[task["model"]],
                                    middle=middle, steps=steps, precision=None)
            Hs = {k: c / steps for k, c in H.items()}
            bound = steps * certified.formula_bound([{(x, z): c for x, z, c, _ in fac} for fac in f.factors], Hs,
                                                    expansion, certified._Work(task["max_work"]),
                                                    certified.hamiltonian_error(task, steps))
            if bound <= limit:
                break
            steps += 1
        angles, _ = formula_angles(f)
        log(f"    {order} middle={middle}: {steps} steps, bound {bound:.4e}, {time.perf_counter() - t0:.0f} s")
        if best is None or steps * len(angles) < best[0] * len(best[3]):
            best = (steps, middle, bound, angles)
    return best


def qdrift(lam_t, epsilon):
    """(N, angle): the fewest qDRIFT rotations with 2 (lam t)^2 / N e^{2 lam t / N} <= LIMIT epsilon, and their angle."""
    n = max(1, math.ceil(2 * lam_t ** 2 / (LIMIT * epsilon)))
    while 2 * lam_t ** 2 / n * math.exp(2 * lam_t / n) > LIMIT * epsilon:
        n += 1
    return n, lam_t / n


def cmd_certified(args):
    rows = []
    for tid in [args.task] if args.task else CERTIFIED_TASKS:
        task, _ = verify.load_task(tid)
        print(tid, flush=True)
        rows += certified_entries(tid)
        for name, order, expansion in (("S2", 2, 3), ("S4", 4, b.certified_expansion(task)),
                                       ("BM4", b.BM4, b.certified_expansion(task))):
            if name == "BM4" and tid not in BM4_TASKS:
                continue
            # S2 takes every middle group; S4 and BM4 the committed baselines' own, or every one if none is committed.
            middles = None if name == "S2" or args.every_middle else (committed_middles(tid, order) or None)
            best = fewest_steps(task, order, expansion, lambda m: print(m, flush=True), middles)
            if best is None:
                rows.append({"task": tid, "id": f"construction-{name}", "kind": "construction", "over_cap": True})
                continue
            steps, middle, bound, angles = best
            rows.append({"task": tid, "id": f"construction-{name}", "kind": "construction", "steps": steps,
                         "middle": middle, "bound": bound, "t_count": None,
                         "up": costs(angles, np.full(len(angles), steps)), "low": None})
        lam_t = math.fsum(abs(c) for c in certified.hamiltonian(task).values())
        n, angle = qdrift(lam_t, task["epsilon"])
        rows.append({"task": tid, "id": "construction-qDRIFT", "kind": "construction", "channel": True, "lambda_t": lam_t,
                     "samples": n, "t_count": None, "up": costs([angle], [n]), "low": None})
        for r in rows:
            if r["task"] == tid:
                print(json.dumps({k: r[k] for k in ("id", "steps", "up") if k in r}), flush=True)
        if args.out:
            pathlib.Path(args.out).write_text(json.dumps(rows, indent=1) + "\n")


# --- the simulated tasks ---

def low_angle(U):
    """The run's distance to the nearest single-qubit Clifford, as a STAR angle: min_C arccos(|tr(C^dag U)| / 2)."""
    U = U / np.sqrt(np.linalg.det(U))
    M = p304.C_DAG @ U  # 24 products C^dag U
    z = np.einsum("kii->k", M) / 2
    k = int(np.argmax(np.abs(z)))
    # Stable for small angles: with the phase that makes the trace real and positive, M = cos w I + i sin w (n . sigma),
    # and sin w is the Frobenius norm of the anti-Hermitian part over sqrt 2.
    Mk = M[k] * (abs(z[k]) / z[k])
    sin_w = np.linalg.norm((Mk - Mk.conj().T) / 2) / math.sqrt(2)
    return float(math.atan2(sin_w, abs(z[k])))


def reread(path, tau):
    """(circuit, Clifford+Rz gates, up STAR angles, low STAR angles) of an entry's circuit file, as issue304_pilot does."""
    circuit = verify.parse_circuit_text(path.read_bytes())
    n = circuit["n_qubits"]
    ops = verify.fuse_1q_runs(n, [(g[0], tuple(g[1:])) for g in circuit["gates"]])
    gates, low, cache = [], [], {}
    for op in ops:
        if op[0] != "RUN":
            gates.append([op[0], op[1], op[2]])
            continue
        _, q, names = op
        key = tuple(names)
        if key not in cache:
            U = p304.word_matrix(names)
            cache[key] = (p304.rewrite_run(U, 0, tau)[0], low_angle(U))
        run, lo = cache[key]
        gates += [[g[0], q, *g[2:]] if len(g) == 3 else [g[0], q] for g in run]
        low.append(lo)
    up = [abs(g[2]) / 2 for g in gates if g[0] == "RZ"]
    return circuit, gates, up, low


def simulated_entries(tid, task):
    rows = []
    name = SIMULATED[tid]
    for sub in sorted((ROOT / "submissions").iterdir()):
        env = json.loads((sub / "submission.json").read_text())
        if tid not in [x.split("@")[0] for x in env.get("task_ids", [])] or not (sub / name).exists():
            continue
        path = sub / name
        circuit = verify.parse_circuit_text(path.read_bytes())
        n = circuit["n_qubits"]
        res = verify.count_resources(n, n - task["target_qubits"], [(g[0], tuple(g[1:])) for g in circuit["gates"]])
        row = {"task": tid, "id": sub.name, "kind": "entry", "regime": env.get("training_regime"),
               "t_count": res["t_count"], "t_depth": res["t_depth"], "ancillas": n - task["target_qubits"]}
        t0 = time.perf_counter()
        for tau in p304.TAUS:
            _, gates, up, low = reread(path, tau)
            c = check_rz.check(task, gates, declared_qubits=n)
            if c["within_epsilon"]:
                break
        row.update(tau=tau, error=c["error"], passed=c["within_epsilon"], up=costs(up), low=costs(low),
                   seconds=round(time.perf_counter() - t0, 1))
        rows.append(row)
        print(json.dumps({k: row[k] for k in ("id", "t_count", "tau", "error", "seconds")}), flush=True)
    return rows


def kit_construction(tid, task, formula, max_steps=400):
    """The fewest steps of `formula` over the kit's greedy groups, exact rotations, within LIMIT epsilon by check_rz."""
    limit = LIMIT * task["epsilon"]
    tried = {}

    def error(steps):
        if steps not in tried:
            circ = formulas.circuit(task, b.ExactRz(), formula=formula, steps=steps)
            c = check_rz.check(task, circ["gates"], declared_qubits=circ["n_qubits"])
            tried[steps] = (c["error"], circ)
        return tried[steps][0]

    hi = 1
    while error(hi) > limit:  # doubling, then bisection, then a check of the few below
        if hi >= max_steps:
            return None
        hi = min(2 * hi, max_steps)
    lo = hi // 2
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if error(mid) > limit:
            lo = mid
        else:
            hi = mid
    for s in range(max(1, hi - 3), hi):
        if error(s) <= limit:
            hi = s
            break
    circ = tried[hi][1]
    up = [abs(g[2]) / 2 for g in circ["gates"] if g[0] == "RZ"]
    return {"task": tid, "id": f"construction-{formula}", "kind": "construction", "steps": hi, "error": tried[hi][0],
            "t_count": None, "up": costs(up), "low": costs(up), "steps_tried": sorted(tried)}


def cmd_simulated(args):
    rows = []
    for tid in [args.task] if args.task else SIMULATED:
        task, _ = verify.load_task(tid)
        print(tid, flush=True)
        if not args.constructions_only:
            rows += simulated_entries(tid, task)
        for formula in () if args.entries_only else ("S2", "S4"):
            t0 = time.perf_counter()
            r = kit_construction(tid, task, formula)
            print(json.dumps({k: r[k] for k in ("id", "steps", "error")} if r else {"id": formula, "over": True}),
                  f"{time.perf_counter() - t0:.0f} s", flush=True)
            if r:
                rows.append(r)
        if not task["controlled"] and not args.entries_only:
            once, groups = grouping.partition(task)
            lam_t = math.fsum(abs(c) for g in groups for _, c in g) * float(task["t"])
            n, angle = qdrift(lam_t, task["epsilon"])
            angles = [angle] + [abs(c) * float(task["t"]) for _, c in once]
            weights = [n] + [1] * len(once)
            rows.append({"task": tid, "id": "construction-qDRIFT", "kind": "construction", "channel": True,
                         "lambda_t": lam_t, "samples": n, "t_count": None, "up": costs(angles, weights),
                         "low": costs(angles, weights)})
        if args.out:
            pathlib.Path(args.out).write_text(json.dumps(rows, indent=1) + "\n")


# --- the criteria ---

def judge(rows, model):
    """For one task's rows, the criteria under `model`: G1, G2, G3 and the frontier."""
    entries = [r for r in rows if r["kind"] == "entry"]
    items = [r for r in rows if not r.get("over_cap")]
    low = {r["id"]: (r["low"] or r["up"])[model] for r in items}
    up = {r["id"]: r["up"][model] for r in items}
    t_min = min(r["t_count"] for r in entries)
    leaders = [r["id"] for r in entries if r["t_count"] == t_min]
    g1 = [r["id"] for r in entries if r["id"] not in leaders
          and all(up[r["id"]]["K"] <= BAR * low[L]["K"] for L in leaders)]
    pairs = [(a["id"], b_["id"]) for a in entries for b_ in entries if a["t_count"] <= BAR * b_["t_count"]]
    reversed_ = [(a, b_) for a, b_ in pairs if up[b_]["K"] <= BAR * low[a]["K"]]
    def at_most(x, y):  # x matches or beats y, up to the rounding of sums of many angles
        return x <= y * (1 + 1e-9)

    def dominates(o, r):
        a, c = low[o["id"]], low[r["id"]]
        return (at_most(a["C"], c["C"]) and at_most(a["P"], c["P"])
                and not (at_most(c["C"], a["C"]) and at_most(c["P"], a["P"])))

    # An item is off the frontier when another beats it on one figure and matches or beats it on the other; items
    # that tie on both stay on it together.
    frontier = [r["id"] for r in items if not any(o is not r and dominates(o, r) for o in items)]
    g3 = [i for i in frontier if i in ("construction-S2", "construction-qDRIFT")]
    k_leader = min(items, key=lambda r: low[r["id"]]["K"])["id"]
    return {"t_leaders": leaders, "k_leader_low": k_leader, "g1": g1, "significant": len(pairs),
            "reversed": reversed_, "g2": bool(pairs) and len(reversed_) >= 0.25 * len(pairs),
            "frontier": frontier, "g3": g3,
            "go": bool((g1 or (bool(pairs) and len(reversed_) >= 0.25 * len(pairs))) and g3)}


def cmd_rank(args):
    rows = [r for path in args.rows for r in json.loads(pathlib.Path(path).read_text())]
    out = {}
    for tid in dict.fromkeys(r["task"] for r in rows):
        rs = [r for r in rows if r["task"] == tid]
        out[tid] = {m: judge(rs, m) for m in ("M3", "M1")}
    out["verdict"] = {m: any(v[m]["go"] for k, v in out.items() if k != "verdict") for m in ("M3", "M1")}
    print(json.dumps(out, indent=1))


def _fig(x, digits=3):
    return f"{x:.{digits}g}" if x < 1e4 else f"{x:.{digits}e}".replace("e+0", "e").replace("e+", "e")


def cmd_table(args):
    """The note's tables: for each task, every item's T, rotations, angle sum, and P, C and K under M3 and M1."""
    rows = [r for path in args.rows for r in json.loads(pathlib.Path(path).read_text())]
    for tid in dict.fromkeys(r["task"] for r in rows):
        print(f"\n{tid}\n")
        print("| Item | T | N_rot | Σθ | M3 P_total | M3 C_total | M3 K | M1 P_total | M1 K |")
        print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        rs = sorted((r for r in rows if r["task"] == tid and not r.get("over_cap")),
                    key=lambda r: (r["kind"] != "entry", r["t_count"] or 0, r["id"]))
        for r in rs:
            lo, up = r["low"] or r["up"], r["up"]

            def span(f):
                a, b_ = f(lo), f(up)
                return _fig(a) if abs(a - b_) <= 0.005 * max(abs(b_), 1e-300) else f"{_fig(a)}–{_fig(b_)}"
            print(f"| `{r['id']}` | {r['t_count'] if r['t_count'] is not None else ''} "
                  f"| {span(lambda c: c['n_rot'])} | {span(lambda c: c['angle_sum'])} "
                  f"| {span(lambda c: c['M3']['P'])} | {span(lambda c: c['M3']['C'])} | {span(lambda c: c['M3']['K'])} "
                  f"| {span(lambda c: c['M1']['P'])} | {span(lambda c: c['M1']['K'])} |")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("model").set_defaults(fn=cmd_model)
    c = sub.add_parser("certified")
    c.add_argument("--task")
    c.add_argument("--out")
    c.add_argument("--every-middle", action="store_true", help="S4 and BM4 over every middle group too")
    c.set_defaults(fn=cmd_certified)
    s = sub.add_parser("simulated")
    s.add_argument("--task")
    s.add_argument("--out")
    s.add_argument("--constructions-only", action="store_true")
    s.add_argument("--entries-only", action="store_true")
    s.set_defaults(fn=cmd_simulated)
    r = sub.add_parser("rank")
    r.add_argument("rows", nargs="+")
    r.set_defaults(fn=cmd_rank)
    t = sub.add_parser("table")
    t.add_argument("rows", nargs="+")
    t.set_defaults(fn=cmd_table)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
