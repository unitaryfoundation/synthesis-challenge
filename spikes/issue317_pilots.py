"""Pilots 1 and 2 of issue #317: Non-Clifford Fusion and halved controlled Trotter steps.

    OMP_NUM_THREADS=1 uv run --frozen python spikes/issue317_pilots.py formula <task id> [--max-steps 12]
    OMP_NUM_THREADS=1 uv run --frozen python spikes/issue317_pilots.py build <task id> <method> --steps R \
        [--formula S2|O4|...] [--precision P | --tune LO HI] [--out gates.json]
    OMP_NUM_THREADS=1 uv run --frozen python spikes/issue317_pilots.py rows [--only TEXT] [--out-dir DIR]

For fieldnotes/2026-12-25-ncf-and-controlled-halving-pilots.md. Not trusted code: nothing in verify/ imports it.
Only the verifier's receipt (cli/synth.py new ... --dry-run on the gates written by --out) counts as a result.

Methods. On an uncontrolled task:
- `ncf-rzaxis`: research/kit/ncf.py, each merged unitary as an axis word and a gridsynth rotation;
- `ncf-trasyn`: the same with Trasyn (arXiv:2503.15843), the paper's synthesiser, if it is importable;
- `ncf-quicksynth`: the same with QuickSynth (https://github.com/ParityQC/quicksynth) on Clifford+T, if it is importable;
- `per-term`: one gridsynth word per Pauli rotation in task-file order, the paper's gridsynth baseline;
- `kit-groups`: the kit's diagonalised commuting groups, for reference.
On a controlled task:
- `halving` and `halving-step`: research/kit/halving.py on the whole circuit or per step, the middle split;
- `halving-ctl`: the same on the whole circuit with the middle factor controlled;
- `kit-controlled`: the kit's controlled construction, two axis words per controlled rotation.
Every method uses one rotation precision for every word, and the second-order formula S2 unless --formula says
otherwise. `rows` rebuilds every row of the fieldnote's tables at its recorded precision, printed in full, and writes
each gate list for `cli/synth.py new ... --dry-run` when --out-dir is given.
"""

import argparse
import json
import math
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research"))
from kit import errors, formulas, halving, ncf, rotations  # noqa: E402

import verify  # noqa: E402

FORMULA = "S2"
EXACT = rotations.ExactRz()
# The tightest shared precision a method can reach: axis words (baselines/axis_words.py) stop at 38 T gates, about
# 2e-6 of the axis. ncf-rzaxis spends half its precision on the axis word, the controlled methods all of it.
FLOOR = {"ncf-rzaxis": 8e-6, "kit-controlled": 4e-6, "halving-ctl": 4e-6}

# The rows of the fieldnote's tables: (task, method, formula, steps, precision). Each precision is the repr of the
# value the tuning kept; `rows` rebuilds them.
HUBBARD_2X2 = "lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3"
HEISENBERG = "lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3"
LIH = "molecular-evolution.lih-8q-controlled-t0.63-eps1e-3"
HUBBARD_1X4 = "lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3"
ROWS = [
    (HUBBARD_2X2, "ncf-rzaxis", "S2", 8, 3.223709795470626e-05),
    (HUBBARD_2X2, "per-term", "S2", 8, 1.2474322869038032e-05),
    (HUBBARD_2X2, "per-term", "S2", 7, 1.0954451150103323e-05),
    (HUBBARD_2X2, "kit-groups", "S2", 7, 7.963619574048692e-06),
    (HEISENBERG, "ncf-rzaxis", "S2", 7, 2.0837551199977558e-05),
    (HEISENBERG, "per-term", "S2", 7, 1.3029809331487845e-05),
    (HEISENBERG, "per-term", "S2", 6, 6.368293530756276e-06),
    (HEISENBERG, "kit-groups", "S2", 6, 6.368293530756276e-06),
    (LIH, "halving", "S2", 1, 5.8694712036306616e-05),
    (LIH, "kit-controlled", "S2", 1, 2.7749581703372582e-05),
    (LIH, "halving", "O4", 1, 2.1136136551200755e-05),
    (HUBBARD_1X4, "halving", "S2", 8, 1.927083462646653e-05),
    (HUBBARD_1X4, "halving-step", "S2", 8, 9.073635225472181e-06),
    (HUBBARD_1X4, "kit-controlled", "S2", 8, 1.3239003678587493e-05),
    (HUBBARD_1X4, "halving", "O4", 1, 5.509619725490644e-05),
    (HUBBARD_1X4, "halving", "S4", 1, 5.790193987904957e-05),
    # fieldnotes/2027-01-01-ncf-with-quicksynth.md; these need QuickSynth, so they come last.
    (HUBBARD_2X2, "ncf-quicksynth", "S2", 7, 1.0080661131042976e-05),
    (HUBBARD_2X2, "ncf-quicksynth", "S2", 8, 9.826895219653142e-06),
    (HEISENBERG, "ncf-quicksynth", "S2", 6, 7.799802178729649e-06),
    (HEISENBERG, "ncf-quicksynth", "S2", 7, 1.2345214418306374e-05),
]


