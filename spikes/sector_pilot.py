"""Issue 303: would a small task scored on its physical sector only rank methods differently?

    OMP_NUM_THREADS=1 uv run --frozen python spikes/sector_pilot.py sectors
    OMP_NUM_THREADS=1 uv run --frozen python spikes/sector_pilot.py entries [--task T1|T2]
    OMP_NUM_THREADS=1 uv run --frozen python spikes/sector_pilot.py reduce
    OMP_NUM_THREADS=1 uv run --frozen python spikes/sector_pilot.py formulas --task T1|T2 [--max-steps 12]
    OMP_NUM_THREADS=1 uv run --frozen python spikes/sector_pilot.py tune --task T1|T2 --method NAME --metric F|S \
        [--out rows.jsonl]
    OMP_NUM_THREADS=1 uv run --frozen python spikes/sector_pilot.py check [--rows rows.jsonl]
    OMP_NUM_THREADS=1 uv run --frozen python spikes/sector_pilot.py report rows.jsonl

For fieldnotes/2026-12-25-sector-scored-task-pilot.md. Not trusted code: nothing in verify/ imports it. The sector
check here is a prototype; the verifier on main measures every task on the full space.

- `sectors`: the sector of each candidate, its size, and the spectral-rule time on it (R3).
- `entries`: the full-space and the sector error of every committed entry of a candidate (R1).
- `reduce`: the sector-reduced Hamiltonian H' of each candidate, and a check that H' = H on the sector.
- `formulas`: errors with exact rotations, on the full space, on the sector and on each (electrons, Sz) block (R2).
- `tune`: one method tuned to one metric, by the rule of baselines.tune_suzuki; prints and appends one JSON row.
- `check`: criterion C1 on the circuits of the rows (rebuilt from their recipe): the prototype against an
  independent computation, against the verifier's full-space error, and its time against the verifier's.
- `report`: the T-count orders of the rows, Kendall's tau and criteria C2 and C3.

A method is NAME = <formula>-<grouping or layer>[-sector], for instance `S4-greedy`, `BM4-evenodd-sector` (T1) or
`O4-paired` (T2). The `-sector` methods are built from the sector-reduced H' and are exact on the sector only.
"""

import argparse
import json
import math
import pathlib
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research"))
from kit import errors, formulas, groups, rotations  # noqa: E402

import baselines as b  # noqa: E402
import verify  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402

TASKS = {"T1": "lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3",
         "T2": "molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3"}
# The GROUND_SECTOR and TAPERED_PARITIES of suite/generate/build_suite.py, copied so that this file reads no
# generator: (electrons, 2 Sz) and the parities of the tapered last orbital, if any.
SECTOR = {"hubbard_1x4_jw": ((4, 0), None), "n2_stretched_sto3g_6e6o_jw_tapered": ((6, 0), (1, 1))}
FORMULAS = ("S2", "S4", "O4", "BM4")
# Added after the criteria, for T2 only (see the fieldnote): the two-rate second-order layout of the committed N2
# baselines, baselines.build_layered_circuit, with plain or paired rotations.
LAYERED = {"layered": b.LAYERED, "pairs": b.PAIRED}
LAYOUTS = {"T1": ("greedy", "evenodd"), "T2": ("plain", "paired")}
# Axis words (baselines/axis_words.py) stop at 38 T gates, about 2e-6 of the axis; the controlled rotations and the
# paired layer use them for every word, so their shared precision stays above this.
AXIS_FLOOR = 4e-6
EXACT = rotations.ExactRz()


def load(name):
    task, _ = verify.load_task(TASKS.get(name, name))
    return task


# --- the sector -------------------------------------------------------------------------------------------------

def electrons(task, x):
    """(up, down) electrons of the system basis state x, qubit 0 the most significant bit, as build_suite counts."""
    n = task["system_qubits"]
    bits = [(x >> (n - 1 - q)) & 1 for q in range(n)]
    up, down = sum(bits[0::2]), sum(bits[1::2])
    tapered = SECTOR[task["model"]][1]
    if tapered:
        up, down = up + (up + tapered[0]) % 2, down + (down + tapered[1]) % 2
    return up, down


