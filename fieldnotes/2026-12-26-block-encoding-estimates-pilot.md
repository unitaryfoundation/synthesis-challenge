---
title: "Block-encoding estimates at about 50 orbitals: double factorization against Pauli strings on alpha x T, on H50 and FeMoco, with no measurement"
date: 2026-12-26
author: "@MathysRennela"
agent_model: "Claude Opus 5.5"
agent_harness: "Claude Code"
---

## Question

Before any large circuit is built: at about 50 orbitals, does a double-factorized block encoding beat Pauli strings on alpha x T per use, on a 50-atom hydrogen chain and on FeMoco? This is step 1 of the block-encoding track proposal, https://github.com/unitaryfoundation/synthesis-challenge/issues/381, and it informs https://github.com/unitaryfoundation/synthesis-challenge/issues/280. It builds on `fieldnotes/2026-12-23-v03-select-basis-rotations.md`, whose circuits are in `spikes/double_factorization.py` and whose check is `spikes/select_rotations.py`.

Another session made estimates that nobody checked. They are hypotheses here, not inputs: per alpha x T per use at an operator error of 0.01 Ha, Pauli strings 1.1e7 on H50 and 1.2e9 on FeMoco; plain double factorization 7.3e8 and 6.1e8; double factorization with the reflection and one-orbital rotations 3.4e7 and 4.6e7. It also reported a plain double-factorization alpha of 296.9 on FeMoco against a published 296.0, T-counts 6 to 24% below the spike's built circuits on H4 to H8, and an advantage on FeMoco that falls from 27x to 22x with 24 rotation bits instead of 16.

## Criteria and cost model, fixed before any computation

This section is committed on its own, before any estimate, validation or parse of the integrals is run. Known by then: the published figures quoted under "Validation" below, read from the papers; the other session's claims above; and the circuits of `spikes/double_factorization.py`.

### What is counted

- **alpha**, in Hartree: the normalisation of the block, so that alpha times the block is H minus a constant within the operator error. The identity term is free.
- **T per use**: T gates of one use of the encoding U, PREPARE, SELECT and un-PREPARE together. The phase gradient state is left out, since one copy serves every use, and is reported apart.
- **Logical qubits**: the peak number of live qubits, system, index, coin, lookup outputs, kept junk words, carries, the gradient register and work qubits.
- **The figure**: alpha x T per use. T-depth is not estimated.

### No measurement

Uncomputation is unitary, as the track's rule in issue 381 says. So:

