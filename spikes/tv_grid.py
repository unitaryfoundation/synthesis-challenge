"""Would a 3 x 3 grid of spinless fermions rank a lever the board does not have?

    python spikes/tv_grid.py census                          terms, spreads, times, and the free-fermion transform
    python spikes/tv_grid.py formula --time T [--order N]    each technique's error with exact rotations, by steps
    python spikes/tv_grid.py tune <technique> --time T --order N [--under <technique>] [--steps S] [--ancillas A]
    python spikes/tv_grid.py scan <technique> --time T --order N --steps S    the error at a range of precisions
    python spikes/tv_grid.py general --time T                the kit's fixed general recipe
    python spikes/tv_grid.py report                          the saved results as a table

The model is tv_grid(3, 3) of spikes/v03_candidates.py: hopping 1 and nearest-neighbour repulsion 2 on an open
3 x 3 grid, Jordan-Wigner, row-major, 9 qubits, 36 terms. The task exists only in memory. A technique is a circuit
for that row-major task:

    rowmajor   the baseline of the candidates note: five groups, every term its own Pauli gadget
    snake      the same on the snake-ordered Hamiltonian, between a Clifford of fermionic swaps and its inverse
    swapnet    fermionic swaps interleave two rows, so that their vertical hops have no strings
    cancel     the five groups, each behind one Clifford that puts its strings on distinct qubits
    ffft       all 24 hopping terms diagonalised by Givens rotations on rows and columns, each two T gates
    rowmajor-share  the baseline with ancillas of the candidates note: equal angles shared three at a time
    ffft-share      ffft with the equal angles of a layer shared the same way (Hamming-weight phasing)

`tune` runs baselines.tune_suzuki, and checks its circuit with verify/verify.py. `--under X` takes the verified error
of technique X, at the same time and order, as the error limit. `--steps S` tunes the precision at that step count
only, and `--precision P` with it builds that one circuit. Every result is saved in spikes/tv_grid_results.json with the command that made it. The figures are in
fieldnotes/2026-12-25-tv-3x3-grid-pilot.md. One `tune` takes from under a minute to about ten.
"""

import argparse
import fcntl
import json
import math
import pathlib
import sys
import tempfile
import time
from unittest import mock

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("verify", "baselines", "spikes", "research")]
import baselines  # noqa: E402
import verify  # noqa: E402
import v03_candidates as cand  # noqa: E402
from kit import errors as kit_errors, formulas, groups as kit_groups, rotations  # noqa: E402

ROWS = COLS = 3
N = ROWS * COLS
ROW_MAJOR = list(range(N))
SNAKE = [0, 1, 2, 5, 4, 3, 6, 7, 8]  # the mode on each qubit
SPECTRAL_TIME = 0.21
PROPOSED_TIME = 1.0
EPSILON = cand.EPSILON
CAPS = cand.REFERENCE_CAPS[N]  # dense ops with 0, 1 and 2 ancillas: those of the 10-qubit family members
RESULTS = pathlib.Path(__file__).with_name("tv_grid_results.json")
TECHNIQUES = ("rowmajor", "snake", "swapnet", "cancel", "ffft", "rowmajor-share", "ffft-share")


def task_at(t=None, rows=ROWS, cols=COLS):
    """(task, groups) of the t-V grid, as spikes/v03_candidates.py builds them. t follows the spectral rule unless given."""
    with mock.patch.dict(cand.MODELS, {"tv-grid": lambda: cand.tv_grid(rows, cols)}):
        task, groups = cand.model("tv-grid", t)
    task["id"] = f"pilot.tv-{rows}x{cols}"
    return task, groups


def jw_groups(order, hop=1.0, v=2.0):
    """The five groups of tv_grid(3, 3) with mode order[k] on qubit k: row-major when order is 0, 1, ..., 8."""
    where = {mode: k for k, mode in enumerate(order)}
    groups, diagonal = [], []
    for bonds in cand.grid_bonds(ROWS, COLS):
        group = []
        for a, b in bonds:
            p, q = sorted((where[a], where[b]))
            string = {k: "Z" for k in range(p + 1, q)}
            group += [(cand.pauli(N, {p: g, q: g, **string}), -0.5 * hop) for g in "XY"]
            diagonal.append((cand.pauli(N, {p: "Z", q: "Z"}), 0.25 * v))
        groups.append(group)
    return groups + [diagonal]


