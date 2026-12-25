"""Phase folding: merge the phases of a circuit that act on the same parity, then synthesize what is left.

Between Hadamards a circuit of CNOT, X and diagonal gates is a phase polynomial: every wire holds a parity of
the inputs, plus a constant, and every diagonal gate adds a phase that depends on that parity. Phases on one parity
add up wherever they sit, so all of them can be applied once, where the parity first appears. An H puts a new variable
on its wire, which keeps the rule sound across Hadamards (a sum over paths). This is the merging step of the T-par
compiler of Amy, Maslov and Mosca, "Polynomial-time T-depth optimization of Clifford+T circuits via matroid
partitioning", arXiv:1303.2042, and of the rotation merging of Nam, Ross, Su, Childs and Maslov, "Automated
optimization of large quantum circuits with continuous parameters", arXiv:1710.07345. It does not do their
re-synthesis of the CNOTs, nor T-count optimisation of the phase polynomial itself, such as TODD (Heyfron and Campbell,
"An efficient quantum compiler that reduces T count", arXiv:1712.01557).

Run it before synthesis, on a circuit of exact rotations (formulas.circuit with rotations.ExactRz()): rotations that
merge, cancel, or add up to a multiple of pi/4 then cost one word, none, or an exact Clifford+T gate. On a circuit
already made of Clifford+T words it folds the T gates instead.
"""

import math

import baselines as b

EXACT = {0: (), 1: ("T",), 2: ("S",), 3: ("S", "T"), 4: ("Z",), 5: ("Z", "T"), 6: ("Sdg",), 7: ("Tdg",)}
PHASE = {"Z": math.pi, "S": math.pi / 2, "Sdg": -math.pi / 2, "T": math.pi / 4, "Tdg": -math.pi / 4}
EXACT_TOL = 1e-12


def phase_gates(angle, q):
    """diag(1, e^{i angle}) on qubit q, up to a global phase: exact Clifford+T gates if it can, else one RZ."""
    angle = math.remainder(angle, 2 * math.pi)
    k = round(angle / (math.pi / 4))
    if abs(angle - k * math.pi / 4) < EXACT_TOL:
        return [[g, q] for g in EXACT[k % 8]]
    return [["RZ", q, angle]]


def fold(circuit):
    """The same circuit, up to a global phase, with the phases of each parity merged into one.

    Takes and returns the verifier's {"task_id", "n_qubits", "gates"}, with RZ gates allowed. CNOT and X move parities,
    H starts a new one, CZ is kept where it is, and Y is a Z followed by an X. Everything else is refused.
    """
    n, out = circuit["n_qubits"], []  # out: one list of gates per input gate, or None where a merged phase goes
    wires = [(1 << q, 0) for q in range(n)]  # (parity of the variables as a bit mask, constant bit)
    fresh = n
    total, first = {}, {}  # parity: summed phase seen with constant 0, and (place in out, wire, constant) where it first shows

    def phase(q, angle):
        mask, const = wires[q]
        total[mask] = total.get(mask, 0.0) + (-angle if const else angle)  # e^{ia(1+L)} = e^{ia} e^{-iaL} mod 2
        if mask not in first:
            first[mask] = (len(out), q, const)
            out.append(None)

    for g in circuit["gates"]:
        name = g[0]
        if name == "RZ":  # diag(e^{-ia/2}, e^{ia/2}) is diag(1, e^{ia}) up to a global phase
            phase(g[1], g[2])
        elif name in PHASE:
            phase(g[1], PHASE[name])
        elif name in ("X", "Y"):
            if name == "Y":  # Y = i X Z
                phase(g[1], math.pi)
            mask, const = wires[g[1]]
            wires[g[1]] = (mask, const ^ 1)
            out.append([["X", g[1]]])
        elif name == "CNOT":
            (cm, cc), (tm, tc) = wires[g[1]], wires[g[2]]
            wires[g[2]] = (tm ^ cm, tc ^ cc)
            out.append([list(g)])
        elif name == "H":
            wires[g[1]] = (1 << fresh, 0)
            fresh += 1
            out.append([list(g)])
        elif name == "CZ":
            out.append([list(g)])
        else:
            raise ValueError(f"phase folding does not know the gate {name}")
    for mask, (k, q, const) in first.items():
        out[k] = phase_gates(-total[mask] if const else total[mask], q)
    return {**circuit, "gates": [g for gates in out for g in gates]}


def synthesize(circuit, synth, precision):
    """Each RZ of a circuit replaced by the synthesizer's word, then the kit's peephole pass."""
    gates = []
    for g in circuit["gates"]:
        gates += [[w, g[1]] for w in synth.synthesize_rz(g[2], precision)] if g[0] == "RZ" else [g]
    gates = b.peephole_circuit(circuit["n_qubits"], gates)
    return {**circuit, "gates": [["RZ", g[1], g[0][1]] if isinstance(g[0], tuple) else g for g in gates]}


def rotation_count(circuit):
    """The RZ gates of a circuit, and its T gates: what folding is meant to lower."""
    return sum(g[0] == "RZ" for g in circuit["gates"]), sum(g[0] in ("T", "Tdg") for g in circuit["gates"])
