"""Does a 100-qubit Hubbard model on a honeycomb lattice fit the certified bound, with room for BM4?

    uv run --frozen --group dev python spikes/honeycomb_hubbard.py census
    uv run --frozen --group dev python spikes/honeycomb_hubbard.py work --lattice honeycomb --u 2 4 --order 4 bm4
    uv run --frozen --group dev python spikes/honeycomb_hubbard.py work --lattice square --u 4 --order 4 bm4
    uv run --frozen --group dev python spikes/honeycomb_hubbard.py work --lattice square --u 4 --order bm4 --perm 40123
    uv run --frozen --group dev python spikes/honeycomb_hubbard.py tune --lattice honeycomb --u 4 --order 4
    uv run --frozen --group dev python spikes/honeycomb_hubbard.py tune --lattice square --u 4 --order bm4 --perm 23014
    uv run --frozen --group dev python spikes/honeycomb_hubbard.py kitaev

For fieldnotes/2026-12-25-honeycomb-hubbard-100q-pilot.md (issue 332, against the square lattice of issue 339).
Not trusted code: nothing in verify/ imports it.

The honeycomb is laid out as a brick wall: a rows x cols grid of sites, row-major, with every horizontal
bond kept and the vertical bond between (r, c) and (r + 1, c) kept only when r + c is even. Its bonds fall
into three colours of disjoint bonds: a horizontal bond from (r, c) to (r, c + 1) is x when r + c is even and
y when it is odd, and every vertical bond is z. The square lattice is the grid with every bond, in the four
colours of spikes/v03_candidates.py (horizontal by c % 2, vertical by r % 2), as the pilot of
fieldnotes/2026-12-24-patch-norm-bound-pilot.md built it.

The Hubbard model on either is

    H = -hop sum_{bonds, spins} (c_a^dag c_b + h.c.) + U sum_sites n_up n_down,

under Jordan-Wigner with qubit 2 i for spin up and 2 i + 1 for spin down of site i, identity dropped. The
groups of the product formula are the hopping colours and the on-site term. Everything else is the bound of
verify/certified.py as it stands (formula_rows, structure, certify, resources) and the certified tuning of
baselines/baselines.py; the task dicts are built here in memory, in the shape of the 100-qubit task files,
and nothing under suite/ is written. baselines.split_terms knows no rule for these groups and
baselines.CERTIFIED_EXPANSION is fixed at 6, so both are replaced for the length of a call, as
spikes/schwinger_truncated.py does.

- census: bonds, degrees, terms and lambda_1 of both lattices.
- work:   units of work of the bound for each lattice, U, formula and order of the groups, and the fewest
          steps for the formula bound to reach epsilon / 2 and 0.98 epsilon.
- tune:   baselines.tune_certified with real gridsynth words, checked again by structure() and certify()
          under the cap. With --perm, for one order of the groups that it does not try by itself.
- kitaev: one work measurement for a Kitaev model in a field on a brick wall with one qubit a site.
"""

import argparse
import contextlib
import itertools
import math
import pathlib
import resource
import sys
import time
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "verify"), str(ROOT / "baselines")]
from verify import certified  # noqa: E402
import baselines  # noqa: E402

EPS = 1e-3
T = 0.97  # the time of the 100-qubit Hubbard chain
MAX_WORK = 60_000_000  # the cap of the 100-qubit tasks
MAX_TERMS = 20_000
ROWS, COLS = 10, 5  # 50 sites, 100 qubits
EXPANSION = 4
GROUPING = "hopping-colours"
GROUP_NAMES = {"honeycomb": ["x", "y", "z", "U"], "square": ["h0", "h1", "v0", "v1", "U"]}
KITAEV_FIELD = 0.5


# --- lattices ---

def brick_wall(rows, cols):
    """The bonds of an open brick wall, sites row-major, as three colours [x, y, z] of disjoint bonds."""
    x, y, z = [], [], []
    for r in range(rows):
        for c in range(cols):
            i = r * cols + c
            if c + 1 < cols:
                (y if (r + c) % 2 else x).append((i, i + 1))
            if r + 1 < rows and (r + c) % 2 == 0:
                z.append((i, i + cols))
    return [x, y, z]


def square_grid(rows, cols):
    """The bonds of an open grid in four colours, as grid_bonds of spikes/v03_candidates.py."""
    colours = [[], [], [], []]
    for r in range(rows):
        for c in range(cols):
            i = r * cols + c
            if c + 1 < cols:
                colours[c % 2].append((i, i + 1))
            if r + 1 < rows:
                colours[2 + r % 2].append((i, i + cols))
    return [b for b in colours if b]


LATTICES = {"honeycomb": brick_wall, "square": square_grid}


def pauli(n, letters):
    return "".join(letters.get(q, "I") for q in range(n))