# --- Cliffords that reorder the modes ---

def fermionic_swap(i):
    """SWAP then CZ on qubits i and i + 1: the exchange of two neighbouring Jordan-Wigner modes."""
    return [["CNOT", i, i + 1], ["CNOT", i + 1, i], ["CNOT", i, i + 1], ["CZ", i, i + 1]]


def reorder(start, target):
    """Fermionic swaps W, in time order, with W H(start) W^dag = H(target) for the Hamiltonians of jw_groups."""
    order, gates = list(start), []
    for k, mode in enumerate(target):
        j = order.index(mode)
        while j > k:
            gates += fermionic_swap(j - 1)
            order[j - 1], order[j] = order[j], order[j - 1]
            j -= 1
    return gates


def interleaved(r):
    """The mode order with rows r and r + 1 interleaved, so that each of their vertical pairs sits on neighbours."""
    order = list(ROW_MAJOR)
    order[COLS * r:COLS * (r + 2)] = [COLS * (r + k) + c for c in range(COLS) for k in (0, 1)]
    return order


def inverse(gates):
    """The inverse of a gate list that may hold exact rotations (("RZ", angle), qubit)."""
    out = []
    for g in reversed(gates):
        if isinstance(g[0], tuple):
            out.append([("RZ", -g[0][1]), *g[1:]])
        else:
            out.append([{"S": "Sdg", "Sdg": "S", "T": "Tdg", "Tdg": "T"}.get(g[0], g[0]), *g[1:]])
    return out


# --- the free-fermion transform ---

# Stages of Givens rotations by pi/4 between modes (p, q). The first two act within each row, the last two within each
# column. On a chain of three sites, a rotation of its two ends leaves their difference as the zero mode, and a
# rotation of their sum with the middle site gives the other two.
GIVENS = [[(COLS * r, COLS * r + 2) for r in range(ROWS)], [(COLS * r, COLS * r + 1) for r in range(ROWS)],
          [(c, 2 * COLS + c) for c in range(COLS)], [(c, COLS + c) for c in range(COLS)]]
THETA = math.pi / 4


def hopping_matrix(hop=1.0):
    h = np.zeros((N, N))
    for bonds in cand.grid_bonds(ROWS, COLS):
        for a, b in bonds:
            h[a, b] = h[b, a] = -hop
    return h


def orbital_rotation():
    """R with U (sum h_jl a_j^dag a_l) U^dag = sum (R h R^T)_jl a_j^dag a_l, for the U of transform_gates."""
    R = np.eye(N)
    c, s = math.cos(THETA), math.sin(THETA)
    for stage in GIVENS:
        for p, q in stage:
            G = np.eye(N)
            G[p, p], G[p, q], G[q, p], G[q, q] = c, s, -s, c
            R = G @ R
    return R


def mode_energies():
    """The energy of the mode left on each qubit by the transform. AssertionError unless it diagonalises the hopping."""
    R = orbital_rotation()
    d = R @ hopping_matrix() @ R.T
    assert np.abs(d - np.diag(np.diag(d))).max() < 1e-12, "the Givens rotations do not diagonalise the hopping"
    return [0.0 if abs(e) < 1e-12 else float(e) for e in np.diag(d)]


def givens_terms(pairs):
    """(string, c) with exp(-i sum c P) = prod over the pairs of exp(THETA (a_p^dag a_q - a_q^dag a_p))."""
    terms = []
    for p, q in pairs:
        string = {k: "Z" for k in range(p + 1, q)}
        terms += [(cand.pauli(N, {p: "X", q: "Y", **string}), -THETA / 2),
                  (cand.pauli(N, {p: "Y", q: "X", **string}), THETA / 2)]
    return terms


