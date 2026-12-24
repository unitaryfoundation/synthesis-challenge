"""An exact 8-T Fourier transform of the hopping, a four-stage two-part splitting, and one chosen word per rotation.

The construction and the search are @FarLab's, described in notes/hubbard-2x2-8q-ffft-splitting-word-choice.md. This
script rebuilds the circuit from the published weights. The words' settings were read back from the circuit.
"""

TASK = "lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3"

HOPPING = [0.429157, -0.064725, 0.464995, 0.170573]  # shares of the time, applied in turn with the on-site ones
ON_SITE = [0.103074, -0.285527, 0.771413, 0.411041]

# One word per rotation, as (precision, how[, offset]): gridsynth at that precision for the angle plus the offset.
# X in `how`: the word for the opposite angle between two Xs. S, s (its inverse) or Z: the word between that gate and
# its inverse, which only turns the word's error.
HOPPING_WORDS = [  # qubits 0 to 3
    [(0.00081, "s"), (0.00081, "ZX"), (0.00081, "X"), (0.00081, "X")],
    [(0.00052, "sX"), (0.00052, "sX"), (0.00052, ""), (0.00052, "")],
    [(0.00012, "Z"), (0.00081, "s"), (5.5e-05, "Z"), (0.00013, "X")],
    [(0.00049, "SX"), (0.00049, "SX"), (0.00049, "Z"), (0.00049, "Z")],
]
ON_SITE_WORDS = [  # the four sites
    [(0.0004, "ZX"), (0.00059, "Z", 0.0006), (0.0004, "ZX"), (0.00049, "S")],
    [(0.00066, "SX"), (0.0011, "s"), (0.00066, "SX"), (0.00066, "SX")],
    [(0.00026, ""), (0.00089, "ZX", -0.0007), (0.0003, "Z"), (0.00049, "s")],
    [(1.5e-05, "sX"), (5.5e-05, "Z", 0.0011), (1.5e-05, "sX"), (7.1e-05, "Z", 0.0001)],
]
NUMBER_WORDS = {  # the conserved Z terms: spin up in the first on-site layer, spin down in the last
    0: [(7.7e-05, ""), (4.7e-05, "s"), (4.7e-05, ""), (0.00018, "X")],
    3: [(4.7e-05, "ZX"), (4.7e-05, "sX"), (4.7e-05, "ZX"), (4.7e-05, "Z")],
}


def fourier(q0, q1, q2, q3):
    """The modes of one spin on the 4-site ring, exactly: four T gates, in two parallel pairs."""
    def beam_splitter(a, b):
        return [["CNOT", a, b], ["Sdg", a], ["H", a], ["CNOT", a, b], ["T", a], ["Tdg", b],
                ["CNOT", a, b], ["H", a], ["S", a], ["CNOT", a, b]]
    return [["CZ", q1, q2], *beam_splitter(q0, q2), *beam_splitter(q1, q3), ["CZ", q1, q2],
            ["CNOT", q0, q1], ["H", q0], ["CNOT", q0, q1]]


def build(task, b, synth):
    t = task["t"]

    def rz(q, angle, precision, how, offset=0.0):
        word = synth.synthesize_rz((-1 if "X" in how else 1) * (angle + offset), precision)
        if "X" in how:
            word = ("X", *word, "X")
        turn = tuple(b.verify.LETTER_GATE[g] for g in how if g in "SsZ")
        return [[g, q] for g in b.simplify_1q(turn + word + b._inverse_word(turn))]

    # Qubits 2 i and 2 i + 1 are site i with spin up and down. CZs separate the two spins in the fermionic order.
    # They commute with every on-site term, so they are needed only at the two ends.
    reorder = [["CZ", 1, 2], ["CZ", 3, 4], ["CZ", 1, 4], ["CZ", 5, 6], ["CZ", 3, 6], ["CZ", 1, 6]]
    modes = fourier(0, 2, 4, 6) + fourier(1, 3, 5, 7)
    gates = list(reorder)
    for k, (hop, site) in enumerate(zip(HOPPING, ON_SITE)):
        # On-site terms: Z Z / 2 of each site, on the target of a CNOT. A number term -Z / 2 fits on its control.
        flip = k == 3
        pairs = [(2 * i + flip, 2 * i + (not flip)) for i in range(4)]
        gates += [["CNOT", c, x] for c, x in pairs]
        for i, (c, x) in enumerate(pairs):
            if k in NUMBER_WORDS:
                gates += rz(c, -t, *NUMBER_WORDS[k][i])
            gates += rz(x, site * t, *ON_SITE_WORDS[k][i]) + [["CNOT", c, x]]
        # The hopping is -Z_0 - Z_1 + Z_2 + Z_3 in its modes. The other four modes have energy zero.
        gates += modes
        for q, sign in enumerate((-1, -1, 1, 1)):
            gates += rz(q, sign * 2.0 * hop * t, *HOPPING_WORDS[k][q])
        gates += b._inverse(modes)
    return 8, b.peephole_circuit(8, gates + reorder[::-1])
