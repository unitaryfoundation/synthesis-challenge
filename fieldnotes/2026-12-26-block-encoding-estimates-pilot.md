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

## Verdict

**Go on FeMoco, by a wide margin; on H50 Pauli strings still win.** The criteria above are unchanged since the commit that holds them alone, 3e32537 on the pilot branch. The script is `spikes/be_estimates.py`, tested in `tests/test_be_estimates.py`, and every figure below is in `spikes/be_estimates_results.json`. Nothing under `suite/`, `verify/`, `baselines/`, `site/` or `submissions/` changed.

- **FeMoco:** at its primary 25 rotation bits, double factorization with the reflection and one-orbital rotations reaches alpha x T = 2.2e8 per use on 12,950 logical qubits. Pauli strings given those qubits reach 1.6e10, 73 times more. At 33 bits the factor is 63. The rule asks for 3 and 1.
- **H50:** Pauli strings win, by 2.6 times at equal qubits and 3.3 times without a cap. Here factorization does not even lower alpha: 506 for the reflected encoding against 161 for Pauli strings, since the chain's interactions are local.
- **So the track's headline task is the one that needs it.** Chains are a test bed for the check, not a ranking task at this size, as issue 381 expected.

## Data

- **FeMoco:** `integrals.zip` from https://zenodo.org/records/17066718 (CC BY 4.0, the data of arXiv:2502.15882), sha256 `b577960e0ad0e8f142c36e14284ec6607621fff98f9cec0710bf31eb6e32e153`. Inside it, `integrals/FeMoCo_reiher_dense.fcidump` has sha256 `8890968d443c714e7b8949caa3ea41560e72df0527cc798f7a1ff542e0707474`: NORB 54, NELEC 54, a dense table of 1,104,841 entries, every one of them consistent with the 8-fold symmetry. Only its numbers were read, by the spike's own reader, with Python in isolated mode. It is not committed.
- **H50:** `hydrogen_chain` of `spikes/double_factorization.py`, recomputed in blocks so that 50 atoms fit in memory; the blocked version equals the original to 1e-12 on H4 to H8. No PySCF.

## Validation

- **V1, strings: pass.** On H4, H6 and H8 the 360, 1,818 and 5,768 strings and their 1-norms equal those of `pauli_strings`, coefficient by coefficient to 3e-16. The count is 2n^2 + n^4 + n^2 (n-1)^2 / 2 for dense integrals, which is why FeMoco has 12.6 million.
- **V2, built circuits: pass, exactly.** On H4, H6 and H8, at the spike's bits, the measured-mode T-counts are those of the circuits `encode` builds: 2,056, 4,776 and 9,748 for Pauli strings, 4,460, 12,504 and 19,868 for plain double factorization, and alpha agrees to 1e-15. The other session reported its counts 6 to 24% below these circuits; this model has no such gap.
- **V3, angle error: pass.** On H4 at 6, 8 and 10 angle bits, `certify` finds operator errors of 0.5153, 0.1279 and 0.0554 on the built circuits, and the model 0.5153, 0.1279 and 0.0554, within the alias rounding of 9e-4. One-orbital rotations were not built, so their error formula is checked only against exact angles and unit columns, in the tests.
- **V4, published alpha: pass.** At a rank of 324 the reflected alpha is 296.01, against 296.0 in Rocca et al. (arXiv:2403.03502, Table 2, XDF with N_DF = 6N). With every positive factor it is 296.91; von Burg et al. (arXiv:2007.14460, Table III) give 296.9 at rank 200 and 300.5 at 567, after their own truncation inside the factors, which drops more at low rank. At rank 200 with no truncation inside the factors the model gives 293.3.

**What the cited papers say.**

- **296.0** is Rocca et al., arXiv:2403.03502, Table 2, "XDF 6N": the reflected double factorization of von Burg et al., unshifted. Deka and Zak (arXiv:2412.01338, Table I) quote it as "XDF [1]", citing von Burg et al., whose own table has 296.9 (rank 200), not 296.0. So it is not a plain double-factorization alpha: plain double factorization, the spike's, is 547.9 here. The other session's 296.9 for "plain" double factorization matches the reflected alpha, not the plain one.
- **77.9** is Rocca et al., Table 2, "SCDF 6N". SCDF is a compressed factorization fitted by optimisation, with a symmetry shift H - a1 N - a2 N^2 whose N^2 part is split across the factors (their eqs. 22 to 27). The shift is a function of N, so the track would allow it; the factorization is an approximation judged by CCSD(T) energies, which the track's exact check would have to bound as an operator error. The same table gives 185.0 for XDF with the N and N^2 shift alone.
- **57.9** is Deka and Zak, arXiv:2412.01338, Table I, "present work". It uses full BLISS, H + (sum xi_ij E_ij + kappa)(N - n_e) (their eq. 25), with a one-body operator times (N - n_e). That is outside the track's rule, which allows f(N) only.
- **Measured AND.** All three papers, and von Burg et al. and Lee et al., count Toffolis with measured uncomputation and erasure by measurement. With the track's rule, the reflected encoding costs 737,034 T per use at 25 bits, where the same model in measured mode gives 234,800, 3.1 times less. The ratio is near 3 for both instances.

