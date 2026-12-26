"""Calibrate each task's caps against the 60 s verification budget.

The verifier's cost has three parts, measured separately per task at its
worst-case width (target qubits plus the full ancilla cap):

  - per monomial gate: CNOT, CZ and 1-qubit runs without H only update an
    index permutation and integer phases, at O(2^n) cost;
  - per dense op: a 1-qubit run containing H folds the pending permutation and
    phases into the dense state and applies a 2x2 matrix, a few full passes
    over the 2^n x 2^n_target array. Measured with a permutation and phases
    pending before every H, the worst case;
  - the error computation on its slowest path, the extended phase search that a
    circuit close to epsilon can force (clear passes and clear failures are
    settled faster, by the eigenphase upper bound or the certified lower bound).

A cap on gates alone must assume every other gate is a dense op. The script
reports that gate cap, and also the dense-op cap that fits the budget together
with the task's draft gate cap. The `dense_ops` count is exact and deterministic:
the number of maximal runs of 1-qubit gates on one qubit (no two-qubit gate on
that qubit in between) that contain an H.

The official caps are measured on the pinned GitHub Actions `ubuntu-24.04`
runner, never on a workstation or the cluster. Whether a run happened there is
read from the runner's environment (`GITHUB_ACTIONS`, `RUNNER_ENVIRONMENT`,
`ImageOS`), never declared on the command line, and the output JSON records
the runner image and its version, since `ubuntu-24.04` is a moving image.

The script exits 1, after printing a `::error::` line for each, when a task's
draft dense-op cap does not fit the budget with its draft gate cap.

Members of a family are measured like tasks. A family entry is verified one
member after another within one 10-minute pull-request check, so the script also
adds up each family's worst case at its draft caps, and fails if that is over
--family-budget. For a task over Clifford+Rz the gate streams use RZ instead of T.

A task checked by a bound (verify/certified.py) has no circuit to time. Its cap
is on the units of work the bound may take, so the script runs a fourth-order
formula over the task's own terms, expanded to the highest order, until it
reaches the draft cap, and times that. It reports the work a second buys and
the cap that fits --bound-budget with 20% to spare.

A task with "mixtures": true adds the work of its mixtures (verify/mixtures.py): the 2x2 product of every letter of
every element, and per mixture its polar factor and its delta. On a simulated task every letter counts towards the
gate cap and every mixture sits in a dense op, so the worst case adds the gate cap times the cost of a letter and
the dense-op cap times the cost of a mixture. On a task checked by a bound the letters are limited only by the size
cap of the file, one byte a letter at most, and the worst case adds that many letters.

    python calibration/calibrate_caps.py [--budget 60] [--family-budget 480] [--only TEXT] [--out caps.json]
"""

import argparse
import json
import os
import pathlib
import platform
import time

import numpy as np

import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "verify"))
import certified  # noqa: E402
import mixtures  # noqa: E402
import verify  # noqa: E402

HERE = pathlib.Path(__file__).parent.resolve()


def _sim_seconds(n, n_tgt, circ):
    gates = [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in circ["gates"]]
    t0 = time.perf_counter()
    _, _, cost = verify.simulate_isometry(n, n_tgt, gates)
    return time.perf_counter() - t0, cost


def _error_seconds(task, U, n):
    """Slowest error computation: the extended phase search on a near-identity isometry."""
    dim_tgt = 1 << task["target_qubits"]
    V = np.zeros((1 << n, dim_tgt), dtype=np.complex128)
    idx = np.arange(dim_tgt) << (n - task["target_qubits"])
    V[idx, np.arange(dim_tgt)] = 1.0
    t0 = time.perf_counter()
    verify.phase_invariant_isometry_error(V, idx, U)  # no shortcuts: extended search
    return time.perf_counter() - t0


def _rotation(task, q):
    """One non-Clifford gate of the task's gate set on qubit q."""
    return ["RZ", q, 0.3] if verify.task_gate_set(task) == verify.CLIFFORD_RZ else ["T", q]


def monomial_stream(task, n, n_gates):
    gates, k = [], 0
    while len(gates) < n_gates:
        a, b = k % n, (k + 1) % n
        gates += [["CNOT", a, b], _rotation(task, b), ["CZ", b, a]]
        k += 1
    return {"submission_id": "cal-monomial", "task_id": task["id"], "n_qubits": n, "gates": gates[:n_gates]}


def dense_stream(task, n, n_dense):
    gates = []
    for k in range(n_dense):
        a, b = k % n, (k + 1) % n
        gates += [["H", a], ["CNOT", a, b], _rotation(task, b)]
    return {"submission_id": "cal-dense", "task_id": task["id"], "n_qubits": n, "gates": gates}