def per_term_plan(task):
    once, _, _ = ncf.sweep(task)
    done = {p for p, _ in once}
    rest = [(p, float(c)) for p, c in task["terms"] if set(p) != {"I"} and p not in done]
    return once, [[term] for term in rest], ["commuting"] * len(rest)


def trasyn_fuse(budgets=((13, 13, 13), (13, 13, 13, 13)), samples=2000):
    """The paper's synthesiser: Trasyn, with per-tensor budgets and a fixed sample count (no memory probe)."""
    import trasyn

    letters = {"t": "T", "s": "S", "h": "H", "x": "X", "y": "Y", "z": "Z"}
    cache = {}

    def make(U, precision):
        key = (tuple(round(v, 12) for v in U.ravel().view(float)), precision)
        if key not in cache:
            best = None
            for budget in budgets:
                seq, _, _ = trasyn.synthesize(U, list(budget), error_threshold=precision, num_attempts=3,
                                              num_samples=samples, gpu=False, rng=0)
                word = tuple(letters[c] for c in reversed(seq))
                err = ncf.distance(U, ncf.word_matrix(word))
                if best is None or err < best[0]:
                    best = (err, word)
                if err <= precision:
                    break
            cache[key] = best[1]
        return cache[key]
    return make


def quicksynth_fuse():
    """QuickSynth on Clifford+T: one word per merged unitary, its distance checked here as well."""
    import quicksynth

    letters = {"t": ("Tdg",), "s": ("Sdg",), "T": ("T",), "S": ("S",), "H": ("H",), "X": ("X",), "Y": ("Y",), "Z": ("Z",)}
    solver = quicksynth.QuickSynth(gateset="clifford_t")
    cache = {}

    def make(U, precision):
        key = (tuple(round(v, 12) for v in U.ravel().view(float)), precision)
        if key not in cache:
            word = tuple(g for c in solver.synthesise(U, precision).gates for g in letters[c])
            err = ncf.distance(U, ncf.word_matrix(word))
            if err > precision * (1 + 1e-6):
                raise ValueError(f"QuickSynth's word is {err!r} from its target, above {precision!r}")
            cache[key] = word
        return cache[key]
    return make


def build(task, method, steps, precision, synth=None, formula=FORMULA):
    synth = synth or (EXACT if precision is None else rotations.GridSynth())
    fuse = ncf.exact if precision is None else None
    if method in ("ncf-rzaxis", "ncf-trasyn", "ncf-quicksynth"):
        if fuse is None:
            fuse = {"ncf-rzaxis": lambda: ncf.rz_axis(synth), "ncf-trasyn": trasyn_fuse,
                    "ncf-quicksynth": quicksynth_fuse}[method]()
        return ncf.circuit(task, fuse, synth, formula=formula, steps=steps, precision=precision)
    if method == "per-term":
        return ncf.circuit(task, ncf.exact, synth, formula=formula, steps=steps, precision=precision,
                           plan=per_term_plan(task))
    if method in ("kit-groups", "kit-controlled"):
        return formulas.circuit(task, synth, formula=formula, steps=steps, precision=precision)
    if method.startswith("halving"):
        return halving.circuit(task, synth, formula=formula, steps=steps, precision=precision,
                               per_step=method == "halving-step", middle="controlled" if method == "halving-ctl" else "split")
    raise ValueError(method)


def error(task, circuit):
    if any(g[0] == "U2" for g in circuit["gates"]):
        return ncf.error(task, circuit)
    return errors.error(task, circuit)


def methods_for(task):
    if task["controlled"]:
        return ["halving", "halving-step", "halving-ctl", "kit-controlled"]
    return ["ncf-rzaxis", "per-term", "kit-groups"]


def cmd_formula(args):
    task, _ = verify.load_task(args.task)
    if not task["controlled"]:
        once, gs, kinds = ncf.sweep(task)
        fused = [g for g, k in zip(gs, kinds) if k == "fused"]
        print(json.dumps({"once": len(once), "fused_groups": len(fused),
                          "fused_sizes": [len(g) for g in fused],
                          "commuting": sum(len(g) for g, k in zip(gs, kinds) if k == "commuting"),
                          "groups": [[p for p, _ in g] for g in gs]}))
    for method in methods_for(task):
        if method in ("halving-ctl", "kit-controlled"):
            continue  # the same formula as `halving` with exact rotations
        for steps in range(1, args.max_steps + 1):
            t0 = time.time()
            e = error(task, build(task, method, steps, None))
            print(json.dumps({"method": method, "steps": steps, "formula_error": e,
                              "seconds": round(time.time() - t0, 1)}), flush=True)
            if e < 0.3 * task["epsilon"]:
                break


