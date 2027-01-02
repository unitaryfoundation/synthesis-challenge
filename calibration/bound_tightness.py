"""Generate or check the bound-tightness summary of every task checked by a bound (#523, #654).

    uv run --frozen python calibration/bound_tightness.py --check     # exit 1 if the file is stale
    uv run --frozen python calibration/bound_tightness.py --write     # rebuild it from the stored measurements
    uv run --frozen python calibration/bound_tightness.py --measure   # take the stale measurements again (heavy)

Two measurements are taken for each task, and stored in calibration/bound_tightness.json:

- `max_expansion_order_at_work_cap`: the highest expansion order at which the task's reference formula (its
  committed fourth-order Suzuki baseline, or its only baseline) fits `max_work`. Each order is tried with the
  verifier's own `certified.certify`, from the formula's own order up to `certified.MAX_ORDER`, and the work it
  took is kept in `work_by_expansion_order`. Another formula can fit a higher order: fewer factors take less work.
- `bound_over_exact_ratio`, on tasks without mixtures: the certified formula bound over the exact error, on a small
  instance of the same model (`small_instance`) with the reference formula's splitting, groups, middle group,
  expansion order and patch windows, at the task's own t and epsilon. It is taken at the fewest steps whose exact
  error is within epsilon and at the fewest whose bound is. The exact error is the spectral norm of the difference
  of dense matrices. A channel task (`-mixed`) has no unitary ratio: its row says "channel_check".

A measurement is stored under a hash of its inputs: the task's file, the reference formula, verify/certified.py and
MEASURE_VERSION. `--check` fails when a stored hash no longer matches; `--measure` then takes again only the
measurements whose inputs changed (`--all` takes every one again). Measuring every task takes hours: run it through
a queue, not in an interactive session.
"""

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import math
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SUITE_PATH = ROOT / "suite" / "suite.json"
TASKS_DIR = ROOT / "suite" / "tasks"
OUT_PATH = ROOT / "calibration" / "bound_tightness.json"
CERTIFIED_PATH = ROOT / "verify" / "certified.py"

sys.path.insert(0, str(ROOT / "verify"))
sys.path.insert(0, str(ROOT / "baselines"))
sys.path.insert(0, str(ROOT / "suite" / "generate"))
import baselines  # noqa: E402
import certified  # noqa: E402

# Bump when the way a measurement is taken changes, so that every stored one is taken again.
MEASURE_VERSION = 1
HASH_KEY = "certified_py_sha256"
MEASURED_KEYS = ("inputs_sha256", "measured_on", "max_expansion_order_at_work_cap", "work_by_expansion_order",
                 "bound_over_exact_ratio", "small_instance")
RERUN = "uv run --frozen python calibration/bound_tightness.py"


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def certified_sha256():
    return _sha256(CERTIFIED_PATH.read_bytes())


def without_hash(report):
    """The report minus the recorded verify/certified.py hash."""
    return {k: v for k, v in report.items() if k != HASH_KEY}


def bound_tasks(suite):
    return [t for t in suite["tasks"] if t.get("check") == "bound"]


def is_mixed(task):
    """A task whose target is a channel. Its fields say so; its id does not (the mixed-field Ising chain is unitary)."""
    return bool(task.get("mixtures"))


def load_task(task_id, suite=None):
    """The task's file, over its entry in suite.json (which alone holds a lattice's committed field)."""
    suite = suite or json.loads(SUITE_PATH.read_text(encoding="utf-8"))
    entry = next(t for t in suite["tasks"] if t["id"] == task_id)
    return {**entry, **json.loads((TASKS_DIR / f"{task_id}.json").read_text(encoding="utf-8"))}


def reference_formula(suite, task_id):
    """(baseline id, its submission.json) of the task's reference formula: its fourth-order Suzuki baseline, else
    its first baseline in suite order."""
    found = []
    for sid in suite["baselines"]:
        path = ROOT / "submissions" / sid / "submission.json"
        if not path.is_file():
            continue
        env = json.loads(path.read_text(encoding="utf-8"))
        if any(i.split("@")[0] == task_id for i in env.get("task_ids", [])):
            found.append((sid, env))
    if not found:
        raise SystemExit(f"{task_id}: no committed baseline to measure")
    return next(((sid, env) for sid, env in found if env.get("recipe", {}).get("order") == 4), found[0])


