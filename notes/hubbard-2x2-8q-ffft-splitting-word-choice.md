# Exact 8-T fermionic Fourier transform, 4-stage 2-part splitting and word choice for Hubbard 2x2

## Approach

This entry exploits the rank-2 hopping spectrum of the 4-site Fermi-Hubbard ring to diagonalise all 16 hopping terms exactly with an 8-T Clifford+T basis change, reducing the problem to a 4-stage 2-part product formula with 40 single-qubit rotations, then selects gridsynth words jointly so their synthesis errors cancel.

- **Exact 8-T fermionic Fourier transform (FFFT):** on a 4-site periodic ring, the single-particle hopping eigenvalues are $-2, 0, +2, 0$, so two of the four Fourier modes per spin have eigenvalue zero. First, a 6-CZ fermionic mode-reordering network (`CZ` on `(1,2)`, `(3,4)`, `(1,4)`, `(5,6)`, `(3,6)`, `(1,6)`) separates spin-up `(0,2,4,6)` and spin-down `(1,3,5,7)` in Jordan-Wigner order without physically swapping wires. Because `CZ` is diagonal, it commutes with all `Z` and `ZZ` terms and is applied only once at the start and once at the end. Inside each 4-qubit spin register `(q0, q1, q2, q3)`, `CZ(q1, q2)` followed by two parallel exact $\pi/4$ Givens beam splitters on `(q0, q2)` and `(q1, q3)` (each compiled in a 4-gate Clifford basis as `T` and `Tdg` in parallel: 2 T gates, T-depth 1), `CZ(q1, q2)` back, and the 0-T Clifford `CNOT(q0, q1); H(q0); CNOT(q0, q1)` diagonalise the entire 16-term hopping Hamiltonian to $-Z_0 - Z_1 + Z_2 + Z_3$ (off-diagonal norm $1.1 \times 10^{-14}$). For both spins together, this basis change costs 8 T gates and T-depth 1 (16 T gates per hopping layer including its inverse).
- **4-stage 2-part splitting (`BA44`):** with hopping exact in one piece `A` and the 4 commuting on-site `ZZ` terms in `B`, an asymmetric 4-stage splitting `B(b0) A(a0) B(b1) A(a1) B(b2) A(a2) B(b3) A(a3)` was found by Nelder-Mead optimization over the exact particle-sector-blocked phase-invariant error, reaching a Trotter error of `1.43e-4` with only 4 hopping layers and 4 on-site layers.
- **Zero-depth-overhead conserved `Z` fusion:** the 8 conserved single-qubit `Z` terms (`-0.5 Z_q`) commute with the entire Hamiltonian and with the `CNOT` controls of the `ZZ` layers. Four are applied on controls `(0,2,4,6)` in parallel with the `ZZ` target rotations in `B[0]`, and the other four on `(1,3,5,7)` in parallel with `B[3]` (with reversed `CNOT` direction), adding 0 to T-depth. That leaves 40 rotations total (`16` hopping, `16` on-site `ZZ`, `8` conserved `Z`).
- **Degeneracy-aware error-cancelling word choice:** following the first-order spectral error-model idea of `notes/hubbard-2x2-8q-term-order-rotation-choice.md`, each rotation gets a candidate pool of gridsynth words (Ross-Selinger, via `pygridsynth 2.0.0` through `GridSynth` in `baselines/baselines.py`) at 55 precisions from `10^-1.6` to `10^-5.2`, small angle offsets up to `±0.002` rad, `X`-conjugated `-theta` words, and their `I`, `S`, `Z`, `Sdg` conjugates. Because the extremal eigenvalues of the symmetric initial error generator are degenerate, greedy swaps rank candidates using projections onto the top 24 and bottom 24 eigenvectors with a Weyl perturbation guard, accepting moves only after an exact `eigvalsh` check below `0.95e-3`. The final `peephole_circuit` pass from `baselines/baselines.py` is applied.

## Key parameters and reproducibility

- **Task:** `lattice-evolution.hubbard-2x2-8q-uncontrolled-t0.26-eps1e-3`
- **Splitting weights (`BA44`):**
  - Hopping `a = [0.429157, -0.064725, 0.464995, 0.170573]`
  - On-site `b = [0.103074, -0.285527, 0.771413, 0.411041]`
- **Rotations and exact T gates:** 40 single-qubit rotations (`1,504` T gates, `37.6` per rotation on average after 43 greedy word-choice swaps) plus `64` exact T gates from the four `FFFT` / `FFFT†` pairs, giving `1,568` T gates total.
- **Source code:** the optimization script is not published; rebuilding uses `GridSynth` and `peephole_circuit` from `baselines/baselines.py` and the exact 8-T FFFT and `BA44` weights above.

## Results and tradeoffs

Verified resources: T-count **1,568**, T-depth **314**, **0** ancillas, 192 CNOTs, 44 CZs, 2,882 Cliffords, 4,450 total gates, 120 dense ops (cap 5,500), and verified error **8.81e-4** (upper bound `8.81083e-4`, clearing the `0.98 * epsilon` headroom bar).

- Against `submissions/hubbard-2x2-8q-rotation-choice-zx/` (`5,998` T, `3,242` T-depth, `0` ancillas): **73.9% fewer T gates** and **90.3% lower T-depth**.
- Against `submissions/hubbard-2x2-8q-suzuki4-diagonalised/` (`6,512` T, `1,054` T-depth, `0` ancillas): **75.9% fewer T gates** and **70.2% lower T-depth**.

Because the circuit uses 0 ancillas and improves both T-count and T-depth by more than 70% over every prior entry on the task, it strictly dominates all existing entries across every ancilla cell (`ancillas <= 0` through `ancillas <= 4`). Both the 4-stage splitting weights and the error-cancelling gridsynth words are tuned against the exact full-space unitary of this instance, so `training_regime` is declared `instance_specific`.