def max_dense_ops(n_gates, n_qubits):
    """The most dense ops a circuit of n_gates gates on n_qubits qubits can have.

    A dense op is a maximal run of 1-qubit gates containing an H, closed by a
    2-qubit gate on its qubit or by the end of the circuit. Each needs an H of
    its own; each 2-qubit gate closes at most two runs, and the end closes at
    most one per qubit. With k two-qubit gates the count is at most
    min(2k + n_qubits, n_gates - k), largest at k = (n_gates - n_qubits) / 3:
    (2 * n_gates + n_qubits) / 3. "H a; H b; CNOT a b", repeated, attains it.
    """
    return min(n_gates, (2 * n_gates + n_qubits) // 3)


def gate_cap_without_dense_cap(spare_seconds, per_dense, per_mono, n_qubits):
    """The largest gate cap that keeps the worst case within spare_seconds with no dense-op cap.

    Charges the worst mix: as many dense ops as max_dense_ops allows, the
    remaining gates as monomial gates.
    """
    lo, hi = 0, int(spare_seconds / per_mono) + 1
    while lo < hi:  # largest g with cost(g) <= spare
        g = (lo + hi + 1) // 2
        d = max_dense_ops(g, n_qubits)
        if d * per_dense + (g - d) * per_mono <= spare_seconds:
            lo = g
        else:
            hi = g - 1
    return lo


PINNED_IMAGE_OS = "ubuntu24"


def bound_formula(task):
    """A fourth-order formula over the task's terms, in greedy commuting groups, with empty words."""
    groups = []
    for pauli, c in task["terms"]:
        x = sum(1 << q for q, ch in enumerate(pauli) if ch in "XY")
        z = sum(1 << q for q, ch in enumerate(pauli) if ch in "ZY")
        if not x | z:
            continue
        for g in groups:
            if not any(certified._anticommute(x, z, a, b) for a, b, _ in g):
                g.append((x, z, c * task["t"]))
                break
        else:
            groups.append([(x, z, c * task["t"])])
    p = 1 / (4 - 4 ** (1 / 3))
    factors = []
    for w in (p, p, 1 - 4 * p, p, p):
        for k in [*range(len(groups)), *reversed(range(len(groups)))]:
            factors.append([(x, z, c * w / 2, "") for x, z, c in groups[k]])
    return certified.Formula(1, certified.MAX_ORDER, factors)


def bound_seconds(task):
    """(seconds, units of work) of the bound on bound_formula, stopped at the task's draft cap."""
    formula = bound_formula(task)
    work = certified._Work(task["max_work"])
    start = time.perf_counter()
    try:
        certified.formula_bound([{(x, z): c for x, z, c, _ in f} for f in formula.factors],
                                certified.hamiltonian(task), formula.order, work)
    except certified.WorkCap:
        pass
    return time.perf_counter() - start, min(work.done, task["max_work"])


def patch_rate(task, nesting=4):
    """(seconds, units of work) of patch norms over the task's windows (verify/certified.py), or None without them.

    The operator is a nested commutator of the task's groups with its Hamiltonian, as local as a row of the
    expansion. The bound's work cap counts these units with the expansion's, so the cap that fits is set by the
    slower of the two rates.
    """
    windows = certified.patch_windows(task)
    if not windows:
        return None
    formula = bound_formula(task)
    H = certified.hamiltonian(task)
    op, work = dict(H), certified._Work(10 ** 15)
    for factor in formula.factors[:nesting]:
        B = {(x, z): c for x, z, c, _ in factor}
        nxt, _, _ = certified._commutator(B, op, certified._Work(10 ** 15), certified._weight(B))
        op = certified._add(nxt, H)[0]
    start = time.perf_counter()
    for _ in range(2):
        certified.patch_norm(op, windows, work)
    return time.perf_counter() - start, work.done


def mixture_costs(n_mixtures=200, elements=4, length=250):
    """(seconds per letter, seconds per mixture) of the mixtures' part of a check: the letters' 2x2 products, then the
    polar factor and delta of each mixture, measured on mixtures of `elements` random words of `length` letters."""
    rng = np.random.default_rng(366)
    mixes = [mixtures.from_pairs([[int(rng.integers(1, 2 ** 40)), "".join(rng.choice(list("HSTt"), size=length))]
                                  for _ in range(elements)]) for _ in range(n_mixtures)]
    start = time.perf_counter()
    for m in mixes:
        for _, w in m:
            mixtures.matrix(w)
    letters = time.perf_counter() - start
    start = time.perf_counter()
    for m in mixes:
        W = verify.mixture_polar(m)
        mixtures.delta(tuple(complex(x) for x in W.ravel()), m)
        mixtures.slack(m)
    whole = time.perf_counter() - start
    per_letter = letters / (n_mixtures * elements * length)
    # The polar factor and delta compute every element's matrix again, so the rest is what a mixture adds on its own.
    return per_letter, max(whole - 2 * letters, 0.0) / n_mixtures


def runner_details(environ=None):
    """Where this run happened, read from the environment GitHub Actions sets."""
    env = os.environ if environ is None else environ
    return {
        "github_actions": env.get("GITHUB_ACTIONS") == "true",
        "runner_environment": env.get("RUNNER_ENVIRONMENT"),
        "runner_os": env.get("RUNNER_OS"),
        "runner_arch": env.get("RUNNER_ARCH"),
        "image_os": env.get("ImageOS"),
        "image_version": env.get("ImageVersion"),
    }


def is_pinned_runner(details):
    """True only on a GitHub-hosted runner of the pinned ubuntu-24.04 image."""
    return (details["github_actions"] and details["runner_environment"] == "github-hosted"
            and details["image_os"] == PINNED_IMAGE_OS)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=float, default=60.0)
    ap.add_argument("--monomial-sample", type=int, default=30000)
    ap.add_argument("--dense-sample", type=int, default=300)
    ap.add_argument("--family-budget", type=float, default=480.0,
                    help="seconds for all members of a family together; the pull-request check stops at 600")
    ap.add_argument("--bound-budget", type=float, default=300.0,
                    help="seconds for the bound of a task that is checked by one; the pull-request check stops at 600")
    ap.add_argument("--only", default="", help="measure only the tasks and members whose id contains this text")
    ap.add_argument("--out", help="write the measurements as JSON")
    args = ap.parse_args(argv)

    suite = verify.load_suite()
    rows, totals, bound_rows = [], {}, []
    per_letter, per_mixture = mixture_costs() if any(t.get("mixtures") for t in suite["tasks"]) else (0.0, 0.0)
    families = {m["task_id"]: f["id"] for f in suite.get("families", []) for m in f["members"]}
    for tid in [*(t["id"] for t in suite["tasks"]), *families]:
        if args.only not in tid:
            continue
        task, _ = verify.load_task(tid)
        if task.get("check") == "bound":
            seconds, units = bound_seconds(task)
            # The mixtures' letters, at most one a byte of the largest file, each read twice (matrix, then delta).
            extra = 3 * per_letter * verify.MAX_CIRCUIT_BYTES if task.get("mixtures") else 0.0
            rate = expansion_rate = units / seconds
            patch = patch_rate(task)
            if patch:
                # The cap counts the windows' units with the expansion's: a cap's worth at the slower of the two rates.
                rate = min(expansion_rate, patch[1] / patch[0])
                seconds = max(seconds, task["max_work"] / rate)
            fits = int(0.8 * (args.bound_budget - extra) * rate)
            bound_rows.append({"task": tid, "draft_work_cap": task["max_work"], "work_done": units,
                               "seconds_at_draft_cap": round(seconds + extra, 1),
                               **({"mixture_seconds_at_size_cap": round(extra, 1)} if task.get("mixtures") else {}),
                               "work_units_per_second": round(rate),
                               **({"expansion_units_per_second": round(expansion_rate),
                                   "patch_units_per_second": round(patch[1] / patch[0]),
                                   "patch_seconds_measured": round(patch[0], 1)} if patch else {}),
                               "work_cap_within_budget": fits,
                               "draft_work_cap_fits": seconds + extra <= args.bound_budget})
            seconds += extra
            print(f"{tid}: bound stopped at {units} units of work | {rate:.0f} units/s"
                  f"{f' (expansion {expansion_rate:.0f}, windows {patch[1] / patch[0]:.0f})' if patch else ''} | "
                  f"{seconds:.1f} s at the cap | cap within {args.bound_budget:g} s, with 20% to spare: {fits} "
                  f"(draft {task['max_work']}: {'fits' if seconds <= args.bound_budget else 'DOES NOT FIT'})", flush=True)
            continue
        U = verify.target_unitary(task)
        caps = task["max_dense_ops"]
        # One dense-op cap is measured at full width; a list has one cap per ancilla count.
        widths = [(task["max_ancillas"], caps)] if isinstance(caps, int) else list(enumerate(caps))
        worst = 0.0
        for n_anc, draft in widths:
            n = task["target_qubits"] + n_anc
            t_base = _error_seconds(task, U, n)
            t_mono, c_mono = _sim_seconds(n, task["target_qubits"], monomial_stream(task, n, args.monomial_sample))
            assert c_mono["dense_ops"] == 0
            t_dense, c_dense = _sim_seconds(n, task["target_qubits"], dense_stream(task, n, args.dense_sample))
            assert c_dense["dense_ops"] == args.dense_sample

            per_mono = t_mono / args.monomial_sample
            per_dense = max(t_dense - 2 * args.dense_sample * per_mono, 0.0) / args.dense_sample
            spare = args.budget - t_base
            gate_cap_alone = gate_cap_without_dense_cap(spare, per_dense, per_mono, n)
            # A mixture's letters each count towards the gate cap, and each mixture sits in a dense op.
            mix_letter, mix_each = (3 * per_letter, per_mixture) if task.get("mixtures") else (0.0, 0.0)
            dense_cap = int((spare - task["max_gates"] * (per_mono + mix_letter)) / (per_dense + mix_each))
            seconds = t_base + task["max_gates"] * (per_mono + mix_letter) + draft * (per_dense + mix_each)
            worst = max(worst, seconds)
            rows.append({
                "task": task["id"], "family": families.get(tid), "ancillas": n_anc, "total_qubits": n,
                "error_computation_worst_s": round(t_base, 3),
                "per_monomial_gate_us": round(per_mono * 1e6, 2),
                "per_dense_op_ms": round(per_dense * 1e3, 3),
                "draft_gate_cap": task["max_gates"],
                "gate_cap_without_dense_cap": gate_cap_alone,
                "dense_op_cap_with_draft_gate_cap": dense_cap,
                "draft_dense_op_cap": draft,
                "draft_dense_op_cap_fits": draft <= dense_cap,
                **({"per_mixture_letter_us": round(3 * per_letter * 1e6, 3), "per_mixture_ms": round(per_mixture * 1e3, 3)}
                   if task.get("mixtures") else {}),
                "worst_case_s_at_draft_caps": round(seconds, 1),
            })
            print(f"{task['id']}: {n} qubits | error computation (worst) {t_base:.2f} s | "
                  f"{per_mono * 1e6:.1f} us/monomial gate | {per_dense * 1e3:.2f} ms/dense op | "
                  f"gate cap alone {gate_cap_alone} | dense-op cap with {task['max_gates']} gates: {dense_cap} "
                  f"(draft {draft}: {'fits' if draft <= dense_cap else 'DOES NOT FIT'})",
                  flush=True)
        if tid in families:
            totals[families[tid]] = totals.get(families[tid], 0.0) + worst
    for fid, total in totals.items():
        print(f"{fid}: {total:.0f} s in the worst case for all measured members, "
              f"{'within' if total <= args.family_budget else 'OVER'} the {args.family_budget:g} s family budget", flush=True)
    runner = runner_details()
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps({
            "budget_seconds": args.budget,
            "machine": platform.machine(), "processor": platform.processor(),
            "python": platform.python_version(), "pinned_runner": is_pinned_runner(runner),
            "runner": runner, "family_budget_seconds": args.family_budget, "family_worst_case_s": totals,
            "bound_budget_seconds": args.bound_budget, "bound_rows": bound_rows,
            "rows": rows}, indent=1) + "\n")
    misfits = [r for r in rows if not r["draft_dense_op_cap_fits"]]
    for r in misfits:
        print(f"::error::{r['task']}: draft dense-op cap {r['draft_dense_op_cap']} does not fit the "
              f"{args.budget:g} s budget with the draft gate cap {r['draft_gate_cap']} "
              f"(at most {r['dense_op_cap_with_draft_gate_cap']})", flush=True)
    over = [f for f, total in totals.items() if total > args.family_budget]
    for fid in over:
        print(f"::error::{fid}: the members together take {totals[fid]:.0f} s in the worst case, over the "
              f"{args.family_budget:g} s family budget", flush=True)
    slow = [r for r in bound_rows if not r["draft_work_cap_fits"]]
    for r in slow:
        print(f"::error::{r['task']}: the bound takes {r['seconds_at_draft_cap']} s at the draft work cap "
              f"{r['draft_work_cap']}, over the {args.bound_budget:g} s budget (at most {r['work_cap_within_budget']})",
              flush=True)
    return 1 if misfits or over or slow else 0


if __name__ == "__main__":
    sys.exit(main())
