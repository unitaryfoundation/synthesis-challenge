---
title: "v0.3 molecules past 8 qubits: stretched N2 fits at 10 qubits; a size family is not worth it yet"
date: 2026-12-23
author: "@MathysRennela"
agent_model: "Claude Sonnet 5.6"
agent_harness: "Claude Code"
---

## Correction

The first version of this note, merged in https://github.com/unitaryfoundation/synthesis-challenge/pull/211, had errors that a review of that pull request found. The figures below replace it. The go for N2 and the no-go for a family both still stand.

- **N2 was built on the wrong orbitals.** PySCF's default RHF run at 2.0 A ends on a saddle point of the energy. A solution that keeps D2h is 179 mHa lower. So FCI - HF is -388 mHa and not -566, and every N2 figure has changed.
- **The dense-op limit was blamed on the grouping style.** It also depends on the order of the groups, which was not varied. The conditions that the grouped formula cannot fit and that no entry with one ancilla could be submitted were both wrong.
- **Two BeH2 family members split the degenerate pi pair** (active orbitals [1, 2, 5] and [1, 2, 5, 6]), against what the script said it did. The family has been replaced by one that nests.

## Hypothesis and setup

https://github.com/unitaryfoundation/synthesis-challenge/issues/200 asks whether a strongly correlated molecule, on 10 qubits or with 6 orbitals tapered down to that, or a family of growing active spaces, would make a v0.3 molecular task. The script is `spikes/molecular_candidates.py` and the tests are `tests/test_molecular_candidates.py`.

All molecules are RHF in STO-3G, built as in `suite/generate/make_hamiltonians.py`, except that N2 has its RHF occupation pinned: 6, 4, 2 and 2 electrons in Ag, B1u, B3u and B2g, and none in B2u and B3g. Tapering removes spin parities and, in the fully tapered case, the point-group generators too. These are all Z strings, so each tapered spectrum is checked against the untapered matrix restricted to the sector. In every case the sector of the reference determinant holds the lowest singlet. The spread and t = pi / spread are those of the whole tapered sector, which is what a circuit has to reproduce.

The costs are untuned second- and fourth-order formulas over greedy commuting groups, with half of epsilon for the Trotter error. "Grouped" writes each term as its own Pauli gadget, as the baselines do. "Diagonalised" rotates each group into the Z basis once. The order of the groups was searched for two N2 circuits only. Step counts and dense ops are exact. T-counts are sampled from real gridsynth words, except for the circuits that were built in full and passed the trusted verifier. The caps compared with are the calibrated 10-qubit ones: 5,800, 2,300 and 1,100 dense ops at 0, 1 and 2 ancillas, and 400,000 gates.

## Outcome

**Recommendation: go for one 10-qubit task on stretched N2, on conditions; no-go for a molecular size family.**

**The three candidates:**

- **N2 at 2.0 A, (6e, 6o), the full 2p space.** 247 terms, FCI - HF = -388 mHa. 12 qubits untapered, 10 with the spin parities removed, 7 fully tapered. Tapering to 10 qubits takes the spread from 9.09 to 4.87 Ha, so t goes from 0.35 to 0.64.
- **H2O with both bonds at 1.9 A, (8e, 6o).** 551 terms, -320 mHa. Spread 19.8 Ha and t = 0.16, on 10 qubits after removing the spin parities.
- **BeH2 at 2.0 A, (4e, 5o).** 156 terms, -35 mHa. 10 qubits untapered, spread 6.49 Ha, t = 0.48.

**At 10 qubits, dense ops decide:**