def transform_gates(synth, precision=None):
    """U, in time order, with U K U^dag = -sum_k (e_k / 2) Z_k up to a constant, for the hopping part K.

    Each stage is one commuting group of six strings behind one Clifford, so its six rotations, each a T or its
    inverse, run in parallel: 24 T gates and T-depth 4."""
    return [g for stage in GIVENS for g in formulas.exponential(givens_terms(stage), 1.0, synth, precision)]


def number_terms():
    """The hopping part after the transform: sum e_k n_k with n = (1 - Z) / 2, the zero modes left out."""
    return [(cand.pauli(N, {k: "Z"}), -e / 2) for k, e in enumerate(mode_energies()) if e]


# --- the factors of a formula ---

def plain(terms):
    """Term by term, in layers of disjoint supports, as build(..., mode="plain") of the candidates script."""
    def gates(dt, synth, precision, ancillas=()):
        return [g for layer in baselines.disjoint_layers(terms) for p, c in layer
                for g in baselines.pauli_gadget(p, 2.0 * c * dt, synth, precision, balanced_tree=True)]
    return gates


def framed(frame, inner):
    """`inner` between a Clifford and its inverse."""
    def gates(dt, synth, precision, ancillas=()):
        return frame + inner(dt, synth, precision, ancillas) + inverse(frame)
    return gates


def diagonalised(terms, layer=rotations.plain):
    """One Clifford that turns the group's strings into Z strings, on distinct qubits where they are independent."""
    def gates(dt, synth, precision, ancillas=()):
        return formulas.exponential(terms, dt, synth, precision, layer=layer, ancillas=ancillas)
    return gates


def transformed_hopping(layer=rotations.plain):
    """exp(-i dt K) for the whole hopping part: the transform, one Rz on each of six qubits, and its inverse."""
    numbers = number_terms()

    def gates(dt, synth, precision, ancillas=()):
        u = transform_gates(synth, precision)
        turns = [(p.index("Z"), 2.0 * c * dt) for p, c in numbers]
        return u + layer(turns, synth, precision, ancillas) + inverse(u)
    return gates


def shared_diagonal(terms):
    """The repulsion with its equal angles shared three at a time through ancillas, as mode "share" of the candidates."""
    def gates(dt, synth, precision, ancillas=()):
        def rz(angle, q):
            return [[g, q] for g in synth.synthesize_rz(angle, precision)]
        return [g for layer in baselines.disjoint_layers(terms)
                for g in baselines._diagonal_layer(layer, dt, rz, list(ancillas))]
    return gates


def factors(technique):
    """(before, parts, after): Clifford gates around the formula, and one gate function per group of the formula."""
    row_major = jw_groups(ROW_MAJOR)
    if technique == "rowmajor":
        return [], [plain(g) for g in row_major], []
    if technique == "snake":
        w = reorder(ROW_MAJOR, SNAKE)
        return w, [plain(g) for g in jw_groups(SNAKE)], inverse(w)
    if technique == "swapnet":
        parts = [plain(g) for g in row_major]
        for r in range(ROWS - 1):  # group 2 + r holds the bonds between rows r and r + 1
            order = interleaved(r)
            parts[2 + r] = framed(reorder(ROW_MAJOR, order), plain(jw_groups(order)[2 + r]))
        return [], parts, []
    if technique == "cancel":
        return [], [diagonalised(g) for g in row_major], []
    if technique == "ffft":  # the hopping part outermost: it is the cheaper of the two, and the outer group runs once more
        return [], [transformed_hopping(), plain(row_major[-1])], []
    if technique == "ffft-share":
        return [], [transformed_hopping(rotations.hamming_weight), shared_diagonal(row_major[-1])], []
    raise ValueError(f"unknown technique {technique!r}")


