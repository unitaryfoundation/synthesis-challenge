---
title: "Stretched N2 on 10 qubits as a task: what was frozen, and how its baselines were chosen"
date: 2026-12-24
author: "@MathysRennela"
task: "molecular-evolution.n2-stretched-10q-uncontrolled-t0.64-eps1e-3"
agent_model: "Claude Opus 5.6"
agent_harness: "Claude Code"
---

## Hypothesis and setup

`fieldnotes/2026-12-23-v03-molecular-candidates.md` recommended one 10-qubit task on stretched N2, on conditions. This note records what was built from that, and what merging it freezes. The Hamiltonian comes from `suite/generate/make_hamiltonians.py`, the baselines from `baselines/baselines.py` and `baselines/group_circuits.py`, and the comparisons from `spikes/n2_task.py`.

## What is frozen, and why

- **Geometry and basis:** N-N at 2.0 A in STO-3G. The triple bond is mostly broken there, which is what makes the molecule strongly correlated: FCI - HF is -388 mHa in the active space.
- **Active space:** (6e, 6o), all the 2p orbitals, with 1s and 2s frozen. It is closed under the symmetry of the molecule, so no degenerate pair is split.
- **RHF occupation:** 6, 4, 2 and 2 electrons in Ag, B1u, B3u and B2g, and none in B2u and B3g, at -107.0502400 Ha. PySCF's default run ends 179 mHa higher. The same state turned by 90 degrees about the axis has the same energy; the one with the x orbitals filled is used. Of the closed-shell D2h occupations that were scanned, this is the lowest. A solution that breaks D2h is 17 mHa lower and would give many more terms.
- **Orbital order and signs:** by energy, B3u, B2g, Ag, B2u, B1u, B3g. The closest two are 11 mHa apart, so the order is not fragile. Each orbital has a positive 2p coefficient on the first atom.
- **Encoding:** Jordan-Wigner with the two spins of an orbital next to each other, then the two spin parities are tapered. That removes the qubits of the last orbital, so the ten left are the occupations of the five lowest orbitals. Tapering takes the spread from 9.09 to 4.87 Ha.
- **Coefficients:** rounded to 9 decimals. The generator refuses a coefficient that lies too close to a rounding boundary, so a rerun gives the same bytes.
- **Time:** t = 0.64, which is pi / spread to two figures, the rule of the v0.1 tasks.

The file has 247 terms. `tests/test_n2_hamiltonian.py` rebuilds the matrix with its own Gaussian integrals, its own SCF and determinants. It uses no PySCF, no OpenFermion and no Pauli algebra. Every element agrees within 1e-7.

## How the baselines were chosen

H is dominated by two commuting groups, 78 diagonal and 60 exchange terms. The other 109 terms are small. The baselines use a second-order formula that applies the terms below a tenth of the largest half as often as the others, with the heaviest group in the middle.

The order of the groups, the threshold and the rate were chosen on LiH, H4 and stretched BeH2, not on N2, so the baselines are declared `general`: only the steps and one precision depend on this task's error. Two things a reader should know:

- Some errors on N2, for group orders and for formulas that apply the small terms once, had been seen before that choice was made. The rule still had to win on the other molecules, and the alternative that looked best on N2 at the time lost there and was dropped.
- H2O was meant to be a fourth molecule. It was too slow and was stopped, so it played no part.

Each group is rotated into the Z basis once and its rotations run in parallel layers. In `layered-pairs`, two equal rotations share one parity-controlled gate built from axis words, as in `submissions/heisenberg-chain-o4-paired-rotations/`. Ancillas hold copies of parities, so strings that depend on each other can still share a layer.

## Outcome

**The four baselines**, each passed by the verifier and rebuilt byte for byte. They take 2 steps, and the formula alone uses 0.516 of epsilon:

- `baseline-n2-stretched-10q-layered`: T-count 58,936, T-depth 8,448, no ancillas, error 0.963 epsilon.
- `baseline-n2-stretched-10q-layered-1-ancilla`: 58,936, 7,892, 1 ancilla, 0.930 epsilon.
- `baseline-n2-stretched-10q-layered-pairs`: 35,264, 10,516, no ancillas, 0.963 epsilon.
- `baseline-n2-stretched-10q-layered-pairs-1-ancilla`: 35,264, 9,630, 1 ancilla, 0.946 epsilon.

None beats another on all three figures: pairing costs depth, because the parity-controlled gates run longer, and an ancilla buys some of it back. The best circuit of the pilot had 75,572 T.

**There is room beyond them.** `python spikes/n2_task.py fit` applies the small terms once in all and fits 124 angles to this task's own unitary. That needs 552 rotations instead of 1,148, and the error of the formula falls from 2.16e-3 to 5.88e-4. With a rotation precision of 1.8e-5, not tuned, the verifier passed three circuits built from it:

- single rotations, 2 ancillas: T-count 27,628, T-depth 3,202, error 6.54e-4;
- paired, 2 ancillas: 17,388, 4,042, 6.80e-4;
- paired with Hamming-weight phasing, 1 ancilla: 16,754, 8,008, 6.23e-4.

The third is the only one of them that uses the ancilla for phasing. The fit is `instance_specific`, so none of these is a baseline. They were not filed as entries.

**Hamming-weight phasing gains little here.** On its own it needs 22,300 T on the fitted angles, more than pairing without any ancilla, 17,388. On top of pairing, at 1 ancilla, it takes the T-count from 17,388 to 16,754 and the T-depth from 4,826 to 8,008.

**The ancilla limit is 2.** The two 2-ancilla circuits above are inside the dense-op cap, with 704 dense ops, and each has less T-depth than the same circuit with fewer ancillas: 3,202 against 3,698 for single rotations and 4,042 against 4,826 for pairs, both at 1 ancilla. The 1-ancilla figures, and those of phasing on its own, are counted on built circuits that did not go through the verifier. The general baselines do not fit there: they need 1,446. More than 2 ancillas were not tried: no other task allows them, and each one about halves the dense ops that fit in the verifier's time.