def layered(terms):
    """The terms in greedy layers of disjoint supports, so that file order gives the layout of
    certified.resources as few layers as a greedy pass finds."""
    layers = []
    for p, c in terms:
        support = {q for q, ch in enumerate(p) if ch != "I"}
        for used, layer in layers:
            if not used & support:
                used |= support
                layer.append([p, c])
                break
        else:
            layers.append((set(support), [[p, c]]))
    return [t for _, layer in layers for t in layer]


def hubbard_groups(colours, sites, u, hop=1.0):
    """[[pauli, coefficient]] for each hopping colour, then the on-site term, identity dropped."""
    n = 2 * sites
    groups = []
    for bonds in colours:
        group = []
        for i, j in bonds:
            for spin in (0, 1):
                a, b = 2 * i + spin, 2 * j + spin
                string = {q: "Z" for q in range(a + 1, b)}
                group += [[pauli(n, {a: g, b: g, **string}), -0.5 * hop] for g in "XY"]
        groups.append(layered(group))
    onsite = [[pauli(n, {2 * i: "Z", 2 * i + 1: "Z"}), u / 4] for i in range(sites)]
    onsite += [[pauli(n, {q: "Z"}), -u / 4] for q in range(n)]
    return groups + [onsite]


def task(lattice="honeycomb", u=4.0, rows=ROWS, cols=COLS, t=T):
    """An in-memory task dict in the shape of the 100-qubit task files, with the lattice and its width added."""
    groups = hubbard_groups(LATTICES[lattice](rows, cols), rows * cols, u)
    terms = [term for g in groups for term in g]
    n = 2 * rows * cols
    return {"id": f"lattice-evolution.hubbard-{lattice}-{n}q-t{t}-eps1e-3", "model": f"hubbard_{lattice}",
            "target_qubits": n, "system_qubits": n, "controlled": False, "check": "bound", "max_ancillas": 0,
            "max_terms": MAX_TERMS, "max_work": MAX_WORK, "t": t, "epsilon": EPS, "terms": terms,
            "lambda1_t": round(t * math.fsum(abs(c) for _, c in terms), 7), "lattice": lattice, "cols": cols}


def kitaev_task(rows=10, cols=10, h=KITAEV_FIELD, t=0.4):
    """sum_x XX + sum_y YY + sum_z ZZ over the bonds of a brick wall, plus h (X + Y + Z) on every site."""
    n = rows * cols
    terms = []
    for g, bonds in zip("XYZ", brick_wall(rows, cols)):
        terms += [[pauli(n, {a: g, b: g}), 1.0] for a, b in bonds]
        terms += [[pauli(n, {q: g}), h] for q in range(n)]
    return {"id": f"lattice-evolution.kitaev-honeycomb-{n}q-t{t}-eps1e-3", "model": "kitaev_honeycomb",
            "target_qubits": n, "system_qubits": n, "controlled": False, "check": "bound", "max_ancillas": 0,
            "max_terms": MAX_TERMS, "max_work": MAX_WORK, "t": t, "epsilon": EPS, "terms": terms,
            "lambda1_t": round(t * math.fsum(abs(c) for _, c in terms), 7)}


# --- groups, bound and tuning ---

def group_of(p, lattice, cols):
    """The group of a term, from its string and the lattice's width alone: a hopping colour, or the on-site term last."""
    support = [q for q, ch in enumerate(p) if ch != "I"]
    a, b = support[0] // 2, support[-1] // 2
    r, c = divmod(a, cols)
    if a == b:
        return len(GROUP_NAMES[lattice]) - 1
    if b == a + 1:
        return (r + c) % 2 if lattice == "honeycomb" else c % 2
    if b == a + cols:
        return 2 if lattice == "honeycomb" else 2 + r % 2
    raise ValueError(f"{p} is neither an on-site term nor a hop between neighbours")


_split = baselines.split_terms


@contextlib.contextmanager
def patched(tk, expansion=EXPANSION, perm=None):
    """baselines with the grouping of this lattice and the bound expanded to `expansion`, for the length of a call.

    With `perm`, the groups are also taken in that order, outermost first, whatever `middle` says: certified_groups
    reaches only the orders that move one group to second place.
    """
    def split_terms(terms, grouping):
        if grouping != GROUPING:
            return _split(terms, grouping)
        groups = [[] for _ in GROUP_NAMES[tk["lattice"]]]
        for p, c in terms:
            groups[group_of(p, tk["lattice"], tk["cols"])].append((p, c))
        groups = [g for g in groups if g]
        for g in groups:
            if not all(baselines._commute(a, b) for (a, _), (b, _) in itertools.combinations(g, 2)):
                raise ValueError("the hopping colours put terms that do not commute in one group")
        return groups
    def certified_groups(task, grouping, middle):
        groups = split_terms([(p, float(c)) for p, c in task["terms"] if set(p) != {"I"}], grouping)
        return [groups[k] for k in perm]
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(baselines, "split_terms", split_terms))
        stack.enter_context(mock.patch.object(baselines, "CERTIFIED_EXPANSION", expansion))
        if perm is not None:
            if sorted(perm) != list(range(len(GROUP_NAMES[tk["lattice"]]))):
                raise ValueError(f"{perm} is not an order of the {len(GROUP_NAMES[tk['lattice']])} groups")
            stack.enter_context(mock.patch.object(baselines, "certified_groups", certified_groups))
        yield


