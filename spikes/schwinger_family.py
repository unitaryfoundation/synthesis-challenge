"""Would a truncated Schwinger family at 6, 8 and 10 qubits rank anything the two chain families do not?

    uv run --frozen --group dev python spikes/schwinger_family.py check
    uv run --frozen --group dev python spikes/schwinger_family.py census [--time 0.38]
    uv run --frozen --group dev python spikes/schwinger_family.py steps --size 8 10 --time 0.38 1 2
    uv run --frozen --group dev python spikes/schwinger_family.py two-rate --size 8 --formula 4 o4 --time 0.38 1.4
    uv run --frozen --group dev python spikes/schwinger_family.py orders --size 8 [--formula 4] [--time 0.38]
    uv run --frozen --group dev python spikes/schwinger_family.py tune --size 8 --formula 4 --layout parallel
        [--grouping even-odd-diagonal] [--ancillas 0] [--time 0.38] [--steps 1]
    uv run --frozen --group dev python spikes/schwinger_family.py rebuild <key of a stored row>
    uv run --frozen --group dev python spikes/schwinger_family.py chains
    uv run --frozen --group dev python spikes/schwinger_family.py report [--time 0.38]

For fieldnotes/2026-12-25-schwinger-small-family-pilot.md. The Hamiltonian is that of
spikes/schwinger_truncated.py (Farrell, Illa, Ciavarella and Savage, arXiv:2401.08044v2: staggered
Schwinger model, m = 0.5, g = 0.3, electric interaction truncated beyond one spatial site), at 3, 4
and 5 spatial sites. The circuits and their tuning are those of spikes/v03_candidates.py and
baselines/baselines.py, and every stored figure of a circuit is read from the receipt of
verify.verify_circuit. The task dicts exist only in memory, with the caps of the chain families.

- check:   the truncated operator built a second way, from the untruncated CP-symmetric form (the paper's
           Eq. 2) as a quadratic form in the staggered charges with every product between spatial sites
           more than lambda apart dropped, against the builder (the appendix's form for odd L, Eq. 5 for
           even L) and against the paper's Pauli form, Eq. 6; and the CP symmetry. Exact, in rationals.
- census:  terms, spectrum, the time by the spectral rule, and the distinct angles of a step for this
           family and the two chain families.
- steps:   an estimate, with exact rotations and no circuit: the fewest steps of each formula at a time.
- two-rate: an estimate outside the note's criteria: the small ZZ couplings applied once a step.
- orders:  the order of the three groups for each formula, by the estimate the note fixes. Stored.
- tune:    one tuned and verified baseline. Stored in schwinger_family_results.json next to this file.
- rebuild: a stored baseline built again from its recipe and verified again.
- chains:  the committed baselines of the chain families, counted by the verifier without simulation.
- report:  the tables of the note, from the stored rows and the committed chain baselines.
"""

import argparse
import fcntl
import functools
import itertools
import json
import math
import pathlib
import sys
import tempfile
import time
from fractions import Fraction as F
from unittest import mock

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "spikes"), str(ROOT / "verify"), str(ROOT / "baselines")]
import schwinger_truncated as st  # noqa: E402
import v03_candidates as v03  # noqa: E402

baselines, verify = v03.baselines, v03.verify
_target_unitary = verify.target_unitary  # kept, since formula_error below puts a cache in its place

EPS = 1e-3
T_SHARED = 0.38  # the spectral rule on the 10-qubit member, as the note fixes before measuring
SIZES, SCORED = (6, 8, 10), (8, 10)
MAX_ANCILLAS, MAX_GATES = 2, 400_000
DENSE_OP_CAPS = {6: 20000, 8: 8000, 10: [5800, 2300, 1100]}  # those of the chain families in suite/suite.json
FORMULAS = (2, 4, "bm4", "o4")
GROUPS = {"even-odd-diagonal": ("even", "odd", "diagonal"), "pauli-type": ("xx", "yy", "diagonal")}
LAYOUTS = ("plain", "parallel", "share")  # "parallel" is the sharing layout with no ancilla
RESULTS = pathlib.Path(__file__).with_name("schwinger_family_results.json")
CHAINS = {"heisenberg": ("lattice-evolution.heisenberg-chain-t0.4-eps1e-3", "even-odd"),
          "hubbard": ("lattice-evolution.hubbard-chain-t0.97-eps1e-3", "even-odd-hopping")}


