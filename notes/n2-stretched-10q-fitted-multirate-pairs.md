# Stretched N₂: a one-step multirate formula with fitted angles and parity-paired rotations

N₂ at 2.0 Å is the 10-qubit molecular task with 247 Pauli terms (plus the identity) at `t = 0.64`. Its four baselines are general second-order, two-rate formulas. This entry is **one symmetric step** in which the two dominant commuting groups are applied around a central application and every remaining (small) group is swept once, with **one free angle for each application and each size of coefficient**, fitted to this task's own unitary. Within a layer, equal rotations are **paired into a single parity-controlled gate**. Each rotation is a gridsynth (Ross–Selinger) word.

**Receipt.** T-count 17,384, T-depth 5,212, no ancillas, error 6.844e-4 (0.684 ε).

**The step.** `mirrored()` in `spikes/n2_task.py` applies the two large groups around a central application and sweeps the small groups once, forwards on one side of the centre and backwards on the other, so the whole step is symmetric in time. It needs 552 rotations against the baselines' 1,148.

**The fit.** Gauss–Newton on the generator of `U†V`, one angle per application and per size of coefficient (124 free angles), against the exact unitary of this task. The formula error falls from 2.16e-3 (the general two-rate formula) to 5.88e-4, so the formula alone uses 0.588 ε and leaves about 0.41 ε for the rotation synthesis. This part is `instance_specific`: the angles are fitted to this task's own unitary.

**What is general.** The step shape, the commuting groups, the pairing rule and the word choice read only the Hamiltonian's terms. The pairing rule: two equal rotations on distinct qubits become one rotation controlled on their parity, since Z₁ + Z₂ vanishes on odd parity and Z₁ − Z₂ on even parity. No ancilla is needed for the pair itself, and this entry uses none.

**Frontier.** Against the 0-ancilla baselines `baseline-n2-stretched-10q-layered-pairs` (35,264 T, 10,516 depth) and `baseline-n2-stretched-10q-layered` (58,936 T, 8,448 depth), the receipt clears the significant-record line (`T ≤ 33,500`, `depth ≤ 11,041`) on both.

**Source and rebuild.** `spikes/n2_task.py` in this repository at commit `f568c2d`: `fit` writes the angles and `build` writes the gate list. Both are deterministic (`np.random.default_rng(1)`).
