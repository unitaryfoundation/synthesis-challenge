# Controlled LiH step with simultaneously diagonalised commuting groups

## Approach

This entry reimplements the simultaneous diagonalisation of Pauli clusters of van den Berg and Temme, [Circuit optimization of Hamiltonian simulation by simultaneous diagonalization of Pauli clusters](https://arxiv.org/abs/2003.13599) (arXiv:2003.13599), for a controlled evolution. It applies the method to the product formula of `submissions/lih-8q-diagonal-center-error-budget/`.

- **Product formula:** that entry's structure. The 104 non-identity terms form greedy commuting groups in task-file order (`commuting_groups` in `baselines/baselines.py`): the 36 diagonal terms, then 7 groups of off-diagonal terms (10, 10, 10, 8, 8, 18 and 4 strings). One symmetric second-order step sweeps the groups in reverse, so the off-diagonal groups sit at the edges, at half angle, and the diagonal group sits once at the centre. That gives 172 rotations. The identity term is a single relative phase on the control.
- **Diagonalisation:** the strings of each group are split greedily into sets that are independent over GF(2): 8 sets for the diagonal group, and 2 to 4 for each off-diagonal group, 40 sets in all. One Clifford C on the system qubits maps Z on system qubit k to the k-th string of a set. Between two consecutive sets, the Clifford `C_b† C_a` is synthesised once from its tableau.
- **Controlled rotations:** after the Clifford, the controlled rotation on qubit k is Rz(θ/2) on k, a CNOT from the control, Rz(-θ/2) on k, and a CNOT from the control, as in `pauli_gadget` of `baselines/baselines.py`. For a set, the circuit places all the Rz(θ/2), then all the CNOTs from the control, then all the Rz(-θ/2), then all the closing CNOTs. These CNOTs share their control, and each Rz acts on its own qubit, so the reordering is exact, and each set costs two rotations of T-depth whatever its size. No ancilla is used.
- **Synthesis:** each Rz goes through gridsynth (Ross-Selinger, via pygridsynth 2.0.0) through the `GridSynth` wrapper of `baselines/baselines.py`, at one precision for every rotation. The final `peephole_circuit` pass of that file is applied.
- **Tuning:** the precision was tuned by bisection and then a scan of looser values. Each candidate was scored with an exact simulation in the original frame, and the chosen point was confirmed with the pinned verifier.

What differs from the paper: the paper does not treat controlled evolutions, and it targets CNOT count and depth. Here the gain is T-depth, because the board's counter synchronises the two qubits of every CNOT, and controlled Pauli gadgets pass through the control one after another. The tableau is synthesised by Gaussian elimination, not with the paper's own Clifford synthesis.

## Key parameters and reproducibility

- **Task:** `molecular-evolution.lih-8q-controlled-t0.63-eps1e-3`
- **Structure:** 1 step, the reversed sweep over the greedy commuting groups, 172 controlled rotations in 40 sets.
- **Rotation precision:** 1.8125950149515968e-5 per rotation, the same for every rotation. gridsynth output changes in discrete jumps with the precision, so a rebuild needs the full value.
- **Clifford synthesis:** stim 1.16.0, `Tableau.from_stabilizers(..., allow_underconstrained=True)`, then `to_circuit("elimination")`, which emits only H, S and CNOT.
- **Source code:** the builder script is not published. Rebuilding needs the structure above, stim for the Cliffords, and `commuting_groups`, `GridSynth` and `peephole_circuit` from `baselines/baselines.py`.

## Results and tradeoffs

T-count 17,156, T-depth 4,088, no ancillas, verified error 9.69e-4. Against `submissions/lih-8q-diagonal-center-error-budget/` (17,516 and 14,198), the same product formula as controlled Pauli gadgets, that is 2.1% fewer T gates and 71% less T-depth. Against `submissions/lih-8q-diagonal-center-error-budget-fanout/` (17,516 and 12,290 with 3 ancillas), it has 67% less T-depth without ancillas, so it dominates every entry on this task.

The T-depth gain comes from the parallel sets. The control fan-out of the earlier entries spreads gadgets over copies of the control, but each gadget still runs its own CNOT tree. The small T-count saving comes from a looser precision than that entry's 1.68e-5, which the verified error allowed.

The trade costs Clifford gates, which the board does not score. The circuit has 1,377 CNOTs, against 1,028 in `submissions/lih-8q-diagonal-center-error-budget/` and 1,034 in `submissions/lih-8q-diagonal-center-error-budget-fanout/`, about 34% more. The paper aims at fewer CNOTs, and this entry spends CNOTs to buy T-depth.
