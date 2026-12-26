"""Is a 2D Heisenberg model on an open 6 x 6 lattice ready to be a task under the certified bound?

    uv run --frozen --group dev python spikes/heisenberg_2d.py census
    uv run --frozen --group dev python spikes/heisenberg_2d.py work --grouping letters --order 4 bm4
    uv run --frozen --group dev python spikes/heisenberg_2d.py work --grouping colours --order 4 --perm all
    uv run --frozen --group dev python spikes/heisenberg_2d.py work --grouping letters --order 4x2 --perm 012
    uv run --frozen --group dev python spikes/heisenberg_2d.py tune --grouping letters --order bm4 --perm 012 021 201
    uv run --frozen --group dev python spikes/heisenberg_2d.py exact
    uv run --frozen --group dev python spikes/heisenberg_2d.py chain

For fieldnotes/2026-12-26-heisenberg-6x6-pilot.md. Not trusted code: nothing in verify/ imports it.

    H = sum_<ab> (X_a X_b + Y_a Y_b + Z_a Z_b) + sum_a h_a Z_a on an open rows x cols lattice, qubit cols r + c,

with the bonds in the order of grid_bonds and the field from heisenberg_field, both of suite/generate/build_suite.py.
Two groupings: "letters" (XX bonds, YY bonds, ZZ bonds with the field) and "colours" (four colours of disjoint bonds,
then the field). The bound is verify/certified.py as it stands, the tuning baselines.tune_certified; the grouping by
colours, the expansion order and the orders of the groups are patched in for the length of a call, as in
spikes/honeycomb_hubbard.py, whose helpers this reuses.

- census: bonds, terms, lambda_1 t and the field.
- work:   units of work of each order of the groups, and the fewest steps for the bound to reach epsilon / 2 and
          0.98 epsilon. An order is the group numbers, outermost first; "all" is every order up to the symmetry
          that swaps two of the numbers (X and Y, or the horizontal and the vertical colours). A formula with the
          suffix x2 is two of its steps written as one, the joins merged: a longer formula to test the cap with.
- tune:   baselines with real gridsynth words, checked again by structure() and certify() under the cap.
- exact:  the bound against the exact error on 2 x 4 and 3 x 3 lattices, by dense matrices.
- chain:  the same steps and T estimates on the 100-qubit chain task, grouped by letters and by even and odd bonds.
"""

import argparse
import contextlib
import itertools
import math
import pathlib
import sys
import time
from unittest import mock

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "spikes"), str(ROOT / "verify"), str(ROOT / "baselines"),
                str(ROOT / "suite" / "generate")]
from verify import certified  # noqa: E402
import baselines  # noqa: E402
import build_suite  # noqa: E402
from hamiltonian import hamiltonian_matrix  # noqa: E402
from honeycomb_hubbard import (EPS, EXPANSION, MAX_TERMS, MAX_WORK, bound_at, distinct_angles, estimated_t,  # noqa: E402
                               fewest_steps, pauli, peak_mb)

T = 0.4
SIZE = (6, 6)
NAMES = {"letters": ["X", "Y", "Z+f"], "colours": ["h0", "h1", "v0", "v1", "f"]}
MIRROR = {"letters": (1, 0, 2), "colours": (2, 3, 0, 1, 4)}  # the symmetry of H's strings, on the group numbers


def seed(n):
    return [2018, n, 1]


def task(rows=SIZE[0], cols=SIZE[1], t=T):
    """An in-memory task dict in the shape of the 100-qubit task files, with the lattice's width added."""
    n = rows * cols
    terms = [[pauli(n, {a: g, b: g}), 1.0] for a, b in build_suite.grid_bonds(rows, cols) for g in "XYZ"]
    terms += [[pauli(n, {q: "Z"}), h] for q, h in enumerate(build_suite.heisenberg_field(seed(n), n))]
    return {"id": f"lattice-evolution.heisenberg-{rows}x{cols}-{n}q-t{t}-eps1e-3", "model": "heisenberg_grid",
            "target_qubits": n, "system_qubits": n, "controlled": False, "check": "bound", "max_ancillas": 0,
            "max_terms": MAX_TERMS, "max_work": MAX_WORK, "t": t, "epsilon": EPS, "terms": terms, "cols": cols}


