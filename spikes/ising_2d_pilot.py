"""Can a 10 x 10 transverse-field Ising task be matched to Beverland et al. (arXiv:2211.07629)?

    uv run --frozen --group dev python spikes/ising_2d_pilot.py work
    uv run --frozen --group dev python spikes/ising_2d_pilot.py tune [--only NAME]
    uv run --frozen --group dev python spikes/ising_2d_pilot.py paper
    uv run --frozen --group dev python spikes/ising_2d_pilot.py merged
    uv run --frozen --group dev python spikes/ising_2d_pilot.py childs [--time 100]

For fieldnotes/2026-12-24-ising-2d-published-estimate-pilot.md. Everything uses the
bound of verify/certified.py as it stands (formula_rows, structure, certify and
resources) and the certified tuning of baselines/baselines.py (tune_certified, the
Suzuki schedule and pygridsynth). The task dicts are built here in memory, in the
shape of the two 100-qubit task files; nothing under suite/ is written.

- work:   units of work of one bound, fourth-order Suzuki expanded to order 6, for
          each lattice and each choice of the middle group, and the fewest steps
          that leave room for the words.
- tune:   the certified baseline that baselines.tune_certified finds, with real
          gridsynth words, checked again by structure() and certify().
- paper:  the paper's own construction (20 steps of fourth-order Suzuki, the field
          outside and the ZZ couplings in the middle): the longest time t it
          certifies, and its T-count under this board's rules.
- merged: the same 20 steps written as one long step, so that the field factors
          of neighbouring steps merge as the paper counts them, and the work its
          bound takes.
- childs: issue 247's other candidate, the benchmark of Childs et al. (arXiv:1711.10980):
          the disordered Heisenberg chain at n = 100 with periodic boundaries, h = 1,
          t = n and epsilon = 1e-3. The field is the one committed in the 100-qubit
          Heisenberg task file; the bond from qubit 99 to qubit 0 is added. Fourth-order
          Suzuki over even bonds, odd bonds (with the closing bond) and the field. The
          step count is the one tune_certified's estimate picks; the words are built
          once, at the precision that the bound leaves, not bisected.
"""

import argparse
import math
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "verify"), str(ROOT / "baselines")]
from verify import certified  # noqa: E402
import baselines  # noqa: E402

EPS = 1e-3
MAX_WORK = 60_000_000  # the cap of both 100-qubit tasks in suite/suite.json
MAX_TERMS = 20_000
EXPANSION = baselines.CERTIFIED_EXPANSION
PAPER_STEPS = 20  # "T = 20" in the paper's appendix on quantum dynamics
GROUPING = "pauli-type"  # groups [X field, ZZ couplings]; `middle` 1 puts ZZ in the middle, as the paper does


def bonds(rows, cols, periodic, coloured=True):
    """Nearest-neighbour bonds. Coloured: in four colours of disjoint bonds (even sides when periodic), so that
    the T-depth layout of verify/certified.py, which follows file order, puts each colour in one layer."""
    colours = [[], [], [], []]
    for r in range(rows):
        for c in range(cols):
            q = r * cols + c
            if c + 1 < cols or periodic:
                colours[c % 2].append((q, r * cols + (c + 1) % cols))
            if r + 1 < rows or periodic:
                colours[2 + r % 2].append((q, ((r + 1) % rows) * cols + c))
    if coloured:
        return [b for colour in colours for b in colour]
    return sorted(b for colour in colours for b in colour)


def pauli(n, letters):
    return "".join(letters.get(q, "I") for q in range(n))


def tfim_task(rows, cols, *, j, g, t, periodic=False):
    """A task dict for H = -J sum ZZ - g sum X, shaped like the 100-qubit task files."""
    n = rows * cols
    terms = [[pauli(n, {a: "Z", b: "Z"}), -j] for a, b in bonds(rows, cols, periodic)]
    terms += [[pauli(n, {q: "X"}), -g] for q in range(n)]
    lattice = "periodic" if periodic else "open"
    return {"id": f"lattice-evolution.tfim-{rows}x{cols}-{lattice}-g{g}-t{t}-eps1e-3", "model": "tfim_grid",
            "target_qubits": n, "system_qubits": n, "controlled": False, "check": "bound", "max_ancillas": 0,
            "max_terms": MAX_TERMS, "max_work": MAX_WORK, "t": t, "epsilon": EPS, "terms": terms}


CASES = {
    # name: task. g = 3 and t = 0.4 are the values of issue 278; J = g = 1 are those of Microsoft's
    # samples/estimation/Dynamics.qs (microsoft/qdk at e37d88b), which uses an open lattice.
    "open-g3": lambda: tfim_task(10, 10, j=1.0, g=3.0, t=0.4),
    "open-g1": lambda: tfim_task(10, 10, j=1.0, g=1.0, t=0.4),
    "periodic-g3": lambda: tfim_task(10, 10, j=1.0, g=3.0, t=0.4, periodic=True),
    "periodic-g1": lambda: tfim_task(10, 10, j=1.0, g=1.0, t=0.4, periodic=True),
}