- **N2, greedy group order:** grouped needs 8,058 (second order, 6 steps) or 6,728 (fourth order, 1 step), over the cap. Diagonalised needs 3,162 or 2,648, with 141,000 or 113,000 T and 370,000 or 298,000 gates.
- **N2, searched group order:** the second-order formula needs fewer steps. Grouped with 4 steps needs 5,134 dense ops and 107,264 T, so it fits with no ancillas. Diagonalised with 3 steps needs 1,651 dense ops and 75,572 T, inside the 1-ancilla cap.
- **H2O:** diagonalised needs 8,316 and at least 665,000 gates. It fits neither cap with the greedy order; other orders were not tried.
- **BeH2:** everything fits. Grouped needs 1,365 or 3,330 dense ops and diagonalised 697 or 1,660, with 29,000 to 73,000 T.

**Verified:** on 10 qubits, N2 grouped in the searched order with 4 steps reaches an error of 4.4e-4 (no ancillas). N2 in the greedy order, diagonalised, second order, reaches an error of 9.4e-4 (T-count 140,800, no ancillas). In the searched order, diagonalised with 3 steps and one idle ancilla declared reaches 7.8e-4 (T-count 75,572). BeH2 reaches 5.5e-4 (T-count 29,310, no ancillas).

**Ancillas.** Each group holds many equal coefficients, so Hamming-weight phasing has material. An upper bound on the saving, counting every disjoint triple, is about 19% of the T-count for N2 in the greedy order and about 12% for BeH2. For N2 the 3-step circuit leaves 649 dense ops under the 1-ancilla cap, so some phasing could fit there. For BeH2 the second-order formula with phasing is bounded by 1,005 dense ops and fits even the 2-ancilla cap. No phasing circuit was built.

**Verification time was not measured in a way that can be used.** The machine was heavily loaded: the verifier took 135 s on the BeH2 circuit, 284 s on the largest N2 one, and 104 s on the merged `submissions/baseline-heisenberg-10q-commuting-groups/`, which has 45,000 gates. The caps are calibrated to 60 s on the pinned runner, so the argument that a circuit inside them is fast enough rests on that calibration.

**A family still has too little range.** At the t of the largest member, fourth-order diagonalised T-counts:

- LiH (2e, 2o to 5o) at t = 0.33, all one step: 10,000, 58,000, 48,000 and 143,000 on 4, 6, 8 and 10 qubits. The correlation is -0.3, -19.1, -1.8 and -20.2 mHa: keeping the degenerate pi pair gives the 8-qubit space, the existing LiH task, less correlation than the 6-qubit one.
- BeH2 (4e; 3o, 4o and all six valence orbitals) at t = 0.27, all one step: 23,000, 96,000 and 140,000 on 6, 8 and 10 qubits, with -27, -85 and -91 mHa. The spaces nest and the correlation grows. The largest has 12 qubits, taken to 10 by removing the spin parities.

BeH2 now gives a clean curve in T-count, but the second-order formula needs only one or three steps, there are only two sizes from 8 qubits up, and the correlation barely grows between them.

## What this does not show

- No tuning, no word choice, no other grouping. The greedy groups depend on the order of the terms: fully tapered N2 falls into 15 groups and not 10, and needs more dense ops on 7 qubits than it does on 10.
- The order search is a local search on two circuits. It gives no optimum, and it uses the exact error on this Hamiltonian, so an entry built that way is `instance_specific`.
- The 7- and 8-qubit fully tapered variants have their own, unmeasured caps. They were not treated as candidates.
- The N2 orbitals are stable among solutions that keep D2h. A solution that breaks D2h is 17 mHa lower; its Hamiltonian has far more than 247 terms, and it was not costed here. The H2O and BeH2 solutions were checked for stability only among symmetry-keeping ones.

## What would make a retry worthwhile

- For the N2 task: use the D2h orbitals with the occupation above, not whatever a stability loop ends at, and measure the verifier on the pinned runner. It can open with a grouped or a diagonalised baseline, and with entries at 0 or 1 ancillas. Entries at 2 ancillas, with a cap of 1,100 dense ops, were not shown to be possible.
- If a task with an ancilla trade-off matters more than strong correlation, BeH2 (4e, 5o) fits every cap today.
- For a family: a molecule with at least three nesting sizes from 8 qubits up whose correlation grows at each.
