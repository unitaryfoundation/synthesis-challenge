"""Starter script: build and verify an arithmetic circuit (default: arithmetic.mod-mul-12b).

Wraps the exact reversible shift-and-add modular multiplier builder, writes the
verified circuit text to a caller-chosen path (outside git by default), and prints
AND-count, AND-depth, and ancillas compared against the local frontier.

Usage:
    uv run --frozen python starter/arithmetic_kernel.py [--task arithmetic.mod-mul-12b] [--out arith_circuit.txt]
"""

import argparse
import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "baselines"))
sys.path.insert(0, str(ROOT / "verify"))

import arith_baselines  # noqa: E402
import verify  # noqa: E402


def build_arithmetic_starter(task_id="arithmetic.mod-mul-12b", out_path=None):
    """Build and verify a starter arithmetic circuit; returns (receipt, out_path)."""
    task_file = ROOT / "suite" / "tasks" / f"{task_id}.json"
    if not task_file.is_file():
        raise FileNotFoundError(f"task not found: {task_file}")
    task = json.loads(task_file.read_text(encoding="utf-8"))
    if task.get("track") != "arithmetic":
        raise ValueError(f"{task_id} is not an arithmetic task")
    if task_id != "arithmetic.mod-mul-12b":
        raise ValueError(f"starter supports arithmetic.mod-mul-12b (got {task_id!r})")
    rec = {"builder": "mod_mul_shift_add", "kwargs": {}}
    text = arith_baselines.circuit_text(task, rec)
    if out_path is not None:
        dest = pathlib.Path(out_path)
        dest.write_text(text, encoding="utf-8")
    else:
        dest = None
    receipt = verify.arithmetic.check_entry(text, task)
    return receipt, dest, rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", default="arithmetic.mod-mul-12b")
    ap.add_argument("--out", default=None, help="optional path to write canonical circuit text")
    args = ap.parse_args(argv)
    receipt, dest, _ = build_arithmetic_starter(args.task, out_path=args.out)
    res = receipt.get("resources") or {}
    status = "PASS" if receipt.get("passed") else f"FAIL ({receipt.get('reason')})"
    print(f"{args.task}: {status}")
    print(f"  AND-count: {res.get('and_count')}  AND-depth: {res.get('and_depth')}  ancillas: {res.get('ancillas')}")
    if dest is not None:
        print(f"  wrote {dest}")
    return 0 if receipt.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
