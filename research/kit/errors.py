"""The verifier's error without its receipt, for use in a loop. Only a receipt counts as a result."""

import baselines as b
import verify

from . import formulas, rotations


def _tuples(gates):
    return [(verify.Rz(g[2]), (g[1],)) if g[0] == "RZ" else (g[0], tuple(g[1:])) for g in gates]


def error(task, circuit):
    """The phase-invariant clean-ancilla spectral-norm error verify/verify.py reports, RZ gates allowed.

    Without ancillas it comes from the eigenphases, which is faster. With ancillas it is the verifier's own routine.
    """
    n, gates, U = task["target_qubits"], _tuples(circuit["gates"]), verify.target_unitary(task)
    if circuit["n_qubits"] == n:
        return b._unitary_error(n, gates, U)
    V, idx, _ = verify.simulate_isometry(circuit["n_qubits"], n, gates)
    eps = task["epsilon"]
    return verify.phase_invariant_isometry_error(V, idx, U, accept_below=0.999 * eps,
                                                 reject_above=eps)["achieved_error"]


def formula_error(task, **formula):
    """The error of a formula with exact rotations, from the arguments of formulas.circuit: what synthesis cannot fix."""
    return error(task, formulas.circuit(task, rotations.ExactRz(), **formula))


def check(task, circuit):
    """{"error", "t_count", "t_depth", "ancillas", "ok"} of a Clifford+T circuit; ok leaves 2% of epsilon, as the baselines do."""
    ancillas = circuit["n_qubits"] - task["target_qubits"]
    r = verify.count_resources(circuit["n_qubits"], ancillas, _tuples(circuit["gates"]))
    e = error(task, circuit)
    return {"error": e, "t_count": r["t_count"], "t_depth": r["t_depth"], "ancillas": ancillas,
            "ok": e <= b.MAX_ERROR_OVER_EPSILON * task["epsilon"]}