- a logical AND costs 4 T (Gidney, arXiv:1709.06648), and undoing it another 4 T;
- a controlled swap that is not undone as a pair is a Toffoli, 7 T (Amy et al., arXiv:1206.0758);
- an adder of b bits into the phase gradient (the spike's `adder`) costs b - 1 ANDs and their b - 1 undoings, 8 (b - 1) T;
- a lookup (select-swap with blocks of 2^s words, Low, Kliuchnikov and Schaeffer, arXiv:1812.00954) keeps its 2^s - 1 junk words until the end of the use, and is erased by its exact inverse, at the same cost as loading it;
- every comparison and controlled swap of PREPARE is undone in un-PREPARE at its full cost.

The published figures this note compares with all count Toffolis, with measured AND uncomputation and erasure by measurement, which this track does not allow. Where a figure is set next to one of them, the model is also run in "measured" mode, which counts exactly what `spikes/double_factorization.py` counts, and it is labelled so.

### The three encodings

- **Pauli strings.** The Jordan-Wigner strings of H without the identity, one per index, with PREPARE by coherent alias sampling and SELECT by a lookup of a sign and the X and Z masks, as `pauli_groups` and `encode` build them in the spike.
- **Plain double factorization,** as `encode` builds it in the spike: one group per factor, the whole basis rotated by Givens rotations with loaded angles added into a phase gradient, the squares expanded into pairs of number operators, no reflection.
- **Double factorization with the reflection and one-orbital rotations,** after von Burg et al. (arXiv:2007.14460) and Lee et al. (arXiv:2011.03494), not built: an outer PREPARE over the factors t (the one-body part is factor 0), an inner PREPARE over the eigenvectors k of factor t and the spin, a SELECT that loads the n - 1 Givens angles taking mode 0 to eigenvector k, swaps the spin registers under the spin qubit (n controlled swaps each way), rotates, applies a signed Z on mode 0 and rotates back. The square of factor t is the inner encoding used twice around a reflection on the inner registers, P S P^dagger R P S P^dagger, so the inner PREPARE runs twice each way and SELECT twice. For factor 0 the second SELECT loads zero angles and no Z, so it is the identity and the square of the inner encoding is not taken. alpha = sum_k |e_k| + sum_t w_t (sum_k |f_k^t|)^2 / 4, the formula of arXiv:2007.14460, for the one-body eigenvalues e_k, the factor weights w_t and eigenvalues f_k^t, in the convention of `factorize` in the spike.

The alias tables have 2^k entries over an index of k bits, as the spike builds them. No encoding gets a uniform preparation over a number of items that is not a power of two.

### Electron-number shift

The primary figures use H as given, with no shift. A shift H + a (N - N0) + b (N^2 - N0^2), which the track allows, is reported apart, for each encoding with its own optimal a and b, if it can be computed here. A shift with a one-body operator times (N - N0), as in full BLISS, is outside the track's rule and is only cited.

### Operator error and delta

- **The operator error** is the Pauli 1-norm of alpha B - (H - c), the encoded operator against the Hamiltonian, for the best constant c. It bounds the spectral norm, and is what `spikes/select_rotations.py` reports beyond 10 system qubits. It must be at most 0.01 Ha for every encoding.
- **Its relation to delta.** A task should pin delta in Hartree, as this operator error. A delta on the normalised block, || B - H / alpha || <= delta, allows alpha delta Hartree, so it would let an encoding with a larger alpha be less accurate. Phase estimation on the encoding then reads the energy to within the operator error plus its own precision.
- **The budget of 0.01 Ha.** At most 0.001 for the rounding of the alias probabilities, bounded by alpha 2^-mu for an alias level of mu coin bits, and by 4 alpha 2^-mu for the inner level of the reflected encoding, which enters twice; mu is the smallest that fits 0.001, split evenly between the levels. Truncation at most 0.006, and truncation and rotation angles together at most 0.009, computed jointly and exactly from the encoded operator.
- **Truncation.** Pauli strings: the smallest coefficients are dropped while their sum stays at most 0.006. Double factorization: whole factors are dropped from the smallest weight up (weights at or below 0 first) while the sum of the Pauli 1-norms of the dropped two-body parts stays at most 0.006. The eigenvectors inside a factor are not truncated, beyond |f| below 1e-10 of the largest. Both double factorizations use the same truncation.

### Rotation-angle bits

The angles are quantised as in the spike, on b bits over 4 pi. The primary b, for each rotated encoding and instance, is the smallest b from 8 to 40 at which the joint truncation and angle error is at most 0.009. Figures are also given at b = 12, 16, 20, 24 and 28, each marked when it misses the error.

### Lookup block sizes and qubits

Each lookup's block size 2^s is chosen to minimise T per use. Two comparisons: without a qubit cap, and with Pauli strings given the logical qubits of the reflected double factorization at its own minimum-T point.

### Instances

- **FeMoco** in the active space of Reiher et al. (arXiv:1605.03590): 54 orbitals, 54 electrons, 108 system qubits, from `FeMoCo_reiher_dense.fcidump` in `integrals.zip` of Zenodo record 17066718 (https://zenodo.org/records/17066718, CC BY 4.0), parsed by the spike's own reader. The data is not committed; its URL and sha256 are pinned in the results.
- **H50:** 50 hydrogens in STO-3G, 1 angstrom apart, in Loewdin orbitals, from the closed formulas of `hydrogen_chain` in the spike, 100 system qubits, 50 electrons.

### Validation, before any figure is trusted

- **V1.** On H4, H6 and H8, the strings, their count and their 1-norm equal those of `pauli_strings` in the spike to 1e-9.
- **V2.** On the same chains, with the spike's coin and angle bits, the measured-mode T-count and alpha equal those of the circuits `encode` builds, for Pauli strings and plain double factorization, within 1%.
- **V3.** On H4, the exact angle error of the model equals the operator error that `select_rotations.certify` finds on the built circuit, up to the alias rounding.
- **V4.** On FeMoco, the alpha of the reflected double factorization at the truncation of the published tables is within 1% of the published value. Rocca et al. (arXiv:2403.03502), Table 2, give 296.0 for XDF at a rank of 6N = 324, and 185.0 with the N and N^2 shift. Von Burg et al. (arXiv:2007.14460), Table III, give 296.9 at rank 200, 295.8 at rank 178 and 300.5 at rank 567.

### Go rule

**Go** if, on FeMoco, double factorization with the reflection and one-orbital rotations beats Pauli strings on alpha x T per use by a factor of at least 3 at its primary b, with Pauli strings given its logical qubits, and still beats them at its primary b + 8 bits. **No-go** otherwise. The factor of 3 covers what an estimate of circuits not built can miss.

H50 is reported on its own and does not enter the verdict. Plain double factorization, the uncapped comparison and the shifted figures are reported and do not enter it either. A go means the FeMoco task of issue 381 has a factorized baseline worth building in step 2; a no-go means the track would rank Pauli strings at this size too.