def unit_rows(task, middle, order=4):
    """The bound's rows for one step of unit length (steps = 1, no words), and the work they took."""
    unit = baselines.certified_formula(task, None, order=order, grouping=GROUPING, middle=middle, steps=1,
                                       precision=None)
    work = certified._Work(task["max_work"])
    H = certified.hamiltonian(task)
    rows = certified.formula_rows([{(x, z): c for x, z, c, _ in f} for f in unit.factors], H, EXPANSION, work)
    return unit, rows, work.done


def bound_at(rows, steps):
    """The formula bound of `steps` steps, from rows computed at steps = 1 (term m scales as (1/steps)^(m+1))."""
    return steps * math.fsum(c / (m + 1) / steps ** (m + 1) for m, c in enumerate(rows)) * (1.0 + certified.ROUNDING)


def fewest_steps(rows, target):
    r = 1
    while bound_at(rows, r) > target:
        r += 1
    return r


def work(names):
    for name in names:
        task = CASES[name]()
        for middle, label in ((0, "X middle"), (1, "ZZ middle")):
            t0 = time.perf_counter()
            unit, rows, done = unit_rows(task, middle)
            dt = time.perf_counter() - t0
            print(f"{name} ({label}): {len(task['terms'])} terms, {unit.terms()} a step, {len(unit.factors)} factors, "
                  f"work {done:,} ({done / MAX_WORK:.1%} of the cap) in {dt:.1f} s; steps for bound <= eps/2: "
                  f"{fewest_steps(rows, EPS / 2)}, <= 0.98 eps: {fewest_steps(rows, 0.98 * EPS)}", flush=True)


def check(formula, task):
    """structure() and certify() as the verifier calls them, and the ranked figures."""
    certified.structure(formula, task)
    cert = certified.certify(formula, task)
    return cert, certified.resources(formula, task["target_qubits"])


def tune(names):
    for name in names:
        task = CASES[name]()
        t0 = time.perf_counter()
        formula, recipe = baselines.tune_certified(task, 4, GROUPING, log=lambda m: print(m, flush=True))
        cert, res = check(formula, task)
        assert cert["certified_error"] <= 0.98 * EPS
        words = sorted({w for f in formula.factors for _, _, _, w in f}, key=len)
        print(f"{name}: middle={recipe['middle']} steps={recipe['steps']} precision={recipe['rotation_precision']:.3e} "
              f"T={res['t_count']:,} T-depth={res['t_depth']:,} rotations={res['rotations']:,} "
              f"T/rotation={res['t_count'] / res['rotations']:.1f} distinct words={len(words)} "
              f"certified={cert['certified_error']:.4e} (formula {cert['formula_bound']:.4e}, words "
              f"{cert['word_error']:.4e}) work={cert['work']:,} in {time.perf_counter() - t0:.0f} s", flush=True)


def longest_time(task, middle, steps, share):
    """The largest t (to 3 digits) at which `steps` steps keep the formula bound within share * eps."""
    _, rows, _ = unit_rows(dict(task, t=1.0), middle)
    # At t, row m scales as t^(m+1).
    lo, hi = 0.0, 10.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        scaled = [c * mid ** (m + 1) for m, c in enumerate(rows)]
        if bound_at(scaled, steps) <= share * EPS:
            lo = mid
        else:
            hi = mid
    return lo


def paper(names):
    # The paper's count: R_U = (15T + 1) N rotations, ceil(0.53 log2(R_U / eps_syn) + 5.3) T each, eps_syn = eps / 3.
    ru = (15 * PAPER_STEPS + 1) * 100
    per = math.ceil(0.53 * math.log2(ru / (EPS / 3)) + 5.3)
    print(f"paper's equations: R_U = {ru:,}, {per} T a rotation, R = {per * ru:,} T (the paper's table: 2.4e6)")
    for name in names:
        task = CASES[name]()
        for share in (0.5, 0.9):
            print(f"{name}: 20 steps keep the formula bound within {share} eps up to t = "
                  f"{longest_time(task, 1, PAPER_STEPS, share):.4f}", flush=True)
        unit, rows, _ = unit_rows(task, 1)
        b = bound_at(rows, PAPER_STEPS)
        room = 0.98 * EPS / PAPER_STEPS - b / PAPER_STEPS
        print(f"{name}: at t = {task['t']}, 20 steps (ZZ middle) give a formula bound {b:.4e}", flush=True)
        if room <= 0:
            print("  no room left for the words", flush=True)
            continue
        precision = room / unit.terms()  # every word within its precision, so the words fit what the bound leaves
        f = baselines.certified_formula(task, baselines.GridSynth(), order=4, grouping=GROUPING, middle=1,
                                        steps=PAPER_STEPS, precision=precision)
        cert, res = check(f, task)
        print(f"  with gridsynth words at precision {precision:.3e}: T={res['t_count']:,} "
              f"rotations={res['rotations']:,} T/rotation={res['t_count'] / res['rotations']:.1f} "
              f"certified={cert['certified_error']:.4e} passes={cert['certified_error'] <= EPS}", flush=True)


