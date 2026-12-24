"""The circuit of hubbard-1x4-8q-dst-splitting-mitm, with three of every four on-site rotations phased together.

The sine transform, the splitting, its weights and the kinetic words are @FarLab's. This entry replaces rotations by x on
qubits a, b and c by one by x on the sum bit of a full adder and one by 2 x on its carry, which sits in a clean ancilla
(spikes/hamming_weight.py). The adder needs no control. The words were read back from the circuit.
"""

import math

TASK = "lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3"

ON_SITE = [0.1769787, -0.3153185, 0.9626182, 0.1757216]  # shares of the time, applied in turn with the kinetic ones
HOPPING = [0.6180340, -0.0797359, 0.4617019]
NUMBER = [0.3819660, -0.1290154, 0.7470494]  # shares of the conserved Z terms, which zero one mode in each kinetic layer
PHI = (1 + math.sqrt(5)) / 2
MODES = {1: 0.5 / PHI, 2: 0.5 / PHI, 3: -PHI / 2, 4: -PHI / 2, 5: PHI / 2, 6: PHI / 2, 7: -0.5 / PHI, 8: -0.5 / PHI}

# A controlled e^{-i a Z} is C, V, CZ, V^dag, CNOT, C^dag with X V^dag Z V close to +-e^{-i a Z}: only the axis of
# V^dag Z V matters, so V is short. The search's result is one (C, V) per rotation, in the letters of circuit.txt:
# H S T X Z, and s and t for the inverses of S and T.
# On-site words for each layer: x on the sum bit, 2 x on the carry, x on the fourth site.
ON_SITE_WORDS = [
    [("Z", "HTHsHTHSTHTHsHTHSHTHTHTHsHTHsHTHSHTHTsHTHSTHTHTHTHTsHTHS"),
     ("S", "THTHTHTHTsHTHSTsHTHSHTHsHTHSHTHsTsHTHSHTHTHTHsHTHSHTHTHTHTsHTHS"),
     ("", "HTHTHTHsHTHSHTHsHTHSHTHTsHTHSTHTHTHTHsHTHSHTSHSHTHSHTHsHTHSHTHsHTHSTsHTHSTsHTHSTHTH")],
    [("", "sHTHSHTHTsHTHSTHSTsHTHSTHTHTHTHsHTHSHTHTsHTHS"),
     ("S", "TsHTHSTHSTsHTHSHTHTsHTHSTHTHsHTHSTsHTHS"),
     ("s", "sHTHSHTHTsHTHSTHSTsHTHSTHTHTHTHsHTHSHTHTsHTHS")],
    [("Z", "sHTHSTsHTHSHTHTsHTHSHTHTsHTHSTsHTHSTsHTHSHTHsHTHSTHTHTHTHTsHTHS"),
     ("s", "TsHTHSHTHTsHTHSHTHsHTHZTHTHTHTsHTHSHTHsHTHSTsHTHSTHTH"),
     ("S", "sHTHSTsHTHSHTHTsHTHSHTHTsHTHSTsHTHSTsHTHSHTHsHTHSTHTHTHTHTsHTHS")],
    [("Z", "HTHsHTHSHTHsHTHSHTHTHTHTsHTHZTsHTHSTsHTHSTHTHTsHTHSTsHTHSHTH"),
     ("S", "HTHsHTHSHTHTHTHsHTHSHTHsHTHSHTHTsHTHsHTHSTHTHTsHTHSHTHTHTHTsHTHS"),
     ("s", "HTHsHTHSHTHsHTHSHTHTHTHTsHTHZTsHTHSTsHTHSTHTHTsHTHSTsHTHSHTH")],
]
KINETIC_WORDS = [  # by qubit; the modes left out have angle zero
    {3: ("", "SHZHTHSTHSTHSTHTHTHTHTHSTHSTHSTHSTHSTHSTHTHTHSTHTHTHTHTHTHSTHSTH"),
     4: ("", "SHZHTHSTHSTHSTHTHTHTHTHSTHSTHSTHSTHSTHSTHTHTHSTHTHTHTHTHTHSTHSTH"),
     5: ("", "SHSHSTHSTHSTHSTHTHTHSTHTHSTHTHSTHSTHSTHSTHSTHSTHSTHTHSTHSTHTHTHTHSTHTHTHSTHSTH"),
     6: ("s", "HSTHTHTHTHSTHSTHTHSTHSTHTHTHSTHTHSTHTHTHSTHSTHSTHTHSTHSTHTHSTHTHTHTH"),
     7: ("", "HZHSTHTHTHTHTHTHSTHSTHTHSTHSTHSTHTHTHTHSTHTHTHSTHSTHTHTHTHTH"),
     8: ("", "HZHSTHTHTHTHTHTHSTHSTHTHSTHSTHSTHTHTHTHSTHTHTHSTHSTHTHTHTHTH")},
    {1: ("", "sHTHSTHTHTHTHTHTHSTHSTHTHTHTHSTHTHSTHSTHTHTHTHSTHTHSTHTHSTH"),
     2: ("", "SHTHSTHTHTHTHTHTHSTHSTHTHTHTHSTHTHSTHSTHTHTHTHSTHTHSTHTHSTH"),
     3: ("Z", "ZHSHSTHTHSTHTHTHSTHTHTHSTHSTHTHSTHTHSTHTHSTHSTHSTHTHSTHSTHSTHTHTHSTH"),
     4: ("Z", "ZHSHSTHTHSTHTHTHSTHTHTHSTHSTHTHSTHTHSTHTHSTHSTHSTHTHSTHSTHSTHTHTHSTH"),
     7: ("Z", "HSHsHTHTHSTHSTHTHTHSTHSTHTHTHTHTHSTHTHSTHTHTHSTHSTHSTHSTHSTHTHTHSTH"),
     8: ("", "HSHSHSTHTHTHTHTHSTHTHSTHSTHSTHTHSTHTHTHTHSTHTHTHTHSTHTHTHTHSTHTH")},
    {1: ("", "sHSTHSTHTHSTHSTHTHTHSTHSTHTHTHTHSTHSTHSTHTHSTHSTHTHTHTHSTHTHSTH"),
     2: ("", "ZHSHTHTHSTHSTHTHSTHTHTHTHTHSTHSTHSTHTHTHTHTHTHTHSTHSTHSTHSTHTH"),
     3: ("Z", "HSHsHSTHSTHSTHSTHSTHTHTHTHTHSTHTHSTHTHSTHTHTHTHTHTHTHSTHSTHSTH"),
     4: ("Z", "HSHsHSTHSTHSTHSTHSTHTHTHTHTHSTHTHSTHTHSTHTHTHTHTHTHTHSTHSTHSTH"),
     7: ("", "HZTHSTHTHTHSTHTHTHTHTHTHTHSTHTHSTHTHSTHTHTHTHTHTHTHSTHTH"),
     8: ("Z", "HZHZHTHSTHTHTHSTHTHTHTHTHTHTHSTHTHSTHTHSTHTHTHTHTHTHTHSTHTH")},
]
GIVENS_WORDS = [
    "SHsTHSTHSTHSTHSTHSTHSTHTHTHSTHTHTHTHTHTHTHSTHSTHTHTHTH",
    "HZHSHTHTHTHTHSTHSTHTHTHSTHTHTHTHSTH",
    "HZHSTHSTHTHSTHTHSTHTHTHTHTHSTHSTHTHSTHTHTHSTHSTHTHSTH",
]