def groups_of(tk, grouping):
    terms = [(p, float(c)) for p, c in tk["terms"]]
    if grouping == "letters":
        return baselines.split_terms(terms, "pauli-type")
    groups = [[] for _ in NAMES["colours"]]
    for p, c in terms:
        a, *rest = [q for q, ch in enumerate(p) if ch != "I"]
        r, col = divmod(a, tk["cols"])
        groups[4 if not rest else col % 2 if rest[0] == a + 1 else 2 + r % 2].append((p, c))
    return groups


def default_orders(grouping):
    """The orders tune_certified tries by itself: each group in turn moved to second place."""
    out = []
    for middle in range(len(NAMES[grouping])):
        perm = list(range(len(NAMES[grouping])))
        perm.insert(1, perm.pop(middle))
        out.append(tuple(perm))
    return out


def all_orders(grouping):
    """One order of the groups from each pair that MIRROR swaps."""
    mirror = MIRROR[grouping]
    return [p for p in itertools.permutations(range(len(mirror))) if p <= tuple(mirror[k] for k in p)]


def orders(grouping, texts):
    if texts == ["all"]:
        return all_orders(grouping)
    perms = [tuple(int(ch) for ch in text) for text in texts] or default_orders(grouping)
    if any(sorted(p) != list(range(len(NAMES[grouping]))) for p in perms):
        raise ValueError(f"{texts}: not orders of the {len(NAMES[grouping])} groups")
    return perms


_schedule = baselines.suzuki_schedule


def schedule(n_groups, t, steps, order):
    """baselines.suzuki_schedule, and "<formula>x2": two steps written as one."""
    order = str(order)
    twice = order.endswith("x2")
    order = order.removesuffix("x2")
    return _schedule(n_groups, t, steps * (1 + twice), int(order) if order.isdigit() else order)


@contextlib.contextmanager
def patched(perms, expansion=EXPANSION):
    """baselines with these orders of the groups in place of its choice of `middle`, and this expansion order.

    tune_certified loops over as many orders as there are groups, so at most that many are tried; fewer are
    repeated, and the rows of a formula already expanded are kept.
    """
    def certified_groups(tk, grouping, middle):
        groups = groups_of(tk, grouping)
        return [groups[k] for k in perms[middle % len(perms)]]
    rows_of, kept = certified.formula_rows, {}

    def formula_rows(factors, H, order, work):
        key = repr(factors)
        if key not in kept:
            kept[key] = rows_of(factors, H, order, work)
        return kept[key]
    with mock.patch.object(baselines, "certified_groups", certified_groups), \
            mock.patch.object(baselines, "suzuki_schedule", schedule), \
            mock.patch.object(baselines, "CERTIFIED_EXPANSION", expansion), \
            mock.patch.object(certified, "formula_rows", formula_rows):
        yield


def unit_rows(tk, grouping, order, perm, cap=10 ** 9, expansion=EXPANSION, steps=1):
    """One step of the formula, at 1 / steps of the task's time, the rows of its bound, and the work they took."""
    with patched([perm], expansion):
        unit = baselines.certified_formula(tk, None, order=order, grouping=grouping, middle=0, steps=steps,
                                           precision=None)
    counter = certified._Work(cap)
    rows = certified.formula_rows([{(x, z): c for x, z, c, _ in f} for f in unit.factors],
                                  certified.hamiltonian(tk), expansion, counter) if steps == 1 else None
    return unit, rows, counter.done


def label(grouping, perm):
    return ",".join(NAMES[grouping][k] for k in perm)