def build(task, synth, technique, *, order, steps, precision=None, ancillas=0):
    """The circuit of a Suzuki formula of order 2 or 4 for one technique."""
    if baselines.conserved_single_qubit_terms(task):
        raise ValueError("the builders here assume no conserved single-qubit term")
    n = task["target_qubits"]
    if technique == "rowmajor-share":  # the ancilla baseline of the candidates note, by its own builder
        c = cand.build(task, synth, groups=jw_groups(ROW_MAJOR), order=order, steps=steps, mode="share",
                       ancillas=ancillas, precision=precision)
        return {**c, "submission_id": "pilot"}
    before, parts, after = factors(technique)
    free = list(range(n, n + ancillas))
    gates = list(before)
    for k, dt in baselines.suzuki_schedule(len(parts), task["t"], steps, order):
        gates += parts[k](dt, synth, precision, free)
    gates = baselines.peephole_circuit(n + ancillas, gates + list(after))
    gates = [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]
    return {"submission_id": "pilot", "task_id": task["id"], "n_qubits": n + ancillas, "gates": gates}


def exact_error(task, technique, order, steps, ancillas=0):
    """The verifier's error of the formula with exact rotations: what no precision can fix."""
    return kit_errors.error(task, build(task, baselines.ExactRz(), technique, order=order, steps=steps,
                                        ancillas=ancillas))


# --- tuning ---

def _ratio(task, limit):
    return baselines.MAX_ERROR_OVER_EPSILON if limit is None else min(baselines.MAX_ERROR_OVER_EPSILON,
                                                                      limit / task["epsilon"])


def tune(task, technique, order, *, limit=None, ancillas=0, log=print, synth=None):
    """baselines.tune_suzuki on the circuits of `build`: (circuit, receipt, steps, precision) or None.

    `limit` replaces 0.98 epsilon as the largest error allowed, when it is smaller."""
    def circuit(task, synth, *, order, grouping, ancillas, steps, precision=None, submission_id="pilot"):
        return build(task, synth, technique, order=order, steps=steps, precision=precision, ancillas=ancillas or 0)

    with mock.patch.object(baselines, "suzuki_circuit", circuit), \
            mock.patch.object(baselines, "_shared_suzuki_circuit", circuit), \
            mock.patch.object(baselines, "MAX_ERROR_OVER_EPSILON", _ratio(task, limit)):
        return baselines.tune_suzuki(task, synth or baselines.GridSynth(), order, technique, log=log,
                                     ancillas=ancillas or None)


def tune_at(task, technique, order, steps, *, limit=None, ancillas=0, log=print, synth=None):
    """The same bisection on the precision as tune_suzuki, at one step count, checked by the verifier. None if nothing passes."""
    synth = synth or baselines.GridSynth()
    suite, U, n = verify.load_suite(), verify.target_unitary(task), task["target_qubits"]
    ceiling = _ratio(task, limit) * task["epsilon"]
    exact = build(task, baselines.ExactRz(), technique, order=order, steps=steps, ancillas=ancillas)
    err = kit_errors.error(task, exact)
    rotation_count = sum(g[0] == "RZ" for g in exact["gates"])
    if err > ceiling:
        log(f"    steps={steps}: trotter/eps={err / task['epsilon']:.3f}, over the limit")
        return None
    guess = math.log10(math.sqrt(max(ceiling ** 2 - err ** 2, 0.01 * ceiling ** 2)) / math.sqrt(rotation_count))
    lo, hi, found = guess - 0.8, guess + 0.4, None
    for _ in range(baselines.PRECISION_ROUNDS):
        mid = 0.5 * (lo + hi)
        c = build(task, synth, technique, order=order, steps=steps, precision=10.0 ** mid, ancillas=ancillas)
        try:
            _, _, gates = verify.validate_circuit_structure(c, task, suite)
        except ValueError as e:
            log(f"    steps={steps}: {e}")
            return None
        if baselines._circuit_error(n + ancillas, gates, U) <= ceiling:
            lo = mid
            r = verify.count_resources(n + ancillas, ancillas, gates)
            cost = (r["t_count"], r["t_depth"])
            if found is None or cost < found[0]:
                found = (cost, c, 10.0 ** mid)
        else:
            hi = mid
    if found is None:
        log(f"    steps={steps}: no precision passes, trotter/eps={err / task['epsilon']:.3f}")
        return None
    _, c, precision = found
    log(f"    steps={steps}: precision={precision:.3e} T={found[0][0]} D={found[0][1]} "
        f"trotter/eps={err / task['epsilon']:.3f}")
    receipt = verify.verify_circuit(c, task=task, U_tgt=U)
    with mock.patch.object(baselines, "MAX_ERROR_OVER_EPSILON", _ratio(task, limit)):
        if not baselines._tunes(receipt, task):
            raise RuntimeError(f"the verifier disagrees with the tuner: {receipt['reason']}")
    return c, receipt, steps, precision


