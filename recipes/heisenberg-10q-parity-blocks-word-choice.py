"""One layer of field rotations and eight brick-wall layers of two-qubit blocks, with fitted angles and chosen words.

After CNOT(q, q+1), XX + YY and Z_q - Z_q+1 are 2X and 2Z of qubit q on odd parity and vanish on even parity. So each
block is one rotation about ZZ and one parity-controlled gate W = Y (V^dag Z V), written as V, CZ, V^dag, controlled Y.
`_bond_block` in baselines/baselines.py derives it.
"""

import math

TASK = "lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3"

# A rotation is (angle, precision, how): the gridsynth word for the angle at that precision, varied as `how` says (see `rz`).
# The angles are the ones the words realise, rounded. They are the fitted ones up to the words' own errors.
FIELDS = {  # Rz on each qubit but 8, whose fitted angle is so small that its word is the identity
    0: (0.0526, 6.5e-05, ''),
    1: (-0.0278, 0.00014, 'ZXT'),
    2: (0.0326, 0.00016, 'SXT'),
    3: (-0.0052, 6.7e-05, 'sT'),
    4: (0.0265, 0.00022, 'ZT'),
    5: (0.0277, 0.00025, 'SX'),
    6: (0.0618, 0.00019, 'Z'),
    7: (-0.0034, 0.00012, 's'),
    9: (0.057, 7.1e-05, 'XT'),
}