def work(size, grouping, formulas, perms, cap, expansion):
    tk = task(*size)
    print(f"{tk['id']} {grouping}, expansion {expansion}")
    print("formula | order | factors | rotations a step | work | of the cap | steps eps/2 | T estimate | steps 0.98 eps | s | MB",
          flush=True)
    for order, perm in itertools.product(formulas, perms):
        t0 = time.perf_counter()
        try:
            unit, rows, done = unit_rows(tk, grouping, order, perm, cap, expansion)
        except certified.WorkCap:
            print(f"{order} | {label(grouping, perm)} | over {cap:,} units | {time.perf_counter() - t0:.0f} s", flush=True)
            continue
        half = fewest_steps(rows, EPS / 2)
        print(f"{order} | {label(grouping, perm)} | {len(unit.factors)} | {unit.terms()} | {done:,} | {done / MAX_WORK:.1%} | "
              f"{half} | {estimated_t(half * unit.terms()):,.0f} | {fewest_steps(rows, 0.98 * EPS)} | "
              f"{time.perf_counter() - t0:.0f} | {peak_mb():.0f}", flush=True)


def tune(size, grouping, formulas, perms, cap):
    """tune_certified over at most as many orders as groups, the result read back as a file and certified at the cap."""
    tk = task(*size)
    if len(perms) > len(NAMES[grouping]):
        raise ValueError(f"tune takes at most {len(NAMES[grouping])} orders")
    for order in formulas:
        print(f"{tk['id']} {grouping} {order}, orders {[label(grouping, p) for p in perms]}", flush=True)
        t0 = time.perf_counter()
        with patched(perms):
            best = baselines.tune_certified(dict(tk, max_work=cap), order, grouping, log=lambda m: print(m, flush=True))
        if best is None:
            print("  no formula found", flush=True)
            continue
        text = certified.dumps(tk["id"], best[0])
        formula = certified.parse(text, "the tuned formula")["formula"]
        certified.structure(formula, tk)
        res, cert = certified.resources(formula, tk["target_qubits"]), certified.certify(formula, tk)
        words = [w for f in formula.factors for _, _, _, w in f]
        perm = perms[best[1]["middle"] % len(perms)]
        print(f"  {order} {label(grouping, perm)}: steps {res['steps']}, precision {best[1]['rotation_precision']:.3e}, "
              f"factors {res['factors']}, T {res['t_count']:,}, T-depth {res['t_depth']:,}, rotations "
              f"{res['rotations']:,}, a step {len(words)} with {distinct_angles(formula)} distinct angles and "
              f"{len(set(words))} distinct words, certified {cert['certified_error']:.4e} (formula "
              f"{cert['formula_bound']:.3e}, words {cert['word_error']:.3e}), work {cert['work']:,} "
              f"({cert['work'] / MAX_WORK:.1%}), passed {cert['certified_error'] <= 0.98 * EPS}; "
              f"{time.perf_counter() - t0:.0f} s", flush=True)


def exact_error(tk, grouping, order, perm, steps):
    """||S^steps - e^{-iHt}|| from dense matrices, with exact rotations and no phase minimised."""
    n = tk["target_qubits"]
    unit, _, _ = unit_rows(tk, grouping, order, perm, steps=steps)
    S, cache = np.eye(1 << n, dtype=complex), {}
    for factor in unit.factors:
        key = tuple((x, z, c) for x, z, c, _ in factor)
        if key not in cache:
            terms = [("".join("IXZY"[(x >> q & 1) + 2 * (z >> q & 1)] for q in range(n)), c) for x, z, c in key]
            w, V = np.linalg.eigh(hamiltonian_matrix(n, terms))
            cache[key] = (V * np.exp(-1j * w)) @ V.conj().T
        S = cache[key] @ S
    w, V = np.linalg.eigh(hamiltonian_matrix(n, tk["terms"]))
    return np.linalg.norm(np.linalg.matrix_power(S, steps) - (V * np.exp(-1j * tk["t"] * w)) @ V.conj().T, 2)


