"""Is the truncated Schwinger model at 100 qubits and t = 14 ready to be a second scored task?

    uv run --frozen --group dev python spikes/schwinger_t14.py check
    uv run --frozen --group dev python spikes/schwinger_t14.py tune --order 4          (also bm4, o4)
    uv run --frozen --group dev python spikes/schwinger_t14.py tune --order 4 --expansion 5 --max-work 120000000
    uv run --frozen --group dev python spikes/schwinger_t14.py fixed --order y4 --expansion 5 --middle 1 --steps 1160 --precision 1.5e-10
    uv run --frozen --group dev python spikes/schwinger_t14.py rebuild --row tune-4    (from the stored recipe)
    uv run --frozen --group dev python spikes/schwinger_t14.py work --order s6 [--expansion 4] [--middle 0]
    uv run --frozen --group dev python spikes/schwinger_t14.py rescale
    uv run --frozen --group dev python spikes/schwinger_t14.py ring

For fieldnotes/2026-12-26-schwinger-100q-t14-pilot.md. The task is the committed
lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3 with t = 14, the longest time of Farrell et al.
(arXiv:2401.08044v2), built here in memory; nothing under suite/ is written. The bound is that of
verify/certified.py and the tuning that of baselines/baselines.py, as they stand.

- check:   the terms of the task against the suite's builder, lambda_1 t, and the time against the committed task.
- tune:    baselines.tune_certified at t = 14 (committed grouping, expansion order 4), the formula written to
           the file format and parsed back, then structure(), certify() and resources(), timed; with the
           allowance the verifier makes on each word (certified.word_slack) summed over the circuit.
- fixed:   the same checks on one formula at given steps and precision, for the formulas the tuner does not know.
- rebuild: the same checks on the formula rebuilt from a stored recipe, without tuning.
- work:    units of work and the steps the bound allows for one formula, the cap lifted to --cap. "s6" is the
           sixth-order Suzuki formula, five fourth-order ones in a row: 5 times the factors of Suzuki 4.
           "y4" is the fourth-order formula of Forest and Ruth and of Yoshida, three second-order blocks: fewer.
- rescale: each committed t = 0.38 baseline at its own step size and precision, stretched to t = 14.
- ring:    the allowance on the words of the committed Heisenberg ring baseline, for comparison.

Every command appends one line to spikes/schwinger_t14_results.jsonl.
"""

import argparse
import json
import math
import pathlib
import sys
import time
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "verify"), str(ROOT / "baselines"), str(ROOT / "suite" / "generate")]
from verify import certified  # noqa: E402
import baselines  # noqa: E402

RESULTS = pathlib.Path(__file__).with_name("schwinger_t14_results.jsonl")
SHORT = "lattice-evolution.schwinger-truncated-100q-t0.38-eps1e-3"
RING = "lattice-evolution.heisenberg-ring-100q-t100-eps1e-3"
TIME = 14.0  # "We implement time evolution for t = {1, 2, ..., 14}" (arXiv:2401.08044v2, Sec. V)
GROUPING = baselines.CERTIFIED_GROUPING["schwinger_truncated"]
LIMIT = baselines.MAX_ERROR_OVER_EPSILON
S6_P = 1.0 / (4.0 - 4.0 ** (1.0 / 5.0))
Y4_W = 1.0 / (2.0 - 2.0 ** (1.0 / 3.0))


def load(task_id):
    return json.loads((ROOT / "suite" / "tasks" / f"{task_id}.json").read_text())


def task(t=TIME):
    tk = dict(load(SHORT))
    tk["id"] = f"lattice-evolution.schwinger-truncated-100q-t{t:g}-eps1e-3"
    tk["t"] = t
    tk["lambda1_t"] = round(t * math.fsum(abs(c) for _, c in tk["terms"]), 7)
    return tk


def store(kind, **row):
    line = json.dumps({"kind": kind, **row}, separators=(",", ":"))
    with RESULTS.open("a") as f:
        f.write(line + "\n")
    print(line, flush=True)


def stored():
    return [json.loads(x) for x in RESULTS.read_text().splitlines()] if RESULTS.exists() else []


def _chain(n_groups, t, shares, inner):
    seq = []
    for share in shares:
        for k, time_ in baselines.suzuki_schedule(n_groups, share * t, 1, inner):
            if seq and seq[-1][0] == k:
                seq[-1][1] += time_
            else:
                seq.append([k, time_])
    return seq


def s6_schedule(n_groups, t):
    """[group, time] of one step of the sixth-order Suzuki formula: S4(p) S4(p) S4(1 - 4p) S4(p) S4(p)."""
    return _chain(n_groups, t, (S6_P, S6_P, 1.0 - 4.0 * S6_P, S6_P, S6_P), 4)


def y4_schedule(n_groups, t):
    """The fourth-order formula of Forest and Ruth, and of Yoshida: S2(w) S2(1 - 2w) S2(w), 3 blocks to Suzuki's 5."""
    return _chain(n_groups, t, (Y4_W, 1.0 - 2.0 * Y4_W, Y4_W), 2)


