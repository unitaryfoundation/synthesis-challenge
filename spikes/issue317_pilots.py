"""Pilots 1 and 2 of issue #317: Non-Clifford Fusion and halved controlled Trotter steps.

    OMP_NUM_THREADS=1 uv run --frozen python spikes/issue317_pilots.py formula <task id> [--max-steps 12]
    OMP_NUM_THREADS=1 uv run --frozen python spikes/issue317_pilots.py build <task id> <method> --steps R \
        [--precision P | --tune LO HI] [--out gates.json]

For fieldnotes/2026-12-25-ncf-and-controlled-halving-pilots.md. Not trusted code: nothing in verify/ imports it.
Only the verifier's receipt (cli/synth.py new ... --dry-run on the gates written by --out) counts as a result.

Methods. On an uncontrolled task:
- `ncf-rzaxis`: research/kit/ncf.py, each merged unitary as an axis word and a gridsynth rotation;
- `ncf-trasyn`: the same with Trasyn (arXiv:2503.15843), the paper's synthesiser, if it is importable;
- `per-term`: one gridsynth word per Pauli rotation in task-file order, the paper's gridsynth baseline;
- `kit-groups`: the kit's diagonalised commuting groups, for reference.
On a controlled task:
- `halving` and `halving-step`: research/kit/halving.py on the whole circuit or per step, the middle split;
- `halving-ctl`: the same on the whole circuit with the middle factor controlled;
- `kit-controlled`: the kit's controlled construction, two axis words per controlled rotation.
Every method uses the second-order formula S2, fixed in advance, and one rotation precision for every word.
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


def build(task, method, steps, precision, synth=None):
    synth = synth or (EXACT if precision is None else rotations.GridSynth())
    fuse = ncf.exact if precision is None else None
    if method in ("ncf-rzaxis", "ncf-trasyn"):
        if fuse is None:
            fuse = ncf.rz_axis(synth) if method == "ncf-rzaxis" else trasyn_fuse()
        return ncf.circuit(task, fuse, synth, formula=FORMULA, steps=steps, precision=precision)
    if method == "per-term":
        return ncf.circuit(task, ncf.exact, synth, formula=FORMULA, steps=steps, precision=precision,
                           plan=per_term_plan(task))
    if method in ("kit-groups", "kit-controlled"):
        return formulas.circuit(task, synth, formula=FORMULA, steps=steps, precision=precision)
    if method.startswith("halving"):
        return halving.circuit(task, synth, formula=FORMULA, steps=steps, precision=precision,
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


def cmd_build(args):
    task, _ = verify.load_task(args.task)
    synth = rotations.GridSynth()

    def attempt(p):
        t0 = time.time()
        c = build(task, args.method, args.steps, p, synth)
        r = errors.check(task, c)
        r.update(precision=p, seconds=round(time.time() - t0, 1), gates=len(c["gates"]))
        print(json.dumps(r), flush=True)
        return c, r

    if args.precision:
        best = attempt(args.precision)
    else:  # bisect on a log scale for the loosest shared precision that passes, then a few points past it
        if args.tune:
            lo, hi = args.tune  # lo passes, hi need not
        else:  # from the formula's own error and the number of words, adding word errors in the worst case
            c = build(task, args.method, args.steps, None)
            words = sum(g[0] in ("RZ", "U2") for g in c["gates"])
            budget = 0.98 * task["epsilon"] - error(task, c)
            lo = 0.9 * budget / words
            hi = 40 * lo
            print(json.dumps({"words": words, "budget": budget, "lo": lo, "hi": hi}), flush=True)
        best = attempt(lo)
        if not best[1]["ok"]:
            raise SystemExit("the tight end does not pass")
        for _ in range(args.rounds):
            mid = math.sqrt(lo * hi)
            c, r = attempt(mid)
            if r["ok"]:
                lo, best = mid, (c, r)
            else:
                hi = mid
        for f in (1.03, 1.06, 1.1):
            c, r = attempt(lo * f)
            if r["ok"] and r["t_count"] < best[1]["t_count"]:
                best = (c, r)
    c, r = best
    print(json.dumps({"best": r}))
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps([g for g in c["gates"]]) + "\n")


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
    bp.add_argument("--precision", type=float)
    bp.add_argument("--tune", type=float, nargs=2)
    bp.add_argument("--rounds", type=int, default=7)
    bp.add_argument("--out")
    args = ap.parse_args(argv)
    {"formula": cmd_formula, "build": cmd_build}[args.cmd](args)


if __name__ == "__main__":
    main()