# --- the instance, checked a second way ---

def eq2_form(L):
    """The paper's Eq. 2 as a quadratic form sum_jk A[j][k] Q_j Q_k in the staggered charges, without g^2 / 2."""
    n = 2 * L
    A = [[F(0)] * n for _ in range(n)]

    def square(sites, weight):
        for j in sites:
            for k in sites:
                A[j][k] += weight
    for j in range(L - 1):
        square(range(j + 1), F(1))
    for j in range(L + 1, n):
        square(range(j, n), F(1))
    square(range(L), F(1, 2))
    square(range(L, n), F(1, 2))
    return A


def block_truncated(L, lam, form=None):
    """Eq. 2 with every product Q_j Q_k dropped whose two staggered sites lie in spatial sites more than lam apart.

    Returned as {frozenset of qubits carrying Z: coefficient}, identity included, with g^2 / 2. It shares no code
    with the builder: Q_j = -(Z_j + s_j) / 2 with s_j = (-1)^j, so Q_j Q_k = (Z_j Z_k + s_k Z_j + s_j Z_k + s_j s_k) / 4.
    """
    A = eq2_form(L) if form is None else form
    out = {}
    for j, k in itertools.product(range(2 * L), repeat=2):
        if abs(j // 2 - k // 2) > lam or not A[j][k]:
            continue
        sj, sk = (-1) ** j, (-1) ** k
        for key, c in ((frozenset([j]) ^ frozenset([k]), 1), (frozenset([j]), sk), (frozenset([k]), sj),
                       (frozenset(), sj * sk)):
            out[key] = out.get(key, F(0)) + st.COUPLING ** 2 / 2 * A[j][k] * c / 4
    return {k: v for k, v in out.items() if v}


def cp_image(op, n):
    """A diagonal operator after the reflection j -> n - 1 - j and the flip of every spin."""
    return {frozenset(n - 1 - q for q in k): v * (-1) ** len(k) for k, v in op.items()}


def diagonal_part(L, lam=st.LAMBDA):
    """The mass term and the truncated electric term of the builder, identity included."""
    mass = [(st.MASS / 2 * (-1) ** j, {frozenset([j]): F(1)}) for j in range(2 * L)]
    return {k: v for k, v in st._lin((1, st.electric_truncated(L, lam)), *mass).items() if v}


def check(log=print):
    ok = True
    for L in range(3, 10):
        for lam in range(1, L + 1):
            second = block_truncated(L, lam)
            builder = {k: v for k, v in st.electric_truncated(L, lam).items() if v}
            same = second == builder
            ok &= same
            if lam == 1 or not same:
                log(f"L = {L} ({'odd' if L % 2 else 'even'}), lambda = {lam}: Eq. 2 with far products dropped "
                    f"equals the builder's form, identity included: {same} ({len(second)} terms)")
    for L in (4, 6, 8, 12):
        same = st.without_identity(block_truncated(L, 1)) == st.electric_eq6(L)
        ok &= same
        log(f"L = {L}: Eq. 2 with far products dropped equals the paper's Pauli form, Eq. 6, at lambda = 1: {same}")
    for L in (3, 4, 5):
        d = diagonal_part(L)
        same = cp_image(d, 2 * L) == d
        ok &= same
        log(f"L = {L}: the mass and truncated electric terms are unchanged by reflection and spin flip (CP): {same}")
    # Would the comparison notice a wrong limit in the odd form? Drop the appendix's last sum and compare again.
    L = 5
    broken = {k: v for k, v in st._lin((1, st.electric_truncated(L, 1)), (-1, _central_terms(L, 1))).items() if v}
    caught = broken != block_truncated(L, 1)
    ok &= caught
    log(f"L = 5: the comparison fails when the central-site sum of the odd form is left out: {caught}")
    return ok


def _central_terms(L, lam):
    """The last sum of the appendix's odd-L form: the central spatial site against its neighbours, with g^2 / 2."""
    c = (L - 1) // 2
    parts = []
    for n in range(1, min(c, lam) + 1):
        parts += [(F(1, 2), st._mul(st.qbar(c - n), st.qbar(c))), (F(1, 2), st._mul(st.qbar(c - n), st.dipole(c))),
                  (F(1, 2), st._mul(st.qbar(c + n), st.qbar(c))), (F(-1, 2), st._mul(st.qbar(c + n), st.dipole(c)))]
    return st._lin(*((st.COUPLING ** 2 / 2 * w, op) for w, op in parts))


# --- the family ---

def family_task(size, t=T_SHARED):
    """A member as a task dict in memory, with the caps of the chain families at that size."""
    terms = st.terms(size // 2)
    return {"id": f"pilot.schwinger-truncated-{size}q-t{t:g}", "track": "lattice-evolution", "role": "pilot",
            "system_qubits": size, "target_qubits": size, "controlled": False, "max_ancillas": MAX_ANCILLAS,
            "max_gates": MAX_GATES, "max_dense_ops": DENSE_OP_CAPS[size], "t": t, "epsilon": EPS, "terms": terms}


def groups_of(task, grouping, order=None):
    """The three commuting groups, in the order of their names in `order` (default: as GROUPS lists them)."""
    groups = dict(zip(GROUPS[grouping], st.split_terms([(p, c) for p, c in task["terms"]], grouping)))
    return [groups[name] for name in (order or GROUPS[grouping])]


@functools.lru_cache(maxsize=8)
def _target(size, t):
    return _target_unitary(family_task(size, t))


def formula_error(task, groups, formula, steps):
    """The formula's own error with exact rotations, by v03_candidates.formula_error with the target kept."""
    with mock.patch.object(v03.verify, "target_unitary", lambda tk: _target(tk["target_qubits"], tk["t"])):
        return v03.formula_error(task, groups, formula, steps)


def rotations(groups, t, formula, steps):
    return sum(len(groups[k]) for k, _ in baselines.suzuki_schedule(len(groups), t, steps, formula))


def least_steps(task, groups, formula, limit=baselines.MAX_ERROR_OVER_EPSILON * EPS, top=64):
    """(steps, error) at the fewest steps whose error with exact rotations is within the limit."""
    errors = {}

    def ok(steps):
        errors[steps] = formula_error(task, groups, formula, steps)
        return errors[steps] <= limit
    hi = 1
    while not ok(hi):
        hi *= 2
        if hi > top:
            return None, None
    lo = hi // 2
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if ok(mid) else (mid, hi)
    return hi, errors[hi]


def choose_order(size, grouping, formula, t=T_SHARED, log=print):
    """The order of the groups with the fewest rotations at its least step count, ties by the lower error. An estimate."""
    task, rows = family_task(size, t), []
    for order in itertools.permutations(GROUPS[grouping]):
        groups = groups_of(task, grouping, order)
        steps, error = least_steps(task, groups, formula)
        if steps is None:
            continue
        rows.append({"order": list(order), "steps": steps, "rotations": rotations(groups, t, formula, steps),
                     "error_over_epsilon": round(error / EPS, 4)})
        log(f"  {size}q {grouping} {formula} {'-'.join(order)}: steps {steps}, rotations {rows[-1]['rotations']}, "
            f"error/eps {error / EPS:.3f}")
    best = min(rows, key=lambda r: (r["rotations"], r["error_over_epsilon"]))
    return best, rows


# --- stored rows ---

def key_of(t, size, formula, grouping, layout=None, ancillas=None):
    head = f"t{t:g}/{size}q/{formula}/{grouping}"
    return head if layout is None else f"{head}/{layout}-{ancillas}"


def load():
    data = json.loads(RESULTS.read_text()) if RESULTS.exists() else {}
    return {"chains": {}, "orders": {}, "rows": {}, **data}


def store(section, key, value):
    """Add one entry under a lock, since two tunings may run at once."""
    with open(pathlib.Path(tempfile.gettempdir()) / "schwinger_family_results.lock", "w") as lock:  # nothing to keep
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = load()
        data[section][key] = value
        data = {s: dict(sorted(data[s].items())) for s in sorted(data)}
        RESULTS.write_text(json.dumps(data, indent=1) + "\n")


def stored_order(t, size, formula, grouping):
    entry = load()["orders"].get(key_of(t, size, formula, grouping))
    if entry is None:
        raise SystemExit(f"no stored order for {key_of(t, size, formula, grouping)}: run `orders` first")
    return entry["order"]


def row_of(receipt, steps, precision, order, seconds):
    res, err = receipt["resources"], receipt["error"]
    return {"order": order, "steps": steps, "precision": precision, "ancillas": res["ancillas"],
            "t_count": res["t_count"], "t_depth": res["t_depth"], "gates": res["total_gates"],
            "error": err["achieved_error"], "error_upper": err["numerical_upper_bound"],
            "dense_ops": receipt["dense_ops"], "passed": receipt["passed"],
            "verify_seconds": receipt["verify_seconds"], "tune_seconds": round(seconds, 1)}


def circuit_of(task, grouping, order, formula, layout, ancillas, steps, precision, synth=None):
    return v03.build(task, synth or baselines.GridSynth(), groups=groups_of(task, grouping, order), order=formula,
                     steps=steps, mode="plain" if layout == "plain" else "share", ancillas=ancillas,
                     precision=precision)


def tune_steps(task, build, steps_list, log=print):
    """The precision search of baselines.tune_suzuki at given step counts only: (circuit, receipt, steps, precision).

    tune_suzuki also tries one or two step counts past the cheapest, which doubles or triples the simulations. With
    2 ancillas at 10 qubits that does not fit the compute budget of the note, so there the step counts are given: the
    fewest whose error with exact rotations passes, and one more where the note says so.
    """
    suite, U, n = verify.load_suite(), _target(task["target_qubits"], task["t"]), task["target_qubits"]
    limit, best = baselines.MAX_ERROR_OVER_EPSILON * task["epsilon"], None
    for steps in steps_list:
        c = build(baselines.ExactRz(), steps, None)
        gates = [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in c["gates"]]
        err, rots = baselines._circuit_error(c["n_qubits"], gates, U), sum(isinstance(g[0], verify.Rz) for g in gates)
        if err > limit:
            log(f"    steps={steps}: the formula's own error is {err / task['epsilon']:.3f} epsilon")
            continue
        guess = math.log10(math.sqrt(max(limit ** 2 - err ** 2, 0.01 * limit ** 2)) / math.sqrt(rots))
        lo, hi, found, synth = guess - 0.8, guess + 0.4, None, baselines.GridSynth()
        for _ in range(baselines.PRECISION_ROUNDS):
            mid = 0.5 * (lo + hi)
            c = build(synth, steps, 10.0 ** mid)
            try:
                n_qubits, _, gates = verify.validate_circuit_structure(c, task, suite)
            except ValueError as e:
                log(f"    steps={steps}: {e}")
                break
            if baselines._circuit_error(n_qubits, gates, U) <= limit:
                lo = mid
                r = verify.count_resources(n_qubits, n_qubits - n, gates)
                if found is None or (r["t_count"], r["t_depth"]) < found[0]:
                    found = ((r["t_count"], r["t_depth"]), c, steps, 10.0 ** mid)
            else:
                hi = mid
        if found is not None:
            log(f"    steps={steps}: precision={found[3]:.3e} T={found[0][0]} D={found[0][1]} trotter/eps="
                f"{err / task['epsilon']:.3f}")
            best = found if best is None or found[0] < best[0] else best
    if best is None:
        return None
    _, c, steps, precision = best
    return c, verify.verify_circuit(c, task=task, U_tgt=U), steps, precision


def tune(size, formula, grouping, layout, ancillas, t=T_SHARED, steps_list=None, log=print):
    """One baseline tuned by baselines.tune_suzuki through v03_candidates.tune, with its receipt stored.

    With `steps_list`, the same precision search at those step counts only (tune_steps).
    """
    if (layout == "share") != bool(ancillas):
        raise SystemExit("ancillas go with the layout `share`, and only with it")
    order, task = stored_order(t, size, formula, grouping), family_task(size, t)
    start = time.perf_counter()
    if steps_list:
        best = tune_steps(task, lambda synth, steps, precision: circuit_of(
            task, grouping, order, formula, layout, ancillas, steps, precision, synth), steps_list, log)
    else:
        best = v03.tune(task, groups_of(task, grouping, order), formula, "plain" if layout == "plain" else "share",
                        ancillas, log=log)
    key = key_of(t, size, formula, grouping, layout, ancillas)
    if best is None:
        store("rows", key, {"order": order, "passed": False, "reason": "nothing passes within the caps"})
        log(f"{key}: nothing passes within the caps")
        return None
    _, receipt, steps, precision = best
    row = row_of(receipt, steps, precision, order, time.perf_counter() - start)
    row["search"] = f"steps given: {list(steps_list)}" if steps_list else "tune_suzuki"
    store("rows", key, row)
    log(f"RESULT {key}: " + json.dumps(row))
    return row


def rebuild(key, log=print):
    """A stored row's circuit from its recipe, verified again. Returns the new row."""
    row = load()["rows"][key]
    t, size, formula, grouping, tail = key.split("/")
    layout, ancillas = tail.rsplit("-", 1)
    task = family_task(int(size[:-1]), float(t[1:]))
    circuit = circuit_of(task, grouping, row["order"], int(formula) if formula.isdigit() else formula, layout,
                         int(ancillas), row["steps"], row["precision"])
    receipt = verify.verify_circuit(circuit, task=task)
    again = row_of(receipt, row["steps"], row["precision"], row["order"], 0.0)
    same = all(again[k] == row[k] for k in ("t_count", "t_depth", "gates", "dense_ops", "passed"))
    log(f"{key}: passed {again['passed']}, T {again['t_count']}, T-depth {again['t_depth']}, error "
        f"{again['error']:.4e}, dense ops {again['dense_ops']}; equal to the stored row: {same}")
    return again


# --- words: what a choice of precision, a pairing or a sharing has to work on ---

def step_angles(groups, t, formula=4):
    """The size of every rotation of one step, factor by factor."""
    return [[abs(c * dt) for _, c in groups[k]] for k, dt in baselines.suzuki_schedule(len(groups), t, 1, formula)]


def words(groups, t, formula=4):
    """(distinct angles, rotations, rotations with a partner of equal size in their factor) of one step."""
    factors = [[round(a, 12) for a in f] for f in step_angles(groups, t, formula)]
    partnered = sum(sum(f.count(a) >= 2 for a in f) for f in factors)
    return len({a for f in factors for a in f}), sum(map(len, factors)), partnered


def chain_members(name):
    family = verify.load_family(verify.load_suite(), CHAINS[name][0])
    return [(m["label"], m["size"], m["task"]) for m in family["members"]]


def chain_words(name, size):
    """words() of every member of a chain family at a size, over its baseline grouping."""
    out = {}
    for label, n, task in chain_members(name):
        if n == size:
            terms = [(p, float(c)) for p, c in task["terms"] if set(p) != {"I"}]
            out[label] = words(baselines.split_terms(terms, CHAINS[name][1]), task["t"])
    return out


# --- commands ---

def census(t=T_SHARED, log=print):
    for size in SIZES:
        task = family_task(size, t)
        terms = [(p, c) for p, c in task["terms"]]
        ev = np.linalg.eigvalsh(v03.hamiltonian_matrix(size, terms))
        spread = float(ev[-1] - ev[0])
        ph = np.sort(np.mod(-ev * t, 2 * math.pi))
        gap = np.max(np.diff(np.concatenate([ph, [ph[0] + 2 * math.pi]])))
        kinds = {}
        for p, _ in terms:
            sup = [q for q, ch in enumerate(p) if ch != "I"]
            name = "".join(sorted(set(p) - {"I"})) * len(sup) + (f" range {sup[-1] - sup[0]}" if len(sup) > 1 else "")
            kinds[name] = kinds.get(name, 0) + 1
        distinct, rots, partnered = words(groups_of(task, "even-odd-diagonal"), t)
        log(f"{size} qubits: {len(terms)} terms {kinds}; lambda_1 t = {t * sum(abs(c) for _, c in terms):.3f}; spread "
            f"{spread:.4f}, spectral-rule t = {math.pi / spread:.4f}, spread x t = {spread * t:.3f} at t = {t:g}; "
            f"identity error {2 * math.sin((2 * math.pi - gap) / 4):.3f}; Suzuki 4 step: {distinct} distinct "
            f"angles, {partnered} of {rots} rotations with an equal partner in their factor")
    for name in CHAINS:
        for size in SCORED:
            for label, (distinct, rots, partnered) in chain_words(name, size).items():
                log(f"{name} {label}: Suzuki 4 step over {CHAINS[name][1]}: {distinct} distinct angles, "
                    f"{partnered} of {rots} rotations with an equal partner in their factor")


def steps_estimate(sizes, times, formulas, log=print):
    """The fewest steps by formula at each time, over every order of the even-odd-diagonal groups. An estimate."""
    for t, size, formula in itertools.product(times, sizes, formulas):
        task, found = family_task(size, t), []
        for order in itertools.permutations(GROUPS["even-odd-diagonal"]):
            steps, error = least_steps(task, groups_of(task, "even-odd-diagonal", order), formula)
            found.append((steps, error, order))
        steps, error, order = min(found)
        log(f"t = {t:g}, {size} qubits, {formula}: fewest steps {steps} ({'-'.join(order)}, error/eps "
            f"{error / EPS:.3f}); by order: {sorted({s for s, _, _ in found})}")


def two_rate_schedule(t, steps, formula):
    """[group, time] over (even hops, odd hops, Z, ZZ): the ZZ couplings once a step, in second order, around `formula`."""
    dt, seq = t / steps, []
    for _ in range(steps):
        for k, x in [[3, dt / 2], *baselines.suzuki_schedule(3, dt, 1, formula), [3, dt / 2]]:
            if seq and seq[-1][0] == k:
                seq[-1][1] += x
            else:
                seq.append([k, x])
    return seq


def two_rate(sizes, times, formulas, log=print):
    """An estimate outside the note's criteria: would applying the small ZZ couplings less often save rotations?

    Fewest steps with exact rotations, and rotations, for the two-rate schedule against the plain formula in the
    baseline order. No circuit is built.
    """
    for t, size, formula in itertools.product(times, sizes, formulas):
        task = family_task(size, t)
        even, odd, diagonal = groups_of(task, "even-odd-diagonal")
        groups = [even, odd, *([x for x in diagonal if x[0].count("Z") == weight] for weight in (1, 2))]
        plain_steps, plain_error = least_steps(task, [even, odd, diagonal], formula)
        plain = rotations([even, odd, diagonal], t, formula, plain_steps)
        for steps in range(1, 65):
            seq = two_rate_schedule(t, steps, formula)
            with mock.patch.object(baselines, "suzuki_schedule", lambda *a, seq=seq: seq):
                error = formula_error(task, groups, formula, steps)
            if error <= baselines.MAX_ERROR_OVER_EPSILON * EPS:
                break
        rots = sum(len(groups[k]) for k, _ in seq)
        log(f"t = {t:g}, {size} qubits, {formula}: two-rate {steps} steps, {rots} rotations, error/eps "
            f"{error / EPS:.3f}; plain {plain_steps} steps, {plain} rotations, error/eps {plain_error / EPS:.3f}")


def chain_entry(path, suite=None):
    """A committed family baseline: its figures at each size, counted by the verifier without simulating, and its recipe."""
    entry = verify.structural_family_entry(path, suite or verify.load_suite())
    if entry is None:
        return None
    recipe = json.loads((path / "submission.json").read_text()).get("recipe", {})
    return {"family_id": entry["family_id"],
            "sizes": {str(s["size"]): s["resources"] for s in entry["sizes"]},
            "steps": {label: m["steps"] for label, m in recipe.get("members", {}).items()},
            "formula": recipe.get("order"), "grouping": recipe.get("grouping"), "ancillas": recipe.get("ancillas")}


def count_chain_baselines():
    """{family: {entry id: chain_entry}} for every committed baseline of the two chain families. Half a minute."""
    suite, out = verify.load_suite(), {}
    for name, (family_id, _) in CHAINS.items():
        found = {path.name: chain_entry(path, suite)
                 for path in sorted((ROOT / "submissions").glob(f"baseline-{name}-chain-*"))}
        out[name] = {sid: e for sid, e in found.items() if e is not None and e["family_id"] == family_id}
    return out


def chain_baselines():
    """The counts stored by the command `chains`, or counted now if none are stored."""
    return load()["chains"] or count_chain_baselines()


def chain_figure(entries, size, formula, grouping, ancillas, axis="t_count"):
    for e in entries.values():
        if (e["formula"], e["grouping"], e["ancillas"]) == (formula, grouping, ancillas):
            return e["sizes"][str(size)][axis]
    return None


def chain_levers(size):
    """M1, M2, M4-T and M4-D of the two chain families at a size, from their committed baselines, and M3 recomputed."""
    c = chain_baselines()
    hb, hu = c["heisenberg"], c["hubbard"]
    bond, eo, hop = baselines.BOND_BLOCKS, "even-odd", "even-odd-hopping"
    out = {"heisenberg": {}, "hubbard": {}}
    s4 = chain_figure(hb, size, 4, bond, None)
    out["heisenberg"]["M1"] = min(chain_figure(hb, size, f, bond, None) for f in ("bm4", "o4")) / s4
    out["heisenberg"]["M1 (BM4)"] = chain_figure(hb, size, "bm4", bond, None) / s4
    two = [chain_figure(hb, size, 4, "pauli-type", None), chain_figure(hb, size, 4, eo, 0)]
    out["heisenberg"]["M2"] = min(two) / max(two)
    out["heisenberg"]["M2 (with bond blocks)"] = min(*two, s4) / max(*two, s4)
    out["hubbard"]["M1"] = out["hubbard"]["M1 (BM4)"] = (chain_figure(hu, size, "bm4", hop, 0)
                                                         / chain_figure(hu, size, 4, hop, 0))
    out["hubbard"]["M2"] = 1.0
    for name, entries, grouping in (("heisenberg", hb, eo), ("hubbard", hu, hop)):
        for formula, tag in ((4, ""), ("bm4", " (BM4)")):
            base = chain_figure(entries, size, formula, grouping, 0)
            if base is None:  # no committed Heisenberg BM4 baseline over even and odd bonds without ancillas
                continue
            out[name]["M4-T" + tag] = min(chain_figure(entries, size, formula, grouping, a) for a in (1, 2)) / base
            out[name]["M4-D" + tag] = (chain_figure(entries, size, formula, grouping, 2, "t_depth")
                                       / chain_figure(entries, size, formula, grouping, 0, "t_depth"))
        out[name]["M3"] = max(w[0] for w in chain_words(name, size).values())
    return out


def schwinger_levers(size, t=T_SHARED, rows=None):
    """The same figures for this family, from the stored rows. A figure whose rows are missing is left out."""
    rows = load()["rows"] if rows is None else rows

    def get(formula, grouping, layout, ancillas, axis="t_count"):
        row = rows.get(key_of(t, size, formula, grouping, layout, ancillas))
        return row[axis] if row and row.get("passed") else None

    def best(formula, grouping):
        found = [x for x in (get(formula, grouping, "plain", 0), get(formula, grouping, "parallel", 0)) if x]
        return min(found) if found else None
    eod, out = "even-odd-diagonal", {}
    s4, bm4, o4, pauli = best(4, eod), best("bm4", eod), best("o4", eod), best(4, "pauli-type")
    if s4 and bm4 and o4:
        out["M1"], out["M1 (BM4)"] = min(bm4, o4) / s4, bm4 / s4
    if s4 and pauli:
        out["M2"] = min(s4, pauli) / max(s4, pauli)
    out["M3"] = words(groups_of(family_task(size, t), eod), t)[0]
    for formula, tag in ((4, ""), ("bm4", " (BM4)"), ("o4", " (O4)")):
        base, shared = get(formula, eod, "parallel", 0), [get(formula, eod, "share", a) for a in (1, 2)]
        if base and any(shared):  # the better of the ancilla baselines that exist within the caps
            out["M4-T" + tag] = min(x for x in shared if x) / base
        if base and shared[1]:
            out["M4-D" + tag] = get(formula, eod, "share", 2, "t_depth") / get(formula, eod, "parallel", 0, "t_depth")
    return out


def differs(x, y):
    return x / y > 1.2 or y / x > 1.2


def chains(log=print):
    counted = count_chain_baselines()
    for name, entries in counted.items():
        store("chains", name, entries)
        for sid, e in entries.items():
            steps = {size: sorted({s for label, s in e["steps"].items() if label.startswith(f"{size}q")})
                     for size in SCORED}
            log(f"{sid}: " + "; ".join(f"{size}q T {e['sizes'][str(size)]['t_count']}, T-depth "
                                       f"{e['sizes'][str(size)]['t_depth']}, steps {steps[size]}" for size in SCORED))
    for size in SCORED:
        for name, levers in chain_levers(size).items():
            log(f"{name} at {size} qubits: " + ", ".join(f"{k} = {v:.3f}" if isinstance(v, float) else f"{k} = {v}"
                                                        for k, v in levers.items()))


def report(t=T_SHARED, log=print):
    rows = {k: r for k, r in load()["rows"].items() if k.startswith(f"t{t:g}/")}
    names = {4: "Suzuki 4", 2: "Suzuki 2", "bm4": "BM4", "o4": "O4"}
    log("| qubits | formula | order | layout | ancillas | steps | T-count | T-depth | error | dense ops |")
    log("|---:|---|---|---|---:|---:|---:|---:|---:|---:|")

    def position(item):
        _, size, formula, grouping, tail = item[0].split("/")
        return (int(size[:-1]), grouping, ["2", "4", "bm4", "o4"].index(formula),
                ["plain-0", "parallel-0", "share-1", "share-2"].index(tail))
    for key, r in sorted(rows.items(), key=position):
        _, size, formula, grouping, tail = key.split("/")
        # The groups from the outermost to the centre, by initial: even, odd, diagonal, or xx, yy, diagonal.
        head = f"| {size[:-1]} | {names[_formula(formula)]} | {' '.join(g[0] for g in r['order'])} | {tail.rsplit('-', 1)[0]} | "
        if not r.get("passed"):
            log(head + f"{tail.rsplit('-', 1)[1]} | | | | {r['reason']} | |")
            continue
        log(head + f"{r['ancillas']} | {r['steps']} | {r['t_count']:,} | {r['t_depth']:,} | {r['error']:.3e} | "
            f"{r['dense_ops']:,} |")
    for size in SCORED:
        ours, theirs = schwinger_levers(size, t), chain_levers(size)
        log(f"\n{size} qubits, t = {t:g}:")
        log("| figure | Schwinger | Heisenberg | Hubbard | differs from both by more than 20% |")
        log("|---|---:|---:|---:|---|")
        for name in sorted(set(ours) | set(theirs["heisenberg"]) | set(theirs["hubbard"])):
            cells = [d.get(name) for d in (ours, theirs["heisenberg"], theirs["hubbard"])]
            text = ["" if c is None else f"{c:.3f}" if isinstance(c, float) else str(c) for c in cells]
            verdict = "" if None in cells else "yes" if all(differs(cells[0], c) for c in cells[1:]) else "no"
            log(f"| {name} | {text[0]} | {text[1]} | {text[2]} | {verdict} |")
        plain = {k: r for k, r in rows.items() if k.split("/")[1] == f"{size}q" and r.get("passed")
                 and r["ancillas"] == 0}
        if plain:
            key = min(plain, key=lambda k: (plain[k]["t_count"], plain[k]["t_depth"]))
            log(f"best without ancillas: {key}, {plain[key]['steps']} steps, T {plain[key]['t_count']:,}")


def _formula(text):
    return int(text) if text.isdigit() else text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["check", "census", "steps", "two-rate", "orders", "tune", "rebuild", "chains",
                                        "report"])
    ap.add_argument("keys", nargs="*", help="rebuild: keys of stored rows")
    ap.add_argument("--size", type=int, nargs="+", default=list(SIZES), choices=SIZES)
    ap.add_argument("--formula", nargs="+", default=[str(f) for f in FORMULAS])
    ap.add_argument("--grouping", nargs="+", default=["even-odd-diagonal"], choices=list(GROUPS))
    ap.add_argument("--layout", nargs="+", default=["plain"], choices=LAYOUTS)
    ap.add_argument("--ancillas", type=int, nargs="+", default=[0])
    ap.add_argument("--time", type=float, nargs="+", default=[T_SHARED])
    ap.add_argument("--steps", type=int, nargs="+", help="tune: search the precision at these step counts only")
    a = ap.parse_args()
    formulas = [_formula(f) for f in a.formula]
    if a.command == "check":
        sys.exit(0 if check() else 1)
    elif a.command == "census":
        census(a.time[0])
    elif a.command == "steps":
        steps_estimate(a.size, a.time, formulas)
    elif a.command == "two-rate":
        two_rate(a.size, a.time, formulas)
    elif a.command == "orders":
        for t, size, grouping, formula in itertools.product(a.time, a.size, a.grouping, formulas):
            best, rows = choose_order(size, grouping, formula, t)
            store("orders", key_of(t, size, formula, grouping), {**best, "tried": rows})
            print(f"{key_of(t, size, formula, grouping)}: {'-'.join(best['order'])}", flush=True)
    elif a.command == "tune":
        for t, size, grouping, formula, layout in itertools.product(a.time, a.size, a.grouping, formulas, a.layout):
            for ancillas in (a.ancillas if layout == "share" else [0]):
                print(f"{key_of(t, size, formula, grouping, layout, ancillas)}:", flush=True)
                tune(size, formula, grouping, layout, ancillas, t, a.steps, log=lambda s: print(s, flush=True))
    elif a.command == "rebuild":
        for key in a.keys:
            rebuild(key)
    elif a.command == "chains":
        chains()
    else:
        report(a.time[0])


if __name__ == "__main__":
    main()
