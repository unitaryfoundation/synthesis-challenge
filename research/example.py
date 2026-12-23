"""Build a circuit from research/kit, keep the cheapest precision that passes, and write its gate list.

    uv run --frozen --group dev python research/example.py <task id> [--formula S4] [--steps 1]
        [--precision 3e-5 2e-5 ...] [--layer plain|paired|hamming_weight] [--ancillas 0] [--out gates.json]

The greedy groups, the formula you name and one precision for every rotation: a starting point to change, not an entry.
"""

import argparse
import json
import pathlib

import kit  # noqa: F401  puts verify/ on the import path
import verify
from kit import errors, formulas, rotations

LAYERS = {f.__name__: f for f in (rotations.plain, rotations.paired, rotations.hamming_weight)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("task", help="a task id, or the task id of one family member")
    ap.add_argument("--formula", choices=formulas.FORMULAS, default="S4")
    ap.add_argument("--steps", type=int, default=1)
    ap.add_argument("--precision", type=float, nargs="+", default=[3e-5, 2e-5, 1e-5])
    ap.add_argument("--layer", choices=LAYERS, default="plain")
    ap.add_argument("--ancillas", type=int, default=0)
    ap.add_argument("--out", help="write the gate list as JSON, for `synth.py new --gates`")
    args = ap.parse_args(argv)

    task, _ = verify.load_task(args.task)
    formula = {"formula": args.formula, "steps": args.steps, "layer": LAYERS[args.layer], "ancillas": args.ancillas}
    e = errors.formula_error(task, **formula)
    print(f"formula error {e:.3e} of epsilon {task['epsilon']:.0e}", flush=True)
    if e >= task["epsilon"]:
        print("no precision can pass: take more steps or another formula")
        return 1
    synth, best = rotations.GridSynth(), None
    for precision in args.precision:
        circuit = formulas.circuit(task, synth, precision=precision, **formula)
        c = errors.check(task, circuit)
        print(f"precision {precision:.2e}: error {c['error']:.3e} {'ok  ' if c['ok'] else 'OVER'} "
              f"T-count {c['t_count']} T-depth {c['t_depth']} ancillas {c['ancillas']}", flush=True)
        if c["ok"] and (best is None or (c["t_count"], c["t_depth"]) < best[0]):
            best = (c["t_count"], c["t_depth"]), circuit
    if best is None:
        print("nothing passed: try a smaller precision")
        return 1
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps(best[1]["gates"]) + "\n")
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