## Figures

No measurement, operator error at most 0.01 Ha, T per use without the gradient state. "Capped" Pauli strings get the logical qubits of the reflected encoding at the same row.

**FeMoco** (108 system qubits). Pauli strings: 12,530,728 strings, alpha 1863.2. Double factorization: 1,167 of 2,916 factors kept (truncation 0.0005 Ha exact, 0.006 by the bound), alpha 547.9 plain and 296.9 reflected.

| encoding | bits | T per use | logical qubits | alpha x T | operator error (Ha) |
|---|---:|---:|---:|---:|---:|
| Pauli strings, no cap | - | 2,404,484 | 78,813 | 4.5e9 | 0.007 |
| Pauli strings, capped | - | 8,537,140 | 12,925 | 1.6e10 | 0.007 |
| plain double factorization | 24 | 3,951,506 | 85,042 | 2.2e9 | 0.0095 |
| reflected, one-orbital | 25 | 737,034 | 12,950 | 2.2e8 | 0.0063 |
| reflected, one-orbital | 33 | 847,274 | 16,358 | 2.5e8 | below 0.002 |

**H50** (100 system qubits). Pauli strings: 140,622 strings after truncation (582,582 before), alpha 161.5. Double factorization: 141 of 2,500 factors kept, alpha 980.1 plain and 506.4 reflected.

| encoding | bits | T per use | logical qubits | alpha x T | operator error (Ha) |
|---|---:|---:|---:|---:|---:|
| Pauli strings, no cap | - | 254,682 | 11,229 | 4.1e7 | 0.007 |
| Pauli strings, capped | - | 329,898 | 4,557 | 5.3e7 | 0.007 |
| plain double factorization | 23 | 2,329,492 | 51,846 | 2.3e9 | 0.0087 |
| reflected, one-orbital | 23 | 271,060 | 5,349 | 1.4e8 | 0.0075 |

The operator errors add the coefficient allowance of 0.001 to the exact truncation and angle error.

**Rotation bits.** The exact angle error falls by half per bit, from far above the budget: on FeMoco, 2.7 Ha at 16 bits, 0.17 at 20, 0.011 at 24 and 0.0009 at 28 for the reflected encoding. So 16 bits, which the other session used, is not an encoding of FeMoco at 0.01 Ha, and neither is 24 for the reflected one. alpha x T of the reflected encoding against capped Pauli strings, at each width:

| bits | 12 | 16 | 20 | 24 | 25 | 28 | 33 |
|---|---:|---:|---:|---:|---:|---:|---:|
| FeMoco, reflected | 1.6e8 | 1.8e8 | 2.0e8 | 2.1e8 | 2.2e8 | 2.3e8 | 2.5e8 |
| FeMoco, factor over Pauli | 121 | 151 | 100 | 92 | 73 | 69 | 63 |
| H50, reflected | 9.7e7 | 1.1e8 | 1.3e8 | 1.4e8 | - | 1.5e8 | - |
| H50, factor over Pauli | 0.75 | 0.65 | 0.42 | 0.38 | - | 0.47 | - |

The factor moves with the qubits, since the cap follows the reflected encoding's own choice of blocks. At fixed caps of 4,000 and 6,000 logical qubits, which were not in the criteria, the reflected encoding on FeMoco at 25 bits reaches 4.2e8 and 3.3e8, Pauli strings 6.2e10 and 3.9e10: factors of 147 and 119. On H50 the factors are 0.5 and 0.3.

**Where the T gates go.** In the reflected encoding on FeMoco at 25 bits, the adders of the rotations take 81,408 of 737,034 T; the rest is lookups, mostly the angles, n - 1 = 53 of them of 25 bits for each of 63,000 labels, loaded and erased twice. Without measurement a lookup costs its load twice, so the lookups dominate, and select-swap blocks trade them against qubits. In Pauli strings it is all lookup: 12.5 million masks of 217 bits.

## The electron-number shift on FeMoco

A shift H + a1 (N - N0) + a2 (N^2 - N0^2), which the track allows, computed for alpha only. The double factorization is truncated again after the shift, by the same rule; the Pauli figures are before truncation.

