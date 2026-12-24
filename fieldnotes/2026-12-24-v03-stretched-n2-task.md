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
