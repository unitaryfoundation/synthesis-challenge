# Controlled fourth-order Suzuki step with simultaneously diagonalised commuting parts

## Approach

This entry combines two published methods on the controlled 1x4 Hubbard task. The first is the fourth-order Suzuki product formula, one of the formulas that Childs et al., [Toward the first quantum simulation with quantum speedup](https://arxiv.org/abs/1711.10980) (arXiv:1711.10980), compared for Hamiltonian simulation on Heisenberg chains. The second is the simultaneous diagonalisation of Pauli clusters of van den Berg and Temme, [Circuit optimization of Hamiltonian simulation by simultaneous diagonalization of Pauli clusters](https://arxiv.org/abs/2003.13599) (arXiv:2003.13599), extended here to a controlled evolution.

- **Parts:** the 16 non-conserved terms are split into the three commuting parts found in `submissions/hubbard-1x4-8q-term-order-search/`: 5 hopping terms A, the 4 on-site ZZ terms, and the other 7 hopping terms B. The lists of A and B are in `notes/hubbard-1x4-8q-term-order-search.md`. The 8 conserved single-qubit Z terms are applied once, at the start. The identity term is a single relative phase on the control.
- **Product formula:** one step of the fourth-order Suzuki formula `S2(p) S2(p) S2(1-4p) S2(p) S2(p)`, with `p = 1/(4 - 4^(1/3))`, where `S2(w)` is the symmetric second-order formula over A, on-site, B, on-site, A for time `w t`. Adjacent halves of the same part merge, which leaves 105 controlled rotations, plus the 8 conserved ones.
- **Diagonalisation:** each part's strings are independent over GF(2), so each part is one set. One Clifford C on the system qubits maps Z on system qubit k to the k-th string. Between two consecutive sets, the Clifford `C_b† C_a` is synthesised once from its tableau.
- **Controlled rotations:** after the Clifford, the controlled rotation on qubit k is Rz(θ/2) on k, a CNOT from the control, Rz(-θ/2) on k, and a CNOT from the control, as in `pauli_gadget` of `baselines/baselines.py`. For a set, the circuit places all the Rz(θ/2), then all the CNOTs from the control, then all the Rz(-θ/2), then all the closing CNOTs. These CNOTs share their control, and each Rz acts on its own qubit, so the reordering is exact, and each set costs two rotations of T-depth whatever its size. No ancilla is used.
- **Synthesis:** each Rz goes through gridsynth (Ross-Selinger, via pygridsynth 2.0.0) through the `GridSynth` wrapper of `baselines/baselines.py`, at one precision for every rotation. The final `peephole_circuit` pass of that file is applied.
- **Tuning:** the precision was tuned by bisection and then a scan of looser values. Each candidate was scored with an exact simulation in the original frame, and the chosen point was confirmed with the pinned verifier.

What differs from the papers: Childs et al. compare formulas on Heisenberg chains by their Trotter error alone. Here the exact error on the full controlled space decides, and it includes synthesis. The step count is one, because the task's time is short. van den Berg and Temme do not treat controlled evolutions, and they target CNOT count and depth. Here the gain is T-depth, because the board's counter synchronises the two qubits of every CNOT. The tableau is synthesised by Gaussian elimination, not with their own Clifford synthesis.

## Key parameters and reproducibility

- **Task:** `lattice-evolution.hubbard-1x4-8q-controlled-t0.28-eps1e-3`
- **Formula:** fourth-order Suzuki, 1 step, parts in the order A, on-site, B. 113 controlled rotations in 22 parallel sets, plus the relative phase on the control.
- **Rotation precision:** 3.619043056252011e-5 per rotation, the same for every rotation. gridsynth output changes in discrete jumps with the precision, so a rebuild needs the full value.
- **Clifford synthesis:** stim 1.16.0, `Tableau.from_stabilizers(..., allow_underconstrained=True)`, then `to_circuit("elimination")`, which emits only H, S and CNOT.
- **Source code:** the builder script is not published. Rebuilding needs the parts above, stim for the Cliffords, and `GridSynth` and `peephole_circuit` from `baselines/baselines.py`.

## Results and tradeoffs

T-count 10,878, T-depth 2,120, no ancillas, verified error 9.22e-4. Against `submissions/hubbard-1x4-8q-term-order-search/` (13,822 and 9,018), the same parts in a second-order formula as controlled Pauli gadgets, that is 21% fewer T gates and 76% less T-depth. Against `submissions/hubbard-1x4-8q-term-order-search-fanout/` (13,822 and 6,128 with 2 ancillas), it has 21% fewer T gates and 65% less T-depth without ancillas, so it dominates every entry on this task.

The two methods act on different axes. The fourth-order formula needs fewer rotations, and its small Trotter error leaves most of the budget to synthesis, so each rotation can be looser (3.6e-5 against 1.35e-5). The diagonalisation cuts the T-depth to two rotations per part.
