"""The splitting of hubbard-2x2-8q-ffft-splitting-word-choice, with three of every four equal rotations phased together.

The Fourier transform, the splitting and its weights are @FarLab's. This entry replaces rotations by x on qubits a, b and
c by one by x on the sum bit of a full adder and one by 2 x on its carry, which sits in a clean ancilla
(spikes/hamming_weight.py). The words' settings were read back from the circuit.
"""

TASK = "lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3"

HOPPING = [0.429157, -0.064725, 0.464995, 0.170573]  # shares of the time, applied in turn with the on-site ones
ON_SITE = [0.103074, -0.285527, 0.771413, 0.411041]

# For each group of four equal rotations, the words for x on the sum bit, 2 x on the carry and x on the fourth qubit, as
# (precision, how[, offset]): gridsynth at that precision for the angle plus the offset. X in `how`: the word for the
# opposite angle between two Xs. S, s (its inverse) or Z: the word between that gate and its inverse.
HOPPING_WORDS = [
    [(0.00081, "X"), (0.00024, "s"), (0.00081, "")],
    [(0.0011, "sX"), (0.00082, "s", 0.0004), (0.00052, "")],
    [(0.0012, "X"), (0.00072, "X"), (0.00081, "X")],
    [(0.00055, "S"), (0.00017, ""), (0.00055, "ZX")],
]
ON_SITE_WORDS = [
    [(0.00036, "X", 0.0004), (0.00049, "X"), (0.0004, "SX")],
    [(0.0011, "S"), (0.00021, "", 0.0011), (0.0011, "sX")],
    [(0.00049, "Z"), (0.00033, ""), (0.00082, "s")],
    [(0.00041, "S", 0.0006), (6.9e-05, "SX", 0.0008), (0.00024, "", 0.0001)],
]
NUMBER_WORDS = {  # the conserved Z terms: spin up in the first on-site layer, spin down in the last
    0: [(0.00038, "Z"), (0.00025, "s"), (0.0005, "ZX")],
    3: [(0.00021, "ZX"), (0.00025, "S"), (0.0005, "")],
}


def fourier(q0, q1, q2, q3):
    """The modes of one spin on the 4-site ring, exactly: four T gates, in two parallel pairs."""
    def beam_splitter(a, b):
        return [["CNOT", a, b], ["Sdg", a], ["H", a], ["CNOT", a, b], ["T", a], ["Tdg", b],
                ["CNOT", a, b], ["H", a], ["S", a], ["CNOT", a, b]]
    return [["CZ", q1, q2], *beam_splitter(q0, q2), *beam_splitter(q1, q3), ["CZ", q1, q2],
            ["CNOT", q0, q1], ["H", q0], ["CNOT", q0, q1]]


def build(task, b, synth):
    t, groups = task["t"], 0

    def rz(q, angle, precision, how, offset=0.0):
        word = synth.synthesize_rz((-1 if "X" in how else 1) * (angle + offset), precision)
        if "X" in how:
            word = ("X", *word, "X")
        turn = tuple(b.verify.LETTER_GATE[g] for g in how if g in "SsZ")
        return [[g, q] for g in b.simplify_1q(turn + word + b._inverse_word(turn))]

    def four_rotations(angles, words):
        """Rz on four qubits by one angle up to sign, given as {qubit: angle}. The groups take the ancillas in turn."""
        nonlocal groups
        (a, c, s, rest), k, x = angles, 8 + groups % 2, abs(next(iter(angles.values())))
        groups += 1
        flip = [["X", q] for q, angle in angles.items() if angle < 0]
        add = flip + b._full_adder(a, c, s, k)
        return add + rz(rest, x, *words[2]) + rz(s, x, *words[0]) + rz(k, 2.0 * x, *words[1]) + b._inverse(add)

    # Qubits 2 i and 2 i + 1 are site i with spin up and down. CZs separate the two spins in the fermionic order.
    # They commute with every on-site term, so they are needed only at the two ends.
    reorder = [["CZ", 1, 2], ["CZ", 3, 4], ["CZ", 1, 4], ["CZ", 5, 6], ["CZ", 3, 6], ["CZ", 1, 6]]
    modes = fourier(0, 2, 4, 6) + fourier(1, 3, 5, 7)
    gates = list(reorder)
    for k, (hop, site) in enumerate(zip(HOPPING, ON_SITE)):
        # On-site terms: Z Z / 2 of each site, on the target of a CNOT. A number term -Z / 2 fits on its control.
        flip = k == 3
        pairs = [["CNOT", 2 * i + flip, 2 * i + (not flip)] for i in range(4)]
        layers = [({x: site * t for _, _, x in pairs}, ON_SITE_WORDS[k])]
        if k in NUMBER_WORDS:
            layers.append(({c: -t for _, c, _ in pairs}, NUMBER_WORDS[k]))
        layers.sort(key=lambda layer: min(layer[0]))
        gates += pairs + [g for layer in layers for g in four_rotations(*layer)] + pairs
        # The hopping is -Z_0 - Z_1 + Z_2 + Z_3 in its modes. The other four modes have energy zero.
        x = 2.0 * hop * t
        gates += modes + four_rotations({0: -x, 1: -x, 2: x, 3: x}, HOPPING_WORDS[k]) + b._inverse(modes)
    return 10, b.peephole_circuit(10, gates + reorder[::-1])