def inputs_sha256(task_id, sid):
    """The hash a measurement of this task is stored under."""
    h = hashlib.sha256()
    for part in ((TASKS_DIR / f"{task_id}.json").read_bytes(), (ROOT / "submissions" / sid / "circuit.txt").read_bytes(),
                 CERTIFIED_PATH.read_bytes(), str(MEASURE_VERSION).encode()):
        h.update(_sha256(part).encode())
    return h.hexdigest()


# --- the highest expansion order that fits max_work ---

def measure_orders(task, circuit_text):
    """({order: work, or "over the cap"}, the highest order that fits or None), by certified.certify at each order.

    The work of the expansion grows with its order, so the first order over the cap ends the scan.
    """
    f = certified.parse(circuit_text, "reference formula")["formula"]
    work, best = {}, None
    for order in range(f.order, certified.MAX_ORDER + 1):
        trial = certified.Formula(f.steps, order, f.factors, f.blocks, f.placements)
        try:
            work[str(order)] = certified.certify(trial, task)["work"]
        except certified.WorkCap:
            work[str(order)] = "over the cap"
            break
        best = order
    return work, best


# --- bound over exact error on a small instance ---

def small_instance(task):
    """(description, terms) of a small instance of the task's model, at most 10 qubits; (None, None) if none."""
    import build_suite as bs
    model, field = task["model"], task.get("field")
    if model == "heisenberg_chain":
        return "open chain of 10 qubits, the task's first 10 fields", bs.heisenberg_1d(10, fields=field[:10])
    if model == "heisenberg_ring":
        return "ring of 10 qubits, the task's first 10 fields", bs.heisenberg_ring(10, fields=field[:10])
    if model == "hubbard_chain":
        return "open chain of 5 sites, 10 qubits", bs.FAMILY_BUILDERS["hubbard_chain"]({"size": 10})
    if model == "ising_mixed_chain":
        return "open chain of 10 qubits", bs.ising_mixed_chain(10, **bs.ISING_MIXED)
    if model == "tfim_grid":
        return "3 x 3 lattice, 9 qubits", bs.tfim_grid(3, 3, J=1.0, g=3.0)
    if model in ("heisenberg_grid", "heisenberg_grid_10x10"):
        return "3 x 3 lattice, 9 qubits, the task's first 9 fields", bs.heisenberg_grid(3, 3, fields=field[:9])
    if model == "hubbard_grid":
        return "2 x 2 sites, 8 qubits", bs.hubbard_grid(2, 2, t_hop=1.0, U=bs.HUBBARD_GRID_U)
    if model == "hubbard_honeycomb":
        return "2 x 2 sites of the brick wall, 8 qubits", bs.hubbard_honeycomb(2, 2, t_hop=1.0,
                                                                               U=bs.HUBBARD_HONEYCOMB_U)
    if model in ("schwinger_truncated", "schwinger_truncated_t14"):
        return "5 sites, 10 qubits", bs.schwinger_truncated(5)
    if model == "hubbard_kagome_open":
        return "one open triangle of the kagome lattice (3 sites), 6 qubits", bs.hubbard_kagome(1, periodic=False)
    return None, None


def _pauli_action(n, x, z):
    """(src, phase) with (P U)[k] = phase[k] * U[src[k]], for the Pauli string of masks x, z (Y = i X Z) on n qubits.

    P |b> = i^{|x & z|} (-1)^{|z & b|} |b ^ x>, so row k of P U is that phase at b = k ^ x times row k ^ x of U.
    """
    import numpy as np
    src = np.arange(1 << n) ^ x
    phase = (1j) ** ((x & z).bit_count() % 4) * (1 - 2 * (np.bitwise_count(src & z).astype(np.int64) % 2))
    return src, phase


def _dense_h(n, H):
    import numpy as np
    out = np.zeros((1 << n, 1 << n), dtype=complex)
    k = np.arange(1 << n)
    for (x, z), c in H.items():
        src, phase = _pauli_action(n, x, z)
        out[k, src] += c * phase
    return out


def _dense_step(n, factors):
    """e^{-i B_K} ... e^{-i B_1} as a dense matrix, each B_k a group of commuting terms (x, z, c, word)."""
    import numpy as np
    U = np.eye(1 << n, dtype=complex)
    for fac in factors:
        for x, z, c, _ in fac:
            src, phase = _pauli_action(n, x, z)
            U = math.cos(c) * U - 1j * math.sin(c) * (phase[:, None] * U[src])
    return U