def general_recipe(task, log=print, synth=None, formula="O4", scan=(0.0, -0.2, -0.4, -0.6)):
    """The fixed general recipe of the baseline stress test: research/kit as it stands.

    Greedy commuting groups in task-file order, each behind one Clifford, Ostmeyer's O4, the fewest steps that pass,
    and one shared precision scanned over four values, a fifth of a decade apart, from the random-walk guess down.
    Returns (circuit, receipt, steps, precision, rotations) or None."""
    synth = synth or rotations.GridSynth()
    ceiling = baselines.MAX_ERROR_OVER_EPSILON * task["epsilon"]
    _, parts = kit_groups.partition(task)
    for steps in range(1, baselines.MAX_STEPS + 1):
        exact = formulas.circuit(task, rotations.ExactRz(), formula=formula, steps=steps, groups=parts)
        err = kit_errors.error(task, exact)
        if err > ceiling:
            continue
        count = sum(g[0] == "RZ" for g in exact["gates"])
        guess = math.log10(math.sqrt(max(ceiling ** 2 - err ** 2, 0.01 * ceiling ** 2)) / math.sqrt(count))
        best = None
        for shift in scan:
            c = formulas.circuit(task, synth, formula=formula, steps=steps, precision=10.0 ** (guess + shift),
                                 groups=parts)
            c["submission_id"] = "pilot"
            if len(c["gates"]) > task["max_gates"]:
                continue
            r = kit_errors.check(task, c)
            log(f"    steps={steps}: precision={10.0 ** (guess + shift):.3e} T={r['t_count']} D={r['t_depth']} "
                f"error/eps={r['error'] / task['epsilon']:.3f} trotter/eps={err / task['epsilon']:.3f}")
            if r["ok"] and (best is None or (r["t_count"], r["t_depth"]) < best[0]):
                best = ((r["t_count"], r["t_depth"]), c, 10.0 ** (guess + shift))
        if best is not None:
            receipt = verify.verify_circuit(best[1], task=task)
            return best[1], receipt, steps, best[2], count
    return None


def scan(task, technique, order, steps, exponents, ancillas=0, log=print):
    """[{precision, error, t_count, t_depth, gates}] at one step count: how the error moves with the shared precision.

    The error is the verifier's norm by the tuner's fast route, not a receipt."""
    synth, U, n = baselines.GridSynth(), verify.target_unitary(task), task["target_qubits"]
    points = []
    for x in exponents:
        c = build(task, synth, technique, order=order, steps=steps, precision=10.0 ** x, ancillas=ancillas)
        gates = [(g[0], tuple(g[1:])) for g in c["gates"]]
        r = verify.count_resources(n + ancillas, ancillas, gates)
        point = {"precision": 10.0 ** x, "error": baselines._circuit_error(n + ancillas, gates, U),
                 "t_count": r["t_count"], "t_depth": r["t_depth"], "gates": len(gates)}
        log(f"    steps={steps} precision=1e{x:g}: error/eps={point['error'] / task['epsilon']:.4f} "
            f"T={point['t_count']} D={point['t_depth']} gates={point['gates']}")
        points.append(point)
    return points


# --- the record ---

def row_of(receipt, **fields):
    res = receipt["resources"]
    ancillas = fields.get("ancillas", 0)
    return {**fields, "passed": receipt["passed"], "t_count": res["t_count"], "t_depth": res["t_depth"],
            "error": receipt["error"]["achieved_error"], "error_upper_bound": receipt["error"]["numerical_upper_bound"],
            "dense_ops": receipt["dense_ops"], "dense_op_cap": CAPS[min(ancillas, 2)], "gates": res["total_gates"],
            "verify_seconds": receipt["verify_seconds"]}


def load_results():
    return json.loads(RESULTS.read_text()) if RESULTS.exists() else {}