def system_states(task, block=None):
    """The system basis states of the task's sector, or of the block (up, down) if given."""
    (n_el, two_sz), _ = SECTOR[task["model"]]
    want = block or ((n_el + two_sz) // 2, (n_el - two_sz) // 2)
    return [x for x in range(1 << task["system_qubits"]) if electrons(task, x) == want]


def blocks(task):
    """Every (up, down) that some system basis state has."""
    return sorted({electrons(task, x) for x in range(1 << task["system_qubits"])})


def columns(task, block=None):
    """Input columns of the sector among the target qubits' 2^n_tgt: both control values on a controlled task."""
    states = system_states(task, block)
    if not task["controlled"]:
        return np.array(states, dtype=np.int64)
    dim = 1 << task["system_qubits"]
    return np.array(states + [dim + x for x in states], dtype=np.int64)


# --- the prototype check ----------------------------------------------------------------------------------------

def simulate_columns(n_qubits, n_tgt, gates, cols):
    """verify.simulate_isometry on the input columns `cols` only: V[:, cols], with the same arithmetic.

    The verifier's routine with its starting array cut to those columns. Every gate acts row-wise on the 2^n x k
    array, so restricting columns changes nothing else.
    """
    n_anc = n_qubits - n_tgt
    dim_tot = 1 << n_qubits
    k = len(cols)
    S = np.zeros((dim_tot, k), dtype=np.complex128)
    S[np.asarray(cols) << n_anc, np.arange(k)] = 1.0
    buf = np.empty_like(S)
    scratch = np.empty(max(S.size // 2, 1), dtype=np.complex128)
    rows = np.arange(dim_tot, dtype=np.int64)
    state = {"perm": rows.copy(), "k": np.zeros(dim_tot, dtype=np.int64), "angle": np.zeros(dim_tot),
             "perm_dirty": False, "phase_dirty": False, "angle_dirty": False}
    shift = [n_qubits - 1 - q for q in range(n_qubits)]
    row = np.dtype((np.void, k * 16))

    def flush():
        nonlocal S, buf
        perm, kk = state["perm"], state["k"]
        if state["perm_dirty"]:
            inv = np.empty_like(perm)
            inv[perm] = rows
            np.take(S.view(row).reshape(-1), inv, out=buf.view(row).reshape(-1))
            S, buf = buf, S
            kk = kk[inv] & 7
            if state["angle_dirty"]:
                state["angle"] = state["angle"][inv]
        else:
            kk = kk & 7
        if state["phase_dirty"] and kk.any():
            S *= verify.OMEGA[kk][:, None]
        if state["angle_dirty"]:
            S *= np.exp(1j * state["angle"])[:, None]
            state["angle"] = np.zeros(dim_tot)
        state.update(perm=rows.copy(), k=np.zeros(dim_tot, dtype=np.int64), perm_dirty=False, phase_dirty=False,
                     angle_dirty=False)

    for op in verify.fuse_1q_runs(n_qubits, gates):
        kind = op[0]
        if kind == "RUN":
            _, q, names = op
            s = shift[q]
            if "H" not in names:
                for name in names:
                    if isinstance(name, verify.Rz):
                        state["angle"] = state["angle"] + name * (((state["perm"] >> s) & 1) - 0.5)
                        state["angle_dirty"] = True
                        continue
                    flip, h0, h1 = verify.MONOMIAL_1Q[name]
                    if h0 or h1:
                        state["k"] = state["k"] + h0 + (h1 - h0) * ((state["perm"] >> s) & 1)
                        state["phase_dirty"] = True
                    if flip:
                        state["perm"] = state["perm"] ^ (1 << s)
                        state["perm_dirty"] = True
                continue
            flush()
            U = np.eye(2, dtype=np.complex128)
            for name in names:
                U = (np.diag(np.exp([-0.5j * name, 0.5j * name])) if isinstance(name, verify.Rz)
                     else verify.G1Q[name]) @ U
            view = S.reshape(1 << q, 2, (dim_tot >> (q + 1)) * k)
            out = buf.reshape(view.shape)
            a, c = view[:, 0, :], view[:, 1, :]
            o0, o1 = out[:, 0, :], out[:, 1, :]
            t = scratch[:a.size].reshape(a.shape)
            np.multiply(a, U[0, 0], out=o0)
            np.multiply(c, U[0, 1], out=t)
            o0 += t
            np.multiply(a, U[1, 0], out=o1)
            np.multiply(c, U[1, 1], out=t)
            o1 += t
            S, buf = buf, S
        elif kind == "CNOT":
            _, c, t = op
            state["perm"] = state["perm"] ^ (((state["perm"] >> shift[c]) & 1) << shift[t])
            state["perm_dirty"] = True
        else:
            _, a, c = op
            state["k"] = state["k"] + 4 * ((state["perm"] >> shift[a]) & (state["perm"] >> shift[c]) & 1)
            state["phase_dirty"] = True
    flush()
    return S


def target_columns(U_tgt, n_qubits, n_tgt, cols):
    """W[:, cols] for W = U_target tensor |0^anc>."""
    W = np.zeros((1 << n_qubits, len(cols)), dtype=np.complex128)
    W[np.arange(1 << n_tgt) << (n_qubits - n_tgt), :] = U_tgt[:, cols]
    return W


def restricted_error(V, W):
    """min over phi of ||V - e^{i phi} W||_2 for V, W of k orthonormal-ish columns, with a lower bound.

    The search of verify.phase_invariant_isometry_error on the k x k Gram form, always extended, then the norm itself
    at the chosen phase, as the verifier reports it.
    """
    from scipy.optimize import minimize_scalar

    k = V.shape[1]
    gram = V.conj().T @ V
    M = W.conj().T @ V
    base = gram + np.eye(k)

    def err_at(phi):
        e = complex(math.cos(phi), -math.sin(phi))
        A = base - e * M - e.conjugate() * M.conj().T
        return math.sqrt(max(0.0, float(np.linalg.eigvalsh(0.5 * (A + A.conj().T))[-1])))

    mu = np.linalg.eigvals(M)
    diam = float(np.max(np.abs(mu[:, None] - mu[None, :]))) if mu.size > 1 else 0.0
    lower = max(float(np.max(np.abs(1.0 - np.abs(mu)))), 0.5 * diam)
    big = mu[np.abs(mu) > 0.5]
    cands = [0.0]
    arc = (-math.pi, math.pi)
    if big.size:
        ph = np.sort(np.mod(np.angle(big), 2 * math.pi))
        gaps = np.diff(np.concatenate([ph, [ph[0] + 2 * math.pi]]))
        j = int(np.argmax(gaps))
        width = 2 * math.pi - float(gaps[j])
        mid = math.remainder(float(ph[(j + 1) % ph.size]) + 0.5 * width, 2 * math.pi)
        cands.append(mid)
        arc = (mid - 0.5 * width - 1e-3, mid + 0.5 * width + 1e-3)
    cands += list(np.linspace(arc[0], arc[1], 9)) + list(np.linspace(-math.pi, math.pi, 8, endpoint=False))
    phi0 = min(cands, key=err_at)
    step = max((arc[1] - arc[0]) / 8.0, 1e-3)
    opt = minimize_scalar(err_at, bounds=(phi0 - step, phi0 + step), method="bounded",
                          options={"xatol": 1e-12, "maxiter": 60})
    phi = float(opt.x) if opt.fun < err_at(phi0) else phi0
    direct = float(np.linalg.norm(V - complex(math.cos(phi), math.sin(phi)) * W, ord=2))
    return {"error": direct, "phase": phi, "lower_bound": lower}


def sector_error(task, circuit, block=None, U_tgt=None):
    """The prototype: epsilon_S of a circuit, simulating the sector's columns only."""
    n_tgt = task["target_qubits"]
    gates = errors._tuples(circuit["gates"])
    cols = columns(task, block)
    U = verify.target_unitary(task) if U_tgt is None else U_tgt
    V = simulate_columns(circuit["n_qubits"], n_tgt, gates, cols)
    return restricted_error(V, target_columns(U, circuit["n_qubits"], n_tgt, cols))["error"]


def full_error(task, circuit):
    """The verifier's full-space error of a circuit, by its own routines and with the arguments verify_circuit
    passes them, so that its time is the verifier's."""
    n_tgt, eps = task["target_qubits"], task["epsilon"]
    V, idx, _ = verify.simulate_isometry(circuit["n_qubits"], n_tgt, errors._tuples(circuit["gates"]))
    return verify.phase_invariant_isometry_error(V, idx, verify.target_unitary(task), accept_below=0.999 * eps,
                                                 reject_above=eps)["achieved_error"]


# The nested grids of the reference: the T1 rows of the fieldnote used (721, 2001, 2001, 2001), the T2 rows this
# default, which takes fewer points.
REFERENCE_LEVELS = (181, 201, 201, 201, 201, 201)


def independent_sector_error(task, circuit, levels=REFERENCE_LEVELS):
    """epsilon_S another way, for C1(a): every column by verify.simulate_isometry, cut afterwards, and the phase
    minimised on the norm itself over nested grids, never through the Gram form."""
    n_tgt = task["target_qubits"]
    V, idx, _ = verify.simulate_isometry(circuit["n_qubits"], n_tgt, errors._tuples(circuit["gates"]))
    cols = columns(task)
    W = np.zeros_like(V)
    W[idx, :] = verify.target_unitary(task)
    Vs, Ws = V[:, cols], W[:, cols]

    def norm(phi):
        return float(np.linalg.norm(Vs - complex(math.cos(phi), math.sin(phi)) * Ws, ord=2))

    # Nested grids, each around the best point of the one before: the norm has kinks where singular values cross, with
    # slopes up to 1 in phi, so a bounded search can stop a few 1e-9 above the minimum (see the fieldnote). The last
    # grid's spacing (7e-11 for the T1 levels, 1.1e-10 for the default) bounds what is left.
    phi, half = 0.0, math.pi
    for points in levels:
        grid = np.linspace(phi - half, phi + half, points)
        phi = float(min(grid, key=norm))
        half = 2 * (grid[1] - grid[0])
    return norm(phi)


# --- the sector-reduced Hamiltonian -----------------------------------------------------------------------------

def _value(pauli, x, n):
    """<x| P |x> for a Z string P on n qubits."""
    mask = sum(1 << (n - 1 - q) for q, ch in enumerate(pauli) if ch == "Z")
    return -1.0 if bin(x & mask).count("1") % 2 else 1.0


def reduced_terms(task):
    """(terms of H', c): the diagonal part of H replaced by the one of least L1 norm, on the same Z strings, that
    equals it on the sector up to c; the identity term takes -c, so H' = H on the sector."""
    from scipy.optimize import linprog

    n = task["system_qubits"]
    terms = [(p, float(c)) for p, c in task["terms"]]
    diag = [(p, c) for p, c in terms if set(p) <= {"I", "Z"} and set(p) != {"I"}]
    if not diag:
        return terms, 0.0
    states = system_states(task)
    A = np.array([[_value(p, x, n) for p, _ in diag] for x in states])
    f = A @ np.array([c for _, c in diag])
    m = len(diag)
    # variables g+ (m), g- (m), c (1): minimise sum g+ + g- subject to A (g+ - g-) - c = f
    cost = np.concatenate([np.ones(2 * m), [0.0]])
    A_eq = np.hstack([A, -A, -np.ones((len(states), 1))])
    res = linprog(cost, A_eq=A_eq, b_eq=f, bounds=[(0, None)] * (2 * m) + [(None, None)], method="highs")
    if res.status != 0:
        raise RuntimeError(res.message)
    g = res.x[:m] - res.x[m:2 * m]
    keep = np.abs(g) > 1e-9
    # refit on the support, so that the equality holds to rounding
    B = np.hstack([A[:, keep], -np.ones((len(states), 1))])
    sol, *_ = np.linalg.lstsq(B, f, rcond=None)
    if np.max(np.abs(B @ sol - f)) > 1e-12:
        raise RuntimeError("the refit does not reproduce the diagonal part on the sector")
    new = dict(zip([p for (p, _), k in zip(diag, keep) if k], sol[:-1]))
    c = float(sol[-1])
    ident = "I" * n
    out, seen_identity = [], False
    for p, coef in terms:
        if p == ident:
            out.append((p, coef - c))
            seen_identity = True
        elif p in dict(diag):
            if p in new and abs(new[p]) > 1e-12:
                out.append((p, float(new[p])))
        else:
            out.append((p, coef))
    if not seen_identity and abs(c) > 0:
        out.insert(0, (ident, -c))
    return out, c


def reduced_task(task):
    terms, _ = reduced_terms(task)
    return {**task, "terms": [[p, c] for p, c in terms]}


def check_reduction(task):
    """||(H' - H) P_sector||, which must vanish, and the L1 norms of the two diagonal parts."""
    n = task["system_qubits"]
    H = hamiltonian_matrix(n, task["terms"])
    Hr = hamiltonian_matrix(n, reduced_task(task)["terms"])
    cols = system_states(task)
    return float(np.linalg.norm((Hr - H)[:, cols], ord=2))


# --- methods and the tuner --------------------------------------------------------------------------------------

def method_parts(name):
    parts = name.split("-")
    return parts[0], parts[1], len(parts) > 2 and parts[2] == "sector"


def builder(task, name):
    """build(synth, steps, precision) -> circuit, for a method name."""
    formula, layout, sector = method_parts(name)
    src = reduced_task(task) if sector else task
    if formula == "L2":
        if task["controlled"] or layout not in LAYERED:
            raise ValueError(f"unknown layered method {name}")

        def build_layered(synth, steps, precision):
            c = b.build_layered_circuit(src, synth, grouping=LAYERED[layout], steps=steps, ancillas=0,
                                        precision=precision)
            return {"task_id": task["id"], "n_qubits": c["n_qubits"], "gates": c["gates"]}

        return build_layered
    if formula not in FORMULAS:
        raise ValueError(f"unknown formula {formula}")
    kw = {}
    if task["controlled"]:
        if layout == "evenodd":
            once = groups.conserved(src)
            done = {p for p, _ in once}
            rest = [(p, float(c)) for p, c in src["terms"] if set(p) != {"I"} and p not in done]
            kw["groups"] = b.split_terms(rest, "even-odd-hopping")
        elif layout != "greedy":
            raise ValueError(f"unknown grouping {layout} for a controlled task")
    else:
        if layout == "paired":
            kw["layer"] = rotations.paired
        elif layout != "plain":
            raise ValueError(f"unknown layer {layout}")

    def build(synth, steps, precision):
        c = formulas.circuit(src, synth, formula=formula, steps=steps, precision=precision, **kw)
        return {**c, "task_id": task["id"]}

    return build


def floor(task, name):
    _, layout, _ = method_parts(name)
    return AXIS_FLOOR if task["controlled"] or layout in ("paired", "pairs") else 0.0


def metric_fn(task, metric):
    if metric == "F":
        return lambda c: errors.error(task, c)
    if metric == "S":
        return lambda c: sector_error(task, c)
    raise ValueError(metric)


def scaled_caps(task, scale):
    """The task with its dense-op cap multiplied by `scale`, for the check of the caps only."""
    if scale == 1:
        return task
    cap = task["max_dense_ops"]
    return {**task, "max_dense_ops": [int(c * scale) for c in cap] if isinstance(cap, list) else int(cap * scale)}


def tune(task, name, metric, log=print, dense_scale=1.0):
    """The cheapest passing circuit of one method under one metric, by the rule of baselines.tune_suzuki.

    Fewest steps whose exact-rotation error passes; at each step count a log-space bisection of
    PRECISION_ROUNDS rounds over one shared precision; more steps until the T-count has risen by over 10%, or has
    not fallen twice in a row. The limit is 0.98 epsilon in the metric tuned. `dense_scale` multiplies the task's
    dense-op cap (a change of method after the criteria, for T2: see the fieldnote).
    """
    capped_task = scaled_caps(task, dense_scale)
    suite = verify.load_suite()
    build, err = builder(task, name), metric_fn(task, metric)
    limit = b.MAX_ERROR_OVER_EPSILON * task["epsilon"]
    low = floor(task, name)
    exact_cache = {}

    def exact(steps):
        if steps not in exact_cache:
            c = build(EXACT, steps, None)
            exact_cache[steps] = err(c), sum(g[0] == "RZ" for g in c["gates"])
        return exact_cache[steps][0] <= limit

    synth = rotations.GridSynth()
    best, worse, steps = None, 0, b._least_steps(exact)
    rows = []
    while steps is not None and worse < 2:
        exact(steps)
        e_formula, n_rot = exact_cache[steps]
        guess = math.log10(math.sqrt(max(limit ** 2 - e_formula ** 2, 0.01 * limit ** 2)) / math.sqrt(n_rot))
        lo, hi, found, capped = guess - 0.8, guess + 0.4, None, False
        for _ in range(b.PRECISION_ROUNDS):
            mid = 0.5 * (lo + hi)
            precision = max(10.0 ** mid, low)
            c = build(synth, steps, precision)
            try:
                _, _, gates = verify.validate_circuit_structure(c, capped_task, suite)
            except ValueError as e:
                log(f"    steps={steps}: {e}")
                capped = True
                break
            if err(c) <= limit:
                lo = mid
                r = verify.count_resources(c["n_qubits"], c["n_qubits"] - task["target_qubits"], gates)
                cost = (r["t_count"], r["t_depth"])
                if found is None or cost < found[0]:
                    found = (cost, steps, precision)
            else:
                hi = mid
            if precision == low and 10.0 ** mid < low:
                break  # the floor: a finer precision would build the same circuit
        if found is None:
            if capped or best is not None:
                break
            log(f"    steps={steps}: no precision passes, formula/eps={e_formula / task['epsilon']:.3f}")
            worse, steps = worse + 0.5, steps + 1
            continue
        log(f"    steps={steps}: precision={found[2]!r} T={found[0][0]} D={found[0][1]} "
            f"formula/eps={e_formula / task['epsilon']:.4f}")
        rows.append({"steps": steps, "precision": found[2], "t_count": found[0][0], "t_depth": found[0][1],
                     "formula_error": e_formula})
        if best is None or found[0] < best[0]:
            best, worse = found, 0
        else:
            worse += 1 if found[0][0] < 1.1 * best[0][0] else 2
        steps += 1
    if best is None:
        return None
    (t_count, t_depth), steps, precision = best
    c = build(rotations.GridSynth(), steps, precision)
    return {"task": task["id"], "method": name, "metric": metric, "dense_scale": dense_scale, "steps": steps,
            "precision": precision,
            "t_count": t_count, "t_depth": t_depth, "error_full": errors.error(task, c),
            "error_sector": sector_error(task, c), "formula_error": exact_cache[steps][0], "tried": rows}


def rebuild(row):
    task = verify.load_task(row["task"])[0]
    return task, builder(task, row["method"])(rotations.GridSynth(), row["steps"], row["precision"])


# --- commands ---------------------------------------------------------------------------------------------------

def spectral_time(evals):
    return float(f"{math.pi / float(evals[-1] - evals[0]):.2g}")


def cmd_sectors(args):
    for key, tid in TASKS.items():
        task = load(tid)
        n = task["system_qubits"]
        H = hamiltonian_matrix(n, task["terms"])
        states = system_states(task)
        full = np.linalg.eigvalsh(H)
        sec = np.linalg.eigvalsh(H[np.ix_(states, states)])
        print(f"{key} {tid}: sector {SECTOR[task['model']][0]}, {len(states)} of {1 << n} system states, "
              f"{len(columns(task))} input columns")
        print(f"  full space: spread {full[-1] - full[0]:.6f}, t = {spectral_time(full)}; ground {full[0]:.8f}")
        print(f"  sector:     spread {sec[-1] - sec[0]:.6f}, t = {spectral_time(sec)}; ground {sec[0]:.8f}; "
              f"task t = {task['t']}, ground_state_energy {task['ground_state_energy']}")


def committed(tid):
    out = []
    for d in sorted((ROOT / "submissions").iterdir()):
        env = d / "submission.json"
        if env.is_file() and [t.split("@")[0] for t in json.loads(env.read_text()).get("task_ids", [])] == [tid]:
            out.append(d)
    return out


def cmd_entries(args):
    for key in [args.task] if args.task else list(TASKS):
        task = load(key)
        U = verify.target_unitary(task)
        print(f"{key} {task['id']}")
        for d in committed(task["id"]):
            circ = verify.parse_circuit_text((d / "circuit.txt").read_bytes())
            c = {"n_qubits": circ["n_qubits"], "gates": circ["gates"]}
            e_f, e_s = full_error(task, c), sector_error(task, c, U_tgt=U)
            r = verify.count_resources(c["n_qubits"], c["n_qubits"] - task["target_qubits"], errors._tuples(c["gates"]))
            print(f"  {d.name:50s} T={r['t_count']:>7,} anc={c['n_qubits'] - task['target_qubits']} "
                  f"eps_F={e_f:.4e} eps_S={e_s:.4e} ratio={e_s / e_f:.3f}", flush=True)


def cmd_reduce(args):
    for key in TASKS:
        task = load(key)
        terms, c = reduced_terms(task)
        old = {p: c0 for p, c0 in task["terms"]}
        diag_old = [(p, c0) for p, c0 in task["terms"] if set(p) <= {"I", "Z"} and set(p) != {"I"}]
        diag_new = [(p, c0) for p, c0 in terms if set(p) <= {"I", "Z"} and set(p) != {"I"}]
        changed = [(p, old.get(p, 0.0), c1) for p, c1 in diag_new if abs(old.get(p, 0.0) - c1) > 1e-12]
        dropped = [p for p, _ in diag_old if p not in dict(diag_new)]
        print(f"{key}: {len(task['terms'])} terms -> {len(terms)}; diagonal strings {len(diag_old)} -> "
              f"{len(diag_new)}, L1 {sum(abs(x) for _, x in diag_old):.6f} -> {sum(abs(x) for _, x in diag_new):.6f}; "
              f"c = {c:.6f}; ||(H' - H) P|| = {check_reduction(task):.2e}")
        print(f"  dropped: {dropped}")
        print(f"  changed: {[(p, round(a, 6), round(x, 6)) for p, a, x in changed]}")


def cmd_formulas(args):
    task = load(args.task)
    U = verify.target_unitary(task)
    names = [f"{f}-{LAYOUTS[args.task][0]}" for f in FORMULAS]
    if args.task == "T1":
        names += [f"{f}-evenodd" for f in FORMULAS]
    for name in names:
        build = builder(task, name)
        for steps in range(1, args.max_steps + 1):
            c = build(EXACT, steps, None)
            e_f, e_s = errors.error(task, c), sector_error(task, c, U_tgt=U)
            per = {blk: sector_error(task, c, block=blk, U_tgt=U) for blk in blocks(task)}
            worst = max(per, key=per.get)
            print(f"{name:14s} steps={steps:2d} eps_F={e_f:.4e} eps_S={e_s:.4e} S/F={e_s / e_f:.3f} "
                  f"worst block {worst} {per[worst]:.4e}", flush=True)
            if e_f < 0.3 * task["epsilon"]:
                break


def cmd_tune(args):
    task = load(args.task)
    t0 = time.time()
    print(f"{args.task} {args.method} metric {args.metric}", flush=True)
    row = tune(task, args.method, args.metric, log=lambda s: print(s, flush=True), dense_scale=args.dense_scale)
    if row is None:
        row = {"task": task["id"], "method": args.method, "metric": args.metric, "dense_scale": args.dense_scale,
               "t_count": None}
    row["seconds"] = round(time.time() - t0, 1)
    print(json.dumps({k: v for k, v in row.items() if k != "tried"}), flush=True)
    if args.out:
        with open(args.out, "a") as fh:
            fh.write(json.dumps(row) + "\n")


def read_rows(path):
    return [json.loads(line) for line in open(path) if line.strip()]


def cmd_check(args):
    rows = [r for r in read_rows(args.rows) if r.get("t_count")]
    worst_a = worst_b = 0.0
    for row in rows:
        task, c = rebuild(row)
        U = verify.target_unitary(task)
        t0 = time.perf_counter()
        e_s = sector_error(task, c, U_tgt=U)
        t_s = time.perf_counter() - t0
        t0 = time.perf_counter()
        e_f = full_error(task, c)
        t_f = time.perf_counter() - t0
        e_i = independent_sector_error(task, c)
        worst_a, worst_b = max(worst_a, abs(e_s - e_i)), max(worst_b, e_s - e_f)
        print(f"{row['method']:18s} {row['metric']} eps_S={e_s:.12e} independent={e_i:.12e} |diff|={abs(e_s - e_i):.1e} "
              f"eps_F={e_f:.6e} S-F={e_s - e_f:+.1e} time S {t_s:.2f}s F {t_f:.2f}s", flush=True)
    print(f"C1(a) largest |prototype - independent| = {worst_a:.2e}; C1(b) largest eps_S - eps_F = {worst_b:+.2e}")


def cmd_report(args):
    from scipy.stats import kendalltau

    rows = read_rows(args.rows)
    for tid, scale in sorted({(r["task"], r.get("dense_scale", 1.0)) for r in rows}):
        table = {(r["method"], r["metric"]): r for r in rows if r["task"] == tid and r.get("dense_scale", 1.0) == scale}
        if args.only and not any(m.startswith(args.only) for m, _ in table):
            continue
        table = {k: v for k, v in table.items() if not args.only or k[0].startswith(args.only)}
        general = sorted({m for m, _ in table if not m.endswith("-sector")})
        print(f"{tid}, dense-op cap x {scale:g}" + (f", methods {args.only}*" if args.only else ""))
        for m in sorted({m for m, _ in table}):
            cells = []
            for metric in ("F", "S"):
                r = table.get((m, metric))
                cells.append("-" if r is None or not r.get("t_count") else
                             f"{r['t_count']:>7,} ({r['steps']} st, D {r['t_depth']:,})")
            print(f"  {m:18s} F: {cells[0]:32s} S: {cells[1]}")
        both = [m for m in general if table.get((m, "F"), {}).get("t_count") and table.get((m, "S"), {}).get("t_count")]
        if len(both) > 1:
            f = [table[(m, "F")]["t_count"] for m in both]
            s = [table[(m, "S")]["t_count"] for m in both]
            tau = kendalltau(f, s).statistic
            win_f, win_s = min(both, key=lambda m: table[(m, "F")]["t_count"]), min(both, key=lambda m: table[(m, "S")]["t_count"])
            best_f = table[(win_f, "F")]["t_count"]
            sec = [r for (m, metric), r in table.items() if metric == "S" and r.get("t_count")]
            best_s = min(sec, key=lambda r: r["t_count"])
            only = [r for r in sec if r["method"].endswith("-sector")]
            gen_s = table[(win_s, "S")]["t_count"]
            print(f"  winner F {win_f}, winner S (general) {win_s}; Kendall tau_b {tau:.3f}")
            print(f"  C2: best under S {best_s['method']} {best_s['t_count']:,} / best under F {best_f:,} = "
                  f"{best_s['t_count'] / best_f:.3f} (go needs <= 0.80)")
            if only:
                bo = min(only, key=lambda r: r["t_count"])
                print(f"  C3(b): best sector-only {bo['method']} {bo['t_count']:,} / best general under S {gen_s:,} = "
                      f"{bo['t_count'] / gen_s:.3f} (needs <= 0.95)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sectors")
    p = sub.add_parser("entries")
    p.add_argument("--task", choices=list(TASKS))
    sub.add_parser("reduce")
    p = sub.add_parser("formulas")
    p.add_argument("--task", choices=list(TASKS), required=True)
    p.add_argument("--max-steps", type=int, default=12)
    p = sub.add_parser("tune")
    p.add_argument("--task", choices=list(TASKS), required=True)
    p.add_argument("--method", required=True)
    p.add_argument("--metric", choices=("F", "S"), required=True)
    p.add_argument("--dense-scale", type=float, default=1.0,
                   help="multiply the dense-op cap (T2 only: 1024 / 400, the cost ratio of the sector check)")
    p.add_argument("--out")
    p = sub.add_parser("check")
    p.add_argument("--rows", required=True)
    p = sub.add_parser("report")
    p.add_argument("rows")
    p.add_argument("--only", help="only the methods whose name starts with this, such as L2")
    args = ap.parse_args()
    {"sectors": cmd_sectors, "entries": cmd_entries, "reduce": cmd_reduce, "formulas": cmd_formulas,
     "tune": cmd_tune, "check": cmd_check, "report": cmd_report}[args.cmd](args)


if __name__ == "__main__":
    main()