def _fewest(ok, limit=1 << 20):
    """The fewest steps r >= 1 with ok(r), by doubling and then bisection: the errors fall as r grows."""
    hi = 1
    while not ok(hi):
        hi *= 2
        if hi > limit:
            return None
    lo = hi // 2
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if ok(mid) else (mid, hi)
    return hi


def measure_ratio(task, recipe):
    """{"bound_over_exact_ratio": {min, max}, "small_instance": {...}} on a small instance of the task's model."""
    import numpy as np
    what, terms = small_instance(task)
    if terms is None:
        return {"bound_over_exact_ratio": None, "small_instance": None}
    n = len(terms[0][0])
    small = {"id": f"{task['id']} (small instance)", "model": task["model"], "terms": [[p, float(c)] for p, c in terms],
             "t": task["t"], "epsilon": task["epsilon"], "target_qubits": n, "max_work": 10 ** 12}
    if task.get("patch_windows"):
        small["patch_windows"] = task["patch_windows"]
    middle = min(recipe["middle"], len(baselines.certified_groups(small, recipe["grouping"], 0)) - 1)
    H_full = certified.hamiltonian(small)
    vals, vecs = np.linalg.eigh(_dense_h(n, H_full))
    U_exact = (vecs * np.exp(-1j * vals)) @ vecs.conj().T
    windows = certified.patch_windows(small)
    cache = {}

    def errors(r):
        """(certified formula bound, exact error, expansion order) at r steps."""
        if r not in cache:
            f = baselines.certified_formula(small, None, order=recipe["order"], grouping=recipe["grouping"],
                                            middle=middle, steps=r, precision=None)
            factors = [{(x, z): c for x, z, c, _ in fac} for fac in f.factors]
            H = {k: c / r for k, c in H_full.items()}
            bound = r * certified.formula_bound(factors, H, f.order, certified._Work(small["max_work"]),
                                                certified.hamiltonian_error(small, r), windows)
            exact = float(np.linalg.norm(np.linalg.matrix_power(_dense_step(n, f.factors), r) - U_exact, 2))
            cache[r] = (bound, exact, f.order)
        return cache[r]

    eps = task["epsilon"]
    at = {}
    for name, r in (("at_exact_steps", _fewest(lambda r: errors(r)[1] <= eps)),
                    ("at_bound_steps", _fewest(lambda r: errors(r)[0] <= eps))):
        bound, exact, order = errors(r)
        at[name] = {"steps": r, "bound": float(f"{bound:.4g}"), "exact": float(f"{exact:.4g}"),
                    "bound_over_exact": round(bound / exact, 2)}
    ratios = [v["bound_over_exact"] for v in at.values()]
    return {
        "bound_over_exact_ratio": {"min": min(ratios), "max": max(ratios)},
        "small_instance": {"lattice": what, "qubits": n, "formula_order": recipe["order"],
                           "grouping": recipe["grouping"], "middle": middle, "expansion_order": order,
                           "patch_windows": small.get("patch_windows"), **at},
    }


def measure_task(task_id, sid, env, suite):
    """Every measurement of one task, with the hash of its inputs."""
    task = load_task(task_id, suite)
    circuit = (ROOT / "submissions" / sid / "circuit.txt").read_text(encoding="utf-8")
    out = {"inputs_sha256": inputs_sha256(task_id, sid), "measured_on": dt.date.today().isoformat(),
           "bound_over_exact_ratio": None, "small_instance": None}
    if not is_mixed(task):
        try:
            out.update(measure_ratio(task, env["recipe"]))
        except Exception as e:  # noqa: BLE001 - one model's small instance failing leaves the others to measure
            out["small_instance"] = {"error": f"{type(e).__name__}: {e}"}
        print(f"[ratio] {task_id}: {out['bound_over_exact_ratio']}", file=sys.stderr, flush=True)
    out["work_by_expansion_order"], out["max_expansion_order_at_work_cap"] = measure_orders(task, circuit)
    print(f"[order] {task_id}: {out['work_by_expansion_order']}", file=sys.stderr, flush=True)
    return task_id, out


# --- the report ---

def load_stored(path=None):
    """{task id: its stored measurements}, from the committed file."""
    path = path or OUT_PATH
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {t["task_id"]: {k: t.get(k) for k in MEASURED_KEYS} for t in data.get("tasks", []) if t.get("inputs_sha256")}


