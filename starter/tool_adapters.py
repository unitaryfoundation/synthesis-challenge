"""Zero-dependency tool adapters converting RZ/H/CX gate lists (and optional Qiskit/pytket circuits)
to Clifford+T gate lists ready for `cli/synth.py new --gates`.

Optional external libraries are imported lazily so this repository's pyproject.toml and uv.lock
never need Qiskit or pytket installed. Run with:

    uv run --with qiskit --with pygridsynth python starter/tool_adapters.py --help
    uv run --with pytket --with pygridsynth python starter/tool_adapters.py --help
"""

import argparse
import importlib
import json
import math
import pathlib

CLIFFORD_T_GATES = frozenset({"H", "S", "Sdg", "X", "Y", "Z", "T", "Tdg", "CNOT", "CZ"})
NAME_MAP = {
    "h": "H", "s": "S", "sdg": "Sdg", "x": "X", "y": "Y", "z": "Z",
    "t": "T", "tdg": "Tdg", "cx": "CNOT", "cnot": "CNOT", "cz": "CZ",
}


def synthesize_rz(angle, precision=1e-7, target_qubit=0):
    """Synthesize RZ(angle) on `target_qubit` into Clifford+T gates via pygridsynth."""
    import mpmath
    from pygridsynth.gridsynth import gridsynth_gates

    with mpmath.workdps(max(50, int(-math.log10(precision)) * 4 + 20)):
        seq = gridsynth_gates(mpmath.mpf(str(angle)), mpmath.mpf(str(precision)))
    out = []
    for g in seq:
        name = NAME_MAP.get(g.lower(), g)
        if name in CLIFFORD_T_GATES:
            out.append([name, target_qubit])
    return out


def convert_gate_list(ops, *, rz_precision=1e-7):
    """Convert a list of [gate, *qubits, (optional angle for RZ)] into Clifford+T gates.

    Supports all Clifford+T gates (case-insensitive, cx -> CNOT) plus RZ(angle) synthesized
    with pygridsynth at `rz_precision`.
    """
    out = []
    for op in ops:
        if not op:
            continue
        raw_name = str(op[0]).lower()
        if raw_name == "rz":
            if len(op) != 3:
                raise ValueError(f"RZ expects [\"RZ\", qubit, angle], got {op!r}")
            qubit, angle = int(op[1]), float(op[2])
            out.extend(synthesize_rz(angle, precision=rz_precision, target_qubit=qubit))
            continue
        name = NAME_MAP.get(raw_name, str(op[0]))
        if name not in CLIFFORD_T_GATES:
            raise ValueError(f"unsupported gate {op[0]!r}; decompose to Clifford+T or RZ before importing")
        qubits = [int(q) for q in op[1:]]
        out.append([name, *qubits])
    return out


def from_qiskit(qc, *, rz_precision=1e-7):
    """Convert a Qiskit QuantumCircuit (over Clifford+T + RZ) to a Clifford+T gate list.

    Note: Qiskit uses little-endian Pauli ordering; Synthesis Challenge uses big-endian
    (character k of a Pauli string acts on qubit k). Reverse qubit indices if needed.
    """
    importlib.import_module("qiskit")
    ops = []
    for instr in qc.data:
        name = instr.operation.name.lower()
        qubits = [qc.find_bit(q).index for q in instr.qubits]
        if name == "rz":
            ops.append(["RZ", qubits[0], float(instr.operation.params[0])])
        else:
            ops.append([name, *qubits])
    return convert_gate_list(ops, rz_precision=rz_precision)


def from_pytket(circ, *, rz_precision=1e-7):
    """Convert a pytket Circuit (over Clifford+T + Rz) to a Clifford+T gate list."""
    importlib.import_module("pytket")
    ops = []
    for cmd in circ.get_commands():
        name = cmd.op.type.name.lower()
        qubits = [q.index[0] for q in cmd.qubits]
        if name == "rz":
            # pytket Rz angle is in half-turns (pi radians).
            ops.append(["RZ", qubits[0], float(cmd.op.params[0]) * math.pi])
        else:
            ops.append([name, *qubits])
    return convert_gate_list(ops, rz_precision=rz_precision)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input", help="JSON file containing a list of [gate, *qubits, (angle)] ops")
    ap.add_argument("--out", required=True, help="output Clifford+T gates.json path")
    ap.add_argument("--rz-precision", type=float, default=1e-7)
    args = ap.parse_args(argv)
    ops = json.loads(pathlib.Path(args.input).read_text(encoding="utf-8"))
    gates = convert_gate_list(ops, rz_precision=args.rz_precision)
    pathlib.Path(args.out).write_text(json.dumps(gates) + "\n", encoding="utf-8")
    print(f"wrote {len(gates)} Clifford+T gates to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