def controlled(b, c, q, angle, word):
    """e^{-i angle Z} on q if c is 1 and exactly nothing if it is 0, up to a sign: (gates to the CZ, the rest, sign).

    Raises if the word does not realise the angle.
    """
    turn, v = ([b.verify.LETTER_GATE[g] for g in part] for part in word)
    u, w = b.np.eye(2), b.np.eye(2)
    for g in v:
        u = b.verify.G1Q[g] @ u
    for g in turn:
        w = b.verify.G1Q[g] @ w
    done = w.conj().T @ b.verify.G1Q["X"] @ u.conj().T @ b.verify.G1Q["Z"] @ u @ w
    overlap = b.np.trace(done @ b.np.diag(b.np.exp([1j * angle, -1j * angle]))).real / 2
    if abs(overlap) < 1 - 1e-5:
        raise ValueError(f"the word for qubit {q} does not turn by {angle}")
    return ([[g, q] for g in (*turn, *v)] + [["CZ", c, q]],
            [[g, q] for g in b._inverse_word(v)] + [["CNOT", c, q]] + [[g, q] for g in b._inverse_word(turn)],
            bool(overlap < 0))


def side_by_side(rotations):
    """Rotations that share only their control: all first halves, then all second ones."""
    return [g for first, _, _ in rotations for g in first] + [g for _, second, _ in rotations for g in second]


