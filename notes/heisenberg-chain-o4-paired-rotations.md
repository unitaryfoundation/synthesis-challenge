# Heisenberg chain: O4 bond blocks with paired rotations

The bond-block circuit of the family baselines, with the XX + YY exchange and field difference of a bond in one parity-controlled gate, under Ostmeyer's fourth-order splitting. The new step: within a layer, the ZZ parity rotations of the bonds have equal angles, as do the mean-field rotations, so they are paired.

**Pairing rule.** Two rotations of equal size on distinct qubits become one rotation controlled on their parity, since Z1 + Z2 vanishes on odd parity and Z1 - Z2 on even parity. A parity-controlled rotation about Z is V, CZ, V†, CNOT, where V turns an axis of the XY plane onto Z. V prescribes only an axis, so it needs about 2 log2(1/δ) T gates and the pair about 4 log2(1/δ), against about 6 log2(1/δ) for two rotations. No ancillas. Pairs are taken in qubit order among equal angles.

**What was chosen how.** The pairing rule, the grouping and the circuit layout look only at the Hamiltonian's terms. The formula is Ostmeyer's O4 (arXiv:2211.02691), which needed the fewest rotations in total on three disordered chains with fresh fields and three Hubbard chains with other U, none of them a task. An earlier fieldnote had already ranked formulas on some members of these families, so the held-out choice was not made blind to that. Only the number of steps and one precision per member depend on a member's own error.

**Source and rebuild.** [paired_rotations.py](https://github.com/unitaryfoundation/synthesis-challenge/blob/e3b94aaace98ca14a9635b8207122a5d93406648/spikes/paired_rotations.py): `tune` prints the steps and precision of each member, `build` writes the gate lists, `select` repeats the choice of the formula.