# One row per block, in circuit order. The first and last layers have no ZZ. The comment gives what V realises:
# the block is exp(-i [x (XX + YY) + zz/2 ZZ + d (Z_q - Z_q+1)]).
LAYERS = [
    [
        (None, "TSHTSHTHTHTSHTHTSHTSHTSHTSHsTSHTHSTSHTHSTSHTHSTHTHTSHTHX"),  # x = 0.0173, d = -0.0236
        (None, "HTHTSHTSHTSHTSHTHTHTSHTHTSHTHTSHTSHsTHSHTHSXTHXZTHsHTHXZTXSHTHSXTXSHTHSHTHTSHTHX"),  # x = 0.0129, d = -0.0116
        (None, "SHTHTHTSHTHTHTHTHTSHTHTHXTHSHTHSXTXSHTHSXTXSHTHSHTHTSHTHX"),  # x = 0.0119, d = +0.0012
        (None, "TSHTHTSHTSHTSHTHTHTSHTHTHSHTHTSHTHSTHTHSHTHTHTHTSHTHX"),  # x = 0.0129, d = -0.0161
        (None, "SHTSHTSHTSHTSHTSHTSHTSHTSHTHTHTSHTHsHTHXZTXSHTHSXTXSHTHSHTHSHTHSHTHSHTHSHTHTSHTHX"),  # x = 0.0184, d = +0.0119
    ],
    [
        ((0.0688, 0.00026, 's'), "SHTHTSHTSHTHTHTSHTHTSHTSHTSHTHTHXZTHXZTHXZTHXZTHXZTHXZTHXZTHSTSHTHX"),  # x = 0.0223, d = -0.0223
        ((0.0613, 0.00021, 'Z'), "SHTSHTHTHTSHTHTHTHTHTSHTSHTSHZTHSXTXSHTHSXTHXZTHsHTHsHTHSTHTHTSHTHX"),  # x = 0.0219, d = +0.0193
        ((0.0605, 0.00018, 'sT'), "THTHTSHTHTSHTHTHTSHTSHTHTHTHZTXSHTHSXTXSHTHSHTHSHTHSHTHTSHTHsHTHSTSHTHX"),  # x = 0.0217, d = -0.0124
        ((0.0708, 0.00021, 'ZT'), "HTHTHTHTSHTSHTSHTSHTHTHTSHTHZTHXZTHXZTHsHTHsHTHSTHTHTHTHTSHTHX"),  # x = 0.0228, d = +0.0042
    ],
    [
        ((0.1085, 0.00022, 'SXT'), "TSHTHTSHTHTSHTSHTSHTHTSHTHTHTSHTHTHsHTHSHTHSHTHSXTXSHTHTHTHSHTHSHTHSHTHSHTHTSHTHX"),  # x = 0.0228, d = -0.0112
        ((0.1021, 0.00035, ''), "TSHTHTSHTHTSHTHTSHTSHTHTSHTHXZTHsHTHXZTHXZTHSTHTHTHTHTHTSHTHX"),  # x = 0.0279, d = -0.0064
        ((0.1014, 0.00028, 'sX'), "TSHTHTSHTSHTHTHTSHTSHTSHTSHTSHTHTHSTHSHTHSXTHXZTHSTHTHTHSHTHSHTHSHTHTSHTHX"),  # x = 0.0288, d = +0.0025
        ((0.1022, 0.00024, 'XT'), "SHTSHTHTSHTSHTSHTHTSHTSHTSHTSHTHSHXZTHXZTHsHTHXZTHXZTXSHTHTSHTHsHTHSTSHTHX"),  # x = 0.0279, d = +0.0010
        ((0.1126, 0.00012, 'ZT'), "THTSHTSHTHTSHTSHTSHTHTSHTHTHTSHTsHTHSXTHsHTHXZTHXZTHSTHTHTSHTHsHTHsHTHSTSHTHX"),  # x = 0.0214, d = -0.0115
    ],
    [
        ((0.0421, 7.6e-05, 'ST'), "SHTHTSHTHTSHTHTSHTSHTHTHTHTHTHTSHTHsHTHsHTXSHTHSHTHSXTXSHTHSHTHTSHTHX"),  # x = 0.0471, d = -0.0396
        ((0.054, 0.00025, 'Z'), "SHTSHTHTSHTSHTSHTHTSHTSHTHTSHTSHTsHSTHTHTHTHTHTSHTHsHTHsHTHSTSHTHX"),  # x = 0.0473, d = +0.0422
        ((0.0549, 0.00031, 'XT'), "SHTHTHTSHTSHTHTSHTHTSHTSHTHTHTHSHTSHTHXZTHXZTHsHTHsHTHsHTHSTHTHTSHTHX"),  # x = 0.0474, d = -0.0388
        ((0.0389, 0.00041, 'sX'), "HTHTHTSHTHTHTHTSHTHTHTSHTSHsTSHTHsHTHsHTHsHTHXZTXSHTHSHTHTSHTHX"),  # x = 0.0468, d = +0.0113
    ],
    [
        ((0.0389, 0.00041, 'ZX'), "HTSHTSHTHTHTHTSHTSHTSHTSHZTHXZTXSHTHSHTHSXTHXZTHSTSHTHX"),  # x = 0.0445, d = +0.0080
        ((0.0559, 0.00024, 'SXT'), "THTHTHTSHTSHTHTHTHTHTHTHTSHsTHSHTHSXTXSHTHSHTHSHTHSHTHTHTHTSHTHX"),  # x = 0.0462, d = +0.0058
        ((0.0583, 0.0002, 'SX'), "HTHTSHTSHTHTSHTHTHTSHTHTHSXTHTHSXTHXZTHsHTHXZTXSHTHSHTHTSHTHX"),  # x = 0.0465, d = -0.0022
        ((0.0561, 0.00015, 'X'), "TSHTHTHTHTHTSHTSHTSHTHTHTSHTHSTHTHSXTHXZTHsHTHXZTXSHTHSHTHTSHTHX"),  # x = 0.0462, d = +0.0042
        ((0.0265, 0.00022, 'ST'), "THTHTSHTHTSHTHTSHTHTHTHTHTHZTSHTHsHTHSTHTHTHSHTHSHTHSXTHXZTHSTSHTHX"),  # x = 0.0441, d = -0.0259
    ],
    [
        ((0.109, 0.00026, 'ZX'), "HTHTHTSHTSHTSHTSHTHTSHTHTSHTHTHXSTHsHTHsHTXSHTHSHTHSXTXSHTHSXTHXZTHSTSHTHX"),  # x = 0.0267, d = -0.0144
        ((0.1049, 0.0003, 'Z'), "SHTSHTSHTHTSHTHTHTHTHTSHTHTSHTHTsHTHSHTHSHTHSHTHTSHTHSTSHTHSTHTHTSHTHX"),  # x = 0.0279, d = +0.0255
        ((0.1046, 0.0004, 'sT'), "SHTHTSHTSHTHTHTHTSHTHTHTHTHsHTHTHTHSHTSHTHsHTHSTSHTHsHTHSTSHTHX"),  # x = 0.0284, d = -0.0194
        ((0.1103, 0.00026, 'Z'), "THTSHTSHTHTHTHTHTHTSHTSHTHTHsHTHSHTHTSHTHsHTHsHTHsHTHXZTHXZTHSTSHTHX"),  # x = 0.0258, d = -0.0027
    ],
    [
        ((0.0727, 0.00019, 'sT'), "SHTHTSHTHTSHTSHTSHTHTSHTSHTHTHTHTSHZTHsHTHsHTHsHTHsHTXSHTHTSHTHSTHTHTSHTHX"),  # x = 0.0255, d = -0.0023
        ((0.0622, 0.00027, 'ZX'), "HTHTHTHTSHTHTHTSHTSHTHTHTsHTHSHTHSXTHXZTHXZTHsHTHsHTHSTHTHTSHTHX"),  # x = 0.0231, d = +0.0004
        ((0.0605, 0.00025, 'X'), "HTHTSHTSHTSHTSHTSHTSHTSHTSHTSHTHTHSHTSHTHsHTHSTSHTHsHTHSTSHTHX"),  # x = 0.0228, d = +0.0050
        ((0.0616, 0.00012, 'X'), "SHTSHTSHTHTSHTSHTSHTSHTHTHTSHTSHTHXZTHXZTHXZTHsHTHsHTHSTSHTHSTHTHTSHTHX"),  # x = 0.0231, d = +0.0030
        ((0.081, 4.3e-05, ''), "THTSHTHTHTSHTHTHTSHTSHTSHTSHTHSTXSHTHTSHTHsHTHSTHTHTHTHTHTSHTHX"),  # x = 0.0262, d = -0.0093
    ],
    [
        (None, "HTHTHTSHTSHTSHTHTHTHTHTHTSHTSHTHTHsHTSHTHSTHTHSXTHXZTHXZTHXZTHXZTHXZTHXZTHSTSHTHX"),  # x = 0.0140, d = -0.0094
        (None, "SHTHTSHTSHTHTSHTSHTSHTSHTSHTSHTSHTHTHZTHTHTHSHTHSHTHSHTSHTHXZTXSHTHSXTHXZTHSTSHTHX"),  # x = 0.0130, d = +0.0122
        (None, "THTSHTHTHTHTHTSHTSHTSHTSHTsHTHSHTHSXTHXZTHsHTHXZTXSHTHSHTHSHTHTSHTHX"),  # x = 0.0126, d = -0.0064
        (None, "TSHTSHTSHTHTSHTSHTSHTSHTSHTHTHTSHTHXZTHSXTHXZTHsHTHXZTHXZTHsHTHsHTHsHTHsHTHSTSHTHX"),  # x = 0.0147, d = +0.0065
    ],
]