EXTRA = {"s6": s6_schedule, "y4": y4_schedule}


def formula(tk, order, middle, steps, precision, synth=None, expansion=None):
    """baselines.certified_formula, or the same for "s6" and "y4"; expansion overrides the model's order for the bound."""
    patch = {} if expansion is None else {tk["model"]: expansion}
    with mock.patch.dict(baselines.CERTIFIED_EXPANSION_BY_MODEL, patch):
        if order not in EXTRA:
            return baselines.certified_formula(tk, synth, order=order, grouping=GROUPING, middle=middle, steps=steps,
                                               precision=precision)
        groups = baselines.certified_groups(tk, GROUPING, middle)

        def word(angle):
            if precision is None:
                return ""
            return "".join(baselines.verify.GATE_LETTER[g] for g in synth.synthesize_rz(2.0 * angle, precision))
        factors = [[(*baselines._mask(p), c * time_, word(c * time_)) for p, c in groups[k]]
                   for k, time_ in EXTRA[order](len(groups), tk["t"] / steps)]
        return certified.Formula(steps, baselines.certified_expansion(tk), factors)


def rows_of(tk, order, middle, expansion, cap):
    unit = formula(tk, order, middle, 1, None, expansion=expansion)
    work = certified._Work(cap)
    rows = certified.formula_rows([{(x, z): c for x, z, c, _ in f} for f in unit.factors], certified.hamiltonian(tk),
                                  unit.order, work)
    return unit, rows, work.done


def bound_at(rows, steps):
    return steps * math.fsum(c / (m + 1) / steps ** (m + 1) for m, c in enumerate(rows)) * (1.0 + certified.ROUNDING)


def fewest_steps(rows, target):
    lo, hi = 0, 1
    while bound_at(rows, hi) > target:
        lo, hi = hi, 2 * hi
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if bound_at(rows, mid) <= target else (mid, hi)
    return hi


def slack_total(f):
    """The verifier's allowance on the words of the whole circuit: steps times the sum of word_slack."""
    return f.steps * math.fsum(certified.word_slack(w) for fac in f.factors for _, _, _, w in fac)


def measure(tk, f, recipe):
    """What the verifier says of a formula, read back from its file text, with times and the word allowance."""
    text = certified.dumps(tk["id"], f)
    t0 = time.perf_counter()
    g = certified.parse(text, "the formula")["formula"]
    certified.structure(g, tk)
    cert = certified.certify(g, tk)
    res = certified.resources(g, tk["target_qubits"])
    seconds = time.perf_counter() - t0
    eps, slack = tk["epsilon"], slack_total(g)
    uniform = (LIMIT * eps - cert["formula_bound"]) / res["rotations"]  # the precision the room allows each word
    return {**recipe, "t": tk["t"], "steps": res["steps"], "factors": res["factors"], "t_count": res["t_count"],
            "t_depth": res["t_depth"], "rotations": res["rotations"], "certified": cert["certified_error"],
            "formula_bound": cert["formula_bound"], "words": cert["word_error"], "work": cert["work"],
            "passed": cert["certified_error"] <= LIMIT * eps, "slack": slack, "slack_over_eps": slack / eps,
            "slack_over_words": slack / cert["word_error"] if cert["word_error"] else None,
            "precision_over_room": recipe["rotation_precision"] / uniform if uniform > 0 else None,
            "step_share": 1.0 / res["steps"], "bytes": len(text.encode()), "longest_word": max(
                len(w) for fac in g.factors for *_, w in fac), "verify_seconds": round(seconds, 1)}


def check():
    import build_suite
    tk, short = task(), load(SHORT)
    built = [[p, float(c)] for p, c in build_suite.schwinger_truncated(50)]
    same = built == [[p, float(c)] for p, c in tk["terms"]]
    groups = baselines.certified_groups(tk, GROUPING, 0)
    store("check", terms=len(tk["terms"]), builder_equal=same, lambda1=math.fsum(abs(c) for _, c in tk["terms"]),
          lambda1_t=tk["lambda1_t"], t=tk["t"], t_short=short["t"], ratio=tk["t"] / short["t"],
          groups=[len(g) for g in groups], max_work=tk["max_work"], max_terms=tk["max_terms"])
    if not same:
        raise SystemExit("the committed task's terms are not the builder's")


def tune(order, expansion=4, max_work=None):
    """At the task's own cap and expansion order 4 by default; another order needs the cap lifted in memory."""
    tk, t0 = task(), time.perf_counter()
    tk["max_work"] = max_work or tk["max_work"]
    with mock.patch.dict(baselines.CERTIFIED_EXPANSION_BY_MODEL, {tk["model"]: expansion}):
        f, recipe = baselines.tune_certified(tk, order, GROUPING, log=lambda m: print(m, flush=True))
    tuned = time.perf_counter() - t0
    kind = f"tune-{order}" if expansion == 4 and max_work is None else f"tune-{order}-expansion{expansion}"
    store(kind, **measure(tk, f, recipe), expansion=f.order, max_work=tk["max_work"], tune_seconds=round(tuned))


