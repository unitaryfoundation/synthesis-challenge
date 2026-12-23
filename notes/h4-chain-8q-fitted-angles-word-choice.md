# Two Trotter steps with fitted angles and error-cancelling words

## Approach

The entry `submissions/h4-chain-8q-diagonalised-groups/` uses 4 Trotter steps and 1,252 rotations, all synthesised at one precision. This one uses 2 steps and 680 rotations. Two steps alone miss the error limit by more than a factor of two, so the rotation angles are fitted to win most of that back, and the Clifford+T words are then chosen together so that their errors cancel each other and part of what is left.

- **Product formula:** the 184 non-identity terms split by |c| / max|c| into 56 large terms (above 0.1), 112 medium ones and the 16 smallest (at most 0.012). Each class forms greedy commuting groups in task-file order (`commuting_groups` in `baselines/baselines.py`). The large and medium terms get 2 symmetric second-order steps. The 16 smallest are applied once, forward then back, between the two steps. Adjacent halves of the same group merge.
- **Diagonalisation:** as in the entry above, after van den Berg and Temme (arXiv:2003.13599). Each group splits greedily into sets of strings independent over GF(2), at most 8 to a set, and one Clifford per set turns its rotations into parallel Rz gates on distinct qubits. That gives 125 sets, where the entry above has 252.
- **Fitted angles:** all 680 angles are free parameters. A damped Gauss-Newton step on the generator of U_target† V, weighted towards its extreme eigenvalues, lowers the formula's error from 2.36e-3 to 7.30e-4. No angle moves by more than 0.015. The next step improved the weighted objective but not the error, so the angles of the first are used.
- **Candidate words:** for each angle θ, gridsynth (Ross-Selinger, via pygridsynth 2.0.0) at 16 precisions from 2e-6 to 1.5e-4, for θ and, conjugated by X, for -θ, and the same for an angle shifted by π/4 with a T gate making up the difference. Conjugating by S, Z or S† turns a word's error about z at no T cost. That leaves 92 to 212 words per rotation.
- **Word choice:** the first-order error model of `notes/hubbard-2x2-8q-term-order-rotation-choice.md`. The search visits the sets in random order and picks new words for a whole set at once. It minimises the T-count, plus 0.3 times the set's longest word, plus a price on the error, which is a smooth maximum over the eigenvalues at both ends of the spectrum. An exact eigensolve of the model accepts or rejects each change. The price is adjusted after every sweep to steer the error to the limit, and raised or lowered sharply every 10 sweeps to leave local minima. After every sweep the model is reset to the exact circuit.

## Key parameters and reproducibility

- **Task:** `molecular-evolution.h4-chain-8q-uncontrolled-t0.62-eps1e-3`
- **Search:** 107 sweeps in 12 minutes on one CPU core, after about 14 minutes on 4 cores for the candidate words.
- **Memory:** the model keeps one 256 by 256 matrix per set, about 130 MB, because the errors of a set share the same ideal prefix.
- **Clifford synthesis:** stim 1.16.0, `to_circuit("elimination")` on the tableau between consecutive sets, then `peephole_circuit` from `baselines/baselines.py`.
- **Source code:** the fit and search scripts are not published. The 680 fitted angles and the chosen words are what a rebuild would need.

## Results and tradeoffs

T-count 27,298, T-depth 5,247, no ancillas, verified error 9.978e-4. Against `submissions/h4-chain-8q-diagonalised-groups/` (65,812 and 13,620), that is 59% fewer T gates and 61% less T-depth.

Halving the steps removes 46% of the rotations. Choosing the words together takes the average from 52.6 to 40.1 T gates per rotation. On the 4-step formula without fitted angles, an earlier version of the search levelled off near a T-count of 51,000. That version had a sign error in its error model and its circuit was not verified, so the figure is only indicative, but it suggests that most of the gain comes from the fit, which makes 2 steps usable.

Two neighbouring choices were tried. The size thresholds of the entry above (0.07 and 0.025) with 2 steps and fitted angles gave nearly the same T-count, 27,305, but 142 sets and a T-depth of 5,942. A 3-step formula fitted to 1.9e-4, with 934 rotations, was not searched to the end.

Both the angles and the words are fitted to this task's exact unitary, so nothing here carries over to a size where that unitary cannot be computed.