def save(key, row):
    """Add one result to the file. Locked, since two runs may finish together."""
    with open(pathlib.Path(tempfile.gettempdir()) / "tv_grid_results.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        results = load_results()
        results[key] = row
        RESULTS.write_text(json.dumps(dict(sorted(results.items())), indent=1) + "\n")


def key_of(technique, t, order, ancillas=0, steps=None, under=None):
    return (f"{technique} t={t:g} order={order} ancillas={ancillas} " + ("tuned" if steps is None else f"steps={steps}")
            + (f" under={under}" if under else ""))


def report():
    results = load_results()
    rows = sorted((r for r in results.values() if "points" not in r),
                  key=lambda r: (r["t"], r["ancillas"], str(r["order"]),
                                 TECHNIQUES.index(r["technique"]) if r["technique"] in TECHNIQUES else 99,
                                 r["steps"], bool(r.get("under"))))
    print("technique      t     order steps anc  T-count  T-depth  error      dense/cap    gates   how    limit      "
          "precision  seconds")
    for r in rows:
        limit = f"{r['limit']:.4e}" if r.get("limit") else "0.98 eps  "
        print(f"{r['technique']:<14} {r['t']:<5g} {r['order']!s:<5} {r['steps']:<5} {r['ancillas']:<3} "
              f"{r['t_count']:>8,} {r['t_depth']:>8,}  {r['error']:.4e} {r['dense_ops']:>5,}/{r['dense_op_cap']:<5,} "
              f"{r['gates']:>7,}  {r['how']:<6} {limit} {r['precision']:.3e}  {r['seconds']}")
    for key, r in results.items():
        if "points" in r:
            print(key + ": " + "  ".join(f"{p['precision']:.1e}: {p['error'] / EPSILON:.3f} eps, T={p['t_count']:,}"
                                         for p in r["points"]))


def census():
    for rows, cols in ((2, 2), (2, 3), (2, 4), (3, 3)):
        task, groups = task_at(None, rows, cols)
        terms = [term for g in groups for term in g]
        print(f"t-V {rows}x{cols}: qubits={rows * cols} terms={len(terms)} groups={len(groups)} "
              f"spread={task['spread']:.4f} spectral-rule t={task['t']:g}")
    task, groups = task_at()
    w = np.linalg.eigvalsh(cand.hamiltonian_matrix(N, [term for g in groups for term in g]))
    for t in (SPECTRAL_TIME, 0.5, PROPOSED_TIME):
        ph = np.sort(np.mod(-w * t, 2 * math.pi))
        gap = np.max(np.diff(np.concatenate([ph, [ph[0] + 2 * math.pi]])))
        print(f"  t={t:g}: eigenphases span {(w[-1] - w[0]) * t / math.pi:.2f} pi, "
              f"identity error {2 * math.sin((2 * math.pi - gap) / 4):.3f}")
    print("  mode energies after the transform:", " ".join(f"{e:+.4f}" for e in mode_energies()))
    u = transform_gates(baselines.GridSynth())
    print(f"  transform: {sum(g[0] in ('T', 'Tdg') for g in u)} T gates, {sum(len(g) == 3 for g in u)} two-qubit gates; "
          f"{len(number_terms())} rotations in the number layer")
    for technique in TECHNIQUES[:5]:
        for order in (2, 4):
            gates = build(task, baselines.ExactRz(), technique, order=order, steps=1)["gates"]
            angles = [g[2] for g in gates if g[0] == "RZ"]
            free = [a for a in angles if abs(math.remainder(a, math.pi / 4)) > 1e-9]
            tuples = [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in gates]
            depth = verify.count_resources(N, 0, tuples, verify.CLIFFORD_RZ)["rotation_depth"]
            print(f"  {technique} S{order}, one step: {len(free)} rotations at {len({round(abs(a), 12) for a in free})} "
                  f"distinct sizes, {len(angles) - len(free)} T gates, rotation depth {depth} with the T gates")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=("census", "formula", "tune", "scan", "general", "report"))
    parser.add_argument("technique", nargs="?", choices=TECHNIQUES)
    parser.add_argument("--time", type=float, default=SPECTRAL_TIME)
    parser.add_argument("--order", type=int, choices=(2, 4))
    parser.add_argument("--steps", type=int)
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument("--ancillas", type=int, default=0)
    parser.add_argument("--under", choices=TECHNIQUES, help="take this technique's verified error as the limit")
    parser.add_argument("--precision", type=float, help="for tune with --steps: build at this precision, no search")
    parser.add_argument("--exponents", type=float, nargs="+", default=(-4.0, -4.4, -4.8, -5.0, -5.2, -5.4, -5.6),
                        help="for scan: log10 of the precisions")
    args = parser.parse_args()
    command = "uv run --frozen --group dev python spikes/tv_grid.py " + " ".join(sys.argv[1:])
    start = time.time()

    def log(line):
        print(line, flush=True)
        lines.append(line.strip())

    lines = []
    if args.command == "census":
        return census()
    if args.command == "report":
        return report()
    task, _ = task_at(args.time)
    if args.command == "formula":
        for order in (args.order,) if args.order else (2, 4):
            for technique in (args.technique,) if args.technique else TECHNIQUES[:5]:
                errs = [exact_error(task, technique, order, s) for s in range(args.steps or 1, args.max_steps + 1)]
                print(f"t={args.time:g} S{order} {technique:<9} error/eps from {args.steps or 1} steps: "
                      + " ".join(f"{e / task['epsilon']:.3g}" for e in errs), flush=True)
        return None
    if args.command == "general":
        out = general_recipe(task, log=log)
        if out is None:
            print("nothing passes")
            return None
        _, receipt, steps, precision, count = out
        row = row_of(receipt, technique="kit-general-O4", t=args.time, order="O4", steps=steps, ancillas=0,
                     how="scan", limit=None, precision=precision, rotations=count, command=command, log=lines,
                     seconds=round(time.time() - start))
        save(key_of("kit-general-O4", args.time, "O4"), row)
        print(json.dumps({k: v for k, v in row.items() if k != "log"}), flush=True)
        return None
    if args.technique is None or args.order is None:
        parser.error(f"{args.command} needs a technique and --order")
    if args.command == "scan":
        if not args.steps:
            parser.error("scan needs --steps")
        points = scan(task, args.technique, args.order, args.steps, args.exponents, args.ancillas, log=log)
        save(f"scan {args.technique} t={args.time:g} order={args.order} ancillas={args.ancillas} steps={args.steps}",
             {"points": points, "command": command, "seconds": round(time.time() - start)})
        return None
    limit = None
    if args.under:
        reference = load_results().get(key_of(args.under, args.time, args.order,
                                              args.ancillas if args.under.endswith("-share") else 0))
        if reference is None:
            parser.error(f"tune {args.under} at this time and order first")
        limit = reference["error"]
    if args.precision:  # one circuit as given, checked by the verifier: for a point outside the tuner's window
        if not args.steps:
            parser.error("--precision needs --steps")
        c = build(task, baselines.GridSynth(), args.technique, order=args.order, steps=args.steps,
                  precision=args.precision, ancillas=args.ancillas)
        out = c, verify.verify_circuit(c, task=task), args.steps, args.precision
    elif args.steps:
        out = tune_at(task, args.technique, args.order, args.steps, limit=limit, ancillas=args.ancillas, log=log)
    else:
        out = tune(task, args.technique, args.order, limit=limit, ancillas=args.ancillas, log=log)
    if out is None:
        print("nothing passes under the gate cap and the limit", flush=True)
        return None
    _, receipt, steps, precision = out
    row = row_of(receipt, technique=args.technique, t=args.time, order=args.order, steps=steps,
                 ancillas=args.ancillas, how="given" if args.precision else "fixed" if args.steps else "tuned",
                 limit=limit, under=args.under,
                 precision=precision,
                 command=command, log=lines, seconds=round(time.time() - start))
    save(key_of(args.technique, args.time, args.order, args.ancillas, args.steps, args.under), row)
    print(json.dumps({k: v for k, v in row.items() if k != "log"}), flush=True)
    return None


if __name__ == "__main__":
    main()