def default_range(task, method, steps, formula=FORMULA):
    """(lo, hi, info): where the bisection starts, from the formula's own error and its number of words.

    The word errors are added in the worst case, so lo passes unless it lies below what the method can synthesise;
    it is then raised to FLOOR, and info says so.
    """
    c = build(task, method, steps, None, formula=formula)
    words = sum(g[0] in ("RZ", "U2") for g in c["gates"])
    budget = 0.98 * task["epsilon"] - error(task, c)
    if budget <= 0:
        raise SystemExit(f"the formula alone misses epsilon: {0.98 * task['epsilon'] - budget!r}")
    raw = 0.9 * budget / words
    lo = max(raw, FLOOR.get(method, 0.0))
    return lo, max(40 * raw, 4 * lo), {"words": words, "budget": budget, "raw_lo": raw, "lo": lo, "clamped": lo > raw}


def attempt(task, method, steps, p, synth, formula=FORMULA):
    t0 = time.time()
    c = build(task, method, steps, p, synth, formula=formula)
    r = errors.check(task, c)
    r.update(precision=p, seconds=round(time.time() - t0, 1), gates=len(c["gates"]))
    print(json.dumps(r), flush=True)  # json writes a float as its repr, so every precision is printed in full
    return c, r


def tune(task, method, steps, synth, formula=FORMULA, bounds=None, rounds=7):
    """The circuit at the loosest shared precision that passes: a log-scale bisection, then a few points past it."""
    if bounds:
        lo, hi = bounds  # lo passes, hi need not
    else:
        lo, hi, info = default_range(task, method, steps, formula)
        print(json.dumps(info), flush=True)
    for _ in range(6):  # an axis word may still be out of reach near the floor: loosen until every word exists
        try:
            best = attempt(task, method, steps, lo, synth, formula)
            break
        except ValueError as exc:
            print(json.dumps({"precision": lo, "skipped": str(exc)}), flush=True)
            lo *= 1.5
    else:
        raise SystemExit("no precision near the floor has every word")
    if not best[1]["ok"]:
        raise SystemExit(f"the tight end {lo!r} does not pass")
    for _ in range(rounds):
        mid = math.sqrt(lo * hi)
        c, r = attempt(task, method, steps, mid, synth, formula)
        if r["ok"]:
            lo, best = mid, (c, r)
        else:
            hi = mid
    for f in (1.03, 1.06, 1.1):
        c, r = attempt(task, method, steps, lo * f, synth, formula)
        if r["ok"] and r["t_count"] < best[1]["t_count"]:
            best = (c, r)
    return best


def write(path, circuit):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(circuit["gates"]) + "\n")


def cmd_build(args):
    task, _ = verify.load_task(args.task)
    synth = rotations.GridSynth()
    if args.precision:
        c, r = attempt(task, args.method, args.steps, args.precision, synth, args.formula)
    else:
        c, r = tune(task, args.method, args.steps, synth, args.formula, args.tune, args.rounds)
    print(json.dumps({"best": r}))
    if args.out:
        write(args.out, c)


def cmd_rows(args):
    synth = rotations.GridSynth()
    for task_id, method, formula, steps, precision in ROWS:
        label = f"{task_id} {method} {formula} {steps}"
        if args.only and args.only not in label:
            continue
        task, _ = verify.load_task(task_id)
        print(f"== {label} at {precision!r}" if precision else f"== {label}, tuned", flush=True)
        if precision:
            c, r = attempt(task, method, steps, precision, synth, formula)
        else:
            c, r = tune(task, method, steps, synth, formula, rounds=args.rounds)
        print(json.dumps({"row": label, **r}), flush=True)
        if args.out_dir:
            name = f"{task_id.split('.', 1)[1]}-{method}-{formula}-r{steps}.json"
            write(pathlib.Path(args.out_dir) / name, c)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("formula")
    f.add_argument("task")
    f.add_argument("--max-steps", type=int, default=12)
    bp = sub.add_parser("build")
    bp.add_argument("task")
    bp.add_argument("method")
    bp.add_argument("--steps", type=int, required=True)
    bp.add_argument("--formula", default=FORMULA)
    bp.add_argument("--precision", type=float)
    bp.add_argument("--tune", type=float, nargs=2)
    bp.add_argument("--rounds", type=int, default=7)
    bp.add_argument("--out")
    rp = sub.add_parser("rows")
    rp.add_argument("--only")
    rp.add_argument("--out-dir")
    rp.add_argument("--rounds", type=int, default=7)
    args = ap.parse_args(argv)
    {"formula": cmd_formula, "build": cmd_build, "rows": cmd_rows}[args.cmd](args)


if __name__ == "__main__":
    main()
