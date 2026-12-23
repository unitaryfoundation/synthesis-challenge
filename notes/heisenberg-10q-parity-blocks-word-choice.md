# Fitted two-qubit blocks with parity-controlled gates for Heisenberg 10q

## Approach

The circuit is one layer of single-qubit Z rotations followed by 8 brick-wall layers of two-qubit blocks, 36 blocks in all. It has 36 controlled gates and 37 Rz rotations, where `submissions/heisenberg-10q-suzuki4-diagonalised/` has 239 rotations.

- **What a block does:** on a bond (q, q+1), the operators XX+YY and Z_q - Z_{q+1} act only on the states 01 and 10. A CNOT from q to q+1 puts the parity on qubit q+1. There, XX+YY becomes 2X and Z_q - Z_{q+1} becomes 2Z on qubit q, both controlled on the parity. One controlled single-qubit gate W, a rotation about an axis in the XZ plane, therefore applies the hopping and the field difference together. ZZ commutes with both and is one Rz on the parity qubit.
- **The controlled gate:** W equals Y times a reflection n·σ, with n·σ = V† Z V. So the controlled W is V, CZ, V†, then a controlled Y, and costs twice the T-count of V. It is exactly the identity on the even-parity states. Only the direction n has to be approximated, so V can be short. The controlled rotations of `submissions/lih-8q-orbrot-duhamel-mitm/` use the same construction. Here the axis of W may also tilt within its plane, which brings in the field difference at no extra cost.
- **Fields:** the field differences on the 9 bonds span every field pattern with zero sum. The rest of the fields goes into the single layer of 10 Rz at the start.
- **Fitted angles:** the layers alternate between the 5 even and the 4 odd bonds, starting with the even ones. ZZ is left out of the first and last layers, which costs little accuracy: 7.0e-4 against 6.7e-4 with ZZ in every layer. The 109 remaining angles are free. A damped Gauss-Newton fit on the generator of U_target† V, weighted towards its extreme eigenvalues, brings the formula's exact error to 6.97e-4. It works in the magnetisation sectors, because every block conserves the magnetisation, and started from several random points.
- **Candidate words:** V is found by meeting in the middle on the Bloch sphere, with 107 to 127 candidates per block at T-counts from 16 to 30. Each Rz has 108 to 216 gridsynth words (Ross-Selinger, via pygridsynth 2.0.0, through `GridSynth` in `baselines/baselines.py`) at 20 precisions from 8e-6 to 5e-4, including words for the opposite angle and for an angle shifted by π/4, each conjugated by S, Z and S†.
- **Word choice:** as in `notes/h4-chain-8q-fitted-angles-word-choice.md`, with the first-order error model of `notes/hubbard-2x2-8q-term-order-rotation-choice.md`. The search minimises the T-count plus 0.3 times an estimate of the T-depth plus a price on the error. An exact eigensolve in the full 1,024-dimensional space accepts or rejects each change, and the model is reset to the exact circuit after every sweep.

## Key parameters and reproducibility

- **Task:** `lattice-evolution.heisenberg-10q-uncontrolled-t0.11-eps1e-3`
- **Search:** 31 sweeps in 14 minutes on one CPU core. The fit takes seconds per starting point.
- **Layouts tried:** 5 to 9 layers, with and without ZZ in some layers, and one or two field layers.
- **Clean-up:** `peephole_circuit` from `baselines/baselines.py`.
- **Source code:** the fit and search scripts are not published. A rebuild needs the chosen words, which can be read from the circuit. The two-qubit block is public: `_bond_block` in `baselines/baselines.py` emits the same gates, and `submissions/baseline-heisenberg-chain-suzuki4-bond-blocks/` uses it in a fourth-order Suzuki formula with nothing fitted but the step count and one precision.

## Results and tradeoffs

T-count 2,952, T-depth 507, no ancillas, verified error 9.81e-4. Against `submissions/heisenberg-10q-suzuki4-diagonalised/` (11,576 and 1,560), that is 74% fewer T gates and 68% less T-depth.

The controlled gates take 1,644 T gates, 46 each on average, and the rotations take 1,308, 35 each. The median error of a word is about 1.4e-4, so the errors of single words are far from negligible next to ε. The circuit passes because they cancel.

Searches on neighbouring layouts did worse in the same or less time. With 8 layers starting on the odd bonds, the best was 3,096. With 9 layers it was 3,416. With 7 layers, whose fitted error is 9.3e-4, no choice of words met the limit. Five searches on the submitted layout ended between 2,952 and 3,110, so the choice of words is probably close to what this search can reach, but nothing shows that it is optimal.

The angles and words are fitted to this task's exact unitary, so the regime is `instance_specific`. The block itself is general: it applies to any chain with equal XX and YY couplings and Z fields.