def rz(b, synth, angle, precision, how):
    """T or t: the word for the angle less or plus pi/4, then that gate. X: the word for the opposite angle between two Xs.

    S, s or Z: the word between that gate and its inverse, which only turns the word's error.
    """
    shift = ("T" in how) - ("t" in how)
    word = synth.synthesize_rz((-angle if "X" in how else angle) - shift * math.pi / 4, precision)
    word = b.simplify_1q(word + {0: (), 1: ("T",), -1: ("Tdg",)}[shift])
    if "X" in how:
        word = ("X", *word, "X")
    turn = tuple(b.verify.LETTER_GATE[g] for g in how if g in "SsZ")
    return b.simplify_1q(turn + word + b._inverse_word(turn))


def build(task, b, synth):
    n = task["target_qubits"]
    gates = [[g, q] for q, field in FIELDS.items() for g in rz(b, synth, *field)]
    for k, layer in enumerate(LAYERS):
        for q, (zz, v) in zip(range(k % 2, n - 1, 2), layer):  # even bonds, then odd ones
            p, v = q + 1, [b.verify.LETTER_GATE[g] for g in v]
            gates += [["CNOT", q, p], *([g, p] for g in (rz(b, synth, *zz) if zz else ()))]
            gates += [*([g, q] for g in v), ["CZ", q, p], *([g, q] for g in b._inverse_word(v))]
            gates += [["Sdg", q], ["CNOT", p, q], ["S", q], ["CNOT", q, p]]
    return n, b.peephole_circuit(n, gates)