def sine_transform(b, word):
    """The hopping modes of both spins on the open 4-site chain. Not controlled: it cancels if the control is 0."""
    pairs = [(1, 7), (3, 5), (2, 8), (4, 6)]  # sites 0 and 3, then 1 and 2, for each spin
    gates = [g for x, y in pairs for g in (["CNOT", x, y], ["Sdg", x], ["H", x], ["CNOT", x, y])]
    for x, y in pairs:  # the other half of four exact 50/50 beam splitters
        gates += [["Tdg", x], ["T", y], ["CNOT", x, y], ["H", x], ["S", x], ["CNOT", x, y]]
    gates += [["CZ", 3, 7], ["CZ", 4, 8]]
    for x, y, turn in ((1, 3, ""), (2, 4, ""), (7, 5, "XZ"), (8, 6, "XZ")):  # Givens rotations by +-atan(2) / 2
        first, second, minus = controlled(b, y, x, (-1 if turn else 1) * math.atan(2) / 2, (turn, word))
        gates += [["CNOT", x, y], ["Sdg", x], ["H", x], *first, *second, ["H", x], ["S", x]]
        gates += [["Z", y]] * minus + [["CNOT", x, y]]
    return gates


def build(task, b, synth):
    t = task["t"]
    # Qubits 2 i + 1 and 2 i + 2 are site i with spin up and down. CZs reorder them to sites 0, 3, 1, 2 of each spin.
    # They commute with every on-site term, so they are needed only at the two ends.
    reorder = [["CZ", x, y] for x, y in ((6, 7), (5, 7), (4, 7), (3, 7), (2, 7), (2, 3), (4, 5), (2, 5), (6, 8), (4, 8))]
    pairs = [["CNOT", q - 1, q] for q in (2, 4, 6, 8)]
    gates, idle, minus = list(reorder), None, 0
    for k, share in enumerate(ON_SITE):
        x = abs(share) * t / 2
        add = [["X", q] for q in (2, 4, 6, 8) if share < 0] + b._full_adder(2, 4, 6, 9)
        on_sum, on_carry, on_fourth = ON_SITE_WORDS[k]
        rotations = [controlled(b, 0, 8, x, on_fourth), controlled(b, 0, 6, x, on_sum), controlled(b, 0, 9, 2 * x, on_carry)]
        gates += pairs + add + side_by_side(rotations) + b._inverse(add) + pairs
        minus += sum(r[2] for r in rotations)
        idle = idle or len(gates)
        if k < 3:
            modes = sine_transform(b, GIVENS_WORDS[k])
            rotations = [controlled(b, 0, q, (HOPPING[k] * MODES[q] - NUMBER[k] / 2) * t, word)
                         for q, word in KINETIC_WORDS[k].items()]
            gates += modes + side_by_side(rotations) + b._inverse(modes)
            minus += sum(r[2] for r in rotations)
    # After the first layer the control is idle. It takes the phase of the constant term 2 and the words' signs.
    phase = ("Z",) * (minus % 2) + synth.synthesize_rz(-2.0 * t, 6.3e-5)
    gates[idle:idle] = [[g, 0] for g in phase]
    return 10, b.peephole_circuit(10, gates + reorder[::-1])
