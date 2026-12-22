# Fourth-order Suzuki step with simultaneously diagonalised commuting parts

## Approach

This entry combines two published methods on the 2x2 Hubbard task. The first is the fourth-order Suzuki product formula, one of the formulas that Childs et al., [Toward the first quantum simulation with quantum speedup](https://arxiv.org/abs/1711.10980) (arXiv:1711.10980), compared for Hamiltonian simulation on Heisenberg chains. The second is the simultaneous diagonalisation of Pauli clusters of van den Berg and Temme, [Circuit optimization of Hamiltonian simulation by simultaneous diagonalization of Pauli clusters](https://arxiv.org/abs/2003.13599) (arXiv:2003.13599).

- **Parts:** the 20 non-conserved terms are split into the three commuting parts found in `submissions/hubbard-2x2-8q-term-order-search/`: 8 hopping terms A, the 4 on-site ZZ terms, and the other 8 hopping terms B. The lists of A and B are in `notes/hubbard-2x2-8q-term-order-search.md`. The 8 conserved single-qubit Z terms are applied once, at the start, as the baselines do.
- **Product formula:** one step of the fourth-order Suzuki formula `S2(p) S2(p) S2(1-4p) S2(p) S2(p)`, with `p = 1/(4 - 4^(1/3))`, where `S2(w)` is the symmetric second-order formula over A, on-site, B, on-site, A for time `w t`. Adjacent halves of the same part merge, which leaves 128 rotations, plus the 8 conserved ones. Its exact Trotter error is 2.2e-4. Second-order Trotter with 6 steps over the same parts needs 152 rotations for an error of 7.4e-4. With A and B outermost, the order matters: putting the on-site part first or last gives 144 to 148 rotations and up to 1.1e-3.
- **Diagonalisation:** each part's strings are independent over GF(2), so each part is one set. One Clifford C maps Z on qubit k to the k-th string, so the part's rotations act on distinct qubits, all in parallel. Between two consecutive sets, the Clifford `C_b† C_a` is synthesised once from its tableau.
- **Synthesis:** each Rz goes through gridsynth (Ross-Selinger, via pygridsynth 2.0.0) through the `GridSynth` wrapper of `baselines/baselines.py`, at one precision for every rotation. The final `peephole_circuit` pass of that file is applied.
- **Tuning:** the precision was tuned by bisection and then a scan of looser values. Each candidate was scored with an exact simulation in the original frame, and the chosen point was confirmed with the pinned verifier.

What differs from the papers: Childs et al. compare formulas on Heisenberg chains by their Trotter error alone. Here the exact error on the full space decides, and it includes synthesis. The step count is one, because the task's time is short. van den Berg and Temme target CNOT count and depth. Here the gain is T-depth, because the board's counter synchronises the two qubits of every CNOT. The tableau is synthesised by Gaussian elimination, not with their own Clifford synthesis.

## Key parameters and reproducibility

- **Task:** `lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3`
- **Formula:** fourth-order Suzuki, 1 step, parts in the order A, on-site, B. 136 rotations in 22 parallel layers.
- **Rotation precision:** 3.722209226034569e-5 per rotation, the same for every rotation. gridsynth output changes in discrete jumps with the precision, so a rebuild needs the full value.
- **Clifford synthesis:** stim 1.16.0, `Tableau.from_stabilizers(..., allow_underconstrained=True)`, then `to_circuit("elimination")`, which emits only H, S and CNOT.
- **Source code:** the builder script is not published. Rebuilding needs the parts above, stim for the Cliffords, and `GridSynth` and `peephole_circuit` from `baselines/baselines.py`.

## Results and tradeoffs

T-count 6,512, T-depth 1,054, no ancillas, verified error 8.13e-4. Against `submissions/hubbard-2x2-8q-term-order-search/` (8,144 and 4,546), the same parts in a second-order formula as Pauli gadgets, that is 20% fewer T gates and 77% less T-depth. Against `submissions/hubbard-2x2-8q-term-order-rotation-choice/` (6,012 and 3,424), it has 69% less T-depth for 8% more T gates, so it is a new point on the frontier. It does not clear the 5% significance bar: against that entry the T-count rises by 8.3%, more than the 5% the rule allows on the other axis, so it is a record rather than a significant record. A significant record at this T-depth would need a T-count of 6,312 or lower.

The two methods act on different axes. The fourth-order formula cuts the T-count: it needs fewer rotations, and its small Trotter error leaves most of the budget to synthesis, so each rotation can be looser (3.7e-5 against 1.35e-5). The diagonalisation cuts the T-depth to about one rotation per part. Both are independent of how each rotation's word is chosen, so the word-choice search of the rotation-choice entry could be applied on top.
