"""The exact error of a circuit whose rotations are not synthesized yet, for `cli/synth.py check-rz`.

A Clifford+T circuit usually starts as a product formula over Clifford gates and
RZ rotations, and its error has two parts: the formula's, and the synthesis of
each rotation. This measures the first part alone. It hands a copy of the task
that differs only in its gate set to the trusted verifier, so the target, the
caps and the norm are the ones a submission meets. The result is never a verdict
on a submission: a Clifford+T task still refuses RZ.
"""

import math

import verify

T_ANGLE = {"T": math.pi / 4, "Tdg": -math.pi / 4}
CLIFFORD = {0: [], 1: ["S"], 2: ["Z"], 3: ["Sdg"]}  # RZ(k pi/2), up to a global phase
# A larger error than this many epsilon looks like a wrong circuit rather than a coarse formula.
SUSPICIOUS = 10


def _rz(theta, q):
    """RZ(theta) on q in the form the verifier accepts, up to a global phase.

    An angle within 1e-12 of a multiple of pi/2 becomes that Clifford, which
    moves the circuit by at most 5e-13.
    """
    theta = math.remainder(theta, 2 * math.pi)
    if abs(math.remainder(theta, math.pi / 2)) <= verify.CLIFFORD_ANGLE_TOL:
        return [[name, q] for name in CLIFFORD[round(theta / (math.pi / 2)) % 4]]
    return [["RZ", q, theta]]


def normalise(gates):
    """The gate list with any angle brought into the verifier's range, and T written as RZ(pi/4).

    Each replacement changes the state by a global phase of the whole circuit,
    also in a controlled task, where the rotations are ordinary gates of the
    circuit and are not themselves controlled. Raises ValueError naming the
    first gate it cannot read.
    """
    if not isinstance(gates, list):
        raise ValueError("the circuit must be a list of gates")
    out = []
    for i, g in enumerate(gates):
        name = g[0] if isinstance(g, list) and g and isinstance(g[0], str) else None
        qubits = g[1:2] if name == "RZ" else g[1:] if name else []
        if not (qubits and all(map(verify._is_index, qubits)) and len(set(qubits)) == len(qubits)
                and (name == "RZ" and len(g) == 3 or name in verify.ALLOWED_1Q and len(g) == 2
                     or name in verify.ALLOWED_2Q and len(g) == 3)):
            raise ValueError(f"gate[{i}]: {str(g)[:60]} is not [\"RZ\", qubit, angle] or a Clifford+T gate on distinct "
                             "qubits; write any other gate in terms of these")
        if name == "RZ":
            theta = g[2]
            if isinstance(theta, bool) or not isinstance(theta, (int, float)) or not abs(theta) < 1e9:
                raise ValueError(f"gate[{i}]: {str(theta)[:40]} is not an angle in radians")
            out += _rz(theta, qubits[0])
        elif name in T_ANGLE:
            out.append(["RZ", qubits[0], T_ANGLE[name]])
        else:
            out.append(g)
    return out


def _is_t(theta):
    """Whether RZ(theta) is exact with one T gate, so that nothing is left to synthesize."""
    return abs(math.remainder(theta, math.pi / 4)) <= verify.CLIFFORD_ANGLE_TOL


def _verify(task, n_qubits, gates):
    return verify.verify_circuit({"task_id": task["id"], "n_qubits": n_qubits, "gates": gates},
                                 task={**task, "gate_set": verify.CLIFFORD_RZ})