def group_order(names, middle):
    """The groups as the symmetric formula meets them, outermost first: certified_groups moves `middle` to second."""
    names = list(names)
    names.insert(1, names.pop(middle))
    return names


def unit_rows(tk, order, middle, expansion=EXPANSION, cap=10 ** 9, grouping=GROUPING, perm=None):
    """One step of the formula at the task's whole time, the rows of its bound, and the work they took."""
    with patched(tk, expansion, perm):
        unit = baselines.certified_formula(tk, None, order=order, grouping=grouping, middle=middle, steps=1,
                                           precision=None)
    work = certified._Work(cap)
    rows = certified.formula_rows([{(x, z): c for x, z, c, _ in f} for f in unit.factors],
                                  certified.hamiltonian(tk), expansion, work)
    return unit, rows, work.done


def bound_at(rows, steps):
    return steps * math.fsum(c / (m + 1) / steps ** (m + 1) for m, c in enumerate(rows)) * (1.0 + certified.ROUNDING)


def fewest_steps(rows, target):
    r = 1
    while bound_at(rows, r) > target:
        r = max(r + 1, int(r * 1.05))
    while r > 1 and bound_at(rows, r - 1) <= target:
        r -= 1
    return r


def estimated_t(rotations):
    """The estimate of spikes/relevance_scale.py: 3 log2(1 / precision) + 4 T gates a rotation, half of epsilon for the words."""
    return rotations * (3 * math.log2(rotations / (EPS / 2)) + 4)


def peak_mb():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 ** 2 if sys.platform == "darwin" else 1024)


def _order(text):
    return int(text) if text.isdigit() else text


def measure(tk, order, middle, expansion, cap, names, grouping=GROUPING, perm=None):
    t0 = time.perf_counter()
    met = [names[k] for k in perm] if perm is not None else group_order(names, middle)
    label = f"{tk['id']} {order} order {','.join(met)} expansion {expansion}"
    try:
        unit, rows, done = unit_rows(tk, order, middle, expansion, cap, grouping, perm)
    except certified.WorkCap:
        print(f"{label}: over {cap:,} units after {time.perf_counter() - t0:.0f} s", flush=True)
        return None
    r_half, r_full = fewest_steps(rows, EPS / 2), fewest_steps(rows, 0.98 * EPS)
    print(f"{label}: {len(unit.factors)} factors, {unit.terms()} rotations a step, work {done:,} "
          f"({done / MAX_WORK:.1%} of the cap), {time.perf_counter() - t0:.0f} s, peak {peak_mb():.0f} MB; "
          f"steps for bound <= eps/2: {r_half} (T estimate {estimated_t(r_half * unit.terms()):.3g}), "
          f"<= 0.98 eps: {r_full}; rows {[f'{r:.3g}' for r in rows]}", flush=True)
    return done, r_half, r_full


def work(lattices, us, orders, middles, expansions, cap, perms=()):
    for lattice, u in itertools.product(lattices, us):
        tk = task(lattice, u)
        print(f"{lattice} U = {u:g}: {len(tk['terms'])} terms, lambda_1 t = {tk['lambda1_t']}", flush=True)
        for order, expansion in itertools.product(orders, expansions):
            for middle in () if perms else middles:
                measure(tk, order, middle, expansion, cap, GROUP_NAMES[lattice])
            for perm in perms:
                measure(tk, order, 0, expansion, cap, GROUP_NAMES[lattice], perm=perm)


def distinct_angles(formula):
    return len({abs(c) for f in formula.factors for _, _, c, _ in f})


def report(tk, formula, recipe, seconds, perm=None):
    formula = certified.parse(certified.dumps(tk["id"], formula), "the tuned formula")["formula"]  # as a file reads
    certified.structure(formula, tk)
    res = certified.resources(formula, tk["target_qubits"])
    names = GROUP_NAMES[tk["lattice"]]
    names = [names[k] for k in perm] if perm is not None else group_order(names, recipe["middle"])
    head = (f"  {recipe['order']} order {','.join(names)}: steps {res['steps']}, precision "
            f"{recipe['rotation_precision']:.3e}, factors {res['factors']}, T {res['t_count']:,}, T-depth "
            f"{res['t_depth']:,}, rotations {res['rotations']:,}, distinct angles a step {distinct_angles(formula)}")
    try:
        cert = certified.certify(formula, tk)
    except certified.WorkCap:
        print(f"{head}, certify: over the cap of {tk['max_work']:,}; {seconds:.0f} s", flush=True)
        return res, None
    print(f"{head}, certified {cert['certified_error']:.4e} (formula {cert['formula_bound']:.3e}, words "
          f"{cert['word_error']:.3e}), work {cert['work']:,} ({cert['work'] / MAX_WORK:.1%} of the cap), passed "
          f"{cert['certified_error'] <= 0.98 * EPS}; {seconds:.0f} s", flush=True)
    return res, cert