def merged(names):
    """The paper's 20 steps as one long step: the field factors at the joins merge, as in its count of 10T + 1."""
    for name in names:
        task = CASES[name]()
        groups = baselines.certified_groups(task, GROUPING, 1)
        seq = baselines.suzuki_schedule(len(groups), task["t"], PAPER_STEPS, 4)
        factors = [{baselines._mask(p): c * dt for p, c in groups[k]} for k, dt in seq]
        rotations = sum(len(f) for f in factors)
        work = certified._Work(task["max_work"])
        t0 = time.perf_counter()
        try:
            rows = certified.formula_rows(factors, certified.hamiltonian(task), EXPANSION, work)
            b = math.fsum(c / (m + 1) for m, c in enumerate(rows)) * (1.0 + certified.ROUNDING)
            print(f"{name}: one step of {len(factors)} factors, {rotations:,} rotations: work {work.done:,}, "
                  f"bound {b:.4e}, in {time.perf_counter() - t0:.0f} s", flush=True)
        except certified.WorkCap:
            print(f"{name}: one step of {len(factors)} factors, {rotations:,} rotations: over the cap of "
                  f"{MAX_WORK:,} units after {time.perf_counter() - t0:.0f} s", flush=True)


HEISENBERG_TASK = ROOT / "suite" / "tasks" / "lattice-evolution.heisenberg-chain-100q-t0.4-eps1e-3.json"


def ring_task(t):
    import json
    task = json.loads(HEISENBERG_TASK.read_text())
    n = task["target_qubits"]
    terms = [list(x) for x in task["terms"]] + [[pauli(n, {0: a, n - 1: a}), 1.0] for a in "XYZ"]
    return dict(task, id=f"heisenberg-ring-100q-t{t}", t=t, terms=terms)


def ring_groups(task, grouping, middle):
    """Even bonds, odd bonds and the closing bond (99, 0), the field; group `middle` in the middle."""
    def key(p):
        support = [q for q, ch in enumerate(p) if ch != "I"]
        if len(support) == 1:
            return 2
        return 1 if support == [0, len(p) - 1] else support[0] % 2
    terms = [(p, float(c)) for p, c in task["terms"] if set(p) != {"I"}]
    groups = [[x for x in terms if key(x[0]) == k] for k in range(3)]
    groups.insert(1, groups.pop(middle))
    return groups


def childs(names, t=100.0):
    baselines.certified_groups = ring_groups  # the closing bond breaks the "even-odd" rule of split_terms
    task = ring_task(t)
    H = certified.hamiltonian(task)
    limit, best = 0.98 * EPS, None
    for middle in range(3):
        t0 = time.perf_counter()
        unit = baselines.certified_formula(task, None, order=4, grouping="ring", middle=middle, steps=1, precision=None)
        work = certified._Work(task["max_work"])
        rows = certified.formula_rows([{(x, z): c for x, z, c, _ in f} for f in unit.factors], H, EXPANSION, work)
        half = fewest_steps(rows, EPS / 2)
        cands = []
        for steps in range(fewest_steps(rows, 0.95 * limit), certified.MAX_STEPS):
            room = limit / steps - bound_at(rows, steps) / steps
            if room > 0.05 * limit / steps:
                cands.append((steps * unit.terms() * (3.0 * math.log2(unit.terms() / room) + 4.0), steps, room))
            if len(cands) > 400:
                break
        est, steps, room = min(cands)
        print(f"middle={middle}: {unit.terms()} rotations a step, work {work.done:,} in {time.perf_counter() - t0:.0f} s; "
              f"steps for the formula bound <= eps/2 (Childs et al.'s split): {half}; chosen steps {steps}, "
              f"estimated T {est:.4g}", flush=True)
        if best is None or est < best[0]:
            best = (est, middle, steps, room, unit.terms())
    _, middle, steps, room, terms = best
    t0 = time.perf_counter()
    f = baselines.certified_formula(task, baselines.GridSynth(), order=4, grouping="ring", middle=middle, steps=steps,
                                    precision=room / terms)
    cert, res = check(f, task)
    print(f"built middle={middle} steps={steps} precision={room / terms:.3e}: T={res['t_count']:,} "
          f"T-depth={res['t_depth']:,} rotations={res['rotations']:,} certified={cert['certified_error']:.4e} "
          f"(formula {cert['formula_bound']:.4e}) passes={cert['certified_error'] <= EPS} "
          f"in {time.perf_counter() - t0:.0f} s", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["work", "tune", "paper", "merged", "childs"])
    ap.add_argument("--only", action="append", choices=sorted(CASES))
    ap.add_argument("--time", type=float, default=100.0, help="evolution time of `childs`")
    a = ap.parse_args(argv)
    if a.command == "childs":
        return childs(None, a.time)
    {"work": work, "tune": tune, "paper": paper, "merged": merged}[a.command](a.only or list(CASES))


if __name__ == "__main__":
    main()