- **Reflected double factorization:** 296.9 unshifted, 277.8 with the one-body median rule alone, and 185.9 with a2 from the median of g_pprr as in Rocca et al. (eqs. 23 and 24). At their rank of 324 this gives 185.00, against their 185.0. Minimising over a2 directly gives 185.8, so their rule is already near the best f(N) shift for this factorization.
- **Pauli strings:** 1863.3 unshifted, 1672.2 at the best (a1, a2), a gain of 10% only.
- **Effect on the verdict:** alpha falls by 37% for the reflected encoding and 10% for Pauli strings, so with T nearly unchanged the factor of 73 would grow to about 105. It was not used in the verdict, as the criteria say. The lower published figures, 77.9 and 57.9, need a different factorization or a shift outside the rule (above).

## Against the other session's estimates

| alpha x T per use | H50, theirs | H50, here | FeMoco, theirs | FeMoco, here |
|---|---:|---:|---:|---:|
| Pauli strings | 1.1e7 | 4.1e7 (5.3e7 capped) | 1.2e9 | 4.5e9 (1.6e10 capped) |
| plain double factorization | 7.3e8 | 2.3e9 | 6.1e8 | 2.2e9 |
| reflected, one-orbital | 3.4e7 | 1.4e8 | 4.6e7 | 2.2e8 |

- **The direction holds:** Pauli strings win on H50, the reflected encoding wins on FeMoco by more than an order of magnitude, and plain double factorization loses to both on FeMoco and to Pauli strings on H50.
- **The levels are 3 to 5 times higher here.** Most of it is the rule: without measurement every lookup is paid twice and every AND four T more, which is about 3 times on its own (above). The rest is the rotation bits: 23 to 25 here, where 16 leaves an angle error of 0.5 to 2.7 Ha.
- **The FeMoco advantage is 20 times without a cap,** near their 27 and 22, and 73 times at equal qubits, which they did not compare. Without a cap, Pauli strings use 78,813 logical qubits.
- **Their alpha of 296.9** for plain double factorization is the reflected alpha (above). **Their T-counts 6 to 24% below the built circuits** are not reproduced: this model meets the circuits exactly.

## Deviations from the criteria

- **Truncation used an upper bound** on each dropped factor's Pauli 1-norm, |w| (sum |L_pq tr L - (L^2)_pq / 2| + (sum |L|)^2 / 2), which needs no n^4 tensor per factor. It drops fewer factors than the exact norm would; the exact joint error is what the table reports.
- **Factors were ordered by |w|**, not w. Without a shift the two agree, since the only negative weights are rounding noise of order 1e-15; with a shift the weights can be negative, and the rule would otherwise drop the largest negative ones first.
- **V3 ran with 22 label bits** (13 coin bits), since `certify` enumerates every label and 28 did not fit in memory.
- **The fixed caps of 4,000 and 6,000 qubits** were added after the criteria, as information. They do not change the verdict.

## Limits

- **Nothing at 50 orbitals was built or checked.** The model's parts are the spike's circuits, and it meets them exactly on H4 to H8, but the reflected encoding, its one-orbital rotations, the spin swaps and the reflection were never built at any size. The verifier does not yet cover the reflection (`fieldnotes/2026-12-23-v03-select-basis-rotations.md`, "Limits"); that is step 2 of issue 381.
- **The operator error is a Pauli 1-norm,** an upper bound on the spectral norm that can be loose by several times, as the v0.3 note found on H4. A spectral bound would lower the bits needed.
- **The alias tables have 2^k entries,** as in the spike; a uniform preparation over the items would shrink the large lookups by up to half, for Pauli strings most.
- **No tuning:** a single factorization, no compressed or THC factorization, the spike's adder, select-swap with clean work qubits and kept junk, no dirty-qubit lookups. Each could move a figure by a factor near 2, and none by the factor of 63.
- **Not checked against the circuits of `fieldnotes/2026-12-26-block-encoding-check-at-femoco-size.md`,** which reached main after this note's criteria. They are built without measurement, and their reflected encoding with one orbital at a time costs 36,928 and 52,736 T per use on H6 and H8, about 3 times what this model gives on H8 (15,760 at 17 bits). Their Pauli strings cost 223,592 on H8, against 17,926 here, because every lookup there is unary iteration run twice, with no select-swap. Both gaps are open. They do not touch the direction on H8, where this model also has the reflected encoding ahead, by 1.8 times at equal qubits; on chains the advantage turns around between H8 and H50, as the Pauli strings of a local chain thin out and the factorized alpha grows.
- **T-depth was not estimated.**
- **The other session's script was not available,** so its figures could only be compared, not traced.

## What follows

The verdict meets the go rule of this note, so step 2 of issue 381 has a factorized baseline worth building: the reflected encoding with one-orbital rotations, checked on H4 to H8, then estimated and later built for FeMoco. Issue 381 is already the track's proposal, so no new issue is opened. Two points for its rules:

- **Pin delta in Hartree**, as an operator error, and expect about 25 rotation bits for FeMoco at 0.01 Ha.
- **Report logical qubits next to alpha x T.** Without a cap the comparison flatters Pauli strings with 79,000 qubits, and a cap moves the factor by 3 to 7 times.
