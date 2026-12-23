---
title: "v0.3 molecules past 8 qubits: stretched N2 fits at 10 qubits if the groups are diagonalised; a size family is not worth it yet"
date: 2026-12-23
author: "@MathysRennela"
agent_model: "Claude Sonnet 5.6"
agent_harness: "Claude Code"
---

## Hypothesis and setup

https://github.com/unitaryfoundation/synthesis-challenge/issues/200 asks whether a strongly correlated molecule, on 10 qubits or with 6 orbitals tapered down to that, or a family of growing active spaces, would make a v0.3 molecular task. The script is `spikes/molecular_candidates.py` and the tests are `tests/test_molecular_candidates.py`.

All molecules are RHF in STO-3G, built as in `suite/generate/make_hamiltonians.py`. Tapering removes spin parities and, in the fully tapered case, the point-group generators too. These are all Z strings, so each tapered spectrum is checked against the untapered matrix restricted to the sector. In every case the sector of the reference determinant holds the lowest singlet. The spread and t = pi / spread are those of the whole tapered sector, which is what a circuit has to reproduce.

The costs are untuned second- and fourth-order formulas over greedy commuting groups, with half of epsilon for the Trotter error. "Grouped" writes each term as its own Pauli gadget, as the baselines do. "Diagonalised" rotates each group into the Z basis once. Step counts and dense ops are exact. T-counts are sampled from real gridsynth words, except for the second-order diagonalised circuits that were built in full and passed the trusted verifier. The caps compared with are the calibrated 10-qubit ones: 5,800, 2,300 and 1,100 dense ops at 0, 1 and 2 ancillas, and 400,000 gates.

## Outcome

**Recommendation: go for one 10-qubit task on stretched N2, on conditions; no-go for a molecular size family.**

**The three candidates:**

- **N2 at 2.0 A, (6e, 6o), the full 2p space.** 247 terms, FCI - HF = -566 mHa. 12 qubits untapered, 10 with the spin parities removed, 7 fully tapered. Tapering to 10 qubits takes the spread from 9.10 to 4.88 Ha, so t goes from 0.35 to 0.64.
- **H2O with both bonds at 1.9 A, (8e, 6o).** 551 terms, -320 mHa. Spread 19.8 Ha and t = 0.16, on 10 qubits after removing the spin parities.
- **BeH2 at 2.0 A, (4e, 5o).** 156 terms, -35 mHa. 10 qubits untapered, spread 6.49 Ha, t = 0.48.

**At 10 qubits, dense ops decide:**

- **N2:** grouped needs 7,938 (second order, 6 steps) or 6,628 (fourth order, 1 step), over the cap. Diagonalised needs 3,354 or 2,808, with 140,000 or 121,000 T and 367,000 or 318,000 gates. It fits, but only at 0 ancillas, and the gate cap is not far off.
- **H2O:** diagonalised needs 8,316 and at least 665,000 gates. It fits neither cap.
- **BeH2:** everything fits. Grouped needs 1,365 or 3,330 dense ops and diagonalised 697 or 1,660, with 29,000 to 73,000 T.

**Verified:** the second-order diagonalised circuit on 10 qubits reaches an error of 9.2e-4 for N2 (T-count 139,752, no ancillas) and 5.5e-4 for BeH2 (T-count 29,310, no ancillas).

**Ancillas.** Each group holds many equal coefficients, so Hamming-weight phasing has material. An upper bound on the saving, counting every disjoint triple, is 17 to 18% of the T-count for N2 and about 12% for BeH2. For N2 the formulas are already over the 2,300 dense-op cap at 1 ancilla before the adders are added, so no such entry could be submitted. For BeH2 the second-order formula with phasing is bounded by 1,005 dense ops and fits even the 2-ancilla cap. No phasing circuit was built.

**Verification time was not measured in a way that can be used.** The machine was heavily loaded: the verifier took 135 s on the BeH2 circuit, 329 s on the N2 one, and 104 s on the merged `submissions/baseline-heisenberg-10q-commuting-groups/`, which has 45,000 gates. The caps are calibrated to 60 s on the pinned runner, so the argument that a circuit inside them is fast enough rests on that calibration.

**The family does not give a clean curve.** At the t of the largest member every member needs one or two steps, so differences come from the term count and from which orbitals were picked. Fourth-order diagonalised T-counts:

- LiH (2e, 2o to 5o) at t = 0.33: 10,000, 58,000, 48,000 and 143,000 on 4, 6, 8 and 10 qubits. The correlation is -0.3, -19.1, -1.8 and -20.2 mHa: keeping the degenerate pi pair gives the 8-qubit space, the existing LiH task, less correlation than the 6-qubit one.
- BeH2 (4e, 3o to 5o) at t = 0.48: 12,000, 46,000 and 73,000 on 6, 8 and 10 qubits, with -3.3, -14.6 and -34.6 mHa. It grows steadily, but the 10-qubit space does not contain the 8-qubit one, and there are only two sizes from 8 qubits up.

## What this does not show

- No tuning, no word choice, no other grouping. The greedy groups depend on the order of the terms: fully tapered N2 falls into 21 groups and not 12, and needs more dense ops on 7 qubits than it does on 10.
- The 7- and 8-qubit fully tapered variants have their own, unmeasured caps. They were not treated as candidates.
- RHF at a stretched geometry can have more than one solution. Stability was not checked.

## What would make a retry worthwhile

- For the N2 task: pin the orbitals after a stability check, ship a diagonalised baseline because the grouped one does not fit, and measure the verifier on the pinned runner. Open it with no ancillas, or recalibrate the ancilla caps first.
- If a task with an ancilla trade-off matters more than strong correlation, BeH2 (4e, 5o) fits every cap today.
- For a family: a molecule whose active spaces nest without cutting a degenerate pair and whose correlation grows with each step.