def exact(sizes=((2, 4), (3, 3)), formulas=(4, "bm4"), step_counts=(1, 2, 4, 8, 16)):
    print("lattice | grouping | formula | order | steps | exact error | bound | ratio", flush=True)
    for size, (grouping, perm), order in itertools.product(
            sizes, (("letters", (0, 1, 2)), ("colours", (0, 1, 2, 3, 4))), formulas):
        tk = task(*size)
        _, rows, _ = unit_rows(tk, grouping, order, perm)
        for steps in step_counts:
            error, bound = exact_error(tk, grouping, order, perm, steps), bound_at(rows, steps)
            print(f"{size[0]}x{size[1]} | {grouping} | {order} | {label(grouping, perm)} | {steps} | {error:.3e} | "
                  f"{bound:.3e} | {bound / error:.0f}{'' if bound >= error else ' VIOLATION'}", flush=True)


def chain(formulas=(4, "bm4"), task_id="lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3"):
    """The two groupings on the board's 100-qubit chain, at the expansion order its baselines use, middle = 1."""
    tk = baselines.verify.load_task(task_id)[0]
    for order, grouping in itertools.product(formulas, ("pauli-type", "even-odd")):
        unit = baselines.certified_formula(tk, None, order=order, grouping=grouping, middle=1, steps=1, precision=None)
        counter = certified._Work(4 * MAX_WORK)
        rows = certified.formula_rows([{(x, z): c for x, z, c, _ in f} for f in unit.factors],
                                      certified.hamiltonian(tk), unit.order, counter)
        half = fewest_steps(rows, EPS / 2)
        print(f"chain | {grouping} | {order} | expansion {unit.order} | rotations a step {unit.terms()} | work "
              f"{counter.done:,} | steps eps/2 {half} | T estimate {estimated_t(half * unit.terms()):,.0f} | "
              f"steps 0.98 eps {fewest_steps(rows, 0.98 * EPS)}", flush=True)


def census(size):
    tk = task(*size)
    n = tk["target_qubits"]
    weights = [n - p.count("I") for p, _ in tk["terms"]]
    print(f"{tk['id']}: {len(tk['terms'])} terms, {weights.count(2)} couplings, {weights.count(1)} fields, lambda_1 t = "
          f"{tk['t'] * math.fsum(abs(c) for _, c in tk['terms']):.4f}")
    for grouping, names in NAMES.items():
        print(f"  {grouping}: " + ", ".join(f"{k} {len(g)}" for k, g in zip(names, groups_of(tk, grouping))))
    print(f"  field, seed {seed(n)}: {[c for (p, c), w in zip(tk['terms'], weights) if w == 1]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["census", "work", "tune", "exact", "chain"])
    ap.add_argument("--size", type=int, nargs=2, default=SIZE, metavar=("ROWS", "COLS"))
    ap.add_argument("--grouping", choices=list(NAMES), default="letters")
    ap.add_argument("--order", nargs="+", default=["4"], help="4, bm4 or o4, or one of them with x2")
    ap.add_argument("--perm", nargs="+", default=[], help="orders of the groups, or all; by default those of tune_certified")
    ap.add_argument("--part", type=int, nargs=2, default=(0, 1), metavar=("I", "N"), help="only every N-th order, from the I-th")
    ap.add_argument("--expansion", type=int, default=EXPANSION)
    ap.add_argument("--cap", type=int, default=4 * MAX_WORK, help="stop a bound past this many units")
    a = ap.parse_args()
    formulas = [int(o) if o.isdigit() else o for o in a.order]
    perms = orders(a.grouping, a.perm)[a.part[0]::a.part[1]]
    if a.command == "census":
        census(a.size)
    elif a.command == "work":
        work(a.size, a.grouping, formulas, perms, a.cap, a.expansion)
    elif a.command == "tune":
        tune(a.size, a.grouping, formulas, perms, min(a.cap, MAX_WORK))
    elif a.command == "chain":
        chain()
    else:
        exact()


if __name__ == "__main__":
    main()
