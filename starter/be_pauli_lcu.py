"""Starter script: build and verify a Pauli-LCU block-encoding circuit (default: H4 8q).

Wraps the Pauli-string LCU baseline builder, writes the circuit to a caller-chosen
path (outside git by default), verifies it with verify/block_encoding.py, and prints
alpha x T per use, T-depth, and logical qubits.

Usage:
    uv run --frozen python starter/be_pauli_lcu.py \
        [--task block-encoding.h4-chain-sto3g-8q-delta1e-2] [--out be_circuit.txt]
"""

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "baselines"))
sys.path.insert(0, str(ROOT / "verify"))

import be_baselines  # noqa: E402
import block_encoding  # noqa: E402
import verify  # noqa: E402


def build_be_starter(task_id="block-encoding.h4-chain-sto3g-8q-delta1e-2", out_path=None):
    """Build and verify a Pauli-LCU block-encoding starter circuit."""
    task_file = ROOT / "suite" / "tasks" / f"{task_id}.json"
    if not task_file.is_file():
        raise FileNotFoundError(f"task not found: {task_file}")
    task = json.loads(task_file.read_text(encoding="utf-8"))
    if task.get("track") != "block-encoding":
        raise ValueError(f"{task_id} is not a block-encoding task")
    target = verify.block_encoding_target(task)
    text, dec = be_baselines.build(task, "pauli-lcu", 10, None)
    if out_path is not None:
        dest = pathlib.Path(out_path)
        dest.write_text(text, encoding="utf-8")
    else:
        dest = None
    receipt = block_encoding.check_entry(text, task, target)
    return receipt, dest, dec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", default="block-encoding.h4-chain-sto3g-8q-delta1e-2")
    ap.add_argument("--out", default=None, help="optional path to write canonical circuit text")
    args = ap.parse_args(argv)
    receipt, dest, _ = build_be_starter(args.task, out_path=args.out)
    res = receipt.get("resources") or {}
    status = "PASS" if receipt.get("passed") else f"FAIL ({receipt.get('reason')})"
    print(f"{args.task}: {status}")
    print(f"  alpha x T: {res.get('alpha_x_t')}  T-depth: {res.get('t_depth')}  logical qubits: {res.get('logical_qubits')}")
    if dest is not None:
        print(f"  wrote {dest}")
    return 0 if receipt.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