def tune(lattices, us, orders, expansion, cap, perm=None):
    """tune_certified, free to expand every order of the groups up to `cap`; the result is certified under MAX_WORK.

    With `perm` the groups keep that one order. tune_certified still loops over its `middle`, which then changes
    nothing, so the rows of the one formula are computed once and kept.
    """
    rows_of, kept = certified.formula_rows, {}

    def formula_rows(factors, H, order, work):
        key = repr(factors)
        if key not in kept:
            kept[key] = rows_of(factors, H, order, work)
        return kept[key]
    for lattice, u, order in itertools.product(lattices, us, orders):
        tk = task(lattice, u)
        print(f"{tk['id']} U = {u:g}: {len(tk['terms'])} terms, expansion {expansion}, formula {order}", flush=True)
        t0 = time.perf_counter()
        kept.clear()
        with patched(tk, expansion, perm), \
                mock.patch.object(certified, "formula_rows", formula_rows if perm is not None else rows_of):
            best = baselines.tune_certified(dict(tk, max_work=cap), order, GROUPING,
                                            log=lambda m: print(m, flush=True))
        if not best:
            print("  no formula found", flush=True)
            continue
        report(tk, *best, time.perf_counter() - t0, perm)


def census():
    for lattice, build in LATTICES.items():
        colours = build(ROWS, COLS)
        degree = [0] * (ROWS * COLS)
        for a, b in (bond for colour in colours for bond in colour):
            degree[a] += 1
            degree[b] += 1
        bonds = sum(map(len, colours))
        tk = task(lattice, 4.0)
        weights = {}
        for p, _ in tk["terms"]:
            w = len(p) - p.count("I")
            weights[w] = weights.get(w, 0) + 1
        print(f"{lattice}: {bonds} bonds in colours of {[len(c) for c in colours]}, faces {bonds - ROWS * COLS + 1}, "
              f"sites by degree {sorted((d, degree.count(d)) for d in set(degree))}")
        print(f"  {len(tk['terms'])} terms, by weight {sorted(weights.items())}; lambda_1 t at U = 2, 4, 8: "
              f"{[task(lattice, u)['lambda1_t'] for u in (2.0, 4.0, 8.0)]}")


def kitaev(expansions, cap):
    tk = kitaev_task()
    print(f"{tk['id']}: {len(tk['terms'])} terms, h = {KITAEV_FIELD}, lambda_1 t = {tk['lambda1_t']} at t = {tk['t']}",
          flush=True)
    for expansion in expansions:
        measure(tk, 4, 1, expansion, cap, ["X", "Y", "Z"], grouping="pauli-type")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["census", "work", "tune", "kitaev"])
    ap.add_argument("--lattice", nargs="+", choices=list(LATTICES), default=["honeycomb"])
    ap.add_argument("--u", type=float, nargs="+", default=[4.0])
    ap.add_argument("--order", nargs="+", default=["4"], help="4 for Suzuki, bm4 for Blanes-Moan")
    ap.add_argument("--middle", type=int, nargs="+", default=[1],
                    help="the group that certified_groups moves to second place; 1 keeps the order of the builder, "
                         "with the on-site term at the centre")
    ap.add_argument("--perm", nargs="+", default=[],
                    help="orders of the groups that --middle cannot reach, each as the builder's group numbers, "
                         "outermost first, such as 40123 for the on-site term outermost on the square lattice; "
                         "tune takes the first only")
    ap.add_argument("--expansion", type=int, nargs="+", default=[EXPANSION])
    ap.add_argument("--cap", type=int, default=4 * MAX_WORK, help="stop a bound past this many units")
    a = ap.parse_args()
    orders = [_order(o) for o in a.order]
    perms = [[int(ch) for ch in p] for p in a.perm]
    if a.command == "census":
        census()
    elif a.command == "work":
        work(a.lattice, a.u, orders, a.middle, a.expansion, a.cap, perms)
    elif a.command == "tune":
        tune(a.lattice, a.u, orders, a.expansion[0], a.cap, perms[0] if perms else None)
    else:
        kitaev(a.expansion, a.cap)


if __name__ == "__main__":
    main()