def _hint(task, n_qubits, gates, error):
    """The usual mistake that explains a large error, if undoing it removes most of the error."""
    n = task["target_qubits"]

    def relabel(new):
        return [[g[0], new(g[1]), g[2]] if g[0] == "RZ" else [g[0], *map(new, g[1:])] for g in gates]

    tries = [("the target qubits are in reverse order: qubit 0 is the most significant bit, and character k of a "
              "Pauli string acts on qubit k", relabel(lambda q: n - 1 - q if q < n else q))]
    if task["controlled"]:
        tries.append(("the system qubits are in reverse order: qubit 0 is the control, and character k of a Pauli "
                      "string acts on qubit k + 1", relabel(lambda q: n - q if 0 < q < n else q)))
        identity = sum(c for p, c in task["terms"] if set(p) == {"I"})
        if identity:
            theta = -identity * task["t"]
            tries.append(("the Hamiltonian's identity term is missing: in a controlled task it is a relative phase, "
                          f"RZ({theta!r}) on qubit 0", gates + _rz(theta, 0)))
    for text, changed in tries:
        r = _verify(task, n_qubits, changed)
        if "error" in r and r["error"]["achieved_error"] < error / 10:
            return f"{text}. With that changed, the error is {r['error']['achieved_error']:.3e}"
    return None


def check(task, gates, declared_qubits=0):
    """What the formula leaves of epsilon, as a dictionary. Raises ValueError if the circuit cannot be checked.

    `declared_qubits` is the size of the circuit's registers, if it declares any.
    """
    gates = normalise(gates)
    used = [q for g in gates for q in (g[1:2] if g[0] == "RZ" else g[1:])]
    n_qubits = max(task["target_qubits"], declared_qubits, 1 + max(used, default=0))
    r = _verify(task, n_qubits, gates)
    if "error" not in r:  # refused before the simulation, by a cap for example
        raise ValueError(r["reason"])
    e = r["error"]
    epsilon, error = e["epsilon_target"], e["achieved_error"]
    left = max(0.0, epsilon - e["numerical_upper_bound"])
    rotations = [g for g in gates if g[0] == "RZ"]
    to_synthesize = sum(not _is_t(g[2]) for g in rotations)
    # A synthesized rotation is a run of gates with an H in it, which the simulation cannot carry as a phase.
    after = [("H" if g[0] == "RZ" and not _is_t(g[2]) else g[0], g[1:2] if g[0] == "RZ" else g[1:]) for g in gates]
    return {
        "check": "pre-synthesis",
        "task_id": task["id"],
        "within_epsilon": r["passed"],
        "epsilon": epsilon,
        "error": error,
        "left_for_synthesis": left,
        "rotations_to_synthesize": to_synthesize,
        "left_per_rotation": left / to_synthesize if left and to_synthesize else None,
        "t_gates": len(rotations) - to_synthesize,
        "ancillas": r["resources"]["ancillas"],
        "ancilla_leakage": e["ancilla_leakage"],
        "dense_ops_after_synthesis": verify.count_dense_ops(n_qubits, after),
        "max_dense_ops": verify.dense_op_cap(task, r["resources"]["ancillas"]),
        "hint": _hint(task, n_qubits, gates, error) if error > SUSPICIOUS * epsilon else None,
    }


def describe(c):
    """The result of `check` as text."""
    lines = [f"Pre-synthesis check on {c['task_id']}",
             f"  formula error  {c['error']:.3e}, {'within' if c['within_epsilon'] else 'OVER'} "
             f"epsilon {c['epsilon']:.0e}"]
    if c["within_epsilon"]:
        share = (f", or {c['left_per_rotation']:.1e} for each of {c['rotations_to_synthesize']:,} rotations if their "
                 "errors all add up" if c["left_per_rotation"] else "")
        lines.append(f"  left           {c['left_for_synthesis']:.3e} for synthesis{share}")
    if c["ancillas"]:
        lines.append(f"  ancillas       {c['ancillas']}, leakage {c['ancilla_leakage']:.1e}")
    over = c["dense_ops_after_synthesis"] > c["max_dense_ops"]
    lines.append(f"  dense ops      about {c['dense_ops_after_synthesis']:,} after synthesis, "
                 f"{'OVER' if over else 'within'} the cap of {c['max_dense_ops']:,}")
    if c["hint"]:
        lines.append(f"  likely cause   {c['hint']}")
    lines.append("This is not a submission check: synthesize the rotations to Clifford+T, then run `synth.py new`.")
    return "\n".join(lines)
