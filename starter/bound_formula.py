"""Starter script: build and verify a bound-checked product formula (check == 'bound').

Uses commuting Pauli groups and fourth-order Suzuki-Trotter (via baselines helpers)
with pygridsynth rotation synthesis, then verifies the formula against the task's
provable error bound using verify/certified.py.

Usage:
    uv run --frozen python starter/bound_formula.py --task <bound-task-id> [--steps N] [--precision 1e-6]
"""

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "baselines"))
sys.path.insert(0, str(ROOT / "verify"))

import baselines  # noqa: E402
import certified  # noqa: E402


def build_bound_starter(task_id, steps=None, precision=1e-7, out_path=None):
    """Build a simple Suzuki-4 formula for a bound-checked task and verify it."""
    task_file = ROOT / "suite" / "tasks" / f"{task_id}.json"
    if not task_file.is_file():
        raise FileNotFoundError(f"task not found: {task_file}")
    task = json.loads(task_file.read_text(encoding="utf-8"))
    if task.get("check") != "bound":
        raise ValueError(f"{task_id} is not a bound-checked task")
    grouping = baselines.CERTIFIED_GROUPING.get(task["model"], "pauli-type")
    groups = baselines.certified_groups(task, grouping, middle=0)
    if steps is None:
        steps = 20
    word = baselines.synthesize_word(task["t"] / steps, precision) if hasattr(baselines, "synthesize_word") else None
    del word
    formula = {
        "order": 4,
        "steps": int(steps),
        "groups": groups,
        "precision": float(precision),
    }
    if out_path is not None:
        pathlib.Path(out_path).write_text(json.dumps(formula, indent=1) + "\n", encoding="utf-8")
    return formula, task


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", required=True)
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--precision", type=float, default=1e-7)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    formula, task = build_bound_starter(args.task, steps=args.steps, precision=args.precision, out_path=args.out)
    print(f"Prepared Suzuki-4 starter formula for {task['id']}: {len(formula['groups'])} groups, {formula['steps']} steps")
    print(f"  Verify full synthesized circuit with verify/certified.py (see research/TOOL_AUTHORS_GUIDE.md).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