def fixed(order, expansion, middle, steps, precision):
    """One formula at given steps and precision, without tuning: for the formulas the tuner does not know."""
    tk = task()
    f = formula(tk, order, middle, steps, precision, baselines.GridSynth(), expansion=expansion)
    recipe = {"order": order, "grouping": GROUPING, "middle": middle, "steps": steps, "rotation_precision": precision}
    store(f"fixed-{order}-expansion{expansion}", **measure(tk, f, recipe), expansion=f.order, max_work=tk["max_work"])


def rebuild(name):
    row = next(r for r in stored() if r["kind"] == name)
    tk = task(row["t"])
    tk["max_work"] = row.get("max_work", tk["max_work"])
    f = formula(tk, row["order"], row["middle"], row["steps"], row["rotation_precision"], baselines.GridSynth(),
                expansion=row.get("expansion"))
    again = measure(tk, f, {k: row[k] for k in ("order", "grouping", "middle", "steps", "rotation_precision")})
    keys = ("t_count", "t_depth", "certified", "work", "bytes")
    store(f"rebuild-{name}", same={k: again[k] == row[k] for k in keys}, **{k: again[k] for k in keys})


def work(order, expansion, middle, cap):
    tk, t0 = task(), time.perf_counter()
    try:
        unit, rows, done = rows_of(tk, order, middle, expansion, cap)
    except certified.WorkCap:
        store("work", order=order, expansion=expansion, middle=middle, over=cap, seconds=round(time.perf_counter() - t0))
        return
    store("work", order=order, expansion=expansion, middle=middle, factors=len(unit.factors), rotations_a_step=unit.terms(),
          work=done, of_cap=done / tk["max_work"], steps_bound_only=fewest_steps(rows, LIMIT * tk["epsilon"]),
          steps_95=fewest_steps(rows, 0.95 * LIMIT * tk["epsilon"]), rows=[float(f"{r:.4g}") for r in rows],
          seconds=round(time.perf_counter() - t0))


def rescale():
    """Each committed t = 0.38 baseline, its step size and precision kept, at t = 14."""
    synth, tk, short = baselines.GridSynth(), task(), load(SHORT)
    for sub in sorted((ROOT / "submissions").glob("baseline-schwinger-truncated-100q-*-certified")):
        recipe = json.loads((sub / "submission.json").read_text())["recipe"]
        steps = math.ceil(recipe["steps"] * tk["t"] / short["t"])
        new = {k: recipe[k] for k in ("order", "grouping", "middle", "rotation_precision")} | {"steps": steps}
        bare = formula(tk, recipe["order"], recipe["middle"], steps, None)
        cert = certified.certify(bare, tk)
        f = formula(tk, recipe["order"], recipe["middle"], steps, recipe["rotation_precision"], synth)
        store("rescale", source=sub.name, source_steps=recipe["steps"], source_dt=short["t"] / recipe["steps"],
              dt=tk["t"] / steps, bound_without_words=cert["formula_bound"], **measure(tk, f, new))


def ring():
    """The allowance on the words of the committed Heisenberg ring baseline, by the same sums. No bound is run."""
    sub = ROOT / "submissions" / "baseline-heisenberg-ring-100q-suzuki4-certified"
    f = certified.parse((sub / "circuit.txt").read_text(), sub.name)["formula"]
    eps = load(RING)["epsilon"]
    words = f.steps * math.fsum(certified.word_error(w, c) + certified.word_slack(w) for fac in f.factors
                                for _, _, c, w in fac)
    slack, res = slack_total(f), certified.resources(f, 100)
    store("ring", source=sub.name, steps=f.steps, rotations=res["rotations"], t_count=res["t_count"], words=words,
          slack=slack, slack_over_eps=slack / eps, slack_over_words=slack / words,
          recipe_precision=json.loads((sub / "submission.json").read_text())["recipe"]["rotation_precision"])


def _order(text):
    return int(text) if text.isdigit() else text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["check", "tune", "fixed", "rebuild", "work", "rescale", "ring"])
    ap.add_argument("--order", type=_order, default=4)
    ap.add_argument("--expansion", type=int, default=4)
    ap.add_argument("--middle", type=int, default=0)
    ap.add_argument("--cap", type=int, default=240_000_000, help="work: stop a bound past this many units")
    ap.add_argument("--max-work", type=int, help="tune: the task's cap, lifted in memory")
    ap.add_argument("--steps", type=int, help="fixed: the steps")
    ap.add_argument("--precision", type=float, help="fixed: the precision of every word")
    ap.add_argument("--row", help="rebuild: the kind of a stored row, such as tune-4")
    a = ap.parse_args()
    if a.command == "check":
        check()
    elif a.command == "tune":
        tune(a.order, a.expansion, a.max_work)
    elif a.command == "fixed":
        fixed(a.order, a.expansion, a.middle, a.steps, a.precision)
    elif a.command == "rebuild":
        rebuild(a.row)
    elif a.command == "work":
        work(a.order, a.expansion, a.middle, a.cap)
    elif a.command == "rescale":
        rescale()
    else:
        ring()


if __name__ == "__main__":
    main()