def build_report(suite=None, stored=None):
    """The report from the suite and the stored measurements. A task whose measurement is missing, or was taken on
    other inputs, gets none: its measured fields are null."""
    if suite is None:
        suite = json.loads(SUITE_PATH.read_text(encoding="utf-8"))
    if stored is None:
        stored = load_stored()
    tasks = []
    for t in bound_tasks(suite):
        sid, _ = reference_formula(suite, t["id"])
        m = stored.get(t["id"])
        if m is None or m.get("inputs_sha256") != inputs_sha256(t["id"], sid):
            m = {k: None for k in MEASURED_KEYS}
        if is_mixed(t):
            status = "channel_check"
        elif m["bound_over_exact_ratio"] is not None:
            status = "measured"
        else:
            status = "not measured"
        tasks.append({
            "task_id": t["id"],
            "model": t.get("model"),
            "patch_windows": t.get("patch_windows"),
            "max_work": t.get("max_work"),
            "max_terms": t.get("max_terms"),
            "reference_formula": f"submissions/{sid}/",
            "ratio_status": status,
            **{k: m[k] for k in MEASURED_KEYS},
        })
    return {HASH_KEY: certified_sha256(), "measure_version": MEASURE_VERSION, "tasks": tasks}


def stale_tasks(report):
    """Task ids without a current measurement."""
    return [t["task_id"] for t in report["tasks"] if t["inputs_sha256"] is None]


def dumps(report):
    return json.dumps(report, indent=1, sort_keys=True) + "\n"


def measure(suite, stored, *, everything=False, workers=1, only=None):
    """The stored measurements, with the stale ones (or all, or those of `only`) taken again."""
    todo = []
    for t in bound_tasks(suite):
        if only and t["id"] not in only:
            continue
        sid, env = reference_formula(suite, t["id"])
        m = stored.get(t["id"])
        if everything or only or m is None or m.get("inputs_sha256") != inputs_sha256(t["id"], sid):
            todo.append((t["id"], sid, env, suite))
    print(f"measuring {len(todo)} task(s), {workers} at a time", file=sys.stderr, flush=True)
    stored = dict(stored)
    with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, workers)) as ex:
        for fut in concurrent.futures.as_completed([ex.submit(measure_task, *item) for item in todo]):
            tid, out = fut.result()
            stored[tid] = out
            OUT_PATH.write_text(dumps(build_report(suite, stored)), encoding="utf-8")  # progress survives a stop
    return stored


def check(suite=None):
    """(exit code, message) of --check."""
    rel = "calibration/bound_tightness.json"
    if not OUT_PATH.is_file():
        return 1, f"{rel} is missing; run `{RERUN} --measure`"
    report = build_report(suite)
    stale = stale_tasks(report)
    if stale:
        return 1, (f"{rel}: the measurements of {', '.join(stale)} are missing or were taken on other inputs (the "
                   f"task file, the reference formula or verify/certified.py); run `{RERUN} --measure` (it takes "
                   "hours: run it through a queue)")
    if json.loads(OUT_PATH.read_text(encoding="utf-8")) != report:
        return 1, f"{rel} is out of date; run `{RERUN} --write`"
    return 0, f"ok: {len(report['tasks'])} bound-checked tasks match {rel}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="rebuild the file from the stored measurements")
    mode.add_argument("--check", action="store_true", help="exit 1 if the file is stale")
    mode.add_argument("--measure", action="store_true", help="take the stale measurements again (heavy)")
    ap.add_argument("--all", action="store_true", help="with --measure: take every measurement again")
    ap.add_argument("--task", action="append", help="with --measure: only this task, taken again (repeatable)")
    ap.add_argument("--workers", type=int, default=1, help="with --measure: tasks measured at once")
    args = ap.parse_args(argv)
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    suite = json.loads(SUITE_PATH.read_text(encoding="utf-8"))
    rel = OUT_PATH.relative_to(ROOT)
    if args.check:
        code, message = check(suite)
        print(message, file=sys.stderr if code else sys.stdout)
        return code
    if args.measure:
        stored = measure(suite, load_stored(), everything=args.all, workers=args.workers, only=args.task)
    else:
        stored = load_stored()
    report = build_report(suite, stored)
    OUT_PATH.write_text(dumps(report), encoding="utf-8")
    stale = stale_tasks(report)
    print(f"wrote {len(report['tasks'])} bound-checked tasks to {rel}"
          + (f"; {len(stale)} without a current measurement: run `{RERUN} --measure`" if stale else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
